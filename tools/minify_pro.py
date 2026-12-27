#!/usr/bin/env python3
"""Safe static asset minifier for luci-app-i29-pro/www/pro/.

Uses `esbuild` (when installed on PATH or `--use-esbuild` via `npx --yes esbuild`)
for full JS/CSS AST minification. The Python fallback minifies CSS and copies JS
and HTML unchanged. Always validates generated JS via `node --check`.
"""

import argparse
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
from typing import Optional

# Pinned: `npx --yes esbuild` would otherwise fetch and run whatever version is latest
# on npm at build time (supply chain). Keep in sync with build-firmware.yml.
ESBUILD_VERSION = "0.28.2"


def minify_css(txt: str) -> str:
    txt = re.sub(r"/\*.*?\*/", "", txt, flags=re.S)
    txt = re.sub(r"[ \t\r\n]+", " ", txt)
    txt = re.sub(r"\s*([{};,])\s*", r"\1", txt)
    txt = re.sub(r":\s+", ":", txt)
    txt = txt.replace(";}", "}")
    return txt.strip() + "\n"


def minify_html(txt: str) -> str:
    txt = re.sub(r"<!--.*?-->", "", txt, flags=re.S)
    txt = re.sub(r">\s+<", "><", txt)
    txt = re.sub(r"[ \t\r\n]+", " ", txt)
    return txt.strip() + "\n"


def run_esbuild(src_bytes: bytes, loader: str, allow_npx: bool) -> Optional[bytes]:
    esb = shutil.which("esbuild")
    if esb:
        cmd = [esb]
    elif allow_npx and shutil.which("npx"):
        cmd = ["npx", "--yes", f"esbuild@{ESBUILD_VERSION}"]
    else:
        return None

    args = cmd + ["--minify", f"--loader={loader}"]
    if loader == "js":
        args.append("--target=es2018")
    try:
        res = subprocess.run(args, input=src_bytes, capture_output=True, check=True, timeout=60)
        return res.stdout
    except (subprocess.SubprocessError, OSError):
        return None


def minify_dir(src_dir: str, dst_dir: str, use_esbuild: bool = False, write_gzip: bool = False) -> int:
    os.makedirs(dst_dir, exist_ok=True)
    tot_in = 0
    tot_out = 0
    js_files = []
    esb_used = False
    fallback_kinds = set()
    pending_html = []

    for name in sorted(os.listdir(src_dir)):
        if name.startswith("."):
            continue
        sp = os.path.join(src_dir, name)
        dp = os.path.join(dst_dir, name)
        if not os.path.isfile(sp):
            continue
        raw = open(sp, "rb").read()
        tot_in += len(raw)

        if name.endswith(".css"):
            eb = run_esbuild(raw, "css", use_esbuild)
            if eb is not None:
                out = eb
                esb_used = True
            else:
                out = minify_css(raw.decode("utf-8")).encode("utf-8")
                fallback_kinds.add("CSS (Python minification)")
            open(dp, "wb").write(out)
        elif name.endswith(".html"):
            pending_html.append((dp, raw))
            continue
        elif name.endswith(".js"):
            eb = run_esbuild(raw, "js", use_esbuild)
            if eb is not None:
                out = eb
                esb_used = True
            else:
                out = raw
                fallback_kinds.add("JS (copied unchanged)")
            open(dp, "wb").write(out)
            js_files.append(dp)
        elif name.endswith(".json"):
            out = json.dumps(json.loads(raw.decode("utf-8")), separators=(",", ":")).encode("utf-8")
            open(dp, "wb").write(out)
        elif name.endswith(".svg"):
            out = minify_html(raw.decode("utf-8")).encode("utf-8")
            open(dp, "wb").write(out)
        else:
            shutil.copy2(sp, dp)
            out = raw
        tot_out += len(out)

    for dp, raw in pending_html:
        if esb_used:
            out = minify_html(raw.decode("utf-8")).encode("utf-8")
        else:
            out = raw
            fallback_kinds.add("HTML (copied unchanged)")
        open(dp, "wb").write(out)
        tot_out += len(out)

    gz_count = 0
    gz_in = 0
    gz_out = 0
    if write_gzip:
        for name in sorted(os.listdir(dst_dir)):
            if name.startswith(".") or not name.endswith((".css", ".js", ".html", ".svg", ".json")):
                continue
            dp = os.path.join(dst_dir, name)
            if not os.path.isfile(dp):
                continue
            raw = open(dp, "rb").read()
            gz = gzip.compress(raw, compresslevel=9, mtime=0)
            if len(gz) < len(raw):
                open(dp + ".gz", "wb").write(gz)
                gz_count += 1
                gz_in += len(raw)
                gz_out += len(gz)

    node = shutil.which("node")
    if node:
        for jf in js_files:
            subprocess.run([node, "--check", jf], check=True)

    saved = tot_in - tot_out
    pct = (saved * 100.0 / tot_in) if tot_in else 0.0
    mode = "esbuild" if esb_used else "python fallback"
    if esb_used and fallback_kinds:
        mode = "esbuild + fallback"
    print(f"Minified ({mode}) {src_dir} -> {dst_dir}: {tot_in:,} B -> {tot_out:,} B (saved {saved:,} B, {pct:.1f}%)")
    if gz_count:
        gpct = ((gz_in - gz_out) * 100.0 / gz_in) if gz_in else 0.0
        print(f"Pre-compressed {gz_count} file(s) (.gz): {gz_in:,} B -> {gz_out:,} B (saved {gz_in - gz_out:,} B, {gpct:.1f}%)")
    if fallback_kinds:
        print("Fallback used: " + ", ".join(sorted(fallback_kinds)))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Safely minify /pro/ web console assets")
    ap.add_argument("--use-esbuild", action="store_true", help="Invoke `npx --yes esbuild` if `esbuild` is not already in PATH")
    ap.add_argument("--gzip", action="store_true", help="Also emit deterministic .gz sidecar files (mtime=0) when smaller")
    ap.add_argument("src_dir", help="Source directory (e.g. luci-app-i29-pro/www/pro)")
    ap.add_argument("dst_dir", help="Destination directory for minified assets")
    args = ap.parse_args()
    return minify_dir(args.src_dir, args.dst_dir, use_esbuild=args.use_esbuild, write_gzip=args.gzip)


if __name__ == "__main__":
    sys.exit(main())
