#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Counts cold starts (R1, G2: 30 of one image). Runs on the computer; somebody cuts the power of the i29 when it says so.
#   I29_TARGET=root@ROUTER sh tools/hwtest/cold_boots.sh 30 | tee cold.txt          (I29_KEY: see common.sh)
#   CUT='command' as well: it cuts the power, waits 10 s and gives it back (a PoE switch or a plug that takes orders)
# NEVER cut before it says so: three starts in a row that the boot guard has not confirmed lead to the rescue system.
# After each start it only reads: SSH, the boot guard, both bands, the kernel log. About four minutes a start.
N=${1:-30}
case $N in ''|*[!0-9]*|0) echo "starts: a whole number above 0" >&2; exit 2 ;; esac
# The i29 takes 6 new SSH connections a minute at most, so one every 12 s
run() { ssh -o BatchMode=yes -o ConnectTimeout=8 ${I29_KEY:+-i "$I29_KEY" -o IdentitiesOnly=yes} "${I29_TARGET:-i29}" "$1" 2>/dev/null; }
pause() { ${SLEEP:-sleep} "$1"; }
READ='cat /proc/sys/kernel/random/boot_id; cut -d. -f1 /proc/uptime; sed -n "s/.*i29\.why=\([a-z]*\).*/\1/p" /proc/cmdline | grep . || echo unknown
	i29-state status; for i in phy0-ap0 phy1-ap0; do iw dev $i info 2>/dev/null | grep -c channel; done
	dmesg | grep -cE "APP_FATAL|WARNING: |Oops|BUG: |Unable to handle"'

old=$(run 'cat /proc/sys/kernel/random/boot_id') || { echo "no SSH to ${I29_TARGET:-i29} with a key" >&2; exit 1; }
good=0 n=0
while [ "$n" -lt "$N" ]; do
	n=$((n + 1))
	if [ -n "${CUT:-}" ]; then sh -c "$CUT" >/dev/null || { echo "the command that cuts the power failed" >&2; exit 1; }
	else printf '\a>>> %s/%s: cut the power now, wait 10 s, give it back\n' "$n" "$N" >&2; fi
	i=0
	while id=$(run 'cat /proc/sys/kernel/random/boot_id'); [ -z "$id" ] || [ "$id" = "$old" ]; do
		i=$((i + 1)); [ "$i" -le 75 ] || { echo "$n/$N FAIL no new start seen in 15 minutes"; exit 1; }
		pause 12
	done
	# The guard is told after two minutes; the first devices are back by then
	i=0
	until said=$(run "$READ"); case $said in *", 0 attempt(s) not confirmed"*) ;; *) false ;; esac; do
		i=$((i + 1)); [ "$i" -le 20 ] || break
		pause 12
	done
	old=$id
	printf '%s\n' "$said" | awk -v n="$n" -v of="$N" '
		NR == 2 { up = $1 } NR == 3 { why = $1 } NR == 4 { guard = $0 } NR == 5 { a = $1 } NR == 6 { b = $1 } NR == 7 { bad = $1 }
		END {
			ok = guard ~ /main system, 0 attempt/ && a && b && bad == 0 && (why == "normal" || why == "unknown")
			printf "%d/%d %s started as \"%s\", guard: %s, bands on the air: %d, bad lines in the kernel log: %d, read after %d s\n", n, of, ok ? "PASS" : "FAIL", why, guard ? guard : "no answer", (a > 0) + (b > 0), bad, up
			exit !ok
		}' && good=$((good + 1))
done
echo "== $good of $N cold starts are good"
[ "$good" = "$N" ]
