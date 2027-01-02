#!/usr/bin/env python3
"""Offline tests of tools/hwtest/ (bench tests of 2026-12-19/20). No router, no serial port.

- uart_check.py verdicts on synthetic captures;
- the router-side shell snippets parse under a POSIX sh;
- link_check.sh / button_watch.sh `fetch` summaries, with a fake ssh that runs commands locally;
- an output folder inside a git repository is refused;
- net_bench.sh: figures of counters that rise at a known rate, and every switch put back, even after a kill -9;
- frame_losses.sh: names each place where a false i29 loses frames, with and without the file "losses";
- first_checks.sh, run_log.sh, recoveries.sh, cold_boots.sh (docs/guides/I29_TRIALS.md): a healthy i29, then each fault;
- safety: nothing in tools/hwtest writes flash, memory, or asks for a factory reset.
"""
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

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
shell = [sh, "sh"] if sh else ["sh"]  # as on the router, if this computer has BusyBox
for name in ("link_check.sh", "button_watch.sh", "clock_probe.sh", "switch_probe.sh", "soc_ids.sh", "daemon_mem.sh"):
    src = open(os.path.join(HW, name)).read()
    for body in re.findall(r"<<'EOF'\n(.*?)\nEOF", src, re.S):
        r = subprocess.run(shell + ["-n"], input=body, text=True, capture_output=True)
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


# ---- frame_losses.sh: the counters of a false i29, read before and after "sleep"
def fl_root(name, second, losses=True, socket=True):
    """The files as they are before (second=False) or after the interval. socket=False: image 14, which counts nothing out by lan0"""
    d = os.path.join(tmp, "fl", name, "sys/bus/platform/drivers/grx500-datapath/16000000.x")
    x = 1 if second else 0
    net = {"eth0": (5000 + 900 * x, 6000 + 1100 * x), "lan0": (1000 + 900 * x, 2000 + 50 * x), "lan1": (300 + 50 * x, 400 + 860 * x),
           "phy1-ap0": (70 + 90 * x, 80 + 140 * x)}
    files = {"proc/net/softnet_stat": "".join("%08x %08x 00000000" % (9000, 30 * x if c == 2 else 5) + " 00000000" * 8 +
                                              " %08x %08x 00000000 00000000\n" % (700 if c == 2 and not x else 0, c) for c in range(4)),
             d + "/short_path": "level=3 lent=%d loans=%d refused=%d resent=%d\n" % (0 if x else 1024, 10 + 800 * x, 4 + 60 * x, 9 + 790 * x),
             "proc/sys/net/core/netdev_max_backlog": "1500\n",
             # cpu2 is idle for 3 of the 100 ticks, cpu3 has none
             "proc/stat": "cpu  0 0 0 0\n" + "".join("cpu%d %d 0 0 %d 0 0 %d 0 0 0\n" % (c, 7, 500 + (0 if c == 3 else (3 if c == 2 else 80) * x),
                                                                                       90 + (0 if c == 3 else (97 if c == 2 else 20) * x)) for c in range(4)),
             d + "/rx_spread": "cpus=0\n",
             # The counter of the queue to the Wi-Fi goes over 32 bits
             d + "/queues": "queue=36 to=ep8 limit=32 waiting=0 in=%d out=%d dropped=%d,0,0,0 port_dropped=0,0,0,0\n" %
                            ((130 - 40, 130 - 40, 11) if x else (4294967296 - 40, 4294967296 - 40, 1)) +
                            "queue=20 to=ep5 limit=32 waiting=0 in=%d out=%d dropped=0,2,0,0 port_dropped=0,2,0,0\n" % (400 + 860 * x, 400 + 860 * x) +
                            "queue=28 to=ep15 limit=1024 waiting=0 in=%d out=%d dropped=0,0,0,0 port_dropped=0,0,0,0\n" % (2000 + 50 * x, 2000 + 50 * x) +
                            "queue=35 to=ep0 limit=32 waiting=0 in=%d out=%d dropped=0,0,0,0 port_dropped=0,0,0,0\n" % (5000 + 1040 * x, 5000 + 1040 * x) +
                            "all waiting=0 dropped=%d,2,0,0\n" % (1 + 13 * x) +
                            "cpu sent=%d no_buffer=%d received=%d,0,0,0\n" % (6000 + 1050 * x, 3 * x, 5000 + 1040 * x)}
    if losses:
        files[d + "/losses"] = ("driver rx_bad_descriptor=1 rx_no_memory=%d rx_unknown_sender=0 tx_no_buffer=%d\n" % (2 * x, 3 * x) +
                                "gswipl_p0 in=5 out=6 tx_drop=%d\ngswipl_p5 in=%d out=%d\n" % (4 * x, 300 + 50 * x, 400 + 857 * x) +
                                "gswipr_p15 in=%d out=%d rx_tail_drop=%d rx_pause=8\n" % (1000 + 907 * x, 2000 + 50 * x if socket else 0, 100 + 7 * x))
    for i, (rx, tx) in net.items():
        s = "sys/class/net/%s/statistics/" % i
        files.update({s + "rx_packets": rx, s + "tx_packets": tx, s + "rx_dropped": 821 * x if i == "phy1-ap0" else 23 * x if i == "lan0" else 0,
                      s + "tx_dropped": 0, s + "rx_errors": 0, s + "tx_errors": 0, s + "rx_nohandler": 0})
    for n, v in files.items():
        os.makedirs(os.path.join(tmp, "fl", name, os.path.dirname(n)), exist_ok=True)
        with open(os.path.join(tmp, "fl", name, n), "w") as f:
            f.write(str(v))


