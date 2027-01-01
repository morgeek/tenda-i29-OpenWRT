#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The VLANs of lan1: the real functions of grx500-dsa.c and the real grx500-gswip.c on a simulated left switch, on the PC.
Needs a C compiler.

Usage: test_vlan.py PORT/target/linux/lantiq/files        (the port with the patches of ../). Called by run.sh.
Without filtering, the way every i29 runs, the driver must write what it wrote before patch 0031, register by register.
Does not prove: that the switch does what the port and the vendor's header say of these tables. The model of a frame, frame_goes(),
is made from them. The i29 tells (I29_TRIALS.md).
"""
import os
import re
import subprocess
import sys
import tempfile

FILES = os.path.abspath(sys.argv[1])
GSWIP = os.path.join(FILES, "drivers", "net", "ethernet", "grx500-gswip.c")
DSA = os.path.join(FILES, "drivers", "net", "ethernet", "grx500-dsa.c")

KERNEL = r"""
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;
#define __iomem
#define BIT(n) (1ul << (n))
#define GENMASK(h, l) (((1ul << ((h) - (l) + 1)) - 1) << (l))
#define FIELD_GET(m, v) (((v) & (m)) / ((m) & -(m)))
#define FIELD_PREP(m, v) (((v) * ((m) & -(m))) & (m))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define min_t(t, a, b) ((t)(a) < (t)(b) ? (t)(a) : (t)(b))
#define max_t(t, a, b) ((t)(a) > (t)(b) ? (t)(a) : (t)(b))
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
#define HZ 100
#define BR_STATE_DISABLED 0
#define BR_STATE_LISTENING 1
#define BR_STATE_LEARNING 2
#define BR_STATE_FORWARDING 3
#define BR_STATE_BLOCKING 4
#define BRIDGE_VLAN_INFO_PVID BIT(1)
#define BRIDGE_VLAN_INFO_UNTAGGED BIT(2)
#define EXPORT_SYMBOL_GPL(x)
#define MODULE_LICENSE(x)
#define MODULE_DESCRIPTION(x)
#define dev_info(d, ...)
#define rmb()
#define wmb()
#define __aligned(n) __attribute__((aligned(n)))
struct mutex { int held; };
#define DEFINE_MUTEX(m) struct mutex m
#define mutex_lock(m) ((m)->held++)
#define mutex_unlock(m) ((m)->held--)
typedef int spinlock_t;
struct delayed_work { int x; };
struct notifier_block { int x; };
struct device_node { bool right; };
struct device { struct device_node *of_node; };
struct mii_bus { void *priv; struct device *parent; };
struct dsa_switch { void *priv; };
struct dsa_bridge { int x; };
struct dsa_db { int x; };
struct netlink_ext_ack { int x; };
struct switchdev_obj_port_vlan { u16 flags, vid; };
typedef int dsa_fdb_dump_cb_t(const unsigned char *addr, u16 vid, bool is_static, void *data);
static bool of_property_read_bool(struct device_node *n, const char *name) { return n->right; }
#define read_poll_timeout(op, val, cond, a, b, c, args...) ({ int n_ = 4; do (val) = op(args); while (!(cond) && --n_); (cond) ? 0 : -ETIMEDOUT; })
static int sysfs_emit_at(char *buf, int at, const char *f, ...) { return 0; }

/* The left switch: its registers, and its tables behind 0x444 to 0x44f */
struct row { u16 key[4], val[5], mask, flags; };
static struct chip { u32 regs[0x1000]; struct row active[64], vlan[4096], mac[2048]; } chip;
static u32 crc, writes;
static bool silent;

static struct row *row_of(u32 number, u32 at)
{
	return number == 1 ? &chip.active[at & 63] : number == 2 ? &chip.vlan[at & 4095] : number == 0x0b ? &chip.mac[at & 2047] : NULL;
}

