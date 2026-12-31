#!/bin/sh
# Files of the Linux 6.12 image (research/kernel-6.12/files/), in a throwaway OpenWrt 24.10 container
# (real uci and BusyBox ash):
#  1. i29-wifi-compat gives the stock section names to a Wi-Fi config written by OpenWrt, with the
#     two radios in the "wrong" order, and changes nothing on a second run.
#  2. i29-thermal leaves one transmit antenna per radio at 110 C (TX power only as a last resort), all again below 105 C;
#     holds the CPU at 150 MHz
#     with the processor at 115 C, back to 800 MHz below 110 C.
#  3. i29-cpufreq applies the CPU profile of /pro/, and does nothing without one.
#  6. platform/packet-steering.sh replaces OpenWrt's rules for the wired ports, only there, and obeys "off".
#  5. 94-i29-health runs the stock LED rules every minute.
#  4. hotplug 30-i29-addresses adds the addresses the Mac always finds (169.254.29.29, fe80::29, and 192.168.2.1 in the
#     RAM image) with ip, each time lan comes up, without a netifd interface.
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
# /pro/ adds networks and removes any of them (W31): the others keep their names, a new one without a name takes the next
for s in radio0_2 radio0_4; do uci set wireless.$s=wifi-iface; uci set wireless.$s.device=radio0; uci set wireless.$s.mode=ap; uci set wireless.$s.ssid="Net-$s"; done; uci commit wireless
uci delete wireless.radio0_1; uci commit wireless; cp /etc/config/wireless /tmp/w2
sh "$F/usr/libexec/i29-wifi-compat"
cmp -s /etc/config/wireless /tmp/w2 && ok "networks added and removed: each keeps its name" || ko "renamed: $(uci show wireless | grep ssid=)"
s=$(uci add wireless wifi-iface); uci set wireless.$s.device=radio0; uci set wireless.$s.mode=ap; uci set wireless.$s.ssid=By-hand; uci commit wireless
sh "$F/usr/libexec/i29-wifi-compat"
[ "$(uci -q get wireless.radio0_3.ssid) $(uci -q get wireless.radio0_4.ssid)" = "By-hand Net-radio0_4" ] && ok "one made by hand takes the next free name" || ko "by hand: $(uci show wireless | grep ssid=)"
cp /tmp/w1 /etc/config/wireless

echo "=== 2. i29-thermal"
SYS=/tmp/sys
mkdir -p "$SYS/sys/class/hwmon/hwmon0" "$SYS/sys/class/hwmon/hwmon1" "$SYS/sys/class/ieee80211/phy0" "$SYS/sys/class/ieee80211/phy1" /tmp/bin
echo wave600 > "$SYS/sys/class/hwmon/hwmon0/name"
echo wave600 > "$SYS/sys/class/hwmon/hwmon1/name"
# phy0 offers antennas (wave600_wifi with patch 0006); phy1 does not and has the interface wlan2 (MaxLinear's driver)
cat > /tmp/bin/iw <<'EOF'
#!/bin/sh
echo "iw $*" >> /tmp/iw.log
[ "$1 $2 $3" = "phy phy1 info" ] && echo "			* 5180.0 MHz [36] (23.0 dBm)"
[ "$1 $2 $3" = "phy phy0 info" ] && { echo "			* 2462.0 MHz [11] (20.0 dBm)"; [ -n "$IW_NO_ANT" ] || echo "	Available Antennas: TX 0x5 RX 0x5"; }
[ "$*" = dev ] && [ -z "$IW_NO_DEV" ] && printf 'phy#0\n\tInterface phy0-ap0\nphy#1\n\tInterface wlan2\n'
case "$*" in *"set antenna"*) [ -n "$IW_NO_ANT" ] && exit 1 ;; esac
exit 0
EOF
chmod 755 /tmp/bin/iw
uci set wireless.radio1.txpower=20 && uci commit wireless	# 5 GHz: user limit; 2.4 GHz: 14 from above
for o in -h --help -x "--once more"; do
	# shellcheck disable=SC2086
	I29_SYSROOT=/nowhere sh "$F/usr/sbin/i29-thermal" $o >/tmp/th.out 2>&1 & p=$!
	{ sleep 2; kill $p; } 2>/dev/null &
	wait $p; rc=$?
	case "$o:$rc" in -h:0|--help:0|-x:2|"--once more:2") grep -q usage /tmp/th.out ;; *) false ;; esac && ok "i29-thermal $o: says how to use it, starts no second guard" || ko "i29-thermal $o: $rc $(cat /tmp/th.out)"
