# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Сравнение двух панелей: чего нет слева или справа, что отличается, — и синхронизация в один щелчок."""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTreeWidget, QTreeWidgetItem,
                               QHeaderView, QCheckBox, QFrame)

from . import icons
from .csd import CsdDialog
from .i18n import tr
from .utils import human_size, run_async, display_name

TIME_SLACK = 2.0   # FAT и сетевые диски хранят время с точностью до 2 секунд


def _index(root, recursive, hidden):
    """{относительный путь: (is_dir, size, mtime)}. Папку, которой нет на другой стороне, не раскрываем."""
    out = {}
    if recursive:
        for d, dirs, files in os.walk(root):
            if not hidden:
                dirs[:] = [x for x in dirs if not x.startswith(".")]
                files = [x for x in files if not x.startswith(".")]
            rel_d = os.path.relpath(d, root)
            for name in dirs:
                rel = os.path.normpath(os.path.join(rel_d, name))
                out[rel] = (True, 0, 0)
            for name in files:
                p = os.path.join(d, name)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                out[os.path.normpath(os.path.join(rel_d, name))] = (False, st.st_size, st.st_mtime)
    else:
        try:
            with os.scandir(root) as it:
                for e in it:
                    if not hidden and e.name.startswith("."):
                        continue
                    try:
                        st = e.stat()
                        out[e.name] = (e.is_dir(), 0 if e.is_dir() else st.st_size, st.st_mtime)
                    except OSError:
                        pass
        except OSError:
            pass
    return out


def compare(left, right, recursive=False, hidden=False):
    a, b = _index(left, recursive, hidden), _index(right, recursive, hidden)

    def top_only(keys, other):
        # если отсутствует целая папка — показываем только её, без содержимого
        res = []
        for k in sorted(keys):
            parent = os.path.dirname(k)
            if parent and parent not in other and any(parent == r or parent.startswith(r + "/") for r in res):
                continue
            res.append(k)
        return res

    only_l = top_only([k for k in a if k not in b], b)
    only_r = top_only([k for k in b if k not in a], a)
    newer_l, newer_r, same = [], [], 0
    for k in sorted(set(a) & set(b)):
        da, db = a[k], b[k]
        if da[0] or db[0]:
            continue
        if da[1] == db[1] and abs(da[2] - db[2]) <= TIME_SLACK:
            same += 1
        elif da[2] > db[2] + TIME_SLACK:
            newer_l.append(k)
        elif db[2] > da[2] + TIME_SLACK:
            newer_r.append(k)
        else:                      # одно время, разный размер — считаем, что новее больший
            (newer_l if da[1] >= db[1] else newer_r).append(k)
    return {"only_left": only_l, "only_right": only_r, "newer_left": newer_l, "newer_right": newer_r,
            "same": same, "sizes": {**{("L", k): v[1] for k, v in a.items()}, **{("R", k): v[1] for k, v in b.items()}}}


