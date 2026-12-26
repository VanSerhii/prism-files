#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
#
# Сборка пакета .deb для Ubuntu 24.04+ и Linux Mint 22+:
#   packaging/deb/build-deb.sh            → dist/prism-files_<версия>_all.deb
#
# Пакет ставит программу в /usr/lib/prism-files, команду prism-files и значки в меню.
# Qt (PySide6 проверенной версии) при установке пакета кладётся в /usr/lib/prism-files/venv;
# если интернета при установке не было — Qt скачается при первом запуске в профиль пользователя.
set -e
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' prismfiles/__init__.py)"
QT_PIN="$(cat prismfiles/data/qt-version)"
PKG="prism-files_${VERSION}_all"
BUILD="$ROOT/build-deb/$PKG"
rm -rf "$ROOT/build-deb"
mkdir -p "$BUILD/DEBIAN" "$BUILD/usr/lib/prism-files" "$BUILD/usr/bin" "$BUILD/usr/share/applications" \
         "$BUILD/usr/share/icons/hicolor/scalable/apps" "$BUILD/usr/share/doc/prism-files" "$ROOT/dist"

cp -r prismfiles "$BUILD/usr/lib/prism-files/"
cp LICENSE NOTICE THIRD_PARTY.md CHANGELOG.md "$BUILD/usr/lib/prism-files/"
find "$BUILD" -name "__pycache__" -type d -prune -exec rm -rf {} +
cp prismfiles/data/prism-files.svg "$BUILD/usr/share/icons/hicolor/scalable/apps/prism-files.svg"
install -Dm644 packaging/deb/io.github.vanserhii.PrismFiles.metainfo.xml \
    "$BUILD/usr/share/metainfo/io.github.vanserhii.PrismFiles.metainfo.xml"   # описание для «Центра приложений»
cp NOTICE "$BUILD/usr/share/doc/prism-files/copyright"
gzip -9n -c CHANGELOG.md > "$BUILD/usr/share/doc/prism-files/changelog.gz"

# ---------- команда запуска ----------
cat > "$BUILD/usr/bin/prism-files" <<'EOF'
#!/usr/bin/env bash
# Prism Files — запуск. Qt берётся из /usr/lib/prism-files/venv или из профиля пользователя.
APP=/usr/lib/prism-files
SYS_VENV="$APP/venv"
USER_VENV="${XDG_DATA_HOME:-$HOME/.local/share}/prism-files/venv"
export PYTHONPATH="$APP${PYTHONPATH:+:$PYTHONPATH}"
has_qt() { compgen -G "$1/lib/python3*/site-packages/PySide6/QtWidgets*" >/dev/null 2>&1; }
if has_qt "$SYS_VENV"; then
    PY="$SYS_VENV/bin/python"
elif has_qt "$USER_VENV"; then
    PY="$USER_VENV/bin/python"
else
    # первый запуск без Qt: скачиваем проверенную версию в профиль пользователя
    command -v notify-send >/dev/null && notify-send -a "Prism Files" -i prism-files "Prism Files" \
        "Первый запуск: скачиваю библиотеки Qt (около 80 МБ)…"
    mkdir -p "$(dirname "$USER_VENV")"
    python3 -m venv "$USER_VENV" && "$USER_VENV/bin/python" -m prismfiles.doctor --repair >/dev/null 2>&1
    PY="$USER_VENV/bin/python"
fi
start=$(date +%s)
"$PY" -m prismfiles "$@"
rc=$?
if [ $rc -ge 128 ] && [ $(( $(date +%s) - start )) -lt 8 ]; then
    if ! "$PY" -m prismfiles.doctor >/dev/null 2>&1; then
        "$PY" -m prismfiles.doctor --repair && exec "$PY" -m prismfiles "$@"
    fi
fi
exit $rc
EOF
chmod 755 "$BUILD/usr/bin/prism-files"

# ---------- ярлыки ----------
cat > "$BUILD/usr/share/applications/prism-files.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Prism Files
GenericName=File Manager
GenericName[ru]=Файловый менеджер
GenericName[uk]=Файловий менеджер
Comment=Modern file manager with tabs, dual pane, preview and tags
Comment[ru]=Современный файловый менеджер: вкладки, две панели, предпросмотр, метки
Exec=prism-files %U
Icon=prism-files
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
Exec=prism-files

