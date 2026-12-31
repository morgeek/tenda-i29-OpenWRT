#!/usr/bin/env python3
"""Give a Linux 6.12 image of the CI the i29's own Wi-Fi firmware, taken from the factory image you already have.

    python3 tools/i29_wifi_fw.py check  FACTORY                          are the nine files there, and the expected ones?
    python3 tools/i29_wifi_fw.py initrd FACTORY i29-wifi.cpio            for a start from RAM (docs/guides/UART_RAM_BOOT.md)
    python3 tools/i29_wifi_fw.py image  FACTORY SYSUPGRADE.bin OUT.bin   for the main image of the boot guard's layout

Plan B, MaxLinear's driver instead of wave600_wifi, from RAM only (docs/history/WIFI_PLAN_B.md):
    python3 tools/i29_wifi_fw.py initrd FACTORY i29-wifi-b.cpio --maxlinear WAVE_FW_BIN --modules MODULES
WAVE_FW_BIN: your clone of github.com/maxlinear/wave_fw_bin at tag wlan_7.2.300@r1044+a+233+a+37-78e07d (cloning it
accepts MaxLinear's licence); MODULES: the folder made by research/kernel-6.12/iwlwav/build.sh from the same port as the
RAM image (the CI no longer builds them since 2026-12-21). The archive also tells the image to load these modules instead of wave600_wifi.

FACTORY is the Tenda firmware file (US_i29V1.0in_V1.0.0.8_ORIG.bin), a dump of its root file system, or a folder with
the files. The CI images have no Wi-Fi firmware (those made before 2026-12-23 carry the AX50's, which the i29's chip
refuses: it is taken out). The i29's files belong to the vendor, so this runs on your own computer. No rebuild, no root, any file system.
Needs squashfs-tools 4.6 or later (macOS: brew install squashfs; Debian, Ubuntu: apt install squashfs-tools).

'image' also marks its result: the i29 refuses an upgrade to an image without Wi-Fi firmware (sysupgrade and /pro/).

The results hold vendor files: they are refused inside a git repository. Do not publish them: the image of a release is made by
tools/make_release.py --wifi, which puts the licence of these files beside it.
"""
import argparse
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import zlib

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIST = os.path.join(REPO, "research", "kernel-6.12", "wave600-gen6b", "firmware-i29.sha256")
MXL_LIST = os.path.join(REPO, "research", "kernel-6.12", "iwlwav", "firmware-maxlinear.sha256")
MXL_MODULES = ("compat", "cfg80211", "mac80211", "mtlkroot", "mtlk")
# Kept from the i29 for plan B: what describes the board, not the firmware's code
# What the image loads for MaxLinear's driver, the line the simulated chip of the CI runs too (research/kernel-6.12/iwlwav/vm).
# dual_pci: the i29's chip has two PCIe links; the driver leaves the second off by default (Tenda: dual_pci=1,1 in
# /etc/modules.d/iwlwav-driver-uci). fastpath=0: no DirectConnect in Linux 6.12. cmac: for mac80211 (kmod-crypto-cmac).
PLAN_B_MODULES = b"cmac\ncompat\ncfg80211\nmac80211\nmtlkroot\nmtlk dual_pci=1,1,1,1 fastpath=0,0,0,0\n"
I29_KEPT = re.compile(r"PSD\.bin|ProgModel_gen6b_\w+\.bin")
BLOCK = 0x10000
MAIN_MAX = 0xfe0000 - 0x410000 - 0x100000                            # antibrick/layout.h: CFG_OFF - MAIN_OFF, less 1 MiB for /overlay
AX50 = re.compile(r"lib/firmware/(\w*_gen6(_\w+)?|PSD)\.bin")       # in images before 2026-12-23. Never asked for by the i29's chip
FWTOOL = 0x46577830                                                  # "FWx0", OpenWrt's fwtool
MARK = "i29_wifi_firmware"                                           # read by research/kernel-6.12/antibrick/main/platform.sh


def die(text):
    sys.exit("ERROR: " + text)


def read(path):
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError as err:
        die("%s: %s" % (path, err.strerror))


def run(*cmd, **kw):
    try:
        p = subprocess.run(cmd, capture_output=True, check=False, **kw)
    except FileNotFoundError:
        die(cmd[0] + " not found: install squashfs-tools (macOS: brew install squashfs)")
    if p.returncode:
        die("%s: %s" % (cmd[0], p.stderr.decode(errors="replace").strip()[-300:]))
    return p.stdout


def wanted(path):
    out = {}
    for line in read(path).decode().splitlines():
        if line and not line.startswith("#"):
            digest, name = line.split()
            out[name] = digest
    return out


