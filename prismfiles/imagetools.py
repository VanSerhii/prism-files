# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Действия с картинками из контекстного меню — сразу для многих файлов.

Повернуть (сам файл), уменьшить и сменить формат (рядом создаётся копия, оригинал не трогаем),
убрать сведения о месте съёмки и прочие метаданные. Работает через ImageMagick (точнее и
сохраняет качество); без него поворот, уменьшение и смена формата делаются средствами Qt.
"""
import os
import shutil
import subprocess

from .i18n import tr
from .utils import unique_name

RASTER = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif", ".avif", ".gif", ".jxl")
FORMATS = (("jpg", "JPG"), ("png", "PNG"), ("webp", "WebP"))
SIZES = ((3840, "3840 px (4K)"), (1920, "1920 px (Full HD)"), (1280, "1280 px"), (800, "800 px"))


def is_image(path):
    return bool(path) and path.lower().endswith(RASTER) and os.path.isfile(path)


def magick():
    """ImageMagick 7 («magick») или 6 («convert»/«mogrify»)."""
    if shutil.which("magick"):
        return ["magick"], ["magick", "mogrify"]
    if shutil.which("convert") and shutil.which("mogrify"):
        return ["convert"], ["mogrify"]
    return None, None


def _out_path(src, suffix, ext=None):
    d = os.path.dirname(src)
    base, e = os.path.splitext(os.path.basename(src))
    return os.path.join(d, unique_name(d, f"{base}{suffix}.{ext or e.lstrip('.').lower()}"))


def _qt_save(img, path, ext):
    q = 92 if ext in ("jpg", "jpeg", "webp") else -1
    if ext in ("jpg", "jpeg") and img.hasAlphaChannel():
        from PySide6.QtGui import QImage
        from PySide6.QtCore import Qt
        bg = QImage(img.size(), QImage.Format_RGB32)
        bg.fill(Qt.white)
        from PySide6.QtGui import QPainter
        p = QPainter(bg)
        p.drawImage(0, 0, img)
        p.end()
        img = bg
    return img.save(path, None, q)


def _qt_load(path):
    from PySide6.QtGui import QImageReader
    r = QImageReader(path)
    r.setAutoTransform(True)
    return r.read()


def rotate(paths, degrees):
    """Повернуть на 90° вправо (90) или влево (-90). Меняет сам файл."""
    conv, mog = magick()
    done, errors = 0, []
    for p in paths:
        try:
            if mog:
                r = subprocess.run(mog + ["-auto-orient", "-rotate", str(degrees), p], capture_output=True, text=True,
                                   timeout=120)
                if r.returncode != 0:
                    raise OSError(r.stderr.strip()[-200:])
            else:
                from PySide6.QtGui import QTransform
                img = _qt_load(p)
                if img.isNull():
                    raise OSError(tr('формат не поддерживается'))
                img = img.transformed(QTransform().rotate(degrees))
                if not _qt_save(img, p, os.path.splitext(p)[1].lstrip(".").lower()):
                    raise OSError(tr('не удалось сохранить'))
            done += 1
        except Exception as e:  # noqa: BLE001
            errors.append(f"{os.path.basename(p)}: {e}")
    return done, errors, []


def resize(paths, max_side):
    """Уменьшить так, чтобы большая сторона была не больше max_side. Создаёт копии «имя (1920px)»."""
    conv, _mog = magick()
    done, errors, created = 0, [], []
    for p in paths:
        try:
            out = _out_path(p, f" ({max_side}px)")
            if conv:
                r = subprocess.run(conv + [p, "-auto-orient", "-resize", f"{max_side}x{max_side}>", out],
                                   capture_output=True, text=True, timeout=180)
                if r.returncode != 0:
                    raise OSError(r.stderr.strip()[-200:])
            else:
                from PySide6.QtCore import Qt
                img = _qt_load(p)
                if img.isNull():
                    raise OSError(tr('формат не поддерживается'))
                if max(img.width(), img.height()) > max_side:
                    img = img.scaled(max_side, max_side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                if not _qt_save(img, out, os.path.splitext(out)[1].lstrip(".").lower()):
                    raise OSError(tr('не удалось сохранить'))
            created.append(out)
            done += 1
        except Exception as e:  # noqa: BLE001
            errors.append(f"{os.path.basename(p)}: {e}")
    return done, errors, created


def convert(paths, ext):
    """Сохранить копию в другом формате (HEIC/WebP/PNG → JPG и т. п.)."""
    conv, _mog = magick()
    done, errors, created = 0, [], []
    for p in paths:
        try:
            if p.lower().endswith("." + ext) or (ext == "jpg" and p.lower().endswith(".jpeg")):
                continue
            out = _out_path(p, "", ext)
            if conv:
                args = conv + [p + ("[0]" if p.lower().endswith(".gif") else ""), "-auto-orient"]
                if ext == "jpg":
                    args += ["-background", "white", "-flatten", "-quality", "92"]
                r = subprocess.run(args + [out], capture_output=True, text=True, timeout=180)
                if r.returncode != 0:
                    raise OSError(r.stderr.strip()[-200:])
            else:
                img = _qt_load(p)
                if img.isNull():
                    raise OSError(tr('формат не поддерживается — установите ImageMagick'))
                if not _qt_save(img, out, ext):
                    raise OSError(tr('не удалось сохранить'))
            created.append(out)
            done += 1
        except Exception as e:  # noqa: BLE001
            errors.append(f"{os.path.basename(p)}: {e}")
    return done, errors, created


def strip_metadata(paths):
    """Убрать место съёмки (GPS), модель камеры и прочие сведения. Картинку сначала разворачиваем
    по метке ориентации — иначе после очистки фото могло бы лечь набок."""
    _conv, mog = magick()
    if not mog:
        return 0, [tr('Нужна программа ImageMagick: sudo apt install imagemagick')], []
    done, errors = 0, []
    for p in paths:
        try:
            r = subprocess.run(mog + ["-auto-orient", "-strip", p], capture_output=True, text=True, timeout=120)
            if r.returncode != 0:
                raise OSError(r.stderr.strip()[-200:])
            done += 1
        except Exception as e:  # noqa: BLE001
            errors.append(f"{os.path.basename(p)}: {e}")
    return done, errors, []


def has_gps(path):
    """Есть ли в фото координаты (быстро, по EXIF JPEG)."""
    try:
        with open(path, "rb") as f:
            head = f.read(128 * 1024)
        return b"GPS" in head and b"Exif" in head
    except OSError:
        return False
