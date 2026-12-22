# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""«Отправить»: по почте, в Telegram, на телефон (KDE Connect / GSConnect), по Bluetooth.

Показываются только те способы, программы для которых установлены. Сами файлы никуда не
уходят без пользователя: открывается письмо, окно Telegram или выбор устройства.
"""
import os
import shutil
import subprocess

from PySide6.QtCore import QUrl

from .i18n import tr


def _popen(cmd):
    subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ---------- почта ----------
def can_mail():
    return bool(shutil.which("xdg-email"))


def send_mail(paths):
    cmd = ["xdg-email"]
    for p in paths:
        cmd += ["--attach", p]
    _popen(cmd)


# ---------- Telegram ----------
_tg = ["?"]


def telegram():
    if _tg[0] == "?":
        _tg[0] = _find_telegram()
    return _tg[0]


def _find_telegram():
    for exe in ("telegram-desktop", "Telegram", "telegram"):
        if shutil.which(exe):
            return [exe]
    if shutil.which("flatpak"):
        try:
            r = subprocess.run(["flatpak", "info", "org.telegram.desktop"], capture_output=True, timeout=3)
            if r.returncode == 0:
                return ["flatpak", "run", "org.telegram.desktop"]
        except Exception:  # noqa: BLE001
            pass
    if os.path.exists("/snap/bin/telegram-desktop"):
        return ["/snap/bin/telegram-desktop"]
    return None


def send_telegram(paths):
    """Telegram Desktop открывает окно выбора чата для каждого файла (-sendpath)."""
    exe = telegram()
    cmd = list(exe)
    for p in paths:
        cmd += ["-sendpath", p]
    _popen(cmd)


# ---------- телефон ----------
_phones = {"t": 0.0, "list": [], "busy": False}


def phones_cached():
    """Список телефонов без ожидания: обновляется в фоне (меню открывается мгновенно)."""
    import time
    from .utils import run_async
    if not _phones["busy"] and time.monotonic() - _phones["t"] > 20:
        _phones["busy"] = True

        def done(res):
            _phones.update(t=time.monotonic(), list=res or [], busy=False)
        run_async(phones, done)
    return list(_phones["list"])


def phones():
    """[(название, способ, id)] — устройства KDE Connect и GSConnect, которые сейчас на связи."""
    out = []
    if shutil.which("kdeconnect-cli"):
        try:
            r = subprocess.run(["kdeconnect-cli", "-a", "--id-name-only"], capture_output=True, text=True, timeout=4)
            for line in r.stdout.splitlines():
                parts = line.strip().split(" ", 1)
                if len(parts) == 2:
                    out.append((parts[1], "kdeconnect", parts[0]))
        except Exception:  # noqa: BLE001
            pass
    out += _gsconnect_devices()
    return out


GSC = "org.gnome.Shell.Extensions.GSConnect"
GSC_PATH = "/org/gnome/Shell/Extensions/GSConnect"


def _gsconnect_devices():
    try:
        from PySide6.QtDBus import QDBusConnection, QDBusInterface
    except ImportError:
        return []
    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        return []
    iface = bus.interface()
    try:
        if not iface.isServiceRegistered(GSC).value():
            return []
    except Exception:  # noqa: BLE001
        return []
    devices = []
    try:
        # устройства — дочерние объекты /org/gnome/Shell/Extensions/GSConnect/Device/<id>
        intro = QDBusInterface(GSC, GSC_PATH + "/Device", "org.freedesktop.DBus.Introspectable", bus)
        xml = intro.call("Introspect").arguments()[0]
        import re
        for dev_id in re.findall(r'<node name="([^"]+)"', xml):
            path = f"{GSC_PATH}/Device/{dev_id}"
            props = QDBusInterface(GSC, path, "org.freedesktop.DBus.Properties", bus)
            name = props.call("Get", f"{GSC}.Device", "Name").arguments()
            connected = props.call("Get", f"{GSC}.Device", "Connected").arguments()
            n = name[0] if name else dev_id
            if hasattr(n, "variant"):
                n = n.variant()
            c = connected[0] if connected else False
            if hasattr(c, "variant"):
                c = c.variant()
            if c:
                devices.append((str(n), "gsconnect", dev_id))
    except Exception:  # noqa: BLE001
        pass
    return devices


def send_phone(paths, method, dev_id):
    if method == "kdeconnect":
        for p in paths:
            _popen(["kdeconnect-cli", "-d", dev_id, "--share", p])
        return
    # GSConnect: действие устройства shareFile(uri, открыть_после)
    for p in paths:
        uri = QUrl.fromLocalFile(p).toString()
        _popen(["gdbus", "call", "--session", "--dest", GSC, "--object-path", f"{GSC_PATH}/Device/{dev_id}",
                "--method", "org.gtk.Actions.Activate", "shareFile", f"[<('{uri}', false)>]", "{}"])


# ---------- Bluetooth ----------
def bluetooth():
    from . import btsend
    if btsend.available():
        return "builtin"                # своё окно через BlueZ OBEX — надёжнее системной bluetooth-sendto
    for exe in ("bluetooth-sendto", "blueman-sendto"):
        if shutil.which(exe):
            return exe
    return None


def bluetooth_state():
    """None — всё в порядке; иначе понятная причина, почему отправить не получится."""
    if not shutil.which("bluetoothctl"):
        return None                                   # проверить не чем — пусть решает сама программа
    try:
        out = subprocess.run(["bluetoothctl", "show"], capture_output=True, text=True, timeout=4).stdout
    except Exception:  # noqa: BLE001
        return None
    if not out.strip() or "No default controller" in out:
        return tr('Bluetooth-адаптер не найден')
    if "Powered: no" in out:
        return tr('Bluetooth выключен — включите его в настройках системы или в верхней панели')
    return None


def send_bluetooth(paths, parent=None):
    """Окно выбора устройства (gnome-bluetooth / blueman). Если программа сразу завершилась
    с ошибкой — показываем её сообщение, а не молчим."""
    from .utils import run_async
    exe = bluetooth()
    if exe == "builtin":
        from . import btsend
        btsend.dialog(paths, parent)
        return

    def work():
        why = bluetooth_state()
        if why:
            return why
        try:
            p = subprocess.Popen([exe] + list(paths), start_new_session=True, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.PIPE)
        except OSError as e:
            return str(e)
        try:
            code = p.wait(timeout=4)            # окно выбора устройства держит процесс открытым
        except subprocess.TimeoutExpired:
            return None
        err = (p.stderr.read() or b"").decode("utf-8", "replace").strip()
        if code != 0:
            return err.splitlines()[-1] if err else tr('{0} завершилась с ошибкой {1}').format(exe, code)
        return None

    def done(why):
        if why and parent is not None:
            from . import csd
            csd.warning(parent, tr('Не удалось отправить по Bluetooth'), why)
    run_async(work, done)


def build_menu(menu, paths, icon):
    """Пункты подменю «Отправить». Возвращает True, если есть хоть один способ."""
    files = [p for p in paths if os.path.isfile(p)]
    if not files:
        return False
    any_ = False
    if can_mail():
        menu.addAction(icon("info"), tr('По электронной почте'), lambda: send_mail(files))
        any_ = True
    if telegram():
        menu.addAction(icon("forward"), "Telegram", lambda: send_telegram(files))
        any_ = True
    for name, method, dev_id in phones_cached():
        menu.addAction(icon("usb"), tr('На телефон «{0}»').format(name),
                       lambda m=method, d=dev_id: send_phone(files, m, d))
        any_ = True
    if bluetooth():
        menu.addAction(icon("network"), tr('По Bluetooth…'), lambda: send_bluetooth(files, menu.parentWidget()
                                                                                    or menu.window()))
        any_ = True
    return any_
