#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# What run.sh needs to start the 6.12 image on a simulated i29 Wi-Fi chip (docs/history/WIFI_DRIVERS_VM_2026-12-18.md):
#   sh build.sh <port checkout, built> <output folder>
# Output:
#   qemu-system-mips   QEMU 8.2.2 with the simulated chip (wave600b.c) and its message table (gen_msgs.py, from the two
#                      public driver headers below, pinned)
#   malta-wifi.elf     the port's Linux 6.12 for QEMU's malta board, Wi-Fi as modules, without the debug checks
#                      (rescue/config-malta-test, config-malta-systems, config-malta-wave, config-malta-release)
#   A/                 plan A: cfg80211.ko of that kernel, wave600_wifi.ko (the port's sources, patched by the image
#                      build with wave600-gen6b/000*.patch), no_switch.ko (stubs of the GRX500 switch)
#   B/                 plan B: MaxLinear's driver against that kernel (../build.sh), with the i29's register accessors
#                      (not built with PLANS=A)
#   kernel.release     to put the modules where the kernel looks for them
# WAVE600_SRC= other wave600 sources than the port's built ones. QEMU= an already built qemu-system-mips with wave600b.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
k612=$(cd "$here/../.." && pwd)
port=$(cd "$1" && pwd)
mkdir -p "$2"; out=$(cd "$2" && pwd)
QEMU_VERSION=8.2.2
QEMU_SHA256=847346c1b82c1a54b2c38f6edbd85549edeb17430b7d4d3da12620e2962bc4f3
UMI=drivers/net/wireless/intel/iwlwav/wireless/shared_mbss_mac/mhi_umi.h
UMI_2025=https://raw.githubusercontent.com/maxlinear/iwlwav-dev/fca84700765154b42d440ae4aa0c2d860ba431ef/$UMI
UMI_2025_SHA256=4d232593faffb30def4c9dbe490b49de6c4f070b67f682087d8e27c197a92951
UMI_I29=https://gitlab.com/prpl-foundation/intel/iwlwav-dev/-/raw/59664018b791a057e327d91935ad7db472d5b2ef/$UMI	# ugw_8.4.2
UMI_I29_SHA256=a34b8f67ce9ac845932a0b449ed1cb6daa9bd0447faa9909e69ffa39f7617e1f
get() { curl -fsSL --retry 5 --retry-all-errors -o "$1" "$2"; echo "$3  $1" | sha256sum -c --quiet -; }

L=$(ls -d "$port"/build_dir/target-*/linux-lantiq_xrx500/linux-6.12.* | head -n 1)
T=$(ls -d "$port"/staging_dir/toolchain-*/bin | head -n 1)
export STAGING_DIR="$port/staging_dir" PATH="$T:$PATH"
cross=$(basename "$(ls "$T"/*-linux-musl-gcc | head -n 1)" gcc)

# --- 1. QEMU with the simulated chip --------------------------------------------------------------------------------
if [ -n "${QEMU:-}" ]; then
	cp "$QEMU" "$out/qemu-system-mips"
else
	q=$out/qemu-src
	rm -rf "${q:?}" && mkdir -p "$q"
	get "$q/qemu.tar.xz" "https://download.qemu.org/qemu-$QEMU_VERSION.tar.xz" "$QEMU_SHA256"
	tar -xJf "$q/qemu.tar.xz" -C "$q"
	src=$q/qemu-$QEMU_VERSION
	get "$q/umi-2025.h" "$UMI_2025" "$UMI_2025_SHA256"
	get "$q/umi-i29.h" "$UMI_I29" "$UMI_I29_SHA256"
	python3 "$here/gen_msgs.py" "$q/umi-2025.h" "$q/umi-i29.h" > "$src/hw/net/wave600b_msgs.h"
	cp "$here/wave600b.c" "$src/hw/net/"
	echo "system_ss.add(when: 'CONFIG_PCI', if_true: files('wave600b.c'))" >> "$src/hw/net/meson.build"
	mkdir -p "$q/build"
	(cd "$q/build" && "$src/configure" --target-list=mips-softmmu --disable-docs --disable-install-blobs --disable-werror \
		--disable-tools --without-default-features --enable-tcg --enable-fdt --enable-pixman > "$q/configure.log" 2>&1) ||
		{ tail -30 "$q/configure.log"; exit 1; }
	ninja -C "$q/build" qemu-system-mips > "$q/ninja.log" 2>&1 || { grep -E "error|Error" "$q/ninja.log" | head -30; exit 1; }
	cp "$q/build/qemu-system-mips" "$out/"
	rm -rf "${q:?}"
