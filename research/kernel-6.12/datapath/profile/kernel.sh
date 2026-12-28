#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# The kernel to measure: the port's Linux 6.12, for QEMU's malta board, with the options of the i29 on the way of a frame.
#   sh kernel.sh <port checkout, built> <new output folder> [kernel patch...]
# Then: run.sh <port> <output folder>/linux-malta ...
set -eu
here=$(cd "$(dirname "$0")" && pwd)
port=$(cd "$1" && pwd)
[ ! -e "$2/linux-malta" ] || { echo "kernel.sh: $2/linux-malta exists already, choose another folder" >&2; exit 1; }
mkdir -p "$2"; out=$(cd "$2" && pwd); shift 2
export STAGING_DIR="$port/staging_dir"
PATH=$(ls -d "$port"/staging_dir/toolchain-*/bin):$PATH; export PATH
K=$out/linux-malta
cp -a "$(ls -d "$port"/build_dir/target-*/linux-lantiq_xrx500/linux-6.12.* | head -n 1)" "$K"
for p in "$@"; do patch -d "$K" -p1 < "$p"; done
KERNEL_TREE=$K MORE=$here/config-profile sh "$here/../../antibrick/rescue/build-malta.sh" "$port" "$out"
for o in BRIDGE_NETFILTER NETFILTER_EGRESS NET_CLS_ACT DEBUG_SPINLOCK MODVERSIONS; do
	! grep -qx "CONFIG_$o=y" "$K/.config" || { echo "kernel.sh: CONFIG_$o is on, the i29 does not have it" >&2; exit 1; }
done
for o in NET_DSA DEFAULT_FQ_CODEL CC_OPTIMIZE_FOR_SIZE FORTIFY_SOURCE; do
	grep -qx "CONFIG_$o=y" "$K/.config" || { echo "kernel.sh: CONFIG_$o was lost" >&2; exit 1; }
done
make -s -C "$K" -j"$(nproc)" ARCH=mips CROSS_COMPILE=mips-openwrt-linux-musl- modules
