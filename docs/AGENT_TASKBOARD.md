# Agent Task Board — Parallel Work Without Disturbing the Lead Agent

This board lets external agents (and humans) pick up self-contained tasks on this repository **in parallel** with the lead agent, without colliding with its work. Read [`AGENTS.md`](../AGENTS.md) and [`VERIFIED_FACTS.md`](../VERIFIED_FACTS.md) first: their hardware invariants always win over anything here.

## Ultimate project objective

The final deliverable is a flashable `.bin` that replaces the i29's complete OS with a recent Linux `6.x` release while preserving the functionality already present on Git `main`, including Wi-Fi multi-SSID and Intel PPA hardware acceleration. The audit, maintenance, and dump-analysis tasks on this board are intermediate work; full feature parity, a proven recovery path, and hardware validation are part of accepting the replacement image. See [`ROADMAP.md`](ROADMAP.md) for the migration gates.

- **Lead agent** owns integration: `main`, the audit branch `fix/audit-p0` ([PR #2](https://github.com/morgeek/tenda-i29-OpenWRT/pull/2)), CI workflow changes, `VERIFIED_FACTS.md`, and the status column of this board.
- **External agents** work only on their own `agent/*` branches and hand work back through draft PRs.

---

## Start here (lead, 2026-12-21)

**Direction:** Linux 4.9 is legacy; the objective is [`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md), its results in [`STABILITY_STATUS.md`](STABILITY_STATUS.md). New tasks serve its release gate.

**Current state:** the i29 **runs Linux `6.12.112` installed behind the boot guard** since 2026-12-20, with Wi-Fi 6 on both bands and a 7 h 50 overnight soak at 83 °C ([`HW_FINDINGS_2026-12-20.md`](HW_FINDINGS_2026-12-20.md) §20-22). The guard's fallback to the rescue system and `i29-flash` restored a broken main system for real. First Flash Gate: **`10/13`** (open: 6, 12, 13; the installation itself was made at 9/13, see [`FIRST_FLASH_6.12.md`](FIRST_FLASH_6.12.md)). PRs #57 to #64 are merged.

- **Open on the board:** Wi-Fi firmware asserts (`APP_FATAL core=0 line=244`, recovered in about 4 s); broadcast and multicast not delivered to Wi-Fi clients in `dc_mode0` (ARP, mDNS, printing); `LAN1` TCP throughput (`44.7` vs `88.1 Mbps` on `4.9.206`).
- **Fixed by the audit of 2026-12-21, waiting for the next image:** `reboot` hang (the watchdog was stopped before the reset, `soc/grx500_wdt.c`), `beacon_prot` off by default for the 6.12 driver (`wifi-scripts/i29.uc`; it was set by hand on the router), `/pro/` firmware flash (6.12 guard board only, image checked by `sysupgrade -T`, same SHA-256 flashed) and port-forward delete (redirects only).
- **Agents without the router:** the `dc_mode0` group traffic (`wave600_dma_start_xmit()` sub-interface `0x00ff` vs `0x1FF`), tests for the 16 rpcd methods added on 2026-12-19/20 (none has a behaviour test). Nobody touches the router or pushes to `main` / `fix/audit-p0`.

The notes of 2026-12-16 are in [`HANDOFF_2026-12-16.md`](history/HANDOFF_2026-12-16.md). Its facts (§3) hold; its tasks T28, T29, T30 and T32 are done.

## 1. Rules of Engagement (mandatory)

1. **Never** commit or push to `main` or `fix/audit-p0` (such commits bypass review; two of the three made on 2026-12-14 broke CI), never force-push a branch you did not create, never merge or close someone else's PR, never edit repository settings, secrets or releases.
2. **Work in your own clone or `git worktree`**, never in the lead agent's working directory. On the maintainer's machine, a worktree is prepared for the open agent task (T22) under `../i29-agents/T<NN>-<slug>/` (sibling of the main checkout), each on its local branch `agent/T<NN>-<slug>` based on `fix/audit-p0`: `cd` into **your task's** worktree and stay there. Run `git pull --rebase origin fix/audit-p0` (or `main` after PR #2 is merged) before starting. Never run `git checkout`/`switch` to another branch inside a worktree, and never touch `../tenda-i29-OpenWRT/` (lead checkout) or another task's worktree.
3. **Base branch:** `fix/audit-p0` while PR #2 is open; `main` once PR #2 is merged. Rebase on the base branch before marking your PR ready (no merge commits from the base).
4. **Claiming a task = pushing a branch** named `agent/T<NN>-<short-slug>` and opening a **draft PR** titled `[T<NN>] <task title>` against the base branch. Check first that nobody claimed it:
   ```sh
   git ls-remote --heads origin 'agent/T<NN>-*'
   ```
   The first pushed branch wins; if you lose the race, pick another task. Abandoning a task = close your draft PR with a short note.
5. **Do not edit this board to claim or report progress** (it would conflict across agents). Status lives in your PR; the lead agent updates the table. Propose new tasks in your PR description instead.
6. **Stay inside the task's file scope.** If you must touch another file, say why in the PR. Keep diffs minimal: no reformatting, no renames, no drive-by refactors.
7. **Confirm the problem before fixing it.** Several tasks come from a static review. If you cannot reproduce or confirm the issue, write your findings in the PR and close it; a well-argued "not a bug" is a valid outcome.
8. **No hardware assumed.** Tasks marked 🔌 need the physical router; do not claim them without device access. Never flash, never touch `uboot`/`calibration` MTDs.
9. **Hard technical constraints** (from `AGENTS.md`, enforced by CI):
   - MIPS32 big-endian, `musl` soft-float, **zero MIPS16** (`-EB -march=mips32 -mno-mips16 -msoft-float`).
   - Stock `4.9.206` kernel untouched; no `.bin` / `.cfg` / MTD dumps / keys in Git (only exception: the existing `dumps/`, maintainer decision, see its README).
   - `i29acme` links against the router's `/rom` `libcurl` 7.66 and `libmbedcrypto`/`libmbedx509` **2.16.x** (2.16.4 per the stock `opkg`; the CI headers are 2.16.3): do **not** call any curl/mbedtls function that is not already used (see the link stubs in `.github/workflows/build-acme.yml`); the binary is built with BIND_NOW and would fail to start on the device.
   - LF line endings everywhere (`.gitattributes`); POSIX `sh` for on-device scripts (BusyBox `ash`); Lua 5.1 for the rpcd plugin.
   - Every new i18n key must exist in **EN/FR/DE/ES** (CI parity check).
10. Use Conventional Commits (`fix(acme): ...`, `test(i29prod): ...`). One task per PR; several small commits are fine.
11. **Bound every test run and clean up after it.** Wrap long commands in `timeout` (C unit tests: `timeout 120`), name your containers (`docker run --rm --name agent-T<NN>-…`) and stop them before you end your session: a killed `docker run` client leaves the container running. **Never commit without the test results** of the Definition of Done; if a test hangs, say so in the PR instead of committing blind.

### Hot files (high conflict risk)

| File | Guidance |
|---|---|
| `luci-app-i29-pro/usr/libexec/rpcd/i29pro` | ~4.9k lines, touched by many tasks: keep edits inside one method/helper, rebase often. |
| `luci-app-i29-pro/www/pro/app.js`, `i18n.js` | Add keys to all 4 languages; never reorder existing keys. |
| `tools/harden_pro.sh`, `tools/build_pro_firmware.py` | The managed `# BEGIN/END i29-pro-ratelimit` firewall block must stay identical in both. |
| `.github/workflows/*` | **Lead agent only.** Propose CI changes in your PR description. |
| `VERIFIED_FACTS.md` | **Lead agent only** (requires live hardware measurements). |

---

## 2. Definition of Done (every PR)

Run what applies to the files you touched and paste the result lines in the PR:

| Area | Command (from repo root, Linux or container) |
|---|---|
| rpcd Lua plugin | `luac5.1 -p luci-app-i29-pro/usr/libexec/rpcd/i29pro && lua5.1 tests/test_rpcd.lua` and `luacheck --globals arg --ignore 211 212 213 542 --std lua51 --no-max-line-length --no-unused-args --no-redefined luci-app-i29-pro/usr/libexec/rpcd/i29pro` |
| rpcd / installer behaviour | `sh tests/integration/run_in_docker.sh` (add `--with-guard` if you touched Config Guard) |
| `i29prod` C | `cc -Wall -Wextra -Werror -Wno-unused-function -O1 -g -fsanitize=address,undefined -DI29PROD_UNIT_TEST -Isrc/i29prod/test_stubs src/i29prod/test_i29prod.c -o /tmp/t && /tmp/t` |
| `i29acme` C | `cc -std=gnu99 -Wall -Wextra -Werror -Wno-unused-function -O1 -g -fsanitize=address,undefined -DI29ACME_UNIT_TEST src/acme/test_i29acme.c -o /tmp/a && /tmp/a` |
| MIPS cross-build | Triggered by CI on push (`Build i29prod`, `Build ACME Client`, `Build the web stack`): must stay green, `e_flags=0x70001005`, unchanged `DT_NEEDED`. |
| Shell scripts | `sh -n <file>` and `shellcheck -S warning -e SC1091,SC2034,SC2086,SC2154,SC3043 <file>` |
| Web UI | `node --check luci-app-i29-pro/www/pro/app.js` + the `e2e-demo` CI job (Playwright, `tests/e2e_demo.mjs`, `tests/sw_cache.mjs`) |
| Firmware tooling | `python3 tests/test_firmware_build.py` (needs `squashfs-tools`, `openssl`) |
| Anything deployed on the router (scripts, packages, rpcd, i29prod) | `python3 tests/vm/router_vm_test.py --i29prod <mips i29prod>` — OpenWrt 19.07.1 malta-be under QEMU (CI job `router-vm`) |

> **Sanitizer hang (GCC ≤ 12):** on kernels with `vm.mmap_rnd_bits=32` (WSL2 / Docker Desktop 6.x, recent distros), the ASan runtime of GCC 12 (Debian bookworm) intermittently spins forever at startup at 100 % CPU — not a test failure. Run the C tests with GCC ≥ 13 (`ubuntu:24.04`, `gcc:14`, the CI runner) or disable ASLR for the run: `setarch "$(uname -m)" -R /tmp/t`. Always wrap them in `timeout 120`.

Also: new behaviour comes with a test (unit or integration), and the PR states clearly what was **not** verified (e.g. "not run on hardware").

---

## 3. Open tasks

Legend — **Size:** S (< 1 h), M (half day), L (day+). 🔌 = needs the physical router. Status is maintained by the lead agent. State: 2026-12-21.

| ID | Title | Area | Size | Status |
|---|---|---|---|---|
| T15 | Hardware validation of PR #2: install in flash, reboot, checks ([runbook](history/HARDWARE_SESSION_T15.md)) | device | M | **no longer possible on this i29**: it runs Linux 6.12 since 2026-12-20. Needs another i29 on Tenda's system, or the maintainer's decision for PR #2 |
| T55 | Broadcast and multicast to Wi-Fi clients in `dc_mode0` (ARP, mDNS, printing): the group sub-interface of `wave600_dma_start_xmit()` (`0x00ff` vs `0x1FF`) | 6.12 driver | M | **open** ([HW_FINDINGS §22](HW_FINDINGS_2026-12-20.md)); the live try of `dc_mcast_sid` needs the router 🔌 |
| T56 | Behaviour tests for the 16 `/pro/` methods added on 2026-12-19/20 (`factoryReset`, `setDhcpPool`, `setSnmpConfig`, `setQosConfig`, …) in `tests/test_rpcd.lua` | tests | M | **open**; `checkFirmwareImage`, `applyFirmwareUpgrade` and `managePortForward` delete are covered (2026-12-21) |
| T57 | Several networks per radio and hardware offload (PAE, `flow_offloading_hw`) checked on the installed 6.12 system | device | S | **open**, 🔌 |
| T58 | New screenshots of `/pro/` with the pages of 2026-12-19/20 (demo mode, synthetic data) | docs | S | **open** |
| T16 | Refresh `VERIFIED_FACTS.md` for the 6.12 system now on the i29 | docs | S | lead only, **open** (the `J1` pinout was refreshed on 2026-12-21) |
| T25 | Run `tools/wav600_cal_check` on the i29's own calibration file | research | S (5 min) | **done** (2026-12-17): `RESULT: PASS`, both drivers keep the same values ([report](history/RAM_TESTS_2026-12-17.md#a-on-the-mac)) |
| T28 | `i29prod` on Linux 6.12 | i29prod | L | **done** (lead, 2026-12-17): `i29prod` 2.8.0, in the 6.12 image. Tested on an OpenWrt 25.12 user space, not on the i29 |
| T29 | Band steering on 6.12 | 6.12 / rpcd | M | **done** (lead, 2026-12-17): `usteer` with a fix, [`STEERING_6.12.md`](STEERING_6.12.md). Simulated radios only, not the i29 |
| T30 | The 14 Config Guard methods on 6.12 | rpcd | L | **done** (lead, 2026-12-17), see [`FEATURE_PORT_INVENTORY.md`](history/FEATURE_PORT_INVENTORY.md#settings-behind-the-config-guard-t30-2026-12-17). Not on the i29 |
| T31 | IPv6 gap of the SSH and web rules on the stock image | security | M | **done** 2026-12-17 and checked on the i29, merged (PR #29). Measured on the i29 on 2026-12-17: only SSH answers over IPv6, `uhttpd` does not ([report](history/RAM_TESTS_2026-12-17.md#b-t31-ipv6)) |
| T32 | Local step that puts the i29's own `gen6b` Wi-Fi firmware into the 6.12 image | 6.12 build | M | **done** (lead, 2026-12-17): `tools/i29_wifi_fw.py`. Not run on the i29 |
| T33 | `tests/test_ram_trial.py` fails once on macOS | tests | S | **done** (2026-12-17): padding of BSD `wc`, 12 of 12 on macOS ([report](history/RAM_TESTS_2026-12-17.md#a-on-the-mac)) |
| T37 | Second reading of `grx500_tenda_i29.dts` against Tenda's device tree | 6.12 | M | **done 2026-12-17** by the lead: [`DTS_REVIEW.md`](history/DTS_REVIEW.md). Two faults found on the flash controller, fixed |
| T38 | What Tenda's Wi-Fi driver and PCIe look like when they work | 6.12 / device | S | **done** 2026-12-17 by the agent at the router, merged (PR #31) |
| T39 | Plan B for the Wi-Fi: the manufacturer's published driver on 6.12 | 6.12 | M | **done 2026-12-17** by the lead: [`WIFI_PLAN_B.md`](WIFI_PLAN_B.md). Feasible; a current version exists |
| T40 | Compare our port with the Linux 6.18 one that runs on a real GRX350 | 6.12 | M | **done 2026-12-17** by the lead: [`PORT_COMPARISON_6.18.md`](history/PORT_COMPARISON_6.18.md). Three faults fixed |
| T41 | Build MaxLinear's 2025 driver against our 6.12 kernel | 6.12 | M | **done 2026-12-18** by the lead: builds, CI makes its modules, runs on a simulated chip with both drivers ([results](history/WIFI_DRIVERS_VM_2026-12-18.md)) |
| T43 | The simulated Wi-Fi chip in CI: both drivers, whole system, same scenario | 6.12 / CI | M | **done** (lead, 2026-12-18): scripts in `research/kernel-6.12/iwlwav/vm/`, both drivers pass with synthetic files, green in CI on `d7c9bd1`, now a blocking step of the Research CI; the chip also checks the start sequence (W1): [below](#t43--the-simulated-wi-fi-chip-in-ci) |
| T44 | CPU frequency on 6.12 (plan C0): driver, profiles, thermal limit | 6.12 | M | **done off-board** (lead, 2026-12-18): [C0](FEATURES_6.12_PLAN.md#c0-cpu-frequency-scaling-keep-it-on-612). Proof on the i29: bench §5.3 (read-only), then from RAM 🔌 |
| T42 | Corrections of `wave600_wifi` made by NexeliaWRT | 6.12 | S | **done** (lead, 2026-12-18): table in [`WAV600_GEN6B_STUDY.md` §10](WAV600_GEN6B_STUDY.md#10-what-nexeliawrt-changed-in-the-driver-t42-2026-12-18), patch 0005, one risk to check on the first Wi-Fi start |
| T45 | K1/K2/K4/N3: the 6.12 kernel's first steps on an emulated processor, from U-Boot's jump; the CPU state U-Boot leaves; DMA coherence and Tenda's command line | 6.12 / CI | M | **done** (lead, 2026-12-18): [`KERNEL_START_EMULATION.md`](KERNEL_START_EMULATION.md), `tools/emu_kernel_start.py`, a Research CI step. Reaches `calibrate_delay`; going further needs interrupts (QEMU board model) |
| T46 | N7: the Ethernet switch at work on Tenda's system, read-only | device | S | **done** (2026-12-18, agent with network access, PR #36): [results](history/NO_UART_RESULTS_2026-12-18.md) |
| T47 | Test 7: identification registers of the chip, read-only, for the emulator (`--ids`); S2: the console line by line | device / 6.12 | S | **script ready, S2 done** (2026-12-18): `tools/hwtest/soc_ids.sh`, [test 7](NO_UART_TESTS.md#test-7-identification-registers), [console table](UART_RAM_BOOT.md#the-console-line-by-line). Test 7 run on 2026-12-18 (15 reads, PR #36); the 21-read version (pins, gates) is still to run 🔌 |
| T48 | K5/S4: debug RAM test image (names, hang detectors, serial SysRq, ramoops); K7: kernel version guard | 6.12 / CI | M | **done off-board** (lead, 2026-12-18): `research/kernel-6.12/debug/`, CI step, [how to use it](UART_RAM_BOOT.md#if-it-does-not-reach-a-shell-learn-the-most-from-each-try). Not proven: that the RAM survives U-Boot's start after a restart (first try 🔌) |
| T49 | K3 clock gates, N1 pins of the right switch, N6 PHY firmware | 6.12 | M | **done off-board** (lead, 2026-12-18): [table](KERNEL_START_EMULATION.md#clock-gates-k3-the-right-switchs-pins-n1-the-phy-firmware-n6), patch `soc/996` (console clock never switched off), emulator checks the gates. N1 waits for test 7's pin values 🔌 |
| T50 | S1: variant RAM test images, one device tree change each (N2, LAN1 `phy-mode`, timer 118) | 6.12 / CI | S | **done off-board** (lead, 2026-12-18): `research/kernel-6.12/variants/`, CI step, [symptom table](UART_RAM_BOOT.md#if-it-does-not-reach-a-shell-learn-the-most-from-each-try) |
| T51 | S6: the bench sheet in French for the first RAM start | docs | S | **done** (lead, 2026-12-18): [`FICHE_SEANCE_SERIE.md`](FICHE_SEANCE_SERIE.md); `tests/test_bench_sheet.py` keeps its commands equal to the emulated ones |
| T52 | Temperature sensor channel; N5 addresses the Mac always finds | 6.12 | S | **done off-board** (lead, 2026-12-18): channel 0 as Tenda's `ltq_grx500_get_temp` ([why](history/NO_UART_RESULTS_2026-12-18.md#what-the-lead-did-with-these-results-2026-12-18)); rescue `net.sh`; RAM and main images by the hotplug script `30-i29-addresses` (2026-12-19; a netifd alias had broken plan B, see `HANDOFF_2026-12-18.md`) |
| T54 | K6: a second kernel ready to try from RAM (FRITZ!Box 6.18 port) | 6.12 / CI | M | **done off-board** (lead, 2026-12-19): `research/kernel-6.12/k6/`, CI step, [`K6_SECOND_KERNEL.md`](K6_SECOND_KERNEL.md) |
| T53 | LEDs and health alert on 6.12 as on main (rules, "find me", night, checks, webhook) | 6.12 | S | **done off-board** (lead, 2026-12-18): [L1](FEATURES_6.12_PLAN.md#l1-the-leds-as-on-main-done-2026-12-18-leds-checked-on-the-board-hwf-18), `tests/test_health612.py` |

Programme items (releases, turnkey image, router mode, kernel) are **lead-owned** milestones in [`ROADMAP.md`](ROADMAP.md); do not start them without a lead-approved design in a PR.

### Closed

| ID | Outcome |
|---|---|
| T01–T06, T08, T09, T11–T13, T17–T20 | Done and merged (`26bc530`, `46766cd`, lead fixes `fd8ba06`, `1559396`). Left undecided in T17: the hotplug `move` event, which needs the device ([`FIRMWARE_DISTRIBUTION_SPEC.md`](FIRMWARE_DISTRIBUTION_SPEC.md) T4). |
| T10 | Done (`a66288e`): every Prometheus label is escaped. Reviewed; unit tests and the MIPS CI build pass. |
| T14 | Done (`b4f1a32`, then package, demo and tests by the lead): fleet peers are identified by their pinned public key. See [`FLEET_TLS_PINNING_DESIGN.md`](FLEET_TLS_PINNING_DESIGN.md). Hardware check in T15. |
| T22 | Done (2026-12-16): manifest, decoding, restore matrix, then two identical reads of every partition and an `/overlay` backup ([`READONLY_TESTS_2026-12-16.md`](history/READONLY_TESTS_2026-12-16.md), test 3). The device tree check on a booted 6.12 belongs to M7. |
| T24 | **Closed without change** (maintainer, 2026-12-16): `i29acme` makes a new key at each renewal, so a fleet pin must be entered again about every two months. There is one i29 and no domain set, so nothing is affected today. If a fleet appears: reuse `/etc/uhttpd.key` when it is a P-256 key matching the installed certificate (`generate_domain_key_and_csr`), with a way to force a new key. |
| T26 | **Closed without a join test** (2026-12-16): the stock driver drops client frames sent to `wlan0`/`wlan2` ([report §8](history/LIVE_READONLY_2026-12-16.md#8-open-base-interfaces-passive-scan-1330)). |
| T27 | Done (2026-12-16): 802.11r stays off (the stock script uses a public key between access points), 802.11k can be enabled if wanted ([report §9](history/LIVE_READONLY_2026-12-16.md#9-80211r-and-80211k-task-t27)). `/pro/` shows the real state. |
| T23 | Done (`7fbc3cb`, run on 2026-12-15): on the factory rootfs under QEMU, `uclient-fetch` refuses an unknown CA and accepts it once added to the shipped bundle, so the whole bundle is parsed. The `d445be6` patch is not needed. |
| T07 | **Closed, not feasible with the stock modules** (2026-12-15). The device inventory ([`raw/2026-12-14/inventory_03_modules.txt`](raw/2026-12-14/inventory_03_modules.txt)) lists `xt_limit.ko` but neither `xt_hashlimit.ko` nor `xt_recent.ko`. The global SSH limit stays. |
| T21 | Done (PR #3): [`UBOOT_RECOVERY_G2.md`](UBOOT_RECOVERY_G2.md), verdict *plausible*. The live handshake is a maintainer action, tracked in roadmap M7 (gate G2). |

---

## 4. Task details

### T15 — Hardware validation 🔌 (human)
**No longer possible on this i29** (it runs Linux 6.12 since 2026-12-20). Kept for an i29 still on Tenda's system.
**Follow [`HARDWARE_SESSION_T15.md`](history/HARDWARE_SESSION_T15.md)**: it orders the items below and says when to stop. The lists stay here to be ticked from its report.

Everything below is CI-green but has **never been installed on the router**. Run `sh /tmp/pro/tools/verify_on_device.sh`, paste its report in PR #2, then go through:

**RAM trial of 2026-12-16** ([report](history/RAM_TRIAL_2026-12-16.md)): in RAM only, it covered the `/overlay` backup with its SHA-256, the `i29acme 1.1.2` and `ubus_rpc_session` report lines, `uclient-fetch` with the new `ca-bundle`, and in part the web stack, `startIperf3`, `busybox` and failsafe items (failsafe files listed only). The boxes stay unticked until the real install; everything else below is untested.

**Before anything is installed (read-only, no flash write)**
- [ ] `deploy_pro_stack.sh … --check` passes on the router (2026-12-16 with `overlay_guard.sh` at 140 %: base 821 KiB needed, 1,124 KiB free; install **without** `--with-optional`, see [`OVERLAY_SPACE_2026-12-16.md`](history/OVERLAY_SPACE_2026-12-16.md))
- [ ] `cat /lib/preinit/*failsafe* /etc/rc.button/failsafe; type system; ls -l $(which system firstboot)`: tells whether failsafe gives any access without a serial cable, and what the reset press really does (answered 2026-12-16: < 3 s LED toggle, 8 s factory reset, failsafe hook disabled; [ANTIBRICK_READONLY](ANTIBRICK_READONLY_2026-12-16.md))
- [ ] `/overlay` backup copied to the PC and its SHA-256 computed there ([procedure](PRO_STACK_AND_DEPLOYMENT.md#upgrading-a-router-that-already-runs-i29-pro))

**Audit fixes (PR #2)**
- [ ] 2FA on: a second browser session is sent back to login on any admin action
- [ ] Restore a normal backup made by `createBackup`
- [ ] Report shows `i29acme 1.1.2` and `client-supplied ubus_rpc_session is rejected`
- [ ] `i29acme cert-info` starts, and a staging renewal succeeds
- [ ] Fleet (only with a second i29): a peer added with its pin is ONLINE; with another pin it shows PIN MISMATCH
- [ ] `network restart`, then NDR counters move again; `/pro/` stays responsive while `iw` is slow
- [ ] `startIperf3` + a client test; the server exits after 5 min idle
- [ ] Re-run `deploy_pro_stack.sh` on a hardened box: `PasswordAuth` stays `off`, `*-opkg` files appear
- [ ] After `harden_pro.sh`: SSH works from the LAN (`br-lan`), refused from a guest SSID

**After the real install (each step needs the maintainer's go-ahead)**
- [ ] `verify_on_device.sh` report pasted in PR #2 (RAM trial gave 30 OK / 0 KO)
- [ ] One reboot: everything comes back alone (SSH, `/pro/`, both radios, i29prod); `/overlay` still matches the post-install listing

**M6 packages committed in `packages/`**
- [ ] Web stack (uhttpd, rpcd, libraries): LuCI login, `/pro/`, 2FA, Wi-Fi pages
- [ ] `ca-bundle` 20261203: `uclient-fetch -O /dev/null https://letsencrypt.org/` succeeds **without** `--no-check-certificate`

**M6 packages built in CI only** (install from the workflow artifacts, after the two lists above)
- [ ] `overlay_guard.sh check <repo> <artifacts-dir>` passes **with these packages counted** (2026-12-16: the full set with `busybox` does not fit, see [`READONLY_TESTS_2026-12-16.md`](history/READONLY_TESTS_2026-12-16.md) §4)
- [ ] `busybox` 1.37.0: DHCP client, cron, NTP, telnet, every Pro script
- [ ] `zlib` 1.3.2 and `libnl` 3.12.0: both radios up, stations listed, band steering, PPA counters moving

### T16 — `VERIFIED_FACTS.md` refresh (lead agent only)
Update the live measurements (i29prod 2.6.0, hardened binaries, server-side 2FA, new web stack, overlay use) after T15.

### T43 — The simulated Wi-Fi chip in CI

**Goal:** make the runs of [`WIFI_DRIVERS_VM_2026-12-18.md`](history/WIFI_DRIVERS_VM_2026-12-18.md) a job of the Research workflow, after the image build: QEMU 8.2 with
`research/kernel-6.12/iwlwav/vm/wave600b.c`, the Malta test kernel, both drivers, the root of the RAM image, the scenario of the README (§ "The virtual machine, by hand").
**Deliver:** the job and its script; it fails on any `BAD` in `wave.log`, any kernel warning, or fewer than 4 networks joined, for each driver. No vendor file:
dummy firmware with the right names; `PSD.bin` and `ProgModel` are not needed if the job skips the antenna tables (say how).

### T42 — Corrections of `wave600_wifi` elsewhere (done 2026-12-18)

**Goal:** profit from the tests of others. List what [NexeliaWRT](https://github.com/nexelia/NexeliaWRT/tree/experimental/ax50-linux-7.3) changed in `wave600_wifi` since the commit we use: what, why, and whether it applies to `gen6b`. **Deliver** a table in `docs/WAV600_GEN6B_STUDY.md`, and as patches those that apply, with the mock tests of `wave600-gen6b/mock` still green.

### Done tasks

Their details, kept for the record; the outcome is in the table of §3.

### T25 — Calibration file through the real parsers
- **Done:** [`tools/wav600_cal_check/check.py`](../tools/wav600_cal_check/check.py) compiles on a PC the parser of `wave600_wifi` (the 6.12 driver the i29 would run) and the one of MaxLinear's driver, and compares
  what they keep. 11 synthetic cases pass. The factory fallback `cal_wlan0.bin.bk` is accepted by both, with the same values.
- **Left:** on the Mac that holds the dumps, `python3 tools/wav600_cal_check/check.py <mtd4 dump or cal_wlan0.bin>` and paste its output here or in a PR. The output holds no MAC, serial or calibration value; the file
  itself never enters Git. Expected: `RESULT: PASS`, 5 GHz with antennas 1,3 and 2.4 GHz with antennas 0,2.


### T28 — `i29prod` on Linux 6.12
- **Why:** the daemon reads `/proc/net/mtlk`, `/proc/ppa`, `/dev/switch_api` and the stock thermal sensors ([`FEATURE_PORT_INVENTORY.md`](history/FEATURE_PORT_INVENTORY.md), `i29prod` table). None of them exists on 6.12.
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
- **Why:** PR #23 limits SSH and the web UI to `br-lan` with `iptables`, but `dropbear` also listens on IPv6 and the stock kernel has no `ip6_tables.ko` ([module list](raw/2026-12-14/inventory_03_modules.txt)).
- **Do:** compare and pick one, in the PR: bind `dropbear` and `uhttpd` to IPv4 only or to `br-lan` addresses only (check what the stock `dropbear` and `uhttpd` accept); turn IPv6 off on interfaces other than `br-lan` with `sysctl`; or build `ip6_tables`/`ip6table_filter` for 4.9.206 with the `src/kmod/i29_hello` recipe (count the flash cost). Then put it in `tools/harden_pro.sh`, keeping the `# BEGIN/END i29-pro-ratelimit` block identical in `tools/build_pro_firmware.py`.
- **Scope:** `tools/harden_pro.sh`, `tools/build_pro_firmware.py` if needed, tests. **DoD:** `shellcheck`, `tests/test_firmware_build.py`, `tests/vm/router_vm_test.py` (QEMU), and a step for the bench session that checks it on the i29.

### T32 — The i29's own `gen6b` Wi-Fi firmware in the 6.12 image
- **Why:** the CI image carries the AX50's gen6 firmware; the i29 needs `ap_ram_gen6b_wrx_600b_real_phy.bin` and the other `*_gen6b*` files ([`WAV600_GEN6B_STUDY.md`](WAV600_GEN6B_STUDY.md)). They are vendor files: **never in Git, never in a CI artifact**.
- **Do:** a script run on the maintainer's PC that takes the factory image or rootfs the maintainer already has, extracts the needed files, checks their names and SHA-256 against a list in Git (names and hashes only), and places them where `port/apply.sh` (PR #21) picks them up for a local build. Add a check that refuses to build if they are missing, and a guard against committing them.
- **Scope:** `research/kernel-6.12/`, `tools/`, `.gitignore`. **DoD:** tested on a synthetic SquashFS with dummy files of the same names; no vendor byte in the PR.

### T37 — Second reading of the device tree

**Goal:** find the wrong number before the board does. Someone who did not write [`grx500_tenda_i29.dts`](../research/kernel-6.12/grx500_tenda_i29.dts) compares it, node by node, with Tenda's ([`dumps/2026-12-14/i29.dtb`](../dumps/README.md), decompile it with `dtc`) and with `grx500.dtsi` and the AX50 file of the port
(`mordesku/openwrt-tp-link-ax50`, commit in [`research-kernel-xrx500.yml`](../.github/workflows/research-kernel-xrx500.yml)). For each of: serial port, timers, interrupt controller, the 8 and 7 interrupt offsets, SPI and its chip select, GPIO banks, resets, the two PCIe links, switch ports and PHY addresses, reserved memory: the value here, the value at
Tenda, same or not, why. **Deliver** a table in `docs/history/DTS_REVIEW.md`, and nothing changed in the `.dts`: propose. Say what you could not decide. No router, no simulation counts as proof.

### T38 — Tenda's Wi-Fi when it works 🔌 read-only

**Goal:** a reference for the day our driver does not start. On Tenda's system, only reading: `dmesg` from a start (Wi-Fi part), `lspci -vvxxx` if present or `/sys/bus/pci/devices/*/config` (as root, `hexdump -C`), `/proc/interrupts` twice a minute apart, `/proc/iomem`, module parameters under `/sys/module/mtlk*/parameters`, what `/proc/net/mtlk*` and debugfs show
about firmware version, HIM messages and calibration, the clocks and GPIO state of the two PCIe resets (debugfs). No register write, no `mem -s`, no Wi-Fi restart. **Deliver** a report and masked fixtures under `tests/fixtures/stock-wifi-<date>/`. MAC addresses, names and keys masked; the raw files stay on the Mac.

### T39 — Plan B for the Wi-Fi

**Goal:** know the price of the other road before we need it. MaxLinear publishes the sources of its driver for this chip family (`iwlwav-dev`), used to write our `gen6b` patch ([study](WAV600_GEN6B_STUDY.md)). Study, without writing code: which kernel and which `mac80211` it expects, its licence file by file, what it needs outside itself (the PPA and the switch
interfaces of the vendor kernel, `hostapd` changes), whether it can run without them, and whether others have ported it. **Deliver** `docs/WIFI_PLAN_B.md`: feasible or not, a list of the work with sizes, and the first small experiment that would prove it. Public sources only.

### T40 — Our port against the one that runs on a GRX350

**Goal:** find what a working port does and ours does not, before the first start. Compare [`grische/linux`, branch `intel-mips-xrx500-v6.18`](https://github.com/grische/linux/tree/intel-mips-xrx500-v6.18) (device trees `xrx500.dtsi` and `seale_avm_fritz7560.dts`, `arch/mips/intel-mips`, PCIe, `mips-gic`, watchdog, Ethernet) with the port we use
(commit in [`research-kernel-xrx500.yml`](../.github/workflows/research-kernel-xrx500.yml)) and [`DTS_REVIEW.md`](history/DTS_REVIEW.md). Look first at its fixes about start-up: processors started through the firmware mailbox, interrupts owned by the firmware, memory seen without cache, EVA. For each: do we have the fault, yes, no, or cannot say.
**Deliver** `docs/history/PORT_COMPARISON_6.18.md` with the list, the worst first. Propose changes, make none.

### T41 — MaxLinear's driver against our kernel

**Goal:** turn the sizes of [`WIFI_PLAN_B.md`](WIFI_PLAN_B.md) into facts: work item 1. Build `maxlinear/iwlwav-dev` for MIPS and our 6.12 kernel, without DirectConnect; fix what the compiler reports with small patches; give the size of the four modules. **Deliver** the patches and a build script in `research/kernel-6.12/iwlwav/`. Not the driver itself, and **no firmware**: do not download `wave_fw_bin`.

### T33 — `tests/test_ram_trial.py` on macOS
- **Why:** PR #17 saw one failure on the maintainer's Mac, with or without its change. It passes on Linux and in CI.
- **Do:** reproduce on macOS (BSD `sed`/`stat`/`mktemp` differences are likely), fix the test or the script if the script is wrong, or document why it is Linux-only. `tools/ram_trial.sh` itself runs on the router's BusyBox: do not change its behaviour there.
- **Scope:** `tests/test_ram_trial.py`, `tools/ram_trial.sh` only if needed. **DoD:** passes on Linux and macOS; output pasted in the PR.

---

## 5. Lessons from past reviews

- **Claim through a branch and a draft PR** (rule 4). The work that followed it since PR #3 merged without trouble; direct pushes before that broke CI twice.
- **A hung test is not a pass.** `46766cd` was committed while its own test run was stuck on the GCC 12 ASan hang (§2).
- **Never mount the lead checkout in a container**, and stop your containers: one ran at 100 % CPU for more than 5 h.
- **Run a test before handing it over.** The T14 router VM scenario could not pass: the BusyBox console truncates a line over 1,024
  characters. A test that was never run is only a draft; say so.
- **Fetch before and during a long task.** T14 was written twice on 2026-12-15, by two agents, because the second one was pushed
  directly to the branch while the first was being written.
- **Run the upgrade test before merging anything that touches `deploy_pro_stack.sh`.** PR #13 removed files in a loop that failed once they were
  gone: the first upgrade worked, every later one stopped before installing. CI Checks did not run on pull requests to `fix/audit-p0`; since 2026-12-16 it does.
- **A test that mounts `/dev` in a chroot can erase the host's.** Check `/proc/mounts` before `rm -rf` (`ubus_stack_ab.sh`).
- **Check that a test can fail.** The Wi-Fi isolation tests were run against a sabotaged driver before they were trusted.
- **Vendor binaries:** `dumps/` is the only allowed place, by explicit maintainer decision. It is analysis input only: never flash it (redacted `mtd2`/`mtd3` have invalid CRCs).
- **Orphan libraries** listed in [`FLASH_LAYOUT_AND_UBOOT_NOTES.md`](FLASH_LAYOUT_AND_UBOOT_NOTES.md) §6 are **not** in `PURGE_PATHS` yet: each one needs a consumer check first.
- **Running `tools/tenda_probe*.py` on the LAN1 socket is a maintainer action:** once the router acks, it waits in upgrade mode until it is power-cycled.
