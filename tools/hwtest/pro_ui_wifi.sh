#!/bin/sh
# Part C of docs/reference/PRO_UI_AUDIT_6.12.md on the i29: the settings of /pro/ that CUT THE WI-FI of the house, several times for
# some seconds, for 10 to 15 minutes in all. Agree on a time first. Each one is set through ubus as the page does, checked
# in hostapd, in the radio or in the bridge, and the whole configuration is put back at the end.
# It must outlive the SSH session, so it runs in the background on the router and writes a log:
#   cat tools/hwtest/pro_ui_wifi.sh | ssh root@ROUTER 'cat > /tmp/pro_ui_wifi.sh'
#   ssh root@ROUTER '(trap "" HUP; sh /tmp/pro_ui_wifi.sh run > /tmp/pro_ui_wifi.log 2>&1 < /dev/null &)'
#   ('rest' in place of 'run' leaves out power, channel and width)
#   ssh root@ROUTER 'tail -n 5 /tmp/pro_ui_wifi.log'          until the line "== end"
# Never here: the country, the LAN address, the speed of a socket, passwords of the router, a restart, a flash write other
# than the settings themselves. No radar channel (52 to 144). The temporary passphrases are random and are not printed.
# A step that leaves a band without Wi-Fi for two minutes ends the test: everything is put back at once.
set -u
B=/tmp/pro-ui-wifi
bad=0
NAMES="i29pro_txlimit i29pro_loadbal.conf hostapd.psk.radio0_0 hostapd.psk.radio1_0 hostapd.psk.radio0_1 hostapd.psk.radio1_1 crontabs/root"
ok() { echo "PASS  $*"; }
ko() { echo "FAIL  $*"; bad=$((bad + 1)); }
note() { echo "      $*"; }
R=""
call() { R=$(ubus -t 30 call i29pro "$1" "$2" 2>&1); }
get() { echo "$R" | jsonfilter -e "$1" 2>/dev/null; }
now() { cut -d. -f1 /proc/uptime; }
state() { ubus call "hostapd.phy$1-ap0" get_status 2>/dev/null | jsonfilter -e '@.status' 2>/dev/null; } # hostapd_cli is not in the image
up() { [ "$(state 0) $(state 1)" = "ENABLED ENABLED" ]; }
conf() { grep -qxF -- "$2" "/var/run/hostapd-phy$1.conf" 2>/dev/null; } # $1 = 0 (2.4 GHz) or 1 (5 GHz), $2 = whole line
info() { iw dev "phy$1-ap0" info 2>/dev/null; }
onair() { iw dev 2>/dev/null | grep -qE "^[[:space:]]*ssid $1\$"; }
stations() { for p in 0 1; do iw dev "phy$p-ap0" station dump 2>/dev/null | grep -c '^Station'; done | tr '\n' ' '; }
within() { # $1 = seconds, the rest = a condition; W = seconds it took
	w0=$(now) wm=$1; shift
	while ! eval "$*"; do [ $(($(now) - w0)) -ge "$wm" ] && { W=$wm; return 1; }; sleep 1; done
	W=$(($(now) - w0))
}
change() { # $1 = name, $2 = method, $3 = arguments, $4 = proof; the change is confirmed at once
	sleep 20	# as a person would: two reloads close together were followed by a firmware crash (2026-12-22)
	call "$2" "$3"
	[ "$(get '@.ok')" = true ] || { ko "$1: $(echo "$R" | tr -d '\n\t' | cut -c1-200)"; return 1; }
	call configGuard '{"action":"confirm"}'
	if within 120 "$4 && up"; then ok "$1: in place, both bands up, ${W} s after the click"
	else ko "$1: not seen after 120 s (2.4 GHz: $(state 0), 5 GHz: $(state 1))"; fi
	up || { echo "A band is down: the test stops here."; exit 1; }
}
json() { printf '%s' "$1" | sed 's/[\\"]/\\&/g'; }

