#!/usr/bin/env python3
"""Many crashes of the firmware in a row, with clients: does the driver lose something each time?

Runs in the test kernel (run.sh, a mode with a third number: 1:1:100 is a hundred crashes). Arguments: gen6b, dc, how many.
Each time the networks have to come back, then every client, then a frame has to pass each way. At the end the memory, the
buffers and the DMA mappings must be what they were after the first five.
"""
import ast
import os
import re
import subprocess
import sys
import time

# The helpers of scenario.py, without its tests
WANTED = {"GEN6B", "DC", "DBG", "HOME", "GUEST", "IOT", "RSN", "failures", "HEAD", "OTHERS", "FIVE_AX", "BANDS", "NAMES"}
tree = ast.parse(open("/scenario.py").read())
tree.body = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef))
             or isinstance(node, ast.Assign) and {name.id for name in ast.walk(node.targets[0]) if isinstance(name, ast.Name)} <= WANTED]
FIVE = None
TIMES, PER_BAND, FIRST = int(sys.argv[3]), 8, 5
TX_FRAMES = int(sys.argv[4]) if len(sys.argv) > 4 else 2048
os.makedirs("/run/hostapd", exist_ok=True)
subprocess.run(f"insmod /wave600_mock.ko gen6b={sys.argv[1]} dc={sys.argv[2]} && ip link set wlan1 up", shell=True, check=True)
FIVE = open("/sys/class/net/wlan1/address").read().strip()
exec(compile(tree, "/scenario.py", "exec"))

stas = {radio: [f"02:aa:00:0{radio + 1}:02:{n:02x}" for n in range(PER_BAND)] for radio in BANDS}
DMA = "/sys/kernel/debug/dma-api/"


def number(path):
    return int(open(path).read().split()[0])


def memory():
    with open("/proc/meminfo") as fh:
        info = dict(re.findall(r"^(\w+):\s+(\d+)", fh.read(), re.M))
    return int(info["MemAvailable"]), int(info["SUnreclaim"])


def state():
    """What must not grow: the DMA mappings, the kernel's memory (kB), the frames of the driver.

    KASAN keeps what was freed for a while, up to a megabyte for each processor: shrink makes it let go, or it would count.
    """
    sh("echo 3 > /proc/sys/vm/drop_caches; for f in /sys/kernel/slab/*/shrink; do echo 1 > $f; done")
    if DC == "1":
        cmd("load 0")
        cmd("sent 9216")
    return {"mapped": number(DMA + "nr_total_entries") - number(DMA + "num_free_entries"), "slab": memory()[1], "available": memory()[0],
            "frames": number(DBG + "frames_free")}


def alive(radio):
    """A frame from a client of this band, and one to it."""
    name, sta = BANDS[radio][0], stas[radio][0]
    sid = sids[radio].get(sta)
    return sid is not None and receive(0, sid, sta, radio=radio) == [name] and len(send(name, sta)) == 1


print(f"=== {TIMES} crashes of the firmware, with {2 * PER_BAND} clients")
SWITCH = GEN6B == "1" and DC == "1"
if SWITCH:  # from the next start of the firmware
    set_param("tx_frames", TX_FRAMES)
    print(f"  tx_frames={TX_FRAMES}")
check(open(DMA + "disabled").read().strip() == "N" and not number(DMA + "error_count"), "the kernel follows the DMA mappings")
proc = start_hostapd(HEAD + OTHERS, FIVE_AX)
ears = Listen(("wlan0", "wlan1"))
bad, sids, first, begin = [], {}, None, time.time()
for nth in range(TIMES + 1):
    log()
    if nth:
        sh(f"dmesg -c >> /tmp/dmesg.all; echo '=== crash {nth}' > /dev/kmsg")
        if SWITCH:
            cmd(f"load {2000 + nth}")
            cmd(f"sent {nth * 5}")
        cmd("crash")
        back = wait_said("RECOVERY COMPLETED", 60)
        if back is None or not all(on_air(name) for name in (*NAMES, "wlan1")):
            bad.append((nth, "the networks do not come back", said()))
            break
    log()
    for radio in BANDS:
        lines = arrive_all(radio, stas[radio])
        sids[radio] = {sta: int(sid) for sid, sta in re.findall(rf"^STA_ADD {radio}\.0 sid=(\d+) (\S+) ", "\n".join(lines), re.M)}
        if listed(radio) != set(stas[radio]):
            bad.append((nth, f"radio {radio}: clients missing", sorted(set(stas[radio]) - listed(radio))))
        if not alive(radio):
            bad.append((nth, f"radio {radio}: a frame does not pass", log()))
    if nth == FIRST:
        first = state()
    if len(bad) > 3:
        break
