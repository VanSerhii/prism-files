/* SPDX-License-Identifier: GPL-3.0-or-later
 * Prism Files — prismloop: подключает ISO, лежащий файлом на разделе exFAT, как loop-устройство.
 *
 * Работает внутри initrd загружаемой системы, где нет драйвера exFAT: сам читает служебные
 * структуры exFAT, находит файл и подключает его по смещению на разделе (только чтение).
 * Нужен, чтобы Ubuntu, Mint и другие системы на casper загружались с мультизагрузочной флешки.
 *
 *   prismloop <серийный номер тома XXXX-XXXX> <путь к файлу, %XX-кодировка> <loop-устройство>
 *
 * Код возврата: 0 — подключено; 2 — раздел не найден; 3 — файл не найден; 4 — файл разбит на части;
 * 5 — ошибка loop. Сборка: tools/initrd/build.sh */
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

#define LOOP_SET_FD 0x4C00
#define LOOP_CLR_FD 0x4C01
#define LOOP_SET_STATUS64 0x4C04

struct loop_info64 {
    uint64_t lo_device, lo_inode, lo_rdevice, lo_offset, lo_sizelimit;
    uint32_t lo_number, lo_encrypt_type, lo_encrypt_key_size, lo_flags;
    uint8_t lo_file_name[64], lo_crypt_name[64], lo_encrypt_key[32];
    uint64_t lo_init[2];
};

/* device-mapper (linux/dm-ioctl.h): из кусков файла собирается один виртуальный диск «linear» */
struct dm_ioctl {
    uint32_t version[3], data_size, data_start, target_count;
    int32_t open_count;
    uint32_t flags, event_nr, padding;
    uint64_t dev;
    char name[128], uuid[129], data[7];
};
struct dm_target_spec {
    uint64_t sector_start, length;
    int32_t status;
    uint32_t next;
    char target_type[16];
};
#define DM_CMD(n) ((3u << 30) | ((unsigned)sizeof(struct dm_ioctl) << 16) | (0xfdu << 8) | (n))
#define DM_DEV_CREATE DM_CMD(3)
#define DM_DEV_REMOVE DM_CMD(4)
#define DM_DEV_SUSPEND DM_CMD(6)
#define DM_TABLE_LOAD DM_CMD(9)

struct vol {
    int fd;
    uint32_t bps, spc, fat_off, heap_off, root;   /* байт в секторе, секторов в кластере, смещения в секторах */
    uint32_t clmax;                               /* номер последнего кластера + 1 (ClusterCount + 2) */
};

static int rd(int fd, uint64_t off, void *buf, size_t n) {
    return pread(fd, buf, n, (off_t)off) == (ssize_t)n ? 0 : -1;
}

static uint64_t cl_off(struct vol *v, uint32_t c) {
    return ((uint64_t)v->heap_off + (uint64_t)(c - 2) * v->spc) * v->bps;
}

static uint32_t fat_next(struct vol *v, uint32_t c) {
    uint32_t n = 0xFFFFFFFF;
    if (c < 2 || c >= v->clmax) return 0xFFFFFFFF;
    rd(v->fd, (uint64_t)v->fat_off * v->bps + (uint64_t)c * 4, &n, 4);
    if (n >= v->clmax && n < 0xFFFFFFF7) return 0xFFFFFFFF;   /* испорченная цепочка — считаем концом */
    return n;
}

/* Прочитать каталог (цепочка кластеров или подряд) — не больше 8 МБ */
static uint8_t *read_dir(struct vol *v, uint32_t first, uint64_t len, int nofat, size_t *out) {
    size_t csz = (size_t)v->spc * v->bps, cap = 8u << 20, used = 0;
    uint8_t *buf = malloc(cap);
    uint32_t c = first;
    if (!buf) return NULL;
    while (c >= 2 && c < v->clmax && used + csz <= cap) {
        if (rd(v->fd, cl_off(v, c), buf + used, csz)) break;
        used += csz;
        if (nofat) {
            if (len && used >= len) break;
            c++;
        } else c = fat_next(v, c);
    }
    *out = used;
    return buf;
}

