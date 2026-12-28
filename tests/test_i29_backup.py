#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""tools/i29_backup.py with a router played by a program named ssh. With a real system: the step ram612 of tests/vm/i29_upgrade_paths.py."""
import hashlib, json, os, random, stat, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# name, offset, size, what it is on. As Linux gives them: the offset of a partition inside another one starts at that one
CHIP, IN = "/sys/devices/spi/mtd", "/sys/devices/spi/mtd/mtd5"
PARTS = [("Another chip", 0, 0x100000, "/sys/devices/pflash/mtd"), ("uboot", 0, 0x80000, CHIP), ("ubootconfigA", 0x80000, 0x20000, CHIP), ("ubootconfigB", 0xa0000, 0x20000, CHIP), ("calibration", 0xc0000, 0x40000, CHIP),
         ("firmware", 0x100000, 0xe00000, CHIP), ("kernel", 0, 0x200000, IN), ("rootfs", 0x200000, 0xc00000, IN), ("res", 0xf00000, 0x100000, CHIP)]
SSH = """#!%s
import json, os, sys
top = os.path.dirname(os.path.abspath(__file__))
s = json.load(open(os.path.join(top, "state")))
c = sys.argv[-1]
if s["mute"]: sys.exit(255)
if c.startswith("cat /tmp/sysinfo"):
    print(s["list"])
else:
    d = open(os.path.join(top, "flash"), "rb").read()
    out = b"".join(d[o:o + n] for o, n in (s["at"][x] for x in c.replace("/dev/", "").split()[1:]))
    sys.stdout.buffer.write(out[:len(out) - s["cut"]])
"""
fails = 0
if sys.platform == "win32":
    print("  --   a program named ssh cannot be played here: nothing is tested")
    sys.exit(0)

with tempfile.TemporaryDirectory() as t:
    flash = bytearray(random.Random(1).randbytes(16 << 20))
    flash[0xc0000:0xc0002] = b"\x1f\x8b"
    uboot = hashlib.sha256(flash[:0x80000]).hexdigest()

    def play(what, code, *texts, board="tenda,i29", parts=PARTS, mute=False, cut=0, blank=None, changed=False, flags="0x800", folder=None, known=uboot, start=None):
        global fails
        d = bytearray(flash)
        if blank:
            d[blank[0]:blank[0] + blank[1]] = b"\xff" * blank[1]
        if start:
            d[0xc0000:0xc0002] = start
        rows = ["mtd%d %s %d %d %s %s %s" % (i, on, o, n, flags, hashlib.sha256(d[o:o + n]).hexdigest(), name) for i, (name, o, n, on) in enumerate(parts)]
        if changed:
            d[0xf80000] ^= 1
        with open(os.path.join(t, "flash"), "wb") as fh:
            fh.write(d)
        with open(os.path.join(t, "state"), "w", encoding="utf-8") as fh:
            json.dump({"list": "\n".join([board] + rows), "at": {"mtd%d" % i: (o, n) for i, (_, o, n, _) in enumerate(parts)}, "mute": mute, "cut": cut}, fh)
        out = folder or tempfile.mkdtemp(dir=t)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "i29_backup.py"), out] + (["--uboot", known] if known else []), env=dict(os.environ, PATH=t + os.pathsep + os.environ["PATH"]), capture_output=True, text=True, check=False)
        ok = r.returncode == code and all(x in r.stdout + r.stderr for x in texts) and (code == 0 or "READY: /" not in r.stdout.replace("NOT READY", ""))
        print("  %s %s" % ("ok  " if ok else "FAIL", what))
        if not ok:
            fails += 1
            print(r.stdout + r.stderr)
        return out

    with open(os.path.join(t, "ssh"), "w", encoding="utf-8") as fh:
        fh.write(SSH % sys.executable)
    os.chmod(os.path.join(t, "ssh"), 0o755)
    got = play("a whole flash: neither another chip nor the partitions inside another one", 0, "READY: /", "reading uboot, ubootconfigA, ubootconfigB, calibration, firmware, res")
    with open(os.path.join(got, "i29-flash.bin"), "rb") as fh:
        same = fh.read() == bytes(flash)
    r = subprocess.run(["sha256sum", "-c", "--quiet", "SHA256SUMS"], cwd=got, check=False).returncode
    private = all(stat.S_IMODE(os.stat(os.path.join(got, f)).st_mode) == 0o600 for f in os.listdir(got))
    for what, ok in (("the file is the flash, byte for byte", same), ("eight files with their checksums", r == 0 and len(os.listdir(got)) == 8), ("nobody else on this computer can read them", private)):
        print("  %s %s" % ("ok  " if ok else "FAIL", what))
        fails += not ok
    play("no answer", 1, "no answer from root@192.168.2.1", mute=True)
    play("another device", 1, "this is not an i29", board="tplink,archer")
    play("a hole in the partitions", 1, "do not make a whole flash", parts=[p for p in PARTS if p[0] != "calibration"])
    play("a transfer cut before its end", 1, "NOT READY", "bytes received", cut=5000)
    play("a partition that changed while it was read", 1, "NOT READY", "res differs from the router", changed=True)
    play("a blank calibration", 1, "NOT READY", "calibration is missing or blank", blank=(0xc0000, 0x40000))
    play("a boot loader that the installer refuses is said now", 2, "REFUSED: the backup is good", uboot, known=None)
    play("a calibration that the installer refuses", 2, "REFUSED", "calibration does not have", start=b"\0\0")
    play("a system that can write the flash is said", 0, "this system can write the flash", flags="0xc00")
    play("a folder that already holds something", 1, "is not empty", folder=got)
    play("a folder inside a git repository", 1, "inside a git repository", folder=os.path.join(ROOT, "x-backup"))
    if os.path.exists(os.path.join(ROOT, "x-backup")):
        print("  FAIL a refusal leaves a folder in the repository")
        fails += 1

print("%d FAIL" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
