#!/bin/sh
# Idempotent network, kernel, cron, and service hardening for Tenda i29 V1.0 OpenWrt Pro.
# Safe over SSH: uses `-m conntrack --ctstate NEW` so active sessions are never dropped,
# and keeps Dropbear password auth ON unless --ssh-key-only is passed with valid keys.
#
# Usage:
#   sh harden_pro.sh [--ssh-key-only] [--metrics-token <TOKEN>]

set -e
PATH=/usr/sbin:/usr/bin:/sbin:/bin

SSH_KEY_ONLY=0
METRICS_TOKEN=""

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
		*)
			echo "Unknown option: $1" >&2
			exit 1
			;;
	esac
done

echo "=== 1. Applying kernel sysctl hardening (/etc/sysctl.d/99-i29-pro.conf) ==="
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
EOF
sysctl -p /etc/sysctl.d/99-i29-pro.conf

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
iptables -A i29_ratelimit -p tcp --dport 22 -m conntrack --ctstate NEW -m limit --limit 6/minute --limit-burst 10 -j RETURN
iptables -A i29_ratelimit -p tcp --dport 22 -m conntrack --ctstate NEW -m comment --comment "i29_ssh_rl" -j DROP
iptables -A i29_ratelimit -p tcp -m multiport --dports 80,443 -m conntrack --ctstate NEW -m limit --limit 30/second --limit-burst 60 -j RETURN
iptables -A i29_ratelimit -p tcp -m multiport --dports 80,443 -m conntrack --ctstate NEW -m comment --comment "i29_web_rl" -j DROP
# END i29-pro-ratelimit
EOF
mv "${FW_FILE}.tmp" "$FW_FILE"

sed -n '/^# BEGIN i29-pro-ratelimit$/,/^# END i29-pro-ratelimit$/p' "$FW_FILE" | sh

echo "=== 3. Cleaning cron & enabling i29-health-guard ==="
CRON_FILE="/etc/crontabs/root"
[ -f "$CRON_FILE" ] || : > "$CRON_FILE"
grep -v 'check_ucloud_process.sh' "$CRON_FILE" | grep -v '/usr/sbin/i29-health-guard.sh' > "${CRON_FILE}.tmp" || true
echo '*/5 * * * * /usr/sbin/i29-health-guard.sh' >> "${CRON_FILE}.tmp"
mv "${CRON_FILE}.tmp" "$CRON_FILE"
/etc/init.d/cron restart

if [ -x /usr/sbin/i29-health-guard.sh ]; then
	/usr/sbin/i29-health-guard.sh
fi

echo "=== 4. Switching uhttpd TLS certificate to fast ECDSA P-256 ==="
CUR_KT=$(uci -q get uhttpd.defaults.key_type || true)
if [ "$CUR_KT" != "ec" ] && command -v uhttpd >/dev/null 2>&1; then
	uci set uhttpd.defaults.key_type='ec'
	uci set uhttpd.defaults.ec_curve='P-256'
	uci commit uhttpd
	rm -f /etc/uhttpd.crt /etc/uhttpd.key
	/etc/init.d/uhttpd restart
fi

if [ -n "$METRICS_TOKEN" ]; then
	echo "=== 5. Installing /cgi-bin/metrics Bearer/query token ==="
	printf '%s\n' "$METRICS_TOKEN" > /etc/i29pro_metrics.token
	chmod 600 /etc/i29pro_metrics.token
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
