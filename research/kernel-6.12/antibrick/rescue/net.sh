#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Network of the rescue system: an address by DHCP on every socket, and on the one that has a cable 192.168.2.1, the address of
# U-Boot, plus two that never clash with a home network (N5): 169.254.29.29, which a Mac on a direct cable without DHCP
# reaches from the address it gives itself, and fe80::29. LAN1 first: it is the only socket U-Boot uses. Runs for ever,
# because a cable may move and a socket may appear late.
#   net.sh [MAC address]
# eth0 is the inside of the switch, always "connected": it is a socket only on a machine without lan0 and lan1 (the tests).
NET=${I29_NET:-/sys/class/net}
RUN=${I29_RUN:-/tmp}

sockets() {
	list=
	for n in "$NET"/lan1 "$NET"/lan*; do
		[ -e "$n" ] && case " $list " in *" ${n##*/} "*) ;; *) list="$list ${n##*/}" ;; esac
	done
	[ -n "$list" ] || for n in "$NET"/eth*; do [ -e "$n" ] && list="$list ${n##*/}"; done
	echo "${list# }"
}

while :; do
	want=
	all=$(sockets)
	for i in $all; do
		if [ ! -e "$RUN/net.$i" ]; then
			[ -n "$1" ] && ip link set "$i" address "$1" 2>/dev/null
			ip link set "$i" up 2>/dev/null || continue
			: > "$RUN/net.$i"
			udhcpc -b -S -i "$i" -s /etc/udhcpc.sh -x hostname:i29-rescue >/dev/null 2>&1 &
		fi
		[ -z "$want" ] && [ "$(cat "$NET/$i/carrier" 2>/dev/null)" = 1 ] && want=$i
	done
	[ -n "$want" ] || want=$(cat "$RUN/net.static" 2>/dev/null)		# no cable: leave the address where it is
	[ -n "$want" ] || want=${all%% *}
	if [ -n "$want" ] && [ "$(cat "$RUN/net.static" 2>/dev/null)" != "$want" ]; then
		for i in $all; do
			for a in 192.168.2.1/24 169.254.29.29/16; do ip addr del "$a" dev "$i" 2>/dev/null; done
			ip -6 addr del fe80::29/64 dev "$i" 2>/dev/null
		done
		ip addr add 192.168.2.1/24 dev "$want" && echo "$want" > "$RUN/net.static" &&
			echo "addresses 192.168.2.1, 169.254.29.29, fe80::29 on $want" > "${I29_CONSOLE:-/dev/console}"
		ip addr add 169.254.29.29/16 dev "$want" 2>/dev/null
		ip -6 addr add fe80::29/64 dev "$want" 2>/dev/null
	fi
	[ -n "$I29_ONCE" ] && exit 0
	sleep 3
done
