# Turnkey i29_pro.bin builder (FIRMWARE_DISTRIBUTION_SPEC.md T5.1).
#
#   docker build -t i29-builder .
#   docker run --rm -v "$PWD/../:/data" -e ROOT_PW='<Strong12CharPassword>' i29-builder \
#     --build /data/ORIG.bin /data/i29_pro.bin
#
# Supply your own official Tenda i29 V1.0 stock .bin in /data. The image never contains
# vendor firmware (see .dockerignore). The unlock image builder is also available:
#   docker run --rm -v "$PWD/../:/data" -e TELNET_PW='<Strong12CharPassword>' \
#     --entrypoint python3 i29-builder -I /work/build_final.py /data/ORIG.bin /data/unlock.bin

# ---------------------------------------------------------------- stage 1: cross-build i29prod
FROM debian:bookworm-slim AS i29-sdk

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl xz-utils file binutils python3 make tar \
    && rm -rf /var/lib/apt/lists/*

# Same pins as .github/workflows/build-c-daemon.yml
ARG SDK_URL=https://downloads.openwrt.org/releases/19.07.1/targets/malta/be/openwrt-sdk-19.07.1-malta-be_gcc-7.5.0_musl.Linux-x86_64.tar.xz
ARG SDK_SHA256=672940e9a664a18c2626760ade736742efa3d48b04d23fea840d467346f53bc4
ARG LIBUBOX_REV=66195aee50424cbda0c2d858014e4cc58a2dc029
ARG LIBUBOX_SHA256=8d06562e42b21a3fabc39a534b9174561fae00ac6f76b1e55de28828f48fa85f
ARG UBUS_REV=b32a0e17b37847e8357b53a358d1311bfc3ad5d2
ARG UBUS_SHA256=f80ec1fcbb229072d576e5456f25942c857e484d614ddea5611ed8381a9e0643

# Downloads first (cached layer, independent of repository changes)
RUN set -e; mkdir -p /opt/openwrt-sdk /tmp/owrt-src \
    && curl -fSL "$SDK_URL" -o /tmp/openwrt-sdk.tar.xz \
    && echo "$SDK_SHA256  /tmp/openwrt-sdk.tar.xz" | sha256sum -c - \
    && tar -xJf /tmp/openwrt-sdk.tar.xz -C /opt/openwrt-sdk --strip-components=1 \
    && rm -f /tmp/openwrt-sdk.tar.xz \
    && curl -fSL "https://github.com/openwrt/libubox/archive/${LIBUBOX_REV}.tar.gz" -o /tmp/libubox.tar.gz \
    && echo "$LIBUBOX_SHA256  /tmp/libubox.tar.gz" | sha256sum -c - \
    && tar -xzf /tmp/libubox.tar.gz -C /tmp/owrt-src \
    && curl -fSL "https://github.com/openwrt/ubus/archive/${UBUS_REV}.tar.gz" -o /tmp/ubus.tar.gz \
    && echo "$UBUS_SHA256  /tmp/ubus.tar.gz" | sha256sum -c - \
    && tar -xzf /tmp/ubus.tar.gz -C /tmp/owrt-src

# Router-ABI libubox / libubus link stubs (same source list as the CI workflow;
# json_script/blobmsg_json need json-c and are not used by i29prod)
RUN set -e; SDK=/opt/openwrt-sdk; \
    TOOLCHAIN_DIR=$(find "$SDK/staging_dir" -maxdepth 1 -type d -name 'toolchain-mips_*' | head -n1); \
    TARGET_DIR="$SDK/staging_dir/target-mips_24kc_musl"; \
    export STAGING_DIR="$SDK/staging_dir"; \
    CC="$TOOLCHAIN_DIR/bin/mips-openwrt-linux-musl-gcc"; \
    mkdir -p "$TARGET_DIR/usr/include/libubox" "$TARGET_DIR/usr/lib" "$TARGET_DIR/lib"; \
    L="/tmp/owrt-src/libubox-${LIBUBOX_REV}"; U="/tmp/owrt-src/ubus-${UBUS_REV}"; \
    cp -f "$L"/*.h "$TARGET_DIR/usr/include/libubox/"; \
    cp -f "$U/libubus.h" "$U/ubusmsg.h" "$U/ubus_common.h" "$TARGET_DIR/usr/include/"; \
    "$CC" -std=gnu99 -Os -fPIC -shared -EB -march=mips32 -mno-mips16 -msoft-float \
      -DUSE_EPOLL -D_GNU_SOURCE -Wl,-soname,libubox.so -I"$TARGET_DIR/usr/include" \
      "$L/avl.c" "$L/avl-cmp.c" "$L/blob.c" "$L/blobmsg.c" "$L/uloop.c" "$L/usock.c" \
      "$L/ustream.c" "$L/ustream-fd.c" "$L/vlist.c" "$L/utils.c" "$L/safe_list.c" \
      "$L/runqueue.c" "$L/md5.c" "$L/kvlist.c" "$L/ulog.c" "$L/base64.c" \
      -o "$TARGET_DIR/lib/libubox.so"; \
    ln -sf ../../lib/libubox.so "$TARGET_DIR/usr/lib/libubox.so"; \
    "$CC" -std=gnu99 -Os -fPIC -shared -EB -march=mips32 -mno-mips16 -msoft-float \
      -DUBUS_UNIX_SOCKET='"/var/run/ubus.sock"' -DUBUS_MAX_MSGLEN=1048576 \
      -Wl,-soname,libubus.so.20210603 -I"$TARGET_DIR/usr/include" \
      "$U/libubus.c" "$U/libubus-io.c" "$U/libubus-obj.c" "$U/libubus-sub.c" \
      "$U/libubus-req.c" "$U/libubus-acl.c" \
      -L"$TARGET_DIR/lib" -lubox -o "$TARGET_DIR/lib/libubus.so.20210603"; \
    ln -sf ../../lib/libubus.so.20210603 "$TARGET_DIR/usr/lib/libubus.so"

WORKDIR /build
COPY src/i29prod /build/src/i29prod

RUN set -e; SDK=/opt/openwrt-sdk; \
    TOOLCHAIN_DIR=$(find "$SDK/staging_dir" -maxdepth 1 -type d -name 'toolchain-mips_*' | head -n1); \
    TARGET_DIR="$SDK/staging_dir/target-mips_24kc_musl"; \
    export STAGING_DIR="$SDK/staging_dir"; \
    make -C src/i29prod CC="$TOOLCHAIN_DIR/bin/mips-openwrt-linux-musl-gcc" \
      STRIP="$TOOLCHAIN_DIR/bin/mips-openwrt-linux-musl-strip" \
      CFLAGS="-Os -EB -march=mips32 -mno-mips16 -msoft-float -isystem ${TARGET_DIR}/usr/include" \
      LDFLAGS="-EB -L${TARGET_DIR}/usr/lib -L${TARGET_DIR}/lib -Wl,-rpath-link,${TARGET_DIR}/usr/lib:${TARGET_DIR}/lib"; \
    python3 -c "import struct; d=open('/build/src/i29prod/i29prod','rb').read(); assert d[:4]==b'\x7fELF' and d[4]==1 and d[5]==2, 'not ELF32-BE'; assert struct.unpack_from('>H',d,18)[0]==8, 'not MIPS'; assert (struct.unpack_from('>I',d,36)[0] & 0x04000000)==0, 'MIPS16'; print('i29prod OK: ELF32-BE MIPS, zero MIPS16')"

# ---------------------------------------------------------------- stage 2: runtime builder
FROM debian:bookworm-slim AS runtime

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 openssl squashfs-tools ca-certificates nodejs npm file binutils \
    && npm install --global esbuild@0.28.2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /work
COPY . /work
# bin/i29prod is one of the paths build_pro_firmware.py resolves automatically
COPY --from=i29-sdk /build/src/i29prod/i29prod /work/bin/i29prod

ENTRYPOINT ["python3", "/work/tools/build_pro_firmware.py"]
