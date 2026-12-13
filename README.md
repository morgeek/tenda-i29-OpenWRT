# Tenda i29 V1.0 — OpenWrt Pro Toolkit & Custom Hardware Dashboard

Clean, hardware-verified toolkit to unlock **Tenda i29 Hardware V1.0** routers (Intel/Lantiq GRX350 `xrx500`, Wi-Fi 6 AX3000 `mtlk.ko`, Linux `4.9.206`), replace the bloated vendor web UI and telemetry services with **OpenWrt 19.07.1 LuCI + Dropbear SSH**, monitor hardware telemetry in **LuCI & Prometheus**, and rebuild a debloated `.bin` firmware image around the factory kernel & Wi-Fi 6 drivers.

> **Live Interactive Demo (no router required):** Try the full `/pro/` console with synthetic telemetry in your browser on **[GitHub Pages Demo](https://morgeek.github.io/tenda-i29-OpenWRT/)** (`EN/FR/DE/ES`, dark/light mode, SVG sparklines, Walk-Test, & Wi-Fi QR generator).

> **Ready-to-flash `.bin` release + clean source repository:** No `.bin` or `.cfg` files are committed to the Git source tree (`*.bin` and `*.cfg` are blocked by `.gitignore` and CI). A ready-to-flash **`i29_pro.bin`** image (built reproducibly via GitHub Actions from official V1.0.0.8, preserving the required proprietary Tenda/Intel kernel and Wi-Fi 6 drivers to prevent e-waste) is attached directly to the **[v3.0.0 GitHub Release](https://github.com/morgeek/tenda-i29-OpenWRT/releases/tag/v3.0.0)**.

> **Reference source of truth:** See [`VERIFIED_FACTS.md`](VERIFIED_FACTS.md) for binary proofs, live hardware measurements, and invariants.

---

## Hardware-Verified Highlights (Tested Live on Tenda i29 V1.0)

- **Critical CPU discovery (`mips_mips32`, no MIPS16):** `/proc/cpuinfo` proves the router's `MIPS interAptiv (multi) V2.0` CPU only implements `ASEs: dsp mt eva` — **no MIPS16e**. Standard OpenWrt 19.07.1 `mips_24kc` packages are built with `-mips16` (`e_flags=0x74001005`) and crash with `Bus error` (`SIGBUS`), except `dropbear` (`0x70001005`). All bundled packages in `packages/` and `packages/luci/` use official OpenWrt 19.07.1 **`mips_mips32`** binaries (`0x50001005`, zero MIPS16) verified running cleanly on hardware.
- **Factory `ubusd` socket compatibility:** Factory `ubusd` listens on `/var/run/ubus/ubus.sock` instead of `/var/run/ubus.sock`. Configuring `rpcd`/`uhttpd` to use `/var/run/ubus/ubus.sock` (plus a symlink in `/etc/rc.local`) makes LuCI, `rpcd`, and `ubus` RPC work cleanly.
- **Preserves Wi-Fi 6 AX3000 & Intel PPA hardware acceleration:** Keeps `mtlk.ko` (5 GHz `160 MHz` + 2.4 GHz) and `ppa_api.ko` + `MPEFW` hardware offload enabled (`2048`/`2048` entries, `0` collisions).
- **Ultra-Fast 10-View `esbuild`-Minified Console (`/pro/`) + Native C `i29prod` v2.0.0 Zero-Fork (`nl80211`) + Hardware Silicon Controls:** Installable PWA (`manifest.json`), `esbuild`-minified vanilla HTML/CSS/JS SPA served directly from `uhttpd` at `https://<ROUTER_IP>/pro/` with **`EN` / `FR` / `DE` / `ES` i18n (`42/42` ubus RPCs wired)**, dark/light mode, **Global Command Palette (`⌘K` / `Ctrl+K`)**, **Wallboard Kiosk Mode (`?kiosk=1`)**, opt-in **Browser Web Notifications**, **native C `ubus` daemon `i29prod` v2.0.0** (`~1 MiB` RSS, direct **`nl80211` Netlink station polling with `0` fast-loop forks** + startup capability auto-detection `MTLK`/`PPA`/`GSWIP`/`EIP-97` + `CLOCK_MONOTONIC` uptime + non-blocking **Mini-SmokePing** Gateway & `1.1.1.1` RTT/loss + adaptive `2.5 s`/`10 s` idle scheduler + host ASan/UBSan C tests `7/7`, **24 h RAM ring buffer** with `1h/6h/24h` chart selector across **Throughput, Thermal/CPU & SmokePing Latency SVG charts** & interactive hover tooltips), **Mini-IDS unknown Wi-Fi MAC whitelist & alerting**, **Wi-Fi Night Schedule (`setWifiSchedule`)**, **RF Channel Advisor + Band Steering (`steerd`) tuning card**, **Remote Syslog (`log_ip`/`log_port`/`log_proto`)**, **Custom PEM TLS cert upload**, **1-click `.tar.gz` config restore**, **Anonymized Diagnostic bundle export**, browser-side **GitHub Release update check**, **live per-client instant Mbps (`RX/TX`)**, **Live RF Walk-Test modal**, **Wi-Fi QR Code SVG generator**, **per-client RF Health Score (`0–100`)**, **WAV600 airtime/efficiency telemetry**, **hardware GSWIP RMON + MAC table + storm control + EIP-97 status**, **`< 3 s` physical Reset-button toggle**, and **AP-mode kernel RAM reclaim**.
- **Multi-Core CPU, Network, Cron & Security Hardening (`tools/harden_pro.sh`, `tools/i29-health-guard.sh`):** **RPS packet steering** on `CPU1` (persisted across Wi-Fi reloads via `/etc/hotplug.d/net/99-i29-rps`, leaving `CPU0` dedicated to `mtlk` IRQ 265 and keeping `Core 1` — `CPU2`/`cbm_dqm` + `CPU3`/`MPEFW` — uncontended; scales router-terminated TCP UL to **`387.6 Mbps`** on `-P 4`), `512 KiB` socket/TCP buffers, removes forced Sunday `03:00` reboot (`schedulereboot`), 15-min background off-channel RF scans (`iw_scan.sh`), `openlldpd` serial broadcast, idle `/usr/bin/qos` (`mode=0`), `led_ctl`, `time_check_wifi_cfg`, & `ucloud` leftovers (preserving local Unix IPC bus `msgd` + `msgagent` required by `steerd`); applies `sysctl` hardening, kernel `iptables` NEW-connection SSH/Web rate-limiting, optional `--ssh-key-only` enforcement, `128 KiB` `logd` buffer, ECDSA P-256 TLS (`289 ms` cold `/pro/` load), and 5-minute cron self-healing (`rpcd`/`uhttpd`/`dropbear`/`i29prod` + `limitTemperature.sh` + one-shot boot night-LED sync + **Mini-IDS unknown-MAC check**) with **Red LED anomaly alert** & optional rate-limited Webhook / **native `ntfy.sh` push alerts**.
- **Prometheus Exporter, JSON API, Grafana & Home Assistant:** Zero-Lua POSIX `/bin/sh` endpoints for `/cgi-bin/metrics` (precomputed `/tmp/i29prod.prom`, **`44.7–62.8 ms`** live with Bearer token) and **`/cgi-bin/status.json`** (direct JSON telemetry for Uptime Kuma / Homepage / iOS Shortcuts), updated [`grafana/tenda-i29-pro-dashboard.json`](grafana/tenda-i29-pro-dashboard.json) (**16 panels**, Multi-AP `$instance` variable + Mini-SmokePing, v4), and [`docs/HOME_ASSISTANT.md`](docs/HOME_ASSISTANT.md) (including ready-to-paste HA YAML package & `ntfy.sh` push guide).
- **Debloated Alternative Firmware Builder, `.ipk` Packager (`tools/build_packages.py`), Playwright E2E, Docker & CI:** Purges `219` vendor bloat files (`~3.41 MiB` uncompressed), embeds Core Pro + LuCI + Material + `mbedtls` + `i29prod` + `esbuild`-minified `/pro/` SPA + hardening/RPS/cron fixes into SquashFS (`-comp xz -b 262144`, `~3.46 MiB` free `/overlay`), builds standalone OpenWrt `.ipk` packages + 1-command non-destructive `i29-pro-upgrade.tar.gz` bundles in CI, and ships a [`Dockerfile`](Dockerfile) + GitHub Actions CI (`esbuild`, `luac5.1`, C ASan/UBSan `7/7`, i18n parity, `42/42` RPC wiring & headless Playwright E2E tests in [`tests/e2e_demo.mjs`](tests/e2e_demo.mjs)).

---

## Factory Tenda i29 V1.0 vs Boosted i29 OpenWrt Pro

Measured comparison on real **Tenda i29 Hardware V1.0** (`128 MiB` RAM, `16 MiB` SPI NOR, kernel `4.9.206`):

| Feature / Area | Factory Tenda i29 V1.0 | Boosted i29 OpenWrt Pro (`/pro/` + Hardened Stack) | Measured Impact |
|---|---|---|---|
| **Web UI & Responsiveness** | Legacy GoAhead `httpd` (`/goform/*`, `/hidden.html`) | **`esbuild`-Minified `/pro/` SPA (`42/42` RPCs, `500` keys × 4 langs, `⌘K`, Kiosk, Wi-Fi Schedule) + Native C `i29prod` v2.0.0 (`nl80211` 0-fork, `972 KiB` RSS) + Classic LuCI Material** | **Zero-fork `nl80211` (`~27–30.5 ms`, `-70 %` vs v1.3.0)**, 3 × 24 h SVG charts (**Throughput, Thermal/CPU, Mini-SmokePing**), Mini-IDS, live client Mbps, RF Score (`0–100`) |
| **HTTPS Encryption** | HTTP only / legacy vendor UI | **`mbedtls` HTTPS `:443` with ECDSA P-256** (`prime256v1`) + **Custom PEM Cert Upload (`60 s` Guard)** | **~3.1× faster** TLS handshakes (`289 ms` cold vs `~925 ms` RSA-2048) |
| **Remote Shell & Keys** | Locked (`#START=50` Telnet disabled, unknown root hash) | **Dropbear v2019.78 SSH (`:22`)** (`--ssh-key-only` ready) + web SSH-key manager | Encrypted key-only root shell, SCP/SFTP, Telnet disabled (`:23`) |
| **CPU, RPS & Wi-Fi 6 Throughput** | 100 % `mtlk` IRQ on `CPU0`, `188 KiB` TCP buffers | **RPS (`CPU1` only, preserving Core 1 `CPU2`/`cbm_dqm` + `CPU3`/`MPEFW`)** + **`512 KiB`** TCP/socket buffers + **`30` unused AP modules unloaded** | **`387.6 Mbps` UL (`-P 4`, +88 %)**, **`258.6 Mbps` DL**, **`0 %` ping loss** under load; see [`docs/FACTORY_VS_PRO_COMPARISON.md`](docs/FACTORY_VS_PRO_COMPARISON.md) |
| **Hidden Vendor Traps & Bloat** | `ucloud*`, `apmng_svr`, `ssdpd`, `ntdd`, `openlldpd` (~18 sockets), `led_ctl`, unused `qos`, **forced Sunday 03:00 reboot**, **15-min background Wi-Fi scan** | **Decloudified & purged/disabled** (keeping local Unix IPC `msgd` + `msgagent` required by `steerd`); `schedulereboot`, `iw_scan.sh`, and idle `/usr/bin/qos` removed | Zero unsolicited reboots, zero 15-min Wi-Fi latency spikes, zero cloud phone-home |
| **Diagnostics & Visibility** | Basic client/SSID list only | **Full LuCI Parity:** Processes, `logread`/`dmesg` + **Remote Syslog**, Routes/ARP/Conntrack, Interfaces, **On-Demand RF Scan & Advisor**, Band Steering (`steerd`) tuning, 1-shot `iperf3`, `ping`/`traceroute`/`nslookup`, **Anonymized Diag Export** | Complete root-level observability directly in browser |
| **Security & Anti-Lockout** | None (known GoAhead ATE surface, no rate-limit, no rollback) | **`sysctl` hardening + `iptables` SSH/Web rate-limit + 60s `configGuard` + 1-click `.tar.gz` backup & restore (`restoreBackup`) + Mini-IDS MAC allowlist** | Brute-force protection, unknown-MAC alerting & auto-rollback on misconfiguration |
| **Wi-Fi 6 & Intel PPA** | `mtlk.ko` (5 GHz `160 MHz` + 2.4 GHz `ch 13`) + PPA/MPEFW | **100 % preserved** + Guest/IoT Multi-SSID/VLAN wizard + **Wi-Fi Night Schedule** + FR channels `1..13` | Full `2048/2048` hardware offload (`0` collisions) intact |
| **Homelab, Packaging & CI** | None | **Prometheus `/cgi-bin/metrics`** + **`/cgi-bin/status.json`** + **Grafana v4 (`16` panels, Multi-AP `$instance`)** + **HA YAML** + **Webhook / `ntfy.sh` + Browser Alerts** + **`.ipk` / `upgrade.sh` Packager** + **Playwright CI** | Reproducible CI/E2E verification & instant homelab/HA observability |
| **RAM & Flash Budget** | `~33.3 MiB` (`34,100 KiB`) available RAM | **`~37.6 MiB` (`~38,520 KiB` live `MemAvailable` post-decloudify + AP reclaim)** • **`~1.32 MiB` live (`~3.46 MiB` SquashFS) free `/overlay`** via [`build_pro_firmware.py`](tools/build_pro_firmware.py) | **`+4.3 MiB` more free RAM** than stock with the full Pro console & `steerd` active |

---

## Screenshots (`/pro/` Hardware Console)

All screenshots below are rendered using synthetic demo telemetry (no personal SSIDs, MACs, keys, or hostnames):

### Overview — Dark Mode (`EN`) & Light Mode (`FR`)
| Dark Mode (`EN`) | Light Mode (`FR` — Multilingual `EN/FR/DE/ES`) |
|---|---|
| ![Overview Dark EN](docs/screenshots/pro-overview-dark-en.png) | ![Overview Light FR](docs/screenshots/pro-overview-light-fr.png) |

### Wi-Fi Clients, Wi-Fi/VLAN/RF, System & Security
| Wi-Fi Clients (`RF Score` & Advisory) | Wi-Fi, VLAN, Airtime & On-Demand RF Scan |
|---|---|
| ![Wi-Fi Clients](docs/screenshots/pro-clients-dark-en.png) | ![Wi-Fi VLAN RF](docs/screenshots/pro-wifi-dark-en.png) |

| System & Native `i29prod` Daemon | Admin, Hardening & 60s Anti-Lockout Guard |
|---|---|
| ![System and Native Daemon](docs/screenshots/pro-system-dark-en.png) | ![Admin and Security](docs/screenshots/pro-security-dark-en.png) |

---

## Repository Layout

```text
README.md                        Project overview & quick start
VERIFIED_FACTS.md                Single source of truth (static RE + live hardware measurements)
AGENTS.md                        Hardware invariants, firmware map & recovery notes
build_final.py                   Minimal telnet-enabling image patcher (--b256 / --pad-512k)
luci-app-i29-pro/                10-view /pro/ SPA, i29pro Lua admin backend, procd init, LuCI view & zero-Lua /cgi-bin/metrics
src/i29prod/                     Native C99 MIPS32-BE ubus daemon (i29prod.c, Makefile & ASan/UBSan unit tests)
grafana/                         Ready-to-import Grafana dashboard JSON
packages/                        Verified OpenWrt 19.07.1 Core Pro .ipks (dropbear, dnsmasq, iperf3, https-dns-proxy, ...)
packages/luci/                   Verified OpenWrt 19.07.1 LuCI + Material + mbedtls HTTPS stack (28 .ipks)
i29-pcb-photos/                  FCC internal PCB photos (GRX350 SoC & candidate UART header J4)
Dockerfile                       Reproducible Linux build container (python3 + squashfs-tools + openssl)
.github/workflows/ci.yml              Automated syntax, C ASan/UBSan unit tests, i18n/RPC parity, Playwright E2E, zero-MIPS16 ELF & zero-binary checks
.github/workflows/build-c-daemon.yml  Cross-compiles i29prod (OpenWrt 19.07.1 malta/be SDK, zero MIPS16, router ABI verified)
.github/workflows/build-firmware.yml  Reproducible workflow to build i29_pro.bin from an official firmware image
.github/workflows/pages.yml           Assembles & deploys the interactive /pro/ demo to GitHub Pages
docs/
  HARDWARE_AND_ARCHITECTURE.md             SoC, mtdparts, switch split, Wi-Fi 6/PPA invariants & kernel flags
  FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md  0x40 Tenda header, CRC32 poly 0xebb480e0, GoAhead upload & config format
  PRO_STACK_AND_DEPLOYMENT.md              Package inventory (SHA-256), post-flash guide, Prometheus & firmware builder
  FACTORY_VS_PRO_COMPARISON.md             Factory firmware vs i29 OpenWrt Pro comparison (measured metrics)
  HOME_ASSISTANT.md                        Grafana & Home Assistant sensors + stealth LED automation guide
  ROADMAP.md                               Hardware quick wins & engineering roadmap (C daemon, EIP-97, GSWIP)
  LOW_LEVEL_FEASIBILITY.md                 Hardware-verified study: zero-fork nl80211/ioctl, EIP-97 IPsec & multi-device abstraction
tests/
  e2e_demo.mjs                   Headless Playwright Chromium E2E test suite against the interactive /pro/ demo
tools/
  deploy_pro_stack.sh            All-in-one on-router Pro + LuCI + /pro/ SPA + HTTPS deployment script
  harden_pro.sh                  Idempotent sysctl, iptables rate-limiting, cron & health-guard setup
  i29-health-guard.sh            5-minute cron self-healing & thermal/RAM guard (0 flash writes)
  tune_ap_modules.sh             Safe AP-mode kernel module unloader (--dry-run / --apply / --persist)
  minify_pro.py                  Zero-dep HTML/CSS/JS asset minifier for JFFS2 /overlay savings
  build_packages.py              Pure-Python .ipk & non-destructive upgrade bundle builder
  build_pro_firmware.py          Clean Pro firmware analyzer (--analyze) and builder (--build w/ i29prod)
  setup_guest_iot_ssid.sh        Safe secondary IoT/Guest SSID + VLAN helper (--dry-run by default)
  install_ipk.sh                 Minimal POSIX .ipk extractor (no opkg binary required on device)
  verify_core.py                 Tenda 0x40 wrapper, 0xebb480e0 CRC, kernel uImage & SquashFS verifier
  mdis.py                        Zero-dependency MIPS32-BE ELF disassembler (GOT/PLT + string xrefs)
```

---

## Quick Start

> **Default root password:** The pre-built `i29_pro.bin` release image, `build_final.py` (`TELNET_PW`), and `tools/build_pro_firmware.py` (`ROOT_PW` / `--root-pw`) all default to **`Tenda`**. **Always change it immediately on first login** with `passwd root` (or in `/pro/` → *Admin & Security*).

### Option 1 — Easiest: Direct Flash from the Stock Tenda Web UI (`i29_pro.bin`)

1. Download **`i29_pro.bin`** and **`i29_pro.bin.sha256`** from the **[Latest Release (`v3.0.0`)](https://github.com/morgeek/tenda-i29-OpenWRT/releases/latest)** and verify the checksum:
   ```sh
   sha256sum -c i29_pro.bin.sha256
   ```
2. Connect over **wired Ethernet** with stable power and perform a fresh reboot of your Tenda i29 V1.0.
3. Open the **stock Tenda web UI firmware upgrade page** and upload `i29_pro.bin` directly. *(Your factory settings will be reset; web upgrades never touch U-Boot, `ubootconfigA/B`, or `calibration`.)*
4. Wait ~90 seconds for the reboot, then sign in at **`https://<ROUTER_IP>/pro/`** (or Classic LuCI at `/cgi-bin/luci/`, or SSH `root@<ROUTER_IP>`) using username **`root`** and password **`Tenda`**, and change the root password right away.

> **Status note:** Every package, script, and dashboard in `i29_pro.bin` is verified live on hardware, and `i29_pro.bin` passes wrapper, kernel `uImage`, and SquashFS CRC verification (`tools/verify_core.py`). However, this all-in-one SquashFS `.bin` image itself is **not yet flash-tested on hardware** — please report feedback via GitHub Issues. It embeds the proprietary Tenda/Intel kernel and Wi-Fi 6 drivers for community reuse and e-waste reduction (unofficial project, not affiliated with Tenda).

### Option 2 — Build Your Own `.bin` on GitHub Actions (No Linux Needed)

1. **Fork** this repository.
2. In your fork: **Actions → "Build Pro Firmware (.bin)" → Run workflow**, and provide a direct URL of the **official Tenda i29 V1.0 firmware** (plus optional SHA-256). Add an optional repository secret `ROOT_PW` if you want a custom password instead of `Tenda`.
3. Download the **`i29-pro-firmware`** artifact (`i29_pro.bin` + `.sha256`) and flash it from the stock Tenda web UI over wired Ethernet.

### Option 3 — Manual Local Build / Package-by-Package Install

1. **Supply your own official Tenda i29 V1.0 `.bin`** (keep it outside this repository) and build the minimal Telnet-enabling image (`--b256` recommended, default root password `Tenda`):
   ```sh
   sudo -E python3 -I build_final.py \
       US_i29V1.0in_V1.0.0.8_ORIG.bin US_i29V1.0in_V1.0.0.8_telnet_b256.bin
   # Optional custom password: sudo -E TELNET_PW='<StrongPassword>' python3 -I build_final.py ...
   ```
   *(Flash over wired Ethernet after a fresh router reboot. If a previous `/overlay` `/etc/shadow` masks your new root password without resetting settings, see the lossless `DownloadCfg` / `UploadCfg` method in [`docs/FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md`](docs/FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md).)*

2. **Back up MTD partitions first**, then install `dropbear` SSH, Core Pro tools, LuCI + Material, `luci-app-i29-pro`, change the default `Tenda` password with `passwd root`, and disable Tenda cloud/UI bloat following [`docs/PRO_STACK_AND_DEPLOYMENT.md`](docs/PRO_STACK_AND_DEPLOYMENT.md).

3. **Analyze or build the debloated Pro firmware image** (no vendor firmware included; root password defaults to `Tenda`):
   ```sh
   python3 tools/build_pro_firmware.py --analyze US_i29V1.0in_V1.0.0.8_ORIG.bin
   python3 tools/build_pro_firmware.py --build US_i29V1.0in_V1.0.0.8_ORIG.bin i29_pro.bin
   # Optional custom password: ROOT_PW='<StrongPassword>' python3 tools/build_pro_firmware.py --build ...
   ```

---

## Recovery & Safety Warning

- Flashing third-party or modified firmware carries inherent risk and can soft-brick a device if interrupted or misconfigured.
- SPI NOR flash layout (`16 MiB`): `512k(uboot), 128k(ubootconfigA), 128k(ubootconfigB), 256k(calibration), 2m(kernel), 12m(rootfs), -(res)`.
- **Web upgrades (`flash_upgradefw_ap`) never touch `uboot`, `ubootconfigA/B`, or `calibration`.**
- U-Boot serial console **`ttyLTQ0` (`115200 8N1`, 3.3 V)** (`bootdelay=5`, TFTP macros `update_kernel` / `update_rootfs`) provides bootloader-level recovery alongside a full `16 MiB` SPI backup (`mtd0`). Never flash without wired Ethernet and stable power.
