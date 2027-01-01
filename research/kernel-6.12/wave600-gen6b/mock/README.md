# wave600 driver on a fake firmware

Runs the real driver code without the chip. It shows what the driver asks the firmware and what it does with
the frames. It does **not** show that the real firmware answers the same way.

**What it proves today (CI):** the driver's logic with several SSIDs, WPA2 clients, a firmware crash and recovery, and module removal, under KASAN, lockdep and kmemleak, on a fake firmware. The real i29 has run the same driver (plan A) on both bands with real clients since 2026-12-20, and a phone on a second network since 2026-12-28 ([`docs/STATUS.md`](../../../../docs/STATUS.md#functions)). What it does **not** prove: the real firmware's replies, the DirectConnect broadcast/multicast path (D1 there), the firmware asserts seen on the board (D2), throughput or RF.

**DirectConnect frames:** the fake firmware reads DW0 of a frame sent through DirectConnect as the real one does (iwlwav ugw_8.4.2: group flag bit 13, VAP 12:8, group index or station ID): a group frame without the flag, or a unicast one with it, is a violation. That is how the broadcast blackout of the i29 shows here without patch `0010`. **Fixed CI finding:** the intermittent `NULL pointer dereference` in `wave600_dma_poll()` (D4) came from a diagnostic reading a ring that the fake firmware does not have; patch `0011`.

**DirectConnect receive buffers:** the `prefetch` command gives the driver a DMA1-TX ring whose descriptors are read (OWN cleared) but whose frames are not. A buffer returned to the firmware then is a violation: without patch `0013` the driver returns all 8. The hardware that returns them instead (UMT, DMA transfers) is **not** simulated.

**Signal of a client:** management frames carry a measure as the chip writes it, set by the command `signal <dBm>` (0: none). A client added with a signal of 0 is a violation: the real firmware accepts it, but starts that client at its fastest rate. The scenario makes a client join while a neighbour and another client are heard much louder. Without patch `0022` it fails.

**Switch port after a firmware crash:** `grx500_dcdp_reset_port()` and the channel functions of `grx500/dma.c` are the real ones, on fake registers. The `port` command shows the state of the DMA1-TX channel: off after the crash is a violation. The first version of `0013` left it off, which cut every Wi-Fi client of the i29 on 2026-12-22; an empty stand-in for that function hid it here.

**Reconfiguration during a firmware crash:** `answer_ms` makes the fake firmware slow to answer and `boot_ms` slow to restart, so that a crash can fall in the middle of an `iw` or hostapd command. After a crash it answers nothing until it has restarted, and a request that does not come from the recovery is then a violation. Without patch `0018` the recovery brings back the 5 GHz AP that is being stopped, the stop takes 5 s, and the next start adds the VAP twice and tunes a beaconing radio. The stand-in for `wave600_ipc.c` repeats its slots, abort and refusal; that file itself is compiled by the image build only.

**A recovery that fails:** `fail_boot` makes the next restarts of the firmware fail, `fail_wmm` refuses the next `SET_WMM_PARAMETERS`, and the command `hang` makes the firmware silent without a word: two requests without an answer then start a recovery, as in `wave600_ipc.c`. Without patch `0026`, one restart that fails leaves every network off for good, and a network refused during the recovery is still announced as up.

**Counter of the group frames:** the fake firmware numbers them as the real one does: one counter for each VAP, taken from `SET_KEY` (bytes 2 and 3 become zero) and cleared by `ADD_VAP`. A key that could meet a number it has already used is a violation. The scenario lets hostapd renew the key, stops the firmware, and puts an interface down and up. Without patch `0028` all three fail.

**Load that fails (`0030`):** the lines that `wave600_pci.c` runs when the probe fails are taken from the driver itself. The scenario lets the load fail just after a firmware crash, then while a recovery waits for its next try. Without `0030` the recovery runs on memory that has been freed.

**Queue towards the chip (T147):** the command `queue <n>` lets `n` frames of others wait in the one queue that both bands share. A frame that finds 32 of them is lost without a word, as in the switch, and a copy sent with
`dc_mcast_fair` is refused at 144. With twelve clients and 24 frames that wait, the same four clients lose every group frame while the switch is off, and none does when it is on. With room for eight copies, each client misses two
frames of six, never two in a row, and the driver counts them. The limits are those read in the vendor's source; what the real driver does at 144 is tested in [`../../datapath/test`](../../datapath/README.md#test).

