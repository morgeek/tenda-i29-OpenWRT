#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""What the boot guard that is in a flash does with it at the next power-on, under the real U-Boot, in the emulator.

    python3 tests/vm/guard_says.py FLASH...         # unicorn==2.0.1.post1, as research/kernel-6.12/antibrick/test_guard.py

For i29_upgrade_paths.py, whose machine starts Linux without U-Boot nor the guard. One line for each file, "main normal",
"rescue damaged" or "rescue fails" (the reason that the guard gives to Linux), "network" when it finds no system and waits for a
computer on LAN1, or "nothing" when U-Boot does not find the guard either (its own network recovery is left: tests/test_tenda_restore.py).
What the guard writes stays in the file: the same file given three times is three starts that nobody has confirmed.
"""
import os
import sys
import tempfile

ANTIBRICK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "research", "kernel-6.12", "antibrick")
GUARD_OFF, GUARD_SIZE = 0x100000, 0x10000


def main(files):
    with open(files[0], "rb") as fh, tempfile.NamedTemporaryFile(delete=False) as out:
        fh.seek(GUARD_OFF)
        out.write(fh.read(GUARD_SIZE).rstrip(b"\xff"))
    sys.argv = [sys.argv[0], out.name]                       # test_guard.py reads the guard when it is imported
    sys.path.insert(0, ANTIBRICK)
    import test_guard as g
    os.remove(out.name)
    for name in files:
        flash = g.rec.make_flash()                           # U-Boot and a made-up environment
        with open(name, "rb") as fh:
            flash[GUARD_OFF:] = fh.read()[GUARD_OFF:]
        b = g.boot(flash, listener=1)
        args = dict(x.split("=", 1) for x in b.bootargs.split() if x.startswith("i29."))
        print("%s %s" % (args["i29.boot"], args["i29.why"]) if b.started else "network" if "tftp i29-rescue.img" in b.net else "nothing", flush=True)
        if b.ops:
            with open(name, "r+b") as fh:
                fh.seek(g.L["STATE_OFF"])
                fh.write(flash[g.L["STATE_OFF"]:g.L["STATE_OFF"] + g.L["STATE_SIZE"]])


if __name__ == "__main__":
    main(sys.argv[1:])
