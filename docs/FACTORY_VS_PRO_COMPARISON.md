# Comparison — Factory Tenda i29 V1.0 vs Boosted i29 OpenWrt Pro

Measured comparison between the **stock Tenda i29 V1.0 firmware** and the **hardened i29 OpenWrt Pro stack** running live on the same hardware (`128 MiB` RAM, `16 MiB` SPI NOR, Intel/Lantiq GRX350, kernel `4.9.206`).

| Area | Factory Tenda i29 V1.0 | Boosted i29 OpenWrt Pro (Live Verified) | Practical Gain |
|---|---|---|---|
| **Remote Shell & Keys** | Disabled (`#START=50`, unknown root hash) | **Dropbear v2019.78 SSH (`:22`)** + `/pro/` SSH-key manager, Telnet disabled (`:23`) | Full encrypted root/SCP/SFTP control |
| **Web Interface** | Proprietary GoAhead `httpd` (`/goform/ate*`, `/hidden.html`) | **Static 10-View `/pro/` SPA + OpenWrt LuCI 19.07.1 Material** | Full LuCI parity (Status/Network/System), dark/light mode, `< 15 ms` Keep-Alive loads |
| **HTTPS Performance** | HTTP only / legacy vendor UI | **`mbedtls` HTTPS `:443` with ECDSA P-256** (`prime256v1`) | **~3.1× faster** TLS handshakes (`~298 ms` full `/pro/` load vs `~925 ms` RSA-2048) |
| **CPU & Network Tuning** | 100 % `mtlk` IRQ on `CPU0`, `188 KiB` TCP buffers | **RPS (`CPU1` only, preserving Core 1 `CPU2`/`cbm_dqm` + `CPU3`/`MPEFW`)** + **`512 KiB`** TCP/socket buffers + `128 KiB` `logd` | Offloads RX steering off `CPU0` without contending with Core 1 / MPEFW |
| **Diagnostics & Telemetry** | Minimal client/SSID list | **Zero-fork `i29pro` v4 (`~90 ms` warm):** Temp, CPU, PPA, SVG charts, Processes, `logread`/`dmesg`, Routes/ARP/Conntrack, **On-Demand RF Scan**, `iperf3`, `ping`/`traceroute`/`nslookup`, WoL | Complete root-level observability without SSH or background CPU spikes |
| **Homelab Metrics & Alerts** | None (vendor cloud telemetry only) | **Prometheus `/cgi-bin/metrics`** (optional Bearer token) + **11-panel Grafana** + **Home Assistant** + **Health Guard Webhook** | Instant observability & rate-limited push alerts on temp/RAM/service restarts |
| **Vendor Traps & Cloud Bloat** | `ucloud*`, `uhttpd_ap`, `apmng_svr`, `ssdpd`, `ntdd`, `type_identify`, `openlldpd` (~18 sockets), **weekly Sunday 03:00 reboot**, **15-min background Wi-Fi scan** | **Disabled / purged**; `schedulereboot`, `iw_scan.sh`, and `check_openlldp_process.sh` removed | Zero cloud phone-home, zero weekly forced reboots, zero 15-min Wi-Fi latency spikes |
| **Security & Anti-Lockout** | None (no rate-limit, no config rollback) | **`sysctl` hardening + `iptables` SSH/Web rate-limit + 60s `configGuard` + 1-click `.tar.gz` backup** | Brute-force protection & automatic rollback on misconfiguration |
| **Available RAM** | `~33.3 MiB` (`34,100 KiB`) | **`~36.7–37.2 MiB`** (`+3.5 MiB` freed) | Lower load average and extra headroom |
| **DNS / DHCP / Throughput** | Stock DHCP/DNS client only | **`dnsmasq 2.80`**, **`https-dns-proxy` (DoH)**, **`iperf3 3.7`** pre-installed | Ready for DoH or primary-router mode |
| **Multi-SSID & VLAN 802.1Q** | Basic vendor UI | **Multi-SSID/VLAN slot table + `/pro/` Guest/IoT Wizard (60s guard)** + CLI helper (`setup_guest_iot_ssid.sh`) | Safe IoT/Guest network isolation without touching primary SSIDs |
| **Wi-Fi 6 & Intel PPA** | `mtlk.ko` (5G `160 MHz` + 2.4G) + PPA/MPEFW | **100 % preserved** (`LAN/WAN Acceleration: enabled`, `2048/2048`, `0` collisions) + FR channels `1..13` | Zero performance regression |
| **Flash `/overlay` Space** | `2.7 MiB` free (on `3.0 MiB` JFFS2) | `~1.4 MiB` free live (`~3.53 MiB` free when built into SquashFS via `build_pro_firmware.py`) | Clean room for keys, backups & custom scripts |
