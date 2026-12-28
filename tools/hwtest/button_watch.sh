#!/bin/bash
# Reset button test: record the button's GPIO while the owner presses it (verdict 3 of
# docs/history/ANTIBRICK_READONLY_2026-12-16.md). Read-only: the GPIO1 input register 0x16c00104 through the
# stock `/usr/sbin/mem -d` (display mode, never -w), debugfs, LED sysfs, logread. The recorder runs on
# the router from /tmp (RAM), about 5 readings a second.
#
#   tools/hwtest/button_watch.sh check            one reading; the button must read 1 (released)
#   tools/hwtest/button_watch.sh start [SECONDS]  start the recorder (default 120 s, max 600)
#   tools/hwtest/button_watch.sh fetch            copy the log, list each press and its length
#   tools/hwtest/button_watch.sh stop             stop the recorder early
#   tools/hwtest/button_watch.sh live [SECONDS]   the same readings, streamed to the Mac (default 60 s):
#                                                 for the last test, whose reboot empties /tmp
#
# Bit 2 of 0x16c00104 = gpio-450 = reset button, 1 released, 0 pressed (expected, not yet proven).
# With the stock /etc/rc.button/reset: < 3 s toggles the green LED, 8 s held = FACTORY RESET.
# This script never asks for a long press; the bench procedure says when, if ever.
set -euo pipefail
. "$(cd "$(dirname "$0")" && pwd)/common.sh"

OUT=$(i29_outdir button)
REC=/tmp/i29-button

remote_read() {
	cat <<'EOF'
rd() {
  # the address is removed first, so only the value is left whatever the layout of mem's output
  v=$(/usr/sbin/mem -d -s 0x16c00104 -r 1 -u 2>/dev/null | tr '\n' ' ' | sed 's/16[cC]00104//g' \
      | grep -oE '[0-9a-fA-F]{8}' | tail -1); [ -n "$v" ] && v=0x$v
  g=$(grep 'gpio-450' /sys/kernel/debug/gpio 2>/dev/null | grep -oE ' (hi|lo) *$' | tr -d ' ')
  l=$(cat /sys/class/leds/green_led/brightness 2>/dev/null)
  b=-; [ -n "$v" ] && b=$(( (v >> 2) & 1 ))
  echo "reg=${v:--} bit2=$b debugfs=${g:--} green=${l:--}"
}
EOF
}

remote_loop() { # $1 on the router = seconds
	cat <<'EOF'
end=$(( $(cut -d. -f1 /proc/uptime) + $1 )); p=""
command -v usleep >/dev/null && nap="usleep 200000" || nap="sleep 1"
echo "start $(date) for $1 s, $nap"
while [ "$(cut -d. -f1 /proc/uptime)" -lt "$end" ]; do
  s=$(rd)
  if [ "$s" != "$p" ]; then echo "$(cut -d' ' -f1 /proc/uptime) $s"; p="$s"; fi
  $nap
done
echo "end $(date)"
EOF
}

case "${1:-}" in
check)
	i29_connect
	line=$( { remote_read; echo rd; } | i29 'sh -s')
	echo "$line"
	case $line in
		*"bit2=1 debugfs=hi"*) echo "OK: button reads released, register and debugfs agree. Ready." ;;
		*"bit2=0"*) die "the button reads PRESSED at rest: stop, do not go on" ;;
		*) die "unexpected reading: keep it for analysis, do not go on" ;;
	esac
	;;
start)
	secs=${2:-120}
	case $secs in ''|*[!0-9]*) die "SECONDS must be a number";; esac
	[ "$secs" -le 600 ] || die "at most 600 s"
	i29_connect
	{ remote_read; remote_loop; } | i29 "cat > $REC.sh"
	i29 "if [ -f $REC.pid ] && kill -0 \$(cat $REC.pid) 2>/dev/null; then echo 'already running'; exit 1; fi
	     (trap '' HUP; exec sh $REC.sh $secs) > $REC.log 2>&1 < /dev/null & echo \$! > $REC.pid; echo started pid \$(cat $REC.pid)"
	note "recording for $secs s. Press the button 1 to 2 s, release, wait 5 s, press 1 to 2 s again. NEVER 8 s."
	;;
fetch)
	i29_connect
	f="$OUT/button-$(date +%Y%m%d-%H%M%S).log"
	{ i29 "cat $REC.log"; echo "== logread"; i29 "logread 2>/dev/null | grep -E 'i29-button|RESET BUTTON|FACTORY' | tail -20"; } > "$f" \
		|| die "no log on the router"
	cat "$f"
	echo "Presses (bit 2 going to 0 then back to 1):"
	awk '$1 ~ /^[0-9.]+$/ {
		split($3, a, "="); b = a[2]
		if (b == "0" && down == "") { down = $1; reg = $2; dbg = $4 }
		if (b == "1" && down != "") { printf "  held %.1f s  (%s %s while pressed)\n", $1 - down, reg, dbg; n++; down = "" }
	} END { if (!n) print "  none seen: was the recorder running during the press?" }' "$f"
	echo "Saved: $f"
	;;
stop)
	i29_connect
	i29 "[ -f $REC.pid ] && kill \$(cat $REC.pid) 2>/dev/null; rm -f $REC.pid; echo stopped"
	;;
live)
	secs=${2:-60}
	case $secs in ''|*[!0-9]*) die "SECONDS must be a number";; esac
	[ "$secs" -le 600 ] || die "at most 600 s"
	i29_connect
	f="$OUT/live-$(date +%Y%m%d-%H%M%S).log"
	{ remote_read; remote_loop; } | i29 "cat > $REC-live.sh"
	note "streaming to $f; the stream stops by itself if the i29 reboots"
	i29 "sh $REC-live.sh $secs; logread 2>/dev/null | grep -E 'i29-button|RESET BUTTON|FACTORY' | tail -5" 2>&1 \
		| while IFS= read -r l; do echo "$(date +%H:%M:%S) $l"; done | tee "$f" || true
	;;
*)
	sed -n '2,16s/^# \{0,1\}//p' "$0"; exit 2
	;;
esac
