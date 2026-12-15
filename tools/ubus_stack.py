#!/usr/bin/env python3
"""M6: package and check the side-by-side web stack built by tools/build_ubus_stack.sh.

    python3 tools/ubus_stack.py package --root WORK/root --out-dir dist
    python3 tools/ubus_stack.py check   --root WORK/root [--packages-dir packages]

`package` turns the install trees into .ipk files (control fields below, service files from
src/ubus-stack/files/, reproducible like tools/build_packages.py).

`check` is the gate (docs/PACKAGE_MODERNIZATION_M6.md):
  1. every ELF is ELF32 big-endian MIPS without the MIPS16 flag;
  2. every DT_NEEDED is provided by the new set or is a base library (libc, libgcc_s, liblua);
     no ELF links a stock or legacy SONAME of the ubox family (libubox.so, libjson-c.so.2, ...);
  3. no file shadows a stock /rom library or tool, except the ones replaced on purpose;
  4. libustream-ssl.so links mbedtls statically, keeps it private and has TLS 1.3;
  5. every file of the packages being replaced has a successor (renames listed below);
  6. with --packages-dir: the Pro stack after the swap (packages/ minus the replaced packages,
     plus the new set) is closed per process: uhttpd, rpcd, the LuCI Lua CGI, cgi-io and
     uclient-fetch each load one SONAME per library family, never two.
"""
import argparse
import fnmatch
import io
import os
import re
import struct
import sys
import tarfile
from typing import Dict, Iterable, List, Optional, Tuple

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, SCRIPT_DIR)
import build_packages as bp  # noqa: E402

FILES_DIR = os.path.join(REPO_ROOT, "src", "ubus-stack", "files")
BUILD_SCRIPT = os.path.join(SCRIPT_DIR, "build_ubus_stack.sh")

UBOX, UBUS, UCI, IWINFO, UCLIENT = "20260213", "20251202", "20250120", "20230701", "20201210"
LUCI_VER = "git-22.115.68448-712bc8e-2"  # same LuCI sources as packages/luci, relinked (release 2)