static int name_eq(const uint16_t *a, int alen, const uint16_t *b, int blen) {
    if (alen != blen) return 0;
    for (int i = 0; i < alen; i++) {
        uint16_t x = a[i], y = b[i];
        if (x >= 'a' && x <= 'z') x -= 32;
        if (y >= 'a' && y <= 'z') y -= 32;
        if (x != y) return 0;
    }
    return 1;
}

/* Найти запись name в каталоге. Возвращает 1 и заполняет first/len/nofat/isdir */
static int find_entry(struct vol *v, uint8_t *d, size_t dl, const uint16_t *name, int nlen,
                      uint32_t *first, uint64_t *len, int *nofat, int *isdir) {
    for (size_t i = 0; i + 32 <= dl; i += 32) {
        uint8_t t = d[i];
        if (t == 0) break;
        if (t != 0x85) continue;
        int sec = d[i + 1];
        uint16_t attr = d[i + 4] | (d[i + 5] << 8);
        if (i + 32 * (size_t)(sec + 1) > dl || sec < 2) continue;
        uint8_t *s = d + i + 32;
        if (s[0] != 0xC0) continue;
        int flen = s[3];
        uint16_t fname[256];
        int got = 0;
        for (int k = 2; k <= sec && got < flen; k++) {
            uint8_t *e = d + i + 32 * k;
            if (e[0] != 0xC1) break;
            for (int j = 0; j < 15 && got < flen; j++) fname[got++] = e[2 + 2 * j] | (e[3 + 2 * j] << 8);
        }
        if (got == flen && name_eq(fname, flen, name, nlen)) {
            memcpy(first, s + 20, 4);
            memcpy(len, s + 24, 8);
            *nofat = (s[1] & 2) != 0;
            *isdir = (attr & 0x10) != 0;
            return 1;
        }
        i += 32 * (size_t)sec;
    }
    return 0;
}

/* UTF-8 → UTF-16 (без суррогатных пар хватает для имён файлов) */
static int utf16(const char *s, int n, uint16_t *out) {
    int o = 0;
    for (int i = 0; i < n && o < 255;) {
        unsigned char c = (unsigned char)s[i];
        uint32_t cp;
        if (c < 0x80) { cp = c; i += 1; }
        else if ((c & 0xE0) == 0xC0 && i + 1 < n) { cp = ((c & 0x1F) << 6) | (s[i + 1] & 0x3F); i += 2; }
        else if ((c & 0xF0) == 0xE0 && i + 2 < n) { cp = ((c & 0x0F) << 12) | ((s[i + 1] & 0x3F) << 6) | (s[i + 2] & 0x3F); i += 3; }
        else { cp = '?'; i += 1; }
        out[o++] = (uint16_t)cp;
    }
    return o;
}

static void unescape(char *s) {
    char *o = s;
    for (; *s; s++) {
        if (*s == '%' && s[1] && s[2]) {
            char h[3] = {s[1], s[2], 0};
            *o++ = (char)strtol(h, NULL, 16);
            s += 2;
        } else *o++ = *s;
    }
    *o = 0;
}

static int any_serial;            /* 1 — подойдёт любой раздел exFAT, где есть нужный файл */
static int rw_mode;               /* 1 — подключить для записи (файл-хранилище изменений) */

