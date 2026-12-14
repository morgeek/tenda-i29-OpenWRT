#!/bin/sh
# Minimal POSIX ipk installer for Tenda i29 V1.0 (no opkg binary on device).
# Usage:
#   sh install_ipk.sh [--dry-run] [--keep-conf] <pkg1.ipk> [pkg2.ipk ...]
#     --keep-conf : like opkg, never overwrite an existing file listed in the package's
#                   `conffiles`; the packaged default is written next to it as <file>-opkg.
#                   Use it for re-installs/upgrades so hardening (e.g. dropbear key-only
#                   auth, DHCP, uhttpd) is not silently reverted to package defaults.
set -e

DRY=0
KEEP_CONF=0
while [ $# -gt 0 ]; do
	case "$1" in
		--dry-run) DRY=1; shift ;;
		--keep-conf) KEEP_CONF=1; shift ;;
		*) break ;;
	esac
done

[ $# -ge 1 ] || { echo "Usage: $0 [--dry-run] [--keep-conf] <file.ipk> [...]" >&2; exit 1; }

CONF_TMP=""
cleanup() {
	if [ -n "$CONF_TMP" ] && [ -d "$CONF_TMP" ]; then rm -rf "${CONF_TMP:?}"; fi
	return 0
}
trap cleanup EXIT INT TERM

# Lists conffiles of an ipk (absolute paths, one per line; empty if none).
ipk_conffiles() {
	tar -xzOf "$1" ./control.tar.gz | tar -xzOf - ./conffiles 2>/dev/null || true
}

for ipk in "$@"; do
	[ -f "$ipk" ] || { echo "ERR: missing $ipk" >&2; exit 1; }
	echo "=== Installing $ipk (dry_run=$DRY keep_conf=$KEEP_CONF) ==="
	if [ "$DRY" = "1" ]; then
		tar -xzOf "$ipk" ./data.tar.gz | tar -tz
		continue
	fi

	kept=""
	if [ "$KEEP_CONF" = "1" ]; then
		CONF_TMP=$(mktemp -d /tmp/i29_ipk_conf.XXXXXX)
		chmod 700 "$CONF_TMP"
		for cf in $(ipk_conffiles "$ipk"); do
			case "$cf" in /*) ;; *) continue ;; esac
			if [ -f "$cf" ]; then
				mkdir -p "$CONF_TMP$(dirname "$cf")"
				cp -p "$cf" "$CONF_TMP$cf"
				kept="$kept $cf"
			fi
		done
	fi

	tar -xzOf "$ipk" ./data.tar.gz | tar -xz -C /

	for cf in $kept; do
		if cmp -s "$CONF_TMP$cf" "$cf"; then
			continue
		fi
		mv "$cf" "$cf-opkg"
		cp -p "$CONF_TMP$cf" "$cf"
		echo "  kept existing $cf (package default saved as $cf-opkg)"
	done
	cleanup
	CONF_TMP=""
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
