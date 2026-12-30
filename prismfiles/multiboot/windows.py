"""Windows: загрузочный раздел (родной загрузчик Windows + boot.wim с запуском Prism), запасной wimboot."""
import os
import re
import shutil
import subprocess

from PySide6.QtCore import QThread, Signal

from ..i18n import tr


CONSOLE = 'if [ "$prism_keepvideo" != 1 ]; then terminal_output console; fi'


_ISO_PATH = re.compile(r"^/[A-Za-z0-9._+/-]+$")    # пути внутри образа идут в команды GRUB без кавычек


def _msg(text):
    """Сообщение для echo "…" в меню GRUB."""
    return grub_str(text.replace('"', "'"))


def _win_entry(rel, info, n, title, au):
    f = info["files"]
    if not all(_ISO_PATH.match(f.get(x) or "") for x in ("bcd", "sdi", "wim")) or \
            (f.get("bootmgr") and not _ISO_PATH.match(f["bootmgr"])):
        return ""
    t = grub_str(title)
    iso = grub_str("/" + rel.replace("\\", "/").lstrip("/"))
    pm = "/" + DIR
    parts = []
    if f.get("bootmgr"):
        parts.append(f"newc:bootmgr:(loop){f['bootmgr']}")
    parts += [f"newc:BCD:(loop){f['bcd']}", f"newc:boot.sdi:(loop){f['sdi']}", f"newc:boot.wim:(loop){f['wim']}",
              f"newc:winpeshl.ini:{pm}/winpe/winpeshl.ini", f"newc:prismmb.cmd:{pm}/winpe/prismmb.cmd",
              f"newc:prismmount64.exe:{pm}/winpe/prismmount64.exe",
              f"newc:prismmount32.exe:{pm}/winpe/prismmount32.exe", f"newc:prismiso.txt:{pm}/win/{n}.txt"]
    if au:
        parts.append(f"newc:prismau.xml:{pm}/win/{n}-au.xml")
    rd = " ".join(parts)
    msg = tr('Для установки Windows в режиме UEFI откройте на компьютере окно «Мультизагрузочная флешка» в '
             'Prism Files: оно подготовит загрузочный раздел. Если раздел мал — подготовьте флешку заново.')
    msg = _msg(msg)
    aup = f"{pm}/win/{n}-au.xml" if au else ""
    wait = _msg(tr('Загружаю установщик Windows — это может занять 1–3 минуты…'))
    fail = _msg(tr('Prism Files: установщик Windows не запустился. Сфотографируйте этот экран — выше написана '
                   'причина.'))
    native = _msg(tr('Запускаю установщик Windows…'))
    return (f'menuentry "{t}" {{\n'
            f'  set prism_iso="{iso}"\n  set prism_au="{aup}"\n  set prism_pe=""\n'
            f'  save_env -f {pm}/grubenv prism_iso prism_au prism_pe\n'   # какой образ выбран — читает prismmb.cmd в Windows
            f'  if [ "$grub_platform" = "efi" ]; then\n'
            # основной путь: родной загрузчик Windows с загрузочного раздела (как на обычной флешке Windows);
            # в boot.wim там уже добавлен наш prismmb.cmd, который подключает выбранный ISO
            f'    if [ -f ($esp)/EFI/Microsoft/Boot/bootmgfw.efi -a -f ($esp)/sources/boot.wim ]; then\n'
            f'      echo "{native}"\n'
            f'      set root=$esp\n'                   # GRUB передаёт загрузчику раздел $root
            # вернуть экран в режим прошивки: в режиме графического меню GRUB Windows рисует полосами;
            # пункт меню «Режим экрана для Windows» оставляет режим меню (на части ноутбуков прошивка при
            # переходе в текст ставит низкое разрешение, и Windows рисуется крупно и не помещается)
            f'      {CONSOLE}\n'
            f'      chainloader ($esp)/EFI/Microsoft/Boot/bootmgfw.efi\n'
            f'      boot\n'
            f'      echo "{fail}"\n      sleep 60\n'
            f'    elif [ -f ($esp)/EFI/prism/wimboot.efi ]; then\n'
            f'      echo "{wait}"\n'
            f'      set root=$esp\n'
            f'      terminal_output console\n'          # сообщения wimboot видны только в текстовом режиме
            f'      echo ""\n'
            f'      chainloader ($esp)/EFI/prism/wimboot.efi gui\n'
            f'      boot\n'
            f'      echo "Prism Files: the Windows installer did not start. Take a photo of this screen."\n'
            f'      sleep 60\n'
            f'    else\n      echo "{msg}"\n      sleep 20\n    fi\n'
            f'  elif [ -f ($esp)/bootmgr -a -f ($esp)/boot/BCD -a -f ($esp)/sources/boot.wim ]; then\n'
            f'    echo "{native}"\n'
            f'    insmod ntldr\n    set root=$esp\n'
            f'    ntldr ($esp)/bootmgr\n    boot\n'
            f'    echo "{fail}"\n    sleep 60\n'
            f'  else\n    set isofile="{iso}"\n    loopback loop "$isofile"\n'
            f'    echo "{wait}"\n'
            f'    linux16 {pm}/wimboot gui\n'
            f'    if initrd16 {rd}; then boot; fi\n'
            f'    echo "{fail}"\n    sleep 60\n  fi\n}}\n')


