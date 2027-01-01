#!/bin/sh
# i29prod on a real OpenWrt 25.12 user space (throwaway container, network for apk and two headers archives):
#   docker run --rm --cap-add NET_ADMIN -v "$PWD:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh /src/tests/integration/i29prod612_it.sh
# Built there against the same libubox and libubus, started as the service does, and asked over the real ubus, next to the
# rpcd plugin: /pro/ uses either, so both must name things the same way. The sockets and the access points are veth pairs;
# only "iw" is fake (tests/fixtures/port612), and netifd's Wi-Fi status comes from a small rpcd script.
fail=0
ok() { echo "  ok   $*"; }
ko() { echo "  FAIL $*"; fail=1; }
SRC=${I29_REPO_ROOT:-/src}
FIX=$SRC/tests/fixtures/port612/owrt/cmd

echo "=== build in OpenWrt 25.12"
mkdir -p /var/lock /var/run/ubus /tmp/log /h
mkdir -p /tmp/apk-cache
apk update >/dev/null 2>&1
for try in 1 2 3 4; do
	if [ "$try" -eq 2 ]; then
		for r in /etc/apk/repositories /etc/apk/repositories.d/*.list; do
			[ -f "$r" ] && sed -i 's|https://downloads\.openwrt\.org|https://ftp.halifax.rwth-aachen.de/openwrt|g' "$r"
		done
		apk update >/dev/null 2>&1 || true
	fi
	if apk add --cache-dir /tmp/apk-cache gcc ip-full bash curl tar ca-bundle lua luci-lib-jsonc luci-lib-nixio >/tmp/apk.log 2>&1; then
		break
	fi
	echo "=== apk attempt $try failed:"
	grep -i "error" /tmp/apk.log | tail -5
	[ "$try" -lt 4 ] && sleep $((try * 5)) || { ko "apk: $(grep -i 'error' /tmp/apk.log | tail -5)"; exit 1; }
done
# Headers of the very versions installed: the commit is in the package version (2026.02.13~1aa36ee7)
for p in libubox:ubox ubus:ubus; do
	n=${p%:*}
	c=$(apk list -I 2>/dev/null | sed -n "s/^lib${p#*:}[0-9]*-[0-9.]*~\([0-9a-f]*\)-.*/\1/p" | head -1)
	mkdir -p "/h/$n"
	curl -sfL "https://github.com/openwrt/$n/archive/$c.tar.gz" | tar xz -C "/h/$n" --strip-components=1 || { ko "headers of $n $c"; exit 1; }
done
# OpenWrt strips its libraries so far that ld refuses them: the same versions are compiled in, from source.
gcc -std=gnu99 -Os -Wall -Wextra -Werror -Wno-unused-result -I/h -I/h/ubus -c -o /tmp/i29prod.o "$SRC/src/i29prod/i29prod.c" 2>/tmp/cc.log &&
	gcc -std=gnu99 -Os -w -D_GNU_SOURCE -DUBUS_MAX_MSGLEN=1048576 -DUBUS_UNIX_SOCKET='"/var/run/ubus/ubus.sock"' -I/h -I/h/ubus -o /usr/sbin/i29prod /tmp/i29prod.o /h/ubus/libubus*.c \
	/h/libubox/blob.c /h/libubox/blobmsg.c /h/libubox/uloop.c /h/libubox/usock.c /h/libubox/utils.c /h/libubox/avl.c /h/libubox/avl-cmp.c 2>>/tmp/cc.log &&
	ok "i29prod built against the libubox and libubus of 25.12" || { ko "build"; head -20 /tmp/cc.log; exit 1; }

