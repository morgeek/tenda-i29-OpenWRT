#!/bin/sh
# Files of the Linux 6.12 image (research/kernel-6.12/files/), in a throwaway OpenWrt 24.10 container
# (real uci and BusyBox ash):
#  1. i29-wifi-compat gives the stock section names to a Wi-Fi config written by OpenWrt, with the
#     two radios in the "wrong" order, and changes nothing on a second run.
#  2. i29-thermal caps the TX power at 110 C and gives the configured power back below 105 C; holds the CPU at 150 MHz
#     with the processor at 115 C, back to 800 MHz below 110 C.
#  3. i29-cpufreq applies the CPU profile of /pro/, and does nothing without one.
# Usage: docker run --rm -v "$PWD:/src:ro" openwrt/rootfs:x86-64-24.10.4 sh /src/tests/integration/image612_files_it.sh
F=/src/research/kernel-6.12/files
fail=0
ko() { echo "  FAIL $1"; fail=1; }
ok() { echo "  ok   $1"; }

echo "=== 1. i29-wifi-compat"
mkdir -p /etc/config
cat > /etc/config/wireless <<'EOF'
config wifi-device 'radio0'
	option type 'mac80211'
	option path 'pci0000:02/0000:02:00.0/0000:03:00.0'
	option band '5g'
	option channel '36'
	option htmode 'HE80'

config wifi-iface 'default_radio0'
	option device 'radio0'
	option network 'lan'
	option mode 'ap'
	option ssid 'OpenWrt'
	option encryption 'none'

config wifi-device 'radio1'
	option type 'mac80211'
	option path 'pci0000:00/0000:00:00.0/0000:01:00.0'
	option band '2g'
	option channel '11'
	option txpower '14'

config wifi-iface 'default_radio1'
	option device 'radio1'
	option network 'lan'
	option mode 'ap'
	option ssid 'OpenWrt'
	option encryption 'none'

config wifi-iface 'guest24'
	option device 'radio1'
	option mode 'ap'
	option ssid 'Guest'

config wifi-iface 'sta5'
	option device 'radio0'
	option mode 'sta'
	option ssid 'Upstream'
EOF
sh "$F/usr/libexec/i29-wifi-compat"
[ "$(uci -q get wireless.radio0.band)" = 2g ] && [ "$(uci -q get wireless.radio1.band)" = 5g ] && ok "radio0 = 2.4 GHz, radio1 = 5 GHz" || ko "radio names by band"
[ "$(uci -q get wireless.radio0.txpower)" = 14 ] && [ "$(uci -q get wireless.radio1.htmode)" = HE80 ] && ok "radio options moved with their radio" || ko "radio options"
[ "$(uci -q get wireless.radio0_0.device)" = radio0 ] && [ "$(uci -q get wireless.radio0_0.ssid)" = OpenWrt ] && ok "first 2.4 GHz SSID = radio0_0" || ko "radio0_0"
[ "$(uci -q get wireless.radio0_1.ssid)" = Guest ] && [ "$(uci -q get wireless.radio0_1.device)" = radio0 ] && ok "second 2.4 GHz SSID = radio0_1" || ko "radio0_1"
[ "$(uci -q get wireless.radio1_0.device)" = radio1 ] && ok "5 GHz SSID = radio1_0" || ko "radio1_0"
[ "$(uci -q get wireless.sta5.mode)" = sta ] && [ "$(uci -q get wireless.sta5.device)" = radio1 ] && ok "client interface left alone, device updated" || ko "sta interface"
uci -q get wireless.i29tmp_radio0 >/dev/null || uci -q get wireless.i29tmp_radio1 >/dev/null && ko "temporary name left" || ok "no temporary name left"
cp /etc/config/wireless /tmp/w1
sh "$F/usr/libexec/i29-wifi-compat"
cmp -s /etc/config/wireless /tmp/w1 && ok "second run changes nothing" || ko "not idempotent"

