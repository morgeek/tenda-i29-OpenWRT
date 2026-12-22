# What one frame costs the processor (T98)

Counts, function by function, what the CPU of the i29 does to carry one TCP frame from `lan0` to `lan1`. It says where the time goes and what a change
brings, without the router. Results and what follows from them: [`docs/HARDWARE_MAX_6.12.md`](../../../../docs/HARDWARE_MAX_6.12.md#where-the-time-goes-simulated).

**Nothing here is a measurement of the i29.** The instructions and the cache misses are exact counts of a simulation. The cycles are an estimate made from them.

| Real, compiled for the i29's processor family | Simulated |
|---|---|
| `grx500-datapath.c`, `tag_grx500.c`, DSA, GRO, bridge, `fq_codel`, allocator, as in the port, with the i29's options on that path | The registers of the chip and the frames (`fwd.c`) |
| One processor | The caches of the i29: L1 32 KB + 32 KB, L2 256 KB, lines of 32 bytes (`i29cache.c`, a QEMU plugin) |

The frames are a download: 1,514-byte data frames from `lan0` to `lan1`, one ACK back for two of them. Every frame that leaves is checked, so a run
with a lost or damaged frame is refused.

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
   - `100 32 4`: 100 bursts of 32 data frames, from 4 connections. Add `nogro`, `csum`, `prefetch` or `short` to turn a switch on.
   - `SRC=<another checkout>` in front of the line takes the network files from there: this is how to measure a change of the driver.
   - A last argument `l1i=16,l1d=16` halves the L1 caches. On the i29 two threads share them, so the truth lies between the two.

3. Compare: `python3 research/kernel-6.12/datapath/profile/report.py out/base out/other`. Add `--functions 20` for the most expensive functions.

## Read it with care

- Two runs of the same code differ by 1 to 2 %, and two kernels by a little more, because their code lies elsewhere in the caches. **Under 3 %, a difference says nothing.**
- An instruction is counted as 1.2 cycles, a line from L2 as 20, a line from the DRAM as 110, a register read as 110. The last two are assumptions.
- A check on these assumptions: the simulation gives 46,400 cycles per data frame. The i29, with everything on one CPU, stopped at 184 to 191 Mb/s, which is about
  47,000 (calculated from `HW_FINDINGS_2026-12-20.md` §26, on the T69 branch).
- Prefetch instructions are invisible to the plugin: **the bench cannot judge `rx_prefetch`.**
- Not modelled: the other CPUs and the traffic between their caches, the TLB, the Wi-Fi driver, and a second cache clean-up of received frames that Linux adds on processors
  with the MAAR feature. Nobody has read whether the i29 has it: `dmesg | grep MAAR` tells.
- The first version let a timer tick start the driver while the frames of the next burst were being made, and lost frames in long bursts. `fwd.c` now prevents both and
  warns if the first one comes back.
