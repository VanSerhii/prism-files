"""Linux: помощник в initrd для casper (образ на exFAT), хранилище изменений."""
import os
import re
import shutil
import subprocess

from PySide6.QtCore import QThread, Signal
from .common import DIR



CASPER_CPIO = "/" + DIR + "/casper.cpio"


PERSIST_DIR = "persist"


def persist_rel(iso_rel):
    """Файл-хранилище изменений для образа: /persist/<имя образа латиницей>.img."""
    stem = os.path.splitext(os.path.basename(iso_rel))[0]
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", _ascii(stem)).strip("_") or "linux"
    return f"{PERSIST_DIR}/{name}.img"


def _casper_lines(k, i, args, persist=None):
    """casper не умеет читать exFAT, поэтому ISO находит наш помощник prismloop из дополнительного initrd:
    он читает служебные записи exFAT и сообщает casper раздел и смещение файла (LIVEMEDIA, LIVEMEDIA_OFFSET)."""
    args = list(args)
    if "boot=casper" not in args:
        args.insert(0, "boot=casper")
    ours = ["prism_uuid=$prism_uuid", '"prism_path=\\"$isofile\\""']
    if persist:     # хранилище изменений: casper найдёт его по метке «writable» (ссылку создаёт 05prism)
        ours += ["persistent", f'"prism_persist=\\"/{persist}\\""']
    if "noprompt" not in args:
        ours.append("noprompt")    # без него при выключении casper ждёт Enter («извлеките носитель») на невидимом экране
    at = next((n for n, a in enumerate(args) if a in ("--", "---")), len(args))   # после «--» ядро не читает
    args = args[:at] + ours + args[at:]
    return ('  probe -u $root --set=prism_uuid\n'
            f'  linux (loop){k} {" ".join(args)}\n'
            f'  initrd (loop){i} {CASPER_CPIO}\n')


def _cpio(entries):
    """Архив cpio (newc) из [(путь, режим, данные или None для каталога)]."""
    out = bytearray()
    for ino, (name, mode, data) in enumerate(entries + [("TRAILER!!!", 0, b"")], 1):
        nb = name.encode() + b"\0"
        data = data or b""
        hdr = "070701" + "".join(f"{v:08X}" for v in (
            ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(nb), 0))
        out += hdr.encode() + nb
        out += b"\0" * ((4 - len(out) % 4) % 4)
        out += data
        out += b"\0" * ((4 - len(out) % 4) % 4)
    return bytes(out)


def _write_casper_cpio(mount):
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "initrd")

    def rd(n):
        with open(os.path.join(base, n), "rb") as f:
            return f.read()
    # ORDER — порядок шагов casper-premount (в casper их два: 10driver_updates и 20iso_scan); наш — первым
    data = _cpio([("prism", 0o40755, None), ("scripts", 0o40755, None),
                  ("scripts/casper-premount", 0o40755, None),
                  ("prism/prismloop", 0o100755, rd("prismloop")),
                  ("scripts/casper-premount/05prism", 0o100755, rd("05prism")),
                  ("scripts/casper-premount/ORDER", 0o100644, rd("ORDER"))])
    dst = os.path.join(mount, CASPER_CPIO.lstrip("/"))
    try:
        with open(dst, "rb") as f:
            if f.read() == data:
                return
    except OSError:
        pass
    with open(dst + ".new", "wb") as f:
        f.write(data)
    os.replace(dst + ".new", dst)


class _Persist(QThread):
    """Создать файл-хранилище изменений: нули на всю длину (файл ложится одним куском и читается из initrd
    напрямую с раздела), затем файловая система ext4 с меткой «writable»."""
    progress = Signal(int, int)
    done = Signal(str)

    def __init__(self, mount, rel, size):
        super().__init__()
        self.mount, self.rel, self.size, self._stop = mount, rel, size, False

    def stop(self):
        self._stop = True

    def run(self):
        from ..utils import BUSY_MOUNTS
        full = os.path.join(self.mount, self.rel)
        tmp = full + ".part"
        BUSY_MOUNTS.add(self.mount)
        try:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            zero = bytes(16 << 20)
            with open(tmp, "wb") as f:
                _reserve(f.fileno(), self.size)
                done = 0
                while done < self.size:
                    if self._stop:
                        raise InterruptedError
                    n = min(len(zero), self.size - done)
                    f.write(zero[:n])
                    done += n
                    if done % (256 << 20) < n:
                        f.flush()
                        os.fdatasync(f.fileno())
                    self.progress.emit(done >> 20, self.size >> 20)
                f.flush()
                os.fsync(f.fileno())
            mk = shutil.which("mkfs.ext4") or "/sbin/mkfs.ext4"
            r = subprocess.run([mk, "-F", "-q", "-L", "writable", "-E", "nodiscard", tmp], capture_output=True,
                               text=True, timeout=600)
            if r.returncode != 0:
                raise OSError((r.stderr or r.stdout).strip()[-300:] or "mkfs.ext4")
            os.replace(tmp, full)
            os.sync()
            self.done.emit("")
        except InterruptedError:
            self.done.emit("stop")
        except (OSError, subprocess.SubprocessError) as e:
            self.done.emit(str(e) or "error")
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            BUSY_MOUNTS.discard(self.mount)


# Имена из соседних частей — в конце файла: функции обращаются к ним только при вызове,
# так части могут ссылаться друг на друга без круговых импортов.
from .common import _ascii, _reserve  # noqa: E402,F401
