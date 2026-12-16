#!/usr/bin/env python3
"""LED rules of tools/i29-health-guard.sh (--led, --locate), run with sh on a fake /sys, /tmp and ping."""
import os
import re
import subprocess
import tempfile
import time
import unittest

GUARD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "i29-health-guard.sh")
TRIGGERS = ("none", "timer", "default-on", "netdev")
PING = "gateway: 3 packets transmitted, 3 packets received\n---PING_SPLIT---\n3 packets transmitted, %d packets received, x%% loss\n"


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class LedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = self.d = self.tmp.name
        self.led = os.path.join(d, "sys/class/leds/green_led")
        self.led2 = os.path.join(d, "sys/class/leds/red_led")
        for sub in ("sys/class/leds/green_led", "sys/class/leds/red_led", "sys/class/net/eth1",
                    "sys/class/net/eth0_4", "tmp", "bin"):
            os.makedirs(os.path.join(d, sub))
        self.online = os.path.join(d, "online")
        self.hook = os.path.join(d, "hook")
        self.exe("ping", f'echo x >> "{d}/pings"; [ -f "{self.hook}" ] && sh "{self.hook}"; [ -f "{self.online}" ]')
        self.exe("logger", f'echo "$*" >> "{d}/log"')
        src = read(GUARD)
        src = src.replace("PATH=/usr/sbin:/usr/bin:/sbin:/bin", f"PATH={d}/bin:/usr/sbin:/usr/bin:/sbin:/bin", 1)
        src = re.sub(r"/sys/class/(leds|net)", rf"{d}/sys/class/\1", src)
        src = re.sub(r"/tmp/i29_", f"{d}/tmp/i29_", src)
        self.script = os.path.join(d, "guard.sh")
        write(self.script, src)
        self.set_led("timer", 0)
        self.set_led("none", 0, self.led2)
        self.cable("eth1", 1000)
        self.cable("eth0_4", None)

    def cable(self, port, speed):
        write(os.path.join(self.d, "sys/class/net", port, "carrier"), "1\n" if speed else "0\n")
        write(os.path.join(self.d, "sys/class/net", port, "speed"), f"{speed or 10}\n")

    def exe(self, name, body):
        p = os.path.join(self.d, "bin", name)
        write(p, "#!/bin/sh\n" + body + "\n")
        os.chmod(p, 0o755)

    def set_led(self, trigger, brightness, led=None):
        with open(os.path.join(led or self.led, "trigger"), "w") as f:
            f.write(" ".join(f"[{t}]" if t == trigger else t for t in TRIGGERS) + "\n")
        with open(os.path.join(led or self.led, "brightness"), "w") as f:
            f.write(f"{brightness}\n")

    def trigger(self, led=None):
        return re.search(r"\[(.*)\]", read(os.path.join(led or self.led, "trigger"))).group(1)

    def net(self, up):
        if up:
            write(self.online, "")
        elif os.path.exists(self.online):
            os.remove(self.online)

    def ping_file(self, received, age=0):
        p = os.path.join(self.d, "tmp/i29_ping.txt")
        write(p, PING % received)
        os.utime(p, (time.time() - age,) * 2)

    def settle(self):  # what the kernel does: the written name becomes the selected one
        for led in (self.led, self.led2):
            raw = read(os.path.join(led, "trigger")).strip()
            if raw in TRIGGERS:
                self.set_led(raw, 0 if raw == "none" else 1, led)

    def run_led(self):
        subprocess.run(["sh", self.script, "--led"], check=True, timeout=30)
        self.settle()
        return self.trigger()

    def alert(self):
        self.ping_file(3)
        self.run_led()
        return self.trigger(self.led2)

    def pings(self):
        p = os.path.join(self.d, "pings")
        return len(read(p).splitlines()) if os.path.exists(p) else 0

    def test_boot_with_internet_turns_solid(self):
        self.ping_file(3)
        self.assertEqual(self.run_led(), "default-on")
        self.assertEqual(self.pings(), 0, "the result of i29prod is enough")

    def test_boot_without_internet_keeps_blinking(self):
        for _ in range(3):
            self.assertEqual(self.run_led(), "timer")

    def test_loss_needs_two_failures_then_recovers(self):
        self.set_led("default-on", 1)
        self.ping_file(0)
        self.assertEqual(self.run_led(), "default-on")
        self.assertEqual(self.run_led(), "timer")
        self.ping_file(2)
        self.assertEqual(self.run_led(), "default-on")

    def test_one_failure_between_successes_is_ignored(self):
        self.set_led("default-on", 1)
        for received in (0, 3, 0, 3):
            self.ping_file(received)
            self.assertEqual(self.run_led(), "default-on")

    def test_another_host_answers(self):
        self.set_led("default-on", 1)
        self.ping_file(0)
        self.net(True)
        for _ in range(3):
            self.assertEqual(self.run_led(), "default-on")

    def test_old_result_is_not_trusted(self):
        self.set_led("default-on", 1)
        self.ping_file(3, age=600)
        self.run_led()
        self.assertEqual(self.run_led(), "timer")

    def test_gateway_answer_is_not_internet(self):
        self.set_led("default-on", 1)
        self.ping_file(0)
        self.run_led()
        self.assertEqual(self.run_led(), "timer")

    def test_led_switched_off_stays_off(self):
        self.set_led("none", 0)
        for up in (False, False, False, True):
            self.net(up)
            self.assertEqual(self.run_led(), "none")

    def test_night_schedule_during_the_pings_wins(self):
        self.set_led("default-on", 1)
        self.run_led()
        led = self.led
        write(
            self.hook,
            f'echo "[none] timer default-on netdev" > "{led}/trigger"; echo 0 > "{led}/brightness"\n')
        self.assertEqual(self.run_led(), "none")

    def test_led_lit_by_the_button_still_signals_a_loss(self):
        self.set_led("none", 1)
        self.run_led()
        self.assertEqual(self.run_led(), "timer")

    def test_alert_led_follows_the_cable(self):
        self.assertEqual(self.alert(), "none")
        self.cable("eth1", 100)
        self.assertEqual(self.alert(), "default-on")
        self.cable("eth1", None)
        self.assertEqual(self.alert(), "default-on", "no cable at all")
        self.cable("eth0_4", 1000)
        self.assertEqual(self.alert(), "none", "gigabit on the other socket")

    def test_health_alert_blinks_and_wins_over_the_cable(self):
        self.cable("eth1", 100)
        write(os.path.join(self.d, "tmp/i29_health.alert"), "1\n")
        self.assertEqual(self.alert(), "timer")
        write(os.path.join(self.d, "tmp/i29_health.alert"), "0\n")
        self.assertEqual(self.alert(), "default-on")

    def test_slow_cable_is_quiet_at_night(self):
        self.cable("eth1", 100)
        self.set_led("none", 0)
        self.assertEqual(self.alert(), "none")

    def locate(self, during=None):
        env = dict(os.environ, I29_LOCATE_SEC="2")
        p = subprocess.Popen(["sh", self.script, "--locate"], env=env)
        time.sleep(1)
        self.settle()
        self.assertEqual((self.trigger(), self.trigger(self.led2)), ("timer", "timer"))
        if during:
            during()
        self.assertEqual(p.wait(timeout=30), 0)
        self.settle()
        return self.trigger(), self.trigger(self.led2)

    def test_locate_then_back_to_solid(self):
        self.set_led("default-on", 1)
        self.cable("eth1", 100)
        self.assertEqual(self.locate(), ("default-on", "default-on"))

    def test_locate_at_night_then_dark_again(self):
        self.set_led("none", 0)
        self.assertEqual(self.locate(), ("none", "none"))

    def test_the_minute_check_leaves_locate_alone(self):
        self.set_led("default-on", 1)

        def check():
            self.ping_file(3)
            self.run_led()
            self.assertEqual((self.trigger(), self.trigger(self.led2)), ("timer", "timer"))
        self.assertEqual(self.locate(check), ("default-on", "none"))

    def test_night_schedule_during_locate_wins(self):
        self.set_led("default-on", 1)
        self.assertEqual(self.locate(lambda: self.set_led("none", 0)), ("none", "none"))

    def test_flag_of_a_killed_locate_expires(self):
        flag = os.path.join(self.d, "tmp/i29_locate")
        write(flag, "")
        os.utime(flag, (time.time() - 300,) * 2)
        self.ping_file(3)
        self.assertEqual(self.run_led(), "default-on")


if __name__ == "__main__":
    unittest.main()
