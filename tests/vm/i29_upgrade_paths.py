#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Updates of a virtual i29, from Tenda's firmware and from the modified firmware v4.2.0, up to Linux 6.12.

    python3 tests/vm/i29_upgrade_paths.py STEP... --dir DIR     # steps in this order: base tenda612 pro612 page612 new612 main612 ram612 round612 faults612 restore612

    base      Tenda's firmware unlocked by build_final.py of v4.2.0, then deploy_pro_stack.sh of v4.2.0 over telnet, as its README says
    tenda612  unlocked Tenda firmware without any Pro stack -> Linux 6.12 with i29-install, over telnet
    pro612    base -> Linux 6.12 with i29-install, over SSH
    page612   Tenda's firmware as it leaves the factory (FACTORY.bin) -> Linux 6.12 with page.bin (make_image.py --tenda), given to the
              page of Tenda's own system as a browser does, and what a power cut leaves at each moment (A58). By hand; main612 may follow,
              and then says FAIL for the Wi-Fi files if page.bin holds them, as the complete one does
    new612    full.img in a flash, without any system before it (CI: no file of Tenda needed)
    ram612    the system of the image for tests from RAM (ram-squashfs.bin: its sysupgrade twin; malta-ram.elf: BOARD=tenda,i29)
    main612   the 6.12 system that the step before has installed: its own start, /pro/, settings, copy of the settings
    round612  old612.bin (the image on the i29) with an owner's settings -> new612.bin -> back to old612.bin, each time with the
              sysupgrade of the image that runs. In the flash of the step before. No Wi-Fi firmware in these images: the
              refusal of the new one is checked, then a plain upgrade once the i29 has the files: it keeps them. On the way: images
              that /pro/ refuses, a damaged rescue system, and what the boot guard does with the flash when the power goes during
              the writing (GUARD_PY: a Python that has unicorn, see guard_says.py)
    faults612  by hand, 20 min, after round612: what it leaves of those power cuts, each one started as the guard says, and an image
              that does not start: rescue system, i29-flash, then the main system with the owner's settings
    restore612  the settings put back by the first start of a system installed again: with a power cut, a second installation, and a
              copy that cannot be unpacked; a start confirmed with /overlay full, then without SSH. In the flash of new612 (12 min)

DIR holds: unlock.bin (by tools/tenda_unlock.py), v420/ (the v4.2.0 tree, with bin/i29prod of its release), i29-install,
full.img (make_image.py), malta-tenda.elf, malta-main.elf (BOARD=tenda,i29-guard), rescue-root.cpio. It receives the flash after each step: STEP.flash. By hand only: it
needs the owner's factory file. See i29_vm.py for what is real in this machine. The Wi-Fi, the switch and the 4.9.206 kernel are not.
"""
import argparse
import hashlib
import io
import os
import random
import re
import shutil
import signal
import struct
import subprocess
import sys
import tarfile
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import i29_vm as v  # noqa: E402

PASSWORD = os.environ.get("UNLOCK_PW", "Rehearsal-Pass-42")        # the one given to tools/tenda_unlock.py
NETWORK = b"""config interface 'loopback'
	option ifname 'lo'
	option proto 'static'
	option ipaddr '127.0.0.1'
	option netmask '255.0.0.0'

config interface 'lan'
	option type 'bridge'
	option ifname 'eth0'
	option proto 'static'
	option ipaddr '192.168.2.1'
	option netmask '255.255.255.0'
