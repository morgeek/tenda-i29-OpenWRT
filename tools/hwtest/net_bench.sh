#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Tries each switch of the packet path (T95, T96, T99, T100) in turn, measures, and puts everything back. Linux 6.12 only.
# Runs ON THE ROUTER, as root. Nothing is written outside /tmp, no service is restarted, no setting is saved.
#
#   ssh root@<i29> 'cat > /tmp/net_bench.sh' < tools/hwtest/net_bench.sh
#   ssh root@<i29> sh /tmp/net_bench.sh [-t SECONDS] [-r ROUNDS] [-c "CASE CASE..."]
#
# Start the traffic FIRST, between two PCs on either side of the i29, and let it run for longer than the test:
#   iperf3 -c <other PC> -P 4 -t 600
# Report: /tmp/net_bench.txt. It holds no address, no network name and no serial number.
#
# Whatever happens (end, Ctrl-C, SSH lost, kill -9), the switches go back to what they were: a second process watches.
set -u

SECONDS_=8 ROUNDS=2
CASES="base prefetch short light queues thread noqueue csum"
IF=${I29_BENCH_IF:-}		# interfaces to count, for the tests
ROOT=${I29_BENCH_ROOT:-}	# a false /sys and /proc, for the tests
OUT=${I29_BENCH_OUT:-/tmp/net_bench.txt}
TC=${I29_BENCH_TC:-tc}		# a false tc, for the tests: some busybox prefer their own to the one of the PATH
LIMIT=256			# buffers per output queue in the case "queues"
NOQUEUE=			# set when the case "noqueue" is asked for
RPS=				# set when the case "whole" is asked for

usage() {
	sed -n '2,/^set -u/p' "$0" | grep '^#' | cut -c3-
	cat <<'T'

Cases:
  base      as found
  prefetch  rx_prefetch: prefetch while copying a received frame
  short     tx_short_sync: write back only the bytes sent
  light     both
  queues    256 waiting buffers per output queue instead of 32
  thread    receive in a kernel thread instead of the interrupt's CPU
  noqueue   eth0 sends without fq_codel, which never has anything to hold back there: the switch has its own queues
  csum      checksum verdict of the switch, compared with software. Slower, on purpose: it only tells if "trust" is safe
  trust     uses that verdict. Not in the default list: only when csum shows no error, damaged frames included

Not in the default list either: the way of the frames through the i29 (short_path). First one at a time, in this order,
with somebody beside the i29. Watch the iperf3 window: a transfer that stops or a "lent" that stays above 0 ends the test.
  direct    a received frame goes straight to its port, instead of twice through the network stack
  lend      and is not copied on reception, if it only passes
  resend    and leaves in the buffer it came in: no copy at all

Nor the shortcut between two cables (shortcut): what goes from lan0 to lan1 or back no longer sees the network stack.
Alone, never with the three above. "cut" uses the buffers as today. "cutall" has the same open question as "resend":
  cut       a received frame leaves by the other cable in a copy
  cutall    in the buffer it came in: no copy at all

Nor the copy that does not first read the memory it overwrites (copy_prepare). Alone, or with another one ("cut+prepare"):
  prepare   for the frames that the i29 sends
  prepareall  for those it receives too

Nor the sharing of the received frames between CPUs (rx_spread), connection by connection. cpu0 only sorts them:
  spread    RPS stays as found: one CPU receives a frame, a second one forwards it. For a single connection
  whole     RPS off: the same CPU does both. For many connections

Several at once: join them with "+", for example  -c "base resend resend+spread resend+whole+noqueue"
T
	exit "${1:-0}"
}
while getopts t:r:c:h o; do
	case $o in
	t) SECONDS_=$OPTARG ;;
	r) ROUNDS=$OPTARG ;;
	c) CASES=$OPTARG ;;
	h) usage ;;
	*) usage 1 ;;
	esac
done
die() { echo "net_bench: $*" >&2; exit 1; }
case $SECONDS_$ROUNDS in *[!0-9]*) die "-t and -r take a number" ;; esac
[ "$SECONDS_" -ge 1 ] && [ "$ROUNDS" -ge 1 ] || die "-t and -r start at 1"

