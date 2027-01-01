<p align="center">
  <img src="docs/screenshots/banner.png" alt="Prism Files — файловый менеджер для Ubuntu и Linux Mint" width="100%">
</p>

<p align="center">
  <a href="https://github.com/VanSerhii/prism-files/releases/latest"><img alt="Последний выпуск" src="https://img.shields.io/github/v/release/VanSerhii/prism-files?style=flat-square&label=%D0%B2%D0%B5%D1%80%D1%81%D0%B8%D1%8F&color=3584e4"></a>
  <img alt="Ubuntu 24.04+" src="https://img.shields.io/badge/Ubuntu-24.04%2B-e95420?style=flat-square">
  <img alt="Linux Mint 22+" src="https://img.shields.io/badge/Linux%20Mint-22%2B-87cf3e?style=flat-square">
  <img alt="Qt 6" src="https://img.shields.io/badge/Qt-6-41cd52?style=flat-square">
  <img alt="10 языков" src="https://img.shields.io/badge/%D1%8F%D0%B7%D1%8B%D0%BA%D0%B8-10-9141ac?style=flat-square">
  <a href="LICENSE"><img alt="GPL-3.0" src="https://img.shields.io/badge/%D0%BB%D0%B8%D1%86%D0%B5%D0%BD%D0%B7%D0%B8%D1%8F-GPL--3.0-5e5c64?style=flat-square"></a>
  <a href="https://www.youtube.com/@VanSerhii"><img alt="YouTube" src="https://img.shields.io/badge/YouTube-%40VanSerhii-ff0000?style=flat-square&logo=youtube&logoColor=white"></a>
</p>

<p align="center">
  <b><a href="#установка">Установка</a></b> ·
  <a href="#возможности">Возможности</a> ·
  <a href="#загрузочные-флешки">Загрузочные флешки</a> ·
  <a href="https://github.com/VanSerhii/prism-files/releases">Выпуски</a> ·
  <a href="CHANGELOG.md">Что нового</a> ·
  <a href="https://www.youtube.com/@VanSerhii">YouTube</a> ·
  <a href="#in-english">English</a>
</p>

**Prism Files** — файловый менеджер для Ubuntu 24.04+ и Linux Mint 22+. В нём то, к чему привыкли в Проводнике Windows и в файловом менеджере Deepin: вкладки, адресная строка с переходами, наглядное копирование, метки. Кроме того, программа записывает загрузочные флешки, подключает облака и NAS, открывает архивы как папки. Интерфейс переведён на 10 языков, тема меняется вместе с системой.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/main-dark.png">
  <img alt="Главное окно Prism Files" src="docs/screenshots/main-light.png" width="100%">
</picture>

## Возможности

<table>
<tr>
<td width="33%" valign="top"><b>🗂 Вкладки и две панели</b><br>Вкладки, сессии вкладок, режим двух панелей (F3) со сравнением и синхронизацией.</td>
<td width="33%" valign="top"><b>👁 Просмотр по пробелу</b><br>Фото, видео, музыка, PDF, документы Office, архивы и Markdown — без открытия программ.</td>
<td width="33%" valign="top"><b>🔎 Поиск и метки</b><br>Фильтры по типу, размеру и дате, поиск внутри PDF и Office, цветные метки и заметки к файлам.</td>
</tr>
<tr>
<td valign="top"><b>💾 Флешки и образы</b><br>Запись ISO, IMG и DMG, установка Windows, мультизагрузочная флешка, проверка в виртуальной машине.</td>
<td valign="top"><b>☁️ Облака и NAS</b><br>Google Drive, Яндекс Диск, OneDrive, Dropbox, MEGA, SMB, FTP, SFTP и WebDAV как обычные папки.</td>
<td valign="top"><b>🔒 Порядок и безопасность</b><br>Корзина с поиском, отмена Ctrl+Z, сейфы — зашифрованные папки с паролем.</td>
</tr>
</table>

### Окно и навигация

