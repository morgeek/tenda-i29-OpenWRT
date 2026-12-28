#!/usr/bin/env python3
"""
Patch Tenda i29 V1.0 firmware: enable LAN Telnet with a known root password.

Available modes:
  - Default (`--b256` / `MODE=b256`):
      Recompresses SquashFS with the factory block size `-b 262144` (256 KiB)
      WITHOUT trailing zero padding (allows mtdsplit_parse_squashfs to mount
      `rootfs_data` JFFS2 cleanly inside the 12 MiB `rootfs` MTD partition).
      Updates `ih_size` (@0x0c), total size (@0x28), `dcrc` (@0x18), and
      `hcrc` (@0x04) via `tenda_crc` (0xebb480e0).
  - Legacy fixed-size (`--pad-512k` / `MODE=pad512k`):
      Uses `-b 524288` (512 KiB) + zero-padding to match original factory file
      size, then recalculates `dcrc` and `hcrc`.

In both modes:
  - Kernel block (0x40..0x200040) is preserved byte-for-byte.
  - Only 3 rootfs edits are applied: etc/init.d/telnet, etc/rc.d/S50telnet,
    and etc/shadow ($1$ MD5-crypt root hash).

Usage:
  sudo -E python3 -I tools/tenda_unlock.py [--b256|--pad-512k] [--password <PW>] IN.bin OUT.bin
  # Set TELNET_PW / --password (>= 12 chars); if omitted, a random 16-char password is generated once.
"""
import argparse, os, secrets, shutil, string, struct, subprocess, sys, zlib

HDR = 0x40
KERN_END = 0x200040
UIMAGE_MAGIC = 0x27051956
SQSH_MAGIC = b"hsqs"
ORDER_PATTERN = bytes.fromhex("0200000001064010")   # Tenda product signature @0x20
KNOWN_SIZES = {
    10959626: "V1.0.0.7(1935)",
    10962746: "V1.0.0.8(1975)",
}
ROOTFS_PART_SIZE = 12 * 1024 * 1024   # mtdparts: 12m(rootfs)
# The stock kernel's mtdsplit places rootfs_data at a FIXED rootfs+0xA00000 (absolute 0xD00000), size 3 MiB,
# independent of the SquashFS length (docs/reference/FLASH_LAYOUT_AND_UBOOT_NOTES.md section 5.1).
# Hard SquashFS ceiling is therefore 10 MiB: anything larger would be overwritten by /overlay.
MIN_OVERLAY_MARGIN = 2 * 1024 * 1024  # 12 MiB - 2 MiB = 0xA00000 hard SquashFS ceiling

# External Tenda CRC: reflected CRC32 with custom polynomial 0xebb480e0, init/xorout 0xFFFFFFFF.
# Reverse-engineered from usr/lib/libapcommon.so (upgrade_crc), called by httpd
# via flash_check_fw_type_and_crc_ap for type==2 images (signature 01 06 40 10).
TENDA_POLY = 0xebb480e0
_TBL = []
for _b in range(256):
    _c = _b
    for _ in range(8):
        _c = (_c >> 1) ^ TENDA_POLY if _c & 1 else _c >> 1
    _TBL.append(_c & 0xffffffff)
def tenda_crc(buf):
    c = 0xffffffff
    for ch in buf:
        c = _TBL[(c ^ ch) & 0xff] ^ (c >> 8); c &= 0xffffffff
    return c ^ 0xffffffff
def tenda_hcrc(hdr64):
    h = bytearray(hdr64[:HDR]); h[0x04:0x08] = b"\0\0\0\0"   # zero hcrc field while keeping dcrc
    return tenda_crc(bytes(h))

def die(m): sys.exit(f"ERROR: {m}")
def ok(m):  print(f"  [ok] {m}")
def run(c, **k): print("+ "+" ".join(c)); return subprocess.run(c, check=True, **k)
def run_unsquashfs(c, is_root):
    print("+ " + " ".join(c))
    r = subprocess.run(c)
    if r.returncode == 0 or (not is_root and r.returncode == 2):
        return r
    raise subprocess.CalledProcessError(r.returncode, c)
