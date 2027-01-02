#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Two i29s on one network (F7): each is OpenWrt 25.12 started by its own init, with the real uhttpd, rpcd and /pro/ plugin, and the
# real i29acme. "attic" shows its pairing code, "cellar" takes it and reads its state; then a cut code, a changed token, a changed
# certificate, the other i29 off, and a listener on the cable that must not find the token. (i29acme_tls_it.sh has the servers that lie.)
# On the machine that has Docker, with network for apk:   bash tests/integration/fleet612_it.sh host
# ACME_BIN=<i29acme for x86-64 and musl>: the one of OpenWrt's SDK; without it, the source is built in Alpine.
SRC=${I29_REPO_ROOT:-/src}
fail=0
ok() { echo "  ok   $*"; }
ko() { echo "  FAIL $*"; fail=1; }
up() { local i=0; while [ $i -lt "${LONG:-15}" ]; do eval "$1" && return 0; i=$((i + 1)); sleep 1; done; return 1; }

prepare() {	# IP NAME
	local try r deps
	mkdir -p /var/lock /tmp/apk-cache
	deps=$(sed -n 's/^ *DEPENDS:=//p' "$SRC/research/kernel-6.12/pro/Makefile" | tr -d '+' | sed 's/ libub[a-z]*//g')
	for try in 1 2 3 4; do
		[ "$try" -eq 2 ] && for r in /etc/apk/repositories /etc/apk/repositories.d/*.list; do
			[ -f "$r" ] && sed -i 's|https://downloads\.openwrt\.org|https://ftp.halifax.rwth-aachen.de/openwrt|g' "$r"
		done
		apk update >/dev/null 2>&1
		# shellcheck disable=SC2086
		apk add --cache-dir /tmp/apk-cache $deps libmbedtls ca-bundle tcpdump-mini >/root/apk.log 2>&1 && break
		[ "$try" -lt 4 ] && sleep $((try * 5))
	done
	I29_COMMIT=0123456789abcdef0123456789abcdef01234567 sh "$SRC/research/kernel-6.12/pro/stage.sh" "$SRC" /tmp/stage && cp -a /tmp/stage/. /
	cp /w/i29acme /usr/sbin/i29acme; chmod 755 /usr/sbin/i29acme
	echo fleet > /etc/i29pro_trials.conf
	printf "config interface 'loopback'\n\toption device 'lo'\n\toption proto 'static'\n\toption ipaddr '127.0.0.1'\n\toption netmask '255.0.0.0'\n\nconfig interface 'lan'\n\toption device 'eth0'\n\toption proto 'static'\n\toption ipaddr '%s'\n\toption netmask '255.255.255.0'\n" "$1" > /etc/config/network
	printf "config system\n\toption hostname '%s'\n" "$2" > /etc/config/system
}
private() { case $(ls -l "$1") in -rw-------*) ok "$2" ;; *) ko "$2: $(ls -l "$1")" ;; esac; }
call() { ubus -t 60 call i29pro "$1" "${2:-{\}}" | tr -d '\t\n'; }
field() { sed -n "s/.*\"$1\": \"\{0,1\}\([^\",}]*\).*/\1/p"; }
polled() { call pollFleetPeers; }

case "${1:-}" in
started)
	LONG=180 up 'ubus -t 1 call network.interface.lan status 2>/dev/null | grep -q "\"up\": true" && ubus list i29pro >/dev/null 2>&1 && netstat -ltn | grep -q ":443 "' ||
		{ tail -n 5 /root/apk.log; ko "OpenWrt has not started with /pro/"; exit 1; }
	call getStatus | grep -q '"fleet": true' && ok "$(uname -n): the card of the other i29s is open, as a trial" || ko "caps.fleet"
	cp -p /etc/i29pro_trials.conf /tmp/t; : > /etc/i29pro_trials.conf; rm -f /tmp/i29_slow.json
	call getStatus | grep -q '"fleet": false' && ok "$(uname -n): closed without the line of the trial" || ko "caps.fleet stays open"
	mv /tmp/t /etc/i29pro_trials.conf; rm -f /tmp/i29_slow.json ;;
code)	# the pairing code of this i29, on the last line
	rm -f /etc/i29pro_metrics.token
	c=$(call manageFleetPeers '{"action":"code"}')
	private /etc/i29pro_metrics.token "a token is made when there is none, for root only"
	[ "$(call manageFleetPeers '{"action":"code"}' | field code)" = "$(echo "$c" | field code)" ] && ok "the same code each time" || ko "the code changes by itself"
	call getAuditLog | grep -q "$(cat /etc/i29pro_metrics.token)\|$(echo "$c" | field code)" && ko "the log of the actions has the token or the code" || ok "neither the token nor the code is in the log of the actions"
	echo "$c" | field code ;;
