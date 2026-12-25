#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The whole flash of an i29 in one file, checked, before the first installation. Only reads the router. Needs ssh on this computer.

    python3 tools/i29_backup.py FOLDER [--host 192.168.2.1] [--port 22]

For an i29 that runs i29 Pro from RAM (docs/guides/UART_RAM_BOOT.md), with a cable from this computer to LAN1: there, nobody
has to know a password, and no program writes the flash meanwhile. FOLDER is new and outside any git repository: the files hold
what identifies this router, and the names and passwords of its networks. Never publish them, never send them to anybody.

FOLDER receives i29-flash.bin (16 MiB), each partition in a file of its own, and SHA256SUMS. The last line is READY, NOT READY, or
REFUSED: the backup is good, but the installation will not take this router.
"""
import argparse, hashlib, os, re, subprocess, sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZE = 16 << 20
NEVER = ("uboot", "ubootconfigA", "ubootconfigB", "calibration")     # what no installation writes, and nobody else has
LIST = ("cat /tmp/sysinfo/board_name; cd /sys/class/mtd; for m in mtd[0-9] mtd[0-9][0-9]; do [ -r $m/offset ] && "
        "p=$(readlink -f $m) && echo \"$m ${p%/*} $(cat $m/offset) $(cat $m/size) $(cat $m/flags) $(sha256sum < /dev/$m | cut -c1-64) $(cat $m/name)\"; done; true")


def known_uboot():
    """the only boot loader that i29-install accepts, as written in its source"""
    with open(os.path.join(REPO, "research", "kernel-6.12", "antibrick", "install", "i29-install.c"), encoding="utf-8") as fh:
        return re.search(r'#define UBOOT_SHA256 "([0-9a-f]{64})"', fh.read())[1]


def in_git(path):
    path = os.path.abspath(path)
    while not os.path.exists(os.path.join(path, ".git")):
        path, last = os.path.dirname(path), path
        if path == last:
            return False
    return True


def cover(parts):
    """the partitions that make the whole flash. Those inside another one (kernel in firmware) count their offset from the start of that
    one, not of the flash: only what stands beside the boot loader is taken"""
    top = next((p["on"] for p in parts if p["name"] == NEVER[0]), None)
    r, at = sorted((p for p in parts if p["on"] == top), key=lambda p: p["offset"]), 0
    for p in r:
        if p["offset"] != at:
            return None
        at += p["size"]
    return r if at == SIZE else None


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("folder")
    a.add_argument("--host", default="192.168.2.1")
    a.add_argument("--port", default="22")
    a.add_argument("--uboot", default=known_uboot(), help=argparse.SUPPRESS)     # tests
    o = a.parse_args()
    if in_git(o.folder):
        sys.exit("STOPPED: %s is inside a git repository: these files are private" % o.folder)
    if os.path.exists(o.folder) and os.listdir(o.folder):
        sys.exit("STOPPED: %s is not empty: give a new folder" % o.folder)

    def router(command):
        # the key of a system in RAM is a new one at each start: nothing to compare it with, and nothing to keep
        r = subprocess.run(["ssh", "-p", o.port, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=" + os.devnull, "-o", "LogLevel=ERROR",
                            "-o", "ConnectTimeout=15", "root@" + o.host, command], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, check=False)
        if r.returncode:
            sys.exit("STOPPED: no answer from root@%s, or the session was cut. Is the cable in LAN1, and this computer at 192.168.2.2?" % o.host)
        return r.stdout

    text = router(LIST).decode("latin1").split("\n")
    if not text[0].startswith("tenda,i29"):
        sys.exit("STOPPED: this is not an i29 that runs i29 Pro (%s)" % text[0])
    parts = []
    for line in text[1:]:
        m = re.match(r"(mtd\d+) (\S+) (\d+) (\d+) (0x[0-9a-f]+) ([0-9a-f]{64}) (.+)$", line)
        if m:
            parts.append({"dev": m[1], "on": m[2], "offset": int(m[3]), "size": int(m[4]), "flags": int(m[5], 16), "sum": m[6], "name": m[7]})
    whole = cover(parts)
    if not whole:
        sys.exit("STOPPED: the partitions of this system do not make a whole flash of 16 MiB:\n" + "\n".join(text[1:]))
    print("reading %s, about a minute" % ", ".join(p["name"] for p in whole), flush=True)
    data = router("cat " + " ".join("/dev/" + p["dev"] for p in whole))
    os.umask(0o077)
    os.makedirs(o.folder, exist_ok=True)
    wrong, sums, start = [], {}, {}

    def keep(name, d):
        with open(os.path.join(o.folder, name), "wb") as fh:
            fh.write(d)
        sums[name] = hashlib.sha256(d).hexdigest()

    keep("i29-flash.bin", data)
    if len(data) != SIZE:
        wrong.append("%d bytes received, not %d" % (len(data), SIZE))
    for p in whole:
        d = data[p["offset"]:p["offset"] + p["size"]]
        name = "%s-%s.bin" % (p["dev"], re.sub(r"[^A-Za-z0-9_-]", "_", p["name"]))
        keep(name, d)
        start[p["name"]] = d[:2]
        ok = sums[name] == p["sum"]
        print("  %s %-12s %8d bytes%s" % ("ok  " if ok else "BAD ", p["name"], p["size"], "" if ok else ": not what the router reads"))
        if not ok:
            wrong.append(p["name"] + " differs from the router")
    for n in NEVER:
        d = next((data[p["offset"]:p["offset"] + p["size"]] for p in whole if p["name"] == n), None)
        if d is None or len(set(d)) < 2:
            wrong.append("%s is missing or blank" % n)
    with open(os.path.join(o.folder, "SHA256SUMS"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("".join("%s  %s\n" % (s, n) for n, s in sorted(sums.items())))
    if any(p["flags"] & 0x400 for p in whole):
        print("note: this system can write the flash. It is the one installed, or the wrong image: the one for a start from RAM cannot")
    if wrong:
        print("NOT READY: " + "; ".join(wrong) + ". Start again in a new folder")
        return 1
    private = "%s. Copy this folder to a second place before you go on. Private: never publish it" % os.path.abspath(o.folder)
    uboot = next(p["sum"] for p in whole if p["name"] == NEVER[0])
    # what i29-install checks before it writes: better known now than on the day of the installation
    refused = "its boot loader is not the one that the guard was written for (SHA-256 %s)" % uboot if uboot != o.uboot else \
        "its calibration does not have the expected form" if start["calibration"] != b"\x1f\x8b" else ""
    if refused:
        print("REFUSED: the backup is good, but the installation will not take this router: %s. Keep Tenda's system.\n%s" % (refused, private))
        return 2
    print("READY: " + private)
    return 0


if __name__ == "__main__":
    sys.exit(main())
