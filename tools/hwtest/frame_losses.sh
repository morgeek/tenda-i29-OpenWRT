#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Where does the i29 lose frames? Read only: changes no setting, writes no file, prints no address and no network name.
# Usage, on the router:  sh frame_losses.sh [seconds, 30] [label]
# Start it, THEN run a transfer that ends before it does. The counters are then read while nothing passes, and the number of
# frames can be compared from one place to the next. During a transfer, a few hundred frames of difference mean nothing.
S=${1:-30} LABEL=${2:-}
ROOT=${ROOT:-} ETHTOOL=${ETHTOOL:-ethtool} TC=${TC:-tc} SLEEP=${SLEEP:-sleep}
case $S in ''|*[!0-9]*|0) echo "seconds: a whole number above 0" >&2; exit 1 ;; esac
D=
for f in "$ROOT"/sys/bus/platform/drivers/grx500-datapath/*/queues; do [ ! -r "$f" ] || D=${f%/queues}; done
ROOM=$(cat "$ROOT/proc/sys/net/core/netdev_max_backlog" 2>/dev/null || echo 1000)

# "place.counter value" lines. "%.0f": BusyBox writes a sum above 2^31 as 4.29497e+09
# Read the slower/independent counters first so netdev, queues and switch losses stay close together in time.
snap() {
	$TC -s qdisc 2>/dev/null | awk '$1 == "qdisc" { for (i = 2; i < NF; i++) if ($i == "dev") d = $(i + 1) }
		match($0, /dropped [0-9]+/) { lost[d] += substr($0, RSTART + 8, RLENGTH - 8) } END { for (d in lost) printf "tc_%s.dropped %.0f\n", d, lost[d] }'
	n=0
	# In hexadecimal: the shell reads it
	while read -r _ refused _; do echo "cpu$n.refused $((0x$refused))"; n=$((n + 1)); done < "$ROOT/proc/net/softnet_stat"
	if [ -n "$D" ]; then
		awk '/^level=/ { for (i = 1; i <= NF; i++) { split($i, a, "="); print "short_path." a[1], a[2] } }' "$D/short_path" 2>/dev/null
		awk '{ for (i = 2; i <= NF; i++) { split($i, a, "="); if (a[1] == "dropped") print "spread_" $1 ".dropped", a[2] } }' "$D/rx_spread" 2>/dev/null
	fi
	for d in "$ROOT"/sys/class/net/eth0 "$ROOT"/sys/class/net/lan[0-9]* "$ROOT"/sys/class/net/phy*-ap*; do
		[ -d "$d/statistics" ] || continue
		for f in rx_packets tx_packets rx_dropped tx_dropped rx_errors tx_errors rx_nohandler; do
			echo "${d##*/}.$f $(cat "$d/statistics/$f" 2>/dev/null || echo 0)"
		done
	done
	[ -n "$D" ] || return 0
	awk 'function sum(s, v, n, i, t) { n = split(s, v, ","); for (i = 1; i <= n; i++) t += v[i]; return t }
		/^queue=|^cpu |^all / { p = $1; sub("queue=", "queue", p); for (i = 2; i <= NF; i++) { split($i, a, "="); printf "%s.%s %.0f\n", p, a[1], sum(a[2]) } }' "$D/queues"
	# Every port of both switches, or, before patch 0015, what ethtool shows of two of them
	if [ -r "$D/losses" ]; then
		awk '{ for (i = 2; i <= NF; i++) { split($i, a, "="); print $1 "." a[1], a[2] } }' "$D/losses"
	else
		for i in lan0:gswipr_p15 lan1:gswipl_p5; do
			$ETHTOOL -S "${i%:*}" 2>/dev/null | awk -v p="${i#*:}" '
				/^ *gswip_/ { k = $1; sub("gswip_", "", k); sub(":", "", k)
					if (k ~ /^rx_.*cast$/) come += $2; else if (k ~ /^tx_.*cast$/) go += $2; else print p "." k, $2 }
				END { if (NR) printf "%s.in %.0f\n%s.out %.0f\n", p, come, p, go }'
		done
	fi
}

# What waits right now: for each CPU, then in buffers of the hardware
now() {
	n=0
	while read -r _ _ _ _ _ _ _ _ _ _ _ waits _; do [ -z "$waits" ] || echo "cpu$n $((0x$waits))"; n=$((n + 1)); done < "$ROOT/proc/net/softnet_stat"
	[ -z "$D" ] || sed -n 's/^level=.* lent=\([0-9]*\) .*/lent \1/p' "$D/short_path" 2>/dev/null
}

# Ticks of each CPU since the start, all and idle, then how busy it was between two readings
ticks() { awk '/^cpu[0-9]/ { t = 0; for (i = 2; i <= 9; i++) t += $i; print $1, t, $5 + $6 }' "$ROOT/proc/stat"; }
busy() { printf '%s\n%s\n' "$1" "$2" | awk '($1 in t) && $2 > t[$1] { printf "busy_%s %.0f\n", $1, 100 - 100 * ($3 - f[$1]) / ($2 - t[$1]) } { t[$1] = $2; f[$1] = $3 }'; }

