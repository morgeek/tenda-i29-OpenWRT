#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# i29-mqttd against a real Mosquitto broker (MQTT 5, login and ACL as documented for the Home Assistant add-on) and a
# real ubusd, with fake i29prod and i29pro objects (tests/integration/mqttd/fake_ubus.c). Runs on any Linux host with
# mosquitto, mosquitto-clients, python3 and the libubox, ubus and uci of OpenWrt installed (see the CI job "mqttd"):
#   sh tests/integration/mqttd_it.sh <i29-mqttd binary> <fake_ubus binary>
# Needs root for ubusd's default socket. Nothing here talks to the i29.
set -u
D=$(cd "$(dirname "$0")" && pwd)
BIN=${1:?i29-mqttd binary}
FAKE=${2:?fake_ubus binary}
W=$(mktemp -d)
PORT=18830
ID=i29_020000000129
NET=$W/net	# in place of /sys/class/net: no br-lan needed on the host
B=i29/$ID
fail=0
ok() { echo "  ok   $*"; }
ko() { echo "  FAIL $*"; fail=1; }
cleanup() { kill $(jobs -p) 2>/dev/null; [ -n "${PIDS:-}" ] && kill $PIDS 2>/dev/null; sleep 0.3; rm -rf "$W"; }
trap cleanup EXIT

# --- broker: one login for the i29, one for "Home Assistant", ACL as in the spec
cat > "$W/acl" <<EOF
user i29
topic readwrite i29/#
topic write homeassistant/#
topic read homeassistant/status
user ha
topic readwrite #
EOF
: > "$W/passwd"; chmod 600 "$W/passwd"
mosquitto_passwd -b "$W/passwd" i29 test-i29-pw >/dev/null 2>&1
mosquitto_passwd -b "$W/passwd" ha test-ha-pw >/dev/null 2>&1
chmod 600 "$W/acl" "$W/passwd"
cat > "$W/mosquitto.conf" <<EOF
listener $PORT 127.0.0.1
allow_anonymous false
password_file $W/passwd
acl_file $W/acl
persistence false
user root
EOF
mosquitto -c "$W/mosquitto.conf" > "$W/broker.log" 2>&1 & PIDS="$!"
sleep 0.5

# --- bus and fake objects
mkdir -p /var/run/ubus
ubusd > "$W/ubusd.log" 2>&1 & UBUSD=$!; PIDS="$PIDS $UBUSD"
sleep 0.3
mkdir -p "$W/fx" "$W/cfg"
fast() {	# $1 = stations, $2 = LAN0 up
	cat > "$W/fx/getFast.json.new" <<EOF
{"system":{"uptime_sec":4000,"cpu_pct":5.0,"cpu_freq_mhz":800,"mem_avail_kb":38000,"overlay_avl_kb":5400,
 "mem_total_kb":121712,"overlay_tot_kb":6336,"cpus":3},
 "health":{"ok":true},"thermal":{"soc_temp_c":60,"rf24_temp_c":72,"rf5_temp_c":78,"low_c":105},
 "ports":[{"name":"lan0","up":$2,"speed":1000,"flaps":1},{"name":"lan1","up":false,"speed":0,"flaps":0}],
 "netdev":{"eth1":{"rx_bytes":1000,"tx_bytes":2000}},
 "radios":[{"band":"2.4 GHz","channel":6},{"band":"5 GHz","channel":36}],
 "ping":{"gw_ip":"192.168.1.254","gw_ok":true,"gw_rtt_ms":1.2},
 "stations":[$1]}
EOF
	mv "$W/fx/getFast.json.new" "$W/fx/getFast.json"
}
A='{"mac":"aa:bb:cc:00:00:01","ifname":"wlan2.1","band":"5 GHz","ssid":"Home","hostname":"mila-lamp","ip":"192.168.1.50","signal":-60}'
N='{"mac":"aa:bb:cc:00:00:09","ifname":"wlan0.1","band":"2.4 GHz","ssid":"Home","hostname":"-","ip":"-","signal":-75}'
fast "$A" true
echo '{"led":true,"guest_wifi":false,"radio_24":true,"radio_5":true,"blocked":[]}' > "$W/fx/haState.json"
"$FAKE" "$W/fx" > "$W/fake.log" 2>&1 & FAKED=$!; PIDS="$PIDS $FAKED"
sleep 0.3
ubus list | grep -qx i29prod && ok "fake i29prod on the bus" || { ko "fake objects: $(cat "$W/fake.log")"; exit 1; }

