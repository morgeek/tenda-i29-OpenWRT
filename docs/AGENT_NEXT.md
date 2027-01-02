# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

Updated on 2027-01-02 (T272: Wi-Fi grey-area live trials on `2861973`, HWF §68; `E85`, `E86` part 1, `W23`, `W33`, `F4` dry-run, `F3` verified; `/pro/` RF scan & survey optimizations).

## In one minute

- **What we make:** a Linux 6.12 (OpenWrt 25.12) system replacing Tenda's firmware on the i29. An access point first; router and Wi-Fi client are two other modes of the same image, and one goes from one to another without losing a setting. Eight objectives: [the goal](PLAN.md#the-goal).
- **Where it stands:** the i29 runs **`2861973`** (`T268` / `v6.0.0` candidate, CI run `53204379475`, installed over SSH, [HWF §67–§68](reference/HW_FINDINGS_2026-12-20.md#68-2027-01-02-wi-fi-grey-area-trials-on-2861973-e85-e86-part-1-w23-w33-f3-f4-dry-run)). `up 6 h 30 min`, `E1` (`== 0 failure(s)`), `E89` (**D18 closed**), `E85` (`scan_param_d4=0` stays), `E86` part 1, `W23` (`0057`), `W33`, `F4` dry-run, and `F3` (`getStory`) passed. `main` is at `5001525` (`026e9a6`).
- **Safety notes on the live i29:**
  - The nine Wi-Fi files are in `/overlay` only: **no factory reset and no press of 5 s on the button** until a completed image is installed.
  - `block_24g=0` is still temporarily set in `/etc/i29pro_guest_iso.conf` per maintainer (re-enable when done with IoT debugging).
- **The code is in modules since `v6.60`:** `app.js` and its pages (`luci-app-i29-pro/www/pro/*.js`), `rpcd/i29pro` and its Lua modules (`usr/libexec/i29pro/*.lua`, loaded when needed), `i29prod.c` and its five `.inc` (one compilation unit). A new method goes in a module, not in the main file.
- **The 4.9 system is retired.** What is left of it: the branch `legacy`.

Everything else: [`PLAN.md`](PLAN.md), [`STATUS.md`](STATUS.md), [`AGENTS.md`](../AGENTS.md), [`README.md`](README.md).

## In this order

> **Rule reminder:** No `sysupgrade` or parameter change on the live i29 without the maintainer's explicit word for that commit.

1. **Finish Step 1 daytime trials on `2861973`:** `E50` (authenticated *Save the present system* download button in `/pro/`, then verify live `/pro/` update closes **D19**), `E45` (guest isolation before/after Wi-Fi reload), `E87` (*Both bands* card in `/pro/`), and `E82` (two Wi-Fi recoveries with `J1`). Commands: [`I29_TRIALS.md`](guides/I29_TRIALS.md#with-each-new-image).
2. **Run *Functions on Trial* in order** ([`I29_TRIALS.md`](guides/I29_TRIALS.md#in-which-order)): `E99`, then `E93`/`E94`/`E104`, `E91`, `E86`, then `uapsd=1` + `beamforming=1` (`E97`, `E102`). Open one at a time in `/pro/`; no image rebuild needed.
3. **Sync `dev → main`** (one merge PR when the maintainer authorizes) and install a **completed Wi-Fi image** (`tools/i29_wifi_fw.py`) so the nine Wi-Fi files live in SquashFS.
4. **Long runs** (`E60`–`E65`), then **release `v6.0.0`** with [`tools/make_release.py`](../tools/make_release.py), once the maintainer accepts what is missing in the [release criteria](STATUS.md#release-criteria).
5. **What the work can give to others:** [`UPSTREAMING.md`](upstream/UPSTREAMING.md) — the maintainer signs and sends, an agent never does.
6. **Without the router:** remaining lines of [the plan](PLAN.md#without-the-router).

Red in the CI at *"the main image starts with its own scripts"*? It may be G10. The check that failed is written on the page of the run; start the run again before looking for the cause in the code. **A push to a branch with an open pull request cancels its image build** and starts the two hours and a half again: group them.

**Do not touch `0010-wave600-dc-group-frames-flag.patch`:** the correction of group frames of AX50 Alpha 9 is in it already, with the bit of our chip (`BIT(13)`, not `BIT(14)`).

**Privacy:** never commit real MACs, SSIDs, passphrases, addresses of the home, tokens or host names. Do not disassemble Tenda's modules again: what was found is in [`HARDWARE_MAX_6.12.md`](reference/HARDWARE_MAX_6.12.md).

## Numbers

Branches start from `dev`. Next free: task T273, Wi-Fi patch `0079` (`0063` was the draft `#232`, closed: do not use it again), packet path patch `0033`, trials E106 to E109 and then E131, lines W34, S19, A62, U13, G13, defect D20. A number that `docs/history/` has used is not free again.
