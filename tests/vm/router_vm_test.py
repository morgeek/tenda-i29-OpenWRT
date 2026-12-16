#!/usr/bin/env python3
"""Path A on a virtual router: deploy and verify the i29 Pro stack on OpenWrt 19.07.1 malta-be.

Usage (Linux with qemu-system-mips and openssl, network access for the kernel image and opkg):
    python3 tests/vm/router_vm_test.py --i29prod /path/to/mips/i29prod [--cache DIR]

What it covers without i29 hardware (real MIPS32 BE + musl userland, procd, netifd, uhttpd,
rpcd, iptables): deploy_pro_stack.sh + harden_pro.sh with our mips_mips32 packages, i29prod
2.6.0 sniffers and their re-bind after `network restart`, i29acme start-up and fleet SPKI pinning
against OpenWrt 19.07 libcurl/mbedtls (same versions as stock /rom), uhttpd EC certificate
generation with the bundled px5g, the server-side 2FA gate through /ubus, the
createBackup/restoreBackup round trip and the Config Guard confirm path.
Not covered: kernel 4.9.206 specifics, interAptiv CPU, mtlk Wi-Fi, PPA, GSWIP, thermal sensors.
"""
import argparse
import base64
import functools
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vm  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Expected [KO] lines on the VM: platform differences only.
EXPECTED_KO = (re.compile(r"unexpected kernel"),)

failures = []


def check(cond, what):
    print(("  ok: " if cond else "  FAIL: ") + what, flush=True)
    if not cond:
        failures.append(what)
        if os.environ.get("GITHUB_ACTIONS"):  # job logs need a token; annotations are public
            print("::error title=router-vm::" + what.replace("\n", " ")[:900], flush=True)


def openssl_spki_pin(cert):
    form = "PEM" if cert.startswith(b"-----") else "DER"
    pub = subprocess.check_output(["openssl", "x509", "-inform", form, "-pubkey", "-noout"], input=cert)
    spki = subprocess.check_output(["openssl", "pkey", "-pubin", "-outform", "DER"], input=pub)
    return "sha256//" + base64.b64encode(hashlib.sha256(spki).digest()).decode("ascii")