class CompareDialog(CsdDialog):
    def __init__(self, win, left_page, right_page):
        super().__init__(win)
        self.win = win
        self.lp, self.rp = left_page, right_page
        self.left, self.right = left_page.location, right_page.location
        self.res = None
        self.setWindowTitle(tr('Сравнение панелей'))
        self.resize(760, 560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(10)
        head = QLabel(f"<b>{display_name(self.left)}</b>  ⇄  <b>{display_name(self.right)}</b>")
        lay.addWidget(head)
        opts = QHBoxLayout()
        self.rec = QCheckBox(tr('Включая вложенные папки'))
        self.rec.toggled.connect(self.run)
        opts.addWidget(self.rec)
        opts.addStretch()
        lay.addLayout(opts)
        self.tiles = QHBoxLayout()
        self.t = {}
        for key, label, color in (("only_left", tr('Только слева'), "#3b82f6"),
                                  ("only_right", tr('Только справа'), "#a855f7"),
                                  ("newer_left", tr('Новее слева'), "#f97316"),
                                  ("newer_right", tr('Новее справа'), "#eab308"),
                                  ("same", tr('Совпадают'), "#22c55e")):
            f = QFrame()
            f.setObjectName("Card")
            fl = QVBoxLayout(f)
            fl.setContentsMargins(12, 8, 12, 8)
            v = QLabel("…")
            v.setStyleSheet(f"font-size:22px; font-weight:300; color:{color};")
            n = QLabel(label)
            n.setObjectName("Muted")
            fl.addWidget(v)
            fl.addWidget(n)
            self.tiles.addWidget(f, 1)
            self.t[key] = (v, color)
        lay.addLayout(self.tiles)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr('Файл'), tr('Состояние'), tr('Размер')])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        lay.addWidget(self.tree, 1)
        row = QHBoxLayout()
        self.sel_b = QPushButton(tr('Выделить в панелях'))
        self.sel_b.clicked.connect(self.select_in_panes)
        self.to_r = QPushButton(tr('Копировать → вправо'))
        self.to_r.clicked.connect(lambda: self.sync(to_right=True, to_left=False))
        self.to_l = QPushButton(tr('← Копировать влево'))
        self.to_l.clicked.connect(lambda: self.sync(to_right=False, to_left=True))
        self.both = QPushButton(tr('Синхронизировать'))
        self.both.setObjectName("Primary")
        self.both.setToolTip(tr('Недостающее копируется в обе стороны, более новые файлы заменяют старые. '
                                'Ничего не удаляется.'))
        self.both.clicked.connect(lambda: self.sync(True, True))
        for b in (self.sel_b, self.to_r, self.to_l):
            row.addWidget(b)
        row.addStretch()
        row.addWidget(self.both)
        lay.addLayout(row)
        self.run()

    def run(self, *_a):
        for v, _c in self.t.values():
            v.setText("…")
        self.tree.clear()
        for b in (self.sel_b, self.to_r, self.to_l, self.both):
            b.setEnabled(False)
        rec = self.rec.isChecked()
        hidden = bool(self.win.cfg.get("show_hidden"))
        self._tok = object()
        tok = self._tok
        run_async(lambda: compare(self.left, self.right, rec, hidden),
                  lambda res: self._done(res) if tok is self._tok else None)

    def _done(self, res):
        if res is None:
            return
        self.res = res
        for key, (v, _c) in self.t.items():
            v.setText(str(res[key] if key == "same" else len(res[key])))
        rows = [("only_left", "→", tr('есть только слева'), "L"), ("only_right", "←", tr('есть только справа'), "R"),
                ("newer_left", "≠", tr('слева новее'), "L"), ("newer_right", "≠", tr('справа новее'), "R")]
        for key, arrow, text, side in rows:
            color = self.t[key][1]
            for rel in res[key]:
                size = res["sizes"].get((side, rel), 0)
                is_dir = os.path.isdir(os.path.join(self.left if side == "L" else self.right, rel))
                it = QTreeWidgetItem([rel, f"{arrow}  {text}", "" if is_dir else human_size(size)])
                it.setIcon(0, icons.svg_icon("folder" if is_dir else "doc"))
                it.setForeground(1, QBrush(QColor(color)))
                it.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
                self.tree.addTopLevelItem(it)
        if not self.tree.topLevelItemCount():
            it = QTreeWidgetItem([tr('Папки совпадают'), "✓", ""])
            self.tree.addTopLevelItem(it)
        diff_l = bool(res["only_left"] or res["newer_left"])
        diff_r = bool(res["only_right"] or res["newer_right"])
        self.sel_b.setEnabled(diff_l or diff_r)
        self.to_r.setEnabled(diff_l)
        self.to_l.setEnabled(diff_r)
        self.both.setEnabled(diff_l or diff_r)

    def select_in_panes(self):
        if not self.res:
            return
        for page, root, keys in ((self.lp, self.left, self.res["only_left"] + self.res["newer_left"]),
                                 (self.rp, self.right, self.res["only_right"] + self.res["newer_right"])):
            top = sorted({os.path.join(root, k.split("/")[0]) for k in keys})
            try:
                page.select_paths(top)
            except Exception:  # noqa: BLE001
                pass

    def _copy(self, src_root, dst_root, keys):
        """Копировать относительные пути, группируя по папке назначения; новые заменяют старые."""
        groups = {}
        for k in keys:
            groups.setdefault(os.path.dirname(k), []).append(os.path.join(src_root, k))
        for rel_dir, paths in groups.items():
            dst = os.path.join(dst_root, rel_dir)
            os.makedirs(dst, exist_ok=True)
            self.win.ops.start("copy", paths, dst, extra={"on_conflict": "replace"})

    def sync(self, to_right, to_left):
        if not self.res:
            return
        try:
            if to_right:
                self._copy(self.left, self.right, self.res["only_left"] + self.res["newer_left"])
            if to_left:
                self._copy(self.right, self.left, self.res["only_right"] + self.res["newer_right"])
        except OSError as e:
            from . import csd
            csd.warning(self, tr('Ошибка'), str(e))
            return
        self.accept()
