# Agent Task Board — Parallel Work Without Disturbing the Lead Agent

This board lets external agents (and humans) pick up self-contained tasks on this repository **in parallel** with the lead agent, without colliding with its work. Read [`AGENTS.md`](../AGENTS.md) and [`VERIFIED_FACTS.md`](../VERIFIED_FACTS.md) first: their hardware invariants always win over anything here.

- **Lead agent** owns integration: `main`, the audit branch `fix/audit-p0` ([PR #2](https://github.com/morgeek/tenda-i29-OpenWRT/pull/2)), CI workflow changes, `VERIFIED_FACTS.md`, and the status column of this board.
- **External agents** work only on their own `agent/*` branches and hand work back through draft PRs.

---

## 1. Rules of Engagement (mandatory)

1. **Never** commit or push to `main` or `fix/audit-p0` (this happened three times on 2026-12-14 — `64dcd84`, `26bc530`, `46766cd`, the last two breaking CI; such commits bypass review and collide with the lead agent's work), never force-push a branch you did not create, never merge or close someone else's PR, never edit repository settings, secrets or releases.
2. **Work in your own clone or `git worktree`**, never in the lead agent's working directory. On the maintainer's machine, one worktree per task already exists under `../i29-agents/T<NN>-<slug>/` (sibling of the main checkout), each on its local branch `agent/T<NN>-<slug>` based on `fix/audit-p0`: `cd` into **your task's** worktree and stay there. Run `git pull --rebase origin fix/audit-p0` (or `main` after PR #2 is merged) before starting. Never run `git checkout`/`switch` to another branch inside a worktree, and never touch `../tenda-i29-OpenWRT/` (lead checkout) or another task's worktree.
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
   - Stock `4.9.206` kernel untouched; no `.bin` / `.cfg` / MTD dumps / keys in Git.
   - `i29acme` links against the router's `/rom` `libcurl` 7.66 and `libmbedcrypto`/`libmbedx509` **2.16.3**: do **not** call any curl/mbedtls function that is not already used (see the link stubs in `.github/workflows/build-acme.yml`); the binary is built with BIND_NOW and would fail to start on the device.
   - LF line endings everywhere (`.gitattributes`); POSIX `sh` for on-device scripts (BusyBox `ash`); Lua 5.1 for the rpcd plugin.
   - Every new i18n key must exist in **EN/FR/DE/ES** (CI parity check).
10. Use Conventional Commits (`fix(acme): ...`, `test(i29prod): ...`). One task per PR; several small commits are fine.
11. **Bound every test run and clean up after it.** Wrap long commands in `timeout` (C unit tests: `timeout 120`), name your containers (`docker run --rm --name agent-T<NN>-…`) and stop them before you end your session: a killed `docker run` client leaves the container running. **Never commit without the test results** of the Definition of Done; if a test hangs, say so in the PR instead of committing blind (see the review log, §5).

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
| MIPS cross-build | Triggered by CI on push (`Build i29prod`, `Build ACME Client`, `Build TLS`): must stay green, `e_flags=0x70001005`, unchanged `DT_NEEDED`. |
| Shell scripts | `sh -n <file>` and `shellcheck -S warning -e SC1091,SC2034,SC2086,SC2154,SC3043 <file>` |
| Web UI | `node --check luci-app-i29-pro/www/pro/app.js` + the `e2e-demo` CI job (Playwright, `tests/e2e_demo.mjs`, `tests/sw_cache.mjs`) |
| Firmware tooling | `python3 tests/test_firmware_build.py` (needs `squashfs-tools`, `openssl`) |
| Anything deployed on the router (scripts, packages, rpcd, i29prod) | `python3 tests/vm/router_vm_test.py --i29prod <mips i29prod>` — OpenWrt 19.07.1 malta-be under QEMU (CI job `router-vm`) |

> **Sanitizer hang (GCC ≤ 12):** on kernels with `vm.mmap_rnd_bits=32` (WSL2 / Docker Desktop 6.x, recent distros), the ASan runtime of GCC 12 (Debian bookworm) intermittently spins forever at startup at 100 % CPU — not a test failure. Run the C tests with GCC ≥ 13 (`ubuntu:24.04`, `gcc:14`, the CI runner) or disable ASLR for the run: `setarch "$(uname -m)" -R /tmp/t`. Always wrap them in `timeout 120`.

Also: new behaviour comes with a test (unit or integration), and the PR states clearly what was **not** verified (e.g. "not run on hardware").

---

## 3. Task Board

Legend — **Size:** S (< 1 h), M (half day), L (day+). 🔌 = needs the physical router. Status is maintained by the lead agent.

| ID | Title | Area | Size | Status |
|---|---|---|---|---|
| T01 | ACME CSR: handle base domains longer than 64 chars (CN limit) | `i29acme` | S | done (`46766cd`) |
| T02 | ACME Cloudflare: delete the TXT record even if its id was not parsed | `i29acme` | M | done (`46766cd`; nested id lookup also fixed in `fd8ba06`) |
| T03 | ACME JSON: read top-level `"status"`, not the first match anywhere | `i29acme` | S | done (`26bc530` + fix `fd8ba06`) |
| T04 | ACME deSEC: support names below the registered zone | `i29acme` | M | done (`46766cd`) |
| T05 | ACME config: over-long lines must not be split into fake lines | `i29acme` | S | done (`26bc530` + fix `fd8ba06`) |
| T06 | Reset button `guest_wifi`: debounce flash commits / Wi-Fi reloads | on-device sh | S | done (`46766cd`) |
| T07 | Per-source SSH rate limit (`hashlimit` / `recent`) | firewall | S | blocked 🔌 (module check) |
| T08 | Web UI ports 80/443 reachable only from `br-lan` (firewall) | firewall | S | done (`46766cd`) |
| T09 | `i29prod`: rDNS trigger gating on monotonic time | `i29prod` | S | done (`46766cd`) |
| T10 | `i29prod`: escape Prometheus label values | `i29prod` | S | open |
| T11 | `i29prod`: no duplicate stations after a partial nl80211 dump | `i29prod` | M | done (`46766cd`) |
| T12 | Fuzz harnesses for packet / netlink / JSON / cert parsers | tests | M | done (`46766cd`; 60 s runs clean) |
| T13 | `minify_pro.py`: make the no-esbuild fallback safe | tooling | S | done (`26bc530`; HTML is still whitespace-collapsed on the esbuild path, only placeholder `<pre>` text affected) |
| T14 | Fleet polling: TLS certificate pinning instead of `--no-check-certificate` (design first) | rpcd + i29acme + UI | L | **open** — design approved with changes (see the lead review at the top of `docs/FLEET_TLS_PINNING_DESIGN.md`) |
| T15 | Hardware validation of PR #2 (checklist in the PR) | device | M | human 🔌 |
| T16 | Refresh `VERIFIED_FACTS.md` after T15 | docs | S | lead only |
| T17 | Firmware builder: fail closed without `i29prod`, hotplug `move` decision (spec T4) | firmware tooling | S | done (`26bc530`; hotplug `move` left undecided, needs device) |
| T18 | Multi-stage `Dockerfile` builder bundling a cross-built `i29prod` (spec T5.1) | firmware tooling | L | done (`46766cd` + fix `1559396`) |
| T19 | Expand synthetic firmware tests (spec T6; `99-i29-pro-init` now exists and can be asserted) | tests | M | done (`46766cd`) |
| T20 | Deterministic SquashFS / reproducible `i29_pro.bin` (spec T7, without the delta patch) | firmware tooling | M | done (`46766cd`) |
| T21 | U-Boot analysis: recovery path without UART (M7 gate G2) — **read-only, never write flash** | analysis + docs | M | **done** (PR #3, merged; live test pending) — follow [`UBOOT_RECOVERY_ANALYSIS_GUIDE.md`](UBOOT_RECOVERY_ANALYSIS_GUIDE.md); needs the maintainer's read-only `mtd1-3` dumps |
| T22 | Full router dump: preservation, decoding, M7 open questions (`flash_flash`, gen6/gen6b, PSD block, DTS facts) — **read-only, dump never in Git** | analysis + tool + docs | L | **open**. Follow [`FULL_DUMP_ANALYSIS_GUIDE.md`](FULL_DUMP_ANALYSIS_GUIDE.md); needs the maintainer's full `mtd0..mtd8` dump. |

Larger programme items (first-boot credentials, dirty-overlay reconciliation, first-boot HTTPS, CI Node 24, releases) are **lead-owned** milestones M1–M5 in [`ROADMAP.md`](ROADMAP.md#program-status--plan--2026-12-14-maintained-by-the-lead-agent); do not start them without a lead-approved design in a PR.

---

## 4. Task Details

### T01 — ACME CSR: base domains longer than 64 chars
- **Files:** `src/acme/i29acme.c` (`generate_domain_key_and_csr`), `src/acme/test_i29acme.c`.
- **Problem:** the CSR subject is `CN=<base domain>`; X.520 caps `commonName` at 64 chars, so CAs reject CSRs for longer names even though the domain itself (≤ 200 chars, enforced by `acme_valid_domain`) is valid.
- **Expected:** when the base domain exceeds 64 chars, issue the CSR with the SAN only (no CN). Confirm that the mbedtls **2.16** CSR writer accepts it without new symbols.
- **Acceptance:** unit test for the subject selection logic (extract a pure helper); `build-acme.yml` stays green.

### T02 — ACME Cloudflare: TXT cleanup without a parsed record id
- **Files:** `src/acme/i29acme.c` (Cloudflare provider, cleanup path).
- **Problem:** if the record id is not parsed from the create response, the `_acme-challenge` TXT record is never deleted (records pile up in the zone).
- **Expected:** fall back to listing TXT records for the name and deleting the one(s) whose content equals the challenge value. Reuse `http_req` only.
- **Acceptance:** pure parsing helper(s) unit-tested with captured Cloudflare JSON samples (no network in tests).

### T03 — ACME JSON: top-level `"status"`
- **Files:** `src/acme/i29acme.c` (`json_find_string` callers reading `"status"`), `src/acme/test_i29acme.c`.
- **Problem:** the first `"status"` key found anywhere is used; an authorization object can carry nested `challenges[].status` before the top-level one. Works today only thanks to Let's Encrypt key order.
- **Expected:** a depth-aware lookup (key at nesting depth 1 only, strings/escapes skipped correctly).
- **Acceptance:** unit tests with nested-first ordering, escaped quotes, and missing key.

### T04 — ACME deSEC: names below the zone
- **Files:** `src/acme/i29acme.c` (`dns_desec`).
- **Problem:** the API path uses the configured base domain as the zone (`/domains/<base>/rrsets/_acme-challenge/...`); a name such as `ap.home.example.dedyn.io` under zone `example.dedyn.io` fails.
- **Expected:** determine the registered zone (check the deSEC API documentation for a zone lookup, e.g. `owns_qname`) and use the relative subname `_acme-challenge.<rest>`. Fail with a clear error if it cannot be determined.
- **Acceptance:** pure "zone/subname split" helper unit-tested; PR documents the exact API call used.

### T05 — ACME config: over-long lines
- **Files:** `src/acme/i29acme.c` (config readers using `fgets(line, 768, ...)`), tests.
- **Problem:** a line longer than the buffer is read in several chunks, each parsed as a separate `KEY=value` line.
- **Expected:** detect a chunk without `\n` (and not at EOF), discard the rest of that physical line, and ignore it with a warning.
- **Acceptance:** unit test feeding an over-long `API_TOKEN=` line followed by a valid line.

### T06 — Reset button `guest_wifi` debounce
- **Files:** `luci-app-i29-pro/etc/rc.button/reset` only.
- **Problem:** in `guest_wifi` mode every short press runs `uci commit wireless` (JFFS2 flash write) and `wifi reload`; repeated presses flap Wi-Fi and wear flash.
- **Expected:** ignore short presses within ~10 s of the previous accepted one (timestamp in `/tmp`, never in `/etc`). Long-press (factory reset) behaviour must not change.
- **Acceptance:** `sh -n` + ShellCheck; a small harness that runs the script with stubbed `uci`/`wifi` on PATH and shows the second press is ignored.

### T07 — Per-source SSH rate limit 🔌 (blocked)
- **Blocked on:** output of `ls /lib/modules/4.9.206 | grep -E 'hashlimit|recent'` on the device (human).
- **Files:** managed firewall block in `tools/harden_pro.sh` **and** `tools/build_pro_firmware.py` (identical), `tests/test_firmware_build.py`.
- **Expected:** replace the global `-m limit` SSH rule by `-m hashlimit --hashlimit-mode srcip` (or `-m recent`) depending on the available module; must degrade to today's global rule if the module is missing at load time.

### T08 — Web UI only from `br-lan`
- **Files:** managed firewall block in `tools/harden_pro.sh` and `tools/build_pro_firmware.py`, `tests/test_firmware_build.py`.
- **Problem:** uhttpd listens on `0.0.0.0:80/443`; in router mode only the default WAN zone policy protects it, and guest SSIDs can reach it.
- **Expected:** same pattern as the existing `i29_ssh_lan_only` rule (only when `/sys/class/net/br-lan` exists, loopback allowed): drop TCP 80/443 not arriving on `br-lan`. Fleet peers and Prometheus scrapes come from the LAN, so they keep working.
- **Acceptance:** block applied in a privileged container with `iptables-legacy` (see the PR #2 description for the method); rule order asserted in `tests/test_firmware_build.py`.

### T09 — `i29prod`: rDNS gating on monotonic time
- **Files:** `src/i29prod/i29prod.c` (`trigger_rdns_if_needed`, `last_rdns_trigger`), tests.
- **Problem:** the 30 s gate uses `time(NULL)`; an NTP step backwards stops rDNS refreshes until wall time catches up.
- **Expected:** use `mono_sec()` for the gate (keep wall time for displayed timestamps).
- **Acceptance:** unit test of the gate decision with synthetic times.

### T10 — `i29prod`: Prometheus label escaping
- **Files:** `src/i29prod/i29prod.c` (`write_prom_file` and label writers), tests.
- **Problem:** label values (UCI-derived interface names, band/ifname) are written raw; `\`, `"` or a newline would corrupt `/tmp/i29prod.prom` (admin-controlled input, low risk).
- **Expected:** a `prom_label_escape()` helper per the Prometheus exposition format (`\\`, `\"`, `\n`).
- **Acceptance:** unit test of the helper; existing tests unchanged.

### T11 — `i29prod`: duplicate stations after a partial dump
- **Files:** `src/i29prod/i29prod.c` (`collect_stations` and the `iw station dump` fallback).
- **Problem (to confirm):** if the nl80211 dump fails after adding some stations, the `iw` fallback appends the same stations again.
- **Expected:** reset or de-duplicate by MAC before the fallback fills the table.
- **Acceptance:** confirm with a code walk-through in the PR; unit test with the existing stubs if reachable without the network stack.

### T12 — Fuzz harnesses
- **Files:** new `tests/fuzz/` only (no parser changes in this PR).
- **Targets:** `parse_arp_ipv4_frame`, `parse_dhcp_offer_frame`, `parse_nl80211_sta_payload` (i29prod, via `-DI29PROD_UNIT_TEST`), `json_find_string`, `parse_x509_crt_info_text` (i29acme, via `-DI29ACME_UNIT_TEST`).
- **Expected:** clang libFuzzer harnesses (`-fsanitize=fuzzer,address,undefined`) with small seed corpora and a README with the run command; propose (do not add) a time-boxed CI job in the PR description.
- **Acceptance:** each harness runs ≥ 5 min locally without findings, or findings are reported as **separate** issues/PRs.

### T13 — `minify_pro.py` fallback
- **Files:** `tools/minify_pro.py`.
- **Problem:** without esbuild, `minify_html` collapses all whitespace (breaks `<pre>`/`<textarea>`) and `minify_js` drops `//` lines and trims every line (breaks multi-line template literals). `node --check` does not catch these semantic changes.
- **Expected:** in fallback mode, copy JS/HTML unchanged (keep CSS minification), log the fallback clearly. esbuild path unchanged (pinned `ESBUILD_VERSION`).
- **Acceptance:** a test minifying a sample with a template literal and a `<pre>` block in fallback mode yields identical semantics.

### T14 — Fleet polling TLS pinning (design first)
- **Files:** rpcd `manageFleetPeers` / `pollFleetPeers` / `manageNeighbors` (`sync_fleet`), `src/acme/i29acme.c` (+ tests), `www/pro/app.js` + `i18n.js` (Fleet UI), `tests/vm/router_vm_test.py`.
- **Problem:** peers are polled with `--no-check-certificate` (self-signed uhttpd certs), so a LAN MITM can capture fleet bearer tokens.
- **Step 2 (open):** implement the *Lead review — decisions* of `docs/FLEET_TLS_PINNING_DESIGN.md` (SPKI pin entered out of band, `i29acme peer-get` with the token on stdin, unpinned peers not polled, `sync_fleet` too) and its definition of done. Touches `src/acme/i29acme.c`: rebuild and commit the `i29acme-ipk` artifact (the `Build ACME Client` workflow fails on a stale committed package).
- **Step 1 (done):** a written design in the PR: trust-on-first-use pinning of the peer certificate (fingerprint stored with the peer), how to obtain it with the tools available on the router (`uclient-fetch` options, `px5g`, mbedtls), migration of existing peers, UI changes. **No code until the lead agent approves the design.**

### T15 — Hardware validation of PR #2 🔌 (human)
On the router: `sh /tmp/pro/tools/verify_on_device.sh` (paste the report in PR #2; it also answers T07's module question), then the 5 manual steps it prints at the end.

### T16 — `VERIFIED_FACTS.md` refresh (lead agent only)
Update live measurements (i29prod v2.5.0, hardened binaries, server-side 2FA) after T15.

### T17 — Firmware builder guards (spec T4.1, T4.3, T4.4)
- **Files:** `tools/build_pro_firmware.py`, `tests/test_firmware_build.py` (and `tools/harden_pro.sh` only if the hotplug change is adopted — keep both generators identical).
- **Expected:** `--build` fails when no `i29prod` binary is found unless `--without-i29prod` is passed (today the image silently ships without the daemon and without `S60i29prod`); `collect_repo_payload()` excludes `._*` AppleDouble and `*.map` files. Hotplug `move`: document the decision in the PR (needs a device answer → leave as is if unknown).
- **Acceptance:** tests for both the failure and the `--without-i29prod` path; CI `test_firmware_build.py` green.

### T18 — Multi-stage builder `Dockerfile` (spec T5.1)
- **Files:** `Dockerfile`, a new `docker/` helper dir if needed, docs (`README.md` Path C, spec §2 Channel A). **Not** `.github/workflows/*`: propose the GHCR publish workflow (spec T5.2) as a file in your PR description; the lead integrates it.
- **Expected:** stage 1 reproduces `build-c-daemon.yml` (SHA-256-verified OpenWrt 19.07.1 SDK, pinned `libubox`/`ubus`, `-EB -march=mips32 -mno-mips16 -msoft-float`, zero-MIPS16 + `DT_NEEDED` assertions); stage 2 is the runtime (`python3`, `squashfs-tools`, `openssl`, Node + `esbuild@0.28.2`) with the repo payload and prebuilt `i29prod`, entrypoint `tools/build_pro_firmware.py`.
- **Acceptance:** `docker build` succeeds from a clean clone; running it on a synthetic input (reuse `tests/test_firmware_build.py` helpers) produces an image that passes `tools/verify_core.py`. Never put a vendor `.bin` in the image or the repo.

### T19 — Synthetic firmware test expansion (spec T6)
- **Files:** `tests/test_firmware_build.py` only.
- **Expected:** cover `--i29prod-bin` with a synthetic ELF32-BE non-MIPS16 stub (`usr/sbin/i29prod` 0755 + `etc/rc.d/S60i29prod`), bundled package versions (`dnsmasq 2.90`, `iperf3 3.17.1`), `sw.js` cache name, `S09i29-rollback`, sysctl file, `firewall.user` block, Material theme, stubbed `iw_scan.sh`, cleaned crontab, neutralized `mac80211.sh` (`sBfMode 4` kept), zero `._*` files. `99-i29-pro-init`, `i29-https-guard` and the landing page are already asserted (T2/T3 commit); extend from there.
- **Acceptance:** test green on Python 3.11.2 (Debian bookworm, `Dockerfile` base) and 3.12.

### T20 — Reproducible `i29_pro.bin` (spec T7, minus delta patch)
- **Files:** `tools/build_pro_firmware.py`, `tests/test_firmware_build.py`.
- **Expected:** deterministic SquashFS (`-all-root`, fixed `-mkfs-time` / `-all-time` when `squashfs-tools >= 4.5`, else normalized mtimes before packing; stable file order) so two builds of the same input give the same SHA-256. **No** `xdelta3` patch tooling (Channel C is on hold, spec §2).
- **Acceptance:** test building twice and comparing SHA-256; documented minimum `squashfs-tools` version.

### T21 — U-Boot recovery path analysis (M7 gate G2)
- **Files:** new `docs/UBOOT_RECOVERY_G2.md` only. Dumps stay **outside** the repository.
- **Expected / acceptance:** everything in [`UBOOT_RECOVERY_ANALYSIS_GUIDE.md`](UBOOT_RECOVERY_ANALYSIS_GUIDE.md) (Step 3 checklist answered with evidence and confidence, verdict, procedure if proven).

### T22 — Full dump: preservation, decoding and M7 questions
- **Files:** new `docs/FULL_DUMP_ANALYSIS.md`, new `tools/dump_check.py`, new `tests/test_dump_check.py`. The dump and everything extracted from it stay **outside** the repository; secrets and MACs are masked.
- **Expected / acceptance:** everything in [`FULL_DUMP_ANALYSIS_GUIDE.md`](FULL_DUMP_ANALYSIS_GUIDE.md):
  - a verified manifest;
  - every region decoded;
  - Q1–Q7 answered, with evidence and confidence;
  - the per-device data inventory and the restore matrix;
  - the tool with a synthetic test.

  Done when the lead can decide from the report whether a kernel larger than 2 MiB boots (Q1), and what revision B needs (Q2/Q3).

---

## 5. Lead review log

Findings of the lead agent's checks on the work of external agents. Read it before you start: each entry is a mistake not to repeat.

### 2026-12-14 (state at `6618b75`)

| What | Finding | Outcome |
|---|---|---|
| `64dcd84` (Actions → Node 24) | Pushed directly to `fix/audit-p0` (rule 1). Content correct. | Kept. |
| `26bc530` (i29acme JSON helpers, firmware builder) | Pushed directly to `fix/audit-p0`. `read_config_line` moved inside the runtime-only `#ifndef`, top-level-only JSON lookup broke the Cloudflare record id / error detail. CI red. | Fixed by the lead in `fd8ba06`. |
| `46766cd` (firmware build, i29prod, Dockerfile) | Pushed directly to `fix/audit-p0`. `strcasecmp` without `<strings.h>` broke the MIPS build; Dockerfile compiled `libubox/*.c` without `set -e` and had no `.dockerignore`. Committed **while its own test run was hung** (below): no test result behind it. | Fixed by the lead in `1559396`. |
| Test container `bdb8794bd81f` | Started 11:20 UTC by an external agent, `debian:bookworm-slim`, mounting the **lead checkout** `tenda-i29-OpenWRT` (rule 2). `test_i29acme` has been spinning at 100 % CPU since then (> 5 h): GCC 12's ASan runtime hangs at startup on this kernel (`vm.mmap_rnd_bits=32`), not a test failure. The agent session no longer exists; the container is orphaned. | Rule 11 added; GCC ≥ 13 or `setarch -R` (§2). The maintainer stops it with `docker stop bdb8794bd81f`. |
| Claims | No `agent/T*` branch and no draft PR ever pushed: the claim/handoff process of rule 4 was never used. | Next agent: claim through the branch + draft PR, status lives in the PR. |
| T10 worktree `../i29-agents/T10-prom-label-escape` | Untouched (no commit, no change). Its branch is at `48984c2`, far behind `fix/audit-p0`: rebase first (rule 2). | T10 still open. |
| T14 design (`docs/FLEET_TLS_PINNING_DESIGN.md`) | Sound goal, but left open how the router can verify a pin, and missed that the peer Bearer token is in `uclient-fetch`/`wget` argv (`ps`). | Approved with changes (`6618b75`); implementation open. |

### 2026-12-14 evening (state at `d0be7df`)

| What | Finding | Outcome |
|---|---|---|
| Process | All three agents used their own `agent/*` branch and a draft PR (#3, #4, #5): rule 4 followed. | 👍 |
| PR #3 `agent/T21-uboot-recovery` (`docs/UBOOT_RECOVERY_G2.md`) | Thorough static analysis: raw-Ethernet `TENDA_UPGRADE` listener at every boot, frame layout, erase ranges, env A/B = redundant env (no dual image). Dumps kept outside Git. Second commit already aligned the flash map with PR #5. Missing: the value of `flash_flash` (kernel read size), which M7 needs. | **Merged** (`e85d613`). Open: `flash_flash` value; live handshake test required before G2 is declared held. |
| PR #5 `agent/mtd-layout-overlap` | Live-verified flash map: `rootfs_data` hard-coded at `0xD00000` (3 MiB) by the stock `mtdsplit`, overlapping `res`; SquashFS hard ceiling 10 MiB; builders now enforce it (`MIN_OVERLAY_MARGIN` 2 MiB) — code change reviewed, correct. | **Merged** (`55359cf`); `validate` replayed green on the merged tree. Follow-up `1ac8e77` (docs only: rebuild budget, `/rom` orphan-library audit, live `/overlay` audit, §6) merged after it. The orphan-library purge candidates are **not** applied to `PURGE_PATHS` yet: each needs a consumer re-check before M6 adopts it. |
| PR #4 `agent/ui-hierarchy` | Large UI change (`index.html` ~1.1k lines, i18n, E2E). Not reviewed yet. | **Merged** (`e098dbb`): all CI jobs green on the PR (e2e-demo, router-vm), no conflict, the security fixes of `db3beec` (pending-session destroy, poll robustness) kept; i18n parity green. |
| `agent/T21-live-test` (`DEVICE_INVENTORY_2026-12-14.md`, `UBOOT_RECOVERY_G2.md`) | Live listener test from `eth1`: no answer, explained, because U-Boot only brings up switch L, i.e. the **PoE socket `eth0_4`**. Emulation confirms the trigger, and a lone request is safe. Live read-only inventory (watchdogs, reset GPIO, ports, services, `cal_wlan2` anomaly). Docs only, no dumps. | **Merged** (`19163d4`). G2 still open: handshake through the PoE socket, then a factory transfer. |
| `agent/control-surface-map` (`CONTROL_SURFACE_MAP.md`) | Layer map L0–L14, axes A1–A14, plus read-only probe results: env A/B decoded, TFTP-with-fallback boot analysis, RAM 224 MiB, no secure boot, no kexec, three watchdogs, calibration MTD. Docs only, raw outputs kept outside Git. | **Merged** (`db94b7c`). The impact on M7 is in `KERNEL_FEASIBILITY_G1.md`. **Lead disagreed on "two Wi-Fi chips"**: one dual-PCI chip, since confirmed by the `hardware-map` boot log. Every write (env, `insmod`, SPI) still needs the maintainer's go-ahead. |
| `agent/hardware-map` (`HARDWARE_MAP.md`) | Consolidated hardware map from the boot log, DT, sysfs and FCC filing (PRO6LR). Findings: W25Q128 flash; **one dual-band WAVE600 in dual PCI mode** (chip `0x0910` A1, card `0x61` rev E); one calibration file for both bands (the `cal_wlan2` "anomaly" is solved); PCIe reset GPIOs; RAM ≥ 256 MiB. Docs only; raw log and DTB outside Git. | **Merged** (`d01505d`). Corrected the "two chips" statements in `CONTROL_SURFACE_MAP.md`, `DEVICE_INVENTORY_2026-12-14.md` and `HARDWARE_AND_ARCHITECTURE.md`. Impact on M7 recorded in `KERNEL_FEASIBILITY_G1.md`. Follow-up `942c707` also **merged** (`fe8de64`): `BOOTLOG_2026-12-14.md`, plus three T21 tools reviewed by the lead. `tenda_probe.py` (macOS) and `tenda_probe_linux.py` (Linux) contain no code that can build a `0x5252` data frame or a type other than 1; they stop at the first ack and run at most 120 s. `emu_uboot.py` embeds no vendor bytes. Running a probe on the PoE socket remains a maintainer action: when the router acks, it waits in upgrade mode until it is power-cycled. |
| `agent/hardware-map-fix` | CPU clock correction (800 MHz max, OPP 150/600/800) | **Merged** (`94f1ef5`). |
| `agent/raw-context-2026-12-14` | `2e249bf`: 21 redacted text artifacts under `docs/raw/2026-12-14/` (DTS, boot `dmesg`/`logread`, inventories, T21 findings with the full env). `218cc3f`: **proprietary binaries** in `dumps/` (`mtd1`, redacted `mtd2`/`mtd3`, U-Boot + Intel GPHY firmware, DTB, full disassembly, unmasked `ethaddr`), an `AGENTS.md` exception, and a change to the CI `.bin` guard, a lead-only file. | `2e249bf` **merged** (`0527d8b`): only `docs/raw/`, no unmasked MAC, no secret. `218cc3f` was held first, because it reverses an `AGENTS.md` ground rule in a **public** repository. It was then **merged on the maintainer's explicit decision** (2026-12-14, `f15fe5b`), the maintainer having acknowledged the exposure. `dumps/` is now the only allowed place for vendor binaries. It is analysis input only: never flash it, and redacted `mtd2`/`mtd3` have invalid CRCs. |

