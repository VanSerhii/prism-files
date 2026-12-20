#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Prism Files — Copyright (C) 2026 VanSerhii (https://github.com/VanSerhii). See LICENSE and NOTICE.
#
# Выпуск новой версии для механизма обновлений.
#   1. Поднимите номер в prismfiles/__init__.py (__version__ = "1.1.0")
#      и опишите изменения в CHANGELOG.md (раздел "## 1.1.0").
#   2. Запустите:  ./release.sh
#      Скрипт соберёт dist/prism-files-1.1.0.tar.gz и файл с контрольной суммой .sha256,
#      а если установлен и настроен GitHub CLI (gh) — сам создаст выпуск v1.1.0 на GitHub.
#   Программы пользователей увидят выпуск в течение суток (или сразу по «Проверить обновления»).
set -e
cd "$(dirname "${BASH_SOURCE[0]}")"

VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' prismfiles/__init__.py)"
[ -n "$VERSION" ] || { echo "Не найден __version__ в prismfiles/__init__.py"; exit 1; }
TAG="v$VERSION"
NAME="prism-files-$VERSION.tar.gz"

echo "==> Версия $VERSION"
rm -rf dist build-release
mkdir -p dist build-release/prism-files
cp -r prismfiles install.sh uninstall.sh README.md LICENSE NOTICE THIRD_PARTY.md CHANGELOG.md packaging build-release/prism-files/
find build-release -name "__pycache__" -type d -prune -exec rm -rf {} +
tar -C build-release -czf "dist/$NAME" prism-files
rm -rf build-release
(cd dist && sha256sum "$NAME" > "$NAME.sha256")
echo "==> Собрано: dist/$NAME"
# пакет .deb (нужен dpkg-deb — есть в любой Ubuntu/Mint)
DEB=""
if command -v dpkg-deb >/dev/null 2>&1; then
    bash packaging/deb/build-deb.sh
    DEB="prism-files_${VERSION}_all.deb"
    (cd dist && sha256sum "$DEB" > "$DEB.sha256")
fi
(cd dist && sha256sum prism-files* | grep -v "\.sha256" > SHA256SUMS)
cat dist/SHA256SUMS

# описание выпуска — раздел текущей версии из CHANGELOG.md
NOTES="$(awk -v v="## $VERSION" '$0==v{f=1;next} /^## /{if(f)exit} f' CHANGELOG.md)"
[ -n "$NOTES" ] || NOTES="Prism Files $VERSION"

if command -v gh >/dev/null 2>&1; then
    read -r -p "Опубликовать выпуск $TAG на GitHub? [y/N] " ans || ans=""
    if [[ "$ans" =~ ^[YyДд] ]]; then
        gh release create "$TAG" dist/prism-files* dist/SHA256SUMS --title "Prism Files $VERSION" --notes "$NOTES"
        echo "==> Выпуск опубликован."
        exit 0
    fi
fi
echo
echo "Опубликуйте вручную: GitHub → Releases → Draft a new release"
echo "  тег: $TAG, файлы: все из папки dist/, описание — из CHANGELOG.md"
echo "  (или просто отправьте тег: git tag $TAG && git push origin $TAG — выпуск соберёт GitHub Actions)"
