# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Что внутри образа диска: Windows (оригинал или изменённая сборка), какой Linux, macOS.

Образ читается напрямую (ISO 9660 с Rock Ridge/Joliet и UDF), без монтирования и без прав
администратора: считываются только несколько секторов — заголовки и маленькие служебные файлы.
"""
import os
import re
import struct
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from .i18n import tr

SECTOR = 2048


# ------------------------------------------------------------------ чтение ISO 9660 / UDF
class _Reader:
    def __init__(self, path):
        self.f = open(path, "rb")
        self.size = os.fstat(self.f.fileno()).st_size

    def read(self, off, n):
        if off < 0 or off >= self.size:
            return b""
        self.f.seek(off)
        return self.f.read(n)

    def sector(self, lba, count=1):
        return self.read(lba * SECTOR, count * SECTOR)

    def close(self):
        self.f.close()


class ISO9660:
    """Каталоги ISO 9660: имена берём из Rock Ridge, иначе из Joliet, иначе из основной записи."""

    def __init__(self, r):
        self.r = r
        self.label = ""
        self.root = None
        self.joliet_root = None
        for lba in range(16, 40):
            d = r.sector(lba)
            if len(d) < SECTOR or d[1:6] != b"CD001":
                break
            t = d[0]
            if t == 1 and self.root is None:
                self.label = d[40:72].decode("ascii", "replace").strip()
                self.root = self._rec(d[156:190])
            elif t == 2 and d[88:90] == b"%/" and d[90:91] in (b"@", b"C", b"E"):
                self.joliet_root = self._rec(d[156:190])
            elif t == 255:
                break
        if self.root is None:
            raise ValueError("no iso9660")
        self.rock = self._has_rock()

    @staticmethod
    def _rec(b):
        return {"lba": struct.unpack_from("<I", b, 2)[0], "len": struct.unpack_from("<I", b, 10)[0],
                "dir": bool(b[25] & 2)}

    def _has_rock(self):
        for name, _e in self._list(self.root, joliet=False, raw=True):
            return True if name == "__rr__" else False
        return False

    def _list(self, ent, joliet, raw=False):
        data = self.r.read(ent["lba"] * SECTOR, min(ent["len"], 4 << 20))
        i, first = 0, True
        while i < len(data):
            ln = data[i]
            if ln == 0:
                i = (i // SECTOR + 1) * SECTOR      # запись не переходит через сектор
                continue
            rec = data[i:i + ln]
            nl = rec[32]
            name_b = rec[33:33 + nl]
            su = rec[33 + nl + (1 - nl % 2):]
            i += ln
            if first and raw:
                yield ("__rr__" if b"SP" in su[:8] or b"RR" in su or b"PX" in su else "", None)
                return
            first = False
            if name_b in (b"\x00", b"\x01"):
                continue
            if joliet:
                name = name_b.decode("utf-16-be", "replace")
            else:
                name = None
                if self.rock:
                    j = 0
                    parts = []
                    while j + 4 <= len(su):
                        sig, l2 = su[j:j + 2], su[j + 2]
                        if l2 < 4:
                            break
                        if sig == b"NM":
                            parts.append(su[j + 5:j + l2].decode("utf-8", "replace"))
                        j += l2
                    if parts:
                        name = "".join(parts)
                if name is None:
                    name = name_b.decode("ascii", "replace")
            name = name.split(";")[0]
            if not joliet and not self.rock and name.endswith("."):
                name = name[:-1]
            yield (name, self._rec(rec))

    def listdir(self, path="/"):
        joliet = not self.rock and self.joliet_root is not None
        ent = self.joliet_root if joliet else self.root
        for part in [p for p in path.split("/") if p]:
            nxt = None
            for name, e in self._list(ent, joliet):
                if name.lower() == part.lower():
                    nxt = e
                    break
            if nxt is None or not nxt["dir"]:
                return None
            ent = nxt
        return [(n, e) for n, e in self._list(ent, joliet)]

    def stat(self, path):
        d, _s, base = path.rstrip("/").rpartition("/")
        for n, e in self.listdir(d or "/") or []:
            if n.lower() == base.lower():
                return e
        return None

    def read_file(self, path, limit=1 << 20, offset=0):
        e = self.stat(path)
        if e is None or e["dir"]:
            return None
        n = max(0, min(limit, e["len"] - offset))
        return self.r.read(e["lba"] * SECTOR + offset, n)

    def file_size(self, path):
        e = self.stat(path)
        return e["len"] if e else None


class UDF:
    """Минимальное чтение UDF 1.02–2.01 (так устроены образы Windows): каталоги и куски файлов."""

    def __init__(self, r):
        self.r = r
        avdp = r.sector(256)
        if len(avdp) < 32 or struct.unpack_from("<H", avdp, 0)[0] != 2:
            raise ValueError("no udf")
        vds_len, vds_loc = struct.unpack_from("<II", avdp, 16)
        self.part_start = None
        fsd = None
        self.label = ""
        for k in range(max(1, vds_len // SECTOR)):
            d = r.sector(vds_loc + k)
            tag = struct.unpack_from("<H", d, 0)[0]
            if tag == 5:
                self.part_start = struct.unpack_from("<I", d, 188)[0]
            elif tag == 6:
                self.label = self._dstring(d[84:212])
                fsd = struct.unpack_from("<IIH", d, 248)       # long_ad: длина, блок, раздел
            elif tag == 8:
                break
        if self.part_start is None or fsd is None:
            raise ValueError("bad udf")
        f = self._block(fsd[1])
        if struct.unpack_from("<H", f, 0)[0] != 256:
            raise ValueError("no fsd")
        self.root_icb = struct.unpack_from("<I", f, 404)[0]

    @staticmethod
    def _dstring(b):
        if not b:
            return ""
        ln = b[-1]
        body = b[:ln] if 0 < ln < len(b) else b[:-1]
        if not body:
            return ""
        if body[0] == 8:
            return body[1:].decode("latin-1", "replace").strip("\x00 ")
        if body[0] == 16:
            return body[1:].decode("utf-16-be", "replace").strip("\x00 ")
        return ""

    def _block(self, lbn):
        return self.r.sector(self.part_start + lbn)

    def _entry(self, lbn):
        """Файловая запись: (каталог?, длина, [(смещение в образе, длина)], встроенные данные)."""
        d = self._block(lbn)
        tag = struct.unpack_from("<H", d, 0)[0]
        if tag == 261:
            l_ea, l_ad = struct.unpack_from("<II", d, 168)
            start = 176
        elif tag == 266:
            l_ea, l_ad = struct.unpack_from("<II", d, 208)
            start = 216
        else:
            return None
        ftype = d[16 + 11]
        flags = struct.unpack_from("<H", d, 16 + 18)[0] & 7
        length = struct.unpack_from("<Q", d, 56)[0]
        ad = d[start + l_ea:start + l_ea + l_ad]
        extents = []
        if flags == 3:
            return ftype == 4, length, [], ad[:length]
        step = 8 if flags == 0 else 16
        for j in range(0, len(ad) - step + 1, step):
            ln, pos = struct.unpack_from("<II", ad, j)
            if ln & 0x3FFFFFFF == 0:
                break
            if ln >> 30 in (0, 1):
                extents.append(((self.part_start + pos) * SECTOR, ln & 0x3FFFFFFF))
        return ftype == 4, length, extents, None

    def _data(self, ent, offset, n):
        is_dir, length, extents, inline = ent
        n = max(0, min(n, length - offset))
        if inline is not None:
            return inline[offset:offset + n]
        out = bytearray()
        pos = 0
        for off, ln in extents:
            if offset < pos + ln and len(out) < n:
                a = max(0, offset - pos)
                take = min(ln - a, n - len(out))
                out += self.r.read(off + a, take)
            pos += ln
            if len(out) >= n:
                break
        return bytes(out)

    def _list(self, lbn):
        ent = self._entry(lbn)
        if ent is None:
            return []
        data = self._data(ent, 0, min(ent[1], 4 << 20))
        res, i = [], 0
        while i + 38 <= len(data):
            if struct.unpack_from("<H", data, i)[0] != 257:
                break
            chars, l_fi = data[i + 18], data[i + 19]
            icb = struct.unpack_from("<I", data, i + 24)[0]
            l_iu = struct.unpack_from("<H", data, i + 36)[0]
            raw = data[i + 38 + l_iu:i + 38 + l_iu + l_fi]
            i += (38 + l_iu + l_fi + 3) & ~3
            if chars & 8 or not raw:       # «..»
                continue
            if raw[0] == 8:
                name = raw[1:].decode("latin-1", "replace")
            elif raw[0] == 16:
                name = raw[1:].decode("utf-16-be", "replace")
            else:
                continue
            res.append((name, icb, bool(chars & 2)))
        return res

    def _find(self, path):
        lbn, is_dir = self.root_icb, True
        for part in [p for p in path.split("/") if p]:
            if not is_dir:
                return None
            for name, icb, d in self._list(lbn):
                if name.lower() == part.lower():
                    lbn, is_dir = icb, d
                    break
            else:
                return None
        return lbn, is_dir

    def listdir(self, path="/"):
        f = self._find(path)
        if f is None or not f[1]:
            return None
        return [(n, {"dir": d}) for n, _i, d in self._list(f[0])]

    def read_file(self, path, limit=1 << 20, offset=0):
        f = self._find(path)
        if f is None or f[1]:
            return None
        ent = self._entry(f[0])
        return None if ent is None else self._data(ent, offset, limit)

    def file_size(self, path):
        f = self._find(path)
        if f is None:
            return None
        ent = self._entry(f[0])
        return ent[1] if ent else None


class _FS:
    """UDF, если есть (в нём видны все файлы Windows), иначе ISO 9660."""

    def __init__(self, r):
        self.iso = self.udf = None
        try:
            self.iso = ISO9660(r)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.udf = UDF(r)
        except Exception:  # noqa: BLE001
            pass
        if self.iso is None and self.udf is None:
            raise ValueError("not an optical image")
        self.label = (self.iso.label if self.iso else "") or (self.udf.label if self.udf else "")

    def _try(self, meth, *a, **k):
        for fs in (self.udf, self.iso):
            if fs is None:
                continue
            try:
                v = getattr(fs, meth)(*a, **k)
            except Exception:  # noqa: BLE001
                v = None
            if v:
                return v
        return None

    def listdir(self, path="/"):
        return self._try("listdir", path) or []

    def names(self, path="/"):
        return [n for n, _e in self.listdir(path)]

    def read_file(self, path, limit=1 << 20, offset=0):
        return self._try("read_file", path, limit=limit, offset=offset)

    def text(self, path, limit=65536):
        b = self.read_file(path, limit)
        if not b:
            return ""
        for enc in ("utf-8", "utf-16"):
            try:
                return b.decode(enc)
            except UnicodeDecodeError:
                continue
        return b.decode("latin-1", "replace")

    def file_size(self, path):
        return self._try("file_size", path)


# ------------------------------------------------------------------ Windows
ARCH = {0: "x86", 5: "ARM", 9: "x64", 12: "ARM64"}
# метки томов, которые ставит Microsoft: GRMCULFRER_RU_DVD, CCCOMA_X64FRE_RU-RU_DV9, ESD-ISO…
MS_LABEL = re.compile(r"(FRE[A-Z]?_[A-Z]{2}(-[A-Z]{2,4})?_DV[D\d]|^ESD-ISO$|^[A-Z0-9]+_X(64|86)FRE)", re.I)
STD_ROOT = {"boot", "efi", "sources", "support", "autorun.inf", "bootmgr", "bootmgr.efi", "setup.exe", "upgrade",
            "readme.txt", "bootmgfw.efi", "__chunk_data"}       # последние два — в новых образах Windows 11
SUSPECT_WORDS = re.compile(r"\b(by|lite|mini|tiny|game|gamer|ghost|rev|revi|atlas|compact|optimi[sz]ed|super|"
                           r"ultra|aio|ltsc\s*mod|x-lite|xlite|modified|tweak|debloat|spectre|sharky|flibustier|"
                           r"zver|sg|kms)\b", re.I)


def windows_product(build, minor=0, major=10, server=False):
    if server:
        return {7600: "Windows Server 2008 R2", 7601: "Windows Server 2008 R2 SP1", 9200: "Windows Server 2012",
                9600: "Windows Server 2012 R2", 14393: "Windows Server 2016", 17763: "Windows Server 2019",
                20348: "Windows Server 2022", 26100: "Windows Server 2025"}.get(build, "Windows Server")
    if build in (7600, 7601):
        return "Windows 7" + (" SP1" if build == 7601 else "")
    if build == 9200:
        return "Windows 8"
    if build == 9600:
        return "Windows 8.1"
    if major == 6 and minor == 0:
        return "Windows Vista"
    if 10240 <= build < 22000:
        rel = {10240: "1507", 10586: "1511", 14393: "1607", 15063: "1703", 16299: "1709", 17134: "1803",
               17763: "1809", 18362: "1903", 18363: "1909", 19041: "2004", 19042: "20H2", 19043: "21H1",
               19044: "21H2", 19045: "22H2"}.get(build)
        return "Windows 10" + (f" {rel}" if rel else "")
    if build >= 22000:
        rel = {22000: "21H2", 22621: "22H2", 22631: "23H2", 26100: "24H2", 26200: "25H2"}.get(build)
        return "Windows 11" + (f" {rel}" if rel else "")
    return "Windows"


def _wim_xml(fs, path):
    head = fs.read_file(path, 208)
    if not head or head[:8] != b"MSWIM\x00\x00\x00":
        return None
    size = int.from_bytes(head[72:79], "little")
    off = struct.unpack_from("<Q", head, 80)[0]
    if not 0 < size < (8 << 20):
        return None
    raw = fs.read_file(path, size, offset=off)
    if not raw:
        return None
    try:
        return ET.fromstring(raw.decode("utf-16-le").lstrip("\ufeff"))
    except Exception:  # noqa: BLE001
        return None


def _filetime(node):
    try:
        hi = int(node.findtext("HIGHPART"), 16)
        lo = int(node.findtext("LOWPART"), 16)
        return datetime.fromtimestamp(((hi << 32) | lo) / 1e7 - 11644473600, timezone.utc)
    except Exception:  # noqa: BLE001
        return None


def _windows(fs, info):
    wim = next((p for p in ("sources/install.wim", "sources/install.esd") if fs.file_size(p)), None)
    images = []
    if wim:
        root = _wim_xml(fs, wim)
        for im in (root.findall("IMAGE") if root is not None else []):
            w = im.find("WINDOWS")
            ver = w.find("VERSION") if w is not None else None

            def num(node, tag):
                try:
                    return int(node.findtext(tag) or 0)
                except (TypeError, ValueError):
                    return 0
            images.append({
                "name": im.findtext("NAME") or "",
                "display": im.findtext("DISPLAYNAME") or im.findtext("NAME") or "",
                "edition": (w.findtext("EDITIONID") if w is not None else "") or "",
                "type": (w.findtext("INSTALLATIONTYPE") if w is not None else "") or "",
                "arch": ARCH.get(num(w, "ARCH") if w is not None else -1, ""),
                "build": num(ver, "BUILD") if ver is not None else 0,
                "major": num(ver, "MAJOR") if ver is not None else 0,
                "minor": num(ver, "MINOR") if ver is not None else 0,
                "lang": (w.findtext("LANGUAGES/DEFAULT") or w.findtext("LANGUAGES/LANGUAGE") or "") if w is not None
                else "",
                "created": _filetime(im.find("CREATIONTIME")) if im.find("CREATIONTIME") is not None else None,
                "modified": _filetime(im.find("LASTMODIFICATIONTIME"))
                if im.find("LASTMODIFICATIONTIME") is not None else None,
            })
    info["family"] = "windows"
    info["method"] = "windows"
    info["badge"] = ("svg:windows", "#0078d4")
    first = images[0] if images else None
    server = any("server" in (i["type"] + i["edition"]).lower() for i in images)
    if first:
        prod = windows_product(first["build"], first["minor"], first["major"], server)
    else:
        n = (info["file"] + " " + fs.label).lower()
        prod = "Windows"
        for k, v in (("11", "Windows 11"), ("10", "Windows 10"), ("8.1", "Windows 8.1"), ("8", "Windows 8"),
                     ("7", "Windows 7"), ("server", "Windows Server")):
            if k in n:
                prod = v
                break
    archs = sorted({i["arch"] for i in images if i["arch"]})
    langs = sorted({i["lang"] for i in images if i["lang"]})
    info["title"] = prod
    sub = []
    if len(images) == 1:
        sub.append(first["display"] or first["name"])
    elif images:
        sub.append(tr('{0} редакций').format(len(images)) if len(images) > 4 else
                   tr('Редакции: {0}').format(", ".join(_short_ed(i, prod) for i in images)))
    if archs:
        sub.append(" + ".join(archs))
    if langs:
        sub.append(", ".join(langs))
    info["subtitle"] = " · ".join(x for x in sub if x)
    info["editions"] = [i["display"] or i["name"] for i in images]
    info["build"] = first["build"] if first else 0
    info["archs"] = archs
    info["server"] = server
    info["has_unattend"] = any(n.lower() in ("autounattend.xml", "unattend.xml") for n in fs.names("/"))
    if first and first["build"]:
        info["facts"].append(tr('Сборка {0}').format(f"{first['build']}"))
    if wim and wim.endswith(".esd"):
        info["facts"].append(tr('Сжатый install.esd'))
    wsize = fs.file_size(wim) if wim else 0
    if wsize and wsize >= 4294967295:
        info["facts"].append(tr('install.wim больше 4 ГБ — будет разделён'))
    # другие файлы больше 4 ГБ (бывает в сборках) — FAT32 их не примет, понадобится NTFS
    for d in ("/", "sources"):
        for n in fs.names(d):
            pth = n if d == "/" else f"{d}/{n}"
            if n.lower() in ("install.wim", "install.esd"):
                continue
            sz = fs.file_size(pth) or 0
            if sz > 4294967295:
                info["big_other"] = n
                info["facts"].append(tr('Файл больше 4 ГБ — флешка будет в NTFS'))
                break
        if info.get("big_other"):
            break
    # ---- оригинал или сборка
    strong, weak = [], []
    root_names = fs.names("/")
    extra = [n for n in root_names if n.lower() not in STD_ROOT]
    for n in extra:
        if n.lower() in ("autounattend.xml", "unattend.xml"):
            strong.append(tr('Есть файл автоматической установки ({0}) — установка пойдёт с чужими настройками').format(n))
    other = [n for n in extra if n.lower() not in ("autounattend.xml", "unattend.xml")]
    # программы и архивы в корне — явный признак сборки; прочие новые файлы Microsoft иногда добавляет сама
    progs = [n for n in other if re.search(r"\.(exe|cmd|bat|reg|ps1|vbs|msi|7z|zip|rar|iso)$", n, re.I)]
    rest = [n for n in other if n not in progs]
    if progs:
        strong.append(tr('В корне образа есть посторонние программы: {0}').format(", ".join(progs[:6]) +
                                                                               ("…" if len(progs) > 6 else "")))
    if rest:
        weak.append(tr('В корне образа есть непривычные файлы: {0}').format(", ".join(rest[:6]) +
                                                                          ("…" if len(rest) > 6 else "")))
    src = [n.lower() for n in fs.names("sources")]
    if "$oem$" in src:
        strong.append(tr('Есть папка $OEM$ — в установку добавлены программы или настройки'))
    odd = [i["name"] for i in images if not i["name"].lower().startswith("windows") or SUSPECT_WORDS.search(i["name"])]
    if odd:
        strong.append(tr('Названия редакций изменены: {0}').format(", ".join(f"«{x}»" for x in odd[:3])))
    if len(archs) > 1:
        strong.append(tr('Сборка «всё в одном»: разные разрядности в одном install.wim'))
    late = [i for i in images if i["created"] and i["modified"] and (i["modified"] - i["created"]).days > 7]
    if late:
        days = max((i["modified"] - i["created"]).days for i in late)
        weak.append(tr('Редакции изменялись после выпуска (позже на {0} дн.)').format(days))
    if not MS_LABEL.search(fs.label or ""):
        weak.append(tr('Метка тома «{0}» не похожа на метки Microsoft').format(fs.label or "—"))
    if not images:
        weak.append(tr('Не удалось прочитать список редакций'))
    info["reasons"] = strong + weak
    try:
        from . import checksums
        ver = checksums.verified(info["path"])
    except Exception:  # noqa: BLE001
        ver = None
    if ver:
        info["verified"] = ver
        info["verdict"] = ("original", tr('Контрольная сумма совпала с указанной на сайте'))
        info["reasons"] = []
    elif strong:
        info["verdict"] = ("modified", tr('Изменённая сборка — не от Microsoft'))
    elif len(weak) >= 2:
        info["verdict"] = ("unsure", tr('Возможно, изменённая сборка'))
    elif weak:
        info["verdict"] = ("likely", tr('Похоже на оригинальный образ'))
    else:
        info["verdict"] = ("original", tr('Оригинальный образ Microsoft'))


def _short_ed(img, prod):
    n = img["display"] or img["name"]
    for p in (prod, prod.split(" ")[0] + " " + (prod.split(" ")[1] if " " in prod else ""), "Windows 7", "Windows 8.1",
              "Windows 8", "Windows 10", "Windows 11", "Windows"):
        if p and n.lower().startswith(p.lower()):
            n = n[len(p):]
            break
    n = n.strip(" -") or img["edition"] or img["name"]
    if n.isupper():
        n = {"HOMEBASIC": "Home Basic", "HOMEPREMIUM": "Home Premium", "PROFESSIONAL": "Professional",
             "ULTIMATE": "Ultimate", "STARTER": "Starter", "ENTERPRISE": "Enterprise"}.get(n.replace(" ", ""), n.title())
    return n


# ------------------------------------------------------------------ Linux
DISTROS = (
    # (шаблон, название, буквы значка, цвет)
    (r"linux\s*mint|linuxmint", "Linux Mint", "LM", "#87cf3e"),
    (r"kubuntu", "Kubuntu", "K", "#0079c1"),
    (r"xubuntu", "Xubuntu", "X", "#2c5aa0"),
    (r"lubuntu", "Lubuntu", "L", "#0068c8"),
    (r"ubuntu\s*mate|ubuntu-mate", "Ubuntu MATE", "UM", "#84a454"),
    (r"ubuntu\s*budgie", "Ubuntu Budgie", "UB", "#6993bd"),
    (r"kde\s*neon|neon", "KDE neon", "N", "#1d99f3"),
    (r"pop.?_?os|pop!_os", "Pop!_OS", "P", "#48b9c7"),
    (r"elementary", "elementary OS", "e", "#64baff"),
    (r"zorin", "Zorin OS", "Z", "#15a6f0"),
    (r"kali", "Kali Linux", "K", "#367bf0"),
    (r"tails", "Tails", "T", "#56347c"),
    (r"\bmx[-_ ]?\d|mx\s*linux", "MX Linux", "MX", "#3c3c3c"),
    (r"deepin", "deepin", "d", "#0081ff"),
    (r"ubuntu", "Ubuntu", "U", "#e95420"),
    (r"debian", "Debian", "D", "#a81d33"),
    (r"fedora", "Fedora", "F", "#51a2da"),
    (r"rocky", "Rocky Linux", "R", "#10b981"),
    (r"alma", "AlmaLinux", "A", "#0f4266"),
    (r"centos", "CentOS", "C", "#a14f8c"),
    (r"red\s*hat|rhel", "Red Hat Enterprise Linux", "RH", "#ee0000"),
    (r"opensuse|suse", "openSUSE", "oS", "#73ba25"),
    (r"manjaro", "Manjaro", "M", "#35bf5c"),
    (r"endeavour", "EndeavourOS", "E", "#7f3fbf"),
    (r"garuda", "Garuda Linux", "G", "#ab47bc"),
    (r"cachyos", "CachyOS", "C", "#00ccff"),
    (r"^arch|archlinux|arch[-_]\d", "Arch Linux", "A", "#1793d1"),
    (r"nixos", "NixOS", "N", "#7ebae4"),
    (r"gentoo", "Gentoo", "G", "#54487a"),
    (r"alpine", "Alpine Linux", "A", "#0d597f"),
    (r"void", "Void Linux", "V", "#478061"),
    (r"slackware", "Slackware", "S", "#4b4b80"),
    (r"mageia", "Mageia", "M", "#2397d4"),
    (r"solus", "Solus", "S", "#5294e2"),
    (r"astra", "Astra Linux", "A", "#1f6fb5"),
    (r"alt\s*linux|altlinux|alt-(workstation|education|kworkstation)", "ALT Linux", "A", "#f0a30a"),
    (r"rosa", "ROSA", "R", "#1d87c9"),
    (r"proxmox", "Proxmox VE", "P", "#e57000"),
    (r"truenas", "TrueNAS", "T", "#0095d5"),
    (r"clonezilla", "Clonezilla", "C", "#c4302b"),
    (r"gparted", "GParted Live", "G", "#a40000"),
    (r"memtest", "Memtest86+", "M", "#555555"),
    (r"systemrescue|sysrcd", "SystemRescue", "S", "#2d7d9a"),
)
DESKTOPS = (("cinnamon", "Cinnamon"), ("mate", "MATE"), ("xfce", "Xfce"), ("plasma", "KDE Plasma"),
            ("kde", "KDE Plasma"), ("gnome", "GNOME"), ("lxqt", "LXQt"), ("lxde", "LXDE"), ("budgie", "Budgie"),
            ("cosmic", "COSMIC"), ("-ws-", "GNOME"), ("workstation", "GNOME"), ("hyprland", "Hyprland"))
ARCHS = (("amd64", "64-бит"), ("x86_64", "64-бит"), ("64bit", "64-бит"), ("64-bit", "64-бит"),
         ("arm64", "ARM64"), ("aarch64", "ARM64"), ("i386", "32-бит"), ("i686", "32-бит"), ("32bit", "32-бит"))


def _linux(fs, info):
    names = [n.lower() for n in fs.names("/")]
    disk_info = fs.text(".disk/info", 1024).strip()
    tree = fs.text(".treeinfo", 8192)
    hay = " ".join([disk_info, fs.label, info["file"], tree[:400]]).lower()
    name, letters, color = None, "L", "#3c8b4a"
    for pat, nm, lt, col in DISTROS:
        if re.search(pat, hay):
            name, letters, color = nm, lt, col
            break
    linuxish = bool(disk_info or tree or {"casper", "live", "liveos", "arch", "isolinux", "boot", "syslinux",
                                          "images", "install", "loader", "efi"} & set(names))
    if not name and not linuxish:
        return False
    version = ""
    m = re.search(r'\d+(\.\d+)*(\s*lts)?(\s*"[^"]+")?', disk_info, re.I)
    if disk_info and m:
        version = m.group(0)
    elif tree:
        vm = re.search(r"^version\s*=\s*(.+)$", tree, re.M)
        version = vm.group(1).strip() if vm else ""
    else:
        vm = re.search(r"(\d{2,4}(\.\d+){0,2})", fs.label + " " + info["file"])
        version = vm.group(1) if vm else ""
    dm = re.search(r"(20\d\d)[._-]?(\d\d)[._-]?(\d\d)?", info["file"] + " " + fs.label)
    if name in ("Arch Linux", "EndeavourOS", "CachyOS", "Garuda Linux", "SystemRescue") and dm:
        version = f"{dm.group(1)}.{dm.group(2)}"
    desk = next((d for k, d in DESKTOPS if k in hay), "")
    arch = next((a for k, a in ARCHS if k in hay), "")
    info["family"] = "linux"
    info["method"] = "dd"
    info["badge"] = (letters, color)
    info["title"] = " ".join(x for x in (name or "Linux", version.replace('"', "«", 1).replace('"', "»", 1)) if x)
    info["subtitle"] = " · ".join(x for x in (desk, tr(arch) if arch else "") if x)
    live = {"casper", "live", "liveos", "arch"} & set(names) or "live" in hay
    info["facts"].append(tr('Можно попробовать без установки') if live else tr('Только установщик'))
    if info.get("hybrid"):
        info["facts"].append(tr('Гибридный образ — пишется как есть'))
    else:
        info["facts"].append(tr('Не гибридный образ — с флешки может не загрузиться'))
        info["warn"] = True
    if "efi" in names or fs.names("EFI"):
        info["facts"].append("UEFI")
    return True


# ------------------------------------------------------------------ macOS
MAC_NAMES = (("tahoe", "macOS Tahoe 26"), ("sequoia", "macOS Sequoia 15"), ("sonoma", "macOS Sonoma 14"),
             ("ventura", "macOS Ventura 13"), ("monterey", "macOS Monterey 12"), ("big sur", "macOS Big Sur 11"),
             ("bigsur", "macOS Big Sur 11"), ("catalina", "macOS Catalina 10.15"), ("mojave", "macOS Mojave 10.14"),
             ("high sierra", "macOS High Sierra 10.13"), ("highsierra", "macOS High Sierra 10.13"),
             ("sierra", "macOS Sierra 10.12"), ("el capitan", "OS X El Capitan"), ("elcapitan", "OS X El Capitan"),
             ("yosemite", "OS X Yosemite"))
APPLE_GUIDS = {"48465300-0000-11aa-aa11-00306543ecac": "HFS+", "7c3457ef-0000-11aa-aa11-00306543ecac": "APFS",
               "426f6f74-0000-11aa-aa11-00306543ecac": "Apple Boot"}


def _guid(b):
    a, b2, c = struct.unpack_from("<IHH", b, 0)
    return f"{a:08x}-{b2:04x}-{c:04x}-{b[8:10].hex()}-{b[10:16].hex()}"


def _mac_raw(r):
    """Сырой образ с разделами Apple (GPT) или HFS+ без таблицы разделов."""
    if r.read(1024, 2) in (b"H+", b"HX"):
        return "HFS+"
    for sec in (512, 4096):
        h = r.read(sec, 92)
        if h[:8] != b"EFI PART":
            continue
        lba, n, sz = struct.unpack_from("<QII", h, 72)
        ents = r.read(lba * sec, min(n, 128) * sz)
        for i in range(0, len(ents) - 16, sz):
            g = _guid(ents[i:i + 16])
            if g in APPLE_GUIDS:
                return APPLE_GUIDS[g]
    return None


def dmg_info(path):
    """Образ .dmg: {'sectors': …, 'size': байт после распаковки, 'parts': [имена разделов]} или None."""
    try:
        with open(path, "rb") as f:
            f.seek(-512, 2)
            k = f.read(512)
            if k[:4] != b"koly":
                return None
            xml_off, xml_len = struct.unpack_from(">QQ", k, 0xD8)
            sectors = struct.unpack_from(">Q", k, 0x1EC)[0]
            parts = []
            if 0 < xml_len < (16 << 20):
                f.seek(xml_off)
                x = f.read(xml_len).decode("utf-8", "replace")
                parts = re.findall(r"<key>(?:CFName|Name)</key>\s*<string>([^<]*)</string>", x)
            return {"sectors": sectors, "size": sectors * 512, "parts": parts}
    except OSError:
        return None


def _mac(info, fstype, path):
    n = info["file"].lower().replace("_", " ").replace("-", " ")
    title = next((v for k, v in MAC_NAMES if k in n), "macOS")
    info["family"] = "macos"
    info["badge"] = ("⌘", "#6e6e73")
    info["title"] = title
    recovery = "basesystem" in n or "recovery" in n
    info["subtitle"] = tr('Образ восстановления — установка скачает macOS из интернета') if recovery else \
        tr('Установщик macOS')
    if fstype:
        info["facts"].append(fstype)
    info["facts"].append(tr('Загружается на компьютерах Mac'))


# ------------------------------------------------------------------ главное
def identify(path):
    """Что за образ. Возвращает словарь:
    family: windows | linux | macos | other;  title, subtitle — для показа;  badge: (буквы или svg:имя, цвет);
    method: windows | dd | macos;  verdict: (original|likely|modified, текст) — только Windows;
    reasons: [почему сборка не оригинальная];  facts: [короткие плашки];  hybrid: можно писать как есть."""
    info = {"family": "other", "title": os.path.basename(path), "subtitle": "", "badge": ("svg:disc", "#7a7a7a"),
            "method": "dd", "verdict": None, "reasons": [], "facts": [], "file": os.path.basename(path),
            "hybrid": False, "warn": False, "unpacked": None, "path": path}
    low = path.lower()
    if low.endswith(".dmg"):
        d = dmg_info(path)
        if d is not None:
            info["unpacked"] = d["size"]
            fstype = "APFS" if any("apfs" in p.lower() for p in d["parts"]) else \
                ("HFS+" if any("hfs" in p.lower() for p in d["parts"]) else "")
            _mac(info, fstype, path)
            info["method"] = "macos"
            info["facts"].append(tr('Будет распакован: {0}').format(_hs(d["size"])))
            return info
        info["subtitle"] = tr('Не удалось прочитать образ DMG')
        return info
    try:
        r = _Reader(path)
    except OSError:
        return info
    try:
        mbr = r.read(0, 512)
        info["hybrid"] = len(mbr) == 512 and mbr[510:512] == b"\x55\xaa" and \
            (any(mbr[446 + 16 * i + 4] for i in range(4)) or r.read(512, 8) == b"EFI PART")
        mt = _mac_raw(r)
        if mt:
            _mac(info, mt, path)
            info["method"] = "dd"
            return info
        try:
            fs = _FS(r)
        except ValueError:
            if info["hybrid"] or low.endswith(".img"):
                info["subtitle"] = tr('Образ диска')
                info["badge"] = ("svg:drive", "#7a7a7a")
            return info
        info["label"] = fs.label
        src = [n.lower() for n in fs.names("sources")]
        rootl = [n.lower() for n in fs.names("/")]
        if {"install.wim", "install.esd", "boot.wim"} & set(src) or "bootmgr" in rootl or \
                ("grldr" in rootl and any(x.startswith("win") or x == "sources" for x in rootl)):
            _windows(fs, info)
            return info
        if _linux(fs, info):
            return info
        info["subtitle"] = tr('Метка тома: {0}').format(fs.label) if fs.label else ""
        return info
    finally:
        r.close()


def _hs(n):
    from .utils import human_size
    return human_size(n)
