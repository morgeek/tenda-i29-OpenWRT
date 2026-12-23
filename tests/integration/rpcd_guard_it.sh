#!/bin/bash
# Config Guard integration test (fresh privileged throwaway container).
P=/src/luci-app-i29-pro/usr/libexec/rpcd/i29pro
export LUA_PATH="/src/tests/integration/stubs/?.lua;/usr/share/lua/5.1/?.lua;;"
call() { echo "$2" | lua5.1 $P call "$1"; }
fail=0
mkdir -p /etc/config /etc/rc.d
printf "config interface 'lan'\n\toption ipaddr '192.168.1.7'\n" > /etc/config/network
echo "config wifi-device 'radio0'" > /etc/config/wireless

# 1. Normal arm: verified snapshot moved into place, token written
out=$(call configGuard '{"action":"arm"}'); echo "arm -> $out"
[ -f /etc/i29_rollback/armed ] || { echo "FAIL: not armed"; fail=1; }
[ -e /etc/i29_rollback.new ] && { echo "FAIL: .new left behind"; fail=1; }
cmp -s /etc/config/network /etc/i29_rollback/cfg/network || { echo "FAIL: snapshot differs"; fail=1; }
grep -qE '^[0-9]+ [0-9]+-[0-9a-f]+$' /tmp/i29_rollback.exp || { echo "FAIL: exp format: $(cat /tmp/i29_rollback.exp)"; fail=1; }
st=$(call configGuard '{"action":"status"}'); echo "status -> $st"
echo "$st" | grep -q '"armed":true' || { echo "FAIL: status not armed"; fail=1; }
call configGuard '{"action":"confirm"}' >/dev/null

# 2. Stale watcher race: watcher A survives (pid file lost), B re-arms. A must NOT roll back.
call configGuard '{"action":"arm"}' >/dev/null
: > /tmp/i29_rollback.pid            # simulate the async pid-file race: A cannot be killed
sleep 5
call configGuard '{"action":"arm"}' >/dev/null   # B
printf "config interface 'lan'\n\toption ipaddr '10.9.9.9'\n" > /etc/config/network   # unconfirmed change
sleep 58                                         # A fires (t=60), B not yet (t=65)
grep -q 10.9.9.9 /etc/config/network || { echo "FAIL: stale watcher A rolled back early"; fail=1; }
sleep 9                                          # B fires
grep -q 192.168.1.7 /etc/config/network || { echo "FAIL: watcher B did not roll back"; fail=1; }
[ -e /etc/i29_rollback ] && { echo "FAIL: snapshot not cleared after rollback"; fail=1; }

# 3. Full overlay: snapshot cannot be written -> change refused, nothing armed
head -c 65536 /dev/urandom | base64 > /etc/config/wireless     # ~88 KB
mkdir -p /etc/i29_rollback.new && mount -t tmpfs -o size=16k tmpfs /etc/i29_rollback.new
out=$(call setHttpsRedirect '{"enabled":true}'); echo "full overlay -> $out"
echo "$out" | grep -q '"ok":false' && echo "$out" | grep -q 'snapshot failed' || { echo "FAIL: change not refused"; fail=1; }
[ -f /etc/i29_rollback/armed ] && { echo "FAIL: armed with a broken snapshot"; fail=1; }
umount /etc/i29_rollback.new

[ "$fail" = 0 ] && echo "Config Guard integration test PASSED" || { echo "Config Guard integration test FAILED"; exit 1; }
