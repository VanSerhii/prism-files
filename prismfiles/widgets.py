# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Адресная строка «хлебные крошки», боковая панель, мелкие виджеты."""
import os
import subprocess

from PySide6.QtCore import Qt, Signal, QSize, QRect, QRectF, QTimer, QDir
from PySide6.QtGui import QColor, QPainter, QIcon, QPixmap, QFont
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QToolButton, QLineEdit, QStackedWidget,
                               QTreeWidget, QTreeWidgetItem, QStyledItemDelegate, QStyle,
                               QAbstractItemView, QCompleter, QFrame, QStyleOptionViewItem)

try:
    from PySide6.QtGui import QFileSystemModel
except ImportError:
    from PySide6.QtWidgets import QFileSystemModel

from . import icons, tags
from .theme import theme, Menu
from .utils import (COMPUTER_LOCATION, NETWORK_LOCATION, is_special, display_name, xdg_dirs, real_volumes, human_size,
                    trash_files_dir)
from .i18n import tr


# ======================= Адресная строка =======================

class BreadcrumbBar(QFrame):
    navigateRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Breadcrumb")
        self.setFixedHeight(34)
        self.location = ""
        self.stack = QStackedWidget(self)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.addWidget(self.stack)

        self.crumbs = QWidget()
        self.crumb_lay = QHBoxLayout(self.crumbs)
        self.crumb_lay.setContentsMargins(0, 0, 0, 0)
        self.crumb_lay.setSpacing(0)
        self.stack.addWidget(self.crumbs)

        self.edit = QLineEdit()
        self.edit.setFrame(False)
        self.edit.setStyleSheet("QLineEdit { border: none; background: transparent; padding: 0 4px; }")
        self.edit.returnPressed.connect(self._commit)
        self.edit.installEventFilter(self)
        self.edit.setContextMenuPolicy(Qt.CustomContextMenu)
        self.edit.customContextMenuRequested.connect(self._edit_menu)
        comp_model = QFileSystemModel(self)
        comp_model.setFilter(QDir.AllDirs | QDir.NoDotAndDotDot | QDir.Drives)
        comp_model.setRootPath("/")
        self.completer = QCompleter(comp_model, self)
        self.completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.completer.activated.connect(lambda _t: self._commit())
        self.edit.setCompleter(self.completer)
        self.stack.addWidget(self.edit)
        self.setCursor(Qt.IBeamCursor)

    def set_location(self, loc):
        self.location = loc
        self._rebuild()
        self.stack.setCurrentWidget(self.crumbs)

    def start_edit(self):
        self.edit.setText("" if is_special(self.location) else self.location)
        self.stack.setCurrentWidget(self.edit)
        self.edit.setFocus()
        self.edit.selectAll()

    def _commit(self):
        text = self.edit.text().strip()
        if text:
            if text.startswith("file://"):
                from urllib.parse import unquote
                text = unquote(text[7:])
            self.navigateRequested.emit(os.path.expanduser(text))
        self.stack.setCurrentWidget(self.crumbs)

    def eventFilter(self, obj, e):
        from PySide6.QtCore import QEvent
        if obj is self.edit:
            if e.type() == QEvent.KeyPress and e.key() == Qt.Key_Escape:
                self.stack.setCurrentWidget(self.crumbs)
                return True
            # фокус уходит в контекстное меню — поле не закрываем, иначе «Копировать» не сработает
            if e.type() == QEvent.FocusOut and not self.completer.popup().isVisible() \
                    and e.reason() != Qt.PopupFocusReason:
                QTimer.singleShot(0, lambda: self.stack.setCurrentWidget(self.crumbs))
        return super().eventFilter(obj, e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.start_edit()
        super().mousePressEvent(e)

    def _path_text(self):
        return "" if is_special(self.location) else self.location

    def copy_path(self):
        from PySide6.QtGui import QGuiApplication
        if self._path_text():
            QGuiApplication.clipboard().setText(self._path_text())
            win = self.window()
            if hasattr(win, "toast"):
                win.toast(tr('Путь скопирован'))

    def contextMenuEvent(self, e):
        # правый щелчок по «крошкам»: скопировать путь или ввести его вручную
        if self.stack.currentWidget() is self.edit:
            return super().contextMenuEvent(e)
        m = Menu(self)
        a = m.addAction(icons.svg_icon("copy"), tr('Копировать путь'), self.copy_path)
        a.setEnabled(bool(self._path_text()))
        m.addAction(icons.svg_icon("rename"), tr('Изменить путь'), self.start_edit)
        m.exec(e.globalPos())

    def _edit_menu(self, pos):
        """Своё меню для поля пути: в оформлении программы и на её языке."""
        from PySide6.QtGui import QGuiApplication
        ed = self.edit
        m = Menu(self)
        has_sel = ed.hasSelectedText()
        clip = QGuiApplication.clipboard().text().strip()
        a = m.addAction(icons.svg_icon("cut"), tr('Вырезать'), ed.cut)
        a.setEnabled(has_sel)
        a = m.addAction(icons.svg_icon("copy"), tr('Копировать'), ed.copy)
        a.setEnabled(has_sel)
        a = m.addAction(icons.svg_icon("paste"), tr('Вставить'), ed.paste)
        a.setEnabled(bool(clip))
        a = m.addAction(icons.svg_icon("forward"), tr('Вставить и перейти'),
                        lambda: (ed.setText(clip), self._commit()))
        a.setEnabled(bool(clip))
        m.addSeparator()
        m.addAction(icons.svg_icon("copy"), tr('Копировать путь'),
                    lambda: QGuiApplication.clipboard().setText(ed.text()))
        m.addAction(tr('Выделить всё'), ed.selectAll)
        m.exec(ed.mapToGlobal(pos))
        ed.setFocus()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self._rebuild)

    def _segments(self, loc=None):
        loc = loc or self.location
        if is_special(loc) or not loc:
            return [(loc or COMPUTER_LOCATION, display_name(loc or COMPUTER_LOCATION))]
        segs = []
        home = os.path.expanduser("~")
        p = os.path.normpath(loc)
        from .utils import gvfs_root_of
        g = gvfs_root_of(p)
        from .archives import archive_of
        arch = archive_of(p)
        if arch:  # архив, открытый как папка: «… › Загрузки › photos.zip › внутри»
            parent_segs = self._segments(os.path.dirname(arch[1]))[1:] if arch[1] else []
            base = arch[0]
            segs = parent_segs + [(arch[0], os.path.basename(arch[1]))]
            rest = os.path.relpath(p, arch[0])
        elif g:  # сетевая папка: «Сеть › serhii — My Nas › …» вместо /run/user/1000/gvfs/smb-share:…
            base = g[0]
            segs = [(NETWORK_LOCATION, tr('Сеть')), (g[0], g[1])]
            rest = os.path.relpath(p, g[0])
        elif p == home or p.startswith(home + os.sep):
            base = home
            segs.append((home, tr('Домашняя папка')))
            rest = os.path.relpath(p, home)
        else:
            base = "/"
            segs.append(("/", tr('Файловая система')))
            rest = p.lstrip("/")
        cur = base
        if rest and rest != ".":
            for part in rest.split(os.sep):
                cur = os.path.join(cur, part)
                segs.append((cur, display_name(cur) if cur in [d[2] for d in xdg_dirs()] else part))
        return [(COMPUTER_LOCATION, "")] + segs

    def _rebuild(self):
        while self.crumb_lay.count():
            it = self.crumb_lay.takeAt(0)
            w = it.widget()
            if w:
                w.deleteLater()
        segs = self._segments()
        widgets = []
        for i, (path, label) in enumerate(segs):
            if path == COMPUTER_LOCATION and not label:
                b = QToolButton()
                b.setIcon(icons.svg_icon("computer", size=16))
                b.setToolTip(tr('Этот компьютер'))
            else:
                b = QToolButton()
                b.setText(label)
                b.setObjectName("Crumb")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, p=path: self.navigateRequested.emit(p))
            widgets.append(b)
            if not is_special(path) or (i < len(segs) - 1):
                sep = QToolButton()
                sep.setObjectName("CrumbSep")
                sep.setIcon(icons.svg_icon("forward", size=12))
                sep.setIconSize(QSize(12, 12))
                sep.setCursor(Qt.PointingHandCursor)
                sep.setToolTip(tr('Вложенные папки'))
                sep.clicked.connect(lambda _=False, p=path, s=sep: self._sub_menu(p, s))
                if i < len(segs) - 1 or os.path.isdir(path):
                    widgets.append(sep)
        # Если не помещается — прячем начальные элементы за «…»
        avail = max(100, self.width() - 40)
        total = 0
        shown = []
        for w in reversed(widgets):
            total += w.sizeHint().width()
            if total > avail and shown:
                break
            shown.append(w)
        hidden = len(widgets) - len(shown)
        if hidden > 0:
            more = QToolButton()
            more.setText("…")
            more.setObjectName("Crumb")
            m = Menu(more)
            for path, label in segs[: max(1, hidden // 2 + 1)]:
                if label:
                    m.addAction(label, lambda p=path: self.navigateRequested.emit(p))
            more.setMenu(m)
            more.setPopupMode(QToolButton.InstantPopup)
            self.crumb_lay.addWidget(more)
        for w in widgets[:hidden]:
            w.deleteLater()
        for w in reversed(shown):
            self.crumb_lay.addWidget(w)
        self.crumb_lay.addStretch()

    def _sub_menu(self, path, button):
        m = Menu(self)
        if is_special(path):
            entries = [(p, label) for _k, label, p, _i in xdg_dirs()] + [("/", tr('Файловая система'))]
        else:
            try:
                names = sorted((n for n in os.listdir(path) if not n.startswith(".")
                                and os.path.isdir(os.path.join(path, n))), key=str.lower)
            except OSError:
                names = []
            entries = [(os.path.join(path, n), n) for n in names[:60]]
        if not entries:
            a = m.addAction(tr('Нет вложенных папок'))
            a.setEnabled(False)
        folder_icon = icons.theme_icon("folder", fallback=icons.svg_icon("folder"))
        for p, label in entries:
            m.addAction(folder_icon, label, lambda p=p: self.navigateRequested.emit(p))
        m.exec(button.mapToGlobal(button.rect().bottomLeft()))


# ======================= Боковая панель =======================

LOC_ROLE = Qt.UserRole + 1
KIND_ROLE = Qt.UserRole + 2
USAGE_ROLE = Qt.UserRole + 3


class SidebarDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        s = super().sizeHint(option, index)
        kind = index.data(KIND_ROLE)
        if kind == "section":
            return QSize(s.width(), 30)
        if index.data(USAGE_ROLE) is not None:
            return QSize(s.width(), 52)
        return QSize(s.width(), max(32, s.height()))

    def paint(self, painter, option, index):
        kind = index.data(KIND_ROLE)
        if kind == "section":
            painter.save()
            f = QFont(option.font)
            f.setPointSizeF(f.pointSizeF() * 0.85)
            f.setWeight(QFont.Medium)
            painter.setFont(f)
            painter.setPen(QColor(theme.c["muted"]))
            painter.drawText(option.rect.adjusted(14, 6, -4, 0), Qt.AlignLeft | Qt.AlignVCenter,
                             index.data(Qt.DisplayRole).upper())
            painter.restore()
            return
        usage = index.data(USAGE_ROLE)
        if usage is None:
            if index.data(LOC_ROLE + 12):  # вложенная сетевая папка — с отступом
                option = QStyleOptionViewItem(option)
                option.rect = option.rect.adjusted(18, 0, 0, 0)
            super().paint(painter, option, index)
            if index.data(EJECT_ROLE):
                r = option.rect.adjusted(10, 0, -10, 0)
                er = QRect(r.right() - 22, r.top() + (r.height() - 18) // 2, 18, 18)
                icons.svg_icon("eject", theme.c["muted"], size=18).paint(painter, er)
            return
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        style = opt.widget.style() if opt.widget else None
        if style:
            style.drawPrimitive(QStyle.PE_PanelItemViewItem, opt, painter, opt.widget)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        r = option.rect.adjusted(10, 4, -10, -4)
        icon = index.data(Qt.DecorationRole)
        if isinstance(icon, QIcon):
            icon.paint(painter, QRect(r.left() - 2, r.top() + (r.height() - 34) // 2, 34, 34))
        tx = r.left() + 40
        solid_sel = theme.skin == "mint" and bool(option.state & QStyle.State_Selected)
        painter.setPen(QColor("#ffffff" if solid_sel else theme.c["text"]))
        fm = option.fontMetrics
        frac, text = usage
        if index.data(EJECT_ROLE):
            er = QRect(r.right() - 24, r.top() + (r.height() - 22) // 2, 22, 22)
            icons.svg_icon("eject", "#ffffff" if solid_sel else theme.c["muted"], size=18).paint(painter, er.adjusted(2, 2, -2, -2))
            r = r.adjusted(0, 0, -30, 0)
        pct_w = 0
        if frac is not None:
            pct = f"{int(round(frac * 100))}%"
            pf = QFont(option.font)
            pf.setWeight(QFont.Medium)
            pf.setPointSizeF(pf.pointSizeF() * 0.85)
            painter.save()
            painter.setFont(pf)
            painter.setPen(QColor("#ffffff" if solid_sel else usage_color(frac)))
            pct_w = painter.fontMetrics().horizontalAdvance(pct) + 6
            painter.drawText(QRect(r.right() - pct_w, r.top(), pct_w, 18), Qt.AlignRight | Qt.AlignVCenter, pct)
            painter.restore()
        name = fm.elidedText(index.data(Qt.DisplayRole), Qt.ElideRight, r.right() - tx - pct_w)
        painter.drawText(QRect(tx, r.top(), r.right() - tx - pct_w, 18), Qt.AlignLeft | Qt.AlignVCenter, name)
        if frac is None:  # неподключённый раздел: только подпись
            f = QFont(option.font)
            f.setPointSizeF(f.pointSizeF() * 0.82)
            painter.setFont(f)
            painter.setPen(QColor(theme.c["muted"]))
            painter.drawText(QRect(tx, r.top() + 20, r.right() - tx, 16), Qt.AlignLeft | Qt.AlignVCenter,
                             fm.elidedText(text, Qt.ElideRight, r.right() - tx))
            painter.restore()
            return
        bar = QRectF(tx, r.top() + 20, r.right() - tx, 6)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 90) if solid_sel else QColor(theme.c["bar_bg"]))
        painter.drawRoundedRect(bar, 3, 3)
        fill = QRectF(bar)
        fill.setWidth(max(6.0, bar.width() * frac))
        painter.setBrush(QColor("#ffffff" if solid_sel else usage_color(frac)))
        painter.drawRoundedRect(fill, 3, 3)
        f = QFont(option.font)
        f.setPointSizeF(f.pointSizeF() * 0.82)
        painter.setFont(f)
        painter.setPen(QColor("#ffffff" if solid_sel else theme.c["muted"]))
        painter.drawText(QRect(tx, r.top() + 28, r.right() - tx, 14), Qt.AlignLeft | Qt.AlignVCenter,
                         fm.elidedText(text, Qt.ElideRight, r.right() - tx))
        painter.restore()


class SidebarTree(QTreeWidget):
    dropFiles = Signal(list, str, str)
    bookmarkDropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SidebarTree")
        self.setHeaderHidden(True)
        self.setRootIsDecorated(False)
        self.setIndentation(0)
        self.setIconSize(QSize(20, 20))
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)
        self.setItemDelegate(SidebarDelegate(self))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setFocusPolicy(Qt.NoFocus)

    def _urls(self, e):
        md = e.mimeData()
        return [u.toLocalFile() for u in md.urls() if u.isLocalFile()] if md.hasUrls() else []

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        it = self.itemAt(e.position().toPoint())
        loc = it.data(0, LOC_ROLE) if it else None
        if loc and not is_special(loc) and os.path.isdir(loc):
            e.setDropAction(Qt.CopyAction if e.modifiers() & Qt.ControlModifier else Qt.MoveAction)
            e.accept()
            return
        if all(os.path.isdir(p) for p in self._urls(e)):
            e.setDropAction(Qt.LinkAction)
            e.accept()
            return
        e.ignore()

    def dropEvent(self, e):
        paths = self._urls(e)
        it = self.itemAt(e.position().toPoint())
        loc = it.data(0, LOC_ROLE) if it else None
        if loc and not is_special(loc) and os.path.isdir(loc):
            kind = "copy" if e.modifiers() & Qt.ControlModifier else "move"
            if loc == trash_files_dir():
                kind = "trash"
            self.dropFiles.emit(paths, loc, kind)
        elif paths and all(os.path.isdir(p) for p in paths):
            self.bookmarkDropped.emit(paths)
        e.accept()


DEV_ROLE = Qt.UserRole + 4
EJECT_ROLE = Qt.UserRole + 5


QA_COMPUTER, QA_RECENT, QA_STAR = "@computer", "@recent", "@star"
QA_SPECIAL = (QA_COMPUTER, QA_RECENT, QA_STAR)
QA_ROLE = Qt.UserRole + 40
# разделы боковой панели, которые можно скрыть (ключ, название)
SIDEBAR_SECTIONS = (("drives", 'Диски'), ("phones", 'Телефоны'), ("network", 'Сеть'),
                    ("vaults", 'Сейфы'), ("tags", 'Метки'), ("saved", 'Сохранённые поиски'))


def default_quick_access():
    return list(QA_SPECIAL) + [p for _k, _l, p, _i in xdg_dirs()] + [trash_files_dir()]


def quick_access_entry(key):
    """(название, значок, расположение, вид) пункта быстрого доступа — для панели и окна настройки."""
    from .utils import special_folder_icon, trash_icon_name
    acc = theme.accent
    if key == QA_COMPUTER:
        return tr('Этот компьютер'), icons.svg_icon("computer", acc), COMPUTER_LOCATION, "place"
    if key in (QA_RECENT, QA_STAR):
        tid = tags.RECENT if key == QA_RECENT else tags.STAR
        return tags.TAG_BY_ID[tid][1], icons.svg_icon("clock" if key == QA_RECENT else "star", acc), None, "tag"
    if os.path.normpath(key) == os.path.normpath(trash_files_dir()):
        return (tr('Корзина'), icons.theme_icon(trash_icon_name(), "user-trash", fallback=icons.svg_icon("trash", acc)),
                trash_files_dir(), "trash")
    symbols = {"user-home": "home", "user-desktop": "desktop", "folder-documents": "doc",
               "folder-download": "download", "folder-pictures": "image", "folder-music": "music",
               "folder-videos": "video"}
    sym = symbols.get(special_folder_icon(key) or "", "server" if "/gvfs/" in key else "folder")
    return display_name(key), icons.svg_icon(sym, acc), key, "bookmark"


class Sidebar(QFrame):
    netHostRequested = Signal(object)
    netHostUnmountRequested = Signal(object)
    netHostUnpinRequested = Signal(object)
    gvfsUnmountRequested = Signal(object)
    netMountRequested = Signal(str)
    netUnmountRequested = Signal(str)
    netDeleteRequested = Signal(str)
    netAddRequested = Signal()
    mountRequested = Signal(str)
    unmountRequested = Signal(str, str, bool)   # точка монтирования, устройство, выключить питание
    locationActivated = Signal(str)
    newTabRequested = Signal(str)
    paneRequested = Signal(int)          # следующее действие — в левой (0) или правой (1) панели
    tagActivated = Signal(str)
    savedSearchActivated = Signal(object)
    phoneActivated = Signal(object)
    vaultActivated = Signal(str)
    vaultLockRequested = Signal(str)
    vaultAddRequested = Signal()
    vaultForgetRequested = Signal(str)
    savedSearchRemoved = Signal(str)
    saved_searches = []
    bookmarksChanged = Signal(list)
    dropFiles = Signal(list, str, str)

    def __init__(self, bookmarks, parent=None):
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.bookmarks = list(bookmarks)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.tree = SidebarTree()
        lay.addWidget(self.tree)
        self.tree.itemClicked.connect(self._clicked)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.dropFiles.connect(self.dropFiles)
        self.tree.bookmarkDropped.connect(self.add_bookmarks)
        self.tree.viewport().installEventFilter(self)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_drives)
        self.timer.start(6000)
        self._drive_sig = None
        tags.store().changed.connect(self.rebuild)
        from .foldercolors import store as fc_store
        fc_store().changed.connect(self.rebuild)
        self.rebuild()

    hidden_sections = set()
    _cur_tag = None

    def _section(self, title):
        it = QTreeWidgetItem([title])
        it.setData(0, KIND_ROLE, "section")
        for key, t in SIDEBAR_SECTIONS:
            if tr(t) == title:
                it.setData(0, QA_ROLE, key)
        if title == tr('Быстрый доступ'):
            it.setData(0, QA_ROLE, "quick")
        it.setFlags(Qt.NoItemFlags)
        self.tree.addTopLevelItem(it)
        return it

    def _item(self, title, icon, loc, kind="place", tooltip=None):
        it = QTreeWidgetItem([title])
        it.setIcon(0, icon)
        it.setData(0, LOC_ROLE, loc)
        it.setData(0, KIND_ROLE, kind)
        it.setToolTip(0, tooltip or (loc if loc and loc.startswith("/") else title))
        self.tree.addTopLevelItem(it)
        return it

    def rebuild(self):
        cur = self.tree.currentItem().data(0, LOC_ROLE) if self.tree.currentItem() else None
        self.tree.clear()
        self._section(tr('Быстрый доступ'))
        # значки как в боковой панели Finder (macOS): тонкие символы в цвет акцента
        for key in self.bookmarks:
            title, icon, loc, kind = quick_access_entry(key)
            it = self._item(title, icon, loc, kind=kind)
            it.setData(0, QA_ROLE, key)
            if key in (QA_RECENT, QA_STAR):
                it.setData(0, LOC_ROLE + 10, tags.RECENT if key == QA_RECENT else tags.STAR)
        hidden = self.hidden_sections
        self._drive_sig = None
        self._drive_items = []
        if "drives" not in hidden:
            self._section(tr('Диски'))
            self._add_drives()
        if "phones" not in hidden:
            self._add_phones()
        if "network" not in hidden:
            self._add_network()
        from . import vaults
        vl = vaults.load()
        if "vaults" not in hidden and (vl or vaults.available()):
            self._section(tr('Сейфы'))
            for v in vl:
                opened = vaults.is_open(v)
                it = self._item(v["name"], icons.svg_icon("unlock" if opened else "lock", theme.accent),
                                vaults.mount_point(v) if opened else None, kind="vault",
                                tooltip=(tr('Отперт · нажмите ⏏, чтобы запереть') if opened
                                         else tr('Заперт · нажмите, чтобы отпереть паролем')))
                it.setData(0, LOC_ROLE + 13, v["name"])
                it.setData(0, EJECT_ROLE, opened)
                if not opened:
                    it.setForeground(0, QColor(theme.c["muted"]))
            if vaults.available():
                self._item(tr('Новый сейф…'), icons.svg_icon("plus"), None, kind="vault-add")
        for tid, label, color in (() if "tags" in hidden else tags.TAG_COLORS):
            if tid == tags.TAG_COLORS[0][0]:
                self._section(tr('Метки'))
            pm = QPixmap(20, 20)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawEllipse(5, 5, 10, 10)
            p.end()
            it = self._item(label, QIcon(pm), None, kind="tag")
            it.setData(0, LOC_ROLE + 10, tid)
        if self.saved_searches and "saved" not in hidden:
            self._section(tr('Сохранённые поиски'))
            for spec in self.saved_searches:
                it = self._item(spec.get("name") or tr('Поиск'), icons.svg_icon("search", theme.accent), None,
                                kind="saved", tooltip=f"{spec.get('query', '')} — {spec.get('root', '')}")
                it.setData(0, LOC_ROLE + 12, spec)
        if cur:
            self.select_location(cur)
        elif self._cur_tag:
            self.select_location(None, tag=self._cur_tag)

    def _signature(self, vols, parts):
        return ([(v["root"], v["free"] // (1 << 24)) for v in vols], [p["path"] for p in parts])

    def _add_drives(self):
        from .pages import unmounted_partitions
        vols = real_volumes()
        parts = unmounted_partitions()
        self._drive_sig = self._signature(vols, parts)
        insert_at = None
        for i in range(self.tree.topLevelItemCount()):
            if self.tree.topLevelItem(i).data(0, KIND_ROLE) == "section" and \
                    self.tree.topLevelItem(i).text(0) == tr('Диски'):
                insert_at = i + 1
        for v in vols:
            used = v["total"] - v["free"]
            frac = used / v["total"] if v["total"] else 0
            from .driveicons import drive_icon
            icon = drive_icon(v["kind"], accent=theme.accent, system=v["kind"] == "system")
            it = QTreeWidgetItem([v["name"]])
            it.setIcon(0, icon)
            it.setData(0, LOC_ROLE, v["root"])
            it.setData(0, KIND_ROLE, "drive-removable" if v["removable"] else "drive")
            it.setData(0, DEV_ROLE, v["device"])
            it.setData(0, EJECT_ROLE, bool(v.get("can_unmount")))
            from .diskimages import READONLY_FS
            if (v.get("fs") or "").lower() in READONLY_FS:
                # образ или диск только для чтения «заполнен» всегда — красная полоса тут лишь пугает
                it.setData(0, USAGE_ROLE, (None, tr('Только чтение · {0}').format(human_size(v['total']))))
            else:
                it.setData(0, USAGE_ROLE, (frac, tr('{0} свободно из {1}').format(human_size(v['free']), human_size(v['total']))))
            from .utils import drive_kind_name
            from .usbwriter import usb_speed
            _mb, _un = usb_speed(v["device"]) if str(v.get("device", "")).startswith("/dev/") else (0, "")
            it.setToolTip(0, f"{drive_kind_name(v['kind'])}" + (f" · {_un}" if _mb else "") +
                          f"\n{v['root']} · {v['fs']} · {v['device']}")
            if insert_at is not None:
                self.tree.insertTopLevelItem(insert_at, it)
                insert_at += 1
            else:
                self.tree.addTopLevelItem(it)
            self._drive_items.append(it)
        for part in parts:
            it = QTreeWidgetItem([part["name"]])
            from .driveicons import drive_icon
            icon = drive_icon(part.get("kind", "hdd"), accent=theme.accent, faded=True)
            it.setIcon(0, icon)
            it.setData(0, KIND_ROLE, "unmounted")
            it.setData(0, DEV_ROLE, part["path"])
            from .diskimages import fs_label
            it.setData(0, USAGE_ROLE, (None, tr('Не подключён · {0} · {1}').format(part['size_text'],
                                                                                  fs_label(part['fstype']))))
            if part.get("encrypted"):
                it.setText(0, "🔒 " + part["name"])
                it.setToolTip(0, tr('{0} · зашифрован — нажмите и введите пароль').format(part['path']))
            else:
                it.setToolTip(0, tr('{0} · нажмите, чтобы подключить').format(part['path']))
            from .usbwriter import usb_speed
            _mb, _un = usb_speed(part["path"])
            if _mb:
                it.setToolTip(0, _un + "\n" + it.toolTip(0))
            if insert_at is not None:
                self.tree.insertTopLevelItem(insert_at, it)
                insert_at += 1
            else:
                self.tree.addTopLevelItem(it)
            self._drive_items.append(it)

    def _add_phones(self):
        from . import phones
        devs = phones.devices()
        if not devs:
            return
        self._section(tr('Телефоны'))
        for dev in devs:
            via = tr('по кабелю') if dev["kind"] == "usb" else tr('по Wi-Fi')
            it = self._item(dev["name"], icons.svg_icon("usb", theme.accent), dev.get("path"), kind="phone",
                            tooltip=f"{dev['name']} — {via}")
            it.setData(0, LOC_ROLE + 14, dev)

    def _add_network(self):
        from . import netmounts
        self._section(tr('Сеть'))
        self._item(tr('Обзор сети'), icons.svg_icon("network", theme.accent), NETWORK_LOCATION, kind="place")
        for place in netmounts.load_places():
            mounted = netmounts.is_mounted(place)
            it = self._item(place["name"], netmounts.service_icon(place["service"], 22), place["mount"], kind="net",
                            tooltip=place["mount"] if mounted else tr('Не подключён · нажмите, чтобы подключить'))
            it.setData(0, DEV_ROLE, place["remote"])
            it.setData(0, EJECT_ROLE, mounted)
            if not mounted:
                it.setForeground(0, QColor(theme.c["muted"]))
        from .netbrowse import host_icon
        pinned = netmounts.load_hosts()
        pinned_keys = {h["host"].lower().rstrip(".") for h in pinned}
        from .nasmonitor import is_available
        for h in pinned:
            mounts = netmounts.host_mounts(h["host"])
            sub = (tr('Подключено папок: {0}').format(len(mounts)) if mounts else tr('Не подключён'))
            if h.get("remember") and not mounts:
                sub += " · " + tr('щелчок — подключить запомненные папки')
            avail = is_available(h["host"])
            if avail is False:
                sub = "⚠ " + tr('Недоступен: NAS выключен или нет сети. Папки подключатся сами, когда он появится.')
            it = self._item(h["name"], QIcon(host_icon(h.get("kind") or "nas", 22)), None, kind="nethost",
                            tooltip=f"{h['host']} · {h.get('ip') or ''}\n{sub}")
            if avail is False:
                it.setForeground(0, QColor(theme.c["muted"]))
            it.setData(0, LOC_ROLE + 11, h)
            it.setData(0, EJECT_ROLE, bool(mounts))
            for e in mounts:  # подключённые папки — сразу под своим NAS
                if e["kind"] == "smb-server":
                    continue
                c = self._item(e["share"] or e["label"], icons.svg_icon("folder", theme.accent),
                               e["path"], kind="gvfs", tooltip=e.get("uri") or e["path"])
                c.setData(0, LOC_ROLE + 11, e)
                c.setData(0, EJECT_ROLE, True)
                c.setData(0, LOC_ROLE + 12, True)   # вложенный пункт
        for g in netmounts.gvfs_mounts():
            if g["host"].lower().rstrip(".") in pinned_keys or g["kind"] == "smb-server":
                continue  # папки закреплённого NAS показываются внутри него
            it = self._item(g["label"], icons.svg_icon("server", theme.accent),
                            g["path"], kind="gvfs")
            it.setData(0, LOC_ROLE + 11, g)
            it.setData(0, EJECT_ROLE, True)
        self._item(tr('Подключить сетевой диск…'), icons.svg_icon("plus"), None, kind="net-add")

    def update_trash_icon(self):
        """Значок корзины меняется «пустая ↔ полная» без перестройки всей панели."""
        from .utils import trash_icon_name
        name = trash_icon_name()
        if name == getattr(self, "_trash_icon", None):
            return
        self._trash_icon = name
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            if it.data(0, KIND_ROLE) == "trash":
                it.setIcon(0, icons.theme_icon(name, "user-trash", fallback=icons.svg_icon("trash", theme.accent)))

    def refresh_drives(self):
        self.update_trash_icon()
        if "drives" in self.hidden_sections:
            return
        from .pages import unmounted_partitions
        sig = self._signature(real_volumes(), unmounted_partitions())
        if sig != self._drive_sig:
            for it in self._drive_items:
                idx = self.tree.indexOfTopLevelItem(it)
                if idx >= 0:
                    self.tree.takeTopLevelItem(idx)
            self._drive_items = []
            self._add_drives()

    def select_location(self, loc, tag=None):
        """Подсветить пункт текущего места: папку, «Недавние», «Избранное» или метку."""
        self._cur_tag = tag
        self.tree.blockSignals(True)
        self.tree.clearSelection()
        best = None
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            if tag:
                if it.data(0, KIND_ROLE) == "tag" and it.data(0, LOC_ROLE + 10) == tag:
                    best = it
                    break
            elif loc and it.data(0, LOC_ROLE) == loc:
                best = it
                break
        if best:
            self.tree.setCurrentItem(best)
        else:
            self.tree.setCurrentItem(None)
        self.tree.blockSignals(False)

    def _clicked(self, it, _col):
        kind = it.data(0, KIND_ROLE)
        if kind == "net-add":
            self.netAddRequested.emit()
            return
        if kind == "vault-add":
            self.vaultAddRequested.emit()
            return
        if kind == "vault":
            self.vaultActivated.emit(it.data(0, LOC_ROLE + 13))
            return
        if kind == "phone":
            self.phoneActivated.emit(it.data(0, LOC_ROLE + 14))
            return
        if kind == "nethost":
            self.netHostRequested.emit(it.data(0, LOC_ROLE + 11))
            return
        if kind == "net" and not it.data(0, EJECT_ROLE):
            self.netMountRequested.emit(it.data(0, DEV_ROLE))
            return
        if kind == "tag":
            self.tagActivated.emit(it.data(0, LOC_ROLE + 10))
        elif kind == "saved":
            self.savedSearchActivated.emit(it.data(0, LOC_ROLE + 12))
        elif kind == "unmounted":
            self.mountRequested.emit(it.data(0, DEV_ROLE))
        elif it.data(0, LOC_ROLE):
            self.locationActivated.emit(it.data(0, LOC_ROLE))

    def eventFilter(self, obj, e):
        from PySide6.QtCore import QEvent
        if e.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease) and e.button() == Qt.LeftButton:
            pos = e.position().toPoint()
            it = self.tree.itemAt(pos)
            if it is not None and it.data(0, EJECT_ROLE):
                r = self.tree.visualItemRect(it)
                if pos.x() >= r.right() - 34:
                    if e.type() == QEvent.MouseButtonRelease:
                        if it.data(0, KIND_ROLE) == "net":
                            self.netUnmountRequested.emit(it.data(0, DEV_ROLE))
                        elif it.data(0, KIND_ROLE) == "nethost":
                            self.netHostUnmountRequested.emit(it.data(0, LOC_ROLE + 11))
                        elif it.data(0, KIND_ROLE) == "gvfs":
                            self.gvfsUnmountRequested.emit(it.data(0, LOC_ROLE + 11))
                        elif it.data(0, KIND_ROLE) == "vault":
                            self.vaultLockRequested.emit(it.data(0, LOC_ROLE + 13))
                        else:
                            self.unmountRequested.emit(it.data(0, LOC_ROLE), it.data(0, DEV_ROLE) or "",
                                                       it.data(0, KIND_ROLE) == "drive-removable")
                    return True
        if e.type() == QEvent.MouseButtonRelease and e.button() == Qt.MiddleButton:
            it = self.tree.itemAt(e.position().toPoint())
            if it and it.data(0, LOC_ROLE):
                self.newTabRequested.emit(it.data(0, LOC_ROLE))
                return True
        return super().eventFilter(obj, e)

    def add_bookmarks(self, paths):
        changed = False
        for p in paths:
            p = os.path.normpath(p)
            if p not in self.bookmarks:
                self.bookmarks.append(p)
                changed = True
        if changed:
            self.rebuild()
            self.bookmarksChanged.emit(self.bookmarks)

    def reset_quick_access(self):
        self.bookmarks = default_quick_access()
        self.rebuild()
        self.bookmarksChanged.emit(self.bookmarks)

    def remove_bookmark(self, p):
        if p in self.bookmarks:
            self.bookmarks.remove(p)
            self.rebuild()
            self.bookmarksChanged.emit(self.bookmarks)

    dual = False

    def _open_in_pane(self, it, index):
        self.paneRequested.emit(index)
        self._clicked(it, 0)

    def _menu(self, pos):
        it = self.tree.itemAt(pos)
        if not it:
            return
        kind = it.data(0, KIND_ROLE)
        loc = it.data(0, LOC_ROLE)
        m = Menu(self)
        if kind == "section":
            key = it.data(0, QA_ROLE)
            if key and key != "quick":
                m.addAction(icons.svg_icon("close"), tr('Скрыть раздел «{0}»').format(it.text(0)),
                            lambda: self._hide_section(key))
            m.addAction(icons.svg_icon("settings"), tr('Настроить боковую панель…'), self._configure)
            m.exec(self.tree.viewport().mapToGlobal(pos))
            return
        if self.dual and kind not in ("net-add", "tag", "saved", "vault", "vault-add", "phone") and (loc or kind in ("net", "unmounted", "nethost", "gvfs")):
            # в режиме двух панелей можно сразу выбрать, где открыть: например, Яндекс слева, MEGA справа
            m.addAction(icons.svg_icon("dual"), tr('Открыть в левой панели'), lambda: self._open_in_pane(it, 0))
            m.addAction(icons.svg_icon("dual"), tr('Открыть в правой панели'), lambda: self._open_in_pane(it, 1))
            m.addSeparator()
        if kind == "phone":
            dev = it.data(0, LOC_ROLE + 14)
            win = self.window()
            m.addAction(icons.svg_icon("open"), tr('Открыть'), lambda: self.phoneActivated.emit(dev))
            if hasattr(win, "import_photos_from"):
                m.addAction(icons.svg_icon("image"), tr('Импортировать фото и видео…'),
                            lambda: win.import_photos_from(dev))
            m.exec(self.tree.viewport().mapToGlobal(pos))
            return
        if kind == "net":
            remote = it.data(0, DEV_ROLE)
            if it.data(0, EJECT_ROLE):
                m.addAction(icons.svg_icon("eject"), tr('Отключить'), lambda: self.netUnmountRequested.emit(remote))
            else:
                m.addAction(icons.svg_icon("drive"), tr('Подключить и открыть'), lambda: self.netMountRequested.emit(remote))
            m.addAction(icons.svg_icon("trash"), tr('Удалить подключение'), lambda: self.netDeleteRequested.emit(remote))
            m.exec(self.tree.viewport().mapToGlobal(pos))
            return
        if kind == "net-add":
            return
        if kind == "vault":
            name = it.data(0, LOC_ROLE + 13)
            if it.data(0, EJECT_ROLE):
                m.addAction(icons.svg_icon("open"), tr('Открыть'), lambda: self.vaultActivated.emit(name))
                m.addAction(icons.svg_icon("lock"), tr('Запереть'), lambda: self.vaultLockRequested.emit(name))
            else:
                m.addAction(icons.svg_icon("unlock"), tr('Отпереть…'), lambda: self.vaultActivated.emit(name))
                m.addSeparator()
                m.addAction(icons.svg_icon("close"), tr('Убрать из списка (данные останутся)'),
                            lambda: self.vaultForgetRequested.emit(name))
            m.exec(self.tree.viewport().mapToGlobal(pos))
            return
        if kind == "vault-add":
            return
        if kind == "saved":
            spec = it.data(0, LOC_ROLE + 12)
            m.addAction(icons.svg_icon("search"), tr('Открыть'), lambda: self.savedSearchActivated.emit(spec))
            m.addAction(icons.svg_icon("close"), tr('Удалить сохранённый поиск'),
                        lambda: self.savedSearchRemoved.emit(spec.get("name", "")))
            m.exec(self.tree.viewport().mapToGlobal(pos))
            return
        if kind == "nethost":
            h = it.data(0, LOC_ROLE + 11)
            m.addAction(icons.svg_icon("open"), tr('Открыть'), lambda: self.netHostRequested.emit(h))
            if it.data(0, EJECT_ROLE):
                m.addAction(icons.svg_icon("eject"), tr('Отключить все папки'), lambda: self.netHostUnmountRequested.emit(h))
            m.addSeparator()
            m.addAction(icons.svg_icon("close"), tr('Убрать из боковой панели'), lambda: self.netHostUnpinRequested.emit(h))
            m.exec(self.tree.viewport().mapToGlobal(pos))
            return
        if kind == "gvfs":
            g = it.data(0, LOC_ROLE + 11)
            m.addAction(icons.svg_icon("open"), tr('Открыть'), lambda: self.locationActivated.emit(g["path"]))
            m.addAction(icons.svg_icon("plus"), tr('Открыть в новой вкладке'), lambda: self.newTabRequested.emit(g["path"]))
            if g["path"] in self.bookmarks:
                m.addAction(icons.svg_icon("star"), tr('Убрать из быстрого доступа'), lambda: self.remove_bookmark(g["path"]))
            else:
                m.addAction(icons.svg_icon("star"), tr('Закрепить в быстром доступе'), lambda: self.add_bookmarks([g["path"]]))
            m.addAction(icons.svg_icon("eject"), tr('Отключить'), lambda: self.gvfsUnmountRequested.emit(g))
            m.exec(self.tree.viewport().mapToGlobal(pos))
            return
        if kind == "unmounted":
            dev = it.data(0, DEV_ROLE)
            m.addAction(icons.svg_icon("drive"), tr('Подключить и открыть'), lambda: self.mountRequested.emit(dev))
        if loc:
            m.addAction(icons.svg_icon("open"), tr('Открыть'), lambda: self.locationActivated.emit(loc))
            m.addAction(icons.svg_icon("plus"), tr('Открыть в новой вкладке'), lambda: self.newTabRequested.emit(loc))
        qa = it.data(0, QA_ROLE)
        if qa in self.bookmarks:
            m.addSeparator()
            m.addAction(icons.svg_icon("close"), tr('Убрать из быстрого доступа'), lambda: self.remove_bookmark(qa))
            idx = self.bookmarks.index(qa)
            if idx > 0:
                m.addAction(tr('Переместить выше'), lambda: self._move_bm(idx, -1))
            if idx < len(self.bookmarks) - 1:
                m.addAction(tr('Переместить ниже'), lambda: self._move_bm(idx, 1))
            m.addSeparator()
            m.addAction(icons.svg_icon("settings"), tr('Настроить быстрый доступ…'), self._configure)
        if it.data(0, EJECT_ROLE):
            m.addSeparator()
            dev = it.data(0, DEV_ROLE) or ""
            m.addAction(icons.svg_icon("eject"), tr('Отключить'), lambda: self.unmountRequested.emit(loc, dev, False))
            if kind == "drive-removable":
                m.addAction(icons.svg_icon("usb"), tr('Безопасно извлечь'),
                            lambda: self.unmountRequested.emit(loc, dev, True))
        if kind in ("drive", "drive-removable"):
            m.addAction(icons.svg_icon("pie"), tr('Анализ занятого места'),
                        lambda: self.window().open_analyzer(loc))
        if kind in ("drive-removable", "unmounted") and it.data(0, DEV_ROLE):
            from . import usbwriter
            usbwriter.stick_menu(m, it.data(0, DEV_ROLE), self)
        if kind == "trash":
            m.addSeparator()
            m.addAction(icons.svg_icon("trash"), tr('Очистить корзину'), lambda: self.window().empty_trash())
        if not m.isEmpty():
            m.exec(self.tree.viewport().mapToGlobal(pos))

    def _configure(self):
        win = self.window()
        if hasattr(win, "open_settings"):
            win.open_settings(page="sidebar")

    def _hide_section(self, key):
        win = self.window()
        if hasattr(win, "set_sidebar_sections"):
            win.set_sidebar_sections(set(self.hidden_sections) | {key})

    def _move_bm(self, idx, d):
        b = self.bookmarks
        b[idx], b[idx + d] = b[idx + d], b[idx]
        self.rebuild()
        self.bookmarksChanged.emit(self.bookmarks)

    def eject(self, root):
        win = self.window()
        if hasattr(win, "leave_location"):
            win.leave_location(root)
        try:
            r = subprocess.run(["gio", "mount", "-e", root], capture_output=True, text=True, timeout=20)
            if r.returncode != 0:
                r = subprocess.run(["udisksctl", "unmount", "-p", root], capture_output=True, text=True, timeout=20)
            msg = tr('Устройство можно извлечь') if r.returncode == 0 else (r.stderr.strip() or tr('Не удалось извлечь'))
        except Exception as ex:
            msg = str(ex)
        if hasattr(win, "toast"):
            win.toast(msg)
        QTimer.singleShot(500, self.refresh_drives)


def usage_color(frac):
    """Цвет заполненности диска, как в Проводнике: синий — нормально, оранжевый — >75%, красный — >90%.
    Акцент темы не используем: оранжевый акцент Ubuntu путался бы с предупреждением."""
    if frac >= 0.9:
        return "#e01b24"
    if frac >= 0.75:
        return "#f5a524"
    return "#3584e4"


class UsageBar(QWidget):
    """Наглядная полоса занятости диска (рисуется сама, не зависит от стиля Qt)."""

    def __init__(self, frac=0.0, height=8, parent=None):
        super().__init__(parent)
        self.frac = frac
        self.setFixedHeight(height)
        self.setMinimumWidth(60)

    def set_fraction(self, frac):
        self.frac = max(0.0, min(1.0, frac))
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        rad = r.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.c["bar_bg"]))
        p.drawRoundedRect(r, rad, rad)
        if self.frac > 0:
            fr = QRectF(r)
            fr.setWidth(max(r.height(), r.width() * self.frac))
            p.setBrush(QColor(usage_color(self.frac)))
            p.drawRoundedRect(fr, rad, rad)
        p.end()


class DiskStatus(QWidget):
    """Свободное место текущего диска в строке состояния."""

    def __init__(self, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QLabel
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(8)
        self.label = QLabel()
        self.bar = UsageBar(0, 8)
        self.bar.setFixedWidth(130)
        self.pct = QLabel()
        lay.addWidget(self.label)
        lay.addWidget(self.bar)
        lay.addWidget(self.pct)

    _net_cache = {}

    def update_for(self, path):
        from .utils import volume_for, is_slow_path, mount_of, run_async
        self._path = path
        if not path or is_special(path):
            self.hide()
            return
        if is_slow_path(path):
            # облако/NAS: место узнаём в фоне (rclone спрашивает его у сервиса) и запоминаем на минуту
            import time as _t
            root = mount_of(path)[0]
            hit = self._net_cache.get(root)
            if hit and _t.monotonic() - hit[0] < 60:
                self._show(hit[1])
            else:
                self.hide()
                run_async(lambda: volume_for(root), lambda v, r=root, p=path: self._net_done(r, p, v))
            return
        if not os.path.exists(path):
            self.hide()
            return
        self._show(volume_for(path))

    def _net_done(self, root, path, v):
        import time as _t
        self._net_cache[root] = (_t.monotonic(), v)
        if getattr(self, "_path", None) == path:
            self._show(v)

    def _show(self, v):
        if not v or not v["total"]:
            self.hide()
            return
        from .diskimages import READONLY_FS
        if (v.get("fs") or "").lower() in READONLY_FS:
            self.bar.hide()
            self.pct.hide()
            self.label.setText(tr('Только чтение · {0}').format(human_size(v['total'])))
            self.setToolTip(v.get("root", ""))
            self.show()
            return
        self.bar.show()
        self.pct.show()
        used = v["total"] - v["free"]
        frac = used / v["total"]
        self.bar.set_fraction(frac)
        self.label.setText(tr('Свободно {0} из {1}').format(human_size(v['free']), human_size(v['total'])))
        self.pct.setText(tr('занято {0}%').format(int(round(frac * 100))))
        self.pct.setStyleSheet(f"color: {usage_color(frac)}; font-weight: 500;")
        self.setToolTip(tr('Диск {0}: занято {1:.0f}%').format(v['root'], frac * 100))
        self.show()
