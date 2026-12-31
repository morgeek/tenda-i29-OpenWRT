# Wired packet steering on Linux 6.12: the line, and what is left to check

> **Archived.** Nothing here is a task or a state. The steering is in every image since image 13; its result is in the [hardware log](../reference/HW_FINDINGS_2026-12-20.md) §30.8, §30.9.

[`packet-steering.sh`](../../research/kernel-6.12/files/usr/libexec/platform/packet-steering.sh) shares the work on the wired frames between the four CPUs at each start, and again each time the network or the firewall changes.

| Mask | Value | Work |
|---|---|---|
| (interrupt) | `cpu0` | Takes the frame from the hardware and copies it |
| `eth0` | `2` | `cpu1` finds the port, checks and groups the frames |
| `lan0`, `lan1` | `c` | `cpu2` and `cpu3` do the bridge, the firewall and the sending |
| `phy*-ap*` | `4` | Wi-Fi reception, as OpenWrt sets it. Not changed |

**Measured on the i29** (`HW_FINDINGS_2026-12-20.md` §30.8): NAS to LAN1, masks set by hand, 430-438 Mb/s against 298-378. `cpu0` stays full: this is not the end of the road.

**Checked over the wire the same evening** (§30.9, commit `32c2b69`, a PC on the `lan0` side, masks set by hand):

| | `0`, `e`, `e` | `2`, `c`, `c` |
|---|---|---|
| LAN0 to LAN1, 1 connection, 170 s | 370 Mb/s | **413 Mb/s** |
| LAN1 to LAN0, 1 connection | 367, 355 | **416, 422** |
| LAN1 to LAN0, 4 connections | 355, 332 | **408, 416** |
| Frames missing in the output queues | 0 of 6,388,896 | 0 of 7,615,483 |
| TCP retransmissions in 170 s | 1491 | 1512, for more data |
| UDP at 300 Mb/s: lost, out of order | 0, 0 of 1,071,706 | 0, 0 of 1,071,747 |
| Ping during a transfer: lost, mean, maximum | 0, 10.0 ms, 18.7 ms | 0, 9.4 ms, 15.6 ms |

The gain is 12 to 20 % here, less than with the NAS. **In the image since `5c81b79`** (2026-12-23): the masks hold after a start and after each reload, and the cables carry 397-416 Mb/s (§33). Left: a few more runs towards the phone.

**Wi-Fi, 5 GHz** (§30.10, commit `c9782e3`): no gain, none expected. To the phone 118, 105, 122, 124 Mb/s against 126, 125, 138, 115; from it 334, 365, 340 against 323, 335, 349, 349. The mean to the phone is 7 % lower, within the scatter of the runs: a small loss is possible, not shown.
The download is slow with both settings; that is another question ([`WIFI_LOCAL_DOWNLOAD_6.12.md`](WIFI_LOCAL_DOWNLOAD_6.12.md)).

Not explained: one second at 87 Mb/s with the line in the long transfer (the lowest with the former masks was 289), and where the retransmissions of both settings come from.

## Does the line lose frames?

**No, not in the output queues.** `path_load.sh` had first given 753, 294, -440 and 227 missing frames in about a million each. That was the error of the reading: the frames sent to `lan0` and those sent by the CPU are read one after the other, and what leaves in between is counted once only.
Read **from quiet to quiet**, nothing moves at the moment of the readings, and the count is exact: 0 missing. Use the same method for any new measure.

## Order of the packets

By construction (read in `net/core/dev.c` and the flow dissector), the frames of one connection keep their order: `eth0` has one CPU to choose from, and `lan0` and `lan1` choose by addresses and ports, which the kernel finds behind the 8-byte tag. Each CPU takes its frames in the order of arrival.
A few frames may overtake others at the moment the masks change, thus at each network or firewall change, as before.

## Checks on the i29

Done on 2026-12-22: 1 to 6. 1 to 4 and 6 passed; 5 passed from the phone and is not decided towards it. Done with a transfer of 170 s instead of 300 and a Python program that follows the exchange of `iperf3` instead of `iperf3` itself. The steps stay here for the next image.

Two wired machines: the NAS on the `lan0` side, the Mac on `lan1`. `iperf3` on both; on the NAS, in Docker: `docker run --rm --network host networkstatic/iperf3 -s`. No restart, nothing written to flash.
Copy `tools/hwtest/path_load.sh` and `rps_try.sh` to `/tmp`. On an image with the former masks, set the line by hand; note the values first and put them back at the end:

