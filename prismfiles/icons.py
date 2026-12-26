# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Собственные линейные иконки интерфейса (SVG), перекрашиваются под тему."""
import os
import subprocess

from PySide6.QtCore import Qt, QByteArray, QRectF, QSize
from PySide6.QtGui import QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer

_P = {
    "back": '<path d="M15 18l-6-6 6-6"/>',
    "forward": '<path d="M9 18l6-6-6-6"/>',
    "up": '<path d="M12 19V5M5 12l7-7 7 7"/>',
    "refresh": '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M21 21l-5-5"/>',
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/>'
            '<rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/>',
    "details": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M3 14.5h18M9 9v11"/>',
    "win-min": '<path d="M7 12.5h10"/>',
    "win-max": '<rect x="7" y="7" width="10" height="10" rx="1.5"/>',
    "win-restore": '<rect x="6" y="9" width="9" height="9" rx="1.5"/><path d="M9 9V6.5h8.5V15H15"/>',
    "win-close": '<path d="M8 8l8 8M16 8l-8 8"/>',
    "eject": '<path d="M5.5 14h13L12 6.5z"/><path d="M5.5 18h13"/>',
    "palette": '<path d="M12 3a9 9 0 1 0 0 18c1.4 0 2-1 2-2 0-1.4-1.2-1.6-1.2-3 0-1 .8-1.8 1.8-1.8H17a4 4 0 0 0 4-4C21 6.4 17 3 12 3z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7" r="1"/><circle cx="15" cy="7.5" r="1"/>',
    "network": '<rect x="9" y="3" width="6" height="5" rx="1"/><rect x="3" y="16" width="6" height="5" rx="1"/><rect x="15" y="16" width="6" height="5" rx="1"/><path d="M12 8v4M6 16v-2h12v2"/>',
    "desktop": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    "doc": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
    "download": '<circle cx="12" cy="12" r="9"/><path d="M12 7v9M8 12.5l4 4 4-4"/>',
    "image": '<rect x="3" y="4" width="18" height="16" rx="2.5"/><circle cx="8.5" cy="9.5" r="1.6"/><path d="M21 16l-5-5-9 9"/>',
    "music": '<path d="M9 18V5l11-2v13"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
    "video": '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M10 9.5v5l4.5-2.5z"/>',
    "server": '<rect x="4" y="4" width="16" height="7" rx="2"/><rect x="4" y="13" width="16" height="7" rx="2"/><path d="M8 7.5h.01M8 16.5h.01"/>',
    "dual": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M12 4v16"/>',
    "preview": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M15 4v16"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "moon": '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "close": '<path d="M18 6L6 18M6 6l12 12"/>',
    "folder-plus": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M12 10v6M9 13h6"/>',
    "file-plus": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M12 11v6M9 14h6"/>',
    "home": '<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/>',
    "play": '<path d="M8 5v14l11-7z"/>',
    "pause": '<path d="M8 5v14M16 5v14"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "transfer": '<path d="M7 4v16M4 17l3 3 3-3M17 20V4M14 7l3-3 3 3"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/><circle cx="12" cy="16" r="1"/>',
    "unlock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 7.5-2"/><circle cx="12" cy="16" r="1"/>',
    "send": '<path d="M21 3L10 14M21 3l-7 18-4-7-7-4z"/>',
    "star": '<path d="M12 3l2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.2l1-6.2L3 9.6l6.2-.9z"/>',
    "tag": '<path d="M20.6 13.4l-7.2 7.2a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8z"/><circle cx="7.5" cy="7.5" r="1.2"/>',
    "drive": '<rect x="2" y="13" width="20" height="7" rx="2"/><path d="M5 13l2.5-7h9L19 13"/><circle cx="17.5" cy="16.5" r="0.8"/>',
    "usb": '<rect x="7" y="9" width="10" height="13" rx="2"/><path d="M9 9V3h6v6M10.5 5h0M13.5 5h0"/>',
    "trash": '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
    "menu": '<circle cx="12" cy="5" r="1.2"/><circle cx="12" cy="12" r="1.2"/><circle cx="12" cy="19" r="1.2"/>',
    "copy": '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/>',
    "cut": '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M20 4L8.1 15.9M14.5 14.5L20 20M8.1 8.1L12 12"/>',
    "paste": '<rect x="5" y="4" width="14" height="17" rx="2"/><rect x="9" y="2" width="6" height="4" rx="1"/>',
    "rename": '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
    "terminal": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9l3 3-3 3M13 15h4"/>',
    "pie": '<path d="M21 15.5A9 9 0 1 1 8.5 3"/><path d="M21 12A9 9 0 0 0 12 3v9z"/>',
    "computer": '<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/>',
    "eye": '<path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z"/><circle cx="12" cy="12" r="3"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 16v-5M12 8h0"/>',
    "settings": '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    "archive": '<rect x="3" y="4" width="18" height="4" rx="1"/><path d="M5 8v11a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8M10 12h4"/>',
    "restore": '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/>',
    "open": '<path d="M14 3h7v7M10 14L21 3M19 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h5"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "disc": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/><path d="M12 6.5a5.5 5.5 0 0 0-5.5 5.5"/>',
    # «установщик системы»: окно со стрелкой. Не логотип Windows — чужие логотипы в программе не рисуются
    "windows": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 8h18M12 11v6M9 14l3 3 3-3"/>',
    "check": '<path d="M20 6L9 17l-5-5"/>',
    "chevron-down": '<path d="M6 9l6 6 6-6"/>',
    "keyboard": '<rect x="2" y="6" width="20" height="12" rx="2"/><path d="M6 10h0M10 10h0M14 10h0M18 10h0M8 14h8"/>',
    "note": '<path d="M5 3h10l4 4v14H5z"/><path d="M14 3v5h5M8 12h8M8 16h5"/>',
    "photos": '<rect x="3" y="7" width="14" height="13" rx="2"/><path d="M7 4h12a2 2 0 0 1 2 2v10"/><path d="M3 17l4-4 3 3 3-3 4 4"/>',
    "session": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 9h18M8 5v4M13 5v4"/>',
    "chevron-up": '<path d="M6 15l6-6 6 6"/>',
    "sidebar": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16M5.5 8h1.5M5.5 11h1.5M5.5 14h1.5"/>',
}

