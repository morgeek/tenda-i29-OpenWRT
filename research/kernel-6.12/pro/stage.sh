#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Lays out the files of the i29-pro package for Linux 6.12 from this repository: one source for the stock image and this one.
#   sh stage.sh <this repository> <destination root>
# Used by port/apply.sh (the image) and tests/integration/pro612_stack_it.sh (the same files on a real OpenWrt 25.12).
#
# Left out, because they are for the stock system only: i29prod and its init script (task T28), i29-https-guard,
# 99-i29-pro-init and rc.button/reset (stock LED names; OpenWrt has its own), and the LuCI entry (no LuCI in this image).
set -eu
src=$1/luci-app-i29-pro
dst=$2
put() { mkdir -p "$dst/$(dirname "$2")"; cp "$src/$2" "$dst/$2"; chmod "$1" "$dst/$2"; }

put 755 usr/libexec/rpcd/i29pro
put 755 usr/libexec/i29-rdns.sh
put 644 usr/share/rpcd/acl.d/luci-app-i29-pro.json
put 755 etc/init.d/i29-rollback
put 755 www/cgi-bin/metrics
put 755 www/cgi-bin/status.json
for f in "$src"/www/pro/*; do put 644 "www/pro/${f##*/}"; done

# The address of the router alone opens /pro/.
cat > "$dst/www/index.html" <<'EOF'
<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>i29 Pro</title><meta http-equiv="refresh" content="0; url=/pro/"></head>
<body><a href="/pro/">i29 Pro</a></body></html>
EOF
chmod 644 "$dst/www/index.html"

# Kept by sysupgrade. Without this an upgrade would drop the 2FA secret, and with it the second factor, without a word.
mkdir -p "$dst/lib/upgrade/keep.d"
cat > "$dst/lib/upgrade/keep.d/i29-pro" <<'EOF'
/etc/i29pro_*
/etc/i29acme*
EOF
chmod 644 "$dst/lib/upgrade/keep.d/i29-pro"
