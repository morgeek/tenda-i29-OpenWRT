#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Adds the two i29 devices to a checkout of the community xrx500 port (Linux 6.12). Used by the research CI; can be run by hand.
#   sh apply.sh <port checkout> <this repository>          needs the network, see openwrt-update.sh
#
#   tenda_i29        factory flash layout. Only for tests from RAM (initramfs): never flashed.
#   tenda_i29-guard  layout of the boot guard (antibrick/layout.h): the main image that i29-install puts at 0x410000.
#
# Fails if the port has changed in a way the edits below do not expect: a half-applied port would build an image that
# looks right and is not.
set -eu
port=$(cd "$1" && pwd)
repo=$(cd "$2" && pwd)
k=$repo/research/kernel-6.12
lantiq=$port/target/linux/lantiq
bf=$lantiq/xrx500/base-files
fail() { echo "::error::port/apply.sh: $*" >&2; exit 1; }

# Wi-Fi patches that must never be separated: such an image must not exist
sh "$k/wave600-gen6b/check_pairs.sh" "$k/wave600-gen6b" "$lantiq/files/drivers/net/wireless/intel/wave600" ||
	fail "the Wi-Fi driver must not be built like this"

# The web server of the port's release can be taken over without a password: OpenWrt's own correction, from its repository.
# The kernel comes from there too
sh "$k/port/openwrt-update.sh" "$port"

# K7 (docs/history/FIRST_BOOT_ODDS_6.12.md): the kernel version is the one the tests of this repository ran on. Linux d1cb143
# ("irqchip/mips-gic: Prevent indirect access to clusters without CPU cores"), in kernels after 6.12, leaves the CPU timer's
# interrupt masked on a single-cluster chip like the GRX350: the start then hangs in calibrate_delay, with no message
# (fixed by e7ea0d988 in the FRITZ!Box port). irq-mips-gic.c of 6.12.122 is the one of 6.12.112, without that change.
# Before the next version: compare this file again. The CI refuses such a kernel too, in the emulated start
# (tools/emu_kernel_start.py), which checks that the timer's interrupt is mapped and unmasked.
grep -qx 'LINUX_VERSION-6.12 = .122' "$port/target/linux/generic/kernel-6.12" ||
	fail "the kernel is not 6.12.122: $(grep LINUX_VERSION-6.12 "$port/target/linux/generic/kernel-6.12"). See K7 above before changing it"

# Passwords cannot be tried without end on the web server (T126, uhttpd/README.md);
# serve pre-compressed .gz assets and send basic HTTP security headers (T241, image 18).
mkdir -p "$port/package/network/services/uhttpd/patches"
cp "$k/uhttpd/100-ubus-limit-failed-logins.patch" "$port/package/network/services/uhttpd/patches/"
cp "$k/uhttpd/101-serve-precompressed-gz-and-headers.patch" "$port/package/network/services/uhttpd/patches/"

# Save ~3.37 MB VmRSS in pure AP mode (T246): only launch wpa_supplicant when wireless has a sta/mesh/adhoc iface (W12).
wpad_init=$port/package/network/services/hostapd/files/wpad.init
[ -f "$wpad_init" ] || fail "wpad.init not found"
grep -qxF '	if [ -x "/usr/sbin/wpa_supplicant" ]; then' "$wpad_init" || fail "wpad.init: wpa_supplicant block changed"
sed -i 's#^	if \[ -x "/usr/sbin/wpa_supplicant" \]; then$#	if [ -x "/usr/sbin/wpa_supplicant" ] \&\& uci -q show wireless 2>/dev/null | grep -qE "\\.mode='\''(sta|mesh|adhoc)'\''$"; then#' "$wpad_init"
[ "$(grep -c "wpa_supplicant.*uci -q show wireless" "$wpad_init")" = 1 ] || fail "wpad.init: AP-only wpa_supplicant guard failed"
# In OpenWrt 25.12 ucode wifi-scripts, mac80211.sh calls supplicant.setup() even when supplicant_data is empty,
# causing a 30s 'ubus wait_for wpa_supplicant' hang and SUPPLICANT_START_FAILED when wpa_supplicant is skipped (T246).
mac80211_uc=$port/package/network/config/wifi-scripts/files-ucode/lib/netifd/wireless/mac80211.sh
[ -f "$mac80211_uc" ] || fail "mac80211.sh (ucode) not found"
grep -qxF "	if (fs.access('/usr/sbin/wpa_supplicant', 'x'))" "$mac80211_uc" || fail "mac80211.sh: supplicant.setup guard changed"
sed -i "s#^	if (fs.access('/usr/sbin/wpa_supplicant', 'x'))\$#	if (fs.access('/usr/sbin/wpa_supplicant', 'x') \&\& (length(supplicant_data) > 0 || global.ubus.list('wpa_supplicant')))#" "$mac80211_uc"
[ "$(grep -c "global.ubus.list('wpa_supplicant')" "$mac80211_uc")" = 1 ] || fail "mac80211.sh: AP-only supplicant.setup guard failed"

