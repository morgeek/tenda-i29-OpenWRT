#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Brings into the port the packages that OpenWrt has corrected since the release the port is based on (25.12.6).
#   sh openwrt-update.sh <port checkout>                      called by apply.sh; needs the network
#   OPENWRT_GIT=<folder or address> sh openwrt-update.sh ...  another copy of openwrt.git
#
# The port can be weeks behind OpenWrt, and 25.12.7 closes a hole of the web server that needs no password.
# Nothing is copied into this repository and nothing is edited here: the changes are those between two commits of
# OpenWrt, named by their hash, for the packages of the list only. Each package keeps its authors and its licence.
# The kernel is not updated: see K7 in apply.sh.
#
# If the port has changed one of these packages in the same place, or has moved to 25.12.7 itself, the changes do not
# apply and the build stops here. In the second case, remove the call in apply.sh.
set -eu
port=$(cd "$1" && pwd)
from=64900e756efa667774214f9c6b17c113222e01f7	# v25.12.6
to=9b2171e9c4934faed2e074f9075c26686b55b505	# v25.12.7, 2026-12-19
fail() { echo "::error::port/openwrt-update.sh: $*" >&2; exit 1; }

# uhttpd: GHSA-788h-w5m4-j5xv (9.8, commands as root without a password through /ubus), GHSA-p2hf-3hpj-hfpc and
# GHSA-8m22-f4hp-hpp4 (one client takes every script slot), and a server that a cut "chunked" request stops
packages="
network/services/uhttpd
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
git --git-dir="$store" diff --no-renames --binary "$from" "$to" -- "$@" > "$port/tmp/openwrt-update.diff"
(cd "$port" && git apply --whitespace=nowarn tmp/openwrt-update.diff) || fail "the changes of OpenWrt do not apply to the port"
echo "port/openwrt-update.sh: $# package(s) brought to OpenWrt 25.12.7"
