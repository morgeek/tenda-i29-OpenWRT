#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The user space of the rescue system on a virtual MIPS machine with a real (simulated) NOR flash.

    python3 test_rescue_vm.py rescue-root.cpio malta-vmlinux.elf      # from rescue/build.sh and rescue/build-malta.sh; needs qemu-system-mips and an OpenSSH client

Checks who can log in, the use of the main system's keys and password, i29-flash and i29-state on MTD, and the
way back to main; and that the trial from RAM, where every partition is read-only, cannot change the flash. The kernel is a Linux 6.12 for QEMU's big-endian malta board, with CFI flash and JFFS2.
Does not prove: the i29 kernel and its Ethernet driver, or the SPI flash.
"""
import hashlib
import os
import re
import struct
import subprocess
import sys
import tempfile
import time

INITRD, KERNEL = sys.argv[1:3]
PORT = 2299
MIB = 1 << 20
PARTS = "mtdparts=1e000000.flash:960k(uboot)ro,64k(guard)ro,64k(bootstate),2m(firmware),960k(rootfs_data)"
# grx500_tenda_i29.dts in small: other names, all read-only
TRIAL_PARTS = "mtdparts=1e000000.flash:960k(uboot)ro,128k(kernel)ro,2m(firmware)ro,960k(rootfs_data)ro"
STATE, MAIN = MIB, MIB + 0x10000
failures = []
work = tempfile.mkdtemp()
FLASH = os.path.join(work, "flash")
KEY = os.path.join(work, "key")


def check(ok, what):
    print(("  ok:   " if ok else "  FAIL: ") + what, flush=True)
    if not ok:
        failures.append(what)


class VM:
    def __init__(self, why, extra=""):
        self.log = os.path.join(work, "console")
        with open(self.log, "wb") as out:
            self.p = subprocess.Popen(
                ["qemu-system-mips", "-M", "malta", "-cpu", "24KEc", "-m", "128", "-nographic", "-vga", "none", "-no-reboot", "-kernel", KERNEL, "-initrd", INITRD,
                 "-drive", "if=pflash,format=raw,file=" + FLASH,
                 "-append", "console=ttyS0 rdinit=/init %s i29.boot=rescue i29.why=%s ethaddr=02:00:00:00:00:29 %s" % (PARTS, why, extra),
                 "-netdev", "user,id=n,net=192.168.2.0/24,host=192.168.2.2,dhcpstart=192.168.2.50,hostfwd=tcp:127.0.0.1:%d-192.168.2.1:22" % PORT,
                 "-device", "pcnet,netdev=n,romfile="], stdin=subprocess.PIPE, stdout=out, stderr=subprocess.STDOUT)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.p.kill()
        self.p.wait()

    def text(self):
        with open(self.log, "rb") as fh:
            return fh.read().decode("latin1")

    def wait(self, pattern, timeout=150):
        end = time.time() + timeout
        while time.time() < end and self.p.poll() is None and not re.search(pattern, self.text()):
            time.sleep(0.5)
        return bool(re.search(pattern, self.text()))

    def ready(self):
        ok = self.wait("SSH is ready")
        check(ok, "boots, SSH starts")
        if not ok:
            print(self.text()[-1500:])
        time.sleep(6)

    def gone(self, timeout=60):
        try:
            self.p.wait(timeout)
        except subprocess.TimeoutExpired:
            return False
        return True


def ssh(command, auth="none", data=None):
    """auth: none (empty password), key, key-rsa, or a password to type"""
    env = dict(os.environ)
    opts = ["-o", "PreferredAuthentications=none"]
    if auth in ("key", "key-rsa"):
        opts = ["-i", KEY + auth[3:], "-o", "PreferredAuthentications=publickey"]
    elif auth != "none":
        ask = os.path.join(work, "ask")
        with open(ask, "w") as fh:
            fh.write("#!/bin/sh\necho '%s'\n" % auth)
        os.chmod(ask, 0o700)
        env.update(SSH_ASKPASS=ask, SSH_ASKPASS_REQUIRE="force", DISPLAY=":0")
        opts = ["-o", "PreferredAuthentications=password", "-o", "NumberOfPasswordPrompts=1"]
    r = subprocess.run(["ssh", "-p", str(PORT), "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=20", *opts,
                        "root@127.0.0.1", command], input=data or b"", capture_output=True, timeout=120, env=env)
    return r.returncode, (r.stdout + r.stderr).decode("latin1").strip()


def main():
    with open(FLASH, "wb") as fh:
        fh.write((b"\xff" * (MIB - 0x10000) + bytes(32) + b"i29 boot guard").ljust(4 * MIB, b"\xff"))
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", KEY], check=True)
    subprocess.run(["ssh-keygen", "-q", "-t", "rsa", "-b", "3072", "-N", "", "-f", KEY + "-rsa"], check=True)

    print("=== reset button, nothing known about the main system")
    with VM("button") as vm:
        vm.ready()
        rc, out = ssh("uname -m; id -u; cat /sys/class/net/eth0/address; ip addr show eth0")
        check(rc == 0 and "mips\n0" in out, "login without a password: someone is at the router")
        check("02:00:00:00:00:29" in out and "192.168.2.1/24" in out, "own MAC, and 192.168.2.1 on the first socket")
        check("169.254.29.29/16" in out and "fe80::29/64" in out, "and the two addresses that never clash (N5): 169.254.29.29, fe80::29")
        check(re.search(r"inet 192\.168\.2\.5\d/", out), "and an address by DHCP (udhcpc)")
        built = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "rescue", "build.sh"), encoding="utf-8").read()
        want = re.search(r"dropbear-([\d.]+)\.tar", built)[1]
        check(("v" + want) in ssh("dropbear -V")[1], "the SSH server is the one that rescue/build.sh names: " + want)
        rc, out = ssh("for t in i29-state i29-cfgbackup i29-flash flashcp flash_eraseall sha256sum tar grep tail tr sort wget tftp hexdump vi mount reboot scp; do command -v $t >/dev/null || echo MISSING $t; done")
        check(rc == 0 and "MISSING" not in out, "the repair tools are there " + out)

        image = struct.pack(">I", 0x27051956) + os.urandom(1_400_000) + b"hsqs" + os.urandom(300_000)
        rc, out = ssh("cat > /tmp/main.img; wc -c < /tmp/main.img", data=image)
        check(out.split()[-1:] == [str(len(image))], "a %d B image is sent over SSH" % len(image))
        rc, out = ssh("i29-flash /tmp/main.img " + "0" * 64)
        check(rc == 1 and "wrong SHA-256" in out, "i29-flash refuses a wrong checksum")
        rc, out = ssh("i29-flash /tmp/main.img " + hashlib.sha256(image).hexdigest())
        check(rc == 0 and "Done" in out, "i29-flash writes it to the flash " + (out[-200:] if rc else ""))
        rc, out = ssh("i29-state rescue; i29-state status")
        check("next boot: rescue system, as asked" in out, "i29-state works on the real partition")
        # what a main system would leave in /overlay: the password `sesame` and a key
        pub = open(KEY + ".pub").read() + open(KEY + "-rsa.pub").read().strip()
        rc, out = ssh("n=$(sed -n 's/^mtd\\([0-9]*\\):.*\"rootfs_data\"$/\\1/p' /proc/mtd); mount -t jffs2 /dev/mtdblock$n /mnt && mkdir -p /mnt/upper/etc/dropbear && "
                      "echo '%s' > /mnt/upper/etc/dropbear/authorized_keys && printf 'sesame\\nsesame\\n' | passwd root >/dev/null 2>&1; grep ^root: /etc/shadow > /mnt/upper/etc/shadow; "
                      "cut -c1-9 /mnt/upper/etc/shadow; umount /mnt; sync" % pub)
        check(rc == 0 and "root:$" in out, "(a main system's password and key are put in /overlay) " + (out if rc else ""))
        ssh("reboot -f", "sesame")       # the password has just been set
        check(vm.gone(), "reboot works")
    flash = open(FLASH, "rb").read()
    check(flash[MAIN:MAIN + len(image)] == image and flash[STATE:STATE + 32] == b"O" * 16 + b"R" * 16, "after the reboot: image and records are on the flash")

    print("=== three failed boots, the main system's /overlay can be read")
    with VM("fails", "I29_WAIT=3000") as vm:
        vm.ready()
        check(ssh("id")[0] != 0, "no login without a password")
        check(ssh("id -u", "wrong")[0] != 0, "no login with a wrong password")
        check(ssh("id -u", "sesame") == (0, "0"), "login with the main system's password")
        check(ssh("id -u", "key") == (0, "0") and ssh("id -u", "key-rsa") == (0, "0"), "login with the main system's keys, ed25519 and RSA")
        ssh("i29-state ok; reboot -f", "key")
        vm.gone()

    print("=== the trial from RAM on a router that runs another system: nothing can write")
    global PARTS
    before, normal, PARTS = open(FLASH, "rb").read(), PARTS, TRIAL_PARTS
    with VM("network") as vm:
        vm.ready()
        check("Trial from RAM" in vm.text(), "it says so on the console")
        check(ssh("id")[0] != 0 and ssh("id -u", "sesame") == (0, "0"), "login with the password of the system in the flash")
        rc, out = ssh("cat > /tmp/main.img; i29-flash /tmp/main.img %s; i29-flash erase yes; i29-state rescue; i29-state retry" % hashlib.sha256(image).hexdigest(), "key", image)
        check(out.count("nothing is written") == 2 and out.count("no bootstate partition") == 2, "i29-flash and i29-state refuse")
        rc, out = ssh("""for i in 0 1 2 3; do
