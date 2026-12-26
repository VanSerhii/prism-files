# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Журнал программы ~/.cache/prism-files/prism-files.log — одна запись для всех потоков.

Записи из фоновых задач (мультизагрузка, облака, копирование) идут сюда же: под замком, со временем.
Когда журнал вырастает больше 512 КБ, он переименовывается в prism-files.log.1 (прежний .1 удаляется),
а не стирается целиком — последние записи перед перезапуском программы сохраняются.
В журнал пишется только диагностика: ошибки, шаги программы. Без содержимого файлов и паролей."""
import os
import threading
import time

LOG_DIR = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "prism-files")
LOG_PATH = os.path.join(LOG_DIR, "prism-files.log")
MAX_SIZE = 512 * 1024
_lock = threading.Lock()


def _rotate():
    try:
        if os.path.getsize(LOG_PATH) > MAX_SIZE:
            os.replace(LOG_PATH, LOG_PATH + ".1")
    except OSError:
        pass


def write(text, stamp=True):
    """Добавить запись. Безопасно из любого потока; ошибки записи не мешают работе программы."""
    text = str(text).rstrip()
    if not text:
        return
    if stamp:
        text = time.strftime("%Y-%m-%d %H:%M:%S ") + text
    with _lock:
        try:
            os.makedirs(LOG_DIR, mode=0o700, exist_ok=True)
            _rotate()
            fd = os.open(LOG_PATH, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as f:
                f.write(text + "\n")
        except OSError:
            pass
