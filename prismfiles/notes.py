# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Заметки к файлам и папкам: короткий текст, который виден в подсказке, в предпросмотре и находится поиском.

Хранятся в SQLite рядом с метками и дублируются в xattr user.xdg.comment — этот же атрибут читают
Dolphin и некоторые другие программы, а заметки, сделанные там, видны здесь."""
import os
import sqlite3
import threading

from PySide6.QtCore import QObject, Signal

from .utils import DATA_DIR
from .i18n import tr

XATTR = "user.xdg.comment"


class NoteStore(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self._lock = threading.Lock()
        self._db = sqlite3.connect(os.path.join(DATA_DIR, "tags.db"), check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS notes (path TEXT PRIMARY KEY, text TEXT)")
        self._db.commit()
        self._cache = {p: t for p, t in self._db.execute("SELECT path, text FROM notes")}
        self._xattr_seen = {}

    def get(self, path):
        t = self._cache.get(path)
        if t is not None:
            return t
        return self._from_xattr(path)

    def has(self, path):
        return path in self._cache or bool(self._from_xattr(path))

    def _from_xattr(self, path):
        """Заметка, сделанная в другой программе (Dolphin) — читаем один раз на путь."""
        if not hasattr(os, "getxattr") or not path or "/gvfs/" in path:
            return ""
        if path in self._xattr_seen:
            return self._xattr_seen[path]
        try:
            v = os.getxattr(path, XATTR).decode("utf-8", "replace").strip()
        except OSError:
            v = ""
        if len(self._xattr_seen) > 20000:
            self._xattr_seen.clear()
        self._xattr_seen[path] = v
        return v

    def set(self, path, text):
        text = (text or "").strip()
        with self._lock:
            if text:
                self._db.execute("INSERT OR REPLACE INTO notes VALUES (?, ?)", (path, text))
                self._cache[path] = text
            else:
                self._db.execute("DELETE FROM notes WHERE path=?", (path,))
                self._cache.pop(path, None)
            self._db.commit()
        self._xattr_seen.pop(path, None)
        try:
            if text:
                os.setxattr(path, XATTR, text.encode("utf-8"))
            else:
                os.removexattr(path, XATTR)
        except (OSError, AttributeError):
            pass
        self._xattr_seen[path] = text
        self.changed.emit()

    def all(self):
        return dict(self._cache)

    def search(self, query, root=None):
        """Пути, в заметках которых есть текст запроса (без учёта регистра)."""
        q = query.lower().strip()
        if not q:
            return []
        root = root.rstrip("/") + "/" if root else None
        out = []
        for p, t in self._cache.items():
            if q in t.lower() and (root is None or p.startswith(root) or p == root[:-1]):
                out.append(p)
        return out

    def moved(self, old, new):
        changed = False
        with self._lock:
            for p in list(self._cache):
                if p == old or p.startswith(old.rstrip("/") + "/"):
                    np = new + p[len(old):]
                    self._cache[np] = self._cache.pop(p)
                    self._db.execute("UPDATE OR REPLACE notes SET path=? WHERE path=?", (np, p))
                    changed = True
            if changed:
                self._db.commit()
        if changed:
            self._xattr_seen.clear()
            self.changed.emit()

    def removed(self, path):
        hit = [p for p in self._cache if p == path or p.startswith(path.rstrip("/") + "/")]
        if not hit:
            return
        with self._lock:
            for p in hit:
                self._cache.pop(p, None)
                self._db.execute("DELETE FROM notes WHERE path=?", (p,))
            self._db.commit()
        self.changed.emit()


_store = None


def store():
    global _store
    if _store is None:
        _store = NoteStore()
    return _store


def short(text, n=160):
    t = " ".join((text or "").split())
    return t if len(t) <= n else t[:n - 1] + "…"


def edit_dialog(parent, path):
    """Окно заметки: многострочный текст, «Сохранить», «Удалить заметку»."""
    from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton
    from .csd import CsdDialog
    from .utils import display_name
    d = CsdDialog(parent)
    d.setWindowTitle(tr('Заметка'))
    d.resize(480, 320)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(20, 14, 20, 14)
    lay.setSpacing(10)
    head = QLabel(tr('Заметка к «{0}»').format(display_name(path) or os.path.basename(path)))
    head.setObjectName("PrefTitle")
    head.setWordWrap(True)
    lay.addWidget(head)
    sub = QLabel(tr('Её видно в подсказке и в панели предпросмотра, и по ней находит поиск.'))
    sub.setObjectName("Muted")
    sub.setWordWrap(True)
    lay.addWidget(sub)
    ed = QPlainTextEdit()
    ed.setPlaceholderText(tr('Например: договор подписан, оригинал у бухгалтера'))
    ed.setPlainText(store().get(path))
    lay.addWidget(ed, 1)
    row = QHBoxLayout()
    rm = QPushButton(tr('Удалить заметку'))
    rm.setVisible(bool(store().get(path)))
    row.addWidget(rm)
    row.addStretch()
    cancel = QPushButton(tr('Отмена'))
    ok = QPushButton(tr('Сохранить'))
    ok.setObjectName("Primary")
    row.addWidget(cancel)
    row.addWidget(ok)
    lay.addLayout(row)
    result = {"text": None}

    def save():
        result["text"] = ed.toPlainText()
        d.accept()

    def remove():
        result["text"] = ""
        d.accept()

    ok.clicked.connect(save)
    rm.clicked.connect(remove)
    cancel.clicked.connect(d.reject)
    ed.setFocus()
    if d.exec() and result["text"] is not None:
        store().set(path, result["text"])
        return True
    return False
