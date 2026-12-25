#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The real grx500-gswip.c on simulated registers, on the PC: pause frames, the file "switches", the counters of the ports, and the
registers of the tables, that the real grx500-pae.c uses too.
Needs a C compiler.

Usage: test_gswip.py PORT/target/linux/lantiq/files        (the port with the patches of ../). Called by run.sh.
Does not prove: that the switch does what the vendor's header says of these bits. That port 15 does not count what the CPU
sends is read on the i29 (HW_FINDINGS 40); that the table of the redirected frames does is read in the vendor's driver.
"""
import os
import subprocess
import sys
import tempfile

FILES = os.path.abspath(sys.argv[1])
SRC = [os.path.join(FILES, "drivers", "net", "ethernet", n) for n in ("grx500-gswip.c", "grx500-pae.c")]

KERNEL = r"""
#include <setjmp.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef int16_t s16; typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;
#define __iomem
#define BIT(n) (1ul << (n))
#define GENMASK(h, l) (((1ul << ((h) - (l) + 1)) - 1) << (l))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define min_t(t, a, b) ((t)(a) < (t)(b) ? (t)(a) : (t)(b))
#define max_t(t, a, b) ((t)(a) > (t)(b) ? (t)(a) : (t)(b))
#define ENOENT 2
#define ENOMEM 12
#define ENODEV 19
#define EINVAL 22
#define ENOSPC 28
#define EOPNOTSUPP 95
#define ETIMEDOUT 110
#define ETH_GSTRING_LEN 32
#define ETH_ALEN 6
#define ETH_HLEN 14
#define ETH_FCS_LEN 4
#define ETH_DATA_LEN 1500
#define VLAN_HLEN 4
#define SPEED_UNKNOWN -1
#define SPEED_100 100
#define SPEED_1000 1000
#define DUPLEX_FULL 1
#define DUPLEX_UNKNOWN 0xff
#define EXPORT_SYMBOL_GPL(x)
#define MODULE_LICENSE(x)
#define MODULE_DESCRIPTION(x)
#define dev_info(d, ...)
#define rmb()
#define wmb()
#define __aligned(n) __attribute__((aligned(n)))
#define GFP_KERNEL 0
#define ERR_PTR(e) ((void *)(long)(e))
#define kzalloc(size, how) calloc(1, size)
#define kfree free
#define ether_addr_copy(to, from) memcpy(to, from, ETH_ALEN)
#define ether_addr_equal(a, b) (!memcmp(a, b, ETH_ALEN))
struct mutex { int held; };
#define DEFINE_MUTEX(m) struct mutex m
#define mutex_init(m) ((m)->held = 0)
static bool other;		/* another program has its turn: it waits for a lock that is taken */
static jmp_buf waits;
static void mutex_lock(struct mutex *m)
{
	if (m->held && other)
		longjmp(waits, 1);
	if (m->held++)
		printf("FAIL a lock is taken twice\n");
}
static void mutex_unlock(struct mutex *m) { m->held--; }
static void mutex_leave(struct mutex **m) { mutex_unlock(*m); }
#define guard(kind) guard_##kind
#define guard_mutex(m) struct mutex *held_ __attribute__((cleanup(mutex_leave))) = (m); mutex_lock(held_)
struct device_node { bool right; };
struct device { struct device_node *of_node; };
struct mii_bus { void *priv; struct device *parent; };
static bool of_property_read_bool(struct device_node *n, const char *name) { return n->right; }
#define read_poll_timeout(op, val, cond, a, b, c, args...) ({ int n_ = 100; do (val) = op(args); while (!(cond) && --n_); (cond) ? 0 : -ETIMEDOUT; })
static int sysfs_emit_at(char *buf, int at, const char *f, ...) { va_list a; int n; va_start(a, f); n = vsnprintf(buf + at, 4096 - at, f, a); va_end(a); return n; }

/* The registers of both switches, and the tables behind 0xd40 to 0xd46 */
static u32 regs[2][0x1000], writes;
static u16 table[2][4][0x400][5];
/*
 * The counters behind 0x042 to 0x045: [table][counter]. Ports 8 to 15 have the tables 16 to 23, and the frames with the
 * mark "redirect" have the table 0x18 of the right switch. That one is asked for in three steps, or it answers with what
 * was asked before, and "lies" of each 15 answers are wrong even so.
 */