def run_fleet_tls_scenario(router, fixed_pin):
    """The whole chain on real libcurl 7.66 + mbedtls 2.16: UI pin, pinned poll, mismatch, no leak.

    Keep each router.run() line under 1024 characters: the BusyBox console truncates longer ones."""
    def call(method, params="{}"):
        rc, out = router.run(f"ubus -t 40 call i29pro {method} '{params}'", timeout=60)
        try:
            return json.loads(out) if rc == 0 else {}
        except ValueError:
            return {"raw": out}

    fixture = "/tmp/pro/tests/fixtures/fleet-spki-cert.pem"
    rc, out = router.run(f"jsonfilter -s \"$(i29acme cert-info {fixture})\" -e @.spki_sha256", timeout=60)
    check(out.strip() == fixed_pin, "fixed certificate SPKI pin matches the OpenSSL reference")
    rc, token = router.run("cat /etc/i29pro_metrics.token")
    token = token.strip()
    rc, pin = router.run("jsonfilter -s \"$(i29acme cert-info)\" -e @.spki_sha256", timeout=60)
    pin = pin.strip()
    # Independent value, computed by OpenSSL on the host (uhttpd stores its own certificate as DER)
    rc, crt = router.run("hexdump -ve '1/1 \"%02x\"' /etc/uhttpd.crt")
    want = openssl_spki_pin(bytes.fromhex(crt.strip()))
    check(pin == want, f"SPKI pin of the running uhttpd = OpenSSL ({pin} / {want})")

    peer = '{"action":"add","name":"self","host":"192.168.1.1","port":443,"token":"%s"' % token
    check(call("manageFleetPeers", peer + "}").get("ok") is False, "a peer without a fingerprint is refused")
    # As stored by a version older than key pinning
    router.run("printf '[{\"id\":\"192.168.1.1:443\",\"name\":\"old\",\"host\":\"192.168.1.1\",\"port\":443,"
               "\"token\":\"%s\"}]' \"$(cat /etc/i29pro_metrics.token)\" > /etc/i29pro_fleet.json")
    res = (call("pollFleetPeers").get("peers") or [{}])[0]
    check(res.get("online") is False and res.get("error") == "pin_required", f"old peer without a fingerprint: not polled ({res})")

    call("manageFleetPeers", '{"action":"set_pin","id":"192.168.1.1:443","pin":"%s"}' % pin)
    # Watch every command line while polling: the token must never be in one.
    router.run("rm -f /tmp/argv.log; touch /tmp/argv.on; "
               "(while [ -e /tmp/argv.on ]; do cat /proc/[0-9]*/cmdline 2>/dev/null | tr '\\0' ' '; done > /tmp/argv.log) & true")
    res = (call("pollFleetPeers").get("peers") or [{}])[0]
    sync = call("manageNeighbors", '{"action":"sync_fleet"}')
    router.run("rm -f /tmp/argv.on; sleep 2")
    check(res.get("online") is True, f"right fingerprint: peer online ({res})")
    check(sync.get("ok") is True and sync.get("peers_polled") == 1, f"sync_fleet uses the same pinned fetch ({str(sync)[:200]})")
    rc, seen = router.run("grep -c 'peer-get' /tmp/argv.log; grep -cF \"$(cat /etc/i29pro_metrics.token)\" /tmp/argv.log; rm -f /tmp/argv.log")
    check(seen.split()[:1] != ["0"] and seen.split()[1:2] == ["0"], f"token never in a command line (peer-get seen / token seen: {seen.split()})")
    rc, left = router.run("ls /var/run/i29peer-token-* 2>/dev/null | wc -l")
    check(left.strip() == "0", "no token FIFO left by the poll")

    wrong = "sha256//" + "A" * 43 + "="
    call("manageFleetPeers", '{"action":"set_pin","id":"192.168.1.1:443","pin":"%s"}' % wrong)
    res = (call("pollFleetPeers").get("peers") or [{}])[0]
    check(res.get("online") is False and res.get("error") == "fingerprint_mismatch", f"other public key: offline, mismatch reported ({res})")
    call("manageFleetPeers", '{"action":"clear"}')


def make_payload(workdir, i29prod):
    """Tracked repository files (working-tree content, read-only git access) + the MIPS i29prod
    as pro/bin/i29prod, packed the way deploy_pro_stack.sh expects to find them."""
    files = subprocess.run(["git", "-C", REPO, "ls-files", "-z"], capture_output=True, check=True).stdout.split(b"\0")
    out = os.path.join(workdir, "payload.tar.gz")
    with tarfile.open(out, "w:gz") as dst:
        for rel in files:
            if not rel:
                continue
            rel = rel.decode()
            path = os.path.join(REPO, rel)
            if not os.path.lexists(path):
                continue
            ti = dst.gettarinfo(path, arcname="pro/" + rel)
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = "root"
            if ti.isfile():
                with open(path, "rb") as fh:
                    dst.addfile(ti, fh)
            else:
                dst.addfile(ti)
        ti = dst.gettarinfo(i29prod, arcname="pro/bin/i29prod")
        ti.mode, ti.uid, ti.gid = 0o755, 0, 0
        with open(i29prod, "rb") as fh:
            dst.addfile(ti, fh)
    return out


