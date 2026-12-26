"""Мультизагрузочная флешка: несколько ISO на одной флешке, меню загрузки Prism (GRUB2), UEFI и BIOS.

Части:
  common.py — Общее для мультизагрузочной флешки: метки разделов, папки, мелкие помощники.
  usb.py — Флешка: разделы, подготовка (GRUB для BIOS и UEFI), настройки, копирование образов.
  analyzer.py — Распознавание образа: Windows (только оригинальные Microsoft), WinPE Стрельца, Ubuntu/Mint (casper), прочий Linux.
  linux.py — Linux: помощник в initrd для casper (образ на exFAT), хранилище изменений.
  windows.py — Windows: загрузочный раздел (родной загрузчик Windows + boot.wim с запуском Prism), запасной wimboot.
  grub.py — GRUB 2.06 для UEFI (официальные пакеты Ubuntu), сборка загрузчика, тема меню.
  menu.py — Меню загрузки: пункты, графическое и текстовое меню, автообновление меню на флешке.
  dialog.py — Окно «Мультизагрузочная флешка».
"""
from .common import DATA_LABEL, EFI_LABEL, DIR, MENU_VER, ISO_DIR, _cache, _cache_dir, _mb_log, _rm, _ascii, _safe_name, _reserve  # noqa: F401
from .usb import PREP_SCRIPT, _lsblk, parts_of, data_part, mount_data, tools_missing, esp_of, DEFAULTS, stick_settings, save_settings, mounted_sticks, Preparer, Copier  # noqa: F401
from .analyzer import analyze, _casper_boot, NOT_ORIGINAL, _windows, _strelec  # noqa: F401
from .linux import CASPER_CPIO, PERSIST_DIR, persist_rel, _casper_lines, _cpio, _write_casper_cpio, _Persist  # noqa: F401
from .windows import _win_entry, _pe_entry, _sync_pe, PE_STATE, WIMBOOT_URL, WIMBOOT_SHA256, WINPE, _wimboot_ok, fetch_wimboot, _sync_windows, GRUBENV, _ensure_grubenv, sync_esp, WB_FILES, NATIVE_FILES, WINPE_ADD, _wimlib, _inject, _iso_walk, _old_files, _sync_esp, _EspSync, _Fetch  # noqa: F401
from .grub import GRUB_EFI_LIB, GRUB_PLAIN_VER, GRUB_EFI_MODS, GRUB206_DEBS, UBUNTU_MIRRORS, _deb_extract, grub206, plain_grub, THEME_VER, FONT_RANGE, _pf2_name, _sys_font, _make_fonts, _draw_background, _box_png, _ensure_theme  # noqa: F401
from .menu import _entry, _signature, _saved_signature, _auto_lock, auto_update, OTHERS_CFG, write_menu  # noqa: F401
from .dialog import COLORS, SpaceBar, _copy_page, dialog  # noqa: F401
