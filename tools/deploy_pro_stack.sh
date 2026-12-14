#!/bin/sh
# All-in-one installer to turn a Telnet/SSH-unlocked Tenda i29 V1.0 into i29 OpenWrt Pro.
# Run ON THE ROUTER from a folder containing packages/, packages/luci/, luci-app-i29-pro/, tools/.
#
# Usage:
#   sh deploy_pro_stack.sh [--ap-mode] [--debloat] [--port80] [--harden] [--keep-telnet] [--allow-http]
#     --ap-mode     : keep dnsmasq & https-dns-proxy disabled (safe behind an upstream router, default)
#     --debloat     : disable Tenda cloud/discovery services (keeps ppa, thermal guard, watchdog, steerd)
#     --port80      : disable vendor httpd and move LuCI from :8080 to :80 (keeps :443 HTTPS active)
#     --harden      : apply sysctl, iptables rate-limiting, cron health guard (runs harden_pro.sh)
#     --keep-telnet : keep factory Telnet (:23) running instead of stopping it once SSH (:22) is up
#     --allow-http  : keep uhttpd.main.redirect_https=0 instead of redirecting HTTP -> HTTPS

set -e

AP_MODE=1
DEBLOAT=0
PORT80=0
HARDEN=0
KEEP_TELNET=0
ALLOW_HTTP=0

while [ $# -gt 0 ]; do
	case "$1" in
		--ap-mode) AP_MODE=1; shift ;;
		--router-mode) AP_MODE=0; shift ;;
		--debloat) DEBLOAT=1; shift ;;
		--port80) PORT80=1; shift ;;
		--harden) HARDEN=1; shift ;;
		--keep-telnet) KEEP_TELNET=1; shift ;;
		--allow-http) ALLOW_HTTP=1; shift ;;
		*) echo "Unknown flag: $1" >&2; exit 1 ;;
	esac
done

BASE_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
[ -d "$BASE_DIR/packages" ] || { echo "ERR: packages/ not found in $BASE_DIR" >&2; exit 1; }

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

echo "=== 2. Installing Core Pro + LuCI + Material + mbedtls HTTPS packages ==="
# First deployment from stock: package defaults replace vendor configs (rpcd, uhttpd, luci...).
# Re-run on an existing Pro install: keep current configs (e.g. dropbear key-only auth, DHCP),
# new package defaults are saved as <file>-opkg.
IPK_OPTS=""
if [ -f /usr/libexec/rpcd/i29pro ]; then
	IPK_OPTS="--keep-conf"
	echo "Existing i29 Pro install detected: preserving package conffiles"
