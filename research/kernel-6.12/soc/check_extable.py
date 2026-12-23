#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Every place where the kernel expects a fault on user memory must be the memory access itself.

    python3 check_extable.py <vmlinux> <prefix of the MIPS tools>

With EVA, an access with a large offset is assembled as two instructions, and the kernel then watches the first one: a bad
address from a program stops the kernel instead of giving an error to the program (soc/994-mips-uaccess-eva-offset.patch).
"""
import collections
import re
import struct
import subprocess
import sys
import tempfile

MEMORY = re.compile(r"^(l[bhw]u?e?|s[bhw]e?|[ls]w[lr]e?|lle?|sce?|[ls][wd]c1|cachee?|prefe?|synci)$")


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    vmlinux, prefix = sys.argv[1:]
    with tempfile.NamedTemporaryFile() as tmp:
        subprocess.run([prefix + "objcopy", "-O", "binary", "-j", "__ex_table", vmlinux, tmp.name], check=True)
        table = open(tmp.name, "rb").read()
    want = {struct.unpack(">I", table[i:i + 4])[0] for i in range(0, len(table), 8)}
    if len(want) < 100:
        sys.exit("FAIL: only %d entries: not a MIPS kernel with a table of this format?" % len(want))
    bad, seen, where = collections.Counter(), 0, ""
    with subprocess.Popen([prefix + "objdump", "-d", "--no-show-raw-insn", vmlinux], stdout=subprocess.PIPE, text=True) as p:
        for line in p.stdout:
            m = re.match(r"^[0-9a-f]+ <(.*)>:", line)
            if m:
                where = m[1]
                continue
            m = re.match(r"^\s*([0-9a-f]+):\s+(\S+)", line)
            if m and int(m[1], 16) in want:
                seen += 1
                if not MEMORY.match(m[2]):
                    bad["%s (%s)" % (where, m[2])] += 1
    print("%d guarded accesses, %d found in the code, %d on another instruction" % (len(want), seen, sum(bad.values())))
    for name, n in bad.most_common():
        print("  FAIL: %s, %d" % (name, n))
    sys.exit(bool(bad) or seen != len(want))


if __name__ == "__main__":
    main()
