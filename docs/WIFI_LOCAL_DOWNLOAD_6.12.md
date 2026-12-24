# Slow local download over the Wi-Fi: what the code says, and how to settle it

2026-12-22, from the measures of [`HW_FINDINGS_2026-12-20.md`](HW_FINDINGS_2026-12-20.md) §30.7 and §30.10. Code read, nothing changed, nothing run on the i29 for this page.

**Measured since (2026-12-23, image 13, phone at 2 m, §37):** 154 Mb/s from the cable with `short_path` 3, 122 without, against 326 from the Internet to the same phone (level 3 gives 26 % more, and stays off: D14). Nothing is missing in queue 36 (10 and 20 frames, the margin of the reading)
and `cpu0` is at 15 %: the CPU and queue 36 are out. **Reading 2 below, on the sending PC, is still to be done.**

**The question.** A machine on the cable sends at most 105 to 156 Mb/s to a phone on 5 GHz, with `cpu0` under 40 %. The same phone gets up to 281 from the Internet, and sends at 317 to 365. **The cause is not known.** Two readings below, without a new image, say on which side to look.

## What the code says

| Lead | Verdict | Why |
|---|---|---|
| The CPU | **No** | `cpu0` at 23 to 40 %, while it carries 270 to 359 Mb/s to the same phone from the Internet (measured) |
| `fq_codel` drops nothing | **Proves nothing** | In this path the Wi-Fi driver never stops its queue: every frame goes at once to the hardware queue, so `fq_codel` stays empty whatever happens after it (read, `wave600_dma_start_xmit()`) |
| Hardware queue 36, 32 buffers for both bands | **Unlikely, not excluded** | A machine at 1 Gb/s sends bursts, and the queue does not slow the sender: it drops, and Linux sees nothing (read). But §30.7 found -6 and 21 frames missing towards the Wi-Fi at 156 and 149 Mb/s. A loss of 1 % would have shown about 2,000. One doubt: nobody has checked whether the counter of the queue rises before or after a drop |
| Loss after the queue, in the Wi-Fi firmware or in the air | **Possible, not read yet** | Image 14 can report the retries and the frames given up (`0029`) |
| Aggregation | **Possible, invisible today** | The firmware decides alone. The driver asks for block acknowledgement, A-MSDU and a window of 64 frames, as Tenda's; the firmware accepts up to 256 in Intel's headers. The driver never sends the setting for the number of frames in an A-MSDU (`0x66`), so the firmware keeps its own. Short local windows give it few frames to group (deduced) |
| Order of the frames | **Unlikely on the i29** | Each step keeps the order of a connection (read), and the cables gave 0 out of order (§30.9). After the queue, unknown |
| The sender or the phone | **Possible** | The sender uses `cubic`, which slows down at each loss; many Internet servers use a method that does not (not checked here). The browser of the phone may also limit the window |

**Orders of magnitude** (calculated, usual formula for `cubic` and its like on short paths): four connections, 130 Mb/s in all, 3 to 5 ms of round trip: about 1 to 2 % of loss would be enough. The 1 to 3 retransmissions for 87 to 130 segments of §30.10 are of that size, but they were read after uploads.

## Do T95 to T101 answer it?

- **T95, T98, T99, T100: no.** They save CPU time, and the CPU is not the limit here. (T99, level 3, gave 154 Mb/s in place of 122 all the same.)
- **T96, patch `0007`: only if queue 36 is the cause.** Its file `queues` counts the drops one by one and raises the limit (`echo "36 256"`). Try it if reading 1 shows a loss or a full queue, not before.
- **Patch `0029` (2026-12-23, the former draft `0021`): the right tool for what comes after the queue.** It gives the real rate, the error rate, the retries, the frames given up and the frames per aggregate. In image 14, never read yet ([E43](I29_TRIALS.md#image-14-after-the-watch)).

**`fw_stats` gives nothing with an image that has no `0029`** (image 13 and before): the file was written for the AX50. Nothing else may send that request: a buffer too small, or two requests at once, stop the i29's Wi-Fi firmware.

## The readings that settle it

The two together, during the same download of 30 s, then once more during an Internet test. Phone charging, screen on, 2 m from the i29 rather than beside it: at -36 dBm its receiver may be too close (assumed).

**1. On the i29, read only.** [`wifi_down.sh`](../tools/hwtest/wifi_down.sh), tried on false files only. Start it with the network quiet, run the download, let it end first:

```sh
sh /tmp/wifi_down.sh 60
```

**2. On the sending PC (Linux), read only**, during the download:

```sh
for i in $(seq 30); do ss -tin state established dst <phone>; sleep 1; done
```

| Reading 1 | Reading 2 | Meaning, and what to do |
|---|---|---|
| `missing` or `lost after the count` in the hundreds, or often 24 or more waiting | `retrans` rises | **Queue 36 loses the bursts.** Limit 256 (`echo "36 256"` in `queues`, image 13 and later), same test |
| Both near 0, few waiting | `retrans` rises, `reord_seen` and `dsack_dups` stay low | **Loss in the firmware or in the air.** Read `fw_stats`, below |
| Both near 0 | `reord_seen` or `dsack_dups` rises | **Order lost after the i29's queue.** Read `fw_stats`, below, then the block acknowledgement |
| Both near 0 | `retrans` flat, `rwnd_limited` high | **The phone or its browser** limits the window. Nothing to correct on the i29 |
| Both near 0 | `retrans` flat, `sndbuf_limited` high, or `busy` short | **The test program** limits. Repeat with `iperf3` |
| Both near 0 | `retrans` flat, `cwnd` high, `rtt` rises | **The radio is full**: rate or aggregation. Read `fw_stats`, below |

**3. If reading 2 shows losses: the same download without bursts.** Nothing to change on the i29 or in the settings of the PC, two lines in the Python program that sends:

```python
SO_MAX_PACING_RATE = 47                                         # Linux; bytes per second, per connection
conn.setsockopt(socket.SOL_SOCKET, SO_MAX_PACING_RATE, 9_400_000)   # four connections: 300 Mb/s in all
```

If the rate rises clearly, bursts are the cause. If it does not, the losses do not depend on them, and the search goes to the radio.

## The statistics of the firmware

Only with an image that has `0029`. Two readings, 30 s apart, while the phone downloads:

```sh
F=/sys/bus/pci/devices/0000:01:00.0/fw_stats; cat $F; sleep 30; cat $F
```

One line per radio, one per client, and the names of the columns in the lines that begin with `#`. The counters only grow: subtract the first reading from the second.

- **Rate:** `mode bw nss mcs` is what the firmware uses to send to this client now. Low next to the i29: rate choice, power or antennas.
- **Losses:** `retried` out of `mpdu`; `lost` are the frames given up. More than about 1 in 10 retried next to the i29 is a lot.
- **Aggregation:** `mpdu_in_ppdu` divided by `ppdu`. Near 1 during a download: aggregation does not work.
- **The air:** `load%` of the radio and `noise(dBm)`. A high load with little traffic of ours: the neighbours.

The meaning of the counters comes from their names in Intel's source; their unit is not confirmed on the i29. The lines hold the addresses of the clients: do not publish them.

To have the transmit rate and the retries in `iw dev <interface> station dump` too, until the next start: `echo 5 > /sys/module/wave600_wifi/parameters/stats_period`.

## In what order

1. Readings 1 and 2, local then Internet: 5 minutes, with the phone.
2. Reading 3 if there are losses.
3. Then the statistics of the firmware (image 14 and later).
