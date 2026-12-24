# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-24, 18:55 (Paris). Rules of the repository: [`AGENTS.md`](../AGENTS.md).

## The aim: better than the i29 as Tenda sells it

Set by the maintainer on 2026-12-24. **What Tenda's system still does better comes first**, once the Wi-Fi and the network no longer stop:

| Tenda's system | Ours | Task |
|---|---|---|
| Internet to a 5 GHz client: 439 to 550 Mb/s, processor at 15 to 18 % (another day, another test: an order of size) | 326 Mb/s at best | T152, then the trial E4 (T154) |
| 2.4 GHz with a share of the air time and sending to several devices at once, both on | Neither; downloads of 31 to 62 Mb/s (D13) | T167 |
| Announces to the devices only what its firmware takes | Announces more | T165 and T166 (corrected, to be tried) |

A function that only we have does not make up for one of these lines. A line is closed by a measurement on the i29, not by code.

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
| 0 | T165, T148, T154, then T152 and T166 | **Delivered**: the first three are merged (pull request 120), the last two are in pull request 121, in its tests. Do not push these branches again: a correction goes on a new branch | The trials E66 to E69 and E4 |
| **1** | `agent/T169-radar-report` | **Our driver never asks the firmware to report radars** (you found it with T167). Until it does, channels 52 to 144 stay closed: `/pro/` refuses them, and E66 no longer tries them. Read in the firmware and in Intel's driver what starts the report, on which radio and when; send it before the first radar wait and after each restart of the firmware | The fake firmware reports no radar without that request, and the scenario of `0034` still passes; then the part of E66 on channel 52 can come back |
| **2** | `agent/T167-firmware-functions` | **The functions of the Wi-Fi firmware, listed in full** ([what is not identified yet](HARDWARE_USE_6.12.md#ce-qui-nest-pas-encore-identifié)): Tenda's driver names 56 commands `UM_MAN_*_REQ`, 36 names are not in ours. A comparison of names only. First the two that Tenda had on for 2.4 GHz: the share of the air time (`UM_MAN_ATF_QUOTAS_REQ`, a lead for D13, not proven), and sending to several devices at once (`UMI_MU_OPERATION_CONFIG`; our `HE_MU_OPERATION` is refused with -122 at each start). **Start from [`TENDA_WIFI_COMMANDS.md`](TENDA_WIFI_COMMANDS.md)**: 67 numbers, almost all the sizes, and the layout of both messages, read in Tenda's driver. `MU_OPERATION_CONFIG` first: number and size are already in our table, only the sending is missing. The air time needs a program that works out the shares, so it comes after. Code only: send none of them to the i29 | One line for each command: its structure (`ugw_8.4.2`), what the firmware 6.1.1.72 does with it, the value Tenda sends, and useful or not. For the two first ones, a patch off by default if it is worth it, tried on the fake firmware, and its trial |
| 3 | `agent/T168-scan-and-power` | W14 of [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md): a scan that comes back to the networks between two groups of channels, a transmit power that counts at once. If it is already begun, finish it first | Simulated, with its trial |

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
