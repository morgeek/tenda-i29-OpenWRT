# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-24, 22:10 (Paris). Rules of the repository: [`AGENTS.md`](../AGENTS.md).

## The aim: better than the i29 as Tenda sells it

Set by the maintainer on 2026-12-24. **What Tenda's system still does better comes first**, once the Wi-Fi and the network no longer stop:

| Tenda's system | Ours | Task |
|---|---|---|
| Internet to a 5 GHz client: 439 to 550 Mb/s, processor at 15 to 18 % (another day, another test: an order of size) | 326 Mb/s at best | T152, then the trial E4 (T154) |
| 2.4 GHz: protects all its data by RTS/CTS, and does not lower the rate at once when some frames are lost. (The share of the air time and the sending to several devices at once are in its settings, but were never on: T167) | Neither; downloads of 31 to 62 Mb/s (D13). That this is the cause is not proven | T167 (two switches, off), then the trial E74 |
| 127 clients for each band | 32 | T170 |
| Announces to the devices only what its firmware takes | Announced more | T165 and T166 (corrected, to be tried) |

A function that only we have does not make up for one of these lines. A line is closed by a measurement on the i29, not by code.

**The switches of image 15 that are off** are tried on the i29 one at a time, asked by the maintainer: [order, rules and results](TRIAL_15_SWITCHES.md). Read the results there before you change one of them. **The aim that follows, set the same evening: the accelerations on in the next versions** ([their order](TRIAL_15_SWITCHES.md#then-the-accelerations)). Each is turned on by default once its trial has passed; do not do it before.

## What changed on 2026-12-23

- **The old branches are merged, with their whole history, and deleted** (T66 to T124, T101 included; the [list](PARALLEL_WORK_2026-12-22.md)). Do not push them again: `agent/T101-follow-the-bridge`, sent again this morning at `99cff5e`, holds nothing that is not already merged. `git fetch --prune`, then start a new branch.
- **Four permanent branches:** `main` (code that ran on the i29), `dev` (the next image), `research` (ideas not chosen for an image), `legacy` (the 4.9 system). `dev` is the new name of `fix/audit-p0`, which no longer exists. Start from `dev`, and send your pull requests to it; `research` takes a draft that no image waits for.
- `T126` and `T127` are merged in `dev` with PR 105, the image now on trial on the i29. Its exact code is the tag `trial-13-2026-12-23`.

**Done and merged in `dev`:** T131 to T134, T136 to T146 (pull requests 110 to 113, whole CI green, upgrade and return included). Start from `dev`; do not push these branches again. **The i29 runs image 14 (`trial-14-2026-12-24`, `eaf5e5e`) since 2026-12-24, 07:49** (`HW_FINDINGS` §40). The `lan0` drops come from the switch, not from the i29 ([page](LAN0_LINK_DROPS.md)): do not look further.

**Night of 2026-12-24:** T149, T151 and T155 are merged in `dev` (pull request 114). So are T156 (pull request 115) and the audit T159 ([page](AUDIT_2026-12-24.md), with the lead's CI work, T160, pull request 116). Do not push these branches again. T153 and T147 (group frames) are merged (pull request 118). T162 (the counter of `lan0`) and T164 (the trials left on the i29, the pages made coherent) are merged (pull request 119). Do not push these branches again.

## First: the i29 stopped answering on the network (night of 2026-12-23)

**Before every other task.** All the facts: **[hardware log §38](HW_FINDINGS_2026-12-20.md#38-the-network-stopped-with-short_path-3-linux-still-running-image-5c81b79-2026-12-23-about-2355-local)**. Read it first. Image 13 (`trial-13-2026-12-23`), `short_path` 3 on for 11 h 24. At about 23:55 the two cables and the Wi-Fi stopped carrying traffic; Linux went on, with nothing in its log. Restarted at 00:22, the i29 works at level 0.

- **What is stuck:** output queues 20 (`lan1`) and 28 (`lan0`), with 43 and 37 frames that never leave, `cpu sent` and `dma1tx_ch7` that no longer move, and `lan1` that receives nothing.
- **What it is not:** a want of buffers. 9,125 are free, `lent` is 0 and `no_buffer` is 0.
- **`short_path` 3 is the first suspect, nothing proves it.** Until this is explained it is not to be on by default (S-a waits), and image 13 does not go to `main`.
- **Not a way out:** level 0, or the ports down and up. Only the restart worked.

**T156 is delivered** ([page](NETWORK_STOP_2026-12-23.md)): the place is known, the cause is not proven. What is left needs the i29: the router session does the six readings of that page. On image 14 the start, the first hour and eight cuts of `lan0` under load are clean (§40): the memory of the right switch comes back each time. The night, then a day at level 3, are left. Go on with the tasks below, unless a reading comes back that names the cause.

## Tasks, in this order

| # | Branch | Task | Done when |
|---|---|---|---|
| 0 | T165, T148, T154, T152, T166, T168, T169, T167 | **Delivered.** The first three are merged (pull request 120), then T152, T166 and T168 (pull request 121), then T169 and T167 (pull request 122): all merged in `dev` on 2026-12-24 at 22:01, every test green. Do not push these branches again: a correction goes on a new branch. **Image 15 is closed with them:** what follows is for the image after it | The trials E66 to E69, E73 to E75, and E4 |
| **1** | `agent/T170-more-clients` | **64 clients for each band** (W8, [plan](HARDWARE_READINGS_2026-12-22.md#more-than-32-clients)), with A8, the status of `STA_ADD`. Tenda's system takes 127 | The simulated chip takes 64 on each band with the memory of the i29, a 65th is refused cleanly, nothing changes below 32 |
| 2 | `agent/T172-copy-without-read` | S15: the copy that does not first read the memory it overwrites, off at the start | Measured in the simulator, with its trial |
| 3 | `agent/T171-silent-device` | **A device that says nothing for five minutes may be sent away** (W16, you found it): ask the chip (`POLL_CLIENT`, `0x438`) when `hostapd` wants to know. The first reading on the i29 did not show the fault (E75): last, and only if there is time | Simulated: a silent device that is there stays, one that has gone leaves |

### Speed: what was measured on the i29 on 2026-12-23, and what to improve

Measurements: [hardware log §34](HW_FINDINGS_2026-12-20.md#34-the-switches-of-the-packet-path-on-the-i29-short_path-3-doubles-the-speed-of-the-cables-image-5c81b79-2026-12-23-1120-to-1225-local) and [§36](HW_FINDINGS_2026-12-20.md#36-short_path-3-left-on-for-8-h-45-and-a-phone-on-5-ghz-image-5c81b79-2026-12-23-1231-to-2115-local). `short_path` 3 ran 8 h 45 with household clients and no error, in memory only. `rx_spread` and levels 1 and 2 bring nothing: do not work on them.

| # | Branch | To improve | What is known | Done when |
|---|---|---|---|---|
| S-a | none | `short_path` 3 on by default (S4) | T151 is merged | **Waits for the i29:** step 6 of the network stop page |
| S-b | `agent/T152-forwarding-cost` | **The CPU that forwards is full** (98 %) at level 3: the next limit of the cables | **Delivered** (pull request 121): `shortcut`, off at the start. Simulated: 56 % less CPU time per frame with 1, 92 % with 2 | **Waits for the i29:** E68. Mode 2 waits for D14 too |
| S-c | `agent/T153-wifi-path` | Fast Wi-Fi upload with `short_path` 3: what `refused` and `rx_dropped` cost | **Delivered.** `refused` loses nothing; `rx_dropped` is the CPU that forwards, too slow at level 3 only | The trial of a longer queue waits for D14. The real cure is S-b |
| S-d | `agent/T154-local-download` | **Slow download from the cable to 5 GHz:** 154 Mb/s with level 3, 122 without, against 326 from the Internet to the same phone | **Delivered** (pull request 120): five causes in order. First suspect, not proven: about 1 frame in 200 lost after the output queue | **Waits for the i29:** trial E4 of [`I29_TRIALS.md`](I29_TRIALS.md) |

The slow 2.4 GHz download (D13, W3) stays open: its next step is a reading on the i29, with the statistics of `0029`, once an image has them.

A speed is only true on the i29: give each change a switch that is off at the start, and the commands that measure it. The router session runs them.

B1 and B2 (the CI) are for the lead agent, and written, but for the end of B2. T140 and T141 in an earlier version of this page are now T147 and T148.

## Rules for these tasks

- Do not touch the router. Do not merge anything. Do not push to a permanent branch.
- One small branch and one draft pull request per task. If the branch of a task already exists, somebody has taken it.
- **A weakness that someone could exploit goes to the maintainer alone, never in git:** the repository is public. The same for passwords, real MAC addresses, dumps and the security state of the i29.
- **Note your progress in the text of your pull request**, under the headings "Done", "Left" and "Question for the maintainer". If you cannot open one, put the same three headings in the message of your last commit. The lead agent reads them, merges, and updates this page.
- Give the maintainer a summary in French, conclusion first.
- When all the tasks are done, read this page again, then take the next line of [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md) §2 that needs no router.

**Small, waits for a night on the i29: `agent/T163-steering-threshold`.** Band steering and the health of each device now work on the i29 ([§41](HW_FINDINGS_2026-12-20.md)). With the 2.4 GHz threshold that `/pro/` proposes (-67 dBm), a device went back and forth between the bands; with -60 none did in 9 minutes. The "5 GHz threshold" (`roam_trigger_snr`) acts on **both** bands: at -75 it sent a phone from 2.4 GHz at -76 dBm to 5 GHz at -82 (§42); -85 is on trial. If the router session confirms both after a night: change the proposed values and the text of the second one, and take band steering off the list "not tried on the i29 yet". U9 (neighbours typed by hand) touches the same page: do both together.
