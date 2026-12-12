# Comparison — Factory Tenda i29 V1.0 vs i29 OpenWrt Pro

Measured comparison between the **stock Tenda i29 V1.0 firmware** and the **debloated OpenWrt Pro setup** running live on the same hardware (`128 MiB` RAM, `16 MiB` SPI NOR, kernel `4.9.206`).

| Area | Factory Tenda i29 V1.0 | i29 OpenWrt Pro (Live Verified) | Practical Gain |
|---|---|---|---|
| **Remote Shell** | Disabled (`#START=50`, unknown root hash) | **Dropbear v2019.78 SSH (`:22`)**, Telnet disabled (`:23`) | Full encrypted root/SCP/SFTP control |
| **Web Interface** | Proprietary GoAhead `httpd` (`/goform/ate*`, `/hidden.html`) | **OpenWrt LuCI 19.07.1 + Material theme (`:80`)** | Open, transparent, themeable & extensible UI |
| **Hardware Monitoring** | Minimal status only | **Custom `i29 Pro Hardware` page** (temp `78 °C`, PPA `2048/2048`, switch links, Wi-Fi 6 clients, LED toggle) | Full live hardware visibility without SSH |
| **Homelab Metrics** | None (vendor cloud trace only) | **Prometheus `/cgi-bin/metrics`** (`text/plain; version=0.0.4`, zero secrets) | Ready for Grafana / Home Assistant scraping |
| **Cloud & Discovery Bloat** | `ucloud`, `ucloud_ctl`, `uhttpd_ap`, `apmng_svr`, `ssdpd`, `ntdd`, `type_identify` (~18 sockets) | **Disabled**; only `:80` (`uhttpd`) and `:22` (`dropbear`) exposed on LAN | Eliminates external cloud phone-home & mDNS/SSDP/NetBIOS noise |
| **Available RAM** | `~33.3 MiB` (`34,100 KiB`) | **`~36.9 MiB` (`37,812 KiB`)** (`+3.7 MiB` freed) | Lower load average and extra headroom |
| **DNS / DHCP / Throughput** | Stock DHCP/DNS client only | **`dnsmasq 2.80`**, **`https-dns-proxy` (DoH)**, **`iperf3 3.7`** pre-installed | Ready for DoH or primary-router mode |
| **Multi-SSID & VLAN 802.1Q** | Basic vendor UI | **Multi-SSID/VLAN slot table + safe CLI helper** (`setup_guest_iot_ssid.sh`) | Clean IoT/Guest network isolation |
| **Wi-Fi 6 & Intel PPA** | `mtlk.ko` (5G `160 MHz` + 2.4G) + PPA/MPEFW | **100 % preserved** (`LAN/WAN Acceleration: enabled`, `0` collisions) | Zero performance regression |
| **Flash `/overlay` Space** | `2.7 MiB` free (on `3.0 MiB` JFFS2) | `1.7 MiB` free live (`~3.74 MiB` free when built via `build_pro_firmware.py`) | Room for logs, keys & custom scripts |
