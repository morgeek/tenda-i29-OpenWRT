# WAV600 gen6 vs gen6b (chip B0): study for the community `wave600_wifi` driver

> **History (2026-12-21):** desk study of 2026-12-14/15 of the gen6b differences, written before any run on hardware; plan A's driver has since run on the i29 (both bands, real clients) with patches 0001-0009, then 0001-0014 (2026-12-22); image 14 also holds 0018 to 0020 and 0022 to 0030. The patches of today, one line each: [`wave600-gen6b/`](../../research/kernel-6.12/wave600-gen6b/README.md). Current state: [STATUS.md](../STATUS.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](HW_FINDINGS_2026-12-20.md).

Date: 2026-12-14. Status when written: desk research, nothing built or run on hardware (plan A has run on the i29 since 2026-12-20).

## 1. Sources

| Item | Value |
|---|---|
| Vendor GPL source | https://gitlab.com/prpl-foundation/intel/iwlwav-dev (GitLab project id 21007745, MaxLinear copyright, "iwlwav" = mtlk). Tree layout: `drivers/net/wireless/intel/iwlwav/wireless/{driver,shared_mbss_mac,...}` |
| Branches | `ugw-8.4.1` (66bfe5a, 2020-06), `ugw_8.4.2` (5966401, 2020-07), `ugw-8.4.1-cleanup-prplmesh`, `hotfix/merge_prplmesh_patches_to_latest` (a4fda9d, 2020-11), `ugw-8.4.2-cleanup` (98fc4a2, 2021-06), `ugw-8.5.2` (c86d3da, 2021-10), `ugw-8.5.2-cleanup` (b6ae17b, 2021-12) |
| Branch actually read | `ugw-8.5.2-cleanup` (raw files via `/-/raw/ugw-8.5.2-cleanup/<path>`) |
| Community driver | `port-src/target/linux/lantiq/files/drivers/net/wireless/intel/wave600/` (AX50 port, commit 04bbf10) |

Caveat: the i29 ships mtlk 6.1.0 / FW_WLAN6.1.1.72 (Dec 2020). The branch read is newer (late 2021) and also
supports D2 and gen7. The closest branch to the i29 vendor driver is probably `hotfix/merge_prplmesh_patches_to_latest` or
`ugw-8.4.2*`. I did NOT diff those branches against 8.5.2. Treat the names and conditions below as very likely
valid for 6.1.0, not proven.

## 2. Answers

### Q1. How gen6 vs gen6b and wrx_600 vs wrx_600b are chosen (confidence: certain for 8.5.2, high for i29's 6.1.0)

The selector is the **chip ID read from the PCIe BAR1 system register**, nothing else (no revision register, no HW type).

- `mtlk_card_types.h`:
  - `WAVE_WAVE600_A0_CHIP_ID 0x0900`, `WAVE_WAVE600_B0_CHIP_ID 0x0910`, `WAVE_WAVE600_D2_CHIP_ID 0x0980`, `WAVE_WAVE700_CHIP_ID 0x0A00`, `WAVE_WAVE600_AUX_CHIP_ID 0x0000`.
  - Chip-info table: `{0x0900,"gen6"}`, `{0x0910,"gen6b"}`, `{0x0980,"gen6d2"}`, `{0x0A00,"gen7"}`. The name is `ccr->chip_info->name`.
  - `HW_TYPE_WRX_600 0x61` (ASIC); this is the "card type 0x61" in the i29 calibration log.
- `hw_mmb.c`, `__mtlk_hw_get_fw_name()` (generic gen6 path; D2 and gen7 have their own functions):
  - `ap_ram_%s%s%s_%s_phy.bin` = (chip_name, suffix, `_fpga` if not ASIC, `real`/`dummy`).
  - suffix = `_chipid_is_gen6_b0(chip_info->id) ? FW_NAME_SUFFIX_WRX600B ("_wrx_600b") : FW_NAME_SUFFIX_WRX600A ("_wrx_600")`.
  - `tx_sender_%s%s.bin`, `rx_handler_%s%s.bin`, `host_interface_%s%s.bin` (`FW_HOSTIF_NAME_FMT`) use chip_name only (so `gen6b`); the host_interface suffix is `_dc_mode0..3` from `_wave_hw_get_hostif_dc_mode()` (DirectConnect datapath) or empty for the SW path.
  - `PSD.bin`, `cal_wlan%d.bin`, `fw_signed_header_%s%s.bin` (secure boot, `_mtlk_hw_get_secure_boot_fw_name`).
- `progmodel.c`, `_wave_progmodel_compose_ff_data()`: `ProgModel_%s_%s%s.bin` = (chip_name, "Common"|"Ant_Tx"|"Ant_Rx", `_fpga` if not ASIC), so `ProgModel_gen6b_Common.bin` etc. 3 files for gen6 and gen7 (`GEN6_PROGMODEL_COUNT`).
- Result for the i29 (chip 0x0910): `ap_ram_gen6b_wrx_600b_real_phy.bin`, `host_interface_gen6b[_dc_modeN].bin`, `rx_handler_gen6b.bin`, `tx_sender_gen6b.bin`, `ProgModel_gen6b_*.bin`. This matches the file names on the i29 exactly.
- The boot log's "ChipID 0x0910" is therefore B0 = gen6b. "rev A1" in the log is not what selects the firmware.

### Q2. Code paths that differ between gen6 (A0) and gen6b (B0) (confidence: high that these are the differences present in 8.5.2; medium that this is the complete list)

The vendor treats A0 and B0 as one card type, `MTLK_CARD_PCIEG6_A0_B0`. The CCR layer (`mtlk_ccr_pcieg6a0.c`, `mtlk_ccr_pcieg6b0.c`) is almost identical: both include `mtlk_ccr_pcieg6_a0_b0_common_src.h` and `mtlk_ccr_pcieg6_a0_b0_regs.h`, and `MTLK_FIREWALL_ON_UPDATE_SHARED_RAM_SIZE` is the same. The two files differ mainly in which generated register header set they include (`HwRegs/WAVE600/*` vs `HwRegs/WAVE600B/*`). The conditional code that does depend on A0 vs B0 is:

1. Firmware names (Q1).
2. `HwHeaders/WAVE600B/HwMemoryMap.h` vs `WAVE600/HwMemoryMap.h` (below).
3. Statistics database layout: `StatisticsDb_t_wave600` vs `StatisticsDb_t_wave600b`, selected via `MTLK_GET_STATS_ADDRESS_A0/B0` in `hw_mmb.c`. Different generated struct, different offsets.
4. Generated register headers `HwRegs/WAVE600B/*` (the contents of those files were not readable through the API, so which individual registers moved is unknown).
5. Firmware version word offset: `WAVE_GENRISC_BASE_RELEASE_WORD_OFFS_G6_A0_B0 = 0x10` (same for A0 and B0; D2/gen7 use 0x19). No difference between A0 and B0.

Memory map differences seen (A0 `WAVE600/HwMemoryMap.h` vs B0 `WAVE600B/HwMemoryMap.h`, both read only up to the first 100 kB of the file):

| Region | A0 (gen6) | B0 (gen6b) | Same? |
|---|---|---|---|
| CPU_IRAM base/size | 0xA0000000 / 0x180000 | same | yes |
| Host IF GenRISC IRAM | 0xA0230000 / 0x3000 | same | yes |
| B0/B1 TX GenRISC IRAM | 0xA0800000, 0xA0C00000 / 0x10000 | same | yes |
| B0/B1 RX GenRISC IRAM | 0xA0820000, 0xA0C20000 / 0x4000 | same | yes |
| SHARED_RAM | 0xA0300000 / 0x50000 | same | yes |
| DESCRIPTOR_RAM | 0xA0400000 / 0x200000 | same | yes |
| HOST_IF_COUNTERS | 0xA0250000 / **0x5000** | 0xA0250000 / **0x7000** | no |
| HOST_IF_ACC | **0xA0255000** / 0x1000 | **0xA0257000** / 0x1000 | no |
| HOST_IF_ACC_FW_CODE_RAM / DIST_RAM | (A0 value not captured) | ACC + 0x800 / + 0xC00 | unknown |
| MAC_GENRISC_HOST_REG / WLAN_ARM_LL_MEM / DLM | not captured | 0xA0235000, 0xA0240000, 0xA0260000 | unknown |

