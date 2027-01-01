#!/bin/sh
# Lightweight i29 Pro health guard (runs every 5 min via cron, zero flash writes).
# Supports optional rate-limited webhook alerts via /etc/i29pro_webhook.url (max 1 per 30 min). One that cannot leave waits.

PATH=/usr/sbin:/usr/bin:/sbin:/bin
ALERT=0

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

# Connection Watch of /pro/ (6.12, /etc/i29pro_uplink.conf), from the same cron line as the LED check: pings the one or two targets
# every interval_s and raises an alert (log, webhook, health alert, Home Assistant) when neither answers. After fails_before_action
# checks it may also act, as Tenda's uplink check did (F8):
#   action=wifi_off   no Wi-Fi as long as neither answers: the devices go to another access point. Looked at every minute then, and
#                     the Wi-Fi is back with the first answer
#   action=reboot     the i29 restarts, once for one outage, never in its first ten minutes
# Never before a target has answered since the start, or since the setting was saved: a wrong address must not leave a house without
# Wi-Fi, nor without the page that corrects it.
UPLINK_OFF=/tmp/i29_uplink.wifi_off

# One change of the Wi-Fi at a time: the lock of i29-wifi-reload, kept until the radios have settled. Busy: the next minute tries again
uplink_wifi() {	# $1 = down | up
	mkdir -p /var/lock
	exec 8> /var/lock/i29-wifi-reload.lock
	flock -n 8 || { exec 8>&-; return 1; }
	if [ "$1" = down ]; then
		[ -e "$UPLINK_OFF" ] || logger -t i29-health "WARNING: Wi-Fi switched off until one of these answers:" $_ips
		: > "$UPLINK_OFF"
		wifi down 8>&- >/dev/null 2>&1
	else
		rm -f "$UPLINK_OFF"
		# Too hot: i29-thermal switches it on when it has cooled down
		if [ "$(cat /tmp/i29-thermal.state 2>/dev/null)" != off ]; then
			logger -t i29-health "Wi-Fi switched on again"
			wifi up 8>&- >/dev/null 2>&1
			_i=0
			while sleep 1; _i=$((_i + 1)); [ "$_i" -lt 30 ] && ubus call network.wireless status 2>/dev/null | grep -q '"pending": true'; do :; done
		fi
	fi
	exec 8>&-
}

uplink_check() {
	_uc=/etc/i29pro_uplink.conf
	_act=none
	if grep -qs '^enabled=1' "$_uc"; then
		_act=$(sed -n 's/^action=\([a-z_]*\)$/\1/p' "$_uc")
		case "$_act" in wifi_off|reboot) ;; *) _act=alert ;; esac
	fi
	# The setting was changed, or saved again, while it held the Wi-Fi off
	if [ -e "$UPLINK_OFF" ] && { [ "$_act" != wifi_off ] || [ ! -e /tmp/i29_uplink.seen ]; }; then uplink_wifi up || true; fi
	[ "$_act" != none ] || return 0
	_iv=$(sed -n 's/^interval_s=\([0-9]*\)$/\1/p' "$_uc"); [ -n "$_iv" ] || _iv=60
	_fa=$(sed -n 's/^fails_before_action=\([0-9]*\)$/\1/p' "$_uc")
	case "$_fa" in ''|*[!0-9]*) _fa=3 ;; esac
	[ "$_fa" -ge 2 ] || _fa=2
	[ "$_fa" -le 10 ] || _fa=10
	_now=$(date +%s)
	_last=$(cut -d' ' -f2 /tmp/i29_uplink.state 2>/dev/null); case "$_last" in ''|*[!0-9]*) _last=0 ;; esac
	# 10 s of slack: cron does not start at the same second every minute
	[ -e "$UPLINK_OFF" ] || [ $((_now - _last + 10)) -ge "$_iv" ] || [ "$_now" -lt "$_last" ] || return 0
	_ips=$(sed -n 's/^ip[12]=\([0-9.][0-9.]*\)$/\1/p' "$_uc")
	[ -n "$_ips" ] || return 0
	for _ip in $_ips; do
		if ping -c 2 -W 2 "$_ip" >/dev/null 2>&1; then
			[ -s /tmp/i29_uplink.alert ] && logger -t i29-health "Uplink back: $_ip answers"
			rm -f /tmp/i29_uplink.fails /tmp/i29_uplink.alert /etc/i29_uplink_reboots
			: > /tmp/i29_uplink.seen
			echo "up $_now" > /tmp/i29_uplink.state
			[ ! -e "$UPLINK_OFF" ] || uplink_wifi up || true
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
	[ "$_uf" -ge "$_fa" ] && [ -e /tmp/i29_uplink.seen ] || return 0
	case "$_act" in
		wifi_off)
			# Not on the air: off already, by this, by i29-thermal, by the schedule or by its owner. A setting saved meanwhile may have
			# started it again
			iw dev 2>/dev/null | grep -q Interface || return 0
			uplink_wifi down || return 0
			echo "Wi-Fi off, no answer from" $_ips | cut -c1-60 > /tmp/i29_uplink.alert
			;;
		reboot)
			_up=$(cut -d. -f1 /proc/uptime 2>/dev/null); case "$_up" in ''|*[!0-9]*) _up=0 ;; esac
			_rb=$(cat /etc/i29_uplink_reboots 2>/dev/null); case "$_rb" in ''|*[!0-9]*) _rb=0 ;; esac
			if [ "$_up" -ge 600 ] && [ "$_rb" -lt 1 ]; then
				# Not written down: no restart, or there would be one every ten minutes
				echo 1 > /etc/i29_uplink_reboots && [ -s /etc/i29_uplink_reboots ] || return 0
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
		uplink_check; weak_clients
		[ ! -x /usr/sbin/i29-net-watch ] || /usr/sbin/i29-net-watch --check
		exit 0 ;;
	--locate) led_locate; exit 0 ;;
