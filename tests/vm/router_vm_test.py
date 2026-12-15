#!/usr/bin/env python3
"""Path A on a virtual router: deploy and verify the i29 Pro stack on OpenWrt 19.07.1 malta-be.

Usage (Linux with qemu-system-mips, network access for the kernel image and opkg):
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
import http.server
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


def openssl_spki_pin(cert_path):
    with open(cert_path, "rb") as fh:
        cert = fh.read()
    pub = subprocess.check_output(["openssl", "x509", "-pubkey", "-noout"], input=cert)
    spki = subprocess.check_output(["openssl", "pkey", "-pubin", "-outform", "DER"], input=pub)
    digest = subprocess.check_output(["openssl", "dgst", "-sha256", "-binary"], input=spki)
    return "sha256//" + base64.b64encode(digest).decode("ascii")


def run_fleet_tls_scenario(router, fixed_pin):
    fixture = "/tmp/pro/tests/fixtures/fleet-spki-cert.pem"
    rc, out = router.run(f"/usr/sbin/i29acme cert-info {fixture}")
    fixed_reported = re.search(r'"spki_sha256":"([^"]+)"', out)
    check(rc == 0 and fixed_reported and fixed_reported.group(1) == fixed_pin,
          "fixed certificate SPKI pin matches the OpenSSL public-key DER + SHA-256 reference")

    print("=== T14 fleet TLS pin + stdin token scenario", flush=True)
    backup_cmd = (
        "mkdir -p /tmp/i29-t14 && cp /etc/i29pro_metrics.token /tmp/i29-t14/metrics.token && "
        "cp /www/cgi-bin/status.json /tmp/i29-t14/status.json && "
        "if [ -e /etc/i29pro_fleet.json ]; then cp /etc/i29pro_fleet.json /tmp/i29-t14/fleet.json && "
        "touch /tmp/i29-t14/had-fleet; else rm -f /tmp/i29-t14/had-fleet; fi"
    )
    rc, out = router.run(backup_cmd)
    check(rc == 0, "saved VM token, fleet config, and status CGI before T14 scenario")
    if rc != 0:
        return
    try:
        rc, cert_out = router.run("/usr/sbin/i29acme cert-info /etc/uhttpd.crt")
        pin_match = re.search(r'"spki_sha256":"([^"]+)"', cert_out)
        check(rc == 0 and pin_match is not None, "i29acme returns the active uhttpd SPKI pin")
        if not pin_match:
            return
        pin = pin_match.group(1)
        cgi = """cat > /www/cgi-bin/status.json <<'I29T14CGI'
#!/bin/sh
sleep 1
expected=$(cat /etc/i29pro_metrics.token)
if [ "${HTTP_AUTHORIZATION:-}" != "Bearer $expected" ]; then
  printf 'Status: 401 Unauthorized\\r\\nContent-Type: application/json\\r\\n\\r\\n{"error":"unauthorized"}\\n'
  exit 0
fi
printf 'Content-Type: application/json\\r\\nCache-Control: no-store\\r\\n\\r\\n{"radios":[{"band":"5 GHz","channel":36,"bssid":"02:00:00:00:00:01","ssid":"Fleet VM"}],"thermal":{"temp_c":42},"system":{"cpu_pct":11},"stations":[]}\\n'
I29T14CGI
chmod 755 /www/cgi-bin/status.json && printf '%s\\n' FleetTokenForVm_12345 > /etc/i29pro_metrics.token && chmod 600 /etc/i29pro_metrics.token
"""
        rc, out = router.run(cgi)
        check(rc == 0, "installed a local authenticated JSON test endpoint")
        if rc != 0:
            return
        wrong_pin = "sha256//AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
        configure = (
            "unset TOKEN PIN; TOKEN=$(cat /etc/i29pro_metrics.token); "
            f"PIN=$(/usr/sbin/i29acme cert-info /etc/uhttpd.crt | jsonfilter -e '@.spki_sha256'); "
            "printf '[{\\\"id\\\":\\\"192.168.1.1:443\\\",\\\"name\\\":\\\"VM peer\\\","
            "\\\"host\\\":\\\"192.168.1.1\\\",\\\"port\\\":443,\\\"token\\\":\\\"%s\\\","
            "\\\"pin\\\":\\\"%s\\\"}]\\n' \"$TOKEN\" \"$PIN\" > /etc/i29pro_fleet.json; chmod 600 /etc/i29pro_fleet.json; "
            ": > /tmp/i29-t14/ps.txt; (ubus call i29pro pollFleetPeers > /tmp/i29-t14/poll-ok.json) & poll_pid=$!; "
            "i=0; while kill -0 \"$poll_pid\" 2>/dev/null && [ \"$i\" -lt 100 ]; do ps w >> /tmp/i29-t14/ps.txt; i=$((i+1)); done; wait \"$poll_pid\"; "
            "cat /tmp/i29-t14/poll-ok.json"
        )
        rc, poll_out = router.run(configure, timeout=15)
        check(rc == 0 and '"online":true' in poll_out and '"ch5":"36"' in poll_out,
              "router VM polls its own self-signed uhttpd successfully with the correct SPKI pin")
        rc, ps_out = router.run("cat /tmp/i29-t14/ps.txt")
        check(rc == 0 and "i29acme peer-get" in ps_out and "FleetTokenForVm_12345" not in ps_out,
              "ps w sees the peer-get process during polling but never its Bearer token")

        wrong = (
            "unset TOKEN; TOKEN=$(cat /etc/i29pro_metrics.token); "
            "printf '[{\\\"id\\\":\\\"192.168.1.1:443\\\",\\\"name\\\":\\\"VM peer\\\","
            "\\\"host\\\":\\\"192.168.1.1\\\",\\\"port\\\":443,\\\"token\\\":\\\"%s\\\","
            f"\\\"pin\\\":\\\"{wrong_pin}\\\"}}]\\n' \"$TOKEN\" > /etc/i29pro_fleet.json; "
            "ubus call i29pro pollFleetPeers"
        )
        rc, wrong_out = router.run(wrong, timeout=15)
        check(rc == 0 and '"online":false' in wrong_out and '"error":"fingerprint_mismatch"' in wrong_out,
              "wrong SPKI pin is reported offline as fingerprint_mismatch")
        rc, sync_out = router.run("ubus call i29pro manageNeighbors '{\"action\":\"sync_fleet\"}'", timeout=15)
        check(rc == 0 and '"peers_polled":1' in sync_out and '"added":0' in sync_out,
              "sync_fleet uses the same pinned client and adds no peer with a wrong pin")
    finally:
        restore = (
            "cp /tmp/i29-t14/metrics.token /etc/i29pro_metrics.token && "
            "cp /tmp/i29-t14/status.json /www/cgi-bin/status.json && "
            "if [ -e /tmp/i29-t14/had-fleet ]; then cp /tmp/i29-t14/fleet.json /etc/i29pro_fleet.json; "
            "else rm -f /etc/i29pro_fleet.json; fi; rm -rf /tmp/i29-t14"
        )
        router.run(restore)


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

    fixed_pin = openssl_spki_pin(os.path.join(REPO, "tests/fixtures/fleet-spki-cert.pem"))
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
                       "web UI accepted only from br-lan", "BusyBox tar listing format understood",
                       "iperf3 supports --idle-timeout"):
            check(any(needle in l and l.startswith("[OK]") for l in report.splitlines()), "report: " + needle)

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
