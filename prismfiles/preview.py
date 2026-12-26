# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Панель предпросмотра (справа) и быстрый просмотр по пробелу."""
import os
import shutil
import stat
import time
import pwd

from PySide6.QtCore import Qt, Signal, QThread, QSize, QFileInfo
from PySide6.QtGui import QPixmap, QImageReader, QFont
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea, QFrame,
                               QPlainTextEdit, QGridLayout, QPushButton, QToolButton,
                               QSizePolicy, QStackedWidget)

from . import icons, tags, thumbnails
from .theme import theme
from .utils import human_size, mime_for, items_text, open_path, COMPUTER_LOCATION, display_name
from .i18n import tr
from .csd import CsdDialog

TEXT_EXT = {".txt", ".md", ".py", ".sh", ".c", ".h", ".cpp", ".hpp", ".js", ".ts", ".json", ".xml",
            ".html", ".css", ".ini", ".conf", ".cfg", ".yaml", ".yml", ".toml", ".log", ".csv", ".rs",
            ".go", ".java", ".kt", ".rb", ".php", ".lua", ".sql", ".desktop", ".service", ".srt"}


def is_text(path):
    if os.path.splitext(path)[1].lower() in TEXT_EXT:
        return True
    m = mime_for(path)
    if m.inherits("text/plain"):
        return True
    return False


def read_text(path, limit=64 * 1024):
    try:
        with open(path, "rb") as f:
            data = f.read(limit)
        if b"\0" in data[:4096]:
            return None
        from . import textenc
        return textenc.decode(data)        # UTF-8 или старая кодировка (Readme из Windows/DOS в cp1251, cp866…)
    except OSError:
        return None


class FolderSizeThread(QThread):
    result = Signal(str, object, int, int, bool)  # путь, байты, файлов, папок, завершено

    def __init__(self, paths):
        super().__init__()
        self.paths = paths
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        total, files, dirs, last = 0, 0, 0, time.monotonic()
        key = "\n".join(self.paths)
        for p in self.paths:
            if os.path.isdir(p) and not os.path.islink(p):
                for root, ds, fs in os.walk(p):
                    if self._stop:
                        return
                    dirs += len(ds)
                    for f in fs:
                        try:
                            total += os.lstat(os.path.join(root, f)).st_size
                        except OSError:
                            pass
                        files += 1
                    if time.monotonic() - last > 0.3:
                        last = time.monotonic()
                        self.result.emit(key, total, files, dirs, False)
            else:
                try:
                    total += os.lstat(p).st_size
                    files += 1
                except OSError:
                    pass
        self.result.emit(key, total, files, dirs, True)


def perm_string(mode):
    out = []
    for who in ("USR", "GRP", "OTH"):
        out.append("r" if mode & getattr(stat, f"S_IR{who}") else "-")
        out.append("w" if mode & getattr(stat, f"S_IW{who}") else "-")
        out.append("x" if mode & getattr(stat, f"S_IX{who}") else "-")
    return "".join(out)


def owner_name(uid):
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def big_icon(path, size):
    from .pages import file_icon
    return file_icon(path).pixmap(size, size)


