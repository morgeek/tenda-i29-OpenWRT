# Getting the most out of the i29's network hardware on Linux 6.12 (T95)

State on 2026-12-22, written without the router. **No gain is measured yet.** Each statement says where it comes from: *read* (source code),
*simulated* (QEMU on a PC), *measured* (the i29, or another board when named), *deduced* (to be checked).

**Answer.** The wired ports stop near 360 Mb/s because one CPU, `cpu0`, handles every received frame (measured). There are two roads:

1. **Do not use the CPU at all** for bridged traffic: the MAC table of the right switch ([T71](HW_BRIDGE_OFFLOAD_6.12.md)). Largest gain, most unknowns.
2. **Make each frame cheaper** for the CPU. Smaller gain, useful for all traffic, guests and limited clients included. That is this page.

Six patches prepare both, in [`research/kernel-6.12/datapath/`](../research/kernel-6.12/datapath/README.md). All are off by default. The first one measures, because today nothing tells what `cpu0` spends its time on.

## Budget per frame

360 Mb/s of full frames is about 30,000 frames per second: `cpu0` has **33 µs per frame** at 800 MHz (calculated). In that time it must (read):

| Step | What it costs | Can it be avoided? |
|---|---|---|
| Copy the frame out of the hardware's buffer | Up to 1,514 bytes from memory that is never in the cache | Prefetch: patch `0002`. No copy at all: see "Later" |
| Verify the TCP or UDP checksum, before grouping frames | Reads all the bytes again, now in the cache | The switch can do it: patch `0004` |
| Bridge, firewall hooks, queues | Unknown | RPS already moves part of it to other CPUs (measured: 184-221 to 281-336 Mb/s) |
| Copy the frame into a buffer to send it | 1,514 bytes | See "Later" |
| Write back 2,048 bytes of cache per frame sent | 64 lines, even for a 66-byte acknowledgement | Patch `0003` |

## What the chip offers and we do not use

| Block | Today | Verdict | Proof |
|---|---|---|---|
| **MAC table of the right switch** | Empty: everything goes up to the CPU | Main road, T71 | read |
| **Detour through memory towards `lan0`** | Absent. Bursts the switch sends to `lan0` by itself are dropped | **Needed by T71** as soon as `lan0` is a hardware destination: patch `0006` | read; measured on the AX50 by its author |
| **Checksum on reception** | The verdict comes with each frame and is thrown away | Patch `0004`: observe, then use | read, simulated |
| Checksum and TCP segmentation when sending | Off | Little use: only for traffic made by the router itself. Bridged frames already carry their checksum | read |
| **"Jumbo" pool, 8 MiB** | Reserved, probably never used | Patch `0005` lets it shrink, up to 7.75 MiB back out of about 97 MB | read, simulated |
| Load spreader (4 outputs towards the CPUs) | One output, one interrupt | Not by turns: frames of a connection would change order. By flow it needs switch rules. After the measurements | read |
| Copy engine (MCPY) | Serves only the Wi-Fi relay (UMT) | **No.** The vendor's driver starts each copy and waits for an interrupt: too much for 1,500 bytes | read, deduced |
| PAE (routing engine) | No session | Of no use to a bridge | measured |
| TOE, EIP-97 encryption, MPE | Off | No use for an access point | read |
| Transmit queues and shapers (TMU) | One queue per port, 32 buffers | Hardware rate limits are possible, only useful after T71 | read |
| CPU, 4 threads | All given to Linux | Nothing more to gain: 800 MHz is Tenda's maximum | measured |

Wi-Fi (beamforming, 160 MHz, more than 32 clients) belongs to T84 and the Wi-Fi tasks and is not covered here.

## The patches

| Patch | Effect | Turned on by |
|---|---|---|
| `0001` measure | Time per frame and per stage, free buffers | `cpu_cost` |
| `0002` prefetch | Copies a received frame with prefetch, never beyond its end | `rx_prefetch` |
| `0003` short write-back | Writes back only what was written | `tx_short_sync` |
| `0004` checksum | 0 off, 1 observe (software checks the switch), 2 use | `rx_csum` |
| `0005` jumbo pool | Accepts 256 KiB to 8 MiB | Size in the device tree, unchanged |
| `0006` `lan0` detour | mordesku's correction for the AX50 | Device tree property, absent |

