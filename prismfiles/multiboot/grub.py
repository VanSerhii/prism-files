"""GRUB 2.06 для UEFI (официальные пакеты Ubuntu), сборка загрузчика, тема меню."""
import os
import shutil
import subprocess

from ..i18n import tr


GRUB_EFI_LIB = "/usr/lib/grub/x86_64-efi"
GRUB_PLAIN_VER = "3"      # 3: GRUB 2.06 (в 2.12+ графика меню на части ноутбуков не выводится)
GRUB_EFI_MODS = ("part_msdos", "part_gpt", "fat", "exfat", "normal", "configfile", "search", "search_fs_file",
                 "search_fs_uuid", "search_label", "test", "echo", "loadenv", "regexp", "probe", "chain", "loopback",
                 "iso9660", "udf", "efi_gop", "gfxterm", "font", "sleep", "linux", "ls", "cat", "halt",
                 "reboot", "minicmd")
# Официальные пакеты Ubuntu 22.04 с GRUB 2.06 (размер и SHA256 — со страниц packages.ubuntu.com).
# В GRUB 2.12 и новее графическое меню на части ноутбуков (Lenovo IdeaPad и др.) не выводится в UEFI.
GRUB206_DEBS = (
    ("pool/main/g/grub2-unsigned/grub-efi-amd64-bin_2.06-2ubuntu14.8_amd64.deb", 1679332,
     "e5de80509d6832ec985a4da01e1f3c6670cc8a55c4061b4b05d5f4732278cc10"),
    ("pool/main/g/grub2/grub-common_2.06-2ubuntu7.2_amd64.deb", 2214076,
     "5fd12ab56ec05a396095089778c5cef1885f59d87df4bc4a64aea4c0f13a3ea0"),
)
UBUNTU_MIRRORS = ("http://archive.ubuntu.com/ubuntu/", "http://mirrors.kernel.org/ubuntu/")


def _deb_extract(deb, dest):
    """Распаковать .deb: через dpkg-deb, а если его нет — сами (ar + tar)."""
    if shutil.which("dpkg-deb"):
        r = subprocess.run(["dpkg-deb", "-x", deb, dest], capture_output=True, timeout=120)
        if r.returncode == 0:
            return
    import tarfile
    import io
    with open(deb, "rb") as f:
        data = f.read()
    if data[:8] != b"!<arch>\n":
        raise OSError("не .deb")
    off = 8
    while off + 60 <= len(data):
        name = data[off:off + 16].decode(errors="replace").strip().rstrip("/")
        size = int(data[off + 48:off + 58].decode().strip())
        body = data[off + 60:off + 60 + size]
        off += 60 + size + (size & 1)
        if name.startswith("data.tar"):
            with tarfile.open(fileobj=io.BytesIO(body), mode="r:*") as t:
                t.extractall(dest, filter="data")
            return
    raise OSError("в .deb нет data.tar")


def grub206():
    """GRUB 2.06 для UEFI: (папка модулей, grub-mkimage, grub-mkfont) или None. Скачивается один раз (около 4 МБ)
    из архива Ubuntu, проверяется по SHA256 и хранится в кеше программы."""
    import hashlib
    import urllib.request
    root = _cache_dir("grub-2.06")
    lib = os.path.join(root, "x", "usr", "lib", "grub", "x86_64-efi")
    mk = os.path.join(root, "x", "usr", "bin", "grub-mkimage")
    mf = os.path.join(root, "x", "usr", "bin", "grub-mkfont")
    if os.path.isfile(os.path.join(root, "ok")) and os.path.isfile(os.path.join(lib, "kernel.img")):
        return lib, mk, mf
    os.makedirs(root, exist_ok=True)
    for path, size, sha in GRUB206_DEBS:
        deb = os.path.join(root, os.path.basename(path))
        good = False
        for base in UBUNTU_MIRRORS:
            try:
                with urllib.request.urlopen(base + path, timeout=30) as r:
                    data = r.read(size + 1)
            except OSError as e:
                _mb_log(f"grub 2.06: {base}{path}: {e}")
                continue
            got = hashlib.sha256(data).hexdigest()
            _mb_log(f"grub 2.06: {base}{path}: {len(data)} байт, sha256 {got}")
            if len(data) == size and got == sha:
                with open(deb, "wb") as f:
                    f.write(data)
                good = True
                break
        if not good:
            _mb_log(f"grub 2.06: не удалось скачать или не совпала SHA256: {os.path.basename(path)}")
            return None
        _deb_extract(deb, os.path.join(root, "x"))
        os.remove(deb)
    if not (os.path.isfile(os.path.join(lib, "kernel.img")) and os.access(mk, os.X_OK)):
        return None
    with open(os.path.join(root, "ok"), "w") as f:
        f.write("2.06\n")
    return lib, mk, mf


