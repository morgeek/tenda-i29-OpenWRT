#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Lays out the rescue root file system from static MIPS programs.
#   sh build-root.sh <busybox> <busybox.links> <dropbearmulti> <output directory> <phy11g_ip_BE.bin>
# The last one is the firmware of the Ethernet ports, from the port (base-files/lib/firmware/lantiq). Without it no socket works.
# The output is a directory plus <output>.list, for CONFIG_INITRAMFS_SOURCE="<output> <output>.list".
set -e
umask 022	# whatever that of the caller: Dropbear refuses every key if a group may write /etc/dropbear (T185)
fw=${5:?firmware of the Ethernet ports}
here=$(cd "$(dirname "$0")" && pwd)
out=$4
rm -rf "${out:?}"
mkdir -p "$out/bin" "$out/sbin" "$out/etc" "$out/proc" "$out/sys" "$out/dev" "$out/tmp" "$out/mnt" "$out/root" "$out/usr/bin" "$out/usr/sbin"
install -m 755 "$1" "$out/bin/busybox"
install -m 755 "$3" "$out/bin/dropbearmulti"
while read -r link; do ln -sf /bin/busybox "$out/$link"; done < "$2"
for a in dropbear dropbearkey scp; do ln -sf dropbearmulti "$out/bin/$a"; done
ln -sf /bin/scp "$out/usr/bin/scp"
install -m 755 "$here/init" "$out/init"
install -m 755 "$here/i29-flash" "$here/../i29-state" "$here/../i29-cfgbackup" "$out/sbin/"
install -m 755 "$here/udhcpc.sh" "$here/net.sh" "$out/etc/"
mkdir -p "$out/lib/firmware/lantiq"
[ "$(wc -c < "$fw")" -eq 65536 ] || { echo "$fw: 65536 bytes expected" >&2; exit 1; }	# the driver refuses any other size
install -m 644 "$fw" "$out/lib/firmware/lantiq/phy11g_ip_BE.bin"
echo 'root:x:0:0:root:/root:/bin/sh' > "$out/etc/passwd"
echo 'root:x:0:' > "$out/etc/group"
echo '/bin/sh' > "$out/etc/shells"
cat > "$out/etc/profile" <<'P'
export PATH=/sbin:/bin:/usr/sbin:/usr/bin PS1='i29-rescue# '
echo "i29 rescue system. i29-state status, version | i29-cfgbackup status | i29-flash <image> <sha256> [nosettings] | reboot"
P
echo 'nod /dev/console 0600 0 0 c 5 1' > "$out.list"
