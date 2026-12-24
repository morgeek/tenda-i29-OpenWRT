# Image 15: the switches that are off, one at a time

Asked by the maintainer on 2026-12-24, 20:27 (Paris). **Nothing here has run on the i29.** These switches are in image 15 only, which is not installed: it waits for pull requests 121 and 122, for the night of image 14, and for the maintainer's word on that precise image. Image 14 has none of them.

The commands stay in one place, [`I29_TRIALS.md`](I29_TRIALS.md#the-next-image). This page gives the order, the rules and the results.

## Rules

1. First the installation, `first_checks.sh` (E1), and one hour without an error. The switches wait if that hour is not clean.
2. **One switch at a time**, and the same measurement with it off, on, and off again. A gain counts only if it goes away when the switch goes off.
3. `J1` connected, and somebody beside the i29. `short_path` stays at 0 for all of them.
4. Before and after each one: `dmesg | grep -cE 'APP_FATAL|RECOVERY'`. The number must not move.
5. **Stop** if the network stops, if a device cannot come back, or if that number moves: put the switch back, keep `logread` and `dmesg`, write it down, and do not go on to the next.
6. All are in memory only: a restart puts them back to off. A switch that brings a gain stays on alone for a night before the next one is left on. It becomes the default by a commit of its own, not before.

## The order

From what disturbs the household least to what cuts the Wi-Fi.

| # | Switch | Trial | Before it | Needs | Cuts | It is kept if |
|---|---|---|---|---|---|---|
| 1 | `dc_mcast_fair` 1: ARP, mDNS and the like reach every Wi-Fi client | E44, [reading 2](HARDWARE_MAX_6.12.md#group-frames-one-copy-for-each-client) | Reading 1 of the same page, switch off | The devices of the house, a phone that downloads | Nothing | `queue36` lost copies without it and loses none with it, and the download is not slower. No loss without it: it stays off, for want of a need |
| 2 | `shortcut` 1: between two cables, past the network stack | E68 | E51, the count of `lan0` | Two wired computers, one on each socket, `iperf3` | Nothing | The speed rises or `us0` falls by about half, no frame is missing, and a laptop that goes from the cable to the Wi-Fi keeps its network. Then one hour, then a night |
| 3 | `protection` 2, then 1: RTS/CTS on 2.4 GHz | E74, letters A to C | E43, the statistics of the firmware | A phone at two metres, a wired computer, `iperf3` | 2.4 GHz, some ten seconds at each change | The three figures of a letter are all above those of both A |
| 4 | `fast_drop` 0: the rate does not fall at once when frames are lost | E74, letter D | The same | The same | The same | The same |
| 5 | Both, as Tenda's system | E74, letter E, then A again | The same | The same | The same | Better than 3 and 4 alone |

3 to 5 are one session: the phone does not move and nobody else downloads. If none is faster, the slow 2.4 GHz (D13) has another cause, and that is a result too.

**Not in this list:** `shortcut` 2 and `short_path` 3 wait until the stop of the network is explained (D14). `dc_mcast_copies` is a limit against a device that floods the network: nothing to gain in a normal house.

## Results

To be filled in on the day, one line for each switch, a failure included. No address and no name of a device.

| # | Date | Off | On | Off again | `APP_FATAL` before / after | Decision |
|---|---|---|---|---|---|---|
| 1 | | | | | | |
| 2 | | | | | | |
| 3 | | | | | | |
| 4 | | | | | | |
| 5 | | | | | | |
