#!/bin/sh
# The Wi-Fi schedule of /pro/ on Linux 6.12: the plugin, i29-wifi-schedule and the script called when the time is known, with
# OpenWrt 25.12's own uci and shell. In a throwaway container (needs the network for apk):
#   docker run --rm -v "$PWD:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh /src/tests/integration/schedule612_it.sh
# "date +%H" is replaced, to choose the hour. The real crond, ntpd and Wi-Fi: tests/vm/schedule612_vm.py.
SRC=${I29_REPO_ROOT:-/src}
fail=0
ok() { echo "  ok   $*"; }
ko() { echo "  FAIL $*"; fail=1; }
mkdir -p /tmp/apk-cache
apk update >/dev/null 2>&1 || true
for try in 1 2 3 4; do
	if [ "$try" -eq 2 ]; then
		for r in /etc/apk/repositories /etc/apk/repositories.d/*.list; do
			[ -f "$r" ] && sed -i 's|https://downloads\.openwrt\.org|https://ftp.halifax.rwth-aachen.de/openwrt|g' "$r"
		done
		apk update >/dev/null 2>&1 || true
	fi
	apk add --cache-dir /tmp/apk-cache lua luci-lib-nixio luci-lib-jsonc >/dev/null 2>&1 && break
	[ "$try" -lt 4 ] && sleep $((try * 5))
done
command -v lua >/dev/null || { echo "FAIL: no lua (apk)"; exit 1; }
mkdir -p /var/lock /var/run /etc/crontabs /tmp/bin
cp "$SRC/research/kernel-6.12/files/usr/sbin/i29-wifi-schedule" /usr/sbin/ 2>/dev/null; chmod 755 /usr/sbin/i29-wifi-schedule
HOOK=$SRC/research/kernel-6.12/files/etc/hotplug.d/ntp/30-i29-wifi-schedule
PLUGIN=/tmp/i29pro; cp "$SRC/luci-app-i29-pro/usr/libexec/rpcd/i29pro" $PLUGIN
mkdir -p /usr/libexec/i29pro; cp "$SRC"/luci-app-i29-pro/usr/libexec/i29pro/*.lua /usr/libexec/i29pro/; chmod 644 /usr/libexec/i29pro/*.lua
echo owrt > /etc/i29pro_platform
printf '#!/bin/sh\n[ "$*" = +%%H ] && exec cat /tmp/hour\nexec /bin/date "$@"\n' > /tmp/bin/date
printf '#!/bin/sh\necho "wifi $*" >> /tmp/calls\n' > /sbin/wifi
printf '#!/bin/sh\necho "cron $*" >> /tmp/calls\n' > /etc/init.d/cron
chmod 755 /tmp/bin/date /sbin/wifi /etc/init.d/cron
cp /tmp/bin/date /usr/sbin/date	# the plugin sets its own PATH, /usr/sbin first
printf '#!/bin/sh\n[ "$1" != commit ] || [ ! -e /tmp/full ] || exit 1\nexec /sbin/uci "$@"\n' > /tmp/bin/uci; chmod 755 /tmp/bin/uci	# the storage is full
export PATH=/tmp/bin:$PATH
STATE=/etc/i29pro_wifi_sched.state

fresh() { # HOUR: four networks on, nothing left from before, an i29 that knows the time
	echo "$1" > /tmp/hour; rm -f $STATE /etc/config/wireless; : > /tmp/i29_time_known; : > /tmp/calls; up 90000
	echo '*/5 * * * * /usr/sbin/i29-health-guard.sh >/dev/null 2>&1' > /etc/crontabs/root
	touch /etc/config/wireless
	for s in radio0_0 radio1_0 radio0_1 radio1_1; do uci set wireless.$s=wifi-iface; uci set wireless.$s.disabled=0; done; uci commit wireless
}
save() { echo "{\"enabled\":$1,\"target\":\"$2\",\"off_hour\":$3,\"on_hour\":$4}" | lua $PLUGIN call setWifiSchedule; }
cron() { sed -n "/BEGIN i29-wifi-sched/,/END i29-wifi-sched/s/^0 $1 \* \* \* //p" /etc/crontabs/root > /tmp/job; sh /tmp/job; } # what crond runs at that hour
up() { echo "$1.42 100.00" > /tmp/up; }
ntp() { ACTION=$1 stratum=$2 UPTIME=/tmp/up sh "$HOOK"; }
reboot() { rm -f /tmp/i29_time_known; up 20; }
nets() { for s in radio0_0 radio1_0 radio0_1 radio1_1; do [ "$(uci -q get wireless.$s.disabled)" = 1 ] && printf 0 || printf 1; done; }	# main 2.4, main 5, guest 2.4, guest 5
is() { [ "$(nets)" = "$1" ] && ok "$2" || ko "$2: $(nets), $1 expected"; }
quiet() { : > /tmp/calls; "$@"; [ ! -s /tmp/calls ]; }

