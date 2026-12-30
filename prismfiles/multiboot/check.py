"""«Проверить флешку»: всё ли на месте для загрузки — меню, загрузчики UEFI и BIOS, файлы Windows и Стрельца.
Только читает (загрузочный раздел подключает на время проверки). Что можно исправить само, помечено в «fix»:
пути, которые надо удалить, чтобы при обновлении окна программа записала их заново."""
import os
import re
import shutil
import subprocess

from PySide6.QtCore import QThread, Signal

from ..i18n import tr

OK, WARN, ERR = "ok", "warn", "error"


def _size(path):
    try:
        return os.path.getsize(path) if os.path.isfile(path) and not os.path.islink(path) else -1
    except OSError:
        return -1


def _leftovers(root, depth=3):
    """Недописанные копии (.part, .new) — остаются, если запись прервали. Пути относительно root."""
    found = []
    root = os.path.realpath(root)
    for cur, dirs, files in os.walk(root):
        if cur[len(root):].count(os.sep) >= depth:
            dirs[:] = []
        dirs[:] = [x for x in dirs if not x.startswith(".Trash")]
        for f in files:
            if re.search(r"\.(part|new)$", f):
                found.append(os.path.relpath(os.path.join(cur, f), root))
    return found


def _state(path):
    import json
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def check_data(mount, items):
    """Раздел с образами: меню и его актуальность."""
    res = []
    d = os.path.join(mount, DIR)
    bad = [n for n in ("menu.cfg", "menu-gfx.cfg", "menu-text.cfg") if _size(os.path.join(d, n)) <= 0]
    if not bad:
        try:
            with open(os.path.join(d, "menu.cfg"), encoding="utf-8") as f:
                main = f.read()
        except OSError:
            main = ""
        bad = [n for n in ("menu-gfx.cfg", "menu-text.cfg") if n not in main]
    if bad:
        res.append({"level": ERR, "text": tr('Меню загрузки повреждено или неполное: {0}.').format(", ".join(bad)),
                    "fix": [("data", f"{DIR}/state.json")]})
    else:
        sig, busy = _signature(mount)
        if not busy and sig != _saved_signature(mount):
            res.append({"level": WARN, "text": tr('Меню загрузки не совпадает с образами на флешке.'),
                        "fix": [("data", f"{DIR}/state.json")]})
        else:
            n = sum(1 for _p, i in items if i.get("ok"))
            res.append({"level": OK, "text": tr('Меню загрузки на месте. Пунктов с образами: {0}.').format(n)})
    left = [x for x in _leftovers(os.path.join(mount, ISO_DIR), 2)]
    left += [f"{DIR}/{x}" for x in _leftovers(d, 2)]
    left = [x if x.startswith(DIR + "/") else f"{ISO_DIR}/{x}" for x in left]
    if left:
        res.append({"level": WARN, "text": tr('Недописанные файлы от прерванной записи: {0}.').format(
            ", ".join(os.path.basename(x) for x in left)), "fix": [("data", x) for x in left]})
    return res


