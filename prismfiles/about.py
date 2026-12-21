# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Окно «О программе»: логотип, версия, автор, ссылки, лицензия, сторонние компоненты,
что нового, техническая информация и быстрые действия."""
import os
import platform

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QTextBrowser, QWidget,
                               QApplication, QGridLayout)

from . import __version__, icons
from .i18n import tr
from .csd import CsdDialog
from .theme import theme

AUTHOR = "VanSerhii"
AUTHOR_URL = "https://github.com/VanSerhii"
PROJECT_URL = "https://github.com/VanSerhii/prism-files"
ISSUES_URL = PROJECT_URL + "/issues"
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _doc_path(name):
    for p in (os.path.join(_ROOT, name), os.path.join(_ROOT, "..", name)):
        if os.path.exists(p):
            return p
    if name == "LICENSE" and os.path.exists("/usr/share/common-licenses/GPL-3"):
        return "/usr/share/common-licenses/GPL-3"
    return None


class TextViewer(CsdDialog):
    def __init__(self, parent, title, path, markdown=False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(760, 620)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 14)
        view = QTextBrowser()
        view.setOpenExternalLinks(True)
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except (OSError, TypeError):
            text = tr('Файл не найден.')
        if markdown:
            from .utils import notes_html
            view.setHtml(notes_html(text))
        else:
            f = view.font()
            f.setFamily("monospace")
            view.setFont(f)
            view.setPlainText(text)
        lay.addWidget(view, 1)
        row = QHBoxLayout()
        row.addStretch()
        ok = QPushButton(tr('Закрыть'))
        ok.setObjectName("Primary")
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        lay.addLayout(row)


class AboutDialog(CsdDialog):
    def __init__(self, win=None):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(tr('О программе'))
        self.setMinimumWidth(620)
        c, acc = theme.c, theme.accent
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 18, 26, 18)
        lay.setSpacing(14)

        # --- шапка: живой логотип, название, версия
        head = QHBoxLayout()
        head.setSpacing(18)
        from .launcher import PrismLogo
        logo = PrismLogo(96)
        head.addWidget(logo, 0, Qt.AlignTop)
        tl = QVBoxLayout()
        tl.setSpacing(2)
        name = QLabel("Prism Files")
        name.setStyleSheet("font-size: 26px; font-weight: 300;")
        tl.addWidget(name)
        ver = QLabel(tr('Версия {0}').format(__version__))
        ver.setStyleSheet(f"color: {acc}; font-weight: 500;")
        tl.addWidget(ver)
        tag = QLabel(tr('Современный файловый менеджер для Ubuntu и Linux Mint'))
        tag.setWordWrap(True)
        tag.setObjectName("Muted")
        tl.addWidget(tag)
        author = QLabel(tr('Автор: {0}').format(f'<a href="{AUTHOR_URL}">{AUTHOR}</a>') +
                        f' · <a href="{PROJECT_URL}">{tr("Страница проекта")}</a>')
        author.setOpenExternalLinks(True)
        author.setTextFormat(Qt.RichText)
        tl.addSpacing(6)
        tl.addWidget(author)
        tl.addStretch()
        head.addLayout(tl, 1)
        lay.addLayout(head)

        # --- возможности: короткие «плитки»
        feats = [("dual", tr('Вкладки и две панели')), ("search", tr('Быстрый поиск и метки')),
                 ("drive", tr('Все диски и устройства')), ("network", tr('Сеть, NAS и облака')),
                 ("copy", tr('Наглядное копирование')), ("palette", tr('Темы Ubuntu и Mint'))]
        grid = QGridLayout()
        grid.setSpacing(8)
        for i, (ic, text) in enumerate(feats):
            card = QFrame()
            card.setObjectName("AboutTile")
            card.setStyleSheet(f"#AboutTile {{ background: {theme.rgba(acc, 0.08)}; border-radius: 10px; }}")
            cl = QHBoxLayout(card)
            cl.setContentsMargins(10, 8, 10, 8)
            cl.setSpacing(8)
            il = QLabel()
            il.setPixmap(icons.svg_icon(ic, acc).pixmap(18, 18))
            cl.addWidget(il)
            tl_ = QLabel(text)
            tl_.setWordWrap(True)          # длинная подпись переносится, а не обрезается
            cl.addWidget(tl_, 1)
            grid.addWidget(card, i // 3, i % 3)
        lay.addLayout(grid)

        # --- лицензия
        lic = QLabel(tr('Свободная программа: GNU GPL версии 3 или более поздней, с условием указывать '
                        'автора и проект. Без каких-либо гарантий.'))
        lic.setWordWrap(True)
        lay.addWidget(lic)
        links = QHBoxLayout()
        links.setSpacing(8)
        for text, cb in ((tr('Лицензия'), lambda: self._show_doc(tr('Лицензия'), "LICENSE")),
                         (tr('Условия автора'), lambda: self._show_doc(tr('Условия автора'), "NOTICE")),
                         (tr('Сторонние компоненты'), lambda: self._show_doc(tr('Сторонние компоненты'),
                                                                           "THIRD_PARTY.md", True)),
                         (tr('Что нового'), lambda: self._show_doc(tr('Что нового'), "CHANGELOG.md", True))):
            b = QPushButton(text)
            b.clicked.connect(cb)
            links.addWidget(b)
        links.addStretch()
        lay.addLayout(links)

        # --- техническая информация (мелко) — пригодится при обращении к автору
        from PySide6 import __version__ as pyside_version
        log = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "prism-files",
                           "prism-files.log")
        tech = QLabel(f"Python {platform.python_version()} · PySide6 {pyside_version} · "
                      f"{QApplication.platformName()}<br>" +
                      tr('Журнал: {0}').format(log.replace(os.path.expanduser("~"), "~")))
        tech.setObjectName("Muted")
        tech.setStyleSheet("font-size: 11px;")
        tech.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(tech)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet(f"color: {c['border']};")
        lay.addWidget(line)

        # --- действия
        row = QHBoxLayout()
        upd = QPushButton(icons.svg_icon("download"), tr('Проверить обновления'))
        upd.clicked.connect(self._updates)
        rep = QPushButton(icons.svg_icon("info"), tr('Сообщить о проблеме'))
        rep.clicked.connect(self._report)
        row.addWidget(upd)
        row.addWidget(rep)
        row.addStretch()
        ok = QPushButton(tr('Закрыть'))
        ok.setObjectName("Primary")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        lay.addLayout(row)

    def _show_doc(self, title, name, markdown=False):
        path = _doc_path(name)
        if path is None and name != "LICENSE":
            QDesktopServices.openUrl(QUrl(f"{PROJECT_URL}/blob/main/{name}"))
            return
        TextViewer(self, title, path, markdown).exec()

    def _updates(self):
        from .updater import check_for_updates
        check_for_updates(self.win or self, manual=True)

    def _report(self):
        from .report import show_report
        self.accept()
        show_report(self.win)


def show_about(win=None):
    AboutDialog(win).exec()
