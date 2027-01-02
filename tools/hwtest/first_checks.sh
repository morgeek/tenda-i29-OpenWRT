#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Is this i29 well? For the minutes after an installation or a restart, and before each trial of docs/guides/I29_TRIALS.md.
# Reads only, about 15 s. Prints no address, no network name and no key: the answer can go into the hardware log.
#   ssh root@ROUTER 'sh -s' < tools/hwtest/first_checks.sh
# PASS and FAIL are judged here. A line without a mark is for a person to judge. The last line counts the failures.
# On an image that does not have a function yet, its line says so. ROOT prefixes /proc, /sys, /tmp... (tests).
R=${ROOT:-}
bad=0
ok() { echo "PASS  $*"; }
ko() { echo "FAIL  $*"; bad=$((bad + 1)); }
note() { echo "      $*"; }
val() { cat "$R$1" 2>/dev/null; }
is() { if [ "$2" = "$3" ]; then ok "$1: $2"; else ko "$1: ${2:-nothing}, expected $3"; fi; }

up=$(val /proc/uptime | cut -d. -f1)
NEXT=; [ ! -e "$R/usr/sbin/i29-net-watch" ] || NEXT=1

echo "== system"
note "$(val /proc/version | cut -d' ' -f1-3), $([ -n "$NEXT" ] && echo "image 14 or later" || echo "image 13 or older"), up $((up / 3600)) h $((up / 60 % 60)) min, $(date '+%F %H:%M %Z')"
s=$(i29-state status 2>&1)
case $s in
	"next boot: main system, 0 attempt(s) not confirmed") ok "boot guard: this start is confirmed" ;;
	*) if [ "$up" -lt 180 ]; then note "boot guard: $s. A start is confirmed after two minutes: ask again"; else ko "boot guard: $s"; fi ;;
esac
if grep -q ' /overlay ' "$R/proc/mounts"; then
	ok "/overlay: $(df -m "$R/overlay" 2>/dev/null | awk 'END { print $(NF - 2) }') MB free"
else
	ko "/overlay is not mounted: the settings are in RAM and go at the next restart"
fi
p=$(cd "$R/overlay/upper" 2>/dev/null && find bin lib sbin usr www \( -type f -o -type c \) ! -path 'lib/firmware/*' ! -path 'lib/apk/*' 2>/dev/null | head -n 5 | tr '\n' ' ')
if [ -z "$p" ]; then ok "no program in /overlay: the image as it was built"; else ko "files in /overlay in place of those of the image: $p"; fi
have=0 rom=0
for f in ap_ram_gen6b_wrx_600b_real_phy tx_sender_gen6b host_interface_gen6b host_interface_gen6b_dc_mode0 rx_handler_gen6b \
	ProgModel_gen6b_Common ProgModel_gen6b_Ant_Tx ProgModel_gen6b_Ant_Rx PSD; do
	[ ! -s "$R/lib/firmware/$f.bin" ] || have=$((have + 1))
	[ ! -s "$R/rom/lib/firmware/$f.bin" ] || rom=$((rom + 1))
done
is "Wi-Fi files of the i29" "$have" 9
if [ "$rom" = 9 ]; then ok "they are in the image: a factory reset keeps them"
else note "TAKE CARE: they are in /overlay only. A factory reset, or 5 s on the button, leaves the i29 without Wi-Fi"; fi
note "memory available: $(awk '/^MemAvailable/ { printf "%.1f MB", $2 / 1024 }' "$R/proc/meminfo")"
for h in "$R"/sys/class/hwmon/hwmon*; do
	t=$(cat "$h/temp1_input" 2>/dev/null) && [ -n "$t" ] && note "temperature, $(cat "$h/name"): $((t / 1000)) C"
done
note "heat guard: $(cat "$R/tmp/i29-thermal.state" 2>/dev/null || echo "nothing said yet")"

echo "== kernel log"
log=$(dmesg)
seen() { printf '%s\n' "$log" | grep -cE "$1"; }
is "crashes of the Wi-Fi firmware" "$(seen 'APP_FATAL')" 0
is "kernel warnings" "$(seen 'WARNING: ')" 0
is "kernel faults" "$(seen 'Oops|BUG: |Unable to handle|rcu.*(stall|self-detected)|hard LOCKUP|soft lockup|blocked for more than')" 0
if [ -n "$NEXT" ]; then
	is "a stuck processor restarts the i29" "$(val /proc/sys/kernel/softlockup_panic) $(val /proc/sys/kernel/hardlockup_panic)" "1 1"
	c=; for z in "$R"/sys/class/thermal/thermal_zone*; do grep -qs critical "$z/trip_point_0_type" && c=$(cat "$z/trip_point_0_temp"); done
	is "restart when too hot, in thousandths of a degree" "$c" 125000
else
	note "restart when a processor is stuck or too hot: not in this image"
fi

echo "== cables"
for i in lan0 lan1; do
	if [ "$(val /sys/class/net/$i/carrier)" != 1 ]; then note "$i: no cable"; continue; fi
	is "$i" "$(val /sys/class/net/$i/speed) $(val /sys/class/net/$i/duplex)" "1000 full"
	is "$i, damaged frames" "$(($(val /sys/class/net/$i/statistics/rx_errors) + $(val /sys/class/net/$i/statistics/tx_errors)))" 0
	n=$(val /sys/class/net/$i/carrier_down_count); [ "${n:-0}" -le 1 ] || note "$i: link lost $n times since the start"
	# "RX:" is the setting; what both ends agreed on is "RX negotiated:"
	[ -z "$NEXT" ] || is "$i obeys pause frames" "$(ethtool -a $i 2>/dev/null | awk '/^RX negotiated:/ { print $3 }')" off
done

