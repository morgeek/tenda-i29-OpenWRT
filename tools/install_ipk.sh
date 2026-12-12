#!/bin/sh
# Minimal POSIX ipk installer for Tenda i29 V1.0 (no opkg binary on device).
# Usage:
#   sh install_ipk.sh [--dry-run] <pkg1.ipk> [pkg2.ipk ...]
set -e

DRY=0
if [ "$1" = "--dry-run" ]; then
	DRY=1
	shift
fi

[ $# -ge 1 ] || { echo "Usage: $0 [--dry-run] <file.ipk> [...]" >&2; exit 1; }

for ipk in "$@"; do
	[ -f "$ipk" ] || { echo "ERR: missing $ipk" >&2; exit 1; }
	echo "=== Installing $ipk (dry_run=$DRY) ==="
	if [ "$DRY" = "1" ]; then
		tar -xzOf "$ipk" ./data.tar.gz | tar -tz
	else
		tar -xzOf "$ipk" ./data.tar.gz | tar -xz -C /
	fi
done

# Ensure dropbear multi-call symlinks exist when dropbear is installed
if [ "$DRY" = "0" ] && [ -x /usr/sbin/dropbear ]; then
	for link in /usr/bin/dropbearkey /usr/bin/dbclient /usr/bin/ssh /usr/bin/scp; do
		[ -e "$link" ] || ln -sf /usr/sbin/dropbear "$link"
	done
	mkdir -p /etc/dropbear
	chmod 700 /etc/dropbear
fi

echo "Done."
