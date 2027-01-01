#!/bin/sh
# Integration tests that drive the REAL rpcd plugin (luci-app-i29-pro/usr/libexec/rpcd/i29pro)
# each in a fresh throwaway container: they write /etc and /tmp as root.
# Off-device stubs for nixio / luci.jsonc live in tests/integration/stubs/.
#
# Usage (from the repository root): sh tests/integration/run_in_docker.sh [--with-guard]
#   --with-guard  also run the Config Guard test (privileged container, ~75 s: waits for
#                 the 60 s rollback watchers)
set -e
ROOT=${I29_REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}	# override for Docker Desktop/Windows
PLUGIN=/src/luci-app-i29-pro/usr/libexec/rpcd/i29pro
# The Ubuntu mirrors are down now and then (CI, 2026-12-16): try again before failing.
LUA_DEPS='n=0; until apt-get update -qq >/dev/null && apt-get install -y -qq --no-install-recommends lua5.1 lua-cjson >/dev/null 2>&1; do n=$((n + 1)); [ $n -lt 6 ] || { echo "apt-get failed" >&2; exit 100; }; sleep $((n * 15)); done'
# The same for the packages of OpenWrt (G11: an answer cut on the way, and three tests failed without a line of their own)
BASH_ADD='n=0; until { apk update && apk add bash; } >/tmp/apk-bash.log 2>&1; do n=$((n + 1)); [ $n -lt 6 ] || { cat /tmp/apk-bash.log; echo "apk add bash failed" >&2; exit 100; }; sleep $((n * 10)); done'
LUA_PATH_IT='export LUA_PATH="/src/tests/integration/stubs/?.lua;/usr/share/lua/5.1/?.lua;;"'

run_ubuntu() { # $1 = label, $2 = command, $3 = extra docker args
	echo "=== $1"
	# shellcheck disable=SC2086
	docker run --rm $3 -v "$ROOT:/src:ro" ubuntu:24.04 sh -c "$LUA_DEPS && $LUA_PATH_IT && $2"
}