set -- "$ROOT"/sys/bus/platform/drivers/grx500-datapath/*/cpu_cost
[ -e "$1" ] || die "no cpu_cost here: this image does not have the patches of research/kernel-6.12/datapath/"
D=${1%/cpu_cost}
P=$ROOT/sys/module/grx500_datapath/parameters
NET=$ROOT/sys/class/net
THREADED=$NET/eth0/threaded
[ -n "$IF" ] || IF=$(cd "$NET" && ls -d lan[0-9]* phy*-ap* 2>/dev/null)
QUEUES=; [ ! -e "$D/queues" ] || QUEUES=$D/queues
RINGS=; [ ! -e "$D/rx_spread" ] || RINGS=$D/rx_spread
OTHERS=$(printf %x $(((1 << $(grep -c '^cpu[0-9]' "$ROOT/proc/stat")) - 2)))	# every CPU but cpu0, as in rps_cpus

for c in $(echo "$CASES" | tr + ' '); do
	case $c in
	base|prefetch|short|light|csum|trust) ;;
	queues) [ -e "$D/queues" ] || die "no 'queues' file: choose the cases with -c" ;;
	noqueue) $TC qdisc show dev eth0 2>/dev/null | grep -q " 0: root" || die "no tc command, or eth0 has settings of its own: choose the cases with -c"
		NOQUEUE=1 ;;
	direct|lend|resend) [ -e "$D/short_path" ] || die "no 'short_path' file: this image does not have the patch 0008" ;;
	cut|cutall) [ -e "$D/shortcut" ] || die "no 'shortcut' file: this image does not have the patch 0022" ;;
	prepare|prepareall) [ -e "$P/copy_prepare" ] || die "no 'copy_prepare' parameter: this image does not have the patch 0024" ;;
	spread|whole) [ -e "$D/rx_spread" ] || die "no 'rx_spread' file: this image does not have the patch 0014"
		[ "$OTHERS" != 0 ] || die "there is only one CPU"
		[ "$c" = spread ] || RPS=1 ;;
	thread) [ -e "$THREADED" ] || die "no $THREADED: choose the cases with -c" ;;
	*) die "unknown case: $c" ;;
	esac
done
T=$(mktemp -d /tmp/net_bench.XXXXXX) || exit 1

# ---- the switches ----
get() { cat "$1" 2>/dev/null; }
put() { [ ! -e "$1" ] || echo "$2" > "$1"; }
limits() { get "$D/queues" | sed -n 's/^queue=\([0-9]*\) .* limit=\([0-9]*\) .*/\1 \2/p'; }

PREFETCH0=$(get $P/rx_prefetch) SHORT0=$(get $P/tx_short_sync) PREPARE0=$(get $P/copy_prepare) THREAD0=$(get "$THREADED")
CSUM0=$(get "$D/rx_csum" | sed -n 's/^mode=\([0-9]\).*/\1/p')
PATH0=$(get "$D/short_path" | sed -n 's/^level=\([0-9]\).*/\1/p')
CUT0=$(get "$D/shortcut" | sed -n 's/^mode=\([0-9]\).*/\1/p')
SPREAD0=$(get "$D/rx_spread" | sed -n 's/^cpus=//p')
limits > "$T/limits"
for i in $IF; do
	f=$NET/$i/queues/rx-0/rps_cpus
	[ ! -e "$f" ] || echo "$f $(cat "$f")"
