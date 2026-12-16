# Verified Facts & Guarantees — Tenda i29 V1.0 (Source of Truth)

Authoritative technical reference combining **static binary reverse engineering** and **live hardware runtime verification** strictly for **Tenda i29 Hardware Revision V1.0 ONLY** (upgrade baseline verified coming from the latest stock Tenda firmware **`V1.0.0.8(1975)`**, `US_i29V1.0in_V1.0.0.8(1975)`).

---

## 1. Live Hardware Measurements (Observed on Device)

| Metric / Property | Live Observed Value | Source on Device |
|---|---|---|
| **Kernel & Arch** | `Linux i29 4.9.206 #0 SMP ... mips GNU/Linux` | `uname -a` |
| **CPU Model & ASEs** | `MIPS interAptiv (multi) V2.0`, `3` Linux CPUs (`cpu@3` reserved for MPEFW), `ASEs: dsp mt eva` (**NO MIPS16**) | `/proc/cpuinfo` |
| **Usable RAM** | `121 712 KiB` (`mem=128M@512M` in kernel cmdline, `~37.4 MiB` available after debloat) | `free -m`, `/proc/cmdline` |
| **SPI NOR Flash (`16 MiB`)** | `mtd0` (16M), `mtd1` uboot (512K), `mtd2/3` ubootconfigA/B (128K), `mtd4` calibration (256K), `mtd5` kernel (2M), `mtd6` rootfs (12M), `mtd7` rootfs_data (3M JFFS2), `mtd8` res (1M) | `/proc/mtd` |
| **Overlay (`/dev/mtdblock7`)** | `3.0 MiB` total; `~1.9 MiB` used (`~1.1 MiB` free) with Core Pro (`Dropbear 2026.95`) + LuCI + `mbedtls 3.6.8 LTS` TLS 1.3 + `i29prod` (measured with v2.0.0; current version 2.6.0) + minified `/pro/` | `df -h /overlay` |
| **Intel PPA Offload** | LAN Acceleration `enabled`, WAN Acceleration `enabled` (`2048`/`2048` entries, `0` collisions) | `ppacmd status` |
| **Wi-Fi 6 Radios (`mtlk.ko`)** | `wlan2.1` (5 GHz, ch 40, `160 MHz`, 30 dBm) + `wlan0.1` (2.4 GHz, ch 13, `20 MHz`, 30 dBm) | `iw dev` |
| **Radio Temperature (`gPVT`)** | `77–78 °C` under idle/22-23 stations (`limitTemperature.sh` throttles at `105–110 °C`) | `iw wlan0 iwlwav gPVT` |
| **`ubusd` Socket Path** | `/var/run/ubus/ubus.sock` (not `/var/run/ubus.sock`) | `ls /var/run/ubus/` |

---

## 2. Package Architecture Rule (Hardware-Proven)

- **Why `mips_24kc` fails with `Bus error` (`SIGBUS`):** OpenWrt 19.07.1 `mips_24kc` packages are built with `-mips16` (`e_flags = 0x74001005`, `EF_MIPS_ARCH_ASE_M16`). Because the i29's `MIPS interAptiv` CPU does not implement MIPS16e, `dnsmasq`, `iperf3`, and `https-dns-proxy` from `mips_24kc` immediately raise `Bus error` (`exit 138`).
- **Working binary target:** OpenWrt 19.07.1 **`mips_mips32`** (`e_flags = 0x50001005`, big-endian `musl` soft-float, **0 % MIPS16**), plus our CI-built packages such as `dropbear_2026.95-1_mips_mips32.ipk` and the web stack (`e_flags = 0x70001005`, zero MIPS16, `-march=mips32 -mno-mips16`).
- **`libiwinfo`:** formerly `libiwinfo20181126` + `libiwinfo-lua` from `19.07.1/targets/brcm63xx/generic/packages/` (non-MIPS16). Since 2026-12-15 the web stack (`libiwinfo20230701`, uhttpd, rpcd, libustream-ssl…) is built from OpenWrt 25.12 sources by `tools/build_ubus_stack.sh` (see `docs/PACKAGE_MODERNIZATION_M6.md` §6); not yet run on hardware (T15).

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

