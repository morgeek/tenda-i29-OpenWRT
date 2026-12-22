#!/bin/sh
# Tenda's 4.9 system only, legacy since 2026-12-21: the Linux 6.12 image does not use this script.
# On-device validation of the i29 Pro stack (PR #2 hardware checklist, board task T15).
#
# Run ON THE ROUTER as root, e.g. after `deploy_pro_stack.sh` / `upgrade.sh`:
#   sh /tmp/pro/tools/verify_on_device.sh            # full report
#   sh /tmp/pro/tools/verify_on_device.sh --no-probe # strictly read-only
#
# Read-only, except the 2FA probe (disable with --no-probe): it creates a temporary ubus
# session (120 s, i29pro ACL only), sends one harmless call through uhttpd (/ubus setLed with
# an invalid mode: rejected, no change) and destroys the session.
# Never prints secrets. Paste the whole output into the PR. Exit code 1 if any [KO].

PROBE=1
[ "$1" = "--no-probe" ] && PROBE=0

PATH=/usr/sbin:/usr/bin:/sbin:/bin
N_OK=0; N_KO=0; N_WARN=0; N_SKIP=0
ok()   { N_OK=$((N_OK + 1));     echo "[OK]   $*"; }
ko()   { N_KO=$((N_KO + 1));     echo "[KO]   $*"; }
warn() { N_WARN=$((N_WARN + 1)); echo "[WARN] $*"; }
skip() { N_SKIP=$((N_SKIP + 1)); echo "[SKIP] $*"; }
section() { echo; echo "== $*"; }
have() { command -v "$1" >/dev/null 2>&1; }
perm_of() { ls -ld "$1" 2>/dev/null | cut -c1-10; }

UBUS="ubus"
[ -S /var/run/ubus/ubus.sock ] && UBUS="ubus -s /var/run/ubus/ubus.sock"
ubus_call() { $UBUS call "$@" 2>/dev/null; }

echo "i29 Pro on-device verification — $(date -u '+%Y-%m-%dT%H:%M:%SZ' 2>/dev/null)"
echo "host: $(uname -n 2>/dev/null) | kernel: $(uname -r 2>/dev/null) | arch: $(uname -m 2>/dev/null)"
[ "$(id -u 2>/dev/null)" = "0" ] || warn "not running as root: several checks will be incomplete"

# ------------------------------------------------------------------ platform
section "Platform"
case "$(uname -r 2>/dev/null)" in
	4.9.206*) ok "stock kernel 4.9.206" ;;
	*) ko "unexpected kernel $(uname -r) (stock 4.9.206 expected)" ;;
esac
grep -q 'interAptiv' /proc/cpuinfo 2>/dev/null && ok "CPU MIPS interAptiv" || warn "CPU model not recognised"
OV_KB=$(df -k /overlay 2>/dev/null | awk 'NR==2{print $4}')
if [ -n "$OV_KB" ]; then
	[ "$OV_KB" -ge 300 ] && ok "/overlay free: ${OV_KB} KiB" || ko "/overlay almost full: ${OV_KB} KiB (Config Guard snapshots need room)"
else
	skip "/overlay not mounted"
fi
MA_KB=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo 2>/dev/null)
[ -n "$MA_KB" ] && { [ "$MA_KB" -ge 15360 ] && ok "MemAvailable: ${MA_KB} KiB" || warn "MemAvailable low: ${MA_KB} KiB"; }

# ------------------------------------------------------------------ core services
section "Core services"
for p in rpcd uhttpd dropbear i29prod; do
	pidof "$p" >/dev/null 2>&1 && ok "$p running" || ko "$p not running"
done
if netstat -lnt 2>/dev/null | grep -q ':23 '; then warn "telnet (:23) still listening"; else ok "telnet not listening"; fi
[ -e /var/run/ubus.sock ] && ok "ubus socket compat symlink present" || warn "/var/run/ubus.sock missing (health guard recreates it)"

HEALTH=$(ubus_call i29pro getHealth)
[ -n "$HEALTH" ] && ok "rpcd plugin i29pro answers (getHealth)" || ko "rpcd plugin i29pro does not answer"
STATS=$(ubus_call i29prod getStats)
if [ -n "$STATS" ]; then
	VER=$(echo "$STATS" | sed -n 's/.*"version": *"\([^"]*\)".*/\1/p')
	RSS=$(echo "$STATS" | sed -n 's/.*"rss_kb": *\([0-9]*\).*/\1/p')
	ok "i29prod ${VER:-?} answers (RSS ${RSS:-?} KiB)"
	case "$VER" in
		2.[6-9].*|2.[1-9][0-9].*|[3-9].*) ok "i29prod >= 2.6.0 (includes the 2026-12-14 audit fixes)" ;;
		*) ko "i29prod $VER predates the audit fixes: deploy a binary built from this branch (>= 2.6.0)" ;;
	esac
