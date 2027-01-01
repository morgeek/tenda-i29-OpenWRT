#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# i29acme on a real network, with the mbedTLS 3.6 that OpenWrt 25.12 has: the other i29 read with its key pinned (peer-get), and a
# whole certificate from Pebble, the test server of Let's Encrypt. In a throwaway container with network:
#   docker run --rm -v "$PWD:/src:ro" alpine:3.22 sh /src/tests/integration/i29acme_tls_it.sh
# SOURCE=<file>: another i29acme.c, to see the test fail on it.
SRC=${I29_REPO_ROOT:-/src}
fail=0
ok() { echo "  ok   $*"; }
ko() { echo "  FAIL $*"; fail=1; }
try() { n=0; until "$@" >/tmp/try.log 2>&1; do n=$((n + 1)); [ $n -lt 5 ] || { tail -n 5 /tmp/try.log; ko "$*"; exit 1; }; sleep $((n * 5)); done; }
try apk add gcc musl-dev linux-headers mbedtls-dev mbedtls-utils python3 openssl curl
cd /tmp || exit 1
cc -std=gnu99 -Os -Wall -Wextra -Werror -o /usr/sbin/i29acme "${SOURCE:-$SRC/src/acme/i29acme.c}" -lmbedtls -lmbedx509 -lmbedcrypto || { ko "does not build"; exit 1; }
ok "built with mbedTLS $(sed -n 's/^#define MBEDTLS_VERSION_STRING  *//p' /usr/include/mbedtls/build_info.h)"

IP=$(hostname -i | cut -d' ' -f1); TOK=peer_tok_S3CRET_1
cert() { openssl req -x509 -newkey "$2" ${3:+-pkeyopt "$3"} -nodes -keyout "$1.key" -out "$1.crt" -days 30 -subj "/CN=i29" 2>/dev/null; }
cert ec ec ec_paramgen_curve:P-256; cert rsa rsa:2048; cert other ec ec_paramgen_curve:P-256; cert p384 ec ec_paramgen_curve:P-384
pin() { echo "sha256//$(openssl x509 -in "$1.crt" -pubkey -noout | openssl pkey -pubin -outform der | openssl dgst -sha256 -binary | openssl base64)"; }

cat > peer.py <<'PY'
# The other i29: PORT CERT WHAT [TLS]. Writes what it receives in PORT.req
import socket, ssl, sys, time
port, cert, what = int(sys.argv[1]), sys.argv[2], sys.argv[3]
c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); c.load_cert_chain(cert + ".crt", cert + ".key")
if len(sys.argv) > 4:
    v = {"1.2": ssl.TLSVersion.TLSv1_2, "1.3": ssl.TLSVersion.TLSv1_3}[sys.argv[4]]; c.minimum_version = c.maximum_version = v
s = socket.create_server(("", port)); open(f"{port}.up", "w").close()
J = b'{"radios":[{"band":"5 GHz"}]}'
def chunk(b): return b"%x\r\n%s\r\n" % (len(b), b)
H = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
while True:
    k, _ = s.accept()
    try:
        if what == "mute": time.sleep(30); continue
        t = c.wrap_socket(k, server_side=True)
        t.settimeout(8); r = b""
        while b"\r\n\r\n" not in r:
            b = t.recv(4096)
            if not b: break
            r += b; open(f"{port}.req", "ab").write(b)
        if b"\r\n\r\n" not in r: continue
        if what == "length": t.sendall(H + b"Content-Length: %d\r\n\r\n" % len(J) + J); t.recv(1)
        elif what == "chunked":
            t.sendall(H + b"Transfer-Encoding: chunked\r\n\r\n")
            for i in range(0, len(J), 7): t.sendall(chunk(J[i:i + 7])); time.sleep(.02)
            t.sendall(b"0\r\n\r\n")
        elif what == "close": t.sendall(H + b"Connection: close\r\n\r\n" + J); t.unwrap()
        elif what == "cut": t.sendall(H + b"\r\n" + J); k2 = t.detach(); socket.socket(fileno=k2).close()
        elif what == "short": t.sendall(H + b"Content-Length: 400\r\n\r\n" + J); t.unwrap()
        elif what == "401": t.sendall(b"HTTP/1.1 401 Unauthorized\r\nContent-Length: 2\r\n\r\n{}")
        elif what == "302": t.sendall(b"HTTP/1.1 302 Found\r\nLocation: https://192.0.2.1/\r\nContent-Length: 0\r\n\r\n")
        elif what == "large": t.sendall(H + b"Content-Length: 262145\r\n\r\n" + J); t.recv(1)
        elif what == "most": t.sendall(H + b"Content-Length: 262144\r\n\r\n" + b"x" * 262144); t.recv(1)
        elif what == "endless":
            t.sendall(H + b"Transfer-Encoding: chunked\r\n\r\n")
            while True: t.sendall(chunk(b"y" * 9000))
        elif what == "drip":
            t.sendall(H + b"\r\n")
            while True: t.sendall(b"z"); time.sleep(.3)
        elif what == "other": t.sendall(b"220 mail.example.invalid\r\n\r\n")
    except OSError: pass
    finally: k.close()
