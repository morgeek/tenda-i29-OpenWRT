#!/bin/sh
# Lightweight i29 Pro health guard (runs every 5 min via cron, zero flash writes).
# Supports optional rate-limited webhook alerts via /etc/i29pro_webhook.url (max 1 per 30 min).

PATH=/usr/sbin:/usr/bin:/sbin:/bin
ALERT=0
HW_ONLY=0
[ "${1:-}" = "--hw-only" ] && HW_ONLY=1

# True when something on the internet answers. Uses the pings i29prod already makes every few
# seconds, and sends its own only when that result is missing, old or negative.
internet_up() {
	_pf="/tmp/i29_ping.txt"
	_age=$(( $(date +%s) - $(date -r "$_pf" +%s 2>/dev/null || echo 0) ))
	if [ "$_age" -ge 0 ] && [ "$_age" -lt 90 ] &&
	   sed '1,/---PING_SPLIT---/d' "$_pf" 2>/dev/null | grep -q ' [1-9][0-9]* packets received'; then
		return 0
	fi
	for _h in 1.1.1.1 9.9.9.9 8.8.8.8; do
		ping -c 1 -W 2 "$_h" >/dev/null 2>&1 && return 0
	done
	return 1
}

LED="/sys/class/leds/green_led"
LED2="/sys/class/leds/red_led"

led_trigger() { sed -n 's/.*\[\(.*\)\].*/\1/p' "${1:-$LED}/trigger" 2>/dev/null; }

# An LED switched off by the night schedule, the button or the dashboard stays off.
led_is_off() { [ "$(led_trigger)" = "none" ] && [ "$(cat "$LED/brightness" 2>/dev/null)" = "0" ]; }

led_blink() {
	echo timer > "$1/trigger"
	echo "$2" > "$1/delay_on" 2>/dev/null || true
	echo "$2" > "$1/delay_off" 2>/dev/null || true
}

led_dark() {
	echo none > "$1/trigger" 2>/dev/null || true
	echo 0 > "$1/brightness" 2>/dev/null || true
}

# "Find me" is running: both LEDs belong to led_locate. The age check drops a flag left by a killed run.
led_locating() {
	[ -f /tmp/i29_locate ] || return 1
	_la=$(( $(date +%s) - $(date -r /tmp/i29_locate +%s 2>/dev/null || echo 0) ))
	[ "$_la" -ge 0 ] && [ "$_la" -lt 90 ] && return 0
	rm -f /tmp/i29_locate
	return 1
}

# True when no socket has a 1 Gb/s link: cable missing, damaged, or on a 100 Mb/s port.
cable_degraded() {
	for _if in eth1 eth0_4; do
		[ "$(cat "/sys/class/net/$_if/carrier" 2>/dev/null)" = "1" ] || continue
		[ "$(cat "/sys/class/net/$_if/speed" 2>/dev/null || echo 0)" -ge 1000 ] 2>/dev/null && return 1
	done
	return 0
}

# Second LED (red_led in Linux): blinking on a health alert, solid on a degraded cable, else off.
# The cable is not worth a light at night: it stays quiet while the SYSTEM LED is switched off.
led_alert() {
	[ -w "$LED2/trigger" ] || return 0
	led_locating && return 0
	_want=none
	if [ "$(cat /tmp/i29_health.alert 2>/dev/null)" = "1" ]; then
		_want=timer
	elif ! led_is_off && cable_degraded; then
		_want=default-on
	fi
	[ "$(led_trigger "$LED2")" = "$_want" ] && return 0
	case "$_want" in
		timer) led_blink "$LED2" 500 ;;
		none) led_dark "$LED2" ;;
		*) echo "$_want" > "$LED2/trigger" ;;
	esac
	logger -t i29-health "Alert LED: $_want"
}

# Both LEDs blink fast for a minute, day or night, then go back to what they were.
led_locate() {
	[ -w "$LED/trigger" ] || return 0
	led_locating && return 0
	_was=$(led_trigger)
	led_is_off && _was=off
	: > /tmp/i29_locate
	led_blink "$LED" 100
	led_blink "$LED2" 100
	sleep "${I29_LOCATE_SEC:-60}"
	# Switched off or on meanwhile (night schedule, button, dashboard): that choice stands
	if [ "$(led_trigger)" = "timer" ]; then
		case "$_was" in
			off) led_dark "$LED" ;;
			timer) led_blink "$LED" 500 ;;
			*) echo default-on > "$LED/trigger" ;;
		esac
	fi
	led_dark "$LED2"
	rm -f /tmp/i29_locate
	led_alert
}

