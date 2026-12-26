#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
# Установка Prism Files для текущего пользователя (Ubuntu 24.04+, Linux Mint 22+)
set -e

# --update: обновление из самой программы (без вопросов и без sudo; в конце программа открывается снова)
UPDATE=0
for a in "$@"; do
    case "$a" in
        --update) UPDATE=1 ;;
    esac
done

APP_ID="prism-files"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="$HOME/.local/share/$APP_ID"
BIN_DIR="$HOME/.local/bin"
APPS_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"

say() { printf "\033[1;34m==>\033[0m %s\n" "$*"; }
warn() { printf "\033[1;33m!!\033[0m %s\n" "$*"; }

PKGS="python3 python3-venv python3-pip libxcb-cursor0 xdg-utils poppler-utils ffmpegthumbnailer ffmpeg imagemagick 7zip gocryptfs bluez-obexd dosfstools rsync wimtools ntfs-3g udisks2 rclone fuse3 avahi-utils smbclient gvfs-backends gvfs-fuse wsdd"
OPT_PKGS="poppler-utils ffmpegthumbnailer ffmpeg libnotify-bin imagemagick 7zip libarchive-tools gocryptfs bluez-obexd dosfstools exfatprogs rsync wimtools grub-pc-bin grub-efi-amd64-bin dmg2img ntfs-3g udisks2 rclone fuse3 avahi-utils smbclient gvfs-backends gvfs-fuse wsdd libsecret-tools"
if [ "$UPDATE" = 1 ]; then
    # обновление из программы: терминала нет, поэтому недостающие пакеты новой версии ставим через
    # pkexec — система покажет обычное окно пароля. Если пароль не ввести, обновление всё равно пройдёт.
    MISSING=""
    if command -v dpkg >/dev/null 2>&1; then
        for pkg in $OPT_PKGS; do
            dpkg -s "$pkg" >/dev/null 2>&1 || MISSING="$MISSING $pkg"
        done
    fi
    if [ -n "$MISSING" ] && command -v pkexec >/dev/null 2>&1 && command -v apt-get >/dev/null 2>&1; then
        say "Новые дополнительные пакеты:$MISSING"
        pkexec env DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends \
            -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold $MISSING >/dev/null 2>&1 || \
            warn "Пакеты не установлены (пароль не введён или пакетов нет в репозитории) — программа их предложит позже."
    else
        say "Обновление: новых системных пакетов не нужно."
    fi
elif command -v apt-get >/dev/null 2>&1; then
    say "Системные пакеты (нужен пароль sudo)…"
    sudo apt-get update -qq || warn "apt-get update завершился с ошибкой — продолжаю"
    # обязательные пакеты
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        python3 python3-venv python3-pip libxcb-cursor0 xdg-utils || \
        warn "Не удалось установить обязательные пакеты: python3-venv и libxcb-cursor0."
    # дополнительные: ставим по одному, чтобы отсутствие одного не мешало остальным
    for pkg in $OPT_PKGS; do
        if dpkg -s "$pkg" >/dev/null 2>&1; then
            continue
        fi
        printf "   %s… " "$pkg"
        # без вопросов debconf (иначе smbclient/samba-common ждёт ответа в скрытом окне)
        if sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends \
                -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold "$pkg" >/dev/null 2>&1; then
            echo "ok"
        else
            echo "пропущен"
        fi
    done
else
    warn "apt-get не найден — установите вручную: $PKGS"
fi

say "Окружение Python и Qt 6 (PySide6) в $PREFIX/venv…"
mkdir -p "$PREFIX"
if [ ! -x "$PREFIX/venv/bin/python" ]; then
    python3 -m venv "$PREFIX/venv"
