// SPDX-License-Identifier: GPL-2.0-only
/*
 * i29 boot guard: a few KiB between the factory U-Boot and the system, so that a bad system can always be repaired.
 *
 * U-Boot cannot be changed and always runs `bootm` on what is at flash 0x100000. The guard sits there as a
 * "standalone application", an image type U-Boot supports: U-Boot stays alive underneath and the guard uses it to
 * read and write the flash, to download over the network and to start a kernel. It contains no driver of its own,
 * apart from reading the reset button and setting the two LEDs.
 *
 *   main system fine                                   -> start it, after writing down the attempt
 *   main image damaged, 3 attempts without a success,
 *   reset button held, or asked by the main system     -> start the rescue system
 *   rescue image damaged too                           -> TFTP client and Tenda network recovery, for ever
 *
 * Tested with the real U-Boot in an emulator: test_guard.py. On the i29 since 2026-12-20 (docs/guides/ANTIBRICK_DESIGN.md).
 */
#include "layout.h"

typedef unsigned char u8;
typedef unsigned int u32;

/* ---- U-Boot 2016.07-INTEL-v-3.1.177 of the i29 ---------------------------------------------------------------- */
#define LINK_GET_VERSION	0xa0408e54u	/* first entry of the table given to standalone applications */
#define LINK_RUN_COMMAND	0xa0412130u
#define LINK_NET_LOOP		0xa042f7b4u
#define GD_JT			0x54		/* gd->jt */
enum { JT_GET_VERSION = 0, JT_PRINTF = 5, JT_RESET = 13, JT_GETENV = 14, JT_SETENV = 15, JT_MDELAY = 31 };
#define TENDA_UPGRADE		14		/* net_loop() protocol: the factory network recovery */

static const u32 run_command_code[] = { 0x3c1c0003, 0x279c1d10, 0x0399e021, 0x30a50004, 0x24030003 };
static const u32 net_loop_code[] = { 0x3c1c0001, 0x279c468c, 0x0399e021, 0x27bdffa0 };

/* U-Boot is position independent code: the callee expects its own address in $t9. */
extern u32 ucall(u32 fn, u32 a0, u32 a1, u32 a2, u32 a3);

static u32 *jt;
static u32 reloc;

#define S(x)		((u32)(x))
#define say(fmt, v)	ucall(jt[JT_PRINTF], S("guard: " fmt "\n"), S(v), 0, 0)
#define TEXT_(x)	#x
#define TEXT(x)		TEXT_(x)

static int same(const u32 *code, const u32 *want, u32 words)
{
	while (words--)
		if (*code++ != *want++)
			return 0;
	return 1;
}

static int find_uboot(void)
{
	register u32 *gd __asm__("$26");	/* k0 */

	jt = (u32 *)gd[GD_JT / 4];
	reloc = jt[JT_GET_VERSION] - LINK_GET_VERSION;
	return same((u32 *)(LINK_RUN_COMMAND + reloc), run_command_code, 5) &&
	       same((u32 *)(LINK_NET_LOOP + reloc), net_loop_code, 4);
}

static char cmd[320];

static char *put(char *p, const char *s)
{
	while (*s)
		*p++ = *s++;
	return p;
}

static char *puthex(char *p, u32 v)
{
	int i;

	*p++ = ' ';
	for (i = 28; i >= 0; i -= 4)
		*p++ = "0123456789abcdef"[(v >> i) & 15];
	return p;
}

static int run(const char *s)	/* 0 = success, as in the U-Boot shell */
{
	return (int)ucall(LINK_RUN_COMMAND + reloc, S(s), 0, 0, 0);
}

static int sf(const char *op, int with_ram, u32 ram, u32 off, u32 len)
{
	char *p = put(put(cmd, "sf "), op);

	if (with_ram)
		p = puthex(p, ram);
	*puthex(puthex(p, off), len) = 0;
	return run(cmd);
}

