#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""What one frame costs, from the counts of i29cache.c.  report.py OUT [OUT...] [--functions N]
One "frame" is a data frame carried from lan0 to lan1 with its share of ACKs (half of one) in the other direction.
The counts are exact for this simulation. The cycles are an estimate: the counts times the costs below.
report.py --check OUT [OUT...]: only says whether every frame arrived whole and every buffer came back."""
import bisect, re, sys

args = sys.argv[1:]
top = 0
if "--functions" in args:
    i = args.index("--functions"); top = int(args[i + 1]); del args[i:i + 2]
# Cycles of the i29's processor at 800 MHz: one instruction, a line found in L2, a line from the DRAM, a register read.
# Only the first two are usual figures for this family; the last two are assumptions (about 140 ns). See README.md.
INSN, L2, DRAM, READ, WRITE = 1.2, 20, 110, 110, 20
GROUPS = [  # first match wins
    ("registers (simulated)", r"^sim_(read|write)l$"),
    ("copies", r"^(__copy_user|memcpy|__memcpy|memmove|__rmemcpy|skb_copy_bits|grx500_rx_copy|memset|__bzero|__memset)$"),
    ("checksum", r"csum|^__skb_gro_checksum|^skb_checksum"),
    ("memory", r"kmem|slab|kfree|kmalloc|^free_|skb_free|__alloc_skb|skb_release|consume_skb|build_skb|alloc_skb|page_frag|^get_random|^___|^put_cpu|^get_partial"),
    ("DSA", r"^dsa_|_tag_(rcv|xmit)|gro_cell"),
    ("cache upkeep", r"dma|blast_|r4k_|cache_(wback|inv)|_cache|^bc_|sync_single"),
    ("driver", r"^grx500_"),
    ("bridge", r"^br_|^__br_|fdb|^nbp_|maybe_deliver|deliver_clone"),
    ("GRO, GSO", r"gro|gso|segment|^napi_|^__napi|inet_gso|tcp4_|validate_xmit|skb_mac_gso"),
    ("queues, sending", r"fq_codel|qdisc|sch_|dev_queue|dev_hard|xmit|netdev_|codel|tx_"),
    ("receiving", r"netif_receive|flow_dissect|eth_type|rx_handler|skb_|softirq|ktime|rps|process_backlog|enqueue"),
]


class Fault(Exception):
    pass


def judge(out):
    """The figures of a run. Refuses one with a lost or damaged frame, a lost buffer or a cache fault."""
    try:
        console, faults = open(out + "/console").read(), open(out + "/counts.coherence").read().strip()
    except OSError as e:
        raise Fault("no result (%s)" % e.strerror)
    m = re.search(r"fwd: frames=(\d+) flows=(\d+) in=(\d+) data=(\d+) ack=(\d+) bad=(\d+) reads=(\d+) writes=(\d+) left=(\d+)", console)
    if not m:
        raise Fault("no result")
    r = dict(zip("frames flows in data ack bad reads writes left".split(), map(int, m.groups())))
    copies = 2 if re.search(r"fwd: \d+ .*flood", console) else 1     # the bridge sends each frame to two ports
    if r["bad"] or r["left"] or not r["data"] or r["data"] + r["ack"] != r["in"] * copies:
        raise Fault("frames lost or damaged: %s" % r)
    if "buffers lost=0," not in console or " 0 still lent" not in console:
        raise Fault("buffers were lost")
    if not faults.startswith("0 0 ") or " 4096 KB" not in faults:
        raise Fault("cache fault: " + faults)
    if re.search(r"BUG|WARNING|Oops", console):
        raise Fault("the kernel complained")
    m = re.search(r"slow client: (\d+) frames wait, (\d+) of them in buffers of the hardware, (\d+) copied", console)
    if m and re.search(r"path=[2-9]", console) and " up" not in console:      # fwd.c has checked that nothing else waits
        waiting, lent, refused = map(int, m.groups())
        if waiting < 1200 or not 1000 <= lent <= 1024 or refused < waiting - lent:
            raise Fault("slow client: %d frames wait, %d lent, %d refused" % (waiting, lent, refused))
    m = re.search(r"fwd: (\d+) frames of a port without an interface, (\d+) counted", console)
    if m and (m.group(1) == "0" or m.group(1) != m.group(2)):
        raise Fault("%s frames of a port without an interface, %s counted" % m.groups())
    if " filter" in console and "the bridge filters VLANs: 1" not in console:
        raise Fault("the bridge does not filter VLANs")
    m = re.search(r"fwd: (\d+ .*cut=[12].*)", console)
    if m:
        load, short = m.group(1), int(re.search(r"fwd: (\d+) of the \d+ frames took the shortcut", console).group(1))
        # Only between two cables, without a tag, and where nobody else has to see the frame. "slow": one client in two is on the Wi-Fi.
        # "filter": the bridge puts a tag on what goes to lan1, only the ACKs can take it
        want = 0 if re.search("wifi|flood|tap|peek|vlan", load) else r["in"] // 2 if " slow" in load else r["ack"] if " filter" in load else r["in"]
        if short != want:
            raise Fault("%d frames took the shortcut instead of %d" % (short, want))
        r["short"] = short
    r["first"] = tuple(map(int, re.search(r"fwd: first core reads=(\d+) writes=(\d+)", console).groups()))
    r["note"] = re.search(r"lent (\d+) times, 0 still lent, (\d+) sent as they were", console).groups()
    return r


def load(out):
    try:
        r = judge(out)
    except Fault as e:
        sys.exit("%s: %s" % (out, e))
    kernel, code = [], open(out + "/symbols").read().split("\n")
    for line in code:
        p = line.split()
        if len(p) == 3 and p[1] in "tTwW":
            kernel.append((int(p[0], 16) & 0xFFFFFFFF, p[2]))
    console = open(out + "/console").read()
    for a, n in re.findall(r"^SYM (\w+) [tT] (\S+)", console, re.M):
        kernel.append((int(a, 16) & 0xFFFFFFFF, n))
    names = {}      # several names for one address: the plainest one
    for a, n in kernel:
        names[a] = min(names.get(a, n), n, key=lambda s: (s != "memcpy", s.startswith("_"), len(s)))
    kernel = sorted(names.items())
    at = [k[0] for k in kernel]
    fn, core = {}, [[0] * 5, [0] * 5]
    for line in open(out + "/counts.1"):
        p = line.split()
        i = bisect.bisect_right(at, int(p[1], 16)) - 1
        name = re.sub(r"\.(isra|constprop|part|cold)\.\d+$|\.cold$", "", kernel[i][1])
        for k in range(5):
            core[int(p[8])][k] += int(p[2 + k]) * (not re.search(GROUPS[0][1], name))
        f = fn.setdefault({"__raw_copy_to_user": "memcpy", "__raw_copy_from_user": "memcpy"}.get(name, name), [0] * 7)     # one body for the three
        for k in range(5):
            f[k] += int(p[2 + k])
        f[5] += int(p[2]) if int(p[7], 16) >> 26 == 0x2F else 0     # cache instructions
        f[6] += int(p[2]) if int(p[7], 16) & 0xFC00003F == 0x0F else 0     # sync
    return r, fn, core


def group(name):
    return next((g for g, e in GROUPS if re.search(e, name)), "other")


def cycles(v):
    return v[0] * INSN + (v[1] - v[2] + v[3] - v[4]) * L2 + (v[2] + v[4]) * DRAM


if "--check" in args:
    bad = 0
    for o in [a for a in args if a != "--check"]:
        try:
            r = judge(o)
            print("ok   %s: %d frames, %d lent, %d sent as they were, %d by the shortcut" % ((o, r["in"]) + tuple(map(int, r["note"])) + (r.get("short", 0),)))
        except Fault as e:
            bad += 1
            print("FAIL %s: %s" % (o, e))
    sys.exit(bad != 0)

HEAD = "%-34s %7s %7s %7s %7s %7s %6s %5s %8s" % ("per data frame", "instr", "l1i", "l1i>dram", "l1d", "l1d>dram", "cache", "sync", "~cycles")
runs = [(o,) + load(o) for o in args]
totals = []
for out, r, fn, core in runs:
    n = r["data"]
    print("\n%s: %d data frames, %d ACKs, bursts of %d, %d flows" % (out, r["data"], r["ack"], r["frames"], r["flows"]))
    print(HEAD)
    sums = {}
    for name, v in fn.items():
        s = sums.setdefault(group(name), [0] * 7)
        for k in range(7):
            s[k] += v[k]
    line = lambda what, v: print("%-34s %7.0f %7.1f %8.1f %7.1f %8.1f %6.0f %5.1f %8.0f" % (what[:34], *[x / n for x in v], cycles(v) / n))
    sums.pop("registers (simulated)", None)     # on the i29 each one is a single access, added below
    for g, v in sorted(sums.items(), key=lambda x: -cycles(x[1])):
        line(g, v)
    regs = (r["reads"] * READ + r["writes"] * WRITE) / n
    print("%-34s %61s %8.0f" % ("registers: %.1f read, %.1f written" % (r["reads"] / n, r["writes"] / n), "", regs))
    total = [sum(v[k] for v in sums.values()) for k in range(7)]
    line("TOTAL without the registers", total)
    if core[1][0]:      # rx_spread: which core does what
        first = r["first"][0] * READ + r["first"][1] * WRITE
        print("%-34s %61s %8.0f" % ("of which the interrupted core", "", (cycles(core[0]) + first) / n))
        print("%-34s %61s %8.0f" % ("         the other one", "", cycles(core[1]) / n + regs - first / n))
    totals.append((out, [x / n for x in total], cycles(total) / n + regs))
    if top:
        print()
        for name, v in sorted(fn.items(), key=lambda x: -x[1][0])[:top]:
            line("  %s [%s]" % (name, group(name)), v)

print("\n%-22s %8s %10s %10s %10s %10s %8s" % ("", "instr", "l1i miss", "l1d miss", "from dram", "~cycles", ""))
for out, v, c in totals:
    print("%-22s %8.0f %10.1f %10.1f %10.1f %10.0f %+7.1f %%" % (out, v[0], v[1], v[3], v[2] + v[4], c, 100 * (c / totals[0][2] - 1)))
