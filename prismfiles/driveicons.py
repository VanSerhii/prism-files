# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Крупные понятные иконки дисков (как в Проводнике Windows и Deepin): SSD, HDD, флешка, системный
диск — и цветная плашка с файловой системой (NTFS, APFS, ext4…)."""
from PySide6.QtCore import Qt, QByteArray, QRectF
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont, QPen
from PySide6.QtSvg import QSvgRenderer

# Иконки в духе macOS Big Sur: вертикальный «кирпичик» накопителя с серой нижней планкой и
# индикатором, а на корпусе — тиснёный символ вида накопителя. У флешки, карты памяти и
# оптического диска — своя узнаваемая форма. Цвета подобраны так, чтобы виды не путались,
# а системный диск и флешка окрашиваются в акцент темы.

# вид: (верх градиента, низ градиента, символ, цвет символа или None = тиснение)
_STYLE = {
    "system":    ("#eceef1", "#b9bdc4", "home", "{accent}"),
    "nvme":      ("#5d6a7d", "#2f3743", "m2", None),
    "ssd":       ("#93a3b9", "#5d6d84", "chip", None),
    "hdd":       ("#d3dce6", "#93a1b2", "platter", None),
    "extssd":    ("#34d399", "#05966b", "bolt", None),
    "exthdd":    ("#fcc935", "#f08c0a", "plug", None),
    "removable": ("#f7f7f8", "#d2d3d7", "down", None),
    "virtual":   ("#b69cfc", "#7444e0", "cube", None),
    "network":   ("#6fe3f7", "#0aa5c8", "globe", None),
}

_GLYPH = {
    "home": '<path d="M24 28.5 32 21l8 7.5V37a1.5 1.5 0 0 1-1.5 1.5H35v-6h-6v6h-3.5A1.5 1.5 0 0 1 24 37z"/>',
    "m2": '<rect x="22" y="22" width="20" height="13" rx="1.5"/><rect x="24.5" y="24.5" width="6" height="8" rx="1" '
          'fill="#fff" opacity=".35"/><rect x="32.5" y="24.5" width="7" height="8" rx="1" fill="#fff" opacity=".35"/>'
          '<rect x="38" y="35" width="3" height="3"/><rect x="23" y="35" width="13" height="3"/>',
    "chip": '<rect x="24" y="22" width="16" height="16" rx="2.5"/><rect x="28" y="26" width="8" height="8" rx="1" '
            'fill="#fff" opacity=".35"/><path d="M27 19v3M32 19v3M37 19v3M27 38v3M32 38v3M37 38v3M21 25h3M21 30h3'
            'M21 35h3M40 25h3M40 30h3M40 35h3" stroke-width="1.6" stroke-linecap="round" fill="none" stroke="{gc}"/>',
    "platter": '<circle cx="32" cy="30" r="10" fill="none" stroke="{gc}" stroke-width="2.2"/>'
               '<circle cx="32" cy="30" r="3"/><path d="M41 21l-6.5 8" stroke="{gc}" stroke-width="2.4" '
               'stroke-linecap="round" fill="none"/><circle cx="41.5" cy="20.5" r="2"/>',
    "bolt": '<path d="M34.5 18 25 32h6l-2 10 10-14.5h-6z"/>',
    "plug": '<rect x="29" y="17" width="6" height="4" rx="1"/><rect x="27.5" y="20.5" width="9" height="12" rx="2"/>'
            '<rect x="30.8" y="32" width="2.4" height="10" rx="1"/>',
    "down": '<circle cx="32" cy="30" r="10" fill="none" stroke="{gc}" stroke-width="2.4"/>'
            '<path d="M32 24v11M27.5 30.5 32 35l4.5-4.5" fill="none" stroke="{gc}" stroke-width="2.4" '
            'stroke-linecap="round" stroke-linejoin="round"/>',
    "cube": '<path d="M32 19 42 24.5v11L32 41l-10-5.5v-11z" fill="none" stroke="{gc}" stroke-width="2.2" '
            'stroke-linejoin="round"/><path d="M22.5 24.8 32 30l9.5-5.2M32 30v10.5" fill="none" stroke="{gc}" '
            'stroke-width="2.2" stroke-linejoin="round"/>',
    "globe": '<circle cx="32" cy="30" r="10.5" fill="none" stroke="{gc}" stroke-width="2.2"/>'
             '<ellipse cx="32" cy="30" rx="4.6" ry="10.5" fill="none" stroke="{gc}" stroke-width="2"/>'
             '<path d="M22 27h20M22 33.5h20" stroke="{gc}" stroke-width="2" fill="none"/>',
}

_DEFS = """<defs>
<linearGradient id="b" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>
<linearGradient id="sh" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity=".35"/>
<stop offset=".12" stop-color="#fff" stop-opacity="0"/><stop offset=".88" stop-color="#000" stop-opacity="0"/>
<stop offset="1" stop-color="#000" stop-opacity=".18"/></linearGradient>
<linearGradient id="ft" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f2f2f3"/><stop offset="1" stop-color="#b4b6bb"/></linearGradient>
<linearGradient id="gold" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f7d774"/><stop offset="1" stop-color="#c9971c"/></linearGradient>
<linearGradient id="met" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#e5e7eb"/><stop offset=".5" stop-color="#ffffff"/><stop offset="1" stop-color="#a7abb3"/></linearGradient>
<radialGradient id="cd" cx=".5" cy=".5" r=".5"><stop offset=".2" stop-color="#f5f5f7"/><stop offset=".55" stop-color="#d9dce3"/>
<stop offset=".7" stop-color="#c4f1f9"/><stop offset=".8" stop-color="#f5d0fe"/><stop offset=".9" stop-color="#fde68a"/><stop offset="1" stop-color="#cfd3da"/></radialGradient>
</defs>"""


# цвет плашки файловой системы
FS_COLORS = {
    "ntfs": "#2563eb", "fuseblk": "#2563eb", "exfat": "#16a34a", "vfat": "#0d9488", "fat": "#0d9488",
    "fat32": "#0d9488", "ext4": "#ea580c", "ext3": "#ea580c", "ext2": "#ea580c", "btrfs": "#7c3aed",
    "xfs": "#db2777", "f2fs": "#0891b2", "apfs": "#6b7280", "hfsplus": "#6b7280", "iso9660": "#a16207",
    "udf": "#a16207", "zfs": "#4f46e5",
}
_cache = {}


def _shade(hex_color, f):
    """f > 1 — темнее, f < 1 — светлее."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    if f >= 1:
        r, g, b = (int(x / f) for x in (r, g, b))
    else:
        k = 1 - f
        r, g, b = (int(x + (255 - x) * k) for x in (r, g, b))
    return "#%02x%02x%02x" % (r, g, b)