# package: (version source, depends, description, conffiles)
PACKAGES: Dict[str, Tuple[str, List[str], str, List[str]]] = {
    "libjson-c5": ("=0.18-1", [], "json-c 0.18 (libjson-c.so.5), next to the stock libjson-c.so.2", []),
    f"libubox{UBOX}": ("libubox", [], f"libubox (libubox.so.{UBOX}), next to the stock libubox.so", []),
    f"libblobmsg-json{UBOX}": ("libubox", ["libjson-c5", f"libubox{UBOX}"], "blobmsg <-> JSON (libubox)", []),
    f"libjson-script{UBOX}": ("libubox", [f"libubox{UBOX}"], "JSON script interpreter (libubox)", []),
    f"libubus{UBUS}": ("ubus", [f"libubox{UBOX}"], f"ubus client library (libubus.so.{UBUS}); the stock ubusd stays", []),
    "libubus-lua": ("ubus", [f"libubus{UBUS}", "liblua5.1.5"], "Lua binding for libubus", []),
    f"libuci{UCI}": ("uci", [f"libubox{UBOX}"], f"UCI library (libuci.so.{UCI}); the stock uci tool stays", []),
    "libnl-tiny1": ("libnl-tiny", [], "netlink library (libnl-tiny.so.1), next to the stock libnl-tiny.so", []),
    f"libiwinfo{IWINFO}": ("iwinfo", ["libnl-tiny1", f"libuci{UCI}", f"libubus{UBUS}", "libiwinfo-data"],
                           "wireless information library (nl80211)", []),
    "libiwinfo-data": ("iwinfo", [], "iwinfo device database", []),
    "libiwinfo-lua": ("iwinfo", [f"libiwinfo{IWINFO}", "liblua5.1.5"], "Lua binding for libiwinfo", []),
    "libustream-mbedtls20201210": ("ustream-ssl", [f"libubox{UBOX}"],
                                   "ustream SSL (mbedtls 3.6.8 LTS linked statically, TLS 1.3)", []),
    f"libuclient{UCLIENT}": ("uclient", [f"libubox{UBOX}"], "HTTP/1.1 client library", []),
    "uclient-fetch": ("uclient", [f"libuclient{UCLIENT}"], "tiny wget replacement (replaces the stock 2019 one)", []),
    "uhttpd": ("uhttpd", [f"libubox{UBOX}", f"libblobmsg-json{UBOX}", f"libjson-script{UBOX}", "libjson-c5"],
               "uHTTPd web server", ["/etc/config/uhttpd", "/etc/uhttpd.crt", "/etc/uhttpd.key"]),
    "uhttpd-mod-ubus": ("uhttpd", ["uhttpd", f"libubus{UBUS}", f"libblobmsg-json{UBOX}"], "uHTTPd ubus plugin", []),
    "rpcd": ("rpcd", [f"libubus{UBUS}", f"libubox{UBOX}", f"libuci{UCI}", f"libblobmsg-json{UBOX}", "libjson-c5"],
             "OpenWrt ubus RPC backend server", ["/etc/config/rpcd"]),
    "rpcd-mod-file": ("rpcd", [f"libubus{UBUS}", f"libubox{UBOX}", "rpcd"], "rpcd file plugin", []),
    "rpcd-mod-iwinfo": ("rpcd", [f"libubus{UBUS}", f"libubox{UBOX}", "rpcd", f"libiwinfo{IWINFO}"],
                        "rpcd iwinfo plugin", []),
    "rpcd-mod-luci": ("=20201107-2", ["rpcd", f"libubox{UBOX}", f"libubus{UBUS}", f"libuci{UCI}", "libnl-tiny1"],
                      "rpcd LuCI plugin (LuCI 712bc8e sources)", []),
    "cgi-io": ("cgi-io", [f"libubox{UBOX}", f"libubus{UBUS}"], "LuCI file upload/download CGI", []),
    "luci-lib-jsonc": (f"={LUCI_VER}", ["liblua5.1.5", "libjson-c5"], "LuCI json-c binding (LuCI 712bc8e sources)", []),
    "luci-lib-ip": (f"={LUCI_VER}", ["liblua5.1.5", "libnl-tiny1"], "LuCI IP library (LuCI 712bc8e sources)", []),
}

# Packages in packages/ that the new set replaces (control "Package:" names). libubus20210603
# stays: i29prod (bin/i29prod, its own process) links libubus.so.20210603 + the stock libubox.so.
REPLACED = (
    "cgi-io", "libiwinfo-lua", "libiwinfo20181126", "libubus-lua", "libustream-mbedtls20150806",
    "luci-lib-ip", "luci-lib-jsonc", "rpcd", "rpcd-mod-file", "rpcd-mod-iwinfo", "rpcd-mod-luci",
    "uhttpd", "uhttpd-mod-ubus",
)
# Files of the replaced packages that have no same-path successor, and why.
RENAMED = {
    "usr/share/libiwinfo/hardware.txt": "usr/share/libiwinfo/devices.txt",  # renamed upstream (2023)
}

# Service files mode (src/ubus-stack/files keeps the content; Git does not keep modes on Windows).
FILE_MODES = (("etc/init.d/*", 0o755), ("etc/config/*", 0o600))