# A change of channel that the clients follow, where a restart of the radio lost them (W28). Off until its trial has passed
patch -d "$port" -p1 -F0 --no-backup-if-mismatch < "$k/wifi-scripts/hostapd-follow-channel.patch" || fail "hostapd.uc has changed: hostapd-follow-channel.patch"

# A settings file is not lost when the storage is full (B9, uci/test_full_storage.py)
mkdir -p "$port/package/system/uci/patches"
cp "$k/uci/100-commit-keep-the-file-when-the-write-fails.patch" "$port/package/system/uci/patches/"

# The "small_flash" of the workflow is for the kernel, but it also cuts the SSH server: RSA keys only, no post-quantum key
# exchange. The i29 has room for what OpenWrt gives to other devices, and the NAS backup asks for an Ed25519 key
db=$port/package/network/services/dropbear/Config.in
sed -i 's/default y if !SMALL_FLASH$/default y/' "$db"
[ "$(grep -A2 'config DROPBEAR_ED25519$' "$db" | tail -n 1 | tr -d '\t ')" = defaulty ] || fail "dropbear: Ed25519 not enabled"
! grep -q SMALL_FLASH "$db" || fail "dropbear: small_flash still changes $(grep -c SMALL_FLASH "$db") options"
# And it starts the programs that the network reaches (SSH, web, DNS, hostapd...) at the same address each time. OpenWrt's
# usual choice instead, a random one (PIE); usteer, i29-mqttd and i29prod ask for it in their own Makefile (G9)
cb=$port/config/Config-build.in
sed -i '/^\t*default PKG_ASLR_PIE_NONE if ((SMALL_FLASH/d' "$cb"
[ "$(grep -A1 'prompt "User space ASLR PIE compilation"$' "$cb" | tail -n 1 | tr -d '\t')" = "default PKG_ASLR_PIE_REGULAR" ] || fail "programs at a random address: not enabled"

# Two builds of one commit give the same bytes (G5, "The same bytes twice" in README.md, tools/compare_builds.py). What differed:
# - the kernel's banner named the user and the computer that built it
kc=$port/config/Config-kernel.in
sed -i '/^config KERNEL_BUILD_\(USER\|DOMAIN\)$/,/^\thelp$/ s/^\tdefault ""$/\tdefault "i29"/' "$kc"
[ "$(grep -c '^	default "i29"$' "$kc")" = 2 ] || fail "Config-kernel.in: the name of the builder is still in the kernel"
# - each build made a new package key, and the image trusted it. The packages that an owner adds come from OpenWrt, signed with
#   OpenWrt's own key, which stays
bk=$port/package/base-files/Makefile
sed -i '/^\t$(CP) $(BUILD_KEY_APK_PUB) $(1)\/etc\/apk\/keys\/$/d' "$bk"
! grep -q BUILD_KEY_APK "$bk" || fail "base-files: the key of the build would still be in the image"
# - the vDSO inside the kernel kept a trace of the folder of the build
cp "$k/soc/988-mips-vdso-no-build-folder-in-build-id.patch" "$lantiq/patches-6.12/"
# - a package whose sources are in a checkout took its date from there: the hour of the "git clone". Now the date of the port at most
pd=$port/include/package-defaults.mk
sed -i 's/^\t\tcut -d. -f1 | sort -n | tail -n1 > $(PKG_BUILD_DIR)\/version.date$/\t\tcut -d. -f1 | sort -n | (tail -n1; echo $(SOURCE_DATE_EPOCH)) | sort -n | head -n1 > $(PKG_BUILD_DIR)\/version.date/' "$pd"
[ "$(grep -c 'echo $(SOURCE_DATE_EPOCH)) | sort -n | head -n1 > $(PKG_BUILD_DIR)/version.date$' "$pd")" = 1 ] || fail "package-defaults.mk: the date of the packages"
sd=$port/scripts/get_source_date_epoch.sh
sed -i 's/^try_version || try_git || try_hg || try_mtime /try_version || try_git || try_hg || { SOURCE=${TOPDIR:-.}; try_version; } || try_mtime /' "$sd"
[ "$(grep -c '{ SOURCE=${TOPDIR:-.}; try_version; } || try_mtime ' "$sd")" = 1 ] || fail "get_source_date_epoch.sh: the date of the packages"
# - iperf3 kept the length of the folder's name: libtool reads libatomic.la and puts the folder of the compiler in the program,
#   which OpenWrt then writes over with as many X. Without that file, the library is found all the same
gf=$port/toolchain/gcc/final/Makefile
sed -i 's/^\t$(RM) $(TOOLCHAIN_DIR)\/lib\/libiberty.a$/& $(TOOLCHAIN_DIR)\/lib\/libatomic.la/' "$gf"
[ "$(grep -c 'libatomic.la$' "$gf")" = 1 ] || fail "toolchain/gcc/final: libatomic.la would stay"
# - and at the end of this script, the rights of the files

