"""Флешка: разделы, подготовка (GRUB для BIOS и UEFI), настройки, копирование образов."""
import os
import re
import shutil
import subprocess

from PySide6.QtCore import QThread, Signal

from ..i18n import tr


PREP_SCRIPT = r"""
set -u
dev="$1"
fail() { echo "PRISM_FAIL $1"; umount "$em" 2>/dev/null; rmdir "$em" 2>/dev/null; exit 4; }
em=$(mktemp -d /tmp/prism-mbefi.XXXX)
for p in $(lsblk -lnpo NAME "$dev"); do umount "$p" 2>/dev/null; done
for p in $(lsblk -lnpo NAME "$dev"); do findmnt -rn -S "$p" >/dev/null 2>&1 && fail busy; done   # не отключился — не стираем
mib=$(( $(blockdev --getsize64 "$dev") / 1048576 ))
esp=66
[ "$mib" -ge 7000 ] && esp=1400          # место для установщика Windows в режиме UEFI
[ "$mib" -ge 14000 ] && esp=3072         # и для WinPE (Стрелец: все его .wim — около 1,6 ГБ)
[ $(( mib - esp - 2 )) -ge 256 ] || fail small     # размер проверяем до того, как что-то стереть
echo "PRISM_STEP partition"
wipefs -a "$dev" >/dev/null 2>&1 || fail wipefs
printf 'label: dos\n,%sM,7,*\n,,ef\n' $(( mib - esp - 2 )) | sfdisk --quiet "$dev" || fail sfdisk
partprobe "$dev" 2>/dev/null; udevadm settle 2>/dev/null; sleep 2
p1=$(lsblk -lnpo NAME,TYPE "$dev" | awk '$2=="part"{print $1; exit}')
p2=$(lsblk -lnpo NAME,TYPE "$dev" | awk '$2=="part"{n++; if(n==2){print $1; exit}}')
[ -n "$p1" ] && [ -n "$p2" ] || fail nopart
for p in $(lsblk -lnpo NAME "$dev"); do umount "$p" 2>/dev/null; done
echo "PRISM_STEP format"
mkfs.exfat -n PRISMBOOT "$p1" >/dev/null 2>&1 || fail mkexfat
if [ "$esp" -gt 100 ]; then mkfs.vfat -F 32 -n PRISM_EFI "$p2" >/dev/null 2>&1 || fail mkfs
else mkfs.vfat -n PRISM_EFI "$p2" >/dev/null 2>&1 || fail mkfs; fi
echo "PRISM_STEP grub"
mount "$p2" "$em" || fail mountefi
mkdir -p "$em/boot/grub"
# без shim: подписанная связка Ubuntu (shim + grubx64) не умеет передать загрузку Windows
grub-install --target=x86_64-efi --removable --no-nvram --no-uefi-secure-boot --efi-directory="$em" \
     --boot-directory="$em/boot" --force >/dev/null 2>&1 || \
grub-install --target=x86_64-efi --removable --no-nvram --efi-directory="$em" --boot-directory="$em/boot" \
     --force >/dev/null 2>&1 || echo "PRISM_WARN uefi"
grub-install --target=i386-pc --boot-directory="$em/boot" --force "$dev" >/dev/null 2>&1 || echo "PRISM_WARN bios"
cat > "$em/boot/grub/grub.cfg" <<'CFG'
set esp=$root
insmod part_msdos
insmod exfat
insmod fat
insmod regexp
# сначала — первый раздел той же флешки, с которой запущен GRUB: если подключено несколько подготовленных
# флешек, меню и образы должны быть свои, а не с соседней
set data=
regexp --set=1:pdisk '^([^,]+),' "$root"
if [ -n "$pdisk" -a -f ($pdisk,msdos1)/prism-multiboot/menu.cfg ]; then set data=$pdisk,msdos1; fi
if [ -z "$data" ]; then search --no-floppy --set=data --file /prism-multiboot/menu.cfg; fi
if [ -n "$data" ]; then
  set root=$data
  configfile ($data)/prism-multiboot/menu.cfg
else
  echo "Prism Files: menu not found"
  sleep 10
fi
CFG
sync
umount "$em"; rmdir "$em"
echo "PRISM_DONE $p1"
"""


# ------------------------------------------------------------------ флешка
def _lsblk(dev):
    import json
    try:
        out = subprocess.run(["lsblk", "-J", "-b", "-p", "-o", "NAME,LABEL,FSTYPE,MOUNTPOINT,SIZE,UUID", dev],
                             capture_output=True, text=True, timeout=5).stdout
        return json.loads(out).get("blockdevices", [])
    except Exception:  # noqa: BLE001
        return []