def check_esp(esp, mount, items):
    """Загрузочный раздел FAT: загрузчики, Windows, Стрелец, проверка памяти."""
    res = []
    boot = os.path.join(esp, "EFI", "BOOT")
    loader = next((os.path.join(boot, n) for n in (os.listdir(boot) if os.path.isdir(boot) else [])
                   if n.lower() == "bootx64.efi"), os.path.join(boot, "BOOTX64.EFI"))
    mods = os.path.join(esp, "boot", "grub", "x86_64-efi", "normal.mod")
    have = ""
    try:
        with open(os.path.join(esp, "EFI", "prism", "grub-plain")) as f:
            have = f.read().strip()
    except OSError:
        pass
    if _size(loader) <= 0 or _size(mods) <= 0:
        res.append({"level": ERR, "text": tr('Загрузчик меню для UEFI повреждён или неполный.'),
                    "fix": [("esp", "EFI/prism/grub-plain"), ("mkdir", "EFI/BOOT")]})
    elif have != GRUB_PLAIN_VER:
        res.append({"level": WARN, "text": tr('Загрузчик меню для UEFI устарел — будет обновлён.'),
                    "fix": [("esp", "EFI/prism/grub-plain")]})
    else:
        res.append({"level": OK, "text": tr('Загрузчик меню для UEFI на месте.')})
    if _size(os.path.join(esp, "boot", "grub", "grub.cfg")) <= 0:
        res.append({"level": ERR, "text": tr('Нет начального меню загрузчика (boot/grub/grub.cfg) — подготовьте '
                                             'флешку заново.')})
    if _size(os.path.join(esp, "boot", "grub", "i386-pc", "normal.mod")) <= 0:
        res.append({"level": WARN, "text": tr('Нет загрузчика для старых компьютеров (BIOS). В режиме UEFI флешка '
                                              'работает; для BIOS подготовьте флешку заново.')})
    else:
        res.append({"level": OK, "text": tr('Загрузчик для старых компьютеров (BIOS) на месте.')})

    def payload(kind_ok, state_name, label, need_wim):
        st = _state(os.path.join(esp, "EFI", "prism", state_name))
        if not kind_ok:
            return
        if st is None:
            res.append({"level": WARN, "text": tr('{0}: загрузочные файлы ещё не записаны.').format(label),
                        "fix": []})
            return
        files = _state_files(st)
        broken = [n for n in files if _size(os.path.join(esp, n)) <= 0]
        if need_wim and not any(n.lower().endswith(".wim") for n in files):
            broken.append("*.wim")
        iso = st.get("iso") or ""
        if broken:
            res.append({"level": ERR, "text": tr('{0}: не хватает загрузочных файлов: {1}.').format(
                label, ", ".join(broken[:4]) + (" …" if len(broken) > 4 else "")),
                "fix": [("stale", f"EFI/prism/{state_name}")]})
        elif iso and not os.path.isfile(os.path.join(mount, iso)):
            res.append({"level": WARN, "text": tr('{0}: загрузочные файлы взяты из образа, которого уже нет на '
                                                  'флешке.').format(label),
                        "fix": [("stale", f"EFI/prism/{state_name}")]})
        else:
            res.append({"level": OK, "text": tr('{0}: загрузочные файлы на месте ({1}).').format(
                label, os.path.basename(iso) or "—")})

    payload(any(i.get("windows") and i.get("ok") and "x64" in (i.get("archs") or ["x64"]) for _p, i in items),
            "win.json", "Windows", True)
    payload(any(i.get("strelec") and i.get("ok") for _p, i in items), PE_STATE, "WinPE", True)

    srcs = [n for n in MEMTEST_SRC if memtest_source(n)]
    have_src = bool(srcs)
    on_stick = [n for n in MEMTEST_SRC if _size(os.path.join(esp, "EFI", "prism", n)) > 0]
    have_dst = bool(on_stick) and all(n in on_stick for n in srcs)
    if have_dst:
        res.append({"level": OK, "text": tr('Проверка памяти (memtest86+) на месте.')})
    elif have_src:
        res.append({"level": WARN, "text": tr('Проверки памяти нет на флешке — будет записана.'), "fix": []})
    else:
        res.append({"level": WARN, "text": tr('Проверки памяти нет: установите на компьютере пакет memtest86+.')})
    left = _leftovers(esp, 4)
    if left:
        res.append({"level": WARN, "text": tr('Недописанные файлы от прерванной записи: {0}.').format(
            ", ".join(os.path.basename(x) for x in left[:4])), "fix": [("esp", x) for x in left]})
    try:
        free = shutil.disk_usage(esp).free
        res.append({"level": OK, "text": tr('Свободно на загрузочном разделе: {0}.').format(human_size(free))})
    except OSError:
        pass
    return res


def _mounted_esp(mount):
    """(устройство, точка подключения, подключили ли сами)."""
    dev, mnt = esp_of(mount)
    if not dev or mnt:
        return dev, mnt, False
    try:
        r = subprocess.run(["udisksctl", "mount", "-b", dev, "--no-user-interaction"], capture_output=True,
                           text=True, timeout=30)
        m = re.search(r" at (.+?)\.?$", r.stdout.strip())
        mnt = m.group(1).strip() if m else esp_of(mount)[1]
    except (OSError, subprocess.SubprocessError):
        mnt = ""
    return dev, mnt, bool(mnt)