run_ubuntu "rpcd: server-side 2FA (gate, lockout, replay, rotation, audit)" "lua5.1 /src/tests/integration/rpcd_totp_it.lua"
run_ubuntu "rpcd: restoreBackup (injection, decompression bomb, legit restore)" "bash /src/tests/integration/rpcd_restore_it.sh $PLUGIN"
run_ubuntu "rpcd: ACME webhook URL redaction round-trip" "bash /src/tests/integration/rpcd_acme_webhook_it.sh"
run_ubuntu "rpcd: fleet polling (pinned key, token off the command line, old peers and old helper)" "bash /src/tests/integration/rpcd_fleet_it.sh"
echo "=== rpcd: port to Linux 6.12 (fake OpenWrt 25.12, nftables syntax)"
docker run --rm --cap-add NET_ADMIN -v "$ROOT:/src:ro" ubuntu:24.04 sh -c "$(echo "$LUA_DEPS" | sed 's/lua-cjson/lua-cjson nftables/') && bash /src/tests/integration/rpcd_port612_it.sh"
echo "=== Linux 6.12 image files: Wi-Fi section names, thermal guard (OpenWrt 24.10 uci and ash)"
docker run --rm -v "$ROOT:/src:ro" openwrt/rootfs:x86-64-24.10.4 sh /src/tests/integration/image612_files_it.sh
echo "=== Linux 6.12 image: the /pro/ stack on a real OpenWrt 25.12 (uhttpd, rpcd, Lua; needs network for apk)"
docker run --rm --cap-add SYS_ADMIN --security-opt apparmor=unconfined -v "$ROOT:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh /src/tests/integration/pro612_stack_it.sh
echo "=== Linux 6.12 image: /pro/ over HTTPS, and a certificate that cannot be used (OpenWrt 25.12 started by its own init)"
C=$(docker run -d --network none -v "$ROOT:/src:ro" openwrt/rootfs:x86-64-25.12.0 /sbin/init)
rc=0; docker exec "$C" sh /src/tests/integration/https612_it.sh || rc=$?
docker rm -f "$C" >/dev/null
[ "$rc" = 0 ] || exit 1
echo "=== Linux 6.12 image: SNMP read from another machine, and by nobody else (OpenWrt 25.12 started by its own init, needs network for apk)"
C=$(docker run -d --privileged -v "$ROOT:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh -c ". /src/tests/integration/snmp612_it.sh; prepare; exec /sbin/init")
rc=0; docker exec "$C" sh /src/tests/integration/snmp612_it.sh run || rc=$?
docker rm -f "$C" >/dev/null
[ "$rc" = 0 ] || exit 1
echo "=== i29acme against real TLS servers and Pebble, with the mbedTLS 3.6 of Alpine (needs network for apk and two archives)"
docker run --rm -v "$ROOT:/src:ro" alpine:3.22 sh /src/tests/integration/i29acme_tls_it.sh
echo "=== Linux 6.12 image: two i29s, one reads the state of the other by its pairing code (two OpenWrt 25.12, needs network for apk)"
bash "$ROOT/tests/integration/fleet612_it.sh" host
echo "=== Linux 6.12 image: i29prod on a real OpenWrt 25.12, next to the plugin (needs network for apk and two archives)"
docker run --rm --cap-add NET_ADMIN -v "$ROOT:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh /src/tests/integration/i29prod612_it.sh
echo "=== Linux 6.12 image: webhook alerts with OpenWrt 25.12's own uclient-fetch, server away, back, silent, refusing"
docker run --rm -v "$ROOT:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh /src/tests/integration/webhook612_it.sh
echo "=== Linux 6.12 image: settings of /pro/ judged by OpenWrt 25.12's own programs (wifi-scripts, hostapd, netifd)"
docker run --rm --privileged -v "$ROOT:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh -c "$BASH_ADD; bash /src/tests/integration/settings612_it.sh"
echo "=== 6.12: router mode between a box and a computer (netifd, dnsmasq, odhcpd, fw4), there and back"
docker run --rm --privileged -v "$ROOT:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh -c "$BASH_ADD; bash /src/tests/integration/router612_it.sh"
echo "=== Linux 6.12 image: one change of the settings at a time, and a setting that cannot be written (needs network for apk)"
docker run --rm --privileged -v "$ROOT:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh -c "$BASH_ADD; bash /src/tests/integration/onechange612_it.sh"
echo "=== Linux 6.12 image: the methods of /pro/ that no other test runs (needs network for apk)"
docker run --rm --privileged -v "$ROOT:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh -c "$BASH_ADD; bash /src/tests/integration/rest612_it.sh"
echo "=== Linux 6.12 image: guests of one band do not reach those of the other (netifd, real frames through a bridge)"
docker run --rm --privileged -v "$ROOT:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh /src/tests/integration/guests612_it.sh
echo "=== Linux 6.12 image: an image that would leave the i29 without Wi-Fi is refused (sysupgrade, /pro/)"
docker run --rm -v "$ROOT:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh /src/tests/integration/upgrade612_it.sh
echo "=== Linux 6.12 image: the Wi-Fi schedule, power cuts, changes made by hand (needs network for apk)"
docker run --rm -v "$ROOT:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh /src/tests/integration/schedule612_it.sh
echo "=== NAS backup with a real dropbear, OpenSSH and openssl, then the restore (needs network for apk)"
docker run --rm --tmpfs /small:size=48k -v "$ROOT:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh /src/tests/integration/nas_backup_it.sh
if [ "$1" = "--with-guard" ]; then
	run_ubuntu "rpcd: Config Guard (verified snapshot, stale watcher, full overlay)" "bash /src/tests/integration/rpcd_guard_it.sh" "--privileged"
fi

echo "All integration tests PASSED"
