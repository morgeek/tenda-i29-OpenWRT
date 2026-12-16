#!/bin/sh
# overlay_guard.sh / install_ipk.sh / deploy gate on a REAL overlayfs, with the faults that matter:
# full flash, damaged package, wrong or hostile backup, deleted /rom files, interrupted state.
# Runs in a throwaway privileged openwrt/rootfs container (BusyBox 1.30.1, like the i29).
# /tmp must be a tmpfs, as on the router (docker run --tmpfs /tmp): deleted-file markers (character
# device 0/0) cannot be created on the overlayfs of the container itself.
set -e
SRC=/src
GUARD="$SRC/tools/overlay_guard.sh"
fail=0
ok() { echo "ok: $*"; }
ko() { echo "FAIL: $*"; fail=1; }
expect() { # $1 = what, $2 = expected exit code, then the command
	_w=$1; _e=$2; shift 2
	_rc=0; "$@" > /tmp/out.log 2>&1 || _rc=$?
	if [ "$_rc" = "$_e" ]; then ok "$_w"; else ko "$_w (exit $_rc, expected $_e)"; sed 's/^/    /' /tmp/out.log; fi
}
same() { # no diff in this image: show the lines of each file that the other one lacks
	cmp -s "$1" "$2" && return 0
	grep -vxF -f "$2" "$1" | sed 's/^/    expected: /'
	grep -vxF -f "$1" "$2" | sed 's/^/    got:      /'
	return 1
}
# type + mode + owner + content/target of every entry
manifest() {
	( cd "$1" && find . | sort | while read -r f; do
		if [ -L "$f" ]; then echo "L $f -> $(readlink "$f")"
		elif [ -d "$f" ]; then echo "D $(ls -ld "$f" | awk '{print $1,$3,$4}') $f"
		elif [ -c "$f" ]; then echo "C $(ls -l "$f" | awk '{print $5,$6}') $f"
		else echo "F $(ls -l "$f" | awk '{print $1,$3,$4}') $(md5sum < "$f" | cut -c1-32) $f"; fi
	done )
}
mount_overlay() { # $1 = size
	mkdir -p /overlay /tmp/m
	mount -t tmpfs -o "size=$1" tmpfs /overlay
	mkdir -p /overlay/upper /overlay/work
}
merge() { mount -t overlay overlay -o lowerdir=/tmp/rom,upperdir=/overlay/upper,workdir=/overlay/work /tmp/m; }

mkdir -p /tmp /var/lock
echo "=== overlay not mounted"
expect "backup refuses without a mounted /overlay" 1 sh "$GUARD" backup
expect "check refuses without a mounted /overlay" 1 sh "$GUARD" check "$SRC"

echo "=== backup / restore round trip"
mkdir -p /tmp/rom/etc/config /tmp/rom/usr/lib/old /tmp/rom/www
echo rom > /tmp/rom/etc/passwd; echo rom > /tmp/rom/etc/vendor; echo rom > /tmp/rom/www/index.html
echo lib > /tmp/rom/usr/lib/old/lib.so
mount_overlay 3m
merge
echo "PasswordAuth off" > /tmp/m/etc/config/dropbear
echo secret > /tmp/m/etc/key; chmod 600 /tmp/m/etc/key
mkdir -p /tmp/m/etc/dropbear /tmp/m/usr/sbin; chmod 700 /tmp/m/etc/dropbear
echo hostkey > /tmp/m/etc/dropbear/host; chmod 600 /tmp/m/etc/dropbear/host
dd if=/dev/urandom of=/tmp/m/usr/sbin/dropbear bs=1k count=200 2>/dev/null; chmod 755 /tmp/m/usr/sbin/dropbear
ln -s /usr/sbin/dropbear /tmp/m/usr/sbin/ssh
echo "name with space" > "/tmp/m/etc/a file"
rm /tmp/m/etc/vendor			# whiteout
[ -c /overlay/upper/etc/vendor ] && ok "test setup: deleted /rom file is a whiteout" || ko "no whiteout created"
manifest /overlay/upper > /tmp/before.upper
manifest /tmp/m > /tmp/before.merged