def member(source, name):
    """A file of /lib/firmware, or None."""
    if os.path.isdir(source):
        path = os.path.join(source, name)
        return read(path) if os.path.isfile(path) else None
    with open(source, "rb") as fh:
        head = fh.read(0x200044)
    at = next((o for o in (0x200040, 0) if head[o:o + 4] == b"hsqs"), None)
    if at is None:
        die("%s: neither the Tenda firmware file nor a root file system dump" % source)
    path = "/lib/firmware/" + name
    have = run("unsquashfs", "-o", str(at), "-l", "-d", "", source).decode(errors="replace").splitlines()
    return run("unsquashfs", "-o", str(at), "-cat", source, path[1:]) if path in have else None


def firmware(source, listing):
    """The files, checked one by one."""
    files = {}
    for name, digest in wanted(listing).items():
        data = member(source, name)
        if data is None:
            die("%s is missing in %s" % (name, source))
        if hashlib.sha256(data).hexdigest() != digest:
            die("%s is not the file this port was studied with (other firmware version, or damaged)" % name)
        files[name] = data
    print("firmware: %d files, %d bytes, all as expected" % (len(files), sum(map(len, files.values()))))
    return files


def safe_output(path):
    here = os.path.dirname(os.path.realpath(path))
    if not os.path.isdir(here):
        die("no folder " + here)
    while True:
        if os.path.exists(os.path.join(here, ".git")):
            die("%s is inside a git repository: vendor files must stay out of it" % path)
        up = os.path.dirname(here)
        if up == here:
            return
        here = up


def save(path, data):
    with open(path, "wb") as fh:
        fh.write(data)
    print("%s: %d bytes, SHA-256 %s" % (path, len(data), hashlib.sha256(data).hexdigest()))


def make_cpio(files):
    """newc archive. Linux unpacks it over the system of the RAM image.
    files: {name in lib/firmware or path with a /: content}."""
    out = bytearray()
    for ino, (name, data) in enumerate(list(files.items()) + [("TRAILER!!!", b"")]):
        path = (name if "/" in name or not data else "lib/firmware/" + name).encode() + b"\0"
        mode = 0o100644 if data else 0
        out += b"070701" + b"".join(b"%08X" % v for v in (ino if data else 0, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(path), 0))
        out += path
        out += bytes(-len(out) % 4) + data
        out += bytes(-len(out) % 4)
    return bytes(out) + bytes(-len(out) % 512)


def plan_b(files, fw_dir, mod_dir, listing):
    """The files of the archive for MaxLinear's driver: its firmware, the i29's board files, the modules, and the list of
    modules to load, which replaces the one of wave600_wifi."""
    out = {n: c for n, c in files.items() if I29_KEPT.fullmatch(n)}
    sub = os.path.join(fw_dir, "fw", "bin")
    fw_dir = sub if os.path.isdir(sub) else fw_dir
    for name, digest in wanted(listing).items():
        data = read(os.path.join(fw_dir, name))
        if hashlib.sha256(data).hexdigest() != digest:
            die("%s is not MaxLinear's file of the version of the driver (tag wlan_7.2.300@r1044+a+233+a+37-78e07d)" % name)
        out[name] = data
    sums = {}
    for line in read(os.path.join(mod_dir, "SHA256SUMS")).decode().splitlines():
        digest, name = line.split()
        sums[name.lstrip("*")] = digest
    release = None
    for m in MXL_MODULES:
        data = read(os.path.join(mod_dir, m + ".ko"))
        if sums.get(m + ".ko") != hashlib.sha256(data).hexdigest():
            die("%s.ko does not match SHA256SUMS of its folder" % m)
        magic = re.search(rb"vermagic=(\S+)", data)
        if not magic:
            die("%s.ko is not a kernel module" % m)
        if release not in (None, magic[1]):
            die("the modules were not built for the same kernel")
        release = magic[1]
        out["lib/modules/%s/%s.ko" % (release.decode(), m)] = data
    # same file name as wave600_wifi's: the image loads MaxLinear's driver instead
    out["etc/modules.d/60-wave600-wifi"] = PLAN_B_MODULES
    print("plan B: %d firmware files of MaxLinear, %d of the i29, modules for %s" %
          (len(wanted(listing)), sum(1 for n in out if I29_KEPT.fullmatch(n)), release.decode()))
    return out


# --- the main image -----------------------------------------------------------------------------------------------
def fwtool_crc(data):
    return ~zlib.crc32(data) & 0xffffffff          # fwtool leaves out the final inversion


def split_metadata(image):
    """(image without it, the JSON block) of an OpenWrt image."""
    magic, crc, kind, size = struct.unpack(">IIB3xI", image[-16:])
    if magic != FWTOOL or kind != 1 or size > len(image) or fwtool_crc(image[:-16]) != crc:
        die("no OpenWrt metadata at the end of the image, or a damaged image")
    return image[:-size], image[-size:-16]


def add_metadata(body, block):
    data = body + block
    return data + struct.pack(">IIB3xI", FWTOOL, fwtool_crc(data), 1, len(block) + 16)


