# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Снимки окон программы на настоящем Qt без экрана — для проверки внешнего вида.

  QT_QPA_PLATFORM=offscreen python tests/screenshots.py [папка]   (по умолчанию: screenshots/)

GitHub Actions запускает это при каждом изменении и прикладывает снимки к проверке
(вкладка Actions → проверка → Artifacts → screenshots). Скачать из терминала:
  gh run download -n screenshots
"""
import os
import sys
import tempfile
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_HOME = tempfile.mkdtemp(prefix="prism-shots-")
for k in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
    os.environ[k] = os.path.join(_HOME, k.lower())
os.environ.setdefault("LANG", "ru_RU.UTF-8")

from PySide6.QtCore import Qt, QTimer, QSize  # noqa: E402
from PySide6.QtGui import QImage, QColor, QPainter, QLinearGradient  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv[:1])

# Снимки идут без человека: любое окно-вопрос (например «установить недостающие пакеты?»)
# закрывается само, иначе скрипт ждал бы ответа вечно. И на всякий случай — общий предел 10 минут.
import signal  # noqa: E402
from PySide6.QtCore import QTimer as _QTimer  # noqa: E402


def _close_modal():
    m = QApplication.activeModalWidget()
    if m is not None:
        print("закрываю окно-вопрос:", m.windowTitle() or type(m).__name__, flush=True)
        (getattr(m, "reject", None) or m.close)()


_modal_timer = _QTimer()
_modal_timer.timeout.connect(_close_modal)
_modal_timer.start(400)


def _too_long(*_a):
    print("снимки идут дольше 10 минут — остановлено", flush=True)
    os._exit(1)


signal.signal(signal.SIGALRM, _too_long)
signal.alarm(600)
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "screenshots"))
os.makedirs(OUT, exist_ok=True)
FAILED = []


def pump(ms=300):
    import time
    end = time.monotonic() + ms / 1000
    from PySide6.QtCore import QCoreApplication, QEvent
    while time.monotonic() < end:
        app.processEvents()
        # processEvents() не удаляет виджеты, отложенные deleteLater(): без этого на снимке
        # остаются старые надписи поверх новых (в живой программе такого нет)
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        time.sleep(0.01)


def sample_tree():
    """Папка с правдоподобным содержимым: фото, документы, архив, папки."""
    d = os.path.join(_HOME, "Документы-пример")
    os.makedirs(d, exist_ok=True)
    for name in ("Проекты", "Отчёты 2026", "Фото с отпуска"):
        os.makedirs(os.path.join(d, name), exist_ok=True)
    photos = os.path.join(d, "Фото с отпуска")
    colors = [("#ff7e5f", "#feb47b"), ("#43cea2", "#185a9d"), ("#5f2c82", "#49a09d"), ("#f7971e", "#ffd200"),
              ("#2193b0", "#6dd5ed"), ("#cc2b5e", "#753a88"), ("#00b09b", "#96c93d"), ("#e96443", "#904e95")]
    for i, (a, b) in enumerate(colors):
        img = QImage(800, 600 if i % 3 else 1000, QImage.Format_RGB32)
        p = QPainter(img)
        g = QLinearGradient(0, 0, img.width(), img.height())
        g.setColorAt(0, QColor(a))
        g.setColorAt(1, QColor(b))
        p.fillRect(img.rect(), g)
        p.setBrush(QColor(255, 255, 255, 90))
        p.setPen(Qt.NoPen)
        p.drawEllipse(img.width() // 3, img.height() // 4, img.width() // 3, img.width() // 3)
        p.end()
        img.save(os.path.join(photos, f"IMG_{2040 + i}.jpg"))
    for name, text in (("Заметки.md", "# Заметки\n\n- купить хлеб\n- позвонить\n"), ("readme.txt", "Привет!\n"),
                       ("Бюджет.csv", "месяц;сумма\nянварь;100\n")):
        with open(os.path.join(d, name), "w", encoding="utf-8") as f:
            f.write(text)
    import zipfile
    with zipfile.ZipFile(os.path.join(d, "Архив.zip"), "w") as z:
        z.writestr("внутри/файл.txt", "x")
    return d, photos


def fake_iso(path, label, tree):
    """Маленький ISO 9660 для снимков окна записи: tree — {имя: байты | {…}}."""
    import struct
    S = 2048
    nxt, data = [20], []

    def alloc(n):
        lba = nxt[0]
        nxt[0] += max(1, (n + S - 1) // S)
        return lba

    def rec(name, lba, size, isdir):
        n = name if isinstance(name, bytes) else name.encode()
        ln = 33 + len(n) + (33 + len(n)) % 2
        r = bytearray(ln)
        r[0] = ln
        r[2:10] = struct.pack("<I", lba) + struct.pack(">I", lba)
        r[10:18] = struct.pack("<I", size) + struct.pack(">I", size)
        r[25] = 2 if isdir else 0
        r[28:32] = struct.pack("<H", 1) + struct.pack(">H", 1)
        r[32] = len(n)
        r[33:33 + len(n)] = n
        return bytes(r)

    def lay(d, parent=None):
        me = alloc(S)
        ents = []
        for k, v in sorted(d.items()):
            if isinstance(v, dict):
                ents.append(rec(k.upper(), lay(v, me), S, True))
            else:
                lba = alloc(len(v))
                data.append((lba, v))
                ents.append(rec(k.upper() + ";1", lba, len(v), False))
        data.append((me, rec(b"\0", me, S, True) + rec(b"\1", parent or me, S, True) + b"".join(ents)))
        return me
    root = lay(tree)
    total = nxt[0] + 64
    pvd = bytearray(S)
    pvd[0], pvd[1:6], pvd[6] = 1, b"CD001", 1
    pvd[40:72] = label.ljust(32).encode()
    pvd[80:88] = struct.pack("<I", total) + struct.pack(">I", total)
    for off in (120, 124):
        pvd[off:off + 4] = struct.pack("<H", 1) + struct.pack(">H", 1)
    pvd[128:132] = struct.pack("<H", S) + struct.pack(">H", S)
    pvd[156:190] = rec(b"\0", root, S, True)
    pvd[881] = 1
    term = bytearray(S)
    term[0], term[1:6], term[6] = 255, b"CD001", 1
    mbr = bytearray(512)                 # гибридный образ: таблица разделов, как у настоящих ISO Ubuntu
    mbr[446 + 4] = 0x17
    mbr[510:512] = b"\x55\xaa"
    with open(path, "wb") as f:
        f.truncate(total * S)
        f.write(mbr)
        f.seek(16 * S)
        f.write(pvd)
        f.write(term)
        for lba, b in data:
            f.seek(lba * S)
            f.write(b)


def shot(widget, name, size=None):
    try:
        if size:
            widget.resize(*size)
        widget.show()
        pump(500)
        widget.grab().save(os.path.join(OUT, name + ".png"))
        print("ok  ", name)
    except Exception:  # noqa: BLE001
        FAILED.append(name)
        print("FAIL", name)
        traceback.print_exc()


def run(mode):
    from prismfiles import app as appmod, theme
    from prismfiles.quicklook import QuickLook
    from prismfiles.help import HelpDialog
    from prismfiles.dialogs import SettingsDialog
    from prismfiles.opsqueue import OpsWindow
    from prismfiles.about import AboutDialog
    theme.theme.apply(mode, "#3584e4")
    d, photos = sample_tree()
    w = appmod.MainWindow([d])
    w.resize(1400, 860)
    w.show()
    pump(800)
    shot(w, f"{mode}-01-main")
    w.navigate(photos)
    pump(1500)
    shot(w, f"{mode}-02-gallery")
    w.navigate(d)
    w.set_view_mode("details")
    pump(500)
    shot(w, f"{mode}-03-details")
    w.set_view_mode("icons")
    w.set_dual(True)
    pump(500)
    shot(w, f"{mode}-04-dual")
    w.set_dual(False)
    from prismfiles.utils import COMPUTER_LOCATION
    w.navigate(COMPUTER_LOCATION)
    pump(800)
    shot(w, f"{mode}-05-computer")
    w.navigate(d)
    pump(300)
    try:
        w.toggle_terminal()
        pump(1200)
        shot(w, f"{mode}-06-terminal")
        w.toggle_terminal()
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    shot(QuickLook([os.path.join(photos, "IMG_2040.jpg"), os.path.join(d, "Заметки.md")], 0, w), f"{mode}-07-quicklook",
         (1000, 720))
    shot(SettingsDialog(w.cfg, w), f"{mode}-08-settings", (1060, 720))
    shot(HelpDialog(w, "new"), f"{mode}-09-help")
    shot(OpsWindow(w.ops, w), f"{mode}-10-operations")
    shot(AboutDialog(w), f"{mode}-11-about")
    try:
        from prismfiles import vaults
        shot(vaults._dialogs()[0](w), f"{mode}-12-vault")
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    try:
        from prismfiles.filecompare import CompareFilesDialog
        a, b = os.path.join(d, "Заметки.md"), os.path.join(d, "readme.txt")
        shot(CompareFilesDialog(a, b, w), f"{mode}-13-compare-files", (1000, 640))
    except ImportError:
        pass
    for page, n in (("sidebar", "14-settings-sidebar"), ("keys", "15-settings-keys")):
        try:
            shot(SettingsDialog(w.cfg, w, start_page=page), f"{mode}-{n}", (1060, 720))
        except Exception:  # noqa: BLE001
            traceback.print_exc()
    try:
        from prismfiles.batchphotos import BatchPhotosDialog
        pics = sorted(os.path.join(photos, x) for x in os.listdir(photos))[:6]
        dlg = BatchPhotosDialog(pics, w)
        dlg._update_preview()
        shot(dlg, f"{mode}-16-batch-photos", (1000, 660))
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    try:
        from prismfiles import notes
        notes.store().set(os.path.join(d, "Заметки.md"), "Договор подписан, оригинал у бухгалтера")
        w.navigate(d)
        pump(500)
        w.page().select_paths([os.path.join(d, "Заметки.md")])
        pump(500)
        shot(w, f"{mode}-17-note-preview")
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    try:
        from prismfiles.dialogs import BatchRenameDialog
        files = sorted(os.path.join(photos, x) for x in os.listdir(photos))[:6]
        dlg = BatchRenameDialog(files, w)
        dlg.mode.setCurrentIndex(2)
        dlg.a.setText("Отпуск ###")
        pump(200)
        shot(dlg, f"{mode}-18-batch-rename", (820, 600))
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    try:
        junk = os.path.join(d, "Старый отчёт.txt")
        with open(junk, "w") as f:
            f.write("x")
        from prismfiles import fileops
        fileops.move_to_trash(junk)
        w.open_trash()
        pump(800)
        shot(w, f"{mode}-19-trash")
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    # запись образа и мультизагрузочная флешка (окна открываются отдельно, без флешки — как при первом запуске)
    from prismfiles import tasks
    try:
        os.makedirs(os.path.join(_HOME, "iso"), exist_ok=True)
        iso = os.path.join(_HOME, "iso", "ubuntu-24.04.2-desktop-amd64.iso")
        fake_iso(iso, "Ubuntu 24.04.2 LTS amd64", {
            ".disk": {"info": b"Ubuntu 24.04.2 LTS \"Noble Numbat\" - Release amd64 (20250215)"},
            "casper": {"vmlinuz": b"k" * 4096, "initrd": b"i" * 4096},
            "boot": {"grub": {"grub.cfg": b"menuentry 'Try or Install Ubuntu' {}"}},
            "EFI": {"boot": {"bootx64.efi": b"MZ" + b"e" * 4000}}})
        from prismfiles import usbwriter
        usbwriter.dialog(iso, w)
        pump(1500)
        shot(tasks._windows[-1], f"{mode}-20-usb-write", (760, 860))
        tasks._windows[-1].close()
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    try:
        from prismfiles import multiboot
        multiboot.dialog(w)
        pump(1500)
        shot(tasks._windows[-1], f"{mode}-21-multiboot", (720, 640))
        tasks._windows[-1].close()
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    w.close()
    pump(200)


if __name__ == "__main__":
    for m in ("light", "dark"):
        run(m)
    print(f"\n{len(os.listdir(OUT))} снимков в {OUT}" + (f", ошибки: {', '.join(FAILED)}" if FAILED else ""))
    sys.exit(1 if FAILED else 0)