BASE_LIBS = {"libc.so", "libgcc_s.so.1", "liblua.so.5.1.5"}  # libc/libgcc of the i29, liblua5.1.5 (Pro)
# Library families: one process must load one SONAME per family.
FAMILIES = {
    "libubox": re.compile(r"^libubox\.so(\.\d+)?$"),
    "libblobmsg_json": re.compile(r"^libblobmsg_json\.so(\.\d+)?$"),
    "libjson_script": re.compile(r"^libjson_script\.so(\.\d+)?$"),
    "libubus": re.compile(r"^libubus\.so(\.\d+)?$"),
    "libuci": re.compile(r"^libuci\.so(\.\d+)?$"),
    "json-c": re.compile(r"^libjson-c\.so(\.\d+)*$"),
    "libnl-tiny": re.compile(r"^libnl-tiny\.so(\.\d+)?$"),
    "libuclient": re.compile(r"^libuclient\.so(\.\d+)?$"),
    "libiwinfo": re.compile(r"^libiwinfo\.so(\.\d+)?$"),
}
# Stock /rom paths a Pro package must not shadow (the frozen ubox family and the tools linked to
# it). bin/uclient-fetch is replaced on purpose: it is the only stock program that dlopen()s
# libustream-ssl.so, so it must use the same libubox as the new libustream-ssl.so.
STOCK_PATHS = (
    "lib/libubox.so", "lib/libubus.so", "lib/libuci.so", "lib/libblobmsg_json.so", "lib/libjson_script.so",
    "usr/lib/libjson-c.so.2", "usr/lib/libjson-c.so.2.0.2", "usr/lib/libnl-tiny.so", "usr/lib/libuclient.so",
    "sbin/ubusd", "bin/ubus", "sbin/uci", "usr/bin/jshn", "usr/share/libubox/jshn.sh",
)
SHADOW_OK = ("bin/uclient-fetch",)

# Processes of the Pro web stack: entry ELF + what it dlopen()s (globs over installed paths).
PROCESSES = {
    "uhttpd": ["usr/sbin/uhttpd", "lib/libustream-ssl.so", "usr/lib/uhttpd_*.so"],
    "rpcd": ["sbin/rpcd", "usr/lib/rpcd/*.so", "usr/lib/libiwinfo.so"],
    "LuCI Lua CGI": ["usr/bin/lua", "usr/lib/lua/*.so", "usr/lib/lua/*/*.so", "usr/lib/lua/*/*/*.so"],
    "cgi-io": ["usr/libexec/cgi-io"],
    "uclient-fetch": ["bin/uclient-fetch", "lib/libustream-ssl.so"],
}


# --- ELF ----------------------------------------------------------------------------------------
def elf_dynamic(data: bytes) -> Dict[str, object]:
    """SONAME, DT_NEEDED and defined global dynamic symbols of an ELF32 big-endian file, read from
    the program headers only (sstripped binaries have no section headers)."""
    if data[:4] != b"\x7fELF" or data[4] != 1 or data[5] != 2:
        raise ValueError("not an ELF32 big-endian file")
    phoff = struct.unpack_from(">I", data, 28)[0]
    phentsize, phnum = struct.unpack_from(">HH", data, 42)
    loads: List[Tuple[int, int, int]] = []
    dyn: Optional[Tuple[int, int]] = None
    for i in range(phnum):
        p_type, p_offset, p_vaddr, _, p_filesz = struct.unpack_from(">5I", data, phoff + i * phentsize)
        if p_type == 1:
            loads.append((p_vaddr, p_offset, p_filesz))
        elif p_type == 2:
            dyn = (p_offset, p_filesz)
    out: Dict[str, object] = {"soname": None, "needed": [], "exports": []}
    if dyn is None:
        return out

    def v2o(vaddr: int) -> int:
        for va, off, size in loads:
            if va <= vaddr < va + size:
                return off + vaddr - va
        raise ValueError(f"address 0x{vaddr:x} outside PT_LOAD")

    entries: List[Tuple[int, int]] = []
    for j in range(0, dyn[1] - 7, 8):
        tag, val = struct.unpack_from(">iI", data, dyn[0] + j)
        if tag == 0:
            break
        entries.append((tag, val))
    tags = dict(entries)
    strtab = v2o(tags[5])

    def cstr(off: int) -> str:
        end = data.index(b"\0", strtab + off)
        return data[strtab + off:end].decode("ascii", "replace")

    out["needed"] = [cstr(v) for t, v in entries if t == 1]
    if 14 in tags:
        out["soname"] = cstr(tags[14])
    if 6 in tags and 0x70000011 in tags:  # DT_SYMTAB + DT_MIPS_SYMTABNO
        symtab = v2o(tags[6])
        exports = []
        for k in range(1, tags[0x70000011]):
            st_name, _, _, st_info, _, st_shndx = struct.unpack_from(">IIIBBH", data, symtab + 16 * k)
            if st_shndx != 0 and (st_info >> 4) in (1, 2):  # defined, GLOBAL or WEAK
                exports.append(cstr(st_name))
        out["exports"] = sorted(exports)
    return out


