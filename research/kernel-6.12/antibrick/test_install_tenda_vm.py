#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""i29-install in the middle of Tenda's own system: its procd, its services, its /overlay, on a virtual MIPS machine.

    sh install/build.sh OUT -DTEST_DISK
    python3 test_install_boot.py OUT/guard.img prepare DIR
    python3 test_install_tenda_vm.py rescue-root.cpio malta.elf OUT/i29-install DIR FACTORY.bin
    python3 test_install_boot.py OUT/guard.img start DIR                # starts the results with the real U-Boot

The machine boots the root file system of the factory image through its own /etc/preinit. A start script then runs the installer,
as a person would over SSH, while the services run and one more program keeps writing to /overlay.
By hand only: it needs the owner's factory image. Does not prove: the factory kernel and its drivers (Linux 6.12 here: the services
that need them fail), nor the SPI flash.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

INITRD, KERNEL, TOOL, DIR, FACTORY = sys.argv[1:6]
sys.argv = [sys.argv[0], INITRD, KERNEL, FACTORY]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_way_back_vm as w  # noqa: E402

check, MIB = w.check, 1 << 20
# The flash is a disk seen through block2mtd, so it survives. The running root file system is a copy in RAM (mtdram).
PARTS = "block2mtd.block2mtd=/dev/sda,65536,f mtdram.total_size=12288 mtdparts=f:512k(uboot),256k@768k(calibration),2m@1m(kernel),12m@3m(rootfs),3m@13m(rootfs_data)"
DISK, EXTRA, RD = (os.path.join(w.work, n) for n in ("flash", "extra", "rd"))
IMG = open(os.path.join(DIR, "image.img"), "rb").read()
SUM = hashlib.sha256(IMG).hexdigest()

INIT = r"""#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t proc proc /proc; mount -t sysfs sysfs /sys; mount -t devtmpfs dev /dev
exec </dev/console >/dev/console 2>&1
part() { sed -n "s/^mtd\([0-9]*\):.*\"$1\"\$/\1/p" /proc/mtd; }
while [ -z "$(part rootfs_data)" ] || [ ! -b /dev/sdb ]; do sleep 1; done
ram=$(part "mtdram test device")
mount -t jffs2 /dev/mtdblock$(part rootfs_data) /mnt && mkdir -p /mnt/upper/etc/config /mnt/work && cp /rc.local /mnt/upper/etc/rc.local
echo 'config wifi-device none' > /mnt/upper/etc/config/wireless		# or Tenda's start script restarts for ever
ln -s 2 /mnt/.fs_state						# "in use": Tenda's mount_root would empty it otherwise
sync; sleep 10; umount /mnt				# JFFS2 first erases the whole partition
dd if=/dev/mtd$(part rootfs) of=/dev/mtd$ram bs=64k 2>/dev/null
mount -t squashfs /dev/mtdblock$ram /mnt || { echo CANNOT MOUNT; poweroff -f; }
umount /sys; umount /proc; mount -o move /dev /mnt/dev
exec switch_root -c /dev/console /mnt /etc/preinit
"""

# Tenda's /etc/init.d/done runs it near the end of the start
RC_LOCAL = r"""#!/bin/sh
cp /dev/null /tmp/x
(
	exec >/dev/console 2>&1 </dev/null
	how=$(sed -n 's/.*how=\([a-z]*\).*/\1/p' /proc/cmdline)
	sleep 25
	echo "@PROGRAMS $(ls /proc | grep -c '^[0-9]') $(ps w | grep -v '\[' | awk '{print $5}' | sort -u | tr '\n' ' ')"
	echo "@ROOT $(grep ' / ' /proc/mounts | tail -n 1)"
	dd if=/dev/sdb of=/tmp/i.img bs=64k count=COUNT 2>/dev/null
	dd if=/dev/sdb of=/tmp/i29-install bs=64k skip=COUNT count=1 2>/dev/null; chmod 755 /tmp/i29-install
	free
	( while :; do dd if=/dev/urandom of=/overlay/busy bs=1k count=200; done ) >/dev/null 2>&1 &
	sleep 2
	/tmp/i29-install check /tmp/i.img SUM; echo "@CHECK $?"
	[ "$how" = check ] && { killall dd; sync; echo o > /proc/sysrq-trigger; poweroff -f; }
	/tmp/i29-install write /tmp/i.img SUM ERASE; echo "@WRITE $?"
) &
exit 0
"""


