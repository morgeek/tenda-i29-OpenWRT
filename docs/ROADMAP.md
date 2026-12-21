# Roadmap — Tenda i29 V1.0 OpenWrt Pro

Current state and open work, maintained by the lead agent. State: **2026-12-21**. **The current state of the project is this page**; the objective is [`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md), the results against it [`STABILITY_STATUS.md`](STABILITY_STATUS.md), the plan (what is left, in order) [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md), the facts seen on the board [`HW_FINDINGS_2026-12-20.md`](HW_FINDINGS_2026-12-20.md). Finished work is in [`DELIVERED.md`](DELIVERED.md) and [`CHANGELOG.md`](../CHANGELOG.md); tasks for other agents are in [`AGENT_TASKBOARD.md`](AGENT_TASKBOARD.md).

## Direction

**Decision of the maintainer (2026-12-21): Linux 4.9 is legacy and reference only; all new development and acceptance work
targets Linux 6.12** ([`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md)). The branch that carries it is
`fix/audit-p0`, the most advanced one: the bench i29 runs its 6.12 image, installed in flash behind the boot guard since
2026-12-20. `main` holds the 4.9 stack (release v1.0.0) for i29 units still on Tenda's system.

The deliverable: a reproducible, stable and fast Linux 6.12 firmware that replaces the i29's whole system and keeps what
`main` does, several Wi-Fi networks per radio and hardware acceleration included (the PAE in place of Tenda's PPA). It is
accepted only by the release gate of the stability roadmap (§5), on the hardware. Priorities, in its order: (1) Wi-Fi
reliability on both bands, (2) Ethernet and datapath, (3) recovery and long-run stability, (4) automated regression tests,
(5) reproducible release builds.

**What is left, in order: [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md).**

### Distance to the goal (2026-12-21)

| The final `.bin` needs | Today | Missing | Router needed? |
|---|---|---|---|
| Linux 6.12 that boots on the i29 | **Proven live (2026-12-20):** `6.12.112` / OpenWrt `25.12.6` booted from RAM over verified `J1` UART (`115200 8N1`), then **installed in flash behind the boot guard on 2026-12-20** (runs since). `4/4` CPUs, `9/9` MTD read to EOF (`4/4` SHA-256 exact vs `4.9`), `LAN0` PoE & `LAN1` both `1 Gbps/Full` natively | 3× cold boots (`#6`) and `< 100 °C` 1 h recorded (`#12`) on an image from one green CI run (`#13`) | Yes |
| A kernel U-Boot can load | **Solved:** `<= 2 MiB`, loaded by real U-Boot both in emulator and on hardware (`tftp` + `bootm` / `run update_kernel`) | — | No |
| Wi-Fi 6 on both bands | **Proven live on both bands + fault recovery (2026-12-20, PR #62 + patch `0009`):** `grx500_dcdp_reset_port()`, UMT `dq_idx` resync, GTK/HE BSS color/regdomain restore, 802.1X filter sync, `set_txpower` guards, and DC RX activity tracking; `beacon_prot=0` was set by hand for WPA3 and is in code since `d60fe62`. `14-15` 2.4 GHz WPA2 clients (`32.1 MB RX / 4.6 MB TX`) + `3` 5 GHz WPA3-SAE clients (`23.3 MB RX / 269.5 MB TX`, `inactive time: 30 ms`), forced & spontaneous `APP_FATAL` recoveries (~4 s) | On the installed image, broadcast/multicast still fails (`dc_mode0`: ARP, mDNS, printing); patch `0010` fixes the encoding in code (16/16 fake-firmware scenarios), not yet tested on the board. `APP_FATAL` remains unexplained. The durable `beacon_prot=0` setting is not yet in the installed image. Patch `0011` fixes the simulated-chip NULL path locally (16/16 scenarios), pending CI confirmation. Throughput benchmark remains | Yes |
| **Multi-SSID** | **Code done:** up to 8 SSIDs per radio, isolated by what the hardware reports. Tested with hostapd and WPA2 clients on a fake firmware ([`mock/`](../research/kernel-6.12/wave600-gen6b/mock/README.md)) | Proof on the real chip. 32 clients per radio (the stock driver takes 127). Channel change without disconnection | Proof: yes |
| Memory | **Confirmed on board:** `128 MiB` physical (`mem=128M@512M`; U-Boot prints `224 MiB` leftover). `6.12.112` sees `96,684 KiB` usable after DMA/CBM reservations | Measure peak under Wi-Fi load | Yes |
| Hardware acceleration | PAE offload modules (`kmod-nft-offload`) in the image, **never checked on the board**; `flow_offloading_hw` off (a known fault with Wi-Fi interfaces, [`PORT_COMPARISON_6.18.md`](history/PORT_COMPARISON_6.18.md) §3). `VLAN 802.1Q` + `nftables` OK. LAN1: `44.7 Mbps` vs `88.1 Mbps` on `4.9.206`, measured with `dd \| nc` sent by the router itself, not iperf3. `EIP-97` crypto absent | iperf3 matrix; offload on the board | Yes |
| The `main` features on the new OS | **`/pro/` answers on the installed system** (HTTP 200); `getHealth 10/10` in RAM. Parity gaps closed in code (PR #59 merged, [`STOCK_UI_PARITY.md`](STOCK_UI_PARITY.md)) | Check them on the installed system | Proof: yes |
| CPU frequency scaling (clock drops when the Wi-Fi is quiet, stock `conservative` 600-800 MHz) | **Proven live on board (2026-12-20):** `800 / 600 / 150 MHz` switching verified on `6.12.112` (`62.1 °C` idle) | — | No |
| A recovery path proven before the first flash (G2) | **HELD (2026-12-20):** `#5 run update_kernel` (`2,097,152 B`, `Erased/Written: OK`, `4.9.206` rebooted intact), `#9` rescue RAM (`read-only`, `dropbear` on `192.168.2.1`, `i29-flash erase yes` refused), and `#10` watchdog (`35.0 s` SoC reset) all PASS on hardware | — | No |

The work on 4.9.206 (PR #2, M1, M3, M6) is legacy: it defines the feature set to reproduce, nothing more. **Work that needs
no router goes first to the open defects below, in the order of the stability roadmap (Wi-Fi first), then to the remaining
Wi-Fi gaps (clients per radio, channel switch, country change: [driver README](../research/kernel-6.12/wave600-gen6b/README.md)).**

### Open board issues and fixes awaiting validation (2026-12-21)

| Defect | Seen | Where it stands |
|---|---|---|
| Broadcast and multicast not delivered to Wi-Fi clients (`dc_mode0`): ARP, mDNS, printing | Installed image, both bands | Patch `0010` fixes the DirectConnect group flag in code; fake-firmware scenarios pass 16/16. Board validation is pending |
| Firmware asserts `APP_FATAL core=0 line=244` | Router, intermittent | Recovered in about 4 s; cause not known |
| `reboot` hangs after a firmware recovery | Installed image | Fixed in `d60fe62`; CI passed, board validation is pending |
| `beacon_prot` must be off for WPA3 clients | Installed image | Fixed in code by `d60fe62`; not yet installed on the router |
| `NULL pointer dereference` in `wave600_dma_poll()` | Simulated-chip CI, intermittent | Patch `0011` fixes the missing-ring diagnostic locally (16/16 fake-firmware scenarios); CI confirmation is pending |
| LAN1 sending half as fast as 4.9 | Router | Not measured with iperf3 yet |

Each one, and every release criterion, has its row in [`STABILITY_STATUS.md`](STABILITY_STATUS.md).

---

## Where the project stands

| Delivery path | State | Gate to the next level |
|---|---|---|
| **Path A** (legacy 4.9) — unlock image + `/overlay` Pro stack (`build_final.py` + `deploy_pro_stack.sh`) | Hardware-tested **before** the 2026-12-14 audit. The audit fixes and the new web stack ([PR #2](https://github.com/morgeek/tenda-i29-OpenWRT/pull/2), `fix/audit-p0`) are CI-green, including the QEMU router, and **ran on the i29 from RAM** on 2026-12-16 ([report](history/RAM_TRIAL_2026-12-16.md)): six blocks pass, flash unchanged. Not installed in flash. **This i29 now runs 6.12**, so T15 cannot be done on it any more. | Another i29 on Tenda's system |
| **Path B** (legacy 4.9) — non-destructive `upgrade.sh` bundle | Works for `i29prod` + `luci-app-i29-pro`; inherits the status of PR #2. | Same as Path A |
| **Path C** (legacy 4.9) — all-in-one `i29_pro.bin` | Builds, reproducible, checked by synthetic tests in CI. Never flashed. **Not distributable.** | Hardware acceptance ([`FIRMWARE_DISTRIBUTION_SPEC.md`](FIRMWARE_DISTRIBUTION_SPEC.md) §4), which needs a UART |
| **Linux 6.12 image** with boot guard and rescue system (`research/kernel-6.12/`) | **Installed on this i29 on 2026-12-20** (at 9 of 13 conditions), Wi-Fi 6 on both bands, guard fallback and `i29-flash` proven for real. | [`FIRST_FLASH_6.12.md`](FIRST_FLASH_6.12.md) 6, 12, 13; [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md) |

**What decides the next weeks:** confirm patches `0010`/`0011` in Research CI, install one green build through the guard, then validate broadcast/multicast on the router. The `APP_FATAL` cause and LAN1 throughput also remain open (steps 1-5 of [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md)). PR #2 and the v4.3.0 release (4.9 stack) can no longer be re-verified on this i29: that needs another unit, or the maintainer's decision.

## Milestones

| # | Milestone | State | Remaining | Exit criteria |
|---|---|---|---|---|
| **M1** | **v4.3.0 "audit hardening" release** (legacy 4.9) | Code, changelog and CI done | Path A re-verified on an i29 still on Tenda's system (this one runs 6.12), merge PR #2, tag the release | CI green on `main`, Path A re-verified on the i29 V1.0, release notes with the behaviour changes |
| **M3** | **Turnkey `i29_pro.bin`** (legacy 4.9) | First-boot reconciliation, HTTPS guard, fail-closed builder, Docker builder and reproducible image done. First-boot setup page **on hold** | A hardware acceptance path: possible now that a UART is used (bench of 19-20 December), not scheduled. Until then M3 ends at "CI-verified, never flashed" | Spec §4 test runs 1 **and** 2 pass on hardware |
| **M4** | **Router-mode field validation** (AP → Router, QVLAN/PVID isolation, Guard rollback) | **On hold:** this i29 stays an access point (maintainer, 2026-12-16) | Live cutover on the device, if it is ever needed | Documented cutover and rollback |
| **M5** | **Maintenance** | Continuous | CVE watch for the cross-built packages (Dropbear, mbedtls 3.6 LTS, dnsmasq, iperf3, https-dns-proxy) and for the stock libcurl 7.66 / mbedtls 2.16 used by `i29acme`; manually dispatch `build-firmware.yml` once after the Node 24 action update. `pages.yml` also deploys on matching pushes to `main` and has a manual dispatch | - |
| **M6** | **Modernize every package** on 4.9.206 (legacy; on 6.12 the packages are OpenWrt 25.12's) ([`PACKAGE_MODERNIZATION_M6.md`](PACKAGE_MODERNIZATION_M6.md)) | Web stack and `ca-bundle` committed; `busybox` 1.37.0, `zlib` 1.3.2, `libnl` 3.12.0 built in CI and tried from RAM on the i29. They do not all fit in `/overlay`: `busybox` needs a rebuilt image ([`OVERLAY_SPACE_2026-12-16.md`](history/OVERLAY_SPACE_2026-12-16.md)) | Stock-flash checks for this 4.9 package set are parked with T15; then curl 8.x, iptables/fw3, `ip`/`tc`, ethtool, iw, tcpdump; removal of the Tenda leftovers (§4 of the doc) | Every package newer than 19.07 or justified; no stock binary broken |
| **M7** | **Linux 6.x full-replacement `.bin` with feature parity** ([`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md); history of gate G1: [`KERNEL_FEASIBILITY_G1.md`](history/KERNEL_FEASIBILITY_G1.md)) | **Installed on the i29 2026-12-20**, Wi-Fi 6 on both bands; G1-G3 held; FIRST_FLASH installation checklist 10/13 | Wi-Fi group traffic, multi-SSID and offload on the board, FIRST_FLASH conditions 6/12/13, a release others can install | The release gate of [`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md) §5 passes on hardware, with the `main` feature set preserved, including Wi-Fi multi-SSID and hardware acceleration |

M2 (Node 24 actions pinned by SHA) is done.

### M7 gates

| Gate | State |
|---|---|
| **G1** sources | **Held.** Linux 6.12 runs on the GRX350 through the community AX50 port. Wi-Fi 6 runs on the board with the `gen6b` patches `0001`-`0009`. NAT offload exists through the PAE (not checked on the board). |
| **G2** recovery | **Held (2026-12-20).** `J1` UART verified bidirectionally, `#5 run update_kernel` executed live (`2,097,152 B`, `Erased/Written: OK`, `4.9.206` booted intact), `#9` rescue RAM (`192.168.2.1`, read-only, `i29-flash erase yes` refused), and `#10` watchdog (`35.0 s` SoC reset) all PASS on hardware. |
| **G3** CI build | **Held.** The i29 6.12 image builds with its device tree, and its kernel fits the stock 2 MiB read (1,878,624 B in CI; 1,878,554 B in the local build). The CI fails if it grows past the limit or if U-Boot refuses it. |
| **G4** hardware | **In progress (`10/13` validated in [`FIRST_FLASH_6.12.md`](FIRST_FLASH_6.12.md)).** Conditions `#1, #2, #3, #4, #5, #7, #8, #9, #10, #11` PASS live on hardware (`#8` live on flashed `6.12.112`, PR #62; `#9` rescue also proven on flash). Remaining: `#6` (3× cold boots / 1 h soak), `#12` (`< 100 °C` 1 h), `#13` (the installed image from one green CI run: today the router runs the CI image of `50650866680` plus modules and settings changed by hand). |

The first installation has its own list of conditions: [`FIRST_FLASH_6.12.md`](FIRST_FLASH_6.12.md).

G2 holds on hardware and the 6.12 image is installed (2026-12-20, at 9 of 13 conditions). **Open: `#6`, `#12`, `#13`**, closed together by the next image from one green CI run ([`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md), step 2).

**Installing is not releasing.** The 13 conditions of FIRST_FLASH say when 6.12 may go into an i29's flash. A release needs the much stricter gate of the stability roadmap (§5: 30 cold boots, 24 h per band, 100 recovery cycles, iperf3, no Oops, reproducible build); its state, criterion by criterion, is in [`STABILITY_STATUS.md`](STABILITY_STATUS.md).

## Features planned for the 6.12 image

Requested by the maintainer on 2026-12-17, for the 6.12 image only, in this order. Details, current state and dependencies: [`FEATURES_6.12_PLAN.md`](FEATURES_6.12_PLAN.md).

| Priority | Feature | Blocked by |
|---|---|---|
| **C0** | Keep CPU frequency scaling from the stock image (profiles `performance` / `balanced` / `eco` in `/pro/`) | **Proven live on board (2026-12-20):** `800 / 600 / 150 MHz` switching verified on `6.12.112` |
| **1** | Fast roaming between access points: add 802.11r to the existing 802.11k/v | `wave600` passing FT and action frames to hostapd |
| **2** | Isolated IoT network: own SSID, reaches only Home Assistant and the MQTT broker | Multi-SSID on the real chip; VLAN or bridge filtering choice |
| **3** | Per-device Wi-Fi health history, sent to Home Assistant over MQTT | Done in code (`i29-mqttd`, [`MQTT_HOME_ASSISTANT_SPEC.md`](MQTT_HOME_ASSISTANT_SPEC.md)); broker traffic on the board not checked |
| 4 | Automatic channel choice at night (survey + CSA when idle) | Channel survey and CSA in the driver |
| 5 | Logs and config backups to the Synology NAS | Settings backup done in code ([`NAS_BACKUP.md`](NAS_BACKUP.md)), not yet on the router |
| 6 | Guest Wi-Fi with QR code, schedule and rate limit | F2 |

## Waiting for the maintainer

1. **Wi-Fi group traffic** (`dc_mode0`): confirm patch `0010` on both bands after it is included in a green build installed through the guard; compare with the old encoding using the documented `dc_group_flag` procedure in [`STABILITY_STATUS.md`](STABILITY_STATUS.md). If the fix does not work, use the `dc_mcast_sid` diagnostic values in [HW_FINDINGS, section 22](HW_FINDINGS_2026-12-20.md). Its diagnostic module source exists only on the router and build container; commit it if it is retained for further debugging.
2. **The next image from one green CI run**, installed through the guard by an agent with the maintainer present and the console connected (`sysupgrade` of a `tenda_i29-guard` image), then the three cold starts and the hour under 100 °C recorded on it: closes FIRST_FLASH 6, 12, 13, and gives every later result one build to refer to.
3. **Tenda GPL request:** sent, no answer recorded. A fallback only.

## Decisions in force

- **Linux 4.9 is legacy and reference only; new development and acceptance target Linux 6.12 (2026-12-21,** [`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md)**).**
- **`main` waits for the 6.12 release (2026-12-21):** it keeps the 4.9 stack (v1.0.0); `fix/audit-p0` goes to `main` only when the release gate of the stability roadmap passes. PR #2 and `backport/main-4.9-fixes` stay pending.
- **CI scope (2026-12-21):** plan B (MaxLinear's driver) and K6 (second kernel) are out of the CI; their code stays. The simulated chip runs plan A only.
- **Installing on the router (2026-12-21):** an agent may run the `sysupgrade` through the guard only with the maintainer present and the serial console on `J1` connected; agents prepare the image, its SHA-256 and the procedure.
- **Work order (2026-12-21):** Wi-Fi broadcast and multicast first (T55), then the other open defects.
- This i29 stays an access point; router mode is not needed (2026-12-16). LAN/WAN tests of the stability roadmap are therefore an accepted limitation. `dnsmasq`, `iperf3` and encrypted DNS are optional packages.
- **UART (decided 2026-12-17):** a serial console on `J1`, used since 2026-12-20; no SOIC-8 clip. Path C (`i29_pro.bin`, 4.9) is not flashed. This i29 runs the 6.12 image with the boot guard (installed 2026-12-20 at 9 of 13 conditions, [`FIRST_FLASH_6.12.md`](FIRST_FLASH_6.12.md)).
- First-boot setup page: design direction chosen (LAN-only, one time), on hold for the same reason.
- Binary delta patches (channel C): on hold, because a delta against a recompressed SquashFS carries vendor content.
- 2FA covers `/pro/` only. LuCI classic, generic ubus objects and SSH are documented as not covered.
- Per-source SSH rate limit (T07): closed, the stock kernel ships neither `xt_hashlimit` nor `xt_recent`.

## Low-priority hardware research

- IPsec (strongSwan) offload through the `EIP-97` in router mode.
- `mtlk` vs `nl80211` station field audit, `hostapd` syslog noise, idle thermal behaviour (`limitTemperature.sh` stays untouched).
- The other axes of [`CONTROL_SURFACE_MAP.md`](history/CONTROL_SURFACE_MAP.md).

---

## Hard Platform Ceilings (Honest Limits)

- **The stock firmware paths (`main`) remain on kernel `4.9.206`:** the closed-source `mtlk.ko` (Wi-Fi 6 AX3000) and `ppa_api.ko` (`MPEFW`) only work with it. The Linux 6.12 image uses replacement drivers (`wave600_wifi`, the PAE for offload) and runs on this i29 since 2026-12-20; it must preserve the `main` feature set before it replaces the baseline for others (offload and multi-SSID not yet checked on the board). The stock kernel lacks native **WireGuard**, **TCP BBR**, **`sch_cake`**, **`sch_fq_codel`**, and **`zram`**.
- **Physical `1 Gbps` Ethernet ceiling:** `lan0` and `lan1` (`eth1` and `eth0_4` on Tenda's system) are 1000BASE-T ports (`~940 Mbps` practical ceiling).
- **`128 MiB` RAM & `16 MiB` SPI NOR (`3 MiB` JFFS2 overlay on Tenda's layout; about 5.5 MiB free on the 6.12 guard layout):** Any heavy on-router services (adblock DNS lists, full packet capture) must stay streaming/off-device or inside SquashFS builds.
