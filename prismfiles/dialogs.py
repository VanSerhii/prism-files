# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Диалоги: свойства, массовое переименование, «Открыть с помощью», настройки."""
import os
import re
from datetime import datetime
import stat
import subprocess
import time

from PySide6.QtCore import Qt, QSize, Signal
from PySide6.QtGui import QIcon, QBrush, QColor
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
                               QPushButton, QCheckBox, QComboBox, QListWidget, QListWidgetItem,
                               QTabWidget, QWidget, QSpinBox, QTreeWidget, QTreeWidgetItem, QDialogButtonBox,
                               QRadioButton, QButtonGroup, QHeaderView,
                               QSlider, QScrollArea, QFrame, QToolButton, QStackedWidget)

from . import icons, tags
from .preview import FolderSizeThread, perm_string, owner_name, big_icon, TagChips
from .theme import theme
from .i18n import tr
from . import csd
from .csd import CsdDialog
from .utils import (human_size, mime_for, apps_for_mime, launch_app, default_app_id, APP_ID,
                    items_text)


class PropertiesDialog(CsdDialog):
    def __init__(self, paths, parent=None):
        super().__init__(parent)
        self.paths = paths
        self.setWindowTitle(tr('Свойства'))
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 12)
        tabs = QTabWidget()
        lay.addWidget(tabs)
        gen = QWidget()
        g = QGridLayout(gen)
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(8)
        g.setColumnStretch(1, 1)
        tabs.addTab(gen, tr('Общие'))
        single = len(paths) == 1
        p = paths[0]
        icon = QLabel()
        icon.setPixmap(big_icon(p, 56) if single else icons.svg_icon("copy", size=56).pixmap(56, 56))
        g.addWidget(icon, 0, 0)
        if single:
            self.name_edit = QLineEdit(os.path.basename(p))
            self.read_only = not os.access(os.path.dirname(p.rstrip("/")) or "/", os.W_OK)
            if self.read_only:
                # образ, CD, папка без права записи: имя показываем, но поменять его нельзя
                self.name_edit.setReadOnly(True)
                self.name_edit.setFrame(False)
                self.name_edit.setToolTip(tr('Только чтение'))
            g.addWidget(self.name_edit, 0, 1)
        else:
            g.addWidget(QLabel(f"<span style='font-weight:500'>{items_text(len(paths))}</span>"), 0, 1)
            self.name_edit = None
        row = [1]

        def add(label, value):
            a = QLabel(label)
            a.setObjectName("Muted")
            b = QLabel(value)
            b.setWordWrap(True)
            b.setTextInteractionFlags(Qt.TextSelectableByMouse)
            g.addWidget(a, row[0], 0, Qt.AlignRight | Qt.AlignTop)
            g.addWidget(b, row[0], 1)
            row[0] += 1
            return b

        if single:
            mime = mime_for(p)
            add(tr('Тип:'), tr('Папка') if os.path.isdir(p) else f"{mime.comment()} ({mime.name()})")
        add(tr('Расположение:'), os.path.dirname(p))
        self.size_lbl = add(tr('Размер:'), tr('Подсчёт…'))
        self.cnt_lbl = add(tr('Содержит:'), "…")
        if single and not os.path.isdir(p):
            # у одного файла строка «файлов: 1, папок: 0» ничего не говорит — прячем
            self.cnt_lbl.hide()
            it = g.itemAtPosition(row[0] - 1, 0)
            if it is not None and it.widget() is not None:
                it.widget().hide()
        if single:
            st = os.lstat(p)
            add(tr('Изменён:'), time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(st.st_mtime)))
            add(tr('Открыт:'), time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(st.st_atime)))
            if os.path.islink(p):
                add(tr('Ссылка на:'), os.readlink(p))
        lbl = QLabel(tr('Метки:'))
        lbl.setObjectName("Muted")
        g.addWidget(lbl, row[0], 0, Qt.AlignRight)
        chips = TagChips()
        chips.set_paths(paths)
        g.addWidget(chips, row[0], 1)
        row[0] += 1
        g.setRowStretch(row[0], 1)

        self.th = FolderSizeThread(paths)
        self.th.result.connect(self._size)
        self.th.start()

        # Права доступа
        self.perm_boxes = {}
        if single:
            pw = QWidget()
            pg = QGridLayout(pw)
            st = os.stat(p) if os.path.exists(p) else os.lstat(p)
            pg.addWidget(QLabel(tr('Владелец: <b>{0}</b>').format(owner_name(st.st_uid))), 0, 0, 1, 4)
            pg.addWidget(QLabel(tr('Текущие права: {0} ({1})').format(perm_string(st.st_mode), oct(st.st_mode & 0o777)[2:])), 1, 0, 1, 4)
            heads = ["", tr('Чтение'), tr('Запись'), tr('Выполнение') if not os.path.isdir(p) else tr('Вход в папку')]
            for c, h in enumerate(heads):
                pg.addWidget(QLabel(f"<span style='font-weight:500'>{h}</span>"), 2, c)
            for r, (who, title) in enumerate((("USR", tr('Владелец')), ("GRP", tr('Группа')), ("OTH", tr('Остальные')))):
                pg.addWidget(QLabel(title), 3 + r, 0)
                for c, kind in enumerate("RWX"):
                    bit = getattr(stat, f"S_I{kind}{who}")
                    cb = QCheckBox()
                    cb.setChecked(bool(st.st_mode & bit))
                    cb.setEnabled(st.st_uid == os.getuid() and not getattr(self, "read_only", False)
                                  and os.access(p, os.W_OK))
                    pg.addWidget(cb, 3 + r, 1 + c)
                    self.perm_boxes[bit] = cb
            pg.setRowStretch(7, 1)
            self.orig_mode = st.st_mode
            tabs.addTab(pw, tr('Права'))

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(tr('Применить'))
        bb.button(QDialogButtonBox.Cancel).setText(tr('Закрыть'))
        if getattr(self, "read_only", False):
            # только чтение: менять нечего (метки ставятся сразу щелчком) — остаётся одна «Закрыть»
            bb.button(QDialogButtonBox.Ok).hide()
            bb.button(QDialogButtonBox.Cancel).setDefault(True)
        bb.accepted.connect(self._apply)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _size(self, _k, total, files, dirs, done):
        # разделитель тысяч — только в числе байт; иначе «99,5 КБ» превращалось в «99 5 КБ»
        self.size_lbl.setText(tr('{0} ({1:,} байт)').format(human_size(total), total)
                              .replace(f"{total:,}", f"{total:,}".replace(",", " ")) + ("" if done else "…"))
        self.cnt_lbl.setText(tr('файлов: {0}, папок: {1}').format(files, dirs))

    def _apply(self):
        p = self.paths[0]
        try:
            if self.perm_boxes:
                mode = self.orig_mode & ~0o777
                for bit, cb in self.perm_boxes.items():
                    if cb.isChecked():
                        mode |= bit
                if mode != self.orig_mode:
                    os.chmod(p, stat.S_IMODE(mode))
            if self.name_edit is not None and not getattr(self, "read_only", False):
                new = self.name_edit.text().strip()
                if new and new != os.path.basename(p):
                    if "/" in new:
                        raise OSError(tr('Имя не может содержать «/»'))
                    dst = os.path.join(os.path.dirname(p), new)
                    if os.path.exists(dst):
                        raise OSError(tr('«{0}» уже существует').format(new))
                    os.rename(p, dst)
                    tags.store().moved(p, dst)
        except OSError as e:
            csd.warning(self, tr('Ошибка'), str(e.strerror or e))
            return
        self.accept()

    def done(self, r):
        self.th.stop()
        self.th.wait(1000)
        super().done(r)


def _mtime(p):
    try:
        return os.path.getmtime(p)
    except OSError:
        return 0


