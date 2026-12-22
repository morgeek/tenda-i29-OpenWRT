# wave600 driver for the i29: gen6b firmware interface and the patches that make it work (`0001`-`0013`)

**State (2026-12-21):** this is the Wi-Fi of the i29 on Linux 6.12 (plan A). With patches `0001` to `0009` it runs on the
bench i29, installed in flash since 2026-12-20, on both bands: 2.4 GHz WPA2 with 14-15 clients, 5 GHz WPA3 with 3-5, a
7 h 50 night at 83 °C, firmware faults recovered in about 4 s ([HW_FINDINGS §20-22](../../../docs/HW_FINDINGS_2026-12-20.md)).
Open defects and release criteria: [`docs/STABILITY_STATUS.md`](../../../docs/STABILITY_STATUS.md) (D1-D4, R5-R8, R12); Wi-Fi parity scope and acceptance: [`docs/WIFI_6.12_PARITY.md`](../../../docs/WIFI_6.12_PARITY.md).
The sections below `0001` and `0002` were written on 2026-12-15, before the board; their "to check" lists are answered
where the board has answered them.

| Patch | What it does | Proven where |
|---|---|---|
| `0001` | gen6b (chip `0x0910`, firmware 6.1.1.72) message IDs and layouts, bring-up order, CHI area, firmware names, PSD.bin | On the board (2026-12-20) |
| `0002` | Up to 8 SSIDs per radio, frames attributed by VAP and station IDs | Fake firmware ([`mock/`](mock/README.md)) with three SSIDs; **not on the real chip yet** |
| `0003` | With DirectConnect, no 20,480 host receive buffers (about 49 MB): the vendor driver allocates none for the data path | Simulated chip; refined by `0008` |
| `0004` | gen6b mailbox counter (`0x2570e8`), 624/528-byte message slots, management entries first in the RD pool | Simulated chip, then the board: without it the driver stops at its first message |
| `0005` | NexeliaWRT's corrections: station table full, open-SSID stations authorized, station flags and 64-bit counters | Simulated chip, then the board |
| `0006` | Active antennas through cfg80211 (`iw phy X set antenna`), for the thermal guard as Tenda's `limitTemperature.sh` | On the board: antenna `0x5↔0x1` / `0xa↔0x2` switch ([HW_FINDINGS §18](../../../docs/HW_FINDINGS_2026-12-20.md)) |
| `0007` | Check a received descriptor's `payload_addr` before `phys_to_virt()`: the Data Bus Error seen at the first client; a bad descriptor is recycled | On the board ([§20](../../../docs/HW_FINDINGS_2026-12-20.md#20-flashed-612112-antibrick-recovery-and-dual-band-wi-fi-6-data-path-pr-62); PR #57's first version looped, the boot guard caught it) |
| `0008` | gen6b in DirectConnect mode 0 still needs **2,048** host receive buffers (1,728 B, `min(rd_pool_num, rx_out.entries)`); DirectConnect configuration replayed when `eth0` opens after the Wi-Fi | On the board: the data path on both bands (§20) |
| `0009` | Fault recovery restores DirectConnect, UMT, DMA and group keys; 802.1X filter in step with the station; TX power not changed with stations connected; station activity from received frames (no more deauthentication every 300 s) | On the board: forced and spontaneous recoveries, WPA3 traffic ([§21](../../../docs/HW_FINDINGS_2026-12-20.md#21-5-ghz-wpa3-sae-rejection-post-recovery-dcdpumt-blackout-and-dc-rx-activity-patch-0009)) |
| `0010` | Group frames through DirectConnect carry the group flag of DW0 (bit 13) and group index 0, as the vendor driver of the i29's generation does: they went out as unicast to station 255, so broadcast and multicast never reached Wi-Fi clients. `dc_group_flag=0` restores the old encoding to compare | Local fake-firmware scenarios and Wave600 mock CI #17 (`7340206`); **not on the board yet** |
| `0011` | The port's "stuck IRQ" diagnostic in `wave600_dma_poll()` no longer reads a DirectConnect ring that is not there (the intermittent NULL pointer of the CI) | 16/16 local fake-firmware scenarios and Wave600 mock CI #17 (`7340206`); **not hardware-tested** |
| `0012` | Group frames through DirectConnect are copied as PTK-encrypted unicast to each authorized station of the VAP. Beyond `dc_mcast_rate` (100) frames per second and SSID, only ARP, ICMPv6, DHCP, DHCPv6, mDNS, SSDP, WS-Discovery and LLMNR still are; the rest takes the `0010` path. `dc_mcast_to_ucast=0` turns it off | Its first version, every frame without a limit, passed the live A/B in [HW_FINDINGS §24](../../../docs/HW_FINDINGS_2026-12-20.md#24-directconnect-multicast-to-unicast-fix-0012-ab-proof--protocol-verification-2026-12-21); this version, on the board in image `c234dd0` (2026-12-22): fresh ARP to clients of both bands, printer reached over mDNS and TCP. SSDP, IPv6, DHCP renewal and the limit are **not proven there** (hardware log, section 28.1, branch `agent/T69-live-findings-2026-12-21`) |
| `0013` | With DirectConnect, the switch hardware (UMT MSG0) returns the receive buffers to the firmware, no longer the CPU: it returned them when the DMA had read the descriptor, not the frame, so Wi-Fi to wired packets could be replaced or duplicated. Second half of mordesku's `83b3300` (2026-12-21); its WAN half is not taken. `dc_rx_read` in `dc_diag` now stays 0 | Fake firmware: 8 of 8 buffers returned too early before the patch, none after; UMT and DMA transfers are not simulated. **First version failed on the board (2026-12-22):** after the first firmware crash the DMA channel stayed off and no client had a network until a reboot. Fixed and now checked on the fake firmware; **the fixed version is not on the board yet**, and the defect itself was never measured on the i29 |
| `0014` | Module parameter `interferer_detect` (default 1, unchanged behaviour): 0 leaves the firmware's continuous-interferer detection off, the source of the assert 244/2/34. `0013` is reserved for another branch | Applies on `0001`-`0012`; **this patch has not run on the board**. A one-byte equivalent of the installed module had no assert in its first 15 min on 2026-12-21, but Wi-Fi clients did not answer pings and no baseline was taken before |
| `0020` | Order of the requests of a VAP, as the i29's firmware wants it: `STOP_VAP_TRAFFIC` only after `SET_WMM_PARAMETERS`, no AP left half started, the hidden VAP of `0019` not forgotten during a recovery. **`0019` must not be installed without it**: each time a band goes down the firmware would stop, 1138/2/9 | Rules read in the firmware; each case fails on the fake firmware without the patch and passes with it, 4 modes; **not on the board** |

Outside the driver: `beacon_prot` must stay off for WPA3, the driver installs no beacon key (`wifi-scripts/i29.uc`, since `d60fe62`).

## Open defects (state checked 2026-12-21)

- **Broadcast and multicast delivery to Wi-Fi clients** (ARP, IPv6 ND, mDNS/AirPrint), both bands: `0010` (`W600_DC_MCF` bit 13) alone did not deliver wired-to-Wi-Fi broadcast ARP. The broad `0012` predecessor passed the live A/B ([§24](../../../docs/HW_FINDINGS_2026-12-20.md#24-directconnect-multicast-to-unicast-fix-0012-ab-proof--protocol-verification-2026-12-21)); the repository patch, which adds a limit for streams, delivers ARP on both bands (image `c234dd0`, 2026-12-22); the other protocols remain to be checked there. A multicast stream above that limit (IPTV) depends on the group path, which did not deliver ARP on the board. Some deeply sleeping IoT/printer devices still drop periodic pings when `dtim_period=3`.
- **Firmware asserts** `APP_FATAL core=0 line=244 file=2 group=34`, intermittent, recovered by `0009` in about 4 s. Decoded as the interferer detection not getting the driver's response; why is not known ([analysis and tests](../../../docs/WIFI_APP_FATAL_ANALYSIS.md)).
- The intermittent **`NULL pointer dereference` in `wave600_dma_poll()`** seen in CI: **fixed in code and mock CI by `0011`**; hardware validation remains open.
- `iw station dump` RX bytes do not grow (`0009` counts packets, not bytes).

Target: the community `wave600_wifi` driver of the OpenWrt xrx500 / Linux 6.12 port
(`target/linux/lantiq/files/drivers/net/wireless/intel/wave600`, pinned port commit in
`.github/workflows/research-kernel-xrx500.yml`).

The i29 WAV600 (chip `0x0910`, B0, firmware 6.1.1.72) speaks the **iwlwav ugw_8.4.2** interface
(`docs/WAV600_GEN6B_STUDY.md` §6, from the stock `mtlk.ko`). The driver was written for the AX50
(chip `0x0900`). The patch switches on `wdev->gen6b = (chip_id == 0x0910)`, so the AX50 path is unchanged.

## What the patch does

| Area | Change | Source |
|---|---|---|
| Message IDs | AX50 macros stay the logical IDs. On gen6b, requests and confirmations are translated on send and indications on receive (`wave600_gen6b_ids.h`). Messages absent from 8.4.2 return `-EOPNOTSUPP` | table generated by [`gen_msg_ids.py`](gen_msg_ids.py) from `ugw_8.4.2` `mhi_umi.h`. Every bring-up ID matches the stock `mtlk.ko` send sites |
| Payload layouts | `wave600_gen6b.c` (in the patch) rewrites the requests whose 8.4.2 layout differs:<br>• **Status/Reserved added at the end:** STA_ADD, TS_VAP, HW_DEP, MSDU_IN_AMSDU, ADD_VAP, ENABLE_RADIO, TPC_ANT_PARAMS.<br>• **Layout rebuilt:** SET_BSS (beacon/DTIM prefix removed), SET_CHAN 36→216, MBSS_PRE_ACTIVATE 4→16, HDK_CONFIG (packed), TXOP, TPC_CONFIG 30→56, DATA_PATH_INIT 76→88.<br>• **Checked only:** other requests against the expected 8.4.2 sizes, with one warning each | 8.4.2 headers; stock send sizes |
| Beacon interval / DTIM | Sent with `UMI_SET_AP_BEACON_INFO` (`0x047b`) after SET_BSS | 8.4.2 / vendor `core.c` |
| Bring-up | VAP_DB and SET/GET_MIB are no-ops on gen6b. The resulting order is PRE_ACTIVATE → ADD_VAP → ENABLE_RADIO → SET_CHAN → SET_BSS → beacon, i.e. the stock order | `mtlk.ko` disassembly §6.4 |
| CHI vector area | 8.4.2 layout (0x1b8 B): 7-word RD pool, PD pool, no stats-manager/logger-RD extension. Converted into the driver's host copy. Card-config extension ID 9 (5 words) at +0x198 | `ugw_8.4.2` `shram.h`; stock driver |
| Firmware names | `*_gen6b*` images and `ProgModel_gen6b_*` | stock `/lib/firmware` |
| PSD.bin | Row cap 62 → 128 (i29 blocks have 67 rows); single-field cap 31 on gen6b | vendor `mtlk_psdb.c` |
| `HOST_IF_ACC` (0x257000 on B0) | No change needed: the ring counter addresses come from the CHI | — |

Compile check: Linux 6.12.112 MIPS BE, `make M=` with the port headers, no warnings.
**Research CI run 4 (49436213187, 2026-12-15): green.** The patch applies, `wave600_wifi.ko` builds
inside the full OpenWrt image, and the Wi-Fi 6 + PAE gate passes. The i29 initramfs and sysupgrade
images carry the patched driver.

## Not done / to verify on hardware (2026-12-15, before the board)

Answered since: the firmware starts, both radios beacon and carry traffic with these values (2026-12-20); the calibration
file is extracted at boot (`15_extract_wifi_caldata.sh`, fixed for flash boots in PR #62). Still unverified one by one:
the fields below, and the statistics.


1. The values of fields that only exist in 8.4.2 are guesses:
   - card-config `pcie_cfg` (dual-PCI board!) and the master VAP fields;
   - `numOfAllocatedRx/TxHds` and `dataPathPort` in DATA_PATH_INIT;
   - TXOP duration / max stations;
   - TPC limits derived for AX/N/AG.
2. Same-size structures may still differ field by field. Only TS_VAP, STA_ADD (rssi) and SET_ANTENNAS
   were checked against the stock code.
3. The response (CFM) payloads are read with the AX50 sizes. This is fine for prefix-compatible
   layouts; SET_BSS and TXOP confirmations are not parsed.
4. **Calibration file:** the i29 keeps `cal_wlan0.bin` in the `calibration` partition (stock
   `read_img`), as `gzip(tar(wlanconfig.gz))`, itself `gzip(tar(cal_wlan0.bin))`. This driver's parser accepts the factory
   fallback file with the same values as MaxLinear's (`tools/wav600_cal_check`). Open: the extraction script at boot.
5. **Statistics:** `StatisticsDb_t_wave600b` is not implemented. Without the stats-manager extension
   the stats code skips itself.
6. Firmware logger severity (`0x0620`) and the ProgModel ANT TX/RX messages are translated but unverified.

# Patch 0002: several SSIDs per radio

Applies on 0001. Up to 8 SSIDs per radio; before, the driver refused the second one. **Not run on the real chip yet** (one SSID per radio there, 2026-12-21).

| Subject | Behaviour | Source |
|---|---|---|
| VAP IDs | 0..7 on each radio. VAP 0 is the interface created with the radio and is never deleted | vendor `hw_mmb.c` `hw_radio_limits_db`: 8 VAPs, 127 stations per radio |
| First AP | Pre-activation, ENABLE_RADIO, TPC, SET_CHAN. The next APs send only ADD_VAP, beacon, SET_BSS, WMM | vendor `core.c` `_mtlk_mbss_preactivate_if_needed`; SET_TPC_CONFIG on a beaconing radio crashes the LM core |
| Last AP | Switches the radio off | |
| Received frames | Attributed by address **and** by the VAP and station IDs of the PMAC header (byte 4, 5 low bits, and byte 5). No match: dropped | Intel kernel: `struct pmac_rx_hdr` (`datapath_api_gswip30.h`), `update_port_vap()`; vendor `mtlk_mmb_dcdp_rx()` |
| Group keys | Station ID `0x1ff` on gen6b; the VAP is in the request descriptor | vendor `wave_core_get_all_sta_sid()` |
| MBSSID group size | 0 (patch 0001 sent 1) | vendor `core_pdb_def.h` |
| After a firmware crash | The interfaces are bound to the switch again. Without it they received nothing (bug of the original driver) | reproduced in `mock/` |

The isolation between SSIDs is done by Linux (bridges, firewall): MAC learning is off on the right switch, so every
frame that is not an offloaded session goes through the CPU.

Tests: [`mock/`](mock/README.md).

## To check on hardware (several SSIDs: still open on 2026-12-21)

1. The PMAC sub-interface field with two SSIDs. If it is not what the Intel sources say, all frames are dropped as
   soon as a second SSID exists (`dyndbg` on `grx500-datapath` prints them). It fails closed.
2. The AX50 firmware with a second VAP: its pre-activation messages (MIB) are sent for the first VAP only.
3. Beacons, power save and broadcast traffic of each SSID (broadcast already fails with one SSID: see the open defects).

## Known limits

- **DirectConnect is required on the i29.** Without the switch driver, the Wi-Fi driver allocates 20,480 receive buffers, about 50 MB of the 128. Patch 0003 removes them when DirectConnect is active; patch 0008 gives the firmware the 2,048 it still needs in that mode (about 3.5 MB).
- 32 stations per radio for all SSIDs together (`WAVE600_MAX_STATIONS`); the vendor driver takes 127. Since patch 0005 (from
  NexeliaWRT, T42) the 33rd is refused and removed from the firmware again; before, the firmware served it with no host entry.
- **Changing the TX power while a station is connected** made the AX50's firmware assert (NexeliaWRT). Since `0009` the driver
  does not send it then. `i29-thermal` switches transmit antennas off instead, as Tenda's thermal script, through
  `set_antenna` (patch 0006, works on the board). The TX power was raised on the board to 20/23 dBm (France's limits, HW_FINDINGS §22)
  ([study §10](../../../docs/WAV600_GEN6B_STUDY.md#10-what-nexeliawrt-changed-in-the-driver-t42-2026-12-18)).
- **Changing the country while an AP runs** sends SET_TPC_CONFIG to a beaconing radio, which the authors of the driver report as a
  crash of the LM core. Original behaviour (`wave600_set_country`), reproduced on the fake firmware with `iw reg set US`. Until it is
  fixed, set the country before starting the APs.
- Channel switch announcement (CSA) is written but not announced to cfg80211, so hostapd cannot use it. The original
  driver has the same gap (`WIPHY_FLAG_HAS_CHANNEL_SWITCH`, `max_num_csa_counters`). `main` has a channel change without disconnection,
  and DFS needs it. The bench announces it to test the code; whether the firmware handles the beacons correctly is unknown.

## OpenWrt and hostapd side

- The OpenWrt scripts detect a FullMAC driver, reuse an interface that is down for the first SSID (`find_reusable_wdev`) and create the
  others. That is why VAP 0 is never deleted.
- hostapd must be recent. Alpine 3.20's hostapd expects a monitor interface with this driver and then never receives authentication
  frames; the commit packaged by the port (`ca266cc24d87`, 2025-08-26) works.
