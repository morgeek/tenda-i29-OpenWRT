# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-24, 00:25 (Paris). Rules of the repository: [`AGENTS.md`](../AGENTS.md).

## What changed on 2026-12-23

- **The old branches are merged, with their whole history, and deleted** (T66 to T124, T101 included; the [list](PARALLEL_WORK_2026-12-22.md)). Do not push them again: `agent/T101-follow-the-bridge`, sent again this morning at `99cff5e`, holds nothing that is not already merged. `git fetch --prune`, then start a new branch.
- **Four permanent branches:** `main` (code that ran on the i29), `dev` (the next image), `research` (ideas not chosen for an image), `legacy` (the 4.9 system). `dev` is the new name of `fix/audit-p0`, which no longer exists. Start from `dev`, and send your pull requests to it; `research` takes a draft that no image waits for.
- `T126` and `T127` are merged in `dev` with PR 105, the image now on trial on the i29. Its exact code is the tag `trial-13-2026-12-23`.

**Done and merged in `dev`:** T131 to T134, T136 to T146 (pull requests 110 to 113, whole CI green, upgrade and return included). Start from `dev`; do not push these branches again. The i29 stays on image 13 ([review](REVIEW_TRIAL_13.md), first checks in `HW_FINDINGS` §33). The `lan0` drops come from the switch, not from the i29 ([page](LAN0_LINK_DROPS.md)): do not look further.

## First: the i29 stopped answering on the network (night of 2026-12-23)

**Before every other task.** Image 13 (`trial-13-2026-12-23`), with `short_path` 3 on since 12:31. Since about 23:50 (estimated) nothing answers on LAN0 nor on LAN1, though the link of LAN1 is up at 1 Gb/s. Linux still runs: the serial console gave its prompt. No crash message was seen, but the console was hard to read.

- **`short_path` 3 is the first suspect, nothing proves it.** Until this is explained: it is not to be on by default (S-a waits), and image 13 does not go to `main`.
- The router session is reading the i29 and will write the facts in the [hardware log](HW_FINDINGS_2026-12-20.md), after §37. Read them first if they are there; do not write a second page.
- **Meanwhile, branch `agent/T156-network-stall`:** from the code of `trial-13-2026-12-23` (`research/kernel-6.12/datapath/`, `0008` to `0014`), list what can stop both cables while Linux runs: buffers lent or sent again that never come back, receive rings without buffers, a queue or a NAPI poll that never starts again, a wrong count at a wrap-around. For each: the reading on the i29 that proves or excludes it, and a long run in the simulator (hours of traffic, slow clients, Wi-Fi reloads, links that drop as the switch does).
- Then a way out: the i29 should see by itself that no frame arrives any more, write the state in the log, and go back to `short_path` 0.

## Tasks, in this order

