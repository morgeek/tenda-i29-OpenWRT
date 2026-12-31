#!/usr/bin/env python3
"""research/kernel-6.12/wave600-gen6b/check_pairs.sh: patches that need each other cannot be separated. /pro/ offers as many
clients as the driver takes. And the stand-in for the switch has every function that our patches add to it.

    python3 tests/test_wave600_pairs.py        # needs sh and grep

The driver is stood in for by the lines that each patch adds. The real driver goes through the same check at each build
(port/apply.sh).
"""
import glob
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(HERE, "research/kernel-6.12/wave600-gen6b")
failures = 0


def text(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


ALL = {os.path.basename(p): text(p) for p in glob.glob(DIR + "/00*.patch")}
OLD = "0015-wave600-gen6b-master-vaps.patch"
OLD_TEXT = "+#define WAVE600_GEN6B_MASTER_VAP_RADIO0		16\n"


def run(folder, driver):
    """folder, driver: the patches in the folder, and those that the driver has"""
    with tempfile.TemporaryDirectory() as tmp:
        for d in ("p", "d"):
            os.mkdir(os.path.join(tmp, d))
        for name, body in folder.items():
            with open(os.path.join(tmp, "p", name), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(body)
        with open(os.path.join(tmp, "d", "wave600.h"), "w", encoding="utf-8", newline="\n") as fh:
            for body in driver.values():
                fh.writelines(l[1:] + "\n" for l in body.splitlines() if l.startswith("+") and not l.startswith("+++"))
        r = subprocess.run(["sh", os.path.join(DIR, "check_pairs.sh"), os.path.join(tmp, "p"), os.path.join(tmp, "d")], capture_output=True, text=True, check=False)
        return r.returncode, r.stdout + r.stderr


def expect(what, folder, driver, words=None):
    global failures     # pylint: disable=global-statement
    rc, out = run(folder, driver)
    good = rc == 0 if words is None else rc == 1 and words in out
    print(("  ok   " if good else "  FAIL ") + what + ("" if good else ": %d %s" % (rc, out)))
    failures += not good


def without(*numbers):
    return {n: b for n, b in ALL.items() if n[:4] not in numbers}


expect("the patches of the repository", ALL, ALL)
for first, second in (("0019", "0020"), ("0018", "0026")):
    expect("%s without %s" % (first, second), without(second), without(second), "%s without %s" % (first, second))
    expect("neither %s nor %s: another driver, but not a dangerous one" % (first, second), without(first, second), without(first, second))
    expect("%s in the folder but not applied" % second, ALL, without(second), "%s without %s" % (first, second))
expect("0015 again", {**ALL, OLD: OLD_TEXT}, {**ALL, OLD: OLD_TEXT}, "0015 is withdrawn")
expect("0015 in the driver only", ALL, {**ALL, OLD: OLD_TEXT}, "0015 is withdrawn")
renamed = {n: b.replace("traffic_on", "tx_on") for n, b in ALL.items()}
expect("a mark renamed by a later patch does not pass unseen", renamed, renamed, "correct check_pairs.sh")
driver = [n for name in sorted(ALL) for n in re.findall(r"^\+#define WAVE600_MAX_STATIONS\s+(\d+)", ALL[name], re.M)][-1:]
first = [n for name in sorted(ALL) for n in re.findall(r"^\+static uint max_clients = (\d+)", ALL[name], re.M)][-1:]
page = re.findall(r"^O\.FEW_STA, O\.MOST_STA = (\d+), (\d+)", text(os.path.join(HERE, "luci-app-i29-pro/usr/libexec/rpcd/i29pro")), re.M)
listed = re.findall(r"^#define MAX_STATIONS\s+(\d+)", text(os.path.join(HERE, "src/i29prod/i29prod.c")), re.M)
same = page == list(zip(first, driver)) and page
print("  ok   /pro/ and the driver take the same numbers of clients" if same else "  FAIL /pro/ takes %s clients, the driver %s" % (page, list(zip(first, driver))))
failures += not same
room = same and listed and int(listed[0]) >= 2 * int(driver[0])
print("  ok   i29prod has room for both bands full" if room else "  FAIL i29prod counts %s clients, both bands may have 2 x %s" % (listed, driver))
failures += not room
# The build with the simulated chip has no switch driver: a function of it that our patches add needs its stand-in (T187, 2026-12-25)
KERNEL = os.path.join(HERE, "research/kernel-6.12")
added = {n for p in glob.glob(KERNEL + "/*/*.patch") for n in re.findall(r"^\+EXPORT_SYMBOL_GPL\((grx500_dcdp_\w+)\)", text(p), re.M)}
missing = sorted(added - set(re.findall(r"^EXPORT_SYMBOL_GPL\((\w+)\)", text(KERNEL + "/iwlwav/vm/no_switch.c"), re.M)))
print("  FAIL iwlwav/vm/no_switch.c lacks " + ", ".join(missing) if missing or not added else "  ok   iwlwav/vm/no_switch.c has the %d functions of the switch that our patches add" % len(added))
failures += bool(missing or not added)
print("Wi-Fi patch pairs: " + ("FAILED" if failures else "PASSED"))
sys.exit(1 if failures else 0)
