#!/bin/bash
# /pro/ on Linux 6.12: the 16 methods that no test ran (U2, T56). What each one writes, what it refuses, and what it says when the
# storage takes nothing. On a real OpenWrt 25.12 user space, in a throwaway container:
#   docker run --rm --privileged -v "$PWD:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh -c "apk update; apk add bash; bash /src/tests/integration/rest612_it.sh"
# PLUGIN=<file>: another plugin, to see the test fail on the one before it.
fail=0
ok() { echo "  ok   $*"; }
ko() { echo "  FAIL $*"; fail=1; }
SRC=${I29_REPO_ROOT:-/src}
if ! { command -v openssl >/dev/null && command -v lua >/dev/null; }; then
	mkdir -p /tmp/apk-cache
	apk update >/dev/null 2>&1 || true
	for try in 1 2 3 4; do
		if [ "$try" -eq 2 ]; then
			for r in /etc/apk/repositories /etc/apk/repositories.d/*.list; do
				[ -f "$r" ] && sed -i 's|https://downloads\.openwrt\.org|https://ftp.halifax.rwth-aachen.de/openwrt|g' "$r"
			done
			apk update >/dev/null 2>&1 || true
		fi
		apk add --cache-dir /tmp/apk-cache lua luci-lib-jsonc luci-lib-nixio jsonfilter openssl-util >/tmp/apk.log 2>&1 && break
		[ "$try" -lt 4 ] && sleep $((try * 5))
	done
fi
command -v openssl >/dev/null && command -v lua >/dev/null || { tail -n 5 /tmp/apk.log; ko "the packages do not install"; exit 1; }
mkdir -p /var/lock /var/run /usr/libexec/rpcd /usr/libexec/i29pro /etc/init.d /etc/rc.d /etc/crontabs
P=/usr/libexec/rpcd/i29pro
cp "${PLUGIN:-$SRC/luci-app-i29-pro/usr/libexec/rpcd/i29pro}" $P; chmod 755 $P
cp "$SRC"/luci-app-i29-pro/usr/libexec/i29pro/*.lua /usr/libexec/i29pro/; chmod 644 /usr/libexec/i29pro/*.lua
rm -f /bin/ubus
for s in uhttpd cron mini_snmpd; do printf '#!/bin/sh\necho "%s $*" >> /tmp/did\n' $s > /etc/init.d/$s; done
printf '#!/bin/sh\necho "ubus $*" >> /tmp/did\n' > /bin/ubus
chmod 755 /etc/init.d/* /bin/ubus
printf "config system\n\toption hostname 'i29'\n" > /etc/config/system
: > /tmp/did
call() { echo "${2:-{\}}" | $P call "$1" 2>/dev/null; }
# field ANSWER PATH: one value of the answer
field() { echo "$1" | jsonfilter -e "@.$2" 2>/dev/null; }
yes() { [ "$(field "$1" ok)" = true ] && ok "$2" || ko "$2: $1"; }
no() { [ "$(field "$1" ok)" = false ] && ok "$2" || ko "$2: $1"; }
mode_of() { ls -l "$1" 2>/dev/null | cut -c1-10; }
did() { local n=0; while ! grep -q "$1" /tmp/did; do n=$((n + 1)); [ $n -lt 8 ] || return 1; sleep 1; done; }

echo "=== wake a computer"
cat > /tmp/listen.lua <<'EOF'
local nixio = require "nixio"
local s = nixio.socket("inet", "dgram")
s:setsockopt("socket", "reuseaddr", 1); s:setsockopt("socket", "rcvtimeo", 10)
assert(s:bind("0.0.0.0", 9))
io.open("/tmp/listening", "w"):close()
local d = s:recvfrom(2000) or ""
io.write((d:gsub(".", function(c) return string.format("%02x", c:byte()) end)))
EOF
lua /tmp/listen.lua > /tmp/heard & p=$!
n=0; while [ ! -e /tmp/listening ] && [ $n -lt 9 ]; do sleep 1; n=$((n + 1)); done
yes "$(call sendWol '{"mac":"58:D9:D5:00:00:01"}')" "sent"
wait $p
want=ffffffffffff; for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16; do want=${want}58d9d5000001; done
[ "$(cat /tmp/heard)" = $want ] && ok "the magic packet: six ff, then the address sixteen times" || ko "heard: $(cat /tmp/heard)"
no "$(call sendWol '{"mac":"58:d9:d5:00:00"}')" "an address cut short is refused"
no "$(call sendWol '{"mac":"58:d9:d5:00:00:01; reboot"}')" "an address with a command is refused"

echo "=== LEDs off at night"
printf '15 3 * * * /usr/bin/mine\n' > /etc/crontabs/root
yes "$(call setLedSchedule '{"enabled":true,"off_hour":22,"on_hour":6}')" "saved"
yes "$(call setLedSchedule '{"enabled":true,"off_hour":21,"on_hour":5}')" "changed"
[ "$(grep -c 'BEGIN i29-led-sched' /etc/crontabs/root) $(grep -c /usr/bin/mine /etc/crontabs/root) $(grep -c . /etc/crontabs/root)" = "1 1 5" ] && ok "written once, the other lines stay" || ko "$(cat /etc/crontabs/root)"
did "cron restart" && ok "cron reads it again" || ko "cron was not restarted"
s=$(call getStatus)
[ "$(field "$s" security.led_schedule.enabled) $(field "$s" security.led_schedule.off_hour) $(field "$s" security.led_schedule.on_hour)" = "true 21 5" ] && ok "the page reads the same hours" || ko "read back: $(field "$s" security.led_schedule)"
# The two commands themselves, on copies of the files of the LEDs
for l in green_led red_led; do mkdir -p /tmp/leds/$l; echo default-on > /tmp/leds/$l/trigger; echo 1 > /tmp/leds/$l/brightness; done
play() { sed -n "s#^0 $1 \* \* \* ##p" /etc/crontabs/root | sed 's#/sys/class/leds#/tmp/leds#g' > /tmp/play; sh /tmp/play; cat /tmp/leds/green_led/trigger /tmp/leds/green_led/brightness /tmp/leds/red_led/trigger /tmp/leds/red_led/brightness | tr '\n' ' '; }
[ "$(play 21)" = "none 0 none 0 " ] && ok "at 21:00 both are off" || ko "at 21:00: $(play 21)"
[ "$(play 5)" = "default-on 1 none 0 " ] && ok "at 5:00 the green one is on" || ko "at 5:00: $(play 5)"
yes "$(call setLedSchedule '{"enabled":false}')" "switched off"
[ "$(cat /etc/crontabs/root)" = "15 3 * * * /usr/bin/mine" ] && ok "nothing is left of it" || ko "$(cat /etc/crontabs/root)"

echo "=== the token of the measurements"
T=abcdefghij0123456789
no "$(call setMetricsToken '{"token":"short"}')" "a short one is refused"
no "$(call setMetricsToken '{"token":"abcdefghij0123456789 $(reboot)"}')" "one with a command is refused"
yes "$(call setMetricsToken "{\"token\":\"  $T \"}")" "saved, without the spaces around it"
[ "$(cat /etc/i29pro_metrics.token) $(mode_of /etc/i29pro_metrics.token)" = "$T -rw-------" ] && ok "root alone can read it" || ko "$(mode_of /etc/i29pro_metrics.token)"
cgi() { HTTP_AUTHORIZATION="$1" REQUEST_METHOD=GET sh "$SRC/luci-app-i29-pro/www/cgi-bin/metrics" 2>/dev/null | head -n 1 | tr -d '\r'; }
case "$(cgi "Bearer $T")" in Content-Type*) ok "the measurements answer to it" ;; *) ko "refused: $(cgi "Bearer $T")" ;; esac
case "$(cgi "Bearer wrong$T") $(cgi "")" in "Status: 401"*"Status: 401"*) ok "and to nobody else" ;; *) ko "open without it: $(cgi "")" ;; esac
yes "$(call setMetricsToken '{"token":""}')" "removed"
[ ! -e /etc/i29pro_metrics.token ] && ok "the file has gone" || ko "still there"
case "$(cgi "Bearer ")" in "Status: 4"*) ok "without a token nobody gets an answer" ;; *) ko "open without a token: $(cgi "Bearer ")" ;; esac

echo "=== the address of the alerts"
no "$(call setWebhookUrl '{"url":"ftp://nas/x"}')" "another protocol is refused"
no "$(call setWebhookUrl "{\"url\":\"https://nas/x'; reboot\"}")" "one with a command is refused"
yes "$(call setWebhookUrl '{"url":"https://ntfy.example/secret-topic?a=1"}')" "saved"
[ "$(cat /etc/i29pro_webhook.url) $(mode_of /etc/i29pro_webhook.url)" = "https://ntfy.example/secret-topic?a=1 -rw-------" ] && ok "root alone can read it" || ko "$(cat /etc/i29pro_webhook.url)"
case "$(call getStatus)$(call getExtendedStatus)" in *secret-topic*) ko "the page shows the secret part" ;; *) ok "the page never shows the secret part" ;; esac
yes "$(call setWebhookUrl '{"url":""}')" "removed"
[ ! -e /etc/i29pro_webhook.url ] && ok "the file has gone" || ko "still there"

echo "=== a certificate of one's own"
for n in old new; do openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -keyout /tmp/$n.key -out /tmp/$n.crt -days 30 -subj "/CN=$n" 2>/dev/null; done
cp /tmp/old.crt /etc/uhttpd.crt; cp /tmp/old.key /etc/uhttpd.key
json() { sed ':a;N;$!ba;s/\n/\\n/g' "$1"; }
no "$(call uploadTlsCert "{\"cert\":\"hello\",\"key\":\"$(json /tmp/new.key)\"}")" "what is not a certificate is refused"
no "$(call uploadTlsCert "{\"cert\":\"$(json /tmp/new.crt)\",\"key\":\"hello\"}")" "what is not a key is refused"
cmp -s /tmp/old.crt /etc/uhttpd.crt && cmp -s /tmp/old.key /etc/uhttpd.key && ok "the old one is still there" || ko "changed by a refusal"
: > /tmp/did
yes "$(call uploadTlsCert "{\"cert\":\"$(json /tmp/new.crt)\",\"key\":\"$(json /tmp/new.key)\"}")" "a good pair is taken"
cmp -s /tmp/new.crt /etc/uhttpd.crt && cmp -s /tmp/new.key /etc/uhttpd.key && [ "$(mode_of /etc/uhttpd.key)" = "-rw-------" ] && ok "written, the key for root alone" || ko "$(ls -l /etc/uhttpd.*)"
did "uhttpd restart" && ok "the web server starts again" || ko "no restart"
cmp -s /tmp/old.crt /etc/i29_rollback/tls/uhttpd.crt && cmp -s /tmp/old.key /etc/i29_rollback/tls/uhttpd.key && ok "the guard of 60 s keeps the old one" || ko "no way back"
# A key that is not the one of the certificate passes, and HTTPS then fails: the way back is there for that
yes "$(call uploadTlsCert "{\"cert\":\"$(json /tmp/new.crt)\",\"key\":\"$(json /tmp/old.key)\"}")" "then a pair that does not go together"
yes "$(call configGuard '{"action":"rollback"}')" "nobody confirms"
n=0; while ! cmp -s /tmp/old.crt /etc/uhttpd.crt && [ $n -lt 8 ]; do sleep 1; n=$((n + 1)); done
cmp -s /tmp/old.crt /etc/uhttpd.crt && cmp -s /tmp/old.key /etc/uhttpd.key && ok "the first pair is back" || ko "not back"
[ ! -s /tmp/i29_rollback.pid ] || kill "$(cat /tmp/i29_rollback.pid)" 2>/dev/null; rm -rf /etc/i29_rollback /tmp/i29_rollback*

echo "=== the first steps"
yes "$(call setWizardDone '{"done":true}')" "done"
[ "$(uci get system.@system[0].wizard_done)" = 1 ] && ok "written" || ko "$(uci show system)"
yes "$(call setWizardDone '{"done":false}')" "to be done again"
[ "$(uci get system.@system[0].wizard_done)" = 0 ] && ok "written" || ko "$(uci show system)"

echo "=== the renewal of the certificate"
no "$(call runAcmeRenew)" "the program is not in the image: said"
printf '#!/bin/sh\necho "acme $*" >> /tmp/did\n' > /usr/sbin/i29acme; chmod 755 /usr/sbin/i29acme
no "$(call runAcmeRenew)" "nothing is set: refused"
mkdir -p /etc/i29acme
r=$(call setAcmeConfig '{"enabled":true,"domain":"i29.example.org","email":"a@example.org","provider":"cloudflare","zone_id":"0123456789abcdef0123456789abcdef","api_token":"cf-token-0123456789abcdef0123456789abcdef"}')
yes "$r" "set"
yes "$(call runAcmeRenew '{"force":true}')" "started"
did "acme issue --force" && ok "the program runs" || ko "$(cat /tmp/did)"
yes "$(call runAcmeRenew '{"force":false}')" "started, only if it is time"
did "acme issue$" && ok "without the force" || ko "$(cat /tmp/did)"
sleep 60 & echo $! > /var/run/i29acme.pid
no "$(call runAcmeRenew)" "a second one at the same time is refused"
kill "$(cat /var/run/i29acme.pid)"; rm -f /var/run/i29acme.pid

echo "=== the DHCP servers that are known"
no "$(call manageNdr '{"action":"trust_dhcp","ip":"8.8.8.8"}')" "an address of the Internet is refused"
yes "$(call manageNdr '{"action":"trust_dhcp","ip":"192.168.1.1"}')" "one of the house is taken"
call manageNdr '{"action":"trust_dhcp","ip":"192.168.1.1"}' >/dev/null
[ "$(cat /etc/i29pro_dhcp_allow)" = 192.168.1.1 ] && ok "once" || ko "$(cat /etc/i29pro_dhcp_allow)"
for i in 2 3 4 5 6 7 8; do call manageNdr "{\"action\":\"trust_dhcp\",\"ip\":\"192.168.1.$i\"}" >/dev/null; done
no "$(call manageNdr '{"action":"trust_dhcp","ip":"192.168.1.9"}')" "a ninth is refused, and it is said"
[ "$(grep -c . /etc/i29pro_dhcp_allow)" = 8 ] && ok "eight are kept" || ko "$(cat /etc/i29pro_dhcp_allow)"
yes "$(call manageNdr '{"action":"clear_allow"}')" "all removed"
[ ! -e /etc/i29pro_dhcp_allow ] && ok "the file has gone" || ko "still there"

echo "=== what has changed since a given day"
printf "config wifi-iface 'a'\n\toption ssid 'Home'\n\toption key 'secret-key-1'\n" > /etc/config/wireless
r=$(call saveConfigBaseline); yes "$r" "the day is kept"
[ "$(field "$r" saved)" -ge 2 ] && ok "$(field "$r" saved) files" || ko "$r"
grep -rq secret-key-1 /etc/i29pro_baseline && ko "a password is in the copy" || ok "no password in the copy"
[ -z "$(field "$(call getConfigDiff)" 'files[*].lines[*]')" ] && ok "nothing has changed yet" || ko "$(call getConfigDiff)"
sed -i "s/Home/House/; s/secret-key-1/secret-key-2/" /etc/config/wireless
r=$(call getConfigDiff)
case "$r" in *"- 	option ssid 'Home'"*"+ 	option ssid 'House'"*|*"- \\toption ssid 'Home'"*"+ \\toption ssid 'House'"*) ok "the old name and the new one" ;; *) ko "$r" ;; esac
case "$r" in *secret-key*) ko "a password is shown" ;; *) ok "no password is shown" ;; esac

echo "=== SNMP"
W='"enabled":true,"description":"i29'"'"'; reboot","sys_location":"hall","ro_community"'
no "$(call setSnmpConfig "{$W:\"house-word\"}")" "closed until its trial: refused"
echo snmp > /etc/i29pro_trials.conf
no "$(call setSnmpConfig "{$W:\"house-word\"}")" "the program is not in the image: refused"
printf '#!/bin/sh\n' > /usr/sbin/mini-snmpd; chmod 755 /usr/sbin/mini-snmpd
cp "$SRC/research/kernel-6.12/files/etc/config/mini_snmpd" /etc/config/mini_snmpd
r=$(call getExtendedStatus)
[ "$(field "$r" snmp.installed) $(field "$r" snmp.enabled) [$(field "$r" snmp.ro_community)]" = "true false []" ] && ok "in the image: off, and without a community" || ko "$(field "$r" snmp)"
for c in "" public private seven_7 "with space" "house'; reboot" 123456789012345678901234567890123; do
	no "$(call setSnmpConfig "{$W:\"$c\"}")" "community '$c': refused"
done
grep -q "enabled '0'" /etc/config/mini_snmpd && ok "nothing was written" || ko "$(cat /etc/config/mini_snmpd)"
yes "$(call setSnmpConfig "{$W:\"house-word\"}")" "a good one: saved"
[ "$(uci get mini_snmpd.default.enabled) $(uci get mini_snmpd.default.description) $(uci get mini_snmpd.default.location) $(uci get mini_snmpd.default.community)" = "1 i29 reboot hall house-word" ] && ok "the quotes are taken out" || ko "$(uci show mini_snmpd)"
did "mini_snmpd reload" && ok "the service reads it again" || ko "no reload"
r=$(call getExtendedStatus)
[ "$(field "$r" snmp.enabled) $(field "$r" snmp.ro_community)" = "true house-word" ] && ok "read back" || ko "$(field "$r" snmp)"
rm -f /etc/i29pro_trials.conf /tmp/i29_slow.json; call getStatus > /tmp/st; grep -q '"snmp":true' /tmp/st && ok "on, and the trial closed: the card stays, to turn it off" || ko "no card any more"
yes "$(call setSnmpConfig '{"enabled":false}')" "turned off"
call getStatus > /tmp/st; grep -q '"snmp":false' /tmp/st && ok "then the card goes" || ko "the card stays"
rm /etc/config/mini_snmpd
yes "$(call setSnmpConfig '{"enabled":false}')" "off, without a community, and without the file"
[ "$(uci get mini_snmpd.default.enabled)" = 0 ] && ok "the file is made again" || ko "$(uci show mini_snmpd)"
rm -f /etc/i29pro_trials.conf /usr/sbin/mini-snmpd

echo "=== logs and programs"
cp -P /sbin/logread /tmp/logread.real
rm -f /sbin/logread /bin/dmesg	# links to a program that serves for others
printf '#!/bin/sh\n[ "$1" = -l ] || exit 1\ni=1; while [ $i -le $2 ]; do echo "line $i"; i=$((i + 1)); done\n' > /sbin/logread; chmod 755 /sbin/logread
[ "$(field "$(call getLogs '{"lines":7}')" 'lines[*]' | grep -c .) $(field "$(call getLogs '{"lines":5000}')" 'lines[*]' | grep -c .) $(field "$(call getLogs '{"lines":-3}')" 'lines[*]' | grep -c .)" = "7 200 1" ] && ok "log: as many lines as asked, 200 at most" || ko "$(call getLogs '{"lines":7}')"
printf '#!/bin/sh\ni=1; while [ $i -le 300 ]; do echo "[ $i.0] line $i"; i=$((i + 1)); done\n' > /bin/dmesg; chmod 755 /bin/dmesg
r=$(field "$(call getDmesg '{"lines":3}')" 'lines[*]')
[ "$(echo "$r" | tail -n 1) $(echo "$r" | grep -c .) $(field "$(call getDmesg '{"lines":999}')" 'lines[*]' | grep -c .)" = "[ 300.0] line 300 3 200" ] && ok "kernel log: the last lines" || ko "$r"
sh -c 'sleep 30; : Authorization: Bearer very-secret-token' & p=$!
r=$(call getProcesses); kill $p 2>/dev/null
[ "$(field "$r" total)" -ge 3 ] && ok "$(field "$r" total) programs" || ko "$r"
[ "$(field "$r" 'list[*].vm_rss_kb')" = "$(field "$r" 'list[*].vm_rss_kb' | sort -rn)" ] && ok "the largest first" || ko "not sorted"
case "$r" in *very-secret-token*) ko "a token is shown" ;; *Bearer*) ok "a token is hidden" ;; *) ko "the program of the test is missing" ;; esac

echo "=== the log of the changes"
r=$(call getAuditLog)
[ "$(field "$r" 'entries[0].action')" = setSnmpConfig ] && ok "the last change comes first" || ko "$(field "$r" 'entries[0]')"
case "$(cat /tmp/i29pro_audit.log /etc/i29pro_audit.log)" in *$T*|*secret-topic*|*secret-key*|*cf-token*|*"PRIVATE KEY"*) ko "a secret is in the log" ;; *) ok "no secret in the log" ;; esac
for a in setLedSchedule setMetricsToken setWebhookUrl uploadTlsCert manageNdr saveConfigBaseline setAcmeConfig; do grep -q "\"$a\"" /etc/i29pro_audit.log || ko "$a is not in the log"; done
n=$(field "$r" 'entries[*].action' | grep -c .); echo 'not json {' >> /tmp/i29pro_audit.log
[ "$(field "$(call getAuditLog)" 'entries[*].action' | grep -c .)" = "$n" ] && ok "a damaged line does no harm" || ko "damaged line"
# S18: a change is in the flash at once, a refusal within the hour
A=$(sha256sum < /etc/i29pro_audit.log); call setQosConfig '{"section":"radio0_0","down_kbps":-1}' >/dev/null; call setQosConfig '{"section":"radio0_0","down_kbps":-1}' >/dev/null
[ "$(field "$(call getAuditLog)" 'entries[*].detail' | head -n 2 | grep -c ^FAILED)" = 2 ] && [ "$(sha256sum < /etc/i29pro_audit.log)" = "$A" ] && ok "two refusals: in the log, and nothing written in the flash" || ko "refusals: $(tail -n 3 /tmp/i29pro_audit.log)"
rm /tmp/i29pro_audit.log; [ "$(field "$(call getAuditLog)" 'entries[*].action' | grep -c .)" -ge 7 ] && ok "after a restart the log goes on from the flash" || ko "$(call getAuditLog)"

echo "=== the limit of speed"
r=$(call getQosConfig)
[ "$(field "$r" ok)$(field "$r" 'nets.*')" = true ] && ok "none at the start" || ko "$r"
R=$(call setQosConfig '{"section":"radio0_0","up_kbps":5000}'); [ "$(field "$R" ok) $(field "$R" on_air)" = "true false" ] && [ "$(field "$(call getQosConfig)" 'nets.radio0_0.up_kbps')" = 5000 ] && ok "one without a Wi-Fi that runs: kept for later, and said so" || ko "$R"
field "$(call getAuditLog)" 'entries[*].detail' | grep -q '^radio0_0 kb/s: down=0 up=5000 each device: down=0 up=0' && ok "and it is in the log, with its network" || ko "$(call getAuditLog | tail -c 300)"
call setQosConfig '{"section":"radio0_0"}' >/dev/null; [ ! -s /etc/i29pro_qos.conf ] && ok "0 takes it away" || ko "$(cat /etc/i29pro_qos.conf)"

echo "=== the time zone"
printf '#!/bin/sh\nuci -q get system.@system[0].timezone > /tmp/TZ\n' > /etc/init.d/system; chmod 755 /etc/init.d/system
zone() { rm -f /tmp/i29_status_full.json; field "$(call getStatus)" utc_offset; }
tz() { call setSystemSettings "{\"hostname\":\"i29\",\"timezone\":\"$1\"}"; }
yes "$(tz GMT0)" "GMT, as the i29 comes"
[ "$(zone)" = +0000 ] && ok "the page is told: +0000" || ko "GMT0: $(zone)"
yes "$(tz '<+1030>-10:30<+11>-11,M10.1.0,M4.1.0')" "a zone without a name of its own"
case "$(zone)" in +1030|+1100) ok "the page is told: $(zone)" ;; *) ko "+10:30 or +11: $(zone)" ;; esac
no "$(tz 'CET-1; reboot')" "one with a command is refused"
no "$(tz "GMT0' && reboot '")" "and one with a quote"

echo "=== the logs, also sent to a NAS"
ubusd=$(command -v ubusd); [ -n "$ubusd" ] || ko "no ubusd in this container"
rm /sbin/logread; cp -P /tmp/logread.real /sbin/logread; mkdir -p /var/run/ubus; $ubusd & ubusd=$!
mount --bind /dev/null /proc/kmsg	# the messages of this computer's kernel are not for logd
sleep 1; /sbin/logd -S 64 & logd=$!
cat > /tmp/nas.lua <<'EOF'
local s = require("nixio").socket("inet", "dgram")
s:setsockopt("socket", "reuseaddr", 1); s:setsockopt("socket", "rcvtimeo", 3); assert(s:bind("127.0.0.1", 5514))
io.open("/tmp/nas", "w"):close()
for _ = 1, 9 do local d = s:recv(2000); if not d then break end; print(d); io.flush() end
EOF
# What OpenWrt's own start script makes of the settings: the command that it would give to procd
# shellcheck disable=SC2034	# PIDCOUNT is for OpenWrt's script
remote() { ( . /lib/functions.sh; . /lib/functions/procd.sh; . /etc/init.d/log; procd_open_instance() { :; }; procd_close_instance() { echo "$line"; }
	procd_set_param() { shift; line="$*"; }; procd_append_param() { shift; line="$line $*"; }; PIDCOUNT=0; config_load system; config_foreach validate_log_section system start_service_remote ) 2>/dev/null; }
logs() { call setSystemSettings "{\"hostname\":\"i29\",\"timezone\":\"GMT0\",\"log_size\":128,\"log_ip\":\"$1\",\"log_port\":$2,\"log_proto\":\"$3\"}"; }
yes "$(logs 127.0.0.1 5514 udp)" "address, port and protocol saved"
cmd=$(remote)
case "$cmd" in *"-r 127.0.0.1 5514"*" -u") ok "OpenWrt sends them there: $cmd" ;; *) ko "the command: $cmd" ;; esac
lua /tmp/nas.lua > /tmp/heard & nas=$!
n=0; while [ ! -e /tmp/nas ] && [ $n -lt 9 ]; do sleep 1; n=$((n + 1)); done
$cmd & send=$!
n=0; while ! grep -q "Logread connected" /tmp/heard && [ $n -lt 9 ]; do sleep 1; n=$((n + 1)); done
logger -p daemon.err -t i29-health "a line for the NAS"; wait $nas; kill $send $logd $ubusd; wait $logd; umount /proc/kmsg
grep -q "^<27>.* i29 i29-health: a line for the NAS" /tmp/heard && ok "the NAS gets the line, with the name of the router and of the program" || ko "heard: $(cat /tmp/heard)"
case "$(logs 127.0.0.1 5514 tcp >/dev/null; remote)" in *" -u") ko "TCP asked, UDP used" ;; *"-r 127.0.0.1 5514"*) ok "TCP" ;; *) ko "TCP: nothing is sent" ;; esac
no "$(logs 'nas; reboot' 514 udp)" "a name or a command in place of the address is refused"
yes "$(logs '' 514 udp)" "no address"
[ -z "$(remote)" ] && ok "nothing is sent any more" || ko "still sent: $(remote)"

echo "=== the Wi-Fi files that a factory reset erases"
added() { rm -f /tmp/i29_slow.json; field "$(call getStatus)" caps.wifi_added; }
mkdir -p /lib/upgrade /lib/firmware /rom/lib/firmware
cp "$SRC/research/kernel-6.12/antibrick/main/platform.sh" /lib/upgrade/platform.sh
[ "$(added)" = false ] && ok "an i29 without them: nothing to say" || ko "without them: $(added)"
for f in tx_sender_gen6b PSD; do echo x > /lib/firmware/$f.bin; echo x > /rom/lib/firmware/$f.bin; done
[ "$(added)" = false ] && ok "an image that holds them: nothing to say" || ko "in the image: $(added)"
rm /rom/lib/firmware/PSD.bin
[ "$(added)" = true ] && ok "added to the image: the page is told" || ko "added: $(added)"
rm -r /rom/lib/firmware /lib/firmware/PSD.bin /lib/firmware/tx_sender_gen6b.bin

echo "=== a storage that takes nothing"
call setMetricsToken "{\"token\":\"$T\"}" >/dev/null; call setWebhookUrl '{"url":"https://ntfy.example/x"}' >/dev/null
call manageNdr '{"action":"trust_dhcp","ip":"192.168.1.1"}' >/dev/null
mkdir -p /mnt/etc && cp -a /etc/. /mnt/etc/ && mount --bind /mnt/etc /etc && mount -o remount,ro,bind /etc || { ko "no right to mount: docker run --privileged"; exit 1; }
said() { [ "$(field "$2" ok)" = false ] && ok "$1: said" || ko "$1: $2"; }
said "token" "$(call setMetricsToken "{\"token\":\"$T\"}")"
said "address of the alerts" "$(call setWebhookUrl '{"url":"https://ntfy.example/x"}')"
said "LEDs" "$(call setLedSchedule '{"enabled":true,"off_hour":22,"on_hour":6}')"
said "certificate" "$(call uploadTlsCert "{\"cert\":\"$(json /tmp/new.crt)\",\"key\":\"$(json /tmp/new.key)\"}")"
said "DHCP server" "$(call manageNdr '{"action":"trust_dhcp","ip":"192.168.1.2"}')"
said "token, removed" "$(call setMetricsToken '{"token":""}')"
said "address, removed" "$(call setWebhookUrl '{"url":""}')"
said "DHCP servers, removed" "$(call manageNdr '{"action":"clear_allow"}')"
said "given day" "$(call saveConfigBaseline)"
said "first steps" "$(call setWizardDone '{"done":true}')"
umount /etc

[ $fail = 0 ] && echo "REST612 PASSED" || echo "REST612 FAILED"
exit $fail
