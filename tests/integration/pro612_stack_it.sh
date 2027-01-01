#!/bin/sh
# The /pro/ stack of the Linux 6.12 image on a real OpenWrt 25.12 user space, in a throwaway container with network (apk):
#   docker run --rm -v "$PWD:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh /src/tests/integration/pro612_stack_it.sh
# Installs the packages that i29-pro depends on and the files that research/kernel-6.12/pro/stage.sh puts in the image,
# then goes through the real uhttpd, ubusd, rpcd and Lua 5.1, as a browser does: page, login, every read method, the write
# methods that 6.12 answers without a radio, 2FA, metrics, and what sysupgrade keeps.
# No radio and no i29 port here: what the methods read from the hardware is covered by rpcd_port612_it.sh.
fail=0
ok() { echo "  ok   $*"; }
ko() { echo "  FAIL $*"; fail=1; }
SRC=${I29_REPO_ROOT:-/src}
K=$SRC/research/kernel-6.12

echo "=== packages and files of i29-pro"
mkdir -p /var/lock /var/run/ubus /tmp/log /tmp/apk-cache
DEPS=$(sed -n 's/^ *DEPENDS:=//p' "$K/pro/Makefile" | tr -d '+' | sed 's/ libub[a-z]*//g')
apk update >/dev/null 2>&1 || true
ok_apk=0
for try in 1 2 3 4; do
	if [ "$try" -eq 2 ]; then
		for r in /etc/apk/repositories /etc/apk/repositories.d/*.list; do
			[ -f "$r" ] && sed -i 's|https://downloads\.openwrt\.org|https://ftp.halifax.rwth-aachen.de/openwrt|g' "$r"
		done
		apk update >/dev/null 2>&1 || true
	fi
	# shellcheck disable=SC2086
	if apk add --cache-dir /tmp/apk-cache $DEPS curl >/tmp/apk.log 2>&1; then ok_apk=1; break; fi
	echo "=== apk attempt $try failed:"
	grep -i "error" /tmp/apk.log | tail -5
	[ "$try" -lt 4 ] && sleep $((try * 5))
done
[ "$ok_apk" = 1 ] && ok "dependencies exist in OpenWrt 25.12: $DEPS" || { ko "apk add: $(grep -i 'error' /tmp/apk.log | tail -5)"; exit 1; }
rm -rf /tmp/stage; I29_COMMIT=0123456789abcdef0123456789abcdef01234567 sh "$K/pro/stage.sh" "$SRC" /tmp/stage || { ko "stage.sh"; exit 1; }
cp -a /tmp/stage/. /
[ ! -e /tmp/stage/etc/init.d/i29-https-guard ] && [ ! -e /tmp/stage/etc/rc.button ] && ok "no file of the stock system" || ko "stock files staged"

echo "=== real uhttpd, ubusd and rpcd"
for f in /etc/uci-defaults/00_uhttpd_ubus /etc/uci-defaults/50-migrate-rpcd-ubus-sock.sh; do [ -f "$f" ] && sh "$f"; done
ubusd & sleep 1
rpcd & sleep 1
PFX=$(uci -q get uhttpd.main.ubus_prefix)
[ "$PFX" = /ubus ] && ok "uhttpd serves /ubus by default on 25.12" || ko "ubus_prefix=$PFX"
uhttpd -f -p 127.0.0.1:80 -h "$(uci get uhttpd.main.home)" -x /cgi-bin -u /ubus & sleep 2
ubus list i29pro >/dev/null 2>&1 && ok "rpcd registers the plugin" || ko "plugin not registered"

curl -s http://127.0.0.1/ | grep -q 'url=/pro/' && ok "/ opens /pro/" || ko "/ does not open /pro/"
curl -s http://127.0.0.1/pro/ > /tmp/page
for f in $(grep -oE '(src|href)="[a-z0-9./-]+\.(js|css|svg|json)' /tmp/page | sed 's/.*"//' | grep -v cgi-bin); do
	case $f in /*) u=$f ;; *) u=/pro/$f ;; esac
	[ "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1$u")" = 200 ] || ko "$u not served"
done
[ -s /tmp/page ] && ok "/pro/ and its files are served"

rpc() { # $1 = session, $2 = object, $3 = method, $4 = arguments
	curl -s -m 60 -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"call\",\"params\":[\"$1\",\"$2\",\"$3\",$4]}" http://127.0.0.1/ubus
}
NOBODY=00000000000000000000000000000000
echo "=== a new i29, or one after a factory reset: no password"
any() { rpc $NOBODY session login "{\"username\":\"root\",\"password\":\"$1\"}" | sed -n 's/.*"ubus_rpc_session":"\([0-9a-f]*\)".*/\1/p'; }
grep -q '^root::' /etc/shadow && ok "this system starts without a root password" || ko "shadow: $(grep -c '^root:' /etc/shadow)"
F=$(any ''); G=$(any 'anything')
[ ${#F} = 32 ] && [ ${#G} = 32 ] && ok "rpcd then lets anyone in, with any password" || ko "login without a password"
rpc "$F" i29pro getTotpStatus '{}' | grep -q '"no_password":true' && ok "the page is told" || ko "getTotpStatus: $(rpc "$F" i29pro getTotpStatus '{}')"
for m in getStatus getMqtt setLed createBackup manageSshKey factoryReset; do
	rpc "$F" i29pro $m '{}' | grep -q PASSWORD_REQUIRED && ok "$m: refused before a password is chosen" || ko "$m answered: $(rpc "$F" i29pro $m '{}' | cut -c1-120)"
done
rpc "$F" i29pro setRootPassword '{"password":"short"}' | grep -q '"ok":false' && ok "too short: refused" || ko "a short password was accepted"
rpc "$F" i29pro setRootPassword '{"password":"Bench-pass-1"}' | grep -q '"ok":true' && ok "a password is chosen" || ko "setRootPassword"
rpc "$F" i29pro getStatus '{}' | grep -q '"platform"' && ok "the same session goes on" || ko "session: $(rpc "$F" i29pro getStatus '{}' | cut -c1-120)"
rpc "$G" i29pro getTotpStatus '{}' | grep -q '"code":-32002' && ok "the others, opened without a password, are closed" || ko "the other session is still valid"
[ -z "$(any '')" ] && ok "no way in without the password now" || ko "still open"
rpc "$F" i29pro getTotpStatus '{}' | grep -q no_password && ko "still said to be without" || ok "and the page is not told any more"
rpc $NOBODY i29pro getStatus '{}' | grep -q '"code":-32002\|"result":\[6\]' && ok "refused without login" || ko "answered without login"
rpc $NOBODY session login '{"username":"root","password":"wrong"}' | grep -q ubus_rpc_session && ko "wrong password accepted" || ok "wrong password refused"
login() { rpc $NOBODY session login '{"username":"root","password":"Bench-pass-1"}' | sed -n 's/.*"ubus_rpc_session":"\([0-9a-f]*\)".*/\1/p'; }
SID=$(login)
[ ${#SID} = 32 ] && ok "login with the root password" || ko "login"

echo "=== every read method of the access list"
READ=$(jsonfilter -i /usr/share/rpcd/acl.d/luci-app-i29-pro.json -e '@["luci-app-i29-pro"].read.ubus.i29pro[*]')
for m in $READ; do
	case $m in getStaDetails) a='{"mac":"02:00:00:00:00:01","ifname":"wlan0.1"}' ;; *) a='{}' ;; esac
	r=$(rpc "$SID" i29pro "$m" "$a")
	case $r in
	*'"result":[0,{'*) ok "$m" ;;
	*) ko "$m: $(echo "$r" | cut -c1-160) $(echo "$a" | lua /usr/libexec/rpcd/i29pro call "$m" 2>&1 | tail -2)" ;;
	esac