cat > "$W/cfg/i29mqtt" <<EOF
config mqtt 'main'
	option enabled '1'
	option host '127.0.0.1'
	option port '$PORT'
	option username 'i29'
	option password 'test-i29-pw'
	option interval_fast '10'

config events 'events'

config commands 'commands'
EOF

sub() {	# topic, count, timeout -> stdout "topic payload" lines
	mosquitto_sub -V mqttv5 -h 127.0.0.1 -p $PORT -u ha -P test-ha-pw -t "$1" -C "$2" -W "$3" -F '%t %p' 2>/dev/null
}
pubha() { mosquitto_pub -V mqttv5 -h 127.0.0.1 -p $PORT -u ha -P test-ha-pw "$@"; }
jcheck() {	# json, python expression on d
	printf '%s' "$1" | python3 -c "import json,sys; d=json.load(sys.stdin); sys.exit(0 if ($2) else 1)" 2>/dev/null
}

echo "=== start before the network, as at boot"
retained() { mosquitto_sub -V mqttv5 -h 127.0.0.1 -p $PORT -u ha -P test-ha-pw -t "$1" --retained-only -W 2 -F '%t' 2>/dev/null; }
"$BIN" -n "$NET" -C "$W/cfg" -s "$W/status" -v > "$W/d.log" 2>&1 & DPID=$!
sleep 1.5
grep -q '"state":"connecting","reason":"waiting for the address of br-lan"' "$W/status" && ok "no br-lan: waits" || ko "no br-lan: $(cat "$W/status")"
mkdir -p "$NET/br-lan"	# an empty bridge: random address, no carrier
echo 0 > "$NET/br-lan/carrier"; echo 7a:11:22:33:44:55 > "$NET/br-lan/address"
v=$(retained "#")
[ -z "$v" ] && ok "nothing sent under another identity" || ko "sent before the address was known: $v"
echo 02:00:00:00:01:29 > "$NET/br-lan/address"; echo 1 > "$NET/br-lan/carrier"
sleep 3
v=$(retained "homeassistant/device/+/config" | grep -v "/$ID")
[ -z "$v" ] && ok "one i29 in Home Assistant" || ko "another device: $v"
grep -q '"state":"connected"' "$W/status" && ok "connected (status file for /pro/)" || ko "status: $(cat "$W/status" 2>/dev/null) $(tail -5 "$W/d.log")"
v=$(sub "$B/availability" 1 3)
[ "$v" = "$B/availability online" ] && ok "availability online, retained" || ko "availability: '$v'"
disc=$(sub "homeassistant/device/$ID/config" 1 3 | cut -d' ' -f2-)
jcheck "$disc" "len(d['components'])>=30 and d['device']['connections']==[['mac','02:00:00:00:01:29']]" &&
	ok "router discovery retained, $(printf '%s' "$disc" | python3 -c 'import json,sys;print(len(json.load(sys.stdin)["components"]))') entities" ||
	ko "discovery: $disc"
jcheck "$disc" "'reboot' not in d['components'] and 'led' in d['components']" && ok "reboot off, LED on by default" || ko "default commands"
cdisc=$(sub "homeassistant/device/${ID}_aabbcc000001/config" 1 3 | cut -d' ' -f2-)
jcheck "$cdisc" "d['device']['connections']==[['mac','aa:bb:cc:00:00:01']] and 'identifiers' not in d['device'] and d['components']['tracker']['platform']=='device_tracker'" &&
	ok "client tracker merged by MAC" || ko "client discovery: $cdisc"
[ "$(sub "$B/client/aabbcc000001" 1 3)" = "$B/client/aabbcc000001 home" ] && ok "client home" || ko "client state"
st=$(sub "$B/state" 1 15 | cut -d' ' -f2-)
jcheck "$st" "d['clients']==1 and d['led']=='ON' and d['lan0_link']=='ON' and d['rf5_temp']==78" && ok "state every 10 s" || ko "state: $st"
grep -q 'connected to 127.0.0.1' "$W/d.log" && ok "log" || ko "log"

