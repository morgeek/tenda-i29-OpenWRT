# Comparison — Factory Tenda i29 V1.0 vs Boosted i29 OpenWrt Pro

Measured comparison between the **stock Tenda i29 V1.0 firmware** and the **hardened i29 OpenWrt Pro stack** running live on the same hardware (`128 MiB` RAM, `16 MiB` SPI NOR, Intel/Lantiq GRX350, kernel `4.9.206`).

| Area | Factory Tenda i29 V1.0 | Boosted i29 OpenWrt Pro (Live Verified) | Practical Gain |
|---|---|---|---|
| **Remote Shell & Keys** | Disabled (`#START=50`, unknown root hash) | **Dropbear v2019.78 SSH (`:22`)** (`PasswordAuth=off` verified via `--ssh-key-only`) + `/pro/` SSH-key manager, Telnet disabled (`:23`) | Full encrypted key-only root/SCP control |
| **Web Interface** | Proprietary GoAhead `httpd` (`/goform/ate*`, `/hidden.html`) | **Minified (`170.3 KiB`, `-13.9 %`) 10-View `/pro/` SPA (`EN / FR / DE / ES`) + OpenWrt LuCI 19.07.1 Material** | Full LuCI parity (Status/Network/System), dark/light mode, multilingual UI, **`8–28 ms`** Keep-Alive loads |
| **HTTPS Performance** | HTTP only / legacy vendor UI | **`mbedtls` HTTPS `:443` with ECDSA P-256** (`prime256v1`) | **~3.1× faster** TLS handshakes (`289 ms` cold `/pro/` vs `~925 ms` RSA-2048) |
| **CPU & Network Tuning** | 100 % `mtlk` IRQ on `CPU0`, `188 KiB` TCP buffers | **RPS (`CPU1` only, preserving Core 1 `CPU2`/`cbm_dqm` + `CPU3`/`MPEFW`)** + **`512 KiB`** TCP/socket buffers + **`16` idle AP modules unloaded (`+264 KiB` RAM)** | Offloads RX steering onto `CPU1` (`43.8 %` busy under `-P 4`) & reclaims kernel RAM cleanly |
| **Diagnostics & Telemetry** | Minimal client/SSID list | **Native C `i29prod` v1.1.0 (`14.1 ms` local / `15.6 ms` HTTP `getFast`) + 24 h RAM ring buffer (`1.0 MiB` RSS)** + WAV600 airtime/channel util + GSWIP hardware MAC/Storm panel + short-press Reset button | **~9.6–10.5× faster polling**, zero Lua VM boot per poll, hardware-level switch & RF visibility |
| **Homelab Metrics & Alerts** | None (vendor cloud telemetry only) | **Zero-Lua POSIX `/bin/sh` Prometheus `/cgi-bin/metrics` (`62.8 ms` avg, `42.6 ms` min)** (optional Bearer token) + **11-panel Grafana** + **Home Assistant** + **Health Guard Webhook** | Instant scrapes without Lua CPU spikes & rate-limited push alerts |
| **Vendor Traps & Cloud Bloat** | `ucloud*`, `uhttpd_ap`, `apmng_svr`, `ssdpd`, `ntdd`, `type_identify`, `openlldpd` (~18 sockets), unused `/usr/bin/qos`, **weekly Sunday 03:00 reboot**, **15-min background Wi-Fi scan** | **Disabled / purged**; `schedulereboot`, `iw_scan.sh`, `check_openlldp_process.sh`, and idle `/etc/init.d/qos` removed (preserving Intel `qosd` & `iptv`) | Zero cloud phone-home, zero weekly forced reboots, zero 15-min Wi-Fi latency spikes |
| **Security & Anti-Lockout** | None (no rate-limit, no config rollback) | **`sysctl` hardening + `iptables` SSH/Web rate-limit + 60s `configGuard` + 1-click `.tar.gz` backup + SSH key-only** | Brute-force protection & automatic rollback on misconfiguration |
| **Available RAM** | `~33.3 MiB` (`34,100 KiB`) | **`~36.0–36.2 MiB` (`36,880–37,100 KiB` idle, `35,712 KiB` post-stress)** | `+3.0–3.7 MiB` freed even with full Pro console active |
| **DNS / DHCP / Throughput** | Stock DHCP/DNS client only | **`dnsmasq 2.80`**, **`https-dns-proxy` (DoH)**, **`iperf3 3.7`** pre-installed | Ready for DoH or primary-router mode; **`387.6 Mbps`** router-terminated `-P 4` UL |
| **Multi-SSID & VLAN 802.1Q** | Basic vendor UI | **Multi-SSID/VLAN slot table + `/pro/` Guest/IoT Wizard (60s guard)** + CLI helper (`setup_guest_iot_ssid.sh`) | Safe IoT/Guest network isolation without touching primary SSIDs |
| **Wi-Fi 6 & Intel PPA** | `mtlk.ko` (5G `160 MHz` + 2.4G) + PPA/MPEFW | **100 % preserved** (`LAN/WAN Acceleration: enabled`, `2048/2048`, `0` collisions) + FR channels `1..13` | Zero performance regression |
| **Flash `/overlay` Space** | `2.7 MiB` free (on `3.0 MiB` JFFS2) | `~1.41 MiB` (`1,444 KiB`) free live (`~3.53 MiB` free when built into SquashFS via `build_pro_firmware.py`) | Clean room for keys, backups & custom scripts |

---

