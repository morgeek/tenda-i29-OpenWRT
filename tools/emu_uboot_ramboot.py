#!/usr/bin/env python3
"""The serial console session of docs/guides/UART_RAM_BOOT.md, typed into the real i29 boot loader in an emulator.

    pip install unicorn==2.0.1.post1 setuptools
    python3 tools/emu_uboot_ramboot.py [INITRAMFS.uImage] [--rescue rescue-ram.bin] [--ram-only] [dumps/2026-12-14]
    python3 tools/emu_uboot_ramboot.py --k6 i29-k6-ram.bin

--ram-only: only the RAM start of INITRAMFS (another image of the same procedure, such as i29-ram-debug.bin).
--k6: only the RAM start of the second kernel (research/kernel-6.12/k6), with its own commands (block emu:k6).

U-Boot's own code runs every command, over its own ARP and TFTP code, against a small TFTP server written here and a
simulated 16 MiB flash. The commands are read from the document, so the document cannot drift from what was tried.

Proves: ESC alone stops the countdown; the image arrives intact, is unpacked byte-identical and gets the expected
command line; flash is not written; a missing server, file or cable leaves the prompt usable and flash untouched; the two
commands that put Tenda's kernel and root file system back write exactly these two partitions.
Does not prove: the Ethernet driver and the LAN1 link of the board, nor that the kernel runs.
"""
import lzma
import os
import random
import re
import struct
import sys

args = sys.argv[1:]
ram_only = "--ram-only" in args
args = [a for a in args if a != "--ram-only"]
rescue_path = args.pop(args.index("--rescue") + 1) if "--rescue" in args else None
k6_path = args.pop(args.index("--k6") + 1) if "--k6" in args else None
image_path = next((a for a in args if os.path.isfile(a)), None)
sys.argv = [sys.argv[0]] + [a for a in args if os.path.isdir(a)]
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import emu_uboot_recovery as rec  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.mips_const import UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_PC, UC_MIPS_REG_RA, UC_MIPS_REG_T9  # noqa: E402

eu, check = rec.eu, rec.check
rec.relocate_every_board()
DOC = os.path.join(os.path.dirname(HERE), "docs", "guides", "UART_RAM_BOOT.md")
PC_MAC, PC_IP, I29_IP = bytes.fromhex("020000000002"), bytes([192, 168, 2, 2]), bytes([192, 168, 2, 1])
NETDEV = 0xACD80000
RAM_END = 0x05A00000
RAMOOPS = (0x07F00000, 0x00100000)  # research/kernel-6.12/debug/grx500_tenda_i29-debug.dts: 0x27f00000 for Linux        # above it: U-Boot itself, its stack and heap (it runs at an alias of phys 0x06000000)


def doc_commands(section):
    """The lines after the U-Boot prompt '# ' in the ```uboot block of a section."""
    text = open(DOC, encoding="utf-8").read()
    block = re.search(r"<!-- emu:%s -->\s*```uboot\n(.*?)```" % section, text, re.S)
    if not block:
        raise SystemExit("no ```uboot block for %s in %s" % (section, DOC))
    return [line[2:].strip() for line in block.group(1).splitlines() if line.startswith("# ")]


