# The way to the goal

State: 2026-12-22. The goal: one flashable image that replaces the whole system of the i29 with Linux 6.12 and keeps
everything `main` does today, several Wi-Fi networks and hardware acceleration included, accepted by the release gate of
[`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md) (Linux 4.9 is legacy since 2026-12-21). This page is
**the plan**: what is left, in order, following that roadmap's priorities (Wi-Fi, Ethernet, recovery, tests, release).
Results, criterion by criterion: [`STABILITY_STATUS.md`](STABILITY_STATUS.md). The state of each part is in [`ROADMAP.md`](ROADMAP.md), the facts seen on the board in
[`HW_FINDINGS_2026-12-20.md`](HW_FINDINGS_2026-12-20.md).

**Where we are:** the i29 runs Linux 6.12.112 / OpenWrt 25.12.6, installed in its flash behind the boot guard since
2026-12-20, with Wi-Fi 6 on both bands, the serial console on `J1`, and a rescue system that has already repaired it once.
Since 2026-12-22 it runs an unchanged CI image (now `d3a1ee2`), in which broadcast and multicast reach Wi-Fi clients, `reboot` works after a
firmware recovery, and the network load is spread over the cores. The main defect, the Wi-Fi firmware assert (D2), has not come back since
its fix is installed (2 h 56 with the interferer detection on); a night must confirm it. The Wi-Fi parity scope and acceptance matrix are in
[`WIFI_6.12_PARITY.md`](WIFI_6.12_PARITY.md). What is left is to make it as good as Tenda's system, then to make it something others can install.

## 1. Done

| # | Step | When, where proven |
|---|---|---|
| 1 | Full backup, second copy | 2026-12-20, local + NAS ([FIRST_FLASH](FIRST_FLASH_6.12.md) row 1) |
| 2 | Serial console, both ways | 2026-12-20 ([HW_FINDINGS §15](HW_FINDINGS_2026-12-20.md#15-verified-uart-j1-pinout--b1-u-boot-register-diff)) |
| 3 | U-Boot's LAN1 recovery: handshake and full `rehearse` (`write` never run on the board) | 2026-12-18 ([results](BENCH_RESULTS_2026-12-18.md)) |
| 4 | Linux 6.12 from RAM, both sockets, flash read | 2026-12-20 (HW_FINDINGS §16-18) |
| 5 | Rescue system from RAM, SSH at `192.168.2.1`; way back `run update_kernel`; watchdog reset | 2026-12-20 (FIRST_FLASH rows 5, 9, 10) |
| 6 | First installation behind the boot guard, then the guard's fallback to the rescue system and `i29-flash` for real | 2026-12-20: 9/13 conditions at installation, now 10/13 ([FIRST_FLASH](FIRST_FLASH_6.12.md)) |
| 7 | Wi-Fi on both bands with real clients (plan A, patches `0001`-`0009`), a 7 h 50 night at 83 °C | 2026-12-20/21 (HW_FINDINGS §20-22) |
| 8 | CI images installed unchanged, with `sysupgrade` through the guard (`349a500`, `c234dd0`, then `d3a1ee2`): group frames to Wi-Fi clients (`0012`), `reboot` after a recovery, load spread over the cores, no firmware assert so far (`0019` + `0020`) | 2026-12-22 (HW_FINDINGS §27-30) |

The maintainer discontinued all Linux 4.9 stack work on 2026-12-21. T15 and the remaining PR #2 hardware checks are closed without validation; the 4.9 code remains a feature reference for the 6.12 parity goal.

## 2. What is left, in order

| # | Step | Risk for the router | It decides |
|---|---|---|---|
| 1 | **Wi-Fi firmware asserts** (D2, D11): a night on the installed image, interferer detection on. The first 2 h 56 and seven Wi-Fi restarts are clean ([hardware log §30](HW_FINDINGS_2026-12-20.md#30-image-d3a1ee2-pr-93-no-208-s-crash-with-the-detection-on-clean-reloads-right-mqtt-identity-2026-12-22-1332-to-1430-local)) | None: only waiting | Whether the asserts are gone: this blocks R8, R12 and every long run |
| 2 | **FIRST_FLASH conditions 6 and 12** on the installed CI image: three cold starts, one hour below 100 °C. End of D1: SSDP, a printed page, DHCP renewal | None | Conditions 6, 12 and 13; R15 needs the release candidate itself. Full-image reproducibility remains open under R14 |
| 3 | **Several networks per radio** (main + guest) on the real chip | None | A feature of `main` the goal names, only simulated so far |
| 4 | **Speed**: `cpu0` limits LAN1 near 360 Mb/s, Tenda's system does 439-550 Mb/s at 15-18 % of the processor. In order: turn GRO off on the present image, after the stability trial (the output queue of LAN1 loses nothing, measured); then try the packet-path patches one by one (`net_bench.sh`, `short_path`, `rx_spread`); then the hardware bridge, by hand (`right_fdb`), then by itself (`right_auto`). All are on the branch `agent/T101-follow-the-bridge`; then the comparison with Tenda's system ([reference](STOCK_WIFI_REFERENCE_2026-12-17.md)) | Low: every switch is off by default and lost at a restart. `flow_offloading_hw` stays off | Feature parity (gate G4), hardware acceleration |
| 5 | `/pro/` on 6.12: the [UI gap list](STOCK_UI_PARITY.md) checked on the board, not only built | None | Parity of the interface |
| 6 | **The release gate's long runs** on that one build: 30 cold boots, 24 h per band and both, 100 recovery cycles, 12 h of iperf3 (the tools come first, tried on virtual machines) | None | The release gate (§5 of the stability roadmap) |
| 7 | **Release**: an image others can install (`i29_prepare_install.py` puts the i29's own Wi-Fi firmware in it, never published), the recovery guides, then the maintainer's decision for `main` | For others' routers: the FIRST_FLASH table stays mandatory for them | The goal |

Without the router, agents can take T56 (behaviour tests for the `/pro/` methods) and T58 (demo screenshots) from
[`AGENT_TASKBOARD.md`](AGENT_TASKBOARD.md), which also lists the branches that wait for a review or for the router.

## 3. What we learned about working on it

1. **Start the whole system, not its parts.** That is how the missing Wi-Fi scripts were found. The CI does it at each build now.
2. **Type the commands of a procedure before you publish it.** On 2026-12-17 alone, three written ways back were wrong: the failsafe key that Tenda has disabled, a missing device file, and a factory image in which nobody can log in. Each looked right on paper.
3. **Prepare the failure.** For each step on the board, know before what to record and what to try next. A session is short, and the maintainer's evening too.
4. **One change at a time on the board**, and the same commit for all the trials that count for the installation.
5. **Say what is proven and where**: read in the code, run in an emulator, run on a virtual machine, run on the i29. Only the last one counts for the table of the first installation.
6. **A setting that fixes a fault on the router goes into the image the same day** (`beacon_prot`, 2026-12-21): otherwise the next installation loses it.

Everything found by simulation is in [`SIMULATION_FINDINGS.md`](SIMULATION_FINDINGS.md). The plan of 2026-12-17, with what to do
after each answer of the first start, is in [`history/`](history/README.md).
