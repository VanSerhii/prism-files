# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Просмотр папок: модель, представления (значки/таблица), вкладки и панели."""
import os
from .utils import drop_hint, drop_hint_hide

from PySide6.QtCore import (Qt, Signal, QSortFilterProxyModel, QDir, QModelIndex, QTimer, QSize,
                            QRect, QPoint, QEvent, QCollator, QFileInfo, QItemSelectionModel, QMimeData)
from PySide6.QtGui import QIcon, QColor, QPainter, QBrush, QPen, QKeySequence, QDrag, QCursor
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QStackedWidget, QTreeView,
                               QListView, QAbstractItemView, QStyledItemDelegate, QLineEdit,
                               QTabBar, QToolButton, QLabel, QHeaderView, QStyle, QFrame,
                               QPushButton, QSizePolicy)

try:
    from PySide6.QtGui import QFileSystemModel
except ImportError:  # старые сборки
    from PySide6.QtWidgets import QFileSystemModel

from . import icons, tags, thumbnails, foldercolors
from .theme import theme, Menu
from .utils import (COMPUTER_LOCATION, NETWORK_LOCATION, is_special, display_name, special_folder_icon, items_text, human_size,
                    folder_info_quick, trash_files_dir)
from .i18n import tr

FILEPATH_ROLE = Qt.UserRole + 1
HEADERS = [tr('Имя'), tr('Размер'), tr('Тип'), tr('Изменён')]


class FolderProxy(QSortFilterProxyModel):
    def __init__(self, source, parent=None):
        super().__init__(parent)
        self.setSourceModel(source)
        self.fs = source
        self.root_path = ""
        self.text = ""
        self.raw_text = ""
        self.thumbs = True
        self.icon_mode = True
        self.collator = QCollator()
        self.collator.setNumericMode(True)
        self.collator.setCaseSensitivity(Qt.CaseInsensitive)
        self.count_cache = {}
        self.icon_cache = {}
        # Пересортировка на каждый добавленный файл (их при копировании сотни в секунду) вызывала
        # наш Python-компаратор тысячи раз и подвешивала окно. Сортируем пачкой — раз в 300 мс.
        self.setDynamicSortFilter(False)
        self.setSortCaseSensitivity(Qt.CaseInsensitive)
        self._resort = QTimer(self)
        self._resort.setSingleShot(True)
        self._resort.setInterval(300)
        self._resort.timeout.connect(self._do_resort)
        self.fs.rowsInserted.connect(self._schedule_resort)
        self.fs.layoutChanged.connect(self._schedule_resort)
        thumbnails.loader().ready.connect(self._thumb_ready)
        tags.store().changed.connect(self._tags_changed)
        foldercolors.store().changed.connect(self._tags_changed)
        from . import notes
        notes.store().changed.connect(self._tags_changed)

    def _schedule_resort(self, *_):
        if not self._resort.isActive():   # не перезапускаем: при потоке файлов сортировка всё равно идёт
            self._resort.start()

    def _do_resort(self):
        col = self.sortColumn()
        if col >= 0:
            self.sort(col, self.sortOrder())

    def set_root(self, path):
        self.root_path = os.path.normpath(path)
        self.count_cache.clear()
        self.invalidateFilter()

    def set_text(self, text):
        self.raw_text = text
        self.text = text.lower()
        self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        if not self.text:
            return True
        if os.path.normpath(self.fs.filePath(parent)) != self.root_path:
            return True
        idx = self.fs.index(row, 0, parent)
        return self.text in self.fs.fileName(idx).lower()

    def lessThan(self, left, right):
        fs = self.fs
        ld, rd = fs.isDir(left), fs.isDir(right)
        if ld != rd:
            first = ld
            return first if self.sortOrder() == Qt.AscendingOrder else not first
        col = left.column()
        if col == 1:
            if ld:
                return self._count(fs.filePath(left)) < self._count(fs.filePath(right))
            return fs.size(left) < fs.size(right)
        if col == 3:
            return fs.lastModified(left) < fs.lastModified(right)
        if col == 2:
            a, b = fs.type(left), fs.type(right)
            if a != b:
                return self.collator.compare(a, b) < 0
        return self.collator.compare(fs.fileName(left), fs.fileName(right)) < 0

    def _count(self, path):
        if path not in self.count_cache:
            n = folder_info_quick(path)
            self.count_cache[path] = -1 if n is None else n
        return self.count_cache[path]

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole and 0 <= section < len(HEADERS):
            return HEADERS[section]
        return super().headerData(section, orientation, role)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        if role == Qt.DecorationRole and index.column() == 0:
            sidx = self.mapToSource(index)
            path = self.fs.filePath(sidx)
            if self.fs.isDir(sidx):
                name = special_folder_icon(path)
                base = QIcon.fromTheme(name) if name and QIcon.hasThemeIcon(name) else None
                color = foldercolors.store().color_for(path)
                if color:
                    if base is None:
                        base = self.fs.fileIcon(sidx)
                    return foldercolors.tint_icon(base, color)
                if base is not None:
                    return base
            else:
                if self.thumbs and self.icon_mode:
                    ic = self.icon_cache.get(path)
                    if ic is not None:
                        return ic
                    pm = thumbnails.loader().get(path)
                    if pm is not None:
                        ic = QIcon(pm)
                        self.icon_cache[path] = ic
                        return ic
                ic = self._type_icon(path)
                if ic is not None:
                    return ic
        if role == Qt.DisplayRole and index.column() == 1:
            sidx = self.mapToSource(index)
            if self.fs.isDir(sidx):
                n = self._count(self.fs.filePath(sidx))
                return items_text(n) if n >= 0 else "—"
            return human_size(self.fs.size(sidx))
        if role == Qt.TextAlignmentRole and index.column() == 1:
            return Qt.AlignRight | Qt.AlignVCenter
        if role == Qt.ToolTipRole and index.column() == 0:
            sidx = self.mapToSource(index)
            info = self.fs.fileInfo(sidx)
            from . import cloudstate
            cst = cloudstate.state(info.filePath())
            extra = ""
            if cst is not None and (cst[0] != "folder" or cst[1]):
                extra = "\n☁ " + (cloudstate.label(cst[0]) if cst[0] != "folder" else cloudstate.label("folder"))
                if cst[1]:
                    extra += " · " + tr('всегда хранится на этом компьютере')
            from . import notes
            note = notes.store().get(info.filePath())
            if note:
                extra += "\n✎ " + notes.short(note, 200)
            if info.isDir():
                n = self._count(info.filePath())
                return f"{info.fileName()}\n{items_text(n) if n >= 0 else tr('Нет доступа')}" + extra
            return (tr('{0}\nТип: {1}\nРазмер: {2}\nИзменён: {3}').format(info.fileName(), self.fs.type(sidx), human_size(info.size()), info.lastModified().toString('dd.MM.yyyy HH:mm'))) + extra
        res = super().data(index, role)
        if role == Qt.DecorationRole and index.column() == 0 and (res is None or (isinstance(res, QIcon) and res.isNull())):
            # в системе нет темы значков (минимальная установка): рисуем свои, чтобы файлы не были «голыми»
            is_dir = self.fs.isDir(self.mapToSource(index))
            key = "folder" if is_dir else "doc"
            ic = FolderProxy._fallback.get(key)
            if ic is None:
                from . import icons as _icons
                ic = FolderProxy._fallback[key] = _icons.svg_icon(key, theme.accent if is_dir else theme.c["muted"])
            return ic
        return res

    _fallback = {}

    _type_icons = {}

    def _type_icon(self, path):
        """Значок по типу файла из темы (по имени/расширению). Одинаковый везде: раньше значок
        брался в момент первого чтения папки, и у файла, который ещё копировался (пустого),
        он оставался «текстовым» или крошечным — в соседней панели тот же файл выглядел иначе."""
        name = os.path.basename(path)
        if "." not in name.lstrip("."):
            return None          # без расширения тип определяет системный механизм (исполняемые и т. п.)
        from .utils import _mime_db
        from PySide6.QtCore import QMimeDatabase
        mt = _mime_db.mimeTypeForFile(name, QMimeDatabase.MatchExtension)
        if mt.isDefault():
            return None
        key = mt.name()
        ic = FolderProxy._type_icons.get(key)
        if ic is None:
            ic = QIcon()
            for n in (mt.iconName(), mt.genericIconName(), "text-x-generic" if key.startswith("text/") else ""):
                if n and QIcon.hasThemeIcon(n):
                    ic = QIcon.fromTheme(n)
                    break
            FolderProxy._type_icons[key] = ic
        return ic if not ic.isNull() else None

    def _thumb_ready(self, path):
        if not os.path.dirname(path) == self.root_path:
            return
        sidx = self.fs.index(path)
        if sidx.isValid():
            idx = self.mapFromSource(sidx)
            if idx.isValid():
                self.dataChanged.emit(idx, idx, [Qt.DecorationRole])

    def _tags_changed(self):
        root = self.mapFromSource(self.fs.index(self.root_path))
        n = self.rowCount(root)
        if n:
            self.dataChanged.emit(self.index(0, 0, root), self.index(n - 1, 0, root))

    def clear_caches(self):
        self.count_cache.clear()
        self.icon_cache.clear()



