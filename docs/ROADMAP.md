# Engineering Roadmap — Tenda i29 V1.0 OpenWrt Pro

This document captures verified hardware quick wins already delivered and concrete engineering tracks to push the **Intel/Lantiq GRX350 (`xrx500`) + WAV600 (`mtlk.ko`) + `128 MiB` RAM** platform even further while respecting its real silicon and kernel boundaries.

---

## Audit 2026-12-13 — Status & Resolution Summary

Review of `main` at `bb27251` — **all actionable P0, P1, and P2 security/reliability/CI/doc fixes have now been implemented and verified live**, leaving only long-horizon cross-compilation / hardware flash testing items open:

### Resolved in Latest Hardening Pass (`main` post-`2889576`)
- **P0 #2 (No default `'Tenda'` password):** `build_final.py`, `tools/build_pro_firmware.py`, and `.github/workflows/build-firmware.yml` no longer default to `'Tenda'` (auto-generate a 16-char random password once or require explicit `>= 12` chars; CI requires `ROOT_PW >= 12` and mandatory `sha256` on `firmware_url`). `setRootPassword` & `/pro/` password form now enforce `12–64` chars.
- **P0 #3 (`deploy_pro_stack.sh` Telnet):** Automatically disables and stops `/etc/init.d/telnet` once Dropbear `:22` is listening (opt-out `--keep-telnet`).
- **P1 #4 (Stored XSS prevention):** Wrapped all dynamic values in `luci-app-i29-pro/www/luci-static/resources/view/i29pro/overview.js` using `document.createTextNode()` and added `sanitize_hostname()` (`[A-Za-z0-9._-]`, max 63 chars) in both `i29prod.c` (with new ASan/UBSan unit test) and `rpcd/i29pro`.
- **P1 #5 (Strict CSP & Frame-Busting):** Added strict `<meta http-equiv="Content-Security-Policy">` (`default-src 'self'; script-src 'self' ...`), externalized inline script + added frame-busting in `www/pro/theme-init.js`.
- **P1 #6 (HTTPS Redirect Default On):** Set `redirect_https='1'` as default in `deploy_pro_stack.sh`, `harden_pro.sh` (opt-out `--allow-http`), and `build_pro_firmware.py`, plus added live **`setHttpsRedirect` RPC + `/pro/` toggle** under `60 s` Config Guard.
- **P1 #7 (Fail-Closed Bearer-Only CGI Endpoints):** `/cgi-bin/metrics` and `/cgi-bin/status.json` now return `401 Unauthorized` whenever `/etc/i29pro_metrics.token` is absent, accept `Authorization: Bearer` headers ONLY (`?token=` removed), and emit `X-Content-Type-Options: nosniff`; installers auto-generate a unique 128-bit random token on first deploy/boot.
- **P1 #8 (`restoreBackup` Symlink Escape Fix):** Pre-inspects archives with `tar -tvzf` rejecting non `-`/`d` entries (`"Unsafe entry type"`), extracts to staging dir `/tmp/i29_restore_stage`, and atomically copies only `lstat.type == "reg"` files within the allow-list while restoring `0600` permissions on keys/tokens/webhooks.
- **P1 #10 & #11 (Double-Arm-Safe & Persistent Config Guard):** Moved Config Guard snapshot to `/etc/i29_rollback/` (preserves the initial known-good snapshot if another edit occurs within 60 s instead of overwriting it) and added early-boot `START=09` init hook `etc/init.d/i29-rollback` to automatically restore unconfirmed changes after a power loss.
- **P1 #12 (Vendor Cron Defense-in-Depth):** Extended zero-write steady-state check in `tools/i29-health-guard.sh` to strip `iw_scan.sh`, `check_ucloud_process.sh`, `check_openlldp_process.sh`, `check_wifi_cfg_process.sh`, and `/etc/sh/schedulereboot` (live cold-boot check already confirmed only `iw_scan.sh` was re-injected before `43fd4a0`).
- **P2 #19–#21 (CI Supply Chain, Static Analysis & Doc Alignment):** Added `permissions: contents: read` to `ci.yml` & `build-c-daemon.yml`, pinned exact SHA-256 hashes for OpenWrt SDK, `libubox`, and `ubus`, added `luacheck` + `shellcheck` gates to `ci.yml`, aligned `docs/HOME_ASSISTANT.md` to `/etc/i29pro_webhook.url` & HTTPS+Bearer, and harmonized `README.md` (`pre-built experimental` vs `not yet flash-tested` + next release prep).
- **Live Field Clarifications (`192.168.1.7`):**
  - *RAM (#15):* Live `MemAvailable` is **`~38.1 MiB` (`39,048 KiB`)** (`12 MiB` is `MemFree` excluding Linux reclaimable pagecache/buffers), and `i29-health-guard.sh` already monitors `MemAvailable < 15 MiB` / `< 12 MiB`.
  - *GitHub Update Check (#22):* Only triggers manually when clicking the button in *System & Startup*.

### Remaining Open Items (Post-Release Backlog)
- **P0 #1 (`v3.0.0` legacy binary policy & rebuild):** For the next release (`v4.0.0`), ensure release assets exclude weak default credentials (or keep firmware builds workflow-only per user preference).
- **P1 #9 (Modernized Dropbear & mbedtls TLS 1.3 — Resolved & Verified Live):** Cross-compiled upstream **`Dropbear v2026.95`** (MIPS32-BE, zero MIPS16, Ed25519 host keys, `mlkem768x25519-sha256` PQ KEX) via `.github/workflows/build-dropbear.yml` AND self-contained **`mbedtls 3.6.8 LTS` (`libustream-ssl.so` w/ native TLS 1.3 `CHACHA20-POLY1305` + TLS 1.2 ECDSA P-256, `69.2 ms` handshake)** via `.github/workflows/build-tls.yml` (19.07.1 `ustream_ssl_ops` ABI preserved, zero `libmbedtls.so.12` symbol collision); both verified live on `192.168.1.7`.
- **P1 #13 / P2 #14 / P2 #16:** Periodic `mtlk` vs `nl80211` station field audit, `hostapd` syslog noise profiling, and idle SoC thermal characterization remain low-priority hardware tuning notes (`limitTemperature.sh` stays untouched).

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
- **Track 6 Completed — UI/UX Overhaul, In-Console Primary SSID/Radio/MAC/LAN Editors & Boot-Safe `iw_scan.sh` Neutralization:**
  - Upgraded `/pro/` layout and visualizations: symmetric **3×2 KPI grid** (no orphan 6th card), crisp SVG icons across all 10 sidebar navigation entries, shared `1h/6h/24h` telemetry window bar above aligned chart cards, full-width responsive SVG charts (`preserveAspectRatio="none"`, `vector-effect="non-scaling-stroke"`, dynamic X-scaling from sample count, translucent area fill, and Y-axis scale labels), and an interactive **Client Detail `<dialog>` modal** (`Details` button -> Rename, Walk-Test, Approve IDS, Deny MAC, Kick).
  - Added direct `60 s`-guarded editors in [`rpcd/i29pro`](../luci-app-i29-pro/usr/libexec/rpcd/i29pro) & `/pro/` (**`46/46` wired RPCs**, **`552` keys × 4 langs**) without ever exposing Wi-Fi secrets in `getStatus`: **`setPrimarySsid`** (`radio1_0`/`radio0_0`: SSID, WPA2/WPA3-SAE/Mixed/Open, optional passphrase with Show/Hide toggle, `maxassoc`, hidden, isolation, enable), **`setRadioConfig`** (channel/ACS, `VHT20/40/80/160`/Auto, hardware-clamped TX power, regulatory country), **`setMacFilter`** (`allow`/`deny`/`disabled` mapped to `macfilter_en` + `macfilter` + `maclist`), and **`setLanConfig`** (static/DHCP IPv4, netmask, gateway, DNS on `br-lan`).
  - Stubbed `/etc/sh/iw_scan.sh` (`exit 0`), added zero-write steady-state auto-strip in [`tools/i29-health-guard.sh`](../tools/i29-health-guard.sh), and neutralized `# td acs schedule` inside SquashFS in [`tools/build_pro_firmware.py`](../tools/build_pro_firmware.py), preserving `/lib/netifd/wireless/mac80211.sh` untouched on live overlays while preventing 15-min background RF scans across cold reboots.

---

## Future Research & Open Tracks

- **GSWIP direct `/dev/switch_api/{0,1}` `ioctl()` in `i29prod` (`30 s` medium/slow path):** See [`LOW_LEVEL_FEASIBILITY.md`](LOW_LEVEL_FEASIBILITY.md).
- **Router-Mode `strongSwan` IPSec offload via `SafeXcel` `EIP-97`:** For users deploying i29 as a main VPN router rather than an AP.
- **Hardware Flash Verification of `i29_pro.bin`:** `i29_pro.bin` passes wrapper, kernel, and SquashFS verification; community serial/flash-test feedback will remove the *not yet flash-tested* caveat.

### 2026 Modernization Candidates (Feasibility Review Queue)

Software-only enhancements that remain potentially achievable within the locked `4.9.206` kernel + `mips_mips32` ABI + `128 MiB` RAM / `3 MiB` JFFS2 overlay envelope (pending per-item feasibility checks):

1. **Modern Cross-Compiled Dropbear SSH (`2026.95`, Post-Quantum KEX `mlkem768` / `sntrup761`) — Completed & Verified Live:**
   - *Delivered:* Replaced OpenWrt `19.07.1` `dropbear 2019.78` with **`dropbear 2026.95`** cross-compiled via `.github/workflows/build-dropbear.yml` (`-EB -march=mips32 -mno-mips16 -msoft-float`, `280,792 B`, zero MIPS16, zero `libz` dependency) with OpenWrt `/etc/dropbear/authorized_keys` convention, `ssh-ed25519` host key generation, and `mlkem768x25519-sha256` PQ KEX verified live on `Tenda i29 V1.0` with zero OpenSSH warnings (`packages/dropbear_2026.95-1_mips_mips32.ipk`).
2. **HTTP -> HTTPS Redirect & TLS 1.3 + Automated ACME (`DNS-01`) TLS Renewal (`Completed & Verified Live`):**
   - *Delivered (TLS 1.3 + Redirect):* Native `mbedtls 3.6.8 LTS` `libustream-ssl.so` upgraded `uhttpd` on `:443` to TLS 1.3 (`redirect_https=1`) with zero flash bloat or `/rom` library collisions; HTTP->HTTPS redirect toggle wired under `Admin & Security` (`60 s` Guard).
   - *Delivered (Track 4 — `i29acme` DNS-01):* Cross-compiled native RFC 8555 ACME v2 DNS-01 client (`/usr/sbin/i29acme`, `31,420 B`, `packages/i29acme_1.0.0-1_mips_mips32.ipk`) linked cleanly against `/rom` `libcurl.so.4`, `libmbedx509.so.0`, and `libmbedcrypto.so.3` (ES256 JWS, ECDSA P-256 SAN CSR, Cloudflare/DuckDNS/deSEC/Webhook DNS-01, PID lockfile, zero unnecessary flash writes on skip), `setAcmeConfig` / `runAcmeRenew` (`53/53` RPCs) + `/pro/` ACME card (`714` i18n keys × 4 langs), and live `cert-info` + `self-test --staging` verified against Let's Encrypt on `192.168.1.7`.
3. **IPv6 Dual-Stack Visibility & Management in `/pro/` (`Completed & Verified Live`):**
   - *Delivered:* Zero-fork `AF_NETLINK` `RTM_GETNEIGH` IPv6 neighbor discovery in `i29prod` (`fast_forks=0`), `/proc/net/{if_inet6,ipv6_route}` parsing and `lan6` (`dhcpv6`/`static`/`none`) UCI config under `60 s` Guard in `rpcd/i29pro` (`setIpv6Config`), full `/pro/` IPv6 UI (`routes6`/`neigh6`/`ipv6_addrs`), Playwright E2E coverage, and live hardware verification on `192.168.1.7`.
4. **Multi-PSK (`wpa_psk_file`) Zero-Drop Manager (`Delivered & Verified Live`):**
   - *Delivered:* `manageMultiPsk` (`add`/`delete`/`clear`) in `rpcd/i29pro`, automatic `/etc/hostapd.psk.<iface>` `0600` management, zero-drop `hostapd_cli reload_wpa_psk` hot-reload when active (with `60 s` Guard fallback on initial activation), backup/restore inclusion, full `/pro/` Multi-PSK panel (`en/fr/de/es`), and Playwright E2E coverage.
   - *Hardware finding:* Stock `/usr/sbin/hostapd` omits `dynamic_vlan` and `/lib/netifd/hostapd.sh` binds `wpa_psk_file` to `psk` (`WPA2-PSK`) interfaces only (no per-passphrase dynamic VLAN or `sae` mixed mode on stock binary).
5. **Full Per-Port Ethernet QVLAN & PVID Editor in `/pro/`:**
   - *Goal:* Move the remaining stock `qvlan` / OpenWrt switch VLAN matrix controls (`eth1` uplink trunk/tagged VLANs, `eth0_4` access PVID/untagged port, `mgr_vlan`, and per-SSID `vlanid` mapping) directly into `Wi-Fi, VLAN & RF` under `60 s` Config Guard so even complex VLAN topologies never require Classic LuCI.
   - *Feasibility checks:* Verify exact interaction between `/etc/config/vlan` (`vlan` vendor daemon/script vs `switch_cli` GSWIP `GSW_VLAN_*`), `network` bridge interfaces (`br-lan.<vid>`), and safe rollback snapshots in `do_config_guard`.

---

## Hard Platform Ceilings (Honest Limits)

- **Kernel `4.9.206` is locked:** Closed-source `mtlk.ko` (Wi-Fi 6 AX3000) and `ppa_api.ko` (`MPEFW`) prevent upgrading to mainline OpenWrt 23.05/24.10 while keeping AX3000 + PPA offload. Kernel lacks native **WireGuard**, **TCP BBR**, **`sch_cake`**, **`sch_fq_codel`**, and **`zram`**.
- **Physical `1 Gbps` Ethernet ceiling:** `eth1` and `eth0_4` are 1000BASE-T ports (`~940 Mbps` practical ceiling).
- **`128 MiB` RAM & `16 MiB` SPI NOR (`3 MiB` JFFS2 overlay):** Any heavy on-router services (adblock DNS lists, full packet capture) must stay streaming/off-device or inside SquashFS builds.
