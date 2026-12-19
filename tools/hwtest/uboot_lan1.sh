#!/bin/bash
# U-Boot recovery listener test on LAN1 (eth0_4), from the Mac and its USB-C Ethernet adapter.
# The only frame ever sent is the one of tools/tenda_probe.py: EtherType 0x5151, type 1 (request),
# restore_flag 0, no data. It cannot send firmware, so U-Boot cannot reach a flash erase.
# Everything seen on the cable is also recorded with tcpdump, for the report.
#
#   tools/hwtest/uboot_lan1.sh link  IFACE            LAN1 cable check while Linux runs (10 s, receive only)
#   tools/hwtest/uboot_lan1.sh listen IFACE [SECONDS] power-on capture, nothing sent (default 90 s)
#   tools/hwtest/uboot_lan1.sh probe  IFACE [SECONDS] power-on capture + requests (default 90 s, max 120)
#
# IFACE is the adapter (en5, en7...): `networksetup -listallhardwareports`. Never the Wi-Fi.
# The i29 MAC comes from I29_MAC, or is read over SSH when the i29 is up.
# After an ACK, U-Boot waits for data that never comes: CUT AND RESTORE THE POWER by hand.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/common.sh"
PROBE="$HERE/../tenda_probe.py"

mode=${1:-}; ifc=${2:-}; secs=${3:-90}
[ -n "$mode" ] && [ -n "$ifc" ] || { sed -n '2,14s/^# \{0,1\}//p' "$0"; exit 2; }
[ "$(uname)" = Darwin ] || die "macOS only (BPF); on Linux use tools/tenda_probe_linux.py"
case $secs in ''|*[!0-9]*) die "SECONDS must be a number";; esac
[ "$secs" -le 120 ] || die "at most 120 s"
ifconfig "$ifc" >/dev/null 2>&1 || die "no interface $ifc"
wifi=$(networksetup -listallhardwareports | grep -A1 -E 'Wi-Fi|AirPort' || true)
if grep -qx "Device: $ifc" <<< "$wifi"; then
	die "$ifc is the Wi-Fi: give the USB-C Ethernet adapter"
fi

OUT=$(i29_outdir uboot-lan1)
stamp=$(date +%Y%m%d-%H%M%S)

if [ -z "${I29_MAC:-}" ]; then
	I29_MAC=$( (i29_connect && i29 'cat /sys/class/net/br-lan/address') 2>/dev/null || true)
	[ -n "$I29_MAC" ] || die "i29 not reachable: set I29_MAC=58:d9:d5:..:..:.. (br-lan MAC, the one U-Boot uses)"
fi
grep -Eq '^([0-9a-f]{2}:){5}[0-9a-f]{2}$' <<< "$I29_MAC" || die "bad I29_MAC: $I29_MAC"

media() { ifconfig "$ifc" | grep -E 'status:|media:' | sed 's/^[[:space:]]*/  /'; }
filter="ether host $I29_MAC or ether proto 0x5151 or ether proto 0x5252"

case $mode in
link)
	note "adapter $ifc:"; media
	sudo -v
	note "10 s of receive only, frames from the i29 ($I29_MAC)"
	txt="$OUT/link-$stamp.txt"
	# shellcheck disable=SC2024 # the output file belongs to the user, on purpose
	sudo tcpdump -i "$ifc" -n -e -c 50 "ether src $I29_MAC" 2>/dev/null > "$txt" & p=$!
	sleep 10; sudo kill "$p" 2>/dev/null || true; wait "$p" 2>/dev/null || true
	n=$(grep -c . "$txt" || true)
	if grep -q 'status: active' <<< "$(ifconfig "$ifc")"; then
		echo "LAN1 link: UP ($(ifconfig "$ifc" | sed -n 's/.*media: .*(\(.*\)).*/\1/p'))"
	else
		echo "LAN1 link: DOWN (no cable detected by the adapter)"
	fi
	echo "Frames from the i29 in 10 s: $n (some expected: LAN1 is in the bridge, so broadcasts come out of it)"
	echo "Confirm on the router with: tools/hwtest/link_check.sh snapshot  (eth0_4 must read carrier=1)"
	;;
listen|probe)
	[ -f "$PROBE" ] || die "missing $PROBE"
	note "adapter $ifc:"; media
	sudo -v
	pcap="$OUT/$mode-$stamp.pcap"; log="$OUT/$mode-$stamp.log"
	sudo tcpdump -i "$ifc" -n -U -w "$pcap" "$filter" 2>/dev/null & tpid=$!
	sleep 1
	cat <<EOF

  >>> NOW: plug the PoE injector's power back in (the i29 must have been OFF).
  >>> U-Boot listens about 5 s, after its 5 s countdown: roughly 10 to 20 s after power-on.
  >>> Keep the Mac's cable in LAN1, the injector's cable in LAN0.

EOF
	args=("$ifc" "$I29_MAC" --duration "$secs")
	[ "$mode" = listen ] && args+=(--listen-only)
	sudo python3 -I "$PROBE" "${args[@]}" 2>&1 | tee "$log" || true
	sudo kill "$tpid" 2>/dev/null || true; wait "$tpid" 2>/dev/null || true
	sudo chown "$(id -u)" "$pcap" 2>/dev/null || true
	echo
	frames=$(tcpdump -r "$pcap" -n 2>/dev/null | wc -l | tr -d ' ')
	from=$(tcpdump -r "$pcap" -n -e "ether src $I29_MAC" 2>/dev/null | wc -l | tr -d ' ')
	echo "Recorded: $frames frames, $from from the i29. Files: $log $pcap"
	if grep -q 'ACK received' "$log"; then
		echo "RESULT: U-Boot ANSWERED on LAN1. Gate G2 handshake proven."
		echo "        The i29 now waits in upgrade mode: cut and restore its power by hand."
	elif grep -q ' RX ' "$log"; then
		echo "RESULT: frames of type 0x5151/0x5252 or 0x0000 from the i29 seen, but no ACK: keep the files for analysis."
	elif [ "$from" -gt 0 ]; then
		echo "RESULT: the i29 talked on LAN1 (Linux at least) but U-Boot did not answer."
		echo "        Check the timing (start before power-on) and try once more."
	else
		echo "RESULT: nothing from the i29 on LAN1. Link up? (tools/hwtest/uboot_lan1.sh link $ifc)"
	fi
	;;
*) die "mode must be link, listen or probe" ;;
esac
