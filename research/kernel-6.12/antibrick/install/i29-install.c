// SPDX-License-Identifier: GPL-2.0-only
/*
 * i29-install: puts the boot guard, the rescue system and Linux 6.x on an i29 that runs the factory system.
 *
 *   i29-install check <image> <sha256>           checks everything, writes nothing
 *   i29-install write <image> <sha256> ERASE     installs. All settings are lost, the router restarts by itself
 *
 * Runs from /tmp, as one static program without any library: the system under it is being erased. It opens the MTD
 * partitions kernel, rootfs and rootfs_data only, so U-Boot and the calibration cannot be reached by mistake.
 * The order of the writes is in core.c.
 */
#include "core.h"

/* ---- Linux, MIPS o32, without libc ------------------------------------------------------------------------------ */
typedef long sl;
static sl sys(sl nr, sl a, sl b, sl c, sl d, sl e, sl f)
{
	register sl v0 __asm__("$2") = nr;
	register sl a0 __asm__("$4") = a;
	register sl a1 __asm__("$5") = b;
	register sl a2 __asm__("$6") = c;
	register sl a3 __asm__("$7") = d;

	__asm__ volatile("addiu $29, $29, -32\n\tsw %5, 16($29)\n\tsw %6, 20($29)\n\tsyscall\n\taddiu $29, $29, 32"
			 : "+r"(v0), "+r"(a3)
			 : "r"(a0), "r"(a1), "r"(a2), "r"(e), "r"(f)
			 : "$1", "$3", "$8", "$9", "$10", "$11", "$12", "$13", "$14", "$15", "$24", "$25", "hi", "lo", "memory");
	return a3 ? -v0 : v0;
}
#define S3(n, a, b, c)	sys(n, (sl)(a), (sl)(b), (sl)(c), 0, 0, 0)
enum { NR_exit = 4001, NR_fork = 4002, NR_read = 4003, NR_write = 4004, NR_open = 4005, NR_close = 4006, NR_lseek = 4019, NR_getpid = 4020, NR_mount = 4021,
       NR_getuid = 4024, NR_sync = 4036, NR_kill = 4037, NR_ioctl = 4054, NR_setsid = 4066, NR_reboot = 4088, NR_mmap = 4090,
       NR_waitpid = 4007, NR_mlockall = 4156, NR_nanosleep = 4166, NR_getdents64 = 4219, NR_uname = 4122 };
#define MEMGETINFO	0x40204d01
#define MEMERASE	0x80084d02
#define MS_RDONLY	1
#define MS_REMOUNT	32

void *memcpy(void *d, const void *s, unsigned long n) { u8 *p = d; const u8 *q = s; while (n--) *p++ = *q++; return d; }
void *memset(void *d, int c, unsigned long n) { u8 *p = d; while (n--) *p++ = (u8)c; return d; }
static u32 len_of(const char *s) { u32 n = 0; while (s[n]) n++; return n; }
static int eq(const char *a, const char *b) { while (*a && *a == *b) a++, b++; return *a == *b; }
static void out(const char *s) { S3(NR_write, 1, s, len_of(s)); }
static void line(const char *a, const char *b) { out(a); out(b); out("\n"); }
static void quit(int rc) { for (;;) S3(NR_exit, rc, 0, 0); }
static void die(const char *a, const char *b) { out("i29-install: "); line(a, b); out("Nothing was written.\n"); quit(1); }

static void *pages(u32 n)
{
	sl p = sys(NR_mmap, 0, n, 3, 0x0802, -1, 0);	/* private, anonymous */

	if (p < 0 && p > -4096)
		die("not enough memory", "");
	return (void *)p;
}

static int slurp(const char *path, char *buf, u32 room)
{
	sl fd = S3(NR_open, path, 0, 0), n, got = 0;

	if (fd < 0)
		return -1;
	while ((u32)got < room - 1 && (n = S3(NR_read, fd, buf + got, room - 1 - got)) > 0)
		got += n;
	S3(NR_close, fd, 0, 0);
	buf[got] = 0;
	return (int)got;
}

static char *cat3(char *to, const char *a, const char *b, const char *c)
{
	char *p = to;

	while (*a) *p++ = *a++;
	while (*b) *p++ = *b++;
	while (*c) *p++ = *c++;
	*p = 0;
	return to;
}

