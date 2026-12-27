# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-27, 10:30 (Paris).

## In one minute

- **What we make:** a system that replaces Tenda's on the i29, better than Tenda's, on Linux 6.12. An access point up to the release; after it, client mode, and a router mode if the memory allows it. Eight objectives, seven for image 17 and one after it, each with its measure: [the goal](PLAN.md#the-goal).
- **Where we are:** [stage 1 of 4](PLAN.md#the-order). Image 16, `68f444a`, ran on the maintainer's i29 on 2026-12-26 from 10:23 to about 16:20; the second candidate of image 17, `d143147`, is there now. **Do not install `118c360`** ([why](STATUS.md)). Image 17 takes corrections only and must be near a production image.
- **What counts most:** the network stopped once (D14), the Wi-Fi firmware crashed once (D15). A defect seen on the i29 goes before every task below.
- **What we lack is trials on the i29, not code.** The functions of Option A (T205 to T208, T210) are in image 17 by [the plan](PLAN.md#the-order), written there as the maintainer's choice of 2026-12-26; nothing else is added before image 17 has passed. **After it, every missing function must come:** the maintainer said on 2026-12-25 that all that Tenda's system did must exist in the end, and more. Only Tenda's cloud and controller are forbidden. None of the others is dropped without the maintainer's word.

What is left and what is decided: [`PLAN.md`](PLAN.md). What runs and what is broken: [`STATUS.md`](STATUS.md). The rules: [`AGENTS.md`](../AGENTS.md). Everything else: [`README.md`](README.md).

## Your next task

> **STOP, since 2026-12-26, 10:40 (Paris). No trial and no installation on the i29 without the maintainer's own word for that very thing. Reading only.**
> - **Do not write to `tx_frames`, do not run E82 or E61 again.** It froze the whole i29 twice on 2026-12-26: at 10:32 on image 16 ([§54](reference/HW_FINDINGS_2026-12-20.md)), at 16:24 on the image below (§59). Not again before PR 159 and 163 are merged, and then only with the maintainer's word on that day, with the serial console.
> - **On the i29 since the morning of 2026-12-27: `image17-rc2`, `d143147`**, the second candidate (T239). Boot guard confirmed, `first_checks.sh` `0` failures, `apk update` OK (`8,954` packages), `/pro/` checked on phone by maintainer (*"ok, minor tweaks later"*), root password set, `radio1_0.maxassoc='64'`. **All seven switches of T199 are on since 09:11, by `night.sh` (`T235`)**, until about 18:11. **Nobody changes anything meanwhile:** no trial of `gro`, `right_auto`, WPA or a parameter, no scan, no speed test with 4 streams. Reading only. A change starts the count again.
> - **Do NOT re-enable `radio0_1` (`KeegromiOT`) on the i29** until **D16** is diagnosed (`PR #172`, `datapath/0028`) and fixed (`0002` `wave600_vif_rx_match`): enabling a second SSID on `radio0` dropped `100 %` of `phy0-ap0` RX (`14,245` `rx_unknown_sender`).
> - **Completed live on `d143147` (2026-12-27):** **`E76` `20 min 31 s` screen-off PASS** (`15` clients stayed connected, `0` disconnects); `5 GHz` phone speedtest at `2 m` (`HE80`, `2x2`, `MCS 9`, `-46 dBm`): **`234.2 Mbps` DL / `49.2 Mbps` UL / `19 ms`** (`too_old=87.3 %` on `sid 2`, `CPU2` `softnet_stat` `dropped=247` matching `umt_sw` `96.3 %` idle polls, `gswipr_p15` `tx_congestion_drop=1,867`).
> - **Write on whose word an installation is made, and at what time.** The page asked for the maintainer's word for `d143147`; the lead agent had asked for it and had no answer yet. An installation is asked for by its commit, each time.
> - The 24 h (E80) and the night (E81) count from the last change on this image.

**2026-12-27, without the router.** T236–T239: `gro` costs 5–6 % from cable to Wi-Fi 6, so **`gro` stays off**. `night.sh` (T230/T235): stall = 2 waiting readings; mode 1 check runs 1 min before switches. Next: T232 draft (mixed WPA breaks 3 old 2.4 GHz devices), PR 169 100 restarts at `tx_frames` 32/8192.

**The pull requests.** The lead agent merges those of image 17.

| PR | State on 2026-12-27, 09:30 | Remark |
|---|---|---|
| **170** (T238) | **`6/6` green** (merge ready) | Temp. of 5 GHz on shared `wave600` hwmon — **final image 17** (`#168`/`T235` merged `cb2b528`) |
| **169** (T237, `0027`) | `8/9` green (`kernel` running) | Quiesces `UMT`+`DQM4` before stopping wave600 (`tx_frames`). **Image 18** (`E82` forbidden on i29) |
| **172** (T240, `0028`) | `7/9` green (`mock`+`kernel`) | **D16 diag:** logs `pmac[0..7]`+`dw0`/`dw1` on dropped unknown WLAN frames. **Image 18** |
| **171, 173–175** (T232, T241–T243) | Draft (`171`/`175`: `5/5`; `173`/`174`: `kernel`) | WPA mismatch warn, `uhttpd` `.gz`+headers (`-72.7 %`), `i29-cpu-schedule` Eco, UniFi `/pro/` UI (`i29pro-v4.2.4`). **Image 18** |
| **176** (T244, `0059`) | Draft (`7/9` green) | **`F11` `dump_survey`:** `0x040C` (`1000 ms`) + cached `0x041B` noise + mock check. **Image 18** |
| **177** (T245) | Draft (`f4a7399` CI running) | **C consolidation 1:** `i29-thermal`+`i29-cfgbackup watch` in `i29prod` (`~2.78 MB` saved, `28/28` tests). **Image 18** |
| **178** (T246) | Draft (`5/7` green) | **RAM consolidation 2:** skip `wpa_supplicant` in pure AP (`~3.37 MB` saved; auto on `sta`/`mesh`/`adhoc`). **Image 18** |
| **179** (T247, `0058`) | Draft (`5/9` green) | **`W24` prep:** `scan_param_d4` (`u8`, default `0`) at `SET_CHAN[212]` on scan + `110 ms` dwell. **Image 18** |
| **180** (T248, `0060`) | Draft (CI queued) | **`F9` RTS threshold:** `set_wiphy_params` via `0x0478` (`1..2347` or off, stacks on `0058`+`0059`). **Image 18** |
| **181** (T249) | Draft (CI running) | **`F4` auto-channel:** opt-in `/usr/sbin/i29-auto-channel` (non-DFS, hysteresis, client/clock guards, `5/5` tests). **Image 18** |
| **182** (T250) | Draft (CI running) | **`W12` prep:** `/usr/sbin/i29-mode` AP/client switcher w/ `iw phy` STA cap guard (`4/4` tests). **Image 18** |
| **183** (T251) | Draft (CI running) | **Simulator stress:** `restarts.py` `tx_frames` arg + `100`-restart matrix (`32`/`8192`). **Image 18** |
| **184**–**185** (T252–T253) | Draft (CI running) | Hardened UI upgrade (`flock`, `MemAvailable`, symlink reject, `i29-state`, `#reconn-banner`, `7/7`) + `rpcd`/ACLs/`97-i29-schedules` crons (`F11`/`F9`/`W12`). **Image 18** |
| **162** (T226, T229) | Draft | Scan neighbour beacons (`W24`). **Image 18** |
| **134** (T199) | Draft | After a good night with the seven switches. `gro` stays off |

**Prioritized image 18 backlog:** see [`PLAN.md#image-18-backlog`](PLAN.md#image-18-backlog) (`D16` → `E82`/`D13` → `umt_sw` / `UMT HW` → `FID-per-VLAN` → `W24`/`F11`/`F4` → `wpa_supplicant` + C consolidation → `T232`/`uhttpd`/Eco/UI tweaks). **Do not re-disassemble stock modules** (`mtlk.ko`, `dc_mode-hw.ko`, `ppa_api.ko`, `guest-isolate.ko`, `hw_tcp_litepath.ko`, `/etc/sysctl.conf`): all useful factual findings are already recorded in [`HARDWARE_MAX_6.12.md`](reference/HARDWARE_MAX_6.12.md#stock-firmware-interoperability-findings-mtlkko-dmesg_60stxt-i29dts-2026-12-27) (`ep_bit=1` / `0x0800` on `radio0`, `UMT HW` via `mcpy`, `ltq_dma_chan_off` → `ltq_umt_enable(0)` → `cbm_port_quick_reset` order, `tx_ring_size=4096` / `2048` DMA1-Tx buffers, scan `0x403`/`0x40b` `216 B`/`0x40c`).

**Then, in this order, each installation with the maintainer's word for that commit:**

1. The 9 h of `night.sh` on `d143147`, until about 18:11: read the log, write the result.
2. The seven switches again, with `night.sh start`, and **a whole night**, with the maintainer's word.
3. PR 134 and 170 merged: the **final image 17**. The [long runs](guides/I29_TRIALS.md#the-long-runs) start, four to five days.
4. With a phone, when nothing is being watched: a guest (E45, **after `D16` fix**), the read-only account (`E76` 20m screen-off already passed on `d143147`).

A line of the plan is taken when a branch with its number exists on `origin`. A47 waits for the maintainer's word. Nobody starts what is [after the release](PLAN.md#after-the-release).

**With the router**, by the [rules of the trials](guides/I29_TRIALS.md#rules): the order above, then [stage 1a](PLAN.md#stage-1a-image-15-what-image-16-waits-for), and between two of its lines one of [stage 1b](PLAN.md#stage-1b-each-function-once-on-image-15-or-16). `short_path` stays at 0, but for the day of D14. Before `path_load.sh` or `wifi_down.sh`, write `off` to `right_auto` ([why](reference/HW_BRIDGE_OFFLOAD_6.12.md#then-right_auto), T197).

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread`, `short_path` 1 and 2, `dc_mcast_fair`, RTS/CTS and the fall of the rates near the i29 bring nothing.

## Numbers

Branches start from `dev`. Next free: task T254 (T196 to T253 are taken), Wi-Fi patch `0061` (`0058`=#179, `0059`=#176, `0060`=#180), packet path patch `0029` (`0027`=#169, `0028`=#172), trial E84, lines W25 and S18 (`S17` is `umt_sw`).
