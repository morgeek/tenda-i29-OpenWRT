# Hardware, Kernel & Switch Architecture — Tenda i29 V1.0

> **Archived on 2026-12-25.** Nothing here is a task or a state. Now: [`HARDWARE_MAP.md`](../reference/HARDWARE_MAP.md) and [`VERIFIED_FACTS.md`](../../VERIFIED_FACTS.md).

Hardware reference for the **Tenda i29 Hardware V1.0** (`US_i29V1.0in`), combining static DTB/kernel inspection (`vmlinux` `4.9.206`) with live hardware runtime verification. Sections 1–4 describe the **stock** system. Section 5 is about recovery. The Linux `6.12` system now installed on the board is covered by [`HW_FINDINGS_2026-12-20.md`](../reference/HW_FINDINGS_2026-12-20.md) (sections 16-39).

---

## 1. SoC, CPU & Memory Layout

- **Platform:** Intel/Lantiq **GRX350/GRX500 (`EASY350 ANYWAN`, `xrx500`)** — FCC chip marking `S0403N02 / SLMQ3`.
- **CPU (`cat /proc/cpuinfo`):** `MIPS interAptiv (multi) V2.0`, ISA `mips1 mips2 mips32r1 mips32r2`, ASEs **`dsp mt eva`**.
  - **3 Linux CPUs** (`nr_cpus=4`, `cpu@3` is reserved for **MPEFW** packet offload engine).
  - **No MIPS16e ASE:** Any binary compiled with `-mips16` (`e_flags & 0x04000000`, e.g., OpenWrt 19.07.1 `mips_24kc` packages) crashes immediately with `Bus error` (`SIGBUS`). Use **`mips_mips32`** (`0x50001005`) binaries.
- **Usable RAM:** `121,712 KiB` (`mem=128M@512M` passed by U-Boot `addmisc` in `/etc/default_env`; `480 MiB` seen in the generic DTB is unused).

---

## 2. SPI NOR Flash Partitioning (`16 MiB`)

Confirmed via `/proc/mtd`, `/sys/class/mtd/mtd*/{offset,size}`, `/proc/cmdline` (`spi32766.1`), and raw `mtd0..mtd8` dumps (see [`FLASH_LAYOUT_AND_UBOOT_NOTES.md`](../reference/FLASH_LAYOUT_AND_UBOOT_NOTES.md) for byte-level verification):

| MTD | Name | Offset | Size | Purpose | Touched by Web Flash? |
|---|---|---|---|---|---|
| `mtd0` | `spi32766.1` | `0x000000` | `16 MiB` (`0x01000000`) | Full raw SPI NOR flash (`64 KiB` eraseblock) | — |
| `mtd1` | `uboot` | `0x000000` | `512 KiB` (`0x00080000`) | Bootloader (SPL + LZMA `U-Boot 2016.07` + GPHY FW; `320 KiB` trailing `0xFF`) | **No** |
| `mtd2` | `ubootconfigA` | `0x080000` | `128 KiB` (`0x00020000`) | Active U-Boot environment (not a dual-OS bank) | **No** |
| `mtd3` | `ubootconfigB` | `0x0A0000` | `128 KiB` (`0x00020000`) | Backup/older U-Boot environment (not a dual-OS bank) | **No** |
| `mtd4` | `calibration` | `0x0C0000` | `256 KiB` (`0x00040000`) | Gzip (`1f 8b`) radio Wi-Fi 6 calibration & MAC addresses | **No** |
| `mtd5` | `kernel` | `0x100000` | `2 MiB` (`0x00200000`) | Internal Linux `4.9.206` uImage (`~20 KiB` free headroom) | Yes (`0x40..0x200040`) |
| `mtd6` | `rootfs` | `0x300000` | `12 MiB` (`0x00c00000`) | SquashFS `/rom` (`0x300000..0xBBFFFF`, `8,960 KiB`); `0xBC0000..0xCFFFFF` (`1.25 MiB`) is `0xFF`. **Hard SquashFS ceiling: `10 MiB`** (`0xCFFFFF`) | Yes (`0x200040..EOF`) |
| `mtd7` | `rootfs_data` | `0xD00000` | `3 MiB` (`0x00300000`) | Writable JFFS2 `/overlay` (`0xD00000..0xFFFFFF`, **overlaps `mtd8`**). Fixed position hard-coded in the stock kernel's `mtdsplit` (not sized from SquashFS) | Erased only up to image length |
| `mtd8` | `res` | `0xF00000` | `1 MiB` (`0x00100000`) | Aliases top `1 MiB` of `mtd7` (`/overlay` JFFS2 blocks) — **NEVER ERASE** | **No** |

