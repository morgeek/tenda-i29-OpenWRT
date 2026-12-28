#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""i29-state, i29-confirm, i29-flash and the network script of the rescue system under BusyBox, and i29-state against the guard running in the emulator.

    python3 test_scripts.py out/guard.img
"""
import hashlib
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_guard as g  # noqa: E402  (reads sys.argv[1])

check = g.check
SIZE = g.L["STATE_SIZE"]
tmp = tempfile.mkdtemp()
bindir = os.path.join(tmp, "bin")
os.mkdir(bindir)
for a in ("sh", "sed", "awk", "hexdump", "dd", "cut", "grep", "wc", "sha256sum", "tr", "cat", "head", "tail", "sleep", "touch", "rm"):
    os.symlink(shutil.which("busybox"), os.path.join(bindir, a))
os.symlink(os.path.join(HERE, "i29-state"), os.path.join(bindir, "i29-state"))
for name, text in (("erase", '#!/bin/sh\ntr "\\000-\\377" "\\377" < "$1" > "$1.n"; cat "$1.n" > "$1"\n'),
                   ("flashcp", '#!/bin/sh\n[ "$1" = -v ] || exit 1\ndd if="$2" of="$3" bs=65536 conv=notrunc 2>/dev/null\n')):
    with open(os.path.join(bindir, name), "w") as fh:
        fh.write(text)
    os.chmod(os.path.join(bindir, name), 0o755)
DEV = os.path.join(tmp, "state")
CMDLINE = os.path.join(tmp, "cmdline")
with open(CMDLINE, "w") as out:
    out.write("console=ttyLTQ0,115200 i29.boot=main i29.why=normal\n")
ENV = {"PATH": bindir, "I29_STATE_DEV": DEV, "I29_STATE_ERASE": "erase", "I29_CMDLINE": CMDLINE}


def sh(*args, **env):
    r = subprocess.run([os.path.join(bindir, "sh"), *args], capture_output=True, text=True, env=dict(ENV, **env))
    return r.returncode, (r.stdout + r.stderr).strip()


def state(*args):
    return sh(os.path.join(HERE, "i29-state"), *args)


def put(text):
    with open(DEV, "wb") as fh:
        fh.write(g.records(text).ljust(SIZE, b"\xff"))


def get():
    return open(DEV, "rb").read()


def test_same_rules():
    print("=== i29-state and the guard read the same history the same way")
    cases = ["", "A", "AA", "AAA", "AAAA", "AO", "AOA", "AAAO", "AOR", "AORA", "AORO", "AORT", "AAAT", "AAATA", "T", "R", "AOAOAA", "AAZ", "ZZZ", "AAARTA"]
    cases += ["".join(random.choice("AAAORTZ") for _ in range(random.randint(1, 12))) for _ in range(20)]
    bad = []
    for c in cases:
        put(c)
        said = "rescue system" in state("status")[1]
        if said != g.is_rescue(g.boot(g.make_flash(state=g.records(c)))):
            bad.append(c)
    check(not bad, "%d histories: same answer" % len(cases) + (" except " + ", ".join(bad) if bad else ""))


def test_actions():
    print("=== i29-state actions")
    put("AA")
    check(state("ok")[0] == 0 and get()[32:48] == b"O" * 16 and get()[48:] == b"\xff" * (SIZE - 48), "ok: one record added, nothing else changed")
    before = get()
    check(state("ok")[0] == 0 and get() == before, "ok again: nothing written")
    put("")
    state("ok")
    check(get()[:16] == b"O" * 16, "ok on an empty sector: written once")
    for action, letter in (("rescue", b"R"), ("retry", b"T")):
        put("AO")
        check(state(action)[0] == 0 and get()[32:48] == letter * 16, action)
    put("A" * 4000)
    check(state("ok")[0] == 0 and get()[:16] == b"O" * 16 and get()[16:] == b"\xff" * (SIZE - 16), "sector nearly full: erased, then written")
    put("AA")
    rc, out = sh(os.path.join(HERE, "i29-state"), "ok", I29_CMDLINE=os.devnull)
    check(rc == 1 and get() == g.records("AA").ljust(SIZE, b"\xff"), "not started by the guard (factory layout): nothing written")
    mtd = os.path.join(tmp, "mtd")
    with open(mtd, "w") as fh:
        fh.write('dev:    size   erasesize  name\nmtd2: 00010000 00010000 "guard"\nmtd3: 002f0000 00010000 "rescue"\n')
    for name, guard, rescue, want in (("today's", g.GUARD, g.RESCUE, "version %d, layout %d" % (g.L["BOOT_VERSION"], g.L["LAYOUT_VERSION"])),
                                      ("installed before the numbers", bytes(32) + b"i29 boot guard".ljust(32, b"\0"), bytes(32) + b"i29 rescue system".ljust(32, b"\0"), "version 1, layout 1")):
        for n, data in (("mtd2", guard), ("mtd3", rescue)):
            with open(os.path.join(tmp, n), "wb") as fh:
                fh.write(data[:4096])
        rc, out = sh(os.path.join(HERE, "i29-state"), "version", I29_PROC_MTD=mtd, I29_DEV=tmp)
        check(rc == 0 and out == "boot guard: %s\nrescue system: %s" % (want, want), "version, %s: %s" % (name, want))
    check(state("bogus")[0] == 1 and sh(os.path.join(HERE, "i29-state"), "status", I29_STATE_DEV="/nowhere")[0] == 1, "errors are reported")


def test_confirm():
    print("=== i29-confirm: this start works (A44)")
    box = os.path.join(tmp, "box")
    log = os.path.join(box, "log")
    os.makedirs(os.path.join(box, "etc"))
    src = open(os.path.join(HERE, "main", "i29-confirm.init"), encoding="utf-8").read()
    src = src.replace("/etc/.i29", box + "/etc/.i29").replace("/usr/sbin/i29-state", "sh " + os.path.join(HERE, "i29-state"))
    script = os.path.join(box, "confirm")

    def start(ssh=True, touch="", pro=True, listen=("0.0.0.0:443", "0.0.0.0:80"), web=("https://127.0.0.1:443/pro/", "http://127.0.0.1:80/pro/")):
        """Two starts have failed, this is the third. touch: what the kernel says to a write; web: the addresses that answer."""
        with open(script, "w", encoding="utf-8") as fh:              # functions: this BusyBox prefers its own commands to those of PATH
            fh.write('sleep() { echo "sleep $*" >> %s; }\nlogger() { echo "$*" >> %s; }\npidof() { [ $1 = dropbear ] && %s; }\n' % (log, log, "echo 1200" if ssh else "false"))
            fh.write('touch() { echo "touch: $1: %s" >&2; return 1; }\n' % touch if touch else "")
            fh.write(src + "\nstart\nwait\n")
        for name, text in (("ubus", '[ "$*" = "-t 10 list i29pro" ] && ' + ("echo i29pro" if pro else "exit 4")),
                           ("uci", 'case "$*" in *listen_https) echo "%s" ;; *listen_http) echo "%s" ;; *) exit 1 ;; esac' % listen),
                           ("uclient-fetch", 'for u; do :; done; case "$u" in %s) exit 0 ;; esac; exit 4' % ("|".join('"%s"' % w for w in web) or '""'))):
            with open(os.path.join(box, name), "w", encoding="utf-8") as fh:
                fh.write("#!/bin/sh\n%s\n" % text)
            os.chmod(os.path.join(box, name), 0o755)
        open(log, "w").close()
        put("AAA")
        sh(script, PATH=box + ":" + bindir)
        said = open(log, encoding="utf-8").read()
        assert "sleep 120" in said, said
        assert os.listdir(os.path.join(box, "etc")) == [], "a file is left in /etc"
        return get()[48:64] == b"O" * 16, said

    done, said = start()
    check(done and "boot confirmed" in said, "SSH runs and /etc can be written: confirmed")
    done, said = start(ssh=False)
    check(done, "SSH switched off, /pro/ answers: confirmed " + said.strip().replace("\n", " | "))
    done, said = start(ssh=False, listen=("192.168.1.5:8443", ""), web=("https://192.168.1.5:8443/pro/",))
    check(done, "the same with /pro/ on a chosen address and port")
    done, said = start(ssh=False, listen=("", "0.0.0.0:80 [::]:80"), web=("http://127.0.0.1:80/pro/",))
    check(done, "and with HTTP only")
    done, said = start(touch="No space left on device")
    check(done and "full" in said, "/overlay is full: confirmed, files can still be deleted, and the log says it")
    for name, args in (("neither SSH nor the web server", dict(ssh=False, web=())), ("the web server without the program of /pro/", dict(ssh=False, pro=False)),
                       ("/etc read-only", dict(touch="Read-only file system")), ("/etc that gives errors", dict(touch="I/O error"))):
        done, said = start(**args)
        check(not done and get() == g.records("AAA").ljust(SIZE, b"\xff") and "not confirmed" in said, name + ": not confirmed, and the log says why")


def test_flash():
    print("=== i29-flash refuses what it must not write")
    part = os.path.join(tmp, "mtd5")
    mtd = os.path.join(tmp, "mtd")
    with open(mtd, "w") as fh:
        fh.write('dev:    size   erasesize  name\nmtd0: 00080000 00010000 "uboot"\nmtd2: 00010000 00010000 "guard"\nmtd5: 00bf0000 00010000 "firmware"\n')
    with open(os.path.join(tmp, "mtd2"), "wb") as fh:
        fh.write(g.GUARD.ljust(0x10000, b"\xff"))
    good = struct.pack(">I", 0x27051956) + random.randbytes(1500000) + b"hsqs" + random.randbytes(500000)
    blank = b"\xff" * 0xbf0000

    def run(data, sha=None):
        img = os.path.join(tmp, "img")
        with open(img, "wb") as fh:
            fh.write(data)
        with open(part, "wb") as fh:
            fh.write(blank)
        put("AAA")
        rc, out = sh(os.path.join(HERE, "rescue", "i29-flash"), img, sha or hashlib.sha256(data).hexdigest(),
                     I29_PROC_MTD=mtd, I29_DEV=tmp, I29_FLASHCP="flashcp")
        return rc, out, open(part, "rb").read()

    rc, out, p = run(good)
    check(rc == 0 and p[:len(good)] == good and get()[48:64] == b"O" * 16, "a good image is written, and the failed attempts are forgotten")
    marked = run(good + b'{"i29_wifi_firmware": "V1.0.0.8"}')
    check("no Wi-Fi firmware" in out and marked[0] == 0 and "no Wi-Fi firmware" not in marked[1], "an image without the i29's Wi-Fi firmware: written, and said")
    rc, out = sh(os.path.join(HERE, "rescue", "i29-flash"), "erase", "yes", I29_PROC_MTD=mtd, I29_DEV=tmp, I29_ERASE="erase")
    check(rc == 0 and open(part, "rb").read() == blank, "erase yes: the whole main partition is blank")
    rc, out = sh(os.path.join(HERE, "rescue", "i29-flash"), "erase", I29_PROC_MTD=mtd, I29_DEV=tmp, I29_ERASE="erase")
    check(rc == 1, "erase without yes: refused")
    tenda = struct.pack(">I", 0x27051956) + bytes(60) + struct.pack(">I", 0x27051956) + random.randbytes(2000000)
    for name, data, sha in (("wrong SHA-256", good, "0" * 64), ("not an image", b"hello" * 400000, None), ("cut image", good[:900000], None),
                            ("no root file system", good.replace(b"hsqs", b"xxxx"), None), ("factory .bin without SquashFS at the right place", tenda, None),
                            ("larger than the partition", good + bytes(0xbf0000), None)):
        rc, out, p = run(data, sha)
        check(rc == 1 and p == blank, "%s: refused, nothing written" % name)
    # A whole Tenda firmware has the right first bytes, a root file system and a size that fits
    tenda = struct.pack(">I", 0x27051956) + bytes(28) + bytes.fromhex("0200000001064010") + bytes(24) + random.randbytes(2000000) + b"hsqs" + random.randbytes(500000)
    rc, out, p = run(tenda)
    check(rc == 1 and p == blank and "Tenda firmware" in out, "a whole Tenda firmware: refused, and named")
    # So does the complete image: guard, rescue system, then the main system (install/make_image.py)
    rc, out, p = run(g.GUARD.ljust(0x310000, b"\xff") + good)
    check(rc == 1 and p == blank and "complete image" in out, "the complete image of i29-install: refused, and named")
    rc, out, p = run(good + b'{ "metadata_version": "1.1", "compat_version": "%d.0" }' % g.L["LAYOUT_VERSION"])
    check(rc == 0 and p[:len(good)] == good, "an image made for this layout of the flash: written")
    rc, out, p = run(good + b'{ "metadata_version": "1.1", "compat_version": "%d.0" }' % (g.L["LAYOUT_VERSION"] + 1))
    check(rc == 1 and p == blank and "another layout" in out, "an image made for another layout: refused, and said")
    print("=== and on any flash without the boot guard")
    with open(part, "wb") as fh:
        fh.write(blank[:-4] + b"last")
    before = open(part, "rb").read()
    with open(mtd) as fh:
        table = fh.read()
    for name, text, first in (("Tenda's kernel where the guard should be", table, struct.pack(">I", 0x27051956) + bytes(28) + b"MIPS LTQCPE Linux-4.9.206"),
                              ("erased guard", table, b""), ("trial from RAM: no guard partition", table.replace('"guard"', '"kernel"'), g.GUARD)):
        with open(mtd, "w") as fh:
            fh.write(text)
        with open(os.path.join(tmp, "mtd2"), "wb") as fh:
            fh.write(first.ljust(0x10000, b"\xff"))
        for args in ([os.path.join(tmp, "img"), hashlib.sha256(open(os.path.join(tmp, "img"), "rb").read()).hexdigest()], ["erase", "yes"]):
            rc, out = sh(os.path.join(HERE, "rescue", "i29-flash"), *args, I29_PROC_MTD=mtd, I29_DEV=tmp, I29_FLASHCP="flashcp", I29_ERASE="erase")
            check(rc == 1 and "nothing is written" in out and open(part, "rb").read() == before, "%s, i29-flash %s: refused" % (name, "erase yes" if args[0] == "erase" else "<image>"))


def test_network():
    print("=== the rescue system's addresses, one socket after the other")
    net, run_dir, calls = (os.path.join(tmp, n) for n in ("net", "run", "calls"))
    os.mkdir(run_dir)
    for name in ("ip", "udhcpc"):
        with open(os.path.join(bindir, name), "w") as fh:
            fh.write('#!/bin/sh\necho "%s $*" >> %s\n' % (name, calls))
        os.chmod(os.path.join(bindir, name), 0o755)

    def step(**carriers):
        shutil.rmtree(net, ignore_errors=True)
        for name, up in carriers.items():
            os.makedirs(os.path.join(net, name))
            with open(os.path.join(net, name, "carrier"), "w") as fh:
                fh.write("%d\n" % up)
        open(calls, "w").close()
        rc, out = sh(os.path.join(HERE, "rescue", "net.sh"), "02:00:00:00:00:29", I29_NET=net, I29_RUN=run_dir, I29_ONCE="1", I29_CONSOLE="/dev/null")
        assert rc == 0, out
        import time
        time.sleep(0.3)                                                   # udhcpc is started in the background
        with open(calls) as fh:
            return fh.read().splitlines()

    added = "ip addr add 192.168.2.1/24 dev "
    c = step(eth0=1, lan0=0, lan1=0)
    check(added + "lan1" in c and not any("eth0" in x for x in c), "no cable yet: on LAN1, never on eth0, the inside of the switch")
    check(sorted(x.split()[4] for x in c if x.startswith("udhcpc")) == ["lan0", "lan1"] and "ip link set lan0 address 02:00:00:00:00:29" in c, "both sockets up, own MAC, DHCP on each")
    c = step(eth0=1, lan0=1, lan1=0)
    check(added + "lan0" in c and "ip addr del 192.168.2.1/24 dev lan1" in c and not any("udhcpc" in x or " up" in x for x in c), "cable in LAN0 only: the address moves there, nothing is started twice")
    check(not step(eth0=1, lan0=1, lan1=0) and not step(eth0=1, lan0=0, lan1=0), "nothing changes, or the cable is out for a moment: nothing is done")
    c = step(eth0=1, lan0=1, lan1=1)
    check(added + "lan1" in c and "ip addr add 169.254.29.29/16 dev lan1" in c and "ip -6 addr add fe80::29/64 dev lan1" in c
          and "ip -6 addr del fe80::29/64 dev lan0" in c,
          "cables in both: LAN1, the socket of U-Boot, with 169.254.29.29 and fe80::29 (N5), moved from LAN0")
    shutil.rmtree(run_dir)
    os.mkdir(run_dir)
    check(not step(lo=1), "no socket yet: it waits")
    check(added + "eth0" in step(eth0=1), "a machine without lan0 and lan1 (virtual): eth0")


if __name__ == "__main__":
    random.seed(2)
    test_same_rules()
    test_actions()
    test_confirm()
    test_flash()
    test_network()
    shutil.rmtree(tmp)
    print("\n%s" % ("ALL OK" if not g.rec.failures else "%d FAILURE(S)" % len(g.rec.failures)))
    sys.exit(1 if g.rec.failures else 0)