echo "=== an ordinary night"
fresh 12
r=$(save true guest 23 7); case $r in *'"off_hour":23'*) ok "saved, and read back" ;; *) ko "answer: $r" ;; esac
case $r in *'"on_hour":7'*) ok "both hours" ;; *) ko "answer: $r" ;; esac
is 1111 "saving switches nothing off"
[ "$(grep -c health-guard /etc/crontabs/root)" = 1 ] && ok "the other lines of cron are kept" || ko "cron: $(cat /etc/crontabs/root)"
echo 23 > /tmp/hour; cron 23; is 1100 "23:00: guests off"
echo 07 > /tmp/hour; cron 7; is 1111 "07:00: guests on"; [ ! -e $STATE ] && ok "nothing left behind" || ko "list left"
save true all 0 6 | grep -q '"target":"all"' && ok "target 'all' read back" || ko "target"
echo 00 > /tmp/hour; cron 0; is 0000 "everything off at 0:00"; echo 06 > /tmp/hour; cron 6; is 1111 "everything on at 6:00"

echo "=== a power cut during the night"
fresh 23; save true all 23 7 >/dev/null; cron 23; is 0000 "off for the night"
reboot; echo 23 > /tmp/hour; ntp periodic 16; is 0000 "started again, time not known: nothing changes"
echo 09 > /tmp/hour; ntp step 16; is 1111 "the network gives the time, 09:00: the Wi-Fi is back"
fresh 23; save true all 23 7 >/dev/null; cron 23; reboot; echo 04 > /tmp/hour; ntp step 16
is 0000 "back at 04:00: still off"; echo 07 > /tmp/hour; cron 7; is 1111 "and on at 07:00"
fresh 12; save true all 23 7 >/dev/null; reboot; echo 02 > /tmp/hour; ntp stratum 3; is 0000 "cut from 22:00 to 02:00, the hour 'off' missed: off"
echo 08 > /tmp/hour; ntp periodic 3; is 1111 "the hour 'on' missed by crond without a restart: caught up"

echo "=== a power cut, and no server gives the time"
fresh 23; save true all 23 7 >/dev/null; cron 23; reboot; up 90; ntp periodic 16; is 0000 "a minute and a half after the start: it waits"
up 660; ntp stratum 16; ntp unsync 16; is 0000 "only the call that comes every 11 minutes counts"
ntp periodic 16; is 1111 "11 minutes after the start: the Wi-Fi is on, with an hour that is false"; [ ! -e $STATE ] && ok "the list is empty" || ko "list left"
quiet ntp periodic 16 && ok "and it is not restarted every 11 minutes" || ko "calls: $(cat /tmp/calls)"
cron 23; is 1111 "the false clock says 23:00: nothing goes off"
echo 02 > /tmp/hour; ntp step 3; is 0000 "the time comes in the end, 02:00: off for the rest of the night"; echo 07 > /tmp/hour; cron 7; is 1111 "and on in the morning"
fresh 23; save true all 23 7 >/dev/null; uci set wireless.radio1_1.disabled=1; uci commit wireless; cron 23; reboot; up 700; ntp periodic 16
is 1110 "a guest network switched off by hand stays off"
fresh 23; save true all 23 7 >/dev/null; cron 23; up 90000; ntp periodic 16; is 0000 "Internet lost during the night, without a restart: the hour is still right, off"

echo "=== what the owner does by hand"
fresh 12; save true guest 23 7 >/dev/null
uci set wireless.radio1_1.disabled=1; uci commit wireless
echo 23 > /tmp/hour; cron 23; echo 07 > /tmp/hour; cron 7; is 1110 "a guest network switched off by hand is not switched on in the morning"
fresh 23; save true guest 23 7 >/dev/null; is 1111 "schedule saved during its night: nothing goes off at once"
cron 23; uci set wireless.radio0_1.disabled=0; uci set wireless.radio1_1.disabled=0; uci commit wireless
echo 01 > /tmp/hour; ntp periodic 3; ntp step 3; is 1111 "guests switched on again by hand during the night: they stay on"
fresh 23; save true all 23 7 >/dev/null; cron 23; echo 01 > /tmp/hour; save false all 23 7 >/dev/null; is 1111 "schedule removed during the night: the Wi-Fi comes back"
fresh 23; save true all 23 7 >/dev/null; cron 23; save true guest 23 7 >/dev/null; is 1100 "changed from 'all' to 'guest' during the night: the main networks come back"
echo 07 > /tmp/hour; cron 7; is 1111 "and the guests in the morning"
fresh 23; save true all 23 7 >/dev/null; cron 23; save true all 2 7 >/dev/null; is 1111 "moved to 02:00 while it is 23:00: the Wi-Fi comes back"
fresh 5; save true all 5 5 >/dev/null; cron 5; ntp step 3; is 1111 "the same hour twice: never off"

