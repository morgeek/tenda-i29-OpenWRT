#!/bin/bash
# Reference of the Ethernet switch at work on Tenda's stock system (task N7 of docs/history/FIRST_BOOT_ODDS_6.12.md), read on the
# running i29 (4.9 kernel with the Pro stack), to compare with what Linux 6.12 does with the same hardware.
# Needs no serial console. ONLY commands that read: switch_cli *_GET and *_READ, dmesg, /proc, /sys, ip, ethtool (show
# options), debugfs files. Nothing is written to flash, to /etc, to /overlay or to a register, no counter is cleared:
# a restart undoes everything (there is nothing to undo).
#
#   tools/hwtest/switch_probe.sh list           print the exact command list, run nothing (for the maintainer's OK)
#   tools/hwtest/switch_probe.sh read           collect everything on the router (about 30 s), keep read.txt
#   tools/hwtest/switch_probe.sh read --mask    the same, but every MAC address is cut down to xx:xx:xx:xx:xx:LL (last
#                                               byte kept) BEFORE it is shown or saved: the clear text never reaches the Mac
#
# The report goes to $I29_OUT/eth/read.txt (outside the repository). Only a --mask report may be copied to
# tests/fixtures/stock-eth-<date>/. Syntax of every switch_cli line was already run on this router, see
# tests/fixtures/stock-2026-12-16/2-gswip/ of the branch legacy. Sent with `i29 'sh -s'`, like clock_probe.sh.
set -euo pipefail
. "$(cd "$(dirname "$0")" && pwd)/common.sh"

# On the router (BusyBox ash). I29_SYSROOT, I29_SWITCH_CLI, I29_IP, I29_ETHTOOL, I29_DMESG, I29_GAP and I29_LIST exist
# for the offline test only.
remote_read() {
	cat <<'EOF'
SYS=${I29_SYSROOT:-}; SW=${I29_SWITCH_CLI:-switch_cli}; IPC=${I29_IP:-ip}; ET=${I29_ETHTOOL:-ethtool}
DM=${I29_DMESG:-dmesg}; GAP=${I29_GAP:-10}; LIST=${I29_LIST:-}
run() { # $@ = one command that only reads: shown first, then its output; a missing tool or a failure is only noted
  echo "\$ $*"
  [ -n "$LIST" ] && return 0
  if command -v "$1" >/dev/null 2>&1; then "$@" 2>&1 || echo "[exit $?]"; else echo "[missing: $1]"; fi
}
show() { # $@ = a file to cat, if it is there
  echo "\$ cat $1"
  [ -n "$LIST" ] && return 0
  if [ -r "$1" ]; then cat "$1" 2>&1 || echo "[exit $?]"; else echo "[missing: $1]"; fi
}
echo "== date"; run date; show "$SYS/proc/uptime"
echo "== switch_cli (dev=0 is the left switch, dev=1 the right one)"
for dev in 0 1; do
  for c in GSW_VERSION_GET GSW_CAP_GET GSW_CFG_GET GSW_CPU_PORT_CFG_GET GSW_MDIO_CFG_GET GSW_MONITOR_PORT_CFG_GET \
           GSW_MULTICAST_SNOOP_CFG_GET GSW_PMAC_GLBL_CFG_GET GSW_QOS_FLOWCTRL_CFG_GET GSW_QOS_STORM_CFG_GET \
           GSW_QOS_WRED_CFG_GET GSW_SVLAN_CFG_GET GSW_TRUNKING_CFG_GET GSW_VLAN_PORT_MEMBER_READ \
           GSW_MAC_TABLE_ENTRY_READ GSW_MULTICAST_TABLE_ENTRY_READ GSW_MULTICAST_ROUTER_PORT_READ; do
    run "$SW" dev=$dev $c
  done
  for v in 0 1 2 3 4 5 10 20 100; do run "$SW" dev=$dev GSW_VLAN_ID_GET nVId=$v; done
  for c in GSW_PORT_CFG_GET GSW_PORT_LINK_CFG_GET GSW_RMON_PORT_GET GSW_STP_PORT_CFG_GET GSW_VLAN_PORT_CFG_GET \
           GSW_QOS_PORT_CFG_GET; do
    for p in 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do run "$SW" dev=$dev $c nPortId=$p; done
  done
done
echo "== dmesg, the Ethernet part"
echo "\$ $DM | grep -iE 'gsw|eth|phy|xrx500|pae|ppa|mdio|gphy|link is'"
if [ -n "$LIST" ]; then :; elif command -v "$DM" >/dev/null 2>&1; then
  "$DM" 2>&1 | grep -iE 'gsw|eth|phy|xrx500|pae|ppa|mdio|gphy|link is' || true
else echo "[missing: $DM]"; fi
echo "== interrupts, twice, $GAP s apart"
show "$SYS/proc/interrupts"
[ -n "$LIST" ] || sleep "$GAP"
show "$SYS/proc/interrupts"
echo "== network interfaces"
run "$IPC" -d link
show "$SYS/proc/net/dev"
if [ -n "$LIST" ]; then ifs="eth1 eth0_4"; else
  ifs=""; for d in "$SYS"/sys/class/net/eth*; do [ -e "$d" ] && ifs="$ifs ${d##*/}"; done
fi
for i in $ifs; do
  for o in "" -i -S -k -a; do run "$ET" $o "$i"; done
done
echo "== debugfs (only if it is mounted)"
if [ -n "$LIST" ] || [ -d "$SYS/sys/kernel/debug" ]; then
  for f in "$SYS"/sys/kernel/debug/pinctrl/*/pinmux-pins "$SYS/sys/kernel/debug/gpio" "$SYS/sys/kernel/debug/clk/clk_summary"; do
    show "$f"
  done
else echo "[debugfs not mounted]"; fi
echo "== end"
EOF
}

# MAC addresses cut down to the last byte, the same way everywhere in one report
mask() { sed -E 's/([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})/xx:xx:xx:xx:xx:\2/g'; }

case "${1:-}" in
	list)
		remote_read | I29_LIST=1 sh -s ;;
	read)
		OUT=$(i29_outdir eth)
		i29_connect
		if [ "${2:-}" = "--mask" ]; then
			remote_read | i29 'sh -s' | mask | tee "$OUT/read.txt"
		else
			remote_read | i29 'sh -s' | tee "$OUT/read.txt"
		fi
		i29_close ;;
	*) sed -n '2,13s/^# \{0,1\}//p' "$0"; exit 2 ;;
esac
