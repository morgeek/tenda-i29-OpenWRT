#!/bin/sh
# Runs ONLY inside a throwaway openwrt/rootfs:x86-64-19.07.10 container with the repository
# mounted at /src and network access (opkg). Entry point: tests/integration/run_in_docker.sh
#
# End-to-end check of the server-side 2FA gate through the REAL OpenWrt 19.07 web stack:
# uhttpd + uhttpd-mod-ubus inject `ubus_rpc_session` into every /ubus call, rpcd forwards it
# to the exec plugin on stdin, and the i29pro plugin refuses admin methods for sessions that
# did not pass 2FA. Also exercises tools/verify_on_device.sh's 2FA probe.
set -e
fail=0
ok() { echo "  ok: $*"; }
ko() { echo "  FAIL: $*"; fail=1; }

echo "=== installing uhttpd, uhttpd-mod-ubus, rpcd, Lua deps"
mkdir -p /var/lock /var/run/ubus
opkg update >/dev/null 2>&1
opkg install uhttpd uhttpd-mod-ubus rpcd lua luci-lib-jsonc luci-lib-nixio curl >/dev/null 2>&1

mkdir -p /usr/libexec/rpcd
cp /src/luci-app-i29-pro/usr/libexec/rpcd/i29pro /usr/libexec/rpcd/i29pro && chmod 0755 /usr/libexec/rpcd/i29pro
mkdir -p /usr/share/rpcd/acl.d
cp /src/luci-app-i29-pro/usr/share/rpcd/acl.d/luci-app-i29-pro.json /usr/share/rpcd/acl.d/

ubusd -s /var/run/ubus/ubus.sock &
sleep 1
ln -sf /var/run/ubus/ubus.sock /var/run/ubus.sock
rpcd -s /var/run/ubus/ubus.sock &
mkdir -p /www
uhttpd -f -p 127.0.0.1:80 -h /www -u /ubus -U /var/run/ubus/ubus.sock &
sleep 2
ubus -s /var/run/ubus/ubus.sock list i29pro >/dev/null && ok "i29pro plugin registered by rpcd" || ko "plugin not registered"

# 2FA on (RFC 6238 test secret)
echo "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ" > /etc/i29pro_totp.secret
chmod 600 /etc/i29pro_totp.secret

echo "=== verify_on_device.sh 2FA probe (unverified session through uhttpd)"
OUT=$(sh /src/tools/verify_on_device.sh 2>&1 || true)
echo "$OUT" | grep -E "TOTP_REQUIRED|2FA" | sed 's/^/    /'
echo "$OUT" | grep -q '\[OK\].*refused admin calls (TOTP_REQUIRED)' \
	&& ok "probe: password-only session refused through uhttpd (ubus_rpc_session injected)" \
	|| ko "probe did not observe TOTP_REQUIRED"
echo "$OUT" | grep -q '\[OK\].*client-supplied ubus_rpc_session is rejected' \
	&& ok "probe: forged ubus_rpc_session rejected by uhttpd" \
	|| ko "probe did not prove a forged ubus_rpc_session is rejected"

echo "=== forged ubus_rpc_session (empty / another verified sid) never reaches the plugin"
SIDA=$(ubus -s /var/run/ubus/ubus.sock call session create '{"timeout":60}' | sed -n 's/.*"ubus_rpc_session": *"\([0-9a-f]*\)".*/\1/p')
ubus -s /var/run/ubus/ubus.sock call session grant "{\"ubus_rpc_session\":\"$SIDA\",\"scope\":\"ubus\",\"objects\":[[\"i29pro\",\"*\"]]}" >/dev/null
VICTIM=0123456789abcdef0123456789abcdef
mkdir -p /tmp/i29_totp_ok && date +%s > "/tmp/i29_totp_ok/$VICTIM"
for forged in "" "$VICTIM"; do
	RF=$(curl -s -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"call\",\"params\":[\"$SIDA\",\"i29pro\",\"setLed\",{\"mode\":\"i29-verify-noop\",\"ubus_rpc_session\":\"$forged\"}]}" http://127.0.0.1/ubus)
	echo "    forged='$forged': $RF"
	echo "$RF" | grep -q 'Invalid mode' && ko "forged ubus_rpc_session='$forged' bypassed the gate" || ok "forged ubus_rpc_session='$forged' refused"
done
rm -f "/tmp/i29_totp_ok/$VICTIM"

echo "=== a 2FA-verified session passes the gate"
SID=$(ubus -s /var/run/ubus/ubus.sock call session create '{"timeout":60}' | sed -n 's/.*"ubus_rpc_session": *"\([0-9a-f]*\)".*/\1/p')
ubus -s /var/run/ubus/ubus.sock call session grant "{\"ubus_rpc_session\":\"$SID\",\"scope\":\"ubus\",\"objects\":[[\"i29pro\",\"*\"]]}" >/dev/null
mkdir -p /tmp/i29_totp_ok && date +%s > "/tmp/i29_totp_ok/$SID"
R=$(curl -s -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"call\",\"params\":[\"$SID\",\"i29pro\",\"setLed\",{\"mode\":\"i29-verify-noop\"}]}" http://127.0.0.1/ubus)
echo "    response: $R"
echo "$R" | grep -q 'Invalid mode' && ! echo "$R" | grep -q TOTP_REQUIRED \
	&& ok "verified session reaches the method (gate keyed on the injected session id)" \
	|| ko "verified session was not let through"

echo "=== read-only telemetry stays reachable for an unverified session"
SID2=$(ubus -s /var/run/ubus/ubus.sock call session create '{"timeout":60}' | sed -n 's/.*"ubus_rpc_session": *"\([0-9a-f]*\)".*/\1/p')
ubus -s /var/run/ubus/ubus.sock call session grant "{\"ubus_rpc_session\":\"$SID2\",\"scope\":\"ubus\",\"objects\":[[\"i29pro\",\"*\"]]}" >/dev/null
R2=$(curl -s -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"call\",\"params\":[\"$SID2\",\"i29pro\",\"getTotpStatus\",{}]}" http://127.0.0.1/ubus)
echo "$R2" | grep -q '"enabled":true' && ok "getTotpStatus reachable without 2FA (login flow works)" || ko "getTotpStatus blocked: $R2"

[ "$fail" = 0 ] && echo "uhttpd 2FA gate integration test PASSED" || { echo "uhttpd 2FA gate integration test FAILED"; exit 1; }