static int open_vol(const char *dev, uint32_t serial, struct vol *v) {
    uint8_t b[512];
    int fd = open(dev, O_RDONLY);
    if (fd < 0) return -1;
    if (rd(fd, 0, b, 512) || memcmp(b + 3, "EXFAT   ", 8)) { close(fd); return -1; }
    uint32_t ser;
    memcpy(&ser, b + 100, 4);
    if (ser != serial && !any_serial) { close(fd); return -1; }
    /* загрузочный сектор может быть испорчен: проверить всё, из чего дальше считаются смещения */
    uint64_t vol_len;
    uint32_t fat_len, cl_count;
    memcpy(&vol_len, b + 72, 8);
    memcpy(&fat_len, b + 84, 4);
    memcpy(&cl_count, b + 92, 4);
    if (b[108] < 9 || b[108] > 12 || b[109] > 25 - b[108]) { close(fd); return -1; }  /* сектор 512–4096, кластер ≤ 32 МБ */
    v->fd = fd;
    v->bps = 1u << b[108];
    v->spc = 1u << b[109];
    memcpy(&v->fat_off, b + 80, 4);
    memcpy(&v->heap_off, b + 88, 4);
    memcpy(&v->root, b + 96, 4);
    if (cl_count == 0 || cl_count > 0xFFFFFFF5u - 2 || v->fat_off < 24 || fat_len == 0 ||
        (uint64_t)fat_len * v->bps < ((uint64_t)cl_count + 2) * 4 ||
        v->heap_off < (uint64_t)v->fat_off + fat_len ||
        (uint64_t)v->heap_off + (uint64_t)cl_count * v->spc > vol_len) { close(fd); return -1; }
    v->clmax = cl_count + 2;
    if (v->root < 2 || v->root >= v->clmax) { close(fd); return -1; }
    return 0;
}

/* Значение параметра ядра name=… из /proc/cmdline (с учётом кавычек: name="a b") */
static char *cmdline_arg(const char *name) {
    static char buf[4096];
    const char *cf = getenv("PRISMLOOP_CMDLINE");     /* для проверки */
    int f = open(cf ? cf : "/proc/cmdline", O_RDONLY);
    if (f < 0) return NULL;
    int n = read(f, buf, sizeof buf - 1);
    close(f);
    if (n <= 0) return NULL;
    buf[n] = 0;
    size_t nl = strlen(name);
    char *p = buf;
    while (*p) {
        while (*p == ' ' || *p == '\n') p++;
        char *tok = p, *out = p;
        int q = 0;
        while (*p && (q || (*p != ' ' && *p != '\n'))) {
            /* GRUB может передать кавычки как \" — обратная косая черта в путях exFAT не встречается */
            if (*p == '"') q = !q;
            else if (*p != '\\') *out++ = *p;
            p++;
        }
        int end = *p != 0;
        *out = 0;
        if (!strncmp(tok, name, nl) && tok[nl] == '=') return strdup(tok + nl + 1);
        if (end) p++;
    }
    return NULL;
}

static int lookup(struct vol *v, const char *path0, uint32_t *first, uint64_t *len, int *nofat) {
    char *path = strdup(path0), *p = path;
    uint32_t cur = v->root;
    uint64_t clen = 0;
    int cnofat = 0, isdir = 1;
    while (*p == '/') p++;
    while (*p) {
        char *slash = strchr(p, '/');
        int n = slash ? (int)(slash - p) : (int)strlen(p);
        uint16_t name[256];
        int nl = utf16(p, n, name);
        size_t dl;
        uint8_t *dbuf = read_dir(v, cur, clen, cnofat, &dl);
        uint32_t f;
        uint64_t l;
        int nf;
        if (!dbuf || !find_entry(v, dbuf, dl, name, nl, &f, &l, &nf, &isdir)) {
            free(dbuf);
            free(path);
            return -1;
        }
        free(dbuf);
        cur = f, clen = l, cnofat = nf;
        p += n;
        while (*p == '/') p++;
    }
    free(path);
    if (isdir || clen == 0) return -1;
    *first = cur, *len = clen, *nofat = cnofat;
    return 0;
}

static int verbose;                /* 1 — напечатать, что найдено на каждом разделе (для отчёта об ошибке) */