def plain_grub(mnt):
    """Загрузчик меню для UEFI — обычный GRUB 2.06 без shim, собранный grub-mkimage, без прав администратора.
    Подписанная связка Ubuntu (shim + grubx64.efi) не передаёт загрузку Windows, а GRUB 2.12+ на части ноутбуков
    не показывает графику. Если GRUB 2.06 скачать не удалось — берётся GRUB системы. Один раз на флешку."""
    boot = os.path.join(mnt, "EFI", "BOOT")
    mark = os.path.join(mnt, "EFI", "prism", "grub-plain")
    have = ""
    try:
        with open(mark) as f:
            have = f.read().strip()
    except OSError:
        pass
    if have == GRUB_PLAIN_VER or not os.path.isdir(boot):
        return
    try:
        g = grub206()
    except Exception as e:  # noqa: BLE001
        g = None
        _mb_log("grub 2.06: " + str(e))
    if g:
        lib, mk, ver = g[0], g[1], GRUB_PLAIN_VER
    elif have:
        return          # обычный GRUB уже стоит; 2.06 попробуем скачать в следующий раз, ничего не трогая
    else:
        lib, mk, ver = GRUB_EFI_LIB, shutil.which("grub-mkimage"), "2"   # 2.06 придёт со следующим разом
        if not mk or not os.path.isdir(lib):
            return
    moddir = os.path.join(mnt, "boot", "grub", "x86_64-efi")
    try:
        mods = [m for m in GRUB_EFI_MODS if os.path.exists(os.path.join(lib, m + ".mod"))]
        tmp = os.path.join(boot, "prism.tmp")
        r = subprocess.run([mk, "-O", "x86_64-efi", "-d", lib, "-p", "/boot/grub", "-o", tmp] + mods,
                           capture_output=True, text=True, timeout=120)
        if r.returncode != 0 or not os.path.getsize(tmp):
            raise OSError("grub-mkimage: " + (r.stderr or "").strip()[-200:])
        # модули на флешке — той же версии, что и загрузчик
        for x in (moddir + ".new", moddir + ".old"):
            if os.path.isdir(x) and (x.endswith(".new") or os.path.isdir(moddir)):
                shutil.rmtree(x)                    # остатки прошлой прерванной замены
        if os.path.isdir(moddir + ".old"):          # прошлая замена прервалась без модулей — вернуть прежние
            os.rename(moddir + ".old", moddir)
        shutil.copytree(lib, moddir + ".new", ignore=shutil.ignore_patterns("*.efi", "*.img", "*.signed",
                                                                             "monolithic", "*.module"))
        if not os.path.isfile(os.path.join(moddir + ".new", "normal.mod")):
            raise OSError("grub: normal.mod missing in " + lib)
        target = next((os.path.join(boot, n) for n in os.listdir(boot) if n.lower() == "bootx64.efi"),
                      os.path.join(boot, "BOOTX64.EFI"))
        if not os.path.isfile(target) and os.path.isfile(target + ".old"):
            os.replace(target + ".old", target)     # прошлая замена прервалась без загрузчика — вернуть прежний
        # загрузчик и модули меняются вместе: GRUB с модулями другой версии не запускает меню.
        # Прежние модули и загрузчик держим рядом, пока не встанут новые, и при ошибке возвращаем
        had_mod, had_efi = os.path.isdir(moddir), os.path.isfile(target)
        if had_mod:
            os.rename(moddir, moddir + ".old")
        if had_efi:
            os.replace(target, target + ".old")
        try:
            os.rename(moddir + ".new", moddir)
            os.replace(tmp, target)
        except OSError:
            if os.path.isdir(moddir) and had_mod:
                shutil.rmtree(moddir, ignore_errors=True)
            if had_mod and os.path.isdir(moddir + ".old"):
                os.rename(moddir + ".old", moddir)
            if had_efi and os.path.isfile(target + ".old"):
                os.replace(target + ".old", target)
            raise
        for x in (moddir + ".old", target + ".old"):
            if os.path.isdir(x):
                shutil.rmtree(x, ignore_errors=True)
            elif os.path.isfile(x):
                os.remove(x)
        if os.path.isdir(moddir + ".214"):          # копия от ручной проверки
            shutil.rmtree(moddir + ".214")
        for n in os.listdir(boot):
            if n.lower() in ("grubx64.efi", "mmx64.efi", "fbx64.efi", "grub.cfg", "bootx64.csv", "bootx64.efi.214"):
                os.remove(os.path.join(boot, n))
        os.makedirs(os.path.dirname(mark), exist_ok=True)
        with open(mark, "w") as f:
            f.write(ver + "\n")
    except (OSError, subprocess.SubprocessError) as e:
        try:
            os.remove(os.path.join(boot, "prism.tmp"))
        except OSError:
            pass
        _mb_log("multiboot grub: " + str(e))