esac

# Highest temperature in C of the hwmon sensors whose name contains $1 (wave600 = radios, grx500 = processor)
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

# 1. Make sure the SYSTEM LED is checked every minute (one flash write, only when the line is missing)
if [ -f /etc/crontabs/root ] && ! grep -qF 'i29-health-guard.sh --led' /etc/crontabs/root 2>/dev/null; then
	echo '* * * * * /usr/sbin/i29-health-guard.sh --led' >> /etc/crontabs/root
	/etc/init.d/cron restart >/dev/null 2>&1 || true
	logger -t i29-health "Added the SYSTEM LED check to cron"
fi

# 2. Self-heal the enabled core services
for svc in rpcd uhttpd dropbear i29prod; do
	if ls /etc/rc.d/S*"$svc" >/dev/null 2>&1; then
		if ! pidof "$svc" >/dev/null 2>&1; then
			logger -t i29-health "Core service $svc not running; restarting"
			/etc/init.d/"$svc" start >/dev/null 2>&1 || true
			send_alert "Core service $svc was restarted"
			ALERT=1
		fi
	fi
done

# 3. The thermal guard, i29-thermal (procd service) or native in i29prod (Image 18+)
if [ -x /etc/init.d/i29-thermal ] && ls /etc/rc.d/S*i29-thermal >/dev/null 2>&1; then
	if [ -x /usr/sbin/i29prod ] && /usr/sbin/i29prod --has-thermal-guard >/dev/null 2>&1 && pidof i29prod >/dev/null 2>&1; then
		:
	elif ! ps w | grep -v grep | grep -q "i29-thermal"; then
		logger -t i29-health "i29-thermal not running; starting"
		/etc/init.d/i29-thermal start >/dev/null 2>&1 || true
		send_alert "Thermal guard i29-thermal was restarted"
		ALERT=1
	fi
fi

# 4. Radio and processor temperatures from hwmon (warn only). 95 C on a radio; 115 C on the processor, the passive trip point
# of Tenda's kernel (i29-thermal already slows it down there).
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

# 4-bis. Each enabled Wi-Fi band keeps its hostapd and its networks up. Detect and warn only, never restart anything: the driver
# starts its firmware again by itself. Warned after two runs in a row (about 10 min), so that a restart is not reported.
# /tmp/i29_wifi.alert holds the message while it lasts: i29prod and /pro/ add it to the health alerts, so Home Assistant sees
# it through MQTT ("Health problem"). RAM only, no flash write.
WIFI_MSG=""
WIFI_JUDGED=0
WIFI_RUNS=2
# netifd knows which networks should be there, hostapd and the interface say whether each one is on the air. Not
# judged: a band or a network switched off in the settings, a band stopped by hand ("wifi down"), and everything when netifd
# does not answer. A band that listens for radar before it may transmit gets four runs: that takes up to 10 min.
if command -v ubus >/dev/null 2>&1 && command -v jsonfilter >/dev/null 2>&1; then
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
# i29-thermal switched the Wi-Fi off, too hot. Said at once, with the reason.
if [ "$(cat /tmp/i29-thermal.state 2>/dev/null)" = "off" ]; then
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

