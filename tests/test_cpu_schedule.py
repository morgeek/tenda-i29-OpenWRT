#!/usr/bin/env python3
"""Unit tests for research/kernel-6.12/files/usr/sbin/i29-cpu-schedule (T242)."""
import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "research", "kernel-6.12", "files", "usr", "sbin", "i29-cpu-schedule",
)


class CpuScheduleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.cf = os.path.join(self.root, "sys/devices/system/cpu/cpu0/cpufreq")
        os.makedirs(self.cf)
        self.write(os.path.join(self.cf, "scaling_governor"), "userspace\n")
        self.write(os.path.join(self.cf, "scaling_min_freq"), "800000\n")
        self.write(os.path.join(self.cf, "scaling_max_freq"), "800000\n")
        for dev in ("lan0", "lan1"):
            sd = os.path.join(self.root, f"sys/class/net/{dev}/statistics")
            os.makedirs(sd)
            self.write(os.path.join(sd, "rx_bytes"), "0\n")
            self.write(os.path.join(sd, "tx_bytes"), "0\n")
        self.sched = os.path.join(self.root, "cpu.schedule")
        self.profile = os.path.join(self.root, "cpu.profile")
        self.state = os.path.join(self.root, "cpu.state")
        self.known = os.path.join(self.root, "time_known")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, text):
        with open(path, "w") as f:
            f.write(text)

    def read(self, path):
        with open(path) as f:
            return f.read().strip()

    def set_bytes(self, lan0_rx=0, lan0_tx=0, lan1_rx=0, lan1_tx=0):
        self.write(os.path.join(self.root, "sys/class/net/lan0/statistics/rx_bytes"), f"{lan0_rx}\n")
        self.write(os.path.join(self.root, "sys/class/net/lan0/statistics/tx_bytes"), f"{lan0_tx}\n")
        self.write(os.path.join(self.root, "sys/class/net/lan1/statistics/rx_bytes"), f"{lan1_rx}\n")
        self.write(os.path.join(self.root, "sys/class/net/lan1/statistics/tx_bytes"), f"{lan1_tx}\n")

    def run_once(self, hour, now_s):
        env = os.environ.copy()
        env.update({
            "I29_SYSROOT": self.root,
            "I29_SCHED": self.sched,
            "I29_PROFILE": self.profile,
            "I29_STATE": self.state,
            "I29_TIME_KNOWN": self.known,
            "I29_HOUR": str(hour),
            "I29_NOW_S": str(now_s),
        })
        return subprocess.run(["sh", SCRIPT, "--once"], env=env, capture_output=True, text=True)

    def write_default_sched(self, extra=""):
        self.write(self.sched, (
            "enabled=1\n"
            "eco_start=23\n"
            "eco_end=7\n"
            "eco_profile=eco\n"
            "normal_profile=balanced\n"
            "busy_mbps=20\n"
            "idle_checks=2\n" + extra
        ))

    def test_no_config_does_nothing(self):
        r = self.run_once(hour=2, now_s=1000)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.read(os.path.join(self.cf, "scaling_governor")), "userspace")

    def test_disabled_does_nothing(self):
        self.write(self.sched, "enabled=0\neco_start=23\neco_end=7\n")
        self.write(self.known, "1\n")
        r = self.run_once(hour=2, now_s=1000)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.read(os.path.join(self.cf, "scaling_governor")), "userspace")

    def test_unknown_ntp_time_stays_normal(self):
        self.write_default_sched()
        r = self.run_once(hour=2, now_s=1000)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "balanced normal 0Mbps")
        self.assertEqual(self.read(os.path.join(self.cf, "scaling_governor")), "conservative")
        self.assertEqual(self.read(os.path.join(self.cf, "scaling_min_freq")), "600000")

    def test_overnight_eco_and_throughput_guard_and_hysteresis(self):
        self.write_default_sched()
        self.write(self.known, "1\n")
        # Daytime (12:00) -> balanced
        r = self.run_once(hour=12, now_s=1000)
        self.assertEqual(r.stdout.strip(), "balanced normal 0Mbps")
        self.assertEqual(self.read(os.path.join(self.cf, "scaling_min_freq")), "600000")
        # Enter eco window (23:00), 1st quiet check -> hysteresis 1/2
        r = self.run_once(hour=23, now_s=1060)
        self.assertEqual(r.stdout.strip(), "balanced wait 0Mbps")
        self.assertEqual(self.read(os.path.join(self.cf, "scaling_min_freq")), "600000")
        # 2nd quiet check -> eco (150 MHz)
        r = self.run_once(hour=0, now_s=1120)
        self.assertEqual(r.stdout.strip(), "eco eco 0Mbps")
        self.assertEqual(self.read(os.path.join(self.cf, "scaling_min_freq")), "150000")
        # Traffic spike: 250 MB in 60 s = ~33 Mbps >= 20 Mbps -> bump back to balanced
        self.set_bytes(lan0_rx=250_000_000)
        r = self.run_once(hour=1, now_s=1180)
        self.assertTrue(r.stdout.strip().startswith("balanced busy "), r.stdout)
        self.assertEqual(self.read(os.path.join(self.cf, "scaling_min_freq")), "600000")
        # Quiet again (1st check -> wait, 2nd check -> eco)
        r = self.run_once(hour=1, now_s=1240)
        self.assertEqual(r.stdout.strip(), "balanced wait 0Mbps")
        r = self.run_once(hour=1, now_s=1300)
        self.assertEqual(r.stdout.strip(), "eco eco 0Mbps")
        # Morning (07:00) -> back to balanced
        r = self.run_once(hour=7, now_s=1360)
        self.assertEqual(r.stdout.strip(), "balanced normal 0Mbps")
        # Never touches scaling_max_freq (owned by i29-thermal)
        self.assertEqual(self.read(os.path.join(self.cf, "scaling_max_freq")), "800000")

    def test_thermal_max_freq_cap_preserved(self):
        self.write_default_sched()
        self.write(self.known, "1\n")
        self.write(os.path.join(self.cf, "scaling_max_freq"), "150000\n")
        self.run_once(hour=12, now_s=1000)
        self.assertEqual(self.read(os.path.join(self.cf, "scaling_max_freq")), "150000")
        self.assertEqual(self.read(os.path.join(self.cf, "scaling_min_freq")), "150000")

    def test_same_hour_disables_window(self):
        self.write(self.sched, "enabled=1\neco_start=5\neco_end=5\neco_profile=eco\nnormal_profile=performance\nidle_checks=1\n")
        self.write(self.known, "1\n")
        r = self.run_once(hour=5, now_s=1000)
        self.assertEqual(r.stdout.strip(), "performance normal 0Mbps")
        self.assertEqual(self.read(os.path.join(self.cf, "scaling_governor")), "performance")

    def test_invalid_config_rejected(self):
        self.write(self.sched, "enabled=1\neco_start=25\neco_end=7\n")
        self.write(self.known, "1\n")
        r = self.run_once(hour=2, now_s=1000)
        self.assertNotEqual(r.returncode, 0)

    def test_user_profile_overrides_normal_fallback(self):
        self.write_default_sched()
        self.write(self.profile, "performance\n")
        self.write(self.known, "1\n")
        r = self.run_once(hour=12, now_s=1000)
        self.assertEqual(r.stdout.strip(), "performance normal 0Mbps")
        self.assertEqual(self.read(os.path.join(self.cf, "scaling_governor")), "performance")

    def test_counter_reset_handled_gracefully(self):
        self.write_default_sched("idle_checks=1\n")
        self.write(self.known, "1\n")
        self.set_bytes(lan0_rx=500_000_000)
        self.run_once(hour=2, now_s=1000)
        # Simulated wrap/reset to 0
        self.set_bytes(lan0_rx=0)
        r = self.run_once(hour=2, now_s=1060)
        self.assertEqual(r.stdout.strip(), "eco eco 0Mbps")


if __name__ == "__main__":
    unittest.main()
