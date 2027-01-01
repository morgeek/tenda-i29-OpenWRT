#!/bin/sh
# Build the wave600 driver against the fake firmware and run scenario.py in QEMU.
# Usage, in the container of ./Dockerfile:  run.sh DRIVER_DIR GRX500_DATAPATH_C GRX500_DCDP_H [gen6b:dc[:crashes] ...]
# With a number of crashes, 1:1:100 for instance, restarts.py runs in place of scenario.py; with 1:1:client, client.py
set -e
grep -q "^CONFIG_KASAN=y" /linux/.config || { echo "KASAN is not in the test kernel: see kernel.config"; exit 1; }
grep -q "^CONFIG_DMA_API_DEBUG=y" /linux/.config || { echo "DMA_API_DEBUG is not in the test kernel: build the image again"; exit 1; }
grep -q "^CONFIG_BUG=y" /linux/.config || { echo "BUG is not in the test kernel, so its warnings are silent: build the image again"; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd)
DRV=$1 DATAPATH=$2 DCDP_H=$3; shift 3
[ $# -gt 0 ] || set -- 1:1 1:0 0:1 0:0 1:1:client 1:0:client
M=/tmp/mock; rm -rf "$M"; mkdir -p "$M/include/linux"
cp "$DRV"/wave600*.c "$DRV"/wave600*.h "$HERE/wave600_mock.c" "$HERE/real_ipc.c" "$M/"
cp "$HERE/mock_map.h" "$M/include/"
cp "$DCDP_H" "$M/include/linux/grx500-dcdp.h"
cat > "$M/include/lantiq_dmax.h" <<'H'
#include <linux/interrupt.h>
static inline int ltq_dma_chan_irq_enable(u32 ch) { return 0; }
static inline int ltq_dma_chan_irq_disable(u32 ch) { return 0; }
static inline int ltq_dma_chan_irq_callback_cfg(u32 ch, irq_handler_t h, void *d) { return 0; }
H
echo '#define mmiowb() wmb()' > "$M/include/mips_compat.h"
# The test of the whole system (iwlwav/vm) has stand-ins for the functions of the switch, and comes after two hours of image build:
# they are checked here against the header of the driver, each function and its parameters
N=/tmp/noswitch; rm -rf "$N"; mkdir -p "$N"; cp "$HERE/../../iwlwav/vm/no_switch.c" "$N/"
printf 'obj-m := no_switch.o\nccflags-y := -I%s/include\n' "$M" > "$N/Makefile"
make -s -C /linux M="$N" modules || { echo "iwlwav/vm/no_switch.c does not follow grx500-dcdp.h"; exit 1; }
for f in $(grep -o '\bgrx500_[a-z0-9_]*(' "$DCDP_H" | tr -d '(' | sort -u); do
	grep -q "^EXPORT_SYMBOL_GPL($f);" "$N/no_switch.c" || { echo "iwlwav/vm/no_switch.c has no $f, which grx500-dcdp.h declares"; exit 1; }
done
# The switch and DMA channel functions under test come from the real drivers, not from a copy
extract() { python3 - "$@" <<'PY'
import re, sys
src = open(sys.argv[1]).read()
for name in sys.argv[2:]:
    m = re.search(r"^[a-z][\w \t*]*\b" + name + r"\([^;{]*\)\n\{", src, re.M)
    print(src[m.start():src.index("\n}\n", m.start()) + 3])
PY
}
extract "$DATAPATH" grx500_dcdp_rx_netdev grx500_dcdp_bind_netdev grx500_dcdp_unbind_netdev grx500_cbm_frame_base grx500_cbm_cpu_return \
	grx500_dcdp_reset_dqm_cpu_port grx500_dcdp_frames_out grx500_dcdp_frames_free grx500_dcdp_mark_free grx500_dcdp_frame_at grx500_dcdp_mark_back \
	grx500_dcdp_quiesce_tx_locked grx500_dcdp_quiesce_tx grx500_dcdp_frames_back grx500_dcdp_reset_port > "$M/dcdp_extract.h"
# and so do its registers and its pools of frames
python3 - "$DATAPATH" > "$M/regs_extract.h" <<'PY'
import re, sys
src = open(sys.argv[1]).read()
print("\n".join(re.findall(r"^#define GRX500_\w+[ \t].*[^\\\n]$", src, re.M)))
for start in ("enum grx500_datapath_resource {", "enum grx500_pool_id {", "static const resource_size_t grx500_pool_size[] = {",
              "static const resource_size_t grx500_pool_alignment[] = {"):
    print(src[src.index(start):src.index("};\n", src.index(start)) + 2])
PY
extract "$(dirname "$DATAPATH")/../../../arch/mips/lantiq/grx500/dma.c" dma_chan_on ltq_dma_chan_on dma_chan_off \
	dma_chan_desc_hw_cfg dma_chan_reset ltq_dma_chan_reset dma_chan_irq_enable dma_chan_irq_disable \
	dma_chan_open ltq_dma_chan_open dma_chan_close ltq_dma_chan_close > "$M/dma_extract.h"
extract "$DRV/wave600_ipc.c" wave600_ipc_free_slot > "$M/ipc_extract.h"
# What wave600_ipc.c does with the last words of the firmware: its own lines, in a function
python3 - "$DRV/wave600_ipc.c" > "$M/event_extract.h" <<'PY'
import sys
src = open(sys.argv[1]).read()
start = src.index("{\n", src.index("} else if (msg_id == WAVE600_MC_MAN_MAC_EVENT_IND) {"))
print("static void wave600_mac_event(struct wave600_dev *wdev, const u8 *bounce, u32 bounce_len)\n{\n"
      "\tconst struct wave600_umi_msg_hdr *ind_hdr = (const void *)bounce;\n\n\t" +
      src[start:src.index("} else if (msg_id == WAVE600_MC_MAN_CLASS3_ERROR_IND) {", start)] + "}\n}")
PY
extract "$DRV/wave600_stats.c" wave600_gen6b_chip_temp wave600_hwmon_read wave600_hwmon_visible > "$M/hwmon_extract.h"
# What wave600_pci.c does when the probe fails after the start of the firmware, and when the driver is removed: its own lines, in functions
python3 - "$DRV/wave600_pci.c" > "$M/probe_extract.h" <<'PY'
import re, sys
src = open(sys.argv[1]).read()
quiesce = re.search(r"^static void wave600_pci_quiesce\(.*?^}\n", src, re.M | re.S)
print(quiesce[0] if quiesce else "")
print("static int wave600_probe_failed(struct wave600_dev *wdev, int ret)\n{\n\tgoto err_rf;\n" + re.search(r"^err_rf:\n.*?return ret;\n", src, re.M | re.S)[0] + "}")
print("static void wave600_driver_removed(struct wave600_dev *wdev)\n{\n" + re.search(r"^\t\twave600_recovery_sysfs_remove\(wdev\);\n.*?(?=^\t}\n)", src, re.M | re.S)[0] + "}")
PY
cat > "$M/Makefile" <<'MK'
obj-m := wave600_mock.o
wave600_mock-objs := mock_main.o real_ipc.o wave600_cfg80211.o wave600_sta.o wave600_vif.o wave600_umi.o wave600_gen6b.o wave600_dma.o wave600_recovery.o wave600_stats.o wave600_gen6b_stats.o wave600_client.o
ccflags-y := -I$(src)/include -I$(src) -include $(src)/include/mips_compat.h
# Formats of the port that are right on the 32-bit i29 only
CFLAGS_wave600_stats.o := -Wno-format
CFLAGS_wave600_dma.o := -include $(src)/include/mock_map.h
MK
mv "$M/wave600_mock.c" "$M/mock_main.c"
make -s -C /linux M="$M" modules
R=/tmp/root; rm -rf $R; cp -a /rootfs $R; cp "$M/wave600_mock.ko" "$HERE/scenario.py" "$HERE/restarts.py" "$HERE/client.py" $R/
cat > $R/init <<'I'
#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t debugfs debugfs /sys/kernel/debug; mount -t tmpfs tmp /tmp; mount -t tmpfs run /run
dmesg -n 1; ip link set lo up
for w in $(cat /proc/cmdline); do case $w in mock=*) a=${w#mock=};; esac; done
# Stopped by a kernel oops ("Segmentation fault") or by an exception: the console is quiet, so say what the kernel saw
case $a in *:client) s=/client.py;; *:*:*) s=/restarts.py;; *) s=/scenario.py;; esac
python3 $s $(echo "$a" | tr : ' ') || { echo "scenario stopped, end of dmesg:"; dmesg | tail -n 80; }
poweroff -f
I
chmod +x $R/init; (cd $R && find . | cpio -o -H newc --quiet | gzip -1) > /tmp/initrd.gz
rc=0
for mode in "$@"; do
	# la57=off: with five levels of page tables Linux 6.12 forgets them for a moment when it starts, and a timer interrupt
	# just then is a false alarm of KASAN, which is off from then on
	# About 12 minutes on a machine of the CI (2027-01-01), over 25 on a PC that does five other things
	timeout 2100 qemu-system-x86_64 -cpu max,la57=off -m 1500 -smp 2 -nographic -no-reboot -kernel /linux/arch/x86/boot/bzImage -initrd /tmp/initrd.gz \
		-append "console=ttyS0 panic=-1 quiet log_buf_len=16M ipv6.disable=1 random.trust_cpu=on mock=$mode" 2>&1 | stdbuf -o0 tr -d '\r' | tee /tmp/out.$mode
	grep -q "^SCENARIO PASSED" /tmp/out.$mode || rc=1
done
exit $rc