echo "=== the machine"
for i in lan0 lan1 phy0-ap0 phy0-ap1 phy1-ap0; do ip link add "$i" type veth peer name "x$(echo "$i" | tr -d -)" || ko "veth $i"; ip link set "$i" up; done
for i in xlan0 xphy0ap0 xphy0ap1 xphy1ap0; do ip link set $i up; done	# xlan1 stays down: no cable on LAN1
ip link add br-lan type bridge 2>/dev/null; ip link set br-lan up 2>/dev/null
sed 's/^#!.*/#!\/usr\/bin\/env bash/' "$SRC/tests/integration/port612_fake.sh" > /usr/sbin/iw; chmod 755 /usr/sbin/iw
export I29_FAKE_DIR=$FIX I29_FAKE_LOG=/tmp/iw.log
mkdir -p /usr/libexec/rpcd /usr/libexec/i29pro /usr/share/rpcd/acl.d
cat > /usr/libexec/rpcd/network.wireless <<EOF
#!/bin/sh
case "\$1" in list) echo '{"status":{}}' ;; call) cat "$FIX/ubus_call_network.wireless_status" ;; esac
EOF
cp "$SRC/luci-app-i29-pro/usr/libexec/rpcd/i29pro" /usr/libexec/rpcd/
cp "$SRC"/luci-app-i29-pro/usr/libexec/i29pro/*.lua /usr/libexec/i29pro/
chmod 644 /usr/libexec/i29pro/*.lua
chmod 755 /usr/libexec/rpcd/*
ubusd & sleep 1; rpcd & sleep 1
/usr/sbin/i29prod > /tmp/i29prod.log 2>&1 & sleep 8
ubus list | grep -qx i29prod && ok "registered on the real bus" || { ko "not on the bus: $(cat /tmp/i29prod.log)"; exit 1; }

echo "=== what it answers"
ubus call i29prod getFast > /tmp/d.json; ubus call i29pro getFastStatus > /tmp/p.json; ubus call i29prod getStats > /tmp/s.json
j() { jsonfilter -i "$1" -e "$2" 2>/dev/null | tr '\n' ' ' | sed 's/ $//'; }
is() { [ "$(j "$2" "$3")" = "$4" ] && ok "$1: $4" || ko "$1: got '$(j "$2" "$3")', expected '$4'"; }
is "platform" /tmp/s.json '@.platform' owrt
is "sockets" /tmp/d.json '@.ports[*].name' "lan0 lan1"
is "cable only in LAN0" /tmp/d.json '@.ports[*].up' "true false"
is "5 GHz SSID under its stock name" /tmp/d.json '@.radios[@.freq=5180].ifname' wlan2.1
is "5 GHz client" /tmp/d.json '@.stations[@.mac="02:00:00:00:00:11"].ifname' wlan2.1
is "counters under the stock keys" /tmp/d.json '@.netdev["eth1"].hw_rmon' ""
[ -n "$(j /tmp/d.json '@.netdev["eth1"].rx_bytes')" ] && [ -n "$(j /tmp/d.json '@.netdev["wlan2.1"].tx_bytes')" ] && ok "eth1 and wlan2.1 counted" || ko "netdev: $(j /tmp/d.json '@.netdev')"
is "no radio temperature made up" /tmp/d.json '@.thermal.rf5_temp_c' ""

echo "=== the story of a device (F3)"
ubus call i29prod getStory '{"mac":"02:00:00:00:00:11"}' > /tmp/h.json
is "its device is known" /tmp/h.json '@.known' true; is "there since the start: no arrival" /tmp/h.json '@.events[*].what' ""
[ "$(j /tmp/h.json '@.days[0].day')" = "$(date +%Y%m%d)" ] && [ "$(j /tmp/h.json '@.days[0].sec')" -gt 0 ] && [ "$(j /tmp/h.json '@.days[0].signal_min')" -lt 0 ] && ok "its day: $(j /tmp/h.json '@.days[0]')" || ko "its day: $(cat /tmp/h.json)"
ubus call i29prod getStory '{"mac":"02:00:00:00:00:77"}' > /tmp/h.json; is "a stranger" /tmp/h.json '@.known' false
is "no link lost" /tmp/d.json '@.drops[*].mac' ""

echo "=== same answer as the plugin"
for q in '@.ports[*].name' '@.ports[*].up' '@.ports[*].role' '@.ppa.backend' '@.health.alerts[*]' '@.health.checks.settings_kept' '@.health.checks.steerd' '@.health.checks.thermal_guard'; do
	[ "$(j /tmp/d.json "$q")" = "$(j /tmp/p.json "$q")" ] && ok "$q: $(j /tmp/d.json "$q")" || ko "$q: i29prod '$(j /tmp/d.json "$q")', plugin '$(j /tmp/p.json "$q")'"
done
for q in '@.radios[*].ifname' '@.stations[*].mac' '@.stations[*].ifname'; do
	[ "$(j /tmp/d.json "$q" | tr ' ' '\n' | sort | tr '\n' ' ')" = "$(j /tmp/p.json "$q" | tr ' ' '\n' | sort | tr '\n' ' ')" ] && ok "$q: $(j /tmp/d.json "$q")" || ko "$q: i29prod '$(j /tmp/d.json "$q")', plugin '$(j /tmp/p.json "$q")'"
done

# The same checks, not one more: the plugin lost those of Tenda's system (PPA, ucloud) and i29prod went on giving them
names() { j "$1" '@.health.checks' | grep -o '"[a-z_]*"' | sort | tr '\n' ' '; }
[ -n "$(names /tmp/d.json)" ] && [ "$(names /tmp/d.json)" = "$(names /tmp/p.json)" ] && ok "health checks: $(names /tmp/d.json)" || ko "health checks: i29prod '$(names /tmp/d.json)', plugin '$(names /tmp/p.json)'"

echo "=== a cable pulled out and put back"
ip link set xlan0 down; sleep 4; ip link set xlan0 up; sleep 4
ubus call i29prod getFast > /tmp/d.json
is "one drop on LAN0" /tmp/d.json '@.ports[*].flaps' "1 0"
is "events" /tmp/d.json '@.live_events[*].kind' "link_up link_down"
grep -vE '^(iw) ' /tmp/iw.log | head -3 | grep . && ko "unexpected command" || ok "only iw was run among the fakes"
kill -0 "$(pidof i29prod)" 2>/dev/null && ok "still running" || ko "died: $(cat /tmp/i29prod.log)"

echo "=== a Wi-Fi network off the air: the health guard sees it, i29prod tells it"
cp "$SRC/tools/i29-health-guard.sh" /usr/sbin/; echo owrt > /etc/i29pro_platform
mkdir -p /tmp/fake; printf '#!/bin/sh\nsleep 600\n' > /tmp/fake/hostapd; chmod 755 /tmp/fake/hostapd; /tmp/fake/hostapd &
for i in phy0-ap0 phy0-ap1 phy1-ap0; do
	printf '#!/bin/sh\ncase "$1" in list) echo "{\\"get_status\\":{}}" ;; call) echo "{\\"driver\\":\\"nl80211\\",\\"status\\":\\"ENABLED\\"}" ;; esac\n' > /usr/libexec/rpcd/hostapd.$i
done
chmod 755 /usr/libexec/rpcd/hostapd.*; killall rpcd; sleep 1; rpcd & sleep 2
guard() { sh /usr/sbin/i29-health-guard.sh >/dev/null 2>&1; }
guard; guard; [ ! -e /tmp/i29_wifi.alert ] && ok "every network on the air: no alert" || ko "alert: $(cat /tmp/i29_wifi.alert)"
ip link set xphy0ap1 down; guard; [ ! -e /tmp/i29_wifi.alert ] && ok "one run is not enough" || ko "too early: $(cat /tmp/i29_wifi.alert)"
guard; [ "$(cat /tmp/i29_wifi.alert 2>/dev/null)" = "Wi-Fi: 2.4 GHz without phy0-ap1" ] && ok "$(cat /tmp/i29_wifi.alert)" || ko "alert: '$(cat /tmp/i29_wifi.alert 2>/dev/null)'"
sleep 12; ubus call i29prod getFast | grep -q "2.4 GHz without phy0-ap1" && ok "among the health alerts of i29prod" || ko "health: $(ubus call i29prod getFast | jsonfilter -e '@.health')"
ip link set xphy0ap1 up; sleep 1; guard; [ ! -e /tmp/i29_wifi.alert ] && ok "gone when the network is back" || ko "alert stays: $(cat /tmp/i29_wifi.alert)"

echo "=== the rescue system in the flash, read by the health guard with the programs of BusyBox (T260)"
export I29_PROC_MTD=/tmp/mtd I29_DEV=/tmp/flash; mkdir -p /tmp/flash
printf 'dev:    size   erasesize  name\nmtd5: 00010000 00010000 "rescue"\n' > /tmp/mtd
rescue() {	# $1 = its content; the checksums are those of the first one
	{ printf '\047\005\031V\063\024\301^\000\000\000\000\000\000\000\036\200\000 \000\200\000 \000\311\033G\333\005\005\002\003test'; head -c 28 /dev/zero; printf "$1"; head -c 65536 /dev/zero | tr '\0' '\377'; } | head -c 65536 > /tmp/flash/mtd5
	rm -f /tmp/i29_rescue.state
}
rescue 'The rescue system, for a test\n'; guard; guard
[ ! -e /tmp/i29_rescue.alert ] && grep -q '^good ' /tmp/i29_rescue.state && ok "a good one: $(cat /tmp/i29_rescue.state)" || ko "a good one: '$(cat /tmp/i29_rescue.state)', alert '$(cat /tmp/i29_rescue.alert 2>/dev/null)'"
rescue 'The rescue system, for a tesu\n'; guard
[ ! -e /tmp/i29_rescue.alert ] && ok "one bad reading is not enough" || ko "too early: $(cat /tmp/i29_rescue.alert)"
guard; [ -s /tmp/i29_rescue.alert ] && ok "$(cat /tmp/i29_rescue.alert)" || ko "nothing said: '$(cat /tmp/i29_rescue.state)'"
sleep 12; ubus call i29prod getFast | grep -q "Rescue system damaged" && ok "among the health alerts of i29prod" || ko "health: $(ubus call i29prod getFast | jsonfilter -e '@.health')"
ubus call i29pro getFastStatus | grep -q "Rescue system damaged" && ok "and of the plugin" || ko "plugin: $(ubus call i29pro getFastStatus | jsonfilter -e '@.health')"
rescue 'The rescue system, for a test\n'; guard; [ ! -e /tmp/i29_rescue.alert ] && ok "gone when it is good again" || ko "alert stays: $(cat /tmp/i29_rescue.state)"
unset I29_PROC_MTD I29_DEV

echo "=== the programs that i29prod starts (the action on the radios when it is hot, the copy of the settings)"
# The copy of the settings is the one that runs without a radio. Same source, with short delays.
cp -r "$SRC/src/i29prod" /tmp/quick
sed -i -e 's/^\(#define CFG_\(FIRST\|PERIOD\)_SEC\)[[:space:]].*/\1 1/' -e 's/^\(#define \(MED\|SLOW\)_\(TICK\|IDLE\)_MS\)[[:space:]].*/\1 2000/' /tmp/quick/i29prod.c
[ "$(grep -cE '^#define (CFG_[A-Z]*_SEC 1|(MED|SLOW)_[A-Z]*_MS 2000)$' /tmp/quick/i29prod.c)" = 5 ] || ko "the delays that this test makes shorter are gone"
gcc -std=gnu99 -Os -w -DBG_CHILD_MAX_S=3 -I/h -I/h/ubus -c -o /tmp/i29prod2.o /tmp/quick/i29prod.c 2>/tmp/cc.log &&
	gcc -std=gnu99 -Os -w -D_GNU_SOURCE -DUBUS_MAX_MSGLEN=1048576 -DUBUS_UNIX_SOCKET='"/var/run/ubus/ubus.sock"' -I/h -I/h/ubus -o /tmp/i29prod2 /tmp/i29prod2.o /h/ubus/libubus*.c \
	/h/libubox/blob.c /h/libubox/blobmsg.c /h/libubox/uloop.c /h/libubox/usock.c /h/libubox/utils.c /h/libubox/avl.c /h/libubox/avl-cmp.c 2>>/tmp/cc.log || ko "build with short delays: $(head -5 /tmp/cc.log)"
kill "$(pidof i29prod)"; sleep 1
runs() { cat /tmp/ran 2>/dev/null | wc -l; }
helper() { printf '#!/bin/sh\necho $$ >> /tmp/ran\n%s\n' "$1" > /tmp/helper; chmod 755 /tmp/helper; rm -f /tmp/ran; mv /tmp/helper /usr/sbin/i29-cfgbackup; }
until_runs() { i=0; while [ $i -lt 30 ] && [ "$(runs)" -lt "$1" ]; do sleep 1; i=$((i + 1)); done; [ "$(runs)" -ge "$1" ]; }
helper 'exit 0'
/tmp/i29prod2 > /tmp/i29prod2.log 2>&1 & P2=$!
until_runs 3 && ok "one that has ended is started again ($(runs) times in $i s)" || ko "started $(runs) time(s) in $i s, then never again"
helper 'sleep 500 & echo $! >> /tmp/ran.sub; wait'
until_runs 2 && ok "one that hangs is stopped, and started again after $i s" || ko "still waiting for the first one after $i s"
kill -0 "$(head -1 /tmp/ran)" 2>/dev/null && ko "the first one still runs" || ok "the first one is gone"
kill -0 "$(head -1 /tmp/ran.sub)" 2>/dev/null && ko "what it had started still runs" || ok "with what it had started"
kill $P2 2>/dev/null

[ "$fail" = 0 ] && echo "i29prod on OpenWrt 25.12 PASSED" || { echo "i29prod on OpenWrt 25.12 FAILED"; exit 1; }
