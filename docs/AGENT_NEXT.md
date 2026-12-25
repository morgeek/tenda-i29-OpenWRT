# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-25, 02:30 (Paris).

## In one minute

- **What we make:** a system that replaces Tenda's on the i29, better than Tenda's, on Linux 6.12. Access point only.
- **Where it stands:** it runs on the maintainer's i29 every day (image 14). Once, the whole network stopped (D14); once, the Wi-Fi firmware crashed (D15, corrected, not installed yet). **Nothing counts more than these two.**
- **What waits:** most of what is written waits for a trial on the i29, not for more code. Image 15 is closed. The image after it holds T170 to T181.

| You want | Read |
|---|---|
| What is left, in what order, what is decided | [`PLAN.md`](PLAN.md) |
| What is proven, what is broken | [`STATUS.md`](STATUS.md) |
| The rules, and how a piece of work is finished | [`AGENTS.md`](../AGENTS.md) |
| Everything else | [`README.md`](README.md), the index |

## Branches

| Branch | State |
|---|---|
| `agent/T180-screenshots` (pull request 123), `agent/T181-random-addresses` (124) | Delivered, read by the lead, in their tests. Do not push them again: a correction goes on a new branch |
| `agent/T182-one-clear-project` | This new order of the documents, on top of both |

**Start from `agent/T182-one-clear-project` until it is merged, then from `dev`.** Next free numbers: T183, Wi-Fi patch `0053`, packet path patch `0025`, trial E79.

## Your next task

**Agents without the router:** nothing is reserved. Take the first free line of [Without the router](PLAN.md#without-the-router) in the plan. A line is taken when a branch with its number exists on `origin`.

**The session that has the router**, one change at a time:

1. The end of the watch of image 14 (2026-12-25, 07:50), then the [readings of D14](reference/NETWORK_STOP_2026-12-23.md#on-the-i29-in-this-order).
2. The [figures of image 14](guides/TRIAL_15_SWITCHES.md#before-the-installation-on-image-14), which image 15 is compared with.
3. Image 15, completed with the Wi-Fi files (C1), then [its switches, then the accelerations](guides/TRIAL_15_SWITCHES.md).
4. Between two of these steps, the other lines of [On the i29](PLAN.md#on-the-i29-with-image-14). `short_path` stays at 0 until step 1 is over.

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread` and `short_path` 1 and 2 bring nothing.
