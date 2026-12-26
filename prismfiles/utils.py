# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Общие вспомогательные функции: размеры, папки XDG, открытие файлов, приложения."""
import os
import re
import shlex
import shutil
import subprocess
import configparser
from functools import lru_cache

from PySide6.QtCore import QUrl, QStandardPaths, QStorageInfo, QMimeDatabase, QFileInfo, QObject, Signal
from PySide6.QtGui import QDesktopServices

from .i18n import tr, items_text, size_units, decimal_sep  # noqa: F401

APP_NAME = "Prism Files"
APP_ID = "prism-files"
TRASH_LOCATION = "trash://"
COMPUTER_LOCATION = "computer://"
NETWORK_LOCATION = "network://"


def is_special(location):
    """Особые страницы (не папки на диске): «Этот компьютер» и «Сеть»."""
    return location in (COMPUTER_LOCATION, NETWORK_LOCATION)

DATA_DIR = os.path.join(
    os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")), APP_ID
)
os.makedirs(DATA_DIR, exist_ok=True)

_mime_db = QMimeDatabase()


def human_size(n):
    if n is None or n < 0:
        return "—"
    units = size_units()
    f = float(n)
    for i, u in enumerate(units):
        if f < 1024 or i == len(units) - 1:
            if i == 0:
                return f"{int(f)} {u}"
            return f"{f:.1f} {u}".replace(".", decimal_sep())
        f /= 1024
    return f"{n} {units[0]}"


def trash_dir():
    return os.path.join(
        os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")), "Trash"
    )


def trash_files_dir():
    d = os.path.join(trash_dir(), "files")
    if not os.path.isdir(d):
        try:
            os.makedirs(d, exist_ok=True)       # у нового пользователя корзины ещё нет
            os.makedirs(os.path.join(trash_dir(), "info"), exist_ok=True)
        except OSError:
            pass
    return d


@lru_cache(maxsize=1)
def xdg_dirs():
    """Стандартные папки пользователя: (ключ, название, путь, имя иконки)."""
    SP = QStandardPaths.StandardLocation
    home = os.path.expanduser("~")
    spec = [
        ("home", tr('Домашняя папка'), home, "user-home"),
        ("desktop", tr('Рабочий стол'), QStandardPaths.writableLocation(SP.DesktopLocation), "user-desktop"),
        ("documents", tr('Документы'), QStandardPaths.writableLocation(SP.DocumentsLocation), "folder-documents"),
        ("downloads", tr('Загрузки'), QStandardPaths.writableLocation(SP.DownloadLocation), "folder-download"),
        ("pictures", tr('Изображения'), QStandardPaths.writableLocation(SP.PicturesLocation), "folder-pictures"),
        ("music", tr('Музыка'), QStandardPaths.writableLocation(SP.MusicLocation), "folder-music"),
        ("videos", tr('Видео'), QStandardPaths.writableLocation(SP.MoviesLocation), "folder-videos"),
    ]
    out = []
    for key, label, path, icon in spec:
        if not path:
            continue
        if key != "home" and (os.path.normpath(path) == os.path.normpath(home) or not os.path.isdir(path)):
            continue
        out.append((key, label, path, icon))
    return out


def special_folder_icon(path):
    p = os.path.normpath(path)
    for _key, _label, fpath, icon in xdg_dirs():
        if os.path.normpath(fpath) == p:
            return icon
    if p == os.path.normpath(trash_files_dir()):
        return trash_icon_name()
    return None


def trash_icon_name():
    """«Полная» или «пустая» корзина — как в теме значков пользователя."""
    try:
        with os.scandir(trash_files_dir()) as it:
            full = any(True for _ in it)
    except OSError:
        full = False
    return "user-trash-full" if full else "user-trash"


def gvfs_root_of(path):
    """Для пути внутри сетевой папки GVFS: (корень подключения, понятное имя «serhii — My Nas», uri)."""
    import urllib.parse as _up
    base = f"/run/user/{os.getuid()}/gvfs/"
    if not path or not path.startswith(base):
        return None
    entry = path[len(base):].split("/", 1)[0]
    if not entry:
        return None
    kind, _, rest = entry.partition(":")
    params = {k: _up.unquote(v) for k, v in (kv.split("=", 1) for kv in rest.split(",") if "=" in kv)}
    host = params.get("server") or params.get("host") or ""
    pretty = re.sub(r"\.local\.?$", "", host, flags=re.I).replace("_", " ")
    pretty = pretty[:1].upper() + pretty[1:]
    try:  # имя закреплённого NAS, если есть («My Nas»)
        import json as _json
        with open(os.path.join(DATA_DIR, "net-hosts.json"), encoding="utf-8") as f:
            for h in _json.load(f):
                if h.get("host", "").lower().rstrip(".") == host.lower().rstrip("."):
                    pretty = h.get("name") or pretty
    except (OSError, ValueError):
        pass
    share = params.get("share", "")
    if kind == "archive":
        from .archives import source_of_entry
        src = source_of_entry(entry)
        return (base + entry, os.path.basename(src or "") or tr('Архив'), None)
    if kind == "smb-share":
        label, uri = f"{share} — {pretty}", f"smb://{host}/{_up.quote(share)}/"
    elif kind == "google-drive":
        label, uri = f"Google Drive ({params.get('user', '')})", None
    else:
        scheme = {"afp-volume": "afp"}.get(kind, kind)
        user = params.get("user")
        label, uri = f"{pretty} ({scheme.upper()})", f"{scheme}://{(user + '@') if user else ''}{host}/"
    return base + entry, label, uri


def display_name(location):
    if location == COMPUTER_LOCATION:
        return tr('Этот компьютер')
    if location == NETWORK_LOCATION:
        return tr('Сеть')
    if location == TRASH_LOCATION:
        return tr('Корзина')
    p = os.path.normpath(location)
    for _key, label, fpath, _icon in xdg_dirs():
        if os.path.normpath(fpath) == p:
            return label
    if p == "/":
        return tr('Файловая система')
    g = gvfs_root_of(p)
    if g and os.path.normpath(g[0]) == p:
        return g[1]
    return os.path.basename(p) or p


