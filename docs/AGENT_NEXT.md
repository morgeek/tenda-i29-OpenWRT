# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-28, 11:00 (Paris).

## In one minute

- **What we make:** a system that replaces Tenda's on the i29, better than Tenda's, on Linux 6.12. An access point up to the release; after it, client mode, and a router mode if the memory allows it. Eight objectives, seven for image 17 and one after it, each with its measure: [the goal](PLAN.md#the-goal).
- **Where we are:** [stage 1 of 4](PLAN.md#the-order). Image 16, `68f444a`, ran on the maintainer's i29 on 2026-12-26 from 10:23 to about 16:20; the second candidate of image 17, `d143147`, on 2026-12-27 until 17:56; image 18.1, `7055aec`, until 23:22; `db6d62e` until about 03:24; **`v1.0.0-rc1`, `d29ba5c`, is there now**. **Do not install `118c360`** ([why](STATUS.md)). Image 17 takes corrections only and must be near a production image.
- **What counts most:** the network stopped once (D14), the Wi-Fi firmware crashed (D15, and **D17 on `db6d62e`**, the image before the one that runs). A defect seen on the i29 goes before every task below.
- **What we lack is trials on the i29, not code.** The functions of Option A (T205 to T208, T210) are in image 17 by [the plan](PLAN.md#the-order), written there as the maintainer's choice of 2026-12-26; nothing else is added before image 17 has passed. **After it, every missing function must come:** the maintainer said on 2026-12-25 that all that Tenda's system did must exist in the end, and more. Only Tenda's cloud and controller are forbidden. None of the others is dropped without the maintainer's word.

What is left and what is decided: [`PLAN.md`](PLAN.md). What runs and what is broken: [`STATUS.md`](STATUS.md). The rules: [`AGENTS.md`](../AGENTS.md). Everything else: [`README.md`](README.md).

## Your next task

> **STOP, since 2026-12-26, 10:40 (Paris). No trial and no installation on the i29 without the maintainer's own word for that very thing. Reading only.**
> - **On the i29 since 2026-12-28, 03:26: `v1.0.0-rc1`, `d29ba5c`.** `main` (`98ecbcf`) and `dev` hold PR 188 since 10:32: **newer than the i29**, and never run there. Restarts of the Wi-Fi chip and writes to `tx_frames`: only with the maintainer's word on that day. The serial console is unplugged.
> - Nobody changes anything during a trial: no scan, no parameter, no speed test with 4 streams. A change starts the count again.
> - **D16 (`radio0_1`) is fixed by `0062`** (live on `v1.0.0-rc1`: `.152` + Internet + `block_lan=true` OK, `rx_unknown_sender=0`).
> - **Completed live on `d143147` (2026-12-27):** **`E76` `20 min 31 s` screen-off PASS** (`15` clients stayed connected, `0` disconnects); `5 GHz` phone speedtest at `2 m` (`HE80`, `2x2`, `MCS 9`, `-46 dBm`): **`234.2 Mbps` DL / `49.2 Mbps` UL / `19 ms`** (`too_old=87.3 %` on `sid 2`, `CPU2` `softnet_stat` `dropped=247` matching `umt_sw` `96.3 %` idle polls, `gswipr_p15` `tx_congestion_drop=1,867`).
> - **Write on whose word an installation is made, and at what time.** The page asked for the maintainer's word for `d143147`; the lead agent had asked for it and had no answer yet. An installation is asked for by its commit, each time.
> - The 24 h (E80) and the night (E81) start from zero on this image.

**The pull requests.** None is open. PR 188 was merged on 2026-12-28 at 10:32 with two faults still in it, and `v5.0.0` was published at 10:33. To do, in one small pull request:

1. **The badge of `tx_frames`** is added to `ext-port-badges`, which no page has: it never shows. The element is `port-spd-badges`, emptied at each reading (`app.js`).
2. **The warning of lost buffers** can come back every half hour until the restart: say it once for each new count (`i29-health-guard.sh`).
3. **The release `v5.0.0`** has no image, so nobody can install it, and its run of checksums failed for that reason. Its text does not say that D14 and D17 are not explained, nor that the 72 h are not done, and it gives the functions of PR 188 as working. Test version or final version: the maintainer's choice.
4. **The proof of what is marked PASS** (E45, E50, E73, E82): the date, the image and the log, in HWF §65. E82 rests on one crash that came by itself. The "300 to 450 Mb/s" of Tenda in the README has no measure behind it.
5. **T257 is not done by a count:** its cause (`-71`, `ret=0`) stays open, P0.

**What is asked first, in writing, in HWF §65:**

1. **D17, before any new function.** The Wi-Fi firmware crashed by itself on `db6d62e` (5 GHz, line 1031), less than 45 minutes after the start. Write the full `MAC_EVENT_IND` lines, the time, and what was done just before: speed test, `phy0-ap1` switched, reload. The recovery is good (4.1 s, nothing lost), but a release waits for no crash (R5).
2. **The 4 h of `db6d62e`**, 23:22 to about 03:24, whose log in `/tmp` is lost if nobody copied it: crashes, `lost`, free buffers, memory. On the image that runs now, the drops of `lan0` go on (05:22, 11 s).
3. **The upload:** 76 Mb/s at 23:54, against 319 at 19:36 on image 18.1, the same phone and server. One run each: T258 tells whether it is the image.
4. **The buffers** (T257): `tx_frames`, `q35` and `q36` at 2048 share 9216. The free ones and a ping of a phone, both **during** a full load.
5. **`HE160` on channel 36 uses 52 to 64** (E66): on whose word. Off by default.
6. **The local-only network** (`local_only`): with `block_lan` on too, the rule for port 53 comes first and lets DNS out to any server on the Internet. Put the two local `drop` rules before it (not the `accept`, which would undo `block_lan`), and add the case to `guests612_it.sh`.

**Prioritized image 18 backlog:** see [`PLAN.md#image-18-backlog`](PLAN.md#image-18-backlog) (`D16` → `E82`/`D13` → `umt_sw` / `UMT HW` → `FID-per-VLAN` → `W24`/`F11`/`F4` → `wpa_supplicant` + C consolidation → `T232`/`uhttpd`/Eco/UI tweaks). **Do not re-disassemble stock modules** (`mtlk.ko`, `dc_mode-hw.ko`, `ppa_api.ko`, `guest-isolate.ko`, `hw_tcp_litepath.ko`, `/etc/sysctl.conf`): all useful factual findings are already recorded in [`HARDWARE_MAX_6.12.md`](reference/HARDWARE_MAX_6.12.md#stock-firmware-interoperability-findings-mtlkko-dmesg_60stxt-i29dts-2026-12-27) (`ep_bit=1` / `0x0800` on `radio0`, `UMT HW` via `mcpy`, `ltq_dma_chan_off` → `ltq_umt_enable(0)` → `cbm_port_quick_reset` order, `tx_ring_size=4096` / `2048` DMA1-Tx buffers, scan `0x403`/`0x40b` `216 B`/`0x40c`).

**The next image, accepted by the maintainer on 2026-12-27:** T257 (buffers lost at a restart of the Wi-Fi chip, first), T258 (the same speed test for each image), T259 (what is left of D13), T260 (update from `/pro/` with a way back): [the four lines](PLAN.md#image-183). UI v5 is in `dev`. **To prepare without the router, in draft pull requests.** No word is given for the i29.

**Then, in this order, each installation with the maintainer's word for that commit:**

1. **The image that runs stays, and nobody touches it: 24 h, then 72 h.** The count started at 03:26 on 2026-12-28. A crash of the firmware is written and the count goes on; a stop of the network ends it.
2. The next image is proposed by its commit once D17 is read and T257 is done. 
3. The [long runs](guides/I29_TRIALS.md#the-long-runs) on that one. Way back: `db6d62e`, `7055aec`, then image 17, `d143147`.
4. With a phone, when nothing is being watched: a guest (E45), the read-only account (`E76` 20m screen-off already passed on `d143147`).

A line of the plan is taken when a branch with its number exists on `origin`. A47 waits for the maintainer's word. Nobody starts what is [after the release](PLAN.md#after-the-release).

**With the router**, by the [rules of the trials](guides/I29_TRIALS.md#rules): the order above, then [stage 1a](PLAN.md#stage-1a-image-15-what-image-16-waits-for), and between two of its lines one of [stage 1b](PLAN.md#stage-1b-each-function-once-on-image-15-or-16). `short_path` stays at 0, but for the day of D14. Before `path_load.sh` or `wifi_down.sh`, write `off` to `right_auto` ([why](reference/HW_BRIDGE_OFFLOAD_6.12.md#then-right_auto), T197).

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread`, `short_path` 1 and 2, `dc_mcast_fair`, RTS/CTS and the fall of the rates near the i29 bring nothing.

## Numbers

Branches start from `dev`. Next free: task T261 (T196 to T260 are taken), Wi-Fi patch `0063`, packet path patch `0030`, trial E85, lines W25 and S18 (`S17` is `umt_sw`).