- **Адресная строка** из «хлебных крошек»: стрелка открывает вложенные папки, щелчок по пустому месту — ввод пути с подсказками.
- **Вкладки:** Ctrl+T, средняя кнопка мыши, «вернуть закрытую» Ctrl+Shift+T. Вкладки восстанавливаются при запуске, наборы вкладок сохраняются под именем.
- **Две панели** (F3): F7 и F8 копируют и перемещают в соседнюю панель, Ctrl+Shift+E сравнивает и синхронизирует папки.
- **Виды:** значки, список, таблица и галерея для папок с фото. Размер значков — ползунком или Ctrl+колесо.
- **Этот компьютер:** диски с полосами заполнения, подключение разделов, образы и зашифрованные диски по паролю, «Безопасно извлечь».
- **Встроенный терминал** (F4) сам переходит в текущую папку.

<table>
<tr>
<td><img src="docs/screenshots/dual-light.png" alt="Две панели"></td>
<td><img src="docs/screenshots/computer-dark.png" alt="Этот компьютер"></td>
</tr>
</table>

### Просмотр

- **Панель предпросмотра** (Alt+P): картинки, текст и код, PDF, видео и музыка со встроенным проигрывателем, свойства файла.
- **Быстрый просмотр по пробелу:** масштаб колесом, GIF, PDF по страницам, архивы, папки, Markdown, документы Word, Excel и PowerPoint (нужен LibreOffice). Стрелки листают файлы.
- **Галерея** для папок, где в основном фотографии, с датами съёмки.
- **Текст в старых кодировках** (Windows-1251, KOI8-R, CP866 и другие) показывается правильно, без «вопросиков».

<table>
<tr>
<td width="62%"><img src="docs/screenshots/gallery-light.png" alt="Галерея"></td>
<td width="38%"><img src="docs/screenshots/quicklook.png" alt="Быстрый просмотр"></td>
</tr>
</table>

### Поиск, метки и заметки

- Мгновенный фильтр по папке, Enter — поиск во всех вложенных папках, с галочкой — по содержимому файлов.
- Фильтры по типу, размеру и дате, поиск внутри PDF и документов Office, сохранённые поиски.
- **Цветные метки** (7 цветов) — в меню, предпросмотре и боковой панели. **Заметки к файлам** видны в подсказке и предпросмотре, по ним работает поиск.
- **Избранное и недавние файлы** в боковой панели.

<p align="center"><img src="docs/screenshots/notes.png" alt="Заметка к файлу в предпросмотре" width="88%"></p>

### Работа с файлами

- **Наглядное копирование:** проценты, скорость, оставшееся время, пауза и отмена. Копирования на один диск идут по очереди, окно «Операции» — Ctrl+Shift+O.
- **Конфликт имён:** заменить, пропустить, сохранить оба — для одного файла или для всех.
- **Отмена** последнего действия Ctrl+Z: переименование, перемещение, корзина, создание.
- **Массовое переименование** с таблицей «Было → Станет»: шаблон с нумерацией, замена текста, дата съёмки (EXIF), регулярные выражения.
- **Пакетная обработка фото:** размер, формат, качество, удаление места съёмки, предпросмотр «было / станет».
- **Архивы как папки:** ZIP, 7z, RAR, TAR, ISO открываются двойным щелчком без распаковки. «Сжать в ZIP», «Извлечь сюда».
- **Сравнение двух файлов** построчно, контрольные суммы SHA-256 и другие.
- **Отправить:** по почте, в Telegram, на телефон через KDE Connect / GSConnect, по Bluetooth.

<table>
<tr>
<td><img src="docs/screenshots/rename.png" alt="Массовое переименование"></td>
<td><img src="docs/screenshots/photos.png" alt="Пакетная обработка фото"></td>
</tr>
</table>

### Загрузочные флешки

Правая кнопка по ISO, IMG или DMG → **«Записать на флешку…»**. Программа сама узнаёт систему, версию, разрядность и язык образа и выбирает способ записи.

- **Windows** записывается файлами на FAT32 и загружается в UEFI и BIOS. Для оригинальных образов Microsoft можно сверить контрольную сумму.
- **Настройки установки Windows 10 и 11:** без требований TPM 2.0, Secure Boot и 4 ГБ памяти, без учётной записи Microsoft, с локальным пользователем.
- **Linux** записывается байт в байт, **macOS** — с распаковкой DMG. После записи флешка проверяется.
- **Пробный запуск** образа или готовой флешки в виртуальной машине (UEFI или BIOS), ничего не записывая.
- **Мультизагрузочная флешка:** несколько систем на одной флешке, при загрузке — меню выбора. Образы лежат на флешке обычными файлами, их можно добавлять и удалять в любой момент. Поддерживаются:
  - оригинальные образы Windows 10 и 11;
  - Ubuntu, Linux Mint и другие системы на их основе — с хранилищем изменений, которые сохраняются между загрузками;
  - WinPE Sergei Strelec;
  - проверка оперативной памяти (memtest86+);
  - пункт «Другие образы» — для остальных.

