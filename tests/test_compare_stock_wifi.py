#!/usr/bin/env python3
"""Offline tests of tools/compare_stock_wifi.py. The reports are made from the stock fixtures (no 6.12 log of the i29 exists yet)
or synthetic; the plan A log lines are the ones of the wave600 patches, not a real console.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "tests", "fixtures", "stock-wifi-2026-12-17")
TOOL = os.path.join(ROOT, "tools", "compare_stock_wifi.py")
REPORT_SH = os.path.join(ROOT, "research", "kernel-6.12", "files", "usr", "sbin", "i29-report")
sys.dont_write_bytecode = True

fails = 0


def check(cond, msg, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        fails += 1
        if detail:
            print("     " + str(detail)[-1500:].replace("\n", "\n     "))


def fix(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as fh:
        return fh.read()


def make_report(pci=None, irq=None, dmesg=None):
    """The fixtures laid out as i29-report does: PCI and interrupts in "PCI and Wi-Fi", dmesg in "kernel log"."""
    return ("===== PCI and Wi-Fi\n" + (pci or fix("pci.txt")) + "\n" + (irq or fix("interrupts.txt")) +
            "\n===== kernel log\n" + (dmesg or fix("dmesg-boot.txt")) + "\n===== end of the report\n")


tmp = tempfile.mkdtemp(prefix="cmp-stock-")


def run(text, name="r.txt"):
    p = os.path.join(tmp, name)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)
    r = subprocess.run([sys.executable, "-I", TOOL, p], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


try:
    # (i) the stock against itself
    rc, out = run(make_report())
    check(rc == 0 and "Every step is reached." in out and "MISSING" not in out and "DIFF" not in out,
          "stock fixtures against themselves: every step reached, no difference, exit 0", out)
    check("plan B" in out, "the stock log is seen as plan B / mtlk")

    # (ii) the line of the CHI magic removed
    d = "".join(ln for ln in fix("dmesg-boot.txt").splitlines(True) if "CHI: sFifoQ" not in ln)
    rc, out = run(make_report(dmesg=d))
    check(rc == 1 and "FIRST STEP NOT REACHED: 12. Firmware answers (CHI magic)" in out,
          "no CHI answer: first missing step is 'Firmware answers', exit 1", out)
    check("Wait for CHI Magic" in out, "the wait line of the driver is shown as a hint")

    # (iii) plan A, stopping after the release of the CPUs
    head = []
    for ln in fix("dmesg-boot.txt").splitlines():
        head.append(ln)
        if "Root Complex Port 1 Init Done" in ln:
            break
    plan_a = [
        "[   13.100000] wave600_wifi 0000:01:00.0: BAR0 mapped: [mem 0xb8000000-0xb9ffffff] -> 0000000012345678 (sys_info: 0x00000001, Chip ID: 0x09d0, Rev: 0x0001)",
        "[   13.110000] wave600_wifi 0000:01:00.0: initializing gen6b CHI Vector Area (size 440, card_cfg offset 0x5d0)",
        "[   13.300000] wave600_wifi 0000:01:00.0: releasing ARC CPUs",
        "[   13.340000] wave600_wifi 0000:01:00.0: ARC CPUs MIPS_CTL status 0x00000007",
    ]
    rc, out = run(make_report(dmesg="\n".join(head + plan_a) + "\n"))
    check(rc == 1 and "plan A" in out and "FIRST STEP NOT REACHED: 12. Firmware answers (CHI magic)" in out,
          "plan A stopping after the CPU release: first missing step is 'Firmware answers'", out)
    check(re.search(r"11\. reached\s+CPUs released", out) is not None and re.search(r"4\. reached\s+Driver finds", out) is not None,
          "plan A: chip found and CPUs released are reached")
    check("not logged" in out, "plan A: steps a plan may not print are shown as 'not logged', not missing")
    # ... and plan A with the answer and both access points: all done
    done = plan_a + [
        "[   13.400000] wave600_wifi 0000:01:00.0: CHI FIFO: Req=0x00006470 (16 elements), Ind=0x000064b0 (16 elements)",
        "[   14.000000] wave600_wifi 0000:01:00.0: cfg80211 wiphy registered for Radio 0 (2.4 GHz, AP wlan0, MAC 02:00:00:00:00:01)",
        "[   14.010000] wave600_wifi 0000:01:00.0: cfg80211 wiphy registered for Radio 1 (5 GHz, AP wlan2, MAC 02:00:00:00:00:02)",
        "[   39.000000] wave600_wifi 0000:01:00.0: Radio 0 AP started on wlan0.1 (VAP 1, 2.4 GHz, channel 11)",
        "[   41.000000] wave600_wifi 0000:01:00.0: Radio 1 AP started on wlan2.1 (VAP 1, 5 GHz, channel 36)",
    ]
    rc, out = run(make_report(dmesg="\n".join(head + done) + "\n"))
    check(rc == 0 and "Every step is reached." in out, "plan A with the answer and both access points: exit 0", out)

    # The real plan A, on the simulated chip (iwlwav/vm, 2026-12-18): its PCIe is QEMU's, so the three PCIe steps of the
    # GRX350 are absent; every step of the Wi-Fi start from the chip on must be found, with the stock PCI dump beside it
    vm = os.path.join(os.path.dirname(FIX), "plan-a-vm-2026-12-18", "kernel-wave600.txt")
    with open(vm, encoding="utf-8") as fh:
        rc, out = run(make_report(dmesg=fh.read()))
    lines = {int(m.group(1)): m.group(2) for m in re.finditer(r"^\s*(\d+)\.\s+(\S+)", out, re.M)}
    check(all(lines.get(i) == "reached" for i in range(4, 19)) and "plan A" in out,
          "the plan A console of the simulated chip: steps 4 to 18 all found", out)

    # (iv) a link at 2.5 GT/s instead of 5 on the chip of domain 0
    pci = fix("pci.txt")
    i = pci.index("##### /sys/bus/pci/devices/0000:01:00.0/config")
    j = pci.index("00000080  00 00 12 10", i)
    slow = pci[:j] + "00000080  00 00 11 10" + pci[j + len("00000080  00 00 12 10"):]
    rc, out = run(make_report(pci=slow))
    check(rc == 0 and "DIFF 0000:01:00.0: link in use stock 5 GT/s x1, here 2.5 GT/s x1" in out,
          "link at 2.5 GT/s: the difference is printed (steps still reached, exit 0)", out)

    # interrupt counter that does not rise
    irq = fix("interrupts.txt")
    k = irq.index("## 60 s later")
    flat = irq[:k] + re.sub(r"(265:\s+)\d+", r"\g<1>3533", irq[k:])
    rc, out = run(make_report(irq=flat))
    check("NOT RISING" in out, "a Wi-Fi interrupt that does not rise is flagged", out)
    # MSI switched on at the chip (bit 0 of the MSI control word at 0x52)
    j = pci.index("00000050  05 70 86 00", i)
    msi = pci[:j] + "00000050  05 70 87 00" + pci[j + len("00000050  05 70 86 00"):]
    rc, out = run(make_report(pci=msi))
    check("DIFF 0000:01:00.0: MSI stock off, here on" in out, "MSI on is flagged", out)

    # (v) bad input
    rc, out = run("")
    check(rc == 2, "empty input: exit 2", out)
    rc, out = run("hello\nthis is not a report\n")
    check(rc == 2, "input that is not a report: exit 2", out)
    r = subprocess.run([sys.executable, "-I", TOOL, os.path.join(tmp, "nothing.txt")], capture_output=True, text=True)
    check(r.returncode == 2, "missing file: exit 2")
    r = subprocess.run([sys.executable, "-I", TOOL, os.path.join(tmp, "r.txt"), "--fixtures", os.path.join(tmp, "nope")],
                       capture_output=True, text=True)
    check(r.returncode == 2, "missing fixtures folder: exit 2")

    # i29-report itself still parses and has the new parts
    src = open(REPORT_SH, encoding="utf-8").read()
    check("compare_stock_wifi.py" in src and "pcidump" in src and '"## 10 s later"' in src, "i29-report has the new PCI/interrupt parts")
    sh = shutil.which("dash") or shutil.which("sh")
    if sh:
        r = subprocess.run([sh, "-n", REPORT_SH], capture_output=True, text=True)
        check(r.returncode == 0, "i29-report parses under sh -n", r.stderr)
    else:
        print("skip i29-report syntax check (no sh)")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("\n%s" % ("all ok" if not fails else "%d FAILED" % fails))
sys.exit(1 if fails else 0)
