#!/usr/bin/env python3
"""Unit tests for research/kernel-6.12/files/usr/sbin/i29-mode (W12 / T250)."""
import os
import stat
import subprocess
import tempfile
import unittest

SCRIPT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "research", "kernel-6.12", "files", "usr", "sbin", "i29-mode")
)

PHY_AP_ONLY = """\
Wiphy phy0
\tSupported interface modes:
\t\t * AP
\tBand 1:
"""

PHY_WITH_STA = """\
Wiphy phy0
\tSupported interface modes:
\t\t * AP
\t\t * managed
\tBand 1:
"""


def _write_exec(path, body):
    with open(path, "w", encoding="utf-8") as f:
        f.write(body)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class TestI29Mode(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bin = os.path.join(self.tmp.name, "bin")
        os.makedirs(self.bin)
        self.uci_log = os.path.join(self.tmp.name, "uci.log")
        self.reload_log = os.path.join(self.tmp.name, "reload.log")
        _write_exec(os.path.join(self.bin, "i29-wifi-reload"), f"#!/bin/sh\necho reload >> '{self.reload_log}'\n")
        _write_exec(os.path.join(self.bin, "pidof"), "#!/bin/sh\nexit 1\n")

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, args, phy=PHY_AP_ONLY, wireless="wireless.radio0_0.mode='ap'\n"):
        phy_file = os.path.join(self.tmp.name, "phy")
        with open(phy_file, "w", encoding="utf-8") as f:
            f.write(phy)
        _write_exec(os.path.join(self.bin, "iw"), f"#!/bin/sh\ncat '{phy_file}'\n")
        _write_exec(os.path.join(self.bin, "uci"), f"""#!/bin/sh
if [ "$1" = "-q" ] && [ "$2" = "show" ]; then
  printf "%s" "{wireless}"
elif [ "$1" = "-q" ] && [ "$2" = "get" ]; then
  exit 1
else
  echo "$*" >> "{self.uci_log}"
fi
""")
        env = dict(os.environ)
        env["PATH"] = self.bin + ":" + env["PATH"]
        return subprocess.run(["sh", SCRIPT, *args], env=env, text=True, capture_output=True)

    def _log(self, p):
        if not os.path.exists(p):
            return ""
        with open(p, encoding="utf-8") as f:
            return f.read()

    def test_status_pure_ap(self):
        r = self._run(["status"])
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "mode=ap sta_supported=no wpa_supplicant=off")

    def test_client_refused_without_sta_cap(self):
        r = self._run(["client", "radio1", "HomeNet", "secret1234"])
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("does not advertise managed", r.stderr)
        self.assertEqual(self._log(self.uci_log), "")

    def test_client_allowed_with_sta_cap_and_dry_run(self):
        r = self._run(["client", "radio1", "HomeNet", "secret1234", "--dry-run"], phy=PHY_WITH_STA)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._log(self.uci_log), "")
        r = self._run(["client", "radio1", "HomeNet", "secret1234"], phy=PHY_WITH_STA)
        self.assertEqual(r.returncode, 0, r.stderr)
        log = self._log(self.uci_log)
        self.assertIn("set wireless.wwan.mode=sta", log)
        self.assertIn("commit wireless", log)
        self.assertEqual(self._log(self.reload_log).strip(), "reload")

    def test_ap_revert(self):
        r = self._run(["ap"], wireless="wireless.wwan.mode='sta'\n")
        self.assertEqual(r.returncode, 0)
        self.assertIn("delete wireless.wwan", self._log(self.uci_log))
        self.assertEqual(self._log(self.reload_log).strip(), "reload")


if __name__ == "__main__":
    unittest.main()
