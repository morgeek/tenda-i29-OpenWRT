#!/bin/sh
# The NAS backup with the real parts of both sides, in a throwaway container with network (apk) and a small disk to fill:
#   docker run --rm --tmpfs /small:size=48k -v "$PWD:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh /src/tests/integration/nas_backup_it.sh
# Router side: the /pro/ stack of the 6.12 image, its rpcd plugin, i29-cfgexport and OpenWrt's dropbear and BusyBox.
# NAS side: tools/nas/i29-nas-pull.sh with the OpenSSH client and openssl. Then the archive is restored on a fresh /etc.
# tests/test_nas_backup.py covers the script alone, with a stand-in for ssh. Keys, addresses and settings are made up here.
# Not covered: Synology's own shell and tools, the i29's flash.
# shellcheck disable=SC2010  # the names are ours
fail=0
ok() { echo "  ok   $*"; }
ko() { echo "  FAIL $*"; fail=1; }
SRC=${I29_REPO_ROOT:-/src}
K=$SRC/research/kernel-6.12
PORT=2222
is() { # $1 = wanted exit code, $2 = text wanted in the output, $3 = what is checked; the run is in $rc and $out
	if [ "$rc" = "$1" ] && echo "$out" | grep -q -- "$2"; then ok "$3"; else ko "$3: exit $rc, $out"; fi
}

