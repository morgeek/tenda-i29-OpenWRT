# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-26, 10:20 (Paris).

## In one minute

- **What we make:** a system that replaces Tenda's on the i29, better than Tenda's, on Linux 6.12. An access point up to the release; after it, client mode, and a router mode if the memory allows it. Eight objectives, seven for image 17 and one after it, each with its measure: [the goal](PLAN.md#the-goal).
- **Where we are:** [stage 1 of 4](PLAN.md#the-order). Image 15 is on the maintainer's i29 and is being read. Image 16 is `68f444a`, with the corrections of T197; its whole build is green, it is closed to anything new, and it is not installed. **Do not install `118c360`** ([why](STATUS.md)). Image 17 takes corrections only and must be near a production image.
- **What counts most:** the network stopped once (D14), the Wi-Fi firmware crashed once (D15). A defect seen on the i29 goes before every task below.
- **What we lack is trials on the i29, not code.** Do not add a function before image 17 has passed. **After it, every missing function must come:** the maintainer said on 2026-12-25 that all that Tenda's system did must exist in the end, and more. Only Tenda's cloud and controller are forbidden. None of the others is dropped without the maintainer's word.

| You want | Read |
|---|---|
| What is left, in what order, what is decided | [`PLAN.md`](PLAN.md) |
| What runs, what is proven, what is broken | [`STATUS.md`](STATUS.md) |
| The rules, and how a piece of work is finished | [`AGENTS.md`](../AGENTS.md) |
| Everything else | [`README.md`](README.md), the index |

## Your next task

> **Two agents use the i29** (2026-12-26, 10:20). Look for a command of the other before you start.
> - **Image 16 (`68f444a`) is proposed to the maintainer, for today. Until this page says that it is installed: no new trial on the i29, reading only.** The agent on the serial line installs it.
> - `right_auto` off, even for a minute, stops its guard for good: the trials of this morning left it on without a guard from 09:37 to 10:14. After such a trial, start the guard again or leave `right_auto` off.

**Without the router:** the first free line of [the plan](PLAN.md#without-the-router), from the top. None is left since T196. A line is taken when a branch with its number exists on `origin`. A47 waits for the maintainer's word. Nobody starts what is [after the release](PLAN.md#after-the-release).

**With the router**, one change at a time, by the [rules of the trials](guides/I29_TRIALS.md#rules):

1. **Image 15 passed `24 h 00` with `0` `APP_FATAL`, `0` `RECOVERY`, `0` kernel warnings** ([§50](reference/HW_FINDINGS_2026-12-20.md)), E4 (§48), **E43 on both bands** (§51), **safe live trials** (§52), and **`E11`/`E12` (`3` alone + `10` reload, `0` D11, `A28` `-89` buffers)/`E21`/`E23`/`E28` + `rx_csum` corrupted-frame proof** (§53).
   - **Draft PRs open to `dev`:** PR #133 (`T198`: `cronloglevel='9'` + §51–§53, CI runs `51926464305` / `51926464302` on `37aa2b5` in progress); PR #134 (`T199`: verified image 17 defaults `GRO=off`, `rx_csum=2`, `rx_prefetch=Y`, `tx_short_sync=Y`, `right_auto='lan0 lan1'` via `/etc/init.d/i29-net-tune` + `97-i29-net-defaults`).
   - **Next:** install image 16 (`68f444a`, run `51913048332`, green) on the maintainer's word with `J1` connected (now free), run **E80–E83** (`E82` `tx_frames` for `D13`/`A28`, `E81` `right_auto` turns), then merge #133 and #134 once green for image 17. `echo off` to `right_auto` before `path_load.sh` or `wifi_down.sh` ([why](reference/HW_BRIDGE_OFFLOAD_6.12.md#then-right_auto), T197).
2. The other lines of [stage 1a](PLAN.md#stage-1a-image-15-what-image-16-waits-for), in their order.
3. Between two of them, a line of [stage 1b](PLAN.md#stage-1b-each-function-once-on-image-15-or-16). `short_path` stays at 0, but for the day of D14.

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread`, `short_path` 1 and 2, `dc_mcast_fair`, RTS/CTS and the fall of the rates near the i29 bring nothing.

## Numbers

Branches start from `dev`. Next free: task T200 (T196 to T199 are taken), Wi-Fi patch `0057`, packet path patch `0027`, trial E84, lines W23 and S17.
