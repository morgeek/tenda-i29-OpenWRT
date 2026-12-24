#!/usr/bin/env python3
"""Offline tests of tools/hwtest/ (bench tests of 2026-12-19/20). No router, no serial port.

- uart_check.py verdicts on synthetic captures;
- the router-side shell snippets parse under a POSIX sh;
- link_check.sh / button_watch.sh `fetch` summaries, with a fake ssh that runs commands locally;
- an output folder inside a git repository is refused;
- net_bench.sh: figures of counters that rise at a known rate, and every switch put back, even after a kill -9;
- frame_losses.sh: names each place where a false i29 loses frames, with and without the file "losses";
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
def fl_root(name, second, losses=True):
    """The files as they are before (second=False) or after the interval"""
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
                                "gswipr_p15 in=%d out=%d rx_tail_drop=%d rx_pause=8\n" % (1000 + 907 * x, 2000 + 50 * x, 100 + 7 * x))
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
                        'printf "     gswip_tx_unicast: 20\\n     gswip_rx_tail_drop: $2\\n"\n' % here}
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
    fl_root("old", False, losses=False)
    fl_root("old-after", True, losses=False)
    r = run("old", "old-after")
    check("in by lan0: socket, Linux 907 -> 900, missing 7" in r.stdout and "switch, socket of lan0: rx_tail_drop 7" in r.stdout and
          "in by lan1: not readable" in r.stdout and "patch 0015" in r.stdout, "frame_losses: an image without the file losses, with ethtool")
    shutil.rmtree(os.path.join(base, "old", "sys/bus"))
    r = run("old", "old")
    check(r.returncode == 0 and not r.stderr and "does not show the counters of the packet driver" in r.stdout, "frame_losses: an image without our patches")
    check(not re.search(r"([0-9a-f]{2}:){5}", r.stdout), "frame_losses: no address in the report")


fl_checks()

# ---- net_bench.sh: a false driver. lan1 receives 400 Mb/s in 40,000 frames per second, cpu0 is 80 % busy (60 % with prefetch)
NB = ([sh, "sh"] if sh else ["sh"]) + [os.path.join(HW, "net_bench.sh")]
NB_SWITCHES = {"module/grx500_datapath/parameters/rx_prefetch": "N", "module/grx500_datapath/parameters/tx_short_sync": "Y",
               "class/net/eth0/threaded": "0", "bus/platform/drivers/grx500-datapath/x/rx_csum": "mode=0 good=0",
               "bus/platform/drivers/grx500-datapath/x/queues":
               "queue=20 to=ep5 limit=32 waiting=0 in=0 out=0 dropped=0,0,0,0 port_dropped=0,0,0,0",
               "bus/platform/drivers/grx500-datapath/x/short_path": "level=0 lent=0 loans=0 refused=0 resent=0",
               "bus/platform/drivers/grx500-datapath/x/rx_spread": "cpus=0\ncpu1 frames=5 waiting=0 dropped=0",
               "class/net/lan0/queues/rx-0/rps_cpus": "e", "class/net/lan1/queues/rx-0/rps_cpus": "e",
               "tc": "qdisc fq_codel 0: root refcnt 2"}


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
    back = ["N", "Y", "0", "0", "20 32", "0", "0", "e", "e", "qdisc fq_codel 0: root refcnt 2"]
    # The switch of each case, and its value while the case runs
    cases = (("kill -9", "thread", 2, "1"), ("Ctrl-C", "light", 0, "Y"), ("kill -9", "queues", 4, "20 256"), ("kill -9", "resend", 5, "3"),
             ("Ctrl-C", "noqueue", 9, "qdisc noqueue 8001: root refcnt 2"), ("Ctrl-C", "spread", 6, "e"), ("kill -9", "resend+whole", 8, "0"))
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
