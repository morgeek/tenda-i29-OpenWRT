# The first candidate of image 17, read on the i29

`image17-rc1`, commit `49440d2`, 2026-12-26, from 18:50 to 20:25 (Paris). Readings of the agent that has the router (T222, PR 157), put in order here. Its installation and its first checks are §60 of the [hardware log](HW_FINDINGS_2026-12-20.md). What to do about them: [`PLAN.md`](../PLAN.md).

## Health, after 1 h 36

| | |
|---|---|
| Crashes of the Wi-Fi firmware, kernel errors | 0, 0 |
| Memory | 103,744 kB in all, 25.1 to 28.9 MB available (19.2 on image 16) |
| Temperature | 68.8 °C, Wi-Fi chip 59.0 °C |
| Clients | 11 on 2.4 GHz, 5 on 5 GHz |
| Drops, bad checksums, pause frames of the sockets | 0. `rx_csum`: 205,474 good, 0 bad |
| Answers of `/pro/` | The 20 readings answer |

These hours ran with five of the seven switches of T199 on ([which ones](../STATUS.md#what-runs)): they say nothing of an image with every switch off.

## Tried once, with success

| What | Seen | What it does not prove |
|---|---|---|
| Fewer copies of group frames (`dc_mcast_copies`, `0031`), 10 s each | Frames too old in the chip: +1,260 without a limit, +48 with 1 | That the printers and the speakers are still found. The limit stays at 0 |
| `right_auto` with a table of the guest isolation | It steps aside and comes back | A guest who joins |
| *Connection Watch*, counters, time by hand, SNMP settings | They answer, a wrong time is refused | Their action when the Internet is really cut |
| A device paused, then released (E24) | `i29_pause` written and removed | — |
| Router mode | Refused by default | The mode itself |
| Scan with the networks on the air | 4 s and 9 s, nobody disconnected | It finds **one** network only (W24) |

## Faults found

| Fault | Where it goes |
|---|---|
| `apk update` fails: the list names a folder that OpenWrt does not have | PR 160 |
| The read-only account had no file of rights; 802.11r refused by `hostapd` | PR 155 |
| `tx_failed` counts frames that nobody sent | W23 |
| A scan finds one network | W24 |
| A change of the processor clock logs `R4K timer is unstable` | S11 |
| `HE_MU_OPERATION` and `GET_MAC_VERSION` refused (`-122`) at each start | Nothing to do now: the firmware does not know them, and nothing else fails |

**The copies of group frames are not what slows the downloads (D13).** At rest they make about 90 frames too old in 30 s for a 5 GHz device; a download makes 4,439 in the same time (§51).

## The hardware, for later

- The processor announces `dsp mt eva` and no `mips16`: this is why the packages must be those of `mips_mips32`.
- With `tx_frames` at 0, the chip may hold 32 frames to send. 15 were out in ordinary traffic, in the chip and in its ring together. This does not prove the first suspect of W21.
- The ordinary buffers of the switch take 18 MiB, 9,193 of 9,215 free at rest. **Not a reserve of memory to take for the router mode as it is:** `tx_frames` draws on the same buffers.
- `survey dump` is empty although `fw_stats` has the load, the use and the noise of the channel: the base of F11.
- The driver announces the client mode (`managed`) and has none (W12).
