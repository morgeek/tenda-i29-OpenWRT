# i29 Pro: firmware for the Tenda i29 V1.0, based on OpenWrt

> i29 Pro is an independent project based on [OpenWrt](https://openwrt.org/). It is not affiliated with, produced by or endorsed by the OpenWrt project.

> 🛟 **Guide en français : [récupérer un i29 par le port LAN1, sans console série](docs/guides/RECUPERATION_LAN1.md)** · 🖥️ **[Try the live `/pro/` interactive demo](https://morgeek.github.io/tenda-i29-OpenWRT/)** (runs in your browser, no hardware required).

This project replaces the whole system of the **Tenda i29, hardware revision V1.0 only** (Intel GRX350, Wi-Fi 6 AX3000, 16 MiB flash, 128 MiB RAM) by **OpenWrt 25.12 on Linux 6.12**, with a boot guard, a rescue system and its own web page, `/pro/`.

> [!WARNING]
> **This is a test version.** It runs daily as the maintainer's main AP (about 17 devices: up to 15 on 2.4 GHz and 7 on 5 GHz). It has not passed its [release criteria](docs/STATUS.md#release-criteria) yet, and no 6.12 image is published (`v5.0.0` holds source only).

## State

Tenda Stock (`4.9`) vs i29 Pro (`6.12.122`). Full measurements, dates and logs: [`docs/STATUS.md`](docs/STATUS.md). Open work & release goals: [`docs/PLAN.md`](docs/PLAN.md#the-goal). Untested features: [trial list](docs/guides/I29_TRIALS.md#what-has-never-run-there).

| Feature | Tenda Stock (`4.9`) | i29 Pro (`6.12.122`) |
|---|---|---|
| Kernel & packages | Closed `Linux 4.9` | **OpenWrt `25.12` / `Linux 6.12.122`** + `apk` (`8,954` packages) |
| 5 GHz Wi-Fi 6 (`HE80`) | 439 to 550 Mb/s from the Internet | **`515.9 / 319.0 Mbps`** (`12 ms`) phone, **`461.3 Mb/s`** wired → 5 GHz |
| Wired switching | Hardware switch | **`929–941 Mb/s`** (hardware bridge offload on by default, `0` drops) |
| Multi-SSID & IoT | Basic guest SSID | Multi-SSID on both bands + LAN isolation (`block_lan`) + Local-Only IoT. On the i29: a second network on 2.4 GHz with the LAN blocked, one phone. The rest on virtual machines |
| Safety & recovery | Stock U-Boot | Watchdog (a frozen system restarts within `35 s`), after 3 failed starts the **Rescue SSH (`192.168.2.1`)**, `4.1 s` freeze-free Wi-Fi recovery, C thermal guard |
| Admin & Smart Home | Stock web UI + Tenda cloud | **`/pro/`** (7-tab UI v5, HTTPS, TOTP, **Home Assistant MQTT**, persistent Stealth LED), settings-preserving upgrades |

| Known limits / tracked items | |
|---|---|
| **Rare switch buffer loss on Wi-Fi recovery** | Recovery is freeze-free (`4.1 s`); any unreturned switch buffers are tracked in `/pro/` and reclaimed on reboot ([T257](docs/STATUS.md#open-defects)) |
| **DFS radar channels (52–140) & country changes** | `/pro/` refuses them, and 160 MHz, until their [trial](docs/guides/I29_TRIALS.md) has passed. Default: `HE80`, channels 36 to 48 |
| **Router mode and Wi-Fi client mode** | In the setup wizard of `/pro/`, next to the access point: each mode keeps its settings, and one goes from one to another without losing any. Simulated; the client mode stays closed until its [trial](docs/guides/I29_TRIALS.md) on the i29 |

**In progress:** one image of the current code on the i29, its long runs, then the first complete binary release (`v6.0.0`).

## Architecture

```mermaid
flowchart LR
    UB["Stock U-Boot + LAN1 Recovery (0x5151/0x5252)"] --> BG["Boot Guard (counts failed starts)"]
    BG -->|3 failures| RS["SSH Rescue System (192.168.2.1)"]
    BG -->|Normal boot| K["OpenWrt 25.12 / Linux 6.12.122 LTS (GRX350)"]
    K --> ROM["9 Wi-Fi files in /rom (put there by the owner)"]
    K --> HW["GSWIP-R Offload + EQM8/TMU q28 + WAV654 (tx_frames=2048)"]
    HW --> ISO["Per-Wi-Fi netdev IoT Isolation (offload preserved)"]
    K --> SVC["i29prod (C: getHealth, Mini-NDR) + i29-mqttd (C) + rpcd/i29pro"]
    SVC --> UI["/pro/ Web UI (HTTPS, TOTP, UniFi-inspired CSS, i18n-*, qr.js)"]
    SVC --> HA["Home Assistant (MQTT 5)"]
```

## Install (English — HW V1.0 only)

**No 6.12 image is published yet:** the first one will be `v6.0.0`. The way to install it is written: **[the first-install guide](docs/guides/FIRST_FLASH_6.12.md)**, from the files to the first start. Read it whole before you begin.

1. **You need a 3.3 V serial adapter, soldered to `J1`.** One block of the flash is written in about a second; if the power goes at that moment, nothing starts any more, and the console is the way back.
2. **Your own files.** One command on your computer takes Tenda's official firmware, makes an unlocked copy of it **with a password of your own**, and puts the Wi-Fi files of your router in the image of i29 Pro. The result is for you alone.
3. **Future updates:** `/pro/`, *System & Startup*, *Firmware Upgrade & Factory Reset* (or `sysupgrade`). The settings and the Wi-Fi files are kept.

## Installation (Français — HW V1.0 uniquement)

**Aucune image 6.12 n'est encore publiée :** la première sera `v6.0.0`. La marche à suivre est écrite, en anglais : **[le guide de première installation](docs/guides/FIRST_FLASH_6.12.md)**, des fichiers au premier démarrage. À lire en entier avant de commencer.

1. **Il faut un adaptateur série 3,3 V, soudé sur `J1`.** Un bloc de la mémoire flash est écrit en une seconde environ ; si le courant est coupé à ce moment-là, plus rien ne démarre, et la console est le chemin du retour.
2. **Tes propres fichiers.** Une commande sur ton ordinateur part du firmware officiel de Tenda, en fait une copie déverrouillée **avec un mot de passe à toi**, et met les fichiers Wi-Fi de ton routeur dans l'image d'i29 Pro. Le résultat est pour toi seul.
3. **Mises à jour suivantes :** `/pro/`, *Système & Démarrage*, *Mise à jour firmware & reset usine* (ou `sysupgrade`). Les réglages et les fichiers Wi-Fi sont conservés.

> [!IMPORTANT]
> **CI images contain no Wi-Fi firmware.** From `v6.0.0` on, each release will have one image that does, with the licence of these files (they are Intel's, not free software). On subsequent upgrades, the i29 keeps the Wi-Fi files automatically and refuses any image that would leave it without Wi-Fi. **First boot has no password** — set one immediately.

> [!WARNING]
> **Prebuilt unlock image ([`v1.0.0`](https://github.com/morgeek/tenda-i29-OpenWRT/releases/tag/v1.0.0)):** Tenda's `V1.0.0.8` firmware with Telnet open on the LAN, repacked by `tools/tenda_unlock.py --b256` (unofficial, no warranty, HW **`V1.0` only**; a bad flash can brick the router). The guide does not use it. **Its password is public (`root` / `Tenda`):** over a cable only, change it at once (`passwd root`), then install SSH and close Telnet. SHA-256: `f019da8c76491607b5bc888a992ec262af0699d8854900da09110055f941b881`.

## If it no longer answers

- **Rescue system:** starts automatically after 3 failed boots, SSH at `192.168.2.1` ([design](docs/guides/ANTIBRICK_DESIGN.md)). Proven on the i29.
- **Serial console:** `J1`, `115200 8N1`, 3.3 V ([wiring, PCB photo and commands](docs/guides/UART_RAM_BOOT.md#1-what-you-need)). Never connect the square 3.3 V pad. Proven on the i29.
- **Tenda U-Boot LAN1 recovery (no button, no console):** at every power-on, U-Boot accepts the official `.bin` over raw Ethernet (`0x5151` / `0x5252`, `"TENDA_UPGRADE"`), leaving U-Boot, env and Wi-Fi calibration untouched (below `0x100000`). On the i29 it accepted a full file in 5.2 s (15 s window); **actual flash write was only tested in an emulator**. Tool: [`tools/tenda_restore.py`](tools/tenda_restore.py) · [Guide (FR)](docs/guides/RECUPERATION_LAN1.md) · [Protocol](docs/guides/UBOOT_RECOVERY_G2.md).

## Screenshots of `/pro/`

Captured on Linux 6.12 (**7-tab UI v5**, 2026-12-29) with synthetic data. "not tried on the i29 yet" marks simulator-only features.

| Overview, dark | Overview, light (FR — also EN/DE/ES) |
|---|---|
| ![Overview, dark](docs/screenshots/6.12-overview-dark-en.png) | ![Overview, light, in French](docs/screenshots/6.12-overview-light-fr.png) |

| Wi-Fi clients | Wi-Fi networks and radios |
|---|---|
| ![Wi-Fi clients](docs/screenshots/6.12-clients-dark-en.png) | ![Wi-Fi networks and radios](docs/screenshots/6.12-wifi-dark-en.png) |

| System settings | Home Assistant |
|---|---|
| ![System settings](docs/screenshots/6.12-system-dark-en.png) | ![Home Assistant](docs/screenshots/6.12-homeassistant-dark-en.png) |

## Documentation

| Page | Contents |
|---|---|
| [`docs/STATUS.md`](docs/STATUS.md) | **What is proven, what is not**, and open defects |
| [`docs/PLAN.md`](docs/PLAN.md) | **The goal, order, and open work** |
| [`docs/README.md`](docs/README.md) | Index: guides, reference pages, history |
| [`research/kernel-6.12/README.md`](research/kernel-6.12/README.md) | How the 6.12 image is built and its patches |
| [`AGENTS.md`](AGENTS.md) | Rules for contributors |

*Legacy Linux 4.9 stack (up to `v4.2.0`):* no longer developed; preserved on branch [`legacy`](https://github.com/morgeek/tenda-i29-OpenWRT/tree/legacy) ([archived README](docs/history/PRO_STACK_4.9_README.md)).

## Credits & License

Original code is licensed under **GPL-2.0-only** ([`LICENSE`](LICENSE)).

- Built from **[mordesku/openwrt-tp-link-ax50](https://github.com/mordesku/openwrt-tp-link-ax50)** (at the commit pinned in [the build workflow](.github/workflows/research-kernel-xrx500.yml), including `alpha-7` `EQM8 / TMU q28` buffering) plus patches in [`research/kernel-6.12/`](research/kernel-6.12/README.md).
- Release bundles include per-package license texts and full source via [`tools/make_release.py`](tools/make_release.py) ([details](research/kernel-6.12/README.md#the-folder-of-a-release)).
- **Non-free blobs:** Intel's Ethernet socket microcode, in every image, and the i29's Wi-Fi firmware, in one image of each release from `v6.0.0` on, under Intel's licence. Both are published by maintainer decision, outside GPL, and neither is in this repository. Modified Tenda images in `v1.0.0` / `v3.0.0` include proprietary Tenda/Intel code outside GPL.
- Tenda's U-Boot used by emulator tests is not in this tree ([`dumps/README.md`](dumps/README.md)).
