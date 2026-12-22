# История изменений / Changelog

## Готовится / Unreleased
<!-- Накопительные изменения следующей версии. При выпуске заголовок меняется на номер версии. -->

## 1.5.0
### 🇬🇧
- Fixed a freeze of up to half a minute when opening folders while a cloud drive (rclone) or NAS was slow: free space and thumbnails on such drives are now read without holding up the window.
- Theme switching is faster: the Qt style is set only once, windows don’t repaint halfway through, the color scheme is changed only when it differs. Slow theme switches and folder openings are logged for diagnostics.
- Switching between light and dark themes no longer freezes: recolored folder icons are now cached by icon name (before, the cache never matched and every folder was recolored again).
- Faster start: restored tabs read their folders only when first shown, and the active one after the window is already on screen (network folders such as a NAS no longer hold up the window). Faster theme switching (lighter folder recoloring). Startup timings are written to the log.
- Restored tabs are visible right after start (the tab bar is laid out again once the window is on screen).
- While writing Windows to USB, the system keeps at most ~48 MB of unwritten data for that drive in memory: “Stop” takes effect at once, progress is honest and the final flush is short. After stopping, the window can be closed right away. The speed hint has a close button; the drive picker shows the USB mode (USB 2.0 / 3.x). Open tabs and the active tab are saved every few seconds, so they survive an update or a crash.
- Stopping a write is reliable now: the stop command goes through the program’s own pipe to the administrator script (a stop-flag file stays as a fallback); if the program closes mid-write, writing stops and the drive is unmounted. Closing the window while writing asks first. Clearer speed hint with the expected total time.
- “Stop” really stops writing now (the administrator script watches a stop flag and cleans up); the log replaces the chart instead of crowding the window; the writing page scrolls; the USB port hint appears only when it matters (honest explanation when the drive itself is the bottleneck).
- Writing progress: live write-speed chart (smooth line, average, current point), tiles for written / average / peak / USB connection (with a hint when a USB 3 drive sits in a USB 2 port), the file being written right now, and a “Log” console with every stage and file. Faster writing: larger FAT32 clusters, rsync --inplace, 16 MB blocks for dd.
- Fixed a crash (SIGSEGV) while writing to USB: progress from background threads now reaches windows only through the main thread. The same fix for checksums, phone photo import, Bluetooth sending and mounting drives.
- For modified Windows builds the setup options are off by default (authors usually patch setup themselves); the window explains that one drive boots both UEFI (GPT disk) and Legacy/CSM (MBR disk).
- “Write to USB” window: the drive is chosen by clicking its card at the top (a menu of drives; the list refreshes by itself when a drive is plugged in); long texts wrap instead of being cut; “Trial run” menu with clear sections (the drive / the image before writing). New Windows 11 ISOs (__chunk_data, bootmgfw.efi in the root) are recognized as original.
- Windows image card: “Verify with Microsoft’s checksum” (the SHA-256 from Microsoft’s download page is taken from the clipboard); a matching checksum is remembered and marks the image as original. Unknown non-program files in the root no longer mark an image as modified. After testing a USB drive in QEMU, its partitions are mounted again.
- “Run to test” for USB drives in the sidebar and on “This computer”: boots the drive in QEMU (UEFI or BIOS), read-only.
- “Run to test” in the menu of ISO/IMG images: boots the image in QEMU (UEFI or BIOS) before writing, read-only, with an empty temporary 64 GB disk for a trial install. Notes in Windows setup options: no update guarantee on unsupported PCs; local-account warning for 25H2+.
- Protection: the USB drive that holds the image itself can’t be chosen for writing (it would erase the image).
- Windows 10/11 setup options when writing to USB: remove TPM 2.0 / Secure Boot / 4 GB RAM requirements, no Microsoft account or internet, local user (password set at first sign-in), skip privacy questions, regional settings from this computer, no automatic BitLocker. Written to the drive as autounattend.xml; unavailable when a build already has its own.
- Windows builds by other authors are written like originals: own boot loaders kept (bootmgr or grub4dos via GRUB for BIOS); a large install.esd is converted and split; other files over 4 GB switch the drive to NTFS with a small FAT partition and GRUB for UEFI.
- Image recognition when writing to USB: system, version, editions, bitness, language with a colored badge. Windows: original Microsoft image vs modified build, with the reasons. Linux: Ubuntu, Mint, Fedora, Debian, Arch, Manjaro and ~40 more. macOS: .dmg images are unpacked (dmg2img) and written; raw macOS images are written as is. Images are read directly (ISO 9660 / UDF / WIM), no mounting or password.
- “Write to USB” redesigned: image → drive diagram with a filling track, stage strip, large percent, elapsed/remaining time and speed (based on what really reached the drive, not the memory cache). New “Test in a virtual machine” button starts the drive in QEMU as a UEFI or BIOS computer, read-only.
- In-app update now installs the system packages a new version needs (wimtools, grub-pc-bin…) through the usual password window — no terminal. The “Write to USB” window has an “Install missing packages” button.
- Icon and gallery views: long names wrap neatly and are shortened in the middle of the last line, so the end of the name and the extension stay visible; lines are no longer cut off.
- Tooltip of a folder you cannot open says “No access” instead of a dash.
- Batch rename: “Before → After” table with a status column (duplicates, taken names, invalid names), optional auto-numbering of duplicates, “changed only” filter; Ctrl+Z undoes the whole batch at once.
- Trash page: where each file was deleted from and when, search, Restore, Restore to…, Delete permanently, optional auto-cleaning of items older than 30 days; trash folders of other drives included.
- Disk images: ISO/IMG mount as a disk by double click or from the menu (also in the “⋯” quick menu); an already attached image is reused; read-only disks no longer show a red “100% used” bar; unmount with ⏏.
- Read-only places (disk images, CDs, read-only shares): cut, rename, trash, delete, new folder and paste are disabled or hidden in menus and shortcuts; dragging files out copies instead of moving; the Properties window shows the name but does not allow renaming.
- Send via Bluetooth: our own window (BlueZ OBEX) — choose a paired device, see progress, accept on the phone; clear messages when Bluetooth is off, there is no adapter or bluez-obexd is missing. The system bluetooth-sendto is only a fallback.
- Properties: in read-only places only “Close” remains; the useless “files: 1, folders: 0” row is hidden for single files; size shows correctly (“99,5 KB” instead of “99 5 KB”).
- Encrypted partitions: LUKS and BitLocker open with a password (the password is passed via stdin and never stored), locked again on unmount.
- Hover buttons on icons and gallery tiles: favorite, send, and “⋯” — a compact quick menu (cut, copy, rename, send, trash as an icon row; open, open with, favorites, note, copy path, properties; “All actions…” for the full menu). Can be turned off in Settings → Behavior.

