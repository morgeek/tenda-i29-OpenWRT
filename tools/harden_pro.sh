#!/bin/sh
# Tenda's 4.9 system only, legacy since 2026-12-21: the Linux 6.12 image does not use this script.
# Idempotent network, kernel, cron, and service hardening for i29 Pro (Tenda i29 V1.0).
# Safe over SSH: uses `-m conntrack --ctstate NEW` so active sessions are never dropped,
# and keeps Dropbear password auth ON unless --ssh-key-only is passed with valid keys.
#
# Usage:
#   sh harden_pro.sh [--ssh-key-only] [--metrics-token <TOKEN>] [--timezone <TZ>] [--allow-http]

set -e
PATH=/usr/sbin:/usr/bin:/sbin:/bin

SSH_KEY_ONLY=0
METRICS_TOKEN=""
TIMEZONE=""
ALLOW_HTTP=0

while [ $# -gt 0 ]; do
	case "$1" in
		--ssh-key-only)
			SSH_KEY_ONLY=1
			shift
			;;
		--metrics-token)
			[ $# -ge 2 ] || { echo "ERR: --metrics-token requires a value" >&2; exit 1; }
			METRICS_TOKEN="$2"
			shift 2
			;;
		--timezone)
			[ $# -ge 2 ] || { echo "ERR: --timezone requires a value" >&2; exit 1; }
			TIMEZONE="$2"
			shift 2
			;;
		--allow-http)
			ALLOW_HTTP=1
			shift
			;;
		*)
			echo "Unknown option: $1" >&2
			exit 1
			;;
	esac
done

echo "=== 1. Applying kernel sysctl hardening & Wi-Fi 6 TCP/RPS tuning ==="
mkdir -p /etc/sysctl.d
cat <<'EOF' > /etc/sysctl.d/99-i29-pro.conf
net.ipv4.tcp_syncookies = 1
net.ipv4.conf.all.rp_filter = 2
net.ipv4.conf.default.rp_filter = 2
net.ipv4.conf.all.accept_redirects = 0
net.ipv4.conf.default.accept_redirects = 0
net.ipv4.conf.all.send_redirects = 0
net.ipv4.conf.default.send_redirects = 0
net.ipv4.conf.all.accept_source_route = 0
net.ipv4.conf.default.accept_source_route = 0
net.ipv4.icmp_echo_ignore_broadcasts = 1
net.ipv4.tcp_rfc1337 = 1
net.core.rmem_max = 524288
net.core.wmem_max = 524288
net.ipv4.tcp_rmem = 4096 87380 524288
net.ipv4.tcp_wmem = 4096 16384 524288
net.core.rps_sock_flow_entries = 1024
EOF
sysctl -p /etc/sysctl.d/99-i29-pro.conf

echo "=== 1b. Enabling RPS packet steering (CPU1 only; preserves CPU0 mtlk IRQ & Core1 CPU2/cbm_dqm + CPU3/MPEFW) ==="
RC_LOCAL="/etc/rc.local"
[ -f "$RC_LOCAL" ] || printf '#!/bin/sh\nexit 0\n' > "$RC_LOCAL"
awk '
	/^# BEGIN i29-pro-rps$/ { skip=1; next }
	/^# END i29-pro-rps$/   { skip=0; next }
	!skip { print }
' "$RC_LOCAL" | awk '
	/^exit 0$/ && !done {
		print "# BEGIN i29-pro-rps"
		print "for _if in eth1 eth0_4 wlan2.1 wlan0.1; do"
		print "  [ -f \"/sys/class/net/$_if/queues/rx-0/rps_cpus\" ] && echo 2 > \"/sys/class/net/$_if/queues/rx-0/rps_cpus\" 2>/dev/null || true"
		print "  [ -f \"/sys/class/net/$_if/queues/rx-0/rps_flow_cnt\" ] && echo 256 > \"/sys/class/net/$_if/queues/rx-0/rps_flow_cnt\" 2>/dev/null || true"
		print "done"
		print "[ -x /usr/sbin/i29-health-guard.sh ] && { /usr/sbin/i29-health-guard.sh --hw-only >/dev/null 2>&1 || true; (sleep 15; /usr/sbin/i29-health-guard.sh --hw-only >/dev/null 2>&1 || true) & }"
		print "# END i29-pro-rps"
		done=1
	}
	{ print }
