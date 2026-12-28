#!/bin/sh
# /pro/ over HTTPS on the Linux 6.12 image: files/etc/uci-defaults/93-i29-https (the redirect) and files/etc/init.d/i29-https
# (a certificate that cannot be used must not close the page), with the real uhttpd, px5g, uclient-fetch and procd.
# Needs OpenWrt started by its own init, without network, and about 90 s:
#   C=$(docker run -d --network none -v "$PWD:/src:ro" openwrt/rootfs:x86-64-25.12.0 /sbin/init)
#   docker exec "$C" sh /src/tests/integration/https612_it.sh; docker rm -f "$C"
F=${I29_REPO_ROOT:-/src}/research/kernel-6.12/files/etc
CRT=/etc/uhttpd.crt
KEY=/etc/uhttpd.key
fail=0
ok() { echo "  ok   $*"; }
ko() { echo "  FAIL $*"; fail=1; }
is() { [ "$1" = "$2" ] && ok "$3" || ko "$3: '$1' and not '$2'"; }
raw() { printf "$1 HTTP/1.0\r\nHost: i29.lan\r\n$2" | nc 127.0.0.1 80 2>/dev/null; } # what HTTP answers, no redirect followed
https() { uclient-fetch -q -T 5 --no-check-certificate -O /dev/null https://127.0.0.1/ 2>/dev/null; }
up() { local i=0; while [ $i -lt 20 ]; do $1 && return 0; i=$((i + 1)); sleep 1; done; return 1; }
listening() { netstat -ltn | grep -q "0.0.0.0:$1 "; }
restart() { /etc/init.d/uhttpd restart >/dev/null 2>&1; sleep 2; }
redirect() { uci -q get uhttpd.main.redirect_https; }
board() { mkdir -p /tmp/sysinfo; echo "$1" > /tmp/sysinfo/board_name; }
default() { sh "$F/uci-defaults/93-i29-https"; }
check() { ( . "$F/init.d/i29-https"; TRIES=2; PAUSE=1; check ) >/dev/null 2>&1; }

up https || { ko "OpenWrt's web server does not answer over HTTPS"; exit 1; }

echo "=== HTTP is sent to HTTPS: once, on the installed system only"
board tenda,i29; default
is "$(redirect)" 0 "RAM test image: unchanged"
board tenda,i29-guard; default
is "$(redirect)" 1 "installed system: redirect on"
restart
raw "GET /pro/" "\r\n" > /tmp/r
grep -q "^HTTP/1.0 307" /tmp/r && grep -qi "^Location: https://i29.lan/pro/" /tmp/r && ok "a page asked over HTTP is sent to HTTPS" || ko "redirect: $(head -n 3 /tmp/r)"
B='{"jsonrpc":"2.0","id":1,"method":"list","params":["*"]}'
raw "POST /ubus" "Content-Type: application/json\r\nContent-Length: ${#B}\r\n\r\n$B" > /tmp/r
grep -q "^HTTP/1.0 307" /tmp/r && ! grep -q '"result"' /tmp/r && ok "so is a call to /ubus, without an answer" || ko "/ubus over HTTP: $(head -n 3 /tmp/r)"
uci set uhttpd.main.redirect_https=0; uci commit uhttpd; default
is "$(redirect)" 0 "switched off in /pro/, it stays off after an upgrade"
uci set uhttpd.main.redirect_https=1; uci commit uhttpd

echo "=== the check of each start"
A=$(sha256sum $CRT $KEY)
restart; check
is "$(sha256sum $CRT $KEY)" "$A" "a certificate that works stays"
mv /www/index.html /tmp/; check; mv /tmp/index.html /www/
is "$(sha256sum $CRT $KEY)" "$A" "so it does when the page itself is missing"

# shellcheck disable=SC2046
kill -STOP $(pidof uhttpd); check
is "$(sha256sum $CRT $KEY)" "$A" "so it does when the web server does not answer in time"
ls $CRT.bad $KEY.bad >/dev/null 2>&1 && ko "good files were set aside" || ok "nothing was set aside"
up https && ok "and the web server was started again" || ko "HTTPS does not come back after a late web server"

echo "not a certificate" > $CRT; restart
uhttpd -h /www -p 127.0.0.1:8443; check
is "$(cat $CRT)" "not a certificate" "no trial possible, so no proof: the files stay"
kill $(pgrep -f 'uhttpd -h /www -p 127.0.0.1:8443'); sleep 1

listening 80 || listening 443 && ko "uhttpd starts with a damaged certificate: this test is out of date" || ok "damaged certificate: neither HTTP nor HTTPS"
check
up https && ok "after the check HTTPS answers, with a new certificate" || ko "HTTPS does not come back"
is "$(cat $CRT.bad)" "not a certificate" "the damaged file is kept beside"
is "$(ls -l $KEY | cut -c1-10)" "-rw-------" "the new key can be read by root only"

rm -f $CRT.bad $KEY.bad; cp $KEY /tmp/other.key
rm -f $CRT $KEY; restart; up https || ko "new pair"
cp /tmp/other.key $KEY; A=$(sha256sum < $KEY); restart
listening 443 && ! https && raw "GET /pro/" "\r\n" | grep -q "^HTTP/1.0 307" && ok "key of another certificate: HTTP leads to an HTTPS that fails" || ko "key of another certificate: not the expected failure"
check
up https && ok "after the check HTTPS answers" || ko "HTTPS does not come back"
is "$(sha256sum < $KEY.bad)" "$A" "the key is kept beside"

rm -f $CRT.bad $KEY.bad; uci set uhttpd.main.listen_https=192.0.2.1:443; uci commit uhttpd
echo "not a certificate" > $CRT; check
is "$(cat $CRT)" "not a certificate" "HTTPS on a chosen address only: not touched"
uci -q delete uhttpd.main.listen_https; uci add_list uhttpd.main.listen_https=0.0.0.0:443; uci commit uhttpd

mv /usr/sbin/px5g /tmp/; rm -f $CRT $KEY; restart; check
raw "GET /" "\r\n" | grep -q "^HTTP/1.0 200" && ok "no certificate and no way to make one: the page over HTTP, no redirect" || ko "no certificate: $(raw "GET /" "\r\n" | head -n 3)"
mv /tmp/px5g /usr/sbin/; restart
up https && ok "back to HTTPS as soon as one can be made" || ko "HTTPS does not come back"

[ "$fail" = 0 ] && echo "/pro/ over HTTPS PASSED" || { echo "/pro/ over HTTPS FAILED"; exit 1; }
