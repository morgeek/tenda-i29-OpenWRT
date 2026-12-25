#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# The debug RAM test image (K5, S4 of docs/history/FIRST_BOOT_ODDS_6.12.md): the RAM test image of a finished build of the port,
# with the same programs inside, its kernel rebuilt with config-debug, and the device tree with a ramoops area.
#
#   i29-ram-debug.bin          started like i29-ram.bin (docs/guides/UART_RAM_BOOT.md), from RAM only
#   i29-ram-debug.System.map   for tools/decode_oops.py and tools/emu_kernel_start.py
#
#   sh debug/build.sh <port checkout, built> <output directory>
set -eu
here=$(cd "$(dirname "$0")" && pwd)
port=$(cd "$1" && pwd)
mkdir -p "$2"
out=$(cd "$2" && pwd)
work=$out/work
fail() { echo "::error::debug/build.sh: $*" >&2; exit 1; }
mkdir -p "$work"

export STAGING_DIR="$port/staging_dir"
tool=$(ls -d "$STAGING_DIR"/toolchain-*/bin)
gcc=$(ls "$tool"/*-linux-musl-gcc | head -n 1)
cross=$(basename "$gcc" gcc)
PATH=$tool:$STAGING_DIR/host/bin:$PATH
export PATH
kb=$(ls -d "$port"/build_dir/target-*/linux-lantiq_xrx500 | head -n 1)
ram=$(ls "$port"/bin/targets/lantiq/xrx500/*tenda_i29-initramfs-kernel.bin | head -n 1)

# 1. The programs of the RAM test image: OpenWrt builds one per device, from target-dir-<hash>. Take the one whose
#    kernel is, byte for byte, the start of the RAM test image.
root=$(python3 - "$ram" "$kb" <<'P'
import glob, lzma, os, struct, sys
img = open(sys.argv[1], "rb").read()
raw = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(img[64:64 + struct.unpack(">I", img[12:16])[0]])
for k in sorted(glob.glob(os.path.join(sys.argv[2], "vmlinux-initramfs.*"))):
    h = k.rsplit(".", 1)[1]
    d = os.path.join(sys.argv[2], "target-dir-" + h)
    if os.path.isdir(d) and raw.startswith(open(k, "rb").read()):
        print(d)
        break
P
)
[ -n "$root" ] || fail "no target-dir of the port matches the RAM test image $ram"
echo "programs of the RAM test image: $root"

# 2. The kernel: that of the port, with config-debug, and the same initramfs settings as OpenWrt's (LZMA, owned by root)
tree=$work/linux
rm -rf "$tree"
cp -a "$(ls -d "$kb"/linux-6.12.* | head -n 1)" "$tree"
cd "$tree"
sed -n -e 's/^CONFIG_\([A-Z0-9_]*\)=y$/-e \1/p' -e 's/^# CONFIG_\([A-Z0-9_]*\) is not set$/-d \1/p' "$here/config-debug" | xargs scripts/config
scripts/config --set-str INITRAMFS_SOURCE "$root" --set-val INITRAMFS_ROOT_UID "$(id -u)" --set-val INITRAMFS_ROOT_GID "$(id -g)" \
	-e BLK_DEV_INITRD -d INITRAMFS_PRESERVE_MTIME -d INITRAMFS_FORCE -e INITRAMFS_COMPRESSION_LZMA -e RD_LZMA \
	-d INITRAMFS_COMPRESSION_NONE -d INITRAMFS_COMPRESSION_GZIP -d INITRAMFS_COMPRESSION_XZ
k() { make -s -j"$(nproc)" ARCH=mips CROSS_COMPILE="$cross" KBUILD_BUILD_USER=i29 KBUILD_BUILD_HOST=i29 "$@"; }
k olddefconfig
lost=$(grep -E '^(CONFIG_[A-Z0-9_]+=y|# CONFIG_[A-Z0-9_]+ is not set)$' "$here/config-debug" | while read -r line; do
	case "$line" in
		\#*) o=${line#\# }; o=${o%% *}; ! grep -q "^$o=" .config || echo "$o" ;;
		*) grep -qx "$line" .config || echo "$line" ;;
	esac
done)
[ -z "$lost" ] || fail "options that did not hold: $(echo "$lost" | tr '\n' ' ')"
grep -q "^CONFIG_INITRAMFS_SOURCE=\"$root\"$" .config || fail "the initramfs source did not hold"
rm -f usr/initramfs_data.cpio*
k vmlinux
"${cross}objcopy" -O binary -R .reginfo -R .notes -R .note -R .comment -R .mdebug -R .note.gnu.build-id -S vmlinux "$work/vmlinux.bin"
cp System.map "$out/i29-ram-debug.System.map"

# 3. Device tree with the ramoops area, joined to the kernel; LZMA uImage loaded and started at 0xa0020000, as the RAM test image
dts=arch/mips/boot/dts/lantiq
cp "$here/../grx500_tenda_i29.dts" "$here/grx500_tenda_i29-debug.dts" "$dts/"
"${cross}cpp" -nostdinc -x assembler-with-cpp -I scripts/dtc/include-prefixes -I "$dts" -undef -D__DTS__ "$dts/grx500_tenda_i29-debug.dts" |
	scripts/dtc/dtc -q -I dts -O dtb -o "$work/debug.dtb" -
cat "$work/vmlinux.bin" "$work/debug.dtb" > "$work/debug.raw"
lzma e "$work/debug.raw" -lc1 -lp2 -pb2 "$work/debug.lzma" > /dev/null 2>&1
python3 - "$work/debug.lzma" "$out/i29-ram-debug.bin" <<'P'
import struct, sys, zlib
data = open(sys.argv[1], "rb").read()
h = struct.pack(">IIIIIIIBBBB32s", 0x27051956, 0, 0, len(data), 0xa0020000, 0xa0020000, zlib.crc32(data), 5, 5, 2, 3,
                b"i29 RAM test, debug")
open(sys.argv[2], "wb").write(h[:4] + struct.pack(">I", zlib.crc32(h)) + h[8:] + data)
P
cd "$out"
rm -rf "$work"
sha256sum i29-ram-debug.bin
ls -l i29-ram-debug.bin i29-ram-debug.System.map