def _pe_entry(rel, info):
    """Пункт меню для WinPE Стрельца: его же загрузчик Windows с загрузочного раздела (меню версий — его BCD)."""
    t = grub_str(info["title"])
    iso = grub_str("/" + rel.replace("\\", "/").lstrip("/"))
    pm = "/" + DIR
    msg = _msg(tr('Откройте на компьютере окно «Мультизагрузочная флешка» в Prism Files: оно подготовит '
                  'загрузочный раздел. Если раздел мал — подготовьте флешку заново.'))
    fail = _msg(tr('Prism Files: WinPE не запустился. Сфотографируйте этот экран — выше написана причина.'))
    return (f'menuentry "{t}" {{\n'
            f'  set prism_iso="{iso}"\n  set prism_au=""\n  set prism_pe="1"\n'
            f'  save_env -f {pm}/grubenv prism_iso prism_au prism_pe\n'   # какой ISO подключить — читает prismmb.cmd
            f'  if [ "$grub_platform" = "efi" ]; then\n'
            f'    if [ -f ($esp)/EFI/sstr/bootmgfw.efi -a -f ($esp)/EFI/sstr/BCD ]; then\n'
            f'      set root=$esp\n      {CONSOLE}\n'
            f'      chainloader ($esp)/EFI/sstr/bootmgfw.efi\n      boot\n'
            f'      echo "{fail}"\n      sleep 60\n'
            f'    else\n      echo "{msg}"\n      sleep 20\n    fi\n'
            f'  elif [ -f ($esp)/SSTR/bootmgr -a -f ($esp)/SSTR/BCD ]; then\n'
            f'    insmod ntldr\n    set root=$esp\n'
            f'    ntldr ($esp)/SSTR/bootmgr\n    boot\n'
            f'    echo "{fail}"\n    sleep 60\n'
            f'  else\n    echo "{msg}"\n    sleep 20\n  fi\n}}\n')


# загрузчик wimboot (проект iPXE, GPL-2.0-or-later) лежит в data/winpe; скачивается, только если его там нет
WIMBOOT_URL = "https://github.com/ipxe/wimboot/releases/download/v2.9.0/wimboot"
WIMBOOT_SHA256 = "5f067ccdc4d084d5bf77b6c853bd0f8402dfc2b4cd1b103d358993ae97fae8e3"
WINPE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "winpe")


def _wimboot_ok(path):
    try:
        with open(path, "rb") as f:
            head = f.read(2)
        return head == b"MZ" and 8192 < os.path.getsize(path) < (4 << 20)
    except OSError:
        return False


