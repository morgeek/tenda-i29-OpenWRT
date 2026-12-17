#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
case "$1" in
	bound|renew)
		ip addr add "$ip/${mask:-24}" dev "$interface" 2>/dev/null
		[ -n "$router" ] && ip route replace default via "${router%% *}" dev "$interface"
		echo "address $ip on $interface" > /dev/console ;;
esac
exit 0
