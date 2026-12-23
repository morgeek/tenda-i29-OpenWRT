#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""uci on a storage without room (100-commit-keep-the-file-when-the-write-fails.patch).

  python3 test_full_storage.py <uci sources> <libubox sources> [directory for the two programs]
Both are in build_dir/target-*/ of a built port. Builds uci for the PC with and without the patch, then fills a small tmpfs: needs
the right to mount (root in a "docker run --privileged"). "without" shows the defect; the others must hold with the patch.
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCES = "libuci.c file.c util.c delta.c parse.c blob.c cli.c".split()		# CMakeLists.txt of uci
bad = 0


def check(ok, what, detail=""):
    global bad
    print("  %-5s%s%s" % ("ok" if ok else "FAIL", what, "" if ok else ": %s" % (detail,)), flush=True)
    bad += not ok


def build(uci, ubox, out, patched):
    d = tempfile.mkdtemp()
    for f in glob.glob(uci + "/*.[ch]"):
        shutil.copy(f, d)
    os.makedirs(d + "/inc")
    os.symlink(os.path.abspath(ubox), d + "/inc/libubox")
    with open(d + "/file.c", encoding="utf-8") as fh:
        has = "failed = fflush(f2)" in fh.read()
    if patched != has:		# a port built before or after the patch entered it
        subprocess.run(["patch", "-d", d, "-p1", "-F0", "-s"] + ([] if patched else ["-R"]) + ["-i", glob.glob(HERE + "/100-*.patch")[0]], check=True)
    exe = os.path.join(out, "uci-" + ("with" if patched else "without"))
    subprocess.run(["gcc", "-static", "-O2", "-w", "-U_FORTIFY_SOURCE", "-D_FORTIFY_SOURCE=2", "-D_GNU_SOURCE", '-DUCI_PREFIX=""', "-I.", "-Iinc", "-o", exe] + SOURCES
                   + ["inc/libubox/" + f for f in ("blob.c", "blobmsg.c", "utils.c")], cwd=d, check=True)
    return exe


def full(exe, room, options):
    """A config file of so many options, "room" KiB left, one change. Returns what is left of it."""
    conf, delta = tempfile.mkdtemp(), tempfile.mkdtemp()
    subprocess.run(["mount", "-t", "tmpfs", "-o", "size=256k", "tmpfs", conf], check=True)
    try:
        def uci(*a):
            return subprocess.run([exe, "-c", conf, "-t", delta] + list(a), capture_output=True, text=True)
        before = "config system 's'\n" + "".join("\toption o%d 'a value of the owner, number %d'\n" % (i, i) for i in range(options))
        with open(conf + "/system", "w", encoding="utf-8") as fh:
            fh.write(before)
        st = os.statvfs(conf)
        with open(conf + "/filler", "wb") as fh:
            fh.write(b"x" * (st.f_bavail * st.f_bsize - room * 1024))
        uci("set", "system.s.new=1")
        r = uci("commit", "system")
        with open(conf + "/system", encoding="utf-8") as fh:
            after = fh.read()
        left = [f for f in os.listdir(conf) if f not in ("system", "filler")]
        os.unlink(conf + "/filler")
        uci("set", "system.s.new=2")
        again = uci("commit", "system").returncode
        return dict(rc=r.returncode, err=r.stderr, same=after == before, size=len(after), was=len(before), left=left, again=again,
                    value=uci("get", "system.s.new").stdout.strip(), kept=uci("get", "system.s.o0").stdout.strip())
    finally:
        subprocess.run(["umount", conf], check=True)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    out = sys.argv[3] if len(sys.argv) > 3 else tempfile.mkdtemp()
    old, new = (build(sys.argv[1], sys.argv[2], out, p) for p in (False, True))
    r = full(old, 0, 3)
    check(r["rc"] == 0 and r["size"] == 0, "without: no room, \"commit\" says 0 and the file is empty", r)
    r = full(old, 8, 400)
    check(r["rc"] == 0 and 0 < r["size"] < r["was"], "without: 8 KiB of room for 20 KiB, it says 0 and the file is cut", r)
    for room, options, what in ((0, 3, "no room"), (8, 400, "8 KiB of room for 20 KiB")):
        r = full(new, room, options)
        check(r["rc"] == 1 and "I/O error" in r["err"], "%s: \"commit\" says I/O error" % what, r)
        check(r["same"], "%s: the file is untouched" % what, r)
        check(not r["left"], "%s: no temporary file stays" % what, r)
        check(r["again"] == 0 and r["value"] == "2" and r["kept"], "%s: once there is room again, a change is saved" % what, r)
    r = full(new, 64, 400)
    check(r["rc"] == 0 and not r["same"] and r["size"] > r["was"], "enough room: saved as before", r)
    print("uci on a full storage: " + ("%d FAILED" % bad if bad else "ALL OK"))
    return bad != 0


if __name__ == "__main__":
    sys.exit(main())
