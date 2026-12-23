# Agent Task Board — Parallel Work Without Disturbing the Lead Agent

**What to do next is in [`AGENT_NEXT.md`](AGENT_NEXT.md)**, in order. This board keeps the rules and the older tasks.

This board is the queue for agent-sized tasks. Read [`AGENTS.md`](../AGENTS.md) for contributor rules and source-of-truth links, then [`VERIFIED_FACTS.md`](../VERIFIED_FACTS.md) for hardware constraints. Current validation results live in [`STABILITY_STATUS.md`](STABILITY_STATUS.md).

## Ultimate project objective

The final deliverable is a flashable `.bin` that replaces the i29's complete OS with Linux `6.12` while preserving the user-visible functionality of the Linux 4.9 reference, including Wi-Fi multi-SSID and hardware acceleration (by the address table of the switch: the PAE only takes routed traffic, and the i29 is a bridge). Full feature parity, a proven recovery path, and hardware validation are part of accepting the replacement image. See [`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md) for acceptance criteria.

- **Lead agent** owns integration on `dev`, CI workflow changes, `VERIFIED_FACTS.md`, and the status column of this board. Only the maintainer merges to `main`.
- **External agents** work only on their own `agent/*` branches based on `dev` and hand work back through draft PRs.

---

## Urgent, 2026-12-22: never install trial images 8, 9 and 10 (#86, #87, #88)

