#!/usr/bin/env python3
"""Unit tests for research/kernel-6.12/files/usr/sbin/i29-auto-channel (F4 / T249)."""
import os
import stat
import subprocess
import tempfile
import unittest

SCRIPT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "research", "kernel-6.12", "files", "usr", "sbin", "i29-auto-channel")
)

SURVEY_2G = """\
Survey data from phy0-ap0
\tfrequency:\t\t\t2412 MHz [in use]
\tnoise:\t\t\t\t-85 dBm
\tchannel active time:\t\t100 ms
\tchannel busy time:\t\t62 ms
Survey data from phy0-ap0
\tfrequency:\t\t\t2437 MHz
\tnoise:\t\t\t\t-92 dBm
\tchannel active time:\t\t100 ms
\tchannel busy time:\t\t14 ms
Survey data from phy0-ap0
\tfrequency:\t\t\t2422 MHz
\tnoise:\t\t\t\t-99 dBm
\tchannel active time:\t\t100 ms
\tchannel busy time:\t\t2 ms
Survey data from phy0-ap0
\tfrequency:\t\t\t2462 MHz
\tnoise:\t\t\t\t-88 dBm
\tchannel active time:\t\t100 ms
\tchannel busy time:\t\t14 ms
"""

SURVEY_5G_DFS = """\
Survey data from phy1-ap0
\tfrequency:\t\t\t5180 MHz [in use]
\tnoise:\t\t\t\t-90 dBm
\tchannel active time:\t\t100 ms
\tchannel busy time:\t\t25 ms
Survey data from phy1-ap0
\tfrequency:\t\t\t5260 MHz
\tnoise:\t\t\t\t-95 dBm
\tchannel active time:\t\t100 ms
\tchannel busy time:\t\t1 ms
Survey data from phy1-ap0
\tfrequency:\t\t\t5200 MHz
\tnoise:\t\t\t\t-91 dBm
\tchannel active time:\t\t100 ms
\tchannel busy time:\t\t18 ms
"""


