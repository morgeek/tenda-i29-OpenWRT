# Tenda i29 V1.0 — OpenWrt Pro Toolkit & Custom Hardware Dashboard

Clean, hardware-verified toolkit to unlock **Tenda i29 Hardware V1.0** routers (Intel/Lantiq GRX350 `xrx500`, Wi-Fi 6 AX3000 `mtlk.ko`, Linux `4.9.206`), replace the bloated vendor web UI and telemetry services with **OpenWrt 19.07.1 LuCI + Dropbear SSH**, monitor hardware telemetry in **LuCI & Prometheus**, and rebuild a debloated `.bin` firmware image around the factory kernel & Wi-Fi 6 drivers.

> **No proprietary manufacturer firmware is distributed in this repository.** You must supply your own official Tenda i29 V1.0 `.bin` image (`US_i29V1.0in_V1.0.0.8(1975)ORIG.bin` or `V1.0.0.7`) locally to run `build_final.py` or `tools/build_pro_firmware.py`. Both `*.bin` and `*.cfg` files are blocked by `.gitignore`.

> **Reference source of truth:** See [`VERIFIED_FACTS.md`](VERIFIED_FACTS.md) for binary proofs, live hardware measurements, and invariants.

---

## Hardware-Verified Highlights (Tested Live on Tenda i29 V1.0)

- **Critical CPU discovery (`mips_mips32`, no MIPS16):** `/proc/cpuinfo` proves the router's `MIPS interAptiv (multi) V2.0` CPU only implements `ASEs: dsp mt eva` — **no MIPS16e**. Standard OpenWrt 19.07.1 `mips_24kc` packages are built with `-mips16` (`e_flags=0x74001005`) and crash with `Bus error` (`SIGBUS`), except `dropbear` (`0x70001005`). All bundled packages in `packages/` and `packages/luci/` use official OpenWrt 19.07.1 **`mips_mips32`** binaries (`0x50001005`, zero MIPS16) verified running cleanly on hardware.
- **Factory `ubusd` socket compatibility:** Factory `ubusd` listens on `/var/run/ubus/ubus.sock` instead of `/var/run/ubus.sock`. Configuring `rpcd`/`uhttpd` to use `/var/run/ubus/ubus.sock` (plus a symlink in `/etc/rc.local`) makes LuCI, `rpcd`, and `ubus` RPC work cleanly.
- **Preserves Wi-Fi 6 AX3000 & Intel PPA hardware acceleration:** Keeps `mtlk.ko` (5 GHz `160 MHz` + 2.4 GHz) and `ppa_api.ko` + `MPEFW` hardware offload enabled (`2048`/`2048` entries, `0` collisions).
- **Ultra-Fast Static Console (`/pro/`) + Custom LuCI Dashboard (`luci-app-i29-pro` v3.1) + ECDSA HTTPS:** Zero-CGI static HTML/CSS/JS SPA served directly from `uhttpd` at `https://<ROUTER_IP>/pro/` (`~69 KiB`, dark/light mode, direct `/ubus` JSON-RPC, client-side OUI lookup & custom nicknames, CSV export, Wake-on-LAN, 1-click config `.tar.gz` backup, Guest/IoT Secondary SSID wizard with 60s `configGuard`, LED night schedule, Prometheus token manager, live 3s throughput/temp/CPU charts, `ping`/`nslookup`/`logread`), powered by a zero-fork `/proc` + RAM-TTL-cached `i29pro` backend (`~90 ms` warm latency) alongside Classic LuCI + Material theme + `mbedtls` **ECDSA P-256** HTTPS `:443`.
- **Kernel, Firewall & Reliability Hardening (`tools/harden_pro.sh`, `tools/i29-health-guard.sh`):** Sysctl network hardening (`tcp_syncookies`, `rp_filter`, redirect/source-route drop), `iptables` NEW-connection rate-limiting for SSH (`:22`) and Web (`:80/:443`), ECDSA P-256 TLS cert generation (`px5g`), 5-minute health guard cron (service self-healing, thermal & low-RAM protection), and optional Prometheus bearer/query token auth.
- **Prometheus Exporter + Grafana + Home Assistant:** Built-in `/cgi-bin/metrics` endpoint, ready-to-import [`grafana/tenda-i29-pro-dashboard.json`](grafana/tenda-i29-pro-dashboard.json), and [`docs/HOME_ASSISTANT.md`](docs/HOME_ASSISTANT.md).
- **Debloated Alternative Firmware Builder (`tools/build_pro_firmware.py`) + Docker + CI:** Purges `217` vendor bloat files (`~3.41 MiB` uncompressed), embeds Core Pro + LuCI + Material + `mbedtls` + `luci-app-i29-pro` into SquashFS (`-comp xz -b 262144`), and ships a [`Dockerfile`](Dockerfile) + GitHub Actions CI + one-command installer [`tools/deploy_pro_stack.sh`](tools/deploy_pro_stack.sh).