- Write ISO/IMG to a USB drive: only removable USB disks, an erase warning, one administrator password prompt, SHA-256 verification after writing. Two methods, chosen automatically: “as is” (dd) for Linux/hybrid ISO and IMG, and “Windows”: FAT32 partition, file copy, install.wim over 4 GB split into .swm, UEFI loader for Windows 7, GRUB for BIOS boot.
- Checksums: SHA-256/SHA-1/MD5/SHA-512 of a file with comparison to a pasted checksum (auto-detects the algorithm, picks up SHA256SUMS or file.sha256 next to it); verify all files against a SHA256SUMS list.
- Import photos and videos from a phone (DCIM) into Pictures/YYYY-MM by date taken: only new files, optional deletion from the phone of fully copied files only.

### 🇷🇺
- Исправлено зависание до полуминуты при открытии папок, когда облачный диск (rclone) или NAS отвечает медленно: свободное место и эскизы на таких дисках теперь читаются, не задерживая окно.
- Смена темы быстрее: стиль Qt ставится один раз, окна не перерисовываются на полпути, цветовая схема меняется, только если отличается. Медленные смены темы и открытия папок пишутся в журнал для диагностики.
- Переключение светлой и тёмной темы больше не подвисает: перекрашенные значки папок кэшируются по имени значка (раньше кэш не срабатывал, и все папки перекрашивались заново).
- Быстрее запуск: восстановленные вкладки читают свои папки только при первом показе, а активная — когда окно уже на экране (сетевые папки, например NAS, больше не задерживают окно). Быстрее переключение темы (легче перекраска папок). Время запуска пишется в журнал.
- Восстановленные вкладки видны сразу после запуска (полоса вкладок раскладывается заново, когда окно уже на экране).
- При записи Windows на флешку система держит в памяти не больше ~48 МБ недописанных данных для неё: «Остановить» срабатывает сразу, ход записи честный, а завершение короткое. После остановки окно можно сразу закрыть. У подсказки о скорости есть крестик; в выборе флешки виден режим USB (2.0 / 3.x). Открытые вкладки и активная вкладка сохраняются каждые несколько секунд — переживают обновление и сбой.
- Остановка записи стала надёжной: команда идёт по собственному каналу программы к скрипту администратора (файл-флажок остался запасным способом); если программа закрылась посреди записи, запись останавливается и флешка отключается. Закрыть окно во время записи можно только через вопрос. Понятнее подсказка о скорости — с ожидаемым временем записи.
- «Остановить» теперь действительно останавливает запись (скрипт администратора следит за флажком остановки и всё за собой убирает); журнал открывается на месте графика и не теснит окно; страница записи прокручивается; подсказка про порт USB — только когда она по делу (честное объяснение, если медленная сама флешка).
- Ход записи: живой график скорости (плавная линия, средняя, точка «сейчас»), плитки «Записано / Средняя / Пик / Подключение» (с подсказкой, если флешка стоит в порту USB 2), файл, который пишется прямо сейчас, и консоль «Журнал» со всеми этапами и файлами. Запись быстрее: крупнее кластер FAT32, rsync --inplace, блоки 16 МБ для dd.
- Исправлено падение программы (SIGSEGV) при записи флешки: ход работы из фоновых потоков теперь попадает в окна только через главный поток. То же исправление — для контрольных сумм, импорта фото с телефона, отправки по Bluetooth и подключения дисков.
- Для сборок Windows настройки установки по умолчанию выключены (авторы обычно сами настраивают установку); окно поясняет, что одна флешка загружается и через UEFI (диск GPT), и в Legacy/CSM (диск MBR).
- Окно «Записать на флешку»: флешка выбирается нажатием на её карточку вверху (меню флешек; список обновляется сам, когда флешку вставили); длинные тексты переносятся, а не обрезаются; меню «Пробный запуск» с понятными разделами (флешку / образ до записи). Новые образы Windows 11 (__chunk_data, bootmgfw.efi в корне) определяются как оригинальные.
- Карточка образа Windows: «Сверить с контрольной суммой Microsoft» (SHA-256 со страницы загрузки Microsoft берётся из буфера обмена); совпавшая сумма запоминается и отмечает образ как оригинальный. Непривычные файлы в корне, которые не являются программами, больше не делают образ «изменённой сборкой». После проверки флешки в QEMU её разделы подключаются снова.
- «Запустить для проверки» для флешек в боковой панели и на странице «Этот компьютер»: флешка загружается в QEMU (UEFI или BIOS), только для чтения.
- «Запустить для проверки» в меню образов ISO/IMG: образ загружается в QEMU (UEFI или BIOS) ещё до записи, только для чтения, с пустым временным диском на 64 ГБ для пробной установки. Пояснения в настройках установки Windows: нет гарантии обновлений на неподдерживаемых компьютерах; предупреждение об учётной записи для 25H2 и новее.
- Защита: флешку, на которой лежит сам образ, нельзя выбрать для записи — иначе образ сотрётся.
- Настройки установки Windows 10/11 при записи на флешку: убрать требования TPM 2.0, Secure Boot и 4 ГБ памяти, без учётной записи Microsoft и интернета, локальный пользователь (пароль — при первом входе), без вопросов о конфиденциальности, язык и часовой пояс с этого компьютера, без автоматического BitLocker. Записываются файлом autounattend.xml; недоступны, если у сборки уже есть свой.
- Сборки Windows от авторов записываются как оригиналы: их загрузчики сохраняются (bootmgr или grub4dos через GRUB для BIOS); большой install.esd переводится и делится; если есть другие файлы больше 4 ГБ, флешка размечается в NTFS с маленьким разделом FAT и GRUB для UEFI.
- Распознавание образа при записи на флешку: система, версия, редакции, разрядность, язык и цветной значок. Windows: оригинальный образ Microsoft или изменённая сборка — с объяснением почему. Linux: Ubuntu, Mint, Fedora, Debian, Arch, Manjaro и ещё около 40. macOS: образы .dmg распаковываются (dmg2img) и записываются, «сырые» образы macOS пишутся как есть. Образ читается напрямую (ISO 9660 / UDF / WIM), без монтирования и пароля.
- «Записать на флешку» переделано: схема образ → флешка с заполняющейся дорожкой, полоса этапов, крупные проценты, прошедшее и оставшееся время, скорость (по тому, что реально дошло до флешки, а не по кэшу памяти). Новая кнопка «Проверить в виртуальной машине» запускает флешку в QEMU как компьютер с UEFI или BIOS, только для чтения.
- Обновление из программы теперь само ставит системные пакеты, нужные новой версии (wimtools, grub-pc-bin…), через обычное окно пароля — без терминала. В окне «Записать на флешку» есть кнопка «Установить недостающие пакеты».
- Виды «Значки» и «Галерея»: длинные имена аккуратно переносятся, а в последней строке сокращаются посередине — видны конец имени и расширение; строки больше не обрезаются.
- Подсказка у папки без доступа пишет «Нет доступа» вместо прочерка.
- Массовое переименование: таблица «Было → Станет» со столбцом «Состояние» (повторы, занятые и недопустимые имена), автонумерация совпадений, фильтр «Только изменяемые»; Ctrl+Z отменяет весь пакет разом.
- Корзина: откуда и когда удалён каждый файл, поиск, «Восстановить», «Восстановить в…», «Удалить навсегда», автоочистка старше 30 дней; показываются и корзины других дисков.
- Образы дисков: ISO и IMG подключаются как диск двойным щелчком или из меню (и из короткого меню «⋯»); уже подключённый образ не подключается второй раз; у дисков только для чтения больше нет красной полосы «занято 100 %»; отключаются кнопкой ⏏.
- Места «только чтение» (образы, CD, общие папки без записи): вырезать, переименовать, в корзину, удалить, новая папка и вставить выключены или скрыты в меню и на клавишах; перетаскивание оттуда копирует, а не переносит; в «Свойствах» имя видно, но переименовать нельзя.
- «Отправить по Bluetooth»: своё окно (BlueZ OBEX) — выбор сопряжённого устройства, ход передачи, подтверждение на телефоне; понятные сообщения, если Bluetooth выключен, нет адаптера или не установлен bluez-obexd. Системная bluetooth-sendto — только запасной вариант.
- «Свойства»: в местах «только чтение» остаётся одна кнопка «Закрыть»; у одного файла скрыта бесполезная строка «файлов: 1, папок: 0»; размер показывается правильно («99,5 КБ», а не «99 5 КБ»).
- Зашифрованные разделы: LUKS и BitLocker открываются паролем (пароль передаётся через стандартный ввод и не сохраняется), при отключении запираются.
- Кнопки при наведении на значках и плитках галереи: в избранное, отправить и «⋯» — короткое меню (ряд значков: вырезать, копировать, переименовать, отправить, в корзину; дальше открыть, открыть с помощью, избранное, заметка, копировать путь, свойства; «Все действия…» — полное меню). Отключаются в Настройки → «Поведение».

