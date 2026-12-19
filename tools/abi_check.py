#!/usr/bin/env python3
"""Same-SONAME ABI check for a rebuilt shared library (M6).

Proprietary i29 binaries (Intel Wi-Fi tools, Tenda daemons) link against the stock open-source
libraries. A newer build may replace a library only if it keeps the SONAME and still exports every
symbol the stock one exported, with the same symbol version.

The baselines in tools/abi/<soname>.syms were extracted from the factory image
(US_i29V1.0in_V1.0.0.8(1975)) with the same readelf filter as below: defined GLOBAL/WEAK
dynamic symbols, one per line, as readelf prints them ("name", "name@@VER" or "name@VER").
Text only: no vendor bytes.

Usage: abi_check.py --baseline tools/abi/libz.so.1.syms --lib build/libz.so.1.3.2
Exit 1 when the SONAME differs or a stock symbol or symbol version is missing.
"""

import argparse
import os
import re
import subprocess
import sys
from typing import Dict, Iterable, List, Optional, Set, Tuple

KEEP_TYPES = {"FUNC", "OBJECT", "TLS", "NOTYPE"}
KEEP_BINDS = {"GLOBAL", "WEAK"}


def exported_symbols(readelf_out: str) -> Set[str]:
    """Defined GLOBAL/WEAK dynamic symbols from `readelf -D -s -W` (or --dyn-syms) output."""
    out: Set[str] = set()
    for line in readelf_out.splitlines():
        f = line.split()
        # Num: Value Size Type Bind Vis Ndx Name
        if len(f) < 8 or not f[0].rstrip(":").isdigit():
            continue
        typ, bind, ndx, name = f[3], f[4], f[6], f[7]
        if ndx == "UND" or bind not in KEEP_BINDS or typ not in KEEP_TYPES or not name:
            continue
        out.add(name)
    return out


def split_version(sym: str) -> Tuple[str, Optional[str]]:
    m = re.match(r"^([^@]+)@@?(.+)$", sym)
    return (m.group(1), m.group(2)) if m else (sym, None)


def compare(baseline: Iterable[str], new: Iterable[str]) -> Tuple[List[str], List[str], int]:
    """Return (missing names, version mismatches, number of symbols added)."""
    new_map: Dict[str, Set[Optional[str]]] = {}
    for s in new:
        n, v = split_version(s)
        new_map.setdefault(n, set()).add(v)
    base_names: Set[str] = set()
    missing: List[str] = []
    mismatched: List[str] = []
    baseline = list(baseline)
    # Version-definition symbols (e.g. "ZLIB_1.2.0" as an ABS symbol) depend on the linker
    # version, not on the ABI: the version itself is checked through the versioned symbols.
    tags = {split_version(s)[1] for s in baseline} - {None}
    for s in baseline:
        n, v = split_version(s)
        if v is None and n in tags:
            continue
        base_names.add(n)
        if n not in new_map:
            missing.append(s)
        elif v is not None and v not in new_map[n]:
            mismatched.append(f"{s} (new: {', '.join(sorted(str(x) for x in new_map[n]))})")
    added = len(set(new_map) - base_names)
    return sorted(missing), sorted(mismatched), added


def soname_of(readelf_d: str) -> Optional[str]:
    m = re.search(r"\(SONAME\)\s+Library soname: \[([^\]]+)\]", readelf_d)
    return m.group(1) if m else None


def read_baseline(path: str) -> List[str]:
    return [l.strip() for l in open(path, encoding="utf-8") if l.strip() and not l.startswith("#")]


def main() -> int:
    ap = argparse.ArgumentParser(description="Same-SONAME ABI check against a stock export list")
    ap.add_argument("--baseline", required=True, help="tools/abi/<soname>.syms")
    ap.add_argument("--lib", required=True, help="rebuilt shared library")
    ap.add_argument("--readelf", default="readelf")
    args = ap.parse_args()

    want_soname = os.path.basename(args.baseline)[: -len(".syms")]
    dyn = subprocess.check_output([args.readelf, "-d", args.lib], text=True)
    soname = soname_of(dyn)
    # --dyn-syms needs section headers (a rebuilt library keeps them) and prints symbol versions.
    # "-D -s" works on sstripped files but may print the hash-bucket form without versions, so it
    # is only the fallback (the stock baselines were taken that way from sstripped files).
    syms = exported_symbols(subprocess.check_output([args.readelf, "--dyn-syms", "-W", args.lib], text=True))
    if not syms:
        syms = exported_symbols(subprocess.check_output([args.readelf, "-D", "-s", "-W", args.lib], text=True))
    missing, mismatched, added = compare(read_baseline(args.baseline), syms)

    rc = 0
    if soname != want_soname:
        print(f"ERROR: SONAME {soname!r}, stock is {want_soname!r}", file=sys.stderr)
        rc = 1
    if missing:
        print(f"ERROR: {len(missing)} stock symbols missing: {' '.join(missing[:40])}", file=sys.stderr)
        rc = 1
    if mismatched:
        print(f"ERROR: {len(mismatched)} symbol versions changed: {'; '.join(mismatched[:20])}", file=sys.stderr)
        rc = 1
    if rc == 0:
        print(f"ABI OK: {args.lib} SONAME {soname}, all {len(read_baseline(args.baseline))} stock "
              f"exports present, {added} added")
    return rc


if __name__ == "__main__":
    sys.exit(main())
