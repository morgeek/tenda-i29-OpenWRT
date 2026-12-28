#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The device tree, the image recipe and layout.h must describe the same flash, without a gap or an overlap."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def read(*p):
    with open(os.path.join(HERE, *p), encoding="utf-8") as fh:
        return fh.read()


L = {m[0]: int(m[1], 0) for m in re.findall(r"#define (\w+)\s+(0x[0-9a-fA-F]+)\b", read("layout.h"))}


def partitions(text):
    text = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
    return {m[0]: (int(m[1], 0), int(m[2], 0), "read-only" in m[3])
            for m in re.findall(r'partition@[0-9a-f]+ \{[^}]*?label = "(\w+)";\s*reg = <(\w+) (\w+)>;([^}]*)\}', text)}


base, guard = partitions(read("..", "grx500_tenda_i29.dts")), partitions(read("grx500_tenda_i29-guard.dts"))
assert all(p[2] for p in base.values()), "RAM tests on Tenda's layout: every partition must be read-only"
parts = {k: v for k, v in base.items() if k not in ("firmware", "res")}
assert len(parts) == 4, parts
parts.update(guard)
end = 0
for name, (off, size, _) in sorted(parts.items(), key=lambda p: p[1]):
    assert off == end, "%s starts at %#x, expected %#x" % (name, off, end)
    assert off % 0x10000 == 0 and size % 0x10000 == 0, name + ": not on an erase block"
    end = off + size
assert end == 0x1000000, "the flash is 16 MiB, the partitions end at %#x" % end
for name, off, size in (("guard", "GUARD_OFF", "GUARD_SIZE"), ("rescue", "RESCUE_OFF", "RESCUE_SIZE"), ("bootstate", "STATE_OFF", "STATE_SIZE")):
    assert parts[name][:2] == (L[off], L[size]), name
assert parts["firmware"][0] == L["MAIN_OFF"]
assert L["STAGE_OFF"] + L["RESCUE_SIZE"] == 0x1000000 and L["MAIN_OFF"] + L["MAIN_INSTALL_MAX"] <= L["STAGE_OFF"], "copy of the rescue system during an installation"
assert parts["cfgbackup"][:2] == (L["CFG_OFF"], L["CFG_SIZE"]) and L["CFG_SIZE"] == 2 * 0x10000, "cfgbackup: two 64 KiB slots"
assert {n for n, p in parts.items() if not p[2]} == {"bootstate", "firmware", "cfgbackup"}, "everything below 4 MiB must be read-only"
# A guard, a rescue system or a main system made for one layout misreads another. A change of what is below needs a new LAYOUT_VERSION,
# with its line here, and the same number in the image (DEVICE_COMPAT_VERSION) and in i29-flash (A47)
LAYOUTS = {1: "GUARD 100000+10000 RESCUE 110000+2f0000 STATE 400000+10000 MAIN 410000 CFG fe0000+20000 records 16 A O R T slots I29CFG1"}
text = read("layout.h")
number = int(re.search(r"#define LAYOUT_VERSION\s+(\d+)", text)[1])
found = "GUARD %x+%x RESCUE %x+%x STATE %x+%x MAIN %x CFG %x+%x records %s %s slots %s" % (
    *(L[k] for k in ("GUARD_OFF", "GUARD_SIZE", "RESCUE_OFF", "RESCUE_SIZE", "STATE_OFF", "STATE_SIZE", "MAIN_OFF", "CFG_OFF", "CFG_SIZE")),
    re.search(r"#define REC_SIZE\s+(\d+)", text)[1], " ".join(re.search(r"#define REC_%s\s+'(.)'" % r, text)[1] for r in ("ATTEMPT", "OK", "RESCUE", "TRY")),
    re.search(r'\[ "\$1" = (\w+) \]', read("i29-cfgbackup"))[1])
assert found == LAYOUTS.get(number), "layout %d is another one: %s" % (number, found)
assert re.search(r"DEVICE_COMPAT_VERSION := (\d+)\.0", read("xrx500-tenda_i29-guard.mk"))[1] == str(number), "DEVICE_COMPAT_VERSION of the main image"
assert re.search(r"^LAYOUT=(\d+)", read("rescue", "i29-flash"), re.M)[1] == str(number), "LAYOUT of i29-flash"
size = int(re.search(r"define Device/tenda_i29-guard.*?IMAGE_SIZE := (\d+)k", read("xrx500-tenda_i29-guard.mk"), re.S).group(1))
assert size * 1024 == parts["firmware"][1], "IMAGE_SIZE"
print("layout OK: %d KiB for kernel, rootfs and /overlay, %d KiB that are never written again" % (parts["firmware"][1] // 1024, L["STATE_OFF"] // 1024))
sys.exit(0)