- **Present:** SquashFS v4.0 (XZ), JFFS2, OverlayFS, `xfrm_user` + `kmod-ipsec` + `ltq_crypto.ko` (EIP97 hardware crypto for **IPsec/strongSwan**), `iptables`/`fw3`/`ebtables`.
- **Absent:** `CONFIG_TUN` (`tun.ko` absent → no OpenVPN without compiling `tun.ko`), `ppp_generic` (no PPPoE → WAN uses DHCP or static IP), `wireguard`, `nf_tables`.
- **Switch separation:** `eth1` (LAN0/PoE socket) maps to `gswr` (`dev=1`, `nPortId=15`, trunk-capable) and `eth0_4` (LAN1 socket, by elimination) maps to `gswl` (`dev=0`, `nPortId=5`). Note `switch_cli` reports **`eLink: 0` when link is UP** and `1` when DOWN.
- **Watchdogs & thermal guard:**
  - `sbin/limitTemperature.sh`: monitors `iw wlan0 iwlwav gPVT`, throttles TX (`sCoCPower`) at `105–110 °C` — **keep enabled**.
  - `etc/sh/ap_watchdog.sh`: checks `eth1` RX counters via `switch_cli` and resets link only (never reboots).
  - `etc/sh/check_wifi_cfg_process.sh` (cron `*/5`): reboots only if `iw` hangs in `D` state and `ac3000_config.radio.type == "ac3000"`. Disabling `ucloud*`, `httpd`, `uhttpd_ap`, `apmng_svr`, `ssdpd`, `ntdd`, `type_identify` triggers zero watchdog reboots.

---

## 5. Build Modes & Preserved Invariants

- **`--b256` (default, recommended):** SquashFS XZ `-b 262144` (matching factory block size) with zero trailing padding; allows `mtdsplit_parse_squashfs` to mount `rootfs_data` JFFS2 cleanly within `12 MiB` `rootfs`.
- **`--pad-512k`:** SquashFS `-b 524288` + zero-padding to exact factory file length (`10,962,746` bytes for V1.0.0.8).
- **Root password hash compatibility:** Target `musl` (`ld-musl-mips-sf.so.1`) supports DES and `$1$` (MD5-crypt) only — **not** `$5$`/`$6$`.
- **Boot calibration invariant:** `91_wireless_calib` calls `read_img wlanconfig` (needs `libsafec-3.3.so.3`) and `chown -R nwk:nwk` (`13_fix_group_user` creates `nwk` from `/usr/lib/opkg/info/*.control`).
- **Band Steering IPC invariant (`steerd` ↔ `msgd` + `msgagent`):** `/bin/steerd` (`scom_init`) requires `/var/run/msg_agent/{subscribe,unsubscribe,STEER_COM}` served by `/bin/msgagent` (`8,517 B`), which in turn requires `/var/run/msg.msgd.sock` served by `/bin/msgd` (`2,692 B`). Neither `msgd` nor `msgagent` opens any TCP/UDP sockets or contains cloud telemetry; disabling either causes `steerd` to exit in a `15 s` `procd` crash loop.
- **Native C telemetry (`i29prod`, measured on v2.0.0; current version 2.6.0):** Direct `AF_NETLINK` / `nl80211` `NL80211_CMD_GET_STATION` polling achieves `0` fast-loop forks (`~27–30.5 ms` avg fast tick, `~1 MiB` RSS) with startup hardware capability auto-detection (`mtlk`, `ppa`, `gswip`, `eip97`, `nl80211`), passive L2 `AF_PACKET` (`ETH_P_ARP`) client learning, `CLOCK_MONOTONIC` uptime, non-blocking Mini-SmokePing (gateway + `1.1.1.1`), host ASan/UBSan unit tests (`8/8` at measurement time, `24/24` suites today), and `~38,520 KiB` (`~37.6 MiB`) live `MemAvailable` after decloudification & AP module reclaim.
