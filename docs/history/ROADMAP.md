# Roadmap — i29 Pro (Tenda i29 V1.0, based on OpenWrt)

> **Archived on 2026-12-25.** Nothing here is a task or a state. **Now: [`PLAN.md`](../PLAN.md) and [`STATUS.md`](../STATUS.md).**

Current state and open work, maintained by the lead agent. State: **2026-12-24**. **The current state of the project is this page**; the objective is [`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md), the results against it [`STABILITY_STATUS.md`](STABILITY_STATUS.md), the plan and the only list of open work [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md), the facts seen on the board [`HW_FINDINGS_2026-12-20.md`](../reference/HW_FINDINGS_2026-12-20.md). Finished work is in [`DELIVERED.md`](DELIVERED.md) and [`CHANGELOG.md`](../../CHANGELOG.md); the tasks of the agents are in [`AGENT_NEXT.md`](../AGENT_NEXT.md).

## Direction

**Decision of the maintainer (2026-12-21): all Linux 4.9 development and validation tasks are discontinued; 4.9 is reference only. All active development and acceptance work targets Linux 6.12** ([`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md)). The branch that carries it is
`dev`, the most advanced one: the bench i29 runs its 6.12 image, installed in flash behind the boot guard since
2026-12-20. `main` holds it as a test version since 2026-12-23. The 4.9 stack (releases up to v4.2.0) is on the branch `legacy`, for i29 units still on Tenda's system.

