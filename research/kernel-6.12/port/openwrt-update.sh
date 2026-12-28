#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Brings into the port the kernel, the C library and the packages that OpenWrt has corrected since the release the port is
# based on (25.12.6).
#   sh openwrt-update.sh <port checkout>                      called by apply.sh; needs the network
#   OPENWRT_GIT=<folder or address> sh openwrt-update.sh ...  another copy of openwrt.git
#
# The port can be weeks behind OpenWrt, and 25.12.7 closes a hole of the web server that needs no password.
# Nothing is copied into this repository and nothing is edited here: the changes are those between two commits of
# OpenWrt, named by their hash, for the folders of the two lists only. Each package keeps its authors and its licence.
#
# The kernel goes from 6.12.112 to 6.12.122 (T184): its number and checksum, OpenWrt's patches for it, those of the lantiq
# target and the list of modules. The port has changed none of these files. What must be looked at first: K7 in apply.sh.
# musl: numbers that overflow in regcomp(), on an expression made for it. Its version does not change.
#
# If the port has changed one of these folders in the same place, or has moved to 25.12.7 itself, the changes do not
# apply and the build stops here. In the second case, remove the call in apply.sh.
set -eu
port=$(cd "$1" && pwd)
from=64900e756efa667774214f9c6b17c113222e01f7	# v25.12.6
to=9b2171e9c4934faed2e074f9075c26686b55b505	# v25.12.7, 2026-12-19
fail() { echo "::error::port/openwrt-update.sh: $*" >&2; exit 1; }

# uhttpd: GHSA-788h-w5m4-j5xv (9.8, commands as root without a password through /ubus), GHSA-p2hf-3hpj-hfpc and
# GHSA-8m22-f4hp-hpp4 (one client takes every script slot), and a server that a cut "chunked" request stops
#
# The others are the packages of our image that 25.12.7 changes. All together, as OpenWrt tested them:
# hostapd            a ban outlived its network and used freed memory after "wifi reload"; crash by an SAE frame; RADIUS
# dropbear           2026.95: CVE-2026-146431, permissions of authorized_keys
# procd              GHSA-prm4-4v9v-r56r, GHSA-mj72-jhc6-x82j: who may start hotplug scripts, and with what
# dnsmasq, odhcpd    memory errors on received DNS and DHCP frames (CVE-2026-93006 to 93011, those that apply)
# busybox            memory errors of udhcpc, the DHCP client of the guard image, of nslookup and awk; tar
# ustream-ssl        GHSA-w2jm-pvcf-5gwp: data sent to a server whose certificate has been refused
# ucode              files left open: rpcd kept those of its former image at each reload, a large firewall reached the limit
# mbedtls, zlib, libubox, uclient, px5g-mbedtls, wifi-scripts, ca-certificates, base-files: maintenance
# Left out: iwinfo, for the port has its own patches on the older version, and they no longer apply
packages="
network/services/uhttpd
network/services/hostapd
network/services/dropbear
network/services/dnsmasq
network/services/odhcpd
network/config/wifi-scripts
system/procd
system/ca-certificates
utils/busybox
utils/ucode
utils/px5g-mbedtls
libs/libubox
libs/mbedtls
libs/uclient
libs/ustream-ssl
libs/zlib
base-files
"
base="
target/linux/generic
target/linux/lantiq
package/kernel/linux
toolchain/musl
"

grep -q 'releases/25\.12\.6"' "$port/package/base-files/image-config.in" ||
	fail "the port is no longer based on OpenWrt 25.12.6. Check whether it already has these versions"

# tmp/ belongs to the build system, and git ignores it
store=$port/tmp/openwrt-update.git
mkdir -p "$port/tmp"
git init -q --bare "$store"
for url in ${OPENWRT_GIT:-https://github.com/openwrt/openwrt.git https://git.openwrt.org/openwrt/openwrt.git}; do
	git --git-dir="$store" fetch -q --depth 1 "$url" "$from" "$to" && break
	echo "port/openwrt-update.sh: $url did not answer" >&2
done
git --git-dir="$store" cat-file -e "$to^{commit}" 2>/dev/null || fail "OpenWrt's repository could not be read"

set --
for p in $packages; do
	git --git-dir="$store" diff --quiet "$from" "$to" -- "package/$p" && fail "nothing to update in package/$p"
	set -- "$@" "package/$p"
done
n=$#
for d in $base; do set -- "$@" "$d"; done
git --git-dir="$store" diff --no-renames --binary "$from" "$to" -- "$@" > "$port/tmp/openwrt-update.diff"
(cd "$port" && git apply --whitespace=nowarn tmp/openwrt-update.diff) || fail "the changes of OpenWrt do not apply to the port"
echo "port/openwrt-update.sh: $n package(s) brought to OpenWrt 25.12.7, musl, and the kernel: $(grep '^LINUX_VERSION' "$port/target/linux/generic/kernel-6.12")"
