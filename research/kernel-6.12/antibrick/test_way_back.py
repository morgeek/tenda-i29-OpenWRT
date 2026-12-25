#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Back to Tenda's system with the factory U-Boot alone, from every state this project can leave the flash in.

    pip install unicorn==2.0.1.post1 setuptools
    python3 test_way_back.py out/guard.img [FACTORY.bin]          # gcc for the installer's code. Without FACTORY.bin: a stand-in

The states come from the installer's own code (install/core.c): complete and used, or the power cut in each phase, the
guard block included, where nothing starts any more. From each one, the two ways back are run by the real U-Boot, emulated:
the serial console, with the commands of docs/guides/UART_RAM_BOOT.md typed over TFTP, and the Tenda listener on LAN1.
Then the power is cut inside the way back itself, and the same commands are typed again.

Does not prove: the board's serial line, its Ethernet driver and its flash. What Tenda's programs then make of the last 1 MiB,
which neither way erases: test_way_back_vm.py.
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GUARD_IMG = sys.argv[1]
FACTORY = sys.argv[2] if len(sys.argv) > 2 else None
sys.argv = [sys.argv[0], GUARD_IMG]
sys.path[:0] = [HERE]
import test_install as t  # noqa: E402  (only its flash and the installer: the boards below are those of emu_uboot_ramboot)
sys.argv = [sys.argv[0]]
import emu_uboot_ramboot as ram  # noqa: E402

rec, check, L, g = ram.rec, ram.check, t.L, t.g
KERNEL, ROOTFS, LAST = 0x100000, 0x300000, 0xF00000


def factory_image():
    if FACTORY:
        with open(FACTORY, "rb") as fh:
            return fh.read()
    return random.randbytes(64) + rec.make_uimage(rec.KERNEL).ljust(0x200000, b"\xff") + b"hsqs" + random.randbytes(8_762_546)


def states(img, stock):
    """name, flash"""
    whole = t.Flash(stock)
    whole.install(img)
    used = bytearray(whole.data)
    used[L["STATE_OFF"]:L["STATE_OFF"] + 64] = g.records("AOAO")
    end = L["GUARD_OFF"] + len(img)
    used[end:] = random.randbytes(len(used) - end)                        # /overlay filled to the end of the flash
    yield "6.12 installed and used", used
    broken = bytearray(used)
    broken[L["MAIN_OFF"]:L["MAIN_OFF"] + 0x10000] = random.randbytes(0x10000)
    broken[L["RESCUE_OFF"]:L["RESCUE_OFF"] + 0x10000] = random.randbytes(0x10000)
    yield "main and rescue systems both destroyed", broken
    guard = [i for i, (_, off) in enumerate(whole.ops) if off == L["GUARD_OFF"]]
    phases = [at for at, _ in whole.phases]
    for name, step, part in (("installation cut while the rescue system is copied", guard[0] // 2, 0.5),
                             ("installation cut while the guard block is erased: nothing starts", guard[0], 0.5),
                             ("installation cut while the guard block is written: nothing starts", guard[-1], 0.01),
                             ("installation cut while the rescue system is written", guard[-1] + 20, 0.5),
                             ("installation cut in the main system", (phases[-1] + len(whole.ops)) // 2, 0.5)):
        f = t.Flash(stock, cut=(step, part))
        f.install(img)
        yield name, bytearray(f.data)
    yield "6.12 erased by i29-flash erase yes", bytearray(used[:L["MAIN_OFF"]]) + b"\xff" * (0x1000000 - L["MAIN_OFF"])




def serial(flash, files, cut=None):
    """The commands of the document. cut = (n, part): the power goes during the n-th erase or write."""
    b = ram.Console(flash, files)
    if cut:
        def change(kind, off, data):
            b.ops.append((kind, off, len(data)))
            if len(b.ops) == cut[0]:
                data = data[:int(len(data) * cut[1])]
            flash[off:off + len(data)] = data
            if len(b.ops) == cut[0]:
                b.dead = True
                return "STOP"
            return 0
        b.stub(rec.F_ERASE, lambda e, a: change("erase", a[1], b"\xff" * a[2]))
        b.stub(rec.F_WRITE, lambda e, a: change("write", a[1], e.rd(a[3], a[2])))
    b.dead = False
    for command in ram.doc_commands("restore"):
        if command != "reset" and not b.dead:
            b.type(command)
    return b


def starts(flash):
    """What the factory U-Boot starts from this flash."""
    b = rec.Board(flash)
    b.call("env_relocate")
    b.w32(rec.eu.A("load_addr"), int(b.getenv(b"loadaddr"), 16))
    b.wr(rec.BUF + 0x10000, b.getenv(b"bootcmd") + b"\0")
    b.call("run_command_list", (rec.BUF + 0x10000, 0xffffffff, 0))
    return b.kernel


def main():
    random.seed(7)
    factory = factory_image()
    files = {"uImage": factory[0x40:0x200040], "rootfs": factory[0x200040:]}
    clean = files["uImage"] + files["rootfs"].ljust(LAST - ROOTFS, b"\xff")
    stock = t.factory()
    want = starts(bytearray(stock[:KERNEL]) + clean + b"\xff" * 0x100000)
    img = t.mk.build(g.GUARD, g.image(b"RESCUE", 2_100_000), t.sysupgrade(g.image(b"MAIN", 1_850_000), 6_200_000))
    check(want is not None, "(the factory kernel starts from a clean factory flash)")
    print("commands: " + "; ".join(ram.doc_commands("restore")))
    some = None
    for name, flash in states(img, stock):
        print("=== " + name)
        check(flash[:KERNEL] == stock[:KERNEL], "U-Boot, its environment and the calibration are as on the first day: the console and the listener are there")
        for way in ("serial console", "LAN1 listener"):
            f = bytearray(flash)
            if way == "serial console":
                done = not serial(f, files).was_reset
                right = bytes(f[KERNEL:LAST]) == clean
            else:
                result, _, _, low = rec.transfer(factory, 1, start=8000, resync=True, flash=f)
                done = result == "success" and low
                n = len(factory) - 64
                right = bytes(f[KERNEL:KERNEL + n]) == factory[64:] and bytes(f[KERNEL + n + 64:LAST]) == b"\xff" * (LAST - KERNEL - n - 64)
            check(done and right and f[:KERNEL] == stock[:KERNEL] and starts(f) == want, "%s: Tenda's kernel and root file system in place, its kernel starts" % way)
            check(f[LAST:] == flash[LAST:], "%s: the last 1 MiB is left as it was%s" % (way, " (blank)" if f[LAST:] == b"\xff" * 0x100000 else ": firstboot needed"))
        some = some or bytearray(flash)

    print("=== the power goes during the way back")
    for n, what in enumerate(("kernel erase", "kernel write", "root file system erase", "root file system write"), 1):
        for part in (0.0, 0.5):
            f = bytearray(some)
            b = serial(f, files, (n, part))
            first = b.dead and f[:KERNEL] == stock[:KERNEL]
            serial(f, files)
            check(first and bytes(f[KERNEL:LAST]) == clean and starts(f) == want, "%s cut at %d %%: U-Boot untouched, the same commands again repair it" % (what, part * 100))
    print("\n%s" % ("ALL OK" if not rec.failures else "%d FAILURE(S)" % len(rec.failures)))
    return 1 if rec.failures else 0


if __name__ == "__main__":
    sys.exit(main())
