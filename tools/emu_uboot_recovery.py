#!/usr/bin/env python3
"""Offline safety tests of the i29 boot loader: lost environment, bad kernel, network recovery.

    pip install unicorn
    python3 tools/emu_uboot_recovery.py [dumps/2026-12-14]

Runs the real U-Boot code (uboot_main.bin) in the Unicorn emulator of tools/emu_uboot.py, against a
simulated 16 MiB flash. Nothing here talks to a router. Exit code 1 if an expectation fails.

Proves: which variables U-Boot takes from flash, what boots when the environment is lost or the
kernel is bad, and what a TENDA_UPGRADE transfer erases and writes, complete or interrupted.
Does not prove: the Ethernet driver, the LAN1 socket link, real flash timings, or Linux itself.
"""
import lzma
import os
import random
import struct
import sys
import zlib

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DUMPS = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "dumps", "2026-12-14")
if not os.path.exists(os.path.join(DUMPS, "uboot_main.bin")):
    sys.exit("Tenda's U-Boot is not in the tree: run python3 tools/uboot_dump.py first (dumps/README.md)")
sys.argv = [sys.argv[0], os.path.join(DUMPS, "uboot_main.bin"), os.path.join(DUMPS, "syms.json")]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import emu_uboot as eu  # noqa: E402  (reads its inputs from sys.argv)
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.mips_const import (UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3,  # noqa: E402
                                UC_MIPS_REG_GP, UC_MIPS_REG_K0, UC_MIPS_REG_PC, UC_MIPS_REG_RA, UC_MIPS_REG_SP,
                                UC_MIPS_REG_T9, UC_MIPS_REG_V0)

# Work area high in RAM (phys 0x0cxxxxxx): a full firmware image is loaded at 0x80800000.
GD, FLASH, STACK, HEAP, BUF = 0xace00000, 0xace10000, 0xacf00000, 0xacb00000, 0xacd00000
TXBUF, REQBUF, RXBUF = 0xacc00000, 0xacc20000, 0xacc10000
F_READ, F_WRITE, F_ERASE = 0xa0701000, 0xa0701010, 0xa0701020     # fake spi_flash methods
STATE, RESTORE_FLAG = 0xa0440870, 0xa043be3c
ENV = 0x2000
failures = []


def check(ok, what):
    print(("  ok:   " if ok else "  FAIL: ") + what)
    if not ok:
        failures.append(what)


def make_env(variables, flag):
    body = (b"\0".join(k + b"=" + v for k, v in variables.items()) + b"\0\0").ljust(ENV - 5, b"\0")
    return struct.pack(">I", zlib.crc32(body)) + bytes([flag]) + body


def make_uimage(payload, corrupt=None, name=b"synthetic"):
    comp = lzma.compress(payload, format=lzma.FORMAT_ALONE, filters=[{"id": lzma.FILTER_LZMA1, "dict_size": 1 << 20}])
    comp = comp[:5] + struct.pack("<Q", len(payload)) + comp[13:]
    head = struct.pack(">IIIIIIIBBBB32s", 0x27051956, 0, 0, len(comp), 0xa0020000, 0xa0020000,
                       zlib.crc32(comp), 5, 5, 2, 3, name.ljust(32, b"\0"))
    img = bytearray(head[:4] + struct.pack(">I", zlib.crc32(head)) + head[8:] + comp)
    if corrupt:
        img[{"magic": 0, "header": 9, "data": len(img) - 3}[corrupt]] ^= 0x55
    return bytes(img)


# On the board U-Boot first moves itself to the top of RAM. relocate_every_board() does the same, with its own
# relocate_code(): at its link address (phys 0x400000) an unpacked kernel would overwrite it.
NEW_BASE, LINK_GP = 0xA6000000, 0xA0443E40
link_address, link_stubs = eu.A, eu.common_stubs