PY
P=8400
serve() { P=$((P + 1)); python3 peer.py $P "$@" & n=0; while [ ! -e $P.up ] && [ $n -lt 50 ]; do sleep 0.1; n=$((n + 1)); done; }
get() { printf '%s' "$TOK" | timeout 20 i29acme peer-get "https://$IP:$P/cgi-bin/status.json" "$1" 2>&1; }
is() { [ "$1" = "$2" ] && ok "$3" || ko "$3: '$(echo "$1" | cut -c1-120)'"; }
err() { is "$2" "{\"_i29acme_error\":\"$1\"}" "$3"; }
GOOD='{"radios":[{"band":"5 GHz"}]}'

echo "=== the other i29, with its key pinned"
for c in ec rsa p384; do for v in 1.2 1.3; do serve $c length $v; is "$(get "$(pin $c)")" "$GOOD" "$c key, TLS $v"; done; done
i29acme cert-info ec.crt | grep -qF "$(pin ec)" && ok "cert-info gives the pin that openssl computes" || ko "cert-info: $(i29acme cert-info ec.crt)"
grep -q '^GET /cgi-bin/status.json HTTP/1.1' $P.req && grep -q "^Authorization: Bearer $TOK" $P.req && grep -q "^Host: $IP:$P" $P.req && ok "the request" || ko "request: $(cat $P.req)"
serve ec chunked; is "$(get "$(pin ec)")" "$GOOD" "an answer in pieces, as uhttpd sends it"
serve ec close; is "$(get "$(pin ec)")" "$GOOD" "an answer that ends with the connection"
serve ec most; is "$(get "$(pin ec)" | tr -d '\n' | wc -c | tr -d ' ')" 262144 "256 KB: the most that is taken"

echo "=== another key: nothing is told to it"
for v in 1.2 1.3; do
	serve ec length $v; err fingerprint_mismatch "$(get "$(pin other)")" "TLS $v: said"
	sleep 1; [ ! -s $P.req ] && ok "TLS $v: it has received no request, so no token" || ko "TLS $v: it received $(cat $P.req 2>/dev/null)"
done
# The certificate of the other i29, which anyone can read, shown by somebody who does not have its key
S2=$(command -v ssl_server2 || command -v mbedtls_ssl_server2)
if [ -n "$S2" ]; then
	for v in tls12 tls13; do
		P=$((P + 1)); "$S2" server_addr=0.0.0.0 server_port=$P crt_file=ec.crt key_file=other.key auth_mode=none force_version=$v debug_level=0 > $P.s2 2>&1 & sleep 1
		err connection_failed "$(get "$(pin ec)")" "$v: the right certificate without its key"
		grep -q "$TOK" $P.s2 && ko "$v: it has received the token" || ok "$v: and no token"
	done
else ko "no ssl_server2 to show a certificate without its key"; fi

echo "=== answers that are refused"
serve ec 401; err token_refused "$(get "$(pin ec)")" "a wrong token is said"
serve ec 302; err invalid_response "$(get "$(pin ec)")" "sent elsewhere: not followed"
serve ec other; err connection_failed "$(get "$(pin ec)")" "not a web server"
serve ec cut; err connection_failed "$(get "$(pin ec)")" "an answer without length, cut on the way"
serve ec short; err connection_failed "$(get "$(pin ec)")" "shorter than it says"
serve ec large; err response_too_large "$(get "$(pin ec)")" "one byte too many"
serve ec endless; err response_too_large "$(get "$(pin ec)")" "without end"
for w in mute drip; do
	serve ec $w; a=$(date +%s); r=$(get "$(pin ec)"); b=$(date +%s)
	err connection_failed "$r" "$w"; [ $((b - a)) -le 6 ] && ok "$w: given up after $((b - a)) s" || ko "$w: $((b - a)) s"
