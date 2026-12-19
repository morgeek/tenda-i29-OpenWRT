#!/usr/bin/env python3
"""
Alternative clean firmware generator & static footprint analyzer for Tenda i29 V1.0.

Keeps the factory MIPS UGW 4.9.206 kernel + Intel Wave Wi-Fi 6 + PPA hardware
offload invariants 100% intact, purges Tenda telemetry/GoAhead/ATE bloat from
SquashFS (/rom), embeds Core Pro (Dropbear, dnsmasq, iperf3, https-dns-proxy),
LuCI + Material theme + luci-app-i29-pro (/cgi-bin/metrics), and produces an
upload-ready Tenda wrapped image (`0x40` header, poly `0xebb480e0`, `-b 262144`).

Modes:
  --analyze IN.bin        Static dry-run analysis (runs on macOS via PySquashfsImage)
  --build IN.bin OUT.bin  Full SquashFS rebuild (requires unsquashfs + mksquashfs)
"""
import argparse
try:
    import crypt
except ImportError:
    crypt = None
import glob
import hashlib
import os
import re
import secrets
import shutil
import string
import struct
import subprocess
import sys
import tarfile
import tempfile
import zlib

HDR = 0x40
KERN_END = 0x200040
UIMAGE_MAGIC = 0x27051956
SQSH_MAGIC = b"hsqs"
ORDER_PATTERN = bytes.fromhex("0200000001064010")
TENDA_POLY = 0xebb480e0
ROOTFS_PART_SIZE = 12 * 1024 * 1024
# Stock kernel mtdsplit puts rootfs_data at a FIXED rootfs+0xA00000 (3 MiB), independent of SquashFS size
# (docs/FLASH_LAYOUT_AND_UBOOT_NOTES.md section 5.1) -> hard SquashFS ceiling = 0xA00000 (10 MiB).
MIN_OVERLAY_MARGIN = 2 * 1024 * 1024

PURGE_PATHS = [
    "usr/sbin/httpd",
    "etc/init.d/httpd",
    "etc/rc.d/S98httpd",
    "www/web",
    "bin/ucloud",
    "etc/init.d/ucloud",
    "etc/rc.d/S98ucloud",
    "usr/bin/ucloud_ctl",
    "etc/init.d/ucloud_ctl",
    "etc/rc.d/S90ucloud_ctl",
    "etc/init.d/time_check_ucloud",
    "etc/rc.d/S100time_check_ucloud",
    "bin/uhttpd_ap",
    "etc/init.d/uhttpd_ap",
    "etc/rc.d/S120uhttpd_ap",
    "bin/apmng_svr",
    "etc/init.d/apmng_svr",
    "etc/rc.d/S98apmng_svr",
    "bin/ssdpd",
    "etc/init.d/ssdpd",
    "etc/rc.d/S91ssdpd",
    "bin/ntdd",
    "etc/init.d/ntdd",
    "etc/rc.d/S92ntdd",
    "bin/type_identify",
    "etc/init.d/type_identify",
    "etc/rc.d/S97type_identify",
    "etc/init.d/openlldpd",
    "etc/rc.d/S90openlldpd",
    "usr/bin/led_ctl",
    "etc/init.d/led_ctl",
    "etc/rc.d/S92led_ctl",
    # Keep bin/msgd & bin/msgagent (local pub/sub IPC bus required by steerd)
    "etc/init.d/time_check_wifi_cfg",
    "etc/rc.d/S135time_check_wifi_cfg",
    "etc/crontabs/root_tmp",
    "bin/ate",
]

REQUIRED_INVARIANTS = [
    "lib/modules/4.9.206/mtlk.ko",
    "lib/modules/4.9.206/ppa_api.ko",
    "usr/sbin/read_img",
    "usr/lib/libsafec-3.3.so.3",
    "sbin/limitTemperature.sh",
    "etc/sh/ap_watchdog.sh",
    "bin/steerd",
    "bin/msgd",
    "bin/msgagent",
    "usr/bin/switch_cli",
    "sbin/ubusd",
    "usr/sbin/hostapd",
    "etc/uci-defaults/13_fix_group_user",
    "etc/passwd",
]

REQUIRED_PASSWD_USERS = ("dnsmasq",)