- **8 and 9** hold patch `0015`, **withdrawn**: with one SSID per band, the first Wi-Fi client would stop the firmware (2302/0/71).
- **10** holds `0019` without `0020`: the firmware would stop each time a band goes down completely, 1138/2/9 (`docs/WIFI_VAP_RULES_REVIEW_0019.md`).
- **Image 11 (#93, `d3a1ee2`) is on the i29 since 2026-12-22, 13:30:** `0019` **with** `0020`, one fix for the asserts 244/2/34, 2302/0/71 and 137/5/33.
- **Result so far:** no assert in 2 h 56 with the interferer detection on (without them: at 315 s, then every 208 s), nor in seven Wi-Fi restarts ([hardware log §30](HW_FINDINGS_2026-12-20.md#30-image-d3a1ee2-pr-93-no-208-s-crash-with-the-detection-on-clean-reloads-right-mqtt-identity-2026-12-22-1332-to-1430-local)). **Left:** a night, detection on.

## Start here (lead, 2026-12-21)

**Direction (maintainer, 2026-12-21):** all development and validation work on Linux 4.9 is discontinued. The 4.9 stack is a feature reference only; do not open or resume 4.9 tasks. Wi-Fi feature scope and acceptance are in [`WIFI_6.12_PARITY.md`](WIFI_6.12_PARITY.md); the Linux 6.12 release gate is in [`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md), with results in [`STABILITY_STATUS.md`](STABILITY_STATUS.md).

**Current state:** the bench i29 runs Linux `6.12.112` behind the boot guard. Its installed build and manual changes, the release-gate results, and open defects are recorded in [`STABILITY_STATUS.md`](STABILITY_STATUS.md). The ordered next steps are in [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md); maintainer milestones are in [`ROADMAP.md`](ROADMAP.md).

The Open tasks table lists only unfinished agent-sized work. Tasks that require the physical router are marked; external agents do not assume hardware access. The Closed table below keeps short outcome notes; completed task briefs and older queue rows are archived in [`history/AGENT_TASKBOARD_COMPLETED_2026-12-21.md`](history/AGENT_TASKBOARD_COMPLETED_2026-12-21.md).

Historical handoffs are indexed in [`history/README.md`](history/README.md). Work that needs no router: [`HANDOFF_2026-12-22.md`](HANDOFF_2026-12-22.md).

### Branches that wait for a review or for the router (2026-12-22)

These branches are merged in `dev` since 2026-12-23, and deleted. Read their work there before you start something similar. Nothing in this table has run on the i29, except where it says so.
**The list of all open work, with priorities, is [`PATH_TO_THE_GOAL.md` §2](PATH_TO_THE_GOAL.md#2-everything-that-is-left).**
T71, T83, T95, T96, T98 to T101, T103 and T105 have no pull request yet (no GitHub login on the machine that wrote them): the branches are complete all the same, but the CI has never run on them.
**T71 and T95 to T101 follow one another: `agent/T101-follow-the-bridge` holds them all.** Take that one for a test image, at `ac20a1f` or later: its last commit fixes `0009`.

| Branch | What it holds | Proof | What the router must tell |
|---|---|---|---|
| `agent/T80-interferer-master-vap` | One cause for the asserts 244/2/34, 2302/0/71 and 137/5/33: no hidden master VAP. Patch `0019`; the reasoning in `WIFI_APP_FATAL_ANALYSIS.md` §7-10 | Read in the firmware, two simulators; **on the i29** with the next one | See the next one |
| `agent/T90-hidden-vap-order` (#92) | `0020`: the order in which the firmware accepts the requests of a VAP, which `0019` broke | Same; reviewed by another agent; **on the i29 (image 11): 2 h 56 and seven Wi-Fi restarts without an assert** | A night, detection on |
| `agent/T87-recovery-vs-reload` | `0018`: a recovery and a Wi-Fi reload no longer cross | Fake firmware | Whether it prevents D11 |
| `agent/T71-hw-offload` | Forwarding without the processor: why the PAE cannot, the road of Tenda's system (`HW_BRIDGE_OFFLOAD_6.12.md`), a bench switch `right_fdb`, the flowtable bug fixed | Vendor's GPL source read, simulated | Do `lan0` and `lan1` exchange frames without the CPU? |
| `agent/T95-hardware-max`, then `agent/T96-queues-and-bench` | `HARDWARE_MAX_6.12.md`: where the time of `cpu0` goes, lighter copies, checksums by the switch, limit and losses of the output queues. Seven patches, off by default. `net_bench.sh` tries each switch in one pass | Whole driver simulated under KASAN, compiled for the i29 | Losses towards LAN1: none (measured, §30.1). Left: the losses towards the Wi-Fi, readable **today** (it only reads); then one pass of the script |
| `agent/T98-frame-cost` (on top of T96) | What one forwarded frame costs the processor, function by function (`research/kernel-6.12/datapath/profile`), and an optional patch that compiles this path for speed (-10 % of time, 19 KB) | Simulated: real driver, DSA and bridge, caches of the i29's size | GRO off, on the installed image, **after the stability trial** (it cuts the cables for some seconds): is `cpu0` less busy? |
| `agent/T99-no-copy` (on top of T98) | Frames that only cross the i29, cable or Wi-Fi, are no longer copied: `short_path`, three levels, off by default. In simulation 57 % less CPU time per frame. **Its patch `0012` changes seven lines of the Wi-Fi driver** (`wave600_dma.c`, `wave600_vif.c`) | Real driver, bridge and DSA simulated, frames compared one by one, caches watched; fake Wi-Fi firmware; 13 bugs put in on purpose are found | Does the hardware take back a buffer it has filled itself? Level by level: `HARDWARE_MAX_6.12.md`, step 2 of the test |
| `agent/T100-spread-reception` (on top of T99) | `cpu0` no longer does all the work: `rx_spread` gives each connection to one processor, off by default. In simulation `cpu0` keeps about 2,000 cycles per frame instead of up to 42,000 | Real driver on 2 and 4 processors under KASAN and KCSAN, no frame lost or overtaken during 217 changes of the setting; 13 bugs put in on purpose are found | Is `cpu0` freed, and is the total rate higher with several connections? Step 3 of the test |
| `agent/T101-follow-the-bridge` (on top of T100) | The automatic hardware bridge: `right_auto`, off at each start. The driver writes into the switch the addresses that the software bridge learns on `lan0` and `lan1`, and steps aside by itself (guest network, rules, VLAN, limits) | Real switch driver in front of the real bridge of Linux 6.12.112, real `ip`, `bridge` and `tc` commands; the switch itself is simulated | First `right_fdb`: does the switch forward at all? Then `right_auto` for a night |
| `agent/T83-nas-real-ssh` | NAS backup that holds every setting, Home Assistant included; restore | The real programs of both sides, in containers | A fetch from the i29, then a restore |
| `agent/T103-web-server-hole` | The packages of OpenWrt 25.12.7 (17, `uhttpd` alone in the first commit): security fixes | Read; applies on the port | Build, then the next image |
| `agent/T105-upgrade-keeps-choices` | An upgrade keeps the band steering and DHCP server choices | Integration test | One upgrade |
| `agent/T85-mqttd-identity-and-removal` (#79) | D9 and D10 of `i29-mqttd` | Container; **both on the i29** ([§30](HW_FINDINGS_2026-12-20.md#302-points-closed-without-a-wi-fi-cut-1525-to-1535-local-same-start-as-301-uptime-about-1-h-10)) | — |
| `agent/T69-pro-ui-audit` (#74) | `/pro/` audited on 6.12, control by control | Partly on the i29 (its page says which) | See its page |

**Found while reading, useful to others:**

- **The output queues of the switch are short.** Every frame sent by the processor may wait in a queue of 32 buffers, and both Wi-Fi bands share one queue. Above that the frame is lost, and no Linux counter
  shows it. **Measured on the i29: no loss towards LAN1** at 263-309 Mb/s ([§30.1](HW_FINDINGS_2026-12-20.md#301-frames-lost-in-the-output-queues-towards-lan1-none-seen)), so this does not limit the cables. Towards the Wi-Fi nobody has read it: `HARDWARE_MAX_6.12.md`, "Output queues", on the T101 branch.
- **`flow_offloading_hw` will not speed up this router**, even with its bug fixed: the PAE takes routed traffic only.
- **A simulator only knows the rules someone put in it.** `0015`, then `0019`, passed both simulators and would have stopped the real firmware. For each new request, read first in which state the firmware accepts it
  ([table](WIFI_VAP_RULES_REVIEW_0019.md#the-firmwares-rules)), then teach the simulator.
- **One frame costs the processor 33 µs at 360 Mb/s** (calculated). In simulation the two copies are 41 % of it, and GRO with its checksum pass 15 %, for nothing on an access point.
  Turning GRO off needs no new image, but cuts the cables for some seconds: `HARDWARE_MAX_6.12.md`, "GRO off", on the T101 branch. T99 removes the two copies.

**Order proposed for the router**, one change at a time: (1) the night on the installed image, for the asserts. **Nothing that restarts, reloads or cuts the network before 2026-12-23, about 08:15 (Paris).** The output queue of the Wi-Fi can be read meanwhile, during a large download on a phone; (2) GRO off, on the installed image; (3) on an image of the T101 branch, `net_bench.sh`, `short_path` level by level, then `rx_spread`; (4) the `right_fdb` test between the two sockets; (5) `right_auto`, only if (4) succeeds.

## 1. Rules of Engagement (mandatory)

1. **Never** commit or push to `main`, `dev`, `research` or `legacy` (such commits bypass review; two of the three made on 2026-12-14 broke CI), never force-push a branch you did not create, never merge or close someone else's PR, never edit repository settings, secrets or releases.
2. **Work in your own clone or `git worktree`**, never in the lead agent's working directory or another task's worktree. Keep your worktree on your own `agent/T<NN>-<slug>` branch based on `dev`. Never switch branches inside a task worktree.
3. **Base branch:** `dev`; `research` for an idea that is not chosen for an image. Rebase on it before marking your PR ready; do not merge `main` into the task branch.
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

Legend — **Size:** S (< 1 h), M (half day), L (day+). 🔌 = needs the physical router. Status is maintained by the lead agent. State: 2026-12-22. Only unfinished tasks appear here; completed rows are in the archive linked above.

| ID | Title | Area | Size | Status |
|---|---|---|---|---|
| T55 | Broadcast and multicast to Wi-Fi clients in `dc_mode0` (ARP, mDNS, printing) | 6.12 driver | M | **works on the router** since 2026-12-22 (patch `0012`: ARP on both bands, mDNS). Left 🔌: SSDP, a printed page, DHCP renewal ([`STABILITY_STATUS.md`](STABILITY_STATUS.md) D1) |
| T56 | Behaviour tests for the 16 `/pro/` methods added on 2026-12-19/20 (`factoryReset`, `setDhcpPool`, `setSnmpConfig`, `setQosConfig`, …) in `tests/test_rpcd.lua` | tests | M | **open**; `checkFirmwareImage`, `applyFirmwareUpgrade` and `managePortForward` delete are covered (2026-12-21) |
| T57 | Verify multiple SSIDs and the client limit per radio on the i29 | device | L | **open**: multi-SSID and the 32-versus-127 station limit need hardware validation ([`WIFI_6.12_PARITY.md`](WIFI_6.12_PARITY.md)). Hardware acceleration is T71, see the branches above ([`STABILITY_STATUS.md`](STABILITY_STATUS.md) F5) 🔌 |
| T58 | New screenshots of `/pro/` with the pages of 2026-12-19/20 (demo mode, synthetic data) | docs | S | **open** |
| T59 | Diagnose and fix recurring Wi-Fi firmware assert `APP_FATAL core=0 line=244` | 6.12 driver | L | **on the router, a night left** 🔌: `0019` (`agent/T80-interferer-master-vap`) **with** `0020` (`agent/T90-hidden-vap-order`), image `d3a1ee2`: no assert in 2 h 56; `0015` withdrawn |
| T60 | Fix and verify safe country/channel/width/DFS/CSA handling on Wave600 | 6.12 driver | L | **open**; country changes while AP is active can assert the firmware; reproduce in mock/VM before hardware work ([`WIFI_6.12_PARITY.md`](WIFI_6.12_PARITY.md)) 🔌 |
| T61 | Reconcile and validate Wi-Fi controls in `/pro/` on 6.12 (WMM, radio tuning, QoS, RADIUS, bridge-mode scope) | `/pro/` | L | **open**; code side done by T69; separate controls present in code from real-radio behavior ([`WIFI_6.12_PARITY.md`](WIFI_6.12_PARITY.md)) 🔌 |
| T62 | Validate 802.11k/v steering on the real FullMAC driver; assess 802.11r separately | Wi-Fi features | L | **open**; current steering proof is a VM with simulated radios ([`STEERING_6.12.md`](STEERING_6.12.md), [`WIFI_6.12_PARITY.md`](WIFI_6.12_PARITY.md)) 🔌 |
| T69 | Every `/pro/` control acts on 6.12 or is not offered: audit, fixes, router test | `/pro/` | L | **code done, simulated and demo tests green** (2026-12-21); reads compared on the i29, 0 failures (2026-12-22); settings that cut nothing tried, one defect found, fixed and retried there (CPU profile read-back), power, channel and width too; tuning card cut the Wi-Fi (fixed, retried there), name, passphrases, guests, schedule, steering, VLANs and guard act there too (0 failures); automatic channel and impossible widths found in the sources, refused in code; all texts and displayed values compared with the real answers of the i29 and corrected (values read again on the i29 with PR 96, 0 failures); left: a device joining with a new passphrase and as a guest, the button, a restart 🔌 ([`PRO_UI_AUDIT_6.12.md`](PRO_UI_AUDIT_6.12.md)) |

Programme items (releases, turnkey image, router mode, kernel) are **lead-owned** milestones in [`ROADMAP.md`](ROADMAP.md); do not start them without a lead-approved design in a PR.

### Closed

| ID | Outcome |
|---|---|
| T01–T06, T08, T09, T11–T13, T17–T20 | Done and merged (`26bc530`, `46766cd`, lead fixes `fd8ba06`, `1559396`). Left undecided in T17: the hotplug `move` event, which needs the device ([`FIRMWARE_DISTRIBUTION_SPEC.md`](FIRMWARE_DISTRIBUTION_SPEC.md) T4). |
| T10 | Done (`a66288e`): every Prometheus label is escaped. Reviewed; unit tests and the MIPS CI build pass. |
| T14 | Done (`b4f1a32`, then package, demo and tests by the lead): fleet peers are identified by their pinned public key. See [`FLEET_TLS_PINNING_DESIGN.md`](FLEET_TLS_PINNING_DESIGN.md). Hardware validation on the 4.9 stack was not done and is discontinued by the maintainer's 2026-12-21 decision. |
| T15 | **Closed without hardware validation** (maintainer, 2026-12-21): all Linux 4.9 development and validation tasks are discontinued. PR #2 was not installed in stock flash; its runbook remains in [`history/HARDWARE_SESSION_T15.md`](history/HARDWARE_SESSION_T15.md) as a historical procedure. |
| T22 | Done (2026-12-16): manifest, decoding, restore matrix, then two identical reads of every partition and an `/overlay` backup ([`READONLY_TESTS_2026-12-16.md`](history/READONLY_TESTS_2026-12-16.md), test 3). The device tree check on a booted 6.12 belongs to M7. |
| T24 | **Closed without change** (maintainer, 2026-12-16): `i29acme` makes a new key at each renewal, so a fleet pin must be entered again about every two months. There is one i29 and no domain set, so nothing is affected today. If a fleet appears: reuse `/etc/uhttpd.key` when it is a P-256 key matching the installed certificate (`generate_domain_key_and_csr`), with a way to force a new key. |
| T26 | **Closed without a join test** (2026-12-16): the stock driver drops client frames sent to `wlan0`/`wlan2` ([report §8](history/LIVE_READONLY_2026-12-16.md#8-open-base-interfaces-passive-scan-1330)). |
| T27 | Done (2026-12-16): 802.11r stays off (the stock script uses a public key between access points), 802.11k can be enabled if wanted ([report §9](history/LIVE_READONLY_2026-12-16.md#9-80211r-and-80211k-task-t27)). `/pro/` shows the real state. |
| T23 | Done (`7fbc3cb`, run on 2026-12-15): on the factory rootfs under QEMU, `uclient-fetch` refuses an unknown CA and accepts it once added to the shipped bundle, so the whole bundle is parsed. The `d445be6` patch is not needed. |
| T07 | **Closed, not feasible with the stock modules** (2026-12-15). The device inventory ([`raw/2026-12-14/inventory_03_modules.txt`](raw/2026-12-14/inventory_03_modules.txt)) lists `xt_limit.ko` but neither `xt_hashlimit.ko` nor `xt_recent.ko`. The global SSH limit stays. |
| T21 | Done (PR #3): [`UBOOT_RECOVERY_G2.md`](UBOOT_RECOVERY_G2.md), verdict *plausible*. The live handshake is a maintainer action, tracked in roadmap M7 (gate G2). |

---

## 4. Task notes and historical pointers

The lead-owned T16 note is summarized below. Full briefs for completed tasks are in the archive linked at the top of this board.


### T16 — `VERIFIED_FACTS.md` refresh (lead agent only)
Done 2026-12-21: the 6.12 system and verified J1 status are recorded in [`../VERIFIED_FACTS.md`](../VERIFIED_FACTS.md) (commits `cd8b667` and `1570565`). Current validation results remain in [`STABILITY_STATUS.md`](STABILITY_STATUS.md).

### T43 — The simulated Wi-Fi chip in CI
Detailed brief moved to [`history/AGENT_TASKBOARD_COMPLETED_2026-12-21.md`](history/AGENT_TASKBOARD_COMPLETED_2026-12-21.md#t43--the-simulated-wi-fi-chip-in-ci).

### T38 — Tenda's Wi-Fi when it works 🔌 read-only
Historical task brief: [`history/AGENT_TASKBOARD_COMPLETED_2026-12-21.md`](history/AGENT_TASKBOARD_COMPLETED_2026-12-21.md#t38--tendas-wi-fi-when-it-works--read-only).

## 5. Lessons from past reviews

- **Claim through a branch and a draft PR** (rule 4). The work that followed it since PR #3 merged without trouble; direct pushes before that broke CI twice.
- **A hung test is not a pass.** `46766cd` was committed while its own test run was stuck on the GCC 12 ASan hang (§2).
- **Never mount the lead checkout in a container**, and stop your containers: one ran at 100 % CPU for more than 5 h.
- **Run a test before handing it over.** The T14 router VM scenario could not pass: the BusyBox console truncates a line over 1,024
  characters. A test that was never run is only a draft; say so.
- **Fetch before and during a long task.** T14 was written twice on 2026-12-15, by two agents, because the second one was pushed
  directly to the branch while the first was being written.
- **Run the upgrade test before merging anything that touches `deploy_pro_stack.sh`.** PR #13 removed files in a loop that failed once they were
  gone: the first upgrade worked, every later one stopped before installing. CI Checks did not run on pull requests to `dev`; since 2026-12-16 it does.
- **A test that mounts `/dev` in a chroot can erase the host's.** Check `/proc/mounts` before `rm -rf` (`ubus_stack_ab.sh`).
- **Check that a test can fail.** The Wi-Fi isolation tests were run against a sabotaged driver before they were trusted.
- **Vendor binaries:** `dumps/` is the only allowed place, by explicit maintainer decision. It is analysis input only: never flash it. The U-Boot environments (`mtd2`/`mtd3`) are not published.
- **Orphan libraries** listed in [`FLASH_LAYOUT_AND_UBOOT_NOTES.md`](FLASH_LAYOUT_AND_UBOOT_NOTES.md) §6 are **not** in `PURGE_PATHS` yet: each one needs a consumer check first.
- **Running `tools/tenda_probe*.py` on the LAN1 socket is a maintainer action:** once the router acks, it waits in upgrade mode until it is power-cycled.
