# Для разработчика

## Как выпустить версию

1. Поднимите номер в `prismfiles/__init__.py` (`__version__ = "1.2.0"`).
2. Добавьте раздел `## 1.2.0` в `CHANGELOG.md`.
3. Отправьте тег: `git tag v1.2.0 && git push origin v1.2.0`.
   GitHub Actions (`.github/workflows/release.yml`) соберёт архив, пакет `.deb`, `SHA256SUMS`
   и опубликует выпуск. Можно и вручную: `./release.sh` (с GitHub CLI `gh` — сам опубликует).
   Сборка Flatpak (экспериментальная) запускается отдельно и только вручную:
   Actions → «Flatpak» → Run workflow, или `gh workflow run flatpak.yml`.

## Автопроверка

Каждое изменение проверяется на GitHub Actions (`.github/workflows/ci.yml`) в Ubuntu 24.04,
Ubuntu 26.04 и Linux Mint 22: программа запускается на настоящем Qt без экрана, проходят тесты
из `tests/`, собирается и устанавливается пакет `.deb`. Локально:
`QT_QPA_PLATFORM=offscreen python3 -m pytest -q tests`.

## Версия Qt

Программа проверена с версией PySide6 из файла `prismfiles/data/qt-version`. Установщик ставит именно её;
если библиотеки Qt повреждены, программа восстанавливает их сама (вручную: `prism-files --repair`).

