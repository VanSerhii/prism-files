# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Живой значок программы.

* PrismLogo — анимированный значок в панели окна: при запуске листы выезжают из папки,
  при наведении и во время копирования/перемещения — плавно «перелистываются».
* DockProgress — прогресс операций и счётчик прямо на значке в доке Ubuntu (Dash to Dock / Ubuntu Dock,
  Plank, KDE) через стандартный интерфейс com.canonical.Unity.LauncherEntry.
"""
import math
import os
import shutil
import subprocess

from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, QByteArray
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QWidget

APP_URI = "application://prism-files.desktop"
_LOGO = os.path.join(os.path.dirname(__file__), "data", "prism-files.svg")


def _layers():
    """Значок разбит на слои: задник папки, листы, передняя стенка — листы анимируем."""
    try:
        s = open(_LOGO, encoding="utf-8").read()
    except OSError:
        return {}
    head = s[:s.find("<!--")] if "<!--" in s else s
    a, b = s.find("<!-- листы -->"), s.find("<!-- передняя стенка -->")
    if a == -1 or b == -1:
        return {"back": s, "sheets": "", "front": ""}
    tail = "</svg>"
    return {"back": s[:a] + tail, "sheets": head + s[a:b] + tail, "front": head + s[b:s.rfind("</svg>")] + tail}


class PrismLogo(QWidget):
    def __init__(self, size=28, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setToolTip("Prism Files")
        self.setCursor(Qt.PointingHandCursor)
        self._grow = 0.0      # 0..1 — длина лучей при «рождении»
        self._phase = 0.0
        self._busy = False
        self._hover = 0
        self._pm = {}
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self._tick)
        QTimer.singleShot(250, self.play)

    # ---- управление ----
    def play(self):
        self._grow = 0.0
        self.timer.start()

    def set_busy(self, busy):
        if busy == self._busy:
            return
        self._busy = busy
        if busy:
            self.timer.start()

    def enterEvent(self, e):
        self._hover = 40
        self.timer.start()
        super().enterEvent(e)

    def _tick(self):
        self._phase += 0.12
        if self._grow < 1.0:
            self._grow = min(1.0, self._grow + 0.045)
        if self._hover:
            self._hover -= 1
        if self._grow >= 1.0 and not self._busy and not self._hover:
            self._phase = 0.0
            self.timer.stop()
        self.update()

    # ---- рисование ----
    def _layer(self, which):
        dpr = self.devicePixelRatioF()
        key = (which, self.width(), dpr)
        if key not in self._pm:
            from PySide6.QtSvg import QSvgRenderer
            src = _layers().get(which, "")
            pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
            pm.fill(Qt.transparent)
            if src:
                r = QSvgRenderer(QByteArray(src.encode("utf-8")))
                p = QPainter(pm)
                r.render(p, QRectF(0, 0, pm.width(), pm.height()))
                p.end()
            pm.setDevicePixelRatio(dpr)
            self._pm[key] = pm
        return self._pm[key]

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(0, 0, self._layer("back"))
        g = 1 - (1 - self._grow) ** 3          # при запуске листы выезжают из папки
        dy = (1 - g) * self.height() * 0.28
        if self._busy or self._hover:          # во время копирования листы «перелистываются»
            dy += (0.5 + 0.5 * math.sin(self._phase)) * self.height() * 0.08
        p.save()
        p.setClipRect(QRectF(0, 0, self.width(), self.height() * 0.78))  # листы не вылезают снизу папки
        p.drawPixmap(QPointF(0, dy), self._layer("sheets"))
        p.restore()
        p.drawPixmap(0, 0, self._layer("front"))
        p.end()

    def mousePressEvent(self, e):
        self.play()
        super().mousePressEvent(e)


class DockProgress:
    """Прогресс и счётчик операций на значке в доке."""

    def __init__(self):
        self._bus = None
        self._last = None
        try:
            from PySide6.QtDBus import QDBusConnection, QDBusMessage
            bus = QDBusConnection.sessionBus()
            if bus.isConnected():
                self._bus = (bus, QDBusMessage)
        except Exception:
            self._bus = None
        self._gdbus = shutil.which("gdbus")

    def update(self, progress=None, count=0, urgent=False):
        props = {"progress-visible": progress is not None,
                 "progress": float(progress or 0.0),
                 "count-visible": count > 1, "count": int(count),
                 "urgent": bool(urgent)}
        state = (props["progress-visible"], round(props["progress"], 2), count, urgent)
        if state == self._last:
            return
        self._last = state
        if self._bus:
            try:
                bus, QDBusMessage = self._bus
                msg = QDBusMessage.createSignal("/com/canonical/unity/launcherentry/prismfiles",
                                                "com.canonical.Unity.LauncherEntry", "Update")
                msg.setArguments([APP_URI, props])
                bus.send(msg)
                return
            except Exception:
                pass
        if self._gdbus:
            def v(x):
                if isinstance(x, bool):
                    return "<%s>" % ("true" if x else "false")
                if isinstance(x, int):
                    return "<int64 %d>" % x
                return "<%f>" % x
            arg = "{" + ", ".join("'%s': %s" % (k, v(x)) for k, x in props.items()) + "}"
            try:
                subprocess.Popen([self._gdbus, "emit", "--session", "--object-path",
                                  "/com/canonical/unity/launcherentry/prismfiles",
                                  "--signal", "com.canonical.Unity.LauncherEntry.Update", APP_URI, arg],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass

    def clear(self):
        self.update(None, 0)
