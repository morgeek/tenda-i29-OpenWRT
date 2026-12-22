#!/bin/sh
# Build the wave600 driver against the fake firmware and run scenario.py in QEMU.
# Usage, in the container of ./Dockerfile:  run.sh DRIVER_DIR GRX500_DATAPATH_C GRX500_DCDP_H [gen6b:dc ...]
set -e
grep -q "^CONFIG_KASAN=y" /linux/.config || { echo "KASAN is not in the test kernel: see kernel.config"; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd)
DRV=$1 DATAPATH=$2 DCDP_H=$3; shift 3
[ $# -gt 0 ] || set -- 1:1 1:0 0:1 0:0
M=/tmp/mock; rm -rf "$M"; mkdir -p "$M/include/linux"
cp "$DRV"/wave600*.c "$DRV"/wave600*.h "$HERE/wave600_mock.c" "$M/"
cp "$DCDP_H" "$M/include/linux/grx500-dcdp.h"
cat > "$M/include/lantiq_dmax.h" <<'H'
#include <linux/interrupt.h>
static inline int ltq_dma_chan_irq_enable(u32 ch) { return 0; }
static inline int ltq_dma_chan_irq_disable(u32 ch) { return 0; }
static inline int ltq_dma_chan_irq_callback_cfg(u32 ch, irq_handler_t h, void *d) { return 0; }
H
echo '#define mmiowb() wmb()' > "$M/include/mips_compat.h"
# The switch functions under test come from the real driver, not from a copy
python3 - "$DATAPATH" > "$M/dcdp_extract.h" <<'PY'
import re, sys
src = open(sys.argv[1]).read()
for name in ("static struct net_device *grx500_dcdp_rx_netdev(", "int grx500_dcdp_bind_netdev(", "void grx500_dcdp_unbind_netdev("):
    m = re.search("^" + re.escape(name), src, re.M)
    print(src[m.start():src.index("\n}\n", m.start()) + 3])
PY
cat > "$M/Makefile" <<'MK'
obj-m := wave600_mock.o
wave600_mock-objs := mock_main.o wave600_cfg80211.o wave600_sta.o wave600_vif.o wave600_umi.o wave600_gen6b.o wave600_dma.o wave600_recovery.o
ccflags-y := -I$(src)/include -I$(src) -include $(src)/include/mips_compat.h
MK
mv "$M/wave600_mock.c" "$M/mock_main.c"
make -s -C /linux M="$M" modules
R=/tmp/root; rm -rf $R; cp -a /rootfs $R; cp "$M/wave600_mock.ko" "$HERE/scenario.py" $R/
cat > $R/init <<'I'
#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t debugfs debugfs /sys/kernel/debug; mount -t tmpfs tmp /tmp; mount -t tmpfs run /run
dmesg -n 1; ip link set lo up
for w in $(cat /proc/cmdline); do case $w in mock=*) a=${w#mock=};; esac; done
# Stopped by a kernel oops ("Segmentation fault") or by an exception: the console is quiet, so say what the kernel saw
python3 /scenario.py "${a%:*}" "${a#*:}" || { echo "scenario stopped, end of dmesg:"; dmesg | tail -n 80; }
poweroff -f
I
chmod +x $R/init; (cd $R && find . | cpio -o -H newc --quiet | gzip -1) > /tmp/initrd.gz
rc=0
for mode in "$@"; do
	timeout 900 qemu-system-x86_64 -cpu max -m 1500 -smp 2 -nographic -no-reboot -kernel /linux/arch/x86/boot/bzImage -initrd /tmp/initrd.gz \
		-append "console=ttyS0 panic=-1 quiet ipv6.disable=1 random.trust_cpu=on mock=$mode" 2>&1 | tr -d '\r' | tee /tmp/out.$mode
	grep -q "^SCENARIO PASSED" /tmp/out.$mode || rc=1
done
exit $rc