LANDING_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
<meta http-equiv="refresh" content="0; URL=pro/">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tenda i29 Pro</title>
</head>
<body>
<p><a href="pro/">i29 Pro console</a> &middot; <a href="cgi-bin/luci/">LuCI</a></p>
</body>
</html>
"""

_TBL = []
for _b in range(256):
    _c = _b
    for _ in range(8):
        _c = (_c >> 1) ^ TENDA_POLY if _c & 1 else _c >> 1
    _TBL.append(_c & 0xFFFFFFFF)


def tenda_crc(buf):
    c = 0xFFFFFFFF
    for ch in buf:
        c = _TBL[(c ^ ch) & 0xFF] ^ (c >> 8)
        c &= 0xFFFFFFFF
    return c ^ 0xFFFFFFFF


def tenda_hcrc(hdr64):
    h = bytearray(hdr64[:HDR])
    h[0x04:0x08] = b"\0\0\0\0"
    return tenda_crc(bytes(h))


def be32(b, o):
    return struct.unpack_from(">I", b, o)[0]


def verify_input_firmware(raw):
    if len(raw) < KERN_END + 1024:
        sys.exit(f"ERR: input too small ({len(raw)} bytes)")
    if be32(raw, 0) != UIMAGE_MAGIC or be32(raw, 0x40) != UIMAGE_MAGIC:
        sys.exit("ERR: invalid external or internal uImage magic")
    if raw[0x20:0x28] != ORDER_PATTERN:
        sys.exit(f"ERR: unexpected signature @0x20: {raw[0x20:0x28].hex()}")
    if tenda_crc(raw[HDR:]) != be32(raw, 0x18) or tenda_hcrc(raw[:HDR]) != be32(raw, 0x04):
        sys.exit("ERR: input Tenda CRC mismatch")
    if raw[KERN_END:KERN_END + 4] != SQSH_MAGIC:
        sys.exit("ERR: missing SquashFS magic @0x200040")


def safe_ipk_members(tf, label):
    """Validate an .ipk data.tar member list: no absolute paths or '..' components, and no
    hard links leaving the archive root. Same behaviour on every Python version (3.14 changes
    the extractall() default filter; Debian bookworm's 3.11.2 has no filter argument)."""
    members = tf.getmembers()
    for m in members:
        parts = m.name.replace("\\", "/").split("/")
        if m.name.startswith("/") or ".." in parts:
            sys.exit(f"ERR: unsafe path in {label}: {m.name}")
        if m.islnk() and (m.linkname.startswith("/") or ".." in m.linkname.split("/")):
            sys.exit(f"ERR: unsafe hard link in {label}: {m.name} -> {m.linkname}")
        if not (m.isfile() or m.isdir() or m.issym() or m.islnk()):
            sys.exit(f"ERR: unexpected member type in {label}: {m.name}")
    return members


def _inside(root, path):
    root = os.path.realpath(root)
    path = os.path.realpath(path)
    return path == root or path.startswith(root + os.sep)


def extract_ipk_data(ipk, dest):
    """Extract an .ipk data tar into the rootfs member by member, refusing anything that would
    land outside `dest`: a path whose real location (following symlinks already extracted,
    e.g. `a -> /` then `a/etc/x`) escapes the rootfs, or a symlink whose target escapes it.
    Absolute link targets are resolved relative to the rootfs, as on the router."""
    with tarfile.open(ipk, "r:*") as tf:
        with tarfile.open(fileobj=tf.extractfile("./data.tar.gz"), mode="r:gz") as dtf:
            label = os.path.basename(ipk)
            for m in safe_ipk_members(dtf, label):
                target = os.path.join(dest, m.name)
                if not _inside(dest, os.path.dirname(target) or dest):
                    sys.exit(f"ERR: {label}: {m.name} would be written outside the rootfs")
                if m.issym():
                    base = dest if m.linkname.startswith("/") else os.path.dirname(target)
                    resolved = os.path.normpath(os.path.join(base, m.linkname.lstrip("/")))
                    if not (resolved == os.path.normpath(dest) or
                            resolved.startswith(os.path.normpath(dest) + os.sep)):
                        sys.exit(f"ERR: {label}: symlink {m.name} -> {m.linkname} escapes the rootfs")
                if hasattr(tarfile, "fully_trusted_filter"):
                    # Members checked above; keep modes/owners/symlinks exactly as packaged.
                    dtf.extract(m, dest, filter="fully_trusted")
                else:
                    dtf.extract(m, dest)


def inject_rc_local_hook(rc_txt, hook):
    """Insert `hook` (which ends with its own `exit 0`) in place of the FINAL top-level
    `exit 0` line only; earlier `exit 0` inside conditionals must stay untouched."""
    matches = list(re.finditer(r"(?m)^exit 0[ \t]*$", rc_txt))
    if not matches:
        return rc_txt.rstrip() + "\n" + hook + "\n"
    last = matches[-1]
    return rc_txt[:last.start()] + hook + rc_txt[last.end():]


def collect_repo_payload(repo_root):
    # packages/optional/ (dnsmasq, iperf3, encrypted DNS) is left out of the Path A overlay install to save
    # flash space, but the all-in-one image has room for it, so Path C keeps it.
    ipks = sorted(glob.glob(f"{repo_root}/packages/*.ipk") + glob.glob(f"{repo_root}/packages/luci/*.ipk")
                  + glob.glob(f"{repo_root}/packages/optional/*.ipk"))
    i29_files = sorted(
        p for p in glob.glob(f"{repo_root}/luci-app-i29-pro/**/*", recursive=True)
        if os.path.isfile(p) and not os.path.basename(p).startswith("._") and not p.endswith(".map")
    )
    hg = os.path.join(repo_root, "tools", "i29-health-guard.sh")
    if not ipks:
        sys.exit(f"ERR: no .ipk files found under {repo_root}/packages/")
    return ipks, i29_files, hg


def analyze(in_path, repo_root):
    from PySquashfsImage import SquashFsImage

    raw = open(in_path, "rb").read()
    verify_input_firmware(raw)
    ipks, i29_files, hg = collect_repo_payload(repo_root)

    img = SquashFsImage.from_file(in_path, offset=KERN_END)
    orig_files = {}

    def walk(node):
        for it in node.iterdir():
            rel = it.path.lstrip("/")
            if it.is_dir:
                walk(it)
            else:
                orig_files[rel] = it.size if it.is_file else 0
                if rel == "etc/passwd" and it.is_file:
                    orig_files["_passwd_txt"] = it.read_bytes().decode("utf-8", errors="replace")

    walk(img.root)
    img.close()

    # Check invariants
    missing_inv = [p for p in REQUIRED_INVARIANTS if p not in orig_files]
    passwd_txt = orig_files.get("_passwd_txt", "")
    missing_usr = [u for u in REQUIRED_PASSWD_USERS if f"{u}:" not in passwd_txt]
    if missing_inv or missing_usr:
        sys.exit(f"ERR: invariant check failed! files={missing_inv} users={missing_usr}")

    # Measure purged uncompressed bytes
    purged_count = 0
    purged_bytes = 0
    for rel, sz in orig_files.items():
        if rel.startswith("_"):
            continue
        for p in PURGE_PATHS:
            if rel == p or rel.startswith(p.rstrip("/") + "/"):
                purged_count += 1
                purged_bytes += sz
                break

    # Measure added uncompressed bytes from IPKs + luci-app-i29-pro
    added_files = 0
    added_bytes = 0
    ipk_compressed = 0
    for ipk in ipks:
        ipk_compressed += os.path.getsize(ipk)
        with tarfile.open(ipk, "r:*") as tf:
            dtf = tarfile.open(fileobj=tf.extractfile("./data.tar.gz"), mode="r:gz")
            for m in dtf.getmembers():
                if m.isfile():
                    added_files += 1
                    added_bytes += m.size
    for f in i29_files + ([hg] if os.path.isfile(hg) else []):
        added_files += 1
        added_bytes += os.path.getsize(f)

    orig_sqsh = len(raw) - KERN_END
    # Empirical XZ ratio ~0.35 on web/bin/scripts; conservative estimate
    est_saved_xz = int(purged_bytes * 0.35)
    est_added_xz = int(added_bytes * 0.42)
    est_sqsh = orig_sqsh - est_saved_xz + est_added_xz
    est_sqsh_headroom = ROOTFS_PART_SIZE - MIN_OVERLAY_MARGIN - est_sqsh

    print(f"=== Static Pro Firmware Analysis ({os.path.basename(in_path)}) ===")
    print(f"  Input total size      : {len(raw):,} B (SquashFS: {orig_sqsh:,} B)")
    print(f"  Invariants check      : PASS ({len(REQUIRED_INVARIANTS)} critical files + users {REQUIRED_PASSWD_USERS})")
    print(f"  Purgeable bloatware   : {purged_count} files, {purged_bytes:,} B uncompressed (~{purged_bytes/1024:.1f} KiB)")
    print(f"  Embedded Pro+LuCI     : {len(ipks)} .ipks ({ipk_compressed:,} B) + {len(i29_files)} i29-pro files = {added_bytes:,} B uncompressed")
    print(f"  Net uncompressed delta: {added_bytes - purged_bytes:+,} B")
    print(f"  Est. SquashFS XZ      : ~{est_sqsh:,} B ({est_sqsh/1024/1024:.2f} MiB)")
    print(f"  Est. SquashFS headroom: ~{est_sqsh_headroom:,} B ({est_sqsh_headroom/1024/1024:.2f} MiB before fixed rootfs_data @0xD00000; /overlay = 3 MiB)")
    print("\nNote: full .bin image packing requires Linux `unsquashfs` + `mksquashfs` (run `--build IN.bin OUT.bin`).")


def assert_elf32_be_no_mips16(path):
    pb = open(path, "rb").read()
    assert len(pb) >= 40 and pb[:4] == b"\x7fELF", f"Not ELF: {path}"
    assert pb[4] == 1 and pb[5] == 2, f"Not ELF32-BE: {path}"
    assert struct.unpack_from(">H", pb, 18)[0] == 8, f"Not EM_MIPS: {path}"
    assert (struct.unpack_from(">I", pb, 36)[0] & 0x04000000) == 0, f"MIPS16 bit set: {path}"
    return pb


MD5_CRYPT_SALT_ALPHABET = string.ascii_letters + string.digits + "./"


def md5_crypt_pw(pw):
    # Target musl crypt() only supports DES and $1$ (MD5-crypt), see VERIFIED_FACTS.md.
    # The salt MUST be random: a salt derived from the password is deterministic and
    # leaks bits of it, letting an attacker holding the image pre-filter guesses cheaply.
    salt = "".join(secrets.choice(MD5_CRYPT_SALT_ALPHABET) for _ in range(8))
    if crypt is not None:
        out = crypt.crypt(pw, f"$1${salt}$")
    else:
        # Python >= 3.13 has no `crypt`: feed the password on stdin, never in argv (`ps`).
        out = subprocess.run(
            ["openssl", "passwd", "-1", "-salt", salt, "-stdin"],
            input=pw + "\n", capture_output=True, text=True, check=True,
        ).stdout.strip()
    if not out or not out.startswith(f"$1${salt}$"):
        sys.exit("ERR: unexpected MD5-crypt hash format")
    return out


def normalize_rootfs_metadata(rootfs):
    fixed_mtime = 1700000000
    for current, dirs, files in os.walk(rootfs):
        os.utime(current, (fixed_mtime, fixed_mtime), follow_symlinks=False)
        for name in dirs:
            path = os.path.join(current, name)
            os.utime(path, (fixed_mtime, fixed_mtime), follow_symlinks=False)
        for name in files:
            path = os.path.join(current, name)
            os.utime(path, (fixed_mtime, fixed_mtime), follow_symlinks=False)


def squashfs_reproducible_args():
    base = ["-all-root", "-noappend", "-processors", "1"]
    try:
        out = subprocess.run(["mksquashfs", "-version"], capture_output=True, text=True, check=False)
        text = (out.stdout + out.stderr).lower()
        match = re.search(r"version\s+([0-9]+)\.([0-9]+)", text)
        if match and (int(match.group(1)), int(match.group(2))) >= (4, 5):
            base += ["-mkfs-time", "1700000000", "-all-time", "1700000000"]
    except OSError:
        pass
    return base


def resolve_i29prod_binary(repo_root, i29prod_bin=None, without_i29prod=False):
    if without_i29prod:
        if i29prod_bin:
            sys.exit("ERR: --i29prod-bin and --without-i29prod cannot be used together")
        return None

    prod_src = i29prod_bin
    if prod_src:
        if not os.path.isfile(prod_src):
            sys.exit(f"ERR: i29prod binary not found: {prod_src}")
    else:
        for cand in ("src/i29prod/i29prod", "bin/i29prod"):
            cp = os.path.join(repo_root, cand)
            if os.path.isfile(cp):
                prod_src = cp
                break

    if not prod_src:
        sys.exit("ERR: no i29prod binary found; build it or pass --i29prod-bin, or explicitly pass --without-i29prod")

    assert_elf32_be_no_mips16(prod_src)
    return prod_src


def build(in_path, out_path, repo_root, root_pw, keep_telnet=False, i29prod_bin=None,
          without_i29prod=False):
    prod_src = resolve_i29prod_binary(repo_root, i29prod_bin, without_i29prod)

    for tool in ("unsquashfs", "mksquashfs"):
        if not shutil.which(tool):
            sys.exit(f"ERR: `{tool}` not found in PATH. Run `--build` on Linux (or Docker/multipass) with squashfs-tools.")

    raw = open(in_path, "rb").read()
    verify_input_firmware(raw)
    ipks, i29_files, hg = collect_repo_payload(repo_root)

    with tempfile.TemporaryDirectory(prefix="i29_pro_build_") as td:
        sq_in = os.path.join(td, "orig.sqsh")
        sq_out = os.path.join(td, "pro.sqsh")
        rootfs = os.path.join(td, "rootfs")
        open(sq_in, "wb").write(raw[KERN_END:])

        subprocess.run(["unsquashfs", "-no-xattrs", "-d", rootfs, sq_in], check=True)

        # 1. Purge Tenda bloat
        for p in PURGE_PATHS:
            target = os.path.join(rootfs, p)
            if os.path.lexists(target):
                if os.path.isdir(target) and not os.path.islink(target):
                    shutil.rmtree(target)
                else:
                    os.unlink(target)

        cron_root = os.path.join(rootfs, "etc/crontabs/root")
        if os.path.isfile(cron_root):
            drop_cron = (
                "check_ucloud_process.sh",
                "check_openlldp_process.sh",
                "check_wifi_cfg_process.sh",
                "/etc/sh/schedulereboot",
                "/etc/sh/iw_scan.sh",
                "/usr/sbin/i29-health-guard.sh",
            )
            lines = [
                l for l in open(cron_root).read().splitlines()
                if not any(d in l for d in drop_cron)
            ]
            lines.append("*/5 * * * * /usr/sbin/i29-health-guard.sh")
            open(cron_root, "w").write("\n".join(lines) + "\n")

        iw_scan_sh = os.path.join(rootfs, "etc/sh/iw_scan.sh")
        if os.path.isfile(iw_scan_sh):
            open(iw_scan_sh, "w").write(
                "#!/bin/sh\n"
                "# Disabled by i29 Pro firmware build (prevents periodic vendor ACS passive scan)\n"
                "exit 0\n"
            )
            os.chmod(iw_scan_sh, 0o755)

        mac80211_sh = os.path.join(rootfs, "lib/netifd/wireless/mac80211.sh")
        if os.path.isfile(mac80211_sh):
            m_src = open(mac80211_sh, "r").read()
            had_sbf = "iw dev wlan0 iwlwav sBfMode 4" in m_src
            m_new, n_sub = re.subn(
                r"[ \t]*# td acs schedule start[\s\S]*?# td acs schedule stop",
                "\t\t\t\t# td acs schedule disabled by i29 Pro",
                m_src,
            )
            if n_sub:
                if had_sbf:
                    assert "iw dev wlan0 iwlwav sBfMode 4" in m_new, "sBfMode missing after mac80211.sh patch"
                open(mac80211_sh, "w").write(m_new)

        # 2. Extract IPKs into rootfs
        for ipk in ipks:
            extract_ipk_data(ipk, rootfs)

        # Create dropbear multi-call symlinks & assert modernized security binaries
        for lnk in ("usr/bin/dropbearkey", "usr/bin/dbclient", "usr/bin/ssh", "usr/bin/scp"):
            lp = os.path.join(rootfs, lnk)
            if not os.path.lexists(lp):
                os.symlink("/usr/sbin/dropbear", lp)
        os.makedirs(os.path.join(rootfs, "etc/dropbear"), mode=0o700, exist_ok=True)

        db_bin = os.path.join(rootfs, "usr/sbin/dropbear")
        assert os.path.isfile(db_bin), "Modernized dropbear binary missing from extracted IPKs"
        assert_elf32_be_no_mips16(db_bin)
        ustream_so = os.path.join(rootfs, "lib/libustream-ssl.so")
        assert os.path.isfile(ustream_so), "libustream-ssl.so missing from extracted IPKs"
        ustream_bytes = assert_elf32_be_no_mips16(ustream_so)
        assert b"TLS1-3-" in ustream_bytes, "libustream-ssl.so lacks MbedTLS 3.6.8 TLS 1.3 support"
        acme_bin = os.path.join(rootfs, "usr/sbin/i29acme")
        assert os.path.isfile(acme_bin), "i29acme binary missing from extracted IPKs"
        assert_elf32_be_no_mips16(acme_bin)

        # 3. Copy luci-app-i29-pro & health guard + kernel/firewall hardening
        src_base = os.path.join(repo_root, "luci-app-i29-pro")
        for f in i29_files:
            rel = os.path.relpath(f, src_base)
            dst = os.path.join(rootfs, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(f, dst)
        if os.path.isfile(hg):
            hg_dst = os.path.join(rootfs, "usr/sbin/i29-health-guard.sh")
            os.makedirs(os.path.dirname(hg_dst), exist_ok=True)
            shutil.copy2(hg, hg_dst)
            os.chmod(hg_dst, 0o755)
        ap_mod_sh = os.path.join(repo_root, "tools/tune_ap_modules.sh")
        if os.path.isfile(ap_mod_sh):
            ap_dst = os.path.join(rootfs, "usr/sbin/i29-tune-ap-modules.sh")
            os.makedirs(os.path.dirname(ap_dst), exist_ok=True)
            shutil.copy2(ap_mod_sh, ap_dst)
            os.chmod(ap_dst, 0o755)

        if prod_src:
            pdst = os.path.join(rootfs, "usr/sbin/i29prod")
            os.makedirs(os.path.dirname(pdst), exist_ok=True)
            shutil.copy2(prod_src, pdst)
            os.chmod(pdst, 0o755)

        pro_dir = os.path.join(rootfs, "www/pro")
        if os.path.isdir(pro_dir):
            tools_dir = os.path.dirname(os.path.abspath(__file__))
            if tools_dir not in sys.path:
                sys.path.insert(0, tools_dir)
            from minify_pro import minify_dir
            minify_dir(pro_dir, pro_dir, use_esbuild=True)
            assert os.path.isfile(os.path.join(pro_dir, "sw.js")), "www/pro/sw.js missing"
            for fn in os.listdir(pro_dir):
                fp = os.path.join(pro_dir, fn)
                if os.path.isfile(fp):
                    os.chmod(fp, 0o644)

        for exec_rel in (
            "usr/libexec/i29-rdns.sh",
            "usr/libexec/i29-cfgexport",
            "usr/libexec/rpcd/i29pro",
            "www/cgi-bin/metrics",
            "www/cgi-bin/status.json",
            "www/cgi-bin/fw-upload",
            "etc/init.d/i29prod",
            "etc/init.d/i29-rollback",
            "etc/init.d/i29-https-guard",
            "etc/uci-defaults/99-i29-pro-init",
            "etc/rc.button/reset",
            "usr/sbin/i29prod",
            "usr/sbin/i29acme",
            "usr/sbin/dropbear",
            "usr/sbin/uhttpd",
        ):
            ep = os.path.join(rootfs, exec_rel)
            if os.path.isfile(ep):
                os.chmod(ep, 0o755)

        # Landing page: `/` goes to the /pro/ console (luci-base's index.html only points to LuCI,
        # and the vendor www/web UI is purged). Static, no script: CSP-clean.
        with open(os.path.join(rootfs, "www/index.html"), "w") as lf:
            lf.write(LANDING_HTML)
        os.chmod(os.path.join(rootfs, "www/index.html"), 0o644)

        # Pre-bake safe EU/FR hardware defaults (user-overridable on /overlay via /pro/)
        tx_def = os.path.join(rootfs, "etc/i29pro_txlimit")
        if not os.path.isfile(tx_def):
            open(tx_def, "w").write("tx24=20\ntx5=23\n")
            os.chmod(tx_def, 0o644)
        cpu_def = os.path.join(rootfs, "etc/i29pro_cpu.profile")
        if not os.path.isfile(cpu_def):
            open(cpu_def, "w").write("balanced\n")
            os.chmod(cpu_def, 0o644)

        sysctl_dir = os.path.join(rootfs, "etc/sysctl.d")
        os.makedirs(sysctl_dir, exist_ok=True)
        open(os.path.join(sysctl_dir, "99-i29-pro.conf"), "w").write(
            "net.ipv4.tcp_syncookies = 1\n"
            "net.ipv4.conf.all.rp_filter = 2\n"
            "net.ipv4.conf.default.rp_filter = 2\n"
            "net.ipv4.conf.all.accept_redirects = 0\n"
            "net.ipv4.conf.default.accept_redirects = 0\n"
            "net.ipv4.conf.all.send_redirects = 0\n"
            "net.ipv4.conf.default.send_redirects = 0\n"
            "net.ipv4.conf.all.accept_source_route = 0\n"
            "net.ipv4.conf.default.accept_source_route = 0\n"
            "net.ipv4.icmp_echo_ignore_broadcasts = 1\n"
            "net.ipv4.tcp_rfc1337 = 1\n"
            "net.core.rmem_max = 524288\n"
            "net.core.wmem_max = 524288\n"
            "net.ipv4.tcp_rmem = 4096 87380 524288\n"
            "net.ipv4.tcp_wmem = 4096 16384 524288\n"
            "net.core.rps_sock_flow_entries = 1024\n"
        )

        fw_user = os.path.join(rootfs, "etc/firewall.user")
        fw_txt = open(fw_user).read() if os.path.isfile(fw_user) else ""
        if "# BEGIN i29-pro-ratelimit" not in fw_txt:
            if fw_txt and not fw_txt.endswith("\n"):
                fw_txt += "\n"
            fw_txt += (
                "# BEGIN i29-pro-ratelimit\n"
                "iptables -N i29_ratelimit 2>/dev/null || true\n"
                "iptables -F i29_ratelimit\n"
                "iptables -L input_rule -n 2>/dev/null | grep -q 'i29_ratelimit' || iptables -I input_rule 1 -j i29_ratelimit\n"
                "iptables -A i29_ratelimit -i lo -j RETURN\n"
                "# At boot the firewall starts before the network and this file is not run again: br-lan may not exist yet\n"
                "if [ -d /sys/class/net/br-lan ] || [ \"$(uci -q get network.lan.type)\" = \"bridge\" ]; then I29_LAN_BR=1; else I29_LAN_BR=0; fi\n"
                # SSH only from the LAN bridge (not WAN in router mode, not guest SSIDs). Done in the
                # firewall rather than dropbear `Interface lan`, which only starts on a netifd ifup event.
                "[ \"$I29_LAN_BR\" = \"1\" ] && iptables -A i29_ratelimit -p tcp --dport 22 ! -i br-lan -m comment --comment \"i29_ssh_lan_only\" -j DROP\n"
                "iptables -A i29_ratelimit -p tcp --dport 22 -m conntrack --ctstate NEW -m limit --limit 6/minute --limit-burst 10 -j RETURN\n"
                "iptables -A i29_ratelimit -p tcp --dport 22 -m conntrack --ctstate NEW -m comment --comment \"i29_ssh_rl\" -j DROP\n"
                "[ \"$I29_LAN_BR\" = \"1\" ] && iptables -A i29_ratelimit -p tcp -m multiport --dports 80,443 ! -i br-lan -m conntrack --ctstate NEW -m comment --comment \"i29_web_lan_only\" -j DROP\n"
                "iptables -A i29_ratelimit -p tcp -m multiport --dports 80,443 -m conntrack --ctstate NEW -m limit --limit 30/second --limit-burst 60 -j RETURN\n"
                "iptables -A i29_ratelimit -p tcp -m multiport --dports 80,443 -m conntrack --ctstate NEW -m comment --comment \"i29_web_rl\" -j DROP\n"
                "# END i29-pro-ratelimit\n"
            )
            open(fw_user, "w").write(fw_txt)

        # 4. Pre-configure root password, ubus symlink + hw-only hook in rc.local, rpcd/uhttpd/luci configs, and init symlinks
        sh_path = os.path.join(rootfs, "etc/shadow")
        sh_lines = open(sh_path).read().splitlines()
        new_hash = md5_crypt_pw(root_pw)
        replaced_root = False
        for i, sl in enumerate(sh_lines):
            if sl.startswith("root:"):
                sh_lines[i] = f"root:{new_hash}:18261:0:99999:7:::"
                replaced_root = True
                break
        if not replaced_root:
            sh_lines.insert(0, f"root:{new_hash}:18261:0:99999:7:::")
        open(sh_path, "w").write("\n".join(sh_lines) + "\n")

        rc_local = os.path.join(rootfs, "etc/rc.local")
        rc_txt = open(rc_local).read() if os.path.isfile(rc_local) else "#!/bin/sh\nexit 0\n"
        rps_hook = (
            "[ -e /var/run/ubus.sock ] || ln -sf /var/run/ubus/ubus.sock /var/run/ubus.sock\n"
            "[ -s /etc/i29pro_metrics.token ] || { umask 077; dd if=/dev/urandom bs=32 count=1 2>/dev/null | md5sum | cut -d' ' -f1 > /etc/i29pro_metrics.token; chmod 600 /etc/i29pro_metrics.token; }\n"
            "for _if in eth1 eth0_4 wlan2.1 wlan0.1; do\n"
            "  [ -f \"/sys/class/net/$_if/queues/rx-0/rps_cpus\" ] && echo 2 > \"/sys/class/net/$_if/queues/rx-0/rps_cpus\" 2>/dev/null || true\n"
            "  [ -f \"/sys/class/net/$_if/queues/rx-0/rps_flow_cnt\" ] && echo 256 > \"/sys/class/net/$_if/queues/rx-0/rps_flow_cnt\" 2>/dev/null || true\n"
            "done\n"
            "[ -x /usr/sbin/i29-health-guard.sh ] && { /usr/sbin/i29-health-guard.sh --hw-only >/dev/null 2>&1 || true; (sleep 15; /usr/sbin/i29-health-guard.sh --hw-only >/dev/null 2>&1 || true) & }\n"
            "exit 0"
        )
        if "/var/run/ubus.sock" not in rc_txt:
            rc_txt = inject_rc_local_hook(rc_txt, rps_hook)
            open(rc_local, "w").write(rc_txt)

        hp_dir = os.path.join(rootfs, "etc/hotplug.d/net")
        os.makedirs(hp_dir, exist_ok=True)
        hp_path = os.path.join(hp_dir, "99-i29-rps")
        with open(hp_path, "w") as hf:
            hf.write(
                "#!/bin/sh\n"
                '[ "$ACTION" = "add" ] || exit 0\n'
                'case "$INTERFACE" in\n'
                "  eth1|eth0_4|wlan2.1|wlan0.1)\n"
                '    [ -f "/sys/class/net/$INTERFACE/queues/rx-0/rps_cpus" ] && echo 2 > "/sys/class/net/$INTERFACE/queues/rx-0/rps_cpus" 2>/dev/null || true\n'
                '    [ -f "/sys/class/net/$INTERFACE/queues/rx-0/rps_flow_cnt" ] && echo 256 > "/sys/class/net/$INTERFACE/queues/rx-0/rps_flow_cnt" 2>/dev/null || true\n'
                '    [ -x /usr/sbin/i29-health-guard.sh ] && /usr/sbin/i29-health-guard.sh --hw-only >/dev/null 2>&1 || true\n'
                "    ;;\n"
                "  wlan0|wlan2)\n"
                '    [ -x /usr/sbin/i29-health-guard.sh ] && /usr/sbin/i29-health-guard.sh --hw-only >/dev/null 2>&1 || true\n'
                "    ;;\n"
                "esac\n"
            )
        os.chmod(hp_path, 0o755)

        # Disable dnsmasq & https-dns-proxy by default (safe in AP mode)
        for s_link in glob.glob(os.path.join(rootfs, "etc/rc.d/S*dnsmasq")) + glob.glob(os.path.join(rootfs, "etc/rc.d/S*https-dns-proxy")):
            os.unlink(s_link)

        # Enable i29-rollback, dropbear, rpcd, uhttpd in rc.d
        rcd = os.path.join(rootfs, "etc/rc.d")
        rcd_links = [("S09i29-rollback", "../init.d/i29-rollback"), ("S12rpcd", "../init.d/rpcd"), ("S19dropbear", "../init.d/dropbear"), ("S50uhttpd", "../init.d/uhttpd"), ("S96i29-https-guard", "../init.d/i29-https-guard")]
        if os.path.isfile(os.path.join(rootfs, "usr/sbin/i29prod")):
            rcd_links.append(("S60i29prod", "../init.d/i29prod"))
        for sname, target in rcd_links:
            sp = os.path.join(rcd, sname)
            if not os.path.lexists(sp):
                os.symlink(target, sp)
        if keep_telnet:
            tp = os.path.join(rcd, "S50telnet")
            if not os.path.lexists(tp):
                os.symlink("../init.d/telnet", tp)

        # Configure rpcd socket + uhttpd HTTPS redirect + ECDSA P-256 defaults
        rpcd_cfg = os.path.join(rootfs, "etc/config/rpcd")
        if os.path.isfile(rpcd_cfg):
            open(rpcd_cfg, "w").write(open(rpcd_cfg).read().replace("/var/run/ubus.sock", "/var/run/ubus/ubus.sock"))

        uhttpd_cfg = os.path.join(rootfs, "etc/config/uhttpd")
        if os.path.isfile(uhttpd_cfg):
            lines = []
            saw_key_type = False
            saw_ubus_prefix = False
            saw_ubus_sock = False
            for l in open(uhttpd_cfg).read().splitlines():
                if "redirect_https" in l and not l.lstrip().startswith("#"):
                    l = "\toption redirect_https\t1"
                elif "max_requests" in l and not l.lstrip().startswith("#"):
                    l = "\toption max_requests\t8"
                elif "http_keepalive" in l and not l.lstrip().startswith("#"):
                    l = "\toption http_keepalive\t30"
                elif "key_type" in l and not l.lstrip().startswith("#"):
                    l = "\toption key_type\tec"
                    saw_key_type = True
                elif "ubus_prefix" in l:
                    l = "\toption ubus_prefix\t/ubus"
                    saw_ubus_prefix = True
                elif "ubus_socket" in l:
                    l = "\toption ubus_socket\t/var/run/ubus/ubus.sock"
                    saw_ubus_sock = True
                lines.append(l)
            if not saw_ubus_prefix or not saw_ubus_sock:
                ins = []
                if not saw_ubus_prefix:
                    ins.append("\toption ubus_prefix\t/ubus")
                if not saw_ubus_sock:
                    ins.append("\toption ubus_socket\t/var/run/ubus/ubus.sock")
                placed = False
                for idx, ln in enumerate(lines):
                    if ln.strip().startswith("config uhttpd"):
                        lines = lines[:idx + 1] + ins + lines[idx + 1:]
                        placed = True
                        break
                if not placed:
                    lines.extend(ins)
            if not saw_key_type:
                lines.append("\toption key_type\tec")
                lines.append("\toption ec_curve\tP-256")
            open(uhttpd_cfg, "w").write("\n".join(lines) + "\n")

        luci_cfg = os.path.join(rootfs, "etc/config/luci")
        if os.path.isfile(luci_cfg):
            ltxt = open(luci_cfg).read()
            ltxt = re.sub(r"(option\s+mediaurlbase\s+)\S+", r"\1/luci-static/material", ltxt)
            if "option Material" not in ltxt:
                ltxt = re.sub(
                    r"(config internal themes\s*\n)",
                    r"\1\toption Material '/luci-static/material'\n",
                    ltxt,
                    count=1,
                )
            open(luci_cfg, "w").write(ltxt)

        # 5. Assert all invariants survive purge + overlay
        for inv in REQUIRED_INVARIANTS:
            assert os.path.lexists(os.path.join(rootfs, inv)), f"Invariant lost: {inv}"
        p_txt = open(os.path.join(rootfs, "etc/passwd")).read()
        for u in REQUIRED_PASSWD_USERS:
            assert f"{u}:" in p_txt, f"User lost from passwd: {u}"

        # 6. Pack SquashFS with factory parameters (-comp xz -b 262144)
        normalize_rootfs_metadata(rootfs)
        subprocess.run(
            ["mksquashfs", rootfs, sq_out, "-comp", "xz", "-b", "262144"]
            + squashfs_reproducible_args(),
            check=True,
        )
        sq_bytes = open(sq_out, "rb").read()
        assert len(sq_bytes) <= ROOTFS_PART_SIZE - MIN_OVERLAY_MARGIN, (
            f"SquashFS too large ({len(sq_bytes)} B) for {ROOTFS_PART_SIZE - MIN_OVERLAY_MARGIN} B budget"
        )

        # 7. Assemble Tenda image with identical kernel + updated outer 0x40 header
        kernel_block = raw[HDR:KERN_END]
        payload = kernel_block + sq_bytes
        hdr = bytearray(raw[:HDR])
        total_len = HDR + len(payload)
        struct.pack_into(">I", hdr, 0x0C, len(payload))
        struct.pack_into(">I", hdr, 0x18, tenda_crc(payload))
        struct.pack_into(">I", hdr, 0x28, total_len)
        struct.pack_into(">I", hdr, 0x04, tenda_hcrc(hdr))

        out_bytes = bytes(hdr) + payload
        open(out_path, "wb").write(out_bytes)
        print(f"SUCCESS: wrote {out_path} ({len(out_bytes):,} B, SquashFS {len(sq_bytes):,} B, SquashFS headroom {ROOTFS_PART_SIZE - MIN_OVERLAY_MARGIN - len(sq_bytes):,} B (/overlay fixed 3 MiB), sha256={hashlib.sha256(out_bytes).hexdigest()})")


def main():
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description="Tenda i29 V1.0 Pro Firmware Analyzer & Builder")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--analyze", metavar="IN_BIN", help="Static analysis only (works on macOS)")
    mode.add_argument("--build", nargs=2, metavar=("IN_BIN", "OUT_BIN"), help="Build clean Pro .bin (Linux unsquashfs+mksquashfs)")
    ap.add_argument("--root-pw", default=os.environ.get("ROOT_PW", ""), help="Root password in built firmware (>= 12 chars; random 16-char generated if omitted)")
    ap.add_argument("--keep-telnet", action="store_true", help="Keep Telnet enabled in built firmware")
    prod_mode = ap.add_mutually_exclusive_group()
    prod_mode.add_argument("--i29prod-bin", default=None, help="Path to prebuilt MIPS32-BE i29prod binary")
    prod_mode.add_argument("--without-i29prod", action="store_true", help="Explicitly build without the i29prod daemon")
    args = ap.parse_args()

    if args.analyze:
        analyze(args.analyze, repo_root)
    else:
        pw = (args.root_pw or "").strip()
        if pw:
            if len(pw) < 12 or any(c in pw for c in "\r\n\0'"):
                sys.exit("ERR: --root-pw / ROOT_PW must be at least 12 characters with no quotes or control chars")
        else:
            alphabet = string.ascii_letters + string.digits
            pw = "".join(secrets.choice(alphabet) for _ in range(16))
            print(f"Generated one-time root password: {pw}")
        build(args.build[0], args.build[1], repo_root, pw, args.keep_telnet,
              args.i29prod_bin, args.without_i29prod)


if __name__ == "__main__":
    main()
