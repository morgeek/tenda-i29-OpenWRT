#!/usr/bin/env python3
"""The Wi-Fi schedule of /pro/, and its 2FA, through a real power cut, on OpenWrt 25.12 / Linux 6.12 in a virtual machine.

    python3 tests/vm/schedule612_vm.py [--cache DIR] [--old | --totp | --notime | --watch | --mode]      # needs what wifi612_vm.py needs, and root (UDP port 123)

Real: crond, ntpd and its hotplug call, uci, netifd, hostapd on simulated radios (mac80211_hwsim), and the cut (the machine
is killed). The time comes from a small NTP server here, that says the hour the test wants. The machine starts again with the
hour of the cut, as the i29 does without a clock of its own.
--old: the repository given by I29_REPO_ROOT has no i29-wifi-schedule; the Wi-Fi is then expected to stay off (the defect).
--totp: 2FA instead of the schedule: a start without network time, then with it.
--notime: the power comes back in the night and no server gives the time: 15 minutes, for the 11 of the real ntpd.
--watch: Connection Watch that acts (F8), with the commands of trial E95: the Wi-Fi off while nothing answers, then one restart of
the machine and no second one. 35 minutes: it never restarts in the first ten after a start.
--mode: the access point becomes a router (F12) and the power goes before anybody confirms, then after: what comes back.
"""
import argparse
import base64
import calendar
import hashlib
import hmac
import json
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wifi612_vm as w  # noqa: E402


class Clock:
    """An NTP server at any hour."""

    def __init__(self):
        self.offset = 0
        self.asked = 0
        self.mute = False
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.s.bind(("127.0.0.1", 123))
        threading.Thread(target=self.run, daemon=True).start()

    def set(self, text):
        self.offset = calendar.timegm(time.strptime(text, "%Y-%m-%d %H:%M:%S")) - time.time()

    def now(self):
        return time.time() + self.offset

    def run(self):
        while True:
            q, who = self.s.recvfrom(512)
            if self.mute:
                continue
            t = self.now() + 2208988800
            ts = struct.pack("!II", int(t), int((t % 1) * 2 ** 32))
            self.s.sendto(struct.pack("!BBbb", 0x24, 2, 6, -20) + bytes(8) + b"\x7f\0\0\1" + ts + q[40:48] + ts + ts, who)
            self.asked += 1


class VM(w.VM):
    """A machine that starts at a given hour, as the i29 has no clock of its own."""

    def __init__(self, work, image, rtc):
        # A second socket, with nothing at the other end
        super().__init__(work, image, "-rtc", "base=" + rtc, "-netdev", "hubport,id=m,hubid=1", "-device", "virtio-net-pci,netdev=m")

    def cut(self):
        self.p.kill()
        self.p.wait()
        self.off()

    def wait_ssh(self):
        for _ in range(90):
            if self.sh("true", quiet=True) is not None:
                return
            time.sleep(2)
        raise SystemExit("no SSH. Its console:\n" + self.text[-3000:])


# The sockets have the names of the i29
PORTS = """cat > /etc/init.d/ports <<'E'
#!/bin/sh /etc/rc.common
START=08
boot() { for n in 0 1; do ip link set eth$n down; ip link set eth$n name lan$n; done; }
E
chmod 755 /etc/init.d/ports; /etc/init.d/ports enable; /etc/init.d/i29-rollback enable
uci -q delete network.@device[0].ports; uci add_list network.@device[0].ports=lan0; uci add_list network.@device[0].ports=lan1
uci -q delete network.wan; uci -q delete network.wan6; uci commit network; /usr/sbin/i29-mode services"""   # a PC with two sockets starts as a router
KEPT = "uci export network; uci export dhcp; uci export firewall; uci export wireless; ls /etc/rc.d | grep -v ports; ls /etc/sysctl.d; ps w | grep -q '[/]usr/sbin/odhcpd' && echo ANNOUNCES"     # not pidof: a script of that name runs for a moment at each start
CALL = "echo '%s' | lua /usr/libexec/rpcd/i29pro call %s"


