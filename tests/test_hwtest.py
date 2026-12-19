#!/usr/bin/env python3
"""Offline tests of tools/hwtest/ (bench tests of 2026-12-19/20). No router, no serial port.

- uart_check.py verdicts on synthetic captures;
- the router-side shell snippets parse under a POSIX sh;
- link_check.sh / button_watch.sh `fetch` summaries, with a fake ssh that runs commands locally;
- an output folder inside a git repository is refused;
- safety: nothing in tools/hwtest writes flash, memory, or asks for a factory reset.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HW = os.path.join(ROOT, "tools", "hwtest")
sys.dont_write_bytecode = True
sys.path.insert(0, HW)
import uart_check  # noqa: E402

fails = 0


def check(cond, msg):
    global fails
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        fails += 1


# ---- uart_check
boot = (b"\r\nU-Boot 2016.07-INTEL-v-3.1.177 (Jan 01 2020)\r\nDRAM:  224 MiB\r\n"
        b"Hit any key to stop autoboot:  5 \r\n## Booting kernel from Legacy Image at 80800000 ...\r\n"
        b"Starting kernel ...\r\n[    0.000000] Linux version 4.9.206 (builder@host) #1 SMP\r\n") * 3
check(uart_check.analyse(boot)["verdict"] == "TEXT", "boot log is TEXT")
check("U-Boot banner" in uart_check.analyse(boot)["markers"], "U-Boot banner found")
check("Linux banner" in uart_check.analyse(boot)["markers"], "Linux banner found")
noise = bytes([0, 0, 0x7f, 0x13, 0, 0x80, 0xff, 0, 0x41, 0]) * 59  # like 2026-12-16: ~40-50 % 00, bursts
check(uart_check.analyse(noise)["verdict"] == "NOISE", "contact noise is NOISE")
check(uart_check.analyse(b"")["verdict"] == "EMPTY", "empty capture is EMPTY")
garbage = bytes((i * 37 + 11) % 256 or 1 for i in range(5000))  # steady non-text bytes
check(uart_check.analyse(garbage)["verdict"] == "WRONG_SPEED", "steady non-text is WRONG_SPEED")

# ---- router-side snippets parse under sh
sh = shutil.which("busybox")
for name in ("link_check.sh", "button_watch.sh", "clock_probe.sh", "switch_probe.sh", "soc_ids.sh", "daemon_mem.sh"):
    src = open(os.path.join(HW, name)).read()
    for body in re.findall(r"<<'EOF'\n(.*?)\nEOF", src, re.S):
        cmd = [sh, "sh", "-n"] if sh else ["sh", "-n"]
        r = subprocess.run(cmd, input=body, text=True, capture_output=True)
        check(r.returncode == 0, "%s: router snippet parses (%s)" % (name, body.splitlines()[0][:40]))

# ---- fake ssh: runs the remote command locally
tmp = tempfile.mkdtemp()
fakebin = os.path.join(tmp, "bin")
os.mkdir(fakebin)
with open(os.path.join(fakebin, "ssh"), "w") as f:
    f.write('#!/bin/sh\n'
            'for a in "$@"; do [ "$a" = "-O" ] && exit 0; done\n'
            'last=""; for a in "$@"; do last="$a"; done\n'
            'exec sh -c "$last"\n')
os.chmod(os.path.join(fakebin, "ssh"), 0o755)
out = os.path.join(tmp, "out")
env = dict(os.environ, PATH=fakebin + ":" + os.environ["PATH"], I29_OUT=out,
           I29_SOCK=os.path.join(tmp, "sock"), I29_TARGET="fake")

with open("/tmp/i29-button.log", "w") as f:
    f.write("start Sat Dec 19 10:00:00 CET 2026 for 120 s, usleep 200000\n"
            "100.10 reg=0x20000c14 bit2=1 debugfs=hi green=1\n"
            "104.30 reg=0x20000c10 bit2=0 debugfs=lo green=1\n"
            "105.90 reg=0x20000c14 bit2=1 debugfs=hi green=1\n"
            "106.10 reg=0x20000c14 bit2=1 debugfs=hi green=0\n"
            "111.00 reg=0x20000c10 bit2=0 debugfs=lo green=0\n"
            "112.20 reg=0x20000c14 bit2=1 debugfs=hi green=0\n"
            "end Sat Dec 19 10:02:00 CET 2026\n")
r = subprocess.run([os.path.join(HW, "button_watch.sh"), "fetch"], env=env, capture_output=True, text=True)
check(r.returncode == 0, "button_watch fetch runs")
check("held 1.6 s" in r.stdout and "held 1.2 s" in r.stdout, "button presses measured (1.6 s, 1.2 s)")
check("0x20000c10" in r.stdout, "pressed register value shown")

with open("/tmp/i29-linkwatch.log", "w") as f:
    f.write("start\n"
            "10:00:00 up=100 eth1=1/100/full/chg2/err0 eth0_4=0/-/-/chg0/err0\n"
            "10:00:30 up=130 eth1=0/-/-/chg3/err0 eth0_4=0/-/-/chg0/err0\n"
            "10:00:40 up=140 eth1=1/1000/full/chg4/err0 eth0_4=1/1000/full/chg1/err0\n"
            "end\n")
r = subprocess.run([os.path.join(HW, "link_check.sh"), "fetch"], env=env, capture_output=True, text=True)
check(r.returncode == 0, "link_check fetch runs")
check("eth1: carrier_changes seen: 2 3 4 ; speeds while up: 100 1000" in r.stdout, "LAN0 summary right")
check("eth0_4: carrier_changes seen: 0 1 ; speeds while up: 1000" in r.stdout, "LAN1 summary right")
for p in ("/tmp/i29-button.log", "/tmp/i29-linkwatch.log"):
    os.remove(p)

# ---- clock_probe.sh: a fake mem whose CPU clock word follows the frequency asked, a fake sysfs
sysroot = os.path.join(tmp, "sysroot")
cfd = os.path.join(sysroot, "sys", "devices", "system", "cpu", "cpu0", "cpufreq")
tzd = os.path.join(sysroot, "sys", "class", "thermal", "thermal_zone0")
os.makedirs(cfd)
os.makedirs(tzd)


def fake_cpufreq():
    for n, v in (("scaling_governor", "conservative"), ("scaling_min_freq", "600000"), ("scaling_max_freq", "800000"),
                 ("cpuinfo_min_freq", "150000"), ("cpuinfo_max_freq", "800000"),
                 ("scaling_available_frequencies", "800000 600000 150000 "),
                 ("scaling_available_governors", "conservative userspace performance")):
        with open(os.path.join(cfd, n), "w") as f:
            f.write(v + "\n")
    cur = os.path.join(cfd, "scaling_cur_freq")
    if os.path.lexists(cur):
        os.remove(cur)
    os.symlink("scaling_max_freq", cur)  # performance governor: the CPU runs at the upper limit


fake_cpufreq()
with open(os.path.join(tzd, "temp"), "w") as f:
    f.write("60000\n")
fakemem = os.path.join(fakebin, "mem")
with open(fakemem, "w") as f:
    f.write('#!/bin/sh\n'  # mem -d -s 0xADDR -r 1 -u (address = $3); prints like "ADDR: WORD"
            'a=$3; cf=$I29_SYSROOT/sys/devices/system/cpu/cpu0/cpufreq\n'
            'case $a in\n'
            ' 0x16200008) case $(cat $cf/scaling_max_freq) in 800000) d=2;; 600000) d=3;; *) d=9;; esac\n'
            '   w=$(( 0x40400869 | (d << 12) )); [ "$d" = 9 ] && [ -n "$I29_FAKE_OTHER" ] && w=$((w | 0x10))\n'
            '   printf "16200008: %08X\\n" $w;;\n'
            ' 0x16080104) echo "16080104: 80000E10";;\n'
            ' *) printf "%s: 00000000\\n" "${a#0x}";;\n'
            'esac\n')
os.chmod(fakemem, 0o755)
cenv = dict(env, I29_SYSROOT=sysroot, I29_MEM=fakemem, I29_GUARD_WAIT="0")
r = subprocess.run([os.path.join(HW, "clock_probe.sh"), "read"], env=cenv, capture_output=True, text=True)
check(r.returncode == 0 and "16200008 0x40402869" in r.stdout and "scaling_governor conservative" in r.stdout,
      "clock_probe read: CPU clock word and cpufreq files")
r = subprocess.run([os.path.join(HW, "clock_probe.sh"), "speeds"], env=cenv, capture_output=True, text=True)
check(r.returncode == 0 and "VERDICT: as the 6.12 driver expects" in r.stdout, "clock_probe speeds: 2/3/9 seen, verdict right")
check("divider field 9 (6.12 driver expects 9)" in r.stdout and "at 150000 cur=150000" in r.stdout, "150 MHz step read")
g = open(os.path.join(cfd, "scaling_governor")).read().strip()
lo = open(os.path.join(cfd, "scaling_min_freq")).read().strip()
hi = open(os.path.join(cfd, "scaling_max_freq")).read().strip()
check((g, lo, hi) == ("conservative", "600000", "800000"), "clock_probe speeds: governor and limits put back (%s %s-%s)" % (g, lo, hi))
check("6.12 says 59.9 C, stock says 60.0 C" in r.stdout, "temperature: the 6.12 formula next to the stock value")
fake_cpufreq()
r = subprocess.run([os.path.join(HW, "clock_probe.sh"), "speeds"], env=dict(cenv, I29_FAKE_OTHER="1"),
                   capture_output=True, text=True)
check("VERDICT: DIFFERENT" in r.stdout and "other bits changed 0x00000010" in r.stdout,
      "clock_probe speeds: another bit changing is reported")

# ---- switch_probe.sh (N7): reads only. A fake switch_cli refuses (exit 99, marker file) any command not ending in _GET/_READ.
swlog = os.path.join(tmp, "switch_calls.log")
swbad = os.path.join(tmp, "switch_refused")
fakesw = os.path.join(fakebin, "switch_cli")
with open(fakesw, "w") as f:
    f.write('#!/bin/sh\n'  # switch_cli dev=N COMMAND [arg=value]
            'echo "$*" >> "%s"\n'
            'case "$2" in\n'
            ' *_GET|*_READ) ;;\n'
            ' *) echo "$*" >> "%s"; echo "refused"; exit 99;;\n'
            'esac\n'
            'echo "$2"\n'
            'case "$2" in GSW_MAC_TABLE_ENTRY_READ) echo "02:aa:bb:cc:dd:0E |   15 |  300 |  0 |  0 | FALSE";; esac\n'
            % (swlog, swbad))
os.chmod(fakesw, 0o755)
for n, body in (("ip", 'echo "2: eth1: <BROADCAST> link/ether 00:11:22:33:44:55 brd ff:ff:ff:ff:ff:ff"\n'),
                ("ethtool", 'echo "ethtool $* perm 00-11-22-33-44-66"\n'),
                ("dmesg", 'echo "[ 1.0] eth1: gswip mac 00:11:22:33:44:77 link is up"\necho "[ 1.1] unrelated line"\n')):
    with open(os.path.join(fakebin, n), "w") as f:
        f.write("#!/bin/sh\n" + body)
    os.chmod(os.path.join(fakebin, n), 0o755)
swroot = os.path.join(tmp, "swroot")
for d in ("proc/net", "sys/class/net/eth1", "sys/class/net/eth0_4", "sys/class/net/lo", "sys/kernel/debug/clk"):
    os.makedirs(os.path.join(swroot, d))
for n, v in (("proc/interrupts", " 273: 12 gphy eth1\n"), ("proc/uptime", "100.0 90.0\n"), ("proc/net/dev", "eth1: 1 2\n"),
             ("sys/kernel/debug/clk/clk_summary", "clk 200000000\n")):
    with open(os.path.join(swroot, n), "w") as f:
        f.write(v)
senv = dict(env, I29_SYSROOT=swroot, I29_GAP="0", I29_OUT=os.path.join(tmp, "out-sw"))
SW = os.path.join(HW, "switch_probe.sh")
r = subprocess.run([SW, "read"], env=senv, capture_output=True, text=True)
check(r.returncode == 0 and "$ switch_cli dev=1 GSW_RMON_PORT_GET nPortId=15" in r.stdout
      and "$ switch_cli dev=0 GSW_MAC_TABLE_ENTRY_READ" in r.stdout and "== end" in r.stdout, "switch_probe read: runs, shows each command")
check(not os.path.exists(swbad), "switch_probe read: only _GET/_READ reached switch_cli")
calls = open(swlog).read().split("\n")
check(len([c for c in calls if c]) > 200 and all(c.split()[1].endswith(("_GET", "_READ")) for c in calls if c),
      "switch_probe read: %d switch_cli calls, all _GET/_READ" % len([c for c in calls if c]))
check("ethtool -S eth1" in r.stdout and "ethtool -S eth0_4" in r.stdout and "ethtool -S lo" not in r.stdout, "switch_probe read: ethtool on eth* only")
check("[missing:" in r.stdout and "pinmux-pins" in r.stdout, "switch_probe read: a missing debugfs file is noted, not fatal")
check(len(re.findall(r"273: 12 gphy eth1", r.stdout)) == 2, "switch_probe read: /proc/interrupts twice")
check("unrelated line" not in r.stdout and "gswip mac" in r.stdout, "switch_probe read: dmesg filtered to the Ethernet part")
check("02:aa:bb:cc:dd:0E" in r.stdout, "switch_probe read (no --mask): MAC kept as it is")
rm = subprocess.run([SW, "read", "--mask"], env=senv, capture_output=True, text=True)
macs = re.findall(r"(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}", rm.stdout)
check(rm.returncode == 0 and not macs, "switch_probe --mask: no full MAC left (%d found)" % len(macs))
check("xx:xx:xx:xx:xx:0E" in rm.stdout and "xx:xx:xx:xx:xx:55" in rm.stdout and "xx:xx:xx:xx:xx:66" in rm.stdout
      and "xx:xx:xx:xx:xx:77" in rm.stdout, "switch_probe --mask: last byte kept, in colon and dash forms")
saved = open(os.path.join(tmp, "out-sw", "eth", "read.txt")).read()
check(not re.search(r"(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}", saved), "switch_probe --mask: the saved file has no full MAC either")
# missing tools: no switch_cli, ip, ethtool, dmesg, no debugfs, no /proc at all
bare = os.path.join(tmp, "bare")
os.makedirs(os.path.join(bare, "sys", "class", "net", "eth1"))
r = subprocess.run([SW, "read"], env=dict(senv, I29_SYSROOT=bare, I29_SWITCH_CLI="/nonexistent/switch_cli", I29_IP="nonexistent-ip",
                   I29_ETHTOOL="nonexistent-ethtool", I29_DMESG="nonexistent-dmesg"), capture_output=True, text=True)
check(r.returncode == 0 and "== end" in r.stdout and r.stdout.count("[missing: /nonexistent/switch_cli]") > 200
      and "[missing: nonexistent-ip]" in r.stdout and "[missing: nonexistent-ethtool]" in r.stdout
      and "[missing: nonexistent-dmesg]" in r.stdout and "[debugfs not mounted]" in r.stdout, "switch_probe read: survives missing tools")
# list mode shows the same lines and runs nothing
n0 = len(open(swlog).read().split("\n"))
r = subprocess.run([SW, "list"], env=senv, capture_output=True, text=True)
check(r.returncode == 0 and "$ switch_cli dev=1 GSW_VLAN_ID_GET nVId=100" in r.stdout and len(open(swlog).read().split("\n")) == n0,
      "switch_probe list: prints the commands, calls nothing")
# static: every GSW_ name in the script is a read command, and no write words
src = open(SW).read()
gsw = set(re.findall(r"\bGSW_[A-Z0-9_]+", src))
check(gsw and all(g.endswith(("_GET", "_READ")) for g in gsw), "switch_probe.sh: every GSW_ name ends in _GET/_READ (%d)" % len(gsw))

# ---- soc_ids.sh (test 7): one `mem -d` per register, nothing else; a fake mem that refuses anything but -d
socmem = os.path.join(fakebin, "socmem")
soclog = os.path.join(tmp, "socmem.log")
with open(socmem, "w") as f:
    f.write('#!/bin/sh\n'  # mem -d -s 0xADDR -r 1 -u ; the word is the address + 1, printed like "ADDR: WORD"
            'echo "$*" >> "%s"\n'
            '[ "$1" = "-d" ] || { echo "refused"; exit 99; }\n'
            'printf "%%s: %%08X\\n" "${3#0x}" $(( $3 + 1 ))\n' % soclog)
os.chmod(socmem, 0o755)
SI = os.path.join(HW, "soc_ids.sh")
r = subprocess.run([SI, "read"], env=dict(env, I29_MEM=socmem, I29_OUT=os.path.join(tmp, "out-soc")), capture_output=True,
                   text=True)
calls = [c for c in open(soclog).read().split("\n") if c]
check(r.returncode == 0 and "0x12300030 0x12300031 GCR_REV" in r.stdout and "0x1f107344 0x1f107345 MPS_CHIPID" in r.stdout
      and "== end" in r.stdout, "soc_ids read: each register shown with its word and name")
check(len(calls) == 21 and all(c.startswith("-d -s 0x") and c.endswith(" -r 1 -u") for c in calls),
      "soc_ids read: 21 reads, every one 'mem -d ... -r 1 -u'")
check(os.path.exists(os.path.join(tmp, "out-soc", "soc", "read.txt")), "soc_ids read: report kept in I29_OUT/soc")
n0 = len(calls)
r = subprocess.run([SI, "list"], env=dict(env, I29_MEM=socmem), capture_output=True, text=True)
check(r.returncode == 0 and r.stdout.count("/usr/sbin/mem -d -s 0x") == 21
      and len([c for c in open(soclog).read().split("\n") if c]) == n0, "soc_ids list: prints the 21 reads, runs none")

# output folder inside a git work tree is refused
env_in = dict(env, I29_OUT=os.path.join(ROOT, "tmp-hwtest-out"))
r = subprocess.run([os.path.join(HW, "link_check.sh"), "fetch"], env=env_in, capture_output=True, text=True)
check(r.returncode != 0 and "inside a git repository" in r.stderr, "output inside the repository refused")
shutil.rmtree(os.path.join(ROOT, "tmp-hwtest-out"), ignore_errors=True)
shutil.rmtree(tmp)

# ---- safety: no flash or memory write, no reset, no data frames
forbidden = [r"mem\b[^\n]*-w", r"\bmtd\s+(write|erase)", r"flash_erase", r"firstboot", r"jffs2reset",
             r"system reset", r"\breboot\b", r"of=/dev/", r"> */dev/mtd", r"uboot_env", r"fw_setenv",
             r"0x5252[^\n]*send", r"--with-data"]
for name in sorted(os.listdir(HW)):
    if not os.path.isfile(os.path.join(HW, name)):
        continue
    text = open(os.path.join(HW, name)).read()
    code = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
    hits = [p for p in forbidden if re.search(p, code)]
    check(not hits, "%s has no write/reset command %s" % (name, hits or ""))
probe = open(os.path.join(ROOT, "tools", "tenda_probe.py")).read()
check("TYPE_REQUEST = 1" in probe and "build_request" in probe and "def build_data" not in probe,
      "tenda_probe.py can only build the type 1 request")

print("\n%d failure(s)" % fails)
sys.exit(1 if fails else 0)