restore() {
	trap - EXIT INT TERM HUP
	echo "== everything back, $(date)"
	call configGuard '{"action":"confirm"}'
	for f in "$B"/config/*; do cmp -s "$f" "/etc/config/${f##*/}" || cp -p "$f" "/etc/config/${f##*/}"; done
	for f in $NAMES; do
		if [ -e "$B/etc/$f" ]; then cp -p "$B/etc/$f" "/etc/$f"; else rm -f "/etc/$f"; fi
	done
	for p in 0 1; do uci -q get "wireless.radio$p.txpower" >/dev/null || iw phy "phy$p" set txpower auto; done
	/etc/init.d/cron restart >/dev/null 2>&1
	if [ -x /etc/init.d/usteer ]; then
		[ -e "$B/usteer_on" ] || /etc/init.d/usteer disable
		/etc/init.d/usteer restart
	fi >/dev/null 2>&1
	/etc/init.d/network reload; sleep 2; wifi reload; sleep 5
	if ! within 120 up; then
		note "still down after 120 s: Wi-Fi stopped and started once"
		wifi down; sleep 5; wifi up; within 120 up
	fi
	up && ok "both bands up" || ko "Wi-Fi: 2.4 GHz $(state 0), 5 GHz $(state 1)"
	b0=$bad
	for f in "$B"/config/*; do cmp -s "$f" "/etc/config/${f##*/}" || ko "/etc/config/${f##*/} differs"; done
	[ "$(ls /etc/config)" = "$(cat "$B/list")" ] || ko "files in /etc/config: $(ls /etc/config | tr '\n' ' ')"
	for f in $NAMES; do
		if [ -e "$B/etc/$f" ]; then cmp -s "$B/etc/$f" "/etc/$f" || ko "/etc/$f differs"; else [ ! -e "/etc/$f" ] || ko "/etc/$f left"; fi
	done
	[ -z "$(uci changes)" ] || ko "changes not saved are left in uci"
	[ "$bad" = "$b0" ] && ok "every configuration file as before"
	within 60 '[ "$(air)" = "$(cat "$B/air")" ]' && ok "names, channels, widths and power as before" || { ko "on the air:"; air; echo "before:"; cat "$B/air"; }
	[ "$(cat /sys/class/net/br-lan/bridge/vlan_filtering)" = "$(cat "$B/vlan")" ] && ok "bridge as before" || ko "VLAN filtering differs"
	within 150 '[ "$(total)" -ge "$(cat "$B/total")" ]' || true
	note "stations before: $(cat "$B/sta"), now: $(stations)(some devices take minutes to come back)"
	logread | grep -iE 'fatal|oops|i29-rollback' | tail -5
	if [ "$bad" = "$b0" ]; then rm -rf /tmp/pro-ui-wifi; else echo "The copies of the configuration stay in $B."; fi
	echo "== $bad failure(s)"
	echo "== end, $(date)"
}
air() { iw dev | grep -E '^[[:space:]]*(ssid|channel|txpower)' | sort; }
total() { t=0; for n in $(stations); do t=$((t + n)); done; echo $t; }

