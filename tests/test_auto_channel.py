#!/usr/bin/env python3
"""research/kernel-6.12/files/usr/sbin/i29-auto-channel (F4): the real program, with a made-up iw that knows the load of a channel from a
scan only, as the driver does."""
import json
import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "research", "kernel-6.12", "files", "usr", "sbin", "i29-auto-channel"))

# iw as the i29 answers. air.json: for each network, its channel, the loads of each scan in turn, the networks heard in all of them
IW = """#!/usr/bin/env python3
import json, os, sys
D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
air, a = json.load(open(D + "/air.json")), sys.argv[1:]
FREQ = {**{c: 2407 + 5 * c for c in range(1, 14)}, **{c: 5000 + 5 * c for c in range(36, 145, 4)}}
if a == ["dev"]:
    for name in air:
        print("phy#0\\n\\tInterface %s\\n\\t\\taddr 58:d9:d5:00:00:01" % name)
    sys.exit()
name = a[1]
if name not in air:
    sys.exit("No such device")
me, seen = air[name], D + "/scans." + name
n = int(open(seen).read()) if os.path.exists(seen) else 0
if a[2:] == ["info"]:
    c = open(D + "/chan." + name).read() if os.path.exists(D + "/chan." + name) else me["channel"]
    print("Interface %s\\n\\ttype AP\\n\\tchannel %s (%d MHz), width: 20 MHz, center1: 1 MHz" % (name, c, FREQ[int(c)]))
elif a[2:] == ["scan", "ap-force"]:
    open(seen, "w").write(str(n + 1))
    if n in me.get("fails", []):
        sys.exit("command failed: Resource busy (-16)")
    for i, (c, dbm) in enumerate(me["nets"]):
        print("BSS 02:00:00:00:00:%02x(on %s)\\n\\tfreq: %d.0\\n\\tsignal: %d.00 dBm\\n\\tSSID: x\\n\\tBSS Load:\\n\\t\\t * station count: 3" % (i, name, FREQ[c], dbm))
    print("BSS 58:d9:d5:00:00:01(on %s)\\n\\tfreq: %d.0\\n\\tsignal: -20.00 dBm" % (name, FREQ[me["channel"]]))
elif a[2:] == ["survey", "dump"]:
    for c, loads in me["loads"].items():
        if n or int(c) == me["channel"]:
            print("Survey data from %s\\n\\tfrequency:\\t\\t\\t%d MHz%s\\n\\tnoise:\\t\\t\\t\\t-90 dBm\\n\\tchannel active time:\\t\\t100 ms\\n\\tchannel busy time:\\t\\t%d ms"
                  % (name, FREQ[int(c)], " [in use]" if int(c) == me["channel"] else "", loads[(n - 1) % len(loads)]))
"""
UCI = """#!/bin/sh
D=${0%/bin/uci}
case "$*" in
	"-q get wireless.radio1.htmode") cat "$D/ht5" ;;
	"-q get wireless.wwan.device") cat "$D/joined" 2>/dev/null ;;
	"-q get "*) echo HE20 ;;
	*) echo "$*" >> "$D/uci" ;;
esac
"""
# The networks start again on the channel of the settings, unless the radio refuses it
RELOAD = """#!/bin/sh
D=${0%/bin/i29-wifi-reload}
echo reload >> "$D/reloads"
for r in "0 phy0-ap0" "1 phy1-ap0"; do
	c=$(sed -n "s/^set wireless.radio${r%% *}.channel=//p" "$D/uci" | tail -n 1)
	[ -z "$c" ] || [ "$c" = "$(cat "$D/refused" 2>/dev/null)" ] || printf %s "$c" > "$D/chan.${r#* }"
done
"""