def mark(block):
    """The JSON block, saying that the i29's files are in the image: without it, platform_check_image() of the i29 refuses the image."""
    at = block.index(b"{")
    meta = json.loads(block[at:])
    meta[MARK] = "V1.0.0.8"
    return block[:at] + json.dumps(meta).encode()


def new_rootfs(old, files):
    """The same SquashFS with the firmware changed: through a pseudo file, so owners, modes and devices stay as they are."""
    block, mkfs_time = struct.unpack("<I", old[12:16])[0], struct.unpack("<I", old[8:12])[0]
    with tempfile.TemporaryDirectory() as tmp:
        src, dst, pseudo, extra = (os.path.join(tmp, n) for n in ("old", "new", "pseudo", "extra"))
        with open(src, "wb") as fh:
            fh.write(old)
        run("unsquashfs", "-pf", pseudo, src)
        data = read(pseudo)
        mark = data.index(b"# START OF DATA")
        lines, gone = [], []
        for line in data[:mark].split(b"\n"):
            if AX50.fullmatch(line.split(b" ")[0].decode(errors="replace")):
                gone.append(line)
            else:
                lines.append(line)
        if not any(re.match(rb"lib/firmware [dD] ", line) for line in lines):
            die("no /lib/firmware in the image")
        with open(pseudo, "wb") as fh:
            fh.write(b"\n".join(lines) + data[mark:])
        with open(extra, "w", encoding="utf-8") as fh:
            for i, (name, content) in enumerate(files.items()):
                part = os.path.join(tmp, "fw%d" % i)
                with open(part, "wb") as out:
                    out.write(content)
                fh.write("lib/firmware/%s F %d 644 0 0 cat '%s'\n" % (name, mkfs_time, part))
        run("mksquashfs", "-", dst, "-pf", pseudo, "-pf", extra, "-comp", "xz", "-b", str(block), "-noappend", "-no-xattrs",
            "-mkfs-time", str(mkfs_time), "-no-progress", "-quiet", stdin=subprocess.DEVNULL)
        print("root file system: %d files of the i29 added%s" % (len(files), ", %d of the AX50 removed" % len(gone) if gone else ""))
        return read(dst)


def make_image(image, files):
    body, block = split_metadata(image)
    magic, size = struct.unpack(">I", body[:4])[0], struct.unpack(">I", body[12:16])[0]
    root = (64 + size + BLOCK - 1) // BLOCK * BLOCK
    if magic != 0x27051956 or body[root:root + 4] != b"hsqs":
        die("not a sysupgrade image of the 6.12 build (kernel, then SquashFS)")
    if b"tenda,i29-guard" not in block:
        die("this image is not the one of the boot guard's layout (tenda_i29-guard). The other one is for tests from RAM: use 'initrd'")
    used = struct.unpack("<Q", body[root + 40:root + 48])[0]
    new = new_rootfs(body[root:root + used], files)
    new = new[:struct.unpack("<Q", new[40:48])[0]]
    new += b"\xff" * (-len(new) % BLOCK) + b"\xde\xad\xc0\xde"       # end marker: /overlay starts empty after it
    if root + len(new) > MAIN_MAX:
        die("the completed image is too large: %d bytes, at most %d, so that /overlay keeps 1 MiB" % (root + len(new), MAIN_MAX))
    return add_metadata(body[:root] + new, mark(block))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=("check", "initrd", "image"))
    ap.add_argument("factory")
    ap.add_argument("files", nargs="*", metavar="FILE")
    ap.add_argument("--maxlinear", metavar="WAVE_FW_BIN", help="plan B: MaxLinear's firmware folder (initrd only)")
    ap.add_argument("--modules", metavar="MODULES", help="plan B: the modules built with research/kernel-6.12/iwlwav/build.sh")
    ap.add_argument("--list", default=LIST, help=argparse.SUPPRESS)  # tests
    ap.add_argument("--mxl-list", default=MXL_LIST, help=argparse.SUPPRESS)  # tests
    args = ap.parse_args()
    if len(args.files) != {"check": 0, "initrd": 1, "image": 2}[args.action]:
        ap.error("wrong number of files for '%s'" % args.action)
    if args.files:
        safe_output(args.files[-1])
    if bool(args.maxlinear) != bool(args.modules) or (args.maxlinear and args.action != "initrd"):
        ap.error("plan B needs both --maxlinear and --modules, and only for 'initrd'")
    files = firmware(args.factory, args.list)
    if args.maxlinear:
        files = plan_b(files, args.maxlinear, args.modules, args.mxl_list)
    if args.action == "initrd":
        save(args.files[0], make_cpio(files))
    elif args.action == "image":
        save(args.files[1], make_image(read(args.files[0]), files))


if __name__ == "__main__":
    main()
