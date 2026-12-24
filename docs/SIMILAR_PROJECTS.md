# The i29's defects compared with similar OpenWrt projects

2026-12-21. Asked by the maintainer: have other projects on similar hardware met the same problems? Method: public code and discussions,
read only. **Nothing here was run on the i29, and no driver change was made.** Defect numbers (D1...) are those of
[`STABILITY_STATUS.md`](STABILITY_STATUS.md).

## Projects read

| Project | Hardware | Revision read |
|---|---|---|
| [mordesku/openwrt-tp-link-ax50](https://github.com/mordesku/openwrt-tp-link-ax50) (our base, pinned at `04bbf10`) | TP-Link Archer AX50: GRX350, WAV654, `gen6` firmware (ours is `gen6b`) | `83b3300`, 2026-12-21; [forum thread](https://forum.openwrt.org/t/wip-tp-link-archer-ax50-v1-lts-kernel-6-12-experimental-build/255163) |
| [nexelia/NexeliaWRT](https://github.com/nexelia/NexeliaWRT/tree/experimental/ax50-linux-7.3) | Archer AX50, Linux 7.3 | `4739e1b`, 2026-12-12 |
| [grische/linux](https://github.com/grische/linux/tree/intel-mips-xrx500-v6.18) | AVM FRITZ!Box on xRX500, Linux 6.18; no WAV600 driver used here | `821da2d` |
| [maxlinear/iwlwav-dev](https://github.com/maxlinear/iwlwav-dev) | Vendor Wi-Fi driver | `fca8470` |
| [Tenda TX9 Pro thread](https://forum.openwrt.org/t/tenda-tx9-grx500/137905) | GRX350, 16 MiB SPI flash: the closest board | Last post 2023-03; no OpenWrt image reported |

## Comparison

| Our defect | Elsewhere | What it means for us |
|---|---|---|
| D2: `APP_FATAL` 244 / 2 / 34 | **No other report found.** The AX50 has firmware asserts with other codes ([issue 15](https://github.com/mordesku/openwrt-tp-link-ax50/issues/15)). mordesku and Nexelia hard-code `is_continuous_interferer_detection_needed = 1` like us, and contain no message that sets its threshold; the vendor driver has one | On the i29, no assert with the detection off (4 h 37, 2026-12-22). Cause read since in the firmware: the missing hidden master VAP (`0019` with `0020`). Decoding and tests: `WIFI_APP_FATAL_ANALYSIS.md` ([PR 67](https://github.com/morgeek/tenda-i29-OpenWRT/pull/67)) |
| D3: `reboot` hangs | grische's [`intel_grx500_wdt.c`](https://github.com/grische/linux/blob/intel-mips-xrx500-v6.18/drivers/watchdog/intel_grx500_wdt.c) also leaves the watchdog armed on reboot; its comment says procd's graceful reboot is known not to reach the syscall on that platform | Supports the choice made in `d60fe62`, checked five times on the i29 since (R4) |
| D1: broadcast and multicast | No report found. In their DirectConnect path mordesku and Nexelia still send group frames as `(vap << 8) \| 0xff`, the encoding that `0010` replaces | Nothing to take over. On the i29 the correction that works is `0012`, one copy per client; `0010` alone was not enough. Whether the AX50's `gen6` firmware has the same fault is unknown |
| D5: LAN1 44.7 Mb/s when the router sends | Nexelia measured [263 to 291 Mb/s](https://github.com/nexelia/NexeliaWRT/blob/experimental/ax50-linux-7.3/docs/nexelia/WIFI-PERFORMANCE-20261209.md) (TCP, 8 s, router as an endpoint). Other board, kernel and tool. mordesku's Ethernet driver clears `SG`, `HW_CSUM` and `TSO` | Explained since: one sending process was the limit. Traffic that crosses the i29 reached 293-362 / 323-358 Mb/s, limited by `cpu0`, and 393-417 between the cables with image 13 (R10, [HWF §34](HW_FINDINGS_2026-12-20.md)) |

## Upstream fixes since our base

| Commit | Content | State for the i29 |
|---|---|---|
| [`151db5c`](https://github.com/mordesku/openwrt-tp-link-ax50/commit/151db5c39d), [`660f2c2`](https://github.com/mordesku/openwrt-tp-link-ax50/commit/660f2c23aa) (12-18) | Reload, reauthentication and recovery | Already ported in `0009` |
| [`83b3300`](https://github.com/mordesku/openwrt-tp-link-ax50/commit/83b330090ee982a4d105f757ee3fcd303f137753) (12-21) | **Wi-Fi receive buffers reused before DMA1-TX had read them: packets substituted or duplicated.** Also a WAN queue fix. Together, on the AX50: upload from 192 to about 800 Mb/s | **Taken as `0013`**, on the i29 since 2026-12-22 (below). What was written before: our base has the same code (`wave600_dma_rx_dc_mode0()`, `dma-lab-cnt = <2>` in our device tree). Effect on the i29 not measured; no link with D2 shown. The WAN part (switch port 15) mainly serves the hardware offload, which is off on the i29, but our LAN0/PoE socket uses the same WAN path: to test separately |
| [`c5be1b3`](https://github.com/mordesku/openwrt-tp-link-ax50/commit/c5be1b33e4b340fed796ac81ef8451d74ee2f62d) (12-21) | Firmware status checks, locking, scan, beacon buffers, management ring full | Read, [below](#c5be1b3-point-by-point): three details left |

Moving the base is not a drop-in: applied in order on `83b3300`, patches `0001`, `0002`, `0005`, `0009`, `0010` and `0012` have rejected
hunks (143 for `0002`; mordesku now has its own multi-VAP code). All twelve apply on `04bbf10`.
Taking `83b3300` alone onto our base with the twelve patches is much smaller: two hunks are rejected
(`wave600_dma.c`, near lines 1856 and 1890).

**State (2026-12-22):** the receive-buffer half of `83b3300` is patch `0013` (#69), on the i29 since image `c234dd0`; its first version broke the
recovery, the corrected one works (HW_FINDINGS §27, §28). The WAN half is [`datapath/0006`](../research/kernel-6.12/datapath/README.md), off by default; `c5be1b3` is read [below](#c5be1b3-point-by-point). Still to do on the i29 for `0013`: a numbered UDP stream from a Wi-Fi client to a wired host, counting missing, duplicated and altered packets before and after.

### `c5be1b3`, point by point

Read on 2026-12-24 (T173), in the code only. No code was taken.

| What it does | Ours |
|---|---|
| Keeps the old beacon until the firmware has left it | The same fault was in our driver: `0049`, where a second change also waits for its turn, and a crash brings the newest beacon back |
| Refuses a management frame when the ring is full | `0047`, by the number of each frame |
| Reads the status of `STA_ADD` | `0046` |
| Scan, radar wait and change of channel: locks, back to the channel when a scan is given up | Written in another way in `0031` to `0034` and `0039`; a request during a restart of the firmware is refused by the queue of the requests |
| Fills the 16 bytes of `PRE_ACTIVATE` | `0001` already does, for the firmware of the i29 |
| Gives back the mapping of frames still waiting when the driver is removed | Not done. That path is not the one of the i29's frames; to be seen with the DMA checks of S10 |
| Reads the status of `SET_DEFAULT_KEY_INDEX` | **Left.** Nothing would say it if the firmware refused |
| Forgets a group key that `hostapd` deletes | **Left.** Ours gives it back to the firmware after a restart; `hostapd` gives a new one in any case |
| Counts the time of a change of channel with the real beacon interval | **Left.** Ours counts 100 ms for each beacon, right as long as nobody changes the interval |

## Limits

- The forum pages and issue 15 were read through an automatic summary; closed issues of mordesku's repository were not seen.
- "No report found" means not found in these sources, not that the defect does not exist elsewhere.
- Upstream figures are their authors' own; none was reproduced.