done
rpc "$SID" i29pro getStatus '{}' > /tmp/st
grep -q '"commit":"0123456789abcdef0123456789abcdef01234567"' /tmp/st && ok "getStatus: the commit of the image" || ko "commit: $(grep -o '"commit[^,]*' /tmp/st)"
grep -q '"platform":"owrt"' /tmp/st && ok "the plugin runs as the 6.12 one" || ko "platform not detected: $(cut -c1-200 /tmp/st)"

echo "=== the read-only role"
printf "\nconfig login\n\toption username 'viewer'\n\toption password '%s'\n\tlist read 'luci-app-i29-pro-viewer'\n" "$(uhttpd -m View-pass-1)" >> /etc/config/rpcd
printf "config mini_snmpd 'default'\n\toption community 'bench-word'\n" > /etc/config/mini_snmpd
mkdir -p /etc/crontabs; echo '0 4 * * 0 /usr/bin/bench-job' > /etc/crontabs/root
mkdir -p /etc/i29pro_modes
printf "config interface 'lan'\n\toption proto 'static'\n\nconfig interface 'wan'\n\toption proto 'pppoe'\n\toption username 'bench-line'\n" > /etc/i29pro_modes/router
killall rpcd; sleep 1; rpcd & sleep 1
SID=$(login)
V=$(rpc $NOBODY session login '{"username":"viewer","password":"View-pass-1"}' | sed -n 's/.*"ubus_rpc_session":"\([0-9a-f]*\)".*/\1/p')
[ ${#V} = 32 ] && [ ${#SID} = 32 ] && ok "a viewer and the administrator are in" || ko "login: viewer '$V', root '$SID'"
rpc "$V" i29pro setLed '{"mode":"none-such"}' | grep -q '"code":-32002\|"result":\[6\]' && ok "a viewer cannot change anything" || ko "setLed as a viewer: $(rpc "$V" i29pro setLed '{"mode":"none-such"}')"
for m in getExtendedStatus:bench-word getSystemOverview:bench-job getNetworkOverview:bench-line; do
	rpc "$SID" i29pro "${m%:*}" '{}' | grep -q "${m#*:}" && ok "${m%:*}: whole for the administrator" || ko "${m%:*}: '${m#*:}' missing for the administrator"
	r=$(rpc "$V" i29pro "${m%:*}" '{}')
	case $r in
	*"${m#*:}"*) ko "${m%:*}: a viewer sees what only the administrator may change" ;;
	*'"result":[0,{'*) ok "${m%:*}: answers a viewer, without it" ;;
	*) ko "${m%:*} as a viewer: $(echo "$r" | cut -c1-160)" ;;
	esac
