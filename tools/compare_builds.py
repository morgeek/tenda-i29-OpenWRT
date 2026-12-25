#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compares two builds of the image, byte for byte, and names what differs (G5, criterion R14).

  compare_builds.py A B        two folders bin/targets/lantiq/xrx500, or two image files

For an image that differs: which part (boot header, kernel, root filesystem, end of the file), then which files of the root
filesystem (needs unsquashfs) or which place in the unpacked kernel. Exit 0: the images are the same. 1: they are not.
Two things may differ without a fault, and are only reported: the package index, which each build signs with its own key,
and sha256sums, which holds the checksum of that index. Neither is in an image.
"""
import hashlib, lzma, os, re, shutil, stat, struct, subprocess, sys, tempfile

SIGNED = re.compile(r"(^|/)(packages\.adb|sha256sums)$")
MAX = 12                                                        # differences printed for each part

def read(p):
    with open(p, "rb") as f:
        return f.read()

def sha(d):
    return hashlib.sha256(d).hexdigest()

def tree(top):
    r = {}
    for d, _, fs in os.walk(top):
        for f in fs:
            r[os.path.relpath(os.path.join(d, f), top).replace(os.sep, "/")] = os.path.join(d, f)
    return r

def split(d):
    """the parts of an image, in order"""
    if d[:4] != b"\x27\x05\x19\x56":
        return {"file": d}
    n = struct.unpack(">I", d[12:16])[0]
    parts, end = {"boot header": d[:64], "kernel": d[64:64 + n]}, 64 + n
    sq = next((o for o in range((end + 0xffff) & ~0xffff, len(d), 0x10000) if d[o:o + 4] == b"hsqs"), None)
    if sq is not None:
        size = struct.unpack("<Q", d[sq + 40:sq + 48])[0]
        parts["between kernel and root filesystem"] = d[end:sq]
        parts["root filesystem"] = d[sq:sq + size]
        end = sq + size
    parts["end of the file"] = d[end:]
    return parts

def around(d, o):
    return re.sub(rb"[^\x20-\x7e]", b".", d[max(0, o - 40):o + 60]).decode()

def bytes_differ(a, b, where):
    if len(a) != len(b):
        print("      %s: %d and %d bytes" % (where, len(a), len(b)))
    n = min(len(a), len(b))
    a, b = a[:n], b[:n]
    if a == b:
        return
    o = next(i for i in range(0, n, 4096) if a[i:i + 4096] != b[i:i + 4096])
    o = next(i for i in range(o, n) if a[i] != b[i])
    print("      %s: first difference at %#x\n        A %s\n        B %s" % (where, o, around(a, o), around(b, o)))

def kernel(d):
    try:
        return lzma.LZMADecompressor(lzma.FORMAT_ALONE).decompress(d)
    except lzma.LZMAError:
        return None

def listing(top):
    r = {}
    for d, ds, fs in os.walk(top):
        for f in ds + fs:
            p = os.path.join(d, f)
            s = os.lstat(p)
            what = os.readlink(p) if stat.S_ISLNK(s.st_mode) else sha(read(p)) if stat.S_ISREG(s.st_mode) else ""
            r[os.path.relpath(p, top)] = (oct(s.st_mode), int(s.st_mtime), what)
    return r

def rootfs(a, b):
    if not shutil.which("unsquashfs"):
        print("      (unsquashfs is not installed: the files are not compared)")
        return
    with tempfile.TemporaryDirectory() as t:
        got = []
        for n, d in (("a", a), ("b", b)):
            with open(os.path.join(t, n + ".sqfs"), "wb") as f:
                f.write(d)
            # exit code 2: only the device nodes, which an ordinary user cannot make
            r = subprocess.run(["unsquashfs", "-no-progress", "-d", os.path.join(t, n), os.path.join(t, n + ".sqfs")],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
            if r not in (0, 2):
                print("      (unsquashfs cannot read %s)" % n.upper())
                return
            got.append(listing(os.path.join(t, n)))
        diff = [p for p in sorted(set(got[0]) | set(got[1])) if got[0].get(p) != got[1].get(p)]
        same = [p for p in diff if p in got[0] and p in got[1] and got[0][p][2] == got[1][p][2]]     # only the mode or the date
        diff.sort(key=lambda p: p in same)
        for p in diff[:MAX]:
            x, y = got[0].get(p), got[1].get(p)
            if not x or not y:
                print("      /%s: only in %s" % (p, "A" if x else "B"))
            elif x[2] != y[2] and stat.S_ISREG(int(x[0], 8)) and stat.S_ISREG(int(y[0], 8)):
                bytes_differ(read(os.path.join(t, "a", p)), read(os.path.join(t, "b", p)), "/" + p)
            else:
                print("      /%s: mode, date or link %s and %s" % (p, x, y))
        print("      %d files differ, %d of them only by the mode or the date" % (len(diff), len(same)) if diff else "      every file is the same: only their order or packing differs")

def image(a, b):
    pa, pb = split(a), split(b)
    for n in list(pa) + [n for n in pb if n not in pa]:
        x, y = pa.get(n), pb.get(n)
        if x == y:
            continue
        print("    %s" % n)
        if x is None or y is None:
            print("      only in %s" % ("A" if y is None else "B"))
        elif n == "root filesystem":
            rootfs(x, y)
        elif n == "kernel" and kernel(x) and kernel(y):
            if kernel(x) == kernel(y):
                print("      the same once unpacked: only the packing differs")
            else:
                bytes_differ(kernel(x), kernel(y), "unpacked")
        else:
            bytes_differ(x, y, n)

def main():
    if len(sys.argv) != 3 or not all(os.path.exists(p) for p in sys.argv[1:]):
        sys.exit(__doc__)
    a, b = sys.argv[1:]
    fa, fb = (tree(p) if os.path.isdir(p) else {"image": p} for p in (a, b))
    bad = same = signed = 0
    if not set(fa) & set(fb):
        print("no file of the same name in the two builds: nothing was compared")
        return 1
    for n in sorted(set(fa) | set(fb)):
        if n not in fa or n not in fb:
            print("  FAIL %s: only in %s" % (n, "A" if n in fa else "B"))
            bad += 1
            continue
        x, y = read(fa[n]), read(fb[n])
        if x == y:
            same += 1
            if n.endswith((".bin", ".img")) or n == "image":
                print("  ok   %s  %s  %d bytes" % (n, sha(x)[:20], len(x)))
        elif SIGNED.search(n):
            signed += 1
            print("  --   %s: signed by each build, not in an image" % n)
        else:
            bad += 1
            print("  FAIL %s: %s and %s" % (n, sha(x)[:20], sha(y)[:20]))
            image(x, y)
    print("%s: %d the same, %d different, %d signed by each build" % ("SAME IMAGES" if not bad else "DIFFERENT", same, bad, signed))
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
