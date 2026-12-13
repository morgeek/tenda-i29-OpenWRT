# Engineering Roadmap — Tenda i29 V1.0 OpenWrt Pro

This document captures verified hardware quick wins already delivered and concrete engineering tracks to push the **Intel/Lantiq GRX350 (`xrx500`) + WAV600 (`mtlk.ko`) + `128 MiB` RAM** platform even further while respecting its real silicon and kernel boundaries.

---

## Audit 2026-12-13 — Required Fixes Before Next Release

Full review of `main` at `bb27251` (47 commits after `v3.0.0`): code, docs, CI, published release and live-router field notes. Items are ordered by priority; each one cites the file it touches and states how to verify the fix. Nothing below has been applied to the live router.

### Resolved since the previous check

- **Auto-rollback now restarts Wi-Fi:** `configGuard` (timer and manual rollback) runs `/sbin/wifi reload` and restarts `steerd` since `9ec1004`.

### P0 — Publication & credentials

1. **Public repository + public `i29_pro.bin` with default password `Tenda`:** `morgeek/tenda-i29-OpenWRT` is public (renamed from `tenda-i29-telnet`) and the `v3.0.0` release ships `i29_pro.bin`, which embeds the proprietary Tenda/Intel kernel, `mtlk.ko` and `/lib/firmware/*`, and boots with root password `Tenda` unless the `ROOT_PW` secret was set at build time. This contradicts the AGENTS.md rule "no proprietary firmware in Git" in spirit and carries a redistribution/licensing risk.
   - *Fix:* decide between (a) removing `i29_pro.bin` from the public release and keeping only the build workflow that users run on their own firmware, or (b) making the repo private again. Rebuild any kept image from current `main`.
   - *Done when:* no public asset contains vendor binaries, or the decision is documented in README.
2. **Default root password `Tenda` everywhere:** `build_final.py` (`TELNET_PW`), `tools/build_pro_firmware.py --root-pw` (default `Tenda`), `.github/workflows/build-firmware.yml` (`secrets.ROOT_PW || 'Tenda'`).
   - *Fix:* no default. Require `ROOT_PW`/`--root-pw` (fail the build if missing or shorter than 12 chars), or generate a random password and print it once in the build log summary/artifact. Raise `setRootPassword` minimum from 6 to 12 chars.
   - *Done when:* `grep -rn "'Tenda'"` finds no password default and the CI job fails without `ROOT_PW`.
3. **`deploy_pro_stack.sh` leaves Telnet running:** the doc (`PRO_STACK_AND_DEPLOYMENT.md` step 3) disables Telnet, the script does not, and README claims "Telnet disabled (`:23`)".
   - *Fix:* in `deploy_pro_stack.sh`, once Dropbear answers on `:22`, run `/etc/init.d/telnet disable; /etc/init.d/telnet stop` (opt-out flag `--keep-telnet`).
   - *Done when:* after a deploy, `netstat -lnt | grep :23` is empty.

### P1 — Web console security (`/pro/`, LuCI view, CGI)

4. **Stored XSS through client hostname in LuCI view:** `overview.js:248` passes `s.hostname` (from DHCP leases / reverse DNS, i.e. attacker-controlled by any Wi-Fi client) as a string child of `E()`, which LuCI inserts as HTML. Same pattern for `st.mac`, `p.name`, `x.section`.
   - *Fix:* wrap untrusted values in `document.createTextNode()` (or escape with `'%h'.format()`); sanitize hostnames in `i29prod`/`i29pro` to `[A-Za-z0-9._-]{1,63}`.
   - *Done when:* a lease with hostname `<img src=x onerror=alert(1)>` renders as text.
5. **No `X-Frame-Options` / CSP on `/pro/`:** the SPA stores the ubus session id in `sessionStorage`, so any script injection or clickjacking is a full admin takeover.
   - *Fix:* add `<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'sha256-…'; connect-src 'self' https://api.github.com; frame-ancestors 'none'">` (move the inline color-scheme script to a file or hash it), and send `X-Frame-Options: DENY` where uhttpd allows it (or a frame-busting check in `app.js`).
6. **Admin console reachable over cleartext HTTP `:80`:** `deploy_pro_stack.sh:97` and `build_pro_firmware.py:473` force `uhttpd.main.redirect_https=0`, so the root password and session id can travel in clear on the LAN/Wi-Fi.
   - *Fix:* default `redirect_https=1` (keep `:80` only for the redirect), mark the change under the 60 s Config Guard, and update `HOME_ASSISTANT.md` examples to `https://` (with `--cacert` or `verify_ssl: false`).
7. **`/cgi-bin/metrics` and `/cgi-bin/status.json` are open when no token file exists:** both expose client MAC/IP/hostname, SSIDs and health data to anyone on the LAN (fail-open). The token is also accepted in `?token=` (ends up in logs/history).
   - *Fix:* fail closed — generate `/etc/i29pro_metrics.token` on first boot/deploy, return `401` when the file is missing, drop the `?token=` form (Bearer only), and document it in `HOME_ASSISTANT.md`.