else
	ko "i29prod does not answer on ubus"
fi

# ------------------------------------------------------------------ i29prod sniffers (passive ARP/DHCP)
section "i29prod passive sniffers"
BR_IDX=$(cat /sys/class/net/br-lan/ifindex 2>/dev/null)
if [ -z "$BR_IDX" ]; then
	skip "br-lan absent"
elif [ ! -r /proc/net/packet ]; then
	skip "/proc/net/packet not readable"
else
	# columns: sk RefCnt Type Proto Iface R Rmem User Inode ; Proto is hex (0806 ARP, 0800 IPv4)
	ARP_N=$(awk -v i="$BR_IDX" 'NR>1 && toupper($4)=="0806" && $5==i' /proc/net/packet | wc -l)
	IP_N=$(awk -v i="$BR_IDX" 'NR>1 && toupper($4)=="0800" && $5==i' /proc/net/packet | wc -l)
	[ "$ARP_N" -ge 1 ] && ok "ARP sniffer bound to br-lan (ifindex $BR_IDX)" || ko "no ARP sniffer bound to the current br-lan (ifindex $BR_IDX)"
	[ "$IP_N" -ge 1 ] && ok "DHCP sniffer bound to br-lan (BPF filtered)" || ko "no DHCP sniffer bound to the current br-lan"
	echo "       (re-run after 'network restart' + 30 s: both must re-bind to the new ifindex)"
fi

# ------------------------------------------------------------------ secrets on disk
section "Secret file permissions"
N_SECRETS=$N_OK$N_KO
for f in /etc/i29pro_totp.secret /etc/i29pro_metrics.token /etc/i29pro_webhook.url \
         /etc/i29pro_fleet.json /etc/dropbear/authorized_keys /etc/uhttpd.key /etc/uhttpd.key.bak \
         /etc/hostapd.psk.* /etc/i29acme/account.key /etc/i29acme/config; do
	[ -e "$f" ] || continue
	case "$(perm_of "$f")" in
		-rw-------) ok "$f 0600" ;;
		*) ko "$f is $(perm_of "$f") (expected -rw-------)" ;;
	esac
done
[ "$N_SECRETS" = "$N_OK$N_KO" ] && skip "no secret file present yet"
for f in /etc/shadow /etc/shadow-; do
	[ -e "$f" ] || continue
	case "$(perm_of "$f")" in
		-rw-------|-r--------) ok "$f not readable by other users" ;;
		*) warn "$f is $(perm_of "$f"): the root password hash is readable by other users (stock Tenda mode; chmod 600 fixes it)" ;;
	esac
done
[ -d /etc/i29acme ] && { [ "$(perm_of /etc/i29acme)" = "drwx------" ] && ok "/etc/i29acme 0700" || ko "/etc/i29acme is $(perm_of /etc/i29acme)"; }
[ -s /etc/i29pro_metrics.token ] && {
	TL=$(tr -d '\r\n' < /etc/i29pro_metrics.token | wc -c)
	[ "$TL" -ge 20 ] && ok "metrics token length >= 20" || warn "metrics token shorter than 20 chars (set a new one in /pro/)"
}

# ------------------------------------------------------------------ firewall
section "Firewall (managed i29-pro-ratelimit block)"
if ! have iptables; then
	skip "iptables not found"
elif ! iptables -S i29_ratelimit >/dev/null 2>&1; then
	warn "chain i29_ratelimit absent (run tools/harden_pro.sh)"
else
	RL=$(iptables -S i29_ratelimit 2>/dev/null)
	echo "$RL" | grep -q 'i29_ssh_lan_only' && ok "SSH accepted only from br-lan" || warn "SSH LAN-only rule missing (re-run harden_pro.sh)"
	echo "$RL" | grep -q 'i29_web_lan_only' && ok "web UI accepted only from br-lan" || warn "web LAN-only rule missing (re-run harden_pro.sh)"
	echo "$RL" | grep -q 'i29_ssh_rl' && ok "SSH rate limit present" || warn "SSH rate limit missing"
	iptables -S input_rule 2>/dev/null | grep -q 'i29_ratelimit' && ok "i29_ratelimit hooked into input_rule" || ko "i29_ratelimit not referenced from input_rule"