case "${1:-}" in run|rest) ;; *) false ;; esac || { echo "usage: see the head of this file"; exit 1; }
[ -e "$B" ] && { echo "$B exists: an earlier run did not end. Look at it first."; exit 1; }
echo "== before, $(date)"
C=$(uci -q get wireless.radio0.country) C5=$(uci -q get wireless.radio1.country)
[ -n "$C" ] && [ "$C" = "$C5" ] || { echo "The country is not set on both bands ('$C', '$C5'): /pro/ would choose one. Nothing was changed."; exit 1; }
up || { echo "A band is already down. Nothing was changed."; exit 1; }
[ -z "$(uci changes)" ] || { echo "uci holds changes that are not saved. Nothing was changed."; exit 1; }
[ ! -e /etc/i29_rollback ] || { echo "The 60 s guard is armed. Nothing was changed."; exit 1; }
call configGuard '{"action":"confirm"}'
[ "$(get '@.ok')" = true ] || { echo "i29pro refuses ($R). Nothing was changed."; exit 1; }
mkdir -p $B/config $B/etc/crontabs; chmod 700 $B
cp -p /etc/config/* $B/config/ && ls /etc/config > $B/list || { echo "No copy of the configuration. Nothing was changed."; exit 1; }
for f in $NAMES; do [ -e "/etc/$f" ] && cp -p "/etc/$f" "$B/etc/$f"; done
/etc/init.d/usteer enabled 2>/dev/null && : > $B/usteer_on
air > $B/air; stations > $B/sta; total > $B/total; cat /sys/class/net/br-lan/bridge/vlan_filtering > $B/vlan
cat $B/air; note "stations: $(cat $B/sta)"
trap restore EXIT; trap 'exit 1' INT TERM HUP
GW=$(ip route | sed -n 's/^default via \([0-9.]*\).*/\1/p' | head -1)
K1=$(head -c 12 /dev/urandom | md5sum | cut -c1-16) K2=$(head -c 12 /dev/urandom | md5sum | cut -c1-16) K3=$(head -c 12 /dev/urandom | md5sum | cut -c1-16)
ENC5=$(uci -q get wireless.radio1_0.encryption)

if [ "$1" = run ]; then
echo "== transmit power (no cut)"
call setTxPowerLimit '{"tx24":10,"tx5":12}'
within 10 'info 0 | grep -q "txpower 10" && info 1 | grep -q "txpower 12"' && ok "power: 10 and 12 dBm on the radios" || ko "power: $(info 0 | grep txpower) $(info 1 | grep txpower) $(echo "$R" | tr -d '\n\t' | cut -c1-150)"

echo "== channel and width"
c5=$(info 1 | sed -n 's/.*channel \([0-9]*\).*/\1/p'); [ "$c5" = 44 ] && n5=36 || n5=44
c2=$(info 0 | sed -n 's/.*channel \([0-9]*\).*/\1/p'); [ "$c2" = 11 ] && n2=6 || n2=11
change "5 GHz on channel $n5, 40 MHz" setRadioConfig "{\"band\":\"5g\",\"channel\":\"$n5\",\"htmode\":\"VHT40\",\"country\":\"$C\"}" "info 1 | grep -q 'channel $n5 .*width: 40 MHz'"
info 1 | grep channel
change "2.4 GHz on channel $n2, 20 MHz" setRadioConfig "{\"band\":\"24g\",\"channel\":\"$n2\",\"htmode\":\"HT20\",\"country\":\"$C\"}" "info 0 | grep -q 'channel $n2 .*width: 20 MHz'"
info 0 | grep channel
note "power after two reloads: $(info 0 | grep txpower | tr -d '\t'), $(info 1 | grep txpower | tr -d '\t') (10 and 12 asked)"
fi

echo "== tuning"
change "DTIM 2, beacon 200, inactivity 600, 802.11v" setWifiTuning '{"dtim_period":2,"bss_transition":true,"beacon_int":200,"max_inactivity":600,"short_preamble":true,"uapsd":true}' \
	'conf 0 dtim_period=2 && conf 1 dtim_period=2 && conf 0 beacon_int=200 && conf 1 beacon_int=200 && conf 1 ap_max_inactivity=600 && conf 1 bss_transition=1'
note "hostapd runs with a beacon interval of $(ubus call hostapd.phy1-ap0 get_status | jsonfilter -e '@.beacon_interval')"

echo "== name, passphrase and client limit of the 2.4 GHz network"
change "2.4 GHz renamed i29-essai, new passphrase, 20 clients" setPrimarySsid "{\"band\":\"24g\",\"ssid\":\"i29-essai\",\"encryption\":\"psk2-aes\",\"key\":\"$K1\",\"hidden\":false,\"isolate\":false,\"maxassoc\":20,\"disabled\":false}" \
	"onair i29-essai && conf 0 wpa_passphrase=$K1 && conf 0 max_num_sta=20"