fi
# проверенная версия Qt: с ней программа тестируется, другие версии могут вести себя иначе
QT_PIN="$(cat "$SRC_DIR/prismfiles/data/qt-version" 2>/dev/null || true)"
QT_SPEC="PySide6-Essentials${QT_PIN:+==$QT_PIN}"
[ -n "$QT_PIN" ] || QT_SPEC="PySide6-Essentials>=6.6"
qt_ok() {
    QT_QPA_PLATFORM=offscreen "$PREFIX/venv/bin/python" -c \
        "import PySide6.QtCore, PySide6.QtGui, PySide6.QtWidgets, PySide6.QtSvg, PySide6.QtDBus" >/dev/null 2>&1
}
qt_version() { "$PREFIX/venv/bin/python" -c "import PySide6; print(PySide6.__version__)" 2>/dev/null || true; }
if [ "$UPDATE" = 0 ]; then
    "$PREFIX/venv/bin/pip" install --quiet --upgrade pip || true
fi
if qt_ok && { [ -z "$QT_PIN" ] || [ "$(qt_version)" = "$QT_PIN" ]; }; then
    say "Qt $(qt_version) уже установлен и исправен."
else
    [ -n "$(qt_version)" ] && say "Qt $(qt_version) → $QT_PIN: переустанавливаю начисто…"
    # лишние пакеты Qt (Addons, WebEngine, Pdf) программе не нужны; при разных версиях
    # они перезаписывают общие файлы и ломают запуск — убираем их
    # проигрыватель (PySide6-Addons) был — ставим его заново той же версией
    ADDONS=""
    "$PREFIX/venv/bin/pip" show PySide6-Addons >/dev/null 2>&1 && [ -n "$QT_PIN" ] && ADDONS="PySide6-Addons==$QT_PIN"
    "$PREFIX/venv/bin/pip" uninstall -y PySide6 PySide6_Addons PySide6_WebEngine PySide6_Pdf >/dev/null 2>&1 || true
    "$PREFIX/venv/bin/pip" install --force-reinstall --no-deps --progress-bar on "$QT_SPEC" "shiboken6${QT_PIN:+==$QT_PIN}" $ADDONS || \
        "$PREFIX/venv/bin/pip" install --progress-bar on "$QT_SPEC"
    qt_ok || warn "Qt не загружается — проверьте подключение к интернету и запустите установку ещё раз."
fi
# встроенный терминал (F4) — небольшая библиотека pyte
"$PREFIX/venv/bin/python" -c "import pyte" 2>/dev/null || \
    "$PREFIX/venv/bin/pip" install --quiet "pyte>=0.8.1,<0.9" || warn "pyte не установлен — F4 будет открывать внешний терминал."

if pgrep -f "python.* -m prismfiles" >/dev/null 2>&1; then
    say "Закрываю запущенный Prism Files, чтобы заработала новая версия…"
    pkill -f "python.* -m prismfiles" || true
fi

say "Копирую программу…"
rm -rf "$PREFIX/app"
mkdir -p "$PREFIX/app"
cp -r "$SRC_DIR/prismfiles" "$PREFIX/app/"
cp "$SRC_DIR/LICENSE" "$SRC_DIR/NOTICE" "$SRC_DIR/THIRD_PARTY.md" "$SRC_DIR/CHANGELOG.md" "$PREFIX/app/" 2>/dev/null || true
find "$PREFIX/app" -name "__pycache__" -type d -prune -exec rm -rf {} +

mkdir -p "$BIN_DIR" "$APPS_DIR" "$ICON_DIR"
cat > "$BIN_DIR/$APP_ID" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$PREFIX/app\${PYTHONPATH:+:\$PYTHONPATH}"
PY="$PREFIX/venv/bin/python"
start=\$(date +%s)
"\$PY" -m prismfiles "\$@"
rc=\$?
# аварийное завершение в первые секунды — проверить Qt и при необходимости восстановить
if [ \$rc -ge 128 ] && [ \$(( \$(date +%s) - start )) -lt 8 ]; then
    if ! "\$PY" -m prismfiles.doctor >/dev/null 2>&1; then
        "\$PY" -m prismfiles.doctor --repair && exec "\$PY" -m prismfiles "\$@"
    fi
fi
exit \$rc
EOF
chmod +x "$BIN_DIR/$APP_ID"

