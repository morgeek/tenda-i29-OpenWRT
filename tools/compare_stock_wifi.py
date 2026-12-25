#!/usr/bin/env python3
"""How far did the Wi-Fi driver of Linux 6.12 get on the i29, compared with Tenda's stock system?

Usage (the report is made by research/kernel-6.12/files/usr/sbin/i29-report, run on the router):
    python3 -I tools/compare_stock_wifi.py REPORT.txt [--fixtures tests/fixtures/stock-wifi-2026-12-17]

What it does, offline, standard library only, nothing is written:
  1. Walks the steps of the stock start (docs/history/STOCK_WIFI_REFERENCE_2026-12-17.md section 1) through the kernel log
     of the report, for plan A (`wave600_wifi`) or plan B (MaxLinear's `mtlk`), seen from the log itself.
     The FIRST STEP NOT REACHED is printed first: that is where to look.
  2. Compares the PCIe links, payload sizes, BARs, MSI and the Wi-Fi interrupt counters with the stock ones.
Exit code: 0 every step reached, 1 a step is missing, 2 bad input (not a report, missing fixtures).
Plan A lines come from its console on the simulated chip (research/kernel-6.12/iwlwav/vm, 2026-12-18): the real
driver, but a chip that runs no firmware. Check them against the first log of the i29.
"""
import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_FIXTURES = os.path.join(ROOT, "tests", "fixtures", "stock-wifi-2026-12-17")