```sh
cd /sys/class/net; for i in eth0 lan0 lan1; do echo $i $(cat $i/queues/rx-0/rps_cpus); done
echo 2 > eth0/queues/rx-0/rps_cpus; echo c > lan0/queues/rx-0/rps_cpus; echo c > lan1/queues/rx-0/rps_cpus
```

| # | Check | How | Passes when | State |
|---|---|---|---|---|
| 1 | **Loss, long transfer** | Everything quiet: `sh /tmp/path_load.sh 330 line`. Ten seconds later, on the Mac: `iperf3 -c <NAS> -R -t 300`. It must end before the reading does | `missing` under 100, 0 refused by the backlogs. Rate at least 400 Mb/s | Passed |
| 2 | **Same with `e`** | `sh /tmp/rps_try.sh e 330`, same transfer | Retransmissions (`Retr`) with the line not clearly above those with `e` | Passed |
| 3 | **Order and loss, seen by the receiver** | `iperf3 -c <NAS> -R -u -b 300M -l 1400 -t 60`, line then `e` | 0 out of order, and no more lost than with `e` | Passed |
| 4 | **Other direction**, LAN1 to LAN0 | Check 1 without `-R`, 60 s, 1 then 4 connections, line and `e`, twice | Not slower than `e` by more than 5 % | Passed |
| 5 | **Wi-Fi**, both ways, 5 GHz, charged phone or laptop near the i29 | `iperf3` with the NAS, 30 s, with and without `-R`, line and `e`, twice in alternation | Not slower than `e` by more than 5 % | From the phone: passed. To the phone: -7 % on average, **beyond the mark**, but the runs of one setting differ by up to 20 %: not decided, to repeat on the image |
| 6 | **Delay under load** | On the Mac, `ping -c 100 -i 0.2 <NAS>` alone, then during a transfer, line and `e` | No ping lost, median and maximum not clearly above those of `e` | Passed |
| 7 | **The file itself**, on the image that holds it | After the start, after `/etc/init.d/network reload` and after `/etc/init.d/firewall reload`, read the three masks | `2`, `c`, `c` each time | Passed on `5c81b79`, 2026-12-23 (`HW_FINDINGS_2026-12-20.md` §33.3); the cables did not drop |

Checks 1 to 6 need no new image. They only change the conditions of a stability trial for a while; the cleanest is after it. If 1 or 3 fails, try `c` (`eth0` at 0, `lan0` and `lan1` at `c`, 375-385 Mb/s) before giving up.

## With T101 (`short_path`, `rx_spread`)

Both are in image 13, off by default: the line then works as above. **Measured on 2026-12-23 (§34), with these masks:** only `short_path` 3 brings something, 719-898 Mb/s, and it waits (D14: [the stop of the network](../reference/NETWORK_STOP_2026-12-23.md)). `rx_spread` makes the cables slower.
What the code let expect, written before:

| T101 switch | Effect on the line |
|---|---|
| `short_path` 1 to 3 | Frames go straight to `lan0` or `lan1`: **the mask of `eth0` no longer serves**, and `cpu1` stays free. This is `c`, with less work for `cpu0`. Nothing to change |
| `rx_spread` = `e` alone | Every CPU copies, then hands all frames to `cpu1` because of `eth0` = `2`: **`cpu1` becomes the new limit**. Set `eth0` to `0`, or use the next line |
| **`rx_spread` = `2`** | The natural next step of the line: `cpu0` only sorts, `cpu1` copies, checks and groups, `cpu2` and `cpu3` forward. `cpu1` may then be the one that is full |
| `short_path` 3 and `rx_spread` = `2` | `cpu1` receives without copying, `cpu2` and `cpu3` forward. Measured (§34): no more than level 3 alone |
| `rx_spread` = `e` with `lan0` = `lan1` = `c` | Both choose by the same hash, but among different CPUs: about half of the connections get the same CPU twice, and no help from a second one. The advice of T100 supposes the same mask on both sides |
| `right_fdb`, `right_auto` | Frames that the switch forwards alone never reach a CPU: no effect |

`net_bench.sh` of T101 uses `rx_spread` = `e` for `spread`, and leaves the RPS masks as it finds them. `rx_spread` = `2` was tried by hand on 2026-12-23 (§34): no gain. `whole` (RPS off) was not.
