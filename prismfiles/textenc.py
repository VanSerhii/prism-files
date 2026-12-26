"""Кодировка текстовых файлов: UTF-8/UTF-16 по метке или проверке, иначе старые однобайтовые кодировки
(Windows-1251, KOI8-R, CP866 — тексты из Windows и DOS, например Readme на флешках сборок)."""
import locale

CYRILLIC = ("cp1251", "koi8_r", "cp866")


def _latin_guess():
    lang = (locale.getlocale()[0] or "").lower()
    if lang.startswith(("pl", "cs", "sk", "hu", "sl", "hr", "ro")):
        return "cp1250"
    if lang.startswith("tr"):
        return "cp1254"
    return "cp1252"


def _utf8(data):
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as e:
        if e.start >= len(data) - 3:          # файл прочитан не целиком — оборван последний символ
            try:
                return data[:e.start].decode("utf-8")
            except UnicodeDecodeError:
                return None
        return None


def detect(data):
    """Имя кодировки для байтов текста."""
    if data.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    sample = data[:4096]
    if len(sample) >= 4 and sample.count(b"\0") > len(sample) // 4:   # UTF-16 без метки
        return "utf-16-le" if sample[1::2].count(b"\0") > sample[0::2].count(b"\0") else "utf-16-be"
    if _utf8(data) is not None:
        return "utf-8"
    high = [i for i, b in enumerate(data) if b >= 0x80]
    if not high:
        return "utf-8"
    # латиница: старшие байты — отдельные буквы внутри латинских слов (ä, ł, ş);
    # кириллица — целые слова из старших байтов, рядом с ними пробелы и знаки
    latin = cyr = 0
    i, n = 0, len(data)
    while i < n:
        if data[i] < 0x80:
            i += 1
            continue
        j = i
        while j < n and data[j] >= 0x80:
            j += 1
        near = (i > 0 and chr(data[i - 1]).isalpha()) or (j < n and chr(data[j]).isalpha())
        if near:
            latin += 1
        else:
            cyr += 1
        i = j
    if latin > cyr:
        return _latin_guess()
    best, score = "cp1251", -1
    for enc in CYRILLIC:
        t = data.decode(enc, errors="replace")
        s = sum(1 for c in t if "а" <= c <= "я" or c == "ё") - sum(1 for c in t if "\u2500" <= c <= "\u25ff")
        if s > score:
            best, score = enc, s
    return best


def decode(data):
    """Текст из байтов с подходящей кодировкой (непонятные байты заменяются)."""
    enc = detect(data)
    if enc == "utf-8":
        t = _utf8(data)
        if t is not None:
            return t
    return data.decode(enc, errors="replace")
