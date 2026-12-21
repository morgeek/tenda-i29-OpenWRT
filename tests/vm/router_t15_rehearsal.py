#!/usr/bin/env python3
"""Rehearsal of docs/history/HARDWARE_SESSION_T15.md: install in flash, reboot, and the way back.

Usage (Linux with qemu-system-mips, git and an OpenSSH client, network access):
    python3 tests/vm/router_t15_rehearsal.py --i29prod /path/to/mips/i29prod [--cache DIR]

Unlike router_upgrade_test.py, this virtual router has a flash: /overlay is a JFFS2 of 3 MiB on simulated NOR, as on
the i29, with the real overlayfs root of OpenWrt on top. So the free space is the real one, and reboots are real: the
boot scripts run from what the install left. `main` is installed first, then the runbook is followed step by step, over
one shared SSH connection as it asks.
Not covered: the Tenda system below /overlay (OpenWrt 19.07.1 stands in for it), the i29 kernel, Wi-Fi, and a power cut.
"""
import argparse
import gzip
import io
import os
import re
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import router_upgrade_test as up  # noqa: E402
import router_vm_test as base  # noqa: E402
import vm  # noqa: E402
from router_vm_test import check  # noqa: E402

MIB = 1 << 20
PKGS = "https://downloads.openwrt.org/releases/19.07.1/packages/mips_24kc/%s/"
# Files that the Tenda system has and OpenWrt's initramfs lacks; they must not take room in /overlay.
ROM_PACKAGES = (("base", "libcurl"), ("base", "libmbedtls"), ("base", "ca-bundle"))
# First program of the virtual router: what `mount_root` does on the i29, from flash partition 1.
BOOT = r"""
mount -t proc proc /proc; mount -t tmpfs t /mnt; mkdir /mnt/rom /mnt/flash /mnt/root
for d in bin dev etc lib root sbin usr www; do cp -a /$d /mnt/rom/; done
cd /mnt/rom; mkdir proc sys tmp overlay rom mnt var 2>/dev/null; rm -rf var; ln -s tmp var
dd if=/t bs=64k skip=9 count=7 2>/dev/null | head -c @SIZE@ | tar -xz -C /mnt/rom
mv sbin/ubusd sbin/ubusd.real
printf '#!/bin/sh\nmkdir -p /var/run/ubus\nln -sf ubus/ubus.sock /var/run/ubus.sock\nexec /sbin/ubusd.real -s /var/run/ubus/ubus.sock\n' > sbin/ubusd; chmod 755 sbin/ubusd
cd /; mknod /mnt/m b 31 1; mount -t jffs2 /mnt/m /mnt/flash; mkdir -p /mnt/flash/upper /mnt/flash/work
mount -t overlay overlay -o lowerdir=/mnt/rom,upperdir=/mnt/flash/upper,workdir=/mnt/flash/work /mnt/root
mount -o bind /mnt/rom /mnt/root/rom; mount -o move /mnt/flash /mnt/root/overlay; umount /proc
export INITRAMFS=1
exec switch_root /mnt/root /sbin/init
"""
SOCK = "/tmp/i29-t15.sock"
PORT = 2223


def rom_archive(cache):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as dst:
        for feed, name in ROM_PACKAGES:
            path = os.path.join(cache, name + ".ipk")
            if not os.path.isfile(path):
                index = urllib.request.urlopen(PKGS % feed + "Packages", timeout=60).read().decode()
                entry = next(e for e in index.split("\n\n") if e.startswith("Package: " + name) and re.search(r"^Package: %s[0-9.]*$" % re.escape(name), e, re.M))
                urllib.request.urlretrieve(PKGS % feed + re.search(r"^Filename: (.*)$", entry, re.M).group(1), path + ".part")
                os.replace(path + ".part", path)
            with tarfile.open(path, "r:*") as ipk, tarfile.open(fileobj=ipk.extractfile("./data.tar.gz"), mode="r:gz") as data:
                for m in data.getmembers():
                    dst.addfile(m, data.extractfile(m) if m.isfile() else None)
    return gzip.compress(buf.getvalue(), 9)


