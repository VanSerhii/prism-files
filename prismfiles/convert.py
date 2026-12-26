# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Готовые действия в меню «Действия»: сжать видео, извлечь звук, документы в PDF, PDF в картинки…

Работают в фоне с окном хода (проценты, текущий файл, «Отмена»), без терминала. Результат кладётся
рядом с исходным файлом под новым именем — исходники никогда не перезаписываются. Если нужной
программы нет, предлагается установить её (одно окно пароля).
"""
import os
import re
import shutil
import subprocess

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton

from .i18n import tr
from .csd import CsdDialog

VIDEO = (".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".wmv", ".flv", ".mpg", ".mpeg", ".3gp", ".ts")
AUDIO = (".mp3", ".flac", ".ogg", ".opus", ".wav", ".m4a", ".aac", ".wma")
IMAGES = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif", ".bmp", ".tif", ".tiff", ".avif")
OFFICE = (".doc", ".docx", ".odt", ".rtf", ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp", ".txt")
PDF = (".pdf",)

# программа → пакет Ubuntu/Mint
PACKAGES = {"ffmpeg": "ffmpeg", "ffprobe": "ffmpeg", "soffice": "libreoffice-core", "pdfunite": "poppler-utils",
            "pdfseparate": "poppler-utils", "pdftoppm": "poppler-utils", "gs": "ghostscript", "img2pdf": "img2pdf",
            "magick": "imagemagick", "convert": "imagemagick"}


def _ff(*args):
    return ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-i", "{in}", *args, "-progress", "pipe:1", "-nostats", "{out}"]


# Каждое действие: id, название, группа, для каких файлов, нужная программа, команда, имя результата.
#   per_file — запускать для каждого файла отдельно (иначе один раз для всех)
#   out — шаблон имени результата: {stem} — имя без расширения, {dir} — папка
TOOLS = [
    # ---- видео
    {"id": "v720", "group": "video", "name": 'Сжать видео до 720p', "exts": VIDEO, "needs": "ffmpeg",
     "cmd": _ff("-vf", "scale=-2:'min(720,ih)'", "-c:v", "libx264", "-crf", "26", "-preset", "medium",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"), "out": "{stem} (720p).mp4"},
    {"id": "v1080", "group": "video", "name": 'Сжать видео до 1080p', "exts": VIDEO, "needs": "ffmpeg",
     "cmd": _ff("-vf", "scale=-2:'min(1080,ih)'", "-c:v", "libx264", "-crf", "24", "-preset", "medium",
                "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"), "out": "{stem} (1080p).mp4"},
    {"id": "vmp4", "group": "video", "name": 'Конвертировать в MP4 (открывается везде)', "exts": VIDEO,
     "needs": "ffmpeg", "cmd": _ff("-c:v", "libx264", "-crf", "22", "-preset", "medium", "-c:a", "aac",
                                   "-b:a", "192k", "-movflags", "+faststart"), "out": "{stem} (MP4).mp4"},
    {"id": "vmp3", "group": "video", "name": 'Извлечь звук в MP3', "exts": VIDEO, "needs": "ffmpeg",
     "cmd": _ff("-vn", "-c:a", "libmp3lame", "-q:a", "2"), "out": "{stem}.mp3"},
    {"id": "vgif", "group": "video", "name": 'Сделать GIF (первые 10 секунд)', "exts": VIDEO, "needs": "ffmpeg",
     "cmd": _ff("-t", "10", "-vf", "fps=12,scale=480:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse"),
     "out": "{stem}.gif", "limit": 10},
    {"id": "vrot", "group": "video", "name": 'Повернуть видео на 90° по часовой', "exts": VIDEO, "needs": "ffmpeg",
     "cmd": _ff("-vf", "transpose=1", "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-c:a", "copy"),
     "out": "{stem} (повёрнуто).mp4"},
    # ---- звук
    {"id": "amp3", "group": "audio", "name": 'Конвертировать в MP3', "exts": AUDIO, "needs": "ffmpeg",
     "cmd": _ff("-vn", "-c:a", "libmp3lame", "-b:a", "320k"), "out": "{stem}.mp3", "skip_same": ".mp3"},
    {"id": "aogg", "group": "audio", "name": 'Конвертировать в OGG', "exts": AUDIO, "needs": "ffmpeg",
     "cmd": _ff("-vn", "-c:a", "libvorbis", "-q:a", "6"), "out": "{stem}.ogg", "skip_same": ".ogg"},
    {"id": "aflac", "group": "audio", "name": 'Конвертировать в FLAC (без потерь)', "exts": AUDIO, "needs": "ffmpeg",
     "cmd": _ff("-vn", "-c:a", "flac"), "out": "{stem}.flac", "skip_same": ".flac"},
    # ---- документы
    {"id": "dpdf", "group": "docs", "name": 'Конвертировать в PDF', "exts": OFFICE, "needs": "soffice",
     "cmd": ["soffice", "-env:UserInstallation=file:///tmp/prism-files-lo", "--headless", "--convert-to", "pdf",
             "--outdir", "{tmpdir}", "{in}"],
     "out": "{stem}.pdf", "tmp_result": "{stem}.pdf"},
    {"id": "ipdf", "group": "docs", "name": 'Картинки — в один PDF', "exts": IMAGES, "needs": "img2pdf",
     "alt_needs": "magick", "per_file": False, "min": 1,
     "cmd": ["img2pdf", "{all}", "-o", "{out}"], "alt_cmd": ["magick", "{all}", "{out}"], "out": "{first} и др.pdf",
     "out_one": "{stem}.pdf"},
    {"id": "pmerge", "group": "pdf", "name": 'Объединить PDF в один', "exts": PDF, "needs": "pdfunite",
     "per_file": False, "min": 2, "cmd": ["pdfunite", "{all}", "{out}"], "out": "Объединённый PDF.pdf"},
    {"id": "psplit", "group": "pdf", "name": 'Разделить PDF по страницам', "exts": PDF, "needs": "pdfseparate",
     "cmd": ["pdfseparate", "{in}", "{outdir}/{stem} — стр. %d.pdf"], "outdir": "{stem} (страницы)"},
    {"id": "pcomp", "group": "pdf", "name": 'Сжать PDF', "exts": PDF, "needs": "gs",
     "cmd": ["gs", "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.5",
             "-dPDFSETTINGS=/ebook", "-sOutputFile={out}", "{in}"], "out": "{stem} (сжатый).pdf"},
    {"id": "ppng", "group": "pdf", "name": 'PDF — в картинки PNG', "exts": PDF, "needs": "pdftoppm",
     "cmd": ["pdftoppm", "-png", "-r", "150", "{in}", "{outdir}/{stem}"], "outdir": "{stem} (картинки)"},
]
GROUPS = (("video", 'Видео'), ("audio", 'Звук'), ("docs", 'Документы'), ("pdf", 'PDF'))


def have(prog):
    return bool(shutil.which(prog))


def tool_ready(t):
    return have(t["needs"]) or (t.get("alt_needs") and have(t["alt_needs"]))


def applicable(paths):
    """Действия, подходящие ко ВСЕМ выбранным файлам."""
    files = [p for p in paths if os.path.isfile(p)]
    if not files or len(files) != len(paths):
        return []
    res = []
    for t in TOOLS:
        if all(p.lower().endswith(t["exts"]) for p in files) and len(files) >= t.get("min", 1):
            if t.get("skip_same") and all(p.lower().endswith(t["skip_same"]) for p in files):
                continue
            res.append(t)
    return res


def unique(path):
    """Свободное имя: «файл.mp4» → «файл (2).mp4», если такой уже есть."""
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(f"{base} ({n}){ext}"):
        n += 1
    return f"{base} ({n}){ext}"


def _duration(path):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                           capture_output=True, text=True, timeout=20)
        return float(r.stdout.strip() or 0)
    except Exception:  # noqa: BLE001
        return 0.0


class Runner(QThread):
    progress = Signal(int, str)        # проценты (−1 — неизвестно), подпись
    finished_all = Signal(bool, str, list)   # успех, сообщение, созданные файлы

    def __init__(self, tool, paths):
        super().__init__()
        self.tool, self.paths = tool, list(paths)
        self.proc = None
        self._stop = False
        self.created = []

    def stop(self):
        self._stop = True
        if self.proc is not None and self.proc.poll() is None:
            try:
                self.proc.terminate()
            except OSError:
                pass

    def _fill(self, tpl, mapping):
        out = []
        for a in tpl:
            if a == "{all}":
                out.extend(mapping["all"])
                continue
            if not a.isascii():
                a = tr(a)                  # подписи в именах файлов — на языке интерфейса
            for k, v in mapping.items():
                if k != "all":
                    a = a.replace("{" + k + "}", v)
            out.append(a)
        return out

    def _run_one(self, cmd, label, frac0, frac1, total_sec=0.0):
        """Запустить команду; для ffmpeg — проценты по ходу кодирования."""
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                     errors="replace")
        err_tail = []
        import threading

        def drain():
            for line in self.proc.stderr:
                err_tail.append(line.rstrip())
                del err_tail[:-15]
        threading.Thread(target=drain, daemon=True).start()
        for line in self.proc.stdout:
            if self._stop:
                break
            m = re.match(r"out_time_(?:ms|us)=(\d+)", line.strip())
            if m and total_sec > 0:
                done = int(m.group(1)) / 1e6
                f = min(1.0, done / total_sec)
                self.progress.emit(int(100 * (frac0 + (frac1 - frac0) * f)), label)
        code = self.proc.wait()
        return code, "\n".join(err_tail[-4:])

    def run(self):
        t = self.tool
        use_alt = not have(t["needs"]) and t.get("alt_needs") and have(t["alt_needs"])
        tpl = t["alt_cmd"] if use_alt else t["cmd"]
        per_file = t.get("per_file", True)
        groups = [[p] for p in self.paths] if per_file else [self.paths]
        n = len(groups)
        import tempfile
        for i, grp in enumerate(groups):
            if self._stop:
                break
            src = grp[0]
            folder = os.path.dirname(src)
            stem = os.path.splitext(os.path.basename(src))[0]
            label = os.path.basename(src) if per_file else tr('{0} файлов').format(len(grp))
            if per_file:
                label = (f"{i + 1}/{n} · " if n > 1 else "") + label
            self.progress.emit(int(100 * i / n), label)
            out_name = t.get("out", "")
            if not per_file and len(grp) == 1 and t.get("out_one"):
                out_name = t["out_one"]
            out_name = tr(out_name).replace("{stem}", stem).replace("{first}", stem)
            out = unique(os.path.join(folder, out_name)) if out_name else ""
            outdir = ""
            if t.get("outdir"):
                outdir = unique(os.path.join(folder, tr(t["outdir"]).replace("{stem}", stem)))
                os.makedirs(outdir, exist_ok=True)
            tmpdir = tempfile.mkdtemp(prefix="prism-conv-") if "{tmpdir}" in " ".join(tpl) else ""
            mapping = {"in": src, "out": out, "outdir": outdir, "tmpdir": tmpdir, "stem": stem, "all": grp}
            cmd = self._fill(tpl, mapping)
            total = 0.0
            if cmd and cmd[0] == "ffmpeg":
                total = _duration(src)
                if t.get("limit"):
                    total = min(total or t["limit"], t["limit"])
            code, err = self._run_one(cmd, label, i / n, (i + 1) / n, total)
            if self._stop:
                for pth in (out,):
                    if pth and os.path.exists(pth):
                        try:
                            os.remove(pth)
                        except OSError:
                            pass
                if outdir and os.path.isdir(outdir) and not os.listdir(outdir):
                    os.rmdir(outdir)
                break
            if tmpdir:
                res = os.path.join(tmpdir, t["tmp_result"].replace("{stem}", stem))
                if code == 0 and os.path.exists(res):
                    shutil.move(res, out)
                shutil.rmtree(tmpdir, ignore_errors=True)
            if code != 0:
                if out and os.path.exists(out) and os.path.getsize(out) == 0:
                    os.remove(out)
                self.finished_all.emit(False, f"{os.path.basename(src)}: " + (err or f"код {code}"), self.created)
                return
            self.created.append(out or outdir)
        if self._stop:
            self.finished_all.emit(False, tr('Отменено'), self.created)
            return
        self.progress.emit(100, "")
        self.finished_all.emit(True, "", self.created)


def install_and_run(tool, paths, parent, then):
    """Нужной программы нет — предложить установить пакет (одно окно пароля), затем выполнить."""
    from . import csd
    from PySide6.QtCore import QProcess
    pkg = PACKAGES.get(tool["needs"], tool["needs"])
    if csd.ask(parent, tr(tool["name"]),
               tr('Для этого действия нужна программа {0} (пакет {1}). Установить сейчас? Понадобится пароль.').format(
                   tool["needs"], pkg),
               [(tr('Отмена'), "no", "normal"), (tr('Установить'), "yes", "primary")], kind="question") != "yes":
        return
    proc = QProcess(parent)
    busy = csd.busy(parent, tr(tool["name"]), tr('Установка…'))

    def done(code, _s):
        busy.close()
        if tool_ready(tool):
            then()
        elif code not in (126, 127):
            csd.warning(parent, tr(tool["name"]), tr('Установите вручную в терминале:') + f"\n\nsudo apt install {pkg}")
    proc.finished.connect(done)
    proc.start("pkexec", ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", "-q",
                          "--no-install-recommends", pkg])
    parent._conv_install = proc


def run(tool, paths, parent):
    """Выполнить готовое действие с окном хода."""
    if not tool_ready(tool):
        install_and_run(tool, paths, parent, lambda: run(tool, paths, parent))
        return
    d = CsdDialog(parent)
    d.setWindowTitle(tr(tool["name"]))
    d.resize(520, 170)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(20, 16, 20, 16)
    lay.setSpacing(10)
    title = QLabel(tr(tool["name"]))
    f = title.font()
    f.setBold(True)
    title.setFont(f)
    lay.addWidget(title)
    what = QLabel()
    what.setObjectName("Muted")
    what.setWordWrap(True)
    lay.addWidget(what)
    bar = QProgressBar()
    bar.setRange(0, 100)
    bar.setTextVisible(True)
    lay.addWidget(bar)
    row = QHBoxLayout()
    row.addStretch()
    cancel = QPushButton(tr('Отмена'))
    row.addWidget(cancel)
    lay.addLayout(row)
    w = Runner(tool, paths)
    d._runner = w
    win = parent.window() if parent is not None else None

    def prog(pct, label):
        if label:
            what.setText(label)
        if pct >= 0:
            bar.setValue(pct)

    def fin(ok, msg, created):
        d._runner = None
        d.accept()
        if hasattr(win, "_page_call"):
            win._page_call("refresh")
        if ok:
            names = ", ".join(os.path.basename(c) for c in created[:3]) + ("…" if len(created) > 3 else "")
            if hasattr(win, "toast"):
                win.toast(tr('«{0}» — готово: {1}').format(tr(tool["name"]), names))
        elif msg != tr('Отменено'):
            from . import csd
            csd.warning(parent, tr(tool["name"]), tr('Не получилось:') + "\n\n" + msg[-700:])
    from .qtutil import on_ui
    on_ui(w.progress, prog, d)
    on_ui(w.finished_all, fin, d)
    cancel.clicked.connect(w.stop)
    from .qtutil import hold as _hold
    _hold(w)
    w.start()
    d.exec()
    if w.isRunning():
        w.stop()
        w.wait(5000)


def build_menu(menu, paths, parent, icon_fn):
    """Добавить в меню «Действия» готовые действия для выделенного. Возвращает число добавленных."""
    tools = applicable(paths)
    if not tools:
        return 0
    by_group = {}
    for t in tools:
        by_group.setdefault(t["group"], []).append(t)
    n = 0
    for g, gname in GROUPS:
        items = by_group.get(g)
        if not items:
            continue
        sec = menu.addSection(tr(gname)) if hasattr(menu, "addSection") else None
        _ = sec
        for t in items:
            label = tr(t["name"]) + ("" if tool_ready(t) else "  " + tr('(установить {0})').format(
                PACKAGES.get(t["needs"], t["needs"])))
            menu.addAction(label, lambda t=t: run(t, paths, parent))
            n += 1
    return n
