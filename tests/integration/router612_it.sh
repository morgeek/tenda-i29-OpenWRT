#!/bin/bash
# Router mode of /pro/ for real (F12): a box, the i29 and a computer, each with its own network stack, on OpenWrt 25.12 with
# its own netifd, dnsmasq, odhcpd and fw4. /pro/ changes the mode; the computer then has to get an address, resolve a name and
# reach "the Internet", and nobody on the side of the box may come in.
#   docker run --rm --privileged -v "$PWD:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh -c "apk update; apk add bash; bash /src/tests/integration/router612_it.sh"
# No radio and no switch here: this is the configuration, the services and the firewall, not the speed. PPPoE needs a kernel that has it.
fail=0
ok() { echo "  ok   $*"; }
ko() { echo "  FAIL $*"; fail=1; }
SRC=${I29_REPO_ROOT:-/src}
PLUGIN=/usr/libexec/rpcd/i29pro
K=$SRC/research/kernel-6.12

echo "=== OpenWrt 25.12, its services, and three network stacks"
mkdir -p /var/lock /var/run/ubus /tmp/log /tmp/resolv.conf.d /tmp/apk-cache /tmp/sysinfo
n=0; until apk add --cache-dir /tmp/apk-cache lua luci-lib-jsonc luci-lib-nixio ip-full wifi-scripts odhcpd-ipv6only odhcp6c ppp-mod-pppoe rp-pppoe-server >/tmp/apk.log 2>&1; do
	n=$((n + 1)); [ $n -lt 5 ] || { ko "apk: $(tail -3 /tmp/apk.log)"; exit 1; }; sleep 5; apk update >/dev/null 2>&1
done
rm -rf /tmp/stage; sh "$K/pro/stage.sh" "$SRC" /tmp/stage && cp -a /tmp/stage/. /
for f in i29-mode i29-wifi-reload; do cp "$K/files/usr/sbin/$f" /usr/sbin/; chmod 755 /usr/sbin/$f; done
echo tenda,i29-guard > /tmp/sysinfo/board_name
rm -f /sbin/ujail	# not in the image either, and it cannot work in a container
[ -s /etc/config/system ] || printf "config system\n\toption hostname 'i29'\n\toption timezone 'UTC'\n" > /etc/config/system
cat > /etc/config/network <<'EOF'
config interface 'loopback'
	option device 'lo'
	option proto 'static'
	list ipaddr '127.0.0.1/8'

config globals 'globals'
	option ula_prefix 'fd29:29:29::/48'

config device
	option name 'br-lan'
	option type 'bridge'
	list ports 'lan0'
	list ports 'lan1'

config interface 'lan'
	option device 'br-lan'
	option proto 'dhcp'
EOF
sh "$K/files/etc/uci-defaults/91-i29-access-point"
: > /etc/config/wireless
ip netns add box; ip netns add pc
ip link add lan0 type veth peer name box0; ip link set box0 netns box
ip link add lan1 type veth peer name pc0; ip link set pc0 netns pc
inbox() { ip netns exec box "$@"; }
inpc() { ip netns exec pc "$@"; }
for ns in box pc; do ip netns exec $ns ip link set lo up; done
inbox ip addr add 192.168.1.1/24 dev box0; inbox ip link set box0 up; inpc ip link set pc0 up
# "The Internet": an address and a name that only the box knows. Not one of the ranges for documentation: dnsmasq takes them for private ones
inbox ip addr add 1.2.3.4/32 dev lo
inbox dnsmasq --no-daemon --conf-file=/dev/null --port=53 --interface=box0 --bind-interfaces --dhcp-range=192.168.1.100,192.168.1.150,1h \
	--address=/www.example.net/1.2.3.4 --dhcp-leasefile=/tmp/box.leases --no-resolv --no-hosts >/tmp/box.log 2>&1 &
mkdir -p /tmp/web /tmp/cgi/cgi-bin; printf '#!/bin/sh\necho "Content-Type: text/plain"; echo; echo "seen from $REMOTE_ADDR"\n' > /tmp/cgi/cgi-bin/who; chmod 755 /tmp/cgi/cgi-bin/who
inbox uhttpd -f -p 1.2.3.4:80 -h /tmp/cgi -x /cgi-bin >/dev/null 2>&1 &

