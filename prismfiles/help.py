# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Справка: разделы с описанием всех возможностей и инфографикой.
Тексты — data/help/<язык>.json, картинки рисуются здесь (SVG под цвета текущей темы),
поэтому инфографика сама становится светлой или тёмной и окрашивается в акцент."""
import json
import os

from PySide6.QtCore import Qt, QUrl, QByteArray, QRectF, QSize
from PySide6.QtGui import QPixmap, QPainter, QTextDocument, QColor, QFont
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem, QTextBrowser, QLineEdit,
                               QWidget)

from . import icons
from .theme import theme
from .i18n import tr, LANG
from .csd import CsdDialog

HELP_DIR = os.path.join(os.path.dirname(__file__), "data", "help")


def load_help(lang=None):
    for code in (lang or LANG, "en", "ru"):
        p = os.path.join(HELP_DIR, f"{code}.json")
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            continue
    return {"title": "Help", "sections": []}


# ----------------------------------------------------------------- инфографика
def _pal():
    c = theme.c
    return {"acc": theme.accent, "bg": c["window"], "card": c["base"], "fg": c["text"], "mut": c["muted"],
            "line": c["border"], "side": c.get("sidebar", c["window"]), "bar": c.get("toolbar", c["window"]),
            "acc2": "#f5a524", "ok": "#26a269", "red": "#e01b24", "vio": "#8b5cf6"}


def _badge(x, y, n):
    return (f'<circle cx="{x}" cy="{y}" r="11" fill="{{acc}}"/>'
            f'<text x="{x}" y="{y + 4.2}" text-anchor="middle" font-size="12" font-weight="bold" '
            f'font-family="sans-serif" fill="#fff">{n}</text>')


def _folder(x, y, w=34, col="{acc}"):
    h = w * 0.74
    return (f'<rect x="{x}" y="{y}" width="{w * .42:.1f}" height="{h * .3:.1f}" rx="3" fill="{col}" opacity=".7"/>'
            f'<rect x="{x}" y="{y + h * .12:.1f}" width="{w}" height="{h * .88:.1f}" rx="4" fill="{col}" opacity=".7"/>'
            f'<rect x="{x - 1}" y="{y + h * .34:.1f}" width="{w + 2}" height="{h * .66:.1f}" rx="4" fill="{col}"/>')


def _doc(x, y, w=26, col="{acc}"):
    h = w * 1.25
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="{{card}}" stroke="{{line}}"/>'
            f'<rect x="{x + 5}" y="{y + 7}" width="{w * .5:.1f}" height="3" rx="1.5" fill="{col}"/>'
            f'<rect x="{x + 5}" y="{y + 14}" width="{w - 10}" height="3" rx="1.5" fill="{{line}}"/>'
            f'<rect x="{x + 5}" y="{y + 21}" width="{w - 13}" height="3" rx="1.5" fill="{{line}}"/>')


def _key(x, y, text, w=None):
    w = w or max(30, 11 + 8 * len(text))
    return (f'<rect x="{x}" y="{y}" width="{w}" height="28" rx="7" fill="{{card}}" stroke="{{line}}" stroke-width="1.5"/>'
            f'<rect x="{x}" y="{y + 23}" width="{w}" height="5" rx="2.5" fill="{{line}}" opacity=".7"/>'
            f'<text x="{x + w / 2}" y="{y + 18}" text-anchor="middle" font-size="12.5" font-weight="bold" '
            f'font-family="sans-serif" fill="{{fg}}">{text}</text>')


def _window(x, y, w, h):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{{bg}}" stroke="{{line}}" stroke-width="1.5"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="34" rx="12" fill="{{bar}}"/>'
            f'<rect x="{x}" y="{y + 22}" width="{w}" height="12" fill="{{bar}}"/>')


def svg_window():
    s = _window(10, 10, 620, 320)
    # панель инструментов
    s += ''.join(f'<circle cx="{30 + i * 20}" cy="27" r="6" fill="{{mut}}" opacity=".6"/>' for i in range(4))
    s += '<rect x="112" y="17" width="300" height="20" rx="10" fill="{card}"/>'
    s += ''.join(f'<path d="M{124 + i * 70} 23 l4 4 -4 4" fill="none" stroke="{{mut}}" stroke-width="1.6"/>'
                 f'<rect x="{134 + i * 70}" y="23" width="44" height="8" rx="4" fill="{{mut}}" opacity=".45"/>'
                 for i in range(4))
    s += '<rect x="422" y="17" width="120" height="20" rx="10" fill="{card}"/>'
    s += '<circle cx="436" cy="27" r="5" fill="none" stroke="{mut}" stroke-width="1.6"/>'
    s += ''.join(f'<circle cx="{560 + i * 18}" cy="27" r="6" fill="{{mut}}" opacity=".45"/>' for i in range(4))
    # боковая панель
    s += '<rect x="10" y="44" width="130" height="262" fill="{side}"/>'
    for i in range(9):
        col = "{acc}" if i < 6 else ["{red}", "{acc2}", "{ok}"][i - 6]
        s += f'<circle cx="28" cy="{62 + i * 26}" r="5" fill="{col}"/>'
        s += f'<rect x="40" y="{58 + i * 26}" width="{70 - (i % 3) * 10}" height="8" rx="4" fill="{{mut}}" opacity=".45"/>'
    s += '<rect x="18" y="50" width="114" height="24" rx="7" fill="{acc}" opacity=".16"/>'
    # вкладки
    s += '<rect x="150" y="50" width="110" height="24" rx="8" fill="{card}"/>'
    s += '<rect x="264" y="50" width="90" height="24" rx="8" fill="{mut}" opacity=".15"/>'
    s += '<text x="362" y="67" font-size="15" font-family="sans-serif" fill="{mut}">+</text>'
    # файлы
    for i in range(10):
        cx, cy = 160 + (i % 5) * 64, 88 + (i // 5) * 74
        s += _folder(cx + 8, cy + 4, 36) if i % 3 != 2 else _doc(cx + 12, cy, 26)
        s += f'<rect x="{cx + 6}" y="{cy + 44}" width="40" height="6" rx="3" fill="{{mut}}" opacity=".5"/>'
    s += '<rect x="158" y="84" width="54" height="68" rx="9" fill="{acc}" opacity=".14"/>'
    # предпросмотр
    s += '<rect x="486" y="44" width="144" height="262" fill="{side}" opacity=".7"/>'
    s += '<rect x="504" y="58" width="108" height="78" rx="8" fill="{acc}" opacity=".25"/>'
    s += '<path d="M512 128l26-30 18 20 12-12 36 22z" fill="{acc}" opacity=".7"/>'
    s += ''.join(f'<rect x="504" y="{150 + i * 16}" width="{100 - i * 12}" height="7" rx="3.5" fill="{{mut}}" opacity=".45"/>'
                 for i in range(5))
    # строка состояния
    s += '<rect x="10" y="306" width="620" height="24" rx="0" fill="{bar}"/>'
    s += '<rect x="440" y="315" width="90" height="6" rx="3" fill="{line}"/><rect x="440" y="315" width="56" height="6" rx="3" fill="{acc}"/>'
    s += '<rect x="22" y="314" width="110" height="7" rx="3.5" fill="{mut}" opacity=".45"/>'
    for n, (bx, by) in enumerate([(40, 8), (250, 8), (482, 8), (128, 140), (210, 46), (420, 118), (560, 230), (590, 318)], 1):
        s += _badge(bx, by + (14 if by < 20 else 0), n)
    return 640, 340, s


def svg_dual():
    s = _window(10, 10, 620, 240)
    s += '<rect x="20" y="50" width="290" height="190" rx="10" fill="{card}" stroke="{acc}" stroke-width="2"/>'
    s += '<rect x="330" y="50" width="290" height="190" rx="10" fill="{card}" stroke="{line}"/>'
    for side, x0 in ((0, 34), (1, 344)):
        for i in range(6):
            cx, cy = x0 + (i % 3) * 90, 66 + (i // 3) * 82
            s += _folder(cx + 20, cy + 4, 40, "{acc}" if side == 0 else "{vio}") if i % 2 == 0 else _doc(cx + 26, cy, 28)
    s += '<rect x="30" y="62" width="88" height="70" rx="9" fill="{acc}" opacity=".15"/>'
    s += '<path d="M120 100 C 220 40, 300 40, 372 96" fill="none" stroke="{acc}" stroke-width="3" stroke-dasharray="6 6"/>'
    s += '<path d="M362 86 l14 12 -18 4z" fill="{acc}"/>'
    s += _key(196, 18, "F7") + _key(240, 18, "F8") + _key(292, 18, "F3")
    s += _badge(26, 56, 1) + _badge(336, 56, 2)
    return 640, 260, s


def svg_copy():
    s = '<rect x="10" y="10" width="620" height="250" rx="16" fill="{card}" stroke="{line}"/>'
    s += _folder(60, 50, 70) + _folder(510, 50, 70)
    s += '<rect x="513" y="78" width="64" height="20" rx="3" fill="#fff" opacity=".8"/>'
    s += '<path d="M140 70 Q 320 0 500 70" fill="none" stroke="{mut}" stroke-dasharray="3 6" stroke-width="2"/>'
    for i, (x, y, r) in enumerate([(200, 42, -14), (280, 26, -4), (360, 28, 8), (430, 44, 16)]):
        s += f'<g transform="rotate({r} {x + 10} {y + 12})">' + _doc(x, y, 20, ["{acc}", "{acc2}", "{ok}", "{acc}"][i]) + '</g>'
    s += '<text x="40" y="150" font-size="30" font-family="sans-serif" font-weight="300" fill="{fg}">62%</text>'
    s += '<rect x="40" y="162" width="560" height="9" rx="4.5" fill="{line}"/><rect x="40" y="162" width="347" height="9" rx="4.5" fill="{acc}"/>'
    for i in range(4):
        s += f'<rect x="{40 + i * 142}" y="182" width="132" height="30" rx="8" fill="{{mut}}" opacity=".12"/>'
        s += f'<rect x="{50 + i * 142}" y="190" width="{60 + (i % 2) * 20}" height="7" rx="3.5" fill="{{fg}}" opacity=".6"/>'
    s += '<path d="M40 250 L80 232 L120 236 L160 226 L200 230 L240 224 L280 228 L320 222 L387 224 L387 250 Z" fill="{acc}" opacity=".25"/>'
    s += '<path d="M40 250 L80 232 L120 236 L160 226 L200 230 L240 224 L280 228 L320 222 L387 224" fill="none" stroke="{acc}" stroke-width="2.2"/>'
    s += _badge(30, 40, 1) + _badge(30, 140, 2) + _badge(30, 180, 3) + _badge(30, 226, 4)
    return 640, 270, s


def svg_cloud():
    s = '<rect x="10" y="10" width="620" height="270" rx="16" fill="{card}" stroke="{line}"/>'
    cx, cy = 320, 150
    nodes = [("G", "#1a73e8"), ("Я", "#fc3f1d"), ("O", "#0078d4"), ("D", "#0061fe"), ("M", "#d9272e"),
             ("FTP", "#64748b"), ("SSH", "#0f766e"), ("SMB", "#2563eb"), ("DAV", "#7c3aed"), ("NAS", "{ok}")]
    import math
    for i, (t, col) in enumerate(nodes):
        a = -math.pi / 2 + i * 2 * math.pi / len(nodes)
        x, y = cx + 250 * math.cos(a), cy + 112 * math.sin(a)
        s += f'<line x1="{cx}" y1="{cy}" x2="{x:.0f}" y2="{y:.0f}" stroke="{{line}}" stroke-width="2" stroke-dasharray="4 5"/>'
        s += f'<circle cx="{x:.0f}" cy="{y:.0f}" r="22" fill="{col}"/>'
        s += (f'<text x="{x:.0f}" y="{y + 5:.0f}" text-anchor="middle" font-size="{14 if len(t) < 3 else 11}" '
              f'font-weight="bold" font-family="sans-serif" fill="#fff">{t}</text>')
    s += f'<rect x="{cx - 52}" y="{cy - 34}" width="104" height="66" rx="8" fill="{{bg}}" stroke="{{acc}}" stroke-width="3"/>'
    s += f'<rect x="{cx - 66}" y="{cy + 34}" width="132" height="9" rx="4.5" fill="{{acc}}"/>'
    s += _folder(cx - 22, cy - 18, 44)
    return 640, 290, s


def svg_search():
    s = '<rect x="10" y="10" width="620" height="210" rx="16" fill="{card}" stroke="{line}"/>'
    s += '<rect x="30" y="28" width="300" height="34" rx="17" fill="{bg}" stroke="{acc}" stroke-width="2"/>'
    s += '<circle cx="52" cy="45" r="7" fill="none" stroke="{acc}" stroke-width="2.2"/><path d="M57 50 l6 6" stroke="{acc}" stroke-width="2.2"/>'
    s += '<text x="72" y="50" font-size="13" font-family="monospace" fill="{fg}">report|</text>'
    s += _key(342, 31, "Enter", 62)
    cols = ["{red}", "{acc2}", "{ok}", "{acc}", "{vio}"]
    for i in range(4):
        y = 80 + i * 32
        s += f'<rect x="30" y="{y}" width="580" height="26" rx="7" fill="{{acc}}" opacity="{.12 if i == 0 else .0}"/>'
        s += _doc(40, y + 1, 18)
        s += f'<rect x="70" y="{y + 10}" width="{160 - i * 18}" height="7" rx="3.5" fill="{{fg}}" opacity=".55"/>'
        s += f'<rect x="260" y="{y + 10}" width="180" height="7" rx="3.5" fill="{{mut}}" opacity=".35"/>'
        for k in range(1 + i % 3):
            s += f'<circle cx="{590 - k * 16}" cy="{y + 13}" r="6" fill="{cols[(i + k) % 5]}"/>'
    s += ''.join(f'<circle cx="{470 + i * 22}" cy="45" r="8" fill="{c}"/>' for i, c in enumerate(cols))
    s += _badge(30, 26, 1) + _badge(410, 32, 2) + _badge(470, 26, 3)
    return 640, 230, s


def svg_preview():
    s = _window(10, 10, 620, 230)
    for i in range(8):
        cx, cy = 30 + (i % 4) * 80, 54 + (i // 4) * 88
        s += _folder(cx + 16, cy + 6, 40) if i % 3 == 0 else _doc(cx + 22, cy, 30)
        s += f'<rect x="{cx + 10}" y="{cy + 48}" width="50" height="6" rx="3" fill="{{mut}}" opacity=".45"/>'
    s += '<rect x="102" y="48" width="70" height="72" rx="9" fill="{acc}" opacity=".15"/>'
    s += '<rect x="360" y="44" width="270" height="196" fill="{side}"/>'
    s += '<rect x="380" y="58" width="230" height="100" rx="10" fill="{acc}" opacity=".25"/>'
    s += '<path d="M392 150l52-56 34 36 20-18 100 38z" fill="{acc}" opacity=".7"/><circle cx="574" cy="84" r="10" fill="{acc2}"/>'
    s += ''.join(f'<rect x="380" y="{170 + i * 16}" width="{150 - i * 30}" height="7" rx="3.5" fill="{{mut}}" opacity=".45"/>' for i in range(4))
    s += _key(250, 196, "␣  Space", 92)
    s += _badge(360, 44, 1) + _badge(250, 190, 2)
    return 640, 250, s


def svg_themes():
    s = ""
    specs = [("#fafafa", "#2b2b2b", "#e95420", True, "Ubuntu"), ("#242424", "#f2f2f2", "#e95420", True, "Ubuntu"),
             ("#f3f3f3", "#303030", "#35a854", False, "Mint"), ("#2a2a2a", "#ececec", "#35a854", False, "Mint")]
    for i, (bg, fg, acc, round_, name) in enumerate(specs):
        x = 14 + i * 156
        r = 12 if round_ else 4
        s += f'<rect x="{x}" y="14" width="144" height="118" rx="{r}" fill="{bg}" stroke="{{line}}"/>'
        s += f'<rect x="{x}" y="14" width="144" height="22" rx="{r}" fill="{bg}"/>'
        s += f'<rect x="{x}" y="36" width="40" height="96" fill="{fg}" opacity=".07"/>'
        s += f'<rect x="{x + 4}" y="42" width="32" height="10" rx="{r / 2}" fill="{acc}" opacity="{.25 if round_ else .9}"/>'
        s += ''.join(f'<rect x="{x + 50 + (k % 3) * 30}" y="{44 + (k // 3) * 36}" width="22" height="18" rx="{r / 3}" fill="{acc}"/>'
                     for k in range(6))
        s += f'<text x="{x + 72}" y="152" text-anchor="middle" font-size="12" font-weight="bold" font-family="sans-serif" fill="{{fg}}">{name}</text>'
    s += ''.join(f'<circle cx="{220 + i * 28}" cy="176" r="10" fill="{c}"/>' for i, c in enumerate(
        ["#3584e4", "#e95420", "#26a269", "#9141ac", "#e5a50a", "#c01c28", "#2190a4"]))
    s += '<circle cx="416" cy="176" r="10" fill="none" stroke="{acc}" stroke-width="3"/>'
    s += '<path d="M190 205 h260" stroke="{line}" stroke-width="6" stroke-linecap="round"/>'
    s += '<path d="M190 205 h180" stroke="{acc}" stroke-width="6" stroke-linecap="round"/><circle cx="370" cy="205" r="9" fill="{card}" stroke="{acc}" stroke-width="3"/>'
    s += _badge(26, 14, 1) + _badge(188, 176, 2) + _badge(168, 205, 3)
    return 640, 220, s


# ---- загрузочные флешки
def _disc(x, y, r=20, col="{acc}"):
    return (f'<circle cx="{x}" cy="{y}" r="{r}" fill="{col}"/>'
            f'<circle cx="{x}" cy="{y}" r="{r * .62:.1f}" fill="#fff" opacity=".25"/>'
            f'<circle cx="{x}" cy="{y}" r="{r * .2:.1f}" fill="{{card}}"/>')


def _stick(x, y, w=150, h=64, col="{acc}"):
    """Флешка лежит горизонтально: корпус и разъём справа."""
    return (f'<rect x="{x + w}" y="{y + h * .22:.1f}" width="{h * .42:.1f}" height="{h * .56:.1f}" rx="3" '
            f'fill="{{mut}}" opacity=".55"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{col}"/>')


def _chip(x, y, text, col="{acc}", w=None):
    w = w or 12 + 8.2 * len(text)
    return (f'<rect x="{x}" y="{y}" width="{w:.0f}" height="22" rx="11" fill="{col}"/>'
            f'<text x="{x + w / 2:.0f}" y="{y + 15.5}" text-anchor="middle" font-size="12" font-weight="bold" '
            f'font-family="sans-serif" fill="#fff">{text}</text>')


def _arrow(x1, y1, x2, y2, col="{mut}"):
    import math
    a = math.atan2(y2 - y1, x2 - x1)
    hx1, hy1 = x2 - 11 * math.cos(a - .45), y2 - 11 * math.sin(a - .45)
    hx2, hy2 = x2 - 11 * math.cos(a + .45), y2 - 11 * math.sin(a + .45)
    return (f'<path d="M{x1} {y1} L{x2} {y2}" stroke="{col}" stroke-width="2.4" stroke-dasharray="5 5"/>'
            f'<path d="M{hx1:.1f} {hy1:.1f} L{x2} {y2} L{hx2:.1f} {hy2:.1f}" fill="none" stroke="{col}" '
            f'stroke-width="2.4" stroke-linecap="round"/>')


SYS = ["#87cf3e", "#e95420", "#0078d4", "#51a2da", "#1793d1", "#a80030"]


def svg_usbways():
    """1 — один образ на всю флешку; 2 — несколько образов и меню выбора."""
    s = '<rect x="10" y="10" width="620" height="250" rx="16" fill="{card}" stroke="{line}"/>'
    s += '<line x1="320" y1="30" x2="320" y2="240" stroke="{line}" stroke-width="2"/>'
    # обычная запись
    s += _disc(80, 90, 28, SYS[2]) + _chip(52, 130, "ISO", "{mut}", 56)
    s += _arrow(125, 90, 175, 90)
    s += _stick(185, 62, 92, 56, SYS[2])
    s += '<rect x="197" y="74" width="68" height="32" rx="6" fill="#fff" opacity=".28"/>'
    s += _badge(36, 40, 1)
    # мультизагрузка
    s += _badge(346, 40, 2)
    for i, c in enumerate(SYS[:4]):
        s += _disc(378 + (i % 2) * 46, 70 + (i // 2) * 46, 18, c)
    s += _arrow(450, 93, 488, 93)
    s += _stick(495, 62, 92, 56, "{acc}")
    for i, c in enumerate(SYS[:4]):
        s += f'<rect x="{503 + i * 19}" y="74" width="15" height="32" rx="4" fill="{c}"/>'
    s += '<rect x="356" y="160" width="250" height="84" rx="10" fill="#1e1e1e"/>'
    for i, c in enumerate(SYS[:4]):
        y = 170 + i * 17
        if i == 1:
            s += f'<rect x="362" y="{y - 2}" width="238" height="15" rx="4" fill="{{acc}}" opacity=".85"/>'
        s += f'<rect x="370" y="{y + 1}" width="9" height="9" rx="2" fill="{c}"/>'
        s += f'<rect x="386" y="{y + 3}" width="{120 + (i * 37) % 70}" height="5" rx="2.5" fill="#fff" opacity=".8"/>'
    return 640, 270, s


def svg_usblayout():
    """Как устроена мультизагрузочная флешка: большой раздел с папкой iso и маленький — с загрузчиком."""
    s = '<rect x="10" y="10" width="620" height="200" rx="16" fill="{card}" stroke="{line}"/>'
    s += '<rect x="560" y="80" width="46" height="70" rx="6" fill="{mut}" opacity=".5"/>'
    s += '<rect x="34" y="40" width="530" height="150" rx="22" fill="{bg}" stroke="{acc}" stroke-width="3"/>'
    s += '<rect x="50" y="56" width="400" height="118" rx="12" fill="{acc}" opacity=".12" stroke="{acc}"/>'
    s += _chip(62, 66, "exFAT", "{acc}")
    s += _folder(70, 102, 56)
    s += '<text x="98" y="160" text-anchor="middle" font-size="13" font-weight="bold" font-family="monospace" fill="{fg}">iso</text>'
    for i, c in enumerate(SYS[:5]):
        s += _disc(170 + i * 54, 122, 20, c)
    s += _arrow(136, 122, 145, 122)
    s += '<rect x="462" y="56" width="88" height="118" rx="12" fill="{ok}" opacity=".14" stroke="{ok}"/>'
    s += _chip(486, 66, "FAT", "{ok}")
    s += _chip(474, 104, "UEFI", "{ok}", 64)
    s += _chip(474, 136, "BIOS", "{ok}", 64)
    s += _badge(50, 56, 1) + _badge(462, 56, 2)
    return 640, 220, s


def svg_usbmenu():
    """Меню при загрузке: выбор системы → Linux или установка Windows."""
    s = '<rect x="10" y="10" width="620" height="260" rx="16" fill="{card}" stroke="{line}"/>'
    s += '<rect x="30" y="30" width="290" height="220" rx="10" fill="#121212"/>'
    rows = SYS[:5] + ["#777"]
    for i, c in enumerate(rows):
        y = 52 + i * 30
        if i == 3:
            s += f'<rect x="40" y="{y - 6}" width="270" height="26" rx="5" fill="{{acc}}"/>'
        s += f'<rect x="52" y="{y}" width="14" height="14" rx="3" fill="{c}"/>'
        s += f'<rect x="76" y="{y + 4}" width="{150 - (i * 23) % 60}" height="6" rx="3" fill="#fff" opacity=".85"/>'
    s += '<rect x="52" y="232" width="70" height="5" rx="2.5" fill="#fff" opacity=".35"/>'
    s += _arrow(330, 110, 392, 70) + _arrow(330, 160, 392, 196)
    # Linux: рабочий стол
    s += '<rect x="400" y="30" width="210" height="96" rx="10" fill="#87cf3e" opacity=".9"/>'
    s += '<rect x="400" y="112" width="210" height="14" rx="0" fill="#000" opacity=".35"/>'
    s += '<rect x="440" y="48" width="120" height="54" rx="6" fill="{card}"/>'
    s += '<rect x="440" y="48" width="120" height="12" rx="6" fill="{line}"/>'
    # Windows: синий экран установщика
    s += '<rect x="400" y="150" width="210" height="100" rx="10" fill="#0067b8"/>'
    s += '<rect x="440" y="170" width="130" height="62" rx="6" fill="#fff"/>'
    s += '<rect x="452" y="184" width="70" height="7" rx="3.5" fill="#0067b8"/>'
    s += '<rect x="452" y="198" width="100" height="5" rx="2.5" fill="{line}"/>'
    s += '<rect x="520" y="214" width="40" height="12" rx="3" fill="#0067b8"/>'
    s += _badge(30, 30, 1) + _badge(400, 30, 2) + _badge(400, 150, 3)
    return 640, 280, s


def svg_usbsteps():
    """Порядок работы: подготовить → добавить образы → меню обновляется само → пробный запуск."""
    s = '<rect x="10" y="10" width="620" height="170" rx="16" fill="{card}" stroke="{line}"/>'
    xs = [24, 176, 328, 480]
    for i, x in enumerate(xs):
        s += f'<rect x="{x}" y="30" width="136" height="130" rx="12" fill="{{bg}}" stroke="{{line}}"/>'
        s += _badge(x + 20, 50, i + 1)
        if i < 3:
            s += _arrow(x + 138, 95, x + 150, 95)
    # 1 подготовить: флешка и молния
    s += _stick(48, 80, 70, 36, "{red}")
    s += '<path d="M86 84 L76 100 L86 100 L80 114 L96 94 L86 94 Z" fill="#fff"/>'
    # 2 добавить: диск и плюс
    s += _disc(232, 100, 26, SYS[0])
    s += '<circle cx="262" cy="124" r="13" fill="{acc}"/><path d="M262 117 v14 M255 124 h14" stroke="#fff" stroke-width="3"/>'
    # 3 автообновление: круговые стрелки и список
    s += '<path d="M370 100 a26 26 0 1 1 8 19" fill="none" stroke="{ok}" stroke-width="4"/>'
    s += '<path d="M366 112 L378 121 L382 107" fill="none" stroke="{ok}" stroke-width="4" stroke-linecap="round"/>'
    for k in range(3):
        s += f'<rect x="{386}" y="{88 + k * 9}" width="20" height="5" rx="2.5" fill="{{fg}}" opacity=".55"/>'
    # 4 пробный запуск: монитор и play
    s += '<rect x="510" y="72" width="80" height="54" rx="6" fill="{fg}" opacity=".85"/>'
    s += '<rect x="540" y="128" width="20" height="10" fill="{fg}" opacity=".6"/>'
    s += '<path d="M541 86 L541 112 L563 99 Z" fill="{acc}"/>'
    return 640, 190, s



SVGS = {"window": svg_window, "dual": svg_dual, "copy": svg_copy, "cloud": svg_cloud, "search": svg_search,
        "preview": svg_preview, "themes": svg_themes,
        "usbways": svg_usbways, "usblayout": svg_usblayout, "usbmenu": svg_usbmenu, "usbsteps": svg_usbsteps}


def render_svg(name, width):
    from PySide6.QtSvg import QSvgRenderer
    w, h, body = SVGS[name]()
    pal = _pal()
    for k, v in pal.items():
        body = body.replace("{" + k + "}", v)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{body}</svg>'
    scale = 2.0
    pm = QPixmap(int(width * scale), int(width * h / w * scale))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(p, QRectF(0, 0, pm.width(), pm.height()))
    p.end()
    return pm, int(width * h / w)


def render_drives(width):
    """Легенда видов дисков — настоящими значками программы и переведёнными подписями."""
    from .driveicons import drive_pixmap
    from .utils import drive_kind_name
    kinds = ["system", "nvme", "ssd", "hdd", "extssd", "exthdd", "flash", "sdcard", "optical", "removable",
             "virtual", "network"]
    cols, cell_h = 6, 112
    scale = 2.0
    h = cell_h * 2 + 10
    pm = QPixmap(int(width * scale), int(h * scale))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(scale, scale)
    cw = width / cols
    f = QFont()
    f.setPointSizeF(8.5)
    p.setFont(f)
    for i, k in enumerate(kinds):
        x, y = (i % cols) * cw, (i // cols) * cell_h
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.c["base"]))
        p.drawRoundedRect(QRectF(x + 4, y + 4, cw - 8, cell_h - 8), 12, 12)
        icon = drive_pixmap(k, 56, "", theme.accent)
        p.drawPixmap(QRectF(x + cw / 2 - 28, y + 12, 56, 56), icon, QRectF(icon.rect()))
        p.setPen(QColor(theme.c["text"]))
        p.drawText(QRectF(x + 6, y + 72, cw - 12, 32), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
                   drive_kind_name(k))
    p.end()
    return pm, h


# ----------------------------------------------------------------- окно справки
class HelpView(QTextBrowser):
    """Картинки инфографики отдаём сами: так они не теряются при смене раздела."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.images = {}

    def loadResource(self, rtype, url):
        key = url.toString()
        if key in self.images:
            return self.images[key]
        return super().loadResource(rtype, url)


