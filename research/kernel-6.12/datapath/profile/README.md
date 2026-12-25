# What one frame costs the processor (T98, T99, T100, T152, T172)

Counts, function by function, what the CPU of the i29 does to carry one TCP frame from `lan0` to `lan1`. It says where the time goes and what a change
brings, without the router. Results and what follows from them: [`docs/reference/HARDWARE_MAX_6.12.md`](../../../../docs/reference/HARDWARE_MAX_6.12.md#where-the-time-goes-simulated).

**Nothing here is a measurement of the i29.** The instructions and the cache misses are exact counts of a simulation. The cycles are an estimate made from them.

| Real, compiled for the i29's processor family | Simulated |
|---|---|
| `grx500-datapath.c`, `tag_grx500.c`, DSA, GRO, bridge, `fq_codel`, allocator, as in the port, with the i29's options on that path | The registers of the chip and the frames (`fwd.c`) |
| One processor | The caches of the i29: L1 32 KB + 32 KB, L2 256 KB, lines of 32 bytes (`i29cache.c`, a QEMU plugin) |

The frames are a download: 1,514-byte data frames from `lan0` to `lan1` (or to `wlan9`, which stands for a Wi-Fi interface), one ACK back for two of them.

A run is refused if one frame is lost or damaged, if one buffer does not come back, or if the caches and the hardware would see different bytes: QEMU has no caches, so the
plugin follows every line of the buffers that the CPU writes, and says when the driver gives one to the hardware without writing it back.

## Run it

You need the port, after `port/apply.sh` and built (its toolchain, kernel and root filesystem are used), and about 5 GB for the test kernel.

1. The test kernel, once, about 5 minutes. Any environment that builds the port will do:

   ```sh
   sh research/kernel-6.12/datapath/profile/kernel.sh <port> <new folder>
   ```

   To measure a kernel patch, build a second kernel in another folder and name the patch at the end of the line.

2. One measurement, under a minute. It needs QEMU 10.0 and the header of its plugins. On Debian 13:

   ```sh
   apt-get install qemu-system-mips gcc libc6-dev libglib2.0-dev pkg-config cpio python3 make xz-utils
   curl -o qemu/qemu-plugin.h --create-dirs https://gitlab.com/qemu-project/qemu/-/raw/v10.0.2/include/qemu/qemu-plugin.h
   QEMU=$PWD/qemu sh research/kernel-6.12/datapath/profile/run.sh <port> <new folder>/linux-malta -Os out/base "100 32 4"
   ```

   - `-Os` is how the port compiles its modules; `-O2` goes with a kernel that has [patch `997`](../../soc/optional/997-net-packet-path-for-speed.patch).
   - `100 32 4`: 100 bursts of 32 data frames, from 4 connections. Add `nogro`, `csum`, `prefetch`, `short`, `noqueue` (`eth0` without `fq_codel`) or `path=3`
     (`short_path`) or `cut=1` (`shortcut`) or `prepare=1` (`copy_prepare`) to turn a switch on. `wifi` puts the client on the Wi-Fi, `up` makes it send, `v6` uses IPv6 and `vlan` puts a VLAN tag on each frame.
   - `spread` turns `rx_spread` on. The kernel has one processor, so the two halves of the work run in turn, each with its own L1 caches. The report says what the
     interrupted core keeps and what the other one gets. The interrupt between them, and the time one waits for the other, are missing.
   - `SRC=<another checkout>` in front of the line takes the network files from there: this is how to measure a change of the driver.
   - A last argument `l1i=16,l1d=16` halves the L1 caches. On the i29 two threads share them, so the truth lies between the two.

3. Compare: `python3 research/kernel-6.12/datapath/profile/report.py out/base out/other`. Add `--functions 20` for the most expensive functions.

## Check that no frame is damaged

Not a measurement: twelve ways through the bridge at each level of `short_path` and each value of `shortcut`: cable, Wi-Fi both ways, a frame sent to two ports, `tcpdump`, a filter, IPv6, VLAN tags, a bridge
that filters VLANs, frames of a port without an interface, and a Wi-Fi client that takes nothing for a while. No frame may be lost, damaged, or overtake another one of its connection, and only those that may take
the shortcut take it. Same needs, about 4 minutes with 4 machines at a time, 2 minutes with `JOBS=9`. The build of the image does it each time (T196):

```sh
QEMU=$PWD/qemu sh research/kernel-6.12/datapath/profile/check.sh <port> <new folder>/linux-malta -Os out/check
```

## What the bridge would not have done

Not a measurement either: the word `events` turns `shortcut` on, then changes something behind its back, 19 times ([`shortcut.h`](shortcut.h)). After each change the frames have to go where the bridge sends them, and the
shortcut has to come back. About a minute:

```sh
QEMU=$PWD/qemu CHECK=1 sh research/kernel-6.12/datapath/profile/run.sh <port> <new folder>/linux-malta -Os out/events "1 32 4 cut=1 events"
```

## Hours of traffic

Not a measurement either: does the driver ever hand something wrong to the hardware? Written after [the network of the i29 stopped](../../../../docs/reference/NETWORK_STOP_2026-12-23.md). `soak=SECONDS`, for example 30 minutes at level 3:

```sh
QEMU=$PWD/qemu CHECK=1 sh research/kernel-6.12/datapath/profile/run.sh <port> <new folder>/linux-malta -Os out/soak "40 32 4 path=3 soak=1800"
```

[`soak.h`](soak.h) carries frames of all lengths between the two cables and the Wi-Fi, both ways, with IPv6 and VLAN tags. At the same time, at random: a Wi-Fi client that takes nothing for a while, a Wi-Fi
that is reloaded, `lan0` that loses its link, output queues that stop, the level that changes, `shortcut` too with `cut=1` or `cut=2` in the line. The simulated hardware refuses a descriptor whose buffer it does not know, has already or gave back, whose
length or offset is wrong, or that has no port. At the end of each round, all buffers must be back and no frame may be damaged. `BUILT=<out of another run>` starts several machines on one build.

The hardware here never gets stuck by itself: this clears the driver, not the chip. One processor, so no race between two.

## Read it with care

- Two runs of the same code differ by 1 to 2 %, and two kernels by a little more, because their code lies elsewhere in the caches. **Under 3 %, a difference says nothing.**
- An instruction is counted as 1.2 cycles, a line from L2 as 20, a line from the DRAM as 110, a register read as 110. The last two are assumptions.
- A check on these assumptions: the simulation gives 42,100 cycles per data frame. The i29, with everything on one CPU, stopped at 184 to 191 Mb/s, which is about
  47,000 (calculated from `HW_FINDINGS_2026-12-20.md` §26).
- The first version gave 46,400: it left in the caches the lines that the driver had given back to the hardware. Do not compare figures of the two versions.
- Prefetch instructions are invisible to the plugin: **the bench cannot judge `rx_prefetch`.** `copy_prepare` can be judged: `fwd.c` tells the plugin which lines enter the caches without being read, and fills them with
  garbage, so that a line which the copy does not fill shows as a damaged frame. QEMU's processor reports lines of 16 bytes: `fwd.c` gives the driver the 32 bytes of the i29. What the memory of the i29 gains by it, and what the instruction itself costs there, only the i29 can tell.
- Two runs at the same time as something heavy on the same PC differ by up to 14 %: the timer ticks go on while the frames wait. Compare only runs made side by side on a quiet computer.
- Not modelled: the load spreader and the queues of the chip, more than two cores, the interrupts between them, the TLB, the Wi-Fi driver, and a second cache clean-up of received frames that Linux adds on processors
  with the MAAR feature. Nobody has read whether the i29 has it: `dmesg | grep MAAR` tells.
- The first version let a timer tick start the driver while the frames of the next burst were being made, and lost frames in long bursts. `fwd.c` now prevents both and
  warns if the first one comes back.
