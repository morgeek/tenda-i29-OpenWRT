#!/bin/sh
# Guests of one band do not reach those of the other: /pro/ writes the guest networks, OpenWrt 25.12's netifd puts them in br-lan,
# and small network namespaces send real frames through the bridge. In a throwaway container (needs the network for apk):
#   docker run --rm --privileged -v "$PWD:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh /src/tests/integration/guests612_it.sh
# No radio: each Wi-Fi network is a pair of virtual cables, made by a wireless driver of this test. Not seen here: hostapd's own
# isolation inside one network (settings612_it.sh), and the Wi-Fi chip.
SRC=${I29_REPO_ROOT:-/src}
fail=0
ok() { echo "  ok   $*"; }
ko() { echo "  FAIL $*"; fail=1; }
mkdir -p /var/lock /var/run/ubus /var/state /tmp/log /lib/netifd/wireless /tmp/apk-cache
ok_apk=0
for try in 1 2 3 4; do
	if [ "$try" -eq 2 ]; then
		for r in /etc/apk/repositories /etc/apk/repositories.d/*.list; do
			[ -f "$r" ] && sed -i 's|https://downloads\.openwrt\.org|https://ftp.halifax.rwth-aachen.de/openwrt|g' "$r"
		done
	fi
	if { apk update && apk add --cache-dir /tmp/apk-cache wifi-scripts lua luci-lib-jsonc luci-lib-nixio ip-full nftables tc-tiny iperf3; } >/tmp/apk.log 2>&1; then
		ok_apk=1; break
	fi
	[ "$try" -lt 4 ] && sleep $((try * 5))
done
[ "$ok_apk" = 1 ] || { ko "apk: $(tail -n 2 /tmp/apk.log)"; exit 1; }
rm -rf /tmp/stage; sh "$SRC/research/kernel-6.12/pro/stage.sh" "$SRC" /tmp/stage >/dev/null && cp -a /tmp/stage/. /
# In a container this loop of netifd's scripts never sees the end of the file that lists the drivers
sed -i -e 's/while (!f.error()) {/for (let l = f.read("line"); length(l); l = f.read("line")) {/' -e 's/let data = trim(f.read("line"));/let data = trim(l);/' /lib/netifd/utils.uc
cat > /lib/netifd/wireless/fake.sh <<'S'
#!/bin/sh
. /lib/netifd/netifd-wireless.sh
init_wireless_driver "$@"
drv_fake_init_device_config() { :; }
drv_fake_init_iface_config() { :; }
drv_fake_cleanup() { :; }
drv_fake_init_vlan_config() { :; }
drv_fake_init_station_config() { :; }
add_net() {
	json_select config; json_get_vars ssid; json_select ..
	ip link del "$ssid" 2>/dev/null	# new at each start, as with a real driver
	ip link add "$ssid" type veth peer name "c-$ssid"; ip link set "$ssid" up
	wireless_add_vif "$1" "$ssid"
}
drv_fake_setup() { for_each_interface ap add_net; wireless_set_up; }
drv_fake_teardown() { :; }
add_driver fake
S
chmod +x /lib/netifd/wireless/fake.sh
printf "config interface loopback\n\toption device lo\n\toption proto static\n\toption ipaddr 127.0.0.1/8\n\nconfig device\n\toption name br-lan\n\toption type bridge\n\tlist ports lan0\n\nconfig interface lan\n\toption device br-lan\n\toption proto static\n\toption ipaddr 192.0.2.254/24\n" > /etc/config/network
: > /etc/config/wireless
for b in 0 1; do
	printf "config wifi-device radio%s\n\toption type fake\n\nconfig wifi-iface radio%s_0\n\toption device radio%s\n\toption mode ap\n\toption network lan\n\toption ssid home%s\n\n" $b $b $b $b >> /etc/config/wireless
done
ip link add lan0 type veth peer name c-lan0; ip link set lan0 up
printf '#!/bin/sh\nexit 0\n' > /sbin/wifi

echo "=== /pro/ makes a guest network on each band"
guest() { # BAND SSID ISOLATE
	R=$(echo "{\"band\":\"$1\",\"enabled\":true,\"ssid\":\"$2\",\"key\":\"guest-key-1\",\"isolate\":$3}" | lua /usr/libexec/rpcd/i29pro call configureGuestSsid 2>&1)
	case $R in *'"ok":true'*) ok "guest network on $1, isolation $3" ;; *) ko "$1: $R" ;; esac
	echo '{"action":"confirm"}' | lua /usr/libexec/rpcd/i29pro call configGuard >/dev/null 2>&1
}
guest 24g guest0 true; guest 5g guest1 true
for s in radio0_1 radio1_1; do uci -q get wireless.$s.network >/dev/null || uci set wireless.$s.network=lan; done; uci commit wireless

ubusd & sleep 1; netifd >/tmp/netifd.log 2>&1 & sleep 1
apply() {
	ubus call network reload; sleep 1; ubus call network.wireless down; sleep 1; ubus call network.wireless up; i=0
	while [ $i -lt 15 ] && ! { [ -e /sys/class/net/guest0/brport ] && [ -e /sys/class/net/guest1/brport ] && [ -e /sys/class/net/home0/brport ]; }; do sleep 1; i=$((i + 1)); done
	[ -e /sys/class/net/guest1/brport ] || { ko "netifd did not add the networks: $(tail -n 5 /tmp/netifd.log)"; exit 1; }
	n=1
	for p in lan0 home0 guest0 guest1; do	# the machine at the other end of each one
		if [ -e "/sys/class/net/c-$p" ]; then
			ip link set "c-$p" netns $p; ip -n $p addr add 192.0.2.$n/24 dev "c-$p"; ip -n $p link set "c-$p" up
		fi
		n=$((n + 1))
	done
	sleep 2
}
for p in lan0 home0 guest0 guest1; do ip netns add $p; done
apply
can() { ip netns exec "$1" ping -c 1 -W 1 "192.0.2.$2" >/dev/null 2>&1; }
yes() { can "$1" "$2" && ok "$3" || ko "NOT: $3"; }
no() { can "$1" "$2" && ko "NOT: $3" || ok "$3"; }

echo "=== frames through the bridge"
yes guest0 1 "a guest on 2.4 GHz reaches the cable"
yes guest1 1 "a guest on 5 GHz reaches the cable"
yes guest1 254 "and the i29"
no guest0 4 "a guest on 2.4 GHz does not reach one on 5 GHz"
no guest1 3 "nor the other way round"
yes home0 1 "the home network still reaches the cable"

echo "=== isolation off in /pro/"
guest 24g guest0 false; guest 5g guest1 false; apply
yes guest0 4 "guests see each other again, from one band to the other"

echo "=== speed limits (W32): the real rules, on frames grouped by the kernel as on the i29"
rate() { # SECTION DOWN UP DEV_DOWN DEV_UP, kb/s
	R=$(echo "{\"section\":\"$1\",\"down_kbps\":$2,\"up_kbps\":$3,\"dev_down_kbps\":$4,\"dev_up_kbps\":$5}" | lua /usr/libexec/rpcd/i29pro call setQosConfig 2>&1)
	case $R in *'"ok":true'*) ok "limits of $1: $2 $3 $4 $5" ;; *) ko "limits of $1: $2 $3 $4 $5: $R" ;; esac
}
speed() { ip netns exec "$1" iperf3 -c 192.0.2.1 -t 3 -O 1 -f k $2 2>&1 | awk '/receiver/ { print int($7) }'; }	# kb/s; $2 = -R: downwards
near() { [ "${1:-0}" -gt $(($2 * 6 / 10)) ] && [ "$1" -lt $(($2 * 12 / 10)) ] && ok "$3: $1 kb/s for $2" || ko "$3: ${1:-nothing} kb/s for $2"; }
free() { [ "${1:-0}" -gt 100000 ] && ok "$2: $1 kb/s" || ko "$2: ${1:-nothing} kb/s"; }
ip netns exec lan0 iperf3 -s -D
free "$(speed guest0)" "no limit at the start"
rate radio0_1 0 0 4000 8000
near "$(speed guest0)" 8000 "a guest sends"; near "$(speed guest0 -R)" 4000 "a guest receives"
free "$(speed home0 -R)" "the main network of the band keeps its speed"
nft list table netdev i29_rates | grep -q 'br-lan\|lan0' && ko "rules on the bridge or on a socket" || ok "no rule on the bridge nor on a socket: the switch goes on by itself"
# Two devices of one network: each has its own limit; the limit of the network upwards holds them together
ip -n guest0 link add d2 link c-guest0 type macvlan mode bridge; ip netns add second; ip -n guest0 link set d2 netns second
ip -n second addr add 192.0.2.9/24 dev d2; ip -n second link set d2 up
ip netns exec lan0 iperf3 -s -D -p 5202
two() { ip netns exec second iperf3 -c 192.0.2.1 -p 5202 -t 3 -O 1 -f k $1 2>&1 | awk '/receiver/ { print int($7) }' > /tmp/second & A=$(speed guest0 $1); wait $!; B=$(cat /tmp/second); }
two; near "$A" 8000 "two guests send, the first"; near "$B" 8000 "and the second"
two -R; near "$A" 4000 "two guests receive, the first"; near "$B" 4000 "and the second"
rate radio0_1 0 8000 0 0; two; near $((${A:-0} + ${B:-0})) 8000 "a limit for the whole network, both send"
# Ignore live packet/byte counters so background IPv6 traffic does not mimic rewritten handles.
nft_handles() { nft -a list table netdev "$1" | sed 's/packets [0-9]* bytes [0-9]*//g'; }
H1=$(nft_handles i29_rates); lua /usr/libexec/rpcd/i29pro --reapply >/dev/null 2>&1
[ "$H1" = "$(nft_handles i29_rates)" ] && ok "--reapply leaves good limits alone" || ko "--reapply wrote good limits again"
nft delete table netdev i29_rates; lua /usr/libexec/rpcd/i29pro --reapply >/dev/null 2>&1
near "$(speed guest0)" 8000 "rules lost, then --reapply"
apply; lua /usr/libexec/rpcd/i29pro --reapply >/dev/null 2>&1
near "$(speed guest0)" 8000 "the Wi-Fi started again: the limit is back"
if tc qdisc add dev lan0 root cake 2>/dev/null; then
	tc qdisc del dev lan0 root
	rate radio0_1 6000 0 0 0; near "$(speed guest0 -R)" 6000 "a limit for the whole network, downwards (cake)"
	tc qdisc del dev guest0 root; lua /usr/libexec/rpcd/i29pro --reapply >/dev/null 2>&1; tc qdisc show dev guest0 | grep -q 'cake.*bandwidth 6Mbit' && ok "--reapply puts cake back" || ko "cake is not back"
