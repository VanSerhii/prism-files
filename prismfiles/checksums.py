# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Контрольные суммы: посчитать SHA-256 / SHA-1 / MD5 / SHA-512, сравнить с суммой с сайта
и проверить сразу все файлы по списку SHA256SUMS (или *.sha256, MD5SUMS)."""
import hashlib
import os
import re

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit, QPushButton, QComboBox,
                               QProgressBar, QApplication, QTreeWidget, QTreeWidgetItem, QHeaderView)

from .csd import CsdDialog
from .i18n import tr
from .utils import human_size

ALGOS = [("sha256", "SHA-256"), ("sha1", "SHA-1"), ("md5", "MD5"), ("sha512", "SHA-512")]
BY_LEN = {64: "sha256", 40: "sha1", 32: "md5", 128: "sha512"}
LIST_NAMES = ("sha256sums", "sha1sums", "md5sums", "sha512sums", "checksums", "checksum")
LIST_EXT = (".sha256", ".sha1", ".md5", ".sha512", ".sha256sum", ".md5sum")
GREEN, RED = "#2ec27e", "#e01b24"


def is_sum_list(path):
    n = os.path.basename(path).lower()
    return os.path.isfile(path) and (n in LIST_NAMES or n.endswith(LIST_EXT)
                                     or n.endswith(".txt") and n[:-4] in LIST_NAMES)


def algo_for_list(path, sample_hash=""):
    n = os.path.basename(path).lower()
    for a, _t in ALGOS:
        if a in n:
            return a
    return BY_LEN.get(len(sample_hash), "sha256")


def parse_list(path):
    """[(сумма, имя файла)] из строк «сумма  имя» или «SHA256 (имя) = сумма»."""
    out = []
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return out
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^([0-9a-fA-F]{32,128})\s+\*?(.+)$", line)
        if m:
            out.append((m.group(1).lower(), m.group(2).strip()))
            continue
        m = re.match(r"^\w+\s*\((.+)\)\s*=\s*([0-9a-fA-F]{32,128})$", line)      # формат BSD
        if m:
            out.append((m.group(2).lower(), m.group(1).strip()))
    return out


def clean_hash(text):
    t = re.sub(r"[\s:-]", "", (text or "")).lower()
    return t if re.fullmatch(r"[0-9a-f]{32,128}", t or "") else ""


def sidecar_hash(path):
    """Сумма для файла, если рядом лежит «имя.sha256» или общий список SHA256SUMS."""
    d, name = os.path.dirname(path), os.path.basename(path)
    try:
        names = os.listdir(d)
    except OSError:
        return "", ""
    for ext in LIST_EXT:                       # «образ.iso.sha256» — часто внутри только сама сумма
        full = os.path.join(d, name + ext)
        if os.path.isfile(full):
            try:
                first = open(full, encoding="utf-8", errors="replace").read(400).split()
            except OSError:
                first = []
            h = clean_hash(first[0]) if first else ""
            if h:
                return h, name + ext
    for n in names:
        full = os.path.join(d, n)
        if n == name or not is_sum_list(full):
            continue
        for h, fn in parse_list(full):
            if os.path.basename(fn) == name or (n.lower().startswith(name.lower()) and len(parse_list(full)) == 1):
                return h, n
    return "", ""


class Hasher(QThread):
    progress = Signal(int, int)           # номер файла, процент
    result = Signal(int, str)             # номер файла, сумма ('' — ошибка)

    def __init__(self, paths, algo):
        super().__init__()
        self.paths, self.algo = list(paths), algo
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        for i, p in enumerate(self.paths):
            if self._stop:
                return
            try:
                h = hashlib.new(self.algo)
                size = os.path.getsize(p) or 1
                done = 0
                last = -1
                with open(p, "rb") as f:
                    while not self._stop:
                        chunk = f.read(4 << 20)
                        if not chunk:
                            break
                        h.update(chunk)
                        done += len(chunk)
                        pct = done * 100 // size
                        if pct != last:
                            last = pct
                            self.progress.emit(i, pct)
                if self._stop:
                    return
                self.result.emit(i, h.hexdigest())
            except OSError:
                self.result.emit(i, "")


# ------------------------------------------------------------------ проверенные файлы
def _verified_path():
    return os.path.join(os.path.expanduser("~/.config"), "prism-files", "verified.json")


def remember_verified(path, algo, value):
    """Запомнить: сумма файла совпала с указанной (например, с сайта производителя)."""
    import json
    try:
        st = os.stat(path)
        fp = _verified_path()
        try:
            data = json.load(open(fp, encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data[os.path.realpath(path)] = {"size": st.st_size, "mtime": int(st.st_mtime), "algo": algo, "hash": value}
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w", encoding="utf-8") as f:
            json.dump(dict(list(data.items())[-200:]), f, ensure_ascii=False, indent=0)
    except OSError:
        pass


def verified(path):
    """Сверялся ли файл (и не изменился ли с тех пор): {'algo', 'hash'} или None."""
    import json
    try:
        st = os.stat(path)
        rec = json.load(open(_verified_path(), encoding="utf-8")).get(os.path.realpath(path))
    except (OSError, ValueError, AttributeError):
        return None
    if rec and rec.get("size") == st.st_size and rec.get("mtime") == int(st.st_mtime):
        return rec
    return None


class ChecksumDialog(CsdDialog):
    """Сумма одного файла и сравнение с ожидаемой."""

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = path
        self.worker = None
        self.value = ""
        self.matched = False
        self.setWindowTitle(tr('Контрольная сумма'))
        self.resize(620, 300)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(10)
        head = QLabel(f"{os.path.basename(path)} · {human_size(os.path.getsize(path))}")
        head.setObjectName("PrefTitle")
        head.setWordWrap(True)
        lay.addWidget(head)
        g = QGridLayout()
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(8)
        self.algo = QComboBox()
        for a, t in ALGOS:
            self.algo.addItem(t, a)
        g.addWidget(self._muted(tr('Алгоритм')), 0, 0)
        g.addWidget(self.algo, 0, 1)
        self.out = QLineEdit()
        self.out.setReadOnly(True)
        self.out.setPlaceholderText(tr('Считаю…'))
        self.out.setStyleSheet("font-family: monospace;")
        copy = QPushButton(tr('Копировать'))
        copy.clicked.connect(lambda: QApplication.clipboard().setText(self.value) if self.value else None)
        row = QHBoxLayout()
        row.addWidget(self.out, 1)
        row.addWidget(copy)
        g.addWidget(self._muted(tr('Сумма')), 1, 0)
        g.addLayout(row, 1, 1)
        self.expect = QLineEdit()
        self.expect.setPlaceholderText(tr('Вставьте сумму с сайта, чтобы сравнить'))
        self.expect.setStyleSheet("font-family: monospace;")
        g.addWidget(self._muted(tr('Сравнить с')), 2, 0)
        g.addWidget(self.expect, 2, 1)
        g.setColumnStretch(1, 1)
        lay.addLayout(g)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(8)
        self.bar.setTextVisible(False)
        lay.addWidget(self.bar)
        self.verdict = QLabel()
        self.verdict.setWordWrap(True)
        lay.addWidget(self.verdict)
        lay.addStretch()
        close = QPushButton(tr('Закрыть'))
        close.clicked.connect(self.reject)
        r = QHBoxLayout()
        r.addStretch()
        r.addWidget(close)
        lay.addLayout(r)

        # сумма, которую уже знаем: файл рядом (SHA256SUMS, имя.sha256) или буфер обмена
        known, src = sidecar_hash(path)
        if not known:
            clip = clean_hash(QApplication.clipboard().text())
            if clip:
                known, src = clip, tr('буфер обмена')
        self.known_src = src
        if known:
            self.expect.setText(known)
            a = BY_LEN.get(len(known))
            if a:
                self.algo.setCurrentIndex([x for x, _t in ALGOS].index(a))
        self.algo.currentIndexChanged.connect(lambda *_: self.start())
        self.expect.textChanged.connect(lambda *_: self._compare())
        self.start()

    def _algo(self):
        a = self.algo.currentData()
        return a if isinstance(a, str) and a else "sha256"

    @staticmethod
    def _muted(t):
        w = QLabel(t)
        w.setObjectName("Muted")
        return w

    def start(self):
        if self.worker is not None:
            self.worker.stop()
            self.worker.wait(2000)
        self.value = ""
        self.out.clear()
        self.bar.setValue(0)
        self.bar.show()
        self.verdict.clear()
        self.worker = Hasher([self.path], self._algo())
        from .qtutil import on_ui
        on_ui(self.worker.progress, lambda _i, p: self.bar.setValue(p), self)
        self.worker.result.connect(self._done)
        self.worker.start()

    def _done(self, _i, h):
        self.bar.hide()
        self.value = h
        self.out.setText(h or tr('Не удалось прочитать файл'))
        self._compare()

    def _compare(self):
        exp = clean_hash(self.expect.text())
        if not exp:
            self.verdict.setText("")
            return
        a = BY_LEN.get(len(exp))
        if a and a != self._algo():
            self.algo.setCurrentIndex([x for x, _t in ALGOS].index(a))     # длина подсказала алгоритм
            return
        if not self.value:
            return
        src = f" ({tr('сумма из: {0}').format(self.known_src)})" if self.known_src else ""
        if exp == self.value:
            remember_verified(self.path, self._algo(), self.value)
            self.matched = True
            self.verdict.setText("✔ " + tr('Совпадает — файл скачан без ошибок и не подменён') + src)
            self.verdict.setStyleSheet(f"color: {GREEN}; font-weight: 600;")
        else:
            self.verdict.setText("✘ " + tr('Не совпадает — файл повреждён или это другой файл') + src)
            self.verdict.setStyleSheet(f"color: {RED}; font-weight: 600;")

    def done(self, r):
        if self.worker is not None:
            self.worker.stop()
            self.worker.wait(2000)
        super().done(r)


class VerifyListDialog(CsdDialog):
    """Проверка всех файлов из SHA256SUMS / MD5SUMS."""

    def __init__(self, list_path, parent=None):
        super().__init__(parent)
        self.entries = parse_list(list_path)
        self.base = os.path.dirname(list_path)
        self.algo = algo_for_list(list_path, self.entries[0][0] if self.entries else "")
        self.setWindowTitle(tr('Проверка по списку «{0}»').format(os.path.basename(list_path)))
        self.resize(720, 460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 12, 18, 12)
        lay.setSpacing(8)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr('Файл'), tr('Состояние')])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        lay.addWidget(self.tree, 1)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(8)
        self.bar.setTextVisible(False)
        lay.addWidget(self.bar)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        close = QPushButton(tr('Закрыть'))
        close.clicked.connect(self.reject)
        r = QHBoxLayout()
        r.addStretch()
        r.addWidget(close)
        lay.addLayout(r)
        self.items, paths, self.idx = [], [], []
        for k, (h, name) in enumerate(self.entries):
            it = QTreeWidgetItem([name, tr('ожидает…')])
            self.tree.addTopLevelItem(it)
            self.items.append(it)
            full = os.path.join(self.base, name)
            if os.path.isfile(full):
                paths.append(full)
                self.idx.append(k)
            else:
                self._mark(k, tr('нет файла'), RED)
        self.ok = self.bad = 0
        self.missing = len(self.entries) - len(paths)
        self.bar.setRange(0, max(1, len(paths)) * 100)
        self.worker = Hasher(paths, self.algo)
        from .qtutil import on_ui
        on_ui(self.worker.progress, lambda i, p: self.bar.setValue(i * 100 + p), self)
        self.worker.result.connect(self._result)
        self.worker.finished.connect(self._finished)
        self.worker.start()
        if not self.entries:
            self.summary.setText(tr('В файле нет строк с контрольными суммами'))

    def _mark(self, k, text, color):
        it = self.items[k]
        it.setText(1, text)
        it.setForeground(1, QBrush(QColor(color)))

    def _result(self, i, h):
        k = self.idx[i]
        if h and h == self.entries[k][0]:
            self.ok += 1
            self._mark(k, "✔ " + tr('совпадает'), GREEN)
        else:
            self.bad += 1
            self._mark(k, "✘ " + (tr('не совпадает') if h else tr('не прочитать')), RED)

    def _finished(self):
        self.bar.hide()
        txt = tr('Совпадает: {0} · не совпадает: {1} · нет файла: {2}').format(self.ok, self.bad, self.missing)
        self.summary.setText(("✔ " if not self.bad and not self.missing else "⚠ ") + txt)
        self.summary.setStyleSheet(f"color: {GREEN if not self.bad and not self.missing else RED}; font-weight: 600;")

    def done(self, r):
        self.worker.stop()
        self.worker.wait(2000)
        super().done(r)
