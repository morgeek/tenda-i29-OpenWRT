#!/bin/sh
# Try the fix/audit-p0 stack on a running i29, one block at a time, in RAM only.
#
# Nothing is written to flash: every new file is staged in /tmp (RAM) and bind-mounted over the
# original, and /etc is replaced by a RAM copy first, so `uci commit` and every config change also
# stay in RAM. `revert` takes the mounts down and restarts the services; a reboot also undoes
# everything. `status` lists any file of /overlay (the flash) changed since the trial started.
#
# Run ON THE ROUTER as root, from a copy of the repository in /tmp (e.g. /tmp/pro):
#   sh /tmp/pro/tools/ram_trial.sh list                     the blocks and what they touch
#   sh /tmp/pro/tools/ram_trial.sh start N                  dry run: print the plan, change nothing
#   sh /tmp/pro/tools/ram_trial.sh start N --apply          apply block N in RAM
#        [--artifacts DIR]   CI artifacts (blocks 4, 6 and 7: i29prod, busybox/zlib/libnl .ipk, i29-mqttd)
#        [--auto-revert S]   revert by itself after S seconds unless `confirm` is run
#                            (default 300 for blocks 5 and 6, off for the others; 0 = off)
#        [--force]           block 6: accept a BusyBox that drops stock applets
#   sh /tmp/pro/tools/ram_trial.sh status                   blocks, mounts, timer, RAM, flash writes
#   sh /tmp/pro/tools/ram_trial.sh confirm                  cancel the auto-revert timer
#   sh /tmp/pro/tools/ram_trial.sh revert                   undo every block (LIFO), restart services
#
# Blocks (see docs/history/RISK_REDUCTION_PLAN.md, track A):
#   1 checks     read-only checks, bind-mount self-test in /tmp, plans of blocks 2-5
#   2 ui         /www/pro SPA + LuCI view and menu
#   3 backend    rpcd i29pro, cgi-bin, init scripts, health guard, i29acme; restarts rpcd
#   4 i29prod    C daemon from the CI artifact; restarts i29prod
#   5 webstack   uhttpd/rpcd/LuCI/libraries from packages/; restarts rpcd + uhttpd (SSH stays up)
#   6 libs       busybox / zlib / libnl from the CI artifacts; nothing restarted
#   7 mqttd      MQTT 5 link to Home Assistant: static i29-mqttd from the CI artifact (i29-mqttd-stock-mips_mips32),
#                its init script and its config (off). Needs blocks 2 and 3 for the /pro/ page and rpcd methods.
#                Switched on from /pro/ (Home Assistant tab); its config stays in the RAM copy of /etc.
# Dropbear is never touched: SSH is the way back.
#
# If block 6 broke BusyBox, run the revert with the saved copy:
#   /tmp/ram_trial/bin/busybox sh /tmp/pro/tools/ram_trial.sh revert

PATH=/usr/sbin:/usr/bin:/sbin:/bin

# ---- test hooks (tests/test_ram_trial.py only; empty on the router) ----
T=${I29_TRIAL_ROOT:-}                     # prefix of every system path
R=${I29_TRIAL_DIR:-$T/tmp/ram_trial}      # RAM work directory
MOUNT=${I29_TRIAL_MOUNT:-mount}
UMOUNT=${I29_TRIAL_UMOUNT:-umount}
PROC_MOUNTS=${I29_TRIAL_PROC_MOUNTS:-/proc/mounts}
OVERLAY=${I29_OVERLAY:-$T/overlay}
TESTING=0
[ -n "$T" ] && TESTING=1

DIR_LIMIT_KB=${I29_TRIAL_DIR_LIMIT_KB:-2048}   # largest directory copied to RAM for a missing file
MIN_MEM_KB=24576                                 # MemAvailable kept free after staging
ST="$R/state"
SELF=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)/$(basename -- "$0")
BASE_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
APP="$BASE_DIR/luci-app-i29-pro"

# After block 6 the saved stock BusyBox comes first, so revert never depends on the new one.
[ -x "$R/bin/busybox" ] && PATH="$R/bin:$PATH"

DRY=1
ARTIFACTS=""
AUTO_REVERT=""
FORCE=0
FROM_TIMER=0

say() { echo "$*"; }
log() { echo "$*"; [ -d "$ST" ] && echo "$(date '+%F %T') $*" >> "$ST/log"; return 0; }
die() { echo "ERR: $*" >&2; exit 1; }
run() { # print, then execute unless dry run
	if [ "$DRY" = "1" ]; then echo "  [dry-run] $*"; return 0; fi
	echo "  + $*"
	"$@"
}

block_name() {
	case "$1" in
		1) echo checks ;; 2) echo ui ;; 3) echo backend ;;
		4) echo i29prod ;; 5) echo webstack ;; 6) echo libs ;; 7) echo mqttd ;; *) return 1 ;;
	esac
}

usage() { awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "$SELF"; exit "${1:-0}"; }

