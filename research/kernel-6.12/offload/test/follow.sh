#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# right_auto of grx500-dsa.c in front of the real bridge of Linux 6.12.122, in QEMU, with KASAN and lockdep. About two minutes.
# Usage, in the container of ../../wave600-gen6b/mock/Dockerfile:
#   kernel.sh /somewhere/kernel			once, some minutes
#   follow.sh PORT_CHECKOUT /somewhere/kernel	PORT_CHECKOUT: the port with the patches to test
# Four virtual machines at the same time: the commands of the documentation, what must empty the table, long flows, and
# changes under traffic. The driver listens for 5 s after a change; here 0.1 s, and 3 s for the long flows, where the time
# without a table is looked at. la57=off: with five levels of page tables Linux 6.12 forgets them for a moment when it
# starts, and a timer interrupt just then is a false alarm of KASAN, which is off from then on.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
files=$1/target/linux/lantiq/files kernel=$2
parts=${PARTS:-doc rules flows changes}
m=/tmp/follow; mkdir "$m"
build() { # build <name> <seconds of listening, as C> <pause of the work, as C>
	mkdir -p "$m/$1/include/linux"
	cp "$here/follow_test.c" "$here/fake_switch.h" "$m/$1/"
	cp "$files/include/linux/grx500-gswip.h" "$m/$1/include/linux/"
	sed "s|^#define GRX500_DSA_AUTO_LISTEN.*|#define GRX500_DSA_AUTO_LISTEN ($2)|
		s|schedule_delayed_work(&priv->auto_work, HZ)|schedule_delayed_work(\&priv->auto_work, $3)|" \
		"$files/drivers/net/ethernet/grx500-dsa.c" > "$m/$1/grx500-dsa.c"
	[ "$(diff "$files/drivers/net/ethernet/grx500-dsa.c" "$m/$1/grx500-dsa.c" | grep -c '^>')" -ge 1 ]
	printf 'obj-m := follow_test.o\nccflags-y := -I$(src)/include -Wno-unused-variable -Wno-unused-value\n' > "$m/$1/Makefile"
	make -s -C "$kernel" M="$m/$1" modules
}
build usual "${LISTEN:-3 * HZ}" HZ & b1=$!
build fast "HZ / 10" "HZ / 20" & b2=$!
wait $b1; wait $b2

# The commands of the documentation, read from the page itself
sed -n '/<!-- follow.sh: start -->/,/<!-- follow.sh: end -->/p' "$here/../../../../docs/reference/HW_BRIDGE_OFFLOAD_6.12.md" |
	grep -vE '^(```|<!--)' > "$m/doc.sh" || true	# if there is none, the first machine says so

for part in $parts; do
	r=$m/root-$part; cp -a /rootfs "$r"
	mod=fast; cpus=2
	case $part in flows) mod=usual;; changes) cpus=4;; esac
	cp "$m/$mod/follow_test.ko" "$m/doc.sh" "$here/follow_guest.sh" "$r/"
	printf '#!/bin/sh\nexec /bin/sh /follow_guest.sh %s\n' $part > "$r/init"; chmod +x "$r/init"
	(cd "$r" && find . | cpio -o -H newc --quiet | gzip -1) > "$m/$part.gz"
	timeout 600 qemu-system-x86_64 -cpu max,la57=off -m 900 -smp $cpus -nographic -no-reboot -kernel "$kernel/arch/x86/boot/bzImage" \
		-initrd "$m/$part.gz" -append "console=ttyS0 panic=-1 quiet" < /dev/null 2>&1 | tr -d '\r' > "$m/$part.out" &
done
wait
bad=0
for part in $parts; do
	echo "== $part"
	grep -E "TEST|DOC|BUG|KASAN|WARNING|INFO:|Call Trace|refcount|new suspected" "$m/$part.out" | sed 's/^.*TEST /TEST /' || true
	if grep -qE "TEST FAIL|BUG|KASAN|WARNING|INFO:|refcount|[1-9][0-9]* new suspected" "$m/$part.out"; then bad=1; fi
	grep -q "TEST END $part" "$m/$part.out" || { echo "$part: did not reach its end"; tail -5 "$m/$part.out"; bad=1; }
	grep -q "TEST driver removed: 0 addresses left, breach=0 late=0" "$m/$part.out" || { echo "$part: bad end"; bad=1; }
done
[ $bad = 0 ] && echo "TEST RESULT: PASS" || { echo "TEST RESULT: FAIL"; exit 1; }
