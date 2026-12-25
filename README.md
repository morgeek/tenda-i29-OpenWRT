# i29 Pro: firmware for the Tenda i29 V1.0, based on OpenWrt

> i29 Pro is an independent project based on [OpenWrt](https://openwrt.org/). It is not affiliated with, produced by or endorsed by the OpenWrt project.

> 🛟 **Guide en français : [récupérer un i29 par le port LAN1, sans console série](docs/guides/RECUPERATION_LAN1.md)**.

This project replaces the whole system of the **Tenda i29, hardware revision V1.0 only** (Intel GRX350, Wi-Fi 6 AX3000, 16 MiB of flash, 128 MiB of memory) by **OpenWrt 25.12 on Linux 6.12**, with a boot guard, a rescue system and its own web page, `/pro/`.

> [!WARNING]
> **This is a test version.** It runs every day on one i29, the maintainer's. It has not passed its [release criteria](docs/STATUS.md#release-criteria) yet, and no 6.12 image is published as a release. Read the known defects below before you install anything.

## State on 2026-12-25

### What works on the i29

| | Seen on the router |
|---|---|
| Wi-Fi 6 on both bands, WPA2 and WPA3 | 14 to 17 devices on 2.4 GHz and 2 to 7 on 5 GHz. A phone on 5 GHz: 268 Mb/s down, 289 up |
| Both sockets at 1 Gb/s | About 400 Mb/s between them: every frame goes through the processor |
| Boot guard and rescue system | Three failed starts lead to the rescue system by themselves, and an image was written back from there without a serial console |
| `/pro/`, Home Assistant link (MQTT), settings backup | Read and tried on the router; what was not tried is in the [audit of the page](docs/reference/PRO_UI_AUDIT_6.12.md) |
| Upgrade with `sysupgrade`, settings kept | Six times from 2026-12-22 to 24 |

### Known defects

| Defect | Detail |
|---|---|
| **The network can stop while the system runs on:** cables and Wi-Fi, until a restart | Seen once, on 2026-12-23, after 11 h 24 with the faster path for the cables. That path is off since. Cause not proven ([D14](docs/STATUS.md#open-defects), [analysis](docs/reference/NETWORK_STOP_2026-12-23.md)) |
| LAN0 loses its link for 10 to 14 seconds, several times a day, on the maintainer's i29 | Not the i29: the switch it is cabled to ([D12](docs/STATUS.md#open-defects)) |
| **5 GHz can become deaf** after a firmware crash during a Wi-Fi reload; a restart cures it | A patch is on the router since 2026-12-23; the case has not come back to test it (D11) |
| **The Wi-Fi firmware can crash:** all devices reconnect, within about 20 s | Seen once with the installed image, on 2026-12-24. The cause was found the same day and is corrected in the code; the correction is not on the router yet ([D15](docs/STATUS.md#open-defects)) |
| **Wi-Fi can stop passing traffic** until a restart | Seen once, cause unknown (D7) |
| Slow downloads from the local network to Wi-Fi, 105 to 138 Mb/s on 5 GHz; slow 2.4 GHz downloads | Cause unknown (D13) |
| Another country, the "Auto" channel, channels 52 to 140, 160 MHz | Do not use: they can stop the Wi-Fi. `/pro/` refuses them since image 14; `uci` does not |
| Faster path for the cables (`short_path` 3) | Off, and it stays off. Measured on the router: 720 to 900 Mb/s in place of 400, but the network stopped with it (D14) |

**Not done yet:** 24 hours on each band, 30 cold starts, 100 recoveries. Since 2026-12-24, 07:49, the i29 runs trial image 14 (`eaf5e5e`, on `dev`). Image 13 (`5c81b79`) before it lost its network after 13 h 25: [the stop](docs/reference/NETWORK_STOP_2026-12-23.md) of 2026-12-23, whose cause is still open. `main` has the code of image 12, `6cdeea5`.

What is left to do, in what order: [`docs/PLAN.md`](docs/PLAN.md). What was never tried on the router has its commands ready: [`docs/guides/I29_TRIALS.md`](docs/guides/I29_TRIALS.md).

## Install

There is no download yet. An installation needs a serial console, a full backup and about two hours; it can leave the router unusable if a step is skipped.

1. **From Tenda's system:** follow [`docs/guides/FIRST_FLASH_6.12.md`](docs/guides/FIRST_FLASH_6.12.md), conditions included. It starts with an unlocked image of your own official firmware, made by [`build_final.py`](build_final.py), or the prebuilt one below.
2. **From an i29 that already runs 6.12:** `sysupgrade`, or the firmware page of `/pro/`, with a `tenda_i29-guard` image.

> [!IMPORTANT]
> **An image straight from the CI holds no Wi-Fi firmware:** Tenda's cannot be published. For a first installation, [`tools/i29_prepare_install.py`](tools/i29_prepare_install.py) puts in the firmware of your own i29. An upgrade that starts from image 14 or later keeps the files that the i29 has, and refuses an image that would leave it without Wi-Fi. Image 13 and the ones before see nothing: the Wi-Fi is then gone.
>
> **The first start has no password.** Set one at once.

> [!WARNING]
> ⚠️ **Prebuilt unlock image (`v1.0.0` release): modified firmware, flash at your own risk.**
> The [`v1.0.0` release](https://github.com/morgeek/tenda-i29-OpenWRT/releases/tag/v1.0.0) ships `US_i29V1.0in_V1.0.0.8_telnet_access.bin`: Tenda's official `V1.0.0.8` firmware repacked by `build_final.py --b256` to open **root Telnet on the LAN only**. It is **not** the original Tenda firmware; it is the exact image flashed on the maintainer's own i29 V1.0 to get the first Telnet access, through which SSH was then installed.
> - Hardware **`V1.0` only**, flash over wired Ethernet from the stock web UI. Unofficial, no warranty, a bad flash can brick the router.
> - Root login over LAN Telnet: `root` / **`Tenda`**. Change it at once with `passwd root`, then install SSH and close Telnet.
> - SHA-256: `f019da8c76491607b5bc888a992ec262af0699d8854900da09110055f941b881`

## If it no longer answers

- **The rescue system** starts by itself after three failed starts, with SSH at `192.168.2.1` ([how](docs/guides/ANTIBRICK_DESIGN.md)). Proven on the i29.
- **The serial console** `J1`, `115200 8N1`, 3.3 V ([wiring and commands](docs/guides/UART_RAM_BOOT.md#1-what-you-need)). The square pad is 3.3 V: never connect it. Proven on the i29.
- **The network recovery of Tenda's U-Boot**, on the **LAN1** socket, at every power-on, without a button nor a console. **A finding of this project:** as far as we could find (2026-12-18), nobody had published its protocol, its socket or a tool, for the i29 or another model.
  The PC asks with raw Ethernet frames (`0x5151`, then `0x5252` for the data, "TENDA_UPGRADE"), and U-Boot takes the official `.bin` as it is. It cannot write below `0x100000`: U-Boot, its environment and the calibration of the Wi-Fi are out of its reach.
  On the i29, U-Boot answered and took a whole file in 5.2 s of the 15 allowed, without the last piece, so nothing was written. **The write itself was only tried in an emulator:** do not rely on it alone.
  The tool: [`tools/tenda_restore.py`](tools/tenda_restore.py). [Step by step, in French](docs/guides/RECUPERATION_LAN1.md) · [the protocol](docs/guides/UBOOT_RECOVERY_G2.md)

## 📸 Screenshots (`/pro/` Console)

The pages of the Linux 6.12 system on 2026-12-25, with made-up data (no personal SSIDs, MACs, keys, or hostnames). "not tried on the i29 yet" marks what has only run in a simulator.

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

## License

The original code of this repository is licensed under the **GNU General Public License v2.0 only**: see [`LICENSE`](LICENSE).

- The Linux 6.12 image is built from the community port [mordesku/openwrt-tp-link-ax50](https://github.com/mordesku/openwrt-tp-link-ax50), at the commit named in the [build workflow](.github/workflows/research-kernel-xrx500.yml), with the patches of [`research/kernel-6.12/`](research/kernel-6.12/README.md). Patches taken from others name their author.
- The packages of the 4.9 system are on the branch [`legacy`](https://github.com/morgeek/tenda-i29-OpenWRT/tree/legacy) and keep their own licenses.
- The tree holds no firmware. Tenda's U-Boot, which some tests run in an emulator, is not in it: [`dumps/README.md`](dumps/README.md) says where they get it.
- The releases `v1.0.0` and `v3.0.0` hold, by the maintainer's decision, modified Tenda firmware with Tenda and Intel code that the GPL does not cover.