8. **`restoreBackup` can write outside the allow-list via symlinks:** `i29pro:2193-2241` checks names from `tar -tzf` only. An archive with `etc/config/x -> /` followed by `etc/config/x/etc/shadow` passes the prefix check and BusyBox `tar -C / -xzf` follows the link.
   - *Fix:* list with `tar -tvzf` and reject any entry whose type is not `-` (regular) or `d`; extract into a temp dir first, then copy only regular files to their allowed paths.
   - *Done when:* a crafted archive with a symlink entry is rejected with `Unsafe entry type`.
9. **Outdated network-facing packages:** Dropbear `2019.78` (vulnerable to Terrapin CVE-2023-48795 and later Dropbear CVEs) and `mbedtls 2.16.12` (EOL). Promote modernization candidate #1 below from "nice to have" to security work, and restrict SSH to key-only by default once a key is installed.

### P1 — Reliability & persistence

10. **Config Guard loses the known-good snapshot on a second change:** every `set*` method calls `do_config_guard("arm")`, which does `rm -rf /tmp/i29_rollback_snap` and snapshots the *current* (already modified, not yet confirmed) config (`i29pro:922-925`). Two edits inside 60 s make rollback restore the first unconfirmed edit.
    - *Fix:* if a guard is already armed, keep the existing snapshot and only extend the timer.
11. **Unconfirmed changes survive a reboot:** `uci commit` writes to flash immediately and the snapshot lives in `/tmp`; a power cycle during the 60 s window keeps the risky config with no rollback.
    - *Fix:* store the snapshot under `/overlay`/`/etc/i29_rollback/` (written once per arm) and add an early-boot hook that restores it if `exp` is still present.
12. **Vendor cron line `check_ucloud_process.sh` can come back after boot:** the health guard strips `/etc/sh/iw_scan.sh` only (`i29-health-guard.sh:48-52`).
    - *Fix:* strip `check_ucloud_process.sh` and `check_wifi_cfg_process.sh` with the same zero-write-in-steady-state logic, and find the injector (`/etc/crontabs/root_tmp`, a vendor init script or `uci-defaults`) so it can be neutralized at source.
    - *Done when:* after two cold reboots, `/etc/crontabs/root` has no vendor line.
13. **Wi-Fi telemetry source of truth:** on this Intel `mtlk` driver, `iw`/`iwinfo` (nl80211) return wrong rates/values; `i29prod` v2.0.0 now polls nl80211 first and only falls back to `PeerFlowStatus` for signal when nl80211 has none. Validate every nl80211 field against `hostapd_cli all_sta` / `/proc/net/mtlk` on the real router, and prefer the mtlk/hostapd value where they disagree.

### P2 — Field observations on the live router (192.168.1.7) to investigate

14. **`hostapd` logs ~14 errors/s:** identify the message (`logread -e hostapd | sort | uniq -c`), fix the cause or rate-limit it; this also wears the log ring and hides real events.
15. **Only ~14 MB free RAM:** measure RSS per process (`rpcd`/Lua `i29pro`, `uhttpd`, `i29prod`, `steerd`, `hostapd`), cap the Lua fallback paths, and add a `MemAvailable` alert threshold to the health guard.
16. **SoC ~88 °C at idle-ish load:** 80 MHz vs 160 MHz made no difference (12/12 test). Next candidates: TX power, `cbm_dqm`/`MPEFW` load, airflow. Keep `limitTemperature.sh` untouched.

### P2 — CI, docs & repository hygiene

17. **Repository rename not reflected everywhere:** the repo is now `tenda-i29-OpenWRT`; local clones, tooling and project notes still use `tenda-i29-telnet`. Update local remotes and project notes (README, Pages and `app.js` already use the new name).
18. **`v3.0.0` is 47 commits behind `main`:** tag a new release once P0/P1 items land, and rebuild any binary asset from that tag.
19. **CI supply chain:** OpenWrt SDK, `libubox` and `ubus` tarballs are downloaded without SHA-256 pinning (`build-c-daemon.yml`, `build-firmware.yml`); actions are pinned by tag, not commit SHA; `ci.yml` and `build-c-daemon.yml` have no `permissions:` block. Pin hashes, set `permissions: contents: read` by default, and make the firmware `sha256` input mandatory.
20. **Static analysis gaps:** CI runs `luac -p` (syntax only) — the `exec_out`-before-definition bug fixed in `c206a74` would have been caught by `luacheck`. Add `luacheck` for `i29pro`, `shellcheck` for `tools/*.sh` and CGI scripts.
21. **Doc/code mismatches:** `HOME_ASSISTANT.md:160-163` configures the webhook via `uci system.@system[0].i29_webhook`, but code reads `/etc/i29pro_webhook.url`; README calls `i29_pro.bin` "ready-to-flash" while also saying it is "not yet flash-tested" — pick one wording.
22. **Browser update check leaks to GitHub:** `app.js:2340` calls `api.github.com` from the admin's browser; make it opt-in.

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

