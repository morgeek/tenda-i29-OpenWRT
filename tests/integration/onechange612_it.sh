#!/bin/bash
# /pro/ on Linux 6.12, T149: one change at a time (B7), a setting that could not be written (B9), what the i29 must refuse
# for now (B8). On a real OpenWrt 25.12 user space, in a throwaway container:
#   docker run --rm --privileged -v "$PWD:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh -c "apk update; apk add bash; bash /src/tests/integration/onechange612_it.sh"
# UCI_PATCHED=<program>: uci built with research/kernel-6.12/uci/100-*.patch (uci/test_full_storage.py leaves one), for the
# full storage. PLUGIN=<file>: another plugin, to see the test fail on the one before T149.
fail=0
ok() { echo "  ok   $*"; }
ko() { echo "  FAIL $*"; fail=1; }
SRC=${I29_REPO_ROOT:-/src}
export I29_PLATFORM=owrt
if ! command -v lua >/dev/null; then
	mkdir -p /tmp/apk-cache
	apk update >/dev/null 2>&1 || true
	for try in 1 2 3 4; do
		if [ "$try" -eq 2 ]; then
			for r in /etc/apk/repositories /etc/apk/repositories.d/*.list; do
				[ -f "$r" ] && sed -i 's|https://downloads\.openwrt\.org|https://ftp.halifax.rwth-aachen.de/openwrt|g' "$r"
			done
			apk update >/dev/null 2>&1 || true
		fi
		apk add --cache-dir /tmp/apk-cache lua luci-lib-jsonc luci-lib-nixio jsonfilter >/tmp/apk.log 2>&1 && break
		[ "$try" -lt 4 ] && sleep $((try * 5))
	done
fi
mkdir -p /var/lock /usr/libexec/rpcd /usr/libexec/i29pro /etc/init.d /etc/rc.d
P=/usr/libexec/rpcd/i29pro
cp "${PLUGIN:-$SRC/luci-app-i29-pro/usr/libexec/rpcd/i29pro}" $P; chmod 755 $P
cp "$SRC"/luci-app-i29-pro/usr/libexec/i29pro/*.lua /usr/libexec/i29pro/; chmod 644 /usr/libexec/i29pro/*.lua
R=$SRC/research/kernel-6.12/files/usr/sbin/i29-wifi-reload
[ -n "$PLUGIN" ] || [ ! -e "$R" ] || { cp "$R" /usr/sbin/i29-wifi-reload; chmod 755 /usr/sbin/i29-wifi-reload; }

# netifd is not there: "wifi reload" is written down, and the radios then take 3 s to start
cat > /sbin/wifi <<'EOF'
#!/bin/sh
echo "$(cut -d' ' -f1 /proc/uptime) wifi $*" >> /tmp/reloads
[ ! -e /tmp/starting ] || echo "during a start" >> /tmp/reloads
: > /tmp/starting; (sleep 3; rm -f /tmp/starting) >/dev/null 2>&1 9>&- &
EOF
cat > /bin/ubus <<'EOF'
#!/bin/sh
case "$*" in *"network.wireless status"*) [ -e /tmp/starting ] && echo '{ "radio0": { "up": false, "pending": true } }' || echo '{ "radio0": { "up": true, "pending": false } }' ;; esac
EOF
printf '#!/bin/sh\necho "network $*" >> /tmp/reloads\n' > /etc/init.d/network
for s in uhttpd dropbear firewall dnsmasq cron system; do printf '#!/bin/sh\n' > /etc/init.d/$s; done
chmod 755 /sbin/wifi /bin/ubus /etc/init.d/*
new_config() {
	cat > /etc/config/wireless <<'EOF'
config wifi-device 'radio0'
	option band '2g'
	option channel '1'
	option htmode 'HE20'
	option country 'FR'

config wifi-iface 'radio0_0'
	option device 'radio0'
	option mode 'ap'
	option ssid 'Home'
	option encryption 'sae-mixed'
	option key 'secret-key-1'

config wifi-device 'radio1'
	option band '5g'
	option channel '36'
	option htmode 'HE80'
	option country 'FR'

config wifi-iface 'radio1_0'
	option device 'radio1'
	option mode 'ap'
	option ssid 'Home'
	option encryption 'sae-mixed'
	option key 'secret-key-1'
EOF
	printf "config system\n\toption hostname 'i29'\n\toption timezone 'UTC'\n" > /etc/config/system
	rm -rf /tmp/.uci /etc/i29_rollback* /tmp/i29_rollback* /tmp/reloads /tmp/starting /tmp/i29_wifi_reload*; : > /tmp/reloads
}
call() { echo "$2" | $P call "$1" 2>&1; }
stop_guard() { [ ! -s /tmp/i29_rollback.pid ] || kill "$(cat /tmp/i29_rollback.pid)" 2>/dev/null; rm -f /tmp/i29_rollback.exp; }

echo "=== two pages that save at the same moment"
bad_snap=0; bad_conf=0; bad_ans=0
for i in 1 2 3 4 5 6; do
	new_config; cp /etc/config/wireless /tmp/w0
	call setRadioConfig '{"band":"5g","channel":"44","htmode":"VHT80","country":"FR"}' > /tmp/a1 &
	p1=$!
	call setPrimarySsid '{"band":"24g","ssid":"Other","encryption":"psk2-aes","key":"secret-key-2","disabled":false}' > /tmp/a2 &
	p2=$!
	call setMacFilter '{"section":"radio1_0","mode":"deny","macs":"02:00:00:00:00:01"}' > /tmp/a3 &
	wait $p1 $p2 $!
	grep -q '"ok":true' /tmp/a1 && grep -q '"ok":true' /tmp/a2 && grep -q '"ok":true' /tmp/a3 || { bad_ans=$((bad_ans + 1)); cat /tmp/a1 /tmp/a2 /tmp/a3; }
	cmp -s /tmp/w0 /etc/i29_rollback/cfg/wireless || bad_snap=$((bad_snap + 1))
	[ "$(uci get wireless.radio1.channel) $(uci get wireless.radio0_0.ssid) $(uci -q get wireless.radio1_0.macfilter) $(uci changes)" = "44 Other deny " ] || bad_conf=$((bad_conf + 1))
	stop_guard
done
[ $bad_ans = 0 ] && ok "the three are saved, six times out of six" || ko "$bad_ans of 6: a change was refused"
[ $bad_snap = 0 ] && ok "the way back is the state before the first" || ko "$bad_snap of 6: the guard kept something else as the good state"
[ $bad_conf = 0 ] && ok "no change is lost or mixed" || ko "$bad_conf of 6: the settings are not those of the three changes"

echo "=== one Wi-Fi reload at a time"
n=0; while pidof i29-wifi-reload >/dev/null || [ -e /tmp/starting ]; do sleep 1; n=$((n + 1)); [ $n -lt 40 ] || break; done
new_config
call setRadioConfig '{"band":"5g","channel":"44","htmode":"VHT80","country":"FR"}' > /dev/null
call setPrimarySsid '{"band":"24g","ssid":"Other","encryption":"psk2-aes","key":"secret-key-2","disabled":false}' > /dev/null
sleep 2	# the radios are starting now
call setRadioConfig '{"band":"5g","channel":"48","htmode":"VHT80","country":"FR"}' > /dev/null
sleep 9; stop_guard
grep -q "during a start" /tmp/reloads && ko "a reload came while the radios were starting: $(cat /tmp/reloads)" || ok "never while the radios are starting"
[ "$(grep -c wifi /tmp/reloads)" = 2 ] && ok "two changes together, then a third: two reloads" || ko "reloads: $(cat /tmp/reloads)"
if [ -x /usr/sbin/i29-wifi-reload ]; then
	: > /tmp/reloads
	i29-wifi-reload network & i29-wifi-reload & wait
	[ "$(grep -c '^network reload' /tmp/reloads) $(grep -c wifi /tmp/reloads)" = "1 1" ] && ok "a network reload is not dropped for a Wi-Fi reload" || ko "network: $(cat /tmp/reloads)"
	i29-wifi-reload everything 2>/dev/null; [ $? = 2 ] && ok "a wrong word is refused" || ko "wrong word"
fi

echo "=== nobody confirms: the way back"
new_config; cp /etc/config/wireless /tmp/w0
sed 's/do_config_guard("arm")/do_config_guard("arm", 4)/' $P > /usr/libexec/rpcd/i29pro-short; chmod 755 /usr/libexec/rpcd/i29pro-short
sed -i 's/do_config_guard("arm")/do_config_guard("arm", 4)/' /usr/libexec/i29pro/wifi_extra_methods.lua
echo '{"section":"radio1_0","mode":"deny","macs":"02:00:00:00:00:01"}' | /usr/libexec/rpcd/i29pro-short call setMacFilter | grep -q '"ok":true' || ko "setMacFilter"
[ "$(uci -q get wireless.radio1_0.macfilter)" = deny ] || ko "not changed"
sleep 7
cmp -s /tmp/w0 /etc/config/wireless && [ ! -e /etc/i29_rollback ] && ok "the old settings are back" || ko "not back: $(ls -d /etc/i29_rollback* 2>&1) $(uci -q get wireless.radio1_0.macfilter)"
grep -q '^network reload' /tmp/reloads && ok "and applied" || ko "not applied: $(cat /tmp/reloads)"
n=0; while [ -e /tmp/starting ] || pidof i29-wifi-reload >/dev/null; do sleep 1; n=$((n + 1)); [ $n -lt 20 ] || break; done

echo "=== refused for now: radar channels, 160 MHz, another country (W7)"
new_config; cp /etc/config/wireless /tmp/w0
refused() {
	a=$(call setRadioConfig "$2")
	case $a in *'"ok":false'*) ;; *) ko "$1: $a"; return ;; esac
	case $a in *"\"refused\":\"$3\""*) ;; *) ko "$1: no reason for the page: $a"; return ;; esac
	cmp -s /tmp/w0 /etc/config/wireless && [ ! -e /etc/i29_rollback ] && ok "$1" || ko "$1: something was written"
}
refused "channel 100" '{"band":"5g","channel":"100","htmode":"VHT80","country":"FR"}' radar
refused "channel 52, 20 MHz" '{"band":"5g","channel":"52","htmode":"VHT20","country":"FR"}' radar
refused "channel 36, 160 MHz" '{"band":"5g","channel":"36","htmode":"VHT160","country":"FR"}' radar
refused "another country" '{"band":"5g","channel":"36","htmode":"VHT80","country":"US"}' country
refused "another country, 2.4 GHz" '{"band":"24g","channel":"6","htmode":"VHT20","country":"DE"}' country
uci -q delete wireless.radio0.country; uci -q delete wireless.radio1.country; uci commit wireless
call setRadioConfig '{"band":"5g","channel":"40","htmode":"VHT80","country":"FR"}' | grep -q '"ok":true' && ok "a first country is accepted" || ko "no country yet: refused"
stop_guard

echo "=== a setting that cannot be written"
new_config
mkdir -p /mnt/full; mount -t tmpfs -o size=128k tmpfs /mnt/full || { ko "no right to mount: docker run --privileged"; exit 1; }
cp -a /etc/config/. /mnt/full/; mount --bind /mnt/full /etc/config
said() { case $2 in *'"ok":false'*'"not_saved":"\/etc\/config\/'$3'"'*|*'"not_saved":"\/etc\/config\/'$3'"'*'"ok":false'*|*'"not_saved":"/etc/config/'$3'"'*) ok "$1: said" ;; *) ko "$1: $2" ;; esac; }
HOST='{"hostname":"new-name","timezone":"CET-1CEST,M3.5.0,M10.5.0/3","log_size":128}'
mount -o remount,ro,bind /etc/config
said "read-only storage, name and time zone" "$(call setSystemSettings "$HOST")" system
said "read-only storage, transmit power" "$(call setTxPowerLimit '{"tx24":10,"tx5":10,"apply_now":true}')" wireless
mount -o remount,rw,bind /etc/config; rm -rf /tmp/.uci
call setSystemSettings "$HOST" | grep -q '"ok":true' && [ "$(uci get system.@system[0].hostname)" = new-name ] && ok "writable again: saved" || ko "not saved: $(call setSystemSettings "$HOST")"
if [ -n "$UCI_PATCHED" ]; then
	cp /sbin/uci /tmp/uci.old; cp "$UCI_PATCHED" /sbin/uci; chmod 755 /sbin/uci
	cp /etc/config/system /tmp/s0; dd if=/dev/zero of=/etc/config/fill bs=1k 2>/dev/null
	said "full storage" "$(call setSystemSettings '{"hostname":"full","timezone":"UTC","log_size":128}')" system
	cmp -s /tmp/s0 /etc/config/system && ok "full storage: the old settings are untouched" || ko "the file is damaged: $(wc -c < /etc/config/system) bytes"
	rm -f /etc/config/fill; cp /tmp/uci.old /sbin/uci
else
	echo "  skip full storage: no UCI_PATCHED"
fi
umount /etc/config; umount /mnt/full

[ $fail = 0 ] && echo "one change at a time: PASSED" || echo "one change at a time: FAILED"
exit $fail