# ----------------------------------------------------------------------------------------------------------------
# The patterns. One row per step of the stock start. Each plan is a list of (regex, minimum number of matching
# lines); the step is reached when every regex matches at least that many lines of the kernel log.
#   "B" = plan B and the stock system: the log lines of the mtlk driver, taken from the stock log
#         tests/fixtures/stock-wifi-2026-12-17/dmesg-boot.txt (line numbers in the comments).
#   "A" = plan A: from the dev_info/dev_err strings of research/kernel-6.12/wave600-gen6b/00*.patch, and the two
#         lines the lead named ("releasing ARC CPUs", "ARC CPUs MIPS_CTL status"). Since 2026-12-18 they are the lines of its console on the simulated chip.
#   "opt" = plans for which the step is optional: that plan may not log it at all. Such a step that is not found
#         is shown as "not logged" and does not count as missing.
#   "pci" = the step is also reached when that PCI device is in the configuration-space dump of the report.
# ----------------------------------------------------------------------------------------------------------------
STEPS = [
    dict(id="phy", name="The two PCIe PHYs",
         B=[(r"PCIe slim phy\[0\] init success", 1), (r"PCIe slim phy\[1\] init success", 1)],  # dmesg 251-252
         A=[(r"PCIe slim phy\[0\] init success", 1), (r"PCIe slim phy\[1\] init success", 1)]),  # same kernel driver
    dict(id="link0", name="First PCIe link up (domain 0)", pci="0000:01:00.0",
         B=[(r"Root Complex Port 0 Init Done", 1)],  # dmesg 284
         A=[(r"Root Complex Port 0 Init Done", 1)]),
    dict(id="link1", name="Second PCIe link up (domain 1)", pci="0001:01:00.0",
         B=[(r"Root Complex Port 1 Init Done", 1)],  # dmesg 316
         A=[(r"Root Complex Port 1 Init Done", 1)]),
    dict(id="chip", name="Driver finds the chip (0x0910 rev A1, PCI 8086:09d0)",
         B=[(r"ChipID is:0x(?!0000)[0-9a-f]{4}", 1)],  # dmesg 581
         A=[(r"BAR0 mapped.*Chip ID: 0x(?!0000|ffff)[0-9a-fA-F]{4}", 1)]),  # patch 0001 line 1004
    dict(id="dual", name="DUAL PCI mode detected", opt="A",
         B=[(r"DUAL PCI mode is detected", 1)],  # dmesg 584
         A=[(r"wave600.*MSPS strap: \d+ \(DUAL PCI\)", 1)]),  # plan A console on the simulated chip (iwlwav/vm run-A, 2026-12-18)
    dict(id="cal", name="Calibration file read (cal_wlan0.bin)", opt="A",
         B=[(r"cal_file_type Operational|Request Firmware \('cal_wlan0\.bin'\)", 1)],  # dmesg 587-588
         A=[(r"wave600.*loaded factory calibration profile", 1)]),  # plan A console on the simulated chip (iwlwav/vm run-A, 2026-12-18)
    dict(id="psd", name="PSD.bin read", opt="A",
         B=[(r"PSDB Info: version", 1)],  # dmesg 645
         A=[(r"wave600.*PSDB: platform block at", 1)]),  # plan A console on the simulated chip (iwlwav/vm run-A, 2026-12-18)
    dict(id="irq", name="Legacy interrupt", opt="A",
         B=[(r"using legacy interrupt mode", 1)],  # dmesg 677
         A=[(r"wave600.*IRQ config: .*LEGACY_ENA=0x0*1\b", 1)]),  # plan A console on the simulated chip (iwlwav/vm run-A, 2026-12-18)
    dict(id="reset", name="CPU resets (MAC, LMAC0, LMAC1, UMAC)", opt="A",
         B=[(r"FW CPU reset is done", 1)],  # dmesg 682
         A=[(r"wave600.*performing hardware soft reset", 1)]),  # plan A console on the simulated chip (iwlwav/vm run-A, 2026-12-18)
    dict(id="fwcopy", name="Firmware files copied (ap_ram, tx_sender, host_interface, rx_handler)", opt="A",
         B=[(r"Request Firmware \('ap_ram", 1), (r"Request Firmware \('tx_sender", 1),
            (r"Request Firmware \('host_interface", 1), (r"Request Firmware \('rx_handler", 1)],  # dmesg 716-721
         A=[(r"wave600.*requesting firmware 'ap_ram", 1), (r"wave600.*requesting firmware 'tx_sender", 1),
            (r"wave600.*requesting firmware 'host_interface", 1), (r"wave600.*requesting firmware 'rx_handler", 1)]),  # plan A console on the simulated chip (iwlwav/vm run-A, 2026-12-18)
    dict(id="release", name="CPUs released (LMAC0, LMAC1, UMAC)",
         B=[(r"Release LMAC0", 1), (r"Release LMAC1", 1), (r"Release UMAC", 1)],  # dmesg 722-724
         A=[(r"releasing ARC CPUs|ARC CPUs MIPS_CTL status", 1)]),  # named by the lead
    dict(id="chi", name="Firmware answers (CHI magic)",
         B=[(r"CHI: sFifoQ: is=0x", 1)],  # dmesg 726
         A=[(r"CHI FIFO: Req=|CHI MAN: Req=|Mailbox IPC initialized on IRQ", 1)]),  # patch 0004 lines 268-281
    dict(id="wlan", name="wlan interfaces created (2 radios)",
         B=[(r"Registering mac80211 HW", 2)],  # dmesg 747, 757
         A=[(r"cfg80211 wiphy registered for Radio|Radio \d+: interface \S+ created", 2)]),  # patch 0002
    dict(id="progmodel", name="ProgModel sent, pre-calibration of both radios", opt="A",
         B=[(r"ProgModel: ProgModel_gen6b_Common\.bin version", 1),
            (r"Pre-calibration for RadioID 0 succeeded", 1), (r"Pre-calibration for RadioID 1 succeeded", 1)],  # 839-860
         A=[(r"wave600.*ProgModel '\S+Common\.bin' downloaded successfully", 1)]),  # plan A console on the simulated chip (iwlwav/vm run-A, 2026-12-18)
    dict(id="calib", name="Calibration of both radios", opt="A",
         B=[(r"(?<!Pre-)Calibration for RadioID 0 succeeded", 1), (r"(?<!Pre-)Calibration for RadioID 1 succeeded", 1)],  # 865, 872
         A=[(r"wave600.*RF Calibration completed successfully", 1)]),  # plan A console on the simulated chip (iwlwav/vm run-A, 2026-12-18)
    dict(id="aux", name="Second link opened as helper (AUX)", opt="A",
         B=[(r"PCI AUX Initialization finished", 1)],  # dmesg 879
         A=[(r"wave600.*AUX data endpoint parked", 1)]),  # plan A console on the simulated chip (iwlwav/vm run-A, 2026-12-18)
    dict(id="ap24", name="Access point started, 2.4 GHz",
         B=[(r"wlan0(\.\d+)?: start_ap", 1)],  # dmesg 1020, 1055
         A=[(r"Radio 0 (VAP \d+ )?start_ap|Radio 0 AP started", 1)]),  # patch 0002 lines 463, 618
    dict(id="ap5", name="Access point started, 5 GHz",
         B=[(r"wlan2(\.\d+)?: start_ap", 1)],  # dmesg 1081, 1114
         A=[(r"Radio 1 (VAP \d+ )?start_ap|Radio 1 AP started", 1)]),
]

