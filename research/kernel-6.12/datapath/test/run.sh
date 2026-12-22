#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Test of the patches of ../ in QEMU, on the PC kernel (6.12.112, KASAN) of ../../wave600-gen6b/mock/Dockerfile.
# Usage, in that container:  run.sh PORT_CHECKOUT      (the port with every patch of ../ applied)
set -eu
grep -q "^CONFIG_KASAN=y" /linux/.config || { echo "KASAN is not in the test kernel: rebuild the image of mock/Dockerfile"; exit 1; }
here=$(cd "$(dirname "$0")" && pwd)
files=$1/target/linux/lantiq/files
m=/tmp/datapath; rm -rf "$m"; mkdir -p "$m/include"
cp "$here/grx500_datapath.c" "$m/"
cp "$files/drivers/net/ethernet/grx500-datapath.c" "$m/driver.c"
cp -R "$files/include/linux" "$m/include/"
cp "$files/arch/mips/include/asm/mach-lantiq/grx500/lantiq_dmax.h" "$m/include/"
# The functions of the other modules that this test never calls: refused with an error, and said so
: > "$m/stubs.h"
printf 'obj-m := grx500_datapath.o\nccflags-y := -I$(src)/include -Wno-uninitialized -Wno-unused-variable -Wno-unused-function -Wno-missing-prototypes -Wno-missing-declarations\n' > "$m/Makefile"
make -s -C /linux M="$m" KBUILD_MODPOST_WARN=1 modules > "$m/first.log" 2>&1 || { cat "$m/first.log"; exit 1; }
nm -u "$m/grx500_datapath.o" | awk '$2 != "__this_module" {print $2}' > "$m/undefined"
nm /linux/vmlinux | awk '{print $3}' > "$m/kernel"
python3 - "$m" <<'PY'
import re, sys, glob
m = sys.argv[1]
names = set(open(m + "/undefined").read().split()) - set(open(m + "/kernel").read().split())
heads = "\n".join(open(f).read() for f in glob.glob(m + "/include/**/*.h", recursive=True) + ["/linux/include/net/dsa.h"])
heads = re.sub(r"/\*.*?\*/", "", heads, flags=re.S)
with open(m + "/stubs.h", "w") as out:
    for n in sorted(names):
        d = re.search(r"^[ \t]*(?:extern )?([\w \t*]+?[ *])" + n + r"\s*\(([^;{]*)\);", heads, re.M)
        if not d:
            sys.exit("no declaration found for " + n)
        ret = d.group(1).replace("extern", "").strip()
        body = "" if ret == "void" else "return ERR_PTR(-ENODEV);" if "*" in ret else "return (%s)-ENODEV;" % ret
        args = [a if re.search(r"[\w\]]\s*$", a) and len(a.split()) > 1 and a.split()[-1] not in ("int", "u32", "bool") else a + " a%d" % i
                for i, a in enumerate(d.group(2).split(","))] if d.group(2).strip() != "void" else ["void"]
        out.write("%s %s(%s) { WARN_ONCE(1, \"%s\"); %s }\n" % (ret, n, ",".join(args), n, body))
PY
make -s -C /linux M="$m" modules

r=/tmp/datapath-root; rm -rf "$r"; cp -a /rootfs "$r"; cp "$m/grx500_datapath.ko" "$r/"
cat > "$r/init" <<'I'
#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t debugfs debugfs /sys/kernel/debug
insmod /grx500_datapath.ko
sh -ex /doc.sh 2>&1 | sed "s/^/DOC /"; echo "DOC end"
rmmod grx500_datapath && echo "TEST module removed"
sleep 6; echo scan > /sys/kernel/debug/kmemleak; sleep 1; echo scan > /sys/kernel/debug/kmemleak
dmesg | grep -E "TEST |RX checksum|BUG|KASAN|WARNING|Call Trace|refcount|kmemleak:"
poweroff -f
I
# The commands of the bench procedure, read from the page itself
doc=$here/../../../../docs/HARDWARE_MAX_6.12.md
sed -n '/<!-- run.sh: start -->/,/<!-- run.sh: end -->/p' "$doc" | grep -vE '^(```|<!--)' | sed 's/^sleep .*/sleep 1/' > "$r/doc.sh"
[ -s "$r/doc.sh" ] || { echo "no procedure in $doc"; exit 1; }
chmod +x "$r/init"; (cd "$r" && find . | cpio -o -H newc --quiet | gzip -1) > /tmp/datapath.gz
[ -w /dev/kvm ] && accel="-accel kvm" || accel=	# much faster: docker run --device /dev/kvm
timeout 300 qemu-system-x86_64 $accel -cpu max -m 1500 -smp 2 -nographic -no-reboot -kernel /linux/arch/x86/boot/bzImage \
	-initrd /tmp/datapath.gz -append "console=ttyS0 panic=-1 quiet" 2>&1 | tr -d '\r' | tee /tmp/datapath.out
if grep -qE "BUG|KASAN|WARNING|refcount|[1-9][0-9]* new suspected" /tmp/datapath.out; then echo "the kernel complained"; exit 1; fi
if grep "^DOC " /tmp/datapath.out | grep -qiE "error|invalid|not found|can't|nonexistent|no such"; then echo "procedure: a command failed"; exit 1; fi
grep -q "^DOC cpu[0-9]* rx_copy frames=" /tmp/datapath.out || { echo "procedure: cpu_cost shows nothing"; exit 1; }
[ "$(grep -c "^DOC on=1 " /tmp/datapath.out)" = 3 ] || { echo "procedure: a reading is missing"; exit 1; }
grep -q "^DOC mode=1 .*good=[1-9][0-9]* .*missed=0 false_alarm=0" /tmp/datapath.out || { echo "procedure: rx_csum shows nothing"; exit 1; }
grep -q "TEST module removed" /tmp/datapath.out
grep -q "TEST RESULT: PASS" /tmp/datapath.out
