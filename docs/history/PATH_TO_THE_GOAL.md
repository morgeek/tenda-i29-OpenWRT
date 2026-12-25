# The way to the goal

> **Archived on 2026-12-25.** Nothing here is a task or a state. **This is no longer the list of open work: that is [`PLAN.md`](../PLAN.md).** Kept because it says what each line went through until 2026-12-25; the numbers are the same.

State: 2026-12-24. The goal: one flashable image that replaces the whole system of the i29 with Linux 6.12 and keeps
everything the 4.9 stack does, several Wi-Fi networks and hardware acceleration included (these two may come after the first release: maintainer, 2026-12-23), accepted by the release gate of
[`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md) (Linux 4.9 is legacy since 2026-12-21). This page is
**the plan and the only list of open work**: what is left, following that roadmap's priorities (Wi-Fi, Ethernet, recovery, tests, release).
Results, criterion by criterion: [`STABILITY_STATUS.md`](STABILITY_STATUS.md). The state of each part is in [`ROADMAP.md`](ROADMAP.md), the facts seen on the board in
[`HW_FINDINGS_2026-12-20.md`](../reference/HW_FINDINGS_2026-12-20.md).

**Where we are:** the i29 runs Linux 6.12.112 / OpenWrt 25.12.6, installed in its flash behind the boot guard since
2026-12-20, with Wi-Fi 6 on both bands, the serial console on `J1`, and a rescue system that has already repaired it once.
Since 2026-12-22 it runs an unchanged CI image (now `eaf5e5e`, PR 116, trial 14), in which broadcast and multicast reach Wi-Fi clients, `reboot` works after a
firmware recovery, and the network load is spread over the cores. The main defect, the Wi-Fi firmware assert (D2), has not come back since
its fix is installed: 12 h 44 on image 12, 13 h 49 on image 13, with the interferer detection on. **The open fault is D14:** on 2026-12-23 at 23:55
the network stopped, Linux still running, after 11 h 24 with the fast path (`short_path` 3) switched on; only a restart brought it back
([why](../reference/NETWORK_STOP_2026-12-23.md)). The fast path is off since, and `main` waits. The Wi-Fi parity scope and acceptance matrix are in
[`WIFI_6.12_PARITY.md`](WIFI_6.12_PARITY.md). What is left is to make it better than Tenda's system (the maintainer's aim, 2026-12-24;
[what Tenda still does better](../PLAN.md#the-goal)), then to make it something others can install.

## 1. Done

| # | Step | When, where proven |
|---|---|---|
| 1 | Full backup, second copy | 2026-12-20, local + NAS ([FIRST_FLASH](../guides/FIRST_FLASH_6.12.md) row 1) |
| 2 | Serial console, both ways | 2026-12-20 ([HW_FINDINGS §15](../reference/HW_FINDINGS_2026-12-20.md#15-verified-uart-j1-pinout--b1-u-boot-register-diff)) |
| 3 | U-Boot's LAN1 recovery: handshake and full `rehearse` (`write` never run on the board) | 2026-12-18 ([results](BENCH_RESULTS_2026-12-18.md)) |
| 4 | Linux 6.12 from RAM, both sockets, flash read | 2026-12-20 (HW_FINDINGS §16-18) |
| 5 | Rescue system from RAM, SSH at `192.168.2.1`; way back `run update_kernel`; watchdog reset | 2026-12-20 (FIRST_FLASH rows 5, 9, 10) |
| 6 | First installation behind the boot guard, then the guard's fallback to the rescue system and `i29-flash` for real | 2026-12-20: 9/13 conditions at installation, now 11/13 ([FIRST_FLASH](../guides/FIRST_FLASH_6.12.md)) |
| 7 | Wi-Fi on both bands with real clients (plan A, patches `0001`-`0009`), a 7 h 50 night at 83 °C | 2026-12-20/21 (HW_FINDINGS §20-22) |
| 8 | CI images installed unchanged, with `sysupgrade` through the guard (`349a500`, `c234dd0`, `d3a1ee2`, `6cdeea5`, `5c81b79`, then `eaf5e5e`): group frames to Wi-Fi clients (`0012`), `reboot` after a recovery, load spread over the cores, no firmware assert so far (`0019` + `0020`) | 2026-12-22 to 24 (HW_FINDINGS §27-33, §40) |

The maintainer discontinued all Linux 4.9 stack work on 2026-12-21. T15 and the remaining PR #2 hardware checks are closed without validation; the 4.9 code remains a feature reference for the 6.12 parity goal.

## 2. Everything that is left

**This is the only list of open work** (asked by the maintainer, 2026-12-22, evening). The other pages give the state, the reasons and the results, and point here.
Close a line here with a link to its proof; do not start a second list elsewhere.

- **Prio**: P0 blocks everything else; P1 is needed by the release gate; P2 is parity or comfort; P3 is later or optional.
- **Proof today**: *none*, *read* (in code or in the firmware), *simulated*, *CI*, *i29* (seen on the router). Only *i29* closes a line about the router.
- **How to try it on the i29:** [`I29_TRIALS.md`](../guides/I29_TRIALS.md) has the commands and what must be seen, for each thing that has never run there; [`FICHE_ESSAIS_I29.md`](../guides/FICHE_ESSAIS_I29.md), in French, the ones that need a phone.
- **Who**: *maintainer*; *hardware agent* (author of T71, T80, T83, T95-T105); *agents* (the others). *Router* means that the maintainer agrees first, and is present if the network is cut.

Nothing that restarts, reloads or cuts the Wi-Fi during a stability night. A new image starts the night again.

### 2.1 Now

| ID | Prio | What | Proof today | Who |
|---|---|---|---|---|
| N1 | P0 | **The image on the i29:** trial 14, `eaf5e5e` (PR 116), since 2026-12-24, 07:49. First hour clean, wired 400 Mb/s both ways, one Wi-Fi firmware crash after 6 h 44 (D15) ([hardware log §40](../reference/HW_FINDINGS_2026-12-20.md)). The way back is image 13, whose network stopped on its first evening, after 11 h 24 at `short_path` 3 (D14, S4). Left: 24 h at level 0, a whole night among them. `main` holds image 12, `6cdeea5`, and takes this one only once D14 is explained | i29 | Maintainer, router |
| N1b | P0 | **First night without assert: done**, interferer detection on, image `6cdeea5` (D2): 12 h 44 in all, no kernel warning ([hardware log §32, §33.1](../reference/HW_FINDINGS_2026-12-20.md)). Image 13 ran 13 h 49 without an assert either; its network had stopped after 13 h 25 (D14). Left: 24 h with image 14 at `short_path` 0, under way until 2026-12-25, 07:50, then the long run, 24 h per band and both at once, three times on one image (R5 in [STABILITY_STATUS](STABILITY_STATUS.md)) | i29, 2026-12-23 | Router (wait) |
| N2 | P0 | Security fixes of OpenWrt 25.12.7. `uhttpd` is on the i29 and on `main`; the 16 other packages (T103) are in `dev` since 2026-12-23. They are on the i29 since image 13. Left: `main`, once D14 is explained | i29 for `uhttpd`; the others started on the i29, built and started on a virtual machine ([audit](AUDIT_RESULT_2026-12.md#checks)) | Maintainer (`main`) |
| N3 | P0 | **Everything that waited is now together in `dev`** (T124, 2026-12-23): T83, T87 with T112 (`0018`, `0026`), T101 (holds T71 and T95-T100, every switch off by default), T103, T104 (`0023`, `0024`), T105, T107, T109 (`0025`), T110, T111, T113, T114, T115, T122, T123 (`0027`), T69 (`/pro/`), T116. All of it is on the i29 since image 13 (2026-12-23), with the switches of T101 off. Left: the lines below one by one. `main` takes it once D14 is explained | i29: first checks (§33) | Agents, router |
| N4 | P1 | **D12, the drops of `lan0`: cause found outside the i29, the switch it is cabled to** (2026-12-23, [page](LAN0_LINK_DROPS.md)). Another machine cabled to the same PoE switch loses its link in the same seconds as the i29, for the 19 drops compared on 22 and 23 December, and comes back after about 10 s too. It goes on: nine more drops until 2026-12-24, 10:50 (§40, §41). Its log shows such drops since 2026-11-11 at least, before Linux 6.12 was on the i29. Nothing left to look for in our drivers. Left: the power supply and the temperature of the switch, then 24 h without a drop | Logs of two machines | Maintainer (switch) |
| N6 | P1 | **Seven security points of our own code: corrected** (T126), on the i29 since image 13. Failed logins are limited by the web server ([how](../../research/kernel-6.12/uhttpd/README.md)). `/pro/` opens over HTTPS, and a certificate that cannot be used no longer closes the page. A damaged 2FA key no longer switches 2FA off. After a factory reset and the start that follows, nothing of the settings can be read in the flash (`i29-factory-reset`). The counter of the Wi-Fi group key never starts again (`0028`). `i29-mqttd` answers under its own topics only, and announces itself once a minute at most. Seen on the i29: `http://` leads to `https://`, a sign-out closes the session (hardware log §33.3). **Left:** six wrong passwords from a phone: it has to wait, the Mac does not; one day with `0028`, clients of both bands still there; the factory reset last, and only with an image that holds the Wi-Fi files (C1) | PC: real `uhttpd`, `rpcd`, `procd`, broker; fake firmware | Router |

**Kept for later by the maintainer (2026-12-23).** Four subjects that need no router to begin with, in this order. 1 to 3 are written or begun, 4 is T148:

| Order | Lines | What it gives | Where to begin |
|---|---|---|---|
| 1 | W3 | Why 2.4 GHz stops at 31-62 Mb/s down next to the i29 | Read the firmware's statistics on the i29: patch [`0029`](../../research/kernel-6.12/wave600-gen6b/README.md) (the former draft `0021`) is in image 14, never read yet ([how to read them](../reference/WIFI_LOCAL_DOWNLOAD_6.12.md#the-statistics-of-the-firmware)). The client's signal (`0022`, T137) is there too, but does not explain this case. **Best lead (T167, not proven):** Tenda protects all its data by RTS/CTS, our driver none: E43, then E74 |
| 2 | W6, U6 | Guests of one band no longer see those of the other. An image that would leave the i29 without Wi-Fi is refused | **Written** (T138), in image 14. Left: two phones, one on each guest network |
| 3 | W8, A9 | 64 clients per band in place of 32 (Tenda: 127) | **Written** (T147, T170), simulated only, for the image after image 15. Left: [E77](../guides/I29_TRIALS.md#with-image-15-or-16) |
| 4 | W7 | Country and channel changes that cannot stop the Wi-Fi firmware, then channels 52-140 | The [sheet of T82](HANDOFF_2026-12-22.md#t82-country-channel-and-radar-changes): **written** (T148, patches `0032` to `0034`), simulated only. Left: the trial [E66](../guides/I29_TRIALS.md#with-image-15-or-16), then `/pro/` opens the country; the radar channels need T169 (`0041`) and the maintainer's word |

### 2.2 Wi-Fi reliability

| ID | Prio | What | Proof today | Who |
|---|---|---|---|---|
| W1 | P0 | **D11**: 5 GHz deaf after a crash during a reload. Try `0018` (PR 83): `recovery_trigger` during a reload, without then with the patch. Both `0018` and `0026` are on the i29 since image 13: never one without the other, since with `0018` alone a recovery that fails once is never tried again (audit A2, A4, A21) | Simulated | Router |
| W2 | P0 | **D7**: Wi-Fi data path stuck until a reset, seen once. Ping clients before and after each driver change; capture the counters if it returns | i29: seen, cause unknown | Agents, router |
| W3 | P1 | **D13**: 2.4 GHz slow (31-62 Mb/s down next to the i29, 72-105 up). First the firmware's statistics, real rate and retries (`0029`, T132: in image 14, off by default, never read, [how to read them](../reference/WIFI_LOCAL_DOWNLOAD_6.12.md#the-statistics-of-the-firmware)). The client's signal at association, sent as 0 until now, is corrected by [`0022`](../../research/kernel-6.12/wave600-gen6b/README.md) (T137, in image 14): it chooses the first rate only, which matters for a client far away and hardly at -40 dBm, so the cause of D13 is still to find. **Best lead since T167, not proven:** Tenda protects all its data by RTS/CTS and no longer lowers the rate at once when some frames are lost; our driver does the opposite on both. Two switches, off, for the next image (`0042`, `0043`): [the page](../reference/TENDA_WIFI_COMMANDS.md), trial E74. Air time shared and several devices at once are no lead: Tenda never had them on. The bytes received from each client are counted by `0027`, since image 13; the value is still to be compared on the i29 ([E43](../guides/I29_TRIALS.md#on-any-image-not-during-a-watch)) | Read; cause not proven. `0022` and `0029` on the i29, their effect not looked at | Agents, router |
| W4 | — | **Done:** the radios give their temperature (`0025`, T109), 57 °C at rest and 59 to 60 °C in use, so `i29-thermal` protects them too. It goes on when the Wi-Fi driver does not answer (T114). Both are on the i29 since image 13 | i29 (hardware log §33.3, §36) | — |
| W5 | P1 | Several networks per radio (main + guest, then up to 7, the hidden one of `0019` takes the eighth place) on the real chip: DHCP, isolation, group frames, reload, recovery | i29: a second network on 5 GHz was on the air for a moment on 2026-12-22 (PR 74), no device joined it; 3 networks simulated | Router |
| W6 | P1 | Guest and IoT isolation: not isolated without a VLAN, nor from one band to the other. **Between the bands, one option is enough:** `bridge_isolate '1'` next to `isolate '1'` on both guest networks ([how it was tried](../reference/PRO_UI_AUDIT_6.12.md#answers-found-since-2026-12-23)). `/pro/` writes it since image 14, and the upgrade to that image added it to the guest networks that were already isolated (T138, [`guests612_it.sh`](../../tests/integration/guests612_it.sh)). Left: two phones; and the VLAN, to hide the home network | `/pro/`, OpenWrt's `netifd` and a Linux bridge, in a container | Router |
| W7 | P1 | Country, channel and radar changes (T82/T60). **Written** (T148, [`0032` to `0034`](../../research/kernel-6.12/wave600-gen6b/README.md#channel-country-and-radar-the-vendors-order-and-ours)): a network that comes or goes during a scan no longer stops the firmware, a new country reaches the networks on the air, radar waits and radars go as hostapd expects. **Channels 52 to 144 stay closed on every image without [`0041`](../../research/kernel-6.12/wave600-gen6b/README.md) (T169):** our driver never asked the firmware to report radars, and none would have been heard. Left: the trial E66 on the i29. If parts 1 and 2 pass, take the cap `country` out of the plugin (`/pro/` refuses since image 14, T149). The cap `radar` and `O.radio_refused` go with part 3 and the maintainer's word: no trial at home shows that a real radar is heard. Then a change of channel that disconnects nobody (CSA), and 160 MHz | Fake firmware and simulated chip; rules read in the firmware | Router, maintainer, then agents |
| W8 | P1 | More than 32 clients per band (Tenda: 127). **64 are written** (T170, [`0046` to `0048`](../../research/kernel-6.12/wave600-gen6b/README.md), [`datapath/0023`](../../research/kernel-6.12/datapath/README.md), [what was done](../reference/HARDWARE_READINGS_2026-12-22.md#more-than-32-clients)): 65 on each band of the simulated chip with the memory of the i29, the last one refused, the others back after each stop of the Wi-Fi; after a crash too, on the fake firmware. Nothing changes with fewer than 32. On the way: a management frame that waited for a sleeping device could be replaced by another one (`0047`). A limit saved in `/pro/` stays as it is. Left: E77, which looks for harm: the house has about 18 devices, so the 33rd can only be simulated | Simulated | Router |
| W9 | P1 | End of D1: SSDP, a printed page, DHCP renewal, a numbered UDP stream through `0013`, the group limit | i29 for ARP and mDNS | Router |
| W10 | P1 | WPA2/WPA3: counts of association, PMF, rekey and reconnection on the installed image (R6) | i29, not counted | Router |
| W11 | P2 | WMM, U-APSD, radio tuning, limits per client or network, RADIUS (T61) | CI | Agents, router |
| W12 | P2 | Decide: is client/bridge mode out of scope? | — | Maintainer |
| W13 | P0 | **D15**, a Wi-Fi firmware assert (170 / 18 / 4), once on image 14 ([hardware log §42](../reference/HW_FINDINGS_2026-12-20.md)). **Condition found and corrected** (T165, [`0036`](../../research/kernel-6.12/wave600-gen6b/README.md), [analysis](../reference/WIFI_APP_FATAL_ANALYSIS.md#11-another-assert-170184-t165)): our driver invited the Wi-Fi 6 clients to mix several kinds of traffic in one frame, and the firmware stops at such a frame. Left: E67 with the image that holds it, then 24 h without this assert | Simulated | Router |
| W14 | P2 | **A scan that comes back, a power that counts.** Corrected in code (T168, [`0039`, `0040`](../../research/kernel-6.12/wave600-gen6b/README.md)). A scan no longer keeps the radio away from its networks for 1.3 s on 2.4 GHz and 4.1 s on 5 GHz: it comes back after each channel, 0.2 s at most, as Tenda's driver. A new transmit power counts at once, also with clients, where `/pro/` showed it and nothing had changed. Left: E73 | Simulated | Router |
| W15 | P2 | **What our driver announces and Tenda's does not, for this chip.** Corrected in code (T166, [`0037`, `0038`](../../research/kernel-6.12/wave600-gen6b/README.md)), [each item with its reason](WIFI_6.12_PARITY.md#what-the-access-point-announces): no more reception of STBC nor of the extended range on 106 tones, which a client far away may use and the chip may not read; no more All Ack, BSR, BQR, 1x LTF; and 16 µs of padding asked behind each Wi-Fi 6 frame, as Tenda's does and ours did not. Whether anything was lost is not known. Left: E69, a phone far from the i29, before and after | Simulated | Router |
| W16 | P3 | **A device that says nothing for five minutes may be sent away**, a sleeping phone for instance, and has to come back. Corrected in code (T171, [`0044`](../../research/kernel-6.12/wave600-gen6b/README.md)): the driver now asks the chip whether it has heard the device (`POLL_CLIENT`, [`0x438`](../reference/TENDA_WIFI_COMMANDS.md)), as Tenda's does. Before, `hostapd` could not know: Linux refuses the frame that it sends in such a case, and three seconds later the device was out. It may be rare: before the stop of 2026-12-23 every device had been heard within the last minute. **First reading (E75): not seen** in five and a half hours, 3 removals of devices that had left. Left: read again after a night, then E76. Tenda also waits 15 minutes and not 5: `/pro/` can set that | Simulated; looked for once on the i29 | Router |
| W17 | P2 | **A request to the Wi-Fi chip was refused when two others were under way.** The firmware takes two at a time, and each band, the temperature and the statistics ask on their own: a device that joined at the wrong moment could be turned away, and a band that restarted could stay off, as in the simulated system. Corrected in code (T171, [`0045`](../../research/kernel-6.12/wave600-gen6b/README.md)): the third one waits. Not known whether it has happened: `dmesg | grep 'free IPC'` tells it (E75). Left: E76 | Simulated | Router |
| W18 | P2 | **When a beacon changed, the driver freed the old one while the chip could still send it**, for up to 100 ms: a wrong beacon could leave, once. It changes when an old device joins or leaves, or with a setting. Corrected in code (T173, [`0049`](../../research/kernel-6.12/wave600-gen6b/README.md)): the driver waits for the message by which the chip says that it has taken the new one, as Tenda's does. Never seen on the i29. Left: a day on the i29 with the image that holds it, without an error | Simulated | Router |

### 2.3 Wired speed and hardware acceleration

Tenda's system does 439-550 Mb/s from the Internet to a 5 GHz client, at 15-18 % of the processor; its cables were never measured. The i29 does about 400 Mb/s between its cables (393 to 417 with image 13, 400 to 407 with image 14), and 719 to 898 with `short_path` 3, which stays off until D14 is
explained. The PAE only takes routed traffic and the i29 is a bridge, so the way is the address table of the switch, not the PAE. The work of T95 to T101 is on the i29 since image 13.
Every switch is off by default and lost at a restart. In this order:

| ID | Prio | What | Proof today | Who |
|---|---|---|---|---|
| S0 | P1 | Three paths measured once on 2026-12-22 (hardware log §30.7): `lan0` to `lan1` 311-353 Mb/s, Wi-Fi to `lan1` 317, wired to Wi-Fi about 150 with `cpu0` under 40 %. Left: the directions not measured; towards the Wi-Fi, S13 | i29, one pass | Router |
| S1 | — | **Done:** nothing is lost in the output queues during the runs between the cables, and next to nothing (10 and 20 frames, the margin of the reading) towards a phone at 154 Mb/s. Nor [during a burst of group frames](../reference/HARDWARE_MAX_6.12.md#group-frames-one-copy-for-each-client), with 14 Wi-Fi clients | i29 (hardware log §33.4, §37, §40) | — |
| S2 | P1 | Turn GRO off on the installed image, after the stability night: it cuts the cables for some seconds | Simulated: -15 % per frame | Router |
| S3 | — | **Done:** the `net_bench.sh` check that depended on timing is corrected (`9adb6af`, in T101, merged) | CI | — |
| S4 | P1 | **Stopped by an open fault:** on 2026-12-23 at about 23:55, after 11 h 24 at level 3, two output queues got stuck and the i29 lost its network until a restart ([hardware log §38](../reference/HW_FINDINGS_2026-12-20.md#38-the-network-stopped-with-short_path-3-linux-still-running-image-5c81b79-2026-12-23-about-2355-local), [analysis](../reference/NETWORK_STOP_2026-12-23.md)); cause not proven. Readings 3 to 5 of its [last part](../reference/NETWORK_STOP_2026-12-23.md#on-the-i29-in-this-order) are done on image 14 ([§40](../reference/HW_FINDINGS_2026-12-20.md)): eight cuts of `lan0` under load leave nothing behind. Left: the night of reading 2, then step 6; the first was done on image 13 ([§39](../reference/HW_FINDINGS_2026-12-20.md#39-the-network-stop-more-from-the-saved-readings-and-i29-net-watch-while-all-works-image-5c81b79-2026-12-24)). **`short_path` 3 works on the i29:** 719-898 Mb/s between the cables, 393-417 with it off; data compared by SHA-256, no crash ([hardware log §34](../reference/HW_FINDINGS_2026-12-20.md)). Levels 1 and 2 bring nothing. On for 8 h 45 with 15 to 18 clients, no error (§36). Wi-Fi at 2 m: download 154 Mb/s against 122, upload not slower (§37). T151: IPv6, VLAN and a slow Wi-Fi client pass in the simulator; every place where a frame can be lost now has a counter, and [one script](../reference/HARDWARE_MAX_6.12.md#where-a-frame-can-be-lost) reads them, on image 13 too. T153: `refused` loses nothing; the 821 `rx_dropped` are frames that waited for CPU2, whose queue holds 1,000 ([page](../reference/HARDWARE_MAX_6.12.md#frames-lost-because-the-cpu-that-forwards-does-not-follow)). Left: run it during the UDP test, to know whether the i29 or the Mac lost the 736 frames of 803,088. Then decide whether it is on by default | i29, runs of 10 s; simulated for the rest | Router |
| S4b | P1 | **Load in a line over the CPUs** (`eth0` 2, `lan0` and `lan1` c): since image 13. The masks hold after a start, a Wi-Fi reload, `firewall reload` and `network reload` (hardware log §33.3). Left of its seven checks ([page](../reference/PACKET_STEERING_6.12.md)): Wi-Fi, where one phone lost 7 % | i29: 430-438 Mb/s against 298-378 | Router |
| S5 | — | `rx_spread`: **closed, it brings nothing** on the i29, alone or with `short_path` 3 (hardware log §34). Stays off | i29 | — |
| S6 | P1 | `right_fdb`: do `lan0` and `lan1` exchange frames without the processor? If so, `right_auto` for a night. It steps aside while a guest network is up | Simulated | Router |
| S7 | P2 | Checksums by the switch (observe, then use), the jumbo pool (8 MiB), the detour of `lan0`, the optional `-O2` patch `997` | Simulated | Router |
| S8 | P1 | The `iperf3` matrix, compared with Tenda's figures (R10) | None | Router |
| S9 | P3 | Later, in this order: interference and channel load, presence by room, priorities by the hardware, beamforming, then 160 MHz ([details](HANDOFF_2026-12-22.md#what-the-hardware-could-do-next)). An interferer message is not an alarm | Read | Hardware agent |
| S10 | P1 | T81: a simulated driver test that sees memory and DMA faults, 100 recoveries included. Done in T112: `CONFIG_BUG` in the test kernel, without which every `WARN_ON` is silent (audit A7), a restart that fails, a firmware that goes silent. The DMA faults and the 100 recoveries: **done** (T174, `restarts.py`): a hundred crashes in a row with 16 clients lose no buffer, no mapping and no memory. Left: the same on the i29 (E61) | Simulated | Router |
| S11 | P3 | CPU governor `conservative` for an hour under traffic | i29 for the three frequencies | Router |
| S12 | P2 | [What `lan0` sends](../reference/HARDWARE_MAX_6.12.md#what-lan0-sends) was never counted: **corrected** (T162, patch `0021`). Left: E51 of [the trials](../guides/I29_TRIALS.md#with-image-15-or-16), one minute, with the image that holds it | Simulated | Router |
| S13 | P1 | **Slow download from the cable to 5 GHz** (T154): 122 to 154 Mb/s, against 326 from the Internet. [The causes in order](../reference/WIFI_LOCAL_DOWNLOAD_6.12.md): the two tests are not alike, one connection with BBR against four with `cubic`, which slows down at each loss. First suspect, not proven: about 1 frame in 200 lost after queue 36, in the Wi-Fi chip or in the air. Left: E4 of [the trials](../guides/I29_TRIALS.md#on-any-image-nothing-is-cut), one minute, nothing is cut; then `fw_stats`, and `fw_drops` with the next image (patch `0035`) | A model on a PC; no loss read on the i29 | Router |
| S14 | P1 | **Between the cables, the CPU that forwards is full** even at `short_path` 3 (T152): what is left is the way through the bridge. Patch `0022`, [`shortcut`](../reference/HARDWARE_MAX_6.12.md#between-two-cables-past-the-network-stack), off at the start: the driver remembers what the bridge has decided. 1 = with a copy, buffers as today, can be tried before D14 is explained; 2 = without a copy, waits for it. Left: E68 of [the trials](../guides/I29_TRIALS.md#with-image-15-or-16), ten minutes, with the image that holds it. Not needed if S6 works, except with a guest network | Simulated: -56 % and -92 % of CPU time per frame | Router |
| S15 | P2 | A copy that does not first read the memory it overwrites (`pref` 30). **Written** (T172, patch `0024`, [`copy_prepare`](../reference/HARDWARE_MAX_6.12.md#a-copy-that-does-not-read-what-it-overwrites)), off at the start: 8 % less CPU time per frame at level 0, 12 % towards the Wi-Fi, 26 % with `shortcut` 1. Left: E78, because only the i29 can tell what its memory costs | Simulated | Router |

### 2.4 `/pro/`, Home Assistant and backup

| ID | Prio | What | Proof today | Who |
|---|---|---|---|---|
| U1 | P1 | PR 74 (`/pro/` audit), in the image PR 96: try what its page marks **"not tried yet"**, 18 marks (listed below). `pro_ui_wifi.sh rest` passed on the i29 on 2026-12-22, 19:47 local, 0 failures: tuning, name, passphrases, client limit, guest network, schedule, steering, VLAN and the 60 s guard take effect and come back. Left for them: a phone that joins with the new passphrase and as a guest, the schedule at its hour; a client was really moved on 2026-12-24 (§41). To correct: with *weak signals*, a client that stays below the threshold is sent away again every minute (virtual machine, 2026-12-24), when once in a while would do. The marks go at the next change of the page | i29 for the settings; no device joined yet | Router, maintainer next to the i29 |
| U2 | P1 | T56: behaviour tests for 16 `/pro/` methods. **Written** (T175): `tests/integration/rest612_it.sh`, on OpenWrt's own programs. It found that a storage which takes nothing went unnoticed for every setting kept in a file of its own (token, alerts, LEDs, two-factor key, known devices...): `/pro/` said "saved", or "removed", and nothing had changed. **Corrected**, with a ninth DHCP server that was dropped in silence. Left: the lines for `ci.yml`, in the pull request | Container with OpenWrt 25.12 | Lead agent (CI), image |
| U3 | P3 | T58: new screenshots for the demo. **Done** (T180): the README shows the pages of the 6.12 system | Demo | — |
| U4 | P2 | Time zone: the router is on GMT0, so schedules and logs are offset. **Written** (T177): `/pro/` says it when the clock of the router is not the one of the computer, in System and at the Wi-Fi schedule, and a button writes the time zone of the computer in the form that OpenWrt wants. The scheduler follows a new zone without a restart (tried). Left: press the button on the i29, then Save | OpenWrt's own programs, page in Chrome | Router, maintainer |
| U5 | P2 | Webhook: an alert that could not leave was lost, and the next ones were silent for 30 minutes. **Solved** (T122), on the i29 since image 13. Left: one alert seen by the receiver | OpenWrt's own programs, in a container | Router |
| U6 | P1 | **Done** (T138, T140), in image 14: an upgrade that keeps the settings keeps the i29's Wi-Fi files; `/pro/` and `sysupgrade` refuse an image that would still leave the i29 without Wi-Fi ([rule](../guides/ANTIBRICK_DESIGN.md#the-main-image-tenda_i29-guard), audit A5). The system that runs makes the check: image 13 and older ones still accept a raw CI image, and `i29-flash` of the rescue does not look | OpenWrt 25.12 in a container; upgrade and way back on a virtual machine | Router: `sysupgrade -T -n` with a raw CI image must refuse it ([E46](../guides/I29_TRIALS.md#on-any-image-not-during-a-watch)). Without `-n` it is accepted, since the i29 then keeps its nine files |
| U7 | P1 | Settings backup: install the NAS key on the i29, one fetch by the Synology, then one restore (T83, [NAS_BACKUP](../guides/NAS_BACKUP.md)). The i29 accepts Ed25519 keys since image 13 (T126); `6cdeea5` takes RSA only | Containers, virtual machine | Maintainer (key), then router |
| U8 | P2 | Home Assistant: check each entity and each command (the health of each device is sent since 2026-12-24, §41, nobody has looked at it there); remove the old retained topics of the false second i29 | i29 for the link, D9 and D10 | Maintainer, agents |
| U9 | P2 | 802.11k neighbours typed by hand do not stay while steering is on: `usteer` replaces the list every second. **Written** (T176): the card says so while steering is on, and no longer says at the same time that 802.11k is off. Left: one look at the page | OpenWrt's own programs, page in Chrome | Router |
| U10 | P2 | Rate limit: `iperf3 -R` from a phone, with a limit set. All the traffic to the clients passes `cake`; only the copies of group frames, made after it, are not limited | Read | Router |
| U11 | P2 | When `/overlay` cannot be mounted, the i29 starts on settings kept in RAM and loses them at each restart, and nothing says so. **Decided 2026-12-23:** the i29 stays up like this, no rescue system. Warn in `/pro/` and in the health guard: no `/overlay` in `/proc/mounts`. The way out is there: the reset button for 5 s, or `i29-factory-reset yes` (T126); on images 13 and 14 the Wi-Fi files must then be put back by cable (C1). **Written** (T149), in image 14: said by `/pro/`, `i29prod` and the health guard (LED, webhook once), after the first 5 minutes | Virtual machine | Agents |

The marks of U1: network name and passphrase, guest network, several passphrases, band steering, fleet, 802.11k neighbours, MAC filter,
LAN address, IPv6, LAN port speed, client limit, button, NAS backup, second factor, HTTPS certificate, root password, SSH keys, firmware update with factory reset.
The fleet cannot work before `i29-acme` is in the image (F7).
Channels 52-140, 160 MHz and the country are in W7. The page of PR 74 is the reference if this list differs.

### 2.5 New features

The order of the maintainer's wishes is in [`FEATURES_6.12_PLAN.md`](../reference/FEATURES_6.12_PLAN.md). They come after stability.

| ID | Prio | What | Proof today | Who |
|---|---|---|---|---|
| F1 | P2 | Roaming between access points: 802.11k/v frames on the real chip: **done** between the two bands of one i29 ([§41](../reference/HW_FINDINGS_2026-12-20.md)). Left: two i29, then 802.11r | i29, one hour; virtual machine for two access points | Agents, router |
| F2 | P2 | Isolated IoT network (after W5 and W6) | Simulated in part | Agents, router |
| F3 | P2 | Wi-Fi health of each device: it works on the i29 since 2026-12-24 (§41). Left: how it looks in Home Assistant; disconnect reasons and a history over days | i29, on the broker | Agents |
| F4 | P3 | Automatic channel at night (needs W7) | None | Agents |
| F5 | P3 | Logs sent to the NAS, so that a restart does not erase them. **Ready** (T178): OpenWrt does it, and the fields are in `/pro/`. [How to](../guides/NAS_BACKUP.md#the-logs-on-the-nas), ten minutes. Useful for D14 and D15 | OpenWrt's own programs, in a container | Maintainer |
| F6 | P3 | Guest QR code, schedule and rate limit (needs W5) | None | Agents |
| F7 | P3 | `i29-acme` with mbedTLS 3.6; SNMP | None | Agents |

### 2.6 Release gate

| ID | Prio | What | Proof today | Who |
|---|---|---|---|---|
| G1 | P1 | FIRST_FLASH 6 (three cold starts, one hour), and 13. 12 (an hour below 100 °C) was seen on 2026-12-23: 68 to 71 °C over 10 h 45 | 11 of 13 held | Router |
| G2 | P1 | **30 cold boots** on one build (R1): count a power cut on the PoE each time | None | Maintainer, or a remote PoE port |
| G3 | P1 | **24 h runs**: 2.4 GHz, 5 GHz, both (R5) | 12 h 44 on `6cdeea5`; image 13: ended by D14 after 13 h 25; image 14: one Wi-Fi crash after 6 h 44 (D15) | Router |
| G4 | P1 | 15 clients on 5 GHz (R7); 100 recoveries (R8); 12 h of `iperf3` (R11); what R12 asks | None | Router |
| G5 | P1 | Reproducible build of the whole image (R14) | None | Agents |
| G6 | P1 | Reset button at power-on: rescue system (R3) | None on 6.12 | Maintainer, serial console |
| G7 | P1 | An image others can install, without publishing any Tenda firmware; recovery guides | Tool written | Agents |
| G8 | P1 | `main` takes 6.12 before the gate, as a *test version* (maintainer, 2026-12-22): **done** on 2026-12-23 (PR 106). After the gate: the maintainer's decision for the first release | — | Maintainer |
| G9 | P2 | The programs of the image are built without PIE (random addresses, OpenWrt's usual protection of the programs that the network reaches). A side effect of `small_flash`, which was chosen for the kernel. **Measured and written** (T181): [140 KB more in the image, 1.4 % more time for an SSH login](../../research/kernel-6.12/README.md#programs-at-a-random-address), no change of the workflow. The kernel also chooses among 32,768 places instead of 256. Left: read two values on the i29 with the image that holds it | Simulated | Router |
| G10 | P2 | **Done** (T136, seen in the CI of PR 110): the CI upgrades the image of the newest `trial-N` tag to the new one with an owner's settings, then goes back ([`i29_upgrade_paths.py round612`](../../tests/vm/i29_upgrade_paths.py)). The artifact of a trial lives 30 days: after that the gate fails (T160). Also corrected: the recovery left running when the Wi-Fi driver fails to load (`0030`), the certificate replaced when the web server was only late ([review](REVIEW_TRIAL_13.md), defects 2 and 3). Left: defect 1, the commands that wait during a recovery | Virtual machine and fake firmware | Lead (CI run) |

### 2.7 Giving patches back, and housekeeping

| ID | Prio | What | Who |
|---|---|---|---|
| O1 | P2 | Driver patches: rebase and offer them first to the community port they come from ([UPSTREAMING](../upstream/UPSTREAMING.md)). First five written on its version of 2026-12-21, one more for `usteer` and one for `uhttpd`, with the list of what the others need ([T134](../upstream/patches/README.md)). To send: the maintainer. Agents never add `Signed-off-by` and never post | Agents prepare, maintainer signs and sends |
| O2 | P2 | The `usteer` report is ready ([text](../upstream/usteer-dialog-token.md)) | Maintainer sends |
| O3 | P3 | Fixes of the port not taken yet. `c5be1b3` was read point by point on 2026-12-24 (T173): [what it holds](SIMILAR_PROJECTS.md#c5be1b3-point-by-point), nothing is left. The WAN half of `83b3300` is `datapath/0006`, in image 13, off (S7) | Agents |
| O4 | P3 | Request to Tenda for the GPL sources: sent, no answer recorded. A fallback only | Maintainer |
| O5 | — | T72 clean-up: **done**. Four permanent branches since T135; the others are deleted at their merge | — |

The full audit asked by [`AUDIT_BRIEF_2026-12-22.md`](AUDIT_BRIEF_2026-12-22.md) is done: [`AUDIT_RESULT_2026-12.md`](AUDIT_RESULT_2026-12.md). Its findings are in the lines above, and in 2.9 for those that had none.

### 2.8 The documents

Every page was read again on 2026-12-24 ([what was wrong](AUDIT_2026-12-24.md#the-documents)). [`README.md`](../README.md) says which page is
valid, which one is dated, and which one is history. Nothing in a dated page is a task: the tasks are here.

### 2.9 From the audit of 2026-12-22

The number is that of the finding in [`AUDIT_RESULT_2026-12.md`](AUDIT_RESULT_2026-12.md), which says where, how to see it, how to correct it, and what became of it. Closed, and not repeated here: A1, A2, A4 to A7, A17 to A20, A22, A31 to A36, A39 to A42, A45, A49 to A51.

| ID | Prio | What | Proof today | Who |
|---|---|---|---|---|
| A3 | P1 | Nobody was told that a Wi-Fi band is down. **Solved** (T113), on the i29 since image 13: guard, `i29prod`, `/pro/`, Home Assistant. Left: switch a network off with `ip link set phy0-ap1 down` and wait 10 minutes | Simulated, with OpenWrt's own programs | Router |
| A8 | P2 | Test the status of `STA_ADD`, as Intel's driver does. **Corrected in code** (T170, `0046`). No effect expected: the i29's firmware never refuses a client at that step | Simulated | Router, with E77 |
| A9 | P1 | Group frames: one copy per client in a queue of 32 shared by both bands. The last clients lose theirs, always the same ones. **Written** (T147), off by default: `dc_mcast_fair`; always on above 32 clients (T170). Today nothing is lost with 14 clients (§40). Left: [the second reading](../reference/HARDWARE_MAX_6.12.md#group-frames-one-copy-for-each-client), with an image that has it | Simulated | Router |
| A10 | P1 | Plan the move from Linux 6.12.112 to 6.12.122 or later: first a CI test in place of K7 | Read | Agents, after the stability trials |
| A11 | P1 | Rescue system: dropbear 2026.95. **Done** (T146), with OpenWrt's corrections of BusyBox, for new installations: an upgrade never replaces the rescue system, so that of the bench i29 stays as it was on 2026-12-20 | Virtual machine | Router session |
| A12 | P1 | **Written** (T141), in image 14: without a root password, `/pro/` asks for one before anything else, and its back end refuses every other request. Left: SSH stays open without a password until then, as in OpenWrt; the page in a browser on the i29, after a factory reset | OpenWrt 25.12 in a container, browser on the demo | Router |
| A13 | P1 | **The Wi-Fi firmware of the AX50 is out of the CI images** (T127, decided by the maintainer on 2026-12-23): `port/apply.sh` takes the nine files out. The artifacts made before keep them until they expire (30 days). One file of Intel stays, the microcode of the network sockets (`phy11g_ip_BE.bin`): without it no socket works. Decide on it before images for others (G7) | Built and started on a virtual machine | Maintainer |
| A14 | P1 | Path filters of the workflows, and the files of T126 in the checks. **Written** (T160): `src/i29-mqttd/`, `tools/i29-health-guard.sh` and `tools/minify_pro.py` start the build on `dev`; `datapath/` and `offload/` start their own tests; the four files of T126 go through shellcheck | CI | Lead (workflow) |
| A15 | P1 | Keep a copy of the port's commit `04bbf10`: it is in one repository of a third party. **Decided 2026-12-23:** a fork on the maintainer's GitHub account, still to be made; then the workflow must fetch from it when the first source fails | — | Maintainer, then lead agent |
| A16 | P1 | The source and the licences next to a published image (GPL). Needed by G7 | — | Agents, maintainer |
| A21, A23-A28 | P2 | Wi-Fi driver, seven small faults. A21, A24 and A25 are **written** (T174, `0050`, `0051`). A23 is **written** (T147), off by default: `dc_mcast_copies`. A26 and A27 are **written** (T148, `0034`). One more, seen on 2026-12-25: `wave600_dma.c`, at the end of the sending function, reads a frame once more after it was given to the chip; only without the DMA streams, which is not the way of the i29. A28 (buffers lost at each recovery) is to be read during the 100 recoveries of G4 | Read | Hardware agent |
| A29 | P3 | Each command from Home Assistant or `/pro/` writes the journal in flash. Calculated on 2026-12-24: without effect on the life of the flash, even at one command a minute | Calculated | — |
| A30 | P2 | The second addresses `169.254.29.29` and `fe80::29` are the same on every i29. They are written in every recovery page: a decision, not a correction | Read | Maintainer |
| A37, A38 | P3 | The way back after a restore covered fewer files than the restore; one name for the temporary file of two calls. **Written** (T179): without a confirmation, or after a power cut, every file of the restore goes back | OpenWrt's programs, in a container | Agents (image) |
| A43, A44, A47, A48 | P2 | Boot guard, start and settings copy: a restore that fails in silence, a start never confirmed without SSH or with a full `/overlay`, no version number in the rescue system, a counter erased after one failed read. Before images for others (G7) | Read | Lead agent |
| A46 | P2 | The CI must fail when an image leaves no room for `/overlay`. `tools/i29_wifi_fw.py image` already refuses less than 1 MiB; a missing image is an error since T160 (A49) | Read | Lead agent |
| A52, A53 | P3 | A test that failed once and never again; removing the network driver, never done on the router | — | — |

### 2.10 From the audit of 2026-12-23

What was read, and what is already corrected: [`AUDIT_2026-12-23.md`](AUDIT_2026-12-23.md). What B4 to B9 call written is on the i29 since image 14 (2026-12-24).

| ID | Priority | Work | Proof today | Who |
|---|---|---|---|---|
| B1 | P1 | **CI, for the lead. Written** (T160): `ci.yml` runs on `dev` too; the images are uploaded only when every gate has passed; a missing image is an error; without the artifact of the trial image (30 days: about 2027-01-22) the gate "upgrade and return" fails instead of passing; only the runs of pull requests are cancelled by a newer push | CI | Lead agent |
| B2 | P1 | Run in the CI the tests that no workflow runs. **Written** (T160): `datapath/test/run.sh` and `offload/test/run.sh` in the workflow of the simulated Wi-Fi, now also for pull requests; `tests/test_phy_line.py`; the syntax of `uhttpd/test_login_limit.py`. **Left:** `datapath/profile/check.sh`, `offload/test/follow*.sh` and `test_login_limit.py` itself, which need a MIPS kernel or a whole OpenWrt | CI for the first ones, by hand for the others | Lead agent |
| B3 | P1 | Patches that must go together: a build with `0019` without `0020`, or `0018` without `0026`, is refused. **Done** (T144): `check_pairs.sh`, called by `port/apply.sh`; its test is in `ci.yml` | Test, and the real driver | — |
| B4 | P1 | Wi-Fi schedule: a power cut during the night can leave the Wi-Fi off for a day. The clock jumps when it is set after the start, and `crond` skips what it missed. Put the Wi-Fi in the right state once the time is known. **Written** (T143, `i29-wifi-schedule`), with two faults found on the way: a schedule removed during the night left the Wi-Fi off for good, and each morning switched on a guest network that the owner had switched off. To see on the i29: one night with a power cut | Virtual machine | Router session |
| B5 | P1 | 2FA without the time: after a power cut without Internet, every code is wrong and `/pro/` stays closed. Say that the clock is not set, and how to get in by SSH; do not switch 2FA on while it is not set. **Written** (T145): the sign-in page says it before the code is typed, with the SSH command that sets the time | Virtual machine | Router session |
| B6 | P1 | Heat and stuck processors: at 125 °C Tenda's system stopped, ours only slows down. Add a critical temperature, and the detection of a stuck processor. **Written** (T155). Heat: at 120 °C the Wi-Fi is switched off until 100 °C, with an alert; at 125 °C the kernel restarts the i29, by force after 30 s. Stuck processor: a panic after 10 s (interrupts off) or 20 s, hence a restart; the SoC watchdog is no longer fed during a panic. Linux on MIPS waited for the stuck processor for ever before that restart: patch `soc/989`. The kernel takes 7 KB more: 1,934,791 bytes of the 2,097,152 that U-Boot reads. To see on the i29: `dmesg \| grep -i "restart at 125"`, and no "lockup" line in the first days | Virtual machine | Agents (image), router |
| B7 | P2 | Two Wi-Fi settings saved at the same time start two reloads, and the 60 s guard may keep the first change as "the good state". One at a time. Bears on D11. **Written** (T149): the plugin takes a lock for each change, the guard's way back too; one program, `i29-wifi-reload`, does all the reloads and waits until the radios have settled. Before: three changes at once failed 6 times out of 6 | Simulated | Agents (image) |
| B8 | P2 | `/pro/` accepts a new country and channels 52 to 140, which can stop the firmware (W7). Refuse them until the trial of W7 has passed on the i29. **Written** (T149), with the reason on the page; for a restored backup too (T179): the channel and the country in use stay, the rest is restored | Simulated | Agents (image) |
| B9 | P2 | Hostname, time zone and transmit power: `/pro/` says "ok" even if the setting could not be written by `uci`. **Written** (T149), for every setting saved by `uci`. Worse than thought: on a full storage `uci commit` said 0 and **emptied the settings file**; repaired in the package ([`uci/`](../../research/kernel-6.12/uci/README.md)) | Simulated | Agents (image) |

### 2.11 From the audit of 2026-12-24

What was read, what is corrected and what was rejected: [`AUDIT_2026-12-24.md`](AUDIT_2026-12-24.md).

| ID | Priority | Work | Proof today | Who |
|---|---|---|---|---|
| C1 | P1 | **Image 14, like image 13, keeps the Wi-Fi files of the i29 in `/overlay`** (squashfs-tools is missing on the computer that installs). A factory reset, from `/pro/` or by 5 s on the button, erases them: no Wi-Fi until they are put back by cable. Do not reset it. Complete the next image with `tools/i29_wifi_fw.py` before it is installed: the files are then in the system, and a reset keeps them | Read | Router session |
| C2 | P2 | `/pro/` should say it before a factory reset, when the Wi-Fi files are in `/overlay` only. **Written** (T176): the question of the page says that they go too, that no backup holds them, and to keep a cable at hand. Not on the button, which has no page. Left: one look at the question, answered "no" | OpenWrt's own programs, page in Chrome | Router |
| C3 | P2 | At 120 °C `i29-thermal` switches the Wi-Fi off without waiting for a reload that is under way (`i29-wifi-reload`). It may stop a radio that is still starting, as in B7. **Written** (T176): it takes the lock of the reload, and leaves the switch-off to the next check, 10 s later, three times at most. Meanwhile the radios send on one antenna, a hot processor runs at 150 MHz, and at 125 °C the kernel restarts the i29, as before | OpenWrt's own programs, with false sensors | Agents (image) |

## 3. What we learned about working on it

1. **Start the whole system, not its parts.** That is how the missing Wi-Fi scripts were found. The CI does it at each build now.
2. **Type the commands of a procedure before you publish it.** On 2026-12-17 alone, three written ways back were wrong: the failsafe key that Tenda has disabled, a missing device file, and a factory image in which nobody can log in. Each looked right on paper.
3. **Prepare the failure.** For each step on the board, know before what to record and what to try next. A session is short, and the maintainer's evening too.
4. **One change at a time on the board**, and the same commit for all the trials that count for the installation.
5. **Say what is proven and where**: read in the code, run in an emulator, run on a virtual machine, run on the i29. Only the last one counts for the table of the first installation.
6. **A setting that fixes a fault on the router goes into the image the same day** (`beacon_prot`, 2026-12-21): otherwise the next installation loses it.

Everything found by simulation is in [`SIMULATION_FINDINGS.md`](SIMULATION_FINDINGS.md). The plan of 2026-12-17, with what to do
after each answer of the first start, is in [`history/`](README.md).