# What tells the plan: lines of the kernel log.
PLAN_PATTERNS = {"B": re.compile(r"mtlk\w*\(|\[MTLKD\]|\bmtlk\b", re.I), "A": re.compile(r"wave600", re.I)}
WIFI_IRQ = re.compile(r"mtlk|wave600|wlan", re.I)
PCIE_IRQ = re.compile(r"pcie", re.I)
TS = re.compile(r"\[\s*(\d+\.\d+)\]")
SECTION = re.compile(r"^===== (.*?)\s*$")
SPEED = {1: "2.5", 2: "5", 3: "8", 4: "16"}


# ------------------------------------------------------------------------------------------------------ parsing
def split_sections(text):
    sec, name = {}, ""
    for line in text.splitlines():
        m = SECTION.match(line)
        if m:
            name = m.group(1)
            sec.setdefault(name, [])
        else:
            sec.setdefault(name, []).append(line)
    return sec


def log_lines(sections):
    """The kernel log of a report; without a "kernel log" section, any line that looks like one."""
    k = [ln for ln in sections.get("kernel log", []) if ln.strip()]
    if k:
        return k
    out = []
    for name, lines in sections.items():
        out += [ln for ln in lines if TS.match(ln) or " kernel: " in ln]
    return out


def timeof(line):
    m = TS.search(line)
    return float(m.group(1)) if m else None


def parse_hexdump(lines):
    """`hexdump -C` or `od -A x -t x1` rows (with "*" for repeated rows) to bytes."""
    buf, last, star = bytearray(), b"", False
    for ln in lines:
        if ln.strip() == "*":
            star = True
            continue
        m = re.match(r"^([0-9a-fA-F]{6,8})((?:\s+[0-9a-fA-F]{2})*)\s*(\|.*)?$", ln)
        if not m:
            continue
        off, data = int(m.group(1), 16), bytes(int(x, 16) for x in m.group(2).split())
        if star and last:
            while len(buf) < off:
                buf += last[:min(len(last), off - len(buf))]
        star = False
        if len(buf) < off:
            buf += bytes(off - len(buf))
        if data:
            buf[off:off + len(data)] = data
            last = data
    return bytes(buf)


def parse_pci(lines):
    """Layout of tests/fixtures/.../pci.txt (and of the PCI part of i29-report). Returns {bdf: dict}."""
    devs, cur, key, in_cfg, cfg = {}, None, None, False, []

    def close():
        if cur is not None and cfg:
            cur["config"] = parse_hexdump(cfg)
    for ln in lines:
        m = re.match(r"^##### /sys/bus/pci/devices/(\S+?)(/config)?\s*$", ln)
        if m:
            close()
            cfg, in_cfg = [], bool(m.group(2))
            cur = devs.setdefault(m.group(1), dict(resource=[], config=b""))
            key = None
            continue
        if cur is None:
            continue
        if in_cfg:
            if re.match(r"^([0-9a-fA-F]{6,8}\b|\*\s*$)", ln):
                cfg.append(ln)
                continue
            close()
            cur, in_cfg = None, False
            continue
        m = re.match(r"^(\w+):\s*$", ln)
        if m:
            key = m.group(1)
            continue
        v = ln.strip()
        if "/drivers/" in v:  # the fixture shows the readlink of "driver" without its label
            cur["driver"] = os.path.basename(v)
        elif key == "resource":
            r = re.match(r"^(0x[0-9a-fA-F]+) (0x[0-9a-fA-F]+) (0x[0-9a-fA-F]+)$", v)
            if r:
                cur["resource"].append(tuple(int(x, 16) for x in r.groups()))
        elif key and v and key not in cur:
            cur[key] = os.path.basename(v) if key == "driver" else v
    close()
    return devs


