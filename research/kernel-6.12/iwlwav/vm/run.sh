#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# The 6.12 image's own system, on QEMU's malta board with two simulated i29 Wi-Fi chips (the main PCIe link and the
# second one), one driver: scenario.sh sets four networks, a simulated client joins each, then renames, removals and
# restarts. Exit 1 on a fault (verdict.py).
#   sh run.sh <port checkout, built> <folder of build.sh> A|B
# Output in <folder>/run-<plan>/: console.txt, wave.log (what the simulated chip saw), plan-<plan>.json.
# The root is the port's built root of the i29 (build_dir/.../target-dir-*), not changed but for: no kernel module of
# the i29's kernel (malta runs its own), the modules of the driver, dummy firmware files (make_firmware.py), the scenario.
# CROWD=1: crowd.sh in place of scenario.sh, 65 clients on each band where the driver takes 64 (T170, plan A).
# CROWD=127: the same with 128 clients on each band, where 127 were asked for (W8); needs the i29-net-tune of the same day.
# NETS=1: nets.sh in place of scenario.sh, every network that /pro/ allows: 7 on 2.4 GHz and 4 on 5 GHz (W31, plan A).
# I29_OVERLAY=1: also put research/kernel-6.12/files and wifi-scripts on it, for a port built before they were added.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
k612=$(cd "$here/../.." && pwd)
repo=$(cd "$k612/../.." && pwd)
port=$(cd "$1" && pwd)
vm=$(cd "$2" && pwd)
plan=$3
case $plan in A|B) ;; *) echo "plan A or B" >&2; exit 2 ;; esac
scenario=scenario.sh; stations="Invites;2/Maison:motdepasse;5/Maison:motdepasse;Bureau:motdepasse"
case ${CROWD:-} in "") ;; 1|127) scenario=crowd.sh; stations=nobody; export WAVE_CROWD=65 ;; *) echo "CROWD is 1 or 127" >&2; exit 2 ;; esac
if [ "${NETS:-}" = 1 ]; then
	scenario=nets.sh; stations=		# the last one first: the client begins when all of them are there
	for n in "Net 5g 3" "Net 5g 2" "Net 5g 1" 5/Maison "Net 24g 1" "Net 24g 2" "Net 24g 3" "Net 24g 4" "Net 24g 5" "Net 24g 6" 2/Maison; do
		stations="$stations${stations:+;}$n:motdepasse"
	done
fi
out=$vm/run-$plan
root=$out/root
rm -rf "${out:?}" && mkdir -p "$out"

T=
for d in "$port"/build_dir/target-*/linux-lantiq_xrx500/target-dir-*; do
	[ -e "$d/usr/sbin/wpad" ] && T=$d
done
[ -n "$T" ] || { echo "no root with wpad in $port/build_dir" >&2; exit 1; }
echo "root of the image: $T"
cp -a "$T" "$root"
if [ -n "${I29_OVERLAY:-}" ]; then
	cp -r "$k612/files/." "$root/"
	sh "$k612/wifi-scripts/apply.sh" "$root"
fi
[ -f "$root/usr/share/ucode/wifi/i29.uc" ] || { echo "the image has no wifi-scripts/i29.uc" >&2; exit 1; }

rel=$(cat "$vm/kernel.release")
mods=$(ls "$root/lib/modules")
find "$root/lib/modules" -name '*.ko' -exec rm -f {} +
find "$root/etc/modules.d" "$root/etc/modules-boot.d" -type f -exec rm -f {} + 2>/dev/null || true
find "$root/etc/rc.d" -name '*guard*' -exec rm -f {} +		# the flash layout of the i29: no flash here
[ "$rel" = "$mods" ] || ln -s "$mods" "$root/lib/modules/$rel"
mkdir -p "$root/etc/modules.d"
cp "$vm/$plan"/*.ko "$root/lib/modules/$mods/"
if [ "$plan" = A ]; then
	printf 'cfg80211\nno_switch\nwave600_wifi\n' > "$root/etc/modules.d/60-wave600-wifi"
	fw=i29
else
	# the same list as the RAM image of plan B (tools/i29_wifi_fw.py)
	python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import i29_wifi_fw as t; sys.stdout.buffer.write(t.PLAN_B_MODULES)' \
		"$repo/tools" > "$root/etc/modules.d/60-wave600-wifi"
	fw=
fi
# trial E97, U-APSD: the i29 restarts after this line. Here there is no disk to keep it, so it comes before the start
[ -z "${NETS:-}" ] || [ "$plan" != A ] || sed -i 's/^wave600_wifi$/& uapsd=1/' "$root/etc/modules.d/60-wave600-wifi"
[ "${CROWD:-}" != 127 ] || { export WAVE_CROWD=128; echo 127 > "$root/etc/i29pro_max_clients"; }
python3 "$here/make_firmware.py" "$root/lib/firmware"
cp "$here/$scenario" "$root/etc/i29-wifi-scenario.sh"
printf '#!/bin/sh /etc/rc.common\nSTART=99\nstart() { sh /etc/i29-wifi-scenario.sh > /dev/console 2>&1 & }\n' > "$root/etc/init.d/zz-wifi-scenario"
chmod 755 "$root/etc/init.d/zz-wifi-scenario"
ln -s ../init.d/zz-wifi-scenario "$root/etc/rc.d/S99zz-wifi-scenario"
(cd "$root" && find . | cpio -o -H newc -R 0:0 --quiet | gzip -1) > "$out/initrd.gz"
rm -rf "${root:?}"

echo "plan $plan: starting the virtual machine ($(date -u +%H:%M:%S))"
WAVE_LOG=$out/wave.log WAVE_FW=$fw WAVE_STA="$stations" WAVE_LOAD="11:60,6:40,1:5" \
	timeout "${TIMEOUT:-1500}" "$vm/qemu-system-mips" -M malta -cpu 24KEc -m 128 -nographic -vga none -no-reboot \
	-kernel "$vm/malta-wifi.elf" -initrd "$out/initrd.gz" \
	-append "console=ttyS0 rdinit=/sbin/init ethaddr=50:2b:73:00:00:f8" \
	-net none -device wave600b -device wave600b,aux=on < /dev/null 2>&1 | tr -d '\r' > "$out/console.txt" || true
echo "plan $plan: stopped ($(date -u +%H:%M:%S))"
rm -f "$out/initrd.gz"
python3 "$here/verdict.py" "$out/console.txt" "$out/wave.log" "plan-$plan"
