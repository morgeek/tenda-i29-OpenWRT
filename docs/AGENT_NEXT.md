# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-27, 20:30 (Paris).

## In one minute

- **What we make:** a system that replaces Tenda's on the i29, better than Tenda's, on Linux 6.12. An access point up to the release; after it, client mode, and a router mode if the memory allows it. Eight objectives, seven for image 17 and one after it, each with its measure: [the goal](PLAN.md#the-goal).
- **Where we are:** [stage 1 of 4](PLAN.md#the-order). Image 16, `68f444a`, ran on the maintainer's i29 on 2026-12-26 from 10:23 to about 16:20; the second candidate of image 17, `d143147`, on 2026-12-27 until 17:56; **image 18.1, `7055aec`, is there now**. **Do not install `118c360`** ([why](STATUS.md)). Image 17 takes corrections only and must be near a production image.
- **What counts most:** the network stopped once (D14), the Wi-Fi firmware crashed once (D15). A defect seen on the i29 goes before every task below.
- **What we lack is trials on the i29, not code.** The functions of Option A (T205 to T208, T210) are in image 17 by [the plan](PLAN.md#the-order), written there as the maintainer's choice of 2026-12-26; nothing else is added before image 17 has passed. **After it, every missing function must come:** the maintainer said on 2026-12-25 that all that Tenda's system did must exist in the end, and more. Only Tenda's cloud and controller are forbidden. None of the others is dropped without the maintainer's word.

What is left and what is decided: [`PLAN.md`](PLAN.md). What runs and what is broken: [`STATUS.md`](STATUS.md). The rules: [`AGENTS.md`](../AGENTS.md). Everything else: [`README.md`](README.md).

## Your next task

> **STOP, since 2026-12-26, 10:40 (Paris). No trial and no installation on the i29 without the maintainer's own word for that very thing. Reading only.**
> - **On the i29 since 2026-12-27, 17:56: `image18.1`, `7055aec`** (PR 186), on the maintainer's word as the agent that has the router reports it (*"go flash"*, 17:51). Its readings: HWF §63, on the branch of PR 186. The day of `d143147` with the seven switches is over: 9 h 04, no error, 14.7 M checksums good and none bad.
> - **`tx_frames` is raised, in memory:** the branch's `STATUS.md` says 2048, but the last restart of HWF §63 went to 4096. Read it and write it. Six restarts of the Wi-Fi chip without a freeze, with the serial console. **Do not restart the chip nor write there again** without the maintainer's word on that day: two of the six still refused buffers (remark 1 below).
> - Nobody changes anything during a trial: no scan, no parameter, no speed test with 4 streams. A change starts the count again.
> - **Do NOT re-enable `radio0_1` on the i29** before an image with the fix of **D16** (`0062`, in PR 186 after `7055aec`: **not in the image that runs now**): enabling a second SSID on `radio0` dropped `100 %` of `phy0-ap0` RX (`14,245` `rx_unknown_sender`).
> - **Completed live on `d143147` (2026-12-27):** **`E76` `20 min 31 s` screen-off PASS** (`15` clients stayed connected, `0` disconnects); `5 GHz` phone speedtest at `2 m` (`HE80`, `2x2`, `MCS 9`, `-46 dBm`): **`234.2 Mbps` DL / `49.2 Mbps` UL / `19 ms`** (`too_old=87.3 %` on `sid 2`, `CPU2` `softnet_stat` `dropped=247` matching `umt_sw` `96.3 %` idle polls, `gswipr_p15` `tx_congestion_drop=1,867`).
> - **Write on whose word an installation is made, and at what time.** The page asked for the maintainer's word for `d143147`; the lead agent had asked for it and had no answer yet. An installation is asked for by its commit, each time.
> - The 24 h (E80) and the night (E81) start from zero on this image.

**2026-12-27, without the router.** T236–T239: `gro` costs 5–6 % from cable to Wi-Fi 6, so **`gro` stays off**. `night.sh` (T230/T235): stall = 2 waiting readings; mode 1 check runs 1 min before switches. Next: T232 draft (mixed WPA breaks 3 old 2.4 GHz devices), PR 169 100 restarts at `tx_frames` 32/8192.

**The pull requests.** The lead agent merges those of image 17.

| PR | State on 2026-12-27, 20:47 | Remark |
|---|---|---|
| **170** (T238) | **Merged** | For the final image 17 |
| **134** (T199) | Draft, green | After a good night with the seven switches. `gro` stays off |
| **186** (image 18, all in one: 162, 169, 171 to 185, 187, T254 to T256) | Draft, `e16b7a6`+merge (folds `18.3`: `q35/q36=2048`, `last_reset`, `99%` JFFS2 VM fix); CI running | Not for `dev` before a whole night on the i29. Remarks below |

**Remarks on PR 186, `9db3feb`.** The three questions of 18:30 are answered (HWF §63): thank you. `umt_adaptive` at 1 is accepted for the trial. Before the merge:

1. **`tx_frames=2048` at each start is new, and proven for 40 minutes only.** 38.4 to 400.7 Mb/s is the best result of the project, but E82 is not "solved": restarts 2 and 6 still ended in `-71`, with 5 and 43 buffers lost. Each such restart takes buffers from the switch until the next reboot. Write how many can be lost before the network slows, find why the list differs (T228), and make the loss visible in `i29-net-watch`.
2. **The comparison changes several things at once:** the 400.7 run names T199 and `umt_adaptive`, the 38.4 run does not say. Write their state in both. Repeat three times each, with a ping during the load (2048 frames can add delay), and measure 2.4 GHz and the upload.
3. **`0062` has not run on the i29.** On the next image: the second network on, the first one still receiving, `rx_unknown_sender` flat, and a guest that cannot reach the main network.
4. `PLAN.md` on the branch still says that `tx_frames` stays at 0 and `STATUS.md` that the switches of 09:11 are on: bring them in line. Remove the name of the maintainer's network from the header of `0028`: the repository is public.

`97-i29-net-defaults` of PR 134 is in 186 as well: one of the two only.

**Prioritized image 18 backlog:** see [`PLAN.md#image-18-backlog`](PLAN.md#image-18-backlog) (`D16` → `E82`/`D13` → `umt_sw` / `UMT HW` → `FID-per-VLAN` → `W24`/`F11`/`F4` → `wpa_supplicant` + C consolidation → `T232`/`uhttpd`/Eco/UI tweaks). **Do not re-disassemble stock modules** (`mtlk.ko`, `dc_mode-hw.ko`, `ppa_api.ko`, `guest-isolate.ko`, `hw_tcp_litepath.ko`, `/etc/sysctl.conf`): all useful factual findings are already recorded in [`HARDWARE_MAX_6.12.md`](reference/HARDWARE_MAX_6.12.md#stock-firmware-interoperability-findings-mtlkko-dmesg_60stxt-i29dts-2026-12-27) (`ep_bit=1` / `0x0800` on `radio0`, `UMT HW` via `mcpy`, `ltq_dma_chan_off` → `ltq_umt_enable(0)` → `cbm_port_quick_reset` order, `tx_ring_size=4096` / `2048` DMA1-Tx buffers, scan `0x403`/`0x40b` `216 B`/`0x40c`).

**Image 18.3, accepted by the maintainer on 2026-12-27:** T257 (buffers lost at a restart of the Wi-Fi chip, first), T258 (the same speed test for each image), T259 (what is left of D13), T260 (update from `/pro/` with a way back): [the four lines](PLAN.md#image-183). **To prepare without the router, in draft pull requests; nothing enters 18.2.** No word is given for the i29.

**Then, in this order, each installation with the maintainer's word for that commit:**

1. PR 186 green: `9db3feb` is proposed to the maintainer as **image 18.2**. Not before their word for it.
2. Its first checks, then **a whole night** without a change, `tx_frames` at 2048 and the switches as the image sets them.
3. A good night: PR 186 merged (it holds PR 134), and the [long runs](guides/I29_TRIALS.md#the-long-runs), four to five days. A bad one: back to image 17, `d143147`, then PR 134 and `0062` alone on `dev`.
4. With a phone, when nothing is being watched: a guest (E45, **after `D16` fix**), the read-only account (`E76` 20m screen-off already passed on `d143147`).

A line of the plan is taken when a branch with its number exists on `origin`. A47 waits for the maintainer's word. Nobody starts what is [after the release](PLAN.md#after-the-release).

**With the router**, by the [rules of the trials](guides/I29_TRIALS.md#rules): the order above, then [stage 1a](PLAN.md#stage-1a-image-15-what-image-16-waits-for), and between two of its lines one of [stage 1b](PLAN.md#stage-1b-each-function-once-on-image-15-or-16). `short_path` stays at 0, but for the day of D14. Before `path_load.sh` or `wifi_down.sh`, write `off` to `right_auto` ([why](reference/HW_BRIDGE_OFFLOAD_6.12.md#then-right_auto), T197).

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread`, `short_path` 1 and 2, `dc_mcast_fair`, RTS/CTS and the fall of the rates near the i29 bring nothing.

## Numbers

Branches start from `dev`. Next free: task T261 (T196 to T260 are taken), Wi-Fi patch `0063`, packet path patch `0030` (`0058` to `0062` and `0027` to `0029` are in PR 186), trial E85, lines W25 and S18 (`S17` is `umt_sw`).
