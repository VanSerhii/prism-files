# Для разработчика

## Как выпустить версию

1. Поднимите номер в `prismfiles/__init__.py` (`__version__ = "1.2.0"`).
2. Добавьте раздел `## 1.2.0` в `CHANGELOG.md`.
3. Отправьте тег: `git tag v1.2.0 && git push origin v1.2.0`.
   GitHub Actions (`.github/workflows/release.yml`) соберёт архив, пакет `.deb`, `SHA256SUMS`
   и опубликует выпуск. Можно и вручную: `./release.sh` (с GitHub CLI `gh` — сам опубликует).
   Перед тегом добавьте строку `<release>` в `packaging/deb/io.github.vanserhii.PrismFiles.metainfo.xml` —
   по этому файлу «Центр приложений» показывает описание и историю версий.

## Автопроверка

Каждое изменение проверяется на GitHub Actions (`.github/workflows/ci.yml`) в Ubuntu 24.04,
Ubuntu 26.04 и Linux Mint 22: программа запускается на настоящем Qt без экрана, проходят тесты
из `tests/`, собирается и устанавливается пакет `.deb`. Локально:
`QT_QPA_PLATFORM=offscreen python3 -m pytest -q tests`.

## Версия Qt

Программа проверена с версией PySide6 из файла `prismfiles/data/qt-version`. Установщик ставит именно её;
если библиотеки Qt повреждены, программа восстанавливает их сама (вручную: `prism-files --repair`).


## Мультизагрузочная флешка: файлы для установщика Windows
`prismfiles/data/winpe/` копируется на флешку при добавлении образа Windows:
- `prismmb.cmd`, `winpeshl.ini` — скрипт, который в установщике находит флешку, подключает ISO и запускает установку;
- `prismmount64.exe`, `prismmount32.exe` — подключение ISO как DVD-привода; собираются из `tools/winpe/prismmount.c`
  командой `tools/winpe/build.sh` (нужны clang, lld-link, llvm-dlltool);
- `wimboot` — загрузчик проекта iPXE (GPL-2.0-or-later), без изменений; версия и SHA-256 указаны в `THIRD_PARTY.md`
  и в пакете `prismfiles/multiboot/` (части: `analyzer`, `grub`, `menu`, `windows`, `linux`, `usb`, `dialog`).

## Мультизагрузочная флешка: помощник для initrd (Ubuntu, Mint и другие системы на casper)
casper не читает exFAT, поэтому меню флешки добавляет к initrd системы свой маленький архив
`/prism-multiboot/casper.cpio` (собирается программой из `prismfiles/data/initrd/`):
- `05prism` — шаг casper: вызывает `prismloop` и передаёт casper раздел и смещение ISO
  (`LIVEMEDIA`, `LIVEMEDIA_OFFSET` — casper подключает образ сам);
- `ORDER` — порядок шагов casper-premount: наш шаг первым, затем штатные `10driver_updates` и `20iso_scan`;
- `prismloop` — статическая программа из `tools/initrd/prismloop.c` (сборка: `tools/initrd/build.sh`):
  сама читает служебные записи exFAT и находит раздел и смещение ISO (режим `--print`).
