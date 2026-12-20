# История изменений / Changelog

## 1.1.1
**Prism Files** — a modern file manager for Ubuntu 24.04+ and Linux Mint 22+ · современный файловый менеджер для Ubuntu 24.04+ и Linux Mint 22+.

![Prism Files](https://raw.githubusercontent.com/VanSerhii/prism-files/main/docs/screenshots/light.png)

### 🇬🇧 What's new in 1.1
- **Operation queue** — copies to the same disk run one after another; *Operations* window (Ctrl+Shift+O): pause, cancel, reorder.
- **Quick look (Space)** — zoom, animated GIFs, PDF pages, video and music details, archive and folder contents, Markdown.
- **Photo gallery** (Ctrl+4) — a clean grid of square tiles.
- **Compare and sync two panes** (Ctrl+Shift+E). Nothing is deleted.
- **Smarter search** — type, size and date filters, search inside PDF and Office documents, saved searches.
- **Batch rename** by photo date (EXIF) and regular expressions.
- **Tabs** — drop files onto a tab, move a tab to the other pane.
- **Cloud drives** — status badges and *Always keep on this device*; stuck connections are fixed automatically.
- **NAS in one click** — remembered folders, availability check, reconnect after sleep.
- **Reliability** — self-repair of Qt libraries, safe mode after a crash.

### 🇷🇺 Что нового в 1.1
- **Очередь операций** — копирования на один диск идут по очереди; окно «Операции» (Ctrl+Shift+O): пауза, отмена, порядок.
- **Быстрый просмотр (пробел)** — масштаб, GIF, PDF по страницам, подробности видео и музыки, содержимое архивов и папок, Markdown.
- **Галерея фото** (Ctrl+4) — ровная сетка квадратных плиток.
- **Сравнение и синхронизация двух панелей** (Ctrl+Shift+E). Ничего не удаляется.
- **Умный поиск** — фильтры по типу, размеру и дате, поиск внутри PDF и документов Office, сохранённые поиски.
- **Массовое переименование** по дате съёмки (EXIF) и регулярными выражениями.
- **Вкладки** — файлы можно бросить на вкладку, вкладку — перенести в другую панель.
- **Облачные диски** — значки состояния и «Всегда хранить на этом компьютере»; зависшие подключения исправляются сами.
- **NAS в один щелчок** — запомненные папки, проверка доступности, автоподключение после сна.
- **Надёжность** — самовосстановление библиотек Qt, безопасный режим после сбоя.

![Prism Files](https://raw.githubusercontent.com/VanSerhii/prism-files/main/docs/screenshots/dark.png)

**Install / Установка:** `prism-files_*_all.deb` — double click / двойной щелчок; or / или `./install.sh` from the archive / из архива.

## 1.1.0
Надёжность, очередь операций, быстрый просмотр, галерея и многое другое.

- Защита от поломки Qt: установщик ставит проверенную версию, программа сама проверяет и восстанавливает библиотеки
- Безопасный режим: после сбоя программа открывается без миниатюр и прозрачности, есть кнопка «Обычный режим»
- Очередь операций: копирования на один диск идут по очереди; окно «Операции» с паузой, отменой и порядком
- Быстрый просмотр (пробел): масштаб картинок, анимация GIF, PDF по страницам, видео и музыка с подробностями, архивы, папки, Markdown
- Файлы можно бросать на вкладки; вкладку можно перенести в другую панель
- Массовое переименование: дата съёмки из EXIF, регулярные выражения, порядок по дате
- Поиск: фильтры-чипы (тип, размер, дата), поиск внутри PDF и документов Office, сохранённые поиски в боковой панели
- Сравнение и синхронизация двух панелей (Ctrl+Shift+E)
- Галерея для папок с фотографиями, плавные переходы между папками
- Предупреждение о нехватке места на дисках
- Значки состояния облачных файлов и «Всегда хранить на этом компьютере»
- NAS в один щелчок: запоминание папок, проверка доступности, автоподключение после сна
- Пакет .deb, черновик Flatpak, автопроверка на GitHub Actions
- Перетаскивание нескольких файлов: работает и с выделением через Ctrl; плашка «3 · Копировать сюда»

## 1.0.0
Первый выпуск Prism Files.

- Вкладки и две панели, предпросмотр, быстрый поиск, цветные метки и цвета папок
- Диски: определение вида накопителя, подключение NTFS и APFS, безопасное извлечение, анализ места
- Локальная сеть и NAS, облака через rclone: Google Drive, Яндекс Диск, OneDrive, Dropbox, MEGA, FTP, SFTP, SMB, WebDAV
- Окно копирования с анимацией и графиком скорости
- Оформление Ubuntu и Linux Mint, светлые и тёмные темы, свой акцентный цвет, прозрачность
- Справка с инфографикой, 10 языков интерфейса
- Обновление программы прямо из неё (через выпуски GitHub)
- «Сообщить о проблеме»: отчёт только с техническими сведениями, без личных данных