_blk_cache = {"t": 0, "map": {}}


def _lsblk_json():
    import json as _json
    base = "NAME,LABEL,FSTYPE,ROTA,TRAN,RM,HOTPLUG,MODEL,SIZE,MOUNTPOINT,TYPE"
    for cols in (base + ",VENDOR,SUBSYSTEMS", base):  # старые lsblk не знают SUBSYSTEMS
        try:
            r = subprocess.run(["lsblk", "-J", "-b", "-p", "-o", cols], capture_output=True, text=True, timeout=3)
            if r.returncode == 0 and r.stdout.strip():
                return _json.loads(r.stdout)
        except Exception:
            pass
    return {}


def block_info():
    """Сведения lsblk по всем блочным устройствам: метка, ФС, шина, модель, размер диска. Кэш 5 секунд."""
    import time as _t
    if _t.monotonic() - _blk_cache["t"] < 5:
        return _blk_cache["map"]
    res = {}
    data = _lsblk_json()
    tv = lambda v: v in (True, 1, "1", "true")  # noqa: E731

    def walk(nodes, parent=None):
        for n in nodes:
            par = parent or {}
            try:
                size = int(n.get("size") or 0)
            except (TypeError, ValueError):
                size = 0
            info = {
                "name": n["name"],
                "type": n.get("type") or "",
                "label": n.get("label") or "", "fstype": n.get("fstype") or "",
                "rota": tv(n.get("rota")) if n.get("rota") is not None else par.get("rota", False),
                "tran": (n.get("tran") or par.get("tran") or "").lower(),
                "subsystems": (n.get("subsystems") or par.get("subsystems") or "").lower(),
                # rm — настоящий признак съёмного носителя; hotplug у SATA-портов бывает и у встроенных дисков
                "removable": tv(n.get("rm")) or par.get("removable", False),
                "hotplug": tv(n.get("hotplug")) or par.get("hotplug", False),
                "model": (n.get("model") or par.get("model") or "").strip(),
                "vendor": (n.get("vendor") or par.get("vendor") or "").strip(),
                "disk": par.get("disk") or n["name"],
                "disk_size": par.get("disk_size") or size,
                "disk_type": par.get("disk_type") or (n.get("type") or ""),
            }
            res[n["name"]] = info
            walk(n.get("children") or [], info)
    walk(data.get("blockdevices", []))
    _blk_cache.update(t=_t.monotonic(), map=res)
    return res


# Виды накопителей. Порядок важен только для понятных подписей.
DRIVE_KINDS = ("system", "nvme", "ssd", "hdd", "extssd", "exthdd", "flash", "sdcard", "optical",
               "removable", "virtual", "network")
EXTERNAL_KINDS = ("extssd", "exthdd", "flash", "sdcard", "optical", "removable")

_CARD_WORDS = ("sd/mmc", "sd card", "sdcard", "card reader", "cardreader", "card-reader", "multi-card",
               "multicard", "sdxc", "sdhc", "microsd", "micro sd", "mmc", "cf card", "compactflash",
               "ms/ms-pro", "ms-pro", "xd-picture", "sd reader", "reader")
_SSD_WORDS = ("ssd", "nvme", "portable ssd", "extreme portable", "extreme pro", "t5", "t7", "t9",
              "x5", "x6", "x8", "x9", "x10", "my passport ssd", "p3", "fe2", "solid state", "980", "990")
_FLASH_WORDS = ("flash", "cruzer", "datatraveler", "jumpdrive", "ultra fit", "ultra usb", "ultra flair",
                "ultra luxe", "ultra dual", "ultra", "usb disk", "pendrive", "pen drive", "thumb", "glide",
                "blade", "usb drive", "dual drive", "fit plus", "bar plus", "duo plus", "kingston dt",
                "dt ", "silicon-power", "patriot", "verbatim store",
                "transcend jetflash", "jetflash", "smi usb", "chipsbnk", "flash disk")
_HDD_WORDS = ("hdd", "hard", "my passport", "my book", "elements", "expansion", "backup plus", "one touch",
              "canvio", "wd ", "wdc", "seagate", "toshiba ext", "external", "hgst", "hitachi", "st1000",
              "st2000", "st4000", "st5000", "game drive", "rugged", "touro", "storeitall", "storejet")
_VIRT_WORDS = ("qemu", "vbox", "virtual", "vmware", "virtio")


def _words(text, words):
    import re as _re
    t = " " + _re.sub(r"[_\s]+", " ", text.lower()) + " "
    for w in words:
        if len(w) <= 3 and w.isalnum():
            if _re.search(r"(?<![a-z0-9])" + _re.escape(w) + r"(?![a-z0-9])", t):
                return True
        elif w in t:
            return True
    return False


