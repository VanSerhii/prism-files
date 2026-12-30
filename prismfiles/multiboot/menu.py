"""Меню загрузки: пункты, графическое и текстовое меню, автообновление меню на флешке."""
import os
import re

from ..i18n import tr


_GRUB_PATH = re.compile(r"^/[A-Za-z0-9._+/-]+$")
_GRUB_ARG = re.compile(r"^[A-Za-z0-9._,:=/+@%-]+$")


def safe_args(args):
    """Параметры ядра из меню самого образа: только простые слова — без кавычек, ; { } $ и прочего,
    что GRUB понял бы как часть скрипта, а не как параметр."""
    return [a for a in args if isinstance(a, str) and _GRUB_ARG.match(a)]


def _entry(rel, info, persist=None):
    """Пункт меню GRUB для одного образа (persist — с хранилищем изменений, только для casper)."""
    t = info["title"] + (" — " + tr('с сохранением изменений') if persist else "")
    t = grub_str(t)
    iso = grub_str("/" + rel.replace("\\", "/").lstrip("/"))
    k, i = info["files"].get("k", ""), info["files"].get("i", "")
    # пути ядра и initrd вставляются в команды GRUB без кавычек: только простые символы
    if info["kind"] != "loopcfg" and (not i or not all(_GRUB_PATH.match(x) for x in [k] + i.split())):
        return ""
    head = f'menuentry "{t}" {{\n  set isofile="{iso}"\n  loopback loop "$isofile"\n'
    kind = info["kind"]
    if kind == "loopcfg":
        body = ('  set iso_path="$isofile"\n  export iso_path\n  set root=(loop)\n'
                '  configfile /boot/grub/loopback.cfg\n')
    elif kind == "casper":
        body = _casper_lines(k, i, safe_args(info.get("args") or []) or ["quiet", "splash", "---"], persist)
    elif kind == "debian-live":
        body = (f'  linux (loop){k} boot=live components findiso="$isofile" quiet splash\n'
                f'  initrd (loop){i}\n')
    elif kind == "fedora":
        body = ('  probe -l (loop) --set=isolabel\n'
                f'  linux (loop){k} root=live:CDLABEL=$isolabel rd.live.image iso-scan/filename="$isofile" quiet\n'
                f'  initrd (loop){i}\n')
    elif kind == "arch":
        inits = " ".join(f"(loop){x}" for x in i.split())
        body = ('  probe -u $root --set=datauuid\n'
                f'  linux (loop){k} img_dev=/dev/disk/by-uuid/$datauuid img_loop="$isofile" earlymodules=loop\n'
                f'  initrd {inits}\n')
    elif kind == "suse":
        body = (f'  linux (loop){k} iso-scan/filename="$isofile" splash=silent\n'
                f'  initrd (loop){i}\n')
    else:
        return ""
    return head + body + "}\n"


def _signature(mount, recent=True):
    """Список образов в папке iso: [(путь, размер, время)] и признак «файл ещё копируется»."""
    import time
    base = os.path.join(mount, ISO_DIR)
    sig, busy, now = [], False, time.time()
    for root, _dirs, files in os.walk(base):
        for f in files:
            p = os.path.join(root, f)
            low = f.lower()
            if low.endswith((".part", ".crdownload", ".tmp")) or f.startswith(".goutputstream"):
                busy = True
                continue
            if not low.endswith(".iso"):
                continue
            try:
                stt = os.stat(p)
            except OSError:
                continue
            if recent and now - stt.st_mtime < 8:   # файл только что менялся — копирование ещё идёт
                busy = True
            sig.append([os.path.relpath(p, mount), stt.st_size, int(stt.st_mtime)])
    return sorted(sig), busy


def _saved_signature(mount):
    import json
    try:
        with open(os.path.join(mount, DIR, "state.json"), encoding="utf-8") as f:
            st = json.load(f)
        # меню, записанное другой версией программы, пересобирается само
        return st.get("sig") if st.get("menu") == MENU_VER else None
    except (OSError, ValueError, AttributeError):
        return None


_auto_lock = None


