# Wired packet steering on Linux 6.12: the line, and what is left to check

[`packet-steering.sh`](../research/kernel-6.12/files/usr/libexec/platform/packet-steering.sh) shares the work on the wired frames between the four CPUs at each start, and again each time the network or the firewall changes.

| Mask | Value | Work |
|---|---|---|
| (interrupt) | `cpu0` | Takes the frame from the hardware and copies it |
| `eth0` | `2` | `cpu1` finds the port, checks and groups the frames |
| `lan0`, `lan1` | `c` | `cpu2` and `cpu3` do the bridge, the firewall and the sending |
| `phy*-ap*` | `4` | Wi-Fi reception, as OpenWrt sets it. Not changed |

**Measured on the i29** (`HW_FINDINGS_2026-12-20.md` §30.8, commit `0e872b7` of `agent/T69-live-findings-2026-12-21`): NAS to LAN1, masks set by hand, 430-438 Mb/s against 298-378. `cpu0` stays full: this is not the end of the road.

**Not measured:** the other direction, the Wi-Fi, the order of the packets, the delay under load, a long transfer. **Do not merge before the checks below.**

## Does the line lose frames?

**Not proven, neither way.** `path_load.sh` gave 753, 294, -440 and 227 missing frames in about a million each.

- **A loss is never negative.** The -440 shows that the reading alone is wrong by several hundred frames.
- **Where this comes from (read):** the frames sent to `lan0` and those sent by the CPU are read one after the other, by two programs. The acknowledgements that leave in between are counted once only. At thousands of frames per second, 20 ms are enough for hundreds of frames, and a busy CPU makes this time vary.
- **All four together:** 834 in about 3.7 million, 0.02 %. That is within the scatter of the four readings, but a small loss of this size would look the same.
- **A real loss is possible:** the output queue to LAN1 holds 32 buffers, and the line fills it faster.

So the long transfer is read **from quiet to quiet** (check 1): nothing moves at the moment of the readings, and the error falls to a few frames.

## Order of the packets

By construction (read in `net/core/dev.c` and the flow dissector), the frames of one connection keep their order: `eth0` has one CPU to choose from, and `lan0` and `lan1` choose by addresses and ports, which the kernel finds behind the 8-byte tag. Each CPU takes its frames in the order of arrival.
A few frames may overtake others at the moment the masks change, thus at each network or firewall change, as before.

## Checks on the i29

Two wired machines: the NAS on the `lan0` side, the Mac on `lan1`. `iperf3` on both; on the NAS, in Docker: `docker run --rm --network host networkstatic/iperf3 -s`. No restart, nothing written to flash.
Copy `tools/hwtest/path_load.sh` and `rps_try.sh` to `/tmp`. On an image with the former masks, set the line by hand; note the values first and put them back at the end:

```sh
cd /sys/class/net; for i in eth0 lan0 lan1; do echo $i $(cat $i/queues/rx-0/rps_cpus); done
echo 2 > eth0/queues/rx-0/rps_cpus; echo c > lan0/queues/rx-0/rps_cpus; echo c > lan1/queues/rx-0/rps_cpus
```

| # | Check | How | Passes when |
|---|---|---|---|
| 1 | **Loss, long transfer** | Everything quiet: `sh /tmp/path_load.sh 330 line`. Ten seconds later, on the Mac: `iperf3 -c <NAS> -R -t 300`. It must end before the reading does | `missing` under 100, 0 refused by the backlogs. Rate at least 400 Mb/s |
| 2 | **Same with `e`** | `sh /tmp/rps_try.sh e 330`, same transfer | Retransmissions (`Retr`) with the line not clearly above those with `e` |
| 3 | **Order and loss, seen by the receiver** | `iperf3 -c <NAS> -R -u -b 300M -l 1400 -t 60`, line then `e` | 0 out of order, and no more lost than with `e` |
| 4 | **Other direction**, LAN1 to LAN0 | Check 1 without `-R`, 60 s, 1 then 4 connections, line and `e`, twice | Not slower than `e` by more than 5 % |
| 5 | **Wi-Fi**, both ways, 5 GHz, charged phone or laptop near the i29 | `iperf3` with the NAS, 30 s, with and without `-R`, line and `e`, twice in alternation | Not slower than `e` by more than 5 % |
| 6 | **Delay under load** | On the Mac, `ping -c 100 -i 0.2 <NAS>` alone, then during a transfer, line and `e` | No ping lost, median and maximum not clearly above those of `e` |
| 7 | **The file itself**, on the image that holds it | After the start, after `/etc/init.d/network reload` and after `/etc/init.d/firewall reload`, read the three masks. The network reload cuts the cables for a few seconds | `2`, `c`, `c` each time |

Checks 1 to 6 need no new image. They only change the conditions of a stability trial for a while; the cleanest is after it. If 1 or 3 fails, try `c` (`eth0` at 0, `lan0` and `lan1` at `c`, 375-385 Mb/s) before giving up.

## With T101 (`short_path`, `rx_spread`)

Read in `agent/T101-follow-the-bridge` at `ac20a1f`; nothing of this was run on the i29. The two do not touch the same files, and with the T101 switches off, as they are by default, the line works as above. With them on, no setting breaks the order, but the best masks change:

| T101 switch | Effect on the line |
|---|---|
| `short_path` 1 to 3 | Frames go straight to `lan0` or `lan1`: **the mask of `eth0` no longer serves**, and `cpu1` stays free. This is `c`, with less work for `cpu0`. Nothing to change |
| `rx_spread` = `e` alone | Every CPU copies, then hands all frames to `cpu1` because of `eth0` = `2`: **`cpu1` becomes the new limit**. Set `eth0` to `0`, or use the next line |
| **`rx_spread` = `2`** | The natural next step of the line: `cpu0` only sorts, `cpu1` copies, checks and groups, `cpu2` and `cpu3` forward. `cpu1` may then be the one that is full |
| `short_path` 3 and `rx_spread` = `2` | `cpu1` receives without copying, `cpu2` and `cpu3` forward. The first to try for one large transfer |
| `rx_spread` = `e` with `lan0` = `lan1` = `c` | Both choose by the same hash, but among different CPUs: about half of the connections get the same CPU twice, and no help from a second one. The advice of T100 supposes the same mask on both sides |
| `right_fdb`, `right_auto` | Frames that the switch forwards alone never reach a CPU: no effect |

`net_bench.sh` of T101 uses `rx_spread` = `e` for `spread`, and leaves the RPS masks as it finds them. With this image, compare `whole` (RPS off), and try `rx_spread` = `2` by hand.