/* Проверить один раздел: exFAT ли он, какой номер тома, есть ли на нём нужный файл */
static int try_dev(const char *name, unsigned ma, unsigned mi, uint32_t serial, struct vol *v, char *devname,
                   const char *path) {
    char devp[300];
    uint8_t b[512];
    snprintf(devp, sizeof devp, "/dev/%s", name);
    if (access(devp, F_OK)) mknod(devp, S_IFBLK | 0600, makedev(ma, mi));
    int fd = open(devp, O_RDONLY);
    if (fd < 0) {
        if (verbose) fprintf(stderr, "  %-10s open: %s\n", name, strerror(errno));
        return -1;
    }
    if (rd(fd, 0, b, 512)) {
        if (verbose) fprintf(stderr, "  %-10s read: %s\n", name, strerror(errno));
        close(fd);
        return -1;
    }
    close(fd);
    if (memcmp(b + 3, "EXFAT   ", 8)) {
        if (verbose) fprintf(stderr, "  %-10s not exFAT\n", name);
        return -1;
    }
    uint32_t ser;
    memcpy(&ser, b + 100, 4);
    if (open_vol(devp, serial, v)) {
        if (verbose) fprintf(stderr, "  %-10s exFAT %04X-%04X (other volume)\n", name, ser >> 16, ser & 0xFFFF);
        return -1;
    }
    uint32_t a; uint64_t l; int c;
    if (lookup(v, path, &a, &l, &c)) {
        if (verbose) fprintf(stderr, "  %-10s exFAT %04X-%04X: %s not found\n", name, ser >> 16, ser & 0xFFFF, path);
        close(v->fd);
        return -1;
    }
    strcpy(devname, devp);
    return 0;
}

/* Найти раздел с нужным файлом: сначала по /proc/partitions, затем по /sys/class/block */
static int find_vol_with(uint32_t serial, struct vol *v, char *devname, const char *path) {
    char line[256], name[128];
    unsigned ma, mi;
    unsigned long long blocks;
    FILE *pf = fopen("/proc/partitions", "r");
    if (pf) {
        while (fgets(line, sizeof line, pf)) {
            if (sscanf(line, " %u %u %llu %127s", &ma, &mi, &blocks, name) != 4) continue;
            if ((!getenv("PRISMLOOP_TEST") && !strncmp(name, "loop", 4)) || !strncmp(name, "ram", 3)) continue;
            if (!try_dev(name, ma, mi, serial, v, devname, path)) {
                fclose(pf);
                return 0;
            }
        }
        fclose(pf);
    } else if (verbose)
        fprintf(stderr, "  /proc/partitions: %s\n", strerror(errno));
    DIR *d = opendir("/sys/class/block");
    struct dirent *e;
    if (!d) {
        if (verbose) fprintf(stderr, "  /sys/class/block: %s\n", strerror(errno));
        return -1;
    }
    while ((e = readdir(d))) {
        if (e->d_name[0] == '.' || (!getenv("PRISMLOOP_TEST") && !strncmp(e->d_name, "loop", 4)) || !strncmp(e->d_name, "ram", 3)) continue;
        char sp[300];
        snprintf(sp, sizeof sp, "/sys/class/block/%s/dev", e->d_name);
        int f = open(sp, O_RDONLY);
        if (f < 0) continue;
        int n = read(f, line, sizeof line - 1);
        close(f);
        if (n <= 0) continue;
        line[n] = 0;
        if (sscanf(line, "%u:%u", &ma, &mi) != 2) continue;
        if (!try_dev(e->d_name, ma, mi, serial, v, devname, path)) {
            closedir(d);
            return 0;
        }
    }
    closedir(d);
    return -1;
}

static void dm_init(struct dm_ioctl *h, size_t size, const char *name) {
    memset(h, 0, size);
    h->version[0] = 4;
    h->data_size = size;
    h->data_start = sizeof(struct dm_ioctl);
    strncpy(h->name, name, sizeof h->name - 1);
}