def exif_date(path):
    """Дата съёмки из EXIF (JPEG/TIFF), без сторонних библиотек. None — если нет."""
    import struct
    try:
        with open(path, "rb") as f:
            head = f.read(2)
            if head == b"\xff\xd8":                      # JPEG: ищем сегмент APP1 «Exif»
                while True:
                    m = f.read(4)
                    if len(m) < 4 or m[0] != 0xFF:
                        return None
                    ln = struct.unpack(">H", m[2:4])[0]
                    if m[1] == 0xE1:
                        data = f.read(ln - 2)
                        if data[:6] != b"Exif\0\0":
                            return None
                        tiff = data[6:]
                        break
                    if m[1] in (0xDA, 0xD9):
                        return None
                    f.seek(ln - 2, 1)
            elif head in (b"II", b"MM"):
                f.seek(0)
                tiff = f.read(256 * 1024)
            else:
                return None
        en = "<" if tiff[:2] == b"II" else ">"

        def ifd_entries(off):
            n = struct.unpack(en + "H", tiff[off:off + 2])[0]
            for k in range(n):
                e = off + 2 + k * 12
                yield struct.unpack(en + "HHI", tiff[e:e + 8]) + (e + 8,)

        def ascii_at(cnt, voff):
            o = struct.unpack(en + "I", tiff[voff:voff + 4])[0] if cnt > 4 else voff
            return tiff[o:o + cnt].rstrip(b"\0").decode("ascii", "ignore")

        found = {}
        first = struct.unpack(en + "I", tiff[4:8])[0]
        for tag, typ, cnt, voff in ifd_entries(first):
            if tag == 0x0132:
                found["dt"] = ascii_at(cnt, voff)
            elif tag == 0x8769:
                sub = struct.unpack(en + "I", tiff[voff:voff + 4])[0]
                for t2, _ty2, c2, v2 in ifd_entries(sub):
                    if t2 in (0x9003, 0x9004):
                        found.setdefault("orig", ascii_at(c2, v2))
        txt = found.get("orig") or found.get("dt")
        if not txt:
            return None
        return datetime.strptime(txt.strip()[:19], "%Y:%m:%d %H:%M:%S").timestamp()
    except Exception:  # noqa: BLE001
        return None


class BatchRenameDialog(CsdDialog):
    """Массовое переименование (как в Deepin): замена, добавление текста, шаблон с нумерацией."""

    def __init__(self, paths, parent=None):
        super().__init__(parent)
        self.paths = sorted(paths, key=lambda s: os.path.basename(s).lower())
        self.setWindowTitle(tr('Переименовать {0}').format(items_text(len(paths))))
        self.resize(780, 560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 12)
        self.mode = QComboBox()
        self.mode.addItems([tr('Заменить текст'), tr('Добавить текст'), tr('Шаблон с нумерацией'), tr('Регистр букв'),
                            tr('Дата съёмки (фото) или изменения'), tr('Регулярное выражение')])
        lay.addWidget(self.mode)
        grid = QGridLayout()
        self.a = QLineEdit()
        self.b = QLineEdit()
        self.pos = QComboBox()
        self.pos.addItems([tr('В начало'), tr('В конец (перед расширением)')])
        self.start = QSpinBox()
        self.start.setRange(0, 1000000)
        self.start.setValue(1)
        self.case = QComboBox()
        self.case.addItems([tr('строчные'), tr('ПРОПИСНЫЕ'), tr('Каждое Слово С Заглавной')])
        self.datefmt = QComboBox()
        for f in ("%Y-%m-%d %H-%M-%S", "%Y-%m-%d", "%Y%m%d_%H%M%S", "%d.%m.%Y %H-%M"):
            self.datefmt.addItem(datetime.now().strftime(f), f)
        self.date_keep = QCheckBox(tr('Оставить прежнее имя после даты'))
        self.order = QComboBox()
        self.order.addItems([tr('По имени'), tr('По дате съёмки / изменения')])
        self._dates = {}
        self._cur_path = ""
        self.la, self.lb, self.lc = QLabel(), QLabel(), QLabel()
        grid.addWidget(self.la, 0, 0)
        grid.addWidget(self.a, 0, 1)
        grid.addWidget(self.lb, 1, 0)
        grid.addWidget(self.b, 1, 1)
        grid.addWidget(self.pos, 1, 1)
        grid.addWidget(self.lc, 2, 0)
        grid.addWidget(self.start, 2, 1)
        grid.addWidget(self.case, 0, 1)
        grid.addWidget(self.datefmt, 0, 1)
        grid.addWidget(self.date_keep, 1, 1)
        self.lo = QLabel(tr('Порядок:'))
        grid.addWidget(self.lo, 3, 0)
        grid.addWidget(self.order, 3, 1)
        lay.addLayout(grid)
        opts = QHBoxLayout()
        self.keep_ext = QCheckBox(tr('Не менять расширение'))
        self.keep_ext.setChecked(True)
        opts.addWidget(self.keep_ext)
        self.auto_num = QCheckBox(tr('Совпадения — добавлять номер (2), (3)…'))
        self.auto_num.setToolTip(tr('Если два файла получают одинаковое имя или такое имя уже есть в папке'))
        opts.addWidget(self.auto_num)
        self.only_changed = QCheckBox(tr('Только изменяемые'))
        opts.addWidget(self.only_changed)
        opts.addStretch()
        lay.addLayout(opts)
        self.preview = QTreeWidget()
        self.preview.setHeaderLabels([tr('Было'), tr('Станет'), tr('Состояние')])
        self.preview.setRootIsDecorated(False)
        self.preview.setAlternatingRowColors(True)
        self.preview.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.preview.header().setSectionResizeMode(1, QHeaderView.Stretch)
        self.preview.header().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        lay.addWidget(self.preview, 1)
        self.summary = QLabel()
        self.summary.setObjectName("Muted")
        lay.addWidget(self.summary)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(tr('Переименовать'))
        bb.button(QDialogButtonBox.Cancel).setText(tr('Отмена'))
        bb.accepted.connect(self._apply)
        bb.rejected.connect(self.reject)
        self.ok = bb.button(QDialogButtonBox.Ok)
        lay.addWidget(bb)
        for w in (self.a, self.b):
            w.textChanged.connect(self._update)
        for w in (self.mode, self.pos, self.case, self.datefmt, self.order):
            w.currentIndexChanged.connect(self._update)
        self.date_keep.toggled.connect(self._update)
        self.start.valueChanged.connect(self._update)
        self.keep_ext.toggled.connect(self._update)
        self.auto_num.toggled.connect(self._update)
        self.only_changed.toggled.connect(self._update)
        self.result_pairs = []
        self._update()

    def _split(self, name):
        if not self.keep_ext.isChecked():
            return name, ""
        for ext in (".tar.gz", ".tar.bz2", ".tar.xz"):
            if name.lower().endswith(ext):
                return name[: -len(ext)], name[-len(ext):]
        base, ext = os.path.splitext(name)
        return base, ext

    def new_name(self, i, name):
        base, ext = self._split(name)
        m = self.mode.currentIndex()
        if m == 0:
            if self.a.text():
                base = base.replace(self.a.text(), self.b.text())
        elif m == 1:
            if self.pos.currentIndex() == 0:
                base = self.a.text() + base
            else:
                base = base + self.a.text()
        elif m == 2:
            pat = self.a.text() or tr('Файл ###')
            n = self.start.value() + i
            mm = re.search(r"#+", pat)
            if mm:
                base = pat[: mm.start()] + str(n).zfill(len(mm.group())) + pat[mm.end():]
            else:
                base = f"{pat} {n}"
        elif m == 3:
            c = self.case.currentIndex()
            base = base.lower() if c == 0 else base.upper() if c == 1 else base.title()
        elif m == 4:
            ts = self._date_of(self._cur_path)
            d = datetime.fromtimestamp(ts).strftime(self.datefmt.currentData() or "%Y-%m-%d")
            base = f"{d} {base}" if self.date_keep.isChecked() else d
        elif m == 5:
            if self.a.text():
                try:
                    base = re.sub(self.a.text(), self.b.text().replace("$", "\\"), base)
                except re.error:
                    return ""
        return base + ext

    def _date_of(self, p):
        if p not in self._dates:
            self._dates[p] = exif_date(p) or _mtime(p)
        return self._dates[p]

    def _ordered(self):
        if self.order.currentIndex() == 1:
            return sorted(self.paths, key=self._date_of)
        return self.paths

    def _update(self):
        m = self.mode.currentIndex()
        labels = [(tr('Найти:'), tr('Заменить на:'), None), (tr('Текст:'), tr('Куда:'), None),
                  (tr('Шаблон (# — номер):'), None, tr('Начать с:')), (tr('Регистр:'), None, None),
                  (tr('Формат даты:'), "", None), (tr('Выражение:'), tr('Заменить на ($1 — группа):'), None)][m]
        self.la.setText(labels[0])
        self.lb.setText(labels[1] or "")
        self.lc.setText(labels[2] or "")
        self.a.setVisible(m not in (3, 4))
        self.case.setVisible(m == 3)
        self.datefmt.setVisible(m == 4)
        self.date_keep.setVisible(m == 4)
        self.b.setVisible(m in (0, 5))
        self.pos.setVisible(m == 1)
        self.lb.setVisible(m in (0, 1, 5))
        self.start.setVisible(m == 2)
        self.lc.setVisible(m == 2)
        self.order.setVisible(m in (2, 4))
        self.lo.setVisible(m in (2, 4))
        if m == 2 and not self.a.text():
            self.a.setPlaceholderText(tr('Фото ###'))
        self.preview.clear()
        self.result_pairs = []
        names = set()
        moving = set(self.paths)
        n_change = n_same = n_bad = 0
        red, acc, muted = QColor("#e01b24"), QColor(theme.accent), QColor(theme.c["muted"])
        for i, p in enumerate(self._ordered()):
            old = os.path.basename(p)
            d_ = os.path.dirname(p)
            self._cur_path = p
            new = self.new_name(i, old)

            def taken(nm):
                full = os.path.join(d_, nm)
                return nm in names or (nm != old and os.path.exists(full) and full not in moving)
            if new and "/" not in new and taken(new) and (m == 4 or self.auto_num.isChecked()):
                b, e = self._split(new)
                k = 2
                while taken(f"{b} ({k}){e}"):
                    k += 1
                new = f"{b} ({k}){e}"
            if not new:
                state, bad = tr('пустое имя'), True
            elif "/" in new or new in (".", ".."):
                state, bad = tr('недопустимое имя'), True
            elif new in names:
                state, bad = tr('повторяется'), True
            elif taken(new):
                state, bad = tr('такое имя уже есть'), True
            elif new == old:
                state, bad = tr('без изменений'), False
            else:
                state, bad = tr('будет переименован'), False
            names.add(new)
            self.result_pairs.append((p, os.path.join(d_, new)))
            if bad:
                n_bad += 1
            elif new == old:
                n_same += 1
            else:
                n_change += 1
            if self.only_changed.isChecked() and not bad and new == old:
                continue
            it = QTreeWidgetItem([old, new, ("⚠ " if bad else "") + state])
            it.setToolTip(0, p)
            it.setForeground(1, QBrush(red if bad else acc if new != old else muted))
            it.setForeground(2, QBrush(red if bad else muted))
            if bad:
                f = it.font(2)
                f.setBold(True)
                it.setFont(2, f)
            self.preview.addTopLevelItem(it)
        ok = n_bad == 0 and n_change > 0
        txt = tr('Будет переименовано: {0} · без изменений: {1}').format(n_change, n_same)
        if n_bad:
            txt += " · " + tr('конфликтов: {0} — исправьте или включите «добавлять номер»').format(n_bad)
        else:
            txt += " · " + tr('всё можно отменить одним Ctrl+Z')
        self.summary.setText(txt)
        self.summary.setStyleSheet("color: #e01b24;" if n_bad else "")
        self.ok.setEnabled(ok)

    def _apply(self):
        pairs = [(a, b) for a, b in self.result_pairs if a != b]
        tmp = []
        try:
            # двухэтапно — на случай обмена именами
            for a, b in pairs:
                t = a + ".__rename_tmp__"
                os.rename(a, t)
                tmp.append((t, a, b))
            for t, a, b in tmp:
                os.rename(t, b)
                tags.store().moved(a, b)
        except OSError as e:
            for t, a, _b in tmp:
                if os.path.exists(t):
                    os.rename(t, a)
            csd.warning(self, tr('Ошибка'), str(e))
            return
        self.done_pairs = pairs
        self.accept()


