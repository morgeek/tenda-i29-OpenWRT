# Engineering Roadmap — Tenda i29 V1.0 OpenWrt Pro

This document captures verified hardware quick wins already delivered and concrete engineering tracks to push the **Intel/Lantiq GRX350 (`xrx500`) + WAV600 (`mtlk.ko`) + `128 MiB` RAM** platform even further while respecting its real silicon and kernel boundaries.

---

## Recently Completed Hardware Quick Wins

- **GSWIP Hardware RMON on `eth1` (`switch_cli dev=1 GSW_RMON_PORT_GET nPortId=15`):** Because >99 % of bridged traffic traverses Intel PPA/`MPEFW` hardware offload, Linux `/proc/net/dev` misses most bytes on `eth1`. `i29pro` now reads true Gigabit switch RMON byte, FCS error, and drop counters (cached 2 s), labeled `eth1 (HW)` in `/pro/`.
- **Real Intel `mtlk` Wi-Fi 6 PHY Rates & SNR (`/proc/net/mtlk/<ifname>/PeerFlowStatus`):** Zero-fork `/proc` parser replaces the broken `6.0 MBit/s` / `1.0 MBit/s` `nl80211` `iw` output with real last TX/RX PHY bitrates (up to `1200+ Mbps`), per-antenna SNR (dB), and short-term RSSI fallback for sleeping stations.
- **Persistent Auto-RPS across Wi-Fi reloads (`/etc/hotplug.d/net/99-i29-rps`):** Re-applies `rps_cpus=2` (`CPU1` only, leaving `Core 1` `CPU2`/`cbm_dqm` + `CPU3`/`MPEFW` uncontended) automatically whenever `eth1`, `eth0_4`, `wlan2.1`, or `wlan0.1` comes up.
- **Hardware Red LED Health Indicator (`tools/i29-health-guard.sh`):** Monitors core services, `limitTemperature.sh`, radio temperature (`< 95 °C`), `MemAvailable`, and Intel PPA acceleration; blinks `/sys/class/leds/red_led` (`timer` trigger) on anomaly and clears it on recovery without disturbing the green LED night schedule.
- **Installable PWA (`manifest.json` + `icon.svg`):** Lets phones and laptops install `/pro/` as a standalone app.
- **Persistent In-RAM Telemetry Ring Buffer (`/tmp/i29_hist.json`, 0 flash writes):** Samples RMON `eth1`, Wi-Fi throughput, radio temp, CPU, and client counts (`120` slots, recorded during polls and 5-min cron) so `/pro/` sparklines open with populated history immediately.
- **Radio Noise Floor, `mtlk` General Stats, Roaming Timeline & A/B RF Comparator:** `i29pro` collects `iw survey` noise floor (`-97 dBm` on 5 GHz), `/proc/net/mtlk/*/General` disconnections/RX drops, and `getRoamingEvents` from `hostapd` syslog; `/pro/` includes the live Roaming Timeline and a browser-persisted A/B RF Snapshot Comparator across `EN / FR / DE / ES`.
- **Track 1 Completed & Extended — Native C `ubus` Daemon (`i29prod` v1.2.0) & Zero-Lua Prometheus Exporter:**
  - Cross-compiled [`src/i29prod/i29prod.c`](../src/i29prod/i29prod.c) via GitHub Actions (OpenWrt 19.07.1 `malta/be` SDK, `-EB -march=mips32 -mno-mips16 -msoft-float`, `43 KiB` stripped binary, `e_flags=0x70001005` zero MIPS16, linked against `libubus.so.20210603` + `libubox.so`).
  - Managed by `procd` (`/etc/init.d/i29prod`), consuming **`1,024 KiB` RSS** with an **adaptive low-CPU scheduler** (`2.5 s` / `10 s` active ticks while `/pro/` polls, backing off to `10 s` / `20 s` after `30 s` without `/ubus` traffic with `< 100 ms` wake-up), an in-RAM **24-hour ring buffer (`2,880 × 30 s` samples, 0 flash writes)** (`1h / 6h / 24h` selector in `/pro/`), and atomic `/tmp/i29prod.prom` generation.
  - Live measured RPC latency drops from `148.70 ms` (Lua `i29pro.getFastStatus`) to **`14.13 ms` local / `15.57–16.64 ms` HTTP `/ubus` (`i29prod.getFast`)** and **`8.07–8.99 ms` HTTP `/ubus` (`i29prod.getHistory`)** — a **9.6–10.5× speedup**.
  - `/pro/` displays **`C • X ms`**, hydrates sparklines on login via `i29prod.getHistory`, shows interactive SVG chart hover tooltips, wires `37/37` `ubus` RPCs (including the `i29prod.getStats` daemon card, Ethernet RMON FCS/drop error badges, Probe Drop `%`, and per-client **RF Health Score (`0–100`) / Weak-RF filter & RF Advisory alerts**), and automatically falls back to Lua `i29pro` if `i29prod` is unavailable; `/www/cgi-bin/metrics` serves `/tmp/i29prod.prom` via pure POSIX `/bin/sh` (`44.66 ms` live Bearer `200`, `401` unauth) with zero Lua VM spawn per scrape, feeding the **15-panel Grafana dashboard**.
