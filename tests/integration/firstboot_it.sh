#!/bin/sh
# Runs ONLY inside a throwaway openwrt/rootfs:x86-64-19.07.10 container with the repository
# mounted at /src (writes /etc and /rom). Entry point: tests/integration/run_in_docker.sh
#
# First-boot scripts of i29_pro.bin on a real OpenWrt 19.07 userland (uci, BusyBox ash, rc.common):
#   T2  etc/uci-defaults/99-i29-pro-init  (dirty-overlay reconciliation)
#   T3  etc/init.d/i29-https-guard        (HTTP->HTTPS redirect lockout guard)
INIT=/src/luci-app-i29-pro/etc/uci-defaults/99-i29-pro-init
GUARD=/src/luci-app-i29-pro/etc/init.d/i29-https-guard
fail=0
ok() { echo "  ok: $*"; }
ko() { echo "  FAIL: $*"; fail=1; }

# ---------------------------------------------------------------- T2 fixtures
ROM=/tmp/rom
mkdir -p $ROM/usr/libexec/rpcd $ROM/etc/config $ROM/etc/crontabs
echo '#!/usr/bin/env lua' > $ROM/usr/libexec/rpcd/i29pro
cat > $ROM/etc/config/uhttpd <<'EOF'
config uhttpd 'main'
	list listen_http '0.0.0.0:80'
	list listen_https '0.0.0.0:443'
	option redirect_https '1'
	option ubus_prefix '/ubus'
	option ubus_socket '/var/run/ubus/ubus.sock'

config cert 'defaults'
	option key_type 'ec'
	option ec_curve 'P-256'
EOF
printf "config rpcd\n\toption socket /var/run/ubus/ubus.sock\n\toption timeout 30\n" > $ROM/etc/config/rpcd
printf "config core 'main'\n\toption mediaurlbase '/luci-static/material'\n" > $ROM/etc/config/luci
printf '#!/bin/sh\n[ -x /usr/sbin/i29-health-guard.sh ] && /usr/sbin/i29-health-guard.sh --hw-only\nexit 0\n' > $ROM/etc/rc.local
cat > $ROM/etc/firewall.user <<'EOF'
# BEGIN i29-pro-ratelimit
iptables -N i29_ratelimit 2>/dev/null || true
iptables -A i29_ratelimit -i lo -j RETURN
# END i29-pro-ratelimit
EOF

# "Stock" /overlay state shadowing the image
printf "config uhttpd 'main'\n\tlist listen_http '0.0.0.0:8080'\n" > /etc/config/uhttpd
printf "config rpcd\n\toption socket /var/run/ubus.sock\n" > /etc/config/rpcd
printf "config core 'main'\n\toption mediaurlbase '/luci-static/bootstrap'\n" > /etc/config/luci
printf '#!/bin/sh\n/usr/bin/vendor_thing &\nexit 0\n' > /etc/rc.local
printf 'iptables -A input_rule -s 10.9.9.9 -j DROP\n' > /etc/firewall.user
mkdir -p /etc/crontabs
printf '*/15 * * * * /etc/sh/iw_scan.sh\n0 4 * * 0 /etc/sh/schedulereboot\n30 2 * * * /usr/bin/user_job\n' > /etc/crontabs/root
cat >> /etc/config/firewall <<'EOF'

config zone
	option name 'guest'
	option input 'ACCEPT'
	option forward 'ACCEPT'
	option output 'ACCEPT'
EOF
[ -f /etc/config/network ] && cp /etc/config/network /tmp/network.before
[ -f /etc/config/wireless ] || printf "config wifi-iface 'x'\n\toption ssid 'MyHome'\n\toption key 'secret12345'\n" > /etc/config/wireless
cp /etc/config/wireless /tmp/wireless.before
rm -f /etc/i29pro_metrics.token

