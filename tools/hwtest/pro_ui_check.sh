#!/bin/sh
# Part A of docs/history/PRO_UI_AUDIT_6.12.md on the i29: the controls of /pro/ that cut nothing. Each one is set through ubus,
# as the page does, then checked in the kernel or in the daemon that owns it, then put back.
#   ssh root@ROUTER 'sh -s read'  < tools/hwtest/pro_ui_check.sh      reads only
#   ssh root@ROUTER 'sh -s write' < tools/hwtest/pro_ui_check.sh      about 5 minutes
#   ssh root@ROUTER 'sh -s cpu'   < tools/hwtest/pro_ui_check.sh      the CPU profiles only, about 40 seconds
# Never here: "wifi reload", the 60 s guard (its rollback reloads the Wi-Fi), a restart, a load test.
# The "write" run raises one false connection alert (Home Assistant "Health"), cleared about two minutes later; it is
# skipped when a webhook is set, because the message would leave the house.
# Every /etc file it may touch is copied first and put back at the end, also after Ctrl-C or a lost connection.
set -u
B=/tmp/pro-ui-check
CF=/sys/devices/system/cpu/cpu0/cpufreq
LEDS=/sys/class/leds
bad=0
ok() { echo "PASS  $*"; }
ko() { echo "FAIL  $*"; bad=$((bad + 1)); }
note() { echo "      $*"; }
R="" NOARG="{}"
call() { R=$(ubus -t 30 call i29pro "$1" "${2:-$NOARG}" 2>&1); }
get() { echo "$R" | jsonfilter -e "$1" 2>/dev/null; }
accepted() { [ "$(get '@.ok')" = true ] && return 0; ko "$1: $(echo "$R" | tr -d '\n\t' | cut -c1-200)"; return 1; }
same() { [ "$2" = "$3" ] && ok "$1: $2" || ko "$1: /pro/ says '$2', the system says '$3'"; }
real() { ls /sys/class/net | sed -n "s/^\(phy$1-ap0\)\$/\1/p"; }
limits() { # RADIO KB/S KB/S: the main network, downwards; each of its devices, upwards
	call setQosConfig "{\"section\":\"radio$1_0\",\"down_kbps\":$2,\"up_kbps\":0,\"dev_down_kbps\":0,\"dev_up_kbps\":$3}"
}
work() { # hundredths of a second for a fixed calculation: the real speed of the processor
	w0=$(cut -d' ' -f1 /proc/uptime | tr -d .)
	dd if=/dev/zero bs=64k count=64 2>/dev/null | sha256sum >/dev/null
	echo $(($(cut -d' ' -f1 /proc/uptime | tr -d .) - w0))
}

