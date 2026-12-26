#!/bin/bash
# Сборка prismloop (статическая программа для initrd). Результат — prismfiles/data/initrd/prismloop
set -e
cd "$(dirname "$0")"
mkdir -p ../../prismfiles/data/initrd
gcc -static -Os -s -Wall -o ../../prismfiles/data/initrd/prismloop prismloop.c
ls -l ../../prismfiles/data/initrd/prismloop