def draw_name(painter, font, fm, text, rect, max_lines, color):
    """Имя файла под значком: перенос по словам (длинное слово — где угодно), не больше max_lines строк.
    Если не помещается, многоточие ставится посередине последней строки — видны конец имени
    и расширение («systemd-private-…-KduEaG», «Отчёт…2026.pdf»), как в Проводнике и Nautilus."""
    from PySide6.QtGui import QTextLayout, QTextOption
    from PySide6.QtCore import QRectF
    lay = QTextLayout(text, font)
    to = QTextOption(Qt.AlignHCenter)
    to.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
    lay.setTextOption(to)
    lay.beginLayout()
    lines = []
    while len(lines) < max_lines:
        ln = lay.createLine()
        if not ln.isValid():
            break
        ln.setLineWidth(rect.width())
        lines.append((ln.textStart(), ln.textLength()))
    lay.endLayout()
    lh = fm.height()
    painter.save()
    painter.setFont(font)
    painter.setPen(color)
    y = rect.top()
    for i, (start, length) in enumerate(lines):
        seg = text[start:start + length].strip()
        if i == len(lines) - 1 and start + length < len(text):
            seg = fm.elidedText(text[start:].strip(), Qt.ElideMiddle, int(rect.width()))
        painter.drawText(QRectF(rect.left(), y, rect.width(), lh), Qt.AlignHCenter | Qt.AlignTop, seg)
        y += lh
    painter.restore()

