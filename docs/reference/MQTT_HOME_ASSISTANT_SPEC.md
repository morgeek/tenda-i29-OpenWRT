# MQTT 5 link to Home Assistant — specification (6.12 image)

**Status: specification approved by the maintainer on 2026-12-17. Implemented on 2026-12-17 (daemon `src/i29-mqttd/`, rpcd methods, `/pro/` page, 6.12 package): proven on a PC against a real Mosquitto broker and ubusd (§11), `i29-mqttd` is in the 6.12 image running on the i29 since 2026-12-20 ([HW_FINDINGS_2026-12-20.md](HW_FINDINGS_2026-12-20.md) §18); it connected to the household broker from there on 2026-12-21, 67 messages, 0 refused (§26). Two defects found on the board, the identity after a restart (D9) and clients left after a removal (D10, §28.2), are fixed on the router since 2026-12-22 (PR #79, §30).** See §13 for what changed from the first draft.
Written on 2026-12-17 from the maintainer's answers (three rounds of questions in the project thread). Proof level of the design below, when written: *read* (repository and Home Assistant documentation); the implementation was then tested as the status line says.

## 1. Decisions of the maintainer (2026-12-17)

| Topic | Decision |
|---|---|
| Target | OpenWrt / Linux **6.12 image only**. Nothing for the Tenda 4.9 system. |
| Broker | Existing **Mosquitto add-on on the Home Assistant machine**. The i29 is a client only. |
| Transport | MQTT **5.0**, TCP **1883** in clear on the LAN, dedicated account. TLS (8883) is a later option. |
| Discovery | **Yes**: the i29 appears by itself in Home Assistant as one device with its entities. |
| Data | System state, temperatures + thermal alert, wired ports (state, speed, throughput, cable drops), Wi-Fi per band and per SSID, per-client presence. |
| Clients | **All** Wi-Fi clients become `device_tracker` entities, **merged with devices Home Assistant already knows** when possible (§5). |
| Events | Yes, sent at once, **each kind can be switched on or off in `/pro/`**. |
| Commands | Yes: LED, reboot, guest Wi-Fi, each radio, disconnect / block a client, config backup. **Each can be switched on or off in `/pro/`**; reboot and block are **off by default**. |
| Firmware update entity | **No.** |
| Form | Separate daemon **`i29-mqttd`**, that can be switched on or off. |
| UI | A *Home Assistant* page in `/pro/`, premium quality, UniFi / Apple style (§9). |

## 1b. The real hardware, and what it means for this daemon

Measured on the maintainer's i29 (details and sources: [`HARDWARE_MAP.md`](HARDWARE_MAP.md), [`../VERIFIED_FACTS.md`](../../VERIFIED_FACTS.md)).

| Part | Real value | Consequence for `i29-mqttd` |
|---|---|---|
| SoC / CPU | Intel GRX350 (GRX500 family), MIPS interAptiv 2 cores × 2 threads, **800 MHz** (OPP 800 / 600 / 150 MHz), big-endian, `musl` soft-float, **no MIPS16** | Build `-march=mips32 -mno-mips16 -msoft-float` (6.12 toolchain). No busy loop: one `poll()` loop, work only on timers and events, target < 1 % CPU on average. |
| RAM | **128 MiB physical** (measured 2026-12-16 by address aliasing; the 256 MiB guess was wrong), 121.7 MiB seen by Linux | Resident memory < 2 MiB; bounded queue (at most 50 events while the broker is away, oldest dropped first; measurements are not queued). |
| Flash | **Winbond W25Q128, 16 MiB SPI NOR**, 64 KiB erase; on 6.12 `/overlay` has about 5.5 MiB free | **Never write to flash in the loop**: counters and queues live in RAM (`/tmp`); only `/etc/config/i29mqtt` is written, and only when the user saves the page. Budget < 100 KiB. |
| Wi-Fi | **One** dual-band Intel WAVE600 chip (WAV654 class, `8086:09d0`) on two PCIe links; 2×2 2.4 GHz + 2×2 5 GHz, firmware gen6b | Two radios in Home Assistant (2.4 and 5 GHz) from one chip; clients and stations come from the 6.12 `hostapd` ubus objects. |
| Temperatures | `wave600` hwmon (radios) and `grx500` hwmon (SoC); `i29-thermal` leaves one antenna per radio from 110 °C on a radio, all of them again below 105 °C, and holds the processor at 150 MHz from 115 °C. Since image 14: Wi-Fi off at 120 °C, restart at 125 °C | Sensors: radio(s) + SoC. The thermal binary sensor is on while a radio is at 105 °C or more; it does not read the state of `i29-thermal`. |
| Ethernet | 2 × GbE: **LAN0 (PoE in, 802.3at)** = `lan0`, **LAN1** = `lan1`, both in `br-lan` on 6.12 (access point, no WAN) | Port names in HA: "LAN0 (PoE)" and "LAN1". The maintainer's i29 is powered over LAN0 (injector): a short link drop there is reported (as the drops of 2026-12-16), but a loss of power can only show afterwards, as a `reboot` event. |
| LEDs / button | green `gpio-451`, red `gpio-452` (active low); reset button `gpio-450` (GPIO1 input `0x16c00104` bit 2); Tenda factory reset after 8 s | The LED switch drives the existing `/pro/` LED setting (both LEDs). The button is not exposed to HA. |
| Watchdogs | 3 hardware watchdogs, `wdt0` armed (30 s) by procd; reset cause in RCU `0x16000014` | The daemon never touches the watchdog. The reset cause, when read by the 6.12 stack, goes into the `reboot` event. |
| Power | PoE 802.3at, 15.74 W max (datasheet) | No power sensor exists on the board: none is published. |

## 2. Architecture

```
 i29 (6.12)                                             HA machine
 ┌───────────────────────────────────────────┐          ┌──────────────────────┐
 │ i29prod  (getFast/getStats, live events)  │          │ Mosquitto add-on     │
 │ rpcd i29pro (LED, guest, radios, backup)  │◄─ubus──┐ │  (1883, ACL)         │
 │ hostapd.* (clients, del_client, ACL)      │        │ │        ▲             │
 │ hwmon wave600 (temperatures)              │        │ │        │ MQTT 3/5    │
 │                                           │        │ │ Home Assistant MQTT  │
 │ i29-mqttd ──libmosquitto (MQTT 5)─────────┼────────┼─┼──►  integration      │
 │   ▲ uci /etc/config/i29mqtt               │        │ └──────────────────────┘
 │   └─ /pro/ "Home Assistant" page (rpcd) ──┘────────┘
 └───────────────────────────────────────────┘
```

- `i29-mqttd` is a small C daemon run by procd, linked to **`libmosquitto-nossl`** (MQTT 5 support: `MOSQ_OPT_PROTOCOL_VERSION = MQTT_PROTOCOL_V5`, `mosquitto_publish_v5`). It **collects nothing itself**: it reads what the stack already measures through ubus, so numbers in Home Assistant, `/pro/` and Prometheus stay the same.
- It is separate from `i29prod` on purpose: a broker outage, a bad packet or a crash of the MQTT side never stops the metrics, the link-drop counter or the health guard. procd restarts it with back-off.
- Home Assistant may talk MQTT 3.1.1 or 5 to the broker: Mosquitto translates, the choice on the i29 side is independent.
- Off by default after install: nothing leaves the router until the user fills the broker form and switches it on.

## 3. Configuration (`/etc/config/i29mqtt`)

```
config mqtt 'main'
	option enabled '0'
	option host ''               # HA machine address, typed in /pro/
	option port '1883'
	option username 'i29'
	option password ''           # never logged, never sent back to the browser
	option client_id ''          # default: <id>, that is i29_<LAN MAC without colons>
	option base_topic 'i29'
	option discovery_prefix 'homeassistant'
	option interval_fast '30'    # seconds, measurements
	option interval_slow '300'   # seconds, slow facts
	option trackers 'all'        # all | allowlist | off
	option consider_home '180'   # seconds before a client is "away"

config events 'events'           # one switch per event kind (§7)
	option client_join '1'
	option client_leave '1'
	option unknown_client '1'
	option link_down '1'
	option link_up '1'
	option thermal '1'
	option reboot '1'
	option gateway_flap '1'

config commands 'commands'       # one switch per command (§8)
	option led '1'
	option guest_wifi '1'
	option radio_24 '1'
	option radio_5 '1'
	option client_disconnect '1'
	option client_block '0'
	option config_backup '1'
	option reboot '0'
```

- File mode `600`, owner root. The password is write-only in the UI (the field shows "set" / "not set").
- **No secret in Git**: tests use a throw-away broker with a generated password.
- Broker side (documented for the user, not automated): one Mosquitto login `i29`, ACL `readwrite i29/#` and `write homeassistant/#` (plus `read homeassistant/status` to see HA restarts).

## 4. Topics and MQTT 5 use

`<id>` = `i29_<LAN MAC without colons>`, stable across reboots and reinstalls.

| Topic | Direction | Retained | Content |
|---|---|---|---|
| `i29/<id>/availability` | out | yes | `online` / `offline` (offline = **Will**, and sent on clean stop) |
| `i29/<id>/state` | out | no | JSON, every `interval_fast` (§6.1-6.4) |
| `i29/<id>/info` | out | yes | JSON, at start and every `interval_slow` |
| `i29/<id>/client/<mac>` | out | yes | `home` / `not_home`; attributes JSON on `.../attr`, `ON` / `OFF` on `.../blocked`, Wi-Fi health on `.../health` (§15). `<mac>` = the 12 digits without colons |
| `i29/<id>/event` | out | no | JSON `{"event_type": "...", ...}` (§7) |
| `i29/<id>/cmd/<name>` | in | no | command payload (§8) |
| `i29/<id>/cmd/<name>/result` | out | no | `{"ok": true}` or `{"ok": false, "error": "..."}` |
| `homeassistant/device/<id>/config` | out | yes | device discovery (all router entities in one payload) |
| `homeassistant/device/<id>_<mac>/config` | out | yes | one per client (§5), with all its entities |
| `homeassistant/status` | in | — | on `online`, republish discovery and current state, at most once a minute (§13) |

MQTT 5 features used (the reason to require 5 rather than 3.1.1):
- **Message expiry interval** on `state` (90 s) and `event` (300 s): a stale value is dropped by the broker instead of being delivered late after an outage.
- **Response topic + correlation data** on commands: if Home Assistant (or a script) sets them, the result goes there when the topic is under `i29/<id>/resp/`; otherwise to `.../result`.
- **Session expiry** 0 (clean) and **reason codes** logged in `/pro/` on refusal (bad password, ACL).
- No user property is sent: the image version is the field `firmware` of `info`.

Retained discovery uses **device discovery** (`homeassistant/device/<id>/config`, one payload with all components, Home Assistant 2024.12 and later), so a firmware update that adds a sensor is one message. Removing the integration in `/pro/` publishes empty retained payloads, which deletes the entities in Home Assistant.

## 5. Wi-Fi clients and merging with known devices

- Each associated client becomes a `device_tracker` with `source_type: router`, state `home` / `not_home`. Attributes: IP, hostname (DHCP lease), SSID, band, RSSI, link rate, connected since.
- `not_home` only after `consider_home` seconds without the client, so a roam between bands or a short drop does not flap.
- **Merging**: each tracker's discovery carries `"device": {"connections": [["mac", "<mac>"]]}`. Home Assistant attaches the entity to an **existing device that already declares the same MAC** (ESPHome, Shelly, many Wi-Fi bulbs and plugs, the router integrations…), and creates a new device only when none matches.
  Honest limits: phones and computers use a **private (random) MAC** per SSID; the HA Companion app does not declare the Wi-Fi MAC. Those clients appear as new devices; the user can then assign the tracker to the right person. `/pro/` shows which clients have a name; it does not know which ones Home Assistant merged.
- `trackers = allowlist` publishes only MACs ticked in `/pro/`; `off` publishes none and removes the old ones.

## 6. Data (sources and names)

### 6.1 Router state (`interval_fast`)
uptime, CPU load %, CPU frequency, free RAM, `/overlay` free space, health flag (from the health guard), gateway latency. Source: `i29prod getFast`.

### 6.2 Temperatures
WAVE600 radios (`wave600` hwmon) and SoC (`grx500` hwmon), `°C`, `device_class: temperature`. Binary sensor *Thermal power limit*: a radio at 105 °C or more. Source: `i29prod` (hwmon). The radios give a temperature since the driver patch `0025` (image 13).

### 6.3 Wired ports (`lan0`, `lan1`)
link up/down (binary sensor, connectivity), negotiated speed, RX/TX throughput (bit/s), cable drops since start. Source: `i29prod` (`ports[].flaps/last_flap/state_sec`, counters).

### 6.4 Wi-Fi
per radio: channel, on/off; number of clients, in all and per band; guest network on/off. Not published: width, transmit power, clients per SSID. Source: `i29pro` rpcd + `hostapd.*` ubus.

### 6.5 Slow facts (`info`, `interval_slow`, retained)
`model`, `firmware` (image version), `mac`, `daemon` (version of `i29-mqttd`), `mem_total_kb`, `overlay_total_kb`, `cpus`, `cpu_max_mhz`. The cause of the last restart is in the `reboot` event. Shown as the Home Assistant device page (`sw_version`, `hw_version`, `configuration_url` = `/pro/`).

Rough entity count for the router itself: about 30 (plus one tracker per client).

## 7. Events

Home Assistant **`event` entity** (MQTT `event` platform) on `i29/<id>/event`, `event_types` as below. Each kind has its own switch in `/pro/`. Most come straight from the live events `i29prod` already records.

| `event_type` | Source | Payload extras |
|---|---|---|
| `client_join` / `client_leave` | `i29prod` `sta_join` / `sta_leave` | `mac`, `host_name`, `ssid`, `band` |
| `unknown_client` | health guard Mini-IDS (MAC not in the known list of `/pro/`) | `mac`, `host_name`, `ssid`, `band` |
| `link_down` / `link_up` | `i29prod` | `port`, `speed_mbps` (`link_up` only), `drops` |
| `thermal` | `i29prod` (hottest radio) | `active`, `temp_c`, `limit_c` |
| `reboot` | first publish after start | `cause` |
| `gateway_flap` | `i29prod` `gw_flap` | `reachable`, `gateway`, `rtt_ms` (when it answers) |

## 8. Commands

| Command | HA entity | Payload | Calls | Default |
|---|---|---|---|---|
| `led` | switch | `ON`/`OFF` | `i29pro haCommand` → `setLed` | on |
| `guest_wifi` | switch | `ON`/`OFF` | `i29pro haCommand` → uci `radio0_1`/`radio1_1` + `wifi reload` | on |
| `radio_24`, `radio_5` | switch | `ON`/`OFF` | `i29pro haCommand` → uci `radio0`/`radio1` + `wifi reload` | on |
| `client_disconnect` | button per tracked client | `PRESS` | `i29pro haCommand` → `kickStation` | on |
| `client_block` | switch per tracked client | `ON`/`OFF` | `i29pro haCommand` → paused MACs (pause / resume) | **off** |
| `config_backup` | button | `PRESS` | `i29pro haCommand` → `i29-cfgbackup save` | on |
| `reboot` | button (`device_class: restart`) | `PRESS` | `i29pro haCommand` → `rebootSystem` | **off** |

Safety rules:
- A command switched off in `/pro/` is **not published in discovery** and is refused if received anyway (`{"ok": false, "error": "disabled"}`).
- At most one command per second; `reboot` at most once per 10 min; a radio cannot be switched off if it would leave **no** radio on.
- An accepted command is in the `/pro/` journal, a refused one in the system log only. MQTT does not say who sent it, so the sender is not recorded.
- Discovery payloads of switches carry `optimistic: false`: the state shown in HA is the one the router reports after applying, not the one requested.

## 9. `/pro/` page "Home Assistant"

Aim: the polish of UniFi Network / Apple settings, consistent with the 2026-12-14 UI audit (no stacked tables on desktop, sub-tabs instead of long pages).

- **Header card**: big status pill (Connected / Connecting / Refused: reason code in plain words / Off), broker address, time since connected, messages sent, last publish, round-trip of a ping message. One master switch.
- **Broker sheet**: address, port, login, password (write-only), client id; *Test connection* button with result in place (no page reload).
- **Sub-tabs, as built**: *Connection* (broker, name), *Devices & data* (all / allowlist / off, tick boxes for the allowlist, intervals, Wi-Fi health), *Events* (one switch per kind), *Controls* (one switch each; reboot and block are off by default) and *Live*.
- **Live view**: the last 20 published topics with a size and a timestamp, collapsible; *Republish discovery* and *Remove from Home Assistant* (with confirmation) buttons.
- Light / dark from the existing theme, mobile layout tested at 390 px, English, French, German and Spanish strings in `i18n.js`.
- Backed by new rpcd methods `getMqtt`, `setMqtt`, `testMqtt`, `mqttAction` (republish / remove), restricted by the existing ACL.

## 10. Size and packaging

- New packages: `libmosquitto-nossl` (OpenWrt "packages" feed) + `i29-mqttd` (`research/kernel-6.12/mqttd/`: Makefile, procd init, default `/etc/config/i29mqtt` with `enabled 0`, mode 600), copied by `port/apply.sh`, in `DEVICE_PACKAGES` of both 6.12 images. Page and rpcd methods in `luci-app-i29-pro`.
- The init script only starts the daemon under procd when `i29mqtt.main.enabled` is 1; otherwise it runs it once so that `/tmp/i29-mqttd.status` says "off" for `/pro/`. `setMqtt` restarts the service.
- Budget: **under 100 KiB on `/overlay`** for the three together, to be measured by the CI like PR 25 (table of package sizes) before merge. RAM target: under 2 MiB resident.

## 11. Tests (before anything reaches the router)

1. **Done**: `make -C src/i29-mqttd check`, unit tests of the core (discovery, state, trackers, events, command checks) under ASan/UBSan. `tests/test_rpcd_mqtt.lua`: rpcd methods (validation, password never returned, command switches re-checked). CI job `mqttd` and `validate`.
2. **Done, on a PC (not Docker)**: `tests/integration/mqttd_it.sh`, real Mosquitto 2.0 with login + ACL and a real ubusd with fake `i29prod`/`i29pro` objects (`tests/integration/mqttd/fake_ubus.c`): connect, Will, retained discovery, `homeassistant/status` republish, commands enabled / disabled / retained, MQTT 5 expiry and response topic, `-T` test, SIGUSR1 / SIGUSR2. Also run under ASan with no report.
3. **Not done**: discovery payloads loaded into a throw-away Home Assistant container; check entity count, device merge by MAC, removal. The household one has shown the entities and the removal ([HWF §28.2, §30](HW_FINDINGS_2026-12-20.md)); checking each of them is U8 in [PATH_TO_THE_GOAL.md](../history/PATH_TO_THE_GOAL.md).
4. **Not written**: a fuzz of the command parser (`tests/fuzz/` holds those of `i29prod` and `i29acme`).
5. **Done**: on the i29 since 2026-12-20, connected to the household broker since 2026-12-21.

## 12. Out of scope (for now)

TLS and client certificates (later option), firmware update from Home Assistant (refused), anything on the Tenda 4.9 system, a bridge to the NAS broker.

## 13. Implementation notes (2026-12-17)

What the code does where the first draft was vague or different:

- **Events are found by comparing snapshots** of `i29prod getFast` and `i29pro haState` every 5 s (no ubus subscription yet), so an event can arrive up to 5 s late. `unknown_client` compares with `/etc/i29pro_known_macs`; `thermal` fires at 105 °C (10 °C under the passive trip).
- **Commands go through one rpcd method, `i29pro haCommand`**, which checks the `/pro/` switches again before acting and writes the `/pro/` journal. HA commands do **not** arm the 60 s config guard of `/pro/`: they are single, small changes.
- **Response topics must be under `i29/<id>/resp/`** (since 2026-12-23): the daemon writes nowhere else because a command asks for it. A reply without a response topic, or with another one, goes to `<command topic>/result`.
- **Home Assistant's `online`** republishes everything at once the first time; those that follow within a minute are served together at its end. A retained `online` is ignored.
- Commands are subscribed with *no local* and *retain as published*; a retained or empty command is ignored, so a stale retained `reboot` can never fire at connect.
- While the broker is unreachable, up to 50 events wait in memory (with their 5 min expiry); measurements are not queued.
- Daemon options: `-T` tests a broker and prints JSON (used by *Test connection*, password passed in a file of mode 600, deleted after); SIGUSR2 republishes discovery; SIGUSR1 removes every entity from HA and stops; `-s` sets the status file read by `/pro/` (default `/tmp/i29-mqttd.status`).
- **Identity**: `i29_<address of br-lan>`, never a made-up one. At boot the daemon waits, looking once per second, until `br-lan` has a carrier and an address; `/pro/` shows "waiting for the address of br-lan" meanwhile. Events of that moment are dropped.
- **Removal (SIGUSR1)** also covers the clients announced by an earlier run: the daemon first reads its own retained topics `i29/<id>/client/+` (its login may not read `homeassistant/`), which adds about 1 to 2 s. Without a broker link nothing is removed, and the log says so.
- The first connection is blocking (at most the TCP timeout); later reconnects use libmosquitto back-off.

## 14. On the stock Tenda system (maintainer decision, 2026-12-18)

*(This section is about Tenda's 4.9 system, legacy since 2026-12-21. Its scripts are on the branch [`legacy`](https://github.com/morgeek/tenda-i29-OpenWRT/tree/legacy).)* The maintainer chose to run the link on it too (Tenda's 4.9 kernel with the Pro stack), so that Home
Assistant gets the router before the 6.12 image boots. Same source, same `/pro/` page and rpcd methods (they already
handle both systems):

- `tools/build_mqttd_stock.sh` builds **one static binary** with the OpenWrt 19.07.1 SDK (musl 1.1.24, zero MIPS16,
  checked on every symbol of libc too): libmosquitto 2.0.23 without TLS or threads, json-c, libubox, libubus and libuci are
  linked in, so it needs no library of the router. CI job `build-i29-mqttd-stock`, artifact `i29-mqttd-stock-mips_mips32`.
- `config_backup` has no backend on the stock system (`i29-cfgbackup` is 6.12 only): the command answers
  `{"ok": false, "error": "no settings backup on this image"}`.
- **Part of the Pro stack** (maintainer, 2026-12-18): `i29-mqttd_<ver>_mips_mips32.ipk` (binary + init script, no config
  file so that an upgrade never erases the user's settings) is built with the Pro packages and goes into the upgrade
  bundle; `deploy_pro_stack.sh` installs `bin/i29-mqttd` when present, and `overlay_guard.sh` counts it. MIPS build of
  2026-12-18: 277,036 B uncompressed, static, no MIPS16.
- While the serial console does not work, the link runs **in RAM only** (`tools/ram_trial.sh` block 7,
  [NO_UART_TESTS.md test 8](../history/NO_UART_TESTS.md#test-8-mqtt-link-to-home-assistant-in-ram)); a restart removes it.


## 15. Wi-Fi health of each device (maintainer request, 2026-12-19)

The maintainer asked for the Wi-Fi health of each device in Home Assistant, with an alert possible for fragile
devices (one lamp sits around -89 dBm on 2.4 GHz). It is part of `i29-mqttd`, **off by default**, switched on and
tuned in `/pro/` (Home Assistant → Devices → "Wi-Fi health of each device").

- **Source**: nothing new runs on the router. `i29prod getFast` already lists each station with `signal` and
  `connected_sec`; on the stock system it reads them from `iw dev <if> station dump` (hostapd's `ALL_STA` is refused
  there). Nothing is written to hostapd or the Wi-Fi driver.
- **Configuration**:

```
config health 'health'
	option enabled '0'
	option weak_rssi '-80'       # dBm, -95..-50: below it for 3 readings in a row = weak signal; clears 3 dB above
	option reconnect_limit '6'   # 2..16 reconnections in 24 h = a problem
```

- **Entities** added to each tracked device (only devices that have a `device_tracker`, so `trackers` applies),
  all reading the retained JSON `i29/<id>/client/<mac>/health`:

| Entity | Kind | Value |
|---|---|---|
| Wi-Fi signal | sensor, `signal_strength`, dBm | `rssi` (unknown while away) |
| Wi-Fi band | sensor, diagnostic | `band` |
| Wi-Fi reconnections (24 h) | sensor, diagnostic | `reconnects_24h` |
| Wi-Fi last seen | sensor, `timestamp`, diagnostic | `last_seen` (UTC) |
| Wi-Fi problem | binary_sensor, `problem` | on when `problem` is not empty: `weak_signal`, `reconnects` or both |

  The router device gets **Wi-Fi devices with a problem** (`wifi_problems` in the state), for one alert on all of them.
- **Reconnection**: the device leaves the station list and comes back within 10 minutes with a new connection, or its
  `connected_sec` restarts between two readings (one every 5 s). A reading missed while `connected_sec` went on is not
  counted; a return after more than 10 minutes is a return home, not a reconnection. The last 16 are kept per device.
- **Traffic**: the health message is retained and sent at the state period only when something moved (2 dB of signal,
  a reconnection, the problem) or every `interval_slow`, so a stable house sends about one message per device every
  5 minutes.
- **Switching off** publishes the device discoveries with each health component reduced to `{"platform": ...}` (Home
  Assistant removes the entity) and clears the retained health topics.
- `/pro/` shows a "Weak signal" / "N reconnections" chip beside each device with a problem (from the status file).
- **Cost** (host build, x86-64): +3.9 KB of code, +20 KB of static memory (128 devices × reconnection ring). MIPS
  static build: the CI job `build-i29-mqttd-stock`, on the branch `legacy`.

Example automation (Home Assistant):

```yaml
alias: Lampe, Wi-Fi fragile
triggers:
  - trigger: state
    entity_id: binary_sensor.lampe_wi_fi_problem
    to: "on"
    for: { minutes: 10 }
actions:
  - action: notify.notify
    data:
      message: >-
        Lampe : {{ state_attr('binary_sensor.lampe_wi_fi_problem', 'problem') }},
        signal {{ state_attr('binary_sensor.lampe_wi_fi_problem', 'rssi') }} dBm,
        {{ state_attr('binary_sensor.lampe_wi_fi_problem', 'reconnects_24h') }} reconnexions en 24 h.
```