def parts_of(dev):
    res = []
    for d in _lsblk(dev):
        for c in d.get("children") or []:
            res.append(c)
    return res


def data_part(dev):
    """Раздел с образами, если флешка уже подготовлена: dict lsblk или None."""
    for c in parts_of(dev):
        if (c.get("label") or "") == DATA_LABEL and (c.get("fstype") or "") == "exfat":
            return c
    return None


def mount_data(dev):
    """Подключить раздел с образами (без прав администратора). Путь или ''."""
    c = data_part(dev)
    if c is None:
        return ""
    if c.get("mountpoint"):
        return c["mountpoint"]
    r = subprocess.run(["udisksctl", "mount", "-b", c["name"], "--no-user-interaction"], capture_output=True,
                       text=True, timeout=30)
    m = re.search(r" at (.+?)\.?$", r.stdout.strip())
    if m:
        return m.group(1).strip()
    c = data_part(dev)
    return (c or {}).get("mountpoint") or ""


def tools_missing():
    need = {"mkfs.exfat": "exfatprogs", "mkfs.vfat": "dosfstools", "grub-install": "grub2-common",
            "sfdisk": "fdisk", "wipefs": "util-linux", "wimlib-imagex": "wimtools"}
    pk = [pkg for prog, pkg in need.items() if not shutil.which(prog)]
    if not os.path.isdir("/usr/lib/grub/x86_64-efi"):
        pk.append("grub-efi-amd64-bin")
    if not os.path.isdir("/usr/lib/grub/i386-pc"):
        pk.append("grub-pc-bin")
    from .windows import MEMTEST_SRC, memtest_source
    if not any(memtest_source(n) for n in MEMTEST_SRC):
        pk.append("memtest86+")            # пункт «Проверка оперативной памяти» в меню флешки
    return sorted(set(pk))


