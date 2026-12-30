"""Распознавание образа: Windows (только оригинальные Microsoft), Ubuntu/Mint (casper), прочий Linux."""
import os
import re

from ..i18n import tr


# ------------------------------------------------------------------ как загружать образ
def analyze(iso):
    """Что за образ и как его загрузить из файла. {title, badge, kind, ok, why}.
    kind: loopcfg (у образа есть свой /boot/grub/loopback.cfg), casper, debian-live, fedora, arch, suse."""
    from .. import imageinfo
    info = {"title": os.path.basename(iso), "badge": ("svg:disc", "#7a7a7a"), "kind": "", "ok": False, "why": "",
            "files": {}}
    try:
        if _strelec(iso, info):        # WinPE Стрельца — до общей проверки Windows (там он «не оригинал»)
            return info
    except Exception:  # noqa: BLE001
        pass
    try:
        meta = imageinfo.identify(iso)
        info["title"], info["badge"] = meta.get("title") or info["title"], meta.get("badge") or info["badge"]
        if meta.get("family") == "windows":
            return _windows(iso, info, meta)
        if meta.get("family") == "macos":
            info["why"] = tr('macOS загружается только на компьютерах Mac — её нельзя добавить в общее меню.')
            return info
    except Exception:  # noqa: BLE001
        pass
    try:
        r = imageinfo._Reader(iso)
        fs = imageinfo._FS(r)
    except Exception:  # noqa: BLE001
        info["why"] = tr('Не удалось прочитать образ')
        return info
    try:
        def find(folder, pat):
            for n in fs.names(folder):
                if re.match(pat, n, re.I):
                    return f"/{folder.strip('/')}/{n}"
            return ""
        if find("casper", r"^vmlinuz"):
            k, i, args = _casper_boot(fs)
            info.update(kind="casper", ok=True, args=args,
                        files={"k": k or find("casper", r"^vmlinuz"), "i": i or find("casper", r"^initrd")})
        elif fs.file_size("boot/grub/loopback.cfg"):
            info.update(kind="loopcfg", ok=True)
        elif find("live", r"^vmlinuz"):
            info.update(kind="debian-live", ok=True, files={"k": find("live", r"^vmlinuz"),
                                                            "i": find("live", r"^initrd")})
        elif fs.file_size("images/pxeboot/vmlinuz") and fs.names("LiveOS"):
            info.update(kind="fedora", ok=True, files={"k": "/images/pxeboot/vmlinuz",
                                                       "i": find("images/pxeboot", r"^initrd(\.img)?$")})
        elif fs.file_size("arch/boot/x86_64/vmlinuz-linux"):
            uc = [f"/arch/boot/{n}" for n in fs.names("arch/boot") if n.endswith("-ucode.img")]
            info.update(kind="arch", ok=True, files={"k": "/arch/boot/x86_64/vmlinuz-linux",
                                                     "i": " ".join(uc + ["/arch/boot/x86_64/initramfs-linux.img"])})
        elif fs.file_size("boot/x86_64/loader/linux"):
            info.update(kind="suse", ok=True, files={"k": "/boot/x86_64/loader/linux",
                                                     "i": "/boot/x86_64/loader/initrd"})
        else:
            info["why"] = tr('Не знаю, как загрузить этот образ из файла — для него лучше обычная запись на флешку.')
        if info.get("ok") and info.get("kind") != "loopcfg":
            # ядро и initrd должны быть на месте и не пустые — иначе пункт меню не загрузится
            fl = info.get("files") or {}
            paths = [fl.get("k", "")] + (fl.get("i") or "").split()
            if len(paths) < 2 or not all(x and (fs.file_size(x.lstrip("/")) or 0) > 0 for x in paths):
                info.update(ok=False, why=tr('В образе нет ядра или initrd там, где их ищет загрузчик, — для него '
                                             'лучше обычная запись на флешку.'))
        info["label"] = fs.label
    finally:
        r.close()
    return info


def _casper_boot(fs):
    """Ядро, initrd и параметры загрузки из собственного меню образа (boot/grub/grub.cfg или loopback.cfg):
    так новые версии Ubuntu получают ровно те параметры, с которыми они рассчитаны запускаться."""
    for cfg in ("boot/grub/grub.cfg", "boot/grub/loopback.cfg"):
        try:
            text = fs.text(cfg) or ""
        except Exception:  # noqa: BLE001
            text = ""
        m = re.search(r"^\s*linux\s+(\S*/casper/vmlinuz\S*)[ \t]*(.*)$", text, re.M)
        if not m:
            continue
        k = "/" + m.group(1).split(")")[-1].lstrip("/")
        args = [a for a in m.group(2).split() if "$" not in a and not a.startswith("iso-scan/")
                and not a.startswith(("live-media=", "boot_image="))]
        mi = re.search(r"^\s*initrd\s+(\S*/casper/\S+)", text[m.end():], re.M)
        i = ("/" + mi.group(1).split(")")[-1].lstrip("/")) if mi else ""
        return k, i, args
    return "", "", ["quiet", "splash", "---"]


def _real(fs, path):
    """Путь внутри образа с настоящим регистром букв: sstr/bcd → /SSTR/BCD ('' — нет такого)."""
    cur, out = "/", ""
    for part in path.strip("/").split("/"):
        hit = next((n for n in (fs.names(cur) or []) if n.lower() == part.lower()), None)
        if hit is None:
            return ""
        out += "/" + hit
        cur = out
    return out