def _relocate(board):
    eu.A = link_address
    board.wr(eu.BASE, eu.D)                 # the emulator cleared .bss, which overlays the relocation table
    # One hook per replaced function, not one over all the code: unpacking a kernel then runs about 100 times faster.
    hooked, stub = set(), board.stub

    def stub_and_hook(name_or_addr, fn):
        stub(name_or_addr, fn)
        addr = eu.A(name_or_addr) if isinstance(name_or_addr, str) else name_or_addr
        if NEW_BASE <= addr < NEW_BASE + 0x50000 and addr not in hooked:
            hooked.add(addr)
            board.u.hook_add(UC_HOOK_CODE, board._code, begin=addr, end=addr)
            board.u.ctl_remove_cache(addr, addr + 4)
    board.stub = stub_and_hook
    eu.A = lambda name: link_address(name) + NEW_BASE - eu.BASE
    board.stub("board_init_r", lambda _e, _a: "STOP")
    board.u.reg_write(UC_MIPS_REG_GP, LINK_GP)
    board.call(link_address("relocate_code"), (STACK, GD, NEW_BASE))
    if board.u.reg_read(UC_MIPS_REG_PC) != eu.A("board_init_r"):
        raise SystemExit("relocation of U-Boot failed")
    board.wr(eu.BASE, b"\0" * len(eu.D))     # nothing may still run from the old copy
    link_stubs(board)


def relocate_every_board():
    eu.common_stubs = _relocate


class Board(eu.Emu):
    """U-Boot after relocation, with a simulated SPI NOR."""

    def __init__(self, flash):
        super().__init__()
        self.u.mem_map(0x01000000, 0x0d000000)
        self.flash, self.ops, self.kernel, self.was_reset = flash, [], None, False
        eu.common_stubs(self)
        for name in ("run_command", "run_command_list", "do_reset", "do_flash", "upgrade_flashing"):
            self.stubs.pop(eu.A(name), None)
        self.stub("do_reset", lambda e, a: (setattr(e, "was_reset", True), "STOP")[1])
        for name in ("lq_serial_setbrg", "flush_cache", "flush_dcache_range", "flush_scache_range",
                     "invalidate_dcache_range", "invalidate_scache_range", "bootm_disable_interrupts", "arch_preboot_os"):
            self.stub(name, lambda e, a: 0)
        self.w32(GD + 4, 0x383)        # gd->flags: relocated, console and malloc ready
        self.w32(GD + 0x24, 1)         # gd->env_valid, as env_init() sets it
        self.call("mem_malloc_init", (HEAP, 0x200000))
        for off, val in ((0x0c, 0x1000000), (0x10, 256), (0x14, 0x10000), (0x18, 0x10000),
                         (0x30, F_READ), (0x34, F_WRITE), (0x38, F_ERASE)):
            self.w32(FLASH + off, val)
        self.stub("spi_flash_probe", lambda e, a: FLASH)
        self.stub("spi_flash_free", lambda e, a: 0)
        self.stub(F_READ, lambda e, a: e.wr(a[3], bytes(e.flash[a[1]:a[1] + a[2]])))
        self.stub(F_WRITE, self._write)
        self.stub(F_ERASE, self._erase)
        self.stub("boot_selected_os", lambda e, a: (setattr(e, "kernel", e.rd(0xa0020000, 12)), "STOP")[1])

    @staticmethod
    def _write(e, a):
        e.ops.append(("write", a[1], a[2]))
        e.flash[a[1]:a[1] + a[2]] = e.rd(a[3], a[2])

    @staticmethod
    def _erase(e, a):
        e.ops.append(("erase", a[1], a[2]))
        e.flash[a[1]:a[1] + a[2]] = b"\xff" * a[2]

    def call(self, fn, args=(), max_insn=0):
        addr = eu.A(fn) if isinstance(fn, str) else fn
        for reg, val in zip((UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3), list(args) + [0] * 4):
            self.u.reg_write(reg, val)
        for reg, val in ((UC_MIPS_REG_SP, STACK), (UC_MIPS_REG_RA, eu.RET), (UC_MIPS_REG_T9, addr), (UC_MIPS_REG_K0, GD)):
            self.u.reg_write(reg, val)
        self.u.emu_start(addr, 0, count=max_insn)
        return self.u.reg_read(UC_MIPS_REG_V0)

    def getenv(self, name):
        self.wr(BUF, name + b"\0")
        ptr = self.call("getenv", (BUF,))
        return self.rd(ptr, 700).split(b"\0")[0] if ptr else None


# The environment of a real i29 names one router (MAC, serial number, PIN), so it is not in the repository. This one has
# the same format and the factory values that the tests look at, with a made-up MAC.
LIVE = {
    b"baudrate": b"115200", b"bootcmd": b"run flash_flash", b"bootdelay": b"5", b"console": b"ttyLTQ0",
    b"flash_flash": b"sf probe 1 25000000; sf read ${loadaddr} 100000 200000;run addmisc;bootm ${loadaddr}",
    b"gatewayip": b"192.162.1.1", b"ipaddr": b"192.168.1.1", b"serverip": b"192.168.1.66", b"loadaddr": b"0x80800000",
    b"rootfsmtd": b"/dev/mtdblock6", b"ethaddr": b"58:D9:D5:00:00:20", b"RestoreFlag": b"1",
}
MTD2 = make_env(LIVE, 0x12).ljust(0x20000, b"\xff")
BLANK = b"\xff" * len(MTD2)
KERNEL = b"STOCK-KERNEL" * 4000


