# wave600 driver for the i29: gen6b firmware interface and the patches that make it work (`0001`-`0049`)

**State (2026-12-24):** this is the Wi-Fi of the i29 on Linux 6.12 (plan A). It runs on the bench i29 since 2026-12-20, on both
bands. The installed image, the 14th, holds `0001` to `0014`, `0018` to `0020` and `0022` to `0030`; `0022`, `0029` and `0030` are new in it. `0031` to `0043` are for the next one, `0044` to `0049` for the one after it.
2.4 GHz WPA2 with 14-16 clients, 5 GHz WPA3 with 3-5, a phone at 267.8 / 289.2 Mb/s on 5 GHz, and no firmware crash for 12 h 44, then 13 h 49, since `0019`
with `0020`; then one of another kind after 6 h 44 on image 14, corrected by `0036` ([HW_FINDINGS §20-42](../../../docs/HW_FINDINGS_2026-12-20.md)).
Open defects and release criteria: [`docs/STABILITY_STATUS.md`](../../../docs/STABILITY_STATUS.md) (D1-D15, R5-R8, R12); Wi-Fi parity scope and acceptance: [`docs/WIFI_6.12_PARITY.md`](../../../docs/WIFI_6.12_PARITY.md).
The sections below `0001` and `0002` were written on 2026-12-15, before the board; their "to check" lists are answered
where the board has answered them.

