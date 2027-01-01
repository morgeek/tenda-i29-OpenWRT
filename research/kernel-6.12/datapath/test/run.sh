#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Test of the patches of ../ in QEMU, on the PC kernel (6.12.122, KASAN) of ../../wave600-gen6b/mock/Dockerfile.
# Usage, in that container:  run.sh PORT_CHECKOUT      (the port with every patch of ../ applied)
set -eu
grep -q "^CONFIG_KASAN=y" /linux/.config || { echo "KASAN is not in the test kernel: rebuild the image of mock/Dockerfile"; exit 1; }
grep -q "^CONFIG_BUG=y" /linux/.config || echo "note: no CONFIG_BUG in this test kernel, its WARN_ON say nothing"
here=$(cd "$(dirname "$0")" && pwd)
begin=$(date +%s)
files=$1/target/linux/lantiq/files
python3 "$here/test_gswip.py" "$files"
python3 "$here/test_vlan.py" "$files"
m=/tmp/datapath; rm -rf "$m"; mkdir -p "$m/include"
cp "$here/grx500_datapath.c" "$here/short_path.h" "$here/spread.h" "$here/shortcut.h" "$m/"
cp "$files/drivers/net/ethernet/grx500-datapath.c" "$m/driver.c"
cp -R "$files/include/linux" "$m/include/"
cp "$files/arch/mips/include/asm/mach-lantiq/grx500/lantiq_dmax.h" "$m/include/"
# The functions of the other modules that this test never calls: refused with an error, and said so. Three of them only
# read registers for the file "status", which the procedure prints: refused too, without a word.
: > "$m/stubs.h"
printf 'obj-m := grx500_datapath.o\nccflags-y := -I$(src)/include -Wno-uninitialized -Wno-unused-variable -Wno-unused-function -Wno-missing-prototypes -Wno-missing-declarations -Wno-discarded-qualifiers\n' > "$m/Makefile"
make -s -C /linux M="$m" KBUILD_MODPOST_WARN=1 modules > "$m/first.log" 2>&1 || { cat "$m/first.log"; exit 1; }
nm -u "$m/grx500_datapath.o" | awk '$2 != "__this_module" {print $2}' > "$m/undefined"
nm /linux/vmlinux | awk '{print $3}' > "$m/kernel"
python3 - "$m" <<'PY'
import re, sys, glob
m = sys.argv[1]
quiet = "grx500_umt_debug_info", "grx500_umt_sw_debug", "ltq_dma_chan_get_debug"
names = set(open(m + "/undefined").read().split()) - set(open(m + "/kernel").read().split())
heads = "\n".join(open(f).read() for f in glob.glob(m + "/include/**/*.h", recursive=True) + ["/linux/include/net/dsa.h"])
heads = re.sub(r"/\*.*?\*/", "", heads, flags=re.S)
with open(m + "/stubs.h", "w") as out:
    for n in sorted(names):
        d = re.search(r"^[ \t]*(?:extern )?([\w \t*]+?[ *])" + n + r"\s*\(([^;{]*)\);", heads, re.M)
        if not d:
            sys.exit("no declaration found for " + n)
        ret = d.group(1).replace("extern", "").strip()
        body = "" if ret == "void" else "return ERR_PTR(-ENODEV);" if "*" in ret else "return (%s)-ENODEV;" % ret
        args = [a if re.search(r"[\w\]]\s*$", a) and len(a.split()) > 1 and a.split()[-1] not in ("int", "u32", "bool") else a + " a%d" % i
                for i, a in enumerate(d.group(2).split(","))] if d.group(2).strip() != "void" else ["void"]
        warn = "" if n in quiet else "WARN_ONCE(1, \"%s\"); " % n
        out.write("%s %s(%s) { %s%s }\n" % (ret, n, ",".join(args), warn, body))
PY
make -s -C /linux M="$m" modules