a=$(snap)
i=0 most='' before=$(ticks)
while [ "$i" -lt "$S" ]; do
	$SLEEP 1; i=$((i + 1))
	after=$(ticks)
	most=$(printf '%s\n%s\n%s\n' "$most" "$(now)" "$(busy "$before" "$after")" | awk 'NF == 2 { if (!($1 in m)) o[n++] = $1; if ($2 + 0 >= m[$1]) m[$1] = $2 } END { for (i = 0; i < n; i++) print o[i], m[o[i]] }')
	before=$after
done
b=$(snap)

echo "== ${LABEL:-frame_losses}, $S s =="
printf '%s\n--\n%s\n--\n%s\n' "$a" "$b" "$most" | awk -v path="$D" -v room="$ROOM" '
	$1 == "--" { part++; next }
	part == 0 { a[$1] = $2; next }
	part == 2 && sub("busy_", "") { full = full (full ? ", " : "") $1 " " $2 " %"; next }
	part == 2 { wait = wait (wait ? ", " : "") $1 " " $2; next }
	{ d = $2 - a[$1]; if (d < 0) d += 4294967296; r[$1] = d; k[n++] = $1; since_start[$1] = $2 }	# counters of 32 bits
	function place(p) {
		if (p ~ /^tc_/) return "queueing discipline of " substr(p, 4)
		if (p ~ /^cpu[0-9]/) return p " did not follow (" room " frames may wait for it)"
		if (p ~ /^spread_/) return "rx_spread, " substr(p, 8)
		if (p in port) return "switch, " port[p]
		if (p ~ /^gswip/) return "switch, inside, " p
		if (p == "driver" || p == "cpu") return "packet driver"
		if (p ~ /^queue/) return "output " p (p in to ? " to " to[p] : "")
		return "Linux, " p
	}
	function chain(name, what, first, second, third, fourth, note) {
		if (!(first in r) || !(second in r)) { printf "  %s: not readable on this image\n", name; return }
		# Before patch 0021 (image 14 and older) the socket of lan0 does not count what the CPU sends: 0 since the start
		if (fourth == "gswipr_p15.out" && !since_start[fourth] && r[third]) {
			fourth = ""; sub(", socket$", "", what); note = " (this image does not count what leaves by the socket)"
		}
		printf "  %s: %s %.0f -> %.0f", name, what, r[first], r[second]
		if (third != "") printf " -> %.0f", r[third]
		if (fourth != "") printf " -> %.0f", r[fourth]
		printf ", missing %.0f%s\n", r[first] - r[fourth != "" ? fourth : third != "" ? third : second], note
	}
	END {
		port["gswipr_p15"] = "socket of lan0"; port["gswipl_p5"] = "socket of lan1"
		to["queue28"] = "lan0"; to["queue20"] = "lan1"; to["queue36"] = "the Wi-Fi"; to["queue35"] = "the CPU"
		print "Lost, place by place:"
		for (i = 0; i < n; i++) {
			split(k[i], p, ".")
			if (p[1] ~ /^queue/ && p[2] == "dropped") listed += r[k[i]]
			if (!r[k[i]] || p[1] == "short_path" || p[1] == "all") continue
			if (p[2] ~ /drop|errors?$|refused|nohandler|bad|no_memory|unknown_sender|align/) { printf "  %s: %s %.0f\n", place(p[1]), p[2], r[k[i]]; lost++ }
			if (k[i] == "cpu.no_buffer") { printf "  packet driver: no buffer to send, %.0f times (tried again for a cable, lost for the Wi-Fi)\n", r[k[i]]; lost++ }
		}
		if (r["all.dropped"] > listed) { printf "  another output queue: dropped %.0f\n", r["all.dropped"] - listed; lost++ }
		if (!lost) print "  nothing"
		print "Frames, from one place to the next:"
		chain("in by lan0", "socket, Linux", "gswipr_p15.in", "lan0.rx_packets")
		chain("in by lan1", "socket, Linux", "gswipl_p5.in", "lan1.rx_packets")
		chain("out by lan0", "Linux, in and out of the queue, socket", "lan0.tx_packets", "queue28.in", "queue28.out", "gswipr_p15.out")
		chain("out by lan1", "Linux, in and out of the queue, socket", "lan1.tx_packets", "queue20.in", "queue20.out", "gswipl_p5.out")
		for (i = 0; i < n; i++) if (k[i] ~ /^phy.*tx_packets$/) { r["wifi"] += r[k[i]]; wifi = 1 }
		if (wifi) chain("out by the Wi-Fi", "Linux, in and out of the queue", "wifi", "queue36.in", "queue36.out")
		chain("to the CPU", "in and out of the queue, driver", "queue35.in", "queue35.out", "cpu.received")
		if ("short_path.loans" in r) printf "short_path: %.0f frames lent, %.0f sent as they were, %.0f copied because 1024 were out already (not lost)\n", r["short_path.loans"], r["short_path.resent"], r["short_path.refused"]
		print "Waiting at most, read once a second: " wait
		print "Busiest second of each CPU: " full
		if (path == "") print "This image does not show the counters of the packet driver."
		else if (!("driver.rx_no_memory" in r)) print "This image shows neither the inner ports of the switches nor their multicast frames (patch 0015): multicast is missing in the numbers of the sockets."
	}'
