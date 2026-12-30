#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Read-only baseline & F12 Router Mode readiness probe for Tenda i29 V1.0 (OpenWrt 25.12 / Linux 6.12).
# Measures RAM headroom, slab usage, conntrack load, offload flags, and top RSS daemons
# without printing MAC addresses, LAN IPs, SSIDs, or credentials.
#
# Usage:
#   sh tools/f12_router_bench.sh          # human-readable report
#   sh tools/f12_router_bench.sh --json   # single-line JSON for before/after comparison
set -eu

JSON=0
[ "${1:-}" = "--json" ] && JSON=1

mem_kb() {
	awk -v k="$1:" '$1 == k { print $2; found=1; exit } END { if (!found) print 0 }' /proc/meminfo
}

read_num() {
	[ -r "$1" ] && tr -d ' \t\r\n' < "$1" || echo 0
}

read_str() {
	[ -r "$1" ] && tr -d '\r\n' < "$1" || echo "-"
}

MEM_TOTAL=$(mem_kb MemTotal)
MEM_FREE=$(mem_kb MemFree)
MEM_AVAIL=$(mem_kb MemAvailable)
SLAB=$(mem_kb Slab)
SLAB_REC=$(mem_kb SReclaimable)
SLAB_UNREC=$(mem_kb SUnreclaim)

CT_COUNT=$(read_num /proc/sys/net/netfilter/nf_conntrack_count)
CT_MAX=$(read_num /proc/sys/net/netfilter/nf_conntrack_max)
CT_PCT=0
if [ "$CT_MAX" -gt 0 ] 2>/dev/null; then
	CT_PCT=$(( CT_COUNT * 100 / CT_MAX ))
fi

FLOW_SW=$(uci -q get firewall.@defaults[0].flow_offloading 2>/dev/null || echo 0)
FLOW_HW=$(uci -q get firewall.@defaults[0].flow_offloading_hw 2>/dev/null || echo 0)
DM_EN=$(uci -q get dhcp.lan.ignore 2>/dev/null || echo 1)
if [ "$DM_EN" = "0" ]; then MODE="router"; else MODE="ap"; fi

RIGHT_AUTO=$(read_str /sys/kernel/debug/grx500/right_auto)
[ "$RIGHT_AUTO" = "-" ] && RIGHT_AUTO=$(uci -q get network.@device[0].name >/dev/null 2>&1 && echo "unknown" || echo "-")
KERNEL=$(uname -r)

NFT_FT=0
if command -v nft >/dev/null 2>&1; then
	NFT_FT=$(nft list flowtables 2>/dev/null | grep -c '^table ' || true)
fi

DC_TXF=$(awk '/tx_frames/ { for (i=1; i<=NF; i++) if ($i ~ /^param=/) { sub("param=", "", $i); print $i; exit } }' /sys/bus/pci/devices/0000:01:00.0/dc_diag 2>/dev/null || true)
[ -n "$DC_TXF" ] || DC_TXF=0

# Assess F12 RAM readiness thresholds (heuristic for 128 MiB GRX350):
# - >= 20480 kB (20 MiB) MemAvailable: ok
# - >= 12288 kB (12 MiB) MemAvailable: tight
# - <  12288 kB (12 MiB) MemAvailable: critical
if [ "$MEM_AVAIL" -ge 20480 ] 2>/dev/null; then
	RAM_GRADE="ok"
elif [ "$MEM_AVAIL" -ge 12288 ] 2>/dev/null; then
	RAM_GRADE="tight"
else
	RAM_GRADE="critical"
fi

if [ "$JSON" -eq 1 ]; then
	printf '{"kernel":"%s","mode":"%s","mem_total_kb":%s,"mem_free_kb":%s,"mem_avail_kb":%s,"slab_kb":%s,"slab_reclaim_kb":%s,"slab_unreclaim_kb":%s,"ram_grade":"%s","conntrack_count":%s,"conntrack_max":%s,"conntrack_pct":%s,"flow_offload_sw":%s,"flow_offload_hw":%s,"nft_flowtables":%s,"tx_frames":%s}\n' \
		"$KERNEL" "$MODE" "$MEM_TOTAL" "$MEM_FREE" "$MEM_AVAIL" \
		"$SLAB" "$SLAB_REC" "$SLAB_UNREC" "$RAM_GRADE" \
		"$CT_COUNT" "$CT_MAX" "$CT_PCT" \
		"${FLOW_SW:-0}" "${FLOW_HW:-0}" "$NFT_FT" "$DC_TXF"
	exit 0
fi

echo "=== F12 Router Mode Readiness Probe (read-only) ==="
echo "Kernel:            $KERNEL"
echo "Detected mode:     $MODE (dhcp.lan.ignore=$DM_EN)"
echo "Memory (kB):       total=$MEM_TOTAL free=$MEM_FREE avail=$MEM_AVAIL ($RAM_GRADE)"
echo "Slab (kB):         total=$SLAB reclaim=$SLAB_REC unreclaim=$SLAB_UNREC"
echo "Conntrack:         $CT_COUNT / $CT_MAX (${CT_PCT}%)"
echo "Firewall offload:  sw=${FLOW_SW:-0} hw=${FLOW_HW:-0} (nft_flowtables=$NFT_FT)"
echo "Wi-Fi tx_frames:   $DC_TXF"
echo ""
echo "=== Top 10 RSS processes (kB) ==="
for p in /proc/[0-9]*/status; do
	[ -r "$p" ] || continue
	awk '/^Name:/ { n=$2 } /^VmRSS:/ { r=$2 } END { if (r+0 > 0) printf "%6d  %s\n", r+0, n }' "$p" 2>/dev/null || true
done | sort -rn | head -n 10