## Live Stress-Test & Benchmark Results (`Boosted Pro Stack`)

Measured over **802.11ax 5 GHz (80 MHz channel 40, MCS 11, `1200 Mbps` PHY, `-35` to `-47 dBm`)** from an Apple Silicon Wi-Fi 6 client to the live hardened router running `harden_pro.sh --ssh-key-only`, `/usr/bin/qos` disabled, `rps_cpus=2` (`CPU1`), and ECDSA P-256 TLS.

> **Architecture note:** `iperf3` terminating directly on the router exercises **750 MHz MIPS user-space socket I/O + kernel TCP stack + WAV600 Wi-Fi 6 driver encryption + RPS**. Bridged `wlan <-> eth1` LAN traffic bypasses user-space entirely via **Intel PPA / `MPEFW` hardware offload** (`2048/2048` entries, `0` collisions) up to Gigabit wire/radio rate.

### Throughput & ICMP Latency

| Test | Direction / Profile | Measured Result | Notes |
|---|---|---|---|
| **TCP Upload (`-P 1`, 10 s)** | Client → Router (1 stream) | **`206.04 Mbps`** sender (`205.88 Mbps` rx) | Single-stream MIPS TCP receive cap |
| **TCP Upload (`-P 4`, 10 s)** | Client → Router (4 streams) | **`387.63 Mbps`** sender (`383.79 Mbps` rx) | **`+88 %` scaling** via RPS (`CPU1` offload) |
| **TCP Download (`-R -P 1`, 10 s)** | Router → Client (1 stream) | **`240.27 Mbps`** sender (`240.05 Mbps` rx) | `320` retransmits |
| **TCP Download (`-R -P 4`, 10 s)** | Router → Client (4 streams) | **`258.55 Mbps`** sender (`258.86 Mbps` rx) | `43` retransmits; MIPS user-space TX ceiling |
| **Idle ICMP (`ping -c 20 -i 0.2`)** | Client ↔ Router (idle) | **`0 %` loss** • `min 2.33` / `avg 11.34` / `max 79.77 ms` | Wi-Fi client power-save wakeups affect max |
| **Loaded ICMP (under `-P 4` UL)** | Client ↔ Router (saturated) | **`0 %` loss** • `min 6.16` / `avg 24.76` / `max 100.31 ms` | Zero packet drops under saturation |

### Per-CPU Utilization, IRQs & Thermal Headroom (`-P 4` 10 s Stress)

| Workload | `CPU0` (`mtlk` IRQ 265) | `CPU1` (RPS `rps_cpus=2`) | `CPU2` (`cbm_dqm` IRQ 33) | `NET_RX` Delta `[0 / 1 / 2]` | `wlan0 gPVT` Temp | `thermal_zone0` Temp |
|---|---|---|---|---|---|---|
| **Idle Baseline** | `~11.7 %` total | — | — | — | `78 °C` (`raw 948`) | `87.76 °C` |
| **TCP UL (`-P 4`)** | `76.3 %` (`432` IRQ 265) | **`43.8 %`** | `81.6 %` (`277` IRQ 33) | **`12 / 113 / 127`** | **`79 °C`** (`+1 °C`) | **`90.02 °C`** (`+2.26 °C`) |
| **TCP DL (`-R -P 4`)** | `21.7 %` (`402` IRQ 265) | **`40.0 %`** | `69.2 %` (`4069` IRQ 33) | **`0 / 103 / 113`** | **`79 °C`** | **`90.02 °C`** |

- **`CPU1` handles nearly half of all `NET_RX` work (`113` of `252` in UL, `103` of `216` in DL)**, offloading receive steering off `CPU0` while keeping `Core 1` (`CPU2` + `CPU3`/`MPEFW`) uncontended (`CPU2` retains `~18–31 %` headroom).
- **Zero thermal throttling:** `wlan0` RF stayed at `79 °C` (well below the `95 °C` alert threshold and `110 °C` `limitTemperature.sh` throttle), and PPA remained `enabled` (`2048/2048`, `0` collisions) post-stress.

### Web Console (`/pro/`) & RPC Latency (`https://<ROUTER_IP>`)

| Measurement | Timing |
|---|---|
| **Cold HTTPS (`ECDSA P-256`) `/pro/`** | TCP `6.5 ms` • TLS `277.0 ms` • Total **`289.4 ms`** |
| **Keep-Alive HTML `/pro/`** | Total **`191.2 ms`** |
| **Keep-Alive CSS `/pro/style.css`** | Total **`8.1 ms`** (`0 ms` TCP/TLS reuse) |
| **Keep-Alive JS `/pro/app.js`** | Total **`30.0 ms`** (`0 ms` TCP/TLS reuse) |
| **Native C `i29prod` v1.1.0 `getFast` (local `ubus` / HTTP `/ubus`)** | **`14.13 ms`** local (`13.29 ms` min) • **`15.57–16.64 ms`** HTTP (`13.92 ms` min) |
| **Native C `i29prod` `getHistory` (`2,880 × 30 s` 24 h ring buffer)** | **`8.07–8.99 ms`** HTTP (`/ubus`, `7.36 ms` min) |
| **Zero-Lua `/cgi-bin/metrics` (Bearer `200`, `18.6 KiB` w/ WAV600)** | **`44.66–62.80 ms`** (`42.55 ms` min) |
| **Lua `i29pro` `getFastStatus` / `getStatus` (baseline fallback)** | **`148.70–151.48 ms`** local • **`159.34 ms`** HTTP |