def _sys_attr(disk, attr):
    try:
        with open(f"/sys/block/{os.path.basename(disk)}/device/{attr}", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def drive_kind(info, root=None):
    """Точно определяет вид накопителя: системный, NVMe, SSD, жёсткий диск, внешний SSD/HDD,
    флешка, карта памяти, оптический, виртуальный. Опирается на шину (lsblk TRAN/SUBSYSTEMS),
    модель и производителя, тип MMC-устройства в /sys и размер."""
    if root == "/":
        return "system"
    name = info.get("name", "")
    disk = info.get("disk", name)
    tran = info.get("tran", "")
    subs = info.get("subsystems", "").split(":")
    text = f"{info.get('vendor', '')} {info.get('model', '')}"
    size = info.get("disk_size") or 0
    GB = 1000 ** 3
    if info.get("disk_type") == "rom" or info.get("type") == "rom" or "/dev/sr" in name:
        return "optical"
    if tran == "mmc" or "/dev/mmcblk" in disk or ("mmc" in subs and "usb" not in subs):
        # встроенный eMMC-накопитель тоже висит на шине mmc — отличаем по типу устройства
        t = _sys_attr(disk, "type").upper()
        return "ssd" if t == "MMC" else "sdcard"
    if _words(text, _VIRT_WORDS) or tran == "virtio" or "/dev/vd" in disk:
        return "virtual"
    usb = tran == "usb" or "usb" in subs
    if tran == "nvme" or "/dev/nvme" in disk:
        return "nvme"
    if usb or tran in ("ieee1394", "thunderbolt"):
        if _words(text, _CARD_WORDS):
            return "sdcard"
        if _words(text, _SSD_WORDS):
            return "extssd"
        if _words(text, _FLASH_WORDS):
            return "flash"
        if _words(text, _HDD_WORDS):
            return "exthdd"
        # USB-мосты у флешек часто ошибочно сообщают ROTA=1, поэтому решает размер
        if size and size <= 300 * GB:
            return "flash"
        return "exthdd" if info.get("rota") else "extssd"
    if info.get("removable"):
        if _words(text, _CARD_WORDS):
            return "sdcard"
        return "removable"
    return "hdd" if info.get("rota") else "ssd"


def drive_kind_name(kind):
    return {"system": tr('Системный диск'), "nvme": tr('NVMe SSD'), "ssd": tr('SSD-накопитель'),
            "hdd": tr('Жёсткий диск'), "extssd": tr('Внешний SSD'), "exthdd": tr('Внешний жёсткий диск'),
            "flash": tr('USB-флешка'), "sdcard": tr('Карта памяти'), "optical": tr('Оптический диск'),
            "removable": tr('Съёмный диск'), "virtual": tr('Виртуальный диск'),
            "network": tr('Сетевой диск')}.get(kind, tr('Диск'))


# ---- точки монтирования без обращения к самим дискам ----
# QStorageInfo.mountedVolumes() опрашивает (statvfs) КАЖДЫЙ том, включая Google Drive через rclone
# и папки NAS: rclone на каждый такой запрос ходит в облако, и окно зависало. Поэтому список
# точек монтирования читаем из /proc, а опрашиваем только локальные диски.
_SLOW_FS = ("nfs", "nfs4", "cifs", "smb3", "smbfs", "sshfs", "9p", "davfs", "fuse.sshfs", "fuse.rclone",
            "fuse.gvfsd-fuse", "fuse.davfs2", "fuse.s3fs", "fuse.gcsfuse", "fuse.curlftpfs", "ceph", "glusterfs")
_mnt_cache = {"t": 0.0, "list": []}


def _unesc(s):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), s)


def mount_table():
    """[(устройство, точка, тип ФС)] из /proc/self/mounts, кэш 2 секунды."""
    import time as _t
    if _t.monotonic() - _mnt_cache["t"] < 2:
        return _mnt_cache["list"]
    res = []
    try:
        with open("/proc/self/mounts", encoding="utf-8", errors="replace") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 3:
                    res.append((_unesc(parts[0]), _unesc(parts[1]), parts[2]))
    except OSError:
        pass
    _mnt_cache.update(t=_t.monotonic(), list=res)
    return res


def mount_of(path):
    """(точка монтирования, тип ФС) для пути — по самому длинному совпадению."""
    path = os.path.abspath(path)
    best = ("/", "")
    for _dev, root, fs in mount_table():
        if (path == root or path.startswith(root.rstrip("/") + "/")) and len(root) >= len(best[0]):
            best = (root, fs)
    return best


def is_slow_path(path):
    """Путь на сетевом или облачном диске (rclone, GVFS/NAS, NFS, SMB, SSHFS): к таким файлам
    нельзя обращаться из главного потока — каждое обращение может идти через интернет."""
    if not path or is_special(path):
        return False
    if "/gvfs/" in path or path.startswith(os.path.join(DATA_DIR, "mounts")):
        return True
    _root, fs = mount_of(path)
    return fs in _SLOW_FS or (fs.startswith("fuse.") and fs != "fuseblk")


BUSY_MOUNTS = set()        # тома, на которые программа сейчас пишет большие файлы (флешка при копировании)
_vol_cache = {}            # последние сведения о томе — показываются, пока на него идёт запись


def real_volumes():
    """Смонтированные тома, которые имеет смысл показывать пользователю."""
    vols = []
    seen = set()
    for _dev, mroot, mfs in mount_table():
        if mroot in BUSY_MOUNTS and mroot in _vol_cache:
            # во время записи с синхронизацией statfs на флешке может ждать секунды — не трогаем её
            c = _vol_cache[mroot]
            if c["device"] not in seen:
                seen.add(c["device"])
                vols.append(dict(c))
            continue
        if mfs in _SLOW_FS or (mfs.startswith("fuse.") and mfs != "fuseblk"):
            continue  # сетевые и облачные — в разделе «Сеть», и опрашивать их здесь нельзя
        if mfs in ("tmpfs", "devtmpfs", "squashfs", "overlay", "proc", "sysfs", "efivarfs", "ramfs", "autofs",
                   "cgroup2", "cgroup", "nsfs", "devpts", "mqueue", "debugfs", "tracefs", "securityfs",
                   "pstore", "bpf", "configfs", "fusectl", "hugetlbfs", "binfmt_misc", "rpc_pipefs", "nfsd"):
            continue
        if mroot != "/" and not mroot.startswith(("/media", "/mnt", "/run/media", "/home")):
            continue
        v = QStorageInfo(mroot)
        if not v.isValid() or not v.isReady():
            continue
        root = v.rootPath()
        fs = bytes(v.fileSystemType()).decode(errors="ignore")
        dev = bytes(v.device()).decode(errors="ignore")
        if fs.startswith("fuse.") and fs != "fuseblk":
            continue  # сетевые/облачные (rclone, gvfs, sshfs) показываем в разделе «Сеть»
        if fs in ("tmpfs", "devtmpfs", "squashfs", "overlay", "proc", "sysfs", "efivarfs",
                  "fuse.portal", "fuse.gvfsd-fuse", "ramfs", "autofs", "cgroup2", "nsfs"):
            continue
        if root.startswith(("/snap", "/boot", "/run/user", "/var/snap", "/sys", "/proc", "/dev")):
            if not root.startswith("/run/media"):
                continue
        if root != "/" and not (root.startswith("/media") or root.startswith("/mnt")
                                or root.startswith("/run/media") or root.startswith("/home")):
            continue
        if dev in seen:
            continue
        seen.add(dev)
        name = friendly_volume_name(v.name() or "", root, dev, v.bytesTotal())
        if root == "/":
            name = tr('Системный диск')
        elif root == "/home":
            name = tr('Домашний раздел')
        binfo = block_info().get(dev, {})
        kind = drive_kind(binfo, root)
        if name == tr('Том {0}').format(human_size(v.bytesTotal())) and kind in EXTERNAL_KINDS:
            name = "{0} {1}".format(drive_kind_name(kind), human_size(v.bytesTotal()))  # «USB-флешка 32 ГБ»
        if fs.startswith("fuse") and binfo.get("fstype"):
            fs = binfo["fstype"]  # fuseblk → ntfs и т.п.
        vols.append({
            "root": root,
            "name": name,
            "kind": kind,
            "total": v.bytesTotal(),
            "free": v.bytesAvailable(),
            "fs": fs,
            "device": dev,
            "readonly": v.isReadOnly(),
            "removable": kind in EXTERNAL_KINDS,
            "can_unmount": root.startswith(("/media/", "/run/media/", "/mnt/")),
        })
        _vol_cache[mroot] = dict(vols[-1])
    vols.sort(key=lambda d: (d["root"] != "/", d["root"]))
    return vols