`0002`, `0003` and `0004` can be switched while the router runs, so one image is enough to compare them. A restart puts everything back to off.

**Checked:** the whole driver runs in QEMU under KASAN with simulated registers, and the commands below are typed there. The test catches three bugs put in on purpose.
The drivers compile for the i29, and the build script applies everything, with and without the Wi-Fi patch `0019`. **Not checked:** a complete image, speed, and what the real switch answers.

## Test on the i29

For the person who has the router and `J1`. Use an image built with these patches, two wired PCs, and `iperf3` from the `lan1` side to the `lan0` side.
Keep `iperf3` running for the whole test, and change one thing at a time.

**1. What does `cpu0` do?** Then the same with the prefetch.

<!-- run.sh: start -->
```sh
d=$(dirname $(ls /sys/bus/platform/drivers/grx500-datapath/*/cpu_cost))
p=/sys/module/grx500_datapath/parameters
echo 1 > $d/cpu_cost
sleep 30
cat $d/cpu_cost
echo Y > $p/rx_prefetch
echo 1 > $d/cpu_cost
sleep 30
cat $d/cpu_cost
echo N > $p/rx_prefetch
```
<!-- run.sh: end -->

`poll` contains `rx_copy`, `rx_stack` and `rx_return`. `rx_stack` also contains the sending when RPS is off. Compare `ns_per_frame`, and the rate of `iperf3`.

**2. Short write-back.** Look at `tx_sync`. Run it with small frames too (`iperf3 -u -l 64`), where it should show most.

<!-- run.sh: start -->
```sh
echo Y > $p/tx_short_sync
echo 1 > $d/cpu_cost
sleep 30
cat $d/cpu_cost
echo N > $p/tx_short_sync
echo 0 > $d/cpu_cost
```
<!-- run.sh: end -->

If connections break or `iperf3` reports errors while a switch is on, turn it off and note it: that would be a cache fault.

**3. Checksums, observe only.** The CPU load rises, which is normal: software checks everything a second time.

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
Only then try mode 2 and compare `rx_stack`.

**4. Jumbo pool.** `free_jumbo` in `cpu_cost` must never move under load, on cable and Wi-Fi. If so, a test image can carry a 1 MiB pool
(`cbm_jumbo_pool` in the device tree). If the network goes silent with it, the chip does use it.

**5. `lan0` detour.** Only with T71, and on a test image with `lantiq,gswr-wan-eqm-route = <8 1 5 0 2>` in the datapath node. The CPU's own frames to `lan0` use
the same queue, so test the plain bridge first. The file `wan_detour` shows the counters; `redir_rx_drop` and `redir_tx_drop` must stay at 0.

## In what order

1. The measurement (step 1 above). It decides the rest: if `rx_copy` dominates, work on copies; if `rx_stack` does, checksums and spreading.
2. The T71 bench test, `lan0` to `lan1`. The `lan1` destination needs no detour; `lan0` as a destination probably does.
3. The switches that show a gain become the default, one commit each, after a night without error.

## Later, only if the measurement justifies it

- **No copy on reception.** The vendor's driver hands the hardware's buffer directly to the kernel (read), at the price of a change to the kernel's memory functions. Frames could be attached as fragments instead. It is a large change: a buffer returned too early corrupts data.
- **Spread by flow.** The load spreader accepts a map from flow number to CPU (read), but switch rules must give the numbers.
- **`bridger`** cannot run: the kernel has no BPF. Adding it costs about 200 KB (estimate) of a kernel limited to 2 MiB.

## Sources

- Our measurements: `HW_FINDINGS_2026-12-20.md` §§26-29 (branch `agent/T69-live-findings-2026-12-21`), `HARDWARE_USE_6.12.md` (branch `agent/hardware-use-6.12`).
- Vendor's GPL source, Intel UGW: [`paldier/K3C`](https://github.com/paldier/K3C/tree/ca7353eb397090c363632409d9ca568d3cca09c7/ugw/target/linux/lantiq), patches 7015 to 7025.
- Detour: [`83b3300`](https://github.com/mordesku/openwrt-tp-link-ax50/commit/83b330090ee982a4d105f757ee3fcd303f137753) by mordesku. Its rates (192 to 786-840 Mb/s, Wi-Fi to WAN, on an AX50) come from this detour **and** a Wi-Fi correction together.
