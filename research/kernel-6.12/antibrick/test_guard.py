#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The boot guard under the real i29 boot loader, in an emulator.

    pip install unicorn==2.0.1.post1 setuptools      # 2.1.4 crashes on this test
    python3 test_guard.py out/guard.img [dumps/2026-12-14]

The board is the one of tools/emu_uboot_recovery.py, made closer to the i29: 128 MiB of RAM that repeats at
128 MiB (U-Boot believes in 224 MiB and runs in the repeated part), U-Boot moved there by its own
relocate_code(), and a flash where a write can only clear bits. Each test is a power-on: U-Boot's own bootcmd
reads 0x100000 and starts the guard, which calls U-Boot back.

Does not prove: the real SPI and network drivers, the timing, the button and LED pins, or any kernel.
"""
import ctypes
import os
import random
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
GUARD = open(sys.argv[1], "rb").read()
sys.argv = [sys.argv[0]] + sys.argv[2:3]
sys.path.insert(0, os.path.join(REPO, "tools"))
import emu_uboot_recovery as rec  # noqa: E402
from unicorn import UC_ARCH_MIPS, UC_HOOK_CODE, UC_HOOK_MEM_INVALID, UC_HOOK_MEM_WRITE, UC_MODE_32, UC_MODE_BIG_ENDIAN, UC_MODE_MIPS32, UC_PROT_ALL, Uc  # noqa: E402
from unicorn.mips_const import (UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3, UC_MIPS_REG_GP, UC_MIPS_REG_K0,  # noqa: E402
                                UC_MIPS_REG_RA, UC_MIPS_REG_SP, UC_MIPS_REG_T9, UC_MIPS_REG_V0)

eu, check = rec.eu, rec.check
L = {m.group(1): int(m.group(2), 0) for m in re.finditer(r"#define (\w+)\s+(0x[0-9a-fA-F]+|\d+)\b", open(os.path.join(HERE, "layout.h")).read())}
link = eu.A
MIB = 1 << 20
TOP = 0x8e000000                      # where this U-Boot moves itself (its own reserve functions, run in the emulator)
SP, HEAP, GD = 0x8dbfde00, 0x8dbfe000, 0x8dbfdf2c
FLASHDEV, SBUF, RET = 0x8da00000, 0x8da10000, 0x80001000
GPIO1 = 0x16c00100


def moved(name):
    return (link(name) - eu.BASE) + TOP


class PowerCut(Exception):
    pass


class Board(rec.Board):
    relocated = None

    def __init__(self, flash, button=False, cut=None, tftp=None, listener=None, bad_reads=0):  # noqa: the parents' __init__ are replaced on purpose
        u = self.u = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 + UC_MODE_BIG_ENDIAN)
        self.ram = (ctypes.c_ubyte * (128 * MIB + 0x10000))()
        base = (ctypes.addressof(self.ram) + 0xffff) & ~0xffff
        u.mem_map_ptr(0, 128 * MIB, UC_PROT_ALL, ctypes.c_void_p(base))
        u.mem_map_ptr(128 * MIB, 128 * MIB, UC_PROT_ALL, ctypes.c_void_p(base))          # the same RAM again
        u.mem_map(0x16c00000, 0x100000)
        self.now, self.log, self.calls, self.tx, self.stubs = 0, [], [], [], {}
        self.flash, self.ops, self.started, self.was_reset, self.error = flash, [], None, False, None
        self.cut, self.tftp, self.listener, self.net, self.leds = cut, tftp, listener, [], []
        self.bad_reads = bad_reads                                       # so many reads of the boot records fail
        u.hook_add(UC_HOOK_CODE, self._code, begin=RET, end=RET)
        u.hook_add(UC_HOOK_MEM_WRITE, self._gpio, begin=0xb6c00140, end=0xb6c00148)
        u.hook_add(UC_HOOK_MEM_INVALID, lambda *a: (self.log.append("BAD ACCESS %#x" % a[2]), False)[1])
        self.w32(0xa0000000 + GPIO1 + 4, 0 if button else 4)
        eu.RET = RET
        if Board.relocated is None:                                       # once: U-Boot moves itself
            self.wr(eu.BASE, eu.D)
            eu.A = link
            self.stub(moved("board_init_r"), lambda _e, _a: "STOP")
            u.reg_write(UC_MIPS_REG_GP, 0xa0443e40)
            self.call(link("relocate_code"), (SP, GD, TOP))
            Board.relocated = self.rd(TOP, 0x50000)
            return
        eu.A = moved
        self.wr(TOP, Board.relocated)
        self.wr(eu.BASE, b"\xee" * len(eu.D))                           # nothing may still run from the old copy
        eu.common_stubs(self)
        for name in ("run_command", "run_command_list", "do_reset", "do_flash", "upgrade_flashing"):
            self.stubs.pop(moved(name), None)
        self.stub("do_reset", lambda e, a: (setattr(e, "was_reset", True), "STOP")[1])
        for name in ("lq_serial_setbrg", "flush_cache", "flush_dcache_range", "flush_scache_range", "invalidate_dcache_range",
                     "invalidate_scache_range", "bootm_disable_interrupts", "arch_preboot_os"):
            self.stub(name, lambda e, a: 0)
        for name in ("memcpy", "memmove"):                                # same result, thousands of times faster
            self.stub(name, lambda e, a: (e.wr(a[0], e.rd(a[1], a[2])), a[0])[1])
        self.stub("memset", lambda e, a: (e.wr(a[0], bytes([a[1] & 0xff]) * a[2]), a[0])[1])
        self.w32(GD + 4, 0x383)
        self.w32(GD + 0x24, 1)
        self.w32(GD + 0x30, 0x0e000000)
        self.call("mem_malloc_init", (HEAP, TOP - HEAP))
        self.call("jumptable_init")
        methods = (RET + 0x10, RET + 0x20, RET + 0x30)
        for off, val in ((0x0c, 0x1000000), (0x10, 256), (0x14, 0x10000), (0x18, 0x10000), (0x30, methods[0]), (0x34, methods[1]), (0x38, methods[2])):
            self.w32(FLASHDEV + off, val)
        self.stub("spi_flash_probe", lambda e, a: FLASHDEV)
        self.stub("spi_flash_free", lambda e, a: 0)
        self.stub(methods[0], self._read)
        self.stub(methods[1], self._write)
        self.stub(methods[2], self._erase)
        self.stub("boot_selected_os", self._kernel)
        self.stub("net_loop", self._net)

    def stub(self, name_or_addr, fn):                                     # one hook per function: a hook on all the code is very slow
        addr = eu.A(name_or_addr) if isinstance(name_or_addr, str) else name_or_addr
        if addr not in self.stubs:
            self.u.hook_add(UC_HOOK_CODE, self._code, begin=addr, end=addr)
        self.stubs[addr] = (name_or_addr, fn)

    def call(self, fn, args=(), max_insn=0):
        addr = eu.A(fn) if isinstance(fn, str) else fn
        for reg, val in zip((UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3), list(args) + [0] * 4):
            self.u.reg_write(reg, val)
        for reg, val in ((UC_MIPS_REG_SP, SP), (UC_MIPS_REG_RA, RET), (UC_MIPS_REG_T9, addr), (UC_MIPS_REG_K0, GD)):
            self.u.reg_write(reg, val)
        self.u.emu_start(addr, 0, count=max_insn)
        if self.error:
            raise self.error
        return self.u.reg_read(UC_MIPS_REG_V0)

    def getenv(self, name):
        self.wr(SBUF, name + b"\0")
        ptr = self.call("getenv", (SBUF,))
        return self.rd(ptr, 700).split(b"\0")[0] if ptr else None

    def _gpio(self, _u, _acc, addr, _size, value, _):
        lit = {3: "green", 4: "red"}
        self.leds += [(lit[b], addr & 0xf == 4) for b in lit if value >> b & 1]

    def _flash_op(self, kind, off, data):
        self.ops.append((kind, off, len(data)))
        stop = self.cut is not None and len(self.ops) == self.cut[0]
        if stop:                                                          # the power goes in the middle of it
            data = data[:int(len(data) * self.cut[1])]
        for i, v in enumerate(data):
            self.flash[off + i] = v if kind == "erase" else self.flash[off + i] & v
        if stop:
            self.error = PowerCut()
            return "STOP"
        return 0

    @staticmethod
    def _read(e, a):
        if a[1] == L["STATE_OFF"] and e.bad_reads:
            e.bad_reads -= 1
            return 0xfffffffb                                             # -EIO, and nothing in memory
        e.wr(a[3], bytes(e.flash[a[1]:a[1] + a[2]]))
        return 0

    @staticmethod
    def _write(e, a):
        return e._flash_op("write", a[1], e.rd(a[3], a[2]))

    @staticmethod
    def _erase(e, a):
        return e._flash_op("erase", a[1], b"\xff" * a[2])

    @staticmethod
    def _kernel(e, a):
        e.started = e.rd(0xa0020000, 16)
        return "STOP"

    @staticmethod
    def _net(e, a):
        if a[0] == 14:
            e.net.append("listener")
            if e.listener and e.net.count("listener") >= e.listener:
                return "STOP"
            return 0xffffffff
        name = e.cstr(moved("net_boot_file_name"))
        e.net.append("tftp " + name)
        data = e.tftp(len(e.net)) if e.tftp else None
        if data is None:
            return 0xffffffff
        e.wr(e.r32(moved("load_addr")), data)
        return len(data)

    def power_on(self):
        self.call("env_relocate")
        self.w32(moved("load_addr"), 0x80800000)
        self.wr(SBUF + 0x1000, self.getenv(b"bootcmd") + b"\0")
        self.call("run_command_list", (SBUF + 0x1000, 0xffffffff, 0))
        self.bootargs = (self.getenv(b"bootargs") or b"").decode() if self.started else ""
        return self


def image(tag, size=40000, corrupt=None):
    name = b"i29 rescue system %d layout %d" % (L["BOOT_VERSION"], L["LAYOUT_VERSION"]) if tag == b"RESCUE" else b"synthetic"
    return rec.make_uimage(tag.ljust(16, b".") + random.randbytes(size), corrupt, name)


MAIN, RESCUE, NET = image(b"MAIN"), image(b"RESCUE"), image(b"NET-RESCUE")


def make_flash(main=MAIN, rescue=RESCUE, state=b""):
    f = rec.make_flash(kernel=GUARD)
    f[L["GUARD_OFF"] + len(GUARD):L["GUARD_OFF"] + L["GUARD_SIZE"]] = b"\xff" * (L["GUARD_SIZE"] - len(GUARD))
    for off, data in ((L["RESCUE_OFF"], rescue), (L["MAIN_OFF"], main), (L["STATE_OFF"], state)):
        f[off:off + len(data)] = data
    return f


def records(text):
    return b"".join(c.encode() * 16 for c in text)


def state_of(f):
    s = bytes(f[L["STATE_OFF"]:L["STATE_OFF"] + L["STATE_SIZE"]])
    out = ""
    for i in range(0, len(s), 16):
        if s[i:i + 16] == b"\xff" * 16:
            break
        out += chr(s[i]) if s[i:i + 16] == bytes([s[i]]) * 16 else "?"
    return out


def boot(f, **kw):
    if Board.relocated is None:
        Board(bytearray(b""))
    return Board(f, **kw).power_on()


def is_main(b):
    return b.started == b"MAIN".ljust(16, b".") and b.bootargs.endswith("i29.boot=main i29.why=normal")


def is_rescue(b, why=""):
    return b.started == b"RESCUE".ljust(16, b".") and " i29.boot=rescue i29.why=%s" % why in b.bootargs


def low_intact(f, ref):
    return f[:L["STATE_OFF"]] == ref[:L["STATE_OFF"]]


def test_normal():
    print("=== a working system")
    f = make_flash()
    ref = bytearray(f)
    b = boot(f)
    check(is_main(b) and state_of(f) == "A", "main starts and the attempt is written down")
    own = rec.LIVE[b"ethaddr"].decode()
    check("ethaddr=%s " % own in b.bootargs and "root=" not in b.bootargs, "own MAC on the command line, no factory root= or mtdparts=")
    check(b.leds[-1] == ("green", True) and ("red", False) in b.leds, "green LED")
    says = "version %d, layout %d" % (L["BOOT_VERSION"], L["LAYOUT_VERSION"])
    check(any("guard: " + says in str(x) for x in b.log) and GUARD[32:64].rstrip(b"\0") == b"i29 boot guard %d layout %d" % (L["BOOT_VERSION"], L["LAYOUT_VERSION"]),
          "the guard says which one it is, on the console and in its header: " + says)
    check(low_intact(f, ref) and b.ops == [("write", L["STATE_OFF"], 16)], "16 bytes written, nothing below 4 MiB")
    for _ in range(5):
        f = make_flash(state=f[L["STATE_OFF"]:L["STATE_OFF"] + 16 * len(state_of(f))] + records("O"))
        if not is_main(boot(f)):
            break
    check(is_main(boot(make_flash(state=records("AO" * 500)))), "main still starts after 500 confirmed boots")


def test_broken_main():
    print("=== a main system that does not work")
    f = make_flash()
    seen = [("main" if is_main(b) else "rescue" if is_rescue(b) else "?") for b in (boot(f) for _ in range(5))]
    check(seen == ["main"] * 3 + ["rescue"] * 2 and state_of(f) == "AAA" and is_rescue(boot(f), "fails"), "3 starts without a success, then the rescue system: %s" % seen)
    f = make_flash(state=records("AAAT"))
    seen = [("main" if is_main(b) else "rescue" if is_rescue(b) else "?") for b in (boot(f), boot(f))]
    check(seen == ["main", "rescue"], "the rescue system can give main one more chance, only one: %s" % seen)
    check(is_main(boot(make_flash(state=records("AAAO")))), "a success clears the count")
    for name, main in (("erased", b""), ("bad magic", image(b"MAIN", corrupt="magic")), ("bad header", image(b"MAIN", corrupt="header")),
                       ("bad data", image(b"MAIN", corrupt="data")), ("half written", MAIN[:len(MAIN) // 2])):
        f = make_flash(main=main)
        b = boot(f)
        check(is_rescue(b, "damaged") and not b.was_reset and not b.ops, "main kernel %s: rescue at once, no reset, no write" % name)


def test_requests():
    print("=== rescue on request")
    b = boot(make_flash(), button=True)
    check(is_rescue(b, "button") and not b.ops and b.leds[-1] == ("red", True), "reset button held: rescue, red LED")
    check(is_rescue(boot(make_flash(state=records("AOR"))), "asked"), "asked by the main system")
    check(is_main(boot(make_flash(state=records("AORT")))), "and back to main afterwards")


def test_power_cuts():
    print("=== power cut while the guard writes")
    for part in (0.0, 0.3, 0.99):
        f = make_flash(state=records("AO"))
        try:
            boot(f, cut=(1, part))
            check(False, "the power cut did not happen")
        except PowerCut:
            pass
        check(is_main(boot(f)), "cut at %d %% of the record: main starts at the next power-on" % (part * 100))
    n = L["STATE_SIZE"] // 16
    for cut in ((1, 0.0), (1, 0.5), (2, 0.5)):
        f = make_flash(state=records("AO" * (n // 2)))
        try:
            boot(f, cut=cut)
            check(False, "the power cut did not happen")
        except PowerCut:
            pass
        b = boot(f)
        check(is_main(b), "state sector full, cut at step %d (%d %%): main starts" % (cut[0], cut[1] * 100))
    f = make_flash(state=records("AO" * (n // 2)))
    check(is_main(boot(f)) and state_of(f) == "A", "state sector full: erased and reused")
    f = make_flash(state=random.randbytes(L["STATE_SIZE"]))
    check(is_rescue(boot(f)), "state sector full of garbage: rescue, not a dead router")


def test_failed_read():
    print("=== the boot records cannot be read (A48)")
    f = make_flash(state=records("AOAA"))
    ref = bytes(f)
    b = boot(f, bad_reads=99)
    check(is_main(b) and not b.ops and f == ref, "main starts, and the records are neither erased nor written: %s" % b.ops)
    seen = (is_main(boot(f)), state_of(f), is_rescue(boot(f), "fails"))
    check(seen == (True, "AOAAA", True), "read again at the next start: the two failed starts still count, the third leads to the rescue: %s" % (seen,))
    f = make_flash(state=records("AOAA"))
    check(is_main(boot(f, bad_reads=1)) and state_of(f) == "AOAAA", "one failed read: read again at once, and the start is counted: %s" % state_of(f))
    check(is_rescue(boot(make_flash(state=records("AOR")), bad_reads=1), "asked"), "nor is a request for the rescue system missed")
    check(is_rescue(boot(make_flash(), bad_reads=99, button=True), "button"), "the reset button does not need them")


def test_last_resort():
    print("=== main and rescue both damaged")
    f = make_flash(main=b"", rescue=b"")
    ref = bytearray(f)
    b = boot(f, listener=3)
    check(b.started is None and b.net == ["tftp i29-rescue.img", "listener"] * 3 and not b.was_reset and not b.ops,
          "waits for ever: TFTP, then the Tenda recovery, again and again")
    check(("red", True) in b.leds and ("green", True) in b.leds and ("green", False) in b.leds, "LEDs alternate")
    b = boot(make_flash(main=b"", rescue=b""), tftp=lambda n: NET if n >= 3 else None, listener=5)
    check(b.started == b"NET-RESCUE".ljust(16, b".") and b.bootargs.endswith("i29.boot=rescue i29.why=network"), "a PC that answers later is used: system started from RAM")
    b = boot(make_flash(main=b"", rescue=b""), tftp=lambda n: image(b"NET-RESCUE", corrupt="data"), listener=2)
    check(b.started is None and not b.was_reset, "a damaged download is refused, and it keeps waiting")
    check(f == ref, "flash untouched")


def test_memory():
    print("=== real sizes and memory")
    big = image(b"MAIN", 3_900_000)
    res = image(b"RESCUE", L["RESCUE_SIZE"] - 100_000)
    check(len(big) > 2 * MIB and is_main(boot(make_flash(main=big))), "a main kernel of %d B starts: the 2 MiB limit of U-Boot is gone" % len(big))
    check(is_rescue(boot(make_flash(rescue=res), button=True)), "a rescue image of %d B starts" % len(res))
    check(not is_main(boot(make_flash(main=image(b"MAIN", 4_300_000)))), "a kernel above the limit is refused")
    end = eu.phys(L["IMAGE_RAM"]) + L["IMAGE_RAM_MAX"]
    check(end <= 0x05a00000 and L["GUARD_RAM"] + 0x10000 <= L["IMAGE_RAM"] and L["SCRATCH_RAM"] + 0x10000 <= L["GUARD_RAM"],
          "images, guard and scratch buffer stay clear of each other and of U-Boot (0x05a00000)")
    check(L["STATE_OFF"] == 4 * MIB and L["RESCUE_OFF"] + L["RESCUE_SIZE"] == L["STATE_OFF"] and L["GUARD_OFF"] + L["GUARD_SIZE"] == L["RESCUE_OFF"],
          "guard and rescue end exactly at 4 MiB")


if __name__ == "__main__":
    random.seed(1)
    for t in (test_normal, test_broken_main, test_requests, test_power_cuts, test_failed_read, test_last_resort, test_memory):
        t()
    print("\n%s" % ("ALL OK" if not rec.failures else "%d FAILURE(S)" % len(rec.failures)))
    sys.exit(1 if rec.failures else 0)