| # | Branch | Task | Done when |
|---|---|---|---|
| 1 | `agent/T149-pro-settings` | **B8, B9, U11, then B7** of [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md) §2.10: `/pro/` refuses a country and channels that can stop the firmware, tells when a setting was not written, warns when the settings are in RAM only, and saves one Wi-Fi change at a time. Also: the sign-in page says "wrong user name or password" for every failure, a lost connection or a page left open over `http` included. Give these their own message, with the `https` address | Tests that fail without the change |
| 2 | `agent/T147-group-frames` | **Group frames that do not lose the last clients** (audit [A9](AUDIT_RESULT_2026-12.md)): room in queue 36, and each copy starts where the last one stopped. Needed before more than 32 clients (W8). Off by default if it changes what image 13 does | The simulator loses frames of the same clients without the change, and not with it |
| 3 | `agent/T148-country-channel` | **Country, channel and radar changes that cannot stop the firmware** (W7), patch `0016`: the [sheet of T82](HANDOFF_2026-12-22.md#t82-country-channel-and-radar-changes). A legal limit is never bypassed | The simulated chip refuses the wrong orders; the driver refuses the request cleanly and the access point stays on |

### Speed: what was measured on the i29 on 2026-12-23, and what to improve

Measurements: [hardware log §34](HW_FINDINGS_2026-12-20.md#34-the-switches-of-the-packet-path-on-the-i29-short_path-3-doubles-the-speed-of-the-cables-image-5c81b79-2026-12-23-1120-to-1225-local) and [§36](HW_FINDINGS_2026-12-20.md#36-short_path-3-left-on-for-8-h-45-and-a-phone-on-5-ghz-image-5c81b79-2026-12-23-1231-to-2115-local). `short_path` 3 ran 8 h 45 with household clients and no error, in memory only. `rx_spread` and levels 1 and 2 bring nothing: do not work on them.

| # | Branch | To improve | What is known | Done when |
|---|---|---|---|---|
| S-a | `agent/T151-short-path-default` | **Waits for the stop of the network above.** Make `short_path` 3 fit to be on by default (S4) | 719-898 Mb/s between the cables, 393-417 without. 736 UDP frames lost of 803,088 at 600 Mb/s, LAN0 to LAN1 only; no output queue dropped them. The Mac that received may be the cause | Every place where a frame can be lost has a counter that can be read on the i29. Simulated: a slow Wi-Fi client (`refused`), IPv6, VLAN |
| S-b | `agent/T152-forwarding-cost` | **The CPU that forwards is full** (98 %) at level 3: the next limit of the cables | One connection from LAN0: 57, 3, 98, 6 % | Where its time goes, function by function, then a change measured in the simulator, off by default |
| S-c | `agent/T153-wifi-path` | **Fast Wi-Fi upload with `short_path` 3:** why `refused` rises, and what it costs | Phone at 2 m on 5 GHz ([§37](HW_FINDINGS_2026-12-20.md#37-the-phone-at-2-m-on-5-ghz-short_path-3-helps-the-wi-fi-image-5c81b79-2026-12-23-2135-to-2140-local)): sending 419 and 358 Mb/s with level 3, 341 and 357 without. The loss seen at 5 m (§36) does not come back. But `refused` rose by 2,590 in the two uploads, and 821 frames were `rx_dropped` on `phy1-ap0` in one of them | From the code: when a loan is refused, what happens to the frame, and which path counts it as `rx_dropped`. Repeated in the simulator; a fix if frames are lost |
| S-d | `agent/T154-local-download` | **Slow download from the cable to 5 GHz:** 154 Mb/s with level 3, 122 without, against 326 from the Internet to the same phone | CPU0 at 15 %, nothing missing in the queues: the CPU is not the limit (§37) | The causes in order, from the code and [`WIFI_LOCAL_DOWNLOAD_6.12.md`](WIFI_LOCAL_DOWNLOAD_6.12.md), each with the reading on the i29 that proves or excludes it |

The slow 2.4 GHz download (D13, W3) stays open: its next step is a reading on the i29, with the statistics of `0029`, once an image has them.

A speed is only true on the i29: give each change a switch that is off at the start, and the commands that measure it. The router session runs them.

B1 and B2 (the CI) are for the lead agent. T140 and T141 in an earlier version of this page are now T147 and T148.

## Rules for these tasks

- Do not touch the router. Do not merge anything. Do not push to a permanent branch.
- One small branch and one draft pull request per task. If the branch of a task already exists, somebody has taken it.
- **A weakness that someone could exploit goes to the maintainer alone, never in git:** the repository is public. The same for passwords, real MAC addresses, dumps and the security state of the i29.
- **Note your progress in the text of your pull request**, under the headings "Done", "Left" and "Question for the maintainer". If you cannot open one, put the same three headings in the message of your last commit. The lead agent reads them, merges, and updates this page.
- Give the maintainer a summary in French, conclusion first.
- When all the tasks are done, read this page again, then take the next line of [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md) §2 that needs no router.