done
lua /usr/libexec/rpcd/i29pro call getSystemOverview </dev/null | grep -q bench-job && ok "whole for a root shell, which has no session" || ko "getSystemOverview from a shell"

echo "=== settings"
rpc "$SID" i29pro createBackup '{}' | grep -q '"result":\[0,{' && ok "createBackup" || ko "createBackup"
R=$(rpc "$SID" i29pro setButtonAction '{"mode":"led_stealth"}'); echo "$R" | grep -q '"ok":true' && ok "setButtonAction" || ko "setButtonAction: $R"
R=$(rpc "$SID" i29pro manageKnownMacs '{"action":"list"}'); echo "$R" | grep -q '"result":\[0,{' && ok "manageKnownMacs" || ko "manageKnownMacs: $R"

K1="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGoodGoodGoodGoodGoodGoodGoodGoodGoodGoodGood me"
echo "$K1" > /etc/dropbear/authorized_keys
mkdir -p /tmp/full && if mount -t tmpfs -o size=8k tmpfs /tmp/full 2>/dev/null; then
	cp -a /etc/dropbear/. /tmp/full/; mount --bind /tmp/full /etc/dropbear; head -c 9000 /dev/zero > /etc/dropbear/fill 2>/dev/null
	R=$(rpc "$SID" i29pro manageSshKey "{\"action\":\"add\",\"key\":\"ssh-ed25519 $(head -c 700 /dev/zero | tr '\0' A)\"}")
	echo "$R" | grep -q '"ok":false' && [ "$(cat /etc/dropbear/authorized_keys)" = "$K1" ] && [ ! -e /etc/dropbear/authorized_keys.tmp ] && ok "no room left: the old SSH keys stay, and the page is told" || ko "full disk: $R $(wc -c < /etc/dropbear/authorized_keys)"
	umount /etc/dropbear /tmp/full
