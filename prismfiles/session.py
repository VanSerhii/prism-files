# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Безопасный режим.

Каждый запущенный процесс оставляет отметку sessions/<pid> и убирает её при нормальном выходе
(в том числе при выключении компьютера и закрытии из установщика — по SIGTERM/SIGHUP).
Если при запуске найдена отметка процесса, которого уже нет, — прошлый запуск упал
или был принудительно завершён из-за зависания. Тогда окно открывается в безопасном режиме:
без миниатюр, прозрачности и предпросмотра — того, что чаще всего приводит к сбоям.
Настройки пользователя при этом не меняются.
"""
import os
import signal
import sys

from .doctor import CACHE

SESS_DIR = os.path.join(CACHE, "sessions")
SAFE_OVERRIDES = {"thumbnails": False, "window_opacity": 1.0, "menu_opacity": 1.0, "preview": False}

safe_mode = False
crashed_before = False
_marker = None


def _alive(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return b"prismfiles" in f.read()
    except OSError:
        return False


def begin(argv):
    """Вызывается в самом начале запуска. Возвращает True, если нужен безопасный режим."""
    global safe_mode, crashed_before, _marker
    try:
        os.makedirs(SESS_DIR, exist_ok=True)
        for name in os.listdir(SESS_DIR):
            if not name.isdigit():
                continue
            if int(name) == os.getpid() or _alive(int(name)):
                continue
            crashed_before = True
            try:
                os.remove(os.path.join(SESS_DIR, name))
            except OSError:
                pass
        _marker = os.path.join(SESS_DIR, str(os.getpid()))
        open(_marker, "w").close()
    except OSError:
        _marker = None
    safe_mode = crashed_before or "--safe-mode" in argv
    return safe_mode


def end():
    """Нормальный выход — отметку убираем."""
    global _marker
    if _marker:
        try:
            os.remove(_marker)
        except OSError:
            pass
        _marker = None


def install_signal_handlers(app):
    """SIGTERM/SIGHUP/SIGINT — аккуратный выход (это не сбой)."""
    def handler(_sig, _frm):
        end()
        try:
            app.quit()
        except Exception:  # noqa: BLE001
            sys.exit(0)
    for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        try:
            signal.signal(s, handler)
        except (ValueError, OSError):
            pass
    # Python обрабатывает сигналы только между командами байт-кода: «будим» его таймером
    try:
        from PySide6.QtCore import QTimer
        t = QTimer(app)
        t.setInterval(500)
        t.timeout.connect(lambda: None)
        t.start()
        app._sig_timer = t
    except Exception:  # noqa: BLE001
        pass


def apply_overrides(cfg):
    """Подменить опасные настройки на время сеанса. Возвращает исходные значения."""
    if not safe_mode:
        return {}
    saved = {k: cfg.get(k) for k in SAFE_OVERRIDES}
    cfg.update(SAFE_OVERRIDES)
    return saved


def restart_normal():
    """Перезапустить программу в обычном режиме."""
    import subprocess
    end()
    args = [a for a in sys.argv[1:] if a != "--safe-mode"]
    subprocess.Popen([sys.executable, "-m", "prismfiles", *args], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
