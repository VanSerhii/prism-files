# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Сетевые диски: Google Диск, Яндекс Диск, MEGA, OneDrive, Dropbox, FTP, SFTP, SMB, WebDAV.
Подключение через rclone (mount в папку), а также показ уже подключённых через GVFS (Nautilus/Nemo)."""
import json
import os
import re
import shutil
import subprocess
import urllib.parse

from PySide6.QtCore import QObject, Signal, QProcess, QTimer

from .utils import DATA_DIR
from .i18n import tr

CONF = os.path.join(DATA_DIR, "rclone.conf")
MOUNT_ROOT = os.path.join(DATA_DIR, "mounts")
PLACES = os.path.join(DATA_DIR, "network.json")

# ключ: (название, тип rclone, поля, цвет значка, буква на значке, вход через браузер?)
# поле: (ключ rclone, подпись, по умолчанию, секрет?)
SERVICES = {
    "google": ("Google Drive", "drive", [("scope", None, "drive", False),
                                         ("client_id", tr('Свой Client ID (необязательно)'), "", False),
                                         ("client_secret", tr('Client secret'), "", False)],
               "#1a73e8", "G", True),
    "yandex": (tr('Яндекс Диск'), "yandex", [], "#fc3f1d", tr('Я'), True),
    "onedrive": ("OneDrive", "onedrive", [], "#0078d4", "O", True),
    "dropbox": ("Dropbox", "dropbox", [], "#0061fe", "D", True),
    "mega": ("MEGA", "mega", [("user", "E-mail", "", False), ("pass", tr('Пароль'), "", True)],
             "#d9272e", "M", False),
    "ftp": ("FTP", "ftp", [("host", tr('Сервер'), "", False), ("port", tr('Порт'), "21", False),
                           ("user", tr('Пользователь'), "anonymous", False), ("pass", tr('Пароль'), "", True)],
            "#64748b", "FTP", False),
    "sftp": ("SFTP (SSH)", "sftp", [("host", tr('Сервер'), "", False), ("port", tr('Порт'), "22", False),
                                    ("user", tr('Пользователь'), "", False), ("pass", tr('Пароль'), "", True)],
             "#0f766e", "SSH", False),
    "smb": (tr('Папка Windows (SMB)'), "smb", [("host", tr('Сервер'), "", False), ("user", tr('Пользователь'), "", False),
                                               ("pass", tr('Пароль'), "", True), ("domain", tr('Домен'), "WORKGROUP", False)],
            "#2563eb", "SMB", False),
    "webdav": ("WebDAV / Nextcloud", "webdav", [("url", "URL", "https://", False), ("user", tr('Пользователь'), "", False),
                                               ("pass", tr('Пароль'), "", True), ("vendor", None, "other", False)],
               "#7c3aed", "DAV", False),
}


LOCAL_RCLONE = os.path.join(DATA_DIR, "bin", "rclone")


def rclone():
    """Своя свежая копия rclone (если скачана) важнее системной: в Ubuntu rclone собран
    без некоторых сервисов, например MEGA."""
    if os.access(LOCAL_RCLONE, os.X_OK):
        return LOCAL_RCLONE
    return shutil.which("rclone")


_backend_cache = {}


def has_backend(rtype):
    exe = rclone()
    if not exe:
        return False
    key = (exe, rtype)
    if key not in _backend_cache:
        try:
            r = subprocess.run([exe, "help", "backend", rtype], capture_output=True, text=True, timeout=10)
            _backend_cache[key] = r.returncode == 0 and "couldn't find" not in (r.stdout + r.stderr)
        except Exception:
            _backend_cache[key] = False
    return _backend_cache[key]


_UA = "Mozilla/5.0 (X11; Linux x86_64) PrismFiles/1.0"


def _fetch(url, path, errors, min_size=1024):
    """Скачать файл: curl → wget → Python (с нормальным User-Agent: на «Python-urllib» сайт отвечает 403).
    min_size — меньше скольких байт считать ответ пустым (для маленьких файлов вроде контрольных сумм — 1)."""
    for cmd in (["curl", "-fsSL", "--retry", "2", "-A", _UA, "-o", path, url],
                ["wget", "-q", "-U", _UA, "-O", path, url]):
        if shutil.which(cmd[0]):
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
                if r.returncode == 0 and os.path.getsize(path) >= min_size:
                    return True
                errors.append(f"{cmd[0]}: " + ((r.stderr or '').strip()[-200:] or
                                               (tr('слишком мало данных') if r.returncode == 0 else str(r.returncode))))
            except Exception as e:  # noqa
                errors.append(f"{cmd[0]}: {e}")
    try:
        import urllib.request
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=120) as r, open(path, "wb") as f:
            shutil.copyfileobj(r, f)
        if os.path.getsize(path) >= min_size:
            return True
        errors.append("python: " + tr('слишком мало данных'))
        return False
    except Exception as e:  # noqa
        errors.append(str(e))
        return False


def _github_rclone_url(arch, errors):
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as t:
        tmp = t.name
    try:
        if not _fetch("https://api.github.com/repos/rclone/rclone/releases/latest", tmp, errors):
            return None
        with open(tmp, encoding="utf-8") as f:
            data = json.load(f)
        for a in data.get("assets", []):
            name = a.get("name", "")
            if name.endswith(f"-linux-{arch}.zip"):
                return a.get("browser_download_url")
    except Exception as e:  # noqa
        errors.append(str(e))
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return None


def download_rclone():
    """Скачать официальный rclone с rclone.org в папку программы (без sudo). Возвращает None или текст ошибки."""
    import platform
    import tempfile
    import zipfile
    arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64",
            "armv7l": "arm-v7", "i686": "386", "i386": "386"}.get(platform.machine().lower())
    if not arch:
        return tr('Неизвестная архитектура процессора: {0}').format(platform.machine())
    urls = [f"https://downloads.rclone.org/rclone-current-linux-{arch}.zip"]
    errors = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            zpath = os.path.join(tmp, "rclone.zip")
            ok = False
            for url in urls + ["github"]:
                if url == "github":
                    # запасной путь — те же официальные сборки на GitHub
                    url = _github_rclone_url(arch, errors)
                    if not url:
                        break
                if _fetch(url, zpath, errors):
                    ok = True
                    break
            if not ok:
                return "; ".join(errors[-3:]) or tr('нет связи')
            with zipfile.ZipFile(zpath) as z:
                member = next((m for m in z.namelist() if m.endswith("/rclone")), None)
                if not member:
                    return tr('В архиве нет программы rclone')
                os.makedirs(os.path.dirname(LOCAL_RCLONE), exist_ok=True)
                tmp_bin = LOCAL_RCLONE + ".new"
                with z.open(member) as src, open(tmp_bin, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                os.chmod(tmp_bin, 0o755)
                os.replace(tmp_bin, LOCAL_RCLONE)
        _backend_cache.clear()
        return None
    except Exception as e:  # noqa
        return str(e)


GOOGLE_KEY_USER = os.path.join(DATA_DIR, "google-client.json")
GOOGLE_KEY_SYSTEM = "/etc/prism-files/google-client.json"   # администратор может раздать ключ на все машины


def load_google_key():
    """Свой ключ Google (Client ID/secret): сначала пользователя, затем общий от администратора."""
    for path in (GOOGLE_KEY_USER, GOOGLE_KEY_SYSTEM):
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            if d.get("client_id"):
                return {"client_id": d.get("client_id", ""), "client_secret": d.get("client_secret", "")}
        except (OSError, ValueError):
            pass
    return {"client_id": "", "client_secret": ""}


def save_google_key(client_id, client_secret):
    os.makedirs(DATA_DIR, exist_ok=True)
    fd = os.open(GOOGLE_KEY_USER, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)   # сразу только для владельца
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"client_id": client_id, "client_secret": client_secret}, f)


# у этих сервисов есть своя корзина: удалённое через rclone попадает туда, и его можно вернуть на сайте
SERVICES_WITH_TRASH = ("google", "mega", "yandex", "dropbox", "onedrive")


def place_for_path(path):
    """Облачное подключение (rclone), которому принадлежит путь, или None."""
    path = os.path.abspath(path)
    for p in load_places():
        m = p.get("mount", "")
        if m and (path == m or path.startswith(m.rstrip("/") + "/")):
            return p
    return None


def load_places():
    try:
        with open(PLACES, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def save_places(places):
    with open(PLACES, "w", encoding="utf-8") as f:
        json.dump(places, f, ensure_ascii=False, indent=1)


def safe_name(name):
    s = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "remote"  # rclone: только латиница
    existing = {p["remote"] for p in load_places()}
    base, i = s, 2
    while s in existing:
        s = f"{base}_{i}"
        i += 1
    return s


def is_mounted(place):
    """По таблице подключений, без обращения к самой папке: у только что подключённого
    облака первое обращение ждёт ответа сервера, и окно могло «не отвечать»."""
    want = os.path.normpath(place["mount"])
    try:
        with open("/proc/self/mounts", encoding="utf-8", errors="ignore") as f:
            for line in f:
                parts = line.split()
                if len(parts) > 1 and parts[1].replace("\\040", " ") == want:
                    return True
    except OSError:
        return os.path.ismount(place["mount"])
    return False


def gvfs_mounts():
    """Сетевые места, уже подключённые системой (Nautilus, Nemo, «Онлайн-учётные записи» GNOME)."""
    d = f"/run/user/{os.getuid()}/gvfs"
    out = []
    try:
        names = os.listdir(d)
    except OSError:
        return out
    for n in sorted(names):
        kind, _, rest = n.partition(":")
        if kind in ("archive", "mtp", "gphoto2", "afc"):
            continue          # архивы и телефоны показываются в своих разделах
        params = dict(kv.split("=", 1) for kv in rest.split(",") if "=" in kv)
        params = {k: urllib.parse.unquote(v) for k, v in params.items()}
        host = params.get("host") or params.get("server") or ""
        if kind == "google-drive":
            label = f"Google Drive ({params.get('user', '')}@{host})"
        elif kind == "smb-share":
            label = f"{params.get('share', '')} — {host}"
        elif kind in ("ftp", "sftp", "dav", "davs"):
            label = f"{kind.upper()} {host}"
        elif kind == "onedrive":
            label = f"OneDrive ({params.get('user', '')})"
        else:
            label = f"{kind} {host}".strip()
        share = params.get("share", "")
        if kind == "smb-share":
            uri = f"smb://{host}/{urllib.parse.quote(share)}/"
        elif kind == "smb-server":
            uri = f"smb://{host}/"
        elif kind in ("ftp", "sftp", "dav", "davs", "afp-volume", "nfs"):
            user = params.get("user")
            scheme = {"afp-volume": "afp"}.get(kind, kind)
            uri = f"{scheme}://{(user + '@') if user else ''}{host}/"
        else:
            uri = None
        out.append({"label": label, "path": os.path.join(d, n), "kind": kind, "host": host, "share": share,
                    "uri": uri})
    return out


def _gio_c(args, timeout=20):
    env = dict(os.environ, LC_ALL="C", LANG="C", LANGUAGE="C")
    try:
        r = subprocess.run(["gio"] + args, capture_output=True, text=True, timeout=timeout, env=env)
        return r.returncode == 0, r.stderr.strip()
    except Exception as e:
        return False, str(e)


def unmount_gvfs(entry):
    """Отключить сетевую папку, подключённую через GVFS (Nautilus/Nemo/Prism Files)."""
    target = entry.get("uri") or entry["path"]
    ok, err = _gio_c(["mount", "-u", target])
    if not ok and entry.get("uri"):
        ok, err = _gio_c(["mount", "-u", entry["path"]])
    return ok or not os.path.exists(entry["path"]), err


def unmount_host(host):
    """Отключить все папки сервера (весь сетевой диск)."""
    errors = []
    for e in gvfs_mounts():
        if e["host"].lower().rstrip(".") == host.lower().rstrip("."):
            ok, err = unmount_gvfs(e)
            if not ok:
                errors.append(err)
    return not errors, "\n".join(errors)


# ---------- сетевые диски (NAS, компьютеры), закреплённые в боковой панели ----------
HOSTS = os.path.join(DATA_DIR, "net-hosts.json")


def load_hosts():
    try:
        with open(HOSTS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def save_hosts(hosts):
    with open(HOSTS, "w", encoding="utf-8") as f:
        json.dump(hosts, f, ensure_ascii=False, indent=1)


def pin_host(h):
    hosts = load_hosts()
    key = h["host"].lower()
    if not any(x["host"].lower() == key for x in hosts):
        hosts.append({k: h.get(k) for k in ("name", "host", "ip", "services", "kind")})
        save_hosts(hosts)
        return True
    return False


def unpin_host(host):
    save_hosts([x for x in load_hosts() if x["host"].lower() != host.lower()])


def host_mounts(host):
    k = host.lower().rstrip(".")
    return [e for e in gvfs_mounts() if e["host"].lower().rstrip(".") == k]


def explain_error(msg, args=()):
    """Понятное объяснение частых ошибок rclone."""
    low = (msg or "").lower()
    mega = any(str(a).lower().startswith("mega") for a in args) or "mega" in low
    if mega and ("json" in low or "couldn't login" in low or "login" in low or "не ответил" in low):
        return (tr('MEGA не пускает rclone: у rclone сейчас известная ошибка входа в MEGA '
                   '(«unexpected end of JSON input»), её исправляют разработчики rclone. '
                   'Логин и пароль, скорее всего, верные. Попробуйте «Установить свежий rclone» '
                   'в окне подключения или подключите MEGA позже.') + "\n\n" + msg)
    if "too many" in low or "rate" in low and "limit" in low:
        return tr('Сервис временно ограничил число подключений. Подождите несколько минут.') + "\n\n" + msg
    return msg


class RcloneJob(QObject):
    """Выполняет rclone в фоне. finished(ok, сообщение)."""
    finished = Signal(bool, str)

    def __init__(self, args, parent=None):
        super().__init__(parent)
        self.args = ["--config", CONF] + args
        self.proc = QProcess(self)
        self.proc.finished.connect(self._done)
        self.out = ""

    timeout_ms = 0
    log_file = None
    prepare = None

    def start(self):
        os.makedirs(MOUNT_ROOT, exist_ok=True)
        self._timed_out = False
        if self.prepare is not None:
            from .utils import run_async
            run_async(self.prepare, self._start_proc)
        else:
            self._start_proc([])

    def _start_proc(self, extra):
        self.proc.start(rclone(), self.args + list(extra or []))
        if self.timeout_ms:
            self._timer = QTimer(self)
            self._timer.setSingleShot(True)
            self._timer.timeout.connect(self._timeout)
            self._timer.start(self.timeout_ms)

    def _timeout(self):
        if self.proc.state() != QProcess.NotRunning:
            self._timed_out = True
            self.proc.kill()

    def cancel(self):
        self.proc.kill()

    def _log_tail(self):
        try:
            with open(self.log_file, encoding="utf-8", errors="ignore") as f:
                return [l.rstrip() for l in f.readlines()[-40:]]
        except (OSError, TypeError):
            return []

    def _done(self, code, _status):
        out = bytes(self.proc.readAllStandardOutput()).decode(errors="ignore")
        err = bytes(self.proc.readAllStandardError()).decode(errors="ignore")
        all_lines = (err + "\n" + out).splitlines() + self._log_tail()
        lines = [l for l in all_lines if "ERROR" in l or "CRITICAL" in l or "Failed" in l or "error" in l]
        try:
            from .app import log
            log("rclone " + " ".join(a for a in self.args if not a.startswith("/")) + f" -> {code}\n"
                + "\n".join(all_lines[-15:]))
        except Exception:  # noqa: BLE001
            pass
        msg = "\n".join(lines[-6:]) or err.strip()[-600:]
        if self._timed_out:
            msg = tr('Сервис не ответил за {0} с.').format(self.timeout_ms // 1000) + ("\n" + msg if msg else "")
        self.finished.emit(code == 0 and not self._timed_out, explain_error(msg, self.args))


class DirectConfigJob(QObject):
    """Сервисы с паролем (MEGA, FTP, SFTP, SMB, WebDAV): раздел настроек rclone записываем сами.
    Так пароль не попадает в командную строку, где его видят другие пользователи (ps, /proc)."""
    finished = Signal(bool, str)

    def __init__(self, remote, rtype, fields, values, parent=None):
        super().__init__(parent)
        self.remote, self.rtype, self.fields, self.values = remote, rtype, fields, values

    def start(self):
        QTimer.singleShot(0, self._run)

    def cancel(self):
        pass

    def _run(self):
        import configparser
        try:
            section = {"type": self.rtype}
            for key, _cap, default, secret in self.fields:
                val = self.values.get(key, default)
                if not val:
                    continue
                if secret:
                    # «rclone obscure -» читает пароль из стандартного ввода
                    r = subprocess.run([rclone(), "obscure", "-"], input=val, capture_output=True, text=True,
                                       timeout=20)
                    if r.returncode != 0:
                        raise OSError(r.stderr.strip() or "rclone obscure")
                    val = r.stdout.strip()
                section[key] = val
            cp = configparser.RawConfigParser()
            cp.optionxform = str
            if os.path.exists(CONF):
                cp.read(CONF, encoding="utf-8")
            cp[self.remote] = section
            os.makedirs(os.path.dirname(CONF), exist_ok=True)
            tmp = CONF + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                cp.write(f)
            os.replace(tmp, CONF)
            self.finished.emit(True, "")
        except Exception as e:  # noqa
            self.finished.emit(False, str(e))


def create_job(remote, service, values, parent=None):
    _label, rtype, fields, _c, _l, oauth = SERVICES[service]
    if not oauth:
        return DirectConfigJob(remote, rtype, fields, values, parent)
    args = ["config", "create", remote, rtype]
    for key, _cap, default, _secret in fields:
        val = values.get(key, default)
        if val:
            args += [key, val]
    args.append("--obscure")
    return RcloneJob(args, parent)


def clear_stale_mount(path):
    """Подключение, оставшееся от прошлого сеанса (rclone закрылся, а папка «зависла» —
    «Transport endpoint is not connected»): снимаем его, иначе новое подключение не получится."""
    stale = False
    try:
        os.stat(path)
    except OSError as e:
        stale = e.errno in (107, 5, 103)       # ENOTCONN, EIO, ECONNABORTED
    try:
        with open("/proc/self/mounts", encoding="utf-8", errors="ignore") as f:
            listed = any(line.split()[1].replace("\\040", " ") == path for line in f if len(line.split()) > 1)
    except OSError:
        listed = False
    if stale or (listed and not os.path.ismount(path)):
        for cmd in (["fusermount3", "-uz", path], ["fusermount", "-uz", path]):
            if shutil.which(cmd[0]):
                subprocess.run(cmd, capture_output=True)
                break
        try:
            from .app import log
            log(f"stale mount cleared: {path}")
        except Exception:  # noqa: BLE001
            pass


def _prepare_mount_point(path):
    """Подготовка папки подключения. Выполняется в фоне: если прошлое подключение «зависло»,
    обращение к папке может ждать десятки секунд — окно в это время не должно замирать."""
    clear_stale_mount(path)
    os.makedirs(path, exist_ok=True)
    try:
        return ["--allow-non-empty"] if os.listdir(path) else []
    except OSError:
        return []


def mount_job(place, parent=None):
    # кэш файлов и списков папок: повторное открытие папок и эскизы не ходят в облако каждый раз
    # есть файлы «всегда на этом компьютере» — кэш больше и дольше, чтобы они не вытеснялись
    try:
        from .cloudstate import pins
        pinned = bool(pins().get(place["remote"]))
    except Exception:  # noqa: BLE001
        pinned = False
    args = ["mount", place["remote"] + ":", place["mount"], "--daemon", "--vfs-cache-mode", "full",
            "--vfs-cache-max-size", "20G" if pinned else "2G",
            "--vfs-cache-max-age", "8760h" if pinned else "24h", "--dir-cache-time", "10m",
            "--poll-interval", "1m", "--attr-timeout", "10s", "--vfs-read-chunk-size", "16M",
            "--buffer-size", "16M", "--volname", place["name"]]
    # журнал подключения: после ухода rclone в фон ошибки видны только в нём
    logf = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "prism-files",
                        f"rclone-{safe_name(place['name'])}.log")
    try:
        os.makedirs(os.path.dirname(logf), exist_ok=True)
        os.chmod(os.path.dirname(logf), 0o700)
        os.close(os.open(logf, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600))
        os.chmod(logf, 0o600)
        # только ошибки: на уровне NOTICE rclone пишет имена файлов с диска, им здесь не место
        args += ["--log-file", logf, "--log-level", "ERROR"]
    except OSError:
        logf = None
    job = RcloneJob(args, parent)
    job.prepare = lambda p=place["mount"]: _prepare_mount_point(p)
    job.log_file = logf
    job.timeout_ms = 120000     # MEGA и большие диски сначала читают весь список файлов
    return job


def unmount(place):
    err = ""
    try:     # журнал подключения больше не нужен
        os.remove(os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "prism-files",
                               f"rclone-{safe_name(place['name'])}.log"))
    except OSError:
        pass
    for cmd in (["fusermount3", "-u", place["mount"]], ["fusermount", "-u", place["mount"]],
                ["umount", place["mount"]]):
        if not shutil.which(cmd[0]):
            continue
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0 or not os.path.ismount(place["mount"]):
            return True, ""
        err = r.stderr.strip() or err
    return not os.path.ismount(place["mount"]), err


def delete_place(place):
    if is_mounted(place):
        unmount(place)
    if rclone():
        subprocess.run([rclone(), "--config", CONF, "config", "delete", place["remote"]], capture_output=True)
    places = [p for p in load_places() if p["remote"] != place["remote"]]
    save_places(places)
    try:
        os.rmdir(place["mount"])
    except OSError:
        pass


def add_place(name, service, remote):
    places = load_places()
    place = {"name": name, "service": service, "remote": remote, "mount": os.path.join(MOUNT_ROOT, remote)}
    places.append(place)
    save_places(places)
    return place


def service_icon(service, size=32):
    """Круглый значок сервиса: цвет и буквы (без чужих логотипов)."""
    from PySide6.QtGui import QPixmap, QPainter, QColor, QFont, QIcon
    from PySide6.QtCore import Qt, QRectF
    _label, _t, _f, color, letter, _o = SERVICES.get(service, ("", "", [], "#64748b", "?", False))
    icon = QIcon()
    for s in (size, size * 2):
        pm = QPixmap(s, s)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(0, 0, s, s), s * 0.28, s * 0.28)
        f = QFont()
        f.setBold(True)
        f.setPixelSize(int(s * (0.5 if len(letter) == 1 else 0.3)))
        p.setFont(f)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(0, 0, s, s), Qt.AlignCenter, letter)
        p.end()
        icon.addPixmap(pm)
    return icon


# ---------------- окно подключения ----------------

def network_dialog(parent):
    from PySide6.QtCore import Qt, QSize
    from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit, QPushButton,
                                   QToolButton, QButtonGroup, QWidget, QFormLayout)
    from .csd import CsdDialog

    class NetworkDialog(CsdDialog):
        def __init__(self):
            super().__init__(parent)
            self.setWindowTitle(tr('Подключить сетевой диск'))
            self.setMinimumWidth(620)
            self.result_place = None
            lay = QVBoxLayout(self)
            lay.setContentsMargins(22, 16, 22, 16)
            lay.setSpacing(14)
            lay.addWidget(QLabel(tr('Выберите сервис:')))
            grid = QGridLayout()
            grid.setSpacing(8)
            self.group = QButtonGroup(self)
            for i, (key, spec) in enumerate(SERVICES.items()):
                b = QToolButton()
                b.setCheckable(True)
                b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
                b.setIcon(service_icon(key, 36))
                b.setIconSize(QSize(36, 36))
                b.setText(spec[0])
                b.setFixedSize(QSize(128, 82))
                b.setProperty("service", key)
                self.group.addButton(b)
                grid.addWidget(b, i // 4, i % 4)
            lay.addLayout(grid)
            self.form_host = QWidget()
            self.form = QFormLayout(self.form_host)
            self.form.setContentsMargins(0, 0, 0, 0)
            lay.addWidget(self.form_host)
            self.hint = QLabel()
            self.hint.setObjectName("Muted")
            self.hint.setWordWrap(True)
            lay.addWidget(self.hint)
            row = QHBoxLayout()
            # дополнительные действия: свежий rclone (для MEGA) и вход Google через систему
            self.fix_btn = QPushButton(tr('Установить свежий rclone'))
            self.fix_btn.clicked.connect(self._install_rclone)
            self.key_btn = QPushButton(tr('Свой ключ Google…'))
            self.key_btn.setCheckable(True)
            self.key_btn.toggled.connect(self._show_key_rows)
            row.addWidget(self.fix_btn)
            row.addWidget(self.key_btn)
            row.addStretch()
            c = QPushButton(tr('Отмена'))
            c.clicked.connect(self.reject)
            self.ok = QPushButton(tr('Подключить'))
            self.ok.setObjectName("Primary")
            self.ok.clicked.connect(self._connect)
            row.addWidget(c)
            row.addWidget(self.ok)
            lay.addLayout(row)
            self.group.buttonClicked.connect(lambda b: self._select(b.property("service")))
            self.edits = {}
            self.job = None
            self.group.buttons()[0].setChecked(True)
            self._select("google")

        def _select(self, key):
            self.service = key
            while self.form.rowCount():
                self.form.removeRow(0)
            self.edits = {}
            label, _t, fields, _c, _l, oauth = SERVICES[key]
            self.name_edit = QLineEdit(label)
            self.form.addRow(tr('Название:'), self.name_edit)
            self.key_rows = []
            gkey = load_google_key() if key == "google" else {}
            for fkey, caption, default, secret in fields:
                if caption is None:
                    continue
                e = QLineEdit(gkey.get(fkey, default) or default)
                self.form.addRow(caption + ":", e)
                self.edits[fkey] = e
                if fkey in ("client_id", "client_secret"):
                    self.key_rows.append(e)
                if secret:
                    from PySide6.QtWidgets import QCheckBox
                    e.setEchoMode(QLineEdit.Password)
                    cb = QCheckBox(tr('Показать пароль'))
                    cb.toggled.connect(lambda on, e=e: e.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
                    self.form.addRow("", cb)
            text = (tr('Откроется браузер: войдите в аккаунт и разрешите доступ. После этого диск появится в разделе «Сеть».')
                    if oauth else tr('Пароль хранится в зашифрованном виде в настройках rclone.'))
            if key == "google":
                from PySide6.QtWidgets import QCheckBox
                self.remember_key = QCheckBox(tr('Запомнить ключ на этом компьютере'))
                self.remember_key.setChecked(True)
                how = QLabel('<a href="https://rclone.org/drive/#making-your-own-client-id">' +
                             tr('Как получить свой ключ Google (5 минут, один раз)') + "</a>")
                how.setOpenExternalLinks(True)
                self.form.addRow("", self.remember_key)
                self.form.addRow("", how)
                self.key_rows += [self.remember_key, how]
                has_key = bool(gkey.get("client_id"))
                text += "\n" + (tr('Используется свой ключ Google — общий лимит входов rclone не действует.') if has_key else
                                 tr('Если Google пишет «rate_limit_exceeded», это общий лимит входов rclone: попробуйте позже или укажите свой ключ Google («Свой ключ Google…»). Ключ вводится один раз и подходит для любых аккаунтов на этом компьютере.'))
            self.key_btn.setVisible(key == "google")
            self.key_btn.blockSignals(True)
            self.key_btn.setChecked(False)
            self.key_btn.blockSignals(False)
            self._show_key_rows(False)
            self.fix_btn.setVisible(False)
            if rclone() and not has_backend(SERVICES[key][1]):
                self.fix_btn.setVisible(True)
                self.ok.setEnabled(False)
                text = tr('Установленная версия rclone не умеет работать с «{0}» (в Ubuntu rclone собран без него). Нажмите «Установить свежий rclone» — программа скачает официальную версию с rclone.org (около 25 МБ) в свою папку, без пароля администратора.').format(label)
            else:
                self.ok.setEnabled(True)
            self.hint.setText(text)

        def _install_rclone(self):
            from .utils import run_async
            self.fix_btn.setEnabled(False)
            self.hint.setText(tr('Скачивание rclone с rclone.org…'))
            run_async(download_rclone, self._installed)

        def _installed(self, err):
            self.fix_btn.setEnabled(True)
            if err:
                self.hint.setText(tr('Не удалось скачать rclone: {0}').format(err))
                return
            self._select(self.service)

        def _show_key_rows(self, on):
            for w in getattr(self, "key_rows", []):
                try:
                    self.form.setRowVisible(w, on)
                except Exception:
                    w.setVisible(on)

        def _connect(self):
            label, _t, fields, _c, _l, oauth = SERVICES[self.service]
            values = {k: e.text().strip() for k, e in self.edits.items()}
            if any(f[1] and f[0] in ("host", "url", "user") and not values.get(f[0]) and f[0] != "user"
                   for f in fields):
                self.hint.setText(tr('Заполните адрес сервера.'))
                return
            name = self.name_edit.text().strip() or label
            remote = safe_name(name)
            if self.service == "google" and values.get("client_id") and getattr(self, "remember_key", None) \
                    and self.remember_key.isChecked():
                try:
                    save_google_key(values["client_id"], values.get("client_secret", ""))
                except OSError:
                    pass
            self.ok.setEnabled(False)
            self.hint.setText(tr('Ожидание входа в браузере…') if oauth else tr('Подключение…'))
            self.job = create_job(remote, self.service, values, self)
            self.job.finished.connect(lambda ok, msg: self._created(ok, msg, name, remote))
            self.job.start()

        def _created(self, ok, msg, name, remote):
            self.ok.setEnabled(True)
            if not ok:
                self.hint.setText(tr('Не удалось подключить: {0}').format(msg or "rclone"))
                if "find backend" in (msg or ""):
                    self.fix_btn.setVisible(True)
                return
            self.result_place = add_place(name, self.service, remote)
            self.accept()

        def reject(self):
            if self.job is not None:
                self.job.cancel()
            super().reject()

    dlg = NetworkDialog()
    dlg.exec()
    return dlg.result_place
