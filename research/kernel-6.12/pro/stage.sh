#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Lays out the files of the i29-pro package for Linux 6.12 from this repository: one source for the stock image and this one.
#   sh stage.sh <this repository> <destination root>
# Used by port/apply.sh (the image) and tests/integration/pro612_stack_it.sh (the same files on a real OpenWrt 25.12).
# The files that only Tenda's 4.9 system needed (HTTPS guard, first start, button, LuCI entry) are on the branch legacy.
set -eu
src=$1/luci-app-i29-pro
dst=$2
put() { mkdir -p "$dst/$(dirname "$2")"; cp "$src/$2" "$dst/$2"; chmod "$1" "$dst/$2"; }

put 755 usr/libexec/rpcd/i29pro
for f in "$src"/usr/libexec/i29pro/*.lua; do
	[ -f "$f" ] && put 644 "usr/libexec/i29pro/${f##*/}"
done
put 755 usr/libexec/i29-rdns.sh
put 755 usr/libexec/i29-cfgexport
put 644 usr/share/rpcd/acl.d/luci-app-i29-pro.json
put 644 usr/share/rpcd/acl.d/luci-app-i29-pro-viewer.json
put 755 etc/init.d/i29-rollback
put 755 etc/init.d/i29prod
put 755 www/cgi-bin/metrics
put 755 www/cgi-bin/status.json
put 755 www/cgi-bin/fw-upload
put 755 www/cgi-bin/fw-download
# The LED rules of the stock system (white solid = all good, white blinking = no internet, blue = slow cable or alert,
# "find me" from /pro/) and its health checks, 6.12 versions where /etc/i29pro_platform says "owrt": --led every minute
# and the checks every 5 minutes from cron (94-i29-health), --locate from i29pro.
mkdir -p "$dst/usr/sbin"
cp "$1/tools/i29-health-guard.sh" "$dst/usr/sbin/i29-health-guard.sh"
chmod 755 "$dst/usr/sbin/i29-health-guard.sh"
if command -v python3 >/dev/null 2>&1 && [ -f "$1/tools/minify_pro.py" ]; then
	mkdir -p "$dst/www/pro"
	python3 "$1/tools/minify_pro.py" --gzip "$src/www/pro" "$dst/www/pro"
	chmod 644 "$dst"/www/pro/*
else
	for f in "$src"/www/pro/*; do put 644 "www/pro/${f##*/}"; done
fi

# The address of the router alone opens /pro/.
cat > "$dst/www/index.html" <<'EOF'
<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>i29 Pro</title><meta http-equiv="refresh" content="0; url=/pro/"></head>
<body><a href="/pro/">i29 Pro</a></body></html>
EOF
chmod 644 "$dst/www/index.html"

# Marks the backups made here: their settings do not fit the stock system, nor the other way round.
echo owrt > "$dst/etc/i29pro_platform"
chmod 644 "$dst/etc/i29pro_platform"
# The commit of the image, which /pro/ shows (G10): "which image has this i29" had no answer but the day of the build. Not in
# /etc: an upgrade keeps /etc/i29pro_*
commit=${I29_COMMIT:-$(git -C "$1" rev-parse HEAD 2>/dev/null || true)}
case $commit in ""|*[!0-9a-f]*) commit=unknown ;; esac
mkdir -p "$dst/usr/share/i29-pro"
echo "$commit" > "$dst/usr/share/i29-pro/commit"
chmod 644 "$dst/usr/share/i29-pro/commit"
# VLAN settings of /pro/, same file as on the stock system. Off. Present from the start, so that the Config Guard
# has something to go back to.
mkdir -p "$dst/etc/config"
cat > "$dst/etc/config/vlan" <<'EOF'
config vlan 'global'
	option enable '0'
	option lan0_trunkflag '1'
	option lan0_vlanid '1'
	option lan1_trunkflag '0'
	option lan1_vlanid '1'
	option trunk_port 'lan0'

config vlan 'mgr_vlan'
	option vlanid '1'
	option pvid '1'
EOF
chmod 644 "$dst/etc/config/vlan"

# Kept by sysupgrade. Without this an upgrade would drop the 2FA secret, and with it the second factor, without a word.
mkdir -p "$dst/lib/upgrade/keep.d"
cat > "$dst/lib/upgrade/keep.d/i29-pro" <<'EOF'
/etc/i29pro_*
/etc/i29acme*
/etc/hostapd.psk.*
EOF
chmod 644 "$dst/lib/upgrade/keep.d/i29-pro"