def _strelec(iso, info):
    """WinPE Sergei Strelec: загрузочные файлы в /SSTR (bootmgr, BCD, boot.sdi, *.wim), для UEFI — свой BCD
    в /EFI/Microsoft/Boot. После загрузки сборка ищет папку SSTR на всех дисках — её даёт подключённый ISO."""
    from .. import imageinfo
    try:
        r = imageinfo._Reader(iso)
    except Exception:  # noqa: BLE001
        return False
    try:
        fs = imageinfo._FS(r)
        d = _real(fs, "SSTR")
        if not d:
            return False
        files = {"dir": d, "bootmgr": _real(fs, "SSTR/bootmgr"), "bcd": _real(fs, "SSTR/BCD"),
                 "sdi": _real(fs, "SSTR/boot.sdi"), "efi": _real(fs, "EFI/boot/bootx64.efi"),
                 "emb": _real(fs, "EFI/Microsoft/Boot"), "eboot": _real(fs, "EFI/boot")}
        files["ebcd"] = _real(fs, files["emb"] + "/BCD") if files["emb"] else ""
        files["wims"] = sorted(d + "/" + n for n in (fs.names(d) or []) if n.lower().endswith(".wim"))
        files["dirs"] = [x for x in (_real(fs, "SSTR/Fonts"), _real(fs, "SSTR/resources")) if x]
        files["size"] = sum(fs.file_size(w.lstrip("/")) or 0 for w in files["wims"])
        if not (files["bootmgr"] and files["bcd"] and files["sdi"] and files["wims"]):
            return False
        label = fs.label or ""
    finally:
        r.close()
    if info["title"] == os.path.basename(iso) or not re.search(r"strelec", info["title"], re.I):
        m = re.search(r"20\d\d[.\-_]\d\d[.\-_]\d\d", os.path.basename(iso) + " " + label)
        info["title"] = "WinPE Sergei Strelec" + (" " + m.group(0).replace("_", ".") if m else "")
    info.update(kind="strelec", ok=True, strelec=True, files=files, badge=("PE", "#1e6fbf"))
    return True


def NOT_ORIGINAL():
    return tr('На мультизагрузочную флешку добавляются только оригинальные 64-битные образы Windows от Microsoft. '
              'Это сборка, гибридный или 32-битный образ — запишите его на отдельную флешку обычной записью.')


def _windows(iso, info, meta):
    """Установщик Windows 8.1/10/11: загрузка через wimboot прямо из ISO, без распаковки."""
    from .. import imageinfo
    build = int(meta.get("build") or 0)
    archs = [a for a in (meta.get("archs") or []) if a in ("x64", "x86")]
    info["archs"] = archs or ["x64"]
    if 0 < build < 9200:
        info["why"] = tr('Установщик Windows 7 не умеет подключать образ с флешки — для него нужна обычная запись '
                         '«Для Windows» на отдельную флешку.')
        return info
    if meta.get("archs") and not archs:
        info["why"] = tr('Образ для процессоров ARM — такие компьютеры с этой флешки не загружаются.')
        return info
    try:
        r = imageinfo._Reader(iso)
        fs = imageinfo._FS(r)
    except Exception:  # noqa: BLE001
        info["why"] = tr('Не удалось прочитать образ')
        return info
    try:
        def real(path):
            """Путь внутри образа с настоящим регистром букв: boot/bcd → /boot/BCD."""
            cur, out = "/", ""
            for part in path.strip("/").split("/"):
                hit = next((n for n in fs.names(cur) if n.lower() == part.lower()), None)
                if hit is None:
                    return ""
                out += "/" + hit
                cur = out
            return out
        files = {"bootmgr": real("bootmgr"), "bcd": real("boot/bcd"), "sdi": real("boot/boot.sdi"),
                 "wim": real("sources/boot.wim"), "efi": real("efi/boot/bootx64.efi"),
                 "ebcd": real("efi/microsoft/boot/bcd")}
        # оригинальный образ Microsoft: установщик setup.exe и install.* без чужих загрузчиков
        # (у сборок и «гибридных» образов — свои меню, живые среды WinPE, большие boot.wim)
        alien = any(real(x) for x in ("grldr", "menu.lst", "isolinux", "syslinux", "boot/grub",
                                       "efi/boot/grubx64.efi", "efi/grub"))
        has_setup = bool(real("setup.exe")) and any(real("sources/" + n) for n in
                                                     ("install.wim", "install.esd", "install.swm"))
        wim_mb = (fs.file_size(files["wim"].lstrip("/")) or 0) >> 20 if files["wim"] else 0
    finally:
        r.close()
    if not (files["bcd"] and files["sdi"] and files["wim"]):
        info["why"] = tr('В образе нет загрузочных файлов установщика Windows.')
        return info
    if alien or not has_setup or wim_mb > 1100 or not files["efi"] or "x64" not in info["archs"]:
        info["why"] = NOT_ORIGINAL()
        info["single"] = True          # такой образ можно записать на отдельную флешку
        return info
    info.update(kind="windows", ok=True, files=files, windows=True)
    return info
