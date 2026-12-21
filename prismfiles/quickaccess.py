"""Настройка боковой панели: что показывать в «Быстром доступе», в каком порядке и какие разделы скрыть."""
import os

from PySide6.QtCore import Qt, QSize, Signal
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QToolButton, QPushButton, QFileDialog,
                               QFrame)

from . import icons
from .i18n import tr
from .theme import theme
from .utils import xdg_dirs, trash_files_dir


def _builtin_keys():
    from .widgets import QA_SPECIAL
    return list(QA_SPECIAL) + [p for _k, _l, p, _i in xdg_dirs()] + [trash_files_dir()]


def _subtitle(key):
    from .widgets import QA_COMPUTER, QA_RECENT, QA_STAR
    if key == QA_COMPUTER:
        return tr('Все диски, телефоны и подключения')
    if key == QA_RECENT:
        return tr('Файлы, которые вы недавно открывали')
    if key == QA_STAR:
        return tr('Файлы и папки со звёздочкой')
    if os.path.normpath(key) == os.path.normpath(trash_files_dir()):
        return tr('Удалённые файлы можно вернуть')
    home = os.path.expanduser("~")
    if os.path.normpath(key) == os.path.normpath(home):
        return tr('Ваша личная папка')
    return "~" + key[len(home):] if key.startswith(home + os.sep) else key


def _section_subtitles():
    return {
        "drives": tr('Системный диск, флешки и другие разделы'),
        "phones": tr('Появляется, когда подключён телефон'),
        "network": tr('NAS, облака и сетевые папки'),
        "vaults": tr('Зашифрованные папки'),
        "tags": tr('Цветные метки файлов'),
        "saved": tr('Поиски, сохранённые кнопкой «Сохранить»'),
    }


class QuickAccessEditor(QWidget):
    """Страница «Боковая панель» в настройках."""
    changed = Signal()

    def __init__(self, quick_access, hidden_sections, parent=None):
        super().__init__(parent)
        from .dialogs import PrefGroup, Switch
        from .widgets import SIDEBAR_SECTIONS
        self._Switch = Switch
        keys = list(quick_access)
        self.entries = [[k, True] for k in keys] + [[k, False] for k in _builtin_keys() if k not in keys]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(22)

        self.qa_group = PrefGroup(tr('Быстрый доступ'))
        hint = QLabel(tr('Включите то, что нужно видеть в боковой панели, и расставьте стрелками в удобном порядке. '
                         'Любую папку можно добавить сюда и перетаскиванием на боковую панель.'))
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        self.qa_group.layout().insertWidget(1, hint)
        lay.addWidget(self.qa_group)
        btns = QHBoxLayout()
        add = QPushButton(icons.svg_icon("plus"), tr('Добавить папку…'))
        add.clicked.connect(self._add_folder)
        reset = QPushButton(icons.svg_icon("restore"), tr('Вернуть стандартный набор'))
        reset.clicked.connect(self._reset)
        btns.addWidget(add)
        btns.addWidget(reset)
        btns.addStretch()
        self.qa_group.layout().addLayout(btns)

        g = PrefGroup(tr('Разделы'))
        self.section_switches = {}
        subs = _section_subtitles()
        for key, title in SIDEBAR_SECTIONS:
            sw = Switch()
            sw.setChecked(key not in hidden_sections)
            sw.toggled.connect(lambda *_a: self.changed.emit())
            g.add_row(tr(title), subs.get(key), sw)
            self.section_switches[key] = sw
        lay.addWidget(g)
        self._render()

    # ---------------------------------------------------------------- строки
    def _clear(self):
        rows = self.qa_group.rows
        while rows.count():
            it = rows.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()

    def _render(self):
        from .widgets import quick_access_entry
        self._clear()
        builtin = set(_builtin_keys())
        n = len(self.entries)
        for i, (key, shown) in enumerate(self.entries):
            title, icon, _loc, _kind = quick_access_entry(key)
            if i:
                line = QFrame()
                line.setObjectName("PrefSep")
                line.setFixedHeight(1)
                self.qa_group.rows.addWidget(line)
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(14, 8, 10, 8)
            h.setSpacing(12)
            ic = QLabel()
            ic.setPixmap(icon.pixmap(QSize(22, 22), QIcon_mode(shown)))
            ic.setFixedSize(24, 24)
            h.addWidget(ic)
            texts = QVBoxLayout()
            texts.setSpacing(1)
            t = QLabel(title)
            t.setObjectName("PrefTitle")
            if not shown:
                t.setStyleSheet(f"color: {theme.c['muted']};")
            texts.addWidget(t)
            st = QLabel(_subtitle(key))
            st.setObjectName("Muted")
            texts.addWidget(st)
            h.addLayout(texts, 1)
            for sym, tip, d, ok in (("chevron-up", tr('Переместить выше'), -1, i > 0),
                                    ("chevron-down", tr('Переместить ниже'), 1, i < n - 1)):
                b = QToolButton()
                b.setIcon(icons.svg_icon(sym))
                b.setIconSize(QSize(16, 16))
                b.setToolTip(tip)
                b.setAutoRaise(True)
                b.setCursor(Qt.PointingHandCursor)
                b.setEnabled(ok)
                b.clicked.connect(lambda _c=False, i=i, d=d: self._move(i, d))
                h.addWidget(b)
            if key not in builtin:
                b = QToolButton()
                b.setIcon(icons.svg_icon("close"))
                b.setIconSize(QSize(16, 16))
                b.setToolTip(tr('Убрать из быстрого доступа'))
                b.setAutoRaise(True)
                b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(lambda _c=False, i=i: self._remove(i))
                h.addWidget(b)
            sw = self._Switch()
            sw.setChecked(shown)
            sw.setToolTip(tr('Показывать в боковой панели'))
            sw.toggled.connect(lambda on, i=i: self._toggle(i, on))
            h.addWidget(sw)
            self.qa_group.rows.addWidget(row)

    def _toggle(self, i, on):
        self.entries[i][1] = on
        self._render()
        self.changed.emit()

    def _move(self, i, d):
        j = i + d
        if 0 <= j < len(self.entries):
            self.entries[i], self.entries[j] = self.entries[j], self.entries[i]
            self._render()
            self.changed.emit()

    def _remove(self, i):
        del self.entries[i]
        self._render()
        self.changed.emit()

    def _add_folder(self):
        d = QFileDialog.getExistingDirectory(self, tr('Добавить папку…').rstrip('…'), os.path.expanduser("~"))
        if not d:
            return
        d = os.path.normpath(d)
        for e in self.entries:
            if e[0] == d:
                e[1] = True
                break
        else:
            self.entries.append([d, True])
        self._render()
        self.changed.emit()

    def _reset(self):
        from .widgets import default_quick_access
        keys = default_quick_access()
        self.entries = [[k, True] for k in keys]
        for sw in self.section_switches.values():
            sw.setChecked(True)
        self._render()
        self.changed.emit()

    # ---------------------------------------------------------------- итог
    def quick_access(self):
        return [k for k, shown in self.entries if shown]

    def hidden_sections(self):
        return sorted(k for k, sw in self.section_switches.items() if not sw.isChecked())


def QIcon_mode(shown):
    from PySide6.QtGui import QIcon
    return QIcon.Normal if shown else QIcon.Disabled
