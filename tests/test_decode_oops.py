#!/usr/bin/env python3
"""tools/decode_oops.py on a crash as MIPS prints it without KALLSYMS."""
import os
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import decode_oops as d  # noqa: E402

MAP = "60020000 T _text\n60021000 t setup_arch\n60030000 T start_kernel\n60031000 D jiffies\n60900000 T _etext\n"
LOG = """[    1.0] Linux version 6.12
wave600_wifi 1200128 0 - Live 0xc0200000 (O)
grx500_dsa 20480 0 - Live 0xc0100000
[   12.1] CPU 0 Unable to handle kernel paging request at virtual address 00000000, epc == c0200404, ra == 60021010
[   12.1] epc   : c0200404 0xc0200404
[   12.2] Call Trace:
[   12.2] [<c0100010>] 0xc0100010
[   12.2] [<60030020>] 0x60030020
[   12.2]
[   12.3] Code: 00000000
[   12.4] br-lan: port 1 entered
"""
with tempfile.TemporaryDirectory() as t:
    p = os.path.join(t, "m")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(MAP)
    out = "\n".join(d.decode(LOG, d.symbols(p), d.modules(LOG)))
bad = [x for x in ("wave600_wifi+0x404, setup_arch+0x10", "grx500_dsa+0x10", "start_kernel+0x20") if x not in out] + (["too much"] if "br-lan" in out or "Linux version" in out else [])
print(out if bad else "ALL OK")
sys.exit(1 if bad else 0)