static u32 counters[2][32][64], asked, answers, lies, rising;
static int silent_in = -1;	/* so many answers of that table are left; -1: it always answers */
static void counter_read(int side, u32 val)
{
	static const u32 wrong[] = { 0, ~0u, 77, 1 << 31, 3, 0x12345678 };
	u32 *r = regs[side], table = val & 0x1f, got;

	if (!(val & 0x8000)) {		/* taken back: the next one is good */
		asked = val;
		return;
	}
	if (!silent_in)
		return;
	got = counters[side][table][r[0x044] & 63];
	if (table == 0x18) {
		silent_in -= silent_in > 0;
		if (asked != table || (answers++ * 7) % 15 < lies)
			got = wrong[answers % 6];
		counters[side][table][r[0x044] & 63] += rising;
	}
	asked = val;
	r[0x042] = got >> 16;
	r[0x043] = got & 0xffff;
	r[0x045] = val & ~0x8000;	/* done */
}

/*
 * The tables behind 0x42a to 0x44f of the right switch: their number and "go" are written last, to 0x44f, or to 0x46d for those of
 * the PAE. A table that is read overwrites all the registers. rows[] is that of the addresses.
 */
static struct mutex *tables;
static u32 rows[64][10], alone, step, steps;
static void turn(void);
static bool of_tables(u32 at) { return (at >= 0x42a && at <= 0x44f) || at == 0x46d; }
static void table_go(u32 *r, u32 val)
{
	u32 number = val & 0x1f, *row = rows[r[0x44e] & 63];

	if (number == 0x0b && val & 0x20) {
		memcpy(row, r + 0x444, 10 * sizeof(*row));
	} else if (!(val & 0x20)) {
		memset(r + 0x42a, number, 0x44e - 0x42a);
		if (number == 0x0b)
			memcpy(r + 0x444, row, 10 * sizeof(*row));
		if (number == 0x0f) {
			r[0x447 - 12] = 0x1200 | (r[0x44e] & 0xff);
			r[0x43c - 9] = 0x900 | (r[0x44e] & 0xff);
		}
	}
}

static u32 __raw_readl(const void *p)
{
	u32 at = (const u32 *)p - regs[1];

	alone += tables && of_tables(at) && !tables->held;
	return *(const u32 *)p;
}

static void __raw_writel(u32 val, void *p)
{
	u32 side = (u32 *)p >= regs[1], at = (u32 *)p - regs[side], i, *r = regs[side];

	if (tables && of_tables(at)) {
		alone += !tables->held;
		if (!other && step && ++steps == step)
			turn();
		r[at] = val & ~0x8000;
		if ((at == 0x44f || at == 0x46d) && val & 0x8000)
			table_go(r, val);
		return;
	}
	r[at] = val;
	if (at == 0x045) {
		counter_read(side, val);
		return;
	}
	if (at != 0xd46) {
		writes += at < 0xd40 || at > 0xd45;
		return;
	}
	for (i = 0; val & 0x8000 && i < 5; i++) {
		u16 *cell = &table[side][val & 3][r[0xd45] & 0x3ff][4 - i];

		if (val & 0x20)
			*cell = r[0xd40 + i];
		else
			r[0xd40 + i] = *cell;
	}
	r[at] = val & ~0x8000;		/* done */
}
"""

TEST = r"""
static int bad;
#define CHECK(c) do { bool ok_ = (c); printf("%s %s\n", ok_ ? "ok  " : "FAIL", #c); bad += !ok_; } while (0)

static int stat(const char *name)
{
	int i;

	for (i = 0; i < GRX500_GSWIP_RMON_STATS; i++)
		if (!strcmp(grx500_gswip_rmon_names[i], name))
			return i;
	return -1;
}

