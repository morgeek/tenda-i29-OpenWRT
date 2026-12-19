#!/bin/sh
# i29-mqttd (MQTT 5 link to Home Assistant, docs/MQTT_HOME_ASSISTANT_SPEC.md) for the STOCK Tenda system
# (Linux 4.9, musl 1.1.24), chosen by the maintainer on 2026-12-18 so that Home Assistant gets the router before the
# 6.12 image boots.
#
# One fully static binary: libmosquitto (no TLS, no threads), json-c, libubox, libblobmsg_json, libubus and libuci are
# linked in, so it depends on no library of the router (neither the frozen /rom copies nor the side-by-side family of
# the Pro web stack, whose hardware test is pending). It only needs a running ubusd, i29prod and the rpcd plugin.
#
# Built with the OpenWrt 19.07.1 malta-be SDK (gcc 7.5, musl 1.1.24 = the i29 libc), zero MIPS16.
# Sources pinned to git commits (same libubox/ubus/uci/json-c as tools/build_ubus_stack.sh).
#
# Usage: SDK=/path/to/openwrt-sdk-19.07.1-malta-be WORK=/tmp/mq sh tools/build_mqttd_stock.sh
#        HOST=1 WORK=/tmp/mqh sh tools/build_mqttd_stock.sh   # same steps with the host gcc (script check only)
#   Output: $WORK/out/i29-mqttd
set -eu

WORK=${WORK:-/tmp/mq}
REPO=$(cd "$(dirname "$0")/.." && pwd)
JOBS=$(nproc 2>/dev/null || echo 2)

# name  git-url  commit
SOURCES="
libubox    https://github.com/openwrt/libubox.git                ff13b89e82e64cdd7853419504e51ec0c7e487e0
ubus       https://github.com/openwrt/ubus.git                   24864e7840b3a02a9ef76284a373f6b2f00b8a9b
uci        https://github.com/openwrt/uci.git                    66127cd76c5d0bd46d5a90302cc6110f53a4e2f8
json-c     https://github.com/json-c/json-c.git                  41a55cfcedb54d9c1874f2f0eb07b504091d7e37
mosquitto  https://github.com/eclipse-mosquitto/mosquitto.git    4a757270c88123d2ea24614e6aea49ed993cca84
"
# json-c 41a55cfc = tag json-c-0.18-20240915; mosquitto 4a757270 = tag v2.0.23

if [ "${HOST:-0}" = 1 ]; then
	CC=${CC:-gcc}
	STRIP=${STRIP:-strip}
	ARCH_CFLAGS="-Os -pipe -ffunction-sections -fdata-sections"
	ARCH_LDFLAGS="-Wl,--gc-sections"
	SYSTEM=Linux
else
	: "${SDK:?SDK must point at the OpenWrt 19.07.1 malta-be SDK (or set HOST=1)}"
	TC=$(find "$SDK/staging_dir" -maxdepth 1 -type d -name 'toolchain-mips_*' | head -n 1)
	[ -n "$TC" ] || { echo "ERR: no toolchain in $SDK/staging_dir" >&2; exit 1; }
	export STAGING_DIR="$SDK/staging_dir" PATH="$TC/bin:$PATH"
	CC=$TC/bin/mips-openwrt-linux-musl-gcc
	STRIP=$TC/bin/mips-openwrt-linux-musl-strip
	ARCH_CFLAGS="-Os -pipe -EB -march=mips32 -mno-mips16 -msoft-float -ffunction-sections -fdata-sections"
	ARCH_LDFLAGS="-EB -Wl,--gc-sections"
	SYSTEM=Linux
fi
SRC=$WORK/src
STAGE=$WORK/stage
OUT=$WORK/out
mkdir -p "$SRC" "$STAGE/usr/include" "$STAGE/usr/lib" "$OUT"
# Only the staged libraries are seen by pkg-config (libubox finds json-c through it), never the host's.
export PKG_CONFIG_LIBDIR="$STAGE/usr/lib/pkgconfig" PKG_CONFIG_SYSROOT_DIR="$STAGE"

log() { printf '\n=== %s\n' "$*"; }

log "fetch sources"
echo "$SOURCES" | while read -r n url commit; do
	[ -n "$n" ] || continue
	d=$SRC/$n
	if [ ! -d "$d/.git" ]; then
		mkdir -p "$d"
		git -C "$d" init -q
		git -C "$d" fetch -q --depth 1 "$url" "$commit"
		git -C "$d" checkout -q FETCH_HEAD
	fi
	[ "$(git -C "$d" rev-parse HEAD)" = "$commit" ] || { echo "ERR: $n is not at $commit" >&2; exit 1; }
	echo "  $n $commit"
done

cat > "$WORK/toolchain.cmake" <<EOF
set(CMAKE_SYSTEM_NAME $SYSTEM)
set(CMAKE_C_COMPILER $CC)
set(CMAKE_C_FLAGS_INIT "$ARCH_CFLAGS -I$STAGE/usr/include")
set(CMAKE_EXE_LINKER_FLAGS_INIT "$ARCH_LDFLAGS -L$STAGE/usr/lib")
set(CMAKE_FIND_ROOT_PATH $STAGE)
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)
set(CMAKE_SKIP_RPATH TRUE)
EOF

