#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""tools/compare_builds.py on small images made here: the same build passes, and each kind of difference is refused and named."""
import lzma, os, shutil, struct, subprocess, sys, tempfile

TOOL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "compare_builds.py")
SQUASH = shutil.which("mksquashfs") and shutil.which("unsquashfs")
fails = 0

def rootfs(top, files, date=1):
    os.makedirs(top)
    for n, t in files.items():
        p = os.path.join(top, n)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(t)
        os.utime(p, (date, date))
    for d, _, _ in os.walk(top):
        os.utime(d, (1, 1))
    subprocess.run(["mksquashfs", top, top + ".sqfs", "-noappend", "-nopad", "-all-root", "-mkfs-time", "1", "-no-progress"], check=True, stdout=subprocess.DEVNULL)
    with open(top + ".sqfs", "rb") as f:
        return f.read()

def image(banner, root, name=b"i29"):
    k = lzma.compress(b"\0" * 5000 + banner + b"\0" * 5000, lzma.FORMAT_ALONE)
    d = struct.pack(">7I4B32s", 0x27051956, 0, 1, len(k), 0, 0, 0, 5, 5, 2, 3, name) + k
    return d + b"\xff" * (-len(d) % 0x10000) + root + b"end"

def build(top, img, **more):
    os.makedirs(os.path.join(top, "packages"))
    for n, d in dict({"x-sysupgrade.bin": img, "x.manifest": b"a - 1\n", "packages/packages.adb": b"key of " + top.encode(), "sha256sums": top.encode()}, **more).items():
        with open(os.path.join(top, n), "wb") as f:
            f.write(d)
    return top

def check(what, a, b, code, *texts):
    global fails
    r = subprocess.run([sys.executable, TOOL, a, b], capture_output=True, text=True)
    ok = r.returncode == code and all(t in r.stdout for t in texts)
    print("  %s %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        fails += 1
        print(r.stdout + r.stderr)

with tempfile.TemporaryDirectory() as t:
    p = lambda n: os.path.join(t, n)
    files = {"etc/a": "one", "lib/b": "two"}
    # without squashfs-tools: a block that only looks like a root filesystem; its content is then not compared
    root = rootfs(p("r0"), files) if SQUASH else b"hsqs" + b"\0" * 36 + struct.pack("<Q", 4096) + b"\0" * 4048
    good = image(b"Linux version 6.12 (i29@i29)", root)
    a = build(p("a"), good)
    check("the same build twice, each with its own key for the package index", a, build(p("same"), good), 0, "SAME IMAGES: 2 the same, 0 different, 2 signed")
    check("the name of the builder in the kernel", a, build(p("name"), image(b"Linux version 6.12 (me@home)", root)), 1, "    kernel", "unpacked: first difference at", "(me@home)")
    check("the boot header", a, build(p("head"), image(b"Linux version 6.12 (i29@i29)", root, b"i30")), 1, "    boot header")
    check("the end of the file", a, build(p("end"), good[:-1] + b"X"), 1, "    end of the file")
    check("an image cut short", a, build(p("cut"), good[:-2]), 1, "    end of the file", "3 and 1 bytes")
    check("the list of packages", a, build(p("list"), good, **{"x.manifest": b"a - 2\n"}), 1, "FAIL x.manifest")
    check("a file that only one build has", a, build(p("more"), good, **{"new.bin": b"1"}), 1, "FAIL new.bin: only in B")
    os.makedirs(p("empty"))
    check("an empty folder is not a build", a, p("empty"), 1, "nothing was compared")
    if SQUASH:
        check("a file of the root filesystem", a, build(p("f"), image(b"Linux version 6.12 (i29@i29)", rootfs(p("r1"), dict(files, **{"etc/a": "onE"})))), 1,
              "    root filesystem", "/etc/a: first difference at 0x2", "1 files differ, 0 of them only")
        check("a file too many", a, build(p("g"), image(b"Linux version 6.12 (i29@i29)", rootfs(p("r2"), dict(files, **{"etc/key.pem": "k"})))), 1, "/etc/key.pem: only in B")
        check("the date of a file", a, build(p("d"), image(b"Linux version 6.12 (i29@i29)", rootfs(p("r3"), files, 2))), 1, "/etc/a: mode, date or link", "2 files differ, 2 of them only")
    else:
        print("  --   squashfs-tools is not installed: the root filesystem is not tested")

print("%d FAIL" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
