# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Архивы как папки (как в Проводнике Windows).

Двойной щелчок по ZIP, 7z, RAR, TAR, ISO открывает архив как обычную папку — без распаковки.
Работает через системный модуль GVFS «archive» (тот же, что «Открыть с помощью Archive Mounter»
в Nautilus): архив подключается только для чтения, из него можно открывать и перетаскивать файлы.
"""
import os
import urllib.parse

from PySide6.QtCore import QObject, QProcess, Signal

BROWSABLE = (".zip", ".7z", ".rar", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz",
             ".tar.zst", ".iso", ".cbz", ".cbr", ".cb7", ".xpi", ".apk", ".jar", ".war")


def gvfs_dir():
    return f"/run/user/{os.getuid()}/gvfs"


def is_browsable(path):
    return bool(path) and path.lower().endswith(BROWSABLE) and os.path.isfile(path)


def archive_uri(path):
    file_uri = "file://" + urllib.parse.quote(os.path.abspath(path))
    return "archive://" + urllib.parse.quote(file_uri, safe="")


def _unquote_all(s):
    for _ in range(4):
        u = urllib.parse.unquote(s)
        if u == s:
            break
        s = u
    return s


def source_of_entry(entry):
    """Имя папки GVFS «archive:host=…» → путь к файлу архива или None."""
    if not entry.startswith("archive:"):
        return None
    rest = entry.split(":", 1)[1]
    params = dict(kv.split("=", 1) for kv in rest.split(",") if "=" in kv)
    host = _unquote_all(params.get("host", ""))
    if host.startswith("file://"):
        return host[7:]
    return None


def archive_of(path):
    """Путь внутри открытого архива → (корень подключения, файл архива) или None."""
    base = gvfs_dir() + "/"
    if not path or not path.startswith(base):
        return None
    entry = path[len(base):].split("/", 1)[0]
    src = source_of_entry(entry)
    return (base + entry, src) if src else None


def find_mount(path):
    """Уже подключённый архив → его папка или None."""
    want = os.path.abspath(path)
    try:
        for e in os.listdir(gvfs_dir()):
            if e.startswith("archive:") and source_of_entry(e) == want:
                return os.path.join(gvfs_dir(), e)
    except OSError:
        pass
    return None


def mounted_archives():
    out = []
    try:
        for e in os.listdir(gvfs_dir()):
            src = source_of_entry(e)
            if src:
                out.append((os.path.join(gvfs_dir(), e), src))
    except OSError:
        pass
    return out


class ArchiveMount(QObject):
    """gio mount archive://… в фоне. finished(ok, папка, ошибка)."""
    finished = Signal(bool, str, str)

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = os.path.abspath(path)
        self.proc = QProcess(self)
        self.proc.finished.connect(self._done)

    def start(self):
        existing = find_mount(self.path)
        if existing:
            self.finished.emit(True, existing, "")
            return
        self.proc.start("gio", ["mount", archive_uri(self.path)])

    def _done(self, code, _st):
        err = bytes(self.proc.readAllStandardError()).decode(errors="ignore").strip()
        m = find_mount(self.path)
        if m:
            self.finished.emit(True, m, "")
        else:
            self.finished.emit(False, "", err or f"gio mount: {code}")


def unmount(path):
    """Закрыть архив (по файлу архива или по папке подключения)."""
    import subprocess
    src = path
    a = archive_of(path)
    if a:
        src = a[1]
    try:
        r = subprocess.run(["gio", "mount", "-u", archive_uri(src)], capture_output=True, text=True, timeout=15)
        return r.returncode == 0, r.stderr.strip()
    except Exception as e:  # noqa: BLE001
        return False, str(e)
