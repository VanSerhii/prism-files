# История изменений / Changelog

## Готовится / Unreleased
<!-- Накопительные изменения следующей версии. При выпуске заголовок меняется на номер версии. -->

## 1.6.0
### 🇬🇧
- “What's new” after updating shows version 1.6 (it still showed 1.5).
- Multiboot: memtest86+ version 8 (Ubuntu 26.04) is now found — it installs a single file /boot/mt86+x64 instead of separate files for UEFI and BIOS, and the program did not see it.
- Multiboot: new “Check stick” button. It shows whether everything needed for booting is in place — the boot menu, the UEFI and BIOS loaders, the Windows and WinPE boot files, the memory test — and lists unfinished files left by an interrupted write. “Repair” deletes damaged and unfinished files and the program writes them again right away; the images on the stick are not touched. Nothing is changed until you click “Repair”.
- USB writing safety: after the administrator password is entered, the program checks again that /dev/… is the same stick chosen in the window (a whole USB disk with the same size and serial number, none of its partitions mounted at a system folder). If the stick was removed or swapped while the password was being asked, nothing is written. This applies to the multiboot stick, the Windows writer and normal image writing.
- Multiboot: the stick size is checked before anything is erased; if a partition of the stick cannot be unmounted, nothing is erased; preparation is refused if an image waiting to be added lies on the same stick (disks under LVM, RAID and encrypted partitions are all taken into account); a clear message is shown when the chosen disk holds your home folder.
- Multiboot: file lists stored on the stick (win.json, sstr.json) are no longer trusted — only plain paths inside the stick's partition are removed, so a tampered list cannot delete files elsewhere.
- Multiboot: image names, titles and kernel parameters taken from an image are escaped or filtered before they go into the GRUB menu, so a name with $ or an unusual menu inside an image cannot break the boot menu; Windows entries check the paths of boot files inside the image. Menus on existing sticks are rebuilt automatically.
- Multiboot: with several prepared sticks plugged in, the boot menu now uses the images of the stick it was started from (for sticks prepared from this version on).
- Boot helper prismloop checks the exFAT boot sector and cluster numbers and ignores a damaged file system instead of reading at wrong offsets.
- Multiboot, adding images: if the stick already has an image with the same name (exFAT ignores letter case), the program asks whether to replace or skip it instead of overwriting silently; of several images with the same name in one batch only the first is added; a copy is checked for its full size before it takes the image's place.
- Multiboot: a copy error no longer leaves the window stuck — the error message was not shown because of a mistake in the code. Unfinished boot files are removed if writing fails, and state files are written whole or not at all.
- Multiboot: a Linux image is listed as supported only if its kernel and initrd are really there and not empty; for Fedora the initrd is found by its actual name. Such images are no longer shown as ready while the boot menu skips them.
- Multiboot: the UEFI menu loader and its GRUB modules are replaced together; until both new parts are in place the old ones are kept, and on an error they are put back, so the stick is not left with a loader and modules of different versions.
- Multiboot: menu files are written to the stick in full before they replace the old ones, together with the helper files of Windows entries (old ones are removed only after the new menu is in place), and the "menu is ready" mark comes last; if power is lost, the stick keeps a working menu and rebuilds it the next time it is plugged in.
- Multiboot, automatic menu update: if updating the boot partition fails, the stick is not marked as up to date, so the next time it is plugged in the update is repeated; errors of the automatic update are now written to the log instead of being ignored.
- New automatic tests for these checks.
- Automatic checks on GitHub: the window screenshot step no longer hangs for hours when a window asks a question (for example to install missing packages) — such windows close by themselves, and the step and the whole check have time limits.
- Project page: new README with a banner, real screenshots of the program in light and dark themes (the main screenshot follows the GitHub theme) and a description of all features. The screenshot script also shows the USB writing window.
- New settings window: sections with colour icons, a search across all settings (only matching sections and rows stay), larger text, and a summary at the top of each section with real data of this computer — thumbnail cache size, system and graphics session, Qt version, number of changed shortcuts and assigned programs.
- Help: the bootable USB section describes WinPE Sergei Strelec, the memory test, the screen mode for Windows and the hidden text menu; the appearance section describes the new settings window.
- Log: entries from background tasks (multiboot stick, clouds, copying) are written to the program log from any thread, with time; a full log is renamed to prism-files.log.1 instead of being deleted, so the last entries before a restart are kept.
- Code check: unused imports and an extra disk query removed; the Google key file is created readable only by you from the start.
- Legal: the Windows-image icon no longer resembles the Windows logo; the source code of the bundled wimboot loader (GPL-2.0) is published with every release; THIRD_PARTY.md lists all external programs, trademarks, and explains that the program does not include or distribute operating system images or WinPE builds.
- Multiboot stick: a “Memory test (memtest86+)” item in the boot menu, UEFI and BIOS. Memtest86+ is taken from the system package `memtest86+` (installed together with the other tools if missing).
- Multiboot stick, UEFI: a boot menu item “Screen mode for Windows” switches between keeping the menu's screen mode when Windows setup or WinPE starts (now the default: on some laptops, e.g. Lenovo IdeaPad, the switch to text mode set a low resolution, and Windows looked too large and did not fit on the screen) and the previous standard mode; the choice is remembered on the stick.
- Text preview and quick view show files in old encodings correctly (Windows-1251, KOI8-R, CP866 and Western/Central European code pages, UTF-16) instead of question marks — for example Readme files on WinPE sticks. File comparison detects the encoding too.
- Multiboot stick: WinPE Sergei Strelec images are recognized and get their own boot menu item (UEFI and BIOS). The window copies Strelec's boot files to the boot partition (\SSTR with all its WinPE versions, and its own Windows boot manager with its BCD in \EFI\sstr, so it does not interfere with Windows setup) and adds the Prism Files starter to each .wim: at startup it attaches the Strelec ISO from the stick, and Strelec finds its programs in it. The ISO itself is not modified. 64-bit versions start in UEFI, 32-bit ones only in BIOS. Newly prepared sticks of 16 GB and more get a 3 GB boot partition (Windows setup and Strelec fit together).
- For developers: the multiboot code is split from one 2400-line file into the `prismfiles/multiboot/` package (`analyzer`, `grub`, `menu`, `windows`, `linux`, `usb`, `dialog`, `common`); the behaviour and the generated boot menu are unchanged.
- AppImage files start with a double click. The first time the program asks for permission to run the file (it is a program from the internet); without libfuse2 (Ubuntu 22.04+) the AppImage is started without FUSE; if an Electron program closes at once because of the sandbox restriction in Ubuntu 24.04+, the program explains this and offers to start it without the sandbox; if a library is missing (for example libOpenGL.so.0 for Kdenlive), the program finds the package that provides it and offers to install it. The context menu can add an AppImage to the applications menu (with its icon and name) and remove it from there.
- Updating from inside the program failed with “curl: 0; wget: 0”: the small checksum file was rejected as an empty download. Fixed; release checksum files are also padded so that older versions can update themselves.
- Multiboot stick: change storage for Ubuntu and Linux Mint. The “Save changes…” button creates a storage file (2–16 GB, ext4) on the stick, and the boot menu gets an item “… — with saved changes” that keeps files, settings and installed programs between starts. The initrd helper attaches the file from the exFAT partition for writing.
- Multiboot stick: the UEFI boot menu loader is built from GRUB 2.06 (official Ubuntu 22.04 packages, downloaded once and checked by SHA-256): in GRUB 2.12 and newer the graphical menu stays invisible on some laptops (e.g. Lenovo IdeaPad). The boot menu got its own look — background, Cyrillic fonts, highlighted item, key hints and a countdown — without the “GNU GRUB” title and without text at startup (an empty line is printed before graphics start — without it some laptops keep the screen dark). The text menu stays as a hidden fallback: hold Esc while the stick starts.
- Multiboot stick: in UEFI mode the text boot menu fills the whole screen (the largest text mode of the firmware is selected).
- Multiboot stick: the “Other images” item of the boot menu was shown as an empty line (a quoting error in the boot menu script); the menu on existing sticks is rebuilt automatically after the program is updated.
- Multiboot stick, Windows: the boot partition now gets the whole \boot and \efi folders from the ISO (fonts, boot graphics, language files), like a regular Windows setup stick; without them Windows setup showed a striped screen in UEFI mode on some computers. Old files are removed when the Windows image changes.
- Multiboot stick: if the graphical boot menu is not visible on a computer (UEFI or BIOS), press Esc in the first 2 seconds — a text menu with Latin titles opens; the choice is remembered on the stick, and the “Graphical menu” item switches back.
- Multiboot stick: in UEFI mode the boot menu uses the screen's native resolution — the first of the common resolutions (1920×1080 … 1024×768) that the firmware offers. In BIOS mode it uses 1024×768, which every screen shows.
- Multiboot stick, UEFI: the boot menu uses only the firmware graphics driver (efi_gop). The extra video drivers it used to load reprogrammed the graphics card, so Windows setup started from the menu showed a striped screen.
- Multiboot stick, UEFI: the menu loader is plain GRUB built from the system modules instead of Ubuntu's signed shim + GRUB pair, which could not hand over to the Windows boot manager (striped or black screen). Existing sticks are switched over automatically the next time the multiboot window is opened.
- Multiboot stick: Windows is added only from original 64-bit Microsoft images. Custom builds, hybrid and 32-bit images are recognized (extra boot loaders, no setup, oversized boot environment), are not copied to the stick and are offered for the regular write to a separate stick; the window and help explain this.
- Multiboot stick: Windows setup in UEFI mode no longer shows a striped screen (the boot menu's graphics mode is switched back before Windows starts).
- Multiboot stick: the test run is unavailable while Windows boot files are being written to the stick (it used to freeze the window).
- Multiboot stick, Windows: the boot partition now holds a regular Windows boot set (boot manager, BCD, boot.wim with the Prism Files starter added via wimlib), and Windows setup starts with its own boot manager in both UEFI and BIOS mode; the previous way stays as a fallback. Requires the wimtools package.
- Multiboot stick: Ubuntu no longer waits for Enter on an invisible screen when shutting down; the stick list updates when a stick is plugged in or removed.
- Multiboot stick: the boot partition is unmounted after Windows files are updated, and the test run flushes pending writes first, so the firmware does not see a half-written partition.
- Multiboot stick, Windows in UEFI mode: the Windows boot manager is taken from the ISO itself, not the “_EX” variant from boot.wim that left a black screen.
- Privacy: the cache folder with logs is readable only by you; cloud connection logs keep only errors (no file names) and are deleted on disconnect, old ones are removed.
- Multiboot stick: Ubuntu boots in UEFI and BIOS even when the ISO is stored in several pieces on the stick, and new images are copied in one piece; Windows in UEFI mode now finds its boot files (the loader was given the image partition instead of the boot partition). The test run saves the boot log to ~/.cache/prism-files/vm-serial.log.
- “Refresh” in the context menu of an empty folder area.
- Multiboot stick: the Windows 8.1/10/11 installer starts from the ISO in BIOS mode (checked); the Ubuntu helper now reads the image path correctly.
- Drive cards and the sidebar show how a USB drive is connected right now (USB 2.0 / USB 3.0…), with a hint when a fast stick sits in a slow port.
- Fixed: the program could crash at the end of preparing or copying to a multiboot stick (a background task was released before it had fully finished). The sidebar no longer freezes while images are being copied to the stick.
- Multiboot stick window: a note that the stick works with Secure Boot turned off, and a “Write to a separate stick…” button that opens the regular Windows write (boots with Secure Boot on).
- Multiboot stick: Ubuntu, Mint and other casper-based systems now boot from the exFAT partition (a small helper attaches the ISO in the initrd); Windows in UEFI mode boots via the FAT boot partition, which is now made larger when the stick is prepared; a clear message while the Windows installer loads.
- Multiboot stick: the menu updates itself when ISO files are copied into the iso folder by any means (also before “Safely remove”), and an optional “Other images” item finds images at boot. Both are checkboxes stored on the stick. New help section “Bootable USB sticks” with infographics; a Help button in the write and multiboot windows.
- The USB write and multiboot windows are now separate windows: you can keep using the file manager while a stick is being written. When closing the program during a write, copying or file operations, it asks first and stops them safely.
- The .deb package now includes the app description for the Software Center (description, screenshots, version history). The experimental Flatpak build was removed: Prism Files is distributed as a .deb and on GitHub.
- **Multiboot USB stick** — several systems on one stick with a boot menu (UEFI and BIOS). Images are stored as ordinary files: add and remove them any time without erasing the rest. Recognises Ubuntu, Mint, Debian, Fedora, Arch, openSUSE and derivatives. Windows 8.1/10/11 installers work too, also straight from the ISO without unpacking: two menu items — regular setup and without TPM check and Microsoft account.
- Preview panel: PDF and Office document pages with ◀ ▶; media details (duration, resolution, codecs); archives — file count, uncompressed size, thumbnails of images inside, file list. Player: click-to-seek, −10/+10 s buttons, ← → arrows, playback speed.
- Ready-made actions in the “Actions” menu: compress video to 720p/1080p, convert to MP4, extract audio to MP3, make a GIF, rotate; MP3/OGG/FLAC; documents to PDF; images into one PDF; merge, split, compress PDFs, PDF to PNG. Background progress window, results next to the originals, missing programs installed on request.

### 🇷🇺
- «Что нового» после обновления показывает версию 1.6 (показывал 1.5).
- Мультизагрузка: теперь находится memtest86+ версии 8 (Ubuntu 26.04) — он ставит один файл /boot/mt86+x64 вместо отдельных для UEFI и BIOS, и программа его не видела.
- Мультизагрузка: новая кнопка «Проверить флешку». Показывает, всё ли на месте для загрузки — меню, загрузчики UEFI и BIOS, загрузочные файлы Windows и WinPE, проверка памяти, — и находит недописанные файлы от прерванной записи. «Исправить» удаляет повреждённые и недописанные файлы, и программа сразу записывает их заново; образы на флешке не трогаются. Пока не нажата «Исправить», ничего не меняется.
- Безопасность записи на флешку: после ввода пароля администратора программа ещё раз проверяет, что /dev/… — та же флешка, что выбрана в окне (целый USB-диск того же размера и с тем же серийным номером, ни один его раздел не подключён к системной папке). Если флешку вынули или подменили, пока спрашивался пароль, ничего не записывается. Это касается мультизагрузочной флешки, записи Windows и обычной записи образа.
- Мультизагрузка: размер флешки проверяется до того, как что-то стирается; если раздел флешки не удалось отключить, ничего не стирается; подготовка не начнётся, если образ, который нужно добавить, лежит на этой же флешке (учитываются все диски под LVM, RAID и шифрованными разделами); если на выбранном диске домашняя папка, теперь выводится понятное сообщение.
- Мультизагрузка: спискам файлов на флешке (win.json, sstr.json) больше не доверяем — удаляются только обычные пути внутри раздела флешки, и подменённый список не может удалить файлы в другом месте.
- Мультизагрузка: имена образов, заголовки и параметры ядра из образа экранируются или отбрасываются перед записью в меню GRUB, поэтому имя с $ или необычное меню внутри образа не ломают меню загрузки; для Windows проверяются пути загрузочных файлов внутри образа. Меню на уже подготовленных флешках обновится само.
- Мультизагрузка: если подключено несколько подготовленных флешек, меню загрузки берёт образы с той флешки, с которой запущено (для флешек, подготовленных начиная с этой версии).
- Помощник загрузки prismloop проверяет загрузочный сектор exFAT и номера кластеров и пропускает повреждённую файловую систему, а не читает по неверным смещениям.
- Мультизагрузка, добавление образов: если на флешке уже есть образ с таким же именем (exFAT не различает большие и маленькие буквы), программа спрашивает, заменить его или пропустить, а не перезаписывает молча; из нескольких образов с одним именем в одном добавлении берётся первый; копия проверяется на полный размер, прежде чем занять место образа.
- Мультизагрузка: ошибка при копировании образа больше не оставляет окно «зависшим» — из-за ошибки в коде сообщение о ней не показывалось. Недописанные загрузочные файлы удаляются, если запись не удалась, а файлы состояния записываются целиком или никак.
- Мультизагрузка: образ Linux считается поддерживаемым, только если в нём действительно есть непустые ядро и initrd; у Fedora initrd ищется по настоящему имени. Такие образы больше не показываются как готовые, когда в меню загрузки их нет.
- Мультизагрузка: загрузчик меню UEFI и модули GRUB заменяются вместе; пока обе новые части не встали на место, прежние хранятся рядом и при ошибке возвращаются — флешка не остаётся с загрузчиком и модулями разных версий.
- Мультизагрузка: файлы меню сначала полностью записываются на флешку и только потом заменяют прежние, вместе с файлами пунктов Windows (прежние удаляются только после нового меню), отметка «меню готово» пишется последней; если пропадёт питание, на флешке останется рабочее меню, и оно пересоберётся при следующем подключении.
- Мультизагрузка, автообновление меню: если загрузочный раздел обновить не удалось, флешка не отмечается как обновлённая, и при следующем подключении обновление повторится; ошибки автообновления теперь пишутся в журнал, а не пропадают.
- Новые автоматические проверки для всего этого.
- Автопроверка на GitHub: шаг снимков окон больше не зависает на часы, когда окно задаёт вопрос (например, установить недостающие пакеты), — такие окна закрываются сами, а у шага и всей проверки есть предел времени.
- Страница проекта: новый README с обложкой, настоящими снимками программы в светлой и тёмной теме (главный снимок меняется вместе с темой GitHub) и описанием всех возможностей. Скрипт снимков показывает и окно записи на флешку.
- Новое окно настроек: разделы с цветными значками, поиск по всем настройкам (остаются только подходящие разделы и строки), крупнее текст, а вверху каждого раздела — сводка с настоящими данными этого компьютера: размер кэша миниатюр, система и графический сеанс, версия Qt, сколько сочетаний клавиш изменено и программ назначено.
- Справка: в разделе о загрузочных флешках описаны WinPE Sergei Strelec, проверка памяти, режим экрана для Windows и скрытое текстовое меню; в разделе об оформлении — новое окно настроек.
- Журнал: записи фоновых задач (мультизагрузочная флешка, облака, копирование) пишутся в журнал программы из любого потока и со временем; переполненный журнал переименовывается в prism-files.log.1, а не стирается, поэтому последние записи перед перезапуском сохраняются.
- Проверка кода: убраны неиспользуемые импорты и лишний запрос к диску; файл с ключом Google сразу создаётся доступным только вам.
- Правовая проверка: значок образов Windows больше не похож на логотип Windows; исходный код встроенного загрузчика wimboot (GPL-2.0) выкладывается в каждом выпуске; в THIRD_PARTY.md перечислены все внешние программы и товарные знаки и сказано, что программа не содержит и не распространяет образы систем и сборки WinPE.
- Мультизагрузочная флешка: пункт меню «Проверка оперативной памяти (memtest86+)» — в UEFI и BIOS. Memtest86+ берётся из пакета системы `memtest86+` (если его нет, ставится вместе с остальными инструментами).
- Мультизагрузочная флешка, UEFI: пункт меню «Режим экрана для Windows» переключает между сохранением режима экрана меню при запуске установщика Windows и WinPE (теперь по умолчанию: на части ноутбуков, например Lenovo IdeaPad, переход в текстовый режим ставил низкое разрешение, и Windows выглядела слишком крупно и не помещалась на экран) и прежним стандартным режимом; выбор запоминается на флешке.
- Предпросмотр и быстрый просмотр текста правильно показывают файлы в старых кодировках (Windows-1251, KOI8-R, CP866, западно- и центральноевропейские, UTF-16) вместо знаков вопроса — например, Readme на флешках WinPE. Сравнение файлов тоже определяет кодировку.
- Мультизагрузочная флешка: образы WinPE Sergei Strelec распознаются и получают свой пункт в меню загрузки (UEFI и BIOS). Окно кладёт загрузочные файлы Стрельца на загрузочный раздел (\SSTR со всеми его версиями WinPE и его собственный загрузчик Windows со своим BCD в \EFI\sstr — с установщиком Windows он не пересекается) и добавляет в каждый .wim запуск Prism Files: при старте он подключает ISO Стрельца с флешки, и Стрелец находит в нём свои программы. Сам ISO не меняется. 64-битные версии запускаются в UEFI, 32-битные — только в BIOS. Заново подготовленные флешки от 16 ГБ получают загрузочный раздел 3 ГБ (установщик Windows и Стрелец помещаются вместе).
- Для разработчиков: код мультизагрузочной флешки разделён из одного файла на 2400 строк в пакет `prismfiles/multiboot/` (`analyzer`, `grub`, `menu`, `windows`, `linux`, `usb`, `dialog`, `common`); поведение и собираемое меню загрузки не изменились.
- Файлы AppImage запускаются двойным щелчком. В первый раз программа спрашивает разрешение на запуск файла (это программа из интернета); без libfuse2 (Ubuntu 22.04+) AppImage запускается без FUSE; если программа на Electron сразу закрывается из-за ограничения песочницы в Ubuntu 24.04+, программа объясняет это и предлагает запуск без песочницы; если не хватает библиотеки (например, libOpenGL.so.0 для Kdenlive), программа находит пакет с ней и предлагает установить. В контекстном меню AppImage можно добавить в меню приложений (со своим значком и названием) и убрать оттуда.
- Обновление из программы завершалось ошибкой «curl: 0; wget: 0»: маленький файл с контрольной суммой отбрасывался как пустая загрузка. Исправлено; кроме того, файлы сумм в выпусках дополняются, чтобы старые версии могли обновиться сами.
- Мультизагрузочная флешка: хранилище изменений для Ubuntu и Linux Mint. Кнопка «Сохранение изменений…» создаёт на флешке файл-хранилище (2–16 ГБ, ext4), а в меню загрузки появляется пункт «… — с сохранением изменений»: файлы, настройки и установленные программы сохраняются между запусками. Помощник в initrd подключает файл с раздела exFAT для записи.
- Мультизагрузочная флешка: загрузчик меню для UEFI собирается из GRUB 2.06 (официальные пакеты Ubuntu 22.04, скачиваются один раз и проверяются по SHA-256): в GRUB 2.12 и новее графическое меню на части ноутбуков (например, Lenovo IdeaPad) не видно. У меню загрузки своё оформление — фон, шрифты с кириллицей, подсветка пункта, подсказки по клавишам и отсчёт времени — без надписи «GNU GRUB» и без текста при старте (перед включением графики выводится пустая строка — без неё на части ноутбуков экран остаётся тёмным). Текстовое меню осталось запасным: держите Esc при запуске флешки.
- Мультизагрузочная флешка: в режиме UEFI текстовое меню загрузки занимает весь экран (выбирается самый крупный текстовый режим прошивки).
- Мультизагрузочная флешка: пункт «Другие образы» в меню загрузки показывался пустой строкой (ошибка в кавычках в сценарии меню); меню на готовых флешках пересобирается само после обновления программы.
- Мультизагрузочная флешка, Windows: на загрузочный раздел теперь переносятся папки \boot и \efi из ISO целиком (шрифты, графика загрузки, языковые файлы), как на обычной установочной флешке; без них установщик Windows в UEFI на части компьютеров показывал экран полосами. При смене образа старые файлы удаляются.
- Мультизагрузочная флешка: если на компьютере не видно графического меню загрузки (UEFI или BIOS), нажмите Esc в первые 2 секунды — откроется текстовое меню с надписями латиницей; выбор запоминается на флешке, пункт «Graphical menu» возвращает графическое.
- Мультизагрузочная флешка: в режиме UEFI меню загрузки работает в родном разрешении экрана — первом из распространённых (1920×1080 … 1024×768), которое предлагает прошивка. В режиме BIOS — 1024×768, который понимает любой экран.
- Мультизагрузочная флешка, UEFI: меню загрузки использует только графический драйвер прошивки (efi_gop). Подгружаемые раньше дополнительные видеодрайверы перенастраивали видеокарту, и установщик Windows, запущенный из меню, показывал экран полосами.
- Мультизагрузочная флешка, UEFI: загрузчик меню — обычный GRUB, собранный из модулей системы, вместо подписанной связки shim + GRUB из Ubuntu, которая не могла передать загрузку Windows (полосы или чёрный экран). Уже готовые флешки переводятся сами при следующем открытии окна мультизагрузочной флешки.
- Мультизагрузочная флешка: Windows добавляется только из оригинальных 64-битных образов Microsoft. Сборки, гибридные и 32-битные образы распознаются (чужие загрузчики, нет установщика, слишком большая загрузочная среда), на флешку не копируются и предлагаются для обычной записи на отдельную флешку; об этом сказано в окне и в справке.
- Мультизагрузочная флешка: установщик Windows в режиме UEFI больше не показывает экран полосами (перед запуском Windows графический режим меню выключается).
- Мультизагрузочная флешка: пробный запуск недоступен, пока на флешку записываются загрузочные файлы Windows (раньше окно зависало).
- Мультизагрузочная флешка, Windows: на загрузочном разделе теперь обычный набор загрузки Windows (диспетчер загрузки, BCD, boot.wim с добавленным через wimlib запуском Prism Files), и установщик стартует родным загрузчиком Windows и в UEFI, и в BIOS; прежний способ остался запасным. Нужен пакет wimtools.
- Мультизагрузочная флешка: Ubuntu при выключении больше не ждёт Enter на невидимом экране; список флешек обновляется, когда флешку вставили или вынули.
- Мультизагрузочная флешка: после обновления файлов Windows загрузочный раздел отключается, а пробный запуск сначала дописывает всё на флешку — прошивка не видит недописанный раздел.
- Мультизагрузочная флешка, Windows в режиме UEFI: загрузчик Windows берётся из самого ISO, а не вариант «_EX» из boot.wim, с которым был чёрный экран.
- Конфиденциальность: папка с журналами доступна только вам; журналы подключения облаков хранят только ошибки (без имён файлов) и удаляются при отключении, старые удалены.
- Мультизагрузочная флешка: Ubuntu загружается в UEFI и BIOS, даже если ISO лежит на флешке несколькими кусками, а новые образы копируются одним куском; Windows в режиме UEFI теперь находит свои загрузочные файлы (загрузчику передавался раздел с образами вместо загрузочного). Пробный запуск сохраняет журнал загрузки в ~/.cache/prism-files/vm-serial.log.
- «Обновить» в контекстном меню пустого места папки.
- Мультизагрузочная флешка: установщик Windows 8.1/10/11 запускается прямо из ISO в режиме BIOS (проверено); помощник для Ubuntu теперь правильно читает путь к образу.
- Карточки дисков и боковая панель показывают, как USB-накопитель подключён сейчас (USB 2.0 / USB 3.0…), с подсказкой, если быстрая флешка стоит в медленном разъёме.
- Исправлено: программа могла аварийно закрыться в конце подготовки мультизагрузочной флешки или копирования на неё (фоновая задача отпускалась раньше, чем полностью завершилась). Боковая панель больше не подвисает, пока образы копируются на флешку.
- Окно мультизагрузочной флешки: подсказка, что флешка работает при выключенном Secure Boot, и кнопка «Записать на отдельную флешку…» — обычная запись Windows, которая загружается и с включённым Secure Boot.
- Мультизагрузочная флешка: Ubuntu, Mint и другие системы на casper теперь загружаются с раздела exFAT (маленький помощник подключает ISO при загрузке); Windows в режиме UEFI загружается через загрузочный раздел FAT, который при подготовке флешки теперь делается больше; понятное сообщение, пока загружается установщик Windows.
- Мультизагрузочная флешка: меню обновляется само, если ISO скопированы в папку iso любым способом (в том числе перед «Безопасно извлечь»), и по желанию есть пункт «Другие образы», который ищет образы при загрузке. Обе настройки — галочки, они хранятся на самой флешке. Новый раздел справки «Загрузочные флешки» с инфографикой; кнопка «Справка» в окнах записи и мультизагрузки.
- Окна записи флешки и мультизагрузочной флешки стали самостоятельными: во время записи можно пользоваться файловым менеджером. Если закрыть программу, пока идёт запись, копирование или операции с файлами, она спросит и аккуратно их остановит.
- Пакет .deb теперь содержит описание для «Центра приложений» (описание, снимки экрана, история версий). Экспериментальная сборка Flatpak убрана: Prism Files распространяется пакетом .deb и через GitHub.
- **Мультизагрузочная флешка** — несколько систем на одной флешке с меню при загрузке (UEFI и BIOS). Образы хранятся обычными файлами: добавлять и удалять их можно в любой момент, не стирая остальное. Узнаёт Ubuntu, Mint, Debian, Fedora, Arch, openSUSE и сборки на их основе. Работают и установщики Windows 8.1/10/11 — тоже прямо из ISO, без распаковки: два пункта меню — обычная установка и без проверки TPM и учётной записи Microsoft.
- Панель предпросмотра: страницы PDF и документов Office с кнопками ◀ ▶; сведения о видео и музыке (длительность, разрешение, кодеки); архивы — число файлов, объём без сжатия, миниатюры картинок внутри, список файлов. Плеер: переход щелчком по полосе, кнопки −10/+10 с, стрелки ← →, скорость воспроизведения.
- Готовые действия в меню «Действия»: сжать видео до 720p/1080p, в MP4, звук в MP3, GIF, поворот; MP3/OGG/FLAC; документы в PDF; картинки в один PDF; объединить, разделить, сжать PDF, PDF в PNG. Окно хода в фоне, результат рядом с исходником, недостающие программы ставятся по запросу.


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

![Prism Files](https://raw.githubusercontent.com/VanSerhii/prism-files/main/docs/screenshots/main-light.png)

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

![Prism Files](https://raw.githubusercontent.com/VanSerhii/prism-files/main/docs/screenshots/main-light.png)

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

![Prism Files](https://raw.githubusercontent.com/VanSerhii/prism-files/main/docs/screenshots/dual-dark.png)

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

![Prism Files](https://raw.githubusercontent.com/VanSerhii/prism-files/main/docs/screenshots/main-light.png)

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

![Prism Files](https://raw.githubusercontent.com/VanSerhii/prism-files/main/docs/screenshots/dual-dark.png)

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
