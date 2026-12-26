# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Светлая и тёмная темы, акцентный цвет, таблица стилей."""
import subprocess

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette, QColor
from PySide6.QtWidgets import QApplication, QMenu

from . import icons
from .i18n import tr

ACCENTS = {
    tr('Синий'): "#3b82f6",
    tr('Бирюзовый'): "#14b8a6",
    tr('Зелёный'): "#22c55e",
    tr('Оранжевый'): "#f97316",
    tr('Розовый'): "#ec4899",
    tr('Фиолетовый'): "#8b5cf6",
    tr('Красный'): "#ef4444",
    tr('Графит'): "#64748b",
}

def _pal(window, base, alt, sidebar, text, muted, border, hover, tab, tab_active, input_, bar_bg,
         toolbar=None):
    return {"window": window, "base": base, "alt": alt, "sidebar": sidebar, "text": text, "muted": muted,
            "border": border, "hover": hover, "toolbar": toolbar or window, "tab": tab,
            "tab_active": tab_active, "input": input_, "bar_bg": bar_bg, "shadow": "#000000"}


LIGHT = _pal("#f6f7f9", "#ffffff", "#f9fafb", "#eef0f4", "#1f2329", "#6b7280", "#e3e6eb", "#e8ebf0",
             "#f6f7f9", "#ffffff", "#ffffff", "#dfe3ea")
DARK = _pal("#1c1e22", "#202328", "#24272d", "#17191c", "#e6e8eb", "#9aa1ab", "#2e3238", "#2c3036",
            "#17191c", "#2a2e35", "#2a2d33", "#353a42")

YARU = _pal("#f7f7f8", "#ffffff", "#fafafb", "#efeff2", "#26262a", "#6f6f78", "#e4e4e9", "#e9e9ee",
            "#f7f7f8", "#ffffff", "#ffffff", "#e1e2e8", toolbar="#f7f7f8")
YARU_DARK = _pal("#242424", "#1e1e1e", "#262626", "#303030", "#ffffff", "#9a9996", "#3a3a3a", "#383838",
                 "#2a2a2a", "#3a3a3a", "#3a3a3a", "#4a4a4a", toolbar="#303030")
MINT_Y = _pal("#f3f3f3", "#ffffff", "#f9f9f9", "#ececec", "#2e2e2e", "#6e6e6e", "#d9d9d9", "#e4e4e4",
              "#f3f3f3", "#ffffff", "#ffffff", "#d4d4d4", toolbar="#f3f3f3")
MINT_Y_DARK = _pal("#2f2f2f", "#353535", "#333333", "#2a2a2a", "#dadada", "#9a9a9a", "#232323", "#404040",
                   "#262626", "#3a3a3a", "#404040", "#505050", toolbar="#2a2a2a")