def _drive_svg(kind, accent, dark):
    edge = "#ffffff" if dark else "#000000"
    edge_op = ".28" if dark else ".22"
    shadow = '<ellipse cx="32" cy="59.5" rx="20" ry="2.6" fill="#000" opacity=".22"/>'
    if kind in ("flash", "usb"):
        c1, c2 = _shade(accent, 0.75), _shade(accent, 1.25)
        return (_DEFS.replace("{c1}", c1).replace("{c2}", c2) + shadow +
                # металлический разъём
                '<rect x="23" y="3" width="18" height="15" rx="1.5" fill="url(#met)" stroke="' + edge +
                '" stroke-opacity="' + edge_op + '"/>'
                '<rect x="27" y="7" width="3.2" height="3.2" fill="#6b7280"/><rect x="33.8" y="7" width="3.2" '
                'height="3.2" fill="#6b7280"/>'
                '<rect x="19" y="16" width="26" height="43" rx="6" fill="url(#b)" stroke="' + edge +
                '" stroke-opacity="' + edge_op + '"/><rect x="19" y="16" width="26" height="43" rx="6" fill="url(#sh)"/>'
                # символ USB
                '<g fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" opacity=".9">'
                '<path d="M32 51V27"/><path d="M29 30.5l3-4 3 4"/><path d="M32 46l-6-3.5V38"/><path d="M32 42l6-3.5V35"/></g>'
                '<circle cx="26" cy="37" r="1.7" fill="#fff" opacity=".9"/><rect x="36.5" y="33" width="3" height="3" '
                'fill="#fff" opacity=".9"/>')
    if kind == "sdcard":
        c1, c2 = "#4b8cf7", "#1f4fc9"
        return (_DEFS.replace("{c1}", c1).replace("{c2}", c2) + shadow +
                '<path d="M17 9a4 4 0 0 1 4-4h17l9 9v41a4 4 0 0 1-4 4H21a4 4 0 0 1-4-4z" fill="url(#b)" stroke="' +
                edge + '" stroke-opacity="' + edge_op + '"/>'
                '<path d="M17 9a4 4 0 0 1 4-4h17l9 9v41a4 4 0 0 1-4 4H21a4 4 0 0 1-4-4z" fill="url(#sh)"/>' +
                "".join(f'<rect x="{21 + i * 4.2:.1f}" y="8" width="2.6" height="9" rx=".8" fill="url(#gold)"/>'
                        for i in range(5)) +
                '<rect x="21" y="25" width="22" height="26" rx="3" fill="#fff" opacity=".93"/>'
                '<text x="32" y="43" text-anchor="middle" font-family="DejaVu Sans, sans-serif" font-weight="bold" '
                'font-size="12" fill="#1f4fc9">SD</text>')
    if kind == "optical":
        return (_DEFS + shadow +
                '<circle cx="32" cy="31" r="26" fill="url(#cd)" stroke="' + edge + '" stroke-opacity="' + edge_op + '"/>'
                '<path d="M14 21a20 20 0 0 1 14-9" stroke="#fff" stroke-width="3" stroke-linecap="round" fill="none" opacity=".8"/>'
                '<circle cx="32" cy="31" r="8" fill="#e5e7eb" stroke="#9ca3af" stroke-width=".8"/>'
                '<circle cx="32" cy="31" r="3.2" fill="' + ("#1e1e1e" if dark else "#ffffff") + '" stroke="#9ca3af" stroke-width=".8"/>')
    c1, c2, glyph, gcol = _STYLE.get(kind, _STYLE["hdd"])
    # тиснение: символ чуть темнее корпуса + светлый отблеск снизу
    gc = gcol or _shade(c2, 1.25)
    if kind in ("nvme", "ssd"):
        gc = gcol or _shade(c1, 0.62)
    g = _GLYPH[glyph].replace("{gc}", gc)
    hi = g.replace(gc, "#ffffff")
    glyph_svg = ("" if gcol else f'<g fill="#ffffff" opacity=".4" transform="translate(0 .8)">{hi}</g>') + \
        f'<g fill="{gc}" opacity=".95">{g}</g>'
    band = ('<rect x="12" y="47" width="40" height="11" rx="5" fill="url(#ft)" stroke="' + edge +
            '" stroke-opacity="' + edge_op + '"/>')
    if kind == "system":
        band += ('<rect x="16" y="51" width="11" height="3" rx="1.5" fill="#2b2d31"/>'
                 '<circle cx="40" cy="52.5" r="1.4" fill="#2b2d31"/><circle cx="44" cy="52.5" r="1.4" fill="#2b2d31"/>'
                 '<circle cx="48" cy="52.5" r="1.4" fill="#2b2d31"/>')
    else:
        band += '<circle cx="46.5" cy="52.5" r="1.6" fill="#ffffff" stroke="#9ca3af" stroke-width=".5"/>'
    return (_DEFS.replace("{c1}", c1).replace("{c2}", c2) + shadow +
            '<path d="M12 9a5 5 0 0 1 5-5h30a5 5 0 0 1 5 5v42H12z" fill="url(#b)" stroke="' + edge +
            '" stroke-opacity="' + edge_op + '"/><path d="M12 9a5 5 0 0 1 5-5h30a5 5 0 0 1 5 5v42H12z" fill="url(#sh)"/>' +
            glyph_svg.replace("{accent}", accent) + band).replace("{accent}", accent)


