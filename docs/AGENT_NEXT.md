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

**Delivered on the night of 2026-12-24:** T149, T151 and T155. The lead has put them together in `agent/T157-next-lot`, with their tests in the CI. Do not push these three branches again.

## First: the i29 stopped answering on the network (night of 2026-12-23)

**Before every other task.** Image 13 (`trial-13-2026-12-23`), with `short_path` 3 on since 12:31. Since about 23:50 (estimated) nothing answers on LAN0 nor on LAN1, though the link of LAN1 is up at 1 Gb/s. Linux still runs: the serial console gave its prompt. No crash message was seen, but the console was hard to read.

- **`short_path` 3 is the first suspect, nothing proves it.** Until this is explained: it is not to be on by default (S-a waits), and image 13 does not go to `main`.
- **Setting `short_path` back to 0 and restarting the ports, at 00:21, did not bring the network back.** The router session saved its readings, then announced a restart of the i29. This does not clear level 3: what it may have used up or stopped does not have to come back with the level. It means that a fallback to 0 alone is not a sufficient way out.
- The router session is reading the i29 and will write the facts in the [hardware log](HW_FINDINGS_2026-12-20.md), after §37. Read them first if they are there; do not write a second page.
- **Meanwhile, branch `agent/T156-network-stall`:** from the code of `trial-13-2026-12-23` (`research/kernel-6.12/datapath/`, `0008` to `0014`), list what can stop both cables while Linux runs: buffers lent or sent again that never come back, receive rings without buffers, a queue or a NAPI poll that never starts again, a wrong count at a wrap-around. For each: the reading on the i29 that proves or excludes it, and a long run in the simulator (hours of traffic, slow clients, Wi-Fi reloads, links that drop as the switch does).
- `0015` and `0016` (T151) are not in image 13. `tools/hwtest/frame_losses.sh` reads image 13 as well: it only reads, over the serial console too.
- Then a way out: the i29 should see by itself that no frame arrives any more, write the state in the log, and repair the path itself (rings, buffers, queues), or restart the i29 as the last resort: `short_path` 0 alone was not enough.

## Tasks, in this order

| # | Branch | Task | Done when |
|---|---|---|---|
| 1 | `agent/T156-network-stall` | The stop of the network, [above](#first-the-i29-stopped-answering-on-the-network-night-of-2026-12-23) | The causes in order, each with its reading; the simulator shows the stop, or says how long it ran without one |
| 2 | `agent/T147-group-frames` | **Group frames that do not lose the last clients** (audit [A9](AUDIT_RESULT_2026-12.md)): room in queue 36, and each copy starts where the last one stopped. Needed before more than 32 clients (W8). Off by default if it changes what image 13 does | The simulator loses frames of the same clients without the change, and not with it |
| 3 | `agent/T148-country-channel` | **Country, channel and radar changes that cannot stop the firmware** (W7), patch `0016`: the [sheet of T82](HANDOFF_2026-12-22.md#t82-country-channel-and-radar-changes). A legal limit is never bypassed | The simulated chip refuses the wrong orders; the driver refuses the request cleanly and the access point stays on |

### Speed: what was measured on the i29 on 2026-12-23, and what to improve

Measurements: [hardware log §34](HW_FINDINGS_2026-12-20.md#34-the-switches-of-the-packet-path-on-the-i29-short_path-3-doubles-the-speed-of-the-cables-image-5c81b79-2026-12-23-1120-to-1225-local) and [§36](HW_FINDINGS_2026-12-20.md#36-short_path-3-left-on-for-8-h-45-and-a-phone-on-5-ghz-image-5c81b79-2026-12-23-1231-to-2115-local). `short_path` 3 ran 8 h 45 with household clients and no error, in memory only. `rx_spread` and levels 1 and 2 bring nothing: do not work on them.

| # | Branch | To improve | What is known | Done when |
|---|---|---|---|---|
| S-a | `agent/T151-short-path-default` | `short_path` 3 on by default (S4) | **Delivered** (patches `0015`, `0016`, `frame_losses.sh`), in the pull request of the next lot | The decision itself waits for the stop of the network above |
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