def patched_kernel(path, work):
    """OpenWrt's malta kernel describes a 2.875 MiB data partition; make it the 3 MiB of the i29."""
    data = open(path, "rb").read()
    at = data.find(struct.pack(">II", 0x100000, 0x2e0000), data.index(b"User FS\0"))
    if not 0 < at - data.index(b"User FS\0") < 64:
        raise SystemExit("flash partition not found in the kernel")
    out = os.path.join(work, "kernel.elf")
    with open(out, "wb") as fh:
        fh.write(data[:at] + struct.pack(">II", 0x100000, 0x300000) + data[at + 8:])
    return out


class Router(vm.RouterVM):
    def __init__(self, kernel, flash, log):
        super().__init__(kernel, log_path=log, hostfwd={PORT: 22},
                         append='console=ttyS0 rdinit=/bin/sh -- -c "mknod /t c 90 0;dd if=/t of=/s bs=64k skip=8 count=1;. /s"',
                         extra_args=["-drive", "if=pflash,format=raw,file=" + flash, "-no-reboot"])

    def rebooted(self, timeout=120):
        """Wait for the kernel's last word, then start the board again on the same flash (QEMU's malta halts here)."""
        try:
            self._wait_for(re.compile(rb"reboot: Restarting system"), timeout)
        except TimeoutError:
            return False
        self.proc.kill()
        self.proc.wait()
        self.sock.close()
        self.buf = b""
        self.start(configure=False)
        return True


