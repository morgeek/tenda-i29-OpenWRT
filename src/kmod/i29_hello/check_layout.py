#!/usr/bin/env python3
"""Fail unless a .ko has the stock i29 struct module layout (see build.sh)."""
import struct
import sys

EXPECT = {"size": 0x180, "align": 32, "init_module": 0xD4, "cleanup_module": 0x15C}


def main(path):
    d = open(path, "rb").read()
    assert d[:4] == b"\x7fELF" and d[4] == 1 and d[5] == 2, "not ELF32 big-endian"
    e_flags, = struct.unpack_from(">I", d, 0x24)
    shoff, = struct.unpack_from(">I", d, 0x20)
    shentsize, shnum, shstrndx = struct.unpack_from(">HHH", d, 0x2E)
    secs = [struct.unpack_from(">IIIIIIIIII", d, shoff + i * shentsize) for i in range(shnum)]
    stro = secs[shstrndx][4]

    def name(off, base):
        return d[base + off:d.index(b"\0", base + off)].decode()

    by = {name(s[0], stro): (i, s) for i, s in enumerate(secs)}
    idx, tm = by[".gnu.linkonce.this_module"]
    errs = []
    if e_flags != 0x70001001:
        errs.append("e_flags %#x != 0x70001001" % e_flags)
    if tm[5] != EXPECT["size"]:
        errs.append("this_module size %#x" % tm[5])
    if tm[8] != EXPECT["align"]:
        errs.append("this_module align %d" % tm[8])
    if d[tm[4] + 0x0C:tm[4] + 0x0D] == b"\0":
        errs.append("no module name at 0x0c")
    _, rel = by[".rel.gnu.linkonce.this_module"]
    _, sym = by[".symtab"]
    symstr = secs[sym[6]][4]
    found = {}
    for k in range(rel[5] // 8):
        off, info = struct.unpack_from(">II", d, rel[4] + 8 * k)
        st_name, = struct.unpack_from(">I", d, sym[4] + 16 * (info >> 8))
        found[name(st_name, symstr)] = (off, info & 0xFF)
    for s in ("init_module", "cleanup_module"):
        if found.get(s) != (EXPECT[s], 2):
            errs.append("%s reloc %r, want (%#x, R_MIPS_32)" % (s, found.get(s), EXPECT[s]))
    modinfo = d[by[".modinfo"][1][4]:][:by[".modinfo"][1][5]].split(b"\0")
    if b"license=GPL" not in modinfo:
        errs.append("license=GPL missing")
    if errs:
        sys.exit("%s: LAYOUT MISMATCH: %s" % (path, "; ".join(errs)))
    print("%s: layout OK (this_module 0x180, init 0xd4, exit 0x15c, e_flags 0x70001001)" % path)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        main(p)
