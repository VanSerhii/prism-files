# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
"""Перевод интерфейса. Исходный язык — русский; переводы лежат в data/i18n/<код>.json.
Язык выбирается в настройках или берётся из локали системы при запуске."""
import json
import os

LANGUAGES = [
    ("ru", "Русский"),
    ("uk", "Українська"),
    ("en", "English"),
    ("pl", "Polski"),
    ("de", "Deutsch"),
    ("fr", "Français"),
    ("es", "Español"),
    ("it", "Italiano"),
    ("pt", "Português"),
    ("tr", "Türkçe"),
]
CODES = {c for c, _n in LANGUAGES}

_ITEMS = {
    "ru": ("элемент", "элемента", "элементов"),
    "uk": ("елемент", "елементи", "елементів"),
    "pl": ("element", "elementy", "elementów"),
    "en": ("item", "items"),
    "de": ("Element", "Elemente"),
    "fr": ("élément", "éléments"),
    "es": ("elemento", "elementos"),
    "it": ("elemento", "elementi"),
    "pt": ("item", "itens"),
    "tr": ("öğe", "öğe"),
}
_UNITS = {
    "ru": ["Б", "КБ", "МБ", "ГБ", "ТБ", "ПБ"],
    "uk": ["Б", "КБ", "МБ", "ГБ", "ТБ", "ПБ"],
    "fr": ["o", "Ko", "Mo", "Go", "To", "Po"],
}
_DEFAULT_UNITS = ["B", "KB", "MB", "GB", "TB", "PB"]


def system_language():
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(var, "")
        for part in val.split(":"):
            code = part.split(".")[0].split("_")[0].split("@")[0].lower()
            if code in CODES:
                return code
            if code and code not in ("c", "posix"):
                break
    return "en"


def configured_language():
    try:
        from PySide6.QtCore import QSettings
        raw = QSettings("prism-files", "prism-files").value("config")
        if raw:
            lang = json.loads(raw).get("language", "auto")
            if lang in CODES:
                return lang
    except Exception:
        pass
    return system_language()


LANG = configured_language()
_catalog = {}
if LANG != "ru":
    try:
        with open(os.path.join(os.path.dirname(__file__), "data", "i18n", LANG + ".json"), encoding="utf-8") as f:
            _catalog = json.load(f)
    except (OSError, ValueError):
        _catalog = {}


SOFT_BOLD = ('<span style="font-weight:500">', "</span>")


def soften(html):
    """Выделение в тексте — полужирным (Medium), а не жирным: так спокойнее для глаз."""
    if "<b>" not in html:
        return html
    return html.replace("<b>", SOFT_BOLD[0]).replace("</b>", SOFT_BOLD[1])


def tr(text):
    """Перевод строки интерфейса (ключ — русский текст)."""
    return soften(_catalog.get(text, text) if _catalog else text)


def plural_index(n):
    n = abs(int(n))
    if LANG in ("ru", "uk"):
        if 11 <= n % 100 <= 19:
            return 2
        if n % 10 == 1:
            return 0
        if 2 <= n % 10 <= 4:
            return 1
        return 2
    if LANG == "pl":
        if n == 1:
            return 0
        if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
            return 1
        return 2
    if LANG == "fr":
        return 0 if n <= 1 else 1
    return 0 if n == 1 else 1


def items_text(n):
    forms = _ITEMS.get(LANG, _ITEMS["en"])
    i = min(plural_index(n), len(forms) - 1)
    return f"{n} {forms[i]}"


def size_units():
    return _UNITS.get(LANG, _DEFAULT_UNITS)


def decimal_sep():
    return "." if LANG in ("en",) else ","