def be(b,o): return struct.unpack_from(">I", b, o)[0]

def check_case_sensitive(work):
    p_lo = os.path.join(work, ".case_check")
    p_hi = os.path.join(work, ".CASE_CHECK")
    open(p_lo, "wb").close()
    try:
        if os.path.exists(p_hi):
            die("case-insensitive filesystem detected: use Linux or a case-sensitive volume")
    finally:
        if os.path.exists(p_lo):
            os.remove(p_lo)
    ok("case-sensitive filesystem verified")

def parse_args():
    p = argparse.ArgumentParser(description="Patch Tenda i29 V1.0 firmware (enable LAN Telnet).")
    grp = p.add_mutually_exclusive_group()
    grp.add_argument("--b256", action="store_true",
                     help="Factory 262144 SquashFS block size without zero-padding (default)")
    grp.add_argument("--pad-512k", action="store_true",
                     help="524288 SquashFS block size + zero-padding to exact factory file length")
    p.add_argument("--password", default=os.environ.get("TELNET_PW", ""),
                   help="Root password (>= 12 chars; random 16-char password generated if omitted)")
    p.add_argument("src", help="Original Tenda i29 firmware (.bin)")
    p.add_argument("dst", help="Output patched firmware (.bin)")
    args = p.parse_args()
    pw = args.password.strip()
    if pw:
        if len(pw) < 12 or any(c in pw for c in "\r\n\0'"):
            die("root password must be at least 12 characters with no quotes or control chars")
    env_mode = os.environ.get("MODE", "").strip().lower()
    env_bsize = os.environ.get("BSIZE", "").strip()
    if args.pad_512k or (not args.b256 and (env_mode == "pad512k" or env_bsize == "524288")):
        return args.src, args.dst, "pad512k", 524288, pw
    if env_mode not in ("", "b256") or env_bsize not in ("", "262144"):
        die(f"invalid MODE/BSIZE: MODE={env_mode!r}, BSIZE={env_bsize!r}")
    return args.src, args.dst, "b256", 262144, pw