expect "backup succeeds" 0 sh "$GUARD" backup
cat /tmp/out.log
B=/tmp/i29-overlay-backup.tar.gz
SHA=$(sha256sum "$B" | cut -d' ' -f1)
[ "$(ls -l "$B" | cut -c1-10)" = "-rw-------" ] && ok "backup is 0600" || ko "backup is readable by others"
[ "$(manifest /overlay/upper | md5sum)" = "$(md5sum < /tmp/before.upper)" ] && ok "backup changed nothing" || ko "backup changed the overlay"

# A bad upgrade: changed, deleted, added, file<->directory, whiteout gone
echo "PasswordAuth on" > /tmp/m/etc/config/dropbear
chmod 644 /tmp/m/etc/key
rm -r /tmp/m/etc/dropbear
echo broken > /tmp/m/etc/vendor
rm "/tmp/m/etc/a file"; mkdir "/tmp/m/etc/a file"; echo x > "/tmp/m/etc/a file/x"
rm /tmp/m/usr/sbin/ssh; mkdir -p /tmp/m/new/deep; echo n > /tmp/m/new/deep/n; ln -s /tmp/m/new /tmp/m/usr/sbin/ssh
echo half > /tmp/m/etc/key2.i29new
INODE=$(ls -i /overlay/upper/usr/sbin/dropbear | awk '{print $1}')
manifest /overlay/upper > /tmp/broken.upper

expect "restore refuses a wrong SHA-256" 1 sh "$GUARD" restore "$B" 0000 --no-reboot
head -c 20000 "$B" > /tmp/cut.tgz
expect "restore refuses a truncated backup" 1 sh "$GUARD" restore /tmp/cut.tgz "$(sha256sum /tmp/cut.tgz | cut -d' ' -f1)" --no-reboot
mkdir -p /tmp/evil/upper /tmp/evil/etc; echo x > /tmp/evil/etc/passwd
tar -C /tmp/evil -czf /tmp/evil.tgz upper etc
expect "restore refuses entries outside upper/" 1 sh "$GUARD" restore /tmp/evil.tgz "$(sha256sum /tmp/evil.tgz | cut -d' ' -f1)" --no-reboot
[ "$(manifest /overlay/upper | md5sum)" = "$(md5sum < /tmp/broken.upper)" ] && ok "refused restores changed nothing" || ko "a refused restore changed the overlay"

expect "restore succeeds" 0 sh "$GUARD" restore "$B" "$SHA" --no-reboot
umount /tmp/m; merge	# what the next boot sees
manifest /overlay/upper > /tmp/after.upper
manifest /tmp/m > /tmp/after.merged
same /tmp/before.upper /tmp/after.upper && ok "/overlay/upper identical to the saved state" || ko "upper differs"
same /tmp/before.merged /tmp/after.merged && ok "merged root identical after a remount" || ko "merged root differs"
[ "$(ls -i /overlay/upper/usr/sbin/dropbear | awk '{print $1}')" = "$INODE" ] && ok "unchanged SSH server not rewritten" || ko "SSH server rewritten"
expect "restore can be run again" 0 sh "$GUARD" restore "$B" "$SHA" --no-reboot

# Onto an empty overlay (after a factory reset), from the PC copy
umount /tmp/m; umount /overlay; mount_overlay 3m
expect "restore onto an empty overlay" 0 sh "$GUARD" restore "$B" "$SHA" --no-reboot
manifest /overlay/upper > /tmp/empty.upper
same /tmp/before.upper /tmp/empty.upper && ok "empty overlay restored identically" || ko "restore onto an empty overlay differs"
umount /overlay

