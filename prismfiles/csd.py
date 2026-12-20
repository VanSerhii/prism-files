# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Окна диалогов с собственным заголовком в цвете темы (вместо системного/Qt-оформления)
и замена стандартных QMessageBox / QInputDialog / QProgressDialog."""
from PySide6.QtCore import Qt, QRectF, QSize, QEvent
from PySide6.QtGui import QPainter, QColor, QPainterPath
from PySide6.QtWidgets import (QDialog, QWidget, QHBoxLayout, QVBoxLayout, QLabel, QToolButton, QPushButton,
                               QLineEdit, QProgressBar, QApplication)

from . import icons
from .theme import theme
from .i18n import tr

M = 12          # поле под тень
HEADER = 44     # высота заголовка


def csd_active():
    return bool(getattr(theme, "csd", False))


class _Header(QWidget):
    def __init__(self, dlg):
        super().__init__(dlg)
        self.dlg = dlg
        self.setObjectName("DialogHeader")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 10, 0)
        self.title = QLabel(dlg.windowTitle())
        self.title.setObjectName("DialogTitle")
        self.title.setAlignment(Qt.AlignCenter)
        lay.addSpacing(26)
        lay.addWidget(self.title, 1)
        self.close_btn = QToolButton()
        self.close_btn.setObjectName("WinClose")
        self.close_btn.setIcon(icons.svg_icon("win-close", size=16))
        self.close_btn.setIconSize(QSize(14, 14))
        self.close_btn.setFixedSize(26, 26)
        self.close_btn.setToolTip(tr('Закрыть'))
        self.close_btn.clicked.connect(dlg.reject)
        lay.addWidget(self.close_btn)
        dlg.windowTitleChanged.connect(self._title)

    def _title(self, t):
        # Qt добавляет « — Prism Files» только к системному заголовку; здесь показываем короткий
        self.title.setText(t)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.dlg.windowHandle() is not None:
            self.dlg.windowHandle().startSystemMove()
            return
        super().mousePressEvent(e)


class CsdDialog(QDialog):
    """Диалог: при встроенном заголовке рисует сам фон, тень, скругления и шапку."""

    def __init__(self, parent=None):
        # родитель — окно, а не виджет внутри него: иначе стили страницы (прозрачные фоны) применяются к диалогу
        super().__init__(parent.window() if parent is not None else None)
        self._csd = csd_active()
        self.setProperty("csd", self._csd)
        if self._csd:
            self.setWindowFlag(Qt.FramelessWindowHint, True)
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            self.setContentsMargins(M, M + HEADER, M, M)
            self._header = _Header(self)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._csd:
            self._header.setGeometry(M, M, self.width() - 2 * M, HEADER)

    def paintEvent(self, e):
        if not self._csd:
            return super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        rad = 12 if getattr(theme, "skin", "ubuntu") == "ubuntu" else 7
        for i in range(M):
            p.setBrush(QColor(0, 0, 0, int(40 * (1 - i / M) ** 2)))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(M - i, M - i + 2, -(M - i), -(M - i) + 2), rad + i, rad + i)
        body = QRectF(self.rect()).adjusted(M, M, -M, -M)
        p.setBrush(QColor(theme.c["window"]))
        p.setPen(QColor(theme.c["border"]))
        p.drawRoundedRect(body.adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)
        # шапка
        path = QPainterPath()
        hr = QRectF(body.left() + 1, body.top() + 1, body.width() - 2, HEADER)
        path.addRoundedRect(hr, rad - 1, rad - 1)
        path.addRect(QRectF(hr.left(), hr.top() + rad, hr.width(), HEADER - rad))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.c["toolbar"]))
        p.drawPath(path.simplified())
        p.setPen(QColor(theme.c["border"]))
        p.drawLine(int(hr.left()), int(hr.bottom()), int(hr.right()), int(hr.bottom()))
        p.end()


# ---------------- сообщения ----------------

_KIND_ICON = {"info": ("info", None), "warning": ("info", "#f59e0b"), "error": ("close", "#ef4444"),
              "question": ("info", None)}


class MessageDialog(CsdDialog):
    def __init__(self, parent, title, text, kind="info", buttons=None, icon_pixmap=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.choice = None
        self.setMinimumWidth(420)
        self.setMaximumWidth(620)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 16)
        lay.setSpacing(14)
        row = QHBoxLayout()
        row.setSpacing(16)
        ic = QLabel()
        if icon_pixmap is not None:
            ic.setPixmap(icon_pixmap)
        else:
            name, color = _KIND_ICON.get(kind, ("info", None))
            ic.setPixmap(icons.svg_icon(name, color or theme.accent, size=40).pixmap(40, 40))
        ic.setAlignment(Qt.AlignTop)
        row.addWidget(ic)
        txt = QLabel(text)
        txt.setWordWrap(True)
        txt.setTextFormat(Qt.RichText if "<" in text else Qt.PlainText)
        txt.setTextInteractionFlags(Qt.TextSelectableByMouse)
        txt.setMinimumWidth(320)
        row.addWidget(txt, 1)
        lay.addLayout(row)
        brow = QHBoxLayout()
        brow.addStretch()
        buttons = buttons or [(tr('Закрыть'), "ok", "primary")]
        for label, key, role in buttons:
            b = QPushButton(label)
            if role == "primary":
                b.setObjectName("Primary")
                b.setDefault(True)
            elif role == "danger":
                b.setObjectName("Danger")
            b.clicked.connect(lambda _=False, k=key: self._pick(k))
            brow.addWidget(b)
        lay.addLayout(brow)

    def _pick(self, key):
        self.choice = key
        self.accept()


def _run(parent, title, text, kind, buttons=None, icon_pixmap=None):
    dlg = MessageDialog(parent, title, text, kind, buttons, icon_pixmap)
    dlg.exec()
    return dlg.choice


def information(parent, title, text):
    _run(parent, title, text, "info", [("OK", "ok", "primary")])


def warning(parent, title, text):
    _run(parent, title, text, "warning", [("OK", "ok", "primary")])


def question(parent, title, text, yes=None, no=None):
    return _run(parent, title, text, "question",
                [(no or tr('Отмена'), "no", "normal"), (yes or "OK", "yes", "primary")]) == "yes"


def ask(parent, title, text, buttons, kind="warning"):
    """buttons: [(надпись, ключ, роль)], роль: primary | danger | normal. Возвращает ключ или None."""
    return _run(parent, title, text, kind, buttons)


def about(parent, title, html, pixmap=None):
    _run(parent, title, html, "info", [("OK", "ok", "primary")], pixmap)


class TextInputDialog(CsdDialog):
    def __init__(self, parent, title, label, text=""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 16)
        lay.addWidget(QLabel(label))
        self.edit = QLineEdit(text)
        lay.addWidget(self.edit)
        brow = QHBoxLayout()
        brow.addStretch()
        c = QPushButton(tr('Отмена'))
        c.clicked.connect(self.reject)
        o = QPushButton("OK")
        o.setObjectName("Primary")
        o.setDefault(True)
        o.clicked.connect(self.accept)
        brow.addWidget(c)
        brow.addWidget(o)
        lay.addLayout(brow)


def get_text(parent, title, label, text=""):
    dlg = TextInputDialog(parent, title, label, text)
    ok = dlg.exec() == QDialog.Accepted
    return dlg.edit.text(), ok


class BusyDialog(CsdDialog):
    def __init__(self, parent, title, text):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(380)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.addWidget(QLabel(text))
        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setFixedHeight(8)
        lay.addWidget(bar)
        if self._csd:
            self._header.close_btn.hide()


def busy(parent, title, text):
    dlg = BusyDialog(parent, title, text)
    dlg.show()
    return dlg