_UUIDISH = re.compile(r"^[0-9a-fA-F]{4,}(-[0-9a-fA-F]{2,})+$|^[0-9a-fA-F]{8,}$")


@lru_cache(maxsize=64)
def _lsblk_info(dev):
    try:
        label = subprocess.run(["lsblk", "-ndo", "LABEL", dev], capture_output=True, text=True,
                               timeout=2).stdout.strip()
        parent = subprocess.run(["lsblk", "-ndo", "PKNAME", dev], capture_output=True, text=True,
                                timeout=2).stdout.strip()
        model = ""
        if parent:
            model = subprocess.run(["lsblk", "-ndo", "MODEL", "/dev/" + parent], capture_output=True,
                                   text=True, timeout=2).stdout.strip()
        return label, model
    except Exception:
        return "", ""


def friendly_volume_name(label, root, dev, total):
    """Как в Nautilus: метка тома, иначе «Том 249 ГБ» (вместо UUID в имени папки)."""
    if label and not _UUIDISH.match(label):
        return label
    if dev.startswith("/dev/"):
        l2, _model = _lsblk_info(dev)
        if l2 and not _UUIDISH.match(l2):
            return l2
    base = os.path.basename(root.rstrip("/"))
    if base and not _UUIDISH.match(base) and base not in ("disk", "media", "mnt"):
        return base
    return tr('Том {0}').format(human_size(total))