echo "=== free space and package checks"
mount_overlay 3m
expect "check passes with 3 MiB free" 0 sh "$GUARD" check "$SRC"; cat /tmp/out.log
# Extra packages (CI artifacts) are counted: a synthetic 1200 kB incompressible busybox no longer fits.
mkdir -p /tmp/xp/data/bin /tmp/xp/outer /tmp/art /tmp/noart
dd if=/dev/urandom of=/tmp/xp/data/bin/busybox bs=1000 count=1200 2>/dev/null
tar -czf /tmp/xp/outer/data.tar.gz -C /tmp/xp/data ./bin
echo 2.0 > /tmp/xp/outer/debian-binary
tar -czf /tmp/xp/outer/control.tar.gz -C /tmp/xp/outer ./debian-binary
tar -czf /tmp/art/busybox_9.9-1_mips_mips32.ipk -C /tmp/xp/outer ./debian-binary ./data.tar.gz ./control.tar.gz
expect "check counts extra packages and refuses when they do not fit" 1 sh "$GUARD" check "$SRC" /tmp/art
grep -q 'extra: busybox_9.9-1_mips_mips32.ipk' /tmp/out.log && ok "the extra package is listed with its size" || ko "extra package not listed"
# The same files given twice (repo + artifact of the same package) are counted once.
mkdir -p /tmp/dup/outer /tmp/duprepo
tar -czf /tmp/dup/outer/data.tar.gz -C "$SRC/luci-app-i29-pro" .
echo 2.0 > /tmp/dup/outer/debian-binary
tar -czf /tmp/dup/outer/control.tar.gz -C /tmp/dup/outer ./debian-binary
tar -czf /tmp/duprepo/luci-app-i29-pro_9_all.ipk -C /tmp/dup/outer ./debian-binary ./data.tar.gz ./control.tar.gz
sh "$GUARD" check "$SRC" > /tmp/n1.log 2>&1 || true
sh "$GUARD" check "$SRC" /tmp/duprepo > /tmp/n2.log 2>&1 || true
n1=$(sed -n 's/.*about \([0-9]*\) KiB needed.*/\1/p' /tmp/n1.log); n2=$(sed -n 's/.*about \([0-9]*\) KiB needed.*/\1/p' /tmp/n2.log)
[ -n "$n1" ] && [ "$n1" = "$n2" ] && ok "a package given twice is counted once ($n1 KiB)" || ko "duplicate counted twice ($n1 vs $n2 KiB)"
rm -rf /tmp/dup /tmp/duprepo /tmp/n1.log /tmp/n2.log
# Packages removed before the install (deploy, step 1b): only their exact copies in /overlay count as room.
UP=/overlay/upper
mkdir -p /tmp/opt "$UP/usr/sbin"; cp "$SRC"/packages/optional/dnsmasq_*.ipk /tmp/opt/
need_of() { sed -n 's/.*about \([0-9]*\) KiB needed.*/\1/p' /tmp/out.log; }
sh "$GUARD" check "$SRC" --freed /tmp/opt > /tmp/out.log 2>&1 || true; f0=$(need_of)
tar -xzOf /tmp/opt/dnsmasq_*.ipk ./data.tar.gz | tar -xz -C "$UP" ./usr/sbin/dnsmasq
sh "$GUARD" check "$SRC" --freed /tmp/opt > /tmp/out.log 2>&1 || true; f1=$(need_of)
echo changed >> "$UP/usr/sbin/dnsmasq"
sh "$GUARD" check "$SRC" --freed /tmp/opt > /tmp/out.log 2>&1 || true; f2=$(need_of)
[ -n "$f0" ] && [ "$f0" -gt $((f1 + 60)) ] && [ "$f2" = "$f0" ] && ok "a package removed first gives its room back ($f0 -> $f1 KiB), a changed file does not" || ko "room given back: $f0 / $f1 / $f2 KiB"
rm -rf /tmp/opt "$UP/usr/sbin/dnsmasq"
expect "check refuses an extra directory without packages" 1 sh "$GUARD" check "$SRC" /tmp/noart
expect "check refuses a missing extra" 1 sh "$GUARD" check "$SRC" /tmp/nothing-here
rm -rf /tmp/xp /tmp/art /tmp/noart
umount /overlay; mount_overlay 600k
expect "check refuses a nearly full overlay" 1 sh "$GUARD" check "$SRC"; tail -1 /tmp/out.log
umount /overlay; mount_overlay 3m
mkdir -p /tmp/repo; cp -r "$SRC/packages" "$SRC/luci-app-i29-pro" /tmp/repo/
P=$(ls /tmp/repo/packages/luci/uhttpd_*.ipk)
head -c 15000 "$P" > "$P.cut"; mv "$P.cut" "$P"
expect "check refuses a truncated package" 1 sh "$GUARD" check /tmp/repo; tail -1 /tmp/out.log
ls -d /tmp/i29_guard.* 2>/dev/null && ko "temp dir leaked" || ok "no temp dir left"

