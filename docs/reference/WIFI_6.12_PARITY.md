# Wi-Fi parity and acceptance plan for Linux 6.12

State checked: 2026-12-24. This page defines what “100% Wi-Fi functionality” means for the i29 Linux 6.12 target and what evidence closes each gap. Hardware results mean the physical Tenda i29 V1.0; simulated firmware and virtual machines are reported separately.

## Scope

The target includes the stock i29 access point functions and the extra Wi-Fi features explicitly planned for 6.12. A feature is complete only when it is present in the release image, works on the i29, survives restart, and has a recorded test result. Code presence or a mock result alone is not hardware acceptance.

**Decided on 2026-12-23:** several networks per radio are not required for the first release. They stay in this plan for the ones after.

WEP and Tenda cloud/AC functions are intentional exclusions. Wireless client/bridge mode appears in Tenda's stock bridge wizard; the maintainer's current AP-only decision makes its inclusion a scope decision. Keep it listed as a gap until it is explicitly accepted as out of scope or verified on 6.12.

## Current evidence

| Area | Evidence today | Limit |
|---|---|---|
| Driver bring-up and both bands | `wave600_wifi` with patches `0001`–`0014`, `0018`–`0020` and `0022`–`0030` (image 14) runs on the i29 with real clients; WPA2 on 2.4 GHz and WPA3-SAE on 5 GHz were exercised. A 7 h 50 min dual-band soak reached 83.2 °C. | That soak was made with patches `0001`–`0009` and recorded `APP_FATAL` recoveries. Clean since: 12 h 44 on `6cdeea5`. A release soak is 24 h, three times. |
| DirectConnect group traffic (`0010`, `0012`) | **Works on the i29** since 2026-12-22 (image `c234dd0`): from LAN1, fresh ARP resolved on both bands and the printer answers over mDNS and TCP. IPv6 neighbor discovery passes too ([HW_FINDINGS §24, §28.1, §30.2](HW_FINDINGS_2026-12-20.md)). `0010` alone was not enough there (§23). | SSDP over Wi-Fi, a printed page, DHCP renewal and a stream above `dc_mcast_rate` are not proven. Why the group path of the firmware does not deliver is not known. |
| DMA NULL guard (`0011`) | 16/16 local fake-firmware scenarios pass; included in the same green mock run #17; on the i29 since 2026-12-21. | No test on the i29 removes or resets a port on purpose. |
| Full 6.12 build | Each trial image comes from one successful run of the Research CI, the last one [51505517930](https://github.com/morgeek/tenda-i29-OpenWRT/actions/runs/51505517930) for `eaf5e5e`. | This proves that build/emulation run, not reproducibility or hardware behavior. |
| Multi-SSID | The driver takes 7 networks per radio since `0019` (the hidden master VAP is the eighth); the mock CI scenario exercises three SSIDs. | The real i29 currently runs one SSID per radio. Driver limit is 32 stations per radio up to image 14, 64 since `0048` (T170, simulated only), versus 127 in the stock driver. |
| WPA3 configuration | WPA3-SAE works with `beacon_prot` off, a setting that is in the image since `d60fe62` and on the router since `c234dd0`. | Association, PMF, rekey and reconnect counts not recorded on that image. |
| Firmware asserts | One cause for 244/2/34, 2302/0/71 and 137/5/33, read in the firmware: the missing hidden master VAP. Fix `0019` **with** `0020`, simulated and [reviewed](../history/WIFI_VAP_RULES_REVIEW_0019.md). | On the i29 since 2026-12-22, interferer detection on: no assert in 12 h 44 on `6cdeea5` (HW_FINDINGS §33.1), nor since. The 24 h runs are left. |
| Roaming and channel control | Patched `usteer` and steering flow work in a VM with simulated radios. | FullMAC 802.11k/v frame delivery is unverified on the i29; 802.11r is not started. CSA is not announced to cfg80211. A country change while an AP is running is corrected in code only (`0033`, T148). |

The evidence matrix and release blockers are maintained in [`STABILITY_STATUS.md`](../history/STABILITY_STATUS.md). Driver details are in [`research/kernel-6.12/wave600-gen6b/README.md`](../../research/kernel-6.12/wave600-gen6b/README.md), and the stock UI comparison is in [`STOCK_UI_PARITY.md`](../history/STOCK_UI_PARITY.md).

## What the access point announces

A beacon says what the access point can do, and a client may then use it. Compared on 2026-12-24 (T166), item by item, with the tables of the i29's own driver and with Intel's public source for this chip (release `ugw_8.4.2`). These two are the same.

| Announcement | Tenda's and Intel's | Ours, up to image 14 | With `0036` to `0038` | Why |
|---|---|---|---|---|
| Takes STBC: the same data sent by two antennas at once (Wi-Fi 4, 5 and 6) | No | **Yes** | No | Intel's driver answers no for the whole family of chips. A client that is far away may send this way, and the chip may not read it |
| Takes the extended range on 106 tones | No, only for a later chip | **Yes** | No | The same risk, for the same clients |
| Takes the shortest Wi-Fi 6 preamble (1x LTF with 0.8 µs) | No | **Yes** | No | Never announced by Intel, for any chip of the family |
| All Ack: takes one short answer for a whole group of frames | No | **Yes** | No | If the chip does not understand it, it sends the frames again. What is public of its registers does not name this answer |
| BSR and BQR: takes two kinds of reports of the clients, what they have to send and which channels are free | No | **Yes** | No | Read in the firmware 6.1.1.72: it counts them and throws them away. What a client has to send, it takes from another field, which they all fill in |
| Takes several kinds of traffic in one frame | No | **8** | No | The firmware stops at such a frame ([D15](WIFI_APP_FATAL_ANALYSIS.md#11-another-assert-170184-t165)) |
| Sends STBC in Wi-Fi 6 | No, only for a later chip | **Yes** | No | Only says what we send. Taken away to say the same |
| **Asks for 16 µs of padding behind each Wi-Fi 6 frame** | **Yes** | No: none | Yes | The time that the chip has to read the end of a frame before its answer, which must leave 16 µs later. In Linux, `mt76` asks for the same, `iwlwifi` for 80 and 160 MHz |

**Not known:** whether a client ever used one of these, and what was lost. With image 14 a phone at -77 dBm on 5 GHz still sent 83.0 Mb/s. The trial [E69](../guides/I29_TRIALS.md#the-next-image) measures it, before and after.

**Announced by Tenda's, not by ours:** beamforming (line S9 of [the plan](../history/PATH_TO_THE_GOAL.md#23-wired-speed-and-hardware-acceleration)), sleep by appointment (TWT), 4x LTF with 0.8 µs, the RU of 242 tones on 2.4 GHz, the sending of STBC in Wi-Fi 4 and 5. A client does without them,
and nothing is lost for that. Each one needs its messages to the firmware, or a test on the i29, first.

## Feature gaps and exit conditions

| Priority | Feature | Current gap | Exit condition |
|---|---|---|---|
| P0 | Unicast, broadcast and multicast data path | Fixed for ARP (both bands) and mDNS by `0012`, on the i29. Open: SSDP, a printed page, DHCP renewal, a stream above the limit. | On the release build, verify ARP, IPv6 neighbor discovery, mDNS/service discovery, printing, and ordinary unicast from wired clients to Wi-Fi clients on both bands. Repeat with multiple VAPs. |
| P0 | Driver and firmware stability | The fix of the asserts (`0019` with `0020`) is on the i29 since 2026-12-22: no assert in 12 h 44 with the interferer detection on (without them: at 315 s, then every 208 s), nor in seven Wi-Fi restarts ([hardware log §30](HW_FINDINGS_2026-12-20.md#30-image-d3a1ee2-pr-93-no-208-s-crash-with-the-detection-on-clean-reloads-right-mqtt-identity-2026-12-22-1332-to-1430-local)). After some reloads 5 GHz no longer received until a restart (D11), not explained, not seen since. | The 24 h runs, then complete recovery and soak tests with client traffic. No recurring reset in the release evidence. |
| P0 | WPA2/WPA3 persistence | The setting is in the image; the tests on that image are not recorded. | Verify the setting in the release image, then test association, PMF, rekey, disconnect/reconnect, and reboot on WPA2 and WPA3 clients. |
| P1 | Multiple SSIDs and isolation | The driver takes 7 networks per radio, but CI exercises three synthetic SSIDs; one SSID per radio is live on the i29. | Test 2, then 7 networks per radio on the real chip. Check unique SSID/VAP mapping, DHCP, per-SSID security, hidden SSID, client isolation, MAC filtering, group traffic, power save, reload, and recovery. |
| P1 | Client capacity | 64 per radio since `0048` (T170, simulated only), 32 up to image 14; stock driver advertises 127. Tenda's own settings stop at 64 on 2.4 GHz and 48 on 5 GHz. | [E77](../guides/I29_TRIALS.md#the-next-image) on the i29. 127 would need more memory in one piece: accept 64 as the target, or say why not. |
| P1 | Country, channel, bandwidth and DFS | Corrected in code and simulated (T148, `0032` to `0034`): country change, scan and channel messages in the firmware's order, radar waits. The firmware is asked to report radars since `0041` (T169); without it, no channel from 52 to 144. Never tried on the i29. CSA support is incomplete. | The trial [E66](../guides/I29_TRIALS.md#the-next-image) first. Then verify supported channels, channel widths including 160 MHz where legal, power limits, DFS/radar handling, and CSA channel changes without client loss. |
| P1 | WMM and radio tuning | The stock UI exposes WMM and radio controls; the `/pro/` matrix mixes older “missing” rows with later code additions. | Reconcile the matrix against current code, then validate WMM/U-APSD, beacon interval, DTIM, RTS, fragmentation, preamble, station timeout and supported RSSI/receiver settings through `/pro/` on 6.12. Confirm persistence and actual radio behavior. |
| P1 | QoS / rate limits | `/pro/` has QoS code and `cake` is in the image: it was set on both bands of the i29 on 2026-12-22, but its limit was never reached. Hardware flow offload stays off; its Wi-Fi flow-setup bug is corrected (`offload/0001`), not tried on the i29. | Test per-client/per-SSID limits with traffic in both directions. Repeat with any hardware forwarding that is turned on: such frames bypass `tc`, so a limited client must stay out of it. |
| P2 | WPA-Enterprise / RADIUS | `/pro/` has a RADIUS configuration path, but no live 6.12 RADIUS test is recorded. | Join WPA-Enterprise clients against a test RADIUS server; verify wrong credentials, reauthentication, rekey and recovery. |
| P2 | Wireless client/bridge mode | Stock has a bridge wizard; the 6.12 station path and concurrent AP/STA operation are not proven. | Decide whether AP-only is an accepted scope exclusion. If required, validate association to an upstream AP, reconnect, routing/bridge behavior and coexistence with local AP VAPs. |
| P2 | 802.11k/v, steering and 802.11r | Steering works in a simulated VM; FullMAC action-frame delivery is unverified on hardware. 802.11r is not started. | Validate neighbor reports, BSS transition and steering between real APs/clients. Treat 802.11r as an additional 6.12 feature and verify FT authentication and fallback separately. |
| P2 | Scan, spectrum and automatic channel choice | Scan exists; spectrum parity is not compared. Automatic night channel choice is not started and depends on CSA. | Verify scan/survey data on both radios, implement channel choice only after CSA/DFS work, and confirm the choice respects legal channels and active clients. |
| P2 | Guest/IoT and Wi-Fi telemetry | QR/schedule/rate-limit guest flow and end-to-end IoT isolation are not verified; the MQTT link works from the i29 (HW_FINDINGS §26, §28.2), and its two defects (D9, D10) are fixed on the router. | Verify guest/IoT VAP isolation against the selected VLAN/bridge policy; test QR/schedule/rate limits and broker traffic from the i29. |

## Validation matrix for the release image

Run all cases on one unchanged CI build installed through the boot guard. Record the image commit and hash, UCI/hostapd configuration, radio/channel/width, client model/count, test duration, logs and packet counters.

1. **Bands and security:** 2.4 GHz, 5 GHz, then both simultaneously; WPA2 and WPA3; association, PMF, rekey, reconnect and restart.
2. **VAPs:** one, two and seven SSIDs per radio; per-SSID DHCP and traffic; isolation, hidden mode and MAC filtering; group traffic on every VAP.
3. **Load:** 1, 15, 32 and the accepted stock-parity station target per radio; record association failures, packet loss, latency, throughput, memory and CPU.
4. **Radio control:** legal country/channel/width selection, 160 MHz where legal, DFS and CSA without disconnect; reject unsupported combinations cleanly.
5. **Management:** set/read back every `/pro/` Wi-Fi control, reboot, and verify persisted settings match actual hostapd/driver behavior.
6. **Soak/recovery:** both bands loaded for the stability roadmap's 24-hour runs, 100 counted recovery/reconnect cycles, no kernel Oops/RCU stall/lockup, and no unexplained recurring firmware assert.
7. **Datapath:** iperf3 TCP/UDP in both directions between wired and wireless clients; test each band and both bands together. Report throughput, retransmits, jitter, loss and CPU. The old router-originated `dd | nc` LAN result is not a Wi-Fi benchmark.

## Order of work

1. Finish the group-frame checks: SSDP, printing, DHCP renewal. (The night with `0019` and `0020` is done.)
2. After the first release: bring multiple VAPs up on the physical chip, validate isolation and group traffic, and resolve the 32-versus-127 station limit.
3. Fix country/channel/CSA/DFS handling before testing automatic channel selection or roaming.
4. Reconcile `/pro/` controls, then validate WMM, tuning, QoS, RADIUS and any required station/bridge mode.
5. Verify k/v steering and r separately, then complete the load, throughput and soak matrix on one release candidate.

Do not mark Wi-Fi parity complete until every required row has hardware evidence or a written, maintainer-approved scope exclusion. A green mock or VM result is useful regression evidence, not a substitute for the i29.
