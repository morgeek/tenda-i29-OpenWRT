#!/bin/sh
# The webhook alerts of tools/i29-health-guard.sh with OpenWrt 25.12's own ash and uclient-fetch. The server is its uhttpd with a
# script that keeps what it receives. Nothing leaves the container. In it neither rpcd nor dropbear runs: two alerts in every run.
set -u
bad=0
ok() { echo "  ok: $*"; }
check() { if [ "$2" = "$3" ]; then ok "$1"; else echo "  FAIL: $1: '$2' instead of '$3'"; bad=1; fi; }
got() { grep -c . /tmp/got 2>/dev/null; }
hhmm() { sed -E 's/[0-9]{2}:[0-9]{2} /HH:MM /g'; }
guard() { sh /src/tools/i29-health-guard.sh >/dev/null 2>&1; }
: > /tmp/i29_ram_only.said	# no /overlay in this container: that alert is right, and counts as already sent

rm -f /etc/rc.d/S*uhttpd	# started by hand below
mkdir -p /var/lock /var/run /tmp/web/cgi-bin
echo owrt > /etc/i29pro_platform
cat > /tmp/web/cgi-bin/hook <<'CGI'
#!/bin/sh
body=$(cat)
echo "$REQUEST_METHOD $CONTENT_TYPE $body" >> /tmp/got
read -r code wait < /tmp/answer
sleep "$wait"
printf 'Status: %s x\r\n\r\n' "$code"
CGI
chmod +x /tmp/web/cgi-bin/hook
cp -r /tmp/web/cgi-bin /tmp/web/ntfy	# the same script under the path that means ntfy
echo "200 0" > /tmp/answer
server() { uhttpd -f -p 127.0.0.1:8099 -h /tmp/web -x "$1" -T 30 & pid=$!; sleep 1; }
A='HH:MM Core service rpcd was restarted' B='HH:MM Core service dropbear was restarted'

echo "http://127.0.0.1:8099/cgi-bin/hook" > /etc/i29pro_webhook.url
guard
check "nobody listens: both alerts wait" "$(hhmm < /tmp/i29_wh.wait | tr '\n' '|')" "$A|$B|"
guard
check "still nobody: nothing is added twice" "$(wc -l < /tmp/i29_wh.wait)" 2
server /cgi-bin
guard
check "the server is back: one message with both, and their times" "$(hhmm < /tmp/got)" \
	"POST application/json {\"content\":\"[i29-pro] Late: $A; $B\",\"text\":\"[i29-pro] Late: $A; $B\"}"
check "nothing waits any more" "$(ls /tmp/i29_wh.wait 2>/dev/null)" ""
guard
check "the same alerts within half an hour: no second message" "$(got)" 1

for c in 204 202 404; do
	rm -f /tmp/i29_wh.ts /tmp/got; echo "$c 0" > /tmp/answer
	guard; guard
	check "the server answers $c: one message, nothing waits" "$(got) $(ls /tmp/i29_wh.wait 2>/dev/null)" "1 "
done
rm -f /tmp/i29_wh.ts /tmp/got; echo "200 8" > /tmp/answer
guard; guard
check "the server takes it and stays silent: one message, nothing waits" "$(got) $(ls /tmp/i29_wh.wait 2>/dev/null)" "1 "
kill $pid; wait $pid 2>/dev/null

echo "200 0" > /tmp/answer; rm -f /tmp/i29_wh.ts /tmp/got
echo "http://127.0.0.1:8099/ntfy/hook" > /etc/i29pro_webhook.url
server /ntfy
guard
check "ntfy: plain text" "$(cat /tmp/got)" "POST application/x-www-form-urlencoded Core service rpcd was restarted"
kill $pid; wait $pid 2>/dev/null
[ $bad = 0 ] && echo "webhook: PASSED" || echo "webhook: FAILED"
exit $bad