/* ---- SHA-256 ------------------------------------------------------------------------------------------------------ */
static const u32 K[64] = {
	0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74,
	0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d,
	0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e,
	0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5,
	0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2 };
#define ROR(x, n) ((x) >> (n) | (x) << (32 - (n)))

static void sha_block(u32 *h, const u8 *p)
{
	u32 w[64], v[8], i, t1, t2;

	for (i = 0; i < 16; i++)
		w[i] = (u32)p[4 * i] << 24 | (u32)p[4 * i + 1] << 16 | (u32)p[4 * i + 2] << 8 | p[4 * i + 3];
	for (; i < 64; i++)
		w[i] = w[i - 16] + w[i - 7] + (ROR(w[i - 15], 7) ^ ROR(w[i - 15], 18) ^ w[i - 15] >> 3) + (ROR(w[i - 2], 17) ^ ROR(w[i - 2], 19) ^ w[i - 2] >> 10);
	for (i = 0; i < 8; i++)
		v[i] = h[i];
	for (i = 0; i < 64; i++) {
		t1 = v[7] + (ROR(v[4], 6) ^ ROR(v[4], 11) ^ ROR(v[4], 25)) + ((v[4] & v[5]) ^ (~v[4] & v[6])) + K[i] + w[i];
		t2 = (ROR(v[0], 2) ^ ROR(v[0], 13) ^ ROR(v[0], 22)) + ((v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]));
		v[7] = v[6], v[6] = v[5], v[5] = v[4], v[4] = v[3] + t1, v[3] = v[2], v[2] = v[1], v[1] = v[0], v[0] = t1 + t2;
	}
	for (i = 0; i < 8; i++)
		h[i] += v[i];
}

static const char *sha256(const u8 *p, u32 n)
{
	static char hex[65];
	u32 h[8] = { 0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19 }, i, left = n;
	u8 last[128];

	for (; left >= 64; left -= 64, p += 64)
		sha_block(h, p);
	memset(last, 0, sizeof(last));
	memcpy(last, p, left);
	last[left] = 0x80;
	i = left < 56 ? 64 : 128;
	last[i - 5] = (u8)(n >> 29), last[i - 4] = (u8)(n >> 21), last[i - 3] = (u8)(n >> 13), last[i - 2] = (u8)(n >> 5), last[i - 1] = (u8)(n << 3);
	sha_block(h, last);
	if (i == 128)
		sha_block(h, last + 64);
	for (i = 0; i < 64; i++)
		hex[i] = "0123456789abcdef"[h[i / 8] >> (28 - 4 * (i % 8)) & 15];
	return hex;
}

/* ---- flash -------------------------------------------------------------------------------------------------------- */
static const struct part { const char *name; u32 off, size, from, to; int writable; } parts[] = {
	/* factory partitions; from..to: the range used through each one. rootfs_data overlaps the end of rootfs */
	{ "uboot", 0x000000, 0x080000, 0, 0, 0 },
	{ "calibration", 0x0c0000, 0x040000, 0, 0, 0 },
	{ "kernel", 0x100000, 0x200000, 0x100000, 0x300000, 1 },
	{ "rootfs", 0x300000, 0xc00000, 0x300000, 0xd00000, 1 },
	{ "rootfs_data", 0xd00000, 0x300000, 0xd00000, 0x1000000, 1 },
};
#define PARTS	5
static int fds[PARTS];

static const struct part *at(u32 off, u32 n, int *fd)
{
	int i;

	for (i = 0; i < PARTS; i++)
		if (off >= parts[i].from && off + n <= parts[i].to) {
			*fd = fds[i];
			return &parts[i];
		}
	return 0;
}

static int fl_read(void *ctx, u32 off, void *buf, u32 n)
{
	int fd;
	const struct part *p = at(off, n, &fd);
	u32 got = 0;
	sl r;

	(void)ctx;
	if (!p || S3(NR_lseek, fd, off - p->off, 0) < 0)
		return -1;
	while (got < n && (r = S3(NR_read, fd, (u8 *)buf + got, n - got)) > 0)
		got += (u32)r;
	return got == n ? 0 : -1;
}

/* The flash of the virtual machine is a disk with a write cache; a real one has none. */
#ifdef TEST_DISK
#define SETTLE() S3(NR_sync, 0, 0, 0)
#else
#define SETTLE() ((void)0)
#endif