/* What each port has seen, and what lan0 has sent: the CPU's frames have a table of their own */
static void test_counters(struct mii_bus *bus)
{
	u64 st[GRX500_GSWIP_RMON_STATS];
	u32 redirect[4], *lan0 = counters[1][15 + 8], *marked = counters[1][0x18], i, bad_;
	int sent = stat("gswip_tx_redirect"), lost = stat("gswip_tx_redirect_drop");

	counters[0][5][0x06] = 111;			/* lan1, sent */
	counters[1][15][0x23] = 9999;			/* no port has this table, */
	counters[0][0x18][4] = counters[0][0x18][5] = 9999;	/* and this one is not in the left switch */
	lan0[0x23] = 4000000000u; lan0[0x1f] = 20; lan0[0x10] = 24;
	marked[0] = 1; marked[1] = 2; marked[4] = 3000000000u; marked[5] = 24;
	CHECK(sent > 0 && lost > 0);
	CHECK(!grx500_gswip_get_rmon_stats(&bus[1], true, 15, st));
	CHECK(st[stat("gswip_rx_unicast")] == 4000000000u && st[stat("gswip_rx_broadcast")] == 20 && st[stat("gswip_tx_drop")] == 24);
	CHECK(!st[stat("gswip_tx_unicast")] && st[sent] == 3000000000u && st[lost] == 24);
	CHECK(!grx500_gswip_get_rmon_stats(&bus[0], false, 5, st) && st[stat("gswip_tx_unicast")] == 111 && !st[sent] && !st[lost]);
	CHECK(!grx500_gswip_get_rmon_stats(&bus[1], true, 0, st) && !st[sent] && !st[lost]);

	/* Up to 7 wrong answers of 15: the right value comes out all the same, wherever the wrong ones fall */
	for (lies = 1, bad_ = 0; lies <= 7; lies++)
		for (i = 0; i < 100; i++) {
			answers = i;
			bad_ += grx500_gswip_get_rmon_stats(&bus[1], true, 15, st) || st[sent] != 3000000000u || st[lost] != 24;
			answers = i;
			bad_ += grx500_gswip_get_rmon_redirect(&bus[1], redirect) || redirect[0] != 1 || redirect[1] != 2 ||
				redirect[2] != 3000000000u || redirect[3] != 24;
		}
	CHECK(!bad_);
	lies = 0;

	/* It goes on counting while it is read */
	rising = 40;
	i = marked[4];
	CHECK(!grx500_gswip_get_rmon_stats(&bus[1], true, 15, st) && st[sent] > i && st[sent] < marked[4]);
	rising = 0;

	/* A switch that no longer answers, from the start or after some answers: an error, no endless wait, nothing stays locked */
	for (i = 0, bad_ = 0; i < 4 * 2 * GRX500_GSWIP_REDIRECT_READS; i += 5) {	/* each reading asks twice */
		silent_in = i / 2;							/* two counters here, four below */
		bad_ += grx500_gswip_get_rmon_stats(&bus[1], true, 15, st) != -ETIMEDOUT || grx500_gswip_bm_lock.held;
		regs[1][0x045] = 0;
		silent_in = i;
		bad_ += grx500_gswip_get_rmon_redirect(&bus[1], redirect) != -ETIMEDOUT || grx500_gswip_bm_lock.held;
		regs[1][0x045] = 0;
	}
	silent_in = -1;
	CHECK(!bad_ && !grx500_gswip_get_rmon_stats(&bus[1], true, 15, st) && st[sent] == marked[4]);
	CHECK(grx500_gswip_get_rmon_redirect(&bus[0], redirect) == -EINVAL);	/* the left switch has no such table */
}

/* What tools/hwtest reads in the file "status", while the shortcut between the cables writes an address in the same switch */
static struct grx500_pae_ctx *pae;
static bool waited, wrong_status;
static void status(void)
{
	u32 ctrl0, ctrl1, rules;
	u16 key, val;
	bool valid;

	grx500_pae_debug_regs(pae, &ctrl0, &ctrl1, &rules, &key, &val, &valid);
	wrong_status |= key != 0x1200 || val != 0x900;
}

static void turn(void)
{
	other = true;
	if (!setjmp(waits)) {
		status();
	} else {	/* it still waits: it goes on when the lock is free */
		waited = true;
		pae->lock.held = 0;
	}
	other = false;
}