echo "=== T2: Path A router (no Pro stack in /rom) -> no change"
mkdir -p /tmp/rom_stock
cp /etc/crontabs/root /tmp/cron.before
I29_ROM=/tmp/rom_stock sh "$INIT"; rc=$?
[ "$rc" = 0 ] && cmp -s /etc/crontabs/root /tmp/cron.before && grep -q bootstrap /etc/config/luci \
	&& ok "exit 0, nothing touched" || ko "Path A router was modified (rc=$rc)"

echo "=== T2: i29_pro.bin over a dirty stock overlay"
I29_ROM=$ROM sh "$INIT"; rc=$?
[ "$rc" = 0 ] && ok "exit 0 (OpenWrt deletes the script)" || ko "exit $rc"
grep -q "ubus_prefix" /etc/config/uhttpd && [ "$(uci -q get uhttpd.main.ubus_prefix)" = "/ubus" ] && ok "uhttpd restored (/ubus)" || ko "uhttpd not restored"
[ "$(uci -q get rpcd.@rpcd[0].socket)" = "/var/run/ubus/ubus.sock" ] && ok "rpcd socket" || ko "rpcd socket"
grep -q material /etc/config/luci && ok "luci Material" || ko "luci theme"
grep -q "i29-health-guard.sh --hw-only" /etc/rc.local && ok "rc.local from image" || ko "rc.local"
grep -q "10.9.9.9" /etc/firewall.user && grep -q "BEGIN i29-pro-ratelimit" /etc/firewall.user \
	&& ok "firewall.user: user rule kept + managed block added" || ko "firewall.user"
grep -qE "iw_scan|schedulereboot" /etc/crontabs/root && ko "vendor cron traps left" || ok "vendor cron traps removed"
grep -q user_job /etc/crontabs/root && grep -q i29-health-guard /etc/crontabs/root && ok "user cron kept + health guard" || ko "cron content"
z=$(uci show firewall | sed -n "s/^firewall\.\(@zone\[[0-9]*\]\)\.name='guest'$/\1/p" | head -1)
[ "$(uci -q get firewall.$z.input)" = "REJECT" ] && [ "$(uci -q get firewall.$z.forward)" = "REJECT" ] && ok "guest zone locked down" || ko "guest zone"
[ -s /etc/i29pro_metrics.token ] && [ "$(ls -l /etc/i29pro_metrics.token | cut -c1-10)" = "-rw-------" ] && ok "metrics token 0600" || ko "metrics token"
cmp -s /etc/config/wireless /tmp/wireless.before && ok "wireless untouched" || ko "wireless modified"
[ ! -f /tmp/network.before ] || cmp -s /etc/config/network /tmp/network.before && ok "network untouched" || ko "network modified"
[ -f /etc/i29pro_premigration/uhttpd ] && grep -q 8080 /etc/i29pro_premigration/uhttpd && ok "stock uhttpd backed up" || ko "backup missing"

echo "=== T2: second run is idempotent"
for f in /etc/config/uhttpd /etc/firewall.user /etc/crontabs/root /etc/rc.local; do cp "$f" "/tmp/$(basename "$f").1"; done
n_bk=$(ls /etc/i29pro_premigration | wc -l)
I29_ROM=$ROM sh "$INIT" >/dev/null
same=1
for f in /etc/config/uhttpd /etc/firewall.user /etc/crontabs/root /etc/rc.local; do cmp -s "$f" "/tmp/$(basename "$f").1" || same=0; done
[ "$same" = 1 ] && [ "$(ls /etc/i29pro_premigration | wc -l)" = "$n_bk" ] && ok "no change, no new backup" || ko "not idempotent"

