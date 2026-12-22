#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Puts Tenda's U-Boot where the emulator reads it: dumps/2026-12-14/, ignored by git.

    python3 tools/uboot_dump.py

The three files are Tenda and Intel code, so the tree does not hold them (maintainer, 2026-12-22). They were committed on
2026-12-14 and the history was kept: this takes them from commit SOURCE, then compares them with dumps/2026-12-14/SHA256SUMS.
Never write them back to a device.
"""
import hashlib
import os
import subprocess
import sys

SOURCE = "6ec2c5a31dc48fab7da0bf00d2f4c9d91afd10a2"          # the last commit of fix/audit-p0 that holds them
URL = "https://github.com/morgeek/tenda-i29-OpenWRT.git"
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(REPO, "dumps", "2026-12-14")
FILES = ("mtd1.bin", "uboot_main.bin", "uboot_full.dis")


def git(*args):
    return subprocess.run(("git", "-c", "safe.directory=" + REPO, "-C", REPO) + args, stdout=subprocess.PIPE, check=True, stderr=subprocess.DEVNULL if args[0] == "cat-file" else None).stdout


def expected():
    sums = {}
    with open(os.path.join(DIR, "SHA256SUMS"), encoding="ascii") as fh:
        for line in fh:
            part = line.split()
            if len(part) == 2 and len(part[0]) == 64:
                sums[part[1]] = part[0]
    return sums


def good(name, sums):
    path = os.path.join(DIR, name)
    if not os.path.exists(path):
        return False
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest() == sums[name]


def main():
    sums = expected()
    missing = [n for n in FILES if not good(n, sums)]
    if missing:
        try:
            git("cat-file", "-e", SOURCE + "^{commit}")
        except subprocess.CalledProcessError:
            git("fetch", "-q", "--depth", "1", URL, SOURCE)
    for name in missing:
        data = git("show", "%s:dumps/2026-12-14/%s" % (SOURCE, name))
        if hashlib.sha256(data).hexdigest() != sums[name]:
            sys.exit("%s: wrong SHA-256, nothing written" % name)
        with open(os.path.join(DIR, name), "wb") as fh:
            fh.write(data)
    print("U-Boot for the emulator: %s (%d taken from git, SHA-256 checked)" % (DIR, len(missing)))


if __name__ == "__main__":
    main()