# BusyBox alone, as on the router: the whole /rootfs takes this kernel 8 s to unpack
r=/tmp/datapath-root; rm -rf "$r"; mkdir -p "$r/bin" "$r/lib" "$r/proc" "$r/sys" "$r/dev" "$r/tmp" "$r/etc"
cp /rootfs/bin/busybox "$r/bin/"; cp /rootfs/lib/ld-musl-* "$r/lib/"; cp "$m/grx500_datapath.ko" "$r/"
cat > "$r/init" <<'I'
#!/bin/busybox sh
/bin/busybox --install -s /bin; export PATH=/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t debugfs debugfs /sys/kernel/debug
part=$(sed -n "s/.*part=\([a-z]*\).*/\1/p" /proc/cmdline)
insmod /grx500_datapath.ko tests=$([ $part = tests ] && echo 1 || echo 0)
d=$(dirname $(ls /sys/bus/platform/drivers/grx500-datapath/*/cpu_cost)); p=/sys/module/grx500_datapath/parameters
state() { echo $(cat /sys/class/net/wlan9/queues/rx-0/rps_cpus $p/rx_prefetch $p/tx_short_sync /sys/class/net/eth0/threaded; sed "s/ .*//" $d/rx_csum $d/short_path; head -n 1 $d/rx_spread; sed -n "s/.*limit=\([0-9]*\).*/\1/p" $d/queues; sed -n "s/^\(on=.\).*/\1/p" $d/cpu_cost); }
until_state() { # = or !=: the state of before is back, or gone. As long as a slow computer needs
	for i in $(seq 120); do [ "$(state)" "$1" "$before" ] && return; sleep 0.5; done; false
}
export I29_BENCH_IF="eth0 wlan9" I29_BENCH_OUT=/bench.txt
echo Y > $p/tx_short_sync; echo "20 64" > $d/queues; echo 2 > /sys/class/net/wlan9/queues/rx-0/rps_cpus; before=$(state)
case $part in
doc)	# the commands of the page. wlan9 stands for br-lan
	ip addr add 192.0.2.1/24 dev wlan9
	sh -ex /doc.sh 2>&1 | sed "s/^/DOC /"; echo "DOC end"
	# files/usr/sbin/i29-net-watch on the files of the real driver, then with a queue that is stuck. It is not to restart in the first hour
	sh /i29-net-watch 2>&1 | sed "s/^/WATCH /"
	minutes() { for i in 1 2 3; do sleep 1; SLEEP=: sh /i29-net-watch --check 2>&1; done | sed "s/^/WATCH said /"; echo "WATCH $1: $(cat /tmp/i29-net-watch.stuck 2>&1)"; }
	minutes "it works"
	echo Y > $p/stuck; sleep 1; minutes "stuck"; grep -E "^(Noth|gswipr_p15 in)" /etc/i29_net_stall.txt | sed "s/^/WATCH kept /"
	echo N > $p/stuck; sleep 1; minutes "again" ;;
bench)	# tools/hwtest/net_bench.sh on the files of the real driver. Its arithmetic: tests/test_hwtest.py
	sh /net_bench.sh -t 1 -r 1 -c "base light queues thread csum resend+whole" 2>&1 | sed "s/^/BENCH /"
	sed "s/^/REPORT /" /bench.txt
	[ "$(state)" = "$before" ] && echo "BENCH state restored" ;;
kill)	# the same, stopped at once: the settings must come back all the same
	sh /net_bench.sh -t 60 -c "queues" 2>/dev/null & pid=$!
	until_state != && printf "\nBENCH a case is on\n"	# net_bench.sh may be in the middle of a line
	kill -9 $pid; until_state = && echo "BENCH state restored after kill -9" ;;
