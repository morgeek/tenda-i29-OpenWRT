# SPDX-License-Identifier: GPL-2.0-only
"""tools/hwtest/phy_line.c with made-up registers: what it says of a good line, of a drop, of a silent PHY."""
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "tools", "hwtest", "phy_line.c")
CC = shutil.which("cc") or shutil.which("gcc")
LANTIQ = "phy 1\nr2 d565\nr3 a409\n"


@unittest.skipUnless(CC and os.name == "posix", "needs a C compiler and Linux headers")
class PhyLine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.bin = os.path.join(cls.dir.name, "phy_line")
        subprocess.run([CC, "-Wall", "-Wextra", "-Werror", "-DPHY_FAKE", "-I", HERE, "-o", cls.bin, SRC], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def run_it(self, values, *args):
        path = os.path.join(self.dir.name, "values")
        with open(path, "w") as f:
            f.write(values)
        r = subprocess.run([self.bin, *args], env={**os.environ, "PHY_FAKE": path}, text=True, capture_output=True, timeout=20)
        return r.returncode, r.stdout, r.stderr

    def test_good_line(self):
        rc, out, _ = self.run_it(LANTIQ + "r9 0600\nr10 7c00\nr26 0401\ncarrier 1\ncarrier_changes 3\n", "lan0")
        self.assertEqual(rc, 0)
        self.assertIn("lan0: PHY 1, ID d565a409, carrier 1, 3 changes since the start", out)
        self.assertIn("we are the master (we ask for master); conflict no", out)
        self.assertIn("receivers: ours ok, the other side's ok", out)
        self.assertIn("idle errors since the last reading: 0\n", out)
        self.assertIn("events since the last reading: negotiation complete, link changed", out)

    def test_bad_line(self):
        _, out, _ = self.run_it(LANTIQ + "r9 0200\nr10 98ff\nr26 4820\ncarrier 1\n", "lan0")
        self.assertIn("we are the slave; conflict YES", out)
        self.assertIn("receivers: ours LOST, the other side's ok", out)
        self.assertIn("idle errors since the last reading: 255 or more", out)
        self.assertIn("events since the last reading: master/slave conflict, negotiation error, speed lowered", out)

    def test_another_make_of_phy_has_no_events(self):
        _, out, _ = self.run_it("phy 1\nr2 0141\nr3 0c50\nr9 0200\nr10 3c00\nr26 ffff\ncarrier 1\n", "eth0")
        self.assertNotIn("events", out)

    def test_register_1_is_never_read(self):
        # it does not exist in the file: a reading would show as ffff
        _, out, _ = self.run_it(LANTIQ + "r9 0200\nr10 3c00\nr26 0\ncarrier 1\n", "lan0")
        self.assertNotIn(" 1=", out)

    def test_no_phy(self):
        rc, _, err = self.run_it("phy -\n", "wlan0")
        self.assertEqual(rc, 1)
        self.assertIn("wlan0: ", err)

    def test_drop_our_receiver_first(self):
        v = LANTIQ + "r10 3c00 3c00 1c00 0c00 0c00 3c00 3c00\ncarrier 1 1 1 0 0 0 1\nr26 0 0 0 0801 0 0403 0\n"
        rc, out, _ = self.run_it(v, "-w", "2", "lan0")
        self.assertEqual(rc, 0)
        lines = out.splitlines()
        self.assertIn("0.0 lan0 link=up ours=ok theirs=ok slave idle_errors=0 events=none (first reading", lines[0])
        self.assertIn("0.4 lan0 link=up ours=LOST theirs=ok", lines[1])
        self.assertIn("0.6 lan0 link=down ours=LOST theirs=LOST", lines[2])
        self.assertIn("1 drops of the link, 0 idle errors", lines[-2])
        self.assertEqual("signal lost first: by us 1, by the other side 0, both within 0.2 s 0", lines[-1])

    def test_drop_the_other_side_first(self):
        _, out, _ = self.run_it(LANTIQ + "r10 3c00 2c00 0c00\ncarrier 1 1 0\nr26 0\n", "-w", "1", "lan0")
        self.assertIn("signal lost first: by us 0, by the other side 1, both within 0.2 s 0", out)

    def test_drop_both(self):
        _, out, _ = self.run_it(LANTIQ + "r10 3c00 0c00\ncarrier 1 0\nr26 0\n", "-w", "1", "lan0")
        self.assertIn("signal lost first: by us 0, by the other side 0, both within 0.2 s 1", out)

    def test_idle_errors_count_only_on_a_locked_line(self):
        # 5 on the first reading (since when? unknown), 3 and 4 on a good line, 255 while the signal is lost
        _, out, _ = self.run_it(LANTIQ + "r10 3c05 3c03 3c04 0cff 3cff 3c00\ncarrier 1\nr26 0\n", "-w", "2", "lan0")
        self.assertIn("7 idle errors while it was up", out)

    def test_errors_alone_are_shown_every_ten_seconds(self):
        _, out, _ = self.run_it(LANTIQ + "r10 3c01\ncarrier 1\nr26 0\n", "-w", "20", "lan0")
        self.assertEqual(2, sum("idle_errors=49" in x or "idle_errors=50" in x for x in out.splitlines()))
        self.assertIn("99 idle errors while it was up", out)

    def test_silent_phy(self):
        rc, out, _ = self.run_it(LANTIQ + "r10 3c00 - - 3c00\ncarrier 1\nr26 0\n", "-w", "1", "lan0")
        self.assertEqual(rc, 0)
        self.assertIn("2 readings failed", out)
        self.assertIn("0 drops of the link", out)

    def test_usage(self):
        for args in ((), ("-w", "0", "lan0"), ("-w", "x", "lan0"), ("-w", "5"), ("-h",)):
            self.assertEqual(2, self.run_it(LANTIQ, *args)[0], args)


if __name__ == "__main__":
    unittest.main()
