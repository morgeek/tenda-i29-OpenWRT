#!/bin/sh
# Tenda's 4.9 system only, legacy since 2026-12-21: the Linux 6.12 image does not use this script.
# All-in-one installer to turn a Telnet/SSH-unlocked Tenda i29 V1.0 into i29 Pro.
# Run ON THE ROUTER from a folder containing packages/, packages/luci/, luci-app-i29-pro/, tools/.
#
# Usage:
#   sh deploy_pro_stack.sh [--ap-mode] [--debloat] [--port80] [--harden] [--keep-telnet] [--allow-http]
#                               [--check] [--backup-saved <sha256>]
#     --ap-mode     : keep dnsmasq & https-dns-proxy disabled (safe behind an upstream router, default)
#     --debloat     : disable Tenda cloud/discovery services (keeps ppa, thermal guard, watchdog, steerd)
#     --port80      : disable vendor httpd and move LuCI from :8080 to :80 (keeps :443 HTTPS active);
#                     an upgrade without this flag keeps the HTTP port already in use
#     --harden      : apply sysctl, iptables rate-limiting, cron health guard (runs harden_pro.sh)
#     --keep-telnet : keep factory Telnet (:23) running instead of stopping it once SSH (:22) is up
#     --allow-http  : keep uhttpd.main.redirect_https=0 instead of redirecting HTTP -> HTTPS
#     --with-optional : also install packages/optional/ (dnsmasq, iperf3, https-dns-proxy with
#                     libcares/libev). Implied by --router-mode, which needs dnsmasq. Left out by default since 2026-12-16 to save flash space; an
#                     upgrade without this flag removes the copies of them that an earlier install left
#     --check       : only verify the packages and the free space, then stop (nothing is written to flash)
#     --backup-saved <sha256> : needed to upgrade an existing Pro install. The first run makes a full
#                     copy of /overlay in /tmp and stops; copy it to your PC, compute its SHA-256
#                     THERE, and pass it here. This proves that a usable backup exists off the router.

set -e

AP_MODE=1
DEBLOAT=0
PORT80=0
HARDEN=0
KEEP_TELNET=0
ALLOW_HTTP=0
WITH_OPTIONAL=0
CHECK_ONLY=0
BACKUP_SHA=""

while [ $# -gt 0 ]; do
	case "$1" in
		--ap-mode) AP_MODE=1; shift ;;
		--router-mode) AP_MODE=0; shift ;;
		--debloat) DEBLOAT=1; shift ;;
		--port80) PORT80=1; shift ;;
		--harden) HARDEN=1; shift ;;
		--keep-telnet) KEEP_TELNET=1; shift ;;
		--allow-http) ALLOW_HTTP=1; shift ;;
		--with-optional) WITH_OPTIONAL=1; shift ;;
		--check) CHECK_ONLY=1; shift ;;
		--backup-saved)
			[ $# -ge 2 ] || { echo "ERR: --backup-saved requires the SHA-256 of your copy" >&2; exit 1; }
			BACKUP_SHA=$(echo "$2" | tr 'A-F' 'a-f'); shift 2 ;;
		*) echo "Unknown flag: $1" >&2; exit 1 ;;
	esac
done

BASE_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
[ -d "$BASE_DIR/packages" ] || { echo "ERR: packages/ not found in $BASE_DIR" >&2; exit 1; }

GUARD="$BASE_DIR/tools/overlay_guard.sh"
BACKUP=/tmp/i29-overlay-backup.tar.gz
UPGRADE=0
if [ -f /usr/libexec/rpcd/i29pro ]; then UPGRADE=1; fi

