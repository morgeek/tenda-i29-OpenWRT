# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-30, 20:40 (Paris).

## In one minute

- **What we make:** a system that replaces Tenda's on the i29, better than Tenda's, on Linux 6.12 (OpenWrt 25.12). An access point up to the release; after it, client mode and router mode (experimental in `#wizard-open-btn`, F12). Eight objectives, each with its measure: [the goal](PLAN.md#the-goal).
- **Where we are:** **`v6.2` (`3af49a5`)** runs on the maintainer's i29 (with `/pro/` + `rpcd/i29pro` + 4 Lua modules hot-deployed through `v6.39` / `6d47d18`, including `setSsidEnabled`). `dev` is at **`6d47d18` (`v6.39`)**: Phase 1 JS modularization (`app.js` `5,790 → 3,534` L), Linux 4.9 retired (`0` `IS_STOCK`, tag `stock-4.9-final` at `90cd7ed`), Phase 2 Lua modules (`validators.lua`, `totp.lua`, `audit.lua`, `parsers.lua` — `rpcd/i29pro` `8,658 → 7,683` L, `174/200` locals), `README.md` dedup (`#225`), `f12_router_bench.sh` (`#226`), and global `apk` mirror fallback (`#227`, `#228`, `#235`, `#237`). `main` is frozen at `b819be5`. **Do not install `118c360`** ([why](STATUS.md)).
- **What counts most:** the 72 h of `v6.2`, the first image of the current `dev` on the i29, and T257 (rare `-71` buffer loss on Wi-Fi recovery). D7 and D11 to D17 are closed ([`STATUS.md`](STATUS.md#closed)); D7, D14 and D17 without a known cause: if one comes back, it is open again.
- **What we lack is trials on the i29, not code.** Twenty-two versions were merged on 2026-12-29 and none after `v6.3` has a trial written. After the release come the missing functions of Tenda's system (its cloud and controller stay forbidden).

What is left and what is decided: [`PLAN.md`](PLAN.md). What runs and what is broken: [`STATUS.md`](STATUS.md). The rules: [`AGENTS.md`](../AGENTS.md). Everything else: [`README.md`](README.md).

## Your next task

> **STOP, since 2026-12-26, 10:40 (Paris). No trial and no installation on the i29 without the maintainer's own word for that very thing. Reading only.**
> - **On the i29:** `v6.2` (`3af49a5`) and the `/pro/` of `v6.3`. `sysupgrade` / `/pro/` updates of green CI images no longer require `J1`, but always need the maintainer's explicit word for that commit.
> - Nobody changes anything during a trial: no scan, no parameter, no speed test with 4 streams. A change starts the count again.
> - **D16 (`radio0_1`) is fixed by `0062`** (live on `v1.0.0-rc1`: `.152` + Internet + `block_lan=true` OK, `rx_unknown_sender=0`).
> - **Completed live on `d143147` (2026-12-27):** **`E76` `20 min 31 s` screen-off PASS** (`15` clients stayed connected, `0` disconnects); `5 GHz` phone speedtest at `2 m` (`HE80`, `2x2`, `MCS 9`, `-46 dBm`): **`234.2 Mbps` DL / `49.2 Mbps` UL / `19 ms`** (`too_old=87.3 %` on `sid 2`, `CPU2` `softnet_stat` `dropped=247` matching `umt_sw` `96.3 %` idle polls, `gswipr_p15` `tx_congestion_drop=1,867`).
> - **Write on whose word an installation is made, and at what time.** The page asked for the maintainer's word for `d143147`; the lead agent had asked for it and had no answer yet. An installation is asked for by its commit, each time.
> - The 24 h (E80) and the night (E81) start from zero on this image.

**The pull requests.** Through **`#238`** (`6d47d18`) are merged on `dev` (`#230` `setSsidEnabled`, `#231` docs, `#234` `totp.lua`, `#235`/`#237` `apk` mirrors, `#236` `audit.lua`, `#238` `parsers.lua`). **In flight:** `#239` (`nas_backup.lua`), `#240` (`overview.js`), `#241` (`restore_policy.lua`), `#242` (`validators.lua` +IPv6/SID), `#243` (`totp.lua` +gate/throttle). **Drafts:** `#232` (`W22`, full kernel + `wave600-mock` green) and `#233` (`T257`, `wave600-mock` green).

**What is asked first, in writing, in a new §65 of HWF** (the log stops at §64, image 18.1; nothing of `v6` is in it):

1. **The installation of `v6.2`:** the time, on whose word, and the start of the 72 h. Each `/pro/` sent since then, with its commit.
2. **The proof of what is marked done since `rc1`:** E45, E50, E73, E82, the second 2.4 GHz network at 93 / 133 Mb/s, `right_auto` on with the isolation.
3. **The speed of the phone:** 322 / 396 Mb/s on `v6.2`, against 516 / 319 on image 18.1. One run each: the same test three times tells whether the download is slower (T258).
4. **The isolation after a Wi-Fi reload:** a guest pings a machine of the home before and after (`#212`).
5. **The Eco schedule**, on by default from 23:00 to 07:00: speed and delay of the Wi-Fi during those hours.
6. **T257 is not done by a count:** its cause (`-71`, `ret=0`) stays open, P0.

**The release.** `v5.0.0` has no image. For `v6.0.0`: an image that ran on the i29 as it is, the list of its sources (`tools/make_release.py`), and the known limits in its text.

**Prioritized image 18 backlog:** see [`PLAN.md#image-18-backlog`](PLAN.md#image-18-backlog) (`D16` → `E82`/`D13` → `umt_sw` / `UMT HW` → `FID-per-VLAN` → `W24`/`F11`/`F4` → `wpa_supplicant` + C consolidation → `T232`/`uhttpd`/Eco/UI tweaks). **Do not re-disassemble stock modules** (`mtlk.ko`, `dc_mode-hw.ko`, `ppa_api.ko`, `guest-isolate.ko`, `hw_tcp_litepath.ko`, `/etc/sysctl.conf`): all useful factual findings are already recorded in [`HARDWARE_MAX_6.12.md`](reference/HARDWARE_MAX_6.12.md#stock-firmware-interoperability-findings-mtlkko-dmesg_60stxt-i29dts-2026-12-27) (`ep_bit=1` / `0x0800` on `radio0`, `UMT HW` via `mcpy`, `ltq_dma_chan_off` → `ltq_umt_enable(0)` → `cbm_port_quick_reset` order, `tx_ring_size=4096` / `2048` DMA1-Tx buffers, scan `0x403`/`0x40b` `216 B`/`0x40c`).

**Then, in this order, each installation with the maintainer's word for that commit:**

1. **`v6.2` stays, and nobody touches it: 24 h, then 72 h.** Sending `/pro/` files again and again during the count is a change: group them. A crash of the firmware is written and the count goes on; a stop of the network ends it.
2. **One image of `dev`,** with `#212`, proposed by its commit. No new function before it: it is the candidate of `v6.0.0`.
3. The [long runs](guides/I29_TRIALS.md#the-long-runs) on that one. Way back: `v6.2`, then `v1.0.0-rc1`.
4. T260 (update from `/pro/` with a way back) and what is left of T257, in draft pull requests.

A line of the plan is taken when a branch with its number exists on `origin`. A47 waits for the maintainer's word. Nobody starts what is [after the release](PLAN.md#after-the-release).

**With the router**, by the [rules of the trials](guides/I29_TRIALS.md#rules): the order above, then [stage 1a](PLAN.md#stage-1a-image-15-what-image-16-waits-for), and between two of its lines one of [stage 1b](PLAN.md#stage-1b-each-function-once-on-image-15-or-16). `short_path` stays at 0, but for the day of D14. Before `path_load.sh` or `wifi_down.sh`, write `off` to `right_auto` ([why](reference/HW_BRIDGE_OFFLOAD_6.12.md#then-right_auto), T197).

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread`, `short_path` 1 and 2, `dc_mcast_fair`, RTS/CTS and the fall of the rates near the i29 bring nothing.

## Numbers

Branches start from `dev`. Next free: task T262 (T196 to T261 are taken), Wi-Fi patch `0063`, packet path patch `0030`, trial E85, lines W25 and S18 (`S17` is `umt_sw`).