# Device trees and image recipes
cp "$k/grx500_tenda_i29.dts" "$k/antibrick/grx500_tenda_i29-guard.dts" "$lantiq/files/arch/mips/boot/dts/lantiq/"
cat "$k/xrx500-tenda_i29.mk" "$k/antibrick/xrx500-tenda_i29-guard.mk" >> "$lantiq/image/xrx500.mk"

# Boot attempts shared with the guard (i29-state, i29-confirm) and the settings backup (i29-cfgbackup), in the guard image only
mkdir -p "$port/package/i29-bootstate/files"
cp "$k/antibrick/main/Makefile" "$port/package/i29-bootstate/"
cp "$k/antibrick/i29-state" "$k/antibrick/i29-cfgbackup" "$k/antibrick/main/i29-confirm.init" "$k/antibrick/main/i29-cfgbackup.init" \
	"$k/antibrick/main/10-i29-cfgbackup.uci-defaults" "$port/package/i29-bootstate/files/"

# The /pro/ interface and its back end, in both images (DEVICE_PACKAGES). Needs the "packages" and "luci" feeds for nixio and jsonc.
mkdir -p "$port/package/i29-pro/files" "$port/package/i29-pro/src"
cp "$repo/src/i29prod/i29prod.c" "$repo/src/i29prod/"*.inc "$port/package/i29-pro/src/"
cp "$k/pro/Makefile" "$port/package/i29-pro/"
sh "$k/pro/stage.sh" "$repo" "$port/package/i29-pro/files"

# i29-mqttd, the MQTT 5 link to Home Assistant (docs/reference/MQTT_HOME_ASSISTANT_SPEC.md), in both images. Needs
# libmosquitto-nossl from the "packages" feed.
mkdir -p "$port/package/i29-mqttd/files" "$port/package/i29-mqttd/src"
cp "$repo/src/i29-mqttd/main.c" "$repo/src/i29-mqttd/core.c" "$repo/src/i29-mqttd/core.h" "$port/package/i29-mqttd/src/"
cp "$k/mqttd/Makefile" "$port/package/i29-mqttd/"
cp "$k/mqttd/files/i29-mqttd.init" "$k/mqttd/files/i29mqtt.config" "$port/package/i29-mqttd/files/"
# i29acme: reads the other i29s of the owner (pinned HTTPS), and asks Let's Encrypt for a certificate. Run by /pro/ only
mkdir -p "$port/package/i29-acme/src"
cp "$repo/src/acme/i29acme.c" "$port/package/i29-acme/src/"
cp "$k/acme/Makefile" "$port/package/i29-acme/"

# usteer, for band steering: the packages feed is not fetched, and it needs a fix to move Linux and Android clients
mkdir -p "$port/package/usteer"
cp -R "$k/usteer/." "$port/package/usteer/"

# Network acceleration (T71, T101, docs/reference/HW_BRIDGE_OFFLOAD_6.12.md). After the patches of wave600-gen6b/, which change the same
# files. All off: flow_offloading_hw stays off, right_fdb is empty and right_auto is off until someone writes to them.
for p in "$k"/offload/00*.patch; do
	patch -d "$port" -p1 -F0 -N -s < "$p" || fail "$(basename "$p") does not apply"
done

# Measurement and lighter packet path (T95, docs/reference/HARDWARE_MAX_6.12.md). After offload/, which changes the same files. All off.
for p in "$k"/datapath/00*.patch; do
	patch -d "$port" -p1 -F0 -N -s < "$p" || fail "$(basename "$p") does not apply"
done

