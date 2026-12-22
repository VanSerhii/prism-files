# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Файловые операции в фоне: копирование, перемещение, корзина, удаление, архивы.
Окно прогресса со скоростью и паузой (как в Windows), разрешение конфликтов, отмена действий."""
import os
import shutil
import stat
import tarfile
import threading
import time
import urllib.parse
import zipfile
from datetime import datetime

from PySide6.QtCore import QObject, QThread, Signal, Qt, QMimeData, QUrl, QTimer
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QCheckBox, QApplication, QMessageBox)

from .utils import human_size, unique_name, trash_dir, items_text
from . import tags
from .i18n import tr
from . import csd
from .csd import CsdDialog

CHUNK = 1024 * 1024


class Cancelled(Exception):
    pass


# ---------------- Корзина (спецификация freedesktop) ----------------

def _trash_for(path):
    """Каталог корзины для пути: домашняя корзина или $topdir/.Trash-$uid."""
    home_trash = trash_dir()
    os.makedirs(home_trash, exist_ok=True)
    try:
        if os.stat(os.path.dirname(os.path.abspath(path)) or "/").st_dev == os.stat(home_trash).st_dev:
            return home_trash, False
    except OSError:
        return home_trash, False
    top = os.path.abspath(path)
    dev = os.lstat(top).st_dev
    while True:
        parent = os.path.dirname(top)
        if parent == top or os.stat(parent).st_dev != dev:
            break
        top = parent
    tdir = os.path.join(top, f".Trash-{os.getuid()}")
    try:
        os.makedirs(os.path.join(tdir, "files"), exist_ok=True)
        os.makedirs(os.path.join(tdir, "info"), exist_ok=True)
        return tdir, True
    except OSError:
        return None, True


def move_to_trash(path):
    """Возвращает (папка_корзины, имя_в_корзине)."""
    tdir, is_top = _trash_for(path)
    if tdir is None:
        raise OSError(tr('Не удалось найти корзину для «{0}»').format(path))
    files = os.path.join(tdir, "files")
    info = os.path.join(tdir, "info")
    os.makedirs(files, exist_ok=True)
    os.makedirs(info, exist_ok=True)
    name = unique_name(files, os.path.basename(path.rstrip("/")))
    while os.path.exists(os.path.join(info, name + ".trashinfo")):
        name = unique_name(files, name + "_")
    orig = os.path.abspath(path)
    if is_top:
        orig_rec = os.path.relpath(orig, os.path.dirname(tdir))
    else:
        orig_rec = orig
    with open(os.path.join(info, name + ".trashinfo"), "w", encoding="utf-8") as f:
        f.write("[Trash Info]\n")
        f.write(f"Path={urllib.parse.quote(orig_rec)}\n")
        f.write(f"DeletionDate={datetime.now().strftime('%Y-%m-%dT%H:%M:%S')}\n")
    try:
        os.rename(orig, os.path.join(files, name))
    except OSError:
        os.remove(os.path.join(info, name + ".trashinfo"))
        raise
    return tdir, name


def trash_info(trashed_path):
    """Исходный путь и дата удаления для файла из Trash/files."""
    files_dir = os.path.dirname(trashed_path)
    tdir = os.path.dirname(files_dir)
    name = os.path.basename(trashed_path)
    info = os.path.join(tdir, "info", name + ".trashinfo")
    orig, date = None, None
    try:
        with open(info, encoding="utf-8") as f:
            for line in f:
                if line.startswith("Path="):
                    orig = urllib.parse.unquote(line[5:].strip())
                    if not orig.startswith("/"):
                        orig = os.path.join(os.path.dirname(tdir), orig)
                elif line.startswith("DeletionDate="):
                    date = line[13:].strip().replace("T", " ")
    except OSError:
        pass
    return orig, date, info


def restore_from_trash(trashed_path):
    orig, _date, info = trash_info(trashed_path)
    if not orig:
        raise OSError(tr('Нет сведений об исходном расположении'))
    os.makedirs(os.path.dirname(orig), exist_ok=True)
    target = orig
    if os.path.exists(target):
        target = os.path.join(os.path.dirname(orig), unique_name(os.path.dirname(orig), os.path.basename(orig)))
    shutil.move(trashed_path, target)
    try:
        os.remove(info)
    except OSError:
        pass
    return target


def empty_trash():
    tdir = trash_dir()
    for sub in ("files", "info"):
        d = os.path.join(tdir, sub)
        if not os.path.isdir(d):
            continue
        for name in os.listdir(d):
            p = os.path.join(d, name)
            try:
                if os.path.isdir(p) and not os.path.islink(p):
                    shutil.rmtree(p, onerror=_force_rm)
                else:
                    os.remove(p)
            except OSError:
                pass


def trash_count():
    d = os.path.join(trash_dir(), "files")
    try:
        return len(os.listdir(d))
    except OSError:
        return 0


def _force_rm(func, path, _exc):
    try:
        os.chmod(path, stat.S_IWUSR | stat.S_IRUSR | stat.S_IXUSR)
        func(path)
    except OSError:
        pass


# ---------------- Буфер обмена (совместим с Nautilus/Nemo/Caja) ----------------

def set_clipboard(paths, cut=False):
    md = QMimeData()
    urls = [QUrl.fromLocalFile(p) for p in paths]
    md.setUrls(urls)
    gnome = ("cut" if cut else "copy") + "\n" + "\n".join(bytes(u.toEncoded()).decode() for u in urls)
    md.setData("x-special/gnome-copied-files", gnome.encode())
    md.setData("application/x-kde-cutselection", b"1" if cut else b"0")
    md.setText("\n".join(paths))
    QApplication.clipboard().setMimeData(md)


def get_clipboard():
    """(список путей, cut?)"""
    md = QApplication.clipboard().mimeData()
    if md is None:
        return [], False
    cut = False
    if md.hasFormat("x-special/gnome-copied-files"):
        raw = bytes(md.data("x-special/gnome-copied-files")).decode(errors="ignore").splitlines()
        if raw:
            cut = raw[0].strip() == "cut"
            paths = [QUrl(u).toLocalFile() for u in raw[1:] if u.strip()]
            return [p for p in paths if p], cut
    if md.hasFormat("application/x-kde-cutselection"):
        cut = bytes(md.data("application/x-kde-cutselection")).strip() == b"1"
    if md.hasUrls():
        return [u.toLocalFile() for u in md.urls() if u.isLocalFile()], cut
    if md.hasText():
        lines = [l.strip() for l in md.text().splitlines() if l.strip()]
        if lines and all(os.path.exists(l) for l in lines):
            return lines, False
    return [], False


# ---------------- Рабочий поток ----------------

class Worker(QObject):
    progress = Signal(object)          # dict
    conflict = Signal(str, str)        # src, dst
    error = Signal(str)
    done = Signal(object)              # dict с результатом (для отмены действия)

    def __init__(self, kind, sources, dest=None, extra=None):
        super().__init__()
        self.kind, self.sources, self.dest, self.extra = kind, list(sources), dest, extra or {}
        self._cancel = False
        self._pause = threading.Event()
        self._pause.set()
        self._answer = threading.Event()
        self.answer = None
        self.apply_all = (extra or {}).get("on_conflict")   # «replace» — для синхронизации панелей
        self.total = 0
        self.done_bytes = 0
        self.files_total = 0
        self.files_done = 0
        self.t0 = time.monotonic()
        self.current = ""
        self.last_emit = 0
        self.result = {"kind": kind, "pairs": [], "created": [], "trashed": [], "errors": [],
                       "_wid": id(self), "open_after": bool((extra or {}).get("open_after"))}

    def cancel(self):
        self._cancel = True
        self._pause.set()
        self._answer.set()

    def set_paused(self, p):
        if p:
            self._pause.clear()
        else:
            self._pause.set()

    def resolve(self, answer, apply_all):
        self.answer = answer
        if apply_all:
            self.apply_all = answer
        self._answer.set()

    def _check(self):
        self._pause.wait()
        if self._cancel:
            raise Cancelled()

    def _emit(self, force=False):
        now = time.monotonic()
        if not force and now - self.last_emit < 0.1:
            return
        self.last_emit = now
        el = max(0.001, now - self.t0)
        speed = self.done_bytes / el
        remain = (self.total - self.done_bytes) / speed if speed > 0 and self.total else None
        self.progress.emit({"done": self.done_bytes, "total": self.total, "speed": speed,
                            "remain": remain, "current": self.current,
                            "files_done": self.files_done, "files_total": self.files_total,
                            "_wid": id(self)})

    def _ask(self, src, dst):
        if self.apply_all:
            return self.apply_all
        self._answer.clear()
        self.conflict.emit(src, dst)
        self._answer.wait()
        if self._cancel:
            raise Cancelled()
        return self.answer

    def _scan(self, paths):
        total, count = 0, 0
        for p in paths:
            if os.path.isdir(p) and not os.path.islink(p):
                for root, dirs, files in os.walk(p):
                    for f in files:
                        try:
                            total += os.lstat(os.path.join(root, f)).st_size
                        except OSError:
                            pass
                        count += 1
                    if self._cancel:
                        raise Cancelled()
            else:
                try:
                    total += os.lstat(p).st_size
                except OSError:
                    pass
                count += 1
        return total, count

    def run(self):
        try:
            getattr(self, "_run_" + self.kind)()
        except Cancelled:
            self.result["cancelled"] = True
        except Exception as e:  # noqa
            self.result["errors"].append(str(e))
            self.error.emit(str(e))
        self._emit(force=True)
        self.done.emit(self.result)

    # --- копирование/перемещение ---
    def _target_for(self, src, dest_dir):
        name = os.path.basename(src.rstrip("/"))
        dst = os.path.join(dest_dir, name)
        if os.path.abspath(src) == os.path.abspath(dst):
            if self.kind == "move":
                return None
            return os.path.join(dest_dir, unique_name(dest_dir, self._copy_name(name, dest_dir)))
        if os.path.lexists(dst):
            ans = self._ask(src, dst)
            if ans == "skip":
                return None
            if ans == "rename":
                return os.path.join(dest_dir, unique_name(dest_dir, name))
            if ans == "replace":
                if os.path.isdir(dst) and os.path.isdir(src) and not os.path.islink(dst):
                    return dst  # слияние папок
                try:
                    if os.path.isdir(dst) and not os.path.islink(dst):
                        shutil.rmtree(dst)
                    else:
                        os.remove(dst)
                except OSError as e:
                    self.result["errors"].append(str(e))
                    return None
        return dst

    @staticmethod
    def _copy_name(name, dest_dir):
        base, ext = os.path.splitext(name)
        return tr('{0} (копия){1}').format(base, ext)

    def _copy_file(self, src, dst):
        self.current = os.path.basename(src)
        if os.path.islink(src):
            if os.path.lexists(dst):
                os.remove(dst)
            os.symlink(os.readlink(src), dst)
            self.files_done += 1
            return
        with open(src, "rb") as fi, open(dst, "wb") as fo:
            while True:
                self._check()
                buf = fi.read(CHUNK)
                if not buf:
                    break
                fo.write(buf)
                self.done_bytes += len(buf)
                self._emit()
        try:
            shutil.copystat(src, dst)
        except OSError:
            pass
        self.files_done += 1
        self._emit()

    def _copy_tree(self, src, dst):
        if os.path.islink(src) or not os.path.isdir(src):
            try:
                self._copy_file(src, dst)
            except Cancelled:
                try:
                    os.remove(dst)
                except OSError:
                    pass
                raise
            except OSError as e:
                self.result["errors"].append(f"{src}: {e.strerror or e}")
            return
        os.makedirs(dst, exist_ok=True)
        try:
            entries = os.listdir(src)
        except OSError as e:
            self.result["errors"].append(f"{src}: {e.strerror or e}")
            return
        for name in entries:
            self._check()
            s, d = os.path.join(src, name), os.path.join(dst, name)
            if os.path.lexists(d) and not (os.path.isdir(d) and os.path.isdir(s)):
                ans = self._ask(s, d)
                if ans == "skip":
                    continue
                if ans == "rename":
                    d = os.path.join(dst, unique_name(dst, name))
            self._copy_tree(s, d)
        try:
            shutil.copystat(src, dst)
        except OSError:
            pass

    def _run_copy(self):
        self.total, self.files_total = self._scan(self.sources)
        self._emit(force=True)
        for src in self.sources:
            self._check()
            d_abs, s_abs = os.path.abspath(self.dest), os.path.abspath(src)
            if os.path.isdir(src) and not os.path.islink(src) and \
                    (d_abs == s_abs or d_abs.startswith(s_abs + os.sep)):
                self.result["errors"].append(tr('Нельзя скопировать «{0}» внутрь самой себя').format(src))
                continue
            dst = self._target_for(src, self.dest)
            if not dst:
                continue
            self._copy_tree(src, dst)
            self.result["created"].append(dst)
            self.result["pairs"].append((src, dst))

    def _run_move(self):
        self.files_total = len(self.sources)
        slow = []
        for src in self.sources:
            self._check()
            if os.path.isdir(src) and (os.path.abspath(self.dest) == os.path.abspath(src) or
                                       os.path.abspath(self.dest).startswith(os.path.abspath(src) + os.sep)):
                self.result["errors"].append(tr('Нельзя переместить «{0}» внутрь самой себя').format(src))
                continue
            dst = self._target_for(src, self.dest)
            if not dst:
                continue
            try:
                if os.path.isdir(dst) and os.path.isdir(src) and os.path.exists(dst) and dst != src:
                    raise OSError(18, "merge")  # слияние — через копирование
                os.rename(src, dst)
                tags.store().moved(src, dst)
                self.result["pairs"].append((src, dst))
                self.files_done += 1
                self.current = os.path.basename(src)
                self._emit()
            except OSError as e:
                if e.errno == 18:   # EXDEV — другой диск
                    slow.append((src, dst))
                else:
                    self.result["errors"].append(f"{src}: {e.strerror or e}")
        if slow:
            self.total, self.files_total = self._scan([s for s, _ in slow])
            self.files_done = 0
            for src, dst in slow:
                self._copy_tree(src, dst)
                self._check()
                try:
                    if os.path.isdir(src) and not os.path.islink(src):
                        shutil.rmtree(src)
                    else:
                        os.remove(src)
                    tags.store().moved(src, dst)
                    self.result["pairs"].append((src, dst))
                except OSError as e:
                    self.result["errors"].append(f"{src}: {e.strerror or e}")

    def _run_trash(self):
        self.files_total = len(self.sources)
        for src in self.sources:
            self._check()
            self.current = os.path.basename(src)
            try:
                from .netmounts import place_for_path
                if place_for_path(src):
                    # облако: удаляем через rclone — файл уходит в корзину самого сервиса
                    # (MEGA, Google, Яндекс…), а не скачивается в локальную корзину
                    if os.path.isdir(src) and not os.path.islink(src):
                        shutil.rmtree(src)
                    else:
                        os.remove(src)
                    self.result.setdefault("cloud_trashed", []).append(src)
                    tags.store().removed(src)
                    self.files_done += 1
                    self._emit()
                    continue
                tdir, name = move_to_trash(src)
                self.result["trashed"].append((src, os.path.join(tdir, "files", name)))
                tags.store().removed(src)
            except OSError as e:
                self.result["errors"].append(f"{src}: {e.strerror or e}")
            self.files_done += 1
            self._emit()

    def _run_delete(self):
        self.files_total = len(self.sources)
        for src in self.sources:
            self._check()
            self.current = os.path.basename(src)
            try:
                if os.path.isdir(src) and not os.path.islink(src):
                    shutil.rmtree(src, onerror=_force_rm)
                else:
                    os.remove(src)
                tags.store().removed(src)
                # удаление из корзины: убрать .trashinfo
                tinfo = os.path.join(os.path.dirname(os.path.dirname(src)), "info",
                                     os.path.basename(src) + ".trashinfo")
                if os.path.exists(tinfo):
                    os.remove(tinfo)
            except OSError as e:
                self.result["errors"].append(f"{src}: {e.strerror or e}")
            self.files_done += 1
            self._emit()

    def _run_compress(self):
        out = self.extra["output"]
        self.total, self.files_total = self._scan(self.sources)
        base_dir = os.path.dirname(self.sources[0])
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
            for src in self.sources:
                if os.path.isdir(src) and not os.path.islink(src):
                    for root, dirs, files in os.walk(src):
                        rel_root = os.path.relpath(root, base_dir)
                        if not files and not dirs:
                            zf.write(root, rel_root + "/")
                        for f in files:
                            self._check()
                            fp = os.path.join(root, f)
                            self.current = f
                            try:
                                zf.write(fp, os.path.join(rel_root, f))
                                self.done_bytes += os.lstat(fp).st_size
                            except OSError as e:
                                self.result["errors"].append(f"{fp}: {e}")
                            self.files_done += 1
                            self._emit()
                else:
                    self._check()
                    self.current = os.path.basename(src)
                    zf.write(src, os.path.relpath(src, base_dir))
                    self.done_bytes += os.lstat(src).st_size
                    self.files_done += 1
                    self._emit()
        self.result["created"].append(out)

    def _run_extract(self):
        for src in self.sources:
            self._check()
            name = os.path.basename(src)
            stem = name
            for ext in (".tar.gz", ".tar.bz2", ".tar.xz", ".tar.zst", ".tgz", ".tbz2", ".txz", ".zip", ".tar",
                        ".7z", ".rar", ".iso"):
                if stem.lower().endswith(ext):
                    stem = stem[: -len(ext)]
                    break
            target = os.path.join(self.dest, unique_name(self.dest, stem))
            os.makedirs(target)
            self.result["created"].append(target)
            if name.lower().endswith(".zip"):
                with zipfile.ZipFile(src) as zf:
                    members = zf.infolist()
                    self.total += sum(m.file_size for m in members)
                    self.files_total += len(members)
                    for m in members:
                        self._check()
                        dest_path = os.path.realpath(os.path.join(target, m.filename))
                        if not dest_path.startswith(os.path.realpath(target) + os.sep) and \
                                dest_path != os.path.realpath(target):
                            continue  # защита от выхода за пределы папки
                        self.current = m.filename
                        zf.extract(m, target)
                        self.done_bytes += m.file_size
                        self.files_done += 1
                        self._emit()
            elif not tarfile.is_tarfile(src):
                # 7z, RAR, ISO и прочее — внешней программой (7z или bsdtar из libarchive)
                self.current = name
                self.files_total += 1
                self._emit()
                tool = shutil.which("7z") or shutil.which("7zz") or shutil.which("7za")
                if tool:
                    cmd = [tool, "x", "-y", "-bd", f"-o{target}", "--", src]
                elif shutil.which("bsdtar"):
                    cmd = ["bsdtar", "-xf", src, "-C", target]
                else:
                    raise OSError(tr('Для этого архива нужна программа 7-Zip: sudo apt install 7zip'))
                import subprocess as _sp
                p = _sp.Popen(cmd, stdout=_sp.DEVNULL, stderr=_sp.PIPE, stdin=_sp.DEVNULL)
                while p.poll() is None:
                    if self._cancel:
                        p.kill()
                        raise Cancelled()
                    time.sleep(0.2)
                if p.returncode != 0:
                    err = (p.stderr.read() or b"").decode(errors="ignore").strip().splitlines()
                    raise OSError(err[-1] if err else f"{os.path.basename(cmd[0])}: {p.returncode}")
                self.files_done += 1
                self._emit()
            else:
                with tarfile.open(src) as tf:
                    members = tf.getmembers()
                    self.total += sum(m.size for m in members)
                    self.files_total += len(members)
                    for m in members:
                        self._check()
                        dest_path = os.path.realpath(os.path.join(target, m.name))
                        if not dest_path.startswith(os.path.realpath(target) + os.sep) and \
                                dest_path != os.path.realpath(target):
                            continue
                        if m.issym() or m.islnk() or m.isdev():
                            continue
                        self.current = m.name
                        if hasattr(tarfile, "data_filter"):
                            tf.extract(m, target, filter="data")
                        else:
                            tf.extract(m, target)
                        self.done_bytes += m.size
                        self.files_done += 1
                        self._emit()
            # если внутри одна папка — поднимаем её на уровень выше
            inner = os.listdir(target)
            if len(inner) == 1 and os.path.isdir(os.path.join(target, inner[0])):
                single = os.path.join(target, inner[0])
                final = os.path.join(self.dest, unique_name(self.dest, inner[0]))
                tmp = target + ".__tmp__"
                os.rename(single, tmp)
                os.rmdir(target)
                final = os.path.join(self.dest, unique_name(self.dest, inner[0]))
                os.rename(tmp, final)
                self.result["created"][-1] = final


# ---------------- Окно прогресса ----------------

TITLES = {"copy": tr('Копирование'), "move": tr('Перемещение'), "trash": tr('Перемещение в корзину'),
          "delete": tr('Удаление'), "compress": tr('Сжатие'), "extract": tr('Распаковка')}


class ConflictDialog(CsdDialog):
    def __init__(self, src, dst, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr('Файл уже существует'))
        self.choice = "skip"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(10)
        t = QLabel(tr('<b>В папке назначения уже есть «{0}»</b>').format(os.path.basename(dst)))
        t.setWordWrap(True)
        lay.addWidget(t)

        def describe(p):
            try:
                st = os.stat(p)
                kind = tr('Папка') if os.path.isdir(p) else human_size(st.st_size)
                return tr('{0}, изменён {1:%d.%m.%Y %H:%M}').format(kind, datetime.fromtimestamp(st.st_mtime))
            except OSError:
                return ""
        info = QLabel(tr('Новый: {0}<br>Существующий: {1}').format(describe(src), describe(dst)))
        info.setObjectName("Muted")
        lay.addWidget(info)
        self.all = QCheckBox(tr('Применить ко всем конфликтам'))
        lay.addWidget(self.all)
        row = QHBoxLayout()
        row.addStretch()
        for key, label in (("skip", tr('Пропустить')), ("rename", tr('Сохранить оба')),
                           ("replace", tr('Заменить') if not os.path.isdir(dst) else tr('Объединить'))):
            b = QPushButton(label)
            if key == "rename":
                b.setObjectName("Primary")
            b.clicked.connect(lambda _=False, k=key: self._pick(k))
            row.addWidget(b)
        cancel = QPushButton(tr('Отмена'))
        cancel.clicked.connect(lambda: self._pick("cancel"))
        row.insertWidget(0, cancel)
        lay.addLayout(row)

    def _pick(self, k):
        self.choice = k
        self.accept()


class ProgressDialog(CsdDialog):
    """Окно операции: анимация потока файлов, крупный процент, плитки с цифрами, график скорости."""

    def __init__(self, worker, parent=None, dest=None):
        super().__init__(parent)
        from .progressui import FlowScene, SpeedGraph, StatTile, ProgressBarSmooth, place_names
        self.worker = worker
        self.setWindowTitle(TITLES.get(worker.kind, tr('Операция')))
        self.setMinimumWidth(540)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 14, 20, 16)
        lay.setSpacing(10)
        n = len(worker.sources)
        src_name, dst_name = place_names(worker.kind, worker.sources, dest)
        self.title = QLabel(f"<span style='font-weight:500'>{TITLES.get(worker.kind, '')}</span> · {items_text(n)}")
        lay.addWidget(self.title)
        self.scene = FlowScene(worker.kind, src_name, dst_name)
        lay.addWidget(self.scene)
        head = QHBoxLayout()
        self.percent = QLabel("0%")
        self.percent.setStyleSheet("font-size: 30px; font-weight: 300;")
        head.addWidget(self.percent)
        head.addStretch()
        self.state = QLabel(tr('Подготовка…'))
        self.state.setObjectName("Muted")
        head.addWidget(self.state, 0, Qt.AlignBottom)
        lay.addLayout(head)
        self.bar = ProgressBarSmooth()
        lay.addWidget(self.bar)
        tiles = QHBoxLayout()
        tiles.setSpacing(8)
        self.t_speed = StatTile(tr('Скорость'))
        self.t_left = StatTile(tr('Осталось'))
        self.t_done = StatTile(tr('Обработано'))
        self.t_files = StatTile(tr('Файлы'))
        for t in (self.t_speed, self.t_left, self.t_done, self.t_files):
            tiles.addWidget(t, 1)
        lay.addLayout(tiles)
        self.graph = SpeedGraph()
        lay.addWidget(self.graph)
        self.current = QLabel("")
        self.current.setObjectName("Muted")
        lay.addWidget(self.current)
        row = QHBoxLayout()
        row.addStretch()
        self.pause_btn = QPushButton(tr('Пауза'))
        self.pause_btn.setCheckable(True)
        self.pause_btn.toggled.connect(self._toggle_pause)
        self.cancel_btn = QPushButton(tr('Отмена'))
        self.cancel_btn.clicked.connect(self._cancel)
        row.addWidget(self.pause_btn)
        row.addWidget(self.cancel_btn)
        lay.addLayout(row)
        self._prev = None        # (время, байты) — для мгновенной скорости
        self._inst = 0.0
        self._peak = 1.0
        worker.progress.connect(self.on_progress)
        worker.conflict.connect(self.on_conflict)

    def _set_paused(self, p):
        for w in (self.scene, self.bar, self.graph):
            w.paused = p
        self.graph.update()

    def _toggle_pause(self, p):
        self.worker.set_paused(p)
        self._set_paused(p)
        self.pause_btn.setText(tr('Продолжить') if p else tr('Пауза'))
        self.state.setText(tr('На паузе') if p else "")

    def _cancel(self):
        self.worker.cancel()
        self.cancel_btn.setEnabled(False)

    def on_progress(self, d):
        import time as _t
        total = d["total"]
        if total:
            frac = min(1.0, d["done"] / total)
        elif d["files_total"]:
            frac = d["files_done"] / d["files_total"]
        else:
            frac = 0
        # мгновенная скорость (сглаженная), а не средняя с начала — график живой, как в Windows
        now = _t.monotonic()
        if self._prev is not None and now - self._prev[0] >= 0.15:
            inst = max(0.0, (d["done"] - self._prev[1]) / (now - self._prev[0]))
            self._inst = inst if self._inst == 0 else self._inst * 0.6 + inst * 0.4
            self._prev = (now, d["done"])
        elif self._prev is None:
            self._prev = (now, d["done"])
            self._inst = d["speed"]
        speed = self._inst or d["speed"]
        self._peak = max(self._peak * 0.997, speed, 1.0)
        paused = self.pause_btn.isChecked()
        self.scene.set_state(frac, min(1.0, speed / self._peak) if total else 0.5, paused)
        self.bar.frac = frac
        if total:
            self.graph.add(frac, speed)
        self.graph.setVisible(bool(total))
        self.percent.setText(f"{int(frac * 100)}%")
        from .progressui import fmt_time
        self.t_speed.value.setText(tr('{0}/с').format(human_size(speed)) if total and speed > 0 else "—")
        self.t_left.value.setText(fmt_time(d["remain"]) if total and d["remain"] is not None else "—")
        self.t_done.value.setText(tr('{0} из {1}').format(human_size(d['done']), human_size(total)) if total else "—")
        self.t_files.value.setText(f"{d['files_done']} / {d['files_total']}" if d["files_total"] else "—")
        if not paused:
            self.state.setText("")
        cur = d["current"]
        fm = self.current.fontMetrics()
        self.current.setText(fm.elidedText(os.path.basename(cur) or cur, Qt.ElideMiddle, 500))

    def finish(self, ok=True):
        """Галочка и полная папка — короткий финал перед закрытием."""
        self.scene.finish()
        self.bar.frac = 1.0
        self.percent.setText("100%")
        self.state.setText(tr('Готово'))
        self.pause_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)

    in_conflict = False

    def on_conflict(self, src, dst):
        # окно прогресса ещё не показано (короткие операции его не показывают первые 0,4 с) —
        # тогда вопрос привязываем к главному окну, а прогресс не показываем, пока вопрос открыт:
        # иначе прогресс открывался поверх вопроса и закрыть копирование было нельзя
        self.in_conflict = True
        owner = self if self.isVisible() else self.parentWidget()
        dlg = ConflictDialog(src, dst, owner)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        dlg.exec()
        self.in_conflict = False
        if dlg.choice == "cancel":
            self.worker.cancel()
        else:
            self.worker.resolve(dlg.choice, dlg.all.isChecked())

    def closeEvent(self, e):
        self.worker.cancel()
        e.accept()


class _NoWorker:
    """Заглушка после завершения: закрытие окна-финала ничего не отменяет."""
    def cancel(self):
        pass

    def set_paused(self, _p):
        pass


class FileOps(QObject):
    """Запуск операций и стек отмены (Ctrl+Z)."""
    finished = Signal(object)
    queueChanged = Signal()
    activity = Signal(object)   # (общий прогресс 0..1 или None, число операций)
    dirsBusy = Signal(object, bool)   # папки, где идёт операция; True — началась, False — закончилась

    def __init__(self, parent_window):
        super().__init__()
        self.win = parent_window
        self.running = []
        self.queue = []
        self.undo_stack = []

    QUEUE_KINDS = ("copy", "move", "extract", "compress")

    def start(self, kind, sources, dest=None, extra=None, record=True):
        sources = [s for s in sources if s]
        if not sources:
            return
        worker = Worker(kind, sources, dest, extra)
        busy = set()
        if dest and os.path.isdir(dest):
            busy.add(os.path.normpath(dest))
        if kind in ("move", "trash", "delete"):
            busy |= {os.path.normpath(os.path.dirname(s.rstrip("/"))) for s in sources}
        worker.busy_dirs = sorted(busy)
        job = {"worker": worker, "record": record, "frac": 0.0, "kind": kind, "dest": dest,
               "devs": self._devices(sources, dest), "state": "queued"}
        # тяжёлые операции на одном и том же диске выполняются по очереди: так быстрее
        # (диск не прыгает между файлами) и окна операций не мешают друг другу
        if kind in self.QUEUE_KINDS and self._conflicts(job):
            self.queue.append(job)
            pos = len(self.queue)
            try:
                self.win.toast(tr('{0}: в очереди ({1}-я). Список операций — значок на панели.').format(
                    TITLES.get(kind, kind), pos))
            except Exception:
                pass
            self.queueChanged.emit()
            self.activity.emit(self.overall())
            return
        self._launch(job)

    @staticmethod
    def _devices(sources, dest):
        devs = set()
        for p in ([dest] if dest else []) + list(sources[:50]):
            try:
                devs.add(os.stat(p if os.path.isdir(p) else os.path.dirname(p.rstrip("/")) or "/").st_dev)
            except OSError:
                pass
        return devs

    def _conflicts(self, job):
        return any(j["kind"] in self.QUEUE_KINDS and (j["devs"] & job["devs"]) for j in self.running)

    def _launch(self, job):
        worker = job["worker"]
        job["state"] = "running"
        self.dirsBusy.emit(worker.busy_dirs, True)
        thread = QThread()
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        dlg = ProgressDialog(worker, self.win, job["dest"])
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: self._show_progress(worker, dlg, timer))
        timer.start(400)  # короткие операции без мелькания окна
        worker.done.connect(self._on_done)
        worker.progress.connect(self._on_progress)
        job.update({"thread": thread, "dlg": dlg, "timer": timer})
        self.running.append(job)
        self.activity.emit(self.overall())
        self.queueChanged.emit()
        thread.start()

    def _pump(self):
        """Запустить из очереди всё, что больше ни с чем не пересекается."""
        for job in list(self.queue):
            if not self._conflicts(job):
                self.queue.remove(job)
                self._launch(job)

    # ---- управление очередью (окно «Операции») ----
    def jobs(self):
        return list(self.running) + list(self.queue)

    def run_now(self, job):
        if job in self.queue:
            self.queue.remove(job)
            self._launch(job)

    def move_in_queue(self, job, delta):
        if job in self.queue:
            i = self.queue.index(job)
            j = max(0, min(len(self.queue) - 1, i + delta))
            self.queue.insert(j, self.queue.pop(i))
            self.queueChanged.emit()

    def cancel_job(self, job):
        if job in self.queue:
            self.queue.remove(job)
            self.queueChanged.emit()
            self.activity.emit(self.overall())
        elif job in self.running:
            job["worker"].cancel()

    def pause_job(self, job, paused):
        if job in self.running:
            job["paused"] = paused
            dlg = job.get("dlg")
            if dlg is not None and hasattr(dlg, "pause_btn") and dlg.pause_btn.isEnabled():
                dlg.pause_btn.setChecked(paused)      # окно операции само поставит паузу
            else:
                job["worker"].set_paused(paused)
            self.queueChanged.emit()

    def pause_all(self, paused):
        for j in list(self.running):
            self.pause_job(j, paused)

    @staticmethod
    def _show_progress(worker, dlg, timer):
        if worker.result.get("_finished"):
            return
        if getattr(dlg, "in_conflict", False):
            timer.start(400)      # спросим позже — сейчас открыт вопрос о замене файла
            return
        dlg.show()

    def _on_progress(self, d):
        wid = d.get("_wid")
        for j in self.running:
            if wid is None or wid == id(j["worker"]):
                if d.get("total"):
                    j["frac"] = min(1.0, d["done"] / d["total"])
                elif d.get("files_total"):
                    j["frac"] = d["files_done"] / d["files_total"]
                if wid is not None:
                    break
        self.activity.emit(self.overall())

    def overall(self):
        jobs = self.running + self.queue
        if not jobs:
            return (None, 0)
        return (sum(j["frac"] for j in jobs) / len(jobs), len(jobs))

    def _on_done(self, result):
        job = None
        for j in self.running:
            if result.get("_wid") == id(j["worker"]):
                job = j
                break
        if job is None:
            return
        self.running.remove(job)
        result["_finished"] = True
        self.dirsBusy.emit(getattr(job["worker"], "busy_dirs", []), False)
        job["timer"].stop()
        dlg = job["dlg"]
        if dlg.isVisible() and not result.get("cancelled") and not result.get("errors"):
            # короткий финал: галочка над папкой, затем окно закрывается само
            dlg.finish()
            dlg.worker = _NoWorker()
            QTimer.singleShot(900, dlg.hide)
            QTimer.singleShot(950, dlg.deleteLater)
        else:
            dlg.hide()
            dlg.deleteLater()
        job["thread"].quit()
        job["thread"].wait()
        job["worker"].deleteLater()
        self.activity.emit(self.overall())
        job["thread"].deleteLater()
        self.queueChanged.emit()
        QTimer.singleShot(0, self._pump)
        if job["record"] and not result.get("cancelled"):
            self._record(result)
        errs = result.get("errors")
        if errs:
            csd.warning(self.win, tr('Не всё получилось'),
                                tr('Некоторые элементы не обработаны:\n\n') + "\n".join(errs[:12]) +
                                ("\n…" if len(errs) > 12 else ""))
        self.finished.emit(result)

    def _record(self, r):
        k = r["kind"]
        if k == "move" and r["pairs"]:
            self.undo_stack.append(("move", r["pairs"]))
        elif k == "copy" and r["created"]:
            self.undo_stack.append(("created", r["created"]))
        elif k == "trash" and r["trashed"]:
            self.undo_stack.append(("trash", r["trashed"]))
        elif k in ("compress", "extract") and r["created"]:
            self.undo_stack.append(("created", r["created"]))
        self.undo_stack = self.undo_stack[-50:]

    def record(self, entry):
        self.undo_stack.append(entry)

    def can_undo(self):
        return bool(self.undo_stack)

    def undo(self):
        if not self.undo_stack:
            return None
        kind, data = self.undo_stack.pop()
        if kind == "rename":
            old, new = data
            if os.path.exists(new) and not os.path.exists(old):
                os.rename(new, old)
                tags.store().moved(new, old)
            return tr('Переименование отменено')
        if kind == "rename_batch":
            # обратно в два шага: имена могли меняться местами
            tmp, n = [], 0
            for old, new in data:
                if os.path.exists(new):
                    t = new + ".__undo_tmp__"
                    try:
                        os.rename(new, t)
                        tmp.append((t, new, old))
                    except OSError:
                        pass
            for t, new, old in tmp:
                try:
                    if os.path.exists(old):
                        os.rename(t, new)       # место занято — оставляем как было
                        continue
                    os.rename(t, old)
                    tags.store().moved(new, old)
                    n += 1
                except OSError:
                    pass
            return tr('Отменено переименование: {0}').format(n)
        if kind == "move":
            by_dir = {}
            for src, dst in data:
                by_dir.setdefault(os.path.dirname(src), []).append(dst)
            for d, items in by_dir.items():
                self.start("move", items, d, record=False)
            return tr('Перемещение отменено')
        if kind == "created":
            self.start("trash", [p for p in data if os.path.exists(p)], record=False)
            return tr('Созданные элементы перемещены в корзину')
        if kind == "trash":
            n = 0
            for orig, trashed in data:
                try:
                    restore_from_trash(trashed)
                    n += 1
                except OSError:
                    pass
            return tr('Восстановлено из корзины: {0}').format(n)
        return None
