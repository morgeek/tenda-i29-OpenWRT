# Getting the most out of the i29's network hardware on Linux 6.12 (T95, T96, T98, T99, T100, T152, T172)

**Measured on the i29 on 2026-12-23** (`HW_FINDINGS_2026-12-20.md` §34): `short_path` 3 carries 719-898 Mb/s between the cables, against 393-417 with everything off. Levels 1 and 2 and `rx_spread` bring nothing.

**Do not leave level 3 on** (2026-12-24): after 11 h 24 with it the network stopped, and only a restart helped. It is the first suspect, not proven ([analysis](NETWORK_STOP_2026-12-23.md), D14).
The i29 runs at level 0. A short test stays possible, with somebody near it.

**Tried since** (2026-12-25, §45, §46): the cables without the processor, 929 to 941 Mb/s ([T71](HW_BRIDGE_OFFLOAD_6.12.md)), and [`shortcut`](#between-two-cables-past-the-network-stack) 1, 583 to 654. The first one is on by default since image 18.3, the second stays off.

The sections from "Budget per frame" to "Several CPUs receive" were written on 2026-12-22, without the router and before any measure; notes say what the i29 has answered since. Each statement says where it comes from: *read* (source code),
*simulated* (QEMU on a PC), *measured* (the i29, or another board when named), *deduced* (to be checked).

**Answer.** The wired ports stopped near 360 Mb/s (393 to 417 since the load is [in a line over the CPUs](../history/PACKET_STEERING_6.12.md)). Tenda's system carried 439 to 550 Mb/s from the Internet to a 5 GHz client with the CPU at 15 to 18 %; its cables were never measured. One CPU, `cpu0`, handles every received frame: it was 89 to 100 % busy
in the upload test and 77 to 91 % in the download test (measured). There are three roads, which add up:

1. **Do not use the CPU at all** for bridged traffic: the MAC table of the right switch ([T71, T101](HW_BRIDGE_OFFLOAD_6.12.md)). Largest gain, most unknowns.
2. **Make each frame cheaper** for the CPU, guests and limited clients included. That is this page. In simulation a frame can cross the i29
   [without any copy](#frames-that-only-pass-no-copy-at-all), for **57 % less CPU time**, and 69 % less with two smaller steps. Between two cables it can also
   [skip the network stack](#between-two-cables-past-the-network-stack): 56 % less with a copy, **92 % less** without.
3. **Share the work between the CPUs**, [connection by connection](#several-cpus-receive-connection-by-connection). In simulation `cpu0` then spends about **2,000 cycles per
   frame instead of up to 42,000**.

The patches are in [`research/kernel-6.12/datapath/`](../../research/kernel-6.12/datapath/README.md). Those that change the way of a frame are off in the driver, except `0018` and `0019`; the image switches on the ones whose trial has passed ([the list](../STATUS.md#what-runs), in `/etc/init.d/i29-net-tune`). The first one measures, because nothing told what `cpu0` spends its time on.

**If you have the router:** what is left to try, in what order, is in [the plan](../PLAN.md#what-is-left).

## Budget per frame

360 Mb/s of full frames is about 30,000 frames per second: `cpu0` has **33 µs per frame** at 800 MHz (calculated). In that time it must (read):

| Step | What it costs | Can it be avoided? |
|---|---|---|
| Copy the frame out of the hardware's buffer | Up to 1,514 bytes from memory that is never in the cache | Prefetch: patch `0002`. No copy at all: patch `0009` |
| Verify the TCP or UDP checksum, before grouping frames | Reads all the bytes again, now in the cache | The switch can do it: patch `0004` |
| Bridge, firewall hooks, queues | Unknown | RPS already moves part of it to other CPUs (measured: 184-221 to 281-336 Mb/s) |
| Copy the frame into a buffer to send it | 1,514 bytes | Patch `0010` |
| Write back 2,048 bytes of cache per frame sent | 64 lines, even for a 66-byte acknowledgement | Patch `0003` |

### Where the time goes (simulated)

[`datapath/profile`](../../research/kernel-6.12/datapath/profile/README.md) runs the real driver, DSA, GRO and bridge on a simulated processor with caches of the i29's size, and counts. One data frame
carried from `lan0` to `lan1`, with its half ACK, takes about 42,100 cycles (estimate). The i29 with everything on one CPU took about 47,000 (calculated from
its 184 to 191 Mb/s), so the picture is plausible.

| Part | Share |
|---|---|
| **The two copies of the frame** | **41 %** |
| GRO, which groups frames, then splits them again to send them | 8 % |
| Checksums, which only GRO asks for | 8 % |
| Reception by the kernel, before the bridge | 7 % |
| Cache write-back, driver, memory allocation, queues, registers of the chip: 3 to 4 % each | 17 % |
| Bridge, DSA: 2 % each | 4 % |
| Everything else: interrupts, locks, lists | 15 % |

What each step would save, same simulation. Two runs differ by 1 to 3 %: below that, a difference says nothing.

| Step | Time per frame | With half the L1 cache | Where |
|---|---|---|---|
| GRO off on the cables | -15 % | -8 % | [On the installed image](#gro-off-without-a-new-image) |
| Packet path compiled for speed (`-O2` on ten files) | -10 % | -13 % | Optional patch [`997`](../../research/kernel-6.12/soc/optional/997-net-packet-path-for-speed.patch): 19 KB of the 162 KB that image 14 leaves in the 2 MiB of the kernel |
| Both | -25 % | not run | |
| Checksum verdict of the switch (`rx_csum` 2) | -9 % | not run | Patch `0004` |
| `eth0` without `fq_codel` | -3 to -4 % | not run | `tc`, case `noqueue` of the [script](#test-on-the-i29) |
| Short write-back (`tx_short_sync`) | 0 to -2 % | not run | Patch `0003` |
| Short way, level 1 | -19 to -22 % | -13 % | Patch `0008` |
| Level 2: one copy left | -27 to -29 % | not run | Patch `0009` |
| **Level 3: no copy** | **-57 %** | **-47 %** | Patch `0010` |
| **Level 3, `-O2`, and `eth0` without `fq_codel`** | **-69 %** | **-60 %** | |

The truth lies between the two columns, because two threads share each L1 cache. The prefetch (`0002`) cannot be judged this way. At level 3 the gain is the same towards the
Wi-Fi (-59 %) and from it (-57 %), the Wi-Fi driver not counted.

What it may mean in Mb/s (calculated, from the 184 to 191 measured with everything on one CPU): **350 to 440 on one CPU alone at level 3**, 470 to 600 with the two other steps.
Measured since: the chip follows, 719 to 898 Mb/s at level 3 with the load on several CPUs (§34).

*These figures replace those of the first version of this page: the tool now takes out of the caches the lines that the driver gives back, as the processor does.*

## Frames that only pass: no copy at all

Patches `0008` to `0012` (T99). One file, `short_path`, holds the level. Each level adds to the one before, and can be changed while the router runs.

| Level | What changes |
|---|---|
| 0 | Nothing: the default |
| 1 | A received frame goes straight to `lan0`, `lan1` or its Wi-Fi interface, instead of first to `eth0`. Frames that only pass are no longer grouped and split again |
| 2 | These frames are not copied on reception: the kernel borrows the buffer of the hardware. The copy on sending remains |
| 3 | The frame leaves in the buffer it came in |

- **Which frames.** From one cable or Wi-Fi interface to another, through a bridge, 512 bytes or more. Frames for the router itself, routed traffic, multicast and short frames keep their way.
- **Copied all the same, by themselves:** a frame that goes to several ports, that `tcpdump` reads, or that has, gains or loses a VLAN tag. Nothing has to be turned off for that. With the VLANs of `/pro/`,
  level 3 therefore brings little: the bridge leaves a tag on each frame towards `lan1`, and the left switch takes it off (simulated).
- **Why the hardware should accept it.** Intel's own driver sends received frames in their buffer (read: `cbm_cpu_pkt_tx()`), and the kernel lends memory this way for virtual machines (`vhost`).
- **Limits built in.** At most 1,024 of the 9,216 buffers are lent at a time; the frames beyond are copied. The level is refused if the memory of the buffers is not set aside for good.
- **Seen from outside:** `tcpdump -i eth0` shows fewer frames. Use `lan0` or `lan1`.

What only the i29 can tell. **The first two have their answer, yes, since 2026-12-23** (§34: 8.8 million frames sent in the buffer they came in, all buffers back):

- whether the hardware takes back and reuses a buffer that the CPU did not fill;
- whether buffers come back well through the queue manager's other three CPU ports. From the first level 2, or the first `rx_spread`, each CPU uses its own, as in Intel's
  driver, **until the next restart**, even back at level 0;
- whether Linux cleans each received frame out of the caches a second time, as it does on processors with the MAAR feature. `dmesg | grep MAAR` tells, today. If so, a part of the gain is lost.

**Checked in simulation.** Every frame is compared with the original when it leaves. The traffic runs under KASAN with buffers that nobody may touch once they are given back, with two processors
that receive, release and change the level at the same time; and through the real bridge, DSA and TCP frames on an emulated MIPS whose caches are watched for stale lines. In both, bugs put in on purpose
are found: 16 of 16. Since T151, also with IPv6, VLAN tags, a bridge that filters VLANs, and a Wi-Fi client that takes nothing while 1,600 frames wait for it (on the i29, only behind a speed limit: queue 36 drops its frames above 32): 1,024 stay in the buffers of the hardware, the
others are copied, nothing is lost and the other connections go on. The Wi-Fi driver with patch `0012` passes its [fake firmware](../../research/kernel-6.12/wave600-gen6b/mock/README.md).

## Between two cables: past the network stack

Patch `0022` (T152): the file `shortcut`. Some minutes on the i29 (§45). Off at the start.

**Why.** At level 3 nothing is copied any more, and the CPU that forwards is still full: 57, 3, 98 and 6 % for one connection (measured, §34). What a data frame with its half ACK costs there
(simulated, 15,800 cycles):

| Part, `short_path` 3 | Cycles |
|---|---|
| Interrupts, lists, locks, the rest of the kernel | 3,000 |
| Copy of the headers | 1,900 |
| Bridge | 1,800 |
| Driver | 1,800 |
| Memory for the frame's description (`skb`) | 1,700 |
| Queue of `eth0`, sending | 1,400 |
| Reception by the kernel, before the bridge | 1,300 |
| Cache write-back | 1,100 |
| Registers of the chip | 1,000 |
| GRO, DSA | 700 |

Nothing stands out, so there is no single part to improve. But for all the frames between two addresses, that whole way ends with the same answer: this port, this tag. The driver can remember it.

| `shortcut` | A frame that goes from one cable to the other | Cycles per data frame |
|---|---|---|
| 0 | As today | 40,400 |
| **1** | Leaves in a copy, in a buffer of the CPU. **The buffers of the hardware live as today** | **17,700** (-56 %) |
| **2** | Leaves in the buffer it came in, as with `short_path` 3 | **3,200** (-92 %) |

**What it may mean** (calculated, one CPU at 800 MHz, the simulation counts about 15 % too little): 450 to 520 Mb/s with 1, the full cable with 2 for less than half a CPU. All of it on `cpu0`; the
three others are free for the Wi-Fi. Today three CPUs carry about 400 Mb/s. With 1, two thirds of the time is the copy.

- **The bridge stays the master.** It teaches the way: the first frames between two addresses carry a mark, and the driver sees by which port and with which tag they leave. After a tenth of a second,
  once none of them is left in the kernel, the next ones go from port to port. None overtakes another one.
- **It is asked again once a second**, with a real frame, for each way. If that frame comes out elsewhere, or not at all, the way is closed.
- **Any change closes all ways at once:** an interface up or down, an address that moves, a setting of the bridge. They are learned again a tenth of a second later.
- **No shortcut** while `tcpdump` listens, while a filter looks at the bridge or at a port, or when a port has a queue (a speed limit). Checked again each time the driver is called.
- **Which frames.** IPv4 and IPv6 without a VLAN tag, between two single addresses, both behind a cable. **Nothing changes for the Wi-Fi**, for groups, for what the i29 routes or answers itself.
- **Not the same as without it:** if the hardware has no free buffer for the copy, the frame is lost and counted (`no_buffer`), where the usual way waits a little.
- **With 2 the CPU is faster than the cable** (calculated: 4 to 5 µs for a frame that takes 12 on the line). After a moment of other work it can send 60 frames at once, and an
  [output queue](#output-queues-32-buffers) holds 32. If `drop` rises, a longer queue is the cure: `cutall+queues` in the script.
- `lan0`, `lan1` and `eth0` count these frames as before.

**1 or 2?** 1 can be tried before the stop of 2026-12-23 is explained: the hardware sees the same life of its buffers as today, only faster. 2 gives received buffers to an output, as `short_path` 3 did
that night: it waits for D14. If the switch can forward between `lan0` and `lan1` by itself (it did for a night: [§47](HW_FINDINGS_2026-12-20.md)), it does better than both. The shortcut then remains for when that steps aside, with a guest network for example.

**Checked in simulation.** Through the real bridge and DSA: the receiver moves to the Wi-Fi and back, and the bridge begins to filter VLANs, both with and without a notice; the bridge forgets its table;
ports that may not speak to each other; a port off; a smaller frame limit; `tcpdump`, filters, a queue: each time, the frames fare as without the shortcut from the first one on, and it comes back afterwards. When nobody tells the driver, which only
happens on purpose, up to a second of frames goes to the old place. On two processors under KASAN: every frame once, whole and in order, while all the switches change; frames that somebody keeps; a full
table of 256 ways; no buffer left. Of 26 drivers with a bug put in on purpose, none passes.

How to try it: [step 8](#test-on-the-i29).

## A copy that does not read what it overwrites

Patch `0024` (T172): `copy_prepare`. On by default (2) since image 18.3: +8.4 %, 100 MB without a damaged byte (§55).

The processor works on lines of 32 bytes. To write one, it first reads it from the memory into its cache, even if it is about to replace all of it. In a copy of a frame, half of what is read is read for nothing.
The instruction `pref` 30 says it beforehand: the line enters the cache without being read. Linux copies whole pages that way on this processor.

| Time per data frame, with its half ACK (simulated) | Off | `copy_prepare` 1: frames sent | 2: frames received too |
|---|---|---|---|
| Between the cables, everything else off | 41,100 | 37,800 | 37,000 |
| With `shortcut` 1 | 19,400 | 14,400 | not concerned |
| Towards the Wi-Fi, everything else off | 41,300 | 36,500 | 36,000 |
| With `short_path` 3 | 17,600 | 17,200: it copies nothing that is sent | not concerned |

Means of two runs, which differ by 5 % at most.

The instruction destroys what the line held. The driver uses it only on lines that the copy fills from end to end, never on the first or the last one, which may hold something else. The length of a line is the one that the
processor reports (32 bytes on the i29, read in its start-up log).

**Not simulated:** what a read from the memory of the i29 really costs, and whether its processor hides that cost by itself. So the gain on the i29 may be smaller, or nothing.

**Checked:** under KASAN, every length from every place in a line, sent and received frames, with lines that lose their content as on the real processor: nothing next to a frame changes.
The test fails when the driver takes one line too many on either side. Through the real bridge, the twelve ways and the random traffic of the [bench](../../research/kernel-6.12/datapath/profile/README.md): no frame is damaged.

## Several CPUs receive, connection by connection

Patches `0013` and `0014` (T100). Today `cpu0` receives every frame, and RPS hands it over to another CPU only then: `cpu0` is full while the others wait. With the file
`rx_spread`, `cpu0` only reads the descriptor and the headers of a frame, and leaves everything else to the CPU of its connection.

**Measured on the i29 on 2026-12-23 (§34): it brings nothing**, alone or with `short_path` 3. It stays off. What follows is the simulation, written before.

| | Copy, checksum, GRO, DSA | Bridge, sending | Good for |
|---|---|---|---|
| Today | `cpu0` | CPU chosen by RPS | |
| `rx_spread` = `e`, RPS as found | CPU of the connection | another one, chosen by RPS | one large transfer: two CPUs work on it |
| `rx_spread` = `e`, RPS off | CPU of the connection | the same one | many connections: the least work in all |

What a data frame and its half ACK cost (simulated, in cycles):

| `short_path` | `cpu0`, sharing off, RPS off | `cpu0`, sharing on | The CPU of the connection |
|---|---|---|---|
| 0 | 41,600 | **2,000** | 40,100 |
| 1 | 34,200 | **2,000** | 32,900 |
| 2 | 31,500 | **2,000** | 30,300 |
| 3 | 17,600 | **1,900** | 16,500 |
| 3, with `-O2` and `eth0` without `fq_codel` | 13,400 | **1,800** | 11,700 |

- **What it may mean** (calculated): `cpu0` is no longer the limit. At level 3 one CPU alone would carry close to 600 Mb/s for its connections, and three of them more than the
  cable. Two CPUs of the i29 share one core, so expect less than the sum.
- **A single connection gains little by the sharing itself.** Today two CPUs already work on it, about half each. Its gain comes from `short_path`.
- **Order.** The frames of a connection always take the same CPU: none overtakes another, not even when the CPUs are changed under traffic (simulated). Frames that are
  neither TCP nor UDP, and fragments, go by their MAC addresses.
- **Limits built in.** 512 frames may wait for each CPU. A CPU that is too slow loses the ones beyond, and `rx_spread` counts them.
- **The queue of an interface can fill up**, now that several CPUs put frames in it while one empties it. In simulation, with four CPUs and room for 1,000 frames, up to 374 of 8,141
  were lost there; none with more room. OpenWrt's `fq_codel` holds 4 MB, about 1,500 large frames (read, calculated). `tc -s qdisc` shows its `dropped`.
- **Not simulated:** the interrupt from one CPU to the other, and the time that a core waits for data that the other core has changed. Only the i29 tells their cost.

**Checked in simulation:** TCP and UDP over IPv4 and IPv6, with and without a VLAN tag, all levels of `short_path`, with two and with four processors. Every frame leaves once,
whole and in order, while the CPUs and the level change under traffic. A CPU that stops loses only its own frames. The test closes each received frame until the driver says that the
CPU may read it.
The 13 bugs put in on purpose are all found. KCSAN, which looks for unprotected accesses from two CPUs, reports none in the driver, and reports the rings once their
protection is taken away. It did not see a protection that is only too weak: for that, the code was read, not tested.

## What the chip offers and we do not use

| Block | Today | Verdict | Proof |
|---|---|---|---|
| **MAC table of the right switch** | Empty: everything goes up to the CPU | Main road: `right_fdb` by hand (T71), then `right_auto` (T101) | read, simulated |
| **Detour through memory towards `lan0`** | Absent. Bursts the switch sends to `lan0` by itself are dropped | **Needed by T71** as soon as `lan0` is a hardware destination: patch `0006` | read; measured on the AX50 by its author |
| **Checksum on reception** | The verdict comes with each frame and is thrown away | Patch `0004`: observe, then use | read, simulated |
| Checksum and TCP segmentation when sending | Off | Little use: only for traffic made by the router itself. Bridged frames already carry their checksum | read |
| **"Jumbo" pool, 8 MiB** | Reserved, probably never used | Patch `0005` lets it shrink, up to 7.75 MiB back out of about 97 MB | read, simulated |
| Load spreader (4 outputs towards the CPUs) | One output, one interrupt | Not by turns: frames of a connection would change order. By flow it needs switch rules that nobody has tried. Patch `0014` shares the frames [in software](#several-cpus-receive-connection-by-connection) instead | read |
| Copy engine (MCPY) | Serves only the Wi-Fi relay (UMT) | **No.** The vendor's driver starts each copy and waits for an interrupt: too much for 1,500 bytes | read, deduced |
| PAE (routing engine) | No session | Of no use to a bridge | measured |
| TOE, EIP-97 encryption, MPE | Off | No use for an access point | read |
| **Output queues (TMU)** | 32 buffers for each cable and 32 for both Wi-Fi bands together, silent losses above | Patch `0007`: count the losses, then try more. See [below](#output-queues-32-buffers) | read, simulated |
| Output shapers (TMU) | Unused | Hardware rate limits are possible, only useful after T71 | read |
| CPU, 4 threads | All given to Linux | Nothing more to gain: 800 MHz is Tenda's maximum | measured |

Wi-Fi (beamforming, 160 MHz, [more than 32 clients](../history/HARDWARE_READINGS_2026-12-22.md#more-than-32-clients)) belongs to the Wi-Fi tasks and is not covered here.

## Output queues: 32 buffers

**The image gives 2048 buffers to the queues 35 and 36 since image 18.3** (`i29-net-tune`, HWF §64). This section says how the limit was found.

Found on 2026-12-22 (T96), read in the driver and in the vendor's source.

**Measured the same day on the i29, towards LAN1: no loss worth the name.** 63, then 40 frames missing out of about 550,000, in 30 s at 263 to 309 Mb/s, which is within the margin
of the reading (`HW_FINDINGS_2026-12-20.md` §30.1). The limit below does not explain the rate of LAN1. **Towards the Wi-Fi, nothing was missing either** during downloads of a phone at 79 to 154 Mb/s
(§36, §37). Not read yet: [a burst of group frames](#group-frames-one-copy-for-each-client), one copy per client.

- Every frame the CPU sends waits in a queue of the transmission manager (TMU): 28 for `lan0`, 20 for `lan1`, and 36 for **both Wi-Fi bands**.
- Our driver gives these frames no "colour", and such frames may take only 32 buffers per queue. Above that the TMU drops the frame. The driver has already
  counted it as sent, so no Linux counter shows the loss. The limit is not exact: blocked queues held 37 and 43 frames (§38).
- The vendor's driver keeps the colour the switch gave to a received frame. Green frames may take 288 buffers, with random early drops from 144. The 144 are an average over 0.4 to 7 s (read in the vendor's settings): a short burst passes.
- 32 frames are little for a download from the Internet: at 300 Mb/s and 15 ms, about 360 frames are on their way (calculated). A cable at 1 Gb/s empties the queue about
  as fast as the CPU fills it, so losses are more likely towards Wi-Fi or a 100 Mb/s device (deduced).
- On the AX50, mordesku raised queue 28 from 32 to 1024 buffers. It is one of the two corrections behind the rates quoted in the sources.

**Read it without a new image.** While a large download runs on a Wi-Fi client:

<!-- run.sh: start -->
```sh
s=$(ls /sys/bus/platform/drivers/grx500-datapath/*/status)
count() { sed -n 's/.*eqm_cpu_enqueued=\([0-9]*\) q20_enq=\([0-9]*\) .* q36_enq=\([0-9]*\) .*/\1 \2 \3/p' $s; cat /sys/class/net/lan0/statistics/tx_packets; }
a=$(count)
sleep 30
set -- $a $(count)
echo "sent by the CPU $(($5 - $1)), lan0 $(($8 - $4)), lan1 $(($6 - $2)), Wi-Fi $(($7 - $3)), missing $(($5 - $1 - $8 + $4 - $6 + $2 - $7 + $3))"
```
<!-- run.sh: end -->

`missing` is what the queues of `lan1` and Wi-Fi dropped, within a few hundred frames because the counters are not read at the same instant. Losses towards `lan0` are not in
it: the line `queue=28` of the file `queues` has them, below.

**With patch `0007`**, the file `queues` gives the limit, what waits and what was dropped, queue by queue, and changes the limit:

<!-- run.sh: start -->
```sh
d=$(dirname $(ls /sys/bus/platform/drivers/grx500-datapath/*/cpu_cost))
cat $d/queues
echo "36 256" > $d/queues
sleep 30
cat $d/queues
echo default > $d/queues
```
<!-- run.sh: end -->

`dropped` and `port_dropped` are given by colour: none, green, yellow, red. `received` shows the colours the switch gives. On the i29 all frames arrive green (§38): keeping that
colour as the vendor does is another way out. More buffers also mean more delay: 256 frames last 10 ms at 300 Mb/s (calculated).

### Group frames: one copy for each client

T147, audit A9. Read in the code and simulated, never counted on the i29.

- **The fault:** ARP, mDNS and the like go to the Wi-Fi as one copy for each client, all at once, in queue 36, which takes 32. The copies start with the first client each time, so the last ones lose theirs, the same
  ones for every frame. No counter of Linux says so. One broadcast makes as many copies as there are clients on **both** bands.
- **The cure, off by default** (patch [`0020`](../../research/kernel-6.12/datapath/README.md)): `dc_mcast_fair` gives these copies a colour that lets 144 wait, enough for one frame to 64 clients on each band. The data keeps its
  32. If the queue is full all the same, the driver counts the clients that get nothing (`tx_dropped` of the network) and the next frame starts with them.
- **Above 32 clients it is always on** (patch `0023`, T170, with the image that takes 64 of them for each band): 32 copies cannot serve them all.
- **Its price:** while more than 32 copies wait, the queue takes no data. That is short if the chip empties it fast, which only the i29 can say.

**1. Is anything lost today?** On image 13 or 14, with the household on the Wi-Fi and the script [of the next section](#where-a-frame-can-be-lost) in `/tmp`. The i29 looks for 40 addresses at once, three times: 120 broadcasts
or more, each with one copy for every client.

<!-- run.sh: start -->
```sh
net=$(ip -4 addr show dev br-lan | sed -n 's/.*inet \([0-9.]*\)\.[0-9]*\/.*/\1/p')
ask() { for n in 1 2 3; do sleep 1; for i in $(seq 200 239); do ping -c 1 -W 1 $net.$i > /dev/null & done; wait; done; }
ask &
sh /tmp/frame_losses.sh 12 "group frames"
```
<!-- run.sh: end -->

`output queue36 to the Wi-Fi: dropped` gives the copies that nobody received. **If it is not in the list, nothing is lost with this number of clients**, and `dc_mcast_fair` only matters for more of them (W8).

**2. With an image that has the switch**, the same lines after this one, then `echo 0` in place of `echo 1`:

```sh
echo 1 > /sys/module/wave600_wifi/parameters/dc_mcast_fair
```

Better if `queue36` drops nothing any more, and `tx_dropped` of the Wi-Fi networks does not rise either. Then the same during a download on a phone: its rate must not fall. If both hold, turn it on by default.

A second switch, `dc_mcast_copies` (patch [`0031`](../../research/kernel-6.12/wave600-gen6b/README.md), audit A23), limits the copies per second and network, 0 being no limit. It is for a device that floods the network:
1,000 ARP requests a second are 32,000 copies for 32 clients. A normal household stays far below 10,000 (calculated).

## Where a frame can be lost

Every place has a counter, since patch `0015` (T151). [`tools/hwtest/frame_losses.sh`](../../tools/hwtest/frame_losses.sh) reads all of them before and after a transfer, names the
places where frames were lost, and compares the number of frames from one place to the next. It only reads, and prints no address. It also works on image 13, which has no `losses`.

| Place, in the order a frame meets them | Counter |
|---|---|
| Socket of the i29: damaged frame, full switch, filter | `ethtool -S lan0`, or `lan1`; `losses`. [What `lan0` sends](#what-lan0-sends) |
| Inner ports of both switches, which have no interface | `losses` (patch `0015`) |
| Queue from the switch to the CPU | `queues`, line `queue=35` |
| Driver: descriptor not understood, no memory, sender that no Wi-Fi network knows | `losses`, line `driver` |
| Frame of a port that has no interface | `rx_nohandler` of `eth0` (patch `0015`) |
| `rx_spread`: the chosen CPU does not follow | `rx_spread` |
| **RPS: the CPU that forwards does not follow.** More than 1,000 frames wait for it | second column of `/proc/net/softnet_stat`, one line for each CPU, **and `rx_dropped` of the interface the frame came in by** |
| Bridge: filter, port closed, sender paused in `/pro/` | None of its own: compare what came in with what went out |
| Speed limit of a Wi-Fi network, queue of `eth0` | `tc -s qdisc`, `dropped` |
| Driver, on sending: no free buffer | `queues`, `no_buffer`. A frame for the Wi-Fi is then lost (`tx_dropped`), a frame for a cable is sent again |
| Output queue: 28 `lan0`, 20 `lan1`, 36 both Wi-Fi bands | `queues` |
| Wi-Fi interface: the frame is for somebody who is not there | `tx_dropped` of the interface. Not always a loss: the bridge sends the frames of an address it does not know everywhere |

With a transfer of 30 s, for example the UDP test of the hardware log §34 (`iperf3 -u -b 600M -t 30`), started just after the script:

```sh
ssh root@<i29> 'cat > /tmp/frame_losses.sh' < tools/hwtest/frame_losses.sh
```

<!-- run.sh: start -->
```sh
sh /tmp/frame_losses.sh 45 "UDP, LAN0 to LAN1"
```
<!-- run.sh: end -->

- **If `missing` is 0 everywhere and nothing is listed as lost, the i29 has lost nothing:** what `iperf3` misses was lost by the computer that receives, or in its cable. This is the reading that settles
  the 736 UDP frames of §34.
- `cpu2 did not follow`, with `rx_dropped` on an interface: [next section](#frames-lost-because-the-cpu-that-forwards-does-not-follow).

### What `lan0` sends

T162. On image 14, `losses` says `gswipr_p15 out=0` and `ethtool -S lan0` shows no frame sent, although `lan0` carries 400 Mb/s ([hardware log §40](HW_FINDINGS_2026-12-20.md)).

- **The cause, read in the vendor's source and seen on the i29:** a frame that the CPU sends to `lan0` has the mark "redirect", and the counters of port 15 pass over such frames. They only count what the switch
  sends by itself, which never happens without hardware forwarding. Tenda's system shows it too: 57,826,496 unicast frames, but no broadcast and no multicast frame, although Linux had sent 347,887 frames by that port
  ([readings of 2026-12-16](https://github.com/morgeek/tenda-i29-OpenWRT/tree/legacy/tests/fixtures/stock-2026-12-16)).
- **Where they are counted:** in the table of the redirected frames, and the vendor counts this port with that table alone. It does not trust one reading of it: it reads each counter 20 times.
- **From patch `0021` on**, `out` of `gswipr_p15` and `gswip_tx_redirect` of `ethtool -S lan0` come from that table, by the median of 15 readings. `gswip_tx_redirect_drop` is what the port dropped; `tx_drop` may count the same frames.
- **Not seen yet on the i29:** that this count follows what `lan0` sends. Trial E51 of [the list](../guides/I29_TRIALS.md#on-any-image-nothing-is-cut) says it in a minute.
- `frame_losses.sh` no longer calls these frames lost on image 13 or 14: it says that the image does not count them.
- **When the network stops:** `out` in two readings of `losses`, 10 s apart, tells whether `lan0` still sends. In `switches`, `in` and `out` of a port never counted anything: they are what the port holds at that moment. Their names are now `holds_in` and `holds_out`.

## Frames lost because the CPU that forwards does not follow

T153, for the fast Wi-Fi upload at level 3: `refused` up by 2,590, 821 `rx_dropped` on `phy1-ap0` and 23 on `lan0` ([hardware log §37](HW_FINDINGS_2026-12-20.md)). Read in the code and repeated in simulation.

- **`refused` is not a loss.** 1,024 buffers are out already, so the driver copies the frame, as at level 1. For a few thousand frames in a million, this costs nothing that can be measured.
- **`rx_dropped` is one.** CPU0 receives, and CPU2 forwards what comes from the Wi-Fi (RPS). Linux lets 1,000 pieces wait for a CPU (`net.core.netdev_max_backlog`). It drops what comes beyond, before the
  bridge, and counts it for the interface it came in by. It is not a lack of memory: that would be counted for `eth0`, never for `lan0`.
- **Why at level 3 and not at level 0.** Without `short_path`, GRO first groups the frames of a connection. Frames that only pass stay alone, so that each can leave in its own buffer. The same queue
  then holds about 1.5 MB, which is 28 ms at 419 Mb/s (calculated). Simulated, with 1,200 frames of one connection while the second CPU is held: about 40 pieces and no loss at level 0, 1,200 pieces and
  199 frames lost at level 3, none lost with room for 2,000.
- **What it costs:** 821 frames of about 540,000, once. The phone slows down for a moment. That run was the fastest of the four.
- **Not known:** what held CPU2 for some 30 ms. It was busy at 52 % on average. If `Busiest second` shows it near 100 %, the radio was faster than CPU2 can forward. If not, something else ran on it.

**Nothing to do at level 0, where the i29 runs:** this loss comes with level 3, which stays off until the network stop is explained ([D14](NETWORK_STOP_2026-12-23.md)).

After that, to try a queue twice as long: `J1` connected, somebody beside the i29, and an upload of 15 s from the phone at 2 m, started just after each of the two readings.

<!-- run.sh: start -->
```sh
d=$(dirname $(ls /sys/bus/platform/drivers/grx500-datapath/*/cpu_cost))
echo 3 > $d/short_path
sh /tmp/frame_losses.sh 25 "upload, room for 1000"
echo 2000 > /proc/sys/net/core/netdev_max_backlog
sh /tmp/frame_losses.sh 25 "upload, room for 2000"
echo 1000 > /proc/sys/net/core/netdev_max_backlog
echo 0 > $d/short_path
```
<!-- run.sh: end -->

**Keep 2,000 only if the upload gets faster, and never more.** The frames that wait beyond 1,024 are copies: up to 7 MB for one CPU, on a router that has 18 to 24 MB left (calculated). They also wait twice as
long. The real cure is less work for each frame (T152).

## GRO off, without a new image

GRO groups the frames of a connection before the bridge, which helps a computer that receives them. An access point only passes them on: here the CPU verifies the checksum of
every frame and chains the frames, only to separate them again before the cable. Without that work, the simulation finds 15 % less time per frame. (With the patches, level 1 of `short_path` does this and more.)

The images before the 12th have no `ethtool`, but their `netifd` has the option. Nothing is saved: a restart puts everything back. While a wired download runs, with a second session at hand because
**the cables stop for a few seconds** at each change (deduced; a plain `network reload` did not cut them, §33.3):

```sh
uci changes network
uci show network | grep "name='lan[01]'"
```

Both must print nothing. If they print something, stop: the lines below would drop or cover those settings.

```sh
gro() {
	for i in lan0 lan1; do
		uci set network.gro_$i=device
		uci set network.gro_$i.name=$i
		uci set network.gro_$i.gro=$1
	done
	ubus call network reload
	uci revert network
	sleep 10
	ubus call network.device status '{"name":"lan0"}' | grep '"gro"'
}
busy() {
	a=$(awk '/^cpu0 /{print $5 + $6, $2 + $3 + $4 + $5 + $6 + $7 + $8 + $9}' /proc/stat)
	sleep 20
	set -- $a $(awk '/^cpu0 /{print $5 + $6, $2 + $3 + $4 + $5 + $6 + $7 + $8 + $9}' /proc/stat)
	echo "cpu0 busy: $((100 - 100 * ($3 - $1) / ($4 - $2))) %"
}
busy
gro 0
busy
gro 1
```

Note the rate of the download beside each `busy`. A gain is a higher rate, or the same rate with a less busy `cpu0`. It acts on what comes in by cable (a download), not by Wi-Fi.
If it helps, `option gro '0'` in a `config device` section for each cable makes it permanent.

Typed in QEMU with the image's own `netifd`, `uci` and `ubusd`: it works both ways, the bridge stays, and `/etc/config/network` does not change. **Not tried on the i29.**

## The patches

| Patch | Effect | Turned on by |
|---|---|---|
| `0001` measure | Time per frame and per stage, free buffers | `cpu_cost` |
| `0002` prefetch | Copies a received frame with prefetch, never beyond its end | `rx_prefetch` |
| `0003` short write-back | Writes back only what was written | `tx_short_sync` |
| `0004` checksum | 0 off, 1 observe (software checks the switch), 2 use | `rx_csum` |
| `0005` jumbo pool | Accepts 256 KiB to 8 MiB | Size in the device tree, unchanged |
| `0006` `lan0` detour | mordesku's correction for the AX50 | Device tree property, absent |
| `0007` output queues | Losses of each output queue, and its limit | `queues` |
| `0008` short way | Straight from the switch to the bridge | `short_path` 1 |
| `0009` lend | No copy on reception | `short_path` 2 |
| `0010` resend | No copy on sending | `short_path` 3 |
| `0011`, `0012` Wi-Fi | The same towards the Wi-Fi. `0012` touches the Wi-Fi driver: seven lines | with `short_path` 2 and 3 |
| `0013` | Preparation: one function per frame, counters for several CPUs. Changes nothing by itself | |
| `0014` sharing | Received frames shared between CPUs, connection by connection | `rx_spread` |
| `0015` losses | Counts the frames that disappeared without a trace, in the driver and in both switches. [How to read them](#where-a-frame-can-be-lost) | `losses`, always there |
| `0016` | Frees a frame that the Wi-Fi sends before the driver is ready. A rare leak | Always on |
| `0017` | What waits in the two switches, and why. Reads only | `switches`, always there |
| `0018` | No pause frames on the cables, as with Tenda's system | Always on |
| `0019` | A frame that has no port is dropped | Always on |
| `0020` fair copies | [Group frames](#group-frames-one-copy-for-each-client): 144 copies may wait for the Wi-Fi in place of 32 | `dc_mcast_fair` of the Wi-Fi driver |
| `0021` | Counts [what `lan0` sends](#what-lan0-sends). Reads only | `losses`, `ethtool -S lan0`, always there |
| `0022` shortcut | [Between two cables](#between-two-cables-past-the-network-stack), past the network stack | `shortcut` |
| `0023` | With more than 32 Wi-Fi clients in all, `dc_mcast_fair` is always on | By itself |
| `0024` copy | [A copy that does not read what it overwrites](#a-copy-that-does-not-read-what-it-overwrites) | `copy_prepare` |
| `0025` frames in the chip | [How many frames the Wi-Fi chip may hold to send](../history/WIFI_LOCAL_DOWNLOAD_6.12.md#the-plan-full-speed-on-both-bands-without-loss), and their return when it restarts | `tx_frames` of the Wi-Fi driver, from the next start of the chip |
| `0026` | One lock for the registers of the switch tables. A correction | Always on |
| `0027` | The order in which the chip and the switch are stopped before a restart of the chip | With `tx_frames` |
| `0028` | Writes in the kernel log the frames of an unknown Wi-Fi network (D16) | Always on |
| `0029` | Fewer empty ticks of the timer that serves the Wi-Fi (S17) | `umt_adaptive`, on by default |
| `0030` | Frames that the chip was about to give back [when it stopped](../../research/kernel-6.12/datapath/README.md) (T257) | `tx_frames_late` of the Wi-Fi driver: 1 waits, 2 finds them too |
| `0031` | The VLAN table of the switch of `lan1`, [by number](../../research/kernel-6.12/datapath/README.md) (W29) | Only when the bridge filters VLANs |

`0002`, `0003`, `0004`, `0007` to `0014`, `0020`, `0022` and `0024` can be switched while the router runs, so one image is enough to compare them. A restart puts the defaults of the image back.

**Corrected on 2026-12-22 (evening):** in the first versions of `0009`, each CPU used its own return port **even with everything off**. An audit found it. `dev` has the corrected one.

**Checked:** the whole driver runs in QEMU under KASAN with simulated registers, and the commands below are typed there. The test catches the bugs put in on purpose.
The drivers compile for the i29. **On the i29:** `0001` to `0014` run there since image 13 (§33 to §38). `0015` to `0019` run there since image 14 (§40), `0020` to `0026` since image 16 (§55), `0027` to `0029` since image 18.1 (§63). `0030` and `0031` have not run there yet. The detour `0006` has never been switched on.

## Test on the i29

For the person who has the router and `J1`. Use an image built with these patches, two wired PCs, and `iperf3` from the `lan1` side to the `lan0` side
(`iperf3 -c <other PC> -P 4 -t 600`). Keep it running for the whole test.

**1. One pass, about 4 minutes.** [`tools/hwtest/net_bench.sh`](../../tools/hwtest/net_bench.sh) tries each switch in turn, twice, and puts everything back, even if it is killed.
It writes nothing outside `/tmp`. `short_path` and `rx_spread` are not in this pass: they have their own steps, the second and the third.

```sh
ssh root@<i29> 'cat > /tmp/net_bench.sh' < tools/hwtest/net_bench.sh
ssh root@<i29> sh /tmp/net_bench.sh
ssh root@<i29> cat /tmp/net_bench.txt
```

The report holds no address and no network name: it can be put in the repository. How to read it:

| Seen in the table | What it says |
|---|---|
| `us0` lower than in `base`, by more than the `+-` | That switch saves time of `cpu0`. It counts even when the rate does not move |
| `rx_copy` is most of `poll` | Copies are the cost: `short_path`, step 2 |
| `rx_stack` is most of `poll` | Checksums and spreading come first |
| `drop` in `base`, none in `queues` | The 32 buffers lose frames |
| `no_buffer` above 0 | The driver found no buffer to send, and stopped for up to 10 ms |

Then the same with small frames (`iperf3 -u -b 0 -l 64`), where `short` should show most, and with a Wi-Fi client instead of one PC.
If connections break or `iperf3` reports errors while a switch is on, note which one: that would be a cache fault.

**2. The short way, level by level.** With `J1` connected and somebody beside the i29. Look at each level before you go to the next. **Short tests only: go back to 0 at the end** (D14).

<!-- run.sh: start -->
```sh
d=$(dirname $(ls /sys/bus/platform/drivers/grx500-datapath/*/cpu_cost))
dmesg | grep MAAR || echo "no MAAR"
cat $d/short_path $d/cpu_cost
echo 1 > $d/short_path
sleep 30
echo 2 > $d/short_path
sleep 30
cat $d/short_path $d/cpu_cost
echo 3 > $d/short_path
sleep 30
cat $d/short_path $d/cpu_cost
echo 0 > $d/short_path
sleep 5
cat $d/short_path $d/cpu_cost
```
<!-- run.sh: end -->

| Seen | Meaning |
|---|---|
| `iperf3` goes on, `loans` rises at level 2, `resent` at level 3, and `lent` is back to 0 at the end | It works. Go on with a real file |
| The transfer stops at level 3, not at level 2 | The hardware does not take back a buffer it has filled itself. Go back to 0, and tell us |
| Nothing passes any more, and in `queues` a queue holds frames while its `out` does not move | The stop of 2026-12-23. Level 0 does not help: [`i29-net-watch`](NETWORK_STOP_2026-12-23.md#on-the-i29-in-this-order) on the serial console, then restart |
| `free_standard` is much lower at the end than at the start | Buffers are lost, perhaps by the return ports used for the first time: `echo 0`, **restart**, tell us |
| `refused` rises | More than 1,024 buffers wait somewhere: for a CPU that does not follow, or behind the speed limit of a Wi-Fi network. These frames are copied, not lost. A slow Wi-Fi client does **not** make it rise: queue 36 drops its frames above 32 |

Then a real file of at least 1 GB, cable to cable, and cable to Wi-Fi both ways, with `sha256sum` on each side: `iperf3` does not look at what it receives. Last, the gain:
`sh /tmp/net_bench.sh -c "base direct lend resend"`.

**3. Several CPUs.** This step does not need the second one, but do them apart: one change at a time.

<!-- run.sh: start -->
```sh
echo e > $d/rx_spread
sleep 30
cat $d/rx_spread
echo 0 > $d/rx_spread
cat $d/rx_spread
```
<!-- run.sh: end -->

`e` means `cpu1`, `cpu2` and `cpu3`, as in `rps_cpus`.

| Seen | Meaning |
|---|---|
| `frames` rises on several CPUs, `waiting` stays low, `dropped` at 0 | It works |
| `frames` rises on one CPU only | One connection, or few: run `iperf3` with `-P 8` |
| `dropped` rises | One CPU does not follow. Look at its load: too many connections on it, or another task |
| `iperf3 -u` reports frames out of order, and none with `rx_spread` at 0 | A fault of ours: tell us |

Then the gain, with one connection (`iperf3` without `-P`) and with eight (`-P 8`): `sh /tmp/net_bench.sh -c "base spread whole"`. `whole` also turns RPS off on the ports, and puts
it back. Measured on 2026-12-23: `rx_spread` brings nothing, alone or with level 3 (§34), so there is no case with both to run.

**4. One switch by hand**, here the prefetch. The short write-back is `tx_short_sync`, in the same place.

<!-- run.sh: start -->
```sh
p=/sys/module/grx500_datapath/parameters
echo Y > $p/rx_prefetch
echo 1 > $d/cpu_cost
sleep 30
cat $d/cpu_cost
echo N > $p/rx_prefetch
echo 0 > $d/cpu_cost
```
<!-- run.sh: end -->

`poll` contains `rx_copy`, `rx_stack` and `rx_return`. `rx_stack` also contains the sending when RPS is off.

**5. Checksums, observe only.** The script does it too (case `csum`). The CPU load rises, which is normal: software checks everything a second time.

<!-- run.sh: start -->
```sh
echo 1 > $d/rx_csum
sleep 30
cat $d/rx_csum
echo 0 > $d/rx_csum
```
<!-- run.sh: end -->

| Seen | Meaning |
|---|---|
| `good` rises, `unverified`, `missed` and `false_alarm` stay at 0 | The switch verifies. Go on with damaged frames |
| `unverified` rises | The switch gives no verdict. `dmesg` shows one example: send it to us |
| `missed` above 0 | **Never use mode 2.** `dmesg` shows the first cases |

Damaged frames: from a Linux PC, `tc qdisc add dev <port> root netem corrupt 1%` (not tried by us), then the same reading. `bad` must rise and `missed` stay at 0.
Only then try mode 2 (`net_bench.sh -c "base trust"`) and compare `rx_stack`.

**6. Jumbo pool.** `free_jumbo` in `cpu_cost` must never move under load, on cable and Wi-Fi. If so, a test image can carry a 1 MiB pool
(`cbm_jumbo_pool` in the device tree). If the network goes silent with it, the chip does use it.

**7. `lan0` detour.** Only with T71, and on a test image with `lantiq,gswr-wan-eqm-route = <8 1 5 0 2>` in the datapath node. The CPU's own frames to `lan0` use
the same queue, so test the plain bridge first. The file `wan_detour` shows the counters; `redir_rx_drop` and `redir_tx_drop` must stay at 0.

**8. The shortcut between two cables**, on an image that holds patch `0022` (E68 of [the trials](../guides/I29_TRIALS.md#on-any-image-nothing-is-cut)). `iperf3` runs between the two PCs. All other switches off.

<!-- run.sh: start -->
```sh
echo 1 > $d/shortcut
sleep 5
cat $d/shortcut
sleep 30
cat $d/shortcut $d/short_path
echo 0 > $d/shortcut
cat $d/shortcut
```
<!-- run.sh: end -->

| Seen | Meaning |
|---|---|
| `open` is 1 or 2, `frames` rises by thousands per second, `asked` by one per second and way | It works |
| `open=0` while `iperf3` runs | Somebody listens or filters (`tcpdump`, `br_netfilter`, a queue on a port), the frames have a VLAN tag, or the CPUs that forward never empty their queues. Tell us, with `changes` read twice |
| `changes` rises all the time | Something in the bridge or an interface changes without end: each time, all ways are learned again |
| `iperf3` stops, or a phone that goes from the Wi-Fi to a cable, or back, has no network for more than a second | A fault of ours: go back to 0 and tell us |

Then the gain, with one connection and with eight: `sh /tmp/net_bench.sh -c "base cut"`. `us0` must fall by half. Mode 2 is `cutall`: a short test only, like `resend`, with somebody beside the i29 (D14).

**9. The copy that does not read what it overwrites**, on an image that holds patch `0024` (E78 of [the trials](../guides/I29_TRIALS.md#on-any-image-nothing-is-cut)). `iperf3` runs between the two PCs. All other switches off.

<!-- run.sh: start -->
```sh
p=/sys/module/grx500_datapath/parameters
echo 1 > $p/copy_prepare
echo 1 > $d/cpu_cost
sleep 30
cat $d/cpu_cost
echo 0 > $p/copy_prepare
echo 0 > $d/cpu_cost
cat $p/copy_prepare
```
<!-- run.sh: end -->

`iperf3` must not lose a second. Then the figures, with one connection and with eight: `sh /tmp/net_bench.sh -c "base prepare prepareall cut cut+prepare"`. `us0` says it: `prepare` below `base`, and `cut+prepare` below `cut`.
Less than 3 % apart says nothing. If `prepareall` is not better than `prepare`, 1 is enough.

## In what order

In [the plan](../PLAN.md#what-is-left), nowhere else. What the i29 has answered: nothing is lost towards the Wi-Fi (§36, §37); `short_path` 3 doubles the speed of the cables and waits for D14 (§34); `rx_spread` brings nothing (§34); `shortcut` 1 gives 583 to 654 Mb/s (§45);
[`right_auto`](HW_BRIDGE_OFFLOAD_6.12.md#then-right_auto) gives 929 to 941 without the processor (§45, §46) and steps aside while there is a guest network, so `shortcut` stays useful.

## Later, only if the measurement justifies it

- **Tagged frames without a copy.** With a VLAN on the cable, a frame loses or gains 4 bytes on its way and is copied when it leaves. Intel's driver sends such a frame as it is (read). Easy to allow, once D14 is explained.
- **Sharing in hardware.** The load spreader accepts a map from flow number to CPU (read), but switch rules must give the numbers. Only worth it if `cpu0` is still full with `rx_spread`.
- **Sending from several CPUs at once.** They all share the one queue of `eth0` and one lock of the driver. At level 3 the CPU that forwards is the limit (§34); `shortcut` takes it out of the way.
- **`bridger`** cannot run: the kernel has no BPF. Adding it costs about 200 KB (estimate), more than the 162 KB left under 2 MiB.

## Sources

- Our measurements: `HW_FINDINGS_2026-12-20.md`, from §26 on, and [`HARDWARE_USE_6.12.md`](../history/HARDWARE_USE_6.12.md).
- Vendor's GPL source, Intel UGW: [`paldier/K3C`](https://github.com/paldier/K3C/tree/ca7353eb397090c363632409d9ca568d3cca09c7/ugw/target/linux/lantiq), patches 7015 to 7025.
- Received frames sent in their own buffer: patch 7016 of the same source (`cbm_cpu_pkt_tx()`, `cbm_setup_desc()`). The loans follow `struct ubuf_info` of Linux 6.12, as `drivers/vhost/net.c` uses it.
- Shortcut: our own code. A program that remembers what the bridge has decided is the idea of OpenWrt's [`bridger`](https://github.com/nbd168/bridger).
- The copy that does not read: our own code. `pref` 30 is described in the MIPS32 instruction set (`PrepareForStore`), and Linux 6.12 uses it in `arch/mips/mm/page.c`.
- Sharing between CPUs: our own code, on the model of RPS (`net/core/dev.c`). Once it is on, each CPU gives buffers back through its own port, as `cbm_buffer_free()` in patch 7016 does.
- Queue limits and drop counters: patch 7015 of the same source (`ltq_tmu_hal`), and [`83b3300`](https://github.com/mordesku/openwrt-tp-link-ax50/commit/83b330090ee982a4d105f757ee3fcd303f137753) for the idea of a higher limit.
- Detour: [`83b3300`](https://github.com/mordesku/openwrt-tp-link-ax50/commit/83b330090ee982a4d105f757ee3fcd303f137753) by mordesku. Its rates (192 to 786-840 Mb/s, Wi-Fi to WAN, on an AX50) come from this detour **and** a Wi-Fi correction together.

## Dated readings, 26 and 27 December

As they were written on those days, on the two candidates of image 17. **Where they differ from the sections above or from a later measure, the later one holds:**

- `tx_frames` is 2048 since image 18.2, and the queues 35 and 36 since 18.3 (HWF §63, §64). Below, it is still 0 or 32.
- IRQ 47 goes to **CPU 1** since image 18.2 (HWF §63). What was refused below is CPU 2.
- D16 is closed (`0062`), the count of the channel is read (`0059`), and the timer has fewer empty ticks (`umt_adaptive`).

### Splitting `IRQ 47` (`grx500-ports`) onto Core 1 (`CPU2`) — live test on `image17-rc1` (`49440d2`, 2026-12-26, `T231`)

Under a 5 s mono-flow HTTP download (`uclient-fetch`, `lan0 RX -> CPU`, `right_auto=off`, `rx_csum=2`, `copy_prepare=2`, `rx_prefetch=Y`, `tx_short_sync=Y`, `gro=off`):

- Default `smp_affinity=f`: **100 % of `IRQ 47` (`grx500-ports`) and `IRQ 38` (`wave600_wifi`) land on `CPU0`** (Core 0 VPE 0), saturating **`cpu0=99.8 %`** (or `cpu1=99.2 %` on Core 0 VPE 1) while a Core 1 thread stays largely idle.
- Writing `4` (`CPU2`, Core 1 VPE 0) to `/proc/irq/47/smp_affinity` is **honored by `MIPS GIC 187`**: `100 %` of `IRQ 47` moved to `CPU2` (`+4,551` on `CPU2`, `0` on `CPU0`), leaving `IRQ 38` (Wi-Fi) alone on `CPU0` (`+34`).
- Reversible A/B and A-B-A-B runs (`0` kernel/FW errors, restored to `f`):
  - `f` (`CPU0`): `174.1`, `185.8`, `177.2 Mb/s` (**median `177.2 Mb/s`**, `+5,403` IRQ/5 s)
  - `4` (`CPU2`, Core 1): `223.4`, `203.2`, `177.8 Mb/s` (**median `203.2 Mb/s`**, **`+14.7 %`**, `+4,551` IRQ/5 s)
- **4-stream (`-P 4` equivalent, `uclient-fetch x4`, `5 s`):** **REGRESSION — DO NOT PIN `IRQ 47` TO `CPU2`!**
  - `f` (`CPU0`, default): **`294.5 Mb/s`** (`188.1 MB`), all 4 CPUs balanced (**`cpu0=98.9 % cpu1=95.9 % cpu2=98.9 % cpu3=99.6 %`**, `+4,094` IRQs on `CPU0`).
  - `4` (`CPU2`, Core 1): **`179.6 Mb/s` (`-39.0 %`)** (`115.1 MB`), `cpu2=99.4 %` pinned in NAPI (`+82` IRQs/5 s) while `cpu0=53.2 % cpu1=42.3 % cpu3=55.5 %` sit half-idle.
- **Verdict:** **keep `IRQ 47` at default `f` (`CPU0`).** The real cure for Core 0 saturation on wired traffic is `right_auto='lan0 lan1'` (`929–941 Mb/s` at `~6 %` CPU, `T199`); for Wi-Fi ↔ Ethernet, test `W22` (`wave600_vif_find_sta`) and `tx_frames` (`E82` after `T224`/`T228`).

### 10-case 4-stream tuning sweep & `GRO=on` local-TCP A-B-A-B (`image17-rc1`, `49440d2`, 2026-12-26, `T231`)

Wired LAN host → i29 (`lan0 RX → CPU`, 4 parallel `uclient-fetch` HTTP streams, `4 s` each, `right_auto=off`, `IRQ 47=f`, `0` errors, all restored afterwards):

| Case | Throughput | vs baseline |
|---|---:|---:|
| Baseline (`eth0=2 lan0=c gro=off budget=300 backlog=1000 rmem=180224`) | `293.1` / `279.2 Mb/s` | — |
| `eth0_rps=c` (Core 1) | `288.3 Mb/s` | neutral |
| `eth0_rps=e` (`CPU1+2+3`) | `313.8 Mb/s` | `+7.1 %` (with `gro=off`) |
| `eth0_rps=0` (off) | `298.5 Mb/s` | neutral |
| `lan0_rps=e` (`CPU1+2+3`) | `258.2 Mb/s` | `-11.9 %` |
| `netdev_budget=600` | `268.9` / `271.7 Mb/s` | `-8 %` |
| `backlog=4096 + tcp_rmem=1M` | `269.1 Mb/s` | `-8 %` |
| **`GRO=on` on `lan0`** | **`462.1 Mb/s`** | **`+57.7 %`** |

**A-B-A-B confirmation (`lan0` `GRO` for local CPU-terminated TCP, `0` errors, restored to `gro=off eth0_rps=2`):**
- `GRO=off`: `298.9`, `282.4 Mb/s` (**avg `290.7 Mb/s`**)
- `GRO=on`: **`488.9`, `503.7 Mb/s`** (**avg `496.3 Mb/s`, `+70.7 %`**)
- `GRO=on + eth0_rps=e`: `495.7 Mb/s` (neutral vs `eth0_rps=2`)

**What this measures (lead agent, 23:10):** here the i29 itself is the end of the download. An access point passes frames on, it does not keep them: this gain is not the one of a phone or of a computer behind it. `gro` stays off in T199 until the same A-B-A-B is made from the cable to a Wi-Fi client, with the load of the processors beside it.

**Interpretation vs `HW_FINDINGS §52` (`E13`):** `GRO=off` saves `-11.6 %` cycles / `-20.5 %` `tx_sync` on **software-bridged `lan0 ↔ lan1`** (when `right_auto=off`). Once **`right_auto=on`** bypasses the bridge (`929–941 Mb/s` at `~6 %` CPU), re-test `GRO=on` vs `GRO=off` across **all three** paths (`right_auto=on` wired, local CPU TCP, and Wi-Fi ↔ Ethernet): `GRO=on` may become the better default for `T199` / image 18.

### Follow-up live checks with `right_auto="lan0 lan1"` & Wi-Fi findings (`image17-rc1`, `49440d2`, 2026-12-26 `21:47–21:50`, `T231`)

All switches temporarily changed were restored to the `image17-rc1` baseline (`5/7` `T199` switches on; `right_auto=off`, `gro=off`, `dc_mcast_copies=0`, `stats_period=0`, `cpu_cost=0`, `tx_frames=0`, `short_path=0`, `shortcut=0`) at `21:50:39`.

**1. A-B-A-B `lan0` `GRO` with `right_auto="lan0 lan1"` active (`21:48:14–21:49:35`, 4 parallel HTTP streams from wired LAN host, normalized on `cpu_cost` `elapsed_ms`, `0` new `dmesg` lines):**

| Run | `gro` | `right_auto` | Normalized Mb/s | `elapsed_ms` | `poll` ns/frame | `rx_copy` / `rx_stack` / `rx_return` | `softnet_stat` drop Δ | `queue=35` drop Δ |
|---|---|---|---:|---:|---:|---:|---:|---:|
| `A1` | `off` | `state=on` (`12/12`) | `297.9` | `6,903` | `23,603` | `11,232` / `7,009` / `2,017` | `0` | `0` |
| `B1` | `on` | `state=on` (`16/17`) | **`477.9` (`+60.4 %`)** | `26,442` | **`19,339` (`-18.1 %`)** | `9,711` / `5,616` / `1,749` | `0` | `0` |
| `A2` | `off` | `state=on` (`19/20`) | `207.1` | `23,964` | `24,435` | `11,793` / `6,707` / `2,143` | **`+37` (`CPU2`)** | `0` |
| `B2` | `on` | `state=on` (`18/20`) | **`473.0` (`+58.8 %` vs `A1`)** | `18,154` | **`21,817`** | `10,843` / `6,469` / `1,937` | `0` | `0` |

- **`GRO=on` and `right_auto="lan0 lan1"` coexist cleanly** across `2.36 M` frames (~`3.5 GB`): `right_auto` remained `state=on` (`to=lan0,lan1`), `0` new `dmesg` lines, **`free_jumbo=127` immobile** under load, and `rx_csum=2` reached **`7,206,566` `good`, `0` `bad`, `0` `missed`, `0` `false_alarm`**.
- **`softnet_stat` skew explains `lan0` drop count:** cumulative drops sit at `CPU2=0x86` (`134`) and `CPU3=0xa1` (`161`, `time_squeeze=1`), and `CPU3` receives `18x` fewer RPS deliveries (`158k` vs `2.89M` on `CPU2`). Earlier cumulative `queue=35` drops (`2,887`) did not move at idle (`5 s`) or during this run (`0` delta).

**2. `dc_mcast_copies` cap sweep (`0 -> 60 -> 100 -> 0`, `21:49:48–21:50:32`, `8 s`/step, live Wi-Fi client ping):**

- `cap=0`: `too_old +2,142`, `radio0 util=4 %`, `ping_ok=1/1`
- `cap=60`: `too_old +705` (`-67 %`), `radio0 util=3 %`, **`ping_ok=0/1`** (do not adopt `60` without prolonged client-reachability testing)
- `cap=100`: `too_old +1,023`, `radio0 util=3 %`, `ping_ok=1/1`
- `cap=0`: `too_old +986`, `radio0 util=4 %`, `ping_ok=1/1`

**3. Additional live Wi-Fi / config findings (`image17-rc1`, `3 h 59` uptime, `17` clients):**

- **Two bands of one name with different kinds of WPA disturb a Wi-Fi 6 client:** when one band has WPA2 alone and the other WPA2 with WPA3, `logread` shows `did not use EAPOL-Key descriptor version 0` (8 times) and `did not use HMAC-SHA1-AES with CCMP/GCMP` (5 times), then disconnections, when the client goes from one band to the other. `/pro/` should say so when the two bands share a name (T232).
- **`maxassoc` asymmetry:** `wireless.radio0_0.maxassoc=64` vs unset on `radio1_0`, so `usteer local_info` reports `max_assoc: 0` on `phy1-ap0`.
- **`stats_period=2` (temporary `6 s`, restored to `0`):** confirmed live RSSI and TX-rate updates (`0053`/`0054`, including a 5 GHz HE client reaching `1,080.6 MBit/s`); `usteer` still reports `noise: 0, load: 0` on both radios until `dump_survey` (`F11`).
- **`getStatus` `htmode`:** `"VHT80"` on `radio1` (`HE80`) is intentional via `htmode_for_ui()` in `luci-app-i29-pro/usr/libexec/rpcd/i29pro` (mapped back to `HE80` by `htmode_to_system()`).

### Decisive cable-to-Wi-Fi 6 `GRO` A-B-A-B & `right_auto` FID-per-VLAN design (`image17-rc1`, `49440d2`, 2026-12-26 `23:53`, `T236`)

Measured from a wired LAN host → `lan0` → `phy1-ap0` (**5 GHz `HE80`, `2x2`, `MCS 11`, `-32..-37 dBm`, `1,200 Mb/s` PHY link**) → laptop, with `right_auto="lan0 lan1"` active (`4` parallel HTTP streams, `6 s` each, restored to `gro=off`/`right_auto=off` at `22:53:51`):

| Run | `gro` | `right_auto` | Client 4-stream Mb/s | `cpu0` `poll` ns/frame | `rx_stack` ns/frame | `5 GHz` `too_old` Δ |
|---|---|---|---:|---:|---:|---:|
| `A1` | `off` | `state=on` | **`92.7`** | `15,237` | `3,702` | `+2,557` |
| `B1` | `on` | `state=on` | `87.6` (`-5.5 %`) | `14,038` | `3,377` | `+2,195` |
| `A2` | `off` | `state=on` | **`82.7`** | `14,112` | `3,476` | *(reset)* |
| `B2` | `on` | `state=on` | `77.8` (`-5.9 %`) | `14,126` | `3,408` | `+1,510` |

- **Verdict:** **`gro=off` wins `+5.5..5.9 %` on real cable-to-Wi-Fi downloads** (`cpu0` only ~`9 %` busy — the bottleneck is `tx_frames=0` / `D13`, not CPU). **`T199` (PR #134) keeps `gro=off`.**
- **Raw TCP baseline at the same `MCS 11` `-37 dBm` link (`util=6 %`, `1.37 %` retries):** `DL 4s = 81.5 Mb/s`, `DL 1s = 22.4 Mb/s`, `UL 1s = 64.6 Mb/s`, `UL 4s = 5.8 Mb/s`; firmware station stats: `mpdu/ppdu = 11.6` (`252,356 / 21,725`), `10,822` lost (`3.41 %`).
- **Live `GSWIP-R` / `queue` counters (read-only after `13 h 42` uptime):** `gswipr_p15` `rx_tail_drop=1`, `tx_congestion_drop=18`; `queue=35` `dropped=0,5698,0,0` (`queue=36` Wi-Fi = `0`); `gswipl`/`gswipr` `holds back:` all `holds_in=0 holds_out=1 waits=0 ready=1`. Note: `rx_csum=2` reached `29,531,350` `good`, `bad=2`, but `missed`/`false_alarm` are only checked in software in mode `1` (see `HWF §61`).

**Per-VLAN FID design to keep `right_auto` at `~930 Mb/s` with isolated Guest/IoT (post-image-17, Carbon analysis):**
- Reserve **`FID = 0`** as CPU-only/untrusted default (empty `PCE_TBL_MAC_BRIDGE` for `FID 0`); keep WLAN DirectConnect ports `8/9` on `FID = 0` so guest/IoT Wi-Fi frames always traverse the CPU.
- Assign **`FID = 1`** to untagged / `home_vid` ingress on `lan0` (`GSWIP-R p15`) and `lan1` (`GSWIP-L p5` → `GSWIP-R` DMA ingress) via `ACTIVE_VLAN`/`VLAN_MAPPING`, writing `right_auto` MAC entries with `GRX500_DSA_MAC_FID_MASK = 1`; map guest/IoT VLANs to `FID >= 2` (empty FDB → CPU).
- Move `i29_guest_iso` (`rpcd/i29pro:600`) from global `table bridge` (`NF_BR_FORWARD`) to **`table netdev i29_guest_iso`** bound strictly to `{ phy0-ap1, phy1-ap1 }`, and scope `grx500_dsa_auto_source()` / `fdb_event()` to `br_home` + `home_pvid`.
- **`D14` narrowed:** CBM/loan leak, TMU/LS/DMA1RX0 lockup, `DMA1TX ch 7` descriptor fault, `tx_short_sync` flush underrun, and GSWIP-R BM leak at `short_path=0` are ruled out; remaining suspect is `gswipr_p15` (`lan0` TX) stall (likely 802.3x RX Pause before `0018`) amplified by shared `GRX500_PMAC_BPMAP` backpressure across `DMA1TX` channels.

### `image17-rc2` (`d143147`) live verification & read-only hardware exploration (2026-12-27, `T239`)

- **`image17-rc2` (`d143147`) installed (settings preserved) and confirmed by the boot guard** (`next boot: main system, 0 attempt(s) not confirmed`, `0` crashes/warnings/faults, `9` Wi-Fi firmware files in image, `apk update` OK: `8,954` packages on `mips_mips32`).
- **`T233` live check:** `getStatus` & `getStatus.thermal` expose `soc_temp_c` (`68–70 °C`), `rf24_temp_c` (`59 °C`), `rf5_temp_c` (`59 °C`); `/pro/` assets all `200 OK` (served uncompressed `ce=none` without CSP/XFO headers); `luci-app-i29-pro-viewer.json` ACL present; `pro_ui_check.sh read` and `pro_ui_check.sh cpu` both `0 failure(s)` (`performance 800`, `eco conservative 150`, `balanced conservative 600` verified under `gptc-timer`).
- **`i29prod` gap found & fixed (PR #170, `T238`):** on a shared single-sensor `wave600` chip, `owrt_collect_temp()` only set `rf24_temp_c` (`else if` skipped `rf5_temp_c`).
- **`wireless` / `usteer` live findings:** `radio1_0.maxassoc='64'` applied (`usteer local_info` now shows `max_assoc: 64` on both bands). A trial of the mixed WPA2/WPA3 kind on 2.4 GHz left `3` of `12` clients offline after `45 s`; undone by itself; `fw_stats` confirms `3` legacy `802.11a/g` (`ag`) IoT clients on 2.4 GHz (two with `discard=28` / `22` in `fw_drops`).
- **`umt_sw` `5 kHz` idle-polling cost on `CPU2` (read-only):** `IRQ 19` (`gptc_clockevent_2`, `CPU2`, channel `2`) logged **`9,313,832`** interrupts vs `393k–449k` on CPUs `0/1/3` (`23.7×`). `umt_sw` reported `ticks=9,300,253` and `writes=348,123` → **`96.3 %` of timer wakeups are empty polls** (`3.7 %` useful hits). Post-17 candidate: adaptive `umt_sw` polling or hardware UMT/DQM4 IRQ trigger.
- **`fw_stats` / `fw_drops` & PCIe / link-partner read-only snapshot:**
  - Firmware already reports live noise and utilization in `fw_stats` (`radio0` ch `11`: `noise=-82 dBm`, `util=7 %`; `radio1` ch `36`: `noise=-90 dBm`, `util=1 %`) while `iw survey dump` stays empty until `F11`. `too_old` drops (`3,255–10,147`) hit all clients, including 5 GHz `HE80` `MCS 11` (`-46 dBm`, `0.67 %` retries).
  - Both `wave600` PCIe endpoints (`0000:01:00.0` main, `0000:03:00.0` AUX, both bound to `wave600_wifi`) advertise `8.0 GT/s x2` behind `GRX350` root ports at `5.0 GT/s x1` (`Gen2 x1`, `~4 Gb/s` usable).
  - `lan0` partner advertises `Symmetric` pause, `lan1` advertises `Symmetric Receive-only` pause — both negotiated `off` (`0018`). `eth0` supports `ethtool -d` register dumps.
  - Core 1 (`CPU2`/`CPU3`) shows `BogoMIPS: 5.63 / 5.65` vs `531.66` on Core 0 (`CPU0`/`CPU1`) — secondary VPE calibration quirk under `gptc-timer` (CPU runs normally at `800 MHz`).
  - Default socket buffers remain conservative (`rmem_max`/`wmem_max=180224`, `rps_sock_flow_entries=0`, `netdev_budget=300`, `netdev_max_backlog=1000`).
- **Active `7/7` `T199` soak (`night.sh`, `T235` version, started `09:11 Paris`):** `rx_csum` mode `1` pre-check passed (`good=24,867`, `bad=0`, `missed=0`, `false_alarm=0`); all `7` switches enabled and read back (`gro=off`, `rx_csum=2`, `rx_prefetch=Y`, `tx_short_sync=Y`, `copy_prepare=2`, `right_auto='lan0 lan1'`, `stats_period=2`), `tx_frames=0`, `short_path=0`. Early `softirqs`: `NET_RX` `CPU0=640k / CPU1=301k / CPU2=367k / CPU3=273k`, `0` `softnet_stat` drops/squeezes.
- **`E76` (`20 min 31 s` screen-off, `09:46–10:07 Paris`):** **PASS** — all `15` clients (`12` 2.4 GHz, `3` 5 GHz) stayed continuously connected (`+1,231 s` exact `connected_time`, `0` deauth/disassoc/inactivity timeouts). Observed `usteer` sending `BSS-TM` every `~2 min 01 s` on `phy0-ap0` (`status_code=0`, client staying on 2.4 GHz — consistent with `psk2`/`sae-mixed` asymmetry, PR `#171`).
- **5 GHz Wi-Fi 6 phone speedtest at `2 m` (`HE80`, `2x2`, `MCS 9`, `-46 dBm`, Google Speed Test, `7/7` `T199` active):** **`234.2 Mbps` DL / `49.2 Mbps` UL / `19 ms` latency**. `rx_csum` processed **`+770,204` packets** (`good=1,557,060`, `bad=0`), `0` crashes/warnings, SoC peaked `70.8 °C` (returned to `68.4 °C`), Wi-Fi `60.0 °C`. Three bottlenecks caught directly in counters:
  1. **`too_old=100,289` (`87.3 %` of `lost=114,917`)** on the phone (`sid 2`, `1.0 GB` sent, `3.7 %` retries) — confirms `tx_frames=32` (`D13`).
  2. **`CPU2` `softnet_stat` dropped `247` packets (`0xf7`) + `time_squeeze=1`** (while CPUs `0/1/3` stayed at `0` drops) — directly correlates with `umt_sw` `5 kHz` idle polling on `CPU2` (`IRQ 19`).
  3. **`gswipr_p15` (`lan0` TX) `tx_congestion_drop=1,867`** during the burst/upload.
- **CRITICAL multi-SSID bug found live (`D16`):** enabling a second 2.4 GHz SSID (`phy0-ap1`, `radio0_1`, `isolate=0`) raised `radios[0].num_vifs` to `2`, switching `wave600_vif_rx_match()` (`0002:3145`) from unconditional `return true` to strict `subif == wave600_vif_subif(vif, sta->sid)`. **`phy1-ap0` (`5 GHz`, `sid=0..2`) kept receiving normally (`+43,393` RX packets), whereas `phy0-ap0` (`2.4 GHz`, `sid=128..140`) froze at `rx_packets=361,528 (+0)` and dropped `100 %` of its frames (`14,245`) into `driver rx_unknown_sender`!** Live `rx_out` DW1 on 2.4 GHz showed `0x00000882` (`ep=8`, `sid=0x82`), `DW0=0x00000000`. Disabling `radio0_1` immediately stopped `rx_unknown_sender` at `14,245` and restored `phy0-ap0` RX (`+1,578` packets in `10 s`). Root cause: `pmac[4..5]` vs `wave600_vif_subif(vif, sta->sid)` mismatch for `radio0` on `gen6b` (unseen in `mock/` because `mock/` used `sid=0..63` and `vap=0..6` on both radios). Next: log actual `pmac[4..5]` vs `wave600_vif_subif()` on a dropped `radio0` frame (never widen `rx_match` to skip VAP isolation for guests!).

#### Stock firmware interoperability findings (`mtlk.ko`, `dmesg_60s.txt`, `i29.dts`, 2026-12-27)

Factual parameters read from the maintainer's own Tenda `4.9.206` dumps (`docs/raw/2026-12-14/dmesg_60s.txt`, local `mtlk.ko`, `i29.dts`). No proprietary code or binary is added to the repo.

- **`D16` (`ep_bit` / `subifid` mismatch confirmed as primary suspect):**
  - `wave_hw_band_hd_ep_bit_get` (`dmesg_60s.txt:669–670, 1046, 1115`): on `WAVE_HW_RADIO_BAND_CFG_DB_2x2`, **`RadioID 0` (`2.4 GHz`) has `ep_bit=1`** (`vap_id_fw = 16 | vap_id`: `VapID 7 → 23`, `VapID 0 → 16`), whereas **`RadioID 1` (`5 GHz`) has `ep_bit=0`** (`VapID 7 → 7`, `VapID 0 → 0`).
  - Registered DirectConnect subinterfaces (`dmesg_60s.txt:1072, 1133`): **`wlan0.1` (`2.4 GHz`) gets `portid=7 subifid=2048` (`0x0800`)**, while **`wlan2.1` (`5 GHz`) gets `portid=7 subifid=0` (`0x0000`)**.
  - `mtlk_core_dp_get_subif_cb` (`0x07bc04`) packs `((vap_id << 8) & 0xf00) | (sta->sid & 0xff)` — matching our `wave600_vif_subif()` except for the **`0x0800` `ep_bit` on `radio0`** (consistent with live `DW1=0x00000882` on `phy0-ap0`). Keep **PR `#172` (`datapath/0028`)** to capture exact live `pmac[0..7]` bytes before editing `0002`.
- **`S17` (`UMT HW`, not `5 kHz` software polling):**
  - Stock uses **hardware UMT** via `mcpy@2800000` (`lantiq,umt0-dmacid = 0x7..0xa`): `DC DP [xrx500_setup_umt_port:1033] Configuring UMT HW.` and `[xrx500_dcmode0_register_subif:1610] Enabling UMT HW.` (`dmesg_60s.txt:786, 818`).
  - Stock `/proc/interrupts` shows `gptc_event0/1/2` balanced `1:1` (`~356k` each across 3 Linux VPEs `CPU0–CPU2`; 4th VPE reserved for MPE), with `tso_irq` and `lro_irq` active. Image 18 options: move to `UMT HW` (`mcpy`) or adaptive polling in `grx500-umt.c`.
- **`D13` / `E82` (`tx_ring_size` & DMA1-Tx buffers):**
  - `mtlk.ko` (`0x01640c`, `0x020e8c`, `0x023450`): default **`tx_ring_size = 4096` (`0x1000`)**.
  - `dmesg_60s.txt:791–792`: allocates **`2048` DMA1-Tx buffer lists** and **`2048` DMA1-Tx buffer pools** (`sRdPOOL` / `sPdPOOL = 20480`, mgmt rings `= 128`).
  - `mtlk.ko` (`0x056b34`): `num_tx_bufs = min(caller_tx_bufs, peripheral_config.num_tx_bufs)`. Validates our planned `tx_frames` ladder **`32 → 256 → 2048`**.
- **`E82` / `T228` (recovery buffer return order, `0x090cf0`):**
  - Sets state `= 3` → checks `mtlk_mmb_dcdp_path_available()` → calls `wave_mmb_build_pdpool_return_list()` (using a `(N+31)>>5` bitmap) → `dc_dp_return_bufs(dp_port_id, head, num, 0)` → `wave_mmb_cleanup_pdpool_return_list()`.
- **`W24` / `T229` (scan UMI commands, `0x081c00..0x084200`):**
  - Entire scan path uses only **`0x403`** (4 calls), **`0x40b`** (`0xd8` = `216 B` payload in `_scan_do_scan`: `byte[2]=0`, `byte[6]=6|1`, `byte[9]=flags & 0x20`, `byte[0x22]=0`, `byte[0xd4]=pdb(0x8e)`), and **`0x40c`** (`GET_CHANNEL_LOAD`, `4 B`, `30 s` timeout, LE `u32` reply). Calls `mtlk_df_stop_stat_timers()` before and `mtlk_df_resume_stat_timers()` after scanning.
- **Thermal & CBM baseline:** stock `cpu-thermal` trips are `115 °C` passive / `125 °C` critical (consistent with `B6`: `110/115/120 °C`). Stock CBM reserves `18 MiB` STD + **`8 MiB` JBO** (`0005` already saves `7 MiB` RAM with JBO `1 MiB`).
- **`dc_mode-hw.ko`, `ppa_api.ko`, `guest-isolate.ko`, `hw_tcp_litepath.ko`, `/etc/sysctl.conf` (read & deleted from scratch, 2026-12-27):**
  - **`dc_mode-hw.ko` (`UMT HW` & teardown order for `S17` / `E82` / `PR #169`):** uses hardware `mcpy` UMT (`ltq_umt_request`, `ltq_umt_set_mode`, `ltq_umt_enable`, `ltq_umt_release`). `ltq_umt_set_mode` (`0x025ec..0x02628`) clamps the interval to **`min(req, 200) µs`** (`5 kHz` max) with param `0x28` (`40 µs`). Exact start order (`0x00d18..0x00d78`): **`ltq_umt_enable(1)` → `ltq_dma_chan_on()`**. Exact stop/reset order (`0x008cc..0x00a9c`, `0x0224c..0x02258`): **`ltq_dma_chan_off()` → `ltq_umt_enable(0)` → `cbm_port_quick_reset(port, 4)` → `udelay(2 * interval)` → `ltq_umt_release()`** (confirms `PR #169` quiescing order). GSWIP-R port registers (`0x02980..0x02a4c`): `0xbc1+6p &= ~4`, `0x483+10p |= 0x4000`, `0x544+16p = 0xffff`.
  - **`ppa_api.ko` (`ppa_get_fid`, `0x00b470`):** linked list assigning incrementing FIDs per bridge name — our `FID-per-VLAN` design (`FID=0` untrusted CPU-only, `FID=1` home, `FID>=2` guest/IoT) is cleaner and safer.
  - **`guest-isolate.ko` (`7 KB`):** simple `br_wifi_guest_isolate_hook` over a hash list of guest interface names — superseded by `table netdev i29_guest_iso`.
  - **`hw_tcp_litepath.ko` (`10 KB`):** thin `lite0` wrapper over `dp_xmit` / `hw_litepath_xmit_fn` (relevant only to post-17 router mode `F12`).
  - **`/etc/sysctl.conf`:** no socket buffer tuning (`rmem`/`wmem` untouched); sets only `nf_conntrack_udp_timeout=60`, `nf_conntrack_max=14000`, `panic_on_rcu_stall=1`.
- **Stock `/etc/` scripts (read from `ORIG.bin` SquashFS & deleted from scratch, 2026-12-27):**
  - **`/etc/modules.d/iwlwav-driver-uci`:** `mtlk fastpath=1,1,1 ahb_off=1 loggersid=255,255 dual_pci=1,1` — confirms no `tx_ring_size` override (`4096` default).
  - **`/etc/init.d/swconfig.sh`:** `wan_fid=1`, `lan_fid=0`, `cpu_fid=0`; `eFlowCtrl=3` (`nFlowCtrl_Min=18, Max=30`) on ports, CPU-port pause disabled (line 813), global `QOS_FLOWCTRL_CFG_SET` all `0x3ff` (relevant context for `D14` and `gswipr_p15` `tx_congestion_drop`).
  - **`/etc/init.d/bandsteering`:** stock defaults `rssi5g=-80 dBm`, `rssi2g=-60 dBm` (`rssi5g + 20`), args `5 15 3 512` (reference for `T163` / `usteer`).
  - **`/etc/init.d/rate_check`:** at boot+10s, if `eth1` (`lan0`) is not `1000Mb/s`, forces `10M half` then re-enables auto-negotiation on `GSW dev=1 nPortId=15`.
  - **Notable stock gaps/bugs:** `/etc/hotplug.d/net/20-smp-tune` hardcodes `NPROCS=1` (zero RPS/XPS); `/etc/sysctl.d/12-nf-conntrack-timeout.conf` has a typo (`lter.nf_conntrack_max=65535`); `/etc/init.d/sysctl` forces `vm.min_free_kbytes=1024`; `/etc/init.d/network` uses `ebtables` DROP rules for `qvlan` isolation; `/etc/init.d/watchdog.init` feeds `/dev/watchdog1` and `/dev/watchdog2` (`-T 30 -t 2`).
