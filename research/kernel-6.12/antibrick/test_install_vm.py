#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The real installer program on a virtual MIPS machine whose 16 MiB flash has the factory layout.

    sh install/build.sh OUT -DTEST_DISK
    python3 test_install_vm.py rescue.cpio.gz malta-vmlinux.elf OUT/i29-install FLASHDIR IMAGE

Needs qemu-system-mips and ssh. The flash is a disk image seen through block2mtd, with the factory partition names, places
and the overlap of rootfs_data, so it survives the restart. FLASHDIR gets stock.bin in, and the results out: done.bin (a
complete installation) and cut-N.bin (the machine killed during one). test_install_boot.py then starts them with the
real U-Boot. The factory programs are not here: the rescue system plays their part.
"""
import hashlib
import os
import random
import re
import shutil
import subprocess
import sys
import time

INITRD, KERNEL, TOOL, DIR, IMAGE = sys.argv[1:6]
sys.argv = [sys.argv[0], INITRD, KERNEL]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_rescue_vm as r  # noqa: E402

check, ssh = r.check, r.ssh
# QEMU's malta cuts the kernel command line at 256 characters
r.PARTS = "block2mtd.block2mtd=/dev/sda,65536,f mtdparts=f:512k(uboot),256k@768k(calibration),2m@1m(kernel),12m@3m(rootfs),3m@13m(rootfs_data)"
img = open(IMAGE, "rb").read()
SUM = hashlib.sha256(img).hexdigest()


def machine(disk):
    r.FLASH = os.path.join(r.work, "pflash")
    with open(r.FLASH, "wb") as fh:
        fh.write(b"\xff" * (4 << 20))
    old = subprocess.Popen

    def popen(cmd, **kw):
        return old(cmd + ["-drive", "if=ide,index=0,media=disk,format=raw,cache=writethrough,file=" + disk], **kw)
    subprocess.Popen = popen
    try:
        vm = r.VM("button")
    finally:
        subprocess.Popen = old
    vm.ready()
    ssh("cat > /tmp/i29-install; chmod 755 /tmp/i29-install", data=open(TOOL, "rb").read())
    rc, out = ssh("cat > /tmp/i.img; wc -c < /tmp/i.img", data=img)
    if str(len(img)) not in out:
        raise SystemExit("copy failed: " + out)
    return vm


def part(name):
    return "$(sed -n 's/^\\(mtd[0-9]*\\):.*\"%s\"$/\\1/p' /proc/mtd)" % name


def main():
    stock = os.path.join(DIR, "stock.bin")
    ref = open(stock, "rb").read()
    disk = os.path.join(r.work, "disk")
    shutil.copy(stock, disk)
    print("=== checks before writing")
    with machine(disk) as vm:
        rc, out = ssh("cat /proc/mtd; cat /sys/class/mtd/%s/offset" % part("rootfs_data"))
        check('00300000 00010000 "rootfs_data"' in out and out.endswith("13631488"), "(the factory partitions, with the overlap)")
        rc, out = ssh("/tmp/i29-install check /tmp/i.img " + SUM)
        check(rc == 0 and "Check passed. Nothing was written." in out, "check passes: " + out.replace("\n", " / ")[:200])
        for name, cmd, text in (("wrong checksum", "check /tmp/i.img " + "0" * 64, "does not have this SHA-256"), ("write without ERASE", "write /tmp/i.img " + SUM, "usage"),
                                ("file too short", "check /proc/version " + SUM, "wrong size"), ("missing file", "check /nowhere " + SUM, "cannot open")):
            rc, out = ssh("/tmp/i29-install " + cmd)
            check(rc != 0 and text in out, "%s: refused" % name)
        ssh("printf x | dd of=/dev/%s bs=1 seek=70000 conv=notrunc" % part("calibration") + "; true")
        rc, out = ssh("flash_eraseall -q /dev/%s; /tmp/i29-install write /tmp/i.img %s ERASE" % (part("calibration"), SUM))
        check(rc == 1 and "calibration" in out, "blank calibration: refused")
        ssh("printf x | dd of=/dev/%s bs=1 seek=1000 conv=notrunc" % part("uboot"))
        rc, out = ssh("/tmp/i29-install write /tmp/i.img %s ERASE" % SUM)
        check(rc == 1 and "another U-Boot" in out, "another U-Boot: refused")
    check(open(disk, "rb").read()[0x100000:] == ref[0x100000:], "nothing was written by all this")

    print("=== a complete installation, with a busy /overlay")
    shutil.copy(stock, disk)
    with machine(disk) as vm:
        busy = """m=%s; n=${m#mtd}; mkdir /overlay; flash_eraseall -q /dev/$m; mount -t jffs2 /dev/mtdblock$n /overlay || exit 1
( while :; do dd if=/dev/urandom of=/overlay/x bs=1k count=200; done ) >/dev/null 2>&1 </dev/null &
sleep 3000 >/overlay/held 2>&1 </dev/null &
sleep 3; ls /overlay""" % part("rootfs_data")
        rc, out = ssh(busy)
        check("held" in out and "x" in out, "(programs write to the settings partition)")
        ssh("killall dd; true")
        rc, out = ssh("/tmp/i29-install write /tmp/i.img %s ERASE" % SUM)
        print("    " + out.replace("\n", "\n    "))
        check("Installed. The router restarts." in out, "installed")
        check(vm.gone(60), "the machine restarts by itself")
    got = open(disk, "rb").read()
    check(got[:0x100000] == ref[:0x100000], "U-Boot, environment and calibration untouched")
    check(got[0x100000:0x100000 + len(img)] == img, "the flash holds the image, byte for byte")
    shutil.copy(disk, os.path.join(DIR, "done.bin"))

    print("=== the machine is killed during the installation")
    random.seed(os.environ.get("SEED", "5"))
    for n in range(int(os.environ.get("CUTS", "4"))):
        shutil.copy(stock, disk)
        with machine(disk) as vm:
            ssh("m=%s; mkdir /overlay; flash_eraseall -q /dev/$m; mount -t jffs2 /dev/mtdblock${m#mtd} /overlay" % part("rootfs_data"))
            p = subprocess.Popen(["ssh", "-p", str(r.PORT), "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR", "-o", "PreferredAuthentications=none",
                                  "root@127.0.0.1", "/tmp/i29-install write /tmp/i.img %s ERASE" % SUM], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
            phase = "%d/5" % (1 + n % 5)
            seen = b""
            while phase.encode() not in seen:
                c = os.read(p.stdout.fileno(), 400)
                if not c:
                    break
                seen += c
            time.sleep(random.uniform(0, 0.6))
        p.wait()
        got = open(disk, "rb").read()
        same = sum(got[0x100000 + i:0x110000 + i] == img[i:i + 0x10000] for i in range(0, len(img), 0x10000))
        check(phase.encode() in seen and got[:0x100000] == ref[:0x100000], "killed in phase %s: %d of %d blocks written" % (phase, same, len(img) // 0x10000))
        shutil.copy(disk, os.path.join(DIR, "cut-%d.bin" % (n + 1)))
    print("\n%s" % ("ALL OK" if not r.failures else "%d FAILURE(S)" % len(r.failures)))
    return 1 if r.failures else 0


if __name__ == "__main__":
    sys.exit(main())
