#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Played inside the virtual machine by run.sh with CROWD=1: one open network on each band, 65 simulated clients on each. The driver
# takes 64 (patch 0048), the last one must be refused; some are sent away, then the Wi-Fi is stopped and started, and they come back.
# With CROWD=127: 128 clients, and 127 are taken (patch 0072), as i29-net-tune says to the driver at the start.
# The commands of trial E77 (docs/guides/I29_TRIALS.md) are typed here first.
mem() { awk "/^$1:/ {print \$2}" /proc/meminfo; }
here() { for d in $(iw dev | awk '/Interface/ {print $2}'); do echo "$d $(iw dev $d station dump | grep -c ^Station)"; done; }
least() { here | awk '{if (n == "" || $2 < n) n = $2} END {print n + 0}'; }
N=$(cat /etc/i29pro_max_clients 2>/dev/null || echo 64)
full() { for t in $(seq 1 60); do [ "$(least)" -ge "$N" ] && break; sleep 2; done; }
size() { awk '/^VmRSS/ {print $2}' "/proc/$(pidof "$1" | cut -d ' ' -f 1)/status"; }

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
set wireless.radio1_0.disabled=0
set wireless.radio1_0.ssid=Maison
set network.lan.ipaddr=192.168.7.1
set network.lan.netmask=255.255.0.0
set network.@device[0].bridge_empty=1
EOT
# bridge_empty: no cable here. netifd takes a bridge away with its last network; on the i29 its two sockets always keep it
uci commit
/etc/init.d/network reload
wifi up
for i in $(seq 1 90); do
	n=$(logread | grep -c "AP-ENABLED")
	[ "$n" -ge 2 ] && break
	sleep 1
done
M1=$(mem MemAvailable) H1=$(size hostapd)
full; sleep 5
echo "MESURE limite=$(cat /sys/module/wave600_wifi/parameters/max_clients) ap_enabled=$n foule=$(least) mem_reseaux_kB=$M1 mem_pleins_kB=$(mem MemAvailable) hostapd_kB=$H1 hostapd_plein_kB=$(size hostapd)"
echo "=== E77"
iw phy | grep 'Maximum associated'                         # 127, once for each band: what the chip takes
uci show wireless | grep maxassoc                          # a limit saved in /pro/ stays
for d in $(iw dev | awk '/Interface/ {print $2}'); do echo "$d $(iw dev $d station dump | grep -c ^Station)"; done
grep -h ^mgmt $(find /sys -name dc_diag)                   # at once, after an hour, after a day
echo "=== SENT AWAY"
a=$(iw dev | awk '/Interface/ {print $2; exit}')
iw dev $a station dump | awk '/^Station/ {print $2}' | head -n 20 | while read -r m; do
	ubus call hostapd.$a del_client "{\"addr\":\"$m\",\"reason\":5,\"deauth\":true,\"ban_time\":0}"
done
sleep 1
echo "MESURE foule_partis=$(least)"
full
echo "MESURE foule_revenus=$(least)"
echo "=== WIFI DOWN, UP"
for i in 1 2 3; do
	wifi down; sleep 12
	wifi up; sleep 20; full
	echo "MESURE foule_$i=$(least) mem_$i=$(mem MemAvailable)"
done
grep -h ^mgmt $(find /sys -name dc_diag)
dmesg | grep -E 'refused|rejected|free IPC' | sort -k 4 | uniq -c -f 4 | tail -n 5 | sed -E 's/([0-9a-f]{2}:){5}[0-9a-f]{2}/ADDR/g'
echo "=== FINI"
poweroff -f
