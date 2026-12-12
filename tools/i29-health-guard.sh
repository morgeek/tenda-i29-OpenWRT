#!/bin/sh
# Lightweight i29 Pro health guard (runs every 5 min via cron, zero flash writes).
# Supports optional rate-limited webhook alerts via /etc/i29pro_webhook.url (max 1 per 30 min).

PATH=/usr/sbin:/usr/bin:/sbin:/bin
ALERT=0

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
	PAYLOAD="{\"content\":\"[i29-pro] ${MSG}\",\"text\":\"[i29-pro] ${MSG}\"}"
	if command -v wget >/dev/null 2>&1; then
		wget -qO- --timeout=5 --header='Content-Type: application/json' --post-data="$PAYLOAD" "$WH_URL" >/dev/null 2>&1 || true
	fi
}

# 1. Preserve factory ubusd socket compatibility symlink
if [ -S /var/run/ubus/ubus.sock ] && [ ! -e /var/run/ubus.sock ]; then
	ln -sf /var/run/ubus/ubus.sock /var/run/ubus.sock
	logger -t i29-health "Recreated /var/run/ubus.sock symlink"
fi

# 2. Self-heal enabled core services without touching disabled vendor daemons
for svc in rpcd uhttpd dropbear; do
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

# 7. Hardware Red LED indicator (never touches green_led or night stealth schedule)
if [ -w /sys/class/leds/red_led/trigger ]; then
	if [ "$ALERT" = "1" ]; then
		echo timer > /sys/class/leds/red_led/trigger 2>/dev/null || true
	else
		echo none > /sys/class/leds/red_led/trigger 2>/dev/null || true
		[ -w /sys/class/leds/red_led/brightness ] && echo 0 > /sys/class/leds/red_led/brightness 2>/dev/null || true
	fi
fi

# 8. Record background RAM telemetry sample (0 flash writes)
if command -v ubus >/dev/null 2>&1; then
	ubus call i29pro getFastStatus >/dev/null 2>&1 || true
fi

exit 0
