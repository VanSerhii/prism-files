# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Быстрый просмотр по пробелу (как в macOS и Deepin).

Картинки (масштаб колесом, перетаскивание, анимация GIF/WebP), PDF по страницам, видео и музыка
(кадр, длительность, разрешение, теги), архивы (список содержимого), папки, текст и Markdown.
Всё тяжёлое читается в фоне — окно не подвисает даже на сетевых дисках.
← → — соседние файлы, PgUp/PgDn — страницы PDF, + / − / 0 — масштаб, пробел или Esc — закрыть.
"""
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import zipfile

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QPainter, QPixmap, QImage, QMovie, QFont
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QToolButton,
                               QStackedWidget, QPlainTextEdit, QTextBrowser, QTreeWidget, QTreeWidgetItem,
                               QHeaderView, QSizePolicy, QGridLayout)

from . import icons, thumbnails
from .csd import CsdDialog
from .i18n import tr
from .utils import human_size, open_path, run_async, items_text, is_slow_path

ANIM_EXT = {".gif", ".webp", ".apng"}
AUDIO_EXT = {".mp3", ".ogg", ".oga", ".opus", ".flac", ".wav", ".m4a", ".aac", ".wma", ".ape", ".alac"}
ARCHIVE_EXT = (".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz", ".tar.zst",
               ".7z", ".rar", ".jar", ".apk", ".cbz", ".epub", ".docx", ".xlsx", ".pptx", ".odt", ".ods")
MD_EXT = {".md", ".markdown"}
OFFICE_EXT = (".doc", ".docx", ".odt", ".rtf", ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp", ".odg",
              ".pps", ".ppsx", ".dotx", ".xlsm", ".docm")


def soffice():
    return shutil.which("soffice") or shutil.which("libreoffice")


def office_to_pdf(path):
    """Документ Office → PDF через LibreOffice (в фоне, с кэшем). Путь к PDF или None."""
    import hashlib
    exe = soffice()
    if not exe:
        return None
    try:
        st = os.stat(path)
    except OSError:
        return None
    cache = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "prism-files", "office")
    os.makedirs(cache, exist_ok=True)
    out = os.path.join(cache, hashlib.md5(f"{path}:{st.st_mtime}:{st.st_size}".encode()).hexdigest() + ".pdf")
    if os.path.exists(out):
        return out
    tmp = tempfile.mkdtemp(prefix="prism-office-")
    # отдельный профиль: иначе, если LibreOffice уже открыт, преобразование молча не выполняется
    profile = "file://" + os.path.join(tempfile.gettempdir(), f"prism-lo-profile-{os.getuid()}")
    try:
        subprocess.run([exe, "--headless", "--norestore", f"-env:UserInstallation={profile}",
                        "--convert-to", "pdf", "--outdir", tmp, path], capture_output=True, timeout=90)
        made = [f for f in os.listdir(tmp) if f.lower().endswith(".pdf")]
        if made:
            shutil.move(os.path.join(tmp, made[0]), out)
            return out
    except Exception:  # noqa: BLE001
        pass
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return None


def _fmt_dur(sec):
    try:
        sec = int(float(sec))
    except (TypeError, ValueError):
        return ""
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def probe_media(path):
    """Сведения о видео/аудио через ffprobe (если установлен)."""
    if not shutil.which("ffprobe"):
        return {}
    try:
        r = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", path],
                           capture_output=True, text=True, timeout=15)
        data = json.loads(r.stdout or "{}")
    except Exception:  # noqa: BLE001
        return {}
    info = {}
    fmt = data.get("format", {})
    if fmt.get("duration"):
        info[tr('Длительность')] = _fmt_dur(fmt["duration"])
    if fmt.get("bit_rate"):
        info[tr('Битрейт')] = f"{int(fmt['bit_rate']) // 1000} kbit/s"
    for st in data.get("streams", []):
        if st.get("codec_type") == "video" and st.get("width") and tr('Разрешение') not in info:
            if st.get("disposition", {}).get("attached_pic"):
                continue
            info[tr('Разрешение')] = f"{st['width']}×{st['height']}"
            info[tr('Видео')] = (st.get("codec_name") or "").upper()
            fr = st.get("avg_frame_rate") or ""
            try:
                a, b = fr.split("/")
                if float(b):
                    info[tr('Кадров/с')] = f"{float(a) / float(b):.3g}"
            except (ValueError, ZeroDivisionError):
                pass
        elif st.get("codec_type") == "audio" and tr('Аудио') not in info:
            ch = st.get("channels")
            info[tr('Аудио')] = " · ".join(x for x in ((st.get("codec_name") or "").upper(),
                                                      f"{int(st['sample_rate']) // 1000} kHz" if st.get("sample_rate") else "",
                                                      {1: "mono", 2: "stereo"}.get(ch, f"{ch} ch" if ch else "")) if x)
    tags = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}
    for key, label in (("title", tr('Название')), ("artist", tr('Исполнитель')), ("album", tr('Альбом')),
                       ("date", tr('Год')), ("genre", tr('Жанр'))):
        if tags.get(key):
            info[label] = tags[key]
    return info


def audio_cover(path):
    """Обложка альбома из файла (если есть)."""
    if not shutil.which("ffmpeg"):
        return QImage()
    out = os.path.join(tempfile.gettempdir(), f"prism-cover-{os.getpid()}.jpg")
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-an", "-frames:v", "1", out],
                       capture_output=True, timeout=15)
        img = QImage(out)
        os.remove(out)
        return img
    except Exception:  # noqa: BLE001
        return QImage()


def pdf_pages(path):
    try:
        r = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=10)
        for line in r.stdout.splitlines():
            if line.startswith("Pages:"):
                return int(line.split()[1])
    except Exception:  # noqa: BLE001
        pass
    return 1


def pdf_page(path, page, width=1400):
    fd, out = tempfile.mkstemp(prefix="prism-pdf-")      # своё имя на каждый вызов: панель и просмотр не мешают друг другу
    os.close(fd)
    os.remove(out)
    try:
        subprocess.run(["pdftoppm", "-png", "-singlefile", "-f", str(page), "-l", str(page),
                        "-scale-to-x", str(width), "-scale-to-y", "-1", path, out],
                       capture_output=True, timeout=30)
        img = QImage(out + ".png")
        os.remove(out + ".png")
        return img
    except Exception:  # noqa: BLE001
        return QImage()


def archive_images(path, limit=6, size=160):
    """Миниатюры первых картинок внутри архива (ZIP/CBZ/EPUB — средствами Python, 7z/RAR — через 7z)."""
    from PySide6.QtCore import Qt as _Qt
    exts = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")
    out = []

    def add(data):
        img = QImage()
        if img.loadFromData(data):
            out.append(img.scaled(size, size, _Qt.KeepAspectRatio, _Qt.SmoothTransformation))
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                for i in z.infolist():
                    if len(out) >= limit:
                        break
                    if not i.is_dir() and i.filename.lower().endswith(exts) and i.file_size < 30 * 1024 * 1024:
                        add(z.read(i))
            return out
        if tarfile.is_tarfile(path) and os.path.getsize(path) < 2 * 1024 ** 3:
            with tarfile.open(path) as t:
                for m in t:
                    if len(out) >= limit:
                        break
                    if m.isfile() and m.name.lower().endswith(exts) and m.size < 30 * 1024 * 1024:
                        f = t.extractfile(m)
                        if f:
                            add(f.read())
            return out
    except Exception:  # noqa: BLE001
        return out
    tool = shutil.which("7z") or shutil.which("7za") or shutil.which("7zz")
    if tool and path.lower().endswith((".7z", ".rar", ".cb7", ".cbr")):
        items, _n = list_archive(path, 400)
        for name, sz in items:
            if len(out) >= limit:
                break
            if sz and name.lower().endswith(exts) and sz < 30 * 1024 * 1024:
                try:
                    r = subprocess.run([tool, "e", "-so", path, name], capture_output=True, timeout=20)
                    if r.returncode == 0:
                        add(r.stdout)
                except Exception:  # noqa: BLE001
                    pass
    return out


def list_archive(path, limit=3000):
    """[(имя, размер или None для папки)] и общее число элементов."""
    items = []
    low = path.lower()
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                infos = z.infolist()
                for i in infos[:limit]:
                    items.append((i.filename, None if i.is_dir() else i.file_size))
                return items, len(infos)
        if tarfile.is_tarfile(path):
            with tarfile.open(path) as t:
                n = 0
                for m in t:
                    n += 1
                    if len(items) < limit:
                        items.append((m.name + ("/" if m.isdir() else ""), None if m.isdir() else m.size))
                return items, n
    except Exception:  # noqa: BLE001
        pass
    tool = shutil.which("7z") or shutil.which("7za") or shutil.which("7zz")
    if tool and low.endswith((".7z", ".rar", ".iso", ".cab")):
        try:
            r = subprocess.run([tool, "l", "-ba", "-slt", path], capture_output=True, text=True, timeout=20)
            name, size, folder = None, None, False
            for line in r.stdout.splitlines() + [""]:
                if line.startswith("Path = "):
                    name = line[7:]
                elif line.startswith("Size = "):
                    size = int(line[7:] or 0)
                elif line.startswith("Folder = "):
                    folder = line[9:].strip() == "+"
                elif not line.strip() and name:
                    items.append((name + ("/" if folder else ""), None if folder else size))
                    name, size, folder = None, None, False
            return items[:limit], len(items)
        except Exception:  # noqa: BLE001
            pass
    return items, len(items)


def list_folder(path, limit=2000):
    out = []
    try:
        with os.scandir(path) as it:
            for e in it:
                try:
                    d = e.is_dir()
                    out.append((e.name, d, None if d else e.stat().st_size))
                except OSError:
                    out.append((e.name, False, None))
    except OSError:
        return [], 0
    out.sort(key=lambda x: (not x[1], x[0].lower()))
    return out[:limit], len(out)


class ImageView(QWidget):
    """Картинка с масштабом: «по размеру окна», колесо — приближение к курсору, перетаскивание мышью."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pm = QPixmap()
        self.fit = True
        self.scale = 1.0
        self.offset = QPointF(0, 0)
        self._drag = None
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.on_zoom = None

    def set_pixmap(self, pm):
        self.pm = pm or QPixmap()
        self.fit = True
        self.offset = QPointF(0, 0)
        self._emit()
        self.update()

    def _fit_scale(self):
        if self.pm.isNull():
            return 1.0
        dpr = self.pm.devicePixelRatio() or 1.0
        w, h = self.pm.width() / dpr, self.pm.height() / dpr
        return min(1.0, (self.width() - 8) / max(1.0, w), (self.height() - 8) / max(1.0, h))

    def cur_scale(self):
        return self._fit_scale() if self.fit else self.scale

    def _emit(self):
        if self.on_zoom:
            self.on_zoom(self.cur_scale())

    def zoom(self, factor, at=None):
        if self.pm.isNull():
            return
        old = self.cur_scale()
        new = max(0.05, min(16.0, old * factor))
        if at is None:
            at = QPointF(self.width() / 2, self.height() / 2)
        # точка под курсором остаётся на месте
        c = QPointF(self.width() / 2, self.height() / 2) + self.offset
        self.offset += (at - c) * (1 - new / old)
        self.fit = False
        self.scale = new
        self._emit()
        self.update()

    def reset(self, actual=False):
        self.fit = not actual
        self.scale = 1.0
        self.offset = QPointF(0, 0)
        self._emit()
        self.update()

    def paintEvent(self, _e):
        if self.pm.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        dpr = self.pm.devicePixelRatio() or 1.0
        s = self.cur_scale()
        w, h = self.pm.width() / dpr * s, self.pm.height() / dpr * s
        c = QPointF(self.width() / 2, self.height() / 2) + (QPointF(0, 0) if self.fit else self.offset)
        p.drawPixmap(QRectF(c.x() - w / 2, c.y() - h / 2, w, h), self.pm, QRectF(self.pm.rect()))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._emit()

    def wheelEvent(self, e):
        d = e.angleDelta().y()
        if d:
            self.zoom(1.15 if d > 0 else 1 / 1.15, e.position())

    def mouseDoubleClickEvent(self, _e):
        self.reset(actual=self.fit)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and not self.fit:
            self._drag = (e.position(), QPointF(self.offset))
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._drag:
            self.offset = self._drag[1] + (e.position() - self._drag[0])
            self.update()

    def mouseReleaseEvent(self, _e):
        self._drag = None
        self.unsetCursor()


