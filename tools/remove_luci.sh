#!/bin/sh
# Tenda's 4.9 system only, legacy since 2026-12-21: the Linux 6.12 image does not use this script.
# Safely inspect or remove classic LuCI from /overlay while preserving every
# runtime dependency required by /pro/ (lua, liblua, nixio, rpcd, uhttpd, libubus).
#
# Usage:
#   sh tools/remove_luci.sh            # --dry-run (default, makes zero changes)
#   sh tools/remove_luci.sh --apply    # remove classic LuCI files from /overlay

MODE="dry-run"
if [ "${1:-}" = "--apply" ]; then
	MODE="apply"
elif [ -n "${1:-}" ] && [ "$1" != "--dry-run" ]; then
	echo "Usage: $0 [--dry-run|--apply]" >&2
	exit 2
fi

# Strictly LuCI-only paths inside /overlay/upper.
# NEVER remove: /usr/bin/lua, /usr/lib/liblua*, /usr/lib/lua/nixio*,
#               /sbin/rpcd, /usr/sbin/uhttpd, /usr/lib/uhttpd_ubus.so,
#               /lib/libubus.so.20210603, /usr/libexec/rpcd/i29pro, /www/pro.
TARGETS="
/overlay/upper/www/luci-static
/overlay/upper/www/cgi-bin/luci
/overlay/upper/usr/lib/lua/luci
/overlay/upper/usr/lib/rpcd/luci.so
/overlay/upper/usr/libexec/cgi-io
/overlay/upper/usr/lib/liblucihttp.so.0.1
/overlay/upper/usr/lib/liblucihttp.so.0
/overlay/upper/usr/lib/lua/lucihttp.so
/overlay/upper/usr/bin/luci-bwc
/overlay/upper/usr/share/luci
"

echo "=== LuCI removal ($MODE) ==="
TOTAL_KB=0
for p in $TARGETS; do
	if [ -e "$p" ] || [ -L "$p" ]; then
		kb=$(du -sk "$p" 2>/dev/null | awk '{print $1}')
		kb=${kb:-0}
		TOTAL_KB=$((TOTAL_KB + kb))
		printf '  %6s KiB  %s\n' "$kb" "$p"
		if [ "$MODE" = "apply" ]; then
			rm -rf "$p"
		fi
	fi
done
echo "Total raw size: ${TOTAL_KB} KiB (~$((TOTAL_KB / 2)) KiB JFFS2)"
if [ "$MODE" = "dry-run" ]; then
	echo "Dry-run only. Re-run with --apply after confirming /pro/ covers everything you need."
else
	echo "Done. Restarting uhttpd and rpcd..."
	/etc/init.d/rpcd stop 2>/dev/null || true
	killall -9 rpcd 2>/dev/null || true
	/etc/init.d/rpcd start 2>/dev/null || true
	/etc/init.d/uhttpd restart 2>/dev/null || true
	df -k /overlay | tail -1
fi
