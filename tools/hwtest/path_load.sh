#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Which part of the i29 is full while a transfer crosses it? Read only: changes no setting, writes no file.
# Usage, on the router, while the transfer runs:  sh path_load.sh [seconds, 20] [label]
# Prints the rate of each interface, the load of each CPU, the frames dropped, and the frames that the output queues lost.
S=${1:-20} LABEL=${2:-}
ROOT=${ROOT:-}
case $S in ''|*[!0-9]*|0) echo "seconds: a whole number above 0" >&2; exit 1 ;; esac

# "key value" lines
snap() {
	read -r up _ < "$ROOT/proc/uptime"; echo "t $up"
	awk '/^cpu[0-9]/ { t = 0; for (i = 2; i <= 9; i++) t += $i; print $1 ".all", t; print $1 ".idle", $5 + $6; print $1 ".soft", $8 }' "$ROOT/proc/stat"
	# softnet_stat is in hexadecimal: the shell reads it
	n=0
	while read -r _ drop squeeze _; do
		echo "net$n.drop $((0x$drop))"; echo "net$n.squeeze $((0x$squeeze))"; n=$((n + 1))
	done < "$ROOT/proc/net/softnet_stat"
	for d in "$ROOT"/sys/class/net/lan[0-9]* "$ROOT"/sys/class/net/phy*-ap*; do
		[ -d "$d/statistics" ] || continue
		for f in rx_bytes tx_bytes rx_dropped tx_dropped rx_errors tx_errors; do
			echo "if.${d##*/}.$f $(cat "$d/statistics/$f")"
		done
	done
	echo "q.lan0 $(cat "$ROOT/sys/class/net/lan0/statistics/tx_packets" 2>/dev/null || echo 0)"
	cat "$ROOT"/sys/bus/platform/drivers/grx500-datapath/*/status 2>/dev/null |
		sed -n 's/.*eqm_cpu_enqueued=\([0-9]*\) q20_enq=\([0-9]*\) .* q36_enq=\([0-9]*\) .*/q.cpu \1\nq.lan1 \2\nq.wifi \3/p'
}

a=$(snap); sleep "$S"; b=$(snap)
echo "== ${LABEL:-path_load} =="
echo "CPU clock: $(cat "$ROOT/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq" 2>/dev/null || echo unknown) kHz"
printf '%s\n--\n%s\n' "$a" "$b" | awk '
	$1 == "--" { second = 1; next }
	!second { a[$1] = $2; next }
	{ d[$1] = $2 - a[$1]; order[n++] = $1 }
	END {
		for (i = 0; i < n; i++) {
			k = order[i]; split(k, p, ".")
			if (p[2] == "all" && d[k] > 0) printf "%s: %.0f %% busy, %.0f %% on interrupts and network\n", p[1], 100 - 100 * d[p[1] ".idle"] / d[k], 100 * d[p[1] ".soft"] / d[k]
			if (p[3] == "rx_bytes") { j = "if." p[2] "."
				printf "%s: in %.0f Mb/s, out %.0f Mb/s, dropped in/out %.0f/%.0f, errors in/out %.0f/%.0f\n", p[2], d[k] * 8e-6 / d["t"], d[j "tx_bytes"] * 8e-6 / d["t"], d[j "rx_dropped"], d[j "tx_dropped"], d[j "rx_errors"], d[j "tx_errors"] }
			if (p[2] == "drop") printf "%s: %.0f frames refused by its backlog, %.0f polls cut short\n", p[1], d[k], d[p[1] ".squeeze"]
		}
		if ("q.cpu" in d) printf "output queues: sent by the CPU %.0f, lan0 %.0f, lan1 %.0f, Wi-Fi %.0f, missing %.0f (a few hundred: margin of the reading)\n", d["q.cpu"], d["q.lan0"], d["q.lan1"], d["q.wifi"], d["q.cpu"] - d["q.lan0"] - d["q.lan1"] - d["q.wifi"]
		else print "output queues: not readable on this image"
	}'