/* Файл помещается в разделе: первый кластер настоящий и кластеров не больше, чем всего на разделе */
static int extent_ok(struct vol *v, uint32_t first, uint64_t len, int nofat) {
    uint64_t csz = (uint64_t)v->spc * v->bps, need = (len + csz - 1) / csz;
    if (first < 2 || first >= v->clmax || need > (uint64_t)v->clmax - 2) return 0;
    if (nofat && (uint64_t)first + need > v->clmax) return 0;
    return 1;
}

/* Собрать виртуальный диск /dev/mapper/<name> из кусков файла. Возвращает 0 и путь в out. */
static int dm_linear(struct vol *v, const char *dev, uint32_t first, uint64_t len, const char *name, char *out) {
    struct stat st;
    if (fstat(v->fd, &st) < 0) return -1;
    unsigned ma = major(st.st_rdev), mi = minor(st.st_rdev);
    uint64_t csz = (uint64_t)v->spc * v->bps, need = (len + csz - 1) / csz;
    if (!extent_ok(v, first, len, 0)) return -1;
    /* сколько непрерывных кусков */
    size_t runs = 1;
    uint32_t c = first;
    for (uint64_t k = 1; k < need; k++) {
        uint32_t n = fat_next(v, c);
        if (n < 2 || n >= 0xFFFFFFF7) return -1;
        if (n != c + 1) runs++;
        c = n;
    }
    size_t size = sizeof(struct dm_ioctl) + runs * (sizeof(struct dm_target_spec) + 64) + 64;
    char *buf = calloc(1, size);
    if (!buf) return -1;
    struct dm_ioctl *h = (struct dm_ioctl *)buf;
    int dry = getenv("PRISMLOOP_DMDRY") != NULL;
    int ctl = dry ? -2 : open("/dev/mapper/control", O_RDWR);
    if (ctl == -1) {
        mkdir("/dev/mapper", 0755);
        mknod("/dev/mapper/control", S_IFCHR | 0600, makedev(10, 236));
        ctl = open("/dev/mapper/control", O_RDWR);
    }
    if (ctl == -1) { perror("prismloop: /dev/mapper/control"); free(buf); return -1; }
    dm_init(h, sizeof(struct dm_ioctl), name);
    if (!dry && ioctl(ctl, DM_DEV_CREATE, h) < 0) { perror("prismloop: DM_DEV_CREATE"); free(buf); close(ctl); return -1; }
    uint64_t dmdev = h->dev;

    dm_init(h, size, name);
    char *p = buf + sizeof(struct dm_ioctl);
    uint64_t sec = 0, left = (len + 511) / 512;
    uint32_t run_start = first, prev = first, count = 1;
    unsigned targets = 0;
    c = first;
    for (uint64_t k = 1; k <= need; k++) {
        uint32_t n = k < need ? fat_next(v, c) : 0;
        if (k == need || n != c + 1) {
            uint64_t bytes = (uint64_t)count * csz, nsec = bytes / 512;
            if (nsec > left) nsec = left;
            struct dm_target_spec *t = (struct dm_target_spec *)p;
            memset(t, 0, sizeof *t);
            t->sector_start = sec;
            t->length = nsec;
            strcpy(t->target_type, "linear");
            char *params = p + sizeof *t;
            int pl = sprintf(params, "%u:%u %llu", ma, mi, (unsigned long long)(cl_off(v, run_start) / 512));
            size_t step = sizeof *t + ((pl + 1 + 7) & ~7u);
            t->next = (uint32_t)step;
            p += step;
            sec += nsec;
            left -= nsec;
            targets++;
            run_start = n;
            count = 1;
        } else
            count++;
        prev = c;
        c = n;
    }
    (void)prev;
    h->target_count = targets;
    h->flags = rw_mode ? 0 : 1;                    /* DM_READONLY_FLAG */
    if (getenv("PRISMLOOP_DMDRY")) {               /* для проверки: показать таблицу и не создавать */
        char *q = buf + sizeof(struct dm_ioctl);
        for (unsigned i = 0; i < targets; i++) {
            struct dm_target_spec *t = (struct dm_target_spec *)q;
            fprintf(stderr, "dm: %llu %llu %s %s\n", (unsigned long long)t->sector_start,
                    (unsigned long long)t->length, t->target_type, q + sizeof *t);
            q += t->next;
        }
    }
    if (dry) { free(buf); strcpy(out, "/dev/dm-dry"); return 0; }
    if (ioctl(ctl, DM_TABLE_LOAD, h) < 0) {
        perror("prismloop: DM_TABLE_LOAD");
        dm_init(h, sizeof(struct dm_ioctl), name);
        ioctl(ctl, DM_DEV_REMOVE, h);
        free(buf); close(ctl); return -1;
    }
    dm_init(h, sizeof(struct dm_ioctl), name);    /* «suspend» без флага SUSPEND = включить таблицу */
    if (ioctl(ctl, DM_DEV_SUSPEND, h) < 0) {
        perror("prismloop: DM_DEV_SUSPEND");
        ioctl(ctl, DM_DEV_REMOVE, h);
        free(buf); close(ctl); return -1;
    }
    close(ctl);
    free(buf);
    /* узел /dev/dm-N: создаём сами, udev может не успеть */
    snprintf(out, 64, "/dev/dm-%u", (unsigned)minor(dmdev));
    if (access(out, F_OK)) mknod(out, S_IFBLK | 0600, (dev_t)dmdev);
    fprintf(stderr, "prismloop: %s is in %u pieces, joined as %s\n", dev, targets, out);
    return 0;
}

