#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Counts, function by function, what one frame carried between lan0 and lan1 costs the processor. See README.md.
# Usage: run.sh PORT KERNEL OPTIMISATION OUT "BURSTS FRAMES FLOWS" [plugin options, e.g. l1i=16,l1d=16]
#   PORT    the port, after port/apply.sh and built. SRC= another checkout, to take target/linux/lantiq/files from there
#   KERNEL  <folder>/linux-malta, made by kernel.sh
#   BUILT=  the OUT of another run of the same files: takes its module instead of building one
#   "40 32 4 path=3 soak=SECONDS" counts nothing: long traffic, without the plugin, see soak.h
#   CHECK=1 for report.py --check only: leaves out the names of the functions, which take the console a minute
# Needs qemu-system-mips 10 and QEMU= the directory that holds qemu-plugin.h of the same version
set -eu
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$4"
port=$(cd "$1" && pwd) kernel=$(cd "$2" && pwd) out=$(cd "$4" && pwd) opt=$3 load=$5 extra=${6:-}
files=$(cd "${SRC:-$port}/target/linux/lantiq/files" && pwd)
STAGING_DIR=$port/staging_dir; export STAGING_DIR
PATH=$(ls -d "$port"/staging_dir/toolchain-*/bin):$PATH; export PATH
cross=mips-openwrt-linux-musl-
m=$out/module

build_all() {
rm -rf "$m"; mkdir -p "$m/include"
# shellcheck disable=SC2046 # several options each
gcc -O2 -shared -fPIC -Wall -Wno-unused-parameter -I"${QEMU:-$here}" $(pkg-config --cflags glib-2.0) "$here/i29cache.c" -o "$out/i29cache.so" $(pkg-config --libs glib-2.0)

cp "$here/fwd.c" "$here/soak.h" "$here/shortcut.h" "$m/"
cp "$files/drivers/net/ethernet/grx500-datapath.c" "$m/driver.c"
cp "$files/net/dsa/tag_grx500.c" "$m/"
cp -R "$files/include/linux" "$m/include/"
cp "$files/arch/mips/include/asm/mach-lantiq/grx500/lantiq_dmax.h" "$m/include/"
# This port's headers first: the kernel tree may hold older ones
printf 'obj-m := fwd.o tag_grx500.o\nLINUXINCLUDE := -I$(src)/include $(LINUXINCLUDE)\nccflags-y := -I$(srctree)/net/dsa %s -Wno-unused-variable -Wno-unused-function -Wno-missing-prototypes -Wno-missing-declarations\n' "$opt" > "$m/Makefile"
build() { make -s -C "$kernel" M="$m" ARCH=mips CROSS_COMPILE=$cross "$@" modules; }
: > "$m/stubs.h"
build KBUILD_MODPOST_WARN=1 > "$m/first.log" 2>&1 || { cat "$m/first.log"; exit 1; }
${cross}nm -u "$m/fwd.o" | awk '{print $2}' > "$m/undefined"
awk '{print $2}' "$kernel/Module.symvers" > "$m/exported"
# The functions of the other modules, which this path never calls: refused with an error, and said so
python3 - "$m" <<'PY'
import glob, re, sys
m = sys.argv[1]
names = set(open(m + "/undefined").read().split()) - set(open(m + "/exported").read().split()) - {"__this_module"}
heads = re.sub(r"/\*.*?\*/", "", "\n".join(open(f).read() for f in glob.glob(m + "/include/**/*.h", recursive=True)), flags=re.S)
with open(m + "/stubs.h", "w") as out:
    for n in sorted(names):
        d = re.search(r"^[ \t]*(?:extern )?([\w \t*]+?[ *])" + n + r"\s*\(([^;{]*)\);", heads, re.M)
        if not d:
            print("not declared in the port's headers, left to the kernel:", n); continue
        ret = d.group(1).replace("extern", "").strip()
        body = "" if ret == "void" else "return ERR_PTR(-ENODEV);" if "*" in ret else "return (%s)-ENODEV;" % ret
        args = [a if re.search(r"[\w\]]\s*$", a) and len(a.split()) > 1 and a.split()[-1] not in ("int", "u32", "bool") else a + " a%d" % i
                for i, a in enumerate(d.group(2).split(","))] if d.group(2).strip() != "void" else ["void"]
        out.write("%s %s(%s) { WARN_ONCE(1, \"%s\"); %s }\n" % (ret, n, ",".join(args), n, body))
PY
build > "$m/build.log" 2>&1 || { cat "$m/build.log"; exit 1; }
}
if [ -n "${BUILT:-}" ]; then
	m=$(cd "$BUILT/module" && pwd)
	cp "$BUILT/i29cache.so" "$out/"
else
	build_all
fi

