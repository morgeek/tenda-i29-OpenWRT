#!/usr/bin/env python3
"""Pure-Python OpenWrt .ipk & non-destructive upgrade bundle builder.

Builds:
  1. i29prod_<ver>_mips_mips32.ipk   (when --bin ELF is provided / exists)
  2. luci-app-i29-pro_<ver>_all.ipk  (with esbuild/Python-minified /www/pro/)
  3. i29-pro-upgrade-<ver>.tar.gz    (1-command non-destructive router updater)

No opkg/dpkg-deb binary is required; generated .ipk archives match OpenWrt
19.07.1 / tools/install_ipk.sh container layout (./debian-binary, ./data.tar.gz,
./control.tar.gz).
"""

import argparse
import io
import os
import re
import shutil
import struct
import sys
import gzip
import tarfile
import tempfile
from typing import Dict, List, Optional, Tuple

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import minify_pro  # noqa: E402


EXEC_PATHS = {
    "etc/init.d/i29prod",
    "etc/init.d/i29-rollback",
    "etc/init.d/i29-https-guard",
    "etc/uci-defaults/99-i29-pro-init",
    "etc/rc.button/reset",
    "usr/libexec/i29-rdns.sh",
    "usr/libexec/i29-cfgexport",
    "usr/libexec/rpcd/i29pro",
    "usr/sbin/i29prod",
    "usr/sbin/i29-mqttd",
    "etc/init.d/i29-mqttd",
    "usr/sbin/i29-health-guard.sh",
    "www/cgi-bin/metrics",
    "www/cgi-bin/status.json",
    "www/cgi-bin/fw-upload",
}


def detect_version(c_path: str) -> str:
    try:
        txt = open(c_path, "r", encoding="utf-8").read()
        m = re.search(r'#define\s+I29PROD_VERSION\s+"([^"]+)"', txt)
        if m:
            return m.group(1)
    except OSError:
        pass
    return "1.3.0"


def verify_mips32_be_elf(path: str) -> None:
    verify_mips32_be_elf_bytes(open(path, "rb").read(), path)


def verify_mips32_be_elf_bytes(data: bytes, path: str) -> None:
    if len(data) < 40 or data[:4] != b"\x7fELF":
        raise ValueError(f"{path}: not an ELF binary")
    if data[4] != 1 or data[5] != 2:
        raise ValueError(f"{path}: expected ELF32 big-endian (class={data[4]}, data={data[5]})")
    e_mach = struct.unpack_from(">H", data, 18)[0]
    e_flags = struct.unpack_from(">I", data, 36)[0]
    if e_mach != 8:
        raise ValueError(f"{path}: expected EM_MIPS (8), got {e_mach}")
    if e_flags & 0x04000000:
        raise ValueError(f"{path}: MIPS16 ASE bit is set in e_flags=0x{e_flags:08x}")


DEFAULT_SOURCE_DATE_EPOCH = 1735689600  # 2025-01-01T00:00:00Z


def verify_ca_bundle_pem(pem: bytes) -> None:
    """A CA bundle must be PEM certificates only: enough roots, balanced markers, no key material."""
    text = pem.decode("utf-8")  # raises on binary input; comments carry UTF-8 CA names
    begins = text.count("-----BEGIN CERTIFICATE-----")
    ends = text.count("-----END CERTIFICATE-----")
    if begins < 100 or begins != ends:
        raise ValueError(f"CA bundle looks wrong: {begins} BEGIN / {ends} END certificate markers")
    if "PRIVATE KEY" in text:
        raise ValueError("CA bundle contains private key material")


def parse_lib_spec(spec: str) -> Dict[str, str]:
    """Parse "key=value,key=value" for --lib-ipk; desc may not contain commas."""
    fields: Dict[str, str] = {}
    for part in spec.split(","):
        if "=" not in part:
            raise ValueError(f"bad --lib-ipk field {part!r} in {spec!r}")
        k, v = part.split("=", 1)
        fields[k.strip()] = v.strip()
    for k in ("package", "version", "soname", "lib"):
        if not fields.get(k):
            raise ValueError(f"--lib-ipk needs {k}=: {spec!r}")
    real = os.path.basename(fields["lib"])
    if not real.startswith(fields["soname"]):
        raise ValueError(f"{real} is not a {fields['soname']} file")
    return fields