done > "$T/rps"
restore() {
	put "$D/shortcut" "${CUT0:-0}"
	put "$D/short_path" "${PATH0:-0}"
	put "$D/rx_spread" "${SPREAD0:-0}"
	[ -z "$RPS" ] || while read -r f m; do put "$f" "$m"; done < "$T/rps"
	[ -z "$NOQUEUE" ] || $TC qdisc del dev eth0 root 2>/dev/null	# back to the default, or already there
	put "$P/rx_prefetch" "$PREFETCH0"
	put "$P/tx_short_sync" "$SHORT0"
	put "$P/copy_prepare" "$PREPARE0"
	put "$D/rx_csum" "${CSUM0:-0}"
	put "$THREADED" "$THREAD0"
	put "$D/cpu_cost" 0
	while read -r q n; do echo "$q $n" > "$D/queues"; done < "$T/limits"
}
apply() { # one or more cases, joined by +
	for one in $(echo "$1" | tr + ' '); do switch "$one"; done
}
switch() {
	case $1 in
	prefetch) put "$P/rx_prefetch" Y ;;
	short) put "$P/tx_short_sync" Y ;;
	light) put "$P/rx_prefetch" Y; put "$P/tx_short_sync" Y ;;
	queues) while read -r q n; do [ "$n" -ge $LIMIT ] || echo "$q $LIMIT" > "$D/queues"; done < "$T/limits" ;;
	thread) put "$THREADED" 1 ;;
	csum) put "$D/rx_csum" 1 ;;
	trust) put "$D/rx_csum" 2 ;;
	noqueue) $TC qdisc replace dev eth0 root noqueue ;;
	direct) put "$D/short_path" 1 ;;
	lend) put "$D/short_path" 2 ;;
	resend) put "$D/short_path" 3 ;;
	cut) put "$D/shortcut" 1 ;;
	cutall) put "$D/shortcut" 2 ;;
	prepare) put "$P/copy_prepare" 1 ;;
	prepareall) put "$P/copy_prepare" 2 ;;
	spread) put "$D/rx_spread" "$OTHERS" ;;
	whole) put "$D/rx_spread" "$OTHERS"; while read -r f _; do put "$f" 0; done < "$T/rps" ;;
	esac
}

ncases=$(echo $CASES | wc -w)
length=$((ncases * ROUNDS * (SECONDS_ + SECONDS_ / 2 + 4)))
main=$$
trap 'exit 1' INT TERM HUP
trap 'restore; rm -rf "$T"' EXIT
# The watcher: restores if this script disappears, and ends it if it hangs
(
	trap '' INT TERM HUP
	left=$((length * 2 + 60))
	while kill -0 $main 2>/dev/null; do
		sleep 1
		left=$((left - 1))
		[ $left -gt 0 ] || kill -9 $main
	done
	[ ! -d "$T" ] || { restore; rm -rf "$T"; }
) </dev/null >/dev/null 2>&1 &

# ---- one reading: "name value" lines. One program only: the readings must not load what they measure ----
snap() {
	read -r t _ < "$ROOT/proc/uptime"
	echo "t ${t%.*}${t#*.}"		# hundredths of a second
	for i in $IF; do
		for f in rx_bytes tx_bytes rx_packets tx_packets rx_dropped tx_dropped; do
			[ ! -r "$NET/$i/statistics/$f" ] || { read -r n < "$NET/$i/statistics/$f"; echo "$i.$f $n"; }
		done
	done
	n=0 d=0 s=0
	while read -r a b c _; do n=$((n + 0x$a)) d=$((d + 0x$b)) s=$((s + 0x$c)); done < "$ROOT/proc/net/softnet_stat"
	echo "softnet_drop $d"; echo "softnet_squeeze $s"
	awk '
		function sum(s,   a, i, n, t) { n = split(s, a, ","); for (i = 1; i <= n; i++) t += a[i]; return t }
		/^cpu[0-9]* frames=.* dropped=/ { ring += substr($NF, 9); next }
		/^cpu[0-9]/ { s = 0; for (i = 2; i <= 9; i++) s += $i
			print $1 "_all", s; print $1 "_idle", $5 + $6; next }
		/=/ { split("", v); for (i = 1; i <= NF; i++) { n = index($i, "="); if (n) v[substr($i, 1, n - 1)] = substr($i, n + 1) } }
		/^queue=/ { print "q" v["queue"] "_drop", sum(v["dropped"]) + sum(v["port_dropped"]); print "q" v["queue"] "_in", v["in"] }
		/^all waiting=/ { print "all_drop", sum(v["dropped"]) }
		/^cpu sent=/ { print "cpu_sent", v["sent"]; print "no_buffer", v["no_buffer"]
			n = split(v["received"], a, ","); for (i = 1; i <= n; i++) print "colour" i - 1, a[i] }
		END { print "ring", ring + 0 }' "$ROOT/proc/stat" $QUEUES $RINGS
}

