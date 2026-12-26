#!/bin/bash
# Сборка prismmount.exe (x64 и x86) из Linux: нужны clang, lld-link, llvm-dlltool. Результат — prismfiles/data/winpe/
set -e
cd "$(dirname "$0")"
out=../../prismfiles/data/winpe
mkdir -p "$out" /tmp/prismmount
llvm-dlltool -m i386:x86-64 -d kernel32.def -l /tmp/prismmount/k64.lib
llvm-dlltool -m i386 -k -d kernel32_x86.def -l /tmp/prismmount/k32.lib
clang --target=x86_64-pc-windows-msvc -Os -ffreestanding -fno-builtin -fno-stack-protector -mno-stack-arg-probe \
      -c prismmount.c -o /tmp/prismmount/m64.obj
clang --target=i686-pc-windows-msvc -Os -ffreestanding -fno-builtin -fno-stack-protector -mno-stack-arg-probe \
      -c prismmount.c -o /tmp/prismmount/m32.obj
lld-link /nologo /nodefaultlib /subsystem:console /entry:start /out:$out/prismmount64.exe /tmp/prismmount/m64.obj /tmp/prismmount/k64.lib
lld-link /nologo /nodefaultlib /subsystem:console /entry:start /safeseh:no /out:$out/prismmount32.exe /tmp/prismmount/m32.obj /tmp/prismmount/k32.lib
ls -l $out
