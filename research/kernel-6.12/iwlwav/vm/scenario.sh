#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Played inside the virtual machine by run.sh, from /etc/rc.d once the system is up: the networks of
# docs/history/WIFI_DRIVERS_VM_2026-12-18.md set with uci, then renamed, removed, and the Wi-Fi stopped and started again.
# Lines "MESURE name=value" are read by verdict.py; "=== FINI" says the scenario reached its end.
mem() { awk "/^$1:/ {print \$2}" /proc/meminfo; }
state() { echo "--- $1: $(grep -E 'MemFree|MemAvail|Slab:' /proc/meminfo | tr -s ' ' | tr '\n' ' ')"; }

sleep 25
echo "=== TEST"
M0=$(mem MemAvailable)
echo "MESURE mem_avant_kB=$M0"
lsmod | grep -E "mtlk|80211|wave600"
uci -q batch <<EOF
set wireless.radio0.disabled=0
set wireless.radio0.channel=11
set wireless.radio0.country=FR
set wireless.radio1.disabled=0
set wireless.radio1.channel=36
set wireless.radio1.country=FR
set wireless.radio0_0.disabled=0
set wireless.radio0_0.ssid=Invites
set wireless.radio0_1=wifi-iface
set wireless.radio0_1.device=radio0
set wireless.radio0_1.network=lan
set wireless.radio0_1.mode=ap
set wireless.radio0_1.ssid=Maison
set wireless.radio0_1.encryption=psk2
set wireless.radio0_1.key=motdepasse
set wireless.radio1_0.disabled=0
set wireless.radio1_0.ssid=Maison
set wireless.radio1_0.encryption=sae-mixed
set wireless.radio1_0.key=motdepasse
set wireless.radio1_1=wifi-iface
set wireless.radio1_1.device=radio1
set wireless.radio1_1.network=lan
set wireless.radio1_1.mode=ap
set wireless.radio1_1.ssid=Bureau
set wireless.radio1_1.encryption=psk2
set wireless.radio1_1.key=motdepasse
set network.lan.ipaddr=192.168.7.1
set network.lan.netmask=255.255.255.0
EOF
uci commit
echo "=== UP"
T0=$(cut -d. -f1 /proc/uptime)
/etc/init.d/network reload
wifi up
n=0
for i in $(seq 1 90); do
	n=$(logread | grep -c "AP-ENABLED")
	[ "$n" -ge 2 ] && break
	sleep 1
done
T1=$(cut -d. -f1 /proc/uptime)
echo "MESURE montee_s=$((T1 - T0)) ap_enabled=$n"
# the simulated client joins the four networks meanwhile (wave.log)
sleep 60
echo "=== ETAT"
iw dev | grep -E "Interface|ssid|addr"
# Beacon protection off (wifi-scripts/i29.uc): the 5 GHz network is WPA3 (sae-mixed), so OpenWrt would turn it on
echo "MESURE beacon_prot_on=$(cat /var/run/hostapd-*.conf 2>/dev/null | grep -c '^beacon_prot=1') beacon_prot_off=$(cat /var/run/hostapd-*.conf 2>/dev/null | grep -c '^beacon_prot=0')"
# N5 (hotplug 30-i29-addresses): still on br-lan after the reload of lan with its new address, next to the access points
echo "MESURE n5=$(ip addr show dev br-lan 2>/dev/null | grep -cE ' (169\.254\.29\.29/16|fe80::29/64) ')"
M1=$(mem MemAvailable)
echo "MESURE mem_apres_kB=$M1 utilise_wifi_kB=$((M0 - M1))"
grep -E "^(mtlk|mac80211|cfg80211|compat|mtlkroot|wave600_wifi|no_switch) " /proc/modules | awk '{s += $2} END {print "MESURE modules_B=" s}'
echo "MESURE slab_kB=$(mem Slab)"

state "after the first start"

# The thermal guard (i29-thermal), as Tenda's limitTemperature.sh: one transmit antenna per radio when a radio is hot, all
# of them again once it has cooled, on the real drivers and the simulated chip. A radio sensor made up at 112 C, then 100 C.
echo "=== THERMAL"
/etc/init.d/i29-thermal stop 2>/dev/null
H=/tmp/hot
mkdir -p $H/sys/class/hwmon/hwmon0
echo wave600 > $H/sys/class/hwmon/hwmon0/name
ln -s /sys/class/ieee80211 $H/sys/class/ieee80211
echo 112000 > $H/sys/class/hwmon/hwmon0/temp1_input
I29_SYSROOT=$H i29-thermal --once
n=$(grep -l antennas /tmp/i29-thermal.phy* 2>/dev/null | wc -l)
iw phy | grep -E "Wiphy|Configured Antennas"
sleep 5
echo 100000 > $H/sys/class/hwmon/hwmon0/temp1_input
I29_SYSROOT=$H i29-thermal --once
left=$(ls /tmp/i29-thermal.phy* 2>/dev/null | wc -l)
echo "MESURE antennes=$n antennes_restees=$left"
logread | grep i29-thermal | tail -n 4
sleep 5

# The channel at night (i29-auto-channel, F4), with the commands of trial E96. The chip says that 11, where 2.4 GHz is, is busy 60 % of
# the time, 6 for 40 % and 1 for 5 % (run.sh): it goes to 1, once
echo "=== CHANNEL"
canal() { iw dev phy0-ap0 info | sed -n 's/^[[:space:]]*channel \([0-9]*\) .*/\1/p'; }
iw dev phy0-ap0 survey dump | grep -c frequency            # one channel only before a scan
i29-auto-channel --dry-run; C0=$(canal)
i29-auto-channel --now; C1=$(canal)
sleep 20
i29-auto-channel --now
echo "MESURE canal_avant=$C0 canal_apres=$C1 canal_ensuite=$(canal) canal_reglage=$(uci get wireless.radio0.channel) reseaux_24=$(iw dev | grep -c 'Interface phy0-ap')"
uci set wireless.radio0_1.ssid=Maison2; uci commit; wifi reload; sleep 25
state "renamed"; iw dev | grep -E "Interface|ssid|addr"
uci set wireless.radio0_1.disabled=1; uci commit; wifi reload; sleep 25
state "removed"; iw dev | grep -E "Interface|ssid"
wifi down; sleep 15
state "wifi down"; iw dev | grep -E "Interface|ssid"
for i in 1 2 3; do
	wifi up; sleep 45; state "up $i"
	wifi down; sleep 12; state "down $i"
done
wifi up; sleep 45
iw dev | grep -E "Interface|ssid"; state "end"
M2=$(mem MemAvailable)
echo "MESURE mem_fin_kB=$M2 fuite_kB=$((M1 - M2))"
echo "=== FINI"
poweroff -f
