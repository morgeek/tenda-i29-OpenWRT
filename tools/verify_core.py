#!/usr/bin/env python3
"""Verify Tenda i29 V1.0 external wrapper, Tenda CRCs (0xebb480e0), internal uImage, and SquashFS."""
import hashlib
import os
import struct
import sys
import zlib

HDR = 0x40
KERN_END = 0x200040
UIMAGE_MAGIC = 0x27051956
SQSH = b"hsqs"
TENDA_POLY = 0xebb480e0

_TBL = []
for _b in range(256):
    _c = _b
    for _ in range(8):
        _c = (_c >> 1) ^ TENDA_POLY if _c & 1 else _c >> 1
    _TBL.append(_c & 0xffffffff)


def tenda_crc(buf):
    c = 0xffffffff
    for ch in buf:
        c = (_TBL[(c ^ ch) & 0xff] ^ (c >> 8)) & 0xffffffff
    return c ^ 0xffffffff


def tenda_hcrc(h64):
    h = bytearray(h64[:HDR])
    h[0x04:0x08] = b"\0\0\0\0"
    return tenda_crc(bytes(h))


def be(b, o):
    return struct.unpack_from(">I", b, o)[0]


def le(b, o):
    return struct.unpack_from("<I", b, o)[0]


def analyze(path, label):
    d = open(path, "rb").read()
    print(f"\n===== {label} =====")
    print(f"file   : {path}")
    print(f"size   : {len(d)}  sha256={hashlib.sha256(d).hexdigest()}")
    print("-- external header 0x00..0x40 --")
    print(f"  magic@0x00 : {be(d,0):08x} ({'OK uImage' if be(d,0)==UIMAGE_MAGIC else 'BAD'})")
    print(f"  hcrc @0x04 : {be(d,0x04):08x}")
    print(f"  dcrc @0x18 : {be(d,0x18):08x}")
    print(f"  ih_size@0x0c: {be(d,0x0c):08x} ({be(d,0x0c)})  total-0x40={len(d)-HDR} -> {'OK' if be(d,0x0c)==len(d)-HDR else 'MISMATCH'}")
    print(f"  sig  @0x20 : {d[0x20:0x28].hex()}")
    print(f"  tot  @0x28 : {be(d,0x28):08x} ({be(d,0x28)})  file={len(d)} -> {'OK' if be(d,0x28)==len(d) else 'MISMATCH'}")

    dcrc_calc = tenda_crc(d[HDR:])
    hcrc_calc = tenda_hcrc(d[:HDR])
    print("-- Tenda external CRC reproduction (poly 0xebb480e0) --")
    print(f"  dcrc calc  : {dcrc_calc:08x}  stored {be(d,0x18):08x} -> {'MATCH' if dcrc_calc==be(d,0x18) else 'DIFF'}")
    print(f"  hcrc calc  : {hcrc_calc:08x}  stored {be(d,0x04):08x} -> {'MATCH' if hcrc_calc==be(d,0x04) else 'DIFF'}")

    print("-- internal kernel uImage @0x40 --")
    imagic = be(d, 0x40)
    hz = bytearray(d[0x40:0x80])
    hz[4:8] = b"\0\0\0\0"
    hcrc_int = zlib.crc32(bytes(hz)) & 0xffffffff
    ksz = be(d, 0x4c)
    dcrc_int = zlib.crc32(d[0x80:0x80 + ksz]) & 0xffffffff
    name = d[0x60:0x80].split(b"\0")[0].decode("latin1", errors="replace")
    print(f"  magic      : {imagic:08x} ({'OK' if imagic==UIMAGE_MAGIC else 'BAD'})  name='{name}'")
    print(f"  ih_size@0x4c: {ksz}   os/arch/type/comp@0x5c..0x60: {d[0x5c:0x60].hex()}")
    print(f"  hcrc int   : calc {hcrc_int:08x} stored {be(d,0x44):08x} -> {'VALID' if hcrc_int==be(d,0x44) else 'INVALID'}")
    print(f"  dcrc int   : calc {dcrc_int:08x} stored {be(d,0x58):08x} -> {'VALID' if dcrc_int==be(d,0x58) else 'INVALID'}")

    print("-- SquashFS @0x200040 --")
    print(f"  magic      : {d[KERN_END:KERN_END+4]!r} ({'OK' if d[KERN_END:KERN_END+4]==SQSH else 'BAD'})")
    if d[KERN_END:KERN_END + 4] == SQSH:
        s = d[KERN_END:]
        inodes = le(s, 0x04)
        blocksize = le(s, 0x0c)
        fragments = le(s, 0x10)
        comp = struct.unpack_from("<H", s, 0x14)[0]
        block_log = struct.unpack_from("<H", s, 0x16)[0]
        flags = struct.unpack_from("<H", s, 0x18)[0]  # fixed offset 0x18 (was 0x12)
        vmaj = struct.unpack_from("<H", s, 0x1c)[0]
        vmin = struct.unpack_from("<H", s, 0x1e)[0]
        bytes_used = struct.unpack_from("<Q", s, 0x28)[0]
        comp_names = {1: "gzip", 2: "lzma", 3: "lzo", 4: "xz", 5: "lz4", 6: "zstd"}
        print(f"  version    : {vmaj}.{vmin}   inodes={inodes}   fragments={fragments}")
        print(f"  comp       : {comp} ({comp_names.get(comp,'?')})")
        print(f"  block size : {blocksize} (1<<{block_log})")
        print(f"  flags      : 0x{flags:x}")
        print(f"  bytes_used : {bytes_used} (sqsh payload); region to file end = {len(s)}")
        print(f"  pad after  : {len(s)-bytes_used} bytes (file end - bytes_used)")
    return d


