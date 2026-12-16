/* SPDX-License-Identifier: GPL-2.0-only
 * Runs the parser of MaxLinear's own driver on a calibration file and prints what it kept. */
#include "vendor_shim.h"
#include "cis_manager.c"
#undef LOG_LOCAL_GID
#undef LOG_LOCAL_FID
#include "vendor_slice.c"

#define FILE_SIZE 2048	/* MTLK_MAX_EEPROM_2_4G_SIZE: the buffer the driver parses, whatever the file size */

static void hex(const uint8 *p, size_t n) { while (n--) printf("%02x", *p++); }
uint32 count_bits_set(uint32 v) { return (uint32)__builtin_popcount(v); }

static void rx(const char *band, const mtlk_cis_rssi_t *r)
{
	if (r->cis_size) {
		printf("rx %s %u ", band, r->cis_size);
		hex(r->cis_data, r->cis_size);
		printf("\n");
	}
}

int main(int argc, char **argv)
{
	static mtlk_eeprom_data_t d;
	static uint8 buf[FILE_SIZE + 1];
	FILE *f = argc == 2 ? fopen(argv[1], "rb") : NULL;
	size_t n;

	if (!f)
		return 2;
	n = fread(buf, 1, sizeof(buf), f);
	fclose(f);
	/* same size rules as _eeprom_read_from_file() */
	if (n > FILE_SIZE || n < sizeof(mtlk_eeprom_t)) {
		ELOG_D("Invalid size of EEPROM data (%d)", n);
		return 1;
	}
	if (_eeprom_parse((mtlk_eeprom_t *)buf, &d, FILE_SIZE, 0x0910) != MTLK_ERR_OK)
		return 1;
	printf("card %02x %02x\nxtal %04x\ntpc_size %u\n", d.cis.card_id.type, d.cis.card_id.revision, d.cis.xtal, (unsigned)d.cis.tpc_data_size);
	for (int a = 0; a < EEPROM_GEN6_MAX_ANT; a++)
		for (mtlk_eeprom_tpc_data_g6_t *t = d.cis.tpc_gen6[a]; t; t = t->next) {
			printf("tx ant%d %s ch%u bw%u ", a, t->band == MTLK_HW_BAND_2_4_GHZ ? "24g" : t->band == MTLK_HW_BAND_5_2_GHZ ? "5g" : "6g", t->channel, t->bandwidth);
			hex((const uint8 *)&t->tpc_chan_data, 2 + d.cis.tpc_data_size);
			printf("\n");
		}
	rx("24g", &d.cis.rssi_24);
	rx("5g", &d.cis.rssi_52);
	rx("6g", &d.cis.rssi_6g);
	mtlk_eeprom_cis_data_clean(&d.cis);
	return 0;
}
