# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Запись образа ISO / IMG на флешку — как «Восстановить образ диска» в «Дисках» GNOME.

Показываем только съёмные USB-диски (системный диск выбрать нельзя), предупреждаем, что всё
на флешке будет стёрто, пишем через pkexec dd (система спросит пароль администратора) и тут же
сверяем записанное с образом по SHA-256 — одним запросом пароля."""
import hashlib
import json
import os
import re
import shutil
import subprocess

from PySide6.QtCore import Qt, QThread, Signal, QSize
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QProgressBar, QCheckBox)

from . import icons
from .csd import CsdDialog
from .i18n import tr
from .utils import human_size

GREEN, RED = "#2ec27e", "#e01b24"


def available():
    return bool(shutil.which("pkexec") and shutil.which("dd") and shutil.which("lsblk"))


def usb_disks():
    """Съёмные USB-диски целиком: [{path, size, name, mounts:[...]}]."""
    try:
        out = subprocess.run(["lsblk", "-J", "-b", "-p", "-o", "NAME,SIZE,MODEL,VENDOR,SERIAL,TRAN,RM,HOTPLUG,TYPE,MOUNTPOINT"],
                             capture_output=True, text=True, timeout=5).stdout
        devs = json.loads(out).get("blockdevices", [])
    except Exception:  # noqa: BLE001
        return []
    res = []
    for d in devs:
        if d.get("type") != "disk" or (d.get("tran") or "") != "usb":
            continue
        if not (d.get("rm") in (True, "1", 1) or d.get("hotplug") in (True, "1", 1)):
            continue
        mounts = []

        def walk(n):
            if n.get("mountpoint"):
                mounts.append((n["name"], n["mountpoint"]))
            for c in n.get("children") or []:
                walk(c)
        walk(d)
        if any(m in ("/", "/boot", "/boot/efi", "/home") for _n, m in mounts):
            continue                       # системный диск на USB — не трогаем
        name = " ".join(x for x in ((d.get("vendor") or "").strip(), (d.get("model") or "").strip()) if x)
        res.append({"path": d["name"], "size": int(d.get("size") or 0), "name": name or d["name"], "mounts": mounts,
                    "serial": (d.get("serial") or "").strip()})
    return res


def disk_guard(disk, min_bytes=0):
    """Начало привилегированного скрипта: ещё раз, уже после ввода пароля, проверить, что /dev/… — та же самая
    флешка, которую выбрали в окне: целый USB-диск того же размера и с тем же серийным номером, без системных
    папок. Пока спрашивали пароль, флешку могли вынуть, а её имя — отдать другому диску. При несовпадении
    скрипт ничего не трогает и пишет PRISM_FAIL devchanged."""
    import shlex
    q = shlex.quote
    return (f"_gdev={q(disk['path'])}; _gsize={int(disk.get('size') or 0)}; _gser={q(disk.get('serial') or '')}\n"
            "_gfail() { echo \"PRISM_FAIL $1\"; exit 5; }\n"
            "[ -b \"$_gdev\" ] || _gfail devchanged\n"
            "[ \"$(lsblk -dno TYPE \"$_gdev\" 2>/dev/null | tr -d ' ')\" = disk ] || _gfail devchanged\n"
            "[ \"$(lsblk -dno TRAN \"$_gdev\" 2>/dev/null | tr -d ' ')\" = usb ] || _gfail devchanged\n"
            "[ \"$(blockdev --getsize64 \"$_gdev\" 2>/dev/null)\" = \"$_gsize\" ] || _gfail devchanged\n"
            "if [ -n \"$_gser\" ]; then\n"
            "  [ \"$(lsblk -dno SERIAL \"$_gdev\" 2>/dev/null | sed 's/^ *//;s/ *$//')\" = \"$_gser\" ] || _gfail devchanged\n"
            "fi\n"
            # все точки подключения всех разделов (у одного раздела их может быть несколько)
            "for _gp in $(lsblk -lnpo NAME \"$_gdev\" 2>/dev/null); do\n"
            "  while IFS= read -r _gm; do case \"$_gm\" in\n"
            "    /|/boot|/boot/*|/efi|/home|/home/*|/usr|/usr/*|/var|/var/*|/etc|/etc/*|/opt|/opt/*|/srv|/srv/*|/root|/root/*)"
            " _gfail devchanged;;\n"
            "  esac; done < <(findmnt -rn -S \"$_gp\" -o TARGET 2>/dev/null)\n"
            "done\n"
            f"[ \"$_gsize\" -ge {int(min_bytes)} ] || _gfail small\n")


def guard_text(code):
    """Сообщение для PRISM_FAIL из disk_guard или ''."""
    return {"devchanged": tr('Флешка изменилась, пока шёл запрос пароля (её вынули или подключили другую). '
                             'Ничего не записано — выберите флешку заново.'),
            "small": tr('Флешка слишком маленькая для этого способа записи.')}.get(code, "")


def image_disks(path):
    """Все физические диски, на которых лежит файл: {'/dev/sdc'} (целые диски, не разделы); пусто — не удалось
    выяснить (сетевая папка, облако и т. п.). Для LVM, RAID и шифрованных разделов берутся все диски под ними,
    для образа, подключённого через loop, — диск, где лежит сам файл образа.
    Нужно, чтобы не дать стереть флешку, на которой лежит образ или домашняя папка."""
    found, seen = set(), set()

    def visit_file(fn, depth):
        try:
            st = os.stat(os.path.realpath(fn))
            key = (os.major(st.st_dev), os.minor(st.st_dev))
        except OSError:
            return
        if key in seen or depth > 8:
            return
        seen.add(key)
        visit_node(os.path.realpath(f"/sys/dev/block/{key[0]}:{key[1]}"), depth)

    def visit_node(node, depth):
        if depth > 8 or not os.path.exists(node):
            return
        if os.path.exists(os.path.join(node, "partition")):      # …/block/sdc/sdc1 → sdc
            visit_node(os.path.dirname(node), depth + 1)
            return
        slaves = os.path.join(node, "slaves")
        try:
            kids = sorted(os.listdir(slaves)) if os.path.isdir(slaves) else []
        except OSError:
            kids = []
        if kids:                                                  # dm, md: все диски под ним
            for k in kids:
                visit_node(os.path.realpath(os.path.join(slaves, k)), depth + 1)
            return
        loop = os.path.join(node, "loop", "backing_file")
        if os.path.exists(loop):
            try:
                with open(loop, encoding="utf-8") as fh:
                    visit_file(fh.read().strip(), depth + 1)
            except OSError:
                pass
            return
        found.add("/dev/" + os.path.basename(node))

    visit_file(path, 0)
    return found


def image_disk(path):
    """Один диск, на котором лежит файл ('' — не удалось выяснить). Для показа; для защиты — image_disks."""
    d = image_disks(path)
    return sorted(d)[0] if d else ""


def _list_iso(path):
    """Список файлов внутри ISO. 7z читает и UDF (у образов Windows ISO9660-часть почти пустая)."""
    for cmd in (["7z", "l", "-ba", path], ["7zz", "l", "-ba", path], ["bsdtar", "-tf", path],
                ["isoinfo", "-i", path, "-f"]):
        if not shutil.which(cmd[0]):
            continue
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout
        except Exception:  # noqa: BLE001
            continue
        if out.strip():
            return out
    return ""


def is_windows_iso(path):
    """Установочный образ Windows? (смотрим внутрь образа, без монтирования)"""
    try:
        from . import imageinfo
        return imageinfo.identify(path)["family"] == "windows"
    except Exception:  # noqa: BLE001
        n = os.path.basename(path).lower()
        return "win" in n and any(x in n for x in ("7", "8", "10", "11", "server"))


def windows_tools():
    """Что есть для записи Windows: {'base': bool, 'wim': bool, 'bios': bool, 'missing': [...]}"""
    base_need = ("sfdisk", "mkfs.vfat", "rsync", "mount", "wipefs")
    missing = [x for x in base_need if not shutil.which(x)]
    wim = bool(shutil.which("wimlib-imagex"))
    bios = bool(shutil.which("grub-install")) and os.path.isdir("/usr/lib/grub/i386-pc")
    return {"base": not missing, "wim": wim, "bios": bios, "missing": missing,
            "ntfs": bool(shutil.which("mkfs.ntfs")), "uefi_grub": os.path.isdir("/usr/lib/grub/x86_64-efi")}


# Скрипт записи Windows-образа (выполняется одним вызовом pkexec — пароль спрашивается один раз).
# Способ «файлы на FAT32»: один раздел FAT32 (MBR, загрузочный) — его видят
# и UEFI, и (с GRUB) старые BIOS. install.wim больше 4 ГБ режем на части .swm (FAT32 не хранит
# файлы > 4 ГБ), для Windows 7 добавляем загрузчик UEFI из install.wim, для BIOS ставим GRUB,
# который запускает bootmgr.
WIN_SCRIPT = r"""
set -u
iso="$1"; dev="$2"; label="$3"; want_bios="$4"; unattend="${5:-}"; stopf="${6:-}"
step() { echo "PRISM_STEP $1"; }
fail() { echo "PRISM_FAIL $1"; cleanup; exit 4; }
im=$(mktemp -d /tmp/prism-iso.XXXX); um=$(mktemp -d /tmp/prism-usb.XXXX); em=$(mktemp -d /tmp/prism-esp.XXXX)
tmpw=""; bdi=""; old_ratio=""; old_strict=""
um_safe() { timeout 20 umount "$1" 2>/dev/null || umount -l "$1" 2>/dev/null; }
cleanup() { um_safe "$em"; um_safe "$um"; umount "$im" 2>/dev/null
            rmdir "$em" "$um" "$im" 2>/dev/null; [ -n "$tmpw" ] && rm -rf "$tmpw"
            if [ -n "$bdi" ]; then echo "$old_ratio" > "$bdi/max_ratio" 2>/dev/null
                                  echo "$old_strict" > "$bdi/strict_limit" 2>/dev/null; fi; }
LIM=4294967295
# «Остановить»: программа (без прав администратора) создаёт файл-флажок, а этот сторож
# останавливает всю группу процессов записи; ловушка ниже размонтирует всё и выходит
trap 'echo "PRISM_FAIL stopped"; cleanup; exit 5' TERM
exec 3<&0
( stopall() { echo "PRISM_STOPPING"; kill -TERM -- -$$ 2>/dev/null; pkill -TERM -P $$ 2>/dev/null; exit 0; }
  chan=1; alive=0
  while kill -0 $$ 2>/dev/null; do
    if [ "$chan" = 1 ]; then
      if IFS= read -r -t 1 cmd <&3; then
        [ "$cmd" = hi ] && alive=1
        [ "$cmd" = stop ] && stopall
      elif [ $? -le 128 ]; then
        [ "$alive" = 1 ] && stopall                # программа закрылась — канал оборвался
        chan=0                                     # канала нет — остаётся файл-флажок
      fi
    else
      sleep 1
    fi
    [ -n "$stopf" ] && [ -e "$stopf" ] && stopall
  done ) &
watch=$!
step unmount
for p in $(lsblk -lnpo NAME "$dev"); do umount "$p" 2>/dev/null; done
# Не копить в памяти гигабайты для медленной флешки: тогда «Остановить» срабатывает сразу,
# ход записи честный, а в конце не надо долго ждать, пока данные из памяти дойдут до флешки
mm=$(lsblk -dno MAJ:MIN "$dev" 2>/dev/null | tr -d ' ')
if [ -n "$mm" ] && [ -w "/sys/class/bdi/$mm/max_ratio" ]; then
  bdi="/sys/class/bdi/$mm"; old_ratio=$(cat "$bdi/max_ratio"); old_strict=$(cat "$bdi/strict_limit" 2>/dev/null || echo 0)
  echo 1 > "$bdi/strict_limit" 2>/dev/null
  if [ -w "$bdi/max_bytes" ]; then echo 50331648 > "$bdi/max_bytes" 2>/dev/null || echo 1 > "$bdi/max_ratio"
  else echo 1 > "$bdi/max_ratio" 2>/dev/null; fi
fi
step mount
mount -o loop,ro "$iso" "$im" || fail mountiso
echo "PRISM_SIZE $(du -sb "$im" 2>/dev/null | cut -f1)"
# --- что внутри: большие файлы решают, как размечать флешку
wim=""; for f in "$im"/sources/install.wim "$im"/sources/install.esd "$im"/sources/INSTALL.WIM "$im"/sources/INSTALL.ESD; do
  [ -f "$f" ] && { wim="$f"; break; }; done
wimbig=0; [ -n "$wim" ] && [ "$(stat -c %s "$wim")" -gt "$LIM" ] && wimbig=1
other=$(find "$im/" -type f -size +4194303k ! -iname 'install.wim' ! -iname 'install.esd' 2>/dev/null | head -1)
layout=fat
if [ -n "$other" ]; then layout=ntfs; fi
if [ "$layout" = fat ] && [ "$wimbig" = 1 ]; then
  command -v wimlib-imagex >/dev/null || fail needwim
  case "$wim" in *.esd|*.ESD)
    # сжатый install.esd не делится напрямую — переводим во временный install.wim
    need=$(( $(stat -c %s "$wim") * 2 ))
    for d in /var/tmp /tmp; do
      fr=$(df -B1 --output=avail "$d" 2>/dev/null | tail -1 | tr -dc 0-9)
      if [ -n "$fr" ] && [ "$fr" -gt "$need" ]; then tmpw=$(mktemp -d "$d/prism-wim.XXXX"); break; fi
    done
    [ -n "$tmpw" ] || layout=ntfs ;;
  esac
fi
echo "PRISM_LAYOUT $layout"
if [ "$layout" = ntfs ]; then command -v mkfs.ntfs >/dev/null || fail needntfs; fi
step partition
wipefs -a "$dev" >/dev/null 2>&1 || fail wipefs
if [ "$layout" = fat ]; then
  printf 'label: dos\n,,c,*\n' | sfdisk --quiet "$dev" || fail sfdisk
else
  mib=$(( $(blockdev --getsize64 "$dev") / 1048576 ))
  printf 'label: dos\n,%sM,7,*\n,,ef\n' $(( mib - 66 )) | sfdisk --quiet "$dev" || fail sfdisk
