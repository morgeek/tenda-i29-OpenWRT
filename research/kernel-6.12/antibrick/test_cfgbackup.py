#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""i29-cfgbackup and its use by i29-flash, under BusyBox, on a file that stands for the "cfgbackup" partition.

    python3 test_cfgbackup.py

The flash is modelled as NOR: a write can only turn bits from 1 to 0, an erase sets a whole 64 KiB block to 0xff.
"""
import gzip
import hashlib
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
L = {m[0]: int(m[1], 0) for m in re.findall(r"#define (\w+)\s+(0x[0-9a-fA-F]+)\b", open(os.path.join(HERE, "layout.h")).read())}
SLOT = 0x10000
SIZE = L["CFG_SIZE"]
failures = []


def check(ok, what):
    print("  %s %s" % ("ok:  " if ok else "FAIL:", what))
    if not ok:
        failures.append(what)


tmp = tempfile.mkdtemp()
bindir = os.path.join(tmp, "bin")
os.mkdir(bindir)
for a in ("sh", "sed", "awk", "hexdump", "dd", "cut", "grep", "wc", "sha256sum", "tr", "cat", "head", "tail", "tar", "gzip", "mkdir", "rm",
          "find", "sort", "date", "sleep", "printf", "echo", "cp", "touch", "true", "false"):
    os.symlink(shutil.which("busybox"), os.path.join(bindir, a))
os.symlink(shutil.which("flock"), os.path.join(bindir, "flock"))  # OpenWrt's BusyBox has it, not the one of Ubuntu
for s in ("i29-cfgbackup", "i29-state"):
    os.symlink(os.path.join(HERE, s), os.path.join(bindir, s))
DEV = os.path.join(tmp, "cfgbackup")
ROOT = os.path.join(tmp, "root")        # the settings of the "router"
OUT = os.path.join(tmp, "restored")     # where a restore unpacks
# NOR model: the slot writer erases its block (0xff), then ANDs the new bytes in; a mark (dd conv=notrunc) is ANDed too.
nor = os.path.join(tmp, "nor.py")
with open(nor, "w") as fh:
    fh.write("""import sys
dev, off, src = sys.argv[1], int(sys.argv[2]), sys.argv[3]
erase = len(sys.argv) > 4
new = open(src, 'rb').read()
d = bytearray(open(dev, 'rb').read())
if erase:
    end = off + (len(new) + 0xffff) // 0x10000 * 0x10000
    d[off:end] = b'\\xff' * (end - off)
for i, b in enumerate(new):
    d[off + i] &= b