echo "=== the storage is full at one of the two hours"
fresh 12; save true guest 23 7 >/dev/null; : > /tmp/full; echo 23 > /tmp/hour; cron 23; rm /tmp/full
is 1111 "23:00: nothing can be saved, the guests stay on"; [ -z "$(uci changes wireless)" ] && ok "nothing half done" || ko "left: $(uci changes wireless)"
fresh 23; save true guest 23 7 >/dev/null; cron 23; is 1100 "off for the night"
: > /tmp/full; echo 07 > /tmp/hour; cron 7; rm /tmp/full; is 1100 "07:00: nothing can be saved, still off"
[ -z "$(uci changes wireless)" ] && ok "nothing half done" || ko "left: $(uci changes wireless)"
echo 08 > /tmp/hour; ntp periodic 3; is 1111 "room again: the guests are back"; [ ! -e $STATE ] && ok "the list is empty" || ko "list left"

echo "=== at 07:00, a change of the Wi-Fi waits for its confirmation on /pro/"
fresh 23; save true guest 23 7 >/dev/null; cron 23; mkdir -p /etc/i29_rollback/cfg; cp /etc/config/wireless /etc/i29_rollback/cfg/; echo 1 > /etc/i29_rollback/armed
echo 07 > /tmp/hour; cron 7; is 1111 "the guests are on"
cp /etc/i29_rollback/cfg/wireless /etc/config/wireless; rm -r /etc/i29_rollback; is 1100 "nobody confirms: the former settings, guests off"
ntp periodic 3; is 1111 "a few minutes later they are on again"; [ ! -e $STATE ] && ok "the list is empty" || ko "list left"

echo "=== networks that the owner added (W31)"
fresh 12; for s in radio0_2 radio1_3; do uci set wireless.$s=wifi-iface; uci set wireless.$s.disabled=0; done; uci commit wireless
more() { printf '%s%s' "$(uci -q get wireless.radio0_2.disabled)" "$(uci -q get wireless.radio1_3.disabled)"; }
save true guest 23 7 >/dev/null; echo 23 > /tmp/hour; cron 23; is 1100 "23:00: guests off"; [ "$(more)" = 11 ] && ok "the added ones too" || ko "still on: $(more)"
echo 07 > /tmp/hour; cron 7; is 1111 "07:00: on again"; [ "$(more)" = 00 ] && ok "the added ones too" || ko "still off: $(more)"
save true all 23 7 >/dev/null; echo 23 > /tmp/hour; cron 23; is 0000 "target 'all'"; [ "$(more)" = 11 ] && ok "all" || ko "still on: $(more)"

