# Slow local download over the Wi-Fi: the causes in order, and the minute that settles it

2026-12-24, task T154; it replaces the page of 2026-12-22. Read in the code and tried in a model on a PC. **Nothing here ran on the i29, except the measures quoted from the [hardware log](HW_FINDINGS_2026-12-20.md).**

**In short**

- A computer on the cable sends 105 to 156 Mb/s to a phone on 5 GHz. The Internet sends up to 326 or 359 to the same phone.
- **The two tests are not alike.** Google's test is one connection with BBR, which does not slow down when a frame is lost. Ours was four connections with `cubic`, which slows down at each loss.
- **First suspect, not proven: about 1 frame in 200 is lost after the output queue of the i29,** in the Wi-Fi chip or in the air. In the model that alone gives 116 to 132 Mb/s with our test and 208 to 289 with BBR.
- **One minute settles it**, with a phone and a Linux computer on the cable: [the reading](#the-readings-that-settle-it). It changes no setting and cuts nothing.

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
| `BURSTS ARE LOST` | `output queue36 to the Wi-Fi: dropped` | **Cause 2.** On the i29, `echo "36 256"` in the file `queues` ([where](HARDWARE_MAX_6.12.md#output-queues-32-buffers)), then the same reading; `echo default` puts it back. [`wifi_down.sh`](../../tools/hwtest/wifi_down.sh) shows how full the queue gets, 20 times a second |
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

- **`fw_stats` is in image 14** ([`0029`](../../research/kernel-6.12/wave600-gen6b/README.md)), never read yet on the i29: after the watch ([E43](../guides/I29_TRIALS.md#image-14-after-the-watch)). In an older image the file gives nothing: it was written for another chip. Nothing else may send that request: a buffer too small, or two requests at once, stop the Wi-Fi firmware.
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

Nothing before the reading: each of these is a guess until then.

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
