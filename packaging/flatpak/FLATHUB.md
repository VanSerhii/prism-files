# Публикация на Flathub

Flathub — главный каталог приложений Linux: после публикации Prism Files появится в «Центре
приложений» Ubuntu, Linux Mint, Fedora и других систем.

## Что уже готово
- `io.github.vanserhii.PrismFiles.yml` — манифест (исходники берутся из выпуска на GitHub по тегу);
- `io.github.vanserhii.PrismFiles.metainfo.xml` — описание, снимки экрана, история версий;
- `prism-files.desktop` — ярлык;
- модуль PySide6 (`python3-pyside6.json`) собирается командой из начала манифеста.

## Как подать заявку
1. Сделайте форк https://github.com/flathub/flathub и ветку `new-pr` от неё.
2. Положите в корень ветки манифест, `python3-pyside6.json`, metainfo и `.desktop` из этой папки.
3. Откройте Pull Request в `flathub/flathub` с названием «Add io.github.vanserhii.PrismFiles».
4. Отвечайте на вопросы проверяющих в этом Pull Request.

## Важно: права приложения
Файловому менеджеру нужен доступ ко всем файлам (`--filesystem=host`) — это Flathub разрешает.
Но подключение облаков (rclone), сейфы (gocryptfs), подключение дисков и сетевых папок выполняются
системными программами через `flatpak-spawn --host` (право `--talk-name=org.freedesktop.Flatpak`).
Это право Flathub выдаёт неохотно и может попросить убрать его. Без него в версии с Flathub
перестанут работать облака, сейфы, подключение дисков и NAS — остальное будет работать.
Полная версия по-прежнему ставится пакетом .deb или `install.sh`.

Пробная сборка на GitHub: Actions → «Flatpak» → Run workflow (или `gh workflow run flatpak.yml`).
Она не запускается при выпуске, поэтому её ошибки не помечают коммиты красным крестиком.
