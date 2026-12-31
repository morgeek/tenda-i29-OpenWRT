# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

Updated on 2026-12-31, 04:48 (Paris). Both `dev` and `main` are synced at `v6.60`.

## In one minute

- **What we make:** a Linux 6.12 (OpenWrt 25.12) system replacing Tenda's firmware on the i29. AP mode up to release; client and router modes (experimental, F12) after. Eight objectives: [the goal](PLAN.md#the-goal).
- **Monolith modularization plan: COMPLETE (Phases 1, 2, 3 all merged & green on `dev` and `main`):**
  - **Phase 1 (JS):** `app.js` `5,790 → 1,692` L (`-70.8 %`), split across `forms.js`, `sec_tools.js`, `overview.js`, `ext_parity.js`, `charts.js`, `rf_tools.js`, `wifi.js`, `network.js`, `security.js`, `system.js`, `clients.js`.
  - **Phase 2 (Lua):** `rpcd/i29pro` `8,658 → 3,777` L (`-56.4 %`), 17 lazy-loaded modules in `luci-app-i29-pro/usr/libexec/i29pro/*.lua` (0 inline RPC methods left; all scripts glob `*.lua`). Linux 4.9 retired (`0` `IS_STOCK`, rollback tag `stock-4.9-final` at `90cd7ed`).
  - **Phase 3 (C):** `src/i29prod/i29prod.c` `5,671 → 3,077` L (`-45.7 %`), 5 `#include` modules (`i29prod_owrt.inc`, `i29prod_ndr.inc`, `i29prod_nl80211.inc`, `i29prod_prom.inc`, `i29prod_rpc.inc`). Single-unit compilation preserved across all 5 build/test/fuzz sites (`apply.sh` copies `*.inc`).
- **CI & firmware build:** PR `#260` (`c41415e`) passed **`7/7` checks**, including `Boot guard (Linux 6.12)` (`10m36s`) and full `Research - xrx500 Linux 6.12` (`2h16m35s`, run `52879032778`, artifact `xrx500-6.12-i29-trim-research`, expires `2027-01-30`).
- **Live i29 state:** running Linux 6.12 with `/pro/` UI (`v6.58`, `sw.js` `i29pro-v4.2.17`) + `rpcd/i29pro` & 17 Lua modules (`v6.59`) hot-deployed and verified (`FAST_OK`, `EXT_OK`, `MQTT_OK`, `RF_OK`, `up 1d19h54m`, `load 0.67`, `MemAvailable 27520 kB`, `i29prod` running).
- **Temporary live override to remember:** `block_24g=0` in `/etc/i29pro_guest_iso.conf` (per maintainer request to reach an IoT device on `phy0-ap1` from LAN). Re-enable `block_24g=1` when the maintainer says done.

Everything else: [`PLAN.md`](PLAN.md), [`STATUS.md`](STATUS.md), [`AGENTS.md`](../AGENTS.md), [`README.md`](README.md).

## Handoff — what remains to be done

> **Rule reminder:** No `sysupgrade` or parameter change on the live i29 without the maintainer's explicit word for that commit.

1. **Re-enable guest isolation (`block_24g=1`):** remind the maintainer to restore `/etc/i29pro_guest_iso.conf` and re-apply `i29_guest_iso` once IoT debugging is done.
2. **Optional `sysupgrade` to `c41415e` (`xrx500-6.12-i29-trim-research`, run `52879032778`):** not urgent since the modular `.inc` split compiles to the same `i29prod` binary and `/pro/` UI+Lua are already deployed live; verify SHA-256 before flashing.
3. **Open draft PRs to rebase & decide:**
   - **`#232` (`agent/w22-vif-find-sta`):** `W22` wave600 `mac`-before-`sync` fix (`0063`). Earlier passed `wave600-mock` + full `6.12` build; only hit pre-`#237` `apk` mirror flake. Rebase on `dev`, rerun `integration`, review, merge.
   - **`#233` (`agent/t257-repro-mock`):** `T257` mock reproduction of step 3 `-71` (`ret=0`) recovery. Passed `wave600-mock`; rebase on `dev`, rerun `integration`.
4. **Release `v6.0.0` & trials (written §65 of HWF):**
   - Record installation time/commits, live checks (E45, E50, E73, E82, 2.4 GHz guest isolation before/after Wi-Fi reload `#212`, Eco schedule, 3× phone speedtest T258), and 24 h / 72 h soak.
   - Cut `v6.0.0` with `tools/make_release.py` once an image of `dev` completes its trial on the i29.
5. **Known open technical items (post-release / P0):**
   - **T257 (P0):** rare `-71` (`ret=0`) buffer loss on Wi-Fi recovery (not closed by a count).
   - **Do NOT touch `0010-wave600-dc-group-frames-flag.patch`:** AX50 Alpha 9's `DC_MODE_0` multicast fix is already implemented with Gen6b's correct `BIT(13)` (not Alpha 9's `BIT(14)`).
   - **Post-release AX50 Alpha 8/9 ideas:** concurrent AP+STA offload (`NL80211_IFTYPE_STATION`), synthetic RX Deauth in `wave600_recovery.c` `err_out:`, re-test `4addr`/`WDS` `Addr2 (TA)` on Gen6b, DMA teardown order (`ltq_dma_chan_desc_free` before `ltq_dma_chan_reset`).
   - **Optional extra modularization:** `i29prod.c` (`3,077` L: `collect_stations`, `collect_medium`, `gswip`, `main`) and `rpcd/i29pro` (`3,777` L: internal helpers, `build_fast_status`, `owrt_apply_*`) if desired later.
   - **CI note:** `integration` job in `.github/workflows/ci.yml` has no `timeout-minutes`; consider adding one (e.g. `45`).
6. **Hardware/privacy rules:** never commit real MACs, SSIDs, passphrases, LAN IPs, MQTT tokens, or hostnames. Do not re-disassemble stock modules (all findings are in [`HARDWARE_MAX_6.12.md`](reference/HARDWARE_MAX_6.12.md)).

## Numbers

Branches start from `dev`. Next free: task T262 (T196–T261 taken), Wi-Fi patch `0063` (draft in `#232`), packet path patch `0030`, trial E85, lines W25 and S18.
