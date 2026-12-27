# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-27, 21:45 (Paris).

## In one minute

- **What we make:** a system that replaces Tenda's on the i29, better than Tenda's, on Linux 6.12. An access point up to the release; after it, client mode, and a router mode if the memory allows it. Eight objectives, seven for image 17 and one after it, each with its measure: [the goal](PLAN.md#the-goal).
- **Where we are:** [stage 1 of 4](PLAN.md#the-order). Image 16, `68f444a`, ran on the maintainer's i29 on 2026-12-26 from 10:23 to about 16:20; the second candidate of image 17, `d143147`, on 2026-12-27 until 17:56; **image 18.1, `7055aec`, is there now**. **Do not install `118c360`** ([why](STATUS.md)). Image 17 takes corrections only and must be near a production image.
- **What counts most:** the network stopped once (D14), the Wi-Fi firmware crashed once (D15). A defect seen on the i29 goes before every task below.
- **What we lack is trials on the i29, not code.** The functions of Option A (T205 to T208, T210) are in image 17 by [the plan](PLAN.md#the-order), written there as the maintainer's choice of 2026-12-26; nothing else is added before image 17 has passed. **After it, every missing function must come:** the maintainer said on 2026-12-25 that all that Tenda's system did must exist in the end, and more. Only Tenda's cloud and controller are forbidden. None of the others is dropped without the maintainer's word.

What is left and what is decided: [`PLAN.md`](PLAN.md). What runs and what is broken: [`STATUS.md`](STATUS.md). The rules: [`AGENTS.md`](../AGENTS.md). Everything else: [`README.md`](README.md).

## Your next task

> **STOP, since 2026-12-26, 10:40 (Paris). No trial and no installation on the i29 without the maintainer's own word for that very thing. Reading only.**
> - **On the i29 since 2026-12-27, 17:56: `image18.1`, `7055aec`** (PR 186), on the maintainer's word as the agent that has the router reports it (*"go flash"*, 17:51). Its readings: HWF §63, on the branch of PR 186. The day of `d143147` with the seven switches is over: 9 h 04, no error, 14.7 M checksums good and none bad.
> - **`tx_frames` is at 2048, `q35` and `q36` at 2048, in memory** (HWF §64). Six restarts of the Wi-Fi chip without a freeze, two of them with buffers lost. **Do not restart the chip nor write there again** without the maintainer's word on that day.
> - Nobody changes anything during a trial: no scan, no parameter, no speed test with 4 streams. A change starts the count again.
> - **Do NOT re-enable `radio0_1` on the i29** before an image with the fix of **D16** (`0062`, in PR 186 after `7055aec`: **not in the image that runs now**): enabling a second SSID on `radio0` dropped `100 %` of `phy0-ap0` RX (`14,245` `rx_unknown_sender`).
> - **Completed live on `d143147` (2026-12-27):** **`E76` `20 min 31 s` screen-off PASS** (`15` clients stayed connected, `0` disconnects); `5 GHz` phone speedtest at `2 m` (`HE80`, `2x2`, `MCS 9`, `-46 dBm`): **`234.2 Mbps` DL / `49.2 Mbps` UL / `19 ms`** (`too_old=87.3 %` on `sid 2`, `CPU2` `softnet_stat` `dropped=247` matching `umt_sw` `96.3 %` idle polls, `gswipr_p15` `tx_congestion_drop=1,867`).
> - **Write on whose word an installation is made, and at what time.** The page asked for the maintainer's word for `d143147`; the lead agent had asked for it and had no answer yet. An installation is asked for by its commit, each time.
> - The 24 h (E80) and the night (E81) start from zero on this image.

**The pull requests.** The lead agent merges those of image 17.

| PR | State on 2026-12-27, 21:45 | Remark |
|---|---|---|
| **170** (T238) | **Merged** | For the final image 17 |
| **134** (T199) | Draft, green | After a good night with the seven switches. `gro` stays off |
| **186** (image 18, all in one: 162, 169, 171 to 185, 187, T254 to T256) | Draft, `db6d62e`: checks and boot guard green, kernel and simulator running. `9db3feb` was red on one check of the virtual machine (`/overlay` at 99 %, not 100): the correction of the test is right, the write did fail | Not for `dev` before a whole night on the i29. Remarks below |

**Remarks on PR 186, `db6d62e`.** HWF §64 is read: 461 Mb/s from the cable to 5 GHz and a phone at 516 down and 319 up are the best results of the project. Before the merge:

1. **E82 is not closed** (T257): two restarts of six lost 5 and 43 buffers. Say how many can be lost before the network slows.
2. **Three times 2048 come from the same 9216 buffers of the switch** (`tx_frames`, `q35`, `q36`). Read the free ones at the worst moment, all clients busy, and a ping of a phone **during** the load: the 7.78 ms of §64 do not say if the network was busy. Long queues can add delay.
3. **The big gain is `tx_frames`** (38 to 425); the queues add about a tenth, in one run each. T258 repeats it.
4. **`0062` has not run on the i29**, only its two halves were seen by `0028`. On the next image: both 2.4 GHz networks receive, and a guest cannot reach the main one.
5. **`HE160` on channel 36 uses 52 to 64:** these channels need the maintainer's word (E66). Write whose word it was. It stays off by default.
6. **One meaning for "18.3":** T257 to T260, accepted by the maintainer. `db6d62e` has none of them: call it 18.2. The new pages of `/pro/` (UI v5) come after them, unless the maintainer says otherwise.

`97-i29-net-defaults` of PR 134 is in 186 as well: one of the two only.

**Prioritized image 18 backlog:** see [`PLAN.md#image-18-backlog`](PLAN.md#image-18-backlog) (`D16` → `E82`/`D13` → `umt_sw` / `UMT HW` → `FID-per-VLAN` → `W24`/`F11`/`F4` → `wpa_supplicant` + C consolidation → `T232`/`uhttpd`/Eco/UI tweaks). **Do not re-disassemble stock modules** (`mtlk.ko`, `dc_mode-hw.ko`, `ppa_api.ko`, `guest-isolate.ko`, `hw_tcp_litepath.ko`, `/etc/sysctl.conf`): all useful factual findings are already recorded in [`HARDWARE_MAX_6.12.md`](reference/HARDWARE_MAX_6.12.md#stock-firmware-interoperability-findings-mtlkko-dmesg_60stxt-i29dts-2026-12-27) (`ep_bit=1` / `0x0800` on `radio0`, `UMT HW` via `mcpy`, `ltq_dma_chan_off` → `ltq_umt_enable(0)` → `cbm_port_quick_reset` order, `tx_ring_size=4096` / `2048` DMA1-Tx buffers, scan `0x403`/`0x40b` `216 B`/`0x40c`).

**Image 18.3, accepted by the maintainer on 2026-12-27:** T257 (buffers lost at a restart of the Wi-Fi chip, first), T258 (the same speed test for each image), T259 (what is left of D13), T260 (update from `/pro/` with a way back): [the four lines](PLAN.md#image-183). **To prepare without the router, in draft pull requests; nothing enters 18.2.** No word is given for the i29.

**Then, in this order, each installation with the maintainer's word for that commit:**

1. **The night of 2026-12-27: image 18.1 as it is, nobody touches it.** Log from the evening to the morning: free buffers, memory, drops, crashes.
2. `db6d62e` all green, and the maintainer's word for it: installed, its first checks, then **a whole night** without a change.
3. A good night: PR 186 merged (it holds PR 134), and the [long runs](guides/I29_TRIALS.md#the-long-runs), four to five days. A bad one: back to image 17, `d143147`, then PR 134 and `0062` alone on `dev`.
4. With a phone, when nothing is being watched: a guest (E45, **after `D16` fix**), the read-only account (`E76` 20m screen-off already passed on `d143147`).

A line of the plan is taken when a branch with its number exists on `origin`. A47 waits for the maintainer's word. Nobody starts what is [after the release](PLAN.md#after-the-release).

**With the router**, by the [rules of the trials](guides/I29_TRIALS.md#rules): the order above, then [stage 1a](PLAN.md#stage-1a-image-15-what-image-16-waits-for), and between two of its lines one of [stage 1b](PLAN.md#stage-1b-each-function-once-on-image-15-or-16). `short_path` stays at 0, but for the day of D14. Before `path_load.sh` or `wifi_down.sh`, write `off` to `right_auto` ([why](reference/HW_BRIDGE_OFFLOAD_6.12.md#then-right_auto), T197).

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread`, `short_path` 1 and 2, `dc_mcast_fair`, RTS/CTS and the fall of the rates near the i29 bring nothing.

## Numbers

Branches start from `dev`. Next free: task T261 (T196 to T260 are taken), Wi-Fi patch `0063`, packet path patch `0030` (`0058` to `0062` and `0027` to `0029` are in PR 186), trial E85, lines W25 and S18 (`S17` is `umt_sw`).
