# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-26, 08:05 (Paris).

## In one minute

- **What we make:** a system that replaces Tenda's on the i29, better than Tenda's, on Linux 6.12. An access point up to the release; after it, client mode, and a router mode if the memory allows it. Eight objectives, seven for image 17 and one after it, each with its measure: [the goal](PLAN.md#the-goal).
- **Where we are:** [stage 1 of 4](PLAN.md#the-order). Image 15 is on the maintainer's i29 and is being read. Image 16 is `68f444a`, with the corrections of T197; it is being built, is closed to anything new, and is not installed. **Do not install `118c360`** ([why](STATUS.md)). Image 17 takes corrections only and must be near a production image.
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

1. The night of `right_auto` is read: 17 h 36 without a fault ([§47](reference/HW_FINDINGS_2026-12-20.md)). It stays on, with its guard. E4 is done (§48): the frames are lost after the output queue of the Wi-Fi. Next: E43, the statistics of the chip (W21). It waits for the maintainer's word. `echo off` to `right_auto` before
   `path_load.sh` or `wifi_down.sh` ([why](reference/HW_BRIDGE_OFFLOAD_6.12.md#then-right_auto), T197).
2. The other lines of [stage 1a](PLAN.md#stage-1a-image-15-what-image-16-waits-for), in their order.
3. Between two of them, a line of [stage 1b](PLAN.md#stage-1b-each-function-once-on-image-15-or-16). `short_path` stays at 0, but for the day of D14.

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread`, `short_path` 1 and 2, `dc_mcast_fair`, RTS/CTS and the fall of the rates near the i29 bring nothing.

## Numbers

Branches start from `dev`. Next free: task T198 (T196 and T197 are taken), Wi-Fi patch `0057`, packet path patch `0027`, trial E84, lines W23 and S17.