# SYSTEM LED (green_led in Linux, white on the i29): solid with internet, blinking without.
# The kernel makes it blink from power-on, so it also turns solid at the end of a normal boot.
led_internet() {
	_cnt="/tmp/i29_led_net.fails"
	[ -w "$LED/trigger" ] || return 0
	led_locating && return 0
	led_is_off && { rm -f "$_cnt"; return 0; }
	if internet_up; then
		rm -f "$_cnt"
		# Read again: the pings take time, and the night schedule may have run meanwhile
		[ "$(led_trigger)" = "timer" ] || return 0
		led_locating && return 0
		echo default-on > "$LED/trigger"
		logger -t i29-health "Internet reachable: SYSTEM LED solid"
		return 0
	fi
	_n=$(( $(cat "$_cnt" 2>/dev/null || echo 0) + 1 ))
	echo "$_n" > "$_cnt"
	# Two failures in a row, so that one lost ping does not make it blink
	[ "$_n" -ge 2 ] || return 0
	[ "$(led_trigger)" = "timer" ] && return 0
	led_is_off && return 0
	led_locating && return 0
	led_blink "$LED" 500
	logger -t i29-health "Internet unreachable: SYSTEM LED blinking"
}

case "${1:-}" in
	--led) led_internet; led_alert; exit 0 ;;
	--locate) led_locate; exit 0 ;;
esac

apply_hw_persistence() {
	# 1c. Re-apply zero-drop nl80211 TX power limits from /etc/i29pro_txlimit (idempotent, zero flash writes)
	if [ -s /etc/i29pro_txlimit ] && command -v iw >/dev/null 2>&1; then
		_tx24=""
		_tx5=""
		while IFS='=' read -r _k _v; do
			case "$_k" in
				tx24) _tx24="$_v" ;;
				tx5) _tx5="$_v" ;;
			esac
		done < /etc/i29pro_txlimit
		for _pair in "wlan0:${_tx24}" "wlan2:${_tx5}"; do
			_if="${_pair%%:*}"
			_lim="${_pair#*:}"
			case "$_lim" in
				''|*[!0-9]*) continue ;;
			esac
			if [ "$_lim" -ge 8 ] && [ "$_lim" -le 30 ] && [ -e "/sys/class/net/${_if}.1" ]; then
				_cur=$(awk -F': ' '/Configured limit:/{gsub(/ dBm/,"",$2); printf "%d", ($2 + 0.5)}' "/proc/net/mtlk/${_if}/tx_power" 2>/dev/null || echo 0)
				if [ "$_cur" != "$_lim" ]; then
					iw dev "$_if" set txpower limit $((_lim * 100)) >/dev/null 2>&1 || true
					logger -t i29-health "Applied TX limit ${_lim} dBm on ${_if}"
				fi
			fi
		done
	fi

	# 1d. Re-apply CPUfreq profile from /etc/i29pro_cpu.profile (performance|balanced|eco)
	_cp="/sys/devices/system/cpu/cpu0/cpufreq"
	if [ -s /etc/i29pro_cpu.profile ] && [ -w "${_cp}/scaling_governor" ]; then
		_prof=$(head -n 1 /etc/i29pro_cpu.profile 2>/dev/null | tr -d ' \t\r\n')
		_want_gov=""
		_want_min=""
		case "$_prof" in
			performance) _want_gov="performance"; _want_min="800000" ;;
			balanced)    _want_gov="conservative"; _want_min="600000" ;;
			eco)         _want_gov="conservative"; _want_min="150000" ;;
		esac
		if [ -n "$_want_gov" ]; then
			_cur_gov=$(cat "${_cp}/scaling_governor" 2>/dev/null || true)
			_cur_min=$(cat "${_cp}/scaling_min_freq" 2>/dev/null || true)
			if [ "$_cur_gov" != "$_want_gov" ]; then
				printf '%s\n' "$_want_gov" > "${_cp}/scaling_governor" 2>/dev/null || true
			fi
			if [ -n "$_want_min" ] && [ "$_cur_min" != "$_want_min" ] && [ -w "${_cp}/scaling_min_freq" ]; then
				printf '%s\n' "$_want_min" > "${_cp}/scaling_min_freq" 2>/dev/null || true
			fi
		fi
	fi
}

apply_hw_persistence
[ "$HW_ONLY" = "1" ] && exit 0