cp "$SRC_DIR/prismfiles/data/prism-files.svg" "$ICON_DIR/$APP_ID.svg"
# обновить кэш значков, чтобы док и меню сразу показали новый значок
HICOLOR="$(dirname "$(dirname "$ICON_DIR")")"
touch "$HICOLOR" 2>/dev/null || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -f -t "$HICOLOR" >/dev/null 2>&1 || true

cat > "$APPS_DIR/$APP_ID.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Prism Files
Name[ru]=Prism Files
GenericName=File Manager
GenericName[ru]=Файловый менеджер
Comment=Modern file manager with tabs, dual pane, preview and tags
Comment[ru]=Современный файловый менеджер: вкладки, две панели, предпросмотр, метки
Exec=$BIN_DIR/$APP_ID %U
Icon=$APP_ID
Terminal=false
StartupNotify=true
StartupWMClass=Prism-files
Categories=System;FileTools;FileManager;Utility;Core;
MimeType=inode/directory;application/x-gnome-saved-search;
Keywords=folder;manager;explore;disk;filesystem;files;папка;файлы;проводник;
Actions=new-window;trash;safe-mode;

[Desktop Action new-window]
Name=New Window
Name[ru]=Новое окно
Exec=$BIN_DIR/$APP_ID

[Desktop Action trash]
Name=Trash
Name[ru]=Корзина
Name[uk]=Кошик
Exec=$BIN_DIR/$APP_ID trash:///

[Desktop Action safe-mode]
Name=Safe Mode
Name[ru]=Безопасный режим
Name[uk]=Безпечний режим
Exec=$BIN_DIR/$APP_ID --safe-mode
EOF

# отдельный значок «Корзина»: его можно закрепить в доке вместо встроенной корзины Ubuntu Dock
# (та рассчитана на Nautilus и после первого открытия в другом файловом менеджере перестаёт реагировать)
cat > "$APPS_DIR/$APP_ID-trash.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Trash (Prism Files)
Name[ru]=Корзина (Prism Files)
Name[uk]=Кошик (Prism Files)
Comment=Open the trash in Prism Files
Comment[ru]=Открыть корзину в Prism Files
Exec=$BIN_DIR/$APP_ID trash:///
Icon=user-trash-full
Terminal=false
StartupNotify=true
Categories=System;FileTools;
Keywords=trash;bin;корзина;кошик;
EOF

update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
gtk-update-icon-cache -q "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true

if "$PREFIX/venv/bin/python" -c "import sys; sys.path.insert(0, '$PREFIX/app'); import prismfiles.app" 2>/tmp/prism-files-check.txt; then
    say "Проверка: программа загружается."
else
    warn "Программа не загружается, ошибка:"
    cat /tmp/prism-files-check.txt
fi

say "Готово! Prism Files есть в меню приложений, из терминала: $APP_ID"
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) warn "$BIN_DIR нет в PATH — команда заработает после повторного входа в систему." ;;
esac

if [ "$UPDATE" = 1 ]; then
    say "Обновление завершено — открываю Prism Files."
    sleep 1
    setsid "$BIN_DIR/$APP_ID" >/dev/null 2>&1 < /dev/null &
    exit 0
fi

# вопрос про файловый менеджер по умолчанию задаём только один раз
ANSWER_FILE="$HOME/.config/prism-files/install-default-fm"
CURRENT_FM="$(xdg-mime query default inode/directory 2>/dev/null || true)"
if [ "$CURRENT_FM" = "$APP_ID.desktop" ]; then
    say "Prism Files уже открывает папки по умолчанию."
elif [ -f "$ANSWER_FILE" ]; then
    say "Файловый менеджер по умолчанию не меняю (ответ уже дан раньше; изменить: Настройки → Программы по умолчанию)."
elif [ -t 0 ]; then
    read -r -p "Открывать папки в Prism Files по умолчанию? [y/N] " ans || ans=""
    mkdir -p "$(dirname "$ANSWER_FILE")"
    echo "$ans" > "$ANSWER_FILE"
    if [[ "$ans" =~ ^[YyДд] ]]; then
        xdg-mime default "$APP_ID.desktop" inode/directory
        say "Prism Files теперь файловый менеджер по умолчанию."
    fi
fi
