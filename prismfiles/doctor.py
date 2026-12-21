# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Проверка и восстановление окружения Qt. Работает без Qt (его как раз может не быть).

  python -m prismfiles.doctor            — проверить
  python -m prismfiles.doctor --repair   — переустановить проверенную версию Qt начисто

Программа вызывает проверку сама при запуске: если библиотеки Qt повреждены
(например, после ручной смены версии PySide6), она восстанавливает их и открывается.
"""
import os
import subprocess
import sys
import time

APP_ID = "prism-files"
HERE = os.path.dirname(os.path.abspath(__file__))
PIN_FILE = os.path.join(HERE, "data", "qt-version")
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), APP_ID)
LOG_PATH = os.path.join(CACHE, "prism-files.log")
REQUIRED = ("PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets", "PySide6.QtSvg", "PySide6.QtDBus")
# пакеты, которые программе не нужны; при разных версиях они перезаписывают общие файлы Qt
EXTRAS = ("PySide6", "PySide6_Addons", "PySide6-Addons", "PySide6_WebEngine", "PySide6_Pdf")


def pinned_version():
    try:
        with open(PIN_FILE, encoding="utf-8") as f:
            v = f.read().strip()
            return v or None
    except OSError:
        return None


def log(text):
    try:
        os.makedirs(CACHE, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"doctor: {text}\n")
    except OSError:
        pass


def check(python=None):
    """Пустая строка — всё в порядке, иначе текст ошибки. Проверка идёт в отдельном процессе,
    чтобы сломанная библиотека не уронила сам процесс проверки."""
    code = "import " + ", ".join(REQUIRED) + "; from PySide6.QtWidgets import QApplication; print('ok')"
    try:
        r = subprocess.run([python or sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                           env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
    except Exception as e:  # noqa: BLE001
        return str(e)
    if r.returncode == 0 and "ok" in r.stdout:
        return ""
    return (r.stderr or r.stdout or f"exit {r.returncode}").strip().splitlines()[-1][:300]


def notify(title, body):
    for cmd in (["notify-send", "-a", "Prism Files", "-i", APP_ID, title, body],):
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except OSError:
            pass


def repair(python=None, quiet=False):
    """Удалить лишние пакеты Qt и поставить проверенную версию начисто. True — получилось."""
    py = python or sys.executable
    pin = pinned_version()
    spec = [f"PySide6-Essentials=={pin}", f"shiboken6=={pin}"] if pin else ["PySide6-Essentials>=6.6"]
    log(f"repair start, pin={pin}")
    pip = [py, "-m", "pip"]
    # проигрыватель (PySide6-Addons) был установлен — поставим его заново той же версией, что и Qt
    had_addons = subprocess.run(pip + ["show", "PySide6-Addons"], capture_output=True, text=True).returncode == 0
    if had_addons and pin:
        spec.append(f"PySide6-Addons=={pin}")
    subprocess.run(pip + ["uninstall", "-y", *EXTRAS], capture_output=True, text=True)
    args = pip + ["install", "--force-reinstall", "--no-deps"]
    if quiet:
        args.append("--quiet")
    r = subprocess.run(args + spec, capture_output=quiet, text=True)
    ok = r.returncode == 0 and not check(py)
    if ok:   # встроенный терминал; без него программа работает
        subprocess.run(pip + ["install", "--quiet", "pyte>=0.8.1,<0.9"], capture_output=True, text=True)
    log(f"repair {'ok' if ok else 'failed'}" + ("" if ok or not quiet else f": {(r.stderr or '')[-400:]}"))
    return ok


def preflight():
    """Вызывается перед запуском программы. True — можно запускать."""
    err = check()
    if not err:
        return True
    log(f"Qt broken: {err}")
    stamp = os.path.join(CACHE, "doctor-last-repair")
    try:  # не чинить по кругу: не чаще раза в 10 минут
        if time.time() - os.path.getmtime(stamp) < 600:
            sys.stderr.write(f"Prism Files: Qt повреждён ({err}). Запустите: {sys.executable} -m prismfiles.doctor --repair\n")
            return False
    except OSError:
        pass
    try:
        os.makedirs(CACHE, exist_ok=True)
        open(stamp, "w").close()
    except OSError:
        pass
    notify("Prism Files", "Восстанавливаю библиотеки Qt… Программа откроется сама через минуту.")
    sys.stderr.write("Prism Files: библиотеки Qt повреждены — восстанавливаю…\n")
    if repair(quiet=True):
        notify("Prism Files", "Готово: библиотеки Qt восстановлены.")
        return True
    notify("Prism Files", "Не удалось восстановить Qt. Нужен интернет; повторите: prism-files --repair")
    return False


def main(argv):
    if "--repair" in argv:
        ok = repair()
        print("OK" if ok else "FAILED")
        return 0 if ok else 1
    err = check()
    print("OK" if not err else f"BROKEN: {err}")
    return 0 if not err else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
