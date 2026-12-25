// SPDX-License-Identifier: GPL-2.0-only
/*
 * First installation of the boot guard layout over the factory system: what is written, and in which order.
 *
 * Rule: after every single erase or write, the router must be able to start something. The flash cannot change two
 * places at once, so the order is:
 *
 *   1. a copy of the rescue image at the end of the flash      the factory system still starts; its settings are lost
 *   2. the guard over the first block of the factory kernel    <- the only dangerous moment, one block, about a second
 *   3. the rescue image at its own place                       the guard starts the copy meanwhile
 *   4. the boot records, erased
 *   5. the main system, its first block last                   the guard starts the rescue system meanwhile
 *
 * No system call here: this file also runs in test_install.py, against a simulated flash and the real U-Boot.
 */
#include "core.h"

static u32 be32(const u8 *p) { return (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3]; }

u32 install_crc32(const u8 *p, u32 n)
{
	u32 c = ~0u, i;

	while (n--) {
		c ^= *p++;
		for (i = 0; i < 8; i++)
			c = (c >> 1) ^ (0xedb88320u & -(c & 1));
	}
	return ~c;
}

static int same(const u8 *a, const u8 *b, u32 n)
{
	while (n--)
		if (*a++ != *b++)
			return 0;
	return 1;
}

static int blank(const u8 *p, u32 n)
{
	while (n--)
		if (*p++ != 0xff)
			return 0;
	return 1;
}

static int uimage_ok(const u8 *h, u32 room, u8 os, u8 type)
{
	u8 copy[64];
	u32 i, size = be32(h + 12);

	if (be32(h) != 0x27051956 || !size || size > room - 64 || h[28] != os || h[29] != 5 || h[30] != type)
		return 0;
	for (i = 0; i < 64; i++)
		copy[i] = i >= 4 && i < 8 ? 0 : h[i];
	return install_crc32(copy, 64) == be32(h + 4) && install_crc32(h + 64, size) == be32(h + 24);
}

/* The number after " layout " in the name of the guard or of the rescue system; without one, as before 2026-12-25, it is 1 (A47) */
static u32 layout_of(const u8 *h)
{
	u32 i, n = 0;

	for (i = 32; i < 56 && !same(h + i, (const u8 *)" layout ", 8); i++)
		;
	if (i == 56)
		return 1;
	for (i += 8; i < 64 && h[i] >= '0' && h[i] <= '9'; i++)
		n = n * 10 + h[i] - '0';
	return n;
}

const char *install_check_image(const u8 *img, u32 len)
{
	const u8 *rescue = img + (RESCUE_OFF - IMG_BASE), *state = img + (STATE_OFF - IMG_BASE), *main = img + (MAIN_OFF - IMG_BASE);
	u32 main_len = len - (MAIN_OFF - IMG_BASE), rootfs;

	if (len < IMG_MIN || len > IMG_MAX || len % BLOCK)
		return "wrong size";
	if (!uimage_ok(img, GUARD_SIZE, 17, 1))
		return "no valid guard";
	if (!uimage_ok(rescue, RESCUE_SIZE, 5, 2))
		return "no valid rescue system";
	if (layout_of(img) != LAYOUT_VERSION || layout_of(rescue) != LAYOUT_VERSION)
		return "made for another layout of the flash: take the i29-install of the same release";
	if (!blank(state, STATE_SIZE))
		return "the boot records are not blank";
	if (!uimage_ok(main, main_len < MAIN_KERNEL_MAX ? main_len : MAIN_KERNEL_MAX, 5, 2))
		return "no valid main kernel";
	rootfs = (64 + be32(main + 12) + BLOCK - 1) / BLOCK * BLOCK;
	if (rootfs >= main_len || be32(main + rootfs) != 0x68737173)	/* "hsqs" */
		return "no root file system after the main kernel";
	if (be32(img + len - BLOCK) != 0xdeadc0de)
		return "no end marker: old files would come back in /overlay";
	return 0;
}

static int put_block(const struct flash_ops *f, u32 off, const u8 *want, u8 *buf)
{
	int tries;

	for (tries = 0; tries < 3; tries++) {
		if (!f->read(f->ctx, off, buf, BLOCK)) {
			if (same(buf, want, BLOCK))
				return 0;
			if (blank(buf, BLOCK) ? 0 : f->erase(f->ctx, off))
				continue;
		} else if (f->erase(f->ctx, off)) {
			continue;
		}
		if (!blank(want, BLOCK) && f->write(f->ctx, off, want, BLOCK))
			continue;
		if (!f->read(f->ctx, off, buf, BLOCK) && same(buf, want, BLOCK))
			return 0;
	}
	return -1;
}

static int put(const struct flash_ops *f, u32 off, const u8 *want, u32 len, u8 *buf)
{
	u32 i;

	for (i = 0; i < len; i += BLOCK)
		if (put_block(f, off + i, want + i, buf))
			return -1;
	return 0;
}

enum install_result install_run(const struct flash_ops *f, const u8 *img, u32 len, u8 *buf)
{
	const u8 *rescue = img + (RESCUE_OFF - IMG_BASE), *main = img + (MAIN_OFF - IMG_BASE);
	u32 main_len = len - (MAIN_OFF - IMG_BASE), i;
	u8 *factory = buf + BLOCK;

	if (install_check_image(img, len) || f->read(f->ctx, GUARD_OFF, factory, BLOCK))
		return INSTALL_UNCHANGED;

	f->say(f->ctx, "1/5 copy of the rescue system at the end of the flash");
	if (put(f, STAGE_OFF, rescue, RESCUE_SIZE, buf))
		return INSTALL_UNCHANGED;

	/* The last chance to stop: everything after this depends on the copy. Read it again, as a whole. */
	f->say(f->ctx, "checking the copy");
	for (i = 0; i < RESCUE_SIZE; i += BLOCK)
		if (f->read(f->ctx, STAGE_OFF + i, buf, BLOCK) || !same(buf, rescue + i, BLOCK))
			return INSTALL_UNCHANGED;

	f->say(f->ctx, "2/5 boot guard: DO NOT CUT THE POWER");
	if (put_block(f, GUARD_OFF, img, buf)) {
		f->say(f->ctx, "the guard cannot be written: putting the factory block back");
		return put_block(f, GUARD_OFF, factory, buf) ? INSTALL_LOST : INSTALL_UNCHANGED;
	}

	f->say(f->ctx, "3/5 rescue system (a power cut is harmless from now on)");
	if (put(f, RESCUE_OFF, rescue, RESCUE_SIZE, buf))
		return INSTALL_RESCUE;

	f->say(f->ctx, "4/5 boot records");
	if (put(f, STATE_OFF, img + (STATE_OFF - IMG_BASE), STATE_SIZE, buf))
		return INSTALL_RESCUE;

	f->say(f->ctx, "5/5 main system");
	if (put(f, MAIN_OFF + BLOCK, main + BLOCK, main_len - BLOCK, buf) || put_block(f, MAIN_OFF, main, buf))
		return INSTALL_RESCUE;
	return INSTALL_OK;
}