# ключ: (название, палитра, тёмная?, рекомендуемый акцент)
THEMES = {
    "yaru": ("Yaru", YARU, False, "#E95420"),
    "yaru-dark": ("Yaru Dark", YARU_DARK, True, "#E95420"),
    "mint-y": ("Mint-Y", MINT_Y, False, "#35a854"),
    "mint-y-dark": ("Mint-Y Dark", MINT_Y_DARK, True, "#35a854"),
    "light": (tr('Светлая'), LIGHT, False, "#3b82f6"),
    "mica": (tr('Светлая мягкая'), _pal("#f3f3f3", "#fbfbfb", "#f6f6f6", "#ebeff5", "#1b1b1b", "#5f6368", "#e3e3e3",
                                  "#e8edf4", "#e7ebf1", "#fbfbfb", "#ffffff", "#d9e0ea"), False, "#0067c0"),
    "latte": ("Catppuccin Latte", _pal("#e6e9ef", "#eff1f5", "#e9ecf2", "#dce0e8", "#4c4f69", "#6c6f85", "#ccd0da",
                                       "#dfe3ea", "#dce0e8", "#eff1f5", "#eff1f5", "#bcc0cc"), False, "#8839ef"),
    "rose": ("Rosé Pine Dawn", _pal("#faf4ed", "#fffaf3", "#f8f1e9", "#f2e9e1", "#575279", "#797593", "#dfdad9",
                                    "#f2e9e1", "#f2e9e1", "#fffaf3", "#fffaf3", "#dfdad9"), False, "#d7827e"),
    "dark": (tr('Тёмная'), DARK, True, "#3b82f6"),
    "graphite": (tr('Графит'), _pal("#202020", "#272727", "#2b2b2b", "#1b1b1b", "#f3f3f3", "#a0a0a0", "#333333",
                                "#323232", "#1a1a1a", "#2d2d2d", "#2d2d2d", "#3a3a3a"), True, "#60cdff"),
    "nord": ("Nord", _pal("#2e3440", "#3b4252", "#353c4a", "#292e39", "#eceff4", "#a3acbd", "#434c5e",
                          "#434c5e", "#272c36", "#3b4252", "#3b4252", "#4c566a"), True, "#88c0d0"),
    "mocha": ("Catppuccin Mocha", _pal("#181825", "#1e1e2e", "#232334", "#11111b", "#cdd6f4", "#a6adc8", "#313244",
                                       "#313244", "#11111b", "#1e1e2e", "#1e1e2e", "#45475a"), True, "#cba6f7"),
    "dracula": ("Dracula", _pal("#282a36", "#2f3241", "#303343", "#21222c", "#f8f8f2", "#a3a6c2", "#3b3e51",
                                "#3a3d4f", "#1e1f29", "#343746", "#343746", "#44475a"), True, "#bd93f9"),
    "tokyo": ("Tokyo Night", _pal("#1a1b26", "#1f2335", "#222639", "#16161e", "#c0caf5", "#9aa5ce", "#2a2e42",
                                  "#292e42", "#16161e", "#24283b", "#24283b", "#3b4261"), True, "#7aa2f7"),
    "gruvbox": ("Gruvbox", _pal("#282828", "#32302f", "#35302d", "#1d2021", "#ebdbb2", "#a89984", "#3c3836",
                                "#3c3836", "#1d2021", "#3c3836", "#3c3836", "#504945"), True, "#fe8019"),
}


# какие темы показывать в каждом стиле (общие современные темы — в обоих)
_COMMON = ["mica", "latte", "rose", "graphite", "nord", "mocha", "dracula", "tokyo", "gruvbox"]
SKIN_THEMES = {
    "ubuntu": ["yaru", "yaru-dark"] + _COMMON,
    "mint": ["mint-y", "mint-y-dark", "light", "dark"] + _COMMON,
}
SKIN_DEFAULTS = {"ubuntu": ("yaru", "yaru-dark"), "mint": ("mint-y", "mint-y-dark")}

# акцентные цвета: как в Yaru (Ubuntu) и Mint-Y (Linux Mint)
SKIN_ACCENTS = {
    "ubuntu": [("Ubuntu", "#E95420"), ("Bark", "#787859"), ("Sage", "#657b69"), ("Olive", "#4B8501"),
               ("Viridian", "#03875B"), ("Prussian green", "#308280"), ("Blue", "#0073E5"),
               ("Purple", "#7764D8"), ("Magenta", "#B34CB3"), ("Red", "#DA3450")],
    "mint": [("Mint", "#35a854"), ("Aqua", "#1f9ede"), ("Blue", "#0c75de"), ("Teal", "#199ca8"),
             ("Purple", "#8c5dd9"), ("Pink", "#e54980"), ("Red", "#e82127"), ("Orange", "#ff7139"),
             ("Sand", "#c5a07c"), ("Grey", "#70737a")],
}
_YARU_NAMES = {"bark": "#787859", "sage": "#657b69", "olive": "#4B8501", "viridian": "#03875B",
               "prussiangreen": "#308280", "blue": "#0073E5", "purple": "#7764D8", "magenta": "#B34CB3",
               "red": "#DA3450"}
_MINT_NAMES = {"aqua": "#1f9ede", "blue": "#0c75de", "teal": "#199ca8", "purple": "#8c5dd9",
               "pink": "#e54980", "red": "#e82127", "orange": "#ff7139", "sand": "#c5a07c",
               "grey": "#70737a", "brown": "#b5803c"}
_GNOME_ACCENTS = {"blue": "#3584e4", "teal": "#2190a4", "green": "#3a944a", "yellow": "#c88800",
                  "orange": "#ed5b00", "red": "#e62d42", "pink": "#d56199", "purple": "#9141ac",
                  "slate": "#6f8396"}


def _gs(schema, key):
    try:
        return subprocess.run(["gsettings", "get", schema, key], capture_output=True, text=True,
                              timeout=2).stdout.strip().strip("'")
    except Exception:
        return ""


