#!/bin/sh
# Lightweight i29 Pro health guard (runs every 5 min via cron, zero flash writes).

PATH=/usr/sbin:/usr/bin:/sbin:/bin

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
		fi
	fi
done

# 3. Ensure factory thermal throttle script stays alive
if [ -x /sbin/limitTemperature.sh ]; then
	if ! ps w | grep -F "limitTemperature.sh" | grep -v grep >/dev/null 2>&1; then
		logger -t i29-health "limitTemperature.sh not running; starting"
		/sbin/limitTemperature.sh >/dev/null 2>&1 </dev/null &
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
		elif [ "$MEM_AVAIL" -lt 15360 ] 2>/dev/null; then
			logger -t i29-health "WARNING: low MemAvailable=${MEM_AVAIL} KiB"
		fi
		;;
esac

exit 0
