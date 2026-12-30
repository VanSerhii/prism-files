# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Защитные проверки мультизагрузочной флешки: файлы состояния на флешке, строки меню GRUB,
повторная проверка флешки в привилегированном скрипте. Без настоящих дисков.

  QT_QPA_PLATFORM=offscreen python -m pytest -q tests
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from prismfiles.multiboot.common import _rm, _safe_rel, _state_files, grub_str  # noqa: E402
from prismfiles.multiboot import menu, usb  # noqa: E402
from prismfiles import usbwriter  # noqa: E402


def test_safe_rel_rejects_escapes():
    for bad in ["/etc/passwd", "../x", "a/../../x", "./a", "a//b", "a\\b", "a\nb", "", None, 5, "EFI/"]:
        assert _safe_rel(bad) == "", bad
    for good in ["bootmgr", "sources/boot.wim", "EFI/Microsoft/Boot/bootmgfw.efi", "SSTR/strelec.wim"]:
        assert _safe_rel(good) == good


def test_state_files_ignores_garbage():
    assert _state_files({"files": ["/home/u/x", "boot/BCD", "../y"]}) == ["boot/BCD"]
    assert _state_files({"files": "boot/BCD"}) == []
    assert _state_files(["boot/BCD"]) == []


def test_rm_stays_inside(tmp_path):
    stick, outside = tmp_path / "stick", tmp_path / "home"
    stick.mkdir()
    outside.mkdir()
    victim = outside / "important.txt"
    victim.write_text("keep")
    (stick / "boot").mkdir()
    (stick / "boot" / "old.wim").write_text("old")
    os.symlink(victim, stick / "link.txt")
    state = {"files": [str(victim), "../home/important.txt", "link.txt", "boot/old.wim"]}
    (stick / "win.json").write_text(json.dumps(state))
    _rm(str(stick), json.loads((stick / "win.json").read_text())["files"])
    assert victim.read_text() == "keep"
    assert not (stick / "boot" / "old.wim").exists()


def test_grub_str_escapes():
    assert grub_str('a"b$c\\d') == 'a\\"b\\$c\\\\d'
    assert "\n" not in grub_str("line1\nline2\r")


def test_menu_entry_is_one_command():
    info = {"title": 'Ubuntu "$x"', "kind": "casper", "files": {"k": "/casper/vmlinuz", "i": "/casper/initrd"},
            "args": ["quiet", "splash", "$(reboot)", "a;reboot", "}", "---"]}
    text = menu._entry("iso/$HOME; reboot.iso", info)
    assert 'set isofile="/iso/\\$HOME; reboot.iso"' in text
    assert "a;reboot" not in text and "$(reboot)" not in text
    assert text.count("{") == text.count("}")


def test_menu_entry_refuses_odd_kernel_path():
    info = {"title": "x", "kind": "casper", "files": {"k": "/casper/vmlinuz; reboot", "i": "/casper/initrd"}}
    assert menu._entry("iso/x.iso", info) == ""


def test_scripts_parse():
    guard = usbwriter.disk_guard({"path": "/dev/sdz", "size": 8 << 30, "serial": "AB'C 12"}, 1 << 30)
    for script in (guard + usb.PREP_SCRIPT, guard + usbwriter.WIN_SCRIPT):
        r = subprocess.run(["bash", "-n"], input=script, text=True, capture_output=True)
        assert r.returncode == 0, r.stderr


def test_guard_stops_on_missing_device():
    guard = usbwriter.disk_guard({"path": "/dev/prism-test-none", "size": 1, "serial": ""})
    r = subprocess.run(["bash", "-c", guard + "echo SHOULD_NOT_RUN"], text=True, capture_output=True)
    assert "PRISM_FAIL devchanged" in r.stdout and "SHOULD_NOT_RUN" not in r.stdout
    assert r.returncode == 5


def test_rm_ignores_symlinked_folder(tmp_path):
    stick, outside = tmp_path / "stick", tmp_path / "outside"
    stick.mkdir()
    outside.mkdir()
    (outside / "secret.txt").write_text("keep")
    os.symlink(outside, stick / "escape", target_is_directory=True)
    _rm(str(stick), ["escape/secret.txt"])
    assert (outside / "secret.txt").read_text() == "keep"


def test_image_disks_is_a_set(tmp_path):
    f = tmp_path / "x.iso"
    f.write_bytes(b"0")
    disks = usbwriter.image_disks(str(f))
    assert isinstance(disks, set) and all(d.startswith("/dev/") for d in disks)
    assert usbwriter.image_disk(str(f)) in (sorted(disks)[0] if disks else "", )
    assert usbwriter.image_disks(str(tmp_path / "missing.iso")) == set()