static int fl_erase(void *ctx, u32 off)
{
	int fd;
	const struct part *p = at(off, BLOCK, &fd);
	u32 e[2];

	(void)ctx;
	if (!p)
		return -1;
	e[0] = off - p->off;
	e[1] = BLOCK;
	if (S3(NR_ioctl, fd, MEMERASE, e) < 0)
		return -1;
	SETTLE();
	return 0;
}

static int fl_write(void *ctx, u32 off, const void *buf, u32 n)
{
	int fd;
	const struct part *p = at(off, n, &fd);
	u32 put = 0;
	sl r;

	(void)ctx;
	if (!p || S3(NR_lseek, fd, off - p->off, 0) < 0)
		return -1;
	while (put < n && (r = S3(NR_write, fd, (const u8 *)buf + put, n - put)) > 0)
		put += (u32)r;
	SETTLE();
	return put == n ? 0 : -1;
}

static void fl_say(void *ctx, const char *text) { (void)ctx; line("", text); }

static u32 hexnum(const char *s)
{
	u32 v = 0;

	for (;; s++) {
		if (*s >= '0' && *s <= '9') v = v << 4 | (u32)(*s - '0');
		else if (*s >= 'a' && *s <= 'f') v = v << 4 | (u32)(*s - 'a' + 10);
		else return v;
	}
}

/* /proc/mtd: `mtd5: 00200000 00010000 "kernel"`. Every size, offset and block size must be the factory one. */
static void open_parts(int writing)
{
	static char mtd[2048], path[64], num[4], val[32];
	u32 info[8];
	int i;

	if (slurp("/proc/mtd", mtd, sizeof(mtd)) < 0)
		die("cannot read /proc/mtd", "");
	for (i = 0; i < PARTS; i++) {
		char *l = mtd, *q, *e;
		int found = 0;

		for (; *l; l = *e ? e + 1 : e) {
			for (e = l; *e && *e != '\n'; e++)
				;
			for (q = l; q < e && *q != '"'; q++)
				;
			if (q == e || e[-1] != '"')
				continue;
			if (len_of(parts[i].name) == (u32)(e - q - 2) && !found) {
				u32 k;

				for (k = 0; k < (u32)(e - q - 2) && q[1 + k] == parts[i].name[k]; k++)
					;
				if (k != (u32)(e - q - 2))
					continue;
				found = 1;
				for (k = 0; k < 3 && l[3 + k] >= '0' && l[3 + k] <= '9'; k++)
					num[k] = l[3 + k];
				num[k] = 0;
				for (q = l; *q != ' '; q++)
					;
				if (hexnum(q + 1) != parts[i].size || hexnum(q + 10) != BLOCK)
					die("not the factory flash layout: ", parts[i].name);
			}
		}
		if (!found)
			die("partition not found: ", parts[i].name);
		/* decimal text of the offset, when the kernel gives it */
		if (slurp(cat3(path, "/sys/class/mtd/mtd", num, "/offset"), val, sizeof(val)) > 0) {
			u32 v = 0;

			for (q = val; *q >= '0' && *q <= '9'; q++)
				v = v * 10 + (u32)(*q - '0');
			if (v != parts[i].off)
				die("partition at another place: ", parts[i].name);
		}
		cat3(path, "/dev/mtd", num, "");
		if (S3(NR_open, path, 0, 0) < 0)
			cat3(path, "/dev/mtd", num, "ro");
		fds[i] = (int)S3(NR_open, path, writing && parts[i].writable ? 2 : 0, 0);
		if (fds[i] < 0 || S3(NR_ioctl, fds[i], MEMGETINFO, info) < 0 || info[2] != parts[i].size || info[3] != BLOCK)
			die("cannot open partition ", parts[i].name);
	}
}

/* ---- checks -------------------------------------------------------------------------------------------------------- */
#ifndef UBOOT_SHA256
#define UBOOT_SHA256 "b73429de9a51c2d5dbfea75162a032ce4cccea0a2a8d67b6968c9ea463d32117"
#endif

