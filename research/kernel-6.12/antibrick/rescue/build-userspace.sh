#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Static BusyBox and Dropbear for the rescue system, with the musl toolchain of the Linux 6.12 port.
#   CROSS=mips-openwrt-linux-musl- sh build-userspace.sh <busybox-1.37.0 sources> <dropbear sources>
# Both directories are built in place. Tested with BusyBox 1.37.0 (SHA-256 of the tarball 3311dff3...) and Dropbear 2026.93.
set -e
: "${CROSS:?}"
BB=$1 DB=$2
CF="-Os -mips32r2 -mno-mips16 -msoft-float -fno-stack-protector -ffunction-sections -fdata-sections"
cd "$BB"
make allnoconfig >/dev/null
for o in STATIC LFS LONG_OPTS FEATURE_VERBOSE FEATURE_EDITING FEATURE_TAB_COMPLETION SH_IS_ASH ASH ASH_JOB_CONTROL ASH_ALIAS ASH_TEST \
	ASH_ECHO ASH_PRINTF ASH_CMDCMD ASH_GETOPTS FEATURE_SH_MATH FEATURE_SH_STANDALONE CAT CHMOD CP CUT DATE DD FEATURE_DD_IBS_OBS DF DU \
	ECHO EXPR FALSE HEAD FEATURE_FANCY_HEAD ID LN LS MKDIR MKNOD MV OD PRINTF PWD RM RMDIR SHA256SUM SLEEP SORT STAT SYNC TAIL \
	FEATURE_FANCY_TAIL SHOW_USAGE TEE TEST TEST1 TOUCH TR TRUE TTY UNAME WC YES BASENAME DIRNAME CMP DIFF FIND FEATURE_FIND_TYPE \
	FEATURE_FIND_NAME GREP FEATURE_GREP_CONTEXT SED AWK VI XARGS GUNZIP ZCAT FEATURE_SEAMLESS_GZ UNXZ XZCAT TAR FEATURE_TAR_CREATE \
	FEATURE_TAR_LONG_OPTIONS FEATURE_TAR_GNU_EXTENSIONS GZIP CLEAR RESET KILL KILLALL PIDOF PS TOP FREE UPTIME DMESG HEXDUMP MOUNT \
	FEATURE_MOUNT_FLAGS UMOUNT MOUNTPOINT SWITCH_ROOT REBOOT HALT POWEROFF INIT FEATURE_USE_INITTAB GETTY LOGIN CTTYHACK SETSID \
	WATCHDOG IP IPADDR IPLINK IPROUTE FEATURE_IP_ADDRESS FEATURE_IP_LINK FEATURE_IP_ROUTE IFCONFIG PING FEATURE_FANCY_PING UDHCPC \
	UDHCPD ARPING NC NC_SERVER WGET TFTP FEATURE_TFTP_GET FEATURE_WGET_LONG_OPTIONS HTTPD FLASHCP FLASH_ERASEALL FLASH_LOCK \
	FLASH_UNLOCK DEVMEM INSMOD LSMOD MODPROBE SYSCTL PASSWD FEATURE_SHADOWPASSWDS STRINGS MD5SUM FEATURE_IPV6; do
	sed -i "s/^# CONFIG_$o is not set/CONFIG_$o=y/" .config
done
yes "" | make oldconfig >/dev/null 2>&1
for o in FEATURE_DD_IBS_OBS FLASHCP FLASH_ERASEALL SWITCH_ROOT FEATURE_IPV6; do	# i29-state needs dd conv=notrunc; net.sh: fe80::29
	grep -q "^CONFIG_$o=y" .config || { echo "option lost: $o" >&2; exit 1; }
done
make -j"$(nproc)" CROSS_COMPILE="$CROSS" EXTRA_CFLAGS="$CF" >/dev/null 2>&1
HOSTCC=gcc sh applets/busybox.mkll include/autoconf.h include/applets.h > busybox.links
cd "$DB"
cat > localoptions.h <<'H'
/* ed25519 and RSA keys (the main system may only know an RSA one), curve25519 and ML-KEM key exchange, chacha20: what a current OpenSSH client uses */
#define DROPBEAR_DSS 0
#define DROPBEAR_RSA 1
#define DROPBEAR_RSA_SHA1 0
#define DROPBEAR_ECDSA 0
#define DROPBEAR_ED25519 1
#define DROPBEAR_3DES 0
#define DROPBEAR_AES256 0
#define DROPBEAR_ENABLE_CBC_MODE 0
#define DROPBEAR_DH_GROUP14_SHA256 0
#define DROPBEAR_DH_GROUP14_SHA1 0
#define DROPBEAR_ECDH 0
#define DROPBEAR_SNTRUP761 0
#define DROPBEAR_X11FWD 0
#define DROPBEAR_SVR_AGENTFWD 0
#define DROPBEAR_SVR_LOCALTCPFWD 0
#define DROPBEAR_SVR_REMOTETCPFWD 0
#define DROPBEAR_SMALL_CODE 1
#define SFTPSERVER_PATH "/none"
H
# scp.c of 2026.93 uses two functions it does not declare when built alone
grep -q 'define ascii_isdigit' src/scp.c || sed -i '1i #include <ctype.h>\n#define ascii_isdigit isdigit\n#define ascii_isalpha isalpha' src/scp.c
CC=${CROSS}gcc CFLAGS="$CF" LDFLAGS="-static -Wl,--gc-sections" ./configure --host=mips-linux-musl --disable-zlib --disable-pam \
	--disable-lastlog --disable-utmp --disable-utmpx --disable-wtmp --disable-wtmpx --disable-harden --enable-static >/dev/null
make -j"$(nproc)" PROGRAMS="dropbear dropbearkey scp" MULTI=1 STATIC=1 >/dev/null 2>&1
"${CROSS}strip" dropbearmulti
ls -l "$BB/busybox" "$DB/dropbearmulti"
