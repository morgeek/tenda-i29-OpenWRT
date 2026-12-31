# Completed agent task rows and briefs (2026-12-21)

> **Archived.** Nothing here is a task or a state. Now: [`PLAN.md`](../PLAN.md) and [`STATUS.md`](../STATUS.md).

Completed rows and detailed briefs moved from the active queue in [`AGENT_TASKBOARD.md`](AGENT_TASKBOARD.md). They remain here as a dated record. Evidence links are preserved; detailed briefs follow the completion table.

| ID | Title | Area | Size | Status at archive |
|---|---|---|---|---|
| T16 | Refresh verified facts for the 6.12 system on the i29 | docs | S | **done** (2026-12-21; commits `cd8b667`, `1570565`) |
| T25 | Run `tools/wav600_cal_check` on the i29's own calibration file | research | S (5 min) | **done** (2026-12-17): `RESULT: PASS`, both drivers keep the same values ([report](RAM_TESTS_2026-12-17.md#a-on-the-mac)) |
| T28 | `i29prod` on Linux 6.12 | i29prod | L | **done** (lead, 2026-12-17): `i29prod` 2.8.0, in the 6.12 image. Tested on an OpenWrt 25.12 user space, not on the i29 |
| T29 | Band steering on 6.12 | 6.12 / rpcd | M | **done** (lead, 2026-12-17): `usteer` with a fix, [`STEERING_6.12.md`](../reference/STEERING_6.12.md). Simulated radios only, not the i29 |
| T30 | The 14 Config Guard methods on 6.12 | rpcd | L | **done** (lead, 2026-12-17), see [`FEATURE_PORT_INVENTORY.md`](FEATURE_PORT_INVENTORY.md#settings-behind-the-config-guard-t30-2026-12-17). Not on the i29 |
| T31 | IPv6 gap of the SSH and web rules on the stock image | security | M | **done** 2026-12-17 and checked on the i29, merged (PR #29). Measured on the i29 on 2026-12-17: only SSH answers over IPv6, `uhttpd` does not ([report](RAM_TESTS_2026-12-17.md#b-t31-ipv6)) |
| T32 | Local step that puts the i29's own `gen6b` Wi-Fi firmware into the 6.12 image | 6.12 build | M | **done** (lead, 2026-12-17): `tools/i29_wifi_fw.py`. Not run on the i29 |
| T33 | `tests/test_ram_trial.py` fails once on macOS | tests | S | **done** (2026-12-17): padding of BSD `wc`, 12 of 12 on macOS ([report](RAM_TESTS_2026-12-17.md#a-on-the-mac)) |
| T37 | Second reading of `grx500_tenda_i29.dts` against Tenda's device tree | 6.12 | M | **done 2026-12-17** by the lead: [`DTS_REVIEW.md`](DTS_REVIEW.md). Two faults found on the flash controller, fixed |
| T38 | What Tenda's Wi-Fi driver and PCIe look like when they work | 6.12 / device | S | **done** 2026-12-17 by the agent at the router, merged (PR #31) |
| T39 | Plan B for the Wi-Fi: the manufacturer's published driver on 6.12 | 6.12 | M | **done 2026-12-17** by the lead: [`WIFI_PLAN_B.md`](WIFI_PLAN_B.md). Feasible; a current version exists |
| T40 | Compare our port with the Linux 6.18 one that runs on a real GRX350 | 6.12 | M | **done 2026-12-17** by the lead: [`PORT_COMPARISON_6.18.md`](PORT_COMPARISON_6.18.md). Three faults fixed |
| T41 | Build MaxLinear's 2025 driver against our 6.12 kernel | 6.12 | M | **done 2026-12-18** by the lead: builds, CI makes its modules, runs on a simulated chip with both drivers ([results](WIFI_DRIVERS_VM_2026-12-18.md)) |
| T43 | The simulated Wi-Fi chip in CI: both drivers, whole system, same scenario | 6.12 / CI | M | **done** (lead, 2026-12-18): scripts in `research/kernel-6.12/iwlwav/vm/`, both drivers pass with synthetic files, green in CI on `d7c9bd1`, now a blocking step of the Research CI; the chip also checks the start sequence (W1): [task details](#t43--the-simulated-wi-fi-chip-in-ci) |
| T44 | CPU frequency on 6.12 (plan C0): driver, profiles, thermal limit | 6.12 | M | **done off-board** (lead, 2026-12-18): [C0](FEATURES_6.12_PLAN.md#c0-cpu-frequency-scaling-keep-it-on-612). Proof on the i29: bench §5.3 (read-only), then from RAM 🔌 |
| T42 | Corrections of `wave600_wifi` made by NexeliaWRT | 6.12 | S | **done** (lead, 2026-12-18): table in [`WAV600_GEN6B_STUDY.md` §10](../reference/WAV600_GEN6B_STUDY.md#10-what-nexeliawrt-changed-in-the-driver-t42-2026-12-18), patch 0005, one risk to check on the first Wi-Fi start |
| T45 | K1/K2/K4/N3: the 6.12 kernel's first steps on an emulated processor, from U-Boot's jump; the CPU state U-Boot leaves; DMA coherence and Tenda's command line | 6.12 / CI | M | **done** (lead, 2026-12-18): [`KERNEL_START_EMULATION.md`](../reference/KERNEL_START_EMULATION.md), `tools/emu_kernel_start.py`, a Research CI step. Reaches `calibrate_delay`; going further needs interrupts (QEMU board model) |
| T46 | N7: the Ethernet switch at work on Tenda's system, read-only | device | S | **done** (2026-12-18, agent with network access, PR #36): [results](NO_UART_RESULTS_2026-12-18.md) |
| T47 | Test 7: identification registers of the chip, read-only, for the emulator (`--ids`); S2: the console line by line | device / 6.12 | S | **script ready, S2 done** (2026-12-18): `tools/hwtest/soc_ids.sh`, [test 7](NO_UART_TESTS.md#test-7-identification-registers), [console table](../guides/UART_RAM_BOOT.md#the-console-line-by-line). Test 7 run on 2026-12-18 (15 reads, PR #36); the 21-read version (pins, gates) is still to run 🔌 |
| T48 | K5/S4: debug RAM test image (names, hang detectors, serial SysRq, ramoops); K7: kernel version guard | 6.12 / CI | M | **done off-board** (lead, 2026-12-18): `research/kernel-6.12/debug/`, CI step, [how to use it](../guides/UART_RAM_BOOT.md#if-it-does-not-reach-a-shell-learn-the-most-from-each-try). Not proven: that the RAM survives U-Boot's start after a restart (first try 🔌) |
| T49 | K3 clock gates, N1 pins of the right switch, N6 PHY firmware | 6.12 | M | **done off-board** (lead, 2026-12-18): [table](../reference/KERNEL_START_EMULATION.md#clock-gates-k3-the-right-switchs-pins-n1-the-phy-firmware-n6), patch `soc/996` (console clock never switched off), emulator checks the gates. N1 waits for test 7's pin values 🔌 |
| T50 | S1: variant RAM test images, one device tree change each (N2, LAN1 `phy-mode`, timer 118) | 6.12 / CI | S | **done off-board** (lead, 2026-12-18): `research/kernel-6.12/variants/`, CI step, [symptom table](../guides/UART_RAM_BOOT.md#if-it-does-not-reach-a-shell-learn-the-most-from-each-try) |
| T51 | S6: the bench sheet in French for the first RAM start | docs | S | **done** (lead, 2026-12-18): [`FICHE_SEANCE_SERIE.md`](FICHE_SEANCE_SERIE.md); `tests/test_bench_sheet.py` keeps its commands equal to the emulated ones |
| T52 | Temperature sensor channel; N5 addresses the Mac always finds | 6.12 | S | **done off-board** (lead, 2026-12-18): channel 0 as Tenda's `ltq_grx500_get_temp` ([why](NO_UART_RESULTS_2026-12-18.md#what-the-lead-did-with-these-results-2026-12-18)); rescue `net.sh`; RAM and main images by the hotplug script `30-i29-addresses` (2026-12-19; a netifd alias had broken plan B, see `HANDOFF_2026-12-18.md`) |
| T54 | K6: a second kernel ready to try from RAM (FRITZ!Box 6.18 port) | 6.12 / CI | M | **done off-board** (lead, 2026-12-19): `research/kernel-6.12/k6/`, CI step, [`K6_SECOND_KERNEL.md`](K6_SECOND_KERNEL.md) |
| T53 | LEDs and health alert on 6.12 as on main (rules, "find me", night, checks, webhook) | 6.12 | S | **done off-board** (lead, 2026-12-18): [L1](FEATURES_6.12_PLAN.md#l1-the-leds-as-on-main-done-2026-12-18-leds-checked-on-the-board-hwf-18), `tests/test_health612.py` |

## Detailed briefs from completed tasks

### T43 — The simulated Wi-Fi chip in CI

**Goal:** make the runs of [`WIFI_DRIVERS_VM_2026-12-18.md`](WIFI_DRIVERS_VM_2026-12-18.md) a job of the Research workflow, after the image build: QEMU 8.2 with
`research/kernel-6.12/iwlwav/vm/wave600b.c`, the Malta test kernel, both drivers, the root of the RAM image, the scenario of the README (§ "The virtual machine, by hand").
**Deliver:** the job and its script; it fails on any `BAD` in `wave.log`, any kernel warning, or fewer than 4 networks joined, for each driver. No vendor file:
dummy firmware with the right names; `PSD.bin` and `ProgModel` are not needed if the job skips the antenna tables (say how).

### T42 — Corrections of `wave600_wifi` elsewhere (done 2026-12-18)

**Goal:** profit from the tests of others. List what [NexeliaWRT](https://github.com/nexelia/NexeliaWRT/tree/experimental/ax50-linux-7.3) changed in `wave600_wifi` since the commit we use: what, why, and whether it applies to `gen6b`. **Deliver** a table in `docs/reference/WAV600_GEN6B_STUDY.md`, and as patches those that apply, with the mock tests of `wave600-gen6b/mock` still green.


Their details, kept for the record; the outcome is in the table of §3.

### T25 — Calibration file through the real parsers
- **Done:** [`tools/wav600_cal_check/check.py`](../../tools/wav600_cal_check/check.py) compiles on a PC the parser of `wave600_wifi` (the 6.12 driver the i29 would run) and the one of MaxLinear's driver, and compares
  what they keep. 11 synthetic cases pass. The factory fallback `cal_wlan0.bin.bk` is accepted by both, with the same values.
- **Left:** on the Mac that holds the dumps, `python3 tools/wav600_cal_check/check.py <mtd4 dump or cal_wlan0.bin>` and paste its output here or in a PR. The output holds no MAC, serial or calibration value; the file
  itself never enters Git. Expected: `RESULT: PASS`, 5 GHz with antennas 1,3 and 2.4 GHz with antennas 0,2.


### T28 — `i29prod` on Linux 6.12
- **Why:** the daemon reads `/proc/net/mtlk`, `/proc/ppa`, `/dev/switch_api` and the stock thermal sensors ([`FEATURE_PORT_INVENTORY.md`](FEATURE_PORT_INVENTORY.md), `i29prod` table). None of them exists on 6.12.
- **Do:** detect the platform at start-up as `rpcd/i29pro` does in PR #22, and read instead: nl80211 for radios and stations, `/sys/class/net/lan0|lan1` (DSA) and `ethtool -S` counters for ports, `hwmon` (`grx500`, `wave600`) for temperatures, nftables flow offload state for the offload counters (report "unknown" where 6.12 has no counter). Keep the JSON fields `/pro/` reads, including `ports[].flaps` of PR #19. The stock code path must not change.
- **Scope:** `src/i29prod/`, `src/i29prod/test_stubs/`, `tests/`. **DoD:** C unit tests under ASan/UBSan with fixtures for both platforms; MIPS build green in CI.

### T29 — Band steering on 6.12
- **Why:** the stock `steerd` / `td_band_steer` do not exist on 6.12; `setBandSteering` and the Config Guard save their settings.
- **Do:** a short decision record in `docs/` comparing `usteer` and `DAWN` on: OpenWrt 25.12 package, size in the image (the guard layout has a 9 MiB first-install limit, see PR #21), what the WAV600 driver must support (802.11v BSS transition, neighbour reports, nl80211 events), and how `/pro/` settings map to it. Then add the chosen package to `research/kernel-6.12/xrx500-tenda_i29.mk` and the `owrt` branch of `setBandSteering`.
- **Scope:** `docs/`, `research/kernel-6.12/`, the one method in `rpcd/i29pro`. **DoD:** `tests/integration/rpcd_port612_it.sh` extended; stock answers unchanged.

### T30 — Config Guard methods on 6.12
- **Why:** 14 methods share `do_config_guard`, which saves and restores `vlan`, `steerd`, `td_band_steer` and resets `ebtables`; several write stock sections (`radio0`/`radio2`, `vlan`).
- **Do:** port `do_config_guard` once (nftables instead of `ebtables`, the 25.12 `wireless` sections `radio0_0`... through `i29-wifi-compat` of PR #22, the T29 steering config), then check each of the 14 methods. Stock path unchanged.
- **Scope:** `rpcd/i29pro` (hot file: one helper and the 14 methods only), `tests/integration/`. **DoD:** golden stock answers unchanged (PR #22 method), the fake 25.12 extended, `run_in_docker.sh --with-guard`.

### T31 — IPv6 gap of the SSH and web rules (stock image)
- **Why:** PR #23 limits SSH and the web UI to `br-lan` with `iptables`, but `dropbear` also listens on IPv6 and the stock kernel has no `ip6_tables.ko` ([module list](../raw/2026-12-14/inventory_03_modules.txt)).
- **Do:** compare and pick one, in the PR: bind `dropbear` and `uhttpd` to IPv4 only or to `br-lan` addresses only (check what the stock `dropbear` and `uhttpd` accept); turn IPv6 off on interfaces other than `br-lan` with `sysctl`; or build `ip6_tables`/`ip6table_filter` for 4.9.206 with the `src/kmod/i29_hello` recipe (count the flash cost). Then put it in `tools/harden_pro.sh`, keeping the `# BEGIN/END i29-pro-ratelimit` block identical in `tools/build_pro_firmware.py`.
- **Scope:** `tools/harden_pro.sh`, `tools/build_pro_firmware.py` if needed, tests. **DoD:** `shellcheck`, `tests/test_firmware_build.py`, `tests/vm/router_vm_test.py` (QEMU), and a step for the bench session that checks it on the i29.

### T32 — The i29's own `gen6b` Wi-Fi firmware in the 6.12 image
- **Why:** the CI image carries the AX50's gen6 firmware; the i29 needs `ap_ram_gen6b_wrx_600b_real_phy.bin` and the other `*_gen6b*` files ([`WAV600_GEN6B_STUDY.md`](../reference/WAV600_GEN6B_STUDY.md)). They are vendor files: **never in Git, never in a CI artifact**.
- **Do:** a script run on the maintainer's PC that takes the factory image or rootfs the maintainer already has, extracts the needed files, checks their names and SHA-256 against a list in Git (names and hashes only), and places them where `port/apply.sh` (PR #21) picks them up for a local build. Add a check that refuses to build if they are missing, and a guard against committing them.
- **Scope:** `research/kernel-6.12/`, `tools/`, `.gitignore`. **DoD:** tested on a synthetic SquashFS with dummy files of the same names; no vendor byte in the PR.

### T37 — Second reading of the device tree

**Goal:** find the wrong number before the board does. Someone who did not write [`grx500_tenda_i29.dts`](../../research/kernel-6.12/grx500_tenda_i29.dts) compares it, node by node, with Tenda's ([`dumps/2026-12-14/i29.dtb`](../../dumps/README.md), decompile it with `dtc`) and with `grx500.dtsi` and the AX50 file of the port
(`mordesku/openwrt-tp-link-ax50`, commit in [`research-kernel-xrx500.yml`](../../.github/workflows/research-kernel-xrx500.yml)). For each of: serial port, timers, interrupt controller, the 8 and 7 interrupt offsets, SPI and its chip select, GPIO banks, resets, the two PCIe links, switch ports and PHY addresses, reserved memory: the value here, the value at
Tenda, same or not, why. **Deliver** a table in `docs/history/DTS_REVIEW.md`, and nothing changed in the `.dts`: propose. Say what you could not decide. No router, no simulation counts as proof.

### T38 — Tenda's Wi-Fi when it works 🔌 read-only

**Goal:** a reference for the day our driver does not start. On Tenda's system, only reading: `dmesg` from a start (Wi-Fi part), `lspci -vvxxx` if present or `/sys/bus/pci/devices/*/config` (as root, `hexdump -C`), `/proc/interrupts` twice a minute apart, `/proc/iomem`, module parameters under `/sys/module/mtlk*/parameters`, what `/proc/net/mtlk*` and debugfs show
about firmware version, HIM messages and calibration, the clocks and GPIO state of the two PCIe resets (debugfs). No register write, no `mem -s`, no Wi-Fi restart. **Deliver** a report and masked fixtures under `tests/fixtures/stock-wifi-<date>/`. MAC addresses, names and keys masked; the raw files stay on the Mac.

### T39 — Plan B for the Wi-Fi

**Goal:** know the price of the other road before we need it. MaxLinear publishes the sources of its driver for this chip family (`iwlwav-dev`), used to write our `gen6b` patch ([study](../reference/WAV600_GEN6B_STUDY.md)). Study, without writing code: which kernel and which `mac80211` it expects, its licence file by file, what it needs outside itself (the PPA and the switch
interfaces of the vendor kernel, `hostapd` changes), whether it can run without them, and whether others have ported it. **Deliver** `docs/history/WIFI_PLAN_B.md`: feasible or not, a list of the work with sizes, and the first small experiment that would prove it. Public sources only.

### T40 — Our port against the one that runs on a GRX350

**Goal:** find what a working port does and ours does not, before the first start. Compare [`grische/linux`, branch `intel-mips-xrx500-v6.18`](https://github.com/grische/linux/tree/intel-mips-xrx500-v6.18) (device trees `xrx500.dtsi` and `seale_avm_fritz7560.dts`, `arch/mips/intel-mips`, PCIe, `mips-gic`, watchdog, Ethernet) with the port we use
(commit in [`research-kernel-xrx500.yml`](../../.github/workflows/research-kernel-xrx500.yml)) and [`DTS_REVIEW.md`](DTS_REVIEW.md). Look first at its fixes about start-up: processors started through the firmware mailbox, interrupts owned by the firmware, memory seen without cache, EVA. For each: do we have the fault, yes, no, or cannot say.
**Deliver** `docs/history/PORT_COMPARISON_6.18.md` with the list, the worst first. Propose changes, make none.

### T41 — MaxLinear's driver against our kernel

**Goal:** turn the sizes of [`WIFI_PLAN_B.md`](WIFI_PLAN_B.md) into facts: work item 1. Build `maxlinear/iwlwav-dev` for MIPS and our 6.12 kernel, without DirectConnect; fix what the compiler reports with small patches; give the size of the four modules. **Deliver** the patches and a build script in `research/kernel-6.12/iwlwav/`. Not the driver itself, and **no firmware**: do not download `wave_fw_bin`.

### T33 — `tests/test_ram_trial.py` on macOS
- **Why:** PR #17 saw one failure on the maintainer's Mac, with or without its change. It passes on Linux and in CI.
- **Do:** reproduce on macOS (BSD `sed`/`stat`/`mktemp` differences are likely), fix the test or the script if the script is wrong, or document why it is Linux-only. `tools/ram_trial.sh` itself runs on the router's BusyBox: do not change its behaviour there.
- **Scope:** `tests/test_ram_trial.py`, `tools/ram_trial.sh` only if needed. **DoD:** passes on Linux and macOS; output pasted in the PR.

---

