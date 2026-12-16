/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef I29_INSTALL_CORE_H
#define I29_INSTALL_CORE_H
#include "../layout.h"
typedef unsigned char u8;
typedef unsigned int u32;

#define BLOCK		0x10000u
#define FLASH_SIZE	0x1000000u
#define IMG_BASE	GUARD_OFF			/* byte 0 of the image goes there */
#define IMG_MIN		(MAIN_OFF - GUARD_OFF + BLOCK)
#define IMG_MAX		(MAIN_OFF - GUARD_OFF + MAIN_INSTALL_MAX)

struct flash_ops {				/* offsets in the whole chip; all return 0 on success */
	int (*read)(void *ctx, u32 off, void *buf, u32 len);
	int (*erase)(void *ctx, u32 off);	/* one block */
	int (*write)(void *ctx, u32 off, const void *buf, u32 len);
	void (*say)(void *ctx, const char *text);
	void *ctx;
};

enum install_result {
	INSTALL_OK = 0,
	INSTALL_UNCHANGED = 1,		/* stopped before the guard was written: the factory system still starts */
	INSTALL_RESCUE = 2,		/* guard and a rescue system are in place, main is not: the rescue system starts */
	INSTALL_LOST = 3,		/* neither: only the Tenda network recovery or a programmer can help */
};

const char *install_check_image(const u8 *img, u32 len);	/* NULL = good, else what is wrong */
enum install_result install_run(const struct flash_ops *f, const u8 *img, u32 len, u8 *buf);	/* buf: 2 blocks */
u32 install_crc32(const u8 *p, u32 n);
#endif
