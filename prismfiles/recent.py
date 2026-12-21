# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Недавние файлы: общий список рабочего стола (recently-used.xbel — его ведут GNOME, Cinnamon,
LibreOffice, просмотрщики) плюс файлы, открытые из Prism Files."""
import json
import os
import time
import urllib.parse
import xml.etree.ElementTree as ET

from .utils import DATA_DIR

XBEL = os.path.join(os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")), "recently-used.xbel")
OWN = os.path.join(DATA_DIR, "recent.json")
LIMIT = 300


def _iso(ts):
    try:
        from datetime import datetime
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except (ValueError, AttributeError):
        return 0.0


def _from_xbel():
    out = {}
    try:
        root = ET.parse(XBEL).getroot()
    except (OSError, ET.ParseError):
        return out
    for b in root.iter("bookmark"):
        href = b.get("href", "")
        if not href.startswith("file://"):
            continue
        p = urllib.parse.unquote(href[7:])
        t = max(_iso(b.get("visited", "")), _iso(b.get("modified", "")), _iso(b.get("added", "")))
        out[p] = max(out.get(p, 0), t)
    return out


def _own():
    try:
        with open(OWN, encoding="utf-8") as f:
            return {k: float(v) for k, v in json.load(f).items()}
    except (OSError, ValueError, AttributeError):
        return {}


def record(paths):
    """Запомнить файлы, открытые из программы."""
    d = _own()
    now = time.time()
    for p in paths:
        if p and os.path.isfile(p):
            d[p] = now
    if len(d) > LIMIT:
        d = dict(sorted(d.items(), key=lambda kv: kv[1], reverse=True)[:LIMIT])
    try:
        os.makedirs(os.path.dirname(OWN), exist_ok=True)
        with open(OWN, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    except OSError:
        pass


def items(limit=200):
    """[(путь, время)] — существующие файлы, самые свежие сверху."""
    merged = _from_xbel()
    for p, t in _own().items():
        merged[p] = max(merged.get(p, 0), t)
    res = []
    for p, t in sorted(merged.items(), key=lambda kv: kv[1], reverse=True):
        if os.path.isfile(p):
            res.append((p, t))
            if len(res) >= limit:
                break
    return res


def clear_own():
    try:
        os.remove(OWN)
    except OSError:
        pass