def _unmount(dev):
    try:
        os.sync()
        subprocess.run(["udisksctl", "unmount", "-b", dev, "--no-user-interaction"], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        pass


def check_stick(mount, items):
    res = check_data(mount, items)
    dev, esp, here = _mounted_esp(mount)
    if not esp:
        res.append({"level": ERR, "text": tr('Загрузочный раздел флешки не найден или не подключается — '
                                             'подготовьте флешку заново.')})
        return res
    try:
        res += check_esp(esp, mount, items)
    finally:
        if here:
            _unmount(dev)
    return res


def apply_fixes(mount, fixes):
    """Удалить то, что программа сама запишет заново при обновлении окна. Только внутри разделов флешки."""
    data = [r for w, r in fixes if w == "data"]
    esp_rel = [(w, r) for w, r in fixes if w in ("esp", "mkdir", "stale")]
    _rm(mount, data)
    if not esp_rel:
        return True
    dev, esp, here = _mounted_esp(mount)
    if not esp:
        return False
    try:
        for w, r in esp_rel:
            r = _safe_rel(r)
            if not r:
                continue
            if w == "mkdir":
                os.makedirs(os.path.join(esp, r), exist_ok=True)
            elif w == "stale":
                # список файлов оставляем — по нему старые файлы удалятся до копирования (иначе не хватит места),
                # а отметка «устарело» заставит записать набор заново
                import json
                st = _state(os.path.join(esp, r))
                if st is not None:
                    st["stale"] = True
                    with open(os.path.join(esp, r), "w", encoding="utf-8") as f:
                        json.dump(st, f)
                        f.flush()
                        os.fsync(f.fileno())
            else:
                _rm(esp, [r])
    except OSError:
        return False
    finally:
        if here:
            _unmount(dev)
    return True


def results_dialog(parent, res):
    """Окно с итогом проверки. Возвращает True, если нажали «Исправить»."""
    from html import escape
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout
    from PySide6.QtCore import Qt
    from ..csd import CsdDialog
    from .. import icons
    errors = sum(r["level"] == ERR for r in res)
    warns = sum(r["level"] == WARN for r in res)
    fixable = any("fix" in r and r["level"] != OK for r in res)
    dlg = CsdDialog(parent)
    dlg.setWindowTitle(tr('Проверить флешку'))
    dlg.setMinimumWidth(640)
    lay = QVBoxLayout(dlg)
    lay.setContentsMargins(22, 18, 22, 16)
    lay.setSpacing(12)
    head = QHBoxLayout()
    ic = QLabel()
    color = "#c01c28" if errors else ("#e5a50a" if warns else "#26a269")
    ic.setPixmap(icons.svg_icon("info" if errors or warns else "check", color, size=36).pixmap(36, 36))
    head.addWidget(ic)
    title = QLabel(tr('Всё в порядке: флешка готова к загрузке.') if not errors and not warns else
                   tr('Ошибок: {0}, предупреждений: {1}.').format(errors, warns))
    title.setStyleSheet("font-size: 15px; font-weight: 600;")
    head.addWidget(title, 1)
    lay.addLayout(head)
    mark = {OK: ("✔", "#26a269"), WARN: ("⚠", "#e5a50a"), ERR: ("✖", "#c01c28")}
    rows = "".join(
        f'<tr><td style="padding:3px 10px 3px 0; color:{mark[r["level"]][1]}; font-weight:700">'
        f'{mark[r["level"]][0]}</td><td style="padding:3px 0">{escape(r["text"])}</td></tr>'
        for r in sorted(res, key=lambda r: {ERR: 0, WARN: 1, OK: 2}[r["level"]]))
    body = QLabel(f"<table>{rows}</table>")
    body.setTextFormat(Qt.RichText)
    body.setWordWrap(True)
    body.setTextInteractionFlags(Qt.TextSelectableByMouse)
    lay.addWidget(body)
    if fixable:
        note = QLabel(tr('«Исправить» удалит повреждённые и недописанные файлы, и программа сразу запишет их заново. '
                         'Образы на флешке не трогаются.'))
        note.setWordWrap(True)
        note.setObjectName("Muted")
        lay.addWidget(note)
    brow = QHBoxLayout()
    brow.addStretch()
    pick = {"fix": False}
    close = QPushButton(tr('Закрыть'))
    close.clicked.connect(dlg.reject)
    brow.addWidget(close)
    if fixable:
        fix = QPushButton(icons.svg_icon("check"), tr('Исправить'))
        fix.setObjectName("Primary")
        fix.setDefault(True)

        def go():
            pick["fix"] = True
            dlg.accept()
        fix.clicked.connect(go)
        brow.addWidget(fix)
    else:
        close.setObjectName("Primary")
        close.setDefault(True)
    lay.addLayout(brow)
    dlg.exec()
    return pick["fix"]


class Checker(QThread):
    done = Signal(object)          # список результатов или None (ошибка)

    def __init__(self, mount, items, fixes=None):
        super().__init__()
        self.mount, self.items, self.fixes = mount, items, fixes

    def run(self):
        import traceback
        try:
            if self.fixes is not None:
                _mb_log("check: исправление " + repr(self.fixes))
                self.done.emit(apply_fixes(self.mount, self.fixes))
                return
            res = check_stick(self.mount, self.items)
            _mb_log("check: " + "; ".join(f"{r['level']}: {r['text']}" for r in res))
            self.done.emit(res)
        except Exception:  # noqa: BLE001
            _mb_log("check: " + traceback.format_exc())
            self.done.emit(None)


from ..utils import human_size  # noqa: E402,F401
from .common import DIR, ISO_DIR, _mb_log, _rm, _safe_rel, _state_files  # noqa: E402,F401
from .grub import GRUB_PLAIN_VER  # noqa: E402,F401
from .menu import _saved_signature, _signature  # noqa: E402,F401
from .usb import esp_of  # noqa: E402,F401
from .windows import MEMTEST_SRC, PE_STATE, memtest_source  # noqa: E402,F401