class InfoTable(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(6)

    def set_rows(self, rows):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        for i, (k, v) in enumerate(rows.items()):
            a = QLabel(k)
            a.setObjectName("Muted")
            b = QLabel(str(v))
            b.setTextInteractionFlags(Qt.TextSelectableByMouse)
            b.setWordWrap(True)
            self.grid.addWidget(a, i, 0, Qt.AlignRight | Qt.AlignTop)
            self.grid.addWidget(b, i, 1, Qt.AlignTop)


class QuickLook(CsdDialog):
    def __init__(self, paths, index, parent=None):
        super().__init__(parent)
        self.paths, self.index = paths, index
        self.token = 0
        self.pdf = None            # (путь, страница, всего)
        self.movie = None
        self.setWindowTitle(tr('Быстрый просмотр'))
        scr = self.screen().availableGeometry() if self.screen() else None
        self.resize(min(1100, int(scr.width() * 0.8)) if scr else 1000, min(780, int(scr.height() * 0.85)) if scr else 720)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 10)
        lay.setSpacing(8)

        top = QHBoxLayout()
        self.prev_b = self._tool("back", tr('Предыдущий (←)'), lambda: self.step(-1))
        self.next_b = self._tool("forward", tr('Следующий (→)'), lambda: self.step(1))
        top.addWidget(self.prev_b)
        top.addWidget(self.next_b)
        self.name = QLabel()
        self.name.setStyleSheet("font-weight:500; font-size:14px;")
        top.addWidget(self.name, 1)
        self.zoom_lbl = QLabel()
        self.zoom_lbl.setObjectName("Muted")
        top.addWidget(self.zoom_lbl)
        self.zout = self._tool("chevron-down", tr('Уменьшить (−)'), lambda: self.image.zoom(1 / 1.25))
        self.zin = self._tool("up", tr('Увеличить (+)'), lambda: self.image.zoom(1.25))
        self.zfit = QPushButton(tr('По размеру'))
        self.zfit.clicked.connect(lambda: self.image.reset())
        for w in (self.zout, self.zin, self.zfit):
            top.addWidget(w)
        lay.addLayout(top)

        self.stack = QStackedWidget()
        self.image = ImageView()
        self.image.on_zoom = lambda s: self.zoom_lbl.setText(f"{int(round(s * 100))}%")
        self.anim = QLabel()
        self.anim.setAlignment(Qt.AlignCenter)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        f = QFont("Monospace")
        f.setStyleHint(QFont.Monospace)
        self.text.setFont(f)
        self.md = QTextBrowser()
        self.md.setOpenExternalLinks(True)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr('Имя'), tr('Размер')])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.media = QWidget()
        ml = QHBoxLayout(self.media)
        ml.setContentsMargins(0, 0, 0, 0)
        from . import media
        left = QVBoxLayout()
        self.poster = ImageView()
        left.addWidget(self.poster, 1)
        self.player = media.make(self, show_video=True, win=parent)
        left.addWidget(self.player, 1 if media.AVAILABLE else 0)
        lw = QWidget()
        lw.setLayout(left)
        ml.addWidget(lw, 3)
        side = QVBoxLayout()
        side.addStretch()
        self.media_info = InfoTable()
        side.addWidget(self.media_info)
        self.play = QPushButton(tr('Воспроизвести'))
        self.play.setObjectName("Primary")
        self.play.clicked.connect(lambda: (open_path(self.paths[self.index]), self.accept()))
        side.addSpacing(10)
        side.addWidget(self.play, 0, Qt.AlignLeft)
        side.addStretch()
        sw = QWidget()
        sw.setLayout(side)
        sw.setMinimumWidth(260)
        ml.addWidget(sw, 2)
        self.loading = QLabel(tr('Загрузка…'))
        self.loading.setAlignment(Qt.AlignCenter)
        self.loading.setObjectName("Muted")
        for w in (self.image, self.anim, self.text, self.md, self.tree, self.media, self.loading):
            self.stack.addWidget(w)
        lay.addWidget(self.stack, 1)

        bottom = QHBoxLayout()
        self.caption = QLabel()
        self.caption.setObjectName("Muted")
        bottom.addWidget(self.caption, 1)
        self.pg_prev = QPushButton("‹")
        self.pg_prev.setFixedWidth(34)
        self.pg_prev.clicked.connect(lambda: self.pdf_step(-1))
        self.pg_lbl = QLabel()
        self.pg_next = QPushButton("›")
        self.pg_next.setFixedWidth(34)
        self.pg_next.clicked.connect(lambda: self.pdf_step(1))
        for w in (self.pg_prev, self.pg_lbl, self.pg_next):
            bottom.addWidget(w)
        ob = QPushButton(tr('Открыть'))
        ob.setObjectName("Primary")
        ob.clicked.connect(lambda: (open_path(self.paths[self.index]), self.accept()))
        bottom.addWidget(ob)
        lay.addLayout(bottom)
        self.load()

    def _tool(self, icon, tip, cb):
        b = QToolButton()
        b.setIcon(icons.svg_icon(icon))
        b.setProperty("svg", icon)
        b.setToolTip(tip)
        b.setFixedSize(32, 32)
        b.clicked.connect(cb)
        return b

    # ---- навигация ----
    def step(self, d):
        i = self.index + d
        if 0 <= i < len(self.paths):
            self.index = i
            self.load()

    def pdf_step(self, d):
        if not self.pdf:
            return
        path, page, total = self.pdf
        page = max(1, min(total, page + d))
        if page != self.pdf[1]:
            self.pdf = (path, page, total)
            self._load_pdf_page()

    def _set_zoom_controls(self, on):
        for w in (self.zoom_lbl, self.zout, self.zin, self.zfit):
            w.setVisible(on)

    def _set_pdf_controls(self, on):
        for w in (self.pg_prev, self.pg_lbl, self.pg_next):
            w.setVisible(on)

    def _later(self, fn, cb):
        tok = self.token

        def done(res):
            if tok == self.token:
                cb(res)
        run_async(fn, done)

    def load(self):
        self.token += 1
        p = self.paths[self.index]
        self.pdf = None
        if self.movie is not None:
            self.movie.stop()
            self.movie = None
        if hasattr(self.player, "stop"):
            self.player.stop()
        self.prev_b.setEnabled(self.index > 0)
        self.next_b.setEnabled(self.index < len(self.paths) - 1)
        name = os.path.basename(p.rstrip("/")) or p
        self.name.setText(self.name.fontMetrics().elidedText(name, Qt.ElideMiddle, 520))
        self.setWindowTitle(name)
        self._set_zoom_controls(False)
        self._set_pdf_controls(False)
        is_dir = os.path.isdir(p)
        try:
            size = os.path.getsize(p) if not is_dir else 0
        except OSError:
            size = 0
        self.caption.setText(tr('{0} из {1}').format(self.index + 1, len(self.paths)) + " · "
                             + (tr('папка') if is_dir else human_size(size)) + " · "
                             + tr('← → листать, пробел — закрыть'))
        e = thumbnails.ext_of(p)
        low = p.lower()
        self.loading.setText(tr('Загрузка…'))
        self.stack.setCurrentWidget(self.loading)
        if is_dir:
            self._later(lambda: list_folder(p), self._show_folder)
        elif e in ANIM_EXT and self._try_movie(p):
            return
        elif e in thumbnails.IMAGE_EXT:
            self._set_zoom_controls(True)
            self._later(lambda: thumbnails.load_image_scaled(p, 4096, is_slow_path(p)), self._show_image)
        elif e in thumbnails.PDF_EXT and thumbnails.HAS_PDFTOPPM:
            self._set_zoom_controls(True)
            self._later(lambda: pdf_pages(p), lambda n: self._start_pdf(p, n))
        elif e in thumbnails.VIDEO_EXT or e in AUDIO_EXT:
            self.poster.set_pixmap(QPixmap())
            self.media_info.set_rows({})
            self.stack.setCurrentWidget(self.media)
            video = e in thumbnails.VIDEO_EXT
            self.play.setText(tr('Открыть в проигрывателе'))
            from . import media
            if media.AVAILABLE:
                self.player.load(p, autoplay=True)
                self.poster.setVisible(not video)
                self.player.setVisible(True)
            else:
                self.poster.setVisible(True)
            self._later(lambda: (thumbnails.make_thumbnail(p, 1024) if video else audio_cover(p), probe_media(p)),
                        lambda r: self._show_media(p, r))
        elif low.endswith(OFFICE_EXT) and soffice() and thumbnails.HAS_PDFTOPPM:
            self.loading.setText(tr('Готовлю просмотр документа…'))
            self._set_zoom_controls(True)
            self._later(lambda: (lambda pdf: (pdf, pdf_pages(pdf)) if pdf else None)(office_to_pdf(p)),
                        lambda r: self._start_pdf(*r) if r else self._show_image(None, p))
        elif low.endswith(OFFICE_EXT):
            self._later(lambda: thumbnails.make_thumbnail(p, 1024), lambda img: self._show_image(img, p))
            self.caption.setText(self.caption.text() + " · " + tr('для просмотра документов установите LibreOffice'))
        elif low.endswith(ARCHIVE_EXT):
            self._later(lambda: list_archive(p), self._show_archive)
        elif e in MD_EXT:
            self._later(lambda: self._read(p), lambda t: self._show_md(t, p))
        else:
            from .preview import is_text
            if is_text(p) or e in {".txt", ".log"}:
                self._later(lambda: self._read(p), lambda t: self._show_text(t, p))
            else:
                self._later(lambda: thumbnails.make_thumbnail(p, 1024), lambda img: self._show_image(img, p))

    @staticmethod
    def _read(p):
        from .preview import read_text
        return read_text(p, 1024 * 1024)

    def _icon_pm(self, p):
        from .preview import big_icon
        return big_icon(p, 256)

    def _show_image(self, img, path=None):
        p = path or self.paths[self.index]
        if img is not None and not img.isNull():
            pm = QPixmap.fromImage(img)
        else:
            pm = self._icon_pm(p)
            self._set_zoom_controls(False)
        self.image.set_pixmap(pm)
        self.stack.setCurrentWidget(self.image)
        if img is not None and not img.isNull() and thumbnails.ext_of(p) in thumbnails.IMAGE_EXT:
            self.caption.setText(self.caption.text().replace(" · " + tr('← → листать'),
                                                             f" · {img.width()}×{img.height()} · " + tr('← → листать')))

    def _try_movie(self, p):
        if is_slow_path(p):
            return False
        m = QMovie(p)
        if not m.isValid() or m.frameCount() == 1:
            return False
        self.movie = m
        avail = self.stack.size()
        m.jumpToFrame(0)
        fs = m.currentImage().size()
        if fs.width() > avail.width() or fs.height() > avail.height():
            fs.scale(avail, Qt.KeepAspectRatio)
            m.setScaledSize(fs)
        self.anim.setMovie(m)
        m.start()
        self.stack.setCurrentWidget(self.anim)
        return True

    def _start_pdf(self, p, n):
        self.pdf = (p, 1, max(1, n or 1))
        self._set_pdf_controls(self.pdf[2] > 1)
        self._load_pdf_page()

    def _load_pdf_page(self):
        p, page, total = self.pdf
        self.pg_lbl.setText(tr('стр. {0} из {1}').format(page, total))
        self.pg_prev.setEnabled(page > 1)
        self.pg_next.setEnabled(page < total)
        w = int(max(1000, self.width()) * (self.devicePixelRatioF() or 1))
        self._later(lambda: pdf_page(p, page, w), self._show_pdf_img)

    def _show_pdf_img(self, img):
        if img is None or img.isNull():
            self._show_image(None)
            return
        pm = QPixmap.fromImage(img)
        pm.setDevicePixelRatio(self.devicePixelRatioF() or 1)
        keep_zoom = not self.image.fit and self.stack.currentWidget() is self.image
        scale, off = self.image.scale, self.image.offset
        self.image.set_pixmap(pm)
        if keep_zoom:
            self.image.fit, self.image.scale, self.image.offset = False, scale, off
            self.image.update()
        self.stack.setCurrentWidget(self.image)

    def _show_media(self, p, res):
        img, info = res if res else (QImage(), {})
        pm = QPixmap.fromImage(img) if img is not None and not img.isNull() else self._icon_pm(p)
        self.poster.set_pixmap(pm)
        self.media_info.set_rows(info or {tr('Сведения'): tr('Установите ffmpeg, чтобы видеть длительность и разрешение')})
        self.stack.setCurrentWidget(self.media)

    def _fill_tree(self, rows, total, kind):
        self.tree.clear()
        folder_icon = icons.svg_icon("folder")
        file_icon = icons.svg_icon("doc")
        for name, size in rows:
            it = QTreeWidgetItem([name, "" if size is None else human_size(size)])
            it.setIcon(0, folder_icon if size is None else file_icon)
            it.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            self.tree.addTopLevelItem(it)
        more = f" · {tr('показаны первые {0}').format(len(rows))}" if total > len(rows) else ""
        self.caption.setText(f"{kind}: {items_text(total)}{more} · " + tr('← → листать, пробел — закрыть'))
        self.stack.setCurrentWidget(self.tree)

    def _show_folder(self, res):
        rows, total = res or ([], 0)
        self._fill_tree([(n, None if d else s) for n, d, s in rows], total, tr('Папка'))

    def _show_archive(self, res):
        rows, total = res or ([], 0)
        if not rows:
            self._show_image(None)
            return
        self._fill_tree(rows, total, tr('Архив'))

    def _show_text(self, t, p):
        if t is None:
            self._show_image(None, p)
            return
        self.text.setPlainText(t)
        self.stack.setCurrentWidget(self.text)

    def _show_md(self, t, p):
        if t is None:
            self._show_image(None, p)
            return
        self.md.setSearchPaths([os.path.dirname(p)])
        self.md.setMarkdown(t)
        self.stack.setCurrentWidget(self.md)

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key_Space, Qt.Key_Escape):
            self.accept()
        elif k in (Qt.Key_Right, Qt.Key_Down) and not (self.stack.currentWidget() in (self.text, self.md, self.tree) and k == Qt.Key_Down):
            self.step(1)
        elif k in (Qt.Key_Left, Qt.Key_Up) and not (self.stack.currentWidget() in (self.text, self.md, self.tree) and k == Qt.Key_Up):
            self.step(-1)
        elif k == Qt.Key_PageDown and self.pdf:
            self.pdf_step(1)
        elif k == Qt.Key_PageUp and self.pdf:
            self.pdf_step(-1)
        elif k in (Qt.Key_Plus, Qt.Key_Equal) and self.stack.currentWidget() is self.image:
            self.image.zoom(1.25)
        elif k == Qt.Key_Minus and self.stack.currentWidget() is self.image:
            self.image.zoom(1 / 1.25)
        elif k == Qt.Key_0 and self.stack.currentWidget() is self.image:
            self.image.reset()
        elif k in (Qt.Key_Return, Qt.Key_Enter):
            open_path(self.paths[self.index])
            self.accept()
        else:
            super().keyPressEvent(e)

    def done(self, r):
        if self.movie is not None:
            self.movie.stop()
        if hasattr(self.player, "stop"):
            self.player.stop()
        self.token += 1
        super().done(r)