def esp_of(mount):
    """Загрузочный раздел FAT той же флешки: (устройство, точка подключения или '')."""
    dev = ""
    try:
        with open("/proc/self/mounts", encoding="utf-8") as f:
            for line in f:
                a = line.split()
                if len(a) > 1 and a[1].replace("\\040", " ") == mount:
                    dev = a[0]
    except OSError:
        return "", ""
    if not dev:
        return "", ""
    try:
        disk = subprocess.run(["lsblk", "-no", "PKNAME", dev], capture_output=True, text=True,
                              timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "", ""
    for c in parts_of("/dev/" + disk) if disk else []:
        if (c.get("label") or "") == EFI_LABEL:
            return c["name"], c.get("mountpoint") or ""
    return "", ""


# ------------------------------------------------------------------ настройки флешки и автообновление
DEFAULTS = {"auto": True, "others": True}


def stick_settings(mount):
    """Настройки хранятся на самой флешке — работают на любом компьютере с Prism Files."""
    import json
    s = dict(DEFAULTS)
    try:
        with open(os.path.join(mount, DIR, "settings.json"), encoding="utf-8") as f:
            s.update({k: bool(v) for k, v in json.load(f).items() if k in DEFAULTS})
    except (OSError, ValueError, AttributeError):
        pass
    return s


def save_settings(mount, st):
    import json
    os.makedirs(os.path.join(mount, DIR), exist_ok=True)
    tmp = os.path.join(mount, DIR, "settings.json.new")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({k: bool(st.get(k, v)) for k, v in DEFAULTS.items()}, f)
    os.replace(tmp, os.path.join(mount, DIR, "settings.json"))


def mounted_sticks():
    """Подключённые разделы мультизагрузочных флешек (точки подключения)."""
    out = []
    try:
        with open("/proc/self/mounts", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) > 2 and parts[2] == "exfat":
                    mnt = parts[1].replace("\\040", " ")
                    if os.path.isfile(os.path.join(mnt, DIR, "menu.cfg")):
                        out.append(mnt)
    except OSError:
        pass
    return out


# ------------------------------------------------------------------ фоновые задачи
class Preparer(QThread):
    finished_all = Signal(bool, str)
    step = Signal(str)

    def _fail(self, text):
        _mb_log("prepare: " + str(text))
        self.finished_all.emit(False, text)

    def __init__(self, disk):
        super().__init__()
        self.disk = disk                 # словарь из usbwriter.usb_disks(): путь, размер, серийный номер
        self.dev = disk["path"]

    def run(self):
        try:
            from ..usbwriter import disk_guard
            p = subprocess.Popen(["pkexec", "bash", "-c", disk_guard(self.disk) + PREP_SCRIPT, "bash", self.dev],
                                 stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True)
        except OSError as e:
            self._fail(str(e))
            return
        fail, warns, done = "", [], False
        for line in p.stdout:
            line = line.strip()
            if line.startswith("PRISM_STEP "):
                self.step.emit(line.split()[1])
            elif line.startswith("PRISM_FAIL "):
                fail = line.split()[1]
            elif line.startswith("PRISM_WARN "):
                warns.append(line.split()[1])
            elif line.startswith("PRISM_DONE"):
                done = True
        code = p.wait()
        if code in (126, 127) and not fail:
            self._fail(tr('Отменено: пароль администратора не введён'))
            return
        if fail or not done:
            msgs = {"mkexfat": tr('Не удалось создать раздел exFAT (нужен пакет exfatprogs)'),
                    "sfdisk": tr('Не удалось разметить флешку'), "wipefs": tr('Флешка занята другой программой'),
                    "nopart": tr('Система не увидела новые разделы — выньте флешку и вставьте снова')}
            from ..usbwriter import guard_text
            msgs.update({k: guard_text(k) for k in ("devchanged", "small")})
            msgs["busy"] = tr('Флешку не удалось отключить — закройте программы, которые её используют, и повторите.')
            self._fail(msgs.get(fail, tr('Ошибка подготовки флешки') + f" ({fail or code})"))
            return
        note = ""
        if "uefi" in warns:
            note += tr('Загрузка с UEFI не добавлена (нужен пакет grub-efi-amd64-bin). ')
        if "bios" in warns:
            note += tr('Загрузка с BIOS не добавлена (нужен пакет grub-pc-bin).')
        self.finished_all.emit(True, note)


class Copier(QThread):
    progress = Signal(object, object, int, int, str)   # байт сделано, всего, номер файла, файлов, имя
    finished_all = Signal(bool, str)

    def __init__(self, files, dest):
        super().__init__()
        self.files, self.dest = list(files), dest
        self._stop = False

    def stop(self):
        self._stop = True

    def _fail(self, text):
        _mb_log("copy: " + str(text))
        self.finished_all.emit(False, text)

    def run(self):
        from ..utils import BUSY_MOUNTS, mount_of
        mroot = mount_of(self.dest)[0]
        BUSY_MOUNTS.add(mroot)
        try:
            self._run()
        finally:
            BUSY_MOUNTS.discard(mroot)

    def _run(self):
        total = sum(os.path.getsize(f) for f in self.files) or 1
        done = 0
        os.makedirs(self.dest, exist_ok=True)
        for n, f in enumerate(self.files, 1):
            out = os.path.join(self.dest, os.path.basename(f))
            if os.path.isdir(out) or os.path.islink(out):        # на месте образа — папка или ссылка: не трогаем
                self._fail(f"{os.path.basename(f)}: " + tr('на флешке на этом месте папка или ссылка'))
                return
            part = out + ".part"
            name = os.path.basename(f)
            try:
                with open(f, "rb") as src, open(part, "wb") as dst:
                    _reserve(dst.fileno(), os.path.getsize(f))   # место сразу — файл ляжет одним куском
                    k = 0
                    while True:
                        if self._stop:
                            raise InterruptedError
                        buf = src.read(8 << 20)
                        if not buf:
                            break
                        dst.write(buf)
                        k += 1
                        if k % 8 == 0:           # каждые 64 МБ — на флешку, а не в кэш: скорость и время честные
                            dst.flush()
                            os.fdatasync(dst.fileno())
                            try:
                                os.posix_fadvise(src.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
                            except (AttributeError, OSError):
                                pass
                        done += len(buf)
                        self.progress.emit(done, total, n, len(self.files), name)
                    dst.flush()
                    os.fsync(dst.fileno())
                    if dst.tell() != os.path.getsize(f):         # образ изменился, пока копировали
                        raise OSError(0, tr('размер образа изменился во время копирования'))
                os.replace(part, out)
            except InterruptedError:
                try:
                    os.remove(part)
                except OSError:
                    pass
                self._fail(tr('Отменено'))
                return
            except OSError as e:
                try:
                    os.remove(part)
                except OSError:
                    pass
                self._fail(f"{name}: {e.strerror or e}")
                return
        self.finished_all.emit(True, "")


# Имена из соседних частей — в конце файла: функции обращаются к ним только при вызове,
# так части могут ссылаться друг на друга без круговых импортов.
from .common import DATA_LABEL, DIR, EFI_LABEL, _mb_log, _reserve  # noqa: E402,F401