class ItemDelegate(QStyledItemDelegate):
    """Рисует цветные метки и выделяет имя без расширения при переименовании."""

    def __init__(self, view, icon_mode):
        super().__init__(view)
        self.view = view
        self.icon_mode = icon_mode
        self.cut_paths = set()
        self.editing = None

    def createEditor(self, parent, option, index):
        from PySide6.QtCore import QPersistentModelIndex
        ed = super().createEditor(parent, option, index)
        self.editing = QPersistentModelIndex(index)
        if self.icon_mode and isinstance(ed, QLineEdit):
            ed.setAlignment(Qt.AlignHCenter)
        return ed

    def destroyEditor(self, editor, index):
        self.editing = None
        super().destroyEditor(editor, index)

    def updateEditorGeometry(self, editor, option, index):
        if not self.icon_mode:
            return super().updateEditorGeometry(editor, option, index)
        # поле переименования — ровно на месте подписи, под значком, на всю ширину ячейки
        r = option.rect
        top = r.top() + 6 + option.decorationSize.height() + 3
        h = option.fontMetrics.height() + 10
        editor.setGeometry(r.left() + 1, top, r.width() - 2, h)

    def _is_editing(self, index):
        return self.editing is not None and self.editing.isValid() and \
            self.editing.row() == index.row() and self.editing.parent() == index.parent()

    def _paint_icon_item(self, painter, option, index):
        """Значок сверху и подпись до трёх строк (с переносом длинных слов), как в Windows/Deepin:
        стандартная отрисовка Qt обрезала имя до одной строки — «Снимки…»."""
        from PySide6.QtWidgets import QStyleOptionViewItem, QStyle, QApplication
        from PySide6.QtGui import QTextLayout, QTextOption
        from PySide6.QtCore import QRectF, QPointF
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text = str(opt.text)
        # копия, а не ссылка: поле опции ниже очищается, и ссылка опустела бы вместе с ним
        deco = index.data(Qt.DecorationRole)
        if isinstance(deco, QIcon):
            icon = QIcon(deco)
        elif deco is not None and hasattr(deco, "isNull") and not deco.isNull():
            icon = QIcon(deco)
        else:
            icon = QIcon(opt.icon)
        opt.text = ""
        opt.icon = QIcon()
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)   # фон, выделение, наведение
        r = option.rect
        isz = option.decorationSize
        top = r.top() + 6
        if not icon.isNull():
            dpr = painter.device().devicePixelRatioF() if painter.device() else 1.0
            try:
                pm = icon.pixmap(isz, dpr)
            except TypeError:
                pm = icon.pixmap(isz)
            if not pm.isNull():
                dpr = pm.devicePixelRatio() or 1.0
                w, h = pm.width() / dpr, pm.height() / dpr
                if max(w, h) < isz.width() * 0.6:
                    # у значка нашёлся только маленький растр — увеличиваем, чтобы он не был «точкой»
                    k = isz.width() * 0.75 / max(w, h)
                    pm = pm.scaled(int(pm.width() * k), int(pm.height() * k), Qt.KeepAspectRatio,
                                   Qt.SmoothTransformation)
                    pm.setDevicePixelRatio(dpr)
                    w, h = pm.width() / dpr, pm.height() / dpr
                painter.drawPixmap(QPointF(r.left() + (r.width() - w) / 2, top + (isz.height() - h)), pm)
        # подпись
        fm = option.fontMetrics
        lh = fm.height()
        tx = QRectF(r.left() + 4, top + isz.height() + 6, r.width() - 8, r.bottom() - (top + isz.height() + 6))
        max_lines = max(1, min(3, int(tx.height() // lh)))
        if self._is_editing(index):
            return  # подпись скрыта, пока открыто поле переименования — иначе текст двоится
        selected = bool(option.state & QStyle.State_Selected)
        col = option.palette.highlightedText().color() if selected and self._solid_selection() else \
            option.palette.text().color()
        draw_name(painter, option.font, fm, text, tx, max_lines, col)

    @staticmethod
    def _solid_selection():
        # в оформлении Mint выделение сплошное (белый текст), в Ubuntu — мягкое (обычный текст)
        return theme.skin == "mint"

    def _paint_main(self, painter, option, index):
        path = index.data(FILEPATH_ROLE)
        draw = self._paint_icon_item if (self.icon_mode and index.column() == 0) else super().paint
        if path in self.cut_paths:
            painter.save()
            painter.setOpacity(0.45)
            draw(painter, option, index)
            painter.restore()
        else:
            draw(painter, option, index)
        if index.column() != 0 or not path:
            return
        from . import cloudstate
        cst = cloudstate.state(path)
        if cst is not None:
            ds = option.decorationSize
            if self.icon_mode:
                ir = QRect(option.rect.center().x() - ds.width() // 2, option.rect.top() + 6, ds.width(), ds.height())
            else:
                ir = QRect(option.rect.left() + 4, option.rect.center().y() - ds.height() // 2, ds.width(), ds.height())
            cloudstate.paint_badge(painter, ir, cst)
        t = tags.store().tags_for(path)
        from . import notes
        has_note = notes.store().has(path)
        if not t and not has_note:
            return
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        r = 4 if not self.icon_mode else 5
        starred = tags.STAR in t
        colors = [QColor(tags.TAG_BY_ID[x][2]) for x in sorted(t) if x in tags.TAG_BY_ID and x != tags.STAR]
        if self.icon_mode:
            x = option.rect.right() - 10
            y = option.rect.top() + 10
            step = -r - 3
        else:
            text_w = option.fontMetrics.horizontalAdvance(index.data(Qt.DisplayRole) or "")
            x = option.rect.left() + option.decorationSize.width() + text_w + 22
            x = min(x, option.rect.right() - 8 - (len(colors) - 1) * (r + 3))
            y = option.rect.center().y()
            step = r + 3
        for i, col in enumerate(colors):
            painter.setPen(QPen(QColor(theme.c["base"]), 1.5))
            painter.setBrush(QBrush(col))
            painter.drawEllipse(QPoint(int(x + i * step), int(y)), r, r)
        if starred:      # звёздочка «Избранное» — рядом с цветными метками
            sx = x + len(colors) * step
            f = painter.font()
            f.setPixelSize(13 if self.icon_mode else 12)
            painter.setFont(f)
            painter.setPen(QColor("#e5a50a"))
            painter.drawText(QRect(int(sx) - 8, int(y) - 9, 16, 18), Qt.AlignCenter, "★")
        if has_note:     # заметка — маленький карандаш после меток
            nx = x + (len(colors) + (1 if starred else 0)) * step
            f = painter.font()
            f.setPixelSize(12)
            painter.setFont(f)
            painter.setPen(QColor(theme.c["muted"]))
            painter.drawText(QRect(int(nx) - 8, int(y) - 9, 16, 18), Qt.AlignCenter, "✎")
        painter.restore()

    # ---- быстрые действия при наведении (как в Проводнике Windows 11) ----
    hover_actions = True
    QUICK = (("star", 'В избранное'), ("send", 'Отправить'), ("menu", 'Ещё действия'))

    def paint(self, painter, option, index):
        self._paint_main(painter, option, index)
        if self._quick_enabled(option, index):
            self._paint_quick(painter, option, index)

    def _quick_enabled(self, option, index):
        return (self.hover_actions and self.icon_mode and index.column() == 0
                and bool(option.state & QStyle.State_MouseOver) and not self._is_editing(index)
                and option.rect.width() >= 96 and bool(index.data(FILEPATH_ROLE)))

    @staticmethod
    def _quick_rects(rect):
        s, gap = 24, 4
        return [(key, QRect(rect.left() + 6 + i * (s + gap), rect.top() + 6, s, s))
                for i, (key, _t) in enumerate(ItemDelegate.QUICK)]

    def _paint_quick(self, painter, option, index):
        path = index.data(FILEPATH_ROLE)
        starred = tags.STAR in tags.store().tags_for(path)
        try:
            mouse = self.view.viewport().mapFromGlobal(QCursor.pos())
        except Exception:  # noqa: BLE001
            mouse = QPoint(-1, -1)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        for key, r in self._quick_rects(option.rect):
            if key == "send" and os.path.isdir(path):
                continue                           # папку не отправишь письмом — кнопку не показываем
            over = r.contains(mouse)
            bg = QColor(theme.c["base"])
            bg.setAlpha(250 if over else 225)
            painter.setPen(QPen(QColor(theme.accent) if over else QColor(theme.c["border"]), 1))
            painter.setBrush(bg)
            painter.drawEllipse(r.adjusted(0, 0, -1, -1))
            if key == "star":
                f = painter.font()
                f.setPixelSize(15)
                painter.setFont(f)
                painter.setPen(QColor("#e5a50a") if starred else QColor(theme.c["muted"]))
                painter.drawText(r, Qt.AlignCenter, "★" if starred else "☆")
            else:
                from . import icons as _icons
                _icons.svg_icon(key, theme.accent if over else theme.c["text"]).paint(painter, r.adjusted(5, 5, -5, -5))
        painter.restore()

    def _quick_hit(self, option, index, pos, rect=None):
        if rect is None:
            if not self._quick_enabled(option, index):
                return None
            rect = option.rect
        elif not (self.hover_actions and self.icon_mode and index.column() == 0 and rect.width() >= 96
                  and not self._is_editing(index)):
            return None
        path = index.data(FILEPATH_ROLE)
        if not path:
            return None
        for key, r in self._quick_rects(rect):
            if key == "send" and os.path.isdir(path):
                continue
            if r.contains(pos):
                return key
        return None

    def helpEvent(self, event, view, option, index):
        key = self._quick_hit(option, index, event.pos()) if index.isValid() else None
        if key:
            from PySide6.QtWidgets import QToolTip
            path = index.data(FILEPATH_ROLE)
            text = dict(self.QUICK)[key]
            if key == "star" and tags.STAR in tags.store().tags_for(path):
                text = 'Убрать из избранного'
            QToolTip.showText(event.globalPos(), tr(text), view)
            return True
        return super().helpEvent(event, view, option, index)

    def _quick_action(self, key, index, pos):
        path = index.data(FILEPATH_ROLE)
        view = self.view
        if key == "star":
            on = tags.STAR not in tags.store().tags_for(path)
            tags.store().set_tag([path], tags.STAR, on)
            win = view.window()
            if hasattr(win, "toast"):
                win.toast(tr('Добавлено в избранное') if on else tr('Убрано из избранного'))
            return
        sm = view.selectionModel()
        if sm is not None and not sm.isSelected(index):
            from PySide6.QtCore import QItemSelectionModel
            sm.select(index, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
            sm.setCurrentIndex(index, QItemSelectionModel.NoUpdate)
        if key == "menu":
            page = view.parent()
            while page is not None and getattr(page, "kind", None) is None:
                page = page.parent()
            win = view.window()
            gpos = view.viewport().mapToGlobal(pos)
            if hasattr(win, "quick_menu") and page is not None:
                win.quick_menu(page, gpos, page.selected_paths() or [path])
            else:
                view.customContextMenuRequested.emit(pos)
        elif key == "send":
            from . import sendto
            from .theme import Menu as _Menu
            m = _Menu(view)
            if sendto.build_menu(m, [path], icons.svg_icon):
                m.exec(view.viewport().mapToGlobal(pos))

    def sizeHint(self, option, index):
        if self.icon_mode and hasattr(self.view, "gridSize"):
            g = self.view.gridSize()
            if g.isValid() and g.width() > 0:
                return QSize(g.width() - 8, g.height() - 8)
        return super().sizeHint(option, index)

    def setEditorData(self, editor, index):
        super().setEditorData(editor, index)
        if isinstance(editor, QLineEdit):
            text = editor.text()
            path = index.data(FILEPATH_ROLE) or ""
            if os.path.isdir(path) or text.startswith(".") and text.count(".") == 1:
                editor.selectAll()
            else:
                base = text
                for ext in (".tar.gz", ".tar.bz2", ".tar.xz"):
                    if base.lower().endswith(ext):
                        base = base[: -len(ext)]
                        break
                else:
                    base = os.path.splitext(text)[0]
                editor.setSelection(0, len(base))


from .utils import ManualDragMixin  # noqa: E402


class _DnDMixin(ManualDragMixin):
    """Перетаскивание: по умолчанию перемещение на том же диске, иначе копирование;
    Ctrl — копировать, Shift — переместить.
    Сигналы объявлены в конкретных классах (PySide требует их в наследнике QObject)."""

    def _init_dnd(self):
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.viewport().setAcceptDrops(True)  # события перетаскивания приходят во viewport
        self.root_path_getter = lambda: ""

    def startDrag(self, supported):
        from .utils import start_file_drag, drag_pixmap
        idxs = [i for i in self.selectionModel().selectedIndexes() if i.column() == 0]
        paths = []
        for i in idxs:
            p = i.data(FILEPATH_ROLE)
            if p and p not in paths:
                paths.append(p)
        icon = idxs[0].data(Qt.DecorationRole) if idxs else None
        start_file_drag(self, paths, drag_pixmap(icon if isinstance(icon, QIcon) else None, len(paths), self))

    def _target_dir(self, pos):
        idx = self.indexAt(pos)
        if idx.isValid():
            p = idx.data(FILEPATH_ROLE)
            if p and os.path.isdir(p):
                return p
        return self.root_path_getter()

    def _action(self, e, sources, target):
        mods = e.modifiers()
        # из «только чтение» (образ, CD) перенести нельзя — только скопировать
        if any(not os.access(os.path.dirname(s.rstrip("/")) or "/", os.W_OK) for s in sources[:50]):
            return Qt.CopyAction
        if mods & Qt.ControlModifier:
            return Qt.CopyAction
        if mods & Qt.ShiftModifier:
            return Qt.MoveAction
        try:
            same = os.stat(sources[0]).st_dev == os.stat(target).st_dev
        except (OSError, IndexError):
            same = False
        return Qt.MoveAction if same else Qt.CopyAction

    @staticmethod
    def _report_action(e, act):
        """Какое действие сообщить источнику. Файлы переносим сами, поэтому внешним программам
        (рабочий стол, браузер) сообщаем «копирование», чтобы они ничего не удаляли у себя."""
        possible = e.possibleActions()
        if e.source() is None:
            for a in (Qt.CopyAction, Qt.MoveAction, Qt.LinkAction):
                if possible & a:
                    return a
            return e.proposedAction()
        return act if possible & act else e.proposedAction()

    def _sources(self, e):
        md = e.mimeData()
        paths = []
        if md.hasUrls():
            paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
        if not paths and md.hasFormat("text/uri-list"):  # запасной разбор (некоторые программы GTK)
            raw = bytes(md.data("text/uri-list")).decode(errors="ignore")
            from PySide6.QtCore import QUrl as _QUrl
            paths = [_QUrl(l.strip()).toLocalFile() for l in raw.splitlines()
                     if l.strip().startswith("file:")]
        return [p for p in paths if p]

    def dragEnterEvent(self, e):
        try:
            from .app import log
            log(f"drag enter view: formats={e.mimeData().formats()} actions={e.possibleActions()} "
                f"external={e.source() is None}")
        except Exception:
            pass
        if self._sources(e):
            e.setDropAction(self._report_action(e, Qt.CopyAction))
            e.accept()
        else:
            try:
                from .app import log
                log(f"drag enter rejected, formats={e.mimeData().formats()}")
            except Exception:
                pass
            e.ignore()

    def dragMoveEvent(self, e):
        src = self._sources(e)
        target = self._target_dir(e.position().toPoint())
        if not src or not target or target in src:
            drop_hint_hide()
            e.ignore()
            return
        act = self._action(e, src, target)
        drop_hint(self.viewport(), e.position().toPoint(), len(src),
                  "copy" if act == Qt.CopyAction else "move")
        e.setDropAction(self._report_action(e, act))
        e.accept()

    def dragLeaveEvent(self, e):
        drop_hint_hide()
        super().dragLeaveEvent(e)

    def dropEvent(self, e):
        drop_hint_hide()
        src = self._sources(e)
        target = self._target_dir(e.position().toPoint())
        try:
            from .app import log
            log(f"drop: {len(src)} file(s) -> {target}, external={e.source() is None}")
        except Exception:
            pass
        if not src or not target:
            e.ignore()
            return
        act = self._action(e, src, target)
        if all(os.path.dirname(s.rstrip("/")) == os.path.normpath(target) for s in src) and act == Qt.MoveAction:
            e.ignore()
            return
        e.setDropAction(self._report_action(e, act))
        e.accept()
        self.dropFiles.emit(src, target, "copy" if act == Qt.CopyAction else "move")

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MiddleButton:
            idx = self.indexAt(e.position().toPoint())
            if idx.isValid():
                p = idx.data(FILEPATH_ROLE)
                if p and os.path.isdir(p):
                    self.middleClicked.emit(p)
                    return
        if e.button() == Qt.BackButton:
            self.backRequested.emit()
            return
        super().mouseReleaseEvent(e)


class DetailsView(_DnDMixin, QTreeView):
    dropFiles = Signal(list, str, str)
    middleClicked = Signal(str)
    backRequested = Signal()

    def __init__(self, parent=None):
        QTreeView.__init__(self, parent)
        self._init_dnd()
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setObjectName("DetailsView")
        self.setRootIsDecorated(False)
        self.setItemsExpandable(False)
        self.setUniformRowHeights(True)
        self.setSortingEnabled(True)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditKeyPressed)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.setAllColumnsShowFocus(True)
        self.setIconSize(QSize(22, 22))
        self.setIndentation(0)
        self.header().setStretchLastSection(False)
        self.header().setSectionsMovable(True)
        self.header().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.header().setHighlightSections(False)
        self.setItemDelegate(ItemDelegate(self, False))

    def setup_columns(self):
        h = self.header()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for c, w in ((1, 110), (2, 150), (3, 150)):
            h.setSectionResizeMode(c, QHeaderView.Interactive)
            self.setColumnWidth(c, w)


class IconView(_DnDMixin, QListView):
    zoomRequested = Signal(int)
    dropFiles = Signal(list, str, str)
    middleClicked = Signal(str)
    backRequested = Signal()

    def __init__(self, parent=None):
        QListView.__init__(self, parent)
        self._init_dnd()
        self.setObjectName("IconView")
        self.setViewMode(QListView.IconMode)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setWrapping(True)
        self.setWordWrap(True)
        self.setUniformItemSizes(False)  # размер задаёт делегат; кэш первого элемента обрезал значки
        self.setLayoutMode(QListView.Batched)
        self.setBatchSize(200)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setSelectionRectVisible(True)
        self.setEditTriggers(QAbstractItemView.EditKeyPressed)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.setSpacing(4)
        self.setItemDelegate(ItemDelegate(self, True))
        self.viewport().setAttribute(Qt.WA_Hover, True)
        self.setMouseTracking(True)
        self.set_icon_size(64)

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)          # через цепочку классов: там запуск перетаскивания
        # подсветка кнопок быстрых действий меняется внутри одной плитки — перерисовываем её
        idx = self.indexAt(e.position().toPoint())
        if idx.isValid() and not e.buttons():
            self.viewport().update(self.visualRect(idx))

    # ---- кнопки быстрых действий: щелчок по ним не выделяет файл и не начинает перетаскивание ----
    def _quick_key_at(self, pos):
        idx = self.indexAt(pos)
        d = self.itemDelegate()
        if not idx.isValid() or not hasattr(d, "_quick_hit"):
            return None, idx
        return d._quick_hit(None, idx, pos, rect=self.visualRect(idx)), idx

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            key, idx = self._quick_key_at(e.position().toPoint())
            if key:
                self._quick_pressed = (key, idx)
                e.accept()
                return
        self._quick_pressed = None
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        pressed = getattr(self, "_quick_pressed", None)
        if pressed and e.button() == Qt.LeftButton:
            self._quick_pressed = None
            key, idx = self._quick_key_at(e.position().toPoint())
            if key == pressed[0] and idx == pressed[1]:
                self.itemDelegate()._quick_action(key, idx, e.position().toPoint())
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        key, _idx = self._quick_key_at(e.position().toPoint())
        if key:                             # двойной щелчок по кнопке не открывает файл
            e.accept()
            return
        super().mouseDoubleClickEvent(e)

    def set_icon_size(self, s):
        self.setIconSize(QSize(s, s))
        w = max(112, int(s * 1.75))
        lh = self.fontMetrics().height()
        self.setGridSize(QSize(w, s + 22 + 3 * lh))   # место под имя в три строки

    def changeEvent(self, e):
        # шрифт из стиля приходит уже после создания вида: пересчитываем высоту ячейки,
        # иначе третья строка имени обрезалась
        from PySide6.QtCore import QEvent
        if e.type() in (QEvent.FontChange, QEvent.StyleChange) and self.iconSize().width() > 0:
            QListView.changeEvent(self, e)
            self.set_icon_size(self.iconSize().width())
            return
        QListView.changeEvent(self, e)

    def showEvent(self, e):
        QListView.showEvent(self, e)
        if self.iconSize().width() > 0:
            self.set_icon_size(self.iconSize().width())

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.zoomRequested.emit(1 if e.angleDelta().y() > 0 else -1)
            e.accept()
            return
        super().wheelEvent(e)


class ListModeView(IconView):
    """Компактный список (как «Список» в Проводнике)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ListView")
        self.setViewMode(QListView.ListMode)
        self.setFlow(QListView.TopToBottom)
        self.setWrapping(True)
        self.setWordWrap(False)
        self.setIconSize(QSize(20, 20))
        self.setGridSize(QSize(260, 28))
        self.itemDelegate().icon_mode = False

    def set_icon_size(self, s):
        pass


class GalleryDelegate(ItemDelegate):
    """Галерея: ровная сетка одинаковых квадратных плиток (как «Фото» в Windows и Deepin).
    Снимок заполняет плитку целиком (лишнее обрезается по центру), у первого снимка дня — дата,
    имя файла видно при наведении. Папки и прочие файлы — значок и имя на светлой плитке."""

    def __init__(self, view):
        super().__init__(view, True)

    def sizeHint(self, option, index):
        t = self.view.tile
        return QSize(t, t)

    def updateEditorGeometry(self, editor, option, index):
        r = option.rect.adjusted(4, 4, -4, -4)
        h = option.fontMetrics.height() + 10
        editor.setGeometry(r.left() + 4, r.bottom() - h - 4, r.width() - 8, h)

    @staticmethod
    def _day(index):
        try:
            return int(os.path.getmtime(index.data(FILEPATH_ROLE)) // 86400)
        except (OSError, TypeError):
            return None

    def _paint_main(self, painter, option, index):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QPainterPath, QFont
        path = index.data(FILEPATH_ROLE) or ""
        r = QRectF(option.rect).adjusted(4, 4, -4, -4)
        sel = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addRoundedRect(r, 8, 8)
        painter.setClipPath(clip)
        painter.fillRect(r, QColor(theme.c["alt"]))
        pm = thumbnails.loader().cache.get((path, 256)) if path and not os.path.isdir(path) else None
        if pm is None and path and not os.path.isdir(path):
            index.data(Qt.DecorationRole)        # поставить миниатюру в очередь
            pm = thumbnails.loader().cache.get((path, 256))
        name = index.data(Qt.DisplayRole) or ""
        fm = option.fontMetrics
        if pm is not None and not pm.isNull():
            sw, sh = max(1, pm.width()), max(1, pm.height())
            scale = max(r.width() / sw, r.height() / sh)
            dw, dh = sw * scale, sh * scale
            painter.drawPixmap(QRectF(r.center().x() - dw / 2, r.center().y() - dh / 2, dw, dh), pm, QRectF(pm.rect()))
            if hover and not self._is_editing(index):
                bar = QRectF(r.left(), r.bottom() - fm.height() - 10, r.width(), fm.height() + 10)
                painter.fillRect(bar, QColor(0, 0, 0, 150))
                painter.setPen(QColor("#ffffff"))
                painter.drawText(bar.adjusted(8, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft,
                                 fm.elidedText(name, Qt.ElideMiddle, int(bar.width()) - 16))
        else:
            ic = index.data(Qt.DecorationRole)
            s = int(min(r.width(), r.height()) * 0.42)
            if isinstance(ic, QIcon):
                ic.paint(painter, int(r.center().x() - s / 2), int(r.top() + r.height() * 0.18), s, s)
            if not self._is_editing(index):
                top = r.top() + r.height() * 0.18 + s + 6
                tr_ = QRectF(r.left() + 6, top, r.width() - 12, r.bottom() - top - 2)
                lines = max(1, min(2, int(tr_.height() // fm.height())))
                draw_name(painter, option.font, fm, name, tr_, lines, QColor(theme.c["text"]))
        if path in self.cut_paths:
            painter.fillRect(r, QColor(0, 0, 0, 110))
        if sel:
            ov = QColor(theme.accent)
            ov.setAlpha(55)
            painter.fillRect(r, ov)
        painter.setClipping(False)
        if sel:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(theme.accent), 3))
            painter.drawRoundedRect(r.adjusted(1.5, 1.5, -1.5, -1.5), 7, 7)
            # галочка выбора в углу, как в «Фото»
            c = QRectF(r.right() - 26, r.top() + 6, 20, 20)
            painter.setPen(QPen(QColor("#ffffff"), 1.5))
            painter.setBrush(QColor(theme.accent))
            painter.drawEllipse(c)
            painter.setPen(QPen(QColor("#ffffff"), 2))
            painter.drawPolyline([QPoint(int(c.left() + 5), int(c.center().y())),
                                  QPoint(int(c.left() + 9), int(c.bottom() - 6)),
                                  QPoint(int(c.right() - 5), int(c.top() + 6))])
        elif hover:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(theme.accent), 2))
            painter.drawRoundedRect(r.adjusted(1, 1, -1, -1), 7, 7)
        # дата — у первого снимка дня
        day = self._day(index) if path and not os.path.isdir(path) else None
        prev = index.sibling(index.row() - 1, 0) if index.row() > 0 else None
        if day is not None and not hover and (prev is None or not prev.isValid() or self._day(prev) != day):
            from PySide6.QtCore import QDate, QLocale
            from .i18n import LANG
            d = QDate(1970, 1, 1).addDays(day)
            text = (QLocale(LANG) if LANG else QLocale()).toString(d, "d MMM yyyy")
            f = QFont(painter.font())
            f.setPixelSize(11)
            f.setWeight(QFont.DemiBold)
            painter.setFont(f)
            pfm = painter.fontMetrics()
            w = min(r.width() - 12, pfm.horizontalAdvance(text) + 14)
            pill = QRectF(r.left() + 6, r.top() + 6, w, pfm.height() + 6)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(0, 0, 0, 140))
            painter.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(pill, Qt.AlignCenter, pfm.elidedText(text, Qt.ElideRight, int(w) - 8))
        t = tags.store().tags_for(path) if path else None
        if t:
            x, y = r.left() + 12, r.bottom() - 12
            for i, tid in enumerate(sorted(t)):
                if tid in tags.TAG_BY_ID:
                    painter.setPen(QPen(QColor("#ffffff"), 1.5))
                    painter.setBrush(QColor(tags.TAG_BY_ID[tid][2]))
                    painter.drawEllipse(QPoint(int(x + i * 13), int(y)), 5, 5)
        painter.restore()


class GalleryView(IconView):
    """Вид «Галерея»: ровная сетка квадратных плиток. Размер — ползунком или Ctrl+колесом."""
    tile = 168

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("GalleryView")
        self.setItemDelegate(GalleryDelegate(self))
        self.setSpacing(0)
        self.setWordWrap(False)
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.viewport().setAttribute(Qt.WA_Hover, True)
        self.set_icon_size(self.iconSize().width() or 64)

    def set_icon_size(self, s):
        self.tile = max(112, min(360, int(s * 2.3)))
        self.setIconSize(QSize(s, s))
        self.setGridSize(QSize(self.tile, self.tile))

class InfoBar(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("InfoBar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 6, 8, 6)
        self.label = QLabel()
        # длинный текст переносится, а не раздвигает панель (иначе две панели делятся неровно)
        self.label.setWordWrap(True)
        self.label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.label.setMinimumWidth(80)
        lay.addWidget(self.label, 1)
        self.buttons = []
        self.lay = lay
        self.hide()

    def show_message(self, text, buttons=()):
        self.label.setText(text)
        for b in self.buttons:
            b.deleteLater()
        self.buttons = []
        for label, cb in buttons:
            b = QPushButton(label)
            b.clicked.connect(cb)
            self.lay.addWidget(b)
            self.buttons.append(b)
        self.show()


class FolderPage(QWidget):
    """Одна вкладка с папкой. Хранит историю переходов."""
    locationChanged = Signal(str)
    selectionChanged = Signal()
    openRequested = Signal(list)
    openInNewTab = Signal(str)
    contextMenuRequested = Signal(QPoint, list)
    dropRequested = Signal(list, str, str)
    focused = Signal()
    zoomRequested = Signal(int)
    renamed = Signal(str, str)
    kind = "folder"
    prev_page = None

    def __init__(self, location, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.location = None
        self.back_stack, self.fwd_stack = [], []
        self.view_mode = settings.get("view_mode", "icons")

        self.setAcceptDrops(True)
        self.fs = QFileSystemModel(self)
        self.fs.setReadOnly(False)
        self.fs.setResolveSymlinks(True)
        self._apply_hidden(settings.get("show_hidden", False))
        self.proxy = FolderProxy(self.fs, self)
        self.proxy.thumbs = settings.get("thumbnails", True)
        self.fs.fileRenamed.connect(self._on_renamed)
        self.fs.directoryLoaded.connect(self._on_loaded)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.info = InfoBar(self)
        lay.addWidget(self.info)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack)

        self.icons_view = IconView()
        self.list_view = ListModeView()
        self.details = DetailsView()
        self.gallery_view = GalleryView()
        self._auto_gallery = False
        for v in (self.icons_view, self.list_view, self.details, self.gallery_view):
            v.setModel(self.proxy)
            v.root_path_getter = lambda: self.location if not is_special(self.location) else ""
            v.activated.connect(self._activated)
            v.customContextMenuRequested.connect(lambda pos, v=v: self._context(v, pos))
            v.dropFiles.connect(self.dropRequested)
            v.middleClicked.connect(self.openInNewTab)
            v.backRequested.connect(self.go_back)
            v.installEventFilter(self)
            v.viewport().installEventFilter(self)
            self.stack.addWidget(v)
        self.icons_view.zoomRequested.connect(self.zoomRequested)
        self.list_view.setSelectionModel(self.icons_view.selectionModel())
        self.details.setSelectionModel(self.icons_view.selectionModel())
        self.gallery_view.setSelectionModel(self.icons_view.selectionModel())
        self.gallery_view.zoomRequested.connect(self.zoomRequested)
        # смену выделения сообщаем пачкой: при выделении тысяч файлов строка состояния и
        # предпросмотр пересчитывались на каждый файл — тысячи × тысячи обращений, окно зависало
        self._sel_timer = QTimer(self)
        self._sel_timer.setSingleShot(True)
        self._sel_timer.setInterval(40)
        self._sel_timer.timeout.connect(self.selectionChanged.emit)
        self.icons_view.selectionModel().selectionChanged.connect(lambda *_: self._sel_timer.start())
        self.details.setup_columns()
        self.details.sortByColumn(0, Qt.AscendingOrder)
        self.icons_view.set_icon_size(settings.get("icon_size", 64))
        self.gallery_view.set_icon_size(settings.get("icon_size", 64))

        from .pages import ComputerPage
        self.computer = ComputerPage()
        self.computer.openRequested.connect(lambda loc: self.navigate(loc))
        self.stack.addWidget(self.computer)
        from .netbrowse import NetworkPage
        self.network = NetworkPage()
        self.network.openRequested.connect(lambda loc: self.navigate(loc))
        self.stack.addWidget(self.network)

        self.empty = QLabel(tr('Папка пуста'))
        self.empty.setObjectName("EmptyHint")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setParent(self.icons_view.viewport())
        self.empty.hide()

        self._lazy = None
        if settings.get("_lazy"):
            # восстановленная вкладка: папку читаем, только когда вкладку впервые покажут —
            # запуск быстрее, а сетевые папки (NAS, облака) не тормозят появление окна
            self._lazy = location
            self.location = location
            return
        if not self.navigate(location, record=False):
            # папки нет или нет доступа — открываем домашнюю, а не падаем
            self.navigate(os.path.expanduser("~"), record=False)

    def showEvent(self, e):
        super().showEvent(e)
        if self._lazy is not None:
            loc, self._lazy = self._lazy, None

            def go():
                self.location = None
                if not self.navigate(loc, record=False):
                    self.navigate(os.path.expanduser("~"), record=False)
            QTimer.singleShot(0, go)          # сначала окно отрисуется, потом читается папка

    # ---- состояние ----
    def current_view(self):
        if self.view_mode == "icons" and self._auto_gallery:
            return self.gallery_view
        return {"icons": self.icons_view, "list": self.list_view, "details": self.details,
                "gallery": self.gallery_view}.get(self.view_mode, self.icons_view)

    def _check_gallery(self):
        """Папка в основном из фотографий — в режиме «Значки» показываем её галереей."""
        want = False
        if self.view_mode == "icons" and self.settings.get("auto_gallery", True) and not is_special(self.location):
            root = self._root_index()
            n = self.proxy.rowCount(root)
            imgs = files = dirs = 0
            for r in range(min(n, 400)):
                p = self.proxy.index(r, 0, root).data(FILEPATH_ROLE) or ""
                if os.path.isdir(p):
                    dirs += 1
                else:
                    files += 1
                    if thumbnails.ext_of(p) in thumbnails.IMAGE_EXT or thumbnails.ext_of(p) in thumbnails.VIDEO_EXT:
                        imgs += 1
            want = imgs >= 6 and imgs >= 0.7 * files and dirs <= max(3, 0.3 * (files + dirs))
        if want != self._auto_gallery:
            had_focus = self.current_view().hasFocus()
            self._auto_gallery = want
            self.stack.setCurrentWidget(self.current_view())
            self.empty.setParent(self.current_view().viewport())
            if had_focus:
                self.current_view().setFocus()

    def gallery_active(self):
        return self.current_view() is self.gallery_view

    def title(self):
        return display_name(self.location)

    def icon(self):
        if self.location == COMPUTER_LOCATION:
            return icons.svg_icon("computer")
        if self.location == NETWORK_LOCATION:
            return icons.svg_icon("network")
        name = special_folder_icon(self.location) or "folder"
        return icons.theme_icon(name, "folder", fallback=icons.svg_icon("folder"))

    def selected_paths(self):
        if is_special(self.location):
            return []
        rows = self.icons_view.selectionModel().selectedIndexes()
        seen, out = set(), []
        for idx in rows:
            if idx.column() != 0:
                idx = idx.siblingAtColumn(0)
            p = idx.data(FILEPATH_ROLE)
            if p and p not in seen:
                seen.add(p)
                out.append(p)
        return out

    def current_path(self):
        idx = self.current_view().currentIndex()
        if idx.isValid() and self.current_view().selectionModel().isSelected(idx):
            return idx.siblingAtColumn(0).data(FILEPATH_ROLE)
        sel = self.selected_paths()
        return sel[0] if sel else None

    def visible_paths(self):
        if is_special(self.location):
            return []
        root = self._root_index()
        return [self.proxy.index(r, 0, root).data(FILEPATH_ROLE) for r in range(self.proxy.rowCount(root))]

    def item_count(self):
        if is_special(self.location):
            return 0
        return self.proxy.rowCount(self._root_index())

    def _root_index(self):
        return self.proxy.mapFromSource(self.fs.index(self.location))

    # ---- навигация ----
    def navigate(self, location, record=True):
        import time as _t
        t0 = _t.monotonic()
        try:
            return self._navigate(location, record)
        finally:
            dt = _t.monotonic() - t0
            if dt > 0.3:
                from .app import slow_log
                slow_log(f"open folder {dt:.2f}s ({'special' if is_special(location) else 'folder'})")

    def _navigate(self, location, record=True):
        if not is_special(location):
            location = os.path.normpath(os.path.expanduser(location))
            if not os.path.isdir(location):
                return False
            if not os.access(location, os.R_OK | os.X_OK):
                self.info.show_message(tr('Нет доступа к этой папке.'))
                return False
        if record and self.location and self.location != location:
            self.back_stack.append(self.location)
            self.fwd_stack.clear()
        if location != self.location:
            self._auto_gallery = False
        self.location = location
        self.info.hide()
        if location == COMPUTER_LOCATION:
            self.computer.refresh()
            self.stack.setCurrentWidget(self.computer)
            self.empty.hide()
        elif location == NETWORK_LOCATION:
            self.network.start()
            self.stack.setCurrentWidget(self.network)
            self.empty.hide()
        else:
            self.proxy.clear_caches()
            self.proxy.set_text("")
            self.proxy.set_root(location)
            src_root = self.fs.setRootPath(location)
            root = self.proxy.mapFromSource(src_root)
            for v in (self.icons_view, self.list_view, self.details, self.gallery_view):
                v.setRootIndex(root)
                v.scrollToTop()
            self.stack.setCurrentWidget(self.current_view())
            if os.path.islink(location):
                # ссылка на папку (например, /usr/bin/X11 → /usr/bin): заходим, как в Nautilus,
                # и подсказываем, куда она ведёт на самом деле
                real = os.path.realpath(location)
                self.info.show_message(tr('Это ссылка на папку «{0}».').format(real),
                                       [(tr('Открыть оригинал'), lambda *_a, r=real: self.navigate(r))])
            self.apply_watch_policy()
            from .archives import archive_of
            arch = archive_of(location)
            if arch:
                root, src = arch
                win = self.window()
                btns = []
                if src and os.access(os.path.dirname(src), os.W_OK) and hasattr(win, "ops"):
                    btns.append((tr('Извлечь всё'), lambda *_a, s=src: win.ops.start(
                        "extract", [s], os.path.dirname(s), extra={"open_after": True})))
                if hasattr(win, "close_archive"):
                    btns.append((tr('Закрыть архив'), lambda *_a, r=root, s=src: win.close_archive(self, r, s)))
                self.info.show_message("🗜  " + tr('Архив «{0}» открыт как папка: файлы можно открывать и '
                                                  'перетаскивать, изменять — нельзя.').format(os.path.basename(src)), btns)
            if os.path.normpath(location) == os.path.normpath(trash_files_dir()):
                self.info.show_message(tr('Корзина. Отсюда можно восстановить файлы или очистить её.'),
                                       [(tr('Очистить корзину'), self._empty_trash_request)])
            QTimer.singleShot(150, self._update_empty)
        self._animate_in()
        self.locationChanged.emit(location)
        self.selectionChanged.emit()
        return True

    def _animate_in(self):
        """Плавное появление содержимого при переходе в папку (короткое — не мешает работать)."""
        if not self.settings.get("animations", True) or not self.isVisible():
            return
        w = self.stack.currentWidget()
        if w is None:
            return
        try:
            from PySide6.QtWidgets import QGraphicsOpacityEffect
            from PySide6.QtCore import QPropertyAnimation, QEasingCurve
            target = w.viewport() if hasattr(w, "viewport") else w
            eff = QGraphicsOpacityEffect(target)
            eff.setOpacity(0.0)
            target.setGraphicsEffect(eff)
            an = QPropertyAnimation(eff, b"opacity", self)
            an.setDuration(170)
            an.setStartValue(0.15)
            an.setEndValue(1.0)
            an.setEasingCurve(QEasingCurve.OutCubic)
            # эффект снимаем сразу после анимации: с ним прокрутка медленнее
            an.finished.connect(lambda t=target: t.setGraphicsEffect(None))
            an.start(QPropertyAnimation.DeleteWhenStopped)
            self._nav_anim = an
        except Exception:  # noqa: BLE001
            pass

    def _empty_trash_request(self):
        win = self.window()
        if hasattr(win, "empty_trash"):
            win.empty_trash()

    def go_back(self):
        if self.back_stack:
            self.fwd_stack.append(self.location)
            self.navigate(self.back_stack.pop(), record=False)

    def go_forward(self):
        if self.fwd_stack:
            self.back_stack.append(self.location)
            self.navigate(self.fwd_stack.pop(), record=False)

    def go_up(self):
        if is_special(self.location):
            return
        parent = os.path.dirname(self.location)
        if self.location == "/":
            self.navigate(COMPUTER_LOCATION)
        elif parent and parent != self.location:
            prev = self.location
            self.navigate(parent)
            QTimer.singleShot(200, lambda: self.select_paths([prev]))

    _watching = True

    def apply_watch_policy(self):
        from .app import BUSY_DIRS
        busy = (not is_special(self.location or "")) and os.path.normpath(self.location or "") in BUSY_DIRS
        want = not busy
        if want == self._watching:
            return
        self._watching = want
        try:
            self.fs.setOption(QFileSystemModel.Option.DontWatchForChanges, not want)
        except Exception:
            return
        if not hasattr(self, "_live"):
            self._live = QTimer(self)
            self._live.setInterval(1200)
            self._live.timeout.connect(self._live_refresh)
        if want:
            self._live.stop()
            self._live_refresh()   # операция закончилась — последний раз перечитываем папку
        else:
            # вместо тысяч событий «появился файл» — перечитываем папку раз в 1,2 с:
            # новые файлы появляются вживую, а окно не захлёбывается
            self._live.start()

    def _live_refresh(self):
        if is_special(self.location):
            return
        loc = self.location
        self.fs.setRootPath("")
        self.fs.setRootPath(loc)
        self.proxy._schedule_resort()

    def refresh(self):
        if self.location == NETWORK_LOCATION:
            self.network.start(force=True)
            return
        if is_special(self.location):
            self.computer.refresh()
            return
        self.proxy.clear_caches()
        # QFileSystemModel следит за изменениями сам; принудительное обновление:
        loc = self.location
        self.fs.setRootPath("")
        self.fs.setRootPath(loc)
        self.proxy.invalidate()
        root = self._root_index()
        for v in (self.icons_view, self.list_view, self.details, self.gallery_view):
            v.setRootIndex(root)
        QTimer.singleShot(150, self._update_empty)

    def set_view_mode(self, mode):
        self.view_mode = mode
        self.proxy.icon_mode = mode in ("icons", "gallery")
        if not is_special(self.location):
            self.stack.setCurrentWidget(self.current_view())
        self.empty.setParent(self.current_view().viewport())
        self._update_empty()

    def set_icon_size(self, s):
        self.icons_view.set_icon_size(s)
        self.gallery_view.set_icon_size(s)

    def set_filter(self, text):
        self.proxy.set_text(text)
        self._update_empty()

    def set_show_hidden(self, show):
        self._apply_hidden(show)
        self.proxy.clear_caches()

    def _apply_hidden(self, show):
        f = QDir.AllEntries | QDir.NoDotAndDotDot | QDir.AllDirs | QDir.System
        if show:
            f |= QDir.Hidden
        self.fs.setFilter(f)

    def set_thumbnails(self, on):
        self.proxy.thumbs = on
        self.proxy.clear_caches()
        self.current_view().viewport().update()

    def select_paths(self, paths, edit=False):
        from PySide6.QtCore import QItemSelection
        sm = self.icons_view.selectionModel()
        first = None
        rows = []
        for p in paths:
            sidx = self.fs.index(p)
            if not sidx.isValid():
                continue
            idx = self.proxy.mapFromSource(sidx)
            if not idx.isValid():
                continue
            rows.append(idx)
        if rows:
            rows.sort(key=lambda i: i.row())
            first = rows[0]
            # одно выделение одним вызовом, смежные строки — одним диапазоном
            sel = QItemSelection()
            start = prev = rows[0]
            for idx in rows[1:] + [None]:
                if idx is not None and idx.row() == prev.row() + 1:
                    prev = idx
                    continue
                sel.select(start, prev)
                if idx is not None:
                    start = prev = idx
            sm.select(sel, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
        if first is not None:
            sm.setCurrentIndex(first, QItemSelectionModel.NoUpdate)
            self.current_view().scrollTo(first)
            if edit:
                self.current_view().edit(first)
        return first is not None

    def select_when_ready(self, paths, edit=False, tries=12):
        if self.select_paths(paths, edit) or tries <= 0:
            return
        QTimer.singleShot(120, lambda: self.select_when_ready(paths, edit, tries - 1))

    def select_all(self):
        self.current_view().selectAll()

    def invert_selection(self):
        root = self._root_index()
        sm = self.icons_view.selectionModel()
        for r in range(self.proxy.rowCount(root)):
            idx = self.proxy.index(r, 0, root)
            sm.select(idx, QItemSelectionModel.Toggle | QItemSelectionModel.Rows)

    def start_rename(self):
        idx = self.current_view().currentIndex()
        if idx.isValid():
            self.current_view().edit(idx.siblingAtColumn(0))

    def set_cut_paths(self, paths):
        s = set(paths)
        for v in (self.icons_view, self.list_view, self.details, self.gallery_view):
            v.itemDelegate().cut_paths = s
            v.viewport().update()

    def focus_view(self):
        if not is_special(self.location):
            self.current_view().setFocus()

    # ---- приём файлов на всю страницу (запасной путь, если список не получил событие) ----
    def dragEnterEvent(self, e):
        try:
            from .app import log
            log(f"drag enter page: formats={e.mimeData().formats()}")
        except Exception:
            pass
        if not is_special(self.location) and self.current_view()._sources(e):
            e.setDropAction(_DnDMixin._report_action(e, Qt.CopyAction))
            e.accept()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        src = self.current_view()._sources(e) if not is_special(self.location) else []
        if src:
            drop_hint(self, e.position().toPoint(), len(src), "copy")
            e.setDropAction(_DnDMixin._report_action(e, Qt.CopyAction))
            e.accept()
        else:
            drop_hint_hide()
            e.ignore()

    def dragLeaveEvent(self, e):
        drop_hint_hide()
        super().dragLeaveEvent(e)

    def dropEvent(self, e):
        drop_hint_hide()
        src = self.current_view()._sources(e)
        if not src or is_special(self.location):
            e.ignore()
            return
        try:
            same = os.stat(src[0]).st_dev == os.stat(self.location).st_dev
        except OSError:
            same = False
        kind = "copy" if (e.modifiers() & Qt.ControlModifier or not same) else "move"
        e.setDropAction(_DnDMixin._report_action(e, Qt.CopyAction))
        e.accept()
        self.dropRequested.emit(src, self.location, kind)

    # ---- события ----
    def _activated(self, idx):
        paths = self.selected_paths() or [idx.siblingAtColumn(0).data(FILEPATH_ROLE)]
        self.openRequested.emit([p for p in paths if p])

    def _context(self, view, pos):
        idx = view.indexAt(pos)
        if not idx.isValid():
            view.selectionModel().clearSelection()
        elif not view.selectionModel().isSelected(idx):
            view.selectionModel().select(idx, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
            view.selectionModel().setCurrentIndex(idx, QItemSelectionModel.NoUpdate)
        self.contextMenuRequested.emit(view.viewport().mapToGlobal(pos), self.selected_paths())

    def _on_renamed(self, directory, old, new):
        o, n = os.path.join(directory, old), os.path.join(directory, new)
        tags.store().moved(o, n)
        thumbnails.loader().invalidate(o)
        self.renamed.emit(o, n)

    def _on_loaded(self, path):
        if os.path.normpath(path) == self.location:
            self.proxy._schedule_resort()
            self._update_empty()
            self.selectionChanged.emit()          # строка состояния: «из N элементов»
            QTimer.singleShot(350, self._check_gallery)

    def _update_empty(self):
        if is_special(self.location):
            self.empty.hide()
            return
        n = self.item_count()
        if n == 0:
            self.empty.setText(tr('Ничего не найдено') if self.proxy.text else tr('Папка пуста'))
            vp = self.current_view().viewport()
            self.empty.setParent(vp)
            self.empty.setGeometry(0, 0, vp.width(), vp.height())
            self.empty.show()
            self.empty.raise_()
        else:
            self.empty.hide()

    def eventFilter(self, obj, e):
        t = e.type()
        if t in (QEvent.FocusIn, QEvent.MouseButtonPress):
            self.focused.emit()
        elif t == QEvent.Resize and self.empty.isVisible():
            self.empty.setGeometry(0, 0, obj.width(), obj.height())
        elif t == QEvent.KeyPress and obj in (self.icons_view, self.list_view, self.details, self.gallery_view):
            if e.key() == Qt.Key_Backspace and not self.current_view().state() == QAbstractItemView.EditingState:
                self.go_up()
                return True
        return super().eventFilter(obj, e)


class Pane(QWidget):
    """Панель с вкладками (их может быть две — режим двух панелей)."""
    activated = Signal(object)
    currentChanged = Signal()

    def __init__(self, main, parent=None):
        super().__init__(parent)
        self.main = main
        self.setObjectName("Pane")
        self.setProperty("active", False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        strip = QWidget()
        strip.setObjectName("TabStrip")
        sl = QHBoxLayout(strip)
        sl.setContentsMargins(6, 0, 6, 0)
        sl.setSpacing(2)
        self.tabbar = QTabBar()
        self.tabbar.setTabsClosable(True)
        self.tabbar.setMovable(True)
        self.tabbar.setExpanding(False)
        self.tabbar.setElideMode(Qt.ElideRight)
        self.tabbar.setDocumentMode(True)
        self.tabbar.setDrawBase(False)
        self.tabbar.setUsesScrollButtons(True)
        self.tabbar.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabbar.tabCloseRequested.connect(self.close_tab)
        self.tabbar.currentChanged.connect(self._tab_changed)
        self.tabbar.tabMoved.connect(self._tab_moved)
        self.tabbar.customContextMenuRequested.connect(self._tab_menu)
        self.tabbar.installEventFilter(self)
        # файлы можно бросить на вкладку (и на пустое место полосы — откроются новые вкладки);
        # саму вкладку можно утащить вниз мышью в другую панель
        self.tabbar.setAcceptDrops(True)
        self._spring = QTimer(self)
        self._spring.setSingleShot(True)
        self._spring.setInterval(650)
        self._spring.timeout.connect(self._spring_switch)
        self._spring_tab = -1
        self._tab_press = None
        # вкладкам — всё свободное место: иначе после скрытия/показа второй панели полоса вкладок
        # иногда получала нулевую ширину и вкладка «пропадала» (оставалась только кнопка «+»)
        sl.addWidget(self.tabbar, 1)
        self.add_btn = QToolButton()
        self.add_btn.setIcon(icons.svg_icon("plus"))
        self.add_btn.setToolTip(tr('Новая вкладка (Ctrl+T)'))
        # новая вкладка открывается на «Этом компьютере»: там папки, диски и сетевые/облачные диски —
        # сразу видно, что открыть (как в Проводнике Windows)
        self.add_btn.clicked.connect(lambda: self._new_tab_clicked())
        sl.addWidget(self.add_btn)
        lay.addWidget(strip)
        self.pages = QStackedWidget()
        lay.addWidget(self.pages)
        self.page_list = []

    def set_active(self, on):
        self.setProperty("active", on)
        for w in (self, self.findChild(QWidget, "TabStrip")):
            if w is not None:
                w.style().unpolish(w)
                w.style().polish(w)

    def current(self):
        i = self.tabbar.currentIndex()
        return self.page_list[i] if 0 <= i < len(self.page_list) else None

    def _wire(self, page):
        if getattr(page, "_pf_wired", False):
            return
        page._pf_wired = True
        page.focused.connect(lambda: self.activated.emit(self))
        if hasattr(page, "locationChanged"):
            page.locationChanged.connect(lambda _loc, p=page: self._update_tab(p))
        self.main.wire_page(page, self)

    def add_page(self, page, activate=True):
        self.page_list.append(page)
        self.pages.addWidget(page)
        i = self.tabbar.addTab(page.icon(), page.title())
        self.tabbar.setTabToolTip(i, getattr(page, "location", "") or page.title())
        if activate:
            self.tabbar.setCurrentIndex(i)
            self.pages.setCurrentWidget(page)
        self._wire(page)
        return page

    def swap_current(self, page):
        """Показать другую страницу в той же вкладке (как в Nautilus): «Недавние», «Избранное»
        и метки открываются на месте текущей папки, а папка с её историей ждёт кнопки «Назад»."""
        i = self.tabbar.currentIndex()
        if not 0 <= i < len(self.page_list):
            return self.add_page(page)
        old = self.page_list[i]
        if old is page:
            return page
        is_folder = lambda p: getattr(p, "kind", "") == "folder"
        if is_folder(page):
            page.prev_page = None
        else:
            page.prev_page = old if is_folder(old) else getattr(old, "prev_page", None)
        self.page_list[i] = page
        self.pages.addWidget(page)
        self.pages.setCurrentWidget(page)
        self.pages.removeWidget(old)
        self._wire(page)
        if old is not getattr(page, "prev_page", None):
            # список больше не нужен; папку оставляем, только если к ней вернёт «Назад»
            old.prev_page = None
            if hasattr(old, "stop"):
                old.stop()
            old.deleteLater()
        self.tabbar.setTabText(i, page.title())
        self.tabbar.setTabIcon(i, page.icon())
        self.tabbar.setTabToolTip(i, getattr(page, "location", "") or page.title())
        self.currentChanged.emit()
        return page

    def _new_tab_clicked(self):
        win = self.window()
        if hasattr(win, "set_active_pane"):
            win.set_active_pane(self)
        self.add_tab(COMPUTER_LOCATION)

    def add_tab(self, location, activate=True, lazy=False):
        st = self.main.settings_dict()
        if lazy:
            st = dict(st, _lazy=True)
        page = FolderPage(location, st, self)
        return self.add_page(page, activate)

    def _update_tab(self, page):
        if page in self.page_list:
            i = self.page_list.index(page)
            self.tabbar.setTabText(i, page.title())
            self.tabbar.setTabIcon(i, page.icon())
            self.tabbar.setTabToolTip(i, page.location)
        if page is self.current():
            self.currentChanged.emit()

    def close_tab(self, i):
        if len(self.page_list) <= 1:
            page = self.page_list[0]
            if getattr(page, "kind", "") == "folder":
                return
            self.add_tab(os.path.expanduser("~"))
            i = 0
        page = self.page_list.pop(i)
        self.tabbar.removeTab(i)
        self.pages.removeWidget(page)
        prev = getattr(page, "prev_page", None)
        if prev is not None:
            page.prev_page = None
            prev.deleteLater()
        if hasattr(page, "stop"):
            page.stop()
        page.deleteLater()
        self.main.closed_tabs.append(getattr(page, "location", None))

    def _tab_changed(self, i):
        if 0 <= i < len(self.page_list):
            self.pages.setCurrentWidget(self.page_list[i])
            self.currentChanged.emit()

    def _tab_moved(self, frm, to):
        p = self.page_list.pop(frm)
        self.page_list.insert(to, p)

    def _tab_menu(self, pos):
        from PySide6.QtWidgets import QMenu
        i = self.tabbar.tabAt(pos)
        if i < 0:
            return
        m = Menu(self)
        m.addAction(icons.svg_icon("plus"), tr('Дублировать вкладку'),
                    lambda: self.add_tab(self.page_list[i].location) if hasattr(self.page_list[i], "location") else None)
        m.addAction(icons.svg_icon("dual"), tr('Открыть в другой панели'),
                    lambda: self.main.open_in_other_pane(getattr(self.page_list[i], "location", None), self))
        if self.main.cfg.get("dual", False):
            m.addAction(tr('Перенести в другую панель'), lambda: self.move_tab_to_other(i))
        m.addSeparator()
        m.addAction(icons.svg_icon("close"), tr('Закрыть вкладку'), lambda: self.close_tab(i))
        m.addAction(tr('Закрыть другие вкладки'), lambda: self._close_others(i))
        m.addAction(tr('Закрыть вкладки справа'), lambda: self._close_right(i))
        if hasattr(self.main, "save_session"):
            m.addSeparator()
            m.addAction(icons.svg_icon("session"), self.main._kt(tr('Сохранить вкладки как сессию…'), "save_session"),
                        self.main.save_session)
        m.exec(self.tabbar.mapToGlobal(pos))

    def _close_others(self, keep):
        page = self.page_list[keep]
        for j in reversed(range(len(self.page_list))):
            if self.page_list[j] is not page:
                self.close_tab(j)

    def _close_right(self, i):
        for j in reversed(range(i + 1, len(self.page_list))):
            self.close_tab(j)

    # ---- перетаскивание на вкладки ----
    TAB_MIME = "application/x-prism-tab"

    @staticmethod
    def _drop_sources(e):
        md = e.mimeData()
        if not md.hasUrls():
            return []
        return [u.toLocalFile() for u in md.urls() if u.isLocalFile() and u.toLocalFile()]

    def _tab_location(self, i):
        if 0 <= i < len(self.page_list) and getattr(self.page_list[i], "kind", "") == "folder":
            loc = getattr(self.page_list[i], "location", "")
            if loc and not is_special(loc) and os.path.isdir(loc):
                return loc
        return None

    @staticmethod
    def _drop_kind(e, src, target):
        mods = e.modifiers()
        if mods & Qt.ControlModifier:
            return "copy"
        if mods & Qt.ShiftModifier:
            return "move"
        try:
            return "move" if os.stat(src[0]).st_dev == os.stat(target).st_dev else "copy"
        except (OSError, IndexError):
            return "copy"

    def _spring_switch(self):
        if 0 <= self._spring_tab < self.tabbar.count():
            self.tabbar.setCurrentIndex(self._spring_tab)

    def _tab_drag_event(self, e):
        t = e.type()
        md = e.mimeData() if t != QEvent.DragLeave else None
        if t == QEvent.DragLeave:
            self._spring.stop()
            drop_hint_hide()
            return True
        pos = e.position().toPoint()
        i = self.tabbar.tabAt(pos)
        if md is not None and md.hasFormat(self.TAB_MIME):
            e.acceptProposedAction()
            if t == QEvent.Drop:
                self._receive_tab(e)
            return True
        src = self._drop_sources(e)
        if not src:
            e.ignore()
            return True
        if t == QEvent.DragEnter:
            e.acceptProposedAction()        # решение — в DragMove (над вкладкой или пустым местом)
            return True
        if t == QEvent.DragMove:
            if i != self._spring_tab:
                self._spring_tab = i
                self._spring.stop()
                if i >= 0 and i != self.tabbar.currentIndex():
                    self._spring.start()     # подержали над вкладкой — она открывается
            target = self._tab_location(i)
            if target and target not in src:
                kind = self._drop_kind(e, src, target)
                drop_hint(self.tabbar, pos, len(src), kind)
                e.setDropAction(Qt.CopyAction)
                e.accept()
            elif i < 0 and any(os.path.isdir(p) for p in src):
                drop_hint(self.tabbar, pos, len([p for p in src if os.path.isdir(p)]), "tab")
                e.setDropAction(Qt.LinkAction if e.possibleActions() & Qt.LinkAction else Qt.CopyAction)
                e.accept()
            else:
                drop_hint_hide()
                e.ignore()
            return True
        if t == QEvent.Drop:
            self._spring.stop()
            drop_hint_hide()
            target = self._tab_location(i)
            if target:
                kind = self._drop_kind(e, src, target)
                e.setDropAction(Qt.CopyAction)
                e.accept()
                self.page_list[i].dropRequested.emit(src, target, kind)
            elif i < 0:
                e.accept()
                for p in src:
                    if os.path.isdir(p):
                        self.add_tab(p)
            return True
        return False

    def _start_tab_drag(self, i):
        page = self.page_list[i] if 0 <= i < len(self.page_list) else None
        loc = getattr(page, "location", None)
        if not loc:
            return
        md = QMimeData()
        md.setData(self.TAB_MIME, f"{id(self)}\n{i}".encode())
        drag = QDrag(self.tabbar)
        drag.setMimeData(md)
        drag.setPixmap(self.tabbar.tabIcon(i).pixmap(24, 24))
        Pane._dragging = (self, page)
        try:
            drag.exec(Qt.MoveAction)
        finally:
            Pane._dragging = None
            # полоса вкладок не увидела отпускания кнопки (его забрало перетаскивание) — сообщаем сами,
            # иначе вкладка «залипает» в режиме перестановки
            try:
                from PySide6.QtGui import QMouseEvent, QCursor
                from PySide6.QtCore import QPointF
                from PySide6.QtWidgets import QApplication
                gp = QCursor.pos()
                lp = self.tabbar.mapFromGlobal(gp)
                ev = QMouseEvent(QEvent.MouseButtonRelease, QPointF(lp), QPointF(gp), Qt.LeftButton,
                                 Qt.NoButton, Qt.NoModifier)
                QApplication.sendEvent(self.tabbar, ev)
            except Exception:  # noqa: BLE001
                pass

    _dragging = None

    def _receive_tab(self, e):
        info = Pane._dragging
        if not info:
            return
        src_pane, page = info
        if src_pane is self or page not in src_pane.page_list:
            return
        loc = getattr(page, "location", None)
        if not loc:
            return
        self.add_tab(loc)
        src_pane.close_tab(src_pane.page_list.index(page))
        win = self.window()
        if hasattr(win, "set_active_pane"):
            win.set_active_pane(self)

    def move_tab_to_other(self, i):
        other = self.main.other_pane(self) if hasattr(self.main, "other_pane") else None
        loc = getattr(self.page_list[i], "location", None) if 0 <= i < len(self.page_list) else None
        if other is None or not loc:
            return
        other.add_tab(loc)
        self.close_tab(i)

    def eventFilter(self, obj, e):
        if obj is self.tabbar:
            t = e.type()
            if t in (QEvent.DragEnter, QEvent.DragMove, QEvent.DragLeave, QEvent.Drop):
                return self._tab_drag_event(e)
            if t == QEvent.MouseButtonRelease and e.button() == Qt.MiddleButton:
                i = self.tabbar.tabAt(e.position().toPoint())
                if i >= 0:
                    self.close_tab(i)
                    return True
            elif t == QEvent.MouseButtonDblClick:
                if self.tabbar.tabAt(e.position().toPoint()) < 0:
                    self.add_tab(os.path.expanduser("~"))
                    return True
            elif t == QEvent.MouseButtonPress:
                self.activated.emit(self)
                if e.button() == Qt.LeftButton:
                    self._tab_press = (e.position().toPoint(), self.tabbar.tabAt(e.position().toPoint()))
            elif t == QEvent.MouseButtonRelease:
                self._tab_press = None
            elif t == QEvent.MouseMove and self._tab_press and e.buttons() & Qt.LeftButton:
                # вкладку утащили вниз/вверх за пределы полосы — переносим её как объект
                y = e.position().toPoint().y()
                if (y > self.tabbar.height() + 24 or y < -24) and self._tab_press[1] >= 0 \
                        and self.main.cfg.get("dual", False):
                    i = self._tab_press[1]
                    self._tab_press = None
                    self._start_tab_drag(i)
                    return True
        return super().eventFilter(obj, e)

    def mousePressEvent(self, e):
        self.activated.emit(self)
        super().mousePressEvent(e)