def auto_update(only=None):
    """Пересобрать меню на подключённых флешках, где включено автообновление и образы изменились.
    Можно вызывать из фонового потока. Возвращает список обновлённых флешек."""
    import threading
    global _auto_lock
    if _auto_lock is None:
        _auto_lock = threading.Lock()
    if not _auto_lock.acquire(blocking=False):
        return []
    done = []
    try:
        for mnt in ([only] if only else mounted_sticks()):
            if not os.path.isfile(os.path.join(mnt, DIR, "menu.cfg")) or not stick_settings(mnt)["auto"]:
                continue
            sig, busy = _signature(mnt, recent=not only)    # перед извлечением копирование уже закончено
            if busy or sig == _saved_signature(mnt):
                continue
            try:
                items = write_menu(mnt)
                done.append(mnt)
                res = sync_esp(mnt, items)
                if res == "error":
                    # меню уже отмечено готовым, а загрузочный раздел не обновился — снять отметку,
                    # иначе при следующем подключении флешка будет считаться обновлённой и раздел не повторится
                    _mb_log(f"auto: ESP sync failed on {mnt}, will retry")
                    try:
                        os.remove(os.path.join(mnt, DIR, "state.json"))
                    except OSError:
                        pass
                elif res == "small":
                    _mb_log(f"auto: ESP too small on {mnt}")
            except Exception as e:  # noqa: BLE001
                _mb_log(f"auto: update failed on {mnt}: {e}")
    finally:
        _auto_lock.release()
    return done


OTHERS_CFG = r"""
submenu "{title}" {{
  insmod regexp
  set found=0
  for isofile in /iso/*.iso /iso/*/*.iso /iso/*.ISO; do
    if [ ! -f "$isofile" ]; then continue; fi
    set found=1
    regexp --set=1:name '([^/]+)$' "$isofile"
    menuentry "$name" "$isofile" {{
      set isofile="$2"
      loopback loop "$isofile"
      if [ -f (loop)/casper/vmlinuz ]; then
        probe -u $root --set=prism_uuid
        linux (loop)/casper/vmlinuz boot=casper prism_uuid=$prism_uuid "prism_path=\"$isofile\"" noprompt quiet splash ---
        if [ -f (loop)/casper/initrd.lz ]; then initrd (loop)/casper/initrd.lz {cpio}; else initrd (loop)/casper/initrd {cpio}; fi
      elif [ -f (loop)/live/vmlinuz ]; then
        linux (loop)/live/vmlinuz boot=live components findiso="$isofile" quiet splash
        initrd (loop)/live/initrd.img
      elif [ -f (loop)/boot/grub/loopback.cfg ]; then
        set iso_path="$isofile"
        export iso_path
        set root=(loop)
        configfile /boot/grub/loopback.cfg
      elif [ -f (loop)/sources/boot.wim ]; then
        echo "{win}"
        sleep 10
      else
        echo "{fail}"
        sleep 10
      fi
    }}
  done
  if [ "$found" = "0" ]; then
    menuentry "{empty}" {{ true }}
  fi
}}
"""