class OpenWithDialog(CsdDialog):
    def __init__(self, paths, parent=None):
        super().__init__(parent)
        self.paths = paths
        mime = mime_for(paths[0])
        self.mime = mime
        self.setWindowTitle(tr('Открыть с помощью'))
        self.resize(420, 480)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(tr("Выберите приложение для <b>{0}</b><br><span style='color:{1}'>{2}</span>").format(os.path.basename(paths[0]), theme.c['muted'], mime.comment())))
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr('Поиск приложения…'))
        lay.addWidget(self.filter)
        self.list = QListWidget()
        self.list.setIconSize(QSize(28, 28))
        lay.addWidget(self.list, 1)
        self.all_cb = QCheckBox(tr('Показать все приложения'))
        lay.addWidget(self.all_cb)
        self.default_cb = QCheckBox(tr('Всегда открывать такие файлы этим приложением'))
        lay.addWidget(self.default_cb)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(tr('Открыть'))
        bb.button(QDialogButtonBox.Cancel).setText(tr('Отмена'))
        bb.accepted.connect(self._go)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.filter.textChanged.connect(self._fill)
        self.all_cb.toggled.connect(self._fill)
        self.list.itemDoubleClicked.connect(lambda _i: self._go())
        self._fill()

    def _fill(self):
        from .utils import _all_apps
        self.list.clear()
        apps = list(_all_apps().values()) if self.all_cb.isChecked() else apps_for_mime(self.mime)
        apps.sort(key=lambda a: a["name"].lower())
        default = default_app_id(self.mime.name())
        q = self.filter.text().lower()
        for a in apps:
            if q and q not in a["name"].lower():
                continue
            icon = QIcon.fromTheme(a["icon"]) if a["icon"] and not a["icon"].startswith("/") else QIcon(a["icon"])
            it = QListWidgetItem(icon, a["name"] + (tr('  (по умолчанию)') if a["id"] == default else ""))
            it.setData(Qt.UserRole, a)
            self.list.addItem(it)
            if a["id"] == default:
                self.list.setCurrentItem(it)
        if self.list.currentItem() is None and self.list.count():
            self.list.setCurrentRow(0)

    def _go(self):
        it = self.list.currentItem()
        if not it:
            return
        app = it.data(Qt.UserRole)
        if self.default_cb.isChecked():
            subprocess.run(["xdg-mime", "default", app["id"], self.mime.name()], capture_output=True)
        launch_app(app, self.paths)
        self.accept()


