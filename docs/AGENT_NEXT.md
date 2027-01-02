# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

Updated on 2027-01-02 (T275: hot trials `E99`, `E93`, `E92` sysfs, `dc_mcast_copies=60`, `E91`, `E97`, `E102` verified live on `2861973`, HWF §70; `/pro/` UI decluttered and Wi-Fi modal live at `v4.2.20`).

## In one minute

- **What we make:** a Linux 6.12 (OpenWrt 25.12) system replacing Tenda's firmware on the i29. An access point first; router and Wi-Fi client are two other modes of the same image, and one goes from one to another without losing a setting. Eight objectives: [the goal](PLAN.md#the-goal).
- **Where it stands:** the i29 runs **`2861973`** (`T268` / `v6.0.0` candidate, CI run `53204379475`, installed over SSH, [HWF §67–§70](reference/HW_FINDINGS_2026-12-20.md#70-2027-01-02-hot-feature-trials-on-2861973-e99-e93-e92-dc_mcast_copies-e91-e97-e102)). Verified live: `E1`, `E89` (**D18 closed**), `E85`, `E86` part 1, `W23` (`0057`), `W33`, `F4` dry-run, `F3` (`getStory`), `E123`, `E121` (1 i29), `E120`, `E95`, `E99`, `E93`, `E92` (sysfs), `dc_mcast_copies=60`, `E91`, `E97`, `E102` (`uapsd=1 beamforming=1` currently active). `main` is at `5001525` (`026e9a6`).
- **Safety notes on the live i29:**
  - The nine Wi-Fi files are in `/overlay` only: **no factory reset and no press of 5 s on the button** until a completed image (`tools/i29_wifi_fw.py`) is installed.
  - `block_24g=0` is still temporarily set in `/etc/i29pro_guest_iso.conf` per maintainer (re-enable when done with IoT debugging).
  - `uapsd=1 beamforming=1` are currently enabled in `/etc/modules.d/60-wave600-wifi` (revert by removing those two options if needed).
- **The code is in modules since `v6.60`:** `app.js` and its pages (`luci-app-i29-pro/www/pro/*.js`), `rpcd/i29pro` and its Lua modules (`usr/libexec/i29pro/*.lua`, loaded when needed), `i29prod.c` and its five `.inc` (one compilation unit). A new method goes in a module, not in the main file.
- **The 4.9 system is retired.** What is left of it: the branch `legacy`.

Everything else: [`PLAN.md`](PLAN.md), [`STATUS.md`](STATUS.md), [`AGENTS.md`](../AGENTS.md), [`README.md`](README.md).

## In this order

> **Rule reminder:** No `sysupgrade` or parameter change on the live i29 without the maintainer's explicit word for that commit.

1. **Install one completed Wi-Fi image** (`tools/i29_wifi_fw.py`) and run **`E50`** (authenticated *Save the present system* download + `/pro/` update closing **D19**), then verify all 9 Wi-Fi files live in `/rom/lib/firmware/` and remove `/overlay/upper/lib/firmware/` duplicates.
2. **Finish remaining daytime/trial checks on `2861973`:** `E45` (guest isolation before/after reload), `E87` (*Both bands*), `E82` (two Wi-Fi recoveries with `J1`), plus the remaining parts of `E94`/`E104`/`E86`/`E96`/`E98`/`E90`/`E100`/`E130` ([`I29_TRIALS.md`](guides/I29_TRIALS.md#in-which-order)). Already verified live (HWF §68–§70): `E85`, `E89`, `E91`, `E92` (sysfs), `E93`, `E95`, `E97`, `E99`, `E102`, `E120`, `E121` (1 i29), `E123`.
3. **One grouped `v6.0.0` kernel PR** (avoid extra 2.5 h builds): bundle remaining driver/default flips (`csa`, `networks`, `modes`, `uapsd`, `beamforming`, `dc_mcast_copies`, `wave600/0059` noise EMA, `datapath` PAE MAC idx `0`) and sync `dev → main` when authorized.
4. **Long runs** (`E60`–`E65`), then **release `v6.0.0`** with [`tools/make_release.py`](../tools/make_release.py), once the maintainer accepts what is missing in the [release criteria](STATUS.md#release-criteria).
5. **What the work can give to others:** [`UPSTREAMING.md`](upstream/UPSTREAMING.md) — the maintainer signs and sends, an agent never does.
6. **Without the router:** remaining lines of [the plan](PLAN.md#without-the-router).

**Updated 2027-01-02 (`HWF §72`, `c5c6ae54`):**
- **Build `53321234304` (`c5c6ae54`) passed `41/41` (including `round612`)** and Wi-Fi mock `53321234346` passed `84/84`. Completed 9-file Wi-Fi SquashFS image flashed live on `i29`: `ROM_FW_COUNT=9`, `OVERLAY_FW_COUNT=1` (`cal_wlan0.bin`), `OVERLAY_PRO_COUNT=0`, `/overlay` `308 KB used / 4.75 MB free (6 %)`, `MemAvailable 30.1 MB`, `0079` `W33` `12/12` + `24/24` survey noise, `0082` live interferers, `0` TMU drops, `FATAL=0`.
- **Hygiene fixes applied on `dev`:** removed `Signed-off-by` from `0079..0084` & `datapath/0033` (maintainer signs per [`UPSTREAMING.md`](upstream/UPSTREAMING.md)); added `timeout` guards in `tests/integration/snmp612_it.sh`; added `drop_caches` before host sentinel write in `tests/vm/i29_upgrade_paths.py` (`round612`).
- **Open findings from `HWF §72`:** `sysupgrade` kept the old `/etc/modules.conf` (`tx_frames=2048` only; `uapsd=1 beamforming=1` restored in `/etc/modules.d/60-wave600-wifi`); `datapath/0033` (`echo "255 off" > shapers`) timed out on `GRX500_TMU_TBSTC_VALID` (`FATAL=0`) and needs `grx350` verification before using TMU shapers. `tx_frames_late=2` (`E88`) and `address_first=Y` (`E101`) remain to be validated on hardware before final `v6.0.0` sign-off.

Red in the CI at *"the main image starts with its own scripts"*? It may be G10. The check that failed is written on the page of the run; start the run again before looking for the cause in the code. **A push to a branch with an open pull request cancels its image build** and starts the two hours and a half again: group them.

**Do not touch `0010-wave600-dc-group-frames-flag.patch`:** the correction of group frames of AX50 Alpha 9 is in it already, with the bit of our chip (`BIT(13)`, not `BIT(14)`).

**Privacy:** never commit real MACs, SSIDs, passphrases, addresses of the home, tokens or host names. Do not disassemble Tenda's modules again: what was found is in [`HARDWARE_MAX_6.12.md`](reference/HARDWARE_MAX_6.12.md).

## Numbers

Branches start from `dev`. Next free: task T277, Wi-Fi patch `0079` (`0063` was the draft `#232`, closed: do not use it again), packet path patch `0033`, trials E106 to E109 and then E131, lines W34, S19, A62, U13, G13, defect D20. A number that `docs/history/` has used is not free again.