echo "=== router: the /pro/ stack and dropbear"
mkdir -p /var/lock /var/run/ubus /tmp/log /tmp/apk-cache
DEPS=$(sed -n 's/^ *DEPENDS:=//p' "$K/pro/Makefile" | tr -d '+' | sed 's/ libub[a-z]*//g')
apk update >/dev/null 2>&1
for try in 1 2 3 4; do
	if [ "$try" -eq 2 ]; then
		for r in /etc/apk/repositories /etc/apk/repositories.d/*.list; do
			[ -f "$r" ] && sed -i 's|https://downloads\.openwrt\.org|https://ftp.halifax.rwth-aachen.de/openwrt|g' "$r"
		done
		apk update >/dev/null 2>&1 || true
	fi
	# shellcheck disable=SC2086
	if apk add --cache-dir /tmp/apk-cache $DEPS openssh-client openssh-client-utils openssh-keygen openssl-util coreutils-base64 coreutils-timeout coreutils-stat diffutils >/tmp/apk.log 2>&1; then
		break
	fi
	echo "=== apk attempt $try failed:"
	grep -i "error" /tmp/apk.log | tail -5
	[ "$try" -lt 4 ] && sleep $((try * 5)) || { ko "apk add: $(tail -3 /tmp/apk.log)"; exit 1; }
done
rm -rf /tmp/stage; sh "$K/pro/stage.sh" "$SRC" /tmp/stage >/dev/null || { ko "stage.sh"; exit 1; }
cp -a /tmp/stage/. /
[ -x /usr/libexec/i29-cfgexport ] && ok "the image holds i29-cfgexport" || ko "no i29-cfgexport in the image"
# The first start writes it on the i29; without it the plugin takes the archive for one of Tenda's system
echo owrt > /etc/i29pro_platform
rm -rf /tmp/fresh && cp -a /etc /tmp/fresh
pro() { echo "$2" | lua /usr/libexec/rpcd/i29pro call "$1" 2>&1; }

mkdir -p /etc/dropbear && chmod 700 /etc/dropbear
HOSTKEY=/etc/dropbear/dropbear_ed25519_host_key
newkey() { rm -f $HOSTKEY; dropbearkey -t ed25519 -f $HOSTKEY >/dev/null 2>&1; }
serve() { # (re)start with the host key in /etc
	if [ -f /tmp/db.pid ]; then	# the former one first lets go of the port
		p=$(cat /tmp/db.pid) n=0; kill "$p" 2>/dev/null
		while kill -0 "$p" 2>/dev/null && [ $n -lt 10 ]; do sleep 1; n=$((n + 1)); done
	fi
	dropbear -P /tmp/db.pid -r $HOSTKEY -p 127.0.0.1:$PORT -s
	sleep 1
}
newkey; serve

# Every setting /pro/ writes outside /etc/config, one it does not know yet, and one file large enough for a cut in the middle
LIST="etc/config etc/dropbear/authorized_keys etc/dropbear/dropbear_ed25519_host_key etc/uhttpd.crt etc/uhttpd.key etc/crontabs/root
etc/firewall.user etc/rc.local etc/hotplug.d/net/99-i29-rps etc/sysctl.d/99-i29-pro.conf etc/hostapd.psk.radio1_0 etc/hostapd.psk.radio0_1
etc/i29acme etc/i29pro_platform etc/i29pro_nasbackup.pub etc/i29pro_a_later_setting"
for p in baseline metrics.token webhook.url known_macs paused_macs totp.secret fleet.json dhcp_allow neighbors.json txlimit cpu.profile \
	button.mode uplink.conf loadbal.conf qos.conf storm.conf webtimeout; do LIST="$LIST etc/i29pro_$p"; done
for p in $LIST; do
	case $p in
	etc/config|etc/dropbear/*|etc/i29pro_platform|etc/i29pro_nasbackup.pub) ;;
	etc/i29acme|etc/i29pro_baseline) mkdir -p "/$p"; echo "made up, $p" > "/$p/one" ;;
	*) mkdir -p "/$(dirname "$p")"; echo "made up, $p" > "/$p" ;;
	esac
done
printf "config interface 'lan'\n\toption ipaddr '192.0.2.7'\n" > /etc/config/network
printf "config wifi-iface 'one'\n\toption key 'SECRET-PSK-123'\n" > /etc/config/wireless
head -c 60000 /dev/urandom | base64 > /etc/config/large

# The Home Assistant page, saved through /pro/ itself; the service is a stand-in that notes its calls
printf '#!/bin/sh\necho "$1" >> /tmp/mqttd.calls\n' > /etc/init.d/i29-mqttd; chmod +x /etc/init.d/i29-mqttd
R=$(pro setMqtt '{"enabled":true,"host":"192.0.2.30","port":8883,"username":"i29","password":"BROKER-PW-1","name":"i29 hall","interval_fast":45,"trackers":"allowlist","allow":"aa:bb:cc:00:11:22","events":{"client_join":false},"commands":{"reboot":true,"led":false},"health":{"enabled":true,"weak_rssi":-72,"reconnect_limit":4}}')
echo "$R" | grep -q '"ok":true' && ok "Home Assistant page filled in" || ko "setMqtt: $R"
mqtt() { pro getMqtt '{}' | lua -e 'local c=require"luci.jsonc".parse(io.read("*a")).config; local t={}; local function w(k,v) if type(v)=="table" then for a,b in pairs(v) do w(k.."."..a,b) end else t[#t+1]=k.."="..tostring(v) end end; w("c",c); table.sort(t); print(table.concat(t,"\n"))'; }
mqtt > /tmp/mqtt.before

echo "=== NAS: keys, certificate, configuration"
N=/tmp/nas; mkdir -p $N; cd $N || exit 1
ssh-keygen -q -t ed25519 -N '' -C i29-nas-backup -f nas
ssh-keygen -q -t ed25519 -N '' -C admin -f admin
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=test" -keyout key.pem -out cert.pem 2>/dev/null
ssh-keyscan -t ed25519 -p $PORT 127.0.0.1 > known_hosts 2>/dev/null
[ -s known_hosts ] && ok "ssh-keyscan reads the key of dropbear" || { ko "ssh-keyscan"; exit 1; }
cat admin.pub > /etc/dropbear/authorized_keys; chmod 600 /etc/dropbear/authorized_keys
conf() { # $1 = folder of the copies, $2 = ssh command
	cat > conf <<-EOF
	ROUTER=127.0.0.1
	PORT=$PORT
	SSH_KEY=$N/nas
	KNOWN_HOSTS=$N/known_hosts
	CERT=$N/cert.pem
	DEST=$1
	SSH=$2
	EOF
}
conf $N/dest ssh
pull() { out=$(sh "$SRC/tools/nas/i29-nas-pull.sh" -c $N/conf "$@" 2>&1); rc=$?; }
copies() { ls "${1:-$N/dest}" 2>/dev/null | grep -c '\.p7m$'; }
as() { k=$1; shift; timeout 20 ssh -i "$N/$k" -p $PORT -o BatchMode=yes -o IdentitiesOnly=yes -o UserKnownHostsFile=$N/known_hosts "$@"; }

echo "=== turned on in /pro/"
pull check; is 2 'denied' "refused before it is turned on"
pro setNasBackup "{\"enabled\":true,\"key\":\"$(cat nas.pub)\"}" | grep -q '"ok":true' && ok "setNasBackup" || ko "setNasBackup"
pull check; is 0 'i29-cfgexport 1 ok' "check"
[ "$(as admin root@127.0.0.1 echo shell)" = shell ] && ok "the administrator's key still opens a shell" || ko "administrator's key lost"

echo "=== what the key of the NAS cannot do"
as nas root@127.0.0.1 'touch /tmp/pwned; echo shell' 2>/dev/null | gzip -t 2>/dev/null && [ ! -e /tmp/pwned ] && ok "another command: the archive, nothing run" || ko "command run"
as nas -tt root@127.0.0.1 >/tmp/tt 2>&1 </dev/null; grep -qi 'pty.*fail\|pty.*refused\|PTY allocation' /tmp/tt && ok "no terminal" || ko "terminal: $(head -c 200 /tmp/tt | tr -cd '[:print:]')"
( sleep 2; echo x | nc 127.0.0.1 2300 >/dev/null 2>&1 ) &
as nas -v -N -L 2300:127.0.0.1:$PORT root@127.0.0.1 >/tmp/fw 2>&1 &
sleep 4; kill $! 2>/dev/null
grep -qi 'open failed\|administratively' /tmp/fw && ok "no port forwarding to the router's network" || ko "forwarding: $(tail -2 /tmp/fw)"
as nas -v -N -o ExitOnForwardFailure=yes -R 2301:127.0.0.1:$PORT root@127.0.0.1 >/tmp/rf 2>&1; grep -qi 'remote port forwarding failed' /tmp/rf && ok "no port opened on the router" || ko "remote forwarding: $(tail -2 /tmp/rf)"

echo "=== a copy"
rm -f /tmp/i29_nasbackup.last
pull; is 0 'saved i29-config-' "first copy"
[ "$(copies)" = 1 ] && [ -s /tmp/i29_nasbackup.last ] && ok "one file, and the router has the time of the fetch" || ko "$(copies) files"
FIRST=$(ls dest/*.p7m)
grep -q SECRET-PSK "$FIRST" && ko "readable on the NAS" || ok "not readable on the NAS"
pull; is 0 unchanged "nothing new, nothing written"
sh "$SRC/tools/nas/i29-nas-pull.sh" decrypt "$FIRST" key.pem > first.tgz
for p in $LIST; do tar -tzf first.tgz | grep -q "^$p" || ko "missing in the archive: $p"; done
ok "$(tar -tzf first.tgz | wc -l) entries"
tar -tzf first.tgz | grep -q 'shadow\|audit' && ko "root password or journal in the archive" || ok "neither the root password nor the journal"
# The button of /pro/ gives the same files
LAST=$(cat /tmp/i29_nasbackup.last); echo stamp > /tmp/i29_nasbackup.last
pro createBackup '{}' | lua -e 'print(require"luci.jsonc".parse(io.read("*a")).b64)' | base64 -d > button.tgz
tar -tzf first.tgz | sort > a; tar -tzf button.tgz | sort > b
[ -s b ] && cmp -s a b && ok "Download Backup: the same files" || ko "Download Backup differs: $(diff a b | head -5)"
[ "$(cat /tmp/i29_nasbackup.last)" = stamp ] && ok "Download Backup is not counted as a fetch by the NAS" || ko "fetch time changed by the button"
echo "$LAST" > /tmp/i29_nasbackup.last

echo "=== faults: nothing is kept, the copy already there stays"
kept() { [ "$(copies)" = 1 ] && [ -z "$(ls -A dest | grep -E '\.part$|\.lock$')" ] && ok "$1: nothing left behind" || ko "$1: $(ls -A dest)"; }
echo "# changed" >> /etc/config/network
cat > ssh-cut <<EOF
#!/bin/sh
exec ssh -o ProxyCommand="sh -c 'nc 127.0.0.1 $PORT | head -c 30000'" "\$@"
EOF
cat > ssh-damaged <<'EOF'
#!/bin/sh
ssh "$@" | { head -c 20000; head -c 64 /dev/zero; cat; }
EOF
chmod +x ssh-cut ssh-damaged
conf $N/dest $N/ssh-cut; pull; is 2 'fetch failed' "connection cut in the middle"; kept cut
conf $N/dest $N/ssh-damaged; pull; is 3 'damaged' "damaged archive"; kept damaged
conf $N/dest ssh
mv /etc/config/wireless /tmp/w; pull; is 3 'without etc/config/wireless' "archive without the Wi-Fi settings"; kept incomplete; mv /tmp/w /etc/config/wireless
if grep -q ' /small ' /proc/mounts; then
	conf /small ssh; pull; is 4 'failed\|cannot' "full disk"
	[ "$(copies /small)" = 0 ] && [ -z "$(ls -A /small | grep -E '\.part$|\.lock$')" ] && ok "full disk: nothing left behind" || ko "full disk: $(ls -A /small)"
	conf $N/dest ssh
else
	ko "no /small: start the container with --tmpfs /small:size=48k"
fi

echo "=== a run that died does not stop the next ones"
mkdir dest/.i29-nas-pull.lock; echo 999999 > dest/.i29-nas-pull.lock/pid
pull; is 0 'saved' "lock of a dead run taken over"
sh -c 'sleep 60; :' i29-nas-pull & LIVE=$!
mkdir dest/.i29-nas-pull.lock; echo $LIVE > dest/.i29-nas-pull.lock/pid
pull; is 1 'another run' "lock of a live run respected"
kill $LIVE; rm -r dest/.i29-nas-pull.lock
mkdir dest/.i29-nas-pull.lock; echo $$ > dest/.i29-nas-pull.lock/pid
pull; is 0 'unchanged' "number of the dead run now used by another program: taken over"
cat > ssh-slow <<'EOF'
#!/bin/sh
sleep 3; exec ssh "$@"
EOF
chmod +x ssh-slow; conf $N/dest $N/ssh-slow
sh "$SRC/tools/nas/i29-nas-pull.sh" -c $N/conf >/dev/null 2>&1 & RUN=$!
sleep 1; pull; is 1 'another run' "two runs at the same time: the second gives way"
kill -9 $RUN; conf $N/dest ssh; pull; is 0 'taken over' "run killed outright, next one works"
mkdir dest/.i29-nas-pull.lock
pull; is 1 'another run' "recent lock without a number respected"
touch -d '2020-01-01 00:00:00' dest/.i29-nas-pull.lock
pull; is 0 'unchanged' "old lock without a number taken over"

echo "=== 30 copies"
rm -f dest/*.p7m; i=10; while [ $i -lt 45 ]; do echo old > "dest/i29-config-202001$i-000000.tar.gz.p7m"; i=$((i + 1)); done
echo "# changed again" >> /etc/config/network
pull; is 0 saved "a copy with 35 old ones there"
[ "$(copies)" = 30 ] && [ ! -e dest/i29-config-20200115-000000.tar.gz.p7m ] && [ -e dest/i29-config-20200116-000000.tar.gz.p7m ] && ok "the 30 newest stay" || ko "$(copies) copies"

echo "=== restore on a fresh router"
sh "$SRC/tools/nas/i29-nas-pull.sh" decrypt "$(ls dest/*.p7m | tail -1)" key.pem > last.tgz
sums() { (cd / && for p in $LIST; do find "$p" -type f 2>/dev/null; done | sort -u | xargs sha256sum); }
sums > before
rm -rf /etc/config /etc/i29* /etc/hostapd.psk.* /etc/dropbear /etc/crontabs /etc/firewall.user /etc/sysctl.d /etc/hotplug.d/net /etc/uhttpd.* /etc/rc.local
cp -a /tmp/fresh/. /etc/ 2>/dev/null	# hosts and resolv.conf belong to the container
mkdir -p /etc/dropbear; newkey	# as a first start does
rm -f /tmp/mqttd.calls
printf '{"b64":"%s"}' "$(base64 last.tgz | tr -d '\n')" > restore.json
R=$(lua /usr/libexec/rpcd/i29pro call restoreBackup < restore.json 2>&1)
echo "$R" | grep -q '"ok":true' && ok "restoreBackup takes the decrypted archive" || ko "restoreBackup: $(echo "$R" | cut -c1-300)"
sums > after; sleep 3
mqtt > /tmp/mqtt.after
grep -q 'c.host=192.0.2.30' /tmp/mqtt.after && grep -q 'c.commands.reboot=true' /tmp/mqtt.after && grep -q 'c.has_password=true' /tmp/mqtt.after && cmp -s /tmp/mqtt.before /tmp/mqtt.after \
	&& ok "Home Assistant page as before ($(wc -l < /tmp/mqtt.after) values)" || ko "Home Assistant page: $(diff /tmp/mqtt.before /tmp/mqtt.after | head -8)"
[ "$(uci get i29mqtt.main.password) $(stat -c %a /etc/config/i29mqtt)" = "BROKER-PW-1 600" ] && ok "the password of the broker is back, and private" || ko "broker password or mode $(stat -c %a /etc/config/i29mqtt)"
[ "$(tr '\n' ' ' < /tmp/mqttd.calls)" = "enable restart " ] && ok "the Home Assistant link is started again" || ko "service: $(cat /tmp/mqttd.calls)"
if D=$(diff before after); then ok "$(wc -l < after) files, identical"; else ko "different after the restore:"; echo "$D" | head -10; fi
[ "$(stat -c %a /etc/i29pro_totp.secret)" = 600 ] && ok "the 2FA secret is private" || ko "mode of the 2FA secret: $(stat -c %a /etc/i29pro_totp.secret)"
[ "$(stat -c %a $HOSTKEY /etc/uhttpd.key | tr '\n' ' ')" = "600 600 " ] && ok "the SSH and HTTPS keys are private" || ko "modes: $(stat -c %a $HOSTKEY /etc/uhttpd.key)"
serve; pull check; is 0 ' ok' "after a restart the NAS recognises the router and can fetch again"

echo "=== turned off, then another router"
pro setNasBackup '{"enabled":false}' | grep -q '"ok":true' || ko "setNasBackup off"
pull; is 2 'denied' "refused once turned off"
[ "$(as admin root@127.0.0.1 echo shell)" = shell ] && ok "the administrator's key is untouched" || ko "administrator's key lost"
pro setNasBackup '{"enabled":true}' >/dev/null; newkey; serve
pull; is 2 'fetch failed' "refused when the router's host key changed"

[ $fail = 0 ] && echo "RESULT: PASS" || echo "RESULT: FAIL"
exit $fail
