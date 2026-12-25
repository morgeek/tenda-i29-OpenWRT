#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Variant RAM test images (S1 of docs/history/FIRST_BOOT_ODDS_6.12.md): the RAM test image of a finished build of the port, same
# kernel and programs, with one change each in its device tree (variants/*.dts). Stock U-Boot cannot change a device
# tree, so each doubt that reading could not settle gets its own file, ready before the evening at the serial console.
#
#   i29-ram-<name>.bin    started like i29-ram.bin (docs/guides/UART_RAM_BOOT.md), from RAM only
#
#   sh variants/build.sh <port checkout, built> <output directory>
set -eu
here=$(cd "$(dirname "$0")" && pwd)
port=$(cd "$1" && pwd)
mkdir -p "$2"
out=$(cd "$2" && pwd)
work=$out/work
fail() { echo "::error::variants/build.sh: $*" >&2; exit 1; }
mkdir -p "$work"

export STAGING_DIR="$port/staging_dir"
tool=$(ls -d "$STAGING_DIR"/toolchain-*/bin)
gcc=$(ls "$tool"/*-linux-musl-gcc | head -n 1)
cross=$(basename "$gcc" gcc)
PATH=$tool:$STAGING_DIR/host/bin:$PATH
export PATH
tree=$(ls -d "$port"/build_dir/target-*/linux-lantiq_xrx500/linux-6.12.* | head -n 1)
ram=$(ls "$port"/bin/targets/lantiq/xrx500/*tenda_i29-initramfs-kernel.bin | head -n 1)

# The kernel of the RAM test image, without the device tree joined to its end
python3 - "$ram" "$work/kernel.bin" <<'P'
import lzma, struct, sys
img = open(sys.argv[1], "rb").read()
raw = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(img[64:64 + struct.unpack(">I", img[12:16])[0]])
at = raw.rfind(b"\xd0\x0d\xfe\xed")
while at > 0 and at + struct.unpack(">I", raw[at + 4:at + 8])[0] != len(raw):
    at = raw.rfind(b"\xd0\x0d\xfe\xed", 0, at)
if at <= 0:
    sys.exit("no device tree at the end of the RAM test image")
open(sys.argv[2], "wb").write(raw[:at])
print("kernel %d B, device tree %d B" % (at, len(raw) - at))
P

dts=$tree/arch/mips/boot/dts/lantiq
cp "$here/../grx500_tenda_i29.dts" "$here"/*.dts "$dts/"
for f in "$here"/*.dts; do
	name=$(basename "$f" .dts)
	"${cross}cpp" -nostdinc -x assembler-with-cpp -I "$tree/scripts/dtc/include-prefixes" -I "$dts" -undef -D__DTS__ "$dts/$name.dts" |
		"$tree/scripts/dtc/dtc" -q -I dts -O dtb -o "$work/$name.dtb" - || fail "$name.dts does not compile"
	cat "$work/kernel.bin" "$work/$name.dtb" > "$work/$name.raw"
	lzma e "$work/$name.raw" -lc1 -lp2 -pb2 "$work/$name.lzma" > /dev/null 2>&1
	python3 - "$work/$name.lzma" "$out/i29-ram-$name.bin" "i29 RAM test, $name" <<'P'
import struct, sys, zlib
data = open(sys.argv[1], "rb").read()
h = struct.pack(">IIIIIIIBBBB32s", 0x27051956, 0, 0, len(data), 0xa0020000, 0xa0020000, zlib.crc32(data), 5, 5, 2, 3,
                sys.argv[3].encode()[:31])
open(sys.argv[2], "wb").write(h[:4] + struct.pack(">I", zlib.crc32(h)) + h[8:] + data)
P
	rm -f "$dts/$name.dts"
done
cd "$out"
rm -rf "$work"
sha256sum i29-ram-*.bin