[Desktop Action trash]
Name=Trash
Name[ru]=Корзина
Name[uk]=Кошик
Exec=prism-files trash:///

[Desktop Action safe-mode]
Name=Safe Mode
Name[ru]=Безопасный режим
Name[uk]=Безпечний режим
Exec=prism-files --safe-mode
EOF

cat > "$BUILD/usr/share/applications/prism-files-trash.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Trash (Prism Files)
Name[ru]=Корзина (Prism Files)
Name[uk]=Кошик (Prism Files)
Comment=Open the trash in Prism Files
Exec=prism-files trash:///
Icon=user-trash-full
Terminal=false
NoDisplay=true
Categories=System;FileTools;
EOF

# ---------- описание пакета ----------
SIZE="$(du -sk "$BUILD/usr" | cut -f1)"
cat > "$BUILD/DEBIAN/control" <<EOF
Package: prism-files
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Maintainer: VanSerhii <VanSerhii@users.noreply.github.com>
Homepage: https://github.com/VanSerhii/prism-files
Installed-Size: $SIZE
Depends: python3 (>= 3.10), python3-venv, python3-pip, libxcb-cursor0, xdg-utils
Recommends: poppler-utils, ffmpegthumbnailer, ffmpeg, rclone, fuse3, gvfs-backends, gvfs-fuse, smbclient,
 avahi-utils, libsecret-tools, udisks2, ntfs-3g, libnotify-bin, imagemagick, 7zip, gocryptfs, bluez-obexd, dosfstools, exfatprogs, rsync, wimtools, grub-pc-bin, grub-efi-amd64-bin, dmg2img,
 policykit-1 | pkexec
Suggests: libarchive-tools, wsdd, libreoffice-core
Description: Modern file manager for Ubuntu and Linux Mint
 Prism Files is a beautiful file manager inspired by Deepin and Windows Explorer:
 tabs, dual pane with compare and sync, quick look, gallery for photos,
 operation queue, tags, cloud drives (rclone) and NAS in one click.
 Interface in 10 languages.
EOF

cat > "$BUILD/DEBIAN/postinst" <<EOF
#!/bin/sh
set -e
QT_PIN="$QT_PIN"
VENV=/usr/lib/prism-files/venv
if [ "\$1" = "configure" ]; then
    # Qt проверенной версии; без интернета — пропускаем, программа скачает его при первом запуске
    if [ ! -x "\$VENV/bin/python" ] || ! "\$VENV/bin/python" -c "import PySide6, sys; sys.exit(PySide6.__version__ != '\$QT_PIN')" 2>/dev/null; then
        rm -rf "\$VENV"
        if python3 -m venv "\$VENV" && \\
           "\$VENV/bin/pip" install --quiet --no-deps "PySide6-Essentials==\$QT_PIN" "shiboken6==\$QT_PIN"; then
            "\$VENV/bin/pip" install --quiet "pyte>=0.8.1,<0.9" || true
            echo "Prism Files: Qt \$QT_PIN установлен."
        else
            rm -rf "\$VENV"
            echo "Prism Files: нет интернета — Qt скачается при первом запуске программы."
        fi
    fi
    command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
    command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -f /usr/share/icons/hicolor || true
fi
exit 0
EOF

cat > "$BUILD/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "remove" ] || [ "$1" = "purge" ]; then
    rm -rf /usr/lib/prism-files/venv
    find /usr/lib/prism-files -name "__pycache__" -type d -prune -exec rm -rf {} + 2>/dev/null || true
    rmdir /usr/lib/prism-files 2>/dev/null || true
    command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
fi
exit 0
EOF
chmod 755 "$BUILD/DEBIAN/postinst" "$BUILD/DEBIAN/postrm"

dpkg-deb --root-owner-group --build "$BUILD" "$ROOT/dist/$PKG.deb"
rm -rf "$ROOT/build-deb"
echo "==> dist/$PKG.deb"
