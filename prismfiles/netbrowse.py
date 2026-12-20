# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""«Сеть»: поиск компьютеров и NAS в локальной сети (как в Windows и macOS) и подключение к их папкам.
Обнаружение: GVFS (network:///, там же WS-Discovery для Windows) и Avahi/Bonjour (Synology, QNAP, macOS).
Подключение: gio mount (SMB, SFTP, FTP, WebDAV, AFP, NFS) — те же механизмы, что у Nautilus и Nemo."""
import os
import re
import shutil
import subprocess
import urllib.parse

from PySide6.QtCore import Qt, Signal, QThread, QObject, QProcess, QSize, QByteArray, QRectF
from PySide6.QtGui import QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QScrollArea, QFrame, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
                               QPushButton, QLineEdit, QFormLayout, QCheckBox)

from . import icons
from .theme import theme
from .i18n import tr

SERVICE_TYPES = {
    "_smb._tcp": "smb", "_sftp-ssh._tcp": "sftp", "_webdav._tcp": "dav", "_webdavs._tcp": "davs",
    "_afpovertcp._tcp": "afp", "_nfs._tcp": "nfs", "_ftp._tcp": "ftp",
}
SCHEME_NAMES = {"smb": "SMB", "sftp": "SFTP", "dav": "WebDAV", "davs": "WebDAV", "afp": "AFP", "nfs": "NFS",
                "ftp": "FTP"}

_HOST_SVG = {
    "nas": """<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4b5563"/>
<stop offset="1" stop-color="#1f2937"/></linearGradient></defs>
<rect x="14" y="6" width="36" height="52" rx="6" fill="url(#g)"/>
<rect x="19" y="12" width="26" height="8" rx="2" fill="#9ca3af"/><rect x="19" y="23" width="26" height="8" rx="2" fill="#9ca3af"/>
<rect x="19" y="34" width="26" height="8" rx="2" fill="#9ca3af"/>
<circle cx="22" cy="50" r="2" fill="#4ade80"/><circle cx="28" cy="50" r="2" fill="{accent}"/>""",
    "pc": """<rect x="6" y="10" width="52" height="34" rx="4" fill="#334155"/>
<rect x="10" y="14" width="44" height="26" rx="2" fill="{accent}"/>
<rect x="26" y="44" width="12" height="7" fill="#64748b"/><rect x="18" y="51" width="28" height="4" rx="2" fill="#475569"/>""",
    "share": """<path d="M6 18a5 5 0 0 1 5-5h13l5 5h24a5 5 0 0 1 5 5v24a5 5 0 0 1-5 5H11a5 5 0 0 1-5-5z" fill="{accent}"/>
<circle cx="44" cy="44" r="10" fill="#ffffff"/><path d="M38 44h12M44 38v12" stroke="{accent}" stroke-width="3" stroke-linecap="round"/>""",
}


def host_icon(kind, size=56):
    body = _HOST_SVG[kind].replace("{accent}", theme.accent)
    r = QSvgRenderer(QByteArray(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">{body}</svg>'.encode()))
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p, QRectF(0, 0, size * 2, size * 2))
    p.end()
    pm.setDevicePixelRatio(2)
    return pm


def pretty_name(name):
    """«My_Nas.local» → «My Nas»: без домена .local и подчёркиваний."""
    n = re.sub(r"\.local\.?$", "", name.strip(), flags=re.I)
    n = n.replace("_", " ").replace("\\032", " ").strip()
    return n or name


_C_ENV = dict(os.environ, LC_ALL="C", LANG="C", LANGUAGE="C")  # сообщения gio — на английском, их разбираем


def _run(cmd, timeout=8, input_text=None):
    if not shutil.which(cmd[0]):
        return ""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=_C_ENV,
                              input=input_text).stdout
    except Exception:
        return ""


def find_gvfs_path(uri):
    """Путь уже подключённого места в /run/user/UID/gvfs (без учёта регистра имени сервера)."""
    u = urllib.parse.urlparse(uri)
    host = (u.hostname or "").lower().rstrip(".")
    parts = [urllib.parse.unquote(p) for p in u.path.split("/") if p]
    base = f"/run/user/{os.getuid()}/gvfs"
    try:
        entries = os.listdir(base)
    except OSError:
        return None
    for e in entries:
        kind, _, rest = e.partition(":")
        params = {k.lower(): urllib.parse.unquote(v) for k, v in
                  (kv.split("=", 1) for kv in rest.split(",") if "=" in kv)}
        srv = (params.get("server") or params.get("host") or "").lower().rstrip(".")
        if srv != host and srv.split(".")[0] != host.split(".")[0]:
            continue
        if u.scheme == "smb" and kind == "smb-share":
            if parts and params.get("share", "").lower() == parts[0].lower():
                return os.path.join(base, e, *parts[1:])
        elif kind == u.scheme or (u.scheme in ("dav", "davs") and kind in ("dav", "davs")):
            return os.path.join(base, e, *parts)
    return None


# ---------- пароли: в памяти на время работы и (по желанию) в связке ключей системы ----------
_creds = {}


def _secret_attrs(host):
    return ["application", "prism-files", "server", host.lower()]


def load_credentials(host):
    c = _creds.get(host.lower())
    if c:
        return c
    if shutil.which("secret-tool"):
        out = _run(["secret-tool", "lookup"] + _secret_attrs(host), timeout=5)
        if out:
            try:
                user, dom, pwd = out.rstrip("\n").split("\n", 2)
                _creds[host.lower()] = (user, pwd, dom)
                return _creds[host.lower()]
            except ValueError:
                pass
    return None


def save_credentials(host, user, pwd, dom, persist):
    _creds[host.lower()] = (user, pwd, dom)
    if persist and shutil.which("secret-tool"):
        _run(["secret-tool", "store", "--label", f"Prism Files: {host}"] + _secret_attrs(host),
             timeout=5, input_text=f"{user}\n{dom}\n{pwd}")


class Discovery(QThread):
    """Ищет устройства в сети. found(list[dict(name, host, ip, services{scheme:port}, kind)])"""
    found = Signal(list)

    def run(self):
        hosts = {}

        def add(name, host, scheme, ip="", port=None):
            key = (host or name).lower().rstrip(".")
            h = hosts.setdefault(key, {"name": name, "host": host or name, "ip": ip, "services": {}})
            if ip and not h["ip"]:
                h["ip"] = ip
            if scheme:
                h["services"].setdefault(scheme, port)

        # 1) GVFS: то же, что «Другие места → Сети» в Nautilus (DNS-SD, SMB, WS-Discovery)
        out = _run(["gio", "list", "-l", "-a", "standard::display-name,standard::target-uri", "network:///"])
        for line in out.splitlines():
            # атрибуты идут через пробел: «standard::display-name=My_Nas standard::target-uri=smb://…»
            name = re.search(r"standard::display-name=(.*?)(?=\s+[\w-]+::[\w-]+=|\t|$)", line)
            uri = re.search(r"standard::target-uri=(\S+)", line)
            if not uri:
                continue
            u = urllib.parse.urlparse(uri.group(1))
            if u.scheme in ("smb", "sftp", "ftp", "dav", "davs", "afp", "nfs") and u.hostname:
                host = u.netloc.split("@")[-1].split(":")[0] or u.hostname   # сохраняем регистр
                add(name.group(1).strip() if name else host, host, u.scheme, port=u.port)
        # 2) Avahi/Bonjour: NAS (Synology, QNAP, TrueNAS), macOS, Linux-серверы
        for svc, scheme in SERVICE_TYPES.items():
            out = _run(["avahi-browse", "-rtpk", svc], timeout=6)
            for line in out.splitlines():
                parts = line.split(";")
                if len(parts) < 9 or parts[0] != "=" or parts[2] != "IPv4":
                    continue
                name = parts[3].replace("\\032", " ")
                add(name, parts[6].rstrip("."), scheme, ip=parts[7], port=int(parts[8] or 0) or None)
        res = []
        for h in hosts.values():
            h["name"] = pretty_name(h["name"])
            n = (h["name"] + " " + h["host"]).lower()
            h["kind"] = "nas" if any(k in n for k in ("nas", "synology", "diskstation", "qnap", "truenas",
                                                    "openmediavault", "omv", "keenetic", "router")) else "pc"
            res.append(h)
        res.sort(key=lambda h: h["name"].lower())
        self.found.emit(res)


class ShareLister(QThread):
    """Список общих папок SMB на компьютере. found(list[str], ошибка)"""
    found = Signal(list, str)

    def __init__(self, host, parent=None):
        super().__init__(parent)
        self.host = host

    def run(self):
        shares = []
        out = _run(["gio", "list", f"smb://{self.host}/"], timeout=10)
        for line in out.splitlines():
            name = line.strip()
            if name and not name.endswith("$"):
                shares.append(name)
        if not shares:
            out = _run(["smbclient", "-g", "-N", "-L", f"//{self.host}"], timeout=10)
            for line in out.splitlines():
                parts = line.split("|")
                if len(parts) >= 2 and parts[0] == "Disk" and not parts[1].endswith("$"):
                    shares.append(parts[1])
        self.found.emit(sorted(set(shares), key=str.lower), "")


def local_path_for(uri):
    p = find_gvfs_path(uri)
    if p and os.path.isdir(p):
        return p
    out = _run(["gio", "info", uri], timeout=8)
    m = re.search(r"^local path:\s*(.+)$", out, re.M)
    return m.group(1).strip() if m else None


class GioMount(QObject):
    """gio mount с паролем (передаётся через stdin, в командную строку не попадает)."""
    finished = Signal(bool, str, str)   # ok, путь, ошибка

    def __init__(self, uri, user="", password="", domain="", anonymous=False, parent=None):
        super().__init__(parent)
        self.uri, self.user, self.password, self.domain, self.anonymous = uri, user, password, domain, anonymous
        self.proc = QProcess(self)
        from PySide6.QtCore import QProcessEnvironment
        env = QProcessEnvironment.systemEnvironment()
        for k in ("LC_ALL", "LANG", "LANGUAGE"):
            env.insert(k, "C")
        self.proc.setProcessEnvironment(env)
        self.proc.finished.connect(self._done)

    def start(self):
        args = ["mount"]
        if self.anonymous:
            args.append("-a")
        args.append(self.uri)
        self.proc.start("gio", args)
        if not self.anonymous:
            # порядок вопросов gio: пользователь, домен (для SMB), пароль
            lines = [self.user]
            if self.uri.startswith("smb:"):
                lines.append(self.domain or "WORKGROUP")
            lines.append(self.password)
            self.proc.write(("\n".join(lines) + "\n").encode())
        self.proc.closeWriteChannel()

    def _done(self, code, _st):
        err = bytes(self.proc.readAllStandardError()).decode(errors="ignore").strip()
        already = "already mounted" in err.lower()
        if code != 0 and not already:
            self.finished.emit(False, "", err or "gio mount")
            return
        self.finished.emit(True, local_path_for(self.uri) or "", "")


def credentials_dialog(parent, uri):
    """Окно входа. Возвращает GioMount (ещё не запущен) или None."""
    from .csd import CsdDialog
    dlg = CsdDialog(parent)
    dlg.setWindowTitle(tr('Вход на сервер'))
    dlg.setMinimumWidth(420)
    lay = QVBoxLayout(dlg)
    lay.setContentsMargins(22, 16, 22, 16)
    lab = QLabel(uri)
    lab.setObjectName("Muted")
    lay.addWidget(lab)
    form = QFormLayout()
    user = QLineEdit(os.environ.get("USER", ""))
    pwd = QLineEdit()
    pwd.setEchoMode(QLineEdit.Password)
    dom = QLineEdit("WORKGROUP")
    form.addRow(tr('Пользователь') + ":", user)
    form.addRow(tr('Пароль') + ":", pwd)
    if uri.startswith("smb:"):
        form.addRow(tr('Домен') + ":", dom)
    lay.addLayout(form)
    show = QCheckBox(tr('Показать пароль'))
    show.toggled.connect(lambda on: pwd.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
    lay.addWidget(show)
    remember = QCheckBox(tr('Запомнить пароль'))
    remember.setChecked(True)
    lay.addWidget(remember)
    anon = QCheckBox(tr('Гостевой вход (без пароля)'))
    anon.toggled.connect(lambda on: (user.setEnabled(not on), pwd.setEnabled(not on), dom.setEnabled(not on)))
    lay.addWidget(anon)
    row = QHBoxLayout()
    row.addStretch()
    c = QPushButton(tr('Отмена'))
    c.clicked.connect(dlg.reject)
    o = QPushButton(tr('Подключить'))
    o.setObjectName("Primary")
    o.setDefault(True)
    o.clicked.connect(dlg.accept)
    row.addWidget(c)
    row.addWidget(o)
    lay.addLayout(row)
    pwd.setFocus()
    if dlg.exec():
        host = urllib.parse.urlparse(uri).hostname or ""
        u_, p_, d_ = user.text().strip(), pwd.text(), dom.text().strip()
        job = GioMount(uri, u_, p_, d_, anon.isChecked(), parent)
        if not anon.isChecked():
            job.finished.connect(lambda ok, _p, _e: ok and save_credentials(host, u_, p_, d_, remember.isChecked()))
        return job
    return None


def ensure_mounted(parent, uri, on_ok, on_fail=None):
    """Подключить сетевую папку (сохранённый пароль → гость → окно входа) и вызвать on_ok(путь)."""
    existing = find_gvfs_path(uri)
    if existing and os.path.isdir(existing):
        on_ok(existing)
        return
    host = urllib.parse.urlparse(uri).hostname or ""
    saved = load_credentials(host)
    first = GioMount(uri, *saved, False, parent) if saved else GioMount(uri, anonymous=True, parent=parent)
    holder = {"jobs": [first]}

    def second_try(ok, path, err):
        if ok and path:
            on_ok(path)
            return
        _creds.pop(host.lower(), None)
        job = credentials_dialog(parent, uri)
        if job is None:
            if on_fail:
                on_fail(err)
            return
        holder["jobs"].append(job)

        def final(ok2, path2, err2):
            if ok2 and path2:
                on_ok(path2)
            elif on_fail:
                on_fail(err2)
        job.finished.connect(final)
        job.start()
    first.finished.connect(second_try)
    parent._ensure_jobs = holder  # держим ссылки на процессы
    first.start()


class Tile(QFrame):
    clicked = Signal()
    ejectClicked = Signal()
    menuRequested = Signal(object)

    def __init__(self, pixmap, title, subtitle="", parent=None, eject=False):
        super().__init__(parent)
        self.setObjectName("DriveCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(84)
        self.setMinimumWidth(260)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(14)
        ic = QLabel()
        ic.setPixmap(pixmap)
        lay.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("DriveName")
        col.addWidget(t)
        if subtitle:
            s = QLabel(subtitle)
            s.setObjectName("Muted")
            col.addWidget(s)
        lay.addLayout(col, 1)
        if eject:
            from PySide6.QtWidgets import QToolButton
            b = QToolButton()
            b.setIcon(icons.svg_icon("eject", size=18))
            b.setFixedSize(30, 30)
            b.setToolTip(tr('Отключить'))
            b.clicked.connect(self.ejectClicked)
            lay.addWidget(b)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)

    def contextMenuEvent(self, e):
        self.menuRequested.emit(e.globalPos())


class NetworkPage(QScrollArea):
    openRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.hosts = None
        self.host = None
        self.shares = None
        self.disc = None
        self.lister = None
        self.status = ""

    # ---------- поиск ----------
    def start(self, force=False):
        self.host = None
        if self.hosts is None or force:
            self.hosts = None
            self.status = tr('Поиск устройств в локальной сети…')
            if self.disc is not None and self.disc.isRunning():
                from .pages import _keep_alive
                _keep_alive(self.disc)
            self.disc = Discovery()
            self.disc.found.connect(self._found)
            self.disc.start()
        self.render()

    def _found(self, hosts):
        self.hosts = hosts
        self.status = "" if hosts else tr('Устройства не найдены. Убедитесь, что компьютер и NAS в одной сети, '
                                          'а на NAS включены SMB и Bonjour/mDNS. Можно подключиться по адресу.')
        if self.host is None:
            self.render()

    # ---------- отрисовка ----------
    def _columns(self):
        return max(1, (self.viewport().width() - 56) // 300)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if getattr(self, "_cols", 0) != self._columns() and self.widget() is not None:
            self.render()

    def _page(self, title_text, back=False):
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(14)
        top = QHBoxLayout()
        if back:
            b = QPushButton(tr('Назад (Alt+←)').split(" (")[0])
            b.setIcon(icons.svg_icon("back"))
            b.clicked.connect(self._back)
            top.addWidget(b)
        t = QLabel(title_text)
        t.setObjectName("PageTitle")
        top.addWidget(t, 1)
        conn = QPushButton(tr('Подключиться к серверу…'))
        conn.setIcon(icons.svg_icon("plus"))
        conn.clicked.connect(lambda: self.connect_dialog())
        top.addWidget(conn)
        if not back:
            r = QPushButton(tr('Обновить (F5)').split(" (")[0])
            r.setIcon(icons.svg_icon("refresh"))
            r.clicked.connect(lambda: self.start(force=True))
            top.addWidget(r)
        lay.addLayout(top)
        return inner, lay

    def _grid(self, lay, tiles):
        cols = self._columns()
        self._cols = cols
        g = QGridLayout()
        g.setSpacing(12)
        for i, t in enumerate(tiles):
            g.addWidget(t, i // cols, i % cols)
        for c in range(cols):
            g.setColumnStretch(c, 1)
        lay.addLayout(g)

    def render(self):
        if self.host is not None:
            return self._render_host()
        inner, lay = self._page(tr('Сеть'))
        sec = QLabel(tr('КОМПЬЮТЕРЫ И NAS В ЛОКАЛЬНОЙ СЕТИ'))
        sec.setObjectName("SectionTitle")
        lay.addWidget(sec)
        if self.status:
            s = QLabel(self.status)
            s.setObjectName("Muted")
            s.setWordWrap(True)
            lay.addWidget(s)
        tiles = []
        for h in self.hosts or []:
            sub = " · ".join(sorted({SCHEME_NAMES.get(s, s.upper()) for s in h["services"]}))
            if h.get("ip"):
                sub += f" · {h['ip']}"
            t = Tile(host_icon(h["kind"]), h["name"], sub)
            t.setToolTip(h["host"])
            t.clicked.connect(lambda h=h: self.open_host(h))
            tiles.append(t)
        self._grid(lay, tiles)
        # уже подключённые сетевые места
        from . import netmounts
        mounted = netmounts.gvfs_mounts()
        if mounted:
            sec2 = QLabel(tr('ПОДКЛЮЧЕНО'))
            sec2.setObjectName("SectionTitle")
            lay.addSpacing(6)
            lay.addWidget(sec2)
            tiles = []
            for m in mounted:
                if m["kind"] == "smb-server":
                    continue
                t = Tile(host_icon("share", 48), m["share"] or m["label"],
                         f"{pretty_name(m['host'])} · {m['kind'].split('-')[0].upper()}", eject=True)
                t.clicked.connect(lambda p=m["path"]: self.openRequested.emit(p))
                t.ejectClicked.connect(lambda m=m: self._unmount_entry(m))
                t.menuRequested.connect(lambda pos, m=m: self._share_menu(pos, m.get("uri") or m["path"], m))
                tiles.append(t)
            self._grid(lay, tiles)
        lay.addStretch()
        self.setWidget(inner)
        inner.setAutoFillBackground(False)

    def _share_menu(self, pos, uri, entry):
        from .theme import Menu
        win = self.window()
        m = Menu(self)
        m.addAction(icons.svg_icon("open"), tr('Открыть'), lambda: self.connect_uri(uri))
        if hasattr(win, "active_pane"):
            m.addAction(icons.svg_icon("plus"), tr('Открыть в новой вкладке'),
                        lambda: ensure_mounted(self, uri, lambda p: win.active_pane.add_tab(p)))
        if hasattr(win, "sidebar"):
            path = entry["path"] if entry else None
            if path and path in win.sidebar.bookmarks:
                m.addAction(icons.svg_icon("star"), tr('Убрать из быстрого доступа'),
                            lambda: win.sidebar.remove_bookmark(path))
            else:
                m.addAction(icons.svg_icon("star"), tr('Закрепить в быстром доступе'),
                            lambda: ensure_mounted(self, uri, lambda p: (win.sidebar.add_bookmarks([p]),
                                                                          self._pinned_toast(p))))
        if entry:
            m.addSeparator()
            m.addAction(icons.svg_icon("eject"), tr('Отключить'), lambda: self._unmount_entry(entry))
        m.exec(pos)

    def _pinned_toast(self, path):
        win = self.window()
        if hasattr(win, "toast"):
            from .utils import display_name
            win.toast(tr('«{0}» закреплена в быстром доступе').format(display_name(path)))
        self.render()

    def _unmount_entry(self, entry):
        win = self.window()
        if hasattr(win, "unmount_gvfs_entry"):
            win.unmount_gvfs_entry(entry)
        if self.host is not None:
            self._render_host()
        else:
            self.render()

    def _unmount_host(self, host):
        win = self.window()
        if hasattr(win, "unmount_network_host"):
            win.unmount_network_host(host)
        self._render_host()

    def _toggle_pin(self, h, pinned):
        from . import netmounts
        if pinned:
            netmounts.unpin_host(h["host"])
        else:
            netmounts.pin_host(h)
        win = self.window()
        if hasattr(win, "_after_net_change"):
            win._after_net_change()
        self._render_host()

    def _back(self):
        self.host = None
        self.render()

    # ---------- компьютер: общие папки ----------
    def open_host(self, h):
        self.host = h
        self.shares = None
        services = h["services"]
        if "smb" in services:
            if self.lister is not None and self.lister.isRunning():
                from .pages import _keep_alive
                _keep_alive(self.lister)
            self.lister = ShareLister(h["host"])
            self.lister.found.connect(self._shares)
            self.lister.start()
        else:
            self.shares = []
        self._render_host()

    def _shares(self, shares, _err):
        self.shares = shares
        if self.host is not None:
            self._render_host()

    def _render_host(self):
        h = self.host
        inner, lay = self._page(h["name"], back=True)
        sub = QLabel(f"{h['host']}" + (f" · {h['ip']}" if h.get("ip") else "")
                     + " · " + ", ".join(sorted({SCHEME_NAMES.get(s, s.upper()) for s in h["services"]})))
        sub.setObjectName("Muted")
        lay.addWidget(sub)
        from . import netmounts
        actions = QHBoxLayout()
        if netmounts.host_mounts(h["host"]):
            b = QPushButton(tr('Отключить все папки'))
            b.setIcon(icons.svg_icon("eject"))
            b.clicked.connect(lambda: self._unmount_host(h["host"]))
            actions.addWidget(b)
        pinned = any(x["host"].lower() == h["host"].lower() for x in netmounts.load_hosts())
        pb = QPushButton(tr('Убрать из боковой панели') if pinned else tr('Закрепить в боковой панели'))
        pb.setIcon(icons.svg_icon("star"))
        pb.clicked.connect(lambda: self._toggle_pin(h, pinned))
        actions.addWidget(pb)
        actions.addStretch()
        lay.addLayout(actions)
        tiles = []
        if "smb" in h["services"]:
            if self.shares is None:
                lab = QLabel(tr('Получение списка общих папок…'))
                lab.setObjectName("Muted")
                lay.addWidget(lab)
            elif not self.shares:
                lab = QLabel(tr('Список папок недоступен без входа. Нажмите «Войти», чтобы указать имя и пароль.'))
                lab.setObjectName("Muted")
                lab.setWordWrap(True)
                lay.addWidget(lab)
                t = Tile(host_icon("share", 48), tr('Войти'), f"smb://{h['host']}/")
                t.clicked.connect(lambda: self.connect_uri(f"smb://{h['host']}/", ask=True))
                tiles.append(t)
            from . import netmounts
            mounted = {e["share"].lower(): e for e in netmounts.host_mounts(h["host"]) if e["share"]}
            for s in self.shares or []:
                e = mounted.get(s.lower())
                t = Tile(host_icon("share", 48), s, tr('Подключено') if e else "SMB", eject=bool(e))
                uri = f"smb://{h['host']}/{urllib.parse.quote(s)}/"
                t.clicked.connect(lambda u=uri: self.connect_uri(u))
                if e:
                    t.ejectClicked.connect(lambda e=e: self._unmount_entry(e))
                t.menuRequested.connect(lambda pos, u=uri, e=e: self._share_menu(pos, u, e))
                tiles.append(t)
        for scheme, port in h["services"].items():
            if scheme == "smb":
                continue
            hostport = h["host"] + (f":{port}" if port and scheme in ("sftp", "ftp") and port not in (21, 22) else "")
            uri = f"{scheme}://{hostport}/"
            t = Tile(host_icon("share", 48), SCHEME_NAMES.get(scheme, scheme.upper()), uri)
            t.clicked.connect(lambda u=uri: self.connect_uri(u, ask=True))
            tiles.append(t)
        self._grid(lay, tiles)
        lay.addStretch()
        self.setWidget(inner)
        inner.setAutoFillBackground(False)

    # ---------- подключение ----------
    def connect_uri(self, uri, ask=False):
        existing = find_gvfs_path(uri)
        if existing and os.path.isdir(existing):
            self.openRequested.emit(existing)
            return
        host = urllib.parse.urlparse(uri).hostname or ""
        saved = load_credentials(host)
        if saved:  # уже входили на этот сервер — не спрашиваем снова
            user, pwd, dom = saved
            self._mount(GioMount(uri, user, pwd, dom, False, self), uri, fallback_ask=True)
            return
        if ask:
            self._ask_credentials(uri)
            return
        self._mount(GioMount(uri, anonymous=True, parent=self), uri, fallback_ask=True)

    def _mount(self, job, uri, fallback_ask=False):
        win = self.window()
        if hasattr(win, "toast"):
            win.toast(tr('Подключение…'))

        def done(ok, path, err):
            if ok and self.host is not None:
                from . import netmounts
                netmounts.pin_host(self.host)  # NAS целиком появляется в боковой панели
                win = self.window()
                if hasattr(win, "_after_net_change"):
                    win._after_net_change()
            if ok and path and os.path.isdir(path):
                from .app import log
                log(f"network mount ok: {uri} -> {path}")
                self.openRequested.emit(path)
            elif ok and self.host is not None:
                # вошли на сервер (не в папку) — теперь можно получить список общих папок
                self.open_host(self.host)
            elif fallback_ask:
                _creds.pop((urllib.parse.urlparse(uri).hostname or "").lower(), None)
                self._ask_credentials(uri)
            else:
                from . import csd
                csd.warning(self, tr('Не удалось подключить'), err)
        job.finished.connect(done)
        self._job = job
        job.start()

    def _ask_credentials(self, uri):
        job = credentials_dialog(self, uri)
        if job is not None:
            self._mount(job, uri)

    def connect_dialog(self):
        from .csd import CsdDialog
        dlg = CsdDialog(self)
        dlg.setWindowTitle(tr('Подключиться к серверу'))
        dlg.setMinimumWidth(480)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(22, 16, 22, 16)
        lay.addWidget(QLabel(tr('Адрес сервера:')))
        edit = QLineEdit("smb://")
        lay.addWidget(edit)
        ex = QLabel("smb://192.168.1.10/share · smb://nas.local/ · sftp://user@server/ · ftp://host/ · "
                    "davs://cloud.example.com/remote.php/dav/files/user/ · nfs://nas/volume1")
        ex.setObjectName("Muted")
        ex.setWordWrap(True)
        lay.addWidget(ex)
        row = QHBoxLayout()
        row.addStretch()
        c = QPushButton(tr('Отмена'))
        c.clicked.connect(dlg.reject)
        o = QPushButton(tr('Подключить'))
        o.setObjectName("Primary")
        o.setDefault(True)
        o.clicked.connect(dlg.accept)
        row.addWidget(c)
        row.addWidget(o)
        lay.addLayout(row)
        if dlg.exec():
            uri = edit.text().strip()
            if "://" not in uri:
                uri = "smb://" + uri.lstrip("/\\").replace("\\", "/")
            self.connect_uri(uri)
