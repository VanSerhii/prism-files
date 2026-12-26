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
# исходный код wimboot (GPL-2.0): программа содержит его готовый файл prismfiles/data/winpe/wimboot,
# поэтому исходник выкладывается в том же выпуске, рядом с пакетами (GPL-2.0, раздел 3)
WB_SRC="wimboot-2.9.0-source.tar.gz"
if [ -f "third_party/$WB_SRC" ]; then
    cp "third_party/$WB_SRC" dist/
else
    curl -fsSL -o "dist/$WB_SRC" https://github.com/ipxe/wimboot/archive/refs/tags/v2.9.0.tar.gz || {
        echo "Не удалось скачать исходный код wimboot. Положите его в third_party/$WB_SRC и повторите."; exit 1; }
fi
(cd dist && sha256sum prism-files* "$WB_SRC" | grep -v "\.sha256" > SHA256SUMS)
# Prism Files до версии 1.6 при обновлении отбрасывал скачанные файлы меньше 1 КБ, а файл суммы — около 100 байт.
# Дополняем файлы сумм строками-комментариями, чтобы старые версии могли обновиться сами.
for f in dist/*.sha256 dist/SHA256SUMS; do
    while [ "$(stat -c%s "$f")" -le 1100 ]; do
        echo "# Prism Files: SHA-256 checksum (check with: sha256sum -c)" >> "$f"
    done
done
cat dist/SHA256SUMS

# описание выпуска — раздел текущей версии из CHANGELOG.md
NOTES="$(awk -v v="## $VERSION" '$0==v{f=1;next} /^## /{if(f)exit} f' CHANGELOG.md)"
[ -n "$NOTES" ] || NOTES="Prism Files $VERSION"

if command -v gh >/dev/null 2>&1; then
    read -r -p "Опубликовать выпуск $TAG на GitHub? [y/N] " ans || ans=""
    if [[ "$ans" =~ ^[YyДд] ]]; then
        gh release create "$TAG" dist/prism-files* dist/wimboot-*-source.tar.gz dist/SHA256SUMS --title "Prism Files $VERSION" --notes "$NOTES"
        echo "==> Выпуск опубликован."
        exit 0
    fi
fi
echo
echo "Опубликуйте вручную: GitHub → Releases → Draft a new release"
echo "  тег: $TAG, файлы: все из папки dist/, описание — из CHANGELOG.md"
echo "  (или просто отправьте тег: git tag $TAG && git push origin $TAG — выпуск соберёт GitHub Actions)"