**Statistics (`0029`):** a buffer that is too small, or a second request while the firmware holds one, is a violation, with the line of the real assert; so is a request without a network on the air. The answer is written at the offsets of Intel's structure, listed once more in the mock, and everything else is filled with `0xa5`. The scenario reads them by default (nobody asks), with clients, during a scan, with eight programs at once while the band goes down and up, during a crash, and after a request that the firmware never answers (`lose_stats`).

**Channel messages, country and radar (`0032` to `0034`):** the fake firmware follows the channel process of each radio, with the numbers of the asserts of the real one ([rules](../README.md#channel-country-and-radar-the-vendors-order-and-ours)).
A VAP that comes or goes while the process is open or at work, a second message before the answer to the first, a message without a VAP, without power limits or without the calibration of its channel is a violation; so are a
scan that does not say that networks are on the air, a detection of radars that is missing, or asked for a scan, and radars looked for with the patterns of another region than that of the channel message. The scenario uses its own
regulatory database: a radar wait of 3 s, 9 s on channels 136 to 144 in Europe, and 4 dBm on 2.4 GHz in the US. Its settings: `refuse_chan`, `lose_chan` and `lose_power` (the n-th message is refused, or never answered), `late_radar` (a radar just before the
answer), and the command `radar <radio>`. A channel switch is announced on 2.4 GHz only: on 5 GHz, as on the real driver, a radar makes hostapd stop the network and start it elsewhere.

**Wi-Fi 6 (`0036`):** the fake firmware keeps, for each network, how many kinds of traffic (TIDs) the beacon of `hostapd` lets a client mix in one frame. The command `mix <radio> <sid>` makes that client send as many: with more than one, the firmware stops with the
assert of the real one, 170/18/4. The scenario starts one `hostapd` for both bands in Wi-Fi 6, which no other part does, and one phone goes from 5 to 2.4 GHz. Without `0036` the beacons say 8 and the firmware stops on each band.

**What is announced (`0037`, `0038`):** the fake firmware holds the abilities (HT, VHT and HE) that Intel's driver announces for this chip. One bit more, in what the driver tells cfg80211 or in a beacon, is a violation. The line `CAPS` of the log shows those of
each beacon when they change, and the scenario works out, as a client does, how much padding it has to put behind each Wi-Fi 6 frame: 16 µs, whatever its streams, width and modulation.

**A scan and a new power (`0039`, `0040`):** a radio whose networks are on the air and that goes from one channel of a scan to the next without a stay with them is a violation. The line `AWAY` says how long it had stayed when it leaves. A beacon that arrives during a
stay must end up on the channel of the networks, and the log of the kernel must be as long after the scan as before. A new transmit power, with a client connected, must give one message on the same channel with the new limits, and none if nothing changes.

**Reports of radars (`0041`):** as the real one, the fake firmware of the i29 starts by keeping its radars to itself. A channel message that looks for radars before `ENABLE_RADAR_INDICATION` is a violation, and the command `radar` then changes nothing (`RADAR 1 heard, and not reported`). `refuse_reports`
makes it refuse that request: the radar channel must not start. After a crash it has to be asked again, or `hostapd` no longer hears of a radar.

**Protection and fast drop (`0042`, `0043`):** the fake firmware notes both (`PROTECTION`, `FAST_DROP`). A protection above 4, which the real one does not know, is a violation. It sends nothing by radio: what they bring can only be measured on the i29.

**A client that says nothing (`0044`):** as the chip, the fake firmware notes each client that it hears, also when the frame carries nothing (the command `empty <radio> <sid>`), and the driver only sees the others. `POLL_CLIENT` reads that note and clears it; asked about a client that does not exist, it is a violation. `hostapd` runs with a limit of 12 s: the client that sleeps must stay, the one that is gone must be sent away. `lose_poll` keeps the next questions without an answer (`0056`): with two clients asleep, one question, and no restart of the firmware.

**Two requests at a time (`0045`):** the fake firmware takes two, as that of the i29. A third one before an answer is a violation. The scenario reads the temperature six times at once while the firmware takes 0.3 s for each answer, then does it again across a crash, and with a firmware that has gone silent.

**The signal of a client (`0053`, `0054`):** the command `level <sid> <a> <b> <c> <d>` says what the four antennas measure from now on in the frames of a client. The fake firmware notes it at each frame, with the time, and gives it in its statistics. The note stays when the number goes to another client: whether the real firmware clears it is not known, so the driver must not count on it.

**64 clients on each band (`0046`, `0048`):** the fake firmware has 127 numbers for each band, 0 to 126 and 128 to 254 as the real one, and counts those that it has given (`sids0`, `sids1`). A number taken back before its client, or a message about a client that it does not know, is a
violation. `refuse_sta` makes it refuse the next `STA_ADD`. 128 clients come at once, one more on each band is told that there is no room, the firmware stops with all of them, they come back, and half of them leave and return three times.

**127 clients on each band (`0072`):** the same with `max_clients` at 127: each client has its number, one more on each band is told that there is no room, a group frame reaches those that had none first when the queue is too short for all, the firmware stops with all of them and they come back. Then 64 again while they are there, until there is room; a value under 1 or over 127.

**Management frames that wait (`0047`):** the fake chip gives a frame back with its number and checks that it is still what it was when it came. The setting `hold` makes it keep those for a client that it knows (1, as for one that sleeps) or all of them (2), or never
give any back (3).

**A beacon that changes (`0049`):** the fake firmware sends each beacon from the driver's buffer every 100 ms, as the chip. A new one is taken at the next beacon, and only then does it say `BEACON_TEMPLATE_WAS_SET`. It is a violation if the buffer on the air changes, or if a second change of the same band comes before that message, or before a second without it. `mute_beacon` makes it say nothing so many times.
The scenario changes the beacons of three networks 30 times through `hostapd`, each with a mark, and looks for the last mark of each on the air. With `0055`: a network that goes while another waits for it, a newer beacon after that, and a crash at the request of a change that had waited.

**A start cut by a crash (`0050`):** the setting `crash_at` stops the firmware at the n-th request of the driver. The scenario starts a network again and again, one request further each time: it must be on the air after each restart. Then the same with the real `hostapd`, WPA2 and a client.

**A client that leaves while a frame is sent to it (`0051`):** the command `hold <radio> <station> <ms>` does what the data path does: it finds a client, and goes on using its entry for so long. If the entry changes meanwhile, it is a violation. The client leaves and another one comes during that time.

**The frames of the switch that the chip has (`datapath/0025`):** the mock has the 9215 ordinary frames of the switch in a list, the ring of 32 places between the switch and the chip with its two counters, and the descriptors of the chip in its memory, linked as the firmware of the i29 links them. `load <n>` lets `n` frames wait for the clients, `sent <n>` lets the chip give some back, `others <n>` gives some to the rest of the machine, which goes on taking and giving while the driver reads the list. When the firmware stops, its last words go through the lines of `wave600_ipc.c` itself. A frame that comes back twice, or from somebody who does not have it, is a violation. `pd_late` and `arrivals` move frames while the chip stops, `pd_bad` puts nonsense in its memory: then none may come back. The upper processor looks at its control word every 20 ms, as the real one does each time it wakes up, and stops if the driver has asked for it (`stops`); after `hang` it does not. Twelve drivers broken on purpose make this part fail.

**Frames that have left and that the switch does not have yet (`datapath/0030`):** with `pd_early`, the chip frees the descriptor first and gives the frame back a moment later, and never if it stops in between. Whether the real one does so is not known: it explains the two losses of the i29, whose message comes out with the same numbers. `pd_after` lets them come after the stop all the same, `found` puts back what earlier tests have lost. A frame given back twice, or one that somebody else has, is a violation: the driver before `0030` does the second when the frames that left have been lent again.

**Answers that come late (`0067`):** Elsewhere the simulated chip answers in place of the message queue of the driver; `real_ipc.c` puts the real one, `wave600_ipc.c` as it is, beside it. The command `late` lets one request go past its time limit, then answers it while the next one waits: the second caller must get its own answer, and nothing may be written where the first one kept its own. Two slots, free or taken: the driver before fails both.

**The counters of the rings:** the chip takes what the driver acknowledges (`out_cntr`) from what waits (`out_status`) at once. So does the mock, through `mock_map.h`. Until 2027-01-01 the number stayed for 20 ms: a second NAPI run meanwhile, as at the end of a restart, counted the same frame twice, and every later frame came almost a whole ring late. A frame of a client that comes while the firmware is held in reset, or before the driver reads its rings, is lost, as in the air. So is one that waits in a ring when the firmware stops: the restart empties the rings, and a frame whose firmware has been restarted meanwhile is no longer asked for.

**Receive buffers that cannot be mapped (`0065`):** `mock_map.h` stands between the driver and `dma_map_single()`. `fail_map` refuses the n-th mapping while the ring is filled: each buffer must be given back once, and the clean-up must not go through a table that is gone. The driver before stops on both, with KASAN.

**Limits and settings that last (`0064`, `0066`, `0068`, `0069`):** short login frames, marked by the firmware or not; seven networks for each radio, as `iw phy` says, and an eighth refused; the RTS threshold given to a network that starts later, after a crash, and set while the band is off; a parameter of the scan that takes 0 or 1.

**The modes of a network (`0071`):** the fake firmware keeps the flags and the rates of each `SET_BSS`. The scenario starts the two bands with six pairs of modes, from 802.11b alone to Wi-Fi 6, reads what the beacons announce on the air, and compares. It does it again after a crash, and lets a client without WMM come. The driver before fails 104 checks.

**U-APSD (`0074`):** the module is loaded three times, without the parameter, with it and a setting that refuses, with both. The fake firmware logs what the beacon announces and what it is told of each client; a client named without the announcement is a violation.

**A change of channel that the clients follow (`0075`):** three networks on 2.4 GHz and one on 5 GHz, each with its client. hostapd announces the switch; the fake firmware puts ten beacons of warning on the air of each network, moves, and answers. Each client must still receive and send on the new channel, with its keys, without a new association. Then a firmware that refuses (`refuse_csa`), a request refused once, a crash during the countdown, and a radar, where nothing but the warning may go out.

**The address of a client first (`0076`):** the section of the 64 clients runs with `address_first=1`, the one of the 127 without.

**Beam forming (`0077`):** the chip writes the mode of each band, and the limits for a beam when they are not the ordinary ones. It refuses that one antenna be left on a band that forms beams.

**A network that joins another access point (`0078`):** `client.py`, with the mode `1:1:client` or `1:0:client`. The client is the real `wpa_supplicant`. The access point of the neighbour is a class of the test, written from the standards and not from the driver: beacons, authentication (open and SAE), association, the login of WPA2 and WPA3, protected
management frames, a change of channel. The fake firmware takes one station in such a network, the access point, and refuses what makes no sense there: a beacon, a frame to a group (the access point sends it to the others), a frame before the login, the frame of another host with three addresses, a pairwise key while the last login frame has not left. Joined, each request cut by a crash one after the other, lost, sent away, moved to another channel, beside networks of ours, with four addresses, with a wrong password, a radar. What it cannot say: whether the real firmware hands over the beacons outside a scan, and under which number group frames come.

**The end of the driver (`0070`):** the module of the test is removed by the lines of `wave600_pci_remove()` themselves, which `run.sh` takes from the driver; until 2026-12-31 the test had its own copy of their order. `mock_map.h` also stands before `dma_free_coherent()`: the memory of a ring that goes back while there is still a radio is a violation. The driver before fails each time, where KASAN needed a scan at the wrong moment. Since `0073` it is one too while the firmware runs: it must be held in reset first, also when a start fails.

**Many crashes in a row:** with a third number, `1:1:100` for instance, `run.sh` plays `restarts.py` in place of `scenario.py`: a hundred crashes, 16 clients that come back each time, and a frame each way. The memory of the kernel, the DMA mappings and the free frames of the switch (2000 in the chip at each crash, and up to three that have left without being back) must be at the end what they were after the first five, and the
kernel (`CONFIG_DMA_API_DEBUG`) checks that each buffer is given to the chip once and taken back once, with the same size and direction. A hundred of them on 2026-12-25, with the DMA streams on: seven minutes, 26 mappings after the first five and after the last, and no more memory in the kernel. KASAN keeps up to 30 MB of what is freed, for a while: the test makes it let go before each count.

- `wave600_mock.c`: a WAV600 in memory. The cfg80211, station, VAP, message, DMA and recovery files of the
  driver are compiled unchanged, with the interface-lookup and port-reset functions of `grx500-datapath.c`
  and the channel functions of `grx500/dma.c`. The fake
  firmware keeps track of VAPs and stations and counts every request the vendor driver would not send.
- `scenario.py`: three SSIDs with the hostapd version of the OpenWrt port, WPA2 clients, traffic, forged
  addresses, a client that changes SSID, a firmware crash, removal of one SSID, module removal. It waits for what it
  expects, not for a fixed time: a busy computer makes it slower, not wrong. A command that never ends is reported, with
  the place where each task waits.
- `restarts.py`: many crashes in a row (above), with the helpers of `scenario.py`.
- `client.py`: a network that joins another access point (above), the same way.
- `kernel.config`: a Linux 6.12 test kernel with KASAN, lockdep, kmemleak, the check of the DMA mappings and the kernel's own warnings (`CONFIG_BUG`).

```sh
docker build -t wave600-mock research/kernel-6.12/wave600-gen6b/mock
# PORT = the OpenWrt port with the patches 00*.patch of wave600-gen6b/, then of offload/ and datapath/ (0020 there holds dc_mcast_fair)
F=/port/target/linux/lantiq/files
docker run --rm -v "$PORT:/port:ro" -v "$PWD:/i29:ro" wave600-mock \
  sh /i29/research/kernel-6.12/wave600-gen6b/mock/run.sh $F/drivers/net/wireless/intel/wave600 \
  $F/drivers/net/ethernet/grx500-datapath.c $F/include/linux/grx500-dcdp.h
```

Four runs of five to ten minutes on a PC: i29 and AX50 firmware interfaces, each through the switch and through the
host rings. Pass `1:1` (gen6b:switch) at the end for one only.

## KASAN, and a rare crash not explained (2026-12-22)

- **Until 2026-12-22 the test kernel had no KASAN**, although `kernel.config` asked for it: `tinyconfig` selects `SLUB_TINY`, which
  excludes KASAN. "No kernel complaint" in the earlier runs covers lockdep, list debugging and sleeping in atomic context only.
  `run.sh` now stops if KASAN is missing.
- **`WARN_ON` was silent until 2026-12-22:** `tinyconfig` also leaves `CONFIG_BUG` out. `kernel.config` puts it back and `run.sh` stops without it.
  The kernel then gave one warning, corrected by `0024` ([audit](../../../../docs/history/AUDIT_RESULT_2026-12.md), A7).
- **Crash:** runs [50628260012](https://github.com/morgeek/tenda-i29-OpenWRT/actions/runs/50628260012) (2026-12-20, before patches `0008` to `0014`) and
  [50911626282](https://github.com/morgeek/tenda-i29-OpenWRT/actions/runs/50911626282) stopped with "Segmentation fault". Repeated without KASAN:
  12 of 12 passed ([50913603462](https://github.com/morgeek/tenda-i29-OpenWRT/actions/runs/50913603462)), then 34 of 36
  ([50917748455](https://github.com/morgeek/tenda-i29-OpenWRT/actions/runs/50917748455)). Both failures there have an oops
  in hostapd, in two unrelated places of the kernel, each on a damaged pointer: `remove_wait_queue()` (`gen6b=1 dc=1`; the upper 32 bits had become
  `0x0000003f`) and `kernfs_find_ns()` while the Guest interface is removed (`gen6b=1 dc=0`). Something writes in memory that is not its own.
- **With KASAN:** 12 of 12 passed, no report ([50930712568](https://github.com/morgeek/tenda-i29-OpenWRT/actions/runs/50930712568), `gen6b=1`, with and without
  the switch). This does not clear the driver: the crash is rare, and KASAN does not see writes by `__raw_writel()`. The cause may be the driver, the fake
  firmware or the emulator. Next time it happens, `run.sh` prints the end of `dmesg`.

## A scan that never ended (2026-12-22)

Run [51183872611](https://github.com/morgeek/tenda-i29-OpenWRT/actions/runs/51183872611) stopped after 15 minutes (`gen6b=0 dc=1`), at the first `iw dev probe scan`; the
three other modes passed, and all four did when the same commit ran again
([51189347253](https://github.com/morgeek/tenda-i29-OpenWRT/actions/runs/51189347253)). The cause is `iw`, not the driver: `iw ... scan` starts the scan, and only then listens for its end,
a fault that its own source describes. This scan takes 0.1 s, so a busy computer misses the end and `iw` waits for ever. Repeated on a PC with the
same kernel and driver: no hang in 12 scans when idle, 17 or more in 20 when the test system was busy, and each time another listener had received "scan finished".
The scenario now listens first (12 of 12 on the same busy system).
