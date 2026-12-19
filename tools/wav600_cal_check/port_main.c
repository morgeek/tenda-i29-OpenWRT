/* SPDX-License-Identifier: GPL-2.0-only
 * Runs the parser of the Linux 6.12 driver on a calibration file and prints what it kept. */
#include "port_shim.h"
#include "wave600_cal.h"
struct wave600_dev { void *dev; struct wave600_cal cal; };
#include "port_slice.c"

static void hex(const u8 *p, size_t n) { while (n--) printf("%02x", *p++); }

int main(int argc, char **argv)
{
	static struct wave600_dev w;
	static u8 exact[1 << 16];
	FILE *f = argc == 2 ? fopen(argv[1], "rb") : NULL;
	size_t n = f ? fread(exact, 1, sizeof(exact), f) : 0;
	u8 *buf = malloc(n ? n : 1);	/* exact size, so that ASan sees any read past the end */

	if (!f || !buf)
		return 2;
	fclose(f);
	memcpy(buf, exact, n);
	if (n < 2 || (buf[0] | buf[1] << 8) != WAVE600_EEPROM_EXEC_SIG)
		fprintf(stderr, "6.12 driver warning: unexpected calibration signature\n");
	if (wave600_cal_parse(&w, buf, n))
		return 1;
	printf("card %02x %02x\nxtal %04x\ntpc_size %u\n", w.cal.hw_type, w.cal.hw_rev, w.cal.xtal, w.cal.tpc_data_size);
	for (u32 a = 0; a < WAVE600_CAL_MAX_ANT; a++)
		for (u32 i = 0; i < w.cal.entry_count[a]; i++) {
			struct wave600_cal_tssi_entry *e = &w.cal.entries[a][i];

			printf("tx ant%u %s ch%u bw%u ", a, e->band ? "5g" : "24g", e->chan, e->bw);
			hex(e->raw, 2 + w.cal.tpc_data_size);
			printf("\n");
		}
	for (u32 b = 0; b < 2; b++)
		if (w.cal.rssi[b].size) {
			printf("rx %s %u ", b ? "5g" : "24g", w.cal.rssi[b].size);
			hex(w.cal.rssi[b].data, w.cal.rssi[b].size);
			printf("\n");
		}
	free(buf);
	return 0;
}