The deliverable: a reproducible, stable and fast Linux 6.12 firmware that replaces the i29's whole system and keeps what
the 4.9 stack does, several Wi-Fi networks per radio and hardware acceleration included (in place of Tenda's PPA: the address table of the switch, since the PAE only takes routed traffic and the i29 is a bridge). It is
accepted only by the release gate of the stability roadmap (§5), on the hardware. Priorities, in its order: (1) Wi-Fi
reliability on both bands, (2) Ethernet and datapath, (3) recovery and long-run stability, (4) automated regression tests,
(5) reproducible release builds.

**The first release does not wait for hardware acceleration nor for several networks per radio** (maintainer, 2026-12-23): they come in a later one.

**What is left, in order: [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md).**

### Distance to the goal (2026-12-24)

| The final `.bin` needs | Today | Missing | Router needed? |
|---|---|---|---|
| Linux 6.12 that boots on the i29 | **Proven live (2026-12-20):** `6.12.112` / OpenWrt `25.12.6` booted from RAM over verified `J1` UART (`115200 8N1`), then **installed in flash behind the boot guard on 2026-12-20** (runs since). `4/4` CPUs, `9/9` MTD read to EOF (`4/4` SHA-256 exact vs `4.9`), `LAN0` PoE & `LAN1` both `1 Gbps/Full` natively | 3× cold boots (`#6`). `< 100 °C` for 1 h (`#12`): seen on `5c81b79`, 68 to 71 °C over 10 h 45 (2026-12-23) | Yes |
| A kernel U-Boot can load | **Solved:** `<= 2 MiB`, loaded by real U-Boot both in emulator and on hardware (`tftp` + `bootm` / `run update_kernel`) | — | No |
| Wi-Fi 6 on both bands | **Proven live on both bands + fault recovery (2026-12-20, PR #62 + patch `0009`):** `grx500_dcdp_reset_port()`, UMT `dq_idx` resync, GTK/HE BSS color/regdomain restore, 802.1X filter sync, `set_txpower` guards, and DC RX activity tracking; `beacon_prot` off for WPA3, in the image since `d60fe62`. `14-15` 2.4 GHz WPA2 clients (`32.1 MB RX / 4.6 MB TX`) + `3` 5 GHz WPA3-SAE clients (`23.3 MB RX / 269.5 MB TX`, `inactive time: 30 ms`), forced & spontaneous `APP_FATAL` recoveries (~4 s). **2026-12-22, image `c234dd0`:** broadcast and multicast reach clients (`0012`), phone on 5 GHz 267.8 / 289.2 Mb/s | The firmware asserts (244/2/34 every 208 s with the interferer detection on, 2302 on a reload): cause read in the firmware, fix `0019` + `0020` on the i29 since 2026-12-22, no assert in 12 h 44 (2026-12-23). 5 GHz deaf after some reloads (D11). Wi-Fi parity plan: [`WIFI_6.12_PARITY.md`](../reference/WIFI_6.12_PARITY.md) | Yes |
| **Multi-SSID** | **Code done:** up to 7 SSIDs per radio, isolated by what the hardware reports. Tested with hostapd and WPA2 clients on a fake firmware ([`mock/`](../../research/kernel-6.12/wave600-gen6b/mock/README.md)) | Proof on the real chip. 32 clients per radio (the stock driver takes 127). Channel change without disconnection | Proof: yes |
| Memory | **Confirmed on board:** `128 MiB` physical (`mem=128M@512M`; U-Boot prints `224 MiB` leftover). `6.12.112` sees `96,684 KiB` usable after DMA/CBM reservations. 21 to 25 MB available with about 16 Wi-Fi clients (HWF §27) | The trend over a long run | Yes |
| Hardware acceleration | The 6.12 build includes the GRX500 PAE driver (`grx500-pae.ko`, in `kmod-grx500-switch`) and nft flow-offload modules (`kmod-nft-offload`), confirmed by the CI build gate. No flow uses it on the board (`pae_bind=0`), and it only takes routed traffic, while the i29 is a bridge. `flow_offloading_hw` stays off; its Wi-Fi flow-setup bug is corrected (`offload/0001`), not tried on the board. Basic `VLAN 802.1Q` + `nftables` work. Between the two sockets: 393-417 Mb/s with image 13, limited by the processors (4.9 with PPA: 439-550 Mb/s from the Internet to 5 GHz, at 15-18 % of the processor). `short_path` 3, in software, gives 719-898 Mb/s but **stays off: the network stopped with it (D14)**. `EIP-97` crypto absent | D14 first. Then the hardware bridge (`right_fdb`, [`HW_BRIDGE_OFFLOAD_6.12.md`](../reference/HW_BRIDGE_OFFLOAD_6.12.md)), off by default, never tried on the board; the iperf3 matrix | Yes |
| The features of the 4.9 stack on the new OS | **`/pro/` answers on the installed system** (HTTP 200); `getHealth 10/10` in RAM. Parity gaps closed in code (PR #59, in the installed image; [`STOCK_UI_PARITY.md`](STOCK_UI_PARITY.md)) | Check them one by one on the installed system: what was not tried is marked in the [audit of `/pro/`](../reference/PRO_UI_AUDIT_6.12.md) | Proof: yes |
| CPU frequency scaling (clock drops when the Wi-Fi is quiet, stock `conservative` 600-800 MHz) | **Proven live on board (2026-12-20):** `800 / 600 / 150 MHz` switching verified on `6.12.112` (`62.1 °C` idle) | — | No |
| A recovery path proven before the first flash (G2) | **HELD (2026-12-20):** `#5 run update_kernel` (`2,097,152 B`, `Erased/Written: OK`, `4.9.206` rebooted intact), `#9` rescue RAM (`read-only`, `dropbear` on `192.168.2.1`, `i29-flash erase yes` refused), and `#10` watchdog (`35.0 s` SoC reset) all PASS on hardware | — | No |

The 4.9.206 stack remains the reference for features to preserve; it has no active work items. PR #2 and the legacy milestones M1, M3, M4 and M6 were closed without completing their remaining hardware checks. **All work now goes to Linux 6.12**, following the stability roadmap (Wi-Fi first), then the remaining Wi-Fi gaps (clients per radio, channel switch, country change: [driver README](../../research/kernel-6.12/wave600-gen6b/README.md)).

### Open board issues and fixes awaiting validation (2026-12-24)

| Defect | Seen | Where it stands |
|---|---|---|
| **The network stops, Linux goes on** (D14): cables and Wi-Fi, until a restart | Router, once, 2026-12-23 at 23:55, image 13 with `short_path` 3 | **The first thing to explain.** Place known, cause not proven ([analysis](../reference/NETWORK_STOP_2026-12-23.md)). Level 3 stays off. Image 14, on the i29 since 2026-12-24, has the reading that decides, no pause frames, and a guard that restarts the i29; first hour clean |
| Broadcast and multicast not delivered to Wi-Fi clients (`dc_mode0`): ARP, mDNS, printing | Image of 2026-12-20, both bands | **Fixed on the router** by `0012` (ARP on both bands, mDNS). To check: SSDP, a printed page, DHCP renewal |
| Firmware asserts `APP_FATAL` 244/2/34, 2302/0/71, 137/5/33 | Router: 244 every 208 s with the interferer detection on, none with it off; 2302 on a Wi-Fi reload | One cause, read in the firmware: the missing hidden master VAP. Fix `0019` **with** `0020`, on the router since 2026-12-22 (`d3a1ee2`): no assert in 2 h 56 with the interferer detection on (without them: at 315 s, then every 208 s), nor in seven Wi-Fi restarts; none in 12 h 44 on `6cdeea5` (2026-12-23) |
| 5 GHz sends beacons but receives nothing after some Wi-Fi reloads (D11) | Router, 2026-12-22 | Only a restart cures it. Not explained; `0018`, in image 13, keeps a reload out of a running recovery. No recovery has happened there since |
| `reboot` hangs after a firmware recovery | Image of 2026-12-20 | **Fixed on the router** (`d60fe62`), checked twice |
| `beacon_prot` must be off for WPA3 clients | Image of 2026-12-20 | **Fixed on the router** (`d60fe62`, in image `c234dd0`) |
| `NULL pointer dereference` in `wave600_dma_poll()` | Simulated-chip CI, intermittent | Patch `0011` fixes the missing-ring diagnostic; local scenarios and Wave600 mock CI #17 pass. On the router since 2026-12-21, without a test of its own |
| The cables limited by the processors | Router | Explained: every frame goes through them. 393-417 Mb/s since image 13. The hardware bridge is not tried on the router; iperf3 matrix not done |
| `i29-mqttd`: second i29 in Home Assistant after a restart (D9), clients left behind by a removal (D10) | Router, 2026-12-22 | **Both fixed on the router** since 2026-12-22 (PR #79, in image `d3a1ee2`) |

Also open: slow downloads on 2.4 GHz (D13), and from the cable to 5 GHz ([page](../reference/WIFI_LOCAL_DOWNLOAD_6.12.md)); the Wi-Fi that carried nothing until a restart, seen once (D7). The heat guard reads the Wi-Fi chip since image 13: 57 to 60 °C, far from its limit.
Each defect, and every release criterion, has its row in [`STABILITY_STATUS.md`](STABILITY_STATUS.md); what to do about it is in [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md#2-everything-that-is-left).

---

## Where the project stands

| Delivery path | State | Gate to the next level |
|---|---|---|
| **Path A** (legacy 4.9) — unlock image + `/overlay` Pro stack (`build_final.py` + `deploy_pro_stack.sh`) | Historical reference. Pre-audit stack was hardware-tested; post-audit PR #2 passed CI/QEMU and a RAM trial, but was never installed in stock flash. | **Discontinued 2026-12-21; no further 4.9 validation planned** |
| **Path B** (legacy 4.9) — non-destructive `upgrade.sh` bundle | Historical reference for `i29prod` + `luci-app-i29-pro`; no further development. | **Discontinued 2026-12-21** |
| **Path C** (legacy 4.9) — all-in-one `i29_pro.bin` | Builds and passes synthetic CI checks; never flashed and not distributable. | **Discontinued 2026-12-21; no hardware acceptance planned** |
| **Linux 6.12 image** with boot guard and rescue system (`research/kernel-6.12/`) | **Installed on this i29 on 2026-12-20** (at 9 of 13 conditions), Wi-Fi 6 on both bands, guard fallback and `i29-flash` proven for real. | [`FIRST_FLASH_6.12.md`](../guides/FIRST_FLASH_6.12.md) 6 and 13; [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md) |

**What decides the next weeks:** the network stop of 2026-12-23 (D14). `0019` + `0020` have held 12 h 44 without an assert, but the 24 h runs only count once D14 is explained or no longer comes back, on one image that does not change. Speed, multi-SSID and hardware acceleration come after. See [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md) and [`WIFI_6.12_PARITY.md`](../reference/WIFI_6.12_PARITY.md).

## Milestones

| # | Milestone | State | Remaining | Exit criteria |
|---|---|---|---|---|
| **M1** | **v4.3.0 "audit hardening" release** (legacy 4.9) | **Closed without release** (maintainer, 2026-12-21): post-audit code was not installed on stock flash | None; no further 4.9 release work | Retired |
| **M3** | **Turnkey `i29_pro.bin`** (legacy 4.9) | **Closed without hardware acceptance** (maintainer, 2026-12-21); CI-verified image was never flashed and is not distributable | None; no further 4.9 image work | Retired |
| **M4** | **Router-mode field validation** on the 4.9 Pro stack | **Closed out of scope** (maintainer, 2026-12-21) | None; no 4.9 router-mode cutover | Retired |
| **M5** | **Maintenance** | Active for Linux 6.12 only | Maintain Research CI, reproducible 6.12 builds and dependencies used by the target image. No package modernization or feature work on the 4.9 stack. | 6.12 release gates stay green |
| **M6** | **Modernize every package** on 4.9.206 ([`PACKAGE_MODERNIZATION_M6.md`](PACKAGE_MODERNIZATION_M6.md)) | **Closed incomplete** (maintainer, 2026-12-21); web stack, CA bundle and some libraries were built/tested off-device, but the package set was not fully installed or validated on stock flash | None; no further 4.9 package work | Retired |
| **M7** | **Linux 6.x full-replacement `.bin` with feature parity** ([`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md); history of gate G1: [`KERNEL_FEASIBILITY_G1.md`](KERNEL_FEASIBILITY_G1.md)) | **Installed on the i29 2026-12-20**, Wi-Fi 6 on both bands; G1-G3 held; FIRST_FLASH installation checklist 11/13 | The network stop (D14), D11, FIRST_FLASH conditions 6 and 13, a release others can install; later, multi-SSID and offload on the board | The release gate of [`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md) §5 passes on hardware, with the features of the 4.9 stack preserved; Wi-Fi multi-SSID and hardware acceleration may come after the first release |

M2 (Node 24 actions pinned by SHA) is done.

### M7 gates

| Gate | State |
|---|---|
| **G1** sources | **Held.** Linux 6.12 runs on the GRX350 through the community AX50 port. Wi-Fi 6 runs on the board with the `gen6b` patches ([list](../../research/kernel-6.12/wave600-gen6b/README.md)). The CI build contains the PAE/NAT flow-offload path; `flow_offloading_hw` stays disabled and hardware offload has not been tested on the board. |
| **G2** recovery | **Held (2026-12-20).** `J1` UART verified bidirectionally, `#5 run update_kernel` executed live (`2,097,152 B`, `Erased/Written: OK`, `4.9.206` booted intact), `#9` rescue RAM (`192.168.2.1`, read-only, `i29-flash erase yes` refused), and `#10` watchdog (`35.0 s` SoC reset) all PASS on hardware. |
| **G3** CI build | **Held.** The i29 6.12 image builds with its device tree, and its kernel fits the stock 2 MiB read (1,934,791 B of 2,097,152 for image 14). The CI fails if it grows past the limit or if U-Boot refuses it. |
| **G4** hardware | **In progress (`11/13` validated in [`FIRST_FLASH_6.12.md`](../guides/FIRST_FLASH_6.12.md)).** Conditions `#1, #2, #3, #4, #5, #7, #8, #9, #10, #11, #12` PASS live on hardware (`#8` live on flashed `6.12.112`, PR #62; `#9` rescue also proven on flash). Remaining: `#6` (3× cold boots / 1 h soak), `#13` (the installed image from one green CI run: true since 2026-12-22, now `eaf5e5e`, run `51505517930`, but `#6` was not done with it). |

The first installation has its own list of conditions: [`FIRST_FLASH_6.12.md`](../guides/FIRST_FLASH_6.12.md).

G2 holds on hardware and the 6.12 image is installed (2026-12-20, at 9 of 13 conditions). **Open: `#6` and `#13`**, closed together on one image from one green CI run ([`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md#26-release-gate), G1).

**Installing is not releasing.** The 13 conditions of FIRST_FLASH say when 6.12 may go into an i29's flash. A release needs the much stricter gate of the stability roadmap (§5: 30 cold boots, 24 h per band, 100 recovery cycles, iperf3, no Oops, reproducible build); its state, criterion by criterion, is in [`STABILITY_STATUS.md`](STABILITY_STATUS.md).

## Features planned for the 6.12 image

Requested by the maintainer on 2026-12-17, for the 6.12 image only, in this order. Details, current state and dependencies: [`FEATURES_6.12_PLAN.md`](../reference/FEATURES_6.12_PLAN.md).

| Priority | Feature | Blocked by |
|---|---|---|
| **C0** | Keep CPU frequency scaling from the stock image (profiles `performance` / `balanced` / `eco` in `/pro/`) | **Proven live on board (2026-12-20):** `800 / 600 / 150 MHz` switching verified on `6.12.112` |
| **1** | Fast roaming between access points: add 802.11r to the existing 802.11k/v | `wave600` passing FT and action frames to hostapd |
| **2** | Isolated IoT network: own SSID, reaches only Home Assistant and the MQTT broker | Multi-SSID on the real chip; VLAN or bridge filtering choice |
| **3** | Per-device Wi-Fi health history, sent to Home Assistant over MQTT | Done in code (`i29-mqttd`, [`MQTT_HOME_ASSISTANT_SPEC.md`](../reference/MQTT_HOME_ASSISTANT_SPEC.md)); connected to the household broker from the i29 on 2026-12-21. D9 and D10 fixed on the router (2026-12-22) |
| 4 | Automatic channel choice at night (survey + CSA when idle) | Channel survey and CSA in the driver |
| 5 | Logs and config backups to the Synology NAS | Settings backup done in code ([`NAS_BACKUP.md`](../guides/NAS_BACKUP.md)) and tested in a container with the real parts of both sides; no fetch from the i29 yet |
| 6 | Guest Wi-Fi with QR code, schedule and rate limit | F2 |

## Waiting for the maintainer

In the single list, [`PATH_TO_THE_GOAL.md` §2](PATH_TO_THE_GOAL.md#2-everything-that-is-left), lines marked *maintainer* or *router*. First: the next
image, which can explain D14, and its night (N1). **Never install images 8, 9 and 10.** Tenda GPL request: sent, no answer recorded, a fallback only.

## Decisions in force

- **Linux 4.9 is legacy and reference only; new development and acceptance target Linux 6.12 (2026-12-21,** [`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md)**).**
- **`main` takes the 6.12 system as a test version, before the release gate (2026-12-22):** done on 2026-12-23 by PR 106. It is not a release: the first one waits for the gate of the stability roadmap and for the maintainer. The 4.9 system is frozen on `legacy`. This replaces the decision of 2026-12-21, which kept 4.9 on `main` until the gate.
- **CI scope (2026-12-21):** plan B (MaxLinear's driver) and K6 (second kernel) are out of the CI; their code stays. The simulated chip runs plan A only.
- **Installing on the router (2026-12-21):** an agent may run the `sysupgrade` through the guard only with the maintainer present and the serial console on `J1` connected; agents prepare the image, its SHA-256 and the procedure.
- **Security (2026-12-23):** the seven points of our own code reported in private are corrected in public, on the i29 since image 13 (N6).
- **Firmware of the AX50 (2026-12-23):** it leaves the CI images (A13). An i29 gets its own Wi-Fi files with `tools/i29_wifi_fw.py`, as before.
- **No i29 is left in service on 4.9 (2026-12-23):** nothing is corrected on `legacy`.
- **Kept for later (2026-12-23):** 2.4 GHz speed, guests of both bands with the refusal of a raw image, more than 32 clients, country and channels, in [this order](PATH_TO_THE_GOAL.md#21-now).
- **Work order (2026-12-21):** Wi-Fi broadcast and multicast first (T55; done on the router on 2026-12-22), then the other open defects.
- This i29 stays an access point; router mode is not needed (2026-12-16). LAN/WAN tests of the stability roadmap are therefore an accepted limitation. `dnsmasq`, `iperf3` and encrypted DNS are optional packages.
- **UART (decided 2026-12-17):** a serial console on `J1`, used since 2026-12-20; no SOIC-8 clip. Path C (`i29_pro.bin`, 4.9) is not flashed. This i29 runs the 6.12 image with the boot guard (installed 2026-12-20 at 9 of 13 conditions, [`FIRST_FLASH_6.12.md`](../guides/FIRST_FLASH_6.12.md)).
- First-boot setup page for the legacy 4.9 `i29_pro.bin`: not implemented; discontinued with M3 on 2026-12-21.
- Binary delta patches for legacy channel C: discontinued with the 4.9 image work on 2026-12-21.
- 2FA covers `/pro/` only. LuCI classic, generic ubus objects and SSH are documented as not covered.
- Per-source SSH rate limit (T07): closed, the stock kernel ships neither `xt_hashlimit` nor `xt_recent`.

## Low-priority hardware research

- IPsec (strongSwan) offload through the `EIP-97` in router mode.
- `mtlk` vs `nl80211` station field audit, `hostapd` syslog noise, idle thermal behaviour (`limitTemperature.sh` stays untouched).
- The other axes of [`CONTROL_SURFACE_MAP.md`](CONTROL_SURFACE_MAP.md).

---

## Hard Platform Ceilings (Honest Limits)

- **The stock firmware paths (`legacy`) remain on kernel `4.9.206`:** the closed-source `mtlk.ko` (Wi-Fi 6 AX3000) and `ppa_api.ko` (`MPEFW`) only work with it. The Linux 6.12 image uses replacement drivers (`wave600_wifi`, the PAE for offload) and runs on this i29 since 2026-12-20; it must preserve the feature set of the 4.9 stack before it replaces the baseline for others (offload and multi-SSID not yet checked on the board). The stock kernel lacks native **WireGuard**, **TCP BBR**, **`sch_cake`**, **`sch_fq_codel`**, and **`zram`**.
- **Physical `1 Gbps` Ethernet ceiling:** `lan0` and `lan1` (`eth1` and `eth0_4` on Tenda's system) are 1000BASE-T ports (`~940 Mbps` practical ceiling).
- **`128 MiB` RAM & `16 MiB` SPI NOR (`3 MiB` JFFS2 overlay on Tenda's layout; about 5.5 MiB free on the 6.12 guard layout):** Any heavy on-router services (adblock DNS lists, full packet capture) must stay streaming/off-device or inside SquashFS builds.
