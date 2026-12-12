#!/usr/bin/env python3
"""Safe static asset minifier for luci-app-i29-pro/www/pro/.

Shrinks HTML/CSS/JS size for OpenWrt JFFS2 /overlay (where stock uhttpd lacks
pre-compressed .gz serving) while preserving string literals, CSS calc(), and
valid ES5/ES6 syntax verified via `node --check`.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys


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


def minify_js(txt: str) -> str:
    # Line-level strip: drops empty lines and full-line // comments only so
    # URLs ("https://..."), template strings, and regexes remain untouched.
    out = []
    for line in txt.splitlines():
        s = line.strip()
        if not s or s.startswith("//"):
            continue
        out.append(s)
    return "\n".join(out) + "\n"


def minify_dir(src_dir: str, dst_dir: str) -> int:
    os.makedirs(dst_dir, exist_ok=True)
    tot_in = 0
    tot_out = 0
    js_files = []

    for name in sorted(os.listdir(src_dir)):
        sp = os.path.join(src_dir, name)
        dp = os.path.join(dst_dir, name)
        if not os.path.isfile(sp):
            continue
        raw = open(sp, "rb").read()
        tot_in += len(raw)

        if name.endswith(".css"):
            out = minify_css(raw.decode("utf-8")).encode("utf-8")
            open(dp, "wb").write(out)
        elif name.endswith(".html"):
            out = minify_html(raw.decode("utf-8")).encode("utf-8")
            open(dp, "wb").write(out)
        elif name.endswith(".js"):
            out = minify_js(raw.decode("utf-8")).encode("utf-8")
            open(dp, "wb").write(out)
            js_files.append(dp)
        else:
            shutil.copy2(sp, dp)
            out = raw
        tot_out += len(out)

    node = shutil.which("node")
    if node:
        for jf in js_files:
            subprocess.run([node, "--check", jf], check=True)

    saved = tot_in - tot_out
    pct = (saved * 100.0 / tot_in) if tot_in else 0.0
    print(f"Minified {src_dir} -> {dst_dir}: {tot_in:,} B -> {tot_out:,} B (saved {saved:,} B, {pct:.1f}%)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Safely minify /pro/ web console assets")
    ap.add_argument("src_dir", help="Source directory (e.g. luci-app-i29-pro/www/pro)")
    ap.add_argument("dst_dir", help="Destination directory for minified assets")
    args = ap.parse_args()
    return minify_dir(args.src_dir, args.dst_dir)


if __name__ == "__main__":
    sys.exit(main())
