"""Общее для мультизагрузочной флешки: метки разделов, папки, мелкие помощники."""
import os
import re


DATA_LABEL = "PRISMBOOT"
EFI_LABEL = "PRISM_EFI"
DIR = "prism-multiboot"
MENU_VER = 19          # меняется, когда меняется устройство меню: флешки с прежним меню обновятся сами
ISO_DIR = "iso"


def _cache():
    d = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "prism-files")
    os.makedirs(d, exist_ok=True)
    return d


def _cache_dir(*parts):
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.path.join(base, "prism-files", *parts)


def _mb_log(text):
    """Журнал мультизагрузки: пишет напрямую в общий журнал, без импорта окна программы (работает из потоков)."""
    from .. import logfile
    logfile.write("multiboot: " + str(text))


def _rm(mnt, names):
    for n in names:
        try:
            os.remove(os.path.join(mnt, n))
        except OSError:
            pass


def _ascii(text):
    """Надпись латиницей для текстового меню."""
    tl = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюяіїєґ",
                  ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s",
                   "t", "u", "f", "h", "ts", "ch", "sh", "sch", "", "y", "", "e", "yu", "ya", "i", "yi", "ye", "g"]))
    out = []
    for c in text.replace("—", "-").replace("–", "-").replace("«", "").replace("»", "").replace("…", "..."):
        lo = c.lower()
        if lo in tl:
            t = tl[lo]
            out.append(t.capitalize() if c != lo else t)
        elif ord(c) < 128:
            out.append(c)
        else:      # буквы с надстрочными знаками (польский, немецкий, турецкий…) — без знаков
            import unicodedata
            special = {"ł": "l", "Ł": "L", "ß": "ss", "ı": "i", "İ": "I", "ø": "o", "Ø": "O", "æ": "ae", "œ": "oe"}
            base = special.get(c) or "".join(x for x in unicodedata.normalize("NFKD", c) if ord(x) < 128)
            out.append(base)
    return "".join(out)


def _safe_name(path):
    """Имя образа Windows только из латиницы: его читает командная строка установщика."""
    d, name = os.path.split(path)
    tl = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюяіїєґ",
                  ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s",
                   "t", "u", "f", "h", "ts", "ch", "sh", "sch", "", "y", "", "e", "yu", "ya", "i", "yi", "ye", "g"]))
    safe = "".join(tl.get(c.lower(), c).capitalize() if c.isupper() and c.lower() in tl else tl.get(c, c)
                   for c in name)
    safe = re.sub(r"[^A-Za-z0-9._ ()+-]", "_", safe)
    if safe == name:
        return path
    new = os.path.join(d, safe)
    i = 1
    while os.path.exists(new):
        stem, ext = os.path.splitext(safe)
        new = os.path.join(d, f"{stem}_{i}{ext}")
        i += 1
    try:
        os.rename(path, new)
        return new
    except OSError:
        return path


def _reserve(fd, size):
    """Зарезервировать место под файл системным вызовом fallocate. Если файловая система не умеет,
    ничего не делаем (posix_fallocate в таком случае дописывал бы нули по всему файлу — очень медленно)."""
    try:
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        libc.fallocate.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_longlong, ctypes.c_longlong]
        libc.fallocate(fd, 0, 0, size)
    except (OSError, AttributeError):
        pass