done
th() { PATH=/tmp/bin:$PATH I29_SYSROOT=$SYS sh "$F/usr/sbin/i29-thermal" --once; }
V1="dev wlan2 vendor send 0xac9a96 0x3c 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x01 0x00 0x00 0x00 0x02"
V2="dev wlan2 vendor send 0xac9a96 0x3c 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x02 0x00 0x00 0x00 0x02"
capped_ant() { grep -q "phy phy0 set antenna 0x1 0x5" /tmp/iw.log && grep -qx "iw $V1" /tmp/iw.log && ! grep -q txpower /tmp/iw.log; }
rm -f /tmp/i29-thermal.state /tmp/i29-thermal.phy0 /tmp/i29-thermal.phy1 /tmp/iw.log
echo 98000 > "$SYS/sys/class/hwmon/hwmon0/temp1_input"; echo 101000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"
[ "$(th)" = "101 normal" ] && [ ! -s /tmp/iw.log ] && ok "101 C: nothing done" || ko "101 C"
echo 110000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"
[ "$(th)" = "110 capped" ] && capped_ant && ok "110 C: one transmit antenna per radio (phy0 through cfg80211, phy1 through the CoC vendor command), TX power untouched" || ko "110 C"
: > /tmp/iw.log
echo 106000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"
[ "$(th)" = "106 capped" ] && capped_ant && ok "106 C: stays capped (hysteresis), antennas set again in case the Wi-Fi restarted" || ko "106 C"
: > /tmp/iw.log
echo 104000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"
[ "$(th)" = "104 normal" ] && grep -q "phy phy0 set antenna all" /tmp/iw.log && grep -qx "iw $V2" /tmp/iw.log && ! grep -q txpower /tmp/iw.log && ok "104 C: all antennas again, TX power untouched" || ko "104 C"
: > /tmp/iw.log
echo 110000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"
[ "$(PATH=/tmp/bin:$PATH I29_SYSROOT=$SYS I29_THERMAL_METHOD=txpower sh "$F/usr/sbin/i29-thermal" --once)" = "110 capped" ] && grep -q "phy phy0 set txpower limit 1000" /tmp/iw.log && grep -q "phy phy1 set txpower limit 1000" /tmp/iw.log && ! grep -q antenna /tmp/iw.log && ok "I29_THERMAL_METHOD=txpower: both radios capped at 10 dBm" || ko "txpower method"
: > /tmp/iw.log
echo 104000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"
[ "$(th)" = "104 normal" ] && grep -q "phy phy1 set txpower limit 2000" /tmp/iw.log && grep -q "phy phy0 set txpower limit 1400" /tmp/iw.log && ! grep -q antenna /tmp/iw.log && ok "undone the way it was capped: configured power back (20 and 14 dBm)" || ko "txpower back"
: > /tmp/iw.log
echo 110000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"
[ "$(PATH=/tmp/bin:$PATH IW_NO_ANT=1 IW_NO_DEV=1 I29_SYSROOT=$SYS sh "$F/usr/sbin/i29-thermal" --once)" = "110 capped" ] && grep -q "phy phy0 set txpower limit 1000" /tmp/iw.log && ok "a driver with no antenna control: TX power capped instead, as a last resort" || ko "fallback"
echo 104000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"; PATH=/tmp/bin:$PATH IW_NO_ANT=1 IW_NO_DEV=1 I29_SYSROOT=$SYS sh "$F/usr/sbin/i29-thermal" --once >/dev/null
: > /tmp/iw.log
mkdir -p "$SYS/sys/class/hwmon/hwmon2"; echo grx500 > "$SYS/sys/class/hwmon/hwmon2/name"
CF=$SYS/sys/devices/system/cpu/cpu0/cpufreq; mkdir -p "$CF"; echo 800000 > "$CF/scaling_max_freq"
: > /tmp/iw.log
echo 114000 > "$SYS/sys/class/hwmon/hwmon2/temp1_input"
[ "$(th)" = "104 normal" ] && [ ! -s /tmp/iw.log ] && ok "processor at 114 C: nothing done" || ko "processor at 114 C"
echo 115000 > "$SYS/sys/class/hwmon/hwmon2/temp1_input"
[ "$(th)" = "104 capped" ] && capped_ant && [ "$(cat "$CF/scaling_max_freq")" = 150000 ] && ok "processor at 115 C: radios on one transmit antenna, CPU held at 150 MHz" || ko "processor at 115 C"
echo 111000 > "$SYS/sys/class/hwmon/hwmon2/temp1_input"
[ "$(th)" = "104 capped" ] && [ "$(cat "$CF/scaling_max_freq")" = 150000 ] && ok "processor at 111 C: stays capped, CPU still at 150 MHz" || ko "processor at 111 C"
echo 109000 > "$SYS/sys/class/hwmon/hwmon2/temp1_input"
[ "$(th)" = "104 normal" ] && [ "$(cat "$CF/scaling_max_freq")" = 800000 ] && ok "processor at 109 C: power back, CPU back to 800 MHz" || ko "processor at 109 C"
echo 110000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"; th >/dev/null
rm "$SYS/sys/class/hwmon/hwmon0/temp1_input" "$SYS/sys/class/hwmon/hwmon1/temp1_input"; : > /tmp/iw.log
[ "$(th)" = "- capped" ] && ! grep -q "antenna all" /tmp/iw.log && ok "hot radio, then no sensor (its firmware recovers): stays capped" || ko "released without a reading"
echo 98000 > "$SYS/sys/class/hwmon/hwmon0/temp1_input"; echo 104000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"
[ "$(th)" = "104 normal" ] && ok "sensor back, 104 C: power back" || ko "sensor back"
printf '#!/bin/sh\necho "$*" >> /tmp/logger.log\n' > /tmp/bin/logger; chmod 755 /tmp/bin/logger; : > /tmp/logger.log
rm -f "$SYS/sys/class/hwmon/hwmon2/temp1_input" /tmp/i29-thermal.state.nosoc
th >/dev/null; th >/dev/null
[ "$(grep -c 'no processor temperature' /tmp/logger.log)" = 1 ] && ok "processor sensor gives nothing: said once in the log" || ko "no processor temperature"
echo 100000 > "$SYS/sys/class/hwmon/hwmon2/temp1_input"; th >/dev/null
[ ! -e /tmp/i29-thermal.state.nosoc ] && ok "processor sensor back: the warning can come again" || ko "processor sensor back"
# The service itself, with a Wi-Fi driver that does not answer: iw does not come back
cp /tmp/bin/iw /tmp/iw.good; printf '#!/bin/sh\nexec sleep 60\n' > /tmp/bin/iw
: > /tmp/logger.log; echo 112000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"
PATH=/tmp/bin:$PATH I29_SYSROOT=$SYS I29_THERMAL_PERIOD=1 sh "$F/usr/sbin/i29-thermal" & guard=$!
sleep 3; echo 116000 > "$SYS/sys/class/hwmon/hwmon2/temp1_input"; sleep 3
[ "$(cat "$CF/scaling_max_freq")" = 150000 ] && ok "a Wi-Fi driver that does not answer: the processor is still held at 150 MHz" || ko "the guard waits for the Wi-Fi driver"
[ "$(grep -c 'only the processor is watched' /tmp/logger.log)" = 1 ] && ok "said once in the log" || ko "log: $(cat /tmp/logger.log)"
cp /tmp/iw.good /tmp/bin/iw; : > /tmp/iw.log; killall sleep; sleep 4
grep -q "answers again" /tmp/logger.log && capped_ant && ok "it answers again: the radios are watched again" || ko "the radios are forgotten: $(cat /tmp/logger.log)"
echo 104000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"; echo 100000 > "$SYS/sys/class/hwmon/hwmon2/temp1_input"; sleep 3
kill $guard; [ "$(cat /tmp/i29-thermal.state)" = normal ] && [ "$(cat "$CF/scaling_max_freq")" = 800000 ] && ok "and all is back to normal when it cools down" || ko "not back to normal"
# Too hot for one antenna to be enough: the Wi-Fi goes off, and comes back by itself
cat > /tmp/bin/wifi <<'EOF'
#!/bin/sh
echo "$*" >> /tmp/wifi.log
case "$1" in down) : > /tmp/wifi.off ;; up) rm -f /tmp/wifi.off ;; esac
EOF
sed -i 's|^\[ "$\*" = dev \]|[ ! -e /tmp/wifi.off ] \&\& &|' /tmp/bin/iw; chmod 755 /tmp/bin/wifi
grep -q 'wifi.off.*= dev' /tmp/bin/iw || ko "the test's iw was not changed"
r() { if [ -n "$1" ]; then echo "$1" > "$SYS/sys/class/hwmon/hwmon1/temp1_input"; else rm -f "$SYS/sys/class/hwmon/hwmon1/temp1_input"; fi; }
s() { echo "$1" > "$SYS/sys/class/hwmon/hwmon2/temp1_input"; }
wl() { cat /tmp/wifi.log 2>/dev/null | tr '\n' ' '; }
echo 60000 > "$SYS/sys/class/hwmon/hwmon0/temp1_input"; r 119000; s 119000; : > /tmp/logger.log; rm -f /tmp/wifi.log
th >/dev/null; [ "$(th)" = "119 capped" ] && [ -z "$(wl)" ] && ok "119 C: one antenna, the Wi-Fi stays on" || ko "119 C: $(wl)"
r 120000; [ "$(th)" = "120 capped" ] && [ -z "$(wl)" ] && ok "120 C once: nothing more (one reading may be wrong)" || ko "120 C once: $(wl)"
r 119000; th >/dev/null; r 120000; th >/dev/null; [ -z "$(wl)" ] && ok "119 C in between: the count starts again" || ko "count: $(wl)"
[ "$(th)" = "120 off" ] && [ "$(wl)" = "down " ] && grep -q "Wi-Fi switched off: too hot" /tmp/logger.log && ok "120 C twice in a row: Wi-Fi switched off, said in the log" || ko "120 C twice: $(wl)"
r 101000; s 100000; [ "$(th)" = "101 off" ] && [ "$(wl)" = "down " ] && ok "101 C: stays off" || ko "101 C: $(wl)"
rm -f /tmp/wifi.off; [ "$(th)" = "101 off" ] && [ "$(wl)" = "down down " ] && ok "started again by a setting while hot: switched off again" || ko "restarted: $(wl)"
r 99000; s 100000; [ "$(th)" = "99 off" ] && ok "radio cool, processor at 100 C: stays off" || ko "processor 100 C"
: > /tmp/iw.log; s 99000; [ "$(th)" = "99 normal" ] && [ "$(wl)" = "down down up " ] && grep -q "phy phy0 set antenna all" /tmp/iw.log && [ ! -e /tmp/i29-thermal.phy0 ] && ok "both below 100 C: Wi-Fi back, all antennas" || ko "back: $(wl)"
rm -f /tmp/wifi.log; r 90000; s 121000; th >/dev/null; [ "$(th)" = "90 off" ] && [ "$(wl)" = "down " ] && ok "processor at 121 C twice: Wi-Fi off too" || ko "processor 121 C: $(wl)"
r ''; rm -f "$SYS/sys/class/hwmon/hwmon0/temp1_input"; s 80000; I29_THERMAL_BLIND=3; export I29_THERMAL_BLIND
[ "$(th) $(th)" = "- off - off" ] && [ "$(wl)" = "down " ] && [ "$(th)" = "- normal" ] && [ "$(wl)" = "down up " ] && ok "no radio sensor while off: back after a wait, never off for good" || ko "blind: $(wl)"
unset I29_THERMAL_BLIND; rm -f /tmp/wifi.log; : > /tmp/wifi.off; r 125000; th >/dev/null; th >/dev/null
[ -z "$(wl)" ] && [ "$(cat /tmp/i29-thermal.state)" != off ] && r 80000 && th >/dev/null && [ -z "$(wl)" ] && ok "Wi-Fi already switched off by its owner: not switched on afterwards" || ko "owner: $(wl)"
# A reload under way (i29-wifi-reload holds its lock until the radios have settled): the Wi-Fi goes off after it
rm -f /tmp/wifi.off /tmp/wifi.log; : > /tmp/logger.log; mkdir -p /var/lock
( flock 9; : > /tmp/held; while [ -e /tmp/held ]; do sleep 1; done ) 9> /var/lock/i29-wifi-reload.lock & held=$!
while [ ! -e /tmp/held ]; do sleep 1; done
r 121000; th >/dev/null; th >/dev/null; [ "$(th)" = "121 capped" ] && [ -z "$(wl)" ] && [ "$(grep -c "it goes off afterwards" /tmp/logger.log)" = 1 ] && ok "121 C during a reload of the Wi-Fi: waits, says so once" || ko "during a reload: $(wl)"
rm /tmp/held; wait $held
[ "$(th)" = "121 off" ] && [ "$(wl)" = "down " ] && [ ! -e /tmp/i29-thermal.state.wait ] && ok "the reload is over: off" || ko "after the reload: $(wl)"
flock -n /var/lock/i29-wifi-reload.lock true && ok "and the next reload may start" || ko "the guard keeps the lock"
( flock 9; : > /tmp/held; while [ -e /tmp/held ]; do sleep 1; done ) 9> /var/lock/i29-wifi-reload.lock & held=$!
while [ ! -e /tmp/held ]; do sleep 1; done
rm -f /tmp/wifi.off /tmp/wifi.log; th >/dev/null; th >/dev/null; [ "$(th)" = "121 off" ] && [ -z "$(wl)" ] && ok "switched on again by a reload while hot: not stopped before it has ended" || ko "reload while hot: $(wl)"
[ "$(th)" = "121 off" ] && [ "$(wl)" = "down " ] && ok "a reload that never ends: off all the same, after three checks" || ko "endless reload: $(wl)"
rm /tmp/held; wait $held; r 80000; s 80000; th >/dev/null
rm -f /tmp/wifi.off; echo 98000 > "$SYS/sys/class/hwmon/hwmon0/temp1_input"; r 104000; s 100000; th >/dev/null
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