/sbin/ubusd & sleep 1
/sbin/procd >/tmp/procd.log 2>&1 &	# not process 1: it only keeps the services
sleep 1
/sbin/netifd >/tmp/netifd.log 2>&1 &
sleep 2
for s in firewall dnsmasq; do /etc/init.d/$s enable; /etc/init.d/$s start >/dev/null 2>&1; done
uhttpd -f -p 0.0.0.0:80 -h /www -x /cgi-bin >/dev/null 2>&1 &

R=""
call() { R=$(echo "$2" | lua $PLUGIN call "$1" 2>&1); }
good() { case $R in *'"ok":true'*) ok "$1" ;; *) ko "$1: $R" ;; esac; }
refuses() { case $R in *'"ok":false'*) case $R in *"$2"*) ok "$1"; return ;; esac ;; esac; ko "$1: $R"; }
wait_for() { i=0; while [ $i -lt "$1" ]; do eval "$2" && return 0; sleep 1; i=$((i + 1)); done; return 1; }
addr() { ip -4 -o addr show "$1" 2>/dev/null | sed -n 's/.* inet \([0-9.]*\)[ \/].*/\1/p' | grep -v '^169\.254\.' | head -1; }
# The computer asks for an address, as after its cable was plugged in. Its script keeps what the server said
cat > /tmp/pc.sh <<'EOF'
#!/bin/sh
case $1 in bound|renew)
	ip addr flush dev $interface scope global; ip addr add $ip/${mask:-24} dev $interface
	ip route replace default via ${router%% *}; echo "ip=$ip router=$router dns=$dns" > /tmp/pc.lease ;;
esac
EOF
chmod 755 /tmp/pc.sh
plug_pc() { rm -f /tmp/pc.lease; inpc udhcpc -i pc0 -n -q -t 8 -T 1 -s /tmp/pc.sh >/tmp/pc.log 2>&1; cat /tmp/pc.lease 2>/dev/null; }
get() { ip netns exec "$1" wget -q -T 4 -O - "$2" 2>/dev/null; }

