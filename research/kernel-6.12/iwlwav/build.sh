#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Builds MaxLinear's Wi-Fi driver (plan B, docs/history/WIFI_PLAN_B.md) against a built Linux 6.12 tree of the port.
#   sh build.sh <port checkout, built> <output folder>
# Output: compat.ko cfg80211.ko mac80211.ko mtlkroot.ko mtlk.ko, stripped, and SHA256SUMS. No firmware: MaxLinear's
# is under its licence and is added on the computer that builds the RAM image (tools/i29_wifi_fw.py --maxlinear).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
port=$(cd "$1" && pwd)
mkdir -p "$2"; out=$(cd "$2" && pwd)
SHA=fca84700765154b42d440ae4aa0c2d860ba431ef
K=${KERNEL:-$(ls -d "$port"/build_dir/target-*/linux-lantiq_xrx500/linux-6.12.* | head -1)}
T=$(ls -d "$port"/staging_dir/toolchain-*/bin | head -1)
[ -f "$K/Module.symvers" ] || { echo "no built kernel in $K" >&2; exit 1; }
grep -q "^CONFIG_CRYPTO_CMAC=[ym]" "$K/.config" || { echo "the kernel needs CONFIG_CRYPTO_CMAC (kmod-crypto-cmac): mac80211 of this driver uses it" >&2; exit 1; }
src=$(mktemp -d)
git -C "$src" init -q
git -C "$src" fetch -q --depth 1 https://github.com/maxlinear/iwlwav-dev "$SHA"
git -C "$src" checkout -q FETCH_HEAD
git -C "$src" apply "$here/0001-linux-6.12-grx500.patch"
export STAGING_DIR="$port/staging_dir" PATH="$T:$PATH"
cross=$(ls "$T" | sed -n 's/gcc$//p' | grep -- '-linux-musl-$' | head -1)
m="KLIB_BUILD=$K KLIB=$src/klib ARCH=mips CROSS_COMPILE=$cross"
make -C "$src" $m defconfig-i29 >/dev/null
make -C "$src" $m -j"$(nproc)" modules > "$out/build.log" 2>&1 || { tail -40 "$out/build.log"; exit 1; }
for f in compat/compat.ko net/wireless/cfg80211.ko net/mac80211/mac80211.ko \
	drivers/net/wireless/intel/iwlwav/tools/mtlkroot/mtlkroot.ko drivers/net/wireless/intel/iwlwav/mtlk.ko; do
	"${cross}strip" -g -o "$out/$(basename $f)" "$src/$f"
done
grep -q 'vermagic=6.12' "$src/drivers/net/wireless/intel/iwlwav/mtlk.mod.c" 2>/dev/null || true
(cd "$out" && sha256sum *.ko > SHA256SUMS && ls -l *.ko)
