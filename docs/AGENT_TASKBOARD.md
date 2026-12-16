# Agent Task Board — Parallel Work Without Disturbing the Lead Agent

This board lets external agents (and humans) pick up self-contained tasks on this repository **in parallel** with the lead agent, without colliding with its work. Read [`AGENTS.md`](../AGENTS.md) and [`VERIFIED_FACTS.md`](../VERIFIED_FACTS.md) first: their hardware invariants always win over anything here.

## Ultimate project objective

The final deliverable is a flashable `.bin` that replaces the i29's complete OS with a recent Linux `6.x` release while preserving the functionality already present on Git `main`, including Wi-Fi multi-SSID and Intel PPA hardware acceleration. The audit, maintenance, and dump-analysis tasks on this board are intermediate work; full feature parity, a proven recovery path, and hardware validation are part of accepting the replacement image. See [`ROADMAP.md`](ROADMAP.md) for the migration gates.

- **Lead agent** owns integration: `main`, the audit branch `fix/audit-p0` ([PR #2](https://github.com/morgeek/tenda-i29-OpenWRT/pull/2)), CI workflow changes, `VERIFIED_FACTS.md`, and the status column of this board.
- **External agents** work only on their own `agent/*` branches and hand work back through draft PRs.

---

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

Legend — **Size:** S (< 1 h), M (half day), L (day+). 🔌 = needs the physical router. Status is maintained by the lead agent. State: 2026-12-16.

| ID | Title | Area | Size | Status |
|---|---|---|---|---|
| T15 | Hardware validation of PR #2 and of the M6 packages | device | M | **open**, human 🔌 |
| T16 | Refresh `VERIFIED_FACTS.md` after T15 | docs | S | lead only, blocked by T15 |
| T22 | Full router dump: preservation, decoding, remaining questions — **read-only, dump never in Git** | analysis + tool + docs | L | **in progress**: checker, 5/5 synthetic cases, JFFS2 path/size scan and restore report complete; paired reads/overlay tar are absent and Q5 boot validation needs hardware |
| T25 | Run the real WAV600 calibration parser (iwlwav-dev) on the i29 calibration file, off the router | research + tool | M | **open**, agent (synthetic test in git), real file run by the maintainer |
| T26 | Open base Wi-Fi interfaces `wlan0`/`wlan2`: can a client that knows the SSID join? | device | S | **open**, human 📱 (second device, not the Mac on the i29 Wi-Fi) |
| T27 | 802.11r/k: steerd sets `dot11r_enable=1` but hostapd has neither; decide and design | analysis + docs | S | **open**, agent (read-only analysis), config change needs the maintainer |
| T24 | `i29acme`: keep the domain key across ACME renewals, so fleet pins stay valid | i29acme | S | **open**, low priority, needs a maintainer decision (same key for longer, or a new pin every ~60 days) |

Programme items (releases, turnkey image, router mode, kernel) are **lead-owned** milestones in [`ROADMAP.md`](ROADMAP.md); do not start them without a lead-approved design in a PR.

### Closed

| ID | Outcome |
|---|---|
| T01–T06, T08, T09, T11–T13, T17–T20 | Done and merged (`26bc530`, `46766cd`, lead fixes `fd8ba06`, `1559396`). Left undecided in T17: the hotplug `move` event, which needs the device ([`FIRMWARE_DISTRIBUTION_SPEC.md`](FIRMWARE_DISTRIBUTION_SPEC.md) T4). |
| T10 | Done (`a66288e`): every Prometheus label is escaped. Reviewed; unit tests and the MIPS CI build pass. |
| T14 | Done (`b4f1a32`, then package, demo and tests by the lead): fleet peers are identified by their pinned public key. See [`FLEET_TLS_PINNING_DESIGN.md`](FLEET_TLS_PINNING_DESIGN.md). Hardware check in T15. |
| T23 | Done (`7fbc3cb`, run on 2026-12-15): on the factory rootfs under QEMU, `uclient-fetch` refuses an unknown CA and accepts it once added to the shipped bundle, so the whole bundle is parsed. The `d445be6` patch is not needed. |
| T07 | **Closed, not feasible with the stock modules** (2026-12-15). The device inventory ([`raw/2026-12-14/inventory_03_modules.txt`](raw/2026-12-14/inventory_03_modules.txt)) lists `xt_limit.ko` but neither `xt_hashlimit.ko` nor `xt_recent.ko`. The global SSH limit stays. |
| T21 | Done (PR #3): [`UBOOT_RECOVERY_G2.md`](UBOOT_RECOVERY_G2.md), verdict *plausible*. The live handshake is a maintainer action, tracked in roadmap M7 (gate G2). |

---

## 4. Task details

### T15 — Hardware validation 🔌 (human)
Everything below is CI-green but has **never been installed on the router**. Run `sh /tmp/pro/tools/verify_on_device.sh`, paste its report in PR #2, then go through:

**RAM trial of 2026-12-16** ([report](RAM_TRIAL_2026-12-16.md)): in RAM only, it covered the `/overlay` backup with its SHA-256, the `i29acme 1.1.2` and `ubus_rpc_session` report lines, `uclient-fetch` with the new `ca-bundle`, and in part the web stack, `startIperf3`, `busybox` and failsafe items (failsafe files listed only). The boxes stay unticked until the real install; everything else below is untested.

**Before anything is installed (read-only, no flash write)**
- [ ] `deploy_pro_stack.sh … --check` passes on the router (2026-12-16 with `overlay_guard.sh` at 140 %: base 821 KiB needed, 1,124 KiB free; install **without** `--with-optional`, see [`OVERLAY_SPACE_2026-12-16.md`](OVERLAY_SPACE_2026-12-16.md))
- [ ] `cat /lib/preinit/*failsafe* /etc/rc.button/failsafe; type system; ls -l $(which system firstboot)`: tells whether failsafe gives any access without a serial cable, and what the 5 s reset really does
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
- [ ] `overlay_guard.sh check <repo> <artifacts-dir>` passes **with these packages counted** (2026-12-16: the full set with `busybox` does not fit, see [`READONLY_TESTS_2026-12-16.md`](READONLY_TESTS_2026-12-16.md) §4)
- [ ] `busybox` 1.37.0: DHCP client, cron, NTP, telnet, every Pro script
- [ ] `zlib` 1.3.2 and `libnl` 3.12.0: both radios up, stations listed, band steering, PPA counters moving

### T16 — `VERIFIED_FACTS.md` refresh (lead agent only)
Update the live measurements (i29prod 2.6.0, hardened binaries, server-side 2FA, new web stack, overlay use) after T15.

### T22 — Full dump: preservation, decoding and remaining questions
- **Files:** new `docs/FULL_DUMP_ANALYSIS.md`, new `tools/dump_check.py`, new `tests/test_dump_check.py`. The dump and everything extracted from it stay **outside** the repository; secrets and MACs are masked.
- **Expected / acceptance:** everything in [`FULL_DUMP_ANALYSIS_GUIDE.md`](FULL_DUMP_ANALYSIS_GUIDE.md). Q1–Q4 are already answered; what remains is the verified manifest, the per-device data inventory, the restore matrix, Q5–Q8, and the tool with a synthetic test.
- **Current input:** `../mtd_backups_20261212/mtd0_full_16m.bin` is a full 16 MiB image; the matching `mtd1`–`mtd4`/`mtd8` slices and SHA-256 sidecar are present. The checker verifies them and produces a CRC-checked JFFS2 path/size inventory without reading file payloads. No `.a`/`.b` double reads or overlay tar are in the input.
- **Current report:** [`FULL_DUMP_ANALYSIS.md`](FULL_DUMP_ANALYSIS.md) records the manifest, JFFS2 metadata inventory, calibration extraction sequence, static Q1–Q8 findings and restore matrix. Remaining work is limited to boot validation, paired captures and a contemporaneous overlay backup.

### T25 — Calibration file through the real parser
- **Why:** [`LIVE_READONLY_2026-12-16.md`](LIVE_READONLY_2026-12-16.md) §6 says the open driver *should* accept `cal_wlan0.bin`, by reading its code only. Track C needs a real run.
- **Files:** new `tools/wav600_cal_check/` (host build of the iwlwav-dev EEPROM/calibration parsing code with a minimal shim, no kernel), new `tests/test_wav600_cal_check.py` with a **synthetic** file built from the documented layout.
- **Acceptance:** the synthetic file passes and a corrupted one fails with the same error as the driver would; the maintainer runs the tool on the real file on his Mac (the file never enters git) and pastes the verdict in the PR.

### T26 — Open base Wi-Fi interfaces 📱 (human)
- **Facts:** `wlan0` (2.4 GHz) and `wlan2` (5 GHz) are ENABLED, `wpa=0`, `ignore_broadcast_ssid=0`, bridged to `br-lan`; 10 passive scans from the Mac never saw them ([report §8](LIVE_READONLY_2026-12-16.md#8-open-base-interfaces-passive-scan-1330)).
- **Test:** from a phone or second laptop, add the network by its exact SSID (read with `hostapd_cli -i wlan0 get_config` on the router) and try to join. Note whether it associates and gets a LAN address. Never from the Mac that uses the i29 Wi-Fi.
- **If it joins:** propose (PR, maintainer decides) WPA2/WPA3 or `start_disabled` on the base VAPs, after checking what the vendor driver needs them for.

### T27 — 802.11r/k
- **Facts:** steerd config has `dot11r_enable=1`; hostapd for every VAP has no `ieee80211r`/`rrm_neighbor_report` ([report §3](LIVE_READONLY_2026-12-16.md#3-wi-fi)). CSA and 802.11v are available.
- **Deliverable:** a short doc section: which hostapd options the mtlk driver supports (from the fixtures and the vendor hostapd binary), what the Pro stack already does for 802.11k (fleet import), and a proposed config with the Wi-Fi reload it implies. Read-only; no change on the router.

### T24 — ACME renewals and the fleet pin
- **Files:** `src/acme/i29acme.c` (`generate_domain_key_and_csr`) + tests; rebuild and commit the `.ipk`.
- **Problem:** every issue/renew creates a new P-256 key, so the pin stored by the other routers changes about every two months.
- **Option:** reuse `/etc/uhttpd.key` when it is a P-256 key that matches the installed certificate, with a way to force a new key.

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
- **Running `tools/tenda_probe*.py` on the PoE socket is a maintainer action:** once the router acks, it waits in upgrade mode until it is power-cycled.
