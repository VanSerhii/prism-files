# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""«Обработать фото»: уменьшить, сжать, сменить формат, убрать данные о месте съёмки и переименовать
сразу много снимков — с предпросмотром «до/после» и оценкой, сколько места освободится.

С ImageMagick качество лучше и сохраняется цветовой профиль; без него всё делается средствами Qt."""
import os
import subprocess
import time

from PySide6.QtCore import Qt, QSize, QThread, Signal, QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QImage, QPixmap, QImageReader, QIcon
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QComboBox, QSlider,
                               QLineEdit, QListWidget, QListWidgetItem, QProgressBar, QRadioButton, QButtonGroup,
                               QFileDialog, QFrame, QWidget, QSpinBox)

from . import imagetools, icons
from .csd import CsdDialog
from .i18n import tr
from .theme import theme
from .utils import human_size, unique_name

SIZES = [(0, 'Не менять'), (3840, '3840 px (4K)'), (2560, '2560 px'), (1920, '1920 px (Full HD)'),
         (1280, '1280 px'), (800, '800 px'), (-1, 'Свой размер…')]
FORMATS = [("", 'Как у исходных'), ("jpg", "JPG"), ("webp", "WebP"), ("png", "PNG")]
LOSSY = ("jpg", "jpeg", "webp")


def out_name(src, opts, index, total):
    """Имя результата по шаблону: {name} — прежнее имя, {n} — номер, {date} — дата съёмки."""
    base, ext = os.path.splitext(os.path.basename(src))
    ext = "." + opts["format"] if opts["format"] else ext.lower()
    if ext == ".jpeg":
        ext = ".jpg"
    pattern = opts.get("pattern", "").strip()
    if not opts.get("rename") or not pattern:
        return base + ext
    from .dialogs import exif_date
    width = max(2, len(str(total)))
    ts = exif_date(src) if "{date}" in pattern else None
    if "{date}" in pattern and ts is None:
        try:
            ts = os.stat(src).st_mtime
        except OSError:
            ts = time.time()
    name = pattern.replace("{name}", base).replace("{n}", str(index + 1).zfill(width))
    if ts is not None:
        name = name.replace("{date}", time.strftime("%Y-%m-%d", time.localtime(ts)))
    for ch in "/\0":
        name = name.replace(ch, "_")
    return (name or base) + ext


def target_dir(src, opts):
    if opts["dest"] == "replace":
        return os.path.dirname(src)
    if opts["dest"] == "folder" and opts.get("folder"):
        return opts["folder"]
    return os.path.join(os.path.dirname(src), tr('Обработанные'))


def _load(path, longest=0):
    r = QImageReader(path)
    r.setAutoTransform(True)
    sz = r.size()
    if longest and sz.isValid() and max(sz.width(), sz.height()) > longest:
        sz.scale(longest, longest, Qt.KeepAspectRatio)
        r.setScaledSize(sz)
    return r.read()


def encode(img, fmt, quality):
    """Сжать картинку в память: (байты, формат). Нужна для предпросмотра и для работы без ImageMagick."""
    fmt = fmt.lower()
    if fmt == "jpeg":
        fmt = "jpg"
    if fmt == "jpg" and img.hasAlphaChannel():
        bg = QImage(img.size(), QImage.Format_RGB32)
        bg.fill(Qt.white)
        from PySide6.QtGui import QPainter
        p = QPainter(bg)
        p.drawImage(0, 0, img)
        p.end()
        img = bg
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, fmt.upper(), quality if fmt in LOSSY else -1)
    buf.close()
    return bytes(ba)


def process_one(src, dst, opts):
    """Обработать один снимок. Возвращает размер результата в байтах."""
    fmt = (opts["format"] or os.path.splitext(src)[1].lstrip(".")).lower()
    px, q = opts["size"], opts["quality"]
    conv, _mog = imagetools.magick()
    tmp = dst + ".prism-tmp." + (fmt if fmt != "jpeg" else "jpg")
    if conv:
        cmd = conv + [src, "-auto-orient"]
        if px:
            cmd += ["-resize", f"{px}x{px}>"]
        if opts["strip"]:
            cmd += ["-strip"]
        if fmt in LOSSY:
            cmd += ["-quality", str(q)]
        cmd += [tmp]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if r.returncode != 0:
            raise OSError((r.stderr or "").strip()[-200:] or tr('не удалось обработать'))
    else:
        img = _load(src, px)
        if img.isNull():
            raise OSError(tr('формат не поддерживается'))
        data = encode(img, fmt, q)
        if not data:
            raise OSError(tr('не удалось сохранить'))
        with open(tmp, "wb") as f:
            f.write(data)
    os.replace(tmp, dst)
    if opts["dest"] == "replace" and os.path.abspath(dst) != os.path.abspath(src):
        os.remove(src)          # сменили формат «на месте»: прежний файл больше не нужен
    return os.path.getsize(dst)


class Worker(QThread):
    progress = Signal(int, str)
    finished_all = Signal(int, int, int, list)   # готово, было байт, стало байт, ошибки

    def __init__(self, paths, opts):
        super().__init__()
        self.paths, self.opts = paths, opts
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        done, before, after, errors = 0, 0, 0, []
        n = len(self.paths)
        for i, src in enumerate(self.paths):
            if self._stop:
                break
            self.progress.emit(i, os.path.basename(src))
            try:
                d = target_dir(src, self.opts)
                os.makedirs(d, exist_ok=True)
                name = out_name(src, self.opts, i, n)
                if self.opts["dest"] == "replace" and name == os.path.basename(src):
                    dst = src
                else:
                    dst = os.path.join(d, unique_name(d, name))
                size0 = os.path.getsize(src)
                after += process_one(src, dst, self.opts)
                before += size0
                done += 1
            except Exception as e:  # noqa: BLE001
                errors.append(f"{os.path.basename(src)}: {e}")
        self.progress.emit(n, "")
        self.finished_all.emit(done, before, after, errors)


class BatchPhotosDialog(CsdDialog):
    def __init__(self, paths, parent=None):
        super().__init__(parent)
        self.paths = list(paths)
        self.win = parent
        self.worker = None
        self.setWindowTitle(tr('Обработать фото ({0})').format(len(self.paths)))
        self.resize(940, 620)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 14)
        root.setSpacing(12)
        body = QHBoxLayout()
        body.setSpacing(18)
        root.addLayout(body, 1)

        # ---- настройки слева
        left = QVBoxLayout()
        left.setSpacing(14)
        form = QGridLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(10)
        form.setColumnStretch(1, 1)

        def lab(t):
            w = QLabel(t)
            w.setObjectName("Muted")
            return w

        self.size = QComboBox()
        for px, label in SIZES:
            self.size.addItem(tr(label) if px <= 0 or "(" in label else label, px)
        self.size.setCurrentIndex(3)
        self.custom = QSpinBox()
        self.custom.setRange(64, 20000)
        self.custom.setValue(1600)
        self.custom.setSuffix(" px")
        self.custom.hide()
        sz_row = QHBoxLayout()
        sz_row.addWidget(self.size, 1)
        sz_row.addWidget(self.custom)
        form.addWidget(lab(tr('Длинная сторона')), 0, 0)
        form.addLayout(sz_row, 0, 1)

        self.fmt = QComboBox()
        for code, label in FORMATS:
            self.fmt.addItem(tr(label) if not code else label, code)
        form.addWidget(lab(tr('Формат')), 1, 0)
        form.addWidget(self.fmt, 1, 1)

        self.quality = QSlider(Qt.Horizontal)
        self.quality.setRange(40, 100)
        self.quality.setValue(85)
        self.q_label = QLabel("85")
        self.q_label.setMinimumWidth(28)
        q_row = QHBoxLayout()
        q_row.addWidget(self.quality, 1)
        q_row.addWidget(self.q_label)
        form.addWidget(lab(tr('Качество')), 2, 0)
        form.addLayout(q_row, 2, 1)
        q_hint = lab(tr('85 — почти не отличить от оригинала, файл в 3–5 раз меньше'))
        q_hint.setWordWrap(True)
        form.addWidget(q_hint, 3, 1)

        from .dialogs import Switch
        self.strip = Switch()
        self.strip.setChecked(True)
        st_row = QHBoxLayout()
        st_row.addWidget(self.strip)
        st_row.addWidget(QLabel(tr('Убрать место съёмки и данные камеры')), 1)
        form.addLayout(st_row, 4, 0, 1, 2)

        self.rename = Switch()
        rn_row = QHBoxLayout()
        rn_row.addWidget(self.rename)
        rn_row.addWidget(QLabel(tr('Переименовать по шаблону')), 1)
        form.addLayout(rn_row, 5, 0, 1, 2)
        self.pattern = QLineEdit("{date}_{n}")
        self.pattern.setEnabled(False)
        self.pattern.setToolTip(tr('{name} — прежнее имя, {n} — номер по порядку, {date} — дата съёмки'))
        form.addWidget(self.pattern, 6, 0, 1, 2)
        tokens = lab(tr('{name} — прежнее имя · {n} — номер · {date} — дата съёмки'))
        tokens.setWordWrap(True)
        form.addWidget(tokens, 7, 0, 1, 2)
        left.addLayout(form)

        sep = QFrame()
        sep.setObjectName("PrefSep")
        sep.setFixedHeight(1)
        left.addWidget(sep)
        left.addWidget(lab(tr('Куда сохранить')))
        self.dest_group = QButtonGroup(self)
        self.d_sub = QRadioButton(tr('В папку «Обработанные» рядом с фото'))
        self.d_sub.setChecked(True)
        self.d_folder = QRadioButton(tr('В другую папку…'))
        self.d_replace = QRadioButton(tr('Заменить исходные файлы'))
        for i, b in enumerate((self.d_sub, self.d_folder, self.d_replace)):
            self.dest_group.addButton(b, i)
            left.addWidget(b)
        self.folder = ""
        self.folder_label = lab("")
        self.folder_label.setWordWrap(True)
        left.addWidget(self.folder_label)
        self.replace_warn = QLabel("⚠ " + tr('Оригиналы будут перезаписаны — вернуть их не получится.'))
        self.replace_warn.setStyleSheet("color: #e01b24;")
        self.replace_warn.setWordWrap(True)
        self.replace_warn.hide()
        left.addWidget(self.replace_warn)
        left.addStretch()
        lw = QWidget()
        lw.setLayout(left)
        lw.setFixedWidth(340)
        body.addWidget(lw)

        # ---- предпросмотр справа
        right = QVBoxLayout()
        right.setSpacing(8)
        self.list = QListWidget()
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setFlow(QListWidget.LeftToRight)
        self.list.setWrapping(False)
        self.list.setIconSize(QSize(64, 64))
        self.list.setFixedHeight(104)
        self.list.setMovement(QListWidget.Static)
        for p in self.paths:
            it = QListWidgetItem(icons.svg_icon("image"), "")
            it.setToolTip(os.path.basename(p))
            it.setData(Qt.UserRole, p)
            it.setSizeHint(QSize(76, 80))
            self.list.addItem(it)
        right.addWidget(self.list)
        cmp = QHBoxLayout()
        cmp.setSpacing(10)
        self.before = self._pic()
        self.after = self._pic()
        cmp.addLayout(self._side(tr('Было'), self.before), 1)
        cmp.addLayout(self._side(tr('Станет'), self.after), 1)
        right.addLayout(cmp, 1)
        self.name_label = QLabel()
        self.name_label.setObjectName("Muted")
        right.addWidget(self.name_label)
        self.total = QLabel()
        self.total.setObjectName("PrefTitle")
        self.total.setWordWrap(True)
        right.addWidget(self.total)
        body.addLayout(right, 1)

        # ---- низ
        self.bar = QProgressBar()
        self.bar.setRange(0, len(self.paths))
        self.bar.setFixedHeight(8)
        self.bar.setTextVisible(False)
        self.bar.hide()
        root.addWidget(self.bar)
        row = QHBoxLayout()
        self.status = QLabel()
        self.status.setObjectName("Muted")
        row.addWidget(self.status, 1)
        self.cancel = QPushButton(tr('Отмена'))
        self.cancel.clicked.connect(self._cancel)
        self.go = QPushButton(tr('Обработать {0}').format(len(self.paths)))
        self.go.setObjectName("Primary")
        self.go.clicked.connect(self.start)
        row.addWidget(self.cancel)
        row.addWidget(self.go)
        root.addLayout(row)

        # сигналы
        self.size.currentIndexChanged.connect(self._size_changed)
        self.custom.valueChanged.connect(lambda *_: self._schedule())
        self.fmt.currentIndexChanged.connect(lambda *_: self._schedule())
        self.quality.valueChanged.connect(lambda v: (self.q_label.setText(str(v)), self._schedule()))
        self.rename.toggled.connect(lambda on: (self.pattern.setEnabled(on), self._schedule()))
        self.pattern.textChanged.connect(lambda *_: self._schedule())
        self.dest_group.idClicked.connect(self._dest_changed)
        self.list.currentRowChanged.connect(lambda *_: self._schedule())
        from PySide6.QtCore import QTimer
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(180)
        self._timer.timeout.connect(self._update_preview)
        self._total_bytes = sum(self._fsize(p) for p in self.paths)
        self._load_thumbs()
        self.list.setCurrentRow(0)
        self._schedule()

    # ---------------------------------------------------------------- вид
    def _pic(self):
        lbl = QLabel()
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setMinimumSize(200, 200)
        lbl.setStyleSheet(f"background: {theme.c['bar_bg']}; border-radius: 10px;")
        return lbl

    def _side(self, title, pic):
        v = QVBoxLayout()
        v.setSpacing(4)
        t = QLabel(title)
        t.setObjectName("PrefGroupTitle")
        v.addWidget(t)
        v.addWidget(pic, 1)
        info = QLabel()
        info.setObjectName("Muted")
        info.setAlignment(Qt.AlignCenter)
        v.addWidget(info)
        pic.info = info
        return v

    @staticmethod
    def _fsize(p):
        try:
            return os.path.getsize(p)
        except OSError:
            return 0

    def _load_thumbs(self):
        from . import thumbnails
        loader = thumbnails.loader()
        for i in range(self.list.count()):
            it = self.list.item(i)
            pm = loader.get(it.data(Qt.UserRole), 128)
            if pm is not None:
                it.setIcon(QIcon(pm))
        loader.ready.connect(self._thumb_ready)

    def _thumb_ready(self, path):
        from . import thumbnails
        for i in range(self.list.count()):
            it = self.list.item(i)
            if it.data(Qt.UserRole) == path:
                pm = thumbnails.loader().get(path, 128)
                if pm is not None:
                    it.setIcon(QIcon(pm))

    # ---------------------------------------------------------------- параметры
    def opts(self):
        px = self.size.currentData()
        if px == -1:
            px = self.custom.value()
        dest = {0: "sub", 1: "folder", 2: "replace"}[max(0, self.dest_group.checkedId())]
        return {"size": px or 0, "format": self.fmt.currentData() or "", "quality": self.quality.value(),
                "strip": self.strip.isChecked(), "rename": self.rename.isChecked(), "pattern": self.pattern.text(),
                "dest": dest, "folder": self.folder}

    def _size_changed(self, *_):
        self.custom.setVisible(self.size.currentData() == -1)
        self._schedule()

    def _dest_changed(self, i):
        if i == 1:
            d = QFileDialog.getExistingDirectory(self, tr('Куда сохранить'), self.folder or os.path.dirname(self.paths[0]))
            if d:
                self.folder = d
            elif not self.folder:
                self.d_sub.setChecked(True)
        self.folder_label.setText(self.folder if self.d_folder.isChecked() else "")
        self.replace_warn.setVisible(self.d_replace.isChecked())
        self._schedule()

    def _schedule(self):
        self._timer.start()

    def _update_preview(self):
        row = max(0, self.list.currentRow())
        if not self.paths:
            return
        src = self.paths[row]
        o = self.opts()
        w = max(200, self.before.width() - 8)
        h = max(200, self.before.height() - 8)
        cache = getattr(self, "_orig", None)
        if cache and cache[0] == src:
            orig = cache[1]
        else:
            orig = _load(src)
            self._orig = (src, orig)
        if orig.isNull():
            self.before.setText(tr('формат не поддерживается'))
            return
        self.before.setPixmap(QPixmap.fromImage(orig.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
        size0 = self._fsize(src)
        self.before.info.setText(f"{orig.width()} × {orig.height()} · {human_size(size0)}")
        img = orig
        if o["size"] and max(img.width(), img.height()) > o["size"]:
            img = img.scaled(o["size"], o["size"], Qt.KeepAspectRatio, Qt.SmoothTransformation)
        fmt = (o["format"] or os.path.splitext(src)[1].lstrip(".")).lower()
        data = encode(img, fmt if fmt in ("jpg", "jpeg", "webp", "png") else "jpg", o["quality"])
        res = QImage.fromData(data)
        show = res if not res.isNull() else img
        self.after.setPixmap(QPixmap.fromImage(show.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
        self.after.info.setText(f"{img.width()} × {img.height()} · ≈ {human_size(len(data))}")
        self.name_label.setText(os.path.basename(src) + "  →  " + out_name(src, o, row, len(self.paths)))
        if size0:
            est = int(self._total_bytes * len(data) / size0)
            saved = self._total_bytes - est
            txt = tr('Всего: {0} → примерно {1}').format(human_size(self._total_bytes), human_size(est))
            if saved > 0:
                txt += " · " + tr('освободится ≈ {0}').format(human_size(saved))
            else:
                txt += " · " + tr('снимки уже сжаты — уменьшите размер или качество, чтобы выиграть место')
            self.total.setText(txt)

    # ---------------------------------------------------------------- запуск
    def start(self):
        from . import csd
        o = self.opts()
        if o["dest"] == "replace" and not csd.question(
                self, tr('Заменить исходные файлы'),
                tr('Оригиналы {0} фото будут перезаписаны, вернуть их не получится. Продолжить?').format(len(self.paths)),
                yes=tr('Заменить')):
            return
        self.go.setEnabled(False)
        self.bar.show()
        self.bar.setValue(0)
        self.worker = Worker(self.paths, o)
        self.worker.progress.connect(self._progress)
        self.worker.finished_all.connect(self._finished)
        self.worker.start()

    def _progress(self, i, name):
        self.bar.setValue(i)
        if name:
            self.status.setText(tr('Обработка {0} из {1}: {2}').format(i + 1, len(self.paths), name))

    def _finished(self, done, before, after, errors):
        self.bar.setValue(len(self.paths))
        self.worker = None
        msg = tr('Готово: {0} из {1}').format(done, len(self.paths))
        if before:
            msg += " · " + tr('{0} → {1}').format(human_size(before), human_size(after))
        if self.win is not None and hasattr(self.win, "toast"):
            self.win.toast(msg)
        if errors:
            from . import csd
            csd.warning(self, tr('Не всё получилось'), "\n".join(errors[:12]))
        o = self.opts()
        if self.win is not None and o["dest"] != "replace" and done and hasattr(self.win, "navigate"):
            self.win.navigate(target_dir(self.paths[0], o))
        self.accept()

    def _cancel(self):
        if self.worker is not None:
            self.worker.stop()
            self.status.setText(tr('Останавливаю…'))
            return
        self.reject()

    def done(self, r):
        if self.worker is not None:
            self.worker.stop()
            self.worker.wait(3000)
        super().done(r)