read_checks() {
	echo "== version"; cat /proc/version | cut -c1-60; md5sum /usr/libexec/rpcd/i29pro /usr/sbin/i29-health-guard.sh
	echo "== what the image can do (caps) and health"
	call getStatus; note "caps: $(get '@.caps')"
	# what the driver announces since patch 0048; before it, 32
	top=$(iw phy | awk '/Maximum associated stations/ {print $NF; exit}')
	same "client limit" "$(get '@.caps.max_clients')" "${top:-32}"
	same "cpufreq offered" "$(get '@.caps.cpufreq')" "$([ -e $CF/scaling_governor ] && echo true || echo false)"
	same "WPA-Enterprise offered" "$(get '@.caps.radius')" "$(hostapd -veap >/dev/null 2>&1 && echo true || echo false)"
	same "rate limit offered" "$(get '@.caps.qos')" "$(command -v tc >/dev/null && echo true || echo false)"
	for p in 0 1; do
		iw phy phy$p info 2>/dev/null | grep -q channel_switch && note "phy$p announces a channel switch" || note "phy$p announces no channel switch"
	done
	call getHealth; note "health: $(echo "$R" | tr -d '\n\t' | cut -c1-500)"
	echo "== network"
	call getNetworkOverview
	same "address" "$(get '@.interfaces[@.name="lan"].ipaddr')" "$(ip -4 addr show br-lan | sed -n 's/.*inet \([0-9.]*\).*/\1/p' | head -1)"
	same "gateway" "$(get '@.interfaces[@.name="lan"].gateway')" "$(ip route | sed -n 's/^default via \([0-9.]*\).*/\1/p' | head -1)"
	note "IPv6 mode shown: $(get '@.ipv6_config.mode'), lan6 in uci: $(uci -q get network.lan6.proto || echo none)"
	call getExtendedStatus
	for i in 0 1; do
		n=$(get "@.lan_ports[$i].iface"); [ -n "$n" ] || { ko "LAN port $i missing"; continue; }
		if [ "$(cat /sys/class/net/$n/carrier 2>/dev/null)" = 1 ]; then s=$(cat /sys/class/net/$n/speed); else s=0; fi
		same "speed of $n" "$(get "@.lan_ports[$i].speed")" "$s"
	done
	note "conntrack: /pro/ $(get '@.conntrack_count')/$(get '@.conntrack_max'), kernel $(cat /proc/sys/net/netfilter/nf_conntrack_count)/$(cat /proc/sys/net/netfilter/nf_conntrack_max); first: $(get '@.conntrack[0]' | tr -d '\n\t')"
	note "session: $(get '@.web_timeout_s') s, watch: $(get '@.uplink' | tr -d '\n\t'), client limit: $(get '@.load_balance' | tr -d '\n\t')"
	t=$(uci -q get rpcd.@rpcd[0].timeout); [ "${t:-30}" -le 600 ] && ok "rpcd timeout ${t:-default}: rpcd can restart" || ko "rpcd timeout $t: rpcd will not start again"
	echo "== services"
	call getSystemOverview
	for s in i29prod i29-thermal usteer uhttpd dropbear cron; do
		[ -e /etc/init.d/$s ] || { note "$s: not in the image"; continue; }
		if /etc/init.d/$s running; then r=true; else r=false; fi
		same "$s running" "$(get "@.services[@.name='$s'].running")" "$r"
	done
	same "time zone" "$(get '@.timezone')" "$(cat /tmp/TZ 2>/dev/null)"
	note "date: $(date)"
	echo "== radio, power, processor"
	call getHardwareOverview
	for x in "24:0" "5:1"; do
		d=$(real "${x#*:}"); same "power of $d" "$(get "@.tx_limit.live_${x%:*}_dbm" | cut -d. -f1)" "$(iw dev "$d" info | sed -n 's/.*txpower \([0-9]*\).*/\1/p')"
	done
	same "governor" "$(get '@.cpufreq.governor')" "$(cat $CF/scaling_governor)"
	note "cpufreq: $(get '@.cpufreq' | tr -d '\n\t')"
	note "kernel:  $(for f in scaling_driver scaling_available_governors scaling_available_frequencies scaling_min_freq scaling_max_freq cpuinfo_max_freq scaling_cur_freq; do printf '%s=%s; ' $f "$(cat $CF/$f 2>/dev/null)"; done)"
	note "temperatures: $(get '@.rf_thermals' | tr -d '\n\t'), hwmon $(cat /sys/class/hwmon/hwmon*/temp1_input 2>/dev/null | tr '\n' ' ')"
	call getStatus; note "tuning shown: $(get '@.wifi_tuning' | tr -d '\n\t')"
	note "hostapd: $(grep -hE '^(beacon_int|rts_threshold|dtim_period|bss_transition|preamble|ap_max_inactivity|uapsd_advertisement_enabled|max_num_sta)=' /var/run/hostapd-phy1.conf | tr '\n' ' ')"
	echo "== diagnostics"
	call runDiag '{"tool":"ping","target":"127.0.0.1"}'; echo "$R" | grep -q '0% packet loss' && ok "ping" || ko "ping: $(echo "$R" | tr -d '\n' | cut -c1-200)"
	call runDiag '{"tool":"nslookup","target":"nowhere.invalid"}'; note "failing lookup shows: $(echo "$R" | tr -d '\n\t' | cut -c1-200)"
	for m in getLogs getDmesg getProcesses getFirewallOverview getRoamingEvents getRadioAdvanced getConfigDiff getAuditLog; do
		call $m; case $R in "{"*) ok "$m answers ($(echo "$R" | wc -c) bytes)" ;; *) ko "$m: $(echo "$R" | cut -c1-150)" ;; esac
	done
	return 0
}