def hexint(s):
    try:
        return int(s, 16)
    except (TypeError, ValueError):
        return None


def decode_dev(d):
    """Vendor/device, link, payload, MSI, BARs from the configuration space (PCI Express capability)."""
    c = d.get("config", b"")
    o = dict(vendor=hexint(d.get("vendor")), device=hexint(d.get("device")), driver=d.get("driver"),
             enable=d.get("enable"), irq=d.get("irq"))
    if len(c) >= 0x40:
        o["command"] = c[4] | c[5] << 8
        if o["vendor"] is None:
            o["vendor"], o["device"] = c[0] | c[1] << 8, c[2] | c[3] << 8
        ptr, seen = c[0x34], 0
        while 0x40 <= ptr < len(c) - 2 and seen < 48:
            cid, nxt = c[ptr], c[ptr + 1]
            if cid == 0x05 and ptr + 3 < len(c):
                o["msi"] = bool((c[ptr + 2] | c[ptr + 3] << 8) & 1)
            if cid == 0x10 and ptr + 0x14 <= len(c):
                u16 = lambda a: c[ptr + a] | c[ptr + a + 1] << 8
                devctl, lnkcap, lnksta = u16(8), u16(0xC), u16(0x12)
                o["payload"], o["readreq"] = 128 << (devctl >> 5 & 7), 128 << (devctl >> 12 & 7)
                o["cap_link"] = (SPEED.get(lnkcap & 15, "?"), lnkcap >> 4 & 63)
                o["link"] = (SPEED.get(lnksta & 15, "?"), lnksta >> 4 & 63)
            ptr, seen = nxt, seen + 1
    o["bars"] = [(s, e - s + 1 if e >= s and (s or e) else 0, f) for s, e, f in d.get("resource", [])[:7]]
    return o


def parse_irqs(lines):
    """Blocks "## first" / "## N s later" -> [(seconds, {(irq, name): total})]."""
    blocks, cur = [], None
    for ln in lines:
        m = re.match(r"^## (first|(\d+) s later)\s*$", ln)
        if m:
            cur = (int(m.group(2) or 0), {})
            blocks.append(cur)
            continue
        if ln.startswith("#") or ln.startswith("====="):
            cur = None
            continue
        m = re.match(r"^\s*(\d+):\s+((?:\d+\s+)+)(.*)$", ln)
        if cur and m:
            rest = m.group(3).split()
            cur[1][(int(m.group(1)), rest[-1] if rest else "")] = sum(int(x) for x in m.group(2).split())
    return blocks


# ------------------------------------------------------------------------------------------------------- steps
def detect_plan(lines):
    n = {p: sum(1 for ln in lines if rx.search(ln)) for p, rx in PLAN_PATTERNS.items()}
    if not n["A"] and not n["B"]:
        return None
    return "A" if n["A"] > n["B"] else "B"


def eval_step(step, plan, lines, pci_devs):
    """-> (state, line index or None, evidence text). state: ok, miss, nolog."""
    pats, idx_last = step[plan], -1
    for rx, mn in pats:
        r = re.compile(rx)
        hits = [i for i, ln in enumerate(lines) if r.search(ln)]
        if len(hits) < mn:
            break
        idx_last = max(idx_last, hits[mn - 1])
    else:
        return "ok", idx_last, lines[idx_last].strip()
    dev = pci_devs.get(step.get("pci"))
    if dev and dev.get("vendor") == 0x8086:
        return "ok", None, "PCI device %s %04x:%04x is in the configuration-space dump" % (
            step["pci"], dev["vendor"], dev["device"])
    return ("nolog" if plan in step.get("opt", "") else "miss"), None, ""


def evaluate(lines, pci_devs, plan):
    return [eval_step(s, plan, lines, pci_devs) for s in STEPS]


