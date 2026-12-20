# Roadmap — Tenda i29 V1.0 OpenWrt Pro

Open work only, maintained by the lead agent. State: **2026-12-18**. Finished work is in [`DELIVERED.md`](DELIVERED.md) and [`CHANGELOG.md`](../CHANGELOG.md); tasks for other agents are in [`AGENT_TASKBOARD.md`](AGENT_TASKBOARD.md).

## Ultimate goal

Produce a flashable `.bin` that replaces the i29's complete OS with a recent Linux `6.x` release and preserves the functionality already present on Git `main`, including Wi-Fi multi-SSID and Intel PPA hardware acceleration. The current Linux `4.9.206` firmware is the known-good baseline and compatibility reference, not the final destination. PR #2, T22, and the other work on the current branch are intermediate steps toward this image. M7 is the kernel-migration track; its current Linux `6.12` research is a candidate, while recovery, hardware boot, and full feature parity remain required before acceptance or flashing.

**Order of the steps and what to do with each result: [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md).**

### Distance to the goal (2026-12-18)

| The final `.bin` needs | Today | Missing | Router needed? |
|---|---|---|---|
| Linux 6.x that boots on the i29 | 6.12 image with an i29 device tree builds in CI. The start from RAM over a serial console is written and rehearsed in the real U-Boot, emulated ([`UART_RAM_BOOT.md`](UART_RAM_BOOT.md)); that image cannot write the flash | First boot. Needs a readable serial line (bench session of 19-20 December) | Yes |
| A kernel U-Boot can load | **Solved off-device:** 1,878,554 B, 218,598 B under the 2 MiB limit. The real U-Boot loads it from flash in the emulator | — | No |
| Wi-Fi 6 on both bands | Two drivers: ours (`gen6b` patches 0001-0004, in the image) and MaxLinear's (plan B, built by the CI for a start from RAM). Both run the whole system on a simulated i29 chip: 4 networks, a client on each ([results](WIFI_DRIVERS_VM_2026-12-18.md)); four faults found that way and fixed | Bring-up on the real chip (about 3 weeks estimated). The stock driver serves both bands from the first PCIe link's interrupt. Every firmware file the driver asks for is on the i29 | Yes |
| **Multi-SSID** | **Code done:** up to 8 SSIDs per radio, isolated by what the hardware reports. Tested with hostapd and WPA2 clients on a fake firmware ([`mock/`](../research/kernel-6.12/wave600-gen6b/mock/README.md)) | Proof on the real chip. 32 clients per radio (the stock driver takes 127). Channel change without disconnection | Proof: yes |
| Memory | The i29 has 128 MiB. Computed: about 94 MB left for programs and caches with 6.12, the switch and the Wi-Fi driver ([study §9](WAV600_GEN6B_STUDY.md#9-memory-and-the-two-pcie-links-2026-12-16)). The Wi-Fi driver wasted about 50 MB more: fixed by patch 0003 | Measure on the board | Yes |
| Hardware acceleration | PAE NAT offload through nftables, built as modules | Throughput and session count compared with the stock PPA | Yes |
| The `main` features on the new OS | **`/pro/` complete in the image**, with `i29prod` and band steering, except the LED meanings ([`FEATURE_PORT_INVENTORY.md`](FEATURE_PORT_INVENTORY.md)). Tested on a real OpenWrt 25.12 user space and on simulated radios; stock answers unchanged | Proof on the board; LED meanings | Proof: yes |
| CPU frequency scaling (clock drops when the Wi-Fi is quiet, stock `conservative` 600-800 MHz) | **Driver written and built (2026-12-18):** 800/600/150 MHz as stock, `/pro/` profiles applied at boot, CPU held at 150 MHz at 115 C as stock. Nothing changes at boot until a profile is chosen. Kernel +11 KB ([C0](FEATURES_6.12_PLAN.md#c0-cpu-frequency-scaling-keep-it-on-612)) | Read the register on Tenda's system (bench §5.3), then switch speeds on 6.12 from RAM | Proof: yes |
| A recovery path proven before the first flash (G2) | Listener proven by emulation. After the first install, a [boot guard and a rescue system](ANTIBRICK_DESIGN.md) take over: written with its installer, tested with the real U-Boot in an emulator, power cuts included | Live handshake, or an SPI clip backup | Yes |

The work on 4.9.206 (PR #2, M5, M6) protects the baseline and defines the feature set to reproduce. It does not shorten
this list by itself: **work that needs no router should go first to the port of these features, then to the Wi-Fi gaps (clients per radio, channel switch, country change; see the
[driver README](../research/kernel-6.12/wave600-gen6b/README.md)).**

---

## Where the project stands

| Delivery path | State | Gate to the next level |
|---|---|---|
| **Path A** — unlock image + `/overlay` Pro stack (`build_final.py` + `deploy_pro_stack.sh`) | Hardware-tested **before** the 2026-12-14 audit. The audit fixes and the new web stack ([PR #2](https://github.com/morgeek/tenda-i29-OpenWRT/pull/2), `fix/audit-p0`) are CI-green, including the QEMU router, and **ran on the i29 from RAM** on 2026-12-16 ([report](RAM_TRIAL_2026-12-16.md)): six blocks pass, flash unchanged. Not yet installed in flash. | T15 |
| **Path B** — non-destructive `upgrade.sh` bundle | Works for `i29prod` + `luci-app-i29-pro`; inherits the status of PR #2. | T15 |
| **Path C** — all-in-one `i29_pro.bin` | Builds, reproducible, checked by synthetic tests in CI. Never flashed. **Not distributable.** | Hardware acceptance ([`FIRMWARE_DISTRIBUTION_SPEC.md`](FIRMWARE_DISTRIBUTION_SPEC.md) §4), which needs a UART |

**The bottleneck is T15.** PR #2, the v4.3.0 release, M6 and the refresh of `VERIFIED_FACTS.md` all wait for one hardware session.

## Milestones

| # | Milestone | State | Remaining | Exit criteria |
|---|---|---|---|---|
| **M1** | **v4.3.0 "audit hardening" release** | Code, changelog and CI done | T15, merge PR #2, tag the release | CI green on `main`, Path A re-verified on the i29 V1.0, release notes with the behaviour changes |
| **M3** | **Turnkey `i29_pro.bin`** | First-boot reconciliation, HTTPS guard, fail-closed builder, Docker builder and reproducible image done. First-boot setup page **on hold** | A hardware acceptance path: possible now that a UART is used (bench of 19-20 December), not scheduled. Until then M3 ends at "CI-verified, never flashed" | Spec §4 test runs 1 **and** 2 pass on hardware |
| **M4** | **Router-mode field validation** (AP → Router, QVLAN/PVID isolation, Guard rollback) | **On hold:** this i29 stays an access point (maintainer, 2026-12-16) | Live cutover on the device, if it is ever needed | Documented cutover and rollback |
| **M5** | **Maintenance** | Continuous | CVE watch for the cross-built packages (Dropbear, mbedtls 3.6 LTS, dnsmasq, iperf3, https-dns-proxy) and for the stock libcurl 7.66 / mbedtls 2.16 used by `i29acme`; one manual run of `pages.yml` and `build-firmware.yml`, which are dispatch-only and have not run since the move to Node 24 actions | — |
| **M6** | **Modernize every package** on 4.9.206 ([`PACKAGE_MODERNIZATION_M6.md`](PACKAGE_MODERNIZATION_M6.md)) | Web stack and `ca-bundle` committed; `busybox` 1.37.0, `zlib` 1.3.2, `libnl` 3.12.0 built in CI and tried from RAM on the i29. They do not all fit in `/overlay`: `busybox` needs a rebuilt image ([`OVERLAY_SPACE_2026-12-16.md`](OVERLAY_SPACE_2026-12-16.md)) | T15 for all of them; then curl 8.x, iptables/fw3, `ip`/`tc`, ethtool, iw, tcpdump; removal of the Tenda leftovers (§4 of the doc) | Every package newer than 19.07 or justified; no stock binary broken |
| **M7** | **Linux 6.x full-replacement `.bin` with feature parity** ([`KERNEL_FEASIBILITY_G1.md`](KERNEL_FEASIBILITY_G1.md)) | Image, boot guard, rescue system, installer and features written and tested without the board | G2, G4, then Wi-Fi and offload on hardware | Replacement image accepted on hardware with a proven recovery path and the `main` feature set preserved, including Wi-Fi multi-SSID and PPA acceleration |

M2 (Node 24 actions pinned by SHA) is done.

### M7 gates

| Gate | State |
|---|---|
| **G1** sources | **Held.** Linux 6.12 runs on the GRX350 through the community AX50 port. Wi-Fi 6 needs the `gen6b` patch, which is written and compiles. NAT offload exists through the PAE. |
| **G2** recovery without UART | **Not held.** The U-Boot network listener is proven by static analysis and emulation only, full transfers and failures included. The sender is written ([`tools/tenda_restore.py`](UBOOT_RECOVERY_G2.md#the-sender-toolstenda_restorepy)), with a rehearsal that writes nothing. On the board on 2026-12-18: U-Boot answered on the LAN1 socket and the rehearsal of the factory file passed (5.2 s of 15, nothing written, [results](BENCH_RESULTS_2026-12-18.md#part-c-u-boots-network-recovery-on-lan1)). Missing: one real `write` of a known-good image. An SPI clip backup would settle the question on its own. |
| **G3** CI build | **Held.** The i29 6.12 image builds with its device tree, and its kernel fits the stock 2 MiB read (1,878,554 B). The CI fails if it grows past the limit or if U-Boot refuses it. |
| **G4** hardware | Not started. Everything above the kernel was run on virtual machines ([`SIMULATION_FINDINGS.md`](SIMULATION_FINDINGS.md)). Ready: start from RAM with a serial console ([`UART_RAM_BOOT.md`](UART_RAM_BOOT.md)), no flash write, for the main system and for the rescue system. The way through the U-Boot environment is impossible ([`M7_RAM_BOOT_TEST.md`](M7_RAM_BOOT_TEST.md)). |

The first installation has its own list of conditions: [`FIRST_FLASH_6.12.md`](FIRST_FLASH_6.12.md).

Until G2 holds, **no kernel image is flashed** and the byte-identical kernel rule of [`AGENTS.md`](../AGENTS.md) stays in force.

## Features planned for the 6.12 image

Requested by the maintainer on 2026-12-17, for the 6.12 image only, in this order. Details, current state and dependencies: [`FEATURES_6.12_PLAN.md`](FEATURES_6.12_PLAN.md).

| Priority | Feature | Blocked by |
|---|---|---|
| **C0** | Keep CPU frequency scaling from the stock image (profiles `performance` / `balanced` / `eco` in `/pro/`) | **Written and built 2026-12-18**; proof on the board (the timers do not follow the CPU clock: no rescaling needed) |
| **1** | Fast roaming between access points: add 802.11r to the existing 802.11k/v | `wave600` passing FT and action frames to hostapd |
| **2** | Isolated IoT network: own SSID, reaches only Home Assistant and the MQTT broker | Multi-SSID on the real chip; VLAN or bridge filtering choice |
| **3** | Per-device Wi-Fi health history, sent to Home Assistant over MQTT | The MQTT spec written separately (2026-12-17) |
| 4 | Automatic channel choice at night (survey + CSA when idle) | Channel survey and CSA in the driver |
| 5 | Logs and config backups to the Synology NAS | Nothing on the router side |
| 6 | Guest Wi-Fi with QR code, schedule and rate limit | F2 |

## Waiting for the maintainer

The actions below are ranked by gain in [`RISK_REDUCTION_PLAN.md`](RISK_REDUCTION_PLAN.md). T15 can now start with a RAM-only trial, block by block (`tools/ram_trial.sh`): nothing is written to flash and a reboot undoes it.

1. **T15**, the hardware session: step-by-step runbook in [`HARDWARE_SESSION_T15.md`](HARDWARE_SESSION_T15.md). It is the only thing left before PR #2 can go to `main`.
2. **SPI backup with a SOIC-8 clip** (axis A1 of [`CONTROL_SURFACE_MAP.md`](CONTROL_SURFACE_MAP.md)): recommended before any write below the kernel.
3. **Listener handshake** through the LAN1 socket ([`UBOOT_RECOVERY_G2.md`](UBOOT_RECOVERY_G2.md), next steps). It erases nothing.
4. **Full `mtd0..mtd8` dump** for T22: read twice from Linux on 2026-12-16, identical ([report](READONLY_TESTS_2026-12-16.md), test 3), and refreshed 2026-12-20 with a second copy verified on the NAS (`11/11` SHA-256 OK, [`FIRST_FLASH_6.12.md`](FIRST_FLASH_6.12.md) condition `#1`).
5. **Tenda GPL request:** sent, no answer recorded. Send a reminder after 30 days. This is only a fallback now.

## Decisions in force

- This i29 stays an access point; router mode is not needed (2026-12-16). `dnsmasq`, `iperf3` and encrypted DNS are optional packages.
- **UART (decided 2026-12-17):** a serial console is used for the bench session of 19-20 December ([`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md), step 2); no SOIC-8 clip. Until hardware acceptance passes, Path C must not be flashed; Path A is the supported install method.
- First-boot setup page: design direction chosen (LAN-only, one time), on hold for the same reason.
- Binary delta patches (channel C): on hold, because a delta against a recompressed SquashFS carries vendor content.
- 2FA covers `/pro/` only. LuCI classic, generic ubus objects and SSH are documented as not covered.
- Per-source SSH rate limit (T07): closed, the stock kernel ships neither `xt_hashlimit` nor `xt_recent`.

## Low-priority hardware research

- IPsec (strongSwan) offload through the `EIP-97` in router mode.
- `mtlk` vs `nl80211` station field audit, `hostapd` syslog noise, idle thermal behaviour (`limitTemperature.sh` stays untouched).
- The other axes of [`CONTROL_SURFACE_MAP.md`](CONTROL_SURFACE_MAP.md).

---

## Hard Platform Ceilings (Honest Limits)

- **Existing validated firmware paths remain on kernel `4.9.206`:** the closed-source `mtlk.ko` (Wi-Fi 6 AX3000) and `ppa_api.ko` (`MPEFW`) only work with it. M7 studies a Linux 6.12 port with replacement drivers as a candidate for the final full-OS `.bin`; that image must preserve the `main` feature set before it replaces the current baseline. The stock kernel lacks native **WireGuard**, **TCP BBR**, **`sch_cake`**, **`sch_fq_codel`**, and **`zram`**.
- **Physical `1 Gbps` Ethernet ceiling:** `eth1` and `eth0_4` are 1000BASE-T ports (`~940 Mbps` practical ceiling).
- **`128 MiB` RAM & `16 MiB` SPI NOR (`3 MiB` JFFS2 overlay):** Any heavy on-router services (adblock DNS lists, full packet capture) must stay streaming/off-device or inside SquashFS builds.
