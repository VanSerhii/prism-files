# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Отдельные окна инструментов (запись флешки, мультизагрузочная флешка) и долгие задания в них.

Окна не привязаны к главному: им можно пользоваться дальше. Главное окно перед закрытием спрашивает
running() — и, если пользователь согласен, вызывает stop_all() и close_windows()."""
_windows = []        # открытые окна инструментов (держим ссылку, иначе Python их удалит)
_jobs = {}           # ключ → (название, функция «идёт ли», функция «остановить», поток или None)


def keep(win):
    """Показать окно как самостоятельное и держать его, пока оно открыто."""
    from PySide6.QtCore import Qt
    win.setWindowFlag(Qt.Window, True)
    win.setWindowModality(Qt.NonModal)
    _windows.append(win)

    def gone(*_):
        if win in _windows:
            _windows.remove(win)
    win.finished.connect(gone)
    win.show()
    win.raise_()
    win.activateWindow()


def register(key, title, running, stop, thread=None):
    _jobs[key] = (title, running, stop, thread)


def unregister(key):
    _jobs.pop(key, None)


def running():
    """Названия незаконченных заданий."""
    out = []
    for title, is_running, _stop, _t in list(_jobs.values()):
        try:
            if is_running():
                out.append(title)
        except RuntimeError:          # окно уже удалено
            pass
    return out


def stop_all(wait_ms=15000):
    """Остановить всё и подождать, пока задания уберут за собой (отключат флешку и т. п.)."""
    import time
    threads = []
    for _title, is_running, stop, thread in list(_jobs.values()):
        try:
            if is_running():
                stop()
                t = thread() if callable(thread) else thread
                if t is not None:
                    threads.append(t)
        except RuntimeError:
            pass
    if not threads:
        return
    from PySide6.QtWidgets import QApplication
    from . import csd
    from .i18n import tr
    dlg = csd.busy(None, tr('Остановка'), tr('Останавливаю запись и отключаю флешку…'))
    end = time.monotonic() + wait_ms / 1000
    while time.monotonic() < end:
        try:
            if not any(t.isRunning() for t in threads):
                break
        except RuntimeError:
            break
        QApplication.processEvents()
        time.sleep(0.05)
    dlg.close()


def close_windows():
    for w in list(_windows):
        try:
            if hasattr(w, "guard"):
                w.guard = None            # без вопроса «Остановить запись?» — уже спросили в главном окне
            w.done(0)
        except RuntimeError:
            pass
    _windows.clear()
