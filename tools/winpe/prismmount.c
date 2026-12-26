/* SPDX-License-Identifier: GPL-3.0-or-later
 * Prism Files — prismmount.exe: подключает ISO-образ как DVD-привод внутри установщика Windows (WinPE).
 * Использование: prismmount.exe "D:\iso\Win11.iso"
 * Код возврата: 0 — подключён, иначе код ошибки Windows. Собирается без CRT: tools/winpe/build.sh */
typedef unsigned short WCHAR;
typedef unsigned long DWORD;
typedef void *HANDLE;
typedef struct { unsigned long a; unsigned short b, c; unsigned char d[8]; } GUID;
typedef struct { DWORD DeviceId; GUID VendorId; } VIRTUAL_STORAGE_TYPE;
typedef struct { DWORD Version; DWORD Reserved; } ATTACH_PARAMS;
typedef struct { DWORD Version; DWORD RWDepth; } OPEN_PARAMS;

__declspec(dllimport) WCHAR *__stdcall GetCommandLineW(void);
__declspec(dllimport) void __stdcall ExitProcess(unsigned);
__declspec(dllimport) HANDLE __stdcall LoadLibraryW(const WCHAR *);
__declspec(dllimport) void *__stdcall GetProcAddress(HANDLE, const char *);
__declspec(dllimport) HANDLE __stdcall GetStdHandle(DWORD);
__declspec(dllimport) int __stdcall WriteFile(HANDLE, const void *, DWORD, DWORD *, void *);

typedef DWORD(__stdcall *OpenVD)(VIRTUAL_STORAGE_TYPE *, const WCHAR *, DWORD, DWORD, OPEN_PARAMS *, HANDLE *);
typedef DWORD(__stdcall *AttachVD)(HANDLE, void *, DWORD, DWORD, ATTACH_PARAMS *, void *);

static void say(const char *s) {
    DWORD n = 0, w;
    while (s[n]) n++;
    WriteFile(GetStdHandle((DWORD)-11), s, n, &w, 0);
}

void __stdcall start(void) {
    WCHAR *c = GetCommandLineW(), path[1024];
    int i = 0;
    /* пропускаем имя программы */
    if (*c == '"') { c++; while (*c && *c != '"') c++; if (*c) c++; }
    else while (*c && *c != ' ') c++;
    while (*c == ' ') c++;
    if (*c == '"') c++;
    while (*c && *c != '"' && i < 1023) path[i++] = *c++;
    while (i > 0 && path[i - 1] == ' ') i--;
    path[i] = 0;
    if (!i) { say("usage: prismmount.exe file.iso\r\n"); ExitProcess(87); }
    static const WCHAR dll[] = {'v','i','r','t','d','i','s','k','.','d','l','l',0};
    HANDLE lib = LoadLibraryW(dll);
    if (!lib) { say("virtdisk.dll not found\r\n"); ExitProcess(126); }
    OpenVD open = (OpenVD)GetProcAddress(lib, "OpenVirtualDisk");
    AttachVD attach = (AttachVD)GetProcAddress(lib, "AttachVirtualDisk");
    if (!open || !attach) { say("virtdisk API missing\r\n"); ExitProcess(127); }
    /* VIRTUAL_STORAGE_TYPE_DEVICE_ISO, VIRTUAL_STORAGE_TYPE_VENDOR_MICROSOFT */
    static VIRTUAL_STORAGE_TYPE t = {1, {0xec984aec, 0xa0f9, 0x47e9, {0x90, 0x1f, 0x71, 0x41, 0x5a, 0x66, 0x34, 0x5b}}};
    OPEN_PARAMS op = {1, 1};
    HANDLE h = 0;
    DWORD r = open(&t, path, 0x000d0000 /* VIRTUAL_DISK_ACCESS_READ */, 0, &op, &h);
    if (r) { say("OpenVirtualDisk failed\r\n"); ExitProcess(r); }
    ATTACH_PARAMS ap = {1, 0};
    /* READ_ONLY | PERMANENT_LIFETIME: привод остаётся после выхода программы */
    r = attach(h, 0, 0x1 | 0x4, 0, &ap, 0);
    if (r) { say("AttachVirtualDisk failed\r\n"); ExitProcess(r); }
    say("ISO attached\r\n");
    ExitProcess(0);
}
