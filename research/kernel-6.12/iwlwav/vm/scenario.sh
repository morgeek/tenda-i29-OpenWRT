#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Played inside the virtual machine by run.sh, from /etc/rc.d once the system is up: the networks of
# docs/WIFI_DRIVERS_VM_2026-12-18.md set with uci, then renamed, removed, and the Wi-Fi stopped and started again.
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
M1=$(mem MemAvailable)
echo "MESURE mem_apres_kB=$M1 utilise_wifi_kB=$((M0 - M1))"
grep -E "^(mtlk|mac80211|cfg80211|compat|mtlkroot|wave600_wifi|no_switch) " /proc/modules | awk '{s += $2} END {print "MESURE modules_B=" s}'
echo "MESURE slab_kB=$(mem Slab)"

state "after the first start"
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
