# Why the network stopped on 2026-12-23 at 23:55 (D14, T156)

**Linux did not crash.** The packet hardware stopped at one place: the entrance of the second switch of the chip, which `lan0` sends through, and which everything received by
`lan1` and by the Wi-Fi goes through. **The cause is not proven.** Two are in front: `lan0`'s output no longer sent and its frames filled that switch, or the memory of that switch
is lost little by little. Image 13 has no reading that tells them apart. Image 14, on the i29 since 2026-12-24, 07:49, has it (`switches`), and restarts by itself if this happens again. **Its first hour shows no loss of memory, and cutting `lan0` under load does not stop it ([§40](HW_FINDINGS_2026-12-20.md)).** `short_path` stays at 0.

Written on 2026-12-24 from the readings of the i29 ([§38](HW_FINDINGS_2026-12-20.md#38-the-network-stopped-with-short_path-3-linux-still-running-image-5c81b79-2026-12-23-about-2355-local),
[§39](HW_FINDINGS_2026-12-20.md#39-the-network-stop-more-from-the-saved-readings-and-i29-net-watch-while-all-works-image-5c81b79-2026-12-24)),
the code of the driver, the device tree and the vendor's driver. **What is described here as done had run in simulators only when it was written; the readings on the i29 are in [the last part](#on-the-i29-in-this-order).**

## What stopped, and where

The chip has two switches. The left one (GSWIP-L) holds `lan1`, the right one (GSWIP-R) holds `lan0`. All that the CPU receives comes out of the right one.

| Way | Path | At 00:19 |
|---|---|---|
| `lan0` receives | right switch → `DMA1RX0` → queue 35 → CPU | **Works:** 244 frames in 8 s |
| `lan0` sends | CPU → queue 28 → `DMA1TX` channel 15 → **right switch** | Stopped, 37 frames wait |
| `lan1` receives | left switch → `DMA2RX` 0-3 → `DMA1TX` channels 0-3 → **right switch** → CPU | Stopped |
| Wi-Fi receives | `DMA1TX` channel 7 → **right switch** → CPU | Stopped, the channel does not move |
| `lan1` sends | CPU → queue 20 → `DMA2TX` → left switch | Stopped, 43 frames wait |
| Wi-Fi sends | CPU → queue 36 → Wi-Fi chip | Not known: nothing waits, but nothing was sent to it either |

- **Three of the four stopped ways enter the right switch by `DMA1TX`.** The only way that still works does not.
- **The fourth, `lan1` sending, follows.** The frames received by `lan1` can no longer leave the left switch. They fill its memory, and then it takes nothing more from the CPU. The reverse
  is not possible: nothing goes from the right switch to the left one without the CPU. So the stop began on the right.
- **`cpu sent` that no longer moves is a consequence:** queues 20 and 28 are full and refuse. 43 + 37 = 80 = `eqm_cpu_pocc`.
- **Time:** an access point removes a client that has not been heard for 300 s. The last one was removed at 00:00:46, so it was still heard at about 23:55:45. SSH was lost at 23:56:30. The stop is between the two.

When the switch has no room, the DMA waits instead of dropping, and its channels share one entrance: this is what the vendor's table below is for. So **one output that no longer sends can stop everything else.**

## What we do differently from Tenda's system

The settings of the DMA channels are the same. These are not:

| | Tenda | i29 Pro, image 13 |
|---|---|---|
| Pause frames (a neighbour asks a port to stop sending) | Not announced, not obeyed on either cable ([reading of 2026-12-18](../../tests/fixtures/stock-eth-2026-12-18/read.txt)) | **Announced and obeyed** on both. `lan0` agreed on it with the PoE switch, the one that [drops its ports](../history/LAN0_LINK_DROPS.md) several times a day |
| When an output is too long, which DMA channel waits | A table in each switch: only the channel of that output | **Never written.** What the chip does by itself is not known |
| Limit of each queue of the left switch | 64 pieces of memory | None set |
| Port of the right switch that is opened and closed for `lan0` | 15, where its frames leave | **1, where no frame leaves.** Only the cable side of `lan0` is really told that it is down |

The last line changes how §38 reads: **setting `lan0` down and up at 00:21 did not stop or empty its output.** That it did not help says nothing against the first cause below.
It is not corrected: closing an output that holds frames could itself keep the memory of the switch. First read `switches` with `lan0` down.

## The causes, in order

| | Cause | For | Against | What decides |
|---|---|---|---|---|
| 1 | **`lan0`'s output no longer sends.** Its neighbour asks it to pause without end, or the output itself is stuck. Its frames fill the right switch | One blocked output explains the four ways. The PoE switch can ask the i29 to pause (`RXnegotiated:on`, §39) and we obey, Tenda does not. The PoE switch is known to misbehave | A pause ends 34 ms after the last request, and the link was cut at 00:21: the neighbour must have gone on asking after that. `lan0` had lost its link five times that day at level 3 (§36) and the traffic came back each time; no loss is in the log at the moment of the stop | `gswipr_p15`: `waits=1 ready=0`. `told_to_pause=1` accuses the neighbour, `0` the output |
| 2 | **Memory of the right switch never given back**, a little at each accident, until none is left for the DMA | Explains why it took 11 h and why only a restart helped. `lan0` had lost its link five times that day, each time with frames on their way | Nobody has ever seen such a loss. The right switch still passed 49 frames from `lan0` in 7 s during the stop (§39), so some memory was left | `used` with no traffic, hour after hour: does it climb? Does it come back after `lan0` is unplugged during a transfer? |
| 3 | **`DMA1TX` itself stopped:** a bus error, or a frame without an end | One DMA block holds the three ways | Channel 7 looked the same as when all works (§39): it waited, without an error. The other channels were not read. No bad descriptor in the long run below | The channel lines of `i29-net-watch`: which do not move, and `CIS` |

**What `short_path` 3 has to do with it is not known.** It doubles the traffic these parts can get, so it can bring any of the three forward. At level 0 the frames take the same way through both
switches: level 0 makes the stop rarer at most. No cause says that it cannot happen there.

**What §39 says besides:**

- **The frames that still passed were all for everybody** (35 broadcast, the others multicast), none for the i29 alone: its answers no longer left, so nobody could learn its address any more. Nothing came in by the DMA (port 9).
- **No loss counter tells whether the memory was full.** All are 0, as on an i29 that works, and the port that `lan0` sends through (15) is not among those that image 13 shows.
- **No phone came back between 00:00:46 and 00:20, and none is seen trying.** Such a request does not go through the switches: the Wi-Fi chip hands it to the CPU by a way of its own. So either the phones did not try, or the chip no longer
  delivered anything, because its data could no longer leave. The second is deduced, not measured. It would be a consequence of the stop, not its cause.

### Looked at and set aside

- **Memory and buffers of Linux:** 9,125 free buffers + 80 that wait = the figure of the day. Nothing is lost.
- **The scheduler of the output queues:** it still empties queue 35.
- **The descriptors of level 3:** see the long run.
- **Frames without a port:** when `eth0` comes up, IPv6 sends a few frames by `eth0` itself. The driver read their address as a port and could send them back to the CPU. Found by the long run,
  harmless, corrected (`0019`). They do not explain a stop 14 h later.

## A long run in the simulator

`soak=SECONDS` of the [emulated bridge](../../research/kernel-6.12/datapath/profile/README.md#hours-of-traffic): the real driver, DSA and bridge, compiled for the i29's processor, on simulated hardware that refuses
any wrong descriptor. All at once: both cables and the Wi-Fi, frames of all lengths, IPv6, VLAN tags, slow Wi-Fi clients, Wi-Fi reloads, `lan0` that loses its link, output queues that stop, and the level that changes.

**2026-12-24, six machines at once, 30 minutes each: no error.** The code that lends buffers and sends them again is that of image 13; the patches of the next image are in too.

| | Five machines at level 3 | One at level 0 |
|---|---|---|
| Frames received | 153 million | 27 million |
| Buffers lent to Linux | 74 million | 1.3 million |
| Frames sent in the buffer they came in | 44 million | 0.4 million |
| `lan0` lost its link | 1,818 times | 362 times |
| An output queue stopped for a while | 62,522 times | 12,489 times |
| Wi-Fi reloads | 10,555 | 2,167 |
| **Wrong descriptors, damaged frames, buffers not given back** | **0** | **0** |

To compare: at 21:15 the i29 had carried about 64 GB through `lan0` (§36), some 43 million full frames, and had lent 28 million buffers when it stopped. The level changed about 1,700 times in each machine,
which is why the last column has a few lent buffers.

**What it does not say:** the switches and the DMA are models that never get stuck by themselves. It clears our driver of handing them something wrong. It does not clear the chip. One processor is simulated:
races between processors are only covered by the shorter [driver test](../../research/kernel-6.12/datapath/README.md#test).

## What image 14 brings

All of it (T156) is on the i29 since 2026-12-24, 07:49.

| | What | Proof |
|---|---|---|
| `i29-net-watch` | **The reading for the next time, in one command.** Twice, 10 s apart, without an address. Reads only | Tests, the real driver in QEMU, and the i29 (§39) |
| `i29-net-watch --check` | Every minute. If frames for a plugged-in cable wait and none leaves for two minutes: keeps the reading in `/etc/i29_net_stall.txt`, warns (LED, log, webhook). **If the gateway cannot be reached either, it restarts the i29**, once an hour at most. A gateway that never answers a ping is asked for its address instead; without a gateway, the i29 restarts only when nothing leaves by any cable (T159) | The same, with a queue stuck on purpose. The restart itself: tests only |
| `0017`, file `switches` | What waits in both switches, and why | Simulated registers |
| `0018` | No more pause frames, as Tenda. It removes one possible cause without proving it | Simulated registers |
| `0019` | Frames without a port are dropped | QEMU, emulated bridge |

There is no repair without a restart: with the state of the switches unknown, emptying a queue by force could give a buffer back twice.

`switches` looks like this (made-up values, from the test):

```
gswipr pieces=512 used=512 frames=97 long_queues=80000001 pressure=70 held=0081 seen=4000 pmac=10
gswipr holds back: ch15=007e/80000001
gswipr_p15 holds_in=0 holds_out=18 waits=1 ready=0 link=1 told_to_pause=1 asks_to_pause=0
```

Image 14 writes `in` and `out` for `holds_in` and `holds_out` (new names: patch `0021`). **Neither counts what has passed.** Whether `lan0` still sends is said by `out` of `gswipr_p15` in the file `losses`, from patch `0021` on: it must rise
between the two readings of `i29-net-watch`. On image 14 it is always 0 ([why](HARDWARE_MAX_6.12.md#what-lan0-sends)); there, `out` of `queue=28` tells whether frames still leave the queue.

| Field | Meaning |
|---|---|
| `pieces`, `used`, `frames` | Memory of the switch, in pieces of 256 bytes; how many are taken; frames held |
| `long_queues` | One bit per queue above its limit |
| `pressure`, `held` | The memory is too full; which inputs are held back because of it |
| `seen` | Stays set once it has happened: bit 14 memory full, bit 15 no frame pointer left, bit 13 bad frame |
| `holds back: ch15=ports/queues` | Which outputs and queues hold back each channel; the vendor's values are at the end of this page. Nothing after the colon: no entry |
| `holds_in`, `holds_out` | At this moment: frames on their way in by this port, pieces of memory on their way out |
| `waits`, `ready` | A frame waits for this output; the output takes frames |
| `told_to_pause`, `asks_to_pause` | The neighbour asks us to stop; we ask the neighbour |

## On the i29, in this order

With image 13. It only reads:

1. **Done** on 2026-12-24 at 02:34, at level 0, while all worked (§39): what the channels look like when they work.
   On image 13 the program had to be copied to `/tmp` after each start. Image 14 holds it, and [E7](../guides/I29_TRIALS.md#image-14-nothing-is-cut) says what to read if the network stops again.
   On image 13, never run it while the Wi-Fi starts: it selects a DMA channel without the lock of the driver (corrected by `0017`).

With image 14, at level 0:

2. **Start and first hour done** on image 14: `used` 0 ([§40](HW_FINDINGS_2026-12-20.md)); the night is left. `i29-net-watch` after the start, after an hour, after a night. Note `used` of both switches with little traffic. If it climbs, cause 2 is proven, at level 0.
3. **Done, `used` came back each time (§40).** During a download, `ethtool -r lan0` three times (serial console): it cuts the link for some seconds, as the PoE switch does. `used` must come back each time. Do not pull the cable: it also feeds the i29.
4. **Done, nothing piles up behind port 15 (§40).** `ip link set lan0 down` during a download, `i29-net-watch`, then `ip link set lan0 up`. It says whether port 15 needs to be closed too.
5. **Done, no loss of speed: 400 to 407 Mb/s (§40).** `iperf3` from `lan1` to `lan0` before and after: does the end of pause frames cost speed?
6. A day at level 3 with somebody near the i29, `used` read every hour. Then only decide on level 3.

The commands of steps 1 to 4 were typed in the emulated bridge, with the `ethtool` and the BusyBox of the image.

If the memory of the right switch is found full (cause 1 or 2), the next change is the vendor's table, so that one output no longer stops the others. Its values, from `ltq_tmu_hal.c` of the sources published by
Netgear (D7000 v2, UGW 7.1.1), as `channel: queues / ports`:

| Switch | Values |
|---|---|
| Right | 0: `7fffeaab`/`007e` · 5: `0`/`0801` · 6: `6aaaaaa2`/`0` · 7: `0`/`0080` · 8: `0`/`0100` · 13: `0`/`2000` · 15: `80000000`/`0` |
| Left | 1 to 6: queue `4 × channel + 1`, port 0 · 9 to 14: queue `4 × (channel − 8) + 3`, port 0 |
| Left, limits | Queues 0 to 3: 255 pieces, 4 to 31: 64 |

**Do not copy them as they are:** they go with the vendor's numbering of the queues. With ours, `lan0`'s frames do not leave by queue 31.