THEME_VER = "2"
FONT_RANGE = "0x20-0x7e,0xa0-0x24f,0x400-0x4ff,0x2010-0x2027,0x2190-0x2193,0x2022,0x2026,0x203a,0x2713,0x25b8"


def _pf2_name(path):
    """Имя шрифта из файла .pf2 (по нему тема GRUB ссылается на шрифт)."""
    import struct
    with open(path, "rb") as f:
        data = f.read(4096)
    off = 0
    while off + 8 <= len(data):
        tag, ln = data[off:off + 4], struct.unpack(">I", data[off + 4:off + 8])[0]
        if tag == b"NAME":
            return data[off + 8:off + 8 + ln].split(b"\0")[0].decode(errors="replace")
        if tag == b"CHIX":
            break
        off += 8 + ln
    return ""


def _sys_font(style):
    try:
        r = subprocess.run(["fc-match", "-f", "%{file}", f"sans-serif:style={style}"], capture_output=True,
                           text=True, timeout=10)
        if r.returncode == 0 and os.path.isfile(r.stdout.strip()):
            return r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf"):
        if os.path.isfile(f):
            return f
    return ""


def _make_fonts(tdir):
    """Шрифты GRUB с кириллицей (grub-mkfont из системного шрифта). Возвращает {размер: имя} или {}."""
    mkf = shutil.which("grub-mkfont")
    if not mkf:
        g = os.path.join(_cache_dir("grub-2.06"), "x", "usr", "bin", "grub-mkfont")
        mkf = g if os.access(g, os.X_OK) else ""
    src = _sys_font("Regular")
    out = {}
    if not mkf or not src:
        return out
    for size in (16, 24):
        dst = os.path.join(tdir, f"font{size}.pf2")
        if not os.path.isfile(dst):
            try:
                subprocess.run([mkf, "-s", str(size), "-r", FONT_RANGE, "-o", dst, src], capture_output=True,
                               timeout=60)
            except (OSError, subprocess.SubprocessError):
                pass
        if os.path.isfile(dst):
            name = _pf2_name(dst)
            if name:
                out[size] = name
    return out


def _draw_background(path, w=1920, h=1080):
    """Фон меню: тёмный градиент, мягкие свечения и призма, раскладывающая луч в радугу. Без кода — только Qt."""
    from PySide6.QtGui import (QImage, QPainter, QLinearGradient, QRadialGradient, QColor, QPolygonF, QFont,
                               QPen, QBrush)
    from PySide6.QtCore import QPointF, QRectF
    img = QImage(w, h, QImage.Format.Format_RGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    k = h / 768.0                                  # масштаб относительно 1024×768
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, QColor("#0a0f1e"))
    g.setColorAt(1, QColor("#1a1030"))
    p.fillRect(0, 0, w, h, g)
    for cx, cy, r, col in ((w * 0.82, h * 0.16, 420 * k, QColor(40, 140, 255, 70)),
                           (w * 0.10, h * 0.95, 460 * k, QColor(150, 60, 220, 60))):
        rg = QRadialGradient(cx, cy, r)
        rg.setColorAt(0, col)
        c2 = QColor(col)
        c2.setAlpha(0)
        rg.setColorAt(1, c2)
        p.fillRect(0, 0, w, h, rg)
    # призма вверху справа: белый луч входит слева, радуга выходит вправо
    tx, ty, ts = w * 0.80, h * 0.07, 120.0 * k
    tri = QPolygonF([QPointF(tx, ty), QPointF(tx - ts * 0.58, ty + ts), QPointF(tx + ts * 0.58, ty + ts)])
    hit = QPointF(tx - ts * 0.30, ty + ts * 0.52)
    p.setPen(QPen(QColor(255, 255, 255, 150), 3 * k))
    p.drawLine(QPointF(w * 0.50, ty + ts * 0.80), hit)
    out = QPointF(tx + ts * 0.26, ty + ts * 0.58)
    cols = ["#ff4d4d", "#ff9f40", "#ffe14d", "#4dd67a", "#4db8ff", "#7a6bff", "#c66bff"]
    for n, c in enumerate(cols):
        col = QColor(c)
        col.setAlpha(120)
        p.setPen(QPen(col, 5 * k))
        p.drawLine(out, QPointF(w, ty + ts * 0.30 + n * 16 * k))
    p.setPen(QPen(QColor(255, 255, 255, 200), 2 * k))
    p.setBrush(QBrush(QColor(255, 255, 255, 28)))
    p.drawPolygon(tri)
    # название
    f = QFont()
    f.setPixelSize(int(46 * k))
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("#ffffff"))
    p.drawText(QRectF(w * 0.12, h * 0.10, w * 0.6, 60 * k), 0x0081, "Prism Files")
    f.setPixelSize(int(20 * k))
    f.setBold(False)
    p.setFont(f)
    p.setPen(QColor("#9aa6c4"))
    p.drawText(QRectF(w * 0.12, h * 0.10 + 62 * k, w * 0.6, 30 * k), 0x0081, tr('Мультизагрузочная флешка'))
    p.end()
    if not img.save(path, "PNG"):
        raise OSError("png")