echo "=== access point: one network, the one of the box"
wait_for 15 '[ -n "$(addr br-lan)" ]'
case $(addr br-lan) in 192.168.1.*) ok "the i29 has an address from the box" ;; *) ko "no address: $(ip addr show br-lan)" ;; esac
L=$(plug_pc); case $L in "ip=192.168.1."*" router=192.168.1.1 "*) ok "the computer too, through the bridge ($L)" ;; *) ko "the computer: $L" ;; esac
PC_AP=$(get pc http://1.2.3.4/cgi-bin/who); case $PC_AP in "seen from 192.168.1."*) ok "it reaches the Internet with its own address" ;; *) ko "no Internet: $PC_AP" ;; esac
AP_NET=$(uci export network)
backup() { call createBackup '{}'; echo "$R" | lua -e 'print(require"luci.jsonc".parse(io.read("*a")).b64)'; }
AP_BK=$(backup)
call getNetworkOverview '{}'; GP=$(echo "$R" | jsonfilter -e '@.device_mode.gateway_port')
# The table of the bridge is read as the i29 writes it, in big endian: the ports and the addresses are bytes, the same here
[ "$GP" = lan0 ] && ok "the box is seen behind LAN0" || ko "socket of the box: $GP"

echo "=== router behind the box"
call setDeviceMode '{"mode":"router","wan_port":"lan1","wan_proto":"dhcp","lan_ip":"192.168.10.1"}'; refuses "the wrong socket: two DHCP servers on the network of the box" gateway_side
call setDeviceMode '{"mode":"router","wan_port":"lan0","wan_proto":"dhcp","lan_ip":"192.168.1.1"}'; refuses "the network of the box a second time" same_subnet
call setDeviceMode '{"mode":"router","wan_port":"lan0","wan_proto":"dhcp","lan_ip":"192.168.10.1","lan_mask":"255.255.255.0","dhcp_start":50,"dhcp_limit":20}'; good "the page changes the mode"
wait_for 30 '[ -n "$(addr lan0)" ] && [ "$(addr br-lan)" = 192.168.10.1 ] && grep -q "^router" /tmp/i29_mode.now 2>/dev/null'
case "$(addr lan0) $(addr br-lan)" in "192.168.1."*" 192.168.10.1") ok "an address on each side" ;; *) ko "addresses: $(ip -4 -o addr)" ;; esac
sleep 2
L=$(plug_pc); case $L in "ip=192.168.10."*" router=192.168.10.1 dns=192.168.10.1"*) ok "the i29 gives the computer its address ($L)" ;; *) ko "the computer: $L; $(cat /tmp/pc.log; ls /var/etc 2>&1; ps w | grep dnsmasq)" ;; esac
W=$(get pc http://1.2.3.4/cgi-bin/who); [ "$W" = "seen from $(addr lan0)" ] && ok "the computer reaches the Internet, behind the address of the i29" || ko "NAT: $W ($(nft list ruleset 2>&1 | grep -c masquerade) masquerade)"
inpc nslookup www.example.net 192.168.10.1 2>/dev/null | grep -q 1.2.3.4 && ok "the i29 answers it for names" || ko "names: $(inpc nslookup www.example.net 192.168.10.1 2>&1)"
[ -n "$(get pc http://192.168.10.1/pro/)" ] && ok "the page answers on its own network" || ko "no page for the computer"
inbox ip route add 192.168.10.0/24 via "$(addr lan0)"
[ -z "$(get box "http://$(addr lan0)/pro/")" ] && ok "and not on the side of the box" || ko "the page is open to the box"
inpc uhttpd -f -p 80 -h /tmp/cgi -x /cgi-bin >/dev/null 2>&1 &
sleep 1; PC=$(echo "$L" | sed 's/ip=\([0-9.]*\) .*/\1/')
[ "$(get pc "http://$PC/cgi-bin/who")" = "seen from $PC" ] && [ -z "$(get box "http://$PC/cgi-bin/who")" ] && ok "the box cannot reach the computer" || ko "the computer is open to the box"
wait_for 20 'inpc ip -6 addr show dev pc0 | grep -q "fd29:29:29:"' && ok "IPv6 is announced on the network of the i29" || ko "no IPv6: $(inpc ip -6 addr show dev pc0) $(ps w | grep odhcpd)"
echo '{"action":"confirm"}' | lua $PLUGIN call configGuard >/dev/null 2>&1

echo "=== a door opened by hand: a port forward, then the page for the box"
call managePortForward "{\"action\":\"add\",\"name\":\"web\",\"proto\":\"tcp\",\"src_dport\":8080,\"dest_ip\":\"$PC\",\"dest_port\":80}"; good "a port forward"
wait_for 15 '[ -n "$(get box "http://$(addr lan0):8080/cgi-bin/who")" ]' && ok "it leads to the computer" || ko "port forward: $(nft list chain inet fw4 dstnat 2>&1)"
MAC=$(inpc cat /sys/class/net/pc0/address)
call manageDhcpLease "{\"action\":\"add\",\"name\":\"desk\",\"mac\":\"$MAC\",\"ip\":\"192.168.10.77\"}"; good "an address reserved for the computer"
sleep 3; L=$(plug_pc); case $L in "ip=192.168.10.77 "*) ok "it gets that one" ;; *) ko "reserved address: $L" ;; esac
call setDeviceMode '{"mode":"router","wan_port":"lan0","wan_proto":"dhcp","lan_ip":"192.168.10.1","lan_mask":"255.255.255.0","dhcp_start":50,"dhcp_limit":20,"wan_admin":true}'; good "the page for the side of the box, asked for"
wait_for 20 '[ -n "$(get box "http://$(addr lan0)/pro/")" ]' && ok "it answers there" || ko "still closed"
echo '{"action":"confirm"}' | lua $PLUGIN call configGuard >/dev/null 2>&1

echo "=== and back"
call setDeviceMode '{"mode":"ap","lan_proto":"dhcp"}'; good "an access point again"
wait_for 30 'case $(addr br-lan) in 192.168.1.*) grep -q "^ap" /tmp/i29_mode.now ;; *) false ;; esac'
L=$(plug_pc); case $L in "ip=192.168.1."*" router=192.168.1.1 "*) ok "the computer has an address of the box again" ;; *) ko "the computer: $L" ;; esac
pidof odhcpd >/dev/null && ko "odhcpd still runs on an access point" || ok "no IPv6 announcement left"
[ "$(uci export network)" = "$AP_NET" ] && ok "the settings of the network are those of before, to the letter" || { ko "not the same"; diff <(echo "$AP_NET") <(uci export network); }
call configGuard '{"action":"rollback"}'; good "nobody confirms: the router comes back"
wait_for 40 '[ "$(addr br-lan)" = 192.168.10.1 ] && grep -q "^router" /tmp/i29_mode.now && pidof odhcpd >/dev/null'
L=$(plug_pc); case $L in "ip=192.168.10."*) ok "with its DHCP server and odhcpd" ;; *) ko "after the way back: $L $(ps w | grep -c odhcpd)" ;; esac
[ -n "$(get pc http://1.2.3.4/cgi-bin/who)" ] && ok "and the Internet" || ko "no Internet after the way back"