/* ---- board ------------------------------------------------------------------------------------------------------ */
#define GPIO1(reg)	(*(volatile u32 *)(0xb6c00100u + (reg)))
#define GPIO_IN		0x04
#define GPIO_SET	0x40
#define GPIO_CLR	0x44
#define BUTTON		(1u << 2)	/* gpio-450, low when pressed */
#define LED_GREEN	(1u << 3)	/* gpio-451, lit when low */
#define LED_RED		(1u << 4)	/* gpio-452, lit when low */

static void mdelay(u32 ms) { ucall(jt[JT_MDELAY], ms, 0, 0, 0); }

static void leds(u32 lit)
{
	GPIO1(GPIO_SET) = (LED_GREEN | LED_RED) & ~lit;
	GPIO1(GPIO_CLR) = lit;
}

static int button_held(void)	/* for a whole second: one bad reading must not change what starts */
{
	int i;

	for (i = 0; i < 20; i++) {
		if (GPIO1(GPIO_IN) & BUTTON)
			return 0;
		mdelay(50);
	}
	return 1;
}

/* ---- images ------------------------------------------------------------------------------------------------------ */
static u32 crc32(const u8 *p, u32 n)
{
	u32 c = ~0u, i;

	while (n--) {
		c ^= *p++;
		for (i = 0; i < 8; i++)
			c = (c >> 1) ^ (0xedb88320u & -(c & 1));
	}
	return ~c;
}

static u32 be32(const u8 *p) { return (u32)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }

/* Same checks as bootm, done first: on a bad checksum bootm resets the router instead of coming back. */
static int header_ok(const u8 *h, u32 max)
{
	static u8 copy[64];
	u32 i, size = be32(h + 12);

	if (be32(h) != 0x27051956 || size == 0 || size > max - 64)
		return 0;
	for (i = 0; i < 64; i++)
		copy[i] = i >= 4 && i < 8 ? 0 : h[i];
	return crc32(copy, 64) == be32(h + 4);
}

static int image_ok(u32 max)
{
	const u8 *h = (const u8 *)IMAGE_RAM;

	return header_ok(h, max) && crc32(h + 64, be32(h + 12)) == be32(h + 24);
}

static int load(u32 off, u32 max)
{
	const u8 *h = (const u8 *)IMAGE_RAM;

	if (sf("read", 1, IMAGE_RAM, off, 64) || !header_ok(h, max))
		return 0;
	return !sf("read", 1, IMAGE_RAM, off, 64 + be32(h + 12)) && image_ok(max);
}

/*
 * The rescue image, from its place or from the copy of an installation that was cut. In that case finish the
 * copy: the installer cannot, its main system is gone. If the power goes again, the copy is still there.
 */
static int load_rescue(void)
{
	if (load(RESCUE_OFF, RESCUE_SIZE))
		return 1;
	if (!load(STAGE_OFF, RESCUE_SIZE))
		return 0;
	say("installation was interrupted: copying the rescue image", 0);
	if (sf("erase", 0, 0, RESCUE_OFF, RESCUE_SIZE) ||
	    sf("write", 1, IMAGE_RAM, RESCUE_OFF, 64 + be32((const u8 *)IMAGE_RAM + 12)))
		say("copy failed, starting it anyway", 0);
	return 1;
}

static void start(const char *which, const char *why)	/* returns only if bootm refuses the image */
{
	char *p = put(cmd, "setenv bootargs console=ttyLTQ0,115200 ethaddr=${ethaddr} mem=128M@512M panic=3 i29.boot=");

	*put(put(put(p, which), " i29.why="), why) = 0;	/* the rescue system decides on `why` who may log in */
	run(cmd);
	p = put(cmd, "bootm");
	*puthex(p, IMAGE_RAM) = 0;
	run(cmd);
}

/* ---- boot attempts ------------------------------------------------------------------------------------------------ */
#define NOT_READ	(~0u)
static u32 next_rec;	/* first free record, the number of records when full, or NOT_READ */

