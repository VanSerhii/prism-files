#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
# Удаление Prism Files (метки и настройки остаются, если не указать --purge)
set -e
APP_ID="prism-files"

if [ "$(xdg-mime query default inode/directory 2>/dev/null)" = "$APP_ID.desktop" ]; then
    for fm in nemo.desktop org.gnome.Nautilus.desktop nautilus.desktop caja.desktop thunar.desktop; do
        if [ -f "/usr/share/applications/$fm" ]; then
            xdg-mime default "$fm" inode/directory
            echo "Файловый менеджер по умолчанию возвращён: $fm"
            break
        fi
    done
fi

rm -rf "$HOME/.local/share/$APP_ID/venv" "$HOME/.local/share/$APP_ID/app"
rm -f "$HOME/.local/bin/$APP_ID" "$HOME/.local/share/applications/$APP_ID.desktop" "$HOME/.local/share/applications/$APP_ID-trash.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/$APP_ID.svg"
update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true

if [ "$1" = "--purge" ]; then
    rm -rf "$HOME/.local/share/$APP_ID" "$HOME/.cache/$APP_ID" "$HOME/.config/$APP_ID"
    echo "Настройки, метки и кэш миниатюр удалены."
fi
echo "Prism Files удалён."
