# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Отправка файлов по Bluetooth своими силами — через службу BlueZ OBEX (org.bluez.obex) по D-Bus.

Системная bluetooth-sendto в новых версиях GNOME часто молча завершается с ошибкой, поэтому
выбираем сопряжённое устройство в своём окне и передаём файлы по протоколу OPP (Object Push),
как делает телефон «Поделиться → Bluetooth». На телефоне нужно подтвердить приём."""
import os
import re
import shutil
import subprocess
import time

from PySide6.QtCore import Qt, QThread, Signal, QSize
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QProgressBar)

from . import icons
from .i18n import tr
from .utils import human_size, items_text

OBEX = "org.bluez.obex"


def available():
    if not shutil.which("bluetoothctl"):
        return False
    try:
        import PySide6.QtDBus  # noqa: F401
        return True
    except ImportError:
        return False


def _explain(err):
    err = (err or "").strip()
    if "ServiceUnknown" in err or "was not provided by any .service" in err:
        return tr('Нет службы передачи файлов Bluetooth. Установите пакет bluez-obexd '
                  '(sudo apt install bluez-obexd) и войдите в систему заново.')
    m = re.search(r"GDBus\.Error:[\w.]+:\s*(.+)", err)
    msg = (m.group(1) if m else err).strip()
    low = msg.lower()
    if "unable to connect" in low or "host is down" in low or "connection refused" in low:
        return tr('Не удалось связаться с устройством — включите на нём Bluetooth и держите его рядом')
    if "rejected" in low or "forbidden" in low or "not acceptable" in low:
        return tr('Устройство отклонило файл')
    return msg or tr('Неизвестная ошибка')


def paired_devices():
    """[(MAC, имя)] сопряжённых устройств."""
    out = ""
    for args in (["devices", "Paired"], ["paired-devices"]):
        try:
            r = subprocess.run(["bluetoothctl", *args], capture_output=True, text=True, timeout=5)
            out = r.stdout
            if r.returncode == 0 and "Device" in out:
                break
        except Exception:  # noqa: BLE001
            continue
    res = []
    for line in out.splitlines():
        m = re.match(r"\s*Device\s+([0-9A-F:]{17})\s+(.*)", line, re.I)
        if m:
            res.append((m.group(1), m.group(2).strip() or m.group(1)))
    return res


def _unwrap(v):
    """QDBusVariant / QDBusObjectPath → обычное значение Python."""
    for _ in range(3):
        if hasattr(v, "variant"):
            v = v.variant()
        elif hasattr(v, "path") and callable(v.path):
            v = v.path()
        else:
            break
    return v


class _Bus:
    """Своё постоянное подключение к шине сеанса.

    Важно: служба OBEX закрывает сеанс, как только отключается тот, кто его создал. Поэтому
    нельзя звать её отдельными командами gdbus — сеанс исчезает сразу после первой из них.
    Держим одно подключение на всё время передачи."""

    def __init__(self):
        from PySide6.QtDBus import QDBusConnection
        self.name = f"prism-bt-{id(self)}"
        self.conn = QDBusConnection.connectToBus(QDBusConnection.SessionBus, self.name)
        if not self.conn.isConnected():
            raise OSError(tr('Нет подключения к шине сеанса D-Bus'))

    def call(self, path, iface, method, *args, timeout=30):
        from PySide6.QtDBus import QDBusInterface, QDBusMessage
        i = QDBusInterface(OBEX, path, iface, self.conn)
        i.setTimeout(int(timeout * 1000))
        reply = i.call(method, *args)
        if reply.type() == QDBusMessage.ErrorMessage:
            raise OSError(_explain(f"GDBus.Error:{reply.errorName()}: {reply.errorMessage()}"))
        return [_unwrap(a) for a in reply.arguments()]

    def close(self):
        from PySide6.QtDBus import QDBusConnection
        try:
            QDBusConnection.disconnectFromBus(self.name)
        except Exception:  # noqa: BLE001
            pass


class Sender(QThread):
    progress = Signal(int, int, str)        # номер файла, процент, состояние
    finished_all = Signal(int, str)         # сколько отправлено, ошибка

    def __init__(self, mac, paths):
        super().__init__()
        self.mac, self.paths = mac, list(paths)
        self._stop = False
        self._transfer = None
        self._bus = None

    def stop(self):
        self._stop = True

    def _prop(self, path, name):
        return self._bus.call(path, "org.freedesktop.DBus.Properties", "Get", "org.bluez.obex.Transfer1", name,
                              timeout=5)[0]

    def run(self):
        sent, error, session = 0, "", None
        try:
            self._bus = _Bus()
            self.progress.emit(0, 0, tr('Подключаюсь…'))
            res = self._bus.call("/org/bluez/obex", "org.bluez.obex.Client1", "CreateSession", self.mac,
                                 {"Target": "opp"}, timeout=40)
            session = str(res[0]) if res else ""
            if not session.startswith("/org/bluez/obex/client/"):
                raise OSError(tr('Не удалось подключиться к устройству'))
            for i, p in enumerate(self.paths):
                if self._stop:
                    break
                size = os.path.getsize(p) or 1
                res = self._bus.call(session, "org.bluez.obex.ObjectPush1", "SendFile", p)
                self._transfer = str(res[0]) if res else ""
                if not self._transfer:
                    raise OSError(tr('Не удалось начать передачу'))
                self.progress.emit(i, 0, tr('Подтвердите приём на устройстве…'))
                while True:
                    if self._stop:
                        try:
                            self._bus.call(self._transfer, "org.bluez.obex.Transfer1", "Cancel", timeout=5)
                        except Exception:  # noqa: BLE001
                            pass
                        break
                    time.sleep(0.4)
                    try:
                        status = str(self._prop(self._transfer, "Status"))
                    except OSError:
                        status = "complete"      # объект передачи исчез — передача закончилась
                    if status == "complete":
                        sent += 1
                        self.progress.emit(i, 100, tr('Отправлено'))
                        break
                    if status == "error":
                        raise OSError(tr('Передача прервана — возможно, приём отклонён на устройстве'))
                    if status == "active":
                        try:
                            n = int(self._prop(self._transfer, "Transferred"))
                            self.progress.emit(i, min(99, n * 100 // size), tr('Передаю…'))
                        except Exception:  # noqa: BLE001
                            pass
                self._transfer = None
        except Exception as e:  # noqa: BLE001
            error = str(e)
        finally:
            if session and self._bus is not None:
                try:
                    from PySide6.QtDBus import QDBusObjectPath
                    self._bus.call("/org/bluez/obex", "org.bluez.obex.Client1", "RemoveSession",
                                   QDBusObjectPath(session), timeout=5)
                except Exception:  # noqa: BLE001
                    pass
            if self._bus is not None:
                self._bus.close()
        self.finished_all.emit(sent, error)


def dialog(paths, parent=None):
    from .csd import CsdDialog
    from . import sendto
    files = [p for p in paths if os.path.isfile(p)]
    if not files:
        return
    why = sendto.bluetooth_state()
    if why:
        from . import csd
        csd.warning(parent, tr('Не удалось отправить по Bluetooth'), why)
        return
    d = CsdDialog(parent)
    d.setWindowTitle(tr('Отправить по Bluetooth'))
    d.resize(460, 420)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(20, 14, 20, 14)
    lay.setSpacing(10)
    total = sum(os.path.getsize(p) for p in files)
    head = QLabel((os.path.basename(files[0]) if len(files) == 1 else items_text(len(files))) + " · " + human_size(total))
    head.setObjectName("PrefTitle")
    head.setWordWrap(True)
    lay.addWidget(head)
    sub = QLabel(tr('Выберите устройство. В списке — устройства, сопряжённые с этим компьютером; '
                    'новое устройство сначала сопрягите в настройках Bluetooth.'))
    sub.setObjectName("Muted")
    sub.setWordWrap(True)
    lay.addWidget(sub)
    lst = QListWidget()
    lst.setIconSize(QSize(22, 22))
    for mac, name in paired_devices():
        it = QListWidgetItem(icons.svg_icon("usb"), name)
        it.setData(Qt.UserRole, mac)
        it.setToolTip(mac)
        lst.addItem(it)
    lay.addWidget(lst, 1)
    empty = QLabel(tr('Сопряжённых устройств нет. Откройте «Настройки → Bluetooth», включите Bluetooth на '
                      'телефоне и сопрягите его.'))
    empty.setWordWrap(True)
    empty.setVisible(lst.count() == 0)
    lay.addWidget(empty)
    bar = QProgressBar()
    bar.setRange(0, 100 * len(files))
    bar.setTextVisible(False)
    bar.setFixedHeight(8)
    bar.hide()
    lay.addWidget(bar)
    status = QLabel()
    status.setObjectName("Muted")
    status.setWordWrap(True)
    lay.addWidget(status)
    row = QHBoxLayout()
    settings = QPushButton(tr('Настройки Bluetooth'))
    settings.clicked.connect(lambda: subprocess.Popen(["gnome-control-center", "bluetooth"],
                                                      start_new_session=True, stdout=subprocess.DEVNULL,
                                                      stderr=subprocess.DEVNULL)
                             if shutil.which("gnome-control-center") else None)
    settings.setVisible(bool(shutil.which("gnome-control-center")))
    row.addWidget(settings)
    row.addStretch()
    cancel = QPushButton(tr('Закрыть'))
    send = QPushButton(tr('Отправить'))
    send.setObjectName("Primary")
    send.setEnabled(False)
    row.addWidget(cancel)
    row.addWidget(send)
    lay.addLayout(row)
    lst.currentRowChanged.connect(lambda r: send.setEnabled(r >= 0))
    if lst.count() == 1:
        lst.setCurrentRow(0)
    state = {"worker": None}

    def start():
        it = lst.currentItem()
        if it is None:
            return
        w = Sender(it.data(Qt.UserRole), files)
        state["worker"] = w
        send.setEnabled(False)
        lst.setEnabled(False)
        bar.show()
        cancel.setText(tr('Отмена'))

        def prog(i, pct, text):
            bar.setValue(i * 100 + pct)
            name = os.path.basename(files[i]) if i < len(files) else ""
            status.setText(f"{name} — {text}" if len(files) > 1 else text)

        def fin(sent, err):
            state["worker"] = None
            cancel.setText(tr('Закрыть'))
            lst.setEnabled(True)
            send.setEnabled(True)
            if err:
                status.setText("⚠ " + err)
                status.setStyleSheet("color: #e01b24;")
            else:
                status.setStyleSheet("")
                status.setText(tr('Отправлено: {0} из {1}').format(sent, len(files)))
                win = parent.window() if parent is not None else None
                if win is not None and hasattr(win, "toast"):
                    win.toast(tr('Отправлено по Bluetooth: {0}').format(items_text(sent)))
                if sent == len(files):
                    d.accept()
        from .qtutil import on_ui
        on_ui(w.progress, prog, d)
        on_ui(w.finished_all, fin, d)
        w.start()

    def close():
        w = state["worker"]
        if w is not None:
            w.stop()
            status.setText(tr('Останавливаю…'))
            return
        d.reject()

    send.clicked.connect(start)
    lst.itemDoubleClicked.connect(lambda _i: start())
    cancel.clicked.connect(close)
    d.exec()
    w = state["worker"]
    if w is not None:
        w.stop()
        w.wait(3000)