' > "${RC_LOCAL}.tmp"
mv "${RC_LOCAL}.tmp" "$RC_LOCAL"
for _if in eth1 eth0_4 wlan2.1 wlan0.1; do
	[ -f "/sys/class/net/$_if/queues/rx-0/rps_cpus" ] && echo 2 > "/sys/class/net/$_if/queues/rx-0/rps_cpus" 2>/dev/null || true
	[ -f "/sys/class/net/$_if/queues/rx-0/rps_flow_cnt" ] && echo 256 > "/sys/class/net/$_if/queues/rx-0/rps_flow_cnt" 2>/dev/null || true
done

mkdir -p /etc/hotplug.d/net
cat <<'EOF' > /etc/hotplug.d/net/99-i29-rps
#!/bin/sh
[ "$ACTION" = "add" ] || exit 0
case "$INTERFACE" in
  eth1|eth0_4|wlan2.1|wlan0.1)
    [ -f "/sys/class/net/$INTERFACE/queues/rx-0/rps_cpus" ] && echo 2 > "/sys/class/net/$INTERFACE/queues/rx-0/rps_cpus" 2>/dev/null || true
    [ -f "/sys/class/net/$INTERFACE/queues/rx-0/rps_flow_cnt" ] && echo 256 > "/sys/class/net/$INTERFACE/queues/rx-0/rps_flow_cnt" 2>/dev/null || true
    [ -x /usr/sbin/i29-health-guard.sh ] && /usr/sbin/i29-health-guard.sh --hw-only >/dev/null 2>&1 || true
    ;;
  wlan0|wlan2)
    [ -x /usr/sbin/i29-health-guard.sh ] && /usr/sbin/i29-health-guard.sh --hw-only >/dev/null 2>&1 || true
    ;;
esac
EOF
chmod 755 /etc/hotplug.d/net/99-i29-rps

echo "=== 2. Installing idempotent iptables rate-limiting in /etc/firewall.user ==="
FW_FILE="/etc/firewall.user"
[ -f "$FW_FILE" ] || : > "$FW_FILE"
awk '
	/^# BEGIN i29-pro-ratelimit$/ { skip=1; next }
	/^# END i29-pro-ratelimit$/   { skip=0; next }
	!skip { print }
' "$FW_FILE" > "${FW_FILE}.tmp"

cat <<'EOF' >> "${FW_FILE}.tmp"
# BEGIN i29-pro-ratelimit
iptables -N i29_ratelimit 2>/dev/null || true
iptables -F i29_ratelimit
iptables -L input_rule -n 2>/dev/null | grep -q 'i29_ratelimit' || iptables -I input_rule 1 -j i29_ratelimit
iptables -A i29_ratelimit -i lo -j RETURN
# At boot the firewall starts before the network and this file is not run again: br-lan may not exist yet
if [ -d /sys/class/net/br-lan ] || [ "$(uci -q get network.lan.type)" = "bridge" ]; then I29_LAN_BR=1; else I29_LAN_BR=0; fi
[ "$I29_LAN_BR" = "1" ] && iptables -A i29_ratelimit -p tcp --dport 22 ! -i br-lan -m comment --comment "i29_ssh_lan_only" -j DROP
iptables -A i29_ratelimit -p tcp --dport 22 -m conntrack --ctstate NEW -m limit --limit 6/minute --limit-burst 10 -j RETURN
iptables -A i29_ratelimit -p tcp --dport 22 -m conntrack --ctstate NEW -m comment --comment "i29_ssh_rl" -j DROP
[ "$I29_LAN_BR" = "1" ] && iptables -A i29_ratelimit -p tcp -m multiport --dports 80,443 ! -i br-lan -m conntrack --ctstate NEW -m comment --comment "i29_web_lan_only" -j DROP
iptables -A i29_ratelimit -p tcp -m multiport --dports 80,443 -m conntrack --ctstate NEW -m limit --limit 30/second --limit-burst 60 -j RETURN
iptables -A i29_ratelimit -p tcp -m multiport --dports 80,443 -m conntrack --ctstate NEW -m comment --comment "i29_web_rl" -j DROP
# END i29-pro-ratelimit
EOF
mv "${FW_FILE}.tmp" "$FW_FILE"