<table>
<tr>
<td width="50%"><img src="docs/screenshots/usb-light.png" alt="Запись образа на флешку"></td>
<td width="50%" valign="top">

**Как устроена мультизагрузочная флешка**

| Раздел | Что на нём |
|---|---|
| PRISMBOOT, exFAT | образы ISO, хранилища изменений, меню |
| PRISM_EFI, FAT32 | загрузчики для UEFI и BIOS |

Меню загрузки рисуется в стиле программы и подстраивается под экран. Если какой-то компьютер не показывает графическое меню, зажмите Esc сразу после выбора флешки: откроется простое текстовое меню. Мультизагрузочная флешка работает при выключенном Secure Boot.

</td>
</tr>
</table>

### Сеть, облака и телефоны

- **Облака как папки:** Google Drive, Яндекс Диск, OneDrive, Dropbox, MEGA — через rclone, без системных учётных записей. Значки показывают, что лежит только в облаке, а что уже на компьютере.
- **NAS и серверы:** SMB (папки Windows), FTP, SFTP, WebDAV. Программа помнит подключения, замечает, что NAS недоступен, и подключает его снова после сна.
- **Телефоны в боковой панели:** Android по кабелю, iPhone, KDE Connect / GSConnect. Импорт новых фото и видео с телефона по датам.

### Порядок и безопасность

- **Корзина** по стандарту freedesktop: поиск, восстановление, автоочистка старых файлов.
- **Сейфы** — папки с паролем (gocryptfs). Можно хранить в облаке: облако увидит только зашифрованное.
- **Надёжность:** проверка и восстановление Qt, безопасный режим после сбоя (`prism-files --safe-mode`).

<table>
<tr>
<td width="65%"><img src="docs/screenshots/trash.png" alt="Корзина"></td>
<td width="35%"><img src="docs/screenshots/vault.png" alt="Новый сейф"></td>
</tr>
</table>

### Оформление и настройки

- Темы в стиле Ubuntu и Linux Mint, светлая и тёмная, а также Catppuccin, Rosé Pine, Nord и другие. Тема и акцентный цвет могут следовать системе.
- **10 языков интерфейса:** русский, украинский, английский, польский, немецкий, французский, испанский, итальянский, португальский, турецкий.
- **Окно настроек:** разделы с цветными значками и поиск по всем настройкам. Вверху раздела — сводка о вашем компьютере.
- Свои сочетания клавиш, свои действия в контекстном меню, настройка боковой панели, перенос настроек на другой компьютер.
- Запуск файлов AppImage: программа поможет сделать файл исполняемым, предложит доустановить недостающую библиотеку и добавить программу в меню приложений.

<table>
<tr>
<td><img src="docs/screenshots/settings-light.png" alt="Настройки, светлая тема"></td>
<td><img src="docs/screenshots/settings-dark.png" alt="Настройки, тёмная тема"></td>
</tr>
</table>

Справка на всех языках встроена в программу: «Меню → Справка» или F1.

## Установка