fi
"$out/qemu-system-mips" -device help 2>/dev/null | grep -q '"wave600b"' || { echo "qemu-system-mips has no wave600b device" >&2; exit 1; }

# --- 2. The kernel of the virtual machine, and its modules ----------------------------------------------------------
for f in "$k612/antibrick/rescue/config-malta-systems" "$here/config-malta-wave" "$here/config-malta-release"; do
	cat "$f"; echo
done > "$out/fragment"
MORE="$out/fragment" BOARD=tenda,i29 NAME=malta-wifi.elf sh "$k612/antibrick/rescue/build-malta.sh" "$port" "$out"
M=$out/linux-malta
for o in CFG80211=m MODULES=y CRYPTO_CMAC=y; do
	grep -qx "CONFIG_$o" "$M/.config" || { echo "the kernel of the virtual machine needs CONFIG_$o" >&2; exit 1; }
done
! grep -qx "CONFIG_PROVE_LOCKING=y" "$M/.config" || { echo "config-malta-release was not applied" >&2; exit 1; }
make -s -C "$M" -j"$(nproc)" ARCH=mips CROSS_COMPILE="$cross" modules
cp "$M/include/config/kernel.release" "$out/kernel.release"

# --- 3. Plan A: wave600_wifi ----------------------------------------------------------------------------------------
W=${WAVE600_SRC:-$L/drivers/net/wireless/intel/wave600}
grep -q WAVE600_GEN6B_MBOX_ADD "$W/wave600_regs.h" || { echo "$W: the wave600 sources lack the i29 patches (0004)" >&2; exit 1; }
MK=$W/Makefile
[ -f "$MK" ] || MK=$L/drivers/net/wireless/intel/wave600/Makefile	# WAVE600_SRC= may be the port's files/ folder
D=$out/A-src
rm -rf "${D:?}" && mkdir -p "$D/include/linux" "$out/A"
for f in "$W"/*.c "$W"/*.h; do
	case $f in *.mod.c) ;; *) cp "$f" "$D/" ;; esac
done
cp "$L/include/linux/grx500-dcdp.h" "$D/include/linux/"
cp "$here/no_switch.c" "$D/"
# the DMA engine of the GRX500 is not on malta: no interrupt to route (the simulated chip has no DirectConnect)
cat > "$D/include/lantiq_dmax.h" <<'EOF'
#include <linux/interrupt.h>
static inline int ltq_dma_chan_irq_enable(u32 ch) { return 0; }
static inline int ltq_dma_chan_irq_disable(u32 ch) { return 0; }
static inline int ltq_dma_chan_irq_callback_cfg(u32 ch, irq_handler_t h, void *d) { return 0; }
EOF
{
	echo 'obj-m := wave600_wifi.o no_switch.o'
	grep '^wave600_wifi-objs' "$MK"
	echo 'ccflags-y := -I$(src)/include -I$(src)'
} > "$D/Makefile"
make -s -C "$M" -j"$(nproc)" ARCH=mips CROSS_COMPILE="$cross" M="$D" modules
for f in "$D/wave600_wifi.ko" "$D/no_switch.ko" "$M/net/wireless/cfg80211.ko"; do
	"${cross}strip" -g -o "$out/A/$(basename "$f")" "$f"
done
rm -rf "${D:?}"

# --- 4. Plan B: MaxLinear's driver, with the i29's register accessors (CONFIG_SOC_GRX500 is not set on malta) -------
# PLANS=A skips it (the CI since 2026-12-21: plan B is on hold, maintainer's decision)
case " ${PLANS:-A B} " in
*" B "*) KERNEL=$M KCFLAGS=-DCONFIG_SOC_GRX500 sh "$here/../build.sh" "$port" "$out/B" ;;
esac

rm -rf "${M:?}"
ls -l "$out" "$out/A"
[ ! -d "$out/B" ] || ls -l "$out/B"
