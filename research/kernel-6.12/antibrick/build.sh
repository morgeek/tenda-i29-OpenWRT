#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Builds guard.img, the image for flash 0x100000. Needs gcc-mips-linux-gnu and python3.
#   sh build.sh [output directory]
set -e
here=$(cd "$(dirname "$0")" && pwd)
out=${1:-$here/out}
CROSS=${CROSS:-mips-linux-gnu-}
mkdir -p "$out"
"${CROSS}gcc" -EB -march=mips32r2 -mabi=32 -mno-mips16 -msoft-float -mno-abicalls -fno-pic -G0 -Os -ffreestanding \
	-fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables -Wall -Wextra -Werror -nostdlib -static \
	-Wl,-T,"$here/guard.ld",--build-id=none -o "$out/guard.elf" "$here/start.S" "$here/guard.c"
"${CROSS}objcopy" -O binary "$out/guard.elf" "$out/guard.bin"
number() { sed -n "s/^#define $1[[:space:]]*\([0-9]*\)$/\1/p" "$here/layout.h"; }
python3 - "$out/guard.bin" "$out/guard.img" "i29 boot guard $(number BOOT_VERSION) layout $(number LAYOUT_VERSION)" <<'PY'
import struct, sys, zlib
data = open(sys.argv[1], "rb").read()
# uImage: OS 17 = U-Boot, arch 5 = MIPS, type 1 = standalone application, no compression
h = struct.pack(">IIIIIIIBBBB32s", 0x27051956, 0, 0, len(data), 0x83800000, 0x83800000, zlib.crc32(data), 17, 5, 1, 0, sys.argv[3].encode())
h = h[:4] + struct.pack(">I", zlib.crc32(h)) + h[8:]
assert len(h + data) <= 0x10000
open(sys.argv[2], "wb").write(h + data)
print(f"guard.img: {len(h + data)} bytes of 65536")
PY
