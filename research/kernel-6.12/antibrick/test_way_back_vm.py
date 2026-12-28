#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Tenda's own programs on a flash where a Linux 6.12 system was before: do the settings of the old system come back?

    python3 test_way_back_vm.py rescue-root.cpio malta.elf FACTORY.bin      # needs qemu-system-mips

The 6.12 main system's /overlay (JFFS2) reaches the end of the flash. Worst case: its passwords and settings all ended up in the
last 1 MiB. Then Tenda's kernel and root file system are written as U-Boot's update_kernel and update_rootfs do, which leaves the last
1 MiB. Then the mount_root and firstboot of the factory image run on it, on a virtual MIPS machine.
By hand only: it needs the owner's factory image. Does not prove: the factory kernel (4.9.206), replaced here by Linux 6.12.
"""
import os
import re
import subprocess
import sys
import tempfile

INITRD, KERNEL, FACTORY = sys.argv[1:4]
MIB = 1 << 20
# The flash is in RAM (mtdram): the start script copies it from the disk, and the settings area back to it at the end
PARTS = 'mtdram.total_size=16384 "mtdparts=mtdram test device:12m@3m(rootfs),3m@13m(rootfs_data),1m@15m(old)"'
work = tempfile.mkdtemp()
DISK, RD = (os.path.join(work, n) for n in ("disk", "initrd"))
failures = []

INIT = r"""#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t proc proc /proc; mount -t sysfs sysfs /sys; mount -t devtmpfs dev /dev
exec </dev/console >/dev/console 2>&1
way=$(sed -n 's/.*way=\([a-z]*\).*/\1/p' /proc/cmdline)
part() { sed -n "s/^mtd\([0-9]*\):.*\"$1\"\$/\1/p" /proc/mtd; }
while [ -z "$(part rootfs_data)" ] || [ ! -b /dev/sda ]; do sleep 1; done
dd if=/dev/sda of=/dev/mtd$(part rootfs) bs=64k skip=48 count=192
dd if=/dev/sda of=/dev/mtd$(part old) bs=64k skip=240 count=16
case "$way" in
old)
	mount -t jffs2 /dev/mtdblock$(part old) /mnt || echo CANNOT MOUNT
	mkdir -p /mnt/upper/etc/config /mnt/upper/etc/dropbear /mnt/work
	echo 'root:OLDSYSTEM:0:0:99999:7:::' > /mnt/upper/etc/shadow
	echo 'config interface old612' > /mnt/upper/etc/config/network
	i=0; while [ $i -lt 120 ]; do head -c 1000 /dev/urandom > /mnt/upper/etc/config/old$i; i=$((i + 1)); done
	ls /mnt/upper/etc/config | wc -l
	umount /mnt; dd if=/dev/mtd$(part old) of=/dev/sda bs=64k seek=240 conv=fsync; echo FINISHED; poweroff -f ;;
*)
	mount -t squashfs /dev/mtdblock$(part rootfs) /mnt || { echo CANNOT MOUNT; poweroff -f; }
	mount -t tmpfs tmpfs /mnt/tmp; cp /tenda.sh /mnt/tmp/; echo "$way" > /mnt/tmp/way
	umount /sys; umount /proc; mount -o move /dev /mnt/dev; exec switch_root -c /dev/console /mnt /tmp/tenda.sh ;;