def fetch_wimboot():
    """Скачать загрузчик wimboot (проект iPXE, GPL) в кэш. Путь или ''. Выполнять не в главном потоке."""
    import urllib.request
    if _wimboot_ok(os.path.join(WINPE, "wimboot")):
        return os.path.join(WINPE, "wimboot")
    dst = os.path.join(_cache(), "wimboot")
    if _wimboot_ok(dst):
        return dst
    tmp = dst + ".part"
    try:
        req = urllib.request.Request(WIMBOOT_URL, headers={"User-Agent": "prism-files"})
        with urllib.request.urlopen(req, timeout=30) as r, open(tmp, "wb") as f:
            f.write(r.read(8 << 20))
        import hashlib
        if not _wimboot_ok(tmp) or hashlib.sha256(open(tmp, "rb").read()).hexdigest() != WIMBOOT_SHA256:
            os.remove(tmp)
            return ""
        os.replace(tmp, dst)
        return dst
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return ""


def _sync_windows(mount):
    """Положить на флешку файлы для установки Windows. False — если загрузчика wimboot пока нет."""
    pm = os.path.join(mount, DIR)
    wb = os.path.join(pm, "wimboot")
    if not _wimboot_ok(wb):
        src = os.path.join(WINPE, "wimboot")
        if not _wimboot_ok(src):
            src = os.path.join(_cache(), "wimboot")
        if not _wimboot_ok(src):
            return False
        shutil.copyfile(src, wb)
    data = WINPE
    os.makedirs(os.path.join(pm, "winpe"), exist_ok=True)
    for f in ("winpeshl.ini", "prismmb.cmd", "prismmount64.exe", "prismmount32.exe"):
        dst = os.path.join(pm, "winpe", f)
        s = os.path.join(data, f)
        try:
            if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(s) or \
                    open(dst, "rb").read() != open(s, "rb").read():
                shutil.copyfile(s, dst)
        except OSError:
            return False
    return True


GRUBENV = "# GRUB Environment Block\n" + "#" * (1024 - len("# GRUB Environment Block\n"))


def _ensure_grubenv(mount):
    """Блок переменных GRUB (ровно 1024 байта): пункт меню Windows записывает в него, какой образ выбран."""
    p = os.path.join(mount, DIR, "grubenv")
    try:
        if os.path.getsize(p) == 1024:
            return
    except OSError:
        pass
    with open(p, "w", encoding="ascii") as f:
        f.write(GRUBENV)
        f.flush()
        os.fsync(f.fileno())


def sync_esp(mount, items):
    """Для установки Windows в режиме UEFI: wimboot и загрузочные файлы установщика — в корень раздела FAT
    (wimboot в UEFI берёт их оттуда). Возвращает 'ok', 'none', 'small' или 'error'. Долго — не в главном потоке."""
    from .. import imageinfo
    wins = [(p, i) for p, i in items if i.get("windows") and i.get("ok") and "x64" in (i.get("archs") or ["x64"])]
    dev, mnt = esp_of(mount)
    if not dev:
        return "error"
    mounted_here = False
    if not mnt:
        r = subprocess.run(["udisksctl", "mount", "-b", dev, "--no-user-interaction"], capture_output=True,
                           text=True, timeout=30)
        m = re.search(r" at (.+?)\.?$", r.stdout.strip())
        mnt = m.group(1).strip() if m else esp_of(mount)[1]
        mounted_here = bool(mnt)
    if not mnt:
        return "error"
    pes = [(p, i) for p, i in items if i.get("strelec") and i.get("ok")]
    try:
        plain_grub(mnt)
        sync_memtest(mnt)
        res = _sync_esp(mount, wins, mnt, imageinfo)
        res2 = _sync_pe(mount, pes, mnt, imageinfo)
        for bad in ("error", "small"):
            if bad in (res, res2):
                return bad
        return "ok" if "ok" in (res, res2) else res
    finally:
        os.sync()
        # раздел отключаем, чтобы на флешке он был в чистом состоянии: иначе прошивка UEFI
        # может посчитать его повреждённым (ошибка 0x...0a у wimboot)
        if mounted_here:
            subprocess.run(["udisksctl", "unmount", "-b", dev, "--no-user-interaction"], capture_output=True,
                           timeout=30)