# ------------------------------------------------------------------ state helpers
applied() { [ -f "$ST/blocks" ] && grep -qx "$1" "$ST/blocks"; }
record_mount() { echo "$1" >> "$ST/mounts"; }
record_service() { grep -qx "$1" "$ST/services" 2>/dev/null || echo "$1" >> "$ST/services"; }
mem_avail_kb() { awk '/^MemAvailable:/ {print $2; f=1} END {if (!f) print 0}' "${I29_TRIAL_MEMINFO:-/proc/meminfo}"; }
tmp_free_kb() { df -k "$R" 2>/dev/null | awk 'NR==2 {print $4}'; }

bind() { # $1 = source in RAM, $2 = target
	run $MOUNT -o bind "$1" "$2" || die "bind mount failed: $2 (run 'revert')"
	[ "$DRY" = "1" ] && return 0
	# /proc/mounts shows the resolved path of a symlink (libz.so.1 -> libz.so.1.2.11)
	if [ -L "$2" ]; then record_mount "$(readlink -f "$2")"; else record_mount "$2"; fi
}

lock() {
	mkdir -p "$R" || die "cannot create $R"
	mkdir "$R/lock" 2>/dev/null || die "another ram_trial.sh is running (remove $R/lock if not)"
	trap 'rmdir "$R/lock" 2>/dev/null' EXIT
	trap 'exit 130' INT TERM HUP
}

# ------------------------------------------------------------------ staging
stage_file() { # $1 = mode, $2 = source, $3 = path relative to /
	[ -f "$2" ] || { say "  missing in the repository, skipped: $2"; return 0; }
	mkdir -p "$TREE/$(dirname "$3")"
	cp "$2" "$TREE/$3" && chmod "$1" "$TREE/$3"
}

stage_ipk() { # $1 = .ipk; extracts its data.tar.gz into $TREE
	_w="$R/ipk.$$"
	rm -rf "${_w:?}"; mkdir -p "$_w"
	if ! tar -xzf "$1" -C "$_w" 2>/dev/null || [ ! -f "$_w/data.tar.gz" ]; then
		rm -rf "${_w:?}"; die "not a gzip .ipk: $1"
	fi
	tar -xzf "$_w/data.tar.gz" -C "$TREE" || { rm -rf "${_w:?}"; die "cannot extract $1"; }
	rm -rf "${_w:?}"
	say "  staged $(basename "$1")"
}

is_mips_be_elf() { # ELF32, big endian, e_machine 8 (MIPS)
	# hexdump, not od: the stock BusyBox has no od applet
	case "$(hexdump -v -n 20 -e '1/1 "%02x"' "$1" 2>/dev/null)" in
		7f454c460102????????????????????????0008) return 0 ;;
	esac
	return 1
}

