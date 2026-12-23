#!/bin/sh
# Safety net around Path A installs and upgrades. Touches /overlay only: never the boot loader,
# the kernel, the calibration data or /rom.
#
# Run ON THE ROUTER as root:
#   sh overlay_guard.sh check <repo-dir> [extra...] packages readable + enough free space (no flash write)
#                                                 extra: more .ipk files, or directories of them (CI
#                                                 artifacts: busybox, zlib, libnl, i29prod binary), that
#                                                 will be installed too and must be counted
#                                                 --freed <dir>: packages removed before the install;
#                                                 the room of their exact copies in /overlay is counted
#   sh overlay_guard.sh backup [file]             full copy of /overlay into RAM (no flash write)
#   sh overlay_guard.sh restore <file> <sha256> [--no-reboot]
#                                                 put /overlay back exactly as it was, then reboot
#
# The backup holds secrets (password hash, Wi-Fi keys, SSH host keys, tokens): keep it private,
# and never commit it. /tmp is RAM: the copy on your PC is the only one that survives a reboot.
# `restore` writes only what differs, so an untouched SSH server stays untouched, and it can be
# run again if it was interrupted.
# Tenda's 4.9 system only, legacy since 2026-12-21: the Linux 6.12 image does not use this script.
#
# Every removal below uses ${var:?}: an empty variable stops the script instead of aiming at "/".

set -e
PATH=/usr/sbin:/usr/bin:/sbin:/bin

OVERLAY=${I29_OVERLAY:-/overlay}	# overridden by the tests only
DEFAULT_BACKUP=/tmp/i29-overlay-backup.tar.gz
MARGIN_KB=256	# kept free after the install: Config Guard snapshots, JFFS2 garbage collection

WORK=""
cleanup() {
	if [ -n "$WORK" ] && [ -d "$WORK" ]; then rm -rf "${WORK:?}"; fi
	return 0
}
trap cleanup EXIT
trap 'exit 130' INT TERM

die() { echo "ERR: $*" >&2; exit 1; }
usage() { sed -n '5,14s/^# \{0,1\}//p' "$0" >&2; exit 2; }
sha_of() { sha256sum "$1" | cut -d' ' -f1; }
mode_of() { ls -ld "$1" | cut -c1-10; }
free_kb() { df -k "$1" 2>/dev/null | awk 'NR>1 && NF>=4 {print $(NF-2); exit}'; }
gz_bytes() { gzip -c < "$1" | wc -c; }

require_overlay() {
	grep -q " $OVERLAY " /proc/mounts || die "$OVERLAY is not mounted: installing now would be lost at the next reboot"
	[ -d "$OVERLAY/upper" ] || die "$OVERLAY/upper not found: unexpected overlay layout"
}

new_work() {
	WORK=$(mktemp -d /tmp/i29_guard.XXXXXX)
	chmod 700 "$WORK"
}

# Adds the JFFS2 cost of every file under $1 that differs from the installed one ("new old path";
# new and old in bytes). A path given twice (repo + artifact of the same package) counts once: the last.
cost_of_tree() {
	( cd "$1" && find . ! -type d ) | while read -r f; do
		f=${f#./}
		[ -L "$1/$f" ] && { echo "200 0 $f"; continue; }
		[ -f "/$f" ] && [ ! -L "/$f" ] && cmp -s "$1/$f" "/$f" && continue
		old=0
		[ -f "$OVERLAY/upper/$f" ] && [ ! -L "$OVERLAY/upper/$f" ] && old=$(gz_bytes "$OVERLAY/upper/$f")
		echo "$(($(gz_bytes "$1/$f") + 200)) $old $f"
	done
}

# JFFS2 compresses 4 KiB pages one by one, so it needs more room than gzip on the whole file:
# count new files at JFFS2_PCT % of their gzip size and the space given back by replaced files at 75 %
# only. 140 %: on the i29 the overlay held 1,948 KiB for files that gzip to 1,417 KiB (x1.37, 2026-12-16).
JFFS2_PCT=140
kib_of() { # $1 = cost file ("new old path" per line)
	awk -v p="$JFFS2_PCT" '{k = $3; for (i = 4; i <= NF; i++) k = k " " $i; nb[k] = $1; ob[k] = $2}
		END {for (k in nb) {n += nb[k]; o += ob[k]}; v = (n * p / 100 - o * 0.75) / 1024; if (v < 0) v = 0; printf "%d", v + 1}' "$1"
}

cost_of_ipk() { # $1 = .ipk; prints its cost lines
	mkdir "$WORK/stage"
	# Not a plain pipe: the status of the first tar would be lost and a truncated package accepted.
	tar -xzOf "$1" ./data.tar.gz > "$WORK/data.tgz" 2>/dev/null && [ -s "$WORK/data.tgz" ] \
		&& tar -xzf "$WORK/data.tgz" -C "$WORK/stage" 2>/dev/null \
		|| die "damaged package (copy it again): $1"
	cost_of_tree "$WORK/stage"
	rm -rf "${WORK:?}/stage" "${WORK:?}/data.tgz"
}

cost_of_i29prod() { # $1 = i29prod or i29-mqttd binary (same name in /usr/sbin)
	mkdir -p "$WORK/stage/usr/sbin"
	cp "$1" "$WORK/stage/usr/sbin/$(basename "$1")"
	cost_of_tree "$WORK/stage"
	rm -rf "${WORK:?}/stage"
}

extra_one() { # $1 = .ipk or i29prod binary; counts it and says how much it takes
	case "$1" in
		*.ipk) cost_of_ipk "$1" > "$WORK/one" ;;
		*/i29prod|i29prod|*/i29-mqttd|i29-mqttd) cost_of_i29prod "$1" > "$WORK/one" ;;
		*) die "not a .ipk or an i29prod binary: $1" ;;
	esac
	cat "$WORK/one" >> "$WORK/cost"
	n=$((n + 1))
	echo "  extra: $(basename "$1"), about $(kib_of "$WORK/one") KiB on its own (files already counted are not counted twice)"
}