static int rescue_wanted(const char **why)
{
	const u8 *s = (const u8 *)SCRATCH_RAM;
	u32 fails = 0, asked = 0, i, n = STATE_SIZE / REC_SIZE;

	next_rec = NOT_READ;
	if (sf("read", 1, SCRATCH_RAM, STATE_OFF, STATE_SIZE) &&
	    sf("read", 1, SCRATCH_RAM, STATE_OFF, STATE_SIZE))	/* once more: it may only be a bad moment */
		return 0;
	for (next_rec = 0; next_rec < n; next_rec++, s += REC_SIZE) {
		for (i = 0; i < REC_SIZE && s[i] == 0xff; i++)
			;
		if (i == REC_SIZE)
			break;
		switch (s[0]) {
		case REC_OK:
			fails = asked = 0;
			break;
		case REC_TRY:
			fails = MAX_ATTEMPTS - 1;
			asked = 0;
			break;
		case REC_RESCUE:
			asked = 1;
			break;
		default:	/* an attempt, or a record cut by a power loss: count it */
			fails++;
		}
	}
	if (asked)
		*why = "asked";
	else if (fails >= MAX_ATTEMPTS)
		*why = "fails";
	return asked || fails >= MAX_ATTEMPTS;
}

static void note_attempt(void)
{
	u8 *r = (u8 *)SCRATCH_RAM;
	u32 i;

	if (next_rec == NOT_READ) {	/* an erase or a write here would lose the failed starts already counted (A48) */
		say("cannot read the attempts: this one is not counted", 0);
		return;
	}
	if (next_rec >= STATE_SIZE / REC_SIZE) {	/* full: the system cleans it long before that */
		sf("erase", 0, 0, STATE_OFF, STATE_SIZE);
		next_rec = 0;
	}
	for (i = 0; i < REC_SIZE; i++)
		r[i] = REC_ATTEMPT;
	/* If this fails main is started anyway: a worn sector must not stop the router. */
	if (sf("write", 1, SCRATCH_RAM, STATE_OFF + next_rec * REC_SIZE, REC_SIZE))
		say("cannot write the attempt", 0);
}

/* ---- last resort: the network of U-Boot (LAN1 socket only) ----------------------------------------------------------- */
static void network(void)
{
	run("setenv netretry no; setenv autostart no");
	for (;;) {
		leds(LED_RED | LED_GREEN);
		say("TFTP: waiting for i29-rescue.img on 192.168.2.2", 0);
		*put(puthex(put(cmd, "tftpboot"), IMAGE_RAM), " i29-rescue.img") = 0;
		*(u32 *)IMAGE_RAM = 0;		/* never start what an earlier round left there */
		if (!run(cmd) && image_ok(IMAGE_RAM_MAX))
			start("rescue", "network");
		leds(LED_RED);
		ucall(LINK_NET_LOOP + reloc, TENDA_UPGRADE, 0, 0, 0);
	}
}

int guard_main(void)
{
	const char *why = "";
	int rescue;

	if (!find_uboot())
		return 1;	/* not the U-Boot this was written for: the installer must have refused it */
	say("version " TEXT(BOOT_VERSION) ", layout " TEXT(LAYOUT_VERSION), 0);
	leds(LED_GREEN);
	run("sf probe 1 25000000");
	rescue = rescue_wanted(&why);
	if (!rescue && button_held()) {
		rescue = 1;
		why = "button";
	}
	if (!rescue) {
		if (load(MAIN_OFF, MAIN_KERNEL_MAX)) {
			note_attempt();
			say("starting main", 0);
			start("main", "normal");
		}
		why = "damaged";
	}
	leds(LED_RED);
	say("rescue: %s", why);
	if (load_rescue())
		start("rescue", why);
	say("rescue image damaged", 0);
	network();
	return 1;
}
