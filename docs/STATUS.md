# The state

What runs on the i29, what is proven there, and the open defects. State: 2027-01-02. What to do about it: [`PLAN.md`](PLAN.md).

HWF = [hardware log](reference/HW_FINDINGS_2026-12-20.md), with its section. Every row is about one router, the maintainer's i29 V1.0. **Change a row only with a new result** that names its image, date, duration and log.

## What runs

| | |
|---|---|
| **On the i29** | **`2861973`** (`T268` / `v6.0.0` candidate, Linux `6.12.122`, CI run `53204379475`), by `sysupgrade` over SSH, since 2027-01-02, 01:12 Paris time ([HWF §67](reference/HW_FINDINGS_2026-12-20.md#67-2027-01-02-2861973-t268-the-image-of-dev-on-the-i29)). Verified: `E1`, `E89` (**D18 closed**), `E85`, `E86` part 1, `W23`, `W33`, `F4` dry-run, `F3` ([HWF §68](reference/HW_FINDINGS_2026-12-20.md#68-2027-01-02-wi-fi-grey-area-trials-on-2861973-e85-e86-part-1-w23-w33-f3-f4-dry-run)); `E123`, `E121` (1 i29), `E120`, `E95` ([HWF §69](reference/HW_FINDINGS_2026-12-20.md#69-2027-01-02-daytime-trials-on-2861973-e123-e121-single-i29-e120-e95)); and `E99`, `E93`, `E92` (sysfs), `dc_mcast_copies=60`, `E91`, `E97`, `E102` (both left active, [HWF §70](reference/HW_FINDINGS_2026-12-20.md#70-2027-01-02-hot-feature-trials-on-2861973-e99-e93-e92-dc_mcast_copies-e91-e97-e102)). Before: `026e9a6` (23 h 21 min clean, HWF §67) |
| **On by default** | `right_auto`, `tx_frames=2048`, `q35/q36=2048`, `IRQ47→CPU1`, `umt_adaptive`, the switches of T199, the Eco hours (23:00 to 07:00), LEDs off. All are in the image |
| **Read on `v6.2`** (2026-12-29, HWF §65) | Phone on 5 GHz `HE80`: 321.7 to 322.3 Mb/s down, 396.4 up, 20 ms. Mac: 293.1 and 372.3. On the 2.4 GHz guest network with `block_lan`: 93.3 and 132.8. No kernel error, no loss in the switch, `getHealth` without an alert |
| **Its Wi-Fi files** | **With the settings only** since 2027-01-01 (kept across the `2861973` upgrade too): the image came from the CI as it is, and `sysupgrade` kept the nine files. So **no factory reset and no press of 5 s on the button**: the i29 would have no Wi-Fi. [A completed image](guides/I29_TRIALS.md#to-install-an-image) ends this |
| **Guest network** | Cutting the guests off from the LAN is an option of `/pro/`, for each band. The person who runs the i29 switches it on or off, and either is a normal state (maintainer, 2026-12-31) |
| **Way back** | **No earlier image is kept** (maintainer, 2026-12-31), and the ones of the CI are erased after 30 days. After three failed starts the rescue system opens by itself (R3), and takes the image it is given. The newest: the last green run of [the image build](https://github.com/morgeek/tenda-i29-OpenWRT/actions/workflows/research-kernel-xrx500.yml), to download with a GitHub account. An older one is built again from its commit, in about two hours and a half |
| **On `main`** | `5001525` (`#264`: the files of `026e9a6`, those of the i29), then what `dev` holds: it follows as soon as the whole CI of `dev` is green on `2861973` (maintainer, 2027-01-01) |
| **On `dev`** | **`c254f2f9`** (`T272`–`T275`, HWF §68–§70): Wi-Fi grey-area trials, `/pro/` `scanRf` own-BSSID filter, `getRadioSurvey` `W33` noise cache, `rf_tools.js` overlap/`HE40` advisor, `first_checks.sh` `lib/apk/*` fix, `setUplinkWatchdog` `.seen` preserve fix, and HWF §70 hot trials. Trial features remain closed in `/pro/` by default until bundled into the grouped `v6.0.0` PR |
| **Next** | Remaining daytime trials on `2861973` (`E50` authenticated *Save the present system* download and `/pro/` update closing D19, `E45`, `E87`, `E82`), then *Functions on Trial*, a completed Wi-Fi image, `dev → main`, long runs, and the release `v6.0.0` ([the order](PLAN.md#the-order)) |

**Never install images 8 and 9 (patch `0015`), image 10 (`0019` without `0020`) nor `118c360`** (before `0056`: two phones that sleep restart the Wi-Fi chip)**.**

Measured on the i29: **`929–941 Mb/s`** wired (`right_auto=on`, `min 850.7 / avg 931.1 Mb/s`, `0 s < 800`, UDP `600 Mb/s` `0.000 %` loss, CPUs at `6 %`, HWF §45–§46, §55); **`515.9 / 319.0 Mbps / 12 ms`** phone on 5 GHz `HE80` and **`461.3 Mb/s`** `LAN0 → 5 GHz` with `tx_frames=2048` + `q35/q36=2048` (HWF §63–§64); up to 15 devices on 2.4 GHz and 7 on 5 GHz, 17 or so in all (§32, §43, §61); processor `68–71 °C`, Wi-Fi chip `57–62 °C`.

## Release criteria

A release waits until every line is proven **on the i29**, or is written here as an accepted limit with its reason. How each one is measured: [the long runs](guides/I29_TRIALS.md#the-long-runs).

| ID | Criterion | State | Proof so far | Missing |
|---|---|---|---|---|
| R1 | 30 cold starts | Not started | — | A counted series, power cut each time (E63) |
| R2 | The watchdog restarts a frozen system | **Proven** | Programs that no longer feed it: 35 s, in RAM and installed (HWF §26). Two real freezes of the whole i29 on image 16: about 10 s (HWF §54, §59) | — |
| R3 | Failed starts lead to the rescue system, which restores | **Proven** | Three failed starts, then `i29-flash`, without a serial console (HWF §20, §23) | The button held at power-on (E48) |
| R4 | `reboot` always restarts | **Proven** | Five times, 104 to 120 s (HWF §28 to §30) | — |
| R5 | 24 h on each band, then on both | Under way | 1 day 19 h without a restart on `v6.2`, read on 2026-12-31. Before: 12 h 44 without a crash on image 12 (§33); image 13 stopped by D14 after 13 h 25 (§38); image 14, 24 h with one crash after 6 h 44 (D15, §42, §43); **image 15: `24 h 01` with `0` crashes** and `0` kernel warnings (`right_auto=on` ~20 h, §51) | Three times 24 h on one image (E60) |
| R6 | WPA2 and WPA3 | **Proven** | Both bands, real devices (§21) | Counts of association and key renewal (E6) |
| R7 | 15 clients on each band | Under way | 15 on 2.4 GHz (§32), 7 on 5 GHz (§43) | 15 on 5 GHz (E65) |
| R8 | 100 restarts of the Wi-Fi chip | Under way | A hundred in a row lose nothing in the simulator, with 32, 2048 and 8192 frames in the chip (T174, T257). On the i29, 13 in a row where every device came back, with 89 buffers of the switch lost (§53, before `tx_frames`); with `tx_frames`, four of six lost none, two lost 5 and 43 (T257, §63) | T257, then the same on the i29 (E61) |
| R9 | DHCP, DNS, VLAN, packages | Under way | VLAN and nftables (§18), `iperf3`, `cake` set | DNS of the clients. LAN/WAN: does not apply to an access point |
| R10 | Speed of the cables measured, losses explained | Under way | 929 to 941 Mb/s with `right_auto`, the default: the switch carries the frames by itself (§45, §55). Without it, 341 to 400: each frame goes through the processors (§29, §33, §45) | The full matrix on one image (E5) |
| R11 | 12 h of TCP and UDP | Not started | — | E62 |
| R12 | No kernel fault, no DMA error, no memory that grows | Under way | None on images 12 to 15; `24 h 01` on image 15: `0` warnings/OOM/DMA errors, `MemAvailable 18.9 MB`, `SUnreclaim 16.0 MB` steady (§51) | A long run with the trend of the memory |
| R13 | Safe temperatures | Under way | 83 °C at most over 7 h 50, both bands loaded (§22); 68 to 71 °C on image 13; `69.2 °C` SoC / `60.0 °C` Wi-Fi after `24 h 01` on image 15 (§51); D18 closed live on `2861973` (§67) | 24 h on `2861973`, then an hour with everything loaded (E64) |
| R14 | CI green, build reproducible | Under way | The build of GitHub and one made on a PC, from nothing: [the same bytes](../research/kernel-6.12/README.md#the-same-bytes-twice) (T190, commit `118c360`). Every check green on `c41415e` (`v6.60`). Red on `fa4872d`: a dead link, and one start of the image on the virtual machine that failed on `main`, on code that had passed the day before (G10). Every check green on `026e9a6` (`dev`, 2026-12-31), on `5001525` (`main`) at the second try, on `fa05d43` (T265, 2027-01-01), on `27555d8` (T268), and on `2861973` (CI run `53204379475`, 2027-01-02) | Both with the release candidate |
| R15 | The i29 runs one CI image, unchanged | Under way | Kernel and system compared byte for byte on 2026-12-22 (§30.2). Unchanged CI image `026e9a6` (§66), then `2861973` (§67, `E1` `== 0 failure(s)` after T271) | The same comparison, on the image of the release |

First installation of 6.12, on 2026-12-20: 11 of [its 13 conditions](history/FIRST_INSTALLATION_2026-12-20.md#1-go-or-no-go) hold today. Left: 6 (three cold starts, an hour) and 13 (all of them with the same image).

## Functions

| Function | State | Limits |
|---|---|---|
| Start, 4 CPUs, timers, flash | **On the i29** | — |
| Both sockets at 1 Gb/s | **On the i29** | Speed: R10 |
| Wi-Fi on both bands, group frames, printing from phones | **On the i29** | 64 clients per band (HWF §55); 7 networks per radio |
| Several networks per radio | **On the i29** (`d29ba5c`, 2026-12-28, HWF §65) | A second network on 2.4 GHz, one phone, with the Internet (D16, closed by `0062`). Three networks: simulated |
| Cables without the processor | **On by default (`right_auto=on`) on the i29** (HWF §45–§47, §55) | The [address table of the switch](reference/HW_BRIDGE_OFFLOAD_6.12.md): `929–941 Mb/s` (`0 s < 800`, UDP `0.000 %` loss). `flow_offloading_hw` stays off: routed traffic only |
| Processor clock 800/600/150 MHz | **On the i29** | An hour under traffic (E19) |
| LEDs; reset button | LEDs on the i29 | A press on 6.12: simulated only |
| `/pro/` | **On the i29** | Read and write without a failure (§52), checked on a phone (2026-12-27). What was not tried: [the list](guides/I29_TRIALS.md#what-has-never-run-there) |
| Home Assistant (MQTT), Wi-Fi health of each device, band steering | **On the i29** (§26, §41, §52) | Seen in Home Assistant by the maintainer (2026-12-25, image 15). The LED and the copy of the settings passed (§52), the other commands not tried (E30) |
| Settings backup by the NAS | Simulated | No fetch from the i29 yet (U7) |
| Update from `/pro/` | **On the i29** (`d29ba5c`, reported without its details, HWF §65) | The present system saved first, the alert on a damaged rescue system (T260): not on the i29 yet. Refused images, power cuts at five moments, an image that does not start: on a virtual machine, up to a system that works (T268) |

## Compared with Tenda's system

[Objective 8](PLAN.md#the-goal) is read here: what Tenda's system does, and where ours stands. **All of it is due before `v6.0.0`** (maintainer, 2026-12-31), but its cloud and its controller. Sources: Tenda's [user guide](https://static.tenda.com.cn/tdeweb/download/i29/i29-User-Guide.pdf), the [inventory of its pages](history/STOCK_UI_PARITY.md), our code.

| Function of Tenda's system | Ours | Line |
|---|---|---|
| Automatic channel | The load of the channel is read on the i29 (HWF §63, §68) and `/pro/` advises a channel (2.4 GHz overlap-weighted, own BSSIDs excluded since T272). The change at night is written, off, hidden: `i29-auto-channel --dry-run` ran cleanly on `2861973` (HWF §68), never switched on the i29 yet | F4, W24 |
| Country, radar channels | Another country and the wait for radars at 160 MHz passed on the i29 (HWF §52, §64). The radar channels and 160 MHz are in `/pro/`, closed until channel 52 has passed | W7 |
| Guest network with the Internet only | **On the i29**, on 2.4 GHz, one phone (HWF §65). The cables keep their speed | W5, W6 |
| 127 clients per band (64 for each network at the start) | 64 at the start, 127 by a choice in `/pro/` (`0072`): sysfs `64→127→64` verified live without cut on `2861973` (HWF §70); `/pro/` toggle & reboot persistence remain | W8 |
| 439 to 550 Mb/s from the Internet to 5 GHz | 516 at best (HWF §64), 322 on `v6.2` (HWF §65). Accepted by the maintainer | Done |
| Uplink check that switches the Wi-Fi off, or restarts the i29 | In `/pro/`, an alert only at the start. **`E95` passed live on `2861973` (HWF §69):** `wifi_off` + restore, single `reboot` with `i29-confirm: boot confirmed` | F8 |
| Packet counters, time set by hand | **On the i29**: the counters answer, a false date is refused (HWF §60) | Done |
| Read-only account | In the image, nobody has signed in with it | U1 |
| Network mode (b, g, n, ax), devices of 802.11b, time between two keys | In the driver (`0071`) and in `/pro/`. **`bgnax` and `bg` passed live on `2861973` (HWF §70)**; closed in `/pro/` until bundled in `v6.0.0`, key renewal open | F9 |
| 7 networks on 2.4 GHz, 4 on 5 GHz | **`7/7` added and `7/7` removed live on `2861973` (HWF §70):** `PEAK_SSID_COUNT=10`, `~1.7 MB` RAM, clients kept; closed in `/pro/` until bundled in `v6.0.0` | W31 |
| Limits of speed for each device and each network, both ways | In `/pro/`, none at the start. Measured in a container; the former limit, for a whole band, was only set on the i29 (E34) | W32 |
| Devices spread between several access points (off there at the start) | Between the bands of one i29. Between two: 802.11r is in `/pro/`, off; on a virtual machine a phone walks from one to the other | F1 |
| MU-MIMO, OFDMA, air time | Nothing to catch up: Tenda's page shows them, [its own files never switch them on](reference/TENDA_WIFI_COMMANDS.md#in-short) | — |
| Fragmentation, DTIM, receiver mode, APSD, basic rates, SNMP, search of channels | Nothing to catch up: taken out of the page of the i29. Fragmentation has no effect in the vendor's driver either (read, T265) | — |
| Client mode, router, DHCP server, port forwarding | Not on the i29: these pages are for other models, and `wpa_supplicant` is not in its system (read, T265). In ours, one of three modes that each keep their settings; the client mode is closed until its trial: F12, W12 | — |
| WMM, U-APSD, WPA2 with a RADIUS server | WMM is closed in `/pro/` until the trial of the network mode. **`uapsd=1` (`0074`) active and verified live on `2861973` (HWF §70):** `uapsd_advertisement_enabled=1` on all 3 APs, `0` errors. RADIUS is open in `/pro/` (simulated only) | F9, W11 |
| A VLAN for each network, tagged cables | The page is there and has never run on the i29. The table of the switch was written the wrong way: corrected on the simulated switch (`datapath/0031`) | W29 |
| RTS threshold | In the driver and in `/pro/`, closed until its trial. `iw phy set rts 500 -> off` accepted on both bands with `0` errors on `2861973` (HWF §68); throughput and `/pro/` UI remain | W25 |
| Change of channel without a cut | **`E99` (`0075`, `0076`) passed live on `2861973` (HWF §70):** 2.4 GHz `11→6→11` kept `14/14` clients, 5 GHz `36→44→36` kept `2/2` clients (`AP-CSA-FINISHED`); ready to open by default in `v6.0.0` | W28 |
| WEP, TKIP | Dropped by the maintainer: broken for years | — |
| Tenda's cloud, its controller | Forbidden by the maintainer | — |

**From OpenWrt, wanted as well:** fast roaming 802.11r (simulated, no device of the house has used it: F1), client mode (in the driver, simulated only: W12), SNMP (`mini_snmpd` passed locally on `2861973`, HWF §69: F7b), the load of the channels (there), router mode (there, tried between containers, never on the i29: F12), the Wi-Fi of each device over seven days (F3), several i29 on one page (single-i29 passed on `2861973`, HWF §69: F7), packages with `apk` (`htop 3.5.3` installed and purged cleanly on `2861973`, HWF §69: F10).
**Left out:** LuCI, USB (no socket on the board), containers (128 MiB of memory).
**Ours alone:** Linux 6.12, the boot guard and its rescue system, Home Assistant by MQTT, the second factor of `/pro/`, several passphrases for one network.

## Open defects

Two are followed:

| ID | What happens | What is known | Next |
|---|---|---|---|
| **D19** | **An update from `/pro/` does not install the image:** the i29 restarts on the system that it had, with its settings. Nothing is damaged | Since T262 (`5ee4cf9`): `026e9a6` and the image of T265 (`fa05d43`). When all goes well `sysupgrade` ends with an error, as `procd` never answers it; the page took it for a failure and erased the image, which is read a few seconds later. Found on the virtual machine: no test installed from the page. `sysupgrade` over SSH is not concerned | Corrected by T267, **now running on the i29 (`2861973`, HWF §67)**. Both CI gates install from the page. Closed after live `/pro/` update proof in E50 |
| **T257** | Rare switch buffers left unreturned (`-71`) after a Wi-Fi chip recovery with `tx_frames=2048` (reclaimed on reboot) | Recovery itself is freeze-free (`4.1 s`, `0` freeze, HWF §63, §65). The count is in `/pro/`, and the health guard says each new one once | A cause that explains both losses, and its correction, off by default: simulator only (`datapath/0030`). Left: E88 on the i29 |

### If D7 comes back

Before any reload, while somebody pings a Wi-Fi client that does not answer. It only reads:

```sh
cat /sys/bus/platform/drivers/grx500-datapath/*/status
```

Twice, 10 s apart. Compare in the two outputs:

| `q36_enq` | `q36_deq` | `umt_sw ... writes` | Where it is stuck |
|---|---|---|---|
| does not move | | | Before the queue: the driver, or `qidt_ep8` |
| rises | does not move | | In the queue, or its way out (`dqm4_regs`) |
| rises | rises | does not move | The counter sent to the Wi-Fi chip |
| rises | rises | rises | In the Wi-Fi chip |

## Closed

- **D1–D6, D8–D10:** D1 group frames (`0012`), D2 asserts (`0019` **with** `0020`), D3 `reboot` after recovery, D4 NULL pointer (`0011`), D5 `lan1` speed, D6 WPA3/`beacon_prot`, D8 first `0013`, D9/D10 HA identity/removal ([former page](history/STABILITY_STATUS.md#open-defects)).
- **D7, D11, D15, D17 (Wi-Fi stability):** D11 fixed by `0018` (`10/10` concurrent reloads, §53); D15 fixed by `0036` (image 15+); D7 (seen once 2026-12-21) and D17 (freeze-free `4.1 s` recovery) closed by maintainer decision — not seen again on the images since `d29ba5c`.
- **D12, D14 (Wired / external switch):** D12 is the external PoE switch dropping its port (not the i29, §35); D14 only occurred once at `short_path=3` (permanently off, `short_path=0`, 0 recurrence) — closed by maintainer decision (2026-12-29).
- **D13 (Wi-Fi throughput):** resolved by default `tx_frames=2048` + `q35/q36=2048` + `IRQ47→CPU1` + `umt_adaptive=Y` (`515.9 / 319.0 Mbps` phone `HE80`, `461.3 Mb/s` wired → 5 GHz, HWF §63–§64) — closed by maintainer decision (2026-12-29).
- **D16 (2nd 2.4 GHz SSID `phy0-ap1`):** fixed by `0062` (`ep_bit=1` / `0x0800`), verified live on `d29ba5c` (a phone, with the Internet + `block_lan=true`, `rx_unknown_sender=0`).
- **D18 (`i29prod` helper reaper bug):** fixed by T262, verified live on `2861973` (E89, [HWF §67](reference/HW_FINDINGS_2026-12-20.md#67-2027-01-02-2861973-t268-the-image-of-dev-on-the-i29)): automatic `copy 48` at `00:19:25 UTC`, then automatic `copy 49` at `00:29:24 UTC` after a `webtimeout` change.