def make_flash(mtd2=MTD2, kernel=make_uimage(KERNEL)):
    flash = bytearray(b"\xff" * 0x1000000)
    flash[0x80000:0x80000 + len(mtd2)] = mtd2
    flash[0x100000:0x100000 + len(kernel)] = kernel
    return flash


def power_on(**kw):
    board = Board(make_flash(**kw))
    board.call("env_relocate")
    board.mac_is_own = board.getenv(b"ethaddr") == LIVE[b"ethaddr"]
    board.bootcmd = board.getenv(b"bootcmd")
    board.w32(eu.A("load_addr"), int(board.getenv(b"loadaddr"), 16))
    board.wr(BUF + 0x10000, board.bootcmd + b"\0")
    board.call("run_command_list", (BUF + 0x10000, 0xffffffff, 0))
    board.bootargs = board.getenv(b"bootargs") if board.kernel else b""
    return board


def test_environment():
    print("=== U-Boot takes only ethaddr from the flash environment")
    changed = dict(LIVE)
    changed.update({b"bootcmd": b"echo HIJACKED", b"ipaddr": b"10.0.0.1", b"flash_flash": b"echo HIJACKED"})
    for flag in (1, 0x12, 0xff):
        board = Board(make_flash(mtd2=make_env(changed, flag).ljust(len(MTD2), b"\xff")))
        board.call("env_relocate")
        check(board.getenv(b"bootcmd") == b"run flash_flash" and b"sf read" in board.getenv(b"flash_flash")
              and board.getenv(b"ipaddr") == b"192.168.2.1", "bootcmd/flash_flash/ipaddr in flash are ignored (flag 0x%02x)" % flag)
        check(board.getenv(b"ethaddr") == LIVE[b"ethaddr"], "ethaddr in flash is used (flag 0x%02x)" % flag)
    print("=== a lost environment still boots the stock kernel")
    half = bytes(MTD2[:0x1000]) + BLANK[0x1000:]
    for name, mtd2, own in (("as today", MTD2, True), ("erased", BLANK, False), ("half written", half, False),
                            ("all zero", bytes(len(MTD2)), False),
                            ("valid copy 2 only", BLANK[:ENV] + bytes(MTD2[:ENV]) + BLANK[2 * ENV:], True)):
        b = power_on(mtd2=mtd2)
        check(b.kernel == KERNEL[:12] and not b.ops and b"root=/dev/mtdblock6" in b.bootargs and b.mac_is_own == own,
              "environment %s: kernel starts, %s MAC, flash not written" % (name, "own" if own else "default"))


def test_bad_kernel():
    print("=== a bad kernel never writes flash; the board stays reachable at the next power-on")
    big = make_uimage(KERNEL[:12] + random.randbytes(0x200000 + 50000))
    for name, kernel, reset in (("bad magic", make_uimage(KERNEL, "magic"), False), ("bad header CRC", make_uimage(KERNEL, "header"), False),
                                ("bad data CRC", make_uimage(KERNEL, "data"), True), ("erased partition", b"", False),
                                ("image larger than 2 MiB", big, True)):
        b = power_on(kernel=kernel)
        check(b.kernel is None and not b.ops and b.was_reset == reset,
              "%s: refused, %s" % (name, "U-Boot resets (loops through the listener)" if reset else "U-Boot stops at its prompt"))


def frame(ethertype, kind, data=b"", last=False, restore=0):
    p = bytearray(0x44e)
    p[0:14] = b"TENDA_UPGRADE\0"
    struct.pack_into(">HHH", p, 0x22, kind, 2 if last else 0, restore)
    p[0x4c:0x4c + len(data)] = data
    struct.pack_into(">H", p, 0x44c, len(data))
    return eu.ROUTER + eu.PC + struct.pack(">H", ethertype) + bytes(p)