# Watchdog of the SoC: driver, Kconfig entry, and on in the kernel configuration. Temperature sensor of the SoC: the port's
# driver refuses any board but the AX50. Same chip, same register on the i29 (chiptop 0x16080000 + 0x100, stock device tree).
mkdir -p "$lantiq/files/drivers/watchdog"
cp "$k/soc/grx500_wdt.c" "$lantiq/files/drivers/watchdog/"
cp "$k/soc/990-i29-grx500-wdt.patch" "$lantiq/patches-6.12/"
echo 'CONFIG_GRX500_WDT=y' >> "$lantiq/xrx500/config-6.12"
hw=$lantiq/files/drivers/hwmon/grx500_hwmon.c
sed -i 's/if (!of_machine_is_compatible("tplink,archer-ax50-v1")) return/if (!of_machine_is_compatible("tplink,archer-ax50-v1") \&\& !of_machine_is_compatible("tenda,i29")) return/' "$hw"
[ "$(grep -c '"tenda,i29"' "$hw")" = 1 ] || fail "grx500_hwmon.c: the i29 did not apply"
# Sensor channel: Tenda's kernel (ltq_grx500_get_temp, read in the factory image) measures the processor on channel 0
# (control bits 8-10 stay 0 between its readings, test 1 of 2026-12-18); the AX50 driver asks for channel 1. Same
# start/valid-bit (bit 31)/stop protocol and the same formula otherwise.
sed -i 's/| BIT(8) | BIT(0), s->base);/| (of_machine_is_compatible("tenda,i29") ? 0 : BIT(8)) | BIT(0), s->base);/' "$hw"
[ "$(grep -c 'of_machine_is_compatible("tenda,i29") ? 0 : BIT(8)' "$hw")" = 1 ] || fail "grx500_hwmon.c: the sensor channel of the i29 did not apply"

# Restart at 125 C on the processor, by the kernel alone (B6). Changes the driver above.
cp "$k/soc/998-i29-grx500-critical-temperature.patch" "$lantiq/patches-6.12/"

# The restart after a stuck processor (B6): Linux on MIPS waited for the answer of the stuck one, for ever.
cp "$k/soc/989-mips-smp-stop-never-waits.patch" "$lantiq/patches-6.12/"

# CPU frequency (800, 600, 150 MHz as the stock kernel), and the GPTC as sched_clock. Options in config-i29-trim.
mkdir -p "$lantiq/files/drivers/cpufreq"
cp "$k/soc/grx500-cpufreq.c" "$lantiq/files/drivers/cpufreq/"
cp "$k/soc/995-i29-grx500-cpufreq.patch" "$lantiq/patches-6.12/"
grep -q 'clocksource_register_hz(&gptc_clocksource, gptc_rate);' "$lantiq/files/arch/mips/lantiq/grx500/timer.c" \
	|| fail "grx500/timer.c: not the GPTC timer the cpufreq patch expects"

# The console's clock stays on (K3): the port switched it off at time_init while the early console still writes to it.
cp "$k/soc/996-i29-grx500-console-clock.patch" "$lantiq/patches-6.12/"
[ "$(grep -c 'clkdev_add_pmu("16[67]00000.serial", NULL, CGU_ON, CGU_REG_MODULE_0,' "$lantiq/files/arch/mips/lantiq/grx500/sysctrl.c")" = 2 ] \
	|| fail "grx500/sysctrl.c: not the UART clock registration the console clock patch expects"

# PHY of the two sockets: its own driver instead of the generic one, with Tenda's negotiation setting (D12, a trial)
cp "$k/soc/997-i29-xway-phy-multi-port.patch" "$lantiq/patches-6.12/"

# SPI controller, hence the flash: the port was written for boards with NAND and never drove it.
cp "$k/soc/991-i29-grx500-spi.patch" "$lantiq/patches-6.12/"

# Faults of Linux itself with the memory layout of this chip (EVA), found by others on a GRX350 (docs/history/PORT_COMPARISON_6.18.md)
cp "$k"/soc/99[234]-mips-*.patch "$lantiq/patches-6.12/"