1. **Modern Cross-Compiled Dropbear SSH (Post-Quantum KEX `sntrup761` / `mlkem768`) — now a security item, see audit item 9:**
   - *Goal:* Replace OpenWrt `19.07.1` `dropbear 2019.78` with a current upstream `Dropbear` release (`2024.85+` / `2025.xx`) compiled `-EB -march=mips32 -mno-mips16 -msoft-float` against the `19.07` `musl 1.1.x` toolchain to eliminate modern OpenSSH `store now, decrypt later` warnings and modernize ciphers/KEX.
   - *Feasibility checks:* musl `1.1.24` header/API compatibility, stripped binary + multi-call footprint fit inside live `/overlay` (`<= 300 KiB`) & SquashFS, and zero MIPS16 (`e_flags`) / ABI verification.
2. **HTTP -> HTTPS Redirect (default on, see audit item 6) & Automated ACME (Let's Encrypt `DNS-01`) TLS Renewal:**
   - *Goal:* Expose `uhttpd.main.redirect_https` + web session timeout controls under `Admin & Security` (Protected by `60 s` Config Guard), and optionally integrate a lightweight POSIX `/bin/sh` ACME client (`acme.sh` DNS-01 or minimal wrapper) so private LAN APs can renew trusted TLS certificates automatically instead of manual PEM paste.
   - *Feasibility checks:* `uhttpd` `mbedtls` live reload behavior with `redirect_https=1`, flash/RAM footprint of any ACME helper & CA bundle (`ca-certificates`), and cron renewal reliability with `0` unnecessary flash writes.
3. **IPv6 Dual-Stack Visibility & Management in `/pro/`:**
   - *Goal:* Surface IPv6 addresses, neighbor discovery (`ip -6 neigh`), IPv6 routes, and `lan6` (`dhcpv6`/`SLAAC` client) settings in `Interfaces & DNS` / `Routes & Conntrack` (read-only telemetry first, optional managed `lan6` config under `60 s` Guard).
   - *Feasibility checks:* Verify which IPv6 kernel modules (`ipv6`, `ip6_tables`) remain loaded in AP mode, whether Intel `ppa_api.ko` / `MPEFW` accelerates IPv6 bridging cleanly on `4.9.206`, and whether `/usr/libexec/rpcd/i29pro` parses `/proc/net/ipv6_route` & `/proc/net/if_inet6` cleanly without bloating fast loops.
4. **PPSK (Per-Passphrase Dynamic VLAN via `wpa_psk_file`) & 802.1X / RADIUS:**
   - *Goal:* Allow a single SSID to dynamically assign devices to different VLANs (`IoT`, `Guest`, `Trusted`) based on passphrase (PPSK) or Enterprise 802.1X / RADIUS, reducing SSID beacon overhead (`<= 2` SSIDs).
   - *Feasibility checks:* Inspect stock Tenda `/usr/sbin/hostapd` binary compile flags & `/lib/netifd/hostapd.sh` support for `wpa_psk_file` + `vlanid=` / `dynamic_vlan`, and test whether WAV600 `mtlk.ko` + Intel GSWIP/PPA VLAN bridging properly tags/forwards per-STA VLAN traffic on `4.9.206`.
5. **Full Per-Port Ethernet QVLAN & PVID Editor in `/pro/`:**
   - *Goal:* Move the remaining stock `qvlan` / OpenWrt switch VLAN matrix controls (`eth1` uplink trunk/tagged VLANs, `eth0_4` access PVID/untagged port, `mgr_vlan`, and per-SSID `vlanid` mapping) directly into `Wi-Fi, VLAN & RF` under `60 s` Config Guard so even complex VLAN topologies never require Classic LuCI.
   - *Feasibility checks:* Verify exact interaction between `/etc/config/vlan` (`vlan` vendor daemon/script vs `switch_cli` GSWIP `GSW_VLAN_*`), `network` bridge interfaces (`br-lan.<vid>`), and safe rollback snapshots in `do_config_guard`.

---

## Hard Platform Ceilings (Honest Limits)

- **Kernel `4.9.206` is locked:** Closed-source `mtlk.ko` (Wi-Fi 6 AX3000) and `ppa_api.ko` (`MPEFW`) prevent upgrading to mainline OpenWrt 23.05/24.10 while keeping AX3000 + PPA offload. Kernel lacks native **WireGuard**, **TCP BBR**, **`sch_cake`**, **`sch_fq_codel`**, and **`zram`**.
- **Physical `1 Gbps` Ethernet ceiling:** `eth1` and `eth0_4` are 1000BASE-T ports (`~940 Mbps` practical ceiling).
- **`128 MiB` RAM & `16 MiB` SPI NOR (`3 MiB` JFFS2 overlay):** Any heavy on-router services (adblock DNS lists, full packet capture) must stay streaming/off-device or inside SquashFS builds.