stage_block() { # $1 = block; fills $TREE
	rm -rf "${TREE:?}"; mkdir -p "$TREE"
	case "$1" in
	2)
		for f in index.html theme-init.js style.css i18n.js app.js manifest.json icon.svg sw.js; do
			[ -f "$APP/www/pro/$f" ] && stage_file 644 "$APP/www/pro/$f" "www/pro/$f"
		done
		stage_file 644 "$APP/www/luci-static/resources/view/i29pro/overview.js" www/luci-static/resources/view/i29pro/overview.js
		stage_file 644 "$APP/usr/share/luci/menu.d/luci-app-i29-pro.json" usr/share/luci/menu.d/luci-app-i29-pro.json
		;;
	3)
		for f in usr/libexec/i29-rdns.sh usr/libexec/rpcd/i29pro www/cgi-bin/metrics www/cgi-bin/status.json \
		         etc/init.d/i29prod etc/init.d/i29-rollback etc/rc.button/reset; do
			stage_file 755 "$APP/$f" "$f"
		done
		stage_file 644 "$APP/usr/share/rpcd/acl.d/luci-app-i29-pro.json" usr/share/rpcd/acl.d/luci-app-i29-pro.json
		stage_file 755 "$BASE_DIR/tools/i29-health-guard.sh" usr/sbin/i29-health-guard.sh
		stage_file 755 "$BASE_DIR/tools/tune_ap_modules.sh" usr/sbin/i29-tune-ap-modules.sh
		for p in "$BASE_DIR"/packages/i29acme_*.ipk; do [ -f "$p" ] && stage_ipk "$p"; done
		;;
	4)
		[ -n "$ARTIFACTS" ] || die "block 4 needs --artifacts DIR (CI artifact i29prod-mips_mips32 or i29-pro-packages)"
		_ipk=$(find "$ARTIFACTS" -name 'i29prod_*.ipk' 2>/dev/null | sort | tail -n 1)
		_bin=$(find "$ARTIFACTS" -name i29prod -type f 2>/dev/null | head -n 1)
		if [ -n "$_ipk" ]; then stage_ipk "$_ipk"
		elif [ -n "$_bin" ]; then stage_file 755 "$_bin" usr/sbin/i29prod
		else die "no i29prod binary or i29prod_*.ipk under $ARTIFACTS"; fi
		if [ "$TESTING" = "0" ] && ! is_mips_be_elf "$TREE/usr/sbin/i29prod"; then
			die "usr/sbin/i29prod is not a MIPS big-endian ELF"
		fi
		;;
	5)
		for p in "$BASE_DIR"/packages/luci/*.ipk "$BASE_DIR"/packages/ca-bundle_*.ipk \
		         "$BASE_DIR"/packages/libubus20210603_*.ipk; do
			[ -f "$p" ] && stage_ipk "$p"
		done
		;;
	6)
		[ -n "$ARTIFACTS" ] || die "block 6 needs --artifacts DIR (CI artifacts busybox-ipk, zlib-*-ipk, libnl-*-ipk)"
		_n=0
		for p in $(find "$ARTIFACTS" -name '*.ipk' 2>/dev/null | sort); do
			case "$(basename "$p")" in
				busybox_*|zlib_*|libz_*|libnl*) stage_ipk "$p"; _n=$((_n + 1)) ;;
			esac
		done
		[ "$_n" -gt 0 ] || die "no busybox/zlib/libnl .ipk under $ARTIFACTS"
		;;
	7)
		[ -n "$ARTIFACTS" ] || die "block 7 needs --artifacts DIR (CI artifact i29-mqttd-stock-mips_mips32)"
		_bin=$(find "$ARTIFACTS" -name i29-mqttd -type f 2>/dev/null | head -n 1)
		[ -n "$_bin" ] || die "no i29-mqttd binary under $ARTIFACTS"
		stage_file 755 "$_bin" usr/sbin/i29-mqttd
		if [ "$TESTING" = "0" ] && ! is_mips_be_elf "$TREE/usr/sbin/i29-mqttd"; then
			die "usr/sbin/i29-mqttd is not a MIPS big-endian ELF"
		fi
		stage_file 755 "$BASE_DIR/research/kernel-6.12/mqttd/files/i29-mqttd.init" etc/init.d/i29-mqttd
		# an existing config (earlier trial) is kept: only a missing one is staged
		[ -f "$T/etc/config/i29mqtt" ] || stage_file 600 "$BASE_DIR/research/kernel-6.12/mqttd/files/i29mqtt.config" etc/config/i29mqtt
		;;
	esac
}

# ------------------------------------------------------------------ planning
# One line per staged file: ACTION|relative path|source
#   SAME   identical to the router's file, nothing to do
#   BIND   bind-mount the staged file over the router's file
#   ETC    goes into the RAM copy of /etc
#   LIB    new library name: RAM library directory, added to the musl search path
#   DIR    missing file: its nearest existing directory is copied to RAM and bind-mounted
#   SKIP   left out, with the reason
depth() { echo "$1" | tr -cd '/' | wc -c; }

nearest_dir() { # $1 = absolute path; prints its nearest existing ancestor directory
	_d=$(dirname "$1")
	while [ ! -d "$_d" ]; do _d=$(dirname "$_d"); done
	echo "$_d"
}

plan_block() { # $1 = block; writes $PLAN and $DIRS
	: > "$PLAN"; : > "$DIRS.raw"
	( cd "$TREE" && find . ! -type d | sed 's#^\./##' | sort ) > "$PLAN.files"
	while IFS= read -r rel; do
		src="$TREE/$rel"; real="$T/$rel"
		case "$rel" in
			etc/uci-defaults/*) echo "SKIP|$rel|uci-defaults are not run in a RAM trial" >> "$PLAN"; continue ;;
			etc/*) echo "ETC|$rel|$src" >> "$PLAN"; continue ;;
		esac
		if [ -L "$src" ]; then
			_t=$(readlink "$src")
			if [ -L "$real" ] && [ "$(readlink "$real")" = "$_t" ]; then echo "SAME|$rel|" >> "$PLAN"; continue; fi
			if [ -e "$real" ] || [ -L "$real" ]; then
				case "$_t" in
					/*) echo "SKIP|$rel|absolute symlink differs from the router's" >> "$PLAN" ;;
					*)  _s="$(dirname "$src")/$_t"
					    if [ -f "$_s" ] && [ -f "$real" ]; then echo "BIND|$rel|$_s" >> "$PLAN"
					    else echo "SKIP|$rel|symlink target not staged" >> "$PLAN"; fi ;;
				esac
				continue
			fi
		elif [ -e "$real" ] || [ -L "$real" ]; then
			if [ -f "$real" ] && cmp -s "$src" "$real"; then echo "SAME|$rel|" >> "$PLAN"
			elif [ -f "$real" ]; then echo "BIND|$rel|$src" >> "$PLAN"
			else echo "SKIP|$rel|router path is not a regular file" >> "$PLAN"; fi
			continue
		fi
		# missing on the router
		case "$rel" in
			lib/*/*|usr/lib/*/*) ;;
			lib/*.so*|usr/lib/*.so*) echo "LIB|$rel|$src" >> "$PLAN"; continue ;;
		esac
		_a=$(nearest_dir "$real")
		echo "DIR|$rel|$_a" >> "$PLAN"
		echo "$_a" >> "$DIRS.raw"
	done < "$PLAN.files"

	# Keep the top-most directories only, and only those small enough to copy to RAM.
	: > "$DIRS"
	for d in $(sort -u "$DIRS.raw"); do
		_top=1
		for o in $(sort -u "$DIRS.raw"); do
			[ "$o" != "$d" ] && case "$d" in "$o"/*) _top=0 ;; esac
		done
		[ "$_top" = "1" ] || continue
		_rel=${d#"$T"}
		if [ "$(depth "$_rel/")" -le 2 ]; then
			case "$_rel" in /www|/root) ;; *) echo "$d|too-wide" >> "$DIRS"; continue ;; esac
		fi
		_kb=$(du -sk "$d" 2>/dev/null | awk '{print $1}')
		if [ "${_kb:-999999}" -le "$DIR_LIMIT_KB" ]; then echo "$d|$_kb" >> "$DIRS"
		else echo "$d|too-big:${_kb}KiB" >> "$DIRS"; fi
	done
	rm -f "$DIRS.raw" "$PLAN.files"
}

dir_ok() { grep -q "^$1|[0-9]*$" "$DIRS"; }

covering_dir() { # $1 = absolute path; prints the RAM-copied directory that contains it, if any
	while IFS='|' read -r d s; do
		case "$s" in *[!0-9]*|'') continue ;; esac
		case "$1" in "$d"/*) echo "$d"; return 0 ;; esac
	done < "$DIRS"
	return 1
}

print_plan() { # $1 = block
	say "Plan for block $1 ($(block_name "$1")):"
	while IFS='|' read -r a rel x; do
		case "$a" in
			SAME) ;;
			BIND) if covering_dir "$T/$rel" >/dev/null; then say "  copy  /$rel  (directory copied to RAM)"; else say "  bind  /$rel"; fi ;;
			ETC)  say "  etc   /$rel  (RAM copy of /etc)" ;;
			LIB)  say "  lib   /$rel  -> $R/lib-extra (musl search path)" ;;
			DIR)  _d=$(covering_dir "$T/$rel") && say "  copy  /$rel  (directory ${_d#"$T"} copied to RAM)" \
			                                  || say "  SKIP  /$rel  (no small directory to copy; nearest ${x#"$T"})" ;;
			SKIP) say "  SKIP  /$rel  ($x)" ;;
		esac
	done < "$PLAN"
	while IFS='|' read -r d s; do
		case "$s" in *[!0-9]*|'') say "  refuse to copy ${d#"$T"} to RAM ($s)" ;; *) say "  RAM copy of ${d#"$T"} (${s} KiB)" ;; esac
	done < "$DIRS"
	say "  summary: $(grep -c '^SAME|' "$PLAN") identical, $(grep -c '^BIND|' "$PLAN") bind, $(grep -c '^ETC|' "$PLAN") etc, $(grep -c '^LIB|' "$PLAN") lib, $(grep -c '^DIR|' "$PLAN") new, $(grep -c '^SKIP|' "$PLAN") skipped"
	say "  staged size: $(du -sk "$TREE" | awk '{print $1}') KiB in RAM"
}

# ------------------------------------------------------------------ apply
etc_layer() {
	if [ -f "$ST/mounts" ] && grep -qx "$T/etc" "$ST/mounts"; then return 0; fi
	_kb=$(du -sk "$T/etc" 2>/dev/null | awk '{print $1}')
	say "RAM copy of /etc (${_kb} KiB): every config change during the trial stays in RAM"
	run mkdir -p "$R/etc"
	run cp -a "$T/etc/." "$R/etc/"
	bind "$R/etc" "$T/etc"
}

musl_path_file() { # prints the musl search-path file name inside /etc, e.g. ld-musl-mips-sf.path
	for l in "$T"/lib/ld-musl-*.so.1; do
		[ -e "$l" ] && { basename "$l" | sed 's/\.so\.1$/.path/'; return 0; }
	done
	echo ld-musl-mips-sf.path
}

add_lib_dir() {
	_pf="$R/etc/$(musl_path_file)"
	_x="${R#"$T"}/lib-extra"
	if [ "$DRY" = "1" ]; then say "  [dry-run] add $_x to /etc/$(basename "$_pf") (RAM copy)"; return 0; fi
	if [ ! -f "$_pf" ]; then printf '/lib\n/usr/local/lib\n/usr/lib\n' > "$_pf"; fi
	grep -qx "$_x" "$_pf" || echo "$_x" >> "$_pf"
	say "  + musl search path: $(tr '\n' ' ' < "$_pf")"
}

apply_plan() { # $1 = block
	_b="$R/b$1"
	# 1. directories copied to RAM, with the new and changed files merged in
	while IFS='|' read -r d s; do
		case "$s" in *[!0-9]*|'') continue ;; esac
		_rd="$_b/dirs${d#"$T"}"
		run mkdir -p "$_rd"
		run cp -a "$d/." "$_rd/"
		while IFS='|' read -r a rel x; do
			case "$a" in BIND|DIR) ;; *) continue ;; esac
			case "$T/$rel" in "$d"/*) ;; *) continue ;; esac
			_dst="$_rd/${rel#"${d#"$T"/}"/}"
			_src="$TREE/$rel"; [ "$a" = "BIND" ] && _src="$x"
			run mkdir -p "$(dirname "$_dst")"
			run cp -a "$_src" "$_dst"
		done < "$PLAN"
		bind "$_rd" "$d"
	done < "$DIRS"
	# 2. single files
	while IFS='|' read -r a rel x; do
		[ "$a" = "BIND" ] || continue
		covering_dir "$T/$rel" >/dev/null && continue
		bind "$x" "$T/$rel"
	done < "$PLAN"
	# 3. /etc (RAM copy): scripts replaced, existing configs kept, the new default saved as -opkg
	while IFS='|' read -r a rel x; do
		[ "$a" = "ETC" ] || continue
		_dst="$R/$rel"
		case "$rel" in
			etc/init.d/*|etc/rc.button/*|etc/hotplug.d/*) run cp -a "$x" "$_dst" ;;
			*)
				_cur="$_dst"; [ "$DRY" = "1" ] && _cur="$T/$rel"
				if [ -e "$_cur" ] || [ -L "$_cur" ]; then
					cmp -s "$x" "$_cur" || run cp -a "$x" "$_dst-opkg"
				else
					run mkdir -p "$(dirname "$_dst")"
					run cp -a "$x" "$_dst"
				fi ;;
		esac
	done < "$PLAN"
	# 4. libraries with a new name
	if grep -q '^LIB|' "$PLAN"; then
		run mkdir -p "$R/lib-extra"
		while IFS='|' read -r a rel x; do
			[ "$a" = "LIB" ] && run cp -a "$x" "$R/lib-extra/$(basename "$rel")"
		done < "$PLAN"
		add_lib_dir
	fi
}

restart_service() { # $1 = init script name
	[ -x "$T/etc/init.d/$1" ] || { say "  no /etc/init.d/$1, not restarted"; return 0; }
	run "$T/etc/init.d/$1" restart
	[ "$DRY" = "1" ] || record_service "$1"
}

save_stock_busybox() {
	[ -x "$R/bin/busybox" ] && return 0
	run mkdir -p "$R/bin"
	run cp "$T/bin/busybox" "$R/bin/busybox"
	for a in sh ash mount umount grep cat kill sleep sed rm cp mkdir ls df find awk sort tail head date \
	         cut tr test printf wc hexdump cmp readlink dirname basename du mv chmod id uname rmdir; do
		run ln -sf busybox "$R/bin/$a"
	done
	# from here on (mounts, auto-revert timer) run on the saved copy, never on the new BusyBox
	[ "$DRY" = "1" ] || { PATH="$R/bin:$PATH"; export PATH; hash -r; }
}

stock_applets() { # the stock BusyBox has no --list: fall back on the links that point to it
	_l=$("$T/bin/busybox" --list 2>/dev/null)
	if [ -n "$_l" ]; then echo "$_l"; return 0; fi
	for l in "$T"/bin/* "$T"/sbin/* "$T"/usr/bin/* "$T"/usr/sbin/*; do
		[ -L "$l" ] || continue
		case "$(readlink "$l")" in busybox|*/busybox) basename "$l" ;; esac
	done
}

