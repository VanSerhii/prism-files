# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Цвет папок: общий (в настройках) и для отдельных папок (из контекстного меню), с запоминанием."""
import json
import os
import threading

from PySide6.QtCore import QObject, Signal, Qt, QSize
from PySide6.QtGui import QIcon, QImage, QPainter, QColor, QPixmap

from .utils import DATA_DIR
from .i18n import tr

COLORS = [
    (tr('Красный'), "#e5484d"), (tr('Оранжевый'), "#f76b15"), (tr('Жёлтый'), "#f5b301"),
    (tr('Зелёный'), "#30a46c"), (tr('Бирюзовый'), "#12a594"), (tr('Синий'), "#3b82f6"),
    (tr('Фиолетовый'), "#8e4ec6"), (tr('Розовый'), "#d6409f"), (tr('Коричневый'), "#a0734d"),
    (tr('Серый'), "#8b8d98"),
]
_PATH = os.path.join(DATA_DIR, "folder-colors.json")


class FolderColors(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self._lock = threading.Lock()
        self.global_color = ""      # "" — как в системной теме значков, "accent" — акцентный цвет
        try:
            with open(_PATH, encoding="utf-8") as f:
                self.map = json.load(f)
        except (OSError, ValueError):
            self.map = {}

    def _save(self):
        try:
            with open(_PATH, "w", encoding="utf-8") as f:
                json.dump(self.map, f, ensure_ascii=False)
        except OSError:
            pass

    def set_global(self, color):
        if color != self.global_color:
            self.global_color = color or ""
            self.changed.emit()

    def set(self, paths, color):
        with self._lock:
            for p in paths:
                p = os.path.normpath(p)
                if color:
                    self.map[p] = color
                else:
                    self.map.pop(p, None)
            self._save()
        self.changed.emit()

    def get(self, path):
        return self.map.get(os.path.normpath(path))

    def color_for(self, path):
        c = self.map.get(os.path.normpath(path)) or self.global_color
        if c == "accent":
            from .theme import theme
            return theme.accent
        return c or None

    def moved(self, old, new):
        if not self.map:
            return
        old = os.path.normpath(old)
        changed = False
        with self._lock:
            for p in list(self.map):
                if p == old or p.startswith(old + os.sep):
                    self.map[os.path.normpath(new) + p[len(old):]] = self.map.pop(p)
                    changed = True
            if changed:
                self._save()
        if changed:
            self.changed.emit()

    def removed(self, path):
        path = os.path.normpath(path)
        if any(p == path or p.startswith(path + os.sep) for p in self.map):
            with self._lock:
                for p in list(self.map):
                    if p == path or p.startswith(path + os.sep):
                        del self.map[p]
                self._save()
            self.changed.emit()


_store = None


def store():
    global _store
    if _store is None:
        _store = FolderColors()
    return _store


_tint_cache = {}


def _tint_pixmap(pm, color):
    """Перекрасить значок папки, сохранив объём и рисунок (как в Deepin/macOS)."""
    src = pm.toImage().convertToFormat(QImage.Format_ARGB32_Premultiplied)
    gray = src.convertToFormat(QImage.Format_Grayscale8).convertToFormat(QImage.Format_ARGB32_Premultiplied)
    p = QPainter(gray)
    p.setCompositionMode(QPainter.CompositionMode_Overlay)
    p.fillRect(gray.rect(), QColor(color))
    p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
    p.drawImage(0, 0, src)
    p.end()
    out = QPixmap.fromImage(gray)
    out.setDevicePixelRatio(pm.devicePixelRatio())
    return out


def tint_icon(base, color):
    if not color or base is None or base.isNull():
        return base
    # ключ — имя значка темы (а не cacheKey: QIcon.fromTheme каждый раз даёт новый объект с новым
    # ключом, и кэш никогда не срабатывал — при смене темы все папки перекрашивались заново)
    name = base.name()
    key = ((QIcon.themeName(), name) if name else base.cacheKey(), color)
    ic = _tint_cache.get(key)
    if ic is None:
        ic = QIcon()
        for s in (16, 24, 32, 48, 64, 96, 128):      # без 256: перекраска заметно быстрее
            pm = base.pixmap(QSize(s, s))
            if not pm.isNull():
                ic.addPixmap(_tint_pixmap(pm, color))
        if len(_tint_cache) > 2000:
            _tint_cache.clear()
        _tint_cache[key] = ic
    return ic


def folder_icon(path, base):
    return tint_icon(base, store().color_for(path))