def transfer(image, restore=0, ms=1.0, start=0, resync=False, edit=None, flash=None):
    """Send image to the listener, on a flash made of 0xa5 or on the given one. ms = time per acknowledged chunk; start = U-Boot uptime at the request."""
    flash = bytearray(b"\xa5" * 0x1000000) if flash is None else flash
    low = bytes(flash[:0x100000])
    b = Board(flash)
    b.call("env_relocate")
    b.w32(eu.A("load_addr"), 0x80800000)
    b.w32(eu.A("net_tx_packet"), TXBUF)
    b.wr(eu.A("net_ethaddr"), eu.ROUTER)
    chunks = [image[i:i + 1024] for i in range(0, len(image), 1024)]
    frames = [frame(0x5252, 2, c, i == len(chunks) - 1) for i, c in enumerate(chunks)]
    frames = edit(frames) if edit else frames
    ctx = {"t": float(start), "i": 0, "wait": resync, "result": None}
    b.stub("get_timer", lambda e, a: (int(ctx["t"]) - a[0]) & 0xffffffff)
    b.stub("memcpy", lambda e, a: (e.wr(a[0], e.rd(a[1], a[2])), a[0])[1])
    b.stub("eth_send", lambda e, a: 0)
    for name, res in (("upgrade_led_on", "failed"), ("upgrade_led_blink", "success")):
        b.stub(name, (lambda r: lambda e, a: (ctx.update(result=r), "STOP")[1])(res))
    rx = eu.A("eth_rx")
    b.stubs.pop(rx, None)
    moved = eu.A("load_addr") - link_address("load_addr")      # where U-Boot has put itself, if it has

    def on_rx(u, *_):
        target = u.reg_read(UC_MIPS_REG_RA)
        if ctx["wait"]:
            if b.r32(STATE + moved) == 0:          # first window expired: the new request gets a full 15 s
                ctx["wait"] = False
                b.w32(RESTORE_FLAG + moved, restore)
                b.w32(STATE + moved, 1)
            else:
                ctx["t"] += 50
        elif ctx["i"] < len(frames):
            b.wr(RXBUF, frames[ctx["i"]])
            ctx["i"] += 1
            ctx["t"] += ms
            target = eu.A("upgrade_data_handler")
            u.reg_write(UC_MIPS_REG_A0, RXBUF)
            u.reg_write(UC_MIPS_REG_T9, target)
        else:
            ctx["t"] += 50
        u.reg_write(UC_MIPS_REG_PC, target)
    b.u.hook_add(UC_HOOK_CODE, on_rx, begin=rx, end=rx)
    b.wr(REQBUF, frame(0x5151, 1, restore=restore))
    b.call("upgrade_request", (REQBUF,))
    payload = image[0x40:]
    written = bytes(flash[0x100000:0x100000 + len(payload)]) == payload
    low_intact = flash[:0x100000] == low
    return ctx["result"], b.ops, written, low_intact


def test_listener():
    print("=== TENDA_UPGRADE listener: what a transfer erases and writes")
    small = bytes(0x40) + b"\x27\x05\x19\x56" + random.randbytes(600 * 1024)
    for restore, size in ((0, 0xc00000), (1, 0xe00000)):
        res, ops, written, low = transfer(small, restore)
        check(res == "success" and written and low and ops == [("erase", 0x100000, size), ("write", 0x100000, len(small))],
              "complete transfer, restore_flag %d: image written at 0x100000 (+64 stray bytes), first 1 MiB intact" % restore)
    for name, kw in (("cable pulled mid-transfer", {"edit": lambda f: f[:300]}), ("last chunk never sent", {"edit": lambda f: f[:-1]}),
                     ("too slow (more than 15 s)", {"ms": 30.0})):
        res, ops, _, _ = transfer(small, **kw)
        check(res == "failed" and not ops, "%s: failed, flash untouched" % name)
    for name, edit in (("lost", lambda f: f[:200] + f[201:]), ("duplicated", lambda f: f[:200] + f[199:])):
        res, ops, written, low = transfer(small, edit=edit)
        check(res == "success" and not written and low,
              "one chunk %s: U-Boot does NOT notice and flashes a bad image (the sender must check the ack counter)" % name)
    full = bytes(0x40) + b"\x27\x05\x19\x56" + random.randbytes(10962746 - 0x44)
    check(transfer(full, 1, start=8000)[:2] == ("failed", []), "factory-size image requested 8 s after start: first window too short, flash untouched")
    res, _, written, low = transfer(full, 1, start=8000, resync=True)
    check(res == "success" and written and low, "same, after waiting for the first timeout: complete at 1 ms per chunk")


if __name__ == "__main__":
    random.seed(1)
    test_environment()
    test_bad_kernel()
    test_listener()
    print("\n%s" % ("ALL OK" if not failures else "%d FAILURE(S)" % len(failures)))
    sys.exit(1 if failures else 0)
