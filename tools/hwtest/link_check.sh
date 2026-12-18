#!/bin/bash
# Cable test helper: link state of LAN0 (eth1, PoE/DATA socket) and LAN1 (eth0_4), read on the router.
# Read-only: sysfs, ethtool (no setting), `switch_cli ... GSW_RMON_PORT_GET`, logread. The watcher
# runs on the router from /tmp (RAM) so it keeps recording while a cable is out and SSH is down.
#
#   tools/hwtest/link_check.sh snapshot          one full reading, with a verdict per socket
#   tools/hwtest/link_check.sh start [SECONDS]   start the watcher on the router (default 1800 s, max 7200)
#   tools/hwtest/link_check.sh fetch             copy the watcher log to the Mac and summarise it
#   tools/hwtest/link_check.sh stop              stop the watcher early (the log stays)
#
# Settings: see tools/hwtest/common.sh (I29_TARGET, I29_KEY, I29_OUT).
set -euo pipefail
. "$(cd "$(dirname "$0")" && pwd)/common.sh"

OUT=$(i29_outdir links)
WATCH=/tmp/i29-linkwatch

remote_snapshot() {
	cat <<'EOF'
echo "== date"; date; cut -d' ' -f1 /proc/uptime
for i in eth1 eth0_4; do
  d=/sys/class/net/$i
  [ -d $d ] || { echo "LINK $i absent"; continue; }
  echo "LINK $i carrier=$(cat $d/carrier 2>/dev/null) speed=$(cat $d/speed 2>/dev/null) duplex=$(cat $d/duplex 2>/dev/null) changes=$(cat $d/carrier_changes 2>/dev/null) rxerr=$(cat $d/statistics/rx_errors) crc=$(cat $d/statistics/rx_crc_errors 2>/dev/null) frame=$(cat $d/statistics/rx_frame_errors 2>/dev/null) rx=$(cat $d/statistics/rx_packets) tx=$(cat $d/statistics/tx_packets)"
done
echo "== ethtool"
for i in eth1 eth0_4; do echo "-- $i"; ethtool $i 2>&1 | grep -iE 'advertised|speed|duplex|auto-neg|link detected|phyad'; done
echo "== switch error counters (non-zero only; dev=0 is switch L, dev=1 switch R)"
for dev in 0 1; do for p in 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
  switch_cli dev=$dev GSW_RMON_PORT_GET nPortId=$p 2>/dev/null \
    | tr -s ' \t' ' ' | grep -iE 'FCS|Error|Collision|Align' | grep -v ': 0$' | sed "s/^/dev$dev port$p /"
done; done
echo "== log (link events)"
logread 2>/dev/null | grep -iE 'eth1|eth0_4|gphy|link is|link (up|down|becomes)' | tail -20
EOF
}

remote_watcher() {
	cat <<'EOF'
# i29 link watcher, read-only. $1 = seconds.
end=$(( $(cut -d. -f1 /proc/uptime) + $1 )); p=""; n=0
r() { cat "$1" 2>/dev/null || echo -; }
echo "start $(date) for $1 s"
while [ "$(cut -d. -f1 /proc/uptime)" -lt "$end" ]; do
  s=""
  for i in eth1 eth0_4; do d=/sys/class/net/$i
    s="$s $i=$(r $d/carrier)/$(r $d/speed)/$(r $d/duplex)/chg$(r $d/carrier_changes)/err$(r $d/statistics/rx_errors)"
  done
  if [ "$s" != "$p" ] || [ $((n % 60)) = 0 ]; then echo "$(date +%H:%M:%S) up=$(cut -d. -f1 /proc/uptime)$s"; p="$s"; fi
  n=$((n+1)); sleep 1
done
echo "end $(date)"
EOF
}

verdict() { # reads LINK lines
	while read -r _ ifc rest; do
		local name carrier speed duplex
		case $ifc in eth1) name="LAN0 (PoE/DATA, eth1)";; eth0_4) name="LAN1 (eth0_4)";; *) name=$ifc;; esac
		carrier=$(echo "$rest" | sed -n 's/.*carrier=\([^ ]*\).*/\1/p')
		speed=$(echo "$rest" | sed -n 's/.*speed=\([^ ]*\).*/\1/p')
		duplex=$(echo "$rest" | sed -n 's/.*duplex=\([^ ]*\).*/\1/p')
		if [ "$carrier" != 1 ]; then echo "  $name: NO LINK"
		elif [ "$speed" = 1000 ]; then echo "  $name: OK, 1 Gb/s $duplex"
		elif [ "$speed" = 100 ]; then echo "  $name: 100 Mb/s $duplex. Gigabit needs all 4 pairs: a broken pair or a 10/100-only part (injector, coupler, switch port) is in the path"
		else echo "  $name: link at ${speed} Mb/s $duplex: bad cable or contact"
		fi
	done
}

case "${1:-}" in
snapshot)
	i29_connect
	f="$OUT/snapshot-$(date +%Y%m%d-%H%M%S).txt"
	remote_snapshot | i29 'sh -s' > "$f" 2>&1 || die "reading failed, partial output in $f"
	grep '^LINK' "$f"
	echo "Verdict:"; grep '^LINK' "$f" | verdict
	if grep -q '^dev[01] port' "$f"; then echo "Switch error counters not at zero:"; grep '^dev[01] port' "$f"; fi
	echo "Saved: $f"
	;;
start)
	secs=${2:-1800}
	case $secs in ''|*[!0-9]*) die "SECONDS must be a number";; esac
	[ "$secs" -le 7200 ] || die "at most 7200 s"
	i29_connect
	remote_watcher | i29 "cat > $WATCH.sh"
	i29 "if [ -f $WATCH.pid ] && kill -0 \$(cat $WATCH.pid) 2>/dev/null; then echo 'already running'; exit 1; fi
	     (trap '' HUP; exec sh $WATCH.sh $secs) > $WATCH.log 2>&1 < /dev/null & echo \$! > $WATCH.pid; echo started pid \$(cat $WATCH.pid)"
	note "watcher runs for $secs s on the router; it keeps going without SSH. Later: $0 fetch"
	;;
fetch)
	i29_connect
	f="$OUT/watch-$(date +%Y%m%d-%H%M%S).log"
	i29 "cat $WATCH.log" > "$f" || die "no log on the router (rebooted? /tmp is RAM)"
	cat "$f"
	echo "Summary:"
	for i in eth1 eth0_4; do
		changes=$(grep -o " $i=[^ ]*" "$f" | sed -n 's/.*chg\([0-9-]*\).*/\1/p' | sort -n | uniq | tr '\n' ' ')
		speeds=$(grep -o " $i=[^ ]*" "$f" | awk -F/ '$1 ~ /=1$/ {print $2}' | sort -n | uniq | tr '\n' ' ')
		echo "  $i: carrier_changes seen: ${changes:-none}; speeds while up: ${speeds:-never up}"
	done
	echo "Saved: $f"
	;;
stop)
	i29_connect
	i29 "[ -f $WATCH.pid ] && kill \$(cat $WATCH.pid) 2>/dev/null; rm -f $WATCH.pid; echo stopped"
	;;
*)
	sed -n '2,11s/^# \{0,1\}//p' "$0"; exit 2
	;;
esac
