# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Телефоны в боковой панели.

* По кабелю USB — Android в режиме «Передача файлов» (MTP), камеры (PTP) и iPhone (через GVFS).
* По Wi-Fi — телефоны из KDE Connect или GSConnect: их память открывается как обычная папка.
Список обновляется в фоне — боковая панель не ждёт ответа телефонов.
"""
import os
import re
import subprocess
import time

from PySide6.QtCore import QObject, Signal, QProcess, QTimer

from .i18n import tr

USB_SCHEMES = ("mtp", "gphoto2", "afc")
_cache = {"t": 0.0, "list": [], "busy": False}


def gvfs_dir():
    return f"/run/user/{os.getuid()}/gvfs"


def _host_of(uri):
    m = re.match(r"^\w+://\[?([^/\]]+)\]?/?", uri or "")
    return m.group(1) if m else ""


def _gvfs_path_for(uri):
    """Папка GVFS для mtp://… / gphoto2://… / afc://…, если устройство подключено."""
    scheme = (uri or "").split(":", 1)[0]
    host = _host_of(uri)
    try:
        for e in os.listdir(gvfs_dir()):
            if not e.startswith(scheme + ":"):
                continue
            params = dict(kv.split("=", 1) for kv in e.split(":", 1)[1].split(",") if "=" in kv)
            h = params.get("host", "")
            import urllib.parse
            if h == host or urllib.parse.unquote(h) == urllib.parse.unquote(host):
                return os.path.join(gvfs_dir(), e)
    except OSError:
        pass
    return None


def _usb_devices():
    env = dict(os.environ, LC_ALL="C", LANG="C", LANGUAGE="C")
    try:
        out = subprocess.run(["gio", "mount", "-l", "-i"], capture_output=True, text=True, timeout=8, env=env).stdout
    except Exception:  # noqa: BLE001
        return []
    devs, cur = [], None
    for line in out.splitlines():
        s = line.strip()
        m = re.match(r"^Volume\(\d+\):\s*(.+)$", s)
        if m:
            cur = {"name": m.group(1).strip(), "uri": None}
            devs.append(cur)
            continue
        m = re.match(r"^Mount\(\d+\):\s*(.+?)\s*->\s*(\S+)", s)
        if m and m.group(2).split(":", 1)[0] in USB_SCHEMES:
            devs.append({"name": m.group(1).strip(), "uri": m.group(2)})
            cur = None
            continue
        if cur is not None and s.startswith("activation_root="):
            cur["uri"] = s.split("=", 1)[1]
    res, seen = [], set()
    for d in devs:
        uri = d.get("uri") or ""
        if uri.split(":", 1)[0] not in USB_SCHEMES:
            continue
        key = _host_of(uri)
        if key in seen:
            continue
        seen.add(key)
        res.append({"name": d["name"], "kind": "usb", "uri": uri, "path": _gvfs_path_for(uri)})
    return res


def _wifi_devices():
    from . import sendto
    out = []
    for name, method, dev_id in sendto.phones():
        out.append({"name": name, "kind": method, "id": dev_id, "path": None})
    return out


def scan():
    return _usb_devices() + _wifi_devices()


class Watcher(QObject):
    """Фоновое обновление списка телефонов; changed — пора перерисовать боковую панель."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.timer = QTimer(self)
        self.timer.setInterval(8000)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        QTimer.singleShot(1500, self.refresh)

    def refresh(self):
        if _cache["busy"]:
            return
        _cache["busy"] = True
        from .utils import run_async

        def done(res):
            _cache["busy"] = False
            res = res or []
            sig = lambda lst: [(d["name"], d["kind"], bool(d.get("path"))) for d in lst]  # noqa: E731
            if sig(res) != sig(_cache["list"]):
                _cache["list"] = res
                self.changed.emit()
            _cache["t"] = time.monotonic()
        run_async(scan, done)


_watcher = None


def watcher(parent=None):
    global _watcher
    if _watcher is None:
        _watcher = Watcher(parent)
    return _watcher


def devices():
    return list(_cache["list"])


class PhoneMount(QObject):
    """Подключить память телефона и сообщить папку: finished(ok, путь, ошибка)."""
    finished = Signal(bool, str, str)

    def __init__(self, dev, parent=None):
        super().__init__(parent)
        self.dev = dev
        self.proc = QProcess(self)
        self.proc.finished.connect(self._done)
        self._tries = 0

    def start(self):
        d = self.dev
        if d.get("path") and os.path.isdir(d["path"]):
            self.finished.emit(True, d["path"], "")
            return
        if d["kind"] == "usb":
            p = _gvfs_path_for(d["uri"])
            if p:
                self.finished.emit(True, p, "")
                return
            self.proc.start("gio", ["mount", d["uri"]])
        elif d["kind"] == "kdeconnect":
            self.proc.start("gdbus", ["call", "--session", "--dest", "org.kde.kdeconnect", "--object-path",
                                      f"/modules/kdeconnect/devices/{d['id']}/sftp", "--method",
                                      "org.kde.kdeconnect.device.sftp.mountAndWait"])
        else:   # GSConnect: действие устройства «mount» подключает память по SFTP через GVFS
            self._before = set(self._sftp_entries())
            self.proc.start("gdbus", ["call", "--session", "--dest", "org.gnome.Shell.Extensions.GSConnect",
                                      "--object-path", f"/org/gnome/Shell/Extensions/GSConnect/Device/{d['id']}",
                                      "--method", "org.gtk.Actions.Activate", "mount", "[]", "{}"])

    @staticmethod
    def _sftp_entries():
        try:
            return [e for e in os.listdir(gvfs_dir()) if e.startswith("sftp:")]
        except OSError:
            return []

    def _done(self, code, _st):
        err = bytes(self.proc.readAllStandardError()).decode(errors="ignore").strip()
        d = self.dev
        if d["kind"] == "usb":
            p = _gvfs_path_for(d["uri"])
            if p:
                self.finished.emit(True, p, "")
            else:
                self.finished.emit(False, "", err or tr('Разблокируйте телефон и выберите на нём режим «Передача файлов».'))
        elif d["kind"] == "kdeconnect":
            try:
                r = subprocess.run(["gdbus", "call", "--session", "--dest", "org.kde.kdeconnect", "--object-path",
                                    f"/modules/kdeconnect/devices/{d['id']}/sftp", "--method",
                                    "org.kde.kdeconnect.device.sftp.mountPoint"], capture_output=True, text=True,
                                   timeout=10)
                m = re.search(r"'([^']+)'", r.stdout)
                if m and os.path.isdir(m.group(1)):
                    self.finished.emit(True, m.group(1), "")
                    return
            except Exception:  # noqa: BLE001
                pass
            self.finished.emit(False, "", err or tr('Телефон не разрешил доступ к файлам: проверьте KDE Connect на телефоне.'))
        else:
            self._poll()

    def _poll(self):
        new = [e for e in self._sftp_entries() if e not in self._before]
        if new:
            self.finished.emit(True, os.path.join(gvfs_dir(), new[0]), "")
            return
        self._tries += 1
        if self._tries > 20:
            self.finished.emit(False, "", tr('Телефон не разрешил доступ к файлам: проверьте GSConnect на телефоне.'))
            return
        QTimer.singleShot(500, self._poll)
