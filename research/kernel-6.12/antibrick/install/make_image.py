#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Put guard, rescue system and main system together, as they will be in flash from 0x100000.

    python3 make_image.py guard.img rescue.img main-sysupgrade.bin OUTPUT.img [--tenda OUTPUT.bin]

OUTPUT.img is what the installer (i29-install) takes. --tenda also writes it with the 64-byte header of Tenda's own files, which the
page of Tenda's system checks (VERIFIED_FACTS.md, section 3) and the network recovery of the factory U-Boot skips: that page writes
what follows from 0x100000 up, as i29-install does (A58; what was tried and what was not: docs/guides/ANTIBRICK_DESIGN.md).
Both hold vendor Wi-Fi firmware if the main image does: never publish them.
"""
import argparse
import lzma
import os
import re
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "..", "layout.h")) as fh:
    L = {m[0]: int(m[1], 0) for m in re.findall(r"#define (\w+)\s+(0x[0-9a-fA-F]+|\d+)\b", fh.read())}
BLOCK = 0x10000
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "..", "tools"))
from tenda_restore import tenda_crc  # noqa: E402


def uimage_len(data, what):
    if len(data) < 64 or struct.unpack(">I", data[:4])[0] != 0x27051956:
        raise SystemExit(what + ": not a uImage")
    hcrc, size, dcrc = struct.unpack(">I", data[4:8])[0], struct.unpack(">I", data[12:16])[0], struct.unpack(">I", data[24:28])[0]
    if zlib.crc32(data[:4] + bytes(4) + data[8:64]) != hcrc or zlib.crc32(data[64:64 + size]) != dcrc:
        raise SystemExit(what + ": damaged uImage")
    return 64 + size


def version(data):
    """(version, layout) in the name of the guard or of the rescue system. Without numbers, as before 2026-12-25: (1, 1)."""
    m = re.search(rb" (\d+) layout (\d+)$", data[32:64].rstrip(b"\0"))
    return (int(m[1]), int(m[2])) if m else (1, 1)


def check_rescue(data):
    """The rescue system that goes into the flash, not its twin for a trial from RAM, which cannot write."""
    raw = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(data[64:uimage_len(data, "rescue")])
    if b"tenda,i29-guard\0" not in raw:
        raise SystemExit("rescue: not made for the layout of the boot guard (is it the image for the trial from RAM?)")


def main_part(data):
    """Kernel, root file system and the end marker, without what an OpenWrt image has after them."""
    root = (uimage_len(data, "main") + BLOCK - 1) // BLOCK * BLOCK
    if data[root:root + 4] != b"hsqs":
        raise SystemExit("main: no SquashFS at the block after the kernel")
    end = root + struct.unpack("<Q", data[root + 40:root + 48])[0]
    end = (end + BLOCK - 1) // BLOCK * BLOCK
    return data[:end].ljust(end, b"\xff") + b"\xde\xad\xc0\xde".ljust(BLOCK, b"\xff")


def build(guard, rescue, main):
    for data, what, room in ((guard, "guard", L["GUARD_SIZE"]), (rescue, "rescue", L["RESCUE_SIZE"])):
        if uimage_len(data, what) != len(data) or len(data) > room:
            raise SystemExit("%s: %d bytes, room for %d" % (what, len(data), room))
    if version(guard) != version(rescue):
        raise SystemExit("guard and rescue system of two versions: %d and %d (layouts %d and %d)" % (
            version(guard)[0], version(rescue)[0], version(guard)[1], version(rescue)[1]))
    if version(guard)[1] != L["LAYOUT_VERSION"]:
        raise SystemExit("guard and rescue system made for another layout of the flash: %d, this one is %d" % (version(guard)[1], L["LAYOUT_VERSION"]))
    main = main_part(main)
    if len(main) > L["MAIN_INSTALL_MAX"]:
        raise SystemExit("main: %d bytes, at most %d for a first installation" % (len(main), L["MAIN_INSTALL_MAX"]))
    return guard.ljust(L["GUARD_SIZE"], b"\xff") + rescue.ljust(L["RESCUE_SIZE"], b"\xff") + b"\xff" * L["STATE_SIZE"] + main


def for_tenda(img):
    """The image in a file as Tenda makes them: its product number, the size of the whole file, and its own checksum"""
    head = bytearray(struct.pack(">IIIIIIIBBBBIII20x", 0x27051956, 0, 0, len(img), 0, 0, tenda_crc(img), 5, 5, 2, 0, 0x02000000, 0x01064010, 64 + len(img)))
    head[4:8] = struct.pack(">I", tenda_crc(bytes(head)))
    return bytes(head) + img


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for a in ("guard", "rescue", "main", "output"):
        ap.add_argument(a)
    ap.add_argument("--tenda")
    args = ap.parse_args()
    parts = []
    for p in (args.guard, args.rescue, args.main):
        with open(p, "rb") as fh:
            parts.append(fh.read())
    check_rescue(parts[1])
    img = build(*parts)
    with open(args.output, "wb") as fh:
        fh.write(img)
    print("%s: %d KiB, main %d KiB" % (args.output, len(img) // 1024, (len(img) - L["MAIN_OFF"] + L["GUARD_OFF"]) // 1024))
    if args.tenda:
        with open(args.tenda, "wb") as fh:
            fh.write(for_tenda(img))
        print(args.tenda + ": for the page of Tenda's system")


if __name__ == "__main__":
    main()