- **Track 2 Completed — Deep Intel `WAV600` Airtime & Utilization Telemetry:**
  - `i29prod` v1.1.0 parses `/proc/net/mtlk/*/General` (`channel_load_pct`, `channel_util_pct`, `airtime_pct`, `airtime_eff_bps`, `probe_resp_sent`, `probe_resp_dropped`) and `PeerFlowStatus` per-STA `airtime_pct` / `airtime_eff_bps`, plus `eth0_4` HW RMON when linked.
  - Exposes 4 new Prometheus gauges (`i29_radio_channel_util_percent`, `i29_radio_airtime_percent`, `i29_radio_airtime_efficiency_bps`, `i29_wifi_station_airtime_percent`) and renders them inside `/pro/` Wi-Fi & Clients views.
- **Track 3 Completed — GRX350 Silicon Controls, Physical Button Short-Press & AP-Mode RAM Reclaim:**
  - **Intel GSWIP Switch & `EIP-97` Console (`getHardwareOverview`):** Exposes the live GSWIP hardware MAC table (`47` live entries mapped to `eth1`, `Wi-Fi / PPA`, `eth0_4`), QoS port config, `bBroadcast` / `bMulticast` Storm Control toggles, and `SafeXcel`/`EIP-97` IPSec readiness (`ltq_crypto`, IRQ 27/28) in `/pro/`.
  - **Physical Reset/WPS Short-Press (`< 3 s`, [`etc/rc.button/reset`](../luci-app-i29-pro/etc/rc.button/reset)):** Keeps factory reset (`>= 5 s`) intact while allowing `< 3 s` presses to toggle stealth front LED (`led_stealth`), Guest/IoT Wi-Fi (`guest_wifi`), or `none`, configurable in `/pro/`.
  - **AP-Mode Kernel RAM Reclaim ([`tools/tune_ap_modules.sh`](../tools/tune_ap_modules.sh)):** Safely unloads `16` refcount-0 idle modules (`bonding`, `fuse`, `vxlan`, `xfrm*`, `af_key`, `speed_test`, `network_topology`, `os_identify`, `ah4`, `ipcomp`, `veth`, `ip_tunnel`) while preserving all `mtlk`/`ppa`/`netfilter`/`gpio_button` modules (**`+264 KiB` live `MemAvailable`**, zero `dmesg` warnings) with atomic `/etc/rc.local` `--persist` hook, complemented by `i29prod` self-healing & one-shot boot night-LED sync in [`tools/i29-health-guard.sh`](../tools/i29-health-guard.sh).