fi
# shellcheck disable=SC2086
sh "$BASE_DIR/tools/install_ipk.sh" $IPK_OPTS "$BASE_DIR"/packages/*.ipk "$BASE_DIR"/packages/luci/*.ipk

if [ "$AP_MODE" = "1" ]; then
	/etc/init.d/dnsmasq disable 2>/dev/null || true
	/etc/init.d/https-dns-proxy disable 2>/dev/null || true
fi

echo "=== 3. Installing luci-app-i29-pro v3, /www/pro SPA & Prometheus /cgi-bin/metrics ==="
mkdir -p /usr/libexec/rpcd /usr/share/rpcd/acl.d /usr/share/luci/menu.d /www/luci-static/resources/view/i29pro /www/cgi-bin /www/pro
cp "$BASE_DIR/luci-app-i29-pro/usr/libexec/i29-rdns.sh" /usr/libexec/i29-rdns.sh
cp "$BASE_DIR/luci-app-i29-pro/usr/libexec/rpcd/i29pro" /usr/libexec/rpcd/i29pro
cp "$BASE_DIR/luci-app-i29-pro/usr/share/rpcd/acl.d/luci-app-i29-pro.json" /usr/share/rpcd/acl.d/luci-app-i29-pro.json
cp "$BASE_DIR/luci-app-i29-pro/usr/share/luci/menu.d/luci-app-i29-pro.json" /usr/share/luci/menu.d/luci-app-i29-pro.json
cp "$BASE_DIR/luci-app-i29-pro/www/luci-static/resources/view/i29pro/overview.js" /www/luci-static/resources/view/i29pro/overview.js
cp "$BASE_DIR/luci-app-i29-pro/www/cgi-bin/metrics" /www/cgi-bin/metrics
cp "$BASE_DIR/luci-app-i29-pro/www/cgi-bin/status.json" /www/cgi-bin/status.json
cp "$BASE_DIR/luci-app-i29-pro/www/pro/index.html" /www/pro/index.html
cp "$BASE_DIR/luci-app-i29-pro/www/pro/theme-init.js" /www/pro/theme-init.js
cp "$BASE_DIR/luci-app-i29-pro/www/pro/style.css" /www/pro/style.css
cp "$BASE_DIR/luci-app-i29-pro/www/pro/i18n.js" /www/pro/i18n.js
cp "$BASE_DIR/luci-app-i29-pro/www/pro/app.js" /www/pro/app.js
cp "$BASE_DIR/luci-app-i29-pro/www/pro/manifest.json" /www/pro/manifest.json
cp "$BASE_DIR/luci-app-i29-pro/www/pro/icon.svg" /www/pro/icon.svg
[ -f "$BASE_DIR/luci-app-i29-pro/www/pro/sw.js" ] && cp "$BASE_DIR/luci-app-i29-pro/www/pro/sw.js" /www/pro/sw.js
cp "$BASE_DIR/luci-app-i29-pro/etc/init.d/i29prod" /etc/init.d/i29prod
cp "$BASE_DIR/luci-app-i29-pro/etc/init.d/i29-rollback" /etc/init.d/i29-rollback
cp "$BASE_DIR/luci-app-i29-pro/etc/rc.button/reset" /etc/rc.button/reset
cp "$BASE_DIR/tools/i29-health-guard.sh" /usr/sbin/i29-health-guard.sh
cp "$BASE_DIR/tools/tune_ap_modules.sh" /usr/sbin/i29-tune-ap-modules.sh
chmod 755 /usr/libexec/i29-rdns.sh /usr/libexec/rpcd/i29pro /www/cgi-bin/metrics /www/cgi-bin/status.json /etc/init.d/i29prod /etc/init.d/i29-rollback /etc/rc.button/reset /usr/sbin/i29-health-guard.sh /usr/sbin/i29-tune-ap-modules.sh
if [ -f "$BASE_DIR/bin/i29prod" ]; then
	cp "$BASE_DIR/bin/i29prod" /usr/sbin/i29prod
	chmod 755 /usr/sbin/i29prod
fi
chmod 644 /usr/share/rpcd/acl.d/luci-app-i29-pro.json /usr/share/luci/menu.d/luci-app-i29-pro.json /www/luci-static/resources/view/i29pro/overview.js /www/pro/index.html /www/pro/theme-init.js /www/pro/style.css /www/pro/i18n.js /www/pro/app.js /www/pro/manifest.json /www/pro/icon.svg
[ -f /www/pro/sw.js ] && chmod 644 /www/pro/sw.js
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
uci -q delete uhttpd.main.listen_http || true
if [ "$PORT80" = "1" ]; then
	/etc/init.d/httpd disable 2>/dev/null || true
	/etc/init.d/httpd stop 2>/dev/null || true
	uci add_list uhttpd.main.listen_http='0.0.0.0:80'
else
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

if [ "$HARDEN" = "1" ] && [ -f "$BASE_DIR/tools/harden_pro.sh" ]; then
	echo "=== 6. Running Phase 1 security & health hardening ==="
	sh "$BASE_DIR/tools/harden_pro.sh"
fi

echo "Deployment complete. Check 'netstat -tulnp' and 'df -h /overlay'."