class HelpDialog(CsdDialog):
    def __init__(self, parent=None, section=None):
        super().__init__(parent)
        self.data = load_help()
        self.setWindowTitle(self.data.get("title", tr('Справка')))
        self.resize(1060, 720)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        left = QWidget()
        left.setObjectName("HelpNav")
        left.setFixedWidth(290)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(12, 12, 8, 12)
        ll.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText(self.data.get("search", tr('Поиск по справке…')))
        self.search.textChanged.connect(self._filter)
        ll.addWidget(self.search)
        self.nav = QListWidget()
        self.nav.setObjectName("SettingsNav")
        self.nav.setIconSize(QSize(18, 18))
        ll.addWidget(self.nav, 1)
        lay.addWidget(left)
        self.view = HelpView()
        self.view.setOpenExternalLinks(True)
        self.view.setObjectName("HelpView")
        self.view.document().setDocumentMargin(26)
        lay.addWidget(self.view, 1)
        for sec in self.data.get("sections", []):
            it = QListWidgetItem(icons.svg_icon(sec.get("icon", "info"), theme.accent), sec["title"])
            it.setData(Qt.UserRole, sec["id"])
            self.nav.addItem(it)
        self.nav.currentRowChanged.connect(self._show)
        self._img_w = 640
        self._loaded = set()
        self._heights = {}
        start = 0
        for i, sec in enumerate(self.data.get("sections", [])):
            if sec["id"] == section:
                start = i
        self.nav.setCurrentRow(start)

    def _css(self):
        c, acc = theme.c, theme.accent
        return f"""
        body {{ color: {c['text']}; font-size: 10.5pt; line-height: 145%; }}
        h1 {{ font-size: 21pt; font-weight: 300; margin: 0 0 6px 0; }}
        h2 {{ font-size: 13pt; font-weight: 500; margin: 18px 0 4px 0; color: {acc}; }}
        b {{ font-weight: 500; }}
        p {{ margin: 6px 0; }}
        li {{ margin: 3px 0; }}
        .lead {{ color: {c['muted']}; font-size: 11pt; }}
        .key {{ background: {theme.rgba(c['text'], 0.08)}; font-family: monospace; font-weight: 500; }}
        .tip {{ background: {theme.rgba(acc, 0.12)}; }}
        td {{ padding: 4px 10px; }}
        th {{ padding: 4px 10px; color: {c['muted']}; text-align: left; }}
        a {{ color: {acc}; }}
        .ver {{ background: {theme.rgba(acc, 0.10)}; margin: 14px 0 6px 0; }}
        .badge {{ background: {acc}; color: #ffffff; font-size: 17pt; font-weight: 300; }}
        .vtitle {{ font-size: 13pt; font-weight: 500; }}
        .muted {{ color: {c['muted']}; }}
        """

    def _image(self, name):
        doc = self.view.document()
        url = QUrl(f"img:{name}")
        if name not in self._loaded:
            if name == "drives":
                pm, h = render_drives(self._img_w)
            else:
                pm, h = render_svg(name, self._img_w)
            pm.setDevicePixelRatio(2.0)
            self.view.images[url.toString()] = pm
            doc.addResource(QTextDocument.ImageResource, url, pm)
            self._loaded.add(name)
            self._heights[name] = h
        h = self._heights.get(name, 300)
        return f'<p align="center"><img src="img:{name}" width="{self._img_w}" height="{h}"></p>'

    def _shortcuts(self):
        from . import shortcuts
        cfg = {}
        try:
            from .app import MainWindow
            cfg = MainWindow.windows[0].cfg if MainWindow.windows else {}
        except Exception:
            pass
        rows = "".join(f'<tr><td><span class="key">&nbsp;{k}&nbsp;</span></td><td>{v}</td></tr>'
                       for k, v in shortcuts.rows(cfg))
        return f'<table cellspacing="2">{rows}</table>'

    def _show(self, row):
        secs = self.data.get("sections", [])
        if row < 0 or row >= len(secs):
            return
        sec = secs[row]
        html = sec["html"]
        import re
        html = re.sub(r"\{img:(\w+)\}", lambda m: self._image(m.group(1)), html)
        html = html.replace("{shortcuts}", self._shortcuts())
        # «совет» — плашка во всю ширину с отступами (у абзаца фон лёг бы только под текст)
        tip_bg = theme.rgba(theme.accent, 0.12)
        html = re.sub(r'<p class="tip">(.*?)</p>',
                      lambda m: (f'<table width="100%" cellpadding="10" cellspacing="0" style="margin-top:10px">'
                                 f'<tr><td style="background:{tip_bg}">{m.group(1).replace("&nbsp;", " ").strip()}'
                                 f'</td></tr></table>'), html, flags=re.S)
        html = html.replace("{log}", os.path.join("~", ".cache", "prism-files", "prism-files.log"))
        self.view.document().setDefaultStyleSheet(self._css())
        self.view.setHtml(f"<h1>{sec['title']}</h1>{html}")
        self.view.verticalScrollBar().setValue(0)

    def _filter(self, text):
        t = text.strip().lower()
        first = -1
        for i, sec in enumerate(self.data.get("sections", [])):
            match = not t or t in sec["title"].lower() or t in sec["html"].lower()
            self.nav.item(i).setHidden(not match)
            if match and first < 0:
                first = i
        if t and first >= 0 and self.nav.item(self.nav.currentRow()).isHidden():
            self.nav.setCurrentRow(first)


def show_help(parent=None, section=None):
    dlg = HelpDialog(parent, section)
    dlg.exec()
