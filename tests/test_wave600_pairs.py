#!/usr/bin/env python3
"""research/kernel-6.12/wave600-gen6b/check_pairs.sh: patches that need each other cannot be separated. And /pro/ offers as many
clients as the driver takes.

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
page = re.findall(r"^O\.MAX_STA = (\d+)", text(os.path.join(HERE, "luci-app-i29-pro/usr/libexec/rpcd/i29pro")), re.M)
print("  ok   /pro/ and the driver take the same number of clients" if driver == page else "  FAIL /pro/ takes %s clients, the driver %s" % (page, driver))
failures += driver != page
print("Wi-Fi patch pairs: " + ("FAILED" if failures else "PASSED"))
sys.exit(1 if failures else 0)
