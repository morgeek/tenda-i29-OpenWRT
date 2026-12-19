#!/bin/sh
# M6 (docs/PACKAGE_MODERNIZATION_M6.md, priority 1): the Pro web stack rebuilt from OpenWrt 25.12
# sources, on a side-by-side library family.
#
# Why a family: uhttpd, rpcd and their plugins parse network input through libubox (blobmsg),
# libblobmsg_json and json-c. The stock 2019/2020 copies of those (libubox.so, libjson-c.so.2,
# libuci.so, libubus.so) are linked by Tenda/Intel binaries and stay frozen in /rom. Current
# OpenWrt gives them versioned SONAMEs (libubox.so.20260213, libubus.so.20251202,
# libuci.so.20250120, libjson-c.so.5, libnl-tiny.so.1), so the new copies install next to the
# stock ones without shadowing a single /rom file, and every process of the Pro web stack loads
# only one family (checked by tools/ubus_stack_check.py).
#
# Built with the OpenWrt 19.07.1 malta-be SDK (gcc 7.5, musl 1.1.24 = the i29 libc), zero MIPS16.
# Sources are pinned to the commits of the OpenWrt 25.12 package Makefiles (git commit ids) or
# to tarball sha256 sums. Nothing here touches the stock image: output is .ipk trees + packages.
#
# Usage: SDK=/path/to/openwrt-sdk-19.07.1-malta-be WORK=/tmp/ubx sh tools/build_ubus_stack.sh
#   Output: $WORK/root/<package>/... (install trees) and $WORK/ipk/*.ipk
set -eu

: "${SDK:?SDK must point at the OpenWrt 19.07.1 malta-be SDK}"
WORK=${WORK:-/tmp/ubx}
REPO=$(cd "$(dirname "$0")/.." && pwd)
JOBS=$(nproc 2>/dev/null || echo 2)

# OpenWrt trees the pins and the packaging files come from.
OWRT=b8e9f5fbd877d0e61e34ea412323f3ebf367edfc      # openwrt-25.12 (same tree as build-busybox.yml)
OWRT1907=1da2e82c1182a3fd681da5760be96821213afadd  # openwrt-19.07 (Lua 5.1.5 patches = liblua5.1.5 on the i29)
LUCI=712bc8e52d73720dc42577c08eb80ce7b1548b1e      # the installed LuCI (git-22.115.68448-712bc8e)

# name  git-url  commit  version (OpenWrt PKG_SOURCE_DATE-<short>-PKG_RELEASE)
SOURCES="
libubox     https://github.com/openwrt/libubox.git     ff13b89e82e64cdd7853419504e51ec0c7e487e0 2026-11-02-ff13b89e-1
ubus        https://github.com/openwrt/ubus.git        24864e7840b3a02a9ef76284a373f6b2f00b8a9b 2026-06-28-24864e78-2
uci         https://github.com/openwrt/uci.git         66127cd76c5d0bd46d5a90302cc6110f53a4e2f8 2025-12-02-66127cd7-1
libnl-tiny  https://github.com/openwrt/libnl-tiny.git  40493a655d8caa2ccf5206dde1e733abe2920432 2025-12-02-40493a65-1
iwinfo      https://github.com/openwrt/iwinfo.git      c67b30a5bcc2c57ba2d7c6ade3b45f63a562fe10 2026-11-28-c67b30a5-1
ustream-ssl https://github.com/openwrt/ustream-ssl.git 99f1c0db5a729f615bc5114b3b52fd8ac8083f34 2026-03-01-99f1c0db-1
uclient     https://github.com/openwrt/uclient.git     daad21fa2c17cae54d37149bf27bb3dd78e50a3f 2026-06-07-daad21fa-1
uhttpd      https://github.com/openwrt/uhttpd.git      93b05e0b65d91c23c5aa8fdde378df1f174ec71d 2026-11-05-93b05e0b-3
rpcd        https://github.com/openwrt/rpcd.git        d99f703e4035d03fbcfbada3cb697db346c2b984 2026-10-04-d99f703e-1
cgi-io      https://github.com/openwrt/cgi-io.git      31cb3c89f02d918d7f17bf62a80c852fc38a1ca1 2026-07-21-31cb3c89-1
"
JSONC_URL=https://s3.amazonaws.com/json-c_releases/releases/json-c-0.18-nodoc.tar.gz
JSONC_SHA=602cdefc1d2aab8318fc0814b7ce7d59e72514d4276ca3eff92f35f86cf1c160
MBEDTLS_URL=https://github.com/Mbed-TLS/mbedtls/releases/download/mbedtls-3.6.8/mbedtls-3.6.8.tar.bz2
MBEDTLS_SHA=bc54b818e87f49c0b3281dd85d24adaede0e63b4e822e3fbd49c005a38b9595b
LUA_URL=https://www.lua.org/ftp/lua-5.1.5.tar.gz
LUA_SHA=2640fc56a795f29d28ef15e13c34a47e223960b0240e8cb0a82d9b0738695333

