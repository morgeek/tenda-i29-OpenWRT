#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepares the flash and the image of test_install_vm.py, then starts its results with the real U-Boot.

    python3 test_install_boot.py out/guard.img prepare DIR     # writes DIR/stock.bin and DIR/image.img
    python3 test_install_boot.py out/guard.img start DIR       # starts DIR/done.bin and DIR/cut-*.bin
"""
import glob
import os
import random
import sys

action, folder = sys.argv[2:4]
del sys.argv[2:4]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_install as t  # noqa: E402

g = t.g
if action == "prepare":
    random.seed(4)
    stock = t.factory()
    with open(os.path.join(g.REPO, "dumps", "2026-12-14", "mtd1.bin"), "rb") as fh:
        stock[:0x80000] = fh.read()
    stock[0xc0000:0xc0002] = b"\x1f\x8b"
    img = t.mk.build(g.GUARD, g.image(b"RESCUE", 2_000_000), t.sysupgrade(g.image(b"MAIN", 1_850_000), 6_200_000))
    for name, data in (("stock.bin", stock), ("image.img", img)):
        with open(os.path.join(folder, name), "wb") as fh:
            fh.write(data)
    print("prepared, image %d KiB" % (len(img) // 1024))
    sys.exit(0)
with open(os.path.join(folder, "stock.bin"), "rb") as fh:
    factory = t.what_starts(fh.read())           # the stand-in, or the real kernel of Tenda (test_install_tenda_vm.py)
for path in sorted(glob.glob(os.path.join(folder, "done.bin")) + glob.glob(os.path.join(folder, "cut-*.bin"))):
    with open(path, "rb") as fh:
        got = t.what_starts(fh.read())
    got = "FACTORY" if got == factory else got
    name = os.path.basename(path)
    g.check(got == "MAIN" if name == "done.bin" else got in ("FACTORY", "RESCUE", "MAIN"), "%s: the real U-Boot starts %s" % (name, got))
print("\n%s" % ("ALL OK" if not g.rec.failures else "%d FAILURE(S)" % len(g.rec.failures)))
sys.exit(1 if g.rec.failures else 0)