restore() {
	trap - EXIT INT TERM HUP
	[ -d "$B" ] || return 0
	echo "== everything back"
	for d in 0 1; do limits $d 0 0; done	# the ones from before come back with their file, by --reapply
	for f in $NAMES; do
		if [ -e "$B/$f" ]; then cp -p "$B/$f" "/etc/$f"; else rm -f "/etc/$f"; fi
	done
	rm -f /tmp/i29_uplink.state /tmp/i29_uplink.fails /tmp/i29_uplink.alert
	# "userspace" first refuses nothing; the clock itself last
	cat "$B/min" > $CF/scaling_min_freq 2>/dev/null; cat "$B/gov" > $CF/scaling_governor 2>/dev/null
	[ -s "$B/set" ] && cat "$B/set" > $CF/scaling_setspeed 2>/dev/null
	for l in green_led red_led; do
		[ -e $LEDS/$l ] || continue
		cat "$B/$l.trigger" > $LEDS/$l/trigger; [ "$(cat "$B/$l.trigger")" = none ] && cat "$B/$l.brightness" > $LEDS/$l/brightness
	done
	/usr/libexec/rpcd/i29pro --reapply
	sleep 2
	b0=$bad
	d=0; for f in $NAMES; do
		if [ -e "$B/$f" ]; then cmp -s "$B/$f" "/etc/$f" || d=1; else [ ! -e "/etc/$f" ] || d=1; fi
	done
	[ $d = 0 ] && ok "every /etc file as before" || ko "an /etc file differs: compare with $B"
	same "governor and minimum as before" "$(cat "$B/gov") $(cat "$B/min")" "$(cat $CF/scaling_governor) $(cat $CF/scaling_min_freq)"
	same "bridge rules as before" "$(cat "$B/nft")" "$(nft list tables bridge | sort | tr '\n' ' ')"
	same "queues as before" "$(cat "$B/tc")" "$(tc qdisc show | grep -c cake)"
	[ "$bad" = "$b0" ] && rm -rf /tmp/pro-ui-check	# kept when something was not put back
	echo "now: $(cat $CF/scaling_cur_freq) kHz, $(wc -l < /proc/net/arp) ARP lines, $(date)"
	echo "== $bad failure(s)"
}
NAMES="i29pro_cpu.profile i29pro_qos.conf i29pro_storm.conf i29pro_uplink.conf i29pro_webtimeout i29pro_button.mode"

