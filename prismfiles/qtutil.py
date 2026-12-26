# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Безопасная связь фоновых потоков с окнами.

В PySide6 сигнал, подключённый к обычной функции или lambda, выполняется в потоке, который его
отправил. Если это фоновый поток (запись флешки, подсчёт суммы…), а функция трогает окно, Qt
падает (SIGSEGV). on_ui() передаёт вызов через объект, живущий в главном потоке, — Qt сам
поставит его в очередь главного потока.
"""
from PySide6.QtCore import QObject, Signal


class _Relay(QObject):
    fire = Signal(object)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn
        self.fire.connect(self._call)        # обе стороны в главном потоке — вызов из очереди

    def _call(self, args):
        self._fn(*args)

    def forward(self, *args):
        self.fire.emit(args)


def on_ui(signal, fn, owner=None):
    """Подключить сигнал фонового потока к функции так, чтобы она выполнялась в главном потоке.
    owner — окно или объект главного потока, рядом с которым будет жить посредник."""
    from PySide6.QtCore import QCoreApplication
    r = _Relay(fn, owner)
    app = QCoreApplication.instance()
    if owner is None and app is not None:
        r.moveToThread(app.thread())
    signal.connect(r.forward)
    if owner is None:
        _keep.append(r)
    return r


_keep = []


_held = []


def hold(thread):
    """Держать ссылку на фоновый поток, пока он не завершится по-настоящему.

    Окна обнуляют свои ссылки на поток, как только он сообщил «готово», — но в этот момент run() ещё
    не вернулся. Если Python удалит объект QThread раньше, Qt аварийно завершит программу
    («QThread: Destroyed while thread is still running»). Завершившиеся потоки убираются при следующем вызове."""
    _held[:] = [t for t in _held if _alive(t)]
    _held.append(thread)
    return thread


def _alive(t):
    try:
        return not t.isFinished() if hasattr(t, "isFinished") else False
    except RuntimeError:          # объект Qt уже удалён
        return False