class ManualDragMixin:
    """Запуск перетаскивания вручную: не зависим от внутренних состояний QAbstractItemView,
    которые в Wayland иногда не доходят до startDrag()."""

    def mousePressEvent(self, e):
        from PySide6.QtCore import Qt as _Qt, QItemSelection
        self._drag_origin = None
        self._drag_keep = None
        if e.button() == _Qt.LeftButton:
            pos = e.position().toPoint()
            idx = self.indexAt(pos)
            if idx.isValid():
                self._drag_origin = pos
                sm = self.selectionModel()
                # нажали без модификаторов на уже выделенный файл: запоминаем всё выделение —
                # если оно «схлопнется» до одного файла, перед перетаскиванием вернём его
                # нажали на уже выделенный файл (в том числе с зажатым Ctrl после выделения через Ctrl):
                # запоминаем всё выделение — если оно «схлопнется» или файл снимется с выделения,
                # перед перетаскиванием вернём его целиком
                if sm is not None and sm.isSelected(idx) and len(sm.selectedIndexes()) > 1:
                    self._drag_keep = QItemSelection(sm.selection())
                self._drag_dbg = len({i.row() for i in sm.selectedIndexes()}) if sm is not None else -1
        super().mousePressEvent(e)
        try:
            sm = self.selectionModel()
            if getattr(self, "_drag_origin", None) is not None and sm is not None:
                self._drag_dbg = f"{self._drag_dbg}->{len({i.row() for i in sm.selectedIndexes()})}"
        except Exception:
            pass

    def mouseMoveEvent(self, e):
        from PySide6.QtCore import Qt as _Qt
        from PySide6.QtWidgets import QApplication, QAbstractItemView
        origin = getattr(self, "_drag_origin", None)
        if origin is not None and (e.buttons() & _Qt.LeftButton) and \
                self.state() != QAbstractItemView.EditingState:
            if (e.position().toPoint() - origin).manhattanLength() >= QApplication.startDragDistance():
                self._drag_origin = None
                idx = self.indexAt(origin)
                sm = self.selectionModel()
                keep = getattr(self, "_drag_keep", None)
                if keep is not None and not keep.isEmpty():
                    from PySide6.QtCore import QItemSelectionModel
                    sm.select(keep, QItemSelectionModel.ClearAndSelect)   # тащим всё, что было выделено
                    self._drag_keep = None
                if idx.isValid() and not sm.isSelected(idx):
                    from PySide6.QtCore import QItemSelectionModel
                    sm.select(idx, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
                try:
                    from .app import log
                    log(f"drag selection: {type(self).__name__} press {getattr(self, '_drag_dbg', '?')} "
                        f"now {len({i.row() for i in sm.selectedIndexes()})}")
                except Exception:
                    pass
                self.startDrag(_Qt.CopyAction | _Qt.MoveAction | _Qt.LinkAction)
                self.setState(QAbstractItemView.NoState)
                return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag_origin = None
        self._drag_keep = None
        super().mouseReleaseEvent(e)


def start_file_drag(view, paths, pixmap=None):
    """Перетаскивание файлов в другие программы (браузер, Telegram, редакторы, рабочий стол)."""
    try:
        _start_file_drag(view, paths, pixmap)
    except Exception:
        import traceback
        from .app import log
        log("drag failed:\n" + traceback.format_exc())


def _start_file_drag(view, paths, pixmap=None):
    try:
        from .app import log
        log(f"drag start: {paths[:3]}")
    except Exception:
        pass
    _do_file_drag(view, paths, pixmap)


def _do_file_drag(view, paths, pixmap=None):
    from PySide6.QtCore import QMimeData, Qt as _Qt
    from PySide6.QtGui import QDrag
    paths = [p for p in paths if p]
    if not paths:
        return
    md = QMimeData()
    urls = [QUrl.fromLocalFile(p) for p in paths]
    md.setUrls(urls)
    md.setText("\n".join(paths))
    md.setData("x-special/gnome-copied-files",
               ("copy\n" + "\n".join(bytes(u.toEncoded()).decode() for u in urls)).encode())
    drag = QDrag(view)
    drag.setMimeData(md)
    if pixmap is not None and not pixmap.isNull():
        drag.setPixmap(pixmap)
        # точка «под курсором» — в логических пикселях (картинка в двойном разрешении): курсор у левого
        # верхнего угла значка, цифра справа сверху хорошо видна
        from PySide6.QtCore import QPoint
        drag.setHotSpot(QPoint(18, 24))   # в логических пикселях
        try:
            from .app import log
            log(f"drag pixmap: {pixmap.width()}x{pixmap.height()} dpr={pixmap.devicePixelRatio()}")
        except Exception:
            pass
    # копирование по умолчанию — так файлы принимают внешние программы;
    # внутри Prism Files перемещение выбирается при сбросе (тот же диск / Shift)
    try:
        result = drag.exec(_Qt.CopyAction | _Qt.MoveAction | _Qt.LinkAction, _Qt.CopyAction)
    finally:
        drop_hint_hide()
    try:
        from PySide6.QtWidgets import QApplication
        from .app import log
        log(f"drag: {len(paths)} file(s), platform={QApplication.platformName()}, result={result}")
    except Exception:
        pass


def drag_pixmap(icon, count, widget=None):
    """Картинка под курсором при перетаскивании: стопка значков и крупная цифра — сколько файлов.
    Разрешение берём у экрана окна: на Wayland картинка с «чужим» масштабом может не показаться."""
    from PySide6.QtCore import Qt as _Qt, QRectF
    from PySide6.QtGui import QPixmap, QPainter, QColor, QFont, QPen
    from .theme import theme
    dpr = 1.0
    try:
        if widget is not None:
            dpr = float(widget.devicePixelRatioF()) or 1.0
    except Exception:
        dpr = 1.0
    W, H = 96, 88
    pm = QPixmap(int(W * dpr), int(H * dpr))
    pm.fill(_Qt.transparent)
    pm.setDevicePixelRatio(dpr)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    if icon is not None:
        layers = min(count, 3)
        for i in reversed(range(layers)):        # «стопка»: сзади — со сдвигом и бледнее
            p.setOpacity(1.0 - i * 0.25)
            off = i * 6
            icon.paint(p, int(10 + off), int(18 - off), 60, 60)
        p.setOpacity(1.0)
    if count > 1:
        text = str(count) if count < 1000 else "999+"
        f = QFont()
        f.setWeight(QFont.DemiBold)
        f.setPixelSize(15)
        p.setFont(f)
        tw = p.fontMetrics().horizontalAdvance(text)
        bw = max(30.0, tw + 16.0)
        r = QRectF(W - bw - 2, 2, bw, 30)
        p.setPen(QPen(QColor("#ffffff"), 2.5))
        p.setBrush(QColor(theme.accent))
        p.drawRoundedRect(r, 15, 15)
        p.setPen(QColor("#ffffff"))
        p.drawText(r, _Qt.AlignCenter, text)
    p.end()
    return pm


_hint = None


def drop_hint(widget, pos, count, action="copy"):
    """Плашка рядом с курсором внутри Prism Files: «3 файла · Копировать сюда».
    Видна всегда, даже если система не рисует картинку перетаскивания (бывает на Wayland)."""
    global _hint
    try:
        from PySide6.QtWidgets import QLabel
        from PySide6.QtCore import Qt as _Qt
        from .theme import theme
        from .i18n import tr
        win = widget.window()
        if _hint is None or _hint.parent() is not win:
            if _hint is not None:
                _hint.deleteLater()
            _hint = QLabel(win)
            _hint.setAttribute(_Qt.WA_TransparentForMouseEvents)
            _hint.setObjectName("dropHint")
        verb = {"copy": tr("Копировать сюда"), "move": tr("Переместить сюда"),
                "link": tr("Создать ссылку"), "tab": tr("Открыть во вкладке")}.get(action, tr("Копировать сюда"))
        _hint.setText(f"<b style='font-size:15px'>{count}</b>&nbsp;&nbsp;{verb}")
        _hint.setStyleSheet(f"#dropHint{{background:{theme.accent};color:#ffffff;border-radius:12px;"
                            f"padding:4px 12px;border:2px solid rgba(255,255,255,0.85);}}")
        _hint.adjustSize()
        pt = widget.mapTo(win, pos)
        x = min(pt.x() + 22, win.width() - _hint.width() - 4)
        y = min(pt.y() + 26, win.height() - _hint.height() - 4)
        _hint.move(max(4, x), max(4, y))
        _hint.raise_()
        _hint.show()
    except Exception:
        pass


def drop_hint_hide():
    try:
        if _hint is not None:
            _hint.hide()
    except Exception:
        pass


def volume_for(path):
    """Место на диске. Для сетевых/облачных путей вызывать только в фоне (см. run_async)."""
    if is_slow_path(path):
        # облако/NAS: только os.statvfs. QStorageInfo на таком диске может думать десятки секунд
        # и при этом держит блокировку Python (GIL) — тогда замирает всё окно, даже если вызов в фоне
        try:
            st = os.statvfs(path)
        except OSError:
            return None
        root, fs = mount_of(path)
        return {"root": root, "total": st.f_blocks * st.f_frsize, "free": st.f_bavail * st.f_frsize,
                "name": os.path.basename(root.rstrip("/")) or root, "fs": fs}
    v = QStorageInfo(path)
    if not v.isValid():
        return None
    try:
        fs = bytes(v.fileSystemType()).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        fs = ""
    return {"root": v.rootPath(), "total": v.bytesTotal(), "free": v.bytesAvailable(),
            "name": v.displayName(), "fs": fs}


def mime_for(path):
    if is_slow_path(path):
        # на сетевом диске не читаем содержимое файла ради типа — только по имени
        return _mime_db.mimeTypeForFile(path, QMimeDatabase.MatchExtension)
    return _mime_db.mimeTypeForFile(path)


class _AsyncBridge(QObject):
    done = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.done.connect(self._deliver)

    def _deliver(self, cb, result):
        try:
            cb(result)
        except RuntimeError:
            pass  # виджет уже удалён


_bridge = None


def run_async(fn, callback):
    """Выполнить fn() в фоновом потоке, callback(результат) — в главном."""
    import threading
    global _bridge
    if _bridge is None:
        _bridge = _AsyncBridge()

    def work():
        try:
            res = fn()
        except Exception:
            res = None
        _bridge.done.emit(callback, res)
    threading.Thread(target=work, daemon=True).start()


def set_wallpaper(path):
    """Сделать картинку фоном рабочего стола: GNOME/Ubuntu, Cinnamon, MATE, Xfce."""
    uri = QUrl.fromLocalFile(path).toString()
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    cmds = []
    if "cinnamon" in desktop:
        cmds.append(["gsettings", "set", "org.cinnamon.desktop.background", "picture-uri", uri])
        cmds.append(["gsettings", "set", "org.cinnamon.desktop.background", "picture-options", "zoom"])
    elif "mate" in desktop:
        cmds.append(["gsettings", "set", "org.mate.background", "picture-filename", path])
    elif "xfce" in desktop:
        try:
            props = subprocess.run(["xfconf-query", "-c", "xfce4-desktop", "-l"], capture_output=True,
                                   text=True, timeout=3).stdout.split()
        except Exception:
            props = []
        for prop in props:
            if prop.endswith("/last-image"):
                cmds.append(["xfconf-query", "-c", "xfce4-desktop", "-p", prop, "-s", path])
    else:
        cmds.append(["gsettings", "set", "org.gnome.desktop.background", "picture-uri", uri])
        cmds.append(["gsettings", "set", "org.gnome.desktop.background", "picture-uri-dark", uri])
        cmds.append(["gsettings", "set", "org.gnome.desktop.background", "picture-options", "zoom"])
    ok = bool(cmds)
    for c in cmds:
        try:
            ok = subprocess.run(c, capture_output=True, timeout=5).returncode == 0 and ok
        except Exception:
            ok = False
    return ok


_distro_cache = None


def detect_distro():
    """'mint' для Linux Mint (и LMDE), иначе 'ubuntu' (Ubuntu и прочие на GNOME)."""
    global _distro_cache
    if _distro_cache:
        return _distro_cache
    info = {}
    for f in ("/etc/os-release", "/usr/lib/os-release"):
        try:
            with open(f, encoding="utf-8") as fh:
                for line in fh:
                    if "=" in line:
                        k, v = line.rstrip().split("=", 1)
                        info[k] = v.strip('"').lower()
            break
        except OSError:
            continue
    ident = " ".join(info.get(k, "") for k in ("ID", "ID_LIKE", "NAME"))
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    if "linuxmint" in ident or "mint" in ident or "cinnamon" in desktop:
        _distro_cache = "mint"
    else:
        _distro_cache = "ubuntu"
    return _distro_cache


def open_path(path):
    """Открыть файл программой по умолчанию — без системного окна выбора приложения.
    (В Wayland Qt открывает файлы через портал, а он каждый раз спрашивает программу.)"""
    try:
        mime = mime_for(path).name()
        app_id = default_app_id(mime)
        if app_id:
            app = _all_apps().get(app_id)
            if app is None:
                reload_apps()
                app = _all_apps().get(app_id)
            if app and launch_app(app, [path]):
                return
        for cmd in (["gio", "open", path], ["xdg-open", path]):
            if shutil.which(cmd[0]):
                subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
                return
    except Exception:
        pass
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))