static const u8 *load_all(const char *path, const char *sum, u32 *size)
{
	sl fd = S3(NR_open, path, 0, 0), n, map;
	const u8 *img;
	u32 len, i;
	u8 *ub;
	const char *bad;

	if (fd < 0)
		die("cannot open ", path);
	/* Mapped, not copied: /tmp is RAM already, and the router has little of it. */
	n = S3(NR_lseek, fd, 0, 2);
	if (n < (sl)IMG_MIN || n > (sl)IMG_MAX)
		die("bad image: ", "wrong size");
	*size = len = (u32)n;
	map = sys(NR_mmap, 0, len, 1, 2, fd, 0);
	if (map < 0 && map > -4096)
		die("not enough memory", "");
	img = (const u8 *)map;
	ub = pages(0x80000);
	if (!eq(sha256(img, len), sum))
		die("the image does not have this SHA-256: copy it again", "");
	bad = install_check_image(img, len);
	if (bad)
		die("bad image: ", bad);
	line("image: good, SHA-256 ", sum);
	for (i = 0; i < 0x80000; i += n)
		if ((n = S3(NR_read, fds[0], ub + i, 0x80000 - i)) <= 0)
			die("cannot read U-Boot", "");
	if (!eq(sha256(ub, 0x80000), UBOOT_SHA256))
		die("another U-Boot: the guard was not written for it", "");
	out("U-Boot: the one the guard knows\n");
	if (S3(NR_read, fds[1], ub, 2) != 2 || ub[0] != 0x1f || ub[1] != 0x8b)
		die("the calibration partition does not look right", "");
	out("calibration: present\n");
	return img;
}

static char *decimal(char *to, int v)
{
	char t[12];
	int n = 0, k = 0;

	do t[n++] = (char)('0' + v % 10); while (v /= 10);
	while (n) to[k++] = t[--n];
	to[k] = 0;
	return to;
}

/* This program and the SSH session that started it, up to init: they show our messages. */
static int kept[16], n_kept;

static void keep_session(int pid)
{
	static char path[64], num[12], txt[512];

	while (pid > 1 && n_kept < 16) {
		char *p;

		kept[n_kept++] = pid;
		if (slurp(cat3(path, "/proc/", decimal(num, pid), "/stat"), txt, sizeof(txt)) <= 0)
			return;
		for (p = txt + len_of(txt); p > txt && *p != ')'; p--)	/* the name may hold anything */
			;
		for (pid = 0, p += 4; *p >= '0' && *p <= '9'; p++)	/* ") S 123" */
			pid = pid * 10 + *p - '0';
	}
}

static int is_kept(int pid)
{
	int i;

	for (i = 0; i < n_kept; i++)
		if (kept[i] == pid)
			return 1;
	return 0;
}

static int is_jffs2_thread(const char *stat)	/* "85 (jffs2_gcd_mtd7) S ..." */
{
	const char *want = "(jffs2_gcd";

	while (*stat && *stat != '(')
		stat++;
	while (*want && *stat == *want)
		stat++, want++;
	return !*want;
}

/* Kills every program but ours, or, when asked, the thread of JFFS2. Returns how many it found. */
static int kill_all(int jffs2)
{
	static u8 ents[4096];
	static char path[64], txt[256], num[12];
	sl me = S3(NR_getpid, 0, 0, 0), fd = S3(NR_open, "/proc", 0x10000, 0), n;
	int found = 0;

	while ((n = S3(NR_getdents64, fd, ents, sizeof(ents))) > 0) {
		u8 *d;

		for (d = ents; d < ents + n; d += (u32)d[16] << 8 | d[17]) {
			const char *name = (const char *)d + 19;
			int pid = 0, k, kernel;

			for (k = 0; name[k] >= '0' && name[k] <= '9' && k < 10; k++)
				pid = pid * 10 + name[k] - '0', num[k] = name[k];
			num[k] = 0;
			if (name[k] || pid <= 1 || pid == me || is_kept(pid))
				continue;
			kernel = slurp(cat3(path, "/proc/", num, "/cmdline"), txt, sizeof(txt)) <= 0;
			if (kernel != jffs2 || (jffs2 && (slurp(cat3(path, "/proc/", num, "/stat"), txt, sizeof(txt)) <= 0 || !is_jffs2_thread(txt))))
				continue;
			found++;
			S3(NR_kill, pid, 9, 0);
		}
	}
	S3(NR_close, fd, 0, 0);
	return found;
}

