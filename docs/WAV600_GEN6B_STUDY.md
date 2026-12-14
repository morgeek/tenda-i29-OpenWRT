# WAV600 gen6 vs gen6b (chip B0): study for the community `wave600_wifi` driver

Date: 2026-12-14. Status: desk research, nothing built or run on hardware.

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
Nothing was run on hardware. Scratch files live in the session scratchpad only (nothing added to the repo).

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