echo "=== 5. the health guard from cron: LED rules every minute, checks every 5 minutes (94-i29-health)"
mkdir -p /tmp/sysinfo; rm -f /etc/crontabs/root
sh "$F/etc/uci-defaults/94-i29-health"; sh "$F/etc/uci-defaults/94-i29-health"
[ "$(grep -c 'i29-health-guard.sh --led' /etc/crontabs/root)" = 1 ] && ok "cron runs the LED rules every minute, once" || ko "LED cron line"
[ "$(grep -c '^\*/5 \* \* \* \* /usr/sbin/i29-health-guard.sh ' /etc/crontabs/root)" = 1 ] && ok "and the health checks every 5 minutes, once" || ko "health cron line"

echo "=== 4. addresses the Mac always finds (hotplug 30-i29-addresses, N5), ip only, no netifd interface"
# A stand-in for ip that keeps the addresses of each device in a file and logs every add.
FIP=/tmp/fip; rm -rf "$FIP"; mkdir -p "$FIP/bin"
cat > "$FIP/bin/ip" <<'EOF2'
#!/bin/sh
fam=$1; shift
[ "$1" = addr ] || exit 1
case $2 in
show) [ -f "/tmp/fip/$4$fam" ] && while read -r a; do
	if [ "$fam" = -4 ]; then echo "    inet $a scope global $4"; else echo "    inet6 $a scope link"; fi
	done < "/tmp/fip/$4$fam"; exit 0 ;;
