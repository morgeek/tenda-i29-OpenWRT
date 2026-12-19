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