def mode(vm, restart):
    """Access point, router, and the power cut in between. The router has no SSH on the side of the box: read at the console."""
    def typed(cmd, timeout=60):
        if "root@" not in vm.text[-200:]:
            vm.s.sendall(b"\n")
            time.sleep(3)
        at = len(vm.text)
        vm.s.sendall(("\n%s; echo THE$((20+9))END\n" % cmd).encode())
        end = time.time() + timeout
        while time.time() < end and "THE29END" not in vm.text[at:]:
            time.sleep(0.5)
        return vm.text[at:].replace("\r", "")

    def becomes_router():
        end = time.time() + 120
        while time.time() < end:
            out = typed("cat /tmp/i29_mode.now; ip -4 -o addr show; pidof dnsmasq >/dev/null && echo SERVES")
            if re.search(r"(?m)^router$", out) and " 192.168.10.1/" in out and re.search(r"lan0 +inet 192\.168\.1\.\d+/", out) and re.search("(?m)^SERVES$", out):
                return True
            time.sleep(3)
        print(out)
        return False

    w.no_dhcp_server(vm)
    vm.sh(PORTS)
    vm.restart()
    before = vm.sh(KEPT)
    want = {"mode": "router", "wan_port": "lan0", "wan_proto": "dhcp", "lan_ip": "192.168.10.1", "lan_mask": "255.255.255.0"}
    now = vm.rpc("getNetworkOverview").get("device_mode", {})
    w.check("lan0" in before and now.get("mode") == "ap", "an access point on two sockets: %s" % now.get("mode"))
    for confirmed in (False, True):
        print("=== a router, %s, and the power goes" % ("confirmed" if confirmed else "which nobody has confirmed"), flush=True)
        r = vm.rpc("setDeviceMode", want)
        w.check(r.get("ok") is True, "/pro/ makes it a router%s" % ("" if r.get("ok") else ": %s" % r))
        if not w.check(becomes_router(), "its own network, an address from the box, a DHCP server"):
            return
        if confirmed:
            w.check('"ok":true' in typed(CALL % ('{"action":"confirm"}', "configGuard")), "confirmed")
        time.sleep(10)
        vm = restart("2027-01-10T12:30:00")
        if confirmed:
            w.check(vm.console(r"Please press Enter to activate this console", 400) and becomes_router(), "it starts as a router")
            out = typed(CALL % (json.dumps(dict(now["profiles"]["ap"], mode="ap")), "setDeviceMode"))    # the form of /pro/ holds what it was
            w.check('"ok":true' in out, "an access point again%s" % ("" if '"ok":true' in out else ": " + out))
        vm.wait_ssh()
        now_ap = vm.until("cat /tmp/i29_mode.now", "^ap$", 120)     # written last, once the services are those of this mode
        after = vm.sh(KEPT)
        if not w.check(after == before and now_ap is not None, "the access point as before, to the letter%s" % ("" if confirmed else ": the power cut has said no")):
            old, new = before.splitlines(), after.splitlines()
            print("\n".join(["- " + line for line in old if line not in new] + ["+ " + line for line in new if line not in old]) + "\n" + vm.sh("logread | grep -i 'i29-rollback'"))