echo "== Wi-Fi"
is "hostapd runs" "$(pidof hostapd >/dev/null && echo yes)" yes
rx() { val "/sys/class/net/$1/statistics/rx_packets"; }
a0=$(rx phy0-ap0) a1=$(rx phy1-ap0)
${SLEEP:-sleep} 10
for x in "phy0-ap0 2.4 $a0" "phy1-ap0 5 $a1"; do
	# shellcheck disable=SC2086
	set -- $x
	i=$(iw dev "$1" info 2>/dev/null | awk '/type AP/ { a = 1 } /channel/ { c = "channel " $2 " " $6 " MHz" } /txpower/ { p = ", " $2 " dBm" } END { if (a && c) print c p }')
	if [ -z "$i" ]; then ko "$2 GHz: not on the air"; continue; fi
	n=$(iw dev "$1" station dump 2>/dev/null | grep -c '^Station')
	ok "$2 GHz on the air: $i, $n clients"
	[ "$n" = 0 ] || [ $(($(rx "$1") - ${3:-0})) -gt 0 ] || ko "$2 GHz: $n clients and not one frame received in 10 s (D7, D11)"
done

echo "== packet path"
D=; for f in "$R"/sys/bus/platform/drivers/grx500-datapath/*/status; do [ ! -r "$f" ] || D=${f%/status}; done
if [ -z "$D" ]; then
	ko "the packet driver shows nothing"
else
	is "CPUs that receive (eth0 lan0 lan1)" "$(for i in eth0 lan0 lan1; do val /sys/class/net/$i/queues/rx-0/rps_cpus; done | tr '\n' ' ' | sed 's/ $//')" "2 c c"
	is "short_path" "$(sed -n 's/^level=\([0-9]*\).*/\1/p' "$D/short_path")" 0
	is "rx_spread" "$(sed -n 's/^cpus=//p' "$D/rx_spread")" 0
	[ ! -e "$D/shortcut" ] || is "shortcut" "$(sed -n 's/^mode=\([0-9]*\).*/\1/p' "$D/shortcut")" 0
	TUNE=; [ -x "$R/etc/init.d/i29-net-tune" ] && "$R/etc/init.d/i29-net-tune" enabled 2>/dev/null && TUNE=1
	want_ra=off want_sp=0
	if [ -n "$TUNE" ]; then
		want_ra=on want_sp=2
		if [ -r "$R/etc/i29pro_net_tune.conf" ]; then
			o=$(sed -n 's/^right_auto=//p' "$R/etc/i29pro_net_tune.conf" | tail -n 1)
			[ -z "$o" ] || [ "$o" != off ] || want_ra=off
			o=$(sed -n 's/^stats_period=//p' "$R/etc/i29pro_net_tune.conf" | tail -n 1)
			[ -z "$o" ] || want_sp=$o
		fi
	fi
	f=$(for f in "$R"/sys/bus/platform/drivers/grx500-dsa/*/right_auto; do sed -n 's/^state=\([a-z]*\).*/\1/p' "$f" 2>/dev/null; done)
	if [ "$want_ra" = on ]; then
		case $f in
			on|waiting|listening) ok "right_auto: $f (i29-net-tune)" ;;
			*) ko "right_auto: ${f:-nothing}, expected on/waiting/listening (i29-net-tune)" ;;
		esac
	else
		is "right_auto" "$f" off
	fi
fi
M=/sys/module/wave600_wifi/parameters
want_mc=0
[ -n "$TUNE" ] && want_mc=60
for x in dc_mcast_to_ucast=Y interferer_detect=Y dc_mcast_fair=N dc_mcast_copies=$want_mc stats_period=${want_sp:-0}; do
	if [ -e "$R$M/${x%=*}" ]; then is "${x%=*}" "$(val "$M/${x%=*}")" "${x#*=}"; else note "${x%=*}: not in this image"; fi
done
want_tf=0
if [ -r "$R/etc/modules.conf" ] && grep -qE '^options[[:space:]]+wave600_wifi[[:space:]].*tx_frames=2048' "$R/etc/modules.conf"; then
	want_tf=2048
fi
[ ! -e "$R$M/tx_frames" ] || is "tx_frames" "$(val "$M/tx_frames")" "$want_tf"
if [ -z "$NEXT" ]; then note "guard against a network stop: not in this image"
elif [ -s "$R/tmp/i29-net-watch.stuck" ]; then ko "$(val /tmp/i29-net-watch.stuck)"
elif [ -s "$R/etc/i29_net_stall.txt" ]; then ko "a network stop was kept in /etc/i29_net_stall.txt: copy it before anything else"
else ok "no network stop seen"; fi

echo "== services"
for s in i29prod i29-thermal uhttpd rpcd dropbear cron i29-mqttd; do
	if [ ! -e "$R/etc/init.d/$s" ]; then ko "$s: not in the image"
	elif ! "$R/etc/init.d/$s" enabled; then note "$s: switched off"
	elif [ "$s" = i29-thermal ] && [ -s "$R/tmp/i29-thermal.native" ]; then
		if "$R/etc/init.d/i29prod" running; then ok "i29-thermal runs (in i29prod)"
		else ko "i29-thermal native mode, but i29prod does not run"; fi
	elif "$R/etc/init.d/$s" running; then ok "$s runs"
	else ko "$s does not run"; fi
done
w() { uclient-fetch -q --no-check-certificate -O - "$1" 2>/dev/null | grep -ci '<title>'; }
if [ "$(w https://127.0.0.1/pro/)" -gt 0 ]; then ok "/pro/ answers over https"; else ko "/pro/ does not answer over https"; fi
is "health alert" "$(val /tmp/i29_health.alert || echo 0)" 0

echo "== $bad failure(s)"
[ "$bad" = 0 ]