def test_windows_entry_checks_iso_paths():
    from prismfiles.multiboot import windows
    good = {"files": {"bootmgr": "/bootmgr", "bcd": "/boot/bcd", "sdi": "/boot/boot.sdi", "wim": "/sources/boot.wim"}}
    text = windows._win_entry("iso/Win $11.iso", good, 1, 'Windows "11"', False)
    assert 'set prism_iso="/iso/Win \\$11.iso"' in text and text.count("{") == text.count("}")
    bad = {"files": dict(good["files"], wim="/sources/boot.wim; reboot")}
    assert windows._win_entry("iso/w.iso", bad, 1, "Windows", False) == ""


def test_prepare_stops_if_partition_stays_mounted():
    wipe = usb.PREP_SCRIPT.index('wipefs -a "$dev"')
    assert usb.PREP_SCRIPT.rfind("fail busy", 0, wipe) >= 0


def test_copier_cleans_up_and_checks_size(tmp_path):
    from prismfiles.multiboot.usb import Copier
    src = tmp_path / "a.iso"
    src.write_bytes(b"x" * 100000)
    dest = tmp_path / "stick" / "iso"
    w = Copier([str(src)], str(dest))
    res = []
    w.finished_all.connect(lambda ok, msg: res.append((ok, msg)))
    w._run()
    assert res == [(True, "")] and (dest / "a.iso").stat().st_size == 100000
    assert not (dest / "a.iso.part").exists()
    (dest / "b.iso").mkdir()
    src2 = tmp_path / "b.iso"
    src2.write_bytes(b"y")
    w2 = Copier([str(src2)], str(dest))
    res2 = []
    w2.finished_all.connect(lambda ok, msg: res2.append(ok))
    w2._run()
    assert res2 == [False] and (dest / "b.iso").is_dir()


class _FakeFS:
    label = "TEST"

    def __init__(self, files):
        self.files = files

    def names(self, folder):
        folder = folder.strip("/")
        return [p.split("/")[-1] for p in self.files if p.rsplit("/", 1)[0] == folder]

    def file_size(self, path):
        return self.files.get(path.strip("/"))

    def text(self, path):
        return ""


def _analyze_with(monkeypatch, files, tmp_path):
    from prismfiles import imageinfo
    from prismfiles.multiboot import analyzer

    class R:
        def close(self):
            pass
    monkeypatch.setattr(imageinfo, "_Reader", lambda p: R())
    monkeypatch.setattr(imageinfo, "_FS", lambda r: _FakeFS(files))
    monkeypatch.setattr(imageinfo, "identify", lambda p: {})
    iso = tmp_path / "x.iso"
    iso.write_bytes(b"0")
    return analyzer.analyze(str(iso))


def test_analyzer_needs_kernel_and_initrd(monkeypatch, tmp_path):
    ok = _analyze_with(monkeypatch, {"casper/vmlinuz": 10, "casper/initrd": 20}, tmp_path)
    assert ok["ok"] and ok["kind"] == "casper"
    bad = _analyze_with(monkeypatch, {"casper/vmlinuz": 10, "casper/initrd": 0}, tmp_path)
    assert not bad["ok"] and bad["why"]
    fed = _analyze_with(monkeypatch, {"images/pxeboot/vmlinuz": 10, "images/pxeboot/initrd": 20,
                                      "LiveOS/squashfs.img": 30}, tmp_path)
    assert fed["ok"] and fed["files"]["i"] == "/images/pxeboot/initrd"


def _fake_grub(tmp_path, monkeypatch, fail_efi=False):
    from prismfiles.multiboot import grub
    lib = tmp_path / "lib"
    lib.mkdir(exist_ok=True)
    (lib / "normal.mod").write_text("new")
    mk = tmp_path / "mk"
    mk.write_text('#!/bin/sh\nwhile [ "$1" != "-o" ]; do shift; done\necho new-efi > "$2"\n')
    mk.chmod(0o755)
    monkeypatch.setattr(grub, "grub206", lambda: (str(lib), str(mk), "x"))
    stick = tmp_path / "esp"
    (stick / "EFI" / "BOOT").mkdir(parents=True, exist_ok=True)
    (stick / "EFI" / "BOOT" / "BOOTX64.EFI").write_text("old-efi\n")
    (stick / "boot" / "grub" / "x86_64-efi").mkdir(parents=True, exist_ok=True)
    (stick / "boot" / "grub" / "x86_64-efi" / "normal.mod").write_text("old")
    if fail_efi:
        real = os.replace

        def bad(a, b):
            if str(a).endswith("prism.tmp"):
                raise OSError("simulated")
            return real(a, b)
        monkeypatch.setattr(os, "replace", bad)
    grub.plain_grub(str(stick))
    return stick


