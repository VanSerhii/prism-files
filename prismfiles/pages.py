# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Особые страницы: «Этот компьютер», результаты поиска, анализ занятого места."""
import fnmatch
import json
import os
import re
import shutil
import subprocess
import time

from PySide6.QtCore import Qt, Signal, QObject, QThread, QSize, QRectF, QProcess, QPoint, QEvent
from PySide6.QtGui import (QIcon, QColor, QPainter, QPen, QStandardItemModel, QStandardItem,
                           QFont, QPixmap)
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QScrollArea,
                               QFrame, QProgressBar, QPushButton, QTreeView, QAbstractItemView,
                               QCheckBox, QHeaderView, QStyledItemDelegate, QToolButton, QSizePolicy,
                               QFileIconProvider, QMenu)

from . import icons, tags
from .theme import theme
from .utils import (xdg_dirs, real_volumes, human_size, items_text, display_name, volume_for,
                    trash_files_dir)
from .i18n import tr

_icon_provider = None
_zombies = set()


def _keep_alive(thread):
    """Не даём сборщику мусора уничтожить ещё работающий поток."""
    _zombies.add(thread)
    thread.finished.connect(lambda t=thread: _zombies.discard(t))


def file_icon(path, is_dir=None):
    global _icon_provider
    if _icon_provider is None:
        _icon_provider = QFileIconProvider()
    from PySide6.QtCore import QFileInfo
    return _icon_provider.icon(QFileInfo(path))


from .utils import ManualDragMixin  # noqa: E402


class FileTreeView(ManualDragMixin, QTreeView):
    """Таблица с путями в Qt.UserRole + 1, из которой можно перетаскивать файлы."""

    def startDrag(self, supported):
        from .utils import start_file_drag, drag_pixmap
        rows = self.selectionModel().selectedRows(0)
        paths = [r.data(Qt.UserRole + 1) for r in rows if r.data(Qt.UserRole + 1)]
        icon = rows[0].data(Qt.DecorationRole) if rows else None
        start_file_drag(self, paths, drag_pixmap(icon if isinstance(icon, QIcon) else None, len(paths), self))


# ======================= Этот компьютер =======================

class Card(QFrame):
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setCursor(Qt.PointingHandCursor)
        if not theme.dark:
            from PySide6.QtWidgets import QGraphicsDropShadowEffect
            from PySide6.QtGui import QColor as _QColor
            sh = QGraphicsDropShadowEffect(self)
            sh.setBlurRadius(18)
            sh.setOffset(0, 2)
            sh.setColor(_QColor(20, 24, 40, 28))
            self.setGraphicsEffect(sh)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)


def usage_bar(used, total):
    from .widgets import UsageBar
    return UsageBar(used / total if total else 0, 10)


class DriveCard(Card):
    """Плитка диска: большая иконка, имя, процент, толстая полоса, свободное место."""
    mountRequested = Signal(str)
    unmountRequested = Signal(str, str, bool)
    analyzeRequested = Signal(str)

    def __init__(self, vol=None, part=None, parent=None):
        super().__init__(parent)
        from .driveicons import drive_pixmap
        from .widgets import UsageBar, usage_color
        self.setObjectName("DriveCard")
        self.setFixedHeight(104)
        self.setMinimumWidth(300)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 16, 12)
        lay.setSpacing(14)
        ic = QLabel()
        ic.setFixedSize(68, 68)
        lay.addWidget(ic, 0, Qt.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(6)
        top = QHBoxLayout()
        name = QLabel()
        name.setObjectName("DriveName")
        top.addWidget(name, 0)
        from .utils import drive_kind_name
        kind = (vol or part or {}).get("kind", "hdd")
        kl = QLabel(drive_kind_name(kind))
        kl.setObjectName("DriveKind")
        kl.setStyleSheet(f"color: {theme.accent}; border: 1px solid {theme.accent}; border-radius: 8px;"
                         " padding: 0 6px; font-size: 11px;")
        top.addWidget(kl, 0, Qt.AlignVCenter)
        dev = (vol or {}).get("device") or (part or {}).get("path") or ""
        if dev.startswith("/dev/"):
            from .usbwriter import usb_speed
            mbps, uname = usb_speed(dev)
            if mbps:
                # как флешка подключена сейчас: USB 2.0 — медленно (оранжевый), USB 3 и выше — быстро (зелёный)
                col_ = "#26a269" if mbps >= 5000 else ("#e66100" if mbps >= 480 else "#c01c28")
                ul = QLabel(uname)
                ul.setStyleSheet(f"color: {col_}; border: 1px solid {col_}; border-radius: 8px;"
                                 " padding: 0 6px; font-size: 11px; font-weight: 500;")
                tip = tr('Подключено как {0} ({1} Мбит/с).').format(uname, mbps)
                if mbps < 5000:
                    tip += " " + tr('Флешка USB 3 будет работать в несколько раз быстрее в синем разъёме USB 3.')
                ul.setToolTip(tip)
                top.addWidget(ul, 0, Qt.AlignVCenter)
        top.addStretch(1)
        col.addLayout(top)
        if vol is not None:
            used = vol["total"] - vol["free"]
            frac = used / vol["total"] if vol["total"] else 0
            ic.setPixmap(drive_pixmap(vol["kind"], 68, vol["fs"], theme.accent, system=vol["kind"] == "system"))
            name.setText(self.fontMetrics().elidedText(vol["name"], Qt.ElideRight, 150))
            pct = QLabel(f"{int(round(frac * 100))}%")
            pct.setStyleSheet(f"color: {usage_color(frac)}; font-weight: 500; font-size: 14px;")
            top.addWidget(pct)
            self.vol = vol
            if vol.get("can_unmount"):
                ej = QToolButton()
                ej.setIcon(icons.svg_icon("eject", size=18))
                ej.setFixedSize(26, 26)
                ej.setToolTip(tr('Отключить'))
                ej.clicked.connect(lambda: self.unmountRequested.emit(vol["root"], vol["device"], vol["removable"]))
                top.addWidget(ej)
            from .diskimages import READONLY_FS
            ro = (vol.get("fs") or "").lower() in READONLY_FS
            if ro:
                pct.hide()                # образ/диск только для чтения: «100 % занято» — это норма
            bar = UsageBar(frac, 10)
            bar.setVisible(not ro)
            col.addWidget(bar)
            low = not ro and vol["total"] > 0 and (frac >= 0.9 or vol["free"] < min(5 << 30, vol["total"] * 0.15))
            if ro:
                info = QLabel(tr('Только чтение · {0}').format(human_size(vol['total'])))
                info.setObjectName("Muted")
            elif low:
                info = QLabel("⚠ " + tr('Мало места: свободно {0} из {1}').format(human_size(vol['free']),
                                                                                human_size(vol['total'])))
                info.setStyleSheet("color: #e01b24; font-weight: 500;")
                self.setStyleSheet("#DriveCard { border: 1px solid #e01b24; }")
                info.setToolTip(tr('Освободите место: очистите корзину или найдите большие файлы через «Анализ занятого места».'))
            else:
                info = QLabel(tr('{0} свободно из {1}').format(human_size(vol['free']), human_size(vol['total'])))
                info.setObjectName("Muted")
            col.addWidget(info)
            self.setToolTip(f"{drive_kind_name(kind)}\n{vol['root']}\n{vol['fs']} · {vol['device']}")
        else:
            ic.setPixmap(drive_pixmap(part.get("kind", "hdd"), 68, part["fstype"], theme.accent, faded=True))
            name.setText(self.fontMetrics().elidedText(part["name"], Qt.ElideRight, 150))
            from .diskimages import fs_label
            info = QLabel(tr('Не подключён · {0} · {1}').format(part['size_text'], fs_label(part['fstype'])))
            info.setObjectName("Muted")
            col.addWidget(info)
            btn = QPushButton("🔒 " + tr('Открыть паролем') if part.get("encrypted") else tr('Подключить'))
            btn.setObjectName("Primary")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda: self.mountRequested.emit(part["path"]))
            row = QHBoxLayout()
            row.addWidget(btn)
            row.addStretch()
            col.addLayout(row)
            self.setToolTip(f"{drive_kind_name(kind)}\n{part['path']}")
        lay.addLayout(col, 1)

    def contextMenuEvent(self, e):
        vol = getattr(self, "vol", None)
        if vol is None:
            return
        from .theme import Menu
        m = Menu(self)
        m.addAction(icons.svg_icon("open"), tr('Открыть'), self.clicked.emit)
        m.addAction(icons.svg_icon("pie"), tr('Анализ занятого места'), lambda: self.analyzeRequested.emit(vol["root"]))
        if vol.get("can_unmount"):
            m.addSeparator()
            m.addAction(icons.svg_icon("eject"), tr('Отключить'),
                        lambda: self.unmountRequested.emit(vol["root"], vol["device"], False))
            if vol.get("removable"):
                m.addAction(icons.svg_icon("usb"), tr('Безопасно извлечь'),
                            lambda: self.unmountRequested.emit(vol["root"], vol["device"], True))
        if vol.get("removable") and vol.get("device"):
            from . import usbwriter
            m.addSeparator()
            usbwriter.stick_menu(m, vol["device"], self)
        m.exec(e.globalPos())