_TERMINALS = ("ptyxis", "gnome-terminal", "kgx", "gnome-console", "konsole", "xfce4-terminal", "mate-terminal",
              "tilix", "terminator", "alacritty", "kitty", "wezterm", "foot", "cosmic-term", "xterm")


def _term_name(cmd):
    """Настоящее имя терминала: x-terminal-emulator — это ссылка через /etc/alternatives."""
    path = shutil.which(cmd)
    if not path:
        return None
    base = os.path.basename(os.path.realpath(path))
    for suf in (".wrapper", ".real"):
        if base.endswith(suf):
            base = base[: -len(suf)]
    return base


def find_terminal():
    """Терминал по умолчанию: из настроек GNOME/Cinnamon, затем системный x-terminal-emulator."""
    for schema in ("org.gnome.desktop.default-applications.terminal",
                   "org.cinnamon.desktop.default-applications.terminal"):
        try:
            r = subprocess.run(["gsettings", "get", schema, "exec"], capture_output=True, text=True, timeout=2)
            name = r.stdout.strip().strip("'\"")
            if name == "xdg-terminal-exec" and "--dir" not in _help_text(name):
                continue  # старый xdg-terminal-exec не умеет открывать в нужной папке
            if r.returncode == 0 and name and shutil.which(name):
                return name
        except Exception:
            pass
    if shutil.which("x-terminal-emulator"):
        return "x-terminal-emulator"
    for term in _TERMINALS:
        if shutil.which(term):
            return term
    return None


_help_cache = {}


def _help_text(cmd):
    if cmd not in _help_cache:
        try:
            # только --help: незнакомый параметр некоторые запускалки сочли бы командой и открыли окно
            r = subprocess.run([cmd, "--help"], capture_output=True, text=True, timeout=3,
                               stdin=subprocess.DEVNULL)
            txt = r.stdout + r.stderr
        except Exception:
            txt = ""
        _help_cache[cmd] = txt
    return _help_cache[cmd]