check_new_busybox() { # $1 = staged busybox
	[ -f "$1" ] || return 0
	_old="$R/applets.old"; _new="$R/applets.new"
	stock_applets | sort -u > "$_old"
	[ -s "$_old" ] || die "cannot list the stock BusyBox applets: not applied"
	if ! "$1" --list 2>/dev/null | sort > "$_new" || [ ! -s "$_new" ]; then
		die "the new BusyBox does not run from RAM: not applied"
	fi
	_lost=$(awk 'NR == FNR { n[$0] = 1; next } !($0 in n)' "$_new" "$_old" | tr '\n' ' ')
	if [ -n "$_lost" ]; then
		say "  the new BusyBox lacks these stock applets: $_lost"
		[ "$FORCE" = "1" ] || die "not applied (use --force to accept)"
	fi
	say "  new BusyBox runs from RAM and keeps every stock applet"
}

start_timer() { # $1 = seconds
	[ "$1" -gt 0 ] 2>/dev/null || return 0
	if [ "$DRY" = "1" ]; then say "  [dry-run] auto-revert in $1 s unless 'confirm' is run"; return 0; fi
	if [ -f "$ST/timer.pid" ]; then kill "$(cat "$ST/timer.pid")" 2>/dev/null; rm -f "$ST/timer.pid"; fi
	(
		trap '' HUP
		sleep "$1"
		sh "$SELF" revert --from-timer
	) < /dev/null >> "$ST/timer.log" 2>&1 &
	echo "$!" > "$ST/timer.pid"
	echo "$(( $(date +%s) + $1 ))" > "$ST/timer.deadline"
	say "Auto-revert in $1 s. Check the router, then run: sh $SELF confirm"
}