echo "=== deploy gate"
mkdir -p /usr/libexec/rpcd; echo old > /usr/libexec/rpcd/i29pro
manifest /etc | md5sum > /tmp/etc.before
expect "deploy --check stops before any change" 0 sh "$SRC/tools/deploy_pro_stack.sh" --ap-mode --check
grep -q 'extra: dnsmasq_' /tmp/out.log && ko "optional packages counted without being asked for" || ok "optional packages left out by default"
expect "deploy --router-mode --check passes" 0 sh "$SRC/tools/deploy_pro_stack.sh" --router-mode --check
grep -q 'extra: dnsmasq_' /tmp/out.log && ok "router mode keeps dnsmasq (DHCP and DNS)" || ko "router mode would remove dnsmasq"
expect "upgrade stops until the backup is saved" 3 sh "$SRC/tools/deploy_pro_stack.sh" --ap-mode
grep -q 'nothing was installed' /tmp/out.log && ok "it says so" || ko "no explanation printed"
expect "upgrade refuses a SHA-256 that does not match" 1 sh "$SRC/tools/deploy_pro_stack.sh" --ap-mode --backup-saved abcd
[ "$(manifest /etc | md5sum)" = "$(cat /tmp/etc.before)" ] && [ "$(cat /usr/libexec/rpcd/i29pro)" = old ] \
	&& ok "the gate changed nothing" || ko "the gate changed files"

echo "=== install_ipk.sh: full flash and unchanged files"
DB=$(ls "$SRC"/packages/dropbear_*.ipk)
mkdir -p /tmp/sbin.real; cp -a /usr/sbin/. /tmp/sbin.real/
mount -t tmpfs -o size=64k tmpfs /usr/sbin
echo "previous version" > /usr/sbin/dropbear; chmod 755 /usr/sbin/dropbear
expect "install fails when the flash is full" 1 sh "$SRC/tools/install_ipk.sh" "$DB"
[ "$(cat /usr/sbin/dropbear)" = "previous version" ] && ok "the previous SSH server is intact" || ko "SSH server damaged by a full flash"
ls /usr/sbin/*.i29new 2>/dev/null && ko "partial file left" || ok "no partial file left"
umount /usr/sbin
sh "$SRC/tools/install_ipk.sh" "$DB" >/dev/null
I1=$(ls -i /usr/sbin/dropbear | awk '{print $1}')
sh "$SRC/tools/install_ipk.sh" "$DB" >/dev/null
[ "$(ls -i /usr/sbin/dropbear | awk '{print $1}')" = "$I1" ] && ok "an identical SSH server is not rewritten" || ko "identical file rewritten"
head -c 100000 "$DB" > /tmp/cut.ipk
expect "install refuses a truncated package" 1 sh "$SRC/tools/install_ipk.sh" /tmp/cut.ipk
[ "$(ls -i /usr/sbin/dropbear | awk '{print $1}')" = "$I1" ] && ok "nothing written from it" || ko "truncated package partly installed"

[ "$fail" = 0 ] && echo "overlay guard test PASSED" || { echo "overlay guard test FAILED"; exit 1; }