static void test_tables(struct mii_bus *bus)
{
	struct grx500_gswip_pce_entry mac, back;
	struct grx500_pae_flow flow = { .mode = GRX500_PAE_MODE_NAPT, .use_src_mac = true, .use_dst_mac = true, .pppoe_en = true };
	int i, wrong = 0, places = 0;
	u16 session, second;
	bool hit;
	u32 packets;

	tables = &grx500_gswip_pce_lock;
	pae = grx500_pae_init(&bus[1]);
	CHECK((long)pae > 0 && !grx500_pae_session_add(pae, &flow, &session) && !grx500_pae_session_add(pae, &flow, &second));
	CHECK(!grx500_pae_session_hit_stats(pae, session, true, &hit, &packets));
	CHECK(!grx500_pae_session_del(pae, second) && !grx500_pae_session_del(pae, session));
	status();
	memset(&mac, 0, sizeof(mac));
	mac.index = 3; mac.table = GRX500_PCE_TBL_MAC_BRIDGE; mac.valid = true; mac.mask = 0xaa;
	for (i = 0; i < 4; i++)
		mac.key[i] = 0x5800 + i;
	for (i = 0; i < 5; i++)
		mac.val[i] = 0x7700 + i;
	CHECK(!grx500_gswip_pce_write(&bus[1], true, &mac));
	CHECK(!alone && !grx500_gswip_pce_lock.held && !pae->lock.held);	/* no register of the tables without the lock */

	/* The other program comes at each place of a write, then of a read */
	for (step = 1; step < 40; step++) {
		memset(rows, 0, sizeof(rows));
		memset(&back, 0, sizeof(back));
		back.index = mac.index; back.table = mac.table;
		steps = 0; waited = false;
		wrong += grx500_gswip_pce_write(&bus[1], true, &mac) || grx500_gswip_pce_read(&bus[1], true, &back);
		wrong += memcmp(back.key, mac.key, sizeof(mac.key)) || memcmp(back.val, mac.val, sizeof(mac.val)) || back.mask != mac.mask;
		places += waited;
		for (i = 0; i < 64; i++)
			wrong += i != mac.index && rows[i][0];
	}
	CHECK(!wrong && places > 10);
	CHECK(!wrong_status);
	step = 0; tables = NULL;
	grx500_pae_destroy(pae);
}