def serve(directory, port=8000):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=directory)
    httpd = http.server.ThreadingHTTPServer(("0.0.0.0", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--i29prod", required=True, help="MIPS32 BE i29prod binary (e.g. from the Docker builder image)")
    ap.add_argument("--cache", default=os.path.join(tempfile.gettempdir(), "i29-vm-cache"))
    ap.add_argument("--log", default=os.path.join(tempfile.gettempdir(), "i29-vm-console.log"))
    ap.add_argument("--expect-file", action="append", default=[],
                    help="path that must exist on the router after deployment (repeatable; e.g. a library of "
                         "the package set under test, see .github/workflows/build-ubus-stack.yml)")
    args = ap.parse_args()

    with open(os.path.join(REPO, "tests/fixtures/fleet-spki-cert.pem"), "rb") as fh:
        fixed_pin = openssl_spki_pin(fh.read())
    check(fixed_pin == "sha256//lX3Ag4IajQ7WsX/8rGkGZWvvkvK6LlvTjg8VacjeDmQ=",
          "fixed certificate matches the committed OpenSSL SPKI pin vector")

    work = tempfile.mkdtemp(prefix="i29vm_")
    make_payload(work, args.i29prod)
    httpd = serve(work)
    router = vm.RouterVM(vm.fetch_kernel(args.cache), log_path=args.log)
    try:
        print("=== boot OpenWrt 19.07.1 malta-be (MIPS32 BE) as an AP-mode router", flush=True)
        router.start()
        check(True, "booted, br-lan 192.168.1.1 up, rpcd + uhttpd running")

        print("=== reproduce the stock i29 environment", flush=True)
        # Stock ubusd listens on /var/run/ubus/ubus.sock (VERIFIED_FACTS); here it is the reverse.
        rc, out = router.run("mkdir -p /var/run/ubus && ln -s /var/run/ubus.sock /var/run/ubus/ubus.sock")
        check(rc == 0, "ubus socket reachable at the stock path /var/run/ubus/ubus.sock")
        # /rom libraries used by i29acme and px5g on the i29 (curl 7.66 + mbedtls 2.16)
        rc, out = router.run("opkg update >/dev/null 2>&1; opkg install libcurl libmbedtls ca-bundle >/dev/null 2>&1; "
                             "ls /usr/lib/libcurl.so.4 /usr/lib/libmbedcrypto.so.3 /usr/lib/libmbedx509.so.0", timeout=600)
        check(rc == 0, "OpenWrt 19.07 libcurl.so.4 / libmbedcrypto.so.3 / libmbedx509.so.0 installed")

        print("=== Path A deployment (deploy_pro_stack.sh --ap-mode --harden)", flush=True)
        rc, out = router.run("cd /tmp && uclient-fetch -q -O payload.tar.gz http://192.168.1.2:8000/payload.tar.gz "
                             "&& tar -xzf payload.tar.gz && ls /tmp/pro/bin/i29prod", timeout=300)
        check(rc == 0, "payload fetched (repository + MIPS i29prod)")
        # The VM runs from RAM without an overlay; the installer refuses to work without one.
        router.run("mkdir -p /overlay && mount -t tmpfs -o size=24m tmpfs /overlay && mkdir -p /overlay/upper")
        rc, out = router.run("sh /tmp/pro/tools/deploy_pro_stack.sh --ap-mode --harden > /tmp/deploy.log 2>&1; "
                             "rc=$?; if [ $rc -eq 0 ]; then tail -8 /tmp/deploy.log; else cat /tmp/deploy.log; fi; "
                             "[ $rc -eq 0 ]", timeout=900)
        print("    " + out.replace("\n", "\n    "), flush=True)
        check(rc == 0, "deploy_pro_stack.sh --ap-mode --harden exits 0")
        if rc != 0:
            _, diag = router.run("echo '--- iptables -S (filter)'; iptables -S | head -40; "
                                 "echo '--- fw3 / firewall processes'; ps w | grep -E 'fw3|firewall' | grep -v grep; "
                                 "echo '--- logread (firewall/hotplug)'; logread | grep -iE 'fw3|firewall|hotplug|ifup' | tail -25; "
                                 "echo '--- harden_pro.sh second run'; sh /tmp/pro/tools/harden_pro.sh >/tmp/h2.log 2>&1; "
                                 "echo rc=$?; grep -iE 'iptables|error' /tmp/h2.log | head", timeout=300)
            print("    " + diag.replace("\n", "\n    "), flush=True)
        rc, _ = router.run("ls -l /var/run/ubus.sock | grep -q '^s'")
        check(rc == 0, "deploy kept the real ubus socket (no symlink clobbering)")
        # Race seen in CI: a firewall reload running while harden_pro.sh installs its chain
        # (xtables lock held / chains flushed) made the first `iptables -N` fail silently.
        rc, out = router.run("(for i in 1 2 3 4 5 6; do /etc/init.d/firewall restart >/dev/null 2>&1; done) & "
                             "sh /tmp/pro/tools/harden_pro.sh > /tmp/harden_race.log 2>&1; rc=$?; wait; "
                             "grep -E 'ERR|iptables' /tmp/harden_race.log | head -5; "
                             "iptables -S i29_ratelimit | grep -q i29_web_lan_only && "
                             "iptables -S input_rule | grep -q i29_ratelimit && [ $rc -eq 0 ]", timeout=600)
        if out.strip():
            print("    " + out.replace("\n", "\n    "), flush=True)
        check(rc == 0, "harden_pro.sh survives concurrent firewall restarts (rules in place)")
        router.run("sleep 15")

        print("=== verify_on_device.sh with 2FA enabled", flush=True)
        router.run("echo GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ > /etc/i29pro_totp.secret && chmod 600 /etc/i29pro_totp.secret")
        rc, report = router.run("sh /tmp/pro/tools/verify_on_device.sh", timeout=300)
        print("    " + report.replace("\n", "\n    "), flush=True)
        kos = [l for l in report.splitlines() if l.startswith("[KO]")]
        unexpected = [l for l in kos if not any(p.search(l) for p in EXPECTED_KO)]
        check(not unexpected, "no unexpected [KO] (only platform differences): " + "; ".join(unexpected))
        for needle in ("i29prod >= 2.6.0", "i29acme 1.1.2","i29acme starts", "HTTPS served on :443",
                       "ARP sniffer bound to br-lan", "DHCP sniffer bound to br-lan",
                       "refused admin calls (TOTP_REQUIRED)", "client-supplied ubus_rpc_session is rejected","SSH accepted only from br-lan",
                       "web UI accepted only from br-lan", "BusyBox tar listing format understood"):
            check(any(needle in l and l.startswith("[OK]") for l in report.splitlines()), "report: " + needle)
        # iperf3 and dnsmasq are optional since 2026-12-16 (packages/optional/, deploy --with-optional):
        # a default deployment leaves them out, and the back end says so instead of failing silently.
        check(any(l.startswith("[SKIP]") and "iperf3 not installed" in l for l in report.splitlines()),
              "report: iperf3 left out by default")
        rc, out = router.run("[ ! -e /usr/sbin/dnsmasq ] && ubus call i29pro startIperf3")
        check(rc == 0 and "not installed" in out, "startIperf3 explains that iperf3 is not installed")

        print("=== fleet polling: peer identified by its pinned public key (the router polls itself)", flush=True)
        run_fleet_tls_scenario(router, fixed_pin)

        print("=== web UIs over HTTPS (EC certificate generated by the bundled px5g on MIPS)", flush=True)
        rc, out = router.run("uclient-fetch -q --no-check-certificate -O - https://127.0.0.1/pro/ | grep -c 'i18n.js'")
        check(rc == 0, "/pro/ served by uhttpd over HTTPS")

        print("=== web stack: LuCI Lua CGI, rpcd plugins, cgi-io", flush=True)
        for path in args.expect_file:
            rc, _ = router.run(f"[ -e '{path}' ]")
            check(rc == 0, f"deployed: {path}")
        # LuCI 22.03 answers the login page with "403 Forbidden" + X-LuCI-Login-Required, and
        # uclient-fetch drops the body of a 403: check the page through the CGI itself, and the
        # 403 login challenge through uhttpd over HTTPS.
        rc, out = router.run("REQUEST_METHOD=GET SCRIPT_NAME=/cgi-bin/luci PATH_INFO=/ REQUEST_URI=/cgi-bin/luci/ "
                             "SERVER_PROTOCOL=HTTP/1.1 HTTP_HOST=127.0.0.1 SERVER_PORT=443 REMOTE_ADDR=127.0.0.1 "
                             "/www/cgi-bin/luci > /tmp/luci.out 2>&1; "
                             "grep -q 'X-LuCI-Login-Required: yes' /tmp/luci.out && grep -q luci_password /tmp/luci.out", timeout=180)
        check(rc == 0, "LuCI login page rendered by the Lua CGI (ubus, uci, jsonc, nixio, theme)")
        if rc != 0:
            _, diag = router.run("head -c 1500 /tmp/luci.out")
            print("    " + diag.replace("\n", "\n    "), flush=True)
        rc, out = router.run("uclient-fetch --no-check-certificate -O /dev/null https://127.0.0.1/cgi-bin/luci/ 2>&1 | grep -q 'HTTP error 403'")
        check(rc == 0, "uhttpd runs the LuCI CGI over HTTPS (403 login challenge)")
        rc, _ = router.run("ubus call luci-rpc getNetworkDevices | grep -q '\"br-lan\"'")
        check(rc == 0, "rpcd-mod-luci: luci-rpc getNetworkDevices sees br-lan (netlink)")
        rc, _ = router.run("ubus call file list '{\"path\":\"/etc\"}' | grep -q '\"config\"'")
        check(rc == 0, "rpcd-mod-file lists /etc")
        rc, _ = router.run("ubus call uci get '{\"config\":\"system\"}' | grep -q '\"system\"'")
        check(rc == 0, "rpcd uci reads /etc/config/system")
        rc, _ = router.run("ubus list iwinfo >/dev/null")
        check(rc == 0, "rpcd-mod-iwinfo registered")
        rc, out = router.run("REQUEST_METHOD=GET /www/cgi-bin/cgi-download </dev/null | head -1")
        check(rc == 0 and "Status: 40" in out, "cgi-io answers and refuses a request without session: " + out.strip())

        print("=== createBackup -> restoreBackup round trip + Config Guard confirm", flush=True)
        rc, out = router.run(
            "B=$(ubus call i29pro createBackup | jsonfilter -e @.b64); "
            "if [ -n \"$B\" ]; then ubus call i29pro restoreBackup \"{\\\"b64\\\":\\\"$B\\\"}\"; else false; fi",
            timeout=180)
        check(rc == 0 and '"ok": true' in out, "restoreBackup accepts a createBackup archive: " + out[-160:].replace("\n", " "))
        rc, out = router.run("[ -f /etc/i29_rollback/armed ] && ubus call i29pro configGuard '{\"action\":\"confirm\"}' "
                             "&& [ ! -e /etc/i29_rollback ]")
        check(rc == 0, "Config Guard armed by the restore, then confirmed and cleared")

        print("=== i29prod sniffers re-bind after `network restart`", flush=True)
        rc, old_idx = router.run("cat /sys/class/net/br-lan/ifindex")
        router.run("/etc/init.d/network restart; sleep 45", timeout=180)
        rc, new_idx = router.run("cat /sys/class/net/br-lan/ifindex")
        rc, packet = router.run("cat /proc/net/packet")
        bound = [l.split() for l in packet.splitlines()[1:] if len(l.split()) >= 5]
        check(any(f[3].upper() == "0806" and f[4] == new_idx.strip() for f in bound),
              f"ARP sniffer on the new br-lan ifindex {new_idx.strip()} (was {old_idx.strip()})")
        check(any(f[3].upper() == "0800" and f[4] == new_idx.strip() for f in bound),
              f"DHCP sniffer on the new br-lan ifindex {new_idx.strip()}")
    finally:
        router.stop()
        httpd.shutdown()
        shutil.rmtree(work, ignore_errors=True)

    if failures:
        print(f"Virtual router test FAILED ({len(failures)}): " + " | ".join(failures))
        sys.exit(1)
    print("Virtual router test PASSED")


if __name__ == "__main__":
    main()
