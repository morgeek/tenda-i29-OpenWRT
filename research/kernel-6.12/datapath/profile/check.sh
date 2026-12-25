#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Not a measurement: carries TCP frames in every way that differs for the short way of ../0008 to ../0012, the shortcut of
# ../0022 and the copy of ../0024,
# and refuses any frame lost, damaged or overtaken, any buffer that does not come back and any line that the caches and the hardware
# see differently.
# Usage: check.sh PORT KERNEL OPTIMISATION OUT      as run.sh. JOBS= machines at a time (4), SWITCHES= other ones than below
set -u
here=$(cd "$(dirname "$0")" && pwd)
port=$1 kernel=$2 opt=$3 out=$4 jobs=${JOBS:-4} n=0
mkdir -p "$out"
CHECK=1; export CHECK
# The first run builds the module, the others use it
sh "$here/run.sh" "$port" "$kernel" "$opt" "$out/0-cable" "40 32 4" > "$out/0-cable.log" 2>&1 || { cat "$out/0-cable.log"; exit 1; }
BUILT=$out/0-cable; export BUILT
set -- "$out/0-cable"
for switch in ${SWITCHES:-path=1 path=2 path=3 cut=1 cut=2 prepare=2 cut=2+prepare=2}; do
	# flood: each frame leaves by two ports. tap: tcpdump. peek: a filter of the bridge. slow: a client on the Wi-Fi takes
	# nothing for a while. stray: frames of a port without an interface. filter: the bridge filters VLANs
	for way in cable "wifi" "wifi up" "flood" "tap short" "wifi flood tap peek" "v6" "v6 wifi up" "vlan" "v6 vlan wifi" "slow" "stray filter"; do
		name=$out/$(echo "$switch-$way" | tr ' ' '-' | tr -d =)
		bursts=40
		[ "$way" != slow ] || bursts=100	# more frames than may be lent
		sh "$here/run.sh" "$port" "$kernel" "$opt" "$name" "$bursts 32 4 $switch $way" > "$name.log" 2>&1 &
		set -- "$@" "$name"
		n=$((n + 1))
		[ $((n % jobs)) -ne 0 ] || wait
	done
done
wait
python3 "$here/report.py" --check "$@"
