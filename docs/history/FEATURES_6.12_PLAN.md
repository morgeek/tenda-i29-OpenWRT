# Feature plan for the 6.12 image

> **Archived.** Nothing here is a task or a state. What each function does today is in [`STATUS.md`](../STATUS.md#functions), what is left in [`PLAN.md`](../PLAN.md); [the comparison with Tenda's system](../STATUS.md#compared-with-tendas-system) is there too, the one below is of 25 to 27 December. Kept for the designs that the code names (C0, F1, F2, F6).

Requested by the maintainer on 2026-12-17. Target: the Linux 6.12 image only (M7), not the 4.9.206 stock image.
This i29 is an access point next to Home Assistant, a Synology NAS (Docker) and ESP32 devices.
Decided on 2026-12-23: several networks per radio (F2, and the isolation of F6) are **not needed for the first release**.
On the i29 (6.12.112, [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md) §18, §20-§22): cpufreq switching 800/600/150 MHz, LEDs, `/pro/`, `i29prod`, `i29-mqttd` (connected to the household broker, §26) and `i29-cfgbackup` are in the image and answer on the board. The patched `usteer` flow was tested in a VM with simulated radios; on the i29 it moved clients from band to band on 2026-12-24 ([hardware log §41 and §43](../reference/HW_FINDINGS_2026-12-20.md)). `802.11r` unique BSSID-based `nasid` is merged (PR 155, `hostapd v2.12`); live client roaming proof is still pending. Each item below says where it stands: **read** (code or dumps), **emulated**, **virtual machine**, or **the i29**.

What each control of `/pro/` does: [PRO_UI_AUDIT_6.12.md](PRO_UI_AUDIT_6.12.md). The first inventories: [Tenda's page](../history/STOCK_UI_PARITY.md), [the 4.9 stack](../history/FEATURE_PORT_INVENTORY.md).

The order of the work is in [the plan](../PLAN.md).

| # | Feature | What exists today | Main dependency | State on 2026-12-27 |
|---|---|---|---|---|
| **C0** | Keep CPU frequency scaling (clock drops when the Wi-Fi is quiet) | Stock 4.9: yes. 6.12: driver `grx500-cpufreq` | A grx500 cpufreq driver + timer rescaling | **Done on the board**: 800/600/150 MHz switching (HWF §18). **Clock verified live (`2026-12-26`):** `current_clocksource=gptc-timer` (fixed `200 MHz`, `R4K timer is unstable` warning is harmless). Open: 1 h `conservative` soak under traffic + scheduled Eco mode (`150–800 MHz`) with throughput guard; default stays `userspace` |
| **F1** | Roaming and band steering (802.11r, k, v) | 802.11v and 802.11k in `/pro/` and usteer; no 802.11r | `wave600` driver passing FT and action frames to hostapd | Band steering between the bands works **on the i29**, first tried on 2026-12-24 (HWF §41, §43); its thresholds are to be chosen again on image 16 (T163). `802.11r` unique `nasid` merged (PR 155, `hostapd v2.12`). **Rule (2026-12-26):** keep `802.11r` active when other APs are declared; single-AP defaults to `sae-mixed` (`ieee80211w=1`) when legacy IoT allows it. Multi-AP & live `802.11r` roaming not tested yet |
| **F2** | Isolated IoT network (ESP32, smart devices) | Stock guest wizard; 6.12 multi-SSID support and standard fw4/VLAN building blocks | Bring up multiple SSIDs on WAVE600, then define and verify the IoT firewall policy | **Not proven end to end**: CI brings up 3 SSIDs on simulated firmware; a guest network was on the air on the i29 on 2026-12-22, no device joined it; VLAN 802.1Q + nftables were tested there from RAM. No IoT SSID or guest-to-LAN isolation policy has been verified on the router |
| **F3** | Per-device Wi-Fi health history, sent to Home Assistant | Live per-client RSSI sparklines, 24 h ring buffer in `i29prod` | MQTT spec | Transport **works on the board** (`i29-mqttd`, HWF §26, §28.2; D9 and D10 fixed on the router, HWF §30). Per-device health (signal, reconnections in 24 h, problem flag) is sent **from the i29** since 2026-12-24 (HWF §41); disconnect reasons and history over days **not started** |
| F4 | Automatic channel choice at night | 1-click CSA "optimize" on stock; `csaSwitchChannel` refused on 6.12 | Channel survey and CSA in the driver | **Not started** |
| F5 | Logs and config backups to the Synology | Remote syslog field in `/pro/`; manual `.tar.gz` backup | None | Settings backup **tested in a container**; on the i29 the export alone was read, nothing was fetched ([NAS_BACKUP.md](../guides/NAS_BACKUP.md), line U7 of the [plan](../PLAN.md)); remote logs **tested in a container** (T178, [how to](../guides/NAS_BACKUP.md#the-logs-on-the-nas)) |
| F6 | Guest Wi-Fi with QR code, schedule and rate limit | QR generator, Wi-Fi schedules (stock) | F2 + `tc`/nftables limits | **In `/pro/` and in the image of the i29**; the settings were tried there on 2026-12-22 (guest network on 5 GHz, schedule, `cake` on both bands). Left: a guest that joins, by the QR code too, a limit that is reached, the schedule at its hour |

State sources: [STATUS.md](../STATUS.md) and [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md) for board evidence; [STEERING_6.12.md](../reference/STEERING_6.12.md) and [`wifi612_vm.py`](../../tests/vm/wifi612_vm.py) for the virtual steering test; [FEATURE_PORT_INVENTORY.md](../history/FEATURE_PORT_INVENTORY.md) for the initial port survey.

---

## Compared with Tenda's system and with OpenWrt

> **The table of 25 to 27 December.** The one of today: [`STATUS.md`](../STATUS.md#compared-with-tendas-system).

Asked by the maintainer on 2026-12-25: do we have every function of both? **No. In the end, all that Tenda's system did is obligatory, with some functions of OpenWrt** ([decision](../PLAN.md#decisions-in-force)). Read only, nothing was run on the i29 for it. Sources: Tenda's [user guide](https://static.tenda.com.cn/tdeweb/download/i29/i29-User-Guide.pdf), the [inventory of its pages](../history/STOCK_UI_PARITY.md), the code of this repository.
What is proven on the i29 is in [`STATUS.md`](../STATUS.md), and what has never run there in [the trials](../guides/I29_TRIALS.md#what-has-never-run-there): neither is repeated here.

**Tenda has it, we do not, or not fully**

> **Important distinction (Option A, 2026-12-26):** the "~85–90 %" parity figure quoted for Option A counts **code present in `dev`**. [Objective 8](../PLAN.md#the-goal) only counts what is **proven on the i29**. Every feature marked *in the code, never run on the i29* below still needs its live trial after image 17 boots.

| Function of Tenda's system | Ours |
|---|---|
| Automatic channel | Refused on `d143147`: driver lacks `dump_survey`. **Image 18 draft:** `PR #176` (`0059` `dump_survey`) + `PR #181` (`i29-auto-channel`, opt-in) + `PR #185` (`rpcd` + cron). [F4](#f4-automatic-channel-choice-at-night) |
| Country, radar channels | Closed until their trial has passed (W7) |
| Guest network that reaches the Internet only | `T207`/`T211`: rules load on `d143147` (`table bridge i29_guest_iso`, off by default), **no guest has joined**. Blocked on `radio0` by **D16** (`PR #172` diag). Cost (`T216`): pauses `right_auto` until `FID-per-VLAN`. [F2](#f2-isolated-iot-network) |
| 127 clients for each band | 64 on the i29 (W8), 127 for image 18 |
| 439 to 550 Mb/s from the Internet to 5 GHz | 302 to 353 (W21) |
| Client mode: joins another access point | Not in image 17. **Image 18 draft:** `PR #182` (`/usr/sbin/i29-mode` w/ `iw phy` STA cap guard) + `PR #178` (auto `wpa_supplicant`) + `PR #185` (`getModeStatus`) (W12) |
| SNMP | RPC/UI config exists; `snmpd` package install documented (`T209`, [guide](../guides/OPENWRT_PACKAGES_AND_ROUTER.md)), **never run on the i29** (F7) |
| Uplink check that turns the Wi-Fi off or restarts, after two addresses no longer answer | `T205`: active *Connection Watch* (`alert` default, `wifi_restart` / `reboot` opt-in with cooldown & anti-loop): its settings answer on the i29 (2026-12-26), **it has never had to act** (F8) |
| Packet counters, time set by hand, read-only account | `T206` (`getPacketData`, `setSystemTime`) answer on the i29 (2026-12-26). `T210` (`viewer` read-only account): its file was missing in the image, corrected by PR 155, **not tried** |
| Switches for the network mode (b/g/n/ax), WMM, MU-MIMO, OFDMA, air time | No control found in `/pro/` for network mode, MU-MIMO, OFDMA or air time; WMM/U-APSD exist in `setWifiTuning`. By Tenda's own files, air time and MU-MIMO were [never on](../reference/TENDA_WIFI_COMMANDS.md#in-short) (F9) |
| WEP, TKIP | **Dropped** (2026-12-26, obsolete/insecure — F13) |
| Tenda's cloud and its AC controller | **Forbidden** by the maintainer |

**OpenWrt has it, we do not**

| Function of OpenWrt | Ours |
|---|---|
| Router mode | `T210`: prepared for Linux 6.12 DSA (`lan1`=WAN, `lan0`=LAN), strictly opt-in behind `/etc/i29pro_router_mode.enabled` — **in the code, never run on the i29** (F12) |
| LuCI | Left out by [decision](../PLAN.md#decisions-in-force) |
| Fast roaming 802.11r | `T208` (with review fixes `T211` in PR #146): opt-in per primary SSID. Refused by `hostapd` on the i29 (2026-12-26), corrected by PR 155; **no device has used it**. [F1](#f1-fast-roaming-between-access-points-80211r-k-v) |
| Client mode, channel survey, RTS threshold | Not in image 17 yet; **image 18 draft PRs** ready for consolidation: `W12` (`#182` + `#178`), `F11` `dump_survey` (`#176` `0059`), `F9` `RTS` (`#180` `0060`), `rpcd`/crons (`#185`) |
| Packages from its servers | **`apk update` proven live on `d143147` (2026-12-27): `8,954` packages indexed** (PR 160). Kernel modules still must come from our build; nothing installed yet ([guide](../guides/OPENWRT_PACKAGES_AND_ROUTER.md), F10) |
| Programs that need the `bpf()` call | Out of the kernel, for its size (F10) |
| USB, containers | Impossible or out of reach: no USB port on the board, 128 MiB of memory |

**We have it, Tenda does not:** Linux 6.12, the boot guard with its rescue system, Home Assistant by MQTT, the second factor of `/pro/`, several passphrases for one network. The last two were never tried on the i29.

---

## C0. CPU frequency scaling: keep it on 6.12

### How it works today on the stock image (read)

- The stock kernel registers `cpufreq-dt.0` ([inventory](../raw/2026-12-14/inventory_00_recon_overview.txt)). Its device tree (`dumps/2026-12-14/i29.dtb`) has one OPP table shared by the four CPUs (`opp-shared`): **800, 600 and 150 MHz**, `clock-latency` 500 µs. The voltages are named per speed grade (`opp-microvolt-slow0` ... `fast3`), a vendor scheme. No `cpu-supply` regulator.
- The governor is **`conservative`**: it raises the clock when the CPUs get busy and lowers it step by step when they are idle. On this access point, most of the CPU load is Wi-Fi traffic (the `mtlk` interrupt lands on CPU0, RPS on CPU1). So the clock goes down when the Wi-Fi is quiet. It follows CPU load, not the Wi-Fi as such. Read on the i29 on 2026-12-16: 600 MHz, `conservative`, range 600-800 ([fixture](https://github.com/morgeek/tenda-i29-OpenWRT/blob/legacy/tests/fixtures/stock-2026-12-16/1-fixtures/getStatus__cpufreq.txt)).
- Three profiles in `/pro/` (`setCpuProfile`, stored in `/etc/i29pro_cpu.profile`, applied again at boot by `tools/i29-health-guard.sh --hw-only`):
  - `performance`: 800 MHz fixed.
  - `balanced` (default): `conservative`, 600-800 MHz.
  - `eco`: `conservative`, 150-800 MHz. Latency rose 4.5× at 150 MHz in the soak of 2026-12-13 ([DELIVERED](../history/DELIVERED.md)).
- Thermal: zone `cpu-thermal`, passive trip at **115 °C** that caps the CPU at OPP level 2 (150 MHz), critical trip at 125 °C. `limitTemperature.sh` acts on the Wi-Fi at 105-110 °C.

### Done on 2026-12-18 (lead): driver, options, profile, thermal limit

Built in the local copy of the Research build. Run on the i29 afterwards: the cpufreq switch (HW_FINDINGS §18); the rest of this section was not re-checked there.

| Piece | Where | Proven where |
|---|---|---|
| Driver `grx500-cpufreq`, built in: 800, 600, 150 MHz, latency 500 us (stock device tree). It changes the CPU divider, bits 12-15 of `CGU_PLL0A_CFG1` (CGU + 0x8, physical `0x16200008`), and nothing else | [`soc/grx500-cpufreq.c`](../../research/kernel-6.12/soc/grx500-cpufreq.c) | Compiled in the 6.12 kernel, no warning. Its C source against a model of the register: [`soc/test_grx500_cpufreq.py`](../../research/kernel-6.12/soc/test_grx500_cpufreq.py), 19 checks |
| Kernel options: `CPU_FREQ`, governors `userspace` (default), `performance`, `conservative`; `GRX500_GPTC_TIMER` now selects `CPU_SUPPORTS_CPUFREQ` and `MIPS_EXTERNAL_TIMER`, without which MIPS does not even offer the menu | [`config-i29-trim`](../../research/kernel-6.12/config-i29-trim), [`soc/995-i29-grx500-cpufreq.patch`](../../research/kernel-6.12/soc/995-i29-grx500-cpufreq.patch) | Research CI gate on the kernel `.config` |
| Kernel size: 1,889,735 B, **+11,181 B**, 207,417 B left under 2 MiB | | Local build of 2026-12-18; the CI measures it again |
| The GPTC (200 MHz) as `sched_clock`, as the stock kernel. With `CPU_FREQ` Linux refuses the R4K counter as `sched_clock` and would fall back to jiffies (10 ms) | same patch, `grx500/timer.c` | Compiled |
| `/etc/init.d/i29-cpufreq` (START 20): applies `/etc/i29pro_cpu.profile`, same file and meaning as stock. **No file, nothing written** | [`files/etc/init.d/i29-cpufreq`](../../research/kernel-6.12/files/etc/init.d/i29-cpufreq) | `tests/integration/image612_files_it.sh`, real OpenWrt `ash`, sysfs simulated |
| `i29-thermal`: processor at 115 C, CPU held at 150 MHz (`scaling_max_freq`), back to 800 MHz below 110 C: the stock passive trip | [`files/usr/sbin/i29-thermal`](../../research/kernel-6.12/files/usr/sbin/i29-thermal) | same test |
| `/pro/` (`setCpuProfile`, the display) | unchanged: it already writes the same sysfs files | |

**Nothing changes at the first start.** The default governor is `userspace`, which keeps the clock U-Boot left (800 MHz in
the stock boot log); the driver writes the register only when user space asks. It also refuses to load, and leaves the
clock alone, on another board, without the GPTC timers, with the CPU on PLL0B (bit 29), or with a divider it does not know.

### What the plan above got wrong (read on 2026-12-18)

- **The vendor clock code in `grx500/clk.c` is not built at all** (not in its `Makefile`). The port uses the generic
  `lantiq/clk.c`, which assumes a CPU fixed at 800 MHz. So there was nothing to switch on: the driver is new.
- **The timers are not the risk.** The 6.12 port takes its time from the GPTC at a fixed 200 MHz (`grx500/timer.c`), as the
  stock kernel (`clocksource: Switched to clocksource gptc`); the GIC timer is not used. `udelay()` and the R4K clock events
  follow a change through Linux's own MIPS notifiers (`arch/mips/kernel/time.c`, `cevt-r4k.c`).
- **The register sequence is the plain one.** The stock kernel (4.9) drives the CPU clock through Intel's `grx500-cpu-clk`
  (stock device tree: `cpuclk`, `reg = <0x8>`, parents `cpu0clk` of PLL0A and `cpu1clk` of PLL0B). Intel's version of that
  driver, posted to linux-mips in 2018, changes the rate with a read-modify-write of the divider field, with no bus
  quiescing; its divider table gives 2 = /3, 3 = /4, 9 = /16 of 2.4 GHz. The older 3.10 code (`clk.c`, not built) also
  stopped bus agents around the write. The stock 4.9 binary itself was not disassembled: the bench read below checks the
  encoding on the chip.

### Proof on the board

State, 2026-12-21: **done on the board** for the switch itself ([HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md) §18: 800 → 600 → 150 → 800 MHz live on 6.12.112, 62-67 °C idle with switching). Register bits on Tenda's system: [bench, §5.3](../history/BENCH_TESTS_2026-12-19.md#53-cpu-clock-and-temperature-registers) (`tools/hwtest/clock_probe.sh speeds`). The sysfs sequence first ran on a simulated sysfs (`tests/integration/image612_files_it.sh`).

Still open:

1. An hour of `conservative` 150-800 MHz with traffic, checking that `date` does not drift against NTP and that Wi-Fi and the switch keep working.
2. Only after that, the default can become `balanced` as on the stock system (today `userspace`, the clock U-Boot left).

---

## F1. Fast roaming between access points (802.11r, k, v)

**State:** the `/pro/` integration and patched `usteer` were tested in a full OpenWrt 25.12 VM with simulated radios. On the i29, the `wave600` FullMAC path has not been checked for 802.11k/v action and probe frames. `802.11r` unique BSSID-based `nasid` is merged (PR 155, `hostapd v2.12`); live client roaming proof is still pending. See [STEERING_6.12.md](../reference/STEERING_6.12.md) and [`wifi612_vm.py`](../../tests/vm/wifi612_vm.py).

The goal is that a phone or an ESP32 moves from one access point to another without dropping, which matches the reconnection failures seen on 2026-12-16/17.

- **Have:** 802.11v (BSS transition) and 802.11k (neighbour reports; the fleet that would fill them is closed until its trial, F7 of the [plan](../PLAN.md)) in `/pro/`; usteer on 6.12 turns both on in hostapd by itself ([STEERING_6.12.md](../reference/STEERING_6.12.md)).
- **Missing:** 802.11r (Fast BSS Transition). On 6.12 with full hostapd (`wpad-mbedtls`): `ieee80211r=1`, one `mobility_domain` shared by all access points, `ft_over_ds=0` (over the air is the safer start), `ft_psk_generate_local=1` for WPA2-PSK so no key exchange between APs is needed. The other access points must use the same SSID, PSK and mobility domain.
- **Risk:** some old clients (and some ESP32 SDK versions) fail on an SSID that advertises FT. Offer it per SSID, off for the IoT SSID by default.
- **Driver dependency:** `wave600` is FullMAC; it must pass authentication frames of type FT and 802.11k/v action frames to hostapd. This still needs validation on the i29.
- **`/pro/`:** a switch per SSID, mobility domain derived from the SSID, shown in the fleet view.

## F2. Isolated IoT network

Asked again by the maintainer on 2026-12-25: keep the smart devices apart from the rest of the home, those on 5 GHz too.

**State** (read in `dev` at `63ac9c7`; the VLAN writer of `/pro/` also run alone, with made-up settings; the i29 not touched):

| Part | State |
|---|---|
| A second network on each band | In `/pro/` (`configureGuestSsid`: `radio0_1`, `radio1_1`). On the air on 5 GHz for a moment on 2026-12-22; no device has joined it. Three networks per radio on simulated firmware |
| Its devices do not reach each other, on one band and between the bands | In `/pro/`, simulated (`tests/integration/guests612_it.sh`) |
| VLAN by network and by socket | In `/pro/` (`setQvlanConfig`). Settings applied on the i29 on 2026-12-22, no tagged frame of a real VLAN. 802.1Q and nftables loaded there from a RAM image (HWF §18) |
| Only Home Assistant and the broker can be reached | **Not written** |

So a device on the second network still reaches the whole home today, unless a VLAN works from end to end.

**The VLAN number of the guest assistant** was lost without a word when the *Switch VLAN Configuration* card was off, which is the default: the network went to the home and the answer was `ok`
(A54). Since T196 the page refuses it and says why. When the card is on, a number that is not in its list joins it, so that a trunk socket carries it. Tested on OpenWrt 25.12 in a container
(`tests/integration/settings612_it.sh`), not on the i29: until image 17, apply the VLAN card first, with the number in its list.

**Two ways to do it.** The i29 is an access point and does not route.

| | Filter in the i29 (proposed) | VLAN up to the router |
|---|---|---|
| How | nftables, `bridge` family, on the ports of the IoT network (`kmod-nft-bridge` is in the image) | The IoT network tagged on the cable |
| Needs outside the i29 | Nothing | A switch and a router that know VLANs, and a rule there from Home Assistant to the devices |
| Covers | What goes through the i29: its own Wi-Fi | The cabled devices too |
| Left to do | The rules, the page, the trials | A54, then a trial with a real VLAN |

It waits for image 17 (maintainer, 2026-12-25). Still to be chosen then: which of the two.

**What the filter must do**

- A network of its own on 2.4 GHz and, if wanted, on 5 GHz: many ESP32 only have 2.4 GHz. WPA2-PSK, PMF optional, no 802.11r, client isolation on.
- Allowed: DHCP, DNS, ARP, **Home Assistant and the MQTT broker** (addresses and ports set in `/pro/`), and the Internet if chosen. Refused: any other address of the home, IPv6 included, and the pages of the i29.
- Home Assistant can open a connection to the devices (ESPHome, for example). mDNS towards the home is off by default: a device may then have to be added by its address.

**Cost:** `right_auto` waits as long as the bridge filters VLANs or has nftables rules ([why](../reference/HW_BRIDGE_OFFLOAD_6.12.md)), so with both ways. From cable to cable the speed goes back from 940 to about 400 Mb/s.

## F3. Per-device Wi-Fi health, sent to Home Assistant

**State:** transport (`i29-mqttd`) in the image and tested against a real Mosquitto on a PC ([former status](../history/STABILITY_STATUS.md) F9); on the i29 it connected to the household broker on 2026-12-21, 67 messages (HWF §26). Two defects found there, D9 and D10, are fixed on the router since 2026-12-22 (PR #79, HWF §30). Per-device health is in code ([MQTT spec](../reference/MQTT_HOME_ASSISTANT_SPEC.md) §15); disconnect reasons and history over days: not started.

- Per client: signal, rates, retries and errors, connect and disconnect events with reason codes, band and access point. `i29prod` already keeps a 24 h ring buffer and per-client sparklines; the history per device and the disconnect reasons are new.
- Sent over **MQTT to Home Assistant**. The transport (broker, topics, Discovery, account) is defined by **the MQTT spec** ([`MQTT_HOME_ASSISTANT_SPEC.md`](../reference/MQTT_HOME_ASSISTANT_SPEC.md), approved and implemented 2026-12-17). This feature only adds its data to that spec; it does not define its own transport.
- Flash: stays in RAM, as today. History over days lives in Home Assistant.

## F4. Automatic channel choice at night

**State:** not started; `csaSwitchChannel` still refused on 6.12.

- A scan of the band (survey of channel busy time), then a channel switch with CSA (no disconnect) at a quiet hour, only when no client is active or traffic is under a threshold. Keep DFS rules; avoid 160 MHz moves that hit radar channels unless asked.
- **Depends on** the driver: channel survey and CSA. `csaSwitchChannel` is refused on 6.12 until the driver announces CSA ([inventory](../history/FEATURE_PORT_INVENTORY.md)).

## F5. Logs and config backups to the Synology

**State:** `i29-cfgbackup` is in the image and answers on the board (HWF §20-§22, see the header). The settings backup to the NAS is written and tested in a container, and its export was read on the i29 (HWF §30.2); no fetch from the i29 yet. The remote log is tested in a container (T178).

- Logs: `logd` remote syslog (UDP or TCP) to the Synology Log Center. The fields are in `/pro/` (`log_ip`, `log_port`, `log_proto`), and a listener gets the lines; not tried on the i29 ([how to](../guides/NAS_BACKUP.md#the-logs-on-the-nas)).
- Config: **decided and written:** the NAS fetches the settings over SSH with a key that can run only `i29-cfgexport`, and keeps them encrypted; the router never pushes ([NAS_BACKUP.md](../guides/NAS_BACKUP.md)). Nothing extra written to flash.

## F6. Guest Wi-Fi with QR code

**State:** in `/pro/` and in the image that runs. On the i29 the settings act (guest network, schedule, `cake`, 2026-12-22, [results](PRO_UI_AUDIT_6.12.md#results-on-the-i29)); no guest has joined and no limit was reached ([trials](FICHE_ESSAIS_I29.md)).

- QR code shown in `/pro/` (the generator exists), on/off schedule (stock Wi-Fi schedules exist), rate limit per client or per SSID (nftables or `tc`; the stock kernel lacked `sch_cake`, 6.12 can have it, size to check).
- Uses the same isolation as F2.

---

## L1. The LEDs, as on main (done 2026-12-18; LEDs checked on the board, HWF §18)

The i29 has two LEDs, white (`green_led`) and blue (`red_led`), both plain GPIOs (`gpio1` pins 3 and 4), already in the
6.12 device tree under their stock names. The SSO shift register of Tenda's device tree is the Intel reference board's
(gphy, dect, voip, lte...): nothing of it is known to be wired on the i29, and U-Boot never touches it.

What was missing: the meaning. On the 4.9 system, `tools/i29-health-guard.sh --led` runs every minute (white solid = all good,
white blinking = no internet, blue solid = no socket at 1 Gb/s, blue blinking = health alert), `--locate` serves the
"find me" of `/pro/`, and `/pro/` switches the LEDs off at night. The 6.12 image had `/pro/` but not the script: "find me"
failed without a word and the LEDs said nothing. Now:

- `pro/stage.sh` puts the same `i29-health-guard.sh` into the image, and marks the image `owrt`;
- `94-i29-health` adds its cron lines: `--led` every minute, the checks every 5 minutes; OpenWrt's own
  `led-boot`/`led-running` make the white one blink while it starts;
- the cable rule also reads `lan0`/`lan1`, the 6.12 names (`tests/test_leds.py`).

**The health alert (blue blinking, and the webhook of `/pro/`)** now runs on 6.12 too. On an image marked `owrt` the
guard skips what belongs to Tenda's system (its daemons `msgd`/`steerd`, `limitTemperature.sh`, `gPVT`, `ppacmd`, the TX
limits on `wlan0`/`wlan2`, the `ubus.sock` link) and checks instead: `rpcd`, `uhttpd`, `dropbear`, `i29prod` running
(started again if not), `i29-thermal` running, a radio at 95 C (read since image 13, `0025`) or the processor at 115 C (hwmon), the offload engine
`grx500_pae` loaded, low memory, unknown Wi-Fi clients on any interface; same alert flag, same webhook and rate limit (one message per half hour).
An alert that cannot leave, for instance "Uplink: no answer" when the internet is down, waits in memory with its time, five at
most. They leave together at the first full run (every 5 minutes) that reaches the webhook. A message that the server may have
received is not sent again. Tried with OpenWrt 25.12's own `uclient-fetch` (`tests/integration/webhook612_it.sh`), not on the i29.
`tests/test_health612.py` runs the real script in a sandbox, both platforms. Proven in tests and on a virtual machine
(no LED there). On the i29: LEDs HARDWARE TESTED (HWF §18, [former status](../history/STABILITY_STATUS.md) F7); the health alert itself was not re-checked there.

## Order of work

In [the plan](../PLAN.md), nowhere else: what is tried now is in its stages 1 and 2; F1 to F4, F6 to F13 and W12 come after the release.
