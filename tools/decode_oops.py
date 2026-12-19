#!/usr/bin/env python3
"""Names the addresses in a crash log of the i29's Linux 6.12, whose kernel does not know its own symbols (no room for KALLSYMS).

    python3 tools/decode_oops.py System.map LOG          # both from the same CI run: the folder debug/ of the artifact

LOG is the serial console log. Lines with code addresses (epc, ra, Call Trace...) are printed again with function+offset. Addresses inside
a module are named when the log holds /proc/modules (i29-report prints it), as module+offset.
"""
import bisect
import re
import sys


def symbols(path):
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            addr, kind, name = line.split()[:3]
            if kind in "tTwW":
                out.append((int(addr, 16) & 0xffffffff, name))
    return sorted(out)


def modules(text):
    """name size users deps state address"""
    return [(int(m[2], 16) & 0xffffffff, int(m[1]), m[0]) for m in re.findall(r"(?:^|\s)(\w+) (\d+) \d+ \S+ \w+ (0x[0-9a-fA-F]+)", text, re.M)]


def name(addr, syms, mods):
    for base, size, mod in mods:
        if base and base <= addr < base + size:
            return "%s+%#x" % (mod, addr - base)
    i = bisect.bisect_right(syms, (addr, "\x7f")) - 1
    if 0 <= i < len(syms) - 1 and addr < syms[-1][0]:
        return "%s+%#x" % (syms[i][1], addr - syms[i][0])
    return None


def decode(text, syms, mods):
    out, trace = [], False
    for line in text.splitlines():
        trace = trace or "Call Trace" in line
        if not trace and not re.search(r"\b(epc|ra|PC|RIP|Kernel panic|Oops|Unable to handle|BadVA)\b", line):
            continue
        names = [n for n in (name(int(a, 16) & 0xffffffff, syms, mods) for a in re.findall(r"\b(?:0x)?([0-9a-f]{8})\b", line)) if n]
        if trace and not names and not re.search(r"Call Trace|Code|\[<|^\s*$|Stack", line):
            trace = False
        out.append(line.rstrip() + ("      <- " + ", ".join(names) if names else ""))
    return out


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[2], encoding="latin1") as fh:
        text = fh.read()
    lines = decode(text, symbols(sys.argv[1]), modules(text))
    print("\n".join(lines) if lines else "no crash found in this log")


if __name__ == "__main__":
    main()