class TestAutoChannel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = self.tmp.name
        for name, body in {"iw": IW, "uci": UCI, "i29-wifi-reload": RELOAD, "logger": '#!/bin/sh\necho "$*" >> "${0%/bin/logger}/log"\n',
                           "sleep": '#!/bin/sh\nD=${0%/bin/sleep}; echo "$1" >> "$D/slept"\n[ ! -e "$D/traffic" ] || cat "$D/traffic" > "$D/net/phy0-ap1/statistics/tx_bytes"\n'}.items():
            self.put("bin/" + name, body)
            os.chmod(os.path.join(self.d, "bin", name), 0o755)
        self.put("time_known", "")
        self.put("conf", "enable=1\n")
        self.put("ht5", "HE80\n")
        for n in ("phy0-ap0", "phy0-ap1", "phy1-ap0"):
            for k in ("rx_bytes", "tx_bytes"):
                self.put("net/%s/statistics/%s" % (n, k), "5000000000\n")
        self.air = {"phy0-ap0": {"channel": 1, "loads": {1: [62], 3: [2], 6: [30], 11: [14]}, "nets": []},
                    "phy1-ap0": {"channel": 36, "loads": {36: [40], 44: [5], 52: [1]}, "nets": []}}

    def put(self, rel, text):
        path = os.path.join(self.d, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def text(self, rel):
        path = os.path.join(self.d, rel)
        if not os.path.exists(path):
            return ""
        with open(path, encoding="utf-8") as f:
            return f.read()

    def run_it(self, *args, hour="3"):
        self.put("air.json", json.dumps(self.air))
        env = dict(os.environ, PATH=self.d + "/bin:" + os.environ["PATH"], I29_AC_CONF=self.d + "/conf", I29_AC_TIME_KNOWN=self.d + "/time_known",
                   I29_AC_ARMED=self.d + "/armed", I29_AC_NET=self.d + "/net", I29_AC_HOUR=hour)
        r = subprocess.run(["sh", SCRIPT, *(args or ("--once",))], env=env, text=True, capture_output=True, timeout=60)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return r.stdout

    def untouched(self):
        self.assertEqual((self.text("uci"), self.text("reloads")), ("", ""))

    def test_a_band_that_joins_another_network(self):
        self.put("joined", "radio0\n")
        self.assertIn("radio0: on the channel of the network that the i29 joins", self.run_it())
        self.assertEqual(self.text("scans.phy0-ap0"), "", "no scan either")
        self.untouched()

    def test_off_wrong_hour_no_time(self):
        for change in (lambda: self.put("conf", "enable=0\n"), lambda: os.remove(self.d + "/conf")):
            change()
            self.assertEqual(self.run_it(), "disabled\n")
        self.put("conf", "enable=1\n")
        self.assertIn("outside window", self.run_it(hour="14"))
        self.assertIn("outside window", self.run_it(hour="08"))
        os.remove(self.d + "/time_known")
        self.assertIn("clock not synced", self.run_it())
        self.assertEqual(self.text("scans.phy0-ap0"), "", "no scan either")
        self.untouched()

    def test_a_better_channel_is_taken(self):
        out = self.run_it()
        self.assertIn("radio0: switch 1 -> 11 (1: load 62 %, 0 other networks; 11: load 14 %, 0)", out)      # not 3, that overlaps
        self.assertIn("radio1: stays on 36, there is no other block of channels", out)
        self.assertEqual(self.text("uci").splitlines(), ["set wireless.radio0.channel=11", "commit wireless"])
        self.assertEqual(self.text("reloads"), "reload\n")
        self.assertEqual((self.text("scans.phy0-ap0"), self.text("scans.phy1-ap0")), ("5", ""), "the band without a choice is not scanned")
        self.assertIn("switch 1 -> 11", self.text("log"))

    def test_the_average_of_several_scans(self):
        self.air["phy0-ap0"]["loads"] = {1: [90, 10, 10, 10, 10], 6: [45, 45, 45, 45, 45], 11: [0, 50, 50, 50, 50]}
        self.assertIn("stays on 1 (1: load 26 %, 0 other networks; 11: load 40 %, 0)", self.run_it())
        self.untouched()

    def test_a_small_gain_is_not_worth_a_cut(self):
        self.air["phy0-ap0"]["loads"] = {1: [20], 6: [6], 11: [9]}
        self.assertIn("stays on 1", self.run_it())
        self.put("conf", "enable=1\nmin_gain_pct=14\n")
        self.assertIn("switch 1 -> 6", self.run_it())

    def test_the_neighbours_count(self):
        me = self.air["phy0-ap0"]
        me["loads"] = {1: [4], 6: [3], 11: [2]}
        me["nets"] = [(1, -60), (2, -70), (4, -85), (5, -50), (7, -86), (11, -90)]     # 5 overlaps 6 only, and 4 both; the last two are too far
        self.assertIn("switch 1 -> 11 (1: load 4 %, 3 other networks; 11: load 2 %, 0)", self.run_it())

    def test_a_neighbour_everywhere_is_no_reason(self):
        me = self.air["phy0-ap0"]
        me["loads"] = {1: [4], 6: [3], 11: [2]}
        me["nets"] = [(1, -60)] * 12 + [(6, -60)] * 7 + [(11, -60)] * 8
        self.assertIn("stays on 1", self.run_it(), "30 at most")

    def test_scans_that_fail(self):
        self.air["phy0-ap0"]["fails"] = [0, 3]
        self.assertIn("switch 1 -> 11", self.run_it())
        for f in ("uci", "reloads", "scans.phy0-ap0", "chan.phy0-ap0"):
            os.remove(os.path.join(self.d, f))
        self.air["phy0-ap0"]["fails"] = [0, 1, 3]
        self.assertIn("the driver gave no load to compare", self.run_it())
        self.untouched()

    def test_not_while_somebody_uses_it(self):
        self.put("traffic", str(5000000000 + 600 * 1024 * 1024))      # another network of the same radio
        self.assertIn("radio0: stays on 1, somebody uses it", self.run_it())
        self.untouched()

    def test_dry_run_and_now(self):
        os.remove(self.d + "/conf")
        self.assertIn("switch 1 -> 11", self.run_it("--dry-run", hour="14"))
        self.assertEqual(self.text("log"), "")
        self.untouched()
        os.remove(self.d + "/scans.phy0-ap0")
        self.assertIn("switch 1 -> 11", self.run_it("--now", hour="14"))
        self.assertEqual(self.text("reloads"), "reload\n")

    def test_a_setting_not_confirmed_yet(self):
        self.put("armed", "")
        self.assertIn("waits to be confirmed", self.run_it())
        self.untouched()

    def test_back_when_the_radio_does_not_start_there(self):
        self.put("refused", "11")
        self.assertIn("radio0: did not start on 11, back to 1", self.run_it())
        self.assertEqual([x for x in self.text("uci").splitlines() if x.startswith("set")], ["set wireless.radio0.channel=11", "set wireless.radio0.channel=1"])
        self.assertEqual(self.text("reloads"), "reload\nreload\n")

    def test_the_wifi_is_off(self):
        self.air = {}
        self.assertEqual(self.run_it(), "radio0: not on the air\nradio1: not on the air\n")
        self.untouched()

    def test_5ghz_at_20_mhz_has_a_choice(self):
        self.put("ht5", "HE20\n")
        self.air["phy0-ap0"]["loads"] = {1: [0], 6: [0], 11: [0]}
        self.assertIn("radio1: switch 36 -> 44", self.run_it())       # 52 has nothing to do with it: a radar channel


if __name__ == "__main__":
    unittest.main()
