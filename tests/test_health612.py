#!/usr/bin/env python3
"""The health checks of tools/i29-health-guard.sh, on the Linux 6.12 image. The real script runs with sh in a
sandbox: /etc, /tmp, /sys, /proc and /var moved into a temporary folder, fake services, fake ps/pidof/wget/logger."""
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUTTON = os.path.join(ROOT, "research", "kernel-6.12", "files", "etc", "rc.button", "reset")
RESET = os.path.join(ROOT, "research", "kernel-6.12", "files", "usr", "sbin", "i29-factory-reset")
GUARD = os.path.join(ROOT, "tools", "i29-health-guard.sh")
WATCH = os.path.join(ROOT, "research", "kernel-6.12", "files", "usr", "sbin", "i29-net-watch")


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(path, mode)


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = self.d = self.tmp.name
        with open(GUARD, encoding="utf-8") as f:
            src = f.read()
        src = re.sub(r"(?<![\w.])/(etc|tmp|sys|proc|var)/", rf"{d}/\1/", src)    # first: {d} itself is under /tmp
        src = src.replace("PATH=/usr/sbin:/usr/bin:/sbin:/bin", f"PATH={d}/bin:/usr/bin:/bin", 1)
        write(os.path.join(d, "guard.sh"), src, 0o755)
        self.running = {"rpcd", "uhttpd", "dropbear", "i29prod", "i29-thermal"}
        self.exe("logger", f'echo "$*" >> "{d}/log"')
        self.exe("wget", f'echo "$*" >> "{d}/webhook"')
        self.exe("sync", "true")
        self.exe("pidof", f'grep -qx "$1" "{d}/running"')
        self.exe("ps", f'sed "s/^/ 1 root /" "{d}/running"')
        for svc in ("rpcd", "uhttpd", "dropbear", "i29prod", "i29-thermal"):
            write(os.path.join(d, "etc/rc.d/S50" + svc), "")
            write(os.path.join(d, "etc/init.d", svc), f'#!/bin/sh\necho "{svc} $1" >> "{d}/started"\n', 0o755)
        write(os.path.join(d, "etc/i29pro_webhook.url"), "https://example.invalid/hook\n")
        write(os.path.join(d, "proc/meminfo"), "MemAvailable:   60000 kB\n")
        write(os.path.join(d, "proc/modules"), "grx500_pae 40960 0 - Live 0x00000000\n")
        write(os.path.join(d, "etc/modules.d/40-grx500-switch"), "grx500-datapath\ngrx500-pae\n")
        os.makedirs(os.path.join(d, "tmp"))
        os.makedirs(os.path.join(d, "proc/sys/vm"))
        self.sensor("hwmon0", "wave600", 70)
        self.sensor("hwmon1", "grx500", 80)
        write(os.path.join(d, "etc/i29pro_platform"), "owrt\n")     # read by the reset button

    def iface(self, ifn, state):
        write(os.path.join(self.d, "sys/class/net", ifn, "operstate"), state + "\n")

    def exe(self, name, body):
        write(os.path.join(self.d, "bin", name), "#!/bin/sh\n" + body + "\n", 0o755)

    def sensor(self, hw, name, celsius):
        write(os.path.join(self.d, "sys/class/hwmon", hw, "name"), name + "\n")
        write(os.path.join(self.d, "sys/class/hwmon", hw, "temp1_input"), "%d\n" % (celsius * 1000))

    def run_guard(self):
        write(os.path.join(self.d, "running"), "\n".join(sorted(self.running)) + "\n")
        self.exe("uci", "exit 1")
        subprocess.run(["sh", os.path.join(self.d, "guard.sh")], check=True, timeout=60, capture_output=True)
        def read(n):
            p = os.path.join(self.d, n)
            if not os.path.exists(p):
                return ""
            with open(p, encoding="utf-8") as f:
                return f.read()
        return read("tmp/i29_health.alert").strip(), read("started"), read("webhook"), read("log")