- Запись ISO/IMG на флешку: только съёмные USB-диски, предупреждение о стирании, один запрос пароля администратора, проверка SHA-256 после записи. Два способа, выбираются сами: «как есть» (dd) для Linux/гибридных ISO и IMG и «Windows»: раздел FAT32, копирование файлов, деление install.wim больше 4 ГБ на части .swm, загрузчик UEFI для Windows 7, GRUB для загрузки с BIOS.
- Контрольные суммы: SHA-256/SHA-1/MD5/SHA-512 файла и сравнение со вставленной суммой (алгоритм определяется сам, подхватывается SHA256SUMS или файл.sha256 рядом); проверка всех файлов по списку SHA256SUMS.
- Импорт фото и видео с телефона (DCIM) в «Изображения/ГГГГ-ММ» по дате съёмки: только новые, по желанию — удаление с телефона только полностью скопированного.

## 1.4.1
### 🇬🇧 Fixes
- Settings → Appearance: theme cards could collapse into an empty strip.
- Dark theme: radio buttons (for example in “Process photos”) were almost invisible.
- Files and folders get their own icons even when the system has no icon theme.
- About window: feature tiles wrap their text instead of cutting it off.
- Built-in terminal: Cyrillic folder names display correctly even if the system language locale is not generated.
- Process photos: a hint when the photos are already compressed and nothing would be saved.