def clip(s, n=110):
    s = re.sub(r"\s+", " ", s)
    return s if len(s) <= n else s[:n - 3] + "..."


# ------------------------------------------------------------------------------------------------ differences
def fmt_link(t):
    return "%s GT/s x%d" % t if t else "?"


def compare_pci(stock, ours):
    out = []
    for bdf in sorted(stock):
        s = decode_dev(stock[bdf])
        if bdf not in ours:
            out.append("DIFF %s: not in the report (stock has %04x:%04x)" % (bdf, s["vendor"] or 0, s["device"] or 0))
            continue
        o = decode_dev(ours[bdf])
        rows = []

        def cmp(label, a, b, fmt=str):
            if a != b:
                rows.append("DIFF %s: %s stock %s, here %s" % (bdf, label, fmt(a) if a is not None else "-",
                                                                fmt(b) if b is not None else "-"))
        cmp("vendor:device", (s["vendor"], s["device"]), (o["vendor"], o["device"]),
            lambda t: "%04x:%04x" % t if t[0] is not None else "-")
        if "link" in s:
            cmp("link in use", s["link"], o.get("link"), fmt_link)
            cmp("link possible", s["cap_link"], o.get("cap_link"), fmt_link)
            cmp("max payload (bytes)", s["payload"], o.get("payload"))
            cmp("max read request (bytes)", s["readreq"], o.get("readreq"))
        cmp("MSI", s.get("msi"), o.get("msi"), lambda v: "on" if v else "off")
        if "command" in s and "command" in o and (s["command"] & 6) != (o["command"] & 6):
            rows.append("DIFF %s: command register stock 0x%04x, here 0x%04x (memory 0x2, bus master 0x4)" % (
                bdf, s["command"], o["command"]))
        if s["driver"] and not o["driver"]:
            rows.append("DIFF %s: stock has the driver %s bound, here none" % (bdf, s["driver"]))
        elif s["driver"] and o["driver"] and s["driver"] != o["driver"]:
            rows.append("note %s: driver %s here, %s at stock (normal for plan A)" % (bdf, o["driver"], s["driver"]))
        for i, (sb, ob) in enumerate(zip(s["bars"], o["bars"])):
            if sb[1] != ob[1]:
                rows.append("DIFF %s: BAR %d size stock 0x%x, here 0x%x" % (bdf, i, sb[1], ob[1]))
            elif sb[1] and sb[0] != ob[0]:
                rows.append("note %s: BAR %d address stock 0x%x, here 0x%x (the memory map may differ)" % (
                    bdf, i, sb[0], ob[0]))
        out += rows or ["same   %s: %04x:%04x, %s, payload/read %s/%s, MSI %s, BARs the same" % (
            bdf, o["vendor"] or 0, o["device"] or 0, fmt_link(o.get("link")), o.get("payload", "-"),
            o.get("readreq", "-"), {True: "on", False: "off", None: "-"}[o.get("msi")])]
    return out


def compare_irqs(stock_blocks, our_blocks):
    out = []

    def rates(blocks, rx):
        if len(blocks) < 2:
            return None
        (t0, a), (t1, b) = blocks[0], blocks[-1]
        dt = max(t1 - t0, 1)
        return {k: (a.get(k, 0), v, (v - a.get(k, 0)) / dt) for k, v in b.items() if rx.search(k[1])}
    st = rates(stock_blocks, WIFI_IRQ) or {}
    for (irq, name), (a, b, r) in sorted(st.items()):
        out.append("stock: %s (IRQ line %d) %d -> %d, %.0f per second" % (name, irq, a, b, r))
    if len(our_blocks) < 2:
        return out + ["DIFF no two interrupt readings in the report (the PCI and Wi-Fi part is cut or old)"]
    ours = rates(our_blocks, WIFI_IRQ)
    if not ours:
        out.append("DIFF no Wi-Fi interrupt line (mtlk, wave600, wlan) in /proc/interrupts: the driver did not ask for its IRQ")
    for (irq, name), (a, b, r) in sorted(ours.items()):
        out.append("%s here: %s (IRQ line %d) %d -> %d, %.1f per second%s" % (
            "same  " if b > a else "DIFF ", name, irq, a, b, r,
            "" if b > a else "  NOT RISING: the chip is silent or the interrupt is not routed"))
    for (irq, name), (a, b, r) in sorted(rates(our_blocks, PCIE_IRQ).items()):
        if b > a:
            out.append("DIFF %s (IRQ line %d) rises %d -> %d; at stock the pcie_ir lines stay at 0" % (name, irq, a, b))
    return out


