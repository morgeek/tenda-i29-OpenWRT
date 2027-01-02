#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# SNMP on the Linux 6.12 image (F7b): the mini-snmpd of OpenWrt 25.12 with files/etc/config/mini_snmpd and files/etc/init.d/mini_snmpd,
# started by procd, and read from two other machines: one behind a cable of the network "lan", one on the guest network. Off at the
# start, nothing without the good community, read only, "lan" only, and its settings in the backup and in what an upgrade keeps.
# In a throwaway container that installs the programs, then starts its own init (run_in_docker.sh):
#   C=$(docker run -d --privileged -v "$PWD:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh -c ". /src/tests/integration/snmp612_it.sh; prepare; exec /sbin/init")
#   docker exec "$C" sh /src/tests/integration/snmp612_it.sh run; docker rm -f "$C"
SRC=${I29_REPO_ROOT:-/src}
F=${SNMP_FILES:-$SRC/research/kernel-6.12/files/etc}	# SNMP_FILES: other files, to see the test fail on them
fail=0
ok() { echo "  ok   $*"; }
ko() { echo "  FAIL $*"; fail=1; }
up() { local i=0; while [ $i -lt "${LONG:-15}" ]; do eval "$1" && return 0; i=$((i + 1)); sleep 1; done; return 1; }

