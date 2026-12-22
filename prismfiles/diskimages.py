# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Образы дисков и зашифрованные разделы — через udisks (как в «Дисках» GNOME), без прав администратора.

* ISO / IMG подключаются как диск: udisksctl loop-setup, затем mount каждого раздела образа.
* LUKS и BitLocker отпираются паролем: udisksctl unlock --key-file /dev/stdin — пароль уходит
  программе через стандартный ввод и не попадает ни в командную строку, ни в журнал.
* При отключении образ отсоединяется (loop-delete), а зашифрованный раздел снова запирается (lock)."""
import json
import os
import re
import subprocess
import time

from .i18n import tr

IMAGE_EXT = (".iso", ".img", ".raw", ".ima")
CRYPT_FS = ("crypto_LUKS", "BitLocker")


def is_image(path):
    return bool(path) and path.lower().endswith(IMAGE_EXT) and os.path.isfile(path)


def available():
    from shutil import which
    return bool(which("udisksctl"))


def fs_label(fstype):
    return {"crypto_LUKS": "LUKS", "BitLocker": "BitLocker"}.get(fstype, fstype)


def _run(args, inp=None, timeout=60):
    r = subprocess.run(["udisksctl"] + args + ["--no-user-interaction"], input=inp, capture_output=True,
                       timeout=timeout)
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    return r.returncode, out, _clean(err)


def _clean(err):
    err = re.sub(r"GDBus\.Error:[\w.]+:\s*", "", err or "").strip()
    return err.splitlines()[-1] if err else ""


def _lsblk(dev):
    try:
        out = subprocess.run(["lsblk", "-J", "-p", "-o", "NAME,FSTYPE,MOUNTPOINT,TYPE,PKNAME", dev],
                             capture_output=True, text=True, timeout=5).stdout
        return json.loads(out).get("blockdevices", [])
    except Exception:  # noqa: BLE001
        return []


def _mountables(nodes):
    """Узлы с файловой системой, которые можно смонтировать (не контейнеры шифрования)."""
    res = []
    for n in nodes:
        fs = n.get("fstype") or ""
        kids = n.get("children") or []
        if fs and fs not in CRYPT_FS and fs not in ("swap", "LVM2_member") and not kids:
            res.append(n)
        res += _mountables(kids)
    return res


def _mount_all(dev):
    """Смонтировать все разделы устройства; вернуть список точек монтирования."""
    points, errors = [], []
    for attempt in range(10):          # разделы образа появляются не мгновенно
        nodes = _mountables(_lsblk(dev))
        if nodes:
            break
        time.sleep(0.3)
    for n in nodes:
        if n.get("mountpoint"):
            points.append(n["mountpoint"])      # рабочий стол уже подключил сам
            continue
        code, out, err = _run(["mount", "-b", n["name"]])
        m = re.search(r" at (.+?)\.?\s*$", out.strip())
        if code == 0 and m:
            points.append(m.group(1))
        else:
            errors.append(err or out.strip())
    return points, errors


READONLY_FS = ("iso9660", "udf", "squashfs")


def attached_loop(path):
    """Если образ уже подключён — его устройство /dev/loopN (чтобы не подключать второй раз)."""
    try:
        out = subprocess.run(["losetup", "-j", os.path.realpath(path)], capture_output=True, text=True,
                             timeout=5).stdout
        m = re.match(r"(/dev/loop\d+):", out.strip())
        return m.group(1) if m else None
    except Exception:  # noqa: BLE001
        return None


def mount_image(path, writable=False):
    """Подключить образ. Возвращает (точки монтирования, устройство /dev/loopN). Ошибка — OSError."""
    loop = attached_loop(path)
    if loop:                                   # уже подключён: просто открыть (и смонтировать, если надо)
        points, errors = _mount_all(loop)
        if points:
            return points, loop
    args = ["loop-setup", "-f", path]
    if not writable:
        args.append("-r")
    code, out, err = _run(args)
    m = re.search(r"as (/dev/loop\d+)", out)
    if code != 0 or not m:
        raise OSError(err or tr('Не удалось подключить образ'))
    loop = m.group(1)
    points, errors = _mount_all(loop)
    if not points:
        _run(["loop-delete", "-b", loop])
        raise OSError(errors[0] if errors else tr('В образе нет разделов, которые можно открыть'))
    return points, loop


def unlock_and_mount(device, password):
    """Отпереть LUKS/BitLocker паролем и подключить. Возвращает точку монтирования. Ошибка — OSError."""
    code, out, err = _run(["unlock", "-b", device, "--key-file", "/dev/stdin"], inp=password.encode("utf-8"))
    m = re.search(r"as (/dev/\S+?)\.?\s*$", out.strip())
    if code != 0 or not m:
        low = err.lower()
        if any(w in low for w in ("passphrase", "password", "key", "no key available", "failed to activate")):
            raise PermissionError(tr('Неверный пароль'))
        raise OSError(err or tr('Не удалось отпереть раздел'))
    clear = m.group(1)
    points, errors = _mount_all(clear)
    if not points:
        raise OSError(errors[0] if errors else tr('Раздел отперт, но подключить его не удалось'))
    return points[0]


def after_unmount(device):
    """После отключения: отсоединить образ или запереть зашифрованный раздел."""
    if not device or not device.startswith("/dev/"):
        return
    try:
        m = re.match(r"(/dev/loop\d+)", device)
        if m:
            loop = m.group(1)
            if not any(n.get("mountpoint") for n in _flat(_lsblk(loop))):
                _run(["loop-delete", "-b", loop], timeout=20)
            return
        info = _lsblk(device)
        if info and info[0].get("type") == "crypt" and info[0].get("pkname"):
            _run(["lock", "-b", info[0]["pkname"]], timeout=20)
    except Exception:  # noqa: BLE001
        pass


def _flat(nodes):
    out = []
    for n in nodes:
        out.append(n)
        out += _flat(n.get("children") or [])
    return out


def ask_password(parent, name, fstype):
    """Окно пароля для зашифрованного раздела. Возвращает пароль или None."""
    from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QCheckBox
    from .csd import CsdDialog
    d = CsdDialog(parent)
    d.setWindowTitle(tr('Зашифрованный раздел'))
    d.setMinimumWidth(440)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(22, 16, 22, 16)
    lay.setSpacing(10)
    head = QLabel(tr('«{0}» зашифрован ({1}). Введите пароль, чтобы открыть его.').format(name, fs_label(fstype)))
    head.setWordWrap(True)
    lay.addWidget(head)
    ed = QLineEdit()
    ed.setEchoMode(QLineEdit.Password)
    ed.setPlaceholderText(tr('Пароль'))
    lay.addWidget(ed)
    show = QCheckBox(tr('Показать пароль'))
    show.toggled.connect(lambda on: ed.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
    lay.addWidget(show)
    if fstype == "BitLocker":
        note = QLabel(tr('Подойдёт и ключ восстановления BitLocker (48 цифр с дефисами).'))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        lay.addWidget(note)
    row = QHBoxLayout()
    row.addStretch()
    cancel = QPushButton(tr('Отмена'))
    ok = QPushButton(tr('Открыть'))
    ok.setObjectName("Primary")
    ok.setDefault(True)
    row.addWidget(cancel)
    row.addWidget(ok)
    lay.addLayout(row)
    cancel.clicked.connect(d.reject)
    ok.clicked.connect(lambda: d.accept() if ed.text() else None)
    ed.returnPressed.connect(lambda: d.accept() if ed.text() else None)
    ed.setFocus()
    if d.exec() and ed.text():
        pw = ed.text()
        ed.clear()
        return pw
    return None
