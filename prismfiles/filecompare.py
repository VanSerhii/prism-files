# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Сравнение двух файлов: тексты — бок о бок с подсветкой отличий, картинки — рядом,
остальное — совпадают ли побайтно."""
import difflib
import hashlib
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QImageReader
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QWidget, QFrame)

from .csd import CsdDialog
from .i18n import tr
from .theme import theme
from .utils import human_size

MAX_LINES = 20000


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_image(p):
    return bool(QImageReader.imageFormat(p))


class CompareFilesDialog(CsdDialog):
    def __init__(self, a, b, parent=None):
        super().__init__(parent)
        self.a, self.b = a, b
        self.setWindowTitle(tr('Сравнение файлов'))
        self.resize(1100, 720)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 12)
        lay.setSpacing(8)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        from .preview import is_text
        if is_text(a) and is_text(b):
            lay.addWidget(self._text_view(), 1)
        elif _is_image(a) and _is_image(b):
            lay.addWidget(self._image_view(), 1)
        else:
            lay.addWidget(self._binary_view(), 1)
        row = QHBoxLayout()
        row.addStretch()
        close = QPushButton(tr('Закрыть'))
        close.setObjectName("Primary")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)

    @staticmethod
    def _lines(p):
        from . import textenc
        with open(p, "rb") as f:
            return textenc.decode(f.read()).splitlines()[:MAX_LINES]

    def _text_view(self):
        la, lb = self._lines(self.a), self._lines(self.b)
        sm = difflib.SequenceMatcher(None, la, lb, autojunk=False)
        changed = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal")
        same = changed == 0
        self.summary.setText(
            ("✓ " + tr('Файлы совпадают') if same else
             tr('Отличается строк: {0} · зелёным — добавлено справа, красным — есть только слева, жёлтым — изменено')
             .format(changed)))
        c = theme.c
        dark = bool(getattr(theme, "dark", False))
        add, sub, chg = (("#1f4d2e", "#5a2026", "#4d4316") if dark else ("#d9f7e1", "#fde0e0", "#fff4c2"))
        view = QTextBrowser()
        view.document().setDefaultStyleSheet(
            f"table {{ font-family: monospace; font-size: 9.5pt; }}"
            f".diff_header {{ color: {c['muted']}; }} td.diff_next {{ width: 0; }}"
            f".diff_add {{ background: {add}; }} .diff_sub {{ background: {sub}; }} .diff_chg {{ background: {chg}; }}")
        hd = difflib.HtmlDiff(tabsize=4, wrapcolumn=70)
        html = hd.make_table(la, lb, os.path.basename(self.a), os.path.basename(self.b), context=False)
        view.setHtml(html)
        return view

    def _image_view(self):
        w = QWidget()
        hl = QHBoxLayout(w)
        hl.setContentsMargins(0, 0, 0, 0)
        infos = []
        for p in (self.a, self.b):
            col = QVBoxLayout()
            r = QImageReader(p)
            r.setAutoTransform(True)
            img = r.read()
            lbl = QLabel()
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setMinimumSize(200, 200)
            if not img.isNull():
                lbl.setPixmap(QPixmap.fromImage(img).scaled(520, 520, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            name = QLabel(f"<b>{os.path.basename(p)}</b><br>{img.width()}×{img.height()} · {human_size(os.path.getsize(p))}")
            name.setAlignment(Qt.AlignCenter)
            col.addWidget(lbl, 1)
            col.addWidget(name)
            f = QFrame()
            f.setObjectName("Card")
            f.setLayout(col)
            hl.addWidget(f, 1)
            infos.append((img.width(), img.height()))
        same = self._same_bytes()
        self.summary.setText("✓ " + tr('Файлы совпадают побайтно') if same else
                             tr('Файлы различаются') + (" · " + tr('одинаковый размер изображения') if infos[0] == infos[1]
                                                        else " · " + tr('разный размер изображения')))
        return w

    def _same_bytes(self):
        try:
            return os.path.getsize(self.a) == os.path.getsize(self.b) and _sha(self.a) == _sha(self.b)
        except OSError:
            return False

    def _binary_view(self):
        same = self._same_bytes()
        t = QLabel()
        t.setAlignment(Qt.AlignCenter)
        t.setWordWrap(True)
        rows = "".join(f"<tr><td>{os.path.basename(p)}</td><td align='right'>{human_size(os.path.getsize(p))}</td></tr>"
                       for p in (self.a, self.b))
        t.setText(f"<p style='font-size:15pt'>{'✓ ' + tr('Файлы совпадают побайтно') if same else tr('Файлы различаются')}</p>"
                  f"<table align='center' cellpadding='4'>{rows}</table>")
        self.summary.setText(tr('Содержимое сравнено по контрольной сумме SHA-256.'))
        return t