class TagChips(QWidget):
    """Кружки меток в предпросмотре: клик — поставить/снять метку."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.paths = []
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.buttons = {}
        for tid, label, color in tags.TAG_COLORS:
            b = QToolButton()
            b.setCheckable(True)
            b.setToolTip(label)
            b.setFixedSize(22, 22)
            b.setStyleSheet(
                f"QToolButton {{ background: {color}; border-radius: 11px; border: 2px solid transparent; }}"
                f"QToolButton:checked {{ border: 2px solid {theme.c['text']}; }}"
                f"QToolButton:hover {{ border: 2px solid {theme.c['muted']}; }}")
            b.clicked.connect(lambda on, t=tid: tags.store().set_tag(self.paths, t, on))
            lay.addWidget(b)
            self.buttons[tid] = b
        lay.addStretch()

    def set_paths(self, paths):
        self.paths = paths
        common = None
        for p in paths:
            t = tags.store().tags_for(p)
            common = set(t) if common is None else common & t
        common = common or set()
        for tid, b in self.buttons.items():
            b.blockSignals(True)
            b.setChecked(tid in common)
            b.blockSignals(False)


class PreviewPanel(QFrame):
    openRequested = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Preview")
        self.setMinimumWidth(240)
        self.paths = []
        self.size_thread = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(scroll)
        inner = QWidget()
        scroll.setWidget(inner)
        inner.setAutoFillBackground(False)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self.visual = QStackedWidget()
        self.image = QLabel()
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setMinimumHeight(180)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setMinimumHeight(220)
        f = QFont("Monospace")
        f.setStyleHint(QFont.Monospace)
        f.setPointSizeF(max(8.0, self.font().pointSizeF() * 0.9))
        self.text.setFont(f)
        self.visual.addWidget(self.image)
        self.visual.addWidget(self.text)
        lay.addWidget(self.visual)
        # листание страниц PDF и документов Office прямо в панели
        self.pager = QWidget()
        pl = QHBoxLayout(self.pager)
        pl.setContentsMargins(0, 0, 0, 0)
        self.pg_prev = QPushButton("◀")
        self.pg_prev.setFixedWidth(36)
        self.pg_next = QPushButton("▶")
        self.pg_next.setFixedWidth(36)
        self.pg_lbl = QLabel()
        self.pg_lbl.setAlignment(Qt.AlignCenter)
        self.pg_lbl.setObjectName("Muted")
        pl.addWidget(self.pg_prev)
        pl.addWidget(self.pg_lbl, 1)
        pl.addWidget(self.pg_next)
        self.pg_prev.clicked.connect(lambda: self._doc_page(-1))
        self.pg_next.clicked.connect(lambda: self._doc_page(1))
        self.pager.hide()
        lay.addWidget(self.pager)
        self._doc = None          # (pdf, страница, всего)
        self._tok = 0
        from . import media
        self.player = media.make(self, show_video=True, win=None)
        self.player.hide()
        if media.AVAILABLE:
            self.player.playing.connect(self._media_playing)
        lay.addWidget(self.player)

        self.title = QLabel()
        self.title.setObjectName("PreviewTitle")
        self.title.setWordWrap(True)
        self.title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.title)
        self.subtitle = QLabel()
        self.subtitle.setObjectName("Muted")
        self.subtitle.setWordWrap(True)
        lay.addWidget(self.subtitle)

        self.tag_chips = TagChips()
        lay.addWidget(self.tag_chips)

        # заметка к файлу: жёлтая карточка; щелчок — изменить
        self.note_box = QFrame()
        self.note_box.setObjectName("NoteBox")
        nb = QVBoxLayout(self.note_box)
        nb.setContentsMargins(4, 2, 4, 2)
        nb.setSpacing(2)
        self.note_text = QLabel()
        self.note_text.setWordWrap(True)
        self.note_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        nb.addWidget(self.note_text)
        self.note_edit = QPushButton(tr('Изменить заметку'))
        self.note_edit.setFlat(True)
        self.note_edit.setCursor(Qt.PointingHandCursor)
        self.note_edit.setStyleSheet("text-align: left; padding: 0;")
        self.note_edit.clicked.connect(self._edit_note)
        nb.addWidget(self.note_edit)
        lay.addWidget(self.note_box)
        self.note_add = QPushButton(icons.svg_icon("note"), tr('Добавить заметку'))
        self.note_add.setFlat(True)
        self.note_add.setCursor(Qt.PointingHandCursor)
        self.note_add.setStyleSheet("text-align: left;")
        self.note_add.clicked.connect(self._edit_note)
        lay.addWidget(self.note_add)
        from . import notes
        notes.store().changed.connect(self._update_note)

        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(10)
        self.grid.setVerticalSpacing(6)
        self.grid.setColumnStretch(1, 1)
        lay.addLayout(self.grid)

        # содержимое архива: миниатюры картинок внутри и первые файлы
        self.strip = QWidget()
        self.strip_lay = QGridLayout(self.strip)
        self.strip_lay.setContentsMargins(0, 0, 0, 0)
        self.strip_lay.setSpacing(6)
        self.strip.hide()
        lay.addWidget(self.strip)
        self.arch_list = QLabel()
        self.arch_list.setObjectName("Muted")
        self.arch_list.setWordWrap(True)
        self.arch_list.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.arch_list.hide()
        lay.addWidget(self.arch_list)

        self.open_btn = QPushButton(tr('Открыть'))
        self.open_btn.setObjectName("Primary")
        self.open_btn.clicked.connect(lambda: self.openRequested.emit(self.paths))
        lay.addWidget(self.open_btn)
        lay.addStretch()
        thumbnails.loader().ready.connect(self._thumb_ready)
        tags.store().changed.connect(self._tags_changed)
        self._threads = set()
        self._size_labels = None

    def _clear_grid(self):
        while self.grid.count():
            it = self.grid.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def _row(self, label, value):
        r = self.grid.rowCount()
        a = QLabel(label)
        a.setObjectName("Muted")
        a.setAlignment(Qt.AlignRight | Qt.AlignTop)
        b = QLabel(value)
        b.setWordWrap(True)
        b.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.grid.addWidget(a, r, 0)
        self.grid.addWidget(b, r, 1)
        return b

    def _set_pixmap(self, pm):
        w = max(120, self.width() - 40)
        if pm.width() > w or pm.height() > 320:
            pm = pm.scaled(QSize(w, 320), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.image.setPixmap(pm)
        self.visual.setCurrentWidget(self.image)

    def show_location(self, location, count):
        self.show_paths([], location, count)

    def show_paths(self, paths, location=None, count=0):
        self.paths = [p for p in paths if p]
        from . import media
        if hasattr(self.player, "stop"):
            self.player.stop()
        self.player.setVisible(len(self.paths) == 1 and media.is_media(self.paths[0])
                               and not os.path.isdir(self.paths[0]))
        self.visual.setVisible(True)
        if self.player.isVisible() and media.AVAILABLE:
            self.player.load(self.paths[0], autoplay=False)
            self.player.video.setVisible(False)      # пока не нажали ▶ — видна миниатюра
        self._show_info(location, count)

    def _media_playing(self, on):
        from . import media
        if on and self.paths and media.is_video(self.paths[0]):
            self.visual.setVisible(False)
            self.player.video.setVisible(True)

    def _show_info(self, location, count):
        self._tok += 1
        self._doc = None
        self.pager.hide()
        self.strip.hide()
        self.arch_list.hide()
        self._update_note()
        if self.size_thread is not None:
            self.size_thread.stop()
            self.size_thread = None
        self._clear_grid()
        self.tag_chips.setVisible(bool(self.paths))
        self.tag_chips.set_paths(self.paths)
        self.open_btn.setVisible(bool(self.paths))
        if not self.paths:
            loc = location or ""
            if loc == COMPUTER_LOCATION:
                self._set_pixmap(icons.svg_icon("computer", size=96).pixmap(96, 96))
                self.title.setText(tr('Этот компьютер'))
                self.subtitle.setText(tr('Диски и стандартные папки'))
                return
            if loc:
                self._set_pixmap(big_icon(loc, 112))
                self.title.setText(display_name(loc))
                self.subtitle.setText(items_text(count))
                self._row(tr('Путь'), loc)
                # без рекурсивного подсчёта: для «/» это миллионы файлов и нагрузка на диск
                from .utils import volume_for, is_slow_path
                if not is_slow_path(loc):
                    v = volume_for(loc)
                    if v and v["total"]:
                        self._row(tr('Диск'), tr('свободно {0} из {1}').format(human_size(v['free']), human_size(v['total'])))
                self._row("", tr('Выделите папку, чтобы узнать её размер'))
            return
        if len(self.paths) > 1:
            self._set_pixmap(icons.svg_icon("copy", size=96).pixmap(96, 96))
            self.title.setText(tr('Выбрано: {0}').format(items_text(len(self.paths))))
            nd = sum(1 for p in self.paths if os.path.isdir(p))
            self.subtitle.setText(tr('Папок: {0}, файлов: {1}').format(nd, len(self.paths) - nd))
            self._size_async(self.paths)
            return
        p = self.paths[0]
        try:
            st = os.lstat(p)
        except OSError:
            self.title.setText(os.path.basename(p))
            self.subtitle.setText(tr('Нет доступа'))
            return
        mime = mime_for(p)
        self.title.setText(os.path.basename(p) or p)
        is_dir = os.path.isdir(p)
        self.subtitle.setText(tr('Папка') if is_dir else f"{mime.comment()} · {human_size(st.st_size)}")
        # визуальная часть
        shown = False
        from .utils import is_slow_path
        slow = is_slow_path(p)
        if not is_dir and slow:
            # сетевой/облачный файл: ничего не читаем в главном потоке — эскиз придёт из фона
            pm = thumbnails.loader().get(p, 512)
            if pm is not None:
                self._set_pixmap(pm)
                shown = True
        elif not is_dir:
            e = thumbnails.ext_of(p)
            if e in thumbnails.IMAGE_EXT:
                r = QImageReader(p)
                sz = r.size()
                img = thumbnails.load_image_scaled(p, 640)
                if not img.isNull():
                    self._set_pixmap(QPixmap.fromImage(img))
                    shown = True
                if sz.isValid():
                    self._row(tr('Размеры'), tr('{0} × {1} пикс.').format(sz.width(), sz.height()))
            elif is_text(p) and st.st_size < 20 * 1024 * 1024:
                t = read_text(p, 32 * 1024)
                if t is not None:
                    self.text.setPlainText(t)
                    self.visual.setCurrentWidget(self.text)
                    shown = True
            if not shown:
                pm = thumbnails.loader().get(p, 512)
                if pm is not None:
                    self._set_pixmap(pm)
                    shown = True
        if not shown:
            self._set_pixmap(big_icon(p, 112))
        if is_dir and not slow:
            self._size_async([p])
        elif is_dir:
            self._row(tr('Размер'), tr('не подсчитывается на сетевом диске'))
        else:
            self._row(tr('Размер'), tr('{0} ({1:,} байт)').format(human_size(st.st_size), st.st_size).replace(",", " "))
        self._row(tr('Тип'), mime.comment() + (f"\n{mime.name()}" if not is_dir else ""))
        self._row(tr('Изменён'), time.strftime("%d.%m.%Y %H:%M", time.localtime(st.st_mtime)))
        info = QFileInfo(p)
        bt = info.birthTime()
        if bt.isValid():
            self._row(tr('Создан'), bt.toString("dd.MM.yyyy HH:mm"))
        self._row(tr('Права'), f"{perm_string(st.st_mode)} · {owner_name(st.st_uid)}")
        if os.path.islink(p):
            self._row(tr('Ссылка на'), os.readlink(p))
        self._row(tr('Папка'), os.path.dirname(p))
        if not is_dir and not slow:
            self._extras(p, shown)

    # ---- дополнительно: страницы документов, сведения о медиа, содержимое архивов ----
    def _later(self, fn, cb):
        from .utils import run_async
        tok = self._tok

        def done(res):
            if tok == self._tok:
                try:
                    cb(res)
                except RuntimeError:
                    pass
        run_async(fn, done)

    def _extras(self, p, shown):
        from . import quicklook as ql, media
        low = p.lower()
        if low.endswith(".pdf") and shutil.which("pdftoppm"):
            self._later(lambda: ql.pdf_pages(p), lambda n: self._doc_start(p, n))
        elif low.endswith(ql.OFFICE_EXT) and ql.soffice() and shutil.which("pdftoppm"):
            self.pg_lbl.setText(tr('Готовлю просмотр документа…'))
            self.pg_prev.setEnabled(False)
            self.pg_next.setEnabled(False)
            self.pager.show()
            self._later(lambda: (lambda pdf: (pdf, ql.pdf_pages(pdf)) if pdf else None)(ql.office_to_pdf(p)),
                        lambda r: self._doc_start(r[0], r[1]) if r else self.pager.hide())
        elif media.is_media(p):
            self._later(lambda: ql.probe_media(p), self._media_rows)
        elif low.endswith(ql.ARCHIVE_EXT) and not low.endswith(ql.OFFICE_EXT):
            self._later(lambda: (ql.list_archive(p, 200), ql.archive_images(p)), self._archive)

    def _doc_start(self, pdf, total):
        self._doc = (pdf, 1, max(1, int(total or 1)))
        self._doc_render()

    def _doc_page(self, step):
        if not self._doc:
            return
        pdf, page, total = self._doc
        page = max(1, min(total, page + step))
        if page != self._doc[1]:
            self._doc = (pdf, page, total)
            self._doc_render()

    def _doc_render(self):
        from . import quicklook as ql
        pdf, page, total = self._doc
        self.pg_lbl.setText(tr('Страница {0} из {1}').format(page, total))
        self.pg_prev.setEnabled(page > 1)
        self.pg_next.setEnabled(page < total)
        self.pager.setVisible(True)
        w = max(320, self.width() * 2)
        self._later(lambda: ql.pdf_page(pdf, page, w), self._doc_image)

    def _doc_image(self, img):
        if img is not None and not img.isNull():
            pm = QPixmap.fromImage(img)
            self.visual.setCurrentWidget(self.image)
            self._set_pixmap(pm)

    def _media_rows(self, info):
        for k, v in (info or {}).items():
            self._row(k, v)

    def _archive(self, res):
        if not res:
            return
        (items, n), imgs = res
        files = [(a, b) for a, b in items if b is not None]
        total = sum(b for _a, b in files)
        self._row(tr('Внутри'), tr('{0} · {1} без сжатия').format(items_text(n), human_size(total)))
        while self.strip_lay.count():
            w = self.strip_lay.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        for i, img in enumerate(imgs[:6]):
            lb = QLabel()
            lb.setPixmap(QPixmap.fromImage(img).scaled(96, 96, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            lb.setAlignment(Qt.AlignCenter)
            lb.setFixedSize(100, 100)
            lb.setStyleSheet("background: rgba(127,127,127,0.12); border-radius: 8px;")
            self.strip_lay.addWidget(lb, i // 3, i % 3)
        self.strip.setVisible(bool(imgs))
        names = [a for a, _b in items[:12]]
        if names:
            more = n - len(names)
            self.arch_list.setText("\n".join(names) + (("\n" + tr('…и ещё {0}').format(more)) if more > 0 else ""))
            self.arch_list.show()

    def _tags_changed(self):
        self.tag_chips.set_paths(self.paths)

    def _update_note(self):
        from . import notes
        one = len(self.paths) == 1
        text = notes.store().get(self.paths[0]) if one else ""
        self.note_box.setVisible(bool(text))
        self.note_text.setText(text)
        self.note_add.setVisible(one and not text)

    def _edit_note(self):
        from . import notes
        if len(self.paths) == 1:
            notes.edit_dialog(self, self.paths[0])

    def _size_async(self, paths):
        lbl = self._row(tr('Размер'), tr('Подсчёт…'))
        cnt = self._row(tr('Содержит'), "…")
        # завершившиеся потоки можно отпустить; работающие держим, чтобы их не удалил сборщик мусора
        self._threads = {t for t in self._threads if t.isRunning()}
        th = FolderSizeThread(paths)
        self.size_thread = th
        self._threads.add(th)
        self._size_labels = ("\n".join(paths), lbl, cnt)
        th.result.connect(self._on_size)
        th.start()

    def _on_size(self, key, total, files, dirs, done):
        if not self._size_labels or self._size_labels[0] != key:
            return
        _k, lbl, cnt = self._size_labels
        try:
            lbl.setText(human_size(total) + ("" if done else "…"))
            cnt.setText(tr('файлов: {0}, папок: {1}').format(files, dirs))
        except RuntimeError:
            pass

    def _thumb_ready(self, path):
        if len(self.paths) == 1 and self.paths[0] == path and self.visual.currentWidget() is self.image:
            pm = thumbnails.loader().get(path, 512)
            if pm is not None:
                self._set_pixmap(pm)


class QuickLook(CsdDialog):
    """Быстрый просмотр (пробел), стрелками — к соседним файлам."""

    def __init__(self, paths, index, parent=None):
        super().__init__(parent)
        self.paths, self.index = paths, index
        self.setWindowTitle(tr('Быстрый просмотр'))
        self.resize(900, 640)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        self.stack = QStackedWidget()
        self.image = QLabel()
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        f = QFont("Monospace")
        f.setStyleHint(QFont.Monospace)
        self.text.setFont(f)
        self.stack.addWidget(self.image)
        self.stack.addWidget(self.text)
        lay.addWidget(self.stack, 1)
        bottom = QHBoxLayout()
        self.caption = QLabel()
        self.caption.setObjectName("Muted")
        bottom.addWidget(self.caption, 1)
        ob = QPushButton(tr('Открыть'))
        ob.setObjectName("Primary")
        ob.clicked.connect(lambda: (open_path(self.paths[self.index]), self.accept()))
        bottom.addWidget(ob)
        lay.addLayout(bottom)
        self._pm = None
        self.load()

    def load(self):
        p = self.paths[self.index]
        self._pm = None
        self.setWindowTitle(os.path.basename(p))
        try:
            size = os.path.getsize(p)
        except OSError:
            size = 0
        self.caption.setText(tr('{0} · {1} · {2} из {3} · ← → листать, пробел — закрыть').format(os.path.basename(p), human_size(size) if not os.path.isdir(p) else tr('папка'), self.index + 1, len(self.paths)))
        e = thumbnails.ext_of(p)
        if not os.path.isdir(p) and e in thumbnails.IMAGE_EXT:
            img = thumbnails.load_image_scaled(p, 2400)
            if not img.isNull():
                self._pm = QPixmap.fromImage(img)
        elif not os.path.isdir(p) and is_text(p):
            t = read_text(p, 512 * 1024)
            if t is not None:
                self.text.setPlainText(t)
                self.stack.setCurrentWidget(self.text)
                return
        if self._pm is None and not os.path.isdir(p):
            img = thumbnails.make_thumbnail(p, 1024)
            if not img.isNull():
                self._pm = QPixmap.fromImage(img)
        if self._pm is None:
            self._pm = big_icon(p, 256)
        self.stack.setCurrentWidget(self.image)
        self._fit()

    def _fit(self):
        if self._pm is None:
            return
        s = self.image.size()
        pm = self._pm
        if pm.width() > s.width() or pm.height() > s.height():
            pm = pm.scaled(s, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.image.setPixmap(pm)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key_Space, Qt.Key_Escape):
            self.accept()
        elif k in (Qt.Key_Right, Qt.Key_Down) and self.index < len(self.paths) - 1:
            self.index += 1
            self.load()
        elif k in (Qt.Key_Left, Qt.Key_Up) and self.index > 0:
            self.index -= 1
            self.load()
        elif k in (Qt.Key_Return, Qt.Key_Enter):
            open_path(self.paths[self.index])
            self.accept()
        else:
            super().keyPressEvent(e)