else
	echo "  skipped: no mount here (full disk NOT checked: docker run --cap-add SYS_ADMIN --security-opt apparmor=unconfined)"
fi

echo "=== second factor"
rm -f /tmp/i29_time_known /tmp/i29_totp_pending
rpc "$SID" i29pro getTotpStatus '{}' | grep -q '"clock_unset":true' && ok "time not known: the page is told" || ko "getTotpStatus without the time"
R=$(rpc "$SID" i29pro manageTotp '{"action":"setup"}')
echo "$R" | grep -q '"clock_unset":true' && ! echo "$R" | grep -q '"secret"' && [ ! -e /tmp/i29_totp_pending ] && ok "2FA cannot be set up then: every code would be refused" || ko "setup without the time: $R"
rpc "$SID" i29pro manageTotp '{"action":"enable","code":"123456"}' | grep -q '"clock_unset":true' && ok "nor switched on" || ko "enable without the time"
ACTION=step stratum=16 sh "${I29_REPO_ROOT:-/src}/research/kernel-6.12/files/etc/hotplug.d/ntp/30-i29-wifi-schedule"
rpc "$SID" i29pro getTotpStatus '{}' | grep -q clock_unset && ko "the network has given the time, still said unknown" || ok "the network gives the time: not told any more"
rpc "$SID" i29pro manageTotp '{"action":"setup"}' | grep -q '"secret":' && ok "and 2FA can be set up" || ko "setup with the time"
rm -f /tmp/i29_totp_pending
echo GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ > /etc/i29pro_totp.secret; chmod 600 /etc/i29pro_totp.secret
S2=$(login)
rpc "$S2" i29pro setLed '{"mode":"none-such"}' | grep -q TOTP_REQUIRED && ok "a session with the password only is refused" || ko "2FA gate open"
rpc "$S2" i29pro setLed "{\"mode\":\"none-such\",\"ubus_rpc_session\":\"$SID\"}" | grep -q 'Invalid mode' && ko "forged session accepted" || ok "a forged session is refused"
mkdir -p /tmp/i29_totp_ok && date +%s > "/tmp/i29_totp_ok/$S2"
rpc "$S2" i29pro setLed '{"mode":"none-such"}' | grep -q 'Invalid mode' && ok "a verified session passes" || ko "verified session refused"

echo "=== sign out"
S3=$(login)
rpc "$S3" session destroy "{\"ubus_rpc_session\":\"$SID\"}" >/dev/null
rpc "$SID" i29pro getTotpStatus '{}' | grep -q '"result":\[0,{' && ok "a session cannot close another one" || ko "another session closed"
S3=$(login)
rpc "$S3" i29pro getTotpStatus '{}' | grep -q '"result":\[0,{' || ko "session before the sign-out"
rpc "$S3" session destroy '{}' | grep -q '"result":\[0' && ok "the page may close its own session" || ko "session destroy refused: $(rpc "$S3" session destroy '{}')"
rpc "$S3" i29pro getTotpStatus '{}' | grep -q '"code":-32002' && ok "after that the session is refused" || ko "the session is still valid"
rpc "$SID" i29pro getTotpStatus '{}' | grep -q '"result":\[0,{' && ok "the other session goes on" || ko "the other session was closed too"

