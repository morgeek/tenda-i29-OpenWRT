#!/usr/bin/env python3
"""The French bench sheet (docs/history/FICHE_SEANCE_SERIE.md) types exactly the U-Boot commands that the emulator runs from
docs/guides/UART_RAM_BOOT.md (tools/emu_uboot_ramboot.py), and names only variant images that the CI builds."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
guide = open(os.path.join(ROOT, "docs", "guides", "UART_RAM_BOOT.md"), encoding="utf-8").read()
sheet = open(os.path.join(ROOT, "docs", "history", "FICHE_SEANCE_SERIE.md"), encoding="utf-8").read()
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def lines(block):
    return [line[2:].strip() for line in block.splitlines() if line.startswith("# ")]


emulated = {name: lines(body) for name, body in re.findall(r"<!-- emu:(\w+) -->\s*```uboot\n(.*?)```", guide, re.S)}
typed = [lines(body) for body in re.findall(r"```uboot\n(.*?)```", sheet, re.S)]
check(set(emulated) >= {"ram", "wifi", "ladder"}, "the guide has its emulated blocks ram, wifi, ladder")
check(len(typed) == 3, "the sheet has three U-Boot blocks (%d)" % len(typed))
for name, block in zip(("ram", "wifi", "ladder"), typed):
    check(block == emulated.get(name), "the sheet's %s block is the emulated one, line for line" % name)
for name in sorted(set(re.findall(r"i29-ram-([a-z0-9-]+)\.bin", sheet)) - {"debug"}):
    check(os.path.isfile(os.path.join(ROOT, "research", "kernel-6.12", "variants", name + ".dts")),
          "variant %s is built by research/kernel-6.12/variants" % name)
print("\n%d failure(s)" % fails)
sys.exit(1 if fails else 0)
