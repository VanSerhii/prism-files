# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Свои действия в контекстном меню (как скрипты Nautilus и «Действия» Nemo).

Команда записывается как в терминале. Подстановки:
  %f — каждый выбранный файл (команда выполнится для каждого по очереди)
  %F — все выбранные файлы сразу
  %n — путь файла без расширения (удобно для имени результата)
  %d — текущая папка
Команда запускается без командной оболочки, путь каждого файла передаётся отдельным аргументом —
пробелы и кавычки в именах не ломают команду. Можно запускать в терминале, чтобы видеть вывод.
"""
import json
import os
import shlex
import shutil
import subprocess

from .i18n import tr
from .utils import DATA_DIR

PATH = os.path.join(DATA_DIR, "actions.json")
KINDS = (("all", tr('Любые файлы и папки')), ("files", tr('Только файлы')), ("dirs", tr('Только папки')),
         ("images", tr('Изображения')), ("videos", tr('Видео')), ("audio", tr('Музыка')),
         ("docs", tr('Документы')))
EXTS = {"images": (".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif", ".bmp", ".tif", ".tiff", ".avif"),
        "videos": (".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".wmv"),
        "audio": (".mp3", ".flac", ".ogg", ".opus", ".wav", ".m4a", ".aac"),
        "docs": (".pdf", ".doc", ".docx", ".odt", ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp", ".txt", ".md")}

PRESETS = [
    {"name": tr('Открыть в VS Code'), "command": "code %F", "kind": "all", "terminal": False, "needs": "code"},
    {"name": tr('Сжать видео до 720p'),
     "command": "ffmpeg -hide_banner -i %f -vf scale=-2:720 -c:v libx264 -crf 26 -preset medium -c:a aac %n-720p.mp4",
     "kind": "videos", "terminal": True, "needs": "ffmpeg"},
    {"name": tr('Извлечь звук в MP3'), "command": "ffmpeg -hide_banner -i %f -vn -q:a 2 %n.mp3", "kind": "videos",
     "terminal": True, "needs": "ffmpeg"},
    {"name": tr('Контрольная сумма SHA-256'), "command": "sha256sum %F", "kind": "files", "terminal": True,
     "needs": "sha256sum"},
    {"name": tr('Объединить PDF в один'), "command": "pdfunite %F %d/combined.pdf", "kind": "docs",
     "terminal": False, "needs": "pdfunite"},
]


def load():
    try:
        with open(PATH, encoding="utf-8") as f:
            data = json.load(f)
        return [a for a in data if a.get("name") and a.get("command")]
    except (OSError, ValueError):
        return []


def save(items):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)


def applies(action, paths):
    kind = action.get("kind", "all")
    if not paths:
        return False
    if kind == "all":
        return True
    if kind == "dirs":
        return all(os.path.isdir(p) for p in paths)
    if kind == "files":
        return all(os.path.isfile(p) for p in paths)
    ext = EXTS.get(kind, ())
    return all(os.path.isfile(p) and p.lower().endswith(ext) for p in paths)


def build_commands(action, paths, cwd):
    """Список команд (списков аргументов). %f → по одной команде на файл."""
    try:
        tokens = shlex.split(action["command"])
    except ValueError as e:
        raise ValueError(tr('Ошибка в команде: {0}').format(e))
    per_file = any("%f" in t or "%n" in t for t in tokens)
    groups = [[p] for p in paths] if per_file else [paths]
    cmds = []
    for group in groups:
        out = []
        for t in tokens:
            if t == "%F":
                out.extend(group)
                continue
            v = t.replace("%d", cwd or "")
            if group:
                v = v.replace("%f", group[0]).replace("%n", os.path.splitext(group[0])[0])
            out.append(v)
        cmds.append(out)
    return cmds


def run(action, paths, cwd, on_done=None):
    """Запустить. В терминале — чтобы видеть ход и ошибки; иначе — в фоне с итогом в on_done(ok, текст)."""
    cmds = build_commands(action, paths, cwd)
    if not cmds or not shutil.which(cmds[0][0]):
        raise FileNotFoundError(tr('Программа «{0}» не найдена').format(cmds[0][0] if cmds and cmds[0] else "?"))
    if action.get("terminal"):
        from .utils import open_terminal
        script = " && ".join(" ".join(shlex.quote(a) for a in c) for c in cmds)
        script += "; echo; read -rp " + shlex.quote(tr('Готово. Нажмите Enter, чтобы закрыть…') + " ")
        open_terminal(cwd or os.path.expanduser("~"), ["bash", "-c", script])
        return
    from .utils import run_async

    def work():
        errors = []
        for c in cmds:
            try:
                r = subprocess.run(c, cwd=cwd or None, capture_output=True, text=True, timeout=3600)
                if r.returncode != 0:
                    errors.append((r.stderr or r.stdout).strip()[-300:] or f"{c[0]}: {r.returncode}")
            except Exception as e:  # noqa: BLE001
                errors.append(str(e))
        return errors
    run_async(work, lambda errs: on_done and on_done(not errs, "\n".join(errs or [])))


def editor(parent):
    """Окно «Свои действия»: список, добавить, изменить, удалить, готовые примеры."""
    from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget, QLineEdit,
                                   QComboBox, QCheckBox, QListWidgetItem, QFormLayout)
    from .csd import CsdDialog
    from .theme import Menu

    d = CsdDialog(parent)
    d.setWindowTitle(tr('Свои действия'))
    d.resize(760, 520)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(18, 14, 18, 14)
    help_ = QLabel(tr('Свои команды в контекстном меню («Действия»). В команде: <b>%f</b> — каждый файл, '
                      '<b>%F</b> — все файлы сразу, <b>%n</b> — файл без расширения, <b>%d</b> — текущая папка.'))
    help_.setWordWrap(True)
    lay.addWidget(help_)
    body = QHBoxLayout()
    lst = QListWidget()
    lst.setMinimumWidth(220)
    body.addWidget(lst, 1)
    form_w = QFormLayout()
    name = QLineEdit()
    cmd = QLineEdit()
    cmd.setPlaceholderText("ffmpeg -i %f %n.mp3")
    kind = QComboBox()
    for k, label in KINDS:
        kind.addItem(label, k)
    term = QCheckBox(tr('Запускать в терминале (видно ход и ошибки)'))
    form_w.addRow(tr('Название:'), name)
    form_w.addRow(tr('Команда:'), cmd)
    form_w.addRow(tr('Для чего:'), kind)
    form_w.addRow("", term)
    right = QVBoxLayout()
    right.addLayout(form_w)
    right.addStretch()
    body.addLayout(right, 2)
    lay.addLayout(body, 1)
    row = QHBoxLayout()
    add = QPushButton(tr('Добавить'))
    presets = QPushButton(tr('Примеры ▾'))
    remove = QPushButton(tr('Удалить'))
    row.addWidget(add)
    row.addWidget(presets)
    row.addWidget(remove)
    row.addStretch()
    ok = QPushButton(tr('Готово'))
    ok.setObjectName("Primary")
    row.addWidget(ok)
    lay.addLayout(row)
    items = load()
    state = {"cur": -1, "lock": False}

    def refill(select=None):
        state["lock"] = True
        lst.clear()
        for a in items:
            lst.addItem(QListWidgetItem(a["name"]))
        state["lock"] = False
        if items:
            lst.setCurrentRow(select if select is not None else 0)
        else:
            show(-1)

    def show(i):
        state["cur"] = i
        state["lock"] = True
        a = items[i] if 0 <= i < len(items) else {"name": "", "command": "", "kind": "all", "terminal": False}
        name.setText(a["name"])
        cmd.setText(a["command"])
        kind.setCurrentIndex(max(0, [k for k, _l in KINDS].index(a.get("kind", "all"))))
        term.setChecked(bool(a.get("terminal")))
        for w in (name, cmd, kind, term):
            w.setEnabled(0 <= i < len(items))
        state["lock"] = False

    def edited(*_a):
        i = state["cur"]
        if state["lock"] or not 0 <= i < len(items):
            return
        items[i] = {"name": name.text().strip() or tr('Действие'), "command": cmd.text().strip(),
                    "kind": kind.currentData(), "terminal": term.isChecked()}
        it = lst.item(i)
        if it is not None:
            it.setText(items[i]["name"])

    lst.currentRowChanged.connect(show)
    for sig in (name.textEdited, cmd.textEdited):
        sig.connect(edited)
    kind.currentIndexChanged.connect(edited)
    term.toggled.connect(edited)

    def do_add(a=None):
        items.append(dict(a) if a else {"name": tr('Новое действие'), "command": "", "kind": "all", "terminal": False})
        items[-1].pop("needs", None)
        refill(len(items) - 1)
        name.setFocus()
        name.selectAll()

    def do_remove():
        i = state["cur"]
        if 0 <= i < len(items):
            items.pop(i)
            refill(max(0, i - 1) if items else None)

    def presets_menu():
        m = Menu(d)
        for p in PRESETS:
            act = m.addAction(p["name"] + ("" if shutil.which(p["needs"]) else "  " + tr('(нет программы {0})').format(p["needs"])))
            act.triggered.connect(lambda _c=False, p=p: do_add(p))
        m.exec(presets.mapToGlobal(presets.rect().bottomLeft()))

    add.clicked.connect(lambda: do_add())
    remove.clicked.connect(do_remove)
    presets.clicked.connect(presets_menu)

    def done():
        save([a for a in items if a.get("command")])
        d.accept()
    ok.clicked.connect(done)
    refill()
    d.exec()
