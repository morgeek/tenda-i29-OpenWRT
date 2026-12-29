#!/bin/sh
# Lightweight i29 Pro health guard (runs every 5 min via cron, zero flash writes).
# Supports optional rate-limited webhook alerts via /etc/i29pro_webhook.url (max 1 per 30 min). One that cannot leave waits.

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

led_trigger() { sed 's/.*\[\(.*\)\].*/\1/' "${1:-$LED}/trigger" 2>/dev/null; }

led_lit() { [ "$(led_trigger "$1")" != "none" ] || [ "$(cat "$1/brightness" 2>/dev/null)" != "0" ]; }

# LEDs switched off by the night schedule, the button or the dashboard stay off. The white LED is also
# dark while the blue one speaks: led_show leaves a flag then, valid as long as the blue one is lit.
led_is_off() {
	led_lit "$LED" && return 1
	[ -f /tmp/i29_led_blue ] && led_lit "$LED2" && return 1
	rm -f /tmp/i29_led_blue
	return 0
}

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
# eth1/eth0_4 on the stock kernel, lan0/lan1 on Linux 6.12 (the same LED rules there, research/kernel-6.12/pro/stage.sh).
cable_degraded() {
	for _if in eth1 eth0_4 lan0 lan1; do
		[ "$(cat "/sys/class/net/$_if/carrier" 2>/dev/null)" = "1" ] || continue
		[ "$(cat "/sys/class/net/$_if/speed" 2>/dev/null || echo 0)" -ge 1000 ] 2>/dev/null && return 1
	done
	return 0
}

led_set() {
	[ -w "$1/trigger" ] || return 0
	[ "$(led_trigger "$1")" = "$2" ] && { [ "$2" != "none" ] || ! led_lit "$1"; } && return 0
	case "$2" in
		timer) led_blink "$1" 500 ;;
		none) led_dark "$1" ;;
		*) echo "$2" > "$1/trigger" ;;
	esac
	_changed=1
}

# $1 = white trigger, $2 = blue trigger, $3 = reason
led_show() {
	_changed=0
	if [ "$1" = "none" ] && [ "$2" != "none" ]; then : > /tmp/i29_led_blue; else rm -f /tmp/i29_led_blue; fi
	# Dark first, so that both colours are never lit together
	if [ "$1" = "none" ]; then
		led_set "$LED" none; led_set "$LED2" "$2"
	else
		led_set "$LED2" none; led_set "$LED" "$1"
	fi
	[ "$_changed" = "0" ] || logger -t i29-health "LED: $3"
}

# White (green_led in Linux, SYSTEM) and blue (red_led) share one spot in the middle of the case, so only
# one is lit at a time. Most urgent first:
#   white blinking  no internet
#   blue blinking   health alert
#   blue solid      internet works, but no socket has a 1 Gb/s link
#   white solid     all good
# The kernel makes the white one blink from power-on, so it turns solid at the end of a normal boot.
led_refresh() {
	[ -w "$LED/trigger" ] || return 0
	led_locating && return 0
	_cnt="/tmp/i29_led_net.fails"
	# Persistent Stealth Off chosen in /pro/: keep both LEDs dark across reboots and alerts
	if [ "$(cat /etc/i29pro_led.mode 2>/dev/null)" = "off" ]; then
		rm -f "$_cnt" /tmp/i29_led_blue
		led_set "$LED" none
		led_set "$LED2" none
		return 0
	fi
	_sick=0
	[ "$(cat /tmp/i29_health.alert 2>/dev/null)" = "1" ] && _sick=1
	if led_is_off; then
		# At night only a health alert is worth a light; the flag is not set, so the white one stays off after it
		rm -f "$_cnt"
		if [ "$_sick" = "1" ]; then led_set "$LED2" timer; else led_set "$LED2" none; fi
		return 0
	fi
	_lost=0
	if internet_up; then
		rm -f "$_cnt"
	else
		_n=$(( $(cat "$_cnt" 2>/dev/null || echo 0) + 1 ))
		echo "$_n" > "$_cnt"
		# Two failures in a row, so that one lost ping changes nothing
		[ "$_n" -ge 2 ] || return 0
		_lost=1
	fi
	# Read again: the pings take time, and the night schedule may have run meanwhile
	led_is_off && return 0
	led_locating && return 0
	if [ "$_lost" = "1" ]; then
		led_show timer none "no internet, white blinking"
	elif [ "$_sick" = "1" ]; then
		led_show none timer "health alert, blue blinking"
	elif cable_degraded; then
		led_show none default-on "cable below 1 Gb/s, blue solid"
	else
		led_show default-on none "all good, white solid"
	fi
}