def fl_checks():
    base = os.path.join(tmp, "fl")
    here = os.path.join(base, "root")
    tools = {"sleep": 'n=$(cat "%s/n" 2>/dev/null || echo 0); echo $((n + 1)) > "%s/n"\n[ $((n + 1)) -lt 2 ] || ln -sfn "$FL_AFTER" "%s"\n' % (base, base, here),
             "tc": 'printf "qdisc fq_codel 0: dev eth0 root refcnt 2 limit 10240p\\n Sent 9 bytes 9 pkt (dropped 5, overlimits 0 requeues 0)\\n"\n'
                   'case $(readlink "%s") in *after*) l=17;; *) l=6;; esac\n'
                   'printf "qdisc cake 8001: dev phy1-ap0 root refcnt 2 bandwidth 20Mbit\\n Sent 9 bytes 9 pkt (dropped $l, overlimits 0 requeues 0)\\n"\n' % here,
             "ethtool": 'case "$*$(readlink "%s")" in\n*lan0*after*) set -- 907 7;; *lan0*) set -- 0 0;; *) exit 1;; esac\n'
                        'printf "NIC statistics:\\n     tx_packets: 5\\n     gswip_rx_unicast: $((900 + $1))\\n     gswip_rx_broadcast: 100\\n"\n'
                        'printf "     gswip_tx_unicast: 0\\n     gswip_rx_tail_drop: $2\\n"\n' % here}
    os.makedirs(os.path.join(base, "bin"))
    for n, body in tools.items():
        with open(os.path.join(base, "bin", n), "w") as f:
            f.write("#!/bin/sh\n" + body)
        os.chmod(os.path.join(base, "bin", n), 0o755)

    def run(before, after):
        for old in ("n", "root"):
            if os.path.lexists(os.path.join(base, old)):
                os.remove(os.path.join(base, old))
        os.symlink(os.path.join(base, before), here)
        e = dict(os.environ, ROOT=here, FL_AFTER=os.path.join(base, after), **{t.upper(): os.path.join(base, "bin", t) for t in tools})
        return subprocess.run(shell + [os.path.join(HW, "frame_losses.sh"), "2", "a test"], env=e, capture_output=True, text=True)

    for args in (["0"], ["x"]):
        r = subprocess.run(shell + [os.path.join(HW, "frame_losses.sh")] + args, capture_output=True, text=True)
        check(r.returncode != 0 and "whole number" in r.stderr, "frame_losses: refuses %s seconds" % args[0])
    fl_root("before", False)
    fl_root("after", True)
    r = run("before", "after")
    want = ["== a test, 2 s ==", "  cpu2 did not follow (1500 frames may wait for it): refused 30", "  Linux, lan0: rx_dropped 23",
            "  Linux, phy1-ap0: rx_dropped 821", "  queueing discipline of phy1-ap0: dropped 11", "  output queue36 to the Wi-Fi: dropped 10",
            "  another output queue: dropped 3", "  packet driver: rx_no_memory 2",
            "  packet driver: no buffer to send, 3 times (tried again for a cable, lost for the Wi-Fi)", "  switch, inside, gswipl_p0: tx_drop 4",
            "  switch, socket of lan0: rx_tail_drop 7", "  in by lan0: socket, Linux 907 -> 900, missing 7",
            "  out by lan0: Linux, in and out of the queue, socket 50 -> 50 -> 50 -> 50, missing 0",
            "  out by lan1: Linux, in and out of the queue, socket 860 -> 860 -> 860 -> 857, missing 3",
            "  out by the Wi-Fi: Linux, in and out of the queue 140 -> 130 -> 130, missing 10",
            "short_path: 800 frames lent, 790 sent as they were, 60 copied because 1024 were out already (not lost)"]
    missing = [w for w in want if w not in r.stdout.split("\n")]
    check(r.returncode == 0 and not r.stderr and not missing, "frame_losses: each loss in its place %s" % (missing or ""))
    if missing or r.stderr:
        print(r.stdout + r.stderr)
    listed = r.stdout.split("Lost, place by place:")[1].split("Frames, from")[0].strip().split("\n")
    check(len(listed) == 10, "frame_losses: and nothing else is called a loss (%d lines)" % len(listed))
    check("cpu2 700" in r.stdout and "lent 1024" in r.stdout, "frame_losses: what waited at most")
    check("Busiest second of each CPU: cpu0 20 %, cpu1 20 %, cpu2 97 %\n" in r.stdout, "frame_losses: the busiest second")
    r = run("before", "before")
    check("Lost, place by place:\n  nothing\n" in r.stdout, "frame_losses: nothing lost, and it says so")
    uncounted = "  out by lan0: Linux, in and out of the queue 50 -> 50 -> 50, missing 0 (this image does not count what leaves by the socket)\n"
    fl_root("14", False, socket=False)
    fl_root("14-after", True, socket=False)
    r = run("14", "14-after")
    check(uncounted in r.stdout and "860 -> 860 -> 860 -> 857, missing 3\n" in r.stdout, "frame_losses: image 14, nothing is called lost behind lan0")
    fl_root("old", False, losses=False)
    fl_root("old-after", True, losses=False)
    r = run("old", "old-after")
    check(uncounted in r.stdout, "frame_losses: image 13 the same")
    check("in by lan0: socket, Linux 907 -> 900, missing 7" in r.stdout and "switch, socket of lan0: rx_tail_drop 7" in r.stdout and
          "in by lan1: not readable" in r.stdout and "patch 0015" in r.stdout, "frame_losses: an image without the file losses, with ethtool")
    shutil.rmtree(os.path.join(base, "old", "sys/bus"))
    r = run("old", "old")
    check(r.returncode == 0 and not r.stderr and "does not show the counters of the packet driver" in r.stdout, "frame_losses: an image without our patches")
    check(not re.search(r"([0-9a-f]{2}:){5}", r.stdout), "frame_losses: no address in the report")


fl_checks()

# ---- the tools of docs/guides/I29_TRIALS.md: a false i29, whose clock is moved by a false "sleep"
def tt_write(root, files):
    for n, v in files.items():
        p = os.path.join(root, n)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(v)


def tt_tool(d, name, body):
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "w") as f:
        f.write("#!/bin/sh\n" + body + "\n")
    os.chmod(os.path.join(d, name), 0o755)


WIFI_FILES = ("ap_ram_gen6b_wrx_600b_real_phy tx_sender_gen6b host_interface_gen6b host_interface_gen6b_dc_mode0 rx_handler_gen6b "
              "ProgModel_gen6b_Common ProgModel_gen6b_Ant_Tx ProgModel_gen6b_Ant_Rx PSD").split()