static void table_go(u32 *r, u32 ctrl)
{
	struct row *row = row_of(ctrl & 0x1f, r[0x44e]), new = { .mask = r[0x448], .flags = ctrl & 0x3780 };
	int i;

	for (i = 0; i < 4; i++)
		new.key[i] = r[0x447 - i];
	for (i = 0; i < 5; i++)
		new.val[i] = r[0x44d - i];
	if (ctrl & 0x40) {		/* by its key: the one that is there, or the first free place */
		struct row *at = NULL;

		for (i = 0; i < 2048 && !at; i++)
			if (chip.mac[i].flags & BIT(12) && !memcmp(chip.mac[i].key, new.key, sizeof(new.key)))
				at = &chip.mac[i];
		for (i = 0; i < 2048 && !at; i++)
			if (!(chip.mac[i].flags & BIT(12)))
				at = &chip.mac[i];
		row = at;
	}
	if (!row)
		return;
	if (ctrl & 0x20) {
		*row = new;
		return;
	}
	for (i = 0; i < 4; i++)
		r[0x447 - i] = row->key[i];
	for (i = 0; i < 5; i++)
		r[0x44d - i] = row->val[i];
	r[0x448] = row->mask;
	r[0x44f] = (ctrl & 0x7f) | row->flags;
}

static u32 __raw_readl(const void *p) { return *(const u32 *)p; }
static void __raw_writel(u32 val, void *p)
{
	u32 at = (u32 *)p - chip.regs, i, both[2] = { at, val };

	writes++;
	for (i = 0; i < 64; i++) {
		crc ^= (both[i / 32] >> (i % 32)) & 1;
		crc = (crc >> 1) ^ (crc & 1 ? 0xedb88320 : 0);
	}
	chip.regs[at] = val;
	if (at == 0x44f && val & 0x8000 && !silent) {
		chip.regs[at] = val & ~0x8000;
		table_go(chip.regs, val);
	}
}
"""

TEST = r"""
static int bad;
#define CHECK(c) do { bool ok_ = (c); printf("%s %s\n", ok_ ? "ok  " : "FAIL", #c); bad += !ok_; } while (0)
#define LAN1 5
#define NO_TAG -1
#define REFUSED -2

static struct grx500_dsa priv;
static u32 left_alone;	/* what the port has at the start: tags left alone (BIT(5)) or not */
static struct dsa_switch ds = { &priv };

/*
 * What becomes of a frame that all ports may have: REFUSED, NO_TAG or the number of its tag, seen at the port "out".
 * *fid: where its sender is learned.
 */
static int frame_goes(int in, int tag, int out, int *fid)
{
	u32 *r = chip.regs, pctrl = r[0x480 + 10 * in], rules = r[0x485 + 10 * in], number = tag > 0 ? tag : r[0x486 + 10 * in] & 0xfff;
	const struct row *vlan = &chip.vlan[number];
	bool known = vlan->flags & BIT(12) && vlan->val[1];

	*fid = -1;
	if (!(r[0x456] & BIT(14)) || pctrl & BIT(5))		/* the tag is only data */
		return tag;
	if ((rules >> 1 & 3) == 1 && tag <= 0)
		return REFUSED;
	if (!known)
		return rules & BIT(0) ? REFUSED : tag;
	if (!(vlan->val[1] & BIT(in)) && rules & BIT(3))
		return REFUSED;
	*fid = vlan->val[0];
	if (!(vlan->val[1] & BIT(out)) || !(r[0x455] & BIT(out)))
		return REFUSED;
	return vlan->val[2] & BIT(out) ? number : NO_TAG;
}

static int add(u16 vid, u16 flags)
{
	struct switchdev_obj_port_vlan v = { flags, vid };

	return grx500_dsa_port_vlan_add(&ds, LAN1, &v, NULL);
}
static int del(u16 vid)
{
	struct switchdev_obj_port_vlan v = { 0, vid };

	return grx500_dsa_port_vlan_del(&ds, LAN1, &v);
}
static int filter(bool on) { return grx500_dsa_port_vlan_filtering(&ds, LAN1, on, NULL); }