def is_elf(data: bytes) -> bool:
    return data[:4] == b"\x7fELF"


# --- install trees and packages -----------------------------------------------------------------
def source_versions(script: str = BUILD_SCRIPT) -> Dict[str, str]:
    """Package versions from the SOURCES table of build_ubus_stack.sh (one source of truth)."""
    vers = {}
    with open(script, encoding="utf-8") as fh:
        for line in fh:
            m = re.match(r"^(\S+)\s+https://\S+\s+[0-9a-f]{40}\s+(\S+)\s*$", line)
            if m:
                vers[m.group(1)] = m.group(2)
    return vers


def package_version(name: str, vers: Dict[str, str]) -> str:
    src = PACKAGES[name][0]
    return src[1:] if src.startswith("=") else vers[src]


def file_mode(rel: str, default: int) -> int:
    for pat, mode in FILE_MODES:
        if fnmatch.fnmatch(rel, pat):
            return mode
    return default


def tree_entries(pkg_root: str, files_root: Optional[str] = None):
    """(files, symlinks) of one package: its install tree plus its service files."""
    files: List[Tuple[str, bytes, int]] = []
    links: List[Tuple[str, str]] = []
    for base, is_service in ((pkg_root, False), (files_root, True)):
        if not base or not os.path.isdir(base):
            continue
        for dirpath, _, names in os.walk(base):
            for n in sorted(names):
                p = os.path.join(dirpath, n)
                rel = os.path.relpath(p, base).replace(os.sep, "/")
                if os.path.islink(p):
                    links.append((rel, os.readlink(p)))
                    continue
                with open(p, "rb") as fh:
                    data = fh.read()
                default = 0o755 if is_elf(data) else 0o644
                files.append((rel, data, file_mode(rel, default) if is_service else default))
    return files, links


def build_ipks(root: str, out_dir: str, mtime: int) -> List[str]:
    vers = source_versions()
    built = []
    missing = sorted(set(PACKAGES) - set(os.listdir(root)))
    if missing:
        raise SystemExit(f"ERR: install trees missing for {missing}")
    for name, (_, deps, desc, conffiles) in sorted(PACKAGES.items()):
        files, links = tree_entries(os.path.join(root, name), os.path.join(FILES_DIR, name))
        for rel, data, _ in files:
            if is_elf(data):
                bp.verify_mips32_be_elf_bytes(data, f"{name}:{rel}")
        version = package_version(name, vers)
        out = os.path.join(out_dir, f"{name}_{version}_mips_mips32.ipk")
        bp._write_ipk(
            out,
            {
                "Package": name,
                "Version": version,
                "Depends": ", ".join(["libc"] + deps),
                "License": "see upstream",
                "Section": "libs" if name.startswith("lib") else "net",
                "Priority": "optional",
                "Architecture": "mips_mips32",
                "Maintainer": "tenda-i29-OpenWRT",
                "Description": desc + " - OpenWrt 25.12 sources, built zero-MIPS16 with the 19.07.1 SDK (M6)",
            },
            files,
            mtime,
            symlinks=links,
            conffiles=conffiles or None,
        )
        built.append(out)
    return built


def read_ipk(path: str) -> Tuple[Dict[str, str], Dict[str, bytes], Dict[str, str]]:
    """(control fields, regular files, symlinks) of an .ipk (gzip tar of debian-binary + 2 tgz)."""
    with tarfile.open(path, "r:*") as outer:
        members = {m.name.lstrip("./"): m for m in outer.getmembers()}
        ctrl_tgz = outer.extractfile(members["control.tar.gz"]).read()
        data_tgz = outer.extractfile(members["data.tar.gz"]).read()
    control: Dict[str, str] = {}
    with tarfile.open(fileobj=io.BytesIO(ctrl_tgz), mode="r:gz") as tf:
        for m in tf.getmembers():
            if m.name.lstrip("./") == "control":
                for line in tf.extractfile(m).read().decode("utf-8", "replace").splitlines():
                    if ":" in line and not line.startswith(" "):
                        k, v = line.split(":", 1)
                        control[k.strip()] = v.strip()
    files: Dict[str, bytes] = {}
    links: Dict[str, str] = {}
    with tarfile.open(fileobj=io.BytesIO(data_tgz), mode="r:gz") as tf:
        for m in tf.getmembers():
            rel = m.name.lstrip("./")
            if m.isfile():
                files[rel] = tf.extractfile(m).read()
            elif m.issym():
                links[rel] = m.linkname
    return control, files, links