# --------------------------------------------------------------------------------------------------------- main
def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compare an i29-report of Linux 6.12 with the stock Wi-Fi start.")
    ap.add_argument("report")
    ap.add_argument("--fixtures", default=DEFAULT_FIXTURES)
    args = ap.parse_args(argv)
    try:
        text = read(args.report)
    except OSError as e:
        print("compare_stock_wifi: cannot read the report: %s" % e, file=sys.stderr)
        return 2
    sections = split_sections(text)
    if not any(name for name in sections):
        print("compare_stock_wifi: %s has no '===== section' line: it is not an i29-report" % args.report, file=sys.stderr)
        return 2
    try:
        stock_dmesg = read(os.path.join(args.fixtures, "dmesg-boot.txt")).splitlines()
        stock_pci = parse_pci(read(os.path.join(args.fixtures, "pci.txt")).splitlines())
        stock_irq = parse_irqs(read(os.path.join(args.fixtures, "interrupts.txt")).splitlines())
    except OSError as e:
        print("compare_stock_wifi: stock fixtures not readable: %s" % e, file=sys.stderr)
        return 2

    pci_lines = [ln for name, ls in sections.items() if name != "kernel log" for ln in ls]
    our_pci = parse_pci(pci_lines)
    lines = log_lines(sections)
    plan = detect_plan(lines)
    stock_res = evaluate(stock_dmesg, stock_pci, "B")
    res = evaluate(lines, our_pci, plan or "B")

    names = {"A": "plan A (wave600_wifi)", "B": "plan B (mtlk, like the stock driver)"}
    print("Report: %s" % args.report)
    print("Wi-Fi driver seen in the log: %s" % (names[plan] if plan else "none: no mtlk or wave600 line (not loaded?)"))
    missing = [i for i, r in enumerate(res) if r[0] == "miss"]
    if missing:
        i = missing[0]
        print("\nFIRST STEP NOT REACHED: %d. %s" % (i + 1, STEPS[i]["name"]))
        if stock_res[i][2]:
            print("  stock line: %s" % clip(stock_res[i][2]))
        if STEPS[i]["id"] == "chi":
            for ln in lines:
                if re.search(r"Wait for CHI Magic|chi.?magic", ln, re.I):
                    print("  the driver reported: %s" % clip(ln))
        tail = [ln for ln in lines if re.search(r"mtlk|wave600", ln, re.I)][-5:]
        if tail:
            print("  last Wi-Fi lines of the log:")
            for ln in tail:
                print("    %s" % clip(ln, 140))
    else:
        print("\nEvery step is reached.")

    print("\nSteps (time = seconds of kernel time; stock time first):")
    for i, (s, (state, idx, ev)) in enumerate(zip(STEPS, res)):
        st = timeof(stock_res[i][2]) if stock_res[i][2] else None
        mark = {"ok": "reached ", "miss": "MISSING ", "nolog": "not logged"}[state]
        t = timeof(lines[idx]) if idx is not None else None
        print(" %2d. %-10s %s  [stock %s, here %s]" % (
            i + 1, mark, s["name"], "%.2f" % st if st is not None else "-", "%.2f" % t if t is not None else "-"))
        if ev:
            print("                %s" % clip(ev, 120))
    if any(r[0] == "nolog" for r in res):
        print("(not logged: this plan may not print that step, so it is not counted; check the log by hand)")

    print("\nPCIe, against the stock values:")
    if not our_pci:
        print("DIFF no PCI device dump in the report (no '##### /sys/bus/pci/devices/...' block)")
    else:
        for ln in compare_pci(stock_pci, our_pci):
            print(ln)
    print("\nInterrupts:")
    for ln in compare_irqs(stock_irq, parse_irqs(pci_lines)):
        print(ln)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
