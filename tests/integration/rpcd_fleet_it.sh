#!/bin/bash
# Runs ONLY inside a throwaway container with the repository mounted at /src
# (it writes /etc, /tmp and /usr/sbin as root). Entry point: tests/integration/run_in_docker.sh
# Fleet methods of the rpcd plugin with a fake `i29acme`; the real one is tested on the router VM.
P=/src/luci-app-i29-pro/usr/libexec/rpcd/i29pro
PIN='sha256//Hl4x7sEwBmAzCoj/O5o4pQXAnwjlqKpHVghJfGu+dL4='
TOK=peer_tok_S3CRET_1
fail() { echo "FAIL: $1"; exit 1; }
call() { echo "${2:-{\}}" | lua5.1 $P call "$1"; }
helper() { printf '#!/bin/sh\n%s\n' "$1" > /usr/sbin/i29acme; chmod 755 /usr/sbin/i29acme; }

helper 'echo "$*" >> /tmp/argv; cat > /tmp/stdin; echo "{\"radios\":[{\"band\":\"5 GHz\",\"channel\":44,\"bssid\":\"02:00:00:00:00:01\",\"ssid\":\"Home\"}],\"stations\":[]}"'

call manageFleetPeers "{\"action\":\"add\",\"host\":\"192.168.1.8\",\"token\":\"$TOK\"}" | grep -q 'SPKI pin' || fail "peer accepted without a fingerprint"
call manageFleetPeers "{\"action\":\"add\",\"host\":\"192.168.1.8\",\"token\":\"$TOK\",\"pin\":\"$PIN\"}" > /tmp/o
grep -q '"has_pin":true' /tmp/o || fail "peer with a fingerprint refused: $(cat /tmp/o)"
grep -q "$TOK" /tmp/o && fail "token returned by the API"
echo "fingerprint required to add a peer: OK"

call pollFleetPeers | grep -q '"online":true' || fail "pinned peer not polled"
[ "$(cat /tmp/argv)" = "peer-get https://192.168.1.8:443/cgi-bin/status.json $PIN" ] || fail "helper arguments: $(cat /tmp/argv)"
[ "$(cat /tmp/stdin)" = "$TOK" ] || fail "token not passed on stdin"
echo "token on stdin, not in argv: OK"

call manageNeighbors '{"action":"sync_fleet"}' > /tmp/o
grep -q '"peers_polled":1' /tmp/o && grep -q '02:00:00:00:00:01' /tmp/o || fail "sync_fleet: $(cat /tmp/o)"
echo "sync_fleet through the pinned fetch: OK"

helper 'cat >/dev/null; echo "{\"_i29acme_error\":\"fingerprint_mismatch\"}"; exit 1'
call pollFleetPeers | grep -q '"error":"fingerprint_mismatch"' || fail "mismatch not reported"
call manageNeighbors '{"action":"sync_fleet"}' | grep -q '"added":0' || fail "sync_fleet imported from a mismatching peer"
echo "mismatch reported: OK"

# i29acme 1.1.1: usage on stderr, exit 2, stdin never read (must not kill the plugin with SIGPIPE)
helper 'echo usage >&2; exit 2'
for i in 1 2 3 4 5; do
	call pollFleetPeers | grep -q '"error":"invalid_response"' || fail "old helper (run $i): the plugin gave no answer"
done
rm /usr/sbin/i29acme
call pollFleetPeers | grep -q '"error":"connection_failed"' || fail "missing helper"
echo "old or missing helper: OK"

# Stored by an older version (no pin), or tampered with: never polled
helper 'touch /tmp/ran; cat >/dev/null'
for peer in "\"host\":\"192.168.1.8\",\"token\":\"$TOK\"" \
	"\"host\":\"192.168.1.8\",\"token\":\"$TOK\",\"pin\":\"x';touch /tmp/ran;'\"" \
	"\"host\":\"8.8.8.8\",\"token\":\"$TOK\",\"pin\":\"$PIN\"" \
	"\"host\":\"192.168.1.8\",\"token\":\"a b\",\"pin\":\"$PIN\""; do
	echo "[{\"id\":\"p\",\"name\":\"p\",\"port\":443,$peer}]" > /etc/i29pro_fleet.json
	call pollFleetPeers | grep -q '"online":true' && fail "polled: $peer"