def main():
    src, dst, mode, bsize, pw = parse_args()
    if not pw:
        alphabet = string.ascii_letters + string.digits
        pw = "".join(secrets.choice(alphabet) for _ in range(16))
        print(f"Generated one-time root password: {pw}")
    is_root = os.geteuid() == 0
    if os.path.exists(dst): die(f"{dst} already exists")
    old_umask = os.umask(0)

    data = open(src, "rb").read()
    ver_label = KNOWN_SIZES.get(len(data), "custom/unknown size")
    print(f"Input: {src} ({len(data)} bytes — {ver_label}), mode={mode} (bsize={bsize}, root={is_root})")
    if len(data) not in KNOWN_SIZES:
        print(f"  [warn] size {len(data)} != known sizes {sorted(KNOWN_SIZES)}")

    # --- Factory structure checks ---
    print("Analyzing input firmware")
    if be(data,0x00) != UIMAGE_MAGIC: die("missing external uImage magic")
    ok("external uImage magic @0x00")
    if data[0x20:0x28] != ORDER_PATTERN: die("unexpected Tenda signature @0x20")
    ok(f"Tenda signature @0x20: {ORDER_PATTERN.hex()}")
    if be(data,0x0C) != len(data)-HDR: die("inconsistent external ih_size")
    if be(data,0x28) != len(data): die("inconsistent total size @0x28")
    ok("external size fields consistent")
    # Internal kernel header (standard uImage) must validate
    if be(data,0x40) != UIMAGE_MAGIC: die("missing internal uImage magic @0x40")
    hz = bytearray(data[0x40:0x80]); hz[4:8]=b"\0\0\0\0"
    if zlib.crc32(bytes(hz)) != be(data,0x44): die("invalid internal hcrc")
    ksz = be(data,0x4C)
    if zlib.crc32(data[0x80:0x80+ksz]) != be(data,0x58): die("invalid internal dcrc")
    ok(f"internal kernel uImage @0x40 valid (standard CRC32, kernel {ksz} B)")
    if data[KERN_END:KERN_END+4] != SQSH_MAGIC: die("missing SquashFS @0x200040")
    ok("SquashFS @0x200040")

    outer_hdr = data[:HDR]            # preserved except sizes (b256) and CRCs
    kernel    = data[HDR:KERN_END]    # preserved byte-for-byte
    sqsh_orig = data[KERN_END:]
    orig_len  = len(sqsh_orig)

    # --- Extraction ---
    work = os.path.abspath(".work")
    if os.path.exists(work): die(f"{work} already exists")
    os.makedirs(work)
    check_case_sensitive(work)
    open(os.path.join(work,"orig.sqsh"),"wb").write(sqsh_orig)
    print("Extracting rootfs")
    unsq_flags = ["-no-progress"] + ([] if is_root else ["-ignore-errors"])
    run_unsquashfs(["unsquashfs", *unsq_flags, "-d", os.path.join(work, "orig_root"),
                    os.path.join(work, "orig.sqsh")], is_root)
    run(["cp","-a",os.path.join(work,"orig_root"),os.path.join(work,"new_root")])
    nr = os.path.join(work,"new_root")

    # --- Apply 3 surgical rootfs edits ---
    print("Patching rootfs")
    tf = os.path.join(nr,"etc/init.d/telnet")
    if not os.path.exists(tf): die("missing etc/init.d/telnet")
    L = open(tf,encoding="utf-8",errors="surrogateescape").read().splitlines(keepends=True)
    hits=[i for i,l in enumerate(L) if l.strip().replace(" ","")=="#START=50"]
    if len(hits)!=1:
        has=[i for i,l in enumerate(L) if l.strip().replace(" ","")=="START=50"]
        if has: die("START=50 is already enabled")
        die(f"'#START=50' found {len(hits)} times (expected 1)")
    L[hits[0]]="START=50\n"
    open(tf,"w",encoding="utf-8",errors="surrogateescape").write("".join(L))
    ok("etc/init.d/telnet: uncommented START=50")

    rcd=os.path.join(nr,"etc/rc.d"); os.makedirs(rcd,exist_ok=True)
    link=os.path.join(rcd,"S50telnet")
    if os.path.lexists(link): die("etc/rc.d/S50telnet already exists")
    os.symlink("../init.d/telnet",link)
    ok("etc/rc.d/S50telnet -> ../init.d/telnet")

    h=subprocess.run(["openssl","passwd","-1","-stdin"],input=pw.encode(),
                     capture_output=True,check=True).stdout.decode().strip()
    if not h.startswith("$1$"): die("unexpected openssl hash format")
    sf=os.path.join(nr,"etc/shadow")
    S=open(sf,encoding="utf-8",errors="surrogateescape").read().splitlines(keepends=True)
    ri=[i for i,l in enumerate(S) if l.startswith("root:")]
    if len(ri)!=1: die(f"{len(ri)} root line(s) in shadow")
    f=S[ri[0]].rstrip("\n").split(":"); f[1]=h; S[ri[0]]=":".join(f)+"\n"
    open(sf,"w",encoding="utf-8",errors="surrogateescape").write("".join(S))
    ok("etc/shadow: replaced root hash")

    # --- Recompression ---
    print(f"Recompressing SquashFS (xz, block {bsize})")
    newsq=os.path.join(work,"new_rootfs.sqsh")
    mksq_extra = []
    if not is_root:
        cdev = os.path.join(nr, "dev/console")
        if os.path.lexists(cdev):
            os.unlink(cdev)
        mksq_extra = ["-all-root", "-p", "/dev/console c 600 0 0 5 1"]
    run(["mksquashfs",nr,newsq,"-comp","xz","-b",str(bsize),"-noappend","-no-progress",*mksq_extra])
    nb=open(newsq,"rb").read()
    print(f"  Recompressed SquashFS: {len(nb)} B (factory {orig_len} B)")
    if mode == "pad512k":
        if len(nb) > orig_len:
            die(f"recompressed image larger than original (+{len(nb)-orig_len} B): "
                "will not fit in pad512k mode")
        pad = orig_len - len(nb)
        nb_final = nb + b"\x00"*pad
        ok(f"zero padding: {pad} B -> total SquashFS {len(nb_final)} B = factory")
    else:
        max_sqsh = ROOTFS_PART_SIZE - MIN_OVERLAY_MARGIN
        if len(nb) > max_sqsh:
            die(f"SquashFS {len(nb)} B exceeds safe limit {max_sqsh} B "
                f"(rootfs MTD={ROOTFS_PART_SIZE} B, overlay margin={MIN_OVERLAY_MARGIN} B)")
        pad = 0
        nb_final = nb
        sqsh_headroom = max_sqsh - len(nb_final)
        ok(f"fits under 10 MiB SquashFS ceiling (headroom before fixed rootfs_data @0xD00000: {sqsh_headroom/1048576:.2f} MiB; /overlay stays 3 MiB)")

    # --- Reassembly: kernel UNCHANGED, external sizes and CRCs updated ---
    out = bytearray(outer_hdr + kernel + nb_final)
    if mode == "pad512k":
        if len(out) != len(data):
            die(f"final size {len(out)} != original {len(data)}")
    else:
        out[0x0c:0x10] = struct.pack(">I", len(out) - HDR)
        out[0x28:0x2c] = struct.pack(">I", len(out))
    # Required order: compute dcrc first (covers data from 0x40), then hcrc
    # (covers 64-byte header including updated sizes and new dcrc).
    out[0x18:0x1c] = struct.pack(">I", tenda_crc(bytes(out[HDR:])))
    out[0x04:0x08] = struct.pack(">I", tenda_hcrc(bytes(out[:HDR])))
    os.umask(old_umask)
    open(dst,"wb").write(bytes(out))
    uid,gid=os.environ.get("SUDO_UID"),os.environ.get("SUDO_GID")
    if uid and gid: os.chown(dst,int(uid),int(gid))
    print(f"Output: {dst} ({len(out)} bytes, {len(out)/1048576:.2f} MiB)")

    # --- Post-build verification ---
    print("Verifying output firmware")
    c=open(dst,"rb").read()
    # Header identical to factory EXCEPT CRCs (0x04, 0x18) and sizes (0x0c, 0x28 in b256 mode)
    hdr_unchanged = (
        c[0x00:0x04]==data[0x00:0x04]
        and c[0x08:0x0c]==data[0x08:0x0c]
        and c[0x10:0x18]==data[0x10:0x18]
        and c[0x1c:0x28]==data[0x1c:0x28]
        and c[0x2c:0x40]==data[0x2c:0x40]
    )
    if not hdr_unchanged:
        die("external header modified outside CRC/size fields")
    if mode == "pad512k" and (c[0x0c:0x10] != data[0x0c:0x10] or c[0x28:0x2c] != data[0x28:0x2c]):
        die("size fields modified in pad512k mode")
    ok("external header matches factory outside expected CRC/size fields")
    if be(c,0x18)==tenda_crc(c[HDR:]): ok(f"dcrc @0x18 verified: {be(c,0x18):08x}")
    else: die("dcrc @0x18 mismatch")
    if be(c,0x04)==tenda_hcrc(c[:HDR]): ok(f"hcrc @0x04 verified: {be(c,0x04):08x}")
    else: die("hcrc @0x04 mismatch")
    if c[HDR:KERN_END]==data[HDR:KERN_END]: ok("kernel block 0x40..0x200040 IDENTICAL to factory")
    else: die("kernel block modified")
    if mode == "pad512k":
        if len(c)==len(data): ok(f"total size identical: {len(c)} B")
    else:
        ok(f"total size: {len(c)} B (delta {len(c)-len(data):+d} B vs factory, no padding)")
    if be(c,0x0C)==len(c)-HDR and be(c,0x28)==len(c): ok("ih_size/0x28 fields consistent")
    else: die("ih_size/0x28 fields inconsistent")
    if c[KERN_END:KERN_END+4]==SQSH_MAGIC: ok("SquashFS present @0x200040")
    # Re-read generated SquashFS
    vp=os.path.join(work,"verify.sqsh"); open(vp,"wb").write(c[KERN_END:KERN_END+len(nb)])
    listing=subprocess.run(["unsquashfs","-lln",vp],capture_output=True,text=True,check=True).stdout
    if "squashfs-root/etc/rc.d/S50telnet" in listing or "/etc/rc.d/S50telnet" in listing:
        ok("unsquashfs -lln @0x200040: etc/rc.d/S50telnet present")
    else: die("S50telnet missing from SquashFS listing")
    ll_lines = [l for l in listing.splitlines() if l.strip() and not l.startswith("Parallel")]
    non_root = [l for l in ll_lines if len(l.split()) >= 2 and l.split()[1] != "0/0"]
    if non_root:
        die(f"non-0/0 inodes detected ({len(non_root)}): {non_root[0]}")
    if not any("crw------- 0/0" in l and "5,  1" in l and l.endswith("dev/console") for l in ll_lines):
        die("device node dev/console (crw------- 0/0 5, 1) missing or invalid")
    ok("all inodes owned by 0/0 and /dev/console (5,1) preserved")
    vr=os.path.join(work,"verify_root")
    run_unsquashfs(["unsquashfs", *unsq_flags, "-d", vr, vp], is_root)
    diff=subprocess.run(["diff","-rq",os.path.join(work,"orig_root"),vr],
                        capture_output=True,text=True).stdout
    print("Rootfs diff (factory -> patched):")
    print("  "+ (diff.strip().replace("\n","\n  ") or "(none)"))
    markers=["etc/init.d/telnet","etc/shadow","S50telnet"]
    # diff cannot compare device nodes: ignore "is a character special file/device"
    unexp=[l for l in diff.splitlines() if l.strip()
           and not any(m in l for m in markers)
           and "special file" not in l
           and "special device" not in l]
    if unexp: die("unexpected diff:\n"+"\n".join(unexp))
    ok("only etc/init.d/telnet, etc/shadow, and etc/rc.d/S50telnet differ")
    if "\nSTART=50" in "\n"+open(os.path.join(vr,"etc/init.d/telnet"),errors="surrogateescape").read():
        ok("START=50 active in output")
    if os.readlink(os.path.join(vr,"etc/rc.d/S50telnet"))=="../init.d/telnet":
        ok("S50telnet symlink valid")
    rl=next(l for l in open(os.path.join(vr,"etc/shadow"),errors="surrogateescape").read().splitlines() if l.startswith("root:"))
    if rl.split(":")[1]==h: ok("root ($1$ MD5-crypt) hash present in shadow")
    else: die("incorrect root hash")

    shutil.rmtree(work)
    print("\n== Summary ==")
    print(f"  Output         : {dst}")
    print(f"  Mode           : {mode} (SquashFS block {bsize})")
    print(f"  Size           : {len(out)} B ({len(out)/1048576:.2f} MiB, delta {len(out)-len(data):+d} B)")
    print(f"  Outer header   : Tenda CRC 0xebb480e0 + sizes consistent")
    print(f"  Kernel         : unchanged, internal CRC32 valid")
    print(f"  SquashFS       : {len(nb)} B payload + {pad} B zero padding")
    print(f"  Rootfs edits   : telnet START=50, S50telnet, root shadow hash")

if __name__=="__main__":
    main()