# Both LEDs blink fast for a minute, day or night, then go back to what the rules say.
led_locate() {
	[ -w "$LED/trigger" ] || return 0
	led_locating && return 0
	_was=on
	led_is_off && _was=off
	: > /tmp/i29_locate
	rm -f /tmp/i29_led_blue
	led_blink "$LED" 100
	led_blink "$LED2" 100
	sleep "${I29_LOCATE_SEC:-60}"
	# Switched off or on meanwhile (night schedule, button, dashboard): that choice stands
	if [ "$(led_trigger)" = "timer" ]; then
		if [ "$_was" = "off" ]; then led_dark "$LED"; else echo default-on > "$LED/trigger"; fi
	fi
	led_dark "$LED2"
	rm -f /tmp/i29_locate
	led_refresh
}

TS_FILE="/tmp/i29_wh.ts"	# when the last alert left
WH_WAIT="/tmp/i29_wh.wait"	# alerts that could not leave: "22:41 text", one per line

webhook_url() {
	WH_URL=$(head -n 1 /etc/i29pro_webhook.url 2>/dev/null | tr -d '\r\n ')
	case "$WH_URL" in
		http://*|https://*) return 0 ;;
	esac
	return 1
}

# Gives $1 to the webhook and notes the time. Fails only when the text certainly did not leave: no connection (uclient-fetch
# says "Failed to send request", also with -q), or a certificate refused (5), as long as the clock is not set. A server that
# stays silent or answers something else than 200 or 204 (Teams: 202) may have it: sent again, it would come every 5 minutes.
post_alert() {
	case "$WH_URL" in
		*ntfy.sh/*|*/ntfy/*)
			_we=$(wget -qO /dev/null --timeout=5 --header='Title: Tenda i29 Pro Alert' --header='Priority: high' --post-data="$1" "$WH_URL" 2>&1) ;;
		*)
			_we=$(wget -qO /dev/null --timeout=5 --header='Content-Type: application/json' --post-data="{\"content\":\"[i29-pro] $1\",\"text\":\"[i29-pro] $1\"}" "$WH_URL" 2>&1) ;;
	esac
	_wc=$?
	case "$_wc:$_we" in
		5:*|*"Failed to send request"*) return 1 ;;
	esac
	[ "$_wc" = 0 ] || logger -t i29-health "Webhook: the server did not answer 200 or 204 (wget: $_wc)"
	date +%s > "$TS_FILE"
}

send_alert() {
	webhook_url || return 0
	MSG=$(printf '%s' "$1" | tr -d '"\\\r\n')
	if [ ! -s "$WH_WAIT" ]; then
		PREV=$(cat "$TS_FILE" 2>/dev/null)
		case "$PREV" in
			''|*[!0-9]*) PREV=0 ;;
		esac
		[ $(($(date +%s) - PREV)) -lt 1800 ] && return 0
		post_alert "$MSG" && return 0
		WH_TRIED=1
		logger -t i29-health "Webhook: no connection, the alert waits and is tried again every 5 minutes"
	fi
	# The first five, each text once
	grep -qF " $MSG" "$WH_WAIT" 2>/dev/null || [ "$(cat "$WH_WAIT" 2>/dev/null | wc -l)" -ge 5 ] ||
		echo "$(date +%H:%M) $MSG" >> "$WH_WAIT"
}

# For what is said only once: the half hour of silence after another alert would lose it
send_once() {
	rm -f "$TS_FILE"
	send_alert "$1"
}

# At the end of every full run: the alerts that waited leave together, as one message
send_waiting() {
	[ -s "$WH_WAIT" ] && [ -z "${WH_TRIED:-}" ] || return 0
	webhook_url || { rm -f "$WH_WAIT"; return 0; }	# removed in /pro/ meanwhile
	post_alert "Late: $(awk 'NR > 1 { printf "; " } { printf "%s", $0 }' "$WH_WAIT")" || return 0
	rm -f "$WH_WAIT"
	logger -t i29-health "Webhook: the alerts that waited have left"
}

# Uplink watchdog of /pro/ (6.12, /etc/i29pro_uplink.conf), from the same cron line as the LED check: pings the one
# or two targets every interval_s. Default action=alert warns only (log, webhook, health alert, Home Assistant).
# Optional action=wifi_restart (max 2 per outage, 30 min cooldown) or action=reboot (max 1 per outage, uptime >= 10 min)
# restores connectivity without looping (F8 / T205).
uplink_check() {
	_uc=/etc/i29pro_uplink.conf
	grep -qs '^enabled=1' "$_uc" || return 0
	_iv=$(sed -n 's/^interval_s=\([0-9]*\)$/\1/p' "$_uc"); [ -n "$_iv" ] || _iv=60
	_act=$(sed -n 's/^action=\([a-z_]*\)$/\1/p' "$_uc")
	case "$_act" in wifi_restart|reboot) ;; *) _act=alert ;; esac
	_fa=$(sed -n 's/^fails_before_action=\([0-9]*\)$/\1/p' "$_uc")
	case "$_fa" in ''|*[!0-9]*) _fa=3 ;; esac
	[ "$_fa" -ge 2 ] || _fa=2
	[ "$_fa" -le 10 ] || _fa=10
	_now=$(date +%s)
	_last=$(cut -d' ' -f2 /tmp/i29_uplink.state 2>/dev/null); case "$_last" in ''|*[!0-9]*) _last=0 ;; esac
	# 10 s of slack: cron does not start at the same second every minute
	[ $((_now - _last + 10)) -ge "$_iv" ] || [ "$_now" -lt "$_last" ] || return 0
	_ips=$(sed -n 's/^ip[12]=\([0-9.][0-9.]*\)$/\1/p' "$_uc")
	[ -n "$_ips" ] || return 0
	for _ip in $_ips; do
		if ping -c 2 -W 2 "$_ip" >/dev/null 2>&1; then
			[ -s /tmp/i29_uplink.alert ] && logger -t i29-health "Uplink back: $_ip answers"
			rm -f /tmp/i29_uplink.fails /tmp/i29_uplink.alert /tmp/i29_uplink.actions /tmp/i29_uplink.last_action /etc/i29_uplink_reboots
			echo "up $_now" > /tmp/i29_uplink.state
			return 0
		fi
	done
	_uf=$(cat /tmp/i29_uplink.fails 2>/dev/null); case "$_uf" in ''|*[!0-9]*) _uf=0 ;; esac
	_uf=$((_uf + 1)); echo "$_uf" > /tmp/i29_uplink.fails
	echo "down $_now" > /tmp/i29_uplink.state
	if [ "$_uf" -ge 2 ] && [ ! -s /tmp/i29_uplink.alert ]; then
		_um=$(echo "Uplink: no answer from" $_ips | cut -c1-60)
		echo "$_um" > /tmp/i29_uplink.alert
		logger -t i29-health "WARNING: $_um"
		send_alert "$_um"
	fi
	[ "$_uf" -ge "$_fa" ] || return 0
	case "$_act" in
		wifi_restart)
			_ac=$(cat /tmp/i29_uplink.actions 2>/dev/null); case "$_ac" in ''|*[!0-9]*) _ac=0 ;; esac
			_la=$(cat /tmp/i29_uplink.last_action 2>/dev/null); case "$_la" in ''|*[!0-9]*) _la=0 ;; esac
			if [ "$_ac" -lt 2 ] && { [ "$_la" -eq 0 ] || [ $((_now - _la)) -ge 1800 ] || [ "$_now" -lt "$_la" ]; }; then
				echo $((_ac + 1)) > /tmp/i29_uplink.actions
				echo "$_now" > /tmp/i29_uplink.last_action
				logger -t i29-health "WARNING: Uplink action wifi_restart ($((_ac + 1))/2)"
				wifi reload >/dev/null 2>&1 || true
			fi
			;;
		reboot)
			_up=$(cut -d. -f1 /proc/uptime 2>/dev/null); case "$_up" in ''|*[!0-9]*) _up=0 ;; esac
			_rb=$(cat /etc/i29_uplink_reboots 2>/dev/null); case "$_rb" in ''|*[!0-9]*) _rb=0 ;; esac
			if [ "$_up" -ge 600 ] && [ "$_rb" -lt 1 ]; then
				echo 1 > /etc/i29_uplink_reboots
				logger -t i29-health "WARNING: Uplink action reboot (1/1)"
				reboot >/dev/null 2>&1 || true
			fi
			;;
	esac
}

# Weak clients (6.12, "Disconnect below" of /pro/, /etc/i29pro_loadbal.conf): a client under the threshold at two
# checks in a row, one minute apart, is disconnected through hostapd. It may come back, on a better band if it can.
# One that comes back as weak has nothing better: it stays, and is sent away again only once it has been heard well
# since, an hour later at the earliest, or after a day (T197: it lost the network every minute).
weak_clients() {
	_lc=/etc/i29pro_loadbal.conf
	grep -qs '^enabled=1' "$_lc" || return 0
	_min=$(sed -n 's/^kick_below_rssi=\(-[0-9]*\)$/\1/p' "$_lc")
	[ -n "$_min" ] || return 0
	_up=$(cut -d. -f1 /proc/uptime 2>/dev/null)
	for _wif in $(iw dev 2>/dev/null | awk '$1 == "Interface" { print $2 }'); do
		iw dev "$_wif" station dump 2>/dev/null | awk -v i="$_wif" '
			$1 == "Station" { mac = $2 }
			$1 == "signal:" && mac ~ /^[0-9a-f:]+$/ { print i, mac, $2 }'
	done > /tmp/i29_weak.all
	: >> /tmp/i29_weak.txt; : >> /tmp/i29_weak.sent
	# i29_weak.txt: weak at the last check. i29_weak.sent: address, uptime when sent away, heard well since (0 or 1).
	awk -v m="$_min" -v now="${_up:-0}" '
		step == 1 { if (now - $2 < 86400) { sent[$1] = $2; well[$1] = $3 + 0 }; next }
		step == 2 { last[$1 " " $2] = 1; next }
		$3 + 0 >= m + 0 { well[$2] = 1; next }
		{ print "weak", $0
		  if ((($1 " " $2) in last) && (!($2 in sent) || (well[$2] && now - sent[$2] >= 3600))) print "go", $0 }
		END { for (a in sent) print "sent", a, sent[a], well[a] + 0 }
	' step=1 /tmp/i29_weak.sent step=2 /tmp/i29_weak.txt step=3 /tmp/i29_weak.all > /tmp/i29_weak.new
	sed -n 's/^weak //p' /tmp/i29_weak.new > /tmp/i29_weak.txt
	sed -n 's/^sent //p' /tmp/i29_weak.new > /tmp/i29_weak.sent
	sed -n 's/^go //p' /tmp/i29_weak.new | while read -r _wi _wm _ws; do
		ubus call "hostapd.$_wi" del_client "{\"addr\":\"$_wm\",\"reason\":5,\"deauth\":true,\"ban_time\":0}" >/dev/null 2>&1 || continue
		logger -t i29-health "Weak client disconnected: $_wm ($_ws dBm, limit $_min dBm)"
		sed -i "/^$_wm /d" /tmp/i29_weak.sent; echo "$_wm ${_up:-0} 0" >> /tmp/i29_weak.sent
	done
}

case "${1:-}" in
	--led)
		led_refresh
		if [ "$(cat /etc/i29pro_platform 2>/dev/null)" = "owrt" ]; then
			uplink_check; weak_clients
			[ ! -x /usr/sbin/i29-net-watch ] || /usr/sbin/i29-net-watch --check
		fi
		exit 0 ;;
	--locate) led_locate; exit 0 ;;
esac

# Linux 6.12 image (research/kernel-6.12/pro/stage.sh marks it "owrt"): the checks of Tenda's system (its daemons,
# limitTemperature.sh, gPVT, ppacmd, TX limits on wlan0/wlan2) are skipped, and their 6.12 equivalents run instead.
OWRT=0
[ "$(cat /etc/i29pro_platform 2>/dev/null)" = "owrt" ] && OWRT=1

# Highest temperature in C of the hwmon sensors whose name contains $1 (6.12: wave600 = radios, grx500 = processor)
hwmon_max() {
	_max=""
	for _h in /sys/class/hwmon/hwmon*; do
		case "$(cat "$_h/name" 2>/dev/null)" in *"$1"*) ;; *) continue ;; esac
		_t=$(cat "$_h/temp1_input" 2>/dev/null) || continue
		case "$_t" in ''|*[!0-9-]*) continue ;; esac
		_t=$((_t / 1000))
		if [ -z "$_max" ] || [ "$_t" -gt "$_max" ]; then _max=$_t; fi
	done
	echo "$_max"
}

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

[ "$OWRT" = "1" ] || apply_hw_persistence	# 6.12: i29-cpufreq applies the CPU profile
[ "$HW_ONLY" = "1" ] && exit 0

# 1. Preserve factory ubusd socket compatibility symlink
if [ "$OWRT" = "0" ] && [ -S /var/run/ubus/ubus.sock ] && [ ! -e /var/run/ubus.sock ]; then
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
SERVICES="rpcd uhttpd dropbear i29prod msgd msgagent steerd"
[ "$OWRT" = "1" ] && SERVICES="rpcd uhttpd dropbear i29prod"
for svc in $SERVICES; do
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

# 3-bis. 6.12: its thermal guard, i29-thermal (procd service) or native in i29prod (Image 18+)
if [ "$OWRT" = "1" ] && [ -x /etc/init.d/i29-thermal ] && ls /etc/rc.d/S*i29-thermal >/dev/null 2>&1; then
	if [ -x /usr/sbin/i29prod ] && /usr/sbin/i29prod --has-thermal-guard >/dev/null 2>&1 && pidof i29prod >/dev/null 2>&1; then
		:
	elif ! ps w | grep -v grep | grep -q "i29-thermal"; then
		logger -t i29-health "i29-thermal not running; starting"
		/etc/init.d/i29-thermal start >/dev/null 2>&1 || true
		send_alert "Thermal guard i29-thermal was restarted"
		ALERT=1
	fi
fi

# 4-bis. 6.12: radio and processor temperatures from hwmon (warn only). 95 C on a radio, as below; 115 C on the
# processor, the passive trip point of the stock kernel (i29-thermal already slows it down there).
if [ "$OWRT" = "1" ]; then
	RT=$(hwmon_max wave600)
	ST=$(hwmon_max grx500)
	if [ -n "$RT" ] && [ "$RT" -ge 95 ]; then
		logger -t i29-health "WARNING: high Wi-Fi radio temperature ${RT}C"
		send_alert "High Wi-Fi radio temperature: ${RT}C"
		ALERT=1
	fi
	if [ -n "$ST" ] && [ "$ST" -ge 115 ]; then
		logger -t i29-health "WARNING: high processor temperature ${ST}C"
		send_alert "High processor temperature: ${ST}C"
		ALERT=1
	fi
	# T257: warn once per new lost-buffer count when Wi-Fi recovery leaves switch buffers unreturned
	_txl=$(sed -n 's/^tx_frames .* lost=\([0-9]*\).*/\1/p' /sys/bus/pci/devices/0000:01:00.0/dc_diag 2>/dev/null)
	if [ -n "$_txl" ] && [ "$_txl" -gt 0 ] 2>/dev/null; then
		_prev_txl=$(cat /tmp/i29_tx_lost.said 2>/dev/null || echo 0)
		if [ "$_txl" -gt "${_prev_txl:-0}" ] 2>/dev/null; then
			echo "$_txl" > /tmp/i29_tx_lost.said
			logger -t i29-health "WARNING: $_txl switch buffer(s) lost after Wi-Fi recovery (reboot to reclaim)"
			send_alert "Wi-Fi recovery lost $_txl switch buffer(s) (reboot to reclaim)"
		fi
		[ "$_txl" -ge 32 ] && ALERT=1
	fi
fi

# 4. Radio temperature check (warn only, never force reboot)
if [ "$OWRT" = "0" ] && command -v iw >/dev/null 2>&1; then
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

# 4-ter. Each enabled Wi-Fi band keeps its hostapd and its networks up. Detect and warn only, never restart anything: on
# the stock system Tenda's own check_hostapd.sh (cron, every minute) and check_hostapd_memory.sh restart hostapd, and a
# second restarter could fight them; on 6.12 the driver starts its firmware again. Warned after two runs in a row (about
# 10 min), so that a restart is not reported. /tmp/i29_wifi.alert holds the message while it lasts: i29prod and /pro/ add
# it to the health alerts, so Home Assistant sees it through MQTT ("Health problem"). RAM only, no flash write.
WIFI_MSG=""
WIFI_JUDGED=0
WIFI_RUNS=2
if [ "$OWRT" = "0" ] && { [ -d /sys/class/net/wlan0 ] || [ -d /sys/class/net/wlan2 ]; }; then
	WIFI_JUDGED=1
	WIFI_WANT=0
	for _b in "2.4:radio0:wlan0" "5:radio1:wlan2"; do
		_ghz=${_b%%:*}; _r=${_b#*:}; _rad=${_r%%:*}; _if=${_r#*:}
		[ "$(uci -q get wireless.$_rad.disabled 2>/dev/null)" = "1" ] && continue
		WIFI_WANT=$((WIFI_WANT + 1))
		[ "$(cat /sys/class/net/$_if/operstate 2>/dev/null)" = "up" ] || WIFI_MSG="${WIFI_MSG:+$WIFI_MSG, }$_ghz GHz down ($_if)"
	done
	WIFI_HAVE=0
	for _pf in /var/run/wifi-phy*.pid; do
		_pid=$(cat "$_pf" 2>/dev/null)
		case "$_pid" in ''|*[!0-9]*) continue ;; esac
		grep -qs hostapd "/proc/$_pid/cmdline" && WIFI_HAVE=$((WIFI_HAVE + 1))
	done
	[ "$WIFI_HAVE" -lt "$WIFI_WANT" ] && WIFI_MSG="${WIFI_MSG:+$WIFI_MSG, }hostapd $WIFI_HAVE/$WIFI_WANT"
fi
# 6.12: netifd knows which networks should be there, hostapd and the interface say whether each one is on the air. Not
# judged: a band or a network switched off in the settings, a band stopped by hand ("wifi down"), and everything when netifd
# does not answer. A band that listens for radar before it may transmit gets four runs: that takes up to 10 min.
if [ "$OWRT" = "1" ] && command -v ubus >/dev/null 2>&1 && command -v jsonfilter >/dev/null 2>&1; then
	WIFI_ST=$(ubus -t 10 call network.wireless status 2>/dev/null)
	for _rad in radio0 radio1; do
		_up=""; _auto=""; _off=""; _band=""; _nets=""; _bad=""; _good=0
		eval "$(printf '%s' "$WIFI_ST" | jsonfilter -e "_up=@.$_rad.up" -e "_auto=@.$_rad.autostart" -e "_off=@.$_rad.disabled" \
			-e "_band=@.$_rad.config.band" -e "_nets=@.$_rad.interfaces[@.config.mode=\"ap\"].section" 2>/dev/null)"
		[ -n "$_up" ] || continue
		WIFI_JUDGED=1
		[ "$_auto" != "0" ] && [ "$_off" != "1" ] && [ -n "$_nets" ] || continue
		case "$_band" in 2g) _ghz="2.4 GHz" ;; 5g) _ghz="5 GHz" ;; *) _ghz=$_rad ;; esac
		for _net in $_nets; do
			_if=$(printf '%s' "$WIFI_ST" | jsonfilter -e "@.$_rad.interfaces[@.section=\"$_net\"].ifname" 2>/dev/null)
			_say=$(ubus -t 5 call "hostapd.$_if" get_status 2>/dev/null | jsonfilter -e '@.status' 2>/dev/null)
			[ "$_say" = "DFS" ] && WIFI_RUNS=4
			if [ "$_up" = "1" ] && [ "$_say" = "ENABLED" ] && [ "$(cat "/sys/class/net/$_if/operstate" 2>/dev/null)" = "up" ]; then
				_good=$((_good + 1))
			else
				_bad="${_bad:+$_bad }${_if:-$_net}"
			fi
		done
		[ -z "$_bad" ] && continue
		if [ "$_good" = "0" ]; then _bad="$_ghz down"; else _bad="$_ghz without $_bad"; fi
		WIFI_MSG="${WIFI_MSG:+$WIFI_MSG, }$_bad"
	done
	[ -z "$WIFI_MSG" ] || pidof hostapd >/dev/null 2>&1 || WIFI_MSG="hostapd stopped, $WIFI_MSG"
