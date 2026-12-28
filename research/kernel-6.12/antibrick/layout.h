/* SPDX-License-Identifier: GPL-2.0-only
 * Flash layout of the i29 with the boot guard. One definition for the guard, the tests and the docs.
 *
 *   0x000000  U-Boot, its environment, calibration      stock, never written
 *   0x100000  guard   (64 KiB)   this program            written once, at the first install
 *   0x110000  rescue  (3008 KiB) kernel + small system   written once, at the first install
 *   0x400000  state   (64 KiB)   boot attempts           16-byte records, appended
 *   0x410000  main    (12096 KiB)                        kernel, rootfs, /overlay: normal upgrades
 *   0xfe0000  cfg     (2 x 64 KiB) settings backup        a copy of the settings, outside /overlay (i29-cfgbackup)
 *
 * Everything needed to start and to repair the router is below 4 MiB, a limit at which the W25Q128 can also
 * write-protect itself.
 *
 * What is below 4 MiB stays for years under newer main systems, so it says what it is, in the names of its two images
 * ("i29 boot guard 2 layout 1", "i29 rescue system 2 layout 1"; read by i29-state version). Without numbers: version 1, layout 1,
 * installed before 2026-12-25 (A47).
 *   BOOT_VERSION    guard and rescue system together: one more at each release that changes one of them
 *   LAYOUT_VERSION  this map, the boot records, the slots of the settings: one more when an older guard, rescue system or main
 *                   system would misread them. The same number in DEVICE_COMPAT_VERSION and in i29-flash (test_layout.py)
 */
#define BOOT_VERSION	2
#define LAYOUT_VERSION	1

#define GUARD_OFF	0x100000
#define GUARD_SIZE	0x010000
#define RESCUE_OFF	0x110000
#define RESCUE_SIZE	0x2f0000
#define STATE_OFF	0x400000
#define STATE_SIZE	0x010000
#define MAIN_OFF	0x410000
#define CFG_OFF		0xfe0000	/* last 128 KiB: two slots, written in turn; the guard never reads them */
#define CFG_SIZE	0x020000
#define MAIN_KERNEL_MAX	0x400000	/* largest kernel the guard reads from main (no 2 MiB limit any more) */

/* First install only: a second copy of the rescue image, at the very end of the flash, where the factory
 * system keeps its settings. It lets the installer replace the factory kernel by the guard in one block: from that
 * moment on there is always a rescue system to start. The main system overwrites it later with /overlay and the settings
 * backup (the copy ends with the flash, so it covers the cfg slots too). */
#define STAGE_OFF	0xd10000	/* RESCUE_SIZE long */
#define MAIN_INSTALL_MAX	0x900000	/* a first main image must end before it */

/* State records. Bits can only go from 1 to 0 without an erase, so each event is a new record. */
#define REC_SIZE	16
#define REC_ATTEMPT	'A'	/* guard: about to start main */
#define REC_OK		'O'	/* main system: it works */
#define REC_RESCUE	'R'	/* main system: start the rescue system next time */
#define REC_TRY		'T'	/* rescue system: give main one more chance */
#define MAX_ATTEMPTS	3

/* RAM (kseg0). The board has 128 MiB although U-Boot believes in 224: it runs at 0x8e000000, which is
 * the same memory as 0x86000000, with its heap and stack below. 0x85a00000-0x86100000 must stay free. */
#define GUARD_RAM	0x83800000
#define IMAGE_RAM	0x84000000
#define IMAGE_RAM_MAX	0x1a00000
#define SCRATCH_RAM	0x83700000
