# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Живое окно копирования: анимация «полёта» файлов из папки в папку, наполнение папки назначения,
график скорости (как в Windows 10/11) и плитки с цифрами."""
import math
import os
import random
import time

from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import QPainter, QColor, QPainterPath, QLinearGradient, QPen, QFont, QBrush
from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout, QHBoxLayout, QFrame

from .theme import theme
from .utils import human_size
from .i18n import tr


def _col(c, a=1.0):
    q = QColor(c)
    q.setAlphaF(max(0.0, min(1.0, a)))
    return q


def fmt_time(sec):
    if sec is None:
        return "—"
    s = int(sec)
    if s >= 3600:
        return tr('{0} ч {1} мин').format(s // 3600, (s % 3600) // 60)
    if s >= 60:
        return tr('{0} мин {1} с').format(s // 60, s % 60)
    return tr('{0} с').format(max(1, s))


class FlowScene(QWidget):
    """Источник слева, назначение справа, между ними по дуге летят документы.
    Чем выше скорость — тем гуще поток. Назначение «наполняется» по мере выполнения."""

    def __init__(self, kind, src_name, dst_name, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.src_name, self.dst_name = src_name, dst_name
        self.setMinimumHeight(132)
        self.frac = 0.0
        self.shown_frac = 0.0
        self.rate = 0.0          # 0..1 — насколько «густой» поток
        self.paused = False
        self.done = False
        self.done_t = 0.0
        self.parts = []
        self.spawn_acc = 0.0
        self.phase = 0.0
        self._last = time.monotonic()
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)
        self.timer.start()

    def set_state(self, frac, rate, paused=False):
        self.frac, self.rate, self.paused = frac, rate, paused

    def finish(self):
        self.done = True
        self.done_t = 0.0
        self.frac = 1.0

    def _tick(self):
        if not self.isVisible():
            self._last = time.monotonic()
            return
        now = time.monotonic()
        dt = min(0.05, now - self._last)
        self._last = now
        self.phase += dt
        self.shown_frac += (self.frac - self.shown_frac) * min(1.0, dt * 6)
        if self.done:
            self.done_t = min(1.0, self.done_t + dt * 2.2)
        if not self.paused:
            if not self.done:
                self.spawn_acc += dt * (2.0 + 14.0 * self.rate)
                while self.spawn_acc >= 1:
                    self.spawn_acc -= 1
                    self.parts.append({"t": 0.0, "v": random.uniform(0.75, 1.25),
                                       "wob": random.uniform(-1, 1), "rot": random.uniform(-25, 25),
                                       "hue": random.choice((0, 0, 0, 1, 2))})
            for p in self.parts:
                p["t"] += dt * 0.9 * p["v"] * (0.7 + 0.8 * self.rate)
            self.parts = [p for p in self.parts if p["t"] < 1.0]
        self.update()

    # ---- рисование ----
    def _folder(self, p, cx, cy, w, accent, fill=None, label=""):
        h = w * 0.74
        x, y = cx - w / 2, cy - h / 2
        back = QPainterPath()
        back.addRoundedRect(QRectF(x, y, w * 0.42, h * 0.3), 5, 5)
        back.addRoundedRect(QRectF(x, y + h * 0.12, w, h * 0.88), 8, 8)
        p.setPen(Qt.NoPen)
        p.setBrush(_col(QColor(accent).darker(135)))
        p.drawPath(back)
        # «содержимое» — уровень наполнения
        if fill is not None and fill > 0.001:
            inner = QRectF(x + 5, y + h * 0.2, w - 10, h * 0.76)
            level = inner.bottom() - inner.height() * fill
            path = QPainterPath()
            path.moveTo(inner.left(), inner.bottom())
            steps = 24
            for i in range(steps + 1):
                xx = inner.left() + inner.width() * i / steps
                wave = 0 if fill >= 0.999 else math.sin(self.phase * 4 + i * 0.6) * 2.2
                path.lineTo(xx, max(inner.top(), level + wave))
            path.lineTo(inner.right(), inner.bottom())
            path.closeSubpath()
            p.setBrush(_col("#ffffff", 0.85))
            p.drawPath(path)
        front = QPainterPath()
        front.addRoundedRect(QRectF(x - 2, y + h * 0.36, w + 4, h * 0.64), 8, 8)
        g = QLinearGradient(0, y + h * 0.36, 0, y + h)
        g.setColorAt(0, _col(QColor(accent).lighter(125), 0.92))
        g.setColorAt(1, _col(accent, 0.92))
        p.setBrush(QBrush(g))
        p.drawPath(front)
        if label:
            self._label(p, cx, y + h + 6, label)

    def _trash(self, p, cx, cy, w, color, fill, label):
        h = w * 0.95
        x, y = cx - w * 0.38, cy - h / 2 + 8
        p.setPen(Qt.NoPen)
        p.setBrush(_col(color))
        p.drawRoundedRect(QRectF(cx - w * 0.46, y - 9, w * 0.92, 7), 3, 3)
        p.drawRoundedRect(QRectF(cx - w * 0.12, y - 15, w * 0.24, 7), 3, 3)
        body = QRectF(x, y, w * 0.76, h * 0.86)
        p.setBrush(_col(QColor(color).darker(125)))
        p.drawRoundedRect(body, 7, 7)
        if fill > 0.001:
            lv = QRectF(body.left() + 4, body.bottom() - (body.height() - 8) * fill - 4, body.width() - 8,
                        (body.height() - 8) * fill)
            p.setBrush(_col("#ffffff", 0.55))
            p.drawRoundedRect(lv, 4, 4)
        p.setPen(QPen(_col("#ffffff", 0.6), 2.2, Qt.SolidLine, Qt.RoundCap))
        for i in (0.3, 0.5, 0.7):
            xx = body.left() + body.width() * i
            p.drawLine(QPointF(xx, body.top() + 10), QPointF(xx, body.bottom() - 10))
        self._label(p, cx, y + h * 0.86 + 6, label)

    def _box(self, p, cx, cy, w, color, fill, label):
        # архив: коробка с «молнией»
        h = w * 0.8
        r = QRectF(cx - w / 2, cy - h / 2, w, h)
        p.setPen(Qt.NoPen)
        p.setBrush(_col(QColor(color).darker(120)))
        p.drawRoundedRect(r, 8, 8)
        if fill > 0.001:
            p.setBrush(_col("#ffffff", 0.35))
            p.drawRoundedRect(QRectF(r.left() + 4, r.bottom() - (h - 8) * fill - 4, w - 8, (h - 8) * fill), 5, 5)
        p.setBrush(_col("#ffffff", 0.85))
        for i in range(5):
            p.drawRect(QRectF(cx - 4 + (i % 2) * 4, r.top() + 6 + i * 7, 4, 5))
        self._label(p, cx, r.bottom() + 6, label)

    def _label(self, p, cx, top, text):
        f = QFont(self.font())
        f.setPointSizeF(max(8.0, f.pointSizeF() - 0.5))
        p.setFont(f)
        p.setPen(_col(theme.c["muted"]))
        fm = p.fontMetrics()
        t = fm.elidedText(text, Qt.ElideMiddle, 150)
        p.drawText(QRectF(cx - 80, top, 160, fm.height() + 2), Qt.AlignHCenter | Qt.AlignTop, t)

    def _doc(self, p, pt, scale, rot, color, alpha):
        p.save()
        p.translate(pt)
        p.rotate(rot)
        p.scale(scale, scale)
        p.setPen(Qt.NoPen)
        p.setBrush(_col("#000000", 0.18 * alpha))
        p.drawRoundedRect(QRectF(-8, -9, 18, 22), 3, 3)
        p.setBrush(_col("#ffffff", alpha))
        p.drawRoundedRect(QRectF(-9, -11, 18, 22), 3, 3)
        p.setBrush(_col(color, alpha))
        p.drawRoundedRect(QRectF(-6, -7, 9, 2.6), 1.3, 1.3)
        p.setBrush(_col(color, 0.45 * alpha))
        p.drawRoundedRect(QRectF(-6, -2, 12, 2.4), 1.2, 1.2)
        p.drawRoundedRect(QRectF(-6, 3, 10, 2.4), 1.2, 1.2)
        p.restore()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        acc = QColor(theme.accent)
        if self.paused:
            acc = QColor("#9aa0a6")
        cy = h * 0.42
        x1, x2 = w * 0.17, w * 0.83
        size = min(76.0, h * 0.58)
        # дорожка
        path = QPainterPath()
        path.moveTo(x1 + size * 0.35, cy)
        ctrl = QPointF(w / 2, cy - h * 0.42)
        path.quadTo(ctrl, QPointF(x2 - size * 0.35, cy))
        pen = QPen(_col(theme.c["muted"], 0.35), 1.6, Qt.DashLine, Qt.RoundCap)
        pen.setDashPattern([2, 5])
        pen.setDashOffset(-self.phase * 14 if not self.paused else 0)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        # источник
        src_fade = 0.55 if self.kind == "move" else 1.0
        src_fade = 1.0 - (1.0 - src_fade) * self.shown_frac
        p.setOpacity(src_fade)
        if self.kind == "extract":
            self._box(p, x1, cy, size, acc, 1.0 - self.shown_frac, self.src_name)
        else:
            self._folder(p, x1, cy, size, acc, None, self.src_name)
        p.setOpacity(1.0)
        # назначение
        fill = self.shown_frac
        if self.kind in ("trash", "delete"):
            col = QColor("#e01b24") if self.kind == "delete" and not self.paused else acc
            self._trash(p, x2, cy, size, col, fill, self.dst_name)
        elif self.kind == "compress":
            self._box(p, x2, cy, size, acc, fill, self.dst_name)
        else:
            self._folder(p, x2, cy, size, acc, fill, self.dst_name)
        # летящие документы
        palette = (acc, QColor("#f5a524"), QColor("#26a269"))
        for d in self.parts:
            t = d["t"]
            pt = path.pointAtPercent(t)
            pt += QPointF(0, math.sin(t * math.pi * 3 + d["wob"] * 3) * 3 * d["wob"])
            sc = 0.75 + 0.45 * math.sin(t * math.pi)
            a = min(1.0, t * 6, (1 - t) * 6)
            self._doc(p, pt, sc, d["rot"] * (1 - t), palette[d["hue"]], a * (0.5 if self.paused else 1.0))
        # готово — галочка над назначением
        if self.done:
            k = 1 - (1 - self.done_t) ** 3
            r = 15 * (0.6 + 0.4 * k)
            c = QPointF(x2 + size * 0.36, cy - size * 0.36)
            p.setPen(Qt.NoPen)
            p.setBrush(_col("#26a269", k))
            p.drawEllipse(c, r, r)
            pen = QPen(_col("#ffffff", k), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            p.setPen(pen)
            ck = QPainterPath()
            ck.moveTo(c + QPointF(-6, 0))
            ck.lineTo(c + QPointF(-1.5, 4.5))
            ck.lineTo(c + QPointF(7, -5))
            p.drawPath(ck)
        p.end()


class SpeedGraph(QWidget):
    """График скорости по ходу операции: ось X — сколько сделано, ось Y — скорость."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(86)
        self.samples = []      # (доля, скорость)
        self.peak = 1.0
        self.paused = False

    def add(self, frac, speed):
        if self.samples and frac < self.samples[-1][0]:
            return
        self.samples.append((frac, speed))
        if len(self.samples) > 600:
            self.samples = self.samples[::2]
        self.peak = max(self.peak * 0.995, speed, 1.0)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 4, -1, -14)
        acc = QColor("#9aa0a6") if self.paused else QColor(theme.accent)
        p.setPen(Qt.NoPen)
        p.setBrush(_col(theme.c["text"], 0.04))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0, 0, 0, -10), 10, 10)
        # сетка
        p.setPen(QPen(_col(theme.c["text"], 0.08), 1))
        for i in range(1, 4):
            y = r.top() + r.height() * i / 4
            p.drawLine(QPointF(r.left() + 8, y), QPointF(r.right() - 8, y))
        if not self.samples:
            p.end()
            return
        top = self.peak * 1.25
        last = self.samples[-1]
        line = QPainterPath()
        area = QPainterPath()
        x0 = r.left() + 8
        wspan = r.width() - 16

        def pt(f, s):
            return QPointF(x0 + wspan * f, r.bottom() - r.height() * min(1.0, s / top))
        area.moveTo(QPointF(x0, r.bottom()))
        for i, (f, s) in enumerate(self.samples):
            q = pt(f, s)
            (line.moveTo if i == 0 else line.lineTo)(q)
            area.lineTo(q)
        area.lineTo(QPointF(x0 + wspan * last[0], r.bottom()))
        area.closeSubpath()
        g = QLinearGradient(0, r.top(), 0, r.bottom())
        g.setColorAt(0, _col(acc, 0.45))
        g.setColorAt(1, _col(acc, 0.04))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawPath(area)
        p.setPen(QPen(acc, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(line)
        # текущая скорость: пунктир и подпись
        y = pt(0, last[1]).y()
        pen = QPen(_col(theme.c["text"], 0.35), 1, Qt.DashLine)
        p.setPen(pen)
        p.drawLine(QPointF(x0, y), QPointF(r.right() - 8, y))
        head = pt(*last)
        p.setPen(Qt.NoPen)
        p.setBrush(_col(acc, 0.25))
        p.drawEllipse(head, 7, 7)
        p.setBrush(acc)
        p.drawEllipse(head, 3.5, 3.5)
        f = QFont(self.font())
        f.setPointSizeF(max(8.0, f.pointSizeF() - 1))
        p.setFont(f)
        p.setPen(_col(theme.c["muted"]))
        txt = tr('{0}/с').format(human_size(last[1]))
        fm = p.fontMetrics()
        tw = fm.horizontalAdvance(txt) + 10
        tx = min(max(x0, head.x() - tw / 2), r.right() - tw)
        ty = y - fm.height() - 4 if y - fm.height() - 4 > r.top() else y + 4
        p.setPen(Qt.NoPen)
        p.setBrush(_col(theme.c["base"], 0.9))
        p.drawRoundedRect(QRectF(tx, ty, tw, fm.height() + 2), 6, 6)
        p.setPen(_col(theme.c["text"]))
        p.drawText(QRectF(tx, ty, tw, fm.height() + 2), Qt.AlignCenter, txt)
        p.setPen(_col(theme.c["muted"]))
        p.drawText(QRectF(x0, r.bottom() + 1, wspan, 13), Qt.AlignLeft | Qt.AlignVCenter, "0%")
        p.drawText(QRectF(x0, r.bottom() + 1, wspan, 13), Qt.AlignRight | Qt.AlignVCenter, "100%")
        p.end()


class StatTile(QFrame):
    def __init__(self, caption, parent=None):
        super().__init__(parent)
        self.setObjectName("StatTile")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 7, 10, 7)
        lay.setSpacing(1)
        self.value = QLabel("—")
        self.value.setStyleSheet("font-size: 15px; font-weight: 500;")
        cap = QLabel(caption)
        cap.setObjectName("Muted")
        cap.setStyleSheet("font-size: 11px;")
        lay.addWidget(self.value)
        lay.addWidget(cap)
        self.setStyleSheet(f"#StatTile {{ background: {theme.rgba(theme.c['text'], 0.05)};"
                           f" border-radius: 10px; }}")


class ProgressBarSmooth(QWidget):
    """Полоса прогресса с плавным движением и бегущим бликом."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(10)
        self.frac = 0.0
        self.shown = 0.0
        self.paused = False
        self.t = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)
        self.timer.start()

    def _tick(self):
        if not self.isVisible():
            return
        self.shown += (self.frac - self.shown) * 0.12
        if not self.paused:
            self.t = (self.t + 0.012) % 1.6
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        rad = r.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(_col(theme.c["text"], 0.08))
        p.drawRoundedRect(r, rad, rad)
        if self.shown > 0.002:
            fr = QRectF(r.left(), r.top(), max(r.height(), r.width() * self.shown), r.height())
            acc = QColor("#9aa0a6") if self.paused else QColor(theme.accent)
            g = QLinearGradient(fr.left(), 0, fr.right(), 0)
            g.setColorAt(0, acc.lighter(115))
            g.setColorAt(1, acc)
            p.setBrush(QBrush(g))
            p.drawRoundedRect(fr, rad, rad)
            if not self.paused:
                x = fr.left() + (self.t - 0.3) * fr.width()
                sh = QLinearGradient(x - 40, 0, x + 40, 0)
                sh.setColorAt(0, _col("#ffffff", 0))
                sh.setColorAt(0.5, _col("#ffffff", 0.45))
                sh.setColorAt(1, _col("#ffffff", 0))
                p.setClipRect(fr)
                p.setBrush(QBrush(sh))
                p.drawRoundedRect(fr, rad, rad)
        p.end()


def place_names(kind, sources, dest):
    src = os.path.basename(os.path.dirname(sources[0].rstrip("/"))) if sources else ""
    if kind in ("trash",):
        dst = tr('Корзина')
    elif kind == "delete":
        dst = tr('Удаление')
    elif kind == "compress":
        dst = os.path.basename(dest) if dest and not os.path.isdir(dest) else tr('Архив')
    else:
        dst = os.path.basename((dest or "").rstrip("/")) or (dest or "")
    if kind == "extract" and sources:
        src = os.path.basename(sources[0])
    return src or "/", dst or "/"