static void start(void)
{
	static struct device_node node;
	static struct device dev = { &node };
	static struct mii_bus bus = { chip.regs, &dev };
	int port;

	memset(&chip, 0, sizeof(chip));
	memset(&priv, 0, sizeof(priv));
	memset(grx500_gswip_vlan_before, 0, sizeof(grx500_gswip_vlan_before));
	priv.gswip[0] = &bus;
	for (port = 0; port < 6; port++) {	/* what others have left there stays */
		chip.regs[0x480 + 10 * port] = 0x7 | BIT(6) | left_alone;
		chip.regs[0x486 + 10 * port] = 0x1000;
	}
	crc = ~0u; writes = 0;
	grx500_gswip_prepare_pce(&bus, false);
	grx500_gswip_set_pmap(&bus, false, 0);
}

static int join(void)
{
	struct dsa_bridge bridge = { 0 };
	bool offload = false;

	return grx500_dsa_port_bridge_join(&ds, LAN1, bridge, &offload, NULL) ?: offload ? 0 : -1;
}
static void leave(void)
{
	struct dsa_bridge bridge = { 0 };

	grx500_dsa_port_bridge_leave(&ds, LAN1, bridge);
}

/* The registers that hold the last question to a table are no state */
static bool same_switch(const struct chip *was)
{
	const u32 *a = (const u32 *)was, *b = (const u32 *)&chip;
	int i, differs = 0;

	for (i = 0; i < sizeof(chip) / 4; i++)
		if (a[i] != b[i] && (i < 0x444 || i > 0x44f) && !differs++)
			printf("     the first difference: word %#x, %#x then %#x\n", i, a[i], b[i]);
	return !differs;
}

static u16 seen_vid[8];
static int seen;
static int dump(const unsigned char *addr, u16 vid, bool is_static, void *data) { seen_vid[seen++ & 7] = vid; return 0; }

/* A device seen by the switch on lan1, in the addresses "fid" */
static void learned(int at, int fid)
{
	struct row mac = { .key = { 0x0100 + at, 0, 0x58d9, fid }, .val = { LAN1 << 4 }, .flags = BIT(12) };

	chip.mac[at] = mac;
}

static void test_without(void)
{
	start();
	CHECK(!join());
	grx500_dsa_port_stp_state_set(&ds, LAN1, BR_STATE_FORWARDING);
	CHECK(!filter(false));
	CHECK(!add(1, BRIDGE_VLAN_INFO_PVID | BRIDGE_VLAN_INFO_UNTAGGED) && !add(20, 0) && !add(20, BRIDGE_VLAN_INFO_UNTAGGED));
	learned(3, 1);
	CHECK(!del(1) && !del(20) && !del(30));
	leave();
	CHECK(!join() && !filter(false));
	printf("     %u writes, crc %08x\n", writes, crc);
	CHECK(writes == WRITES_BEFORE && crc == CRC_BEFORE);	/* those of the driver before patch 0031 */
	CHECK(!(chip.mac[3].flags & BIT(12)));
}