write_checks() {
	[ -e "$B" ] && { echo "$B exists: an earlier run did not end. Look at it first."; exit 1; }
	call setButtonAction "{\"mode\":\"$(cat /etc/i29pro_button.mode 2>/dev/null || echo bad)\"}"
	case $R in *2FA*|*TOTP*) echo "Second factor is on: ubus is refused without a session. Nothing was changed."; exit 1 ;; esac
	case $R in "{"*) ;; *) echo "i29pro does not answer ($R). Nothing was changed."; exit 1 ;; esac
	mkdir -p "$B"; chmod 700 "$B"
	for f in $NAMES; do [ -e "/etc/$f" ] && cp -p "/etc/$f" "$B/$f"; done
	cat $CF/scaling_governor > "$B/gov"; cat $CF/scaling_min_freq > "$B/min"
	[ "$(cat "$B/gov")" = userspace ] && cat $CF/scaling_cur_freq > "$B/set"
	for l in green_led red_led; do
		[ -e $LEDS/$l ] || continue
		sed 's/.*\[\(.*\)\].*/\1/' $LEDS/$l/trigger > "$B/$l.trigger"; cat $LEDS/$l/brightness > "$B/$l.brightness"
	done
	nft list tables bridge | sort | tr '\n' ' ' > "$B/nft"; tc qdisc show | grep -c cake > "$B/tc"
	trap restore EXIT; trap 'exit 1' INT TERM HUP

	echo "== CPU profile (before: $(cat "$B/gov"), $(cat $CF/scaling_cur_freq) kHz, work $(work))"
	for p in performance:performance:800000 eco:conservative:150000 balanced:conservative:600000; do
		n=${p%%:*} g=${p#*:}; m=${g#*:} g=${g%:*}
		call setCpuProfile "{\"profile\":\"$n\"}"; accepted "profile $n" && same "$n: /pro/ and the kernel" "$(get '@.governor') $(get '@.min_mhz')" "$g $((m / 1000))"
		# measured also after a refusal: the kernel takes the minimum a moment after the write
		sleep 1; same "$n in the kernel" "$g $m" "$(cat $CF/scaling_governor) $(cat $CF/scaling_min_freq)"
		sleep 11; i=$(cat $CF/scaling_cur_freq); w=$(work); note "$n: idle at $i kHz, fixed work $w hundredths, then $(cat $CF/scaling_cur_freq) kHz, again $(work)"
	done
	call getHardwareOverview; same "profile shown again" "$(get '@.cpufreq.profile')" balanced

	[ "$1" = cpu ] && return 0

	echo "== LEDs"
	g() { sed 's/.*\[\(.*\)\].*/\1/' $LEDS/green_led/trigger; }
	call setLed '{"mode":"off"}'; accepted "LEDs off" && same "LEDs off" "none 0" "$(g) $(cat $LEDS/green_led/brightness)"
	sleep 3
	call setLed '{"mode":"on"}'; accepted "LEDs on" && same "LEDs on" "default-on" "$(g)"

	echo "== speed limits, high enough to disturb nobody"
	for x in 0:100000:100Mbit 1:400000:400Mbit; do
		i=${x%%:*} y=${x#*:}; d=$(real "$i"); k=${y%%:*} s=${y#*:}
		limits "$i" "$k" 900000; accepted "limits on $d" || continue
		call getQosConfig; same "limits on $d run" "$(get "@.nets.radio${i}_0.live")" true
		same "limit of $d" "$s" "$(tc qdisc show dev "$d" | sed -n 's/.*cake.*bandwidth \([^ ]*\).*/\1/p')"
		nft list table netdev i29_rates 2>/dev/null | grep -q "ingress device \"$d\"" && ok "rules on $d" || ko "no rule on $d"
		a=$(cat /sys/class/net/$d/statistics/tx_bytes); sleep 20; b=$(cat /sys/class/net/$d/statistics/tx_bytes)
		note "$d sent $((b - a)) bytes in 20 s; through cake: $(tc -s qdisc show dev "$d" | grep -m1 Sent)"
		limits "$i" 0 0
		{ tc qdisc show dev "$d"; nft list table netdev i29_rates 2>/dev/null; } | grep -q "cake\|$d\"" && ko "limits still on $d" || ok "limits removed from $d"
	done

	echo "== storm limit"
	call setStormControl '{"broadcast":true,"multicast":true}'
	accepted "storm limit" && { nft list table bridge i29_storm >/dev/null 2>&1 && ok "rules in the kernel" || ko "no rule"; }
	sleep 5; nft list table bridge i29_storm 2>/dev/null | grep -E 'limit|counter' | head -4
	call setStormControl '{"broadcast":false,"multicast":false}'
	nft list table bridge i29_storm 2>/dev/null | grep -q limit && ko "rules left" || ok "storm limit removed"

	echo "== automatic sign-out and button (saved values; the page and the finger do the rest)"
	call setWebTimeout '{"timeout_s":900}'; accepted "sign-out" && { call getStatus; same "sign-out" "$(get '@.web_timeout_s')" 900; }
	t=$(uci -q get rpcd.@rpcd[0].timeout); [ "${t:-30}" -le 600 ] && ok "rpcd's own timeout untouched (${t:-default})" || ko "rpcd timeout $t"
	call setWebTimeout '{"timeout_s":0}'
	for m in none led_stealth; do call setButtonAction "{\"mode\":\"$m\"}"; accepted "button $m" && same "button" "$m" "$(cat /etc/i29pro_button.mode)"; done
	grep -q i29pro_button.mode /etc/rc.button/reset && ok "the button script reads it" || ko "the button script ignores it"

	echo "== refused with a reason, nothing written"
	u=$(uci show network; uci show dhcp; uci show firewall; uci show wireless)
	for x in 'setDhcpPool|{"enabled":true}' 'setWanMacClone|{"mac":"02:00:00:00:00:01"}' 'managePortForward|{"action":"add","name":"x","src_dport":81,"dest_ip":"192.168.1.250","dest_port":81}' 'reclaimApModules|{"persist":false}'; do
		call "${x%%|*}" "${x#*|}"; [ "$(get '@.ok')" = false ] && ok "${x%%|*}: $(get '@.error')" || ko "${x%%|*} accepted"
	done
	[ "$u" = "$(uci show network; uci show dhcp; uci show firewall; uci show wireless)" ] && ok "configuration unchanged" || ko "configuration changed"

	[ -s /etc/i29pro_webhook.url ] && { echo "== connection watch: skipped, a webhook is set and the false alert would leave the house"; return 0; }
	echo "== connection watch, on an address that nobody has (TEST-NET), up to 4 minutes"
	call setUplinkWatchdog '{"enabled":true,"ip1":"192.0.2.1","ip2":"","interval_s":60}'; accepted "watch" || return 0
	n=0; while [ $n -lt 16 ] && [ ! -s /tmp/i29_uplink.alert ]; do sleep 10; n=$((n + 1)); done
	[ -s /tmp/i29_uplink.alert ] && ok "alert after about $((n * 10)) s: $(cat /tmp/i29_uplink.alert)" || ko "no alert after $((n * 10)) s"
	sleep 8; call getHealth; case $R in *plink:*) ok "shown by /pro/" ;; *) ko "not in getHealth" ;; esac
	ubus call i29prod getFast 2>/dev/null | grep -q 'plink:' && ok "shown by i29prod (Home Assistant)" || ko "not in i29prod"
	gw=$(ip route | sed -n 's/^default via \([0-9.]*\).*/\1/p' | head -1)
	call setUplinkWatchdog "{\"enabled\":true,\"ip1\":\"$gw\",\"ip2\":\"\",\"interval_s\":60}"
	n=0; while [ $n -lt 8 ] && [ ! -s /tmp/i29_uplink.state ]; do sleep 10; n=$((n + 1)); done
	same "watch on the gateway" up "$(cut -d' ' -f1 /tmp/i29_uplink.state 2>/dev/null)"
	logread -e i29-health | tail -3
	return 0
}

case "${1:-}" in
	read) read_checks; echo "== $bad failure(s)" ;;
	write|cpu) write_checks "$1" ;;
	*) echo "usage: sh -s read|write|cpu (see the head of this file)"; exit 1 ;;
esac
[ $bad = 0 ]
