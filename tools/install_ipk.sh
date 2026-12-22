#!/bin/sh
# Tenda's 4.9 system only, legacy since 2026-12-21: the Linux 6.12 image does not use this script.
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

WORK=""
cleanup() {
	if [ -n "$WORK" ] && [ -d "$WORK" ]; then rm -rf "${WORK:?}"; fi
	return 0
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# Lists conffiles of an ipk (absolute paths, one per line; empty if none).
ipk_conffiles() {
	tar -xzOf "$1" ./control.tar.gz | tar -xzOf - ./conffiles 2>/dev/null || true
}

mode_of() { ls -ld "$1" | cut -c1-10; }

same_file() { # $1 = packaged, $2 = installed
	if [ -L "$1" ]; then
		[ -L "$2" ] && [ "$(readlink "$1")" = "$(readlink "$2")" ]
	else
		[ -f "$2" ] && [ ! -L "$2" ] && [ "$(mode_of "$1")" = "$(mode_of "$2")" ] && cmp -s "$1" "$2"
	fi
}

# The flash is written file by file, and each file is replaced in one step (copy next to it, then
# rename): a power cut or a full overlay leaves the previous version, never half a file.
# Identical files are not written at all, so an unchanged SSH server is never put at risk.
for ipk in "$@"; do
	[ -f "$ipk" ] || { echo "ERR: missing $ipk" >&2; exit 1; }
	echo "=== Installing $ipk (dry_run=$DRY keep_conf=$KEEP_CONF) ==="
	if [ "$DRY" = "1" ]; then
		tar -xzOf "$ipk" ./data.tar.gz | tar -tz
		continue
	fi

	WORK=$(mktemp -d /tmp/i29_ipk.XXXXXX)
	chmod 700 "$WORK"
	mkdir "$WORK/stage"
	# In two steps: in a pipe, the failure of the first tar (truncated package) would be lost.
	tar -xzOf "$ipk" ./data.tar.gz > "$WORK/data.tgz"
	tar -xzf "$WORK/data.tgz" -C "$WORK/stage"
	: > "$WORK/conffiles"
	[ "$KEEP_CONF" = "0" ] || ipk_conffiles "$ipk" > "$WORK/conffiles"

	( cd "$WORK/stage" && find . -type d ) | while read -r d; do
		[ -d "/$d" ] || mkdir -p "/$d" || exit 1
	done
	( cd "$WORK/stage" && find . ! -type d ) | while read -r f; do
		f=${f#./}
		src="$WORK/stage/$f"
		dst="/$f"
		same_file "$src" "$dst" && continue
		if [ -f "$dst" ] && grep -qxF "$dst" "$WORK/conffiles"; then
			cmp -s "$src" "$dst" && continue	# only the mode differs: the admin's choice
			echo "  kept existing $dst (package default saved as $dst-opkg)"
			dst="$dst-opkg"
		elif [ -d "$dst" ] && [ ! -L "$dst" ]; then
			echo "ERR: $dst is a directory, the package has a file" >&2
			exit 1
		fi
		# `mv` onto a link to a directory would move the file INTO that directory.
		if [ -L "$dst" ] && [ -d "$dst" ]; then rm -f "${dst:?}"; fi
		rm -f "${dst:?}.i29new"
		if ! cp -dp "$src" "$dst.i29new" || ! mv -f "$dst.i29new" "$dst"; then
			rm -f "${dst:?}.i29new"
			echo "ERR: could not write $dst (flash full?): the previous file is unchanged" >&2
			exit 1
		fi
	done
	cleanup
	WORK=""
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
