#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Not a measurement: carries TCP frames in every way that differs for the short way of ../0008 to ../0012, and refuses any frame
# lost or damaged, any buffer that does not come back and any line that the caches and the hardware see differently.
# Usage: check.sh PORT KERNEL OPTIMISATION OUT      as run.sh. JOBS= machines at a time (4), LEVELS= values of short_path
set -u
here=$(cd "$(dirname "$0")" && pwd)
port=$1 kernel=$2 opt=$3 out=$4 jobs=${JOBS:-4} n=0
mkdir -p "$out"
set --
for level in ${LEVELS:-1 2 3}; do
	# flood: each frame leaves by two ports. tap: tcpdump. peek: a filter of the bridge
	for way in cable "wifi" "wifi up" "flood" "tap short" "wifi flood tap peek"; do
		name=$out/$level-$(echo "$way" | tr ' ' '-')
		sh "$here/run.sh" "$port" "$kernel" "$opt" "$name" "40 32 4 path=$level $way" > "$name.log" 2>&1 &
		set -- "$@" "$name"
		n=$((n + 1))
		[ $((n % jobs)) -ne 0 ] || wait
	done
done
wait
python3 "$here/report.py" --check "$@"
