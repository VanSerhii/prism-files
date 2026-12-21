# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Перенос настроек на другой компьютер: один файл *.prismfiles (ZIP).

Внутри: настройки и оформление, быстрый доступ, сохранённые поиски, метки и избранное,
цвета папок, NAS, список сейфов (сами зашифрованные данные не переносятся), облака — по желанию.
Пути домашней папки хранятся как ${HOME} и при загрузке подставляются под нового пользователя.
Пароли NAS лежат в связке ключей системы и в файл не попадают.
"""
import json
import os
import sqlite3
import time
import zipfile

from .i18n import tr
from .utils import DATA_DIR

HOME = os.path.expanduser("~")
CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "prism-files")
TEXT_FILES = [(DATA_DIR, "folder-colors.json"), (DATA_DIR, "net-hosts.json"), (DATA_DIR, "vaults.json"),
              (DATA_DIR, "recent.json"), (CONFIG_DIR, "cloud-pins.json")]
CLOUD_FILES = [(DATA_DIR, "network.json"), (DATA_DIR, "rclone.conf"), (DATA_DIR, "google-client.json")]
FORMAT = 1


def _home_out(text):
    return text.replace(HOME + "/", "${HOME}/").replace(json.dumps(HOME)[1:-1] + "/", "${HOME}/")


def _home_in(text):
    return text.replace("${HOME}/", HOME + "/")


def export(path, qsettings, with_clouds=False):
    """Сохранить всё в один файл. Возвращает число сохранённых частей."""
    n = 0
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps({"format": FORMAT, "app": "prism-files", "created": time.time(),
                                                "clouds": with_clouds}, ensure_ascii=False))
        cfg = qsettings.value("config") or "{}"
        z.writestr("config.json", _home_out(cfg))
        n += 1
        for base, name in TEXT_FILES + (CLOUD_FILES if with_clouds else []):
            p = os.path.join(base, name)
            if os.path.isfile(p):
                with open(p, encoding="utf-8", errors="ignore") as f:
                    z.writestr(f"files/{name}", _home_out(f.read()))
                n += 1
        db = os.path.join(DATA_DIR, "tags.db")
        if os.path.isfile(db):
            con = sqlite3.connect(db)
            rows = [(_home_out(p), t) for p, t in con.execute("SELECT path, tag FROM tags")]
            con.close()
            z.writestr("tags.json", json.dumps(rows, ensure_ascii=False))
            n += 1
    try:
        os.chmod(path, 0o600)       # в файле могут быть ключи облаков
    except OSError:
        pass
    return n


def inspect(path):
    with zipfile.ZipFile(path) as z:
        man = json.loads(z.read("manifest.json"))
        if man.get("app") != "prism-files":
            raise ValueError(tr('Это не файл настроек Prism Files'))
        return man, z.namelist()


def import_(path, qsettings):
    """Загрузить настройки из файла. Нужен перезапуск программы."""
    man, names = inspect(path)
    with zipfile.ZipFile(path) as z:
        if "config.json" in names:
            qsettings.setValue("config", _home_in(z.read("config.json").decode("utf-8")))
            qsettings.sync()
        for base, name in TEXT_FILES + CLOUD_FILES:
            arc = f"files/{name}"
            if arc in names:
                os.makedirs(base, exist_ok=True)
                dst = os.path.join(base, name)
                with open(dst, "w", encoding="utf-8") as f:
                    f.write(_home_in(z.read(arc).decode("utf-8")))
                if name in ("rclone.conf", "google-client.json"):
                    os.chmod(dst, 0o600)
        if "tags.json" in names:
            rows = json.loads(z.read("tags.json"))
            con = sqlite3.connect(os.path.join(DATA_DIR, "tags.db"))
            con.execute("CREATE TABLE IF NOT EXISTS tags (path TEXT, tag TEXT, PRIMARY KEY(path, tag))")
            con.executemany("INSERT OR IGNORE INTO tags VALUES (?, ?)", [(_home_in(p), t) for p, t in rows])
            con.commit()
            con.close()
    return man


def dialog(win):
    from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QCheckBox, QFileDialog
    from .csd import CsdDialog
    from . import csd

    d = CsdDialog(win)
    d.setWindowTitle(tr('Перенос настроек'))
    d.setMinimumWidth(520)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(20, 16, 20, 14)
    lay.setSpacing(10)
    info = QLabel(tr('Сохраните настройки в один файл и откройте его на другом компьютере: оформление, быстрый '
                     'доступ, сохранённые поиски, метки и избранное, цвета папок, NAS и список сейфов. '
                     'Пароли в файл не попадают.'))
    info.setWordWrap(True)
    lay.addWidget(info)
    clouds = QCheckBox(tr('Включить подключённые облака (Google, Яндекс, MEGA…)'))
    lay.addWidget(clouds)
    warn = QLabel(tr('В файле будут ключи доступа к облакам — храните его как пароль и не отправляйте другим.'))
    warn.setObjectName("Muted")
    warn.setWordWrap(True)
    warn.setVisible(False)
    clouds.toggled.connect(warn.setVisible)
    lay.addWidget(warn)
    row = QHBoxLayout()
    exp = QPushButton(tr('Сохранить в файл…'))
    exp.setObjectName("Primary")
    imp = QPushButton(tr('Загрузить из файла…'))
    row.addWidget(exp)
    row.addWidget(imp)
    row.addStretch()
    close = QPushButton(tr('Закрыть'))
    close.clicked.connect(d.reject)
    row.addWidget(close)
    lay.addLayout(row)

    def do_export():
        win.save_cfg()
        name = os.path.join(HOME, f"prism-files-{time.strftime('%Y-%m-%d')}.prismfiles")
        path, _f = QFileDialog.getSaveFileName(d, tr('Сохранить настройки'), name, "Prism Files (*.prismfiles)")
        if not path:
            return
        if not path.endswith(".prismfiles"):
            path += ".prismfiles"
        try:
            export(path, win.qs, clouds.isChecked())
            win.toast(tr('Настройки сохранены: {0}').format(os.path.basename(path)))
            d.accept()
        except Exception as e:  # noqa: BLE001
            csd.warning(d, tr('Ошибка'), str(e))

    def do_import():
        path, _f = QFileDialog.getOpenFileName(d, tr('Загрузить настройки'), HOME, "Prism Files (*.prismfiles)")
        if not path:
            return
        try:
            inspect(path)
        except Exception as e:  # noqa: BLE001
            csd.warning(d, tr('Ошибка'), str(e))
            return
        if not csd.question(d, tr('Загрузить настройки'),
                            tr('Текущие настройки, быстрый доступ и подключения будут заменены настройками из файла. '
                               'Метки добавятся к имеющимся. Программа перезапустится. Продолжить?'),
                            yes=tr('Загрузить')):
            return
        try:
            win._loading_settings = True
            import_(path, win.qs)
        except Exception as e:  # noqa: BLE001
            csd.warning(d, tr('Ошибка'), str(e))
            return
        d.accept()
        from .session import restart_normal
        from PySide6.QtWidgets import QApplication
        restart_normal()
        QApplication.instance().quit()

    exp.clicked.connect(do_export)
    imp.clicked.connect(do_import)
    d.exec()