WB_FILES = ("boot.wim", "BCD", "boot.sdi", "bootx64.efi", "winpeshl.ini", "prismmb.cmd", "prismmount64.exe",
            "prismmount32.exe")
NATIVE_FILES = ("sources/boot.wim", "boot/BCD", "boot/boot.sdi", "bootmgr", "EFI/Microsoft/Boot/BCD",
                "EFI/Microsoft/Boot/bootmgfw.efi")
WINPE_ADD = ("winpeshl.ini", "prismmb.cmd", "prismmount64.exe", "prismmount32.exe")


def _wimlib():
    return shutil.which("wimlib-imagex")


def _inject(wim):
    """Добавить в boot.wim наш запуск (winpeshl.ini → prismmb.cmd) — тот же, что wimboot подставлял на лету."""
    exe = _wimlib()
    r = subprocess.run([exe, "info", wim], capture_output=True, text=True, timeout=120)
    m = re.search(r"Boot Index:\s*(\d+)", r.stdout)
    idx = m.group(1) if m and m.group(1) != "0" else "2"
    cmds = "".join(f'add "{os.path.join(WINPE, n)}" "/Windows/System32/{n}"\n' for n in WINPE_ADD)
    r = subprocess.run([exe, "update", wim, idx], input=cmds, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise OSError("wimlib: " + (r.stderr or r.stdout).strip()[-300:])


def _iso_walk(fs, d):
    """Все файлы каталога ISO с подкаталогами (пути внутри образа)."""
    for name, e in fs.listdir(d) or []:
        p = d.rstrip("/") + "/" + name
        if (e or {}).get("dir"):
            yield from _iso_walk(fs, p)
        else:
            yield p


def _old_files(pd):
    """Файлы Windows, разложенные на загрузочный раздел в прошлый раз (список в win.json)."""
    import json
    try:
        with open(os.path.join(pd, "win.json"), encoding="utf-8") as fh:
            return _state_files(json.load(fh))
    except (OSError, ValueError, AttributeError):
        return []


def _sync_esp(mount, wins, mnt, imageinfo):
    """Два способа. «native» (если есть wimlib): на загрузочном разделе раскладывается всё как на обычной флешке
    Windows — bootmgr, BCD, boot.sdi, sources/boot.wim с добавленным prismmb.cmd — и грузит родной загрузчик Windows
    (и в UEFI, и в BIOS). Иначе «wimboot»: файлы в корне раздела, их подставляет wimboot."""
    import json
    pd = os.path.join(mnt, "EFI", "prism")
    if not wins:
        _rm(mnt, _old_files(pd) + list(WB_FILES + NATIVE_FILES))   # Windows больше нет — освободить место
        return "none"
    p, info = max(wins, key=lambda t: os.path.getmtime(t[0]))
    f = info["files"]
    mode = "native" if _wimlib() and f.get("efi") else "wimboot"
    want = {"iso": os.path.relpath(p, mount), "size": os.path.getsize(p), "mtime": int(os.path.getmtime(p)),
            "ver": 5, "mode": mode}
    need = [n for n in (NATIVE_FILES if mode == "native" else WB_FILES)
            if n not in ("bootx64.efi", "bootmgr")]
    try:
        with open(os.path.join(pd, "win.json"), encoding="utf-8") as fh:
            old_state = json.load(fh)
            old_state.pop("files", None)
            if old_state == want and all(os.path.exists(os.path.join(mnt, n)) for n in need):
                return "ok"
    except (OSError, ValueError):
        pass
    from ..utils import BUSY_MOUNTS
    BUSY_MOUNTS.add(mnt)
    r = imageinfo._Reader(p)
    try:
        fs = imageinfo._FS(r)
        wim_size = fs.file_size(f["wim"].lstrip("/")) or 0
        old = sum(os.path.getsize(os.path.join(mnt, n)) for n in WB_FILES + NATIVE_FILES
                  if os.path.isfile(os.path.join(mnt, n)))
        if wim_size + (96 << 20) > shutil.disk_usage(mnt).free + old:
            return "small"
        os.makedirs(pd, exist_ok=True)
        _rm(mnt, _old_files(pd))
        _rm(pd, ["win.json"])
        _rm(mnt, WB_FILES + NATIVE_FILES)                  # старое — до копирования, чтобы хватило места
        if mode == "native":
            copies = [(f["wim"], "sources/boot.wim"), (f["bcd"], "boot/BCD"), (f["sdi"], "boot/boot.sdi"),
                      (f.get("ebcd") or f["bcd"], "EFI/Microsoft/Boot/BCD"),
                      (f["efi"], "EFI/Microsoft/Boot/bootmgfw.efi")]
            if f.get("bootmgr"):
                copies.append((f["bootmgr"], "bootmgr"))
            # как на обычной установочной флешке: папки \boot и \efi из ISO целиком — шрифты, графика загрузки,
            # языковые файлы. Без них загрузчик Windows на части компьютеров рисует экран полосами.
            # \efi\boot не берём: там загрузчик меню.
            seen = {d.lower() for _s, d in copies}
            if f.get("bootmgr"):
                bm_efi = next((n for n in fs.names("/") if n.lower() == "bootmgr.efi"), "")
                if bm_efi:
                    copies.append(("/" + bm_efi, "bootmgr.efi"))
                    seen.add("bootmgr.efi")
            for top in ("boot", "efi"):
                for src in _iso_walk(fs, "/" + next((n for n in fs.names("/") if n.lower() == top), top)):
                    rel = src.lstrip("/")
                    if rel.lower().startswith("efi/boot/") or rel.lower() in seen:
                        continue
                    seen.add(rel.lower())
                    copies.append((src, rel))
        else:
            # загрузчик UEFI из самого ISO: тогда wimboot не берёт вариант «_EX» из boot.wim
            copies = [(f["wim"], "boot.wim"), (f.get("ebcd") or f["bcd"], "BCD"), (f["sdi"], "boot.sdi")]
            if f.get("efi"):
                copies.append((f["efi"], "bootx64.efi"))
        for src, dst in copies:
            size = fs.file_size(src.lstrip("/")) or 0
            final = os.path.join(mnt, dst)
            os.makedirs(os.path.dirname(final), exist_ok=True)
            tmp = final + ".part"
            try:
                with open(tmp, "wb") as out:
                    _reserve(out.fileno(), size)
                    off = 0
                    while off < size:
                        chunk = fs.read_file(src.lstrip("/"), limit=16 << 20, offset=off)
                        if not chunk:
                            raise OSError("read " + src)
                        out.write(chunk)
                        off += len(chunk)
                    out.flush()
                    os.fsync(out.fileno())
                if dst.endswith("boot.wim") and mode == "native":
                    _inject(tmp)
                os.replace(tmp, final)
            finally:
                if os.path.exists(tmp):          # не вышло — не оставлять на разделе недописанный файл
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
    except (OSError, subprocess.SubprocessError) as e:
        _mb_log("esp: " + str(e))
        return "error"
    finally:
        r.close()
        BUSY_MOUNTS.discard(mnt)
    if mode == "wimboot":
        for n in WINPE_ADD:
            shutil.copyfile(os.path.join(WINPE, n), os.path.join(mnt, n))
    wb = next((x for x in (os.path.join(WINPE, "wimboot"), os.path.join(_cache(), "wimboot")) if _wimboot_ok(x)), "")
    if wb:                              # запасной путь; без него остаётся основной — загрузчик Windows
        shutil.copyfile(wb, os.path.join(pd, "wimboot.efi"))
    state_p = os.path.join(pd, "win.json")
    try:                                         # файл состояния — целиком или никак
        with open(state_p + ".new", "w", encoding="utf-8") as fh:
            json.dump(dict(want, files=[d for _s, d in copies]), fh)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(state_p + ".new", state_p)
    except OSError as e:
        _mb_log("esp state: " + str(e))
        return "error"
    os.sync()
    return "ok"


PE_STATE = "sstr.json"

# memtest86+ (GPL-2.0) из пакета системы memtest86+: x64.efi — для UEFI, x64.bin — для BIOS (linux16).
# С версии 8 пакет ставит один файл /boot/mt86+x64: он и программа UEFI, и ядро для linux16 — годится для обоих
MEMTEST_SRC = {"memtest.efi": ("/boot/memtest86+x64.efi", "/usr/lib/memtest86+/memtest86+x64.efi", "/boot/mt86+x64"),
               "memtest.bin": ("/boot/memtest86+x64.bin", "/usr/lib/memtest86+/memtest86+x64.bin",
                               "/boot/memtest86+.bin", "/boot/mt86+x64")}


def memtest_source(name):
    """Файл memtest86+ системы для memtest.efi (нужна программа UEFI: «MZ» в начале) или memtest.bin
    (нужно ядро, которое понимает linux16: «HdrS» по смещению 0x202), или ''."""
    for c in MEMTEST_SRC.get(name, ()):
        try:
            with open(c, "rb") as f:
                head = f.read(0x206)
        except OSError:
            continue
        if (name == "memtest.efi" and head[:2] == b"MZ") or (name == "memtest.bin" and head[0x202:0x206] == b"HdrS"):
            return c
    return ""


def sync_memtest(mnt):
    """Положить memtest86+ на загрузочный раздел (если пакет установлен в системе); копируется, только если изменился."""
    pd = os.path.join(mnt, "EFI", "prism")
    done = False
    for name in MEMTEST_SRC:
        src = memtest_source(name)
        if not src:
            continue
        dst = os.path.join(pd, name)
        try:
            if os.path.isfile(dst) and os.path.getsize(dst) == os.path.getsize(src):
                with open(src, "rb") as a, open(dst, "rb") as b:
                    if a.read() == b.read():
                        done = True
                        continue
            os.makedirs(pd, exist_ok=True)
            shutil.copyfile(src, dst + ".part")
            os.replace(dst + ".part", dst)
            done = True
        except OSError:
            pass
    return done


def _copy_iso_file(fs, src, final):
    """Скопировать файл из ISO на раздел: сначала во временный .part, место под файл — заранее."""
    size = fs.file_size(src.lstrip("/")) or 0
    os.makedirs(os.path.dirname(final), exist_ok=True)
    tmp = final + ".part"
    with open(tmp, "wb") as out:
        _reserve(out.fileno(), size)
        off = 0
        while off < size:
            chunk = fs.read_file(src.lstrip("/"), limit=16 << 20, offset=off)
            if not chunk:
                raise OSError("read " + src)
            out.write(chunk)
            off += len(chunk)
        out.flush()
        os.fsync(out.fileno())
    return tmp


def _sync_pe(mount, pes, mnt, imageinfo):
    """WinPE Стрельца на загрузочном разделе — так же, как на его собственной флешке:
    \\SSTR\\ (bootmgr, BCD, boot.sdi, все .wim) для BIOS и \\EFI\\sstr\\ (загрузчик Windows со своим BCD) для UEFI.
    Загрузчик Windows берёт BCD из своей же папки, поэтому файлы Стрельца не мешают файлам установщика Windows.
    В каждый .wim добавлен наш шаг: Pecmd Стрельца первым делом запускает winpeshl, а тот — prismmb.cmd,
    который подключает ISO с флешки; там Стрелец находит папку SSTR со своими программами."""
    import json
    pd = os.path.join(mnt, "EFI", "prism")
    state_p = os.path.join(pd, PE_STATE)
    try:
        with open(state_p, encoding="utf-8") as fh:
            old_state = json.load(fh)
    except (OSError, ValueError):
        old_state = {}
    old_files = _state_files(old_state)
    if not isinstance(old_state, dict):
        old_state = {}
    if not pes:
        if old_files:
            _rm(mnt, old_files)
            _rm(pd, [PE_STATE])
        return "none"
    if not _wimlib():
        return "error"
    p, info = max(pes, key=lambda t: os.path.getmtime(t[0]))
    f = info["files"]
    want = {"iso": os.path.relpath(p, mount), "size": os.path.getsize(p), "mtime": int(os.path.getmtime(p)),
            "ver": 1}
    cmp = dict(old_state)
    cmp.pop("files", None)
    if cmp == want and old_files and all(os.path.exists(os.path.join(mnt, n)) for n in old_files):
        return "ok"
    from ..utils import BUSY_MOUNTS
    BUSY_MOUNTS.add(mnt)
    r = imageinfo._Reader(p)
    copies = []
    try:
        fs = imageinfo._FS(r)
        sd = f["dir"]
        copies = [(f["bootmgr"], "SSTR/bootmgr"), (f["bcd"], "SSTR/BCD"), (f["sdi"], "SSTR/boot.sdi")]
        copies += [(w, "SSTR/" + os.path.basename(w)) for w in f["wims"]]
        for d in f.get("dirs") or []:
            copies += [(x, "SSTR/" + x[len(sd) + 1:]) for x in _iso_walk(fs, d)]
        if f.get("efi") and f.get("ebcd"):
            copies.append((f["efi"], "EFI/sstr/bootmgfw.efi"))
            copies += [(x, "EFI/sstr/" + x[len(f["emb"]) + 1:]) for x in _iso_walk(fs, f["emb"])]
            # языковые файлы самого загрузчика: имя .mui — по имени .efi
            for x in _iso_walk(fs, f["eboot"]) if f.get("eboot") else []:
                parts = x[len(f["eboot"]) + 1:].split("/")
                if len(parts) == 2 and parts[1].lower() == "bootx64.efi.mui":
                    copies.append((x, f"EFI/sstr/{parts[0]}/bootmgfw.efi.mui"))
        need = sum(fs.file_size(src.lstrip("/")) or 0 for src, _d in copies)
        old = sum(os.path.getsize(os.path.join(mnt, n)) for n in old_files if os.path.isfile(os.path.join(mnt, n)))
        if need + (32 << 20) > shutil.disk_usage(mnt).free + old:
            return "small"
        os.makedirs(pd, exist_ok=True)
        _rm(pd, [PE_STATE])
        _rm(mnt, old_files)
        for src, dst in copies:
            final = os.path.join(mnt, dst)
            tmp = final + ".part"
            try:
                tmp = _copy_iso_file(fs, src, final)
                if dst.lower().endswith(".wim"):
                    _inject(tmp)
                os.replace(tmp, final)
            finally:
                if os.path.exists(tmp):          # не вышло — не оставлять на разделе недописанный файл
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
    except (OSError, subprocess.SubprocessError) as e:
        _mb_log("pe: " + str(e))
        return "error"
    finally:
        r.close()
        BUSY_MOUNTS.discard(mnt)
    try:                                         # файл состояния — целиком или никак
        with open(state_p + ".new", "w", encoding="utf-8") as fh:
            json.dump(dict(want, files=[d for _s, d in copies]), fh)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(state_p + ".new", state_p)
    except OSError as e:
        _mb_log("pe state: " + str(e))
        return "error"
    os.sync()
    return "ok"


class _EspSync(QThread):
    done = Signal(str)

    def __init__(self, mount, items):
        super().__init__()
        self.mount, self.items = mount, items

    def run(self):
        import traceback
        _mb_log("esp: обновление загрузочного раздела для " + self.mount)
        try:
            res = sync_esp(self.mount, self.items)
        except Exception:  # noqa: BLE001
            _mb_log("esp: " + traceback.format_exc())
            res = "error"
        _mb_log("esp: итог " + str(res))
        self.done.emit(res)


class _Fetch(QThread):
    finished_ok = Signal(bool)

    def run(self):
        self.finished_ok.emit(bool(fetch_wimboot()))


# Имена из соседних частей — в конце файла: функции обращаются к ним только при вызове,
# так части могут ссылаться друг на друга без круговых импортов.
from .common import DIR, _cache, _mb_log, _reserve, _rm, _state_files, grub_str  # noqa: E402,F401
from .grub import plain_grub  # noqa: E402,F401
from .usb import esp_of  # noqa: E402,F401
