# Comparison — Factory Tenda i29 V1.0 vs Boosted i29 Pro

> **Archived on 2026-12-25.** Nothing here is a task or a state.

> **Scope (2026-12-21):** Tenda's 4.9 system with the Pro stack (branch `legacy`, release v1.0.0), for i29 units still on it. The maintainer stopped all 4.9 development and validation on 2026-12-21; this comparison is retained as a feature reference. The project i29 runs Linux 6.12: [FIRST_FLASH_6.12.md](../guides/FIRST_FLASH_6.12.md), [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Measured comparison between the **stock Tenda i29 V1.0 firmware** and the **hardened i29 Pro stack** running live on the same hardware (`128 MiB` RAM, `16 MiB` SPI NOR, Intel/Lantiq GRX350, kernel `4.9.206`).

| Area | Factory Tenda i29 V1.0 | Boosted i29 Pro (Live Verified) | Practical Gain |
|---|---|---|---|
| **Remote Shell & Keys** | Disabled (`#START=50`, unknown root hash) | **Dropbear v2026.95 SSH (`:22`)** (Ed25519 + ML-KEM-768 / sntrup761 post-quantum KEX, `PasswordAuth=off` via `--ssh-key-only`) + `/pro/` SSH-key manager, Telnet disabled (`:23`) | Modern OpenSSH-compatible encrypted key-only root/SCP control without PQ warnings |
| **Web Interface** | Proprietary GoAhead `httpd` (`/goform/ate*`, `/hidden.html`) | **`esbuild`-Minified 10-View `Morgeek's i29 Pro` PWA (`sw.js` `i29pro-v4.2.3`, mobile off-canvas drawer + labeled stacked tables + `44 px` touch targets, `92/92` RPCs, `1165` keys × 4 langs: `EN/FR/DE/ES`, strict CSP `style-src 'self'`, Live SVG Topology, Top Talkers Airtime, Live C Activity Feed, Guided Wi-Fi Troubleshooter, Explainable Alerts, 2FA TOTP, Audit Trail, UCI Config Drift + Baseline, Multi-AP Fleet, `802.11k` Neighbors + Fleet Auto-Sync, Wi-Fi 6 / 160 MHz Client Audit, RF Grade `A+`–`D` + 1-click CSA, Zero-Drop `nl80211` TX Limit, CPUfreq Profile, Setup Wizard, `.lan` client names, WAV600 HE Inspector, per-client sparklines & CSV export) + OpenWrt LuCI 19.07.1 Material** | Full LuCI + Wi-Fi/LAN + Enterprise controller parity on desktop & mobile, RF Health Score (`0–100`), 3 × 24 h full-width SVG charts, **Desktop & Mobile (`375×812`/`360×800`) Playwright + Lua + Synthetic `.bin` CI verified** |
| **HTTPS Encryption** | HTTP only / legacy vendor UI | **`mbedtls 3.6.8 LTS` native TLS 1.3 (`CHACHA20-POLY1305`) + TLS 1.2 ECDSA P-256 fallback (`uhttpd`)** + **Native `i29acme` RFC 8555 DNS-01 client + Custom PEM Cert Upload (`60 s` Guard)** | **`95.0 ms`** cold `/pro/` (`69.2 ms` TLS 1.3 handshake vs `277 ms` on `2.16` — **~4× faster TLS**) + automated Cloudflare/DuckDNS/deSEC/Webhook cert renewal |
| **CPU & Network Tuning** | 100 % `mtlk` IRQ on `CPU0`, `188 KiB` TCP buffers | **RPS (`CPU1` only, preserving Core 1 `CPU2`/`cbm_dqm` + `CPU3`/`MPEFW`)** + **`512 KiB`** TCP/socket buffers + **`16` idle AP modules unloaded** (of 30 candidates) + **CPUfreq profile (`Performance` / `Balanced 600–800 MHz` / `Eco`)** | Offloads RX steering onto `CPU1` (`43.8 %` busy under `-P 4`), reclaims kernel RAM & lets `CPU0/1` scale cleanly |
| **Diagnostics & Telemetry** | Minimal client/SSID list | **Native C `i29prod` v2.8.0 (`nl80211` 0-fork polling, 3-sensor thermal SoC + RF 2.4G/5G, zero-fork sysfs CPUfreq, VAP BSSID, live PPA/MPEFW `bridge_hw_pct` & session ratio, direct GSWIP `/dev/switch_api/{0,1}` `ioctl()` RMON/link, `AF_NETLINK` IPv6 NDP, Smart Homelab BPF Mini-NDR v2 + `/etc/i29pro_dhcp_allow` + instant webhook push, zero-fork `live_events` feed, `~1 MiB` RSS, `MTLK`/`PPA`/`GSWIP`/`EIP97` auto-caps, Mini-SmokePing GW+WAN, 24 h ring buffer, adaptive idle)** + WAV600 `hostapd_cli` RF/DFS, Evil-Twin & HE/160 MHz audit telemetry + **Guided Wi-Fi Troubleshooter + Remote Syslog + CSV Telemetry Export + Anonymized Diag Export** | **Zero `iw`/`switch_cli` forks in poll loop (`-70 %` vs v1.3.0)**, zero Lua VM boot per poll, hardware & L2 threat visibility |
| **Homelab, Packaging & Alerts** | None (vendor cloud telemetry only) | **Zero-Lua POSIX `/bin/sh` Prometheus `/cgi-bin/metrics` (`44.7 ms`, `401`/`200` Bearer)** + **`/cgi-bin/status.json`** + **Grafana v4 (`16` panels, Multi-AP `$instance`)** + **Home Assistant YAML** + **Webhook / `ntfy.sh` + Browser Alerts** + **Pure-Python `.ipk` / `upgrade.sh` Packager** | Complete homelab/HA observability, mobile push alerts, & 1-command non-destructive upgrades |
| **Vendor Traps & Cloud Bloat** | `ucloud*`, `uhttpd_ap`, `apmng_svr`, `ssdpd`, `ntdd`, `type_identify`, `openlldpd` (~18 sockets), `led_ctl`, `time_check_wifi_cfg`, unused `/usr/bin/qos`, **weekly Sunday 03:00 reboot**, **15-min background Wi-Fi scan** | **Decloudified & disabled/purged**; `schedulereboot`, **`iw_scan.sh` stubbed + zero-write boot/`wifi reload` auto-strip** (and SquashFS `mac80211.sh` neutralized in image builder), `check_openlldp_process.sh`, and idle `/etc/init.d/qos` removed (preserving Intel `qosd`, `iptv`, and local Unix IPC `msgd` + `msgagent` required by `steerd`) | Zero cloud phone-home, zero weekly forced reboots, zero 15-min Wi-Fi latency spikes across reboots |
| **Security & Anti-Lockout** | None (no rate-limit, no config rollback) | **`sysctl` hardening + `iptables` SSH/Web rate-limit + 60s `configGuard` + 1-click `.tar.gz` backup & restore (`restoreBackup`) + Mini-IDS allowlist + Passive C Mini-NDR + L2 `ebtables` Client Pause + RFC 6238 TOTP 2FA + Audit Log + Per-SSID MAC Allow/Deny + SSH key-only** | Brute-force protection, TOTP 2FA, L2 ARP/DHCP threat detection & automatic rollback on misconfiguration |
| **Available RAM** | `~33.3 MiB` (`34,100 KiB`) | **`~37.8–38.5 MiB` (`~38,700–39,448 KiB` live `MemAvailable` post-cold-boot)** | **`+4.5 to +5.2 MiB` freed** even with the full Pro console & `steerd` active |
| **Operating Modes & DNS / DHCP / LAN** | Stock AP bridge / DHCP client only | **Direct `/pro/` AP Bridge ↔ Wi-Fi Router mode switcher (`60 s` Guard + `S09` boot rollback; CI & validation verified — live AP→Router cutover not yet run on hardware)**, optional WAN/LAN VLAN trunk on `eth1`, LAN IPv4 / Gateway / DNS editor + **`dnsmasq 2.90`**, **`https-dns-proxy` (DoH)**, **`iperf3 3.17.1`** | Full AP management & DoH + **`387.6 Mbps`** `-P 4` UL + First-Boot Setup Wizard |
| **Multi-SSID, Radio, MAC & VLAN** | Basic vendor UI | **Direct `/pro/` Primary SSID (`WPA2`/`WPA3`/`Open`, hidden, isolation, `maxassoc`), Radio (`channel`, `VHT20/40/80/160`, novice `% (dBm)` TX power, country), MAC Filter (`allow`/`deny`), Guest/IoT VLAN Wizard, Band Steering (`steerd`), RF Advisor & Wi-Fi Night Schedule (`60 s` Guard)** + `setup_guest_iot_ssid.sh` | Complete Wi-Fi & roaming administration + passive `.lan` client names directly in `/pro/` |
| **Wi-Fi 6 & Intel PPA** | `mtlk.ko` (5G `160 MHz` + 2.4G) + PPA/MPEFW | **100 % preserved** (`LAN/WAN Acceleration: enabled`, live HW flow ratio `hw_ratio_pct`, `Max LAN/WAN 2048/2048`, `0` collisions) + **zero-drop `nl80211` `20/23 dBm` EU/FR TX Limit (`/etc/i29pro_txlimit`) + zero-drop CSA `802.11h` + `802.11v` Steer + `802.11k` Fleet Auto-Sync + FR channels `1..13`** | Legal EU/FR RF levels (`-1–2 °C`), zero client drops & automated roaming |
| **Flash `/overlay` Space** | `2.7 MiB` free (on `3.0 MiB` JFFS2) | `~1.11 MiB` (`~1,132 KiB`) free live (**`~3.46 MiB`** free when built into SquashFS via `build_pro_firmware.py`) | Clean room for keys, backups & custom scripts |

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
| **Cold HTTPS (`TLS 1.3`, `mbedtls 3.6.8` ECDSA P-256) `/pro/`** | TLS **`69.2 ms`** • Total **`95.0 ms`** (`289.4 ms` on legacy `2.16`) |
| **Keep-Alive HTML `/pro/`** | Total **`191.2 ms`** |
| **Keep-Alive CSS `/pro/style.css`** | Total **`8.1 ms`** (`0 ms` TCP/TLS reuse) |
| **Keep-Alive JS `/pro/app.js`** | Total **`30.0 ms`** (`0 ms` TCP/TLS reuse) |
| **Native C `i29prod` v2.0.0 `nl80211` Zero-Fork (fast collect, `0` forks)** | **`27.0 ms` min (`28.5–30.5 ms` avg)** vs `~94–105 ms` in v1.3.0 (**`-70 %`**) |
| **Native C `i29prod` `getHistory` (`2,880 × 30 s` 24 h ring buffer)** | **`8.07–8.99 ms`** HTTP (`/ubus`, `7.36 ms` min) |
| **Zero-Lua `/cgi-bin/metrics` (Bearer `200`, `18.6 KiB` w/ WAV600)** | **`44.66–62.80 ms`** (`42.55 ms` min) |
| **Lua `i29pro` `getFastStatus` / `getStatus` (baseline fallback)** | **`148.70–151.48 ms`** local • **`159.34 ms`** HTTP |