def checksum(data):
    total = sum(struct.unpack(">%dH" % (len(data) // 2), data))
    total = (total >> 16) + (total & 0xffff)
    return ~(total + (total >> 16)) & 0xffff


class Console(rec.Board):
    """A board stopped at the prompt, with a PC on the cable that runs a TFTP server."""

    def __init__(self, flash, files=None, cut_after=None):
        super().__init__(flash)
        self.files, self.cut_after, self.queue, self.sent, self.requests, self.xfer = files, cut_after, [], 0, [], None
        self.bootargs = None
        self.stub("memcpy", lambda e, a: (e.wr(a[0], e.rd(a[1], a[2])), a[0])[1])
        for name in ("eth_init", "eth_set_current"):
            self.stub(name, lambda e, a: 0)
        self.stub("eth_send", self._send)
        rx = eu.A("eth_rx")
        self.stubs.pop(rx, None)
        self.u.hook_add(UC_HOOK_CODE, self._receive, begin=rx, end=rx)
        self.stub("boot_selected_os", self._start)
        self.call("env_relocate")
        self.wr(NETDEV, b"LAN1".ljust(16, b"\0") + bytes.fromhex("020000000001"))
        self.w32(eu.A("eth_current"), NETDEV)
        self.w32(eu.A("load_addr"), int(self.getenv(b"loadaddr"), 16))

    def _start(self, _e, _a):
        self.kernel = b"started"
        return "STOP"

    def type(self, command):
        """One command at the prompt. Returns what U-Boot's shell returns."""
        self.wr(rec.BUF + 0x10000, command.encode() + b"\0")
        return self.call("run_command_list", (rec.BUF + 0x10000, 0xffffffff, 0))

    # --- the PC ---------------------------------------------------------------------------------------------------
    def _send(self, _e, a):
        if self.files is None:
            return 0                                     # no PC
        f = self.rd(a[0], a[1])
        kind = f[12:14]
        if kind == b"\x08\x06" and f[20:22] == b"\x00\x01" and f[38:42] == PC_IP:
            reply = f[14:20] + b"\x00\x02" + PC_MAC + PC_IP + f[22:28] + f[28:32]
            self.queue.append((f[6:12] + PC_MAC + b"\x08\x06" + reply).ljust(60, b"\0"))
        elif kind == b"\x08\x00" and f[23] == 17 and f[30:34] == PC_IP:
            sport, dport, length = struct.unpack(">HHH", f[34:40])
            self._tftp(f[6:12], sport, dport, f[42:34 + length])
        return 0

    def _udp(self, mac, dport, data):
        udp = struct.pack(">HHHH", 40069, dport, 8 + len(data), 0) + data
        head = struct.pack(">BBHHHBBH", 0x45, 0, 20 + len(udp), 1, 0x4000, 64, 17, 0) + PC_IP + I29_IP
        head = head[:10] + struct.pack(">H", checksum(head)) + head[12:]
        self.queue.append((mac + PC_MAC + b"\x08\x00" + head + udp).ljust(60, b"\0"))

    def _tftp(self, mac, sport, dport, p):
        op = struct.unpack(">H", p[:2])[0]
        if op == 1 and dport == 69:
            parts = p[2:].split(b"\0")
            name, options = parts[0].decode(), dict(zip(parts[2::2], parts[3::2]))
            self.requests.append(name)
            if name not in self.files:
                self._udp(mac, sport, struct.pack(">HH", 5, 1) + b"File not found\0")
                return
            data = self.files[name]
            size = int(options.get(b"blksize", b"512"))
            self.xfer = [data, size, 0]
            answer = b""
            for key, val in ((b"blksize", size), (b"timeout", options.get(b"timeout", b"5").decode()), (b"tsize", len(data))):
                if key in options:
                    answer += key + b"\0" + str(val).encode() + b"\0"
            if answer:
                self._udp(mac, sport, b"\x00\x06" + answer)
            else:
                self._block(mac, sport, 1)
        elif op == 4 and self.xfer:
            acked = struct.unpack(">H", p[2:4])[0]
            data, size, last = self.xfer
            if acked == last & 0xffff and last * size <= len(data) + (0 if last else 1):
                self._block(mac, sport, last + 1)

    def _block(self, mac, sport, number):
        data, size, _ = self.xfer
        if (number - 1) * size > len(data) or (self.cut_after is not None and number > self.cut_after):
            return
        self.xfer[2] = number
        self._udp(mac, sport, struct.pack(">HH", 3, number & 0xffff) + data[(number - 1) * size:number * size])

    def _receive(self, u, *_):
        target = u.reg_read(UC_MIPS_REG_RA)
        if self.queue:
            frame = self.queue.pop(0)
            self.wr(rec.RXBUF, frame)
            target = eu.A("net_process_received_packet")
            u.reg_write(UC_MIPS_REG_A0, rec.RXBUF)
            u.reg_write(UC_MIPS_REG_A1, len(frame))
            u.reg_write(UC_MIPS_REG_T9, target)
        u.reg_write(UC_MIPS_REG_PC, target)


def factory_flash():
    flash = rec.make_flash()
    flash[0xC0000:0x100000] = b"\xca" * 0x40000
    flash[0x300000:0x1000000] = random.randbytes(0xD00000)
    return flash


def test_countdown():
    print("=== the countdown: ESC, and nothing else, gives the prompt")
    for name, key, stops in (("ESC", 0x1b, True), ("Enter", 0x0d, False), ("space", 0x20, False), ("Ctrl-C", 0x03, False)):
        b = Console(factory_flash())
        hit = []
        b.stub("tstc", lambda e, a: 1)
        b.stub("getc", lambda e, a, k=key: k)
        b.stub("net_loop", lambda e, a: 0xffffffff)
        b.stub("run_command_list", lambda e, a: (hit.append(e.cstr(a[0])), "STOP")[1])
        b.w32(eu.A("stored_bootdelay") if "stored_bootdelay" in eu.SY else 0xA043D440 + rec.NEW_BASE - eu.BASE, 5)
        b.wr(rec.BUF + 0x10000, b"run flash_flash\0")
        b.call("autoboot_command", (rec.BUF + 0x10000,))
        check((not hit) == stops, "%s: %s" % (name, "prompt" if stops else "ignored, the normal boot goes on"))


def test_ram(image, section="ram", name="i29-ram.bin", title="RAM boot"):
    size, load, entry = struct.unpack(">III", image[12:24])
    raw = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(image[64:64 + size])
    print("=== %s: %d B over TFTP, unpacks to %d B at %#x" % (title, len(image), len(raw), load))
    flash = factory_flash()
    before = bytes(flash)
    b = Console(flash, {name: image})
    keep = random.randbytes(RAMOOPS[1])              # what a previous start left in the ramoops area
    b.wr(0xA0000000 | RAMOOPS[0], keep)
    for command in doc_commands(section):
        print("  # " + command)
        b.type(command)
        if command.startswith("tftpboot"):
            addr = int(command.split()[1], 16)
            phys = addr & 0x1fffffff
            check(b.requests == [name] and b.rd(addr, len(image)) == image, "image received intact at %#x" % addr)
            check(phys + len(image) <= RAM_END, "it ends at %#x, below U-Boot's own memory" % (phys + len(image)))
            check((load & 0x1fffffff) + len(raw) <= phys, "the unpacked kernel ends at %#x, below the image" % ((load & 0x1fffffff) + len(raw)))
    check(b.kernel is not None and not b.was_reset, "U-Boot starts the kernel")
    check(b.rd(0xA0000000 | RAMOOPS[0], RAMOOPS[1]) == keep,
          "the ramoops area of the debug image (%#x, 1 MiB) is left as it was by the whole session" % RAMOOPS[0])
    check(b.rd(load, len(raw)) == raw, "the kernel in RAM is byte-identical")
    line = b.getenv(b"bootargs").decode()
    print("  command line: " + re.sub(r"(ethaddr=\S{8})\S+", r"\1:..:..:..", line))
    check("ethaddr=" + rec.LIVE[b"ethaddr"].decode() in line and "mem=128M@512M" in line and "console=ttyLTQ0,115200" in line,
          "command line: console, the board's own MAC, 128 MiB")
    check("root=" not in line and "init=" not in line, "no root= nor init= of the stock system")
    check(not b.ops and bytes(flash) == before, "flash neither erased nor written")
    again = rec.power_on()
    check(again.kernel == rec.KERNEL[:12], "power off and on: the stock kernel starts")
    return raw, line


def test_ladder():
    """The lines for a start that fails: U-Boot takes them, even all together, and cuts nothing."""
    print("=== the lines to try when the kernel does not reach a shell")
    b = Console(factory_flash(), {})
    b.type(next(c for c in doc_commands("ram") if c.startswith("setenv")))
    first = b.getenv(b"bootargs").decode()
    lines = doc_commands("ladder")
    for command in lines:
        b.type(first and "setenv bootargs " + first)
        b.type(command)
        added = command.split("${bootargs} ")[1]
        got = b.getenv(b"bootargs").decode()
        check(got == first + " " + added, "... " + added)
    for command in lines:
        b.type(command)
    check(all(c.split("${bootargs} ")[1] in b.getenv(b"bootargs").decode() for c in lines) and not b.ops, "all together too (%d characters), flash not written" % len(b.getenv(b"bootargs")))


def test_rescue(image, real):
    raw, line = test_ram(image, "rescue", "i29-rescue.bin", "the rescue system from RAM")
    check("i29.why=network" in line and "i29.boot" not in line, "command line: started by a PC, and not by the boot guard")
    if not real:
        return
    dtb = raw[raw.rindex(b"\xd0\x0d\xfe\xed"):]
    check(b"tenda,i29\0" in dtb and b"tenda,i29-guard" not in dtb and b"bootstate" not in dtb, "device tree of Tenda's flash layout, not of the boot guard's")
    # partition nodes: name, then properties up to the next node; "read-only" is named in the strings block
    total, at, strings = struct.unpack(">III", dtb[4:16])
    words, parts, node = dtb[at:strings], {}, None
    pos = 0
    while pos < len(words):
        tok = struct.unpack(">I", words[pos:pos + 4])[0]
        pos += 4
        if tok == 1:
            end = words.index(b"\0", pos)
            node = words[pos:end].decode()
            pos = (end + 4) & ~3
            if node.startswith("partition@"):
                parts[node] = []
        elif tok == 3:
            length, off = struct.unpack(">II", words[pos:pos + 8])
            if node in parts:
                parts[node].append(dtb[strings + off:dtb.index(b"\0", strings + off)].decode())
            pos = (pos + 8 + length + 3) & ~3
        elif tok == 2:
            node = None
        elif tok == 9:
            break
    check(len(parts) == 6 and all("read-only" in p for p in parts.values()), "every one of its %d partitions is read-only" % len(parts))


def test_wifi(image):
    """The second file: where it lands, and what Linux will make of rd_start and rd_size (CONFIG_EVA address map of the port)."""
    print("=== RAM boot with the Wi-Fi firmware as a second file")
    cpio = b"070701" + random.randbytes(1_866_746)
    flash = factory_flash()
    b = Console(flash, {"i29-ram.bin": image, "i29-wifi.cpio": cpio})
    for command in doc_commands("wifi"):
        print("  # " + command)
        b.type(command)
    size, load = struct.unpack(">II", image[12:20])
    raw = struct.unpack("<Q", image[69:77])[0]
    line = b.getenv(b"bootargs").decode()
    start, length = (int(re.search(r"\b%s=(0x[0-9a-fA-F]+)" % k, line)[1], 16) for k in ("rd_start", "rd_size"))
    phys = start - 0x60000000                        # PAGE_OFFSET 0x60000000 is the first byte of RAM
    check(b.kernel is not None and length == len(cpio), "U-Boot starts the kernel; rd_size = %d, the size of the second file" % length)
    check(phys & 0xfff == 0 and b.rd(phys, length) == cpio, "rd_start, as Linux translates it, is where the second file is")
    uncached = [c for c in doc_commands("wifi") if "wifi.cpio" in c][0].split()[1]
    check(int(uncached, 16) >> 29 == 5, "it is written uncached (%s): Linux sees this memory at another physical address" % uncached)
    check((load & 0x1fffffff) + raw + 0x400000 + 0x1A00000 + 0x2000 <= phys and phys + length <= RAM_END,
          "clear of the kernel, of the 26 MiB that Linux reserves after it before it protects this file, and of U-Boot")
    check((0x84000000 & 0x1fffffff) + 64 + size <= phys, "the first file ends before it")
    check(not b.ops, "flash not written")


def test_trouble(image):
    print("=== when something goes wrong: back at the prompt, flash untouched")
    fetch = [c for c in doc_commands("ram") if c.startswith("tftpboot")][0]
    for name, files, cut in (("no PC on the cable", None, None), ("file missing on the server", {}, None),
                             ("cable pulled in the middle", {"i29-ram.bin": image}, 40)):
        flash = factory_flash()
        b = Console(flash, files, cut)
        failed = b.type(fetch) != 0
        check(failed and not b.ops and not b.was_reset and b.type("version") == 0,
              "%s: tftpboot gives up after about %d s, the prompt still answers" % (name, b.now // 1000))
    bad = bytearray(image)
    bad[len(bad) // 2] ^= 1
    flash = factory_flash()
    b = Console(flash, {"i29-ram.bin": bytes(bad)})
    for command in doc_commands("ram"):
        b.type(command)
    check(b.kernel is None and not b.ops, "damaged image: bootm refuses it%s" % (" and resets" if b.was_reset else ", back at the prompt"))


def test_restore():
    print("=== way back to Tenda's system, only if its kernel or root file system was overwritten")
    # The factory file as the document cuts it: 64-byte wrapper, 2 MiB kernel, root file system
    factory = random.randbytes(64) + rec.make_uimage(rec.KERNEL).ljust(0x200000, b"\xff") + b"hsqs" + random.randbytes(8_762_546)
    cut = [(int(m[0]) * 64, int(m[1]) * 64 if m[1] else None) for m in
           re.findall(r"^dd if=\S+ of=\S+ bs=64 skip=(\d+)(?: count=(\d+))?", open(DOC, encoding="utf-8").read(), re.M)]
    kernel, rootfs = (factory[at:at + n if n else None] for at, n in cut)
    check(len(kernel) == 0x200000 and kernel[:4] == b"\x27\x05\x19\x56" and rootfs[:4] == b"hsqs", "dd commands of the document cut the factory file right")
    commands = doc_commands("restore")
    flash = factory_flash()
    flash[0x100000:0xF00000] = random.randbytes(0xE00000)
    before = bytes(flash)
    b = Console(flash, {"uImage": kernel, "rootfs": rootfs})
    for command in commands:
        print("  # " + command)
        if command != "reset":
            b.type(command)
    check(bytes(flash[0x100000:0x300000]) == kernel and bytes(flash[0x300000:0x300000 + len(rootfs)]) == rootfs,
          "kernel at 0x100000 and root file system at 0x300000, byte for byte")
    check(bytes(flash[:0x100000]) == before[:0x100000] and bytes(flash[0xF00000:]) == before[0xF00000:],
          "U-Boot, its environment, the calibration and the last 1 MiB untouched")
    for name, files, cut in (("no PC", None, None), ("file missing", {}, None), ("cable pulled", {"uImage": kernel, "rootfs": rootfs}, 40)):
        flash = factory_flash()
        b = Console(flash, files, cut)
        for command in commands:
            if command != "reset":
                b.type(command)
        check(not b.ops, "%s: nothing erased" % name)


def test_door():
    print("=== a shell without password on Tenda's own system")
    flash = factory_flash()
    b = Console(flash)
    b.w32(eu.A("load_addr"), int(b.getenv(b"loadaddr"), 16))
    for command in doc_commands("door"):
        print("  # " + command)
        b.type(command)
    line = b.getenv(b"bootargs").decode()
    check(b.kernel is not None and line.split()[-1] == "init=/bin/sh" and "root=/dev/mtdblock6" in line, "Tenda's kernel starts from the flash, with init=/bin/sh last: the one Linux uses")
    check(not b.ops, "flash not written")


def synthetic():
    """About the size of the real initramfs image: 8 MB over the cable, far more than 8 MiB unpacked, which loadaddr cannot take."""
    return rec.make_uimage(b"LINUX-6.12-RAM-TEST" + b"".join(random.randbytes(1600) + bytes(2496) for _ in range(5000)))


if __name__ == "__main__":
    random.seed(1)
    test_countdown()
    if k6_path:
        _, k6_line = test_ram(open(k6_path, "rb").read(), "k6", "i29-k6.bin", "the second kernel (K6) from RAM")
        check(" earlycon " in " %s " % k6_line and "i29.why=network" in k6_line,
              "command line: earlycon (K6 has no early console of its own), and the rescue system's login by the cable")
        print("\n%s" % ("ALL OK" if not rec.failures else "%d FAILURE(S)" % len(rec.failures)))
        sys.exit(1 if rec.failures else 0)
    img = open(image_path, "rb").read() if image_path else synthetic()
    test_ram(img)
    if ram_only:
        print("\n%s" % ("ALL OK" if not rec.failures else "%d FAILURE(S)" % len(rec.failures)))
        sys.exit(1 if rec.failures else 0)
    small = rec.make_uimage(b"LINUX-6.12" + random.randbytes(300_000))
    test_wifi(img)
    test_ladder()
    test_rescue(open(rescue_path, "rb").read() if rescue_path else rec.make_uimage(b"LINUX-6.12-RESCUE" + random.randbytes(2_000_000)), bool(rescue_path))
    test_trouble(small)
    test_restore()
    test_door()
    print("\n%s" % ("ALL OK" if not rec.failures else "%d FAILURE(S)" % len(rec.failures)))
    sys.exit(1 if rec.failures else 0)