last = state()
check(not bad and nth == TIMES and violations() == 0, f"{nth} times: the networks, the {2 * PER_BAND} clients and a frame each way ({time.time() - begin:.0f} s)", (violations(), bad))
check(first and last["mapped"] == first["mapped"], "as many DMA mappings as after the first five", (first, last))
check(first and last["frames"] == first["frames"], "as many free frames in the switch" + (", with 2000 in the chip at each crash" if SWITCH else ""), (first, last))
check(first and last["slab"] - first["slab"] < 2 * (TIMES - FIRST) + 300, "the kernel does not keep more memory", (first, last))
print(f"  after {FIRST}: {first}\n  after {nth}: {last}")
if SWITCH and not bad:
    # T257 regression check: provoke step 3 -EPROTO (-71, ret=0) on a ring slot holding an already-free buffer,
    # verify step 4 is skipped (no double-free), then verify a clean restart loses zero additional frames.
    _dev = os.path.dirname(sh("find /sys/devices -name recovery_trigger")[1].strip())
    def _lost_now():
        m = re.search(r"^tx_frames .* lost=(\d+)", open(_dev + "/dc_diag").read(), re.M)
        return int(m.group(1)) if m else -1
    lost_before = _lost_now()
    sh("dmesg -c >> /tmp/dmesg.all; echo '=== t257 pd_bad=5' > /dev/kmsg")
    knob("pd_bad", 5)
    cmd("load 1500")
    cmd("crash")
    t257_back = wait_said("RECOVERY COMPLETED", 60)
    t257_dmesg = sh("dmesg")[1]
    t257_tail = t257_dmesg[t257_dmesg.find("=== t257 pd_bad=5"):] if "=== t257 pd_bad=5" in t257_dmesg else t257_dmesg
    check(t257_back is not None and "rejected: addr=" in t257_tail and "ret=0" in t257_tail and "(-71)" in t257_tail and "step 4:" not in t257_tail,
          "T257: step 3 -71 (ret=0) skips step 4 and logs the rejected slot", t257_tail[-400:])
    knob("pd_bad", 0)
    lost_after_inj = _lost_now()
    sh("dmesg -c >> /tmp/dmesg.all; echo '=== t257 clean after -71' > /dev/kmsg")
    cmd("load 1500")
    cmd("crash")
    t257_clean = wait_said("RECOVERY COMPLETED", 60)
    lost_after_clean = _lost_now()
    check(t257_clean is not None and lost_before >= 0 and lost_after_inj > lost_before and lost_after_clean == lost_after_inj,
          "T257: clean restart after -71 loses no additional frames",
          (lost_before, lost_after_inj, lost_after_clean))
stop(proc)
rc, out = sh("rmmod wave600_mock")
check(rc == 0 and not number(DMA + "error_count"), "no mapping given back twice, or with another size", (rc, out, number(DMA + "error_count")))
left = [line for line in open(DMA + "dump").read().splitlines() if "wave600" in line]
check(not left, "none left without the driver", left[:5])
dmesg = sh("cat /tmp/dmesg.all; dmesg")[1]
bugs = [line for line in dmesg.splitlines() if re.search(r"BUG:|WARNING:|KASAN:|INFO: |Call Trace|Oops|ODEBUG|DMA-API", line) and "DMA-API: preallocated" not in line and "debugging enabled" not in line]
check(not bugs, "no kernel complaint", dmesg[max(0, dmesg.find(bugs[0]) - 300):][:900] if bugs else "")
for _ in range(2):
    sh("echo scan > /sys/kernel/debug/kmemleak")
    time.sleep(5)
leaks = open("/sys/kernel/debug/kmemleak").read()
check("wave600" not in leaks, "no memory leak", leaks)
print("SCENARIO " + ("FAILED: " + " | ".join(failures) if failures else "PASSED") + f" (gen6b={GEN6B} dc={DC}, {TIMES} crashes)")
