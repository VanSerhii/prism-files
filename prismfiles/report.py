# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""«Сообщить о проблеме»: отчёт только с техническими сведениями.

Что входит в отчёт: версии программы, Python, Qt и системы; окружение рабочего стола;
настройки оформления; какие системные утилиты установлены; последние ошибки из журнала.
Что НЕ входит: файлы и их содержимое, имена файлов и папок, имя пользователя, пароли,
учётные записи, адреса серверов и компьютеров, IP- и e-mail-адреса.
Перед отправкой пользователь видит отчёт целиком; сам он никуда не отправляется —
в браузере открывается новая заявка (issue) в проекте на GitHub, и публикует её сам пользователь.
Заявки на GitHub видны всем — об этом окно предупреждает.
"""
import getpass
import os
import platform
import re
import shutil
import socket
import subprocess
import time

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QPlainTextEdit, QTextEdit)

from . import __version__
from .i18n import tr, LANG
from .csd import CsdDialog

REPO = "VanSerhii/prism-files"
ISSUES_URL = f"https://github.com/{REPO}/issues"
MAX_URL_BODY = 6000      # длиннее браузер или GitHub может не принять — тогда отчёт вставляется из буфера
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "prism-files")
LOG_PATH = os.path.join(CACHE, "prism-files.log")
UPDATE_LOG = os.path.join(CACHE, "update.log")
REPORT_FILE = os.path.join(CACHE, "problem-report.txt")

# настройки, которые можно показать: только оформление и режимы, без путей и закладок
SAFE_CFG_KEYS = ("theme", "accent", "skin", "language", "platform", "titlebar", "window_opacity", "menu_opacity",
                 "view_mode", "dual", "preview", "sidebar", "show_hidden", "thumbnails", "icon_size",
                 "restore_tabs", "confirm_trash", "check_updates", "folder_color")
TOOLS = (("rclone", ["rclone", "version"]), ("udisksctl", None), ("gio", None),
         ("smbclient", ["smbclient", "--version"]), ("avahi-browse", None), ("ntfs-3g", None),
         ("secret-tool", None), ("ffmpegthumbnailer", None), ("pdftoppm", None), ("xdg-terminal-exec", None),
         ("x-terminal-emulator", None), ("fusermount3", None))


# ----------------------------------------------------------------- обезличивание
def _private_words():
    words = set()
    try:
        words.add(getpass.getuser())
    except Exception:
        pass
    for v in (os.environ.get("USER"), os.environ.get("LOGNAME")):
        if v:
            words.add(v)
    try:
        h = socket.gethostname()
        if h:
            words.add(h)
            words.add(h.split(".")[0])
    except Exception:
        pass
    return {w for w in words if w and len(w) >= 2}


_HOME = os.path.expanduser("~")
_APP_DIRS = ("/.local/share/prism-files/app", "/.local/share/prism-files/venv")


_PRIVATE_ROOTS = r"(?:/home/|/media/|/mnt/|/run/media/|/srv/|/run/user/|/tmp/\.mount|~/)"


def _hide_paths(line):
    """Путь пользователя скрываем целиком: в кавычках — до закрывающей кавычки,
    без кавычек — до конца строки (в именах бывают пробелы, по ним резать нельзя)."""
    line = re.sub(r"(['\"])" + _PRIVATE_ROOTS + r".*?\1", lambda m: m.group(1) + "<…>" + m.group(1), line)
    m = re.search(r"(?<![\w.])" + _PRIVATE_ROOTS, line)
    if m:
        line = line[:m.start()] + "<…>"
    return line


def _hide_ipv6(line):
    def repl(m):
        t = m.group(0)
        return "<ip>" if ("::" in t or re.search(r"[a-fA-F]", t)) and t.count(":") >= 2 else t
    return re.sub(r"(?<![\w:])[0-9a-fA-F]{0,4}(?::[0-9a-fA-F]{0,4}){2,7}(?![\w:])", repl, line)


def sanitize(text):
    """Убирает из текста всё личное: пути к файлам пользователя, имена файлов, имя пользователя
    и компьютера, адреса почты, IP-адреса, адреса серверов и сетевых папок."""
    if not text:
        return ""
    words = sorted(_private_words(), key=len, reverse=True)   # сначала длинные: имя компьютера целиком
    out = []
    for line in text.splitlines():
        # строки журнала о действиях пользователя (что перетаскивал, где открыл терминал) не берём вовсе
        if re.match(r"\s*(drag|terminal:)", line):
            continue
        # путь к самой программе оставляем (он нужен, чтобы найти ошибку), но без имени пользователя
        for d in _APP_DIRS:
            line = line.replace(_HOME + d, "<app>" + d.replace("/.local/share/prism-files", ""))
        line = line.replace(_HOME, "~")
        line = _hide_paths(line)
        line = re.sub(r"\b[a-z][a-z0-9+.-]*://\S+",
                      lambda m: m.group(0) if "github.com" in m.group(0) else m.group(0).split("://")[0] + "://<…>",
                      line)
        line = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "<e-mail>", line)
        line = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "<ip>", line)
        line = _hide_ipv6(line)
        line = re.sub(r"//(?!github\.com|<)[A-Za-z0-9._-]+(/\S*)?", "//<host>/<…>", line)
        for w in words:
            line = re.sub(r"(?<![\w])" + re.escape(w) + r"(?![\w])", "<user>", line)
        out.append(line)
    return "\n".join(out)


# ----------------------------------------------------------------- сбор сведений
def _run(cmd, timeout=3):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (r.stdout or r.stderr).strip()
    except Exception:
        return ""


def _os_name():
    try:
        with open("/etc/os-release", encoding="utf-8") as f:
            for line in f:
                if line.startswith("PRETTY_NAME="):
                    return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return platform.system()


def _log_errors(path, max_lines=120):
    """Только ошибки и предупреждения из журнала, последние."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()[-2000:]
    except OSError:
        return ""
    keep, in_tb = [], False
    for ln in lines:
        starts_tb = ln.startswith("Traceback") or ln.startswith("Timeout (") or ln.startswith("Thread 0x")
        if starts_tb:
            in_tb = True
        if in_tb or starts_tb or ln.startswith(("--- start", "Qt:", "startup:", "slow:")) or "Error" in ln or "error" in ln:
            keep.append(ln)
        if in_tb and not (ln.startswith(" ") or starts_tb or ln.startswith("Thread") or ln.startswith("  ")):
            in_tb = False
    return sanitize("\n".join(keep[-max_lines:]))


