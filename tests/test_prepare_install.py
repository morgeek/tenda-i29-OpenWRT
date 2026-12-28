#!/usr/bin/env python3
"""tools/i29_prepare_install.py: what it refuses. The whole run needs the owner's factory file: by hand."""
import hashlib
import os
import subprocess
import sys
import tempfile
import zlib
import struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "i29_prepare_install.py")
fails = 0


def run(*args):
    r = subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, check=False)
    return r.returncode, r.stdout + r.stderr


def expect(what, text, *args):
    global fails
    rc, out = run(*args)
    ok = rc == 1 and text in out
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else ": " + out))
    fails += not ok


def uimage(data, name):
    h = struct.pack(">IIIIIIIBBBB32s", 0x27051956, 0, 0, len(data), 0, 0, zlib.crc32(data), 5, 5, 2, 0, name)
    return h[:4] + struct.pack(">I", zlib.crc32(h)) + h[8:] + data


with tempfile.TemporaryDirectory() as tmp:
    art, sub, out = os.path.join(tmp, "artifact"), os.path.join(tmp, "artifact", "_temp", "images"), os.path.join(tmp, "out")
    files = {"openwrt-x-tenda_i29-guard-squashfs-sysupgrade.bin": b"main", "openwrt-x-tenda_i29-initramfs-kernel.bin": b"start", "openwrt-x-tenda_i29-guard-initramfs-kernel.bin": b"not this one", "rescue/rescue.img": uimage(b"r", b"i29 rescue system"), "rescue/rescue-ram.bin": b"ram",
             "install/guard.img": uimage(b"g", b"i29 boot guard"), "install/i29-install": b"tool"}
    for name, data in files.items():
        path = os.path.join(sub, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)
        with open(os.path.join(os.path.dirname(path), "SHA256SUMS"), "a", encoding="utf-8") as fh:
            fh.write("%s  %s\n" % (hashlib.sha256(data).hexdigest(), os.path.basename(path)))
    factory = os.path.join(tmp, "factory.bin")
    with open(factory, "wb") as fh:
        fh.write(b"not a firmware")
    expect("a file that is not the factory firmware", "not a Tenda i29 firmware file", art, factory, factory, out)
    expect("output inside the repository", "inside a git repository", art, factory, factory, os.path.join(ROOT, "x-out"))
    expect("output not empty", "is not empty", art, factory, factory, art)
    expect("the zip itself, not unzipped", "unzip the artifact first", factory, factory, factory, out)
    with open(os.path.join(sub, "install", "guard.img"), "ab") as fh:
        fh.write(b"x")
    expect("a damaged file", "does not match its SHA256SUMS", art, factory, factory, out)
    os.remove(os.path.join(sub, "install", "i29-install"))
    expect("an artifact from before the installer was in it", "not in", art, factory, factory, out)
    if os.path.exists(out):
        print("FAIL a refusal leaves a folder behind")
        fails += 1
print("ALL OK" if not fails else "%d FAILURE(S)" % fails)
sys.exit(1 if fails else 0)