echo "=== hours of its own for a network (F6)"
on() { [ "$(uci -q get wireless.$1.disabled)" = 1 ] && printf 0 || printf 1; }
at() { echo "$1" > /tmp/hour; cron "${1#0}"; } # every line of that hour, as crond
toys() { # the guests from 23:00 to 07:00, the toys (radio0_2) from 20:00 to 09:00
	fresh 12; uci set wireless.radio0_2=wifi-iface; uci set wireless.radio0_2.disabled=0; uci commit wireless
	save true guest 23 7 >/dev/null; r=$(save true radio0_2 20 9)
}
toys; case $r in *'"radio0_2":{'*) ok "saved, and read back" ;; *) ko "answer: $r" ;; esac
case $r in *'"off_hour":23'*'"off_hour":20'*|*'"off_hour":20'*'"off_hour":23'*) ok "the two rules side by side" ;; *) ko "answer: $r" ;; esac
at 20; is 1111 "20:00: the guests stay"; [ "$(on radio0_2)" = 0 ] && ok "the toys are off" || ko "the toys are on"
at 23; is 1100 "23:00: the guests too"; at 07; is 1111 "07:00: the guests are back"; [ "$(on radio0_2)" = 0 ] && ok "the toys still sleep" || ko "the toys are on at 7:00"
at 09; [ "$(on radio0_2)" = 1 ] && [ ! -e $STATE ] && ok "09:00: the toys are back, nothing left behind" || ko "09:00: $(on radio0_2) $(cat $STATE 2>/dev/null)"
toys; at 20; uci set wireless.radio0_2.disabled=0; uci commit wireless; echo 21 > /tmp/hour; ntp step 3
[ "$(on radio0_2)" = 1 ] && ok "switched on again by hand: it stays on" || ko "off again"; at 23; is 1100 "and the guests go off at their hour all the same"
toys; reboot; echo 02 > /tmp/hour; ntp stratum 3; is 1100 "a cut over both hours, back at 02:00: the guests are off"; [ "$(on radio0_2)" = 0 ] && ok "the toys too" || ko "the toys are on"
echo 08 > /tmp/hour; ntp periodic 3; is 1111 "08:00: the guests caught up"; [ "$(on radio0_2)" = 0 ] && ok "not the toys" || ko "the toys are on at 8:00"
quiet ntp periodic 3 && ok "and the Wi-Fi is not restarted again" || ko "calls: $(cat /tmp/calls)"
toys; echo 23 > /tmp/hour; at 20; at 23; save false radio0_2 20 9 >/dev/null; is 1100 "its own hours taken away at 23:00"; [ "$(on radio0_2)" = 0 ] && ok "it follows the guests now, whose night it is" || ko "on"
at 07; is 1111 "07:00"; [ "$(on radio0_2)" = 1 ] && ok "back with the guests" || ko "still off"
toys; at 20; save false radio0_2 20 9 >/dev/null; [ "$(on radio0_2)" = 1 ] && ok "taken away at 20:00, before the night of the guests: it comes back" || ko "still off"
toys; at 20; save false guest 23 7 >/dev/null; [ "$(on radio0_2)" = 0 ] && grep -q "off radio0_2$" /etc/crontabs/root && ! grep -q "off guest" /etc/crontabs/root && ok "the rule of the guests removed: the toys keep theirs" || ko "crontab: $(cat /etc/crontabs/root)"
toys; save true radio0_2 1 5 >/dev/null; at 23; is 1100 "a network whose night is shorter: 23:00, the guests"; [ "$(on radio0_2)" = 1 ] && ok "not this one" || ko "off at 23:00"
at 01; [ "$(on radio0_2)" = 0 ] && ok "01:00: this one" || ko "on at 1:00"; at 05; is 1100 "05:00: the guests still sleep"; [ "$(on radio0_2)" = 1 ] && ok "this one is back" || ko "off at 5:00"
save true radio0_5 20 9 | grep -q '"ok":false' && ok "a network that does not exist is refused" || ko "accepted"
toys; uci delete wireless.radio0_2; uci commit wireless; quiet at 20 && ok "the network is gone: nothing is made up" || ko "calls: $(cat /tmp/calls)"

echo "=== nothing to do, nothing done"
fresh 12; save true guest 23 7 >/dev/null
quiet ntp step 3 && quiet ntp periodic 3 && quiet ntp unsync 16 && ok "in the day: the Wi-Fi is not restarted" || ko "calls: $(cat /tmp/calls)"
fresh 3; quiet ntp step 3 && is 1111 "no schedule: nothing" || ko "no schedule: $(cat /tmp/calls)"
/usr/sbin/i29-wifi-schedule off everything 2>/dev/null; [ $? = 2 ] && ok "a wrong word is refused" || ko "wrong word"
uci -q delete wireless.radio0_1; uci -q delete wireless.radio1_1; uci commit wireless; save true guest 23 7 >/dev/null; echo 23 > /tmp/hour; cron 23
uci -q get wireless.radio0_1 >/dev/null && ko "a network was made up" || ok "no guest network: none is made up"

echo "=== lines written by the images before this one"
old() { # HOUR TARGET-SLOTS...
	fresh "$1"; shift; a=''; b=''
	for s; do a="${a}uci -q set wireless.$s.disabled=1; "; b="${b}uci -q set wireless.$s.disabled=0; "; done
	printf '%s\n' "# BEGIN i29-wifi-sched" "0 23 * * * sh -c '${a}uci commit wireless; /sbin/wifi reload'" "0 7 * * * sh -c '${b}uci commit wireless; /sbin/wifi reload'" "# END i29-wifi-sched" >> /etc/crontabs/root
}
old 12 radio0_1 radio1_1; ntp step 3
grep -q "^0 23 \* \* \* /usr/sbin/i29-wifi-schedule off guest$" /etc/crontabs/root && grep -q "^0 7 \* \* \* /usr/sbin/i29-wifi-schedule on guest$" /etc/crontabs/root \
	&& [ "$(grep -c . /etc/crontabs/root)" = 5 ] && grep -q "cron restart" /tmp/calls && ok "rewritten, the other lines kept, crond told" || ko "crontab: $(cat /etc/crontabs/root)"
is 1111 "nothing switched off by day"
old 1 radio0_0 radio1_0 radio0_1 radio1_1; cron 23; is 0000 "old line: all off"; ntp step 3; is 0000 "upgraded during the night: still off"
echo 07 > /tmp/hour; cron 7; is 1111 "and on in the morning"

echo; [ $fail = 0 ] && echo "Wi-Fi schedule: PASSED" || echo "Wi-Fi schedule: FAILED"
exit $fail