class Health612(Sandbox):
    def test_all_good(self):
        alert, started, hook, log = self.run_guard()
        self.assertEqual((alert, started, hook), ("0", "", ""), log)

    def test_a_service_stopped_is_started_again(self):
        self.running.discard("rpcd")
        alert, started, hook, _ = self.run_guard()
        self.assertEqual(alert, "1")
        self.assertIn("rpcd start", started)
        self.assertIn("Core service rpcd was restarted", hook)

    def test_wifi_switched_off_by_the_heat_is_said_at_once(self):
        state = os.path.join(self.d, "tmp/i29-thermal.state")
        write(state, "off\n")
        alert, _, hook, _ = self.run_guard()
        self.assertEqual(alert, "1")
        with open(os.path.join(self.d, "tmp/i29_wifi.alert"), encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), "Wi-Fi: switched off, too hot")
        self.assertIn("Wi-Fi: switched off, too hot", hook)
        self.assertEqual(self.run_guard()[2], hook, "said once, not at each run")
        write(state, "normal\n")
        self.run_guard()
        self.assertFalse(os.path.exists(os.path.join(self.d, "tmp/i29_wifi.alert")), "cleared when the Wi-Fi is back")

    def test_settings_in_ram_only(self):
        mounts, uptime = (os.path.join(self.d, "proc", n) for n in ("mounts", "uptime"))
        ram = "tmpfs /tmp/root tmpfs rw 0 0\noverlayfs:/tmp/root / overlay rw 0 0\n"
        write(mounts, ram)
        write(uptime, "120.51 300.00\n")
        self.assertEqual(self.run_guard()[0], "0", "a new system prepares its storage in the first minutes")
        write(uptime, "400.51 900.00\n")
        alert, _, hook, _ = self.run_guard()
        self.assertEqual(alert, "1")
        self.assertIn("Settings in RAM only", hook)
        self.assertEqual(self.run_guard()[:3:2], ("1", hook), "the LED goes on, the message is sent once")
        write(mounts, "/dev/mtdblock9 /overlay jffs2 rw 0 0\noverlayfs:/overlay / overlay rw 0 0\n")
        self.assertEqual(self.run_guard()[0], "0")

    def test_network_that_stopped(self):
        """What i29-net-watch leaves: told while it lasts, and once after the restart"""
        stuck, kept, told = (os.path.join(self.d, n) for n in ("tmp/i29-net-watch.stuck", "etc/i29_net_stall.txt", "etc/i29_net_stall.told"))
        write(stuck, "Network: nothing leaves by lan0\n")
        alert, _, hook, _ = self.run_guard()
        self.assertEqual(alert, "1")
        self.assertIn("Network: nothing leaves by lan0", hook)
        os.remove(stuck)
        os.remove(os.path.join(self.d, "webhook"))
        os.remove(os.path.join(self.d, "tmp/i29_wh.ts"))
        write(kept, "Nothing left by lan0 for two minutes\n")
        self.assertEqual(self.run_guard()[::2], ("0", ""), "the reading alone: it did not restart the i29")
        write(kept, "Nothing left by lan0 for two minutes\nRestarted by i29-net-watch on 2026-12-24 at 00:05\n")
        alert, _, hook, log = self.run_guard()
        self.assertEqual(alert, "0")
        self.assertIn("the i29 restarted by itself on 2026-12-24 at 00:05", hook)
        self.assertTrue(os.path.exists(told) and not os.path.exists(kept), log)
        self.assertEqual(self.run_guard()[2], hook, "told once")
        # Another alert has just left: this one is said all the same, it will not come back
        write(kept, "Nothing left by lan0 for two minutes\nRestarted by i29-net-watch on 2026-12-25 at 01:10\n")
        os.remove(os.path.join(self.d, "tmp/i29_wh.ts"))
        self.running.discard("rpcd")
        hook = self.run_guard()[2]
        self.assertIn("Core service rpcd was restarted", hook)
        self.assertIn("the i29 restarted by itself on 2026-12-25 at 01:10", hook)

    def test_i29_thermal_is_kept_running(self):
        self.running.discard("i29-thermal")
        alert, started, hook, _ = self.run_guard()
        self.assertEqual(alert, "1")
        self.assertIn("i29-thermal start", started)

    def test_temperatures(self):
        self.sensor("hwmon0", "wave600", 96)
        alert, _, hook, _ = self.run_guard()
        self.assertEqual(alert, "1")
        self.assertIn("High Wi-Fi radio temperature: 96C", hook)
        self.sensor("hwmon0", "wave600", 70)
        self.sensor("hwmon1", "grx500", 116)
        os.remove(os.path.join(self.d, "tmp/i29_wh.ts"))
        alert, _, hook, _ = self.run_guard()
        self.assertEqual(alert, "1")
        self.assertIn("High processor temperature: 116C", hook)

    def test_offload_engine_missing(self):
        write(os.path.join(self.d, "proc/modules"), "")
        alert, _, hook, _ = self.run_guard()
        self.assertEqual(alert, "1")
        self.assertIn("grx500_pae not loaded", hook)

    def test_low_memory(self):
        write(os.path.join(self.d, "proc/meminfo"), "MemAvailable:   10000 kB\n")
        alert, _, hook, _ = self.run_guard()
        self.assertEqual(alert, "1")
        self.assertIn("Critical low RAM", hook)

    def test_one_webhook_per_half_hour(self):
        self.running -= {"rpcd", "uhttpd"}
        _, started, hook, _ = self.run_guard()
        self.assertIn("uhttpd start", started)
        self.assertEqual(hook.count("\n"), 1, "two problems, one message: the rate limit of the guard")

    def test_unknown_devices_last_500(self):
        write(os.path.join(self.d, "etc/i29pro_known_macs"), "02:00:00:00:00:01\n")
        seen = os.path.join(self.d, "tmp/i29_ids_seen.txt")
        write(seen, "".join("02:00:00:01:%02x:%02x\n" % divmod(i, 256) for i in range(500)))
        self.exe("iw", 'case "$*" in dev) printf "phy#1\\n\\tInterface phy1-ap0\\n" ;; *"station dump") '
                       'printf "Station 02:00:00:00:00:01 (on phy1-ap0)\\nStation 02:00:00:00:00:77 (on phy1-ap0)\\n" ;; esac')
        self.run_guard()
        log = self.run_guard()[3]
        with open(seen, encoding="utf-8") as f:
            lines = f.read().split()
        self.assertEqual((len(lines), lines[0], lines[-1]), (500, "02:00:00:01:00:01", "02:00:00:00:00:77"))
        self.assertEqual(log.count("Unknown Wi-Fi client"), 1, log)

    def test_firmware_sent_and_never_installed(self):
        for age, name, stays in ((60, "i29_fw_upload.bin", True), (1900, "i29_fw_upload.bin", False), (1900, "i29_fw_upload.bin.part", False),
                                 (1900, "i29_fw_apply.bin", True)):
            p = os.path.join(self.d, "tmp", name)
            write(p, "x")
            os.utime(p, (time.time() - age,) * 2)
            self.run_guard()
            self.assertEqual(os.path.exists(p), stays, (age, name))