# Apply now. A firewall reload running at the same time (hotplug after the service restarts
# of the deploy) holds the xtables lock or flushes the chains, which makes the block fail half
# way: retry until the jump and the last rule are really in place. Not `iptables -w` in the
# block itself: fw3 runs firewall.user and must never wait on a lock there.
_fw_ok=0
for _try in 1 2 3 4 5 6 7 8 9 10; do
	sed -n '/^# BEGIN i29-pro-ratelimit$/,/^# END i29-pro-ratelimit$/p' "$FW_FILE" | sh >/tmp/i29_fw_apply.log 2>&1 || true
	if iptables -L input_rule -n 2>/dev/null | grep -q 'i29_ratelimit' &&
	   iptables -L i29_ratelimit -n 2>/dev/null | grep -q 'i29_web_rl'; then
		_fw_ok=1
		break
	fi
	sleep 2
done
if [ "$_fw_ok" != "1" ]; then
	cat /tmp/i29_fw_apply.log >&2
	echo "ERR: could not install the i29_ratelimit firewall rules (see above)" >&2
	exit 1
fi
rm -f /tmp/i29_fw_apply.log

# Harden 'guest' firewall zone so it rejects unsolicited inbound/forwarded traffic by default
if command -v uci >/dev/null 2>&1; then
	_zi=0
	_fw_dirty=0
	while _zn=$(uci -q get "firewall.@zone[$_zi].name" 2>/dev/null); do
		if [ "$_zn" = "guest" ]; then
			[ "$(uci -q get "firewall.@zone[$_zi].input" 2>/dev/null)" != "REJECT" ] && { uci set "firewall.@zone[$_zi].input=REJECT"; _fw_dirty=1; }
			[ "$(uci -q get "firewall.@zone[$_zi].forward" 2>/dev/null)" != "REJECT" ] && { uci set "firewall.@zone[$_zi].forward=REJECT"; _fw_dirty=1; }
		fi
		_zi=$((_zi + 1))
	done
	if [ "$_fw_dirty" = "1" ]; then
		uci commit firewall
		/etc/init.d/firewall reload 2>/dev/null || /etc/init.d/firewall restart 2>/dev/null || true
	fi
fi

echo "=== 3. Removing vendor rc.d/cron traps & enabling i29-health-guard ==="
# Note: keep /bin/msgd + /bin/msgagent enabled (local Unix IPC bus required by /bin/steerd).
for _vsvc in openlldpd led_ctl time_check_wifi_cfg; do
	[ -x "/etc/init.d/$_vsvc" ] && /etc/init.d/"$_vsvc" disable 2>/dev/null || true
	[ -x "/etc/init.d/$_vsvc" ] && /etc/init.d/"$_vsvc" stop 2>/dev/null || true
done
rm -f /etc/rc.d/S*time_check_ucloud /etc/rc.d/S*uhttpd_ap /etc/rc.d/S*openlldpd \
	/etc/rc.d/S*led_ctl /etc/rc.d/S*time_check_wifi_cfg
rm -f /etc/crontabs/root_tmp

# Disable unused vendor /usr/bin/qos daemon when QoS is off, while preserving Intel hardware QoS (/etc/init.d/qosd)
# and /etc/init.d/iptv (br-lan multicast snooping).
QOS_MODE=$(uci -q get qos.manage.mode || true)
if [ "$QOS_MODE" = "0" ] || [ -z "$QOS_MODE" ]; then
	if [ -x /etc/init.d/qos ]; then
		/etc/init.d/qos disable 2>/dev/null || true
		/etc/init.d/qos stop 2>/dev/null || true
		rm -f /etc/rc.d/S[0-9][0-9]qos /etc/rc.d/S[0-9][0-9][0-9]qos
	fi
fi

if [ -f /etc/sh/iw_scan.sh ]; then
	cat <<'EOF' > /etc/sh/iw_scan.sh
#!/bin/sh
# Disabled by i29 Pro hardening (prevents periodic vendor ACS passive scan)
exit 0
EOF
	chmod 755 /etc/sh/iw_scan.sh
fi