echo "=== Home Assistant restarts, seven times in a row (the answers are read further down)"
# %r = 1 for the copy that the broker kept, %U = when it came
( mosquitto_sub -V mqttv5 -h 127.0.0.1 -p $PORT -u ha -P test-ha-pw -t "homeassistant/device/$ID/config" -W 66 -F '%r %U' > "$W/rd" 2>/dev/null ) & RD=$!
sleep 0.5
T0=$(date +%s)
for i in 1 2 3 4 5 6 7; do pubha -t homeassistant/status -m online; done

echo "=== events"
( sub "$B/event" 2 12 > "$W/events" ) & SP=$!
sleep 0.5
fast "$A,$N" false
wait $SP
grep -q '"event_type":"client_join"' "$W/events" && grep -q 'aa:bb:cc:00:00:09' "$W/events" && ok "client_join within 5 s" || ko "join: $(cat "$W/events")"
grep -q '"event_type":"unknown_client"\|"event_type":"link_down"' "$W/events" && ok "unknown_client / link_down" || ko "events: $(cat "$W/events")"

echo "=== commands"
( sub "$B/resp/led" 1 6 > "$W/resp" ) & SP=$!	# the i29 may only write under i29/ (ACL)
sleep 0.5
pubha -t "$B/cmd/led" -m OFF -D PUBLISH response-topic "$B/resp/led" -D PUBLISH correlation-data abc
wait $SP
grep -q '{"ok":true}' "$W/resp" && ok "LED off: answer on the MQTT 5 response topic" || ko "resp: $(cat "$W/resp")"
grep -q '"cmd":"led","on":false' "$W/fx/commands.log" && ok "i29pro haCommand called" || ko "commands.log: $(cat "$W/fx/commands.log" 2>/dev/null)"
sleep 1.1
( sub "$B/cmd/led/result" 1 6 > "$W/resp" ) & SP=$!	# topics that the login of the i29 may write, but not for an answer
sleep 0.5
pubha -t "$B/cmd/led" -m ON -D PUBLISH response-topic "$B/availability"
wait $SP
grep -q '{"ok":true}' "$W/resp" && ok "response topic outside resp/: answer on the usual topic" || ko "resp: $(cat "$W/resp")"
v=$(sub "$B/availability" 1 3)
[ "$v" = "$B/availability online" ] && ok "and nothing written where the sender asked" || ko "availability: '$v'"
sleep 1.1
( sub "$B/cmd/reboot/result" 1 6 > "$W/resp" ) & SP=$!
sleep 0.5
pubha -t "$B/cmd/reboot" -m PRESS
wait $SP
grep -q '"error":"disabled"' "$W/resp" && ok "reboot refused (off by default)" || ko "reboot: $(cat "$W/resp")"
sleep 1.1
n=$(wc -l < "$W/fx/commands.log")
pubha -t "$B/cmd/led" -m ON -r
sleep 1.5
[ "$(wc -l < "$W/fx/commands.log")" = "$n" ] && ok "retained command ignored" || ko "a retained command ran"
pubha -t "$B/cmd/led" -n -r	# clear it
sleep 1.1
touch "$W/fx/fail"
( sub "$B/cmd/guest_wifi/result" 1 6 > "$W/resp" ) & SP=$!
sleep 0.5
pubha -t "$B/cmd/guest_wifi" -m ON
wait $SP
grep -q '"ok":false,"error":"fail"' "$W/resp" && ok "failure of i29pro passed back" || ko "fail: $(cat "$W/resp")"
rm -f "$W/fx/fail"
sleep 1.1
( sub "$B/cmd/client_disconnect/aabbcc000009/result" 1 6 > "$W/resp" ) & SP=$!
sleep 0.5
pubha -t "$B/cmd/client_disconnect/aabbcc000009" -m PRESS
wait $SP
grep -q '{"ok":true}' "$W/resp" && grep -q '"cmd":"client_disconnect".*"mac":"aa:bb:cc:00:00:09","ifname":"wlan0.1"' "$W/fx/commands.log" &&
	ok "client disconnect with its interface" || ko "disconnect: $(cat "$W/resp") $(tail -1 "$W/fx/commands.log")"

