#!/bin/sh
# Night soak runner for image 17 (E81, T230).
# Runs on the i29 and survives SSH disconnection:
#   - enables the 7 verified switches of T199 (PR #134), saving prior values first;
#   - logs periodic snapshots (RAM, temps, rx_csum, right_auto, links, kernel errors);
#   - restores all 7 switches automatically at the first APP_FATAL, RECOVERY, kernel warning/Oops/BUG,
#     rx_csum bad/missed increase, network stop (both wired links down or Wi-Fi down), stop signal, or morning deadline.
# NEVER touches tx_frames, short_path or shortcut, and NEVER reboots the i29.
#
# Usage: night.sh {start|run|stop|status}
# Test hooks: I29_SYSROOT, NIGHT_LOG, NIGHT_PID, NIGHT_INTERVAL (30 s), NIGHT_SECONDS (32400 s = 9 h),
#             NIGHT_DMESG_CMD, NIGHT_ETHTOOL_CMD, NIGHT_RUN_LOG.

set -u

SYS=${I29_SYSROOT:-}
LOG=${NIGHT_LOG:-/tmp/i29_night.log}
PIDFILE=${NIGHT_PID:-/tmp/i29_night.pid}
INTERVAL=${NIGHT_INTERVAL:-30}
DURATION=${NIGHT_SECONDS:-32400}
DMESG_CMD=${NIGHT_DMESG_CMD:-dmesg}
ETHTOOL_CMD=${NIGHT_ETHTOOL_CMD:-ethtool}
RUN_LOG=${NIGHT_RUN_LOG:-}

RA="$SYS/sys/devices/platform/switch/right_auto"
MP="$SYS/sys/module/grx500_datapath/parameters"
WP="$SYS/sys/module/wave600_wifi/parameters"
DP=""
for d in "$SYS"/sys/bus/platform/drivers/grx500-datapath/*.datapath; do
	[ -d "$d" ] && DP="$d" && break
done

ORIG_RX_CSUM=""
ORIG_RX_PREFETCH=""
ORIG_TX_SHORT_SYNC=""
ORIG_COPY_PREPARE=""
ORIG_RIGHT_AUTO=""
ORIG_STATS_PERIOD=""
ORIG_GRO_LAN0=""
ORIG_GRO_LAN1=""
RESTORED=0

log() {
	printf '%s night: %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >> "$LOG"
}

read_first() {
	[ -r "$1" ] && head -n 1 "$1" 2>/dev/null || printf ''
}

rx_csum_field() {
	[ -n "$DP" ] && [ -r "$DP/rx_csum" ] || { printf '0'; return; }
	awk -v k="$1" '{for(i=1;i<=NF;i++) if(index($i,k"=")==1){sub(k"=","",$i); print $i; exit}}' "$DP/rx_csum"
}

dmesg_count() {
	$DMESG_CMD 2>/dev/null | grep -cE "$1" || true
}

gro_state() {
	$ETHTOOL_CMD -k "$1" 2>/dev/null | awk '/generic-receive-offload/{print $2; exit}'
}

write_file() {
	[ -w "$1" ] && printf '%s\n' "$2" > "$1" 2>/dev/null || true
}

save_state() {
	[ -n "$DP" ] && ORIG_RX_CSUM=$(rx_csum_field mode)
	ORIG_RX_PREFETCH=$(read_first "$MP/rx_prefetch")
	ORIG_TX_SHORT_SYNC=$(read_first "$MP/tx_short_sync")
	ORIG_COPY_PREPARE=$(read_first "$MP/copy_prepare")
	ra_line=$(read_first "$RA")
	case "$ra_line" in
		state=off*) ORIG_RIGHT_AUTO="off" ;;
		state=on*|state=listening*|state=waiting*)
			ORIG_RIGHT_AUTO=$(printf '%s\n' "$ra_line" | sed -n 's/.*to=\([^ ]*\).*/\1/p' | tr ',' ' ' | sed 's/[[:space:]]*$//')
			[ -n "$ORIG_RIGHT_AUTO" ] || ORIG_RIGHT_AUTO="lan0 lan1"
			;;
		*) ORIG_RIGHT_AUTO="off" ;;
	esac
	ORIG_STATS_PERIOD=$(read_first "$WP/stats_period")
	ORIG_GRO_LAN0=$(gro_state lan0)
	ORIG_GRO_LAN1=$(gro_state lan1)
}

enable_switches() {
	# Exact 7 verified switches of T199 (PR #134). Never tx_frames, short_path, or shortcut.
	$ETHTOOL_CMD -K lan0 gro off >/dev/null 2>&1 || true
	$ETHTOOL_CMD -K lan1 gro off >/dev/null 2>&1 || true
	[ -n "$DP" ] && write_file "$DP/rx_csum" "2"
	write_file "$MP/rx_prefetch" "Y"
	write_file "$MP/tx_short_sync" "Y"
	write_file "$MP/copy_prepare" "2"
	write_file "$RA" "lan0 lan1"
	write_file "$WP/stats_period" "2"
	log "enabled T199 switches (gro=off rx_csum=2 rx_prefetch=Y tx_short_sync=Y copy_prepare=2 right_auto='lan0 lan1' stats_period=2)"
}