class NetWatch(unittest.TestCase):
    """i29-net-watch on the files of a false i29. Queue 28 goes to lan0, 20 to lan1, 36 to the Wi-Fi"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = self.tmp.name
        self.drv = "sys/bus/platform/drivers/grx500-datapath/16700000.x/"
        for name, body in {"logger": 'echo "$*" >> "$I29_SYSROOT/log"', "reboot": 'echo "reboot $*" >> "$I29_SYSROOT/reboots"', "sync": "true",
                           "sleep": 'echo "$1" >> "$I29_SYSROOT/slept"',
                           "ip": 'case "$1" in route) [ -e "$I29_SYSROOT/no_gateway" ] || echo "default via 192.168.1.1 dev br-lan" ;; '
                                 'neigh) echo "$3 dev br-lan $(cat "$I29_SYSROOT/neighbour" 2>/dev/null || echo FAILED)" ;; esac',
                           "ping": '[ "$5" = 192.168.1.1 ] && [ -e "$I29_SYSROOT/answers" ]',
                           "logread": 'echo "hostapd: phy1-ap0: AP-STA-CONNECTED 58:d9:d5:00:00:17"; echo "ssid=Home sweet home"',
                           "ethtool": 'if [ "$1" = -a ]; then printf "Pause parameters for $2:\\nAutonegotiate:\\ton\\nRX:\\t\\toff\\nTX:\\t\\toff\\n'
                                      'RX negotiated:\\ton\\nTX negotiated:\\ton\\n\\n"; '
                                      'else printf "NIC statistics:\\n     gswip_rx_pause: 12\\n     gswip_tx_pause: 0\\n"; fi'}.items():
            write(os.path.join(self.d, "bin", name), "#!/bin/sh\n" + body + "\n", 0o755)
        self.put("proc/uptime", "49740.12 90000.00\n")
        self.put("proc/interrupts", "           CPU0\n 47:   8 grx500\n")
        self.put("proc/net/softnet_stat", "00000001 00000000\n")
        self.put("proc/driver/DMA1TX/chan_register", "----------DMA1TX chan 7---------------\nDMA_CCTRL=  00010f01\nDMA_CDBA=   242f8000\n"
                 "DMA_CDPTNR= 242f89f0\n----------DMA1TX chan 15---------------\nDMA_CCTRL=  00010f01\n")
        self.put(self.drv + "short_path", "level=3 lent=0 loans=5 refused=0 resent=5\n")
        for i in ("lan0", "lan1"):
            self.cable(i, 1)
        os.makedirs(os.path.join(self.d, "etc"))
        os.makedirs(os.path.join(self.d, "tmp"))
        self.queues()

    def put(self, name, text):
        write(os.path.join(self.d, name), text)

    def text(self, name):
        p = os.path.join(self.d, name)
        if not os.path.exists(p):
            return ""
        with open(p, encoding="utf-8") as f:
            return f.read()

    def cable(self, name, carrier):
        self.put("sys/class/net/%s/carrier" % name, "%d\n" % carrier)

    def queues(self, **waiting):
        """q28=(waiting, out)"""
        rows = {"q35": ("ep0", 0, 9), "q20": ("ep5", 0, 9), "q28": ("ep15", 0, 9), "q36": ("ep8", 0, 9)}
        rows.update({q: (rows[q][0],) + v for q, v in waiting.items()})
        self.put(self.drv + "queues", "".join("queue=%s to=%s limit=32 waiting=%d in=7 out=%d dropped=0,0,0,0 port_dropped=0,0,0,0\n" %
                                              (q[1:], to, n, out) for q, (to, n, out) in rows.items()) + "all waiting=0 dropped=0,0,0,0\n")

    def watch(self, *args):
        env = dict(os.environ, I29_SYSROOT=self.d, PATH=os.path.join(self.d, "bin") + ":/usr/bin:/bin")
        r = subprocess.run(["sh", WATCH] + list(args), env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return r.stdout

    def minutes(self, n):
        for _ in range(n):
            self.assertEqual(self.watch("--check"), "")

    def files(self):
        return sorted(os.path.relpath(os.path.join(p, f), self.d) for p, _, fs in os.walk(self.d) for f in fs if f != "slept")

    def test_reading_changes_nothing(self):
        before = self.files()
        out = self.watch()
        self.assertEqual(self.files(), before)
        for want in ("== first: ", "== 10 s later: ", "DMA1TX 7 CCTRL=00010f01 CDBA=242f8000 CDPTNR=242f89f0", "DMA1TX 15 CCTRL=00010f01",
                     "queue=28 to=ep15", "level=3 lent=0", "-- lan0 carrier=1", "\nAutonegotiate:on RX:off TX:off RXnegotiated:on TXnegotiated:on gswip_rx_pause:12 \n",
                     "47:   8 grx500", "== end"):
            self.assertIn(want, out)
        self.assertEqual(out.count("queue=28 "), 2)
        self.assertNotIn("gswip_tx_pause", out, "only what is not zero")
        self.assertNotRegex(out, "00:00:17|Home sweet")

    def test_queue_stuck_on_purpose(self):
        self.queues(q28=(37, 100), q20=(43, 200))
        self.minutes(2)
        self.assertEqual((self.text("reboots"), self.text("etc/i29_net_stall.txt")), ("", ""), "two readings are not enough")
        self.minutes(1)
        self.assertEqual(self.text("reboots").split("\n")[0], "reboot ")
        kept = self.text("etc/i29_net_stall.txt")
        self.assertRegex(kept, "^Nothing left by lan1 and lan0 for two minutes\n== first: ")
        self.assertRegex(kept, r"\nRestarted by i29-net-watch on 20\d\d-\d\d-\d\d at \d\d:\d\d\n$")
        self.assertIn("nothing has left by", self.text("log"))

    def test_frames_that_leave_are_no_stop(self):
        for i in range(6):
            self.queues(q28=(37, 100 + i), q20=(1, 5 + i))
            self.minutes(1)
        self.assertEqual((self.text("reboots"), self.text("log")), ("", ""))

    def test_empty_queue_in_between(self):
        for waiting in (3, 3, 0, 3, 3, 0):
            self.queues(q28=(waiting, 100))
            self.minutes(1)
        self.assertEqual((self.text("reboots"), self.text("log")), ("", ""))

    def test_other_reasons_to_wait(self):
        self.cable("lan1", 0)
        self.queues(q20=(43, 200), q36=(9, 50), q35=(9, 9))
        self.minutes(6)
        self.assertEqual((self.text("reboots"), self.text("log")), ("", ""), "a cable that is out, a Wi-Fi that is off")

    def test_the_gateway_answers(self):
        self.put("answers", "")
        self.queues(q20=(43, 200))
        self.minutes(5)
        self.assertEqual(self.text("reboots"), "", "one port alone is no reason to restart")
        self.assertEqual(self.text("tmp/i29-net-watch.stuck"), "Network: nothing leaves by lan1\n")
        self.assertEqual(self.text("slept"), "10\n", "one reading, not one each minute")
        self.queues()
        self.minutes(1)
        self.assertEqual(self.text("tmp/i29-net-watch.stuck"), "")
        self.assertIn("frames leave again", self.text("log"))

    def test_a_gateway_that_never_answers_a_ping(self):
        self.put("neighbour", "lladdr 58:d9:d5:00:00:01 REACHABLE\n")
        self.queues(q20=(43, 200))
        self.minutes(5)
        self.assertEqual(self.text("reboots"), "", "it tells its address: the i29 is still of use")
        self.put("neighbour", "lladdr 58:d9:d5:00:00:01 STALE\n")
        self.minutes(1)
        self.assertNotEqual(self.text("reboots"), "", "an old address proves nothing")

    def test_without_a_gateway(self):
        self.put("no_gateway", "")
        self.queues(q20=(43, 200))
        self.minutes(5)
        self.assertEqual(self.text("reboots"), "", "lan0 still works")
        self.queues(q20=(43, 200), q28=(37, 100))
        self.minutes(3)
        self.assertNotEqual(self.text("reboots"), "", "nothing leaves by any cable")

    def test_the_reading_is_for_root_only(self):
        self.queues(q28=(37, 100))
        self.minutes(3)
        self.assertEqual(os.stat(os.path.join(self.d, "etc/i29_net_stall.txt")).st_mode & 0o077, 0)

    def test_never_in_a_loop(self):
        self.put("proc/uptime", "3540.00 1.00\n")
        self.queues(q28=(37, 100))
        self.minutes(5)
        self.assertEqual(self.text("reboots"), "")
        self.put("proc/uptime", "3600.00 1.00\n")
        self.minutes(1)
        self.assertNotEqual(self.text("reboots"), "")

    def test_no_driver(self):
        shutil.rmtree(os.path.join(self.d, "sys/bus"))
        self.minutes(3)
        self.assertEqual(self.text("log"), "")


class Webhook(Sandbox):
    """An alert that could not leave is not lost, and one that a server may have is not sent again. What uclient-fetch
    prints and returns in each case was read on OpenWrt 25.12 (tests/integration/webhook612_it.sh uses the real one)."""

    def text(self, rel):
        p = os.path.join(self.d, rel)
        if not os.path.exists(p):
            return ""
        with open(p, encoding="utf-8") as f:
            return f.read().strip()

    def fetch(self, says="", code=0):
        self.exe("wget", f'echo "$*" >> "{self.d}/webhook"; [ -z "{says}" ] || echo "{says}" >&2; exit {code}')

    def no_connection(self):
        self.fetch("Failed to send request: Operation not permitted", 4)

    def test_waits_for_the_connection(self):
        self.no_connection()
        self.running -= {"rpcd", "uhttpd"}
        _, _, hook, log = self.run_guard()
        self.assertEqual(len(hook.splitlines()), 1, "one try in a run, whatever the number of alerts")
        self.assertRegex(self.text("tmp/i29_wh.wait"), r"^\d\d:\d\d Core service rpcd was restarted\n\d\d:\d\d Core service uhttpd was restarted$")
        self.assertEqual(self.text("tmp/i29_wh.ts"), "", "the half hour starts when a message leaves")
        self.assertIn("the alert waits", log)
        waits = self.text("tmp/i29_wh.wait")
        self.run_guard()
        self.assertEqual(self.text("tmp/i29_wh.wait"), waits, "still no connection: the same alerts are not added again")
        self.running |= {"rpcd", "uhttpd"}
        os.remove(os.path.join(self.d, "webhook"))
        self.fetch()
        _, _, hook, log = self.run_guard()
        self.assertEqual(len(hook.splitlines()), 1)
        self.assertIn("Late: " + waits.replace("\n", "; ") + '"', hook)
        self.assertEqual(self.text("tmp/i29_wh.wait"), "")
        self.assertIn("have left", log)
        self.assertNotIn("example.invalid", log, "the address is a secret")
        _, _, hook, _ = self.run_guard()
        self.assertEqual(len(hook.splitlines()), 1, "once")

    def test_five_wait_at_most(self):
        self.no_connection()
        for celsius in range(116, 124):
            self.sensor("hwmon1", "grx500", celsius)
            self.run_guard()
        lines = self.text("tmp/i29_wh.wait").splitlines()
        self.assertEqual([line[6:] for line in lines], ["High processor temperature: %dC" % c for c in range(116, 121)])

    def test_connection_watch_tells_it_afterwards(self):
        self.no_connection()
        self.exe("ping", "exit 1")
        write(os.path.join(self.d, "etc/i29pro_uplink.conf"), "enabled=1\nip1=192.0.2.1\nip2=\ninterval_s=60\n")
        write(os.path.join(self.d, "tmp/i29_uplink.fails"), "1\n")
        write(os.path.join(self.d, "running"), "")
        subprocess.run(["sh", os.path.join(self.d, "guard.sh"), "--led"], check=True, timeout=30, capture_output=True)
        self.assertIn("Uplink: no answer from 192.0.2.1", self.text("tmp/i29_wh.wait"))
        self.fetch()
        self.exe("ping", "exit 0")
        _, _, hook, _ = self.run_guard()
        self.assertRegex(hook.splitlines()[-1], r"Late: \d\d:\d\d Uplink: no answer from 192\.0\.2\.1")

    def test_a_server_that_may_have_it_is_not_asked_again(self):
        for says, code in (("", 4), ("", 8)):    # took the connection and stayed silent; answered 202, 404...
            self.fetch(says, code)
            for name in ("tmp/i29_wh.ts", "webhook"):
                if self.text(name):
                    os.remove(os.path.join(self.d, name))
            self.running.discard("rpcd")
            _, _, _, log = self.run_guard()
            self.assertIn("did not answer 200 or 204 (wget: %d)" % code, log)
            _, _, hook, _ = self.run_guard()
            self.assertEqual((len(hook.splitlines()), self.text("tmp/i29_wh.wait")), (1, ""), code)

    def test_certificate_refused_while_the_clock_is_wrong(self):
        self.fetch("SSL verify error: certificate is not yet valid", 5)
        self.running.discard("rpcd")
        self.run_guard()
        self.assertIn("Core service rpcd", self.text("tmp/i29_wh.wait"))

    def test_webhook_removed_meanwhile(self):
        self.no_connection()
        self.running.discard("rpcd")
        self.run_guard()
        self.running.add("rpcd")
        write(os.path.join(self.d, "etc/i29pro_webhook.url"), "")
        os.remove(os.path.join(self.d, "webhook"))
        _, _, hook, _ = self.run_guard()
        self.assertEqual((hook, self.text("tmp/i29_wh.wait")), ("", ""))



class ProSettings612(Sandbox):
    """What /pro/ saves on Linux 6.12 and the router has to do by itself: connection watch, weak clients (both from the
    LED cron line), and the short press of the reset button."""

    def led(self):
        r = subprocess.run(["sh", os.path.join(self.d, "guard.sh"), "--led"], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)

    def text(self, rel):
        p = os.path.join(self.d, rel)
        return open(p, encoding="utf-8").read().strip() if os.path.exists(p) else ""

    def test_uplink_off_pings_nothing(self):
        self.exe("ping", f'echo "$*" >> "{self.d}/pings"; exit 1')
        self.led()
        write(os.path.join(self.d, "etc/i29pro_uplink.conf"), "enabled=0\nip1=192.0.2.1\nip2=\ninterval_s=60\n")
        self.led()
        self.assertEqual((self.text("pings"), self.text("tmp/i29_uplink.alert")), ("", ""))

    def test_uplink_lost_then_back(self):
        state = os.path.join(self.d, "tmp/i29_uplink.state")
        write(os.path.join(self.d, "etc/i29pro_uplink.conf"), "enabled=1\nip1=192.0.2.1\nip2=192.0.2.2\ninterval_s=60\n")
        self.exe("ping", f'echo "$*" >> "{self.d}/pings"; exit 1')
        self.led()
        self.assertTrue(self.text("tmp/i29_uplink.state").startswith("down "))
        self.assertEqual(self.text("tmp/i29_uplink.alert"), "", "one check without an answer is not an alert")
        self.led()
        self.assertEqual(len(self.text("pings").splitlines()), 2, "not before the interval")
        write(state, "down 1000\n")
        self.led()
        self.assertEqual(self.text("tmp/i29_uplink.alert"), "Uplink: no answer from 192.0.2.1 192.0.2.2")
        self.assertEqual(len(self.text("webhook").splitlines()), 1, "one message, not one a minute")
        self.assertEqual(self.text("started"), "", "it warns, and restarts nothing")
        self.exe("ping", 'case "$*" in *192.0.2.2) exit 0 ;; esac; exit 1')    # the second target is enough
        write(state, "down 1000\n")
        self.led()
        self.assertEqual(self.text("tmp/i29_uplink.alert"), "")
        self.assertTrue(self.text("tmp/i29_uplink.state").startswith("up "))

    def watch(self, action, answers, more="interval_s=60"):
        """One pass of the watch, a minute later, with a Wi-Fi that "wifi down" and "wifi up" really stop and start"""
        write(os.path.join(self.d, "etc/i29pro_uplink.conf"), "enabled=1\nip1=192.0.2.1\nip2=\n%s\naction=%s\nfails_before_action=2\n" % (more, action))
        self.exe("ping", "exit %d" % (0 if answers else 1))
        self.exe("iw", f'[ ! -e "{self.d}/air" ] || printf "phy#1\\n\\tInterface phy1-ap0\\n"')
        self.exe("wifi", f'echo "$*" >> "{self.d}/wifi_cmds"; case "$1" in down) rm -f "{self.d}/air" ;; up) : > "{self.d}/air" ;; esac')
        state = os.path.join(self.d, "tmp/i29_uplink.state")
        if self.text("tmp/i29_uplink.state"):
            write(state, "%s %d\n" % (self.text("tmp/i29_uplink.state").split()[0], time.time() - 60))
        self.led()
        return self.text("wifi_cmds").split()

    def lose(self, action="wifi_off", **more):
        """The Wi-Fi is on, an address has answered, then none does, twice"""
        write(os.path.join(self.d, "air"), "")
        for answers in (True, False, False):
            r = self.watch(action, answers, **more)
        return r

    def test_uplink_wifi_off_then_on(self):
        write(os.path.join(self.d, "air"), "")
        self.assertEqual(self.watch("wifi_off", True), [])
        self.assertEqual(self.watch("wifi_off", False), [], "one check without an answer")
        self.assertEqual(self.watch("wifi_off", False), ["down"])
        self.assertEqual(self.text("tmp/i29_uplink.alert"), "Wi-Fi off, no answer from 192.0.2.1")
        self.assertEqual(len(self.text("webhook").splitlines()), 1)
        self.assertEqual(self.watch("wifi_off", False), ["down"], "it is off: nothing more to do")
        write(os.path.join(self.d, "air"), "")
        self.assertEqual(self.watch("wifi_off", False), ["down"] * 2, "a setting saved meanwhile had started it again")
        self.assertEqual(self.watch("wifi_off", True), ["down", "down", "up"])
        self.assertEqual((self.text("tmp/i29_uplink.alert"), os.path.exists(os.path.join(self.d, "tmp/i29_uplink.wifi_off"))), ("", False))
        self.assertEqual(self.watch("wifi_off", True), ["down", "down", "up"], "once")

    def test_uplink_wifi_off_is_looked_at_every_minute(self):
        self.lose()
        self.assertEqual(self.watch("wifi_off", True, "interval_s=3600"), ["down", "up"], "a Wi-Fi that is off does not wait an hour")

    def test_uplink_never_acts_before_an_answer(self):
        write(os.path.join(self.d, "air"), "")
        write(os.path.join(self.d, "proc/uptime"), "900.0 800.0\n")
        self.exe("reboot", f'echo rebooted >> "{self.d}/reboots"')
        for action in ("wifi_off", "reboot"):
            for _ in range(4):
                self.assertEqual(self.watch(action, False), [], "a wrong address: " + action)
        self.assertEqual((self.text("reboots"), self.text("tmp/i29_uplink.alert")), ("", "Uplink: no answer from 192.0.2.1"))

    def test_uplink_wifi_off_and_the_heat(self):
        self.assertEqual(self.lose(), ["down"])
        write(os.path.join(self.d, "tmp/i29-thermal.state"), "off\n")
        self.assertEqual(self.watch("wifi_off", True), ["down"], "too hot: i29-thermal switches it on later")
        self.assertFalse(os.path.exists(os.path.join(self.d, "tmp/i29_uplink.wifi_off")))

    def test_uplink_wifi_off_of_its_owner(self):
        self.assertEqual(self.watch("wifi_off", True), [])
        for answers in (False, False, False, True):
            self.assertEqual(self.watch("wifi_off", answers), [], "off before the outage: not ours to switch on")

    def test_uplink_setting_changed_while_the_wifi_is_off(self):
        for change in ("alert", "saved again", "none"):
            for f in ("wifi_cmds", "etc/i29pro_uplink.conf"):
                if self.text(f):
                    os.remove(os.path.join(self.d, f))
            self.assertEqual(self.lose(), ["down"], change)
            if change == "alert":
                self.watch("alert", False)
            elif change == "none":
                write(os.path.join(self.d, "etc/i29pro_uplink.conf"), "enabled=0\nip1=192.0.2.1\nip2=\ninterval_s=60\naction=wifi_off\n")
                self.led()
            else:
                os.remove(os.path.join(self.d, "tmp/i29_uplink.seen"))
                self.watch("wifi_off", False)
            self.assertEqual(self.text("wifi_cmds").split(), ["down", "up"], change)

    def test_uplink_waits_for_a_reload_under_way(self):
        self.lose()
        lock = os.path.join(self.d, "var/lock/i29-wifi-reload.lock")
        with subprocess.Popen(["flock", lock, "sh", "-c", "echo held; read x"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as held:
            held.stdout.readline()
            self.assertEqual(self.watch("wifi_off", True), ["down"], "the lock is held: not now")
            held.communicate("\n")
        self.assertEqual(self.watch("wifi_off", True), ["down", "up"], "a minute later")
        self.assertEqual(subprocess.run(["flock", "-n", lock, "true"]).returncode, 0, "the lock is given back")

    def test_uplink_reboot_antiloop(self):
        self.exe("reboot", f'echo rebooted >> "{self.d}/reboots"; exit 0')
        write(os.path.join(self.d, "proc/uptime"), "120.0 100.0\n")
        self.lose("reboot")
        self.assertEqual(self.text("reboots"), "", "no reboot before 600 s uptime")
        write(os.path.join(self.d, "proc/uptime"), "900.0 800.0\n")
        self.watch("reboot", False)
        self.assertEqual(len(self.text("reboots").splitlines()), 1, "one reboot allowed after 600 s uptime")
        self.watch("reboot", False)
        self.assertEqual(len(self.text("reboots").splitlines()), 1, "never reboot-loops")
        # After that restart the memory is empty, the file in the flash is not; the address answers once, which clears it
        for f in ("seen", "fails", "alert", "state"):
            os.remove(os.path.join(self.d, "tmp/i29_uplink." + f))
        for _ in range(4):
            self.watch("reboot", False)
        self.assertEqual(len(self.text("reboots").splitlines()), 1, "nor after the restart")
        self.watch("reboot", True)
        self.assertEqual(self.text("etc/i29_uplink_reboots"), "", "reboot guard clears when uplink recovers")
        self.assertEqual(self.text("wifi_cmds"), "", "the Wi-Fi is not touched")

    def test_uplink_no_reboot_that_cannot_be_written_down(self):
        self.exe("reboot", f'echo rebooted >> "{self.d}/reboots"; exit 0')
        write(os.path.join(self.d, "proc/uptime"), "900.0 800.0\n")
        self.lose("alert")
        os.mkdir(os.path.join(self.d, "etc/i29_uplink_reboots"))    # nothing can be written there, as in a full flash
        self.watch("reboot", False)
        self.assertEqual(self.text("reboots"), "")

    def weak(self, dbm):
        self.exe("iw", 'case "$*" in dev) printf "phy#1\\n\\tInterface phy1-ap0\\n" ;; *"station dump") '
                       'printf "Station 02:00:00:00:00:01 (on phy1-ap0)\\n\\tsignal:  \\t%s dBm\\n" "' + str(dbm) + '" ;; esac')
        self.exe("ubus", f'echo "$*" >> "{self.d}/ubus"')

    def test_weak_client(self):
        self.weak(-88)
        self.led()
        self.led()
        self.assertEqual(self.text("ubus"), "", "off by default")
        write(os.path.join(self.d, "etc/i29pro_loadbal.conf"), "enabled=1\nmax_clients=32\nkick_below_rssi=-85\n")
        self.led()
        self.assertEqual(self.text("ubus"), "", "one weak reading is not enough")
        self.weak(-80)
        self.led()
        self.weak(-88)
        self.led()
        self.assertEqual(self.text("ubus"), "", "not twice in a row")
        self.led()
        self.assertIn("call hostapd.phy1-ap0 del_client", self.text("ubus"))
        self.assertIn("02:00:00:00:00:01", self.text("ubus"))

    def test_weak_client_that_comes_back_as_weak(self):
        """It has nothing better: before T197 it lost the network every minute."""
        sent = lambda: len(self.text("ubus").splitlines())

        def at(uptime, dbm, checks=1):
            write(os.path.join(self.d, "proc/uptime"), f"{uptime}.00 1.00\n")
            self.weak(dbm)
            for _ in range(checks):
                self.led()
        write(os.path.join(self.d, "etc/i29pro_loadbal.conf"), "enabled=1\nmax_clients=32\nkick_below_rssi=-85\n")
        at(1000, -88, 2)
        self.assertEqual(sent(), 1)
        at(1100, -88, 5)
        self.assertEqual(sent(), 1, "back and still weak: it stays")
        at(9000, -88, 3)
        self.assertEqual(sent(), 1, "an hour changes nothing while it stays weak")
        at(9100, -80)
        at(9200, -88)
        self.assertEqual(sent(), 1, "weak once")
        at(9260, -88)
        self.assertEqual(sent(), 2, "heard well since, more than an hour ago: sent away again")
        at(9300, -80)
        at(9400, -88, 5)
        self.assertEqual(sent(), 2, "in and out of the threshold: once an hour at most")
        at(9260 + 3600, -88)
        self.assertEqual(sent(), 3)
        at(9260 + 3600 + 86399, -88, 2)
        self.assertEqual(sent(), 3)
        at(9260 + 3600 + 86400, -88)
        self.assertEqual(sent(), 4, "always weak: once a day")

    def test_weak_client_that_hostapd_does_not_know(self):
        write(os.path.join(self.d, "etc/i29pro_loadbal.conf"), "enabled=1\nmax_clients=32\nkick_below_rssi=-85\n")
        write(os.path.join(self.d, "proc/uptime"), "1000.00 1.00\n")
        self.weak(-88)
        self.exe("ubus", f'echo "$*" >> "{self.d}/ubus"; exit 4')
        for _ in range(3):
            self.led()
        self.assertEqual(len(self.text("ubus").splitlines()), 2, "a refused request does not count: asked again")
        self.assertNotIn("Weak client", self.text("log"))

    def button(self, seen, mode=None, action="released", board=None):
        d = self.d
        src = open(BUTTON, encoding="utf-8").read()
        src = re.sub(r"(?<![\w.}])/(etc|tmp|proc|dev|lib)/", rf"{d}/\1/", src)
        write(os.path.join(d, "button"), src)
        write(os.path.join(d, "lib/functions.sh"), "")
        write(os.path.join(d, "etc/diag.sh"), "set_state() { :; }\n")
        write(os.path.join(d, "proc/mounts"), "overlayfs:/overlay / overlay rw 0 0\n" + ("" if board else "/dev/mtdblock9 /overlay jffs2 rw 0 0\n"))
        write(os.path.join(d, "tmp/sysinfo/board_name"), (board or "tenda,i29-guard") + "\n")
        write(os.path.join(d, "dev/console"), "")
        for led in ("green_led", "red_led"):
            for f in ("trigger", "brightness"):
                if not os.path.exists(os.path.join(d, "sys/class/leds", led, f)):
                    write(os.path.join(d, "sys/class/leds", led, f), "none [default-on]\n" if f == "trigger" else "1\n")
        for c in ("reboot", "i29-factory-reset", "wifi", "i29-wifi-reload"):
            self.exe(c, f'echo "{c} $*" >> "{d}/calls"')
        self.exe("uci", f'echo "$*" >> "{d}/uci"; case "$*" in *get*radio0_[12].disabled) echo 1 ;; *get*radio0_[12]) echo wifi-iface ;; *get*) exit 1 ;; esac')
        if mode is not None:
            write(os.path.join(d, "etc/i29pro_button.mode"), mode + "\n")
        # procd runs the file as a command; sourced here, since "return" ends it
        subprocess.run(["sh", "-c", f'. "{d}/button"; '], timeout=20, check=True, env={
            "PATH": f"{d}/bin:/usr/bin:/bin", "ACTION": action, "SEEN": str(seen), "I29_SYSROOT": d})
        time.sleep(0.3)    # i29-factory-reset and wifi run in the background
        return self.text("calls")

    def test_button_short_press(self):
        self.assertEqual(self.button(1), "", "LEDs by default, no restart")
        self.assertEqual(self.text("sys/class/leds/green_led/trigger"), "none")
        self.assertEqual(self.button(1, "none"), "")
        self.assertEqual(self.button(1, "guest_wifi"), "i29-wifi-reload", "one reload at a time")
        self.assertEqual([x for x in self.text("uci").splitlines() if x.startswith("set ")],
                         ["set wireless.radio0_1.disabled=0"], "the guest network alone, not an added one, and none is made up")
        self.assertIn("reboot", self.button(1, "reboot"))

    def test_button_long_press(self):
        self.assertEqual(self.button(4, "reboot"), "", "3 to 5 s: nothing")
        self.assertEqual(self.button(6, "none").strip(), "i29-factory-reset yes")

    def test_button_long_press_without_overlay(self):
        self.assertEqual(self.button(6, "none", board="tenda,i29"), "", "RAM test image: nothing")
        self.assertEqual(self.button(6, "none", board="tenda,i29-guard").strip(), "i29-factory-reset yes",
                         "installed, but on settings in RAM: the way out")

    def factory_reset(self, *args, failing=(), copy=True):
        d = self.d
        src = re.sub(r"(?<![\w.}])/(tmp|dev)/(?!null)", rf"{d}/\1/", open(RESET, encoding="utf-8").read())
        write(os.path.join(d, "factory-reset"), src)
        for c in ("factoryreset", "mount", "mtd", "reboot") + (("i29-cfgbackup",) if copy else ()):
            self.exe(c, f'echo "{c} $*" >> "{d}/calls"' + ("; exit 1" if c in failing else ""))
        r = subprocess.run(["sh", os.path.join(d, "factory-reset"), *args], timeout=20, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           env={"PATH": f"{d}/bin:/usr/bin:/bin"}, encoding="utf-8")
        return r.returncode, r.stdout, self.text("calls").replace(d, "").splitlines()

    def test_factory_reset(self):
        rc, out, calls = self.factory_reset()
        self.assertEqual((rc, calls), (1, []), "not without yes")
        rc, out, calls = self.factory_reset("yes")
        self.assertEqual(calls, ["i29-cfgbackup forget", "factoryreset -y", "mount -o remount,ro /overlay", "mtd -q write /tmp/i29-blank rootfs_data", "reboot"],
                         "the copy goes first, the mark last")
        with open(os.path.join(self.d, "tmp/i29-blank"), "rb") as fh:
            self.assertEqual(fh.read(), b"\xde\xad\xc0\xde", "OpenWrt's end of file system mark")

    def test_factory_reset_goes_on(self):
        rc, out, calls = self.factory_reset("yes", failing=("i29-cfgbackup", "factoryreset", "mount", "mtd"))
        self.assertIn("STILL THERE", out)
        self.assertEqual((len(calls), calls[-1]), (5, "reboot"), "whatever fails, the rest is done")

    def test_factory_reset_without_copy(self):
        rc, out, calls = self.factory_reset("yes", copy=False)
        self.assertEqual((out, calls[0]), ("", "factoryreset -y"), "an image without a copy of the settings")


# "jsonfilter -e EXPR" and "-e NAME=EXPR" for the expressions of the guard, as the one of the image answers them (read on it,
# 2026-12-22). tests/integration/i29prod612_it.sh runs the guard with the real one.
JSONFILTER = r"""
import json, re, sys
def find(data, path):
    found = [data]
    for key, inner, want in re.findall(r'\.(\w+)|\[@([.\w]+)="([^"]*)"\]', path[1:]):
        if key:
            found = [n[key] for n in found if isinstance(n, dict) and key in n]
        else:
            found = [e for n in found if isinstance(n, list) for e in n if find(e, "@" + inner) == [want]]
    return found
