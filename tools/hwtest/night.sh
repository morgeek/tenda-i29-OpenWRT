#!/bin/sh
# Night soak runner for image 17 (E81, T230).
# Runs on the i29 and survives SSH disconnection:
#   - discovers and saves the 7 verified switches of T199 (PR #134), enables them, and reads EVERY switch back;
#     if any switch is missing or did not apply, restores prior state and stops BEFORE the night starts;
#   - before the switches: rx_csum in mode 1 (observe) for NIGHT_CSUM_S. Only this mode compares the verdict of
#     the switch with the software, so missed and false_alarm can move there and nowhere else. One of them
#     rises: no night;
#   - logs periodic snapshots (RAM, temps, rx_csum good/bad, right_auto, links, queues);
#   - restores all 7 switches automatically at the first:
#       * APP_FATAL or RECOVERY (with dmesg ring-rotation handling),
#       * kernel WARNING:/Oops/BUG:/Call Trace (with dmesg ring-rotation handling),
#       * D14 queue stall (waiting > 0 at two readings while out did not move),
#       * sustained network loss >= NIGHT_NET_GRACE_S (default 60 s, tolerates D12 10-14 s PoE switch cuts),
#         checking both link carrier / Wi-Fi interfaces AND gateway ping,
#       * stop signal, explicit "stop", or morning deadline (NIGHT_SECONDS, default 32400 s = 9 h).
# NEVER touches tx_frames, short_path or shortcut, and NEVER reboots the i29.
#
# Usage: night.sh {start|run|stop|status}
# Test hooks: I29_SYSROOT, NIGHT_LOG, NIGHT_PID, NIGHT_INTERVAL (30 s), NIGHT_SECONDS (32400 s),
#             NIGHT_NET_GRACE_S (60 s), NIGHT_CSUM_S (60 s), NIGHT_DMESG_CMD, NIGHT_ETHTOOL_CMD, NIGHT_PING_CMD,
#             NIGHT_GATEWAY, NIGHT_RUN_LOG.

set -u

SYS=${I29_SYSROOT:-}
LOG=${NIGHT_LOG:-/tmp/i29_night.log}
PIDFILE=${NIGHT_PID:-/tmp/i29_night.pid}
INTERVAL=${NIGHT_INTERVAL:-30}
DURATION=${NIGHT_SECONDS:-32400}
NET_GRACE_S=${NIGHT_NET_GRACE_S:-60}
CSUM_S=${NIGHT_CSUM_S:-60}
DMESG_CMD=${NIGHT_DMESG_CMD:-dmesg}
ETHTOOL_CMD=${NIGHT_ETHTOOL_CMD:-ethtool}
PING_CMD=${NIGHT_PING_CMD:-ping -c 1 -W 2}
GATEWAY=${NIGHT_GATEWAY:-}
RUN_LOG=${NIGHT_RUN_LOG:-}

MP="$SYS/sys/module/grx500_datapath/parameters"
WP="$SYS/sys/module/wave600_wifi/parameters"

