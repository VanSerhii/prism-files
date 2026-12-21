# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Цветные метки файлов (как в Deepin/macOS). Хранятся в SQLite, дублируются в xattr."""
import os
import sqlite3
import threading

from PySide6.QtCore import QObject, Signal

from .utils import DATA_DIR
from .i18n import tr

TAG_COLORS = [
    ("red", tr('Красный'), "#ef4444"),
    ("orange", tr('Оранжевый'), "#f97316"),
    ("yellow", tr('Жёлтый'), "#eab308"),
    ("green", tr('Зелёный'), "#22c55e"),
    ("blue", tr('Синий'), "#3b82f6"),
    ("purple", tr('Фиолетовый'), "#a855f7"),
    ("gray", tr('Серый'), "#8b93a1"),
]
TAG_BY_ID = {t[0]: t for t in TAG_COLORS}
# «Избранное» — звёздочка на файле (хранится как особая метка), «Недавние» — не метка, а список
STAR = "star"
RECENT = "recent"
TAG_BY_ID[STAR] = (STAR, tr('Избранное'), "#f5c211")
TAG_BY_ID[RECENT] = (RECENT, tr('Недавние'), "#3584e4")


class TagStore(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self._lock = threading.Lock()
        self._db = sqlite3.connect(os.path.join(DATA_DIR, "tags.db"), check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS tags (path TEXT, tag TEXT, PRIMARY KEY(path, tag))")
        self._db.execute("CREATE INDEX IF NOT EXISTS tags_tag ON tags(tag)")
        self._db.commit()
        self._cache = {}
        self._load()

    def _load(self):
        self._cache.clear()
        for path, tag in self._db.execute("SELECT path, tag FROM tags"):
            self._cache.setdefault(path, set()).add(tag)

    def tags_for(self, path):
        return self._cache.get(path, set())

    def has_any(self):
        return bool(self._cache)

    def set_tag(self, paths, tag, on):
        with self._lock:
            for p in paths:
                if on:
                    self._db.execute("INSERT OR IGNORE INTO tags VALUES (?, ?)", (p, tag))
                    self._cache.setdefault(p, set()).add(tag)
                else:
                    self._db.execute("DELETE FROM tags WHERE path=? AND tag=?", (p, tag))
                    s = self._cache.get(p)
                    if s:
                        s.discard(tag)
                        if not s:
                            del self._cache[p]
                self._write_xattr(p)
            self._db.commit()
        self.changed.emit()

    def clear(self, paths):
        with self._lock:
            for p in paths:
                self._db.execute("DELETE FROM tags WHERE path=?", (p,))
                self._cache.pop(p, None)
                self._write_xattr(p)
            self._db.commit()
        self.changed.emit()

    def paths_with(self, tag):
        res = [p for p, t in self._cache.items() if tag in t]
        return sorted(res, key=lambda s: os.path.basename(s).lower())

    def moved(self, old, new):
        """Переносит метки при переименовании/перемещении (в том числе вложенных путей)."""
        from . import foldercolors, notes
        foldercolors.store().moved(old, new)
        notes.store().moved(old, new)
        if not self._cache:
            return
        changed = False
        with self._lock:
            for p in list(self._cache.keys()):
                if p == old or p.startswith(old.rstrip("/") + "/"):
                    np = new + p[len(old):]
                    tags = self._cache.pop(p)
                    self._cache[np] = tags
                    self._db.execute("UPDATE OR REPLACE tags SET path=? WHERE path=?", (np, p))
                    changed = True
            if changed:
                self._db.commit()
        if changed:
            self.changed.emit()

    def removed(self, path):
        from . import foldercolors, notes
        foldercolors.store().removed(path)
        notes.store().removed(path)
        if any(p == path or p.startswith(path.rstrip("/") + "/") for p in self._cache):
            with self._lock:
                for p in list(self._cache.keys()):
                    if p == path or p.startswith(path.rstrip("/") + "/"):
                        self._cache.pop(p, None)
                        self._db.execute("DELETE FROM tags WHERE path=?", (p,))
                self._db.commit()
            self.changed.emit()

    def _write_xattr(self, path):
        """Совместимость: user.xdg.tags понимают некоторые другие программы."""
        if not hasattr(os, "setxattr"):
            return
        try:
            tags = self._cache.get(path)
            if tags:
                os.setxattr(path, "user.xdg.tags",
                            ",".join(TAG_BY_ID[t][1] for t in sorted(tags) if t in TAG_BY_ID).encode())
            else:
                try:
                    os.removexattr(path, "user.xdg.tags")
                except OSError:
                    pass
        except OSError:
            pass


tag_store = None


def store():
    global tag_store
    if tag_store is None:
        tag_store = TagStore()
    return tag_store