**Пакетом .deb** (Ubuntu 24.04+, Linux Mint 22+). Скачайте `prism-files_<версия>_all.deb` со страницы [Releases](https://github.com/VanSerhii/prism-files/releases) и откройте его двойным щелчком. Или установите из терминала:

```bash
sudo apt install ./prism-files_*_all.deb
```

**Скриптом из архива или из Git:**

```bash
git clone https://github.com/VanSerhii/prism-files.git
cd prism-files && ./install.sh
```

Скрипт поставит системные пакеты, создаст отдельное окружение Python с PySide6 в `~/.local/share/prism-files` и добавит программу в меню. Под root копируются только пакеты apt. В конце установщик предложит сделать Prism Files файловым менеджером по умолчанию; это же можно сделать позже в «Настройках».

Запуск без установки (если PySide6 уже стоит): `python3 -m prismfiles` из папки проекта. Удаление: `./uninstall.sh`; с ключом `--purge` удалятся также настройки и метки.

### Обновления

Раз в сутки программа проверяет, нет ли нового выпуска на GitHub. Проверку можно выключить в «Настройки → Поведение» или запустить вручную: «Меню → Проверить обновления…». Скачанный архив сверяется по контрольной сумме SHA-256. Настройки, метки и подключения при обновлении сохраняются.

### Где хранятся данные

| Что | Где |
|---|---|
| Настройки | `~/.config/prism-files/` |
| Метки и заметки | `~/.local/share/prism-files/` (метки также в атрибуте `user.xdg.tags`) |
| Миниатюры и журнал | `~/.cache/prism-files/` |

## Сообщить о проблеме

«Меню → Сообщить о проблеме…» готовит отчёт и открывает новую заявку в [Issues](https://github.com/VanSerhii/prism-files/issues). В отчёт попадают только технические сведения: версии программы, Python, Qt и системы, тип рабочего стола, последние ошибки из журнала. Имена файлов и папок, имя пользователя, пароли, адреса серверов и e-mail заменяются на `<…>`. Перед отправкой виден весь отчёт, а заявку публикует сам пользователь. Заявки на GitHub видны всем.

## Ответственность

Программа предоставляется «как есть», без гарантий. Запись на флешку и разметка дисков стирают данные на выбранном устройстве: перед записью проверьте, что выбрана нужная флешка, и сохраните важные файлы. Prism Files не содержит и не распространяет образы операционных систем и сборки WinPE. Программа работает только с файлами, которые есть у вас. Соблюдать лицензии этих образов, в том числе лицензию Windows, должен пользователь.

## Лицензия

Prism Files — Copyright (C) 2026 [VanSerhii](https://github.com/VanSerhii).

Программа распространяется по лицензии **GNU GPL версии 3 или более поздней** (`LICENSE`) с дополнительными условиями по п. 7 GPLv3 (`NOTICE`). При распространении программы и её изменённых версий нужно сохранять указание «Based on Prism Files by VanSerhii» в исходных файлах, окне «О программе» и документации, а изменённые версии помечать как изменённые.

Сторонние компоненты и товарные знаки перечислены в [`THIRD_PARTY.md`](THIRD_PARTY.md). Названия Windows, Ubuntu, Linux Mint и других продуктов принадлежат их владельцам и используются только для описания совместимости. Для разработчиков: [`DEVELOPING.md`](DEVELOPING.md).

Если программа пригодилась, поставьте звезду или [напишите, чего не хватает](https://github.com/VanSerhii/prism-files/issues).

## Автор

VanSerhii — [GitHub](https://github.com/VanSerhii) · [YouTube](https://www.youtube.com/@VanSerhii)

---

## In English

<p align="center">
  <a href="https://youtu.be/zKmaOPosL0U"><img src="docs/screenshots/youtube-en.webp" alt="Video: Prism Files in 2 minutes" width="560"></a>
</p>

**Prism Files** is a file manager for Ubuntu 24.04+ and Linux Mint 22+, built with Qt 6. It brings tabs, a breadcrumb address bar, visual copying and colour tags familiar from Windows Explorer and the Deepin file manager. Other features:

- dual panes with folder compare and sync;
- quick look with the Space key, a photo gallery, built-in terminal;
- archives opened as folders, batch rename and batch photo processing;
- clouds (Google Drive, OneDrive, Dropbox, MEGA and others) and NAS shares as ordinary folders;
- writing bootable USB sticks (Windows, Linux, macOS) and multiboot sticks;
- encrypted vaults and a searchable trash.

The interface and the built-in help are available in 10 languages.

Install the `.deb` from [Releases](https://github.com/VanSerhii/prism-files/releases), or run `./install.sh` from a clone. The program is free software under the **GNU GPL v3 or later** with additional terms under GPLv3 section 7 (`NOTICE`): keep the attribution "Based on Prism Files by VanSerhii" and mark modified versions as modified. Third-party components and trademarks are listed in [`THIRD_PARTY.md`](THIRD_PARTY.md).

If you find the program useful, star the repository or [tell me what is missing](https://github.com/VanSerhii/prism-files/issues).

Author: VanSerhii — [GitHub](https://github.com/VanSerhii) · [YouTube](https://www.youtube.com/@VanSerhii)