restore_state() {
	[ "$RESTORED" -eq 1 ] && return
	RESTORED=1
	reason="${1:-exit}"
	[ -n "$ORIG_RIGHT_AUTO" ] && write_file "$RA" "$ORIG_RIGHT_AUTO" || write_file "$RA" "off"
	[ -n "$ORIG_STATS_PERIOD" ] && write_file "$WP/stats_period" "$ORIG_STATS_PERIOD" || write_file "$WP/stats_period" "0"
	[ -n "$ORIG_COPY_PREPARE" ] && write_file "$MP/copy_prepare" "$ORIG_COPY_PREPARE"
	[ -n "$ORIG_TX_SHORT_SYNC" ] && write_file "$MP/tx_short_sync" "$ORIG_TX_SHORT_SYNC"
	[ -n "$ORIG_RX_PREFETCH" ] && write_file "$MP/rx_prefetch" "$ORIG_RX_PREFETCH"
	[ -n "$DP" ] && [ -n "$ORIG_RX_CSUM" ] && write_file "$DP/rx_csum" "$ORIG_RX_CSUM"
	[ -n "$ORIG_GRO_LAN0" ] && $ETHTOOL_CMD -K lan0 gro "$ORIG_GRO_LAN0" >/dev/null 2>&1 || true
	[ -n "$ORIG_GRO_LAN1" ] && $ETHTOOL_CMD -K lan1 gro "$ORIG_GRO_LAN1" >/dev/null 2>&1 || true
	log "restored switches reason=$reason"
	rm -f "$PIDFILE"
}

net_alive() {
	l0=$(read_first "$SYS/sys/class/net/lan0/carrier")
	l1=$(read_first "$SYS/sys/class/net/lan1/carrier")
	[ "$l0" = "1" ] || [ "$l1" = "1" ] || return 1
	[ -d "$SYS/sys/class/net/phy0-ap0" ] && [ -d "$SYS/sys/class/net/phy1-ap0" ] || return 1
	return 0
}

snapshot() {
	mem=$(awk '/MemAvailable:/{print $2}' "$SYS/proc/meminfo" 2>/dev/null)
	t_cpu=$(read_first "$SYS/sys/class/thermal/thermal_zone0/temp")
	t_wifi=$(read_first "$SYS/sys/class/hwmon/hwmon0/temp1_input")
	good=$(rx_csum_field good)
	bad=$(rx_csum_field bad)
	missed=$(rx_csum_field missed)
	ra_s=$(read_first "$RA")
	log "mem_kb=${mem:-?} cpu_t=${t_cpu:-?} wifi_t=${t_wifi:-?} rx_csum=good:${good:-0},bad:${bad:-0},missed:${missed:-0} ra='$ra_s'"
	if [ -n "$RUN_LOG" ] && [ -x "$RUN_LOG" ]; then
		"$RUN_LOG" >> "$LOG" 2>&1 || true
	fi
}

run_loop() {
	echo $$ > "$PIDFILE"
	save_state
	trap 'restore_state "signal"; exit 0' TERM INT
	trap '' HUP

	base_fw=$(dmesg_count 'APP_FATAL|RECOVERY')
	base_kern=$(dmesg_count 'WARNING:|Oops|BUG:|Call Trace')
	base_bad=$(rx_csum_field bad)
	base_missed=$(rx_csum_field missed)
	base_fw=${base_fw:-0}; base_kern=${base_kern:-0}
	base_bad=${base_bad:-0}; base_missed=${base_missed:-0}

	enable_switches
	snapshot

	start_s=$(date +%s)
	end_s=$((start_s + DURATION))
	while :; do
		sleep "$INTERVAL"
		now_s=$(date +%s)

		cur_fw=$(dmesg_count 'APP_FATAL|RECOVERY'); cur_fw=${cur_fw:-0}
		if [ "$cur_fw" -gt "$base_fw" ]; then
			restore_state "firmware_fault(APP_FATAL/RECOVERY:$base_fw->$cur_fw)"
			return 1
		fi

		cur_kern=$(dmesg_count 'WARNING:|Oops|BUG:|Call Trace'); cur_kern=${cur_kern:-0}
		if [ "$cur_kern" -gt "$base_kern" ]; then
			restore_state "kernel_warning($base_kern->$cur_kern)"
			return 1
		fi

		cur_bad=$(rx_csum_field bad); cur_bad=${cur_bad:-0}
		cur_missed=$(rx_csum_field missed); cur_missed=${cur_missed:-0}
		if [ "$cur_bad" -gt "$base_bad" ] || [ "$cur_missed" -gt "$base_missed" ]; then
			restore_state "rx_csum_error(bad:$base_bad->$cur_bad,missed:$base_missed->$cur_missed)"
			return 1
		fi

		if ! net_alive; then
			restore_state "network_stopped"
			return 1
		fi

		snapshot
		if [ "$now_s" -ge "$end_s" ]; then
			restore_state "morning_complete"
			return 0
		fi
	done
}

case "${1:-status}" in
	start)
		if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE" 2>/dev/null)" 2>/dev/null; then
			echo "already running (pid $(cat "$PIDFILE"))"
			exit 1
		fi
		"$0" run </dev/null >/dev/null 2>&1 &
		sleep 1
		echo "started pid=$(cat "$PIDFILE" 2>/dev/null || echo unknown) log=$LOG"
		;;
	run)
		run_loop
		;;
	stop)
		if [ -f "$PIDFILE" ]; then
			pid=$(cat "$PIDFILE" 2>/dev/null)
			if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
				kill -TERM "$pid" 2>/dev/null || true
				i=0
				while kill -0 "$pid" 2>/dev/null && [ "$i" -lt 20 ]; do
					sleep 0.2
					i=$((i + 1))
				done
			fi
			rm -f "$PIDFILE"
		fi
		echo "stopped"
		;;
	status)
		if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE" 2>/dev/null)" 2>/dev/null; then
			echo "running pid=$(cat "$PIDFILE")"
		else
			echo "not running"
		fi
		[ -f "$LOG" ] && tail -n 5 "$LOG"
		;;
	*)
		echo "usage: $0 {start|run|stop|status}" >&2
		exit 2
		;;
esac