echo "=== ubusd restarts: the values go on"
kill $UBUSD $FAKED; wait $UBUSD $FAKED 2>/dev/null
sleep 6		# one reading fails (every 5 s)
ubusd > "$W/ubusd.log" 2>&1 & PIDS="$PIDS $!"
sleep 0.3
sed -i 's/"cpu_pct":5.0/"cpu_pct":77.0/' "$W/fx/getFast.json"
"$FAKE" "$W/fx" > "$W/fake.log" 2>&1 & PIDS="$PIDS $!"
st=$(mosquitto_sub -V mqttv5 -h 127.0.0.1 -p $PORT -u ha -P test-ha-pw -t "$B/state" -W 25 2>/dev/null | grep -m 1 '"cpu":77')
[ -n "$st" ] && ok "new values after ubusd came back" || ko "still the old values: $(tail -n 2 "$W/d.log" | cut -c 1-200)"
sleep 1.1
( sub "$B/cmd/led/result" 1 6 > "$W/resp" ) & SP=$!
sleep 0.5
pubha -t "$B/cmd/led" -m OFF
wait $SP
grep -q '{"ok":true}' "$W/resp" && ok "and a command gets through" || ko "resp: $(cat "$W/resp")"

echo "=== Home Assistant restarts: what the seven messages gave"
wait $RD
v=$(python3 - "$W/rd" "$T0" <<'PY'
import sys
got = [line.split() for line in open(sys.argv[1])]
print(" ".join([str(sum(r == "1" for r, _ in got))] + ["%.0f" % (float(t) - float(sys.argv[2])) for r, t in got if r == "0"]))
PY
)
case "$v" in "1 "[0-3]" "5[7-9]|"1 "[0-3]" "6[0-4]) ok "discovery sent again at once, then one last time a minute later (s: ${v#1 })";; *) ko "rediscovery: '$v'";; esac

echo "=== /pro/ buttons: republish (SIGUSR2)"
( sub "homeassistant/device/$ID/config" 2 6 > "$W/rd" ) & SP=$!
sleep 0.5
kill -USR2 $DPID
wait $SP
[ "$(wc -l < "$W/rd")" = 2 ] && ok "republish on SIGUSR2" || ko "republish: $(wc -l < "$W/rd")"

echo "=== the i29 vanishes (kill -9): Will"
kill -9 $DPID; wait $DPID 2>/dev/null
sleep 1
[ "$(sub "$B/availability" 1 3)" = "$B/availability offline" ] && ok "Will: offline as soon as the socket dies" || ko "Will"
"$BIN" -n "$NET" -C "$W/cfg" -s "$W/status" > "$W/d2.log" 2>&1 & DPID=$!
sleep 2
kill -TERM $DPID; wait $DPID
[ "$(sub "$B/availability" 1 3)" = "$B/availability offline" ] && ok "clean stop: offline, retained" || ko "offline"
grep -q '"state":"off"' "$W/status" && ok "status off after stop" || ko "status after stop"

echo "=== /pro/ button: remove from Home Assistant (SIGUSR1)"
fast "$N" true	# the lamp left while the daemon was stopped: only the earlier runs announced it
"$BIN" -n "$NET" -C "$W/cfg" -s "$W/status" -v > "$W/d4.log" 2>&1 & DPID=$!
sleep 2
BROKER=${PIDS%% *}	# frozen for a moment: the daemon must wait for the answers before it closes the connection
kill -STOP $BROKER; kill -USR1 $DPID; sleep 1.6; kill -CONT $BROKER; wait $DPID
v=$(mosquitto_sub -V mqttv5 -h 127.0.0.1 -p $PORT -u ha -P test-ha-pw -t "homeassistant/#" --retained-only -W 2 -F '%t' 2>/dev/null)
[ -z "$v" ] && ok "every retained discovery deleted, daemon stopped" || ko "still retained: $v $(grep -c "^pub homeassistant" "$W/d4.log") $(tail -3 "$W/d4.log")"

v=$(retained "$B/client/#")
[ -z "$v" ] && ok "no client topic left either" || ko "client topics still retained: $v"

