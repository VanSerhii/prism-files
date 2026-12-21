# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Встроенный терминал внизу окна (F4), как в Dolphin.

Настоящая командная оболочка пользователя (bash, zsh…) в псевдотерминале; экран терминала
разбирает библиотека pyte. Терминал сам переходит в папку, открытую в активной панели, —
но только когда в нём ничего не запущено (не мешает работающей команде).
Если pyte не установлен, вместо панели открывается обычный внешний терминал.
"""
import fcntl
import os
import pty
import shlex
import signal
import struct
import termios

from PySide6.QtCore import Qt, QSocketNotifier, Signal, QRect, QTimer, QPoint
from PySide6.QtGui import QPainter, QColor, QFont, QFontMetrics, QGuiApplication, QFontDatabase
from PySide6.QtWidgets import QWidget, QFrame, QHBoxLayout, QVBoxLayout, QLabel, QToolButton, QSizePolicy

from . import icons
from .i18n import tr
from .theme import theme, Menu

try:
    import pyte
    HAVE_PYTE = True
except ImportError:  # pragma: no cover
    pyte = None
    HAVE_PYTE = False

# палитра в духе GNOME Terminal (Tango): обычные и яркие цвета
ANSI = {
    "black": "#2e3436", "red": "#cc0000", "green": "#4e9a06", "brown": "#c4a000", "yellow": "#c4a000",
    "blue": "#3465a4", "magenta": "#75507b", "cyan": "#06989a", "white": "#d3d7cf",
    "brightblack": "#555753", "brightred": "#ef2929", "brightgreen": "#8ae234", "brightbrown": "#fce94f",
    "brightyellow": "#fce94f", "brightblue": "#729fcf", "brightmagenta": "#ad7fa8", "brightcyan": "#34e2e2",
    "brightwhite": "#eeeeec",
}

KEYS = {
    Qt.Key_Return: b"\r", Qt.Key_Enter: b"\r", Qt.Key_Backspace: b"\x7f", Qt.Key_Tab: b"\t",
    Qt.Key_Escape: b"\x1b", Qt.Key_Home: b"\x1b[H", Qt.Key_End: b"\x1b[F", Qt.Key_PageUp: b"\x1b[5~",
    Qt.Key_PageDown: b"\x1b[6~", Qt.Key_Delete: b"\x1b[3~", Qt.Key_Insert: b"\x1b[2~",
    Qt.Key_F1: b"\x1bOP", Qt.Key_F2: b"\x1bOQ", Qt.Key_F3: b"\x1bOR", Qt.Key_F4: b"\x1bOS",
    Qt.Key_F5: b"\x1b[15~", Qt.Key_F6: b"\x1b[17~", Qt.Key_F7: b"\x1b[18~", Qt.Key_F8: b"\x1b[19~",
    Qt.Key_F9: b"\x1b[20~", Qt.Key_F10: b"\x1b[21~", Qt.Key_F11: b"\x1b[23~", Qt.Key_F12: b"\x1b[24~",
}
ARROWS = {Qt.Key_Up: b"A", Qt.Key_Down: b"B", Qt.Key_Right: b"C", Qt.Key_Left: b"D"}


def user_shell():
    sh = os.environ.get("SHELL")
    if sh and os.access(sh, os.X_OK):
        return sh
    try:
        import pwd
        sh = pwd.getpwuid(os.getuid()).pw_shell
        if sh and os.access(sh, os.X_OK):
            return sh
    except (KeyError, ImportError):
        pass
    return "/bin/bash"


class TerminalView(QWidget):
    exited = Signal()
    titleChanged = Signal(str)

    def __init__(self, cwd, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_InputMethodEnabled, True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setCursor(Qt.IBeamCursor)
        f = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        f.setPointSizeF(max(9.0, f.pointSizeF()))
        self.setFont(f)
        fm = QFontMetrics(f)
        self.cw = max(1, fm.horizontalAdvance("M"))
        self.ch = max(1, fm.height())
        self.ascent = fm.ascent()
        self.cols, self.rows = 80, 12
        self.screen = pyte.HistoryScreen(self.cols, self.rows, history=3000, ratio=0.3)
        self.screen.write_process_input = self._write_str      # ответы терминала на запросы программ
        self.stream = pyte.ByteStream(self.screen)
        self.pid, self.fd = None, None
        self.notifier = None
        self.sel = None              # ((x1, y1), (x2, y2)) в ячейках экрана
        self._press = None
        self._blink = True
        self._blink_t = QTimer(self)
        self._blink_t.setInterval(600)
        self._blink_t.timeout.connect(self._toggle_blink)
        self._blink_t.start()
        self.cwd = cwd
        self._start(cwd)

    # ---------- процесс ----------
    def _start(self, cwd):
        pid, fd = pty.fork()
        if pid == 0:                       # дочерний процесс: оболочка пользователя
            try:
                os.chdir(cwd if os.path.isdir(cwd) else os.path.expanduser("~"))
            except OSError:
                pass
            env = dict(os.environ, TERM="xterm-256color", COLORTERM="truecolor", PRISM_FILES_TERMINAL="1")
            if not _utf8_locale_ok(env):
                # язык системы без сгенерированной локали: иначе bash покажет русские имена как «M-PM-…»
                env["LC_ALL"] = "C.UTF-8"
            env.pop("QT_QPA_PLATFORM", None)
            sh = user_shell()
            try:
                os.execvpe(sh, [sh], env)
            finally:
                os._exit(127)
        self.pid, self.fd = pid, fd
        fl = fcntl.fcntl(fd, fcntl.F_GETFL)
        fcntl.fcntl(fd, fcntl.F_SETFL, fl | os.O_NONBLOCK)
        self.notifier = QSocketNotifier(fd, QSocketNotifier.Read, self)
        self.notifier.activated.connect(self._read)
        self._set_size()

    def _read(self, *_a):
        try:
            data = os.read(self.fd, 65536)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            self._finished()
            return
        self.stream.feed(data)
        if getattr(self.screen, "title", ""):
            self.titleChanged.emit(self.screen.title)
        self._blink = True
        self.update()

    def _finished(self):
        if self.notifier is not None:
            self.notifier.setEnabled(False)
        try:
            os.waitpid(self.pid, os.WNOHANG)
        except (ChildProcessError, OSError, TypeError):
            pass
        self.pid = None
        self.exited.emit()

    def write(self, data):
        if self.fd is None or self.pid is None:
            return
        try:
            os.write(self.fd, data)
        except OSError:
            pass

    def _write_str(self, s):
        self.write(s.encode() if isinstance(s, str) else s)

    def stop(self):
        if self.pid:
            try:
                os.kill(self.pid, signal.SIGHUP)
            except OSError:
                pass
        if self.notifier is not None:
            self.notifier.setEnabled(False)
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
        self.fd = None
        self.pid = None

    def is_idle(self):
        """В терминале ничего не запущено (на переднем плане сама оболочка)."""
        try:
            return self.pid is not None and os.tcgetpgrp(self.fd) == self.pid
        except OSError:
            return False

    def cd(self, path):
        if not path or not os.path.isdir(path) or path == self.cwd or not self.is_idle():
            return
        self.cwd = path
        # пробел в начале — команда не попадает в историю оболочки
        self.write(b"\x15 cd -- " + shlex.quote(path).encode() + b"\r")

    # ---------- размер ----------
    def _set_size(self):
        cols = max(10, (self.width() - 8) // self.cw)
        rows = max(2, (self.height() - 4) // self.ch)
        if (cols, rows) != (self.cols, self.rows):
            self.cols, self.rows = cols, rows
            self.screen.resize(rows, cols)
        if self.fd is not None:
            try:
                fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, self.width(), self.height()))
            except OSError:
                pass

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._set_size()

    # ---------- рисование ----------
    def _color(self, name, default):
        if not name or name == "default":
            return default
        if name in ANSI:
            return QColor(ANSI[name])
        if len(name) == 6:
            try:
                return QColor("#" + name)
            except Exception:  # noqa: BLE001
                return default
        return default

    def _toggle_blink(self):
        self._blink = not self._blink
        if self.hasFocus():
            c = self.screen.cursor
            self.update(QRect(4 + c.x * self.cw, 2 + c.y * self.ch, self.cw, self.ch))

    def paintEvent(self, _e):
        p = QPainter(self)
        bg_def = QColor("#1e1e1e")
        fg_def = QColor("#e6e6e6")
        p.fillRect(self.rect(), bg_def)
        f = QFont(self.font())
        fb = QFont(f)
        fb.setBold(True)
        sel = self._norm_sel()
        for y in range(self.rows):
            line = self.screen.buffer[y]
            x = 0
            while x < self.cols:
                ch = line[x]
                fg = self._color(ch.fg, fg_def)
                bg = self._color(ch.bg, None)
                if ch.bold and ch.fg in ANSI and not ch.fg.startswith("bright"):
                    fg = QColor(ANSI.get("bright" + ch.fg, ANSI[ch.fg]))
                if ch.reverse:
                    fg, bg = (bg or bg_def), fg
                if sel and self._in_sel(sel, x, y):
                    fg, bg = QColor("#ffffff"), QColor(theme.accent)
                rx, ry = 4 + x * self.cw, 2 + y * self.ch
                if bg is not None:
                    p.fillRect(rx, ry, self.cw, self.ch, bg)
                if ch.data and ch.data != " ":
                    p.setFont(fb if ch.bold else f)
                    p.setPen(fg)
                    p.drawText(rx, ry + self.ascent, ch.data)
                    if ch.underscore:
                        p.drawLine(rx, ry + self.ch - 2, rx + self.cw, ry + self.ch - 2)
                x += 1
        c = self.screen.cursor
        if not c.hidden and self.history_at_bottom():
            r = QRect(4 + c.x * self.cw, 2 + c.y * self.ch, self.cw, self.ch)
            if self.hasFocus():
                if self._blink:
                    p.fillRect(r, QColor(theme.accent))
                    chd = self.screen.buffer[c.y][c.x].data
                    if chd.strip():
                        p.setPen(QColor("#ffffff"))
                        p.drawText(r.x(), r.y() + self.ascent, chd)
            else:
                p.setPen(QColor(theme.accent))
                p.drawRect(r.adjusted(0, 0, -1, -1))
        p.end()

    def history_at_bottom(self):
        h = getattr(self.screen, "history", None)
        return h is None or not h.bottom

    # ---------- выделение и буфер обмена ----------
    def _cell(self, pos):
        return (max(0, min(self.cols - 1, (pos.x() - 4) // self.cw)),
                max(0, min(self.rows - 1, (pos.y() - 2) // self.ch)))

    def _norm_sel(self):
        if not self.sel:
            return None
        a, b = self.sel
        if (a[1], a[0]) > (b[1], b[0]):
            a, b = b, a
        return a, b

    @staticmethod
    def _in_sel(sel, x, y):
        (x1, y1), (x2, y2) = sel
        if y < y1 or y > y2:
            return False
        if y1 == y2:
            return x1 <= x <= x2
        if y == y1:
            return x >= x1
        if y == y2:
            return x <= x2
        return True

    def selected_text(self):
        sel = self._norm_sel()
        if not sel:
            return ""
        (x1, y1), (x2, y2) = sel
        lines = []
        for y in range(y1, y2 + 1):
            row = "".join(self.screen.buffer[y][x].data for x in range(self.cols))
            a = x1 if y == y1 else 0
            b = x2 + 1 if y == y2 else self.cols
            lines.append(row[a:b].rstrip())
        return "\n".join(lines)

    def copy(self):
        t = self.selected_text()
        if t:
            QGuiApplication.clipboard().setText(t)

    def paste(self):
        t = QGuiApplication.clipboard().text()
        if t:
            self.write(b"\x1b[200~" + t.replace("\r\n", "\r").replace("\n", "\r").encode() + b"\x1b[201~")

    def mousePressEvent(self, e):
        self.setFocus()
        if e.button() == Qt.LeftButton:
            self._press = self._cell(e.position().toPoint())
            self.sel = None
            self.update()
        elif e.button() == Qt.MiddleButton:
            t = QGuiApplication.clipboard().text(QGuiApplication.clipboard().Mode.Selection)
            if t:
                self.write(t.encode())

    def mouseMoveEvent(self, e):
        if self._press is not None:
            self.sel = (self._press, self._cell(e.position().toPoint()))
            self.update()

    def mouseReleaseEvent(self, e):
        self._press = None
        t = self.selected_text()
        if t:
            QGuiApplication.clipboard().setText(t, QGuiApplication.clipboard().Mode.Selection)

    def contextMenuEvent(self, e):
        m = Menu(self)
        a = m.addAction(icons.svg_icon("copy"), tr('Копировать\tCtrl+Shift+C'), self.copy)
        a.setEnabled(bool(self.selected_text()))
        m.addAction(icons.svg_icon("paste"), tr('Вставить\tCtrl+Shift+V'), self.paste)
        m.addSeparator()
        m.addAction(tr('Очистить'), lambda: self.write(b"\x0c"))
        m.exec(e.globalPos())

    def wheelEvent(self, e):
        d = e.angleDelta().y()
        if not d:
            return
        if d > 0:
            self.screen.prev_page()
        else:
            self.screen.next_page()
        self.update()

    # ---------- клавиатура ----------
    def focusNextPrevChild(self, _next):
        return False          # Tab — оболочке (автодополнение), а не переход между кнопками

    def keyPressEvent(self, e):
        k, mods = e.key(), e.modifiers()
        ctrl = bool(mods & Qt.ControlModifier)
        shift = bool(mods & Qt.ShiftModifier)
        alt = bool(mods & Qt.AltModifier)
        if ctrl and shift and k == Qt.Key_C:
            self.copy()
            return
        if ctrl and shift and k == Qt.Key_V:
            self.paste()
            return
        if not self.history_at_bottom():
            while not self.history_at_bottom():
                self.screen.next_page()
        self.sel = None
        if k in ARROWS:
            app_mode = pyte.modes.DECCKM in self.screen.mode
            self.write((b"\x1bO" if app_mode else b"\x1b[") + ARROWS[k])
            return
        if k == Qt.Key_Tab and shift:
            self.write(b"\x1b[Z")
            return
        if k in KEYS:
            self.write((b"\x1b" if alt else b"") + KEYS[k])
            return
        if ctrl and Qt.Key_A <= k <= Qt.Key_Z:
            self.write(bytes([k - Qt.Key_A + 1]))
            return
        if ctrl and k in (Qt.Key_BracketLeft, Qt.Key_Backslash, Qt.Key_BracketRight):
            self.write(bytes([{Qt.Key_BracketLeft: 27, Qt.Key_Backslash: 28, Qt.Key_BracketRight: 29}[k]]))
            return
        t = e.text()
        if t:
            self.write((b"\x1b" if alt else b"") + t.encode())

    def inputMethodEvent(self, e):
        if e.commitString():
            self.write(e.commitString().encode())


class TerminalPanel(QFrame):
    """Панель внизу окна: заголовок с папкой, кнопки «внешний терминал» и «закрыть»."""
    closed = Signal()

    def __init__(self, cwd, open_external, parent=None):
        super().__init__(parent)
        self.setObjectName("TerminalPanel")
        self.open_external = open_external
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QFrame()
        head.setObjectName("TerminalHead")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(10, 2, 4, 2)
        ic = QLabel()
        ic.setPixmap(icons.svg_icon("terminal").pixmap(14, 14))
        hl.addWidget(ic)
        self.title = QLabel(tr('Терминал'))
        self.title.setObjectName("Muted")
        hl.addWidget(self.title, 1)
        ext = QToolButton()
        ext.setIcon(icons.svg_icon("open"))
        ext.setToolTip(tr('Открыть во внешнем терминале'))
        ext.clicked.connect(lambda: self.open_external(self.view.cwd))
        hl.addWidget(ext)
        close = QToolButton()
        close.setIcon(icons.svg_icon("close"))
        close.setToolTip(tr('Закрыть терминал (F4)'))
        close.clicked.connect(self.closed.emit)
        hl.addWidget(close)
        lay.addWidget(head)
        self.view = TerminalView(cwd, self)
        self.view.exited.connect(self._restart)
        lay.addWidget(self.view, 1)
        self._update_title(cwd)

    def _update_title(self, path):
        from .utils import display_name
        self.title.setText(tr('Терминал') + " — " + display_name(path))

    def follow(self, path):
        if path and os.path.isdir(path):
            self.view.cd(path)
            self._update_title(self.view.cwd)

    def _restart(self):
        """Оболочку закрыли (exit) — панель прячем, при следующем F4 запустится новая."""
        self.closed.emit()

    def stop(self):
        self.view.stop()


def _utf8_locale_ok(env):
    """Есть ли в системе локаль с UTF-8, указанная в окружении (LC_ALL / LC_CTYPE / LANG)."""
    import locale
    name = env.get("LC_ALL") or env.get("LC_CTYPE") or env.get("LANG") or ""
    if "utf" not in name.lower().replace("-", ""):
        return False
    cur = locale.setlocale(locale.LC_CTYPE)
    try:
        locale.setlocale(locale.LC_CTYPE, name)
        return True
    except locale.Error:
        return False
    finally:
        try:
            locale.setlocale(locale.LC_CTYPE, cur)
        except locale.Error:
            pass