def build_lib_ipk(f: Dict[str, str], out_dir: str, mtime: int) -> str:
    """usr/lib/<real file> plus the SONAME link, as the stock OpenWrt library packages lay it out."""
    verify_mips32_be_elf(f["lib"])
    real = os.path.basename(f["lib"])
    links = [] if real == f["soname"] else [(f"usr/lib/{f['soname']}", real)]
    out = os.path.join(out_dir, f"{f['package']}_{f['version']}_mips_mips32.ipk")
    _write_ipk(
        out,
        {
            "Package": f["package"],
            "Version": f["version"],
            "Depends": f.get("depends", "libc").replace("+", ", "),  # "+" separates deps in a spec
            "License": f.get("license", "see upstream"),
            "Section": "libs",
            "Priority": "optional",
            "Architecture": "mips_mips32",
            "Maintainer": "tenda-i29-OpenWRT",
            "Description": f.get("desc", f"{f['soname']} rebuilt zero-MIPS16, same SONAME and ABI as stock"),
        },
        [(f"usr/lib/{real}", open(f["lib"], "rb").read(), 0o755)],
        mtime,
        symlinks=links,
    )
    return out


BUSYBOX_STOCK_FILES = (
    # Files of the stock busybox 1.30.1-5 package that are not applet links (factory image
    # busybox.list). They are kept byte-identical: opkg removes files an upgrade no longer ships.
    ("etc/init.d/cron", 0o755),
    ("etc/init.d/sysntpd", 0o755),
    ("etc/init.d/telnet", 0o755),  # stock: not enabled (no rc.d link)
    ("lib/upgrade/keep.d/busybox", 0o644),
    ("usr/sbin/ntpd-hotplug", 0o755),
)


def busybox_payload(binary: bytes) -> Tuple[List[Tuple[str, bytes, int]], List[Tuple[str, str]]]:
    """bin/busybox, the stock package's scripts, and one relative link per stock applet."""
    files: List[Tuple[str, bytes, int]] = [("bin/busybox", binary, 0o755)]
    src = os.path.join(REPO_ROOT, "src", "busybox", "files")
    for rel, mode in BUSYBOX_STOCK_FILES:
        files.append((rel, open(os.path.join(src, rel), "rb").read(), mode))
    links: List[Tuple[str, str]] = []
    for line in open(os.path.join(SCRIPT_DIR, "busybox_stock_applets.txt"), encoding="utf-8"):
        rel = line.strip()
        if not rel or rel.startswith("#"):
            continue
        target = os.path.relpath("bin/busybox", os.path.dirname(rel)).replace(os.sep, "/")
        links.append((rel, target))
    return files, links


def _gzip_fixed(raw: bytes, mtime: int) -> bytes:
    """gzip with a fixed header mtime: tarfile's "w:gz" stores the current time in the gzip
    header, so two builds of the same sources never produced byte-identical packages."""
    out = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=out, compresslevel=9, mtime=mtime) as gz:
        gz.write(raw)
    return out.getvalue()


def _tar_gz_bytes(
    entries: List[Tuple[str, bytes, int]],
    mtime: int,
    symlinks: Optional[List[Tuple[str, str]]] = None,
) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as tf:
        seen_dirs = set()

        def ensure_parent_dirs(arc_path: str) -> None:
            parts = arc_path.split("/")[1:-1]
            cur = "."
            for part in parts:
                cur = cur + "/" + part
                if cur not in seen_dirs:
                    seen_dirs.add(cur)
                    di = tarfile.TarInfo(cur)
                    di.type = tarfile.DIRTYPE
                    di.mode = 0o755
                    di.uid = 0
                    di.gid = 0
                    di.uname = "root"
                    di.gname = "root"
                    di.mtime = mtime
                    tf.addfile(di)

        for rel, data, mode in sorted(entries, key=lambda x: x[0]):
            arc = "./" + rel.lstrip("./")
            ensure_parent_dirs(arc)
            ti = tarfile.TarInfo(arc)
            ti.type = tarfile.REGTYPE
            ti.size = len(data)
            ti.mode = mode
            ti.uid = 0
            ti.gid = 0
            ti.uname = "root"
            ti.gname = "root"
            ti.mtime = mtime
            tf.addfile(ti, io.BytesIO(data))

        for rel, target in sorted(symlinks or [], key=lambda x: x[0]):
            arc = "./" + rel.lstrip("./")
            ensure_parent_dirs(arc)
            ti = tarfile.TarInfo(arc)
            ti.type = tarfile.SYMTYPE
            ti.linkname = target
            ti.mode = 0o777
            ti.uid = 0
            ti.gid = 0
            ti.uname = "root"
            ti.gname = "root"
            ti.mtime = mtime
            tf.addfile(ti)
    return _gzip_fixed(buf.getvalue(), mtime)