fi
# 6.12: i29-thermal switched the Wi-Fi off, too hot. Said at once, with the reason.
if [ "$OWRT" = "1" ] && [ "$(cat /tmp/i29-thermal.state 2>/dev/null)" = "off" ]; then
	WIFI_MSG="switched off, too hot"
	WIFI_JUDGED=1
	WIFI_RUNS=1
elif [ "$(cat /tmp/i29_wifi.alert 2>/dev/null)" = "Wi-Fi: switched off, too hot" ]; then
	WIFI_JUDGED=1		# over, also when netifd says nothing
fi
if [ "$WIFI_JUDGED" = "1" ]; then
	_fails=$(cat /tmp/i29_wifi.fails 2>/dev/null); case "$_fails" in ''|*[!0-9]*) _fails=0 ;; esac
	if [ -n "$WIFI_MSG" ]; then
		_fails=$((_fails + 1)); echo "$_fails" > /tmp/i29_wifi.fails
		if [ "$_fails" -ge "$WIFI_RUNS" ]; then
			WIFI_MSG=$(printf 'Wi-Fi: %s' "$WIFI_MSG" | cut -c1-60)
			if [ "$(cat /tmp/i29_wifi.alert 2>/dev/null)" != "$WIFI_MSG" ]; then
				logger -t i29-health "WARNING: $WIFI_MSG"
				send_alert "$WIFI_MSG"
			fi
			echo "$WIFI_MSG" > /tmp/i29_wifi.alert
			ALERT=1
		fi
	else
		if [ -s /tmp/i29_wifi.alert ]; then
			logger -t i29-health "Wi-Fi back: every enabled band is up after: $(cat /tmp/i29_wifi.alert)"
		fi
		rm -f /tmp/i29_wifi.fails /tmp/i29_wifi.alert
	fi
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