def load_trees(root: str) -> Dict[str, Tuple[Dict[str, bytes], Dict[str, str]]]:
    out = {}
    for name in sorted(os.listdir(root)):
        if not os.path.isdir(os.path.join(root, name)):
            continue
        files, links = tree_entries(os.path.join(root, name), os.path.join(FILES_DIR, name))
        out[name] = ({rel: data for rel, data, _ in files}, dict(links))
    return out


# --- checks -------------------------------------------------------------------------------------
def family_of(soname: str) -> Optional[str]:
    for fam, rx in FAMILIES.items():
        if rx.match(soname):
            return fam
    return None


def path_glob(path: str, pattern: str) -> bool:
    """Shell-style match where * never crosses a "/"."""
    return re.fullmatch(re.escape(pattern).replace(r"\*", "[^/]*"), path) is not None


def resolve_link(path: str, links: Dict[str, str], limit: int = 8) -> str:
    while path in links and limit:
        target = links[path]
        path = os.path.normpath(os.path.join(os.path.dirname(path), target)).replace(os.sep, "/") \
            if not target.startswith("/") else target.lstrip("/")
        limit -= 1
    return path


def check_set(new: Dict[str, Tuple[Dict[str, bytes], Dict[str, str]]], others: Optional[Dict] = None,
              replaced_files: Optional[Dict[str, str]] = None) -> List[str]:
    """Run gates 1-6. new/others: {package: (files, links)}. replaced_files: {path: old package}.
    Returns the list of failures (empty = pass)."""
    errors: List[str] = []
    provided: Dict[str, str] = {}
    elfs: Dict[str, Dict[str, object]] = {}
    all_paths = set()
    for pkg, (files, links) in new.items():
        all_paths.update(files)
        all_paths.update(links)
        for rel, data in files.items():
            if not is_elf(data):
                continue
            try:
                bp.verify_mips32_be_elf_bytes(data, rel)
                info = elf_dynamic(data)
            except ValueError as e:
                errors.append(f"[elf] {pkg}: {e}")
                continue
            elfs[rel] = info
            if info["soname"]:
                provided[info["soname"]] = rel

    # 2. DT_NEEDED closed over the new set + base; no legacy SONAME
    for rel, info in sorted(elfs.items()):
        for need in info["needed"]:
            if need in BASE_LIBS or need in provided:
                continue
            errors.append(f"[needed] {rel} needs {need}, which the new set does not provide")
        if info["soname"] and family_of(info["soname"]) and not re.search(r"\.so\.\d", info["soname"]):
            if info["soname"] != "libustream-ssl.so":
                errors.append(f"[soname] {rel} has the unversioned SONAME {info['soname']} (would clash with /rom)")

    # 3. no shadowing of stock paths
    for p in sorted(all_paths):
        if p in STOCK_PATHS and p not in SHADOW_OK:
            errors.append(f"[shadow] {p} would shadow the stock /rom file")

    # 4. libustream-ssl
    us = next(((f, i) for f, i in elfs.items() if f.endswith("lib/libustream-ssl.so")), None)
    if us is None:
        errors.append("[ustream] lib/libustream-ssl.so missing")
    else:
        rel, info = us
        data = next(files[rel] for files, _ in new.values() if rel in files)
        if any(n.startswith("libmbed") for n in info["needed"]):
            errors.append("[ustream] libustream-ssl.so links a shared mbedtls")
        if b"TLS1-3-" not in data:
            errors.append("[ustream] libustream-ssl.so lacks TLS 1.3 cipher suites")
        leaked = [s for s in info["exports"] if s.startswith(("mbedtls_", "psa_"))]
        if leaked:
            errors.append(f"[ustream] libustream-ssl.so exports {len(leaked)} mbedtls/psa symbols")

    # 5. every file of the replaced packages has a successor
    for old_path, old_pkg in sorted((replaced_files or {}).items()):
        succ = RENAMED.get(old_path, old_path)
        if succ not in all_paths:
            errors.append(f"[parity] {old_path} (from {old_pkg}) has no successor")

    # 6. per-process closure over the swapped Pro stack
    if others is not None:
        errors += check_processes({**others, **new})
    return errors


