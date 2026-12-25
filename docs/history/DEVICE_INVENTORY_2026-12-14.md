# Live device inventory — Tenda i29 V1.0 (read-only, 2026-12-14)

> **History (2026-12-24):** inventory of Tenda's 4.9 system. The hardware facts stay true, the software is no longer the one of the bench i29. Current state: [STATUS.md](../STATUS.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Read-only SSH inventory of a running i29 (stock 4.9.206 kernel, Pro stack). Nothing was written:
no flash, `uci`, `sysctl` or module change. The redacted raw outputs are in
[`raw/2026-12-14/`](../raw/2026-12-14/README.md). RAM, U-Boot
environment, kernel config, modules, DTB/GPIO and PCI are also covered by the control-surface probe
of [PR #7](https://github.com/morgeek/tenda-i29-OpenWRT/pull/7) (`docs/history/CONTROL_SURFACE_MAP.md`):
cross-check there.

## 1. U-Boot environment is writable from Linux

- Present: `/usr/sbin/uboot_env`, `read_img`, `upgrade`, `upgraded`, `secure_upgrade.sh`,
  `uboot_img_vars.sh`. They extract `ubootconfigA/B` to `/tmp/ubootconfig`, check the CRC, `set_env`
  and write back to flash. Not executed (they write). No `/etc/fw_env.config`.
- ⚠️ Changing `bootcmd` to a network boot (TFTP) is **only** viable with a data link on the **LAN1
  socket** (`eth0_4`): U-Boot brings up the internal L switch only, the LAN0/PoE socket (`eth1`)
  is dead under U-Boot ([`UBOOT_RECOVERY_G2.md`](../guides/UBOOT_RECOVERY_G2.md)). Without it the router
  would no longer boot.

## 2. Watchdog, kexec, kernel hardening (M7)

- Hardware watchdog `GRX500` (`watchdog0`), 30 s timeout, armed by **Linux**, not by U-Boot: a new
  kernel that hangs before its watchdog driver loads stays hung (power cycle needed).
- `kexec`: unavailable (`sys_kexec_load` is a stub).
- No `/proc/config.gz`; modules unsigned (`modules_disabled=0`); `kptr_restrict=0`; `/dev/mem`
  present (root only).

## 3. Hardware

- DT model: **"EASY350 ANYWAN (GRX350)"** (Intel reference board adapted by Tenda).
- CPU 1 GHz, DDR 666 MHz, switch 333 MHz; Linux sees ~119 MB RAM; CPU ~85 °C (trip points
  115/125 °C).
- 16 MiB SPI NOR; `rootfs_data` at `0xD00000` (3 MiB) inside the rootfs range
  ([`FLASH_LAYOUT_AND_UBOOT_NOTES.md`](../reference/FLASH_LAYOUT_AND_UBOOT_NOTES.md)).
- 2 USB controllers, no USB/I2C device attached.
- **Reset button: `gpio-450`, active low, `KEY_RESTART`.** `/etc/rc.button`: `reset`, `failsafe`,
  factory reset after 8 s held (corrected 2026-12-16, [ANTIBRICK_READONLY](ANTIBRICK_READONLY_2026-12-16.md)), `rfkill`, `power`.
- Ports (sockets corrected 2026-12-16): `eth1` = LAN0/PoE socket, to the Livebox (R switch, WAN path, 1 Gb/s); `eth0_1..eth0_5` = L switch ports
  2–6; `eth0_4` = **LAN1 socket** = L port 5 (no link at check time).

## 4. Wi-Fi

- 2 × PCIe endpoints Intel WAVE600 `8086:09d0`. This is **one dual-band chip in dual PCI mode**,
  per the boot log in [`HARDWARE_MAP.md`](../reference/HARDWARE_MAP.md). Radios: 2.4 GHz ch 11; 5 GHz ch 36 / 80 MHz, 30 dBm, DFS allowed.
- Radio firmware `FW_WLAN6.1.1.72` (Dec 2020) is a ThreadX image running on the chip's ARC cores.
- **Anomaly:** `/lib/firmware/cal_wlan2.bin` → `/tmp/wlanconfig/cal_wlan2.bin` does **not exist**,
  yet 5 GHz works. To check whether the 5 GHz radio runs on a default calibration (affects TX
  power accuracy and any future `iwlwav` port).
- SHA-256 of every `/lib/firmware` file recorded with the raw outputs.

## 5. Services and Tenda cloud

- Listening: SSH 22, HTTP/HTTPS 80/443 on all interfaces, Tenda `td_client_ip` on TCP
  `127.0.0.1:10062` and **UDP 67** (all interfaces).
- Tenda daemons: `ucloud`/`ucloud_ctl` (cloud), `steerd`/`td_band_steer`, `apmng_svr`,
  `msgagent`/`msgd`, `ntdd`, `ssdpd`, `openlldpd`, a `telnet` init script, `ate` (factory test mode,
  detected by the reset-button script). 216 packages installed.
- The kernel log is flooded by `td_multiap_steer` debug lines: boot messages are lost after a few
  minutes; capture `dmesg` right after boot.

## Follow-ups

- **Open:** review the exposure of UDP 67 (`td_client_ip`) in AP mode and of the `ate`/`telnet` init scripts.
- Solved since: the `cal_wlan2.bin` anomaly (one calibration file covers both bands, [`HARDWARE_MAP.md`](../reference/HARDWARE_MAP.md)) and
  the boot-time `dmesg` capture ([`BOOTLOG_2026-12-14.md`](BOOTLOG_2026-12-14.md)).
