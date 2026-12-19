#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Builds i29-install, a static MIPS32 program without libc. Needs gcc-mips-linux-gnu.
#   sh build.sh [output directory] [extra compiler flags, for the tests]
set -e
here=$(cd "$(dirname "$0")" && pwd)
out=${1:-$here/../out}
[ $# -gt 0 ] && shift
CROSS=${CROSS:-mips-linux-gnu-}
mkdir -p "$out"
"${CROSS}gcc" -EB -march=mips32r2 -mabi=32 -mno-mips16 -msoft-float -mno-abicalls -fno-pic -G0 -O2 -ffreestanding -fno-builtin \
	-fno-stack-protector -fno-tree-loop-distribute-patterns -Wall -Wextra -Werror -nostdlib -static -Wl,--build-id=none,-z,noexecstack "$@" \
	-o "$out/i29-install" "$here/i29-install.c" "$here/core.c"
"${CROSS}strip" "$out/i29-install"
ls -l "$out/i29-install"