> **Critical Overlap (`mtd7` / `mtd8`):** Live `/sys/class/mtd/mtd7` spans `0xD00000..0xFFFFFF`, physically overlapping `mtd8` (`0xF00000..0xFFFFFF`). Never erase or write `mtd8`, or you will destroy the upper `1 MiB` of `/overlay`.
> Before any persistent change, use the approved backup and deployment procedure: [`PRO_STACK_AND_DEPLOYMENT.md`](PRO_STACK_AND_DEPLOYMENT.md#first-deployment) for the stock 4.9 overlay path and [`FIRST_FLASH_6.12.md`](../guides/FIRST_FLASH_6.12.md) for the first 6.12 flash. Keep raw dumps outside Git. This table is a map, not authorization to write partitions. Never erase or write `mtd8`.

---

## 3. Ethernet Switch Hardware Split & Acceleration

- **`eth1` (`gswr`, `switch_cli dev=1 nPortId=15`):** LAN0/PoE socket. Primary Gigabit port, trunk-capable (`qvlan.sh`).
- **`eth0_4` (`gswl`, `switch_cli dev=0 nPortId=5`):** LAN1 socket. Secondary Ethernet port.
  - Note: `switch_cli ... GSW_PORT_LINK_CFG_GET` outputs **`eLink: 0` when link is UP** and `1` when DOWN.
- **Intel PPA Offload (`ppa_api.ko`, `ltq_mpe_hal_drv.ko`, `ltq_pae_hal.ko`, `ltq_tmu_hal_drv.ko`):**
  - Hardware LAN & WAN flow acceleration active (`2048` LAN + `2048` WAN entries, verified `0` collisions on live hardware).
- **Multi-SSID & 802.1Q VLANs (`/etc/sh/qvlan.sh`):**
  - The stock VLAN helper uses `ebtables` + `ip link ... type vlan proto 802.1q` over `eth1` and the named wireless sections `radio0_0..6` (2.4 GHz) / `radio1_0..4` (5 GHz). These names describe the helper's slots, not the radio's maximum network count; the stock driver reports 8 networks per radio ([`STOCK_WIFI_REFERENCE_2026-12-17.md`](STOCK_WIFI_REFERENCE_2026-12-17.md)).

---

## 4. Wi-Fi 6 AX3000 (`mtlk.ko`) & Kernel `4.9.206` Capabilities

- **Kernel build:** `Linux 4.9.206 #0 SMP` (`OpenWrt GCC 8.3.0 v19.07.1_intel`).
- **Wireless driver:** Proprietary Intel Wave `mtlk.ko` + `mac80211`/`cfg80211` + `hostapd` + `steerd` + `/tmp/wlanconfig` extracted by `91_wireless_calib` (`read_img`, depends on `libsafec-3.3.so.3` and `nwk` user).
  - Live verified: 5 GHz `wlan2.1` (`160 MHz`, ch 40, `30 dBm`) + 2.4 GHz `wlan0.1` (`20 MHz`, ch 13, `30 dBm`).
- **PCIe radios (read-only check, 2026-12-14):** two PCIe root ports `1bef:0030` (domains `0000` and `0001`), each with one **Intel WAVE600 `8086:09d0`** endpoint. Both endpoints belong to **one dual-band
chip in dual PCI mode**: both `phy0` and `phy1` hang off `0000:01:00.0`, per the boot log in
[`HARDWARE_MAP.md`](../reference/HARDWARE_MAP.md). (class `0x0d8000`, subsystem `8086:0000`, driver `mtlk` `6.1.0_bp.0.27`): `wlan0` = 2.4 GHz, `wlan2` = 5 GHz. On Linux 6.12 the driver is `wave600_wifi`; `8086:09d0` is also an ID of the open-source `iwlwav` driver (plan B, on hold).
- **`/lib/firmware` (26 entries, factory, Jul 2024):** WAV600 gen6b "B" firmware `ap_ram_gen6b_wrx_600b_real_phy.bin` (1.5 MiB, `FW_WLAN6.1.1.72_CAE_20201204`) + `host_interface_gen6b*.bin`, `rx_handler_gen6b`, `tx_sender_gen6b` (+ `.scd`), `fw_scd_file.scd`, `ProgModel_gen6b_*`, `PSD.bin`; Ethernet PHY firmware `ltq_fw_PHY11G_IP_xRx5xx_A21.bin`; MPE/PPA firmware `mpe_fw_be.img`; `regulatory.bin/.db/.db.p7s`; `cal_wlan0.bin`/`cal_wlan2.bin` symlinks to `/tmp/wlanconfig` (only `cal_wlan0.bin` present there at check time).
- **Boot log not retrievable later:** the kernel ring buffer is overwritten within ~12 min by `td_multiap_steer` debug lines; capture `dmesg` right after a boot.
- **Thermal protection (`/sbin/limitTemperature.sh`):** Polls `iw wlan0 iwlwav gPVT` (`77–78 °C` typical). Above `110 °C` it leaves one antenna per radio (`sCoCPower`), and gives them back after 5 s at `105 °C` or less; it never changes the TX power ([study](../reference/WAV600_GEN6B_STUDY.md)). Always keep running.
- **VPN & firewall support in `vmlinux`:**
  - `xfrm_user` + `ltq_crypto.ko` (EIP97 hardware crypto): **YES** → **IPsec (`strongSwan`)** is hardware-accelerated.
  - `CONFIG_TUN`: **NO** → OpenVPN requires compiling `tun.ko` for `4.9.206`.
  - `ppp_generic`: **NO** → PPPoE WAN is unsupported by the stock kernel (use DHCP or Static IP).
  - `wireguard` / `nf_tables`: **NO** → Firewall uses `iptables`/`fw3`/`ebtables`.

---

## 5. Recovery & Safety Interfaces

- **Serial Console:** `ttyLTQ0` (`115200 8N1`, 3.3 V USB-TTL, TX/RX/GND only — never connect VCC) on the 4 pads of **`J1`** ([pinout by position: GND next to the `J1` marking, TX next to the square 3.3 V pad, RX next to GND](../reference/HW_FINDINGS_2026-12-20.md#15-verified-uart-j1-pinout--b1-u-boot-register-diff); the console works since 2026-12-20) (see [`i29-pcb-photos/`](../reference/pcb-photos)).
- **Pre-boot `TENDA_UPGRADE` Listener (`net_loop(14)`):** Before booting the kernel, U-Boot (`2016.07-INTEL-v-3.1.177`) listens on Ethernet (`GRX500-Switch`) for custom L2 frames (`0x5151` `"TENDA_UPGRADE"` / `0x5252` data), verifies `0x48844884` via `check_boot_head`, and flashes `0x100000` (`0xC00000` erase when `restore_flag == 0`, `0xE00000` erase when `restore_flag != 0` — leaving `0xF00000..0xFFFFFF` untouched; see [`FLASH_LAYOUT_AND_UBOOT_NOTES.md`](../reference/FLASH_LAYOUT_AND_UBOOT_NOTES.md)).
- **U-Boot TFTP (`bootdelay=5`):** `ipaddr=192.168.2.1`, `serverip=192.168.2.2` (built-in values; UART console only), macros `update_kernel` / `update_rootfs`. Always split a full `.bin` into `kernel` (`0x40..0x200040`) and `rootfs` (`0x200040..EOF`) before TFTP flashing `rootfs`.
  **On an i29 that runs 6.12, never type these macros**, except for the way back to Tenda ([part 7](../guides/UART_RAM_BOOT.md#7-way-back-to-tendas-system-if-its-kernel-or-root-file-system-were-ever-overwritten)): they erase the boot guard, the rescue system and the installed system. The listener above does the same.
- **OpenWrt Failsafe:** **disabled** on the stock system (no 2-second window; a press during start-up opens nothing, see [`ANTIBRICK_READONLY_2026-12-16.md`](ANTIBRICK_READONLY_2026-12-16.md)). The `reset` button held **8 s** while it runs is a **factory reset** (settings lost). Linux `6.12` on the boot guard has its own rescue system: [`HW_FINDINGS_2026-12-20.md`](../reference/HW_FINDINGS_2026-12-20.md#20-flashed-612112-antibrick-recovery-and-dual-band-wi-fi-6-data-path-pr-62).