open(dev, 'wb').write(d)
""")
CUT = os.path.join(tmp, "cut_at")       # when present: number of bytes written before the power goes
for name, text in (
        ("fake_write", '#!/bin/sh\nif [ -f "%s" ]; then head -c "$(cat %s)" "$2" > "$2.cut"; set -- "$1" "$2.cut"; fi\n'
                       'exec python3 %s "%s" "$(($1 * 65536))" "$2" erase\n' % (CUT, CUT, nor, DEV)),
        ("fake_erase", '#!/bin/sh\npython3 -c "import sys; open(sys.argv[1], \'wb\').write(b\'\\\\xff\' * %d)" "$1"\n' % SIZE),
        ("backup", '#!/bin/sh\ncd "%s" && tar -czf "$1" etc\n' % ROOT),
        ("flashcp", '#!/bin/sh\n[ "$1" = -v ] || exit 1\ndd if="$2" of="$3" bs=65536 conv=notrunc 2>/dev/null\n'),
        ("erase", '#!/bin/sh\ntr "\\000-\\377" "\\377" < "$1" > "$1.n"; cat "$1.n" > "$1"\n')):
    with open(os.path.join(bindir, name), "w") as fh:
        fh.write(text)
    os.chmod(os.path.join(bindir, name), 0o755)
os.symlink(shutil.which("python3"), os.path.join(bindir, "python3"))
STATE = os.path.join(tmp, "state")
CMDLINE = os.path.join(tmp, "cmdline")
with open(CMDLINE, "w") as out:
    out.write("console=ttyLTQ0,115200 i29.boot=rescue i29.why=button\n")
MOUNTS = os.path.join(tmp, "mounts")    # /overlay is on the flash, except at the first start, before it is ready
ALERT = os.path.join(tmp, "i29_restore.alert")
ENV = {"PATH": bindir, "TMPDIR": tmp, "I29_PROC_MOUNTS": MOUNTS, "I29_CFG_DEV": DEV, "I29_CFG_WRITE": "fake_write", "I29_CFG_ERASE": "fake_erase",
       "I29_CFG_BACKUP": "backup", "I29_CFG_ROOT": OUT, "I29_STATE_DEV": STATE, "I29_STATE_ERASE": "erase", "I29_CMDLINE": CMDLINE}


def sh(*args, **env):
    r = subprocess.run([os.path.join(bindir, "sh"), *args], capture_output=True, text=True, env=dict(ENV, **env))
    return r.returncode, (r.stdout + r.stderr).strip()


def cfg(*args, **env):
    return sh(os.path.join(HERE, "i29-cfgbackup"), *args, **env)


def flash():
    return open(DEV, "rb").read()


def blank():
    with open(DEV, "wb") as fh:
        fh.write(b"\xff" * SIZE)


def settings(**files):
    shutil.rmtree(ROOT, ignore_errors=True)
    for path, text in files.items():
        p = os.path.join(ROOT, "etc", *path.split("__"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as fh:
            fh.write(text)


def header(n):
    return flash()[n * SLOT:n * SLOT + 127].split()


def restored(path):
    try:
        with open(os.path.join(OUT, "etc", *path.split("__"))) as fh:
            return fh.read()
    except OSError:
        return None


def overlay(on_flash):
    with open(MOUNTS, "w") as fh:
        fh.write("/dev/mtdblock6 /overlay jffs2 rw,noatime 0 0\noverlayfs:/overlay / overlay rw 0 0\n" if on_flash else
                 "tmpfs /tmp/root tmpfs rw 0 0\noverlayfs:/tmp/root / overlay rw 0 0\n")


def alert():
    try:
        with open(ALERT) as fh:
            return fh.read().strip()
    except OSError:
        return ""


def test_save():
    print("=== save: two slots in turn, only when the settings change")
    blank()
    check(cfg("status") == (0, "no copy of the settings"), "erased partition: no copy")
    settings(config__network="config interface 'lan'\n", shadow="root:$1$abc:0:0:99999:7:::\n")
    rc, out = cfg("save")
    check(rc == 0 and header(0)[:2] == [b"I29CFG1", b"1"] and flash()[SLOT:] == b"\xff" * SLOT, "first copy in slot 0, slot 1 untouched")
    before = flash()
    subprocess.run(["sleep", "1.1"])
    rc, out = cfg("save")
    check(rc == 0 and flash() == before, "same settings a second later (new archive dates): nothing written")
    settings(**{"config__network": "config interface 'lan'\n", "shadow": "root:$1$abc:0:0:99999:7:::\n", "i29pro_audit.log": "one more line\n"})
    rc, out = cfg("save")
    check(rc == 0 and flash() == before, "only the journal of /pro/ changed: nothing written")
    settings(config__network="config interface 'lan'\n\toption proto 'dhcp'\n", shadow="root:$1$abc:0:0:99999:7:::\n")
    rc, out = cfg("save")
    check(rc == 0 and header(1)[:2] == [b"I29CFG1", b"2"] and flash()[:SLOT] == before[:SLOT], "changed: copy 2 in slot 1, copy 1 kept")
    settings(config__network="three\n", shadow="root:$1$abc:0:0:99999:7:::\n")
    cfg("save")
    check(header(0)[1] == b"3" and header(1)[1] == b"2", "copy 3 replaces the oldest one (slot 0)")
    rc, out = cfg("status")
    check(rc == 0 and out.startswith("copy 3 of ") and out.endswith("slot 0"), "status: " + out)


def test_power_cut():
    print("=== power cut while a slot is written")
    good = flash()
    for at in (0, 100, 200, 300, 1500):
        with open(DEV, "wb") as fh:
            fh.write(good)
        settings(config__network="four %d\n" % at, shadow="x\n", noise=random.randbytes(2000).hex())
        with open(CUT, "w") as fh:
            fh.write(str(at))
        rc, out = cfg("save")
        os.remove(CUT)
        check(rc == 1 and cfg("status")[1].startswith("copy 3 ") and flash()[:SLOT] == good[:SLOT],
              "cut after %d bytes: refused, copy 3 still there and whole" % at)
    rc, out = cfg("save")
    check(rc == 0 and header(1)[1] == b"4" and cfg("status")[1].startswith("copy 4 "), "next save goes to the damaged slot")
    with open(DEV, "r+b") as fh:
        fh.seek(SLOT + 300)
        fh.write(b"\x00")
    check(cfg("status")[1].startswith("copy 3 "), "a slot whose archive does not match its sum is ignored")
    with open(DEV, "wb") as fh:
        fh.write(random.randbytes(SIZE))
    check(cfg("status") == (0, "no copy of the settings"), "garbage (the rescue copy of an installation): no copy")


def test_restore():
    print("=== restore after a main system written again from the rescue system")
    blank()
    settings(config__network="mine\n", shadow="root:$1$mine:0:0:99999:7:::\n", dropbear__authorized_keys="ssh-ed25519 AAAA me\n")
    cfg("save")
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    rc, out = cfg("restore", "if-asked")
    check(rc == 0 and restored("config__network") is None, "first start without a request (factory reset): nothing restored")
    rc, out = cfg("request")
    check(rc == 0 and flash()[128:144] == b"R" * 16, "request: a mark over the erased bytes, nothing else changed")
    check("restore asked" in cfg("status")[1], "status shows the request")
    settings(config__network="defaults\n", shadow="root:::0:0:99999:7:::\n")
    before = flash()
    rc, out = cfg("save")
    check(rc == 0 and flash() == before and "pending" in out, "save before the restore: the default settings do not replace the copy")
    rc, out = cfg("restore", "if-asked")
    check(rc == 0 and restored("config__network") == "mine\n" and restored("dropbear__authorized_keys") == "ssh-ed25519 AAAA me\n",
          "first start with a request: settings unpacked")
    check("restore asked" not in cfg("status")[1], "status does not announce it any more")
    settings(config__network="mine\n", shadow="root:$1$mine:0:0:99999:7:::\n", dropbear__authorized_keys="ssh-ed25519 AAAA me\n")
    rc, out = cfg("save")
    check(rc == 0 and flash()[192:208] == b"D" * 16 and header(1)[1] == b"2" and restored(".i29-restored") is None,
          "the first save, 5 minutes after the start: marked as done, and a clean copy starts")
    shutil.rmtree(OUT)
    os.makedirs(OUT)
    rc, out = cfg("restore", "if-asked")
    check(rc == 0 and restored("config__network") is None, "a later first start (factory reset) restores nothing")
    rc, out = cfg("restore")
    check(rc == 0 and restored("config__network") == "mine\n", "restore by hand")
    x = os.path.join(tmp, "x.tgz")
    rc, out = cfg("extract", x)
    check(rc == 0 and subprocess.run(["tar", "-tzf", x], capture_output=True, text=True).stdout.count("etc/") >= 3, "extract: a sysupgrade backup")


def new_system():
    """The first start of a main system written by i29-flash: nothing in it yet."""
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)


def arrived(whole=True):
    """What an update leaves of the settings that it keeps, until the end of the first start. Not whole: the power went while it was written."""
    data = gzip.compress(random.randbytes(3000))
    with open(os.path.join(OUT, "sysupgrade.tgz"), "wb") as fh:
        fh.write(data if whole else data[:1500])


def test_restore_fails():
    print("=== the settings cannot be put back at the first start (A43)")
    blank()
    settings(config__network="mine\n", config__wireless="my Wi-Fi\n")
    cfg("save")
    cfg("request")
    new_system()
    with open(os.path.join(OUT, "etc"), "w") as fh:         # a file where the archive has a folder: tar cannot unpack
        fh.write("in the way\n")
    rc, out = cfg("restore", "if-asked")
    check(rc == 1 and flash()[128:192] == b"R" * 16 + b"F" * 48 and flash()[192:208] == b"\xff" * 16, "three tries, each one counted in the flash: " + out.splitlines()[-1])
    check("not put back" in alert() and len(alert()) < 63, "/pro/ is told: " + alert())
    check("retry" in cfg("status")[1] and "restore asked" not in cfg("status")[1], "so does status")
    mine = flash()[:SLOT]
    settings(config__network="made again by hand\n")
    rc, out = cfg("save")
    check(rc == 0 and header(1)[:2] == [b"I29CFG1", b"2"] and flash()[:SLOT] == mine, "copies are made again, beside the one that could not come back")
    settings(config__network="made again by hand, twice\n")
    rc, out = cfg("save")
    check(rc == 0 and header(1)[1] == b"3" and flash()[:SLOT] == mine, "and never over it")
    new_system()
    rc, out = cfg("restore", "if-asked")
    check(rc == 0 and restored("config__network") is None, "a later first start (upgrade, factory reset) does not bring the old settings back by surprise")
    os.remove(ALERT) if alert() else None
    cfg("tell")
    check("not put back" in alert(), "told again after each start, until somebody chooses")
    rc, out = cfg("retry")
    check(rc == 0 and restored("config__wireless") == "my Wi-Fi\n" and restored("config__network") == "mine\n" and not alert(), "retry, once the cause is gone: the settings are back, nothing more to tell")
    check(cfg("retry")[0] == 1, "retry with nothing to put back: said")
    settings(config__network="mine, again\n")
    cfg("save")
    check(header(0)[1] == b"4" and header(1)[1] == b"3", "and the two slots are used in turn again")

    blank()
    settings(config__network="mine\n")
    cfg("save")
    cfg("request")
    new_system()
    with open(os.path.join(OUT, "etc"), "w") as fh:
        fh.write("in the way\n")
    cfg("restore", "if-asked")
    new_system()
    rc, out = cfg("restore", "if-asked")
    check(rc == 0 and restored("config__network") is None, "nor does it when no copy was made since")
    rc, out = cfg("request")
    check(rc == 1 and "could not be put back" in out, "asked again by i29-flash for the same copy: refused, and said")
    rc, out = cfg("keep")
    settings(config__network="new\n")
    cfg("save")
    settings(config__network="newer\n")
    cfg("save")
    check(rc == 0 and not alert() and header(0)[1] == b"3" and header(1)[1] == b"2", "keep: today's settings are the good ones, the old copy may go")

    print("=== a failure that does not last, and power cuts at the first start")
    blank()
    settings(config__network="mine\n")
    cfg("save")
    cfg("request")
    new_system()
    with open(os.path.join(bindir, "tar_once"), "w") as fh:
        fh.write('#!/bin/sh\n[ -e "%s/seen" ] || { : > "%s/seen"; echo "tar: short read" >&2; exit 1; }\nexec tar "$@"\n' % (tmp, tmp))
    os.chmod(os.path.join(bindir, "tar_once"), 0o755)
    rc, out = cfg("restore", "if-asked", I29_CFG_TAR="tar_once")
    check(rc == 0 and restored("config__network") == "mine\n" and flash()[144:176] == b"F" * 16 + b"\xff" * 16 and not alert() and "short read" in out,
          "one bad try, then a good one: the settings are back")

    print("=== the first start does not go to its end")
    blank()
    cfg("save")
    cfg("request")
    new_system()
    overlay(False)
    rc, out = cfg("restore", "if-asked")
    check(rc == 0 and restored("config__network") == "mine\n" and flash()[192:208] == b"\xff" * 16, "/overlay still in RAM: unpacked, not marked as done yet")
    rc, out = cfg("save")
    check(rc == 0 and flash()[SLOT:] == b"\xff" * SLOT and flash()[192] == 0xff, "no copy either, as long as they are in RAM only")
    new_system()                                            # the power goes before /overlay is on the flash: all is lost
    rc, out = cfg("restore", "if-asked")
    check(rc == 0 and restored("config__network") == "mine\n", "the power goes at that moment: the next start puts them back again")
    overlay(True)                                           # this image does not work: three starts, the rescue system, a good image
    rc, out = cfg("request")
    new_system()
    rc, out = cfg("restore", "if-asked")
    check(rc == 0 and restored("config__network") == "mine\n", "a bad image, then a good one before the first save: the settings are put back in the good one too")
    with open(os.path.join(OUT, "etc", "config", "network"), "w") as fh:     # sysupgrade keeps the settings and the mark (keep.d)
        fh.write("changed since\n")
    arrived()
    rc, out = cfg("restore", "if-asked")
    check(rc == 0 and restored("config__network") == "changed since\n", "an upgrade that keeps the settings, before the first save: they are not overwritten")
    rc, out = cfg("keep")
    new_system()
    rc, out = cfg("restore", "if-asked")
    check(rc == 0 and restored("config__network") is None, "keep, or i29-flash ... nosettings: asked for with the image before, not put back in this one")


def test_upgrade():
    print("=== an update that keeps the settings (T268)")

    def update():
        """What /pro/ does before sysupgrade, from a system that runs"""
        blank()
        new_system()
        os.makedirs(os.path.join(OUT, "etc"), exist_ok=True)
        settings(config__network="mine\n")
        return cfg("upgrade")
    rc, out = update()
    check(rc == 0 and flash()[128:144] == b"R" * 16 and restored(".i29-restored") == "1\n" and "restore asked" not in cfg("status")[1], "a copy is made, and its request waits without a word: " + out)
    with open(os.path.join(OUT, "etc", "config"), "a"):
        pass                                                # (a file where the copy has a folder: an unpacking would be seen)
    arrived()
    rc, out = cfg("restore", "if-asked")
    check(rc == 0 and not out and flash()[144] == 0xff, "the settings arrive with the update: nothing is put back")
    os.remove(os.path.join(OUT, "etc", "config"))
    rc, out = cfg("save")
    check(rc == 0 and flash()[192:208] == b"D" * 16 and header(1)[1] == b"2" and flash()[SLOT + 128] == 0xff and restored(".i29-restored") is None, "at the next save the request is withdrawn, and a new copy has none")
    new_system()
    rc, out = cfg("restore", "if-asked")
    check(rc == 0 and restored("config__network") is None, "a factory reset after that brings nothing back")
    update()
    new_system()                                            # the power goes once the new system is written, before its settings are
    rc, out = cfg("restore", "if-asked")
    check(rc == 0 and restored("config__network") == "mine\n", "the power goes before the settings are written: the new system takes them from the copy")
    update()                                                # /etc/.i29-restored is the first file of the archive: it can be there alone
    arrived(False)
    rc, out = cfg("restore", "if-asked")
    check(rc == 0 and restored("config__network") == "mine\n", "the power goes while they are written: only their beginning has arrived, all of them come from the copy")
    update()
    rc, out = cfg("upgrade")
    check(rc == 0 and header(1)[1] == b"2" and flash()[SLOT + 128] == ord("R") and flash()[192] == ord("D") and restored(".i29-restored") == "2\n", "an update that did not begin, then another: one request, for the newest copy")


def test_limits():
    print("=== limits and errors")
    blank()
    settings(config__network="small\n")
    cfg("save")
    before = flash()
    settings(config__network="small\n", big=random.randbytes(80000).hex())
    rc, out = cfg("save")
    check(rc == 1 and "more than" in out and flash() == before, "settings larger than a slot: refused, the copy is kept")
    check(cfg("erase")[0] == 1 and flash() == before, "erase without yes: refused")
    rc, out = cfg("erase", "yes")
    check(rc == 0 and flash() == b"\xff" * SIZE, "erase yes: both slots blank")
    check(cfg("status", I29_CFG_DEV="/nowhere")[0] == 1, "no partition (factory layout): error")
    check(cfg("bogus")[0] == 1, "unknown command: error")


def test_forget():
    print("=== before a factory reset: nothing is left, and nothing comes back")
    off = os.path.join(tmp, "i29-cfgbackup.off")
    blank()
    settings(shadow="root:$1$old:0:0:99999:7:::\n")
    cfg("save")
    settings(shadow="root:$1$new:0:0:99999:7:::\n")
    cfg("save")
    check(header(0)[:1] == header(1)[:1] == [b"I29CFG1"], "two copies")
    rc, out = cfg("forget")
    check(rc == 0 and flash() == b"\xff" * SIZE, "forget: both slots blank")
    rc, out = cfg("save")
    check(rc == 0 and "not saved" in out and flash() == b"\xff" * SIZE, "the service does not write one again before the restart")
    os.remove(off)  # the restart
    rc, out = cfg("save")
    check(rc == 0 and header(0)[:2] == [b"I29CFG1", b"1"], "after the restart it does")

    settings(shadow="root:$1$late:0:0:99999:7:::\n")
    with open(os.path.join(bindir, "slow_backup"), "w") as fh:
        fh.write('#!/bin/sh\nsleep "$SLOW"\nexec backup "$1"\n')
    os.chmod(os.path.join(bindir, "slow_backup"), 0o755)

    def slow_save(seconds):
        p = subprocess.Popen([os.path.join(bindir, "sh"), os.path.join(HERE, "i29-cfgbackup"), "save"],
                             env=dict(ENV, I29_CFG_BACKUP="slow_backup", SLOW=str(seconds)), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.7)
        return p
    late = slow_save(2)
    rc, out = cfg("forget")
    check(late.wait(20) == 0 and rc == 0 and flash() == b"\xff" * SIZE, "a copy being made at that moment does not stay either")
    os.remove(off)
    cfg("save")
    late = slow_save(8)
    rc, out = cfg("save", I29_CFG_WAIT="1")
    check(rc == 1 and "has not ended" in out, "a second copy does not wait for ever for the first")
    rc, out = cfg("forget", I29_CFG_WAIT="1")
    check(late.poll() is None and rc == 0 and "all the same" in out and flash() == b"\xff" * SIZE, "nor does a factory reset: it erases")
    check(late.wait(20) == 0 and flash() == b"\xff" * SIZE, "and a copy that ends after that is not written")
    os.remove(off)
    cfg("save")
    before = flash()
    rc, out = cfg("forget", I29_CFG_ERASE="false")
    check(rc == 1 and "erase failed" in out and flash() == before, "an erase that fails is said")
    rc, out = cfg("forget", I29_CFG_ERASE="true")
    check(rc == 1 and "still there" in out, "so is one that did nothing")
    os.remove(off)


def test_flash():
    print("=== i29-flash in the rescue system asks for the restore, and erases the copy with the main system")
    part = os.path.join(tmp, "mtd5")
    mtd = os.path.join(tmp, "mtd")
    with open(mtd, "w") as fh:
        fh.write('dev:    size   erasesize  name\nmtd2: 00010000 00010000 "guard"\nmtd5: 00bd0000 00010000 "firmware"\n'
                 'mtd6: 00020000 00010000 "cfgbackup"\n')
    with open(os.path.join(tmp, "mtd2"), "wb") as fh:     # i29-flash writes only behind an installed guard (its name at +32)
        fh.write((bytes(32) + b"i29 boot guard").ljust(0x10000, b"\xff"))
    good = struct.pack(">I", 0x27051956) + random.randbytes(1500000) + b"hsqs" + random.randbytes(500000)
    img = os.path.join(tmp, "img")
    with open(img, "wb") as fh:
        fh.write(good)
    sha = hashlib.sha256(good).hexdigest()

    def run(*extra):
        with open(part, "wb") as fh:
            fh.write(b"\xff" * 0xbd0000)
        with open(STATE, "wb") as fh:
            fh.write(b"\xff" * 0x10000)
        return sh(os.path.join(HERE, "rescue", "i29-flash"), img, sha, *extra, I29_PROC_MTD=mtd, I29_DEV=tmp, I29_FLASHCP="flashcp")

    blank()
    rc, out = run()
    check(rc == 0 and "No copy of the settings" in out and flash() == b"\xff" * SIZE, "no copy: written, defaults announced")
    settings(config__network="mine\n")
    cfg("save")
    rc, out = run()
    check(rc == 0 and "restored at its first start" in out and flash()[128:129] == b"R", "a copy: the restore is asked for")
    blank()
    cfg("save")
    rc, out = run("nosettings")
    check(rc == 0 and "default settings" in out and flash()[128:129] == b"\xff", "nosettings: no request")
    run()
    rc, out = run("nosettings")
    check(rc == 0 and flash()[128] == ord("R") and flash()[192] == ord("D"), "nosettings after an image with settings: the request of before is withdrawn")
    check(run("other")[0] == 1, "a third argument other than nosettings: refused")
    rc, out = sh(os.path.join(HERE, "rescue", "i29-flash"), "erase", "yes", I29_PROC_MTD=mtd, I29_DEV=tmp, I29_ERASE="erase")
    check(rc == 0 and flash() == b"\xff" * SIZE and open(part, "rb").read() == b"\xff" * 0xbd0000, "erase yes: main system and copy blank")


if __name__ == "__main__":
    random.seed(3)
    overlay(True)
    test_save()
    test_power_cut()
    test_restore()
    test_restore_fails()
    test_upgrade()
    test_limits()
    test_forget()
    test_flash()
    shutil.rmtree(tmp)
    print("\n%s" % ("ALL OK" if not failures else "%d FAILURE(S)" % len(failures)))
    sys.exit(1 if failures else 0)
