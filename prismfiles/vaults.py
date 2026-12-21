# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Сейфы — зашифрованные папки с паролем (gocryptfs).

Содержимое сейфа хранится в обычной папке в зашифрованном виде: без пароля в ней видна только
«каша» из файлов. Отпертый сейф выглядит как обычная папка; запирается одним щелчком
и при закрытии программы. Папку с зашифрованными данными можно держать хоть в облаке
(Яндекс Диск, Google Drive) — облако увидит только зашифрованное.

Пароль передаётся gocryptfs через стандартный ввод: он не попадает ни в командную строку
(её видят другие пользователи), ни в журнал, ни в настройки.
"""
import json
import os
import re
import shutil
import subprocess

from .i18n import tr
from .utils import DATA_DIR

LIST_FILE = os.path.join(DATA_DIR, "vaults.json")
OPEN_ROOT = os.path.join(DATA_DIR, "vaults-open")


def available():
    return bool(shutil.which("gocryptfs"))


def load():
    try:
        with open(LIST_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return [v for v in data if v.get("name") and v.get("cipher")]
    except (OSError, ValueError):
        return []


def save(vaults):
    os.makedirs(os.path.dirname(LIST_FILE), exist_ok=True)
    with open(LIST_FILE, "w", encoding="utf-8") as f:
        json.dump(vaults, f, ensure_ascii=False, indent=1)


def mount_point(v):
    safe = re.sub(r"[^\w .-]", "_", v["name"]).strip() or "vault"
    return v.get("mount") or os.path.join(OPEN_ROOT, safe)


def is_open(v):
    return os.path.ismount(mount_point(v))


def default_cipher_dir(name):
    base = os.path.join(os.path.expanduser("~"), tr('Сейфы'))
    return os.path.join(base, re.sub(r"[^\w .-]", "_", str(name)).strip() or "vault")


def _run(args, password, timeout=60):
    # пароль — только через стандартный ввод (gocryptfs читает его оттуда, когда это не терминал)
    return subprocess.run(["gocryptfs"] + args, input=(password + "\n").encode(), capture_output=True,
                          timeout=timeout)


def create(name, cipher_dir, password):
    """Создать сейф. Возвращает (ok, ключ восстановления или текст ошибки)."""
    if not available():
        return False, tr('Нужна программа gocryptfs: sudo apt install gocryptfs')
    if os.path.exists(cipher_dir) and os.listdir(cipher_dir):
        return False, tr('Папка для зашифрованных данных должна быть пустой: {0}').format(cipher_dir)
    os.makedirs(cipher_dir, exist_ok=True)
    try:
        # пароль дважды: при создании gocryptfs спрашивает его с повтором
        r = subprocess.run(["gocryptfs", "-init", cipher_dir], input=(password + "\n" + password + "\n").encode(),
                           capture_output=True, timeout=120)
    except Exception as e:  # noqa: BLE001
        return False, str(e)
    out = (r.stdout + r.stderr).decode(errors="ignore")
    if r.returncode != 0:
        return False, out.strip()[-400:] or f"gocryptfs: {r.returncode}"
    # ключ восстановления: блок из шестнадцатеричных групп после «master key»
    key = ""
    m = re.search(r"master key[^\n]*\n\s*\n?\s*([0-9a-f]{8}(?:-[0-9a-f]{8}){3,}[^\n]*(?:\n\s*[0-9a-f]{8}(?:-[0-9a-f]{8})+[^\n]*)*)",
                  out, re.I)
    if m:
        key = "".join(m.group(1).split())
    vaults = [v for v in load() if v["name"] != name]
    vaults.append({"name": name, "cipher": cipher_dir})
    save(vaults)
    return True, key


def unlock(v, password):
    """Отпереть: (ok, путь к открытой папке или текст ошибки)."""
    mp = mount_point(v)
    if os.path.ismount(mp):
        return True, mp
    os.makedirs(mp, exist_ok=True)
    try:
        r = _run(["-q", v["cipher"], mp], password)
    except Exception as e:  # noqa: BLE001
        return False, str(e)
    if r.returncode == 0 and os.path.ismount(mp):
        return True, mp
    if r.returncode == 12:
        return False, tr('Неверный пароль')
    err = (r.stderr or r.stdout).decode(errors="ignore").strip()
    return False, err[-300:] or f"gocryptfs: {r.returncode}"


def lock(v):
    mp = mount_point(v)
    if not os.path.ismount(mp):
        return True, ""
    for cmd in (["fusermount3", "-u", mp], ["fusermount", "-u", mp], ["umount", mp]):
        if shutil.which(cmd[0]):
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode == 0 or not os.path.ismount(mp):
                return True, ""
            err = r.stderr.strip()
            if "busy" in err.lower():
                return False, tr('Сейф занят: закройте файлы из него в других программах и повторите.')
    return not os.path.ismount(mp), tr('Не удалось запереть сейф')


def lock_all():
    for v in load():
        if is_open(v):
            lock(v)


def forget(name):
    """Убрать сейф из списка. Зашифрованные данные не удаляются."""
    save([v for v in load() if v["name"] != name])


def vault_of(path):
    """Путь внутри отпертого сейфа → сейф или None."""
    for v in load():
        mp = mount_point(v)
        if path == mp or path.startswith(mp + "/"):
            return v
    return None


# ---------------------------------------------------------------- окна
def _dialogs():
    from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QFileDialog,
                                   QPlainTextEdit)
    from PySide6.QtCore import Qt
    from .csd import CsdDialog

    class CreateDialog(CsdDialog):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowTitle(tr('Новый сейф'))
            self.setMinimumWidth(520)
            lay = QVBoxLayout(self)
            lay.setContentsMargins(20, 16, 20, 14)
            lay.setSpacing(8)
            info = QLabel(tr('Сейф — папка с паролем. Всё, что вы в неё положите, хранится на диске '
                             'в зашифрованном виде. Без пароля открыть её нельзя — <b>пароль восстановить '
                             'невозможно</b>, поэтому запишите его.'))
            info.setWordWrap(True)
            lay.addWidget(info)
            lay.addWidget(QLabel(tr('Название:')))
            self.name = QLineEdit(tr('Личное'))
            lay.addWidget(self.name)
            lay.addWidget(QLabel(tr('Где хранить зашифрованные данные:')))
            row = QHBoxLayout()
            self.dir = QLineEdit(default_cipher_dir(self.name.text()))
            row.addWidget(self.dir, 1)
            pick = QPushButton(tr('Выбрать…'))
            pick.clicked.connect(self._pick)
            row.addWidget(pick)
            lay.addLayout(row)
            hint = QLabel(tr('Можно выбрать папку облачного диска — облако увидит только зашифрованное.'))
            hint.setObjectName("Muted")
            hint.setWordWrap(True)
            lay.addWidget(hint)
            self._dir_auto = True
            self.name.textChanged.connect(self._name_changed)
            self.dir.textEdited.connect(lambda _t: setattr(self, "_dir_auto", False))
            lay.addWidget(QLabel(tr('Пароль:')))
            self.p1 = QLineEdit()
            self.p1.setEchoMode(QLineEdit.Password)
            lay.addWidget(self.p1)
            lay.addWidget(QLabel(tr('Повторите пароль:')))
            self.p2 = QLineEdit()
            self.p2.setEchoMode(QLineEdit.Password)
            lay.addWidget(self.p2)
            self.err = QLabel("")
            self.err.setStyleSheet("color:#e01b24;")
            self.err.setWordWrap(True)
            lay.addWidget(self.err)
            btns = QHBoxLayout()
            btns.addStretch()
            cancel = QPushButton(tr('Отмена'))
            cancel.clicked.connect(self.reject)
            ok = QPushButton(tr('Создать сейф'))
            ok.setObjectName("Primary")
            ok.clicked.connect(self._ok)
            btns.addWidget(cancel)
            btns.addWidget(ok)
            lay.addLayout(btns)
            self.result_key = None

        def _name_changed(self, t):
            if self._dir_auto:
                self.dir.setText(default_cipher_dir(t))

        def _pick(self):
            d = QFileDialog.getExistingDirectory(self, tr('Папка для зашифрованных данных'), os.path.expanduser("~"))
            if d:
                self._dir_auto = False
                self.dir.setText(os.path.join(d, re.sub(r"[^\w .-]", "_", self.name.text()).strip() or "vault"))

        def _ok(self):
            name, d, a, b = self.name.text().strip(), self.dir.text().strip(), self.p1.text(), self.p2.text()
            if not name or not d:
                self.err.setText(tr('Укажите название и папку.'))
                return
            if any(v["name"] == name for v in load()):
                self.err.setText(tr('Сейф с таким названием уже есть.'))
                return
            if len(a) < 6:
                self.err.setText(tr('Пароль слишком короткий — нужно хотя бы 6 символов.'))
                return
            if a != b:
                self.err.setText(tr('Пароли не совпадают.'))
                return
            self.err.setText(tr('Создаю сейф…'))
            ok, res = create(name, os.path.expanduser(d), a)
            self.p1.clear()
            self.p2.clear()
            if not ok:
                self.err.setText(res)
                return
            self.vault_name, self.result_key = name, res
            self.accept()

    class UnlockDialog(CsdDialog):
        def __init__(self, v, parent=None):
            super().__init__(parent)
            self.v = v
            self.setWindowTitle(tr('Отпереть сейф'))
            self.setMinimumWidth(420)
            lay = QVBoxLayout(self)
            lay.setContentsMargins(20, 16, 20, 14)
            lay.setSpacing(8)
            t = QLabel(tr('Пароль сейфа «{0}»:').format(v["name"]))
            lay.addWidget(t)
            self.pw = QLineEdit()
            self.pw.setEchoMode(QLineEdit.Password)
            self.pw.returnPressed.connect(self._ok)
            lay.addWidget(self.pw)
            self.err = QLabel("")
            self.err.setStyleSheet("color:#e01b24;")
            self.err.setWordWrap(True)
            lay.addWidget(self.err)
            btns = QHBoxLayout()
            btns.addStretch()
            cancel = QPushButton(tr('Отмена'))
            cancel.clicked.connect(self.reject)
            ok = QPushButton(tr('Отпереть'))
            ok.setObjectName("Primary")
            ok.clicked.connect(self._ok)
            btns.addWidget(cancel)
            btns.addWidget(ok)
            lay.addLayout(btns)
            self.path = None

        def _ok(self):
            ok, res = unlock(self.v, self.pw.text())
            self.pw.clear()
            if ok:
                self.path = res
                self.accept()
            else:
                self.err.setText(res)
                self.pw.setFocus()

    class KeyDialog(CsdDialog):
        def __init__(self, name, key, parent=None):
            super().__init__(parent)
            self.setWindowTitle(tr('Сейф «{0}» создан').format(name))
            self.setMinimumWidth(520)
            lay = QVBoxLayout(self)
            lay.setContentsMargins(20, 16, 20, 14)
            info = QLabel(tr('<b>Ключ восстановления.</b> Если забудете пароль, открыть сейф можно только этим '
                             'ключом. Запишите его на бумагу или сохраните в менеджере паролей. '
                             'Программа его больше не покажет и нигде не хранит.'))
            info.setWordWrap(True)
            lay.addWidget(info)
            box = QPlainTextEdit(key or tr('(gocryptfs не показал ключ)'))
            box.setReadOnly(True)
            box.setFixedHeight(70)
            lay.addWidget(box)
            row = QHBoxLayout()
            copy = QPushButton(tr('Скопировать'))
            from PySide6.QtGui import QGuiApplication
            copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(key))
            row.addWidget(copy)
            row.addStretch()
            ok = QPushButton(tr('Я сохранил ключ'))
            ok.setObjectName("Primary")
            ok.clicked.connect(self.accept)
            row.addWidget(ok)
            lay.addLayout(row)

    return CreateDialog, UnlockDialog, KeyDialog


def create_dialog(parent):
    CreateDialog, _U, KeyDialog = _dialogs()
    d = CreateDialog(parent)
    if d.exec() and d.result_key is not None:
        KeyDialog(d.vault_name, d.result_key, parent).exec()
        return d.vault_name
    return None


def unlock_dialog(v, parent):
    _C, UnlockDialog, _K = _dialogs()
    d = UnlockDialog(v, parent)
    d.pw.setFocus()
    return d.path if d.exec() else None