def terminal_command(term, path):
    """Команда, открывающая НОВОЕ окно терминала именно в папке path. Многие терминалы
    (Ptyxis, GNOME Terminal, Console) работают одним процессом, поэтому папку обязательно
    передаём параметром — рабочая папка запускающего процесса ими не учитывается."""
    name = _term_name(term) or term
    if name == "xdg-terminal-exec":
        # стандартный запуск терминала по умолчанию (Ubuntu 25.10+): папку передаём через --dir
        return [term, "--dir=" + path]
    if name == "ptyxis":
        # Ptyxis — один процесс на все окна: новое окно открывается в папке, где этот процесс
        # когда-то запустился. Отдельный экземпляр (--standalone) надёжно берёт нашу папку.
        h = _help_text("ptyxis")
        args = ["ptyxis"]
        if "--standalone" in h:
            args.append("--standalone")
        elif "--new-window" in h:
            args.append("--new-window")
        return args + ["--working-directory=" + path]
    if name in ("gnome-terminal", "gnome-terminal-server"):
        return ["gnome-terminal" if shutil.which("gnome-terminal") else term, f"--working-directory={path}"]
    if name in ("kgx", "gnome-console", "xfce4-terminal", "mate-terminal", "tilix", "terminator", "foot",
                "lxterminal", "qterminal", "deepin-terminal", "terminology"):
        return [term, f"--working-directory={path}"]
    if name == "konsole":
        return [term, "--workdir", path]
    if name == "alacritty":
        return [term, "--working-directory", path]
    if name == "kitty":
        return [term, "--directory", path]
    if name == "wezterm":
        return [term, "start", "--cwd", path]
    if name == "cosmic-term":
        return [term, "--working-directory", path]
    return [term]  # xterm, urxvt и другие — берут рабочую папку процесса


def _exec_args(term, command):
    """Как попросить конкретный терминал выполнить команду."""
    name = _term_name(term) or term
    if name in ("xdg-terminal-exec", "kitty", "foot"):
        return list(command)
    if name in ("gnome-terminal", "gnome-terminal-server", "ptyxis", "kgx", "gnome-console", "wezterm"):
        return ["--"] + list(command)
    if name in ("xfce4-terminal", "mate-terminal", "terminator"):
        return ["-x"] + list(command)
    return ["-e"] + list(command)


def open_terminal(path, command=None):
    term = find_terminal()
    if not term:
        return False
    path = os.path.realpath(path)
    env = dict(os.environ)
    env["PWD"] = path  # оболочка не должна унаследовать старую папку программы
    cmd = terminal_command(term, path)
    if command:
        cmd = cmd + _exec_args(term, command)
    try:  # для диагностики: какой терминал и с какими параметрами запущен
        log = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "prism-files",
                           "prism-files.log")
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"terminal: {term} -> {cmd}\n")
    except OSError:
        pass
    try:
        subprocess.Popen(cmd, cwd=path, env=env, start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    return True


# ---------- Приложения для «Открыть с помощью» ----------

def _app_dirs():
    dirs = [os.path.expanduser("~/.local/share/applications")]
    for d in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":"):
        if d:
            dirs.append(os.path.join(d, "applications"))
    dirs += ["/var/lib/flatpak/exports/share/applications",
             os.path.expanduser("~/.local/share/flatpak/exports/share/applications"),
             "/var/lib/snapd/desktop/applications"]
    return dirs


def reload_apps():
    _all_apps.cache_clear()


@lru_cache(maxsize=1)
def _all_apps():
    apps = {}
    for d in _app_dirs():
        if not os.path.isdir(d):
            continue
        for fn in os.listdir(d):
            if not fn.endswith(".desktop") or fn in apps:
                continue
            cp = configparser.RawConfigParser(strict=False, interpolation=None)
            try:
                cp.read(os.path.join(d, fn), encoding="utf-8")
                e = cp["Desktop Entry"]
            except Exception:
                continue
            if e.get("NoDisplay", "false").lower() == "true" or e.get("Hidden", "false").lower() == "true":
                continue
            if e.get("Type", "Application") != "Application" or "Exec" not in e:
                continue
            name = e.get("Name[ru]") or e.get("Name") or fn
            mimes = [m for m in e.get("MimeType", "").split(";") if m]
            apps[fn] = {"id": fn, "name": name, "exec": e["Exec"], "icon": e.get("Icon", ""),
                        "mimes": mimes, "terminal": e.get("Terminal", "false").lower() == "true"}
    return apps


def apps_for_mime(mime):
    """Список приложений, которые умеют открывать mime-тип (и его родителей)."""
    names = {mime.name()} | set(mime.allAncestors())
    res = [a for a in _all_apps().values() if names & set(a["mimes"])]
    res.sort(key=lambda a: a["name"].lower())
    return res


def apps_for_mime_names(names):
    """Приложения для набора mime-типов (включая схемы x-scheme-handler/...)."""
    wanted = set(names)
    for n in names:
        m = _mime_db.mimeTypeForName(n)
        if m.isValid():
            wanted |= set(m.allAncestors())
    res = [a for a in _all_apps().values() if wanted & set(a["mimes"])]
    res.sort(key=lambda a: a["name"].lower())
    return res


def set_default_app(app_id, mime_names):
    ok = True
    for m in mime_names:
        try:
            r = subprocess.run(["xdg-mime", "default", app_id, m], capture_output=True, timeout=5)
            ok = ok and r.returncode == 0
        except Exception:
            ok = False
    return ok


DEFAULT_CATEGORIES = [
    (tr('Папки (файловый менеджер)'), ["inode/directory"]),
    (tr('Веб-браузер'), ["x-scheme-handler/http", "x-scheme-handler/https", "text/html"]),
    (tr('Почта'), ["x-scheme-handler/mailto"]),
    (tr('Текст и код'), ["text/plain", "text/markdown", "text/x-python", "application/json", "text/x-csrc"]),
    (tr('Изображения'), ["image/jpeg", "image/png", "image/gif", "image/webp", "image/bmp", "image/tiff",
                     "image/svg+xml", "image/heic", "image/avif"]),
    (tr('Видео'), ["video/mp4", "video/x-matroska", "video/webm", "video/x-msvideo", "video/quicktime",
               "video/mpeg", "video/x-flv", "video/3gpp"]),
    (tr('Музыка'), ["audio/mpeg", "audio/flac", "audio/ogg", "audio/x-wav", "audio/mp4", "audio/aac",
                "audio/x-opus+ogg", "audio/x-m4a"]),
    ("PDF", ["application/pdf"]),
    (tr('Документы (Word, ODT)'), ["application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                               "application/msword", "application/vnd.oasis.opendocument.text",
                               "application/rtf"]),
    (tr('Таблицы (Excel, ODS)'), ["application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                              "application/vnd.ms-excel", "application/vnd.oasis.opendocument.spreadsheet",
                              "text/csv"]),
    (tr('Презентации'), ["application/vnd.openxmlformats-officedocument.presentationml.presentation",
                     "application/vnd.ms-powerpoint", "application/vnd.oasis.opendocument.presentation"]),
    (tr('Архивы'), ["application/zip", "application/x-tar", "application/x-compressed-tar",
                "application/x-xz-compressed-tar", "application/x-bzip-compressed-tar",
                "application/x-7z-compressed", "application/vnd.rar", "application/x-rar"]),
]


