#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# K6 of docs/history/FIRST_BOOT_ODDS_6.12.md: a second kernel, ready to try FROM RAM if ours never starts. The FRITZ!Box 6.18 port
# (grische/linux, branch intel-mips-xrx500-v6.18, at $FRITZ_SHA), which its author runs on a GRX350, with the i29's device
# tree in its names (tenda_i29.dts) and the programs of our rescue system inside (console shell, SSH on LAN1). No flash
# driver, no Wi-Fi: docs/history/K6_SECOND_KERNEL.md.
#
#   i29-k6-ram.bin          started like the rescue system from RAM (docs/guides/UART_RAM_BOOT.md), never written to the flash
#   i29-k6-ram.System.map   for tools/decode_oops.py and tools/emu_kernel_start.py
#
#   sh k6/build.sh <grische/linux checkout at $FRITZ_SHA> <port checkout, built: its toolchain> <rescue-root.cpio> <output>
set -eu
FRITZ_SHA=821da2d9f4d7aa14bf018be82fb60979ed42a6d9
LOAD=0x80500000		# the port's load-y for INTEL_MIPS with EVA (arch/mips/intel-mips/Platform); BOOT_RAW: entry = load
here=$(cd "$(dirname "$0")" && pwd)
tree=$(cd "$1" && pwd)
port=$(cd "$2" && pwd)
cpio=$(cd "$(dirname "$3")" && pwd)/$(basename "$3")
mkdir -p "$4"
out=$(cd "$4" && pwd)
work=$out/work
fail() { echo "::error::k6/build.sh: $*" >&2; exit 1; }
[ -f "$cpio" ] || fail "no rescue root $cpio"
if [ -d "$tree/.git" ]; then
	got=$(git -C "$tree" rev-parse HEAD)
	[ "$got" = "$FRITZ_SHA" ] || fail "the FRITZ!Box port is at $got, not $FRITZ_SHA"
fi
grep -Eq '^[[:space:]]*load-\$\(CONFIG_INTEL_MIPS\)[[:space:]]*= 0xffffffff80500000$' "$tree/arch/mips/intel-mips/Platform" ||
	fail "the port's load address is no longer $LOAD"

for p in "$here"/0*.patch; do	# applied once: a second run finds them in place
	if ! patch -d "$tree" -p1 -F0 -R --dry-run -s -f < "$p" > /dev/null 2>&1; then
		patch -d "$tree" -p1 -F0 -s -f < "$p" || fail "$(basename "$p") does not apply"
	fi
done

export STAGING_DIR="$port/staging_dir"
tool=$(ls -d "$STAGING_DIR"/toolchain-*/bin)
gcc=$(ls "$tool"/*-linux-musl-gcc | head -n 1)
cross=$(basename "$gcc" gcc)
PATH=$tool:$STAGING_DIR/host/bin:$PATH
export PATH
rm -rf "$work"
mkdir -p "$work/build"
b=$work/build
k() { make -C "$tree" O="$b" -s -j"$(nproc)" ARCH=mips CROSS_COMPILE="$cross" KBUILD_BUILD_USER=i29 KBUILD_BUILD_HOST=i29 "$@"; }

# 1. Kernel: the port's defconfig, config-k6, the rescue root as initramfs (uncompressed: the whole image is LZMA)
k grx500_defconfig
cfg() { "$tree/scripts/config" --file "$b/.config" "$@"; }
sed -n -e 's/^CONFIG_\([A-Z0-9_]*\)=y$/-e \1/p' -e 's/^# CONFIG_\([A-Z0-9_]*\) is not set$/-d \1/p' "$here/config-k6" |
	xargs "$tree/scripts/config" --file "$b/.config"
cfg -e BLK_DEV_INITRD --set-str INITRAMFS_SOURCE "$cpio" -e INITRAMFS_COMPRESSION_NONE -d INITRAMFS_COMPRESSION_XZ
k olddefconfig
lost=$(grep -E '^(CONFIG_[A-Z0-9_]+=y|# CONFIG_[A-Z0-9_]+ is not set)$' "$here/config-k6" | while read -r line; do
	case "$line" in
		\#*) o=${line#\# }; o=${o%% *}; ! grep -q "^$o=" "$b/.config" || echo "$o" ;;
		*) grep -qx "$line" "$b/.config" || echo "$line" ;;
	esac
done)
[ -z "$lost" ] || fail "options that did not hold: $(echo "$lost" | tr '\n' ' ')"
grep -q "^CONFIG_INITRAMFS_SOURCE=\"$cpio\"$" "$b/.config" || fail "the initramfs source did not hold"
grep -q '^CONFIG_EVA=y$' "$b/.config" || fail "not an EVA kernel"
k vmlinux
"${cross}objcopy" -O binary -R .reginfo -R .notes -R .note -R .comment -R .mdebug -R .note.gnu.build-id -S "$b/vmlinux" "$work/vmlinux.bin"
cp "$b/System.map" "$out/i29-k6-ram.System.map"
start=$(awk '$3 == "_text" {print $1}' "$b/System.map")
[ "$((0x$start))" = "$((LOAD))" ] || fail "_text at 0x$start, not $LOAD"
cp "$b/.config" "$out/i29-k6.config"

# 2. Device tree joined to the kernel (MIPS_RAW_APPENDED_DTB), LZMA uImage loaded and started at 0x80500000
dts=$tree/arch/mips/boot/dts/intel-mips
"${cross}cpp" -nostdinc -x assembler-with-cpp -I "$tree/scripts/dtc/include-prefixes" -I "$dts" -undef -D__DTS__ "$here/tenda_i29.dts" |
	"$b/scripts/dtc/dtc" -q -I dts -O dtb -o "$work/k6.dtb" -
cat "$work/vmlinux.bin" "$work/k6.dtb" > "$work/k6.raw"
lzma e "$work/k6.raw" -lc1 -lp2 -pb2 "$work/k6.lzma" > /dev/null 2>&1
python3 - "$work/k6.lzma" "$out/i29-k6-ram.bin" "$LOAD" <<'P'
import struct, sys, zlib
data = open(sys.argv[1], "rb").read()
a = int(sys.argv[3], 16)
h = struct.pack(">IIIIIIIBBBB32s", 0x27051956, 0, 0, len(data), a, a, zlib.crc32(data), 5, 5, 2, 3, b"i29 K6 FRITZ!Box 6.18 port, RAM")
open(sys.argv[2], "wb").write(h[:4] + struct.pack(">I", zlib.crc32(h)) + h[8:] + data)
P
cd "$out"
echo "kernel $(stat -c %s "$work/vmlinux.bin") B unpacked (initramfs inside), device tree $(stat -c %s "$work/k6.dtb") B"
rm -rf "$work"
sha256sum i29-k6-ram.bin
ls -l i29-k6-ram.bin i29-k6-ram.System.map
