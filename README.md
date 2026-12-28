# i29 Pro: firmware for the Tenda i29 V1.0, based on OpenWrt

> i29 Pro is an independent project based on [OpenWrt](https://openwrt.org/). It is not affiliated with, produced by or endorsed by the OpenWrt project.

> 🛟 **Guide en français : [récupérer un i29 par le port LAN1, sans console série](docs/guides/RECUPERATION_LAN1.md)** · 🖥️ **[Try the live `/pro/` interactive demo](https://morgeek.github.io/tenda-i29-OpenWRT/)** (runs in your browser, no hardware required).

This project replaces the whole system of the **Tenda i29, hardware revision V1.0 only** (Intel GRX350, Wi-Fi 6 AX3000, 16 MiB of flash, 128 MiB of memory) by **OpenWrt 25.12 on Linux 6.12**, with a boot guard, a rescue system and its own web page, `/pro/`.

> [!WARNING]
> **This is a test version.** It runs every day on one i29, the maintainer's. It has not passed its [release criteria](docs/STATUS.md#release-criteria) yet, and no 6.12 image is published: the release `v5.0.0` holds the source only. Read the known defects below before you install anything.

## State

It runs every day as the main home Access Point on one Tenda i29 V1.0 (17 devices on 2.4 GHz, up to 7 on 5 GHz). Full measurements, dates and logs: [`docs/STATUS.md`](docs/STATUS.md).

- **Working daily:** Wi-Fi 6 on 2.4 & 5 GHz (WPA2/WPA3, multi-SSID + guest/IoT isolation), 1 Gb/s hardware-offloaded wired bridge, `/pro/` web UI (HTTPS + TOTP), Home Assistant (MQTT), `apk` package manager (`8,954` packages), automatic 3-boot rescue system, and settings-preserving `sysupgrade` / `/pro/` updates.
- **In progress:** `v6` validation (adding WAN egress buffering from upstream `alpha-7`), 72 h stability soak, and preparing the first complete binary release.
- **Planned later:** Experimental Router Mode (separate from AP mode) and Wi-Fi Client Mode.

| Works on the i29 | |
|---|---|
| Wi-Fi 6 on both bands, WPA2 and WPA3 | Phone 5 GHz `HE80`: **`515.9 Mbps` DL / `319.0 Mbps` UL / `12 ms`**; wired → 5 GHz: **`461.3 Mb/s`**; multi-SSID & IoT isolation (`block_lan` / `local_only`) verified live; `HE160` opt-in (`HE80` default) |
| Both Ethernet ports at 1 Gb/s | **`929–941 Mb/s`** (`0` drops, hardware bridge offload on by default) |
| Boot guard and rescue system | Three failed starts boot into the SSH rescue system (`192.168.2.1`) automatically; recovery proven without a serial console |
| `/pro/`, Home Assistant (MQTT), `apk`, settings backup, upgrades | `apk update` works (`8,954` packages); `/pro/` upgrades keep settings and Wi-Fi firmware automatically. Untested features are [listed](docs/guides/I29_TRIALS.md#what-has-never-run-there) |

### Tenda Stock (4.9) vs i29 Pro (6.12)

| Feature | Tenda Stock (`4.9`) | i29 Pro (`6.12.122`) |
|---|---|---|
| Kernel & packages | Closed `Linux 4.9` | **OpenWrt `25.12` / `Linux 6.12.122`** + `apk` (`8,954` packages) |
| 5 GHz Wi-Fi 6 (`HE80`) | Stock AX3000 (not benchmarked) | **`515.9 / 319.0 Mbps`** (`12 ms`) phone, **`461.3 Mb/s`** wired → 5 GHz |
| Wired switching | Hardware switch | **`929–941 Mb/s`** (hardware bridge offload on by default, `0` drops) |
| Multi-SSID & IoT | Basic guest SSID | Multi-SSID on both bands + LAN isolation + **Local-Only IoT** (no Internet) + `HE160` opt-in |
| Safety & recovery | Stock U-Boot | Watchdog `10 s`, auto-rollback, **Rescue SSH (`192.168.2.1`)**, `4.1 s` freeze-free Wi-Fi recovery, native C thermal guard |
| Admin & Smart Home | Stock web UI + Tenda cloud | **`/pro/`** (7-tab UI v5, HTTPS, TOTP, **Home Assistant MQTT**, persistent Stealth LED) |

| Known defect | |
|---|---|
| **The network can stop while the system runs on:** cables and Wi-Fi, until a restart | Seen once, after 11 h 24 with an experimental path that is off since. Cause not proven ([D14](docs/STATUS.md#open-defects)) |
| **The Wi-Fi firmware can crash:** all devices reconnect within ~4–20 s | Freeze-free recovery proven live (`4.1 s`, `0` freeze); rare unreturned switch buffers during recovery are tracked ([D17](docs/STATUS.md#open-defects)) |
| **The Wi-Fi can stop passing traffic, or 5 GHz can become deaf,** until a restart | Each seen once ([D7, D11](docs/STATUS.md#open-defects)) |
| Another country, the "Auto" channel, channels 52 to 140 | `/pro/` guards unsafe combinations; `HE160` (ch 36, DFS `60 s`) is opt-in while `HE80` (`23 dBm`) is default |

**Before a release:** eight objectives, each with its measure, in [the plan](docs/PLAN.md#the-goal).

## Architecture

```mermaid
flowchart LR
    UB["Stock U-Boot + LAN1 Recovery (0x5151/0x5252)"] --> BG["Boot Guard (3-boot auto-rollback)"]
    BG -->|3 failures| RS["SSH Rescue System (192.168.2.1)"]
    BG -->|Normal boot| K["OpenWrt 25.12 / Linux 6.12.122 (GRX350)"]
    K --> HW["GSWIP-R Bridge Offload + WAV654 gen6b Wi-Fi 6"]
    K --> SVC["i29prod (C) + i29-mqttd (C) + rpcd/i29pro"]
    SVC --> UI["/pro/ Web UI (HTTPS + TOTP)"]
    SVC --> HA["Home Assistant (MQTT 5)"]
```

## Install (English — HW V1.0 only)

1. **Step 1 — Unlock Tenda i29 (from stock Tenda web UI):** Download `US_i29V1.0in_V1.0.0.8_telnet_access.bin` from the [`v1.0.0` release](https://github.com/morgeek/tenda-i29-OpenWRT/releases/tag/v1.0.0) and flash it over **wired Ethernet** from Tenda's web UI. This opens root Telnet on the LAN (`root` / `Tenda` — change password at once with `passwd root`).
2. **Step 2 — Install i29 Pro (`6.12` + `/pro/`):** Download the latest green `xrx500-6.12-i29-trim-research` artifact from [GitHub Actions (*Research - xrx500 Linux 6.12*)](https://github.com/morgeek/tenda-i29-OpenWRT/actions/workflows/research-kernel-xrx500.yml) and follow [the first-install guide](docs/guides/FIRST_FLASH_6.12.md). Because CI images cannot bundle Tenda's proprietary Wi-Fi blobs, [`tools/i29_prepare_install.py`](tools/i29_prepare_install.py) (or [`tools/i29_wifi_fw.py`](tools/i29_wifi_fw.py)) extracts the 9 Wi-Fi firmware files from Tenda's official `.bin` and injects them into the `tenda_i29-guard` image before flashing. **No serial console is required.**
3. **Step 3 — Future updates:** Once on i29 Pro `6.12`, upload any new `tenda_i29-guard` image from the **`/pro/` firmware page** (or `sysupgrade`) — settings and Wi-Fi firmware are preserved automatically.
4. **Emergency recovery (no serial console):** U-Boot listens on **LAN1** at every power-on for [`tools/tenda_restore.py`](tools/tenda_restore.py) ([guide](docs/guides/RECUPERATION_LAN1.md)), and the 6.12 rescue system starts automatically after 3 failed boots (`192.168.2.1` SSH).

## Installation (Français — HW V1.0 uniquement)

1. **Étape 1 — Débloquer le Tenda i29 (depuis l'interface Tenda d'origine) :** Télécharge `US_i29V1.0in_V1.0.0.8_telnet_access.bin` dans la [release `v1.0.0`](https://github.com/morgeek/tenda-i29-OpenWRT/releases/tag/v1.0.0) et flashe-le en **câble Ethernet** depuis l'interface web Tenda. Cela ouvre Telnet root sur le LAN (`root` / `Tenda` — change le mot de passe tout de suite avec `passwd root`).
2. **Étape 2 — Installer i29 Pro (`6.12` + `/pro/`) :** Télécharge le dernier artefact vert `xrx500-6.12-i29-trim-research` depuis [GitHub Actions (*Research - xrx500 Linux 6.12*)](https://github.com/morgeek/tenda-i29-OpenWRT/actions/workflows/research-kernel-xrx500.yml) et suis [le guide de première installation](docs/guides/FIRST_FLASH_6.12.md). Comme les images CI ne peuvent pas contenir les firmwares Wi-Fi propriétaires de Tenda, [`tools/i29_prepare_install.py`](tools/i29_prepare_install.py) (ou [`tools/i29_wifi_fw.py`](tools/i29_wifi_fw.py)) extrait les 9 fichiers Wi-Fi du `.bin` officiel Tenda et les injecte dans l'image `tenda_i29-guard` avant le flash. **Aucune console série n'est requise.**
3. **Étape 3 — Mises à jour suivantes :** Une fois sur i29 Pro `6.12`, il suffit d'envoyer la nouvelle image `tenda_i29-guard` depuis la **page Firmware de `/pro/`** (ou `sysupgrade`) — tes réglages et les firmwares Wi-Fi sont conservés automatiquement.
4. **Récupération d'urgence (sans console série) :** En cas de souci, U-Boot écoute sur le port **LAN1** à chaque allumage avec [`tools/tenda_restore.py`](tools/tenda_restore.py) ([guide pas à pas](docs/guides/RECUPERATION_LAN1.md)), et le système de secours `6.12` démarre tout seul après 3 échecs (`192.168.2.1` en SSH).

> [!IMPORTANT]
> **An image straight from the CI holds no Wi-Fi firmware:** Tenda's cannot be published. For a first installation, [`tools/i29_prepare_install.py`](tools/i29_prepare_install.py) injects the 9 Wi-Fi files from your official Tenda `.bin`. Subsequent upgrades on recent 6.12 images keep the Wi-Fi files automatically and refuse any image that would leave the i29 without Wi-Fi.
>
> **The first start has no password.** Set one at once.

> [!WARNING]
> **Prebuilt unlock image (`v1.0.0` release): modified firmware, flash at your own risk.**
> The [`v1.0.0` release](https://github.com/morgeek/tenda-i29-OpenWRT/releases/tag/v1.0.0) ships `US_i29V1.0in_V1.0.0.8_telnet_access.bin`: Tenda's official `V1.0.0.8` firmware repacked by `tools/tenda_unlock.py --b256` to open **root Telnet on the LAN only**. It is **not** the original Tenda firmware; it is the exact image flashed on the maintainer's own i29 V1.0 to get the first Telnet access, through which SSH was then installed.
> - Hardware **`V1.0` only**, flash over wired Ethernet from the stock web UI. Unofficial, no warranty, a bad flash can brick the router.
> - Root login over LAN Telnet: `root` / **`Tenda`**. Change it at once with `passwd root`, then install SSH and close Telnet.
> - SHA-256: `f019da8c76491607b5bc888a992ec262af0699d8854900da09110055f941b881`

## If it no longer answers

- **The rescue system** starts by itself after three failed starts, with SSH at `192.168.2.1` ([how](docs/guides/ANTIBRICK_DESIGN.md)). Proven on the i29.
- **The serial console** `J1`, `115200 8N1`, 3.3 V ([wiring, PCB photo and commands](docs/guides/UART_RAM_BOOT.md#1-what-you-need)). The square pad is 3.3 V: never connect it. Proven on the i29.
- **The network recovery of Tenda's U-Boot**, on the **LAN1** socket, at every power-on, without a button nor a console. **A finding of this project:** as far as we could find (2026-12-18), nobody had published its protocol, its socket or a tool, for the i29 or another model.
  The PC asks with raw Ethernet frames (`0x5151`, then `0x5252` for the data, "TENDA_UPGRADE"), and U-Boot takes the official `.bin` as it is. It cannot write below `0x100000`: U-Boot, its environment and the calibration of the Wi-Fi are out of its reach.
  On the i29, U-Boot answered and took a whole file in 5.2 s of the 15 allowed, without the last piece, so nothing was written. **The write itself was only tried in an emulator:** do not rely on it alone.
  The tool: [`tools/tenda_restore.py`](tools/tenda_restore.py). [Step by step, in French](docs/guides/RECUPERATION_LAN1.md) · [the protocol](docs/guides/UBOOT_RECOVERY_G2.md)

## Screenshots of `/pro/`

The pages of `/pro/` on Linux 6.12 (captured 2026-12-25, prior to the 7-tab UI v5 layout), with made-up data (no personal SSIDs, MACs, keys, or hostnames). "not tried on the i29 yet" marks what has only run in a simulator.

| Overview, dark | The same, light, in French (also in German and Spanish) |
|---|---|
| ![Overview, dark](docs/screenshots/6.12-overview-dark-en.png) | ![Overview, light, in French](docs/screenshots/6.12-overview-light-fr.png) |

| Wi-Fi clients | Wi-Fi networks and radios |
|---|---|
| ![Wi-Fi clients](docs/screenshots/6.12-clients-dark-en.png) | ![Wi-Fi networks and radios](docs/screenshots/6.12-wifi-dark-en.png) |

| System settings | Home Assistant |
|---|---|
| ![System settings](docs/screenshots/6.12-system-dark-en.png) | ![Home Assistant](docs/screenshots/6.12-homeassistant-dark-en.png) |

## Tenda's Linux 4.9 system

The Pro stack on top of Tenda's own system (Linux 4.9, releases up to v4.2.0) is **no longer developed**. Its programs, packages and build scripts are on the branch [`legacy`](https://github.com/morgeek/tenda-i29-OpenWRT/tree/legacy); its instructions stay here, in [`docs/history/PRO_STACK_4.9_README.md`](docs/history/PRO_STACK_4.9_README.md). These releases are not the 6.12 system described above.

## Documentation

| Page | Contents |
|---|---|
| [`docs/STATUS.md`](docs/STATUS.md) | **What is proven, what is not**, and the open defects |
| [`docs/PLAN.md`](docs/PLAN.md) | **The goal, the order, and all the open work** |
| [`docs/README.md`](docs/README.md) | The index: guides, reference pages, history |
| [`research/kernel-6.12/README.md`](research/kernel-6.12/README.md) | How the 6.12 image is built, and its patches |
| [`AGENTS.md`](AGENTS.md) | Rules for contributors |

## Credits

- **[mordesku/openwrt-tp-link-ax50](https://github.com/mordesku/openwrt-tp-link-ax50)** — Upstream community OpenWrt 25.12 / Linux 6.12 port for Intel GRX350 (`xrx500`) and `wave600_wifi`, including the `alpha-7` `EQM8 / TMU q28` WAN egress buffering (`lantiq,gswr-wan-eqm-route`) enabled in `v6`.

## License

The original code of this repository is licensed under the **GNU General Public License v2.0 only**: see [`LICENSE`](LICENSE).

- The Linux 6.12 image is built from the community port [mordesku/openwrt-tp-link-ax50](https://github.com/mordesku/openwrt-tp-link-ax50), at the commit named in the [build workflow](.github/workflows/research-kernel-xrx500.yml), with the patches of [`research/kernel-6.12/`](research/kernel-6.12/README.md). Patches taken from others name their author.
- An image is made of about 60 programs, each under its own license. [`tools/make_release.py`](tools/make_release.py) puts their list, their texts and the whole source beside the image, and refuses to make the folder if one is missing ([how](research/kernel-6.12/README.md#the-folder-of-a-release)).
- The packages of the 4.9 system are on the branch [`legacy`](https://github.com/morgeek/tenda-i29-OpenWRT/tree/legacy) and keep their own licenses.
- **One file of an image is not free software:** the microcode of its two network sockets, Intel's, without source. It is published by the maintainer's decision, and the GPL does not cover it. The Wi-Fi firmware is not in the image: each owner takes it from Tenda's file.
- The tree holds no firmware. Tenda's U-Boot, which some tests run in an emulator, is not in it: [`dumps/README.md`](dumps/README.md) says where they get it.
- The releases `v1.0.0` and `v3.0.0` hold, by the maintainer's decision, modified Tenda firmware with Tenda and Intel code that the GPL does not cover.
