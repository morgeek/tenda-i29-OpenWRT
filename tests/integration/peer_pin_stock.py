#!/usr/bin/env python3
"""`i29acme peer-get` with the factory i29 libcurl + mbedtls (qemu-user), against hostile servers.

Usage (Linux, root, throwaway container: adds an address to `lo` and writes into the rootfs copy):
    python3 tests/integration/peer_pin_stock.py STOCK_ROOTFS_DIR MIPS_I29ACME
Needs qemu-mips-static, openssl, iproute2. The factory rootfs is never committed (AGENTS.md), so this
is a manual test. Run it again before any libcurl/mbedtls change (M6): the pin is the only check
made on a fleet peer, and the token must never leave for a server with another key.
"""
import base64
import hashlib
import http.server
import json
import shutil
import ssl
import subprocess
import sys
import threading
import time

HOST, TOKEN = "10.9.8.7", "tok_secret_123"
root, binary = sys.argv[1:3]
requests, failures = [], []


def sh(cmd):
    return subprocess.run(cmd, shell=True, check=True, capture_output=True).stdout


def check(cond, what, info=""):
    print(("  ok: " if cond else "  KO: ") + what + ("" if cond else f"  {info!r}"[:400]), flush=True)
    if not cond:
        failures.append(what)


def serve(port, key, behaviour="normal"):
    """HTTPS server on HOST:port; returns the pin of its key, computed by OpenSSL."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((port, self.headers.get("Authorization")))
            if behaviour == "slow":
                time.sleep(8)
            status = 200 if self.headers.get("Authorization") == "Bearer " + TOKEN else 401
            body = json.dumps({"radios": [], "pad": "x" * (300000 if behaviour == "big" else 1)}).encode()
            self.send_response(302 if behaviour == "redirect" else status)
            if behaviour == "redirect":
                self.send_header("Location", f"https://{HOST}:8443/cgi-bin/status.json")
                body = b""
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except OSError:
                pass

        def log_message(self, *_):
            pass

    base = f"/tmp/peer{port}"
    sh(f"openssl req -x509 {key} -nodes -days 30 -subj /CN=peer{port} -keyout {base}.key -out {base}.crt")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(base + ".crt", base + ".key")
    httpd = http.server.ThreadingHTTPServer((HOST, port), Handler)
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    shutil.copy(base + ".crt", f"{root}/tmp/peer{port}.crt")
    spki = sh(f"openssl x509 -in {base}.crt -pubkey -noout | openssl pkey -pubin -outform der")
    return "sha256//" + base64.b64encode(hashlib.sha256(spki).digest()).decode()


def acme(*args, stdin=TOKEN):
    res = subprocess.run(["chroot", root, "/qemu", "/usr/sbin/i29acme", *args], input=stdin.encode(),
                         capture_output=True, timeout=60)
    try:
        return json.loads(res.stdout)
    except ValueError:
        return {"raw": (res.returncode, res.stdout[:200], res.stderr[:200])}


def get(port, pin, stdin=TOKEN):
    return acme("peer-get", f"https://{HOST}:{port}/cgi-bin/status.json", pin, stdin=stdin)


shutil.copy(binary, f"{root}/usr/sbin/i29acme")
shutil.copy(shutil.which("qemu-mips-static"), f"{root}/qemu")
sh(f"chmod 755 {root}/usr/sbin/i29acme; mkdir -p {root}/dev {root}/tmp; "
   f"[ -e {root}/dev/urandom ] || mknod -m 666 {root}/dev/urandom c 1 9; ip addr add {HOST}/32 dev lo")
EC, RSA = "-newkey ec -pkeyopt ec_paramgen_curve:P-256", "-newkey rsa:2048"
ec, rsa = serve(8443, EC), serve(8444, RSA)

for port, pin, name in ((8443, ec, "EC"), (8444, rsa, "RSA")):
    out = acme("cert-info", f"/tmp/peer{port}.crt")
    check(out.get("spki_sha256") == pin, f"{name} key: cert-info pin = OpenSSL", out)
    out = get(port, pin)
    check("radios" in out, f"{name} key, right pin: status returned", out)
requests.clear()
out = get(8443, rsa)
check(out == {"_i29acme_error": "fingerprint_mismatch"}, "other key: fingerprint_mismatch", out)
check(not requests, "other key: the server received no request, so the token was never sent", requests)
for what, port, behaviour in (("redirect not followed", 8445, "redirect"), ("300 KB body refused", 8446, "big"),
                              ("slow peer given up after about 4 s", 8447, "slow")):
    pin = serve(port, EC, behaviour)
    requests.clear()
    start = time.time()
    out = get(port, pin)
    check("_i29acme_error" in out and len(requests) == 1 and time.time() - start < 7, what, (out, requests))
check("_i29acme_error" in get(8443, ec, stdin="another_token"), "wrong token: no status")
requests.clear()
for what, args in (("pin given as a file", (8443, "/tmp/peer8443.crt")), ("list of pins", (8443, ec + ";" + rsa)),
                   ("no token", (8443, ec, ""))):
    out = get(*args)
    check("_i29acme_error" in out, "refused: " + what, out)
check(not requests, "refused calls open no request", requests)
print("FAILED: " + " | ".join(failures) if failures else "peer-get with the factory libraries PASSED")
sys.exit(bool(failures))
