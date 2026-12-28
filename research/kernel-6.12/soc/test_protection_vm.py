#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The critical temperature and a stuck processor, on the port's Linux 6.12 in two virtual machines.

  python3 test_protection_vm.py <port checkout, built> <output directory>
  python3 test_protection_vm.py --run <output directory>        the kernels are already there

heat   32-bit big-endian MIPS, one processor, as in the other tests. The temperature sensor's driver is the image's, with
       patch 998; its registers are here two words of memory that the test writes.
stuck  64-bit big-endian MIPS, four processors: the only machine on which QEMU gives several processors to a big-endian MIPS
       kernel. Same source, same MIPS code to call and to stop the other processors.
The kernel options are read in config-i29-trim. "hard" and "hard-idle" need patch 989: without it the machine stops at
"Rebooting in 1 seconds..".
Does not prove: the real sensor, the real restart, the i29's four processors, its watchdog (model: test_grx500_wdt.py).
"""
import concurrent.futures
import glob
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
K612 = os.path.dirname(HERE)
SENSOR = 0x07F00100		# between the two mem= below: memory that Linux does not use (the initramfs is at the end)

PROG = r"""
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>
static char args[256];
int main(int c, char **v)	/* what the image's busybox lacks: sensor <data word>, insmod <file> <options>, usleep, restart */
{
	const char *me = strrchr(v[0], '/') ? strrchr(v[0], '/') + 1 : v[0];
	if (!strcmp(me, "restart")) return reboot(RB_AUTOBOOT);
	if (c < 2) return 2;
	if (!strcmp(me, "usleep")) return usleep(atoi(v[1]));
	if (!strcmp(me, "insmod")) {
		struct stat st;
		int f = open(v[1], O_RDONLY);
		if (f < 0 || fstat(f, &st)) return 1;
		void *m = malloc(st.st_size);
		if (read(f, m, st.st_size) != st.st_size) return 1;
		for (int i = 2; i < c; i++) { strcat(args, v[i]); strcat(args, " "); }
		if (syscall(SYS_init_module, m, (unsigned long)st.st_size, args)) { perror("insmod"); return 1; }
		return 0;
	}
	int f = open("/dev/mem", O_RDWR | O_SYNC);
	volatile uint32_t *p = mmap(0, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, f, 0x07f00000);
	if (p == MAP_FAILED) { perror("sensor"); return 1; }
	p[0x104 / 4] = strtoul(v[1], 0, 0);
	return 0;
}
"""

INIT = """#!/bin/busybox sh
mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t devtmpfs dev /dev
export PATH=/bin
echo 8 > /proc/sys/kernel/printk
[ ! -e /grx500_hwmon.ko ] || { sensor %(cool)s; insmod /grx500_hwmon.ko; sleep 1
echo "zone $(cat /sys/class/thermal/thermal_zone0/type) trip $(cat /sys/class/thermal/thermal_zone0/trip_point_0_temp) now $(cat /sys/class/thermal/thermal_zone0/temp)"; }
echo "processors $(grep -c ^processor /proc/cpuinfo)"
echo START
%(body)s
"""


def raw(celsius):
    """The sensor's data word for a temperature, by the driver's own formula."""
    best = min(range(4096), key=lambda v: abs((-40000000 - 435356 * (v - 3800) - 360 * (v - 3800) * (v - 3421)) / 1e6 - celsius))
    return "0x%x" % (0x80000000 | best)


# Programs that start and end all the time: each makes the processors wait for one another
BUSY = "(while :; do true | cat; ls / >/dev/null; done) & (while :; do true | cat; done) &\n"
# The same, a few times a second, for "soft". While a processor keeps its task, Linux cannot free the programs that have ended (RCU
# waits for every processor): at full speed they filled the 256 MB of the machine before the detector had spoken (T188)
CALM = "(while :; do true | cat; ls / >/dev/null; usleep 200000; done) & (while :; do true | cat; usleep 200000; done) &\n"
ALIVE = "(while sleep 5; do echo alive; done) &\n"
REBOOT = "#!/bin/sh\nPATH=/bin; echo ORDERLY > /dev/console; sleep 1; restart\n"
CASES = {
    # name: (what init does, /sbin/reboot, longest time, expected in the console, not expected, does it restart)
    # "hard": the processors that wait for the stuck one are stuck too, and either may be reported first
    "hard": (BUSY + "insmod /test_lockup.ko time_secs=100 disable_irq=1", REBOOT, 60, r"hard LOCKUP on cpu|soft lockup - CPU#\d", None, True),
    "hard-idle": ("insmod /test_lockup.ko time_secs=100 disable_irq=1", REBOOT, 60, r"hard LOCKUP on cpu", None, True),
    "soft": (CALM + "insmod /test_lockup.ko time_secs=100 disable_preempt=1", REBOOT, 75, r"soft lockup - CPU#\d", None, True),
    "short": (BUSY + ALIVE + "insmod /test_lockup.ko time_secs=8 disable_preempt=1; sleep 25; echo END; restart", REBOOT, 75, r"alive[\s\S]*END",
              r"lockup - |LOCKUP on|panic", True),
    "hot": (ALIVE + "sensor %s; sleep 100" % raw(127), REBOOT, 30, r"processor at 12\d C, restart[\s\S]*ORDERLY", r"forced", True),
    "hot-stuck": (ALIVE + "sensor %s; sleep 100" % raw(127), "#!/bin/sh\necho ORDERLY > /dev/console; exec /bin/sleep 1000\n", 60,
                  r"processor at 12\d C, restart[\s\S]*ORDERLY[\s\S]*restart did not end, forced", None, True),
    "warm": (ALIVE + "sensor %s; sleep 12; echo now $(cat /sys/class/thermal/thermal_zone0/temp); echo END; restart" % raw(123), REBOOT, 45,
             r"now 12[1234]\d{3}[\s\S]*END", r"critical|restart\n|ORDERLY", True),
    # 0.3 s at 127 C every 1.1 s: never three readings in a row; then no answer from the sensor, and heat again
    "spikes": ("i=0; while [ $i -lt 14 ]; do sensor %s; usleep 300000; sensor %s; usleep 800000; i=$((i+1)); done; echo CALM\n"
               "sensor 0; sleep 12; echo BLIND $(cat /sys/class/thermal/thermal_zone0/temp 2>&1); sensor %s; sleep 100" % (raw(127), raw(90), raw(127)), REBOOT, 75,
               r"CALM[\s\S]*BLIND[\s\S]*processor at 12\d C, restart[\s\S]*ORDERLY", r"processor at [\s\S]*CALM|disabling", True),
    # a peak that the next reading does not confirm, then real heat before the temperature was seen low again.
    # Hot 0.3 s and cool 0.8 s, as above: with 0.3 s of each, a slow machine could show three peaks to three readings in a row
    "peak": ("(grep -m1 'not confirmed' /proc/kmsg; : > /tmp/seen) &\nwhile [ ! -e /tmp/seen ]; do sensor %s; usleep 300000; sensor %s; usleep 800000; done\n"
             "sensor %s; echo PEAK; sleep 100" % (raw(127), raw(90), raw(127)), REBOOT, 45, r"PEAK[\s\S]*processor at 12\d C, restart[\s\S]*ORDERLY",
             r"processor at [\s\S]*PEAK", True),
}


HEAT = ("hot", "hot-stuck", "warm", "spikes", "peak")


def programs(port, out):
    tool = sorted(glob.glob(os.path.abspath(port) + "/staging_dir/toolchain-*/bin"))[0]
    with open(out + "/sensor.c", "w", encoding="utf-8") as fh:
        fh.write(PROG)
    subprocess.run([glob.glob(tool + "/*-linux-musl-gcc")[0], "-static", "-Os", "-Wall", "-o", out + "/sensor", out + "/sensor.c"], check=True,
                   env=dict(os.environ, STAGING_DIR=os.path.abspath(port) + "/staging_dir"))


KERNELS = {
    "heat": """