try:
    data = json.load(sys.stdin)
except ValueError:
    sys.exit(126)
missing = 0
for arg in sys.argv[2::2]:
    name, path = re.fullmatch(r'(?:(\w+)=)?(@.*)', arg).groups()
    found = find(data, path)
    missing |= not found
    if name and found:
        print("export %s=%s; " % (name, r"\ ".join(str(int(v)) if isinstance(v, bool) else "'%s'" % v for v in found)), end="")
    elif not name:
        for v in found:
            print(json.dumps(v) if not isinstance(v, str) else v)
sys.exit(missing)
"""


class Wifi612(Sandbox):
    """Linux 6.12: netifd, hostapd and the interfaces say which networks are on the air. A missing one is warned about, never
    restarted."""

    def setUp(self):
        super().setUp()
        self.running.add("hostapd")
        with open(os.path.join(ROOT, "tests/fixtures/port612/owrt/cmd/ubus_call_network.wireless_status"), encoding="utf-8") as f:
            self.status = json.load(f)
        for radio in self.status.values():
            radio.update(autostart=True, disabled=False)
        self.hostapd = {}
        for ifn in ("phy0-ap0", "phy0-ap1", "phy1-ap0"):
            self.iface(ifn, "up")
            self.hostapd[ifn] = "ENABLED"
        write(os.path.join(self.d, "jsonfilter.py"), JSONFILTER)
        self.exe("jsonfilter", f'exec "{sys.executable}" "{self.d}/jsonfilter.py" "$@"')
        self.exe("ubus", f'cat "{self.d}/bus/$4.$5"')    # ubus -t N call OBJECT METHOD

    def twice(self, runs=2):
        """Two runs in a row: the alert, the message, what was restarted."""
        bus = os.path.join(self.d, "bus")
        shutil.rmtree(bus, ignore_errors=True)
        if self.status is not None:
            write(os.path.join(bus, "network.wireless.status"), json.dumps(self.status))
        for ifn, state in self.hostapd.items():
            write(os.path.join(bus, "hostapd.%s.get_status" % ifn), json.dumps({"driver": "nl80211", "status": state}))
        for name in ("tmp/i29_wh.ts", "webhook"):    # one message per half hour is another test's subject
            if os.path.exists(os.path.join(self.d, name)):
                os.remove(os.path.join(self.d, name))
        for _ in range(runs):
            alert, started, hook, self.log = self.run_guard()
        message = ""
        if os.path.exists(os.path.join(self.d, "tmp/i29_wifi.alert")):
            with open(os.path.join(self.d, "tmp/i29_wifi.alert"), encoding="utf-8") as f:
                message = f.read().strip()
        self.assertEqual(started, "", "detect and warn only: nothing is restarted")
        self.assertEqual(alert, "1" if message else "0")
        if message:
            self.assertIn(message, hook)
        return message

    def test_all_on_the_air(self):
        self.assertEqual(self.twice(), "")

    def test_band_that_netifd_gave_up(self):
        self.status["radio1"].update(up=False, retry_setup_failed=True)
        self.status["radio1"]["interfaces"][0].pop("ifname")
        self.assertEqual(self.twice(1), "", "one run: the driver may be starting its firmware again")
        self.assertEqual(self.twice(1), "Wi-Fi: 5 GHz down")

    def test_network_that_the_driver_lost(self):
        # cfg80211_stop_iface() of a failed recovery: hostapd still says ENABLED, only the interface knows
        self.iface("phy0-ap1", "down")
        self.assertEqual(self.twice(), "Wi-Fi: 2.4 GHz without phy0-ap1")
        self.iface("phy0-ap0", "down")
        self.assertEqual(self.twice(), "Wi-Fi: 2.4 GHz down")
        self.iface("phy0-ap0", "up")
        self.iface("phy0-ap1", "up")
        self.assertEqual(self.twice(1), "")
        self.assertIn("Wi-Fi back", self.log)

    def test_hostapd_stopped(self):
        self.running.discard("hostapd")
        self.hostapd = {}
        self.assertEqual(self.twice(), "Wi-Fi: hostapd stopped, 2.4 GHz down, 5 GHz down")

    def test_hostapd_does_not_transmit(self):
        self.hostapd["phy1-ap0"] = "DISABLED"
        self.assertEqual(self.twice(), "Wi-Fi: 5 GHz down")

    def test_listening_for_radar_gets_more_time(self):
        self.hostapd["phy1-ap0"] = "DFS"
        self.iface("phy1-ap0", "down")
        self.assertEqual(self.twice(3), "", "up to 10 min on some channels")
        self.assertEqual(self.twice(1), "Wi-Fi: 5 GHz down", "but not for ever")

    def test_switched_off_is_not_an_alert(self):
        self.status["radio0"].update(up=False, disabled=True)
        self.status["radio1"].update(up=False, autostart=False)    # "wifi down radio1"
        self.hostapd = {}
        self.assertEqual(self.twice(), "")
        # every network of a band switched off one by one, as the Wi-Fi schedule does: netifd leaves them out
        self.status["radio1"].update(autostart=True, interfaces=[])
        self.assertEqual(self.twice(), "")

    def test_netifd_does_not_answer(self):
        self.status = None
        self.assertEqual(self.twice(), "", "not judged")


class Rescue612(Sandbox):
    """The rescue system in the flash, read once a day with the checks of the boot guard (T260)."""
    ALERT = "Rescue system damaged, no update before a repair"

    def setUp(self):
        super().setUp()
        self.running.add("hostapd")
        self.exe("gzip", f'echo read >> "{self.d}/reads"; exec /usr/bin/env -i PATH=/usr/bin:/bin gzip "$@"')
        # that of BusyBox, tried in tests/integration/i29prod612_it.sh: -v [-n 4] -e, one byte after the other
        self.exe("hexdump", 'case "$*" in *"-n 4 "*) head -c 4 | od -An -v -tx1 ;; *) od -An -v -tx1 | tr -d " \\n" ;; esac')
        write(os.path.join(self.d, "proc/mtd"), 'dev:    size   erasesize  name\n'
              'mtd4: 00020000 00010000 "guard"\nmtd5: 002f0000 00010000 "rescue"\nmtd6: 00bd0000 00010000 "main"\n')
        self.content = os.urandom(3000) + b"\0\n\xff" * 500
        self.flash(self.image())
        env = mock.patch.dict(os.environ, {"I29_DEV": os.path.join(self.d, "dev")})
        env.start()
        self.addCleanup(env.stop)

    def image(self, size=None):
        """What mkimage writes: the checksum of the header is the one of a header that has none."""
        size = len(self.content) if size is None else size
        read = bytes(self.content).ljust(0x2f0000 - 64, b"\xff")[:size]     # so that only its size is wrong
        head = struct.pack(">IIIIIII4B32s", 0x27051956, 0, 0, size, 0x80002000, 0x80002000, zlib.crc32(read), 5, 5, 2, 3, b"i29 rescue")
        return bytearray(head[:4] + struct.pack(">I", zlib.crc32(head)) + head[8:] + self.content)

    def flash(self, data, room=0x2f0000):
        os.makedirs(os.path.join(self.d, "dev"), exist_ok=True)
        with open(os.path.join(self.d, "dev/mtd5"), "wb") as f:
            f.write(bytes(data).ljust(room, b"\xff"))

    def at(self, seconds):
        """A run, so long after the start: (LED alert, message kept for /pro/, webhook), and whether the flash was read."""
        write(os.path.join(self.d, "proc/uptime"), "%d.00 1.00\n" % seconds)
        reads, kept = (os.path.join(self.d, n) for n in ("reads", "tmp/i29_rescue.alert"))
        if os.path.exists(reads):
            os.remove(reads)
        alert, _, hook, self.log = self.run_guard()
        message = ""
        if os.path.exists(kept):
            with open(kept, encoding="utf-8") as f:
                message = f.read().strip()
        self.assertEqual(alert, "1" if message else "0", self.log)
        self.assertEqual(self.ALERT in hook, bool(message) or self.told, hook)
        self.told |= bool(message)
        self.assertLessEqual(sum(self.ALERT in line for line in hook.splitlines()), 1, "said once")
        self.assertIn(message, ("", self.ALERT))
        return bool(message), os.path.exists(reads)

    told = False

    def test_good_and_read_once_a_day(self):
        self.assertEqual(self.at(300), (False, True))
        self.assertEqual(self.at(600), (False, False), "not read at each run")
        self.assertEqual(self.at(300 + 86399), (False, False))
        self.assertEqual(self.at(300 + 86400), (False, True), "a day later")

    def test_damaged_since_and_repaired(self):
        self.assertEqual(self.at(300), (False, True))
        good = self.image()
        bad = bytearray(good)
        bad[64 + 2222] ^= 1        # one bit
        self.flash(bad)
        self.assertEqual(self.at(86800), (False, True), "one bad reading is not enough")
        self.assertEqual(self.at(87100), (True, True), "read again at the next run")
        self.assertEqual(self.at(87400), (True, False))
        self.flash(good)
        self.assertEqual(self.at(87100 + 86400), (False, True), "gone after a repair")

    def test_one_bad_reading(self):
        self.flash(self.image()[:-2])
        self.assertEqual(self.at(300), (False, True))
        self.flash(self.image())
        self.assertEqual(self.at(600), (False, True))
        self.assertEqual(self.at(900), (False, False), "good: nothing said, and nothing more to read today")

    def test_everything_that_the_boot_guard_refuses(self):
        name = self.image()
        name[40] ^= 1               # in the header, outside what is read of it
        end = self.image()
        end[-1] ^= 0x80
        for what, data, room in (("erased", b"", 0x2f0000), ("name", name, 0x2f0000), ("last byte", end, 0x2f0000),
                                 ("empty content", self.image(0), 0x2f0000), ("larger than its place", self.image(0x2f0000 - 63), 0x2f0000),
                                 ("size of 4 GiB", self.image(0xffffffff), 0x2f0000), ("cut header", self.image()[:40], 0),
                                 ("cut before the size", self.image()[:10], 0),
                                 ("cannot be read", None, 0)):
            with self.subTest(what):
                for left in ("tmp/i29_rescue.state", "tmp/i29_rescue.alert", "tmp/i29_wh.ts", "webhook", "dev/mtd5"):
                    if os.path.exists(os.path.join(self.d, left)):
                        os.remove(os.path.join(self.d, left))
                self.told = False
                if data is not None:
                    self.flash(data, room)
                self.assertFalse(self.at(300)[0])
                self.assertTrue(self.at(600)[0])

    def test_largest_that_fits(self):
        self.content = os.urandom(0x2f0000 - 64)
        self.flash(self.image())
        self.assertEqual((self.at(300)[0], self.at(600)[0]), (False, False))

    def test_flash_layout_of_tenda(self):
        write(os.path.join(self.d, "proc/mtd"), 'dev:    size   erasesize  name\nmtd5: 002f0000 00010000 "rootfs"\n')
        self.flash(b"")
        self.assertEqual((self.at(300), self.at(600)), ((False, False), (False, False)))


if __name__ == "__main__":
    unittest.main()
