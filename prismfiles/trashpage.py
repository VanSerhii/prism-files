# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Корзина как отдельная страница: откуда удалён файл, когда, поиск, «Восстановить», «Восстановить в…»,
«Удалить навсегда» и автоочистка старых файлов. Показывает и корзины других дисков (.Trash-UID)."""
import os
import time
from datetime import datetime

from PySide6.QtCore import Qt, Signal, QPoint, QEvent, QSize
from PySide6.QtGui import QStandardItemModel, QColor, QBrush
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QFrame,
                               QAbstractItemView, QHeaderView, QCheckBox, QSizePolicy, QFileDialog)

from . import icons, fileops
from .i18n import tr
from .theme import theme
from .utils import human_size, items_text, trash_files_dir, display_name

AUTOCLEAN_DAYS = 30


def trash_dirs():
    """Папки files всех корзин: домашней и на других дисках (стандарт freedesktop)."""
    out = [trash_files_dir()]
    try:
        from .utils import real_volumes
        uid = os.getuid()
        for v in real_volumes():
            for name in (f".Trash-{uid}", os.path.join(".Trash", str(uid))):
                d = os.path.join(v["root"], name, "files")
                if os.path.isdir(d) and d not in out:
                    out.append(d)
    except Exception:  # noqa: BLE001
        pass
    return out


def _parse_date(s):
    if not s:
        return 0
    try:
        return datetime.strptime(s.strip()[:19], "%Y-%m-%d %H:%M:%S").timestamp()
    except ValueError:
        return 0


def _size(p):
    try:
        if os.path.isdir(p) and not os.path.islink(p):
            total = 0
            for root, _dirs, files in os.walk(p):
                for f in files:
                    try:
                        total += os.lstat(os.path.join(root, f)).st_size
                    except OSError:
                        pass
            return total
        return os.lstat(p).st_size
    except OSError:
        return 0


def entries():
    """[(путь в корзине, исходный путь, время удаления, размер, папка?)]"""
    out = []
    for d in trash_dirs():
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            p = os.path.join(d, n)
            orig, date, _info = fileops.trash_info(p)
            out.append((p, orig or "", _parse_date(date), _size(p), os.path.isdir(p)))
    return out


def autoclean(days=AUTOCLEAN_DAYS):
    """Удалить навсегда то, что лежит в корзине дольше days дней. Возвращает число удалённых."""
    import shutil
    limit = time.time() - days * 86400
    n = 0
    for p, _orig, ts, _size_, is_dir in entries():
        if ts and ts < limit:
            _o, _d, info = fileops.trash_info(p)
            try:
                if is_dir and not os.path.islink(p):
                    shutil.rmtree(p, onerror=fileops._force_rm)
                else:
                    os.remove(p)
                if os.path.exists(info):
                    os.remove(info)
                n += 1
            except OSError:
                pass
    return n


class TrashPage(QWidget):
    openRequested = Signal(list)
    contextMenuRequested = Signal(QPoint, list)
    selectionChanged = Signal()
    focused = Signal()
    kind = "trash"
    swappable = True          # открывается на месте текущей вкладки, «Назад» вернёт к папке
    prev_page = None
    tag = None

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        from .pages import FileTreeView, SortItem, file_icon
        self._file_icon = file_icon
        self._SortItem = SortItem
        self.settings = settings
        self.location = trash_files_dir()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        head = QFrame()
        head.setObjectName("InfoBar")
        head.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(12, 6, 10, 6)
        hl.setSpacing(8)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr('Найти в корзине: имя или папка, откуда удалено…'))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)
        hl.addWidget(self.filter, 1)
        self.restore_btn = QPushButton(icons.svg_icon("restore"), tr('Восстановить'))
        self.restore_btn.clicked.connect(lambda: self._win_call("restore", self.selected_paths()))
        self.restore_to_btn = QPushButton(tr('Восстановить в…'))
        self.restore_to_btn.clicked.connect(lambda: restore_to(self, self.selected_paths()))
        self.delete_btn = QPushButton(icons.svg_icon("trash"), tr('Удалить навсегда'))
        self.delete_btn.clicked.connect(lambda: self._win_call("delete_selected", self.selected_paths()))
        self.empty_btn = QPushButton(tr('Очистить корзину'))
        self.empty_btn.clicked.connect(lambda: self._win_call("empty_trash"))
        for b in (self.restore_btn, self.restore_to_btn, self.delete_btn, self.empty_btn):
            hl.addWidget(b)
        lay.addWidget(head)

        sub = QHBoxLayout()
        sub.setContentsMargins(14, 6, 14, 6)
        self.status = QLabel()
        self.status.setObjectName("Muted")
        sub.addWidget(self.status, 1)
        self.auto = QCheckBox(tr('Удалять навсегда то, что лежит в корзине дольше {0} дней').format(AUTOCLEAN_DAYS))
        self.auto.setChecked(bool(settings.get("trash_autoclean")))
        self.auto.toggled.connect(self._auto_toggled)
        sub.addWidget(self.auto)
        lay.addLayout(sub)

        self.model = QStandardItemModel(0, 4, self)
        self.model.setHorizontalHeaderLabels([tr('Имя'), tr('Откуда удалено'), tr('Удалено'), tr('Размер')])
        self.view = FileTreeView()
        self.view.setModel(self.model)
        self.view.setRootIsDecorated(False)
        self.view.setSortingEnabled(True)
        self.view.setUniformRowHeights(True)
        self.view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.setIconSize(QSize(22, 22))
        self.view.header().setSectionResizeMode(0, QHeaderView.Interactive)
        self.view.header().setSectionResizeMode(1, QHeaderView.Stretch)
        self.view.setColumnWidth(0, 300)
        self.view.customContextMenuRequested.connect(self._context)
        self.view.selectionModel().selectionChanged.connect(lambda *_: (self._update_buttons(),
                                                                       self.selectionChanged.emit()))
        self.view.activated.connect(lambda _i: self.openRequested.emit(self.selected_paths()))
        self.view.installEventFilter(self)
        self.view.viewport().installEventFilter(self)
        lay.addWidget(self.view, 1)

        self.empty = QLabel()
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setObjectName("EmptyHint")
        self.empty.setText(tr('Корзина пуста'))
        self.empty.hide()
        lay.addWidget(self.empty, 1)
        self.refresh()

    # ------------------------------------------------------------ данные
    def refresh(self):
        from .utils import run_async
        self.status.setText(tr('Читаю корзину…'))
        run_async(entries, self._fill)

    def _fill(self, rows):
        if rows is None:
            rows = []
        S = self._SortItem
        self.model.removeRows(0, self.model.rowCount())
        total = 0
        home = os.path.expanduser("~")
        for p, orig, ts, size, is_dir in rows:
            name = S(self._file_icon(p), os.path.basename(orig) if orig else os.path.basename(p))
            name.setData(p, Qt.UserRole + 1)
            folder = os.path.dirname(orig) if orig else tr('неизвестно')
            shown = "~" + folder[len(home):] if folder.startswith(home + os.sep) or folder == home else folder
            f = S(shown)
            f.setToolTip(orig or "")
            dt = S(time.strftime("%d.%m.%Y %H:%M", time.localtime(ts)) if ts else "—")
            dt.setData(ts, Qt.UserRole + 2)
            if ts and time.time() - ts > AUTOCLEAN_DAYS * 86400:
                dt.setForeground(QBrush(QColor(theme.c["muted"])))
            sz = S(human_size(size))
            sz.setData(size, Qt.UserRole + 2)
            sz.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            for it in (name, f, dt, sz):
                it.setEditable(False)
            self.model.appendRow([name, f, dt, sz])
            total += size
        self.view.sortByColumn(2, Qt.DescendingOrder)     # сначала недавно удалённые
        self._total = (len(rows), total)
        self._apply_filter(self.filter.text())
        self._update_buttons()

    def _apply_filter(self, text):
        t = text.strip().lower()
        shown = 0
        for r in range(self.model.rowCount()):
            hay = (self.model.item(r, 0).text() + " " + (self.model.item(r, 1).toolTip() or "")).lower()
            hide = bool(t) and t not in hay
            self.view.setRowHidden(r, self.view.rootIndex(), hide)
            shown += 0 if hide else 1
        n, total = getattr(self, "_total", (0, 0))
        self.empty.setVisible(n == 0)
        self.view.setVisible(n > 0)
        txt = tr('В корзине: {0} · {1}').format(items_text(n), human_size(total))
        if t:
            txt += " · " + tr('найдено: {0}').format(shown)
        self.status.setText(txt)

    def _update_buttons(self):
        has = bool(self.selected_paths())
        for b in (self.restore_btn, self.restore_to_btn, self.delete_btn):
            b.setEnabled(has)
        self.empty_btn.setEnabled(self.model.rowCount() > 0)

    def _auto_toggled(self, on):
        self.settings["trash_autoclean"] = bool(on)
        win = self.window()
        if hasattr(win, "save_cfg"):
            win.save_cfg()
        if on and hasattr(win, "toast"):
            from .utils import run_async
            run_async(lambda: autoclean(), lambda n: (win.toast(tr('Удалено старых файлов из корзины: {0}').format(n))
                                                      if n else None, self.refresh()))

    def _win_call(self, name, *args):
        win = self.window()
        if hasattr(win, name):
            getattr(win, name)(*args)
        from PySide6.QtCore import QTimer
        self.refresh()
        QTimer.singleShot(1500, self.refresh)     # удаление идёт в очереди операций — обновим ещё раз

    # ------------------------------------------------------------ интерфейс страницы
    def title(self):
        return tr('Корзина')

    def icon(self):
        return icons.svg_icon("trash")

    def selected_paths(self):
        return [i.data(Qt.UserRole + 1) for i in self.view.selectionModel().selectedRows(0)
                if i.data(Qt.UserRole + 1)]

    def item_count(self):
        return self.model.rowCount()

    def select_all(self):
        self.view.selectAll()

    def focus_view(self):
        self.view.setFocus()

    def stop(self):
        pass

    def _context(self, pos):
        if not self.view.indexAt(pos).isValid():
            self.view.clearSelection()
        self.contextMenuRequested.emit(self.view.viewport().mapToGlobal(pos), self.selected_paths())

    def eventFilter(self, obj, e):
        if e.type() in (QEvent.FocusIn, QEvent.MouseButtonPress):
            self.focused.emit()
        return super().eventFilter(obj, e)


def restore_to(parent, paths):
    """Восстановить в выбранную папку (а не туда, откуда удалено)."""
    import shutil
    from .utils import unique_name
    if not paths:
        return
    d = QFileDialog.getExistingDirectory(parent, tr('Восстановить в…'), os.path.expanduser("~"))
    if not d:
        return
    n, errs = 0, []
    for p in paths:
        orig, _date, info = fileops.trash_info(p)
        name = os.path.basename(orig) if orig else os.path.basename(p)
        try:
            shutil.move(p, os.path.join(d, unique_name(d, name)))
            if os.path.exists(info):
                os.remove(info)
            n += 1
        except OSError as e:
            errs.append(f"{name}: {e}")
    win = parent.window()
    if hasattr(win, "toast"):
        win.toast(tr('Восстановлено в «{0}»: {1}').format(display_name(d), items_text(n)))
    if errs:
        from . import csd
        csd.warning(parent, tr('Не удалось восстановить'), "\n".join(errs[:10]))
    if hasattr(parent, "refresh"):
        parent.refresh()
    if hasattr(win, "sidebar"):
        win.sidebar.update_trash_icon()