def _box_png(path, rgba):
    """Кусочек рамки выделения пункта (GRUB собирает рамку из 9 картинок)."""
    import struct
    import zlib
    w = h = 8
    raw = b"".join(b"\0" + bytes(rgba) * w for _ in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def _ensure_theme(mount):
    """Тема меню загрузки на флешке: фон, шрифты с кириллицей, рамка выделения, подсказки. True — тема есть."""
    from .. import i18n
    tdir = os.path.join(mount, DIR, "theme")
    stamp = THEME_VER + ":" + str(getattr(i18n, "LANG", ""))
    try:
        with open(os.path.join(tdir, "ver")) as f:
            if f.read().strip() == stamp and os.path.isfile(os.path.join(tdir, "theme.txt")):
                return True
    except OSError:
        pass
    try:
        os.makedirs(tdir, exist_ok=True)
        for old in ("font14.pf2", "font20.pf2"):       # шрифты прежней темы
            try:
                os.remove(os.path.join(tdir, old))
            except OSError:
                pass
        fonts = _make_fonts(tdir)
        big = fonts.get(24) or "Unifont Regular 16"
        small = fonts.get(16) or big
        try:
            _draw_background(os.path.join(tdir, "background.png"))
            bg = 'desktop-image: "background.png"\n'
        except Exception:  # noqa: BLE001
            bg = ""
        for part in ("c", "n", "s", "e", "w", "ne", "nw", "se", "sw"):
            _box_png(os.path.join(tdir, f"select_{part}.png"), (70, 150, 255, 90))
        q = lambda t: t.replace('"', "'")  # noqa: E731
        hint = q(tr('↑ ↓ — выбор   •   Enter — запуск   •   E — изменить   •   C — командная строка'))
        tmo = q(tr('Автоматический запуск через %d с'))
        theme = (f'title-text: ""\n{bg}desktop-color: "#0d1020"\nterminal-font: "{big}"\n\n'
                 '+ boot_menu {\n  left = 12%\n  top = 30%\n  width = 76%\n  height = 54%\n'
                 f'  item_font = "{big}"\n  selected_item_font = "{big}"\n'
                 '  item_color = "#c9d1e3"\n  selected_item_color = "#ffffff"\n'
                 '  item_height = 44\n  item_padding = 16\n  item_spacing = 6\n'
                 '  selected_item_pixmap_style = "select_*.png"\n  scrollbar = false\n}\n\n'
                 '+ label {\n  left = 12%\n  top = 88%\n  width = 76%\n  height = 24\n  align = "center"\n'
                 f'  font = "{small}"\n  color = "#7f8aa3"\n  text = "{hint}"\n}}\n\n'
                 '+ label {\n  id = "__timeout__"\n  left = 12%\n  top = 92%\n  width = 76%\n  height = 24\n'
                 f'  align = "center"\n  font = "{small}"\n  color = "#5f6a83"\n  text = "{tmo}"\n}}\n')
        with open(os.path.join(tdir, "theme.txt"), "w", encoding="utf-8") as f:
            f.write(theme)
        if bg and fonts:                         # иначе попробуем ещё раз при следующей сборке меню
            with open(os.path.join(tdir, "ver"), "w") as f:
                f.write(stamp + "\n")
        return True
    except OSError as e:
        _mb_log("multiboot theme: " + str(e))
        return False


# Имена из соседних частей — в конце файла: функции обращаются к ним только при вызове,
# так части могут ссылаться друг на друга без круговых импортов.
from .common import DIR, _cache_dir, _mb_log  # noqa: E402,F401