_accent_cache = {}


def system_accent(skin):
    """Акцентный цвет из системной темы: Yaru-blue, Mint-Y-Dark-Aqua, accent-color GNOME 47+."""
    if skin in _accent_cache:
        return _accent_cache[skin]
    acc = None
    if skin == "mint":
        name = (_gs("org.cinnamon.desktop.interface", "gtk-theme") or _gs("org.gnome.desktop.interface", "gtk-theme")).lower()
        for k, v in _MINT_NAMES.items():
            if name.endswith("-" + k):
                acc = v
        acc = acc or "#35a854"
    else:
        gnome = _gs("org.gnome.desktop.interface", "accent-color").lower()
        name = _gs("org.gnome.desktop.interface", "gtk-theme").lower()
        if name.startswith("yaru"):
            for k, v in _YARU_NAMES.items():
                if "-" + k in name:
                    acc = v
            acc = acc or "#E95420"
        elif gnome in _GNOME_ACCENTS:
            acc = _GNOME_ACCENTS[gnome]
        acc = acc or "#E95420"
    _accent_cache[skin] = acc
    return acc


def system_font():
    for schema in ("org.cinnamon.desktop.interface", "org.gnome.desktop.interface"):
        val = _gs(schema, "font-name")
        if val:
            parts = val.rsplit(" ", 1)
            try:
                return parts[0], float(parts[1])
            except (IndexError, ValueError):
                return val, None
    return None, None


_dark_cache = None


def system_prefers_dark():
    global _dark_cache
    if _dark_cache is None:
        _dark_cache = _detect_dark()
    return _dark_cache


def _detect_dark():
    app = QApplication.instance()
    try:
        hints = app.styleHints()
        if hasattr(hints, "colorScheme"):
            cs = hints.colorScheme()
            if cs == Qt.ColorScheme.Dark:
                return True
            if cs == Qt.ColorScheme.Light:
                pass
    except Exception:
        pass
    for schema, key in (("org.gnome.desktop.interface", "color-scheme"),
                        ("org.cinnamon.desktop.interface", "gtk-theme"),
                        ("org.gnome.desktop.interface", "gtk-theme")):
        try:
            out = subprocess.run(["gsettings", "get", schema, key], capture_output=True,
                                 text=True, timeout=2).stdout.lower()
            if "dark" in out:
                return True
        except Exception:
            pass
    return False


