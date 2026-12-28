#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# The rescue system, from its sources to two images, with a finished build of the Linux 6.12 port (its toolchain and its kernel):
#
#   rescue.img       for the flash, behind the boot guard: make_image.py puts it at 0x110000
#   rescue-ram.bin   for a trial from RAM on a router that still runs the Tenda system (docs/guides/UART_RAM_BOOT.md): same kernel, same
#                    programs, but the device tree of the factory layout, in which every partition is read-only
#
#   sh rescue/build.sh <port checkout, built> <directory with the BusyBox tarball> <output directory>
# The Dropbear tarball is the one that the main image was built from (dl/ of the port): one version for both systems.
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

# The date of the port's sources, not the hour of this build: two builds of one commit give the same bytes (G5). BusyBox reads
# SOURCE_DATE_EPOCH, the kernel reads the two others, for itself and for the files inside it.
SOURCE_DATE_EPOCH=$("$port/scripts/get_source_date_epoch.sh" "$port")
[ -n "$SOURCE_DATE_EPOCH" ] || fail "the port does not give the date of its sources"
KBUILD_BUILD_TIMESTAMP=$(date -u -d "@$SOURCE_DATE_EPOCH" '+%Y-%m-%d %H:%M:%S UTC') KBUILD_BUILD_VERSION=0
export SOURCE_DATE_EPOCH KBUILD_BUILD_TIMESTAMP KBUILD_BUILD_VERSION
export TZ=UTC LC_ALL=C	# BusyBox writes the date in the time zone of this computer

# 1. BusyBox and Dropbear, static
sha256sum -c - <<S || fail "the sources are not the expected ones"
3311dff32e746499f4df0d5df04d7eb396382d7e108bb9250e7b519b837043a4  $src/busybox-1.37.0.tar.bz2
931b8ed5e8f5493951af656bf0e52164e7cc49a073f8942fabb580472680ad36  $port/dl/dropbear-2026.95.tar.bz2
S
rm -rf "$work/busybox-1.37.0" "$work/dropbear-2026.95"
tar -C "$work" -xjf "$src/busybox-1.37.0.tar.bz2"
tar -C "$work" -xjf "$port/dl/dropbear-2026.95.tar.bz2"
# The corrections of BusyBox 1.37.0 that OpenWrt takes from BusyBox itself (001 to 017: udhcpc, tar, awk). udhcpc runs as soon
# as the rescue system starts, on whatever network the cable goes to.
[ -f "$port/package/utils/busybox/patches/012-networking-udhcp-dname_dec-correctly-handle-inputs-wit.patch" ] ||
	fail "the port does not have the BusyBox corrections of OpenWrt 25.12.7 (port/openwrt-update.sh)"
for p in "$port"/package/utils/busybox/patches/0*.patch; do
	patch -d "$work/busybox-1.37.0" -p1 -F0 -N -s < "$p" || fail "$(basename "$p") does not apply to BusyBox"
done
CROSS=$cross sh "$here/build-userspace.sh" "$work/busybox-1.37.0" "$work/dropbear-2026.95"
gphy=$port/target/linux/lantiq/xrx500/base-files/lib/firmware/lantiq/phy11g_ip_BE.bin
sh "$here/build-root.sh" "$work/busybox-1.37.0/busybox" "$work/busybox-1.37.0/busybox.links" "$work/dropbear-2026.95/dropbearmulti" "$work/root" "$gphy"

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
number() { sed -n "s/^#define $1[[:space:]]*\([0-9]*\)$/\1/p" "$here/../layout.h"; }
for v in rescue.img:grx500_tenda_i29-guard:"i29 rescue system $(number BOOT_VERSION) layout $(number LAYOUT_VERSION)" rescue-ram.bin:grx500_tenda_i29:"i29 rescue, RAM trial"; do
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
sh usr/gen_initramfs.sh -o "$out/rescue-root.cpio" -d "$KBUILD_BUILD_TIMESTAMP" -u "$(id -u)" -g "$(id -g)" "$work/root" "$work/root.list"
cd "$out"
sha256sum rescue.img rescue-ram.bin
ls -l rescue.img rescue-ram.bin rescue-root.cpio