---

## Repository Layout

```text
README.md                        Project overview & quick start
VERIFIED_FACTS.md                Single source of truth (static RE + live hardware measurements)
AGENTS.md                        Hardware invariants, firmware map & recovery notes
build_final.py                   Minimal telnet-enabling image patcher (--b256 / --pad-512k)
luci-app-i29-pro/                Ultra-fast /pro/ SPA, zero-fork i29pro v3 backend, LuCI view & /cgi-bin/metrics
grafana/                         Ready-to-import Grafana dashboard JSON
packages/                        Verified OpenWrt 19.07.1 Core Pro .ipks (dropbear, dnsmasq, iperf3, https-dns-proxy, ...)
packages/luci/                   Verified OpenWrt 19.07.1 LuCI + Material + mbedtls HTTPS stack (28 .ipks)
i29-pcb-photos/                  FCC internal PCB photos (GRX350 SoC & candidate UART header J4)
Dockerfile                       Reproducible Linux build container (python3 + squashfs-tools + openssl)
.github/workflows/ci.yml         Automated syntax, zero-MIPS16 ELF, and zero-binary checks
docs/
  HARDWARE_AND_ARCHITECTURE.md             SoC, mtdparts, switch split, Wi-Fi 6/PPA invariants & kernel flags
  FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md  0x40 Tenda header, CRC32 poly 0xebb480e0, GoAhead upload & config format
  PRO_STACK_AND_DEPLOYMENT.md              Package inventory (SHA-256), post-flash guide, Prometheus & firmware builder
  FACTORY_VS_PRO_COMPARISON.md             Factory firmware vs i29 OpenWrt Pro comparison (measured metrics)
  HOME_ASSISTANT.md                        Grafana & Home Assistant sensors + stealth LED automation guide
tools/
  deploy_pro_stack.sh            All-in-one on-router Pro + LuCI + /pro/ SPA + HTTPS deployment script
  harden_pro.sh                  Idempotent sysctl, iptables rate-limiting, cron & health-guard setup
  i29-health-guard.sh            5-minute cron self-healing & thermal/RAM guard (0 flash writes)
  build_pro_firmware.py          Clean Pro firmware analyzer (--analyze) and builder (--build)
  setup_guest_iot_ssid.sh        Safe secondary IoT/Guest SSID + VLAN helper (--dry-run by default)
  install_ipk.sh                 Minimal POSIX .ipk extractor (no opkg binary required on device)
  verify_core.py                 Tenda 0x40 wrapper, 0xebb480e0 CRC, kernel uImage & SquashFS verifier
  mdis.py                        Zero-dependency MIPS32-BE ELF disassembler (GOT/PLT + string xrefs)
```

---

## Quick Start

> **Default root password:** Both `build_final.py` (`TELNET_PW`) and `tools/build_pro_firmware.py` (`ROOT_PW` / `--root-pw`) default to **`Tenda`** when omitted. You can override it via environment variable at build time, and you should **always change it immediately on first login with `passwd root`**.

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
