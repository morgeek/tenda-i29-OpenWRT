# SPDX-License-Identifier: GPL-2.0-only
"""A virtual i29: 16 MiB of flash kept from one start to the next, and the system that is in it started by its own scripts.

The machine is QEMU's big-endian malta with a Linux 6.12 made for it (research/kernel-6.12/antibrick/rescue/build-malta.sh with
config-malta-systems): the i29's own kernels cannot run there. Everything above the kernel is the real thing: Tenda's root file
system, or the one of the 6.12 image. The flash is a disk seen through block2mtd. Nothing may read or write it as /dev/mtdblockN:
what is not in the page cache yet is then waited for, for ever, by the very program that would ask the disk for it (seen on 2027-01-01).
So the root file system runs from a copy in RAM; /overlay is on the flash, JFFS2 does not go that way.
"""
import io
import os
import re
import socket
import struct
import subprocess
import tarfile
import tempfile
import time

MIB = 1 << 20
SSH, TELNET, HTTP, HTTPS = 2230, 2231, 2232, 2233
TENDA_PARTS = "512k(uboot),128k(ubootconfigA),128k(ubootconfigB),256k(calibration),2m(kernel),12m(rootfs),3m@13m(rootfs_data)"

# "add" in the kernel command line: files of /add.tar go into /overlay first, as if someone had written them there before
START = r"""#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t proc proc /proc; mount -t sysfs sysfs /sys; mount -t devtmpfs dev /dev
exec </dev/console >/dev/console 2>&1
part() { sed -n "s/^mtd\([0-9]*\):.*\"$1\"\$/\1/p" /proc/mtd; }
while [ -z "$(part rootfs_data)" ]; do sleep 1; done
ram=$(part "mtdram test device")
if [ -f /add.tar ]; then
	mount -t jffs2 /dev/mtdblock$(part rootfs_data) /mnt || echo CANNOT MOUNT OVERLAY
	mkdir -p /mnt/upper /mnt/work
	[ -L /mnt/.fs_state ] || ln -s 2 /mnt/.fs_state		# "in use": the system's mount_root would empty it otherwise
	tar -xf /add.tar -C /mnt/upper
	sync; sleep 12; umount /mnt				# JFFS2 erases a blank partition in the background
fi
dd if=/dev/mtd$(part rootfs) of=/dev/mtd$ram bs=64k 2>/dev/null
mount -t squashfs /dev/mtdblock$ram /mnt || { echo CANNOT MOUNT ROOT; poweroff -f; }
[ -z "$NIC" ] || ip link set eth0 name "$NIC"
# For ask_console(): what comes on the serial port is done in the system that runs, with its own programs. The i29 opens its shell on
# another port, which is not in this machine
mkdir /k; mount -t proc proc /k; r=/k/1/root
while read -r line; do $r/lib/libc.so --library-path $r/lib $r/bin/busybox chroot $r /bin/sh -c "$line"; done </dev/console &
umount /sys; umount /proc; mount -o move /dev /mnt/dev
exec switch_root -c /dev/console /mnt /INIT
"""

# The rescue system on the same flash: its own first program, once the partitions are there
RESCUE = r"""#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t proc proc /proc
while ! grep -q '"cfgbackup"' /proc/mtd; do sleep 1; done
umount /proc
exec /init
"""


def cpio(files):
    out = b""
    for n, (name, data) in enumerate(list(files.items()) + [("TRAILER!!!", b"")]):
        name = name.encode() + b"\0"
        head = b"070701" + b"".join(b"%08X" % v for v in (900000 + n, 0o100755, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name), 0))
        out += (head + name).ljust((len(head + name) + 3) & ~3, b"\0") + data.ljust((len(data) + 3) & ~3, b"\0")
    return out