echo "=== at boot: what an upgrade has switched off comes back on a router, and an access point is left alone"
for s in odhcpd dnsmasq; do /etc/init.d/$s disable; /etc/init.d/$s stop; done; rm -f /etc/sysctl.d/98-i29-conntrack.conf; sleep 1
/usr/sbin/i29-mode services boot; sleep 2
/etc/init.d/dnsmasq enabled && /etc/init.d/odhcpd enabled && pidof odhcpd >/dev/null && grep -q 8192 /etc/sysctl.d/98-i29-conntrack.conf && ok "the services of the router start" || ko "at boot: $(ps w | grep 'odhcpd\|dnsmasq')"
L=$(plug_pc); case $L in "ip=192.168.10."*) ok "the computer gets its address" ;; *) ko "after the boot: $L" ;; esac
call setDeviceMode '{"mode":"ap","lan_proto":"dhcp"}'; wait_for 30 'grep -q "^ap" /tmp/i29_mode.now && ! pidof odhcpd >/dev/null'
echo '{"action":"confirm"}' | lua $PLUGIN call configGuard >/dev/null 2>&1
/etc/init.d/dnsmasq disable; /usr/sbin/i29-mode services boot; sleep 1
/etc/init.d/odhcpd enabled || pidof odhcpd >/dev/null || /etc/init.d/dnsmasq enabled && ko "at the boot of an access point something was switched on" || ok "nothing is switched on for an access point"
/etc/init.d/odhcpd enable; /usr/sbin/i29-mode services boot
/etc/init.d/odhcpd enabled && ok "what somebody has switched on there stays" || ko "an access point that never was a router lost its odhcpd"
echo 'net.netfilter.nf_conntrack_max=8192' > /etc/sysctl.d/98-i29-conntrack.conf; /usr/sbin/i29-mode services boot
/etc/init.d/odhcpd enabled || [ -e /etc/sysctl.d/98-i29-conntrack.conf ] && ko "the services of the router stay after a power cut" || ok "a router that the power cut has undone: its services go"

echo "=== a backup of the other mode (F12)"
call setDeviceMode '{"mode":"router","wan_port":"lan0","wan_proto":"dhcp","lan_ip":"192.168.10.1","lan_mask":"255.255.255.0","dhcp_start":50,"dhcp_limit":20}'; good "a router"
wait_for 40 '[ "$(addr br-lan)" = 192.168.10.1 ] && grep -q "^router" /tmp/i29_mode.now && pidof odhcpd >/dev/null'
echo '{"action":"confirm"}' | lua $PLUGIN call configGuard >/dev/null 2>&1
RT_BK=$(backup)
call restoreBackup "{\"b64\":\"$AP_BK\"}"; good "the backup of the access point, on the router"
wait_for 60 'case $(addr br-lan) in 192.168.1.*) grep -q "^ap" /tmp/i29_mode.now ;; *) false ;; esac'; sleep 2
L=$(plug_pc); case $L in "ip=192.168.1."*" router=192.168.1.1 "*) pidof odhcpd >/dev/null && ko "odhcpd still runs" || ok "an access point: the box gives the addresses, the i29 none" ;; *) ko "restored: $L; $(cat /tmp/i29_mode.now)" ;; esac
echo '{"action":"confirm"}' | lua $PLUGIN call configGuard >/dev/null 2>&1
call restoreBackup "{\"b64\":\"$RT_BK\"}"; good "the backup of the router, on the access point"
wait_for 60 '[ "$(addr br-lan)" = 192.168.10.1 ] && grep -q "^router" /tmp/i29_mode.now && pidof odhcpd >/dev/null'; sleep 2
L=$(plug_pc); case $L in "ip=192.168.10."*) pidof odhcpd >/dev/null && ok "a router: the i29 gives the addresses" || ko "no odhcpd" ;; *) ko "restored: $L; $(cat /tmp/i29_mode.now)" ;; esac
echo '{"action":"confirm"}' | lua $PLUGIN call configGuard >/dev/null 2>&1
rm -f /etc/i29pro_modes/ap	# an i29 that was made a router before this file existed
call setDeviceMode '{"mode":"ap","lan_proto":"dhcp"}'; good "an access point again, without its file"
wait_for 40 'case $(addr br-lan) in 192.168.1.*) grep -q "^ap" /tmp/i29_mode.now ;; *) false ;; esac'
/etc/init.d/dnsmasq enabled && wait_for 20 'pidof dnsmasq >/dev/null' && ok "the i29 keeps its own answers for names" || ko "dnsmasq is off"
echo '{"action":"confirm"}' | lua $PLUGIN call configGuard >/dev/null 2>&1