r=$out/root; rm -rf "$r"; mkdir -p "$r/bin" "$r/lib" "$r/proc" "$r/sys" "$r/dev"
rootfs=$(ls -d "$port"/build_dir/target-*/root-lantiq | head -1)
cp "$rootfs/bin/busybox" "$r/bin/"; cp -L "$rootfs"/lib/ld-musl-* "$rootfs"/lib/libgcc_s.so* "$r/lib/"
find "$rootfs" -type l -lname "*busybox" -printf "%f\n" | while read -r i; do ln -sf busybox "$r/bin/$i"; done
[ -L "$r/bin/brctl" ] || { echo "this BusyBox has no brctl"; exit 1; }
# The port loads its modules with kmodloader, which wants libraries and a module folder: this is enough here
cat > "$out/insmod.c" <<'C'
#include <fcntl.h>
#include <stdio.h>
#include <sys/syscall.h>
#include <unistd.h>
int main(int n, char **v) { int e = syscall(SYS_finit_module, open(v[1], O_RDONLY), n > 2 ? v[2] : "", 0); if (e) perror(v[1]); return e; }
C
${cross}gcc -Os -static -o "$r/bin/insmod" "$out/insmod.c"
${cross}strip --strip-debug -o "$r/fwd.ko" "$m/fwd.ko"; ${cross}strip --strip-debug -o "$r/tag_grx500.ko" "$m/tag_grx500.ko"
cat > "$r/init" <<I
#!/bin/busybox sh
export PATH=/bin
mount -t proc proc /proc; mount -t sysfs sys /sys
echo fq_codel > /proc/sys/net/core/default_qdisc
insmod /tag_grx500.ko
case "$load" in *noqueue*) insmod /fwd.ko noqueue=1 ;; *) insmod /fwd.ko ;; esac
brctl addbr br0; brctl addif br0 lan0; brctl addif br0 lan1; brctl addif br0 wlan9
for i in eth0 lan0 lan1; do ifconfig \$i up; done
case "$load" in *slow*) echo pfifo_fast > /proc/sys/net/core/default_qdisc ;; esac	# fq_codel drops what has waited long
for i in wlan9 br0; do ifconfig \$i up; done
case "$load" in *events*) echo 1 > /proc/sys/net/ipv6/conf/all/disable_ipv6 ;; esac	# it speaks too, and is counted
case "$load" in *filter*) echo 1 > /sys/class/net/br0/bridge/vlan_filtering; echo "fwd: the bridge filters VLANs: \$(cat /sys/class/net/br0/bridge/vlan_filtering)" ;; esac
sleep 2
echo "$load" > /sys/module/fwd/parameters/run
[ -n "${CHECK:-}" ] || grep -E " [tT] .*\[(fwd|tag_grx500)\]" /proc/kallsyms | sed 's/^/SYM /'
dmesg | grep -E "fwd:|BUG|WARNING|Oops|Call Trace"
for i in eth0 lan0 lan1 wlan9; do echo "IF \$i \$(cat /sys/class/net/\$i/statistics/rx_packets) \$(cat /sys/class/net/\$i/statistics/tx_packets)"; done
reboot -f
I
chmod +x "$r/init"; (cd "$r" && find . | cpio -o -H newc --quiet | gzip -1) > "$out/initrd.gz"
vm() {
	timeout "$1" qemu-system-mips -M malta -cpu 24KEc -m 128 -nographic -vga none -net none -no-reboot \
		-kernel "$kernel/vmlinux" -initrd "$out/initrd.gz" -append "console=ttyS0 rdinit=/init panic=-1 quiet" $2 < /dev/null 2>&1 |
		tr -d '\r' > "$out/console"
}
case "$load" in *events*)
	vm 200 ""
	grep -E "fwd: events|BUG|WARNING|Oops" "$out/console" || tail -20 "$out/console"
	! grep -qE "BUG|WARNING|Oops" "$out/console" && grep -q "fwd: events: all good" "$out/console"
	exit ;;
*soak=*)
	seconds=${load#*soak=}; seconds=${seconds%% *}
	vm $((seconds + 120)) ""
	grep -E "fwd: soak|BUG|WARNING|Oops" "$out/console" || tail -20 "$out/console"
	! grep -qE "BUG|WARNING|Oops" "$out/console" && grep -q "fwd: soak: all good" "$out/console"
	exit ;;
esac
vm "${TIMEOUT:-300}" "-icount shift=1 -plugin $out/i29cache.so,out=$out/counts${extra:+,$extra}"
grep -E "^IF|fwd:|BUG|WARNING|Oops" "$out/console" || { tail -20 "$out/console"; exit 1; }
echo "coherence: $(cat "$out/counts.coherence")"
${cross}nm -n "$kernel/vmlinux" > "$out/symbols"