def tt_first_checks():
    base = os.path.join(tmp, "tt", "first")
    root, tools = os.path.join(base, "root"), os.path.join(base, "bin")
    dp, sw = "sys/bus/platform/drivers/grx500-datapath/1/", "sys/bus/platform/drivers/grx500-dsa/2/"
    par = "sys/module/wave600_wifi/parameters/"
    files = {"proc/uptime": "4000.10 1.0\n", "proc/version": "Linux version 6.12.112 (x)\n", "proc/mounts": "/dev/mtdblock6 /overlay jffs2 rw 0 0\n",
             "proc/meminfo": "MemAvailable:   22528 kB\n", "overlay/upper/etc/config/network": "", "tmp/i29-thermal.state": "normal\n",
             "sys/class/hwmon/hwmon0/name": "grx500\n", "sys/class/hwmon/hwmon0/temp1_input": "66000\n", "usr/sbin/i29-net-watch": "",
             "proc/sys/kernel/softlockup_panic": "1\n", "proc/sys/kernel/hardlockup_panic": "1\n",
             "sys/class/thermal/thermal_zone0/trip_point_0_type": "critical\n", "sys/class/thermal/thermal_zone0/trip_point_0_temp": "125000\n",
             "sys/class/net/eth0/queues/rx-0/rps_cpus": "2\n", dp + "status": "", dp + "short_path": "level=0 lent=0 loans=0 refused=0 resent=0\n",
             dp + "rx_spread": "cpus=0\n", dp + "shortcut": "mode=0 ways=0 open=0 frames=0 asked=0 changes=7\n", sw + "right_auto": "state=off known=3 written=0\n", par + "dc_mcast_to_ucast": "Y\n",
             par + "interferer_detect": "Y\n", par + "dc_mcast_fair": "N\n", par + "dc_mcast_copies": "0\n", par + "stats_period": "0\n",
             "tmp/i29_health.alert": "0\n"}
    for i in ("lan0", "lan1"):
        n = "sys/class/net/%s/" % i
        files.update({n + "carrier": "1\n", n + "speed": "1000\n", n + "duplex": "full\n", n + "statistics/rx_errors": "0\n",
                      n + "statistics/tx_errors": "0\n", n + "carrier_down_count": "3\n", n + "queues/rx-0/rps_cpus": "c\n"})
    for i in ("phy0-ap0", "phy1-ap0"):
        files["sys/class/net/%s/statistics/rx_packets" % i] = "100\n"
    for f in WIFI_FILES:
        files["lib/firmware/%s.bin" % f] = files["rom/lib/firmware/%s.bin" % f] = "x"
    for s in "i29prod i29-thermal uhttpd rpcd dropbear cron i29-mqttd".split():
        files["etc/init.d/" + s] = "#!/bin/sh\nexit 0\n"
    tt_tool(tools, "i29-state", 'cat "$ROOT/state" 2>/dev/null || echo "next boot: main system, 0 attempt(s) not confirmed"')
    tt_tool(tools, "df", 'printf "Filesystem 1M-blocks Used Available Use%% Mounted\\n/dev/mtdblock6 6 2 4 33%% /overlay\\n"')
    tt_tool(tools, "dmesg", 'cat "$ROOT/log" 2>/dev/null')
    tt_tool(tools, "ethtool", 'printf "Pause parameters for lan0:\\nAutonegotiate:\\ton\\nRX:\\t\\toff\\nTX:\\t\\toff\\nRX negotiated: %s\\nTX negotiated: off\\n" "$(cat "$ROOT/pause" 2>/dev/null || echo off)"')
    tt_tool(tools, "pidof", 'echo 1234')
    tt_tool(tools, "uclient-fetch", '[ -e "$ROOT/nopage" ] || echo "<title>i29 Pro</title>"')
    tt_tool(tools, "iw", 'case $3 in info) [ "$2" = "$(cat "$ROOT/silent" 2>/dev/null)" ] || printf "Interface %s\\n\\tssid Secret Name\\n\\ttype AP\\n\\tchannel 36 (5180 MHz), width: 80 MHz, center1: 5210 MHz\\n\\ttxpower 23.00 dBm\\n" "$2" ;;\n'
            '*) printf "Station 58:d9:d5:00:00:01 (on %s)\\nStation 58:d9:d5:00:00:02 (on %s)\\n" "$2" "$2" ;; esac')
    tt_tool(tools, "wait", 'for i in phy0-ap0 phy1-ap0; do [ "$i" = "$(cat "$ROOT/deaf" 2>/dev/null)" ] || echo 200 > "$ROOT/sys/class/net/$i/statistics/rx_packets"; done')

    def run(change=None, gone=()):
        shutil.rmtree(root, ignore_errors=True)
        tt_write(root, dict(files, **(change or {})))
        for n in gone:
            p = os.path.join(root, n)
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        for s in os.listdir(os.path.join(root, "etc/init.d")):
            os.chmod(os.path.join(root, "etc/init.d", s), 0o755)
        e = dict(os.environ, ROOT=root, SLEEP=os.path.join(tools, "wait"), PATH=tools + ":" + os.environ["PATH"])
        r = subprocess.run(shell + [os.path.join(HW, "first_checks.sh")], env=e, capture_output=True, text=True)
        return r, [l for l in r.stdout.split("\n") if l.startswith("FAIL")]

    r, bad = run()
    check(r.returncode == 0 and not bad and not r.stderr and r.stdout.endswith("== 0 failure(s)\n"), "first_checks: a healthy i29 %s" % (bad or r.stderr[:200]))
    check("2 clients" in r.stdout and "4 MB free" in r.stdout and "link lost 3 times" in r.stdout and "TAKE CARE" not in r.stdout, "first_checks: what a person judges")
    check(not re.search(r"([0-9a-f]{2}:){5}|Secret", r.stdout), "first_checks: no address and no network name")
    r, bad = run({}, ["usr/sbin/i29-net-watch", "rom", par + "dc_mcast_fair", par + "dc_mcast_copies", par + "stats_period",
                      "proc/sys/kernel/softlockup_panic", "sys/class/thermal"])
    check(r.returncode == 0 and not bad and "image 13 or older" in r.stdout and "TAKE CARE" in r.stdout and r.stdout.count("not in this image") == 5,
          "first_checks: image 13, whose Wi-Fi files are in /overlay %s" % (bad or ""))
    r, bad = run({"proc/uptime": "60.0 1.0\n", "state": "next boot: main system, 1 attempt(s) not confirmed\n"})
    check(not bad and "ask again" in r.stdout, "first_checks: a start not confirmed yet is not a failure")
    r, bad = run({"state": "next boot: rescue system\n", "overlay/upper/usr/sbin/x": "", "log": "[  5.0] wave600: APP_FATAL core=0\n[  6.0] WARNING: CPU: 1\n[  7.0] rcu: INFO: rcu_sched self-detected stall\n",
                  "proc/sys/kernel/hardlockup_panic": "0\n", "sys/class/net/lan1/speed": "100\n", "sys/class/net/lan0/statistics/rx_errors": "9\n",
                  "pause": "on", "silent": "phy0-ap0", "deaf": "phy1-ap0", "sys/class/net/lan0/queues/rx-0/rps_cpus": "e\n", dp + "short_path": "level=3 lent=1\n", dp + "shortcut": "mode=2 ways=2 open=2\n",
                  par + "interferer_detect": "N\n", "etc/i29_net_stall.txt": "x\n", "etc/init.d/i29prod": "#!/bin/sh\n[ $1 = enabled ]\n", "nopage": "", "tmp/i29_health.alert": "1\n"},
                 ["lib/firmware/PSD.bin", "proc/mounts", "etc/init.d/i29-mqttd"])
    want = ["boot guard: next boot: rescue", "/overlay is not mounted", "files in /overlay in place of those of the image: usr/sbin/x", "Wi-Fi files of the i29: 8, expected 9",
            "crashes of the Wi-Fi firmware: 1", "kernel warnings: 1", "kernel faults: 1", "a stuck processor restarts the i29: 1 0", "lan1: 100 full", "lan0, damaged frames: 9",
            "lan0 obeys pause frames: on", "lan1 obeys pause frames: on", "2.4 GHz: not on the air", "5 GHz: 2 clients and not one frame", "CPUs that receive (eth0 lan0 lan1): 2 e c",
            "short_path: 3", "shortcut: 2", "interferer_detect: N", "a network stop was kept", "i29prod does not run", "i29-mqttd: not in the image", "/pro/ does not answer", "health alert: 1"]
    lost = [w for w in want if not any(w in b for b in bad)]
    check(r.returncode == 1 and not lost and len(bad) == len(want) and "== %d failure(s)" % len(want) in r.stdout,
          "first_checks: each of %d faults is named, and nothing else %s" % (len(want), lost or [b for b in bad if not any(w in b for w in want)]))
    r, bad = run({sw + "right_auto": "state=on known=12 written=12\n", par + "stats_period": "2\n", par + "dc_mcast_copies": "60\n", par + "tx_frames": "0\n",
                  "etc/init.d/i29-net-tune": "#!/bin/sh\nexit 0\n"})
    check(r.returncode == 0 and not bad and "right_auto: on (i29-net-tune)" in r.stdout and "stats_period: 2" in r.stdout and "dc_mcast_copies: 60" in r.stdout and "tx_frames: 0" in r.stdout,
          "first_checks: image 17 with i29-net-tune enabled %s" % (bad or r.stdout[-200:]))
    r, bad = run({sw + "right_auto": "state=off known=0 written=0\n", par + "stats_period": "0\n", par + "dc_mcast_copies": "60\n", par + "tx_frames": "32\n",
                  "etc/init.d/i29-net-tune": "#!/bin/sh\nexit 0\n", "etc/i29pro_net_tune.conf": "right_auto=off\nstats_period=0\n"})
    check(r.returncode == 1 and len(bad) == 1 and "tx_frames: 32, expected 0" in bad[0],
          "first_checks: overrides respected and tx_frames>0 flagged %s" % bad)
    r, bad = run({sw + "right_auto": "state=on known=12 written=12\n", par + "stats_period": "2\n", par + "dc_mcast_copies": "60\n", par + "tx_frames": "2048\n",
                  "etc/init.d/i29-net-tune": "#!/bin/sh\nexit 0\n", "etc/modules.conf": "options wave600_wifi tx_frames=2048\n"})
    check(r.returncode == 0 and not bad and "tx_frames: 2048" in r.stdout,
          "first_checks: image 18.2 tx_frames=2048 default accepted %s" % (bad or r.stdout[-200:]))
    r, bad = run({"tmp/i29-thermal.native": "1\n", "etc/init.d/i29-thermal": "#!/bin/sh\n[ $1 = enabled ]\n"})
    check(r.returncode == 0 and not bad and "PASS  i29-thermal runs (in i29prod)" in r.stdout,
          "first_checks: native thermal guard accepted when i29prod runs %s" % (bad or r.stdout[-200:]))
    r, bad = run({"etc/init.d/i29-thermal": "#!/bin/sh\n[ $1 = enabled ]\n"})
    check(r.returncode == 1 and len(bad) == 1 and "i29-thermal does not run" in bad[0],
          "first_checks: stopped i29-thermal flagged without native marker %s" % bad)
    r, bad = run({"tmp/i29-thermal.native": "1\n", "etc/init.d/i29-thermal": "#!/bin/sh\n[ $1 = enabled ]\n",
                  "etc/init.d/i29prod": "#!/bin/sh\n[ $1 = enabled ]\n"})
    check(r.returncode == 1 and any("i29-thermal native mode, but i29prod does not run" in b for b in bad),
          "first_checks: native thermal guard flagged when i29prod stopped %s" % bad)


