#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The first installation, with the power cut at every erase and write, then started by the real U-Boot.

    python3 test_install.py out/guard.img          # needs gcc, and what test_guard.py needs

install/core.c, the code of the installer, is compiled for this computer and works on a simulated flash that holds the
factory layout. After each cut, the flash is given to the board of test_guard.py. What must start: the factory kernel
before the guard is in place, then the rescue or the main system. --all tries every step (long), the default a
sample of CUTS (30), with every step around the changes of phase.
"""
import ctypes
import os
import random
import struct
import subprocess
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ALL = "--all" in sys.argv
sys.argv = [a for a in sys.argv if a != "--all"]
sys.path[:0] = [HERE, os.path.join(HERE, "install")]
import make_image as mk  # noqa: E402
import test_guard as g  # noqa: E402

check, L = g.check, g.L
BLOCK = 0x10000
OK, UNCHANGED, RESCUE, LOST = range(4)
F_READ = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint)
F_ERASE = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_uint)
F_SAY = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_char_p)


class Ops(ctypes.Structure):
    _fields_ = [("read", F_READ), ("erase", F_ERASE), ("write", F_READ), ("say", F_SAY), ("ctx", ctypes.c_void_p)]


def library():
    out = os.path.join(tempfile.mkdtemp(), "core.so")
    subprocess.run(["gcc", "-O2", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC", "-o", out, os.path.join(HERE, "install", "core.c")], check=True)
    lib = ctypes.CDLL(out)
    lib.install_check_image.restype = ctypes.c_char_p
    return lib


LIB = library()


class Flash:
    """16 MiB of NOR. cut = (step, part): the power goes during that operation, after that part of it."""

    def __init__(self, data, cut=None, bad=()):
        self.data, self.cut, self.bad, self.dead, self.ops, self.phases = bytearray(data), cut, bad, False, [], []
        self.o = Ops(F_READ(self._read), F_ERASE(self._erase), F_READ(self._write), F_SAY(self._say), None)

    def _say(self, _ctx, text):
        if not self.dead:
            self.phases.append((len(self.ops), text.decode()))

    def _read(self, _ctx, off, buf, n):
        if self.dead:
            return -1
        ctypes.memmove(buf, bytes(self.data[off:off + n]), n)
        return 0

    def _change(self, kind, off, new):
        if self.dead:
            return -1
        self.ops.append((kind, off))
        if (kind, off) in self.bad or ("any", off) in self.bad:
            new = new[:100]
        if self.cut and len(self.ops) - 1 == self.cut[0]:
            self.dead = True
            new = new[:int(len(new) * self.cut[1])]
        if kind == "write":                                               # bits can only be cleared
            new = (int.from_bytes(new, "big") & int.from_bytes(self.data[off:off + len(new)], "big")).to_bytes(len(new), "big")
        self.data[off:off + len(new)] = new
        return -1 if self.dead else 0

    def _erase(self, _ctx, off):
        return self._change("erase", off, b"\xff" * BLOCK)

    def _write(self, _ctx, off, buf, n):
        return self._change("write", off, ctypes.string_at(buf, n))

    def install(self, img):
        return LIB.install_run(ctypes.byref(self.o), img, len(img), ctypes.create_string_buffer(2 * BLOCK))


def squashfs(size):
    return b"hsqs" + bytes(36) + struct.pack("<Q", size) + random.randbytes(size - 48)


def sysupgrade(kernel, root_size):
    pad = -len(kernel) % BLOCK
    root = squashfs(root_size)
    return kernel + b"\xff" * pad + root + b"\xff" * (-len(root) % BLOCK) + b"\xde\xad\xc0\xde" + b'{"metadata":"of OpenWrt"}'


def factory():
    """The factory layout: kernel, SquashFS, and settings at the end."""
    f = bytearray(g.rec.make_flash(kernel=g.image(b"FACTORY", 1_900_000)))
    f[0x300000:0x300000 + 48] = squashfs(8_965_272)[:48]
    f[0x300030:0xbc0000] = random.randbytes(0xbc0000 - 0x300030)
    f[0xd00000:0x1000000] = random.randbytes(0x300000)
    return f


def what_starts(flash):
    b = g.boot(bytearray(flash), listener=2)
    if b.started is None:
        return "nothing"
    return b.started.rstrip(b".").decode("latin1")


def test_normal(stock, img):
    print("=== a complete installation")
    f = Flash(stock)
    check(f.install(img) == OK, "installed")
    check(bytes(f.data[:0x100000]) == bytes(stock[:0x100000]), "U-Boot, its environment and the calibration are untouched")
    check(bytes(f.data[0x100000:0x100000 + len(img)]) == img, "the flash holds the image, byte for byte")
    b = g.boot(bytearray(f.data))
    check(g.is_main(b), "the main system starts")
    n = len(f.ops)
    check(f.install(img) == OK and len(f.ops) == n, "run again: nothing is written")
    return f


def test_cuts(stock, img, ops, phases):
    print("=== power cut at each step (%d erases and writes)" % len(ops))
    guard_at = next(i for i, (_, off) in enumerate(ops) if off == L["GUARD_OFF"])
    guard_end = max(i for i, (_, off) in enumerate(ops) if off == L["GUARD_OFF"])
    edges = {0, 1, len(ops) - 1, len(ops) - 2}
    for at, _ in phases:
        edges |= {at - 2, at - 1, at, at + 1, at + 2}
    steps = range(len(ops)) if ALL else sorted({e for e in edges if 0 <= e < len(ops)} | set(random.sample(range(len(ops)), int(os.environ.get("CUTS", "30")))))
    seen, bad, window = {}, [], []
    for step in steps:
        for part in ((0.0, 0.5, 1.0) if step in edges or ALL else (0.5,)):
            f = Flash(stock, cut=(step, part))
            f.install(img)
            got = what_starts(f.data)
            if step < guard_at:
                want = {"FACTORY"}
            elif step <= guard_end:
                window.append((ops[step][0], part, got))
                continue
            else:
                want = {"RESCUE", "MAIN"}
            seen[got] = seen.get(got, 0) + 1
            if got not in want:
                bad.append("%s %s %#x at %d %%: %s" % (step, *ops[step], part * 100, got))
    check(not bad, "%d cuts outside the guard block: something always starts %s%s" % (sum(seen.values()), seen, " except " + "; ".join(bad) if bad else ""))
    print("    during the guard block: " + ", ".join("%s cut at %d %%: %s" % (k, p * 100, s) for k, p, s in window))
    check({s for k, p, s in window if k == "write" and p == 1.0} == {"RESCUE"} and {s for k, p, s in window if k == "erase" and p == 0.0} == {"FACTORY"},
          "the dangerous moment is this block only: before it the factory system starts, after it the rescue system")


def test_resume(stock, img, ops):
    print("=== after a cut")
    guard_end = max(i for i, (_, off) in enumerate(ops) if off == L["GUARD_OFF"])
    for step, name in ((10, "before the guard"), (guard_end + 12, "during the rescue image"), (len(ops) - 40, "during the main system")):
        f = Flash(stock, cut=(step, 0.4))
        f.install(img)
        again = Flash(f.data)
        check(again.install(img) == OK and g.is_main(g.boot(bytearray(again.data))), "cut %s: the installer can be run again" % name)
    f = Flash(stock, cut=(guard_end + 12, 0.4))
    f.install(img)
    data = bytearray(f.data)
    check(what_starts(data) == "RESCUE", "cut during the rescue image: the copy at the end of the flash starts")
    b = g.boot(data)
    r = img[L["RESCUE_OFF"] - L["GUARD_OFF"]:]
    n = 64 + struct.unpack(">I", r[12:16])[0]
    check(bytes(data[L["RESCUE_OFF"]:L["RESCUE_OFF"] + n]) == r[:n], "and the guard finishes its copy to the right place")
    nops = len(b.ops)
    for cut in ((1, 0.5), (2, 0.5)):
        d = bytearray(f.data)
        try:
            g.boot(d, cut=cut)
        except g.PowerCut:
            pass
        check(nops == 2 and what_starts(d) == "RESCUE", "power cut during that copy too (step %d): it still starts" % cut[0])


def test_faults(stock, img):
    print("=== a flash that does not take what is written")
    f = Flash(stock, bad={("write", L["GUARD_OFF"])})
    check(f.install(img) == LOST and len([o for o in f.ops if o[1] == L["GUARD_OFF"]]) >= 6, "guard block worn out for good: reported as lost, after trying to put the factory block back")

    class Once(Flash):
        def _write(self, ctx, off, buf, n):
            if off == L["GUARD_OFF"] and bytes(ctypes.string_at(buf, 4)) == img[:4] and self.left:
                self.left -= 1
                return self._change("write", off, b"\0" * n)
            return super()._write(ctx, off, buf, n)

    class Disturbed(Flash):
        def _say(self, ctx, text):                         # something else writes to the copy once it is finished
            if text.startswith(b"2/5") is False and text.startswith(b"checking"):
                self.data[L["STAGE_OFF"] + 0x12345] ^= 1
            super()._say(ctx, text)
    f = Disturbed(stock)
    f.o.say = F_SAY(f._say)
    check(f.install(img) == UNCHANGED and what_starts(f.data) == "FACTORY", "the copy changes behind our back: the guard is not written")
    for left, want, name in ((2, OK, "fails twice, then works: installed"), (3, UNCHANGED, "never takes the guard, but takes the factory block: factory system put back")):
        f = Once(stock)
        f.left = left
        f.o.write = F_READ(f._write)
        rc = f.install(img)
        check(rc == want and what_starts(f.data) == ("MAIN" if want == OK else "FACTORY"), "guard block %s" % name)
    f = Flash(stock, bad={("write", L["STAGE_OFF"] + 5 * BLOCK)})
    check(f.install(img) == UNCHANGED and what_starts(f.data) == "FACTORY", "bad block under the copy: stops, the factory system still starts")
    f = Flash(stock, bad={("write", L["MAIN_OFF"] + 7 * BLOCK)})
    check(f.install(img) == RESCUE and what_starts(f.data) == "RESCUE", "bad block under the main system: the rescue system starts")


def test_images(stock, img):
    print("=== images that are refused before anything is written")
    mainoff = L["MAIN_OFF"] - L["GUARD_OFF"]

    def changed(off, data=b"\x55"):
        b = bytearray(img)
        b[off:off + len(data)] = data
        return bytes(b)
    cases = (("a bit of the guard", changed(100)), ("a bit of the rescue system", changed(0x10000 + 5000)), ("a bit of the main kernel", changed(mainoff + 9000)),
             ("boot records not blank", changed(L["STATE_OFF"] - L["GUARD_OFF"])), ("no end marker", changed(len(img) - BLOCK)), ("cut", img[:-BLOCK]), ("not a multiple of 64 KiB", img[:-5]),
             ("factory kernel instead of the guard", bytes(stock[0x100000:0x100000 + len(img)])), ("too small", img[:BLOCK]), ("empty", b""))
    for name, data in cases:
        f = Flash(stock)
        check(f.install(data) == UNCHANGED and not f.ops and LIB.install_check_image(data, len(data)), "%s: %s" % (name, (LIB.install_check_image(data, len(data)) or b"").decode()))


def main():
    random.seed(3)
    rescue = g.image(b"RESCUE", 2_000_000)
    img = mk.build(g.GUARD, rescue, sysupgrade(g.image(b"MAIN", 1_850_000), 6_200_000))
    stock = factory()
    print("image: %d KiB" % (len(img) // 1024))
    check(LIB.install_check_image(img, len(img)) is None, "make_image.py builds an image the installer accepts")

    def named(data, name):                                                # the same image with another name in its header
        h = data[:4] + bytes(4) + data[8:32] + name.ljust(32, b"\0")
        return h[:4] + struct.pack(">I", zlib.crc32(h)) + h[8:] + data[64:]

    def built(guard, rescue):
        try:
            return mk.build(guard, rescue, sysupgrade(g.image(b"MAIN", 1_850_000), 6_200_000))
        except SystemExit as e:
            return str(e)
    old = built(named(g.GUARD, b"i29 boot guard"), named(rescue, b"i29 rescue system"))
    check(isinstance(old, bytes) and LIB.install_check_image(old, len(old)) is None, "guard and rescue system of before the numbers: version 1, accepted")
    check("of two versions" in str(built(g.GUARD, named(rescue, b"i29 rescue system"))), "a guard and a rescue system of two versions: make_image.py refuses")
    later = b" %d layout %d" % (g.L["BOOT_VERSION"], g.L["LAYOUT_VERSION"] + 1)
    parts = named(g.GUARD, b"i29 boot guard" + later), named(rescue, b"i29 rescue system" + later)
    check("another layout" in str(built(*parts)), "made for another layout: make_image.py refuses")
    for n, off in ((0, 0), (1, L["RESCUE_OFF"] - L["GUARD_OFF"])):
        bad = img[:off] + parts[n] + img[off + len(parts[n]):]
        why = LIB.install_check_image(bad, len(bad))
        check(why is not None and b"another layout" in why, "and so does the installer, for the %s" % ("rescue system" if n else "guard"))
    f = test_normal(stock, img)
    ops = f.ops
    check(what_starts(stock) == "FACTORY", "(the factory layout starts in this emulator)")
    test_cuts(stock, img, ops, f.phases)
    test_resume(stock, img, ops)
    test_faults(stock, img)
    test_images(stock, img)
    print("\n%s" % ("ALL OK" if not g.rec.failures else "%d FAILURE(S)" % len(g.rec.failures)))
    return 1 if g.rec.failures else 0


if __name__ == "__main__":
    sys.exit(main())
