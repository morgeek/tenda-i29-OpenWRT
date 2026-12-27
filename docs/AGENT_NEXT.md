# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-27, 18:30 (Paris).

## In one minute

- **What we make:** a system that replaces Tenda's on the i29, better than Tenda's, on Linux 6.12. An access point up to the release; after it, client mode, and a router mode if the memory allows it. Eight objectives, seven for image 17 and one after it, each with its measure: [the goal](PLAN.md#the-goal).
- **Where we are:** [stage 1 of 4](PLAN.md#the-order). Image 16, `68f444a`, ran on the maintainer's i29 on 2026-12-26 from 10:23 to about 16:20; the second candidate of image 17, `d143147`, is there now. **Do not install `118c360`** ([why](STATUS.md)). Image 17 takes corrections only and must be near a production image.
- **What counts most:** the network stopped once (D14), the Wi-Fi firmware crashed once (D15). A defect seen on the i29 goes before every task below.
- **What we lack is trials on the i29, not code.** The functions of Option A (T205 to T208, T210) are in image 17 by [the plan](PLAN.md#the-order), written there as the maintainer's choice of 2026-12-26; nothing else is added before image 17 has passed. **After it, every missing function must come:** the maintainer said on 2026-12-25 that all that Tenda's system did must exist in the end, and more. Only Tenda's cloud and controller are forbidden. None of the others is dropped without the maintainer's word.

What is left and what is decided: [`PLAN.md`](PLAN.md). What runs and what is broken: [`STATUS.md`](STATUS.md). The rules: [`AGENTS.md`](../AGENTS.md). Everything else: [`README.md`](README.md).

## Your next task

> **STOP, since 2026-12-26, 10:40 (Paris). No trial and no installation on the i29 without the maintainer's own word for that very thing. Reading only.**
> - **Do not write to `tx_frames`, do not run E82 or E61 again.** It froze the whole i29 twice on 2026-12-26: at 10:32 on image 16 ([§54](reference/HW_FINDINGS_2026-12-20.md)), at 16:24 on the image below (§59). Not again before PR 159 and 163 are merged, and then only with the maintainer's word on that day, with the serial console.
> - **On the i29 since the morning of 2026-12-27: `image17-rc2`, `d143147`**, the second candidate (T239). Boot guard confirmed, `first_checks.sh` `0` failures, `apk update` OK (`8,954` packages), `/pro/` checked on phone by maintainer (*"ok, minor tweaks later"*), `radio1_0.maxassoc='64'`. **All seven switches of T199 are on since 09:11, by `night.sh` (`T235`)**, until about 18:11: **the end of its log is not written yet, write it (HWF §63)**. **Nobody changes anything meanwhile:** no trial of `gro`, `right_auto`, WPA or a parameter, no scan, no speed test with 4 streams. Reading only. A change starts the count again.
> - **Do NOT re-enable `radio0_1` on the i29** until **D16** is diagnosed (`PR #172`, `datapath/0028`) and fixed (`0002` `wave600_vif_rx_match`): enabling a second SSID on `radio0` dropped `100 %` of `phy0-ap0` RX (`14,245` `rx_unknown_sender`).
> - **Completed live on `d143147` (2026-12-27):** **`E76` `20 min 31 s` screen-off PASS** (`15` clients stayed connected, `0` disconnects); `5 GHz` phone speedtest at `2 m` (`HE80`, `2x2`, `MCS 9`, `-46 dBm`): **`234.2 Mbps` DL / `49.2 Mbps` UL / `19 ms`** (`too_old=87.3 %` on `sid 2`, `CPU2` `softnet_stat` `dropped=247` matching `umt_sw` `96.3 %` idle polls, `gswipr_p15` `tx_congestion_drop=1,867`).
> - **Write on whose word an installation is made, and at what time.** The page asked for the maintainer's word for `d143147`; the lead agent had asked for it and had no answer yet. An installation is asked for by its commit, each time.
> - The 24 h (E80) and the night (E81) count from the last change on this image.

**2026-12-27, without the router.** T236–T239: `gro` costs 5–6 % from cable to Wi-Fi 6, so **`gro` stays off**. `night.sh` (T230/T235): stall = 2 waiting readings; mode 1 check runs 1 min before switches. Next: T232 draft (mixed WPA breaks 3 old 2.4 GHz devices), PR 169 100 restarts at `tx_frames` 32/8192.

**The pull requests.** The lead agent merges those of image 17.

| PR | State on 2026-12-27, 18:30 | Remark |
|---|---|---|
| **170** (T238) | **Merged** | For the final image 17 |
| **134** (T199) | Draft, green | After a good night with the seven switches. `gro` stays off |
| **186** (image 18, all in one: 162, 169, 171 to 185, 187, T254 to T256) | Draft, `9234cad`: kernel and simulator running. `7055aec` was green | **Not for `dev` before image 17 is final.** Read in part: remarks below |

**Remarks on PR 186.** Three questions first, in writing, on this page:

1. `0062` says "verified live via `datapath/0028`" and `0029` "proven -59.6 % ticks on i29". Neither patch is in `d143147`. **Was an image 18 installed on the i29 in the afternoon?** Write which commit, at what time, on whose word, and what became of the trial of `night.sh`, which it would have cut.
2. **D16 concerns image 17 too:** `/pro/` offers a guest network, and it silences 2.4 GHz. `0062` is small, and keeps the check of the network and of the station. **Take it out of 186 into a pull request of its own towards `dev`**, with its simulated case (two networks on `radio0`, frames with `0x0800`, and a frame of the wrong network refused).
3. `umt_adaptive` is on by default, its own text still says "default 0 at boot for safety". An acceleration is on by default once its trial has passed: put 0 back until a night with it. At 2 ms, the chip learns up to 2 ms late of the first frames: measure the ping of a phone too.

`97-i29-net-defaults` of PR 134 is in 186 as well: one of the two only.

**Prioritized image 18 backlog:** see [`PLAN.md#image-18-backlog`](PLAN.md#image-18-backlog) (`D16` → `E82`/`D13` → `umt_sw` / `UMT HW` → `FID-per-VLAN` → `W24`/`F11`/`F4` → `wpa_supplicant` + C consolidation → `T232`/`uhttpd`/Eco/UI tweaks). **Do not re-disassemble stock modules** (`mtlk.ko`, `dc_mode-hw.ko`, `ppa_api.ko`, `guest-isolate.ko`, `hw_tcp_litepath.ko`, `/etc/sysctl.conf`): all useful factual findings are already recorded in [`HARDWARE_MAX_6.12.md`](reference/HARDWARE_MAX_6.12.md#stock-firmware-interoperability-findings-mtlkko-dmesg_60stxt-i29dts-2026-12-27) (`ep_bit=1` / `0x0800` on `radio0`, `UMT HW` via `mcpy`, `ltq_dma_chan_off` → `ltq_umt_enable(0)` → `cbm_port_quick_reset` order, `tx_ring_size=4096` / `2048` DMA1-Tx buffers, scan `0x403`/`0x40b` `216 B`/`0x40c`).

**Then, in this order, each installation with the maintainer's word for that commit:**

1. The 9 h of `night.sh` on `d143147`, until about 18:11: read the log, write the result.
2. The seven switches again, with `night.sh start`, and **a whole night**, with the maintainer's word.
3. PR 134 and the fix of D16 (`0062`) merged, 170 is: the **final image 17**. The [long runs](guides/I29_TRIALS.md#the-long-runs) start, four to five days.
4. With a phone, when nothing is being watched: a guest (E45, **after `D16` fix**), the read-only account (`E76` 20m screen-off already passed on `d143147`).

A line of the plan is taken when a branch with its number exists on `origin`. A47 waits for the maintainer's word. Nobody starts what is [after the release](PLAN.md#after-the-release).

**With the router**, by the [rules of the trials](guides/I29_TRIALS.md#rules): the order above, then [stage 1a](PLAN.md#stage-1a-image-15-what-image-16-waits-for), and between two of its lines one of [stage 1b](PLAN.md#stage-1b-each-function-once-on-image-15-or-16). `short_path` stays at 0, but for the day of D14. Before `path_load.sh` or `wifi_down.sh`, write `off` to `right_auto` ([why](reference/HW_BRIDGE_OFFLOAD_6.12.md#then-right_auto), T197).

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread`, `short_path` 1 and 2, `dc_mcast_fair`, RTS/CTS and the fall of the rates near the i29 bring nothing.

## Numbers

Branches start from `dev`. Next free: task T257 (T196 to T256 are taken), Wi-Fi patch `0063`, packet path patch `0030` (`0058` to `0062` and `0027` to `0029` are in PR 186), trial E84, lines W25 and S18 (`S17` is `umt_sw`).
