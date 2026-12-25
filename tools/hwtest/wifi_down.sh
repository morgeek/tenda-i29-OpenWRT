#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Does the i29 lose frames between the CPU and the Wi-Fi chip during a download? Read only: changes no setting.
# Start it when the network is quiet, run the download, let it end before this does.
# Usage, on the router:  sh wifi_down.sh [seconds, 60] [Wi-Fi interface, phy1-ap0]
# It does not read fw_stats: that file needs an image with patch 0029 (docs/reference/WIFI_LOCAL_DOWNLOAD_6.12.md).
S=${1:-60} IF=${2:-phy1-ap0}
NET=${ROOT:-}/sys/class/net
case $S in ''|*[!0-9]*|0) echo "seconds: a whole number above 0" >&2; exit 1 ;; esac
for F in "${ROOT:-}"/sys/bus/platform/drivers/grx500-datapath/*/status; do :; done
[ -r "$F" ] && [ -d "$NET/$IF" ] || { echo "no grx500-datapath status, or no $IF" >&2; exit 1; }

# Counters of 32 bits. No program is started: the readings stay close to each other
counters() {
	while read -r w1 w2 _ _ _ w6 w7 _; do
		case $w1 in eqm_cpu_enqueued=*)
			CPU=${w1#*=} Q20=${w2#*=} IN=${w6#*=} OUT=${w7#*=}; return ;;
		esac
	done < "$F"
}
snap() {
	read -r LAN0 < "$NET/lan0/statistics/tx_packets"
	counters
	read -r SENT < "$NET/$IF/statistics/tx_packets"
	read -r DROP < "$NET/$IF/statistics/tx_dropped"
	read -r BYTES < "$NET/$IF/statistics/tx_bytes"
}
rise() {	# of a 32-bit counter; negative when it went back a little
	r=$((($2 - $1) & 0xffffffff)); [ $r -lt 2147483648 ] || r=$((r - 4294967296)); echo $r
}

snap; cpu=$CPU q20=$Q20 in=$IN out=$OUT lan0=$LAN0 sent=$SENT drop=$DROP bytes=$BYTES
read -r up _ < "${ROOT:-}/proc/uptime"; end=$((${up%.*} + S))
n=0 max=0 near=0 nap=0.05
sleep $nap 2>/dev/null || nap=1
while read -r up _ < "${ROOT:-}/proc/uptime"; [ "${up%.*}" -lt "$end" ]; do
	counters
	w=$(((IN - OUT - in + out) & 0xffffffff)); [ $w -lt 2147483648 ] || w=0
	n=$((n + 1)); [ $w -le $max ] || max=$w; [ $w -lt 24 ] || near=$((near + 1))
	sleep $nap
done
snap
tocpu=$(rise "$cpu" "$CPU") towifi=$(rise "$in" "$IN")
echo "$IF: $((SENT - sent)) frames, $(((BYTES - bytes) / 1000000)) MB, dropped by the driver $((DROP - drop))"
echo "queue 36: in $towifi, still inside or lost after the count $((towifi - $(rise "$out" "$OUT")))"
echo "all queues: missing $((tocpu - towifi - $(rise "$q20" "$Q20") - LAN0 + lan0))"
echo "waiting in queue 36: at most $max of 32, 24 or more in $near of $n looks"