static void test_filter(void)
{
	static const u16 numbers[] = { 1, 2, 3, 4, 5, 6, 7, 8, 9, 63, 64, 100, 4094 };
	static struct chip before;
	int i, fid, other, wrong = 0;

	/* lan1: devices without a tag are in 10, and 20 keeps its tag. OpenWrt writes the numbers first, then filters */
	start();
	CHECK(!join() && !filter(false));
	before = chip;
	CHECK(!add(10, BRIDGE_VLAN_INFO_PVID | BRIDGE_VLAN_INFO_UNTAGGED) && !add(20, 0) && !filter(true));
	CHECK(frame_goes(LAN1, NO_TAG, 0, &fid) == 10 && fid >= 8);
	CHECK(frame_goes(LAN1, 20, 0, &other) == 20 && other >= 8 && other != fid);
	CHECK(frame_goes(LAN1, 0, 0, &fid) == 10);		/* a priority only */
	CHECK(frame_goes(LAN1, 30, 0, &fid) == REFUSED);
	CHECK(frame_goes(0, 10, LAN1, &fid) == NO_TAG);
	CHECK(frame_goes(0, 20, LAN1, &fid) == 20);
	CHECK(frame_goes(0, 30, LAN1, &fid) != NO_TAG);		/* never out as if it belonged there */
	CHECK(frame_goes(0, NO_TAG, LAN1, &fid) == NO_TAG && fid == GRX500_DSA_BR_FID);	/* what the CPU says of the port itself */

	/* The addresses say their VLAN, and are forgotten when the numbers change their meaning */
	learned(1, 8); learned(2, 9); learned(4, 1);
	seen = 0;
	CHECK(!grx500_dsa_port_fdb_dump(&ds, LAN1, dump, NULL) && seen == 3 && seen_vid[0] == 10 && seen_vid[1] == 20 && !seen_vid[2]);

	/* Asked again for the same: nothing changes. The network of the devices without a tag changes */
	before = chip;
	CHECK(!filter(true) && !add(10, BRIDGE_VLAN_INFO_PVID | BRIDGE_VLAN_INFO_UNTAGGED) && same_switch(&before));
	CHECK(!add(20, BRIDGE_VLAN_INFO_PVID | BRIDGE_VLAN_INFO_UNTAGGED));
	CHECK(frame_goes(LAN1, NO_TAG, 0, &fid) == 20 && frame_goes(0, 20, LAN1, &fid) == NO_TAG && frame_goes(0, 10, LAN1, &fid) == NO_TAG);
	CHECK(!add(10, 0) && frame_goes(LAN1, NO_TAG, 0, &fid) == 20 && frame_goes(0, 10, LAN1, &fid) == 10);

	/* No network for them: refused, and the tag 20 still comes in */
	CHECK(!add(20, 0) && frame_goes(LAN1, NO_TAG, 0, &fid) == REFUSED && frame_goes(LAN1, 20, 0, &fid) == 20);
	CHECK(!add(20, BRIDGE_VLAN_INFO_PVID) && frame_goes(LAN1, NO_TAG, 0, &fid) == 20 && !del(20));
	CHECK(frame_goes(LAN1, NO_TAG, 0, &fid) == REFUSED && frame_goes(LAN1, 20, 0, &fid) == REFUSED && frame_goes(LAN1, 10, 0, &fid) == 10);
	before = chip;
	CHECK(!add(0, 0) && same_switch(&before) && !del(0) && same_switch(&before));	/* no VLAN */

	/* Every number is only a number, also those that the other way uses as places */
	for (i = 0; i < ARRAY_SIZE(numbers); i++) {
		int n = numbers[i], next = numbers[(i + 1) % ARRAY_SIZE(numbers)];

		start();
		wrong += join() || add(n, BRIDGE_VLAN_INFO_PVID | BRIDGE_VLAN_INFO_UNTAGGED) || filter(true) || add(next, 0);
		wrong += frame_goes(LAN1, NO_TAG, 0, &fid) != n || frame_goes(0, n, LAN1, &fid) != NO_TAG;
		wrong += frame_goes(LAN1, next, 0, &other) != next || frame_goes(0, next, LAN1, &other) != next || fid == other;
		wrong += frame_goes(LAN1, 77, 0, &fid) != REFUSED;
	}
	CHECK(!wrong);
}

