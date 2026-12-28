# The plan

The goal, the order, and **the only list of open work**. State: 2026-12-27. What runs and what is proven: [`STATUS.md`](STATUS.md). What an agent takes next: [`AGENT_NEXT.md`](AGENT_NEXT.md).

## The goal

One image that replaces the whole system of the i29 V1.0 by Linux 6.12 (OpenWrt 25.12), **better than the i29 as Tenda sells it** (maintainer, 2026-12-24), that others can install. The i29 is an access point; a router mode may come after the release (F12).

**Eight objectives.** Each one is reached when its measure is read on the i29; a simulation closes nothing. The first seven are for image 17, the eighth comes after it. One that is not reached is written in [`STATUS.md`](STATUS.md) as a limit, with its reason, and only the maintainer accepts it.

| # | Objective | Reached when | Today | Lines |
|---|---|---|---|---|
| **1** | **The network never stops** | On one image: three times 24 h, 12 h of traffic, 100 restarts of the Wi-Fi chip. No stop, no crash of the Wi-Fi firmware, no memory that grows (R5, R8, R11, R12) | 24 h on image 14 with one crash (D15, since corrected). 24 h on image 15 without one, `right_auto` on for 20 h of them (§50). The stop of 2026-12-23 is not explained (D14) | S4, N1, W13, W1, W2 |
| **2** | **It always comes back, with its settings** | 30 cold starts, the button at power-on, a factory reset, a restore from a file and from the NAS (R1, R3) | Three failed starts lead to the rescue system: proven. The rest: never tried | G1, G2, G6, A12, U7, A43 |
| **3** | **The cables at the speed of the sockets, without the processor** | By itself after each start: 900 Mb/s each way, no second below 800, less than 1 % of UDP lost at 600 Mb/s | **Image 16 (`offload/0004`, §55): `min 850.7 / avg 931.1 / max 956.4 Mb/s`, `0 s < 800`, UDP `600 Mb/s` `262,604/262,604` (`0.000 %` loss).** Left: night soak + boot default (PR #134) | S16 |
| **4** | **The Wi-Fi as fast as Tenda's, without loss** | A client at 2 m, from the cable: 550 Mb/s on 5 GHz, 140 on 2.4 GHz ([the targets, and the rules](reference/WIFI_LOCAL_DOWNLOAD_6.12.md#what-done-means)). First step: down as fast as up | **Image 18.1 live (`HWF §63–§64`):** `tx_frames=2048` + `q35/q36=2048` + `IRQ47→CPU1` + `T199` + `umt_adaptive=Y`: **`LAN0 → 5 GHz HE80` `461.3 Mb/s` (1s) / `459.7` (4s) / `452.4` (8s)** (`×12.0` vs `38.4` at `32`), phone Google Speed Test (Turin) **`515.9 Mbps` DL / `319.0 Mbps` UL / `12 ms`** (`0.004 %` loss). `HE160` validated as opt-in (`1,297 Mb/s` PHY); **`HE80` (`23 dBm`, no DFS wait) kept as default**. `2.4 GHz HE20`: `66.4 Mb/s` DL | S13, W3, W21 |
| **5** | **Each part of the hardware is under control** (maintainer, 2026-12-25) | It is used and proven, or left out with its reason | **Done on image 15/16 (§52, §55):** `64` clients/band (`E77`), `DE`/`FR` `TPC` (`E66` 1–2), `txpower` (`E73` 2), `G9` ASLR. Left: radar ch `52` (`E66` 3), slow clock (`E19`), `B6` decision | W7, W14, W8, S11, B6 |
| **6** | **Each function of `/pro/` really works** | The list of [what has never run](guides/I29_TRIALS.md#what-has-never-run-there) is empty: it works, or it is corrected or hidden | `E8`, `E11`, `E21`, `E23`, `E24`, `E28`, `E31`–`E34` (`0` failures on 15 & 16) done (§52–§55). Left: `E18`, `E22`, `E26`, `E35`, `E37`, `E47`, `E50` | The lines of [stage 1b](#stage-1b-each-function-once-on-image-15-or-16) |
| **7** | **Others can install it** | A person without us does it with the pages alone. The source and the licences are beside it, no file of Tenda's is in it, and somebody else can build the same bytes (R14) | GitHub and a PC build the same bytes. The [guide](guides/FIRST_FLASH_6.12.md) and the [folder to publish](../research/kernel-6.12/README.md#the-folder-of-a-release) are written, tried by nobody else. No download yet | A16, G7, A15 |
| **8** | **Every function that Tenda's system had, but its cloud and its controller, and the ones wanted from OpenWrt** (maintainer, 2026-12-25): 802.11r, client mode, channel load, RTS threshold; router mode if the memory allows it | Each line of [the comparison](reference/FEATURES_6.12_PLAN.md#compared-with-tendas-system-and-with-openwrt) is proven on the i29, or taken out by the maintainer | In the code, not proven with a real device: F1, F2, F8, the counters, the read-only account. Seen once on the i29 without one: §60 and [the readings](reference/IMAGE17_FIRST_CANDIDATE.md). Missing: F4, F9, F11, W12 | F1, F2, F4, F7, F8, F9, F11, F12, F13, W12 |

## The order

**Before everything: a defect seen on the i29, then D14.** What is new stops with image 16: image 17 must be near a production image (maintainer, 2026-12-25).

| Stage | What it is | It ends when |
|---|---|---|
| **1. Image 15** (`0a441b0`), done | `24 h 03` clean (§50), `E43` both bands (§51), safe live trials (§52), `E11`/`E12`/`E21`/`E23`/`E28` (§53) | **Done** — kept as rollback image |
| **2. [Image 16](#stage-2-image-16)** (`68f444a`), on the i29 on 2026-12-26 from 10:23 to about 16:20 | Linux `6.12.122`, `right_auto` with turns, `64` clients, `copy_prepare=2`, `stats_period=2`, boot guard, reproducible build (§54–§56) | Its readings are done (§55, §57). Its 24 h (`E80`) and its night (`E81`) were cut short by E82: they are done on image 17 |
| **3. [Image 17](#stage-3-image-17)**, **Option A** (2026-12-26): second candidate `d143147` on the i29 on 2026-12-27 | In `dev`: T200, T202 (+9.7 MB read), T203, T205 to T216. Second candidate `d143147` verified live (`0` failures, `apk update` OK, `/pro/` checked on phone, `E76` 20m PASS, `7/7` `T199` soak running since `09:11`). **Overtaken on 2026-12-27 by [image 18](#image-18-backlog)**, which holds all of it: `db6d62e` is on the i29 since 23:22 | One night with the switches, then the [long runs](guides/I29_TRIALS.md#the-long-runs), four to five days on one image. A serious defect: another image, and the count starts again |
| **4. The release** | Image 17, its source, its licences, its guides | The [release criteria](STATUS.md#release-criteria) hold, and the maintainer says yes |

### Defaults of image 18, and UI v5

Written by the agent that has the router. T257 to T260 come before UI v5: [the order the maintainer accepted](#image-183).

- **Defaults baked into `i29-net-tune` (`HWF §64`):** `tmu_q35=2048` and `tmu_q36=2048` (`0` `tx_congestion_drop` over `2.8 GB`, `461.3 Mb/s` local / `515.9 Mbps` phone).
- **Observability without UART:** `rpcd/i29pro` exposes `getStatus().last_reset` (`reason`, `raw`, `boot_mode`, `boot_why` from `grx500-wdt` + `/proc/cmdline`).
- **Radio presets & `HE160` opt-in:** *Portée & Stabilité* (`HE80`, `23 dBm`, default), *Débit max* (`HE160`, DFS `60 s` / `20 dBm` ETSI tooltip), *Eco nuit* (`i29-cpu-schedule`).
- **UI v5 (`11 → 7` tabs, approved by maintainer 2026-12-27):** `Vue d'ensemble` · `Clients` · `Wi-Fi` (*Réseaux* / *Radio & RF* / *Roaming & Perf* / *Accès*, incl. RADIUS/Client Limit/Client Bridge) · `Réseau` (*Mode & WAN* / *LAN, DNS & VLAN* / *Pare-feu* / *Routage & Flux*) · `Diagnostic` (*Tests* / *Journaux* / *Processus*) · `Système` (*Matériel* / *Maintenance* / ***Home Assistant***) · `Sécurité` (incl. Auto Sign-Out) + `Cmd+K` quick jump + `#tab/subtab` deep URLs + collapsible expert cards.
- **Physical LEDs:** white (`green_led` `sysfs`) and blue (`red_led` `sysfs`), already labeled *White/Blue* in `/pro/` (`i18n.js`).
- **Still open for `Image 19` / `v1.0.0` (all flashable via `sysupgrade`, no UART needed):** **patch `0063`** (`phy0-ap1` TX path — capture live TX `subif` / `tcpdump` before modifying `wave600_vif_subif()`, do not guess `DW0` bits; `0062` already fixed RX `rx_unknown_sender=0` on `image18.3`), **IoT Local-Only toggle** (**implemented in `rpcd/i29pro` + `/pro/` UI** via `local_only` / `local_if` in `table bridge i29_guest_iso` allowing ARP/DHCP/RFC1918/multicast/link-local while blocking public Internet destinations; Router/VLAN `iot` zone follows `F12`), `72 h–7 d` soak with `tx_frames=2048` + `q35/q36=2048`, live `F12` Router Mode bench (`grx500_pae` NAT, PPPoE, static DHCP leases), `datapath/0025` `step 3` `ret=0` investigation (keeping `pd_bad=5` fail-closed), clean `no_cache=true` reproducible `v1.0.0` build + tag.

- **An acceleration is on by default once its trial has passed,** one at a time, never before.
- Nothing restarts, reloads or cuts the Wi-Fi during a watch.
- `main` takes a newer image than trial 12 once D14 is explained.

## What is left

One line for each piece of work, in one place. A line leaves this page when its proof is in the [hardware log](reference/HW_FINDINGS_2026-12-20.md) or in the CI. **Do not start a second list elsewhere.**

- **P0** blocks everything, **P1** is needed by an objective, **P2** is comfort, **P3** is optional.
- **E** numbers: the commands and what must be seen, in [`I29_TRIALS.md`](guides/I29_TRIALS.md). The ones that need a phone are also in French: [`FICHE_ESSAIS_I29.md`](guides/FICHE_ESSAIS_I29.md).
- Everything on the i29 needs the maintainer's word first, and the maintainer beside it if the network is cut.
- What the lines went through until 2026-12-25: the [former list](history/PATH_TO_THE_GOAL.md). The numbers are the same.

### Stage 1a: image 15, what image 16 waits for

In this order.

| ID | Prio | What is left | Trial |
|---|---|---|---|
| N1 | P0 | 24 h with every switch off, a whole night in them, without a crash and without a stop. Image 14 did its 24 h with one crash (§43). **Image 15 reached `24 h 01` with `0` crashes and `0` kernel warnings** (`right_auto=on` ~20 h, §51); run cleanly with all switches off on image 16/17 (E2) | E2 |
| W13 | P0 | **D15:** the i29 no longer announces what stopped the firmware (`0036`, read in §44). Left: a video call during an upload, on each band | E67 |
| S4 | P0 | **D14, the network stop:** at level 0 nothing piles up in the switch over 24 h (§43). Left: a day at `short_path` 3 with somebody near the i29, `used` read every hour | [Page](reference/NETWORK_STOP_2026-12-23.md#on-the-i29-in-this-order), E7 |
| S13, W3 | P1 | **D13, slow downloads on both bands:** E4 (§48) and **E43 on both bands** (§51) are done: `too_old` inside the chip is `67–92 %` of `lost` and `Δmpdu÷Δppdu = 9.8–11.5` (`numOfAllocatedTxHds=32`). Next: E82 (`tx_frames`, image 16) and E4 with BBR | E4, E43 |
| W15 | P2 | The phone far away: the "before" is in §44, the "after" is missing | E69 |

### Stage 1b: each function once, on image 15 or 16

What needs a phone is on the French sheet. An hour or two at a time, in any order, but one at a time.

| ID | Prio | What is left | Trial |
|---|---|---|---|
| W1 | P0 | **D11:** ~~a restart of the Wi-Fi chip in the middle of a reload~~ **Done (§53):** `3/3` alone + `10/10` with concurrent `wifi reload`, `2.4–3.1 s`, `0` lost networks, `0` warnings; `A28` confirmed (`-89` buffers across 13 recoveries, `~6.8`/round) | E12 |
| W2 | P0 | **D7:** seen once, cannot be provoked. A scan, clients pinged before and after each restart of the Wi-Fi; if it comes back, [what to read](STATUS.md#if-d7-comes-back). Closed if the long runs pass without it | E10 |
| W7 | P1 | **Parts 1–2 done (§52):** `DE`/`FR` `TPC` applied cleanly, scan cut short recovered on ch `36`. Left: part 3 (radar ch `52`, maintainer word + `J1`). `/pro/` can open the country once decided | E66 |
| W14 | P1 | **Part 2 done (§52):** `txpower fixed 800 → auto` dropped client RSSI `-34 → -41 → -34 dBm`. Left: scan during an active call | E73 |
| S11 | P1 | **Clock check DONE (`image17-rc1`, 2026-12-26):** `current_clocksource=gptc-timer` (`available=gptc-timer`), all 4 per-CPU clockevents on fixed `200 MHz` GPTC — `R4K timer is unstable` is a harmless notifier for the unused R4K counter. Left: 1 h soak at slow clock under traffic + **scheduled Eco mode (`150–800 MHz`) with throughput guard** (maintainer, 2026-12-26) | E19 |
| S0, S8, S4b | P1 | The matrix of speeds against Tenda's figures, and the load spread over the processors: one phone lost 7 % over the Wi-Fi ([checks](reference/PACKET_STEERING_6.12.md#checks-on-the-i29)) | E5 |
| S2 | P1 | **Decided: GRO off.** It brings 60 to 70 % when the i29 itself downloads (T231), and costs 5 to 6 % from the cable to a Wi-Fi 6 client (T236). **Done (§52):** `GRO=off` cuts `poll` `-11.6 %` and `rx_stack` `-20.5 %` (`cpu0` `98 → 93 %`, `398.4 Mb/s`). Combo with `prefetch`+`short_sync`+`csum=2`: `cpu0` `76 %`, `poll` `-30.2 %` | E13 |
| W5, W6 | P1 | Guest/IoT networks with real devices (ESP/phone): DHCP, isolation on one band and between the bands, tagged VLAN, and `right_auto` / discovery policy ([status](guides/OPENWRT_PACKAGES_AND_ROUTER.md#5-vlan--iot-isolation-status-f2-f6-w5-w6)) | E21, E22, E45 |
| W9 | P1 | **Done for SSDP/UDP (§52):** SSDP `5/5`, mcast `97/100` (`ooo=0`), bcast `50/50` (`ooo=0`). Left: address renewal check | E5, E20, E36 |
| W10 | P1 | WPA2 and WPA3: counts of association, renewal of the group key | E6 |
| U1 | P1 | `/pro/`: **tested in §52–§53:** `E8`, `E11` (`lan1` `100f`/`auto`), `E21` (guest AP on/off), `E23` (Multi-PSK file/clear), `E24`, `E28`, `E31`, `E32`, `E33`, `E34` (`read` + `write`, `0` failures). Left: `E18`, `E22`, `E26`, `E35`, `E37`, `E47`, `E50` | E11, E18, E21 to E37, E47, E50 |
| N6 | P1 | **Done (§52, §53):** 6th wrong `/ubus` login returns `-32004`, other IP unaffected (`E27`); full TOTP 2FA lifecycle including replay refusal (`E28`). Left: real browser/app check | E27, E28 |
| B4, B5 | P1 | Wi-Fi schedule and second factor after a power cut | E49 |
| A3 | P1 | A network that is not on the air: who says it? | E16 |
| U6, B8 | P1 | **Refusals done (§52):** radar ch `100` and `HE160` refused. The raw image is refused with `-n`, accepted without it (§55): done | E46 |
| U5, U8, U10 | P1 | **Done (§52):** webhook `POST /hook` received (`E29`, chunked JSON), `haCommand` `led` + `config_backup` (`E30`), `cake` `20 Mbit` capped `63.5 → 15.7 → 82.2 Mb/s` (`E25`). Left: HA old topics cleanup, remaining HA commands | E29, E30, E25 |
| S7 | P2 | **Done (§52):** `rx_csum` `946,945` frames (`0` unverified/missed/false alarm), `rx_prefetch` `rx_copy` `-36..38 %`, `tx_short_sync` `-10..12 %`, `free_jumbo=1023` unchanged. Left: `lan0` detour | E15 |
| S14 | P2 | `shortcut` 1 between the cables: 583 to 654 Mb/s instead of 341 to 400 (§45). `right_auto` does better; this one serves when it steps aside, with a guest network. Left: an hour, then a night. Mode 2 waits for D14 | E68 |

### Stage 2: image 16

| ID | Prio | What is left | Trial |
|---|---|---|---|
| T184, A10 | P1 | **First of all: Linux 6.12.122** in place of 6.12.112, so that image 17 does not change its kernel. The readings are done, no warning (§55). Left: 24 h | E80 |
| S16 | P1 | `right_auto` without its 5 s of listening: the addresses leave the table [in turns](reference/HW_BRIDGE_OFFLOAD_6.12.md#the-turns) (T186). 85 s TCP without a dip (`min 850.7`, `avg 931.1 Mb/s`, `0 s < 800`) + UDP `600 Mb/s` `262,604/262,604` (`0.000 %` loss, §55). Left: a night. Then on by default | E81 |
| W21 | P1 | **Full speed on both bands:** with `tx_frames` (`0025`), a restart of the Wi-Fi chip froze the i29 twice (§54, §59), at step 4, where the buffers go back. T219, in `dev`, returns them by a port of the processor: not tried. Left before E82: the 41 buffers lost at the second restart (**T228**). `tx_frames` stays at 0 | E82 |
| W19 | P1 | **Initial reading passed (§55):** `stats_period=2` updates live RSSI every `2 s`, `0` errors. In **PR 134 (T199)**, after a night. The count of failed frames that comes with it is wrong (W23): `/pro/` hides it in its list, not in the page of one device | E79 |
| W8, A8 | P1 | **Verified (§55):** `64` clients/band reported on both radios, `mgmt full=0 lost=0 unknown=0`. Left: night soak | E77 |
| A43, A44 | P1 | **Verified (§55):** `i29-confirm: boot confirmed`, `0` unconfirmed, `copy 32` | E83 |
| T163 | P2 | Band steering, **after W19**: the thresholds that `/pro/` now proposes (-60 dBm to invite from 2.4 to 5 GHz, -85 for "weak") were chosen with a signal that did not move (§43): a night with one that does. The texts, the values and 802.11v are corrected ([T197](reference/STEERING_6.12.md#how-pro-drives-it)) | E79 |
| W16, W17 | P2 | Sleeping devices (`0044`, `cmd 0x0451`): `0` disassoc in early reading (§55), `8/8` concurrent temp reads OK. **`4 h 45` count: `0` removals** (§57). **Phone screen-off `20 min 31 s` (2026-12-27): PASS** — all `15` clients stayed continuously connected (`+1,231 s`, `0` deauth/disassoc) | E76 |
| W18, A21, A24, A25 | P2 | Beacons and small faults of the driver (`0049` to `0052`): a day without an error | E2 |
| S15 | P2 | `copy_prepare`, off. `+8.4 %` (`427.3 Mb/s`, `rx_copy -49.8 %`) on top of the switches of T199, `100 MB SHA-256` exact match (§55). Left: ten minutes, no damaged frame | E78 |
| G9 | P2 | Programs at a random address: pre-T181 baseline recorded on image 15 (§51); **on image 16 the three programs start at a random address (§55): done** | — |
| U4, U9, C2 | P2 | One look at `/pro/`: the time zone button then Save, the 802.11k neighbours, the question before a factory reset (answer "no") | By hand |

**Last of all on image 16, with the maintainer beside it and `J1` connected:**

| ID | Prio | What is left | Trial |
|---|---|---|---|
| G6 | P1 | The button held at power-on leads to the rescue system | E48 |
| U7 | P1 | The key of the NAS on the i29, one fetch, then one restore ([how](guides/NAS_BACKUP.md)) | E31, E8, E71, E72 |
| A12, C1 | P1 | The factory reset, and the first sign-in on a system without settings. The image must hold the Wi-Fi files ([before](guides/I29_TRIALS.md#to-install-an-image)): image 15 does (§44) | E70 |

### Stage 3: image 17

| ID | Prio | What is left | Trial |
|---|---|---|---|
| G1, G2 | P1 | Three cold starts and an hour of use, then 30 cold starts, one power cut each | E63 |
| G3, G4 | P1 | The other long runs: three times 24 h, 12 h of traffic, 100 restarts of the Wi-Fi chip, an hour with everything loaded, 15 devices on 5 GHz | E60 to E62, E64, E65 |

### Without the router

For the agents, in this order, one branch at a time ([how](AGENT_NEXT.md)).

Written on 2026-12-26 after the readings of the first candidate of image 17. **They are prepared in draft pull requests and not merged before image 17 has passed**, but for T228 and T230: each new image starts the long runs again.

| ID | Prio | What is left | Done when |
|---|---|---|---|
| T228 | P0 | **The 41 buffers lost at the second restart of E82** (W21). T224 (PR 159) counts what the switch refuses, and shows that the place in the ring is read right. `-71` comes from step 3: too many frames counted as out, or one of the ring that is in the list of the free ones already ([where to begin](AGENT_NEXT.md#your-next-task)) | The fake firmware provokes `-71` in the same way, the cause is written, no buffer is lost in 100 restarts there |
| T230 | P1 | **The night of image 17 in one script** (E81), run on the i29 and outliving the SSH session: it puts the seven switches of T199 on, writes the lines of `run_log.sh`, puts everything back at the first `APP_FATAL`, `RECOVERY`, kernel warning, or a network that no longer passes anything for 60 s (D14: with both links up), and in the morning. Before the switches, a minute of `rx_csum` in mode 1, the only one that counts `missed` and `false_alarm` (HWF §61, **T235**, merged PR 168): one of them, and there is no night. **Running on `d143147` since 09:11 Paris (2026-12-27, `good=24,867 bad=0`).** Never `tx_frames`, `short_path` or `shortcut`; no restart of the i29 by itself | Running |
| W23 | P2 | **The failed frames of a device are wrong with `stats_period`:** `tx_failed` (`0029`) adds the frames that grew too old in the chip, thousands an hour for a device that does nothing. **Written:** `0057`, T225, PR 161, in `image17-rc2` | A device that does nothing keeps 0 on the i29 |
| T232 | P2 | **Two bands with one name and different kinds of WPA:** a Wi-Fi 6 client is cut when it changes band ([T231](reference/HARDWARE_MAX_6.12.md)). `/pro/` warns on the page of the networks (noting legacy 2.4 GHz IoT devices), and proposes matching modes. **Draft PR 171** (CI green, for image 18) | Merged after image 17 |
| W24 | P2 | **A scan finds one network only.** Read on 2026-12-26 (T226, PR 162): the answers to our probes come in, no beacon does. Next, T229: what Intel's driver sends at the start of a scan and ours does not. Without neighbours, no automatic channel (F4) and no channel load of use (F11) | The simulated radio has three neighbours, and the scan gives three |
| T240 | P0 | **D16 diagnostics (`datapath/0028`, PR 172):** promote `dev_dbg_ratelimited` on `rx_unknown_sender` to `dev_warn_ratelimited` printing full `pmac[0..7]` plus `dw0`/`dw1` (no `dynamic_debug` in the trimmed kernel). Keeps isolation untouched | Live capture of `pmac[4..5]` on `radio0` with `phy0-ap1` |

### Image 18 backlog

Prioritized from `image17-rc2` live testing (2026-12-27: `5 GHz` speedtest `234.2 / 49.2 Mbps` / `19 ms`, `D16` multi-SSID trial, hardware/RSS telemetry). **Nothing here enters image 17.**

| # | ID | Prio | What | Target |
|---|---|---|---|---|
| 1 | **D16**, T240 | P0 | Capture exact `pmac[4..5]` + `dw0`/`dw1` via **`datapath/0028` (PR 172)** — primary suspect from stock `dmesg_60s.txt`: missing `ep_bit` (`0x0800`) on `radio0` (`wlan0.1 subifid=2048` vs `wlan2.1 subifid=0`) → fix `0002` `wave600_vif_rx_match()` + extend `mock/` with `radio0` `sid=128..191`/`ep=8` → re-enable `phy0-ap1` and run `E45` | Multi-SSID works on both bands without weakening guest isolation |
| 2 | **E82**, **D13**, T237, T228 | P0/P1 | Merge **`datapath/0027` (PR 169)** quiescing `UMT` + `DQM4` before stopping the chip; resolve `-71` (`T228`, 100 clean restarts in `mock/`); then live `tx_frames` ladder `32 → 256 → 2048` with `J1` connected (stock allocates `2048` DMA1-Tx buffers, `tx_ring_size=4096`; `too_old` was `87.3 %` of `lost` on `sid 2`) | Wi-Fi 6 download closes gap toward `550 Mb/s` without freeze or lost buffers |
| 3 | **S17** (`umt_sw`) | P1 | Switch to **hardware UMT (`mcpy`, as stock)** or adaptive polling in `grx500-umt.c` (full file is in the OpenWrt kernel tree, only diff hunks in repo): `CPU2` ran `9,313,832` `IRQ 19` (`23.7×` CPUs `0/1/3`) with `96.3 %` empty `5 kHz` polls (`ticks=9,300,253`, `writes=348,123`), matching **`247` `softnet_stat` drops** on `CPU2` (`0` on `0/1/3`) during the `5 GHz` speedtest | `0` `softnet_stat` drops on `CPU2`, lower idle IRQ load |
| 4 | **F2**, **W5**, **W6** | P1 | `FID-per-VLAN` support in `right_auto` + `table netdev i29_guest_iso` so guest/IoT VLANs stay offloaded and isolated without disabling `right_auto` | Isolated IoT VLAN at full wire rate |
| 5 | **W24**, **F11**, **F4** | P2 | `0058` scan neighbour beacons (`PR 162`; stock scan uses only `0x403`/`0x40b` `216 B`/`0x40c` + stops stat timers), `0059` `dump_survey` exposing already-live `fw_stats` noise/util (`cmd 0x40c`: `radio0` `-82 dBm / 7 %`, `radio1` `-90 dBm / 1 %`), automatic channel at night | `iw survey dump` populated, 3+ neighbours in scan, auto-channel works |
| 6 | RAM & C consolidation | P2 | Measured live `VmRSS`: disable `wpa_supplicant` (`3.37 MB`) in pure AP mode (re-enable only for `W12` client mode); fold `i29-thermal` (`1.40 MB` `ash`), `i29-cfgbackup` (`1.38 MB` `ash`), and `i29-health-guard` into `i29prod` (`~2.5 MB` saved); migrate hot read-only `rpcd/i29pro` Lua endpoints (`8,270` lines, forked per RPC) into `i29prod` | `~6+ MB` free RAM headroom (unlocking `F12` router feasibility) and lower RPC latency |
| 7 | **T232**, UX, hardening, Eco | P2 | Merge **PR 171 (`T232`, draft)** WPA mismatch warning + 1-click align; enable `uhttpd` gzip serving + security headers (`CSP`/`XFO`/`HSTS`); scheduled Eco `cpufreq` (`150–800 MHz` with throughput guard); maintainer's `/pro/` visual tweaks from live phone review | Smaller `/pro/` loads, hardened headers, stable Eco schedule |

### Image 18.3

Accepted by the maintainer on 2026-12-27, 20:24 (Paris): **solidity before new functions**, in this order. It is a place in the plan, **not a word to install or to try anything on the i29**. Each line is prepared in a draft pull request of its own; nothing here enters 18.2. What Tenda's system did and is still missing, then the router mode (F12), come after.

| # | ID | Prio | What | Done when |
|---|---|---|---|---|
| 1 | **T257** (after T228, E82) | P0 | **The buffers lost when the Wi-Fi chip restarts** with `tx_frames` raised. Two restarts of six ended in `-71` on image 18.1, with 5 and 43 buffers lost (HWF §63, on the branch of PR 186); they come back at the next reboot only. Find the cause, not a way around it. Show the count of lost buffers in `/pro/` and let `i29-net-watch` warn before the network slows | 100 restarts in `mock/` with frames in the chip, and the case of `-71` provoked there: none lost. Then the same on the i29, the number of restarts agreed with the maintainer, with the serial console |
| 2 | **T258**, E84 | P1 | **The same speed test for each image**, by a script: a wired server (`iperf3` in Docker on the NAS, or a computer) and one Wi-Fi client that does not move. Cable to 5 GHz, cable to 2.4 GHz, both ways, three runs each, with a ping during the load and the state of every switch (`tx_frames`, T199, `umt_adaptive`). Start from [`local_download.py`](../tools/hwtest/local_download.py) and [`net_bench.sh`](../tools/hwtest/net_bench.sh). Results by MQTT, for a curve in Home Assistant. Started by hand or at a chosen hour, never during a watch. A run with a drop of `lan0` (D12) does not count. No address and no name of a machine in the repository | One table with 18.2 and 18.3 side by side, median and spread, and the curve seen in Home Assistant |
| 3 | **T259** (D13, W21) | P1 | **What is left of the slow downloads.** 32 frames given to the chip were the likely main cause on 5 GHz: 38.4 to 400.7 Mb/s, one run each. Left: confirm it with T258, one switch at a time; measure 2.4 GHz and the upload; explain the gap to the target of 550 and 140 Mb/s; then the queues that drop at a limit of 32 (HWF §63) | The [targets](reference/WIFI_LOCAL_DOWNLOAD_6.12.md#what-done-means), or the cause of the gap written with its proof |
| 4 | **T260** (goal 2) | P1 | **The update from `/pro/`, with a safe way back.** The upload, the check by `sysupgrade -T` and the boot guard exist. Missing: the whole path tried on the i29, from `/pro/` and with the settings kept; a way back to the image before, where three failed starts lead to the rescue system today; and a warning in `/pro/` when the rescue system could not start. Look first at what `/pro/` already checks. The flash has room for one system and the rescue: say what the way back costs before writing it. No change to the guard or the rescue of units already installed (A47) | On the virtual machine: a good image, a refused one, one that does not start, a cut during the writing, a damaged rescue. Then once on the i29, with the maintainer's word |

### For the maintainer

| ID | Prio | To decide |
|---|---|---|
| A47 | P2 | **Decided (2026-12-26, maintainer):** new installations only. Existing installed units keep their current rescue/guard block |
| B6 | P1 | **Decided (2026-12-26, maintainer):** accepted without provoking 120/125 °C on real hardware (VM-proven only); `i29-thermal` active thresholds remain `105/110 °C` (Wi-Fi antennas) and `110/115 °C` (SoC 150 MHz) |
| A30 | P2 | The second addresses `169.254.29.29` and `fe80::29` are the same on every i29, and two on one network clash |

| ID | Prio | To do |
|---|---|---|
| A16, G7 | P1 | **Somebody outside the project installs with the pages alone**: [the guide](guides/FIRST_FLASH_6.12.md), then [the folder of a release](../research/kernel-6.12/README.md#the-folder-of-a-release). Both are written and tried on virtual machines (T192). A binary patch of Tenda's image is not a way out: it spreads its content too ([why](history/FIRMWARE_DISTRIBUTION_SPEC.md)) |
| A15 | P1 | Fork [`mordesku/openwrt-tp-link-ax50`](https://github.com/mordesku/openwrt-tp-link-ax50) on the project's account: the whole build depends on one repository of a third party. Decided on 2026-12-23, still to be made |
| N4 | P1 | D12: the power supply and the heat of the PoE switch, which drops its ports several times a day: 9 times in 22 h 57 on image 15, the other machine too each time (HWF §47, §49) |
| F5 | P2 | The logs sent to the NAS, ten minutes ([how](guides/NAS_BACKUP.md#the-logs-on-the-nas)): a restart no longer erases them. Useful for D14 and D15 |
| O1, O2 | P2 | Send the [patches](upstream/patches/README.md) and the [`usteer` report](upstream/usteer-dialog-token.md) |
| O4 | P3 | Tenda's GPL sources: asked, no answer recorded |

### After the release

Nobody starts one of these before image 17 has passed. **What Tenda's system did and we lack is obligatory, and so are F1, F9, F11 and W12** ([decision](#decisions-in-force)): none of these lines leaves this list without its proof on the i29.

| ID | What | Done when |
|---|---|---|
| F1 | [Roaming between two i29](reference/FEATURES_6.12_PLAN.md#f1-fast-roaming-between-access-points-80211r-k-v), then 802.11r. Between the bands of one i29 it works | Two virtual access points |
| F2 | [Isolated IoT network](reference/FEATURES_6.12_PLAN.md#f2-isolated-iot-network), after W5 and W6. Confirmed for after image 17 (maintainer, 2026-12-25). Still to choose: a filter in the i29 (proposed) or a VLAN | With real devices: Home Assistant and the broker answer, nothing else of the home does |
| F3 | Wi-Fi health of a device: disconnect reasons, a history over days | Tested against a broker |
| F4, F6, F7 | Automatic channel at night (after W7); guest QR code, schedule and limit (after W5); `i29-acme` with mbedTLS 3.6, without which the [fleet](history/FLEET_TLS_PINNING_DESIGN.md) cannot work; SNMP | — |
| F8 | *Connection Watch* that acts, as Tenda's uplink check: Wi-Fi off, or a restart, when neither address answers. Off by default, and never a restart in a loop. Today it only warns ([comparison](reference/FEATURES_6.12_PLAN.md#compared-with-tendas-system-and-with-openwrt)) | On a virtual machine, then a line in `I29_TRIALS.md` |
| W12 | Client mode: the i29 joins another access point. The Wi-Fi driver has no station mode today | Simulated, then a line in `I29_TRIALS.md` |
| F9 | The switches of Tenda's pages that `/pro/` lacks or hides: network mode, WMM, MU-MIMO, OFDMA, air time, RTS threshold; the time set by hand; a read-only account. Each one must act, not only be shown | The same |
| F10 | OpenWrt's packages on the i29: which ones install from its servers, and how to get a kernel module from our build. Then `bpf()`, against the size of the kernel | A page that says what installs, tried in a virtual machine |
| F11 | How busy each channel is, measured by the driver (`dump_survey`) and shown in `/pro/`. The automatic channel (F4) needs it. The firmware can answer: [`0x40c`](reference/TENDA_WIFI_COMMANDS.md#the-35-commands-that-our-driver-did-not-know), [readings](reference/HARDWARE_READINGS_2026-12-22.md#channel-load-noise-interferer) | Simulated, then a line in `I29_TRIALS.md` |
| F12 | Router mode, **deferred past image 17 (maintainer, 2026-12-26):** separate product mode with adapted AP vs Router UI/UX, startup wizard question *"How do you want to use this product?"* (`"Comment souhaitez-vous utiliser ce produit ?"`), and an AP ↔ Router switcher with a disclaimer informing the user of what changes. Memory check remains first (what is free on the i29 with the house connected — `28–29 MB` on `image17-rc1` with `T202` — vs NAT, DHCP, DNS, firewall, connection table) | Design + figures from a virtual machine and from the i29 |
| F13 | ~~WEP and TKIP~~ **Dropped by maintainer (2026-12-26):** obsolete and broken security protocols; not supported | Closed |
| W22 | The Wi-Fi driver looks a client up for each frame that goes through the processors, and waits for the memory (`sync`) once for each place of its table, up to 64 and often twice for a frame that it sends (`wave600_vif_find_sta`, read in the compiled code): compare the address first. What it costs is not measured | `net_bench.sh` before and after, on the i29 |
| W11 | WMM, U-APSD, radio tuning, limits per client or network, RADIUS: a trial for each | On the simulated radios, then a line in `I29_TRIALS.md` |
| S9 | [What the hardware could do next](reference/HARDWARE_READINGS_2026-12-22.md#what-the-hardware-could-do-next): channel load, presence by room, priorities by the chip, beam forming, 160 MHz | Ask before you start one |

## Decisions in force

Taken by the maintainer. The former ones, and those about 4.9: [history](history/ROADMAP.md#decisions-in-force).

- **Linux 6.12 only** (2026-12-21). The 4.9 system is frozen on `legacy`; no i29 is left in service on it, nothing is corrected there.
- **In the end, at least all that Tenda's system did must be there and really work: it is obligatory** (2026-12-25). Shown in `/pro/` or simulated is not enough. The list, with what is missing: [the comparison](reference/FEATURES_6.12_PLAN.md#compared-with-tendas-system-and-with-openwrt).
  The order does not change: image 17 takes corrections only, the missing functions come after it.
- **Tenda's cloud and Tenda's controller are forbidden** (2026-12-25), not only left out.
- **From OpenWrt, wanted as well** (2026-12-25): fast roaming 802.11r (F1), client mode (W12), the measure of how busy the channels are (F11), the RTS threshold (F9).
- **Router mode is wanted if the memory is better managed first** (2026-12-25; until then: access point only, since 2026-12-16). 128 MiB may be too tight: F12 measures before anything is written. LAN/WAN tests do not apply until then.
- **`/pro/` is the page of the product**, not LuCI. Its second factor protects `/pro/` only, not SSH.
- **Several networks per radio are not needed for the first release** (2026-12-23). One guest network is tried all the same, since `/pro/` offers it.
- **One system and a rescue system**, not two systems. When `/overlay` cannot be mounted, the i29 stays up on default settings and says so; it does not go to the rescue.
- **Wi-Fi driver: plan A**, the port's `wave600_wifi` with our patches. [Plan B](history/WIFI_PLAN_B.md) (MaxLinear's driver) and [K6](history/K6_SECOND_KERNEL.md) (a second kernel) are out of the CI; their code stays.
- **`main` holds a test version**, not a release. The first release waits for the release criteria and for the maintainer.
- **An agent installs an image only with the maintainer present and `J1` connected.**
- **The firmware files of Tenda, Intel and MaxLinear are never published, but one** (A13, 2026-12-25): Intel's microcode of the two sockets, `phy11g_ip_BE.bin`, stays in the images, in the rescue system and in the source archive of a release; without it no socket works. [`tools/make_release.py`](../tools/make_release.py) knows it by its checksum and refuses any other. It is not in Git. The Wi-Fi files: each i29 gets its own with `tools/i29_wifi_fw.py`.
- **The repository is public**, and its history is not rewritten.
- **`flow_offloading_hw` stays off**: it takes routed traffic only, and the i29 is a bridge.