else
	echo "  skipped: this kernel has no cake"
fi
rate radio0_1 0 0 0 0; free "$(speed guest0)" "0 takes the limits away"
nft list table netdev i29_rates >/dev/null 2>&1 && ko "the table stays" || ok "and the table"
killall iperf3; ip netns del second

echo "=== a guest network from before this option, after an upgrade"
uci set wireless.radio0_1.isolate=1; uci set wireless.radio1_1.isolate=1
uci -q delete wireless.radio0_1.bridge_isolate; uci set wireless.radio1_1.bridge_isolate=0; uci commit wireless
sh "$SRC/research/kernel-6.12/files/etc/uci-defaults/96-i29-guest-isolation"
[ "$(uci -q get wireless.radio0_1.bridge_isolate)" = 1 ] && ok "the option is added" || ko "not added"
[ "$(uci -q get wireless.radio1_1.bridge_isolate)" = 0 ] && ok "a choice already written stays" || ko "choice lost"
uci -q get wireless.radio0_0.bridge_isolate >/dev/null && ko "home network changed" || ok "the home network is left alone"

echo "=== guest LAN isolation in nftables (F2 / T207 / T211 / T213)"
if nft add table bridge i29_probe >/dev/null 2>&1; then
	nft delete table bridge i29_probe >/dev/null 2>&1
	guest_lan() { # BAND SSID BLOCK_LAN ALLOW
		R=$(echo "{\"band\":\"$1\",\"enabled\":true,\"ssid\":\"$2\",\"key\":\"guest-key-1\",\"isolate\":false,\"block_lan\":$3,\"allow_hosts\":\"$4\"}" | lua /usr/libexec/rpcd/i29pro call configureGuestSsid 2>&1)
		case $R in *'"ok":true'*) ok "guest $1 block_lan=$3" ;; *) ko "guest $1 block_lan=$3: $R" ;; esac
		echo '{"action":"confirm"}' | lua /usr/libexec/rpcd/i29pro call configGuard >/dev/null 2>&1
	}
	# Give every namespace an RFC1918 IPv4, an IPv6 ULA, and a public IPv4 pair on lan0/guest0
	ip -4 addr add 192.168.10.254/24 dev br-lan
	ip -6 addr add fd00:29::254/64 dev br-lan nodad
	n=1
	for p in lan0 home0 guest0 guest1; do
		ip -n "$p" addr add "192.168.10.${n}0/24" dev "c-$p"
		ip -n "$p" -6 addr add "fd00:29::${n}0/64" dev "c-$p" nodad
		n=$((n + 1))
	done
	# The address that the i29 always has (hotplug.d/iface/30-i29-addresses), and a machine that chose one beside it
	ip -4 addr add 169.254.29.29/16 dev br-lan
	ip -n guest0 addr add 169.254.1.2/16 dev c-guest0
	ip -n guest1 addr add 169.254.1.3/16 dev c-guest1
	ip -n lan0 addr add 203.0.113.1/24 dev c-lan0
	ip -n guest0 addr add 203.0.113.2/24 dev c-guest0
	can4() { ip netns exec "$1" ping -c 1 -W 1 "$2" >/dev/null 2>&1; }
	can6() { ip netns exec "$1" ping -6 -c 1 -W 1 "$2" >/dev/null 2>&1; }
	yes4() { can4 "$1" "$2" && ok "$3" || ko "NOT: $3"; }
	no4()  { can4 "$1" "$2" && ko "NOT: $3" || ok "$3"; }
	yes6() { can6 "$1" "$2" && ok "$3" || ko "NOT: $3"; }
	no6()  { can6 "$1" "$2" && ko "NOT: $3" || ok "$3"; }

	guest_lan 24g guest0 true 192.168.10.10
	guest_lan 5g  guest1 true 192.168.10.10
	nft list table netdev i29_guest_iso | grep -q 'guest0' && nft list table netdev i29_guest_iso | grep -q 'guest1' && ok "nft netdev table uses live guest interfaces (guest0, guest1)" || ko "nft netdev: $(nft list table netdev i29_guest_iso 2>&1)"
	nft list table bridge i29_guest_iso >/dev/null 2>&1 && ko "bridge table should not exist (keeps br-lan clean)" || ok "no bridge table on br-lan"
	nft list chain netdev i29_guest_iso in_guest0 | grep -q 'dport 53 accept' && nft list chain netdev i29_guest_iso in_guest0 | grep -q 'ether type ip6' && nft list chain netdev i29_guest_iso in_guest0 | grep -q '0x888e accept' && ok "netdev ingress allows EAPOL/DNS and drops IPv6" || ko "ingress chain: $(nft list chain netdev i29_guest_iso in_guest0 2>&1)"

	yes4 guest0 192.168.10.10 "guest 2.4 GHz reaches allowlisted HA/MQTT host (IPv4)"
	yes4 guest1 192.168.10.10 "guest 5 GHz reaches allowlisted HA/MQTT host (IPv4)"
	yes4 lan0   192.168.10.30 "allowlisted HA/MQTT host reaches guest (IPv4)"
	yes4 guest0 203.0.113.1   "guest reaches non-RFC1918 Internet address (IPv4)"
	no4  guest0 192.168.10.20 "guest 2.4 GHz blocked from other LAN host (IPv4)"
	no4  guest1 192.168.10.20 "guest 5 GHz blocked from other LAN host (IPv4)"
	no4  guest0 192.168.10.40 "guest 2.4 GHz blocked from guest 5 GHz (RFC1918)"
	no4  guest0 192.168.10.254 "guest blocked from i29 admin IP (input)"
	no4  guest0 169.254.29.29 "guest 2.4 GHz blocked from the link-local address of the i29"
	no4  guest1 169.254.29.29 "guest 5 GHz blocked from the link-local address of the i29"
	no6  guest0 fd00:29::10   "guest 2.4 GHz blocked from HA/MQTT host (IPv6)"
	no6  guest0 fd00:29::20   "guest 2.4 GHz blocked from other LAN host (IPv6)"
	no6  guest1 fd00:29::254  "guest 5 GHz blocked from i29 admin IP (IPv6)"
	yes4 home0  192.168.10.10 "home network reaches HA/MQTT host (IPv4)"
	yes6 home0  fd00:29::10   "home network reaches HA/MQTT host (IPv6)"

	# Simulate reboot / firewall reload wiping in-memory nftables, then reapply as 30-i29-reapply / health-guard do
	nft delete table netdev i29_guest_iso
	lua /usr/libexec/rpcd/i29pro --reapply >/dev/null 2>&1
	nft list table netdev i29_guest_iso | grep -q 'guest0' && ok "--reapply restores i29_guest_iso after wipe" || ko "--reapply did not restore table"
	yes4 guest0 192.168.10.10 "after --reapply: guest still reaches allowlisted host"
	no4  guest0 192.168.10.20 "after --reapply: guest still blocked from LAN (IPv4)"
	no6  guest0 fd00:29::20   "after --reapply: guest still blocked from LAN (IPv6)"

	# What Linux 6.12 leaves after a Wi-Fi reload: the table is there, and nothing is hooked on the interface
	nft delete table netdev i29_guest_iso; nft add table netdev i29_guest_iso
	yes4 guest0 192.168.10.20 "an empty table blocks nothing"
	yes4 guest0 169.254.29.29 "nor the link-local address of the i29"
	lua /usr/libexec/rpcd/i29pro --reapply >/dev/null 2>&1
	no4  guest0 192.168.10.20 "--reapply: an empty table is filled again (2.4 GHz)"
	no4  guest1 192.168.10.20 "--reapply: an empty table is filled again (5 GHz)"
	nft delete chain netdev i29_guest_iso in_guest1
	lua /usr/libexec/rpcd/i29pro --reapply >/dev/null 2>&1
	no4  guest1 192.168.10.20 "--reapply: rules missing on one band only come back"
	H1=$(nft_handles i29_guest_iso); lua /usr/libexec/rpcd/i29pro --reapply >/dev/null 2>&1
	[ "$H1" = "$(nft_handles i29_guest_iso)" ] && ok "--reapply leaves good rules alone" || ko "--reapply wrote good rules again"

	# A new interface (boot, Wi-Fi reload): the rules are there when the hotplug script returns, not 10 s later with the rest
	nft delete table netdev i29_guest_iso
	sed 's/sleep 10;/sleep 600;/' "$SRC/research/kernel-6.12/files/etc/hotplug.d/net/30-i29-reapply" > /tmp/30-i29-reapply
	grep -q 'sleep 600;' /tmp/30-i29-reapply || ko "30-i29-reapply: the wait that this test makes longer is gone"
	ACTION=add INTERFACE=eth0 sh /tmp/30-i29-reapply
	nft list table netdev i29_guest_iso >/dev/null 2>&1 && ko "hotplug: rules written for an interface that is not Wi-Fi" || ok "hotplug: another interface changes nothing"
	ACTION=add INTERFACE=phy0-ap1 sh /tmp/30-i29-reapply
	no4  guest0 192.168.10.20 "hotplug: 2.4 GHz blocked at once"
	no4  guest1 192.168.10.20 "hotplug: 5 GHz blocked at once"
	ls /tmp/lua_* /tmp/i29_guest_iso.nft >/dev/null 2>&1 && ko "a temporary file of the rules stays in /tmp" || ok "no temporary file left"

	# Disable isolation: table removed and LAN reachable again
	guest_lan 24g guest0 false ''
	guest_lan 5g  guest1 false ''
	nft list table netdev i29_guest_iso >/dev/null 2>&1 && ko "table left behind after disabling" || ok "table removed when isolation disabled"
	yes4 guest0 192.168.10.20 "after disabling: guest reaches LAN again"

	# IoT local-only mode: allows RFC1918/LAN, blocks public Internet destinations
	R=$(echo '{"band":"24g","enabled":true,"ssid":"IoT-Local","key":"guest-key-1","isolate":false,"block_lan":false,"local_only":true}' | lua /usr/libexec/rpcd/i29pro call configureGuestSsid 2>&1)
	case $R in *'"ok":true'*) ok "guest 24g local_only=true" ;; *) ko "guest 24g local_only=true: $R" ;; esac
	nft list chain netdev i29_guest_iso in_guest0 | grep -q 'ip daddr !=' && ok "ingress chain drops non-RFC1918 IPv4" || ko "missing IPv4 public drop"
	# Both block_lan and local_only: public drops must come BEFORE port 53 accept (no public DNS leak)
	R=$(echo '{"band":"24g","enabled":true,"ssid":"IoT-Local","key":"guest-key-1","isolate":false,"block_lan":true,"local_only":true}' | lua /usr/libexec/rpcd/i29pro call configureGuestSsid 2>&1)
	case $R in *'"ok":true'*) ok "guest 24g block_lan=true + local_only=true" ;; *) ko "guest 24g block_lan+local_only: $R" ;; esac
	DROP_LN=$(nft list chain netdev i29_guest_iso in_guest0 | grep -n 'ip daddr !=' | head -n 1 | cut -d: -f1)
	DNS_LN=$(nft list chain netdev i29_guest_iso in_guest0 | grep -n 'dport 53 accept' | head -n 1 | cut -d: -f1)
	[ -n "$DROP_LN" ] && [ -n "$DNS_LN" ] && [ "$DROP_LN" -lt "$DNS_LN" ] && ok "local_only drop precedes DNS accept" || ko "rule order: drop=$DROP_LN dns=$DNS_LN"
	no4  guest0 203.0.113.1   "block_lan+local_only: public IPv4 blocked"
	no4  guest0 192.168.10.20 "block_lan+local_only: other LAN host still blocked"
	nft delete table netdev i29_guest_iso
	lua /usr/libexec/rpcd/i29pro --reapply >/dev/null 2>&1
	nft list chain netdev i29_guest_iso in_guest0 | grep -q 'ip daddr !=' && ok "--reapply restores local_only after wipe" || ko "--reapply did not restore local_only"
	R=$(echo '{"band":"24g","enabled":true,"ssid":"IoT-Local","key":"guest-key-1","isolate":false,"block_lan":false,"local_only":false}' | lua /usr/libexec/rpcd/i29pro call configureGuestSsid 2>&1)
	case $R in *'"ok":true'*) ok "guest 24g local_only=false" ;; *) ko "guest 24g local_only=false: $R" ;; esac
	nft list table netdev i29_guest_iso >/dev/null 2>&1 && ko "table left behind after disabling local_only" || ok "table removed when local_only disabled"
else
	ko "nftables bridge table not supported by this kernel"
fi

[ "$fail" = 0 ] && echo "guest networks PASSED" || { echo "guest networks FAILED"; exit 1; }