Consistency check against the i29 firmware sizes: `host_interface_gen6b.bin` = 12288 = 0x3000 (= Host IF IRAM size), `rx_handler_gen6b.bin` = 16384 = 0x4000
(= RX IRAM), `tx_sender_gen6b.bin` = 62464 < 0x10000 (TX IRAM), `ap_ram_gen6b` 1572864 = 0x180000 (= CPU_IRAM_SIZE). All of them fit the same IRAM windows the community driver already uses
(`wave600_regs.h:31-42`). Gen6 (AX50) images are smaller than their windows. So the download addresses and sizes do not change.

The MaxLinear `ProgModel`/PSD handling is shared by gen6 and gen6b: `progmodel.c` has no A0/B0 condition and `IF_CARD_G6_OR_G7` is the only gate. PSD.bin and the `chi_area.sCalibr.sData.pPsdProgmodelAddress` path are common.
The SHRAM CHI layout (`shram_ex.h`, `mtlk_mmb_drv.c`) has no A0/B0 conditionals in 8.5.2 (`shram_ex.h` has no chip `#if`s at all). This was checked only for that header, not for the CHI structures in other headers (`mtlkhal.h`, `mmb_ops.h`).

### Q3. `.scd` files and `shared_header_checksum.txt` (confidence: medium, by absence of evidence)

- No source file in the driver tree I inspected (`hw_mmb.c` firmware sections, `mtlk_df_fw.c`, `progmodel.c`) references `.scd`, `fw_scd_file` or `shared_header_checksum`. The driver only calls `request_firmware()` by the names listed in Q1.
- The path search API needs authentication, so I could not do a repository-wide grep; only the files named above were read (about 400 kB of `hw_mmb.c` of 575 kB; the last 75 kB were not read).
- Inference: `.scd` (about 280 kB `fw_scd_file.scd`, plus per-image `*.scd`) and the 32-byte checksum are firmware-build metadata (most likely "scd" = a symbol/trace or logger database for the debug tools `fw_logger`/`wave_dumper`, and the checksum = hash of the shared host/firmware header so tools can detect a mismatch). They are probably not loaded by the kernel driver. Treat as debug-only until confirmed on the i29 (`strings`/`grep` over `mtlk.ko` for "scd" and "checksum" would settle it).

### Q4. Porting effort to add a gen6b path to the community driver (confidence: medium)

Hard-coded gen6 spots found in the community driver and their classification:

| Community driver location | gen6 assumption | Gen6b change | Class |
|---|---|---|---|
| `wave600_fw.h:11-20` | file names `*_gen6*`, `ap_ram_gen6_wrx_600_real_phy.bin` | `*_gen6b*`, `ap_ram_gen6b_wrx_600b_real_phy.bin`; choose by `wdev->chip_id` (0x0900 vs 0x0910, already read in `wave600_pci.c:95`) | trivial |
| `wave600_cal.c:548-640` | `ProgModel_gen6_{Common,Ant_Tx,Ant_Rx}.bin` | `ProgModel_gen6b_*.bin`. Sizes grew (Common 48000 to 56000); check the buffer and chunk limits | trivial (check sizes) |
| `wave600_fw.c:118-122` | picks `host_interface_gen6_dc_mode0.bin` when `!aux` | `host_interface_gen6b_dc_mode0.bin` (dc_mode0..3 present); 12288 B still fits `IFCPU_IRAM_SIZE` | trivial |
| `wave600_regs.h:31-48` | IRAM windows, `SHARED_RAM_BASE 0x300000`, size 0x40000 | identical windows per the vendor headers. Shared RAM is 0x50000 in both vendor headers; the community uses 0x40000 (works already on AX50) | none |
| `wave600_ipc.c:1412`, `wave600_dma.c:118` | HOST_IF_ACC at BAR0+0x255000 (ring counters) | **0x257000** on B0. The ring counter addresses are read from the CHI area as full BAR0 offsets (per the code comment), so they probably follow the firmware automatically. Any literal 0x255000 or 0x2550cc elsewhere must be found and fixed (my grep found only comments) | moderate (verify) |
| `wave600_stats.c` (`stat_find_type`, struct tables, `WAVE600_GEN6_*`) | statistics DB layout of `StatisticsDb_t_wave600` | `StatisticsDb_t_wave600b` differs; the community code already parses a type table found at runtime, which may tolerate the change. Counters may be wrong or missing | moderate (non-fatal: stats only) |
| `wave600_ipc.h` structs (`wave600_chi_area`, UMI message structs, `WAVE600_GEN6_MAX_SID 256`, `NUM_OF_BANDS`) | gen6 layout | Unknown whether FW_WLAN6.1.1.72 changed any UMI message layout versus the FW used by AX50. Vendor 8.5.2 has no A0/B0 conditionals in the driver message paths I read, which suggests the UMI/CHI protocol is the same for both | moderate to hard (unverified) |
| `wave600_cal.c:175-218, 393` | CIS template parsing (0x60/0x61/0x63/0x64), `AFE_CALIBRATION_DATA_SIZE_GEN6` 19 | i29 card is type 0x61 rev **E**, AX50 rev **F**; layout changes between revisions are possible | moderate (verify with the real cal dump) |
| `wave600_hw.c` (PLL/reset/CPU release) | A0 sequence (shared `mtlk_ccr_pcieg6_a0_b0_common_src.h` in the vendor) | same vendor code for A0 and B0, so the sequence should be identical | none, probably |

Estimate:
- Names, constants, chip-ID switch, firmware selection: 0.5 to 1 day.
- First boot attempt up to the CHI magic handshake (`wave600_fw_wait_chi_magic`), debugging register/memory-map differences with UART logs: 2 to 5 days.
- Getting the UMI/IPC handshake and the radio start working if message layouts did change: 1 to 3 weeks (strongly depends on whether a diff exists).
- Total to "radios come up and scan": roughly 1 to 3 weeks of focused work if the protocol is unchanged, 4+ weeks if it changed.

Main risk: firmware/driver ABI mismatch. Gen6b firmware (FW 6.1.1.72, Dec 2020) is newer than the AX50 gen6 firmware the community driver was reverse-engineered
against, and the UMI/CHI structures in the community code were validated only against gen6 images. A wrong struct size is silent corruption or a firmware hang with a 5 s CHI timeout, and each iteration needs a reboot of the router. Secondary risks: the second dual-PCI endpoint (ChipID 0x0000) and the HOST_IF_ACC move.

### Q5. Other public gen6b / WAV600 rev B drivers (confidence: medium)