echo "=== 2. i29-thermal"
SYS=/tmp/sys
mkdir -p "$SYS/sys/class/hwmon/hwmon0" "$SYS/sys/class/hwmon/hwmon1" "$SYS/sys/class/ieee80211/phy0" "$SYS/sys/class/ieee80211/phy1" /tmp/bin
echo wave600 > "$SYS/sys/class/hwmon/hwmon0/name"
echo wave600 > "$SYS/sys/class/hwmon/hwmon1/name"
cat > /tmp/bin/iw <<'EOF'
#!/bin/sh
echo "iw $*" >> /tmp/iw.log
[ "$1 $2 $3" = "phy phy1 info" ] && echo "			* 5180.0 MHz [36] (23.0 dBm)"
[ "$1 $2 $3" = "phy phy0 info" ] && echo "			* 2462.0 MHz [11] (20.0 dBm)"
exit 0
EOF
chmod 755 /tmp/bin/iw
uci set wireless.radio1.txpower=20 && uci commit wireless	# 5 GHz: user limit; 2.4 GHz: 14 from above
th() { PATH=/tmp/bin:$PATH I29_SYSROOT=$SYS sh "$F/usr/sbin/i29-thermal" --once; }
rm -f /tmp/i29-thermal.state /tmp/iw.log
echo 98000 > "$SYS/sys/class/hwmon/hwmon0/temp1_input"; echo 101000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"
[ "$(th)" = "101 normal" ] && [ ! -s /tmp/iw.log ] && ok "101 C: nothing done" || ko "101 C"
echo 110000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"
[ "$(th)" = "110 capped" ] && grep -q "phy phy0 set txpower limit 1000" /tmp/iw.log && grep -q "phy phy1 set txpower limit 1000" /tmp/iw.log && ok "110 C: both radios capped at 10 dBm" || ko "110 C"
: > /tmp/iw.log
echo 106000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"
[ "$(th)" = "106 capped" ] && [ "$(grep -c "set txpower limit 1000" /tmp/iw.log)" = 2 ] && ! grep -v " info$" /tmp/iw.log | grep -qv "limit 1000" && ok "106 C: stays capped (hysteresis), cap set again in case the Wi-Fi restarted" || ko "106 C"
echo 104000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"
[ "$(th)" = "104 normal" ] && grep -q "phy phy1 set txpower limit 2000" /tmp/iw.log && grep -q "phy phy0 set txpower limit 1400" /tmp/iw.log && ok "104 C: configured power back (20 and 14 dBm)" || ko "104 C"
mkdir -p "$SYS/sys/class/hwmon/hwmon2"; echo grx500 > "$SYS/sys/class/hwmon/hwmon2/name"
CF=$SYS/sys/devices/system/cpu/cpu0/cpufreq; mkdir -p "$CF"; echo 800000 > "$CF/scaling_max_freq"
: > /tmp/iw.log
echo 114000 > "$SYS/sys/class/hwmon/hwmon2/temp1_input"
[ "$(th)" = "104 normal" ] && [ ! -s /tmp/iw.log ] && ok "processor at 114 C: nothing done" || ko "processor at 114 C"
echo 115000 > "$SYS/sys/class/hwmon/hwmon2/temp1_input"
[ "$(th)" = "104 capped" ] && grep -q "phy phy0 set txpower limit 1000" /tmp/iw.log && [ "$(cat "$CF/scaling_max_freq")" = 150000 ] && ok "processor at 115 C: radios capped, CPU held at 150 MHz" || ko "processor at 115 C"
echo 111000 > "$SYS/sys/class/hwmon/hwmon2/temp1_input"
[ "$(th)" = "104 capped" ] && [ "$(cat "$CF/scaling_max_freq")" = 150000 ] && ok "processor at 111 C: stays capped, CPU still at 150 MHz" || ko "processor at 111 C"
echo 109000 > "$SYS/sys/class/hwmon/hwmon2/temp1_input"
[ "$(th)" = "104 normal" ] && [ "$(cat "$CF/scaling_max_freq")" = 800000 ] && ok "processor at 109 C: power back, CPU back to 800 MHz" || ko "processor at 109 C"
rm -rf "$SYS/sys/devices"
[ "$(th)" = "104 normal" ] && ok "no CPU frequency in the kernel: nothing written" || ko "no cpufreq"
rm -rf "$SYS/sys/class/hwmon/hwmon2"
rm -rf "$SYS/sys/class/hwmon/hwmon0" "$SYS/sys/class/hwmon/hwmon1"
[ "$(th)" = "- normal" ] && ok "no sensor: nothing done" || ko "no sensor"

echo "=== 3. i29-cpufreq"
CF=$SYS/sys/devices/system/cpu/cpu0/cpufreq
cfq() { I29_SYSROOT=$SYS I29_PROFILE=/tmp/cpu.profile sh "$F/etc/init.d/i29-cpufreq" apply; }
mkdir -p "$CF"; echo userspace > "$CF/scaling_governor"; echo 150000 > "$CF/scaling_min_freq"
rm -f /tmp/cpu.profile; cfq
[ "$(cat "$CF/scaling_governor")" = userspace ] && [ "$(cat "$CF/scaling_min_freq")" = 150000 ] && ok "no profile: the clock is left as U-Boot set it" || ko "no profile"
echo balanced > /tmp/cpu.profile; cfq
[ "$(cat "$CF/scaling_governor")" = conservative ] && [ "$(cat "$CF/scaling_min_freq")" = 600000 ] && ok "balanced: conservative, 600-800 MHz" || ko "balanced"
echo eco > /tmp/cpu.profile; cfq
[ "$(cat "$CF/scaling_governor")" = conservative ] && [ "$(cat "$CF/scaling_min_freq")" = 150000 ] && ok "eco: conservative, 150-800 MHz" || ko "eco"
echo performance > /tmp/cpu.profile; cfq
[ "$(cat "$CF/scaling_governor")" = performance ] && [ "$(cat "$CF/scaling_min_freq")" = 800000 ] && ok "performance: 800 MHz" || ko "performance"
echo turbo > /tmp/cpu.profile; echo userspace > "$CF/scaling_governor"; cfq
[ "$(cat "$CF/scaling_governor")" = userspace ] && ok "unknown profile: nothing written" || ko "unknown profile"
rm -rf "$SYS/sys/devices"; echo eco > /tmp/cpu.profile; cfq && ok "no CPU frequency in the kernel: nothing done, no error" || ko "no cpufreq"

[ "$fail" = 0 ] && echo "6.12 image files test PASSED" || { echo "6.12 image files test FAILED"; exit 1; }