fi
partprobe "$dev" 2>/dev/null; udevadm settle 2>/dev/null; sleep 2
part=$(lsblk -lnpo NAME,TYPE "$dev" | awk '$2=="part"{print $1; exit}')
esp=$(lsblk -lnpo NAME,TYPE "$dev" | awk '$2=="part"{n++; if(n==2){print $1; exit}}')
[ -n "$part" ] || fail nopart
for p in $(lsblk -lnpo NAME "$dev"); do umount "$p" 2>/dev/null; done
step format
if [ "$layout" = fat ]; then
  # кластер побольше — меньше служебных записей в таблицу FAT, запись на флешку быстрее
  psz=$(blockdev --getsize64 "$part" 2>/dev/null || echo 0); cl=""
  if [ "$psz" -ge 8589934592 ]; then cl="-s 64"; elif [ "$psz" -ge 2147483648 ]; then cl="-s 16"; fi
  mkfs.vfat -F 32 -S 512 $cl -n "$label" "$part" >/dev/null 2>&1 || mkfs.vfat -F 32 -n "$label" "$part" >/dev/null || fail mkfs
  mount -o noatime "$part" "$um" || fail mountusb
else
  mkfs.ntfs -Q -F -L "$label" "$part" >/dev/null 2>&1 || fail mkntfs
  mkfs.vfat -n UEFI_BOOT "$esp" >/dev/null 2>&1 || fail mkfs
  mount -t ntfs3 "$part" "$um" 2>/dev/null || mount -t ntfs-3g "$part" "$um" || fail mountusb
fi
step copy
if [ "$layout" = fat ] && [ "$wimbig" = 1 ]; then
  rsync -rt --no-perms --no-owner --no-group --inplace --whole-file --info=name1,progress2 --exclude=/sources/install.wim --exclude=/sources/install.esd \
        --exclude=/sources/INSTALL.WIM --exclude=/sources/INSTALL.ESD "$im/" "$um/" || fail copy
  src="$wim"
  if [ -n "$tmpw" ]; then
    step exportwim
    wimlib-imagex export "$wim" all "$tmpw/install.wim" --compress=LZX 2>&1 || fail export
    src="$tmpw/install.wim"
  fi
  step splitwim
  wimlib-imagex split "$src" "$um/sources/install.swm" 3800 2>&1 || fail split
else
  rsync -rt --no-perms --no-owner --no-group --inplace --whole-file --info=name1,progress2 "$im/" "$um/" || fail copy
fi
# настройки установки (autounattend.xml): без проверок TPM, локальный пользователь и т. д.
if [ -n "$unattend" ] && [ -f "$unattend" ]; then cp "$unattend" "$um/autounattend.xml" || fail unattend; fi
step sync
sync
# Windows 7 x64: в ISO нет efi/boot/bootx64.efi — берём загрузчик UEFI из install.wim
if [ -d "$um/efi" ] && [ ! -e "$um/efi/boot/bootx64.efi" ] && [ -n "$wim" ] && command -v wimlib-imagex >/dev/null; then
  step efi
  t=$(mktemp -d)
  if wimlib-imagex extract "$wim" 1 /Windows/Boot/EFI/bootmgfw.efi --dest-dir="$t" --no-acls >/dev/null 2>&1; then
    mkdir -p "$um/efi/boot" && cp "$t/bootmgfw.efi" "$um/efi/boot/bootx64.efi"
  fi
  rm -rf "$t"
fi
# NTFS: UEFI не читает NTFS — маленький раздел FAT с GRUB, который передаёт загрузку Windows
if [ "$layout" = ntfs ]; then
  step efi
  if [ -d /usr/lib/grub/x86_64-efi ] && mount "$esp" "$em"; then
    if grub-install --target=x86_64-efi --removable --no-nvram --efi-directory="$em" --boot-directory="$em/boot" \
         --force >/dev/null 2>&1; then
      mkdir -p "$em/boot/grub"
      tag="prism-usb-$(date +%s%N).tag"; : > "$um/$tag"
      printf 'insmod part_msdos\ninsmod ntfs\nsearch --no-floppy --file --set=root /%s\nchainloader /efi/boot/bootx64.efi\nboot\n' "$tag" > "$em/boot/grub/grub.cfg"
      echo "PRISM_WARN secureboot"
    else
      echo "PRISM_WARN uefi"
    fi
    umount "$em"
  else
    echo "PRISM_WARN uefi"
  fi
fi
# загрузка для BIOS: GRUB запускает загрузчик образа — bootmgr (Windows) или grldr (сборки на grub4dos)
if [ "$want_bios" = 1 ] || [ "$layout" = ntfs ]; then
  ldr=""; for f in bootmgr BOOTMGR grldr GRLDR ntldr NTLDR; do [ -f "$um/$f" ] && { ldr="$f"; break; }; done
  if [ -n "$ldr" ] && command -v grub-install >/dev/null && [ -d /usr/lib/grub/i386-pc ]; then
    step bios
    if grub-install --target=i386-pc --boot-directory="$um/boot" --force "$dev" >/dev/null 2>&1; then
      mkdir -p "$um/boot/grub"
      printf 'insmod part_msdos\ninsmod ntfs\ninsmod fat\nntldr /%s\nboot\n' "$ldr" > "$um/boot/grub/grub.cfg"
    else
      echo "PRISM_WARN bios"
    fi
  elif [ "$want_bios" = 1 ]; then
    echo "PRISM_WARN bios"
  fi