def tar(files):
    """files: path -> bytes, (bytes, mode), or a folder on this computer"""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as t:
        for path, data in files.items():
            if isinstance(data, str):
                t.add(data, path, filter=lambda i: (setattr(i, "uid", 0), setattr(i, "gid", 0), setattr(i, "uname", ""), setattr(i, "gname", ""), i)[-1])
                continue
            data, mode = data if isinstance(data, tuple) else (data, 0o644)
            parts = path.split("/")
            for i in range(1, len(parts)):
                d = tarfile.TarInfo("/".join(parts[:i]))
                d.type, d.mode = tarfile.DIRTYPE, 0o755
                t.addfile(d)
            info = tarfile.TarInfo(path)
            info.size, info.mode = len(data), mode
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class I29:
    def __init__(self, disk, kernel, rescue_root, parts=TENDA_PARTS, init="etc/preinit", nic="", key=None, more="", net="192.168.2"):
        self.disk, self.kernel, self.root, self.parts, self.init, self.nic = disk, kernel, rescue_root, parts, init, nic
        self.work = tempfile.mkdtemp()
        self.log = os.path.join(self.work, "console")
        self.p = None
        self.more, self.net = more, net
        self.last_ssh = ""
        self.key = key or os.path.join(self.work, "key")
        if not os.path.exists(self.key):
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", self.key], check=True)
        self.pub = open(self.key + ".pub").read()

    def start(self, add=None, cpu="24KEc", extra=None, rescue=False):
        rd = os.path.join(self.work, "initrd")
        with open(self.root, "rb") as fh, open(rd, "wb") as out:
            data = fh.read()
            files = {"s": RESCUE.encode()} if rescue else {"s": START.replace("/INIT", "/" + self.init).replace('"$NIC"', '"%s"' % self.nic).encode()}
            if add:
                files["add.tar"] = tar(add)
            out.write(data.ljust((len(data) + 511) & ~511, b"\0") + cpio(files))
        line = "console=ttyS0 rdinit=/s block2mtd.block2mtd=/dev/sda,65536,f mtdparts=f:" + self.parts + self.more
        if len(line) > 216:                                      # QEMU adds about 38 for the initrd, and cuts everything at 255
            raise SystemExit("command line of %d characters, too long for QEMU's malta" % len(line))
        forward = "".join(",hostfwd=tcp:127.0.0.1:%d-%s.1:%d" % (x[0], self.net, x[1]) for x in ((SSH, 22), (TELNET, 23), (HTTP, 80), (HTTPS, 443)))
        cmd = ["qemu-system-mips", "-M", "malta", "-cpu", cpu, "-m", "128", "-nographic", "-vga", "none", "-no-reboot", "-serial", "stdio", "-monitor", "unix:%s/qemu,server=on,wait=off" % self.work, "-kernel", self.kernel, "-initrd", rd,
               "-drive", "if=ide,index=0,media=disk,format=raw,cache=writethrough,file=" + self.disk, "-append", line,
               "-netdev", "user,id=n,net=%s.0/24,host=%s.2,dhcpstart=%s.1%s" % (self.net, self.net, self.net, forward), "-device", "pcnet,netdev=n,romfile="]
        if extra:
            path = os.path.join(self.work, "extra")
            with open(path, "wb") as fh:
                fh.write(extra.ljust((len(extra) + 0xfffff) & ~0xfffff, b"\0"))
            cmd += ["-drive", "if=ide,index=1,media=disk,format=raw,file=" + path]
        self.out = open(self.log, "wb")
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=self.out, stderr=subprocess.STDOUT)

    def text(self):
        with open(self.log, "rb") as fh:
            return fh.read().decode("latin1").replace("\r", "")

    def gone(self, seconds=120):
        try:
            self.p.wait(seconds)
        except subprocess.TimeoutExpired:
            return False
        return True

    def drop(self):
        """Ends the shared connection of ssh(): the next command opens another."""
        sock = os.path.join(self.work, "mux")
        if os.path.exists(sock):
            subprocess.run(["ssh", "-S", sock, "-O", "exit", "root@127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            try:
                os.remove(sock)
            except OSError:
                pass

    def stop(self):
        self.drop()
        if self.p:
            self.p.kill()
            self.p.wait()

    def ssh(self, command, data=None, seconds=300):
        """One shared connection: the Pro stack accepts 6 new ones a minute."""
        sock = os.path.join(self.work, "mux")
        try:
            r = subprocess.run(["ssh", "-p", str(SSH), "-i", self.key, "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=20",
                                "-o", "BatchMode=yes", "-o", "ControlMaster=auto", "-o", "ControlPath=" + sock, "-o", "ControlPersist=600", "root@127.0.0.1", command],
                               input=data or b"", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=seconds)
        except subprocess.TimeoutExpired:
            if seconds > 30:                                     # wait_ssh asks by itself
                self.ask_console()
            raise
        return r.returncode, r.stdout.decode("latin1").strip()

    def wait_ssh(self, seconds=240):
        end = time.time() + seconds
        self.last_ssh = ""
        while time.time() < end and self.p.poll() is None:
            try:
                rc, out = self.ssh("echo up", seconds=30)
                if (rc, out) == (0, "up"):
                    return True
                self.last_ssh = "ssh rc=%s: %s" % (rc, out)
            except subprocess.TimeoutExpired:
                self.last_ssh = "ssh timeout"
            self.drop()                                          # opened while the network was being set up, it can be dead: all the next tries would go through it
            time.sleep(12)
        print("        last answer of SSH in %d s: %s" % (seconds, self.last_ssh or "none, the machine has stopped"), flush=True)
        if self.p.poll() is None:
            self.ask_console()
        return False

    def ask_console(self):
        """SSH does not answer (G10): what the system says on its serial port. At the end of text()."""
        try:
            with socket.create_connection(("127.0.0.1", SSH), 5) as s:
                s.settimeout(20)
                got = s.recv(40)
        except OSError as e:
            got = e
        print("        port of SSH: %r" % (got,), flush=True)
        begin = len(self.text())
        for line in ("uptime; ip -o addr show | cut -c1-90; ip neigh; netstat -lnt | grep -E ':(22|443) '; ps w | grep -E ' D |dropbea[r]|rc.d/[S]|udhcp[c]'",
                     "logread | grep -E 'dropbear|lan|i29-' | tail -n 12 | cut -c1-150; ls -l /etc/dropbear | cat; nft list chain inet fw4 i29_ratelimit | grep _rl; echo END-OF-CONSOLE"):
            try:
                self.p.stdin.write(line.encode() + b"\n")
                self.p.stdin.flush()
            except OSError:
                break
            time.sleep(5)
        if "\nEND-OF-CONSOLE" in self.text()[begin:]:
            return
        at = [re.search(r"pc=(\S+)", self.qemu("info registers")) for _ in range(3)]       # the system is stuck, and not only its network: where?
        print("        nor does it answer on its serial port. Its processor is at: %s" % ", ".join(x[1] if x else "?" for x in at), flush=True)

    def qemu(self, command):
        """What QEMU answers at its own prompt"""
        out = b""
        try:
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(2)
                s.connect(self.work + "/qemu")
                s.sendall(command.encode() + b"\n")
                more = b"?"
                while more:                                      # until it has nothing more to say: 2 s
                    more = s.recv(65536)
                    out += more
        except OSError:
            pass
        return out.decode("latin1")


class Telnet:
    """Enough of it for a login and commands on Tenda's telnetd."""

    def __init__(self, user, password, seconds=240):
        end = time.time() + seconds
        while True:
            try:
                self.s = socket.create_connection(("127.0.0.1", TELNET), 10)
                self.s.settimeout(5)
                self.buf = b""
                if self.until(b"login:", 20):
                    break
            except OSError:
                pass
            if time.time() > end:
                raise TimeoutError("no telnet")
            time.sleep(5)
        self.s.sendall(user.encode() + b"\n")
        self.until(b"assword:", 20)
        self.s.sendall(password.encode() + b"\n")
        self.ok = self.until(b"# ", 20)

    def until(self, what, seconds):
        end = time.time() + seconds
        while what not in self.buf:
            if time.time() > end:
                return False
            try:
                d = self.s.recv(4096)
            except TimeoutError:
                continue
            if not d:
                return False
            while b"\xff" in d:                                      # options: refuse them all
                i = d.index(b"\xff")
                if len(d) < i + 3:
                    d += self.s.recv(3)
                if d[i + 1] in (251, 253):
                    self.s.sendall(bytes([255, 254 if d[i + 1] == 251 else 252, d[i + 2]]))
                d = d[:i] + d[i + 3:]
            self.buf += d
        return True

    def run(self, command, seconds=120):
        """(exit code, output)"""
        self.buf = b""
        mark = "END%d" % (time.time() * 1000)
        self.s.sendall(("%s; echo %s''$?.\n" % (command, mark)).encode())
        import re
        end = time.time() + seconds
        while not re.search(mark.encode() + rb"(\d+)\.", self.buf):
            if time.time() > end or not self.until(b".", max(0.1, end - time.time())):
                return None, self.buf.decode("latin1")
            m = re.search(mark.encode() + rb"(\d+)\.", self.buf)
            if not m:
                self.buf = self.buf.replace(b".", b"\x01")
        m = re.search(mark.encode() + rb"(\d+)\.", self.buf)
        return int(m[1]), self.buf[:m.start()].replace(b"\x01", b".").decode("latin1").replace("\r", "")


def tenda_flash(image, uboot, rng):
    """A flash as it leaves the factory, with this Tenda-format firmware in it."""
    f = bytearray(b"\xff" * (16 * MIB))
    f[:len(uboot)] = uboot
    f[0x80000:0xC0000] = rng.randbytes(0x40000)
    f[0xC0000:0x100000] = b"\x1f\x8b" + rng.randbytes(0x3FFFE)
    f[0x100000:0x300000] = image[0x40:0x200040]
    f[0x300000:0x300000 + len(image) - 0x200040] = image[0x200040:]
    if struct.unpack(">I", image[0x40:0x44])[0] != 0x27051956:
        raise SystemExit("not a Tenda firmware file")
    return f
