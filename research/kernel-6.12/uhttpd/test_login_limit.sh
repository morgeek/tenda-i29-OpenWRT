#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# test_login_limit.py on the web server, rpcd and ubusd of the image, compiled for this computer. Two to three minutes.
#   test_login_limit.sh PORT [WAIT FORGET]	PORT: the port, built. WAIT FORGET: seconds, instead of the 60 and 900 of the patch
# Needs gcc, cmake, python3, perl and iproute2, and a network of its own, since it opens port 80: root in "docker run
# --network none --cap-add NET_ADMIN --sysctl net.ipv6.conf.all.disable_ipv6=0".
set -eu
here=$(cd "$(dirname "$0")" && pwd)
b=$(ls -d "$1"/build_dir/target-*_musl); shift
! ip -o addr | grep -qv ' lo ' || { echo "test_login_limit.sh: this network is in use" >&2; exit 1; }
w=$(mktemp -d) pids=
r=$w/root
trap 'kill $pids 2> /dev/null || true; rm -rf "$w"' EXIT

copy() { # copy <name>: its sources, without what was compiled for the i29
	cp -R "$(ls -d "$b/$1"-[0-9]* | tail -n 1)" "$w/$1"
	rm -rf "$w/$1/CMakeCache.txt" "$w/$1/CMakeFiles" "$w/$1"/ipkg-* "$w/$1"/apk-*
	find "$w/$1" -type f \( -name '*.o' -o -name '*.so*' -o -name '*.a' \) -exec rm -f {} +
}
make_it() { # make_it <name> [cmake options]
	n=$1; shift
	{ cmake -S "$w/$n" -B "$w/$n/pc" -DCMAKE_INSTALL_PREFIX="$r" -DCMAKE_PREFIX_PATH="$r" -DCMAKE_INSTALL_LIBDIR=lib \
		-DCMAKE_C_FLAGS="-w -I$r/include" "$@" && cmake --build "$w/$n/pc" -j "$(nproc)" && cmake --install "$w/$n/pc"; } > "$w/log" 2>&1 ||
		{ cat "$w/log"; echo "test_login_limit.sh: $n does not compile here" >&2; exit 1; }
}
for i in json-c libubox ubus uci rpcd uhttpd; do copy $i; done
sed -i "s|^#define UCI_CONFDIR .*|#define UCI_CONFDIR \"$r/etc/config\"|" "$w/uci/uci.h"
if [ $# = 2 ]; then
	sed -i -e "s|^\(#define UH_UBUS_LOGIN_WAIT\t\)[0-9]*|\1$1|" -e "s|^\(#define UH_UBUS_LOGIN_FORGET\t\)[0-9]*|\1$2|" "$w/uhttpd/ubus.c"
fi
make_it json-c -DBUILD_TESTING=OFF -DBUILD_APPS=OFF
for i in libubox ubus uci; do make_it $i -DBUILD_LUA=OFF -DBUILD_EXAMPLES=OFF; done
make_it rpcd -DFILE_SUPPORT=OFF -DIWINFO_SUPPORT=OFF -DRPCSYS_SUPPORT=OFF -DUCODE_SUPPORT=OFF
make_it uhttpd -DLUA_SUPPORT=OFF -DUCODE_SUPPORT=OFF -DTLS_SUPPORT=OFF

# The settings of OpenWrt, but the password is written here and not in /etc/shadow
mkdir -p "$r/etc/config" "$r/share/rpcd/acl.d" "$w/www"
cat > "$r/etc/config/rpcd" <<C
config login
	option username 'root'
	option password '$(perl -e 'print crypt("Right-Pass-1", q($5$i29$))')'
	list read '*'
	list write '*'
C
cat > "$r/share/rpcd/acl.d/test.json" <<'C'
{ "unauthenticated": { "read": { "ubus": { "session": [ "access", "login" ] } } },
  "superuser": { "read": { "ubus": { "*": [ "*" ] } }, "write": { "ubus": { "*": [ "*" ] } } } }
C
ip link set lo up
for i in $(seq 1 30); do ip -6 addr add "fd29::$i/128" dev lo; done
LD_LIBRARY_PATH=$r/lib; export LD_LIBRARY_PATH
"$r/sbin/ubusd" -s "$w/ubus.sock" & pids=$!
sleep 1; "$r/sbin/rpcd" -s "$w/ubus.sock" & pids="$pids $!"
sleep 1; "$r/bin/uhttpd" -f -h "$w/www" -p 0.0.0.0:80 -p '[::]:80' -u /ubus -U "$w/ubus.sock" -n 3 -N 400 & pids="$pids $!"
sleep 1
python3 -B "$here/test_login_limit.py" "$@"