class ThemePicker(QWidget):
    """Сетка карточек-превью тем (набор зависит от стиля: Ubuntu или Linux Mint)."""
    changed = Signal(str)

    def __init__(self, current, skin, parent=None):
        super().__init__(parent)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(8)
        from PySide6.QtWidgets import QLayout, QSizePolicy
        # ширину задаёт окно, а не текущее число колонок (иначе сетка не сможет перестроиться уже)
        self.grid.setSizeConstraint(QLayout.SetNoConstraint)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._cols = 0
        self.group = QButtonGroup(self)
        self.group.buttonClicked.connect(lambda btn: self.changed.emit(btn.property("key")))
        self.set_skin(skin, current)

    def set_skin(self, skin, current=None):
        from .theme import THEMES, SKIN_THEMES, SKIN_DEFAULTS
        current = current if current is not None else self.value()
        for b in self.group.buttons():
            self.group.removeButton(b)
            b.deleteLater()
        light, dark = SKIN_DEFAULTS[skin]
        items = [("auto", tr('Как в системе'), None)] + [(k, THEMES[k][0], THEMES[k]) for k in SKIN_THEMES[skin]]
        found = False
        for i, (key, name, spec) in enumerate(items):
            b = QToolButton()
            b.setCheckable(True)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setText(tr(name))
            b.setIcon(QIcon(self._swatch(spec, THEMES, (THEMES[light], THEMES[dark]))))
            b.setIconSize(QSize(112, 70))
            b.setFixedSize(QSize(128, 104))
            b.setProperty("key", key)
            b.setStyleSheet("QToolButton { border: 2px solid transparent; border-radius: 12px; padding: 4px; }"
                            f"QToolButton:checked {{ border: 2px solid {theme.accent}; }}")
            if key == current:
                b.setChecked(True)
                found = True
            self.group.addButton(b)
        self._cols = 0
        self._reflow()
        if not found and self.group.buttons():
            self.group.buttons()[0].setChecked(True)

    def _reflow(self):
        """Столько колонок, сколько помещается по ширине — карточки не вылезают за край."""
        cols = max(2, (self.width() + 8) // 136) if self.width() > 50 else 4
        if cols == self._cols:
            return
        self._cols = cols
        btns = self.group.buttons()
        for b in btns:
            self.grid.removeWidget(b)
        for i, b in enumerate(btns):
            self.grid.addWidget(b, i // cols, i % cols, Qt.AlignLeft)
        for c in range(12):
            self.grid.setColumnStretch(c, 0)
        self.grid.setColumnStretch(cols, 1)
        # высоту задаём явно: в прокручиваемой странице настроек heightForWidth не всегда учитывается,
        # и на Qt 6.12 сетка карточек схлопывалась в пустую полоску
        rows = (len(btns) + cols - 1) // cols
        self.setMinimumHeight(rows * 112)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._reflow()

    def minimumSizeHint(self):
        return QSize(2 * 136, 104)

    def sizeHint(self):
        n = len(self.group.buttons()) or 1
        cols = self._cols or 4
        rows = (n + cols - 1) // cols
        return QSize(cols * 136, rows * 112)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        n = len(self.group.buttons()) or 1
        cols = max(2, (w + 8) // 136)
        return ((n + cols - 1) // cols) * 112

    def value(self):
        b = self.group.checkedButton()
        return b.property("key") if b else "auto"

    @staticmethod
    def _swatch(spec, themes, auto_pair=None):
        from PySide6.QtGui import QPixmap, QPainter, QColor, QPainterPath
        from PySide6.QtCore import QRectF
        pm = QPixmap(224, 140)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        def draw(c, acc, clip=None):
            path = QPainterPath()
            path.addRoundedRect(QRectF(2, 2, 220, 136), 16, 16)
            p.save()
            if clip is not None:
                p.setClipRect(clip)
            p.setClipPath(path, Qt.IntersectClip)
            p.fillRect(0, 0, 224, 140, QColor(c["window"]))
            p.fillRect(0, 0, 60, 140, QColor(c["sidebar"]))
            p.fillRect(60, 0, 164, 24, QColor(c["toolbar"]))
            p.fillRect(68, 32, 148, 100, QColor(c["base"]))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(acc))
            p.drawRoundedRect(QRectF(8, 14, 44, 10), 5, 5)
            p.setBrush(QColor(c["muted"]))
            for j in range(3):
                p.drawRoundedRect(QRectF(8, 34 + j * 16, 36, 7), 3.5, 3.5)
            for j in range(3):
                for i in range(3):
                    p.setBrush(QColor(acc) if (i + j) % 3 == 0 else QColor(c["bar_bg"]))
                    p.drawRoundedRect(QRectF(80 + i * 46, 42 + j * 30, 34, 22), 5, 5)
            p.restore()
        if spec is None:
            from PySide6.QtCore import QRect
            lt, dk = auto_pair or (themes["light"], themes["dark"])
            draw(lt[1], lt[3], QRect(0, 0, 112, 140))
            draw(dk[1], dk[3], QRect(112, 0, 112, 140))
        else:
            draw(spec[1], spec[3])
        p.setPen(QColor(0, 0, 0, 40))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(2, 2, 220, 136), 16, 16)
        p.end()
        return pm


def pick_color(parent, initial="#3584e4", title=None):
    """Полная палитра: спектр, оттенок/насыщенность/яркость, RGB и HEX. Возвращает '#rrggbb' или None."""
    from PySide6.QtWidgets import QColorDialog
    from PySide6.QtGui import QColor
    dlg = QColorDialog(QColor(initial if isinstance(initial, str) and initial.startswith("#") else "#3584e4"),
                       parent.window() if parent else None)
    dlg.setOption(QColorDialog.DontUseNativeDialog, True)
    dlg.setWindowTitle(title or tr('Выбор цвета'))
    if dlg.exec():
        c = dlg.currentColor()
        if c.isValid():
            return c.name()
    return None


_RAINBOW = ("qconicalgradient(cx:0.5, cy:0.5, angle:0, stop:0 #ff3b30, stop:0.17 #ff9500, stop:0.33 #ffcc00, "
            "stop:0.5 #34c759, stop:0.67 #00c7be, stop:0.83 #5856d6, stop:1 #ff3b30)")


def _custom_chip(color, text_color):
    """Кружок «свой цвет»: радуга, пока цвет не выбран, иначе выбранный цвет в радужном ободке."""
    from PySide6.QtWidgets import QRadioButton
    b = QRadioButton()
    b.setToolTip(tr('Свой цвет…'))
    _style_custom_chip(b, color, text_color)
    return b


def _style_custom_chip(b, color, text_color):
    if color:
        bg = (f"qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5, stop:0 {color}, stop:0.62 {color}, "
              f"stop:0.66 #ffffff, stop:0.72 #ffffff, stop:0.76 #ff9500, stop:0.88 #34c759, stop:1 #5856d6)")
    else:
        bg = _RAINBOW
    b.setStyleSheet(
        f"QRadioButton::indicator {{ width: 22px; height: 22px; border-radius: 11px; background: {bg};"
        f" border: 2px solid transparent; }}"
        f"QRadioButton::indicator:checked {{ border: 3px solid {text_color}; }}")


class ColorChips(QWidget):
    """Ряд цветных кружков. items: [(подсказка, значение, цвет для показа или None — «как в системе»)]."""
    changed = Signal()

    def __init__(self, items, current, parent=None, custom=True):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.group = QButtonGroup(self)
        self.group.buttonClicked.connect(self._clicked)
        self.custom_btn = None
        known = {v for _t, v, _c in items}
        for tip, value, col in items:
            b = QRadioButton()
            b.setToolTip(tip)
            if col is None:
                bg = ("qconicalgradient(cx:0.5, cy:0.5, angle:0, stop:0 #3b82f6, stop:0.25 #30a46c, "
                      "stop:0.5 #f5b301, stop:0.75 #e5484d, stop:1 #3b82f6)")
            else:
                bg = col
            b.setStyleSheet(
                f"QRadioButton::indicator {{ width: 22px; height: 22px; border-radius: 11px; background: {bg};"
                f" border: 2px solid transparent; }}"
                f"QRadioButton::indicator:checked {{ border: 3px solid {theme.c['text']}; }}")
            b.setProperty("value", value)
            b.setChecked(value == current)
            self.group.addButton(b)
            row.addWidget(b)
        if custom:
            own = current if isinstance(current, str) and current.startswith("#") and current not in known else ""
            self.custom_btn = _custom_chip(own, theme.c['text'])
            self.custom_btn.setProperty("value", own)
            self.custom_btn.setChecked(bool(own))
            self.group.addButton(self.custom_btn)
            row.addWidget(self.custom_btn)
        row.addStretch()

    def _clicked(self, b):
        if b is self.custom_btn:
            col = pick_color(self, b.property("value") or theme.accent)
            if col:
                b.setProperty("value", col)
                _style_custom_chip(b, col, theme.c['text'])
            elif not b.property("value"):
                # отмена без выбранного ранее цвета — вернуть прежний выбор
                b.setChecked(False)
                for o in self.group.buttons():
                    if o is not b and o.property("value") == self._last:
                        o.setChecked(True)
                return
        self._last = self.value()
        self.changed.emit()

    _last = ""

    def value(self):
        b = self.group.checkedButton()
        return b.property("value") if b else ""


class AccentPicker(QWidget):
    """Кружки акцентных цветов; первый — «как в системе»."""
    changed = Signal()

    def __init__(self, current, skin, parent=None):
        super().__init__(parent)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.group = QButtonGroup(self)
        self.group.buttonClicked.connect(self._clicked)
        self.custom = None
        self.custom_btn = None
        self.set_skin(skin, current)

    def _clicked(self, b):
        if b is self.custom_btn:
            col = pick_color(self, self.custom or b.property("value") or theme.accent, tr('Акцентный цвет:').rstrip(':'))
            if col:
                self.custom = col
                b.setProperty("value", col)
                _style_custom_chip(b, col, theme.c['text'])
            elif not (self.custom or b.property("value")):
                b.setChecked(False)
                return
            else:
                self.custom = self.custom or b.property("value")
        else:
            self.custom = None
        self.changed.emit()

    def set_skin(self, skin, current=None):
        from .theme import SKIN_ACCENTS, system_accent
        current = current if current is not None else self.value()
        self.custom_btn = None
        while self.row.count():
            it = self.row.takeAt(0)
            if it.widget():
                self.group.removeButton(it.widget())
                it.widget().deleteLater()
        sys_acc = system_accent(skin)
        items = [(tr('Как в системе'), "auto", sys_acc)] + [(n, c, c) for n, c in SKIN_ACCENTS[skin]]
        found = False
        for name, value, col in items:
            b = QRadioButton()
            b.setToolTip(name)
            bg = col if value != "auto" else (
                f"qconicalgradient(cx:0.5, cy:0.5, angle:0, stop:0 {col}, stop:0.5 {col}, "
                f"stop:0.51 {theme.c['bar_bg']}, stop:1 {theme.c['bar_bg']})")
            b.setStyleSheet(
                f"QRadioButton::indicator {{ width: 22px; height: 22px; border-radius: 11px; background: {bg};"
                f" border: 2px solid transparent; }}"
                f"QRadioButton::indicator:checked {{ border: 3px solid {theme.c['text']}; }}")
            b.setProperty("value", value)
            if value == current:
                b.setChecked(True)
                found = True
            self.group.addButton(b)
            self.row.addWidget(b)
        own = current if not found and isinstance(current, str) and current.startswith("#") else ""
        self.custom_btn = _custom_chip(own, theme.c['text'])
        self.custom_btn.setProperty("value", own)
        self.group.addButton(self.custom_btn)
        self.row.addWidget(self.custom_btn)
        self.row.addStretch()
        if not found:
            if own:
                self.custom = own  # свой цвет из полной палитры
                self.custom_btn.setChecked(True)
            elif self.group.buttons():
                self.group.buttons()[0].setChecked(True)

    def set_value(self, value):
        for b in self.group.buttons():
            if b.property("value") == value:
                b.setChecked(True)
                self.custom = None
                return
        self.custom = value
        if self.custom_btn is not None and isinstance(value, str) and value.startswith("#"):
            self.custom_btn.setProperty("value", value)
            _style_custom_chip(self.custom_btn, value, theme.c['text'])
            self.custom_btn.setChecked(True)
            return
        cb = self.group.checkedButton()
        if cb:
            self.group.setExclusive(False)
            cb.setChecked(False)
            self.group.setExclusive(True)

    def value(self):
        if self.custom:
            return self.custom
        b = self.group.checkedButton()
        return b.property("value") if b else "auto"


class Switch(QCheckBox):
    """Переключатель-«таблетка» как в GNOME и Cinnamon."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(46, 26)
        self.setCursor(Qt.PointingHandCursor)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _e):
        from PySide6.QtGui import QPainter, QColor
        from PySide6.QtCore import QRectF
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        r = QRectF(1, 1, self.width() - 2, self.height() - 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.accent if on else theme.c["bar_bg"]))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 6
        x = r.right() - d - 3 if on else r.left() + 3
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QRectF(x, r.top() + 3, d, d))
        p.end()


class PrefGroup(QWidget):
    """Группа настроек в стиле GNOME: заголовок и карточка со строками."""

    def __init__(self, title=None, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.title = title or ""
        self.entries = []          # (разделитель, строка, текст для поиска) — для поиска в настройках
        if title:
            t = QLabel(title)
            t.setObjectName("PrefGroupTitle")
            lay.addWidget(t)
        self.card = QFrame()
        self.card.setObjectName("PrefCard")
        self.rows = QVBoxLayout(self.card)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(0)
        lay.addWidget(self.card)

    def _sep(self):
        if self.rows.count():
            line = QFrame()
            line.setObjectName("PrefSep")
            line.setFixedHeight(1)
            self.rows.addWidget(line)
            return line
        return None

    def filter(self, query, show_all=False):
        """Показать только строки, где есть искомое слово; вернуть, осталось ли что-то видно."""
        q = query.lower()
        any_shown = False
        for sep, row, text in self.entries:
            ok = show_all or not q or q in text or q in self.title.lower()
            row.setVisible(ok)
            if sep is not None:
                sep.setVisible(ok and any_shown)
            any_shown = any_shown or ok
        self.setVisible(any_shown)
        return any_shown

    def add_row(self, title, subtitle=None, widget=None, stretch_widget=False, below=False):
        """below=True — широкий элемент (ряд цветов) ставится под подписью, а не справа от неё,
        чтобы строка не вылезала за край окна."""
        sep = self._sep()
        row = QWidget()
        self.entries.append((sep, row, (title + " " + (subtitle or "")).lower()))
        h = QHBoxLayout() if below else QHBoxLayout(row)
        if below:
            outer = QVBoxLayout(row)
            outer.setContentsMargins(14, 10, 14, 12)
            outer.setSpacing(8)
            outer.addLayout(h)
            h.setContentsMargins(0, 0, 0, 0)
        else:
            h.setContentsMargins(14, 10, 14, 10)
        h.setSpacing(16)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("PrefTitle")
        t.setWordWrap(True)
        texts.addWidget(t)
        if subtitle:
            st = QLabel(subtitle)
            st.setObjectName("Muted")
            st.setWordWrap(True)
            texts.addWidget(st)
        t.setMinimumWidth(140)
        h.addLayout(texts, 1)
        if widget is not None:
            if isinstance(widget, QHBoxLayout):
                holder = QWidget()
                holder.setLayout(widget)
                widget = holder
            if isinstance(widget, QComboBox):
                # список может сжиматься — иначе длинное значение раздвигает окно
                widget.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                widget.setMinimumContentsLength(16)
            if below:
                outer.addWidget(widget)
            else:
                h.addWidget(widget, 1 if stretch_widget else 0, Qt.AlignVCenter)
        self.rows.addWidget(row)
        return row

    def add_widget(self, widget, keywords=""):
        sep = self._sep()
        box = QWidget()
        self.entries.append((sep, box, keywords.lower()))
        v = QVBoxLayout(box)
        v.setContentsMargins(14, 12, 14, 12)
        v.addWidget(widget)
        self.rows.addWidget(box)


def _dir_size(path, limit=20000):
    """Размер папки (быстро: не больше limit файлов)."""
    total, n = 0, 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_size
            except OSError:
                pass
            n += 1
            if n >= limit:
                return total
    return total


class SettingsHero(QFrame):
    """Шапка раздела настроек: цветная плитка, название, пояснение и «схема» — настоящие данные этого
    компьютера (карточки с числами или цепочка «система → сеанс → …»)."""

    def __init__(self, color, icon, title, desc, facts=(), flow=(), parent=None):
        super().__init__(parent)
        self.setObjectName("SettingsHero")
        c = QColor(color)
        r, g, b = c.red(), c.green(), c.blue()
        self.setStyleSheet(
            f"#SettingsHero {{ border-radius: 16px; border: 1px solid rgba({r},{g},{b},0.35); "
            f"background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba({r},{g},{b},0.26), "
            f"stop:1 rgba({r},{g},{b},0.05)); }}"
            f"#HeroFact {{ border-radius: 10px; background: rgba({r},{g},{b},0.14); }}"
            f"#HeroValue {{ font-size: 16px; font-weight: 600; }}"
            f"#HeroFlow {{ border-radius: 9px; padding: 4px 10px; background: rgba({r},{g},{b},0.16); }}"
            f"#HeroArrow {{ color: rgba({r},{g},{b},0.9); font-weight: 600; }}")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(14)
        top = QHBoxLayout()
        top.setSpacing(16)
        pic = QLabel()
        pic.setPixmap(icons.tile_icon(icon, color, 52).pixmap(QSize(52, 52)))
        pic.setFixedSize(52, 52)
        top.addWidget(pic, 0, Qt.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        t = QLabel(title)
        t.setObjectName("HeroTitle")
        texts.addWidget(t)
        d = QLabel(desc)
        d.setObjectName("Muted")
        d.setWordWrap(True)
        texts.addWidget(d)
        top.addLayout(texts, 1)
        outer.addLayout(top)
        self.fact_labels = []
        if facts:
            row = QHBoxLayout()
            row.setSpacing(10)
            for caption, value in facts:
                card = QFrame()
                card.setObjectName("HeroFact")
                v = QVBoxLayout(card)
                v.setContentsMargins(12, 8, 12, 8)
                v.setSpacing(0)
                val = QLabel(str(value))
                val.setObjectName("HeroValue")
                val.setWordWrap(True)          # в узком окне переносится, а не обрезается
                cap = QLabel(caption)
                cap.setObjectName("Muted")
                cap.setWordWrap(True)
                v.addWidget(val)
                v.addWidget(cap)
                row.addWidget(card, 1)
                self.fact_labels.append(val)
            outer.addLayout(row)
        if flow:
            row = QHBoxLayout()
            row.setSpacing(6)
            for i, step in enumerate(flow):
                if i:
                    a = QLabel("→")
                    a.setObjectName("HeroArrow")
                    row.addWidget(a)
                s = QLabel(step)
                s.setObjectName("HeroFlow")
                row.addWidget(s)
            row.addStretch()
            outer.addLayout(row)


class SettingsDialog(CsdDialog):
    """Настройки: слева разделы, справа карточки с параметрами (как «Параметры» GNOME)."""

    def __init__(self, settings, parent=None, live_preview=None, start_page=None):
        super().__init__(parent)
        self.s = dict(settings)
        self.orig = dict(settings)
        self.live_preview = live_preview
        self.setWindowTitle(tr('Настройки'))
        self.setMinimumSize(820, 560)
        scr = (parent.screen() if parent is not None else None)
        avail = scr.availableGeometry() if scr is not None else None
        w, h = 1000, 720
        if avail is not None:
            w, h = min(w, avail.width() - 60), min(h, avail.height() - 60)
        self.resize(w, h)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(1, 0, 1, 1)
        outer.setSpacing(0)

        side = QFrame()
        side.setObjectName("SettingsSide")
        side.setFixedWidth(270)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(10, 12, 10, 10)
        sv.setSpacing(8)
        self.search = QLineEdit()
        self.search.setObjectName("SettingsSearch")
        self.search.setPlaceholderText(tr('Поиск в настройках'))
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icons.svg_icon("search"), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(self._filter)
        sv.addWidget(self.search)
        self.nav = QListWidget()
        self.nav.setObjectName("SettingsNav")
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.setTextElideMode(Qt.ElideRight)
        self.nav.setIconSize(QSize(26, 26))
        sv.addWidget(self.nav, 1)
        self.nothing = QLabel(tr('Ничего не найдено'))
        self.nothing.setObjectName("Muted")
        self.nothing.setAlignment(Qt.AlignCenter)
        self.nothing.hide()
        sv.addWidget(self.nothing)
        outer.addWidget(side)
        self._page_info = []        # (пункт списка, название, слова для поиска, группы настроек)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        outer.addLayout(right, 1)
        self.pages = QStackedWidget()
        right.addWidget(self.pages, 1)
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)

        def page(title, icon, color, desc, facts=(), flow=(), keywords=""):
            w = QWidget()
            v = QVBoxLayout(w)
            v.setContentsMargins(28, 22, 28, 22)
            v.setSpacing(22)
            v.addWidget(SettingsHero(color, icon, title, desc, facts, flow))
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setFrameShape(QFrame.NoFrame)
            sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)   # всё помещается по ширине
            sc.setWidget(w)
            w.setAutoFillBackground(False)
            self.pages.addWidget(sc)
            item = QListWidgetItem(icons.tile_icon(icon, color, 26), title, self.nav)
            item.setSizeHint(QSize(0, 44))
            self._page_info.append((item, title, (title + " " + desc + " " + keywords).lower(), w))
            return v

        from .utils import detect_distro
        from .i18n import LANGUAGES, system_language

        def yes_no(flag, yes, no):
            return yes if flag else no

        from .theme import THEMES
        names = dict(LANGUAGES)
        lang_name = names.get(self.s.get("language", "auto"), names.get(system_language(), "English"))
        theme_key = self.s.get("theme", "auto")
        theme_name = tr('Авто') if theme_key == "auto" else THEMES[theme_key][0] if theme_key in THEMES \
            else theme_key

        # ---------- Оформление ----------
        v = page(tr('Оформление'), "palette", "#9141ac",
                 tr('Язык, тема, цвета и прозрачность. Изменения видны сразу, пока окно настроек открыто.'),
                 facts=[(tr('Язык:').rstrip(':'), lang_name), (tr('Тема:').rstrip(':'), theme_name),
                        (tr('Прозрачность окна:').rstrip(':'), f"{int(self.s.get('window_opacity', 1.0) * 100)}%")],
                 keywords="theme color colour accent language opacity")
        g = PrefGroup()
        from .flags import flag_icon
        self.lang = QComboBox()
        self.lang.setIconSize(QSize(24, 16))
        sys_name = dict(LANGUAGES).get(system_language(), "English")
        self.lang.addItem(flag_icon(system_language()), tr('Как в системе ({0})').format(sys_name), "auto")
        for code, name in LANGUAGES:
            self.lang.addItem(flag_icon(code), name, code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(self.s.get("language", "auto"))))
        g.add_row(tr('Язык:').rstrip(':'), None, self.lang)
        self.skin = QComboBox()
        auto_name = "Linux Mint" if detect_distro() == "mint" else "Ubuntu"
        self.skin.addItem(tr('Авто ({0})').format(auto_name), "auto")
        self.skin.addItem("Ubuntu", "ubuntu")
        self.skin.addItem("Linux Mint", "mint")
        self.skin.setCurrentIndex(max(0, self.skin.findData(self.s.get("skin", "auto"))))
        self.skin.currentIndexChanged.connect(self._skin_changed)
        g.add_row(tr('Стиль интерфейса:').rstrip(':'), None, self.skin)
        v.addWidget(g)

        g = PrefGroup(tr('Тема:').rstrip(':'))
        self.theme_picker = ThemePicker(self.s.get("theme", "auto"), self._skin_value())
        self.theme_picker.changed.connect(self._theme_changed)
        g.add_widget(self.theme_picker, tr('Тема:') + " theme dark light")
        v.addWidget(g)

        g = PrefGroup()
        self.accent_picker = AccentPicker(self.s.get("accent", "auto"), self._skin_value())
        self.accent_picker.changed.connect(self._preview)
        g.add_row(tr('Акцентный цвет:').rstrip(':'), None, self.accent_picker, below=True)
        from .foldercolors import COLORS as FOLDER_COLORS
        self.folder_color = ColorChips([(tr('Как в системе'), "", None), (tr('Акцентный цвет:').rstrip(':'), "accent", theme.accent)]
                                       + [(n, c, c) for n, c in FOLDER_COLORS], self.s.get("folder_color", ""))
        self.folder_color.changed.connect(self._preview)
        g.add_row(tr('Цвет папок'), tr('Отдельной папке цвет можно задать в её контекстном меню.'), self.folder_color,
                  below=True)
        self.win_op, self.win_op_lbl = self._slider(int(self.s.get("window_opacity", 1.0) * 100), live=True)
        g.add_row(tr('Прозрачность окна:').rstrip(':'),
                  tr('100% — непрозрачно. Список файлов и карточки остаются плотнее панелей, чтобы текст читался.'),
                  self._slider_row(self.win_op, self.win_op_lbl), stretch_widget=True)
        self.menu_op, self.menu_op_lbl = self._slider(int(self.s.get("menu_opacity", 1.0) * 100), live=False)
        g.add_row(tr('Прозрачность меню:').rstrip(':'), None, self._slider_row(self.menu_op, self.menu_op_lbl),
                  stretch_widget=True)
        v.addWidget(g)
        v.addStretch()

        # ---------- Поведение ----------
        thumbs_dir = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "thumbnails")
        v = page(tr('Поведение'), "settings", "#3584e4",
                 tr('Что показывать в папках, как запускаться и о чём спрашивать.'),
                 facts=[(tr('Миниатюры занимают'), human_size(_dir_size(thumbs_dir))),
                        (tr('Скрытые файлы'), yes_no(self.s.get("show_hidden", False), tr('показываются'),
                                                     tr('скрыты'))),
                        (tr('Вкладки при запуске'), yes_no(self.s.get("restore_tabs", True), tr('восстанавливаются'),
                                                           tr('не восстанавливаются')))],
                 keywords="hidden thumbnails tabs trash updates")
        g = PrefGroup()
        self.hidden = Switch()
        self.hidden.setChecked(self.s.get("show_hidden", False))
        self.thumbs = Switch()
        self.thumbs.setChecked(self.s.get("thumbnails", True))
        self.restore = Switch()
        self.restore.setChecked(self.s.get("restore_tabs", True))
        self.confirm = Switch()
        self.confirm.setChecked(self.s.get("confirm_trash", False))
        self.updates = Switch()
        self.updates.setChecked(self.s.get("check_updates", True))
        self.gallery = Switch()
        self.gallery.setChecked(self.s.get("auto_gallery", True))
        self.anims = Switch()
        self.anims.setChecked(self.s.get("animations", True))
        self.hover_acts = Switch()
        self.hover_acts.setChecked(self.s.get("hover_actions", True))
        for cb, text in ((self.hidden, tr('Показывать скрытые файлы')),
                         (self.thumbs, tr('Миниатюры изображений, видео и PDF')),
                         (self.gallery, tr('Папки с фотографиями — галереей')),
                         (self.anims, tr('Плавные переходы между папками')),
                         (self.hover_acts, tr('Кнопки «в избранное», «отправить» и «ещё» на значках при наведении')),
                         (self.restore, tr('Восстанавливать вкладки при запуске')),
                         (self.confirm, tr('Спрашивать перед перемещением в корзину')),
                         (self.updates, tr('Проверять обновления раз в день'))):
            g.add_row(text, None, cb)
        v.addWidget(g)
        v.addStretch()

        # ---------- Боковая панель ----------
        from .quickaccess import QuickAccessEditor
        from .widgets import default_quick_access
        v = page(tr('Боковая панель'), "sidebar", "#2190a4",
                 tr('Места быстрого доступа и разделы панели слева: порядок, видимость, свои папки.'),
                 facts=[(tr('Мест в быстром доступе'), len(self.s.get("quick_access") or default_quick_access())),
                        (tr('Скрытых разделов'), len(self.s.get("sidebar_hidden", [])))],
                 keywords="sidebar quick access favorites")
        self.sidebar_page = self.pages.count() - 1
        self.qa_editor = QuickAccessEditor(self.s.get("quick_access") or default_quick_access(),
                                           set(self.s.get("sidebar_hidden", [])))
        v.addWidget(self.qa_editor)
        v.addStretch()

        # ---------- Клавиши ----------
        from . import shortcuts as _sc
        own = self.s.get("shortcuts", {}) or {}
        changed = sum(1 for sid in own if sid in _sc.BY_ID and list(own[sid]) != list(_sc.BY_ID[sid][3]))
        v = page(tr('Клавиши'), "keyboard", "#5e5c64",
                 tr('Сочетания клавиш для действий программы. Нажмите на сочетание, чтобы назначить своё.'),
                 facts=[(tr('Действий с клавишами'), len(_sc.REGISTRY)), (tr('Изменено вами'), changed)],
                 keywords="keys keyboard shortcuts hotkeys " + " ".join(tr(r[2]) for r in _sc.REGISTRY))
        self.keys_page = self.pages.count() - 1
        from .keysedit import KeysEditor
        self.keys_editor = KeysEditor(self.s)
        v.addWidget(self.keys_editor)
        v.addStretch()

        # ---------- Система ----------
        from PySide6.QtCore import qVersion
        os_name = ""
        try:
            with open("/etc/os-release", encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("PRETTY_NAME="):
                        os_name = line.split("=", 1)[1].strip().strip('"')
        except OSError:
            pass
        desk = (os.environ.get("XDG_CURRENT_DESKTOP") or "").split(":")[-1] or "?"
        session = (os.environ.get("XDG_SESSION_TYPE") or "?").capitalize().replace("X11", "X11")
        cache_dir = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "prism-files")
        v = page(tr('Система'), "computer", "#e66100",
                 tr('Как программа работает в вашей системе: графика, заголовок окна, корзина в доке.'),
                 facts=[(tr('Кэш и журналы программы'), human_size(_dir_size(cache_dir)))],
                 flow=[x for x in (os_name or detect_distro().capitalize(), desk, session, "Qt " + str(qVersion()),
                                   "Prism Files") if x],
                 keywords="wayland x11 titlebar trash dock system")
        g = PrefGroup()
        self.platform = QComboBox()
        self.platform.addItem(tr('Как в системе'), "auto")
        self.platform.addItem("Wayland", "wayland")
        self.platform.addItem("X11 (XWayland)", "x11")
        self.platform.setCurrentIndex(max(0, self.platform.findData(self.s.get("platform", "auto"))))
        g.add_row(tr('Графическая система:').rstrip(':'),
                  tr('В Ubuntu 24.04 (GNOME 46) файлы из окон X11 нельзя перетащить в обычные программы, поэтому по умолчанию используется Wayland. Изменение вступит в силу после перезапуска.'),
                  self.platform)
        self.titlebar = QComboBox()
        self.titlebar.addItem(tr('Как в системе'), "auto")
        self.titlebar.addItem(tr('Встроенный, в цвет темы'), "csd")
        self.titlebar.addItem(tr('Системный'), "native")
        self.titlebar.setCurrentIndex(max(0, self.titlebar.findData(self.s.get("titlebar", "auto"))))
        g.add_row(tr('Заголовок окна:').rstrip(':'), tr('Авто (встроенный в Ubuntu, системный в Linux Mint)'),
                  self.titlebar)
        v.addWidget(g)
        # --- системная корзина
        from .utils import TRASH_DOCK_KEYS, TRASH_DESKTOP_KEYS, first_available_key, system_file_manager, \
            default_app_id as _def_app
        g = PrefGroup(tr('Системная корзина'))
        self.trash_dock = first_available_key(TRASH_DOCK_KEYS)
        self.trash_desk = first_available_key(TRASH_DESKTOP_KEYS)
        self.trash_dock_sw = self.trash_desk_sw = None
        if self.trash_dock:
            self.trash_dock_sw = Switch()
            self.trash_dock_sw.setChecked(self.trash_dock[2])
            g.add_row(tr('Показывать корзину в доке'), None, self.trash_dock_sw)
        if self.trash_desk:
            self.trash_desk_sw = Switch()
            self.trash_desk_sw.setChecked(self.trash_desk[2])
            g.add_row(tr('Показывать корзину на рабочем столе'), None, self.trash_desk_sw)
        self.sys_fm = system_file_manager()
        self.trash_open = QComboBox()
        self.trash_open.addItem(tr('Системным файловым менеджером (рекомендуется)'), self.sys_fm or "")
        self.trash_open.addItem("Prism Files", APP_ID + ".desktop")
        cur = _def_app("x-scheme-handler/trash")
        self.trash_open.setCurrentIndex(1 if cur == APP_ID + ".desktop" else 0)
        self.trash_open.setProperty("initial", self.trash_open.currentData())
        if not self.sys_fm:
            self.trash_open.setItemText(0, tr('Системным файловым менеджером'))
        g.add_row(tr('Чем открывать корзину из дока'),
                  tr('Значок корзины в доке Ubuntu рассчитан на «Файлы» (Nautilus): с другой программой он '
                     'открывается только один раз до повторного входа в систему. Корзина Prism Files всегда '
                     'доступна в боковой панели.'), self.trash_open)
        if not (self.trash_dock or self.trash_desk):
            g.add_row(tr('Значок корзины в доке и на рабочем столе'),
                      tr('В этой системе такие настройки не найдены.'))
        v.addWidget(g)
        v.addStretch()

        # ---------- Программы по умолчанию ----------
        from .utils import DEFAULT_CATEGORIES, apps_for_mime_names, reload_apps, _all_apps
        reload_apps()
        assigned = sum(1 for _t, mimes in DEFAULT_CATEGORIES if default_app_id(mimes[0]))
        v = page(tr('Программы по умолчанию'), "open", "#26a269",
                 tr('Какой программой открывать файлы каждого типа. Меняется для всей системы — так же, как в «Параметрах» Ubuntu и Linux Mint.'),
                 facts=[(tr('Типов файлов'), len(DEFAULT_CATEGORIES)), (tr('Программа назначена'), assigned)],
                 keywords="default applications open with mime")
        g = PrefGroup()
        self.default_boxes = []
        for title, mimes in DEFAULT_CATEGORIES:
            box = QComboBox()
            box.setIconSize(QSize(18, 18))
            box.setMinimumWidth(220)
            current = default_app_id(mimes[0])
            # для корзины подходят любые файловые менеджеры (не все объявляют схему trash:)
            apps = apps_for_mime_names(mimes + (["inode/directory"] if "x-scheme-handler/trash" in mimes else []))
            if current and not any(a["id"] == current for a in apps):
                extra = _all_apps().get(current)
                if extra:
                    apps.insert(0, extra)
            if not apps:
                box.addItem(tr('Нет подходящих программ'), None)
                box.setEnabled(False)
            for a in apps:
                icon = QIcon.fromTheme(a["icon"]) if a["icon"] and not a["icon"].startswith("/") else QIcon(a["icon"])
                box.addItem(icon, a["name"], a["id"])
            if current:
                i = box.findData(current)
                if i >= 0:
                    box.setCurrentIndex(i)
            elif apps:
                box.insertItem(0, tr('— не выбрано —'), None)
                box.setCurrentIndex(0)
            box.setProperty("initial", box.currentData())
            g.add_row(title, None, box)
            self.default_boxes.append((box, mimes))
        v.addWidget(g)
        v.addStretch()

        self.nav.setCurrentRow({"sidebar": self.sidebar_page, "keys": self.keys_page}.get(start_page, 0))
        bar = QHBoxLayout()
        bar.setContentsMargins(20, 10, 20, 14)
        bar.addStretch()
        cancel = QPushButton(tr('Отмена'))
        cancel.clicked.connect(self.reject)
        save = QPushButton(tr('Сохранить'))
        save.setObjectName("Primary")
        save.setDefault(True)
        save.clicked.connect(self._save)
        bar.addWidget(cancel)
        bar.addWidget(save)
        right.addLayout(bar)

    def _filter(self, text):
        """Поиск в настройках: в списке слева остаются разделы, где что-то нашлось, на странице — нужные строки."""
        q = text.strip().lower()
        first = None
        for i, (item, _title, words, w) in enumerate(self._page_info):
            page_hit = bool(q) and q in words
            groups = w.findChildren(PrefGroup)
            row_hit = False
            for g in groups:
                row_hit = g.filter(q, show_all=page_hit or not q) or row_hit
            visible = not q or page_hit or row_hit
            item.setHidden(not visible)
            if visible and first is None:
                first = i
        self.nothing.setVisible(first is None)
        if first is not None and (self.nav.currentRow() < 0 or self.nav.item(self.nav.currentRow()).isHidden()):
            self.nav.setCurrentRow(first)

    def _skin_value(self):
        from .utils import detect_distro
        v = self.skin.currentData()
        return v if v in ("ubuntu", "mint") else detect_distro()

    def _skin_changed(self, *_a):
        skin = self._skin_value()
        self.theme_picker.set_skin(skin, "auto")
        self.accent_picker.set_skin(skin, "auto")
        self._preview()

    def _theme_changed(self, key):
        from .theme import THEMES, SKIN_DEFAULTS
        native = key == "auto" or key in SKIN_DEFAULTS[self._skin_value()]
        if native:
            self.accent_picker.set_value("auto")
        elif key in THEMES:  # «чужая» тема — с её фирменным акцентом
            self.accent_picker.set_value(THEMES[key][3])
        self._preview()

    def _slider(self, value, live=True):
        s = QSlider(Qt.Horizontal)
        s.setRange(50, 100)
        s.setValue(max(50, min(100, value)))
        lbl = QLabel(f"{s.value()}%")
        lbl.setMinimumWidth(42)
        s.sliderMoved.connect(lambda v, l=lbl: l.setText(f"{v}%"))
        if not live:
            # меню перестраивает стили всего приложения — применяем, когда ползунок отпущен
            s.setTracking(False)
        s.valueChanged.connect(lambda v, l=lbl: (l.setText(f"{v}%"), self._preview()))
        return s, lbl

    @staticmethod
    def _slider_row(slider, label):
        row = QHBoxLayout()
        row.addWidget(slider, 1)
        row.addWidget(label)
        return row

    def values(self):
        self.s.update({
            "quick_access": self.qa_editor.quick_access(),
            "sidebar_hidden": self.qa_editor.hidden_sections(),
            "shortcuts": self.keys_editor.values(),
            "hover_actions": self.hover_acts.isChecked(),
        })
        self.s.update({
            "theme": self.theme_picker.value(),
            "language": self.lang.currentData(),
            "platform": self.platform.currentData(),
            "skin": self.skin.currentData(),
            "titlebar": self.titlebar.currentData(),
            "folder_color": self.folder_color.value(),
            "accent": self.accent_picker.value(),
            "window_opacity": self.win_op.value() / 100,
            "menu_opacity": self.menu_op.value() / 100,
            "show_hidden": self.hidden.isChecked(),
            "thumbnails": self.thumbs.isChecked(),
            "restore_tabs": self.restore.isChecked(),
            "confirm_trash": self.confirm.isChecked(),
            "check_updates": self.updates.isChecked(),
            "auto_gallery": self.gallery.isChecked(),
            "animations": self.anims.isChecked(),
        })
        return self.s

    def _preview(self, *_a):
        if self.live_preview:
            self.live_preview(self.values())

    def _save(self):
        from .utils import set_default_app, gsettings_set
        failed = []
        # системная корзина: значки в доке/на рабочем столе и программа для неё
        for info, sw in ((getattr(self, "trash_dock", None), getattr(self, "trash_dock_sw", None)),
                         (getattr(self, "trash_desk", None), getattr(self, "trash_desk_sw", None))):
            if info and sw is not None and sw.isChecked() != info[2]:
                gsettings_set(info[0], info[1], "true" if sw.isChecked() else "false")
        to = getattr(self, "trash_open", None)
        if to is not None and to.currentData() and to.currentData() != to.property("initial"):
            if not set_default_app(to.currentData(), ["x-scheme-handler/trash"]):
                failed.append(to.currentText())
        for box, mimes in self.default_boxes:
            app_id = box.currentData()
            if app_id and app_id != box.property("initial"):
                if not set_default_app(app_id, mimes):
                    failed.append(box.currentText())
        if failed:
            csd.warning(self, tr('Программы по умолчанию'),
                                tr('Не удалось назначить: ') + ", ".join(failed) + tr('\nПроверьте, установлен ли xdg-utils.'))
        self.accept()

    def reject(self):
        if self.live_preview:
            self.live_preview(self.orig)  # отменить предпросмотр
        super().reject()