| Patch | What it does | Proven where |
|---|---|---|
| `0001` | gen6b (chip `0x0910`, firmware 6.1.1.72) message IDs and layouts, bring-up order, CHI area, firmware names, PSD.bin | On the board (2026-12-20) |
| `0002` | Several SSIDs per radio (7 at most since `0019`), frames attributed by VAP and station IDs | Fake firmware ([`mock/`](mock/README.md)) with three SSIDs. On the i29, a second network was on the air on 5 GHz for a moment on 2026-12-22; **no client has joined it yet** |
| `0003` | With DirectConnect, no 20,480 host receive buffers (about 49 MB): the vendor driver allocates none for the data path | On the board, with the 2,048 that the firmware still needs (`0008`) |
| `0004` | gen6b mailbox counter (`0x2570e8`), 624/528-byte message slots, management entries first in the RD pool | Simulated chip, then the board: without it the driver stops at its first message |
| `0005` | NexeliaWRT's corrections: station table full, open-SSID stations authorized, station flags and 64-bit counters | Simulated chip, then the board |
| `0006` | Active antennas through cfg80211 (`iw phy X set antenna`), for the thermal guard as Tenda's `limitTemperature.sh` | On the board: antenna `0x5↔0x1` / `0xa↔0x2` switch ([HW_FINDINGS §18](../../../docs/HW_FINDINGS_2026-12-20.md)) |
| `0007` | Check a received descriptor's `payload_addr` before `phys_to_virt()`: the Data Bus Error seen at the first client; a bad descriptor is recycled | On the board ([§20](../../../docs/HW_FINDINGS_2026-12-20.md#20-flashed-612112-antibrick-recovery-and-dual-band-wi-fi-6-data-path-pr-62); PR #57's first version looped, the boot guard caught it) |
| `0008` | gen6b in DirectConnect mode 0 still needs **2,048** host receive buffers (1,728 B, `min(rd_pool_num, rx_out.entries)`); DirectConnect configuration replayed when `eth0` opens after the Wi-Fi | On the board: the data path on both bands (§20) |
| `0009` | Fault recovery restores DirectConnect, UMT, DMA and group keys; 802.1X filter in step with the station; TX power not changed with stations connected; station activity from received frames (no more deauthentication every 300 s) | On the board: forced and spontaneous recoveries, WPA3 traffic ([§21](../../../docs/HW_FINDINGS_2026-12-20.md#21-5-ghz-wpa3-sae-rejection-post-recovery-dcdpumt-blackout-and-dc-rx-activity-patch-0009)) |
| `0027` | Completes `0009`: the bytes received from each client. With DirectConnect the driver counted the frame and not its length: 269 bytes for 17,861 packets on the i29, so `/pro/`, Home Assistant and `/metrics` leave the value out. The network driver now gives the length with the question "whose frame is this?". Frames that the switch would forward by itself (T101, off) are not in it | Fake firmware: fails without, passes with it. In image 13, on the i29 since 2026-12-23; the value was not compared there. Left: show it again in `/pro/`, `i29prod` and `/metrics` |
| `0010` | Group frames through DirectConnect carry the group flag of DW0 (bit 13) and group index 0, as the vendor driver of the i29's generation does: they went out as unicast to station 255, so broadcast and multicast never reached Wi-Fi clients. `dc_group_flag=0` restores the old encoding to compare | Local fake-firmware scenarios and Wave600 mock CI #17 (`7340206`). On the board it was **not enough alone**: ARP from a wired host still failed ([§23](../../../docs/HW_FINDINGS_2026-12-20.md)); `0012` completes it |
| `0011` | The port's "stuck IRQ" diagnostic in `wave600_dma_poll()` no longer reads a DirectConnect ring that is not there (the intermittent NULL pointer of the CI) | 16/16 local fake-firmware scenarios and Wave600 mock CI #17 (`7340206`). On the board since 2026-12-21, but nothing there removes or resets a port on purpose |
| `0012` | Group frames through DirectConnect are copied as PTK-encrypted unicast to each authorized station of the VAP. Beyond `dc_mcast_rate` (100) frames per second and SSID, only ARP, ICMPv6, DHCP, DHCPv6, mDNS, SSDP, WS-Discovery and LLMNR still are; the rest takes the `0010` path. `dc_mcast_to_ucast=0` turns it off | Its first version, every frame without a limit, passed the live A/B in [HW_FINDINGS §24](../../../docs/HW_FINDINGS_2026-12-20.md#24-directconnect-multicast-to-unicast-fix-0012-ab-proof--protocol-verification-2026-12-21); this version, on the board in image `c234dd0` (2026-12-22): fresh ARP to clients of both bands, printer reached over mDNS and TCP. IPv6 neighbours too ([§30.2](../../../docs/HW_FINDINGS_2026-12-20.md)). SSDP, DHCP renewal and the limit are **not proven there** with this version ([§28.1](../../../docs/HW_FINDINGS_2026-12-20.md#281-group-frames-through-lan1-0012-phone-speed-what-is-left-0810-local)) |
| `0013` | With DirectConnect, the switch hardware (UMT MSG0) returns the receive buffers to the firmware, no longer the CPU: it returned them when the DMA had read the descriptor, not the frame, so Wi-Fi to wired packets could be replaced or duplicated. Second half of mordesku's `83b3300` (2026-12-21); its WAN half is [`datapath/0006`](../datapath/README.md), off by default. `dc_rx_read` in `dc_diag` now stays 0 | Fake firmware: 8 of 8 buffers returned too early before the patch, none after; UMT and DMA transfers are not simulated. **First version failed on the board (2026-12-22, §27):** after the first firmware crash the DMA channel stayed off and no client had a network until a reboot. **The corrected version works there** (image `c234dd0`, [§28](../../../docs/HW_FINDINGS_2026-12-20.md)): two crashes recovered in 4.0 and 5.4 s with traffic back; phone upload on 5 GHz 289.2 Mb/s against 15.8 without the patch (one test each). Lost or duplicated packets were never counted on the i29 |
| `0014` | Module parameter `interferer_detect` (default 1, unchanged behaviour): 0 leaves the firmware's continuous-interferer detection off, the source of the assert 244/2/34 before `0019` | On the board since 2026-12-22 (images `c234dd0`, `d3a1ee2`, `6cdeea5`), both values used; with `0019` and `0020` it stays at 1 |
| `0018` | A firmware recovery and an operation of cfg80211 (hostapd, `wifi reload`, `iw`) no longer run at the same time: requests that are not the recovery's are refused until it ends, and it holds the wiphy mutex of both radios. An operation that comes during a recovery waits for it (4 to 5.4 s on the i29). Numbers `0014` to `0017` are used or reserved by other work | Fake firmware: the crossing leaves 5 GHz in a mixed state without it, not with it. In image 13, on the i29 since 2026-12-23, where no recovery has happened since; that this caused the loss of 5 GHz clients of 2026-12-22 is not proven |
| `0019` | A hidden master VAP (number 7) on each radio, as Tenda's driver sets up, so that the firmware's answers reach the right radio: one cause for the asserts 244/2/34, 2302/0/71 and 137/5/33. At most 7 networks per band. **Never without `0020`** | Read in the firmware, two simulators; on the board with `0020` since 2026-12-22 (image `d3a1ee2`, hardware log §30): no assert with the interferer detection on, 12 h 44 in one run (§33.1) |
| `0020` | Order of the requests of a VAP, as the i29's firmware wants it: `STOP_VAP_TRAFFIC` only after `SET_WMM_PARAMETERS`, no AP left half started, the hidden VAP of `0019` not forgotten during a recovery. **`0019` must not be installed without it**: each time a band goes down the firmware would stop, 1138/2/9 | Rules read in the firmware; each case fails on the fake firmware without the patch and passes with it, 4 modes; On the board with `0019` since 2026-12-22: 12 h 44 without an assert (§33.1), and the bands stopped and started without one (§33.3) |
| `0022` | The signal of a client goes to the firmware when it associates, as with Tenda's driver. It was sent as 0, and the firmware takes the first transmit rate from it: every Wi-Fi 4, 5 or 6 client started with the fastest rate of its table, near or far. No measure: the slowest. `iw` no longer starts a client with the signal of the last frame heard, maybe a neighbour's. **Does not explain D13:** next to the i29 (-40 to -42 dBm) the first rate is the same for HT and VHT, one step lower for HE | Use of the field read in the i29's firmware. Fake firmware: a request with 0 is a violation; fails without the patch, passes with it, 4 modes. Compiled for the i29; **not on the board** |
| `0023` | A client whose address has `88:8e` as third and fourth bytes (one random address in 65,536) can connect: its management frames were taken for EAPOL and never reached hostapd | Fake firmware: refused without it, connects with it. In image 13, on the i29 since 2026-12-23; no such client was seen |
| `0024` | A beacon or probe response of less than 36 bytes is ignored: anyone's made the kernel print a warning with a call trace | Fake firmware, test kernel with `CONFIG_BUG`: warning without it, none with it. In image 13, on the i29 since 2026-12-23: no such warning, but nobody sent such a beacon on purpose |
| `0025` | Temperature of the Wi-Fi chip in `temp1_input`: message `PVT_READ`, the sensor of Tenda's `gPVT`. The driver asked for a message that this firmware does not have, so `i29-thermal` had nothing to watch on the radios. One sensor for the chip, not one per band | Fake firmware. Request read in the i29's firmware: served one at a time, whatever the radios do. **On the board** since 2026-12-23: 57 to 60 °C (§33.3, §36) |
| `0026` | A recovery that fails is tried again: after 5 s, then after twice as long each time, up to 5 min. A network that does not come back makes the whole recovery start again, three times at most; then it is taken out of the firmware and declared off, and the others go on. Once the driver is being removed, no recovery can start. **Do not install `0018` without it**: alone, one start of the firmware that fails leaves both bands off until somebody acts | Fake firmware: the networks are back after about 6 s, never without the patch; a network refused three times, a firmware that goes silent, the removal of the driver at bad moments. In image 13, on the i29 since 2026-12-23, where no recovery has happened since |
| `0028` | The counter of the group frames never starts again with the same key: renewal of the key by hostapd, recovery of the firmware, interface that comes back up. The driver gave every group key with the same first number. Each start now has its own, in the bytes that the firmware keeps, and a key given before its VAP exists is sent once the VAP is there | Counter read in the firmware 6.1.1.72. Fake firmware: fails without, passes with it, in the four modes. In image 13, on the i29 since 2026-12-23; the counter was not read there |
| `0029` | Statistics of the firmware (was the draft `0021`). `fw_stats` gives one line per radio (channel, load, noise, channel use) and one per client (real rate, signal, retries, losses, frames per aggregate). With `stats_period=N`, `iw station dump` also has the transmit rate, the retries and the failures. **Nothing is asked by default**, only when `fw_stats` is read. Fixed size, one request at a time, a network on the air, and none after one without an answer | Message, sizes and rules read in the firmware 6.1.1.72; offsets from Intel's GPL source. Fake firmware: passes in the four modes, and fails when one of the rules is taken out; compiled for the i29. **Not on the board** |
| `0030` | A load of the driver that fails stops the recovery and the telemetry too, before the memory is freed. Until now only the removal of a loaded driver did. Files of the statistics removed as well | Fake firmware, with the lines of `wave600_pci.c` itself: without the patch the test kernel stops, on a timer that is still running in freed memory. **Not on the board** |
| `0031` | `dc_mcast_copies`: the most copies of group frames per second and network, ARP and discovery included, against a device that floods the network. Beyond, they take the group path. **0 by default: no limit** (audit A23) | Fake firmware. **Not on the board** |
| `0032` | One channel message at a time, and none left open: a network that came or went during a scan, or after a scan or a radar wait on a radio without a network, stopped the firmware (2072/0/10, 2118/0/10). One function changes the channel, power limits and calibration first; a scan ends on the channel of the networks, also when it is given up; an interface scans through its own VAP; an interface switched off during its scan no longer leaves it running on freed memory ([below](#channel-country-and-radar-the-vendors-order-and-ours)) | Rules read in the firmware 6.1.1.72. Fake firmware and simulated chip refuse the wrong orders; each check fails on a driver broken on purpose. **Not on the board** |
| `0033` | A new country reaches the networks on the air, with one channel message on the same channel; each radio gets the region, so 5 GHz looks for European radars in Europe; no power limit above the one of cfg80211 (France: 20 dBm on channels 52 to 64, 14 above 5725 MHz, where the driver sent 23). Nothing changes on channels 1-13 and 36-48 in France. **Needs `0032`** | The same. **Not on the board** |
| `0034` | Radar waits and radars as cfg80211 and hostapd expect: a radar during the wait makes hostapd choose another channel, a restart of the firmware during the wait starts it again, no detection asked for a scan (audit A26, A27). `/pro/` goes on refusing channels 52 to 140 until this has run on the i29. **Needs `0033`** | Fake firmware, with hostapd, and radars made up at each moment. **Not on the board**, and no real radar was ever heard |
| `0035` | `fw_drops`: the frames that the firmware took from the host and did not send, by reason, client by client and without an address: too old, over the share of the air, thrown away with a queue or a key. The last place where a [slow download](../../../docs/WIFI_LOCAL_DOWNLOAD_6.12.md) could lose frames unseen. It shares the answer of `fw_stats` (`0029`) | Places of the counters read in the firmware 6.1.1.72, but for `too_old`. Fake firmware: fails when one of them is wrong. Compiled for the i29. **Not on the board** |
| `0036` | The driver no longer tells the Wi-Fi 6 clients that they may mix several kinds of traffic (TIDs) in one frame: the firmware takes such a frame from nobody and stops, 170/18/4 (D15). Tenda's and Intel's drivers never announce it for this chip. Applies with or without `0031` to `0035` | Condition read in the firmware 6.1.1.72 ([analysis](../../../docs/WIFI_APP_FATAL_ANALYSIS.md#11-another-assert-170184-t165)). Fake firmware and simulated chip: they stop without it, not with it. **Not on the board**; that a client sent such a frame there is inferred |
| `0037` | The driver announces to the clients no more than Intel's and Tenda's drivers do for this chip ([the list, with the reasons](../../../docs/WIFI_6.12_PARITY.md#what-the-access-point-announces)). Gone: the reception of STBC in Wi-Fi 4, 5 and 6; in Wi-Fi 6, All Ack, BSR, BQR, the short preamble with 1x LTF, the extended range on 106 tones, the sending of STBC. A client may send whatever is announced. **Needs `0036`** | Intel's public source for this chip, and the tables of the i29's own module. BSR and BQR read in the firmware 6.1.1.72, which throws them away. Fake firmware and simulated chip: each of them, put back, fails. **Not on the board** |
| `0038` | The driver asks the clients for 16 µs of padding behind each Wi-Fi 6 frame (PPE thresholds), as Intel's and Tenda's do. It asked for none: the chip had less time to read the end of a frame before its answer. **Needs `0037`** | The same. **Not on the board**: whether frames were lost for that is not known |
| `0039` | With networks on the air, a scan comes back to them after each channel and stays 200 ms. Before, their clients heard nothing for 1.3 s on 2.4 GHz and 4.1 s on 5 GHz; now for 0.2 s at most. The scan lasts longer: 4.0 and 9.6 s in the whole simulated system. Its messages no longer fill the log. **Needs `0032`** | Intel's driver, which stays 1 s after each channel; the 200 ms are those of Linux's `mac80211`. Fake firmware, which refuses two channels in a row and reads the length of each stay. **Not on the board** |
| `0040` | A new transmit power counts at once, clients or not: power limits and one message on the same channel, as for a country. Before, nothing happened while a client was connected, although `/pro/` showed the new power; without a client it was taken off twice at the next channel message. **Needs `0033`** | The vendor's order (`core_config.c`). Fake firmware. **Not on the board** |
| `0041` | The driver asks the firmware to report the radars it hears, before the first radar channel after each start of the firmware. It never did: **no radar would have been reported, on any image without this patch. Keep it off channels 52 to 144.** If the firmware refuses, the channel does not start. Nothing changes on channels 36 to 48. gen6b only: the AX50's firmware has not been read. **Needs `0034`** | Request, switch and report read in the firmware 6.1.1.72 and in Intel's driver. Fake firmware, which now keeps its radars until it is asked; simulated chip, where the network of OpenWrt leaves the channel of a radar. **Not on the board**, and no real radar was ever heard |
| `0042` | The parameter `protection`: does a network ask the devices around for silence before its data (RTS/CTS)? 0 never, as before; 1 where frames get lost, as the vendor's driver starts; 2 always, as Tenda's; 3 and 4 the same with CTS-to-self. Read when a network starts. The largest difference known between Tenda's driver and ours, and the best lead for D13, **not proven** | `SET_BSS`, byte 5: read in the firmware 6.1.1.72, in the vendor's driver and in Tenda's start script ([page](../../../docs/TENDA_WIFI_COMMANDS.md)). Fake firmware: the value that arrives. **Not on the board**: E74 |
| `0043` | The parameter `fast_drop`: 0, as Tenda's, some lost frames no longer lower the rate at once; 1, they do; -1, nothing is sent, as before, and the firmware starts with 1. Read when a band starts. gen6b only. **Needs `0042`** | The same. **Not on the board**: E74 |
| `0044` | A client that sleeps is no longer taken for one that is gone. It only sends empty frames, which the chip keeps to itself: after five minutes `hostapd` could send it away, and it had to come back (W16). The driver now asks the chip whether it has heard the client since the last question, when somebody reads one that has said nothing for 10 s, and at most every 10 s. gen6b only. **Applies after `0043`** | The question and its answer, one bit for each client: read in the firmware 6.1.1.72 and in Intel's driver, which asks at each reading. Fake firmware with the real `hostapd`; four drivers broken on purpose fail. Whole simulated system, with a limit of 30 s: such a client is sent away after 31 s by the driver before, and is still there nearly three minutes later with this one. **Not on the board**: E76 |
| `0045` | The firmware takes two requests at a time. A third one now waits for its turn, as in the queue of Intel's driver; it was refused at once, so a client could fail to join because two programs were reading the temperature (W17). **Applies after `0044`** | The two places: boot log of the i29 and Intel's header. Fake firmware: six readings at once, across a crash, with a firmware gone silent; a driver that sends eight fails. Whole simulated system, 20 ms for each request: of eight readings at once four were refused, now none; and while four programs read the temperature, 2.4 GHz did not come back after `wifi down` and `wifi up`, now it does. **Not on the board**: E76 |
| `0046` | One client too many is refused before the firmware hears of it; it was added there, then removed. A client that the firmware refuses is refused too, and its number given back (audit A8). **Applies after `0045`** | Intel's driver reads that status too. Fake firmware with the real `hostapd`: such a client gets status 17. Three drivers broken on purpose fail. **Not on the board**: E77 |
| `0047` | A management frame keeps its buffer until the chip gives it back, by its number. They were taken in turn without a look: after 128 others, the frame that waited for a sleeping client was replaced by another one. When 127 wait, the next one is refused; one that has not come back for ten seconds serves again. New line `mgmt` of `dc_diag`. **Applies after `0046`** | Intel's driver follows them the same way (`tx_bdr`). Fake firmware: a frame that waits while 360 others leave, a chip that keeps all of them, one that never gives any back. The driver before fails, and so do two broken on purpose. **Not on the board**, where nobody knows whether it happens: E77 |
| `0048` | **64 clients for each band** in place of 32 (W8). With fewer nothing changes, neither the work for each frame nor the memory asked for. **Needs `0046`**; [`datapath/0023`](../datapath/README.md) gives all of them the group frames | 127 numbers for each band: read in the firmware 6.1.1.72 and in Intel's driver. Fake firmware: 128 clients, a crash, their return. Whole simulated system with the memory of the i29: 65 on each band, the 65th refused. **Not on the board**: E77 |
| `0049` | **A beacon that changes keeps its old buffer until the chip has left it** (W18). The firmware answers at once, but sends the old beacon until the next one is due, some 100 ms later: the driver freed that buffer at the answer. It now waits for the message `BEACON_TEMPLATE_WAS_SET`, one change at a time for each band; the next one waits, and the newest wins. A firmware that says nothing for a second and two beacons does not block the next. After a crash the newest beacon comes back. **Applies after `0048`** | When the firmware takes a beacon and when it says so: read in 6.1.1.72 and in Intel's driver, which also waits. Fake firmware and simulated chip read the old buffer again at each beacon: 30 changes on three networks, a firmware that says nothing, a crash and a stop while a change waits. Four drivers broken on purpose fail. **Not on the board**, where the harm has not been seen |

Outside the driver: `beacon_prot` must stay off for WPA3, the driver installs no beacon key (`wifi-scripts/i29.uc`, since `d60fe62`).

Patches that need each other (`0019` with `0020`, `0018` with `0026`) cannot be separated by mistake: [`check_pairs.sh`](check_pairs.sh), called by `../port/apply.sh`, stops the build. A patch that renames the mark it looks for must correct it.

## Open defects (state checked 2026-12-24)

- **Broadcast and multicast to Wi-Fi clients: works on the board with `0012`** (image `c234dd0`, 2026-12-22): ARP on both bands, mDNS and IPv6 neighbour discovery through LAN1; the A/B proof with its first version ([§24](../../../docs/HW_FINDINGS_2026-12-20.md#24-directconnect-multicast-to-unicast-fix-0012-ab-proof--protocol-verification-2026-12-21)). To check: SSDP, a printed page, DHCP renewal. A multicast stream above `dc_mcast_rate` (IPTV) depends on the group path (`0010`), which did not deliver ARP on the board; why is not known. Some deeply sleeping IoT/printer devices still drop periodic pings when `dtim_period=3`.
- **Firmware asserts** 244/2/34 (every 208 s with the interferer detection on, none with `interferer_detect=0`), 2302/0/71 (Wi-Fi reload) and 137/5/33 (`wifi down`), recovered by `0009` in about 4 s. One cause, read in the firmware and simulated: the driver never creates the hidden "master VAP". Fix: `0019` **only with `0020`**, on the i29 since 2026-12-22: 12 h 44 without an assert, then 13 h 49 on image 13 ([review](../../../docs/WIFI_VAP_RULES_REVIEW_0019.md)). Left: the 24 h runs. `0015` is withdrawn: never install it.
- **Firmware assert** 170/18/4 (D15), once on image 14, 2026-12-24: corrected by `0036`, not on the board.
- **5 GHz deaf after some reloads** (D11): after a reload crossed by an assert 2302, the band sends beacons but receives nothing until a restart ([§29](../../../docs/HW_FINDINGS_2026-12-20.md)). Not explained.
- The intermittent **`NULL pointer dereference` in `wave600_dma_poll()`** seen in CI: **fixed in code and mock CI by `0011`**, which is on the board; the case itself was not provoked there.
- `iw station dump` RX bytes do not grow (`0009` counts packets, not bytes): corrected by `0027`, in image 13, to check there.

Target: the community `wave600_wifi` driver of the OpenWrt xrx500 / Linux 6.12 port
(`target/linux/lantiq/files/drivers/net/wireless/intel/wave600`, pinned port commit in
`.github/workflows/research-kernel-xrx500.yml`).

The i29 WAV600 (chip `0x0910`, B0, firmware 6.1.1.72) speaks the **iwlwav ugw_8.4.2** interface
(`docs/WAV600_GEN6B_STUDY.md` §6, from the stock `mtlk.ko`). The driver was written for the AX50
(chip `0x0900`). The patch switches on `wdev->gen6b = (chip_id == 0x0910)`, so the AX50 path is unchanged.

## What the patch does

| Area | Change | Source |
|---|---|---|
| Message IDs | AX50 macros stay the logical IDs. On gen6b, requests and confirmations are translated on send and indications on receive (`wave600_gen6b_ids.h`). Messages absent from 8.4.2 return `-EOPNOTSUPP` | table generated by [`gen_msg_ids.py`](gen_msg_ids.py) from `ugw_8.4.2` `mhi_umi.h`. Every bring-up ID matches the stock `mtlk.ko` send sites |
| Payload layouts | `wave600_gen6b.c` (in the patch) rewrites the requests whose 8.4.2 layout differs:<br>• **Status/Reserved added at the end:** STA_ADD, TS_VAP, HW_DEP, MSDU_IN_AMSDU, ADD_VAP, ENABLE_RADIO, TPC_ANT_PARAMS.<br>• **Layout rebuilt:** SET_BSS (beacon/DTIM prefix removed), SET_CHAN 36→216, MBSS_PRE_ACTIVATE 4→16, HDK_CONFIG (packed), TXOP, TPC_CONFIG 30→56, DATA_PATH_INIT 76→88.<br>• **Checked only:** other requests against the expected 8.4.2 sizes, with one warning each | 8.4.2 headers; stock send sizes |
| Beacon interval / DTIM | Sent with `UMI_SET_AP_BEACON_INFO` (`0x047b`) after SET_BSS | 8.4.2 / vendor `core.c` |
| Bring-up | VAP_DB and SET/GET_MIB are no-ops on gen6b. The resulting order is PRE_ACTIVATE → ADD_VAP → ENABLE_RADIO → SET_CHAN → SET_BSS → beacon, i.e. the stock order | `mtlk.ko` disassembly §6.4 |
| CHI vector area | 8.4.2 layout (0x1b8 B): 7-word RD pool, PD pool, no stats-manager/logger-RD extension. Converted into the driver's host copy. Card-config extension ID 9 (5 words) at +0x198 | `ugw_8.4.2` `shram.h`; stock driver |
| Firmware names | `*_gen6b*` images and `ProgModel_gen6b_*` | stock `/lib/firmware` |
| PSD.bin | Row cap 62 → 128 (i29 blocks have 67 rows); single-field cap 31 on gen6b | vendor `mtlk_psdb.c` |
| `HOST_IF_ACC` (0x257000 on B0) | No change needed: the ring counter addresses come from the CHI | — |

Compile check: Linux 6.12.112 MIPS BE, `make M=` with the port headers, no warnings.
**Research CI run 4 (49436213187, 2026-12-15): green.** The patch applies, `wave600_wifi.ko` builds
inside the full OpenWrt image, and the Wi-Fi 6 + PAE gate passes. The i29 initramfs and sysupgrade
images carry the patched driver.

## Not done / to verify on hardware (2026-12-15, before the board)

Answered since: the firmware starts, both radios beacon and carry traffic with these values (2026-12-20); the calibration
file is extracted at boot (`15_extract_wifi_caldata.sh`, fixed for flash boots in PR #62). Still unverified one by one:
the fields below, and the statistics.

1. The values of fields that only exist in 8.4.2 are guesses:
   - card-config `pcie_cfg` (dual-PCI board!), known to differ from Tenda's; the master VAP fields are Tenda's since `0019`;
   - `numOfAllocatedRx/TxHds` and `dataPathPort` in DATA_PATH_INIT;
   - TXOP duration / max stations;
   - TPC limits derived for AX/N/AG.
2. Same-size structures may still differ field by field. Only TS_VAP, STA_ADD (rssi) and SET_ANTENNAS
   were checked against the stock code.
3. The response (CFM) payloads are read with the AX50 sizes. This is fine for prefix-compatible
   layouts; SET_BSS and TXOP confirmations are not parsed.
4. **Calibration file:** the i29 keeps `cal_wlan0.bin` in the `calibration` partition (stock
   `read_img`), as `gzip(tar(wlanconfig.gz))`, itself `gzip(tar(cal_wlan0.bin))`. This driver's parser accepts the factory
   fallback file with the same values as MaxLinear's (`tools/wav600_cal_check`). The extraction at boot works on the board.
5. **Statistics:** `StatisticsDb_t_wave600b` is read since `0029`, in `wave600_gen6b_stats.c`.
6. Firmware logger severity (`0x0620`) and the ProgModel ANT TX/RX messages are translated but unverified.

# Patch 0002: several SSIDs per radio

Applies on 0001. Several SSIDs per radio; before, the driver refused the second one. **At most 7 since `0019`:** the hidden master VAP takes one of the 8. On the real chip a second network was on the air on 5 GHz for a moment on 2026-12-22; no client has joined it yet.

| Subject | Behaviour | Source |
|---|---|---|
| VAP IDs | 0..6 on each radio, 7 for the hidden master VAP (`0019`). VAP 0 is the interface created with the radio and is never deleted | vendor `hw_mmb.c` `hw_radio_limits_db`: 8 VAPs, 127 stations per radio |
| First AP | Pre-activation, ENABLE_RADIO, TPC, SET_CHAN. The next APs send only ADD_VAP, beacon, SET_BSS, WMM | vendor `core.c` `_mtlk_mbss_preactivate_if_needed`; SET_TPC_CONFIG on a beaconing AX50 is said to crash its LM core; the i29's firmware only stores the values (read) |
| Last AP | Switches the radio off | |
| Received frames | Attributed by address **and** by the VAP and station IDs of the PMAC header (byte 4, 5 low bits, and byte 5). No match: dropped | Intel kernel: `struct pmac_rx_hdr` (`datapath_api_gswip30.h`), `update_port_vap()`; vendor `mtlk_mmb_dcdp_rx()` |
| Group keys | Station ID `0x1ff` on gen6b; the VAP is in the request descriptor | vendor `wave_core_get_all_sta_sid()` |
| MBSSID group size | 0 (patch 0001 sent 1) | vendor `core_pdb_def.h` |
| After a firmware crash | The interfaces are bound to the switch again. Without it they received nothing (bug of the original driver) | reproduced in `mock/` |

The isolation between SSIDs is done by Linux (bridges, firewall): MAC learning is off on the right switch, so every
frame that is not an offloaded session goes through the CPU.

Tests: [`mock/`](mock/README.md).

## To check on hardware (several SSIDs: still open on 2026-12-22)

1. The PMAC sub-interface field with two SSIDs. If it is not what the Intel sources say, all frames are dropped as
   soon as a second SSID exists. They are counted: `rx_unknown_sender` in `losses` ([`datapath/0015`](../datapath/README.md)). It fails closed.
2. The AX50 firmware with a second VAP: its pre-activation messages (MIB) are sent for the first VAP only.
3. Beacons, power save and broadcast traffic of each SSID (with one SSID, ARP and mDNS work since `0012`: see the open defects).

## Known limits

- **DirectConnect is required on the i29.** Without the switch driver, the Wi-Fi driver allocates 20,480 receive buffers, about 50 MB of the 128. Patch 0003 removes them when DirectConnect is active; patch 0008 gives the firmware the 2,048 it still needs in that mode (about 3.5 MB).
- 64 stations per radio for all SSIDs together (`WAVE600_MAX_STATIONS`) since `0048`, 32 up to image 14; the vendor driver takes 127. One more is refused, since `0046` without a word to the firmware.
- **Changing the TX power while a station is connected** made the AX50's firmware assert (NexeliaWRT). Since `0009` the driver
  does not send it then, and with `0040` it still does not on an AX50. `i29-thermal` switches transmit antennas off instead, as Tenda's thermal script, through
  `set_antenna` (patch 0006, works on the board). The TX power was raised on the board to 20/23 dBm (France's limits, HW_FINDINGS §22)
  ([study §10](../../../docs/WAV600_GEN6B_STUDY.md#10-what-nexeliawrt-changed-in-the-driver-t42-2026-12-18)).
- **Changing the country while an AP runs:** up to image 14, the limits do not reach the networks on the air. Corrected by `0033`; on an AX50 they come with the next start of a network.
- Channel switch announcement (CSA) is written but not announced to cfg80211, so hostapd cannot use it: after a radar it stops the network and starts it on
  another channel. The original driver has the same gap (`WIPHY_FLAG_HAS_CHANNEL_SWITCH`, `max_num_csa_counters`). Tenda's system and ours for 4.9 (branch `legacy`) have a channel change without disconnection.
  The bench announces it on 2.4 GHz to test the code. Still to write before it can be tried on the i29: the time from the real beacon interval, one message `NORMAL` when no beacon is left to count, the start and the end told to
  hostapd for each network, and no other request to the firmware in between.
- **A new transmit power on a network on the air:** up to image 14, sent as an offset, and only when no client is connected. The next channel message then sends the limits with it too: less power than asked, never more. Corrected by `0040`.

## Channel, country and radar: the vendor's order and ours

T148 (the sheet of T82). Read in Intel's driver, release `ugw_8.4.2` (`core_config.c`, `core.c`, `scan_support.c`), and in the i29's firmware 6.1.1.72.
**None of it has been tried on the i29.** "Now" is with `0032` to `0034`, and `0039` to `0041`.

| Change | Vendor's driver | Ours, before | Now |
|---|---|---|---|
| First network of a band | VAP, radio on, power limits and calibration, `SET_CHAN` `NORMAL`, beacon, `SET_BSS` | The same | The same. Region of the country first |
| Channel or width, networks on the air | Refused during a scan; one in background is paused. Limits, calibration, `SET_CHAN`, thresholds | hostapd stops the networks and starts them again | The same, after the end of the scan |
| Scan, each channel | Limits, calibration, `SET_CHAN` `SCAN`; `bg_scan` when networks are on the air; radars looked for on radar channels only | The same without `bg_scan`, and radars looked for everywhere | As the vendor's, but no radar looked for. Since `0039` it comes back to the networks after each channel, for 200 ms (the vendor: 1 s) |
| End of a scan | `NORMAL` on the channel of the networks | Only if it was complete | Always, given up or not |
| A network comes or goes after a `SCAN` | First `NORMAL`, to close it | Nothing: the firmware stops | `NORMAL` first |
| Country | Region to each radio. A lower power allowed by the kernel: `NORMAL` again on the same channel | Region to 2.4 GHz only; limits that stay unused | As the vendor's |
| Transmit power | Limits, and `NORMAL` again on the same channel | An offset, and only without a client | As the vendor's (`0040`) |
| First radar channel | Before anything else, at each start of the firmware and for each radio: `ENABLE_RADAR_INDICATION`, "report radars" | Nothing: the firmware keeps its radars to itself | The same message, to the radio that needs it, before its first radar channel (`0041`) |
| Radar wait | `SCAN` on the channel, with radars looked for, then the time | The same | The same. The time starts again whenever the radio may have stopped to listen |
| Radar | On the channel of the networks or of the wait: told to the kernel. Elsewhere: ignored | During a wait, only its end was told; during a scan, told for the wrong channel | As the vendor's |

**What the i29's firmware refuses** (upper processor `0x620ac`, lower processor `0xee76c`, state in `0x10cf6b`):

- A `SCAN` leaves its channel process open until a `NORMAL` is confirmed. A VAP added meanwhile: 2072/0/10; removed: 2118/0/10.
- A second channel message before the answer to the first: 825/0/10. One without any VAP: 620/0/10. After a channel switch that stops the traffic, only `NORMAL`, or a `SCAN` without `bg_scan`: 771 and 804.
- A field out of its range: refused, with `result` 1 and `Status` 2, and nothing happens.
- The power messages only store their values, in any state. They count from the next channel message on.
- The region is one byte for each lower processor, 255 at the start, which looks for the same radars as the FCC's.

**When it reports a radar** (lower processor `0x1399c8`; T169): if the last channel message has asked it to look for radars, if it has reported none since, and if `ENABLE_RADAR_INDICATION` (`0x444`) has set the switch. That is one byte for each lower
processor, 0 at the start; neither a channel message nor a report changes it, so once after each start is enough. The report (`0x3318`) comes in the name of the master VAP: right with `0019` and `0020`. When there is much traffic the firmware weighs a detection once more
before it reports it. Some false ones are left: Intel's driver ignores what `hostapd` asks here "until false radar detection is fixed" (`core_config.c`). The weakest radar it looks for has -64 dBm, by the vendor's header; the driver leaves that value alone.
On the whole simulated system `hostapd` left channel 52 in the second of the report and drew channel 116, which asks for a minute of silence too: 62 s without 5 GHz. In Europe it draws among all the channels, as the standard wants.

## OpenWrt and hostapd side

- The OpenWrt scripts detect a FullMAC driver, reuse an interface that is down for the first SSID (`find_reusable_wdev`) and create the
  others. That is why VAP 0 is never deleted.
- hostapd must be recent. Alpine 3.20's hostapd expects a monitor interface with this driver and then never receives authentication
  frames; the commit packaged by the port (`ca266cc24d87`, 2025-08-26) works.
