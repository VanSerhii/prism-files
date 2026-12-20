# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Сетевые диски (NAS) в один щелчок.

* Программа запоминает, какие папки NAS вы подключали, и по щелчку в боковой панели подключает их сразу.
* Раз в минуту проверяет, доступен ли NAS (короткое TCP-соединение, без входа и без паролей).
  Недоступный NAS в боковой панели становится серым с подсказкой.
* После сна компьютера или пропадания сети папки подключаются заново сами — с сохранённым
  в связке ключей паролем или гостем. Окон с вопросами при этом не появляется.
"""
import socket
import time
import urllib.parse

from PySide6.QtCore import QObject, QTimer, Signal

from . import netmounts

PORTS = {"smb": 445, "sftp": 22, "ftp": 21, "dav": 80, "davs": 443, "afp": 548, "nfs": 2049}
status = {}        # хост → True (доступен) / False (нет ответа)


def _key(host):
    return (host or "").lower().rstrip(".")


def reachable(h, timeout=1.5):
    """Отвечает ли NAS: пробуем порт SMB/SFTP/… по адресу или имени."""
    ports = []
    for uri in h.get("remember") or []:
        sch = urllib.parse.urlparse(uri).scheme
        if sch in PORTS and PORTS[sch] not in ports:
            ports.append(PORTS[sch])
    svc = h.get("services") or {}
    for s in svc:
        p = svc[s] if isinstance(svc, dict) and isinstance(svc[s], int) else PORTS.get(str(s).lower())
        if p and p not in ports:
            ports.append(p)
    ports = ports or [445, 22]
    for addr in [a for a in (h.get("ip"), h.get("host")) if a]:
        for port in ports:
            try:
                with socket.create_connection((addr, port), timeout=timeout):
                    return True
            except OSError:
                continue
    return False


def remember_current():
    """Записать, какие папки закреплённых NAS сейчас подключены (их и будем подключать снова)."""
    hosts = netmounts.load_hosts()
    changed = False
    for h in hosts:
        uris = [e["uri"] for e in netmounts.host_mounts(h["host"]) if e.get("uri") and e["kind"] != "smb-server"]
        if uris:
            old = list(h.get("remember") or [])
            new = old + [u for u in uris if u not in old]
            if new != old:
                h["remember"] = new[-12:]
                changed = True
    if changed:
        try:
            netmounts.save_hosts(hosts)
        except OSError:
            pass
    return hosts


class NasMonitor(QObject):
    changed = Signal()             # изменилась доступность — перерисовать боковую панель
    reconnected = Signal(str)      # имя NAS, папки которого подключены заново

    def __init__(self, parent=None):
        super().__init__(parent)
        self._busy = False
        self._last_wall = time.time()
        self._last_mono = time.monotonic()
        self._jobs = []
        self.timer = QTimer(self)
        self.timer.setInterval(60 * 1000)
        self.timer.timeout.connect(self.check)
        self.timer.start()
        QTimer.singleShot(4000, self.check)
        self._wake = QTimer(self)        # компьютер проснулся — часы «прыгнули» вперёд
        self._wake.setInterval(5000)
        self._wake.timeout.connect(self._detect_wake)
        self._wake.start()

    def _detect_wake(self):
        wall, mono = time.time(), time.monotonic()
        jump = (wall - self._last_wall) - (mono - self._last_mono)
        self._last_wall, self._last_mono = wall, mono
        if jump > 20:
            QTimer.singleShot(6000, self.check)     # дать сети подняться после сна

    def check(self):
        if self._busy:
            return
        hosts = remember_current()
        if not hosts:
            return
        self._busy = True
        from .utils import run_async

        def probe():
            return {_key(h["host"]): reachable(h) for h in hosts}
        run_async(probe, lambda res: self._done(hosts, res or {}))

    def _done(self, hosts, res):
        self._busy = False
        if res != {k: status.get(k) for k in res}:
            status.update(res)
            self.changed.emit()
        for h in hosts:
            if not res.get(_key(h["host"])) or h.get("auto_reconnect") is False:
                continue
            mounted = {e.get("uri") for e in netmounts.host_mounts(h["host"])}
            missing = [u for u in (h.get("remember") or []) if u not in mounted]
            for uri in missing:
                self._mount_silently(h, uri)

    def _mount_silently(self, h, uri):
        from .netbrowse import GioMount, load_credentials
        host = urllib.parse.urlparse(uri).hostname or h["host"]
        creds = load_credentials(host) or load_credentials(h["host"])
        job = GioMount(uri, *creds, False, self) if creds else GioMount(uri, anonymous=True, parent=self)
        self._jobs.append(job)

        def fin(ok, _path, _err, j=job):
            if j in self._jobs:
                self._jobs.remove(j)
            if ok:
                self.reconnected.emit(h.get("name") or h["host"])
        job.finished.connect(fin)
        job.start()

    def mount_all(self, h, win, on_first=None):
        """Щелчок по NAS: подключить все запомненные папки, открыть первую (окно входа — над win)."""
        from .netbrowse import ensure_mounted
        uris = list(h.get("remember") or [])
        if not uris:
            return False
        first = {"done": False}

        def ok(path):
            if not first["done"] and on_first:
                first["done"] = True
                on_first(path)
        ensure_mounted(win, uris[0], ok)
        for uri in uris[1:]:
            self._mount_silently(h, uri)
        return True


_monitor = None


def monitor(parent=None):
    global _monitor
    if _monitor is None:
        _monitor = NasMonitor(parent)
    return _monitor


def is_available(host):
    """True/False — если уже проверяли, None — ещё неизвестно."""
    return status.get(_key(host))