# ---------------------------------------------------------------- T3
FAKE=/tmp/fake; mkdir -p $FAKE/net
LISTEN443='   1: 00000000:01BB 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 1 1 0000000000000000 100 0 0 10 0'
cat > $FAKE/uhttpd <<'EOF'
#!/bin/sh
# Fake /etc/init.d/uhttpd: behaviour chosen by $FAKE_MODE
echo "restart" >> /tmp/fake/restarts
case "$FAKE_MODE" in
	rsa_ok) uci -q get uhttpd.defaults.key_type | grep -q rsa && { echo C > /etc/uhttpd.crt; echo K > /etc/uhttpd.key; echo "$LISTEN443" > /tmp/fake/net/tcp; } ;;
	broken) : ;;
esac
EOF
chmod +x $FAKE/uhttpd
run_guard() { I29_PROC_NET=$FAKE/net I29_UHTTPD_INIT=$FAKE/uhttpd I29_HTTPS_WAIT_S=1 LISTEN443="$LISTEN443" FAKE_MODE="$1" sh /etc/rc.common "$GUARD" start; }
reset_uhttpd() {
	cp $ROM/etc/config/uhttpd /etc/config/uhttpd
	rm -f /etc/uhttpd.crt /etc/uhttpd.key $FAKE/restarts; : > $FAKE/net/tcp; : > $FAKE/net/tcp6
}

echo "=== T3: HTTPS served -> untouched"
reset_uhttpd; echo C > /etc/uhttpd.crt; echo K > /etc/uhttpd.key; echo "$LISTEN443" > $FAKE/net/tcp
run_guard broken
[ "$(uci -q get uhttpd.main.redirect_https)" = "1" ] && [ ! -f $FAKE/restarts ] && ok "no action" || ko "acted on a working setup"

echo "=== T3: EC cert missing, RSA fallback works"
reset_uhttpd
run_guard rsa_ok
[ "$(uci -q get uhttpd.defaults.key_type)" = "rsa" ] && [ "$(uci -q get uhttpd.main.redirect_https)" = "1" ] && ok "switched to RSA, redirect kept" || ko "RSA fallback"

echo "=== T3: no certificate at all -> redirect disabled (no lockout)"
reset_uhttpd
run_guard broken
[ "$(uci -q get uhttpd.main.redirect_https)" = "0" ] && ok "redirect disabled" || ko "lockout not prevented"

echo "=== T3: HTTPS on a non-443 port (listen_https 0.0.0.0:8443) -> untouched"
reset_uhttpd; uci -q delete uhttpd.main.listen_https; uci add_list uhttpd.main.listen_https='0.0.0.0:8443'; uci commit uhttpd
echo C > /etc/uhttpd.crt; echo K > /etc/uhttpd.key
echo '   1: 00000000:20FB 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 1 1 0000000000000000 100 0 0 10 0' > $FAKE/net/tcp
run_guard broken
[ "$(uci -q get uhttpd.main.redirect_https)" = "1" ] && [ -s /etc/uhttpd.crt ] && [ ! -f $FAKE/restarts ] && ok "custom port honoured, nothing changed" || ko "acted on HTTPS served on :8443"

echo "=== T3: existing (uploaded/ACME) certificate not served -> kept, redirect disabled"
reset_uhttpd; echo MYCERT > /etc/uhttpd.crt; echo MYKEY > /etc/uhttpd.key
run_guard broken
[ "$(cat /etc/uhttpd.crt)" = "MYCERT" ] && [ "$(cat /etc/uhttpd.key)" = "MYKEY" ] && [ "$(uci -q get uhttpd.defaults.key_type)" = "ec" ] \
	&& [ "$(uci -q get uhttpd.main.redirect_https)" = "0" ] && ok "certificate and key kept, redirect disabled" || ko "user certificate deleted or replaced"

echo "=== T3: no listen_https -> redirect disabled"
reset_uhttpd; uci -q delete uhttpd.main.listen_https; uci commit uhttpd
run_guard broken
[ "$(uci -q get uhttpd.main.redirect_https)" = "0" ] && ok "redirect disabled" || ko "redirect without HTTPS listener"

[ "$fail" = 0 ] && echo "First-boot integration test PASSED" || { echo "First-boot integration test FAILED"; exit 1; }
