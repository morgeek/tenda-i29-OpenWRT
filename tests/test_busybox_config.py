#!/usr/bin/env python3
"""Unit tests for tools/busybox_config.py and the busybox payload of tools/build_packages.py."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), "tools")
sys.path.insert(0, TOOLS)

import busybox_config as bc  # noqa: E402
import build_packages as bp  # noqa: E402

SAMPLE = """\
config BUSYBOX_DEFAULT_ASH
	bool
	default y
config BUSYBOX_DEFAULT_TELNETD
	bool
	default n
config BUSYBOX_DEFAULT_TRUNCATE
	bool
	default y if TARGET_bcm53xx
	default n
config BUSYBOX_DEFAULT_FEATURE_IPV6
	bool
	default y if IPV6
	default n
config BUSYBOX_DEFAULT_PREFIX
	string
	default "./_install"
config BUSYBOX_DEFAULT_FEATURE_EDITING_MAX_LEN
	int
	default 512
"""


class TestBusyboxConfig(unittest.TestCase):
    def test_parse_defaults_and_conditions(self):
        d = bc.parse_defaults(SAMPLE)
        self.assertEqual(d["ASH"], "y")
        self.assertEqual(d["TELNETD"], "n")
        self.assertEqual(d["TRUNCATE"], "n")      # bcm53xx condition is false for the i29
        self.assertEqual(d["FEATURE_IPV6"], "y")  # IPv6 condition is true
        self.assertEqual(d["PREFIX"], '"./_install"')
        self.assertEqual(d["FEATURE_EDITING_MAX_LEN"], "512")

    def test_unknown_condition_is_an_error(self):
        with self.assertRaises(ValueError):
            bc.parse_defaults("config BUSYBOX_DEFAULT_X\n\tbool\n\tdefault y if SOMETHING_NEW\n")

    def test_render_forces_applets_on(self):
        out = bc.render_config(bc.parse_defaults(SAMPLE), ["TELNETD", "TEST1"])
        self.assertIn("CONFIG_TELNETD=y\n", out)
        self.assertIn("CONFIG_TEST1=y\n", out)
        self.assertIn("# CONFIG_TRUNCATE is not set\n", out)
        self.assertIn('CONFIG_PREFIX="./_install"\n', out)

    def test_applet_symbols(self):
        self.assertEqual(bc.applet_symbol("["), "TEST1")
        self.assertEqual(bc.applet_symbol("[["), "TEST2")
        self.assertEqual(bc.applet_symbol("sh"), "SH_IS_ASH")
        self.assertEqual(bc.applet_symbol("start-stop-daemon"), "START_STOP_DAEMON")
        self.assertEqual(bc.applet_symbol("switch_root"), "SWITCH_ROOT")
        self.assertEqual(bc.applet_symbol("sha256sum"), "SHA256SUM")
        self.assertEqual(bc.applet_symbol("sysctl"), "BB_SYSCTL")

    def test_checks(self):
        self.assertEqual(bc.missing_applets(["ls", "vi", "["], ["ls", "[", "cat"]), ["vi"])
        cfg = "CONFIG_LS=y\n# CONFIG_VI is not set\n"
        self.assertEqual(bc.check_config(cfg, ["LS", "VI"]), ["VI"])

    def test_stock_applet_list(self):
        applets = bc.read_applets(os.path.join(TOOLS, "busybox_stock_applets.txt"))
        self.assertEqual(len(applets), 131)
        for a in ("ash", "sh", "udhcpc", "ntpd", "crond", "lock", "netmsg", "start-stop-daemon", "["):
            self.assertIn(a, applets)


class TestBusyboxPayload(unittest.TestCase):
    def test_payload(self):
        files, links = bp.busybox_payload(b"\x7fELF-test")
        names = [f[0] for f in files]
        self.assertEqual(names[0], "bin/busybox")
        for rel in ("etc/init.d/cron", "etc/init.d/sysntpd", "usr/sbin/ntpd-hotplug", "lib/upgrade/keep.d/busybox"):
            self.assertIn(rel, names)
        self.assertEqual(len(links), 131)
        d = dict(links)
        self.assertEqual(d["bin/ash"], "busybox")
        self.assertEqual(d["sbin/udhcpc"], "../bin/busybox")
        self.assertEqual(d["usr/bin/["], "../../bin/busybox")
        self.assertEqual(d["usr/sbin/ntpd"], "../../bin/busybox")
        for _, data, _ in files[1:]:
            self.assertNotIn(b"\r", data)  # init scripts must keep LF line endings


class MqttdPackageTest(unittest.TestCase):
    """i29-mqttd_*.ipk (static binary of tools/build_mqttd_stock.sh) in the Pro packages and upgrade bundle."""

    def test_mqttd_ipk_and_bundle(self):
        import struct
        import subprocess
        import tarfile
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            elf = bytearray(64)
            elf[:6] = b"\x7fELF\x01\x02"
            struct.pack_into(">H", elf, 18, 8)          # EM_MIPS
            struct.pack_into(">I", elf, 36, 0x50001007)  # mips32, no MIPS16 bit
            binp = os.path.join(tmp, "i29-mqttd")
            open(binp, "wb").write(bytes(elf))
            out = os.path.join(tmp, "dist")
            subprocess.run([sys.executable, os.path.join(TOOLS, "build_packages.py"), "--out-dir", out,
                            "--no-daemon", "--mqttd-bin", binp], check=True, capture_output=True)
            ipks = [f for f in os.listdir(out) if f.startswith("i29-mqttd_")]
            self.assertEqual(len(ipks), 1)
            with tarfile.open(os.path.join(out, ipks[0])) as tf:
                data = tarfile.open(fileobj=tf.extractfile("./data.tar.gz"))
                names = {m.name.lstrip("./"): m.mode for m in data.getmembers() if m.isfile()}
            self.assertEqual(names.get("usr/sbin/i29-mqttd"), 0o755)
            self.assertEqual(names.get("etc/init.d/i29-mqttd"), 0o755)
            self.assertFalse(any(n.startswith("etc/config/") for n in names),
                             "upgrade.sh extracts over /: a config in the package would erase the user's")
            bundle = [f for f in os.listdir(out) if f.startswith("i29-pro-upgrade-")][0]
            with tarfile.open(os.path.join(out, bundle)) as tf:
                self.assertIn("i29-pro-upgrade/" + ipks[0], tf.getnames())
                up = tf.extractfile("i29-pro-upgrade/upgrade.sh").read().decode()
            self.assertIn("/etc/init.d/i29-mqttd restart", up)
            # a non-MIPS binary is refused
            open(binp, "wb").write(b"\x7fELF\x02\x01" + bytes(58))
            p = subprocess.run([sys.executable, os.path.join(TOOLS, "build_packages.py"), "--out-dir", out,
                                "--no-daemon", "--mqttd-bin", binp], capture_output=True)
            self.assertNotEqual(p.returncode, 0)


if __name__ == "__main__":
    unittest.main()
