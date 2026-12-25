# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-25, 04:00 (Paris).

## In one minute

- **What we make:** a system that replaces Tenda's on the i29, better than Tenda's, on Linux 6.12. Access point only.
- **Where it stands:** it runs on the maintainer's i29 every day (image 14). Once, the whole network stopped (D14); once, the Wi-Fi firmware crashed (D15, corrected, not installed yet). **Nothing counts more than these two.**
- **What waits:** most of what is written waits for a trial on the i29, not for more code. Image 15 is closed. Image 16, the last one with something new, holds T170 to T184.

| You want | Read |
|---|---|
| What is left, in what order, what is decided | [`PLAN.md`](PLAN.md) |
| What is proven, what is broken | [`STATUS.md`](STATUS.md) |
| The rules, and how a piece of work is finished | [`AGENTS.md`](../AGENTS.md) |
| Everything else | [`README.md`](README.md), the index |

## Branches

T170 to T181 are merged in `dev` (pull requests 123 and 124), and so is this new order of the documents (T182, pull request 125). Do not push their branches again: a correction goes on a new branch.

**Start from `dev`.** T183 (`0053`, `0054`) and T184 (Linux 6.12.122, pull request 126) are merged too. T185 (a build that anybody can repeat) is merged. Taken: T186 (S16, trial E81), T187 (W21, trial E82, Wi-Fi patch `0055`), T188 (a test of the CI). Next free numbers: T189, Wi-Fi patch `0056`, packet path patch `0025`, trial E83, lines W22 and S17.

## Your next task

**Agents without the router:** first **W21, step 2**: patch `0055`, the number of frames that the Wi-Fi chip may keep, off by default, for image 16, with the packet buffers given back at each restart of the chip ([the plan](reference/WIFI_LOCAL_DOWNLOAD_6.12.md#the-plan-full-speed-on-both-bands-without-loss)). Then the first free line of [Without the router](PLAN.md#without-the-router) in the plan. A line is taken when a branch with its number exists on `origin`.

**The session that has the router**, one change at a time:

1. The watch of image 14 is over ([§43](reference/HW_FINDINGS_2026-12-20.md)). The [readings of D14](reference/NETWORK_STOP_2026-12-23.md#on-the-i29-in-this-order).
2. The [figures of image 14](guides/TRIAL_15_SWITCHES.md#before-the-installation-on-image-14), which image 15 is compared with.
3. Image 15 is installed since 2026-12-25, 09:22, and [its switches](guides/TRIAL_15_SWITCHES.md) were tried the same morning ([§45](reference/HW_FINDINGS_2026-12-20.md)): `right_fdb` gives 940 Mb/s between the sockets without the processor. `right_auto` works too ([§46](reference/HW_FINDINGS_2026-12-20.md)) and stays on for the night of 2026-12-25, with a guard. Then: the night's count of the drops of `lan0`.
4. Between two of these steps, the other lines of [On the i29](PLAN.md#on-the-i29-with-image-14). `short_path` stays at 0 until step 1 is over.

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread` and `short_path` 1 and 2 bring nothing.