done
serve ec mute; (get "$(pin ec)" > /dev/null) & sleep 1
for p in /proc/[0-9]*; do tr '\0' ' ' < "$p/cmdline" 2>/dev/null; cat "$p/environ" 2>/dev/null; done > ps.txt
grep -q "peer-get https" ps.txt && ! grep -q "$TOK" ps.txt && ok "the token is not in the list of processes" || ko "processes"
P=1; err connection_failed "$(get "$(pin ec)")" "nobody at this address"
for u in "http://$IP:443/cgi-bin/status.json" "https://$IP:443/cgi-bin/metrics" "https://192.0.2.1:443/cgi-bin/status.json" "https://i29.lan:443/cgi-bin/status.json"; do
	err invalid_request "$(printf '%s' "$TOK" | i29acme peer-get "$u" "$(pin ec)")" "refused: $u"
done

echo "=== Let's Encrypt: a whole certificate, from its test server"
V=2.10.3
try curl -sSfL -o pebble.tgz https://github.com/letsencrypt/pebble/releases/download/v$V/pebble-linux-amd64.tar.gz
mkdir -p pb && tar -xzf pebble.tgz -C pb; PB=$(find pb -type f -name 'pebble*' -size +1000k | head -n 1); chmod +x "$PB"
openssl req -x509 -newkey rsa:2048 -nodes -keyout ca.key -out ca.crt -days 30 -subj "/CN=Test CA" 2>/dev/null
leaf() { # FILE NAME DAYS
	openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout "$1.key" -out "$1.csr" -subj "/CN=$2" 2>/dev/null
	printf 'subjectAltName=DNS:%s\n' "$2" > "$1.ext"
	openssl x509 -req -in "$1.csr" -CA ca.crt -CAkey ca.key -CAcreateserial -days "$3" -extfile "$1.ext" -out "$1.crt" 2>/dev/null
}
H=acme-staging-v02.api.letsencrypt.org; W=dns.example.invalid
leaf good $H 30; leaf wrong example.invalid 30; leaf hook $W 30; leaf pebble localhost 30
echo "127.0.0.1 $H $W" >> /etc/hosts
mkdir -p /etc/ssl/certs /etc/init.d /etc/i29acme
cat > pebble.json <<E
{"pebble":{"listenAddress":"127.0.0.1:14000","managementListenAddress":"127.0.0.1:15000","certificate":"pebble.crt","privateKey":"pebble.key","httpPort":5002,"tlsPort":5001,"ocspResponderURL":"","externalAccountBindingRequired":false}}
E
PEBBLE_VA_ALWAYS_VALID=1 PEBBLE_VA_NOSLEEP=1 PEBBLE_WFE_NONCEREJECT=0 "$PB" -config pebble.json > pebble.log 2>&1 &
n=0; until nc -z 127.0.0.1 14000 2>/dev/null || [ $n -gt 100 ]; do sleep 0.2; n=$((n + 1)); done   # slow on a busy machine
# In front of Pebble, the name and the address that i29acme knows; and the DNS provider, on port 8444
cat > front.py <<'PY'
import http.client, http.server, ssl, sys, threading
refused = []
class Front(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def go(self):
        b = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.command == "POST" and not refused:    # the first one: its nonce is said to be too old, as it happens
            refused.append(self.path); open("nonce.log", "w").write(self.path)
            d = b'{"type":"urn:ietf:params:acme:error:badNonce","status":400}'
            self.send_response(400); self.send_header("Content-Length", str(len(d))); self.end_headers(); self.wfile.write(d); return
        c = http.client.HTTPSConnection("localhost", 14000, context=ssl._create_unverified_context())
        h = {k: v for k, v in self.headers.items() if k.lower() not in ("connection", "content-length")}
        c.request(self.command, "/dir" if self.path == "/directory" else self.path, b or None, h); r = c.getresponse(); d = r.read()
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in ("content-length", "transfer-encoding", "connection", "date"): self.send_header(k, v)
        self.send_header("Content-Length", str(len(d))); self.end_headers()
        if self.command != "HEAD": self.wfile.write(d)
    do_GET = do_POST = do_HEAD = go
    def log_message(self, *a): pass
class Hook(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        open("hook.log", "a").write(self.headers["Authorization"] + " " + self.rfile.read(int(self.headers["Content-Length"])).decode() + "\n")
        self.send_response(200); self.end_headers()
    def log_message(self, *a): pass
def run(port, cert, what):
    s = http.server.ThreadingHTTPServer(("", port), what); c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); c.load_cert_chain(cert + ".crt", cert + ".key")
    s.socket = c.wrap_socket(s.socket, server_side=True); s.serve_forever()
threading.Thread(target=run, args=(8444, "hook", Hook), daemon=True).start()
run(443, sys.argv[1], Front)
PY
front() { [ -z "$FP" ] || { kill $FP; wait $FP 2>/dev/null; }; python3 front.py "$1" & FP=$!; n=0; until nc -z 127.0.0.1 443 2>/dev/null || [ $n -gt 50 ]; do sleep 0.2; n=$((n + 1)); done; }
printf '#!/bin/sh\necho "$*" >> /tmp/uhttpd.did\n' > /etc/init.d/uhttpd; chmod +x /etc/init.d/uhttpd
cp ec.crt /etc/uhttpd.crt; cp ec.key /etc/uhttpd.key
FP=; front good; cp /etc/ssl/certs/ca-certificates.crt real-ca.pem
i29acme self-test --staging | grep -q '"ok":true' && ko "a server that no authority of the image knows was taken" || ok "a server that no authority of the image knows: refused"
cat ca.crt >> /etc/ssl/certs/ca-certificates.crt
i29acme self-test --staging > st; grep -q '"ok":true' st && ok "the same once its authority is there, among $(grep -c BEGIN /etc/ssl/certs/ca-certificates.crt)" || ko "self-test: $(cat st)"
front wrong; i29acme self-test --staging | grep -q '"ok":true' && ko "the certificate of another name was taken" || ok "the certificate of another name: refused"
front good
cat > /etc/i29acme/config <<E
ENABLED=1
DOMAIN=*.home.example.invalid
EMAIL=me@example.invalid
PROVIDER=webhook
API_TOKEN=dns_S3CRET
WEBHOOK_URL=https://$W:8444/hook
STAGING=1
PROPAGATION_SEC=5
E
timeout 120 i29acme issue > issued 2>&1; rc=$?
[ $rc = 0 ] && grep -q '"ok":true' issued && ok "issued: $(cut -c1-120 issued)" || ko "issue: $(cat issued) $(tail -n 5 pebble.log)"
[ -s nonce.log ] && ok "although its first request was refused once (badNonce)" || ko "nothing was refused"
openssl x509 -in /etc/uhttpd.crt -noout -text | grep -q 'DNS:\*.home.example.invalid' && openssl x509 -in /etc/uhttpd.crt -noout -issuer | grep -qi pebble && ok "its names, from that authority" || ko "$(openssl x509 -in /etc/uhttpd.crt -noout -subject -issuer)"
[ "$(openssl x509 -in /etc/uhttpd.crt -pubkey -noout)" = "$(openssl pkey -in /etc/uhttpd.key -pubout)" ] && ok "with its key" || ko "the key is not the one of the certificate"
[ "$(stat -c %a /etc/uhttpd.key)" = 600 ] && ok "the key is for root alone" || ko "$(stat -c %a /etc/uhttpd.key)"
grep -q 'Bearer dns_S3CRET {"action":"present".*_acme-challenge.home.example.invalid' hook.log && grep -q cleanup hook.log && ok "the DNS provider was asked, then asked to clean" || ko "$(cat hook.log)"
grep -q reload uhttpd.did && ok "the web server reads it" || ko "uhttpd: $(cat uhttpd.did)"
grep -rq "S3CRET\|PRIVATE" /tmp/i29acme.status issued && ko "a secret in the state" || ok "no secret in what it says"
k=$(md5sum < /etc/i29acme/account.key); timeout 120 i29acme issue --force > issued 2>&1
grep -q '"ok":true' issued && [ "$(md5sum < /etc/i29acme/account.key)" = "$k" ] && ok "a second time, with the same account" || ko "second: $(cat issued)"

# shellcheck disable=SC2046
kill $(jobs -p) 2>/dev/null
[ "$fail" = 0 ] && echo "All checks passed" || echo "SOME CHECKS FAILED"
exit "$fail"
