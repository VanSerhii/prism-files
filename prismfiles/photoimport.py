# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Импорт фото и видео с телефона (или с карты фотоаппарата) одной кнопкой.

Ищем папки DCIM, раскладываем снимки в «Изображения/ГГГГ-ММ» по дате съёмки, запоминаем, что
уже импортировано (повторно не копируем), и по желанию удаляем с телефона только то, что точно
скопировалось — размер копии сверяем с оригиналом."""
import json
import os
import shutil
import time

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QProgressBar, QCheckBox, QFileDialog)

from .csd import CsdDialog
from .i18n import tr
from .utils import human_size, DATA_DIR, display_name

MEDIA_EXT = (".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".dng", ".raw", ".cr2", ".nef", ".arw",
             ".mp4", ".mov", ".3gp", ".mkv", ".webm", ".gif")
STATE = os.path.join(DATA_DIR, "imported.json")


def pictures_dir():
    from .utils import xdg_dirs
    for key, _l, p, _i in xdg_dirs():
        if key == "pictures":
            return p
    return os.path.join(os.path.expanduser("~"), "Pictures")


def is_phone_path(path):
    p = path or ""
    return any(s in p for s in ("/gvfs/mtp:", "/gvfs/afc:", "/gvfs/gphoto2:", "/gvfs/sftp:")) or \
        os.path.isdir(os.path.join(p, "DCIM"))


def phone_root(path):
    """Корень устройства для пути внутри него (папка в /run/user/UID/gvfs/ или карта с DCIM)."""
    p = os.path.abspath(path)
    if "/gvfs/" in p:
        head, _sep, rest = p.partition("/gvfs/")
        return os.path.join(head, "gvfs", rest.split("/")[0])
    while p != "/":
        if os.path.isdir(os.path.join(p, "DCIM")):
            return p
        p = os.path.dirname(p)
    return path


def find_dcim(root, depth=3):
    """Все папки DCIM на устройстве (у Android — в «Внутренний общий накопитель/DCIM», ещё и на SD-карте)."""
    out = []

    def walk(d, level):
        try:
            names = os.listdir(d)
        except OSError:
            return
        for n in names:
            full = os.path.join(d, n)
            if n.upper() == "DCIM" and os.path.isdir(full):
                out.append(full)
            elif level < depth and not n.startswith(".") and os.path.isdir(full) and n.lower() not in (
                    "android", "data", "obb"):
                walk(full, level + 1)
    walk(root, 0)
    return out


def scan(root):
    """[(путь, размер, время)] всех фото и видео в DCIM (без миниатюр .thumbnails)."""
    res = []
    for dcim in find_dcim(root):
        for base, dirs, files in os.walk(dcim):
            dirs[:] = [x for x in dirs if not x.startswith(".") and x.lower() != "thumbnails"]
            for f in files:
                if f.lower().endswith(MEDIA_EXT) and not f.startswith("."):
                    p = os.path.join(base, f)
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    res.append((p, st.st_size, st.st_mtime))
    return res


def _load_state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _save_state(st):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = STATE + ".tmp"
        json.dump(st, open(tmp, "w", encoding="utf-8"))
        os.replace(tmp, STATE)
    except OSError:
        pass


def _key(item):
    p, size, _t = item
    return f"{os.path.basename(p)}|{size}"


def device_id(root):
    return os.path.basename(root.rstrip("/")) or root


def new_items(root, items):
    done = set(_load_state().get(device_id(root), []))
    return [it for it in items if _key(it) not in done]


class Importer(QThread):
    progress = Signal(int, int, str)       # готово, всего, имя
    finished_all = Signal(int, int, int, list, str)   # скопировано, байт, удалено, ошибки, папка

    def __init__(self, root, items, dest, by_month, delete_after):
        super().__init__()
        self.root, self.items, self.dest = root, list(items), dest
        self.by_month, self.delete_after = by_month, delete_after
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        from .utils import unique_name
        st = _load_state()
        done_keys = set(st.get(device_id(self.root), []))
        copied, nbytes, deleted, errors, last_dir = 0, 0, 0, [], self.dest
        for i, it in enumerate(self.items):
            if self._stop:
                break
            src, size, mtime = it
            self.progress.emit(i, len(self.items), os.path.basename(src))
            folder = os.path.join(self.dest, time.strftime("%Y-%m", time.localtime(mtime))) if self.by_month \
                else self.dest
            try:
                os.makedirs(folder, exist_ok=True)
                name = os.path.basename(src)
                dst = os.path.join(folder, name)
                if os.path.exists(dst) and os.path.getsize(dst) == size:
                    pass                                   # такой файл уже есть — не дублируем
                else:
                    if os.path.exists(dst):
                        dst = os.path.join(folder, unique_name(folder, name))
                    tmp = dst + ".part"
                    shutil.copyfile(src, tmp)
                    try:
                        os.utime(tmp, (mtime, mtime))     # сохраняем дату съёмки
                    except OSError:
                        pass
                    if os.path.getsize(tmp) != size:
                        os.remove(tmp)
                        raise OSError(tr('копия получилась неполной'))
                    os.replace(tmp, dst)
                    copied += 1
                    nbytes += size
                last_dir = folder
                done_keys.add(_key(it))
                if self.delete_after and os.path.getsize(dst) == size:
                    try:
                        os.remove(src)
                        deleted += 1
                    except OSError as e:
                        errors.append(f"{name}: {tr('не удалось удалить с телефона')} ({e})")
            except OSError as e:
                errors.append(f"{os.path.basename(src)}: {e}")
            if i % 20 == 0:
                st[device_id(self.root)] = sorted(done_keys)
                _save_state(st)
        st[device_id(self.root)] = sorted(done_keys)
        _save_state(st)
        self.progress.emit(len(self.items), len(self.items), "")
        self.finished_all.emit(copied, nbytes, deleted, errors,
                               last_dir if self.by_month and copied else self.dest)


class _Scanner(QThread):
    found = Signal(list)

    def __init__(self, root):
        super().__init__()
        self.root = root

    def run(self):
        self.found.emit(scan(self.root))


def dialog(path, parent=None):
    from . import csd
    root = phone_root(path)
    d = CsdDialog(parent)
    d.setWindowTitle(tr('Импорт фото и видео'))
    d.resize(520, 360)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(20, 14, 20, 14)
    lay.setSpacing(10)
    head = QLabel(tr('С устройства «{0}»').format(display_name(root)))
    head.setObjectName("PrefTitle")
    head.setWordWrap(True)
    lay.addWidget(head)
    info = QLabel(tr('Ищу фото и видео…'))
    info.setWordWrap(True)
    lay.addWidget(info)
    dest = {"dir": pictures_dir()}
    drow = QHBoxLayout()
    dlabel = QLabel()
    dlabel.setObjectName("Muted")
    dlabel.setWordWrap(True)
    choose = QPushButton(tr('Изменить…'))
    drow.addWidget(dlabel, 1)
    drow.addWidget(choose)
    lay.addLayout(drow)
    by_month = QCheckBox(tr('Раскладывать по месяцам («2026-12», «2026-11»…)'))
    by_month.setChecked(True)
    lay.addWidget(by_month)
    only_new = QCheckBox(tr('Только новые — пропустить то, что уже импортировано раньше'))
    only_new.setChecked(True)
    lay.addWidget(only_new)
    delete_after = QCheckBox(tr('Удалить с телефона после импорта (только успешно скопированное)'))
    lay.addWidget(delete_after)
    bar = QProgressBar()
    bar.setFixedHeight(8)
    bar.setTextVisible(False)
    bar.hide()
    lay.addWidget(bar)
    status = QLabel()
    status.setObjectName("Muted")
    status.setWordWrap(True)
    lay.addWidget(status)
    lay.addStretch()
    row = QHBoxLayout()
    row.addStretch()
    close = QPushButton(tr('Закрыть'))
    go = QPushButton(tr('Импортировать'))
    go.setObjectName("Primary")
    go.setEnabled(False)
    row.addWidget(close)
    row.addWidget(go)
    lay.addLayout(row)
    state = {"all": [], "w": None}

    def show_dest():
        dlabel.setText(tr('Куда: {0}').format(dest["dir"]))

    def pick():
        p = QFileDialog.getExistingDirectory(d, tr('Куда импортировать'), dest["dir"])
        if p:
            dest["dir"] = p
            show_dest()
    choose.clicked.connect(pick)
    show_dest()

    def todo():
        items = state["all"]
        return new_items(root, items) if only_new.isChecked() else items

    def update_info():
        items, new = state["all"], new_items(root, state["all"])
        if not items:
            info.setText(tr('На устройстве не нашлось папки DCIM с фото и видео. Если это Android — разблокируйте '
                            'телефон и выберите режим «Передача файлов».'))
            go.setEnabled(False)
            return
        total = sum(s for _p, s, _t in items)
        new_size = sum(s for _p, s, _t in new)
        info.setText(tr('Найдено: {0} ({1}). Новых: {2} ({3}).').format(len(items), human_size(total),
                                                                       len(new), human_size(new_size)))
        go.setEnabled(bool(todo()))
        go.setText(tr('Импортировать {0}').format(len(todo())) if todo() else tr('Нечего импортировать'))

    only_new.toggled.connect(lambda *_: update_info())
    sc = _Scanner(root)

    def found(items):
        state["all"] = sorted(items, key=lambda x: x[2])
        update_info()
    from .qtutil import on_ui
    on_ui(sc.found, found, d)
    sc.start()

    def start():
        items = todo()
        if not items:
            return
        if delete_after.isChecked() and not csd.question(
                d, tr('Удалить с телефона?'),
                tr('После копирования {0} файлов они будут удалены с телефона. Удаляется только то, что '
                   'скопировалось полностью. Продолжить?').format(len(items)), yes=tr('Импортировать и удалить')):
            return
        w = Importer(root, items, dest["dir"], by_month.isChecked(), delete_after.isChecked())
        state["w"] = w
        for x in (go, choose, by_month, only_new, delete_after):
            x.setEnabled(False)
        bar.setRange(0, len(items))
        bar.show()
        close.setText(tr('Остановить'))

        def prog(i, n, name):
            bar.setValue(i)
            if name:
                status.setText(tr('{0} из {1}: {2}').format(i + 1, n, name))

        def fin(copied, nbytes, deleted, errors, folder):
            state["w"] = None
            bar.hide()
            close.setText(tr('Закрыть'))
            msg = tr('Импортировано: {0} ({1})').format(copied, human_size(nbytes))
            if deleted:
                msg += " · " + tr('удалено с телефона: {0}').format(deleted)
            status.setText(("⚠ " if errors else "✔ ") + msg)
            win = parent.window() if parent is not None else None
            if errors:
                csd.warning(d, tr('Не всё получилось'), "\n".join(errors[:12]))
            if win is not None and hasattr(win, "toast"):
                win.toast(msg)
            if copied and win is not None and hasattr(win, "navigate"):
                win.navigate(folder)
            d.accept()
        from .qtutil import on_ui
        on_ui(w.progress, prog, d)
        on_ui(w.finished_all, fin, d)
        w.start()

    def on_close():
        if state["w"] is not None:
            state["w"].stop()
            status.setText(tr('Останавливаю…'))
            return
        d.reject()

    go.clicked.connect(start)
    close.clicked.connect(on_close)
    d.exec()
    if state["w"] is not None:
        state["w"].stop()
        state["w"].wait(5000)
    sc.wait(2000)
