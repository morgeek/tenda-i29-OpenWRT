#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Played inside the virtual machine by run.sh with NETS=1: as many networks as /pro/ allows, 7 on 2.4 GHz and 4 on 5 GHz (W31), made
# with the commands of trial E93 (docs/guides/I29_TRIALS.md), typed here first. The simulated client joins each of them. The limits of
# speed of E94 (W32) follow: the rules on the interfaces of the driver; the speeds are measured by guests612_it.sh. One network is then
# removed, with its limits: the others keep their names. Stopped and started again, all come back.
mem() { awk "/^$1:/ {print \$2}" /proc/meminfo; }
size() { awk '/^VmRSS/ {print $2}' "/proc/$(pidof "$1" | cut -d ' ' -f 1)/status"; }
nets() { iw dev | grep -c 'ssid '; }
wait_nets() { for t in $(seq 1 60); do [ "$(nets)" -eq "$1" ] && break; sleep 1; done; }
add() {	# band, number: as the button "Add a network" of /pro/, then Confirm
	ubus call i29pro configureGuestSsid "{\"band\":\"$1\",\"slot\":$2,\"enabled\":true,\"ssid\":\"Net $1 $2\",\"key\":\"motdepasse\",\"isolate\":true}" | grep -E '"(ok|error)"'
	wait_nets "$3"
	ubus call i29pro configGuard '{"action":"confirm"}' > /dev/null
}

sleep 25
echo "=== TEST"
uci -q batch <<EOT
set wireless.radio0.disabled=0
set wireless.radio0.channel=11
set wireless.radio0.country=FR
set wireless.radio1.disabled=0
set wireless.radio1.channel=36
set wireless.radio1.country=FR
set wireless.radio0_0.disabled=0
set wireless.radio0_0.ssid=Maison
set wireless.radio0_0.encryption=psk2
set wireless.radio0_0.key=motdepasse
set wireless.radio1_0.disabled=0
set wireless.radio1_0.ssid=Maison
set wireless.radio1_0.encryption=psk2
set wireless.radio1_0.key=motdepasse
set network.lan.ipaddr=192.168.7.1
set network.lan.netmask=255.255.255.0
set network.@device[0].bridge_empty=1
EOT
# bridge_empty: no cable here. netifd takes a bridge away with its last network; on the i29 its two sockets always keep it
uci commit
/etc/init.d/network reload
wifi up
wait_nets 2; sleep 10
n=$(logread | grep -c "AP-ENABLED")
M1=$(mem MemAvailable) H1=$(size hostapd)
echo "=== E97, U-APSD"
cat /sys/module/wave600_wifi/parameters/uapsd
iw phy | grep u-APSD
grep uapsd /var/run/hostapd-phy*.conf
ubus call i29pro getStatus | grep uapsd_switch
echo "MESURE uapsd=$(iw phy | grep -c u-APSD)$(grep -h '^uapsd_advertisement_enabled=1' /var/run/hostapd-phy*.conf | wc -l)"
echo "=== E93"
add 24g 2 2                                                # refused: it waits for its trial
add 24g 1 3; add 5g 1 4                                    # the guest networks
echo networks >> /etc/i29pro_trials.conf
iw dev | grep -c 'ssid '; grep MemAvailable /proc/meminfo
for n in 24g:2 24g:3 24g:4 24g:5 24g:6 5g:2 5g:3; do
	ubus call i29pro configureGuestSsid "{\"band\":\"${n%:*}\",\"slot\":${n#*:},\"enabled\":true,\"ssid\":\"Net ${n%:*} ${n#*:}\",\"key\":\"motdepasse\",\"isolate\":true}"
	sleep 20; ubus call i29pro configGuard '{"action":"confirm"}'
done | grep '"ok"'
iw dev | grep 'ssid '
grep MemAvailable /proc/meminfo
uci show wireless | grep -E "^wireless\.radio[01]_[0-9]=" | tr '\n' ' '; echo
echo "MESURE ap_enabled=$n reseaux=$(nets) mem_2_kB=$M1 mem_11_kB=$(mem MemAvailable) hostapd_2_kB=$H1 hostapd_11_kB=$(size hostapd)"
sleep 100                                                  # the simulated client joins them (wave.log)
echo "=== E94"
ubus call i29pro getQosConfig
ubus call i29pro setQosConfig '{"section":"radio0_1","down_kbps":20000,"up_kbps":5000,"dev_down_kbps":8000,"dev_up_kbps":2000}'
D=$(iw dev | awk '/Interface/ {d = $2} /ssid Net 24g 1$/ {print d}'); echo "$D"
tc qdisc show dev "$D"
nft list table netdev i29_rates | grep device
wifi down; sleep 12; wifi up; wait_nets 11; sleep 20
ubus call i29pro getQosConfig
tc qdisc show | grep cake; nft list table netdev i29_rates | grep device
echo "MESURE limites=$(tc qdisc show dev "$D" | grep -c 'cake.*bandwidth 20Mbit')$(nft list table netdev i29_rates | grep -c "device \"$D\"")"
ubus call i29pro setQosConfig '{"section":"radio0_1"}'
echo "MESURE limites_enlevees=$(tc qdisc show | grep -c cake)$(nft list tables | grep -c i29_rates)"
ubus call i29pro setQosConfig '{"section":"radio0_3","down_kbps":0,"up_kbps":700,"dev_down_kbps":0,"dev_up_kbps":0}' | grep '"ok"'
echo "=== ONE REMOVED"
ubus call i29pro configureGuestSsid '{"band":"24g","slot":3,"remove":true}'
wait_nets 10; sleep 5
ubus call i29pro configGuard '{"action":"confirm"}' > /dev/null
/usr/libexec/i29-wifi-compat                               # as at each start: the others keep their names
echo "MESURE limites_du_parti=$(grep -c . /etc/i29pro_qos.conf)$(nft list tables | grep -c i29_rates)"
echo "MESURE reseaux_un_de_moins=$(nets) noms_gardes=$(uci show wireless | grep -cE "^wireless\.radio0_([0-2]|[4-6])=wifi-iface")"
echo "=== WIFI DOWN, UP"
for i in 1 2 3; do
	wifi down; sleep 12
	wifi up; wait_nets 10; sleep 10
	echo "MESURE reseaux_$i=$(nets) mem_$i=$(mem MemAvailable)"
done
echo "=== FINI"
poweroff -f