def run(how, kill_at=None):
    """One power-on. kill_at: the text at which the power goes."""
    log = os.path.join(w.work, "log")
    with open(log, "wb") as out:
        p = subprocess.Popen(["qemu-system-mips", "-M", "malta", "-cpu", "24KEc", "-m", "128", "-nographic", "-vga", "none", "-no-reboot", "-nic", "none", "-kernel", KERNEL, "-initrd", RD,
                              "-drive", "if=ide,index=0,media=disk,format=raw,cache=writethrough,file=" + DISK, "-drive", "if=ide,index=1,media=disk,format=raw,file=" + EXTRA,
                              "-append", "console=ttyS0 rdinit=/way how=%s %s" % (how, PARTS)], stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)
        for _ in range(2 * int(os.environ.get("LIMIT", "600"))):
            try:
                p.wait(0.5)
                break
            except subprocess.TimeoutExpired:
                with open(log, "rb") as fh:
                    if kill_at and kill_at in fh.read():
                        break
        else:
            check(False, "the virtual machine finished")
        p.kill()
        p.wait()
    with open(log, "rb") as fh:
        text = fh.read().decode("latin1").replace("\r", "")
    if os.environ.get("SHOW"):
        print(text[-6000:])
    return dict(re.findall(r"^@(\w+) ?(.*)$", text, re.M)), text


def main():
    with open(os.path.join(DIR, "stock.bin"), "rb") as fh:
        stock = bytearray(fh.read())
    with open(FACTORY, "rb") as fh:
        image = fh.read()
    stock[0x100000:0x1000000] = (image[0x40:0x200040] + image[0x200040:].ljust(0xC00000, b"\xff")).ljust(0xF00000, b"\xff")
    with open(os.path.join(DIR, "stock.bin"), "wb") as fh:
        fh.write(stock)
    with open(TOOL, "rb") as fh:
        tool = fh.read()
    blocks = -(-len(IMG) // 0x10000)
    with open(EXTRA, "wb") as fh:
        fh.write((IMG.ljust(blocks * 0x10000, b"\0") + tool).ljust(16 * MIB, b"\0"))
    with open(INITRD, "rb") as fh, open(RD, "wb") as out:
        data = fh.read()
        rc = RC_LOCAL.replace("COUNT", str(blocks)).replace("SUM", SUM)
        out.write(data.ljust((len(data) + 511) & ~511, b"\0") + w.cpio({"way": INIT.encode(), "rc.local": rc.encode()}))

    def fresh():
        with open(DISK, "wb") as fh:
            fh.write(stock)
        return DISK

    print("=== Tenda's system, with its services: check only")
    fresh()
    got, _ = run("check")
    print("    programs: " + got.get("PROGRAMS", "?"))
    check("overlayfs:/overlay" in got.get("ROOT", ""), "(Tenda's own start has put /overlay in place)")
    check(len(got.get("PROGRAMS", "").split()) > 8, "(its services run)")
    now = open(DISK, "rb").read()
    check(got.get("CHECK") == "0" and now[:0xD00000] == stock[:0xD00000], "i29-install check passes, and writes nothing")

    print("=== write")
    fresh()
    got, text = run("write")
    for line in re.findall(r"^(?:\d/\d|Stopping|Installed|checking|i29-install|Stopped|The main|THE).*$", text, re.M):
        print("    " + line)
    now = open(DISK, "rb").read()
    check("Installed. The router restarts." in text, "installed")
    check(now[:0x100000] == stock[:0x100000], "U-Boot, environment and calibration untouched")
    check(now[0x100000:0x100000 + len(IMG)] == IMG, "the flash holds the image, byte for byte")
    shutil.copy(DISK, os.path.join(DIR, "done.bin"))

    print("=== the power goes during the installation")
    for n in range(1, 6):
        fresh()
        _, text = run("write", kill_at=b"\n%d/5" % n)
        now = open(DISK, "rb").read()
        check("\n%d/5" % n in text and now[:0x100000] == stock[:0x100000], "cut at phase %d/5, U-Boot and calibration untouched" % n)
        shutil.copy(DISK, os.path.join(DIR, "cut-%d.bin" % n))
    print("\n%s" % ("ALL OK" if not w.failures else "%d FAILURE(S)" % len(w.failures)))
    return 1 if w.failures else 0


if __name__ == "__main__":
    tempfile.tempdir = w.work
    sys.exit(main())
