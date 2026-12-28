#!/usr/bin/env python3
"""tools/i29_wifi_fw.py on made-up images: dummy files with the real names, no vendor byte. Needs squashfs-tools and cpio."""
import hashlib
import json
import os
import random
import re
import struct
import subprocess
import sys
import tempfile
import zlib

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(REPO, "tools", "i29_wifi_fw.py")
sys.path[:0] = [os.path.join(REPO, "research", "kernel-6.12", "antibrick", "install"), os.path.join(REPO, "tools")]
import i29_wifi_fw as fw  # noqa: E402
import make_image  # noqa: E402  (what i29-install's image builder accepts)

failures = 0


def check(ok, what):
    global failures
    print(("ok   " if ok else "FAIL ") + what)
    failures += not ok


def tool(*args):
    p = subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, check=False)
    return p.returncode, p.stdout + p.stderr


def put(path, data, mode="wb"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode) as fh:
        fh.write(data)


def squash(tree, out, *extra):
    subprocess.run(["mksquashfs", tree, out, "-noappend", "-comp", "xz", "-b", "262144", "-no-progress", "-quiet", *extra], check=True)
    with open(out, "rb") as fh:
        return fh.read()


def listing(image, at):
    out = subprocess.run(["unsquashfs", "-o", str(at), "-lln", "-d", "", image], check=True, capture_output=True, text=True).stdout
    found = (re.match(r"(\S+) (\S+)\s+(.*?) \d{4}-\d\d-\d\d \d\d:\d\d (/.*)$", line) for line in out.splitlines())
    return {m[4]: [m[1], m[2], m[3]] for m in found if m}          # path: mode, owner, size or device numbers


