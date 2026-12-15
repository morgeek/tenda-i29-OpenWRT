#!/usr/bin/env python3
"""Upgrade of a router that runs `main` to this branch, on the virtual router (QEMU MIPS32 BE).

Usage (Linux with qemu-system-mips, git and an OpenSSH client, network access):
    python3 tests/vm/router_upgrade_test.py --i29prod /path/to/mips/i29prod [--cache DIR]

`main` is the only version proven on the real i29, so this is the upgrade that matters. The test
installs it, customises it like an administrator would, kills a first upgrade half way (power cut
or lost session), finishes it, and checks from OUTSIDE the router that SSH never stopped
answering and that the settings are untouched.
Not covered: what router_vm_test.py does not cover either, the JFFS2 flash, and a reboot (the VM
runs from RAM). The /overlay backup and restore are tested on a real overlayfs by
tests/integration/overlay_guard_it.sh.
"""
import argparse
import gzip
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vm  # noqa: E402
import router_vm_test as base  # noqa: E402
from router_vm_test import check  # noqa: E402

OLD_COMMIT = "7d5ce9075a699f2521bc0616621121b38e78f305"  # main on 2026-12-15
OLD_I29PROD_URL = "https://github.com/morgeek/tenda-i29-OpenWRT/releases/download/v4.2.0/i29prod"
OLD_I29PROD_SHA256 = "d3cedbf8e89a67bfe5edf5fa9bafde1d2a07622634b74628395c76022bbae113"
SSH_PORT = 2222


def make_old_payload(work, cache):
    """The tree of `main` + the released i29prod 2.5.0, as old/ in a tarball."""
    path = os.path.join(cache, "i29prod-2.5.0")
    if not os.path.isfile(path):
        os.makedirs(cache, exist_ok=True)
        urllib.request.urlretrieve(OLD_I29PROD_URL, path + ".part")
        os.replace(path + ".part", path)
    binary = open(path, "rb").read()
    if hashlib.sha256(binary).hexdigest() != OLD_I29PROD_SHA256:
        raise SystemExit("i29prod 2.5.0: SHA-256 mismatch")
    raw = subprocess.run(["git", "-C", base.REPO, "-c", "core.autocrlf=false", "archive", "--prefix=old/", OLD_COMMIT],
                         capture_output=True, check=True).stdout
    buf = io.BytesIO(raw)
    with tarfile.open(fileobj=buf, mode="a") as tf:
        ti = tarfile.TarInfo("old/bin/i29prod")
        ti.size, ti.mode = len(binary), 0o755
        tf.addfile(ti, io.BytesIO(binary))
    with gzip.open(os.path.join(work, "old.tar.gz"), "wb") as fh:
        fh.write(buf.getvalue())


