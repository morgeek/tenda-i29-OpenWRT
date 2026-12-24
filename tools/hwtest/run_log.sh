#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# One line every five minutes about an i29 at work, then what changed from the first to the last. For a night (N1b), the runs of
# 24 h (R5), memory (R12), temperatures (R13), and what stays in the switches (D14). Reads only.
#   ssh root@ROUTER 'sh -s 86400' < tools/hwtest/run_log.sh | tee run.txt      24 h; Ctrl-C ends it earlier
#   sh tools/hwtest/run_log.sh summary run.txt                                 on the computer, while it runs or after
# The lines are kept by the computer: if the network stops, it has them until then. No address and no network name in them.
R=${ROOT:-}
val() { cat "$R$1" 2>/dev/null; }

if [ "${1:-}" = summary ]; then
	[ -r "${2:-}" ] || { echo "usage: run_log.sh summary FILE" >&2; exit 2; }
	awk '
		function what(ok, good, wrong) { print (ok ? "PASS  " good : "FAIL  " wrong); if (!ok) bad++ }
		function gb(k) { return sprintf("%.1f", (last[k] - first[k]) / 1000) }
		BEGIN { n = 0 }
		!/^up=/ { next }
		{
			for (k in v) delete v[k]
			for (i = 1; i <= NF; i++) { split($i, a, "="); v[a[1]] = a[2] }
			if (n && v["up"] + 0 < last["up"]) { again++; if (again == 1) when = v["time"] }
			else if (n && v["up"] - last["up"] > 2.5 * step && step) { gaps++; if (gaps == 1) hole = last["time"] " to " v["time"] }
			if (n == 1) step = v["up"] - last["up"]
			for (k in v) { if (!(k in first)) first[k] = v[k]; last[k] = v[k]; if (!(k in lo) || v[k] + 0 < lo[k]) lo[k] = v[k] + 0; if (!(k in hi) || v[k] + 0 > hi[k]) hi[k] = v[k] + 0 }
			up[n] = v["up"]; mem[n] = v["mem"]; l[n] = v["left"]; r[n] = v["right"]; n++
		}
		END {
			if (n < 2) { print "not enough lines"; exit 1 }
			run = last["up"] - first["up"]
			printf "%d lines, %s to %s, %d h %02d min\n", n, first["time"], last["time"], run / 3600, run % 3600 / 60
			what(!again, "no restart", "restarted, seen at " when)
			what(!gaps, "no line is missing", "nothing was read from " hole)
			what(last["crash"] == first["crash"], "no crash of the Wi-Fi firmware", last["crash"] - first["crash"] " crashes of the Wi-Fi firmware")
			what(last["fault"] == first["fault"], "no kernel warning or fault", last["fault"] - first["fault"] " kernel warnings or faults")
			what(last["stop"] == 0, "no network stop", "the network has stopped (D14): /etc/i29_net_stall.txt")
			# The same length at both ends: an hour, or a third of a short run
			w = run / 3 < 3600 ? run / 3 : 3600
			for (i = 0; i < n; i++) {
				if (up[i] <= first["up"] + w) { m1 += mem[i]; c1++; if (l1 == "" || l[i] + 0 < l1) l1 = l[i] + 0; if (r1 == "" || r[i] + 0 < r1) r1 = r[i] + 0 }
				if (up[i] >= last["up"] - w) { m2 += mem[i]; c2++; if (l2 == "" || l[i] + 0 < l2) l2 = l[i] + 0; if (r2 == "" || r[i] + 0 < r2) r2 = r[i] + 0 }
			}
			printf "      memory available: %.1f MB at the beginning, %.1f at the end, %.1f at least\n", m1 / c1, m2 / c2, lo["mem"]
			printf "      hottest: processor %d C, Wi-Fi chip %d C\n", hi["cpu"], hi["chip"]
			printf "      clients: %d to %d on 2.4 GHz, %d to %d on 5 GHz\n", lo["n24"], hi["n24"], lo["n5"], hi["n5"]
			printf "      GB in and out: lan0 %s %s, lan1 %s %s, 2.4 GHz %s %s, 5 GHz %s %s\n", gb("lan0_in"), gb("lan0_out"), gb("lan1_in"), gb("lan1_out"), gb("w24_in"), gb("w24_out"), gb("w5_in"), gb("w5_out")
			printf "      link lost: lan0 %d times, lan1 %d\n", last["lan0_lost"] - first["lan0_lost"], last["lan1_lost"] - first["lan1_lost"]
			printf "      output queues: %d frames dropped, %d waiting at most\n", last["dropped"] - first["dropped"], hi["waiting"]
			if (last["left"] == "-") print "      memory of the switches: not shown by this image"
			else printf "      pieces used in the switches, the least at the beginning and at the end: left %d and %d, right %d and %d\n", l1, l2, r1, r2
			exit bad > 0
		}' "$2"
	exit