change "a second passphrase on it" manageMultiPsk "{\"section\":\"radio0_0\",\"action\":\"add\",\"label\":\"Essai\",\"mac\":\"\",\"key\":\"$K2\"}" \
	"grep -qsF $K2 /var/run/hostapd-phy0*.psk"

echo "== guest network, then its schedule"
change "guest network on 5 GHz" configureGuestSsid "{\"band\":\"5g\",\"enabled\":true,\"ssid\":\"i29-invites\",\"key\":\"$K3\",\"isolate\":true}" "onair i29-invites && conf 1 ap_isolate=1"
[ "$(uci -q get wireless.radio1_0.encryption)" = "$ENC5" ] && ok "main 5 GHz network untouched" || ko "main 5 GHz network changed"
call setWifiSchedule '{"enabled":true,"target":"guest","off_hour":3,"on_hour":4}'
l=$(sed -n '/BEGIN i29-wifi-sched/,/END i29-wifi-sched/s/^0 3 \* \* \* //p' /etc/crontabs/root)
if [ -n "$l" ]; then
	ok "schedule: written for cron"
	eval "$l" >/dev/null 2>&1	# what cron would run at 3 o'clock
	sleep 2; within 120 '! onair i29-invites && up' && ok "schedule: its command switches the guests off, ${W} s" || ko "schedule: guests still on the air"
else ko "schedule: no line in the crontab: $(echo "$R" | tr -d '\n\t' | cut -c1-150)"; fi
up || exit 1

echo "== band steering"
call setBandSteering '{"enable":true,"en_btm":true,"lrssi_5":-75,"lrssi_2":-67,"rssi_delta":7}'
[ "$(get '@.ok')" = true ] || ko "steering: $(echo "$R" | tr -d '\n\t' | cut -c1-200)"
call configGuard '{"action":"confirm"}'
within 30 'pidof usteerd >/dev/null && ubus list usteer >/dev/null 2>&1' && ok "steering: usteer runs" || ko "steering: usteer does not run"
within 30 '[ "$(ubus call usteer local_info 2>/dev/null | grep -c "hostapd\.phy")" -ge 2 ]' && ok "steering: it sees both bands" || ko "steering: bands seen: $(ubus call usteer local_info 2>/dev/null | grep -c 'hostapd\.phy')"

echo "== VLANs, NOT confirmed: the 60 s guard must undo them alone"
call setQvlanConfig '{"enabled":true,"lan0_trunk":true,"lan0_vlanid":1,"lan1_trunk":true,"lan1_vlanid":1,"vlanlist":"1 30","mgr_vlan":1,"pvid":1,"ssid_vlans":{"radio1_1":30}}'
if [ "$(get '@.ok')" = true ]; then
	t=$(now)
	within 45 '[ "$(cat /sys/class/net/br-lan/bridge/vlan_filtering)" = 1 ] && ping -c 1 -W 2 "$GW" >/dev/null 2>&1 && ip -4 addr show br-lan.1 2>/dev/null | grep -q inet' &&
		ok "VLANs: bridge filters, the i29 reaches the network on VLAN 1 after ${W} s" || ko "VLANs: filtering $(cat /sys/class/net/br-lan/bridge/vlan_filtering), $(ip -4 addr show br-lan.1 2>&1 | grep inet)"
	within 120 '[ ! -e /etc/i29_rollback ] && [ "$(uci -q get vlan.global.enable)" = 0 ] && [ "$(cat /sys/class/net/br-lan/bridge/vlan_filtering)" = 0 ]' &&
		ok "guard: VLANs undone $(($(now) - t)) s after the click" || ko "guard: nothing undone"
	sleep 15	# the guard still reloads after it has removed its file: do not put things back at the same time
	within 60 'ping -c 1 -W 2 "$GW" >/dev/null 2>&1 && up' && ok "guard: network and both bands back" || ko "guard: network or Wi-Fi not back"
else ko "VLANs: $(echo "$R" | tr -d '\n\t' | cut -c1-200)"; fi
exit 0