"""
# Tenda's start script restarts for ever without this file
WIRELESS = b"config wifi-device radio0\n\toption type mac80211\n\toption disabled 1\n"
FIRST = {"etc/config/network": NETWORK, "etc/config/wireless": WIRELESS}
failures = []


def check(ok, what, detail=""):
    print(("  ok:   " if ok else "  FAIL: ") + what, flush=True)
    if not ok:
        failures.append(what)
        if detail:
            print("        " + str(detail)[-1800:].replace("\n", "\n        "))
    return ok


def need(ok, what, detail=""):
    """A step without which the next ones mean nothing."""
    if not check(ok, what, detail):
        print("\nSTOPPED")
        sys.exit(1)


def tree(folder):
    return {"pro/" + d: os.path.join(folder, d) for d in ("tools", "packages", "luci-app-i29-pro")}


def unlocked(d, name):
    """The flash of an i29 that has just received the unlocked Tenda firmware."""
    with open(os.path.join(d, "unlock.bin"), "rb") as fh, open(os.path.join(REPO, "dumps", "2026-12-14", "mtd1.bin"), "rb") as ub:
        flash = v.tenda_flash(fh.read(), ub.read(), random.Random(1))
    path = os.path.join(d, name)
    with open(path, "wb") as fh:
        fh.write(flash)
    return path


def machine(d, disk):
    return v.I29(disk, os.path.join(d, "malta-tenda.elf"), os.path.join(d, "rescue-root.cpio"), key=os.path.join(d, "key"))


def stack(m, version):
    """The Pro stack answers."""
    time.sleep(20)
    rc, out = m.ssh("ubus -s /var/run/ubus/ubus.sock call i29prod getStats")
    check('"version": "%s"' % version in out, "i29prod %s answers" % version, out)
    rc, out = m.ssh("ubus -s /var/run/ubus/ubus.sock call i29pro getSystemOverview | head -c 300")
    check(rc == 0 and "{" in out, "the back end of /pro/ answers", out)
    rc, out = m.ssh("netstat -lnt")
    check(":443 " in out and ":22 " in out and ":23 " not in out, "SSH and HTTPS listen, telnet does not", out)
    import ssl
    import urllib.request
    c = ssl.create_default_context()
    c.check_hostname, c.verify_mode = False, ssl.CERT_NONE
    try:
        page = urllib.request.urlopen("https://127.0.0.1:%d/pro/" % v.HTTPS, context=c, timeout=60).read()
    except OSError as e:
        page = str(e).encode()
    check(b"<title>" in page and b"i29" in page, "/pro/ is served over HTTPS", page[:300])


def base(d):
    print("=== Tenda's firmware, unlocked, then the Pro stack v4.2.0")
    m = machine(d, unlocked(d, "base.flash"))
    extra = dict(tree(os.path.join(d, "v420")), **{"pro/bin/i29prod": (open(os.path.join(d, "v420", "bin", "i29prod"), "rb").read(), 0o755)})
    m.start(add=FIRST, extra=v.tar(extra))
    try:
        t = v.Telnet("root", PASSWORD)
        need(t.ok, "telnet login with the password given to build_final.py")
        t.run("mkdir -p /etc/dropbear; echo '%s' > /etc/dropbear/authorized_keys; chmod 700 /etc/dropbear; chmod 600 /etc/dropbear/authorized_keys" % m.pub.strip())
        t.run("cd /tmp && tar -xf /dev/sdb")
        # It stops telnet at the end, so it must not depend on this session
        t.run("( sh /tmp/pro/tools/deploy_pro_stack.sh --ap-mode --debloat --port80 --harden > /tmp/deploy.log 2>&1; echo \"exit $?\" >> /tmp/deploy.log ) </dev/null & true")
        up = m.wait_ssh(400)
        end = time.time() + 240
        out = ""
        while up and "exit " not in out[-12:] and time.time() < end:
            time.sleep(10)
            out = m.ssh("cat /tmp/deploy.log")[1]
        need(out.endswith("exit 0"), "deploy_pro_stack.sh of v4.2.0 finishes", out or m.text())
        print("        " + m.ssh("df -k /overlay | tail -n 1")[1])
        m.ssh("sync; reboot")
        check(m.gone(), "restart")
    finally:
        m.stop()
    m.start()
    try:
        need(m.wait_ssh(), "after the restart: SSH", m.text())
        stack(m, "2.5.0")
        m.ssh("echo 'kept' > /etc/i29-test-mark; sync; poweroff")
        m.gone()
    finally:
        m.stop()


def page612(d):
    """Tenda's own web server and its own programs take the file, write it and restart. Their system runs from a copy in RAM here, and
    from the flash that is being written on the i29, as in any update by that page."""
    import base64
    import http.client
    import json
    print("=== from Tenda's own firmware to Linux 6.12, by the page of Tenda's system")
    with open(os.path.join(d, "FACTORY.bin"), "rb") as fh, open(os.path.join(REPO, "dumps", "2026-12-14", "mtd1.bin"), "rb") as ub, open(os.path.join(d, "page.bin"), "rb") as pg:
        factory, uboot, page = fh.read(), ub.read(), pg.read()
    disk, image, head = os.path.join(d, "page612.flash"), page[64:], {"Content-Type": "application/json"}
    with open(disk, "wb") as fh:
        fh.write(v.tenda_flash(factory, uboot, random.Random(1)))
    need(len(page) <= len(factory), "the file is not larger than Tenda's own: its page needs the memory (%d bytes, %d)" % (len(page), len(factory)))

    def ask(path, body=None, kind=None, seconds=60):
        c = http.client.HTTPConnection("127.0.0.1", v.HTTP, timeout=seconds)
        c.request("GET" if body is None else "POST", path, body, dict(head, **({"Content-Type": kind} if kind else {})))
        a = c.getresponse()
        return a.status, a.getheader("Set-Cookie"), a.read()

    def call(what, args):
        return json.loads(ask("/goform/modules", json.dumps({what: args}).encode())[2])[what]

    def send(data):
        """The file, as the button "Upgrade" sends it. "0": accepted"""
        call("sysUpgradeSize", {"size": len(data)})
        body = b'--i29\r\nContent-Disposition: form-data; name="upload"; filename="i29.bin"\r\nContent-Type: application/octet-stream\r\n\r\n' + data + b"\r\n--i29--\r\n"
        return json.loads(ask("/cgi-bin/upgrade", body, "multipart/form-data; boundary=i29", 300)[2])["errCode"]

    def read():
        with open(disk, "rb") as fh:
            return fh.read()
    m = machine(d, disk)
    m.start(add=FIRST)
    try:
        end, up = time.time() + 400, False
        while not up and time.time() < end:
            time.sleep(5)
            try:
                up = ask("/password.html")[0] == 200
            except (OSError, http.client.HTTPException):
                pass
        need(up, "Tenda's page answers", m.text())
        check(call("apQuicksetSet", {"username": "admin", "password": "Rehearsal-58"}) == "ok", "a password is chosen, as at the first start")
        _, cookie, out = ask("/goform/modules", json.dumps({"sysLogin": {"username": "admin", "password": base64.b64encode(b"Rehearsal-58").decode(), "logoff": False, "timeZone": 12, "time": "2027;1;1;12;0;0"}}).encode())
        need(json.loads(out)["sysLogin"].get("Login") is True and cookie, "login", out)
        head["Cookie"] = cookie.split(";")[0]
        before, at = read(), len(page) // 2
        for what, data in (("one byte changed", page[:at] + bytes([page[at] ^ 1]) + page[at + 1:]), ("the end missing", page[:-0x10000]), ("without the header of Tenda", image)):
            out = send(data)
            check(out != "0", "%s: refused by Tenda's page (code %s)" % (what, out))
        check(read()[:0xD00000] == before[:0xD00000], "and nothing is written")
        moments = {os.path.join(d, "page-cut%d.flash" % n): x for n, x in enumerate((
            ("just after the boot guard", 0x100000), ("in the rescue system", 0x200000), ("at the end of the rescue system", 0x3f0000), ("in the main kernel", 0x500000),
            ("in the root file system", 0x100000 + len(image) - 0x200000), ("at the last block", 0x100000 + len(image) - 0x10000)))}
        cuts = Cuts(m, [(name, x[1]) for name, x in moments.items()])
        out = send(page)
        need(out == "0", "the right file: accepted", out)
        check(m.gone(400), "the i29 restarts by itself", m.text())
        cuts.join(10)
        check(cuts.made == list(moments), "the flash copied at %d moments of the writing" % len(moments), cuts.made)
    finally:
        m.stop()
    after = read()
    need(after[0x100000:0x100000 + len(image)] == image, "the flash holds the whole image from 0x100000, byte for byte")
    for name, flash in [("at the end", after)] + [(x[0], open(f, "rb").read()) for f, x in moments.items()]:
        check(flash[:0x100000] == before[:0x100000], "%s: U-Boot, its environment and the calibration are untouched" % name)
    files = list(moments)
    with open(os.path.join(d, "page-cut-first.flash"), "wb") as fh:        # the 0.1 s between the erasing of the first block and its writing: too short to be seen here
        fh.write(before[:0x100000] + b"\xff" * 0x10000 + before[0x110000:])
    says = [guard_says(f) for f in [fh.name] + files[:4]] + [guard_says(*files[4:5] * 4), guard_says(files[5])]
    print("        " + "; ".join(", ".join(x) for x in says))
    check(says[0] == ["nothing"], "power cut while the first block is written: no guard. U-Boot keeps its own network recovery (tests/test_tenda_restore.py)", says[0])
    check(says[1:3] == [["network"]] * 2, "power cut before the end of the rescue system: the guard waits for a computer on LAN1", says[1:3])
    check(all(len(x) == 1 and x[0].startswith("rescue ") for x in says[3:5]), "power cut after it, up to the end of the main kernel: the rescue system", says[3:5])
    check(says[5] == ["main normal"] * 3 + ["rescue fails"], "power cut in the root file system: three starts that fail, then the rescue system", says[5])
    check(says[6] == ["main normal"], "power cut at the last block: the system is complete", says[6])
    shutil.copy(disk, os.path.join(d, "pro612.flash"))                    # for main612
    said = guard_says(disk)
    check(said == ["main normal"], "the real U-Boot starts the guard, and the guard the main system", said)


def to612(d, name, start, run, m, there="full.img"):
    """i29-install check, then write, then the flash."""
    with open(os.path.join(d, "full.img"), "rb") as fh:
        image = fh.read()
    digest = hashlib.sha256(image).hexdigest()
    before = open(m.disk, "rb").read()
    rc, out = run("/tmp/i29-install check /tmp/%s %s" % (there, digest))
    check(rc == 0 and "Check passed. Nothing was written." in out, "i29-install check", out)
    rc, out = run("/tmp/i29-install write /tmp/%s %s ERASE" % (there, digest))
    print("        " + "\n        ".join(x for x in (out or "").splitlines() if re.match(r"\d/\d|Stopp|Inst|check|i29-|Noth", x)))
    check("Installed. The router restarts." in (out or "") or m.gone(200), "i29-install write", out)
    check(m.gone(200), "the router restarts by itself", m.text())
    after = open(m.disk, "rb").read()
    check(after[:0x100000] == before[:0x100000], "U-Boot, its environment and the calibration are untouched")
    check(after[0x100000:0x100000 + len(image)] == image, "the flash holds the whole image, byte for byte")


def tenda612(d):
    print("=== from Tenda's firmware, unlocked only, to Linux 6.12 (telnet)")
    m = machine(d, unlocked(d, "tenda612.flash"))
    # The two files as the guide says: the commands are read from it, and typed. This computer is 192.168.2.2 for the machine
    with open(os.path.join(REPO, "docs", "guides", "FIRST_FLASH_6.12.md"), encoding="utf-8") as fh:
        lines = re.search(r"<!-- vm:copy -->\n```sh\n(.*?)```", fh.read(), re.S)[1].strip().split("\n")
    with tempfile.TemporaryDirectory() as t:
        shutil.copy(os.path.join(d, "full.img"), os.path.join(t, "i29-full.img"))
        shutil.copy(os.path.join(d, "i29-install"), t)
        web = subprocess.Popen([sys.executable, "-m", "http.server", "8000", "--bind", "127.0.0.1", "--directory", t], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        m.start(add=FIRST)
        try:
            t = v.Telnet("root", PASSWORD)
            need(t.ok, "telnet login")
            out = ""
            for line in lines:
                rc, out = t.run(line, 200)
                check(rc == 0 or (line.startswith("ip addr add") and "exists" in out), "typed from the guide: " + line, out)
            free = re.search(r"Mem:((?:\s+\d+)+)", out)
            print("        " + (free[0] if free else out))
            to612(d, "tenda612", None, lambda c: t.run(c, 400), m, "i29-full.img")
        finally:
            m.stop()
            web.kill()


def pro612(d):
    print("=== from the modified firmware v4.2.0 to Linux 6.12 (SSH)")
    disk = os.path.join(d, "pro612.flash")
    shutil.copy(os.path.join(d, "base.flash"), disk)
    m = machine(d, disk)
    m.start()
    try:
        need(m.wait_ssh(), "SSH", m.text())
        for f in ("full.img", "i29-install"):
            m.ssh("cat > /tmp/%s; chmod 755 /tmp/%s" % (f, f), open(os.path.join(d, f), "rb").read())
        print("        " + m.ssh("free | sed -n 2p")[1])
        to612(d, "pro612", None, lambda c: m.ssh(c, seconds=500), m)
    finally:
        m.stop()


def new612(d):
    print("=== the complete image in a blank flash")
    with open(os.path.join(d, "full.img"), "rb") as fh, open(os.path.join(REPO, "dumps", "2026-12-14", "mtd1.bin"), "rb") as ub:
        image, uboot = fh.read(), ub.read()
    flash = bytearray(uboot.ljust(0x100000, b"\xff") + image).ljust(16 << 20, b"\xff")
    with open(os.path.join(d, "pro612.flash"), "wb") as fh:
        fh.write(flash)
    layout612(flash)
    check(True, "%d KiB" % (len(image) // 1024))


def layout612(flash):
    """The partitions of layout.h, and those that mtdsplit makes out of "firmware"."""
    main = 0x410000
    kernel = (64 + struct.unpack(">I", flash[main + 12:main + 16])[0] + 0xffff) & ~0xffff
    root = main + kernel
    if flash[root:root + 4] != b"hsqs":
        raise SystemExit("no root file system in this flash")
    size = (struct.unpack("<Q", flash[root + 40:root + 48])[0] + 0xffff) & ~0xffff
    data, end = root + size, 0xfe0000
    k = 1024
    return "768k(u),256k(calibration),64k(g),3008k(r),64k(bootstate),%dk(kernel),%dk(rootfs),%dk(rootfs_data),128k(cfgbackup)" % (kernel // k, size // k, (end - data) // k)


def get(path, host_ok=200):
    import ssl
    import urllib.error
    import urllib.request
    c = ssl.create_default_context()
    c.check_hostname, c.verify_mode = False, ssl.CERT_NONE
    for url in ("https://127.0.0.1:%d" % v.HTTPS, "http://127.0.0.1:%d" % v.HTTP):
        try:
            with urllib.request.urlopen(url + path, context=c, timeout=60) as f:
                return url.split(":")[0], f.status, f.read()
        except urllib.error.HTTPError as e:
            return url.split(":")[0], e.code, e.read()
        except OSError:
            continue
    return None, 0, b""


def session(password):
    """What /pro/ answers to "session login" over HTTPS."""
    import json
    import ssl
    import urllib.request
    c = ssl.create_default_context()
    c.check_hostname, c.verify_mode = False, ssl.CERT_NONE
    body = {"jsonrpc": "2.0", "id": 1, "method": "call", "params": ["0" * 32, "session", "login", {"username": "root", "password": password}]}
    q = urllib.request.Request("https://127.0.0.1:%d/ubus" % v.HTTPS, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(q, context=c, timeout=60) as f:
        return json.loads(f.read())


def login(password):
    """"session login": 0, the ubus status (6: refused), or the error of the web server (-32004: too many)."""
    r = session(password)
    return r["error"]["code"] if "error" in r else r["result"][0]


def saved(password):
    """The system that runs, as the button of /pro/ asks for it (T260): the SHA-256 that is announced, and the file."""
    import ssl
    import urllib.error
    import urllib.request
    c = ssl.create_default_context()
    c.check_hostname, c.verify_mode = False, ssl.CERT_NONE
    q = urllib.request.Request("https://127.0.0.1:%d/cgi-bin/fw-download" % v.HTTPS, b"", {"Authorization": "Bearer " + session(password)["result"][1]["ubus_rpc_session"]})
    try:
        with urllib.request.urlopen(q, context=c, timeout=300) as f:
            return f.headers["X-Image-Sha256"], f.read()
    except urllib.error.HTTPError as e:
        return "none: %s" % e, e.read()


def by_page(password, image):
    """An image sent, checked and installed as the page does it (T267). "" or what was refused."""
    import json
    import ssl
    import urllib.request
    c = ssl.create_default_context()
    c.check_hostname, c.verify_mode = False, ssl.CERT_NONE
    sid = session(password)["result"][1]["ubus_rpc_session"]

    def ask(path, body, kind):
        q = urllib.request.Request("https://127.0.0.1:%d%s" % (v.HTTPS, path), body, {"Authorization": "Bearer " + sid, "Content-Type": kind})
        with urllib.request.urlopen(q, context=c, timeout=300) as f:
            return json.loads(f.read())

    def call(method, args):
        r = ask("/ubus", json.dumps({"jsonrpc": "2.0", "id": 1, "method": "call", "params": [sid, "i29pro", method, args]}).encode(), "application/json")
        return r["result"][1] if "result" in r and len(r["result"]) > 1 else r

    r = ask("/cgi-bin/fw-upload", image, "application/octet-stream")
    if r.get("ok"):
        r = call("checkFirmwareImage", {"path": "/tmp/i29_fw_upload.bin"})
    if r.get("ok") and r.get("sha256") == hashlib.sha256(image).hexdigest():
        r = call("applyFirmwareUpgrade", {"path": "/tmp/i29_fw_upload.bin", "keep_config": True, "confirm": "FLASH_FIRMWARE", "sha256": r["sha256"]})
        if r.get("ok") and r.get("scheduled"):
            return ""
    return repr(r)


def redirected():
    """What the web server answers to a request over HTTP: (status, address it sends to)."""
    import http.client
    c = http.client.HTTPConnection("127.0.0.1", v.HTTP, timeout=60)
    c.request("GET", "/pro/")
    r = c.getresponse()
    c.close()
    return r.status, r.getheader("Location") or ""


def main612(d):
    print("=== the Linux 6.12 system that was installed")
    disk = os.path.join(d, "main612.flash")
    shutil.copy(os.path.join(d, "pro612.flash"), disk)
    with open(disk, "rb") as fh:
        parts = layout612(fh.read())
    m = v.I29(disk, os.path.join(d, "malta-main.elf"), os.path.join(d, "rescue-root.cpio"), parts=parts, nic="lan1", key=os.path.join(d, "key"), more=" i29.boot=main", net="192.168.1")

    def start(what):
        m.start(cpu=os.environ.get("CPU612", "74Kf"))
        need(m.wait_ssh(400), what + ": it starts by its own scripts, and SSH answers on the address given by DHCP", m.text())
    start("first start")
    try:
        rc, out = m.ssh("cat /tmp/sysinfo/board_name; . /etc/openwrt_release; echo $DISTRIB_RELEASE; grep ' /overlay ' /proc/mounts; df -k /overlay | tail -n 1; uci get network.lan.proto; uci show network | grep -c lan1")
        print("        " + out.replace("\n", "\n        "))
        check("tenda,i29-guard" in out and "jffs2" in out and "\ndhcp" in out, "right board, /overlay on the flash, access point with an address by DHCP", out)
        rc, out = m.ssh("ls /lib/firmware /lib/firmware/lantiq")
        check("phy11g_ip_BE.bin" in out and not re.search("gen6|PSD", out), "no Wi-Fi firmware in the image: the AX50's is out, the i29's comes from its owner", out)
        rc, out = m.ssh("ip addr show dev br-lan")
        check("169.254.29.29/16" in out and "fe80::29/64" in out and "192.168.2.1/" not in out,
              "the addresses the Mac always finds (N5, hotplug) beside the DHCP one, and not 192.168.2.1 on a home network", out)
        rc, out = m.ssh("find /etc/init.d /etc/rc.button /sbin /usr/sbin /usr/libexec /www/cgi-bin -type f ! -name '*.lua' ! -perm -0100")
        check(rc == 0 and not out, "every start script and program of the image may be run", out)     # lost once by a commit made on Windows
        time.sleep(30)
        rc, out = m.ssh("ps w | grep -E 'uhttpd|rpcd|i29prod|usteerd|dropbear|netifd|dnsmasq' | grep -v grep; ls /etc/uci-defaults; logread | grep -iE 'fail|error|denied' | tail -n 15")
        print("        " + out.replace("\n", "\n        "))
        check(all(x in out for x in ("uhttpd", "rpcd", "i29prod")), "web server, rpcd and i29prod run", out)
        how, code, page = get("/pro/")
        check(code == 200 and b"<title>" in page, "/pro/ is served (%s, %s)" % (how, code), page[:300])
        r = redirected()
        check(how == "https" and r[0] == 307 and r[1].startswith("https://"), "a request over HTTP is sent to HTTPS", (how, r))
        # Without a password every SSH login passes; from here on the next start needs the key (Ed25519)
        rc, out = m.ssh("mkdir -p /etc/dropbear; echo '%s' > /etc/dropbear/authorized_keys; chmod 600 /etc/dropbear/authorized_keys; printf 'Rehearsal-1\\nRehearsal-1\\n' | passwd root" % m.pub.strip())
        check(rc == 0, "a password for root, and a key for SSH", out)
        r = [login("wrong") for _ in range(5)] + [login("Rehearsal-1")]
        check(r == [6] * 5 + [-32004], "five wrong passwords, then even the right one has to wait", r)
        rc, out = m.ssh("for x in getHealth getSystemOverview getStatus getFastStatus getNetworkOverview getFirewallOverview getHardwareOverview getRadioAdvanced getConfigDiff getLogs; do "
                        "ubus call i29pro $x >/tmp/o 2>&1; echo \"$x $? $(wc -c < /tmp/o)\"; done; ubus call i29prod getStats | grep version")
        print("        " + out.replace("\n", "\n        "))
        check(all(re.search(r"^%s 0 \d{2,}" % x, out, re.M) for x in ("getHealth", "getSystemOverview", "getStatus", "getFastStatus", "getNetworkOverview")), "the back end of /pro/ answers", out)
        rc, out = m.ssh("nft list ruleset | head -n 60 | grep -cE 'chain|rule'; cat /sys/class/mtd/mtd*/name | tr '\\n' ' '")
        rc, out = m.ssh("i29-state status; sleep 125; i29-state status")
        check("main system, 0 attempt" in out.splitlines()[-1] if out else False, "two minutes later, i29-confirm tells the guard that this system works", out)
        r = login("Rehearsal-1")
        check(r == 0, "and the right password opens /pro/ again", r)
        # Two simulated radios: the image's own Wi-Fi scripts and hostapd, not the i29's driver. Both at 2.4 GHz: this kernel has cfg80211
        # inside and looks for the radio rules before the root file system is there, so it allows no access point at 5 GHz.
        rc, out = m.ssh("cat /etc/config/wireless; i=0; for s in $(uci show wireless | sed -n 's/^wireless.\\([^.]*\\)=wifi-iface/\\1/p'); do uci set wireless.$s.ssid=i29-test$i; uci set wireless.$s.encryption=sae-mixed; "
                        "uci set wireless.$s.key=rehearsal42; uci set wireless.$s.disabled=0; i=$((i + 1)); done; uci set wireless.radio0.band=2g; uci set wireless.radio0.channel=6; uci set wireless.radio0.htmode=HE20; "
                        "uci set wireless.radio1.band=2g; uci set wireless.radio1.channel=1; uci set wireless.radio1.htmode=HE20; for r in 0 1; do uci set wireless.radio$r.disabled=0; uci set wireless.radio$r.country=FR; done; "
                        "uci commit wireless; wifi reload; sleep 60; iw dev | grep -E 'Interface|ssid|type|channel'; bridge link 2>/dev/null; logread | grep -iE 'hostapd|netifd: radio' | tail -n 14")
        print("        " + out.replace("\n", "\n        "))
        check(out.count("type AP") == 2 and "ssid i29-test0" in out and "ssid i29-test1" in out, "Wi-Fi: the image's scripts start an access point on each of two simulated radios", out)
        rc, out = m.ssh("i29-report")
        check("===== end of the report" in out and "sha256" not in out and "rehearsal42" not in out and "i29-test0" not in out and not re.search(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", out),
              "i29-report: complete, no key, no Wi-Fi name, no MAC address (%d lines)" % out.count("\n"), out)
        with open(os.path.join(d, "report.txt"), "w", encoding="utf-8") as fh:
            fh.write(out)
        rc, out = m.ssh("uci set system.@system[0].hostname='i29-rehearsal'; uci commit system; echo secret-mark > /etc/config/i29mark; i29-cfgbackup save; i29-cfgbackup status")
        check("copy 1" in out or "copy 2" in out, "settings changed, and their copy written outside /overlay: %s" % out.splitlines()[-1], out)
        # i29-https has looked at the certificate minutes ago, with the image's own TLS client
        rc, out = m.ssh("ls /etc/uhttpd.*; uclient-fetch -q -T 10 --no-check-certificate -O /dev/null https://127.0.0.1/; echo fetch $?")
        check(".bad" not in out and "/etc/uhttpd.crt" in out and re.search("fetch [08]$", out), "a certificate that works is left alone at the start", out)
        rc, out = m.ssh("sysupgrade -T /nothing 2>&1 | head -n 3; echo damaged > /etc/uhttpd.key; sync; reboot")
        check(m.gone(90), "restart")
    finally:
        m.stop()
    start("second start")
    try:
        rc, out = m.ssh("uci get system.@system[0].hostname; cat /etc/config/i29mark; i29-cfgbackup status; i29-state status")
        check("i29-rehearsal" in out and "secret-mark" in out and "copy " in out, "the settings are still there", out)
        # With a damaged key uhttpd does not start at all. i29-https gives it two minutes, then sets the key aside
        rc, out = m.ssh("i=0; while [ ! -e /etc/uhttpd.key.bad ] && [ $i -lt 40 ]; do sleep 5; i=$((i + 1)); done; sleep 15; ls /etc/uhttpd.*; logread -e i29-https")
        how, code, page = get("/pro/")
        check("/etc/uhttpd.key.bad" in out and (how, code) == ("https", 200), "a damaged HTTPS key is set aside, and /pro/ is served again (%s, %s)" % (how, code), out)
        # Two files that JFFS2 writes as they are, so that they can be looked for in the flash
        mine = [b"secret-mark", m.pub.split()[1].encode()]
        m.ssh("sync")
        with open(disk, "rb") as fh:
            flash = fh.read()
        need(all(x in flash for x in mine), "before the factory reset, the settings can be read in the flash")
        m.ssh("(ACTION=released BUTTON=reset SEEN=6 /etc/rc.button/reset) >/dev/null 2>&1 </dev/null")
        check(m.gone(120), "the reset button held for 6 s: restart")
    finally:
        m.stop()
    start("after the factory reset")
    try:
        rc, out = m.ssh("uci get system.@system[0].hostname; ls /etc/config /etc/dropbear; i29-cfgbackup status; i29-state status; grep ^root: /etc/shadow; grep ' /overlay ' /proc/mounts")
        check(all(x not in out for x in ("i29-rehearsal", "i29mark", "authorized_keys")) and all(x in out for x in ("root:::", "no copy of the settings", "main system, ", "jffs2")),
              "a first start: default name, no password, no key, no copy, /overlay on the flash", out)
        how, code, page = get("/pro/")
        check((how, code) == ("https", 200), "/pro/ is served (%s, %s)" % (how, code))
        m.ssh("sync; poweroff")
        m.gone(60)
    finally:
        m.stop()
    with open(disk, "rb") as fh:
        flash = fh.read()
    check(not any(x in flash for x in mine) and flash[0xfe0000:] == b"\xff" * 0x20000, "nothing of the old settings is left in the flash, nor in their copy")


def parts612(flash):
    """For a machine that updates itself: the rescue system, and "firmware" over the parts of the main one"""
    return layout612(flash).replace("768k(u),256k(calibration),64k(g),3008k(r)", "1088k(u),3008k(rescue)") + ",12096k@4160k(firmware)"


def guard_says(*files):
    """What the boot guard of each of these flashes does at the next power-on, under the real U-Boot. It may be asked three times."""
    r = subprocess.run([os.environ.get("GUARD_PY", sys.executable), os.path.join(HERE, "guard_says.py"), *files], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=900, check=False)
    return r.stdout.splitlines()


def sealed(image, body=None, change=lambda x: x):
    """The image with another content or other data at its end, and the checksum that goes with them"""
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import i29_wifi_fw as w
    old, block = w.split_metadata(image)
    return w.add_metadata((body or old)[:len(old)], change(block))


def wrong612(image):
    """what -> an image that must not go in"""
    at = len(image) // 2
    return {"one byte changed": image[:at] + bytes([image[at] ^ 1]) + image[at + 1:],
            "the end missing": image[:5 << 20],
            "made for another router": sealed(image, change=lambda x: x.replace(b"tenda,i29-guard", b"tenda,i29-other"))}


class Cuts(threading.Thread):
    """Copies of the flash during an update, each as a power cut at that moment would leave it: the machine is stopped for the copy.
    moments: (file, place in the flash); a copy is made as soon as the 64 KiB there change."""

    def __init__(self, m, moments):
        super().__init__(daemon=True)
        self.m, self.left, self.made, self.end = m, list(moments), [], time.time() + 600
        with open(m.disk, "rb") as fh:
            self.before = fh.read()
        self.start()

    def run(self):
        while self.left and time.time() < self.end and self.m.p.poll() is None:
            name, at = self.left[0]
            with open(self.m.disk, "rb") as fh:
                fh.seek(at)
                if fh.read(0x10000) == self.before[at:at + 0x10000]:
                    time.sleep(0.005)
                    continue
            os.kill(self.m.p.pid, signal.SIGSTOP)
            shutil.copy(self.m.disk, name)
            os.kill(self.m.p.pid, signal.SIGCONT)
            self.made.append(self.left.pop(0)[0])


def moments612(d, flash, image):
    """file -> (what, place): an update to this image, from its first block to the settings written after it"""
    new = bytearray(flash)
    new[0x410000:0x410000 + len(image)] = image
    kernel, root, _ = (1024 * int(x) for x in re.search(r"(\d+)k\(kernel\),(\d+)k\(rootfs\),(\d+)k\(rootfs_data\)", layout612(new)).groups())
    at = 0x410000
    return {os.path.join(d, "cut%d.flash" % n): x for n, x in enumerate((
        ("at the first block", at), ("in the kernel", at + kernel // 2 & ~0xffff), ("in the root file system", at + kernel + root // 2 & ~0xffff),
        ("before the settings", at + kernel + root), ("in the settings", at + kernel + root + 0xc0000)))}


def round612(d):
    """The way of a trial on the i29, and the way back: what the owner has set must be there after each one."""
    print("=== from the image on the i29 to the new one, and back")
    disk, password, wifi = os.path.join(d, "round612.flash"), "Rehearsal-2", io.BytesIO()
    with open(os.path.join(REPO, "research", "kernel-6.12", "wave600-gen6b", "firmware-i29.sha256"), encoding="utf-8") as fh:
        names = ["lib/firmware/" + line.split()[1] for line in fh if re.match(r"[0-9a-f]{64}  ", line)]
    need(len(names) == 9, "nine names of Wi-Fi files")
    with tarfile.open(fileobj=wifi, mode="w") as tar:               # the real names, random contents: 1.5 MB
        for n in names:
            info = tarfile.TarInfo(n)
            info.size = 166000
            tar.addfile(info, io.BytesIO(os.urandom(info.size)))
    wifi, refusal = wifi.getvalue(), "no Wi-Fi firmware in this image"
    images = {}
    for name in ("old612", "new612"):
        with open(os.path.join(d, name + ".bin"), "rb") as fh:
            images[name] = fh.read()
    with open(os.path.join(d, "pro612.flash"), "rb") as fh:
        flash = bytearray(fh.read())
    flash[0x410000:] = images["old612"].ljust(len(flash) - 0x410000, b"\xff")
    with open(disk, "wb") as fh:
        fh.write(flash)
    # sysupgrade writes "firmware": the partitions inside it change with the image, so the kernel command line has only their sum
    parts = parts612(flash)
    m = v.I29(disk, os.path.join(d, "malta-main.elf"), os.path.join(d, "rescue-root.cpio"), parts=parts, nic="lan1", key=os.path.join(d, "key"), more=" i29.boot=main", net="192.168.1")

    def start(what):
        with open(disk, "rb") as fh:
            m.parts = parts612(fh.read())
        m.start(cpu=os.environ.get("CPU612", "74Kf"))
        need(m.wait_ssh(400), what + ": it starts, and SSH answers with the owner's key", m.text() + "\n" + m.last_ssh)

    def kept(what, files):
        rc, out = m.ssh("uci get system.@system[0].hostname; uci get wireless.radio0.txpower; cat /etc/i29-choice; md5sum -c /etc/i29-round.md5; i29-cfgbackup status; ls /overlay/upper/lib/firmware 2>&1; df -k /overlay | tail -n 1")
        print("        " + out.replace("\n", "\n        "))
        check(out.startswith("i29-round\n17\nkeep-me\n") and "uhttpd.crt: OK" in out and "uhttpd.key: OK" in out, what + ": name, Wi-Fi power, own file and certificate kept", out)
        check(len(re.findall(r"^/lib/firmware/\S+: OK", out, re.M)) == (9 if files else 0), what + ": the owner's Wi-Fi files are %s" % ("kept" if files else "gone, as the procedure says: a plain sysupgrade does not keep them"), out)
        end = time.time() + 120
        while time.time() < end and get("/pro/")[1] != 200:
            time.sleep(5)
        check(get("/pro/")[1] == 200 and login(password) == 0, what + ": /pro/ opens with the owner's password")
        rc, out = m.ssh("i=0; while ! i29-state status | grep -q ' 0 attempt' && [ $i -lt 40 ]; do sleep 5; i=$((i + 1)); done; i29-state status")
        check("main system, 0 attempt" in out, what + ": this start is confirmed to the guard", out)

    def upgrade(name, what, options):
        if options:
            m.ssh("cat > /tmp/i.bin", data=images[name], seconds=300)
            rc, out = m.ssh("sysupgrade -T %s /tmp/i.bin; echo rc=$?" % options, seconds=300)
            need("rc=0" in out, what + ": the running system accepts the image with %s" % options, out)
            m.ssh("(sleep 1; sysupgrade %s /tmp/i.bin) >/dev/null 2>&1 </dev/null &" % options)
        else:
            out = by_page(password, images[name])
            need(out == "", what + ", from /pro/: the image is sent, checked and accepted", out)
        need(m.gone(400), what + ": written, then a restart", m.text())
        m.stop()
        with open(disk, "rb") as fh:
            fh.seek(0x410000)
            need(fh.read(3 << 20) == images[name][:3 << 20], what + ": the image is in the flash", "\n".join(m.text().splitlines()[-12:]))

    try:
        start("the image on the i29")
        rc, out = m.ssh("mkdir -p /etc/dropbear; echo '%s' > /etc/dropbear/authorized_keys; chmod 600 /etc/dropbear/authorized_keys; printf '%s\\n%s\\n' | passwd root; "
                        "uci set system.@system[0].hostname=i29-round; uci set wireless.radio0.txpower=17; uci commit; echo keep-me > /etc/i29-choice; "
                        "i=0; while [ ! -s /etc/uhttpd.crt ] && [ $i -lt 60 ]; do sleep 2; i=$((i + 1)); done; sleep 5" % (m.pub.strip(), password, password))
        rc, out = m.ssh("tar -xf - -C /; md5sum $(ls /lib/firmware/*gen6b*.bin /lib/firmware/PSD.bin) /etc/uhttpd.crt /etc/uhttpd.key > /etc/i29-round.md5; "
                        "printf '/etc/i29-choice\\n/etc/i29-round.md5\\n' >> /etc/sysupgrade.conf; i29-cfgbackup save >/dev/null; sync; cat /etc/i29-round.md5", data=wifi)
        check(out.count("/lib/firmware/") == 9 and "uhttpd.key" in out, "an owner's settings: password, key, name, Wi-Fi power, own file, 1.5 MB of Wi-Fi files", out)
        rc, out = m.ssh("grep -c i29_keep_wifi /lib/upgrade/platform.sh")
        new_kept = not out.startswith("0")                           # by the image that runs: from T140 on
        upgrade("new612", "to the new image", "-v")
        with open(disk, "r+b") as fh:                                 # one byte of the rescue system, for the check below
            fh.seek(0x150000)
            good = fh.read(1)
            fh.seek(0x150000)
            fh.write(bytes([good[0] ^ 1]))
        start("the new image")
        kept("the new image", new_kept)
        sha, data = saved(password)
        check(data == images["new612"] and sha == hashlib.sha256(data).hexdigest(), "the new image, downloaded from /pro/: the file that was installed, byte for byte", "SHA-256 %s, %d bytes: %r" % (sha, len(data), data[-400:]))
        # A rescue system that is damaged (cron looks at it once a day: asked here), then repaired
        look = "i29-health-guard.sh; cat /tmp/i29_rescue.state; ubus call i29pro getHealth"
        rc, out = m.ssh("rm -f /tmp/i29_rescue.*; i29-health-guard.sh; " + look)
        check("\nbad " in "\n" + out and "Rescue system damaged, no update before a repair" in out, "one byte of the rescue system damaged: /pro/ says it before an update", out)
        rc, out = m.ssh("n=$(sed -n 's/^mtd\\([0-9]*\\):.*\"rescue\"$/\\1/p' /proc/mtd); dd of=/dev/mtdblock$n bs=1 seek=262144 conv=notrunc 2>&1; sync; rm -f /tmp/i29_rescue.state; " + look, data=good)
        check("\ngood " in "\n" + out and "Rescue system damaged" not in out, "and no longer once it is whole again", out)
        # What the page must refuse, sent as it does. The flash is the same afterwards
        with open(disk, "rb") as fh:
            whole = fh.read()[0x410000:0x410000 + len(images["new612"]) & ~0xffff]
        for what, image in wrong612(images["old612"]).items():
            out = by_page(password, image)
            check("sysupgrade refuses this image" in out, "%s: refused by /pro/" % what, out or "accepted")
        with open(disk, "rb") as fh:
            same = fh.read()[0x410000:0x410000 + len(whole)] == whole
        rc, out = m.ssh("ls /tmp/i29_fw_upgrading; uptime")
        check(same and "No such file" in out and "load average" in out, "after them nothing is written, and the next image may come", out)
        m.ssh("rm -f /lib/firmware/PSD.bin")
        rc, out = m.ssh("cat > /tmp/i.bin; sysupgrade -T /tmp/i.bin; echo rc=$?", data=images["old612"], seconds=300)
        need("rc=1" in out and refusal in out, "the way back without all the Wi-Fi files: refused, the i29 would have no Wi-Fi", out)
        m.ssh("tar -xf - -C /; sync", data=wifi)
        m.ssh("rm -f /tmp/i.bin; sync")
        with open(disk, "r+b") as fh:
            flash = fh.read()
            moments = moments612(d, flash, images["old612"])
            # The machine has read this file at its start. Marked where the image goes, what is not written yet can be told from it: two
            # images can have the same kernel
            fh.seek(0x410040)
            fh.write(b"\x29" * (list(moments.values())[3][1] - 0x410040))
        with open(os.path.join(d, "before612.flash"), "wb") as fh:    # for faults612
            fh.write(flash)
        cuts = Cuts(m, [(name, x[1]) for name, x in moments.items()])
        upgrade("old612", "the way back", "")                    # from the page of the new image: until T267 it erased the image before the writing
        cuts.join(10)
        check(cuts.made == list(moments), "the flash copied at %d moments of the writing, as a power cut would leave it" % len(moments), cuts.made)
        says = guard_says(*cuts.made[:2] + cuts.made[2:3] * 4 + cuts.made[3:])
        print("        " + ", ".join(says))
        check(says[:2] == ["rescue damaged"] * 2, "power cut in the kernel: the guard starts the rescue system at once", says)
        check(says[2:6] == ["main normal"] * 3 + ["rescue fails"], "power cut in the root file system: three starts that fail, then the rescue system", says)
        check(says[6:] == ["main normal"] * 2, "power cut while the settings are written: the image starts", says)
        start("the image of before")
        kept("the image of before", True)
    finally:
        m.stop()


def faults612(d):
    """After round612: each power cut goes on as the guard says, up to a system that works with the owner's settings."""
    password = "Rehearsal-2"
    with open(os.path.join(d, "old612.bin"), "rb") as fh:            # the one that was being written (T268 or later: it puts the settings back)
        image = fh.read()
    cuts = {n: os.path.join(d, "cut%d.flash" % n) for n in range(5)}
    need(all(os.path.exists(f) for f in cuts.values()), "the flashes that round612 leaves")

    def read(disk):
        with open(disk, "rb") as fh:
            return fh.read()

    def machine612(disk, rescue=""):
        parts, more, net = "", " i29.boot=main", "192.168.1"
        if rescue:
            parts, more, net = "1m(u),64k(guard)ro,3008k(rescue)ro,64k(bootstate),12096k(firmware),128k(cfgbackup)", " i29.boot=rescue i29.why=" + rescue, "192.168.2"
            try:                                                   # as mtdsplit does: none without a root file system after the kernel
                size = int(re.search(r"(\d+)k\(rootfs_data\)", layout612(read(disk)))[1])
                parts += ",%dk@%dk(rootfs_data)" % (size, 0xfe0000 // 1024 - size)
            except SystemExit:
                pass
        else:
            parts = parts612(read(disk))
        return v.I29(disk, os.path.join(d, "malta-main.elf"), os.path.join(d, "rescue-root.cpio"), parts=parts, nic="" if rescue else "lan1", key=os.path.join(d, "key"), more=more, net=net)

    def settings(m, what, back):
        rc, out = m.ssh("uci get system.@system[0].hostname; uci get wireless.radio0.txpower; cat /etc/i29-choice; i29-cfgbackup status; logread | grep -E 'i29-cfgbackup|sysupgrade' | tail -n 5")
        print("        " + out.replace("\n", "\n        "))
        end = time.time() + 120
        while time.time() < end and get("/pro/")[1] != 200:
            time.sleep(5)
        check(out.startswith("i29-round\n17\nkeep-me\n") and login(password) == 0, what + ": the owner's settings are %s, and the password opens /pro/" % back, out)

    def dies(disk, what):
        """A start that fails, three times as the guard counts them. Then the rescue system."""
        for n in range(3):
            said = guard_says(disk)
            need(said == ["main normal"], "%s, start %d: the guard tries the main system" % (what, n + 1), said)
            if n:
                continue                                           # the same bytes: seen once
            counted = read(disk)[0x400000:0x410000]
            m = machine612(disk)
            m.start(cpu=os.environ.get("CPU612", "74Kf"))
            try:
                up = m.wait_ssh(150)
                said = "\n        ".join(x[:150] for x in m.text().splitlines() if "Slirp" not in x)
                check(not up and read(disk)[0x400000:0x410000] == counted, what + ": it does not start, and nobody confirms it to the guard", said)
                print("        " + said[-600:])
            finally:
                m.stop()
        return guard_says(disk)

    def repaired(disk, said, what):
        """The rescue system, the owner's key, i29-flash, then the main system"""
        need(len(said) == 1 and said[0].startswith("rescue "), what + ": the guard starts the rescue system", said)
        m = machine612(disk, said[0].split()[1])
        m.start(cpu=os.environ.get("CPU612", "74Kf"), rescue=True)
        try:
            need(m.wait_ssh(200), what + ": the rescue system answers to the owner's SSH key", m.text())
            check(m.ssh("echo", seconds=30)[0] == 0 and "no password known" not in m.text(), what + ": and it asks for the owner's password", m.text())
            sha = hashlib.sha256(image).hexdigest()
            rc, out = m.ssh("cat > /tmp/main.img; i29-flash /tmp/main.img %s; echo rc=$?" % sha, data=image, seconds=600)
            print("        " + "\n        ".join(x for x in out.replace("\r", "\n").splitlines() if re.match(r"Writing \d|Note|Setting|No copy|Done|rc=|i29-flash", x)))
            need("rc=0" in out and "restored at its first start" in out, what + ": i29-flash writes the image again and asks for the settings", out)
            m.ssh("sync; reboot -f")
            m.gone(60)
        finally:
            m.stop()
        said = guard_says(disk)
        need(said == ["main normal"], what + ": then the guard starts the main system", said)
        m = machine612(disk)
        m.start(cpu=os.environ.get("CPU612", "74Kf"))
        try:
            need(m.wait_ssh(400), what + ": which answers", m.text())
            settings(m, what, "back")
            rc, out = m.ssh("i=0; while ! i29-state status | grep -q ' 0 attempt' && [ $i -lt 40 ]; do sleep 5; i=$((i + 1)); done; i29-state status")
            check("main system, 0 attempt" in out, what + ": and confirms its start to the guard", out)
        finally:
            m.stop()

    print("=== the power goes while the kernel is written")
    repaired(cuts[1], guard_says(cuts[1]), "cut in the kernel")
    print("=== the power goes while the root file system is written")
    with open(cuts[2], "r+b") as fh:                                 # round612 has already counted three starts
        fh.seek(0x400000)
        fh.write(b"\xff" * 0x10000)
    repaired(cuts[2], dies(cuts[2], "cut in the root file system"), "cut in the root file system")
    for n, what in ((3, "cut before the settings"), (4, "cut in the settings")):
        print("=== the power goes after the image: " + what)
        at = list(moments612(d, read(cuts[n]), image).values())[n][1] + 0x10000 * (n - 3)
        with open(cuts[n], "r+b") as fh:                             # the settings of before often survive in the blocks not written yet: not here
            fh.seek(at)
            fh.write(b"\xff" * (0xfe0000 - at))
        m = machine612(cuts[n])
        m.start(cpu=os.environ.get("CPU612", "74Kf"))
        try:
            need(m.wait_ssh(400), what + ": the image starts", m.text())
            settings(m, what, "back")
        finally:
            m.stop()
    print("=== an image that /pro/ accepts and that does not start")
    disk = os.path.join(d, "faults612.flash")
    shutil.copy(os.path.join(d, "before612.flash"), disk)
    at = list(moments612(d, read(disk), image).values())[2][1] - 0x410000       # a place in the root file system
    start = (64 + struct.unpack(">I", image[12:16])[0] + 0xffff) & ~0xffff
    bad = bytearray(image)
    bad[start + 0x1000:at] = bytes(at - start - 0x1000)
    bad = sealed(image, bytes(bad))
    m = machine612(disk)
    m.start(cpu=os.environ.get("CPU612", "74Kf"))
    try:
        need(m.wait_ssh(400), "the system before", m.text())
        out = by_page(password, bad)
        need(out == "", "the page accepts it: its checksum is right", out)
        need(m.gone(400), "written, then a restart", m.text())
    finally:
        m.stop()
    repaired(disk, dies(disk, "an image that does not start"), "an image that does not start")


def restore612(d):
    """What i29-cfgbackup and i29-confirm promise, on the real system: /overlay is JFFS2 in the flash, and the power is cut for real."""
    print("=== settings put back after an installation, and a start that works without SSH or with /overlay full")
    disk, password = os.path.join(d, "restore612.flash"), "Rehearsal-3"
    shutil.copy(os.path.join(d, "pro612.flash"), disk)
    flash = lambda: open(disk, "rb").read()                        # noqa: E731
    parts = layout612(flash()).replace("768k(u),256k(calibration),64k(g),3008k(r)", "1m(u),64k(guard),3008k(rescue)")
    data, cfg, state = 0xfe0000 - 1024 * int(re.search(r"(\d+)k\(rootfs_data\)", parts).group(1)), 0xfe0000, 0x400000
    m = v.I29(disk, os.path.join(d, "malta-main.elf"), os.path.join(d, "rescue-root.cpio"), parts=parts, nic="lan1", key=os.path.join(d, "key"), more=" i29.boot=main", net="192.168.1")

    def write(at, what):
        with open(disk, "r+b") as fh:
            fh.seek(at)
            fh.write(what)

    def start(what, blank):
        if blank:
            write(data, b"\xff" * (cfg - data))                    # as i29-flash leaves it: a new main system, nothing in /overlay
        write(state, b"A" * 16 + b"\xff" * 0xfff0)                 # as the guard does: this start is an attempt
        m.start(cpu=os.environ.get("CPU612", "74Kf"))
        need(m.wait_ssh(400), what + ": SSH answers", m.text())

    def wait(what, seconds):
        end = time.time() + seconds
        while not what() and time.time() < end:
            time.sleep(3)
        return what()

    def confirmed():
        return flash()[state + 16:state + 32] == b"O" * 16

    def slots():
        """number -> (slot, asked, done) as they are in the flash"""
        f = flash()
        s = [f[cfg + n * 0x10000:][:256] for n in (0, 1)]
        return {int(x.split()[1]): (n, x[128:129] == b"R", x[192:193] == b"D") for n, x in enumerate(s) if x.startswith(b"I29CFG1")}
    try:
        start("a new system", True)
        need(not confirmed(), "this start is not confirmed yet")
        rc, out = m.ssh("dd if=/dev/urandom of=/etc/i29-big bs=64k 2>&1 | head -n 1; df -k /overlay | tail -n 1; echo x > /etc/i29-more; cat /etc/i29-more", seconds=300)
        need("No space left" in out and ("100%" in out or "99%" in out), "/overlay is full", out)
        check(wait(confirmed, 200), "/overlay full: the start is confirmed all the same", m.ssh("logread -e i29-confirm; df -k /overlay")[1])
        rc, out = m.ssh("logread -e i29-confirm")
        check("overlay is full: delete files" in out, "and the log says what to do", out)
        rc, out = m.ssh("rm /etc/i29-big /etc/i29-more; mkdir -p /etc/dropbear; echo '%s' > /etc/dropbear/authorized_keys; chmod 600 /etc/dropbear/authorized_keys; printf '%s\\n%s\\n' | passwd root; "
                        "uci set system.@system[0].hostname=i29-restore; uci commit; i29-cfgbackup save; i29-cfgbackup request; i29-cfgbackup status; i29-state version" % (m.pub.strip(), password, password))
        print("        " + out.replace("\n", "\n        "))
        check("restore asked" in out and slots()[max(slots())][1:] == (True, False), "with files deleted, settings can be written again; their copy is made, and asked for", out)
        check("boot guard: version 2, layout 1\nrescue system: version 2, layout 1" in out, "i29-state version reads both numbers in the flash", out)
        m.ssh("sync")
        m.stop()

        start("installed again, power cut in the first minute", True)
        rc, out = m.ssh("uci get system.@system[0].hostname; i29-cfgbackup status")
        m.stop()
        check(out.startswith("i29-restore\n") and slots()[max(slots())][1:] == (True, False), "the settings are back, and the request stays until they are safe", (out, slots()))

        start("installed once more, SSH stopped", True)
        rc, out = m.ssh("uci get system.@system[0].hostname; cat /etc/.i29-restored; i29-cfgbackup status; grep -c . /etc/dropbear/authorized_keys")
        number = max(slots())
        check(out.startswith("i29-restore\n%d\n" % number) and "restore asked" not in out, "the settings are back a second time", out)
        # i29-confirm must be waiting already: started later, it would look after SSH has come back
        rc, out = m.ssh("i=0; until ps w | grep -q '[s]leep 120' || [ $i -ge 60 ]; do sleep 1; i=$((i + 1)); done; echo $i")
        need(out != "60" and not confirmed(), "i29-confirm waits, and SSH stops before the start is confirmed", out)
        # Switched off, not only stopped: i29-health-guard.sh starts a service that is only stopped again, every five minutes
        m.ssh("(sleep 1; /etc/init.d/dropbear disable; /etc/init.d/dropbear stop; killall dropbear; sleep 150; /etc/init.d/dropbear enable; /etc/init.d/dropbear start) >/dev/null 2>&1 </dev/null &")
        time.sleep(5)
        try:
            up = m.ssh("echo up", seconds=30)
        except subprocess.TimeoutExpired:
            up = None
        need(up != (0, "up"), "SSH does not answer any more", up)
        check(wait(confirmed, 240), "without SSH, /pro/ is enough: the start is confirmed", m.text())
        check(get("/pro/")[1] == 200 and login(password) == 0, "/pro/ opens with the owner's password")
        need(m.wait_ssh(200), "SSH comes back by itself", m.text())
        rc, out = m.ssh("logread | grep -E 'dropbear.*(Terminated by signal|Not backgrounding)|i29-confirm'; i29-state status")
        check(re.search(r"Terminated by signal\n[^\n]*i29-confirm: boot confirmed\n[^\n]*Not backgrounding", out) and "main system, 0 attempt" in out, "by the log too, it was confirmed between the end of SSH and its return", out)
        check(wait(lambda: slots()[number][2], 400), "at the first save, the request is marked as done", slots())
        m.stop()

        # An archive that this system cannot unpack: it wants a folder where /etc/TZ is a link to /tmp/TZ, a file or nothing.
        # Not a file of the image that one deletes afterwards: on this /overlay, a folder cannot take its place (I/O error)
        bad = io.BytesIO()
        with tarfile.open(fileobj=bad, mode="w:gz", format=tarfile.USTAR_FORMAT) as t:
            for name in ("etc/config/i29mark", "etc/TZ/x"):
                info = tarfile.TarInfo(name)
                info.size = 5
                t.addfile(info, io.BytesIO(b"mark\n"))
        bad, number = bad.getvalue(), max(slots()) + 1
        head = b"I29CFG1 %d %d %s 1766620800" % (number, len(bad), hashlib.sha256(bad).hexdigest().encode())
        write(cfg + 0x10000 * (1 - slots()[number - 1][0]), (head.ljust(127) + b"\n" + b"R" * 16).ljust(256, b"\xff") + bad.ljust(0xff00, b"\xff"))
        start("a copy that cannot be put back", True)
        rc, out = m.ssh("i=0; while [ ! -s /tmp/i29_restore.alert ] && [ $i -lt 30 ]; do sleep 2; i=$((i + 1)); done; sleep 10; i29-cfgbackup status; ubus call i29pro getHealth; ubus call i29prod getFast")
        check("could not be put back in 3 tries" in out and out.count("Settings not put back after the installation") >= 2, "three tries, then /pro/ and i29prod say it", out)
        rc, out = m.ssh("i29-cfgbackup save; i29-cfgbackup retry; ubus call i29pro setSettingsCopy '{\"action\":\"retry\"}'; ls /tmp/i29_restore.alert")
        check("could not be unpacked" in out and '"ok": false' in out and "/tmp/i29_restore.alert" in out and slots()[number][1:] == (True, False), "a retry that fails says why; a save does not write over the copy", out)
        rc, out = m.ssh("rm -f /tmp/TZ; mkdir /tmp/TZ; ubus call i29pro setSettingsCopy '{\"action\":\"retry\"}'; cat /etc/config/i29mark /tmp/TZ/x; ls /tmp/i29_restore.alert; ubus call i29pro getHealth")
        check("mark\nmark\n" in out and "Settings not put back" not in out and slots()[number][2], "the cause removed, a retry puts the settings back, and the message goes", out)
    finally:
        m.stop()


def ram612(d):
    """Same files as the RAM test image (OpenWrt makes both from one root file system), on blank settings kept in RAM by the system itself."""
    print("=== the system of the RAM test image")
    with open(os.path.join(d, "ram-squashfs.bin"), "rb") as fh:
        image = fh.read()
    flash = bytearray(random.Random(6).randbytes(0x100000) + b"\xff" * 0x310000 + image).ljust(16 << 20, b"\xff")
    flash[0xc0000:0xc0002] = b"\x1f\x8b"                               # how the calibration of an i29 starts
    disk = os.path.join(d, "ram612.flash")
    with open(disk, "wb") as fh:
        fh.write(flash)
    # the names that a factory flash has, and none of those of our installation
    parts = layout612(flash).replace("768k(u)", "512k(uboot),128k(ubootconfigA),128k(ubootconfigB)").replace("64k(g),3008k(r),64k(bootstate)", "3136k(r)").replace("(cfgbackup)", "(c)")
    m = v.I29(disk, os.path.join(d, "malta-ram.elf"), os.path.join(d, "rescue-root.cpio"), parts=parts, nic="lan1", key=os.path.join(d, "key"), net="192.168.1")
    m.start(cpu=os.environ.get("CPU612", "74Kf"))
    try:
        need(m.wait_ssh(400), "SSH at 192.168.1.1 on LAN1, for a PC on a direct cable", m.text())
        time.sleep(30)
        rc, out = m.ssh("cat /tmp/sysinfo/board_name; uci get network.lan.ipaddr; ls /sys/class/net | tr '\\n' ' '; for x in i29-report wifi iw; do command -v $x; done")
        check("tenda,i29\n" in out and "/sbin/wifi" in out and "i29-report" in out, "right board, Wi-Fi scripts and i29-report are there", out)
        check(get("/pro/")[1] == 200, "/pro/ is served")
        rc, out = m.ssh("command -v i29-health-guard.sh; grep -c 'i29-health-guard.sh' /etc/crontabs/root; i29-health-guard.sh --led; echo rc=$?; "
                        "i29-health-guard.sh; echo rc=$?; cat /tmp/i29_health.alert")
        check("/usr/sbin/i29-health-guard.sh" in out and "\n2\n" in out and out.count("rc=0") == 2 and re.search(r"rc=0\n[01]$", out),
              "the health guard is there, in cron (LEDs, checks), and both modes run without error (malta has no PAE: alert)", out)
        rc, out = m.ssh("ip addr show dev br-lan")
        check("169.254.29.29/16" in out and "192.168.2.1/24" in out and "fe80::29/64" in out,
              "the addresses the Mac always finds (N5, hotplug): 169.254.29.29, 192.168.2.1, fe80::29 on br-lan", out)
        rc, out = m.ssh("i29-report")
        check("===== end of the report" in out, "i29-report", out)
        # The backup that comes before a first installation (tools/i29_backup.py), as it is typed, without a key: nobody has one there
        with tempfile.TemporaryDirectory() as t:
            tool = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools", "i29_backup.py")
            r = subprocess.run([sys.executable, tool, os.path.join(t, "b"), "--host", "127.0.0.1", "--port", str(v.SSH), "--uboot", hashlib.sha256(flash[:0x80000]).hexdigest()], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=600, check=False)
            copy = os.path.join(t, "b", "i29-flash.bin")
            with open(disk, "rb") as fh:
                same = os.path.exists(copy) and open(copy, "rb").read() == fh.read()
            check(r.returncode == 0 and "READY: " in r.stdout and same, "tools/i29_backup.py saves the whole flash, the same bytes", r.stdout)
    finally:
        m.stop()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", nargs="+", choices=["base", "tenda612", "pro612", "page612", "new612", "main612", "ram612", "round612", "faults612", "restore612"])
    ap.add_argument("--dir", required=True)
    a = ap.parse_args()
    for step in a.step:
        globals()[step](a.dir)
    print("\n%s" % ("ALL OK" if not failures else "%d FAILURE(S)" % len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
