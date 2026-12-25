# i29 Pro: firmware for the Tenda i29 V1.0, based on OpenWrt

> i29 Pro is an independent project based on [OpenWrt](https://openwrt.org/). It is not affiliated with, produced by or endorsed by the OpenWrt project.

> 🛟 **Guide en français : [récupérer un i29 par le port LAN1, sans console série](docs/guides/RECUPERATION_LAN1.md)**.

This project replaces the whole system of the **Tenda i29, hardware revision V1.0 only** (Intel GRX350, Wi-Fi 6 AX3000, 16 MiB of flash, 128 MiB of memory) by **OpenWrt 25.12 on Linux 6.12**, with a boot guard, a rescue system and its own web page, `/pro/`.

> [!WARNING]
> **This is a test version.** It runs every day on one i29, the maintainer's. It has not passed its [release criteria](docs/history/STABILITY_STATUS.md#release-acceptance-gate-roadmap-5) yet, and no 6.12 image is published as a release. Read the known defects below before you install anything.

## State on 2026-12-24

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
| **The network can stop while the system runs on:** cables and Wi-Fi, until a restart | Seen once, on 2026-12-23, after 11 h 24 with the faster path for the cables. That path is off since. Cause not proven ([D14](docs/history/STABILITY_STATUS.md#open-defects), [analysis](docs/reference/NETWORK_STOP_2026-12-23.md)) |
| LAN0 loses its link for 10 to 14 seconds, several times a day, on the maintainer's i29 | Not the i29: the switch it is cabled to ([D12](docs/history/STABILITY_STATUS.md#open-defects)) |
| **5 GHz can become deaf** after a firmware crash during a Wi-Fi reload; a restart cures it | A patch is on the router since 2026-12-23; the case has not come back to test it (D11) |
| **The Wi-Fi firmware can crash:** all devices reconnect, within about 20 s | Seen once with the installed image, on 2026-12-24. The cause was found the same day and is corrected in the code; the correction is not on the router yet ([D15](docs/history/STABILITY_STATUS.md#open-defects)) |
| **Wi-Fi can stop passing traffic** until a restart | Seen once, cause unknown (D7) |
| Slow downloads from the local network to Wi-Fi, 105 to 138 Mb/s on 5 GHz; slow 2.4 GHz downloads | Cause unknown (D13) |
| Another country, the "Auto" channel, channels 52 to 140, 160 MHz | Do not use: they can stop the Wi-Fi. `/pro/` refuses them since image 14; `uci` does not |
| Faster path for the cables (`short_path` 3) | Off, and it stays off. Measured on the router: 720 to 900 Mb/s in place of 400, but the network stopped with it (D14) |

**Not done yet:** 24 hours on each band, 30 cold starts, 100 recoveries. Since 2026-12-24, 07:49, the i29 runs trial image 14 (`eaf5e5e`, on `dev`). Image 13 (`5c81b79`) before it lost its network after 13 h 25: [the stop](docs/reference/NETWORK_STOP_2026-12-23.md) of 2026-12-23, whose cause is still open. `main` has the code of image 12, `6cdeea5`.

What is left to do is in one list: [`docs/history/PATH_TO_THE_GOAL.md`](docs/history/PATH_TO_THE_GOAL.md). What was never tried on the router has its commands ready: [`docs/guides/I29_TRIALS.md`](docs/guides/I29_TRIALS.md).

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

## Flash layout

| Range | Stock Tenda `V1.0.0.8` | Unlock image `v1.0.0` · Pro `/overlay` stack · `i29_pro.bin` | Linux 6.12 image with boot guard (installed on the project's i29 since 2026-12-20) |
|---|---|---|---|
| `0x000000–0x0FFFFF` (1 MiB) | 🔒 U-Boot 512 KiB · env A/B 2×128 KiB · Wi-Fi calibration 256 KiB | 🔒 Same, never written | 🔒 Same, never written |
| `0x100000–0x2FFFFF` (2 MiB) | `kernel`: Linux `4.9.206` uImage | Same stock kernel | `guard` 64 KiB @`0x100000` · `rescue` 3008 KiB @`0x110000` (up to `0x3FFFFF`), both written once at install |
| `0x300000–0xCFFFFF` (10 MiB) | `rootfs`: SquashFS `/rom` (~8.75 MiB used) | Rebuilt SquashFS (`-b 262144`): Telnet unlock, or Pro packages baked in (`i29_pro.bin`) | `bootstate` 64 KiB @`0x400000` (boot-attempt journal) · `firmware` from `0x410000`: OpenWrt 6.12 kernel + rootfs + `/overlay` back to back (~11.8 MiB in total, sysupgrade) |
| `0xD00000–0xFFFFFF` (3 MiB) | `rootfs_data`: JFFS2 `/overlay` at a fixed offset (`res` aliases its last 1 MiB) | Same; the Pro stack lives here (~1.1 MiB free) | End of `firmware` · `cfg` 2×64 KiB @`0xFE0000` (settings backup, `i29-cfgbackup`) |

📌 The stock-based images keep Tenda's partition table as is: they flash through Tenda's own upgrade page and stay within what U-Boot's LAN1 recovery writes. The 6.12 layout ([`research/kernel-6.12/antibrick/layout.h`](research/kernel-6.12/antibrick/layout.h)) replaces everything above 1 MiB to make room for a rescue system and a bigger `/overlay`; it has been on the project's i29 since 2026-12-20. Details: [`docs/history/HARDWARE_AND_ARCHITECTURE.md`](docs/history/HARDWARE_AND_ARCHITECTURE.md).

## Serial console

- **Verified UART `J1` pinout (`115200 8N1`, `3.3 V` TTL — front PCB `10049638 V1.0`, between inductors `100` & `4R7`; the console works since 2026-12-20):** by position, from the end with the `J1` marking: **GND** (next to the marking), **RX**, **TX**, then the **square pad = 3.3 V, never connected** (`TX` is the i29's output: it goes to the adapter's RX).
  ```text
  [inductor 100]
  [square] ■  3.3 V  <── DO NOT CONNECT (linked to TP5)
  [next]   ○  TX     ───► Adapter RX
  [next]   ○  RX     ◄─── Adapter TX
  [last]   ○  GND    ───  Adapter GND (linked to TP31), next to the "J1" marking
    "J1"  [inductor 4R7]
  ```

## 🛟 Network Recovery Through LAN1 (U-Boot, No Serial Console)

**New finding of this project:** the i29's U-Boot contains Tenda's raw-Ethernet upgrade listener, and it answers **on the LAN1 socket**, at every power-on, with no button, no serial console and no setting to change. The only public trace we found is a serial log of the Tenda TX9, same GRX500 chip, showing `Wait for upgrade... use GRX500-Switch` and `tenda upgrade timeout.` ([OpenWrt forum](https://forum.openwrt.org/t/tenda-tx9-grx500/137905)). As far as we could find (2026-12-18), nobody had published the protocol, the port it listens on, or a tool to use it, for the i29 or any other model.

- **Where:** only **LAN1** (`eth0_4`, port 5 of the internal L switch). U-Boot never brings up the other switch, so **LAN0 (the PoE/DATA socket, `eth1`) stays deaf** under U-Boot: the injector stays there, for power only, and the PC gets its own cable in LAN1.
- **When:** after the 5 s autoboot countdown, before the kernel is read. No reply comes unless the PC asks first: U-Boot sends nothing on its own.
- **Protocol** (found by disassembly of the dumped U-Boot, [`docs/guides/UBOOT_RECOVERY_G2.md`](docs/guides/UBOOT_RECOVERY_G2.md#3-protocol-and-addressing--raw-ethernet-no-iptftphttp-high-confidence-on-the-layout)): Ethernet frames with EtherType **`0x5151`** (control) and **`0x5252`** (data), payload starting with `"TENDA_UPGRADE"`. The PC sends a type `1` request; U-Boot answers type **`0x0d`** and then accepts the image in 1 KiB pieces, each acknowledged, within a 15 s window. The image is the official Tenda `.bin` as it is; U-Boot writes it from `0x100000` up only when the piece marked "last" arrives.
- **Why it is safe to try:** this path cannot write below `0x100000`, so `uboot`, its environment and `calibration` are out of its reach. A request alone, or a transfer that stops before the last piece, writes nothing; U-Boot then waits until the power is cut.

### What was proven on the board (2026-12-18)

Bench session with the maintainer at the router, Mac with a USB-C Ethernet adapter in LAN1 ([`docs/history/BENCH_RESULTS_2026-12-18.md`](docs/history/BENCH_RESULTS_2026-12-18.md#part-c-u-boots-network-recovery-on-lan1)):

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
> The handshake and the full-speed transfer are proven, the erase and the write are not. Until a `write` has been done once with a known-good image, this is not a recovery path to rely on, and [`AGENTS.md`](AGENTS.md) rule 4 still applies. The proven ways back are the serial console and the rescue system (2026-12-20).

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

| Document | Contents |
|---|---|
| [`docs/history/STABILITY_STATUS.md`](docs/history/STABILITY_STATUS.md) | **What is proven, what is not**, and the open defects |
| [`docs/history/PATH_TO_THE_GOAL.md`](docs/history/PATH_TO_THE_GOAL.md) | **The list of all open work** |
| [`docs/guides/I29_TRIALS.md`](docs/guides/I29_TRIALS.md) | **What has never run on the router**, with the commands and what to expect. In French, for a phone: [`docs/guides/FICHE_ESSAIS_I29.md`](docs/guides/FICHE_ESSAIS_I29.md) |
| [`docs/reference/HW_FINDINGS_2026-12-20.md`](docs/reference/HW_FINDINGS_2026-12-20.md) | The measurements made on the router |
| [`docs/guides/ANTIBRICK_DESIGN.md`](docs/guides/ANTIBRICK_DESIGN.md) | Boot guard and rescue system |
| [`research/kernel-6.12/README.md`](research/kernel-6.12/README.md) | How the 6.12 image is built, and its patches |
| [`docs/history/HARDWARE_AND_ARCHITECTURE.md`](docs/history/HARDWARE_AND_ARCHITECTURE.md), [`VERIFIED_FACTS.md`](VERIFIED_FACTS.md) | The hardware |
| [`docs/guides/HOME_ASSISTANT.md`](docs/guides/HOME_ASSISTANT.md) | Home Assistant, Prometheus, Grafana |
| [`docs/upstream/UPSTREAMING.md`](docs/upstream/UPSTREAMING.md) | What can be offered to OpenWrt |
| [`AGENTS.md`](AGENTS.md) | Rules for contributors |
| [`docs/README.md`](docs/README.md) | Everything else |

## License

The original code of this repository is licensed under the **GNU General Public License v2.0 only**: see [`LICENSE`](LICENSE).

- The Linux 6.12 image is built from the community port [mordesku/openwrt-tp-link-ax50](https://github.com/mordesku/openwrt-tp-link-ax50), at the commit named in the [build workflow](.github/workflows/research-kernel-xrx500.yml), with the patches of [`research/kernel-6.12/`](research/kernel-6.12/README.md). Patches taken from others name their author.
- The packages of the 4.9 system are on the branch [`legacy`](https://github.com/morgeek/tenda-i29-OpenWRT/tree/legacy) and keep their own licenses.
- The tree holds no firmware. Tenda's U-Boot, which some tests run in an emulator, is not in it: [`dumps/README.md`](dumps/README.md) says where they get it.
- The releases `v1.0.0` and `v3.0.0` hold, by the maintainer's decision, modified Tenda firmware with Tenda and Intel code that the GPL does not cover.
