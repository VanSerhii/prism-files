# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Проигрыватель музыки и видео в предпросмотре и быстром просмотре.

Нужен модуль Qt Multimedia (пакет PySide6-Addons, около 60 МБ). Его нет в базовой установке —
кнопка «Установить проигрыватель» скачивает ту же проверенную версию, что и остальной Qt.
"""
import subprocess
import sys

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QToolButton, QSlider, QLabel, QPushButton)

from . import icons
from .i18n import tr

try:
    from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
    from PySide6.QtMultimediaWidgets import QVideoWidget
    AVAILABLE = True
except ImportError:
    AVAILABLE = False

AUDIO = (".mp3", ".ogg", ".oga", ".opus", ".flac", ".wav", ".m4a", ".aac", ".wma")
VIDEO = (".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".wmv", ".mpg", ".mpeg", ".3gp", ".ts", ".ogv")


def is_media(path):
    return bool(path) and path.lower().endswith(AUDIO + VIDEO)


def is_video(path):
    return bool(path) and path.lower().endswith(VIDEO)


def _fmt(ms):
    s = max(0, int(ms // 1000))
    h, m, s = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def install_player(done):
    """Скачать PySide6-Addons той же версии, что Qt программы. done(ok, текст) — в главном потоке."""
    from .doctor import pinned_version
    from .utils import run_async
    import PySide6
    ver = pinned_version() or PySide6.__version__

    def work():
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--no-deps",
                            f"PySide6-Addons=={ver}"], capture_output=True, text=True)
        return r.returncode == 0, (r.stderr or r.stdout).strip()[-400:]
    run_async(work, lambda res: done(*(res or (False, ""))))


class InstallPrompt(QWidget):
    """Плашка вместо проигрывателя, если Qt Multimedia не установлен."""

    def __init__(self, win, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 4)
        t = QLabel(tr('Чтобы слушать и смотреть прямо здесь, нужен проигрыватель Qt (около 60 МБ).'))
        t.setObjectName("Muted")
        t.setWordWrap(True)
        lay.addWidget(t)
        self.btn = QPushButton(tr('Установить проигрыватель'))
        self.btn.clicked.connect(lambda: self._install(win))
        lay.addWidget(self.btn, 0, Qt.AlignLeft)

    def _install(self, win):
        self.btn.setEnabled(False)
        self.btn.setText(tr('Скачиваю…'))

        def done(ok, err):
            if ok:
                self.btn.setText(tr('Готово — перезапустите программу'))
                if win is not None and hasattr(win, "toast"):
                    win.toast(tr('Проигрыватель установлен. Перезапустите Prism Files.'))
            else:
                self.btn.setEnabled(True)
                self.btn.setText(tr('Установить проигрыватель'))
                from . import csd
                csd.warning(self, tr('Не удалось установить'), err or tr('нужен интернет'))
        install_player(done)


class SeekSlider(QSlider):
    """Ползунок, который по щелчку прыгает в место щелчка (а не на шаг)."""
    clickedTo = Signal(int)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.maximum() > 0:
            from PySide6.QtWidgets import QStyle
            x = e.position().x()
            v = QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), int(x), max(1, self.width()))
            self.setValue(v)
            self.clickedTo.emit(v)
        super().mousePressEvent(e)


class Player(QWidget):
    """Видео (если есть картинка) и полоса управления: ▶/⏸, перемотка, время, громкость."""
    playing = Signal(bool)

    def __init__(self, parent=None, show_video=True):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.8)
        self.player.setAudioOutput(self.audio)
        self.video = None
        if show_video:
            self.video = QVideoWidget(self)
            self.video.setMinimumHeight(160)
            self.player.setVideoOutput(self.video)
            lay.addWidget(self.video, 1)
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.play_b = QToolButton()
        self.play_b.setIcon(icons.svg_icon("play"))
        self.play_b.setFixedSize(32, 32)
        self.play_b.setToolTip(tr('Воспроизвести / пауза (пробел — закрыть просмотр)'))
        self.play_b.clicked.connect(self.toggle)
        bar.addWidget(self.play_b)
        back = QToolButton()
        back.setText("−10")
        back.setToolTip(tr('Назад на 10 секунд (←)'))
        back.clicked.connect(lambda: self.skip(-10000))
        bar.addWidget(back)
        self.pos = SeekSlider(Qt.Horizontal)
        self.pos.setRange(0, 0)
        self.pos.sliderMoved.connect(self.player.setPosition)
        self.pos.clickedTo.connect(self.player.setPosition)
        bar.addWidget(self.pos, 1)
        fwd = QToolButton()
        fwd.setText("+10")
        fwd.setToolTip(tr('Вперёд на 10 секунд (→)'))
        fwd.clicked.connect(lambda: self.skip(10000))
        bar.addWidget(fwd)
        self.time = QLabel("0:00")
        self.time.setObjectName("Muted")
        bar.addWidget(self.time)
        self.vol = QSlider(Qt.Horizontal)
        self.vol.setRange(0, 100)
        self.vol.setValue(80)
        self.vol.setFixedWidth(70)
        self.vol.setToolTip(tr('Громкость'))
        self.vol.valueChanged.connect(lambda v: self.audio.setVolume(v / 100))
        bar.addWidget(self.vol)
        self.speed = QToolButton()
        self.speed.setText("1×")
        self.speed.setToolTip(tr('Скорость воспроизведения'))
        self.speed.clicked.connect(self._next_speed)
        bar.addWidget(self.speed)
        lay.addLayout(bar)
        self.player.durationChanged.connect(lambda d: (self.pos.setRange(0, d), self._time()))
        self.player.positionChanged.connect(self._pos)
        self.player.playbackStateChanged.connect(self._state)

    def load(self, path, autoplay=False):
        self.player.setSource(QUrl.fromLocalFile(path))
        if self.video is not None:
            self.video.setVisible(is_video(path))
        if autoplay:
            self.player.play()

    def skip(self, ms):
        d = self.player.duration()
        self.player.setPosition(max(0, min(d or 0, self.player.position() + ms)))

    def _next_speed(self):
        rates = (1.0, 1.25, 1.5, 2.0, 0.75)
        cur = self.player.playbackRate()
        nxt = rates[(min(range(len(rates)), key=lambda i: abs(rates[i] - cur)) + 1) % len(rates)]
        self.player.setPlaybackRate(nxt)
        self.speed.setText(f"{nxt:g}×")

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Left:
            self.skip(-5000)
        elif e.key() == Qt.Key_Right:
            self.skip(5000)
        else:
            super().keyPressEvent(e)

    def toggle(self):
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def stop(self):
        self.player.stop()
        self.player.setSource(QUrl())

    def _pos(self, p):
        if not self.pos.isSliderDown():
            self.pos.setValue(p)
        self._time()

    def _time(self):
        self.time.setText(f"{_fmt(self.player.position())} / {_fmt(self.player.duration())}")

    def _state(self, st):
        on = st == QMediaPlayer.PlayingState
        self.play_b.setIcon(icons.svg_icon("pause" if on else "play"))
        self.playing.emit(on)


def make(parent=None, show_video=True, win=None):
    """Проигрыватель или, если Qt Multimedia нет, предложение его установить."""
    if AVAILABLE:
        return Player(parent, show_video)
    return InstallPrompt(win, parent)
