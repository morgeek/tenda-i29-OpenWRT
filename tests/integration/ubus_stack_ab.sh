#!/bin/sh
# Web stack smoke test on the REAL stock i29 userland (stock ubusd 2019-12-27, musl 1.1.24,
# /rom libraries), under qemu-mips user emulation. Run it once with the packages/ set and once
# with the swapped set (tools/ubus_stack.py swap) to compare both stacks (A/B).
#
# Needs: the factory rootfs extracted (SquashFS at 0x200040 of the factory .bin, kept outside Git),
# a privileged Linux container (mounts /proc and /dev into the chroot: musl's realpath() reads
# /proc/self/fd) with qemu-mips-static, curl and openssl. No binfmt_misc registration is needed:
# every MIPS program is started through qemu explicitly.
#
# Usage: sh tests/integration/ubus_stack_ab.sh STOCK_ROOTFS_DIR file.ipk [file.ipk ...]
#   e.g. sh ubus_stack_ab.sh /stock/root packages/*.ipk packages/luci/*.ipk
# Result (2026-12-15): 13 ok / 2 KO for both the 2020 stack and the OpenWrt 25.12 stack. The two
# KO are environment limits of qemu-user (no wireless device, partial netlink), identical in A and B.
set -u
[ $# -ge 2 ] || { echo "usage: $0 STOCK_ROOTFS_DIR file.ipk..." >&2; exit 2; }
ROOTFS=$1; shift
QEMU=$(command -v qemu-mips-static || command -v qemu-mips) || { echo "qemu-mips not found" >&2; exit 2; }
C=$(mktemp -d /tmp/i29ab.XXXXXX)
L=$(mktemp -d /tmp/i29ab-log.XXXXXX)
UBUSD_PID="" RPCD_PID="" UHTTPD_PID=""

# $C/dev is the host's /dev (bind mount): never delete the tree while anything is mounted in it.
cleanup() {
	trap - EXIT INT TERM
	for pid in "$UHTTPD_PID" "$RPCD_PID" "$UBUSD_PID"; do
		[ -n "$pid" ] && kill "$pid" 2>/dev/null && wait "$pid" 2>/dev/null
	done
	for m in proc dev; do
		if grep -q " $C/$m " /proc/mounts; then umount "$C/$m" 2>/dev/null || umount -l "$C/$m"; fi
	done
	rm -rf "$L"
	if grep -q " $C/" /proc/mounts; then
		echo "still mounted, not deleted: $C" >&2
	else
		rm -rf --one-file-system "$C"
	fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM

cp -a "$ROOTFS"/. "$C"/
for ipk in "$@"; do
	x=$(mktemp -d)
	(cd "$x" && tar -xzf "$ipk" && tar -xzf data.tar.gz -C "$C") 2>/dev/null
	rm -rf "$x"
done
cp "$QEMU" "$C/qemu"
mount -t proc proc "$C/proc"
mount --bind /dev "$C/dev"

Q() { chroot "$C" /qemu "$@"; }
U() { Q /bin/ubus -s /var/run/ubus/ubus.sock "$@"; }
mkdir -p "$C/var/run/ubus" "$C/tmp" "$C/var/lock"
ln -sf /var/run/ubus/ubus.sock "$C/var/run/ubus.sock"   # what /etc/rc.local does on the i29
chroot "$C" /qemu /sbin/ubusd -s /var/run/ubus/ubus.sock >"$L/ubusd.log" 2>&1 </dev/null &
UBUSD_PID=$!
sleep 2
chroot "$C" /qemu /sbin/rpcd -s /var/run/ubus/ubus.sock -t 30 >"$L/rpcd.log" 2>&1 </dev/null &
RPCD_PID=$!
sleep 3
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 2 \
	-subj '/CN=i29 T23 Test Root' \
	-addext 'basicConstraints=critical,CA:TRUE' \
	-addext 'keyUsage=critical,keyCertSign,cRLSign' \
	-keyout "$L/test-ca.key" -out "$L/test-ca.crt" >/dev/null 2>&1
openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
	-subj '/CN=localhost' -keyout "$L/server.key" -out "$L/server.csr" >/dev/null 2>&1
cat >"$L/server.ext" <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=serverAuth
subjectAltName=IP:127.0.0.1
EOF
openssl x509 -req -in "$L/server.csr" -CA "$L/test-ca.crt" -CAkey "$L/test-ca.key" \
	-CAcreateserial -days 2 -extfile "$L/server.ext" -out "$L/server.crt" >/dev/null 2>&1
cp "$L/server.key" "$C/etc/uhttpd.key"
cp "$L/server.crt" "$C/etc/uhttpd.crt"
chmod 600 "$C/etc/uhttpd.key"
CA_BUNDLE="$C/etc/ssl/certs/ca-certificates.crt"
[ -s "$CA_BUNDLE" ] || { echo "missing shipped CA bundle: $CA_BUNDLE" >&2; exit 2; }
chroot "$C" /qemu /usr/sbin/uhttpd -f -h /www -r i29 -x /cgi-bin -u /ubus -U /var/run/ubus/ubus.sock \
	-p 127.0.0.1:8080 -s 127.0.0.1:8443 -C /etc/uhttpd.crt -K /etc/uhttpd.key >"$L/uhttpd.log" 2>&1 </dev/null &
UHTTPD_PID=$!
sleep 3

ok=0; ko=0; required_ko=0
t() {
	required=${3:-0}
	if eval "$2" >"$L/t.out" 2>&1; then echo "  ok: $1"; ok=$((ok + 1))
	else
		echo "  KO: $1"; sed 's/^/      /' "$L/t.out" | head -8; ko=$((ko + 1))
		[ "$required" = 1 ] && required_ko=$((required_ko + 1))
	fi
}
t "ubus CLI (stock) lists the rpcd objects through the stock ubusd" \
	"U list | grep -qx session && U list | grep -qx luci-rpc && U list | grep -qx file && U list | grep -qx iwinfo && U list | grep -qx uci"
t "session create / grant / access" \
	"S=\$(U call session create '{\"timeout\":60}' | sed -n 's/.*ubus_rpc_session\": \"\\([0-9a-f]*\\)\".*/\\1/p'); [ -n \"\$S\" ] && U call session grant \"{\\\"ubus_rpc_session\\\":\\\"\$S\\\",\\\"scope\\\":\\\"ubus\\\",\\\"objects\\\":[[\\\"file\\\",\\\"*\\\"]]}\" && U call session access \"{\\\"ubus_rpc_session\\\":\\\"\$S\\\",\\\"scope\\\":\\\"ubus\\\",\\\"object\\\":\\\"file\\\",\\\"function\\\":\\\"list\\\"}\" | grep -q '\"access\": true'"
t "rpcd uci configs" "U call uci configs | grep -q '\"configs\"'"
t "rpcd-mod-file list /etc" "U call file list '{\"path\":\"/etc\"}' | grep -q '\"name\": \"config\"'"
t "rpcd-mod-iwinfo devices (needs a wireless device)" "U call iwinfo devices | grep -q devices"
t "rpcd-mod-luci: luci-rpc getNetworkDevices / getHostHints (needs full netlink)" \
	"U call luci-rpc getNetworkDevices | grep -q '\"lo\"' && U call luci-rpc getHostHints | grep -q '{'"
t "uhttpd serves HTTP" "curl -sf http://127.0.0.1:8080/luci-static/bootstrap/cascade.css -o /dev/null"
t "uhttpd TLS 1.3 (libustream-ssl)" \
	"curl -skf --tlsv1.3 https://127.0.0.1:8443/luci-static/bootstrap/cascade.css -o /dev/null && curl -skv --tlsv1.3 https://127.0.0.1:8443/ -o /dev/null 2>&1 | grep -q 'TLSv1.3'"
t "uhttpd refuses TLS 1.1" "! curl -skf --tls-max 1.1 https://127.0.0.1:8443/ -o /dev/null"
t "/ubus JSON-RPC: anonymous session.access" \
	"curl -sf -d '{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"call\",\"params\":[\"00000000000000000000000000000000\",\"session\",\"access\",{}]}' http://127.0.0.1:8080/ubus | grep -q '\"result\"'"
t "/ubus refuses an unknown session" \
	"curl -s -d '{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"call\",\"params\":[\"0123456789abcdef0123456789abcdef\",\"file\",\"list\",{\"path\":\"/\"}]}' http://127.0.0.1:8080/ubus | grep -q 'Access denied\\|\"result\":\\[6\\]'"
t "uclient-fetch refuses the local TLS certificate without its CA" \
	"! Q /bin/uclient-fetch -q -O /dev/null https://127.0.0.1:8443/luci-static/bootstrap/cascade.css" 1
cat "$L/test-ca.crt" >> "$CA_BUNDLE"
t "uclient-fetch verifies TLS against the shipped CA bundle" \
	"Q /bin/uclient-fetch -q -O /dev/null https://127.0.0.1:8443/luci-static/bootstrap/cascade.css" 1
t "Lua modules: ubus, luci.jsonc, luci.ip, iwinfo, nixio" \
	"Q /usr/bin/lua -e 'local u=require \"ubus\"; local c=assert(u.connect(\"/var/run/ubus/ubus.sock\")); assert(c:call(\"uci\",\"configs\",{})); local j=require \"luci.jsonc\"; assert(j.parse(\"{\\\"a\\\":[1,2]}\").a[2]==2); local ip=require \"luci.ip\"; assert(ip.new(\"192.168.1.1/24\"):network():string()==\"192.168.1.0\"); require \"iwinfo\"; require \"nixio\"'"
t "LuCI Lua CGI up to the login template (the board info needs procd: router VM test)" \
	"env REQUEST_METHOD=GET SCRIPT_NAME=/cgi-bin/luci PATH_INFO=/ REQUEST_URI=/cgi-bin/luci/ SERVER_PROTOCOL=HTTP/1.1 HTTP_HOST=127.0.0.1 SERVER_PORT=80 REMOTE_ADDR=127.0.0.1 chroot $C /qemu /usr/bin/lua /www/cgi-bin/luci 2>&1 | grep -q \"luci_password\\|template 'sysauth'\""
t "cgi-io refuses a request without session" \
	"env REQUEST_METHOD=GET SCRIPT_NAME=/cgi-bin/cgi-download chroot $C /qemu /www/cgi-bin/cgi-download </dev/null | head -1 | grep -q 'Status: 40'"
echo "web stack smoke: $ok ok, $ko KO (libubus: $(cd "$C/lib" && ls libubus.so.* 2>/dev/null | tr '\n' ' '))"
[ "$required_ko" -eq 0 ]
