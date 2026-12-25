# Raw text artifacts of the 2026-12-14 analysis (T21 and follow-ups)

These are the text outputs behind docs/guides/UBOOT_RECOVERY_G2.md, docs/reference/HARDWARE_MAP.md, docs/history/BOOTLOG_2026-12-14.md and docs/history/DEVICE_INVENTORY_2026-12-14.md. They are kept for context and future cross-checks.
Everything was collected **read-only** on the i29 (`ssh i29`; no flash, uci, sysctl or module change), except the one reboot (`ssh i29 reboot`, 22:43:30) that the owner asked for.

**Excluded on purpose** (AGENTS.md, public repo): every binary, namely mtd1/2/3 dumps, uboot_main.bin, i29.dtb, pcap, `.venv`. Also excluded: syms.json and uboot_full.dis (the full disassembly of the proprietary U-Boot). They remain on the maintainer's machine (~/Desktop/i29-dumps/).

## Redactions (applied by script, then checked with grep)
- **MAC addresses**: OUI kept, last 3 bytes → `xx:xx:xx`. This covers the colon, dash and compact forms (`58d9d5xxxxxx`), and applies to the router, the PCs and the Wi-Fi stations in logs. Not masked: multicast/broadcast addresses and the all-zero address.
- **Masked to `<redacted>`**: the U-Boot env values `serialnumber`, `pin_code` (WPS PIN), `ucloud_sn` and `wl0_ssid`, plus every Wi-Fi SSID value.
- Wi-Fi keys, PSK, SAE, WPS and passwords were already filtered at collection time; a grep for `psk|passphrase|password|pin_code|serial|token|secret|key=` finds nothing sensitive.
- **Kept**: `gatewayip=192.162.1.1` is a Tenda default typo in the U-Boot env, not a user address. Private LAN addresses (192.168.1.x). The hostapd RADIUS accounting session IDs (random).

## Files
| File | Source / command | Captured |
|---|---|---|
| `T21_findings.md` | Read-only U-Boot analysis: hashes, env A/B, strings, U_BOOT_CMD table, disassembly excerpts, answers, port map, Unicorn emulation (§9), hardware inventory (§10). | 2026-12-14 17:20–21:35 |
| `i29.dts` | `/sys/firmware/fdt` decompiled on the Mac (Python FDT parser; no dtc). | 21:34 |
| `dmesg_boot_full.txt` | `cat /proc/uptime; dmesg`, uptime 40.9 s after the reboot: complete boot log from [0.000000]. | 22:44:41 |
| `dmesg_60s.txt` | Same, uptime 78.6 s (already wrapping because of `td_multiap_steer` DBG spam). | 22:45:30 |
| `logread_boot.txt` | `cat /proc/uptime; logread` (syslog, includes the kernel log and services). | 22:44:41 |
| `meminfo_iomem_cmdline_boot.txt` | `/sys/bus/spi/devices/*/spi-nor/*` (empty on 4.9), `head -5 /proc/meminfo`, `/proc/iomem`, `/proc/cmdline`. | 22:44:42 |
| `inventory_00_recon_overview.txt` | Broad first pass: version, cpuinfo, meminfo, cmdline, mtd, mounts, DT model, iomem, interrupts, modules, watchdog, LEDs, GPIO (debugfs), buttons, thermal, clk_summary, `ip -d link`, `netstat -lntup`, `ps w`, init.d, cron, upgrade tools, uci system, uci wireless (non-secret keys only), ubus, /proc, platform devices, mtlk topology. | 21:33 |
| `inventory_01_system_extra.txt` | `uname -a`, /proc/devices, /proc/filesystems, uptime, free, mount. | 21:34 |
| `inventory_02_kernel_security.txt` | config.gz (absent), modules_disabled, kptr/dmesg_restrict, ASLR, kexec symbols, /dev/mem, watchdog sysfs. | 21:34 |
| `inventory_03_modules.txt` | `ls -la /lib/modules/4.9.206`, vermagic per .ko. | 21:34 |
| `inventory_05_buses_mtd.txt` | PCI sysfs (ids, class, BARs, driver), usb/spi/i2c devices, /sys/class/mtd/*. | 21:34 |
| `inventory_06_buttons.txt` | /etc/hotplug.d/button, /etc/rc.button/{reset,rfkill,power}. | 21:34 |
| `inventory_07_network.txt` | `ip addr`, `brctl show`, /proc/net/dev, interface MACs, `switch_cli GSW_PORT_LINK_CFG_GET` ports 1–6 (read op). | 21:34 |
| `inventory_08_wifi.txt` | `iw list`, `iw dev`, `hostapd_cli status` (secrets filtered), thermal zones. | 21:34 |
| `inventory_09_firmware.txt` | sha256 of /lib/firmware, Wi-Fi FW version strings, /tmp/wlanconfig listing and md5, tar listing of the calibration archive. | 21:34 |
| `inventory_10_userland.txt` | Binaries in /usr/sbin, /usr/bin, /sbin, /bin, /rom/usr/sbin; opkg count; init.d list. | 21:34 |
| `inventory_11_boot_interface.txt` | U-Boot/upgrade tools from Linux (`uboot_env`, `read_img`, `upgrade` strings), /etc/fw_env.config (absent). Nothing was executed. | 21:34 |
| `inventory_SUMMARY.md` | Summary of the inventory. | 21:35 |
| `HARDWARE_MAP_raw_notes.md` | Analyst's hardware map (DT, sysfs, MDIO, boot log). Superseded by docs/reference/HARDWARE_MAP.md where they differ. | 21:40–22:50 |
| `BOOT_FINDINGS.md` | Analysis of the boot log (W25Q128, RAM, WAVE600 calibration, GPHY mux, watchdog). | 22:46 |
