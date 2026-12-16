#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
case "$1" in
	static)	# 192.168.2.1 on the first socket with a cable, else on the first one
		first=
		for n in /sys/class/net/lan* /sys/class/net/wan* /sys/class/net/eth*; do
			[ -e "$n" ] || continue
			: "${first:=${n##*/}}"
			[ "$(cat "$n/carrier" 2>/dev/null)" = 1 ] && { first=${n##*/}; break; }
		done
		[ -n "$first" ] && ip addr add 192.168.2.1/24 dev "$first" ;;
	bound|renew)
		ip addr add "$ip/${mask:-24}" dev "$interface" 2>/dev/null
		[ -n "$router" ] && ip route replace default via "${router%% *}" dev "$interface"
		echo "address $ip on $interface" > /dev/console ;;
esac
exit 0