echo "=== metrics token"
sh -c '. /etc/init.d/i29-rollback; boot' 2>/dev/null
T=$(cat /etc/i29pro_metrics.token 2>/dev/null)
[ ${#T} = 32 ] && [ "$(stat -c %a /etc/i29pro_metrics.token 2>/dev/null || ls -l /etc/i29pro_metrics.token | cut -c1-10)" != 644 ] && ok "token made at boot" || ko "no token"
[ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/cgi-bin/status.json)" = 401 ] && ok "status.json refused without token" || ko "status.json open"
curl -s -H "Authorization: Bearer $T" http://127.0.0.1/cgi-bin/status.json | grep -q '^{' && ok "status.json with the token" || ko "status.json with the token"

echo "=== the system that runs, as a file (T260): what uhttpd sends of it"
# A small flash: a kernel of 1000 bytes and a root of 100 KiB. uhttpd gives no variable of ours to a program: a script does it.
mkdir -p /tmp/flash /rom/etc /rom/usr/share /tmp/sysinfo; cp /etc/openwrt_release /rom/etc/; cp -r /usr/share/i29-pro /rom/usr/share/; echo tenda,i29-guard > /tmp/sysinfo/board_name
printf 'mtd5: 00100000 00010000 "firmware"\n' > /tmp/mtd
{ printf '\047\005\031\126\0\0\0\0\0\0\0\0\0\0\003\350'; head -c 65520 /dev/zero; printf 'hsqs'; head -c 36 /dev/zero; printf '\0\220\001\0\0\0\0\0'; head -c 983000 /dev/urandom; } > /tmp/flash/mtd5
mv /www/cgi-bin/fw-download /tmp/fw-download
printf '#!/bin/sh\nI29_PROC_MTD=/tmp/mtd I29_DEV=/tmp/flash exec /tmp/fw-download\n' > /www/cgi-bin/fw-download; chmod +x /www/cgi-bin/fw-download
save() { curl -s -m 60 -D /tmp/head -o /tmp/system.bin -w '%{http_code}' -d '' -H "Authorization: Bearer $1" http://127.0.0.1/cgi-bin/fw-download; }
head_of() { tr -d '\r' < /tmp/head | sed -n "s/^$1: //p"; }
[ "$(save $NOBODY)" = 403 ] && [ "$(save "$S3")" = 403 ] && ok "refused without a session, and with one that was closed" || ko "given without a session"
[ "$(save "$SID")" = 403 ] && grep -q TOTP_REQUIRED /tmp/system.bin && ok "refused to a session that has not given the code of 2FA" || ko "2FA: $(head -c 200 /tmp/system.bin)"
date +%s > "/tmp/i29_totp_ok/$SID"
[ "$(save "$SID")" = 200 ] && [ "$(head_of X-Image-Sha256)" = "$(sha256sum /tmp/system.bin | cut -d ' ' -f 1)" ] && ok "given whole to it once it has ($(wc -c < /tmp/system.bin) bytes)" || ko "download: $(cat /tmp/head)"
[ "$(head_of Content-Length)" = "$(wc -c < /tmp/system.bin)" ] && ! grep -qi '^Transfer-Encoding' /tmp/head && ok "with its length: a browser refuses a file that was cut" || ko "$(cat /tmp/head)"
head_of Content-Disposition | grep -q 'i29-pro-0123456.bin' && ok "with its name" || ko "$(cat /tmp/head)"
mv /tmp/fw-download /www/cgi-bin/fw-download

echo "=== what sysupgrade keeps"
# shellcheck disable=SC2046
KEPT=$(find $(sed -ne '/^[[:space:]]*$/d; /^#/d; p' /lib/upgrade/keep.d/i29-pro) -type f 2>/dev/null)
echo "$KEPT" | grep -q i29pro_totp.secret && echo "$KEPT" | grep -q i29pro_metrics.token && ok "2FA secret and token" || ko "kept: $KEPT"

[ "$fail" = 0 ] && echo "/pro/ stack on OpenWrt 25.12 PASSED" || { echo "/pro/ stack on OpenWrt 25.12 FAILED"; exit 1; }
