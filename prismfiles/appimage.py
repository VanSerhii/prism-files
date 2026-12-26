"""Запуск файлов AppImage из файлового менеджера и добавление их в меню приложений.

AppImage — программа одним файлом. Чтобы её запустить, файлу нужно право на запуск; программа спрашивает
разрешения один раз (это программа из интернета — пользователь должен понимать, что запускает).
Тонкости Ubuntu 22.04+ и Mint:
* нет libfuse2 — AppImage не монтируется; тогда запускаем с APPIMAGE_EXTRACT_AND_RUN=1 (работает без FUSE,
  только запуск медленнее) и подсказываем, какой пакет поставить;
* программы на Electron падают из-за ограничения песочницы Chromium (AppArmor, Ubuntu 24.04+) — предлагаем
  запуск с --no-sandbox, объяснив, что это значит.
"""
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time

from .i18n import tr

APPS_DIR = os.path.expanduser("~/.local/share/applications")
ICONS_DIR = os.path.expanduser("~/.local/share/icons/prism-files-appimage")


def is_appimage(path):
    """Файл AppImage: расширение .AppImage или подпись «AI» в заголовке ELF (тип 1 и 2)."""
    if os.path.isdir(path):
        return False
    if path.lower().endswith(".appimage"):
        return True
    try:
        with open(path, "rb") as f:
            head = f.read(11)
    except OSError:
        return False
    return head[:4] == b"\x7fELF" and head[8:10] == b"AI" and head[10:11] in (b"\x01", b"\x02")


def is_executable(path):
    return os.access(path, os.X_OK)


