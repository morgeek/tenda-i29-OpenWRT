# Linux 6.12 stability status

The living matrix asked by §8 of [`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md): one row per release
criterion and per feature, with what proves it today. **Hardware revision of every row: Tenda i29 V1.0** (the one bench unit).
State: 2026-12-21, from the repository, the CI and the hardware log [`HW_FINDINGS_2026-12-20.md`](HW_FINDINGS_2026-12-20.md)
(HWF below); nothing here was re-run for this page. Update a row only with a new result that names its commit, date,
duration and log.

**Status values** (roadmap §8): NOT STARTED · IN PROGRESS · CI PASS · HARDWARE TESTED · BLOCKED.

**What runs on the router** (2026-12-21): the image of CI run `50650866680` (source: tag `i29-installed-2026-12-20` =
`4528e58`, tree of PR #61, before PR #59), installed behind the boot guard on 2026-12-20, **plus** Wi-Fi modules with patches
`0001`-`0009` and a diagnostic module (`dc_mcast_sid`) copied by hand, `beacon_prot=0` and TX power 20/23 dBm set by hand.
The installed system is therefore not an unchanged CI artifact; individual results below name the image or test used. R15 tracks
the remaining requirement to install one CI build unchanged.

## Release acceptance gate (roadmap §5)

| ID | Criterion | Status | Evidence (commit, date, duration, source) | Missing / limits |
|---|---|---|---|---|
| R1 | 30 successful cold boots | **NOT STARTED** | Boots during the sessions of 2026-12-20 were not counted as a series | A counted series of 30, power cut each time |
| R2 | Watchdog resets a frozen system | **HARDWARE TESTED** | RAM image, `grx500_wdt.enable=1`: SoC reset 35.0 s after `ubus call system watchdog '{"stop":true}'`, 2026-12-20 ([FIRST_FLASH](FIRST_FLASH_6.12.md) row 10) | On the installed system, not tried |
| R3 | Recovery: failed boots lead to the rescue system, which restores | **HARDWARE TESTED** | 3 failed boots → rescue at `192.168.2.1` → `i29-flash` restored `main-i29.bin`, no serial console needed, 2026-12-20 ([HWF §20](HW_FINDINGS_2026-12-20.md#20-flashed-612112-antibrick-recovery-and-dual-band-wi-fi-6-data-path-pr-62)) | Reset button at power-on: not tested |
| R4 | A software `reboot` always restarts | **HARDWARE TESTED** (once) | Hang seen after a Wi-Fi firmware recovery, PoE power cut needed ([HWF §22](HW_FINDINGS_2026-12-20.md#22-overnight-soak-directconnect-broadcastmulticast-blackout--reboot-hang-root-cause-2026-12-21)). Fix `d60fe62`: watchdog kept running through reboot; `soc/test_grx500_wdt.py` covers it | Next image on the router, then reboots after a forced recovery. One plain `reboot` after two recoveries worked, 2026-12-22 ([HWF §28](HW_FINDINGS_2026-12-20.md#28-image-c234dd0-the-wi-fi-recovery-works-again-rps-is-permanent-reboot-after-a-recovery-works-2026-12-22-0745-to-0810-local)) |
| R5 | 24 h on each band, and both bands at once | **IN PROGRESS** | Both bands at once, **7 h 50**, 2.32 GB + 1.02 GB, 0 interface errors, 2026-12-21 ([HWF §22](HW_FINDINGS_2026-12-20.md#22-overnight-soak-directconnect-broadcastmulticast-blackout--reboot-hang-root-cause-2026-12-21)) | 24 h × 3, on one CI build |
| R6 | WPA2 and WPA3 | **HARDWARE TESTED** (functional) | 2.4 GHz WPA2, 5 GHz WPA3 `sae-mixed` with MFP, real clients, 2026-12-20/21 ([HWF §21](HW_FINDINGS_2026-12-20.md#21-5-ghz-wpa3-sae-rejection-post-recovery-dcdpumt-blackout-and-dc-rx-activity-patch-0009)) | WPA3 needed `beacon_prot=0` (driver has no beacon key); this setting was applied manually on the router and is included in `d60fe62`, which is not yet installed there. Rekey and reconnect counts not recorded |
| R7 | Up to 15 clients per radio | **IN PROGRESS** | 2.4 GHz: 14-15 clients; 5 GHz: 3-5 ([HWF §21-22](HW_FINDINGS_2026-12-20.md#21-5-ghz-wpa3-sae-rejection-post-recovery-dcdpumt-blackout-and-dc-rx-activity-patch-0009)) | 15 on 5 GHz. Driver limit: 32 stations per radio (`WAVE600_MAX_STATIONS`) |
| R8 | 100 recovery or reconnect cycles | **IN PROGRESS** | 12 firmware assertion/recovery events observed: 1 forced + 2 spontaneous (HWF §21), 8 overnight (HWF §22), and a fresh `APP_FATAL` at uptime `2337.121 s` (HWF §25); the newest recovery’s post-RX state is unverified | A counted series of 100, and their cause (`APP_FATAL`, see D2) |
| R9 | DHCP, DNS, VLAN, LAN/WAN, required packages | **IN PROGRESS** | VLAN 802.1Q + nftables: HARDWARE TESTED on RAM image `1339c04` ([HWF §18](HW_FINDINGS_2026-12-20.md#18-extended-live-612112-tests-crash-decode--parity-audit-2026-12-20)). The AP takes its address by DHCP. `iperf3`, `tc-tiny`, CAKE/PIE in the image since PR #59 (`1c9a0b7`): CI PASS, **not on the router** (installed tree is before PR #59) | **LAN/WAN: not applicable** (the i29 stays an access point, maintainer 2026-12-16): accepted limitation. Clients' DNS through the home router: not recorded |
| R10 | Gigabit Ethernet measured, regression explained | **NOT STARTED** | Only `dd \| nc` from the router itself over LAN1: 44.7 Mb/s on 6.12 vs 88.1 on 4.9, unchanged by IRQ/RPS moves ([HWF §18](HW_FINDINGS_2026-12-20.md#18-extended-live-612112-tests-crash-decode--parity-audit-2026-12-20)) | iperf3 matrix (LAN-LAN, wired↔Wi-Fi, TCP/UDP, both ways); the router-originated test measures the CPU, not the switch path |
| R11 | Sustained TCP/UDP 12 h, no lockup, bounded loss | **NOT STARTED** | — | iperf3 runs on one CI build |
| R12 | No Oops, RCU stall, lockup, DMA error or unbounded memory growth | **BLOCKED** | No Linux Oops, RCU stall, lockup or DMA error during the 7 h 50 run after `0009`; 23.4 MiB available at its end (HWF ?22). Eight `APP_FATAL` firmware recoveries did occur (D2). An earlier RCU stall from PR #57's first guard was fixed by `0007` (HWF ?20) | Investigate the recurring `APP_FATAL` (D2) and record a memory trend |
| R13 | Thermal within safe limits | **IN PROGRESS** | 83.2 °C maximum over 7 h 50, both bands loaded (HWF §22); 62-67 °C idle with cpufreq switching (HWF §18) | 24 h and stress runs; FIRST_FLASH 12 (an hour under 100 °C) to record on one build |
| R14 | CI green, build reproducible | **BLOCKED** | Wave600 mock run #17 passed on `7340206`; Research build run #98 passed on `f53aad9` (2026-12-21) | CI now confirms patches `0010`/`0011` on fake firmware and the full image build/emulation. Reproducibility of the full target image is still unverified; two K6 builds from the same inputs differed in size (2,670,309 vs 2,670,010 B, 2026-12-19) |
| R15 | The router runs one CI build, unchanged | **NOT STARTED** | See "What runs on the router" above | The next image through the guard (`sysupgrade` of a `tenda_i29-guard` image); FIRST_FLASH 13 |

## Features

| ID | Feature | Status | Evidence | Missing / limits |
|---|---|---|---|---|
| F1 | Boot, 4 CPUs, GPTC timers, flash read | HARDWARE TESTED | 2026-12-20, from RAM then installed ([HWF §16](HW_FINDINGS_2026-12-20.md#16-first-real-linux-612112--openwrt-25126-ram-boot-on-i29-v10-2026-12-20)) | — |
| F2 | Both sockets at 1 Gb/s (`lan0` rgmii, `lan1` gmii) | HARDWARE TESTED | HWF §16, §18 | Throughput: R10 |
| F3 | Wi-Fi both bands (plan A: `wave600_wifi` + `0001`-`0009`) | HARDWARE TESTED | HWF §20-22 | D1, D2 |
| F4 | Several networks per radio | CI PASS | Three SSIDs with clients on the simulated firmware (`wave600-gen6b/mock`) | Never on the real chip |
| F5 | Hardware offload (PAE, `flow_offloading_hw`) | **BLOCKED** | The 6.12 CI build includes `grx500-pae.ko` (through `kmod-grx500-switch`) and the nft flow-offload modules; `kmod-nft-offload` is selected for the image | `flow_offloading_hw` stays off: a known Wi-Fi flow-setup bug has not been taken over ([PORT_COMPARISON](history/PORT_COMPARISON_6.18.md) §3). No PAE session, throughput, or parity with stock PPA has been verified on the board |
| F6 | CPU frequency 800/600/150 MHz | HARDWARE TESTED | HWF §18 | An hour under the `conservative` governor with traffic |
| F7 | LEDs, reset button hooks | HARDWARE TESTED | HWF §18; button reads on Tenda's system (BENCH_RESULTS) | — |
| F8 | `/pro/` interface | IN PROGRESS | HTTP 200 on the installed system (HWF §20); `getHealth` 10/10 and 85 of 92 methods on RAM image `1339c04` (HWF §18) | Parity rows of [`STOCK_UI_PARITY.md`](STOCK_UI_PARITY.md) not checked on 6.12; i29-acme deferred (mbedtls 3.6 port) |
| F9 | Home Assistant link (`i29-mqttd`) | HARDWARE TESTED (connection) | Connected to the household broker from the router, 67 messages sent, 0 refused, 2026-12-21 ([HWF §26](HW_FINDINGS_2026-12-20.md#26-interferer-detection-off-wi-fi-data-path-stuck-until-a-reset-wired-throughput-and-client-limit-2026-12-21-evening)); against Mosquitto on a PC (`tests/integration/mqttd_it.sh`) | Entities and commands in Home Assistant not checked |
| F10 | Plan B Wi-Fi (MaxLinear driver) | BLOCKED | On hold, out of the CI since 2026-12-21 (maintainer). Built; passed on the simulated chip; on the real chip stops at `data_path_init` (message `0x0407`) ([HWF §19](HW_FINDINGS_2026-12-20.md#19-live-pr-57-wave600_wifi-plan-b-mtlk-72300--dc_diag-root-cause-findings-2026-12-20)) | Not needed while plan A works |
| F11 | Second kernel K6 (FRITZ!Box port) | CI PASS (until 2026-12-21) | Real U-Boot and kernel start emulated ([K6](K6_SECOND_KERNEL.md)); out of the CI since 2026-12-21 (maintainer) | Not needed: kept ready, built by hand |

## Open defects

| ID | Defect | Seen | Next step |
|---|---|---|---|
| D1 | Broadcast and multicast not delivered to Wi-Fi clients (`dc_mode0`): ARP, mDNS, printing | Router, 100 % reproduced, both bands (HWF ?22) | **Fixed in code and mock CI, not yet on the router** (patch `0010`, Wave600 mock run #17 on `7340206`): group frames went through DirectConnect with DW0 `(vap << 8) \| 0xff`, which the firmware reads as unicast to station 255; the vendor driver of the i29's generation (iwlwav ugw_8.4.2) sets the group flag (bit 13) and group index 0. The fake firmware now reads DW0 the same way: without `0010` it reports the exact fault; with it all mock scenarios pass. To check on the router, from a wired host: `arping -b -I <if> <client IP>` and a ping to the broadcast address answer from Wi-Fi clients, `avahi-browse -a` (or a printer) is seen from a phone; `echo 0 > /sys/module/wave600_wifi/parameters/dc_group_flag` brings the old encoding back to compare, `echo 1` the fix |
| D2 | Firmware asserts `APP_FATAL core=0 line=244 file=2 group=34` | Router, recurring under load; latest J1 capture at uptime `2337.121 s` (HWF §25) | Decode the signature; find the message that precedes it; confirm RX counters after the latest recovery |
| D3 | `reboot` hangs after a firmware recovery | Router (HWF §22) | Fixed in `d60fe62`: check on the next image (R4) |
| D4 | `NULL pointer dereference` in `wave600_dma_poll()`, gen6b with DirectConnect (the i29's case) | CI, simulated chip, intermittent | **Fixed in code and mock CI, not hardware-tested** (patch `0011`, Wave600 mock run #17 on `7340206`): the port's "stuck IRQ" diagnostic read the DirectConnect receive ring without checking it exists (NULL after a port is unregistered, and on the fake firmware). Reproduced locally (3 of 9 interface phases), then 16 of 16 local scenarios and all mock CI scenarios pass. On the i29 the same read could happen while a port is reset or removed |
| D5 | LAN1 throughput half of 4.9 when the router sends | Router (HWF §18, [HWF §26](HW_FINDINGS_2026-12-20.md#26-interferer-detection-off-wi-fi-data-path-stuck-until-a-reset-wired-throughput-and-client-limit-2026-12-21-evening)) | One process is the limit, not LAN1. Forwarding saturates `cpu0`: 184-191 Mb/s, 281-315 with RPS on the LAN ports (runtime). Make this setting permanent, then R10 |
| D6 | `beacon_prot` must be off for WPA3 clients | Router (HWF section 21) | Set manually on the router; `d60fe62` puts the setting in the image config, but that image is not installed yet |
| D7 | Wi-Fi data path stuck: clients associate, no traffic reaches them | Router, 2026-12-21, until a SoC reset ([HWF §26](HW_FINDINGS_2026-12-20.md#26-interferer-detection-off-wi-fi-data-path-stuck-until-a-reset-wired-throughput-and-client-limit-2026-12-21-evening)) | Cause unknown; one reload on a healthy system did not cause it (§26.1). Ping clients before and after every driver change |
| D8 | `0013`, first version: the first Wi-Fi firmware recovery left Wi-Fi without traffic until a restart | Router, image `349a500`, 2026-12-22 (HWF §27) | **Fixed** in PR 69, checked on the router with two crashes, image `c234dd0` ([HWF §28](HW_FINDINGS_2026-12-20.md#28-image-c234dd0-the-wi-fi-recovery-works-again-rps-is-permanent-reboot-after-a-recovery-works-2026-12-22-0745-to-0810-local)) |
