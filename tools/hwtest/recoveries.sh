#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Makes the Wi-Fi chip start again as after a crash of its firmware, many times, and checks that everything comes back (R8, G4).
# CUTS THE WI-FI of the house each time, for about 5 s, and devices take up to a minute to come back: agree on a time first,
# about one minute for each round. It must outlive the SSH session, so it runs in the background and writes a log:
#   cat tools/hwtest/recoveries.sh | ssh root@ROUTER 'cat > /tmp/recoveries.sh'
#   ssh root@ROUTER '(trap "" HUP; sh /tmp/recoveries.sh 100 > /tmp/recoveries.log 2>&1 < /dev/null &)'
#   ssh root@ROUTER 'tail -n 5 /tmp/recoveries.log'          until the line "== end"
#   "10 reload" in place of "100": a Wi-Fi reload comes one second into each recovery, the case of D11
# "buffers": what the packet hardware has left, about 9,200. If it falls round after round, a recovery loses some (A28).
# Stops at the first fault and changes nothing more, so that the i29 can be read as it is. A restart cures all that is known.
R=${ROOT:-}
N=${1:-10} HOW=${2:-alone}
case $N in ''|*[!0-9]*|0) echo "rounds: a whole number above 0" >&2; exit 2 ;; esac
case $HOW in alone|reload) ;; *) echo "alone, or reload" >&2; exit 2 ;; esac
T=; for f in "$R"/sys/bus/pci/devices/*/recovery_trigger; do [ ! -e "$f" ] || T=$f; done
[ -n "$T" ] || { echo "no recovery_trigger: the driver wave600_wifi does not run" >&2; exit 1; }

now() { cut -d' ' -f1 "$R/proc/uptime"; }
clients() { iw dev "$1" station dump 2>/dev/null | grep -c '^Station'; }
on_air() { iw dev "$1" info 2>/dev/null | grep -q channel; }
memory() { awk '/^MemAvailable/ { printf "%.1f", $2 / 1024 }' "$R/proc/meminfo"; }
buffers() { cat "$R"/sys/bus/platform/drivers/grx500-datapath/*/cpu_cost 2>/dev/null | sed -n 's/.*free_standard=\([0-9]*\).*/\1/p' | grep . || echo "-"; }
since() { dmesg | awk -v from="$1" 'match($0, /^\[ *[0-9]+\.[0-9]+\]/) && substr($0, 2, RLENGTH - 2) + 0 > from'; }
end() { echo "== end: $done of $N rounds, slowest recovery $slowest s, memory available $first MB before, $(memory) MB now, buffers $pool before, $(buffers) now"; exit "$1"; }
fault() { echo "FAULT  round $((done + 1)): $*"; echo "-- the kernel log since the start of this round"; since "$t0" | tail -n 40 | sed -E 's/(([0-9a-fA-F]{2}:){3})([0-9a-fA-F]{2}:){2}[0-9a-fA-F]{2}/\1xx:xx:xx/g'; end 1; }

done=0 slowest=0 first=$(memory) pool=$(buffers) empty=0
echo "== $N rounds, $HOW, $(date '+%F %H:%M'), clients $(clients phy0-ap0) + $(clients phy1-ap0)"
while [ "$done" -lt "$N" ]; do
	t0=$(now) a24=$(clients phy0-ap0) a5=$(clients phy1-ap0)
	echo 1 > "$T"
	if [ "$HOW" = reload ]; then ${SLEEP:-sleep} 1; wifi reload; fi

	i=0
	until since "$t0" | grep -q 'RECOVERY COMPLETED'; do
		i=$((i + 1)); [ "$i" -le 60 ] || fault "not finished after 60 s"
		${SLEEP:-sleep} 1
	done
	took=$(since "$t0" | awk -v from="$t0" '/RECOVERY COMPLETED/ { sub(/^\[ */, ""); printf "%.1f", $0 - from; exit }')
	slowest=$(printf '%s\n%s\n' "$slowest" "$took" | sort -n | tail -n 1)
	since "$t0" | grep -q 'NETWORK(S) LOST' && fault "a network did not come back"
	since "$t0" | grep -qE 'WARNING: |Oops|BUG: |Unable to handle' && fault "the kernel complains"

	# Both bands on the air again, then the devices: as many as before, or what is there after 90 s
	i=0
	until on_air phy0-ap0 && on_air phy1-ap0; do
		i=$((i + 1)); [ "$i" -le 60 ] || fault "a band is not on the air after 60 s"
		${SLEEP:-sleep} 1
	done
	i=0
	while b24=$(clients phy0-ap0) b5=$(clients phy1-ap0); [ $((b24 + b5)) -lt $((a24 + a5)) ] || [ "$i" -lt 20 ]; do
		i=$((i + 1)); [ "$i" -le 90 ] || break
		${SLEEP:-sleep} 1
	done
	done=$((done + 1))
	echo "$done/$N recovered in $took s, clients $a24 + $a5 before, $b24 + $b5 after $i s, memory $(memory) MB, buffers $(buffers)"
	# One device may choose the other band. Three rounds without anybody on a band that had some: the fault of D11
	if { [ "$a24" -gt 0 ] || [ "$empty" -gt 0 ]; } && [ "$b24" = 0 ] || { [ "$a5" -gt 0 ] || [ "$empty" -gt 0 ]; } && [ "$b5" = 0 ]; then
		empty=$((empty + 1)); [ "$empty" -lt 3 ] || fault "a band has had no device for three rounds: try with a phone next to the i29 (D11)"
	else
		empty=0
	fi
done
end 0