int main(int argc, char **argv) {
    char *a1, *a2, *a3;
    int print_only = 0;
    if (argc >= 2 && !strcmp(argv[argc - 1], "--print")) {     /* только вывести «раздел смещение» */
        print_only = 1;
        argc--;
    }
    if (argc >= 2 && !strcmp(argv[1], "--persist")) {          /* файл-хранилище из prism_persist, для записи */
        a1 = cmdline_arg("prism_uuid");
        a2 = cmdline_arg("prism_persist");
        a3 = argc >= 3 ? argv[2] : "/dev/loop6";
        if (!a1 || !a2) { fprintf(stderr, "prismloop: no prism_uuid/prism_persist\n"); return 1; }
        rw_mode = 1;
    } else if (argc == 2 && !strcmp(argv[1], "--cmdline")) {
        a1 = cmdline_arg("prism_uuid");
        a2 = cmdline_arg("prism_path");
        a3 = "/dev/loop7";
        if (!a1 || !a2) { fprintf(stderr, "prismloop: no prism_uuid/prism_path\n"); return 1; }
    } else if (argc == 3 && !strcmp(argv[1], "--cmdline")) {
        a1 = cmdline_arg("prism_uuid");
        a2 = cmdline_arg("prism_path");
        a3 = argv[2];
        if (!a1 || !a2) return 1;
    } else if (argc >= 4) {
        a1 = argv[1], a2 = argv[2], a3 = argv[3];
    } else {
        fprintf(stderr, "usage: prismloop XXXX-XXXX /path/file.iso /dev/loopN | --cmdline /dev/loopN\n");
        return 1;
    }
    argv[1] = a1, argv[2] = a2;
    char *loopdev = a3;
    unsigned hi = 0, lo = 0;
    if (sscanf(argv[1], "%4x-%4x", &hi, &lo) != 2) return 1;
    uint32_t serial = (hi << 16) | lo;
    any_serial = 0;
    char *path = strdup(argv[2]);
    unescape(path);

    struct vol v;
    char dev[300];
    int ok = -1;
    const char *force = getenv("PRISMLOOP_DEV");      /* для проверки: прямо указанный раздел */
    for (int t = 0; t < 60 && ok; t++) {              /* флешка появляется не сразу — ждём до 30 с */
        if (force) {
            ok = open_vol(force, serial, &v);
            if (!ok) strcpy(dev, force);
            else break;
        } else {
            if (t == 20) {
                fprintf(stderr, "prismloop: volume %s not found, trying any exFAT partition\n", argv[1]);
                any_serial = 1;
            }
            ok = find_vol_with(serial, &v, dev, path);
        }
        if (ok) usleep(500000);
    }
    if (ok) {
        fprintf(stderr, "prismloop: USB stick %s not found. Path: %s\n", argv[1], path);
        fprintf(stderr, "prismloop: what was found on the disks:\n");
        verbose = 1;
        any_serial = 1;
        find_vol_with(serial, &v, dev, path);
        return 2;
    }

    uint32_t cur = v.root;
    uint64_t clen = 0;
    int cnofat = 0, isdir = 1;
    char *p = path;
    while (*p == '/') p++;
    while (*p) {
        char *slash = strchr(p, '/');
        int n = slash ? (int)(slash - p) : (int)strlen(p);
        uint16_t name[256];
        int nl = utf16(p, n, name);
        size_t dl;
        uint8_t *dbuf = read_dir(&v, cur, clen, cnofat, &dl);
        uint32_t first;
        uint64_t len;
        int nofat;
        if (!dbuf || !find_entry(&v, dbuf, dl, name, nl, &first, &len, &nofat, &isdir)) {
            fprintf(stderr, "prismloop: %s not found on %s\n", path, dev);
            return 3;
        }
        free(dbuf);
        cur = first, clen = len, cnofat = nofat;
        p += n;
        while (*p == '/') p++;
    }
    if (isdir || clen == 0 || !extent_ok(&v, cur, clen, cnofat)) return 3;

    /* Файл должен лежать подряд: loop умеет только одно смещение */
    uint64_t csz = (uint64_t)v.spc * v.bps, need = (clen + csz - 1) / csz;
    if (!cnofat) {
        uint32_t c = cur;
        for (uint64_t k = 1; k < need; k++) {
            uint32_t n = fat_next(&v, c);
            if (n != c + 1) {
                char dmp[64];
                if (!dm_linear(&v, dev, cur, clen, rw_mode ? "prismrw" : "prismiso", dmp)) {
                    printf(rw_mode ? "%s\n" : "%s 0\n", dmp);
                    return 0;
                }
                fprintf(stderr, "prismloop: %s is fragmented\n", path);
                return 4;
            }
            c = n;
        }
    }
    uint64_t off = cl_off(&v, cur);
    if (print_only) {
        printf("%s %llu\n", dev, (unsigned long long)off);
        return 0;
    }

    int lfd = open(loopdev, O_RDWR);
    if (lfd < 0) {
        unsigned n = 7;
        sscanf(loopdev, "/dev/loop%u", &n);
        mknod(loopdev, S_IFBLK | 0600, makedev(7, n));
        lfd = open(loopdev, O_RDWR);
    }
    if (lfd < 0) { perror("prismloop: loop"); return 5; }
    int bfd = v.fd;
    if (rw_mode) {                                  /* для записи нужен раздел, открытый на запись */
        bfd = open(dev, O_RDWR);
        if (bfd < 0) { perror("prismloop: open rw"); return 5; }
    }
    if (ioctl(lfd, LOOP_SET_FD, bfd) < 0) { perror("prismloop: LOOP_SET_FD"); return 5; }
    struct loop_info64 li;
    memset(&li, 0, sizeof li);
    li.lo_offset = off;
    li.lo_sizelimit = clen;
    strncpy((char *)li.lo_file_name, path, 63);
    if (ioctl(lfd, LOOP_SET_STATUS64, &li) < 0) {
        perror("prismloop: LOOP_SET_STATUS64");
        ioctl(lfd, LOOP_CLR_FD, 0);
        return 5;
    }
    if (rw_mode)
        printf("%s\n", loopdev);
    else
        printf("prismloop: %s -> %s (offset %llu, %llu bytes)\n", path, loopdev,
               (unsigned long long)off, (unsigned long long)clen);
    return 0;
}