def check_processes(pkgs: Dict[str, Tuple[Dict[str, bytes], Dict[str, str]]]) -> List[str]:
    errors: List[str] = []
    files: Dict[str, bytes] = {}
    links: Dict[str, str] = {}
    for f, l in pkgs.values():
        files.update(f)
        links.update(l)
    by_soname: Dict[str, str] = {}
    infos: Dict[str, Dict[str, object]] = {}
    for rel, data in files.items():
        if is_elf(data):
            try:
                infos[rel] = elf_dynamic(data)
            except ValueError:
                continue
            if infos[rel]["soname"]:
                by_soname.setdefault(infos[rel]["soname"], rel)
    for proc, globs in PROCESSES.items():
        roots = []
        for g in globs:
            for p in sorted(set(files) | set(links)):
                if path_glob(p, g):
                    roots.append(resolve_link(p, links))
        roots = [r for r in dict.fromkeys(roots) if r in infos]
        if not roots:
            continue
        seen_sonames = set()
        queue = list(roots)
        visited = set()
        while queue:
            rel = queue.pop()
            if rel in visited:
                continue
            visited.add(rel)
            info = infos[rel]
            if info["soname"]:
                seen_sonames.add(info["soname"])
            for need in info["needed"]:
                seen_sonames.add(need)
                if need in by_soname:
                    queue.append(by_soname[need])
        fams: Dict[str, set] = {}
        for s in seen_sonames:
            fam = family_of(s)
            if fam:
                fams.setdefault(fam, set()).add(s)
        for fam, names in sorted(fams.items()):
            if len(names) > 1:
                errors.append(f"[process] {proc} would load {fam} twice: {', '.join(sorted(names))}")
        print(f"  process {proc}: {len(visited)} ELF, families "
              + ", ".join(f"{f}={'/'.join(sorted(n))}" for f, n in sorted(fams.items())))
    return errors


def packages_after_swap(packages_dir: str):
    """Pro packages kept after the swap, and the files of the replaced ones."""
    others: Dict[str, Tuple[Dict[str, bytes], Dict[str, str]]] = {}
    replaced_files: Dict[str, str] = {}
    seen = set()
    vers = source_versions()
    for dirpath, _, names in os.walk(packages_dir):
        for n in sorted(names):
            if not n.endswith(".ipk"):
                continue
            control, files, links = read_ipk(os.path.join(dirpath, n))
            pkg = control.get("Package", n)
            if pkg in PACKAGES and control.get("Version") == package_version(pkg, vers):
                seen.add(pkg)  # already the new build (packages/ swapped)
                continue
            if pkg in REPLACED:
                seen.add(pkg)
                for rel in list(files) + list(links):
                    replaced_files[rel] = pkg
            elif pkg not in PACKAGES:
                others[pkg] = (files, links)
    if not seen:
        print(f"  note: no web stack package in {packages_dir}")
    return others, replaced_files