freed_by_ipk() { # $1 = .ipk that deploy_pro_stack.sh removes first; same rules as its remove_optional()
	mkdir "$WORK/stage"
	tar -xzOf "$1" ./data.tar.gz > "$WORK/data.tgz" 2>/dev/null && tar -xzf "$WORK/data.tgz" -C "$WORK/stage" 2>/dev/null \
		|| die "damaged package (copy it again): $1"
	( cd "$WORK/stage" && find . -type f ) | while read -r f; do
		f=${f#./}
		case "$f" in etc/config/*|etc/*.conf) continue ;; esac
		u="$OVERLAY/upper/$f"
		if [ -f "$u" ] && [ ! -L "$u" ] && cmp -s "$WORK/stage/$f" "$u"; then echo "0 $(gz_bytes "$u") $f"; fi
	done
	rm -rf "${WORK:?}/stage" "${WORK:?}/data.tgz"
}

cmd_check() {
	base=$1
	[ -d "$base/packages" ] || die "packages/ not found in $base"
	require_overlay
	new_work
	n=0
	: > "$WORK/cost"
	for ipk in "$base"/packages/*.ipk "$base"/packages/luci/*.ipk; do
		[ -f "$ipk" ] || die "missing package: $ipk"
		cost_of_ipk "$ipk" >> "$WORK/cost"
		n=$((n + 1))
	done
	[ -f "$base/bin/i29prod" ] && cost_of_i29prod "$base/bin/i29prod" >> "$WORK/cost"
	[ -f "$base/bin/i29-mqttd" ] && cost_of_i29prod "$base/bin/i29-mqttd" >> "$WORK/cost"
	cost_of_tree "$base/luci-app-i29-pro" >> "$WORK/cost"

	# Extra packages installed on top of the Pro stack (M6, CI artifacts): each one is counted and shown,
	# because a full set can exceed the overlay (2026-12-16: about 1,192 KiB for 1,124 KiB free).
	shift
	while [ $# -gt 0 ]; do
		x=$1
		shift
		if [ "$x" = "--freed" ]; then
			[ -d "$1" ] || die "not found: $1"
			: > "$WORK/freed"
			for f in "$1"/*.ipk; do
				if [ -f "$f" ]; then freed_by_ipk "$f" >> "$WORK/freed"; fi
			done
			shift
			cat "$WORK/freed" >> "$WORK/cost"
			echo "  optional packages removed first: about $(awk '{o += $2} END {printf "%d", o * 0.75 / 1024}' "$WORK/freed") KiB given back"
		elif [ -d "$x" ]; then
			found=0
			for f in "$x"/*.ipk "$x"/i29prod "$x"/*/*.ipk "$x"/*/i29prod; do
				[ -f "$f" ] || continue
				found=1
				extra_one "$f"
			done
			[ "$found" = "1" ] || die "no .ipk or i29prod in $x"
		elif [ -f "$x" ]; then
			extra_one "$x"
		else
			die "not found: $x"
		fi
	done

	need=$(kib_of "$WORK/cost")
	free=$(free_kb "$OVERLAY")
	case "$free" in ''|*[!0-9]*) die "cannot read the free space of $OVERLAY" ;; esac
	echo "Packages readable: $n. Space on $OVERLAY: ${free} KiB free, about ${need} KiB needed, ${MARGIN_KB} KiB kept in reserve."
	[ "$free" -ge $((need + MARGIN_KB)) ] || die "not enough free space on $OVERLAY: nothing was installed"
}

cmd_backup() {
	out=${1:-$DEFAULT_BACKUP}
	require_overlay
	ram=$(free_kb "$(dirname "$out")")
	[ "${ram:-0}" -ge 6144 ] || die "less than 6 MiB free in $(dirname "$out")"
	umask 077
	rm -f "${out:?}.part"
	# Second try: a file that changes while it is read makes tar fail.
	tar -C "$OVERLAY" -czf "$out.part" upper || { sleep 2; tar -C "$OVERLAY" -czf "$out.part" upper; } \
		|| { rm -f "${out:?}.part"; die "backup failed"; }
	# By name, not by type: a recent kernel makes them hard links of one another, and tar then says "link" for all but one.
	deleted_lost=$({ tar -tzf "$out.part"; echo '='; (cd "$OVERLAY" && find upper -type c); } \
		| awk '$0 == "=" {live = 1; next} !live {saved[$0]; next} !($0 in saved) {n++} END {print n + 0}')
	[ "$deleted_lost" -eq 0 ] \
		|| { rm -f "${out:?}.part"; die "incomplete backup ($deleted_lost deleted-file markers missing)"; }
	have=$(tar -tzf "$out.part" | wc -l)
	want=$(find "$OVERLAY/upper" | wc -l)
	[ "$have" -gt 0 ] && [ "$((want - have))" -le 2 ] \
		|| { rm -f "${out:?}.part"; die "incomplete backup ($have entries, $want expected)"; }
	mv -f "$out.part" "$out"
	echo "Backup: $out ($have entries, $(wc -c < "$out") bytes)"
	echo "SHA-256: $(sha_of "$out")"
}

same_entry() { # $1 = saved, $2 = current
	if [ -L "$1" ]; then
		[ -L "$2" ] && [ "$(readlink "$1")" = "$(readlink "$2")" ]
	elif [ -c "$1" ]; then	# overlayfs whiteout: a deleted /rom file
		[ -c "$2" ]
	else
		[ -f "$2" ] && [ ! -L "$2" ] && [ "$(mode_of "$1")" = "$(mode_of "$2")" ] && cmp -s "$1" "$2"
	fi
}

cmd_restore() {
	file=$1; sha=$2; reboot=1
	[ "$3" = "--no-reboot" ] && reboot=0
	[ -f "$file" ] || die "backup not found: $file"
	[ "$(sha_of "$file")" = "$sha" ] || die "SHA-256 mismatch: damaged or wrong backup, nothing was changed"
	require_overlay
	new_work
	tar -tzf "$file" > "$WORK/list" || die "unreadable backup"
	if grep -qvE '^upper(/|$)' "$WORK/list" || grep -qE '(^|/)\.\.(/|$)' "$WORK/list"; then
		die "unexpected entries in the backup, nothing was changed"
	fi
	mkdir "$WORK/r"
	tar -xzf "$file" -C "$WORK/r" || die "unreadable backup"
	saved="$WORK/r/upper"
	cur="$OVERLAY/upper"
	[ -d "$saved" ] || die "no upper/ directory in the backup"
	# BusyBox tar skips what it cannot create without failing: a lost whiteout would bring a deleted
	# /rom file back (e.g. a disabled vendor service). Compare before touching anything.
	[ "$(find "$saved" | wc -l)" -eq "$(wc -l < "$WORK/list")" ] \
		|| die "the backup could not be unpacked completely in /tmp, nothing was changed"

	echo "Restoring $cur ..."
	# 1. Remove what did not exist at backup time (first: frees the room needed below).
	( cd "$cur" && find . ! -type d ) | while read -r f; do
		f=${f#./}
		if [ ! -e "$saved/$f" ] && [ ! -L "$saved/$f" ]; then rm -f "${cur:?}/${f:?}"; fi
	done
	( cd "$cur" && find . -depth -type d ) | while read -r d; do
		[ -d "$saved/$d" ] || rmdir "${cur:?}/${d:?}" 2>/dev/null || true
	done
	# 2. Directories that disappeared come back with their content and modes.
	( cd "$saved" && find . -type d ) | while read -r d; do
		[ -d "$cur/$d" ] && [ ! -L "$cur/$d" ] && continue
		rm -f "${cur:?}/${d:?}"
		cp -a "$saved/$d" "$cur/$d" || exit 1
	done
	# 3. Files that changed: copy next to the target, then rename, so a power cut leaves the old
	#    or the new file, never half of it.
	( cd "$saved" && find . ! -type d ) | while read -r f; do
		f=${f#./}
		same_entry "$saved/$f" "$cur/$f" && continue
		# A directory (or a link to one) in the way: `mv` would move the file INTO it.
		if [ -d "$cur/$f" ]; then rm -rf "${cur:?}/${f:?}"; fi
		if [ -c "$saved/$f" ]; then
			rm -f "${cur:?}/${f:?}"
			mknod "$cur/$f" c 0 0 || exit 1
		else
			rm -f "${cur:?}/${f:?}.i29new"
			cp -dp "$saved/$f" "$cur/$f.i29new" && mv -f "$cur/$f.i29new" "$cur/$f" || exit 1
		fi
	done
	# 4. Prove it before saying so.
	( cd "$saved" && find . ! -type d ) | while read -r f; do
		same_entry "$saved/$f" "$cur/$f" || { echo "ERR: not restored: $f" >&2; exit 1; }
	done
	sync
	echo "Restored and verified."
	if [ "$reboot" = "1" ]; then
		echo "Rebooting now: the running system still shows the old files until then."
		reboot
	fi
}

case "$1" in
	check)   [ $# -ge 2 ] || usage; shift; cmd_check "$@" ;;
	backup)  [ $# -le 2 ] || usage; cmd_backup "$2" ;;
	restore) [ $# -ge 3 ] || usage; cmd_restore "$2" "$3" "$4" ;;
	*) usage ;;
esac
