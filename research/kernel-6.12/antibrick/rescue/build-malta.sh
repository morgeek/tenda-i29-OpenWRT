#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# The same Linux 6.12 for QEMU's big-endian malta board: kernel of test_rescue_vm.py and test_install_vm.py.
#   sh rescue/build-malta.sh <port checkout, built> <output directory>
# MORE= another fragment after config-malta-test (config-malta-systems). BOARD=tenda,i29-guard gives the machine that name.
# KERNEL_TREE= uses (and changes) another kernel tree than a copy of the port's.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
port=$(cd "$1" && pwd)
mkdir -p "$2"
out=$(cd "$2" && pwd)
export STAGING_DIR="$port/staging_dir"
tool=$(ls -d "$STAGING_DIR"/toolchain-*/bin)
PATH=$tool:$PATH
export PATH
cross=$(basename "$(ls "$tool"/*-linux-musl-gcc | head -n 1)" gcc)
k() { make -s -j"$(nproc)" ARCH=mips CROSS_COMPILE="$cross" "$@"; }
if [ -z "${KERNEL_TREE:-}" ]; then
	KERNEL_TREE=$out/linux-malta
	rm -rf "$KERNEL_TREE"
	cp -a "$(ls -d "$port"/build_dir/target-*/linux-lantiq_xrx500/linux-6.12.* | head -n 1)" "$KERNEL_TREE"
fi
cd "$KERNEL_TREE"
[ -n "${NO_CLEAN:-}" ] || k mrproper
k maltaup_defconfig
sed -n -e 's/^CONFIG_\([A-Z0-9_]*\)=y$/-e \1/p' -e 's/^# CONFIG_\([A-Z0-9_]*\) is not set$/-d \1/p' \
	-e 's/^CONFIG_\([A-Z0-9_]*\)=m$/-m \1/p' -e 's/^CONFIG_\([A-Z0-9_]*\)=n$/-d \1/p' \
	-e 's/^CONFIG_\([A-Z0-9_]*\)=\([0-9][0-9]*\)$/--set-val \1 \2/p' "$here/config-malta-test" ${MORE:+"$MORE"} | xargs scripts/config
sed -i "s/compatible = .*\"mti,malta\";/compatible = ${BOARD:+\"$BOARD\", }\"mti,malta\";/" arch/mips/boot/dts/mti/malta.dts
sed -i 's/strncmp(compat, "mti,malta", len)/0/' arch/mips/mti-malta/malta-dtshim.c		# it only knows its own name
k olddefconfig
for o in CPU_BIG_ENDIAN MTD_CFI_INTELEXT MTD_CMDLINE_PARTS JFFS2_FS PCNET32 DEVTMPFS; do
	grep -qx "CONFIG_$o=y" .config || { echo "::error::build-malta.sh: CONFIG_$o was lost" >&2; exit 1; }
done
k vmlinux
"${cross}strip" -o "$out/${NAME:-malta.elf}" vmlinux
ls -l "$out/${NAME:-malta.elf}"