# 6. The hardware offload engine (PAE) that the image loads must be there
if grep -qs "^grx500-pae" /etc/modules.d/* && ! grep -qs "^grx500_pae " /proc/modules; then
	logger -t i29-health "WARNING: the hardware offload engine (grx500_pae) is not loaded"
	send_alert "Hardware offload engine grx500_pae not loaded"
	ALERT=1
fi

# 6-bis. /overlay could not be mounted. The i29 runs on settings kept in RAM, and loses them at each restart (U11). Said
# once; not in the first minutes of a new system, while its storage is being prepared.
_up=$(cut -d. -f1 /proc/uptime 2>/dev/null)
if [ -r /proc/mounts ] && ! grep -q " /overlay " /proc/mounts && [ "${_up:-0}" -ge 300 ]; then
	if [ ! -e /tmp/i29_ram_only.said ]; then
		: > /tmp/i29_ram_only.said
		logger -t i29-health "WARNING: /overlay is not mounted, the settings are lost at the next restart. Restart once; if it comes back: i29-factory-reset yes"
		send_once "Settings in RAM only (/overlay not mounted)"
	fi
	ALERT=1
fi

# 6-ter. The packet hardware carries nothing any more (i29-net-watch, every minute). It may have restarted the i29:
# said once, afterwards, when a message can leave again
if [ -s /tmp/i29-net-watch.stuck ]; then
	send_alert "$(head -n 1 /tmp/i29-net-watch.stuck)"
	ALERT=1
fi
_back=$(sed -n 's/^Restarted by i29-net-watch on //p' /etc/i29_net_stall.txt 2>/dev/null)
if [ -n "$_back" ]; then
	logger -t i29-health "WARNING: the network had stopped, i29-net-watch restarted the i29 on $_back. Reading: /etc/i29_net_stall.told"
	send_once "The network had stopped, the i29 restarted by itself on $_back"
	mv /etc/i29_net_stall.txt /etc/i29_net_stall.told
fi

# 6-quater. The rescue system starts by itself after three failed starts. It has been in the flash since the installation and nobody
# reads it before that day, so read it once a day, with the checks of the boot guard (guard.c, image_ok): the checksum of its
# header, then the one of its content (T260). BusyBox has no crc32, but what gzip writes ends with one. Bad twice in a row
# before it is said. /tmp/i29_rescue.alert holds the message while it lasts, as for the Wi-Fi.
crc32() { gzip -c | tail -c 8 | hexdump -v -n 4 -e '4/1 "%02x "' | awk '{ print $4 $3 $2 $1 }'; }
rescue_good() {	# $1 = its place in the flash, $2 = the size of that place
	_h=$(head -c 64 "$1" 2>/dev/null | hexdump -v -e '1/1 "%02x"')
	case "${#_h}:$_h" in 128:27051956*) ;; *) return 1 ;; esac
	_n=$((0x$(echo "$_h" | cut -c25-32)))
	[ "$_n" -gt 0 ] && [ "$_n" -le $(($2 - 64)) ] || return 1
	[ "$({ head -c 4 "$1"; printf '\0\0\0\0'; head -c 64 "$1" | tail -c 56; } 2>/dev/null | crc32)" = "$(echo "$_h" | cut -c9-16)" ] || return 1
	[ "$(tail -c +65 "$1" 2>/dev/null | head -c "$_n" | crc32)" = "$(echo "$_h" | cut -c49-56)" ]
}
_rp=$(sed -n 's/^\(mtd[0-9]*\): \([0-9a-f]*\) .*"rescue"$/\1 \2/p' "${I29_PROC_MTD:-/proc/mtd}" 2>/dev/null)
if [ -n "$_rp" ]; then	# not with the flash layout of Tenda
	read -r _rok _rat 2>/dev/null < /tmp/i29_rescue.state || { _rok=new; _rat=0; }
	if [ "$_rok" != good ] && [ "$_rok" != bad ] || [ $((${_up:-0} - _rat)) -ge 86400 ]; then
		if rescue_good "${I29_DEV:-/dev}/${_rp% *}" $((0x${_rp#* })); then
			rm -f /tmp/i29_rescue.alert
			_rok=good
		elif [ "$_rok" = new ] || [ "$_rok" = good ]; then
			_rok=again
		else
			_rok=bad
			if [ ! -s /tmp/i29_rescue.alert ]; then
				echo "Rescue system damaged, no update before a repair" > /tmp/i29_rescue.alert
				logger -t i29-health "WARNING: the rescue system in the flash is damaged. The i29 works, but after a failed update it would not repair itself"
				send_once "Rescue system damaged, no update before a repair"
			fi
		fi
		echo "$_rok ${_up:-0}" > /tmp/i29_rescue.state
	fi
	[ ! -s /tmp/i29_rescue.alert ] || ALERT=1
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
	# The i29 starts at the date of its newest file: the year says nothing, wait for the network time (hotplug.d/ntp)
	[ -e /tmp/i29_time_known ] || CUR_YEAR=1970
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
	CUR_MACS=$(for _wif in $(iw dev 2>/dev/null | awk '/Interface /{print $2}'); do iw dev "$_wif" station dump 2>/dev/null; done | awk '/^Station /{print tolower($2)}')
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

# 11. Rules and limits that live only in memory (paused clients, storm limit, speed limits, 802.11k neighbours)
if [ -x /usr/libexec/rpcd/i29pro ] &&
   { [ -s /etc/i29pro_paused_macs ] || [ -s /etc/i29pro_storm.conf ] || [ -s /etc/i29pro_qos.conf ] || [ -s /etc/i29pro_neighbors.json ] || [ -s /etc/i29pro_guest_iso.conf ]; }; then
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