def test_grub_swap_ok(tmp_path, monkeypatch):
    stick = _fake_grub(tmp_path, monkeypatch)
    assert (stick / "EFI/BOOT/BOOTX64.EFI").read_text() == "new-efi\n"
    assert (stick / "boot/grub/x86_64-efi/normal.mod").read_text() == "new"
    assert not (stick / "boot/grub/x86_64-efi.old").exists() and not (stick / "EFI/BOOT/BOOTX64.EFI.old").exists()


def test_grub_swap_rolls_back(tmp_path, monkeypatch):
    stick = _fake_grub(tmp_path, monkeypatch, fail_efi=True)
    assert (stick / "EFI/BOOT/BOOTX64.EFI").read_text() == "old-efi\n"
    assert (stick / "boot/grub/x86_64-efi/normal.mod").read_text() == "old"
    assert not (stick / "EFI/prism/grub-plain").exists()


def _fake_esp(root, win=True):
    import json
    (root / "EFI/BOOT").mkdir(parents=True)
    (root / "EFI/BOOT/BOOTX64.EFI").write_bytes(b"efi")
    (root / "EFI/prism").mkdir(parents=True)
    from prismfiles.multiboot.grub import GRUB_PLAIN_VER
    (root / "EFI/prism/grub-plain").write_text(GRUB_PLAIN_VER + "\n")
    for d in ("x86_64-efi", "i386-pc"):
        (root / "boot/grub" / d).mkdir(parents=True)
        (root / "boot/grub" / d / "normal.mod").write_bytes(b"m")
    (root / "boot/grub/grub.cfg").write_text("x")
    if win:
        (root / "sources").mkdir()
        (root / "sources/boot.wim").write_bytes(b"wim")
        (root / "EFI/prism/win.json").write_text(json.dumps({"iso": "iso/w.iso", "files": ["sources/boot.wim"]}))


def test_check_esp_good_and_broken(tmp_path):
    from prismfiles.multiboot import check
    esp, data = tmp_path / "esp", tmp_path / "data"
    _fake_esp(esp)
    (data / "iso").mkdir(parents=True)
    (data / "iso/w.iso").write_bytes(b"0")
    items = [(str(data / "iso/w.iso"), {"windows": True, "ok": True, "archs": ["x64"]})]
    res = check.check_esp(str(esp), str(data), items)
    assert not [r for r in res if r["level"] == "error"], res
    (esp / "sources/boot.wim").write_bytes(b"")
    (esp / "EFI/BOOT/BOOTX64.EFI").unlink()
    (esp / "sources/boot.wim.part").write_bytes(b"x")
    res = check.check_esp(str(esp), str(data), items)
    errs = [r for r in res if r["level"] == "error"]
    assert len(errs) == 2 and all("fix" in r for r in errs)
    fixes = [x for r in res if "fix" in r for x in r["fix"]]
    assert ("stale", "EFI/prism/win.json") in fixes and ("esp", "sources/boot.wim.part") in fixes


def test_memtest_source_accepts_single_v8_file(tmp_path, monkeypatch):
    from prismfiles.multiboot import windows
    hybrid = tmp_path / "mt86+x64"
    data = bytearray(4096)
    data[0:2] = b"MZ"
    data[0x202:0x206] = b"HdrS"
    hybrid.write_bytes(bytes(data))
    plain = tmp_path / "other"
    plain.write_bytes(b"\0" * 4096)
    monkeypatch.setattr(windows, "MEMTEST_SRC", {"memtest.efi": (str(tmp_path / "none"), str(hybrid)),
                                                 "memtest.bin": (str(plain), str(hybrid))})
    assert windows.memtest_source("memtest.efi") == str(hybrid)
    assert windows.memtest_source("memtest.bin") == str(hybrid)


def test_whats_new_matches_version():
    """«Что нового» после обновления должно начинаться с текущей версии — во всех языках."""
    import json
    import re
    from prismfiles import __version__
    short = ".".join(__version__.split(".")[:2])
    folder = os.path.join(ROOT, "prismfiles", "data", "help")
    for name in os.listdir(folder):
        d = json.load(open(os.path.join(folder, name), encoding="utf-8"))
        html = [s for s in d["sections"] if s["id"] == "new"][0]["html"]
        first = re.search(r'class="badge">([\d.]+)<', html).group(1)
        assert first == short, f"{name}: «Что нового» начинается с {first}, а версия {__version__}"