int main(void)
{
	static struct device_node node[2] = { { false }, { true } };
	static struct device dev[2] = { { &node[0] }, { &node[1] } };
	static struct mii_bus bus[2] = { { regs[0], &dev[0] }, { regs[1], &dev[1] } };
	/* FCON, FCONTX, FCONRX: GSW_PortCfgSet() of the vendor, gswip_port_set_pause() of Linux */
	static const u8 want[2][2][3] = { { { 4, 3, 3 }, { 1, 3, 2 } }, { { 2, 2, 3 }, { 3, 2, 2 } } };
	static u32 before[2][0x1000];
	static char text[8192];
	int tx, rx, side, at, wrong = 0;

	for (side = 0; side < 2; side++)
		for (tx = 0; tx < 2; tx++)
			for (rx = 0; rx < 2; rx++) {
				int port = side ? 1 : 5, mac = 0x903 + 12 * (port - 1), phy = 0xf44 + 4 * (port - 1);

				regs[side][mac] = 0x0180 | 0x7f;	/* others' bits stay */
				regs[side][phy] = 0x001f;
				wrong += grx500_gswip_set_mac_link(&bus[side], side, port, SPEED_1000, DUPLEX_FULL, tx, rx);
				wrong += regs[side][mac] != (0x0180 | want[tx][rx][0] << 4 | 1 << 2 | 2);
				wrong += regs[side][phy] != (0x001f | 1 << 13 | 2 << 11 | 1 << 9 | want[tx][rx][1] << 7 | want[tx][rx][2] << 5);
				wrong += grx500_gswip_set_mac_link(&bus[side], side, port, SPEED_UNKNOWN, DUPLEX_UNKNOWN, 0, 0);
				wrong += regs[side][mac] != 0x0180 || regs[side][phy] != (0x001f | 2 << 13);
			}
	CHECK(!wrong);

	memset(regs, 0, sizeof(regs));
	CHECK(!grx500_gswip_prepare_pmac(&bus[0], false) && !grx500_gswip_prepare_pmac(&bus[1], true));
	CHECK(!grx500_gswip_enable_port(&bus[0], false, 0) && !grx500_gswip_enable_port(&bus[0], false, 5));
	CHECK(!grx500_gswip_enable_port(&bus[1], true, 0) && !grx500_gswip_enable_port(&bus[1], true, 15));
	regs[0][0x046] = regs[1][0x046] = 512;
	/* A right switch that is full: lan0 has been told to wait, and nothing else gets in */
	regs[1][0x047] = 512; regs[1][0x048] = 97; regs[1][0x05a] = 0x8000; regs[1][0x059] = 1;
	regs[1][0xb48] = 0x70; regs[1][0xb4f] = 0x81; regs[1][0xb51] = 0x4000; regs[1][0xd01] = 0x10;
	regs[1][0xa82 + 90] = 0x8012; regs[1][0xa82] = 0x4000; regs[1][0xbc3] = 3; regs[1][0x900] = 0xc88;
	regs[0][0x900 + 48] = 0xc08; regs[0][0xa82 + 30] = 0x4000; regs[0][0xa82] = 0x4000;
	memcpy(before, regs, sizeof(regs));
	writes = 0;
	at = grx500_gswip_show_state(&bus[0], false, text, 0);
	at += grx500_gswip_show_state(&bus[1], true, text, at);
	printf("%s", text);
	CHECK(at == strlen(text) && !strcmp(text,
		"gswipl pieces=512 used=0 frames=0 long_queues=00000000 pressure=00 held=0000 seen=0000 pmac=00\n"
		"gswipl holds back:\n"
		"gswipl_p0 holds_in=0 holds_out=0 waits=0 ready=1\n"
		"gswipl_p5 holds_in=0 holds_out=0 waits=0 ready=1 link=1 told_to_pause=0 asks_to_pause=0\n"
		"gswipr pieces=512 used=512 frames=97 long_queues=80000001 pressure=70 held=0081 seen=4000 pmac=10\n"
		"gswipr holds back:\n"
		"gswipr_p0 holds_in=3 holds_out=0 waits=0 ready=1\n"
		"gswipr_p15 holds_in=0 holds_out=18 waits=1 ready=0 link=1 told_to_pause=1 asks_to_pause=0\n"));
	for (side = 0; side < 2; side++)
		wrong += memcmp(before[side], regs[side], 0xd40 * 4) || memcmp(before[side] + 0xd47, regs[side] + 0xd47, (0x1000 - 0xd47) * 4);
	CHECK(!wrong && !writes);	/* it changes nothing */
	CHECK(!grx500_gswip_set_pmac_bm(&bus[1], true, 15, 0x7e, 0x80000001));
	grx500_gswip_show_state(&bus[1], true, text, 0);
	CHECK(strstr(text, "gswipr holds back: ch15=007e/80000001\n") != NULL);
	CHECK(grx500_gswip_show_state(&bus[1], false, text, 0) == 0 && grx500_gswip_show_state(NULL, true, text, 0) == 0);

	/* All ports of both switches, all channels: one page is enough */
	for (at = 0; at < 16; at++) {
		regs[0][0xbc0 + 6 * at] = regs[1][0xbc0 + 6 * at] = 1;
		grx500_gswip_set_pmac_bm(&bus[0], false, at, 0xffff, ~0u);
		grx500_gswip_set_pmac_bm(&bus[1], true, at, 0xffff, ~0u);
	}
	at = grx500_gswip_show_state(&bus[0], false, text, 0);
	at += grx500_gswip_show_state(&bus[1], true, text, at);
	printf("     %d bytes at most\n", at);
	CHECK(at < 4000);
	test_counters(bus);
	test_tables(bus);
	return bad != 0;
}
"""


def main():
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "a", "linux"))
        own = "grx500-gswip.h", "grx500-pae.h"
        names, again = ["ethtool.h", "types.h", "if_ether.h"], ""
        for src in SRC:
            with open(src, encoding="utf-8") as fh:
                lines = fh.readlines()
            names += [line.split("<linux/")[1].split(">")[0] for line in lines if line.startswith("#include <linux/")]
            if src == SRC[1]:       # both files name some registers
                again = "".join("#undef %s\n" % line.split()[1].split("(")[0] for line in lines if line.startswith("#define GRX500_PCE_TBL"))
        for name in names:
            open(os.path.join(d, "a", "linux", name), "w").close()
        for name in own:
            with open(os.path.join(FILES, "include", "linux", name), encoding="utf-8") as src, \
                    open(os.path.join(d, "a", "linux", name), "w", encoding="utf-8") as dst:
                dst.write(src.read())
        test = os.path.join(d, "test.c")
        with open(test, "w", encoding="utf-8") as fh:
            fh.write(KERNEL + '#include "%s"\n%s#include "%s"\n' % (SRC[0].replace("\\", "/"), again, SRC[1].replace("\\", "/")) + TEST)
        exe = os.path.join(d, "test")
        subprocess.run(["gcc", "-std=gnu11", "-O1", "-g", "-fsanitize=undefined", "-fno-sanitize-recover", "-Wall", "-Wno-unused-variable", "-Wno-unused-function",
                        "-Wno-format", "-Werror", "-I", os.path.join(d, "a"), test, "-o", exe], check=True)
        return subprocess.run([exe], timeout=60).returncode


if __name__ == "__main__":
    sys.exit(main())