preflight() { # $1 = block
	if [ "$TESTING" = "0" ]; then
		[ "$(id -u)" = "0" ] || die "run as root"
		case "$(uname -r)" in 4.9.206*) ;; *) die "unexpected kernel $(uname -r): this tool is for the stock 4.9.206" ;; esac
		case "$BASE_DIR" in /tmp/*) ;; *) say "WARN: the repository is not in /tmp ($BASE_DIR)";; esac
	fi
	_m=$(mem_avail_kb)
	[ "$_m" -ge "$MIN_MEM_KB" ] || die "MemAvailable ${_m} KiB < ${MIN_MEM_KB} KiB"
}

bind_selftest() { # proves that BusyBox mount can bind a file, in /tmp only
	_d="$R/selftest"
	rm -rf "${_d:?}"; mkdir -p "$_d"
	echo new > "$_d/a"; echo old > "$_d/b"
	if [ "$TESTING" = "1" ]; then rm -rf "${_d:?}"; say "[SKIP] bind self-test (test mode)"; return 0; fi
	if mount -o bind "$_d/a" "$_d/b" 2>/dev/null && [ "$(cat "$_d/b")" = "new" ]; then
		umount "$_d/b"; say "[OK]   bind mount of a file works (tested in /tmp)"
	else
		umount "$_d/b" 2>/dev/null; rm -rf "${_d:?}"; die "bind mount of a file does not work here"
	fi
	rm -rf "${_d:?}"
}

checks_block() {
	say "== Block 1: read-only checks (no file is written outside /tmp, nothing is mounted)"
	if [ "$DRY" = "1" ]; then
		say "  [dry-run] system facts, bind self-test in /tmp, overlay_guard.sh check,"
		say "            verify_on_device.sh --no-probe, failsafe facts, plans of blocks 2, 3 and 5"
		return 0
	fi
	say "kernel $(uname -r) | MemAvailable $(mem_avail_kb) KiB | /tmp free $(tmp_free_kb) KiB"
	say "/overlay: $(df -k "$OVERLAY" 2>/dev/null | awk 'NR==2 {print $3 " KiB used, " $4 " KiB free"}')"
	say "musl search-path file: /etc/$(musl_path_file) ($([ -f "$T/etc/$(musl_path_file)" ] && echo present || echo absent))"
	bind_selftest
	[ -f "$BASE_DIR/tools/overlay_guard.sh" ] && { say "-- overlay_guard.sh check"; sh "$BASE_DIR/tools/overlay_guard.sh" check "$BASE_DIR"; }
	[ -f "$BASE_DIR/tools/verify_on_device.sh" ] && { say "-- verify_on_device.sh --no-probe"; sh "$BASE_DIR/tools/verify_on_device.sh" --no-probe; }
	say "-- failsafe facts (T15)"
	ls -l /lib/preinit/*failsafe* /etc/rc.button/failsafe 2>&1 | sed 's/^/  /'
	for b in 2 3 5; do
		TREE="$R/b$b/tree"; PLAN="$R/b$b/plan"; DIRS="$R/b$b/dirs.txt"
		mkdir -p "$R/b$b"; stage_block "$b"; plan_block "$b"; print_plan "$b"
		rm -rf "${R:?}/b$b"
	done
	say "Block 1 done: nothing was changed."
}

cmd_start() { # $1 = block
	BLK="$1"
	block_name "$BLK" >/dev/null || die "unknown block '$BLK' (1-7)"
	[ "$DRY" = "1" ] && say "DRY RUN: nothing is changed. Add --apply to run block $BLK."
	if [ "$BLK" = "1" ]; then
		[ "$DRY" = "1" ] || { mkdir -p "$R"; }
		checks_block; return 0
	fi
	preflight "$BLK"
	lock
	mkdir -p "$ST"
	applied "$BLK" && die "block $BLK is already applied (status / revert)"
	[ -f "$ST/stamp" ] || { touch "$ST/stamp"; sleep 1; }

	# Block 7 adds /usr/sbin/i29-mqttd: the stock /usr/sbin (5.3 MiB on 2026-12-18) must be copied to RAM whole
	# for it, more than the default limit. The RAM check below still keeps MIN_MEM_KB free.
	[ "$BLK" = "7" ] && [ -z "${I29_TRIAL_DIR_LIMIT_KB:-}" ] && DIR_LIMIT_KB=8192
	TREE="$R/b$BLK/tree"; PLAN="$R/b$BLK/plan"; DIRS="$R/b$BLK/dirs.txt"
	mkdir -p "$R/b$BLK"
	stage_block "$BLK"
	plan_block "$BLK"
	print_plan "$BLK"

	# $TREE is already in RAM, so MemAvailable below already counts it: add only the copies still to come.
	_need=0
	while IFS='|' read -r d s; do case "$s" in *[!0-9]*|'') ;; *) _need=$((_need + s)) ;; esac; done < "$DIRS"
	while IFS='|' read -r a rel x; do
		case "$a" in LIB|ETC) _need=$((_need + $(du -k "$x" | awk '{print $1}'))) ;; esac
	done < "$PLAN"
	[ "$BLK" = "6" ] && [ ! -x "$R/bin/busybox" ] && _need=$((_need + $(du -k "$T/bin/busybox" | awk '{print $1}')))
	applied 2 || applied 3 || applied 4 || applied 5 || applied 6 || applied 7 || _need=$((_need + $(du -sk "$T/etc" | awk '{print $1}')))
	_m=$(mem_avail_kb)
	[ $((_m - _need)) -ge "$MIN_MEM_KB" ] || die "not enough RAM: needs ${_need} KiB, MemAvailable ${_m} KiB"

	if [ "$DRY" = "1" ]; then
		etc_layer; apply_plan "$BLK"
		case "$BLK" in 3) restart_service rpcd ;; 4) restart_service i29prod ;; 5) restart_service rpcd; restart_service uhttpd ;; esac
		[ -n "$AUTO_REVERT" ] || case "$BLK" in 5|6) AUTO_REVERT=300 ;; *) AUTO_REVERT=0 ;; esac
		start_timer "$AUTO_REVERT"
		rm -rf "${R:?}/b$BLK"
		say "Dry run finished: nothing was changed."
		return 0
	fi

	[ "$TESTING" = "1" ] || bind_selftest
	[ "$BLK" = "6" ] && { save_stock_busybox; check_new_busybox "$TREE/bin/busybox"; }
	log "start block $BLK ($(block_name "$BLK"))"
	echo "$BLK" >> "$ST/blocks"
	etc_layer
	apply_plan "$BLK"
	case "$BLK" in
		2) rm -rf "$T/tmp/luci-indexcache" "$T"/tmp/luci-modulecache/* 2>/dev/null
		   say "Reload /pro/ with the cache emptied (the service worker keeps the old files otherwise)." ;;
		3) restart_service rpcd ;;
		4) restart_service i29prod ;;
		5) restart_service rpcd; restart_service uhttpd ;;
		7) applied 3 || say "Block 3 is not applied: /pro/ cannot set up i29-mqttd (no getMqtt/setMqtt in rpcd)."
		   say "Switch it on in /pro/, tab Home Assistant. Stop and remove it from HA there, or: kill -USR1 \$(pidof i29-mqttd)" ;;
		6) say "New processes use the new files. hostapd keeps the old libnl until 'wifi' reloads it:"
		   say "do that from a WIRED SSH session only (Wi-Fi clients are dropped)." ;;
	esac
	[ -n "$AUTO_REVERT" ] || case "$BLK" in 5|6) AUTO_REVERT=300 ;; *) AUTO_REVERT=0 ;; esac
	start_timer "$AUTO_REVERT"
	log "block $BLK applied"
	say "Block $BLK is live in RAM. Undo: sh $SELF revert   (or reboot)"
}

# ------------------------------------------------------------------ status / confirm / revert
flash_changes() {
	[ -f "$ST/stamp" ] || return 0
	[ -d "$OVERLAY" ] || { say "flash: $OVERLAY not found"; return 0; }
	# $(( )) drops the spaces that the BSD wc puts before the number (tests on macOS)
	_c=$(( $(find "$OVERLAY" -newer "$ST/stamp" ! -type d 2>/dev/null | wc -l) ))
	if [ "$_c" = "0" ]; then say "flash: no file of $OVERLAY changed since the trial started"
	else
		say "flash: $_c file(s) of $OVERLAY changed since the trial started (stock daemons or the trial):"
		find "$OVERLAY" -newer "$ST/stamp" ! -type d 2>/dev/null | head -n 20 | sed 's/^/  /'
	fi
}

cmd_status() {
	if [ ! -s "$ST/blocks" ]; then say "No block applied."; flash_changes; return 0; fi
	say "Blocks applied: $(while read -r b; do printf '%s(%s) ' "$b" "$(block_name "$b")"; done < "$ST/blocks")"
	_n=0; _miss=0
	touch "$ST/mounts"
	while IFS= read -r m; do
		_n=$((_n + 1))
		if [ "$TESTING" = "0" ] && ! grep -q " ${m} " "$PROC_MOUNTS"; then _miss=$((_miss + 1)); say "  not mounted any more: $m"; fi
	done < "$ST/mounts"
	say "Mounts: $_n recorded, $_miss missing"
	[ -s "$ST/services" ] && say "Services restarted: $(tr '\n' ' ' < "$ST/services")"
	if [ -f "$ST/timer.pid" ] && kill -0 "$(cat "$ST/timer.pid")" 2>/dev/null; then
		say "Auto-revert in $(( $(cat "$ST/timer.deadline") - $(date +%s) )) s ('confirm' cancels it)"
	else say "Auto-revert: off"; fi
	say "MemAvailable $(mem_avail_kb) KiB | /tmp free $(tmp_free_kb) KiB | RAM trial $(du -sk "$R" | awk '{print $1}') KiB"
	flash_changes
}

cmd_confirm() {
	if [ -f "$ST/timer.pid" ] && kill "$(cat "$ST/timer.pid")" 2>/dev/null; then
		say "Auto-revert cancelled. The blocks stay in RAM until 'revert' or a reboot."
	else say "No auto-revert timer was running."; fi
	rm -f "$ST/timer.pid" "$ST/timer.deadline"
}

cmd_revert() {
	[ -s "$ST/mounts" ] || [ -s "$ST/blocks" ] || { say "Nothing to revert."; return 0; }
	DRY=0
	lock
	log "revert$([ "$FROM_TIMER" = "1" ] && echo ' (auto-revert timer)')"
	if [ "$FROM_TIMER" = "0" ] && [ -f "$ST/timer.pid" ]; then kill "$(cat "$ST/timer.pid")" 2>/dev/null; fi
	rm -f "$ST/timer.pid" "$ST/timer.deadline"
	_fail=0
	if [ -s "$ST/mounts" ]; then
		# newest first
		sed -n '1!G;h;$p' "$ST/mounts" > "$ST/mounts.rev"
		while IFS= read -r m; do
			if $UMOUNT "$m" 2>/dev/null; then say "  - umount $m"
			elif $UMOUNT -l "$m" 2>/dev/null; then say "  - umount -l $m (was busy)"
			else say "  ! cannot unmount $m"; _fail=1; fi
		done < "$ST/mounts.rev"
	fi
	if [ "$TESTING" = "0" ] && [ -s "$ST/mounts" ]; then
		while IFS= read -r m; do grep -q " ${m} " "$PROC_MOUNTS" && { say "  ! still mounted: $m"; _fail=1; }; done < "$ST/mounts"
	fi
	if [ "$_fail" = "1" ]; then
		say "Some mounts are still up: the RAM copies are kept on purpose. Reboot to finish the revert."
		log "revert incomplete"
		return 1
	fi
	if [ -s "$ST/services" ]; then
		sed -n '1!G;h;$p' "$ST/services" | while IFS= read -r s; do
			[ -x "$T/etc/init.d/$s" ] && { say "  - restart $s (stock files)"; "$T/etc/init.d/$s" restart; }
		done
	fi
	# crond keeps its working directory in the RAM copy of /etc once it has reloaded its tables
	# (seen on the i29 on 2026-12-17): restart it so it reads the router's own /etc again.
	if [ -x "$T/etc/init.d/cron" ] && ! grep -qx cron "$ST/services" 2>/dev/null; then
		say "  - restart cron (leave the RAM copy of /etc)"; "$T/etc/init.d/cron" restart
	fi
	rm -rf "${R:?}"/b[0-9] "${R:?}/etc" "${R:?}/lib-extra"
	rm -f "$ST/mounts" "$ST/mounts.rev" "$ST/blocks" "$ST/services"
	log "revert done"
	say "Reverted: the router runs its own files again."
	flash_changes
	rm -f "$ST/stamp"
	# the saved BusyBox goes last: this script may be running on it
	rm -rf "${R:?}/bin"
}

# ------------------------------------------------------------------ main
CMD="$1"; [ $# -gt 0 ] && shift
BLOCK=""
case "$CMD" in start) BLOCK="$1"; [ $# -gt 0 ] && shift ;; esac
while [ $# -gt 0 ]; do
	case "$1" in
		--apply) DRY=0; shift ;;
		--dry-run) DRY=1; shift ;;
		--artifacts) [ $# -ge 2 ] || die "--artifacts needs a directory"; ARTIFACTS="$2"; shift 2 ;;
		--auto-revert) [ $# -ge 2 ] || die "--auto-revert needs seconds"; AUTO_REVERT="$2"; shift 2
		               case "$AUTO_REVERT" in ''|*[!0-9]*) die "--auto-revert needs a number of seconds" ;; esac ;;
		--force) FORCE=1; shift ;;
		--from-timer) FROM_TIMER=1; shift ;;
		-h|--help) usage 0 ;;
		*) die "unknown option: $1" ;;
	esac
done

case "$CMD" in
	list)
		for b in 1 2 3 4 5 6 7; do say "$b $(block_name "$b")"; done
		say "Order: 1, 2, 3, 4, 5, 6 (7 after 2 and 3). Dropbear (SSH) is never touched." ;;
	start)   [ -n "$BLOCK" ] || usage 1; cmd_start "$BLOCK" ;;
	status)  cmd_status ;;
	confirm) cmd_confirm ;;
	revert)  cmd_revert ;;
	''|-h|--help|help) usage 0 ;;
	*) die "unknown command '$CMD' (list, start N, status, confirm, revert)" ;;
esac