def ssh(key, command="echo alive"):
    """Real key-only login from the LAN side."""
    res = subprocess.run(
        ["ssh", "-p", str(SSH_PORT), "-i", key, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no",
         "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=20",
         "root@127.0.0.1", command], capture_output=True, text=True, timeout=90)
    return res.returncode == 0, (res.stdout + res.stderr).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--i29prod", required=True, help="MIPS32 BE i29prod built from this branch")
    ap.add_argument("--cache", default=os.path.join(tempfile.gettempdir(), "i29-vm-cache"))
    ap.add_argument("--log", default=os.path.join(tempfile.gettempdir(), "i29-vm-upgrade-console.log"))
    args = ap.parse_args()

    work = tempfile.mkdtemp(prefix="i29up_")
    keydir = tempfile.mkdtemp(prefix="i29key_")  # not in `work`: that directory is served over HTTP
    key = os.path.join(keydir, "id_ed25519")
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)
    pub = open(key + ".pub").read().strip()
    base.make_payload(work, args.i29prod)
    make_old_payload(work, args.cache)
    httpd = base.serve(work)
    router = vm.RouterVM(vm.fetch_kernel(args.cache), log_path=args.log, hostfwd={SSH_PORT: 22})

    def deploy(tree, flags, timeout=900):
        rc, out = router.run(f"sh /tmp/{tree}/tools/deploy_pro_stack.sh {flags} > /tmp/deploy.log 2>&1; rc=$?; "
                             "tail -25 /tmp/deploy.log; [ $rc -eq 0 ] || echo DEPLOY_RC=$rc; [ $rc -eq 0 ]", timeout=timeout)
        m = re.search(r"DEPLOY_RC=(\d+)", out)
        return (int(m.group(1)) if m else rc), out

    def script(text, timeout=120):
        """Multi-line step sent as a file: the router's console truncates lines above ~512 bytes."""
        with open(os.path.join(work, "step.sh"), "w", newline="\n") as fh:
            fh.write(text)
        return router.run("uclient-fetch -q -O /tmp/step.sh http://192.168.1.2:8000/step.sh && sh /tmp/step.sh", timeout=timeout)

    def show(text):
        print("    " + text.replace("\n", "\n    "), flush=True)

    try:
        print("=== boot + stock-like environment", flush=True)
        router.start()
        # Stock ubusd listens on /var/run/ubus/ubus.sock and nothing else exists: a renamed socket
        # stays connected. The compat link is what the old deploy creates.
        router.run("mkdir -p /var/run/ubus && mv /var/run/ubus.sock /var/run/ubus/ubus.sock && "
                   "ln -s /var/run/ubus/ubus.sock /var/run/ubus.sock; touch /etc/crontabs/root")
        router.run("mkdir -p /overlay && mount -t tmpfs -o size=24m tmpfs /overlay && mkdir -p /overlay/upper/etc && "
                   "echo x > /overlay/upper/etc/marker")
        rc, _ = router.run("ubus list >/dev/null")
        check(rc == 0, "ubus reachable at the stock path")
        rc, _ = router.run("opkg update >/dev/null 2>&1; opkg install libcurl libmbedtls ca-bundle >/dev/null 2>&1; "
                           "ls /usr/lib/libcurl.so.4 /usr/lib/libmbedcrypto.so.3 /usr/lib/libmbedx509.so.0", timeout=600)
        check(rc == 0, "stock-like libcurl / mbedtls installed")
        rc, _ = router.run("cd /tmp && for a in old payload; do uclient-fetch -q -O - http://192.168.1.2:8000/$a.tar.gz "
                           "> /tmp/$a.tgz && tar -xzf /tmp/$a.tgz && rm -f /tmp/$a.tgz; done; "
                           "ls /tmp/old/bin/i29prod /tmp/pro/bin/i29prod", timeout=400)
        check(rc == 0, "both versions fetched")

        print(f"=== install main ({OLD_COMMIT[:7]}), the version running on the real router", flush=True)
        rc, out = deploy("old", "--ap-mode --debloat --port80 --harden")
        for _ in range(4):
            if rc == 0:
                break
            # Known defect of main, fixed in this branch: harden_pro.sh stops when the firewall
            # reloads at the same time. Run it again, like an administrator would.
            print("    main: harden_pro.sh lost the race with a firewall reload, running it again", flush=True)
            router.run("sleep 20")
            rc, out = router.run("sh /tmp/old/tools/harden_pro.sh > /tmp/h.log 2>&1; rc=$?; tail -5 /tmp/h.log; [ $rc -eq 0 ]", timeout=300)
        if rc:
            show(out)
        check(rc == 0, "main deployed and hardened")
        _, out = router.run("ubus call i29prod getStats | jsonfilter -e @.version")
        check("2.5.0" in out, f"i29prod 2.5.0 running ({out.strip()[-20:]})")

        print("=== administrator settings", flush=True)
        rc, out = script(f"""set -e
mkdir -p /etc/dropbear
echo '{pub}' > /etc/dropbear/authorized_keys
chmod 600 /etc/dropbear/authorized_keys
uci set dropbear.@dropbear[0].PasswordAuth='off'
uci set dropbear.@dropbear[0].RootPasswordAuth='off'
uci commit dropbear
uci set system.@system[0].hostname='i29-salon'
uci commit system
uci set network.lan.mtu='1492'
uci commit network
echo '# my rule' >> /etc/firewall.user
echo '7 3 * * * /root/my-job.sh' >> /etc/crontabs/root
/etc/init.d/dropbear restart
sleep 3
""")
        check(rc == 0, "settings applied" + (": " + out[-200:] if rc else ""))
        alive, out = ssh(key)
        check(alive, "SSH key login from the LAN works before the upgrade: " + out[-120:])
        keep = "/etc/config/dropbear /etc/config/system /etc/config/network /etc/config/wireless /etc/shadow /etc/dropbear/*"
        _, before = router.run(f"md5sum {keep} 2>/dev/null")
        _, out = router.run("ls -i /usr/sbin/dropbear; md5sum /usr/sbin/dropbear")
        sshd_main = out
        _, ports = router.run("uci get uhttpd.main.listen_http")

        print("=== the gate", flush=True)
        rc, out = deploy("pro", "--ap-mode --harden --check")
        show(out)
        check(rc == 0, "--check passes")
        rc, out = deploy("pro", "--ap-mode --harden")
        check(rc == 3 and "nothing was installed" in out, f"the upgrade stops until a backup is saved (exit {rc})")
        _, out = router.run("ubus call i29prod getStats | jsonfilter -e @.version")
        check("2.5.0" in out, "still running the old version")
        _, out = router.run("sha256sum /tmp/i29-overlay-backup.tar.gz")
        sha = re.search(r"[0-9a-f]{64}", out).group(0)
        flags = f"--ap-mode --harden --backup-saved {sha}"

        print("=== upgrade killed half way, at three different moments", flush=True)
        for marker in ("libubus20251202", "uhttpd_", "=== 4. "):
            rc, out = script(f"""rm -f /tmp/cut.log
sh /tmp/pro/tools/deploy_pro_stack.sh {flags} > /tmp/cut.log 2>&1 &
i=0
while ! grep -q '{marker}' /tmp/cut.log 2>/dev/null && [ $i -lt 400 ]; do sleep 1; i=$((i + 1)); done
for p in $(ps w | grep -E 'deploy_pro_stack|install_ipk' | grep -v grep | awk '{{print $1}}'); do kill -9 $p; done
sleep 2
grep -q '{marker}' /tmp/cut.log || echo NEVER_REACHED
grep -q 'Deployment complete' /tmp/cut.log && echo TOO_LATE
tail -1 /tmp/cut.log
""", timeout=500)
            check("TOO_LATE" not in out and "NEVER_REACHED" not in out, f"killed at '{marker}': " + out.strip().splitlines()[-1][:90])
            alive, out = ssh(key)
            check(alive, "SSH still answers after the cut: " + out[-120:])
            # New SSH server process from the files as they are now, as after a power cut
            router.run("/etc/init.d/dropbear restart; sleep 3")
            alive, out = ssh(key)
            check(alive, "SSH restarts from what is on the flash: " + out[-120:])
            time.sleep(25)  # SSH rate limit of harden_pro.sh: 6 per minute

        print("=== finish the upgrade", flush=True)
        _, inode = router.run("ls -i /usr/sbin/dropbear; pidof dropbear")
        rc, out = deploy("pro", flags)
        show(out)
        check(rc == 0, "the same command finishes the interrupted upgrade")
        router.run("sleep 15")
        alive, out = ssh(key)
        check(alive, "SSH key login works after the upgrade: " + out[-120:])
        _, after = router.run(f"md5sum {keep} 2>/dev/null")
        changed = sorted(set(before.splitlines()) ^ set(after.splitlines()))
        check(not changed, "SSH, system, network, Wi-Fi settings, password and host keys untouched: " + "; ".join(changed)[:300])
        _, inode2 = router.run("ls -i /usr/sbin/dropbear; pidof dropbear")
        check(inode == inode2, "SSH server not restarted by the upgrade")
        _, out = router.run("ls -i /usr/sbin/dropbear; md5sum /usr/sbin/dropbear")
        check(out == sshd_main, "SSH server file never rewritten, still the one installed by main")
        _, out = router.run("uci get uhttpd.main.listen_http")
        check(out == ports, f"web port kept without --port80 ({out.strip()})")
        rc, _ = router.run("grep -q '# my rule' /etc/firewall.user && grep -q my-job.sh /etc/crontabs/root")
        check(rc == 0, "custom firewall rule and cron job kept")
        rc, out = router.run("find / -xdev -name '*.i29new' 2>/dev/null; ls -d /tmp/i29_ipk.* 2>/dev/null")
        check("i29new" not in out, "no partial file left behind: " + out.strip()[:200])

        print("=== services after the upgrade", flush=True)
        router.run("echo GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ > /etc/i29pro_totp.secret && chmod 600 /etc/i29pro_totp.secret")
        _, report = router.run("sh /tmp/pro/tools/verify_on_device.sh", timeout=300)
        kos = [l for l in report.splitlines() if l.startswith("[KO]") and not any(p.search(l) for p in base.EXPECTED_KO)]
        if kos:
            show(report)
        check(not kos, "verify_on_device.sh: no unexpected [KO] " + "; ".join(kos))
        check("i29prod >= 2.6.0" in report and "i29acme 1.1.2" in report, "new versions running")
        rc, _ = router.run("uclient-fetch -q --no-check-certificate -O - https://127.0.0.1/pro/ | grep -q i18n.js")
        check(rc == 0, "/pro/ served over HTTPS")
        rc, _ = router.run("uclient-fetch --no-check-certificate -O /dev/null https://127.0.0.1/cgi-bin/luci/ 2>&1 | grep -q 'HTTP error 403'")
        check(rc == 0, "LuCI answers (login page)")
        for svc in ("dropbear", "rpcd", "uhttpd", "i29prod"):
            rc, _ = router.run(f"ls /etc/rc.d/S*{svc} >/dev/null 2>&1")
            check(rc == 0, f"{svc} starts at boot")
    finally:
        router.stop()
        httpd.shutdown()
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(keydir, ignore_errors=True)

    if base.failures:
        print(f"Upgrade test FAILED ({len(base.failures)}): " + " | ".join(base.failures))
        sys.exit(1)
    print("Upgrade test PASSED")


if __name__ == "__main__":
    main()
