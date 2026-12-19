/* SPDX-License-Identifier: GPL-2.0-only
 * Just enough of the iwlwav driver environment to compile its calibration parser on a PC.
 * Every driver header that is not downloaded resolves to this file. */
#ifndef VENDOR_SHIM_H
#define VENDOR_SHIM_H
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

typedef uint8_t uint8;
typedef uint16_t uint16;
typedef uint32_t uint32;
typedef int16_t int16;
typedef int BOOL;
#define TRUE 1
#define FALSE 0
#define __MTLK_IFUNC
#define __INLINE inline
#define ETH_ALEN 6
#define BITS_TO_BYTES(n) (((n) + 7) / 8)
#define MAX_UINT8 0xff
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define MTLK_UNREFERENCED_PARAM(x) ((void)(x))
#define MTLK_STATIC_ASSERT(x) _Static_assert(x, #x)
#define MTLK_ASSERT(x) do { if (!(x)) { fprintf(stderr, "driver assertion failed: %s\n", #x); exit(3); } } while (0)

#if !defined(__BYTE_ORDER__) || __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "run this check on a little-endian PC"
#endif
#define __LITTLE_ENDIAN_BITFIELD
#define HOST_TO_MAC16(x) (x)
#define MAC_TO_HOST16(x) (x)
#define MAC_TO_HOST32(x) (x)

enum { MTLK_ERR_OK = 0, MTLK_ERR_EEPROM = -1, MTLK_ERR_NOT_SUPPORTED = -2 };
typedef enum { MTLK_HW_BAND_5_2_GHZ, MTLK_HW_BAND_2_4_GHZ, MTLK_HW_BAND_6_GHZ } mtlk_hw_band_e;

/* Sizes of the same version of the driver: driver/eeprom.h, shared_mbss_mac/mhi_umi.h, mhi_hdk.h */
#define MTLK_EEPROM_SN_LEN 3
#define RFIC_CIS_MAX_SIZE 22
#define MAX_SIZE_OF_RSSI_TABLE 217
#define MAX_AFE_CALIBRATION_DATA_SIZE 19
typedef struct { uint8 trim_indicator; uint8 d[18]; } wave_efuse_afe_data_v6_t;
typedef struct { uint8 d[22]; } TPC_FREQ_3_REGION;
typedef struct { uint8 d[24]; } TPC_FREQ;
typedef int mtlk_eeprom_type_e;
typedef struct _mtlk_eeprom_data_t mtlk_eeprom_data_t;

/* driver/channels.h */
static inline uint8 frequency_to_band(uint16 f)
{
	return f < 5000 ? MTLK_HW_BAND_2_4_GHZ : f < 5950 ? MTLK_HW_BAND_5_2_GHZ : MTLK_HW_BAND_6_GHZ;
}
static inline uint8 channel_to_band(uint16 c)
{
	return c <= 14 ? MTLK_HW_BAND_2_4_GHZ : MTLK_HW_BAND_5_2_GHZ;
}

/* driver/mtlk_card_types.h: the i29 reports chip 0x0910 */
static inline BOOL _chipid_is_gen6(uint32 id) { return id == 0x0910; }
static inline BOOL _chipid_is_gen7(uint32 id) { (void)id; return FALSE; }

#define MTLK_MEM_TAG_TPC_DATA 0
#define mtlk_osal_mem_alloc(size, tag) malloc(size)
#define mtlk_osal_mem_free(p) free(p)
static inline void wave_memcpy(void *d, size_t dmax, const void *s, size_t n)
{
	MTLK_ASSERT(n <= dmax);
	memcpy(d, s, n);
}
/* Order does not matter here: the caller compares sorted lists. */
#define mtlk_sort_slist(list, next, set_next, less) ((void)(list), (void)(next), (void)(set_next), (void)(less))
static inline uint32 mtlk_osal_crc32(uint32 crc, const void *buf, size_t n)
{
	const uint8 *p = buf;
	while (n--) {
		crc ^= *p++;
		for (int i = 0; i < 8; i++)
			crc = (crc >> 1) ^ (0xEDB88320u & -(crc & 1));
	}
	return crc;
}
#define wave_eeprom_cal_file_type_to_string(x) "?"

/* Errors and warnings are shown with their driver text; the arguments may hold the MAC, so they are not. */
#define CAL_LOG(kind, fmt) fprintf(stderr, "vendor driver %s: %s\n", kind, fmt)
#define ELOG_V(f) CAL_LOG("error", f)
#define ELOG_D(f, ...) CAL_LOG("error", f)
#define ELOG_DD(f, ...) CAL_LOG("error", f)
#define ELOG_DDD(f, ...) CAL_LOG("error", f)
#define ELOG_DP(f, ...) CAL_LOG("error", f)
#define WLOG_V(f) CAL_LOG("warning", f)
#define WLOG_D(f, ...) CAL_LOG("warning", f)
#define ILOG0_DD(...) ((void)0)
#define ILOG0_DDD(...) ((void)0)
#define ILOG0_DDDCD(...) ((void)0)
#define ILOG0_DSDDD(...) ((void)0)
#define ILOG0_SSS(...) ((void)0)
#define ILOG1_DD(...) ((void)0)
#define ILOG1_DDD(...) ((void)0)
#define ILOG1_DDDD(...) ((void)0)
#define ILOG2_D(...) ((void)0)
#define ILOG2_DD(...) ((void)0)
#define ILOG2_PD(...) ((void)0)
#define ILOG2_PDD(...) ((void)0)
#define SLOG0(...) ((void)0)
#define SLOG1(...) ((void)0)
#define mtlk_dump(...) ((void)0)
#endif