echo "=== broker test of the /pro/ form (-T)"
r=$(I29_MQTT_HOST=127.0.0.1 I29_MQTT_PORT=$PORT "$BIN" -n "$NET" -C "$W/cfg" -T)
jcheck "$r" "d['ok'] is True" && ok "saved login: $r" || ko "-T: $r"
printf 'wrong' > "$W/pw"; chmod 600 "$W/pw"
r=$(I29_MQTT_HOST=127.0.0.1 I29_MQTT_PORT=$PORT I29_MQTT_USER=i29 I29_MQTT_PASS_FILE="$W/pw" "$BIN" -n "$NET" -C "$W/cfg" -T)
jcheck "$r" "d['ok'] is False and d['error']=='Not authorized'" && ok "typed wrong password: $r" || ko "-T wrong: $r"
r=$(I29_MQTT_HOST=127.0.0.1 I29_MQTT_PORT=1 "$BIN" -n "$NET" -C "$W/cfg" -T)
jcheck "$r" "d['ok'] is False" && ok "nothing listening: $r" || ko "-T closed: $r"

echo "=== Wi-Fi health per device (section health)"
printf "\nconfig health 'health'\n\toption enabled '1'\n\toption weak_rssi '-80'\n\toption reconnect_limit '2'\n" >> "$W/cfg/i29mqtt"
L1='{"mac":"aa:bb:cc:00:00:01","ifname":"wlan0.1","band":"2.4 GHz","ssid":"Home","hostname":"mila-lamp","ip":"192.168.1.50","signal":-89,"connected_sec":500}'
L2='{"mac":"aa:bb:cc:00:00:01","ifname":"wlan0.1","band":"2.4 GHz","ssid":"Home","hostname":"mila-lamp","ip":"192.168.1.50","signal":-89,"connected_sec":3}'
fast "$L1" true
"$BIN" -n "$NET" -C "$W/cfg" -s "$W/status" -v > "$W/d5.log" 2>&1 & DPID=$!
sleep 2
cdisc=$(sub "homeassistant/device/${ID}_aabbcc000001/config" 1 3 | cut -d' ' -f2-)
jcheck "$cdisc" "d['components']['wifi_signal']['device_class']=='signal_strength' and d['components']['wifi_problem']['device_class']=='problem' and d['components']['wifi_signal']['state_topic']=='$B/client/aabbcc000001/health'" &&
	ok "health entities on the lamp's device" || ko "health discovery: $cdisc"
h=$(sub "$B/client/aabbcc000001/health" 1 3 | cut -d' ' -f2-)
jcheck "$h" "d['rssi']==-89 and d['band']=='2.4 GHz' and d['reconnects_24h']==0 and 'last_seen' in d" && ok "health retained: $h" || ko "health: $h"
sleep 12	# 3 readings below -80 (one every 5 s)
fast "$L2" true	# connected time restarted: one reconnection
sleep 6
fast "" true; sleep 6; fast "$L2" true	# gone 6 s, back with a new connection: a second one
sleep 11
h=$(sub "$B/client/aabbcc000001/health" 1 3 | cut -d' ' -f2-)
jcheck "$h" "d['reconnects_24h']==2 and d['problem']=='weak_signal,reconnects'" && ok "weak signal and reconnections: $h" || ko "health problem: $h"
st=$(sub "$B/state" 1 12 | cut -d' ' -f2-)
jcheck "$st" "d.get('wifi_problems')==1" && ok "router: 1 device with a problem" || ko "wifi_problems: $st"
jcheck "$(cat "$W/status")" "d['health'][0]['problem']==3 and d['health'][0]['reconnects_24h']==2" && ok "status file for /pro/" || ko "status health: $(cat "$W/status")"
kill -TERM $DPID; wait $DPID 2>/dev/null
python3 - "$W/cfg/i29mqtt" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read(); i = s.index("config health")
open(p, "w").write(s[:i] + s[i:].replace("option enabled '1'", "option enabled '0'"))
PY
"$BIN" -n "$NET" -C "$W/cfg" -s "$W/status" > "$W/d6.log" 2>&1 & DPID=$!
sleep 2
cdisc=$(sub "homeassistant/device/${ID}_aabbcc000001/config" 1 3 | cut -d' ' -f2-)
jcheck "$cdisc" "d['components']['wifi_signal']=={'platform':'sensor'}" && ok "switched off: entities removed" || ko "health off: $cdisc"
v=$(mosquitto_sub -V mqttv5 -h 127.0.0.1 -p $PORT -u ha -P test-ha-pw -t "$B/client/aabbcc000001/health" --retained-only -W 2 -F '%p' 2>/dev/null)
[ -z "$v" ] && ok "switched off: retained health cleared" || ko "health still retained: $v"
kill -TERM $DPID; wait $DPID 2>/dev/null

