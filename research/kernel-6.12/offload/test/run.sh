#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Test of the patches of ../ in QEMU, on the PC kernel (6.12.112, KASAN) of ../../wave600-gen6b/mock/Dockerfile.
# Usage, in that container:  run.sh PORT_CHECKOUT
# PORT_CHECKOUT is the port with the patches to test. Without 0001 the test must fail; without 0002 its part is left out.
set -eu
grep -q "^CONFIG_KASAN=y" /linux/.config || { echo "KASAN is not in the test kernel: rebuild the image of mock/Dockerfile"; exit 1; }
grep -q "^CONFIG_BUG=y" /linux/.config || echo "note: no CONFIG_BUG in this test kernel, its WARN_ON say nothing"
here=$(cd "$(dirname "$0")" && pwd)
files=$1/target/linux/lantiq/files
m=/tmp/offload; rm -rf "$m"; mkdir -p "$m/include/linux"
cp "$here/offload_test.c" "$here/fake_switch.h" "$files/drivers/net/ethernet/grx500-dsa.c" "$m/"
cp "$files/include/linux/grx500-pae.h" "$files/include/linux/grx500-gswip.h" "$m/include/linux/"

# The functions under test come from the real sources, not from a copy
extract() { python3 - "$@" <<'PY'
import re, sys
src = open(sys.argv[1]).read()
for name in sys.argv[2:]:
    m = re.search(r"^[a-z][\w \t\n*]*\b" + name + r"\([^;{]*\)\n\{", src, re.M)
    print(src[m.start():src.index("\n}\n", m.start()) + 3])
PY
}
extract "$files/drivers/net/ethernet/grx500-datapath.c" grx500_conduit_priv grx500_pae_flow_lookup grx500_pae_parse_mangle \
	grx500_pae_cls_replace grx500_pae_cls_destroy grx500_pae_cls_stats grx500_ft_block_cb grx500_setup_tc \
	grx500_dcdp_setup_tc > "$m/datapath_extract.h"
extract /linux/net/netfilter/nf_flow_table_offload.c nf_flow_table_block_setup nf_flow_table_block_offload_init \
	nf_flow_table_offload_cmd > "$m/nft_extract.h"
right=
if grep -q right_fdb_store "$m/grx500-dsa.c"; then right=-DTEST_RIGHT_FDB; else echo "0002 is not applied: right_fdb left out"; fi
printf 'obj-m := offload_test.o\nccflags-y := -I$(src)/include -Wno-unused-variable -Wno-unused-value %s\n' "$right" > "$m/Makefile"
make -s -C /linux M="$m" modules

r=/tmp/offload-root; rm -rf "$r"; cp -a /rootfs "$r"; cp "$m/offload_test.ko" "$r/"
cat > "$r/init" <<'I'
#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t debugfs debugfs /sys/kernel/debug
insmod /offload_test.ko
if [ -e /sys/bus/platform/drivers/grx500-dsa/grx500-dsa/right_fdb ]; then sh -x /doc.sh 2>&1 | sed "s/^/DOC /"; fi
rmmod offload_test && echo "TEST module removed"
sleep 6; echo scan > /sys/kernel/debug/kmemleak; sleep 1; echo scan > /sys/kernel/debug/kmemleak
dmesg | grep -E "TEST |BUG|KASAN|WARNING|Call Trace|refcount|kmemleak:"
poweroff -f
I
# The commands of the bench procedure, read from the page itself, with an address in place of <MAC>
doc=$here/../../../../docs/reference/HW_BRIDGE_OFFLOAD_6.12.md
sed -n '/<!-- run.sh: start -->/,/<!-- run.sh: end -->/p' "$doc" | grep -vE '^(```|<!--)' | sed 's/<MAC of PC[01]>/02:11:22:33:44:55/' > "$r/doc.sh"
[ -s "$r/doc.sh" ] || { echo "no procedure in $doc"; exit 1; }
chmod +x "$r/init"; (cd "$r" && find . | cpio -o -H newc --quiet | gzip -1) > /tmp/offload.gz
# la57=off: see follow.sh
timeout 300 qemu-system-x86_64 -cpu max,la57=off -m 1500 -smp 2 -nographic -no-reboot -kernel /linux/arch/x86/boot/bzImage \
	-initrd /tmp/offload.gz -append "console=ttyS0 panic=-1 quiet" 2>&1 | tr -d '\r' | tee /tmp/offload.out
if grep -qE "TEST FAIL|BUG|KASAN|WARNING|refcount|[1-9][0-9]* new suspected" /tmp/offload.out; then echo "a check failed, or the kernel complained"; exit 1; fi
if [ -n "$right" ]; then
	grep -q "^DOC 02:11:22:33:44:55 port 5" /tmp/offload.out || { echo "procedure: the entry does not show"; exit 1; }
	if grep "^DOC " /tmp/offload.out | grep -qiE "error|invalid|not found|can't|nonexistent"; then echo "procedure: a command failed"; exit 1; fi
fi
grep -q "TEST module removed" /tmp/offload.out
grep -q "TEST RESULT: PASS" /tmp/offload.out
