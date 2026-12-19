#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# The rescue system, from its sources to two images, with a finished build of the Linux 6.12 port (its toolchain and its kernel):
#
#   rescue.img       for the flash, behind the boot guard: make_image.py puts it at 0x110000
#   rescue-ram.bin   for a trial from RAM on a router that still runs the Tenda system (docs/UART_RAM_BOOT.md): same kernel, same
#                    programs, but the device tree of the factory layout, in which every partition is read-only
#
#   sh rescue/build.sh <port checkout, built> <directory with the two tarballs> <output directory>
# KERNEL_TREE= uses (and changes) another kernel tree than a copy of the port's.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
port=$(cd "$1" && pwd) src=$(cd "$2" && pwd)
mkdir -p "$3"
out=$(cd "$3" && pwd)
work=$out/work
fail() { echo "::error::rescue/build.sh: $*" >&2; exit 1; }
mkdir -p "$work"

export STAGING_DIR="$port/staging_dir"
tool=$(ls -d "$STAGING_DIR"/toolchain-*/bin)
gcc=$(ls "$tool"/*-linux-musl-gcc | head -n 1)
cross=$(basename "$gcc" gcc)
PATH=$tool:$STAGING_DIR/host/bin:$PATH
export PATH

# 1. BusyBox and Dropbear, static
(cd "$src" && sha256sum -c - <<S) || fail "the sources are not the expected ones"
3311dff32e746499f4df0d5df04d7eb396382d7e108bb9250e7b519b837043a4  busybox-1.37.0.tar.bz2
310a6087952897c182efbe16088fa0c4d07c467e850a22699472137278fabf09  dropbear-2026.93.tar.bz2
S
rm -rf "$work/busybox-1.37.0" "$work/dropbear-2026.93"
tar -C "$work" -xjf "$src/busybox-1.37.0.tar.bz2"
tar -C "$work" -xjf "$src/dropbear-2026.93.tar.bz2"
CROSS=$cross sh "$here/build-userspace.sh" "$work/busybox-1.37.0" "$work/dropbear-2026.93"
gphy=$port/target/linux/lantiq/xrx500/base-files/lib/firmware/lantiq/phy11g_ip_BE.bin
sh "$here/build-root.sh" "$work/busybox-1.37.0/busybox" "$work/busybox-1.37.0/busybox.links" "$work/dropbear-2026.93/dropbearmulti" "$work/root" "$gphy"

# 2. The kernel: that of the port, with the options of config-rescue and everything above inside
if [ -z "${KERNEL_TREE:-}" ]; then
	KERNEL_TREE=$work/linux
	rm -rf "$KERNEL_TREE"
	cp -a "$(ls -d "$port"/build_dir/target-*/linux-lantiq_xrx500/linux-6.12.* | head -n 1)" "$KERNEL_TREE"
fi
cd "$KERNEL_TREE"
sed -n -e 's/^CONFIG_\([A-Z0-9_]*\)=y$/-e \1/p' -e 's/^# CONFIG_\([A-Z0-9_]*\) is not set$/-d \1/p' "$here/config-rescue" | xargs scripts/config
scripts/config --set-str INITRAMFS_SOURCE "$work/root $work/root.list" --set-val INITRAMFS_ROOT_UID "$(id -u)" --set-val INITRAMFS_ROOT_GID "$(id -g)"
k() { make -s -j"$(nproc)" ARCH=mips CROSS_COMPILE="$cross" KBUILD_BUILD_USER=i29 KBUILD_BUILD_HOST=i29 "$@"; }
k olddefconfig
lost=$(grep -E '^(CONFIG_[A-Z0-9_]+=y|# CONFIG_[A-Z0-9_]+ is not set)$' "$here/config-rescue" | while read -r line; do
	case "$line" in
		\#*) o=${line#\# }; o=${o%% *}; ! grep -q "^$o=" .config || echo "$o" ;;
		*) grep -qx "$line" .config || echo "$line" ;;
	esac
done)
[ -z "$lost" ] || fail "options that did not hold: $(echo "$lost" | tr '\n' ' ')"
for o in GRX500_WDT MTD_SPI_NOR SPI_LANTIQ_SSC JFFS2_FS MTD_SPLIT_UIMAGE_FW MTD_SPLIT_SQUASHFS_ROOT LEDS_GPIO FIXED_PHY; do
	grep -qx "CONFIG_$o=y" .config || fail "CONFIG_$o is not built in: the rescue system loads no module"
done
k vmlinux
"${cross}objcopy" -O binary -R .reginfo -R .notes -R .note -R .comment -R .mdebug -R .note.gnu.build-id -S vmlinux "$work/vmlinux.bin"

# 3. One image per device tree
for v in rescue.img:grx500_tenda_i29-guard:"i29 rescue system" rescue-ram.bin:grx500_tenda_i29:"i29 rescue, RAM trial"; do
	name=${v%%:*} rest=${v#*:}
	dts=arch/mips/boot/dts/lantiq
	cp "$here/../../grx500_tenda_i29.dts" "$here/../grx500_tenda_i29-guard.dts" "$dts/"
	"${cross}cpp" -nostdinc -x assembler-with-cpp -I scripts/dtc/include-prefixes -I "$dts" -undef -D__DTS__ "$dts/${rest%%:*}.dts" |
		scripts/dtc/dtc -q -I dts -O dtb -o "$work/$name.dtb" -
	cat "$work/vmlinux.bin" "$work/$name.dtb" > "$work/$name.raw"
	lzma e "$work/$name.raw" -lc1 -lp2 -pb2 "$work/$name.lzma" > /dev/null 2>&1
	python3 - "$work/$name.lzma" "$out/$name" "${rest#*:}" <<'P'
import struct, sys, zlib
data = open(sys.argv[1], "rb").read()
# uImage: Linux, MIPS, kernel, LZMA, loaded and started at 0xa0020000
h = struct.pack(">IIIIIIIBBBB32s", 0x27051956, 0, 0, len(data), 0xa0020000, 0xa0020000, zlib.crc32(data), 5, 5, 2, 3, sys.argv[3].encode())
open(sys.argv[2], "wb").write(h[:4] + struct.pack(">I", zlib.crc32(h)) + h[8:] + data)
P
done
# The same system as a file, for a virtual machine (test_rescue_vm.py)
sh usr/gen_initramfs.sh -o "$out/rescue-root.cpio" -u "$(id -u)" -g "$(id -g)" "$work/root" "$work/root.list"
cd "$out"
sha256sum rescue.img rescue-ram.bin
ls -l rescue.img rescue-ram.bin rescue-root.cpio
