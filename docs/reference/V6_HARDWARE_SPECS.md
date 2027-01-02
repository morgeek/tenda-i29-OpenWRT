# Verified GPL Hardware Specs for `v6.0.0` (A4, A6 ERP, B3 TMU)

Exact wire layouts and register bitfields recovered from public Intel/Lantiq GPL sources on `2027-01-02`, so no firmware struct or switch register is guessed.

## Cross-check of PR #276 patches (`0080`, `0081`)

Verified byte-for-byte against `paldier/iwlwav-dev@3f5a8d09` (`drivers/net/wireless/intel/iwlwav/wireless/shared_mbss_mac/mhi_umi.h`):

- **`0080` (`UMI_AGG_RATE_LIMIT`, gen6b `0x0445`, 8 B)**: `uint16 maxRate; uint8 mode; uint8 getSetOperation; uint8 Status; uint8 reserved[3];` — **exact match**.
- **`0081` (`UMI_MU_OPERATION_CONFIG`, gen6b `0x044E`, 4 B)**: `uint8 getSetOperation; uint8 enableMuOperation; uint8 Status; uint8 reserved;` — **exact match**.

## 1. A4 — `UMI_ATF_QUOTAS` (gen6b `0x045F`, `564 bytes`)

Source: `paldier/iwlwav-dev@3f5a8d09`, `mhi_umi.h` lines 3794–3860.

```c
#define GEN6_MAX_SID  256
#define GEN6_MAX_VAP  32
#define ATF_MIN_INTERVAL_TIME_MS  300
#define ATF_MAX_INTERVAL_TIME_MS  10000

/* AtmDistributionType_e: 0=DISABLED, 1=DYNAMIC, 2=STATIC */
/* AtmAlgorithmType_e:    0=GLOBAL, 1=WEIGHTED */
/* AtmWeightedType_e:     0=PER_STA, 1=PER_STA_PER_AC, 2=PER_VAP,
 *                        3=PER_VAP_PER_AC, 4=PER_VAP_PER_STA, 5=PER_VAP_PER_STA_PER_AC */

struct wave600_umi_atf_quotas {
	__le32 interval_ms;			/* word 0: 300..10000 ms */
	__le32 free_time_ms;			/* word 1: ms */
	u8 algorithm_type;			/* word 2: AtmAlgorithmType_e */
	u8 weighted_type;			/*         AtmWeightedType_e */
	u8 nof_vaps;
	u8 error_code;				/*         AtfErrorCode_e (0..5) */
	__le16 nof_sta;				/* word 3 */
	__le16 reserved1;
	__le16 station_grant[GEN6_MAX_SID];	/* percentage (0..100) * 100 */
	u8 atm_distribution_type[GEN6_MAX_VAP];	/* AtmDistributionType_e */
	u8 status;
	u8 reserved[3];
} __packed;					/* 16 + 512 + 32 + 4 = 564 bytes */
```

## 2. A6 — `UMI_ERPSet_t` (logical `0x0485` / gen6b `0x046B`, `16 bytes`)

Source: `paldier/iwlwav-dev@3f5a8d09`, `mhi_umi.h` lines 523, 954, 3628–3637.

```c
struct wave600_umi_erp_set {
	__le32 sta_connection_time_s;
	__le32 radio_off_time_ms;
	__le32 radio_on_time_ms;
	__le16 number_of_station_threshold;
	u8 is_erp_enable;
	u8 status;
} __packed;					/* 4 + 4 + 4 + 2 + 1 + 1 = 16 bytes */
```

> Note: `docs/reference/TENDA_WIFI_COMMANDS.md` lists `0x46b` as not sent by Tenda's driver; keep any patch strictly opt-in (`default 0`) and test carefully on `i29` first.

## 3. B3 — GRX500 TMU Token Bucket Shapers (`TBSTR0..4`)

Sources: `paldier/linux@727acdb0`, `drivers/net/ethernet/lantiq/tmu/drv_tmu_ll.c` (lines 2300–2403) and `drv_tmu_reg.h` (lines 2348–2449).

| Register | Field | Mask | Offset | Meaning |
|---|---|---|---|---|
| `TBSTR0` (`0x500`) | `MOD` | `0x30000000` | `28` | Shaper mode (`0..3`) |
| `TBSTR0` (`0x500`) | `SBIN` | `0x000003FF` | `0` | Linked scheduler input |
| `TBSTR1` (`0x504`) | `TBE0` | `0x80000000` | `31` | Bucket 0 enable (CIR) |
| `TBSTR1` (`0x504`) | `TBU0` | `0x30000000` | `28` | Rate unit exponent (0..3) |
| `TBSTR1` (`0x504`) | `SRM0` | `0x00003FFF` | `0` | Rate divider mantissa |
| `TBSTR2` (`0x508`) | `TBE1` | `0x80000000` | `31` | Bucket 1 enable (PIR) |
| `TBSTR2` (`0x508`) | `TBU1` | `0x30000000` | `28` | Rate unit exponent (0..3) |
| `TBSTR2` (`0x508`) | `SRM1` | `0x00003FFF` | `0` | Rate divider mantissa |
| `TBSTR3` (`0x510`) | `MBS0` | `0x00FFFFFF` | `0` | Committed burst size (CBS) |
| `TBSTR4` (`0x514`) | `MBS1` | `0x00FFFFFF` | `0` | Peak burst size (PBS) |

Rate conversion (`byterate > 0` required to avoid divide-by-zero):

```c
kbitrate = (byterate << 3) / 1000;
/* TBU: 0 (<= 500 kbps, exp=1), 1 (<= 8000 kbps, exp=16),
 *      2 (<= 128000 kbps, exp=256), 3 (> 128000 kbps, exp=1024) */
srm = (1000 * TMU_CORECLOCK * tbu_exp) / (kbitrate << 1);
```