CRON_FILE="/etc/crontabs/root"
[ -f "$CRON_FILE" ] || : > "$CRON_FILE"
grep -v -E 'check_ucloud_process\.sh|check_openlldp_process\.sh|check_wifi_cfg_process\.sh|/etc/sh/schedulereboot|/etc/sh/iw_scan\.sh|/usr/sbin/i29-health-guard\.sh' "$CRON_FILE" > "${CRON_FILE}.tmp" || true
echo '*/5 * * * * /usr/sbin/i29-health-guard.sh' >> "${CRON_FILE}.tmp"
mv "${CRON_FILE}.tmp" "$CRON_FILE"
/etc/init.d/cron restart

if [ -x /usr/sbin/i29-health-guard.sh ]; then
	/usr/sbin/i29-health-guard.sh
fi

echo "=== 3b. Configuring logd buffer (128 KiB) & optional timezone ==="
SYS_DIRTY=0
if [ "$(uci -q get system.@system[0].log_size || true)" != "128" ]; then
	uci set system.@system[0].log_size='128'
	SYS_DIRTY=1
fi
if [ -n "$TIMEZONE" ] && [ "$(uci -q get system.@system[0].timezone || true)" != "$TIMEZONE" ]; then
	uci set system.@system[0].timezone="$TIMEZONE"
	SYS_DIRTY=1
fi
if [ "$SYS_DIRTY" = "1" ]; then
	uci commit system
	/etc/init.d/log restart 2>/dev/null || true
fi

echo "=== 4. Switching uhttpd TLS to ECDSA P-256 & tuning concurrency ==="
UHTTPD_DIRTY=0
CUR_KT=$(uci -q get uhttpd.defaults.key_type || true)
if [ "$CUR_KT" != "ec" ] && command -v uhttpd >/dev/null 2>&1; then
	uci set uhttpd.defaults.key_type='ec'
	uci set uhttpd.defaults.ec_curve='P-256'
	rm -f /etc/uhttpd.crt /etc/uhttpd.key
	UHTTPD_DIRTY=1
fi
if [ "$(uci -q get uhttpd.main.max_requests || true)" != "8" ]; then
	uci set uhttpd.main.max_requests='8'
	UHTTPD_DIRTY=1
fi
if [ "$(uci -q get uhttpd.main.http_keepalive || true)" != "30" ]; then
	uci set uhttpd.main.http_keepalive='30'
	UHTTPD_DIRTY=1
fi
if [ "$ALLOW_HTTP" = "0" ] && [ "$(uci -q get uhttpd.main.redirect_https || true)" != "1" ]; then
	uci set uhttpd.main.redirect_https='1'
	UHTTPD_DIRTY=1
fi
if [ "$UHTTPD_DIRTY" = "1" ] && command -v uhttpd >/dev/null 2>&1; then
	uci commit uhttpd
	/etc/init.d/uhttpd restart
fi
[ -f /etc/uhttpd.key ] && chmod 600 /etc/uhttpd.key
# Tenda ships both with mode 0775: the root password hash was readable by every local account
for _f in /etc/shadow /etc/shadow-; do
	if [ -f "$_f" ]; then chmod 600 "$_f"; fi
done
[ -d /root/factory_backup ] && chmod 700 /root/factory_backup && chmod 600 /root/factory_backup/shadow.tenda 2>/dev/null || true

if [ -n "$METRICS_TOKEN" ]; then
	echo "=== 5. Installing /cgi-bin/metrics Bearer token ==="
	printf '%s\n' "$METRICS_TOKEN" > /etc/i29pro_metrics.token
	chmod 600 /etc/i29pro_metrics.token
elif [ ! -s /etc/i29pro_metrics.token ]; then
	echo "=== 5. Generating random /cgi-bin/metrics Bearer token ==="
	umask 077
	dd if=/dev/urandom bs=32 count=1 2>/dev/null | md5sum | cut -d' ' -f1 > /etc/i29pro_metrics.token
	chmod 600 /etc/i29pro_metrics.token
	umask 022
fi

if [ "$SSH_KEY_ONLY" = "1" ]; then
	if [ -s /etc/dropbear/authorized_keys ]; then
		echo "=== 6. Enforcing key-only Dropbear SSH auth ==="
		uci set dropbear.@dropbear[0].PasswordAuth='off'
		uci set dropbear.@dropbear[0].RootPasswordAuth='off'
		uci commit dropbear
		/etc/init.d/dropbear restart
	else
		echo "WARN: --ssh-key-only skipped because /etc/dropbear/authorized_keys is missing or empty" >&2
	fi
fi

echo "Hardening complete."
