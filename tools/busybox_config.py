#!/usr/bin/env python3
"""Generate a BusyBox .config for the i29: OpenWrt defaults plus every stock applet (M6).

The stock rootfs ships BusyBox 1.30.1 with 131 applet links (tools/busybox_stock_applets.txt,
taken from the factory image). A newer BusyBox must keep every one of them, or a stock or Tenda
script breaks. This tool:

1. reads OpenWrt's package/utils/busybox/Config-defaults.in (the BUSYBOX_DEFAULT_* symbols of the
   pinned OpenWrt release) and turns each default into a CONFIG_* line, as OpenWrt's
   Build/Configure does;
2. forces on the Kconfig symbol of every stock applet;
3. writes the .config. The caller then runs `yes n | make oldconfig`, again as OpenWrt does.

After the build, `--check-list` compares the applet list printed by the new binary
(`busybox --list`, run under qemu-mips) with the stock list, and fails on any missing applet.
Standard library only.
"""

import argparse
import os
import re
import sys
from typing import Dict, Iterable, List, Set

# Applet name -> Kconfig symbol, where the symbol is not simply the upper-cased name.
SPECIAL = {
    "[": "TEST1",
    "[[": "TEST2",
    "sh": "SH_IS_ASH",
    "ash": "ASH",
    "start-stop-daemon": "START_STOP_DAEMON",
    "sysctl": "BB_SYSCTL",  # BusyBox prefixes the symbol to avoid a clash with the kernel's SYSCTL
}

# Symbols forced on besides the applets. BUSYBOX = the "busybox" applet itself: without it
# "busybox <applet>" and "busybox --list" fail (OpenWrt 25.12 leaves it off), and stock or Tenda
# scripts may call BusyBox that way.
# FEATURE_TFTP_GET/PUT: tftp and tftpd are compiled out unless one of them is on.
EXTRA_ON = ["BUSYBOX", "FEATURE_TFTP_GET", "FEATURE_TFTP_PUT"]

# Conditions that appear in "default y if <cond>" lines of Config-defaults.in, and their value for
# the i29 (lantiq xrx500, IPv6 enabled in the stock image).
CONDITIONS = {"IPV6": True, "TARGET_bcm53xx": False}


def applet_symbol(applet: str) -> str:
    """Kconfig symbol (without CONFIG_) for an applet name."""
    if applet in SPECIAL:
        return SPECIAL[applet]
    return re.sub(r"[^A-Za-z0-9]", "_", applet).upper()


def parse_defaults(text: str) -> Dict[str, str]:
    """Parse Config-defaults.in into {SYMBOL: value}. Value is 'y', 'n', or the literal default."""
    out: Dict[str, str] = {}
    sym = None
    for raw in text.splitlines():
        line = raw.strip()
        m = re.match(r"config BUSYBOX_DEFAULT_(\w+)$", line)
        if m:
            sym = m.group(1)
            continue
        if sym is None or not line.startswith("default "):
            continue
        val = line[len("default "):].strip()
        cond = None
        m = re.match(r"(.*?)\s+if\s+(\w+)$", val)
        if m:
            val, cond = m.group(1).strip(), m.group(2)
        if cond is not None:
            if cond not in CONDITIONS:
                raise ValueError(f"unknown condition {cond!r} for {sym}")
            if not CONDITIONS[cond]:
                continue  # condition false: keep looking (a later plain default may follow)
        if sym not in out:
            out[sym] = val
    return out


def render_config(defaults: Dict[str, str], force_on: Iterable[str]) -> str:
    forced = set(force_on)
    lines: List[str] = []
    for sym in sorted(set(defaults) | forced):
        val = "y" if sym in forced else defaults[sym]
        if val == "y":
            lines.append(f"CONFIG_{sym}=y")
        elif val == "n":
            lines.append(f"# CONFIG_{sym} is not set")
        else:
            lines.append(f"CONFIG_{sym}={val}")
    return "\n".join(lines) + "\n"


def read_applets(path: str) -> List[str]:
    """Stock applet list: one installed path per line (bin/ash, usr/bin/[ ...)."""
    names = []
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#"):
            names.append(os.path.basename(line))
    return sorted(set(names))


def missing_applets(stock: Iterable[str], built: Iterable[str]) -> List[str]:
    have: Set[str] = {a.strip() for a in built if a.strip()}
    return sorted(a for a in stock if a not in have)


def check_config(config_text: str, symbols: Iterable[str]) -> List[str]:
    """Symbols that oldconfig dropped (not '=y' in the final .config)."""
    on = set(re.findall(r"^CONFIG_(\w+)=y$", config_text, re.M))
    return sorted(s for s in symbols if s not in on)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--defaults", help="OpenWrt package/utils/busybox/Config-defaults.in")
    ap.add_argument("--applets", required=True, help="stock applet list (tools/busybox_stock_applets.txt)")
    ap.add_argument("--out", help="write the generated .config here")
    ap.add_argument("--check-config", help="final .config after oldconfig: every forced applet must be =y")
    ap.add_argument("--check-list", help="output of 'busybox --list' from the new binary")
    args = ap.parse_args()

    applets = read_applets(args.applets)
    symbols = [applet_symbol(a) for a in applets] + EXTRA_ON

    if args.defaults and args.out:
        defaults = parse_defaults(open(args.defaults, encoding="utf-8").read())
        if len(defaults) < 500:
            print(f"ERROR: only {len(defaults)} defaults parsed", file=sys.stderr)
            return 1
        extra = [s for s in symbols if defaults.get(s) != "y"]
        open(args.out, "w", encoding="utf-8", newline="\n").write(render_config(defaults, symbols))
        print(f"{len(defaults)} OpenWrt defaults, {len(applets)} stock applets, "
              f"{len(extra)} forced on beyond the defaults: {' '.join(sorted(extra))}")

    rc = 0
    if args.check_config:
        dropped = check_config(open(args.check_config, encoding="utf-8").read(), symbols)
        if dropped:
            print("ERROR: applet symbols not enabled after oldconfig: " + " ".join(dropped), file=sys.stderr)
            rc = 1
        else:
            print(f"OK: all {len(symbols)} applet symbols enabled in the final .config")
    if args.check_list:
        miss = missing_applets(applets, open(args.check_list, encoding="utf-8").read().split())
        if miss:
            print("ERROR: stock applets missing from the new binary: " + " ".join(miss), file=sys.stderr)
            rc = 1
        else:
            print(f"OK: the new binary provides all {len(applets)} stock applets")
    return rc


if __name__ == "__main__":
    sys.exit(main())