echo "=== 0. Safety checks (nothing is written to flash yet) ==="
# Router mode needs dnsmasq for DHCP and DNS: never remove it from a router that serves them.
if [ "$AP_MODE" = "0" ]; then WITH_OPTIONAL=1; fi
OPTIONAL=""
if [ "$WITH_OPTIONAL" = "1" ] && ls "$BASE_DIR"/packages/optional/*.ipk >/dev/null 2>&1; then
	OPTIONAL="$BASE_DIR/packages/optional"
fi
FREED=""
if [ "$UPGRADE" = "1" ] && [ "$WITH_OPTIONAL" = "0" ] && [ -d "$BASE_DIR/packages/optional" ]; then
	FREED="--freed $BASE_DIR/packages/optional"	# removed at step 1b, before anything is installed
fi
# shellcheck disable=SC2086
sh "$GUARD" check "$BASE_DIR" $OPTIONAL $FREED
if [ "$CHECK_ONLY" = "1" ]; then
	echo "Check passed. Nothing was installed."
	exit 0
fi
if [ "$UPGRADE" = "1" ]; then
	if [ -z "$BACKUP_SHA" ]; then
		sh "$GUARD" backup "$BACKUP"
		cat <<MSG

STOPPED ON PURPOSE: nothing was installed. This router already runs i29 Pro, save it first.
  1. On your PC:      scp -O root@<ROUTER_IP>:$BACKUP .
  2. On your PC:      sha256sum i29-overlay-backup.tar.gz
                      (Windows: certutil -hashfile i29-overlay-backup.tar.gz SHA256)
  3. On the router:   the same command as before, plus  --backup-saved <that SHA-256>
The file holds your passwords and keys: keep it private.
MSG
		exit 3
	fi
	if [ ! -f "$BACKUP" ] || [ "$(sha256sum "$BACKUP" | cut -d' ' -f1)" != "$BACKUP_SHA" ]; then
		echo "ERR: $BACKUP is missing or does not match this SHA-256: run again without --backup-saved" >&2
		exit 1
	fi
	echo "Backup confirmed."
fi

# From here on the flash changes: whatever stops the script, say how to go back.
finish() {
	rc=$?
	[ "$rc" = "0" ] && return 0
	echo "" >&2
	echo "ERR: the deployment did not finish (code $rc). Do NOT reboot and keep this session open." >&2
	if [ "$UPGRADE" = "1" ]; then
		echo "You can run the same command again. To put everything back as it was before:" >&2
		echo "  sh $GUARD restore $BACKUP $BACKUP_SHA" >&2
	fi
	exit "$rc"
}
trap finish EXIT
trap 'exit 130' INT TERM HUP

echo "=== 1. Backing up factory configs ==="
mkdir -p /root/factory_backup
# Each backup is optional: a missing source (no crontab yet, no wireless config) must not
# abort the whole install under `set -e`.
backup_once() { # $1 = source, $2 = backup copy
	[ -f "$2" ] || [ ! -f "$1" ] || cp -p "$1" "$2"
}
backup_once /etc/config/wireless /etc/config/wireless.factory.bak
[ -f /root/factory_backup/rcd.list ] || ls -la /etc/rc.d/ > /root/factory_backup/rcd.list
backup_once /etc/crontabs/root /root/factory_backup/crontab.root
backup_once /etc/rc.local /root/factory_backup/rc.local

# Optional packages left out: remove the copies an earlier install put in /overlay, if they are still
# exactly ours (same bytes as the package). Configs are kept. Done after the backup gate.
remove_optional() {
	for ipk in "$BASE_DIR"/packages/optional/*.ipk; do
		[ -f "$ipk" ] || continue
		rw=$(mktemp -d /tmp/i29_opt.XXXXXX)
		if tar -xzOf "$ipk" ./data.tar.gz > "$rw/data.tgz" 2>/dev/null && mkdir "$rw/d" && tar -xzf "$rw/data.tgz" -C "$rw/d" 2>/dev/null; then
			for svc in "$rw"/d/etc/init.d/*; do
				[ -f "$svc" ] || continue
				n=$(basename "$svc")
				if [ -x "/etc/init.d/$n" ] && cmp -s "$svc" "/etc/init.d/$n"; then
					/etc/init.d/$n stop 2>/dev/null || true
					/etc/init.d/$n disable 2>/dev/null || true
				fi
			done
			( cd "$rw/d" && find . ! -type d ) | while read -r f; do
				f=${f#./}
				case "$f" in etc/config/*|etc/*.conf) continue ;; esac
				if [ -L "$rw/d/$f" ]; then
					# An `if`, not `&&`: on a second run the link is gone, and a false last test would
					# end the loop in error and stop the whole upgrade (set -e).
					if [ -L "/$f" ] && [ "$(readlink "/$f")" = "$(readlink "$rw/d/$f")" ]; then rm -f "/${f:?}"; fi
				elif [ -f "/$f" ] && [ ! -L "/$f" ] && cmp -s "$rw/d/$f" "/$f"; then
					rm -f "/${f:?}"
				fi
			done
			echo "  removed: $(basename "$ipk")"
		fi
		rm -rf "${rw:?}"
	done
}
if [ "$UPGRADE" = "1" ] && [ "$WITH_OPTIONAL" = "0" ]; then
	echo "=== 1b. Removing the optional packages left by an earlier install (configs kept) ==="
	killall iperf3 2>/dev/null || true
	remove_optional
fi

echo "=== 2. Installing Core Pro + LuCI + Material + mbedtls HTTPS packages ==="
# First deployment from stock: package defaults replace vendor configs (rpcd, uhttpd, luci...).
# Re-run on an existing Pro install: keep current configs (e.g. dropbear key-only auth, DHCP),
# new package defaults are saved as <file>-opkg.
IPK_OPTS=""
if [ "$UPGRADE" = "1" ]; then
	IPK_OPTS="--keep-conf"
	echo "Existing i29 Pro install detected: preserving package conffiles"
fi
# shellcheck disable=SC2086
sh "$BASE_DIR/tools/install_ipk.sh" $IPK_OPTS "$BASE_DIR"/packages/*.ipk "$BASE_DIR"/packages/luci/*.ipk
if [ -n "$OPTIONAL" ]; then
	# shellcheck disable=SC2086
	sh "$BASE_DIR/tools/install_ipk.sh" $IPK_OPTS "$OPTIONAL"/*.ipk
fi

if [ "$AP_MODE" = "1" ]; then
	/etc/init.d/dnsmasq disable 2>/dev/null || true
	/etc/init.d/https-dns-proxy disable 2>/dev/null || true
fi

echo "=== 3. Installing luci-app-i29-pro v3, /www/pro SPA & Prometheus /cgi-bin/metrics ==="
mkdir -p /usr/libexec/rpcd /usr/share/rpcd/acl.d /usr/share/luci/menu.d /www/luci-static/resources/view/i29pro /www/cgi-bin /www/pro
# Replace a file in one step (copy next to it, then rename) and only when it changed: a power cut
# or a full flash never leaves half a script behind.
put() { # $1 = mode, $2 = source, $3 = destination
	if ! cmp -s "$2" "$3"; then
		rm -f "${3:?}.i29new"
		cp "$2" "$3.i29new"
		chmod "$1" "$3.i29new"
		mv -f "$3.i29new" "$3"
	fi
	chmod "$1" "$3"
}
APP="$BASE_DIR/luci-app-i29-pro"
for f in usr/libexec/i29-rdns.sh usr/libexec/i29-cfgexport usr/libexec/rpcd/i29pro www/cgi-bin/metrics www/cgi-bin/status.json www/cgi-bin/fw-upload \
         etc/init.d/i29prod etc/init.d/i29-rollback etc/rc.button/reset; do
	put 755 "$APP/$f" "/$f"
done
for f in usr/share/rpcd/acl.d/luci-app-i29-pro.json usr/share/luci/menu.d/luci-app-i29-pro.json \
         www/luci-static/resources/view/i29pro/overview.js www/pro/index.html www/pro/theme-init.js \
         www/pro/style.css www/pro/i18n.js www/pro/app.js www/pro/manifest.json www/pro/icon.svg; do
	put 644 "$APP/$f" "/$f"
done
if [ -f "$APP/www/pro/sw.js" ]; then put 644 "$APP/www/pro/sw.js" /www/pro/sw.js; fi
put 755 "$BASE_DIR/tools/i29-health-guard.sh" /usr/sbin/i29-health-guard.sh
put 755 "$BASE_DIR/tools/tune_ap_modules.sh" /usr/sbin/i29-tune-ap-modules.sh
if [ -f "$BASE_DIR/bin/i29prod" ]; then put 755 "$BASE_DIR/bin/i29prod" /usr/sbin/i29prod; fi
# MQTT 5 link to Home Assistant (static binary of tools/build_mqttd_stock.sh): off until set up in /pro/,
# no default config file (rpcd setMqtt creates it, mode 600)
if [ -f "$BASE_DIR/bin/i29-mqttd" ]; then
	put 755 "$BASE_DIR/bin/i29-mqttd" /usr/sbin/i29-mqttd
	put 755 "$BASE_DIR/research/kernel-6.12/mqttd/files/i29-mqttd.init" /etc/init.d/i29-mqttd
fi
chown -R root:root /www/pro 2>/dev/null || true

echo "=== 4. Applying uci-defaults & factory ubus socket compatibility ==="
for s in /etc/uci-defaults/00_uhttpd_ubus /etc/uci-defaults/30_luci-theme-bootstrap \
         /etc/uci-defaults/30_luci-theme-material /etc/uci-defaults/50_luci-mod-admin-full; do
	[ -f "$s" ] && sh "$s" && rm -f "$s"
done

[ -S /var/run/ubus/ubus.sock ] && [ ! -e /var/run/ubus.sock ] && ln -s /var/run/ubus/ubus.sock /var/run/ubus.sock  # never clobber a real socket
grep -q '/var/run/ubus.sock' /etc/rc.local || \
	sed -i '/^exit 0/i [ -e /var/run/ubus.sock ] || ln -sf /var/run/ubus/ubus.sock /var/run/ubus.sock' /etc/rc.local
grep -q 'i29-health-guard.sh --hw-only' /etc/rc.local || \
	sed -i '/^exit 0/i [ -x /usr/sbin/i29-health-guard.sh ] && { /usr/sbin/i29-health-guard.sh --hw-only >/dev/null 2>\&1 || true; (sleep 15; /usr/sbin/i29-health-guard.sh --hw-only >/dev/null 2>\&1 || true) \& }' /etc/rc.local

uci set rpcd.@rpcd[0].socket='/var/run/ubus/ubus.sock'
uci commit rpcd

uci set uhttpd.main.ubus_socket='/var/run/ubus/ubus.sock'
if [ "$PORT80" = "1" ]; then
	uci -q delete uhttpd.main.listen_http || true
	/etc/init.d/httpd disable 2>/dev/null || true
	/etc/init.d/httpd stop 2>/dev/null || true
	uci add_list uhttpd.main.listen_http='0.0.0.0:80'
elif [ "$UPGRADE" = "0" ] || ! uci -q get uhttpd.main.listen_http >/dev/null; then
	# An upgrade keeps the port in use: without --port80 it must not move the UI back to :8080.
	uci -q delete uhttpd.main.listen_http || true
	uci add_list uhttpd.main.listen_http='0.0.0.0:8080'
fi
uci -q delete uhttpd.main.listen_https || true
uci add_list uhttpd.main.listen_https='0.0.0.0:443'
if [ "$ALLOW_HTTP" = "1" ]; then
	uci set uhttpd.main.redirect_https='0'
else
	uci set uhttpd.main.redirect_https='1'
fi
uci commit uhttpd

uci set luci.themes.Material='/luci-static/material'
uci set luci.main.mediaurlbase='/luci-static/material'
uci commit luci

if [ "$DEBLOAT" = "1" ]; then
	echo "=== 5. Disabling Tenda cloud & discovery bloat ==="
	for svc in time_check_ucloud ucloud ucloud_ctl uhttpd_ap apmng_svr ssdpd type_identify ntdd led_ctl time_check_wifi_cfg; do
		[ -x "/etc/init.d/$svc" ] && /etc/init.d/$svc disable && /etc/init.d/$svc stop || true
	done
	rm -f /etc/crontabs/root_tmp
	if [ -f /etc/crontabs/root ]; then
		grep -v -E 'check_ucloud_process\.sh|check_wifi_cfg_process\.sh' /etc/crontabs/root > /etc/crontabs/root.new || true
		mv /etc/crontabs/root.new /etc/crontabs/root && /etc/init.d/cron restart
	fi
fi

rm -rf /tmp/luci-indexcache /tmp/luci-modulecache/*
/etc/init.d/i29-rollback enable 2>/dev/null || true
/etc/init.d/dropbear enable && /etc/init.d/dropbear start
if [ "$KEEP_TELNET" != "1" ] && netstat -lnt 2>/dev/null | grep -q ':22 '; then
	/etc/init.d/telnet disable 2>/dev/null || true
	/etc/init.d/telnet stop 2>/dev/null || true
fi
if [ ! -s /etc/i29pro_metrics.token ]; then
	umask 077
	dd if=/dev/urandom bs=32 count=1 2>/dev/null | md5sum | cut -d' ' -f1 > /etc/i29pro_metrics.token
	chmod 600 /etc/i29pro_metrics.token
	umask 022
fi
/etc/init.d/rpcd stop 2>/dev/null || true
killall rpcd 2>/dev/null || true
sleep 1
killall -9 rpcd 2>/dev/null || true
/etc/init.d/rpcd enable && /etc/init.d/rpcd start
/etc/init.d/uhttpd enable && /etc/init.d/uhttpd restart
[ -f /etc/uhttpd.key ] && chmod 600 /etc/uhttpd.key
[ -d /root/factory_backup ] && chmod 700 /root/factory_backup && chmod 600 /root/factory_backup/shadow.tenda 2>/dev/null || true
if [ -x /usr/sbin/i29prod ] && [ -x /etc/init.d/i29prod ]; then
	/etc/init.d/i29prod enable && /etc/init.d/i29prod restart
fi
if [ -x /usr/sbin/i29-mqttd ] && [ -x /etc/init.d/i29-mqttd ]; then
	/etc/init.d/i29-mqttd enable && /etc/init.d/i29-mqttd restart
fi

if [ "$HARDEN" = "1" ] && [ -f "$BASE_DIR/tools/harden_pro.sh" ]; then
	echo "=== 6. Running Phase 1 security & health hardening ==="
	sh "$BASE_DIR/tools/harden_pro.sh"
fi

echo "=== 7. Checking that the router is still reachable ==="
wait_for() { # $1 = what, $2 = command
	_i=0
	while [ "$_i" -lt 15 ]; do
		if sh -c "$2" >/dev/null 2>&1; then echo "  ok: $1"; return 0; fi
		_i=$((_i + 1))
		sleep 2
	done
	echo "ERR: $1: no answer" >&2
	return 1
}
wait_for "SSH listening on :22" "netstat -lnt | grep -q ':22 '"
wait_for "web server listening on :443" "netstat -lnt | grep -q ':443 '"
wait_for "i29 Pro service answering" "ubus -s /var/run/ubus/ubus.sock call i29pro getHealth"

echo "Deployment complete. Check 'netstat -tulnp' and 'df -h /overlay'."