fi

# The rules above are IPv4 only and the stock system has no ip6tables: nothing may listen on IPv6.
# BusyBox netstat does not show these sockets, /proc/net/tcp6 does (state 0A = LISTEN).
V6=""
for p in 0016:22 0050:80 01BB:443; do
	grep -qE "^ *[0-9]+: [0-9A-F]{32}:${p%%:*} [0-9A-F]+:0000 0A " /proc/net/tcp6 2>/dev/null && V6="$V6 ${p#*:}"
done
[ -z "$V6" ] && ok "SSH and web UI do not listen on IPv6" || warn "listening on IPv6, where no rule filters it: port(s)$V6"

# ------------------------------------------------------------------ web / TLS
section "Web UI / TLS"
[ "$(uci -q get uhttpd.main.ubus_prefix)" = "/ubus" ] && ok "uhttpd /ubus prefix" || ko "uhttpd ubus_prefix is not /ubus"
[ "$(uci -q get rpcd.@rpcd[0].socket)" = "/var/run/ubus/ubus.sock" ] && ok "rpcd socket /var/run/ubus/ubus.sock" || warn "rpcd socket differs from /var/run/ubus/ubus.sock"
CRT=$(uci -q get uhttpd.main.cert); CRT=${CRT:-/etc/uhttpd.crt}
if [ -s "$CRT" ] && grep -qE '^ *[0-9]+: [0-9A-F]+:01BB [0-9A-F]+:0000 0A ' /proc/net/tcp /proc/net/tcp6 2>/dev/null; then
	ok "HTTPS served on :443"
elif [ "$(uci -q get uhttpd.main.redirect_https)" = "1" ]; then
	ko "redirect_https=1 but HTTPS is not served (web UI lockout risk)"
else
	warn "HTTPS not served (redirect disabled, plain HTTP only)"
fi
if [ -x /usr/sbin/i29acme ]; then
	# `i29acme version` exists since 1.1.1; older builds print usage and exit 2.
	AV=$(/usr/sbin/i29acme version 2>/dev/null | sed -n 's/.*"version":"\([^"]*\)".*/\1/p')
	if [ -n "$AV" ]; then
		ok "i29acme $AV (audit + security-review fixes: SAN match, deSEC apex, flock lock)"
	else
		ko "i29acme version command is unavailable: install packages/i29acme_1.1.2-1_mips_mips32.ipk"
	fi
	# Any JSON answer proves the dynamic loader resolved every symbol (BIND_NOW); a missing
	# /rom curl/mbedtls symbol aborts before main() with no output.
	CI=$(/usr/sbin/i29acme cert-info 2>&1)
	if echo "$CI" | grep -q '"ok"'; then
		ok "i29acme starts (BIND_NOW: all /rom curl/mbedtls symbols resolved)"
		echo "$CI" | grep -q '"ok": *true' || warn "i29acme cert-info: $(echo "$CI" | cut -c1-120)"
	else
		ko "i29acme does not start: $(echo "$CI" | head -1 | cut -c1-120)"
	fi
else
	skip "i29acme not installed"
fi

# ------------------------------------------------------------------ 2FA (server-side gate)
section "2FA (server-side gate)"
TOTP=$(ubus_call i29pro getTotpStatus)
TOTP_ON=0
echo "$TOTP" | grep -q '"enabled": *true' && TOTP_ON=1
if [ "$TOTP_ON" = "1" ]; then ok "2FA enabled"; else warn "2FA disabled: the gate cannot be probed (enable it in /pro/ and re-run)"; fi

post_ubus() { # $1 = JSON body -> response on stdout
	for url in https://127.0.0.1/ubus http://127.0.0.1/ubus; do
		if have curl; then
			curl -sk --max-time 10 -H 'Content-Type: application/json' -d "$1" "$url" 2>/dev/null && return 0
		elif have uclient-fetch; then
			uclient-fetch -q -T 10 --no-check-certificate -O - --post-data="$1" "$url" 2>/dev/null && return 0
		else
			wget -q -T 10 --no-check-certificate -O - --post-data="$1" "$url" 2>/dev/null && return 0
		fi
	done
	return 1
}

if [ "$PROBE" = "0" ]; then
	skip "2FA probe disabled (--no-probe)"
elif [ "$TOTP_ON" != "1" ]; then
	skip "2FA probe needs 2FA enabled"
