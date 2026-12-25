# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-25, 19:25 (Paris).

## In one minute

- **What we make:** a system that replaces Tenda's on the i29, better than Tenda's, on Linux 6.12. Access point only.
- **Where it stands:** it runs on the maintainer's i29 every day (image 15 since 2026-12-25). Once, the whole network stopped (D14, image 13); once, the Wi-Fi firmware crashed (D15, image 14; image 15 has the correction). **Nothing counts more than these two.**
- **What waits:** most of what is written waits for a trial on the i29, not for more code. Image 15 is closed. Image 16, the last one with something new, holds T170 to T189: nothing planned for it is left to write. It waits for a green build (the one of `2be8443` stopped at the simulated Wi-Fi chip: three functions of T187 were missing in its stand-in for the switch, corrected), for what image 15 teaches, and for the maintainer.

| You want | Read |
|---|---|
| What is left, in what order, what is decided | [`PLAN.md`](PLAN.md) |
| What is proven, what is broken | [`STATUS.md`](STATUS.md) |
| The rules, and how a piece of work is finished | [`AGENTS.md`](../AGENTS.md) |
| Everything else | [`README.md`](README.md), the index |

## Branches

T170 to T181 are merged in `dev` (pull requests 123 and 124), and so is this new order of the documents (T182, pull request 125). Do not push their branches again: a correction goes on a new branch.

**Start from `dev`.** Merged too: T183 to T189 (pull requests 126 to 128, and four merges). Next free numbers: T191, Wi-Fi patch `0055`, packet path patch `0026`, trial E84, lines W22 and S17.

## Your next task

**Agents without the router**, in this order. Image 16 is closed to anything new, and image 17 takes corrections only, so what makes a version for others comes first. The lines are in [the plan](PLAN.md#without-the-router):

1. **G5**: one commit built here and by the CI, the same bytes (T190, taken).
2. **A16, G7**: an image that others can install, with its source, its licences and its guides, and no file of Tenda's. The only P1 line that needs neither the router nor the maintainer.
3. **A46**, then **B2**: the CI refuses an image that is too large, and runs the last tests that are still by hand.
4. **W20**: the written opinion only.

**A defect that a trial on the i29 shows goes before all of these.** A47 waits for the maintainer's word. F1 to F7, W11 and S9 are for after image 17: do not start them. A line is taken when a branch with its number exists on `origin`.

**The session that has the router**, one change at a time:

1. The watch of image 14 is over ([§43](reference/HW_FINDINGS_2026-12-20.md)). The [readings of D14](reference/NETWORK_STOP_2026-12-23.md#on-the-i29-in-this-order).
2. The [figures of image 14](guides/TRIAL_15_SWITCHES.md#before-the-installation-on-image-14), which image 15 is compared with.
3. Image 15 is installed since 2026-12-25, 09:22, and [its switches](guides/TRIAL_15_SWITCHES.md) were tried the same morning ([§45](reference/HW_FINDINGS_2026-12-20.md)): `right_fdb` gives 940 Mb/s between the sockets without the processor. `right_auto` works too ([§46](reference/HW_FINDINGS_2026-12-20.md)) and stays on for the night of 2026-12-25, with a guard. Then: the night's count of the drops of `lan0`.
4. Between two of these steps, the other lines of [On the i29](PLAN.md#on-the-i29-with-image-14). `short_path` stays at 0 until step 1 is over.

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread` and `short_path` 1 and 2 bring nothing.