def main():
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    parent_dir = os.path.dirname(repo_root)
    if len(sys.argv) > 1:
        targets = [(p, os.path.basename(p)) for p in sys.argv[1:]]
    else:
        orig_candidates = [
            os.path.join(parent_dir, "Firmwares", "US_i29V1.0in_V1.0.0.8(1975)ORIG.bin"),
            os.path.join(parent_dir, "US_i29V1.0in_V1.0.0.8(1975)ORIG.bin"),
        ]
        orig_found = next((p for p in orig_candidates if os.path.exists(p)), orig_candidates[0])
        candidates = [
            (orig_found, "FACTORY_v8"),
            (os.path.join(parent_dir, "Firmwares", "US_i29V1.0in_V1.0.0.8(1975)WITH_TELNET.bin"), "TELNET_v8_mac"),
            (os.path.join(repo_root, "firmware", "US_i29V1.0in_V1.0.0.8_telnet_b256.bin"), "TELNET_v8_b256"),
            (os.path.join(repo_root, "firmware", "US_i29V1.0in_V1.0.0.8_telnet.bin"), "TELNET_v8_pad512k"),
        ]
        targets = [(p, lbl) for p, lbl in candidates if os.path.exists(p)]
        if not targets:
            sys.exit("Usage: verify_core.py <firmware.bin> [...]")

    loaded = {}
    for path, lbl in targets:
        loaded[lbl] = analyze(path, lbl)

    orig_v8 = next(
        (p for p in (
            os.path.join(parent_dir, "Firmwares", "US_i29V1.0in_V1.0.0.8(1975)ORIG.bin"),
            os.path.join(parent_dir, "US_i29V1.0in_V1.0.0.8(1975)ORIG.bin"),
        ) if os.path.exists(p)),
        "",
    )
    if orig_v8 and os.path.exists(orig_v8):
        f = open(orig_v8, "rb").read()
        print("\n\n######## CROSS COMPARISON VS FACTORY_v8 ########")
        allowed_diff_b256 = {*range(4, 8), *range(12, 16), *range(24, 28), *range(40, 44)}
        for lbl, t in loaded.items():
            if t == f:
                continue
            diffs = [i for i in range(HDR) if f[i] != t[i]]
            unexp = [i for i in diffs if i not in allowed_diff_b256]
            print(f"\n--- FACTORY_v8 vs {lbl} ---")
            print(f"  size                 : factory={len(f)} vs {len(t)} (delta {len(t)-len(f):+d})")
            print(f"  kernel 0x40..0x200040: {'IDENTICAL' if f[HDR:KERN_END]==t[HDR:KERN_END] else 'DIFFERENT'}")
            print(f"  header diff offsets  : {[hex(x) for x in diffs]} -> {'EXPECTED ONLY' if not unexp else f'UNEXPECTED {unexp}'}")


if __name__ == "__main__":
    main()