fi
step finish
sync
[ -n "$watch" ] && kill "$watch" 2>/dev/null
cleanup
echo PRISM_DONE
"""




# ------------------------------------------------------------------ сколько реально записано на флешку
def dev_written(dev):
    """Байт, записанных на устройство с момента подключения (/sys/block/*/stat, доступно без root).
    Это то, что физически ушло на флешку, а не в кэш памяти — по нему считаем честный прогресс."""
    name = os.path.basename(os.path.realpath(dev))
    try:
        with open(f"/sys/block/{name}/stat") as f:
            return int(f.read().split()[6]) * 512
    except Exception:  # noqa: BLE001
        return None


def fmt_time(sec):
    sec = max(0, int(sec))
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def fmt_dur(sec):
    """Длительность словами: «35 мин», «1 ч 20 мин»."""
    m = max(1, int(round(sec / 60)))
    return tr('{0} ч {1} мин').format(m // 60, m % 60) if m >= 60 else tr('{0} мин').format(m)


class _BaseWriter(QThread):
    progress = Signal(int, str, object)  # промилле (0…1000, −1 — не менять), текст, байт сделано (или None)
    phase = Signal(str)                  # ключ этапа для полосы шагов
    log = Signal(str, str)               # вид (step|file|info|warn|error), текст — для журнала
    finished_all = Signal(bool, str)     # успех, сообщение

    def __init__(self):
        super().__init__()
        self.proc = None
        self._stop = False
        import tempfile
        self.stop_dir = tempfile.mkdtemp(prefix="prism-stop-")    # 0700 — флажок может создать только мы
        self.stop_file = os.path.join(self.stop_dir, "stop")

    def cleanup_stop(self):
        try:
            if os.path.exists(self.stop_file):
                os.remove(self.stop_file)
            os.rmdir(self.stop_dir)
        except OSError:
            pass

    def stop(self):
        self._stop = True
        self.log.emit("warn", tr('Отправляю команду остановки…'))
        try:
            if self.proc is not None and self.proc.stdin is not None:
                self.proc.stdin.write(b"stop\n")      # сторож в скрипте администратора остановит запись
                self.proc.stdin.flush()
        except (OSError, ValueError):
            pass
        try:
            open(self.stop_file, "w").close()      # запасной способ — файл-флажок
            os.chmod(self.stop_dir, 0o755)
        except OSError:
            pass
        if self.proc is not None and self.proc.poll() is None:
            try:
                self.proc.terminate()
            except Exception:  # noqa: BLE001
                pass

    pm_base, pm_span = 0, 1000

    def _emit(self, pm, text, done_b):
        """Промилле внутри своей части полосы (когда запись — лишь часть работы, как у macOS)."""
        self.progress.emit(pm if pm < 0 else self.pm_base + pm * self.pm_span // 1000, text, done_b)

    def _spawn(self, args):
        # stdin — канал для команды «stop»: скрипт администратора слушает его и сам останавливает запись
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     bufsize=0, start_new_session=True)
        try:
            self.proc.stdin.write(b"hi\n")        # «канал жив»: если он потом оборвётся, запись остановится
            self.proc.stdin.flush()
        except (OSError, ValueError):
            pass
        import queue
        import threading
        q = queue.Queue()

        def reader():
            buf = b""
            while True:
                ch = self.proc.stdout.read(256)
                if not ch:
                    break
                buf += ch
                parts = re.split(rb"[\r\n]", buf)
                buf = parts.pop()
                for line in parts:
                    t = line.decode("utf-8", "replace").strip()
                    if t:
                        q.put(t)
            if buf.strip():
                q.put(buf.decode("utf-8", "replace").strip())
            q.put(None)
        threading.Thread(target=reader, daemon=True).start()
        return q

    @staticmethod
    def _lines(q, tick=0.5):
        """Строки вывода; None каждые tick секунд тишины (чтобы обновлять прогресс), конец — StopIteration."""
        import queue
        while True:
            try:
                line = q.get(timeout=tick)
            except queue.Empty:
                yield None
                continue
            if line is None:
                return
            yield line


class Writer(_BaseWriter):
    """Образ «как есть» (dd) и проверка чтением обратно."""
    STEPS = ("prepare", "write", "verify", "done")

    def __init__(self, image, disk, verify):
        super().__init__()
        self.image, self.disk, self.verify = image, disk, verify
        self.ok_text = ""

    def run(self):
        size = os.path.getsize(self.image)
        dev = self.disk["path"]
        self.phase.emit("prepare")
        self.log.emit("step", tr('Подготовка'))
        self._emit(0, tr('Отключаю разделы флешки…'), None)
        for part, _mp in self.disk["mounts"]:
            subprocess.run(["udisksctl", "unmount", "-b", part, "--no-user-interaction"], capture_output=True,
                           timeout=30)
        script = ('exec 3<&0; ( stopall() { kill -TERM -- -$$ 2>/dev/null; pkill -TERM -P $$ 2>/dev/null; exit 0; }; '
                  'chan=1; alive=0; while kill -0 $$ 2>/dev/null; do if [ "$chan" = 1 ]; then '
                  'if IFS= read -r -t 1 cmd <&3; then [ "$cmd" = hi ] && alive=1; [ "$cmd" = stop ] && stopall; '
                  'elif [ $? -le 128 ]; then [ "$alive" = 1 ] && stopall; chan=0; fi; else sleep 1; fi; '
                  '[ -n "$5" ] && [ -e "$5" ] && stopall; done ) & w=$!; '
                  'dd if="$1" of="$2" bs=16M iflag=fullblock status=progress conv=fsync oflag=direct 2>&1 || exit 3; sync; '
                  'if [ "$3" = 1 ]; then echo PRISM_VERIFY; '
                  'dd if="$2" bs=16M count="$4" iflag=count_bytes status=progress | sha256sum; fi')
        self._emit(0, tr('Подтвердите запись паролем администратора…'), None)
        try:
            q = self._spawn(["pkexec", "bash", "-c", disk_guard(self.disk) + script +
                             '; [ -n "$w" ] && kill "$w" 2>/dev/null; exit 0', "bash", self.image, dev,
                             "1" if self.verify else "0", str(size), self.stop_file])
        except OSError as e:
            self.finished_all.emit(False, str(e))
            return
        img_hash = {}
        th = None
        if self.verify:
            import threading

            def calc():
                h = hashlib.sha256()
                with open(self.image, "rb") as f:
                    for chunk in iter(lambda: f.read(4 << 20), b""):
                        h.update(chunk)
                img_hash["v"] = h.hexdigest()
            th = threading.Thread(target=calc, daemon=True)
            from .qtutil import hold as _hold
            _hold(th)
            th.start()
        wspan = 750 if self.verify else 1000          # запись дольше чтения — ей больше места на полосе
        verifying, dev_hash, tail, started = False, "", [], False
        for s in self._lines(q):
            if s is None:
                continue
            tail = (tail + [s])[-4:]
            if s == "PRISM_VERIFY":
                verifying = True
                self.phase.emit("verify")
                self.log.emit("step", tr('Проверяю записанное…').rstrip("…"))
                self._emit(wspan, tr('Проверяю записанное…'), 0)
                continue
            m = re.match(r"([0-9a-f]{64})\b", s)
            if m and verifying:
                dev_hash = m.group(1)
                continue
            m = re.match(r"(\d+) bytes", s)
            if m:
                done = int(m.group(1))
                frac = min(1.0, done / max(1, size))
                if verifying:
                    self._emit(wspan + int((1000 - wspan) * frac),
                                       tr('Проверяю: прочитано {0} из {1}').format(human_size(done), human_size(size)),
                                       done)
                else:
                    if not started:
                        started = True
                        self.phase.emit("write")
                        self.log.emit("step", tr('Запись'))
                        self.log.emit("file", f"{os.path.basename(self.image)} → {dev}")
                    self._emit(min(wspan - 1, int(wspan * frac)),
                                       tr('Записано {0} из {1}').format(human_size(done), human_size(size)), done)
        code = self.proc.wait()
        if self._stop:
            self.finished_all.emit(False, tr('Запись остановлена — флешку нужно записать заново или отформатировать'))
            return
        if code in (126, 127):
            self.finished_all.emit(False, tr('Запись отменена: пароль администратора не введён'))
            return
        if code != 0:
            g = next((guard_text(x.split()[1]) for x in tail if x.startswith("PRISM_FAIL ") and len(x.split()) > 1), "")
            self.finished_all.emit(False, g or (tail[-1] if tail else tr('Ошибка записи (код {0})').format(code)))
            return
        if self.verify:
            th.join()
            if not (dev_hash and dev_hash == img_hash.get("v")):
                self.finished_all.emit(False, tr('Запись закончилась, но проверка не прошла — флешка может быть '
                                                 'неисправна. Попробуйте записать ещё раз или другую флешку.'))
                return
            self.phase.emit("done")
            self._emit(1000, "", None)
            self.finished_all.emit(True, self.ok_text or tr('Готово и проверено: записанное совпадает с образом'))
            return
        self.phase.emit("done")
        self._emit(1000, "", None)
        self.finished_all.emit(True, self.ok_text or tr('Готово — флешку можно извлечь'))


class MacWriter(Writer):
    """Образ macOS .dmg: распаковать (dmg2img, без прав администратора) и записать как есть."""
    STEPS = ("unpack", "prepare", "write", "verify", "done")

    def __init__(self, image, disk, verify, unpacked_size):
        super().__init__(image, disk, verify)
        self.dmg, self.total = image, unpacked_size or 0
        self.ok_text = tr('Готово — флешка с macOS загрузится на Mac: при включении удерживайте Option (⌥)')

    def run(self):
        cache = os.path.join(os.path.expanduser("~/.cache"), "prism-files")
        os.makedirs(cache, exist_ok=True)
        out = os.path.join(cache, "macos-usb.img")
        self.phase.emit("unpack")
        free = shutil.disk_usage(cache).free
        if self.total and free < self.total + (200 << 20):
            self.finished_all.emit(False, tr('Для распаковки нужно {0} свободного места в домашней папке, '
                                             'свободно {1}').format(human_size(self.total), human_size(free)))
            return
        self.progress.emit(0, tr('Распаковываю образ macOS…'), 0)
        try:
            q = self._spawn(["dmg2img", "-i", self.dmg, "-o", out])
        except OSError as e:
            self.finished_all.emit(False, str(e))
            return
        tail = []
        self.log.emit("step", tr('Распаковка'))
        for s in self._lines(q):
            if s is not None:
                tail = (tail + [s])[-3:]
                self.log.emit("info", s)
            try:
                done = os.path.getsize(out)
            except OSError:
                done = 0
            frac = min(1.0, done / max(1, self.total)) if self.total else 0
            self.progress.emit(int(250 * frac), tr('Распаковываю образ macOS · {0} из {1}').format(
                human_size(done), human_size(self.total)) if self.total else tr('Распаковываю образ macOS…'), done)
        code = self.proc.wait()
        if self._stop or code != 0 or not os.path.exists(out):
            try:
                os.remove(out)
            except OSError:
                pass
            if self._stop:
                self.finished_all.emit(False, tr('Запись остановлена'))
            else:
                self.finished_all.emit(False, tr('Не удалось распаковать образ macOS') +
                                       (": " + tail[-1] if tail else ""))
            return
        self.image = out
        self.pm_base, self.pm_span = 250, 750
        try:
            super().run()
        finally:
            try:
                os.remove(out)
            except OSError:
                pass


class WinWriter(_BaseWriter):
    """Установочный образ Windows: файлы на FAT32 (UEFI + BIOS)."""
    STEPS = ("prepare", "format", "copy", "boot", "done")
    PHASE_COPY = ("copy", "exportwim", "splitwim", "sync")
    # шаг скрипта → (этап на полосе шагов, промилле, текст)
    MAP = {
        "unmount": ("prepare", 5, 'Отключаю разделы флешки…'),
        "mount": ("prepare", 10, 'Подключаю образ и смотрю, что в нём…'),
        "partition": ("format", 18, 'Размечаю флешку…'),
        "format": ("format", 28, 'Форматирую флешку…'),
        "copy": ("copy", 40, 'Копирую файлы Windows'),
        "exportwim": ("copy", -1, 'Перевожу install.esd в install.wim, чтобы разделить его'),
        "splitwim": ("copy", -1, 'Делю install.wim на части (FAT32 не хранит файлы больше 4 ГБ)'),
        "sync": ("copy", -1, 'Дописываю данные из памяти на флешку'),
        "efi": ("boot", 965, 'Добавляю загрузчик UEFI…'),
        "bios": ("boot", 975, 'Добавляю загрузку для старых компьютеров (BIOS)…'),
        "finish": ("boot", 990, 'Завершаю…'),
    }
    FAILS = {
        "wipefs": 'Не удалось очистить флешку — возможно, она занята другой программой',
        "sfdisk": 'Не удалось разметить флешку',
        "nopart": 'После разметки система не увидела раздел — выньте флешку, вставьте снова и повторите',
        "mkfs": 'Не удалось отформатировать флешку (нужен пакет dosfstools)',
        "mountiso": 'Не удалось подключить образ',
        "mountusb": 'Не удалось подключить флешку после форматирования',
        "needwim": 'В образе install.wim больше 4 ГБ — нужен пакет wimtools',
        "copy": 'Ошибка при копировании файлов — проверьте флешку',
        "split": 'Не удалось разделить install.wim',
        "export": 'Не удалось перевести install.esd в install.wim',
        "needntfs": 'В образе есть файлы больше 4 ГБ — нужна разметка NTFS и пакет ntfs-3g',
        "mkntfs": 'Не удалось отформатировать флешку в NTFS',
        "unattend": 'Не удалось записать настройки установки на флешку',
        "stopped": 'Запись остановлена',
        "devchanged": 'Флешка изменилась, пока шёл запрос пароля (её вынули или подключили другую). '
                      'Ничего не записано — выберите флешку заново.',
        "small": 'Флешка слишком маленькая для этого способа записи.',
    }
    DATA_FROM, DATA_TO = 40, 960

    def __init__(self, image, disk, bios, unattend=""):
        super().__init__()
        self.image, self.disk, self.bios = image, disk, bios
        self.unattend = unattend          # текст autounattend.xml или ""
        self.notes = []

    def run(self):
        label = "WIN_USB"
        base = os.path.basename(self.image).upper()
        for tag, lab in (("11", "WIN11"), ("10", "WIN10"), ("8", "WIN8"), ("7", "WIN7"), ("SERVER", "WINSERVER")):
            if tag in base:
                label = lab
                break
        dev = self.disk["path"]
        self.phase.emit("prepare")
        self.progress.emit(0, tr('Подтвердите запись паролем администратора…'), None)
        ua_path = ""
        if self.unattend:
            import tempfile
            fd, ua_path = tempfile.mkstemp(prefix="prism-unattend-", suffix=".xml")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(self.unattend)
            os.chmod(ua_path, 0o644)
        try:
            q = self._spawn(["pkexec", "bash", "-c", disk_guard(self.disk) + WIN_SCRIPT, "bash", self.image, dev, label,
                             "1" if self.bios else "0", ua_path, self.stop_file])
        except OSError as e:
            self.finished_all.emit(False, str(e))
            return
        fail, warn, done, tail = "", False, False, []
        total = os.path.getsize(self.image)
        base_w = None          # счётчик записанного на флешку в начале копирования
        cur_key, cur_text, rsync_pct = "", "", None
        part_no = [0]
        for s in self._lines(q):
            if s is not None:
                tail = (tail + [s])[-3:]
                if s.startswith("PRISM_STEP "):
                    cur_key = s.split()[1]
                    ph, pm, text = self.MAP.get(cur_key, ("", -1, cur_key))
                    cur_text = tr(text)
                    self.log.emit("step", cur_text.rstrip("…"))
                    if ph:
                        self.phase.emit(ph)
                    if cur_key == "copy":
                        base_w = dev_written(dev)
                    if base_w is None or cur_key not in self.PHASE_COPY:
                        self.progress.emit(pm, cur_text if pm < self.DATA_TO else cur_text, None)
                elif s.startswith("PRISM_SIZE "):
                    try:
                        total = int(s.split()[1]) or total
                        self.log.emit("info", tr('Объём файлов в образе: {0}').format(human_size(total)))
                    except (IndexError, ValueError):
                        pass
                elif s.startswith("PRISM_FAIL "):
                    fail = s.split()[1]
                    self.log.emit("error", tr(self.FAILS.get(fail, fail)).replace("{0}", "?"))
                elif s == "PRISM_WARN bios":
                    warn = True
                    self.log.emit("warn", tr('(загрузку для BIOS добавить не удалось)'))
                elif s == "PRISM_WARN secureboot":
                    self.notes.append(tr('Флешка размечена в NTFS (в образе есть файлы больше 4 ГБ). Для загрузки с UEFI '
                                         'отключите Secure Boot в настройках компьютера.'))
                elif s == "PRISM_WARN uefi":
                    self.notes.append(tr('Флешка размечена в NTFS: загрузка с UEFI не добавлена (нужен пакет '
                                         'grub-efi-amd64-bin) — загрузится на компьютерах с BIOS.'))
                elif s == "PRISM_LAYOUT fat":
                    self.log.emit("info", tr('Разметка: один раздел FAT32 (MBR) — загрузка UEFI и BIOS'))
                elif s == "PRISM_LAYOUT ntfs":
                    self.log.emit("info", tr('Разметка: NTFS + маленький раздел FAT для UEFI (есть файлы больше 4 ГБ)'))
                    self.phase.emit("format")
                    self.MAP = dict(self.MAP, format=("format", 28, 'Форматирую в NTFS…'))
                elif s == "PRISM_DONE":
                    done = True
                    self.log.emit("step", tr('Готово'))
                elif re.match(r"^\s*[\d,.]+\s*[KMGT]?B?\s+\d{1,3}%", s):   # строка хода rsync --info=progress2
                    rsync_pct = int(re.search(r"(\d{1,3})%", s).group(1))
                elif re.search(r"part (\d+) of (\d+)", s):     # wimlib split: «Writing resources from part 2 of 3»
                    m = re.search(r"part (\d+) of (\d+)", s)
                    n = int(m.group(1))
                    if n != part_no[0]:
                        part_no[0] = n
                        self.log.emit("file", f"sources/install{'' if n == 1 else n}.swm  ({n}/{m.group(2)})")
                elif "%" in s and re.search(r"(Archiving|Exporting|Writing|Calculating)", s):
                    pass                                        # ход wimlib — показываем общий прогресс
                elif s in ("Terminated", "Killed") or s.endswith((" Terminated", " Killed")):
                    pass
                elif s == "PRISM_STOPPING":
                    self.log.emit("warn", tr('Запись остановлена — отключаю флешку…'))
                elif cur_key == "copy" and not s.startswith(("rsync", "sending", "sent ", "total size")):
                    if not s.endswith("/"):
                        self.log.emit("file", s)
                else:
                    self.log.emit("info", s)
            if cur_key in self.PHASE_COPY:
                span = self.DATA_TO - self.DATA_FROM
                if base_w is not None:
                    now = dev_written(dev)
                    w = max(0, (now or base_w) - base_w)
                    frac = min(0.995, w / max(1, total))
                    self.progress.emit(self.DATA_FROM + int(span * frac),
                                       f"{cur_text} · " + tr('{0} из {1}').format(human_size(w), human_size(total)), w)
                elif rsync_pct is not None and cur_key == "copy":
                    self.progress.emit(self.DATA_FROM + span * rsync_pct // 100, f"{cur_text} · {rsync_pct}%", None)
        code = self.proc.wait()
        if ua_path:
            try:
                os.remove(ua_path)
            except OSError:
                pass
        if self._stop:
            self.finished_all.emit(False, tr('Запись остановлена — флешку нужно записать заново или отформатировать'))
            return
        if code in (126, 127) and not fail:
            self.finished_all.emit(False, tr('Запись отменена: пароль администратора не введён'))
            return
        if fail:
            self.finished_all.emit(False, tr(self.FAILS.get(fail, 'Ошибка записи (код {0})')).format(code))
            return
        if not done:
            self.finished_all.emit(False, tail[-1] if tail else tr('Ошибка записи (код {0})').format(code))
            return
        self.phase.emit("done")
        self.progress.emit(1000, "", None)
        msg = tr('Готово — флешка с Windows загрузится на компьютерах с UEFI')
        if self.bios and not warn:
            msg = tr('Готово — флешка с Windows загрузится и с UEFI, и на старых компьютерах с BIOS')
        elif warn:
            msg += " " + tr('(загрузку для BIOS добавить не удалось)')
        if self.notes:
            msg += "\n" + "\n".join(self.notes)
        self.finished_all.emit(True, msg)


STEP_TITLES = {
    "prepare": 'Подготовка', "format": 'Разметка FAT32', "copy": 'Копирование', "boot": 'Загрузчик',
    "write": 'Запись', "verify": 'Проверка', "done": 'Готово', "unpack": 'Распаковка',
}


# ------------------------------------------------------------------ инфографика
from PySide6.QtWidgets import QWidget  # noqa: E402
from PySide6.QtGui import QPainter, QColor, QPen, QFont  # noqa: E402
from PySide6.QtCore import QRectF, QTimer, QPointF  # noqa: E402


def _accent(w):
    try:
        from PySide6.QtGui import QPalette
        return w.palette().color(QPalette.Highlight)
    except Exception:  # noqa: BLE001
        return QColor("#3584e4")


def draw_badge(p, rect, badge, font):
    """Значок системы: цветной скруглённый квадрат с буквами (LM, U, F…) или белым рисунком."""
    text, color = badge
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawRoundedRect(rect, rect.width() * 0.26, rect.width() * 0.26)
    if text.startswith("svg:"):
        m = rect.width() * 0.22
        icons.svg_icon(text[4:], "#ffffff", int(rect.width())).paint(p, rect.adjusted(m, m, -m, -m).toRect())
        return
    f = QFont(font)
    f.setBold(True)
    f.setPixelSize(int(rect.height() * (0.46 if len(text) < 2 else 0.36)))
    p.setFont(f)
    p.setPen(QColor("#ffffff"))
    p.drawText(rect, Qt.AlignCenter, text)


class Badge(QWidget):
    def __init__(self, badge, size=52, parent=None):
        super().__init__(parent)
        self.badge = badge
        self.setFixedSize(size, size)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        draw_badge(p, QRectF(0, 0, self.width(), self.height()), self.badge, self.font())
        p.end()


VERDICT_COLORS = {"original": GREEN, "likely": "#3a944a", "unsure": "#e5a50a", "modified": "#e66100"}


from PySide6.QtWidgets import QLayout  # noqa: E402
from PySide6.QtCore import QRect  # noqa: E402


class FlowLayout(QLayout):
    """Элементы в строку с переносом — плашки не вылезают за край окна."""

    def __init__(self, parent=None, spacing=6):
        super().__init__(parent)
        self._items = []
        self._sp = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def insertWidget(self, i, w):
        n = len(self._items)
        self.addWidget(w)
        if len(self._items) > n:
            self._items.insert(i, self._items.pop())
            self.invalidate()

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._do(QRect(0, 0, w, 0), True)

    def setGeometry(self, r):
        super().setGeometry(r)
        self._do(r, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        sz = QSize()
        for it in self._items:
            sz = sz.expandedTo(it.minimumSize())
        return sz

    def _do(self, r, test):
        x, y, line = r.x(), r.y(), 0
        for it in self._items:
            if it.widget() is not None and not it.widget().isVisibleTo(it.widget().parentWidget() or it.widget()):
                continue
            hint = it.sizeHint()
            if x + hint.width() > r.right() + 1 and line > 0:
                x, y, line = r.x(), y + line + self._sp, 0
            if not test:
                it.setGeometry(QRect(x, y, hint.width(), hint.height()))
            x += hint.width() + self._sp
            line = max(line, hint.height())
        return y + line - r.y()


class WrapCheck(QWidget):
    """Галочка с текстом, который переносится по словам (у QCheckBox текст не переносится)."""
    toggled = Signal(bool)

    def __init__(self, text, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.box = QCheckBox()
        self.label = QLabel(text)
        self.label.setWordWrap(True)
        self.label.setCursor(Qt.PointingHandCursor)
        self.label.mousePressEvent = lambda _e: self.box.isEnabled() and self.box.toggle()
        lay.addWidget(self.box, 0, Qt.AlignTop)
        lay.addWidget(self.label, 1)
        self.box.toggled.connect(self.toggled.emit)

    def isChecked(self):
        return self.box.isChecked()

    def setChecked(self, v):
        self.box.setChecked(v)


def chip(text, color=None):
    """Плашка-метка с мягким цветным фоном."""
    lb = QLabel(text)
    c = QColor(color or "#808080")
    lb.setStyleSheet(f"QLabel {{ background: rgba({c.red()},{c.green()},{c.blue()},0.16); color: "
                     f"{c.name() if color else 'palette(window-text)'}; border-radius: 9px; padding: 2px 9px; "
                     f"font-weight: {600 if color else 400}; }}")
    return lb


def info_card(info, parent=None):
    """Карточка «Что в образе»: значок системы, название, плашки, а для сборок Windows — почему так решили."""
    from PySide6.QtWidgets import QFrame, QGridLayout
    card = QFrame(parent)
    card.setObjectName("Card")
    g = QGridLayout(card)
    g.setContentsMargins(14, 12, 14, 12)
    g.setHorizontalSpacing(14)
    g.setVerticalSpacing(4)
    g.addWidget(Badge(info["badge"]), 0, 0, 3, 1, Qt.AlignTop)
    title = QLabel(info["title"])
    tf = QFont(title.font())
    tf.setPointSizeF(tf.pointSizeF() * 1.3)
    tf.setBold(True)
    title.setFont(tf)
    title.setWordWrap(True)
    g.addWidget(title, 0, 1)
    if info.get("subtitle"):
        st = QLabel(info["subtitle"])
        st.setObjectName("Muted")
        st.setWordWrap(True)
        g.addWidget(st, 1, 1)
    chips = FlowLayout(spacing=6)
    vd = None
    why_w = []
    if info.get("verdict"):
        key, text = info["verdict"]
        mark = {"original": "✔ ", "likely": "✔ ", "unsure": "? ", "modified": "⚠ "}.get(key, "")
        vd = chip(mark + text, VERDICT_COLORS.get(key))
        chips.addWidget(vd)
    for f in info.get("facts", [])[:4]:
        chips.addWidget(chip(f))
    chips_w = QWidget()
    chips_w.setLayout(chips)
    g.addWidget(chips_w, 2, 1)
    if info.get("family") == "windows" and info.get("path") and not info.get("verified"):
        # самая надёжная проверка — контрольная сумма с сайта Microsoft
        vrow = QHBoxLayout()
        vbtn = QPushButton(icons.svg_icon("check"), tr('Сверить с контрольной суммой Microsoft'))
        vhint = QLabel(tr('Скопируйте SHA-256 для своего языка со страницы загрузки Microsoft '
                          '(«Проверка скачивания») и нажмите кнопку — сумма подставится сама.'))
        vhint.setObjectName("Muted")
        vhint.setWordWrap(True)
        vrow.addWidget(vbtn)
        g.addLayout(vrow, 4, 1)
        g.addWidget(vhint, 5, 1)

        def verify():
            from . import checksums
            dlg = checksums.ChecksumDialog(info["path"], card)
            dlg.exec()
            if checksums.verified(info["path"]):
                vd.setText("✔ " + tr('Контрольная сумма совпала с указанной на сайте'))
                c = QColor(GREEN)
                vd.setStyleSheet(f"QLabel {{ background: rgba({c.red()},{c.green()},{c.blue()},0.16); color: "
                                 f"{c.name()}; border-radius: 9px; padding: 2px 9px; font-weight: 600; }}")
                vbtn.hide()
                vhint.hide()
                if why_w:
                    why_w[0].hide()
                    why_w[1].hide()
        vbtn.clicked.connect(verify)
    if info.get("reasons"):
        why = QPushButton(tr('Почему?'))
        why.setObjectName("Muted")
        why.setFlat(True)
        why.setCursor(Qt.PointingHandCursor)
        lst = QLabel("\n".join("• " + r for r in info["reasons"]) + "\n\n" +
                     tr('Это проверка по признакам. Точно подтвердить оригинал можно сравнением контрольной суммы '
                        'с опубликованной Microsoft.'))
        lst.setWordWrap(True)
        lst.setObjectName("NoteBox")
        lst.hide()
        why.clicked.connect(lambda: lst.setVisible(not lst.isVisible()))
        chips.insertWidget(1, why)
        g.addWidget(lst, 3, 0, 1, 2)
        why_w[:] = [why, lst]
    g.setColumnStretch(1, 1)
    return card


class FlowHeader(QWidget):
    """Образ → флешка: две карточки, между ними дорожка, которая заполняется по ходу записи.
    Карточку флешки можно нажать — откроется выбор флешки."""
    targetClicked = Signal()

    def __init__(self, image_title, image_sub, kind, parent=None, badge=None):
        super().__init__(parent)
        self.src = (image_title, image_sub)
        self.badge = badge
        self.dst = (tr('Выберите флешку'), "")
        self.kind = kind                    # "windows" | "linux" | "img"
        self.value = -1                     # −1 — запись не идёт
        self.result = None                  # True/False после окончания
        self.offset = 0
        self.setMinimumHeight(96)
        self.pickable = True           # карточку флешки можно нажать (до начала записи)
        self.need_pick = True          # флешка ещё не выбрана — подсветить карточку
        self.setMouseTracking(True)
        self._t = QTimer(self)
        self._t.setInterval(60)
        self._t.timeout.connect(self._tick)

    def set_target(self, title, sub):
        self.dst = (title, sub)
        self.update()

    def set_value(self, v):
        self.value = v
        if v >= 0 and not self._t.isActive():
            self._t.start()
        self.update()

    def finish(self, ok):
        self.result = ok
        self._t.stop()
        self.update()

    def reset(self):
        self.value, self.result = -1, None
        self._t.stop()
        self.update()

    def _tick(self):
        self.offset = (self.offset + 2) % 24
        self.update()

    def target_rect(self):
        gap = 70
        cw = (self.width() - gap) / 2
        return QRectF(cw + gap + 0.5, 4.5, cw - 1, self.height() - 9)

    def mouseMoveEvent(self, e):
        on = self.pickable and self.target_rect().contains(e.position())
        self.setCursor(Qt.PointingHandCursor if on else Qt.ArrowCursor)

    def mousePressEvent(self, e):
        if self.pickable and self.target_rect().contains(e.position()):
            self.targetClicked.emit()

    def _card(self, p, r, icon, title, sub, acc, text_col, sub_col, base, border, badge=None):
        p.setPen(QPen(border, 1))
        p.setBrush(base)
        p.drawRoundedRect(r, 12, 12)
        ic = QRectF(r.left() + 12, r.center().y() - 20, 40, 40)
        if badge:
            draw_badge(p, ic, badge, self.font())
        else:
            p.setPen(Qt.NoPen)
            c = QColor(acc)
            c.setAlpha(36)
            p.setBrush(c)
            p.drawRoundedRect(ic, 10, 10)
            icons.svg_icon(icon, acc.name(), 24).paint(p, ic.adjusted(8, 8, -8, -8).toRect())
        tr_ = QRectF(ic.right() + 10, r.top() + 10, r.right() - ic.right() - 32, r.height() - 20)
        f = QFont(self.font())
        f.setBold(True)
        p.setFont(f)
        p.setPen(text_col)
        fm = p.fontMetrics()
        p.drawText(QRectF(tr_.left(), tr_.top(), tr_.width(), tr_.height() / 2), Qt.AlignLeft | Qt.AlignBottom,
                   fm.elidedText(title, Qt.ElideMiddle, int(tr_.width())))
        p.setFont(self.font())
        p.setPen(sub_col)
        fm = p.fontMetrics()
        p.drawText(QRectF(tr_.left(), tr_.center().y() + 2, tr_.width(), tr_.height() / 2), Qt.AlignLeft | Qt.AlignTop,
                   fm.elidedText(sub, Qt.ElideRight, int(tr_.width())))

    def paintEvent(self, _e):
        # ошибка в рисовании не должна оставлять «висящий» QPainter — это роняет программу
        p = QPainter(self)
        try:
            self._paint(p)
        except Exception:  # noqa: BLE001
            import traceback
            traceback.print_exc()
        finally:
            p.end()

    def _paint(self, p):
        from PySide6.QtGui import QPalette
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette()
        acc = _accent(self)
        text_col = pal.color(QPalette.WindowText)
        sub_col = QColor(text_col)
        sub_col.setAlpha(150)
        base = pal.color(QPalette.Base)
        border = QColor(text_col)
        border.setAlpha(40)
        w, h = self.width(), self.height()
        gap = 70
        cw = (w - gap) / 2
        r1 = QRectF(0.5, 4.5, cw - 1, h - 9)
        r2 = QRectF(cw + gap + 0.5, 4.5, cw - 1, h - 9)
        self._card(p, r1, "windows" if self.kind == "windows" else ("disc" if self.kind == "linux" else "drive"), self.src[0], self.src[1], acc, text_col, sub_col,
                   base, border, self.badge)
        dcol = QColor(GREEN) if self.result else (QColor(RED) if self.result is False else acc)
        tborder = border
        if self.pickable and self.need_pick and self.result is None and self.value < 0:
            tborder = QColor(acc)          # подсказка: сюда нажать
        self._card(p, r2, "usb", self.dst[0], self.dst[1], dcol, text_col, sub_col, base, tborder)
        if self.pickable and self.result is None and self.value < 0:
            # стрелка «▾» — это выбор
            cx, cy = r2.right() - 16, r2.center().y()
            p.setPen(QPen(sub_col, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawLine(QPointF(cx - 5, cy - 2), QPointF(cx, cy + 3))
            p.drawLine(QPointF(cx, cy + 3), QPointF(cx + 5, cy - 2))
        # дорожка между карточками
        y = h / 2
        x1, x2 = r1.right() + 10, r2.left() - 10
        track = QColor(text_col)
        track.setAlpha(45)
        p.setPen(QPen(track, 4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(x1, y), QPointF(x2, y))
        if self.value >= 0 or self.result is not None:
            v = 1000 if self.result else max(0, self.value)
            fill = QColor(GREEN) if self.result else (QColor(RED) if self.result is False else acc)
            p.setPen(QPen(fill, 4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x1, y), QPointF(x1 + (x2 - x1) * v / 1000, y))
        if self.value >= 0 and self.result is None:
            # бегущие стрелки — видно, что данные идут
            p.setPen(QPen(acc, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            x = x1 + self.offset - 24
            while x < x2 - 6:
                if x > x1:
                    p.drawLine(QPointF(x - 3, y - 9), QPointF(x + 2, y - 14 + 5 - 0))
                    p.drawLine(QPointF(x + 2, y - 9), QPointF(x - 3, y - 14))
                x += 24
        else:
            p.setPen(QPen(track if self.result is None else (QColor(GREEN) if self.result else QColor(RED)), 2,
                          Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawLine(QPointF(x2 - 8, y - 6), QPointF(x2, y))
            p.drawLine(QPointF(x2 - 8, y + 6), QPointF(x2, y))


def usb_speed(dev):
    """Скорость порта, к которому подключена флешка: (Мбит/с, «USB 2.0») или (0, "")."""
    try:      # /sys/class/block есть и для дисков, и для разделов (sdb2) — от него вверх до USB-устройства
        node = os.path.realpath(f"/sys/class/block/{os.path.basename(os.path.realpath(dev))}")
    except OSError:
        return 0, ""
    if not os.path.exists(node):
        return 0, ""
    for _ in range(12):
        f = os.path.join(node, "speed")
        if os.path.isfile(f) and os.path.isfile(os.path.join(node, "idVendor")):
            try:
                mbps = int(float(open(f).read().strip()))
            except (OSError, ValueError):
                return 0, ""
            name = {1: "USB 1.0", 12: "USB 1.1", 480: "USB 2.0", 5000: "USB 3.0", 10000: "USB 3.2 Gen 2",
                    20000: "USB 3.2 Gen 2×2", 40000: "USB4"}.get(mbps, f"{mbps} Мбит/с")
            return mbps, name
        parent = os.path.dirname(node)
        if parent == node:
            break
        node = parent
    return 0, ""


class SpeedChart(QWidget):
    """Живой график скорости записи: плавная линия с заливкой, средняя скорость пунктиром, точка «сейчас»."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.samples = []            # байт/с, раз в секунду
        self.ceiling = 0             # предел порта (байт/с) — серой линией, если известен
        self.setMinimumHeight(150)

    def add(self, bps):
        self.samples.append(max(0.0, float(bps or 0)))
        if len(self.samples) > 900:
            self.samples = self.samples[-900:]
        self.update()

    def reset(self):
        self.samples = []
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        try:
            self._paint(p)
        except Exception:  # noqa: BLE001
            import traceback
            traceback.print_exc()
        finally:
            p.end()

    @staticmethod
    def _nice(v):
        import math
        if v <= 0:
            return 1 << 20
        e = 10 ** math.floor(math.log10(v))
        for m in (1, 2, 2.5, 5, 10):
            if v <= m * e:
                return m * e
        return 10 * e

    def _paint(self, p):
        from PySide6.QtGui import QPalette, QPainterPath, QLinearGradient
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette()
        acc = _accent(self)
        text_col = pal.color(QPalette.WindowText)
        dim = QColor(text_col)
        dim.setAlpha(110)
        grid = QColor(text_col)
        grid.setAlpha(28)
        w, h = self.width(), self.height()
        bg = QColor(pal.color(QPalette.Base))
        border = QColor(text_col)
        border.setAlpha(40)
        p.setPen(QPen(border, 1))
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 12, 12)
        f = QFont(self.font())
        f.setBold(True)
        p.setFont(f)
        p.setPen(text_col)
        p.drawText(QRectF(14, 8, w - 28, 20), Qt.AlignLeft | Qt.AlignVCenter, tr('Скорость записи'))
        p.setFont(self.font())
        lw = p.fontMetrics().horizontalAdvance(human_size(999 * 1024 * 1024) + tr('/с')) + 12
        area = QRectF(14, 34, w - 28 - lw, h - 34 - 22)
        data = self.samples[-300:]                     # последние 5 минут
        if len(data) < 2:
            p.setPen(dim)
            p.drawText(area, Qt.AlignCenter, tr('Ждём начала записи…'))
            return
        top = self._nice(max(max(data) * 1.15, 1 << 20))
        # сетка и подписи
        for k in range(5):
            y = area.bottom() - area.height() * k / 4
            p.setPen(QPen(grid, 1))
            p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            p.setPen(dim)
            p.drawText(QRectF(area.right() + 6, y - 9, lw, 18), Qt.AlignLeft | Qt.AlignVCenter,
                       human_size(int(top * k / 4)) + tr('/с') if k else "0")
        n = len(data)

        def pt(i, v):
            return QPointF(area.left() + area.width() * i / max(1, n - 1), area.bottom() - area.height() * v / top)
        # сглаживание: скользящее среднее по 3 точкам
        sm = [sum(data[max(0, i - 1):i + 2]) / len(data[max(0, i - 1):i + 2]) for i in range(n)]
        line = QPainterPath(pt(0, sm[0]))
        for i in range(1, n):
            a, b = pt(i - 1, sm[i - 1]), pt(i, sm[i])
            mx = (a.x() + b.x()) / 2
            line.cubicTo(QPointF(mx, a.y()), QPointF(mx, b.y()), b)
        fill = QPainterPath(line)
        fill.lineTo(QPointF(area.right(), area.bottom()))
        fill.lineTo(QPointF(area.left(), area.bottom()))
        fill.closeSubpath()
        g = QLinearGradient(0, area.top(), 0, area.bottom())
        c1 = QColor(acc)
        c1.setAlpha(110)
        c2 = QColor(acc)
        c2.setAlpha(8)
        g.setColorAt(0, c1)
        g.setColorAt(1, c2)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawPath(fill)
        p.setPen(QPen(acc, 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(line)
        # средняя
        avg = sum(data) / n
        ya = area.bottom() - area.height() * avg / top
        p.setPen(QPen(QColor(GREEN), 1.2, Qt.DashLine))
        p.drawLine(QPointF(area.left(), ya), QPointF(area.right(), ya))
        p.setPen(QColor(GREEN))
        p.drawText(QRectF(area.left() + 4, ya - 18, area.width(), 16), Qt.AlignLeft | Qt.AlignVCenter,
                   tr('средняя {0}').format(human_size(int(avg)) + tr('/с')))
        # точка «сейчас» со свечением
        last = pt(n - 1, sm[-1])
        glow = QColor(acc)
        glow.setAlpha(60)
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(last, 8, 8)
        p.setBrush(acc)
        p.drawEllipse(last, 4, 4)
        p.setPen(dim)
        span = min(n, 300)
        p.drawText(QRectF(area.left(), area.bottom() + 4, area.width(), 16), Qt.AlignLeft | Qt.AlignVCenter,
                   tr('последние {0}').format(fmt_time(span)))


class StepStrip(QWidget):
    """Полоса этапов: ● выполнено, ◉ сейчас, ○ впереди."""

    def __init__(self, keys, parent=None):
        super().__init__(parent)
        self.keys = list(keys)
        self.current = -1
        self.failed = False
        self.setMinimumHeight(58)

    def set_keys(self, keys):
        self.keys, self.current, self.failed = list(keys), -1, False
        self.update()

    def set_phase(self, key):
        if key in self.keys:
            self.current = max(self.current, self.keys.index(key))
            if key == "done":
                self.current = len(self.keys)
        self.update()

    def fail(self):
        self.failed = True
        self.update()

    def reset(self):
        self.current, self.failed = -1, False
        self.update()

    def paintEvent(self, _e):
        # ошибка в рисовании не должна оставлять «висящий» QPainter — это роняет программу
        p = QPainter(self)
        try:
            self._paint(p)
        except Exception:  # noqa: BLE001
            import traceback
            traceback.print_exc()
        finally:
            p.end()

    def _paint(self, p):
        from PySide6.QtGui import QPalette
        p.setRenderHint(QPainter.Antialiasing)
        acc = _accent(self)
        text_col = self.palette().color(QPalette.WindowText)
        dim = QColor(text_col)
        dim.setAlpha(70)
        n = len(self.keys)
        if not n:
            return
        w = self.width()
        step = w / n
        cy, rad = 14, 9
        for i, k in enumerate(self.keys):
            cx = step * i + step / 2
            if i < n - 1:
                done_line = i < self.current
                p.setPen(QPen(QColor(GREEN) if done_line else dim, 2))
                p.drawLine(QPointF(cx + rad + 4, cy), QPointF(cx + step - rad - 4, cy))
            if i < self.current or (k == "done" and self.current >= n):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(GREEN))
                p.drawEllipse(QPointF(cx, cy), rad, rad)
                p.setPen(QPen(QColor("white"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawLine(QPointF(cx - 4, cy), QPointF(cx - 1, cy + 3))
                p.drawLine(QPointF(cx - 1, cy + 3), QPointF(cx + 4, cy - 3))
                col = text_col
            elif i == self.current:
                c = QColor(RED) if self.failed else acc
                p.setPen(QPen(c, 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(cx, cy), rad, rad)
                p.setPen(Qt.NoPen)
                p.setBrush(c)
                p.drawEllipse(QPointF(cx, cy), 4.5, 4.5)
                col = c
            else:
                p.setPen(QPen(dim, 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(cx, cy), rad, rad)
                col = dim
            f = QFont(self.font())
            f.setBold(i == self.current)
            p.setFont(f)
            p.setPen(col)
            p.drawText(QRectF(cx - step / 2, cy + rad + 6, step, 22), Qt.AlignHCenter | Qt.AlignTop,
                       p.fontMetrics().elidedText(tr(STEP_TITLES.get(k, k)), Qt.ElideRight, int(step) - 4))


# ------------------------------------------------------------------ проверка флешки в виртуальной машине
OVMF_PAIRS = (
    ("/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_VARS_4M.fd"),
    ("/usr/share/OVMF/OVMF_CODE.fd", "/usr/share/OVMF/OVMF_VARS.fd"),
    ("/usr/share/edk2/x64/OVMF_CODE.4m.fd", "/usr/share/edk2/x64/OVMF_VARS.4m.fd"),
    ("/usr/share/edk2/ovmf/OVMF_CODE.fd", "/usr/share/edk2/ovmf/OVMF_VARS.fd"),
)
_vms = []          # запущенные проверки (чтобы QProcess не удалился сборщиком мусора)


def qemu_bin():
    return shutil.which("qemu-system-x86_64")


def ovmf():
    for code, vars_ in OVMF_PAIRS:
        if os.path.exists(code) and os.path.exists(vars_):
            return code, vars_
    return None


def vm_args(dev, uefi, image=None, scratch=None):
    """Аргументы QEMU. dev — флешка (только чтение: snapshot, изменения во временном файле);
    image — файл образа вместо флешки (.iso — как DVD, .img — как диск); scratch — пустой диск для установки."""
    try:
        mem_total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // (1 << 20)
    except (ValueError, OSError):
        mem_total = 4096
    mem = max(1024, min(4096, mem_total // 2))
    args = ["-name", (tr('Prism Files — проверка образа') + ": " + os.path.basename(image)) if image
            else tr('Prism Files — проверка флешки'), "-machine", "q35", "-m", str(mem), "-smp", "2",
            "-device", "qemu-xhci", "-device", "usb-tablet", "-vga", "std", "-nic", "none"]
    log = os.path.join(os.path.expanduser("~/.cache/prism-files"), "vm-serial.log")
    try:     # текст загрузчиков (GRUB, wimboot) дублируется сюда — по нему видно, где остановилась загрузка
        os.makedirs(os.path.dirname(log), exist_ok=True)
        args += ["-serial", "file:" + log]
    except OSError:
        pass
    if image and image.lower().endswith(".iso"):
        args += ["-drive", f"file={image},format=raw,if=none,id=cd,media=cdrom,readonly=on",
                 "-device", "ide-cd,drive=cd,bus=ide.0,bootindex=1"]
    else:
        src = image or dev
        args += ["-drive", f"file={src},format=raw,if=none,id=stick,snapshot=on",
                 "-device", "ide-hd,drive=stick,bus=ide.0,bootindex=1"]
    if scratch:
        args += ["-drive", f"file={scratch},format=qcow2,if=none,id=hd", "-device", "ide-hd,drive=hd,bus=ide.1"]
    if os.access("/dev/kvm", os.R_OK | os.W_OK):
        args += ["-enable-kvm", "-cpu", "host"]
    else:
        args += ["-cpu", "max"]
    if uefi:
        code, vars_ = ovmf()
        cache = os.path.join(os.path.expanduser("~/.cache"), "prism-files")
        os.makedirs(cache, exist_ok=True)
        my_vars = os.path.join(cache, "uefi-vars.fd")
        shutil.copyfile(vars_, my_vars)
        args += ["-drive", f"if=pflash,format=raw,readonly=on,file={code}",
                 "-drive", f"if=pflash,format=raw,file={my_vars}"]
    return args


def test_in_vm(disk, parent, uefi=True):
    """Запустить флешку в виртуальной машине QEMU. Чего не хватает — поставим (одно окно пароля)."""
    from . import csd
    from PySide6.QtCore import QProcess
    dev = disk["path"]
    need = []
    if not qemu_bin():
        need.append("qemu-system-x86")
    if uefi and not ovmf():
        need.append("ovmf")
    if need and csd.ask(parent, tr('Проверка флешки'),
                        tr('Для проверки нужна виртуальная машина QEMU (пакеты {0}, около 100 МБ). '
                           'Установить сейчас? Понадобится пароль.').format(", ".join(need)),
                        [(tr('Отмена'), "no", "normal"), (tr('Установить'), "yes", "primary")],
                        kind="question") != "yes":
        return
    # разделы флешки отключаем, чтобы система и виртуальная машина не работали с ней одновременно
    remount = []
    for d in usb_disks():
        if d["path"] == dev:
            for part, _mp in d["mounts"]:
                if subprocess.run(["udisksctl", "unmount", "-b", part, "--no-user-interaction"], capture_output=True,
                                  timeout=30).returncode == 0:
                    remount.append(part)
    import getpass
    user = getpass.getuser()
    readable = os.access(dev, os.R_OK)
    win = parent.window() if parent is not None else None

    def launch():
        if not qemu_bin() or (uefi and not ovmf()):
            csd.warning(parent, tr('Проверка флешки'), tr('Установите вручную в терминале:') +
                        "\n\nsudo apt install qemu-system-x86 ovmf")
            return
        proc = QProcess()
        _vms.append(proc)
        err = []
        proc.readyReadStandardError.connect(lambda: err.append(bytes(proc.readAllStandardError()).decode(errors="ignore")))

        def ended(code, _s):
            if proc in _vms:
                _vms.remove(proc)
            # вернуть флешку системе, как была до проверки
            for part in remount:
                subprocess.run(["udisksctl", "mount", "-b", part, "--no-user-interaction"], capture_output=True,
                               timeout=30)
            if win is not None and hasattr(win, "sidebar"):
                try:
                    win.sidebar.refresh_drives()
                except Exception:  # noqa: BLE001
                    pass
            if code != 0 and err:
                csd.warning(None, tr('Проверка флешки'), tr('Виртуальная машина не запустилась:') + "\n\n" +
                            "".join(err)[-600:])
        proc.finished.connect(ended)
        proc.start(qemu_bin(), vm_args(dev, uefi))
        if win is not None and hasattr(win, "toast"):
            win.toast(tr('Запускаю флешку в виртуальной машине. На саму флешку ничего не записывается; '
                         'после закрытия окна она подключится снова.'))

    if readable and not need:
        launch()
        return
    # одно окно пароля: доустановить QEMU и дать текущему пользователю чтение флешки (до её отключения)
    script = ('set -e; if [ -n "$3" ]; then DEBIAN_FRONTEND=noninteractive apt-get install -y -q '
              '--no-install-recommends $3; fi; '
              'setfacl -m u:"$2":r "$1" 2>/dev/null || chmod o+r "$1"')
    proc = QProcess(parent)
    _vms.append(proc)
    busy = csd.busy(parent, tr('Проверка флешки'), tr('Установка…') if need else tr('Подготовка…'))

    def done(code, _s):
        busy.close()
        if proc in _vms:
            _vms.remove(proc)
        if code == 0 and os.access(dev, os.R_OK):
            launch()
        elif code in (126, 127):
            return
        else:
            csd.warning(parent, tr('Проверка флешки'), tr('Не удалось подготовить проверку.') + "\n\n" +
                        bytes(proc.readAllStandardError()).decode(errors="ignore")[-600:])
    proc.finished.connect(done)
    proc.start("pkexec", ["sh", "-c", script, "sh", dev, user, " ".join(need)])


def run_image(image, parent, uefi=True):
    """Запустить сам файл образа в виртуальной машине — посмотреть, что скачано, ещё до записи на флешку.
    Образ подключается только для чтения; для установщиков добавляется пустой временный диск на 64 ГБ
    (растёт по мере записи и удаляется после закрытия окна)."""
    from . import csd
    from PySide6.QtCore import QProcess
    try:
        from . import imageinfo
        if imageinfo.identify(image)["family"] == "macos":
            csd.warning(parent, tr('Проверка образа'), tr('macOS в обычной виртуальной машине не запускается — '
                                                         'её можно проверить только на компьютере Mac.'))
            return
    except Exception:  # noqa: BLE001
        pass
    if "," in image:
        csd.warning(parent, tr('Проверка образа'), tr('В пути к образу есть запятая — QEMU такой путь не понимает. '
                                                     'Переименуйте файл или папку.'))
        return
    need = []
    if not qemu_bin():
        need.append("qemu-system-x86")
    if uefi and not ovmf():
        need.append("ovmf")
    if not shutil.which("qemu-img"):
        need.append("qemu-utils")

    def launch():
        if not qemu_bin() or (uefi and not ovmf()):
            csd.warning(parent, tr('Проверка образа'), tr('Установите вручную в терминале:') +
                        "\n\nsudo apt install qemu-system-x86 qemu-utils ovmf")
            return
        scratch = None
        if shutil.which("qemu-img"):
            import tempfile
            cache = os.path.join(os.path.expanduser("~/.cache"), "prism-files")
            os.makedirs(cache, exist_ok=True)
            fd, scratch = tempfile.mkstemp(prefix="vm-disk-", suffix=".qcow2", dir=cache)
            os.close(fd)
            if subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", scratch, "64G"],
                              capture_output=True).returncode != 0:
                os.remove(scratch)
                scratch = None
        proc = QProcess()
        _vms.append(proc)
        err = []
        proc.readyReadStandardError.connect(lambda: err.append(bytes(proc.readAllStandardError()).decode(errors="ignore")))

        def ended(code, _s):
            if proc in _vms:
                _vms.remove(proc)
            if scratch:
                try:
                    os.remove(scratch)
                except OSError:
                    pass
            if code != 0 and err:
                csd.warning(None, tr('Проверка образа'), tr('Виртуальная машина не запустилась:') + "\n\n" +
                            "".join(err)[-600:])
        proc.finished.connect(ended)
        proc.start(qemu_bin(), vm_args(None, uefi, image=image, scratch=scratch))
        win = parent.window() if parent is not None and hasattr(parent, "window") else None
        if win is not None and hasattr(win, "toast"):
            win.toast(tr('Запускаю образ в виртуальной машине. Образ не меняется; пустой диск для пробной '
                         'установки удалится после закрытия окна.'))

    if not need:
        launch()
        return
    if csd.ask(parent, tr('Проверка образа'),
               tr('Для проверки нужна виртуальная машина QEMU (пакеты {0}, около 100 МБ). '
                  'Установить сейчас? Понадобится пароль.').format(", ".join(need)),
               [(tr('Отмена'), "no", "normal"), (tr('Установить'), "yes", "primary")], kind="question") != "yes":
        return
    proc = QProcess(parent)
    _vms.append(proc)
    busy = csd.busy(parent, tr('Проверка образа'), tr('Установка…'))

    def done(code, _s):
        busy.close()
        if proc in _vms:
            _vms.remove(proc)
        if code == 0:
            launch()
        elif code not in (126, 127):
            csd.warning(parent, tr('Проверка образа'), tr('Установите вручную в терминале:') +
                        "\n\nsudo apt install " + " ".join(need))
    proc.finished.connect(done)
    proc.start("pkexec", ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", "-q",
                          "--no-install-recommends"] + need)


def disk_for_device(dev):
    """Раздел или диск (/dev/sdc1, /dev/sdc) → флешка из usb_disks() или None."""
    if not dev or not dev.startswith("/dev/"):
        return None
    whole = dev
    try:
        out = subprocess.run(["lsblk", "-ndo", "PKNAME", dev], capture_output=True, text=True, timeout=5).stdout.strip()
        if out:
            whole = "/dev/" + out.splitlines()[0].strip()
    except Exception:  # noqa: BLE001
        pass
    for d in usb_disks():
        if d["path"] == whole:
            return d
    return None


def stick_menu(menu, dev, parent):
    """Подменю «Запустить для проверки» для флешки (боковая панель, «Этот компьютер»)."""
    disk = disk_for_device(dev)
    if disk is None:
        return None
    sub = menu.addMenu(icons.svg_icon("play"), tr('Запустить для проверки'))
    sub.addAction(icons.svg_icon("play"), tr('Как современный компьютер (UEFI)'), lambda: test_in_vm(disk, parent, True))
    sub.addAction(icons.svg_icon("play"), tr('Как старый компьютер (BIOS)'), lambda: test_in_vm(disk, parent, False))
    from . import multiboot
    menu.addAction(icons.svg_icon("usb"), tr('Мультизагрузочная флешка…'),
                   lambda: multiboot.dialog(parent, dev=disk["path"]))
    return sub


def image_menu(menu, image, parent):
    """Подменю «Запустить для проверки» для контекстного меню образа."""
    sub = menu.addMenu(icons.svg_icon("play"), tr('Запустить для проверки'))
    sub.addAction(icons.svg_icon("play"), tr('Как современный компьютер (UEFI)'), lambda: run_image(image, parent, True))
    sub.addAction(icons.svg_icon("play"), tr('Как старый компьютер (BIOS)'), lambda: run_image(image, parent, False))
    if image.lower().endswith(".iso"):
        from . import multiboot
        menu.addAction(icons.svg_icon("usb"), tr('Добавить на мультизагрузочную флешку…'),
                       lambda: multiboot.dialog(parent, add=[image]))
    return sub


def vm_menu(button, disk_fn, prefer_uefi=True, image=None):
    """Кнопка «Пробный запуск»: флешку или сам образ — как современный (UEFI) или старый (BIOS) компьютер."""
    from PySide6.QtWidgets import QMenu, QWidgetAction
    m = QMenu(button)

    def header(text, sub):
        w = QLabel(f"<b>{text}</b><br><span style='opacity:0.7'>{sub}</span>")
        w.setContentsMargins(12, 6, 12, 4)
        w.setWordWrap(True)
        w.setMinimumWidth(320)
        a = QWidgetAction(m)
        a.setDefaultWidget(w)
        a.setEnabled(False)
        m.addAction(a)
        return w

    hs = header(tr('Флешку'), tr('Сначала выберите флешку'))
    a1 = m.addAction(icons.svg_icon("play"), "    " + tr('Как современный компьютер (UEFI)'))
    a2 = m.addAction(icons.svg_icon("play"), "    " + tr('Как старый компьютер (BIOS)'))
    a1.triggered.connect(lambda: disk_fn() and test_in_vm(disk_fn(), button, True))
    a2.triggered.connect(lambda: disk_fn() and test_in_vm(disk_fn(), button, False))
    if image:
        m.addSeparator()
        header(tr('Образ, ещё не записывая'), tr('Посмотреть, что скачано, до записи на флешку'))
        b1 = m.addAction(icons.svg_icon("disc"), "    " + tr('Как современный компьютер (UEFI)'))
        b2 = m.addAction(icons.svg_icon("disc"), "    " + tr('Как старый компьютер (BIOS)'))
        b1.triggered.connect(lambda: run_image(image, button, True))
        b2.triggered.connect(lambda: run_image(image, button, False))

    def update():
        dk = disk_fn()
        a1.setEnabled(bool(dk))
        a2.setEnabled(bool(dk))
        hs.setText(f"<b>{tr('Флешку')}</b><br><span style='opacity:0.7'>" +
                   (f"{dk['name']} · {dk['path']}" if dk else tr('Сначала выберите флешку')) + "</span>")
    m.aboutToShow.connect(update)
    button.setMenu(m)
    if not prefer_uefi:
        m.setDefaultAction(a2)


# ------------------------------------------------------------------ окно
_bg_writers = []      # остановленные записи, которые ещё убирают за собой после закрытия окна


class _GuardDialog(CsdDialog):
    """Окно записи: пока идёт запись, закрыть его можно только через вопрос «Остановить запись?»."""
    guard = None

    def reject(self):
        if self.guard is not None and self.guard():
            return                       # запись идёт — guard сам спросит и, если надо, остановит
        super().reject()


def dialog(image, parent=None):
    from . import csd
    from PySide6.QtWidgets import QComboBox, QStackedWidget, QFrame, QGridLayout
    if not available():
        csd.warning(parent, tr('Записать на флешку'), tr('Нужны программы pkexec и dd (пакеты policykit-1 и coreutils).'))
        return
    import time
    from . import imageinfo
    try:
        info = imageinfo.identify(image)
    except Exception:  # noqa: BLE001
        info = {"family": "other", "title": os.path.basename(image), "subtitle": "", "badge": ("svg:disc", "#7a7a7a"),
                "method": "dd", "verdict": None, "reasons": [], "facts": [], "unpacked": None}
    size = os.path.getsize(image)
    is_iso = image.lower().endswith(".iso")
    is_dmg = info.get("method") == "macos"
    is_win = info["family"] == "windows"
    is_mac = info["family"] == "macos"
    need_size = info.get("unpacked") or size
    src_disk = image_disk(image)
    kind = "windows" if is_win else ("linux" if is_iso else "img")
    d = _GuardDialog(None)               # отдельное окно: главным окном можно пользоваться во время записи
    d.setWindowTitle(tr('Записать образ на флешку'))
    d.resize(720, 860)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(20, 14, 20, 14)
    lay.setSpacing(12)
    flow = FlowHeader(os.path.basename(image), human_size(size), kind, badge=info["badge"])
    lay.addWidget(flow)
    steps = StepStrip(WinWriter.STEPS if is_win else (MacWriter.STEPS if is_dmg else Writer.STEPS))
    lay.addWidget(steps)

    stack = QStackedWidget()
    lay.addWidget(stack, 1)

    # ---- страница 1: настройка
    setup = QWidget()
    sl = QVBoxLayout(setup)
    sl.setContentsMargins(0, 0, 0, 0)
    sl.setSpacing(10)
    sl.addWidget(info_card(info))
    tools = windows_tools()
    mrow = QHBoxLayout()
    ml = QLabel(tr('Способ'))
    ml.setObjectName("Muted")
    mode = QComboBox()
    mode.addItem(icons.svg_icon("windows"),
                 tr('Для Windows: файлы на FAT32 — загрузка UEFI и BIOS'), "windows")
    mode.addItem(icons.svg_icon("disc"), tr('Образ как есть, байт в байт — для Linux и других загрузочных ISO'), "dd")
    mode.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    mode.setMinimumContentsLength(16)
    if is_dmg:
        mode.clear()
        mode.addItem(icons.svg_icon("disc"), tr('macOS: распаковать образ DMG и записать на флешку'), "macos")
        mode.setEnabled(False)
    else:
        mode.setCurrentIndex(0 if info.get("method") == "windows" else 1)
        if not is_iso:
            mode.setEnabled(False)          # .img — только побайтово
    mrow.addWidget(ml)
    mrow.addWidget(mode, 1)
    sl.addLayout(mrow)
    note = QLabel()
    note.setWordWrap(True)
    note.setObjectName("NoteBox")
    sl.addWidget(note)
    opts = QVBoxLayout()
    bios_box = WrapCheck(tr('Загрузка и на старых компьютерах с BIOS (не только UEFI)'))
    bios_box.setChecked(tools["bios"])
    bios_box.setEnabled(tools["bios"])
    verify = WrapCheck(tr('Проверить флешку после записи (дольше, но надёжнее)'))
    verify.setChecked(True)
    opts.addWidget(bios_box)
    opts.addWidget(verify)
    sl.addLayout(opts)
    inst = QPushButton(icons.svg_icon("download"), tr('Установить недостающие пакеты'))
    sl.addWidget(inst, 0, Qt.AlignLeft)
    # ---- настройки установки Windows 10/11 (файл autounattend.xml на флешке)
    from . import winsetup
    from PySide6.QtWidgets import QLineEdit
    build = info.get("build") or 0
    win11 = build >= 22000
    ws_ok = is_win and build >= 10240 and not info.get("server")
    is_build = bool(info.get("verdict")) and info["verdict"][0] in ("modified", "unsure")
    ws = QFrame()
    ws.setObjectName("Card")
    wl = QVBoxLayout(ws)
    wl.setContentsMargins(14, 10, 14, 10)
    wl.setSpacing(6)
    wt = QLabel(tr('Настройки установки Windows'))
    wtf = QFont(wt.font())
    wtf.setBold(True)
    wt.setFont(wtf)
    wl.addWidget(wt)
    if is_build:
        bnote = QLabel(tr('Это сборка: автор обычно уже снял ограничения и настроил установку сам. Поэтому галочки '
                          'выключены — включайте только то, чего, по описанию автора, в сборке нет. Двойные '
                          'настройки могут помешать установке.'))
        bnote.setWordWrap(True)
        bnote.setObjectName("NoteBox")
        wl.addWidget(bnote)
    o_bypass = WrapCheck(tr('Убрать требования TPM 2.0, Secure Boot и 4 ГБ памяти — Windows 11 встанет '
                            'на старый компьютер, в том числе без UEFI'))
    o_bypass_note = QLabel(tr('Microsoft не гарантирует обновления для компьютеров, которые не соответствуют '
                              'требованиям Windows 11.'))
    o_bypass_note.setObjectName("Muted")
    o_bypass_note.setWordWrap(True)
    o_bypass_note.setContentsMargins(26, 0, 0, 0)
    o_account = WrapCheck(tr('Не требовать учётную запись Microsoft и интернет при установке'))
    o_account_note = QLabel("⚠ " + tr('В Windows 11 25H2 и новее Microsoft закрывает способы установки без учётной '
                                      'записи. Если установщик всё же попросит войти — значит, этот способ в вашей '
                                      'версии уже не работает.'))
    o_account_note.setObjectName("Muted")
    o_account_note.setWordWrap(True)
    o_account_note.setContentsMargins(26, 0, 0, 0)
    urow = QHBoxLayout()
    o_user = QCheckBox(tr('Создать локального пользователя:'))
    uname = QLineEdit(winsetup.default_user())
    uname.setMaxLength(20)
    uname.setMaximumWidth(200)
    urow.addWidget(o_user)
    urow.addWidget(uname)
    urow.addStretch()
    uerr = QLabel()
    uerr.setStyleSheet(f"color: {RED};")
    uerr.hide()
    o_privacy = WrapCheck(tr('Не задавать вопросы о конфиденциальности (отключить сбор данных)'))
    o_region = WrapCheck(tr('Язык, раскладка и часовой пояс — как на этом компьютере'))
    o_bitlocker = WrapCheck(tr('Отключить автоматическое шифрование диска BitLocker'))
    if not is_build:
        for b in (o_bypass, o_account, o_user, o_privacy):
            b.setChecked(True)
    for b in (o_bypass, o_bypass_note, o_account, o_account_note):
        wl.addWidget(b)
    wl.addLayout(urow)
    wl.addWidget(uerr)
    for b in (o_privacy, o_region, o_bitlocker):
        wl.addWidget(b)
    wnote = QLabel(tr('Пароль пользователя будет пустым — при первом входе Windows попросит задать свой. '
                      'Настройки записываются на флешку файлом autounattend.xml, сам образ не меняется.'))
    wnote.setObjectName("Muted")
    wnote.setWordWrap(True)
    wl.addWidget(wnote)
    o_bypass.setVisible(win11)
    o_bypass_note.setVisible(win11)
    o_account_note.setVisible(build >= 26200)
    o_bypass.toggled.connect(lambda v: o_bypass_note.setEnabled(v))
    o_account.toggled.connect(lambda v: o_account_note.setEnabled(v))
    if info.get("has_unattend"):
        for b in (o_bypass, o_account, o_user, o_privacy, o_region, o_bitlocker):
            b.setChecked(False)
            b.setEnabled(False)
        uname.setEnabled(False)
        wnote.setText("⚠ " + tr('В образе уже есть свой файл автоматической установки — эти настройки недоступны, '
                                'установка пойдёт по правилам автора сборки.'))

    def user_check(*_):
        uname.setEnabled(o_user.isChecked() and not info.get("has_unattend"))
        err = winsetup.check_user(uname.text()) if o_user.isChecked() else ""
        uerr.setText(tr(err) if err else "")
        uerr.setVisible(bool(err))
        if "go" in state_ui:
            state_ui["go_ok"]()
    state_ui = {}
    o_user.toggled.connect(user_check)
    uname.textChanged.connect(user_check)
    sl.addWidget(ws)

    def unattend_xml():
        if not (ws_ok and ws.isVisible()) or info.get("has_unattend"):
            return ""
        opts = {"bypass": win11 and o_bypass.isChecked(), "no_account": o_account.isChecked(),
                "user": uname.text().strip() if o_user.isChecked() else "", "privacy": o_privacy.isChecked(),
                "regional": o_region.isChecked(), "no_bitlocker": o_bitlocker.isChecked()}
        if not any(opts.values()):
            return ""
        return winsetup.build(opts, info.get("archs") or ["x64"])
    lst = QListWidget()            # список флешек — данные для меню выбора (сам на экране не показывается)
    lst.hide()
    on_stick = QLabel("⚠ " + tr('Образ лежит на одной из флешек — её выбрать нельзя, иначе образ сотрётся. '
                                'Чтобы записать именно на неё, сначала скопируйте образ на компьютер.'))
    on_stick.setWordWrap(True)
    on_stick.setObjectName("NoteBox")
    on_stick.hide()
    sl.insertWidget(0, on_stick)
    empty = QLabel(tr('Флешка не найдена — вставьте её, она появится сама.'))
    empty.setWordWrap(True)
    empty.setObjectName("NoteBox")
    sl.insertWidget(0, empty)
    sl.addStretch()
    from PySide6.QtWidgets import QScrollArea
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setWidget(setup)
    stack.addWidget(scroll)

    # ---- страница 2: ход записи и результат
    run = QWidget()
    rl = QVBoxLayout(run)
    rl.setContentsMargins(0, 4, 0, 0)
    rl.setSpacing(10)
    card = QFrame()
    card.setObjectName("Card")
    cg = QGridLayout(card)
    cg.setContentsMargins(18, 14, 18, 14)
    cg.setHorizontalSpacing(24)
    cg.setVerticalSpacing(4)
    big = QLabel("0%")
    bf = QFont(big.font())
    bf.setPointSizeF(bf.pointSizeF() * 2.6)
    bf.setBold(True)
    big.setFont(bf)
    cg.addWidget(big, 0, 0, 2, 1, Qt.AlignVCenter)
    stat = {}
    for i, (k, title) in enumerate((("elapsed", tr('Прошло')), ("left", tr('Осталось')),
                                    ("speed", tr('Скорость')))):
        t = QLabel(title)
        t.setObjectName("Muted")
        v = QLabel("—")
        vf = QFont(v.font())
        vf.setPointSizeF(vf.pointSizeF() * 1.25)
        vf.setBold(True)
        v.setFont(vf)
        cg.addWidget(t, 0, i + 1)
        cg.addWidget(v, 1, i + 1)
        stat[k] = v
    cg.setColumnStretch(0, 1)
    rl.addWidget(card)
    bar = QProgressBar()
    bar.setRange(0, 1000)
    bar.setFixedHeight(10)
    bar.setTextVisible(False)
    rl.addWidget(bar)
    arow = QHBoxLayout()
    acol = QVBoxLayout()
    acol.setSpacing(2)
    action = QLabel()
    action.setWordWrap(True)
    action.setObjectName("Muted")
    acol.addWidget(action)
    curfile = QLabel()
    curfile.setStyleSheet("font-family: monospace;")
    curfile.setWordWrap(True)
    curfile.hide()
    acol.addWidget(curfile)
    arow.addLayout(acol, 1)
    logbtn = QPushButton(icons.svg_icon("terminal"), tr('Журнал'))
    logbtn.setCheckable(True)
    logbtn.setToolTip(tr('Подробный журнал записи: этапы, каждый записываемый файл, сообщения программ'))
    arow.addWidget(logbtn, 0, Qt.AlignTop)
    rl.addLayout(arow)
    chart = SpeedChart()
    view = QStackedWidget()          # график или журнал — на одном месте, окно не переполняется
    view.addWidget(chart)
    rl.addWidget(view, 1)
    tiles = QHBoxLayout()
    tiles.setSpacing(8)
    tile = {}
    for k, title in (("written", tr('Записано')), ("avg", tr('Средняя')), ("peak", tr('Пик')),
                     ("port", tr('Подключение'))):
        fr = QFrame()
        fr.setObjectName("Card")
        fl = QVBoxLayout(fr)
        fl.setContentsMargins(12, 8, 12, 8)
        fl.setSpacing(0)
        t = QLabel(title)
        t.setObjectName("Muted")
        v = QLabel("—")
        vf = QFont(v.font())
        vf.setBold(True)
        v.setFont(vf)
        fl.addWidget(t)
        fl.addWidget(v)
        tiles.addWidget(fr, 1)
        tile[k] = v
    rl.addLayout(tiles)
    from PySide6.QtWidgets import QPlainTextEdit
    console = QPlainTextEdit()
    console.setReadOnly(True)
    console.setMaximumBlockCount(3000)
    console.setMinimumHeight(170)
    console.setStyleSheet("QPlainTextEdit { background: #0f1115; color: #c8ccd4; border-radius: 10px; "
                          "border: 1px solid rgba(255,255,255,0.08); padding: 8px; "
                          "font-family: 'JetBrains Mono', 'Ubuntu Mono', monospace; }")
    view.addWidget(console)
    logbtn.toggled.connect(lambda on: view.setCurrentIndex(1 if on else 0))
    logbtn.toggled.connect(lambda on: logbtn.setText(tr('График') if on else tr('Журнал')))
    logbtn.toggled.connect(lambda on: logbtn.setIcon(icons.svg_icon("pie" if on else "terminal")))
    tip_box = QFrame()
    tip_box.setObjectName("NoteBox")
    tbl = QHBoxLayout(tip_box)
    tbl.setContentsMargins(10, 6, 6, 6)
    port_tip = QLabel()
    port_tip.setWordWrap(True)
    port_tip.setStyleSheet("background: transparent; border: none;")
    tip_x = QPushButton("✕")
    tip_x.setFlat(True)
    tip_x.setFixedSize(26, 26)
    tip_x.setToolTip(tr('Закрыть'))
    tip_x.setCursor(Qt.PointingHandCursor)
    tip_x.clicked.connect(tip_box.hide)
    tbl.addWidget(port_tip, 1)
    tbl.addWidget(tip_x, 0, Qt.AlignTop)
    tip_box.hide()
    rl.addWidget(tip_box)
    result = QLabel()
    result.setWordWrap(True)
    result.hide()
    rl.addWidget(result)
    after = QLabel(tr('Флешку можно сразу проверить: она запустится в окне виртуальной машины так же, как на '
                      'компьютере. На саму флешку при этом ничего не записывается — закройте окно, когда '
                      'увидите начало установки.'))
    after.setWordWrap(True)
    after.setObjectName("NoteBox")
    after.hide()
    rl.addWidget(after)
    run_scroll = QScrollArea()
    run_scroll.setWidgetResizable(True)
    run_scroll.setFrameShape(QFrame.NoFrame)
    run_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    run_scroll.setWidget(run)
    stack.addWidget(run_scroll)

    # ---- кнопки
    row = QHBoxLayout()
    refresh = QPushButton(icons.svg_icon("refresh"), tr('Обновить'))
    refresh.hide()                 # список флешек обновляется сам
    test = QPushButton(icons.svg_icon("play"), tr('Пробный запуск'))
    test.setToolTip(tr('Запустить флешку или сам образ в окне виртуальной машины — как на настоящем '
                       'компьютере. Ничего не записывается и не меняется.'))
    again = QPushButton(tr('Записать ещё раз'))
    again.hide()
    row.addWidget(refresh)
    row.addWidget(test)
    row.addWidget(again)
    if image.lower().endswith(".iso"):
        multi = QPushButton(icons.svg_icon("usb"), tr('Несколько систем…'))
        multi.setToolTip(tr('Добавить образ на мультизагрузочную флешку: несколько систем на одной флешке '
                            'и меню выбора при загрузке'))

        def _multi():
            from . import multiboot
            dk = cur_disk()
            if state.get("w") is not None:
                return
            d.accept()
            multiboot.dialog(parent, add=[image], dev=dk["path"] if dk else None)
        multi.clicked.connect(_multi)
        row.addWidget(multi)
    row.addStretch()
    helpb = QPushButton(icons.svg_icon("info"), tr('Справка'))
    helpb.setToolTip(tr('Справка: загрузочные флешки'))

    def _help():
        from .help import show_help
        show_help(d, "usb")
    helpb.clicked.connect(_help)
    row.addWidget(helpb)
    close = QPushButton(tr('Закрыть'))
    go = QPushButton(tr('Записать'))
    go.setObjectName("Danger")
    go.setEnabled(False)
    row.addWidget(close)
    row.addWidget(go)
    lay.addLayout(row)
    state = {"w": None, "disk": None}

    def cur_disk():
        it = lst.currentItem()
        return it.data(Qt.UserRole) if it is not None else state["disk"]
    vm_menu(test, cur_disk, prefer_uefi=True, image=None if is_mac or is_dmg else image)
    test.setVisible(not is_mac)     # macOS в обычной виртуальной машине не запускается

    def need_pkgs():
        if mode.currentData() == "macos":
            return [] if shutil.which("dmg2img") else ["dmg2img"]
        pk = []
        if not tools["base"]:
            pk += ["dosfstools", "rsync", "util-linux", "fdisk"]
        if not tools["wim"]:
            pk.append("wimtools")
        if not tools["bios"]:
            pk += ["grub-pc-bin", "grub2-common"]
        if info.get("big_other") and not tools["ntfs"]:
            pk.append("ntfs-3g")
        if info.get("big_other") and not tools["uefi_grub"]:
            pk.append("grub-efi-amd64-bin")
        return pk

    def mode_changed(*_):
        winm = mode.currentData() == "windows"
        macm = mode.currentData() == "macos"
        ws.setVisible(winm and ws_ok)
        bios_box.setVisible(winm)
        verify.setVisible(not winm)
        inst.setVisible((winm or macm) and bool(need_pkgs()))
        if macm:
            steps.set_keys(MacWriter.STEPS if verify.isChecked() else ("unpack", "prepare", "write", "done"))
        else:
            steps.set_keys(WinWriter.STEPS if winm else (Writer.STEPS if verify.isChecked() else
                                                         ("prepare", "write", "done")))
        if macm:
            parts = [tr('Образ будет распакован в домашнюю папку (нужно {0} свободного места), записан на флешку '
                        'и удалён.').format(human_size(need_size)),
                     tr('Флешка загрузится на компьютере Mac: при включении удерживайте клавишу Option (⌥).')]
            if not shutil.which("dmg2img"):
                parts.insert(0, "⚠ " + tr('Для распаковки нужен пакет dmg2img.'))
            note.setText("\n".join(parts))
            return
        if winm:
            parts = []
            if not tools["base"]:
                parts.append("⚠ " + tr('Не хватает программ: {0} (пакеты dosfstools, rsync, util-linux).').format(
                    ", ".join(tools["missing"])))
            parts.append(tr('Флешка будет размечена заново (один раздел FAT32), файлы Windows скопируются на неё.'))
            if tools["wim"]:
                parts.append(tr('Большой install.wim (больше 4 ГБ) будет разделён на части — установка их понимает.'))
            else:
                parts.append(tr('Если в образе install.wim больше 4 ГБ, понадобится пакет wimtools — он же добавляет '
                                'загрузчик UEFI для Windows 7.'))
            if not tools["bios"]:
                parts.append(tr('Для загрузки на старых компьютерах с BIOS нужен пакет grub-pc-bin.'))
            if info.get("big_other"):
                parts.append(tr('В образе есть файлы больше 4 ГБ ({0}) — флешка будет размечена в NTFS. С UEFI она '
                                'загрузится при отключённом Secure Boot.').format(info["big_other"]))
            parts.append(tr('Флешка загружается и с UEFI, и в режиме Legacy (CSM) — отдельные флешки для дисков '
                            'GPT и MBR не нужны. Важно, как вы загрузитесь: через UEFI Windows установится на диск '
                            'GPT, через Legacy — на диск MBR.') if bios_box.isChecked() and tools["bios"] else
                         tr('Флешка загружается через UEFI — Windows установится на диск GPT. Для старых компьютеров '
                            'и дисков MBR включите загрузку с BIOS ниже.'))
            if info.get("verdict") and info["verdict"][0] in ("modified", "unsure"):
                parts.append(tr('Сборка записывается так же, как оригинальный образ. Её собственные загрузчики '
                                'и файлы переносятся без изменений.'))
            if not is_win:
                parts.append("⚠ " + tr('Это не похоже на образ Windows — для него лучше способ «как есть».'))
            note.setText("\n".join(parts))
        else:
            if is_win:
                note.setText("⚠ " + tr('Это образ Windows: записанная побайтово флешка обычно не загружается — '
                                       'выберите способ «Для Windows».'))
            elif is_mac:
                note.setText(tr('Образ macOS запишется как есть. Флешка загрузится на компьютере Mac: при включении '
                                'удерживайте клавишу Option (⌥).'))
            elif info.get("warn"):
                note.setText("⚠ " + tr('В этом образе нет загрузочной записи для флешки — с флешки он может не '
                                       'загрузиться. Обычно так бывает у образов для дисков DVD.'))
            else:
                note.setText(tr('Флешка будет точной копией образа — так записывают Ubuntu, Mint, Fedora и другие '
                                'Linux, а также готовые образы .img.'))

    def install_missing():
        from PySide6.QtCore import QProcess
        pk = need_pkgs()
        if not pk:
            return
        inst.setEnabled(False)
        inst.setText(tr('Установка…'))
        proc = QProcess(d)
        d._inst_proc = proc

        def done(code, _s):
            tools.update(windows_tools())
            bios_box.setEnabled(tools["bios"])
            bios_box.setChecked(tools["bios"])
            inst.setEnabled(True)
            inst.setText(tr('Установить недостающие пакеты'))
            mode_changed()
            if code != 0 and need_pkgs():
                csd.warning(d, tr('Ошибка'), tr('Установите вручную в терминале:') +
                            "\n\nsudo apt install " + " ".join(need_pkgs()))
        proc.finished.connect(done)
        proc.start("pkexec", ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", "-q",
                              "--no-install-recommends"] + pk)
    inst.clicked.connect(install_missing)

    def fill():
        keep = cur_disk()["path"] if lst.currentItem() is not None else None
        lst.blockSignals(True)
        lst.clear()
        for disk in usb_disks():
            _mb, pname = usb_speed(disk["path"])
            disk["port"] = pname
            it = QListWidgetItem(icons.svg_icon("usb"), f"{disk['name']} · {human_size(disk['size'])} · "
                                 f"{disk['path']}" + (f" · {pname}" if pname else ""))
            it.setData(Qt.UserRole, disk)
            if disk["path"] == src_disk:
                it.setFlags(it.flags() & ~Qt.ItemIsEnabled)
                it.setText(it.text() + " — " + tr('здесь лежит сам образ'))
                it.setToolTip(tr('Образ находится на этой флешке: запись стёрла бы его. Скопируйте образ на '
                                 'компьютер или выберите другую флешку.'))
            elif disk["size"] and disk["size"] < need_size:
                it.setFlags(it.flags() & ~Qt.ItemIsEnabled)
                it.setToolTip(tr('Флешка меньше образа'))
            lst.addItem(it)
        empty.setVisible(lst.count() == 0)
        on_stick.setVisible(any(dd["path"] == src_disk for dd in usb_disks()) if src_disk else False)
        for i in range(lst.count()):
            if keep and lst.item(i).data(Qt.UserRole)["path"] == keep:
                lst.setCurrentRow(i)
        enabled = [i for i in range(lst.count()) if lst.item(i).flags() & Qt.ItemIsEnabled]
        if lst.currentItem() is None and len(enabled) == 1:
            lst.setCurrentRow(enabled[0])
        lst.blockSignals(False)
        sel_changed()

    def pick():
        """Меню выбора флешки под карточкой «Выберите флешку»."""
        from PySide6.QtWidgets import QMenu
        from PySide6.QtCore import QPoint
        fill()
        m = QMenu(d)
        m.setToolTipsVisible(True)
        if lst.count() == 0:
            a = m.addAction(tr('Флешка не найдена — вставьте её, она появится сама.'))
            a.setEnabled(False)
        for i in range(lst.count()):
            it = lst.item(i)
            a = m.addAction(icons.svg_icon("usb"), it.text())
            a.setCheckable(True)
            a.setChecked(lst.currentRow() == i)
            a.setEnabled(bool(it.flags() & Qt.ItemIsEnabled))
            if it.toolTip():
                a.setToolTip(it.toolTip())
            a.triggered.connect(lambda _c=False, i=i: lst.setCurrentRow(i))
        r = flow.target_rect()
        m.exec(flow.mapToGlobal(QPoint(int(r.left()), int(r.bottom()) + 4)))
    flow.targetClicked.connect(pick)
    # флешку вставили или вынули — список и карточка обновляются сами
    watch = QTimer(d)
    watch.setInterval(2000)
    seen = {"v": None}

    def poll():
        if state.get("w") is not None or stack.currentIndex() != 0:
            return
        now = tuple(sorted((x["path"], x["size"]) for x in usb_disks()))
        if now != seen["v"]:
            seen["v"] = now
            fill()
    watch.timeout.connect(poll)
    watch.start()

    def sel_changed(*_):
        it = lst.currentItem()
        ok = it is not None and bool(it.flags() & Qt.ItemIsEnabled)
        go.setEnabled(ok)
        test.setEnabled(it is not None or not is_mac)
        if it is not None:
            disk = it.data(Qt.UserRole)
            flow.need_pick = False
            flow.set_target(disk["name"], f"{human_size(disk['size'])} · {disk['path']}" +
                            (f" · {disk['port']}" if disk.get("port") else ""))
        else:
            flow.need_pick = True
            flow.set_target(tr('Выберите флешку'), tr('Нажмите здесь') if lst.count() else
                            tr('Вставьте флешку'))
    lst.currentItemChanged.connect(sel_changed)
    refresh.clicked.connect(fill)
    mode.currentIndexChanged.connect(mode_changed)
    verify.toggled.connect(mode_changed)
    bios_box.toggled.connect(mode_changed)
    fill()
    mode_changed()

    def to_setup():
        stack.setCurrentIndex(0)
        ws.setEnabled(True)
        logbtn.setChecked(False)
        go.show()
        flow.pickable = True
        test.setVisible(not is_mac)
        test.setObjectName("")
        test.style().unpolish(test)
        test.style().polish(test)
        again.hide()
        flow.reset()
        steps.reset()
        fill()
    again.clicked.connect(to_setup)

    def start():
        it = lst.currentItem()
        if it is None:
            return
        disk = it.data(Qt.UserRole)
        if disk["path"] in image_disks(image):
            csd.warning(d, tr('Записать на флешку'), tr('Образ находится на этой флешке: запись стёрла бы его. '
                                                        'Скопируйте образ на компьютер или выберите другую флешку.'))
            return
        if csd.ask(d, tr('Всё на флешке будет стёрто'),
                   tr('На «{0}» ({1}) будет записан образ. Все файлы на этой флешке исчезнут безвозвратно. '
                      'Продолжить?').format(disk["name"], human_size(disk["size"])),
                   [(tr('Отмена'), "no", "normal"), (tr('Стереть и записать'), "yes", "danger")]) != "yes":
            return
        if mode.currentData() == "windows":
            if not tools["base"]:
                csd.warning(d, tr('Записать на флешку'), note.text())
                return
            if ws.isVisible() and o_user.isChecked() and winsetup.check_user(uname.text()):
                csd.warning(d, tr('Настройки установки Windows'), tr(winsetup.check_user(uname.text())))
                return
            w = WinWriter(image, disk, bios_box.isChecked(), unattend_xml())
        elif mode.currentData() == "macos":
            if not shutil.which("dmg2img"):
                csd.warning(d, tr('Записать на флешку'), tr('Для распаковки нужен пакет dmg2img.'))
                return
            w = MacWriter(image, disk, verify.isChecked(), info.get("unpacked"))
        else:
            w = Writer(image, disk, verify.isChecked())
        state["w"], state["disk"] = w, disk
        stack.setCurrentIndex(1)
        for x in (refresh, go, test):
            x.hide()
        flow.pickable = False
        ws.setEnabled(False)
        result.hide()
        after.hide()
        card.show()
        bar.show()
        bar.setValue(0)
        big.setText("0%")
        for v in list(stat.values()) + list(tile.values()):
            v.setText("—")
        chart.reset()
        console.clear()
        curfile.hide()
        tip_box.hide()
        mbps, pname = usb_speed(disk["path"])
        if pname:
            tile["port"].setText(pname)
            chart.ceiling = mbps * 125000 * 0.7
            tile["port"].setToolTip(tr('Скорость соединения, которую сообщает система: {0} Мбит/с').format(mbps))
        speed_port = {"mbps": mbps, "name": pname, "shown": False}
        close.setText(tr('Остановить'))
        flow.set_value(0)
        t0 = time.monotonic()
        samples = []          # (время, промилле) — для оценки оставшегося времени
        speed = {"b": None, "t": None, "v": None, "hist": [], "peak": 0.0, "first": None, "last": None,
                 "data": False}

        def tick():
            stat["elapsed"].setText(fmt_time(time.monotonic() - t0))
            if speed["data"]:
                chart.add(speed["v"] or 0)
        clock = QTimer(d)
        clock.timeout.connect(tick)
        clock.start(1000)
        state["clock"] = clock

        def on_phase(key):
            steps.set_phase(key)
            speed["hist"] = []
            speed["first"] = None

        log_col = {"step": "#62a0ea", "file": "#9aa0a6", "info": "#c8ccd4", "warn": "#f6c177", "error": "#ff7b72"}

        def on_log(kind, text):
            import html
            stamp = fmt_time(time.monotonic() - t0)
            mark = {"step": "▶", "file": "  ", "info": "·", "warn": "⚠", "error": "✘"}.get(kind, "·")
            weight = "font-weight:600;" if kind == "step" else ""
            console.appendHtml(f"<span style='color:#5c6370'>{stamp}</span>&nbsp;"
                               f"<span style='color:{log_col.get(kind, '#c8ccd4')};{weight}'>{mark} "
                               f"{html.escape(text)}</span>")
            if kind == "file":
                curfile.setText("📄 " + text)
                curfile.show()
            elif kind == "step":
                curfile.hide()

        def prog(pm, text, done_b):
            now = time.monotonic()
            if text:
                action.setText(text)
            if pm >= 0:
                bar.setValue(pm)
                big.setText(f"{pm // 10}%")
                flow.set_value(pm)
                samples.append((now, pm))
                while len(samples) > 2 and now - samples[0][0] > 30:
                    samples.pop(0)
                (ta, pa), (tb, pb) = samples[0], samples[-1]
                if tb - ta >= 4 and pb > pa and pm < 1000:
                    stat["left"].setText("≈ " + fmt_time((1000 - pb) * (tb - ta) / (pb - pa)))
            if done_b is not None:
                h = speed["hist"]
                h.append((now, done_b))
                while len(h) > 2 and now - h[0][0] > 6:
                    h.pop(0)
                if len(h) >= 2 and h[-1][0] - h[0][0] >= 1:
                    bps = (h[-1][1] - h[0][1]) / (h[-1][0] - h[0][0])
                    if bps >= 0:
                        speed["v"] = bps
                        speed["data"] = True
                        stat["speed"].setText(human_size(int(bps)) + tr('/с'))
                        if bps > speed["peak"]:
                            speed["peak"] = bps
                            tile["peak"].setText(human_size(int(bps)) + tr('/с'))
                if speed["first"] is None:
                    speed["first"] = (now, done_b)
                ft, fb = speed["first"]
                if now - ft >= 2 and done_b >= fb:
                    avg = (done_b - fb) / (now - ft)
                    tile["avg"].setText(human_size(int(avg)) + tr('/с'))
                    # подсказка про порт — только когда она по делу: скорость упирается в USB 2.0
                    if now - ft >= 45 and not speed_port["shown"] and 0 < speed_port["mbps"] <= 480:
                        speed_port["shown"] = True
                        if avg >= 18 * 1024 * 1024:
                            port_tip.setText("ℹ " + tr('Флешка работает в режиме {0}, и скорость упирается в него. '
                                                       'Переставьте её в другой разъём — на многих ноутбуках только '
                                                       'один из них USB 3 — и вставляйте быстро, до упора.').format(
                                                           speed_port["name"]))
                        else:
                            port_tip.setText("ℹ " + tr('Флешка пишет около {0} — это её собственная скорость, порт '
                                                       'тут ни при чём. Весь образ ({1}) запишется примерно за {2}. '
                                                       'Быстрее справится флешка USB 3 со скоростью записи от '
                                                       '30 МБ/с.').format(human_size(int(avg)) + tr('/с'),
                                                                          human_size(need_size),
                                                                          fmt_dur(need_size / max(avg, 1))))
                        tip_box.show()
                tile["written"].setText(human_size(done_b))

        def fin(ok, msg):
            state["w"] = None
            speed["data"] = False
            on_log("step" if ok else "error", msg.split("\n")[0])
            curfile.hide()
            clock.stop()
            tick()
            close.setText(tr('Закрыть'))
            close.setEnabled(True)
            w.cleanup_stop()
            flow.finish(ok)
            if not ok:
                steps.fail()
            stat["left"].setText("0:00" if ok else "—")
            if ok:
                bar.setValue(1000)
                big.setText("100%")
            result.setText(("✔ " if ok else "⚠ ") + msg)
            result.setStyleSheet(f"color: {GREEN if ok else RED}; font-weight: 600; font-size: 1.1em;")
            result.show()
            action.setText("")
            after.setVisible(ok and not is_mac)
            test.setVisible(ok and not is_mac)
            if ok:
                test.setObjectName("Primary")
                test.style().unpolish(test)
                test.style().polish(test)
            again.show()
            win = parent.window() if parent is not None else None
            if win is not None and hasattr(win, "toast") and ok:
                win.toast(msg)
                if hasattr(win, "sidebar"):
                    win.sidebar.refresh_drives()
        from .qtutil import on_ui
        on_ui(w.phase, on_phase, d)
        on_ui(w.log, on_log, d)
        on_ui(w.progress, prog, d)
        on_ui(w.finished_all, fin, d)
        from .qtutil import hold as _hold
        _hold(w)
        w.start()

    def guard():
        """Окно пытаются закрыть (крестик, Esc). Во время записи — спросить, иначе закрыть."""
        if state["w"] is None:
            return False
        on_close()
        return True
    d.guard = guard

    def on_close():
        w = state["w"]
        if w is not None:
            if not w.isRunning() or w._stop:
                # остановка уже идёт — окно можно закрыть, флешка отключится сама
                _bg_writers.append(w)
                w.finished.connect(lambda: _bg_writers.remove(w) if w in _bg_writers else None)
                state["w"] = None
                CsdDialog.reject(d)
                return
            if csd.question(d, tr('Остановить запись?'),
                            tr('Флешка останется недописанной — её нужно будет записать заново.'), yes=tr('Остановить')):
                w.stop()
                close.setEnabled(False)
                close.setText(tr('Останавливаю…'))
                action.setText(tr('Останавливаю запись и отключаю флешку…'))
            return
        CsdDialog.reject(d)

    go.clicked.connect(start)
    close.clicked.connect(on_close)
    from . import tasks
    key = f"usb-{id(d)}"
    tasks.register(key, tr('Запись на флешку: {0}').format(os.path.basename(image)),
                   lambda: state["w"] is not None and state["w"].isRunning(),
                   lambda: state["w"].stop() if state["w"] is not None else None, lambda: state["w"])

    def on_finished(*_):
        tasks.unregister(key)
        w = state["w"]
        if w is not None and w.isRunning():     # окно закрылось вместе с программой — остановить и убрать за собой
            w.stop()
            _bg_writers.append(w)
    d.finished.connect(on_finished)
    tasks.keep(d)