### 🇷🇺 Исправления
- Настройки → «Оформление»: карточки тем могли схлопнуться в пустую полоску.
- Тёмная тема: переключатели-кружки (например, в «Обработать фото») были почти не видны.
- У файлов и папок есть значки, даже если в системе не установлена тема значков.
- Окно «О программе»: подписи плиток переносятся, а не обрезаются.
- Встроенный терминал: русские имена папок отображаются правильно, даже если локаль языка не сгенерирована.
- Обработка фото: подсказка, если снимки уже сжаты и место не освободится.

## 1.4.0
**Prism Files** — a modern file manager for Ubuntu 24.04+ and Linux Mint 22+ · современный файловый менеджер для Ubuntu 24.04+ и Linux Mint 22+.

![Prism Files](https://raw.githubusercontent.com/VanSerhii/prism-files/main/docs/screenshots/light.png)

### 🇬🇧 What's new in 1.4
- **Tab sessions** — save open tabs under a name and reopen them in one click (Ctrl+Shift+S).
- **Photo processing** — resize, compress, convert, strip location data and rename many photos at once, with a before/after preview and a space-saving estimate.
- **File notes** — a short note on any file or folder, shown in tooltips and the preview pane, found by search (Ctrl+Shift+M).
- **Custom keyboard shortcuts** — Settings → Keyboard: search, reassign, reset.
- **Paste a clipboard image into a folder** — Ctrl+V saves a screenshot as PNG; copied text is saved as .txt.
- Sidebar settings, Recent and Favorites in the same tab (from 1.3.1); fixed file details not appearing in the preview pane.

### 🇷🇺 Что нового в 1.4
- **Сессии вкладок** — сохраните открытые вкладки под именем и открывайте одним щелчком (Ctrl+Shift+S).
- **Обработка фото** — уменьшить, сжать, сменить формат, убрать место съёмки и переименовать много снимков сразу; видно «было/станет» и сколько места освободится.
- **Заметки к файлам** — короткий текст к файлу или папке, виден в подсказке и предпросмотре, находится поиском (Ctrl+Shift+M).
- **Свои сочетания клавиш** — Настройки → «Клавиши»: поиск, переназначение, сброс.
- **Картинка из буфера — в папку** — Ctrl+V сохраняет снимок экрана как PNG, скопированный текст — как .txt.
- Настройка боковой панели, «Недавние» и «Избранное» в той же вкладке (из 1.3.1); исправлено: в панели предпросмотра не показывались сведения о файле.

**Install / Установка:** `prism-files_*_all.deb` — double click / двойной щелчок; or / или `./install.sh` from the archive / из архива.

## 1.3.1
### 🇬🇧 What's new
- **Sidebar settings** (Settings → Sidebar): choose which quick access items to show and in what order, add your own folders, hide sections you don't need, restore the default set in one click.
- “Recent” and “Favorites” now open in the same tab, like in Files (Nautilus); “Back” returns to the previous folder. The sidebar highlights the right item.
- Clear empty states for Favorites, Recent and tags.

### 🇷🇺 Что нового
- **Настройка боковой панели** (Настройки → «Боковая панель»): какие пункты быстрого доступа показывать и в каком порядке, свои папки, скрытие ненужных разделов, возврат стандартного набора одной кнопкой.
- «Недавние» и «Избранное» открываются в той же вкладке, как в «Файлах» (Nautilus); «Назад» возвращает к прежней папке. В боковой панели подсвечивается нужный пункт.
- Понятный вид пустых «Избранного», «Недавних» и меток.

## 1.3.0
**Prism Files** — a modern file manager for Ubuntu 24.04+ and Linux Mint 22+ · современный файловый менеджер для Ubuntu 24.04+ и Linux Mint 22+.

![Prism Files](https://raw.githubusercontent.com/VanSerhii/prism-files/main/docs/screenshots/light.png)

### 🇬🇧 What's new in 1.3
- **Favorites and recent files** at the top of the sidebar; star any file or folder.
- **Phones in the sidebar** — Android by cable, iPhone, and phones from KDE Connect / GSConnect open like folders.
- **Media player** in the preview pane and quick look (installs on first use, about 60 MB).
- **Compare two files** — texts side by side with differences highlighted, images next to each other.
- **Custom actions** — your own commands in the context menu, with ready examples.
- **Settings transfer** — save everything to one file and open it on another computer.
- The **Operations** button is always on the toolbar; Google Drive connects without freezing the window.

### 🇷🇺 Что нового в 1.3
- **Избранное и недавние файлы** вверху боковой панели; звёздочка на любом файле или папке.
- **Телефоны в боковой панели** — Android по кабелю, iPhone и телефоны из KDE Connect / GSConnect открываются как папки.
- **Проигрыватель** в панели предпросмотра и быстром просмотре (ставится при первом использовании, около 60 МБ).
- **Сравнение двух файлов** — тексты бок о бок с подсветкой отличий, картинки рядом.
- **Свои действия** — свои команды в контекстном меню, есть готовые примеры.
- **Перенос настроек** — всё в один файл, чтобы открыть на другом компьютере.
- Кнопка **«Операции»** всегда на панели; Google Диск подключается без зависания окна.

**Install / Установка:** `prism-files_*_all.deb` — double click / двойной щелчок; or / или `./install.sh` from the archive / из архива.

## 1.2.0
**Prism Files** — a modern file manager for Ubuntu 24.04+ and Linux Mint 22+ · современный файловый менеджер для Ubuntu 24.04+ и Linux Mint 22+.

![Prism Files](https://raw.githubusercontent.com/VanSerhii/prism-files/main/docs/screenshots/dark.png)

### 🇬🇧 What's new in 1.2
- **Archives as folders** — double-click a ZIP, 7z, RAR, TAR or ISO to browse it without extracting.
- **Image actions** — rotate, shrink, convert to JPG/PNG/WebP, remove location and camera data, for many photos at once.
- **Send** — by e-mail, to Telegram, to your phone (KDE Connect / GSConnect) or via Bluetooth.
- **Built-in terminal (F4)** at the bottom of the window, following the current folder.
- **Office documents in quick look** — Word, Excel and PowerPoint page by page (with LibreOffice).
- **Vaults** — password-protected encrypted folders (gocryptfs) that lock themselves when the app closes.

### 🇷🇺 Что нового в 1.2
- **Архивы как папки** — двойной щелчок по ZIP, 7z, RAR, TAR или ISO открывает его без распаковки.
- **Действия с картинками** — повернуть, уменьшить, сохранить как JPG/PNG/WebP, убрать место съёмки и данные камеры — сразу для многих фото.
- **Отправить** — по почте, в Telegram, на телефон (KDE Connect / GSConnect) или по Bluetooth.
- **Встроенный терминал (F4)** внизу окна, сам переходит в текущую папку.
- **Документы Office в быстром просмотре** — Word, Excel и PowerPoint по страницам (с LibreOffice).
- **Сейфы** — зашифрованные папки с паролем (gocryptfs), запираются сами при закрытии программы.

**Install / Установка:** `prism-files_*_all.deb` — double click / двойной щелчок; or / или `./install.sh` from the archive / из архива.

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