esac
rmmod grx500_datapath && echo "TEST module removed"
sleep 6; echo scan > /sys/kernel/debug/kmemleak; sleep 1; echo scan > /sys/kernel/debug/kmemleak
dmesg | grep -E "TEST |RX checksum|BUG|KASAN|WARNING|Call Trace|refcount|kmemleak:"
poweroff -f
I
# The commands of the bench procedure, read from the page itself
doc=$here/../../../../docs/reference/HARDWARE_MAX_6.12.md
sed -n '/<!-- run.sh: start -->/,/<!-- run.sh: end -->/p' "$doc" | grep -vE '^(```|<!--)' | sed 's/^sleep .*/sleep 1/; s/^echo e >/echo 2 >/; s/^\(sh .*frame_losses.sh\) [0-9]*/\1 2/; s/seq 200 239/seq 200 205/; s/br-lan/wlan9/' > "$r/doc.sh"	# this machine has two processors
[ -s "$r/doc.sh" ] || { echo "no procedure in $doc"; exit 1; }
cp "$here/../../../../tools/hwtest/net_bench.sh" "$r/"
cp "$here/../../../../tools/hwtest/frame_losses.sh" "$r/tmp/"
cp "$here/../../files/usr/sbin/i29-net-watch" "$r/"
chmod +x "$r/init"; (cd "$r" && find . | cpio -o -H newc --quiet | gzip -1) > /tmp/datapath.gz
[ -w /dev/kvm ] && accel="-accel kvm" || accel=	# much faster: docker run --device /dev/kvm
vm() {
	# la57=off: see ../../offload/test/follow.sh
	timeout 480 qemu-system-x86_64 $accel -cpu max,la57=off -m 1000 -smp 2 -nographic -no-reboot -kernel /linux/arch/x86/boot/bzImage \
		-initrd /tmp/datapath.gz -append "console=ttyS0 panic=-1 oops=panic quiet pty.legacy_count=0 part=$1" 2>&1 | tr -d '\r' > "/tmp/datapath.$1"
}
echo "built in $(($(date +%s) - begin)) s"
parts="tests doc bench kill"	# four machines at the same time: none depends on another
for t in $parts; do vm $t & done; wait
fail() { echo "$*"; exit 1; }
cat /tmp/datapath.tests /tmp/datapath.doc; grep -hE "^(BENCH|REPORT) " /tmp/datapath.bench /tmp/datapath.kill
for t in $parts; do
	if grep -v "^REPORT" /tmp/datapath.$t | grep -qE "BUG|KASAN|WARNING|refcount|[1-9][0-9]* new suspected"; then cat /tmp/datapath.$t; fail "$t: the kernel complained"; fi
	grep -q "TEST RESULT: PASS" /tmp/datapath.$t || { cat /tmp/datapath.$t; fail "$t: a check failed"; }
	grep -q "TEST module removed" /tmp/datapath.$t || fail "$t: the module stays"
	grep -q "TEST buffers after the traffic: all back" /tmp/datapath.$t || fail "$t: buffers lost"
