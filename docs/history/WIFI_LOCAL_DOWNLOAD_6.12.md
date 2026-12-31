# Slow downloads over the Wi-Fi: the plan, the causes in order, and the minute that settles it

> **Archived.** Nothing here is a task or a state. D13 is closed: [`STATUS.md`](../STATUS.md), and the [hardware log](../reference/HW_FINDINGS_2026-12-20.md) §63, §64.

2026-12-24, task T154; it replaces the page of 2026-12-22. Read in the code and tried in a model on a PC. **Nothing here ran on the i29, except the measures quoted from the [hardware log](../reference/HW_FINDINGS_2026-12-20.md).**

**In short**

- A computer on the cable sends 105 to 156 Mb/s to a phone on 5 GHz. The Internet sends up to 326 or 359 to the same phone.
- **The two tests are not alike.** Google's test is one connection with BBR, which does not slow down when a frame is lost. Ours was four connections with `cubic`, which slows down at each loss.
- **First suspect, not proven: about 1 frame in 200 is lost after the output queue of the i29,** in the Wi-Fi chip or in the air. In the model that alone gives 116 to 132 Mb/s with our test and 208 to 289 with BBR.
- **The work to do, for both bands: [the plan](#the-plan-full-speed-on-both-bands-without-loss).** Its first suspect, found on 2026-12-25, is inside cause 1 below: the chip is told to keep 32 frames, where Intel says 8192.
- **One minute settles it**, with a phone and a Linux computer on the cable: [the reading](#the-readings-that-settle-it). It changes no setting and cuts nothing.

## The plan: full speed on both bands, without loss

2026-12-25, for the agent who takes line W21 of the [plan](../PLAN.md). It gives the order of work and the reasons; the state of each step stays in `PLAN.md`. **Read in the code, nothing here was tried on the i29.**

**In short:** the first thing to correct is probably one number. Our driver tells the Wi-Fi firmware to keep **32** transmit frames for both bands together; Intel's driver says **8192**. The firmware does use that number. Read the statistics first, then change it, in steps and behind a switch.

### What "done" means

Client with two antennas, 2 m from the i29, no other heavy traffic. The first two columns are measured; the ceilings and targets are calculated, to be corrected by what Tenda's system gives on the same bench if it is ever measured there.

| | Down today | Up today | Rate of the radio | Target, down and up |
|---|---|---|---|---|
| 5 GHz, 80 MHz, from the cable | 73 to 156 Mb/s | 188 to 419 | 1201 Mb/s | **550 or more**; first step: as fast as up |
| 5 GHz, from the Internet | 302 to 353 | 229 to 339 | the same | Tenda's 439 to 550, or the limit of the line, to be measured by cable the same day |
| 2.4 GHz, 20 MHz, from the cable | 35 to 45 | 96 to 102 | 287 Mb/s | **140 or more**; first step: as fast as up |

"Without loss or degradation", all of it, with the setting that is kept:

- TCP: at most 0.1 % of the segments sent again near the i29 (today about 2.5 % on 5 GHz and 5 to 6 % on 2.4 GHz, calculated from §43).
- UDP at 80 % of the TCP rate: at most 0.1 % lost, none out of order.
- `lost` in `fw_stats` and every column of `fw_drops` that is not `flush`, `rekey`, `set_key` or `disconnect`: no growth.
- Ping to the client during the download: median below 20 ms, 99 in 100 below 50 ms. A longer queue must not buy speed with delay.
- Both bands at once: each keeps at least 80 % of its rate alone. Uploads and cables lose nothing.
- A phone far away (E69) is not slower than before.
- 24 h without `APP_FATAL`, without a kernel warning, and with as many free packet buffers at the end as at the start.

### The bench, the same for every step

- Linux server on the cable, Mac and phone at a marked place, same channel and width, screen on, charging. `iperf3`, 4 connections, 30 s, down then up; then 1 connection; then UDP.
- **Three runs with the setting, three without, three with again.** Give each figure and the median. 2.4 GHz repeats to within 2 Mb/s: judge there first. 5 GHz varies by 30 %: a gain below that proves nothing (§43).
- Beside each series: `frame_losses.sh`, `fw_stats` and `fw_drops` before and after, `iw dev <interface> station dump`, the load of each CPU, the segments sent again.
- One change at a time, `right_auto`, `short_path` and `shortcut` in the same state throughout, written with the result.
- Measure Tenda's system on this bench only if the maintainer offers an i29 that runs it. Never install it back for that.

### The lead: 32 frames announced instead of 8192

**What we send.** `wave600_gen6b.c`, message `DATA_PATH_INIT` (0x0408), field `numOfAllocatedTxHds` at offset 76: the pool of the chip (20480), cut down to `tx_in.entries`, which `grx500-datapath.c` sets to 32. That 32 is the length of the ring between the switch and the Wi-Fi chip, not the number of frames the chip may hold. The [README of the driver](../../research/kernel-6.12/wave600-gen6b/README.md) already lists this field as a guess.

**What Intel sends.** `min(tx_bufs, pool of the chip)`, with `tx_bufs` = 0x2000, "Max Tx Bufs requested by Peripheral for prefetching in TXIN" (public driver, `hw_mmb.c`, `mtlk_df_user.c`, `mtlk_dcdp.h`, branch `ugw_8.4.2`). Tenda's module has the same `min`; its value of `tx_bufs` was not found.

**What the firmware does with it** (6.1.1.72, read in its code; only its own effect on the speed is not known):

- It makes its list of free transmit descriptors with exactly that many, 32 bytes each. It stops (assert) above 20480.
- It gives an eighth of the number to the hardware as a threshold, and compares the free descriptors with it.
- It derives four limits, the number divided by 256, 512 and 1024, then 0. They serve when free descriptors are short (deduced from the comparison above):

| Announced | Threshold | Limits | |
|---|---|---|---|
| **32 (ours)** | 4 | **0, 0, 0**, 0 | |
| 512 | 64 | 2, 1, 0, 0 | |
| 1024 | 128 | 4, 2, 1, 0 | The smallest with no limit rounded to 0 |
| 2048 | 256 | 8, 4, 2, 0 | |
| 8192 (Intel) | 1024 | 32, 16, 8, 0 | |

So at most 32 frames are inside the chip for **all** clients of **both** bands, waiting, on the air or waiting to be sent again.

**For:** it touches downloads only, on both bands, near the i29, with the CPU idle: this is what D13 and S13 look like. It also leaves the chip little to put in one aggregate (Wi-Fi 6 allows 256).

**Against, or not explained:** 32 frames of 1500 bytes last 1.3 ms at 287 Mb/s, so the number alone would still allow well over 45 Mb/s on 2.4 GHz. The limits at 0 could do the rest, but what the chip does with a limit of 0 was not read. A pool that is too small holds frames back and should fill queue 36, where no loss was seen beyond the margin of the reading. **It is the first suspect, not the proven cause.**

### The steps

**1. Read, on the i29, with image 15, before any change.** [E4 and E43](../guides/I29_TRIALS.md), never run yet: the minute of `local_download.py`, then `fw_stats` and `fw_drops` during a download, on 2.4 GHz then on 5 GHz. Keep four numbers per band: `mpdu_in_ppdu` divided by `ppdu`, `retried` out of `mpdu`, `lost`, and what grows in `fw_drops`.

| It shows | Then |
|---|---|
| Few frames per aggregate (below about 16), few retried | Fits the lead: step 2 |
| Losses in `fw_drops`, any reason | Step 2 first; if they stay, that reason is the subject |
| More than 1 in 10 `retried` near the i29, `mcs` low | The air or the rate: step 5 before the others |
| Losses at queue 36 | Step 3 with step 2: a longer queue without a larger pool only moves the wait |
| Nothing lost, large aggregates | The lead is wrong. Say so, and look at the sender (cause 4 below) |

**2. Announce more frames.** Written, off by default, tried on the false firmware only (T187, [`datapath/0025`](../../research/kernel-6.12/datapath/README.md)):

- `tx_frames`, a parameter of the Wi-Fi driver: 0 = as before, else 32 to 8192. The chip is told when it starts, so a restart of the chip is enough. A restart of the i29 puts 0 back.
- **These frames are packet buffers, and the switch has 9215 of the ordinary size for everything, cables included.** The driver tells the chip fewer if fewer than 2048 would stay free.
- **What the chip holds comes back when it stops.** Up to now each restart lost up to 64 buffers (A28). The memory of the chip still says which ones it has, and its last words where to start reading: this is what Intel's driver does. A buffer given back twice would be used by two frames at once: if anything contradicts, none goes back, the log says how many are lost, and the next start asks for less.
- A chip that is restarted by hand, or that no longer answers, has said nothing. The driver first makes it stop by an assertion of its own, through a word that the firmware looks at each time it wakes up, and waits up to 2 s. Only a chip that hangs for good keeps its buffers, until the i29 restarts.
- `grep tx_frames` in `dc_diag` shows what was asked, told, held, free, given back and lost.
- Then on the i29, trial [**E82**](../guides/I29_TRIALS.md): 1024, then 2048, then 8192 only if 2048 gains over 1024 and the free buffers allow it. Keep **the smallest number that gives the full speed**: the others only add delay. 2048 frames of 1500 bytes are 80 ms at 300 Mb/s: watch the ping.

What only the i29 can say: the speed, and that the counters of the real switch agree with the memory of the real chip. With `tx_frames` at 32, the number of today, the first restart already tells it.

If 1024 changes neither the speed nor `mpdu_in_ppdu` on 2.4 GHz, the lead is wrong: put it back to 0 and go on.

**3. The queue before the chip.** Queue 36 takes 32 frames for both bands; `echo "36 256"` in [`queues`](../reference/HARDWARE_MAX_6.12.md#output-queues-32-buffers), `echo default` puts it back. Alone, then with step 2. Watch the ping under load.
If one band slows the other down, the cure is a queue for each band, to be studied then.

**4. The size of the aggregates.** Our `TS_VAP_CONFIGURE` (0x044c) asks for a window of 64 frames. The code calls that Tenda's value, but `1 1 64` is only in Tenda's certification profile. Intel's driver sends nothing by default, and the firmware keeps its own. Allowed: 2 to 256, 0 changes nothing.

- Read back first, with the *get* form of each message, what the firmware uses: window, `MSDU_IN_AMSDU` (0x044d), `MAX_MPDU_LENGTH` (0x0452), `TXOP` (0x045c). We send neither of the middle two; neither do Tenda's scripts.
- Then a parameter for the window: 64, not sent, 256. Useful on 5 GHz if step 1 or 2 shows aggregates that stop at 64. It cannot explain 2.4 GHz.
- `0036` stays: several kinds of traffic in one frame stop this firmware (D15).

**5. The rate and the power,** if frames are retried in the air.

- `mode bw nss mcs` of `fw_stats` next to the i29: two streams and a high MCS are expected. If not, compare power, antennas and calibration with Tenda's.
- The power limits for Wi-Fi 6, 802.11n and 802.11a/g are derived by a guess of ours (README, "Not done / to verify"). Compare with Tenda's message, field by field.
- `STA_ADD` leaves at 0 fields that Intel fills: listen interval, 20/40 coexistence, U-APSD queues, operating mode, beam forming.
- The WMM values are fixed in the driver; those of `hostapd` are ignored. Compare them with Tenda's.
- 2.4 GHz only: count the neighbours (`load%`, noise). Another channel is a trial of ten minutes that needs no code.
- The far phone, for `protection` and `fast_drop`: they bring nothing near the i29 (§45), they were made for that case.

**6. The processor,** once the radio gives more. Today it is at 25 % or less during the downloads. At 500 Mb/s it may become the limit: then `right_auto` without its listening (S16), `shortcut` 1, and `short_path` 3 only once D14 is explained and with the maintainer's word on the day.

**7. More than Tenda,** last, each with the maintainer's word: 160 MHz on 5 GHz (needs the radar channels, W7 and E66; most phones do not use it) and beam forming ([smallest trial](HARDWARE_READINGS_2026-12-22.md)). Neither is needed for the targets above.

### Rules

- Steps 1 and 3 need no new image. **Steps 2 and 4 need code, and image 16 is the last one with something new:** step 2 is to be ready for it, off by default.
- Stop at once, and put the setting back, on: an `APP_FATAL`, a kernel warning, a client that no longer passes traffic, free buffers that do not come back, a cable slower than before. Note the line and the time.
- Before a trial that restarts the Wi-Fi: nobody in a call, no other trial running, the maintainer told. Setting back = parameter at 0 and a restart of the i29.
- Never the command 0x047a. One request of statistics at a time. The limits of the country (power, channels, radar, clear channel) are not a way to go faster.
- No file of Tenda or Intel firmware in git, nor a listing of its code. Names, offsets and our own description only.
- A setting becomes the default after its trial, 24 h, and both bands tried, not before. Each patch does one thing, with its source and its licence, so that it can be offered.

### Already out

| | Why |
|---|---|
| The processor | 25 % or less during downloads, `cpu0` at 11 to 24 % with the Mac (§43, §46) |
| RTS/CTS, no fast drop of the rates | No gain near the i29 on 2.4 GHz (E74, §45) |
| `dc_mcast_fair` | No gain (§45) |
| The cable and its socket | Same rate from LAN0 and LAN1 |

## What was measured on the i29

| To a phone on 5 GHz | Mb/s | Where |
|---|---|---|
| From a Mac, then a NAS, on the cable, 4 connections | 156, 149 | §30.7 |
| From a PC on the cable, 4 connections, phone beside the i29 | 105 to 138 | §30.10 |
| The same, phone at 2 m, `short_path` 0, then 3 | 122, 154 | §37 |
| From the Internet, Google's test | 166 to 281, one evening 270 to 359, 168 to 326 with level 3 | §30.5, §30.10, §37 |
| The other way, phone to the cable | 317 to 419 | §30.7, §37 |

Meanwhile `cpu0` was at 15 to 40 %, and -6 to 21 frames were missing between Linux and the output of queue 36: the margin of the reading. 1 frame in 200 would be about 900 frames in such a run.

## Why the two tests are not alike

Google's test runs [with Measurement Lab](https://support.google.com/websearch/answer/6283840), whose test is [one connection with BBR](https://www.measurementlab.net/blog/ndt7-introduction/). A PC, a Mac or a NAS sends with `cubic` unless told otherwise.

**A model, not the i29:** the real TCP of Linux in network namespaces, a wire at 1 Gb/s, 3 ms of delay, and one fault at a time between the bridge and the phone. Mb/s, with the frames sent again:

| Fault put in | 4 connections (first, last) | The same, sent evenly | 1 connection | 4 with BBR | What the program concludes |
|---|---|---|---|---|---|
| 1 frame in 200 lost | 132, 116 (0.5 %) | 107 (0.5 %) | 47 | **208** | Frames are lost, sent evenly or not, and that is the limit |
| A queue of 60 kB | 177, 170 (1.2 %) | 175 (**0.09 %**) | 163 | 191 | Bursts are lost |
| Frames out of order | 240, 209 (1.7 %, nearly all had arrived) | 208 | 253 | 191 | Order |
| A phone with a small window | 213, 205 (none) | 223 | 93 | 205 | The phone |
| A radio of 120 Mb/s | 112, 108 (none) | 112 | 111 | 112 | The radio |

Only the first line looks like the i29. The model gives the order of size, not the rate of a real radio: three other runs of that line gave 208, 238 and 289 with BBR.

## The causes, in order

| | Cause | For | Against | What proves or excludes it |
|---|---|---|---|---|
| 1 | **Frames lost after queue 36**, in the Wi-Fi chip or in the air | Gives both figures at once. Nothing read so far would show it. After an upload the PC had a window of 2 to 7 segments and some frames sent again (§30.10) | Nobody has read a loss | `FRAMES ARE LOST`, with nothing lost in the i29. Then [where](#the-statistics-of-the-firmware) |
| 2 | **Bursts too long for a queue** | Four connections at 1 Gb/s send up to 172 frames in a row (calculated); queue 36 takes 32, for both bands | -6 to 21 frames missing, where about 900 were expected | `BURSTS ARE LOST`; the second program names the queue |
| 3 | **Frames out of order** after the queue | The firmware sends lost frames again: later ones may pass before | The Wi-Fi puts them back in order before the phone reads them. The cables gave 0 out of order (§30.9) | `ORDER` |
| 4 | **The phone or the computer** | The page of a browser reads slowly on some phones | The Mac, the NAS and the PC gave about the same | `THE PHONE` or `THIS COMPUTER` |
| 5 | **The radio**: low rate, or few frames at a time | Short windows give the chip little to group | The Internet passes at twice the rate through the same radio, and the phone sends at 317 to 419 | `NOTHING IS LOST`, then `mpdu_in_ppdu` and `mcs` in `fw_stats` |

**Out:** the processor (15 to 40 % busy), the cable and its socket (the same rate from LAN1 and from LAN0), and `fq_codel` (this driver never stops its queue, so nothing waits there).

**The 26 % that level 3 gave** (154 against 122) are not explained. With a loss, `cubic` goes faster when the round trip is shorter, and level 3 takes time off it: that goes the right way, and was not measured.

## The readings that settle it

Phone on 5 GHz, 2 m from the i29, screen on, charging. A Linux computer on the cable, with Python 3.8 or later. Neither program changes a setting, and their results hold no address.

**1. On the computer,** in two windows, in a copy of this repository. The first program gives an address to open on the phone:

```sh
sudo python3 tools/hwtest/local_download.py
```

The second one reads the i29 for 90 seconds. Start it, then press **Start** on the phone at once: five downloads of 8 seconds.

```sh
ssh root@ROUTER 'sh -s 90 "local download"' < tools/hwtest/frame_losses.sh
```

`sudo` is only for BBR: the program gives it up before the first connection, and works without it, with one download less. If the phone opens nothing, the firewall of the computer blocks ports 8000 and 8001.

**2. The last line of the first program is the answer:**

| It says | The second program says | Meaning, and what comes next |
|---|---|---|
| `FRAMES ARE LOST … and that is the limit` | Nothing lost towards the Wi-Fi | **Cause 1.** Read [`fw_stats` and `fw_drops`](#the-statistics-of-the-firmware) |
| `BURSTS ARE LOST` | `output queue36 to the Wi-Fi: dropped` | **Cause 2.** On the i29, `echo "36 256"` in the file `queues` ([where](../reference/HARDWARE_MAX_6.12.md#output-queues-32-buffers)), then the same reading; `echo default` puts it back. [`wifi_down.sh`](../../tools/hwtest/wifi_down.sh) shows how full the queue gets, 20 times a second |
| `BURSTS ARE LOST` | Another place | The same with that place: the program names it |
| `BURSTS ARE LOST` | Nothing lost | The bursts are lost after queue 36, in the chip: `fw_drops` |
| `ORDER` | | **Cause 3.** `fw_stats`, then the block acknowledgement |
| `THE PHONE` or `THIS COMPUTER` | | **Cause 4.** Nothing to correct on the i29. Again with another phone or computer |
| `NOTHING IS LOST …` | | **Cause 5.** `fw_stats`: `mcs`, then `mpdu_in_ppdu` divided by `ppdu` |

Keep the whole table that the program prints: the rates and the share of frames sent again say more than its last line.

## The statistics of the firmware

They say where frames are lost after queue 36, and how the radio sends. Two readings, 30 s apart, while the phone downloads:

```sh
F=/sys/bus/pci/devices/0000:01:00.0; cat $F/fw_*; sleep 30; cat $F/fw_*
```

- **`fw_stats` is in image 14** ([`0029`](../../research/kernel-6.12/wave600-gen6b/README.md)), never read yet on the i29: after the watch ([E43](../guides/I29_TRIALS.md#on-any-image-not-during-a-watch)). In an older image the file gives nothing: it was written for another chip. Nothing else may send that request: a buffer too small, or two requests at once, stop the Wi-Fi firmware.
- **`fw_drops` comes with the next image** (`0035`). Both show one answer of the firmware: reading the two asks once.

The counters only grow: subtract the first reading from the second. One line per radio, one per client, and the names of the columns in the lines that begin with `#`.

- **Lost in the air:** `retried` out of `mpdu`; `lost` are the frames given up. More than about 1 in 10 retried next to the i29 is a lot. **`lost` near 1 in 200 of `mpdu` would be cause 1.**
- **Lost in the chip** (`fw_drops`): the frames that it took from Linux and did not send, by reason. `too_old`: waited too long. `airtime`: the client had used its share of the air. `flush`, `rekey`, `set_key`, `disconnect`, `disabled`: thrown away with a queue, a key or a client, normal around a connection.
  `classifier`, `discard`, `aggregate`: refused on the way in, thrown away on request, bad aggregate. A number that grows with the download, in any column, is where to look.
- **Rate:** `mode bw nss mcs` is what the firmware uses to send to this client now. Low next to the i29: choice of the rate, power or antennas.
- **Aggregation:** `mpdu_in_ppdu` divided by `ppdu`. Near 1 during a download: aggregation does not work.
- **The air:** `load%` of the radio and `noise(dBm)`. A high load with little traffic of ours: the neighbours.

The meaning of the counters comes from their names in Intel's public source; neither it nor their unit is confirmed on the i29. The lines of `fw_stats` hold the addresses of the clients: do not publish them. `fw_drops` holds none.

To have the transmit rate and the retries in `iw dev <interface> station dump` too, until the next start: `echo 5 > /sys/module/wave600_wifi/parameters/stats_period`.

## What could be changed, once the cause is known

Nothing before the reading: each of these is a guess until then. The order, the limits and the way back: [the plan](#the-plan-full-speed-on-both-bands-without-loss).

- **Lost in the air:** a lower rate, power or antennas. The firmware chooses the rate alone.
- **Lost in the chip:** the settings of its queues, which the driver leaves as the firmware has them.
- **Bursts:** 256 frames in queue 36 instead of 32, one command, already in the image and off.
- **On a computer or a NAS**, whatever the cause: sending with BBR (`net.ipv4.tcp_congestion_control`). Nothing to do on the i29. It hides the loss, it does not repair it.

## Tried where

| What | Where |
|---|---|
| The five faults of the table, each found by the program | Linux in network namespaces on a PC ([`tests/test_local_download.py`](../../tests/test_local_download.py), command in its first lines) |
| The page and its five downloads | A real browser on that PC. **Not a phone** |
| The rules of the conclusion | The same test, on made-up measures; it runs in a second |
| `fw_drops` | The simulated chip, and compiled for the i29. **Not the i29** |

### `E82` `step 3` `-71` root cause & `datapath/0027` quiesce plan (Carbon analysis, `T236`)

- **Why `step 3` hits `-EPROTO` (`-71`) with `out = 41 > told = 32` (`§59`):** `wave600_dma_tx_frames_ask()` (`datapath/0025:323-372`) stops only Upper MAC `core=2`, leaving `wave600_dma_stop_netdev()` uncalled, `DQM4` `DQREQ` (`0x1e7d4000 BIT(0)`) still `1`, `umt_sw` (`5 kHz` hrtimer) still ringing `0xb82570cc`, and `IFCPU` / `TX_SENDER` running for ~`23 ms` during `step 1`'s `BAR0 + 0x400000` PD walk. Queue `36` can refill `DQM4` past `told=32` (**Branch A**: `out - had > 32`) or complete out-of-order into a free buffer (**Branch B**: `mark_back() == 0`).
- **Minimal fix (`datapath/0027`, after `image17-rc2` `d143147` checks):** add `grx500_dcdp_quiesce_tx(port)` called *after* `wave600_dma_stop_netdev()` and *before* `ask()` (`grx500_umt_enable(false)` → clear `DQM4` `DQREQ` + readback → `udelay(50)`) so `DQPC`, `tx_in`, and `0xb82570cc` freeze before `core=2` snapshots `first_free_pd`. Also read `*out_lost` under `dcdp_lock`.
