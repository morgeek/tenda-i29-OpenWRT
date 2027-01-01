#!/usr/bin/env python3
"""i29-mode (research/kernel-6.12/files/usr/sbin) says how the i29 is used and whether its driver can join a network (F12, W12)."""
import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "research", "kernel-6.12", "files", "usr", "sbin", "i29-mode")
)
PHY = "Wiphy phy0\n\tSupported interface modes:\n\t\t * AP\n%s\tBand 1:\n\tvalid interface combinations:\n\t\t * %s\n"
NOW, BEFORE = "#{ AP } <= 7, #{ managed } <= 1,", "#{ managed, AP } <= 8,"    # the driver with 0078, and without


class TestI29Mode(unittest.TestCase):
    def status(self, uci, managed=False, supplicant=False, combos=NOW):
        """What it says for these settings, "name=value" on a line."""
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "settings"), "w", encoding="utf-8", newline="\n") as f:
                f.write(uci)
            for name, body in (
                ("iw", "cat <<'E'\n%sE\n" % (PHY % ("\t\t * managed\n" if managed else "", combos))),
                ("pidof", "exit %d\n" % (0 if supplicant else 1)),
                ("uci", "[ \"$1 $2\" = '-q get' ] && sed -n \"s/^$3=//p\" '%s/settings' | grep .\n" % tmp),
            ):
                path = os.path.join(tmp, name)
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write("#!/bin/sh\n" + body)
                os.chmod(path, 0o755)
            env = dict(os.environ, PATH=tmp + ":" + os.environ["PATH"])
            r = subprocess.run(["sh", SCRIPT, "status"], env=env, text=True, capture_output=True, check=False)
            self.assertEqual((r.returncode, r.stderr), (0, ""))
            return r.stdout.strip()

    def test_access_point(self):
        self.assertEqual(self.status(""), "mode=ap sta_supported=no wpa_supplicant=off")

    def test_driver_that_only_names_the_type(self):
        self.assertEqual(self.status("", managed=True, combos=BEFORE), "mode=ap sta_supported=no wpa_supplicant=off")

    def test_router(self):
        self.assertEqual(self.status("network.wan=interface\n", managed=True), "mode=router sta_supported=yes wpa_supplicant=off")

    def test_client(self):
        joined = "wireless.wwan=wifi-iface\nwireless.wwan.mode=sta\nwireless.wwan.network=wan\n"
        self.assertEqual(self.status("network.wan=interface\n" + joined, True, True), "mode=client sta_supported=yes wpa_supplicant=on")
        # A network joined by hand beside the one of the box (E130): the i29 stays an access point
        self.assertEqual(self.status(joined.replace("network=wan", "network=wwan"), True, True), "mode=ap sta_supported=yes wpa_supplicant=on")


if __name__ == "__main__":
    unittest.main()
