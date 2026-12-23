#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# The kernel of follow.sh: the one of ../../wave600-gen6b/mock/Dockerfile with the bridge, VLANs, nftables and tc added. Takes
# some minutes, once.
#   sh kernel.sh <new folder>
set -eu
[ ! -e "$1" ] || { echo "kernel.sh: $1 exists already, choose another folder" >&2; exit 1; }
cp -a /linux "$1"; cd "$1"
on="NETFILTER NETFILTER_INGRESS NF_TABLES NF_TABLES_BRIDGE BRIDGE BRIDGE_VLAN_FILTERING VLAN_8021Q NET_SWITCHDEV NET_DSA
	NET_SCHED NET_SCH_TBF NET_CLS_ACT NET_SCH_INGRESS NETFILTER_EGRESS BUG DEBUG_BUGVERBOSE"	# without BUG, WARN_ON says nothing
for o in $on; do scripts/config -e "$o"; done
scripts/config --set-val NR_CPUS 4 -m CFG80211	# a module that is never loaded: the test makes its own Wi-Fi interfaces
make -s olddefconfig
for o in $on KASAN PROVE_LOCKING DEBUG_KMEMLEAK; do
	grep -qx "CONFIG_$o=y" .config || { echo "kernel.sh: CONFIG_$o was lost" >&2; exit 1; }
done
grep -qx "CONFIG_CFG80211=m" .config || { echo "kernel.sh: CONFIG_CFG80211 is not a module" >&2; exit 1; }
make -s -j"${J:-$(nproc)}" bzImage modules_prepare
cp vmlinux.symvers Module.symvers
echo "kernel.sh: done"
