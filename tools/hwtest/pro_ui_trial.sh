#!/bin/sh
# Try the /pro/ of a branch on the i29 (Linux 6.12) without installing it: the files are copied to /tmp and mounted over
# the installed ones. A restart, or "stop", brings the installed version back. Plan: docs/reference/PRO_UI_AUDIT_6.12.md.
#   on the computer:  sh tools/hwtest/pro_ui_trial.sh pack > /tmp/pro-trial.tar.gz
#                     then copy that file and this script to /tmp on the router
#   on the router:    sh /tmp/pro_ui_trial.sh start | status | stop
# Settings saved in /pro/ during the trial are real and stay: "start" saves the configuration first
# (/tmp/pro-trial-before.tar.gz, to copy off the router), "stop" lists what changed since.
# Not replaced: i29prod (an unanswered connection watch is then shown only by the slower i29pro answer).
set -u
T=/tmp/pro-trial
BEFORE=/tmp/pro-trial-before.tar.gz
FILES="usr/libexec/rpcd/i29pro usr/sbin/i29-health-guard.sh"
DIRS="www/pro etc/rc.button etc/hotplug.d"

die() { echo "ERROR: $*" >&2; exit 1; }
mounted() { grep -q " /$1 " /proc/mounts; }

pack() {
	root=$(cd "$(dirname "$0")/../.." && pwd)
	w=$(mktemp -d) || exit 1
	k=$root/research/kernel-6.12/files
	mkdir -p "$w/usr/libexec/rpcd" "$w/usr/libexec/i29pro" "$w/usr/sbin" "$w/www/pro" "$w/etc/rc.button" "$w/etc/hotplug.d/net"
	cp "$root/luci-app-i29-pro/usr/libexec/rpcd/i29pro" "$w/usr/libexec/rpcd/i29pro"
	cp "$root"/luci-app-i29-pro/usr/libexec/i29pro/*.lua "$w/usr/libexec/i29pro/"
	cp "$root/tools/i29-health-guard.sh" "$w/usr/sbin/"
	cp "$root"/luci-app-i29-pro/www/pro/* "$w/www/pro/"
	cp "$k/etc/rc.button/reset" "$w/etc/rc.button/"
	cp "$k/etc/hotplug.d/net/30-i29-reapply" "$w/etc/hotplug.d/net/"
	chmod 755 "$w"/usr/libexec/rpcd/i29pro "$w"/usr/sbin/* "$w"/etc/rc.button/* "$w"/etc/hotplug.d/net/*
	git -C "$root" rev-parse HEAD > "$w/commit"
	tar -C "$w" -czf - commit usr www etc
	rm -rf "${w:?}"
}

etc_sums() { find /etc/config /etc/crontabs /etc/i29pro_* -type f 2>/dev/null | sort | xargs md5sum 2>/dev/null; }

start() {
	[ "$(cat /etc/i29pro_platform 2>/dev/null)" = owrt ] || die "this is not the Linux 6.12 image with /pro/"
	for m in $FILES $DIRS; do mounted "$m" && die "a trial is already running (stop it first)"; done
	[ -s /tmp/pro-trial.tar.gz ] || die "/tmp/pro-trial.tar.gz is missing"
	for m in $FILES $DIRS; do [ -e "/$m" ] || die "/$m does not exist on this image"; done
	t=$(uci -q get rpcd.@rpcd[0].timeout)
	[ "${t:-30}" -le 600 ] || die "rpcd timeout is $t: above 600 rpcd does not restart. First: uci set rpcd.@rpcd[0].timeout=30; uci commit rpcd"
	sysupgrade -b "$BEFORE" || die "backup failed, nothing changed"
	rm -rf /tmp/pro-trial; mkdir -p "$T/new"
	tar -C "$T/new" -xzf /tmp/pro-trial.tar.gz || die "bad archive, nothing changed"
	# Whole folders: start from what the image holds, then add ours
	for d in etc/rc.button etc/hotplug.d; do
		mkdir -p "$T/dir/$d"; cp -a "/$d/." "$T/dir/$d/"; cp -a "$T/new/$d/." "$T/dir/$d/"
	done
	mkdir -p "$T/dir/www/pro"; cp -a "$T/new/www/pro/." "$T/dir/www/pro/"
	etc_sums > "$T/etc.md5"
	for f in $FILES; do mount -o bind "$T/new/$f" "/$f" || { stop; die "mount of $f failed"; }; done
	for d in $DIRS; do mount -o bind "$T/dir/$d" "/$d" || { stop; die "mount of $d failed"; }; done
	/usr/libexec/rpcd/i29pro list >/dev/null || { stop; die "the new plugin does not run here"; }
	echo "Trial running: $(cut -c1-12 "$T/new/commit"). Reload the page. Backup: $BEFORE (copy it off the router)."
}

stop() {
	for m in $DIRS $FILES; do mounted "$m" && { umount "/$m" || umount -l "/$m"; }; done
	echo "Installed version back."
	[ -f "$T/etc.md5" ] || return 0
	etc_sums > "$T/etc.now"
	echo "Configuration files changed since start:"
	cat "$T/etc.md5" "$T/etc.now" | sort | uniq -u | sed 's/^[0-9a-f]* */  /' | sort -u
}

status() {
	for m in $FILES $DIRS; do mounted "$m" && echo "trial     /$m" || echo "installed /$m"; done
	[ -f "$T/new/commit" ] && echo "commit $(cat "$T/new/commit")"
	return 0
}

case "${1:-}" in
	pack|start|stop|status) "$1" ;;
	*) sed -n '2,11p' "$0"; exit 1 ;;
esac
