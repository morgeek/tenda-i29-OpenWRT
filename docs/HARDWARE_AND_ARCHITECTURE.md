# Hardware, Kernel & Switch Architecture — Tenda i29 V1.0

Hardware reference for the **Tenda i29 Hardware V1.0** (`US_i29V1.0in`), combining static DTB/kernel inspection (`vmlinux` `4.9.206`) with live hardware runtime verification.

---

## 1. SoC, CPU & Memory Layout

- **Platform:** Intel/Lantiq **GRX350/GRX500 (`EASY350 ANYWAN`, `xrx500`)** — FCC chip marking `S0403N02 / SLMQ3`.
- **CPU (`cat /proc/cpuinfo`):** `MIPS interAptiv (multi) V2.0`, ISA `mips1 mips2 mips32r1 mips32r2`, ASEs **`dsp mt eva`**.
  - **3 Linux CPUs** (`nr_cpus=4`, `cpu@3` is reserved for **MPEFW** packet offload engine).
  - **No MIPS16e ASE:** Any binary compiled with `-mips16` (`e_flags & 0x04000000`, e.g., OpenWrt 19.07.1 `mips_24kc` packages) crashes immediately with `Bus error` (`SIGBUS`). Use **`mips_mips32`** (`0x50001005`) binaries.
- **Usable RAM:** `121,712 KiB` (`mem=128M@512M` passed by U-Boot `addmisc` in `/etc/default_env`; `480 MiB` seen in the generic DTB is unused).

---

## 2. SPI NOR Flash Partitioning (`16 MiB`)

Confirmed via `/proc/mtd` and `/proc/cmdline` (`spi32766.1`):

| MTD | Name | Size | Purpose | Touched by Web Flash? |
|---|---|---|---|---|
| `mtd0` | `spi32766.1` | `16 MiB` (`0x01000000`) | Full raw SPI NOR flash | — |
| `mtd1` | `uboot` | `512 KiB` (`0x00080000`) | Bootloader | **No** |
| `mtd2` | `ubootconfigA` | `128 KiB` (`0x00020000`) | U-Boot environment A | **No** |
| `mtd3` | `ubootconfigB` | `128 KiB` (`0x00020000`) | U-Boot environment B | **No** |
| `mtd4` | `calibration` | `256 KiB` (`0x00040000`) | Radio Wi-Fi 6 calibration & MAC addresses | **No** |
| `mtd5` | `kernel` | `2 MiB` (`0x00200000`) | Internal Linux `4.9.206` uImage | Yes (`0x40..0x200040`) |
| `mtd6` | `rootfs` | `12 MiB` (`0x00c00000`) | SquashFS `/rom` + dynamic JFFS2 split | Yes (`0x200040..EOF`) |
| `mtd7` | `rootfs_data` | `3 MiB` (`0x00300000`) | Writable JFFS2 `/overlay` (dynamically split after SquashFS) | Erased only up to image length |
| `mtd8` | `res` | `1 MiB` (`0x00100000`) | Reserved flash region | **No** |

> Always dump `mtd0..mtd4` and `mtd8` over SSH/Telnet and verify SHA-256 checksums before modifying flash.

---

## 3. Ethernet Switch Hardware Split & Acceleration

- **`eth1` (`gswr`, `switch_cli dev=1 nPortId=15`):** Primary Gigabit port, trunk-capable (`qvlan.sh`).
- **`eth0_4` (`gswl`, `switch_cli dev=0 nPortId=5`):** Secondary Ethernet port.
  - Note: `switch_cli ... GSW_PORT_LINK_CFG_GET` outputs **`eLink: 0` when link is UP** and `1` when DOWN.
- **Intel PPA Offload (`ppa_api.ko`, `ltq_mpe_hal_drv.ko`, `ltq_pae_hal.ko`, `ltq_tmu_hal_drv.ko`):**
  - Hardware LAN & WAN flow acceleration active (`2048` LAN + `2048` WAN entries, verified `0` collisions on live hardware).
- **Multi-SSID & 802.1Q VLANs (`/etc/sh/qvlan.sh`):**
  - Supports `ebtables` + `ip link ... type vlan proto 802.1q` over `eth1` and `radio0_0..6` (2.4 GHz) / `radio1_0..4` (5 GHz).

---

## 4. Wi-Fi 6 AX3000 (`mtlk.ko`) & Kernel `4.9.206` Capabilities

- **Kernel build:** `Linux 4.9.206 #0 SMP` (`OpenWrt GCC 8.3.0 v19.07.1_intel`).
- **Wireless driver:** Proprietary Intel Wave `mtlk.ko` + `mac80211`/`cfg80211` + `hostapd` + `steerd` + `/tmp/wlanconfig` extracted by `91_wireless_calib` (`read_img`, depends on `libsafec-3.3.so.3` and `nwk` user).
  - Live verified: 5 GHz `wlan2.1` (`160 MHz`, ch 40, `30 dBm`) + 2.4 GHz `wlan0.1` (`20 MHz`, ch 13, `30 dBm`).
- **Thermal protection (`/sbin/limitTemperature.sh`):** Polls `iw wlan0 iwlwav gPVT` (`77–78 °C` typical) and reduces radio TX power (`sCoCPower`) at `105–110 °C`. Always keep running.
- **VPN & firewall support in `vmlinux`:**
  - `xfrm_user` + `ltq_crypto.ko` (EIP97 hardware crypto): **YES** → **IPsec (`strongSwan`)** is hardware-accelerated.
  - `CONFIG_TUN`: **NO** → OpenVPN requires compiling `tun.ko` for `4.9.206`.
  - `ppp_generic`: **NO** → PPPoE WAN is unsupported by the stock kernel (use DHCP or Static IP).
  - `wireguard` / `nf_tables`: **NO** → Firewall uses `iptables`/`fw3`/`ebtables`.

---

## 5. Recovery & Safety Interfaces

- **Serial Console:** `ttyLTQ0` (`115200 8N1`, 3.3 V USB-TTL, TX/RX/GND only — never connect VCC) on candidate header **`J4`** (see [`i29-pcb-photos/`](../i29-pcb-photos/)).
- **U-Boot TFTP (`bootdelay=5`):** `ipaddr=192.168.1.1`, `serverip=192.168.1.66`, macros `update_kernel` / `update_rootfs`. Always split a full `.bin` into `kernel` (`0x40..0x200040`) and `rootfs` (`0x200040..EOF`) before TFTP flashing `rootfs`.
- **OpenWrt Failsafe:** 2-second boot window (`192.168.1.1/24`) via `reset` button or serial console (`firstboot -y && reboot`).