echo "=== wrong password"
sed -i "s/test-i29-pw/wrong/" "$W/cfg/i29mqtt"
"$BIN" -n "$NET" -C "$W/cfg" -s "$W/status" > "$W/d3.log" 2>&1 & DPID=$!
sleep 2
grep -q '"state":"refused"' "$W/status" && ok "refused, reason: $(python3 -c "import json;print(json.load(open('$W/status'))['reason'])")" || ko "refused: $(cat "$W/status")"
kill -TERM $DPID; wait $DPID 2>/dev/null

echo "=== a broker that lets the i29 in and drops it at once"
sed -i "s/option port .*/option port '$((PORT + 1))'/" "$W/cfg/i29mqtt"
cat > "$W/drop.py" <<'PY'
import socket, sys, time
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("127.0.0.1", int(sys.argv[1]))); s.listen(5)
while True:
    c = s.accept()[0]; c.recv(4096); c.sendall(bytes([0x20, 3, 0, 0, 0])); print("in", flush=True); time.sleep(0.3); c.close()
PY
python3 "$W/drop.py" $((PORT + 1)) > "$W/drop.log" 2>&1 & DROP=$!
sleep 1
"$BIN" -n "$NET" -C "$W/cfg" -s "$W/status" > "$W/d7.log" 2>&1 & DPID=$!
sleep 25
kill -TERM $DPID $DROP; wait $DPID 2>/dev/null
n=$(grep -c in "$W/drop.log")
[ "$n" -ge 3 ] && [ "$n" -le 5 ] && ok "tries again after 2, 4, 8 s: $n times in 25 s" || ko "came back $n times in 25 s: $(cat "$W/d7.log" "$W/drop.log" | tail -5)"
sed -i "s/option port .*/option port '$PORT'/" "$W/cfg/i29mqtt"

echo "=== a broker that does not answer at all (machine off)"
# A listener whose queue is full: the kernel drops the next SYN, as a machine that is off would
sed -i "s/option port .*/option port '$((PORT + 2))'/" "$W/cfg/i29mqtt"
cat > "$W/mute.py" <<'PY'
import socket, sys, time
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("127.0.0.1", int(sys.argv[1]))); s.listen(0)
q = []
for _ in range(4):
    c = socket.socket(); c.setblocking(False); c.connect_ex(("127.0.0.1", int(sys.argv[1]))); q.append(c)
print("full", flush=True); time.sleep(60)
PY
python3 "$W/mute.py" $((PORT + 2)) > "$W/mute.log" 2>&1 & MUTE=$!
sleep 1
"$BIN" -n "$NET" -C "$W/cfg" -s "$W/status" > "$W/d8.log" 2>&1 & DPID=$!
sleep 5
grep -q '"state":"connecting","reason":"[^"]*timed out' "$W/status" && ok "said within 5 s: $(python3 -c "import json;print(json.load(open('$W/status'))['reason'])")" || ko "mute broker: $(cat "$W/status") $(cat "$W/mute.log")"
T0=$(date +%s); kill -TERM $DPID; wait $DPID 2>/dev/null; T1=$(date +%s)
[ $((T1 - T0)) -le 4 ] && ok "and a stop is obeyed ($((T1 - T0)) s)" || ko "stopped after $((T1 - T0)) s"
kill $MUTE 2>/dev/null
sed -i "s/option port .*/option port '$PORT'/" "$W/cfg/i29mqtt"

echo "=== off"
sed -i "s/option enabled '1'/option enabled '0'/" "$W/cfg/i29mqtt"
"$BIN" -n "$NET" -C "$W/cfg" -s "$W/status"; rc=$?
[ $rc = 0 ] && grep -q '"state":"off"' "$W/status" && ok "switched off: exits at once, nothing sent" || ko "off: rc $rc"

[ $fail = 0 ] && echo "mqttd_it: all passed" || { echo "--- daemon log"; tail -30 "$W/d.log"; echo "mqttd_it: FAILED"; }
exit $fail