with tempfile.TemporaryDirectory() as d:
    names = list(fw.wanted(fw.LIST))
    check(len(names) == 9, "nine files in the list")
    dummy = {n: random.randbytes(random.randint(5000, 90000)) for n in names}
    sums = os.path.join(d, "sums")
    put(sums, "".join("%s  %s\n" % (hashlib.sha256(c).hexdigest(), n) for n, c in dummy.items()), "w")

    stock = os.path.join(d, "stock")
    for n, c in dummy.items():
        put(os.path.join(stock, "lib/firmware", n), c)
    put(os.path.join(stock, "bin/sh"), b"stock")
    factory = os.path.join(d, "factory.bin")
    rootfs = squash(stock, os.path.join(d, "stock.sq"))
    put(factory, b"\x27\x05\x19\x56".ljust(0x200040, b"\0") + rootfs)

    # 1. initrd
    out = os.path.join(d, "wifi.cpio")
    rc, log = tool("initrd", factory, out, "--list", sums)
    check(rc == 0, "archive made from the factory file" + ("" if rc == 0 else ": " + log))
    with open(out, "rb") as fh:
        cpio = fh.read()
    put(os.path.join(d, "x", "here"), b"")
    subprocess.run(["cpio", "-idm", "--quiet"], input=cpio, cwd=os.path.join(d, "x"), check=True)
    got = {n: open(os.path.join(d, "x/lib/firmware", n), "rb").read() for n in os.listdir(os.path.join(d, "x/lib/firmware"))}
    check(got == dummy, "the archive holds the nine files, byte for byte, in lib/firmware")
    for name, src in (("root file system dump", os.path.join(d, "stock.sq")), ("folder", os.path.join(stock, "lib/firmware"))):
        rc, log = tool("check", src, "--list", sums)
        check(rc == 0, "also from a " + name)

    # 1b. plan B: MaxLinear's firmware and modules
    mxl = {n: random.randbytes(random.randint(3000, 9000)) for n in ("ap_ram_gen6b_cdb_wrx_600b_real_phy.bin", "tx_sender_gen6b.bin",
                                                                   "rx_handler_gen6b.bin", "host_interface_gen6b.bin")}
    mxl_sums = os.path.join(d, "mxl_sums")
    put(mxl_sums, "".join("%s  %s\n" % (hashlib.sha256(c).hexdigest(), n) for n, c in mxl.items()), "w")
    for n, c in mxl.items():
        put(os.path.join(d, "wave_fw_bin/fw/bin", n), c)
    mods = os.path.join(d, "mods")
    ko = {m: b"\x7fELF" + random.randbytes(100) + b"\0vermagic=6.12.112 SMP mod_unload MIPS32_R2 32BIT \0" for m in fw.MXL_MODULES}
    for m, c in ko.items():
        put(os.path.join(mods, m + ".ko"), c)
    put(os.path.join(mods, "SHA256SUMS"), "".join("%s  %s.ko\n" % (hashlib.sha256(c).hexdigest(), m) for m, c in ko.items()), "w")
    outb = os.path.join(d, "wifi-b.cpio")
    rc, log = tool("initrd", factory, outb, "--list", sums, "--mxl-list", mxl_sums, "--maxlinear", os.path.join(d, "wave_fw_bin"), "--modules", mods)
    check(rc == 0, "plan B archive made" + ("" if rc == 0 else ": " + log))
    xb = os.path.join(d, "xb")
    os.makedirs(xb)
    with open(outb, "rb") as fh:
        subprocess.run(["cpio", "-idm", "--quiet"], input=fh.read(), cwd=xb, check=True)
    fwb = {n: open(os.path.join(xb, "lib/firmware", n), "rb").read() for n in os.listdir(os.path.join(xb, "lib/firmware"))}
    kept = {n: c for n, c in dummy.items() if n == "PSD.bin" or n.startswith("ProgModel_gen6b_")}
    check(fwb == {**kept, **mxl}, "plan B: MaxLinear's four files, and only the i29's PSD.bin and ProgModel files")
    check(all(open(os.path.join(xb, "lib/modules/6.12.112", m + ".ko"), "rb").read() == c for m, c in ko.items()),
          "plan B: the modules in lib/modules of their kernel")
    check(open(os.path.join(xb, "etc/modules.d/60-wave600-wifi")).read().splitlines() == ["cmac", "compat", "cfg80211", "mac80211", "mtlkroot", "mtlk dual_pci=1,1,1,1 fastpath=0,0,0,0"],
          "plan B: the image loads MaxLinear's driver instead of wave600_wifi, with the second PCIe link on")
    put(os.path.join(d, "wave_fw_bin/fw/bin/tx_sender_gen6b.bin"), b"other version")
    rc, log = tool("initrd", factory, outb + "2", "--list", sums, "--mxl-list", mxl_sums, "--maxlinear", os.path.join(d, "wave_fw_bin"), "--modules", mods)
    check(rc != 0 and "tx_sender_gen6b.bin is not MaxLinear's file" in log, "plan B: another firmware version is refused")
    rc, log = tool("image", factory, out, out + "3", "--maxlinear", os.path.join(d, "wave_fw_bin"), "--modules", mods)
    check(rc != 0 and "only for 'initrd'" in log, "plan B: never in a flash image")

    # 2. the main image, one that still holds the AX50's files (made before 2026-12-23)
    tree = os.path.join(d, "owrt")
    for n in ("ap_ram_gen6_wrx_600_real_phy.bin", "host_interface_gen6.bin", "host_interface_gen6_dc_mode0.bin", "tx_sender_gen6.bin",
              "rx_handler_gen6.bin", "ProgModel_gen6_Common.bin", "PSD.bin"):
        put(os.path.join(tree, "lib/firmware", n), b"AX50" + random.randbytes(3000))
    put(os.path.join(tree, "lib/firmware/lantiq/phy11g_ip_BE.bin"), b"phy")
    put(os.path.join(tree, "etc/shadow"), b"root::0")
    put(os.path.join(tree, "usr/bin/tool"), random.randbytes(200000))
    os.chmod(os.path.join(tree, "etc/shadow"), 0o600)
    os.chmod(os.path.join(tree, "usr/bin/tool"), 0o755)
    os.symlink("tool", os.path.join(tree, "usr/bin/link"))
    comp = random.randbytes(1_900_000)
    head = struct.pack(">IIIIIIIBBBB32s", 0x27051956, 0, 0, len(comp), 0xa0020000, 0xa0020000, zlib.crc32(comp), 5, 5, 2, 3, b"Linux")
    kernel = head[:4] + struct.pack(">I", zlib.crc32(head)) + head[8:] + comp
    root = -(-len(kernel) // 0x10000) * 0x10000

    def whole():
        old = squash(tree, os.path.join(d, "owrt.sq"), "-p", "/dev d 755 0 0", "-p", "/dev/console c 600 0 0 5 1", "-p", "/home d 750 42 43")
        old = old[:struct.unpack("<Q", old[40:48])[0]]
        return kernel.ljust(root, b"\0") + old + b"\xff" * (-len(old) % 0x10000) + b"\xde\xad\xc0\xde"
    body = whole()

    def sysupgrade(board):
        meta = struct.pack(">II", 0, 0) + json.dumps({"metadata_version": "1.1", "supported_devices": [board]}).encode()
        return fw.add_metadata(body, meta)
    image, result = os.path.join(d, "main.bin"), os.path.join(d, "main-i29.bin")
    put(image, sysupgrade("tenda,i29-guard"))
    rc, log = tool("image", factory, image, result, "--list", sums)
    check(rc == 0, "main image made" + ("" if rc == 0 else ": " + log))
    with open(result, "rb") as fh:
        new = fh.read()
    check(new[:root] == body[:root], "kernel untouched")
    before, after = listing(image, root), listing(result, root)
    fwdir = "/lib/firmware/"
    check(not [n for n in after if re.search(r"_gen6(_\w+)?\.bin$", n)], "the AX50's files are gone")
    check({n for n in after if n.startswith(fwdir)} == {fwdir + n for n in names} | {fwdir + "lantiq", fwdir + "lantiq/phy11g_ip_BE.bin"}, "the i29's are there, the PHY firmware is kept")
    same = {n: v for n, v in before.items() if not fw.AX50.fullmatch(n[1:])}
    same["/lib/firmware"] = after["/lib/firmware"][:2] + same["/lib/firmware"][2:]      # only its own size may change
    after["/lib/firmware"] = same["/lib/firmware"]
    odd = {n: (v, after.get(n)) for n, v in same.items() if after.get(n) != v}
    if odd:
        print("     ", odd)
    check(not odd and before["/home"][1] == "42/43" and after["/dev/console"][0] == "crw-------", "every other file keeps its mode, owner, size and device numbers")
    for n in names:
        data = subprocess.run(["unsquashfs", "-o", str(root), "-cat", result, "lib/firmware/" + n], check=True, capture_output=True).stdout
        if data != dummy[n]:
            check(False, n + " differs")
    tool_bin = subprocess.run(["unsquashfs", "-o", str(root), "-cat", result, "usr/bin/tool"], check=True, capture_output=True).stdout
    with open(os.path.join(tree, "usr/bin/tool"), "rb") as fh:
        check(tool_bin == fh.read(), "contents checked, the other files' too")
    check(new[root:root + 4] == b"hsqs" and struct.unpack("<I", new[root + 12:root + 16])[0] == 262144, "same block size")
    main = make_image.main_part(new)
    check(main[-0x10000:-0x10000 + 4] == b"\xde\xad\xc0\xde", "make_image.py accepts it, end marker in place")
    meta, was = (json.loads(fw.split_metadata(x)[1][8:]) for x in (new, sysupgrade("tenda,i29-guard")))
    check(meta.pop("i29_wifi_firmware", None) and meta == was, "sysupgrade metadata kept, checksum right, and the mark that the i29 looks for")
    with open(os.path.join(REPO, "research", "kernel-6.12", "antibrick", "main", "platform.sh"), encoding="utf-8") as fh:
        listed = re.search(r'I29_WIFI_FILES="([^"]*)"', fh.read())[1].split()
    check(sorted(n + ".bin" for n in listed) == sorted(names), "platform.sh looks for the same nine files")
    if len(sys.argv) > 1:
        put(sys.argv[1], new)

    # the images of the CI since 2026-12-23: no Wi-Fi firmware to take out
    for n in os.listdir(os.path.join(tree, "lib/firmware")):
        if n.endswith(".bin"):
            os.remove(os.path.join(tree, "lib/firmware", n))
    body = whole()
    put(image, sysupgrade("tenda,i29-guard"))
    check(not [n for n in listing(image, root) if n.startswith(fwdir) and n.endswith(".bin") and "lantiq" not in n], "an image without any Wi-Fi firmware")
    rc, log = tool("image", factory, image, result, "--list", sums)
    after = listing(result, root) if rc == 0 else {}
    check(rc == 0 and "AX50" not in log and {n for n in after if n.startswith(fwdir)} == {fwdir + n for n in names} | {fwdir + "lantiq", fwdir + "lantiq/phy11g_ip_BE.bin"},
          "gets the i29's" + ("" if rc == 0 else ": " + log))

    # 3. refusals
    layout = make_image.L
    check(fw.MAIN_MAX == layout["CFG_OFF"] - layout["MAIN_OFF"] - 0x100000, "the size limit is the one of antibrick/layout.h")
    full, fw.MAIN_MAX = fw.MAIN_MAX, len(new) // 2
    try:
        fw.make_image(sysupgrade("tenda,i29-guard"), dummy)
        said = "nothing"
    except SystemExit as err:
        said = str(err)
    fw.MAIN_MAX = full
    check("too large" in said, "refuses a result that would not fit in the flash: " + said)
    put(image, sysupgrade("tenda,i29"))
    rc, log = tool("image", factory, image, os.path.join(d, "no.bin"), "--list", sums)
    check(rc != 0 and "boot guard" in log, "refuses the image of the factory layout")
    put(image, sysupgrade("tenda,i29-guard")[:-5000])
    rc, log = tool("image", factory, image, os.path.join(d, "no.bin"), "--list", sums)
    check(rc != 0, "refuses a cut image")
    rc, log = tool("initrd", factory, os.path.join(REPO, "wifi.cpio"), "--list", sums) if os.path.exists(os.path.join(REPO, ".git")) else (1, "git repository")
    check(rc != 0 and "git repository" in log and not os.path.exists(os.path.join(REPO, "wifi.cpio")), "refuses to write inside a git repository")
    rc, log = tool("initrd", factory, out)
    check(rc != 0 and "is not the file" in log, "refuses files with another checksum")
    os.remove(os.path.join(stock, "lib/firmware/PSD.bin"))
    rc, log = tool("check", os.path.join(stock, "lib/firmware"), "--list", sums)
    check(rc != 0 and "PSD.bin is missing" in log, "refuses when a file is missing")
    squash(stock, os.path.join(d, "stock.sq"))
    rc, log = tool("check", os.path.join(d, "stock.sq"), "--list", sums)
    check(rc != 0 and "PSD.bin is missing" in log, "same from an image")
tracked = subprocess.run(["git", "-C", REPO, "ls-files"], capture_output=True, text=True, check=False).stdout
check(not re.search(r"(gen6b?|PSD)[^/]*\.bin$|\.cpio$", tracked, re.M), "no Wi-Fi firmware in the repository")
sys.exit(1 if failures else 0)