def _write_exec(path, body):
    with open(path, "w", encoding="utf-8") as f:
        f.write(body)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class TestAutoChannel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bin = os.path.join(self.tmp.name, "bin")
        os.makedirs(self.bin)
        self.conf = os.path.join(self.tmp.name, "ac.conf")
        self.tk = os.path.join(self.tmp.name, "time_known")
        self.uci_log = os.path.join(self.tmp.name, "uci.log")
        self.reload_log = os.path.join(self.tmp.name, "reload.log")
        with open(self.tk, "w", encoding="utf-8") as f:
            f.write("1\n")
        _write_exec(os.path.join(self.bin, "uci"), f"""#!/bin/sh
if [ "$1" = "-q" ] && [ "$2" = "get" ]; then
  case "$3" in
    wireless.radio1.htmode) echo "HE80" ;;
    *) echo "HE20" ;;
  esac
else
  echo "$*" >> "{self.uci_log}"
fi
""")
        _write_exec(os.path.join(self.bin, "i29-wifi-reload"), f"""#!/bin/sh
echo "reload" >> "{self.reload_log}"
""")

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, survey_2g=SURVEY_2G, survey_5g=SURVEY_5G_DFS, sta_2g=0, sta_5g=0,
             conf_text="enable=1\nstart_hour=2\nend_hour=5\nmin_gain_pct=15\nmax_clients=0\n",
             hour="3", time_known=True, args=("--once",)):
        if conf_text is not None:
            with open(self.conf, "w", encoding="utf-8") as f:
                f.write(conf_text)
        elif os.path.exists(self.conf):
            os.remove(self.conf)
        if time_known:
            with open(self.tk, "w", encoding="utf-8") as f:
                f.write("1\n")
        elif os.path.exists(self.tk):
            os.remove(self.tk)
        s2 = os.path.join(self.tmp.name, "s2")
        s5 = os.path.join(self.tmp.name, "s5")
        with open(s2, "w", encoding="utf-8") as f:
            f.write(survey_2g)
        with open(s5, "w", encoding="utf-8") as f:
            f.write(survey_5g)
        _write_exec(os.path.join(self.bin, "iw"), f"""#!/bin/sh
if [ "$3" = "survey" ]; then
  [ "$2" = "phy0-ap0" ] && cat "{s2}" || cat "{s5}"
elif [ "$3" = "station" ]; then
  n=$([ "$2" = "phy0-ap0" ] && echo {sta_2g} || echo {sta_5g})
  i=0; while [ "$i" -lt "$n" ]; do echo "Station aa:bb:cc:dd:ee:0$i"; i=$((i+1)); done
fi
""")
        env = dict(os.environ)
        env["PATH"] = self.bin + ":" + env["PATH"]
        env["I29_AC_CONF"] = self.conf
        env["I29_AC_TIME_KNOWN"] = self.tk
        env["I29_AC_HOUR"] = hour
        return subprocess.run(["sh", SCRIPT, *args], env=env, text=True, capture_output=True)

    def _log(self, path):
        if not os.path.exists(path):
            return ""
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_missing_or_disabled_conf(self):
        r = self._run(conf_text=None)
        self.assertEqual(r.returncode, 0)
        self.assertIn("disabled", r.stdout)
        r = self._run(conf_text="enable=0\n")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self._log(self.uci_log), "")

    def test_clock_and_window_guards(self):
        r = self._run(time_known=False)
        self.assertEqual(r.returncode, 0)
        self.assertIn("clock not synced", r.stdout)
        r = self._run(hour="14")
        self.assertEqual(r.returncode, 0)
        self.assertIn("outside window", r.stdout)
        self.assertEqual(self._log(self.uci_log), "")

    def test_picks_clean_non_overlapping_and_ignores_dfs_and_hysteresis(self):
        # 2.4G: ch 3 (2422) is 2% but NOT in {1,6,11}; ch 6 (14%, -92 dBm) beats ch 11 (14%, -88 dBm) on noise!
        # 5G: ch 52 (5260) is DFS (ignored); ch 40 (18%) only saves 7% < min_gain_pct=15 -> keep ch 36!
        r = self._run()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("radio0: switch 1 -> 6", r.stdout)
        self.assertIn("radio1: keep ch=36", r.stdout)
        self.assertIn("set wireless.radio0.channel=6", self._log(self.uci_log))
        self.assertNotIn("radio1.channel", self._log(self.uci_log))
        self.assertEqual(self._log(self.reload_log).strip(), "reload")

    def test_client_guard_skips_busy_radio(self):
        r = self._run(sta_2g=2, sta_5g=0)
        self.assertEqual(r.returncode, 0)
        self.assertIn("radio0: skip (2 clients > max_clients=0)", r.stdout)
        self.assertEqual(self._log(self.uci_log), "")

    def test_dry_run_makes_no_changes(self):
        r = self._run(args=("--once", "--dry-run"))
        self.assertEqual(r.returncode, 0)
        self.assertIn("radio0: switch 1 -> 6", r.stdout)
        self.assertEqual(self._log(self.uci_log), "")
        self.assertEqual(self._log(self.reload_log), "")

    def test_5ghz_he80_skips_intrablock_switch(self):
        # ch 44 is in the same 80 MHz block (36..48) as ch 36: even with 30% gain, skip bounce!
        s5 = """\
Survey data from phy1-ap0
\tfrequency:\t\t\t5180 MHz [in use]
\tnoise:\t\t\t\t-90 dBm
\tchannel active time:\t\t100 ms
\tchannel busy time:\t\t40 ms
Survey data from phy1-ap0
\tfrequency:\t\t\t5220 MHz
\tnoise:\t\t\t\t-92 dBm
\tchannel active time:\t\t100 ms
\tchannel busy time:\t\t5 ms
"""
        r = self._run(survey_5g=s5)
        self.assertEqual(r.returncode, 0)
        self.assertIn("radio1: keep ch=36 (same HE80 block as ch=44)", r.stdout)
        self.assertNotIn("radio1.channel", self._log(self.uci_log))


if __name__ == "__main__":
    unittest.main()
