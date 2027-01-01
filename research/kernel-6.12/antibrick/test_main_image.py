#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The real main image of the guard layout (CI build of Device/tenda_i29-guard): installed, then started by the real U-Boot.

    pip install unicorn==2.0.1.post1 setuptools      # as test_guard.py; unsquashfs (squashfs-tools) for the file checks
    python3 test_main_image.py out/guard.img openwrt-...-tenda_i29-guard-squashfs-sysupgrade.bin [--rescue rescue.img]

1. The image: kernel and root file system where the guard and make_image.py look for them, sizes within layout.h, and
   sysupgrade metadata for tenda,i29-guard only.
2. The device tree appended to the kernel, the one Linux will use: the partitions of layout.h, read-only below 4 MiB.
3. The root file system: i29-state, i29-confirm enabled at boot, sysupgrade and board files for tenda,i29-guard.
4. make_image.py, then the installer's own code (install/core.c) on a simulated factory flash, then a power-on: the
   real U-Boot starts the guard, the guard reads main at 0x410000, and U-Boot unpacks the real kernel, byte-identical,
   with the guard's command line.

5. With --rescue, the real rescue system too (rescue/build.sh): the reset button, then a destroyed main system, start it. Without it,
   a stand-in of realistic size. Does not prove that the kernels run.
"""
import json
import lzma
import os
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
RESCUE_IMG = sys.argv.pop(sys.argv.index("--rescue") + 1) if "--rescue" in sys.argv else None
sys.argv = [a for a in sys.argv if a != "--rescue"]
GUARD_IMG, MAIN_IMG = sys.argv[1:3]
sys.argv = [sys.argv[0], GUARD_IMG] + sys.argv[3:4]
sys.path[:0] = [HERE]
import test_install as t  # noqa: E402  (imports test_guard, which reads the guard and the U-Boot dump)

g, check, L, mk = t.g, t.check, t.L, t.mk
BLOCK = 0x10000
with open(MAIN_IMG, "rb") as fh:
    MAIN = fh.read()


# --- 1. the image -------------------------------------------------------------------------------------------------
def split(data):
    klen = mk.uimage_len(data, "main")
    size, load, entry = struct.unpack(">III", data[12:24])
    comp = data[31]
    root = (klen + BLOCK - 1) // BLOCK * BLOCK
    used = struct.unpack("<Q", data[root + 40:root + 48])[0]
    return klen, load, entry, comp, root, used


def metadata(data):
    """fwtool's JSON at the end of an OpenWrt image."""
    at = data.rfind(b'{  "metadata_version"')
    if at < 0:
        at = data.rfind(b'{"metadata_version"')
    if at < 0:
        return None
    try:
        return json.JSONDecoder().raw_decode(data[at:].decode("latin1"))[0]
    except ValueError:
        return None