- **Track 4 Completed — `esbuild` Asset Minification, CI Parity Gates & Native `i29prod` Firmware Bundling:**
  - Created [`tools/minify_pro.py`](../tools/minify_pro.py) with `esbuild` AST minification + zero-dep Python fallback (reduces `/www/pro/` from **`212,853 B` → `163,695 B`**, **`-49,158 B` / `-23.1 %`**, JS verified by `node --check`), wired into `build_pro_firmware.py`, `ci.yml` (which also enforces 4-locale i18n parity & `37/37` RPC wiring), and `build-firmware.yml` (cross-compiling and bundling `i29prod` directly into `i29_pro.bin`).
- **Track 5 Completed — `i29prod` v2.0.0 Zero-Fork (`nl80211`), Mini-SmokePing, Mini-IDS, Band Steering, Wi-Fi Schedule, `.ipk` Packager & Playwright E2E CI:**
  - Upgraded `i29prod` to **v2.0.0** with direct `AF_NETLINK` / `nl80211` `NL80211_CMD_GET_STATION` polling (`0` fast-loop forks, `972 KiB` RSS, `~27–30.5 ms` fast collect — `-70 %` vs v1.3.0), startup hardware capability detection (`MTLK`/`PPA`/`GSWIP`/`EIP-97`), non-blocking Mini-SmokePing (gateway + `1.1.1.1` RTT/loss + 24 h history SVG chart), and `7/7` host ASan/UBSan C suites.
  - Added Mini-IDS unknown Wi-Fi MAC allowlist (`/etc/i29pro_known_macs`, `manageKnownMacs`), Band Steering UI/RPC (`setBandSteering`), Wi-Fi Night Schedule (`setWifiSchedule`), `⌘K` Command Palette, Wallboard Kiosk mode, 1-click `.tar.gz` config restore (`restoreBackup`), custom PEM TLS upload (`uploadTlsCert`), Remote Syslog, anonymized diagnostic export, native `ntfy.sh` push alerts, Grafana v4 (**16 panels** + `$instance` Multi-AP), ready-to-paste HA YAML, pure-Python `.ipk` + `upgrade.sh` packager (`tools/build_packages.py`), and headless Playwright Chromium E2E CI (`tests/e2e_demo.mjs`, `42/42` RPCs, `500` keys/lang).

---

## Future Research & Open Tracks

- **GSWIP direct `/dev/switch_api/{0,1}` `ioctl()` in `i29prod` (`30 s` medium/slow path):** See [`LOW_LEVEL_FEASIBILITY.md`](LOW_LEVEL_FEASIBILITY.md).
- **Router-Mode `strongSwan` IPSec offload via `SafeXcel` `EIP-97`:** For users deploying i29 as a main VPN router rather than an AP.
- **Hardware Flash Verification of `i29_pro.bin`:** `i29_pro.bin` passes wrapper, kernel, and SquashFS verification; community serial/flash-test feedback will remove the *not yet flash-tested* caveat.

---

## Hard Platform Ceilings (Honest Limits)

- **Kernel `4.9.206` is locked:** Closed-source `mtlk.ko` (Wi-Fi 6 AX3000) and `ppa_api.ko` (`MPEFW`) prevent upgrading to mainline OpenWrt 23.05/24.10 while keeping AX3000 + PPA offload. Kernel lacks native **WireGuard**, **TCP BBR**, **`sch_cake`**, **`sch_fq_codel`**, and **`zram`**.
- **Physical `1 Gbps` Ethernet ceiling:** `eth1` and `eth0_4` are 1000BASE-T ports (`~940 Mbps` practical ceiling).
- **`128 MiB` RAM & `16 MiB` SPI NOR (`3 MiB` JFFS2 overlay):** Any heavy on-router services (adblock DNS lists, full packet capture) must stay streaming/off-device or inside SquashFS builds.
