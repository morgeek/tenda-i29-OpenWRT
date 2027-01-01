#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# right_auto of grx500-dsa.c in front of the real bridge of Linux 6.12.122, in QEMU, with KASAN and lockdep. About five minutes on six processors.
# Usage, in the container of ../../wave600-gen6b/mock/Dockerfile:
#   kernel.sh /somewhere/kernel			once, some minutes
#   follow.sh PORT_CHECKOUT /somewhere/kernel	PORT_CHECKOUT: the port with the patches to test
# Six virtual machines at the same time: the commands of the documentation, what must empty the table, devices that come and
# go, a loud flow while the addresses take their turns, devices that move without a word, and changes under traffic. To be
# short, the driver is built three times with other times than those of the i29: see "build". la57=off: with five levels of
# page tables Linux 6.12 forgets them for a moment when it starts, and a timer interrupt just then is a false alarm of
# KASAN, which is off from then on. "turns" and "moves" measure times: their clock counts the instructions of the simulated
# processor (-icount), so that a busy computer does not add its own waits. It had once made 532 ms out of 104.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
files=$1/target/linux/lantiq/files kernel=$2
parts=${PARTS:-doc rules flows turns moves changes}
m=/tmp/follow; mkdir "$m"
build() { # build <name> [<GRX500_DSA_AUTO_...> <its value, as C>]...
	b=$m/$1; shift
	mkdir -p "$b/include/linux"
	cp "$here/follow_test.c" "$here/fake_switch.h" "$files/drivers/net/ethernet/grx500-dsa.c" "$b/"
	cp "$files/include/linux/grx500-gswip.h" "$b/include/linux/"
	while [ $# -gt 0 ]; do
		sed -i "s|^#define GRX500_DSA_AUTO_$1\t.*|#define GRX500_DSA_AUTO_$1 ($2)|" "$b/grx500-dsa.c"
		grep -qF "_$1 ($2)" "$b/grx500-dsa.c" || { echo "follow.sh: the driver has no GRX500_DSA_AUTO_$1"; return 1; }
		shift 2
	done
	printf 'obj-m := follow_test.o\nccflags-y := -I$(src)/include -Wno-unused-variable -Wno-unused-value\n' > "$b/Makefile"
	make -s -C "$kernel" M="$b" modules
}
# The i29 looks each second, gives each turn 5 s, all of them 75 s, and wants a bridge that remembers for 60 s
build usual LISTEN "3 * HZ" & b1=$!
build fast TICK "HZ / 50" AGEING 8 & b2=$!
build short TICK "HZ / 5" TURN HZ AGEING 8 & b3=$!	# all turns in 15 s
wait $b1; wait $b2; wait $b3

# The commands of the documentation, read from the page itself
sed -n '/<!-- follow.sh: start -->/,/<!-- follow.sh: end -->/p' "$here/../../../../docs/reference/HW_BRIDGE_OFFLOAD_6.12.md" |
	grep -vE '^(```|<!--)' > "$m/doc.sh" || true	# if there is none, the first machine says so

vm() { # vm <part> <options>. QEMU itself can crash before Linux says a word (seen once, 2027-01-01): that start is made again, once
	for try in 1 2; do
		{ rc=0; timeout 600 qemu-system-x86_64 -cpu max,la57=off -m 900 $2 -nographic -no-reboot -kernel "$kernel/arch/x86/boot/bzImage" \
			-initrd "$m/$1.gz" -append "console=ttyS0 panic=-1 quiet" < /dev/null 2>&1 || rc=$?; echo $rc > "$m/$1.rc"; } | tr -d '\r' > "$m/$1.out"
		case $(cat "$m/$1.rc") in 134|139) ;; *) return 0;; esac	# SIGABRT, SIGSEGV
		if grep -q TEST "$m/$1.out"; then return 0; fi
		echo "$1: QEMU crashed before the test began, start $try of 2"
	done
}

for part in $parts; do
	r=$m/root-$part; cp -a /rootfs "$r"
	mod=fast; cpus=2 clock=
	case $part in flows) mod=usual;; turns|moves) mod=short; clock="-icount shift=0,sleep=off";; changes) cpus=4;; esac
	cp "$m/$mod/follow_test.ko" "$m/doc.sh" "$here/follow_guest.sh" "$r/"
	printf '#!/bin/sh\nexec /bin/sh /follow_guest.sh %s\n' $part > "$r/init"; chmod +x "$r/init"
	(cd "$r" && find . | cpio -o -H newc --quiet | gzip -1) > "$m/$part.gz"
	vm $part "-smp $cpus $clock" &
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