print("=== the image (%d bytes)" % len(MAIN))
klen, load, entry, comp, root, used = split(MAIN)
raw = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(MAIN[64:klen])
print("  kernel uImage %d B, unpacks to %d B at %#x; SquashFS %d B at +%#x" % (klen, len(raw), load, used, root))
check(comp == 3 and load == entry == 0xa0020000, "kernel: LZMA, loaded and started at 0xa0020000")
banner = re.search(rb"Linux version \S+ \(([^)]*)\)", raw)
check(banner is not None and banner.group(1) == b"i29@i29", "the kernel does not name the computer that built it: %s" % (banner and banner.group(1).decode()))
check(klen <= L["MAIN_KERNEL_MAX"], "kernel: %d B, the guard reads at most %d" % (klen, L["MAIN_KERNEL_MAX"]))
# U-Boot unpacks from IMAGE_RAM to the load address; the guard keeps its own data at SCRATCH_RAM.
check((load & 0x1fffffff) + len(raw) <= (L["SCRATCH_RAM"] & 0x1fffffff), "unpacked kernel ends below the guard's scratch memory")
check(MAIN[root:root + 4] == b"hsqs", "SquashFS on the first block after the kernel, where mtdsplit and make_image.py look")
end = (root + used + BLOCK - 1) // BLOCK * BLOCK
check(MAIN[end:end + 4] == b"\xde\xad\xc0\xde", "end marker after the root file system: /overlay starts empty")
part = mk.main_part(MAIN)
# An image of the CI has no Wi-Fi firmware yet: tools/i29_wifi_fw.py adds the nine files of the i29 on the owner's computer (512 KiB
# in the SquashFS, measured on 2026-12-25). An image that is only just small enough here would be refused there (A46).
wifi = 0 if b"i29_wifi_firmware" in MAIN else 10 * BLOCK
check(len(part) + wifi <= L["MAIN_INSTALL_MAX"], "first installation: %d KiB, and %d for the Wi-Fi files to come, of %d" % (len(part) // 1024, wifi // 1024, L["MAIN_INSTALL_MAX"] // 1024))
overlay = L["CFG_OFF"] - L["MAIN_OFF"] - len(part) - wifi + BLOCK
print("  /overlay after a first installation: %d KiB (JFFS2, before compression)" % (overlay // 1024))
meta = metadata(MAIN)
devices = ((meta or {}).get("supported_devices")) or []
check(devices == ["tenda,i29-guard"], "sysupgrade metadata: supported_devices %s" % devices)
compat_version = (meta or {}).get("compat_version", "1.0")
check(compat_version == "%d.0" % g.L["LAYOUT_VERSION"], "made for layout %s of the flash, which sysupgrade and i29-flash compare" % compat_version)


# --- 2. the device tree that Linux will use -----------------------------------------------------------------------
def fdt(blob):
    """Small reader of a flattened device tree: {path: {property: bytes}}."""
    _, total, off_struct, off_str, _, version = struct.unpack(">6I", blob[:24])
    nodes, path, pos = {}, [], off_struct
    while True:
        tok = struct.unpack(">I", blob[pos:pos + 4])[0]
        pos += 4
        if tok == 1:
            name = blob[pos:blob.index(b"\0", pos)].decode()
            pos += (len(name) + 4) & ~3
            path.append(name)
            nodes["/".join(path) or "/"] = {}
        elif tok == 2:
            path.pop()
        elif tok == 3:
            ln, nameoff = struct.unpack(">II", blob[pos:pos + 8])
            pname = blob[off_str + nameoff:blob.index(b"\0", off_str + nameoff)].decode()
            nodes["/".join(path) or "/"][pname] = blob[pos + 8:pos + 8 + ln]
            pos += 8 + ((ln + 3) & ~3)
        elif tok == 4:
            continue
        elif tok == 9:
            return nodes
        else:
            raise ValueError("bad FDT token %d" % tok)


print("=== the device tree appended to the kernel")
at = raw.rfind(b"\xd0\x0d\xfe\xed")
tree = fdt(raw[at:]) if at >= 0 and at + struct.unpack(">I", raw[at + 4:at + 8])[0] <= len(raw) else {}
check(bool(tree), "a device tree after the kernel (append-dtb)")
compat = tree.get("/", {}).get("compatible", b"").split(b"\0")
check(compat[:2] == [b"tenda,i29-guard", b"tenda,i29"], "compatible starts with tenda,i29-guard: the board name of sysupgrade")
mem = [v for k, v in tree.items() if k.split("/")[-1].startswith("memory")]
check(mem and mem[0].get("reg") == struct.pack(">II", 0x20000000, 0x08000000), "memory: 128 MiB at 0x20000000")
parts = {}
for path, props in tree.items():
    if path.split("/")[-1].startswith("partition@") and "label" in props:
        off, size = struct.unpack(">II", props["reg"])
        parts[props["label"].rstrip(b"\0").decode()] = (off, size, "read-only" in props, props.get("compatible", b"").rstrip(b"\0"))
print("  partitions: " + ", ".join("%s %#x+%#x%s" % (n, p[0], p[1], " ro" if p[2] else "") for n, p in sorted(parts.items(), key=lambda x: x[1][0])))
want = {"guard": (L["GUARD_OFF"], L["GUARD_SIZE"]), "rescue": (L["RESCUE_OFF"], L["RESCUE_SIZE"]),
        "bootstate": (L["STATE_OFF"], L["STATE_SIZE"]), "firmware": (L["MAIN_OFF"], L["CFG_OFF"] - L["MAIN_OFF"]),
        "cfgbackup": (L["CFG_OFF"], L["CFG_SIZE"])}
for name, (off, size) in want.items():
    check(parts.get(name, (None, None))[:2] == (off, size), "%s at %#x, %#x bytes (layout.h)" % (name, off, size))
check(parts.get("firmware", (0, 0, 0, b""))[3] == b"denx,uimage", "firmware split by mtdsplit (denx,uimage): kernel, rootfs, rootfs_data")
check(all(p[2] for n, p in parts.items() if n not in ("bootstate", "firmware", "cfgbackup")), "everything below 4 MiB is read-only for Linux")
check("res" not in parts and all(p[0] + p[1] <= 0x1000000 for p in parts.values()), "no factory 'res' partition, nothing past 16 MiB")


# --- 3. the root file system --------------------------------------------------------------------------------------
print("=== the root file system")
tmp = tempfile.mkdtemp()
sq = os.path.join(tmp, "root.squashfs")
with open(sq, "wb") as fh:
    fh.write(MAIN[root:root + used])
files = ["usr/sbin/i29-state", "etc/init.d/i29-confirm", "etc/board.d/02_network", "lib/upgrade/platform.sh",
         "lib/preinit/15_extract_wifi_caldata.sh"]
try:
    listing = subprocess.run(["unsquashfs", "-l", "-n", sq], check=True, capture_output=True, text=True).stdout
    subprocess.run(["unsquashfs", "-n", "-d", os.path.join(tmp, "r"), sq] + files, check=True, capture_output=True)
except FileNotFoundError:
    listing = None
    check(False, "unsquashfs is installed (squashfs-tools)")
if listing is not None:
    names = {line.split("squashfs-root", 1)[1] for line in listing.splitlines() if "squashfs-root/" in line}
    for f in files[:2]:
        check("/" + f in names, "/" + f)
    check(any(re.fullmatch(r"/etc/rc\.d/S\d+i29-confirm", n) for n in names), "i29-confirm enabled at boot (/etc/rc.d)")
    # What each build made different (T185, "The same bytes twice" in README.md)
    keys = sorted(n for n in names if n.startswith("/etc/apk/keys/"))
    check(keys == ["/etc/apk/keys/openwrt-25.12.pem"], "packages: OpenWrt's key is the only one trusted: %s" % keys)
    rights = subprocess.run(["unsquashfs", "-lln", "-n", sq], check=True, capture_output=True, text=True).stdout
    loose = [line.split("squashfs-root", 1)[1] for line in rights.splitlines() if re.match(r"[-d](.{4}w|.{7}w).*squashfs-root/", line)]
    check(rights.count("squashfs-root/") > 500 and not loose, "no file or folder can be written by another user than root: %s" % loose[:5])
    check("/lib/modules" in {n[:12] for n in names} and any("wave600" in n for n in names), "Wi-Fi driver module (wave600)")

    def text(f):
        try:
            with open(os.path.join(tmp, "r", f), encoding="utf-8") as fh:
                return fh.read()
        except OSError:
            return ""
    check("tenda,i29-guard)\n\t\tucidef_set_interface_lan \"lan0 lan1\" \"dhcp\"" in text(files[2]), "network: both sockets in br-lan, address by DHCP")
    check("tenda,i29-guard) default_do_upgrade" in text(files[3]), "sysupgrade writes 'firmware' on tenda,i29-guard")
    check("i29_wifi_after \"$1\" && return 0" in text(files[3]), "sysupgrade refuses an image that would leave the i29 without Wi-Fi")
    check("tenda,i29-guard)" in text(files[4]), "Wi-Fi calibration read from the 'calibration' partition")
    # The Pro stack: package i29-pro (pro/stage.sh) and the files/ of the image
    for f in ("/usr/libexec/rpcd/i29pro", "/usr/share/i29-pro/commit", "/www/pro/index.html", "/www/pro/app.js", "/usr/share/rpcd/acl.d/luci-app-i29-pro.json",
              "/lib/upgrade/keep.d/i29-pro", "/usr/bin/lua", "/usr/lib/lua/nixio.so", "/usr/lib/lua/luci/jsonc.so", "/usr/sbin/uhttpd", "/usr/sbin/i29prod",
              "/usr/sbin/i29-thermal", "/usr/sbin/i29-wifi-schedule", "/etc/hotplug.d/ntp/30-i29-wifi-schedule", "/etc/i29pro_platform", "/etc/uci-defaults/91-i29-access-point", "/sbin/usteerd", "/etc/uci-defaults/92-i29-steering", "/etc/uci-defaults/96-i29-guest-isolation", "/usr/libexec/i29-wifi-compat", "/usr/share/nftables.d/table-pre/30-i29-ratelimit.nft"):
        check(f in names, f)
    # Without them netifd has no Wi-Fi at all (2026-12-17: they were missing, found by starting this image on a virtual machine)
    for f in ("/sbin/wifi", "/lib/netifd/wireless.uc", "/usr/share/hostap/common.uc", "/usr/share/hostap/hostapd.uc", "/usr/sbin/hostapd"):
        check(f in names, f)
    # Settings backup outside /overlay (T35)
    for f in ("/usr/sbin/i29-cfgbackup", "/etc/uci-defaults/10-i29-cfgbackup"):
        check(f in names, f)
    for s in ("i29-thermal", "i29-cpufreq", "i29-rollback", "uhttpd", "rpcd", "i29prod", "i29-cfgbackup"):
        check(any(re.fullmatch(r"/etc/rc\.d/S\d+" + s, n) for n in names), s + " enabled at boot")
    # The router mode (F12)
    for f in ("/usr/sbin/dnsmasq", "/usr/sbin/odhcpd", "/usr/sbin/odhcp6c", "/usr/sbin/pppd", "/usr/sbin/i29-mode", "/lib/netifd/proto/ppp.sh"):
        check(f in names, f + " is in the image (router mode)")
    check(any(re.fullmatch(r"/usr/lib/pppd/[0-9.]+/pppoe\.so", n) for n in names), "the PPPoE plugin of pppd is in the image")


# --- 4. installed, then started -----------------------------------------------------------------------------------
print("=== installed on a factory flash, then started by the real U-Boot (emulated; a few minutes)")
rescue = g.image(b"RESCUE", 2_000_000)
if RESCUE_IMG:
    with open(RESCUE_IMG, "rb") as fh:
        rescue = fh.read()
    mk.check_rescue(rescue)
    check(mk.version(rescue) == (g.L["BOOT_VERSION"], g.L["LAYOUT_VERSION"]), "the rescue system says which one it is: %s" % rescue[32:64].rstrip(b"\0").decode())
img = mk.build(g.GUARD, rescue, MAIN)
stock = t.factory()
with open(os.path.join(g.REPO, "dumps", "2026-12-14", "mtd1.bin"), "rb") as fh:
    stock[:0x80000] = fh.read()
stock[0xc0000:0xc0002] = b"\x1f\x8b"
f = t.Flash(stock)
check(f.install(img) == t.OK, "i29-install's code accepts the image and installs it")
check(bytes(f.data[:0x100000]) == bytes(stock[:0x100000]), "U-Boot, its environment and the calibration are untouched")
check(bytes(f.data[L["MAIN_OFF"]:L["MAIN_OFF"] + klen]) == MAIN[:klen], "the real kernel is at 0x410000")
b = g.boot(bytearray(f.data))
ram = b.rd(0xa0020000, len(raw)) if b.started else b""
check(b.started is not None and ram == raw, "U-Boot, called by the guard, unpacks the real kernel byte-identical at 0xa0020000")
check(b.bootargs.startswith("console=ttyLTQ0,115200 ethaddr=") and b.bootargs.endswith("i29.boot=main i29.why=normal"),
      "command line: " + b.bootargs)
check(" mem=128M@512M " in " %s " % b.bootargs and "root=" not in b.bootargs, "mem=128M@512M, no root= (OpenWrt finds rootfs by itself)")
check(g.state_of(b.flash) == "A", "the guard counted one attempt; i29-confirm clears it once the system works")
if RESCUE_IMG:
    raw = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(rescue[64:])
    print("=== the real rescue system (%d B, room for %d)" % (len(rescue), L["RESCUE_SIZE"]))
    broken = bytearray(f.data)
    broken[L["MAIN_OFF"] + 5000] ^= 1
    for what, flash, why, kw in (("reset button held", bytearray(f.data), "button", {"button": True}), ("main system damaged", broken, "", {})):
        b = g.boot(flash, **kw)
        check(b.started is not None and b.rd(0xa0020000, len(raw)) == raw and " i29.boot=rescue i29.why=" + why in b.bootargs,
              "%s: it starts, byte-identical, with %s" % (what, b.bootargs.split("panic=3 ")[-1]))

print("\n%s" % ("ALL OK" if not g.rec.failures else "%d FAILURE(S)" % len(g.rec.failures)))
sys.exit(1 if g.rec.failures else 0)