# ABI versions (OpenWrt 25.12 PKG_ABI_VERSION / ABI_VERSION): they become the SONAME suffix.
ABI_UBOX=20260213
ABI_UBUS=20251202
ABI_UCI=20250120
ABI_IWINFO=20230701
ABI_UCLIENT=20201210

TC=$(find "$SDK/staging_dir" -maxdepth 1 -type d -name 'toolchain-mips_*' | head -n 1)
[ -n "$TC" ] || { echo "ERR: no toolchain in $SDK/staging_dir" >&2; exit 1; }
export STAGING_DIR="$SDK/staging_dir" PATH="$TC/bin:$PATH"
CC=mips-openwrt-linux-musl-gcc
STRIP=mips-openwrt-linux-musl-strip
STAGE=$WORK/stage      # sysroot of the new family (headers + libs); not shipped as is
SRC=$WORK/src
ROOT=$WORK/root        # one install tree per package
ARCH_CFLAGS="-Os -pipe -EB -march=mips32 -mno-mips16 -msoft-float -fPIC -ffunction-sections -fdata-sections"
ARCH_LDFLAGS="-EB -Wl,--gc-sections -Wl,-z,relro,-z,now -L$STAGE/usr/lib -Wl,-rpath-link,$STAGE/usr/lib"
mkdir -p "$WORK/dl" "$SRC" "$STAGE/usr/include" "$STAGE/usr/lib"
export PKG_CONFIG_LIBDIR="$STAGE/usr/lib/pkgconfig" PKG_CONFIG_SYSROOT_DIR="$STAGE"

log() { printf '\n=== %s\n' "$*"; }
ver_of() { echo "$SOURCES" | awk -v n="$1" '$1 == n { print $4 }'; }

fetch_git() { # name url commit
	d=$SRC/$1
	if [ ! -d "$d/.git" ]; then
		mkdir -p "$d"
		git -C "$d" init -q
		git -C "$d" fetch -q --depth 1 "$2" "$3"
		git -C "$d" checkout -q FETCH_HEAD
	fi
	[ "$(git -C "$d" rev-parse HEAD)" = "$3" ] || { echo "ERR: $1 is not at $3" >&2; exit 1; }
}

fetch_tar() { # name url sha256
	f=$WORK/dl/$(basename "$2")
	[ -f "$f" ] || curl -4 -fsSL --retry 3 "$2" -o "$f"
	echo "$3  $f" | sha256sum -c - >/dev/null || { echo "ERR: sha256 mismatch for $2" >&2; exit 1; }
	if [ ! -d "$SRC/$1" ]; then
		mkdir -p "$SRC/$1"
		tar -xf "$f" -C "$SRC/$1" --strip-components=1
	fi
}

owrt_patch() { # commit path-in-openwrt-tree dir
	p=$WORK/dl/$(echo "$1-$2" | tr '/' '_')
	[ -f "$p" ] || curl -4 -fsSL --retry 3 "https://raw.githubusercontent.com/openwrt/openwrt/$1/$2" -o "$p"
	stamp="$3/.applied-$(basename "$2")"
	if [ ! -f "$stamp" ]; then
		patch -d "$3" -p1 -N -s < "$p" || { echo "ERR: $2 does not apply" >&2; exit 1; }
		touch "$stamp"
	fi
	echo "  patch $(sha256sum "$p" | cut -c1-16) $2"
}