def _write_ipk(
    out_path: str,
    control_fields: Dict[str, str],
    files: List[Tuple[str, bytes, int]],
    mtime: int,
    symlinks: Optional[List[Tuple[str, str]]] = None,
    conffiles: Optional[List[str]] = None,
) -> int:
    installed_kb = max(1, (sum(len(d) for _, d, _ in files) + 1023) // 1024)
    ctrl_lines = [f"{k}: {v}" for k, v in control_fields.items()]
    ctrl_lines.append(f"Installed-Size: {installed_kb}")
    ctrl_bytes = ("\n".join(ctrl_lines) + "\n").encode("utf-8")

    ctrl_entries: List[Tuple[str, bytes, int]] = [("control", ctrl_bytes, 0o644)]
    if conffiles:
        conf_bytes = ("\n".join(conffiles) + "\n").encode("utf-8")
        ctrl_entries.append(("conffiles", conf_bytes, 0o644))

    data_tgz = _tar_gz_bytes(files, mtime, symlinks=symlinks)
    ctrl_tgz = _tar_gz_bytes(ctrl_entries, mtime)
    deb_bin = b"2.0\n"

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as tf:
        for name, blob in (
            ("./debian-binary", deb_bin),
            ("./data.tar.gz", data_tgz),
            ("./control.tar.gz", ctrl_tgz),
        ):
            ti = tarfile.TarInfo(name)
            ti.type = tarfile.REGTYPE
            ti.size = len(blob)
            ti.mode = 0o644
            ti.uid = 0
            ti.gid = 0
            ti.uname = "root"
            ti.gname = "root"
            ti.mtime = mtime
            tf.addfile(ti, io.BytesIO(blob))

    raw = _gzip_fixed(buf.getvalue(), mtime)
    with open(out_path, "wb") as fh:
        fh.write(raw)
    return len(raw)


def collect_luci_files(repo_root: str, use_esbuild: bool) -> List[Tuple[str, bytes, int]]:
    src_root = os.path.join(repo_root, "luci-app-i29-pro")
    pro_src = os.path.join(src_root, "www", "pro")
    entries: List[Tuple[str, bytes, int]] = []

    with tempfile.TemporaryDirectory() as tmp:
        pro_min = os.path.join(tmp, "pro")
        minify_pro.minify_dir(pro_src, pro_min, use_esbuild=use_esbuild)

        for root, _, fnames in os.walk(src_root):
            for fn in sorted(fnames):
                if fn.startswith("."):
                    continue
                full = os.path.join(root, fn)
                rel = os.path.relpath(full, src_root).replace(os.sep, "/")
                if rel == "etc/init.d/i29prod":
                    continue  # Packaged inside i29prod_*.ipk
                if rel.startswith("www/pro/"):
                    min_path = os.path.join(pro_min, os.path.relpath(full, pro_src))
                    data = open(min_path, "rb").read()
                else:
                    data = open(full, "rb").read()
                mode = 0o755 if rel in EXEC_PATHS else 0o644
                entries.append((rel, data, mode))

    guard_path = os.path.join(repo_root, "tools", "i29-health-guard.sh")
    if os.path.isfile(guard_path):
        entries.append(("usr/sbin/i29-health-guard.sh", open(guard_path, "rb").read(), 0o755))

    return entries


UPGRADE_SH = """#!/bin/sh
# Non-destructive Tenda i29 Pro stack upgrader (preserves /etc/config, SSH keys, Wi-Fi).
set -e

HERE=$(cd "$(dirname "$0")" && pwd)
ARCH=$(uname -m || true)
case "$ARCH" in
	mips*) ;;
	*) echo "WARN: unexpected arch '$ARCH' (expected mips)" >&2 ;;
esac

FREE_KB=$(df -k /overlay 2>/dev/null | awk 'NR==2{print $4}')
[ -n "$FREE_KB" ] && [ "$FREE_KB" -lt 350 ] && {
	echo "ERR: insufficient free /overlay (${FREE_KB} KiB < 350 KiB)" >&2
	exit 1
}

echo "=== Stopping i29prod cleanly ==="
[ -x /etc/init.d/i29prod ] && /etc/init.d/i29prod stop 2>/dev/null || true
killall i29prod 2>/dev/null || true

for ipk in "$HERE"/*.ipk; do
	[ -f "$ipk" ] || continue
	echo "=== Extracting $(basename "$ipk") ==="
	tar -xzOf "$ipk" ./data.tar.gz | tar -xz -C /
done

for p in /usr/sbin/i29prod /usr/sbin/i29-mqttd /etc/init.d/i29-mqttd /usr/sbin/i29acme /usr/sbin/i29-health-guard.sh /etc/init.d/i29prod /etc/init.d/i29-rollback /etc/rc.button/reset /usr/libexec/i29-rdns.sh /usr/libexec/i29-cfgexport /usr/libexec/rpcd/i29pro /www/cgi-bin/metrics /www/cgi-bin/status.json /www/cgi-bin/fw-upload; do
	[ -f "$p" ] && chmod 755 "$p"
done

rm -rf /tmp/luci-* /var/run/luci-indexcache 2>/dev/null || true
/etc/init.d/rpcd stop 2>/dev/null || true
killall rpcd 2>/dev/null || true
sleep 1
killall -9 rpcd 2>/dev/null || true
/etc/init.d/rpcd start 2>/dev/null || true
[ -x /etc/init.d/i29-rollback ] && /etc/init.d/i29-rollback enable 2>/dev/null || true
[ -x /etc/init.d/i29prod ] && /etc/init.d/i29prod enable 2>/dev/null || true
[ -x /etc/init.d/i29prod ] && /etc/init.d/i29prod start 2>/dev/null || true
[ -x /etc/init.d/i29-mqttd ] && /etc/init.d/i29-mqttd enable 2>/dev/null || true
[ -x /etc/init.d/i29-mqttd ] && /etc/init.d/i29-mqttd restart 2>/dev/null || true

sleep 2
echo "=== Post-upgrade verification ==="
ubus call i29prod getStats 2>/dev/null || true
ubus call i29pro getHealth 2>/dev/null || true
df -h /overlay 2>/dev/null || true
echo "Upgrade complete (no reboot performed)."
"""


def build_upgrade_bundle(
    out_path: str,
    ipk_paths: List[str],
    mtime: int,
) -> int:
    entries: List[Tuple[str, bytes, int]] = []
    for p in ipk_paths:
        if os.path.isfile(p):
            entries.append(("i29-pro-upgrade/" + os.path.basename(p), open(p, "rb").read(), 0o644))
    entries.append(("i29-pro-upgrade/upgrade.sh", UPGRADE_SH.encode("utf-8"), 0o755))

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as tf:
        for arc, data, mode in sorted(entries, key=lambda x: x[0]):
            ti = tarfile.TarInfo(arc)
            ti.type = tarfile.REGTYPE
            ti.size = len(data)
            ti.mode = mode
            ti.uid = 0
            ti.gid = 0
            ti.uname = "root"
            ti.gname = "root"
            ti.mtime = mtime
            tf.addfile(ti, io.BytesIO(data))
    raw = _gzip_fixed(buf.getvalue(), mtime)
    with open(out_path, "wb") as fh:
        fh.write(raw)
    return len(raw)


def main() -> int:
    ap = argparse.ArgumentParser(description="Build OpenWrt .ipk packages and non-destructive upgrade bundle")
    ap.add_argument("--out-dir", default=os.path.join(REPO_ROOT, "dist"), help="Output directory")
    ap.add_argument("--version", default="", help="Package version (defaults to I29PROD_VERSION)")
    ap.add_argument("--bin", default=os.path.join(REPO_ROOT, "src", "i29prod", "i29prod"), help="Compiled i29prod MIPS32-BE binary")
    ap.add_argument("--acme-bin", default="", help="Compiled i29acme MIPS32-BE binary")
    ap.add_argument("--acme-version", default="1.0.0-1", help="i29acme .ipk package version")
    ap.add_argument("--acme-only", action="store_true", help="Build only i29acme .ipk (requires --acme-bin)")
    ap.add_argument("--dropbear-bin", default="", help="Compiled Dropbear multi-call MIPS32-BE binary")
    ap.add_argument("--dropbear-version", default="2026.95-1", help="Dropbear .ipk package version")
    ap.add_argument("--dropbear-only", action="store_true", help="Build only dropbear .ipk (requires --dropbear-bin)")
    ap.add_argument("--dnsmasq-bin", default="", help="Compiled dnsmasq MIPS32-BE binary")
    ap.add_argument("--dnsmasq-version", default="2.90-1", help="dnsmasq .ipk package version")
    ap.add_argument("--dnsmasq-only", action="store_true", help="Build only dnsmasq .ipk (requires --dnsmasq-bin)")
    ap.add_argument("--iperf3-bin", default="", help="Compiled iperf3 MIPS32-BE binary")
    ap.add_argument("--iperf3-version", default="3.17.1-1", help="iperf3 .ipk package version")
    ap.add_argument("--iperf3-only", action="store_true", help="Build only iperf3 .ipk (requires --iperf3-bin)")
    ap.add_argument("--busybox-bin", default="", help="Compiled BusyBox MIPS32-BE binary (all stock applets, see tools/busybox_config.py)")
    ap.add_argument("--busybox-version", default="1.36.1-1", help="busybox .ipk package version")
    ap.add_argument("--busybox-only", action="store_true", help="Build only busybox .ipk (requires --busybox-bin)")
    ap.add_argument(
        "--lib-ipk", action="append", default=[], metavar="SPEC",
        help="Same-SONAME library package, repeatable: package=zlib,version=1.3.2-1,depends=libc,"
             "soname=libz.so.1,lib=/path/libz.so.1.3.2[,desc=...]. Builds only these packages.",
    )
    ap.add_argument("--ca-bundle-pem", default="", help="Mozilla CA bundle (curl.se cacert-YYYY-MM-DD.pem, hash-checked by the caller)")
    ap.add_argument("--ca-bundle-version", default="20261203-1", help="ca-bundle .ipk package version")
    ap.add_argument("--ca-bundle-only", action="store_true", help="Build only ca-bundle .ipk (requires --ca-bundle-pem)")
    ap.add_argument("--use-esbuild", action="store_true", help="Allow npx esbuild when minifying /www/pro/")
    ap.add_argument("--no-daemon", action="store_true", help="Skip i29prod_*.ipk even if --bin exists")
    ap.add_argument("--mqttd-bin", default="", help="Static i29-mqttd MIPS32-BE binary (tools/build_mqttd_stock.sh)")
    args = ap.parse_args()

    ver = args.version or detect_version(os.path.join(REPO_ROOT, "src", "i29prod", "i29prod.c"))
    # Fixed default timestamp: the same binary always gives a byte-identical package, so a
    # committed .ipk can be checked against a CI rebuild. SOURCE_DATE_EPOCH still overrides.
    mtime = int(os.environ.get("SOURCE_DATE_EPOCH", DEFAULT_SOURCE_DATE_EPOCH))
    os.makedirs(args.out_dir, exist_ok=True)
    built_ipks: List[str] = []

    if args.dropbear_bin:
        if not os.path.isfile(args.dropbear_bin):
            raise FileNotFoundError(f"Dropbear binary not found: {args.dropbear_bin}")
        verify_mips32_be_elf(args.dropbear_bin)
        db_ipk = os.path.join(args.out_dir, f"dropbear_{args.dropbear_version}_mips_mips32.ipk")
        db_init = os.path.join(REPO_ROOT, "src", "dropbear", "etc", "init.d", "dropbear")
        db_cfg = os.path.join(REPO_ROOT, "src", "dropbear", "etc", "config", "dropbear")
        db_files = [
            ("usr/sbin/dropbear", open(args.dropbear_bin, "rb").read(), 0o755),
            ("etc/init.d/dropbear", open(db_init, "rb").read(), 0o755),
            ("etc/config/dropbear", open(db_cfg, "rb").read(), 0o600),
        ]
        db_links = [
            ("usr/bin/dbclient", "../sbin/dropbear"),
            ("usr/bin/dropbearkey", "../sbin/dropbear"),
            ("usr/bin/ssh", "../sbin/dropbear"),
            ("usr/bin/scp", "../sbin/dropbear"),
        ]
        sz_db = _write_ipk(
            db_ipk,
            {
                "Package": "dropbear",
                "Version": args.dropbear_version,
                "Depends": "libc",
                "License": "MIT",
                "Section": "net",
                "Priority": "optional",
                "Architecture": "mips_mips32",
                "Maintainer": "tenda-i29-OpenWRT",
                "Description": "Modern Dropbear SSH2 server/client with Ed25519 and post-quantum KEX (ML-KEM-768/sntrup761)",
            },
            db_files,
            mtime,
            symlinks=db_links,
            conffiles=["/etc/config/dropbear"],
        )
        print(f"Built {db_ipk} ({sz_db:,} B)")
        if args.dropbear_only:
            return 0
    elif args.dropbear_only:
        raise ValueError("--dropbear-only requires --dropbear-bin")

    if args.dnsmasq_bin:
        import glob as _glob
        if not os.path.isfile(args.dnsmasq_bin):
            raise FileNotFoundError(f"dnsmasq binary not found: {args.dnsmasq_bin}")
        verify_mips32_be_elf(args.dnsmasq_bin)
        base_ipks = sorted(_glob.glob(os.path.join(REPO_ROOT, "packages", "optional", "dnsmasq_*.ipk")))
        if not base_ipks:
            raise FileNotFoundError("Base dnsmasq_*.ipk template not found under packages/optional/")
        dm_files: List[Tuple[str, bytes, int]] = []
        dm_links: List[Tuple[str, str]] = []
        with tarfile.open(base_ipks[0], "r:*") as tf:
            dtf = tarfile.open(fileobj=tf.extractfile("./data.tar.gz"), mode="r:gz")
            for m in dtf.getmembers():
                rel = m.name.lstrip("./")
                if not rel or rel == "usr/sbin/dnsmasq":
                    continue
                if m.issym():
                    dm_links.append((rel, m.linkname))
                elif m.isfile():
                    raw_f = dtf.extractfile(m).read()
                    if rel == "etc/init.d/dnsmasq":
                        txt = raw_f.decode("utf-8", errors="replace")
                        txt = txt.replace(
                            '\tappend_bool "$cfg" ubus "--enable-ubus"\t1',
                            '\t[ "${dnsmasq_features#* ubus }" != "$dnsmasq_features" ] && append_bool "$cfg" ubus "--enable-ubus"\t1',
                        )
                        raw_f = txt.encode("utf-8")
                    dm_files.append((rel, raw_f, m.mode & 0o777))
        dm_files.append(("usr/sbin/dnsmasq", open(args.dnsmasq_bin, "rb").read(), 0o755))
        dm_ipk = os.path.join(args.out_dir, f"dnsmasq_{args.dnsmasq_version}_mips_mips32.ipk")
        sz_dm = _write_ipk(
            dm_ipk,
            {
                "Package": "dnsmasq",
                "Version": args.dnsmasq_version,
                "Depends": "libc",
                "License": "GPL-2.0",
                "Section": "net",
                "Require-User": "dnsmasq=453:dnsmasq=453",
                "Priority": "optional",
                "Architecture": "mips_mips32",
                "Maintainer": "tenda-i29-OpenWRT",
                "Description": "Modernized DNS forwarder and DHCPv4/DHCPv6 server compiled zero-MIPS16 for Tenda i29 V1.0",
            },
            dm_files,
            mtime,
            symlinks=dm_links,
            conffiles=["/etc/config/dhcp", "/etc/dnsmasq.conf"],
        )
        print(f"Built {dm_ipk} ({sz_dm:,} B)")
        if args.dnsmasq_only:
            return 0
    elif args.dnsmasq_only:
        raise ValueError("--dnsmasq-only requires --dnsmasq-bin")

    if args.lib_ipk:
        for spec in args.lib_ipk:
            out = build_lib_ipk(parse_lib_spec(spec), args.out_dir, mtime)
            print(f"Built {out} ({os.path.getsize(out):,} B)")
        return 0

    if args.busybox_bin:
        if not os.path.isfile(args.busybox_bin):
            raise FileNotFoundError(f"BusyBox binary not found: {args.busybox_bin}")
        verify_mips32_be_elf(args.busybox_bin)
        bb_files, bb_links = busybox_payload(open(args.busybox_bin, "rb").read())
        bb_ipk = os.path.join(args.out_dir, f"busybox_{args.busybox_version}_mips_mips32.ipk")
        sz_bb = _write_ipk(
            bb_ipk,
            {
                "Package": "busybox",
                "Version": args.busybox_version,
                "Depends": "libc, jsonfilter",
                "License": "GPL-2.0",
                "Section": "base",
                "Essential": "yes",
                "Priority": "required",
                "Architecture": "mips_mips32",
                "Maintainer": "tenda-i29-OpenWRT",
                "Description": "BusyBox (OpenWrt 24.10 patch set) with every applet of the stock i29 1.30.1 build, zero-MIPS16",
            },
            bb_files,
            mtime,
            symlinks=bb_links,
        )
        print(f"Built {bb_ipk} ({sz_bb:,} B, {len(bb_links)} applet links)")
        if args.busybox_only:
            return 0
    elif args.busybox_only:
        raise ValueError("--busybox-only requires --busybox-bin")

    if args.iperf3_bin:
        if not os.path.isfile(args.iperf3_bin):
            raise FileNotFoundError(f"iperf3 binary not found: {args.iperf3_bin}")
        verify_mips32_be_elf(args.iperf3_bin)
        ip3_ipk = os.path.join(args.out_dir, f"iperf3_{args.iperf3_version}_mips_mips32.ipk")
        sz_ip3 = _write_ipk(
            ip3_ipk,
            {
                "Package": "iperf3",
                "Version": args.iperf3_version,
                "Depends": "libc",
                "License": "BSD-3-Clause",
                "Section": "net",
                "Priority": "optional",
                "Architecture": "mips_mips32",
                "Maintainer": "tenda-i29-OpenWRT",
                "Description": "Modernized iperf3 network bandwidth benchmark tool compiled zero-MIPS16 for Tenda i29 V1.0",
            },
            [("usr/bin/iperf3", open(args.iperf3_bin, "rb").read(), 0o755)],
            mtime,
        )
        print(f"Built {ip3_ipk} ({sz_ip3:,} B)")
        if args.iperf3_only:
            return 0
    elif args.iperf3_only:
        raise ValueError("--iperf3-only requires --iperf3-bin")

    if args.ca_bundle_pem:
        pem = open(args.ca_bundle_pem, "rb").read()
        verify_ca_bundle_pem(pem)
        ca_ipk = os.path.join(args.out_dir, f"ca-bundle_{args.ca_bundle_version}_all.ipk")
        sz_ca = _write_ipk(
            ca_ipk,
            {
                "Package": "ca-bundle",
                "Version": args.ca_bundle_version,
                "Depends": "libc",
                "License": "MPL-2.0",
                "Section": "base",
                "Priority": "optional",
                "Architecture": "all",
                "Maintainer": "tenda-i29-OpenWRT",
                "Description": "Mozilla root CA bundle (curl.se extract) replacing the 2019 stock ca-bundle on Tenda i29 V1.0",
            },
            [("etc/ssl/certs/ca-certificates.crt", pem, 0o644)],
            mtime,
            symlinks=[("etc/ssl/cert.pem", "certs/ca-certificates.crt")],
        )
        print(f"Built {ca_ipk} ({sz_ca:,} B)")
        if args.ca_bundle_only:
            return 0
    elif args.ca_bundle_only:
        raise ValueError("--ca-bundle-only requires --ca-bundle-pem")

    acme_src = args.acme_bin or os.path.join(REPO_ROOT, "src", "acme", "i29acme")
    if args.acme_only and not args.acme_bin:
        raise ValueError("--acme-only requires --acme-bin")
    if (args.acme_bin or os.path.isfile(acme_src)) and not os.path.isfile(acme_src):
        raise FileNotFoundError(f"i29acme binary not found: {acme_src}")
    if os.path.isfile(acme_src):
        verify_mips32_be_elf(acme_src)
        acme_ipk = os.path.join(args.out_dir, f"i29acme_{args.acme_version}_mips_mips32.ipk")
        sz_acme = _write_ipk(
            acme_ipk,
            {
                "Package": "i29acme",
                "Version": args.acme_version,
                "Depends": "libc, libcurl4, ca-bundle",
                "Section": "net",
                "Priority": "optional",
                "Architecture": "mips_mips32",
                "Maintainer": "tenda-i29-OpenWRT",
                "Description": "Tiny RFC 8555 ACME v2 DNS-01 TLS renewal client for Tenda i29 V1.0",
            },
            [("usr/sbin/i29acme", open(acme_src, "rb").read(), 0o755)],
            mtime,
        )
        built_ipks.append(acme_ipk)
        print(f"Built {acme_ipk} ({sz_acme:,} B)")
        if args.acme_only:
            return 0

    if not args.no_daemon and os.path.isfile(args.bin):
        verify_mips32_be_elf(args.bin)
        daemon_ipk = os.path.join(args.out_dir, f"i29prod_{ver}_mips_mips32.ipk")
        init_src = os.path.join(REPO_ROOT, "luci-app-i29-pro", "etc", "init.d", "i29prod")
        daemon_files = [
            ("usr/sbin/i29prod", open(args.bin, "rb").read(), 0o755),
            ("etc/init.d/i29prod", open(init_src, "rb").read(), 0o755),
        ]
        sz = _write_ipk(
            daemon_ipk,
            {
                "Package": "i29prod",
                "Version": ver,
                "Depends": "libc, libubus, libubox",
                "Section": "net",
                "Priority": "optional",
                "Architecture": "mips_mips32",
                "Maintainer": "tenda-i29-OpenWRT",
                "Description": "Native C ubus telemetry daemon and Prometheus exporter for Tenda i29 V1.0",
            },
            daemon_files,
            mtime,
        )
        built_ipks.append(daemon_ipk)
        print(f"Built {daemon_ipk} ({sz:,} B)")
    else:
        print(f"Skipping i29prod .ipk (--bin not present at {args.bin})")

    if args.mqttd_bin:
        if not os.path.isfile(args.mqttd_bin):
            raise FileNotFoundError(f"i29-mqttd binary not found: {args.mqttd_bin}")
        verify_mips32_be_elf(args.mqttd_bin)
        mq_ver = "1.0.0"
        m = re.search(r'#define\s+MQ_VERSION\s+"([^"]+)"',
                      open(os.path.join(REPO_ROOT, "src", "i29-mqttd", "core.h"), encoding="utf-8").read())
        if m:
            mq_ver = m.group(1)
        mq_ipk = os.path.join(args.out_dir, f"i29-mqttd_{mq_ver}-1_mips_mips32.ipk")
        mq_init = os.path.join(REPO_ROOT, "research", "kernel-6.12", "mqttd", "files", "i29-mqttd.init")
        # No /etc/config/i29mqtt in the package: upgrade.sh extracts over /, and rpcd setMqtt creates it (mode 600).
        sz_mq = _write_ipk(
            mq_ipk,
            {
                "Package": "i29-mqttd",
                "Version": f"{mq_ver}-1",
                "Depends": "libc",
                "License": "GPL-2.0-only",
                "Section": "net",
                "Priority": "optional",
                "Architecture": "mips_mips32",
                "Maintainer": "tenda-i29-OpenWRT",
                "Description": "MQTT 5 link from the Tenda i29 to Home Assistant (static, off until set up in /pro/)",
            },
            [
                ("usr/sbin/i29-mqttd", open(args.mqttd_bin, "rb").read(), 0o755),
                ("etc/init.d/i29-mqttd", open(mq_init, "rb").read(), 0o755),
            ],
            mtime,
        )
        built_ipks.append(mq_ipk)
        print(f"Built {mq_ipk} ({sz_mq:,} B)")

    luci_ipk = os.path.join(args.out_dir, f"luci-app-i29-pro_{ver}_all.ipk")
    luci_files = collect_luci_files(REPO_ROOT, use_esbuild=args.use_esbuild)
    sz_luci = _write_ipk(
        luci_ipk,
        {
            "Package": "luci-app-i29-pro",
            "Version": ver,
            "Depends": "uhttpd, rpcd, luci-base",
            "Section": "luci",
            "Priority": "optional",
            "Architecture": "all",
            "Maintainer": "tenda-i29-OpenWRT",
            "Description": "Tenda i29 V1.0 Pro hardware console (/pro/), rpcd backend, LuCI view & health guard",
        },
        luci_files,
        mtime,
    )
    built_ipks.append(luci_ipk)
    print(f"Built {luci_ipk} ({sz_luci:,} B, {len(luci_files)} files)")

    bundle_path = os.path.join(args.out_dir, f"i29-pro-upgrade-{ver}.tar.gz")
    sz_bundle = build_upgrade_bundle(bundle_path, built_ipks, mtime)
    print(f"Built {bundle_path} ({sz_bundle:,} B)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