add) echo "$3" >> "/tmp/fip/$5$fam"; echo "add $fam $3 $5" >> /tmp/fip/log ;;
esac
EOF2
chmod 755 "$FIP/bin/ip"
hp() { env -i PATH="$FIP/bin:/usr/sbin:/usr/bin:/sbin:/bin" ACTION="$1" INTERFACE="$2" DEVICE="$3" \
	sh "$F/etc/hotplug.d/iface/30-i29-addresses"; }
adds() { grep -c '^add ' "$FIP/log" 2>/dev/null || echo 0; }
echo tenda,i29 > /tmp/sysinfo/board_name
hp ifup lan br-lan
grep -qx '169.254.29.29/16' "$FIP/br-lan-4" && grep -qx '192.168.2.1/24' "$FIP/br-lan-4" && grep -qx 'fe80::29/64' "$FIP/br-lan-6" \
	&& [ "$(adds)" = 3 ] && ok "RAM test image: 169.254.29.29, 192.168.2.1 and fe80::29 on br-lan" || ko "RAM image addresses: $(cat "$FIP/log")"
hp ifupdate lan br-lan; hp ifup lan br-lan
[ "$(adds)" = 3 ] && ok "lan changes or comes up again: nothing added twice" || ko "added twice: $(cat "$FIP/log")"
hp ifup wan eth1; hp ifdown lan br-lan; hp ifup lan ""
[ "$(adds)" = 3 ] && [ ! -f "$FIP/eth1-4" ] && ok "other interfaces, ifdown, no device: nothing done" || ko "acted outside lan ifup"
rm -f "$FIP"/br-lan-* "$FIP/log"; echo tenda,i29-guard > /tmp/sysinfo/board_name
hp ifup lan br-lan
grep -qx '169.254.29.29/16' "$FIP/br-lan-4" && grep -qx 'fe80::29/64' "$FIP/br-lan-6" && ! grep -q 192.168.2.1 "$FIP/br-lan-4" \
	&& ok "installed system (home network): only the addresses that never clash" || ko "guard addresses: $(cat "$FIP/log")"
