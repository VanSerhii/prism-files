# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Маленькие флаги для списка языков (нарисованы кодом, упрощённо, 3:2)."""
from PySide6.QtCore import Qt, QByteArray, QRectF
from PySide6.QtGui import QIcon, QPixmap, QPainter, QPainterPath

W, H = 30, 20


def _h(*colors):          # горизонтальные полосы
    n = len(colors)
    return "".join(f'<rect y="{H * i / n:.3f}" width="{W}" height="{H / n + 0.05:.3f}" fill="{c}"/>'
                   for i, c in enumerate(colors))


def _v(*colors):          # вертикальные полосы
    n = len(colors)
    return "".join(f'<rect x="{W * i / n:.3f}" width="{W / n + 0.05:.3f}" height="{H}" fill="{c}"/>'
                   for i, c in enumerate(colors))


FLAGS = {
    "ru": _h("#ffffff", "#0039a6", "#d52b1e"),
    "uk": _h("#0057b7", "#ffd700"),
    "pl": _h("#ffffff", "#dc143c"),
    "de": _h("#000000", "#dd0000", "#ffce00"),
    "fr": _v("#002654", "#ffffff", "#ce1126"),
    "it": _v("#009246", "#ffffff", "#ce2b37"),
    "es": f'<rect width="{W}" height="{H}" fill="#aa151b"/><rect y="5" width="{W}" height="10" fill="#f1bf00"/>',
    "pt": (f'<rect width="{W}" height="{H}" fill="#ff0000"/><rect width="12" height="{H}" fill="#006600"/>'
           '<circle cx="12" cy="10" r="4.2" fill="#ffcc00"/><circle cx="12" cy="10" r="2.6" fill="#ff0000"/>'
           '<rect x="10.8" y="8.4" width="2.4" height="3" rx=".6" fill="#ffffff"/>'),
    "tr": (f'<rect width="{W}" height="{H}" fill="#e30a17"/><circle cx="11" cy="10" r="5" fill="#ffffff"/>'
           '<circle cx="12.3" cy="10" r="4" fill="#e30a17"/>'
           '<path d="M17.2 10 l3.6-1.2 -2.2 3.1 0-3.8 2.2 3.1z" fill="#ffffff"/>'),
    "en": (f'<rect width="{W}" height="{H}" fill="#012169"/>'
           '<path d="M0 0L30 20M30 0L0 20" stroke="#ffffff" stroke-width="4"/>'
           '<path d="M0 0L30 20M30 0L0 20" stroke="#c8102e" stroke-width="1.6"/>'
           '<path d="M15 0v20M0 10h30" stroke="#ffffff" stroke-width="6"/>'
           '<path d="M15 0v20M0 10h30" stroke="#c8102e" stroke-width="3.4"/>'),
}

_cache = {}


def flag_icon(code):
    if code in _cache:
        return _cache[code]
    body = FLAGS.get(code)
    if body is None:
        return QIcon()
    from PySide6.QtSvg import QSvgRenderer
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}">{body}</svg>'
    icon = QIcon()
    for scale in (1, 2):
        pm = QPixmap(W * scale, H * scale)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, pm.width(), pm.height()), 3 * scale, 3 * scale)
        p.setClipPath(clip)
        QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, pm.width(), pm.height()))
        p.setClipping(False)
        p.setPen(Qt.gray)
        p.setOpacity(0.35)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(0.5, 0.5, pm.width() - 1, pm.height() - 1), 3 * scale, 3 * scale)
        p.end()
        icon.addPixmap(pm)
    _cache[code] = icon
    return icon