echo "=== the line of an operator: PPPoE on VLAN 835"
/etc/init.d/pppoe-server disable 2>/dev/null
[ -e /dev/ppp ] || mknod /dev/ppp c 108 0
if (exec 3<>/dev/ppp) 2>/dev/null; then
	printf 'require-pap\nlogfile /tmp/srvppp.log\nms-dns 1.2.3.4\nnodefaultroute\n' > /tmp/srv.opt
	printf '"line@isp" * "%s" *\n' "it's \$5 & #1" > /etc/ppp/pap-secrets
	inbox ip link add link box0 name b835 type vlan id 835; inbox ip link set b835 up
	inbox pppoe-server -k -F -I b835 -L 100.64.0.1 -R 100.64.0.10 -O /tmp/srv.opt >/tmp/srv.log 2>&1 &
	PP='"wan_port":"lan0","wan_proto":"pppoe","wan_vlan":835,"pppoe_user":"line@isp","lan_ip":"192.168.10.1","lan_mask":"255.255.255.0","dhcp_start":50,"dhcp_limit":20,"wan_admin":true'
	call setDeviceMode "{\"mode\":\"router\",$PP,\"pppoe_pass\":\"it's \$5 & #1\"}"; good "the page sets the line"
	wait_for 40 '[ "$(addr pppoe-wan)" = 100.64.0.10 ] && grep -q "^router" /tmp/i29_mode.now'
	[ "$(addr pppoe-wan)" = 100.64.0.10 ] && ok "the operator lets it in and gives an address" || ko "no session: $(tail -3 /tmp/srvppp.log) $(ifstatus wan)"
	L=$(plug_pc); W=$(get pc http://1.2.3.4/cgi-bin/who)
	[ "$W" = "seen from 100.64.0.10" ] && ok "the computer reaches the Internet through the line" || ko "through PPPoE: $W ($L)"
	[ -z "$(get box "http://100.64.0.10/pro/")" ] && ok "the page is not open to the operator, even asked for" || ko "the page is open on the Internet"
	nft list chain inet fw4 mangle_forward | grep -q "maxseg" && ok "the size of the packets follows the line" || ko "no MSS clamping: $(nft list chain inet fw4 mangle_forward)"
	call getNetworkOverview '{}'; case $R in *'$5 & #1'*) ko "the password goes to the page" ;; *) ok "the page is not given the password" ;; esac
	call setDeviceMode "{\"mode\":\"router\",$PP,\"pppoe_pass\":\"\"}"; good "saved again without typing the password"
	[ "$(uci get network.wan.password)" = "it's \$5 & #1" ] && ok "it is kept" || ko "password: $(uci get network.wan.password)"
	echo '{"action":"confirm"}' | lua $PLUGIN call configGuard >/dev/null 2>&1
else
	echo "  (not run: this kernel has no PPP)"
fi

[ $fail = 0 ] && echo "router612: ALL OK" || echo "router612: FAILED"
exit $fail