[ -z "$(uci -q show network 2>/dev/null | grep -i i29ll)" ] && ok "no netifd interface declared (it broke plan B)" || ko "netifd interface"

echo "=== 6. packet steering of the wired ports"
P=$F/usr/libexec/platform/packet-steering.sh
grep -q '/usr/libexec/platform/packet-steering.sh "$packet_steering"' /etc/init.d/packet_steering && [ -x "$P" ] \
	&& ok "OpenWrt's packet_steering service runs this file when present" || ko "OpenWrt's service does not run it"
Q=/tmp/rps
for i in eth0 lan0 lan1 phy0-ap0; do mkdir -p "$Q/sys/class/net/$i/queues/rx-0"; done
# A stand-in for OpenWrt's program with the result it has on the i29: eth0 on CPU 0, lan0 and lan1 left alone
cat > /tmp/steering <<'EOF2'
#!/bin/sh
echo "$*" > /tmp/steering.args
for last; do :; done
e=1 w=4; [ "$last" != 0 ] || { e=0; w=0; }
echo $e > /tmp/rps/sys/class/net/eth0/queues/rx-0/rps_cpus
echo $w > /tmp/rps/sys/class/net/phy0-ap0/queues/rx-0/rps_cpus
EOF2
chmod 755 /tmp/steering
rps() {	# start from the kernel's default, or from what is there ("keep")
	[ "$2" = keep ] || for i in eth0 lan0 lan1 phy0-ap0; do echo 0 > "$Q/sys/class/net/$i/queues/rx-0/rps_cpus"; done
	I29_SYSROOT=$Q I29_STEERING=/tmp/steering "$P" "$1" || echo "exit $?"
	for i in eth0 lan0 lan1 phy0-ap0; do cat "$Q/sys/class/net/$i/queues/rx-0/rps_cpus"; done | tr '\n' ' '
}
touch /etc/config/network; uci -q get network.@globals[0] >/dev/null || uci add network globals >/dev/null
r=$(rps ""); [ "$r" = "2 c c 4 " ] && ok "default: eth0 on CPU 1, lan0 and lan1 on CPUs 2-3, the Wi-Fi as OpenWrt sets it" || ko "default: $r"
r=$(rps "" keep); [ "$r" = "2 c c 4 " ] && ok "run again (network or firewall change): the same" || ko "second run: $r"
r=$(rps 0); [ "$r" = "0 0 0 0 " ] && ok "packet_steering 0: everything off" || ko "off: $r"
uci set network.@globals[0].steering_flows=128; r=$(rps 1)
[ "$r" = "2 c c 4 " ] && [ "$(cat /tmp/steering.args)" = "-l 128 1" ] && ok "steering_flows still reaches OpenWrt's program" || ko "flows: $r $(cat /tmp/steering.args)"
r=$(rps 0); [ "$r" = "0 0 0 0 " ] && ok "and 0 still switches everything off" || ko "off with flows: $r"
uci revert network
rm -rf "$Q/sys/class/net/lan1"; I29_SYSROOT=$Q I29_STEERING=/tmp/steering "$P" "" 2>/tmp/steering.err && [ ! -s /tmp/steering.err ] \
	&& ok "a port missing: no error" || ko "missing port: $(cat /tmp/steering.err)"