flash_eraseall -q /dev/mtd$i && echo WROTE eraseall $i; flashcp /tmp/main.img /dev/mtd$i && echo WROTE flashcp $i
dd if=/dev/zero of=/dev/mtd$i bs=64k count=1 && echo WROTE dd $i; dd if=/dev/zero of=/dev/mtdblock$i bs=64k count=1 conv=fsync && echo WROTE block $i
flash_unlock /dev/mtd$i; done
mount -t jffs2 /dev/mtdblock3 /mnt && echo mounted && touch /mnt/new && echo WROTE file; sha256sum /dev/mtd2 | cut -c1-64""", "key")
        check("WROTE" not in out and "ermission denied" in out, "nor can the tools, asked directly" + ("" if "WROTE" not in out else ": " + out))
        check(hashlib.sha256(before[MIB + 0x10000:MIB + 0x10000 + 2 * MIB]).hexdigest() in out, "the flash can be read: the checksum of a partition is right")
        ssh("sync; reboot -f", "key")
        vm.gone()
    check(open(FLASH, "rb").read() == before, "afterwards the flash is the same, byte for byte")
    PARTS = normal

    with VM("button") as vm:
        vm.ready()
        ssh("flash_eraseall -q /dev/$(sed -n 's/^\\(mtd[0-9]*\\):.*\"rootfs_data\"$/\\1/p' /proc/mtd); reboot -f", "key")
        vm.gone()

    print("=== three failed boots, /overlay lost")
    with VM("fails", "I29_WAIT=3000") as vm:
        vm.ready()
        for line, answer in (("", "i29-rescue#"), ("passwd", "New password:"), ("from-the-console", "Retype password:"), ("from-the-console", "changed by root")):
            vm.p.stdin.write(line.encode() + b"\n")
            vm.p.stdin.flush()
            vm.wait(answer, 20)
        check(ssh("id")[0] != 0 and ssh("id -u", "from-the-console") == (0, "0"), "somebody at the console chooses a password with passwd, then logs in by SSH")
    with VM("fails", "I29_WAIT=60") as vm:
        vm.ready()
        check(all(ssh("id", a)[0] != 0 for a in ("none", "key", "sesame")), "nobody can log in: the reset button is needed")
        check(vm.gone(120), "nobody came: it restarts by itself")
    check(open(FLASH, "rb").read()[STATE:STATE + 64].rstrip(b"\xff").endswith(b"T" * 16), "and main gets one more chance")

    print("=== a new system over an old one: files left at the end of the flash")
    data = 4 * MIB - 960 * 1024
    part = "/dev/mtdblock$(sed -n 's/^mtd\\([0-9]*\\):.*\"rootfs_data\"$/\\1/p' /proc/mtd)"
    with open(FLASH, "r+b") as fh:
        fh.seek(data)
        fh.write(b"\xff" * 960 * 1024)
    with VM("button") as vm:
        vm.ready()
        ssh("mount -t jffs2 %s /mnt && for i in 1 2 3 4 5 6; do head -c 100000 /dev/urandom > /mnt/old$i; done; umount /mnt; sync; reboot -f" % part)
        vm.gone()
    flash = bytearray(open(FLASH, "rb").read())
    for marker, expected in ((b"\xff" * 4, False), (b"\xde\xad\xc0\xde", True)):
        with open(FLASH, "wb") as fh:                      # what writing an image does: the first block is new, the rest is not erased
            fh.write(flash[:data] + marker.ljust(0x10000, b"\xff") + flash[data + 0x10000:])
        with VM("button") as vm:
            vm.ready()
            rc, out = ssh("mount -t jffs2 %s /mnt && ls /mnt | wc -l; echo new > /mnt/new; umount /mnt; mount -t jffs2 %s /mnt; ls /mnt | tr '\\n' ' '" % (part, part))
            n = out.split()[0] if out else "?"
            if expected:
                check(n == "0" and out.split()[1:] == ["new"], "with the end marker of the image builder: /overlay starts empty and works (%s)" % out.replace("\n", " "))
            else:
                check(n not in ("0", "?"), "(without it %s old files come back: the test can see them)" % n)
    print("\n%s" % ("ALL OK" if not failures else "%d FAILURE(S)" % len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
