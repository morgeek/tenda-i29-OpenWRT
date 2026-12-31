# The first candidate of image 17, read on the i29

> **Archived.** Nothing here is a task or a state. Later images are in the [hardware log](../reference/HW_FINDINGS_2026-12-20.md), from §60 on.

`image17-rc1`, commit `49440d2`, 2026-12-26, from 18:50 to 20:25 (Paris). Readings of the agent that has the router (T222, PR 157), put in order here. Its installation and its first checks are §60 of the [hardware log](../reference/HW_FINDINGS_2026-12-20.md). What to do about them: [`PLAN.md`](../PLAN.md).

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

## Follow-up live checks (`21:47–21:50`, uptime `3 h 59`, `T231` / PR 165, on maintainer request)

All temporary toggles were restored to the `5/7` `T199` baseline at `21:50:39` (Paris `22:50`; undisturbed hours restart from `22:50`) (`right_auto=off`, `gro=off`, `dc_mcast_copies=0`, `stats_period=0`, `cpu_cost=0`, `tx_frames=0`, `short_path=0`, `shortcut=0`).

| Check | Result | Action / Status |
|---|---|---|
| `GRO=on` vs `GRO=off` with `right_auto="lan0 lan1"` (`A-B-A-B`, 4 streams) | `GRO=on`: **`477.9` / `473.0 Mb/s` (`+59–60 %`)**, `poll -18.1 %` (`19.3` vs `23.6 µs`), **`0` `softnet_stat` drops** (vs `+37` on `CPU2` with `GRO=off`), `right_auto` stayed `state=on`, `0` new `dmesg` lines | Local-TCP gain only: `gro` stays `off` in `T199` until cable-to-Wi-Fi `A-B-A-B` is run |
| `rx_csum=2` & `free_jumbo` under ~3.5 GB load | **`7,206,566` `good`**, `0` `bad`, `0` `missed`, `0` `false_alarm`; `free_jumbo=127` immobile | Verified live, but for `missed` and `false_alarm`: they cannot move in mode 2 (HWF §61) |
| `softnet_stat` skew | Cumulative drops: `CPU2=134` (`0x86`), `CPU3=161` (`0xa1`, `time_squeeze=1`); `CPU3` receives `18x` fewer RPS deliveries (`158k` vs `2.89M`). `queue=35` drops (`2,887` cumulative) stayed flat (`0` delta) | Recorded in `HARDWARE_MAX_6.12.md` |
| `dc_mcast_copies` (`0 -> 60 -> 100 -> 0`, `8 s`/step) | `60`: `too_old +705` (`-67 %`) **but `ping_ok=0/1`**; `100`: `+1,023`, `ping_ok=1/1` | Do not adopt `60` without prolonged client-reachability test |
| `stats_period=2` (`6 s`, restored to `0`) | Live RSSI & HE `1,080.6 MBit/s` confirmed (`0053`/`0054`); `usteer` still reports `noise: 0, load: 0` | Needs `dump_survey` (`F11`) after image 17 |
| Two bands with one name and different kinds of WPA | A Wi-Fi 6 client was cut when it changed band (13 lines in the log) | The maintainer chooses the kind; `/pro/` warns (T232) |
| `maxassoc` asymmetry | `radio0_0.maxassoc=64` vs unset on `radio1_0` (`usteer` shows `max_assoc: 0` on 5 GHz) | Pending cleanup |
| `soc_temp_c` missing from `getStatus` | `rpcd/i29pro` cached `soc_temp_c` (`70 °C`) but omitted it from `getStatus` JSON (only Wi-Fi `60 °C` reached `/pro/`) | **Corrected by PR 166 (`T233`)** |
| `getStatus` `htmode: "VHT80"` on `HE80` | Intentional mapping via `htmode_for_ui()` (mapped back to `HE80` by `htmode_to_system()`) | Not a bug |
| `T229` scan disassembly (`mtlk.ko`, PR 162) | `SET_CHAN` `0x040B` writes `offset 212 = param 142` (zeroed by `0001`); `0x040C` (`GET_CHANNEL_LOAD`) sends `4 B` zeros -> `LE32` reply (`30 s` timeout) | Ready for `W24`/`F4`/`F11` after image 17 |