send_alert() {
	WH_FILE="/etc/i29pro_webhook.url"
	TS_FILE="/tmp/i29_wh.ts"
	[ -s "$WH_FILE" ] || return 0
	WH_URL=$(head -n 1 "$WH_FILE" | tr -d '\r\n ')
	case "$WH_URL" in
		http://*|https://*) ;;
		*) return 0 ;;
	esac
	NOW=$(date +%s 2>/dev/null || echo 0)
	if [ -f "$TS_FILE" ]; then
		PREV=$(cat "$TS_FILE" 2>/dev/null || echo 0)
		case "$PREV" in
			''|*[!0-9]*) PREV=0 ;;
		esac
		if [ $((NOW - PREV)) -lt 1800 ] 2>/dev/null; then
			return 0
		fi
	fi
	printf '%s\n' "$NOW" > "$TS_FILE"
	MSG=$(printf '%s' "$1" | tr -d '"\\\r\n')
	if command -v wget >/dev/null 2>&1; then
		case "$WH_URL" in
			*ntfy.sh/*|*/ntfy/*)
				wget -qO- --timeout=5 --header='Title: Tenda i29 Pro Alert' --header='Priority: high' --post-data="$MSG" "$WH_URL" >/dev/null 2>&1 || true
				;;
			*)
				PAYLOAD="{\"content\":\"[i29-pro] ${MSG}\",\"text\":\"[i29-pro] ${MSG}\"}"
				wget -qO- --timeout=5 --header='Content-Type: application/json' --post-data="$PAYLOAD" "$WH_URL" >/dev/null 2>&1 || true
				;;
		esac
	fi
}

# 1. Preserve factory ubusd socket compatibility symlink
if [ -S /var/run/ubus/ubus.sock ] && [ ! -e /var/run/ubus.sock ]; then
	ln -sf /var/run/ubus/ubus.sock /var/run/ubus.sock
	logger -t i29-health "Recreated /var/run/ubus.sock symlink"
fi

# 1b. Strip re-injected vendor cron entries (iw_scan.sh, ucloud, openlldpd, wifi_cfg, schedulereboot) with zero flash writes in steady state
VENDOR_CRON_RE='/etc/sh/iw_scan\.sh|check_ucloud_process\.sh|check_openlldp_process\.sh|check_wifi_cfg_process\.sh|/etc/sh/schedulereboot'
if [ -f /etc/crontabs/root ] && grep -qE "$VENDOR_CRON_RE" /etc/crontabs/root 2>/dev/null; then
	grep -vE "$VENDOR_CRON_RE" /etc/crontabs/root > /etc/crontabs/root.tmp 2>/dev/null && mv /etc/crontabs/root.tmp /etc/crontabs/root
	/etc/init.d/cron restart >/dev/null 2>&1 || true
	logger -t i29-health "Stripped re-injected vendor cron entries"
fi

# 1b-bis. Make sure the SYSTEM LED is checked every minute (one flash write, only when the line is missing)
if [ -f /etc/crontabs/root ] && ! grep -qF 'i29-health-guard.sh --led' /etc/crontabs/root 2>/dev/null; then
	echo '* * * * * /usr/sbin/i29-health-guard.sh --led' >> /etc/crontabs/root
	/etc/init.d/cron restart >/dev/null 2>&1 || true
	logger -t i29-health "Added the SYSTEM LED check to cron"
fi

# 2. Self-heal enabled core services without touching disabled vendor daemons (preserve IPC order for steerd)
for svc in rpcd uhttpd dropbear i29prod msgd msgagent steerd; do
	if ls /etc/rc.d/S*"$svc" >/dev/null 2>&1; then
		if ! pidof "$svc" >/dev/null 2>&1; then
			logger -t i29-health "Core service $svc not running; restarting"
			/etc/init.d/"$svc" start >/dev/null 2>&1 || true
			send_alert "Core service $svc was restarted"
			ALERT=1
		fi
	fi
done

# 3. Ensure factory thermal throttle script stays alive
if [ -x /sbin/limitTemperature.sh ]; then
	if ! ps w | grep -F "limitTemperature.sh" | grep -v grep >/dev/null 2>&1; then
		logger -t i29-health "limitTemperature.sh not running; starting"
		/sbin/limitTemperature.sh >/dev/null 2>&1 </dev/null &
		send_alert "Thermal guard limitTemperature.sh was restarted"
		ALERT=1
	fi
fi

# 4. Radio temperature check (warn only, never force reboot)
if command -v iw >/dev/null 2>&1; then
	TEMP_C=$(iw wlan0 iwlwav gPVT 2>/dev/null | awk -F'[ :]+' '/gPVT/{print $NF; exit}')
	case "$TEMP_C" in
		''|*[!0-9-]*) ;;
		*)
			if [ "$TEMP_C" -ge 95 ] 2>/dev/null; then
				logger -t i29-health "WARNING: high Wi-Fi radio temperature ${TEMP_C}C"
				send_alert "High Wi-Fi radio temperature: ${TEMP_C}C"
				ALERT=1
			fi
			;;
	esac
fi

# 5. Low-memory guard (MemAvailable in KiB)
MEM_AVAIL=$(awk '/^MemAvailable:/{print $2; exit}' /proc/meminfo 2>/dev/null)
case "$MEM_AVAIL" in
	''|*[!0-9]*) ;;
	*)
		if [ "$MEM_AVAIL" -lt 12288 ] 2>/dev/null; then
			logger -t i29-health "WARNING: critical MemAvailable=${MEM_AVAIL} KiB; dropping pagecache"
			sync
			echo 1 > /proc/sys/vm/drop_caches 2>/dev/null || true
			send_alert "Critical low RAM: MemAvailable=${MEM_AVAIL} KiB (pagecache dropped)"
			ALERT=1
		elif [ "$MEM_AVAIL" -lt 15360 ] 2>/dev/null; then
			logger -t i29-health "WARNING: low MemAvailable=${MEM_AVAIL} KiB"
			send_alert "Low RAM warning: MemAvailable=${MEM_AVAIL} KiB"
			ALERT=1
		fi
		;;
esac

# 6. Verify Intel PPA LAN/WAN hardware offload remains enabled
if command -v ppacmd >/dev/null 2>&1; then
	PPA_OUT=$(ppacmd status 2>/dev/null || true)
	case "$PPA_OUT" in
		*"LAN Acceleration: enabled"*"WAN Acceleration: enabled"*) ;;
		*)
			logger -t i29-health "WARNING: Intel PPA hardware acceleration disabled"
			send_alert "Intel PPA hardware acceleration disabled"
			ALERT=1
			;;
	esac
fi

# 7. Alert LED: keep the result of this run for the check made every minute
echo "$ALERT" > /tmp/i29_health.alert
led_alert

# 8. Record background RAM telemetry sample (0 flash writes, skip if i29prod runs)
if ! pidof i29prod >/dev/null 2>&1 && command -v ubus >/dev/null 2>&1; then
	ubus call i29pro getFastStatus >/dev/null 2>&1 || true
fi

# 9. One-shot per-boot LED night-schedule sync once NTP time is valid
LED_SYNC_FLAG="/tmp/i29_led_boot_synced"
if [ ! -f "$LED_SYNC_FLAG" ] && grep -q '# BEGIN i29-led-sched' /etc/crontabs/root 2>/dev/null; then
	CUR_YEAR=$(date +%Y 2>/dev/null || echo 1970)
	case "$CUR_YEAR" in
		''|*[!0-9]*) CUR_YEAR=1970 ;;
	esac
	if [ "$CUR_YEAR" -ge 2024 ] 2>/dev/null; then
		HOURS=$(awk '/# BEGIN i29-led-sched/{f=1;next}/# END i29-led-sched/{f=0}f && /^[0-9]+[ \t]+[0-9]+/{print $2}' /etc/crontabs/root 2>/dev/null)
		OFF_H=$(printf '%s\n' "$HOURS" | sed -n '1p')
		ON_H=$(printf '%s\n' "$HOURS" | sed -n '2p')
		CUR_H=$(date +%H 2>/dev/null | awk '{print int($1)}')
		case "${OFF_H}:${ON_H}:${CUR_H}" in
			*[!0-9:]*|*:) ;;
			*)
				IN_NIGHT=0
				if [ "$OFF_H" -gt "$ON_H" ] && { [ "$CUR_H" -ge "$OFF_H" ] || [ "$CUR_H" -lt "$ON_H" ]; }; then
					IN_NIGHT=1
				elif [ "$OFF_H" -lt "$ON_H" ] && [ "$CUR_H" -ge "$OFF_H" ] && [ "$CUR_H" -lt "$ON_H" ]; then
					IN_NIGHT=1
				fi
				if [ "$IN_NIGHT" = "1" ]; then
					[ -w /sys/class/leds/green_led/trigger ] && echo none > /sys/class/leds/green_led/trigger 2>/dev/null || true
					[ -w /sys/class/leds/green_led/brightness ] && echo 0 > /sys/class/leds/green_led/brightness 2>/dev/null || true
					if [ "$ALERT" != "1" ]; then
						[ -w /sys/class/leds/red_led/trigger ] && echo none > /sys/class/leds/red_led/trigger 2>/dev/null || true
						[ -w /sys/class/leds/red_led/brightness ] && echo 0 > /sys/class/leds/red_led/brightness 2>/dev/null || true
					fi
					logger -t i29-health "Applied boot LED night stealth state (hour=${CUR_H}, off=${OFF_H}, on=${ON_H})"
				fi
				;;
		esac
		: > "$LED_SYNC_FLAG"
	fi
fi

# 10. Mini-IDS: alert once per unknown Wi-Fi client when /etc/i29pro_known_macs allowlist is populated
KNOWN_FILE="/etc/i29pro_known_macs"
IDS_SEEN="/tmp/i29_ids_seen.txt"
if [ -s "$KNOWN_FILE" ] && command -v iw >/dev/null 2>&1; then
	[ -f "$IDS_SEEN" ] || : > "$IDS_SEEN"
	CUR_MACS=$(for _wif in $(iw dev 2>/dev/null | awk '/Interface wlan/{print $2}'); do iw dev "$_wif" station dump 2>/dev/null; done | awk '/^Station /{print tolower($2)}')
	for _mac in $CUR_MACS; do
		if ! grep -qiFx "$_mac" "$KNOWN_FILE" 2>/dev/null; then
			if ! grep -qiFx "$_mac" "$IDS_SEEN" 2>/dev/null; then
				printf '%s\n' "$_mac" >> "$IDS_SEEN"
				logger -t i29-ids "Unknown Wi-Fi client connected: $_mac"
				send_alert "Unknown Wi-Fi device connected: $_mac"
			fi
		fi
	done
fi

# 11. Restore L2 ebtables pause rules if /etc/i29pro_paused_macs is populated and chain missing
PAUSE_FILE="/etc/i29pro_paused_macs"
if [ -s "$PAUSE_FILE" ] && command -v ebtables >/dev/null 2>&1; then
	if ! ebtables -t filter -L i29_pause >/dev/null 2>&1; then
		ebtables -t filter -N i29_pause 2>/dev/null || true
		ebtables -t filter -F i29_pause 2>/dev/null || true
		while IFS= read -r _pmac; do
			case "$_pmac" in
				??:??:??:??:??:??)
					ebtables -t filter -A i29_pause -s "$_pmac" -j DROP 2>/dev/null || true
					ebtables -t filter -A i29_pause -d "$_pmac" -j DROP 2>/dev/null || true
					;;
			esac
		done < "$PAUSE_FILE"
		ebtables -t filter -L FORWARD 2>/dev/null | grep -q 'i29_pause' || ebtables -t filter -I FORWARD 1 -j i29_pause 2>/dev/null || true
		logger -t i29-health "Restored L2 i29_pause ebtables rules from $PAUSE_FILE"
	fi
fi

# 12. Mini-NDR L2/DHCP instant webhook alert on new arp_spoof or rogue_dhcp increments
NDR_CNT_FILE="/tmp/i29_ndr_last.cnt"
if pidof i29prod >/dev/null 2>&1 && command -v ubus >/dev/null 2>&1 && command -v jsonfilter >/dev/null 2>&1; then
	NDR_JSON=$(ubus call i29prod getFast 2>/dev/null || true)
	ARP_C=$(printf '%s' "$NDR_JSON" | jsonfilter -e '@.ndr.arp_spoof_count' 2>/dev/null || echo 0)
	DHCP_C=$(printf '%s' "$NDR_JSON" | jsonfilter -e '@.ndr.rogue_dhcp_count' 2>/dev/null || echo 0)
	case "${ARP_C}:${DHCP_C}" in
		*[!0-9:]*|*:) ARP_C=0; DHCP_C=0 ;;
	esac
	CUR_SUM=$((ARP_C + DHCP_C))
	PREV_SUM=$(cat "$NDR_CNT_FILE" 2>/dev/null || echo 0)
	case "$PREV_SUM" in
		''|*[!0-9]*) PREV_SUM=0 ;;
	esac
	if [ "$CUR_SUM" -gt 0 ] && [ "$CUR_SUM" -gt "$PREV_SUM" ]; then
		logger -t i29-ndr "ALERT: Mini-NDR detected arp_spoof=${ARP_C}, rogue_dhcp=${DHCP_C}"
		send_alert "Mini-NDR Security Alert: arp_spoof=${ARP_C}, rogue_dhcp=${DHCP_C} — check /pro/ Admin & Security"
		ALERT=1
	fi
	printf '%s\n' "$CUR_SUM" > "$NDR_CNT_FILE"
fi

exit 0