prepare() {
	mkdir -p /var/lock /tmp/apk-cache
	for try in 1 2 3 4; do
		if [ "$try" -eq 2 ]; then
			for r in /etc/apk/repositories /etc/apk/repositories.d/*.list; do
				[ -f "$r" ] && sed -i 's|https://downloads\.openwrt\.org|https://ftp.halifax.rwth-aachen.de/openwrt|g' "$r"
			done
		fi
		apk update >/dev/null 2>&1
		apk add --cache-dir /tmp/apk-cache mini_snmpd snmp-utils-nossl ip-full >/root/apk.log 2>&1 && break
		[ "$try" -lt 4 ] && sleep $((try * 5))
	done
	# As OpenWrt makes the image: files/ over the files of the packages, then each start script is enabled
	cp "$F/config/mini_snmpd" /etc/config/mini_snmpd
	cp "$F/init.d/mini_snmpd" /etc/init.d/mini_snmpd; chmod 755 /etc/init.d/mini_snmpd
	rm -f /etc/rc.d/*mini_snmpd; /etc/init.d/mini_snmpd enable
}
[ "${1:-}" = run ] || return 0

LONG=180 up 'command -v mini-snmpd >/dev/null && command -v snmpget >/dev/null && ubus -t 1 call network.interface.lan status 2>/dev/null | grep -q "\"up\": true"' ||
	{ tail -n 5 /root/apk.log; ko "OpenWrt has not started with the programs"; exit 1; }
running() { pidof mini-snmpd >/dev/null; }
settled() { local a b; a=$(pidof mini-snmpd); sleep 2; b=$(pidof mini-snmpd); [ "$a" = "$b" ]; }
set_() { uci set "mini_snmpd.default.$1=$2"; }
apply() { uci commit mini_snmpd; timeout 20 /etc/init.d/mini_snmpd reload; sleep 2; }

echo "=== two other machines"
# The socket of the container leaves the bridge: another container on the same network of Docker has 192.168.1.1 too, and would answer
uci -q delete network.@device[0].ports; uci set network.@device[0].bridge_empty=1; uci commit network; /etc/init.d/network reload; sleep 3
[ -e /sys/class/net/br-lan/brif/eth0 ] && ko "eth0 is still in br-lan"
/etc/init.d/firewall stop >/dev/null 2>&1; nft flush ruleset	# what keeps guests out must not be the firewall, which an access point may not have
ip netns add pc; ip link add pc0 type veth peer name cable; ip link set cable netns pc; ip link set pc0 master br-lan up
ip -n pc addr add 192.168.1.50/24 dev cable; ip -n pc link set cable up
ip link add br-guest type bridge; ip addr add 192.168.9.1/24 dev br-guest; ip link set br-guest up
ip netns add guest; ip link add gu0 type veth peer name cable; ip link set cable netns guest; ip link set gu0 master br-guest up
ip -n guest addr add 192.168.9.50/24 dev cable; ip -n guest link set cable up; ip -n guest route add default via 192.168.9.1
export MIBS=
snmp() { ip netns exec "$1" "snmp$2" -v 2c -t 1 -r 1 -Oqvn -c "$3" "$4" "$5" ${6:-} ${7:-} 2>&1; }	# MACHINE get|set|walk COMMUNITY ADDRESS OID
NAME=.1.3.6.1.2.1.1.5.0 DESCR=.1.3.6.1.2.1.1.1.0 IFDESCR=.1.3.6.1.2.1.2.2.1.2
up 'ip netns exec pc ping -c 1 -W 1 192.168.1.1 >/dev/null' && up 'ip netns exec guest ping -c 1 -W 1 192.168.9.1 >/dev/null' && ok "both reach the i29" || ko "no cable"

echo "=== a new i29"
[ -e /etc/rc.d/S98mini_snmpd ] && ! running && ! netstat -lnu | grep -q ':161 ' && ok "off: nothing listens, although its start script has run" || ko "it runs: $(pidof mini-snmpd)"
for c in "" public house; do
	set_ enabled 1; set_ community "$c"; apply
	running && ko "started with the community '$c'" || ok "on with the community '$c': it does not start"
done
logread | grep -q 'mini_snmpd: not started: choose a community' && ok "and the log says why" || ko "nothing in the log"

echo "=== on, with a community"
set_ community house-word_1; set_ location 'the "attic" \'; set_ enabled 1; apply
up running && settled && ok "it runs" || { ko "it does not stay up"; logread | grep snmp | tail -n 5; }
r=$(snmp pc get house-word_1 192.168.1.1 $NAME); [ "$r" = "\"$(uname -n)\"" ] && ok "another machine reads the name: $r" || ko "name: $r"
r=$(snmp pc get house-word_1 192.168.1.1 $DESCR); [ "$r" = '"i29 Pro"' ] && ok "the description of the settings" || ko "description: $r"
r=$(snmp pc get house-word_1 192.168.1.1 .1.3.6.1.2.1.1.6.0); [ "$r" = '"the attic "' ] && ok "a quote in the settings does no harm" || ko "location: $r"
r=$(snmp pc walk house-word_1 192.168.1.1 $IFDESCR | tr -d '"' | tr '\n' ' '); [ "$r" = "br-lan lan0 lan1 phy0-ap0 phy1-ap0 phy0-ap1 phy1-ap1 " ] && ok "the interfaces, in their order: $r" || ko "interfaces: $r"
a=$(snmp pc get house-word_1 192.168.1.1 .1.3.6.1.2.1.2.2.1.10.1); ip netns exec pc ping -c 3 -s 1400 192.168.1.1 >/dev/null; sleep 6
b=$(snmp pc get house-word_1 192.168.1.1 .1.3.6.1.2.1.2.2.1.10.1); [ "$((b - a))" -ge 4200 ] 2>/dev/null && ok "the traffic of br-lan is counted: $((b - a)) bytes more" || ko "counter: $a then $b"
for c in public house-word_2 ""; do
	r=$(snmp pc get "$c" 192.168.1.1 $NAME); case $r in *"$(uname -n)"*) ko "answered to '$c': $r" ;; *) ok "community '$c': nothing is given" ;; esac
done
r=$(ip netns exec pc snmpget -v 1 -t 1 -r 0 -Oqvn -c public 192.168.1.1 $NAME 2>&1); case $r in *"$(uname -n)"*) ko "v1: $r" ;; *) ok "nor in version 1" ;; esac
snmp pc set house-word_1 192.168.1.1 $NAME s hacked >/dev/null; r=$(snmp pc get house-word_1 192.168.1.1 $NAME); [ "$r" = "\"$(uname -n)\"" ] && ok "nothing can be written" || ko "after a write: $r"
for a in 192.168.9.1 192.168.1.1; do
	r=$(snmp guest get house-word_1 $a $NAME); case $r in *"$(uname -n)"*) ko "a guest reads it at $a" ;; *) ok "a guest gets nothing at $a" ;; esac
done
# It listens on TCP too, which snmpget of OpenWrt cannot ask: the request for the name, byte by byte
tcp() { { printf '\x30\x2c\x02\x01\x01\x04\x0chouse-word_1\xa0\x19\x02\x01\x01\x02\x01\x00\x02\x01\x00\x30\x0e\x30\x0c\x06\x08\x2b\x06\x01\x02\x01\x01\x05\x00\x05\x00'; sleep 2; } | timeout 10 ip netns exec "$1" nc -w 3 "$2" 161 2>/dev/null | grep -q "$(uname -n)"; }
tcp pc 192.168.1.1 && ok "the same over TCP" || ko "no answer over TCP"
for a in 192.168.9.1 192.168.1.1; do tcp guest $a && ko "a guest reads it at $a, over TCP" || ok "a guest gets nothing at $a over TCP"; done
r=$(sed -n 's/^Uid:[^0-9]*\([0-9]*\)[^0-9]*\([0-9]*\).*/\1 \2/p' "/proc/$(pidof mini-snmpd)/status"); [ "$r" = "1 1" ] && ok "it runs as daemon, without the rights of root" || ko "it runs as $r"
tr '\0' ' ' < "/proc/$(pidof mini-snmpd)/cmdline" | grep -q house-word && ko "the community is on the command line" || ok "the community is not in the list of processes"
[ "$(ls -l /var/etc/mini_snmpd.conf | cut -c1-10)" = -rw------- ] && ok "its file is for root alone" || ko "$(ls -l /var/etc/mini_snmpd.conf)"
echo "  memory: $(sed -n 's/^VmRSS:[^0-9]*//p' "/proc/$(pidof mini-snmpd)/status")"

echo "=== changes"
n=0; while [ $n -lt 12 ]; do n=$((n + 1)); uci add_list "mini_snmpd.default.interfaces=eth$n"; uci add_list "mini_snmpd.default.disks=/tmp/$n"; done; apply; up running
[ "$(snmp pc walk house-word_1 192.168.1.1 $IFDESCR | grep -c .)" = 8 ] && ok "19 interfaces and 14 disks in the settings: the first 8 and 4" || ko "too many interfaces: $(snmp pc walk house-word_1 192.168.1.1 $IFDESCR)"
p=$(pidof mini-snmpd); /etc/init.d/mini_snmpd reload; sleep 2
[ "$(pidof mini-snmpd)" = "$p" ] && ok "the same settings: it is left alone" || ko "started again for nothing"
set_ community house-word_3; apply; up running
r=$(snmp pc get house-word_3 192.168.1.1 $NAME); q=$(snmp pc get house-word_1 192.168.1.1 $NAME)
case "$r|$q" in "\"$(uname -n)\"|"*"$(uname -n)"*) ko "the old community still works" ;; "\"$(uname -n)\"|"*) ok "another community: the old one is refused at once" ;; *) ko "new community: $r" ;; esac
/etc/init.d/network restart; sleep 8; ip link set pc0 master br-lan up
up 'snmp pc get house-word_3 192.168.1.1 $NAME | grep -q "$(uname -n)"' && ok "it answers again after the network has started again" || ko "silent after a restart of the network: $(pidof mini-snmpd) $(logread | grep snmp | tail -n 3)"

echo "=== backup and upgrade"
sysupgrade -l | grep -qx /etc/config/mini_snmpd && ok "an upgrade keeps the settings" || ko "not in sysupgrade -l"
sh "$SRC/luci-app-i29-pro/usr/libexec/i29-cfgexport" > /tmp/b.tgz 2>/dev/null; rm -rf /tmp/back; mkdir /tmp/back; tar -xzf /tmp/b.tgz -C /tmp/back 2>/dev/null
grep -q house-word_3 /tmp/back/etc/config/mini_snmpd 2>/dev/null && ok "so does the backup of /pro/" || ko "not in the backup"

set_ enabled 0; apply
running && ko "still there once off" || ok "off: it stops"
[ "$(snmp pc get house-word_3 192.168.1.1 $NAME | grep -c "$(uname -n)")" = 0 ] && ok "and answers nobody" || ko "answers once off"

[ "$fail" = 0 ] && echo "All checks passed" || echo "SOME CHECKS FAILED"
exit "$fail"
