# i29 Pro: firmware for the Tenda i29 V1.0, based on OpenWrt

> i29 Pro is an independent project based on [OpenWrt](https://openwrt.org/). It is not affiliated with, produced by or endorsed by the OpenWrt project.

> 🛟 **Guide en français : [récupérer un i29 par le port LAN1, sans console série](docs/RECUPERATION_LAN1.md)** (principe, câblage, procédure pas à pas, ce qui est prouvé et ce qui ne l'est pas).

> [!TIP]
> **The i29's U-Boot listens on LAN1 for a network recovery, no serial console needed.** At every power-on, after its 5 s countdown, U-Boot answers Tenda's raw-Ethernet upgrade request (EtherType `0x5151`, `"TENDA_UPGRADE"`) **on the LAN1 socket only**; LAN0, the PoE/DATA socket, stays deaf. Proven on the board on 2026-12-18 (handshake and a full no-write rehearsal of the factory image, 5.2 s of 15); the final write has not been tested yet. Details and tool: [Network Recovery Through LAN1](#-network-recovery-through-lan1-u-boot-no-serial-console).

Full **hardware reverse engineering** and **OpenWrt porting project** for the **Tenda i29 (Hardware Revision V1.0 ONLY)** (Intel/Lantiq GRX350 `xrx500`, Wi-Fi 6 AX3000 `mtlk.ko`, `16 MiB` SPI NOR, factory OS **Intel UGW `19.07.1`** / Linux `4.9.206`). **Maintainer decision (2026-12-21): all development and validation tasks for Linux 4.9 are stopped.** Keep `main`/release `v1.0.0` as a reference for units still on Tenda's system. All active work and acceptance now target Linux `6.12` ([`docs/ROADMAP-LINUX-6.12-STABILITY.md`](docs/ROADMAP-LINUX-6.12-STABILITY.md)).

1. **Reference track (Linux `4.9.206` — `main` / `/overlay` stack, last hardware-tested through v4.2.0):** preserves factory Wi-Fi 6 and Intel PPA hardware offload, adds Dropbear SSH, hardened TLS, a native C telemetry daemon (`i29prod`), and a fast `/pro/` management console. No further 4.9 development, release or hardware validation is planned; the post-audit v4.3.0 work was never installed in stock flash.
2. **Target track: OpenWrt `25.12` / Linux `6.12` (`fix/audit-p0`):** documents the full hardware/software stack (U-Boot `0x5151`/`0x5252` LAN1 recovery, SPI NOR layout & `mtdsplit`, SoC pinmux/clock gates, Wave600 `cal_wlan0.bin`/`PSD.bin`, stock kernel modules, PCB `J1` UART) and develops a full OS replacement with a boot guard and rescue system. It has run on the project i29 behind the boot guard since 2026-12-20. Current gate results, known issues and any changes applied manually on the router are tracked in [`docs/STABILITY_STATUS.md`](docs/STABILITY_STATUS.md).

> [!IMPORTANT]
> - **Hardware Revision `V1.0` ONLY:** Check `Hardware Version: V1.0` on the physical label before flashing anything. Other revisions are incompatible and risk bricking the device.
> - **Validated Upgrade Baseline:** Developed and tested coming specifically from the **latest official stock Tenda i29 V1.0 firmware `V1.0.0.8(1975)`** (`US_i29V1.0in_V1.0.0.8(1975)`).
> - **No firmware image in Git:** you build from your own stock `.bin`, or download the prebuilt Telnet unlock image from the [`v1.0.0` release](https://github.com/morgeek/tenda-i29-OpenWRT/releases/tag/v1.0.0) (see [Quick Start](#-quick-start)). The only vendor binaries in the Git tree are the read-only analysis dumps in [`dumps/`](dumps/README.md) (bootloader and environment, never to be flashed). Try the UI with synthetic data on the **[Live GitHub Pages Demo](https://morgeek.github.io/tenda-i29-OpenWRT/)**.

---

## ✨ Key Features

*These are the features of the Pro stack on Tenda's 4.9 system, which is no longer developed. What the 6.12 image keeps of them: [`docs/FEATURES_6.12_PLAN.md`](docs/FEATURES_6.12_PLAN.md) and [`docs/STABILITY_STATUS.md`](docs/STABILITY_STATUS.md).*

- **Preserves Factory Wi-Fi 6 & Hardware Offload:** Keeps the stock `4.9.206` kernel, `mtlk.ko` AX3000 (`5 GHz 160 MHz` + `2.4 GHz`), and Intel `ppa_api.ko` / `MPEFW` offload (`2048/2048` entries) intact using `mips_mips32` (non-MIPS16) OpenWrt 19.07.1 packages.
- **Fast `/pro/` Console + Classic LuCI Material (`Morgeek's i29 Pro`):** Mobile-responsive & installable PWA (`sw.js` `i29pro-v4.2.3`, slide-in mobile drawer, labeled stacked tables, `EN/FR/DE/ES`, `1165` keys × 4 langs, `92/92` wired RPCs, dark/light, `⌘K` palette, Kiosk mode, smart AP reconnection banner & CSV telemetry export) with Live SVG Hardware/RF Topology Map, Top Talkers Airtime share, Live Network Activity Feed, Guided 1-Click Wi-Fi Troubleshooter, plain-language actionable alert explanations, Setup Wizard, dual-stack IPv6 tables & `br-lan` config, WAV600 zero-drop CSA (`802.11h`) / `nl80211` TX Power Limit (`20/23 dBm` EU/FR preset) / `802.11v` steer / `802.11k` Neighbor Reports w/ Multi-AP Fleet auto-sync / Wi-Fi 6 / 160 MHz Client Audit / HE station inspector & per-client sparklines / RF Grade (`A+`–`D`), CPUfreq profile switcher (`Performance` / `Balanced 600–800 MHz` / `Eco`), Federated Multi-AP Fleet view, Multi-PSK / QVLAN Matrix / Primary SSID / Radio / TX `%` / MAC filter / LAN / Guest VLAN editors, Walk-Test, and Wi-Fi QR generator.
- **Native C Telemetry & Passive Mini-NDR (`i29prod` v2.8.0):** Zero-fork `nl80211` station polling, 3-sensor thermal telemetry (SoC `gPVT` + `wlan0`/`wlan2` RF `gTemperature`), zero-fork sysfs `CPUfreq` MHz/governor telemetry, VAP `bssid` exposure for Multi-AP `802.11k` sync, live Intel PPA/MPEFW HW offload (`bridge_hw_pct` client bridge HW ratio + `hw_ratio_pct`, `/proc/ppa/api/session`), direct `/dev/switch_api/{0,1}` GSWIP `ioctl()` RMON/link telemetry (`~1 MiB` RSS), smart homelab BPF-filtered passive L2/DHCP anomaly radar v2 (ARP spoofing / IP conflicts, homelab single-DHCP false-positive guard + `/etc/i29pro_dhcp_allow` allowlist, Evil-Twin SSID detection, plus instant webhook push on new Mini-NDR alerts), zero-fork real-time `live_events` activity ring (`sta_join`/`sta_leave`/`band_move`/`dhcp_srv`/`arp_new`/`gw_flap`/`link_down`/`link_up`, plus a per-socket cable drop counter), 24 h in-RAM ring buffer (`0` flash writes), passive L2 ARP + `.lan` client naming, and Mini-SmokePing.
- **Hardened & Decloudified Stack:** Dropbear `2026.95` SSH (Ed25519 + ML-KEM-768 PQ KEX), `mbedtls 3.6.8 LTS` TLS 1.3 HTTPS (`redirect_https=1`) + native `i29acme` RFC 8555 ACME DNS-01 client (`31 KiB`), pure-Lua RFC 6238 TOTP 2FA on `/pro/`, 1-click L2 `ebtables` client pause, Security/Config Audit Log, secret-redacted UCI Config Drift viewer with custom clean baseline capture (`saveConfigBaseline`), `60 s` anti-lockout `configGuard` + `S09` boot rollback, `iptables` rate-limiting & LAN-only SSH (`br-lan`), Mini-IDS MAC allowlist, and vendor cloud/cron/scan cleanup.
- **Reproducible Tooling & CI:** Pure-Python `.ipk` + non-destructive `upgrade.sh` packager, GitHub Actions `.bin` builder w/ pre-baked EU/FR TX & `Balanced` CPUfreq defaults, Docker build container, C ASan/UBSan tests (`24/24` `i29prod` + `8/8` `i29acme`), Lua unit tests (`tests/test_rpcd.lua`), containerised integration tests driving the real rpcd plugin & installer (`tests/integration/`: 2FA gate, restore safety, Config Guard, conffiles), synthetic firmware build verification (`tests/test_firmware_build.py`), and desktop + mobile (`375×812`/`360×800`) Playwright Chromium E2E tests.

---

## 🧪 What Was Tested on Real Hardware vs. CI / Static Only

> **"Tested on Real Hardware" means up to v4.2.0 for the stock-system stack.** The v4.3.0 audit fixes, the new web stack (uhttpd/rpcd from OpenWrt 25.12) and `ca-bundle` 20261203 pass CI, including a QEMU MIPS router, and ran on the i29 from RAM, but were never installed on Tenda's system: since 2026-12-20 the project's i29 runs the Linux 6.12 image instead ([state](docs/ROADMAP.md)).

| Scope | Status | Verification Details |
|---|---|---|
| **Unlock Image (`build_final.py`)** | ✅ **Tested on Real Hardware** | Flashed via stock Tenda `V1.0.0.8(1975)` web UI on `i29 V1.0`; `/rom` Telnet unlock + clean JFFS2 `/overlay` verified. |
| **Full Pro `/overlay` Stack (`deploy_pro_stack.sh` + `harden_pro.sh`)** | **Tested on Real Hardware through v4.2.0** | `mips_mips32` zero-MIPS16 `.ipk`s, Dropbear `2026.95` key-only SSH (Ed25519 + ML-KEM-768 PQ KEX), `mbedtls 3.6.8` TLS 1.3 HTTPS + redirect, `i29acme` `cert-info` & Let's Encrypt Staging DNS-01 self-test (`ES256`/`SAN`/`libcurl.so.4`), LuCI Material, `/pro/` `esbuild`-minified PWA (`sw.js`, `71/71` RPCs), Multi-PSK (`wpa_psk_file`), QVLAN Matrix validation, WAV600 HE/DFS/160 MHz audit & `802.11k` neighbor reports, zero-drop `nl80211` `20/23 dBm` EU/FR TX limits & CPUfreq profiles, `i29prod` v2.5.0 (`nl80211`, 3-sensor thermal, CPUfreq, `bridge_hw_pct`, direct GSWIP `ioctl()`, smart homelab Mini-NDR v2, `live_events`, `.lan`, IPv6 NDP, SmokePing) running live in AP Bridge mode. |
| **Editors, Safety Guards & Endpoints** | **Mixed validation** | Primary SSID / Radio / TX `%` and `nl80211` limit / CPUfreq / MAC filter / LAN editors, TOTP vectors, L2 pause/audit/fleet/NDR/config-baseline RPCs, `configGuard`, `restoreBackup` and Bearer endpoints. The v4.2-era functions were tested on hardware; post-audit server-side 2FA, restore, rollback and endpoint fixes passed CI/QEMU and the RAM trial, but were not installed in stock flash. |
| **Hardening, Offload & Stress Tests** | ✅ **Tested on Real Hardware** | Decloudification, `iw_scan.sh` neutralization, `steerd` + `msgd`/`msgagent`, RPS on `CPU1`, AP kernel module reclaim, cold-reboot persistence, `iperf3`, 15-min TX-limit & CPUfreq soak, and thermal stress verified live. |
| **Wi-Fi Router Mode (`AP Bridge → Router` cutover)** | 🧪 **CI / Static / Negative Only** | Input/VLAN validation tested live (safe negative checks), UI & `60 s` guard verified in Playwright E2E, `td_client_ip` `:67` stop/restore wired in code — **live NAT/DHCP Router cutover not run on production AP**. |
| **All-in-One SquashFS `.bin` (`build_pro_firmware.py`)** | 🧪 **CI / Synthetic Build & Static Only** | `i29_pro.bin` passes `verify_core.py` + CI synthetic SquashFS rebuild test (`tests/test_firmware_build.py`, uImage magic, `0xebb480e0` CRC, XZ SquashFS `-b 262144`, `ubus_prefix /ubus`, MbedTLS 3.6.8, zero MIPS16 ELFs, boot invariants) — **all-in-one `.bin` not yet flashed end-to-end on hardware**. |

---

## ⚖️ Stock vs. i29 Pro (At a Glance)

| Area | Stock Tenda i29 V1.0 | i29 Pro |
|---|---|---|
| **Web UI & Telemetry** | GoAhead HTTP + vendor forms | `esbuild`-Minified `Morgeek's i29 Pro` PWA (`sw.js`, `4` langs, `1165` keys/lang, `92/92` RPCs, Live SVG Topology, Events & Guided Wi-Fi Troubleshooter) + LuCI Material + `i29prod` v2.8.0 |
| **Remote Access & TLS** | Telnet locked, HTTP only | Dropbear `2026.95` SSH (`:22`, Ed25519 + PQ KEX) + `mbedtls 3.6.8` TLS 1.3 HTTPS (`:443`) + `redirect_https=1` |
| **Vendor Cloud & Cron** | Cloud daemons, Sunday reboot, 15-min scan | Decloudified (`steerd` local IPC kept), forced reboot & periodic scan removed |
| **Safety & Rollback** | None | `iptables` rate-limits, `60 s` `configGuard`, `S09` boot rollback, `.tar.gz` backup/restore |
| **Wi-Fi 6 & PPA Offload** | `mtlk.ko` + Intel `PPA/MPEFW` | 100 % preserved + Direct SSID / Radio / TX `%` / MAC Filter / Guest VLAN / Schedule |
| **Homelab & Monitoring** | None | Bearer-only Prometheus + JSON API, Grafana (`16` panels), Home Assistant YAML, `ntfy.sh` |
| **Live Resources** | `~33.3 MiB` free RAM | `~37.8–38.5 MiB` `MemAvailable` (`+4.5–5.2 MiB`), `~1.1 MiB` live / `~3.4 MiB` `.bin` free `/overlay` |
| **Flash Partitions (16 MiB SPI NOR)** | `kernel` 2 MiB @`0x100000` · `rootfs` 12 MiB @`0x300000` · `/overlay` JFFS2 3 MiB @`0xD00000` (top 1 MiB aliased by `res`) | **Unchanged** — same stock layout and `4.9.206` kernel; only the SquashFS content and `/overlay` differ (see below) |

### 🗂️ Flash Partitions: Stock vs. Each Image

| Range | Stock Tenda `V1.0.0.8` | Unlock image `v1.0.0` · Pro `/overlay` stack · `i29_pro.bin` | Linux 6.12 image with boot guard (installed on the project's i29 since 2026-12-20) |
|---|---|---|---|
| `0x000000–0x0FFFFF` (1 MiB) | 🔒 U-Boot 512 KiB · env A/B 2×128 KiB · Wi-Fi calibration 256 KiB | 🔒 Same, never written | 🔒 Same, never written |
| `0x100000–0x2FFFFF` (2 MiB) | `kernel`: Linux `4.9.206` uImage | Same stock kernel | `guard` 64 KiB @`0x100000` · `rescue` 3008 KiB @`0x110000` (up to `0x3FFFFF`), both written once at install |
| `0x300000–0xCFFFFF` (10 MiB) | `rootfs`: SquashFS `/rom` (~8.75 MiB used) | Rebuilt SquashFS (`-b 262144`): Telnet unlock, or Pro packages baked in (`i29_pro.bin`) | `bootstate` 64 KiB @`0x400000` (boot-attempt journal) · `firmware` from `0x410000`: OpenWrt 6.12 kernel + rootfs + `/overlay` back to back (~11.8 MiB in total, sysupgrade) |
| `0xD00000–0xFFFFFF` (3 MiB) | `rootfs_data`: JFFS2 `/overlay` at a fixed offset (`res` aliases its last 1 MiB) | Same; the Pro stack lives here (~1.1 MiB free) | End of `firmware` · `cfg` 2×64 KiB @`0xFE0000` (settings backup, `i29-cfgbackup`) |

📌 The stock-based images keep Tenda's partition table as is: they flash through Tenda's own upgrade page and stay within what U-Boot's LAN1 recovery writes. The 6.12 layout ([`research/kernel-6.12/antibrick/layout.h`](research/kernel-6.12/antibrick/layout.h)) replaces everything above 1 MiB to make room for a rescue system and a bigger `/overlay`; it has been on the project's i29 since 2026-12-20. Details: [`docs/HARDWARE_AND_ARCHITECTURE.md`](docs/HARDWARE_AND_ARCHITECTURE.md).

Full `iperf3`, per-CPU RPS, thermal, and HTTP/ubus latency benchmarks are recorded in [`docs/FACTORY_VS_PRO_COMPARISON.md`](docs/FACTORY_VS_PRO_COMPARISON.md).

---

## 🔬 Hardware Reverse Engineering & Linux `6.12` Progress

- **Latest read-only findings ([`docs/HW_FINDINGS_2026-12-20.md`](docs/HW_FINDINGS_2026-12-20.md)):** full 21-register SoC probe (`N1` `PINMUX_32/33_MDIO_R = 0x1`, `K3` `CGU_GATES_1 = 0x1ef27fe4`, `CGU_GATES_2 = 0x02020002`), `ltq_swreset` confirmed unbound (nothing to port), live GPIO snapshot, Wave600 PCIe config space, SPI NOR `64 KiB` erase geometry, U-Boot env recovery commands, real `cal_wlan0.bin` validated via `wav600_cal_check` (**`RESULT: PASS`** on both `wave600_wifi` and `iwlwav-dev`), `PSD.bin` v133 verified, and offline ELF analysis of 6 stock kernel modules (including `mtlk.ko`).
- **Live AQM check (`4.9.206`):** `sch_pie` (`4.4 KiB`) is built-in/loaded and attaches cleanly on `wlan2.1`.
- **First flash gate:** Installation conditions and their evidence are tracked in [`docs/FIRST_FLASH_6.12.md`](docs/FIRST_FLASH_6.12.md). Current release criteria and remaining work are tracked in [`docs/STABILITY_STATUS.md`](docs/STABILITY_STATUS.md) and [`docs/PATH_TO_THE_GOAL.md`](docs/PATH_TO_THE_GOAL.md).
- **PPA replacement is not validated yet:** the 6.12 CI image contains the GRX500 PAE driver and nft flow-offload modules, but `flow_offloading_hw` remains disabled: its Wi-Fi flow-setup bug is fixed in code only, and the PAE takes routed traffic only while the i29 is a bridge. The hardware road for a bridge is studied on branch `agent/T71-hw-offload`, not tried on the board. No hardware session or throughput parity with stock PPA has been demonstrated ([status](docs/STABILITY_STATUS.md)).
- **2026-12-22, unchanged CI images in flash (`c234dd0`, then `d3a1ee2`):** broadcast and multicast reach Wi-Fi clients, `reboot` works after a firmware recovery, phone on 5 GHz at `267.8` / `289.2` Mb/s, Internet through LAN1 at `293-362` / `323-358` Mb/s (limited by one CPU core). The Wi-Fi firmware asserts have not come back since their fix is installed (42 min); a night must confirm it.
- **Live Linux `6.12.112` / OpenWrt `25.12.6` (from RAM, then installed in flash, 2026-12-20; Wi-Fi 6 on both bands with real clients):** booted cleanly on real i29 V1.0 (`4/4` CPUs, `lan0` + `lan1` `1 Gbps`, `SSH`, `/pro/` HTTP `200` in `14.8 ms`, `VLAN 802.1Q` + `nftables`, `cpufreq 800/600/150 MHz`, LEDs, `Wave600` Milestones `1/2/4 PASS` + antenna control `0x5↔0x1` / `0xa↔0x2` + `HE160`).
- **Verified UART `J1` pinout (`115200 8N1`, `3.3 V` TTL — front PCB `10049638 V1.0`, between inductors `100` & `4R7`; the console works since 2026-12-20):** by position, from the end with the `J1` marking: **GND** (next to the marking), **RX**, **TX**, then the **square pad = 3.3 V, never connected** (`TX` is the i29's output: it goes to the adapter's RX).
  ```text
  [inductor 100]
  [square] ■  3.3 V  <── DO NOT CONNECT (linked to TP5)
  [next]   ○  TX     ───► Adapter RX
  [next]   ○  RX     ◄─── Adapter TX
  [last]   ○  GND    ───  Adapter GND (linked to TP31), next to the "J1" marking
    "J1"  [inductor 4R7]
  ```
- **Objective, plan & results:** [`docs/ROADMAP-LINUX-6.12-STABILITY.md`](docs/ROADMAP-LINUX-6.12-STABILITY.md) · [`docs/PATH_TO_THE_GOAL.md`](docs/PATH_TO_THE_GOAL.md) · [`docs/STABILITY_STATUS.md`](docs/STABILITY_STATUS.md).

---

## ⚙️ How It Works

The i29 boots in three stages, and the project changes only what it needs to at each one:

```
SPI NOR 16 MiB
 0x000000 uboot ─ ubootconfigA/B ─ calibration     never written by this project
 0x100000 kernel (2 MiB, Tenda 4.9.206)            kept byte-identical
 0x300000 rootfs (SquashFS, read-only)             repacked once by build_final.py
 0xD00000 rootfs_data (JFFS2 /overlay, 3 MiB)      where the Pro stack lives
```

1. **U-Boot** (`2016.07-INTEL`, Tenda build) counts down 5 s, opens a short **network recovery window on LAN1** (see below), then loads the 2 MiB kernel from `0x100000`.
2. **Tenda's Linux `4.9.206`** keeps every proprietary driver that makes the hardware useful: Wi-Fi 6 (`mtlk.ko`), switch and PPA hardware offload (`ppa_api.ko`, firmware on the fourth CPU thread).
3. **The root file system** is the factory SquashFS (**Intel UGW `19.07.1`**, `r10911-c155900f66`, `v19.07.1_intel`, target `intel_mips/xrx500`, arch `mips_24kc_nomips16` — a vendor fork of OpenWrt `19.07.1` with **no LuCI** and Tenda's proprietary GoAhead UI on top), rebuilt once by [`build_final.py`](build_final.py) to open a root login. Everything else (Dropbear, **LuCI** from `packages/luci/`, `/pro/`, `i29prod`) is installed into the writable `/overlay`, so the factory files stay underneath and a wipe of the overlay brings the device back to the unlocked base. That is why the LuCI footer reads `Powered by LuCI openwrt-19.07 branch (git-22.115.68448-712bc8e) / UGW 19.07.1 r10911-c155900f66 v19.07.1_intel`: the first half is the LuCI package installed by this toolkit, and the second half is Tenda's own `/etc/openwrt_release`.

On Tenda's system, the web upgrade of the stock firmware (`flash_upgradefw_ap`) is the flashing path, and it never touches the first 1 MiB of flash. The full Linux 6.12 image went in only after recovery paths were proven on the board (serial console with U-Boot TFTP, the boot guard and its rescue system; [`docs/ROADMAP.md`](docs/ROADMAP.md), gate G2); the LAN1 work below is the way back without a serial console.

---

## 🛟 Network Recovery Through LAN1 (U-Boot, No Serial Console)

**New finding of this project:** the i29's U-Boot contains Tenda's raw-Ethernet upgrade listener, and it answers **on the LAN1 socket**, at every power-on, with no button, no serial console and no setting to change. The only public trace we found is a serial log of the Tenda TX9, same GRX500 chip, showing `Wait for upgrade... use GRX500-Switch` and `tenda upgrade timeout.` ([OpenWrt forum](https://forum.openwrt.org/t/tenda-tx9-grx500/137905)). As far as we could find (2026-12-18), nobody had published the protocol, the port it listens on, or a tool to use it, for the i29 or any other model.

- **Where:** only **LAN1** (`eth0_4`, port 5 of the internal L switch). U-Boot never brings up the other switch, so **LAN0 (the PoE/DATA socket, `eth1`) stays deaf** under U-Boot: the injector stays there, for power only, and the PC gets its own cable in LAN1.
- **When:** after the 5 s autoboot countdown, before the kernel is read. No reply comes unless the PC asks first: U-Boot sends nothing on its own.
- **Protocol** (found by disassembly of the dumped U-Boot, [`docs/UBOOT_RECOVERY_G2.md`](docs/UBOOT_RECOVERY_G2.md#3-protocol-and-addressing--raw-ethernet-no-iptftphttp-high-confidence-on-the-layout)): Ethernet frames with EtherType **`0x5151`** (control) and **`0x5252`** (data), payload starting with `"TENDA_UPGRADE"`. The PC sends a type `1` request; U-Boot answers type **`0x0d`** and then accepts the image in 1 KiB pieces, each acknowledged, within a 15 s window. The image is the official Tenda `.bin` as it is; U-Boot writes it from `0x100000` up only when the piece marked "last" arrives.
- **Why it is safe to try:** this path cannot write below `0x100000`, so `uboot`, its environment and `calibration` are out of its reach. A request alone, or a transfer that stops before the last piece, writes nothing; U-Boot then waits until the power is cut.

### What was proven on the board (2026-12-18)

Bench session with the maintainer at the router, Mac with a USB-C Ethernet adapter in LAN1 ([`docs/BENCH_RESULTS_2026-12-18.md`](docs/BENCH_RESULTS_2026-12-18.md#part-c-u-boots-network-recovery-on-lan1)):

| Test | Result |
|---|---|
| LAN1 under Linux | `eth0_4`, 1000 Mb/s full: LAN0 = `eth1` (PoE), LAN1 = `eth0_4`, now seen, not deduced |
| Listening only, at power-on | Nothing from U-Boot, as expected: it only answers |
| Recovery request (type `1`) at power-on | **U-Boot answered**: `et=0x5151 type=0x0d payload "TENDA_UPGRADE"`, about 26 s after the tool started. Nothing written; normal start after a manual power cycle |
| `tenda_restore.py rehearse` with the 10.96 MB factory file | **Passed: the whole file fits in the window, 5.2 s of the 15 s allowed.** Everything but the last piece was sent, so nothing was written; `uboot`, environment, `calibration`, `kernel` and `res` read back byte-identical afterwards |
| `tenda_restore.py write` (erase + last piece) | **Never run on the board.** Only tested on the real U-Boot code in an emulator ([`tests/test_tenda_restore.py`](tests/test_tenda_restore.py)) |

Earlier attempts got no answer because they went through the PoE socket (`eth1`), which U-Boot leaves off.

### The tool: [`tools/tenda_restore.py`](tools/tenda_restore.py)

macOS (`/dev/bpf`) or Linux (`AF_PACKET`), as root, cable from the PC to **LAN1**:

```sh
python3 tools/tenda_restore.py check FACTORY.bin                               # checks the file only
sudo python3 -I tools/tenda_restore.py rehearse <iface> FACTORY.bin --mac <i29-MAC>   # all but the last piece: writes nothing
sudo python3 -I tools/tenda_restore.py write <iface> FACTORY.bin ERASE             # erases and writes: never tested on the board
```

Start the tool, **then** power the i29 on; cut the power afterwards in every case, U-Boot waits for it. Because U-Boot checks neither order nor duplicates, the tool numbers every piece in bytes U-Boot echoes back, compares them with U-Boot's own count before sending the last piece, and never sends a piece twice. It refuses any file but the known factory one unless `--other-image` is given, and refuses anything larger than U-Boot erases (`0xC00000`). For the read-only handshake alone, [`tools/hwtest/uboot_lan1.sh`](tools/hwtest/uboot_lan1.sh) can only send the type `1` request.

> [!WARNING]
> Gate G2 is **not held** yet: the handshake and the full-speed transfer are proven, the erase and write are not. Until a `write` has been done once with a known-good image, this is not a recovery path to rely on, and [`AGENTS.md`](AGENTS.md) rule 4 still applies.

---

## 📸 Screenshots (`/pro/` Console)

Rendered with synthetic demo telemetry (no personal SSIDs, MACs, keys, or hostnames), on 2026-12-14: the pages added on 2026-12-19/20 ([parity list](docs/STOCK_UI_PARITY.md)) are not shown.

| Dark Mode (`EN`) | Light Mode (`FR` — `EN/FR/DE/ES`) |
|---|---|
| ![Overview Dark EN](docs/screenshots/pro-overview-dark-en.png) | ![Overview Light FR](docs/screenshots/pro-overview-light-fr.png) |

| Wi-Fi Clients (`RF Score` & `.lan` Names) | Wi-Fi, VLAN & RF (`TX %` & Scan) |
|---|---|
| ![Wi-Fi Clients](docs/screenshots/pro-clients-dark-en.png) | ![Wi-Fi VLAN RF](docs/screenshots/pro-wifi-dark-en.png) |

| System & Native `i29prod` Daemon | Admin, Hardening & 60s Guard |
|---|---|
| ![System and Native Daemon](docs/screenshots/pro-system-dark-en.png) | ![Admin and Security](docs/screenshots/pro-security-dark-en.png) |

---

## 🚀 Quick Start

> **Root password policy:** Image builders require a `>= 12`-char password (`TELNET_PW` / `ROOT_PW`) or generate a one-time 16-char random password if omitted. The prebuilt images of the older releases were built with the former default **`Tenda`** (`v1.0.0` Telnet unlock image, `v3.0.0` `i29_pro.bin`): change it with `passwd root` at first login.

> [!WARNING]
> ⚠️ **Prebuilt unlock image (`v1.0.0` release): modified firmware, flash at your own risk.**
> The [`v1.0.0` release](https://github.com/morgeek/tenda-i29-OpenWRT/releases/tag/v1.0.0) ships `US_i29V1.0in_V1.0.0.8_telnet_access.bin`: Tenda's official `V1.0.0.8` firmware repacked by `build_final.py --b256` to open **root Telnet on the LAN only**. It is **not** the original Tenda firmware; it is the exact image flashed on the maintainer's own i29 V1.0 to get the first Telnet access, through which SSH was then installed.
> - Hardware **`V1.0` only**, flash over wired Ethernet from the stock web UI. Unofficial, no warranty, a bad flash can brick the router.
> - Root login over LAN Telnet: `root` / **`Tenda`**. Change it at once with `passwd root`, then install SSH and close Telnet.
> - SHA-256: `f019da8c76491607b5bc888a992ec262af0699d8854900da09110055f941b881`

1. **Path A — Hardware-Tested `/overlay` Install (from stock `V1.0.0.8(1975)`):**
   Build the unlock image from your own official stock `.bin` (or use the prebuilt [`v1.0.0`](https://github.com/morgeek/tenda-i29-OpenWRT/releases/tag/v1.0.0) image above), flash it via the stock Tenda web UI over wired Ethernet, back up MTD partitions, and run [`tools/deploy_pro_stack.sh`](tools/deploy_pro_stack.sh):
   ```sh
   sudo -E TELNET_PW='<Strong12CharPassword>' python3 -I build_final.py ORIG_1975.bin unlock_b256.bin
   # Copy repo + compiled i29prod (bin/i29prod) to /tmp/pro on the router, then run:
   sh /tmp/pro/tools/deploy_pro_stack.sh --ap-mode --debloat --port80 --harden
   ```
   Full step-by-step instructions and SHA-256 package table: [`docs/PRO_STACK_AND_DEPLOYMENT.md`](docs/PRO_STACK_AND_DEPLOYMENT.md).

2. **Path B — Non-Destructive Upgrade (Existing Pro Installs):**
   Download `i29-pro-upgrade-*.tar.gz` from [GitHub Releases](https://github.com/morgeek/tenda-i29-OpenWRT/releases) (or the `i29-pro-packages` artifact from `Build i29prod`), extract to `/tmp/` on the router, and run `sh upgrade.sh` (preserves `/etc/config`, Wi-Fi, and SSH keys).
   Check the download first against the release's `SHA256SUMS` asset: `sha256sum -c SHA256SUMS --ignore-missing` (Linux) or `shasum -a 256 -c SHA256SUMS --ignore-missing` (macOS). The [`release-checksums.yml`](.github/workflows/release-checksums.yml) workflow adds that file to every published release; run it by hand for older ones.

3. **Path C — Experimental All-in-One `.bin` (`Build Pro Firmware`):**
   Fork this repo, add secret `ROOT_PW` (`>= 12` chars), and run **Actions → Build Pro Firmware (.bin)** with your official stock `V1.0.0.8(1975)` URL + `sha256` (or run [`tools/build_pro_firmware.py`](tools/build_pro_firmware.py) / [`Dockerfile`](Dockerfile) on Linux).

---

## 📚 Documentation

| Document | Contents |
|---|---|
| [`CHANGELOG.md`](CHANGELOG.md) | Release notes & upgrade notes (v4.3.0 audit hardening, unreleased; the 6.12 work of `fix/audit-p0`) |
| [`VERIFIED_FACTS.md`](VERIFIED_FACTS.md) | Authoritative binary proofs, live measurements & boot invariants |
| [`AGENTS.md`](AGENTS.md) | Contributor rules, MIPS32 ABI & recovery references |
| [`docs/PRO_STACK_AND_DEPLOYMENT.md`](docs/PRO_STACK_AND_DEPLOYMENT.md) | `.ipk` SHA-256 inventory, post-flash steps & firmware builder |
| [`docs/FIRMWARE_DISTRIBUTION_SPEC.md`](docs/FIRMWARE_DISTRIBUTION_SPEC.md) | Turnkey `i29_pro.bin` distribution architecture, remaining backlog & UART flash gate |
| [`docs/FACTORY_VS_PRO_COMPARISON.md`](docs/FACTORY_VS_PRO_COMPARISON.md) | Full `iperf3`, RPS CPU/IRQ, thermal & RPC benchmarks |
| [`docs/HARDWARE_AND_ARCHITECTURE.md`](docs/HARDWARE_AND_ARCHITECTURE.md) | SoC, `mtdparts`, switch split, Wi-Fi 6 & PPA details |
| [`docs/FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md`](docs/FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md) | Tenda `0x40` header, `0xebb480e0` CRC, upload & config format |
| [`docs/HOME_ASSISTANT.md`](docs/HOME_ASSISTANT.md) | Prometheus, Grafana v4 JSON, Home Assistant YAML & `ntfy.sh` |
| [`docs/AGENT_TASKBOARD.md`](docs/AGENT_TASKBOARD.md) | Open tasks & rules for agents working in parallel (own branches, draft PRs) |
| [`docs/WIFI_6.12_PARITY.md`](docs/WIFI_6.12_PARITY.md) | Wi-Fi feature scope, evidence and acceptance plan for Linux 6.12 |
| [`docs/README.md`](docs/README.md) | Index of the documents; dated ones are in [`docs/history/`](docs/history/README.md) |
| [`docs/ROADMAP-LINUX-6.12-STABILITY.md`](docs/ROADMAP-LINUX-6.12-STABILITY.md) | The objective: stability of the Linux 6.12 image; results in [`docs/STABILITY_STATUS.md`](docs/STABILITY_STATUS.md) |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Current state, open milestones, decisions & what waits for the maintainer |
| [`docs/DELIVERED.md`](docs/DELIVERED.md) | Historical delivery notes for the Linux 4.9 / Pro stack through v4.2.x |
| [`docs/PACKAGE_MODERNIZATION_M6.md`](docs/PACKAGE_MODERNIZATION_M6.md) | Historical 4.9 package inventory and modernization work; no further 4.9 tasks |
| [`docs/history/KERNEL_FEASIBILITY_G1.md`](docs/history/KERNEL_FEASIBILITY_G1.md) | Linux 6.12 research of 2026-12-15 (history): verdict, research log |
| [`docs/history/CONTROL_SURFACE_MAP.md`](docs/history/CONTROL_SURFACE_MAP.md) | Layer-by-layer map of the device on 2026-12-15 (history), with links to the hardware and bootloader analyses |
| [`docs/RECUPERATION_LAN1.md`](docs/RECUPERATION_LAN1.md) | Community guide (French): recovering an i29 through LAN1 with `tenda_restore.py`, step by step |
| [`docs/UBOOT_RECOVERY_G2.md`](docs/UBOOT_RECOVERY_G2.md) | U-Boot's Tenda network recovery on LAN1: disassembly, protocol, emulation, sender tool |
| [`docs/BENCH_RESULTS_2026-12-18.md`](docs/BENCH_RESULTS_2026-12-18.md) | Bench session of 2026-12-18: cables, LAN1, reset button, U-Boot handshake and rehearsal on the board |
| [`docs/history/LOW_LEVEL_FEASIBILITY.md`](docs/history/LOW_LEVEL_FEASIBILITY.md) | `nl80211`, GSWIP `ioctl()`, `EIP-97` & platform limits, 2026-12-15 (history) |

---

## 🛡️ Safety & Recovery

- **Strict compatibility:** **Hardware Version `V1.0` ONLY**, tested from official stock **`V1.0.0.8(1975)`**.
- **Flashing precautions:** Always use wired Ethernet, stable power, and take a full `16 MiB` SPI backup (`mtd0`) before modifying `/overlay` or flashing custom images.
- **Bootloader protection:** Web upgrades (`flash_upgradefw_ap`) never touch `uboot`, `ubootconfigA/B`, or `calibration`.
- **Recovery paths:** no failsafe on the stock system (its start-up hook is disabled; the `reset` button held 8 s is a factory reset). Without the serial console, U-Boot's Tenda network listener on **LAN1** answers at power-on (handshake and full rehearsal proven 2026-12-18, write never tested: [above](#-network-recovery-through-lan1-u-boot-no-serial-console)). The other way back is the `3.3 V` UART serial (`ttyLTQ0`, `115200 8N1`, header `J1`, [pinout](docs/UART_AND_PORTS_2026-12-16.md#1-serial-port-j1)) with U-Boot TFTP (`update_kernel` / `update_rootfs`); the serial console works since 2026-12-20 (boot log and U-Boot prompt).

---

## 📜 License

The original code of this repository (scripts, `luci-app-i29-pro`, `i29prod`, `i29acme`, build tooling and documentation) is licensed under the **GNU General Public License v2.0 only** — see [`LICENSE`](LICENSE).

The bundled OpenWrt packages under [`packages/`](packages) keep their own upstream licenses (declared in each `.ipk` `control` file, e.g. GPL-2.0 for dnsmasq, LGPL-2.1 for libubus, MIT for Dropbear, Apache-2.0 for LuCI); their sources are the pinned upstream releases fetched by the `build-*.yml` workflows. The Git tree contains no flashable firmware. The [`v1.0.0` release](https://github.com/morgeek/tenda-i29-OpenWRT/releases/tag/v1.0.0) distributes, by the maintainer's decision, a modified Tenda firmware (`US_i29V1.0in_V1.0.0.8_telnet_access.bin`, Telnet unlock), and the `v3.0.0` release an `i29_pro.bin`; both contain Tenda/Intel proprietary code not covered by the GPL. The analysis dumps in [`dumps/`](dumps/README.md) contain Tenda/Intel proprietary code, are not covered by the GPL, and were published by the maintainer's decision.