def code(secret, now):
    """What the phone shows (RFC 6238)."""
    h = hmac.new(base64.b32decode(secret), struct.pack("!Q", int(now // 30)), hashlib.sha1).digest()
    return "%06d" % ((struct.unpack("!I", h[h[19] & 15:][:4])[0] & 0x7fffffff) % 1000000)


def totp(vm, clock, restart):
    vm.sh("uci set system.@system[0].timezone='CET-1CEST,M3.5.0,M10.5.0/3'; uci commit system; /etc/init.d/system restart; /etc/init.d/sysntpd restart")
    w.check(vm.until("ls /tmp/i29_time_known", "^/tmp/i29_time_known$", 90) is not None, "the network gives the time")
    secret = vm.rpc("manageTotp", {"action": "setup"}).get("secret", "")
    r = vm.rpc("manageTotp", {"action": "enable", "code": code(secret, clock.now())}) if secret else {}
    w.check(r.get("ok") is True, "2FA switched on: %s" % r)
    vm.sh("sync")

    print("=== power cut, then no Internet", flush=True)
    clock.mute = True
    clock.set("2027-01-11 09:00:00")
    vm = restart("2027-01-10T12:30:00")
    w.check(vm.rpc("getTotpStatus").get("clock_unset") is True, "the page is told that the time is not known")
    r = vm.rpc("manageTotp", {"action": "verify", "code": code(secret, clock.now())})
    w.check(r.get("verified") is False and r.get("clock_unset") is True, "the right code is refused, and why is said: %s" % r)
    local = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(clock.now() + 3600))     # Paris, in winter
    print("      date -s \"%s\" -> %s" % (local, vm.sh('date -s "%s"' % local)))
    r = vm.rpc("manageTotp", {"action": "verify", "code": code(secret, clock.now())})
    w.check(r.get("verified") is True, "time set by SSH as the page says: the code is accepted: %s" % r)
    vm.sh("sync")

    print("=== power cut, with Internet", flush=True)
    clock.mute = False
    clock.set("2027-01-12 09:00:00")
    vm = restart("2027-01-11T09:05:00")
    w.check(vm.until("ls /tmp/i29_time_known", "^/tmp/i29_time_known$", 120) is not None and "clock_unset" not in vm.rpc("getTotpStatus"), "the time is known again")
    r = vm.rpc("manageTotp", {"action": "verify", "code": code(secret, clock.now())})
    w.check(r.get("verified") is True, "the code is accepted without doing anything: %s" % r)


ON_AIR = "iw dev | grep -c 'ssid Maison'"
UPTIME = "cut -d. -f1 /proc/uptime"


def watch(vm):
    """The address that is watched is one of the machine's own, given and taken away: nothing else changes, and SSH stays."""
    there, gone = "ip addr add 192.0.2.1/32 dev lo", "ip addr del 192.0.2.1/32 dev lo"
    ask = {"enabled": True, "ip1": "192.0.2.1", "ip2": "", "interval_s": 60, "fails_before_action": 2}
    seen = "ls /tmp/i29_uplink.seen"

    def alerts():
        return " / ".join(vm.rpc("getHealth").get("alerts") or [])

    print("=== the Wi-Fi off until one answers", flush=True)
    r = vm.rpc("setUplinkWatchdog", {**ask, "action": "wifi_off"})
    w.check(r.get("ok") is False and "No answer" in r.get("error", ""), "an address that does not answer now is refused: %s" % r)
    vm.sh(there)
    w.check(vm.rpc("setUplinkWatchdog", {**ask, "action": "wifi_off"}).get("ok") is True, "one that answers is taken")
    w.check(vm.until(seen, "^/tmp/i29_uplink.seen$", 90) is not None and vm.sh(ON_AIR) == "2", "crond asks it; both networks on the air")
    vm.sh(gone)
    w.check(vm.until(ON_AIR, "^0$", 240) is not None, "it is gone: the Wi-Fi goes off")
    w.check("Wi-Fi off, no answer from 192.0.2.1" in alerts(), "/pro/ says why: " + alerts())
    r = vm.rpc("setPrimarySsid", {"band": "5g", "ssid": "Maison", "encryption": "psk2-aes", "key": "secret-key-2", "disabled": False})
    vm.rpc("configGuard", {"action": "confirm"})
    time.sleep(100)
    w.check(r.get("ok") is True and vm.sh(ON_AIR) == "0", "a setting saved meanwhile does not start it for long")
    vm.sh(there)
    w.check(vm.until(ON_AIR, "^2$", 120) is not None, "it answers again: the Wi-Fi is back")
    time.sleep(70)
    w.check(vm.sh(ON_AIR) == "2" and "answer" not in alerts(), "and stays: " + (alerts() or "no alert"))
    print(vm.sh("logread | grep 'i29-health' | tail -5"))

    print("=== one restart", flush=True)
    w.check(vm.rpc("setUplinkWatchdog", {**ask, "action": "reboot"}).get("ok") is True, "the other action")
    w.check(vm.until(seen, "^/tmp/i29_uplink.seen$", 90) is not None, "it answers")
    first = vm.sh("cat /proc/sys/kernel/random/boot_id")
    vm.sh(gone)
    end, up, last = time.time() + 1000, 0, first
    while time.time() < end and last == first:
        time.sleep(5)
        now = vm.sh(UPTIME + "; cat /proc/sys/kernel/random/boot_id", quiet=True)
        if now is None or "\n" not in now:
            subprocess.run(["ssh", "-o", "ControlPath=" + vm.key + ".sock", "-O", "exit", "x"], capture_output=True, check=False)
            continue
        if now.split()[1] == first:
            up = int(now.split()[0])
        last = now.split()[1]
    w.check(last != first and up >= 595, "the machine has restarted, after %d s" % up + ("" if last != first else ". Its console:\n" + vm.text[-3000:]))
    w.check(vm.until(ON_AIR, "^2$", 200) is not None, "its Wi-Fi is on, though nothing answers")
    vm.until(UPTIME, "^(7[5-9]|[89][0-9])[0-9]$", 1000)
    w.check(vm.sh("cat /proc/sys/kernel/random/boot_id") == last, "no second restart: " + str(vm.sh(UPTIME)) + " s after the start")
    w.check("no answer from 192.0.2.1" in alerts(), "the alert is there: " + alerts())
    vm.sh(there)
    w.check(vm.until("ls /etc/i29_uplink_reboots 2>&1", "No such file", 130) is not None, "it answers: the next outage may restart it once again")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache", default=os.path.join(tempfile.gettempdir(), "i29-vm-cache"))
    ap.add_argument("--old", action="store_true")
    ap.add_argument("--totp", action="store_true")
    ap.add_argument("--notime", action="store_true")
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--mode", action="store_true")
    a = ap.parse_args()
    w.REPO = os.environ.get("I29_REPO_ROOT", w.REPO)
    os.makedirs(a.cache, exist_ok=True)
    gz = os.path.join(a.cache, w.IMG)
    if not os.path.isfile(gz):
        w.urllib.request.urlretrieve(w.URL, gz + ".part")
        os.replace(gz + ".part", gz)
    with open(gz, "rb") as fh:
        data = fh.read()
    if w.hashlib.sha256(data).hexdigest() != w.SHA:
        raise SystemExit("image: wrong SHA-256")
    work = tempfile.mkdtemp()
    image = os.path.join(work, "disk.img")
    with open(image, "wb") as fh:
        fh.write(zlib.decompressobj(31).decompress(data))
    clock = Clock()
    clock.set("2027-01-10 12:00:00")     # far from 23:00: a slow start must not pass it, crond does not run again the minutes of a small step back
    vm = VM(work, image, "2027-01-10T12:00:00")
    try:
        vm.boot()
        w.prepare(vm, work)
        # The third radio, the client's, is not used here. Without its section each start makes one again with the country "00",
        # and OpenWrt gives hostapd the country of the first radio it finds. The i29 has two radios.
        vm.sh("uci set wireless.radio2=wifi-device; uci set wireless.radio2.type=mac80211; uci set wireless.radio2.path=virtual/mac80211_hwsim/hwsim2; "
              "uci set wireless.radio2.band=6g; uci set wireless.radio2.country=FR; uci set wireless.radio2.disabled=1; uci commit wireless")
        vm.sh("uci -q delete system.ntp.server; uci add_list system.ntp.server=192.168.1.2; uci set system.ntp.enabled=1; uci commit system; /etc/init.d/sysntpd restart")
        def restart(rtc):
            nonlocal vm
            vm.cut()
            vm = VM(work, image, rtc)
            return vm
        if a.mode:
            mode(vm, restart)
            return
        if a.totp:
            def again(rtc):
                restart(rtc).wait_ssh()
                return vm
            totp(vm, clock, again)
            return
        for band in ("24g", "5g"):
            vm.rpc("setPrimarySsid", {"band": band, "ssid": "Maison", "encryption": "psk2-aes", "key": "secret-key-1", "disabled": False})
            vm.rpc("configGuard", {"action": "confirm"})
        w.check(vm.until(ON_AIR, "^2$", 90) is not None, "both networks on the air")
        if a.watch:
            watch(vm)
            return
        r = vm.rpc("setWifiSchedule", {"enabled": True, "target": "all", "off_hour": 23, "on_hour": 7})
        w.check(r.get("ok") is True and r["wifi_schedule"]["off_hour"] == 23, "schedule 23:00 to 07:00, all networks")

        print("=== 23:00, crond", flush=True)
        # Not 30 s before: crond skips what a jump of more than an hour passed over, and sees the jump up to a minute late
        clock.set("2027-01-10 22:58:30")
        vm.sh("/etc/init.d/sysntpd restart")
        w.check(vm.until(ON_AIR, "^0$", 210) is not None, "the Wi-Fi goes off: " + vm.sh("date"))
        time.sleep(5)
        vm.sh("sync")

        if a.notime:
            print("=== power cut, power back at once, no server gives the time", flush=True)
            vm.cut()
            clock.mute = True
            vm = VM(work, image, "2027-01-10T23:05:00")
            vm.wait_ssh()
            time.sleep(120)
            w.check(vm.sh(ON_AIR + "; ls /tmp/i29_time_known 2>/dev/null") == "0", "two minutes after the start the Wi-Fi waits: " + str(vm.sh("cut -d. -f1 /proc/uptime")) + " s")
            w.check(vm.until(ON_AIR, "^2$", 780) is not None, "and is on without the time: " + str(vm.sh("cut -d. -f1 /proc/uptime")) + " s after the start")
            vm.sh("i29-wifi-schedule off all")
            w.check(vm.until(ON_AIR, "^0$", 20) is None, "an hour 'off' of the false clock does nothing: " + str(vm.sh("logread | grep i29-wifi-schedule | tail -1")))
            clock.set("2027-01-11 02:00:00")
            clock.mute = False
            w.check(vm.until("ls /tmp/i29_time_known", "^/tmp/i29_time_known$", 400) is not None and vm.until(ON_AIR, "^0$", 60) is not None, "the time comes, 02:00: off: " + str(vm.sh("date")))
            return

        print("=== power cut, power back at 09:00", flush=True)
        vm.cut()
        clock.set("2027-01-11 09:00:00")
        asked = clock.asked
        vm = VM(work, image, "2027-01-10T23:05:00")
        vm.wait_ssh()
        now = vm.until("date '+%F %H'", "2027-01-11 09", 120)
        w.check(now is not None and clock.asked > asked, "the i29's clock is set by the network: " + vm.sh("date"))
        back = vm.until(ON_AIR, "^2$", 150)
        if a.old:
            w.check(back is None and vm.sh("uci get wireless.radio0_0.disabled") == "1", "without i29-wifi-schedule the Wi-Fi is still off after 2 min 30, by its setting (the defect)")
            vm.sh("uci set wireless.radio0_0.disabled=0; uci set wireless.radio1_0.disabled=0; uci commit wireless; wifi reload")
            w.check(vm.until(ON_AIR, "^2$", 90) is not None, "and nothing else holds it: on again by hand")
        else:
            w.check(back is not None, "the Wi-Fi is back without waiting for the next morning")
            w.check("switched on: radio0_0 radio1_0" in vm.sh("logread"), "and the log says why: " + vm.sh("logread | grep i29-wifi-schedule | tail -1"))

            print("=== power cut in the day, power back at 01:00", flush=True)
            vm.sh("sync")
            vm.cut()
            clock.set("2027-01-12 01:00:00")
            vm = VM(work, image, "2027-01-11T21:00:00")
            vm.wait_ssh()
            w.check(vm.until("date '+%F %H'", "2027-01-12 01", 120) is not None and vm.until(ON_AIR, "^0$", 90) is not None, "the hour 'off' was missed: the Wi-Fi goes off")
            print("=== 07:00, crond", flush=True)
            clock.set("2027-01-12 06:58:30")
            vm.sh("/etc/init.d/sysntpd restart")
            w.check(vm.until(ON_AIR, "^2$", 210) is not None, "and comes back in the morning: " + vm.sh("date"))
        if w.failures:
            print(vm.sh("date; cat /etc/crontabs/root /etc/i29pro_wifi_sched.state; uci show wireless; logread | grep -vi dnsmasq | tail -40"))
    finally:
        vm.p.kill()
        vm.p.wait()
        print("\n" + ("2FA through a power cut" if a.totp else "Connection Watch" if a.watch else "Access point and router through a power cut" if a.mode else "Wi-Fi schedule through a power cut") + " " + ("PASSED" if not w.failures and sys.exc_info()[0] is None else "FAILED (%d)" % len(w.failures)))


if __name__ == "__main__":
    main()
    sys.exit(1 if w.failures else 0)