def _put(path, text):
    """Записать файл целиком: во временный, на диск, затем на место."""
    tmp = path + ".new"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def write_menu(mount):
    """Пересобрать меню по образам в папке /iso. Возвращает [(файл, info)]."""
    base = os.path.join(mount, ISO_DIR)
    os.makedirs(base, exist_ok=True)
    os.makedirs(os.path.join(mount, DIR), exist_ok=True)
    found = []
    for root, _dirs, files in os.walk(base):
        for f in sorted(files):
            if f.lower().endswith(".iso"):
                found.append(os.path.join(root, f))
    items = [(p, analyze(p)) for p in sorted(found, key=lambda x: x.lower())]
    items = [(_safe_name(p) if i.get("windows") else p, i) for p, i in items]
    wins = [(p, i) for p, i in items if i.get("windows") and i["ok"]]
    has_wb = bool(wins) and _sync_windows(mount)
    if wins and not has_wb:
        for _p, i in wins:
            i["ok"], i["why"] = False, tr('Загрузчик для Windows ещё не скачан — нужен интернет.')
            i["need_wimboot"] = True
    try:
        _ensure_theme(mount)
    except Exception as e:  # noqa: BLE001 — без темы меню всё равно работает
        _mb_log("multiboot theme: " + str(e))
    try:
        _write_casper_cpio(mount)
        _ensure_grubenv(mount)
    except OSError:
        pass
    lines = ['# Prism Files: меню мультизагрузочной флешки (создаётся программой заново при каждом изменении)',
             'set timeout=15', 'set default=0',
             # в UEFI — только efi_gop: драйверы из all_video (bochs, cirrus…) перенастраивают видеокарту напрямую,
             # и запущенный потом загрузчик Windows рисует полосами
             'if [ "$grub_platform" = "efi" ]; then insmod efi_gop; else insmod all_video; fi', 'insmod loopback', 'insmod iso9660',
             'insmod udf', 'insmod exfat', 'insmod part_msdos', 'insmod probe', 'insmod regexp', 'insmod loadenv',
             'if [ -z "$esp" ]; then regexp --set=1:esp "^\\(([^)]*)\\)" "$prefix"; fi',
             # запасное текстовое меню: если при старте держать Esc (на экране ничего не пишется);
             # выбор запоминается на флешке (grubenv), пункт «Graphical menu» возвращает графику
             'set prism_text=0',
             'set prism_keepvideo=1',              # по умолчанию Windows запускается в режиме экрана меню
             f'load_env -f /{DIR}/grubenv prism_text prism_keepvideo',
             'if [ "$prism_text" != 1 ]; then',
             f'  if ! sleep --interruptible 1; then set prism_text=1; save_env -f /{DIR}/grubenv prism_text; fi',
             'fi',
             'if [ "$prism_text" != 1 ]; then',
             ' if loadfont $prefix/fonts/unicode.pf2 ; then',
             # UEFI: родное разрешение экрана — Windows и Linux получают экран в режиме меню, и при 1024×768
             # на экране 1366×768 установщик Windows не помещается. Берётся первое из списка, которое есть у
             # прошивки (обычно это родное). BIOS: 1024×768 понимает любой экран.
             # «auto» не годится: после пустой строки (см. ниже) часть прошивок уже в 640×480 и GRUB его оставляет
             '  if [ "$grub_platform" = "efi" ]; then',
             '    set gfxmode=1920x1200,1920x1080,1680x1050,1600x900,1440x900,1366x768,1360x768,1280x1024,1280x800,'
             '1280x720,1024x768,auto',
             '  else set gfxmode=1024x768,800x600,auto; fi',
             '  insmod gfxterm', '  insmod png', '  insmod gfxmenu',
             f'  for f in /{DIR}/theme/*.pf2; do if [ -f "$f" ]; then loadfont "$f"; fi; done',
             f'  if [ -f /{DIR}/theme/theme.txt ]; then set theme=($root)/{DIR}/theme/theme.txt; fi',
             # пустой вывод перед включением графики: без него на части ноутбуков (Lenovo IdeaPad) экран
             # остаётся тёмным — известная ошибка GRUB, текстовый режим прошивки иначе не готовится
             '  echo ""',
             '  terminal_output gfxterm', ' fi', 'fi',
             'set menu_color_normal=light-gray/black', 'set menu_color_highlight=black/light-cyan', '']
    head = len(lines)
    wdir = os.path.join(mount, DIR, "win")
    side = {}      # файлы для пунктов Windows (какой ISO, ответы установщику): пишутся вместе с меню, не раньше
    n = 0
    for p, info in items:
        if not info["ok"]:
            continue
        rel = os.path.relpath(p, mount)
        if info.get("strelec"):
            lines.append(_pe_entry(rel, info))
            continue
        if not info.get("windows"):
            lines.append(_entry(rel, info))
            pr = persist_rel(rel)
            if info.get("kind") == "casper" and os.path.isfile(os.path.join(mount, pr)):
                lines.append(_entry(rel, info, pr))
            continue
        n += 1
        side[f"{n}.txt"] = "\\" + rel.replace("/", "\\") + "\r\n"
        from .. import winsetup
        side[f"{n}-au.xml"] = winsetup.build({"bypass": True, "no_account": True}, info.get("archs") or ["x64"])
        lines.append(_win_entry(rel, info, n, info["title"] + " — " + tr('установка'), False))
        lines.append(_win_entry(rel, info, n, info["title"] + " — " +
                                tr('без проверки TPM и учётной записи Microsoft'), True))
    st = stick_settings(mount)
    if st["others"]:
        q = lambda t: grub_str(t.replace('"', "'"))  # noqa: E731
        lines.append(OTHERS_CFG.format(
            title=q(tr('Другие образы (поиск в папке iso)')),
            win=q(tr('Windows: откройте на компьютере окно «Мультизагрузочная флешка» в Prism Files — образ появится в главном меню.')),
            fail=q(tr('Этот образ не удалось запустить автоматически.')),
            empty=q(tr('В папке iso нет образов')), cpio=CASPER_CPIO))
    q = lambda t: grub_str(t.replace('"', "'"))  # noqa: E731
    nomt = q(tr('Проверка памяти не найдена на загрузочном разделе: установите на компьютере пакет memtest86+ и '
                'откройте окно «Мультизагрузочная флешка» в Prism Files.'))
    lines.append(
        'if [ -f ($esp)/EFI/prism/memtest.efi -o -f ($esp)/EFI/prism/memtest.bin ]; then\n'
        f'menuentry "{q(tr("Проверка оперативной памяти (memtest86+)"))}" {{\n'
        '  if [ "$grub_platform" = "efi" ]; then\n'
        '    if [ -f ($esp)/EFI/prism/memtest.efi ]; then chainloader ($esp)/EFI/prism/memtest.efi; boot; fi\n'
        '  elif [ -f ($esp)/EFI/prism/memtest.bin ]; then\n'
        '    insmod linux16\n    linux16 ($esp)/EFI/prism/memtest.bin\n    boot\n  fi\n'
        f'  echo "{nomt}"\n  sleep 15\n}}\nfi\n')
    # режим экрана для Windows/WinPE в UEFI: запоминается на флешке (grubenv)
    flip = (f'save_env -f /{DIR}/grubenv prism_keepvideo; configfile /{DIR}/menu.cfg')
    lines.append(
        'if [ "$grub_platform" = "efi" ]; then\n'
        '  if [ "$prism_keepvideo" = 1 ]; then\n'
        f'    menuentry "{q(tr("Режим экрана для Windows: как у меню (выбрать — переключить)"))}" '
        f'{{ set prism_keepvideo=0; {flip} }}\n'
        '  else\n'
        f'    menuentry "{q(tr("Режим экрана для Windows: стандартный (выбрать — переключить)"))}" '
        f'{{ set prism_keepvideo=1; {flip} }}\n'
        '  fi\nfi\n')
    lines += ['menuentry "' + q(tr('Перезагрузить')) + '" { reboot }',
              'menuentry "' + q(tr('Выключить')) + '" { halt }']
    # текстовое меню: те же пункты, но надписи латиницей (в текстовом режиме прошивки кириллицы нет)
    body = "\n".join(lines[head:])
    text_body = re.sub(r'((?:menuentry|submenu|echo) ")([^"]*)(")', lambda m: m.group(1) + _ascii(m.group(2)) + m.group(3),
                       body)
    text_body += (f'\nmenuentry "Graphical menu" {{ set prism_text=0; save_env -f /{DIR}/grubenv prism_text; '
                  f'configfile /{DIR}/menu.cfg }}\n')
    # два отдельных файла: большой блок if…else с пунктами меню внутри GRUB разбирал неверно
    lines = lines[:head] + [f'if [ "$prism_text" = 1 ]; then source /{DIR}/menu-text.cfg; '
                            f'else source /{DIR}/menu-gfx.cfg; fi', '']
    # сначала две части меню, потом главный файл, последним — отметка «меню готово»: если запись прервётся,
    # отметки нет, и при следующем подключении флешки меню пересоберётся. Каждый файл — сначала на флешку
    # (fsync), потом на своё место: после выключения питания там не окажется пустого файла
    if side:
        os.makedirs(wdir, exist_ok=True)
    for name, text in side.items():
        _put(os.path.join(wdir, name), text)
    for name, text in (("menu-text.cfg", text_body), ("menu-gfx.cfg", body + "\n"), ("menu.cfg", "\n".join(lines))):
        _put(os.path.join(mount, DIR, name), text)
    try:                                         # лишние файлы прежних пунктов Windows — после нового меню
        for f in os.listdir(wdir):
            if f not in side and os.path.isfile(os.path.join(wdir, f)):
                os.remove(os.path.join(wdir, f))
    except OSError:
        pass
    try:
        import json
        sig, _busy = _signature(mount)
        _put(os.path.join(mount, DIR, "state.json"), json.dumps({"sig": sig, "menu": MENU_VER}))
    except OSError:
        pass
    return items


# Имена из соседних частей — в конце файла: функции обращаются к ним только при вызове,
# так части могут ссылаться друг на друга без круговых импортов.
from .analyzer import analyze  # noqa: E402,F401
from .common import DIR, ISO_DIR, MENU_VER, _ascii, _mb_log, _safe_name, grub_str  # noqa: E402,F401
from .grub import _ensure_theme  # noqa: E402,F401
from .linux import CASPER_CPIO, _casper_lines, _write_casper_cpio, persist_rel  # noqa: E402,F401
from .usb import mounted_sticks, stick_settings  # noqa: E402,F401
from .windows import _ensure_grubenv, _pe_entry, _sync_windows, _win_entry, sync_esp  # noqa: E402,F401