DP=""
for d in "$SYS"/sys/bus/platform/drivers/grx500-datapath/*.datapath; do
	[ -d "$d" ] && DP="$d" && break
done

# Match first_checks.sh: grx500-dsa/*/right_auto, with fallback to platform/switch/right_auto
RA=""
for f in "$SYS"/sys/bus/platform/drivers/grx500-dsa/*/right_auto "$SYS/sys/devices/platform/switch/right_auto"; do
	[ -e "$f" ] && RA="$f" && break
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
PREV_Q_STATE=""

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
	[ -w "$1" ] && printf '%s\n' "$2" > "$1" 2>/dev/null
}

save_state() {
	[ -n "$DP" ] && ORIG_RX_CSUM=$(rx_csum_field mode)
	ORIG_RX_PREFETCH=$(read_first "$MP/rx_prefetch")
	ORIG_TX_SHORT_SYNC=$(read_first "$MP/tx_short_sync")
	ORIG_COPY_PREPARE=$(read_first "$MP/copy_prepare")
	ra_line=$([ -n "$RA" ] && read_first "$RA" || printf '')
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

verify_switches() {
	missing=""
	v_gro0=$(gro_state lan0)
	v_gro1=$(gro_state lan1)
	v_csum=$(rx_csum_field mode)
	v_pref=$(read_first "$MP/rx_prefetch")
	v_sync=$(read_first "$MP/tx_short_sync")
	v_copy=$(read_first "$MP/copy_prepare")
	v_ra=$([ -n "$RA" ] && read_first "$RA" || printf '')
	v_stat=$(read_first "$WP/stats_period")

	[ "$v_gro0" = "off" ] || missing="$missing gro_lan0=${v_gro0:-MISSING}"
	[ "$v_gro1" = "off" ] || missing="$missing gro_lan1=${v_gro1:-MISSING}"
	[ -n "$DP" ] && [ "$v_csum" = "2" ] || missing="$missing rx_csum=${v_csum:-MISSING}"
	[ "$v_pref" = "Y" ] || missing="$missing rx_prefetch=${v_pref:-MISSING}"
	[ "$v_sync" = "Y" ] || missing="$missing tx_short_sync=${v_sync:-MISSING}"
	[ "$v_copy" = "2" ] || missing="$missing copy_prepare=${v_copy:-MISSING}"
	case "$v_ra" in
		state=on*|state=listening*|state=waiting*) ;;
		*) missing="$missing right_auto=${v_ra:-MISSING}" ;;
	esac
	[ "$v_stat" = "2" ] || missing="$missing stats_period=${v_stat:-MISSING}"

	log "readback: gro_lan0=$v_gro0 gro_lan1=$v_gro1 rx_csum=$v_csum rx_prefetch=$v_pref tx_short_sync=$v_sync copy_prepare=$v_copy right_auto='$v_ra' stats_period=$v_stat"
	if [ -n "$missing" ]; then
		log "ERROR: switches did not apply:$missing"
		return 1
	fi
	return 0
}

enable_switches() {
	# Exact 7 verified switches of T199 (PR #134). Never tx_frames, short_path, or shortcut.
	$ETHTOOL_CMD -K lan0 gro off >/dev/null 2>&1 || true
	$ETHTOOL_CMD -K lan1 gro off >/dev/null 2>&1 || true
	[ -n "$DP" ] && write_file "$DP/rx_csum" "2" || true
	write_file "$MP/rx_prefetch" "Y" || true
	write_file "$MP/tx_short_sync" "Y" || true
	write_file "$MP/copy_prepare" "2" || true
	[ -n "$RA" ] && write_file "$RA" "lan0 lan1" || true
	write_file "$WP/stats_period" "2" || true
	verify_switches
}

# In mode 2 the driver trusts the switch and never counts missed or false_alarm (patch 0004): look in mode 1 first.
# Writing the mode sets the counters back to 0.
check_rx_csum() {
	[ -n "$DP" ] && write_file "$DP/rx_csum" "1" && [ "$(rx_csum_field mode)" = "1" ] || {
		log "ERROR: rx_csum does not take mode 1"
		return 1
	}
	log "rx_csum: comparing with the software for ${CSUM_S}s"
	left=$CSUM_S
	while :; do
		good=$(rx_csum_field good); bad=$(rx_csum_field bad)
		missed=$(rx_csum_field missed); fa=$(rx_csum_field false_alarm)
		if [ "${missed:-0}" -gt 0 ] || [ "${fa:-0}" -gt 0 ]; then
			log "ERROR: rx_csum: missed=$missed false_alarm=$fa (good=$good bad=$bad)"
			return 1
		fi
		[ "$left" -gt 0 ] || break
		step=$INTERVAL
		[ "$step" -le "$left" ] || step=$left
		sleep "$step"
		left=$((left - step))
	done
	log "rx_csum compared: good=${good:-0} bad=${bad:-0} missed=0 false_alarm=0"
	[ "${good:-0}" -gt 0 ] || log "WARNING: no frame was compared: this check says nothing"
	return 0
}

restore_state() {
	[ "$RESTORED" -eq 1 ] && return
	RESTORED=1
	reason="${1:-exit}"
	if [ -n "$RA" ]; then
		write_file "$RA" "${ORIG_RIGHT_AUTO:-off}" || true
	fi
	write_file "$WP/stats_period" "${ORIG_STATS_PERIOD:-0}" || true
	[ -n "$ORIG_COPY_PREPARE" ] && write_file "$MP/copy_prepare" "$ORIG_COPY_PREPARE" || true
	[ -n "$ORIG_TX_SHORT_SYNC" ] && write_file "$MP/tx_short_sync" "$ORIG_TX_SHORT_SYNC" || true
	[ -n "$ORIG_RX_PREFETCH" ] && write_file "$MP/rx_prefetch" "$ORIG_RX_PREFETCH" || true
	[ -n "$DP" ] && [ -n "$ORIG_RX_CSUM" ] && write_file "$DP/rx_csum" "$ORIG_RX_CSUM" || true
	[ -n "$ORIG_GRO_LAN0" ] && $ETHTOOL_CMD -K lan0 gro "$ORIG_GRO_LAN0" >/dev/null 2>&1 || true
	[ -n "$ORIG_GRO_LAN1" ] && $ETHTOOL_CMD -K lan1 gro "$ORIG_GRO_LAN1" >/dev/null 2>&1 || true
	log "restored switches reason=$reason"
	rm -f "$PIDFILE"
}

get_gateway() {
	if [ -n "$GATEWAY" ]; then
		printf '%s\n' "$GATEWAY"
		return
	fi
	ip route show default 2>/dev/null | awk '{print $3; exit}'
}

net_alive() {
	l0=$(read_first "$SYS/sys/class/net/lan0/carrier")
	l1=$(read_first "$SYS/sys/class/net/lan1/carrier")
	[ "$l0" = "1" ] || [ "$l1" = "1" ] || return 1
	[ -d "$SYS/sys/class/net/phy0-ap0" ] && [ -d "$SYS/sys/class/net/phy1-ap0" ] || return 1
	gw=$(get_gateway)
	if [ -n "$gw" ]; then
		$PING_CMD "$gw" >/dev/null 2>&1 || return 1
	fi
	return 0
}

# Detect D14: any queue with waiting > 0 at two samples in a row, whose "out" counter did not move between them.
check_queues_moving() {
	[ -n "$DP" ] && [ -r "$DP/queues" ] || return 0
	cur_state=$(awk '/^queue=/{
		q=""; w=0; o=0;
		for(i=1;i<=NF;i++){
			if(index($i,"queue=")==1){sub("queue=","",$i); q=$i}
			else if(index($i,"waiting=")==1){sub("waiting=","",$i); w=$i+0}
			else if(index($i,"out=")==1){sub("out=","",$i); o=$i+0}
		}
		if(q!="") printf "%s:%d:%d ", q, w, o
	}' "$DP/queues")
	stalled=""
	if [ -n "$PREV_Q_STATE" ] && [ -n "$cur_state" ]; then
		for cur in $cur_state; do
			cq=${cur%%:*}; rest=${cur#*:}; cw=${rest%%:*}; co=${rest#*:}
			[ "$cw" -gt 0 ] || continue
			for prev in $PREV_Q_STATE; do
				pq=${prev%%:*}; prest=${prev#*:}; pw=${prest%%:*}; po=${prest#*:}
				# Frames waiting at both readings: one that has just come into an idle queue is no stall
				if [ "$pq" = "$cq" ] && [ "$pw" -gt 0 ] && [ "$co" = "$po" ]; then
					stalled="$stalled q$cq(wait=$cw,out=$co)"
				fi
			done
		done
	fi
	PREV_Q_STATE="$cur_state"
	if [ -n "$stalled" ]; then
		log "ERROR: queue stalled (D14):$stalled"
		return 1
	fi
	return 0
}

snapshot() {
	mem=$(awk '/MemAvailable:/{print $2}' "$SYS/proc/meminfo" 2>/dev/null)
	t_cpu=$(read_first "$SYS/sys/class/thermal/thermal_zone0/temp")
	t_wifi=$(read_first "$SYS/sys/class/hwmon/hwmon0/temp1_input")
	good=$(rx_csum_field good)
	bad=$(rx_csum_field bad)
	ra_s=$([ -n "$RA" ] && read_first "$RA" || printf '')
	log "mem_kb=${mem:-?} cpu_t=${t_cpu:-?} wifi_t=${t_wifi:-?} rx_csum=good:${good:-0},bad:${bad:-0} ra='$ra_s'"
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
	base_fw=${base_fw:-0}; base_kern=${base_kern:-0}

	if ! check_rx_csum; then
		restore_state "rx_csum_error"
		return 1
	fi
	if ! enable_switches; then
		restore_state "switch_verify_failed"
		return 1
	fi
	check_queues_moving || true
	snapshot

	start_s=$(date +%s)
	end_s=$((start_s + DURATION))
	down_since=0
	while :; do
		sleep "$INTERVAL"
		now_s=$(date +%s)

		cur_fw=$(dmesg_count 'APP_FATAL|RECOVERY'); cur_fw=${cur_fw:-0}
		if [ "$cur_fw" -lt "$base_fw" ]; then
			log "dmesg rotated (fw counter $base_fw -> $cur_fw)"
			base_fw=$cur_fw
		elif [ "$cur_fw" -gt "$base_fw" ]; then
			restore_state "firmware_fault(APP_FATAL/RECOVERY:$base_fw->$cur_fw)"
			return 1
		fi

		cur_kern=$(dmesg_count 'WARNING:|Oops|BUG:|Call Trace'); cur_kern=${cur_kern:-0}
		if [ "$cur_kern" -lt "$base_kern" ]; then
			log "dmesg rotated (kernel counter $base_kern -> $cur_kern)"
			base_kern=$cur_kern
		elif [ "$cur_kern" -gt "$base_kern" ]; then
			restore_state "kernel_warning($base_kern->$cur_kern)"
			return 1
		fi

		# rx_csum bad is in the snapshot only: damaged frames can arrive from anywhere.
		if ! check_queues_moving; then
			restore_state "queue_stalled_d14"
			return 1
		fi

		if net_alive; then
			if [ "$down_since" -ne 0 ]; then
				log "network recovered after $((now_s - down_since))s (within ${NET_GRACE_S}s grace)"
				down_since=0
			fi
		else
			if [ "$down_since" -eq 0 ]; then
				down_since=$now_s
				log "network check failed; grace ${NET_GRACE_S}s"
			elif [ $((now_s - down_since)) -ge "$NET_GRACE_S" ]; then
				restore_state "network_stopped(${NET_GRACE_S}s)"
				return 1
			fi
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