def tt_run_log():
    base = os.path.join(tmp, "tt", "log")
    root, tools = os.path.join(base, "root"), os.path.join(base, "bin")
    dp = "sys/bus/platform/drivers/grx500-datapath/1/"
    tt_write(root, {"proc/uptime": "1000.50 1.0\n", "proc/meminfo": "MemAvailable:   20480 kB\n", "n": "0", dp + "queues": "all waiting=7 dropped=1,2,0,0\n",
                    dp + "switches": "gswipl pieces=1024 used=30 frames=9\ngswipr pieces=512 used=40 frames=9\n",
                    "sys/class/hwmon/hwmon0/name": "grx500_therm\n", "sys/class/hwmon/hwmon0/temp1_input": "66400\n",
                    "sys/class/hwmon/hwmon1/name": "wave600\n", "sys/class/hwmon/hwmon1/temp1_input": "58000\n",
                    **{"sys/class/net/%s/%s" % (i, f): v for i in ("lan0", "lan1", "phy0-ap0", "phy1-ap0")
                       for f, v in (("carrier_down_count", "2\n"), ("statistics/rx_bytes", "5000000000\n"), ("statistics/tx_bytes", "7000000\n"))}})
    tt_tool(tools, "iw", 'echo "Station 58:d9:d5:00:00:01 (on $2)"')
    # An old crash that has left the log when a second one comes: counted once each
    tt_tool(tools, "dmesg", 'n=$(cat "$ROOT/n"); [ "$n" -gt 1 ] || echo "[  900.000001] wave600: APP_FATAL core=0"\n[ "$n" -lt 2 ] || echo "[ 1015.500000] wave600: APP_FATAL core=2"')
    tt_tool(tools, "wait", 'echo $(($(cat "$ROOT/n") + 1)) > "$ROOT/n"; awk -v s="$1" \'{ printf "%.2f 1.0\\n", $1 + s }\' "$ROOT/proc/uptime" > "$ROOT/t" && mv "$ROOT/t" "$ROOT/proc/uptime"')
    e = dict(os.environ, ROOT=root, SLEEP=os.path.join(tools, "wait"), PATH=tools + ":" + os.environ["PATH"])
    r = subprocess.run(shell + [os.path.join(HW, "run_log.sh"), "30", "10"], env=e, capture_output=True, text=True)
    lines = r.stdout.strip().split("\n")
    v = [dict(x.split("=", 1) for x in line.split()) for line in lines]
    check(r.returncode == 0 and not r.stderr and [x["up"] for x in v] == ["1000", "1010", "1020", "1030"] and [x["crash"] for x in v] == ["1", "1", "2", "2"],
          "run_log: a line at each step, each crash counted once %s" % r.stderr[:200])
    one = {"mem": "20.0", "cpu": "66", "chip": "58", "n24": "1", "n5": "1", "lan0_in": "5000", "w5_out": "7", "lan0_lost": "2", "waiting": "7", "dropped": "3", "left": "30", "right": "40", "stop": "0"}
    check(all(v[0].get(k) == x for k, x in one.items()), "run_log: the figures of a line %s" % {k: v[0].get(k) for k, x in one.items() if v[0].get(k) != x})
    check(not re.search(r"([0-9a-f]{2}:){5}", r.stdout), "run_log: no address")

    def summary(change):
        p = os.path.join(base, "run.txt")
        text = ""
        for n in range(40):
            line = {"up": 1000 + 300 * n, "time": "2026-12-24_%02d:%02d" % (n // 12, n % 12 * 5), "mem": 20.0, "cpu": 70, "chip": 58, "n24": 14, "n5": 3, "crash": 1, "fault": 0, "stop": 0,
                    "lan0_lost": 0, "lan1_lost": 0, "lan0_in": 100 * n, "lan0_out": 0, "lan1_in": 0, "lan1_out": 0, "w24_in": 0, "w24_out": 0, "w5_in": 0, "w5_out": 0,
                    "waiting": 3, "dropped": 9, "left": 5 + n % 3, "right": 6}
            line.update(change(n) or {})
            if "up" in line:
                text += " ".join("%s=%s" % x for x in line.items()) + "\n"
        with open(p, "w") as f:
            f.write(text)
        return subprocess.run(shell + [os.path.join(HW, "run_log.sh"), "summary", p], capture_output=True, text=True)

    r = summary(lambda n: {})
    check(r.returncode == 0 and r.stdout.count("PASS") == 5 and "3 h 15 min" in r.stdout and "in and out: lan0 3.9" in r.stdout and "left 5 and 5, right 6 and 6" in r.stdout,
          "run_log summary: a good night\n%s" % (r.stdout if r.returncode else ""))
    r = summary(lambda n: {"crash": 1 + (n > 20), "fault": int(n > 5), "right": 6 + 4 * n, "stop": int(n == 39), "up": 1000 + 300 * n + (3000 if n > 9 else 0) if n < 30 else 300 * (n - 29)})
    want = ["restarted, seen at 2026-12-24_02:30", "nothing was read from 2026-12-24_00:45 to 2026-12-24_00:50", "1 crashes", "1 kernel warnings", "the network has stopped"]
    check(r.returncode == 1 and r.stdout.count("FAIL") == 5 and all(w in r.stdout for w in want), "run_log summary: a bad night %s" % [w for w in want if w not in r.stdout])
    r = summary(lambda n: {"right": 6 + 4 * n})
    check("right 6 and 114" in r.stdout, "run_log summary: a switch whose memory fills up")


def tt_recoveries():
    base = os.path.join(tmp, "tt", "rec")
    root, tools = os.path.join(base, "root"), os.path.join(base, "bin")
    trigger = os.path.join(root, "sys/bus/pci/devices/0000:01:00.0/recovery_trigger")
    # The chip needs 4 s, its clients come back after 9. "dead": it never ends; "deaf": 5 GHz stays empty; "warn": the kernel complains
    tt_tool(tools, "wait", 'awk -v s="$1" \'{ printf "%%.2f 1.0\\n", $1 + s }\' "$ROOT/proc/uptime" > "$ROOT/t" && mv "$ROOT/t" "$ROOT/proc/uptime"\n'
            'if [ -s "%s" ]; then cut -d" " -f1 "$ROOT/proc/uptime" > "$ROOT/asked"; : > "%s"; echo x >> "$ROOT/rounds"; echo 1 >> "$ROOT/lost"; fi' % (trigger, trigger))
    tt_tool(tools, "dmesg", 'echo "[    5.000000] wave600: === WAV654 HARDWARE FAULT RECOVERY COMPLETED SUCCESSFULLY ==="\n'
            '[ -s "$ROOT/asked" ] && [ ! -e "$ROOT/dead" ] && awk -v a="$(cat "$ROOT/asked")" -v w="$(cat "$ROOT/warn" 2>/dev/null)" \'$1 >= a + 3 {\n'
            '	if (w) print "[ " a + 1 ".000000] " w; print "[ " a + 3 ".000000] wave600: === WAV654 HARDWARE FAULT RECOVERY COMPLETED SUCCESSFULLY ===" }\' "$ROOT/proc/uptime"\nexit 0')
    tt_tool(tools, "iw", '[ "$3" != info ] || { echo "	channel 36 (5180 MHz)"; exit; }\n'
            '[ -s "$ROOT/asked" ] && awk -v a="$(cat "$ROOT/asked")" \'$1 < a + 9 { exit 1 }\' "$ROOT/proc/uptime" || [ ! -s "$ROOT/asked" ] || exit 0\n'
            '[ ! -s "$ROOT/asked" ] || [ ! -e "$ROOT/deaf" ] || [ "$2" != phy1-ap0 ] || exit 0\necho "Station 58:d9:d5:00:00:01 (on $2)"; echo "Station 58:d9:d5:00:00:02 (on $2)"')
    tt_tool(tools, "wifi", 'echo "$*" >> "$ROOT/reloads"')

    def run(*args, **more):
        shutil.rmtree(root, ignore_errors=True)
        tt_write(root, dict({"proc/uptime": "1000.00 1.0\n", "proc/meminfo": "MemAvailable:   20480 kB\n", trigger[len(root) + 1:]: "",
                             "sys/bus/platform/drivers/grx500-datapath/1/cpu_cost": "on=0 elapsed_ms=0 cycles_per_us=400 free_standard=9202 free_jumbo=1023\n"}, **more))
        e = dict(os.environ, ROOT=root, SLEEP=os.path.join(tools, "wait"), PATH=tools + ":" + os.environ["PATH"])
        return subprocess.run(shell + [os.path.join(HW, "recoveries.sh")] + list(args), env=e, capture_output=True, text=True)

    r = run("3")
    check(r.returncode == 0 and "== end: 3 of 3 rounds" in r.stdout and r.stdout.count("clients 2 + 2 before, 2 + 2 after") == 3 and "buffers 9202 before, 9202 now" in r.stdout
          and not os.path.exists(os.path.join(root, "reloads")), "recoveries: three rounds, the clients come back\n%s" % (r.stdout + r.stderr if r.returncode else ""))
    r = run("2", "reload")
    check(r.returncode == 0 and open(os.path.join(root, "reloads")).read() == "reload\nreload\n", "recoveries: a Wi-Fi reload in the middle of each one")
    r = run("2", dead="1")
    check(r.returncode == 1 and "FAULT  round 1: not finished after 60 s" in r.stdout and "== end: 0 of 2" in r.stdout, "recoveries: one that never ends stops the trial")
    r = run("9", deaf="1")
    check(r.returncode == 1 and "FAULT  round 4: a band has had no device for three rounds" in r.stdout, "recoveries: a band that stays empty stops the trial")
    r = run("2", warn="WARNING: CPU: 1 station 58:d9:d5:00:00:07 lost")
    check(r.returncode == 1 and "the kernel complains" in r.stdout and "58:d9:d5:xx:xx:xx lost" in r.stdout and "00:07" not in r.stdout, "recoveries: a kernel warning stops it, the address is hidden")
    r = subprocess.run(shell + [os.path.join(HW, "recoveries.sh"), "0"], capture_output=True, text=True)
    check(r.returncode == 2 and "above 0" in r.stderr, "recoveries: refuses 0 rounds")
    r = subprocess.run(shell + [os.path.join(HW, "recoveries.sh"), "1"], env=dict(os.environ, ROOT=base), capture_output=True, text=True)
    check(r.returncode == 1 and "does not run" in r.stderr, "recoveries: says when the driver is not there")


def tt_cold_boots():
    base = os.path.join(tmp, "tt", "cold")
    tools = os.path.join(base, "bin")
    # Three starts: SSH is back at the third try, the guard is told at the second reading. "why" gives the reason of each start
    tt_tool(tools, "ssh", 'cd "$COLD" || exit 1; b=$(cat boot); t=$(($(cat tries) + 1)); echo $t > tries; last=""; for a in "$@"; do last=$a; done; echo "$*" >> asked\n'
            '[ "$b" = 0 ] || [ $t -gt 2 ] || exit 255\ncase $last in *i29-state*) ;; *) echo "id-$b"; exit ;; esac\n'
            'echo "id-$b"; echo 95; set -- $(cat why); shift $((b - 1)); echo "$1"\n[ $t -gt 4 ] && echo "next boot: main system, 0 attempt(s) not confirmed" || echo "next boot: main system, 1 attempt(s) not confirmed"\necho 1; echo 1; echo 0')
    tt_tool(tools, "cutter", 'cd "$COLD" && echo $(($(cat boot) + 1)) > boot && echo 0 > tries')

    def run(why):
        tt_write(base, {"boot": "0", "tries": "0", "why": why, "asked": ""})
        e = dict(os.environ, COLD=base, CUT=os.path.join(tools, "cutter"), SLEEP="true", PATH=tools + ":" + os.environ["PATH"], I29_TARGET="root@fake", I29_KEY="/k")
        return subprocess.run(shell + [os.path.join(HW, "cold_boots.sh"), "3"], env=e, capture_output=True, text=True)

    r = run("normal normal normal")
    check(r.returncode == 0 and r.stdout.count("PASS") == 3 and "== 3 of 3 cold starts are good" in r.stdout and "-i /k -o IdentitiesOnly=yes root@fake" in open(os.path.join(base, "asked")).read(),
          "cold_boots: three good starts\n%s" % (r.stdout + r.stderr if r.returncode else ""))
    r = run("normal fails normal")
    check(r.returncode == 1 and '2/3 FAIL started as "fails"' in r.stdout and "== 2 of 3" in r.stdout, "cold_boots: a start that the guard had to repair is not a good one")
    r = subprocess.run(shell + [os.path.join(HW, "cold_boots.sh"), "x"], capture_output=True, text=True)
    check(r.returncode == 2, "cold_boots: refuses a number that is not one")


for tt in (tt_first_checks, tt_run_log, tt_recoveries, tt_cold_boots):
    tt()

# ---- net_bench.sh: a false driver. lan1 receives 400 Mb/s in 40,000 frames per second, cpu0 is 80 % busy (60 % with prefetch)
NB = ([sh, "sh"] if sh else ["sh"]) + [os.path.join(HW, "net_bench.sh")]
NB_SWITCHES = {"module/grx500_datapath/parameters/rx_prefetch": "N", "module/grx500_datapath/parameters/tx_short_sync": "Y",
               "class/net/eth0/threaded": "0", "bus/platform/drivers/grx500-datapath/x/rx_csum": "mode=0 good=0",
               "bus/platform/drivers/grx500-datapath/x/queues":
               "queue=20 to=ep5 limit=32 waiting=0 in=0 out=0 dropped=0,0,0,0 port_dropped=0,0,0,0",
               "bus/platform/drivers/grx500-datapath/x/short_path": "level=0 lent=0 loans=0 refused=0 resent=0",
               "bus/platform/drivers/grx500-datapath/x/rx_spread": "cpus=0\ncpu1 frames=5 waiting=0 dropped=0",
               "bus/platform/drivers/grx500-datapath/x/shortcut": "mode=0 ways=0 open=0 frames=0 asked=0 changes=7",
               "class/net/lan0/queues/rx-0/rps_cpus": "e", "class/net/lan1/queues/rx-0/rps_cpus": "e",
               "tc": "qdisc fq_codel 0: root refcnt 2", "module/grx500_datapath/parameters/copy_prepare": "0"}


def nb_put(root, name, text):
    path = os.path.join(root, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w") as out:
        out.write(text + "\n")
    os.replace(path + ".new", path)


def nb_get(root, name):
    with open(os.path.join(root, "sys", name)) as src:
        return src.read().strip()


# The false driver's clock goes on only when the script sleeps, by that much: a busy computer changes no figure.
# "left" is set in the script's watcher alone, which must not move the clock.
NB_CLOCK = """sleep() {
    if [ -n "${left:-}" ]; then command sleep "$1"; return; fi
    echo "$1" > "$I29_BENCH_ROOT/ask.new" && mv "$I29_BENCH_ROOT/ask.new" "$I29_BENCH_ROOT/ask"
    while [ -e "$I29_BENCH_ROOT/ask" ]; do command sleep 0.02; done
}
script=$1; shift; . "$script"
"""


def nb_tick(root, stop):
    t, busy, last, ask = 0.0, 0.0, 0.0, os.path.join(root, "ask")
    while not stop.is_set():
        if t and not os.path.exists(ask):
            time.sleep(0.005)
            continue
        t += float(open(ask).read()) if t else 1
        busy, last = busy + (t - last) * (60 if nb_get(root, "module/grx500_datapath/parameters/rx_prefetch") == "Y" else 80), t
        nb_put(root, "proc/uptime", "%.2f 1.00" % (1000 + t))
        nb_put(root, "proc/stat", "cpu 0 0 0 0\n" + "\n".join(
            "cpu%d 0 0 0 %d 0 0 %d 0" % (c, t * 100 - b, b) for c, b in enumerate((busy, t * 20, 0, 0))))
        nb_put(root, "proc/net/softnet_stat", "%08x 00000000 %08x 0" % (int(t * 40000), int(t * 50)))
        for dev, sign in (("lan1", "rx"), ("lan0", "tx")):
            for item, rate in (("bytes", 50e6), ("packets", 40000), ("dropped", 0)):
                for way in ("rx", "tx"):
                    nb_put(root, "sys/class/net/%s/statistics/%s_%s" % (dev, way, item), "%d" % (t * rate if way == sign else 0))
        drv = "sys/bus/platform/drivers/grx500-datapath/x/"
        nb_put(root, drv + "queues", "queue=20 to=ep5 limit=32 waiting=0 in=0 out=0 dropped=%d,0,0,0 port_dropped=0,%d,0,0\n"
               "all waiting=0 dropped=0,0,0,0\ncpu sent=0 no_buffer=%d received=0,%d,0,0" % (t * 200, t * 100, t * 40, t * 40000))
        nb_put(root, drv + "rx_spread", "cpus=0\ncpu0 frames=0 waiting=0 dropped=0\ncpu1 frames=%d waiting=0 dropped=%d" % (t * 9000, t * 70))
        nb_put(root, drv + "cpu_cost", "on=1\ncpu0 rx_copy frames=300 busy_ms=3 ns_per_frame=9000\n"
               "cpu1 rx_copy frames=100 busy_ms=1 ns_per_frame=5000")
        if os.path.exists(ask):
            os.unlink(ask)


# tc as iproute2 behaves: "del" puts the default back, and fails if it is there already
NB_TC = """#!/bin/sh
f=$I29_BENCH_ROOT/sys/tc
case $2 in
show) cat $f ;;
replace) echo "qdisc noqueue 8001: root refcnt 2" > $f ;;
del) if grep -q " 0: " $f; then echo "Error: Cannot delete qdisc with handle of zero." >&2; exit 2; fi; echo "qdisc fq_codel 0: root refcnt 2" > $f ;;
esac
"""


def nb_root(name):
    root = os.path.join(tmp, name)
    nb_put(root, "bin/tc", NB_TC)
    os.chmod(os.path.join(root, "bin/tc"), 0o755)
    for k, v in NB_SWITCHES.items():
        nb_put(root, "sys/" + k, v)
    for k, v in (("proc/uptime", "5.00 1.00"), ("proc/stat", "\n".join("cpu%d 0 0 0 1 0 0 0 0" % c for c in range(4))), ("proc/net/softnet_stat", "0 0 0 0"),
                 ("sys/bus/platform/drivers/grx500-datapath/x/cpu_cost", "on=0")):
        nb_put(root, k, v)
    return root, dict(os.environ, I29_BENCH_ROOT=root, I29_BENCH_IF="lan0 lan1", I29_BENCH_OUT=os.path.join(root, "report"), I29_BENCH_TC=os.path.join(root, "bin/tc"))


def nb_state(root):
    return [nb_get(root, k) for k in NB_SWITCHES]


def nb_wait(cond, limit=15):
    end = time.monotonic() + limit
    while not cond() and time.monotonic() < end:
        time.sleep(0.05)
    return cond()


def nb_left():
    return {d for d in os.listdir("/tmp") if d.startswith("net_bench.")}


def nb_checks():
    before = nb_left()
    root, nbenv = nb_root("nb-run")
    stop = threading.Event()
    clock = threading.Thread(target=nb_tick, args=(root, stop))
    clock.start()
    run = subprocess.Popen(NB[:-1] + ["-c", NB_CLOCK, "net_bench", NB[-1], "-t", "1", "-r", "2", "-c", "base prefetch"], env=nbenv, stderr=subprocess.PIPE, text=True)
    killed = []
    back = ["N", "Y", "0", "0", "20 32", "0", "0", "0", "e", "e", "qdisc fq_codel 0: root refcnt 2", "0"]
    # The switch of each case, and its value while the case runs
    cases = (("kill -9", "thread", 2, "1"), ("Ctrl-C", "light", 0, "Y"), ("kill -9", "queues", 4, "20 256"), ("kill -9", "resend", 5, "3"),
             ("Ctrl-C", "noqueue", 10, "qdisc noqueue 8001: root refcnt 2"), ("Ctrl-C", "spread", 6, "e"), ("kill -9", "resend+whole", 9, "0"),
             ("kill -9", "cut", 7, "1"), ("Ctrl-C", "cutall", 7, "2"),
             ("Ctrl-C", "prepare", 11, "1"), ("kill -9", "cut+prepareall", 11, "2"))
    for how, case, where, value in cases:
        kroot, kenv = nb_root("nb-" + case)
        p = subprocess.Popen(NB + ["-t", "60", "-c", case], env=kenv, stderr=subprocess.DEVNULL, start_new_session=True)
        killed.append((how, case, where, value, kroot, p))
    for how, case, where, value, kroot, p in killed:
        on = nb_wait(lambda: nb_state(kroot)[where] == value)
        os.kill(p.pid, signal.SIGKILL) if how == "kill -9" else os.killpg(p.pid, signal.SIGINT)
        p.wait()
        check(on and nb_wait(lambda: nb_state(kroot) == back), "net_bench: case %s on, then %s: every switch back (%s)" % (case, how, nb_state(kroot)))
    err = run.communicate()[1]
    stop.set()
    clock.join()
    report = open(nbenv["I29_BENCH_OUT"]).read() if run.returncode == 0 else ""
    rows = {r[0]: r for r in (l.split() for l in report.splitlines()) if r and r[0] in ("base", "prefetch")}
    check(set(rows) == {"base", "prefetch"} and "everything is back" in err, "net_bench: report written (%s)" % err.strip()[-80:])
    if rows:
        head = next(l for l in report.splitlines() if l.startswith("case ")).replace("Mb/s in", "in").split()
        val = {c: {k: float(x.split("+-")[0]) for k, x in zip(head[1:], r[1:])} for c, r in rows.items()}

        def near(got, want):
            return abs(got - want) <= want * 0.06 + 1
        b, q = val["base"], val["prefetch"]
        check(near(b["in"], 400) and near(b["out"], 400), "net_bench: 400 Mb/s in and out (%s, %s)" % (b["in"], b["out"]))
        check(near(b["cpu0"], 80) and near(b["cpu1"], 20) and b["cpu2"] == 0 and near(q["cpu0"], 60), "net_bench: load of each CPU")
        check(near(b["us0"], 20) and near(q["us0"], 15) and near(b["us"], 25), "net_bench: 20 us of cpu0 per frame, 15 with prefetch (%s, %s)" % (b["us0"], q["us0"]))
        check(b["rx_copy"] == 8000, "net_bench: cost of a stage weighted by the frames of each CPU (%s)" % b["rx_copy"])
        check(b["drop"] == 300 and b["no_buffer"] == 40 and b["squeeze"] == 50 and b["ring"] == 70,
              "net_bench: lost frames (%s, %s, %s, %s)" % (b["drop"], b["no_buffer"], b["squeeze"], b["ring"]))
        check("WARNING" not in report and nb_state(root)[:4] == ["N", "Y", "0", "0"], "net_bench: switches back after the run")
    for args, code, text in ((["-h"], 0, "iperf3 -c"), (["-c", "base nonsense"], 1, "unknown case: nonsense"), (["-c", "base resend+wrong"], 1, "unknown case: wrong"), (["-t", "0"], 1, "start at 1"),
                             (["-r", "x"], 1, "take a number")):
        r = subprocess.run(NB + args, env=nbenv, capture_output=True, text=True)
        check(r.returncode == code and text in r.stdout + r.stderr, "net_bench %s: %s" % (" ".join(args), text))
    check(nb_wait(lambda: not nb_left() - before, 5), "net_bench: nothing left in /tmp")
    r = subprocess.run(NB, env=dict(nbenv, I29_BENCH_ROOT=os.path.join(tmp, "nb-none")), capture_output=True, text=True)
    check(r.returncode == 1 and "does not have the patches" in r.stderr, "net_bench: refuses an image without the patches")


# It mostly waits: it runs beside the tests below
nb_thread = threading.Thread(target=nb_checks)
nb_thread.start()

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
nb_thread.join()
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