pair)	# CODE: in the other i29
	code=$2
	call manageFleetPeers "{\"action\":\"add_code\",\"code\":\"$(echo "$code" | cut -c1-90)\"}" | grep -q 'not a whole pairing code' && ok "a cut code is refused" || ko "cut code"
	last=$(echo "$code" | cut -c60); [ "$last" = A ] && new=B || new=A
	call manageFleetPeers "{\"action\":\"add_code\",\"code\":\"$(echo "$code" | cut -c1-59)$new$(echo "$code" | cut -c61-)\"}" | grep -q 'not a whole pairing code' && ok "a code with one wrong letter is refused" || ko "damaged code"
	r=$(call manageFleetPeers "{\"action\":\"add_code\",\"code\":\" $code \"}")
	echo "$r" | grep -q '"name": "attic"' && echo "$r" | grep -q '"has_pin": true' && ok "the whole code is taken" || ko "add_code: $r"
	echo "$r" | grep -q 'sha256//' && ko "the answer shows the fingerprint" || ok "the answer has neither the token nor the fingerprint"
	tcpdump -i eth0 -w /tmp/cap port 443 >/dev/null 2>&1 & t=$!; sleep 1
	r=$(polled); sleep 1; kill $t
	echo "$r" | grep -q '"online": true' && ok "the state of the other i29 arrives: $(echo "$r" | sed 's/.*"peers": \[//' | cut -c1-150)" || ko "poll: $r"
	tok=$(sed -n 's/.*"token":"\([^"]*\)".*/\1/p' /etc/i29pro_fleet.json)
	[ "${#tok}" -ge 8 ] && [ "$(wc -c < /tmp/cap)" -gt 1500 ] && ! grep -q "$tok\|status.json" /tmp/cap && ok "nothing readable on the cable" || ko "the token or the address of the page is on the cable"
	private /etc/i29pro_fleet.json "the other i29s are kept in a file for root only" ;;
self)	# CODE: an i29 that reads itself, the trial of someone who has only one (E121)
	call manageFleetPeers "{\"action\":\"add_code\",\"code\":\"$2\"}" >/dev/null
	polled | grep -q '"online": true' && ok "an i29 reads itself by its own code" || ko "self: $(polled)"
	call manageFleetPeers '{"action":"clear"}' | grep -q '"peers": \[\]' && ok "and the list is empty again" || ko "clear" ;;
expect)	# ERROR WHAT
	r=$(polled); echo "$r" | grep -q "\"error\": \"$2\"" && echo "$r" | grep -q '"online": false' && ok "$3: $2" || ko "$3: $r" ;;
online) polled | grep -q '"online": true' && ok "$2" || ko "$2: $(polled)" ;;
token)	# a new token, as in /pro/
	call setMetricsToken '{"token":"Another-token-of-mine-1"}' | grep -q '"ok": true' || ko "setMetricsToken" ;;
cert)	# a new certificate, as after a factory reset
	rm -f /etc/uhttpd.crt /etc/uhttpd.key; /etc/init.d/uhttpd restart; up 'netstat -ltn | grep -q ":443 "' && [ -s /etc/uhttpd.crt ] || ko "no new certificate" ;;
host)
	set -e
	root=$(cd "$(dirname "$0")/../.." && pwd); net=i29fleet$$; w=$(mktemp -d)
	command -v cygpath >/dev/null && { export MSYS_NO_PATHCONV=1; root=$(cygpath -m "$root"); w=$(cygpath -m "$w"); }
	a='' b=''
	trap 'docker rm -f $a $b >/dev/null 2>&1; docker network rm $net >/dev/null 2>&1; rm -r "$w"' EXIT
	if [ -n "${ACME_BIN:-}" ]; then cp "$ACME_BIN" "$w/i29acme"; else
		docker run --rm -v "$root:/src:ro" -v "$w:/w" alpine:3.22 sh -c 'n=0; until apk add -q gcc musl-dev mbedtls-dev mbedtls-static; do n=$((n + 1)); [ $n -lt 4 ] || exit 1; sleep 5; done
			gcc -std=gnu99 -O2 -static -o /w/i29acme /src/src/acme/i29acme.c -lmbedtls -lmbedx509 -lmbedcrypto'
	fi
	docker network create --subnet 192.168.77.0/24 "$net" >/dev/null
	start() { docker run -d --privileged --network "$net" --ip "$1" -v "$root:/src:ro" -v "$w:/w:ro" openwrt/rootfs:x86-64-25.12.0 sh -c ". /src/tests/integration/fleet612_it.sh; prepare $1 $2; exec /sbin/init"; }
	a=$(start 192.168.77.11 attic); b=$(start 192.168.77.12 cellar)
	t=/src/tests/integration/fleet612_it.sh
	on() { c=$1; shift; docker exec "$c" sh $t "$@" || fail=1; }
	set +e
	echo "=== two i29s"; on "$a" started; on "$b" started
	echo "=== the pairing code"; out=$(docker exec "$a" sh $t code) || fail=1; echo "$out" | sed '$d'
	code=$(echo "$out" | tail -n 1); case $code in i29-1-*) ;; *) ko "no code: $code"; exit 1 ;; esac
	on "$a" self "$code"; on "$b" pair "$code"
	echo "=== what changes on the other i29"
	on "$a" token; on "$b" expect token_refused "a new token on the other i29 closes the old code"
	on "$a" cert
	on "$b" expect fingerprint_mismatch "another certificate there"
	code=$(docker exec "$a" sh $t code | tail -n 1)
	docker exec "$b" ubus -t 60 call i29pro manageFleetPeers "{\"action\":\"add_code\",\"code\":\"$code\"}" | grep -c '"id"' | grep -qx 1 && ok "the new code takes the place of the old one" || ko "twice in the list"
	on "$b" online "and the state is back"
	docker stop -t 1 "$a" >/dev/null; on "$b" expect connection_failed "the other i29 is off" ;;
*) return 0 ;;	# read by the container, for prepare
esac
[ "$fail" = 0 ] || { [ "$1" != host ] || echo "SOME CHECKS FAILED"; exit 1; }
[ "$1" != host ] || echo "All checks passed"
