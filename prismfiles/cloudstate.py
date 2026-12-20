# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Состояние файлов на облачных дисках (rclone), как значки в OneDrive:

  ☁  только в облаке — откроется после скачивания;
  ✓  уже на этом компьютере (в кэше rclone);
  ◐  скачан частично;
  ⟳  изменён здесь и ещё отправляется в облако;
  📌 «Всегда хранить на этом компьютере» — файл скачивается заранее и не вытесняется из кэша.

Состояние читается из кэша rclone на локальном диске — в облако за этим не обращаемся.
"""
import json
import os
import threading
import time


PINS_FILE = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "prism-files",
                         "cloud-pins.json")
_XDG_CACHE = os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache"))
RCLONE_CACHES = [os.path.join(_XDG_CACHE, "rclone")]

_places = []
_places_t = 0.0
_state_cache = {}
_pins = None
_lock = threading.Lock()


def _load_places():
    global _places, _places_t
    if time.monotonic() - _places_t > 10:
        try:
            from .netmounts import load_places
            _places = [p for p in load_places() if p.get("mount")]
        except Exception:  # noqa: BLE001
            _places = []
        _places_t = time.monotonic()
    return _places


def place_of(path):
    for p in _load_places():
        m = p["mount"].rstrip("/")
        if path == m or path.startswith(m + "/"):
            return p, os.path.relpath(path, m)
    return None, None


def is_cloud(path):
    return bool(path) and place_of(path)[0] is not None


# ---------- «Всегда хранить на этом компьютере» ----------
def pins():
    global _pins
    if _pins is None:
        try:
            with open(PINS_FILE, encoding="utf-8") as f:
                _pins = {k: set(v) for k, v in json.load(f).items()}
        except (OSError, ValueError):
            _pins = {}
    return _pins


def _save_pins():
    try:
        os.makedirs(os.path.dirname(PINS_FILE), exist_ok=True)
        with open(PINS_FILE, "w", encoding="utf-8") as f:
            json.dump({k: sorted(v) for k, v in pins().items()}, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


def is_pinned(path):
    place, rel = place_of(path)
    if place is None:
        return False
    s = pins().get(place["remote"], set())
    parts = rel.split("/")
    return any("/".join(parts[:i]) in s for i in range(1, len(parts) + 1))


def set_pinned(paths, on):
    for p in paths:
        place, rel = place_of(p)
        if place is None:
            continue
        s = pins().setdefault(place["remote"], set())
        if on:
            s.add(rel)
        else:
            s.discard(rel)
            # снять и с вложенных
            for x in [x for x in s if x.startswith(rel.rstrip("/") + "/")]:
                s.discard(x)
    _save_pins()
    _state_cache.clear()
    if on:
        warm([p for p in paths if is_cloud(p)])


def _iter_files(paths):
    for p in paths:
        if os.path.isdir(p):
            for root, _dirs, files in os.walk(p):
                for f in files:
                    yield os.path.join(root, f)
        else:
            yield p


def warm(paths, done=None):
    """Скачать файлы в кэш (прочитать целиком) в фоне. Чтение также продлевает жизнь в кэше."""
    def work():
        n = 0
        for f in _iter_files(paths):
            try:
                with open(f, "rb") as fh:
                    while fh.read(1 << 20):
                        pass
                n += 1
            except OSError:
                pass
        _state_cache.clear()
        if done:
            done(n)
    threading.Thread(target=work, daemon=True, name="cloud-pin").start()


def keep_pinned_fresh():
    """Вызывается при запуске и раз в несколько часов: закреплённые файлы снова попадают в кэш."""
    paths = []
    for p in _load_places():
        if not os.path.ismount(p["mount"]):
            continue
        for rel in pins().get(p["remote"], ()):
            paths.append(os.path.join(p["mount"], rel))
    if paths:
        warm(paths)


# ---------- состояние ----------
def _cache_files(place, rel):
    for root in RCLONE_CACHES:
        data = os.path.join(root, "vfs", place["remote"], rel)
        meta = os.path.join(root, "vfsMeta", place["remote"], rel)
        if os.path.exists(data) or os.path.exists(meta):
            return data, meta
    return None, None


def state(path):
    """None — не облачный файл; иначе (вид, закреплён). Вид: cloud, local, partial, syncing, folder."""
    if not path:
        return None
    now = time.monotonic()
    c = _state_cache.get(path)
    if c and now - c[0] < 4:
        return c[1]
    place, rel = place_of(path)
    if place is None:
        res = None
    else:
        pinned = is_pinned(path)
        if os.path.isdir(path):
            res = ("folder", pinned)
        else:
            kind = "cloud"
            data, meta = _cache_files(place, rel)
            if data and os.path.exists(data):
                try:
                    st = os.stat(data)
                    real = st.st_blocks * 512
                    size = os.stat(path).st_size
                    kind = "local" if size == 0 or real >= size * 0.98 or st.st_size == size and real >= size - 65536 else "partial"
                except OSError:
                    pass
            if meta and os.path.exists(meta):
                try:
                    with open(meta, encoding="utf-8") as f:
                        if json.load(f).get("Dirty"):
                            kind = "syncing"
                except (OSError, ValueError):
                    pass
            res = (kind, pinned)
    if len(_state_cache) > 20000:
        _state_cache.clear()
    _state_cache[path] = (now, res)
    return res


def label(kind):
    from .i18n import tr
    return {"cloud": tr('Только в облаке'), "local": tr('На этом компьютере'),
            "partial": tr('Скачан частично'), "syncing": tr('Отправляется в облако'),
            "folder": tr('Папка в облаке')}.get(kind, "")


BADGE = {"cloud": ("#3584e4", "cloud"), "local": ("#26a269", "check"), "partial": ("#e5a50a", "half"),
         "syncing": ("#9141ac", "sync")}


def paint_badge(painter, rect, st):
    """Маленький значок состояния в левом нижнем углу значка файла."""
    from PySide6.QtCore import QRectF, QPointF
    from PySide6.QtGui import QColor, QPen, QPainterPath
    kind, pinned = st
    if kind == "folder" and not pinned:
        return
    painter.save()
    painter.setRenderHint(painter.RenderHint.Antialiasing)
    d = max(12.0, min(18.0, rect.width() * 0.28))
    r = QRectF(rect.left(), rect.bottom() - d, d, d)
    col, shape = BADGE.get(kind, ("#26a269", "check"))
    if pinned:
        col, shape = "#26a269", "pin"
    painter.setPen(QPen(QColor("#ffffff"), 1.5))
    painter.setBrush(QColor(col))
    painter.drawEllipse(r)
    pen = QPen(QColor("#ffffff"), max(1.3, d / 10))
    from PySide6.QtCore import Qt
    pen.setCapStyle(Qt.RoundCap)
    painter.setPen(pen)
    painter.setBrush(QColor("#ffffff") if shape in ("cloud", "pin") else QColor(0, 0, 0, 0))
    c = r.center()
    u = d / 18.0
    if shape == "check":
        path = QPainterPath(QPointF(c.x() - 4 * u, c.y()))
        path.lineTo(c.x() - 1 * u, c.y() + 3 * u)
        path.lineTo(c.x() + 4.5 * u, c.y() - 3.5 * u)
        painter.setBrush(QColor(0, 0, 0, 0))
        painter.drawPath(path)
    elif shape == "cloud":
        painter.setPen(QColor(0, 0, 0, 0))
        painter.drawEllipse(QPointF(c.x() - 2.2 * u, c.y() + 1 * u), 3 * u, 3 * u)
        painter.drawEllipse(QPointF(c.x() + 1.8 * u, c.y() - 0.5 * u), 3.8 * u, 3.8 * u)
        painter.drawRect(QRectF(c.x() - 2.2 * u, c.y() + 0.5 * u, 5 * u, 3.5 * u))
    elif shape == "half":
        painter.setPen(QPen(QColor("#ffffff"), 1.2))
        painter.drawPie(QRectF(c.x() - 4.5 * u, c.y() - 4.5 * u, 9 * u, 9 * u), 90 * 16, 180 * 16)
        painter.setBrush(QColor(0, 0, 0, 0))
        painter.drawEllipse(QRectF(c.x() - 4.5 * u, c.y() - 4.5 * u, 9 * u, 9 * u))
    elif shape == "sync":
        painter.setBrush(QColor(0, 0, 0, 0))
        painter.drawArc(QRectF(c.x() - 4.5 * u, c.y() - 4.5 * u, 9 * u, 9 * u), 30 * 16, 280 * 16)
    elif shape == "pin":
        painter.setPen(QColor(0, 0, 0, 0))
        painter.drawEllipse(QPointF(c.x(), c.y() - 1.5 * u), 3 * u, 3 * u)
        path = QPainterPath(QPointF(c.x() - 2.2 * u, c.y()))
        path.lineTo(c.x() + 2.2 * u, c.y())
        path.lineTo(c.x(), c.y() + 5 * u)
        path.closeSubpath()
        painter.drawPath(path)
    painter.restore()