echo "=== 7. apk feeds for OpenWrt 25.12 (98-i29-apk-feeds, T223/T227)"
AK=/tmp/apk98; rm -rf "$AK"; mkdir -p "$AK/etc/apk/repositories.d"
printf 'mips_interaptiv' > "$AK/etc/apk/arch"
cat > "$AK/etc/apk/repositories.d/distfeeds.list" <<'EOF2'
https://downloads.openwrt.org/releases/25.12.6/targets/lantiq/xrx500/packages/packages.adb
https://downloads.openwrt.org/releases/25.12.6/packages/mips_interaptiv/base/packages.adb
https://downloads.openwrt.org/releases/25.12.6/packages/mips_interaptiv/luci/packages.adb
https://downloads.openwrt.org/releases/25.12.6/packages/mips_interaptiv/packages/packages.adb
EOF2
I29_APK_ROOT="$AK" sh "$F/etc/uci-defaults/98-i29-apk-feeds" && I29_APK_ROOT="$AK" sh "$F/etc/uci-defaults/98-i29-apk-feeds"
[ "$(cat "$AK/etc/apk/arch")" = "$(printf 'mips_interaptiv
mips_mips32')" ] && ok "apk arch keeps mips_interaptiv and appends mips_mips32 once (no trailing newline input)" || ko "apk arch: $(cat "$AK/etc/apk/arch")"
[ "$(grep -c '^# https://downloads.openwrt.org/releases/25.12.6/targets/lantiq/xrx500/' "$AK/etc/apk/repositories.d/distfeeds.list")" = 1 ] 	&& [ "$(grep -c '/mips_mips32/' "$AK/etc/apk/repositories.d/distfeeds.list")" = 3 ] 	&& ! grep -q '/mips_interaptiv/' "$AK/etc/apk/repositories.d/distfeeds.list" 	&& ok "distfeeds rewritten once to mips_mips32 with xrx500 target commented out" || ko "distfeeds: $(cat "$AK/etc/apk/repositories.d/distfeeds.list")"
rm -rf "$AK"

[ "$fail" = 0 ] && echo "6.12 image files test PASSED" || { echo "6.12 image files test FAILED"; exit 1; }