fi

S=${1:-86400} STEP=${2:-300}
case $S$STEP in *[!0-9]*) echo "usage: run_log.sh [seconds, 86400] [one line every N seconds, 300], or run_log.sh summary FILE" >&2; exit 2 ;; esac
D=; for f in "$R"/sys/bus/platform/drivers/grx500-datapath/*/queues; do [ ! -r "$f" ] || D=${f%/queues}; done
mb() { val "/sys/class/net/$1/statistics/$2_bytes" | awk '{ printf "%.0f", $1 / 1e6 }'; }
heat() { for h in "$R"/sys/class/hwmon/hwmon*; do case $(cat "$h/name" 2>/dev/null) in $1*) awk '{ printf "%.0f", $1 / 1000 }' "$h/temp1_input" 2>/dev/null; return ;; esac; done; }
seconds() { val /proc/uptime | cut -d. -f1; }
seen=-1 crash=0 fault=0

# The kernel forgets its oldest lines: count only those that are new since the last time
count_log() {
	# shellcheck disable=SC2046
	set -- $(dmesg | awk -v from="$seen" '
		match($0, /^\[ *[0-9]+\.[0-9]+\]/) { t = substr($0, 2, RLENGTH - 2) + 0; if (t <= from) next; if (t > to) to = t
			if (/APP_FATAL/) c++; if (/WARNING: |Oops|BUG: |Unable to handle|rcu.*(stall|self-detected)|hard LOCKUP|soft lockup|blocked for more than/) f++ }
		END { if (to < from) to = from; printf "%d %d %.6f", c, f, to }')
	crash=$((crash + $1)) fault=$((fault + $2)) seen=$3
}

line() {
	count_log
	set -- - -
	[ ! -r "$D/switches" ] || set -- "$(sed -n 's/^gswipl .*used=\([0-9]*\).*/\1/p' "$D/switches")" "$(sed -n 's/^gswipr .*used=\([0-9]*\).*/\1/p' "$D/switches")"
	echo "up=$(seconds) time=$(date '+%F_%H:%M') mem=$(awk '/^MemAvailable/ { printf "%.1f", $2 / 1024 }' "$R/proc/meminfo") cpu=$(heat grx500) chip=$(heat wave600)" \
		"n24=$(iw dev phy0-ap0 station dump 2>/dev/null | grep -c '^Station') n5=$(iw dev phy1-ap0 station dump 2>/dev/null | grep -c '^Station')" \
		"crash=$crash fault=$fault stop=$([ -s "$R/etc/i29_net_stall.txt" ] && echo 1 || echo 0)" \
		"lan0_lost=$(val /sys/class/net/lan0/carrier_down_count) lan1_lost=$(val /sys/class/net/lan1/carrier_down_count)" \
		"lan0_in=$(mb lan0 rx) lan0_out=$(mb lan0 tx) lan1_in=$(mb lan1 rx) lan1_out=$(mb lan1 tx)" \
		"w24_in=$(mb phy0-ap0 rx) w24_out=$(mb phy0-ap0 tx) w5_in=$(mb phy1-ap0 rx) w5_out=$(mb phy1-ap0 tx)" \
		"$(awk '/^all / { for (i = 2; i <= NF; i++) { split($i, a, "="); if (a[1] == "waiting") w = a[2]; if (a[1] == "dropped") { n = split(a[2], b, ","); for (j = 1; j <= n; j++) d += b[j] } } }
			END { printf "waiting=%.0f dropped=%.0f", w, d }' "$D/queues" 2>/dev/null)" "left=$1 right=$2"
}

begin=$(seconds) n=0
while line; [ $((n * STEP)) -lt "$S" ]; do
	n=$((n + 1)) wait=$((begin + n * STEP - $(seconds)))
	[ "$wait" -le 0 ] || ${SLEEP:-sleep} "$wait"
done
