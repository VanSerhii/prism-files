# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Фоновая генерация миниатюр: изображения, видео (ffmpegthumbnailer), PDF (pdftoppm)
и готовые миниатюры из системного кэша ~/.cache/thumbnails."""
import hashlib
import os
import shutil
import subprocess
import urllib.parse

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, QSize, Qt
from PySide6.QtGui import QImage, QImageReader, QPixmap

CACHE_DIR = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")),
                         "prism-files", "thumbs")
os.makedirs(CACHE_DIR, exist_ok=True)
SYS_THUMBS = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "thumbnails")

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg", ".ico", ".tif", ".tiff",
             ".ppm", ".pgm", ".xpm", ".avif", ".heic", ".jxl"}
VIDEO_EXT = {".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v", ".wmv", ".flv", ".mpg", ".mpeg", ".3gp", ".ts"}
PDF_EXT = {".pdf"}
MAX_IMAGE_BYTES = 80 * 1024 * 1024

HAS_FFMPEGTHUMB = shutil.which("ffmpegthumbnailer") is not None
HAS_FFMPEG = shutil.which("ffmpeg") is not None
HAS_PDFTOPPM = shutil.which("pdftoppm") is not None


def ext_of(path):
    return os.path.splitext(path)[1].lower()


def can_thumbnail(path):
    e = ext_of(path)
    return (e in IMAGE_EXT or (e in VIDEO_EXT and (HAS_FFMPEGTHUMB or HAS_FFMPEG))
            or (e in PDF_EXT and HAS_PDFTOPPM) or _system_thumb(path) is not None)


def _system_thumb(path):
    uri = "file://" + urllib.parse.quote(path)
    h = hashlib.md5(uri.encode()).hexdigest() + ".png"
    for sub in ("x-large", "large", "normal"):
        p = os.path.join(SYS_THUMBS, sub, h)
        if os.path.exists(p):
            return p
    return None


def _cache_path(path, mtime):
    h = hashlib.md5(f"{path}:{mtime}".encode()).hexdigest()
    return os.path.join(CACHE_DIR, h + ".png")


def load_image_scaled(path, size, slow=False):
    if slow:
        # облако/NAS: файл читает Python (на время чтения он отпускает GIL), а Qt разбирает картинку
        # уже из памяти — иначе долгое чтение внутри Qt держит GIL и замирает всё окно
        from PySide6.QtCore import QBuffer, QByteArray
        try:
            with open(path, "rb") as f:
                data = f.read(MAX_IMAGE_BYTES + 1)
        except OSError:
            return QImage()
        if len(data) > MAX_IMAGE_BYTES:
            return QImage()
        buf = QBuffer()
        buf.setData(QByteArray(data))
        buf.open(QBuffer.ReadOnly)
        reader = QImageReader(buf)
        reader.setAutoTransform(True)
        s = reader.size()
        if s.isValid() and (s.width() > size or s.height() > size):
            s.scale(size, size, Qt.KeepAspectRatio)
            reader.setScaledSize(s)
        return reader.read()
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    s = reader.size()
    if s.isValid() and (s.width() > size or s.height() > size):
        s.scale(size, size, Qt.KeepAspectRatio)
        reader.setScaledSize(s)
    img = reader.read()
    return img


def make_thumbnail(path, size=256, slow=False):
    try:
        st = os.stat(path)
    except OSError:
        return QImage()
    e = ext_of(path)
    if e in IMAGE_EXT:
        if st.st_size > MAX_IMAGE_BYTES:
            return QImage()
        return load_image_scaled(path, size, slow)
    sys_t = _system_thumb(path)
    if sys_t:
        img = QImage(sys_t)
        if not img.isNull():
            return img
    cp = _cache_path(path, int(st.st_mtime))
    if os.path.exists(cp):
        return QImage(cp)
    try:
        if e in VIDEO_EXT and HAS_FFMPEGTHUMB:
            subprocess.run(["ffmpegthumbnailer", "-i", path, "-o", cp, "-s", str(size), "-f"],
                           capture_output=True, timeout=20)
        elif e in VIDEO_EXT and HAS_FFMPEG:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "3", "-i", path,
                            "-frames:v", "1", "-vf", f"scale={size}:-1", cp],
                           capture_output=True, timeout=20)
            if not os.path.exists(cp):
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-frames:v", "1",
                                "-vf", f"scale={size}:-1", cp], capture_output=True, timeout=20)
        elif e in PDF_EXT and HAS_PDFTOPPM:
            base = cp[:-4]
            subprocess.run(["pdftoppm", "-png", "-singlefile", "-f", "1", "-l", "1",
                            "-scale-to", str(size), path, base], capture_output=True, timeout=20)
    except Exception:
        return QImage()
    if os.path.exists(cp):
        return QImage(cp)
    return QImage()


class _Job(QRunnable):
    def __init__(self, loader, path, size):
        super().__init__()
        self.loader, self.path, self.size = loader, path, size
        self.slow = False
        self.setAutoDelete(True)

    def run(self):
        if self.slow:
            # облако/NAS: эскизы только для картинок разумного размера, иначе качали бы гигабайты
            try:
                big = os.path.getsize(self.path) > 25 * 1024 * 1024
            except OSError:
                big = True
            img = QImage() if big else make_thumbnail(self.path, self.size, slow=True)
        else:
            img = make_thumbnail(self.path, self.size)
        try:
            self.loader.finished.emit(self.path, img)
        except RuntimeError:
            pass


class ThumbnailLoader(QObject):
    finished = Signal(str, QImage)
    ready = Signal(str)

    def __init__(self):
        super().__init__()
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(max(2, min(4, QThreadPool.globalInstance().maxThreadCount())))
        self.net_pool = QThreadPool()   # отдельная очередь для сетевых дисков, чтобы не тормозить локальные
        self.net_pool.setMaxThreadCount(2)
        self.cache = {}
        self.pending = set()
        self.failed = set()
        self.finished.connect(self._on_finished)

    def get(self, path, size=256):
        """Вернуть QPixmap, если готов; иначе поставить в очередь и вернуть None."""
        key = (path, size)
        pm = self.cache.get(key)
        if pm is not None:
            return pm
        if key in self.failed or key in self.pending:
            return None
        from .utils import is_slow_path
        slow = is_slow_path(path)
        if (slow and ext_of(path) not in IMAGE_EXT and _system_thumb(path) is None) or not can_thumbnail(path):
            self.failed.add(key)
            return None
        self.pending.add(key)
        job = _Job(self, path, size)
        job.slow = slow
        (self.net_pool if slow else self.pool).start(job)
        return None

    def _on_finished(self, path, img):
        size = None
        for k in list(self.pending):
            if k[0] == path:
                size = k[1]
                self.pending.discard(k)
                break
        if size is None:
            return
        if img.isNull():
            self.failed.add((path, size))
            return
        if len(self.cache) > 3000:
            self.cache.clear()
        self.cache[(path, size)] = QPixmap.fromImage(img)
        self.ready.emit(path)

    def invalidate(self, path):
        for k in [k for k in self.cache if k[0] == path]:
            del self.cache[k]
        self.failed = {k for k in self.failed if k[0] != path}


_loader = None


def loader():
    global _loader
    if _loader is None:
        _loader = ThumbnailLoader()
    return _loader


def thumb_size_hint():
    return QSize(256, 256)