def make_executable(path):
    st = os.stat(path)
    os.chmod(path, st.st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def have_fuse2():
    try:
        r = subprocess.run(["ldconfig", "-p"], capture_output=True, text=True, timeout=10)
        return "libfuse.so.2" in r.stdout
    except (OSError, subprocess.SubprocessError):
        return any(os.path.exists(p) for p in ("/usr/lib/x86_64-linux-gnu/libfuse.so.2", "/lib/x86_64-linux-gnu/libfuse.so.2",
                                               "/usr/lib64/libfuse.so.2", "/usr/lib/libfuse.so.2"))


def fuse_package():
    """Пакет с libfuse2 для этой системы (в Ubuntu 24.04+ он называется libfuse2t64)."""
    try:
        r = subprocess.run(["apt-cache", "policy", "libfuse2t64"], capture_output=True, text=True, timeout=15)
        if "Candidate:" in r.stdout and "(none)" not in r.stdout:
            return "libfuse2t64"
    except (OSError, subprocess.SubprocessError):
        pass
    return "libfuse2"


def _env(extract):
    env = dict(os.environ)
    if extract:
        env["APPIMAGE_EXTRACT_AND_RUN"] = "1"      # без FUSE: распаковать во временную папку и запустить
    return env


def start(path, no_sandbox=False, extract=None):
    """Запустить AppImage отдельно от файлового менеджера. Возвращает (процесс, файл журнала)."""
    if extract is None:
        extract = not have_fuse2()
    log = tempfile.NamedTemporaryFile(prefix="prism-appimage-", suffix=".log", delete=False)
    args = [os.path.abspath(path)] + (["--no-sandbox"] if no_sandbox else [])
    p = subprocess.Popen(args, cwd=os.path.dirname(os.path.abspath(path)) or None, env=_env(extract),
                         stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    log.close()
    return p, log.name


def watch(proc, logname, seconds=6.0):
    """Подождать несколько секунд: если программа сразу закрылась с ошибкой — вернуть (код, текст вывода)."""
    end = time.time() + seconds
    while time.time() < end:
        rc = proc.poll()
        if rc is not None:
            text = ""
            try:
                with open(logname, encoding="utf-8", errors="replace") as f:
                    text = f.read()[-4000:]
            except OSError:
                pass
            return rc, text
        time.sleep(0.2)
    return None, ""


LIB_PACKAGES = {      # частые библиотеки, которых нет в чистой Ubuntu/Mint, — и пакеты с ними
    "libOpenGL.so.0": "libopengl0", "libGL.so.1": "libgl1", "libEGL.so.1": "libegl1", "libGLX.so.0": "libglx0",
    "libxcb-cursor.so.0": "libxcb-cursor0", "libxcb-xinerama.so.0": "libxcb-xinerama0",
    "libxkbcommon-x11.so.0": "libxkbcommon-x11-0", "libnss3.so": "libnss3", "libfuse.so.2": "libfuse2t64",
    "libasound.so.2": "libasound2t64", "libgtk-3.so.0": "libgtk-3-0t64", "libatk-bridge-2.0.so.0": "libatk-bridge2.0-0t64",
    "libgbm.so.1": "libgbm1", "libxshmfence.so.1": "libxshmfence1", "libsecret-1.so.0": "libsecret-1-0",
    "libportaudio.so.2": "libportaudio2", "libjack.so.0": "libjack-jackd2-0", "libpulse.so.0": "libpulse0",
}


def missing_lib(text):
    """Имя библиотеки из «error while loading shared libraries: X: cannot open shared object file»."""
    m = re.search(r"error while loading shared libraries:\s*([^\s:]+)", text or "")
    return m.group(1) if m else ""


def _apt_has(pkg):
    try:
        r = subprocess.run(["apt-cache", "policy", pkg], capture_output=True, text=True, timeout=15)
        return "Candidate:" in r.stdout and "Candidate: (none)" not in r.stdout
    except (OSError, subprocess.SubprocessError):
        return False


def lib_package(lib):
    """Пакет, в котором есть библиотека: из списка, иначе по имени (libFoo.so.1 → libfoo1, libfoo1t64)."""
    cand = []
    if lib in LIB_PACKAGES:
        cand.append(LIB_PACKAGES[lib])
    m = re.match(r"(lib[^.]+)\.so\.(\d+)", lib)
    if m:
        base = m.group(1).lower().replace("_", "-")
        num = m.group(2)
        sep = "-" if base[-1].isdigit() else ""
        cand += [base + sep + num, base + sep + num + "t64"]
    for c in cand:
        for v in (c, c + "t64") if not c.endswith("t64") else (c,):
            if _apt_has(v):
                return v
    return ""


def install_package(pkg):
    """Поставить пакет через pkexec (пароль спросит система). True — установлен."""
    try:
        r = subprocess.run(["pkexec", "apt-get", "install", "-y", pkg], capture_output=True, text=True, timeout=900)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def problem(rc, text):
    """Что случилось по выводу программы: 'sandbox', 'fuse', 'lib' или '' (иная ошибка / всё хорошо)."""
    if rc in (None, 0):
        return ""
    low = text.lower()
    if missing_lib(text) and "libfuse.so.2" not in low:
        return "lib"
    if "sandbox" in low and ("suid" in low or "no-sandbox" in low or "namespace" in low):
        return "sandbox"
    if "libfuse.so.2" in low or "fuse" in low and ("dlopen" in low or "mount" in low):
        return "fuse"
    return "other"


# ---------- меню приложений ----------

def _slug(path):
    name = os.path.basename(path)
    name = re.sub(r"\.appimage$", "", name, flags=re.I)
    return re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-").lower() or "appimage"


def desktop_path(path):
    return os.path.join(APPS_DIR, f"prism-appimage-{_slug(path)}.desktop")


def in_menu(path):
    return os.path.isfile(desktop_path(path))


def _extract_meta(path):
    """Достать из AppImage его .desktop и значок (без запуска самой программы). Возвращает (dict, icon|None)."""
    meta, icon = {}, None
    tmp = tempfile.mkdtemp(prefix="prism-appimage-meta-")
    try:
        for pattern in ("*.desktop", ".DirIcon", "*.png", "*.svg"):
            try:
                subprocess.run([os.path.abspath(path), "--appimage-extract", pattern], cwd=tmp, env=_env(False),
                               capture_output=True, timeout=60)
            except (OSError, subprocess.SubprocessError):
                pass
        root = os.path.join(tmp, "squashfs-root")
        if os.path.isdir(root):
            for n in os.listdir(root):
                if n.endswith(".desktop"):
                    try:
                        with open(os.path.join(root, n), encoding="utf-8", errors="replace") as f:
                            sect = False
                            for line in f:
                                line = line.strip()
                                if line.startswith("["):
                                    sect = line == "[Desktop Entry]"
                                elif sect and "=" in line:
                                    k, v = line.split("=", 1)
                                    meta.setdefault(k.strip(), v.strip())
                    except OSError:
                        pass
                    break
            cand = []
            di = os.path.join(root, ".DirIcon")
            if os.path.exists(di):
                cand.append(os.path.realpath(di))
            want = meta.get("Icon", "")
            for n in os.listdir(root):
                if want and os.path.splitext(n)[0] == want:
                    cand.append(os.path.join(root, n))
            for c in cand:
                if os.path.isfile(c):
                    ext = ".svg" if c.endswith(".svg") else ".png"
                    os.makedirs(ICONS_DIR, exist_ok=True)
                    icon = os.path.join(ICONS_DIR, _slug(path) + ext)
                    shutil.copyfile(c, icon)
                    break
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return meta, icon


def add_to_menu(path, no_sandbox=False):
    """Создать ярлык в меню приложений (~/.local/share/applications). Файл AppImage остаётся на месте."""
    path = os.path.abspath(path)
    if not is_executable(path):
        make_executable(path)
    meta, icon = _extract_meta(path)
    name = meta.get("Name") or re.sub(r"\.appimage$", "", os.path.basename(path), flags=re.I)
    q = path.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
    exe = f'"{q}"' + (" --no-sandbox" if no_sandbox else "") + " %U"
    if not have_fuse2():
        exe = "env APPIMAGE_EXTRACT_AND_RUN=1 " + exe
    lines = ["[Desktop Entry]", "Type=Application", f"Name={name}", f"Exec={exe}",
             f"Icon={icon or 'application-x-executable'}", "Terminal=false",
             f"Comment={meta.get('Comment', 'AppImage')}", f"X-Prism-AppImage={path}"]
    for k in ("Categories", "MimeType", "StartupWMClass", "Keywords"):
        if meta.get(k):
            lines.append(f"{k}={meta[k]}")
    os.makedirs(APPS_DIR, exist_ok=True)
    dp = desktop_path(path)
    with open(dp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(dp, 0o755)
    try:
        subprocess.run(["update-desktop-database", APPS_DIR], capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        pass
    return name


def remove_from_menu(path):
    dp = desktop_path(path)
    try:
        with open(dp, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("Icon=") and line.strip()[5:].startswith(ICONS_DIR):
                    try:
                        os.remove(line.strip()[5:])
                    except OSError:
                        pass
        os.remove(dp)
    except OSError:
        pass


# ---------- запуск из окна программы ----------

def launch(path, win):
    """Двойной щелчок по AppImage: спросить про право на запуск, запустить, при сбое — объяснить и помочь."""
    from . import csd
    name = os.path.basename(path)
    title = tr('Запуск AppImage')
    if not is_executable(path):
        ans = csd.ask(win, title,
                      tr('«{0}» — программа в формате AppImage. Чтобы её запустить, файлу нужно разрешение на '
                         'запуск. Запускайте только программы из источников, которым доверяете.').format(name),
                      [(tr('Отмена'), "no", "normal"), (tr('Разрешить и запустить'), "yes", "primary")])
        if ans != "yes":
            return
        try:
            make_executable(path)
        except OSError as e:
            csd.warning(win, title, tr('Не удалось разрешить запуск: {0}').format(e))
            return
    _run(path, win, False)


def _run(path, win, no_sandbox, extract=None):
    from . import csd
    from .utils import run_async
    name = os.path.basename(path)
    title = tr('Запуск AppImage')
    try:
        proc, logname = start(path, no_sandbox, extract)
    except OSError as e:
        csd.warning(win, title, tr('Не удалось запустить «{0}»: {1}').format(name, e))
        return
    if hasattr(win, "toast"):
        win.toast(tr('Запускаю {0}…').format(name))

    def done(res):
        rc, text = res or (None, "")
        try:
            os.remove(logname)
        except OSError:
            pass
        kind = problem(rc, text)
        if not kind:
            return
        if kind == "fuse" and not extract:
            _run(path, win, no_sandbox, True)        # без FUSE: распаковать и запустить
            return
        if kind == "sandbox" and not no_sandbox:
            ans = csd.ask(win, title,
                          tr('«{0}» закрылась сразу после запуска: в этой системе программе не разрешена её '
                             'встроенная «песочница» (так бывает с программами на Electron в Ubuntu 24.04 и новее). '
                             'Можно запустить её без песочницы — программа будет работать, но с меньшей защитой '
                             'от вредоносных страниц и файлов, которые она открывает.').format(name),
                          [(tr('Отмена'), "no", "normal"), (tr('Запустить без песочницы'), "yes", "primary")])
            if ans == "yes":
                _run(path, win, True, extract)
            return
        if kind == "lib":
            lib = missing_lib(text)

            def found(pkg):
                if not pkg:
                    csd.warning(win, title, tr('«{0}» не запускается: в системе нет библиотеки {1}. Установите '
                                               'пакет с ней и попробуйте снова.').format(name, lib))
                    return
                ans = csd.ask(win, title, tr('«{0}» не запускается: в системе нет библиотеки {1}. Её даёт пакет '
                                             '{2} из репозитория системы. Установить его? Система спросит пароль '
                                             'администратора.').format(name, lib, pkg),
                              [(tr('Отмена'), "no", "normal"), (tr('Установить и запустить'), "yes", "primary")])
                if ans != "yes":
                    return
                if hasattr(win, "toast"):
                    win.toast(tr('Устанавливаю {0}…').format(pkg))

                def installed(ok):
                    if ok:
                        _run(path, win, no_sandbox, extract)
                    else:
                        csd.warning(win, title, tr('Не удалось установить пакет {0}.').format(pkg))
                run_async(lambda: install_package(pkg), installed)
            run_async(lambda: lib_package(lib), found)
            return
        tail = "\n".join(text.strip().splitlines()[-12:])
        csd.warning(win, title, tr('«{0}» закрылась сразу после запуска (код {1}).').format(name, rc) +
                    ("\n\n" + tail if tail else ""))
    run_async(lambda: watch(proc, logname), done)
