#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Tries one way of sharing the network load between the CPUs while a transfer crosses the i29, reads the load with
# path_load.sh, then puts the former setting back. Changes /sys only: nothing is saved, no interface is restarted.
# Usage, on the router, with path_load.sh in the same folder:  sh rps_try.sh now|e|c|line|flow [seconds, 20]
#   now    the present setting, to compare
#   e      the masks of the images up to PR 96: the ports' frames to cpu1, cpu2 and cpu3
#   c      the ports' frames to cpu2 and cpu3 only: cpu1, which shares a core with cpu0, stays free
#   line   cpu0 copies, cpu1 checks and groups, cpu2 and cpu3 forward
#   flow   cpu0 copies, one CPU does the rest for each connection
# If it is killed with -9: /etc/init.d/packet_steering restart
NET=${ROOT:-}/sys/class/net
case ${1:-} in
now) eth=; lan= ;;
e) eth=0; lan=e ;;
c) eth=0; lan=c ;;
line) eth=2; lan=c ;;
flow) eth=e; lan=0 ;;
*) sed -n 's/^# \{0,1\}//p' "$0" >&2; exit 1 ;;
esac
E0=$NET/eth0/queues/rx-0/rps_cpus L0=$NET/lan0/queues/rx-0/rps_cpus L1=$NET/lan1/queues/rx-0/rps_cpus
for f in "$E0" "$L0" "$L1"; do [ -w "$f" ] || { echo "cannot write $f" >&2; exit 1; }; done
e0=$(cat "$E0") l0=$(cat "$L0") l1=$(cat "$L1")
restore() {
	echo "$e0" > "$E0"; echo "$l0" > "$L0"; echo "$l1" > "$L1"
	echo "back to: eth0=$(cat "$E0") lan0=$(cat "$L0") lan1=$(cat "$L1")"
}
trap 'exit 1' INT TERM HUP
trap restore EXIT
if [ -n "$eth" ]; then echo $eth > "$E0"; echo $lan > "$L0"; echo $lan > "$L1"; sleep 3; fi
echo "RPS: eth0=$(cat "$E0") lan0=$(cat "$L0") lan1=$(cat "$L1")"
sh "$(dirname "$0")/path_load.sh" "${2:-20}" "$1"
