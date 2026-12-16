#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""i29-state and i29-flash under BusyBox, and i29-state against the guard running in the emulator.

    python3 test_scripts.py out/guard.img
"""
import hashlib
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_guard as g  # noqa: E402  (reads sys.argv[1])

check = g.check
SIZE = g.L["STATE_SIZE"]
tmp = tempfile.mkdtemp()
bindir = os.path.join(tmp, "bin")
os.mkdir(bindir)
for a in ("sh", "sed", "awk", "hexdump", "dd", "cut", "grep", "wc", "sha256sum", "tr", "cat", "head"):
    os.symlink(shutil.which("busybox"), os.path.join(bindir, a))
os.symlink(os.path.join(HERE, "i29-state"), os.path.join(bindir, "i29-state"))
for name, text in (("erase", '#!/bin/sh\ntr "\\000-\\377" "\\377" < "$1" > "$1.n"; cat "$1.n" > "$1"\n'),
                   ("flashcp", '#!/bin/sh\n[ "$1" = -v ] || exit 1\ndd if="$2" of="$3" bs=65536 conv=notrunc 2>/dev/null\n')):
    with open(os.path.join(bindir, name), "w") as fh:
        fh.write(text)
    os.chmod(os.path.join(bindir, name), 0o755)
DEV = os.path.join(tmp, "state")
CMDLINE = os.path.join(tmp, "cmdline")
with open(CMDLINE, "w") as out:
    out.write("console=ttyLTQ0,115200 i29.boot=main i29.why=normal\n")
ENV = {"PATH": bindir, "I29_STATE_DEV": DEV, "I29_STATE_ERASE": "erase", "I29_CMDLINE": CMDLINE}


def sh(*args, **env):
    r = subprocess.run([os.path.join(bindir, "sh"), *args], capture_output=True, text=True, env=dict(ENV, **env))
    return r.returncode, (r.stdout + r.stderr).strip()


def state(*args):
    return sh(os.path.join(HERE, "i29-state"), *args)


def put(text):
    with open(DEV, "wb") as fh:
        fh.write(g.records(text).ljust(SIZE, b"\xff"))


def get():
    return open(DEV, "rb").read()


def test_same_rules():
    print("=== i29-state and the guard read the same history the same way")
    cases = ["", "A", "AA", "AAA", "AAAA", "AO", "AOA", "AAAO", "AOR", "AORA", "AORO", "AORT", "AAAT", "AAATA", "T", "R", "AOAOAA", "AAZ", "ZZZ", "AAARTA"]
    cases += ["".join(random.choice("AAAORTZ") for _ in range(random.randint(1, 12))) for _ in range(20)]
    bad = []
    for c in cases:
        put(c)
        said = "rescue system" in state("status")[1]
        if said != g.is_rescue(g.boot(g.make_flash(state=g.records(c)))):
            bad.append(c)
    check(not bad, "%d histories: same answer" % len(cases) + (" except " + ", ".join(bad) if bad else ""))


def test_actions():
    print("=== i29-state actions")
    put("AA")
    check(state("ok")[0] == 0 and get()[32:48] == b"O" * 16 and get()[48:] == b"\xff" * (SIZE - 48), "ok: one record added, nothing else changed")
    before = get()
    check(state("ok")[0] == 0 and get() == before, "ok again: nothing written")
    put("")
    state("ok")
    check(get()[:16] == b"O" * 16, "ok on an empty sector: written once")
    for action, letter in (("rescue", b"R"), ("retry", b"T")):
        put("AO")
        check(state(action)[0] == 0 and get()[32:48] == letter * 16, action)
    put("A" * 4000)
    check(state("ok")[0] == 0 and get()[:16] == b"O" * 16 and get()[16:] == b"\xff" * (SIZE - 16), "sector nearly full: erased, then written")
    put("AA")
    rc, out = sh(os.path.join(HERE, "i29-state"), "ok", I29_CMDLINE=os.devnull)
    check(rc == 1 and get() == g.records("AA").ljust(SIZE, b"\xff"), "not started by the guard (factory layout): nothing written")
    check(state("bogus")[0] == 1 and sh(os.path.join(HERE, "i29-state"), "status", I29_STATE_DEV="/nowhere")[0] == 1, "errors are reported")


def test_flash():
    print("=== i29-flash refuses what it must not write")
    part = os.path.join(tmp, "mtd5")
    mtd = os.path.join(tmp, "mtd")
    with open(mtd, "w") as fh:
        fh.write('dev:    size   erasesize  name\nmtd0: 00080000 00010000 "uboot"\nmtd5: 00bf0000 00010000 "firmware"\n')
    good = struct.pack(">I", 0x27051956) + random.randbytes(1500000) + b"hsqs" + random.randbytes(500000)
    blank = b"\xff" * 0xbf0000

    def run(data, sha=None):
        img = os.path.join(tmp, "img")
        with open(img, "wb") as fh:
            fh.write(data)
        with open(part, "wb") as fh:
            fh.write(blank)
        put("AAA")
        rc, out = sh(os.path.join(HERE, "rescue", "i29-flash"), img, sha or hashlib.sha256(data).hexdigest(),
                     I29_PROC_MTD=mtd, I29_DEV=tmp, I29_FLASHCP="flashcp")
        return rc, out, open(part, "rb").read()

    rc, out, p = run(good)
    check(rc == 0 and p[:len(good)] == good and get()[48:64] == b"O" * 16, "a good image is written, and the failed attempts are forgotten")
    rc, out = sh(os.path.join(HERE, "rescue", "i29-flash"), "erase", "yes", I29_PROC_MTD=mtd, I29_DEV=tmp, I29_ERASE="erase")
    check(rc == 0 and open(part, "rb").read() == blank, "erase yes: the whole main partition is blank")
    rc, out = sh(os.path.join(HERE, "rescue", "i29-flash"), "erase", I29_PROC_MTD=mtd, I29_DEV=tmp, I29_ERASE="erase")
    check(rc == 1, "erase without yes: refused")
    tenda = struct.pack(">I", 0x27051956) + bytes(60) + struct.pack(">I", 0x27051956) + random.randbytes(2000000)
    for name, data, sha in (("wrong SHA-256", good, "0" * 64), ("not an image", b"hello" * 400000, None), ("cut image", good[:900000], None),
                            ("no root file system", good.replace(b"hsqs", b"xxxx"), None), ("factory .bin without SquashFS at the right place", tenda, None),
                            ("larger than the partition", good + bytes(0xbf0000), None)):
        rc, out, p = run(data, sha)
        check(rc == 1 and p == blank, "%s: refused, nothing written" % name)


if __name__ == "__main__":
    random.seed(2)
    test_same_rules()
    test_actions()
    test_flash()
    shutil.rmtree(tmp)
    print("\n%s" % ("ALL OK" if not g.rec.failures else "%d FAILURE(S)" % len(g.rec.failures)))
    sys.exit(1 if g.rec.failures else 0)