# Network. The i29 stays an access point (maintainer, 2026-12-16): no wan and no firewall zone that refuses SSH.
# The guard image is installed on the home network, where 192.168.1.1 is often the box: both sockets in br-lan, address
# by DHCP (the rescue system keeps 192.168.2.1). The RAM test image answers at 192.168.1.1 on LAN1 only, for a PC on a
# direct cable (the socket U-Boot's TFTP uses): LAN0/PoE, on the home network, stays out of it so as not to clash with
# the box.
net=$bf/etc/board.d/02_network
[ "$(grep -c '^	\*)$' "$net")" = 1 ] || fail "02_network: no single default case"
sed -i 's/^\t\*)$/\ttenda,i29)\n\t\tucidef_set_interface_lan "lan1"\n\t\t;;\n\ttenda,i29-guard)\n\t\tucidef_set_interface_lan "lan0 lan1" "dhcp"\n\t\t;;\n\t*)/' "$net"
# MAC: ethaddr on the command line (the guard passes U-Boot's), as on the AX50. LAN only: there is no wan.
grep -q '^xrx500_setup_macs' "$net" || fail "02_network: xrx500_setup_macs not found"
sed -i '/^xrx500_setup_macs/,$ s/^\tesac$/\ttenda,i29|tenda,i29-guard)\n\t\tlabel_mac=$(grep -o '"'"'ethaddr=[0-9a-fA-F:]*'"'"' \/proc\/cmdline 2>\/dev\/null | cut -d= -f2)\n\t\tlan_mac="$label_mac"\n\t\t;;\n\tesac/' "$net"
[ "$(grep -c 'tenda,i29' "$net")" = 3 ] || fail "02_network: the i29 cases did not apply"

# Wi-Fi calibration: same container as the AX50 (gzip, tar, wlanconfig.gz, cal_wlan0.bin) in the "calibration" partition.
# Read only. Checked on the i29's own mtd4 dump by tools/wav600_cal_check (T25).
cal=$bf/lib/preinit/15_extract_wifi_caldata.sh
sed -i 's/^\ttplink,archer-ax50-v1)$/\ttplink,archer-ax50-v1|tenda,i29|tenda,i29-guard)/' "$cal"
grep -q '^\. /lib/functions\.sh$' "$cal" || sed -i 's|^\. /lib/functions/system\.sh$|. /lib/functions.sh\n. /lib/functions/system.sh|' "$cal"
# Run after mount_root on flash boots (writable overlay) and in initramfs hook on RAM boots.
sed -i 's/boot_hook_add preinit_mount_root extract_wifi_caldata/boot_hook_add preinit_mount_root extract_wifi_caldata\nboot_hook_add initramfs extract_wifi_caldata/' "$cal"
grep -q 'tenda,i29-guard)$' "$cal" || fail "15_extract_wifi_caldata.sh: the i29 case did not apply"

# sysupgrade: the port has no platform.sh for xrx500. Only the guard layout may be upgraded from Linux.
up=$bf/lib/upgrade/platform.sh
[ ! -e "$up" ] || fail "the port has its own $up now: merge the i29 case into it"
mkdir -p "$(dirname "$up")"
cp "$k/antibrick/main/platform.sh" "$up"

# The Wi-Fi firmware of the AX50 stays out of our images (T127): it is another vendor's, without a licence in the port, and the
# i29's chip refuses it. tools/i29_wifi_fw.py puts the i29's own files in an image, on the computer of its owner.
fw=$bf/lib/firmware
for f in ap_ram_gen6_wrx_600_real_phy host_interface_gen6 host_interface_gen6_dc_mode0 rx_handler_gen6 tx_sender_gen6 \
	ProgModel_gen6_Ant_Rx ProgModel_gen6_Ant_Tx ProgModel_gen6_Common PSD; do
	rm "$fw/$f.bin" || fail "lib/firmware/$f.bin: the port's Wi-Fi files have changed"
done
[ -z "$(find "$fw" -maxdepth 1 -type f)" ] || fail "more firmware files in the port: $(find "$fw" -maxdepth 1 -type f)"

# Wi-Fi scripts: addresses numbered like Tenda's (otherwise the second SSID of every radio of every i29 is 02:00:00:00:00:00),
# and the technical first interface of MaxLinear's driver (plan B). research/kernel-6.12/wifi-scripts/i29.uc
sh "$k/wifi-scripts/apply.sh" "$port/package/network/config/wifi-scripts/files-ucode"

# Files of the Pro stack for 6.12 (research/kernel-6.12/files/, when present): OpenWrt puts files/ into every image.
if [ -d "$k/files" ]; then
	mkdir -p "$port/files"
	cp -a "$k/files/." "$port/files/"
fi

# The image keeps the rights of many of these files: not those that the umask of this computer gave to the checkout (G5)
mkdir -p "$port/files"
chmod -R u=rwX,go=rX "$port/package" "$lantiq" "$port/files"
sed -i 's/^use strict;$/&\numask 022;/' "$port/scripts/feeds"		# nor to the feeds, which are fetched later
[ "$(grep -c '^umask 022;$' "$port/scripts/feeds")" = 1 ] || fail "scripts/feeds: no umask"

echo "port/apply.sh: tenda_i29 and tenda_i29-guard added to $port"
