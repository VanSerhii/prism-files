# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Окно «Операции»: все копирования, перемещения и распаковки — идущие и в очереди.

Как в Windows 11 и Deepin: паузу и отмену можно делать по отдельности или для всех,
порядок очереди меняется стрелками, любую задачу можно запустить сразу.
"""
from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QToolButton, QFrame,
                               QScrollArea, QWidget, QProgressBar)

from . import icons
from .csd import CsdDialog
from .i18n import tr
from .utils import items_text

KIND_ICON = {"copy": "copy", "move": "cut", "extract": "archive", "compress": "archive",
             "trash": "trash", "delete": "trash"}


def _btn(icon, tip, cb):
    b = QToolButton()
    b.setIcon(icons.svg_icon(icon))
    b.setProperty("svg", icon)
    b.setIconSize(QSize(16, 16))
    b.setFixedSize(30, 30)
    b.setToolTip(tip)
    b.clicked.connect(cb)
    return b


class JobRow(QFrame):
    def __init__(self, ops, job, parent=None):
        super().__init__(parent)
        from .fileops import TITLES
        from .progressui import place_names
        self.ops, self.job = ops, job
        self.setObjectName("Card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 8, 8)
        lay.setSpacing(10)
        ic = QLabel()
        ic.setPixmap(icons.svg_icon(KIND_ICON.get(job["kind"], "copy")).pixmap(22, 22))
        lay.addWidget(ic, 0, Qt.AlignTop)
        mid = QVBoxLayout()
        mid.setSpacing(3)
        w = job["worker"]
        src, dst = place_names(job["kind"], w.sources, job.get("dest"))
        self.title = QLabel(f"<span style='font-weight:500'>{TITLES.get(job['kind'], '')}</span> · "
                            f"{items_text(len(w.sources))}")
        mid.addWidget(self.title)
        route = QLabel(f"{src}  →  {dst}")
        route.setObjectName("Muted")
        mid.addWidget(route)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        mid.addWidget(self.bar)
        self.state = QLabel()
        self.state.setObjectName("Muted")
        mid.addWidget(self.state)
        lay.addLayout(mid, 1)
        self.btns = QHBoxLayout()
        self.btns.setSpacing(2)
        lay.addLayout(self.btns)
        self._build_buttons()
        self.refresh()

    def _build_buttons(self):
        job, ops = self.job, self.ops
        if job.get("state") == "running":
            self.pause_b = _btn("win-min", tr('Пауза / продолжить'), self._toggle)
            self.btns.addWidget(self.pause_b)
            self.btns.addWidget(_btn("eye", tr('Показать окно операции'), self._show))
        else:
            self.btns.addWidget(_btn("up", tr('Выше в очереди'), lambda: ops.move_in_queue(job, -1)))
            self.btns.addWidget(_btn("chevron-down", tr('Ниже в очереди'), lambda: ops.move_in_queue(job, 1)))
            self.btns.addWidget(_btn("forward", tr('Запустить сейчас'), lambda: ops.run_now(job)))
        self.btns.addWidget(_btn("close", tr('Отменить'), lambda: ops.cancel_job(job)))

    def _paused(self):
        try:
            return not self.job["worker"]._pause.is_set()
        except Exception:  # noqa: BLE001
            return False

    def _toggle(self):
        self.ops.pause_job(self.job, not self._paused())

    def _show(self):
        dlg = self.job.get("dlg")
        if dlg is not None:
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()

    def refresh(self):
        job = self.job
        self.bar.setValue(int(job.get("frac", 0) * 1000))
        if job.get("state") == "running":
            p = self._paused()
            self.state.setText(tr('На паузе') if p else tr('Выполняется · {0}%').format(int(job.get("frac", 0) * 100)))
            if hasattr(self, "pause_b"):
                self.pause_b.setIcon(icons.svg_icon("forward" if p else "win-min"))
        else:
            try:
                n = self.ops.queue.index(job) + 1
            except ValueError:
                n = 0
            self.state.setText(tr('В очереди · {0}-я').format(n) + " — " + tr('ждёт, пока освободится диск'))


class OpsWindow(CsdDialog):
    def __init__(self, ops, parent=None):
        super().__init__(parent)
        self.ops = ops
        self.setWindowTitle(tr('Операции'))
        self.setModal(False)
        self.resize(560, 420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(10)
        self.head = QLabel()
        lay.addWidget(self.head)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.NoFrame)
        self.inner = QWidget()
        self.list = QVBoxLayout(self.inner)
        self.list.setContentsMargins(0, 0, 0, 0)
        self.list.setSpacing(8)
        self.area.setWidget(self.inner)
        lay.addWidget(self.area, 1)
        row = QHBoxLayout()
        self.pause_all = QPushButton(tr('Пауза для всех'))
        self.pause_all.clicked.connect(lambda: ops.pause_all(True))
        self.resume_all = QPushButton(tr('Продолжить все'))
        self.resume_all.clicked.connect(lambda: ops.pause_all(False))
        row.addWidget(self.pause_all)
        row.addWidget(self.resume_all)
        row.addStretch()
        close = QPushButton(tr('Закрыть'))
        close.clicked.connect(self.close)
        row.addWidget(close)
        lay.addLayout(row)
        self.rows = []
        ops.queueChanged.connect(self.rebuild)
        self.timer = QTimer(self)
        self.timer.setInterval(400)
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        self.rebuild()

    def rebuild(self):
        for r in self.rows:
            r.deleteLater()
        self.rows = []
        while self.list.count():
            it = self.list.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        jobs = self.ops.jobs()
        for job in jobs:
            r = JobRow(self.ops, job, self.inner)
            self.list.addWidget(r)
            self.rows.append(r)
        if not jobs:
            empty = QLabel(tr('Сейчас нет операций. Здесь появятся копирования, перемещения и распаковки.'))
            empty.setObjectName("Muted")
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignCenter)
            self.list.addWidget(empty)
        self.list.addStretch()
        run = sum(1 for j in jobs if j.get("state") == "running")
        self.head.setText(tr('Выполняется: {0} · в очереди: {1}').format(run, len(jobs) - run))
        self.pause_all.setEnabled(run > 0)
        self.resume_all.setEnabled(run > 0)

    def _tick(self):
        for r in self.rows:
            try:
                r.refresh()
            except RuntimeError:
                pass

    def closeEvent(self, e):
        self.timer.stop()
        try:
            self.ops.queueChanged.disconnect(self.rebuild)
        except (RuntimeError, TypeError):
            pass
        super().closeEvent(e)


_win = None


def show_ops(ops, parent):
    global _win
    try:
        if _win is not None and _win.isVisible():
            _win.raise_()
            _win.activateWindow()
            return _win
    except RuntimeError:
        pass
    _win = OpsWindow(ops, parent)
    _win.setAttribute(Qt.WA_DeleteOnClose)
    _win.show()
    return _win