cat > "$WORK/toolchain.cmake" <<EOF
set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR mips)
set(CMAKE_C_COMPILER $TC/bin/$CC)
# Linker options ride on the C flags too: some projects (ustream-ssl) overwrite CMAKE_SHARED_LINKER_FLAGS.
set(CMAKE_C_FLAGS_INIT "$ARCH_CFLAGS -I$STAGE/usr/include $ARCH_LDFLAGS")
set(CMAKE_EXE_LINKER_FLAGS_INIT "$ARCH_LDFLAGS")
set(CMAKE_SHARED_LINKER_FLAGS_INIT "$ARCH_LDFLAGS")
set(CMAKE_MODULE_LINKER_FLAGS_INIT "$ARCH_LDFLAGS")
set(CMAKE_FIND_ROOT_PATH $STAGE)
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)
set(CMAKE_SKIP_RPATH TRUE)
EOF

cmk() { # name [cmake options...]: configure, build and install one CMake project into $STAGE
	n=$1; shift
	log "build $n"
	cmake -S "$SRC/$n" -B "$WORK/build/$n" -DCMAKE_TOOLCHAIN_FILE="$WORK/toolchain.cmake" \
		-DCMAKE_INSTALL_PREFIX=/usr -DCMAKE_BUILD_TYPE=None "$@" >/dev/null
	make -C "$WORK/build/$n" -j"$JOBS" >/dev/null
	make -C "$WORK/build/$n" install DESTDIR="$STAGE" >/dev/null
}

# --- sources -----------------------------------------------------------------------------------
log "fetch sources"
echo "$SOURCES" | while read -r n url commit _; do
	[ -n "$n" ] || continue
	fetch_git "$n" "$url" "$commit"
	echo "  $n $commit"
done
fetch_tar json-c "$JSONC_URL" "$JSONC_SHA"
fetch_tar mbedtls "$MBEDTLS_URL" "$MBEDTLS_SHA"
fetch_tar lua "$LUA_URL" "$LUA_SHA"
if [ ! -d "$SRC/luci/.git" ]; then
	mkdir -p "$SRC/luci"
	git -C "$SRC/luci" init -q
	git -C "$SRC/luci" config core.sparseCheckout true
	printf 'libs/rpcd-mod-luci/\nlibs/luci-lib-jsonc/\nlibs/luci-lib-ip/\n' > "$SRC/luci/.git/info/sparse-checkout"
	git -C "$SRC/luci" fetch -q --depth 1 --filter=blob:none https://github.com/openwrt/luci.git "$LUCI"
	git -C "$SRC/luci" checkout -q FETCH_HEAD
fi
[ "$(git -C "$SRC/luci" rev-parse HEAD)" = "$LUCI" ] || { echo "ERR: luci is not at $LUCI" >&2; exit 1; }

log "OpenWrt patches"
for p in 010-lua-5.1.3-lnum-full-260308.patch 011-lnum-use-double.patch 012-lnum-fix-ltle-relational-operators.patch \
	013-lnum-strtoul-parsing-fixes.patch 015-lnum-ppc-compat.patch 020-shared_liblua.patch \
	030-archindependent-bytecode.patch 040-use-symbolic-functions.patch 050-honor-cflags.patch \
	100-no_readline.patch 200-lua-path.patch 300-opcode_performance.patch; do
	owrt_patch "$OWRT1907" "package/utils/lua/patches/$p" "$SRC/lua"
done
owrt_patch "$OWRT" package/libs/libjson-c/patches/001-dont-build-docs.patch "$SRC/json-c"
owrt_patch "$OWRT" package/libs/libjson-c/patches/002-cmake-version.patch "$SRC/json-c"
owrt_patch "$OWRT" package/network/utils/iwinfo/patches/100-multi_radio.patch "$SRC/iwinfo"
# libuclient: OpenWrt ships it unversioned (/usr/lib/libuclient.so), the stock image too. Give it
# the package ABI version as SONAME so it never shadows the stock /usr/lib/libuclient.so.
grep -q "VERSION $ABI_UCLIENT" "$SRC/uclient/CMakeLists.txt" || \
	printf '\nSET_TARGET_PROPERTIES(uclient PROPERTIES VERSION %s)\n' "$ABI_UCLIENT" >> "$SRC/uclient/CMakeLists.txt"