def collect(cfg=None):
    from PySide6 import __version__ as pyside_version
    from PySide6.QtCore import qVersion
    lines = [f"Prism Files {__version__} — problem report",
             f"Created: {time.strftime('%Y-%m-%d %H:%M')} (UTC{time.strftime('%z')})", ""]
    lines.append("== System ==")
    lines.append(f"OS: {_os_name()}")
    lines.append(f"Kernel: {platform.release()} · {platform.machine()}")
    lines.append(f"Desktop: {os.environ.get('XDG_CURRENT_DESKTOP', '?')} · session: "
                 f"{os.environ.get('XDG_SESSION_TYPE', '?')} · Qt platform: {QGuiApplication.platformName()}")
    lines.append(f"Python {platform.python_version()} · PySide6 {pyside_version} · Qt {qVersion()}")
    lines.append(f"Interface language: {LANG} · system locale: {os.environ.get('LANG', '?')}")
    try:
        scr = QGuiApplication.screens()
        lines.append("Screens: " + ", ".join(f"{s.size().width()}x{s.size().height()}@{s.devicePixelRatio():g}"
                                             for s in scr))
    except Exception:
        pass
    lines.append("")
    lines.append("== Settings (appearance and modes only) ==")
    for k in SAFE_CFG_KEYS:
        if cfg and k in cfg:
            lines.append(f"{k}: {cfg[k]}")
    lines.append("")
    lines.append("== Installed tools ==")
    for name, ver_cmd in TOOLS:
        path = shutil.which(name)
        if not path:
            lines.append(f"{name}: no")
            continue
        ver = ""
        if ver_cmd:
            out = _run(ver_cmd)
            ver = out.splitlines()[0] if out else ""
        real = os.path.basename(os.path.realpath(path))
        lines.append(f"{name}: yes" + (f" → {real}" if real != name else "") + (f" ({ver})" if ver else ""))
    try:
        from .netmounts import load_places, LOCAL_RCLONE
        kinds = {}
        for p in load_places():
            kinds[p.get("service", "?")] = kinds.get(p.get("service", "?"), 0) + 1
        lines.append("Cloud connections by type: " + (", ".join(f"{k}×{v}" for k, v in kinds.items()) or "none"))
        lines.append(f"Own rclone copy: {'yes' if os.path.exists(LOCAL_RCLONE) else 'no'}")
    except Exception:
        pass
    lines.append("")
    lines.append("== Recent errors from the log ==")
    lines.append(_log_errors(LOG_PATH) or "(none)")
    if os.path.exists(UPDATE_LOG):
        lines.append("")
        lines.append("== Last update log ==")
        try:
            with open(UPDATE_LOG, encoding="utf-8", errors="replace") as f:
                lines.append(sanitize("\n".join(f.read().splitlines()[-25:])))
        except OSError:
            pass
    return sanitize("\n".join(lines))


