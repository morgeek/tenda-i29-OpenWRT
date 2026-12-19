#!/bin/bash
# Full backup of the i29 onto the Mac, required before the 8 s press (factory reset) and useful anyway.
# Read-only on flash: /overlay is copied by tools/overlay_guard.sh backup (tar into /tmp, RAM), every
# /dev/mtdNro is read twice and compared with a SHA-256 computed on the router. Nothing is written
# to flash.
#
#   tools/hwtest/full_backup.sh
#
# Result in $I29_OUT/backup-<date>/ (see common.sh): overlay tar, merged /etc tar, mtd0..mtd8 (.bin),
# SHA256SUMS, info.txt, and a last line READY or NOT READY. These files hold passwords, Wi-Fi keys,
# SSH host keys and the unredacted U-Boot environment: keep them private, never in git.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/common.sh"
GUARD="$HERE/../overlay_guard.sh"
[ -f "$GUARD" ] || die "missing $GUARD"

D=$(i29_outdir "backup-$(date +%Y%m%d-%H%M%S)")
umask 077
cd "$D"
problems=0
i29_connect

note "1/4 information"
i29 'date; uptime; uname -a; cat /proc/mtd; df -k /overlay /tmp; cat /etc/openwrt_release 2>/dev/null; true' > info.txt 2>&1

note "2/4 /overlay (overlay_guard.sh backup, into the router's RAM, then here)"
gout=$(i29 'sh -s backup /tmp/i29-overlay-backup.tar.gz' < "$GUARD") || die "overlay backup failed: $gout"
echo "$gout"
rsha=$(echo "$gout" | sed -n 's/^SHA-256: *//p')
i29 'cat /tmp/i29-overlay-backup.tar.gz' > overlay-backup.tar.gz
lsha=$(sha_local overlay-backup.tar.gz)
if [ -n "$rsha" ] && [ "$rsha" = "$lsha" ]; then note "overlay copy OK ($lsha)"
else echo "ERR: overlay copy differs (router ${rsha:-?}, Mac $lsha)"; problems=$((problems+1)); fi
echo "$lsha" > overlay-backup.sha256

note "3/4 merged /etc (what the system really sees, for reference)"
i29 'tar -C / -czf - etc 2>/dev/null' > etc-merged.tar.gz || { echo "WARN: /etc tar incomplete"; }

note "4/4 flash, every partition read twice"
for n in 0 1 2 3 4 5 6 7 8; do
	ok=0
	for try in 1 2; do
		r=$(i29 "sha256sum /dev/mtd${n}ro 2>/dev/null | cut -d' ' -f1")
		i29 "cat /dev/mtd${n}ro" > "mtd$n.a.bin"
		i29 "cat /dev/mtd${n}ro" > "mtd$n.b.bin"
		a=$(sha_local "mtd$n.a.bin"); b=$(sha_local "mtd$n.b.bin")
		if [ -n "$r" ] && [ "$a" = "$b" ] && [ "$a" = "$r" ]; then ok=1; break; fi
		note "mtd$n: reads differ (try $try): router ${r:-?} a $a b $b"
	done
	if [ $ok = 1 ]; then
		mv "mtd$n.a.bin" "mtd$n.bin"; rm -f "mtd$n.b.bin"
		note "mtd$n OK $(wc -c < "mtd$n.bin" | tr -d ' ') bytes"
	else
		case $n in
			0|6|7|8) echo "WARN: mtd$n holds the live overlay and changed between reads: both copies kept";;
			*) echo "ERR: mtd$n should never change and its reads differ"; problems=$((problems+1));;
		esac
	fi
done

shasum -a 256 ./*.bin ./*.tar.gz > SHA256SUMS
note "files in $D:"; ls -l
for n in 1 2 3 4 5; do [ -s "mtd$n.bin" ] || problems=$((problems+1)); done
[ -s overlay-backup.tar.gz ] || problems=$((problems+1))
if [ $problems = 0 ]; then
	echo "READY: overlay + U-Boot, env, calibration and kernel saved and verified in $D"
	echo "       Copy this folder to a second place (USB key or NAS) before any factory reset."
else
	echo "NOT READY: $problems problem(s) above. Do NOT do the 8 s press."
	exit 1
fi