_cache = {}
_color = "#333333"


def set_icon_color(color_hex):
    global _color
    if color_hex != _color:
        _color = color_hex
        _cache.clear()


def svg_icon(name, color=None, size=20):
    color = color or _color
    key = (name, color, size)
    if key in _cache:
        return _cache[key]
    body = _P.get(name, _P["info"])
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           f'stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
           f'{body}</svg>')
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    icon = QIcon()
    for scale in (1, 2):
        pm = QPixmap(QSize(size * scale, size * scale))
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        renderer.render(p, QRectF(0, 0, size * scale, size * scale))
        p.end()
        pm.setDevicePixelRatio(scale)
        icon.addPixmap(pm)
    _cache[key] = icon
    return icon


def tile_icon(name, color, size=22):
    """Значок раздела настроек: белый рисунок на цветной скруглённой плитке (как в «Параметрах» GNOME)."""
    from PySide6.QtGui import QColor
    key = ("tile", name, color, size)
    if key in _cache:
        return _cache[key]
    glyph = svg_icon(name, "#ffffff", size)
    icon = QIcon()
    for scale in (1, 2):
        pm = QPixmap(QSize(size * scale, size * scale))
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(0, 0, size * scale, size * scale), 6 * scale, 6 * scale)
        inner = int(size * scale * 0.64)
        off = (size * scale - inner) // 2
        p.drawPixmap(off, off, glyph.pixmap(QSize(inner, inner)))
        p.end()
        pm.setDevicePixelRatio(scale)
        icon.addPixmap(pm)
    _cache[key] = icon
    return icon


def _gsetting(schema, key):
    try:
        out = subprocess.run(["gsettings", "get", schema, key], capture_output=True,
                             text=True, timeout=2).stdout.strip()
        return out.strip("'") or None
    except Exception:
        return None


_last_theme = [None]


def system_icon_theme():
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    theme = None
    if "cinnamon" in desktop:
        theme = _gsetting("org.cinnamon.desktop.interface", "icon-theme")
    if not theme:
        theme = _gsetting("org.gnome.desktop.interface", "icon-theme")
    if not theme and "mate" in desktop:
        theme = _gsetting("org.mate.interface", "icon-theme")
    return theme


def icon_theme_changed():
    """Пользователь сменил тему значков (в том числе на стороннюю: Papirus, Tela и т. п.)?
    Если да — подхватываем её и возвращаем True."""
    t = system_icon_theme()
    if t and t != _last_theme[0]:
        setup_icon_theme()
        return True
    return False


def setup_icon_theme():
    """Берём системную тему иконок (Ubuntu: Yaru, Mint: Mint-Y), чтобы иконки файлов были родными."""
    theme = None
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    if "cinnamon" in desktop or "x-cinnamon" in desktop:
        theme = _gsetting("org.cinnamon.desktop.interface", "icon-theme")
    if not theme:
        theme = _gsetting("org.gnome.desktop.interface", "icon-theme")
    if not theme and "mate" in desktop:
        theme = _gsetting("org.mate.interface", "icon-theme")
    candidates = [theme, "Yaru", "Mint-Y", "Papirus", "Adwaita", "breeze", "hicolor"]
    search = QIcon.themeSearchPaths()
    for extra in (os.path.expanduser("~/.local/share/icons"), os.path.expanduser("~/.icons"),
                  "/usr/share/icons", "/usr/local/share/icons"):
        if extra not in search:
            search.append(extra)
    QIcon.setThemeSearchPaths(search)
    for t in candidates:
        if t and any(os.path.isdir(os.path.join(p, t)) for p in search):
            QIcon.setThemeName(t)
            break
    if hasattr(QIcon, "setFallbackThemeName"):
        QIcon.setFallbackThemeName("Adwaita" if theme != "Adwaita" else "hicolor")
    _last_theme[0] = theme


def theme_icon(*names, fallback=None):
    for n in names:
        if n and QIcon.hasThemeIcon(n):
            return QIcon.fromTheme(n)
    return fallback if fallback is not None else QIcon()