measure() { # $1 = case, $2 = round
	restore
	apply "$1"
	sleep 1
	snap > "$T/a"
	sleep "$SECONDS_"
	snap > "$T/b"
	# The stages in a second window: counting them has a cost of its own
	echo 1 > "$D/cpu_cost"
	sleep $((SECONDS_ / 2 + 1))
	get "$D/cpu_cost" > "$T/cost"
	get "$D/rx_csum" > "$T/csum"
	echo 0 > "$D/cpu_cost"
	awk -v name="$1" -v round="$2" '
		FNR == 1 { file++ }
		file == 1 { a[$1] = $2 }
		file == 2 { d = $2 - a[$1]; if (d < 0) d += 4294967296; v[$1] = d; if ($1 ~ /^q[0-9]*_drop$/) q[$1] = d }
		file == 3 && $1 ~ /^cpu[0-9]/ { split($3, x, "="); split($5, y, "="); frames[$2] += x[2]; ns[$2] += x[2] * y[2] }
		END {
			sec = v["t"] / 100; if (sec <= 0) sec = 1
			for (k in v) {
				if (k ~ /\.rx_bytes$/) rx += v[k]; else if (k ~ /\.tx_bytes$/) tx += v[k]
				else if (k ~ /\.rx_packets$/) f += v[k]; else if (k ~ /x_dropped$/) lost += v[k]
			}
			printf "R case=%s round=%s sec=%.2f in=%.1f out=%.1f kfps=%.2f", name, round, sec, rx * 8 / sec / 1e6, tx * 8 / sec / 1e6, f / sec / 1000
			for (c = 0; ("cpu" c "_all") in v; c++) {
				n = v["cpu" c "_all"]; if (!n) n = 1
				busy = 100 * (n - v["cpu" c "_idle"]) / n
				all += busy
				printf " cpu%d=%.0f", c, busy
				if (!c) first = busy
			}
			if (f) printf " us0=%.1f us=%.1f", first * 1e4 * sec / f, all * 1e4 * sec / f
			for (k in frames) if (frames[k]) printf " %s=%.0f", k, ns[k] / frames[k]
			for (k in q) printf " %s=%d", k, q[k]
			printf " ring=%d ifdrop=%d all_drop=%d no_buffer=%d squeeze=%d softdrop=%d colours=%d,%d,%d,%d\n", v["ring"], lost, v["all_drop"], v["no_buffer"],
				v["softnet_squeeze"], v["softnet_drop"], v["colour0"], v["colour1"], v["colour2"], v["colour3"]
		}' "$T/a" "$T/b" "$T/cost" >> "$T/results"
	[ "$1" != csum ] || sed "s/^/checksum, round $2: /" "$T/csum" >> "$T/notes"
	case $1 in *cut*) echo "shortcut, round $2: $(get "$D/shortcut")" >> "$T/notes" ;; esac
	case $1 in *direct*|*lend*|*resend*)
		echo "short path, round $2: $(get "$D/short_path")" >> "$T/notes"
		put "$D/short_path" 0; sleep 1
		echo "short path, round $2, one second after: $(get "$D/short_path")" >> "$T/notes" ;;
	esac
	tail -1 "$T/results" | sed 's/^R case=\([a-z+]*\) round=\([0-9]*\) sec=[^ ]* in=\([^ ]*\) .* cpu0=\([0-9]*\).*/\1 (round \2): \3 Mb\/s in, cpu0 \4 %/' >&2
}

temperature() { for h in "$ROOT"/sys/class/hwmon/hwmon*/temp1_input; do [ ! -r "$h" ] || echo "$(($(cat "$h") / 1000))"; done | tr '\n' ' '; }