cmk() { # name [cmake options...]
	n=$1; shift
	log "build $n (static)"
	cmake -S "$SRC/$n" -B "$WORK/build/$n" -DCMAKE_TOOLCHAIN_FILE="$WORK/toolchain.cmake" \
		-DCMAKE_INSTALL_PREFIX=/usr -DCMAKE_BUILD_TYPE=None -Wno-dev "$@" >/dev/null
	make -C "$WORK/build/$n" -j"$JOBS" >/dev/null
	make -C "$WORK/build/$n" install DESTDIR="$STAGE" >/dev/null
}

cmk json-c -DBUILD_SHARED_LIBS=OFF -DBUILD_STATIC_LIBS=ON -DDISABLE_EXTRA_LIBS=ON -DBUILD_TESTING=OFF \
	-DDISABLE_WERROR=ON -DENABLE_THREADING=OFF -DBUILD_APPS=OFF
cmk libubox -DBUILD_LUA=OFF -DBUILD_EXAMPLES=OFF
cmk ubus -DBUILD_STATIC=ON -DBUILD_LUA=OFF -DBUILD_EXAMPLES=OFF
cmk uci -DBUILD_LUA=OFF -DBUILD_STATIC=ON
cmk mosquitto -DWITH_TLS=OFF -DWITH_TLS_PSK=OFF -DWITH_EC=OFF -DWITH_THREADING=OFF -DWITH_SOCKS=OFF \
	-DWITH_SRV=OFF -DWITH_CJSON=OFF -DWITH_STATIC_LIBRARIES=ON -DWITH_BROKER=OFF -DWITH_APPS=OFF \
	-DWITH_CLIENTS=OFF -DWITH_PLUGINS=OFF -DDOCUMENTATION=OFF -DWITH_LIB_CPP=OFF

# The static archives (names differ between projects); never pick a shared object by mistake.
lib() {
	for f in "$@"; do
		p=$(find "$STAGE/usr/lib" "$WORK/build" -name "$f" -type f 2>/dev/null | head -n 1)
		[ -n "$p" ] && { echo "$p"; return 0; }
	done
	echo "ERR: none of $* was built" >&2
	return 1
}
A_MOSQ=$(lib libmosquitto_static.a libmosquitto.a)
A_UBUS=$(lib libubus.a)
A_UCI=$(lib libuci.a libuci-static.a)
A_BJ=$(lib libblobmsg_json.a libblobmsg_json-static.a)
A_UBOX=$(lib libubox.a libubox-static.a)
A_JSONC=$(lib libjson-c.a)

log "build i29-mqttd (static)"
# Same warnings as src/i29-mqttd/Makefile. LIBMOSQ_STATIC: the static headers skip the dllimport/visibility dance.
$CC $ARCH_CFLAGS -std=gnu99 -Wall -Wextra -Werror -Wno-unused-result -Wno-format-truncation \
	-fstack-protector-strong -DLIBMOSQ_STATIC -I"$STAGE/usr/include" \
	-o "$OUT/i29-mqttd" "$REPO/src/i29-mqttd/main.c" "$REPO/src/i29-mqttd/core.c" \
	$ARCH_LDFLAGS -static "$A_MOSQ" "$A_UBUS" "$A_UCI" "$A_BJ" "$A_UBOX" "$A_JSONC"
cp "$OUT/i29-mqttd" "$OUT/i29-mqttd.unstripped"
if [ "${HOST:-0}" != 1 ]; then
	# The i29 has no MIPS16e: libc.a and libgcc.a come from the SDK, so check every function of the static binary,
	# not only our own objects (symbols marked [MIPS16] / ASE flag MIPS16 in .MIPS.abiflags).
	RE=${TC:+$TC/bin/mips-openwrt-linux-musl-readelf}
	[ -x "$RE" ] || RE=readelf
	if "$RE" -s "$OUT/i29-mqttd.unstripped" | grep -q 'MIPS16\|MICROMIPS'; then
		echo "ERR: MIPS16/microMIPS code in the static binary:" >&2
		"$RE" -s "$OUT/i29-mqttd.unstripped" | grep 'MIPS16\|MICROMIPS' | head >&2
		exit 1
	fi
	if "$RE" -A "$OUT/i29-mqttd.unstripped" | grep -i 'ASEs:.*MIPS16'; then
		echo "ERR: .MIPS.abiflags announces MIPS16" >&2
		exit 1
	fi
	"$RE" -l "$OUT/i29-mqttd.unstripped" | grep -q INTERP && { echo "ERR: not static (PT_INTERP present)" >&2; exit 1; }
	echo "  checked: static, no PT_INTERP, no MIPS16/microMIPS symbol"
fi
$STRIP --strip-unneeded "$OUT/i29-mqttd"

log "done"
ls -l "$OUT/i29-mqttd"
file "$OUT/i29-mqttd" 2>/dev/null || true
