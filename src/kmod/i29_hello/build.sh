#!/bin/sh
# Build out-of-tree kernel modules for the stock Tenda i29 kernel (Linux 4.9.206, Intel UGW,
# OpenWrt 19.07.1_intel, MIPS32r2 big-endian, o32). Host: Linux with gcc-mips-linux-gnu,
# bc, flex, bison, git, patch. Usage: sh build.sh [workdir]
#
# The stock kernel accepts modules without vermagic (OpenWrt CONFIG_MODULE_STRIPPED) and has no
# MODVERSIONS and no module signing, so what must match is the layout of struct module
# (.gnu.linkonce.this_module): size 0x180, name @0x0c, init @0xd4, exit @0x15c, align 32,
# measured on xt_comment.ko, em_u32.ko, ebt_pkttype.ko, ppa_api.ko and mtlk.ko (2026-12-15).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=${1:-$HERE/.work}
mkdir -p "$WORK"
export ARCH=mips CROSS_COMPILE=mips-linux-gnu-
K=$WORK/linux-4.9.206
O=$WORK/openwrt-18.06.9

if [ ! -f "$K/Makefile" ]; then
	git init -q "$K"
	git -C "$K" fetch -q --depth 1 https://github.com/gregkh/linux refs/tags/v4.9.206
	git -C "$K" checkout -q FETCH_HEAD
fi
if [ ! -d "$O/target" ]; then
	git init -q "$O"
	git -C "$O" fetch -q --depth 1 https://github.com/openwrt/openwrt refs/tags/v18.06.9
	git -C "$O" checkout -q FETCH_HEAD
fi

if [ ! -f "$K/.i29-prepared" ]; then
	# OpenWrt 4.9 module patches: stripped modinfo (no vermagic) and stripped module symbols.
	for p in 202-reduce_module_size 204-module_strip; do
		patch -d "$K" -p1 --forward -s < "$O/target/linux/generic/hack-4.9/$p.patch"
	done
	# interAptiv has 32-byte L1 lines; Malta forces 64 (changes struct module alignment).
	sed -i '/^config MIPS_MALTA$/,/^config /{/select MIPS_L1_CACHE_SHIFT_6/d}' "$K/arch/mips/Kconfig"
	# TRACEPOINTS is a hidden symbol; make it selectable so it can be set for the layout match.
	sed -i '/^config TRACEPOINTS$/{n;s/^\tbool$/\tbool "tracepoints"/}' "$K/init/Kconfig"
	make -s -C "$K" malta_defconfig
	"$K/scripts/config" --file "$K/.config" \
		-e CPU_MIPS32_R2 -e CPU_BIG_ENDIAN -d CPU_LITTLE_ENDIAN -e SMP -e MIPS_MT_SMP \
		-e MODULES -e MODULE_UNLOAD -e MODULE_STRIPPED -d MODVERSIONS -d MODULE_SIG \
		-d MODULE_SRCVERSION_ALL -e KALLSYMS -d KALLSYMS_ALL -d FTRACE -d LIVEPATCH \
		-d MIPS_L1_CACHE_SHIFT_6 -e MIPS_L1_CACHE_SHIFT_5 \
		-e TRACEPOINTS -e JUMP_LABEL \
		-d CC_STACKPROTECTOR_REGULAR -d CC_STACKPROTECTOR_STRONG
	# TRACEPOINTS + JUMP_LABEL add the 16 bytes found between init and exit in the stock layout.
	# Which stock options produce them is unknown; for a module the bytes are zero either way.
	make -s -C "$K" olddefconfig HOSTCFLAGS=-fcommon
	make -s -C "$K" modules_prepare HOSTCFLAGS=-fcommon
	touch "$K/.i29-prepared"
fi

B=$WORK/build
rm -rf "$B" && mkdir -p "$B" && cp "$HERE"/*.c "$HERE/Kbuild" "$B/"
make -s -C "$K" M="$B" EXTRA_CFLAGS="-fno-stack-protector" modules
for ko in "$B"/*.ko; do
	out=$HERE/$(basename "$ko")
	# Same section set as the stock modules (no .reginfo/.MIPS.abiflags/.pdr/notes).
	${CROSS_COMPILE}objcopy -R .reginfo -R .MIPS.abiflags -R .pdr -R .rel.pdr -R .comment \
		-R .gnu.attributes -R .note.gnu.build-id -R .mdebug.abi32 -R .note.GNU-stack "$ko" "$out"
	python3 -I "$HERE/check_layout.py" "$out"
	sha256sum "$out"
done