echo "net_bench: $ncases cases, $ROUNDS rounds, about $((length / 60 + 1)) min. Report: $OUT" >&2
: > "$T/results"; : > "$T/notes"
t0=$(temperature)
r=1
while [ $r -le "$ROUNDS" ]; do
	for c in $CASES; do measure "$c" $r; done
	r=$((r + 1))
done
restore

{
	echo "i29 packet path, net_bench 2. Kernel $(uname -r), up $(cut -d. -f1 "$ROOT/proc/uptime") s, $SECONDS_ s per case, $ROUNDS rounds"
	echo "temperature (C) before: $t0 after: $(temperature)"
	for i in eth0 $IF; do
		[ ! -e "$NET/$i/queues/rx-0/rps_cpus" ] || echo "rps_cpus $i: $(cat "$NET/$i/queues/rx-0/rps_cpus")"
	done
	echo
	echo "us0 = time of cpu0 per frame, us = of all CPUs together (lower is better, also when the line limits the rate)."
	echo "The next columns are nanoseconds per frame and stage; poll contains the three rx ones. drop = frames lost in the output queues."
	echo "ring = frames that a CPU was too slow to take (rx_spread)."
	echo "Each figure is the mean of the rounds; +- is half the gap between the lowest and the highest round."
	echo
	awk '
		{ split("", v); for (i = 2; i <= NF; i++) { n = index($i, "="); v[substr($i, 1, n - 1)] = substr($i, n + 1) }
		  c = v["case"]; if (!(c in n_)) { order[++cases] = c } n_[c]++
		  v["drop"] = v["all_drop"]; for (k in v) if (k ~ /^q[0-9]*_drop$/) v["drop"] += v[k]
		  for (k in v) { x = v[k] + 0; id = c SUBSEP k; sum[id] += x
			if (n_[c] == 1 || x < lo[id]) lo[id] = x; if (n_[c] == 1 || x > hi[id]) hi[id] = x } }
		function mean(c, k) { return sum[c, k] / n_[c] }
		function gap(c, k) { return (hi[c, k] - lo[c, k]) / 2 }
		END {
			printf "%-9s %13s %6s %5s %5s %5s %5s %12s %12s %6s %7s %8s %9s %7s %7s %6s %5s %9s %7s\n", "case", "Mb/s in", "out", "cpu0", "cpu1", "cpu2", "cpu3", \
				"us0", "us", "poll", "rx_copy", "rx_stack", "rx_return", "tx_copy", "tx_sync", "drop", "ring", "no_buffer", "squeeze"
			for (i = 1; i <= cases; i++) { c = order[i]
				printf "%-9s %7.1f+-%-4.1f %6.1f %5.0f %5.0f %5.0f %5.0f %6.1f+-%-4.1f %6.1f+-%-4.1f %6.0f %7.0f %8.0f %9.0f %7.0f %7.0f %6.0f %5.0f %9.0f %7.0f\n", c, mean(c, "in"), gap(c, "in"), mean(c, "out"), \
					mean(c, "cpu0"), mean(c, "cpu1"), mean(c, "cpu2"), mean(c, "cpu3"), mean(c, "us0"), gap(c, "us0"), mean(c, "us"), gap(c, "us"), \
					mean(c, "poll"), mean(c, "rx_copy"), mean(c, "rx_stack"), mean(c, "rx_return"), mean(c, "tx_copy"), mean(c, "tx_sync"), \
					mean(c, "drop"), mean(c, "ring"), mean(c, "no_buffer"), mean(c, "squeeze")
				if (mean(c, "in") < 50) weak = 1 }
			if (weak) print "\nWARNING: less than 50 Mb/s received. Was iperf3 running? These figures say little."
		}' "$T/results"
	echo
	cat "$T/notes"
	echo "Raw results:"
	cat "$T/results"
	echo "Queues at the end:"
	get "$D/queues"
} > "$OUT"
echo "net_bench: done, everything is back as it was. Send $OUT" >&2
