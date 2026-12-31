# Verified Facts & Guarantees — Tenda i29 V1.0 (Source of Truth)

Authoritative technical reference combining **static binary reverse engineering** and **live hardware runtime verification** strictly for **Tenda i29 Hardware Revision V1.0 ONLY** (upgrade baseline verified coming from the latest stock Tenda firmware **`V1.0.0.8(1975)`**, `US_i29V1.0in_V1.0.0.8(1975)`).

Every stock-`4.9.206` fact below was seen on the i29 or read in its own binaries; each line says where. The state of the Linux 6.12 system is not here: [`docs/STATUS.md`](docs/STATUS.md), and its measurements in the [hardware log](docs/reference/HW_FINDINGS_2026-12-20.md) from §16 on.

---

## 1. Live Hardware Measurements (Observed on Device)

| Metric / Property | Live Observed Value | Source on Device |
|---|---|---|
| **Kernel & Arch** | `Linux i29 4.9.206 #0 SMP ... mips GNU/Linux` | `uname -a` |
| **Stock OS Base** | **Intel UGW `19.07.1`** (`r10911-c155900f66`, `v19.07.1_intel`, `ID_LIKE="lede openwrt"`, target `intel_mips/xrx500`, arch `mips_24kc_nomips16`, `base-files 204.2-v19.07.1_intel`). **No LuCI in `/rom`** (`/rom/www/cgi-bin` and `/rom/usr/lib/lua/luci` do not exist); LuCI (`luci-base_git-22.115.68448-712bc8e`) is installed into `/overlay` by this project's Pro stack | `/rom/etc/openwrt_release`, `/rom/etc/os-release`, `/rom/usr/lib/opkg/info/base-files.control` |
| **CPU Model & ASEs** | `MIPS interAptiv (multi) V2.0`, VPE topology `{2,2}` (2 cores x 2 VPEs): `3` Linux CPUs, the fourth VPE (`cpu@3`) runs MPEFW, the PPA firmware (Linux 6.12 uses all four). `ASEs: dsp mt eva` (**NO MIPS16**) | `/proc/cpuinfo`, boot log ([`docs/history/BOOTLOG_2026-12-14.md`](docs/history/BOOTLOG_2026-12-14.md)) |
| **CPU clock** | `800 MHz` at boot (`CPU Clock: 800000000Hz`). `cpufreq-dt`, one table for all CPUs: 800, 600, 150 MHz, latency 500 us. `/pro/` profile `balanced` = `conservative` 600-800 MHz (seen at 600 MHz idle on 2026-12-16) | boot log, stock device tree, `/sys/.../cpufreq` |
| **Time source** | `clocksource: Switched to clocksource gptc`; `sched_clock: 32 bits at 200MHz`. The time does not follow the CPU clock | boot log ([`tests/fixtures/stock-wifi-2026-12-17/dmesg-boot.txt`](tests/fixtures/stock-wifi-2026-12-17/dmesg-boot.txt)) |
| **RAM** | **128 MiB of DRAM**, all of it given to Linux (`mem=128M@512M`): addresses above wrap onto the first 128 MiB, 2026-12-16. `121 712 KiB` usable, `~37.4 MiB` available after debloat | wrap test with `mem -d` ([`docs/history/LIVE_READONLY_2026-12-16.md`](docs/history/LIVE_READONLY_2026-12-16.md) §7), `free -m`, `/proc/cmdline` |
| **SPI NOR Flash (`16 MiB`)** | Winbond `w25q128`, 64 KiB erase blocks everywhere (the chip can do 4 KiB, the kernel uses 64 KiB). `mtd0` (16M), `mtd1` uboot (512K), `mtd2/3` ubootconfigA/B (128K), `mtd4` calibration (256K), `mtd5` kernel (2M), `mtd6` rootfs (12M), `mtd7` rootfs_data (3M JFFS2), `mtd8` res (1M) | `/proc/mtd`, sysfs ([`docs/history/ANTIBRICK_READONLY_2026-12-16.md`](docs/history/ANTIBRICK_READONLY_2026-12-16.md)) |
| **U-Boot** | `U-Boot 2016.07-INTEL-v-3.1.177` (Feb 01 2021), `bootdelay=5`, ESC on the serial console stops it. SHA-256 of `mtd1`: `b73429de9a51c2d5dbfea75162a032ce4cccea0a2a8d67b6968c9ea463d32117` (the one the boot guard is built and emulated for) | `sha256sum /dev/mtd1ro`, disassembly ([`docs/guides/UBOOT_RECOVERY_G2.md`](docs/guides/UBOOT_RECOVERY_G2.md)) |
| **Overlay (`/dev/mtdblock7`)** | `3.0 MiB` total; `~1.9 MiB` used (`~1.1 MiB` free) with Core Pro (`Dropbear 2026.95`) + LuCI + `mbedtls 3.6.8 LTS` TLS 1.3 + `i29prod` (measured with v2.0.0; current version 2.8.0) + minified `/pro/`. Remeasure only on another stock 4.9 unit or after a maintainer decision | `df -h /overlay` |
| **Intel PPA Offload** | LAN Acceleration `enabled`, WAN Acceleration `enabled` (`2048`/`2048` entries, `0` collisions) | `ppacmd status` |
| **Wi-Fi 6 Radios (`mtlk.ko`)** | `wlan2.1` (5 GHz, ch 40, `160 MHz`, 30 dBm) + `wlan0.1` (2.4 GHz, ch 13, `20 MHz`, 30 dBm) | `iw dev` |
| **Wi-Fi chip** | `0x0910` rev A1 in the driver (`8086:09d0` in PCI), card type `0x61` rev `0x45`, `PSD.bin` version 133, two antennas per band (`0x05` 2.4 GHz, `0x0A` 5 GHz), mode `DB_2x2`, 8 networks per radio (the base interface is network 7). Firmware `FW_WLAN6.1.1.72_CAE_20201204`. On `DB_2x2` (`gen6b`), `radio0` (2.4 GHz) sets `ep_bit=1` (`0x0800`) in DirectConnect `pmac[4..5]` while `radio1` (5 GHz) leaves `ep_bit=0`; stock `mtlk.ko` allocates `2048` DMA1-Tx buffers (`tx_ring_size=4096`) and quiesces in order `ltq_dma_chan_off` → `ltq_umt_enable(0)` → `cbm_port_quick_reset` → `udelay` → `ltq_umt_release` | boot log, `/proc/net/mtlk*` ([`docs/history/STOCK_WIFI_REFERENCE_2026-12-17.md`](docs/history/STOCK_WIFI_REFERENCE_2026-12-17.md)), [`docs/reference/HARDWARE_MAX_6.12.md`](docs/reference/HARDWARE_MAX_6.12.md) |
| **Wi-Fi PCIe and interrupt** | Two PCIe links at 5 GT/s x1, ASPM and MSI off; the second link is opened as a helper of the first (`DUAL PCI mode`, `ChipID 0x0000` is normal). **One legacy interrupt for both radios**, GIC 143 on CPU 0. Stock command line has `clk_ignore_unused` | `lspci`, `/proc/interrupts` (same report) |
| **Radio Temperature (`gPVT`)** | `77–78 °C` under idle/22-23 stations (`limitTemperature.sh` throttles at `105–110 °C`) | `iw wlan0 iwlwav gPVT` |
| **Processor thermal** | Zone `cpu-thermal`: passive trip at 115 °C (CPU held at 150 MHz), critical 125 °C | stock device tree, `/sys/class/thermal` |
| **Watchdog** | `watchdog0` active, 30 s timeout, fed by procd every 5 s, `nowayout=0`. Kernel `panic=3`, `panic_on_oops=1` | sysfs, `/proc/sys/kernel` ([`docs/history/ANTIBRICK_READONLY_2026-12-16.md`](docs/history/ANTIBRICK_READONLY_2026-12-16.md)) |
| **Reset button and LEDs** | Button = GPIO1 input `0x16c00104` bit 2 (`gpio-450`), 1 when released, 0 when pressed (seen on 2026-12-18). Held under 3 s: toggles the green LED; **8 s: factory reset**, even if released after 8 s. Failsafe is **disabled** at start-up (hook commented out). `green_led` = bit 3, **white** on the i29; `red_led` = bit 4, **blue**; both lit when low | `mem -d`, debugfs, `/etc/rc.button/reset` (same report) |
| **`ubusd` Socket Path** | `/var/run/ubus/ubus.sock` (not `/var/run/ubus.sock`) | `ls /var/run/ubus/` |
| **Hardware access from Linux** | `/dev/mem` can be mapped: registers are read with Tenda's `/usr/sbin/mem -d`. **No `kexec`** (`sys_kexec_load` is a stub): another kernel cannot be started from the running system | [`docs/history/LIVE_READONLY_2026-12-16.md`](docs/history/LIVE_READONLY_2026-12-16.md) |
| **Linux 6.12 on the bench i29** | In flash behind the boot guard since 2026-12-20; CI images installed with `sysupgrade` since 2026-12-22, completed with the i29's own Wi-Fi files since image 15 (the pages that run there today are newer than the image: `STATUS.md`). Rescue system and guard fallback proven on the board. All the rest is in the two pages at the right | [`docs/STATUS.md`](docs/STATUS.md), [hardware log](docs/reference/HW_FINDINGS_2026-12-20.md) from §16 on |
| **Serial console (`J1`)** | **Works** (2026-12-20, full boot log and U-Boot prompt). By position: the **square pad, at the far end from the `J1` marking = 3.3 V, never connected**; then TX (i29 to PC); then RX; the **pad next to the `J1` marking = GND**. Numbered 1 (square) to 4 in [`HW_FINDINGS_2026-12-20.md`](docs/reference/HW_FINDINGS_2026-12-20.md#15-verified-uart-j1-pinout--b1-u-boot-register-diff) ([PCB photo](docs/reference/pcb-photos/i29_front_uart_j1.jpg)); documents of 2026-12-16 to 19 numbered from the other end ("pad 1 = GND" there is the same pad) | multimeter ([`docs/history/UART_AND_PORTS_2026-12-16.md`](docs/history/UART_AND_PORTS_2026-12-16.md)) |
| **Pro stack from RAM** | The Pro stack (`12a6382`, `i29prod` 2.8.0, OpenWrt 25.12 web stack) ran on the i29 from RAM on 2026-12-17, six blocks, no `[KO]`, `/overlay` unchanged. It was never installed in stock flash; the maintainer stopped all 4.9 stack work on 2026-12-21 | [`docs/history/RAM_TESTS_2026-12-17.md`](docs/history/RAM_TESTS_2026-12-17.md) |

---

## 2. Package Architecture Rule (Hardware-Proven)

> Applies to stock `4.9.206` / branch `legacy` only (Linux `6.12` uses OpenWrt `25.12` `apk` packages built for `mips_24kc` without MIPS16).

- **Why `mips_24kc` fails with `Bus error` (`SIGBUS`):** OpenWrt 19.07.1 `mips_24kc` packages are built with `-mips16` (`e_flags = 0x74001005`, `EF_MIPS_ARCH_ASE_M16`). Because the i29's `MIPS interAptiv` CPU does not implement MIPS16e, `dnsmasq`, `iperf3`, and `https-dns-proxy` from `mips_24kc` immediately raise `Bus error` (`exit 138`).
- **Working binary target:** OpenWrt 19.07.1 **`mips_mips32`** (`e_flags = 0x50001005`, big-endian `musl` soft-float, **0 % MIPS16**), plus our CI-built packages such as `dropbear_2026.95-1_mips_mips32.ipk` and the web stack (`e_flags = 0x70001005`, zero MIPS16, `-march=mips32 -mno-mips16`).
- **`libiwinfo`:** formerly `libiwinfo20181126` + `libiwinfo-lua` from `19.07.1/targets/brcm63xx/generic/packages/` (non-MIPS16). Since 2026-12-15 the web stack (`libiwinfo20230701`, uhttpd, rpcd, libustream-ssl…) was built from OpenWrt 25.12 sources by `tools/build_ubus_stack.sh` (branch `legacy`, see `docs/history/PACKAGE_MODERNIZATION_M6.md` §6); it ran on the i29 from RAM on 2026-12-17 but was not installed in stock flash. Further 4.9 validation was discontinued on 2026-12-21.

---

## 3. Web Upload & Flash Write Pipeline (Disassembled from `httpd` & `libapcommon.so`)

Upload path: GoAhead upload handler (`@0x413fb4`) → `httpd` `cgi-bin/upgrade` (`sub_417b20 @0x417b20`) → `flash_check_fw_type_and_crc_ap` → `flash_upgradefw_ap @0x42d8` (`sub_3c78 @0x3c78`). No `secupg`, no cryptographic firmware signature check.

- **Upload size cap (`@0x413fb8..0x413ff4`):** `0x0c350000` = **`204,800,000` bytes (`200,000 KiB` ≈ `195.31 MiB`)**.
- **Pre-write free RAM gate (`@0x417b70..0x417bd8`):** Requires `sys_get_free_memory_size() >= 3000` KiB after buffering in `/tmp` (otherwise non-destructive `errCode 1005`).
- **Pre-flash sequence (`@0x417d80..0x417df4`):** Sets `led.status.ap_busy=1` (blocks reset button), stops `ucloud_ctl`, `iunifi_ctl`, `apmng_svr`, calls `systool_kill_all_process()`, stops `led_ctl` and `network`, sleeps 3 s, calls `flash_upgradefw_ap` and reboots.
- **MTD erase & write (`sub_3c78 @0x3c78`):** Writes `kernel` (`0x200000` bytes) and `rootfs` (`len - 0x200040` bytes). Only erases flash blocks covered by the uploaded image (`mtd_erase_block`), does **not** write `0xdeadc0de`, and never touches `uboot`, `ubootconfigA/B`, or `calibration`.

Format checks enforced by `flash_check_fw_type_and_crc_ap`:
1. `H[0x00] == 0x27051956` (uImage magic)
2. `fw_cls H[0x20] == 2`
3. `product_id ntohl(H[0x24]) == 0x01064010`
4. `H[0x28] == uploaded_size`
5. `dcrc H[0x18] == tenda_crc(data[0x40:])` where `tenda_crc` is reflected CRC32 with custom polynomial **`0xebb480e0`** (init/xorout `0xFFFFFFFF`), followed by header CRC `hcrc @0x04`.

---

## 4. Kernel Capabilities (`vmlinux` `4.9.206`) & Hardware Split

> Kernel capability limits below apply to stock `4.9.206` only; Linux `6.12` includes `nftables`, `PPPoE`, and modern OpenWrt `25.12` tooling.

- **Present:** SquashFS v4.0 (XZ), JFFS2, OverlayFS, `xfrm_user` + `kmod-ipsec` + `ltq_crypto.ko` (EIP97 hardware crypto for **IPsec/strongSwan**), `iptables`/`fw3`/`ebtables`.
- **Absent:** `CONFIG_TUN` (`tun.ko` absent → no OpenVPN without compiling `tun.ko`), `ppp_generic` (no PPPoE → WAN uses DHCP or static IP), `wireguard`, `nf_tables`, `kexec`.
- **Switch separation:** `eth1` (LAN0/PoE socket) maps to `gswr` (`dev=1`, `nPortId=15`, trunk-capable) and `eth0_4` (LAN1 socket, seen at 1 Gb/s on 2026-12-18) maps to `gswl` (`dev=0`, `nPortId=5`). Note `switch_cli` reports **`eLink: 0` when link is UP** and `1` when DOWN. The i29 is normally cabled on LAN0/PoE only; LAN1 was seen up at 1000 Mb/s on 2026-12-18 ([`docs/history/BENCH_RESULTS_2026-12-18.md`](docs/history/BENCH_RESULTS_2026-12-18.md)), and U-Boot's network (TFTP, recovery) uses LAN1 (disassembly and emulation, [`docs/history/UART_AND_PORTS_2026-12-16.md`](docs/history/UART_AND_PORTS_2026-12-16.md)). LAN0 linked at 100 Mb/s from 2026-12-16 to 2026-12-18 because of a faulty cable; with another one it is back at 1000 Mb/s ([part A](docs/history/BENCH_RESULTS_2026-12-18.md#part-a-cables-and-lan1)).
- **IPv6 (before T31):** only SSH answered over IPv6; `uhttpd` did not (measured 2026-12-17). Since T31 Dropbear listens on IPv4 only ([`docs/history/RAM_TESTS_2026-12-17.md`](docs/history/RAM_TESTS_2026-12-17.md#b-t31-ipv6)).
- **Watchdogs & thermal guard:**
  - `sbin/limitTemperature.sh`: monitors `iw wlan0 iwlwav gPVT`, throttles TX (`sCoCPower`) at `105–110 °C` — **keep enabled**.
  - `etc/sh/ap_watchdog.sh`: checks `eth1` RX counters via `switch_cli` and resets link only (never reboots).
  - `etc/sh/check_wifi_cfg_process.sh` (cron `*/5`): reboots only if `iw` hangs in `D` state and `ac3000_config.radio.type == "ac3000"`. Disabling `ucloud*`, `httpd`, `uhttpd_ap`, `apmng_svr`, `ssdpd`, `ntdd`, `type_identify` triggers zero watchdog reboots.

---

## 5. Build Modes & Preserved Invariants

> Applies to repacking stock `4.9.206` firmware (`tools/tenda_unlock.py`, branch `legacy`) only — not Linux `6.12` `sysupgrade` images.

- **`--b256` (default, recommended):** SquashFS XZ `-b 262144` (matching factory block size) with zero trailing padding; allows `mtdsplit_parse_squashfs` to mount `rootfs_data` JFFS2 cleanly within `12 MiB` `rootfs`.
- **`--pad-512k`:** SquashFS `-b 524288` + zero-padding to exact factory file length (`10,962,746` bytes for V1.0.0.8).
- **Root password hash compatibility:** Target `musl` (`ld-musl-mips-sf.so.1`) supports DES and `$1$` (MD5-crypt) only — **not** `$5$`/`$6$`.
- **Boot calibration invariant:** `91_wireless_calib` calls `read_img wlanconfig` (needs `libsafec-3.3.so.3`) and `chown -R nwk:nwk` (`13_fix_group_user` creates `nwk` from `/usr/lib/opkg/info/*.control`).
- **Band Steering IPC invariant (`steerd` ↔ `msgd` + `msgagent`):** `/bin/steerd` (`scom_init`) requires `/var/run/msg_agent/{subscribe,unsubscribe,STEER_COM}` served by `/bin/msgagent` (`8,517 B`), which in turn requires `/var/run/msg.msgd.sock` served by `/bin/msgd` (`2,692 B`). Neither `msgd` nor `msgagent` opens any TCP/UDP sockets or contains cloud telemetry; disabling either causes `steerd` to exit in a `15 s` `procd` crash loop.
- **Native C telemetry (`i29prod`, measured on v2.0.0; current version 2.8.0):** Direct `AF_NETLINK` / `nl80211` `NL80211_CMD_GET_STATION` polling achieves `0` fast-loop forks (`~27–30.5 ms` avg fast tick, `~1 MiB` RSS) with startup hardware capability auto-detection (`eip97`, `nl80211`; the parts of the 4.9 system left it on 2027-01-01), passive L2 `AF_PACKET` (`ETH_P_ARP`) client learning, `CLOCK_MONOTONIC` uptime, non-blocking Mini-SmokePing (gateway + `1.1.1.1`), host ASan/UBSan unit tests (`8/8` at measurement time, `25/25` suites on 2027-01-01), and `~38,520 KiB` (`~37.6 MiB`) live `MemAvailable` after decloudification & AP module reclaim.