done
if grep "^DOC " /tmp/datapath.doc | grep -qiE "error|invalid|not found|can't|nonexistent|no such"; then fail "procedure: a command failed"; fi
grep -q "^DOC cpu[0-9]* rx_copy frames=" /tmp/datapath.doc || fail "procedure: cpu_cost shows nothing"
grep -q "^DOC sent by the CPU [1-9][0-9]*, lan0 [1-9][0-9]*, lan1 0, Wi-Fi [1-9][0-9]*, missing [1-9][0-9]*\$" /tmp/datapath.doc || fail "procedure: no loss seen"
grep -q "^DOC queue=36 to=ep8 limit=32 .* dropped=[1-9][0-9]*,0,0,0 " /tmp/datapath.doc || fail "procedure: queues shows nothing"
grep -q "^DOC queue=36 to=ep8 limit=256 " /tmp/datapath.doc || fail "procedure: the limit does not change"
grep -q "^DOC   output queue36 to the Wi-Fi: dropped [1-9][0-9]*\$" /tmp/datapath.doc || fail "procedure: frame_losses does not see the losses of the queue"
# All four counters must stay positive (fails if the socket of lan0 counts 0, T162). Because frame_losses.sh reads them
# sequentially while traffic runs, allow proportional sampling skew on slow runners instead of a fixed <10 frame gap (T212).
awk '/^DOC   out by lan0: Linux, in and out of the queue, socket [0-9]+ -> [0-9]+ -> [0-9]+ -> [0-9]+, missing -?[0-9]+$/ {
	n1 = $13 + 0; n2 = $15 + 0; n3 = $17 + 0; n4 = $19; sub(/,$/, "", n4); n4 += 0; m = $21 + 0
	lim = int(n1 / 4); if (lim < 10) lim = 10
	if (n1 > 0 && n2 > 0 && n3 > 0 && n4 > 0 && m == n1 - n4 && (m >= 0 ? m : -m) <= lim) ok = 1
} END { exit !ok }' /tmp/datapath.doc || fail "procedure: frame_losses does not see what lan0 sends"
grep -q "^DOC mode=1 .*good=[1-9][0-9]* .*missed=0 false_alarm=0" /tmp/datapath.doc || fail "procedure: rx_csum shows nothing"
grep -q "^DOC cpus=2\$" /tmp/datapath.doc && grep -q "^DOC cpu1 frames=[1-9][0-9]* waiting=0 dropped=0\$" /tmp/datapath.doc || fail "procedure: rx_spread shares nothing"
grep -q "^DOC + net=192.0.2\$" /tmp/datapath.doc || fail "procedure: the address of the i29 is not found"
grep -q "^DOC level=2 lent=0 " /tmp/datapath.doc && grep -q "^DOC level=3 lent=0 " /tmp/datapath.doc || fail "procedure: short_path does not follow"
grep -q "^DOC mode=1 ways=" /tmp/datapath.doc && grep -q "^DOC mode=0 ways=" /tmp/datapath.doc || fail "procedure: shortcut does not follow"
[ "$(grep -c "^WATCH queue=28 to=ep15 " /tmp/datapath.doc)" = 2 ] && grep -q "^WATCH == end" /tmp/datapath.doc || fail "i29-net-watch: the reading is not whole"
! grep "^WATCH said " /tmp/datapath.doc || fail "i29-net-watch: it says something"
# What lan0 has sent, at the two readings: it rises, and no longer does when nothing leaves
sent() { grep -E "^WATCH ${1:-}gswipr_p15 in=604020 out=[1-9][0-9]* " /tmp/datapath.doc | sort | uniq -c | awk '{ printf "%s ", $1 }'; }
[ "$(sent)" = "1 1 " ] && [ "$(sent "kept ")" = "2 " ] || fail "i29-net-watch: it does not tell whether lan0 sends"
for t in "it works: cat: can't open .*" "stuck: Network: nothing leaves by lan0" "kept Nothing left by lan0 for two minutes" "again: cat: can't open .*"; do
	grep -q "^WATCH $t\$" /tmp/datapath.doc || fail "i29-net-watch: no \"$t\""
done
for t in "state restored" "a case is on" "state restored after kill -9"; do
	grep -qh "^BENCH $t\$" /tmp/datapath.bench /tmp/datapath.kill || fail "net_bench: no \"$t\""
done
# The simulated queue loses 16 frames of each burst of 48 at the default limit, and none at 256. A slow computer passes few frames,
# and the rates, rounded, then read 0.0 and 0.00 in every case: us0, the time per frame, is only there if frames have passed. One case may have none, not all
awk '$1 == "REPORT" && $2 == "R" { split("", v); for (i = 3; i <= NF; i++) { split($i, x, "="); v[x[1]] = x[2] }
	n++; if (v["case"] == "queues" ? v["q36_drop"] != 0 : v["q36_drop"] < 16) bad++; if (v["poll"] <= 0 || v["rx_stack"] <= 0) bad++; if (v["us0"] > 0) passed++ }
	END { exit !(n == 6 && !bad && passed) }' /tmp/datapath.bench || fail "net_bench: wrong figures"
grep -q "^REPORT short path, round 1: level=3 lent=0 " /tmp/datapath.bench || fail "net_bench: the case resend was not on"
grep -q "^REPORT short path, round 1, one second after: level=0 lent=0 " /tmp/datapath.bench || fail "net_bench: the case resend stayed on"
echo "ALL PASS in $(($(date +%s) - begin)) s"
