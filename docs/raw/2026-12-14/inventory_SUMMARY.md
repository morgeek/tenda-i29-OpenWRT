# i29 inventory: read-only, 2026-12-14 ~21:35

Everything was collected over `ssh i29` with read commands only. Nothing was written to flash, uci or sysctl, and no module was loaded or unloaded. Secrets were filtered at collection time: Wi-Fi keys, PSK, WPS/PIN, passwords; a grep for leftovers finds none.
Files: 00_recon_overview.txt (broad first pass), 01_system_extra, 02_kernel_security, 03_modules, 05_buses_mtd, 06_buttons, 07_network, 08_wifi, 09_firmware, 10_userland, 11_boot_interface, i29.dtb (copy of /sys/firmware/fdt, 32751 bytes, DTB v17).
Note: groups 2/3/4/6 and PCI were collected before the scope change; they are kept for cross-checking with the other workstream.

## Platform
- Kernel `4.9.206 #0 SMP Wed Jul 10 08:17:48 UTC 2024`, gcc 8.3.0. Distribution "UGW 19.07.1 r10911-c155900f66" (`v19.07.1_intel`, target intel_mips/xrx500; opkg arch string mips_24kc_nomips16).
- DT model "EASY350 ANYWAN (GRX350) Main model", compatible `intel,easy350_anywan lantiq,grx500 lantiq,xrx500` (Intel reference board, adapted by Tenda).
- MemTotal 121712 kB, of which about 38 MB is available.
- Clocks: pll0b 2 GHz → cpu1clk 1 GHz, ddrclk 666 MHz, gswipclk 333 MHz; osc 40 MHz.
- CPU temperature 85.5 °C; trip points 115/125 °C.
- SPI NOR on `spi32766.1` (16 MiB, 64 KiB erase).
- MTD offsets: uboot 0x0, ubootconfigA 0x80000, ubootconfigB 0xA0000, calibration 0xC0000, kernel 0x100000, rootfs 0x300000 (12 MiB), **rootfs_data 0xD00000 (3 MiB, inside the rootfs range)**, res 0xF00000.
- No USB device, no I2C bus. Present but unused: 2 USB controllers (vbus gpio 426/427), DECT/VoIP/LTE LED names (generic Intel reference DT).

## Network / switch
- **eth1 = Livebox socket = GSWIP-R** (WAN interface "lantiq,wan", 1 Gb/s link). **eth0_1..5 = GSWIP-L ports 2..6.** **eth0_4 = PoE socket (GSWIP-L port 5, PHY 5): no link.** All GSWIP-L ports report link down.
- br-lan bridges eth1, eth0_4 and the Wi-Fi interfaces, with STP on. AP mode, 192.168.1.7.
- Listening services: dropbear :22, uhttpd :80/:443 (0.0.0.0), Tenda `td_client_ip` on tcp 127.0.0.1:10062 and **udp :67** (Tenda DHCP/client discovery).

## Wi-Fi
- 2 × Intel WAVE600 (8086:09d0) over PCIe, BARs 0xb8000000 and 0xb4000000. mtlk driver 6.1.0_bp.0.27, firmware FW_WLAN6.1.1.72_CAE_20201204.
- The Wi-Fi firmware is ThreadX G5.7.5.0 on ARC HS cores: Upper CPU and Lower0/Lower1 MAC.
- phy0 = 2.4 GHz (ch 11), phy1 = 5 GHz (ch 36, 80 MHz, 30 dBm, DFS channels 52–144 allowed).
- Calibration: /tmp/wlanconfig only holds cal_wlan0.bin (2048 B). **The cal_wlan2.bin symlink is dangling**, yet 5 GHz works (to check whether it uses default or OTP calibration).
- sha256 of all /lib/firmware files are in 09_firmware.txt (reference for a future kernel).

## Userland / cloud
- Tenda services: `ucloud` / `ucloud_ctl` / `time_check_ucloud` (Tenda cloud), `td_client_ip`, `td_band_steer`, `steerd`, `apmng_svr`, `msgagent` / `msgd`, `ntdd`, `ate` (factory test mode, used by the reset button), `ssdpd`, `openlldpd`, `telnet` init script, `wavFactoryReset`.
- Ours: i29prod, i29acme, i29-rollback, i29-health-guard (cron every 5 min), LED schedule (cron 23:00 / 07:00).
- 216 opkg packages.
- Reset button: gpio-keys-polled "reset", KEY_RESTART (0x198), **gpio-450 (pinctrl pin 2, active low)**. Scripts are in /etc/rc.button (`reset`, `failsafe`, `reboot` after 5 s held, `rfkill`, `power`).

## Boot / U-Boot from Linux (important for M7)
- Present on the router: `/usr/sbin/uboot_env`, `read_img`, `upgrade`, `secure_upgrade.sh`, `uboot_img_vars.sh`, `upgraded`, plus `flash_erase(all)`, `mtd`.
- read_img and upgrade embed a U-Boot env reader/writer: `vol_mgmt ubootcfg_dump … ubootconfigA/B` to /tmp/ubootconfig, CRC check, `set_env` + `vol_mgmt ubootcfg_write`.
  → **Linux can read, and also write, the U-Boot environment without a serial console** (fw_setenv equivalent). There is no /etc/fw_env.config.
  - `upgrade file image_type expand_direction saveenv_copy [reboot]` writes kernel / rootfs / uboot via f_<img>_addr/size from the env.
  - **Not executed. These tools write.**
- **Corrected since: do not write this environment.** U-Boot ignores it, except `ethaddr` (2026-12-15), and its only live socket is LAN1, not the PoE one (2026-12-16). As written that day:
- Consequence for the "TFTP test kernel without UART" idea (changing bootcmd to `tftp … ; bootm`): U-Boot's network (TFTP or the Tenda listener) only works through GSWIP-L, so the PoE socket. The Livebox socket (eth1/GSWIP-R) is dead in U-Boot. Changing bootcmd without a data link on the PoE socket would make the router unbootable. Prerequisite: an ordinary data cable on the PoE injector's DATA IN.

## Security / M7 notes
- kexec: `sys_kexec_load` is only a weak stub (W), so **kexec is not available** in this kernel.
- No /proc/config.gz. Module signing: no symbols (unsigned modules accepted). modules_disabled=0, kptr_restrict=0, dmesg_restrict=1, ASLR=2. /dev/mem is present (root only).
- Watchdog: watchdog0 "Hardware Watchdog for GRX500", **active, timeout 30 s**, nowayout=0, bootstatus 0. watchdog1/2 are inactive (3 s).
  It is started by Linux; U-Boot has no watchdog code. A new kernel without this driver would not be reset if it hangs.
- dmesg: the ring buffer is flooded by `td_multiap_steer` DBG messages, so boot messages are lost after a few minutes.