CONFIG_SENSORS_GRX500=m
CONFIG_DEVMEM=y
CONFIG_STRICT_DEVMEM=n
""",
    "stuck": """
CONFIG_CPU_MIPS32_R2=n
CONFIG_CPU_MIPS64_R6=y
CONFIG_64BIT=y
CONFIG_32BIT=n
CONFIG_MIPS32_O32=y
CONFIG_MIPS32_N32=n
CONFIG_MIPSR2_TO_R6_EMULATOR=y
CONFIG_MIPS_CPS=y
CONFIG_NR_CPUS=4
CONFIG_SMP=y
CONFIG_MIPS_GIC=y
CONFIG_RUNTIME_TESTING_MENU=y
CONFIG_TEST_LOCKUP=m
CONFIG_MTD_OF_PARTS=n
CONFIG_MTD_PHYSMAP_OF=n
""",
}
MUST = {
    "heat": ("CONFIG_SENSORS_GRX500=m", "CONFIG_THERMAL=y", "CONFIG_THERMAL_EMERGENCY_POWEROFF_DELAY_MS=0"),
    "stuck": ("CONFIG_64BIT=y", "CONFIG_NR_CPUS=4", "CONFIG_TEST_LOCKUP=m", "CONFIG_HARDLOCKUP_DETECTOR_BUDDY=y",
              "CONFIG_BOOTPARAM_SOFTLOCKUP_PANIC=y", "CONFIG_BOOTPARAM_HARDLOCKUP_PANIC=y"),
}
MODULE = {"heat": "drivers/hwmon/grx500_hwmon.ko", "stuck": "lib/test_lockup.ko"}
QEMU = {"heat": ["qemu-system-mips", "-cpu", "24KEc"], "stuck": ["qemu-system-mips64", "-cpu", "I6400", "-smp", "4", "-accel", "tcg,thread=multi"]}


def build(port, out, kind):
    port = os.path.abspath(port)
    linux = sorted(glob.glob(port + "/build_dir/target-*/linux-lantiq_xrx500/linux-6.12.*"))[0]
    tool = sorted(glob.glob(port + "/staging_dir/toolchain-*/bin"))[0]
    cross = os.path.basename(glob.glob(tool + "/*-linux-musl-gcc")[0])[:-3]
    env = dict(os.environ, STAGING_DIR=port + "/staging_dir", PATH=tool + ":" + os.environ["PATH"])
    with open(K612 + "/config-i29-trim", encoding="utf-8") as fh:
        options = re.findall(r"^(?:# )?CONFIG_(?:BOOTPARAM_\w*LOCKUP|\w*LOCKUP_DETECTOR|THERMAL|CPU_THERMAL)\w*[ =].*$", fh.read(), re.M)
    frag = os.path.join(out, "fragment-" + kind)
    with open(frag, "w", encoding="utf-8") as fh:
        fh.write(KERNELS[kind] + "\n".join(options) + "\nCONFIG_DEBUG_KERNEL=y\nCONFIG_PANIC_ON_OOPS=y\nCONFIG_PANIC_TIMEOUT=1\nCONFIG_HZ_100=y\n"
                 "CONFIG_HZ_PERIODIC=y\nCONFIG_PREEMPT_NONE=y\nCONFIG_MODULES=y\nCONFIG_LOCALVERSION_AUTO=n\nCONFIG_HWMON=y\nCONFIG_KALLSYMS=y\n")
    tree = os.path.join(out, "linux-" + kind)
    shutil.rmtree(tree, ignore_errors=True)
    subprocess.run(["cp", "-a", linux, tree], check=True)
    drv = tree + "/drivers/hwmon/grx500_hwmon.c"
    with open(drv, encoding="utf-8") as fh:
        old = "GRX500_CRITICAL_MC" not in fh.read()
    if old:		# a port built before patch 998
        subprocess.run(["patch", "-d", tree, "-p1", "-F0", "-s", "-i", HERE + "/998-i29-grx500-critical-temperature.patch"], check=True)
    with open(tree + "/arch/mips/kernel/smp.c", encoding="utf-8") as fh:
        old = "stop_csd" not in fh.read()
    if old:		# a port built before patch 989
        subprocess.run(["patch", "-d", tree, "-p1", "-F0", "-s", "-i", HERE + "/989-mips-smp-stop-never-waits.patch"], check=True)
    with open(drv, encoding="utf-8") as fh:
        src = fh.read()
    assert src.count("0x16080100") == 1
    with open(drv, "w", encoding="utf-8") as fh:
        fh.write(src.replace("0x16080100", hex(SENSOR)))
    subprocess.run(["sed", "-i", "s/depends on HWMON && LANTIQ/depends on HWMON/", tree + "/drivers/hwmon/Kconfig"], check=True)
    subprocess.run(["sh", K612 + "/antibrick/rescue/build-malta.sh", port, out], check=True,
                   env=dict(env, MORE=frag, BOARD="tenda,i29", KERNEL_TREE=tree, NAME=kind + ".elf"))
    with open(tree + "/.config", encoding="utf-8") as fh:
        conf = fh.read().splitlines()
    lost = [o for o in MUST[kind] if o not in conf]
    if lost:
        sys.exit("%s: lost: %s" % (kind, lost))
    subprocess.run(["make", "-s", "-C", tree, "-j%d" % os.cpu_count(), "ARCH=mips", "CROSS_COMPILE=" + cross, "modules"], check=True, env=env)
    shutil.copy(os.path.join(tree, MODULE[kind]), out)
    if kind == "heat":
        programs(port, out)
        root = sorted(glob.glob(os.path.dirname(linux) + "/target-dir-*"))[0]
        shutil.copy(root + "/bin/busybox", out)
        shutil.copy(os.path.realpath(root + "/lib/libc.so"), out + "/libc.so")
        shutil.copy(os.path.realpath(root + "/lib/libgcc_s.so.1"), out + "/libgcc_s.so.1")


def run(out, name):
    kind = "heat" if name in HEAT else "stuck"
    body, reboot, limit, want, never, restarts = CASES[name]
    root = os.path.join(out, "root-" + name)
    shutil.rmtree(root, ignore_errors=True)
    for d in ("bin", "sbin", "lib", "proc", "sys", "dev", "tmp"):
        os.makedirs(os.path.join(root, d))
    for src, dst in (("busybox", "bin/busybox"), ("sensor", "bin/sensor"), ("libc.so", "lib/libc.so"), ("libgcc_s.so.1", "lib/libgcc_s.so.1"),
                     (os.path.basename(MODULE[kind]),) * 2):
        shutil.copy(os.path.join(out, src), os.path.join(root, dst))
    for a in "sh cat echo grep ls mount sleep true".split():
        os.symlink("busybox", os.path.join(root, "bin", a))
    for a in "insmod restart usleep".split():
        os.symlink("sensor", os.path.join(root, "bin", a))
    os.symlink("libc.so", os.path.join(root, "lib/ld-musl-mips-sf.so.1"))
    for path, text in (("init", INIT % {"cool": raw(75), "body": body + "\nwait\nsleep 1000\n"}), ("sbin/reboot", reboot)):
        with open(os.path.join(root, path), "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(os.path.join(root, path), 0o755)
    ird = os.path.join(out, name + ".cpio")
    with open(ird, "wb") as fh:
        subprocess.run("find . | cpio -o -H newc -R 0:0 --quiet", shell=True, cwd=root, stdout=fh, check=True)
    t0 = time.monotonic()
    p = subprocess.Popen(QEMU[kind] + ["-M", "malta", "-m", "256", "-nographic", "-vga", "none", "-net", "none", "-no-reboot",
                          "-kernel", os.path.join(out, kind + ".elf"), "-initrd", ird, "-append",
                          "console=ttyS0 rdinit=/init " + ("mem=120M@0 mem=8M@248M" if kind == "heat" else "ieee754=relaxed mipsr2emu")],
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        text, _ = p.communicate(timeout=limit + 30)
        ended = p.returncode == 0
    except subprocess.TimeoutExpired:
        p.kill()
        text, _ = p.communicate()
        ended = False
    text = text.decode("utf-8", "replace").replace("\r", "")
    text = re.sub(r"spurious 8259A interrupt: IRQ\d\.\n", "", text)	# Malta's own, in the middle of any line
    with open(os.path.join(out, name + ".txt"), "w", encoding="utf-8") as fh:
        fh.write(text)
    why = []
    start = r"zone cpu-thermal trip 125000 now 7[45]\d{3}\nprocessors 1\nSTART" if kind == "heat" else r"processors 4\nSTART"
    if not re.search(start, text):
        why.append("the start is not the expected one")
    seen = text.split("START\n", 1)[-1]
    if not re.search(want, seen):
        why.append("not seen: " + want)
    if never and re.search(never, seen):
        why.append("seen: " + never)
    if ended != restarts:
        why.append("did not restart")
    return name, why, time.monotonic() - t0


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    out = os.path.abspath(sys.argv[2])
    os.makedirs(out, exist_ok=True)
    if sys.argv[1] != "--run":
        for kind in KERNELS:
            build(sys.argv[1], out, kind)
    bad = 0
    with concurrent.futures.ThreadPoolExecutor(max(1, min(3, (os.cpu_count() or 4) // 4))) as pool:
        for name, why, sec in pool.map(lambda n: run(out, n), CASES):
            print("  %s %-10s %3.0f s  %s" % ("FAIL" if why else "ok  ", name, sec, "; ".join(why)), flush=True)
            bad += bool(why)
            if why and os.environ.get("GITHUB_ACTIONS"):	# the log of a run needs a login, an annotation does not
                with open(os.path.join(out, name + ".txt"), encoding="utf-8") as fh:
                    last = "\n".join([*why, *fh.read().splitlines()[-15:]])
                print("::error title=protection, %s::%s" % (name, last.replace("%", "%25").replace("\n", "%0A")), flush=True)
    print("protection of the processor: " + ("%d FAILED" % bad if bad else "ALL OK"))
    return bad != 0


if __name__ == "__main__":
    sys.exit(main())