class ComputerPage(QScrollArea):
    openRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.inner = None
        self._proc = None
        self._cols = 0
        from .foldercolors import store as fc_store
        fc_store().changed.connect(lambda: self.refresh() if self.inner is not None else None)

    def _columns(self):
        return max(1, (self.viewport().width() - 56) // 330)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.inner is not None and self._columns() != self._cols:
            self.refresh()

    def refresh(self):
        cols = self._columns()
        self._cols = cols
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(14)
        title = QLabel(tr('Этот компьютер'))
        title.setObjectName("PageTitle")
        lay.addWidget(title)

        sec = QLabel(tr('ПАПКИ'))
        sec.setObjectName("SectionTitle")
        lay.addWidget(sec)
        grid = QGridLayout()
        grid.setSpacing(12)
        from .utils import trash_icon_name
        folders = [f for f in xdg_dirs()] + [("trash", tr('Корзина'), trash_files_dir(), trash_icon_name())]
        fcols = max(2, cols * 2)
        k = 0
        for _k, label, path, icon in folders:
            if not os.path.isdir(path):
                continue
            card = Card()
            card.setFixedHeight(72)
            cl = QHBoxLayout(card)
            cl.setContentsMargins(12, 8, 12, 8)
            cl.setSpacing(12)
            ic = QLabel()
            from .foldercolors import folder_icon
            ic.setPixmap(folder_icon(path, icons.theme_icon(icon, "folder", fallback=icons.svg_icon("folder"))).pixmap(48, 48))
            cl.addWidget(ic)
            tl = QVBoxLayout()
            tl.setSpacing(0)
            n = QLabel(label)
            n.setObjectName("DriveName")
            tl.addWidget(n)
            try:
                sub = QLabel(items_text(len(os.listdir(path))))
            except OSError:
                sub = QLabel("")
            sub.setObjectName("Muted")
            tl.addWidget(sub)
            cl.addLayout(tl, 1)
            card.clicked.connect(lambda p=path: self.openRequested.emit(p))
            grid.addWidget(card, k // fcols, k % fcols)
            k += 1
        for c in range(fcols):
            grid.setColumnStretch(c, 1)
        lay.addLayout(grid)
        lay.addSpacing(8)
        sec2 = QLabel(tr('УСТРОЙСТВА И ДИСКИ'))
        sec2.setObjectName("SectionTitle")
        lay.addWidget(sec2)
        dgrid = QGridLayout()
        dgrid.setSpacing(12)
        i = 0
        for v in real_volumes():
            card = DriveCard(vol=v)
            card.clicked.connect(lambda p=v["root"]: self.openRequested.emit(p))
            card.unmountRequested.connect(self._unmount)
            card.analyzeRequested.connect(self._analyze)
            dgrid.addWidget(card, i // cols, i % cols)
            i += 1
        for part in unmounted_partitions():
            card = DriveCard(part=part)
            card.clicked.connect(lambda d=part["path"]: self.mount(d))
            card.mountRequested.connect(self.mount)
            dgrid.addWidget(card, i // cols, i % cols)
            i += 1
        for c in range(cols):
            dgrid.setColumnStretch(c, 1)
        lay.addLayout(dgrid)
        self._add_network_section(lay, cols)

        lay.addStretch()
        self.setWidget(inner)
        inner.setAutoFillBackground(False)  # не перекрывать полупрозрачный фон окна
        self.inner = inner

    def _add_network_section(self, lay, cols):
        """Облачные (rclone) и сетевые (NAS, SMB) диски — чтобы их можно было открыть в любой вкладке
        и панели, а не только из боковой панели."""
        from . import netmounts
        items = []
        for place in netmounts.load_places():
            on = netmounts.is_mounted(place)
            items.append((netmounts.service_icon(place.get("service", ""), 44), place["name"],
                          tr('Подключён') if on else tr('Не подключён — нажмите, чтобы подключить'),
                          lambda r=place["remote"]: self._open_net(r)))
        try:
            gv = netmounts.gvfs_mounts()
        except Exception:
            gv = []
        for g in gv:
            items.append((icons.svg_icon("server", theme.accent, size=44), g.get("share") or g.get("label", ""),
                          g.get("host", ""), lambda p=g["path"]: self.openRequested.emit(p)))
        if not items:
            return
        lay.addSpacing(8)
        sec = QLabel(tr('СЕТЕВЫЕ И ОБЛАЧНЫЕ ДИСКИ'))
        sec.setObjectName("SectionTitle")
        lay.addWidget(sec)
        grid = QGridLayout()
        grid.setSpacing(12)
        ncols = max(2, cols * 2)
        for k, (icon, name, sub, action) in enumerate(items):
            card = Card()
            card.setFixedHeight(72)
            cl = QHBoxLayout(card)
            cl.setContentsMargins(12, 8, 12, 8)
            cl.setSpacing(12)
            ic = QLabel()
            ic.setPixmap(icon.pixmap(44, 44))
            cl.addWidget(ic)
            tl = QVBoxLayout()
            tl.setSpacing(0)
            n = QLabel(name)
            n.setObjectName("DriveName")
            tl.addWidget(n)
            s = QLabel(sub)
            s.setObjectName("Muted")
            tl.addWidget(s)
            cl.addLayout(tl, 1)
            card.clicked.connect(action)
            grid.addWidget(card, k // ncols, k % ncols)
        for c in range(ncols):
            grid.setColumnStretch(c, 1)
        lay.addLayout(grid)

    def _open_net(self, remote):
        win = self.window()
        pane = self.parent()
        while pane is not None and not hasattr(pane, "add_tab"):
            pane = pane.parent()
        if pane is not None and hasattr(win, "set_active_pane"):
            win.set_active_pane(pane)   # открыть именно в той панели, где нажали
        if hasattr(win, "mount_network"):
            win.mount_network(remote)

    def _unmount(self, root, dev, power_off):
        win = self.window()
        if hasattr(win, "unmount_volume"):
            win.unmount_volume(root, dev, power_off)

    def _analyze(self, root):
        win = self.window()
        if hasattr(win, "open_analyzer"):
            win.open_analyzer(root)

    def mount(self, device):
        win = self.window()
        if hasattr(win, "mount_device"):
            win.mount_device(device)  # с запасными вариантами для NTFS и драйвером APFS
        else:
            self._proc = start_mount(self, device, self.openRequested.emit, lambda _e: self.refresh())


def _uuidish(s):
    from .utils import _UUIDISH
    return bool(_UUIDISH.match(s))


def unmounted_partitions():
    """Разделы, которые есть в системе, но не подключены (как в Nautilus/Nemo)."""
    try:
        out = subprocess.run(["lsblk", "-J", "-b", "-p", "-o",
                              "NAME,LABEL,SIZE,FSTYPE,MOUNTPOINT,TYPE,HOTPLUG,RM"],
                             capture_output=True, text=True, timeout=3).stdout
        data = json.loads(out)
    except Exception:
        return []
    res = []
    skip_fs = {"swap", "LVM2_member", "linux_raid_member", "zfs_member"}

    def truthy(v):
        return v in (True, 1, "1", "true")

    def walk(nodes, removable=False):
        for n in nodes:
            rem = removable or truthy(n.get("rm"))
            if n.get("type") in ("part", "crypt", "disk", "lvm"):
                fs = n.get("fstype") or ""
                if fs and fs not in skip_fs and not n.get("mountpoint") and not n.get("children"):
                    try:
                        size = int(n.get("size") or 0)
                    except (TypeError, ValueError):
                        size = 0
                    label = n.get("label") or ""
                    if fs == "vfat" and not label and size < 1100 * 1024 * 1024 and not rem:
                        continue  # служебный EFI-раздел
                    from .utils import block_info, drive_kind, drive_kind_name, EXTERNAL_KINDS
                    kind = drive_kind(block_info().get(n["name"], {}))
                    if label and not _uuidish(label):
                        nm = label
                    elif kind in EXTERNAL_KINDS:
                        nm = "{0} {1}".format(drive_kind_name(kind), human_size(size))
                    else:
                        nm = tr('Том {0}').format(human_size(size))
                    enc = fs in ("crypto_LUKS", "BitLocker")
                    if enc and not label:
                        nm = tr('Зашифрованный том {0}').format(human_size(size))
                    res.append({"path": n["name"], "label": label, "size": size, "kind": kind,
                                "size_text": human_size(size), "fstype": fs, "removable": rem, "name": nm,
                                "encrypted": enc})
            walk(n.get("children") or [], rem)
    walk(data.get("blockdevices", []))
    return res


def device_fstype(device):
    fs = ""
    try:
        fs = subprocess.run(["lsblk", "-ndo", "FSTYPE", device], capture_output=True, text=True,
                            timeout=3).stdout.strip()
    except Exception:
        pass
    if not fs:  # запасной способ — спросить udisks
        try:
            out = subprocess.run(["udisksctl", "info", "-b", device], capture_output=True, text=True,
                                 timeout=3).stdout
            m = re.search(r"^\s*IdType:\s*(\S+)", out, re.M)
            fs = m.group(1) if m else ""
        except Exception:
            pass
    return fs


def _mountpoint_of(device):
    try:
        out = subprocess.run(["findmnt", "-n", "-o", "TARGET", "--source", device],
                             capture_output=True, text=True, timeout=3).stdout.strip().splitlines()
        return out[0] if out else None
    except Exception:
        return None


NTFS_HINT = (tr('Windows оставила раздел в состоянии «используется»: обычно это включённый «Быстрый запуск» или гибернация. Загрузите Windows и выключите компьютер, удерживая Shift при нажатии «Завершение работы», либо отключите «Быстрый запуск» в настройках электропитания Windows. Если не поможет — проверьте диск в Windows командой chkdsk /f.'))


class Mounter(QObject):
    """Подключение раздела с запасными вариантами:
    NTFS — встроенный драйвер ntfs3 → ntfs-3g → ntfs-3g только для чтения;
    APFS (macOS) — нужен драйвер apfs-dkms, его можно установить отсюда же."""
    mounted = Signal(str, str)     # путь, примечание
    failed = Signal(str, str)      # текст ошибки, вид ошибки: "apfs-driver" | "ntfs" | "other"

    def __init__(self, device, parent=None):
        super().__init__(parent)
        self.device = device
        self.fstype = device_fstype(device)
        try:
            self.label = subprocess.run(["lsblk", "-ndo", "LABEL", device], capture_output=True, text=True,
                                        timeout=3).stdout.strip()
        except Exception:
            self.label = ""
        self.attempts = [([], "")]
        ro_note = tr('Раздел подключён только для чтения: Windows не завершила работу полностью.')
        if self.fstype == "ntfs":
            # udisks: «ntfs» = помощник mount.ntfs из пакета ntfs-3g; ntfs3 — драйвер ядра
            self.attempts += [(["-t", "ntfs"], ""), (["-t", "ntfs", "-o", "ro"], ro_note),
                              ("pkexec", ro_note)]
        self.errors = []
        self.proc = None

    def start(self):
        path = _mountpoint_of(self.device)
        if path:
            self.mounted.emit(path, "")
            return
        self._next()

    def _next(self):
        if not self.attempts:
            err = self.errors[0] if self.errors else tr('Не удалось подключить раздел')
            low = " ".join(self.errors).lower()
            if self.fstype == "apfs" or "apfs not configured" in low:
                kind = "apfs-driver"
            elif self.fstype == "ntfs":
                kind = "ntfs"
            else:
                kind = "other"
            self.failed.emit(err, kind)
            return
        args, note = self.attempts.pop(0)
        self.proc = QProcess(self)
        self.proc.finished.connect(lambda *_a, note=note: self._done(note))
        if args == "pkexec":
            # последний шанс: только чтение с флагом force (драйвер ntfs3 разрешает читать «грязный» том);
            # запись при этом невозможна, поэтому данным Windows ничего не грозит
            uid, gid = os.getuid(), os.getgid()
            user = os.environ.get("USER") or str(uid)
            base = "/run/media" if os.path.isdir("/run/media") else "/media"
            label = re.sub(r"[^\w.-]+", "_", self.label or os.path.basename(self.device))
            mp = f"{base}/{user}/{label}"
            script = (f'mkdir -p "{mp}" && (mount -t ntfs3 -o ro,force,uid={uid},gid={gid} "{self.device}" "{mp}" '
                      f'|| mount -t ntfs-3g -o ro,uid={uid},gid={gid} "{self.device}" "{mp}") '
                      f'&& echo "Mounted {self.device} at {mp}." || (rmdir "{mp}" 2>/dev/null; exit 1)')
            self.proc.start("pkexec", ["sh", "-c", script])
            return
        self.proc.start("udisksctl", ["mount", "-b", self.device] + args)

    def _done(self, note):
        out = bytes(self.proc.readAllStandardOutput()).decode(errors="ignore").strip()
        err = bytes(self.proc.readAllStandardError()).decode(errors="ignore").strip()
        m = re.search(r" at (.+?)\.?\s*$", out)
        path = m.group(1) if m else _mountpoint_of(self.device)
        if path and os.path.isdir(path):
            self.mounted.emit(path, note)
            return
        if err:
            # убираем технический префикс GDBus
            err = re.sub(r"GDBus\.Error:[\w.]+:\s*", "", err)
            self.errors.append(err)
        if "not authorized" in err.lower() or "dismissed" in err.lower():
            self.attempts.clear()
        self._next()


class Unmounter(QObject):
    """Отключение раздела: udisksctl → gio → pkexec umount (для подключённых с правами администратора).
    При power_off — ещё и выключение питания флешки (безопасное извлечение)."""
    done = Signal(bool, str)

    def __init__(self, root, device, power_off=False, parent=None):
        super().__init__(parent)
        self.root, self.device, self.power_off = root, device, power_off
        self.steps = []
        if device.startswith("/dev/"):
            self.steps.append(("udisksctl", ["unmount", "-b", device]))
        self.steps.append(("gio", ["mount", "-u", root]))
        self.steps.append(("pkexec", ["umount", root]))
        self.errors = []

    def start(self):
        self._next()

    def _next(self):
        if not self.steps:
            self.done.emit(False, self.errors[0] if self.errors else tr('Не удалось отключить'))
            return
        prog, args = self.steps.pop(0)
        self.proc = QProcess(self)
        self.proc.finished.connect(self._finished)
        self.proc.start(prog, args)

    def _finished(self, *_a):
        err = bytes(self.proc.readAllStandardError()).decode(errors="ignore").strip()
        still = _mountpoint_of(self.device) if self.device.startswith("/dev/") else os.path.ismount(self.root)
        if self.proc.exitCode() == 0 and not still:
            from . import diskimages
            diskimages.after_unmount(self.device)    # образ — отсоединить, зашифрованный раздел — запереть
            if self.power_off and self.device.startswith("/dev/"):
                try:
                    parent = subprocess.run(["lsblk", "-ndo", "PKNAME", self.device], capture_output=True,
                                            text=True, timeout=3).stdout.strip()
                    if parent:
                        subprocess.run(["udisksctl", "power-off", "-b", "/dev/" + parent],
                                       capture_output=True, timeout=15)
                except Exception:
                    pass
            self.done.emit(True, "")
            return
        if err:
            self.errors.append(re.sub(r"GDBus\.Error:[\w.]+:\s*", "", err))
        if "dismissed" in err.lower() or "not authorized" in err.lower():
            self.steps.clear()
        self._next()


def start_mount(parent, device, on_mounted, on_error=None):
    m = Mounter(device, parent)
    from .qtutil import on_ui
    on_ui(m.mounted, lambda path, _note: on_mounted(path), parent)
    if on_error:
        on_ui(m.failed, lambda err, _kind: on_error(err), parent)
    m.start()
    return m


# ======================= Поиск =======================

class SortItem(QStandardItem):
    """Сортировка по скрытому значению (размер, время), а не по тексту."""

    def __lt__(self, other):
        a, b = self.data(Qt.UserRole + 2), other.data(Qt.UserRole + 2)
        if a is not None and b is not None:
            return a < b
        return self.text().lower() < other.text().lower()


KIND_EXTS = {
    "docs": (".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".md", ".xls", ".xlsx", ".ods", ".csv",
             ".ppt", ".pptx", ".odp", ".epub", ".djvu", ".fb2"),
    "images": (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".heic", ".avif", ".tif", ".tiff",
               ".raw", ".cr2", ".nef", ".arw", ".dng", ".jxl"),
    "video": (".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v", ".wmv", ".flv", ".mpg", ".mpeg", ".3gp", ".ts"),
    "audio": (".mp3", ".ogg", ".opus", ".flac", ".wav", ".m4a", ".aac", ".wma"),
    "archives": (".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".xz", ".bz2", ".zst", ".iso", ".deb", ".rpm",
                 ".appimage"),
}


def filter_options():
    """Варианты фильтров для кнопок-чипов поиска: (ключ, [(значение, подпись), …], подпись чипа)."""
    return [
        ("kind", [(None, tr('Любой тип')), ("docs", tr('Документы')), ("images", tr('Изображения')),
                  ("video", tr('Видео')), ("audio", tr('Музыка')), ("archives", tr('Архивы')),
                  ("folders", tr('Папки'))], tr('Тип')),
        ("min_size", [(None, tr('Любой размер')), (1 << 20, tr('больше 1 МБ')), (100 << 20, tr('больше 100 МБ')),
                      (1 << 30, tr('больше 1 ГБ'))], tr('Размер')),
        ("max_age", [(None, tr('Любая дата')), (86400, tr('за сегодня')), (7 * 86400, tr('за неделю')),
                     (30 * 86400, tr('за месяц')), (365 * 86400, tr('за год'))], tr('Изменён')),
    ]


class SearchThread(QThread):
    found = Signal(list)
    progress = Signal(str, int)

    def __init__(self, root, query, content=False, hidden=False, filters=None):
        super().__init__()
        self.root, self.query, self.content, self.hidden = root, query, content, hidden
        self.filters = dict(filters or {})
        self._stop = False
        q = query.lower().strip()
        self.glob = any(ch in q for ch in "*?[")
        self.words = q.split()
        kind = self.filters.get("kind")
        self.kind_exts = KIND_EXTS.get(kind) if kind and kind != "folders" else None
        self.min_size = self.filters.get("min_size") or 0
        age = self.filters.get("max_age") or 0
        self.min_mtime = time.time() - age if age else 0

    def match_filters(self, name, is_dir, st):
        kind = self.filters.get("kind")
        if kind == "folders" and not is_dir:
            return False
        if self.kind_exts is not None:
            if is_dir:
                return False
            low = name.lower()
            if not any(low.endswith(e) for e in self.kind_exts):
                return False
        if self.min_size and (is_dir or st.st_size < self.min_size):
            return False
        if self.min_mtime and st.st_mtime < self.min_mtime:
            return False
        return True

    def stop(self):
        self._stop = True

    def match_name(self, name):
        n = name.lower()
        if self.glob:
            return fnmatch.fnmatch(n, self.query.lower().strip())
        return all(w in n for w in self.words)

    def match_content(self, path, size):
        """Поиск внутри файла: обычный текст, а также PDF, Word/LibreOffice (docx, odt, xlsx, ods, pptx, odp)."""
        low = path.lower()
        try:
            if low.endswith((".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp", ".epub")):
                if size > 60 * 1024 * 1024:
                    return False
                import zipfile
                import re as _re
                with zipfile.ZipFile(path) as z:
                    parts = [n for n in z.namelist() if n.endswith(".xml") or n.endswith(".xhtml")
                             or n.endswith(".html")][:400]
                    text = " ".join(_re.sub(r"<[^>]+>", " ", z.read(n)[:4 << 20].decode("utf-8", "ignore"))
                                    for n in parts).lower()
                return all(w in text for w in self.words)
            if low.endswith(".pdf"):
                if size > 60 * 1024 * 1024 or not shutil.which("pdftotext"):
                    return False
                r = subprocess.run(["pdftotext", "-q", "-l", "200", path, "-"], capture_output=True, timeout=20)
                text = r.stdout.decode("utf-8", "ignore").lower()
                return all(w in text for w in self.words)
        except Exception:  # noqa: BLE001
            return False
        if size > 10 * 1024 * 1024:
            return False
        try:
            with open(path, "rb") as f:
                head = f.read(4096)
                if b"\0" in head:
                    return False
                data = head + f.read()
            text = data.decode("utf-8", errors="ignore").lower()
            return all(w in text for w in self.words)
        except OSError:
            return False

    def run(self):
        batch, count, last = [], 0, time.monotonic()
        stack = [self.root]
        skip = {"/proc", "/sys", "/dev", "/run", "/snap"}
        # файлы, в заметках которых есть все слова запроса, тоже считаются найденными
        note_hits = set()
        if self.words and not self.glob:
            from . import notes
            note_hits = {p for p, t in notes.store().all().items() if all(w in t.lower() for w in self.words)}
        while stack and not self._stop:
            d = stack.pop()
            try:
                it = os.scandir(d)
            except OSError:
                continue
            with it:
                for e in it:
                    if self._stop:
                        break
                    name = e.name
                    if not self.hidden and name.startswith("."):
                        continue
                    try:
                        is_dir = e.is_dir(follow_symlinks=False)
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if is_dir and e.path not in skip:
                        stack.append(e.path)
                    if not self.match_filters(name, is_dir, st):
                        continue
                    ok = not self.words or self.match_name(name) or e.path in note_hits
                    if not ok and self.content and not is_dir:
                        ok = self.match_content(e.path, st.st_size)
                    if ok:
                        batch.append((e.path, is_dir, st.st_size, st.st_mtime))
                        count += 1
            now = time.monotonic()
            if batch and (now - last > 0.25 or len(batch) > 200):
                self.found.emit(batch)
                batch = []
                last = now
                self.progress.emit(d, count)
        if batch:
            self.found.emit(batch)
        self.progress.emit("", count)


class ResultsPage(QWidget):
    """Результаты поиска или список файлов с меткой."""
    openRequested = Signal(list)
    contextMenuRequested = Signal(QPoint, list)
    selectionChanged = Signal()
    focused = Signal()
    revealRequested = Signal(str)
    saveRequested = Signal(object)
    kind = "search"
    prev_page = None   # папка, к которой вернёт «Назад», если список открыт на её месте

    def __init__(self, root, query, content=False, hidden=False, tag=None, parent=None, filters=None):
        super().__init__(parent)
        self.location = root
        self.query, self.tag = query, tag
        self.filters = dict(filters or {})
        self.thread = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QFrame()
        head.setObjectName("InfoBar")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(14, 8, 10, 8)
        if tag == tags.STAR:
            text = tr('<b>Избранное</b> — отмечайте файлы и папки звёздочкой: правая кнопка → «Добавить в избранное»')
        elif tag == tags.RECENT:
            text = tr('<b>Недавние файлы</b> — открытые в Prism Files и в других программах')
        elif tag:
            t = tags.TAG_BY_ID[tag]
            text = tr('Файлы с меткой <b>«{0}»</b>').format(t[1])
        else:
            text = tr('Поиск <b>«{0}»</b> в {1}').format(query, display_name(root))
        self.head_label = QLabel(text)
        self.head_label.setWordWrap(True)
        self.head_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        hl.addWidget(self.head_label, 1)
        head.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        hl.addWidget(self.status)
        if not tag:
            self.content_cb = QCheckBox(tr('Искать в содержимом'))
            self.content_cb.setChecked(content)
            self.content_cb.toggled.connect(lambda on: self.start(on))
            hl.addWidget(self.content_cb)
            self.stop_btn = QPushButton(tr('Остановить'))
            self.stop_btn.clicked.connect(self.stop)
            hl.addWidget(self.stop_btn)
        lay.addWidget(head)
        if not tag:
            lay.addWidget(self._build_chips())

        self.model = QStandardItemModel(0, 4, self)
        self.model.setHorizontalHeaderLabels([tr('Имя'), tr('Папка'), tr('Размер'), tr('Изменён')])
        self.view = FileTreeView()
        self.view.setDragEnabled(True)
        self.view.setDragDropMode(QAbstractItemView.DragOnly)
        self.view.setModel(self.model)
        self.view.setRootIsDecorated(False)
        self.view.setSortingEnabled(True)
        self.view.setUniformRowHeights(True)
        self.view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.setIconSize(QSize(22, 22))
        self.view.setDragEnabled(True)
        self.view.header().setSectionResizeMode(0, QHeaderView.Interactive)
        self.view.header().setSectionResizeMode(1, QHeaderView.Stretch)
        self.view.setColumnWidth(0, 320)
        self.view.activated.connect(lambda _i: self.openRequested.emit(self.selected_paths()))
        self.view.customContextMenuRequested.connect(self._context)
        self.view.selectionModel().selectionChanged.connect(lambda *_: self.selectionChanged.emit())
        self.view.installEventFilter(self)
        self.view.viewport().installEventFilter(self)
        lay.addWidget(self.view)
        self.empty = self._empty_state(tag)
        self.empty.hide()
        lay.addWidget(self.empty, 1)
        self.hidden = hidden
        if tag:
            self.fill_tag()
        else:
            self.start(content)

    def _build_chips(self):
        """Фильтры поиска кнопками-чипами: тип, размер, дата; «Сохранить поиск» — в боковую панель."""
        bar = QFrame()
        bar.setObjectName("SearchChips")
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(12, 6, 10, 6)
        hl.setSpacing(6)
        self.chips = {}
        for key, options, label in filter_options():
            b = QToolButton()
            b.setObjectName("Chip")
            b.setPopupMode(QToolButton.InstantPopup)
            m = QMenu(b)
            for val, text in options:
                a = m.addAction(text)
                a.triggered.connect(lambda _c=False, k=key, v=val: self.set_filter(k, v))
            b.setMenu(m)
            self.chips[key] = (b, options, label)
            hl.addWidget(b)
        hl.addStretch()
        self.save_btn = QPushButton(icons.svg_icon("star"), tr('Сохранить поиск'))
        self.save_btn.setToolTip(tr('Поиск появится в боковой панели и будет обновляться при открытии'))
        self.save_btn.clicked.connect(lambda: self.saveRequested.emit(self.spec()))
        hl.addWidget(self.save_btn)
        self._update_chips()
        return bar

    def _update_chips(self):
        for key, (b, options, label) in getattr(self, "chips", {}).items():
            val = self.filters.get(key)
            text = dict(options).get(val)
            b.setProperty("active", val is not None)
            b.style().unpolish(b)
            b.style().polish(b)
            b.setText(f"{label}: {text}" if val is not None else f"{label} ▾")

    def set_filter(self, key, val):
        if val is None:
            self.filters.pop(key, None)
        else:
            self.filters[key] = val
        self._update_chips()
        self.start(self.content_cb.isChecked() if hasattr(self, "content_cb") else False)

    def spec(self):
        return {"root": self.location, "query": self.query, "filters": dict(self.filters),
                "content": self.content_cb.isChecked() if hasattr(self, "content_cb") else False,
                "name": self.title()}

    def title(self):
        if self.tag:
            return tags.TAG_BY_ID[self.tag][1]
        if not self.query.strip():
            parts = [dict(opts).get(self.filters.get(k)) for k, opts, _l in filter_options() if self.filters.get(k) is not None]
            return tr('Поиск: {0}').format(", ".join(p for p in parts if p) or display_name(self.location))
        return tr('Поиск: {0}').format(self.query)

    def icon(self):
        if self.tag:
            pm = QPixmap(16, 16)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.setBrush(QColor(tags.TAG_BY_ID[self.tag][2]))
            p.setPen(Qt.NoPen)
            p.drawEllipse(2, 2, 12, 12)
            p.end()
            return QIcon(pm)
        return icons.svg_icon("search")

    def _add_rows(self, rows):
        for path, is_dir, size, mtime in rows:
            name = SortItem(file_icon(path), os.path.basename(path))
            name.setData(path, Qt.UserRole + 1)
            name.setDragEnabled(True)
            folder = SortItem(os.path.dirname(path))
            sz = SortItem("" if is_dir else human_size(size))
            sz.setData(-1 if is_dir else size, Qt.UserRole + 2)
            sz.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            dt = SortItem(time.strftime("%d.%m.%Y %H:%M", time.localtime(mtime)))
            dt.setData(mtime, Qt.UserRole + 2)
            for it in (name, folder, sz, dt):
                it.setEditable(False)
            self.model.appendRow([name, folder, sz, dt])
        self._update_status()

    def _update_status(self, done=None):
        n = self.model.rowCount()
        running = self.thread is not None and self.thread.isRunning()
        self.status.setText(tr('Найдено: {0}').format(n) + (tr(' · идёт поиск…') if running and done is None else ""))
        self.empty.setVisible(n == 0 and not running)
        self.view.setVisible(n > 0 or running)

    def _empty_state(self, tag):
        """Пустой список: крупный значок, заголовок и подсказка, что сделать."""
        from PySide6.QtCore import QSize as _QSize
        if tag == tags.STAR:
            sym, title, hint = "star", tr('Здесь пока пусто'), \
                tr('Щёлкните правой кнопкой по файлу или папке и выберите «Добавить в избранное».')
        elif tag == tags.RECENT:
            sym, title, hint = "clock", tr('Недавних файлов пока нет'), \
                tr('Здесь появятся файлы, которые вы открываете.')
        elif tag:
            sym, title, hint = "tag", tr('Файлов с этой меткой нет'), \
                tr('Метку можно поставить в контекстном меню файла.')
        else:
            sym, title, hint = "search", tr('Ничего не найдено'), ""
        w = QWidget()
        v = QVBoxLayout(w)
        v.addStretch(2)
        ic = QLabel()
        ic.setPixmap(icons.svg_icon(sym, theme.c["muted"]).pixmap(_QSize(64, 64)))
        ic.setAlignment(Qt.AlignCenter)
        v.addWidget(ic)
        t = QLabel(title)
        t.setObjectName("EmptyHint")
        t.setStyleSheet("font-size: 17px; font-weight: 600;")
        t.setAlignment(Qt.AlignCenter)
        v.addWidget(t)
        if hint:
            h = QLabel(hint)
            h.setObjectName("Muted")
            h.setWordWrap(True)
            h.setAlignment(Qt.AlignCenter)
            v.addWidget(h)
        v.addStretch(3)
        return w

    def fill_tag(self):
        self.model.removeRows(0, self.model.rowCount())
        rows = []
        if self.tag == tags.RECENT:
            from . import recent
            src = [p for p, _t in recent.items()]
        else:
            src = tags.store().paths_with(self.tag)
        for p in src:
            try:
                st = os.stat(p)
                rows.append((p, os.path.isdir(p), st.st_size, st.st_mtime))
            except OSError:
                pass
        self._add_rows(rows)
        self._update_status(True)

    def start(self, content=False):
        self.stop()
        self.model.removeRows(0, self.model.rowCount())
        self.thread = SearchThread(self.location, self.query, content, self.hidden, self.filters)
        self.thread.found.connect(self._add_rows)
        self.thread.progress.connect(self._progress)
        self.thread.finished.connect(self._search_finished)
        if hasattr(self, "stop_btn"):
            self.stop_btn.setEnabled(True)
        self.thread.start()
        self._update_status()

    def _search_finished(self):
        self._update_status(True)
        if hasattr(self, "stop_btn"):
            self.stop_btn.setEnabled(False)

    def _progress(self, d, count):
        if d:
            self.status.setText(tr('Найдено: {0} · {1}').format(count, self.fontMetrics().elidedText(d, Qt.ElideMiddle, 260)))

    def stop(self):
        if self.thread is not None:
            self.thread.stop()
            if not self.thread.wait(2000):
                _keep_alive(self.thread)
        if hasattr(self, "stop_btn"):
            self.stop_btn.setEnabled(False)

    def selected_paths(self):
        out = []
        for idx in self.view.selectionModel().selectedRows(0):
            p = idx.data(Qt.UserRole + 1)
            if p:
                out.append(p)
        return out

    def current_path(self):
        s = self.selected_paths()
        return s[0] if s else None

    def visible_paths(self):
        return [self.model.item(r, 0).data(Qt.UserRole + 1) for r in range(self.model.rowCount())]

    def item_count(self):
        return self.model.rowCount()

    def refresh(self):
        if self.tag:
            self.fill_tag()
        else:
            self.start(self.content_cb.isChecked())

    def select_all(self):
        self.view.selectAll()

    def focus_view(self):
        self.view.setFocus()

    def _context(self, pos):
        idx = self.view.indexAt(pos)
        if not idx.isValid():
            self.view.clearSelection()
        self.contextMenuRequested.emit(self.view.viewport().mapToGlobal(pos), self.selected_paths())

    def eventFilter(self, obj, e):
        if e.type() in (QEvent.FocusIn, QEvent.MouseButtonPress):
            self.focused.emit()
        return super().eventFilter(obj, e)


# ======================= Анализ занятого места =======================

PALETTE = ["#3b82f6", "#22c55e", "#f97316", "#a855f7", "#ec4899", "#14b8a6", "#eab308", "#ef4444",
           "#8b93a1"]


class ScanThread(QThread):
    progress = Signal(str, object)
    done = Signal(object)

    def __init__(self, root):
        super().__init__()
        self.root = root
        self._stop = False
        self.sizes = {}

    def stop(self):
        self._stop = True

    def _scan(self, path, dev):
        total = 0
        try:
            it = os.scandir(path)
        except OSError:
            return 0
        with it:
            for e in it:
                if self._stop:
                    return total
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                if e.is_dir(follow_symlinks=False):
                    if st.st_dev != dev:
                        continue
                    total += self._scan(e.path, dev)
                else:
                    total += st.st_blocks * 512 if hasattr(st, "st_blocks") else st.st_size
        self.sizes[path] = total
        self.scanned += 1
        now = time.monotonic()
        if now - self.last > 0.2:
            self.last = now
            self.progress.emit(path, self.scanned)
        return total

    def run(self):
        self.scanned, self.last = 0, 0
        try:
            dev = os.stat(self.root).st_dev
        except OSError:
            self.done.emit({})
            return
        self._scan(self.root, dev)
        self.done.emit(self.sizes)


class Donut(QWidget):
    segmentClicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items = []
        self.total = 0
        self.center = ""
        self.setMinimumSize(260, 260)
        self.hover = -1
        self.setMouseTracking(True)

    def set_data(self, items, total, center):
        self.items, self.total, self.center = items, total, center
        self.update()

    def _angles(self):
        res, start = [], 90.0
        for it in self.items:
            span = -360.0 * it["size"] / self.total if self.total else 0
            res.append((start, span))
            start += span
        return res

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        side = min(self.width(), self.height()) - 20
        rect = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        thick = side * 0.17
        inner = rect.adjusted(thick / 2, thick / 2, -thick / 2, -thick / 2)
        p.setPen(QPen(QColor(theme.c["bar_bg"]), thick, Qt.SolidLine, Qt.FlatCap))
        p.drawArc(inner, 0, 360 * 16)
        for i, ((start, span), it) in enumerate(zip(self._angles(), self.items)):
            w = thick * (1.15 if i == self.hover else 1.0)
            p.setPen(QPen(QColor(it["color"]), w, Qt.SolidLine, Qt.FlatCap))
            if abs(span) > 0.5:
                p.drawArc(inner, int(start * 16), int((span + (0.6 if span < -1 else 0)) * 16))
        p.setPen(QColor(theme.c["text"]))
        f = QFont(self.font())
        f.setPointSizeF(f.pointSizeF() * 1.6)
        f.setBold(True)
        p.setFont(f)
        p.drawText(rect.adjusted(0, -14, 0, -14), Qt.AlignCenter, human_size(self.total))
        f2 = QFont(self.font())
        p.setFont(f2)
        p.setPen(QColor(theme.c["muted"]))
        p.drawText(rect.adjusted(20, 26, -20, 26), Qt.AlignCenter,
                   self.fontMetrics().elidedText(self.center, Qt.ElideMiddle, int(side * 0.55)))

    def _index_at(self, pos):
        import math
        cx, cy = self.width() / 2, self.height() / 2
        dx, dy = pos.x() - cx, cy - pos.y()
        r = math.hypot(dx, dy)
        side = min(self.width(), self.height()) - 20
        if not (side / 2 - side * 0.17 <= r <= side / 2):
            return -1
        ang = math.degrees(math.atan2(dy, dx))
        for i, (start, span) in enumerate(self._angles()):
            a = (ang - start) % 360
            a = a - 360 if a > 0 else 0.0  # угол по часовой стрелке от начала сегмента
            if span <= a <= 0:
                return i
        return -1

    def mouseMoveEvent(self, e):
        i = self._index_at(e.position())
        if i != self.hover:
            self.hover = i
            self.setCursor(Qt.PointingHandCursor if i >= 0 and self.items[i].get("is_dir") else Qt.ArrowCursor)
            self.setToolTip(f"{self.items[i]['name']}: {human_size(self.items[i]['size'])}" if i >= 0 else "")
            self.update()

    def mouseReleaseEvent(self, e):
        i = self._index_at(e.position())
        if i >= 0 and self.items[i].get("is_dir") and self.items[i].get("path"):
            self.segmentClicked.emit(self.items[i]["path"])

    def leaveEvent(self, e):
        self.hover = -1
        self.update()


class BarDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        frac = index.data(Qt.UserRole + 3)
        if frac is None:
            return super().paint(painter, option, index)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        r = option.rect.adjusted(8, option.rect.height() // 2 - 4, -60, -(option.rect.height() // 2 - 4))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(theme.c["bar_bg"]))
        painter.drawRoundedRect(r, 4, 4)
        fr = QRectF(r)
        fr.setWidth(max(3.0, r.width() * frac))
        painter.setBrush(QColor(index.data(Qt.UserRole + 4) or theme.accent))
        painter.drawRoundedRect(fr, 4, 4)
        painter.setPen(QColor(theme.c["muted"]))
        painter.drawText(option.rect.adjusted(0, 0, -6, 0), Qt.AlignRight | Qt.AlignVCenter,
                         f"{frac * 100:.1f}%".replace(".", ","))
        painter.restore()


class AnalyzerPage(QWidget):
    openRequested = Signal(list)
    contextMenuRequested = Signal(QPoint, list)
    selectionChanged = Signal()
    focused = Signal()
    kind = "analyzer"

    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.scan_root = root
        self.location = root
        self.sizes = {}
        self.thread = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QFrame()
        head.setObjectName("InfoBar")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(10, 6, 10, 6)
        self.up_btn = QToolButton()
        self.up_btn.setIcon(icons.svg_icon("up"))
        self.up_btn.setToolTip(tr('На уровень выше'))
        self.up_btn.clicked.connect(self.go_up)
        hl.addWidget(self.up_btn)
        self.path_label = QLabel()
        self.path_label.setStyleSheet("font-weight: 500;")
        hl.addWidget(self.path_label, 1)
        self.status = QLabel()
        self.status.setObjectName("Muted")
        hl.addWidget(self.status)
        rescan = QPushButton(tr('Пересканировать'))
        rescan.clicked.connect(lambda: self.scan(self.scan_root))
        hl.addWidget(rescan)
        lay.addWidget(head)

        self.vol_label = QLabel()
        self.vol_label.setObjectName("Muted")
        self.vol_bar = QProgressBar()
        self.vol_bar.setRange(0, 1000)
        self.vol_bar.setFixedHeight(6)
        vw = QWidget()
        vl = QVBoxLayout(vw)
        vl.setContentsMargins(16, 10, 16, 4)
        vl.setSpacing(4)
        vl.addWidget(self.vol_label)
        vl.addWidget(self.vol_bar)
        lay.addWidget(vw)

        body = QHBoxLayout()
        body.setContentsMargins(10, 6, 10, 10)
        self.donut = Donut()
        self.donut.segmentClicked.connect(self.show_dir)
        body.addWidget(self.donut, 2)
        self.model = QStandardItemModel(0, 4, self)
        self.model.setHorizontalHeaderLabels([tr('Имя'), tr('Размер'), tr('Доля'), tr('Элементов')])
        self.view = FileTreeView()
        self.view.setDragEnabled(True)
        self.view.setDragDropMode(QAbstractItemView.DragOnly)
        self.view.setModel(self.model)
        self.view.setRootIsDecorated(False)
        self.view.setUniformRowHeights(True)
        self.view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.setItemDelegateForColumn(2, BarDelegate(self.view))
        self.view.setIconSize(QSize(20, 20))
        self.view.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.view.setColumnWidth(1, 100)
        self.view.setColumnWidth(2, 200)
        self.view.setColumnWidth(3, 90)
        self.view.activated.connect(self._activated)
        self.view.customContextMenuRequested.connect(
            lambda pos: self.contextMenuRequested.emit(self.view.viewport().mapToGlobal(pos), self.selected_paths()))
        self.view.selectionModel().selectionChanged.connect(lambda *_: self.selectionChanged.emit())
        self.view.installEventFilter(self)
        body.addWidget(self.view, 3)
        lay.addLayout(body, 1)
        self.scan(root)

    def title(self):
        return tr('Анализ: {0}').format(display_name(self.scan_root))

    def icon(self):
        return icons.svg_icon("pie")

    def scan(self, root):
        self.stop()
        self.scan_root = root
        self.location = root
        self.sizes = {}
        self.model.removeRows(0, self.model.rowCount())
        self.path_label.setText(root)
        self.status.setText(tr('Сканирование…'))
        self.donut.set_data([], 0, tr('сканирование…'))
        self.thread = ScanThread(root)
        self.thread.progress.connect(self._scan_progress)
        self.thread.done.connect(self._done)
        self.thread.start()
        v = volume_for(root)
        if v and v["total"]:
            used = v["total"] - v["free"]
            self.vol_bar.setValue(int(used / v["total"] * 1000))
            self.vol_label.setText(tr('Диск «{0}»: занято {1} из {2}, свободно {3}').format(v['name'] or v['root'], human_size(used), human_size(v['total']), human_size(v['free'])))

    def _scan_progress(self, d, n):
        self.status.setText(tr('Сканирование… папок: {0} · {1}').format(n, self.fontMetrics().elidedText(d, Qt.ElideMiddle, 300)))

    def _done(self, sizes):
        self.sizes = sizes
        self.status.setText(tr('Готово · просканировано папок: {0}').format(len(sizes)))
        self.show_dir(self.scan_root)

    def stop(self):
        if self.thread is not None and self.thread.isRunning():
            self.thread.stop()
            if not self.thread.wait(3000):
                _keep_alive(self.thread)

    def show_dir(self, path):
        if path not in self.sizes:
            self.scan(path)
            return
        self.location = path
        self.path_label.setText(path)
        children = []
        try:
            with os.scandir(path) as it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if e.is_dir(follow_symlinks=False):
                        size = self.sizes.get(e.path, 0)
                        children.append({"name": e.name, "path": e.path, "size": size, "is_dir": True})
                    else:
                        size = st.st_blocks * 512 if hasattr(st, "st_blocks") else st.st_size
                        children.append({"name": e.name, "path": e.path, "size": size, "is_dir": False})
        except OSError:
            pass
        children.sort(key=lambda c: -c["size"])
        total = self.sizes.get(path, sum(c["size"] for c in children))
        self.model.removeRows(0, self.model.rowCount())
        chart = []
        for i, c in enumerate(children):
            color = PALETTE[i] if i < 8 else PALETTE[8]
            c["color"] = color
            if i < 8:
                chart.append(c)
            frac = c["size"] / total if total else 0
            name = QStandardItem(file_icon(c["path"]), c["name"])
            name.setData(c["path"], Qt.UserRole + 1)
            size = QStandardItem(human_size(c["size"]))
            size.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            bar = QStandardItem("")
            bar.setData(frac, Qt.UserRole + 3)
            bar.setData(color, Qt.UserRole + 4)
            cnt = ""
            if c["is_dir"]:
                try:
                    cnt = str(len(os.listdir(c["path"])))
                except OSError:
                    cnt = "—"
            self.model.appendRow([name, size, bar, QStandardItem(cnt)])
        rest = sum(c["size"] for c in children[8:])
        if rest:
            chart.append({"name": tr('Прочее'), "size": rest, "color": PALETTE[8], "is_dir": False})
        self.donut.set_data(chart, total, display_name(path))
        self.up_btn.setEnabled(path != "/")

    def go_up(self):
        parent = os.path.dirname(self.location)
        if parent and parent != self.location:
            self.show_dir(parent)

    def _activated(self, idx):
        p = idx.siblingAtColumn(0).data(Qt.UserRole + 1)
        if p and os.path.isdir(p):
            self.show_dir(p)
        elif p:
            self.openRequested.emit([p])

    def selected_paths(self):
        return [i.data(Qt.UserRole + 1) for i in self.view.selectionModel().selectedRows(0)
                if i.data(Qt.UserRole + 1)]

    def current_path(self):
        s = self.selected_paths()
        return s[0] if s else None

    def visible_paths(self):
        return [self.model.item(r, 0).data(Qt.UserRole + 1) for r in range(self.model.rowCount())]

    def item_count(self):
        return self.model.rowCount()

    def refresh(self):
        self.scan(self.location)

    def select_all(self):
        self.view.selectAll()

    def focus_view(self):
        self.view.setFocus()

    def eventFilter(self, obj, e):
        if e.type() in (QEvent.FocusIn, QEvent.MouseButtonPress):
            self.focused.emit()
        return super().eventFilter(obj, e)