/*
 * Everything that may write to the flash must be gone: programs first, then the garbage collector of JFFS2.
 * Read-only is the clean way. Linux can refuse it for /overlay while the root file system is mounted over it (it does on 6.12,
 * test_install_tenda_vm.py). Then: the root, the only way to /overlay for a program, is read-only; no program is left;
 * and the thread of JFFS2, the last one that writes by itself, is stopped. It ends when it gets SIGKILL.
 */
static void quiet_system(void)
{
	struct { sl s, ns; } pause = { 0, 300000000 };
	sl r = -1, root = -1;
	int round;

	for (round = 0; round < 10 && r < 0; round++) {
		kill_all(0);
		sys(NR_nanosleep, (sl)&pause, 0, 0, 0, 0, 0);
		S3(NR_sync, 0, 0, 0);
		root = sys(NR_mount, (sl)"", (sl)"/", 0, MS_REMOUNT | MS_RDONLY, 0, 0);
		r = sys(NR_mount, (sl)"", (sl)"/overlay", 0, MS_REMOUNT | MS_RDONLY, 0, 0);
	}
	for (round = 0; round < 10 && r < 0 && root >= 0; round++) {
		kill_all(0);
		S3(NR_sync, 0, 0, 0);
		if (!kill_all(1))
			r = 0;
		sys(NR_nanosleep, (sl)&pause, 0, 0, 0, 0, 0);
	}
	if (r < 0)
		die("/overlay is still in use and cannot be made read-only: try again, or restart the router first", "");
}

static u32 child_stack_guard;	/* keeps .bss from being empty */

void run(sl *sp)
{
	int argc = (int)sp[0];
	char **argv = (char **)(sp + 1);
	static const struct flash_ops ops = { fl_read, fl_erase, fl_write, fl_say, 0 };
	const u8 *img;
	u8 *buf;
	u32 len;
	sl pid;
	int writing, rc;

	child_stack_guard = 1;
	writing = argc == 5 && eq(argv[1], "write") && eq(argv[4], "ERASE");
	if (!writing && !(argc == 4 && eq(argv[1], "check"))) {
		out("usage: i29-install check <image> <sha256>\n       i29-install write <image> <sha256> ERASE\n");
		quit(2);
	}
	if (S3(NR_getuid, 0, 0, 0))
		die("run it as root", "");
	open_parts(writing);
	buf = pages(2 * BLOCK);
	img = load_all(argv[2], argv[3], &len);
	if (!writing) {
		out("Check passed. Nothing was written.\n");
		quit(0);
	}
	if (S3(NR_mlockall, 3, 0, 0) < 0)
		die("cannot keep the program in memory", "");
	keep_session((int)S3(NR_getpid, 0, 0, 0));
	pid = S3(NR_fork, 0, 0, 0);
	if (pid < 0)
		die("cannot start", "");
	if (pid) {		/* stays only to keep the session open; the work goes on without it */
		static int status;

		while (S3(NR_waitpid, pid, &status, 0) == -4)
			;
		quit(status >> 8 & 255);
	}
	S3(NR_setsid, 0, 0, 0);
	S3(NR_mlockall, 3, 0, 0);	/* not inherited */
	out("Stopping the programs of the router. The Wi-Fi goes down now.\n");
	quiet_system();
	rc = install_run(&ops, img, len, buf);
	switch (rc) {
	case INSTALL_OK:
		out("Installed. The router restarts.\n");
		break;
	case INSTALL_RESCUE:
		out("The main system could not be written. The router restarts in the rescue system.\n");
		break;
	case INSTALL_UNCHANGED:
		out("Stopped: the factory system was not touched and still starts, with lost settings. Restore your backup.\n");
		quit(1);
		break;
	default:
		out("THE FLASH REFUSES THE FIRST BLOCK. DO NOT RESTART THE ROUTER, do not cut the power: run the same command again.\n");
		quit(3);
	}
	{
		struct { sl s, ns; } two = { 2, 0 };

		sys(NR_nanosleep, (sl)&two, 0, 0, 0, 0, 0);
	}
	S3(NR_sync, 0, 0, 0);
	S3(NR_reboot, 0xfee1dead, 672274793, 0x01234567);
	quit(0);
}

__asm__(".section .text.start,\"ax\"\n.globl __start\n.set noreorder\n__start:\n\tmove $4, $29\n\tli $8, -8\n\tand $29, $29, $8\n\tla $25, run\n\tjalr $25\n\taddiu $29, $29, -32\n.set reorder\n.text");