def swap(packages_dir: str, new_dir: str, use_git: bool) -> List[str]:
    """Replace the REPLACED packages of packages_dir by the .ipk files of new_dir (into
    packages_dir/luci/, where the web stack lives). With use_git the index follows, so that
    `git ls-files` (tests/vm/router_vm_test.py payload) sees the swapped set."""
    import shutil
    import subprocess
    removed = []
    for dirpath, _, names in os.walk(packages_dir):
        for n in sorted(names):
            p = os.path.join(dirpath, n)
            # the old packages, and the new ones of an earlier swap (idempotent: CI rebuilds them)
            if n.endswith(".ipk") and read_ipk(p)[0].get("Package") in set(REPLACED) | set(PACKAGES):
                if use_git:
                    subprocess.run(["git", "rm", "-q", "--cached", p], check=True)
                os.remove(p)
                removed.append(n)
    dest = os.path.join(packages_dir, "luci")
    os.makedirs(dest, exist_ok=True)
    for n in sorted(os.listdir(new_dir)):
        if n.endswith(".ipk"):
            shutil.copy2(os.path.join(new_dir, n), os.path.join(dest, n))
            if use_git:
                subprocess.run(["git", "add", "-f", os.path.join(dest, n)], check=True)
    return removed


def main(argv: Optional[Iterable[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    pk = sub.add_parser("package", help="build the .ipk files from the install trees")
    pk.add_argument("--root", required=True)
    pk.add_argument("--out-dir", required=True)
    ck = sub.add_parser("check", help="run the gates on the install trees")
    ck.add_argument("--root", required=True)
    ck.add_argument("--packages-dir", default="", help="packages/ of this repository (enables gates 5 and 6)")
    sw = sub.add_parser("swap", help="replace the old web stack packages in packages/ by the new .ipk files")
    sw.add_argument("--packages-dir", required=True)
    sw.add_argument("--new", required=True, help="directory with the new .ipk files")
    sw.add_argument("--git", action="store_true", help="also update the git index (CI checkout only)")
    vc = sub.add_parser("verify-committed", help="the committed new .ipk files equal a fresh build")
    vc.add_argument("--packages-dir", required=True)
    vc.add_argument("--built", required=True)
    args = ap.parse_args(list(argv) if argv is not None else None)

    if args.cmd == "swap":
        removed = swap(args.packages_dir, args.new, args.git)
        print(f"removed {len(removed)}: {', '.join(removed)}")
        names = {n.split('_')[0] for n in removed}
        if not (set(REPLACED) <= names or set(PACKAGES) <= names):
            print(f"ERR: {args.packages_dir} holds neither the old nor the new web stack: {sorted(names)}")
            return 1
        return 0

    if args.cmd == "verify-committed":
        # Reproducibility gate: the committed .ipk files are byte-identical to this build.
        import hashlib
        built = {n: hashlib.sha256(open(os.path.join(args.built, n), "rb").read()).hexdigest()
                 for n in os.listdir(args.built) if n.endswith(".ipk")}
        committed = {}
        for dirpath, _, names in os.walk(args.packages_dir):
            for n in names:
                if n.endswith(".ipk") and n.split("_")[0] in PACKAGES:
                    committed[n] = hashlib.sha256(open(os.path.join(dirpath, n), "rb").read()).hexdigest()
        bad = sorted(set(built) ^ set(committed)) + sorted(n for n in built if n in committed and built[n] != committed[n])
        for n in sorted(built):
            print(f"{built[n]}  {n}  {'same' if committed.get(n) == built[n] else 'DIFFERENT'}")
        if bad:
            print(f"ERR: committed web stack differs from this build: {bad}")
            return 1
        print(f"{len(built)} committed .ipk files are byte-identical to this build")
        return 0

    if args.cmd == "package":
        mtime = int(os.environ.get("SOURCE_DATE_EPOCH", bp.DEFAULT_SOURCE_DATE_EPOCH))
        for out in build_ipks(args.root, args.out_dir, mtime):
            print(f"{os.path.getsize(out):>8} {os.path.basename(out)}")
        return 0

    new = load_trees(args.root)
    unknown = sorted(set(new) - set(PACKAGES))
    if unknown:
        print(f"ERR: install trees without a package definition: {unknown}")
        return 1
    others = replaced = None
    if args.packages_dir:
        others, replaced = packages_after_swap(args.packages_dir)
    errors = check_set(new, others, replaced)
    for e in errors:
        print("FAIL " + e)
    print(f"{len(new)} packages checked: " + ("PASS" if not errors else f"{len(errors)} failure(s)"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