def ssh(key, command, check_rc=False, timeout=900):
    """Every command of the runbook goes through one shared connection."""
    r = subprocess.run(["ssh", "-S", SOCK, "-p", str(PORT), "root@127.0.0.1", command], capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def connect(key):
    subprocess.run(["ssh", "-S", SOCK, "-O", "exit", "root@127.0.0.1"], capture_output=True)
    for _ in range(8):
        r = subprocess.run(["ssh", "-M", "-S", SOCK, "-fN", "-p", str(PORT), "-i", key, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
                            "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=20", "root@127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if r.returncode == 0:
            return True
        time.sleep(15)
    return False


def copy(src, dst):
    return subprocess.run(["scp", "-O", "-q", "-o", "ControlPath=" + SOCK, "-P", str(PORT), src, dst], capture_output=True, text=True).returncode == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--i29prod", required=True)
    ap.add_argument("--cache", default=os.path.join(tempfile.gettempdir(), "i29-vm-cache"))
    ap.add_argument("--log", default=os.path.join(tempfile.gettempdir(), "i29-t15-console.log"))
    args = ap.parse_args()
    work, priv = tempfile.mkdtemp(prefix="i29t15_"), tempfile.mkdtemp(prefix="i29key_")
    key, flash = os.path.join(priv, "id"), os.path.join(priv, "flash")
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)
    base.make_payload(work, args.i29prod)
    up.make_old_payload(work, args.cache)
    rom = rom_archive(args.cache)
    if len(rom) > 448 << 10:
        raise SystemExit("ROM files too large for the first MiB of the flash")
    with open(flash, "wb") as fh:                          # 512 KiB: first program, 576 KiB: ROM files, 1 MiB: /overlay
        fh.write(((b"\xff" * (512 << 10) + BOOT.replace("@SIZE@", str(len(rom))).encode()).ljust(576 << 10, b"\xff") + rom).ljust(4 * MIB, b"\xff"))
    httpd = base.serve(work)
    r = Router(patched_kernel(vm.fetch_kernel(args.cache), work), flash, args.log)

    def show(text):
        print("    " + text.replace("\n", "\n    "), flush=True)

    def space():
        _, out = r.run("df -k /overlay | tail -1")
        f = out.split()
        return int(f[1]), int(f[2]), int(f[3])

    def verify(title, expect_new=True):
        rc, rep = ssh(key, "sh /tmp/pro/tools/verify_on_device.sh --no-probe")
        kos = [l for l in rep.splitlines() if l.startswith("[KO]") and not any(p.search(l) for p in base.EXPECTED_KO)]
        check(not kos and "[OK]" in rep, title + ": verify_on_device.sh, no [KO] " + "; ".join(kos)[:400])
        return rep

    def version():
        return r.run("ubus call i29prod getStats | jsonfilter -e @.version")[1].strip()

    try:
        print("=== the router as it is today: main installed in /overlay (JFFS2, 3 MiB)", flush=True)
        r.start()
        _, out = r.run("mount | grep -E ' on (/|/overlay) '")
        check("overlay on / type overlay" in out and "type jffs2" in out, "root is an overlay on JFFS2, as on the i29")
        rc, _ = r.run("cd /tmp && uclient-fetch -q -O o.tgz http://192.168.1.2:8000/old.tar.gz && tar -xzf o.tgz && rm o.tgz && touch /etc/crontabs/root", timeout=300)
        rc, out = r.run("sh /tmp/old/tools/deploy_pro_stack.sh --ap-mode --debloat --port80 > /tmp/d.log 2>&1; rc=$?; tail -5 /tmp/d.log; [ $rc -eq 0 ]", timeout=1200)
        check(rc == 0, "main deployed" + ("" if rc == 0 else ": " + out[-400:]))
        r.run("echo '%s' > /etc/dropbear/authorized_keys; chmod 600 /etc/dropbear/authorized_keys; uci set dropbear.@dropbear[0].PasswordAuth=off; uci commit dropbear; "
              "uci set system.@system[0].hostname=i29-salon; uci commit system; chmod 775 /etc/shadow; /etc/init.d/dropbear restart; rm -rf /tmp/old; sync" % open(key + ".pub").read().strip())
        total, used, free = space()
        show("/overlay: %d KiB, %d used, %d free (the i29: 3072, 1948, 1124)" % (total, used, free))
        check(version() == "2.5.0", "i29prod 2.5.0 running")
        check(connect(key), "one shared SSH connection is open")

        print("=== steps 1 and 2: nothing written", flush=True)
        _, files = r.run("cd /overlay/upper; find . -type f -exec md5sum {} + | sort -k2")
        _, before = r.run("find /overlay/upper -type f -exec md5sum {} + | sort -k2 | md5sum")
        check(ssh(key, "rm -rf /tmp/pro; mkdir /tmp/pro")[0] == 0 and copy(os.path.join(work, "payload.tar.gz"), "root@127.0.0.1:/tmp/p.tgz"), "scp over the shared connection")
        ssh(key, "tar -xzf /tmp/p.tgz -C /tmp pro/tools pro/packages pro/luci-app-i29-pro pro/bin; rm /tmp/p.tgz")
        cmd = "sh /tmp/pro/tools/deploy_pro_stack.sh --ap-mode --harden"
        rc, out = ssh(key, cmd + " --check")
        show(out)
        check(rc == 0 and "Check passed. Nothing was installed." in out, "step 2: --check passes")
        need = re.search(r"about (\d+) KiB needed", out)

        print("=== step 3: backup", flush=True)
        rc, out = ssh(key, cmd)
        check(rc == 3, "stops with exit code 3 (got %d)" % rc)
        saved = os.path.join(priv, "backup.tgz")
        check(copy("root@127.0.0.1:/tmp/i29-overlay-backup.tar.gz", saved), "backup copied off the router")
        sha = subprocess.run(["sha256sum", saved], capture_output=True, text=True).stdout.split()[0]
        check(r.run("find /overlay/upper -type f -exec md5sum {} + | sort -k2 | md5sum")[1] == before, "/overlay not changed so far")

        print("=== step 4: install", flush=True)
        rc, out = ssh(key, cmd + " --backup-saved " + sha, timeout=1800)
        check(rc == 0 and "Deployment complete." in out and out.count("\n  ok: ") == 3, "Deployment complete, and three `ok:` lines" + ("" if rc == 0 else ": " + out[-700:]))
        time.sleep(15)
        total, used2, free2 = space()
        show("/overlay: %d used, %d free. The check announced %s KiB, the install took %d" % (used2, free2, need.group(1) if need else "?", used2 - used))
        check(free2 >= 256, "step 5: at least 256 KiB free")
        rep = verify("step 5")
        check("i29prod >= 2.6.0" in rep and all(any(n in l and l.startswith("[OK]") for l in rep.splitlines()) for n in ("SSH accepted only from br-lan", "web UI accepted only from br-lan")),
              "step 5: new version, LAN-only rules [OK]")

        print("=== step 6: the same command again", flush=True)
        rc, out = ssh(key, cmd + " --backup-saved " + sha, timeout=1800)
        check(rc == 0 and "Deployment complete." in out, "it finishes" + ("" if rc == 0 else ": " + out[-700:]))
        rc, out = ssh(key, "uci get dropbear.@dropbear[0].PasswordAuth; ls /usr/bin/iperf3 /usr/sbin/dnsmasq 2>/dev/null; [ ! -f /overlay/upper/usr/sbin/dnsmasq ] || echo OURS")
        check("off" in out and "iperf3" not in out and "OURS" not in out, "PasswordAuth still off, no iperf3, no dnsmasq of ours (%s)" % out.replace("\n", " "))
        show("/overlay: %d used, %d free" % space()[1:])

        print("=== step 7: reboot", flush=True)
        ssh(key, "chmod 600 /etc/shadow /etc/shadow- 2>/dev/null; sync; reboot")
        check(r.rebooted(), "the router restarts by itself")
        check(connect(key), "SSH comes back, key login works")
        check(version() == "2.8.0", "i29prod 2.8.0 running")
        check(r.run("ls -l /etc/shadow | cut -c1-10")[1] == "-rw-------", "/etc/shadow still 0600")
        rc, out = r.run("uci get system.@system[0].hostname; uclient-fetch -q --no-check-certificate -O - https://127.0.0.1/pro/ | grep -c i18n.js")
        check("i29-salon" in out and out.split()[-1] != "0", "settings kept, /pro/ answers")
        check(copy(os.path.join(work, "payload.tar.gz"), "root@127.0.0.1:/tmp/p.tgz") and ssh(key, "tar -xzf /tmp/p.tgz -C /tmp; rm /tmp/p.tgz")[0] == 0, "files copied again: /tmp was emptied")
        # i29prod starts while the network does, and looks for a new br-lan every 30 s: `verify` just after a boot is too early.
        rc, out = r.run("s=$(cut -d. -f1 /proc/uptime); i=$(cat /sys/class/net/br-lan/ifindex); n=0; while [ $n -lt 60 ]; do "
                        "awk -v i=$i 'NR>1 && $5==i && $4==\"0806\" {f=1} END {exit !f}' /proc/net/packet && break; sleep 1; n=$((n+1)); done; echo $n s, up $s; [ $n -lt 60 ]", timeout=90)
        check(rc == 0, "the ARP and DHCP sniffers find br-lan by themselves after the boot (waited %s s)" % out.strip())
        verify("step 7")

        print("=== step 9: network restart", flush=True)
        stat = "ubus call i29prod getStats | tr -d '\\n\\t '"
        r.run("/etc/init.d/network restart; sleep 25")
        a = r.run(stat)[1]
        r.run("ping -c 5 192.168.1.2 >/dev/null; sleep 20")
        check(a != r.run(stat)[1] and r.run("pidof i29prod")[0] == 0, "i29prod still runs and its counters move")

        print("=== step R: going back to main", flush=True)
        check(connect(key) and copy(saved, "root@127.0.0.1:/tmp/i29-overlay-backup.tar.gz"), "backup copied back")
        rc, out = ssh(key, "sh /tmp/pro/tools/overlay_guard.sh restore /tmp/i29-overlay-backup.tar.gz " + sha, timeout=900)
        show(out[-500:])
        check(r.rebooted(), "restored, the router restarts by itself")
        check(connect(key), "SSH comes back")
        check(version() == "2.5.0", "i29prod 2.5.0 again")
        _, now = r.run("cd /overlay/upper; find . -type f -exec md5sum {} + | sort -k2")
        diff = sorted({l.split(None, 1)[1] for l in set(now.splitlines()) ^ set(files.splitlines())})
        show("files that differ from before the session: %s" % (", ".join(diff) or "none"))
        check(not [f for f in diff if re.match(r"\./(usr|www|lib|sbin|bin)/", f)], "every program and page is the one of main again")
    finally:
        subprocess.run(["ssh", "-S", SOCK, "-O", "exit", "root@127.0.0.1"], capture_output=True)
        r.stop()
        httpd.shutdown()
    print("\nT15 rehearsal " + ("PASSED" if not base.failures else "FAILED (%d): " % len(base.failures) + " | ".join(base.failures)))
    return 1 if base.failures else 0


if __name__ == "__main__":
    sys.exit(main())