# ----------------------------------------------------------------- окно
class ReportDialog(CsdDialog):
    def __init__(self, parent=None, cfg=None):
        super().__init__(parent)
        self.setWindowTitle(tr('Сообщить о проблеме'))
        self.resize(700, 680)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 16, 22, 16)
        lay.setSpacing(10)
        title = QLabel(tr('Помогите сделать Prism Files лучше'))
        title.setStyleSheet("font-size: 18px; font-weight: 400;")
        lay.addWidget(title)
        info = QLabel(tr(
            '<p>Если программа работает неправильно, отправьте автору отчёт о неполадке. '
            'В нём <b>только технические сведения</b>, которые помогают найти ошибку:</p>'
            '<ul><li>версии программы, Python, Qt и системы, тип рабочего стола;</li>'
            '<li>настройки оформления (тема, язык, режимы просмотра);</li>'
            '<li>какие системные утилиты установлены;</li>'
            '<li>последние сообщения об ошибках программы.</li></ul>'
            '<p><b>В отчёт не попадает:</b> ваши файлы и их содержимое, имена файлов и папок, '
            'имя пользователя и компьютера, пароли, учётные записи, адреса сайтов, серверов и сетевых папок, '
            'IP- и e-mail-адреса — всё это программа заменяет на &lt;…&gt;.</p>'
            '<p><b>Ничего не отправляется само.</b> Ниже показан весь отчёт — его можно прочитать и '
            'изменить. Кнопка «Открыть на GitHub» откроет в браузере новую заявку в проекте Prism Files, '
            'а опубликуете её вы сами. <b>Заявки на GitHub видны всем</b>, для отправки нужен '
            'бесплатный аккаунт GitHub.</p>'))
        info.setWordWrap(True)
        info.setTextFormat(Qt.RichText)
        lay.addWidget(info)
        lay.addWidget(QLabel(tr('Что случилось? (необязательно, пишите только то, чем готовы поделиться)')))
        self.desc = QTextEdit()
        self.desc.setAcceptRichText(False)
        self.desc.setFixedHeight(70)
        self.desc.setPlaceholderText(tr('Например: при копировании папки на флешку окно перестало отвечать'))
        lay.addWidget(self.desc)
        lay.addWidget(QLabel(tr('Отчёт, который будет отправлен:')))
        self.text = QPlainTextEdit()
        self.text.setPlainText(collect(cfg))
        f = self.text.font()
        f.setFamily("monospace")
        self.text.setFont(f)
        lay.addWidget(self.text, 1)
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        row = QHBoxLayout()
        save = QPushButton(tr('Сохранить в файл'))
        save.clicked.connect(self._save)
        copy = QPushButton(tr('Скопировать'))
        copy.clicked.connect(self._copy)
        row.addWidget(save)
        row.addWidget(copy)
        row.addStretch()
        cancel = QPushButton(tr('Отмена'))
        cancel.clicked.connect(self.reject)
        send = QPushButton(tr('Открыть на GitHub'))
        send.setObjectName("Primary")
        send.clicked.connect(self._send)
        row.addWidget(cancel)
        row.addWidget(send)
        lay.addLayout(row)

    def _full_text(self):
        desc = self.desc.toPlainText().strip()
        body = self.text.toPlainText().strip()
        return (f"== Description ==\n{desc}\n\n" if desc else "") + body

    def _save(self):
        os.makedirs(CACHE, exist_ok=True)
        with open(REPORT_FILE, "w", encoding="utf-8") as f:
            f.write(self._full_text() + "\n")
        self.status.setText(tr('Отчёт сохранён: {0}').format(REPORT_FILE.replace(_HOME, "~")))
        return REPORT_FILE

    def _copy(self):
        QGuiApplication.clipboard().setText(self._full_text())
        self.status.setText(tr('Отчёт скопирован — его можно вставить в письмо (Ctrl+V).'))

    def _send(self):
        """Новая заявка на GitHub с готовым заголовком и отчётом."""
        from PySide6.QtCore import QUrlQuery
        text = self._full_text()
        self._save()
        QGuiApplication.clipboard().setText(text)
        desc = self.desc.toPlainText().strip()
        first = desc.splitlines()[0][:80] if desc else "problem report"
        title = f"Prism Files {__version__}: {first}"
        body = "```\n" + text + "\n```"
        long_report = len(QUrl.toPercentEncoding(body)) > MAX_URL_BODY
        if long_report:
            body = tr('Отчёт слишком длинный для ссылки — он уже скопирован программой. '
                      'Удалите этот текст и нажмите Ctrl+V.')
        url = QUrl(ISSUES_URL + "/new")
        q = QUrlQuery()
        q.addQueryItem("title", title)
        q.addQueryItem("body", body)
        q.addQueryItem("labels", "bug")
        url.setQuery(q)
        if QDesktopServices.openUrl(url):
            self.status.setText(tr('Заявка открыта в браузере. Проверьте текст и нажмите «Create» '
                                   '(«Создать»).') + (" " + tr('Отчёт вставьте из буфера: Ctrl+V.') if long_report else ""))
        else:
            self.status.setText(tr('Браузер не открылся. Отчёт скопирован и сохранён в файл — '
                                   'создайте заявку вручную: {0}').format(ISSUES_URL))


def show_report(parent=None):
    dlg = ReportDialog(parent, getattr(parent, "cfg", None))
    dlg.exec()