# 6-bis. 6.12: the hardware offload engine (PAE) that the image loads must be there
if [ "$OWRT" = "1" ] && grep -qs "^grx500-pae" /etc/modules.d/* && ! grep -qs "^grx500_pae " /proc/modules; then
	logger -t i29-health "WARNING: the hardware offload engine (grx500_pae) is not loaded"
	send_alert "Hardware offload engine grx500_pae not loaded"
	ALERT=1
fi

# 6-ter. 6.12: /overlay could not be mounted. The i29 runs on settings kept in RAM, and loses them at each restart (U11). Said
# once; not in the first minutes of a new system, while its storage is being prepared.
_up=$(cut -d. -f1 /proc/uptime 2>/dev/null)
if [ "$OWRT" = "1" ] && [ -r /proc/mounts ] && ! grep -q " /overlay " /proc/mounts && [ "${_up:-0}" -ge 300 ]; then
	if [ ! -e /tmp/i29_ram_only.said ]; then
		: > /tmp/i29_ram_only.said
		logger -t i29-health "WARNING: /overlay is not mounted, the settings are lost at the next restart. Restart once; if it comes back: i29-factory-reset yes"
		send_once "Settings in RAM only (/overlay not mounted)"
	fi
	ALERT=1
fi

# 6-quater. 6.12: the packet hardware carries nothing any more (i29-net-watch, every minute). It may have restarted the i29:
# said once, afterwards, when a message can leave again
if [ "$OWRT" = "1" ] && [ -s /tmp/i29-net-watch.stuck ]; then
	send_alert "$(head -n 1 /tmp/i29-net-watch.stuck)"
	ALERT=1
fi
_back=$(sed -n 's/^Restarted by i29-net-watch on //p' /etc/i29_net_stall.txt 2>/dev/null)
if [ "$OWRT" = "1" ] && [ -n "$_back" ]; then
	logger -t i29-health "WARNING: the network had stopped, i29-net-watch restarted the i29 on $_back. Reading: /etc/i29_net_stall.told"
	send_once "The network had stopped, the i29 restarted by itself on $_back"
	mv /etc/i29_net_stall.txt /etc/i29_net_stall.told
fi

# 7. Keep the result of this run for the LED check made every minute (led_refresh)
echo "$ALERT" > /tmp/i29_health.alert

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
	# 6.12 starts at the date of its newest file: the year says nothing, wait for the network time (hotplug.d/ntp)
	[ "$OWRT" != "1" ] || [ -e /tmp/i29_time_known ] || CUR_YEAR=1970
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
					rm -f /tmp/i29_led_blue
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
	IF_RE='/Interface wlan/'
	[ "$OWRT" = "1" ] && IF_RE='/Interface /'
	CUR_MACS=$(for _wif in $(iw dev 2>/dev/null | awk "${IF_RE}{print \$2}"); do iw dev "$_wif" station dump 2>/dev/null; done | awk '/^Station /{print tolower($2)}')
	for _mac in $CUR_MACS; do
		if ! grep -qiFx "$_mac" "$KNOWN_FILE" 2>/dev/null; then
			if ! grep -qiFx "$_mac" "$IDS_SEEN" 2>/dev/null; then
				printf '%s\n' "$_mac" >> "$IDS_SEEN"
				# The last 500: phones change their address, and this file is in RAM
				[ "$(wc -l < "$IDS_SEEN")" -le 500 ] || { tail -n 500 "$IDS_SEEN" > "$IDS_SEEN.new" && mv "$IDS_SEEN.new" "$IDS_SEEN"; }
				logger -t i29-ids "Unknown Wi-Fi client connected: $_mac"
				send_alert "Unknown Wi-Fi device connected: $_mac"
			fi
		fi
	done
fi

# 10b. A firmware sent to /pro/ and never installed holds up to 12 MB of RAM: removed after half an hour
for _fw in /tmp/i29_fw_upload.bin /tmp/i29_fw_upload.bin.part; do
	[ -f "$_fw" ] || continue
	[ $(( $(date +%s) - $(date -r "$_fw" +%s 2>/dev/null || date +%s) )) -lt 1800 ] || rm -f "$_fw"
done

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

# 11-bis. 6.12: rules and limits that live only in memory (paused clients, storm limit, rate limit, 802.11k neighbours)
if [ "$OWRT" = "1" ] && [ -x /usr/libexec/rpcd/i29pro ] &&
   { [ -s "$PAUSE_FILE" ] || [ -s /etc/i29pro_storm.conf ] || [ -s /etc/i29pro_qos.conf ] || [ -s /etc/i29pro_neighbors.json ] || [ -s /etc/i29pro_guest_iso.conf ]; }; then
	/usr/libexec/rpcd/i29pro --reapply >/dev/null 2>&1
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

send_waiting
exit 0