else
	SID=$(ubus_call session create '{"timeout":120}' | sed -n 's/.*"ubus_rpc_session": *"\([0-9a-f]*\)".*/\1/p')
	if [ -z "$SID" ]; then
		skip "could not create a temporary ubus session"
	else
		ubus_call session grant "{\"ubus_rpc_session\":\"$SID\",\"scope\":\"ubus\",\"objects\":[[\"i29pro\",\"*\"]]}" >/dev/null
		RESP=$(post_ubus "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"call\",\"params\":[\"$SID\",\"i29pro\",\"setLed\",{\"mode\":\"i29-verify-noop\"}]}")
		# A client-supplied ubus_rpc_session must never reach the plugin: an empty one would
		# look like a local root call to the gate. uhttpd answers -32602 (invalid params).
		FORGED=$(post_ubus "{\"jsonrpc\":\"2.0\",\"id\":2,\"method\":\"call\",\"params\":[\"$SID\",\"i29pro\",\"setLed\",{\"mode\":\"i29-verify-noop\",\"ubus_rpc_session\":\"\"}]}")
		ubus_call session destroy "{\"ubus_rpc_session\":\"$SID\"}" >/dev/null
		if echo "$FORGED" | grep -q -e '-32602' -e 'TOTP_REQUIRED'; then
			ok "client-supplied ubus_rpc_session is rejected (cannot impersonate a local call)"
		elif [ -n "$FORGED" ]; then
			ko "forged ubus_rpc_session reached i29pro — 2FA bypass (response: $(echo "$FORGED" | cut -c1-120))"
		fi
		if echo "$RESP" | grep -q 'TOTP_REQUIRED'; then
			ok "password-only /ubus session is refused admin calls (TOTP_REQUIRED): uhttpd passes ubus_rpc_session"
		elif [ -z "$RESP" ]; then
			skip "/ubus not reachable from 127.0.0.1 (no curl/uclient-fetch/wget or uhttpd down)"
		else
			ko "admin call NOT gated for a session without 2FA — server-side 2FA ineffective (response: $(echo "$RESP" | cut -c1-120))"
		fi
	fi
fi

# ------------------------------------------------------------------ config & installer state
section "Config Guard / installer"
[ -f /etc/i29_rollback/armed ] && warn "Config Guard armed: an unconfirmed change will roll back" || ok "Config Guard idle"
[ -e /etc/i29_rollback.new ] && warn "leftover /etc/i29_rollback.new (interrupted snapshot)"
PWA=$(uci -q get dropbear.@dropbear[0].PasswordAuth)
[ "$PWA" = "off" ] && ok "Dropbear key-only" || warn "Dropbear password login enabled (harden_pro.sh --ssh-key-only once a key is installed)"
OPKG=$(ls /etc/config/*-opkg 2>/dev/null | tr '\n' ' ')
[ -n "$OPKG" ] && echo "       package defaults kept aside by --keep-conf: $OPKG"
TARL=$(mkdir -p /tmp/i29v.$$ && echo x > /tmp/i29v.$$/f && tar -C /tmp/i29v.$$ -czf /tmp/i29v.$$.tgz f 2>/dev/null && tar -tvzf /tmp/i29v.$$.tgz 2>/dev/null; rm -rf /tmp/i29v.$$ /tmp/i29v.$$.tgz)
echo "$TARL" | grep -qE '^[^ ]+ +[^ ]+ +[0-9]+ +[0-9]{4}-' \
	&& ok "BusyBox tar listing format understood by restoreBackup size check" \
	|| ko "unexpected 'tar -tvzf' format: restoreBackup would refuse every archive ($TARL)"
if have iperf3; then
	iperf3 --help 2>&1 | grep -q -- '--idle-timeout' && ok "iperf3 supports --idle-timeout (startIperf3)" || ko "iperf3 lacks --idle-timeout: startIperf3 server would fail to start"
else
	skip "iperf3 not installed"
fi

# ------------------------------------------------------------------ summary
section "Summary"
echo "OK=$N_OK KO=$N_KO WARN=$N_WARN SKIP=$N_SKIP"
cat <<'EOF'
Manual checks still required (state-changing, not automated):
  1. 2FA with a second browser: enable 2FA, sign in elsewhere with the password only,
     try an admin action -> must return to the login screen.
  2. Restore a normal backup made by createBackup (/pro/ > System).
  3. `/etc/init.d/network restart`, wait 30 s, re-run this script (sniffers re-bound).
  4. startIperf3 from /pro/ + one client test; the server exits after 5 min idle.
  5. From a guest SSID: SSH and the web UI must be refused.
EOF
[ "$N_KO" = "0" ]