esac
"""

# What Tenda's start scripts do around /overlay (/lib/preinit/80_mount_root, /etc/init.d/done), with Tenda's programs
TENDA = r"""#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
mount -t proc proc /proc; mount -t sysfs sysfs /sys
echo 1 > /proc/sys/kernel/printk
way=$(cat /tmp/way)
[ "$way" = door ] && {		# the commands of docs/guides/UART_RAM_BOOT.md, with /dev as small as there: Tenda's kernel started with init=/bin/sh
	mkdir /tmp/dev; mount -o move /dev /tmp/dev; mount -t tmpfs tmpfs /dev
	n=$(sed -n 's/^mtd\([0-9]*\):.*"rootfs_data"$/\1/p' /proc/mtd)
	mknod /dev/mtd$n c 90 $((n * 2)); mknod /dev/mtdblock$n b 31 $n
	firstboot -y; echo "@FIRSTBOOT $?"
	umount /dev; mount -o move /tmp/dev /dev
}
PREINIT=1 mount_root
mount_root done
sleep 2
echo "@ROOT $(grep ' / ' /proc/mounts | tail -n 1)"
echo "@OLD $(ls /etc/config 2>/dev/null | grep -c '^old')"
echo "@SHADOW $(head -n 1 /etc/shadow)"
echo "@NETWORK $(head -n 1 /etc/config/network 2>/dev/null)"
echo "@MARK $(cat /etc/mark 2>/dev/null)"
[ "$way" = mark ] && echo kept > /etc/mark
[ "$way" = reset ] && { firstboot -y; echo "@FIRSTBOOT $?"; }
sync; sleep 1
dd if=/dev/mtd$(sed -n 's/^mtd\([0-9]*\):.*"rootfs_data"$/\1/p' /proc/mtd) of=/dev/sda bs=64k seek=208; sync
echo FINISHED
echo 1 > /proc/sys/kernel/sysrq 2>/dev/null; reboot -f
"""


def check(ok, what):
    print(("  ok:   " if ok else "  FAIL: ") + what, flush=True)
    if not ok:
        failures.append(what)


def cpio(files):
    out = b""
    for n, (name, data) in enumerate(list(files.items()) + [("TRAILER!!!", b"")]):
        name = name.encode() + b"\0"
        head = b"070701" + b"".join(b"%08X" % v for v in (900000 + n, 0o100755, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name), 0))
        out += (head + name).ljust((len(head + name) + 3) & ~3, b"\0") + data.ljust((len(data) + 3) & ~3, b"\0")
    return out


def run(way):
    cmd = ["qemu-system-mips", "-M", "malta", "-cpu", "24KEc", "-m", "128", "-nographic", "-vga", "none", "-no-reboot", "-nic", "none", "-kernel", KERNEL, "-initrd", RD,
           "-drive", "if=ide,index=0,media=disk,format=raw,cache=writethrough,file=" + DISK, "-append", "console=ttyS0 rdinit=/way %s way=%s" % (PARTS, way)]
    try:
        out = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=240).stdout.decode("latin1")
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode("latin1")
    if "FINISHED" not in out:
        print(out[-3000:])
        check(False, "the virtual machine finished (%s)" % way)
    if os.environ.get("SHOW"):
        print(out[-2500:])
    return dict(re.findall(r"^@(\w+) ?(.*?)\r?$", out, re.M)), out


def restore(flash, last):
    """update_kernel and update_rootfs: 0x100000 to 0xEFFFFF erased and written. last: the end of the flash erased too."""
    with open(FACTORY, "rb") as fh:
        image = fh.read()
    flash[0x100000:0xF00000] = image[0x40:0x200040] + image[0x200040:].ljust(0xC00000, b"\xff")
    if last:
        flash[0xF00000:] = b"\xff" * MIB
    with open(DISK, "wb") as fh:
        fh.write(flash)


def main():
    with open(INITRD, "rb") as fh, open(RD, "wb") as out:
        data = fh.read()
        out.write(data.ljust((len(data) + 511) & ~511, b"\0") + cpio({"way": INIT.encode(), "tenda.sh": TENDA.encode()}))
    with open(DISK, "wb") as fh:
        fh.write(b"\xff" * (16 * MIB))
    print("=== a 6.12 system has been used: its settings are in the last 1 MiB")
    _, out = run("old")
    used = bytearray(open(DISK, "rb").read())
    check(used[0xF00000:].count(b"\x19\x85") > 100 and b"old1" in used[0xF00000:], "the last 1 MiB holds files of the old system")

    print("=== the last 1 MiB erased too: Tenda's system starts on blank settings")
    restore(bytearray(used), True)
    got, _ = run("mark")
    check("overlay" in got.get("ROOT", "") and got.get("OLD") == "0" and "OLDSYSTEM" not in got.get("SHADOW", "OLDSYSTEM"), "factory settings")
    got, _ = run("look")
    check(got.get("MARK") == "kept" and got.get("OLD") == "0", "and what it writes is still there at the next start: /overlay works")

    print("=== the last 1 MiB left as it was")
    restore(bytearray(used), False)
    got, _ = run("reset")
    back = int(got.get("OLD", "-1"))
    check(back == 120 and "OLDSYSTEM" in got.get("SHADOW", ""), "(the old system's settings and password come back: %d of 120 files. The test can see it)" % back)
    got, _ = run("mark")
    check(got.get("OLD") == "0" and "OLDSYSTEM" not in got.get("SHADOW", "OLDSYSTEM") and "old612" not in got.get("NETWORK", "old612"), "after `firstboot -y` and a restart: factory settings")
    got, _ = run("look")
    check(got.get("MARK") == "kept" and got.get("OLD") == "0", "and /overlay works")
    print("=== the same without a login: Tenda's kernel started with a shell")
    restore(bytearray(used), False)
    got, _ = run("door")
    check(got.get("FIRSTBOOT") == "0" and got.get("OLD") == "0" and "OLDSYSTEM" not in got.get("SHADOW", "OLDSYSTEM"), "`firstboot -y` from that shell, before /overlay is mounted: factory settings")
    print("\n%s" % ("ALL OK" if not failures else "%d FAILURE(S)" % len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
