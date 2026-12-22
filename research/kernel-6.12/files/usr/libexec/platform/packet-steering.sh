#!/bin/sh
# Network work of the wired ports spread over the CPUs. OpenWrt's /etc/init.d/packet_steering runs this file, when there
# is one, in place of its own rules: at boot, and again each time the network or the firewall changes.
# Its own rules do not suit the i29: they keep eth0, which carries both sockets, on CPU 0, already busy with its
# interrupt, and skip lan0 and lan1. Measured on the i29, Internet through LAN1: 184-221 Mb/s with them, 281-336 with
# the masks below (docs/HW_FINDINGS_2026-12-20.md, 26 and 27).
# $1 is network.@globals[0].packet_steering: empty by default; 0 switches everything off.
# I29_SYSROOT prefixes /sys, I29_STEERING replaces OpenWrt's program (tests).
net=${I29_SYSROOT:-}/sys/class/net
flows=$(uci -q get network.@globals[0].steering_flows)

# OpenWrt's rules first: they stay in charge of the Wi-Fi, and of everything when switched off
set -- "${1:-}"
[ "${flows:-0}" -gt 0 ] 2>/dev/null && set -- -l "$flows" "$1"
"${I29_STEERING:-/usr/libexec/network/packet-steering.uc}" "$@"
for last; do :; done
[ "$last" = 0 ] && exit 0

steer() {
	for q in "$net/$1"/queues/rx-*/rps_cpus; do
		[ ! -w "$q" ] || echo "$2" > "$q"
	done
}
steer eth0 0	# both sockets together; the figures above are with this off
steer lan0 e	# CPUs 1 to 3; CPU 0 has the interrupt
steer lan1 e
exit 0