def _svg_pixmap(kind, size, accent):
    from .theme import theme
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">' +
           _drive_svg(kind, accent, getattr(theme, "dark", False)) + "</svg>")
    r = QSvgRenderer(QByteArray(svg.encode()))
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p, QRectF(0, 0, size, size))
    p.end()
    return pm


def drive_pixmap(kind, size, fs="", accent="#3b82f6", system=False, faded=False, dpr=2):
    from .theme import theme
    key = (kind, size, fs, accent, system, faded, dpr, getattr(theme, "dark", False))
    if key in _cache:
        return _cache[key]
    s = int(size * dpr)
    pm = _svg_pixmap(kind, s, accent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    if fs and size >= 40:
        label = {"vfat": "FAT", "hfsplus": "HFS+"}.get(fs.lower(), fs.upper())[:5]
        f = QFont()
        f.setBold(True)
        f.setPixelSize(int(s * 0.15))
        p.setFont(f)
        w = p.fontMetrics().horizontalAdvance(label) + s * 0.1
        h = s * 0.22
        r = QRectF(s - w - s * 0.01, s - h - s * 0.02, w, h)
        p.setPen(QPen(QColor("#ffffff"), s * 0.02))
        p.setBrush(QColor(FS_COLORS.get(fs.lower(), "#64748b")))
        p.drawRoundedRect(r, h / 2.2, h / 2.2)
        p.setPen(QColor("#ffffff"))
        p.drawText(r, Qt.AlignCenter, label)
    p.end()
    if faded:
        out = QPixmap(pm.size())
        out.fill(Qt.transparent)
        q = QPainter(out)
        q.setOpacity(0.72)
        q.drawPixmap(0, 0, pm)
        q.end()
        pm = out
    pm.setDevicePixelRatio(dpr)
    _cache[key] = pm
    return pm


def drive_icon(kind, fs="", accent="#3b82f6", system=False, faded=False):
    icon = QIcon()
    for sz in (24, 32, 48, 64):
        icon.addPixmap(drive_pixmap(kind, sz, fs if sz >= 48 else "", accent, system, faded))
    return icon