done
[ -e /tmp/ran ] && fail "helper started for an unpinned or invalid peer"
call manageFleetPeers "{\"action\":\"set_pin\",\"id\":\"p\",\"pin\":\"$PIN\"}" | grep -q '"has_pin":true' || fail "set_pin"
call manageFleetPeers "{\"action\":\"set_pin\",\"id\":\"nope\",\"pin\":\"$PIN\"}" | grep -q 'Fleet peer not found' || fail "set_pin on an unknown peer"
ls /var/run/i29peer-token-* >/dev/null 2>&1 && fail "token FIFO left behind"
echo "unpinned and invalid peers never polled, set_pin: OK"

# The pairing code. This i29 has 192.168.1.1; the same plugin reads the code back, as the other i29 would
rm -f /etc/i29pro_fleet.json /etc/i29pro_metrics.token
helper 'echo "{\"ok\":true,\"spki_sha256\":\"'$PIN'\"}"'
lan() { printf '#!/bin/sh\necho "{\\"ipv4-address\\":[{\\"address\\":\\"%s\\"}]}"\n' "$1" > /usr/bin/ubus; chmod 755 /usr/bin/ubus; }
code() { call manageFleetPeers '{"action":"code"}' | sed -n 's/.*"code":"\([^"]*\)".*/\1/p'; }
add() { call manageFleetPeers "{\"action\":\"add_code\",\"code\":\"$1\"$2}"; }
lan 203.0.113.9; call manageFleetPeers '{"action":"code"}' | grep -q 'no private IPv4' || fail "a code with a public address"
[ -e /etc/i29pro_metrics.token ] && fail "a token made for a refused code"
lan 192.168.1.1; C=$(code)
grep -qx '[0-9a-f]\{32\}' /etc/i29pro_metrics.token || fail "token made for the code"	# its mode: fleet612_it.sh
[ "${C#i29-1-}" != "$C" ] && [ "$(code)" = "$C" ] || fail "code: $C"
for n in 1 2 3 4 5 6 7; do	# 5 to 11 letters: each way for the Base64 to end, and 8 at least
	[ $n -ge 4 ] && want=1 || want=0
	printf 'tok_%0*d\n' $n 7 > /etc/i29pro_metrics.token; [ "$(add "$(code)" | grep -c '"host":"192.168.1.1"')" = $want ] || fail "code with a token of $((n + 4)) letters"
done
printf 'tok"en;$(x)\n' > /etc/i29pro_metrics.token; [ -z "$(code)" ] || fail "code with a token that the other i29 would refuse"
echo $TOK > /etc/i29pro_metrics.token; C=$(code)
add "$C" > /tmp/o; grep -q '"host":"192.168.1.1"' /tmp/o && grep -q '"port":443' /tmp/o || fail "add_code: $(cat /tmp/o)"
grep -q "$TOK\|sha256//" /tmp/o && fail "add_code returns a secret"
grep -q "\"token\":\"$TOK\"" /etc/i29pro_fleet.json || fail "the token of the code is not kept"
add " $(echo "$C" | cut -c1-40)  $(echo "$C" | cut -c41-) " ',"name":"Attic","host":"192.168.1.77"' | grep -q '"name":"Attic"' || fail "spaces of a copy, name and address of one's own"
add "$C" ',"host":"8.8.8.8"' | grep -q '"ok":false' || fail "a public address next to a code"
for i in $(seq 7 9 ${#C}); do	# one wrong letter, here and there
	l=$(echo "$C" | cut -c$i); [ "$l" = Q ] && l=R || l=Q
	add "$(echo "$C" | cut -c1-$((i - 1)))$l$(echo "$C" | cut -c$((i + 1))-)" | grep -q 'not a whole pairing code' || fail "letter $i changed: accepted"
done
for bad in "" i29-1- "${C%?}" "${C}A" "i29-2-${C#i29-1-}" "$(printf 'i29-1-%0700d' 0)"; do
	add "$bad" | grep -q 'not a whole pairing code' || fail "taken for a code: $bad"
done
grep -q "$C\|$TOK" /etc/i29pro_audit.log /tmp/i29pro_audit* 2>/dev/null && fail "a code or a token in the log of the actions"
rm /usr/bin/ubus
echo "pairing code: OK"