def default_app_id(mime_name):
    try:
        out = subprocess.run(["xdg-mime", "query", "default", mime_name],
                             capture_output=True, text=True, timeout=2).stdout.strip()
        return out or None
    except Exception:
        return None


def launch_app(app, paths):
    exe = app["exec"]
    exe = re.sub(r"%[dDnNvmick]", "", exe)
    parts = shlex.split(exe)
    args = []
    used = False
    for p in parts:
        if p in ("%f", "%u"):
            args.append(paths[0])
            used = True
        elif p in ("%F", "%U"):
            args.extend(paths)
            used = True
        else:
            args.append(p.replace("%%", "%"))
    if not used:
        args.extend(paths)
    if app.get("terminal"):
        term = find_terminal()
        if term:
            args = [term, "-e"] + args
    try:
        subprocess.Popen(args, start_new_session=True)
        return True
    except Exception:
        return False


def is_archive(path):
    low = path.lower()
    if low.endswith((".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")):
        return True
    # 7z, RAR, ISO — если есть чем распаковать
    return low.endswith((".7z", ".rar", ".iso", ".tar.zst")) and bool(
        shutil.which("7z") or shutil.which("7zz") or shutil.which("7za") or shutil.which("bsdtar"))


def unique_name(directory, name):
    """Имя, не совпадающее с существующими: «файл (2).txt»."""
    if not os.path.exists(os.path.join(directory, name)):
        return name
    base, ext = os.path.splitext(name)
    if base.endswith(".tar"):
        base, ext = base[:-4], ".tar" + ext
    i = 2
    while True:
        cand = f"{base} ({i}){ext}"
        if not os.path.exists(os.path.join(directory, cand)):
            return cand
        i += 1


def folder_info_quick(path):
    if is_slow_path(path):
        return None  # не листаем каждую подпапку облака/NAS ради числа элементов
    try:
        with os.scandir(path) as it:
            return sum(1 for _ in it)
    except OSError:
        return None


def file_info(path):
    return QFileInfo(path)


# ---------- Системная корзина (значок в доке и на рабочем столе) ----------
# ключи gsettings разных окружений: (схема, ключ)
TRASH_DOCK_KEYS = [("org.gnome.shell.extensions.dash-to-dock", "show-trash")]        # Ubuntu Dock / Dash to Dock
TRASH_DESKTOP_KEYS = [("org.gnome.shell.extensions.ding", "show-trash"),             # значки рабочего стола Ubuntu
                      ("org.nemo.desktop", "trash-icon-visible"),                    # Linux Mint (Cinnamon)
                      ("org.mate.caja.desktop", "trash-icon-visible")]               # MATE
SYSTEM_FILE_MANAGERS = ["org.gnome.Nautilus.desktop", "nemo.desktop", "caja.desktop", "nautilus.desktop",
                        "org.kde.dolphin.desktop", "thunar.desktop", "pcmanfm.desktop"]


def gsettings_get(schema, key):
    try:
        r = subprocess.run(["gsettings", "get", schema, key], capture_output=True, text=True, timeout=3)
        return r.stdout.strip() if r.returncode == 0 else None
    except Exception:
        return None


def gsettings_set(schema, key, value):
    try:
        return subprocess.run(["gsettings", "set", schema, key, value], capture_output=True,
                              timeout=3).returncode == 0
    except Exception:
        return False


def first_available_key(keys):
    """Первый ключ gsettings, который есть в этой системе: (схема, ключ, True/False) или None."""
    for schema, key in keys:
        v = gsettings_get(schema, key)
        if v in ("true", "false"):
            return schema, key, v == "true"
    return None


def system_file_manager():
    """Стандартный файловый менеджер системы (не Prism Files)."""
    for d in _app_dirs():
        for app in SYSTEM_FILE_MANAGERS:
            if os.path.exists(os.path.join(d, app)):
                return app
    return None


def notes_html(md_text):
    """Описание изменений (Markdown) для показа в программе: без картинок из интернета,
    только на языке интерфейса (если описание двуязычное) и без слишком жирного шрифта."""
    import re as _re
    from PySide6.QtGui import QTextDocument
    from .i18n import LANG
    lines = [l for l in (md_text or "").splitlines() if not _re.match(r"\s*!\[[^\]]*\]\([^)]*\)\s*$", l)]
    want_ru = (LANG or "ru") in ("ru", "uk")
    out, skip = [], False
    for l in lines:
        if l.startswith("### ") and ("🇬🇧" in l or "🇷🇺" in l):
            skip = ("🇬🇧" in l) == want_ru
            l = l.replace("🇬🇧", "").replace("🇷🇺", "").replace("###  ", "### ")
        elif l.startswith("## ") or (l.startswith("### ") and skip):
            skip = False
        if l.startswith("**Install / Установка:**") or l.startswith("**Prism Files** — a modern"):
            continue
        if not skip:
            out.append(l)
    doc = QTextDocument()
    doc.setMarkdown("\n".join(out))
    html = doc.toHtml()
    # Qt делает заголовки и <b> полужирными (600–700) — смягчаем до 500, как во всей программе
    html = _re.sub(r"font-weight:\s*(600|700|800|bold)", "font-weight:500", html)
    html = _re.sub(r"font-size:xx-large", "font-size:17pt", html)
    html = _re.sub(r"font-size:x-large", "font-size:14pt", html)
    html = _re.sub(r"font-size:large", "font-size:12pt", html)
    return html