# --- Lua 5.1.5 headers + liblua (link only: the i29 uses the official liblua5.1.5 package) ------
log "build liblua 5.1.5 (OpenWrt 19.07 patches; link target only, not shipped)"
(
	cd "$SRC/lua/src"
	for f in lapi lcode ldebug ldo ldump lfunc lgc llex lmem lobject lopcodes lparser lstate lstring \
		ltable ltm lundump lvm lzio lauxlib lbaselib ldblib liolib lmathlib loslib ltablib lstrlib loadlib linit lnum; do
		[ -f "$f.c" ] && $CC $ARCH_CFLAGS -DLUA_USE_LINUX -c "$f.c" -o "$f.o"
	done
	$CC $ARCH_LDFLAGS -shared -Wl,-soname,liblua.so.5.1.5 -o "$STAGE/usr/lib/liblua.so.5.1.5" ./*.o -lm -ldl
	ln -sf liblua.so.5.1.5 "$STAGE/usr/lib/liblua.so"
	cp lua.h luaconf.h lualib.h lauxlib.h lnum_config.h "$STAGE/usr/include/" 2>/dev/null || \
		cp lua.h luaconf.h lualib.h lauxlib.h "$STAGE/usr/include/"
)
LUA_CFLAGS="-I$STAGE/usr/include"

# --- libraries ---------------------------------------------------------------------------------
cmk json-c -DDISABLE_EXTRA_LIBS=ON -DBUILD_STATIC_LIBS=OFF -DBUILD_TESTING=OFF -DDISABLE_WERROR=ON \
	-DENABLE_THREADING=OFF -DBUILD_APPS=OFF

log "configure mbedtls 3.6.8 (OpenWrt 25.12 defaults, static, linked into libustream-ssl only)"
MBEDTLS_SET="AES_C CMAC_C DES_C GCM_C NIST_KW_C RSA_NO_CRT KEY_EXCHANGE_PSK_ENABLED KEY_EXCHANGE_ECDHE_PSK_ENABLED
KEY_EXCHANGE_ECDHE_RSA_ENABLED KEY_EXCHANGE_ECDHE_ECDSA_ENABLED ECP_DP_SECP256R1_ENABLED ECP_DP_SECP384R1_ENABLED
ECP_DP_SECP521R1_ENABLED ECP_DP_SECP256K1_ENABLED ECP_DP_CURVE25519_ENABLED THREADING_C THREADING_PTHREAD
SSL_PROTO_TLS1_2 SSL_PROTO_TLS1_3 PSA_CRYPTO_CLIENT HKDF_C SSL_TLS1_3_COMPATIBILITY_MODE
SSL_TLS1_3_KEY_EXCHANGE_MODE_PSK_ENABLED SSL_TLS1_3_KEY_EXCHANGE_MODE_EPHEMERAL_ENABLED
SSL_TLS1_3_KEY_EXCHANGE_MODE_PSK_EPHEMERAL_ENABLED ENTROPY_FORCE_SHA256"
MBEDTLS_UNSET="ARIA_C CAMELLIA_C CCM_C RIPEMD160_C KEY_EXCHANGE_DHE_PSK_ENABLED KEY_EXCHANGE_RSA_PSK_ENABLED
KEY_EXCHANGE_RSA_ENABLED KEY_EXCHANGE_DHE_RSA_ENABLED KEY_EXCHANGE_ECDH_ECDSA_ENABLED KEY_EXCHANGE_ECDH_RSA_ENABLED
KEY_EXCHANGE_ECJPAKE_ENABLED ECP_DP_SECP192R1_ENABLED ECP_DP_SECP224R1_ENABLED ECP_DP_SECP192K1_ENABLED
ECP_DP_SECP224K1_ENABLED ECP_DP_BP256R1_ENABLED ECP_DP_BP384R1_ENABLED ECP_DP_BP512R1_ENABLED ECP_DP_CURVE448_ENABLED
CIPHER_MODE_OFB CIPHER_MODE_XTS DEBUG_C PLATFORM_C SELF_TEST VERSION_C VERSION_FEATURES DEPRECATED_WARNING
SSL_RENEGOTIATION"
for o in $MBEDTLS_SET; do python3 "$SRC/mbedtls/scripts/config.py" -f "$SRC/mbedtls/include/mbedtls/mbedtls_config.h" set "MBEDTLS_$o"; done
for o in $MBEDTLS_UNSET; do python3 "$SRC/mbedtls/scripts/config.py" -f "$SRC/mbedtls/include/mbedtls/mbedtls_config.h" unset "MBEDTLS_$o"; done
cmk mbedtls -DUSE_SHARED_MBEDTLS_LIBRARY=OFF -DUSE_STATIC_MBEDTLS_LIBRARY=ON -DENABLE_TESTING=OFF \
	-DENABLE_PROGRAMS=OFF -DMBEDTLS_FATAL_WARNINGS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON

cmk libubox -DBUILD_LUA=OFF -DBUILD_EXAMPLES=OFF -DABIVERSION=$ABI_UBOX
cmk ubus -DBUILD_LUA=ON -DBUILD_EXAMPLES=OFF -DLUAPATH=/usr/lib/lua "-DLUA_CFLAGS=$LUA_CFLAGS" -DABIVERSION=$ABI_UBUS
cmk uci -DBUILD_LUA=OFF -DABIVERSION=$ABI_UCI
cmk libnl-tiny

log "build iwinfo (nl80211 backend)"
make -C "$SRC/iwinfo" clean >/dev/null 2>&1 || true
make -C "$SRC/iwinfo" -j1 CC="$CC" FPIC=-fPIC BACKENDS=nl80211 SOVERSION=$ABI_IWINFO \
	CFLAGS="$ARCH_CFLAGS -I$STAGE/usr/include/libnl-tiny -I$STAGE/usr/include -D_GNU_SOURCE $LUA_CFLAGS" \
	LDFLAGS="$ARCH_LDFLAGS" >/dev/null
mkdir -p "$STAGE/usr/include/iwinfo"
cp "$SRC/iwinfo/include/iwinfo.h" "$STAGE/usr/include/"
cp "$SRC/iwinfo/include/iwinfo/"* "$STAGE/usr/include/iwinfo/"
cp "$SRC/iwinfo/libiwinfo.so.$ABI_IWINFO" "$STAGE/usr/lib/"
ln -sf "libiwinfo.so.$ABI_IWINFO" "$STAGE/usr/lib/libiwinfo.so"

# mbedtls is linked statically and kept private (--exclude-libs): only the ustream-ssl API is exported.
cmk ustream-ssl -DMBEDTLS=ON "-DCMAKE_C_FLAGS=$ARCH_CFLAGS -I$STAGE/usr/include $ARCH_LDFLAGS -Wl,--exclude-libs,ALL"
cmk uclient -DBUILD_UCODE=OFF

# --- programs and plugins ----------------------------------------------------------------------
cmk uhttpd -DTLS_SUPPORT=ON -DLUA_SUPPORT=OFF -DUBUS_SUPPORT=ON -DUCODE_SUPPORT=OFF
cmk rpcd -DFILE_SUPPORT=ON -DIWINFO_SUPPORT=ON -DRPCSYS_SUPPORT=OFF -DUCODE_SUPPORT=OFF
mkdir -p "$STAGE/usr/include/rpcd" && cp "$SRC/rpcd/include/rpcd/"*.h "$STAGE/usr/include/rpcd/"   # as InstallDev
cmk cgi-io

log "build rpcd-mod-luci, luci-lib-jsonc, luci-lib-ip (LuCI $LUCI, relinked on the new family)"
cmake -S "$SRC/luci/libs/rpcd-mod-luci/src" -B "$WORK/build/rpcd-mod-luci" \
	-DCMAKE_TOOLCHAIN_FILE="$WORK/toolchain.cmake" -DCMAKE_INSTALL_PREFIX=/usr \
	"-DCMAKE_C_FLAGS=$ARCH_CFLAGS -I$STAGE/usr/include -I$STAGE/usr/include/libnl-tiny $ARCH_LDFLAGS" -DLIBNL_LIBS=nl-tiny \
	-Wno-dev >/dev/null 2>&1
make -C "$WORK/build/rpcd-mod-luci" -j"$JOBS" >/dev/null
for m in jsonc ip; do
	make -C "$SRC/luci/libs/luci-lib-$m/src" clean >/dev/null
	make -C "$SRC/luci/libs/luci-lib-$m/src" compile CC="$CC" STAGING_DIR="$STAGE" FPIC=-fPIC \
		CFLAGS="$ARCH_CFLAGS" LUA_CFLAGS="$LUA_CFLAGS" LDFLAGS="$ARCH_LDFLAGS" >/dev/null
done

# --- install trees, one per package (OpenWrt 25.12 file layout) -------------------------------
log "install trees"
rm -rf "$ROOT"
put() { # package mode src dest-path-in-package
	mkdir -p "$ROOT/$1/$(dirname "$4")"
	cp "$3" "$ROOT/$1/$4"
	chmod "$2" "$ROOT/$1/$4"
	if file -b "$ROOT/$1/$4" | grep -q ELF; then $STRIP --strip-unneeded "$ROOT/$1/$4"; fi
}
lnk() { # package target link-path-in-package
	mkdir -p "$ROOT/$1/$(dirname "$3")"
	ln -sf "$2" "$ROOT/$1/$3"
}
L=$STAGE/usr/lib
JSONC_REAL=$(cd "$L" && ls libjson-c.so.5.* | head -n 1)
put libjson-c5 0755 "$L/$JSONC_REAL" "usr/lib/$JSONC_REAL"
lnk libjson-c5 "$JSONC_REAL" usr/lib/libjson-c.so.5
put libubox$ABI_UBOX 0755 "$L/libubox.so.$ABI_UBOX" "lib/libubox.so.$ABI_UBOX"
put libblobmsg-json$ABI_UBOX 0755 "$L/libblobmsg_json.so.$ABI_UBOX" "lib/libblobmsg_json.so.$ABI_UBOX"
put libjson-script$ABI_UBOX 0755 "$L/libjson_script.so.$ABI_UBOX" "lib/libjson_script.so.$ABI_UBOX"
put libubus$ABI_UBUS 0755 "$L/libubus.so.$ABI_UBUS" "lib/libubus.so.$ABI_UBUS"
put libubus-lua 0755 "$STAGE/usr/lib/lua/ubus.so" usr/lib/lua/ubus.so
put libuci$ABI_UCI 0755 "$L/libuci.so.$ABI_UCI" "lib/libuci.so.$ABI_UCI"
put libnl-tiny1 0755 "$L/libnl-tiny.so.1" usr/lib/libnl-tiny.so.1
put libiwinfo$ABI_IWINFO 0755 "$L/libiwinfo.so.$ABI_IWINFO" "usr/lib/libiwinfo.so.$ABI_IWINFO"
# rpcd-mod-luci (LuCI 22.03) dlopen()s "libiwinfo.so"; the replaced libiwinfo20181126 shipped that name.
lnk libiwinfo$ABI_IWINFO "libiwinfo.so.$ABI_IWINFO" usr/lib/libiwinfo.so
put libiwinfo-lua 0755 "$SRC/iwinfo/iwinfo.so" usr/lib/lua/iwinfo.so
put libiwinfo-data 0644 "$SRC/iwinfo/devices.txt" usr/share/libiwinfo/devices.txt
put libustream-mbedtls20201210 0755 "$L/libustream-ssl.so" lib/libustream-ssl.so
put libuclient$ABI_UCLIENT 0755 "$L/libuclient.so.$ABI_UCLIENT" "usr/lib/libuclient.so.$ABI_UCLIENT"
put uclient-fetch 0755 "$STAGE/usr/bin/uclient-fetch" bin/uclient-fetch
put uhttpd 0755 "$STAGE/usr/bin/uhttpd" usr/sbin/uhttpd
put uhttpd-mod-ubus 0755 "$L/uhttpd_ubus.so" usr/lib/uhttpd_ubus.so
put rpcd 0755 "$STAGE/usr/sbin/rpcd" sbin/rpcd
put rpcd-mod-file 0755 "$L/rpcd/file.so" usr/lib/rpcd/file.so
put rpcd-mod-iwinfo 0755 "$L/rpcd/iwinfo.so" usr/lib/rpcd/iwinfo.so
put rpcd-mod-luci 0755 "$WORK/build/rpcd-mod-luci/luci.so" usr/lib/rpcd/luci.so
put cgi-io 0755 "$STAGE/usr/sbin/cgi-io" usr/libexec/cgi-io
for c in backup download exec upload; do lnk cgi-io ../../usr/libexec/cgi-io "www/cgi-bin/cgi-$c"; done
put luci-lib-jsonc 0755 "$SRC/luci/libs/luci-lib-jsonc/src/jsonc.so" usr/lib/lua/luci/jsonc.so
put luci-lib-ip 0755 "$SRC/luci/libs/luci-lib-ip/src/ip.so" usr/lib/lua/luci/ip.so
# Service files (init scripts, default configs, ACL): src/ubus-stack/files/<package>/, added by
# tools/ubus_stack.py when it packages these trees.
log "done: install trees in $ROOT"
for d in "$ROOT"/*; do printf '  %-28s %s\n' "$(basename "$d")" "$(find "$d" -type f -o -type l | sed "s#^$d/##" | tr '\n' ' ')"; done