class Theme:
    def __init__(self):
        self.mode = "auto"
        self.accent = ACCENTS[tr('Синий')]
        self.c = LIGHT
        self.dark = False
        self.window_opacity = 1.0
        self.menu_opacity = 1.0
        self.skin_choice = "auto"
        self.skin = "ubuntu"
        self.accent_choice = "auto"

    def color(self, key):
        return QColor(self.c[key])

    def set_window_opacity(self, value):
        """Плавная смена прозрачности окна: стили пересобираются, только когда окно становится
        прозрачным или непрозрачным; в остальное время просто перерисовываем подложку."""
        value = max(0.5, min(1.0, float(value)))
        was = self.window_opacity < 0.995
        self.window_opacity = value
        app = QApplication.instance()
        if was != (value < 0.995):
            app.setStyleSheet(self.stylesheet())
        for w in app.topLevelWidgets():
            if w.objectName() == "Main":
                w.update()

    def apply(self, mode=None, accent=None, window_opacity=None, menu_opacity=None, skin=None):
        if skin:
            self.skin_choice = skin
        from .utils import detect_distro
        self.skin = self.skin_choice if self.skin_choice in ("ubuntu", "mint") else detect_distro()
        if mode:
            self.mode = mode
        if accent:
            self.accent_choice = accent
        self.accent = self.accent_choice if self.accent_choice.startswith("#") else system_accent(self.skin)
        if window_opacity is not None:
            self.window_opacity = max(0.5, min(1.0, float(window_opacity)))
        if menu_opacity is not None:
            self.menu_opacity = max(0.5, min(1.0, float(menu_opacity)))
        key = self.mode
        light_key, dark_key = SKIN_DEFAULTS[self.skin]
        if key == "auto":
            key = dark_key if system_prefers_dark() else light_key
        elif key == "light" and self.skin == "ubuntu":
            key = light_key
        elif key == "dark" and self.skin == "ubuntu":
            key = dark_key
        if key not in THEMES:
            key = light_key
        self.key = key
        _name, self.c, self.dark, _acc = THEMES[key]
        c = self.c
        app = QApplication.instance()
        # каждая смена стиля, палитры и таблицы стилей заново оформляет ВСЕ элементы окна —
        # поэтому стиль ставим один раз, а на время смены темы окна не перерисовываются
        if app.style() is None or app.style().name().lower() != "fusion":
            app.setStyle("Fusion")
        frozen = [w for w in app.topLevelWidgets() if w.isVisible() and w.updatesEnabled()]
        for w in frozen:
            w.setUpdatesEnabled(False)
        pal = QPalette()
        acc = QColor(self.accent)
        pal.setColor(QPalette.Window, QColor(c["window"]))
        pal.setColor(QPalette.WindowText, QColor(c["text"]))
        pal.setColor(QPalette.Base, QColor(c["base"]))
        pal.setColor(QPalette.AlternateBase, QColor(c["alt"]))
        pal.setColor(QPalette.Text, QColor(c["text"]))
        pal.setColor(QPalette.Button, QColor(c["window"]))
        pal.setColor(QPalette.ButtonText, QColor(c["text"]))
        pal.setColor(QPalette.ToolTipBase, QColor(c["base"]))
        pal.setColor(QPalette.ToolTipText, QColor(c["text"]))
        pal.setColor(QPalette.PlaceholderText, QColor(c["muted"]))
        pal.setColor(QPalette.Highlight, acc)
        pal.setColor(QPalette.HighlightedText, QColor("#ffffff"))
        pal.setColor(QPalette.Link, acc)
        pal.setColor(QPalette.Mid, QColor(c["border"]))
        pal.setColor(QPalette.Midlight, QColor(c["hover"]))
        pal.setColor(QPalette.Light, QColor(c["base"]))
        pal.setColor(QPalette.Dark, QColor(c["border"]))
        for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
            pal.setColor(QPalette.Disabled, role, QColor(c["muted"]))
        app.setPalette(pal)
        if not getattr(self, "_font_done", False):
            self._font_done = True
            fam, size = system_font()
            if fam:
                f = app.font()
                f.setFamily(fam)
                if size:
                    f.setPointSizeF(size)
                app.setFont(f)
        # светлые/тёмные рамки окон и диалогов (Qt 6.8+: оформление окон в Wayland следует этой схеме)
        try:
            hints = app.styleHints()
            want = Qt.ColorScheme.Dark if self.dark else Qt.ColorScheme.Light
            if hasattr(hints, "setColorScheme") and hints.colorScheme() != want:
                hints.setColorScheme(want)
        except Exception:
            pass
        icons.set_icon_color(c["text"])
        try:
            app.setStyleSheet(self.stylesheet())
        finally:
            for w in frozen:
                w.setUpdatesEnabled(True)
                w.update()

    def sel_bg(self, alpha):
        a = QColor(self.accent)
        return f"rgba({a.red()},{a.green()},{a.blue()},{alpha})"

    def ui_icon(self, name, color):
        """SVG-иконка в файле (для таблицы стилей: url(...))."""
        import os
        d = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "prism-files", "ui")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, f"{name}-{color.strip('#')}.svg")
        if not os.path.exists(path):
            body = {"close": '<path d="M8 8l8 8M16 8l-8 8"/>',
                    "down": '<path d="M7 10l5 5 5-5"/>'}[name]
            with open(path, "w") as f:
                f.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
                        f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
        return path

    def rgba(self, hex_color, alpha):
        q = QColor(hex_color)
        return f"rgba({q.red()},{q.green()},{q.blue()},{alpha:.2f})"

    def stylesheet(self):
        c = self.c
        acc = self.accent
        menu_bg = self.rgba(c["base"], self.menu_opacity)
        sel = self.sel_bg(0.22 if self.dark else 0.16)
        sel_hover = self.sel_bg(0.10)
        theme_accent = acc
        note_bg = "rgba(250, 204, 21, 0.14)" if self.dark else "#fff8d6"
        note_border = "rgba(250, 204, 21, 0.35)" if self.dark else "#f1dc8a"
        return f"""
* {{ outline: none; }}
QMainWindow, QDialog {{ background: {c['window']}; }}
QToolTip {{ background: {c['base']}; color: {c['text']}; border: 1px solid {c['border']};
            border-radius: 6px; padding: 4px 8px; }}
QMenu {{ background: {menu_bg}; border: 1px solid {c['border']}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 28px 7px 10px; border-radius: 7px; color: {c['text']};
               background: transparent; border: 1px solid transparent; }}
QMenu::item:selected {{ background: {acc}; color: #ffffff; border: 1px solid {acc}; }}
QMenu::item:checked {{ font-weight: 500; }}
QMenu::indicator {{ width: 14px; height: 14px; margin-left: 6px; }}
QMenu::item:disabled {{ color: {c['muted']}; }}
QMenu::separator {{ height: 1px; background: {c['border']}; margin: 5px 8px; }}
QMenu::icon {{ padding-left: 8px; }}

#Toolbar {{ background: {c['toolbar']}; border-bottom: 1px solid {c['border']}; }}
QToolButton {{ border: none; border-radius: 8px; padding: 5px; background: transparent; color: {c['text']}; }}
QToolButton:hover {{ background: {c['hover']}; }}
QToolButton:pressed {{ background: {sel}; }}
QToolButton:checked {{ background: {sel}; }}
QToolButton:disabled {{ color: {c['muted']}; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}

#Breadcrumb {{ background: {c['input']}; border: 1px solid {c['border']}; border-radius: 9px; }}
#Breadcrumb:hover {{ border-color: {acc}; }}
#Crumb {{ padding: 3px 7px; border-radius: 6px; }}
#CrumbSep {{ padding: 3px 1px; border-radius: 4px; color: {c['muted']}; }}
QLineEdit {{ background: {c['input']}; border: 1px solid {c['border']}; border-radius: 9px;
             padding: 5px 10px; color: {c['text']}; selection-background-color: {acc}; }}
QLineEdit:focus {{ border: 1px solid {acc}; }}
#SearchBox {{ padding-left: 8px; }}

#Sidebar {{ background: {c['sidebar']}; border: none; border-right: 1px solid {c['border']}; }}
#SidebarTree {{ background: transparent; border: none; padding: 6px 4px; }}
#SidebarTree::item {{ padding: 5px 6px; border-radius: 8px; margin: 1px 4px; color: {c['text']}; }}
#SidebarTree::item:hover {{ background: {c['hover']}; }}
#SidebarTree::item:selected {{ background: {sel}; color: {c['text']}; }}
#SidebarTree::branch {{ background: transparent; image: none; border: none; }}

QTreeView, QListView {{ background: {c['base']}; border: none; color: {c['text']};
                        selection-background-color: transparent; }}
QTreeView::item, QListView::item {{ border-radius: 6px; padding: 2px; }}
QTreeView::item:hover, QListView::item:hover {{ background: {sel_hover}; }}
QTreeView::item:selected, QListView::item:selected {{ background: {sel}; color: {c['text']}; }}
QListView#IconView::item {{ border-radius: 10px; padding: 6px; margin: 2px; }}
QHeaderView {{ background: {c['base']}; border: none; }}
QHeaderView::section {{ background: {c['base']}; color: {c['muted']}; border: none;
                        border-bottom: 1px solid {c['border']}; padding: 6px 8px; }}
QHeaderView::section:hover {{ background: {c['hover']}; }}

QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {c['muted']}; border: none; border-radius: 8px;
                padding: 6px 12px; margin: 4px 2px 4px 2px; min-width: 90px; max-width: 220px; }}
QTabBar::tab:selected {{ background: {c['tab_active']}; color: {c['text']};
                         border: 1px solid {c['border']}; }}
QTabBar::tab:hover:!selected {{ background: {c['hover']}; color: {c['text']}; }}
QTabBar::close-button {{ subcontrol-position: right; image: url({self.ui_icon("close", c['muted'])});
                          border-radius: 5px; padding: 1px; }}
QTabBar::close-button:hover {{ image: url({self.ui_icon("close", c['text'])}); background: {c['hover']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url({self.ui_icon("down", c['muted'])}); width: 14px; height: 14px; }}
#TabStrip {{ background: {c['tab']}; border-bottom: 1px solid {c['border']}; }}
#Pane[active="true"] #TabStrip {{ border-bottom: 2px solid {acc}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['bar_bg']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {c['muted']}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {c['bar_bg']}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QSplitter::handle {{ background: {c['border']}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QStatusBar {{ background: {c['toolbar']}; border-top: 1px solid {c['border']}; color: {c['muted']}; }}
QStatusBar QLabel {{ color: {c['muted']}; padding: 0 6px; }}

QProgressBar {{ background: {c['bar_bg']}; border: none; border-radius: 4px; height: 8px;
                text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {acc}; border-radius: 4px; }}
QProgressBar[warn="true"]::chunk {{ background: #ef4444; }}

QSlider::groove:horizontal {{ height: 4px; background: {c['bar_bg']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {acc}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {c['base']}; border: 2px solid {acc}; width: 12px; height: 12px;
                              margin: -6px 0; border-radius: 8px; }}
QPushButton {{ background: {c['input']}; border: 1px solid {c['border']}; border-radius: 8px;
               padding: 6px 16px; color: {c['text']}; }}
QPushButton:hover {{ background: {c['hover']}; }}
QPushButton:default, QPushButton#Primary {{ background: {acc}; color: white; border: 1px solid {acc}; }}
QPushButton:disabled {{ color: {c['muted']}; }}
QComboBox, QSpinBox {{ background: {c['input']}; border: 1px solid {c['border']}; border-radius: 8px;
                       padding: 4px 10px; color: {c['text']}; }}
QCheckBox {{ color: {c['text']}; spacing: 8px; }}
QRadioButton {{ color: {c['text']}; spacing: 8px; }}
QRadioButton::indicator {{ width: 12px; height: 12px; border-radius: 8px; border: 2px solid {c['muted']};
                           background: {c['base']}; }}
QRadioButton::indicator:hover {{ border-color: {acc}; }}
QRadioButton::indicator:checked {{ border: 5px solid {acc}; width: 6px; height: 6px; background: #ffffff; }}
QGroupBox {{ border: 1px solid {c['border']}; border-radius: 10px; margin-top: 14px; padding: 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; color: {c['muted']}; }}
QPlainTextEdit, QTextEdit {{ background: {c['alt']}; border: 1px solid {c['border']}; border-radius: 8px;
                             color: {c['text']}; }}

#Preview {{ background: {c['window']}; border-left: 1px solid {c['border']}; }}
#PreviewTitle {{ font-size: 15px; font-weight: 500; color: {c['text']}; }}
#Muted {{ color: {c['muted']}; }}
#Card {{ background: {c['base']}; border: 1px solid {c['border']}; border-radius: 14px; }}
#Card:hover {{ border-color: {acc}; }}
#PageTitle {{ font-size: 20px; font-weight: 400; color: {c['text']}; }}
#SectionTitle {{ font-size: 12px; font-weight: 500; letter-spacing: 0.5px; color: {c['muted']}; }}
#EmptyHint {{ color: {c['muted']}; font-size: 14px; }}
#InfoBar {{ background: {sel_hover}; border-bottom: 1px solid {c['border']}; }}
#TerminalHead {{ background: {c['window']}; border-top: 1px solid {c['border']}; }}
#SearchChips {{ border-bottom: 1px solid {c['border']}; }}
QToolButton#Chip {{ border: 1px solid {c['border']}; border-radius: 13px; padding: 3px 12px; min-height: 20px; }}
QToolButton#Chip::menu-indicator {{ image: none; width: 0; }}
QToolButton#Chip:hover {{ border-color: {acc}; }}
QToolButton#Chip[active="true"] {{ background: {acc}; color: white; border-color: {acc}; }}
QToolButton#OpsButton[busy="true"] {{ border-radius: 10px; padding: 0 10px; color: {acc}; font-weight: 500;
    border: 1px solid {acc}; }}
QDialog[csd="true"] {{ background: transparent; }}
#DialogHeader {{ background: transparent; }}
#DialogTitle {{ font-weight: 500; color: {c['text']}; }}
QPushButton#Danger {{ background: #e01b24; color: white; border: none; }}
QPushButton#Danger:hover {{ background: #c01c28; }}
#DriveCard {{ background: {c['base']}; border: 1px solid {c['border']}; }}
#DriveCard:hover {{ border-color: {acc}; background: {self.rgba(acc, 0.06)}; }}
#DriveName {{ font-weight: 500; font-size: 14px; color: {c['text']}; }}
#SettingsSide {{ background: {c['sidebar']}; border: none; border-right: 1px solid {c['border']}; }}
#SettingsNav {{ background: transparent; border: none; padding: 2px 0; font-size: 14px; }}
#SettingsNav::item {{ padding: 6px 8px; border-radius: 10px; margin: 1px 0; color: {c['text']}; }}
#HeroTitle {{ font-size: 22px; font-weight: 600; color: {c['text']}; }}
#SettingsNav::item:hover {{ background: {c['hover']}; }}
#SettingsNav::item:selected {{ background: {sel}; color: {c['text']}; }}
#PrefGroupTitle {{ font-weight: 500; color: {c['text']}; padding-left: 4px; }}
#PrefCard {{ background: {c['base']}; border: 1px solid {c['border']}; border-radius: 12px; }}
#PrefSep {{ background: {c['border']}; border: none; margin: 0 14px; }}
#PrefTitle {{ color: {c['text']}; font-size: 14px; }}
#PrefGroupTitle {{ font-size: 14px; }}
QPushButton#KeyCap {{ font-family: monospace; font-weight: 500; padding: 4px 12px; border-radius: 7px;
    background: {c['bar_bg']}; border: 1px solid {c['border']}; border-bottom-width: 2px; color: {c['text']}; }}
QPushButton#KeyCap:hover {{ border-color: {theme_accent}; }}
QPushButton#KeyCap[empty="true"] {{ color: {c['muted']}; font-family: sans-serif; font-weight: 400; }}
#NoteBox {{ background: {note_bg}; border: 1px solid {note_border}; border-radius: 8px; padding: 6px 8px; }}
""" + self.skin_layer() + self.window_layer()

    def skin_layer(self):
        """Различия стилей: Ubuntu — как GNOME/Yaru (скругления, заливки без рамок, серое выделение
        в боковой панели); Linux Mint — как Mint-Y (строже, сплошное выделение акцентом)."""
        c, acc = self.c, self.accent
        soft = self.rgba(c["text"], 0.08)
        soft2 = self.rgba(c["text"], 0.12)
        if self.skin == "mint":
            return f"""
QToolButton {{ border-radius: 4px; }}
#Breadcrumb {{ border-radius: 4px; }}
#Crumb {{ border-radius: 3px; }}
QLineEdit, QComboBox, QSpinBox {{ border-radius: 4px; }}
QPushButton {{ border-radius: 4px; }}
QMenu {{ border-radius: 6px; padding: 4px; }}
QMenu::item {{ border-radius: 3px; padding: 6px 26px 6px 10px; }}
#SidebarTree::item {{ border-radius: 3px; margin: 0px 4px; padding: 5px 6px; }}
#SidebarTree::item:selected {{ background: {acc}; color: #ffffff; }}
QTreeView::item, QListView::item {{ border-radius: 3px; }}
QTreeView::item:selected, QListView::item:selected {{ background: {acc}; color: #ffffff; }}
QListView#IconView::item {{ border-radius: 4px; }}
QTabBar::tab {{ border-radius: 0px; border-top-left-radius: 4px; border-top-right-radius: 4px;
                margin: 4px 1px 0px 1px; padding: 6px 14px; }}
QTabBar::tab:selected {{ border: 1px solid {c['border']}; border-bottom: 2px solid {acc}; }}
#Card, #DriveCard {{ border-radius: 6px; }}
QGroupBox {{ border-radius: 4px; }}
QToolButton#WinBtn, QToolButton#WinClose {{ border-radius: 3px; padding: 0; }}
QToolButton#WinClose:hover {{ background: #e82127; }}
QProgressBar, QProgressBar::chunk {{ border-radius: 2px; }}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{ border-radius: 3px; }}
"""
        return f"""
#Toolbar {{ border-bottom: 1px solid {self.rgba('#000000', 0.10 if not self.dark else 0.35)}; }}
QToolButton {{ border-radius: 9px; }}
QToolButton:checked {{ background: {soft2}; }}
#Breadcrumb {{ border: 1px solid transparent; border-radius: 10px; background: {soft}; }}
#Breadcrumb:hover {{ border-color: transparent; background: {soft2}; }}
#Crumb {{ border-radius: 7px; }}
QLineEdit {{ border: 1px solid transparent; border-radius: 10px; background: {soft}; }}
QLineEdit:focus {{ border: 2px solid {self.rgba(acc, 0.6)}; }}
QComboBox, QSpinBox {{ border: none; border-radius: 9px; background: {soft}; padding: 5px 12px; }}
QPushButton {{ border: none; border-radius: 9px; background: {soft}; padding: 7px 18px; }}
QPushButton:hover {{ background: {soft2}; }}
QPushButton:default, QPushButton#Primary {{ background: {acc}; color: white; border: none; }}
QMenu {{ border-radius: 12px; padding: 6px; }}
QMenu::item {{ border-radius: 8px; }}
#SidebarTree::item {{ border-radius: 9px; margin: 1px 6px; padding: 6px 8px; }}
#SidebarTree::item:selected {{ background: {soft2}; color: {c['text']}; }}
QTreeView::item, QListView::item {{ border-radius: 8px; }}
QListView#IconView::item {{ border-radius: 12px; }}
QTabBar::tab {{ border-radius: 10px; }}
QTabBar::tab:selected {{ background: {soft2}; border: none; }}
#Card, #DriveCard {{ border-radius: 16px; }}
QGroupBox {{ border-radius: 12px; }}
QToolButton#WinBtn, QToolButton#WinClose {{ border-radius: 13px; padding: 0; background: {soft}; }}
QToolButton#WinBtn:hover, QToolButton#WinClose:hover {{ background: {soft2}; }}
QProgressBar, QProgressBar::chunk {{ border-radius: 4px; }}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{ border-radius: 4px; }}
"""

    def window_layer(self):
        """Фон главного окна с учётом прозрачности. Подложка #Central рисуется с альфой окна,
        панели поверх — полупрозрачными слоями, чтобы итоговая прозрачность была ровной."""
        c = self.c
        clear = self.window_opacity < 0.995
        # Подложку всего окна (с выбранной альфой) рисует само окно — MainWindow.paintEvent,
        # поэтому ползунок прозрачности работает плавно, без пересборки стилей.
        # Слои сверху: панели (заголовок, боковая) — заметно прозрачные, а содержимое
        # (список файлов, карточки) — почти плотное, чтобы текст читался поверх других окон.
        k = 0.35 if clear else 1.0
        kc = 0.82 if clear else 1.0
        R = 12 if self.skin == "ubuntu" else 7
        K = lambda key: self.rgba(c[key], k)   # noqa: E731
        KC = lambda key: self.rgba(c[key], kc)   # noqa: E731
        return f"""
#Central {{ background: transparent; }}
#Main QStatusBar {{ background: {K('toolbar')}; }}
#Central #Toolbar {{ background: {K('toolbar')}; }}
#Central #Sidebar {{ background: {K('sidebar')}; }}
#Central #TabStrip {{ background: {K('tab')}; }}
#Central #Preview {{ background: {self.rgba(c['window'], 0.6 if clear else 1.0)}; }}
#Central QTreeView, #Central QListView {{ background: {KC('base')}; }}
#Central #Card, #Central #DriveCard {{ background: {self.rgba(c['base'], 0.9 if clear else 1.0)}; }}
#Central #DriveCard:hover {{ background: {self.rgba(c['base'], 0.96 if clear else 1.0)}; }}
#Central #SidebarTree {{ background: transparent; }}
#Central QHeaderView, #Central QHeaderView::section {{ background: {K('base')}; }}
#Central QScrollArea {{ background: {self.rgba(c['window'], 0.7 if clear else 0.0)}; }}
#Central QScrollArea > QWidget > QWidget {{ background: transparent; }}
#Central QSplitter::handle {{ background: {K('border')}; }}
#Main[rounded="true"] #Central {{ border-top-left-radius: {R}px; border-top-right-radius: {R}px; }}
#Main[rounded="true"] #Toolbar {{ border-top-left-radius: {R}px; border-top-right-radius: {R}px; }}
#Main[rounded="true"] QStatusBar {{ border-bottom-left-radius: {R}px; border-bottom-right-radius: {R}px; }}
"""


class Menu(QMenu):
    """Меню с полупрозрачным скруглённым фоном и яркой подсветкой пункта под курсором."""

    def __init__(self, *args):
        super().__init__(*args)
        style_menu(self)

    def addMenu(self, *args):
        sub = super().addMenu(*args)
        if isinstance(sub, QMenu):
            style_menu(sub)
        return sub


def style_menu(menu):
    # фон рисует таблица стилей (rgba + скругление); прозрачность окна меню должна быть
    # включена до первого показа
    menu.setAttribute(Qt.WA_TranslucentBackground, True)
    menu.setWindowFlag(Qt.FramelessWindowHint, True)
    menu.setWindowFlag(Qt.NoDropShadowWindowHint, True)
    return menu


theme = Theme()
