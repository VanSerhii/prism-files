# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Обновление программы через GitHub Releases.

Как это работает:
1. Раз в сутки (и по кнопке «Проверить обновления») программа спрашивает у GitHub
   последний выпуск проекта: https://api.github.com/repos/<REPO>/releases/latest
2. Если его номер версии (тег вида v1.2.0) больше текущего — показывается окно
   с описанием изменений и кнопкой «Обновить».
3. Архив выпуска скачивается, проверяется его SHA-256 (если в выпуске есть файл суммы),
   распаковывается во временную папку, и запускается его install.sh --update:
   он заменяет программу, не трогая настройки, и снова открывает её.
"""
import hashlib
import json
import os
import re
import subprocess
import tarfile
import tempfile
import time

from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QProgressBar, QTextBrowser

from . import __version__
from .i18n import tr
from .csd import CsdDialog

REPO = "VanSerhii/prism-files"
RELEASES_URL = f"https://github.com/{REPO}/releases"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
UPDATE_LOG = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "prism-files",
                          "update.log")
_ALLOWED_HOSTS = ("https://github.com/", "https://api.github.com/", "https://objects.githubusercontent.com/",
                  "https://codeload.github.com/", "https://release-assets.githubusercontent.com/")


# программа установлена пакетом .deb (в /usr/lib/prism-files) — обновляем тоже пакетом
DEB_INSTALL = os.path.abspath(__file__).startswith("/usr/lib/prism-files/")


def parse_version(text):
    nums = re.findall(r"\d+", text or "")
    return tuple(int(n) for n in nums[:4]) or (0,)


def is_newer(remote, local=__version__):
    return parse_version(remote) > parse_version(local)


def _download(url, path, min_size=1024):
    if not url.startswith(_ALLOWED_HOSTS):
        raise OSError(tr('Недопустимый адрес загрузки: {0}').format(url))
    from .netmounts import _fetch
    errors = []
    if not _fetch(url, path, errors, min_size):
        raise OSError("; ".join(errors[-2:]) or tr('нет связи'))


def check_latest():
    """Сведения о последнем выпуске: dict(version, notes, url, asset, sha) или исключение."""
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "latest.json")
        _download(API_LATEST, p)
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
    if not isinstance(data, dict) or "tag_name" not in data:
        raise OSError(data.get("message", "GitHub") if isinstance(data, dict) else "GitHub")
    assets = {a.get("name", ""): a.get("browser_download_url", "") for a in data.get("assets", [])}
    archive = next((n for n in assets if n.startswith("prism-files") and n.endswith(".tar.gz")), None)
    deb = next((n for n in assets if n.startswith("prism-files") and n.endswith(".deb")), None)
    if DEB_INSTALL and deb:
        archive = deb
    sha = None
    if archive:
        sha = assets.get(archive + ".sha256") or assets.get("SHA256SUMS")
    return {"version": data["tag_name"].lstrip("vV"), "notes": data.get("body") or "",
            "url": data.get("html_url") or RELEASES_URL,
            "asset": assets[archive] if archive else data.get("tarball_url"),
            "asset_name": archive or "", "sha": sha}


def prepare_update(info, progress=None):
    """Скачать, проверить и распаковать выпуск. Возвращает путь к папке с install.sh."""
    work = tempfile.mkdtemp(prefix="prism-files-update-")
    arch = os.path.join(work, "release.tar.gz")
    if progress:
        progress(tr('Скачивание…'))
    _download(info["asset"], arch)
    if info.get("sha"):
        if progress:
            progress(tr('Проверка целостности…'))
        sums = os.path.join(work, "sha256")
        _download(info["sha"], sums, min_size=64)     # файл сумм маленький — одна-две строки
        with open(sums, encoding="utf-8", errors="ignore") as f:
            text = f.read()
        want = None
        for line in text.splitlines():
            parts = line.split()
            if parts and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]) and \
                    (len(parts) == 1 or parts[-1].lstrip("*") == info.get("asset_name")):
                want = parts[0].lower()
                break
        h = hashlib.sha256()
        with open(arch, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if want and h.hexdigest() != want:
            raise OSError(tr('Контрольная сумма не совпала — архив повреждён или подменён.'))
    if info.get("asset_name", "").endswith(".deb"):
        deb = os.path.join(work, info["asset_name"])
        os.replace(arch, deb)
        return deb
    if progress:
        progress(tr('Распаковка…'))
    dest = os.path.join(work, "src")
    os.makedirs(dest)
    with tarfile.open(arch) as t:
        try:
            t.extractall(dest, filter="data")     # безопасная распаковка (без ../ и ссылок наружу)
        except TypeError:
            for m in t.getmembers():
                if m.name.startswith("/") or ".." in m.name.split("/") or m.issym() or m.islnk():
                    raise OSError(tr('Архив содержит недопустимые пути'))
            t.extractall(dest)
    for root, _dirs, files in os.walk(dest):
        if "install.sh" in files and os.path.isdir(os.path.join(root, "prismfiles")):
            return root
    raise OSError(tr('В архиве нет install.sh'))


def run_installer(src_dir):
    """Запустить install.sh --update отдельно от программы: он закроет её, обновит и откроет снова.
    Для пакета .deb — системная установка (pkexec спросит пароль администратора)."""
    os.makedirs(os.path.dirname(UPDATE_LOG), exist_ok=True)
    log = open(UPDATE_LOG, "w", encoding="utf-8")
    if src_dir.endswith(".deb"):
        script = (f'pkexec apt-get install -y --allow-downgrades "{src_dir}"; '
                  'sleep 1 && setsid prism-files >/dev/null 2>&1 < /dev/null &')
        subprocess.Popen(["bash", "-c", script], stdout=log, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, start_new_session=True)
        return
    subprocess.Popen(["bash", os.path.join(src_dir, "install.sh"), "--update"], cwd=src_dir,
                     stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)


class UpdateDialog(CsdDialog):
    def __init__(self, info, parent=None, cfg=None, save_cfg=None):
        super().__init__(parent)
        self.info, self.cfg, self.save_cfg = info, cfg, save_cfg
        self.setWindowTitle(tr('Обновление Prism Files'))
        self.setMinimumSize(560, 460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 16, 22, 16)
        lay.setSpacing(10)
        title = QLabel(tr('Доступна новая версия {0}').format(info["version"]))
        title.setStyleSheet("font-size: 18px; font-weight: 400;")
        lay.addWidget(title)
        cur = QLabel(tr('Установлена версия {0}').format(__version__))
        cur.setObjectName("Muted")
        lay.addWidget(cur)
        notes = QTextBrowser()
        notes.setOpenExternalLinks(True)
        try:
            from .utils import notes_html
            notes.setHtml(notes_html(info["notes"] or tr('Описание изменений не указано.')))
        except Exception:
            notes.setPlainText(info["notes"])
        lay.addWidget(notes, 1)
        link = QLabel(f'<a href="{info["url"]}">{tr("Открыть страницу выпуска на GitHub")}</a>')
        link.setOpenExternalLinks(True)
        lay.addWidget(link)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setFixedHeight(6)
        self.bar.setTextVisible(False)
        self.bar.hide()
        lay.addWidget(self.bar)
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        row = QHBoxLayout()
        self.skip_btn = QPushButton(tr('Пропустить эту версию'))
        self.skip_btn.clicked.connect(self._skip)
        row.addWidget(self.skip_btn)
        row.addStretch()
        self.later_btn = QPushButton(tr('Позже'))
        self.later_btn.clicked.connect(self.reject)
        self.ok_btn = QPushButton(tr('Обновить'))
        self.ok_btn.setObjectName("Primary")
        self.ok_btn.clicked.connect(self._update)
        row.addWidget(self.later_btn)
        row.addWidget(self.ok_btn)
        lay.addLayout(row)

    def _skip(self):
        if self.cfg is not None:
            self.cfg["update_skip"] = self.info["version"]
            if self.save_cfg:
                self.save_cfg()
        self.reject()

    def _update(self):
        from .utils import run_async
        for b in (self.ok_btn, self.later_btn, self.skip_btn):
            b.setEnabled(False)
        self.bar.show()
        self.status.setText(tr('Скачивание…'))
        run_async(self._prepare, self._prepared)

    def _prepare(self):
        try:
            return ("ok", prepare_update(self.info))
        except Exception as e:  # noqa
            return ("error", str(e))

    def _prepared(self, res):
        kind, value = res or ("error", "?")
        if kind != "ok":
            self.bar.hide()
            self.status.setText(tr('Не удалось обновить: {0}').format(value))
            for b in (self.ok_btn, self.later_btn, self.skip_btn):
                b.setEnabled(True)
            return
        self.status.setText(tr('Устанавливаю… Программа закроется и через несколько секунд откроется снова.'))
        run_installer(value)
        # закрываемся сами и аккуратно (сохраняются настройки, размер окна, вкладки)
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication

        def quit_app():
            from .app import MainWindow
            for w in list(MainWindow.windows):
                w.close()
            QApplication.quit()
        QTimer.singleShot(800, quit_app)


def check_for_updates(win, manual=False):
    """Проверка обновлений в фоне. manual=True — по кнопке: сообщить и об отсутствии обновлений."""
    from .utils import run_async
    from . import csd
    cfg = getattr(win, "cfg", {})

    def work():
        try:
            return ("ok", check_latest())
        except Exception as e:  # noqa
            return ("error", str(e))

    def done(res):
        kind, info = res or ("error", "?")
        cfg["update_last_check"] = time.time()
        if hasattr(win, "save_cfg"):
            win.save_cfg()
        if kind != "ok":
            if manual:
                csd.warning(win, tr('Проверка обновлений'),
                            tr('Не удалось проверить обновления: {0}').format(info) + "\n\n" + RELEASES_URL)
            return
        if not is_newer(info["version"]):
            if manual:
                csd.information(win, tr('Проверка обновлений'),
                                tr('У вас последняя версия Prism Files ({0}).').format(__version__))
            return
        if not manual and cfg.get("update_skip") == info["version"]:
            return
        UpdateDialog(info, win, cfg, getattr(win, "save_cfg", None)).exec()

    if manual and hasattr(win, "toast"):
        win.toast(tr('Проверяю обновления…'))
    run_async(work, done)


def auto_check(win):
    """Автоматическая проверка — не чаще раза в сутки и только если она включена в настройках."""
    cfg = getattr(win, "cfg", {})
    if not cfg.get("check_updates", True):
        return
    if time.time() - float(cfg.get("update_last_check", 0) or 0) < 24 * 3600:
        return
    check_for_updates(win, manual=False)
