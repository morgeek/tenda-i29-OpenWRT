#!/bin/sh
# Tenda's 4.9 system only, legacy since 2026-12-21: the Linux 6.12 image does not use this script.
# Safe AP-mode kernel module reclaimer for i29 Pro (Tenda i29 V1.0).
# Never touches mtlk, ppa*, ltq_*, directpath*, litepath*, dc_mode_hw,
# netfilter/ebtables/conntrack, gpio_button_hotplug, or guest_isolate.
#
# Usage:
#   i29-tune-ap-modules.sh [--dry-run | --apply] [--persist]

MODE="dry-run"
PERSIST=0

while [ $# -gt 0 ]; do
	case "$1" in
		--dry-run) MODE="dry-run"; shift ;;
		--apply) MODE="apply"; shift ;;
		--persist) PERSIST=1; shift ;;
		*) echo "Usage: $0 [--dry-run|--apply] [--persist]" >&2; exit 1 ;;
	esac
done

# Strict whitelist ordered leaf-dependents first
WHITELIST="xfrm4_tunnel xfrm4_mode_tunnel xfrm4_mode_transport xfrm4_mode_beet ipcomp ah4 xfrm_user af_key bonding vxlan ip_tunnel veth fuse speed_test network_topology os_identify sch_htb sch_hfsc sch_sfq sch_gred sch_red sch_fq sch_codel sch_tbf sch_dsmark cls_u32 cls_tcindex em_meta macvlan configs"

mem_avail_kb() {
	awk '/^MemAvailable:/ {print $2; exit}' /proc/meminfo
}

mod_info() {
	awk -v m="$1" '$1 == m {print $2, $3; exit}' /proc/modules
}

BEFORE_KB=$(mem_avail_kb)
CANDIDATES=""
TOTAL_MOD_KB=0

for mod in $WHITELIST; do
	info=$(mod_info "$mod")
	[ -n "$info" ] || continue
	sz=${info%% *}
	ref=${info##* }
	if [ "$ref" = "0" ] 2>/dev/null; then
		CANDIDATES="$CANDIDATES $mod"
		TOTAL_MOD_KB=$((TOTAL_MOD_KB + sz / 1024))
	fi
done

if [ "$MODE" = "dry-run" ]; then
	echo "AP-mode reclaimable modules (refcount=0):${CANDIDATES:- none}"
	echo "Estimated module bytes: ~${TOTAL_MOD_KB} KiB (MemAvailable: ${BEFORE_KB} KiB)"
else
	UNLOADED=""
	for pass in 1 2; do
		for mod in $WHITELIST; do
			info=$(mod_info "$mod")
			[ -n "$info" ] || continue
			ref=${info##* }
			if [ "$ref" = "0" ] 2>/dev/null; then
				if rmmod "$mod" 2>/dev/null; then
					UNLOADED="$UNLOADED $mod"
				fi
			fi
		done
	done
	AFTER_KB=$(mem_avail_kb)
	DELTA=$((AFTER_KB - BEFORE_KB))
	echo "Unloaded:${UNLOADED:- none}"
	echo "MemAvailable: ${BEFORE_KB} KiB -> ${AFTER_KB} KiB (delta: ${DELTA} KiB)"
fi

if [ "$PERSIST" = "1" ] && [ -f /etc/rc.local ]; then
	HOOK='[ -x /usr/sbin/i29-tune-ap-modules.sh ] && /usr/sbin/i29-tune-ap-modules.sh --apply >/dev/null 2>&1 || true'
	if ! grep -q 'i29-tune-ap-modules.sh' /etc/rc.local; then
		awk -v hook="$HOOK" '
			/^exit 0/ && !done { print hook; done=1 }
			{ print }
			END { if (!done) print hook }
		' /etc/rc.local > /etc/rc.local.tmp && sh -n /etc/rc.local.tmp && mv /etc/rc.local.tmp /etc/rc.local
		rm -f /etc/rc.local.tmp
		echo "Persisted in /etc/rc.local"
	fi
fi
