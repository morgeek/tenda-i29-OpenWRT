# The way to the goal

State: 2026-12-21, lead. The goal: one flashable image that replaces the whole system of the i29 with Linux 6.12 and keeps
everything `main` does today, several Wi-Fi networks and hardware acceleration included, accepted by the release gate of
[`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md) (Linux 4.9 is legacy since 2026-12-21). This page is
**the plan**: what is left, in order, following that roadmap's priorities (Wi-Fi, Ethernet, recovery, tests, release).
Results, criterion by criterion: [`STABILITY_STATUS.md`](STABILITY_STATUS.md). The state of each part is in [`ROADMAP.md`](ROADMAP.md), the facts seen on the board in
[`HW_FINDINGS_2026-12-20.md`](HW_FINDINGS_2026-12-20.md).

**Where we are:** the i29 runs Linux 6.12.112 / OpenWrt 25.12.6, installed in its flash behind the boot guard since
2026-12-20, with Wi-Fi 6 on both bands, the serial console on `J1`, and a rescue system that has already repaired it once.
What is left is to make it as good as today's system, then to make it something others can install.

## 1. Done

| # | Step | When, where proven |
|---|---|---|
| 1 | Full backup, second copy | 2026-12-20, local + NAS ([FIRST_FLASH](FIRST_FLASH_6.12.md) row 1) |
| 2 | Serial console, both ways | 2026-12-20 ([HW_FINDINGS §15](HW_FINDINGS_2026-12-20.md#15-verified-uart-j1-pinout--b1-u-boot-register-diff)) |
| 3 | U-Boot's LAN1 recovery: handshake and full `rehearse` (`write` never run on the board) | 2026-12-18 ([results](BENCH_RESULTS_2026-12-18.md)) |
| 4 | Linux 6.12 from RAM, both sockets, flash read | 2026-12-20 (HW_FINDINGS §16-18) |
| 5 | Rescue system from RAM, SSH at `192.168.2.1`; way back `run update_kernel`; watchdog reset | 2026-12-20 (FIRST_FLASH rows 5, 9, 10) |
| 6 | First installation behind the boot guard, then the guard's fallback to the rescue system and `i29-flash` for real | 2026-12-20, at 9 of 13 conditions (HW_FINDINGS §20, [FIRST_FLASH](FIRST_FLASH_6.12.md)) |
| 7 | Wi-Fi on both bands with real clients (plan A, patches `0001`-`0009`), a 7 h 50 night at 83 °C | 2026-12-20/21 (HW_FINDINGS §20-22) |

T15 (installing the 4.9 Pro stack of PR #2 on this i29) no longer applies: the 4.9 system is not on it any more.

## 2. What is left, in order

| # | Step | Risk for the router | It decides |
|---|---|---|---|
| 1 | **Broadcast and multicast to Wi-Fi clients** (`dc_mode0`: ARP, mDNS, printing fail), and the **crash in `wave600_dma_poll()`** that the CI catches now and then on the simulated chip | None: a module parameter tried live, then patches; the crash is found without the router | The house's printers and discovery; a driver that never crashes (release gate: no Oops) |
| 2 | **The next image from one green CI run** through the guard (`sysupgrade` of a `tenda_i29-guard` image): brings the audit fixes of 2026-12-21 (reboot that hung, `beacon_prot` in the image, `/pro/` flash guard) and makes the router run a commit again, not hand-made changes | Low: the guard and the rescue system are proven | FIRST_FLASH conditions 13, then 6 (three cold starts) and 12 (an hour under 100 °C, recorded) on that image |
| 3 | **Wi-Fi firmware asserts** (`APP_FATAL core=0 line=244`, recovered in about 4 s) | None | Whether they cost clients; their cause on the firmware side |
| 4 | **Several networks per radio** (main + guest) and **hardware offload** (PAE, `flow_offloading_hw`) on the board | None | The two features of `main` the goal names; neither is checked on 6.12 yet |
| 5 | **LAN1 throughput** (44.7 vs 88.1 Mb/s on 4.9) and the speed, clients and channel-change comparison with Tenda's system ([reference](STOCK_WIFI_REFERENCE_2026-12-17.md)) | None | Feature parity (gate G4) |
| 6 | `/pro/` on 6.12: the [UI gap list](STOCK_UI_PARITY.md) checked on the board, not only built | None | Parity of the interface |
| 7 | **The release gate's long runs** on that one build: 30 cold boots, 24 h per band and both, 100 recovery cycles, 12 h of iperf3 (the tools come first, tried on virtual machines) | None | The release gate (§5 of the stability roadmap) |
| 8 | **Release**: an image others can install (`i29_prepare_install.py` puts the i29's own Wi-Fi firmware in it, never published), the recovery guides, then the maintainer's decision for `main` | For others' routers: the FIRST_FLASH table stays mandatory for them | The goal |

Without the router, agents can take: the `dc_mode0` group traffic in the driver (`wave600_dma_start_xmit()`, sub-interface
`0x00ff` vs `0x1FF`), behaviour tests for the `/pro/` methods added on 2026-12-19/20, and step 7's documents
([`AGENT_TASKBOARD.md`](AGENT_TASKBOARD.md)).

## 3. What we learned about working on it

1. **Start the whole system, not its parts.** That is how the missing Wi-Fi scripts were found. The CI does it at each build now.
2. **Type the commands of a procedure before you publish it.** On 2026-12-17 alone, three written ways back were wrong: the failsafe key that Tenda has disabled, a missing device file, and a factory image in which nobody can log in. Each looked right on paper.
3. **Prepare the failure.** For each step on the board, know before what to record and what to try next. A session is short, and the maintainer's evening too.
4. **One change at a time on the board**, and the same commit for all the trials that count for the installation.
5. **Say what is proven and where**: read in the code, run in an emulator, run on a virtual machine, run on the i29. Only the last one counts for the table of the first installation.
6. **A setting that fixes a fault on the router goes into the image the same day** (`beacon_prot`, 2026-12-21): otherwise the next installation loses it.

Everything found by simulation is in [`SIMULATION_FINDINGS.md`](SIMULATION_FINDINGS.md). The plan of 2026-12-17, with what to do
after each answer of the first start, is in [`history/`](history/README.md).