- The only open driver is the vendor one above (prpl Foundation `iwlwav-dev`; it supports A0, B0, D2 and gen7, so B0 is natively supported). It targets Linux 4.9/4.19 with mac80211-backports and an LTQ/PPA platform, and is a big, invasive port to 6.12.
- Searches found no community port of gen6b (OpenWrt forum, GitHub, BoxMatrix). BoxMatrix only lists AVM firmware blobs `ap_ram_gen6b_wrx_600b_real_phy.bin` and `mtlk.ko` (https://www.boxmatrix.info/wiki/ap_ram_gen6b_wrx_600b_real_phy.bin, https://boxmatrix.info/wiki/WAV600).
- The AX50 port (mordesku) is the only mainline-style community effort; no evidence it handles B0.
  This is a negative search result, not proof.

## 3. Gen6 vs gen6b summary mapped to community driver files

| Aspect | gen6 (A0, 0x0900) | gen6b (B0, 0x0910) | Community file | Effort |
|---|---|---|---|---|
| Chip name in file names | `gen6` | `gen6b` | `wave600_fw.h` | trivial |
| ap_ram suffix | `_wrx_600` | `_wrx_600b` | `wave600_fw.h` | trivial |
| ProgModel names | `ProgModel_gen6_*` | `ProgModel_gen6b_*` | `wave600_cal.c` | trivial |
| Host IF image | `host_interface_gen6[_dc_mode0]` | `host_interface_gen6b[_dc_modeN]` | `wave600_fw.c` | trivial |
| IRAM windows | as in `wave600_regs.h` | same | `wave600_regs.h` | none |
| HOST_IF_COUNTERS / ACC | 0x250000 (0x5000) / 0x255000 | 0x250000 (0x7000) / 0x257000 | `wave600_ipc.c`, `wave600_dma.c` | moderate |
| Statistics DB | `..._wave600` | `..._wave600b` | `wave600_stats.c` | moderate |
| Register headers (HwRegs) | WAVE600 | WAVE600B (contents unread) | `wave600_hw.c` | unknown |
| `.scd`, checksum | n/a | not loaded by the driver (inferred) | none | none |
| UMI / CHI structs | gen6 | no A0/B0 conditionals found | `wave600_ipc.h`, `wave600_umi.c` | unverified |
| Calibration card rev | F (AX50) | E (i29) | `wave600_cal.c` | unverified |

## 4. Not verified

- Whether the i29's vendor driver 6.1.0 differs from branch `ugw-8.5.2-cleanup` in the A0/B0 handling (no branch diff was done).
- Contents of `HwRegs/WAVE600B/*`, `Statistics/WAVE600B/*` and the last ~10 kB of both `HwMemoryMap.h` files (tool truncation); so the register-level A0/B0 delta is unknown.
- Whether the UMI message structures or CHI area layout changed between FW gen6 (AX50) and gen6b (FW 6.1.1.72); I did not compare them with the community headers field by field.
- `mtlk_ccr_get_fw_info()` (per-image load addresses) and the last 75 kB of `hw_mmb.c` were not read.
- The `.scd` and checksum roles are inferred from absence in the files read; no repository-wide search was possible (GitLab search API requires login). A local clone of the repo (`git clone --depth 1 -b ugw-8.5.2-cleanup`) and a real `grep -r` would close Q3 and the A0/B0 diff in minutes.
- No code was built or run. Effort estimates are judgment, not measured.

## 5. Protocol comparison (UMI/CHI, PSDB)

Date: 2026-12-14. Method: local clone of `ugw-8.5.2-cleanup` (b6ae17b) plus raw `mhi_umi.h`, `shram.h` from `ugw-8.4.1`, `ugw_8.4.2`,
`hotfix/merge_prplmesh_patches_to_latest`, `ugw-8.4.2-cleanup`, `ugw-8.5.2`; message-ID enums computed by script (not read by eye);
the i29 stock `mtlk.ko` (1,730,044 B, from the V1.0.0.8 image, squashfs at 0x200040) and `PSD.bin` (108,828 B) were extracted and scanned.
At the time, nothing was run on hardware. Scratch files live in the session scratchpad only (nothing added to the repo).

### 5.1 Branches (answers step 1)

Remote has no tag or branch named after driver 6.1.0. Tags: `ugw_8.4.2.60(-cleanup)`, `ugw_8.5.2.10(-cleanup)`, `8.5.2.10`. Branches as in section 1.
Message enum (`mhi_umi.h`, `_UMI_Msgs`) by branch: `ugw-8.4.1` = 151 entries (SET_MIB=0), `ugw_8.4.2` = `hotfix/...` = `ugw-8.4.2-cleanup` = 128 entries
(DOWNLOAD_PROG_MODEL=0), `ugw-8.5.2` = `-cleanup` = same numbering as 8.4.2 plus 10 appended entries (`UMI_TOTAL_NUM_MSGS` 126 -> 136).
So there are exactly two numbering generations: "old" (8.4.1) and "new" (8.4.2 / 8.5.2).

### 5.2 Main finding: the community message IDs are the OLD numbering, the i29 firmware uses the NEW one (confidence: high)

Evidence A (community vs vendor). Every community ID in `wave600_ipc.h` matches the `ugw-8.4.1` enum (`0x0400|enum`), e.g. SET_KEY 0x05, ADD_VAP 0x1F,
SET_BSS 0x21, STA_ADD 0x3B, PLATFORM_DATA_FIELDS 0x57, HDK_CONFIG 0x50, ENABLE_RADIO 0x5C, ANT_TX/RX 0x80/0x81, SET_MIB 0x00, ACTIVATE 0x03.
Exceptions that match no enum (AX50 firmware is a later 8.4.1-lineage build): REG_DOMAIN 0x8B (8.4.1: 0x88; 0x8B = DUTY_CYCLE_SET there),
GET_STATISTICS_DATA 0x60 (8.4.1: TEST_BUS_ENABLE), CHI ext IDs CARD_CFG=12 / STATS_MANAGER=7 (`wave600_chi.h:14-15`; 8.4.1: 10 / FRAGMENTATION_RING=7).

Evidence B (i29 `mtlk.ko`). Scan of MIPS `addiu/ori $rt,$zero,imm` immediates in `mtlk.ko` for the 0x04xx request IDs of both numberings
(hits = number of instructions loading that constant):

| Message | old ID : hits | new ID : hits |
|---|---|---|
| ADD_VAP | 0x041F : 0 | 0x0411 : 8 |
| SET_BSS | 0x0421 : 0 | 0x0413 : 4 |
| STA_ADD | 0x043B : 0 | 0x0425 : 3 |
| SET_ANTENNAS | 0x0418 : 0 | 0x040D : 2 |
| HW_DEPENDENT_CONFIG | 0x041C : 0 | 0x040F : 1 |
| SET_REG_DOMAIN_CONFIG | 0x0488 : 0 | 0x046E : 1 |
| PLATFORM_DATA_FIELDS | 0x0457 : 0 | 0x043E : 1 |
| SET_AFE_CALIBRATION_DATA | 0x0459 : 0 | 0x0440 : 1 |

Every discriminating message points to the NEW numbering (the ones with hits on both sides, e.g. SET_KEY, are ambiguous and prove nothing).
Caveat: the immediate scan is heuristic (a constant can be reused for other purposes); 8 of 8 discriminators agreeing is strong, not a proof. Disassembling
`mtlk_hw_psdb_send_fields` in `mtlk.ko` (the function stores `UM_MAN_PLATFORM_DATA_FIELDS_REQ` into `man_entry->id`, `hw_mmb.c:13023`) would settle it.

Consequence: the NEW numbering has NO `UMI_MAN_SET_MIB`, `GET_MIB`, `ACTIVATE`, `GET_MAC_VERSION`, `VAP_DB`, `SW_RESET_MAC`-style legacy entries
(25 old-only names, e.g. `UMI_MAN_SET_MIB`, `UMI_MAN_GET_MIB`, `UMI_MAN_ACTIVATE`, `UMI_MAN_GET_MAC_VERSION`, `UMI_MAN_VAP_DB`, `UMI_MAN_HE_MU_OPERATION_CONFIG`;
`grep MIB mhi_umi.h` in `ugw_8.4.2` returns nothing). The community driver uses these in: `W600_MIB_PRE_ACTIVATE/SPECTRUM_MODE/IEEE_ADDRESS`
(`wave600_umi.h:22-29`), `wave600_send_mib_*`, `wave600_send_vap_db_add/del`, `WAVE600_UM_MAN_ACTIVATE_REQ`, `GET_MAC_VERSION`, `SW_RESET_MAC`,
`DATA_PATH_INIT`. These are the activation/VAP-creation steps of the AX50 protocol; on the i29 firmware they must be re-expressed with the new-generation
messages (ADD_VAP carries `sBSSID`, SET_CHAN carries width, MBSS_PRE_ACTIVATE exists as a message). This is a re-design of the bring-up sequence, not a renumbering.

### 5.3 Field-by-field results

| Item | Community (file:line) | Vendor evidence | Result | Conf. |
|---|---|---|---|---|
| Message numbering | `wave600_ipc.h:46-193` | `mhi_umi.h` enums per branch; i29 `mtlk.ko` scan (5.2) | DIFFERS: whole table shifts (e.g. ADD_VAP 0x1F -> 0x11, ENABLE_RADIO 0x5C -> 0x43, PLATFORM_DATA_FIELDS 0x57 -> 0x3E, ANT_TX/RX 0x80/81 -> 0x66/67) | high |
| Legacy MIB/ACTIVATE/VAP_DB path | `wave600_umi.h:22-29`, `wave600_umi.c` | absent in 8.4.2+ enum | NOT PRESENT on i29: needs new sequence | high |
| HDK/ant config msg | `WAVE600_UM_MAN_HDK_ANT_CONFIG_REQ 0x7E` | old `UMI_MAN_HDK_SET_ANT_CONFIG`; new `UMI_MAN_HDK_PREPARE_ANT_CONFIG` 0x65 | renamed/renumbered; struct `UMI_HDK_SET_ANTENNA_REQ` changed type name only (`antennaParameters_t` -> `ANTENNA_PARAMETERS`, check size) | medium |
| Struct layouts 8.4.1 vs 8.4.2 | 23 cited structs | script diff of normalised struct bodies | IDENTICAL for 23 (SET_KEY, WMM, 802.1X, SID, SET_ANTENNAS, RSSI cal, reg domain, TS_VAP, ENABLE_RADIO, ...); DIFFER: `UMI_STA_ADD` (`u8VHT_Mcs_Nss[8]` -> `u32[2]`, same 8 bytes), `UMI_BF_MODE_CONFIG` (+`getSetOperation`, same size), `UMI_HDK_SET_ANTENNA_REQ` | high (headers) |
| Struct layouts 8.4.2 vs 8.5.2 | - | same script | 8.5.2 adds: `UMI_SET_BSS` +TWT/`beaconPhyMode` fields, `UMI_STA_ADD` `u16HE_6ghz_Cap_Info` (was Reserved[2]), `UMI_SET_ANTENNAS` `getSetOperation`, `UMI_TS_VAP_CONFIGURE` field order, `UMI_SET_KEY`/`802_1X`/`WMM` reserved padding. Which of 8.4.2 or 8.5.2 the i29 FW 6.1.1.72 follows is UNKNOWN (message numbering is identical, so only struct sizes differ) | medium |
| UMI_PLATFORM_DATA_FIELDS | `wave600_cal.h:74` buffer `(2+62*2)*4` = 504 B | `mhi_umi.h:1345-1352`: `NUM_PLATFORM_DATA_FIELDS 64` words + Status[4]; `PSDB_MAX_NUM_FBLOCKS = (64-2)/2 = 31` (`mtlk_psdb.c:338`) | community limit of 62 single fields exceeds the 31 the firmware message holds; harmless for the i29 (only 13 single fields) but wrong | high |
| CHI/shared header, ext IDs | `wave600_chi.h:14-15` (12, 7) | `shram.h`: CARD_CONFIGURATION = 10 (8.4.1), 9 (8.4.2), 9 (8.5.2); 8.4.1 has extra LOGGER_RD ext (id 8) | DIFFERS: i29 likely uses ext id 9 for card cfg; STATS_MANAGER id 7 does not exist in any public branch (7 = FRAGMENTATION_RING) | medium (i29 value not read from firmware) |
| Chip-revision / version conditionals in message path | - | `grep` for A0/B0/gen6b in message code: none; only fw names, stats DB, regs headers (section 2) | none found | medium |
| UMI struct sizes tied to firmware version number | - | no interface-version handshake found in `hw_mmb.c` start-up (read via `mtlk_ccr_get_fw_info`, version word at 0x10) | not found | low |
| `shared_header_checksum.txt` | - | no occurrence in the whole 8.5.2 tree (`grep -rIli`) | not used by the vendor driver or build; it is a firmware-package artifact (hash of the shared headers on the FW side). `mtlk.ko` contains no such string (not verified: `strings` unavailable here, checked by absence of hits in the build tree only) | medium |
| `*.scd` | - | `support/mtlkfront.sh:198` passes `$logger_origin_name.scd` to `logprep.pl` (logger preprocessor, `logmacros.c/h`); `.gitignore:24`, `Makefile:135`, `tools/mtlkroot/Makefile:62` clean them | build-time logger string database (log-ID to format string) for the FW/driver logger decoder; not loaded at run time | high |

### 5.4 PSDB (`PSD.bin`) answer (lead finding)

- i29 PSD.bin (parsed by script): 100+ platform blocks of 67 rows each: 13 single-word fields + 54 table references. The gen6b blocks (chip 0x910) include hw_type 0x61 with revisions 0x41-0x4E; the card's `0x61`/`E` block is at file offset 0x57D0. Of its 54 table refs only 25 are non-zero (<= `WAVE600_PSDB_MAX_TABLES` 48, so the table array is fine). Field IDs seen: 0x1,0x2,0x3,0xB,0xC,0x4-0x9,0xA,0xD (`0xA` is not in the vendor list of `mtlk_psdb.h:349-361`; it is passed through as a raw field in both drivers).
- Vendor has no row cap on the block: `psdb_copy_table()` (`mtlk_psdb.c:716-764`) only checks marker, offset and `nwords <= PSDB_MAX_NUM_TABLE_WORDS` (the host-only HW_POWER_LIMIT table is exempt). The vendor limit applies to the single-word fields only (31, `mtlk_psdb.c:1851`).
- Therefore the community `nrows > 62` test in `wave600_psdb_parse()` (`wave600_psdb.c:213`) is the only blocker: raise it (bound by file size) and keep the `nfld` cap, preferably at 31 instead of 62 (`wave600_psdb.c:262`, `wave600_cal.h:74`).
- The 0x330000 table (CCA thresholds, `PSDB_FIELD_CCA_TH_CFG`) and 0x010000 (regulatory) are present in the i29 block and are host-only in both drivers.

### 5.5 Revised effort estimate

Previous estimate (section 4): 1-3 weeks if the protocol is unchanged, 4+ weeks if changed. The protocol HAS changed at the message-ID level and the
MIB/ACTIVATE bring-up is gone, so the "unchanged" scenario is ruled out (confidence high for numbering, medium for exact struct versions).

| Work package | Estimate |
|---|---|
| Names/constants/chip-ID switch, PSDB limit, ProgModel names, HOST_IF_ACC (section 4 items) | 1-2 days |
| Regenerate the whole message-ID table for the new numbering (mechanical, can be script-generated from `mhi_umi.h` 8.4.2) and make it selectable by chip ID or by a runtime probe | 1-2 days |
| Re-design bring-up without SET_MIB/ACTIVATE/VAP_DB/GET_MAC_VERSION using the vendor sequence (`core.c`, `mtlk_core_*` in the 8.5.2 tree as reference); structs STA_ADD/BF_MODE/HDK ant/SET_BSS to the right version | 1-2 weeks (iterative, each try = reboot, 5 s CHI timeouts) |
| CHI extension IDs, stats-manager ext (does not exist in public trees), stats DB `wave600b` | 2-4 days (stats can be deferred) |
| Calibration card rev E, 5 GHz/2.4 GHz radio bring-up to "beacon on air" | 3-7 days |
| Total to "radios scan/beacon" | about 3-5 weeks of focused work; 2 weeks best case if only struct padding differs; 6+ weeks if the i29 FW is neither 8.4.2 nor 8.5.2 struct-wise |

### 5.6 Concrete code changes for the community driver (file -> change)

| File | Change |
|---|---|
| `wave600_ipc.h` (lines 46-193, 188-193, 446-545) | replace the old-numbering IDs by a table keyed by firmware generation (new numbering from `ugw_8.4.2` `mhi_umi.h`); drop or stub MIB/ACTIVATE/VAP_DB/GET_MAC_VERSION/SW_RESET_MAC |
| `wave600_umi.h`, `wave600_umi.c` | remove `W600_MIB_*` path; rebuild pre-activate/spectrum/IEEE-address handling with `UMI_MAN_MBSS_PRE_ACTIVATE`, `UMI_SET_CHAN`, `UMI_ADD_VAP.sBSSID`; adapt `UMI_STA_ADD`, `UMI_BF_MODE_CONFIG`, `UMI_SET_BSS` (8.4.2 vs 8.5.2) |
| `wave600_chi.h:14-15`, `wave600_fw.c:161` | card-config ext ID 9 (verify on hardware); stats-manager ext lookup by presence, not hard ID |
| `wave600_psdb.c:213,262`, `wave600_cal.h:74` | raise `nrows` limit (e.g. `<= 128`, file-size bound); cap single fields at 31 and shrink `fields_msg` to 264 B; keep `WAVE600_PSDB_MAX_TABLES` (25 used, raise to 64 for margin) |
| `wave600_fw.h/.c`, `wave600_cal.c` | gen6b file names (section 4) |
| `wave600_ipc.c:1412`, `wave600_dma.c:118`, `wave600_regs.h` | HOST_IF_ACC 0xA0257000 / counters 0x7000 for chip 0x0910 |
| `wave600_stats.c` | `StatisticsDb_t_wave600b` layout; make stats optional on gen6b |

### 5.7 Still unverified

- The i29's exact struct generation (8.4.2 vs 8.5.2 vs a build in between): needs disassembly of `mtlk.ko` (payload sizes passed to the txmm for SET_BSS/STA_ADD/SET_KEY) or a probe on hardware.
- The 5.2 immediate scan is heuristic; the `PLATFORM_DATA_FIELDS` ID should be confirmed by reading `mtlk_hw_psdb_send_fields` in a disassembly.
- i29 CHI extension IDs (9 assumed) and whether a stats-manager extension exists in FW 6.1.1.72.
- Content of `HwRegs/WAVE600B/*` and `StatisticsDb_t_wave600b` (not diffed); the first-boot register/MemoryMap differences of section 2.
- Whether the AX50 (community) firmware really is a later 8.4.1-lineage build: inferred from ID matches only; its binary was not inspected.
- `mtlk.ko` was not searched for `.scd`/`checksum` strings (no `strings` tool); that conclusion rests on the vendor build tree.

## 6. mtlk.ko disassembly (struct generation, IDs, bring-up)

Date: 2026-12-15. Method: static disassembly of the stock i29 `mtlk.ko` (driver 6.1.0, MIPS32 BE, `.symtab` + `.rel.text` present; Python capstone + pyelftools in a throw-away container). Payload sizes read from the `man_entry` fields written after `mtlk_txmm_msg_init_with_empty_data` (id = halfword at +0, payload ptr at +4, payload size = halfword at +8). Header struct sizes computed with `mips-linux-gnu-gcc` (o32, big-endian, packed as declared) from `mhi_umi.h` of `ugw_8.4.2` and `ugw-8.5.2`, other headers from the `ugw-8.5.2-cleanup` clone. Sanity check of that method: all 8.4.2 sizes match the stock sizes (below), so the borrowed dependency headers are not distorting anything. 8.4.2, hotfix and 8.4.2-cleanup `mhi_umi.h`/`shram.h` are byte-identical. Many static functions have no symbol (gaps between named functions); those are identified by their message ID and strings. Nothing was run on hardware; no vendor binary or disassembly is in the repo.

Verdict: **the i29 (FW 6.1.1.72, driver 6.1.0) is 8.4.2 generation: new message numbering, 8.4.2 struct layouts, 8.4.2 CHI layout. Not 8.5.2, not 8.4.1.**

### 6.1 Q1 struct generation (confidence: high)

Stock payload size = constant stored to `man_entry` size field (or memset length) at the send site. Rows where 8.4.2 and 8.5.2 differ:

| Message | ID | Stock bytes (site) | 8.4.2 | 8.5.2 | Fits |
|---|---|---|---|---|---|
| UMI_SET_BSS | 0x413 | 68 (`mtlk_core_set_bss`, `core_on_rcvry_configure`) | 68 | 72 | 8.4.2 |
| UMI_ADD_VAP | 0x411 | 71 (`mtlk_mbss_send_vap_activate` +0x700, `wave_radio_calibrate`) | 71 | 68 | 8.4.2 |
| UMI_SET_KEY | 0x402 | 58 (`_core_set_umi_key`) | 58 | 60 | 8.4.2 |
| UMI_CALIBRATE_PARAMS | 0x43a | 44 (`send_calibrate`) | 44 | 72 | 8.4.2 |
| UMI_SET_WMM_PARAMETERS | 0x405 | 34 | 34 | 36 | 8.4.2 |
| UMI_802_1X_FILTER | 0x42d | 5 (`_mtlk_send_filter_req`) | 5 | 8 | 8.4.2 |
| UMI_MULTICAST_ACTION | 0x43d | 7 (`mtlk_core_mcast_notify_fw`) | 7 | 8 | 8.4.2 |
| UMI_NFRP_CONFIG | 0x470 | 2 (`wave_core_set_nfrp_cfg`) | 2 | 4 | 8.4.2 |
| UMI_UNSOLICITED_SET | 0x47c | 16 (`_wave_unsolicited_frame_template_push`) | 16 | 12 | 8.4.2 |
| UMI_HDK_USER_DEMAND | 0x419 | 16 | 16 | 8 | 8.4.2 |
| UMI_TS_VAP_CONFIGURE | 0x44c | 12; fields stored at vapId@1, enableBa@2, amsdu@3, windowSize@4, Status@8 | 12, same order | 12, windowSize@0 | 8.4.2 (field order) |
| CHI `VECTOR_AREA` | - | memset 0x1b8 (440), card-cfg ext at +0x198 | 0x1b8 | 0x208 | 8.4.2 |

Same size in both generations (not discriminating): UMI_STA_ADD 0x425 = 128 (memset 0x80; rssi stored at +0x7b, matches both layouts), UMI_SET_ANTENNAS 0x40d = 4 (status/reserved bytes zeroed), UMI_BF_MODE_CONFIG 0x453 = 4, UMI_HDK_SET_ANTENNA_REQ 0x464 = 8, UMI_ENABLE_RADIO 0x443 = 8, UMI_HW_DEPENDENT_CONFIG 0x40f = 16, UM_SET_CHAN_PARAMS 0x40b = 216, tpcAntParams 0x435 = 200, UMI_HDK_CONFIG 0x437 = 27, UMI_SET_REG_DOMAIN_CONFIG 0x46e = 4, UMI_ATF_QUOTAS 0x45f = 564, UMI_STATIC_PLAN_CONFIG 0x460 = 192, PLATFORM_TABLE 0x43f = 8. `UMI_MBSS_PRE_ACTIVATE` 0x439 is sent with 16 bytes (`mtlk_get_umi_mbss_pre_activate_size`). 11 discriminating structs, all 8.4.2, none 8.5.2. Residual risk: struct fields of equal size could still differ from the 8.4.2 header; checked field-by-field only for TS_VAP, STA_ADD (rssi) and SET_ANTENNAS.

PLATFORM_DATA_FIELDS (0x43e): payload size is `nfields * 4` (variable, up to 64 words = 0x100); Status byte read at payload+0x100. Struct is 260 B in both generations.

### 6.2 Q2 message IDs (confidence: high, NEW numbering confirmed)

`mtlk_hw_psdb_send_fields`: `addiu $v1,$zero,0x43e` at +0x40 then `sh $v1,0($v0)` (man_entry->id) at +0x94, i.e. 0x043E = `UM_MAN_PLATFORM_DATA_FIELDS_REQ` (new numbering; old would be 0x0457). Same pattern in 121 send sites (script over the whole `.text`, ID constant + size halfword on the same base register). Function -> ID, all equal to `UMI_Msgs` index + 0x400 of `ugw_8.4.2`:

| Function (stock symbol) | ID | Name |
|---|---|---|
| `mtlk_hw_psdb_send_fields` / `_send_table` | 0x43e / 0x43f | PLATFORM_DATA_FIELDS / PLATFORM_TABLE |
| `mtlk_efuse_eeprom_load_to_hw` | 0x440 / 0x441 / 0x442 | SET_AFE_CALIBRATION_DATA / RFIC_CALIBRATION_DATA / RSSI_CAL_PARAMS (variable length: 1 length byte + data, so not size-discriminating) |
| `mtlk_mbss_send_vap_activate` | 0x439, 0x411 | MBSS_PRE_ACTIVATE, ADD_VAP |
| `mtlk_core_set_bss` | 0x413 | SET_BSS |
| `wave_radio_calibrate` | 0x411, 0x412 | ADD_VAP (calibration VAP), REMOVE_VAP |
| `core_cfg_send_set_chan` | 0x40b | SET_CHAN |
| `_mtlk_mmb_send_hw_dep_cfg` | 0x40f | HW_DEPENDENT_CONFIG |
| `mtlk_hw_send_hdk_antennas_config`, `mtlk_hw_send_hdk_prepare_ant_config` | 0x464, 0x465 | HDK_SET_ANT_CONFIG, HDK_PREPARE_ANT_CONFIG |
| `wave_progmodel_load` | 0x40e | DOWNLOAD_PROG_MODEL_PERMISSION |
| `wave_radio_read_hdk_config` | 0x437 | HDK_CONFIG |
| `core_cfg_country_code_set` | 0x46e | SET_REG_DOMAIN_CONFIG |
| `mtlk_core_cfg_send_active_ant_mask` | 0x40d | SET_ANTENNAS |
| unnamed "EnableRadio FW request" handler | 0x443 | ENABLE_RADIO |
| `mtlk_hw_mmb_stop_card_finalize` (teardown) | 0x407 | SW_RESET_MAC (exists, see 6.5) |
| unnamed data-path step | 0x408 | DATA_PATH_INIT (88 B) |
| `_mtlk_mmb_send_fw_log_severity` | 0x620 | DBG class: LOGGER_SET_SEVERITY (12 B) |
| `core_ap_remove_sta`, `core_remove_sid` | 0x426, 0x42a | STA_REMOVE, REMOVE_SID |

Full table: generate from `ugw_8.4.2` `_UMI_Msgs` (128 entries, `UMI_TOTAL_NUM_MSGS` 0x47e-0x400 = 126 requests). No ID of the old numbering (0x041F ADD_VAP, 0x0421 SET_BSS, 0x0457 ...) is used anywhere.

### 6.3 Q3 CHI extension IDs (confidence: high for IDs and layout; medium for the unread caps extensions)

The stock driver does not look extensions up by ID. It uses the fixed 8.4.2 `VECTOR_AREA` (0x1b8 bytes at `hw+0x5d0`, byte-swapped copy of the shared-RAM area) and, in the `HW_WAIT_CHI_MAGIC` check, validates `{magic 0xBEADFEED, id, size}` of six extensions in fixed order:

| Extension | ID checked | Data size |
|---|---|---|
| CALIBR | 1 | 12 |
| MIPS_CONTROL | 2 | 4 |
| LOGGER | 3 | 8 |
| LOGGER_BUF_INFO | 6 | 24 |
| FRAGMENTATION_RING | 7 | 8 |
| DEBUG | 8 | 12 |

Offsets match the 8.4.2 `shram.h` exactly (basic 0xec, calibr +0xec, ..., card-config +0x198, total 0x1b8). The stations/vaps caps extensions (IDs 4, 5) are not in the check table; their consumers were not located. **Card configuration: ID 9**, written by the HOST before firmware load (header magic 0xBEADFEED, id 9, size 0x14, 5 data words: band cfg, PCIe cfg, platform type, master VAP id band0/band1), then the whole 0x1b8 block is copied to shared RAM (step `HW_CHI_INIT` precedes `HW_LOAD_FIRMWARE`; tying that writer to the step name is inferred). **No stats-manager extension exists** (ID 7 = fragmentation ring, 8 = debug); the community IDs 12/7 are an AX50-firmware artefact. The 8.5.2 extra extension (ID 10, WHM buffers; `VECTOR_AREA` 0x208) is absent.

### 6.4 Q4 bring-up sequence (R = read in code, I = inferred)

Phase A, driver probe (`mmb_drv INIT` step table, R, from STARTCTRL strings + call order):

| # | Step | UMI messages |
|---|---|---|
| 1 | HW_CARD_INIT, PCI IRQ alloc, tasklets, MAC_RESET | none (R) |
| 2 | `mtlk_hw_mmb_start_card`: POWER_ON, BIST_READ, INIT_PLL, CHI_INIT, LOAD_FIRMWARE, RUN_FIRMWARE, WAIT_CHI_MAGIC (6.3 check), rings (FifoQ/DAT/MAN/DBG/BSS, TX/RX), RX buffers, CALIBRATION_CACHE (uses `pPsdProgmodelAddress`), MIPS_CONTROL, FW_LOGGER | none (R) |
| 3 | `wave_radio_init` (host objects, VAP/netdev create), TXMM_INIT, TXDM_INIT | none (R) |
| 4 | `mtlk_hw_mmb_start_card_finalize`: TXMM start, TXDM start, DATA_PATH_REGISTER, DATA_PATH, HW_DEP_CFG, FW_LOG_SEVERITY, RX_PEND_TIMER, STATISTICS | DATA_PATH_INIT 0x408 (I: step), HW_DEP_CFG 0x40f, 0x620 (R) |
| 5 | `wave_radio_init_finalize` (vap start, antenna cfg update) | none (R) |
| 6 | `wave_radio_calibrate` ("Pre-calibration"): progmodel download, CCA threshold, efuse/eeprom data, PSDB, HDK ant, temporary VAP, calibrate per width, remove VAP | 0x40e; ProgModel_* data written through CCR, not UMI (R); CCA_TH 0x44f; AFE 0x440, RFIC 0x441, RSSI cal 0x442; PLATFORM_DATA_FIELDS 0x43e, PLATFORM_TABLE 0x43f x N; HDK_SET_ANT_CONFIG 0x464; ADD_VAP 0x411 (71 B); CALIBRATE 0x43a (I: inside the 20/40/80/160 MHz loops, callers unresolved); REMOVE_VAP 0x412 |
| 7 | RCVRY_INIT_FINALIZE, BSS_TX_TIMER | none |

Phase B, first VAP up (hostapd start; R unless noted): `core_cfg_set_chan` -> if core stopped `mtlk_mbss_send_vap_activate` [PRE_ACTIVATE 0x439, 16 B, only if needed] -> net state ACTIVATING -> ADD_VAP 0x411 (BSSID from PDB, basic rates) -> `core_cfg_set_tx_power_limit` (host) -> `core_cfg_send_set_chan`: `mtlk_core_radio_enable_if_needed` (ENABLE_RADIO 0x443, lazy: only when radio mode is OFF) -> SET_CHAN 0x40b (216 B). Then `mtlk_core_set_bss` SET_BSS 0x413 (68 B, from start_ap/change_bss, I), beacon template 0x427 via `wave_beacon_man_beacon_set` (I, size not measured), per station STA_ADD 0x425 (128 B). Optional config pushed after activation (order from `core_on_rcvry_configure`, R): aggregation (TS_VAP 0x44c), admission capacity, radar indication 0x444, test bus 0x447, agg rate limit 0x445, MU OFDMA BF 0x47d, max MPDU 0x452, AMSDU, MU operation 0x44e, RTS mode 0x451, BF mode 0x453, SSB 0x456, freq jump 0x45a, PD threshold 0x468, restricted AC 0x469, fast drop 0x46a, CCA adapt 0x458, coex 0x45e, power limit, duty cycle 0x471/0x449, TXOP 0x45c, retry limit 0x479, active antenna mask 0x40d.

There is no SET_MIB / GET_MIB / ACTIVATE / VAP_DB / GET_MAC_VERSION. Stock function bodies for `core_cfg_set_chan`, `mtlk_mbss_send_vap_activate` and `mtlk_core_radio_enable_if_needed` match `core.c`/`core_config.c` of 8.5.2 in order, so the 8.5.2 sources are a usable reference for Phase B; the one ordering difference found: on 6.1.0 the progmodel is loaded in `wave_radio_calibrate` (Phase A), while 8.5.2 moved it into `mtlk_mbss_send_vap_activate`.

### 6.5 Q5 and extras

| Item | Result | Conf. |
|---|---|---|
| `.scd`, `shared_header_checksum`, `fw_signed_header` / secure boot strings in mtlk.ko | none (string section searched for `scd`, `checksum`, `signed`, `secure`; only EEPROM checksum text exists) | high |
| Firmware file names requested | `ap_ram_%s%s%s_%s_phy.bin`, `host_interface_%s%s.bin`, `rx_handler_%s%s.bin`, `tx_sender_%s%s.bin`, `ProgModel_%s_%s%s.bin`, `cal_wlan%d.bin`, `PSD.bin` (also `tx_sender_%s.bin`, `rx_handler_%s.bin`) | high |
| FW interface version gate at start-up | none: the version word is only printed (`base release %u, curr.release %u`, `hw_get_fw_version` extracts the `FW_` string); the only structural gate is the CHI magic + extension ID/size table of 6.3 | medium (indirect calls not all traced) |
| SW_RESET_MAC 0x407 and DATA_PATH_INIT 0x408 | exist in the new numbering and the stock sends them (stop path / data-path step): correction of the 5.2 statement that SW_RESET_MAC and DATA_PATH_INIT are gone | high |
| Driver identity | `6.1.0_bp.0.27.<git sha>.PcieG6.Release`, build path `iwlwav-driver-uci-release-6.1.0` | high |

Not determinable statically: field layouts of equal-size structs other than the three checked (probe: dump one `UMI_STA_ADD`/`UMI_SET_BSS` payload from the stock driver with `mtlk_dump` enabled, or run the port and compare firmware CFM status), the exact point where DATA_PATH_INIT and CALIBRATE are sent (needs a UART message trace), the caps extensions (IDs 4, 5), and stats DB layout (`StatisticsDb_t_wave600b`, still not diffed).

### 6.6 Updated concrete changes (replaces the affected rows of 5.6)

| File | Change |
|---|---|
| `wave600_ipc.h` | Message IDs = `ugw_8.4.2` `_UMI_Msgs` verbatim (confirmed, not just "new generation"). Keep SW_RESET_MAC 0x407 and DATA_PATH_INIT 0x408; drop only MIB/ACTIVATE/VAP_DB/GET_MAC_VERSION |
| `wave600_ipc.h` structs | Take struct bodies from `ugw_8.4.2` `mhi_umi.h` (not 8.5.2): SET_BSS 68, ADD_VAP 71, SET_KEY 58, CALIBRATE 44, WMM 34, 802_1X 5, MULTICAST_ACTION 7, NFRP 2, UNSOLICITED 16, HDK_USER_DEMAND 16, TS_VAP with windowSize@4, STA_ADD 128. Add `_Static_assert(sizeof(...))` for each |
| `wave600_chi.h`, `wave600_fw.c` | Replace ext-ID lookup by the fixed 8.4.2 `VECTOR_AREA` (0x1b8): host writes card-config ext (magic 0xBEADFEED, id 9, size 0x14) before FW load; validate the six extension headers of 6.3 after CHI magic; no stats-manager ext |
| `wave600_umi.c` | Bring-up per 6.4: Phase A (0x40e, 0x44f, 0x440-0x442, 0x43e/0x43f, 0x464, temp ADD_VAP/CALIBRATE/REMOVE_VAP) and Phase B (PRE_ACTIVATE, ADD_VAP, lazy ENABLE_RADIO, SET_CHAN, SET_BSS); progmodel data via direct memory write after 0x40e |
| `wave600_psdb.c`, `wave600_cal.h` | as 5.6, plus send `nfields*4` bytes (payload size follows the field count) |
| rest of 5.6 | unchanged |

Effect on 5.5: the "6+ weeks, neither 8.4.2 nor 8.5.2" branch is ruled out and the struct work is now a mechanical copy from one known header set; the bring-up design risk drops because 8.5.2 `core.c` mirrors the stock order. Estimate 3 weeks focused (range 2.5-4); the remaining unknowns are the same-size field layouts, `StatisticsDb_t_wave600b`, and hardware iteration cost.

## 7. Driver patch 0001 (2026-12-15, lead)

The findings of sections 5 and 6 are implemented as a patch on the community driver:
[`research/kernel-6.12/wave600-gen6b/`](../../research/kernel-6.12/wave600-gen6b/README.md).

- **What it covers:** message-ID translation (generated table), 13 payload layouts rewritten for
  8.4.2, the 8.4.2 CHI vector area, the stock bring-up order, firmware/ProgModel names and the PSDB
  caps.
- **Status:** it compiles against Linux 6.12.112 and is built by the research CI. It has not been run
  on hardware. The open points are listed in the patch README: the values of the 8.4.2-only fields,
  the calibration-file extraction and the gen6b statistics.

## 8. Several SSIDs: what the sources show (2026-12-15)

Read for patch 0002. Vendor driver: `iwlwav-dev` branch `ugw_8.4.2`. Kernel: `prpl-foundation/intel/linux`, branch `intel-4.9.206`.

| Fact | Where |
|---|---|
| Dual band: 8 VAPs and 127 stations per radio. VAP 7 is the vendor's hidden master VAP. Firmware maximum: 32 VAPs | `hw_mmb.c` `hw_radio_limits_db`, `GEN6_MAX_VAP` |
| VAP IDs are local to a radio. In ring descriptors: VAP in bits 11:8 of word 0, station ID in bits 7:0, radio in the endpoint bit of word 1 | `TX_DATA_INFO_*`, `__wave_hw_rx_hd_decode()` |
| The host tells the firmware the master VAP of each band in the card configuration. The port sends 0, which is its first SSID. Since `0019` we send 23 (2.4 GHz) and 7 (5 GHz), and create this VAP | `hw_mmb.c`, `master_vapid_band[]` |
| Radio pre-activation is sent only when no VAP is active | `core.c` `_mtlk_mbss_preactivate_if_needed()` |
| Group keys use station ID `0x1ff`. The VAP is in the request descriptor (bits 18-23), not in the message | `wave_core_get_all_sta_sid()`, `HIM_DESC_VAP` |
| `mbssIdNumOfVapsInGroup` is 0 unless 11ax MBSSID is configured | `core_pdb_def.h` |
| `UMI_802_1X_FILTER` starts with the status, then the station ID | `mhi_umi.h` |

**Receive path through the switch** (DirectConnect, `grx500-datapath`):

- The two radios share one DMA channel, so the source port in the PMAC header is the same for both. It does not identify the radio.
- The header carries the source sub-interface: byte 4 bits 4:0 (high) and byte 5 (low), i.e. VAP << 8 | station (`struct pmac_rx_hdr`,
  `include/net/datapath_api_gswip30.h`). The vendor driver reads it in `mtlk_mmb_dcdp_rx()`.
- It is filled in because bit 2 of the ingress PMAC table word 4 is 0, "sub-interface from the DMA descriptor". Bits of that word
  (`gsw_flow_core.c` `GSW_PMAC_IG_CfgSet`): 0 PMAC present, 1 default source port, 2 default sub-interface, 3 class enable,
  4 port map enable, 5 default class, 6 default port map, 7 discard errored packets. The port writes 1, 4, 6 and 7.
- MAC learning is off on all 16 ports of the right switch, and unknown traffic goes to the CPU. Linux therefore decides what one SSID
  may send to another.

All of this is read in sources, not measured on the chip.

## 9. Memory, and the two PCIe links (2026-12-16)

**Will Linux 6.12 fit in 128 MiB? Computed from the code and the stock boot log, not measured on the board.**

| Use | KiB | Source |
|---|---:|---|
| Kernel, code and data | 6,412 | `size vmlinux`, trimmed 6.12 |
| Page descriptors and early allocations, about | 1,500 | 32 B per page |
| Packet buffers of the switch (CBM) | 26,624 | Device tree; the stock kernel reserves the same two pools |
| Modules, about | 900 | `size *.ko` |
| Wi-Fi driver: rings, management buffers, statistics, about | 1,500 | Driver source |
| **Wi-Fi driver: receive buffers, before patch 0003** | **about 50,000** | 20,480 buffers of 2.4 KB with their headers. `NumRdsInPool=20480` in the i29's own boot log |
| Left for programs and caches before the patch | about 44,000 | |
| **Left after it** | **about 94,000** | |

- **Patch 0003 removes these buffers.** With DirectConnect the frames go to the CBM buffers and the firmware never uses the host's. The vendor driver allocates none in this mode. *(On the board: the firmware still needs 2,048 of them, about 3.5 MB: `0008`.)* The AX50 has more RAM, so the waste
  did not show there. The bench now announces 20,480 entries, as the i29 does.
- **Without DirectConnect the i29 would still need these 50 MB.** If the switch driver fails to register, expect the Wi-Fi driver to run out of memory, and look at the switch driver first.
- For comparison, the stock system has 121,712 KiB for Linux, 32,768 of them reserved for CBM, and about 33,600 available in use.

**The two PCIe links.** Both bands belong to one chip with two links, and the stock driver takes its interrupts from the first one only. The port does the same: the link whose chip ID reads 0 is parked with its interrupt off
(`wave600_pci.c`), the other one (`0x0910`) requests the interrupt and runs both radios. The i29's boot log agrees: `RCU_BOOT: 0x00003007`, so the strap field the port reads is 0, dual PCI; one `mtlk` interrupt; "PCI AUX Initialization
finished" for the second link. Nothing to change.

## 10. What NexeliaWRT changed in the driver (T42, 2026-12-18)

[NexeliaWRT](https://github.com/nexelia/NexeliaWRT/tree/experimental/ax50-linux-7.3) continues the port we use, on Linux 7.3,
and was run on a real AX50 (with the AX50's firmware, not the i29's). Its `wave600` folder against the port's `04bbf10`: 15
files, a 2,460-line diff, from two commits (`26c5241`, staging of AX50 support; `cd75ae9`, Linux 7.3.7). Read on 2026-12-18,
change by change, against our tree with patches 0001-0004. Nothing of it was run on an i29 at the time of writing.

| # | Change | Taken? | Why |
|---|---|---|---|
| 1 | Client (station) mode: authentication, association, SAE, its own VAP, timeouts | No | The i29 stays an access point; the code is written for one interface per radio, which 0002 replaced |
| 2 | Radio-wide requests sent on VAP 0 | Already done | 0002 sends all of them on `WAVE600_RADIO_VAP` (0) |
| 3 | Station table full: remove the station from the firmware again, return `-ENOSPC` | **Yes, 0005** | Our README's known limit: the 33rd station stayed in the firmware with no host entry |
| 3a | `STA_ADD` refused when the confirmation has a non-zero status | No | Read since: the status is byte 3 of the answer, and this firmware always says "good": the test would never act |
| 4 | Power limit: only offsets of 0, 3, 6 or 9 dB, refused while a station is associated (the AX50 firmware asserts otherwise) | **No, but a risk to check** | See below |
| 5 | TPC ceiling: 20/26 dBm targets, 26 dBm on DFS channels | No | AX50 numbers and a regulatory change that cannot be checked here |
| 6 | 802.1X port closed again when a station loses "authorized" | Later | Depends on the firmware's starting state; to test with the first logs |
| 7 | `get_station`: station flags and 64-bit byte counters; open-SSID stations authorized from the start | **Yes, 0005** | Without it every client of an open SSID shows "not authorized" |
| 8 | Status bytes added to `ADD_VAP`, `TS_VAP`, `MSDU_IN_AMSDU` | No | Our gen6b adaptation already pads these requests: it would pad twice |
| 9 | Read-only `fw_aggregation` file | Later | Needs 8 |
| 10 | `cfg80211_rx_spurious_frame` only on AP and P2P GO interfaces | **Yes, 0005** | Our wiphy also advertises the station type, so the warning path is reachable |
| 11 | MAC address from the calibration file; `wiphy->perm_addr` set | No / to check | The i29's calibration file has a generic MAC (the real one comes from `ethaddr`). `perm_addr` is unset in our tree: to look at on the virtual machine with netifd |
| 12-16 | Dummy netdev allocator, Linux 7 API, a large struct off the stack, more logging, client-mode recovery | No | Linux 7 only, already done in 0002, or client mode |

**The risk from row 4.** Nexelia found that the AX50 firmware asserts when the power limit changes while a station is
associated. Our driver sends that request whenever the TX power changes, with any number of dB, and `i29-thermal` lowers
the TX power precisely when it is hot, that is with clients connected. Whether the i29's firmware (6.1.1.72) has the same
fault is unknown, and neither the fake firmware nor the simulated chip can show it. *(Settled another way: since
`0009` the driver does not send that request while a station is connected, so there is nothing left to try.)*

**The way around it (2026-12-18).** Tenda's own `limitTemperature.sh` never changes the TX power: above 110 C it leaves one
antenna per radio (`iw wlan0 iwlwav sCoCPower 0 1 1`), all of them again after 5 s at 105 C or less. Behind it is
`MC_MAN_SET_ANTENNAS_REQ` (MaxLinear `mtlk_coc.c`), which the vendor driver's automatic power saving also sends all the time
with stations connected. `i29-thermal` now does the same: one **transmit** antenna per radio (receiving stays on all of
them, so the clients need not be told), through `iw phy X set antenna` with our driver (patch 0006 adds it), and the TX
power only as a last resort. On the simulated chip: our driver switches both radios and back, the chip sees
`MC_MAN_SET_ANTENNAS_REQ`. **Open for MaxLinear's driver (plan B):** its `mac80211` refuses `set antenna` on a running radio,
and its CoC vendor command (the one behind `sCoCPower`, OUI `0xAC9A96`, subcommand 60) needs `iw-full` and still answers
`EBUSY` on 6.12; so with plan B `i29-thermal` falls back to the TX power, through the vendor's own driver.

Patch 0005: [`research/kernel-6.12/wave600-gen6b/0005-wave600-corrections-from-NexeliaWRT.patch`](../../research/kernel-6.12/wave600-gen6b/0005-wave600-corrections-from-NexeliaWRT.patch).