/* Filtering is turned off: as if it had never been on */
static void test_way_back(void)
{
	static struct chip before;
	int i, fid, ret;

	start();
	CHECK(!join() && !filter(false) && !add(20, 0));
	before = chip;
	learned(1, 1);
	CHECK(!filter(true) && memcmp(&before, &chip, sizeof(chip)) && !(chip.mac[1].flags & BIT(12)));
	CHECK(!add(1, BRIDGE_VLAN_INFO_PVID | BRIDGE_VLAN_INFO_UNTAGGED) && !add(4, 0) && !add(4094, 0));
	learned(1, 8);
	CHECK(!del(1) && !del(4) && !del(4094) && !filter(false));
	chip.mac[1] = before.mac[1];
	/* A number that is deleted leaves its place without the mark "valid": what is in it does not count, as before patch 0031 */
	CHECK(same_switch(&before));

	/* Networks that are still there, one of them past the places of the other way */
	start();
	CHECK(!join() && !filter(false) && !add(20, 0) && !add(4094, BRIDGE_VLAN_INFO_PVID | BRIDGE_VLAN_INFO_UNTAGGED));
	before = chip;
	CHECK(!filter(true) && frame_goes(LAN1, NO_TAG, 0, &fid) == 4094 && !filter(false) && same_switch(&before));

	/* The bridge is taken away, which turns the filter off after it: as at the start */
	start();
	grx500_gswip_set_port_learning(priv.gswip[0], false, LAN1, true);	/* its limit is only written with "true" */
	grx500_gswip_set_port_learning(priv.gswip[0], false, LAN1, false);
	before = chip;
	CHECK(!join() && !filter(true) && !add(10, BRIDGE_VLAN_INFO_PVID) && !del(10));
	leave();
	CHECK(!filter(false) && same_switch(&before));

	/* 56 networks, then an error */
	start();
	CHECK(!join() && !filter(true));
	for (i = 0, ret = 0; !ret && i < 100; i++)
		ret = add(100 + i, 0);
	CHECK(ret == -ENOSPC && i == 57 && frame_goes(LAN1, 155, 0, &fid) == 155 && fid == 63 && frame_goes(LAN1, 156, 0, &fid) == REFUSED);

	/* A switch that does not answer: an error, and no lock is kept */
	silent = true;
	CHECK(add(100, 0) == -ETIMEDOUT && filter(false) == -ETIMEDOUT && !grx500_gswip_pce_lock.held);
	silent = false;
	chip.regs[0x44f] = 0;
	/* The right switch has none of this */
	CHECK(grx500_dsa_port_vlan_filtering(&ds, 1, true, NULL) == -EOPNOTSUPP);
}

int main(void)
{
	test_without();
	for (left_alone = 0; left_alone <= BIT(5); left_alone += BIT(5)) {
		printf("     tags %s without filtering\n", left_alone ? "left alone" : "taken into account");
		test_filter();
		test_way_back();
	}
	return bad != 0;
}
"""

# From the driver before patch 0031, with this test: it does the same without filtering, and fails with it
BEFORE = "#define WRITES_BEFORE 14433\n#define CRC_BEFORE 0xfe100ec3\n"


def part(text, first, last):
    begin, end = text.index(first), text.index(last)
    return text[begin:end]


def main():
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "a", "linux"))
        with open(GSWIP, encoding="utf-8") as fh:
            gswip = fh.read()
        with open(DSA, encoding="utf-8") as fh:
            dsa = fh.read()
        for name in set(re.findall(r"^#include <linux/([\w./-]+)>", gswip, re.M)) | {"ethtool.h", "mutex.h", "types.h"}:
            open(os.path.join(d, "a", "linux", name), "w").close()
        with open(os.path.join(FILES, "include", "linux", "grx500-gswip.h"), encoding="utf-8") as src, \
                open(os.path.join(d, "a", "linux", "grx500-gswip.h"), "w", encoding="utf-8") as dst:
            dst.write(src.read())
        own = part(dsa, "#define GRX500_DSA_NUM_PORTS", "/*\n * GSWIP-R sees the frames") + \
            part(dsa, "static int grx500_dsa_write_vlan_slot(", "static const struct dsa_switch_ops")
        old = "" if "grx500_gswip_vlan_before" in gswip else "static int grx500_gswip_vlan_before[1];\n"
        test = os.path.join(d, "test.c")
        with open(test, "w", encoding="utf-8") as fh:
            fh.write(KERNEL + '#include "%s"\n' % GSWIP.replace("\\", "/") + own + old + BEFORE + TEST)
        exe = os.path.join(d, "test")
        subprocess.run(["gcc", "-std=gnu11", "-O1", "-g", "-fsanitize=undefined", "-fno-sanitize-recover", "-Wall", "-Wno-unused-variable", "-Wno-unused-function",
                        "-Wno-format", "-Werror", "-I", os.path.join(d, "a"), test, "-o", exe], check=True)
        return subprocess.run([exe], timeout=60, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
