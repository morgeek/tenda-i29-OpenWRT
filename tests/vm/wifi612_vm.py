#!/usr/bin/env python3
"""/pro/ and band steering on OpenWrt 25.12 / Linux 6.12 with simulated Wi-Fi radios (mac80211_hwsim), in a virtual machine.

    python3 tests/vm/wifi612_vm.py [--cache DIR] [--settings | --channel | --roaming]    # needs qemu-system-x86_64, ssh, and internet for the packages

Official 25.12.0 x86-64 image, the packages and files of the i29 image, two radios (2.4 and 5 GHz) and a client on a third
one. Everything is real but the air: cfg80211 and mac80211, hostapd, netifd, usteer, wpa_supplicant. /pro/ sets the Wi-Fi up
through the plugin, then the test watches the client move from 2.4 to 5 GHz because usteer asked it to.

--settings, in place of the steering (W11): what the tuning of /pro/ changes in the air, as the client receives it, and a network
whose clients are known to a RADIUS server, the one that the image holds, with the commands of trial E98.

--roaming (F1): two i29 with the same settings, and a phone that walks from one to the other during a stream of pings.
--channel (W28): another channel in /pro/, and the client that stays; with the trial closed, and for what cannot be announced, the
restart of before.

Does not prove: the wave600 driver. It is FullMAC: whether it hands probe requests and 802.11v frames to hostapd is to be
seen on the board.
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IMG = "openwrt-25.12.0-x86-64-generic-ext4-combined.img.gz"
URL = "https://downloads.openwrt.org/releases/25.12.0/targets/x86/64/" + IMG
SHA = "7f33f26f89a7096aa549ec45aa80e07577a3e69c725772a5fa4b8c18df38aeaa"
failures = []


def check(ok, what):
    print(("  ok:   " if ok else "  FAIL: ") + what, flush=True)
    if not ok:
        failures.append(what)
    return ok


class VM:
    def __init__(self, work, image, *more):
        self.key = os.path.join(work, "key")
        if not os.path.exists(self.key):
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", self.key], check=True)
        self.image, self.more = image, more
        self.start()

    def start(self):
        accel = ["-enable-kvm", "-cpu", "host"] if os.access("/dev/kvm", os.W_OK) else []
        self.p = subprocess.Popen(
            ["qemu-system-x86_64", "-M", "q35", "-m", "512", "-smp", "2", *accel, "-nographic", "-monitor", "none",
             "-drive", "file=%s,format=raw,if=virtio" % self.image, "-serial", "tcp:127.0.0.1:4601,server,nowait",
             "-netdev", "user,id=n,net=192.168.1.0/24,host=192.168.1.2,dns=192.168.1.3,hostfwd=tcp:127.0.0.1:2261-192.168.1.1:22",
             "-device", "virtio-net-pci,netdev=n", *self.more], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        self.listen()

    def listen(self):
        """The console is read all the time, for the last words of a machine that does not come back."""
        time.sleep(1)
        self.s = socket.create_connection(("127.0.0.1", 4601))
        self.text = ""

        def read(s):
            while True:
                try:
                    data = s.recv(65536)
                except OSError:
                    return
                if not data:
                    return
                self.text += data.decode("latin1")
        threading.Thread(target=read, args=(self.s,), daemon=True).start()

    def console(self, pattern, timeout):
        end = time.time() + timeout
        while time.time() < end:
            if re.search(pattern, self.text):
                return True
            time.sleep(1)
        return False

    def boot(self):
        if not self.console(r"Please press Enter to activate this console", 400):
            raise SystemExit("no console: " + self.text[-2000:])
        time.sleep(8)
        self.s.sendall(b"\n")
        self.console(r"root@OpenWrt[^#]*# ", 30)
        with open(self.key + ".pub", encoding="ascii") as fh:
            pub = fh.read().strip()
        self.s.sendall(("echo '%s' > /etc/dropbear/authorized_keys; uci set network.lan.gateway=192.168.1.2; uci set network.lan.dns=192.168.1.3; "
                        "uci set dhcp.lan.ignore=1; uci commit; /etc/init.d/network restart\n" % pub).encode())
        for _ in range(60):
            if self.sh("true", quiet=True) is not None:
                return
            time.sleep(2)
        raise SystemExit("no SSH: " + self.text[-2000:])

    def off(self):
        """What is left of a machine that has ended: its console here, and the SSH connection that all commands share."""
        self.s.close()
        subprocess.run(["ssh", "-o", "ControlPath=" + self.key + ".sock", "-O", "exit", "x"], capture_output=True, check=False)
        subprocess.run(["rm", "-f", self.key + ".sock"], check=False)

    def restart(self):
        """The machine ends and a new one starts from its disk. Without a processor for virtual machines, QEMU stopped three times in some
        thirty restarts at "Booting", before the first word of Linux (T268): started again then, and said."""
        self.ssh("sync; poweroff")
        try:
            self.p.wait(120)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        self.off()
        for _ in range(3):
            self.start()
            if self.console(r"Please press Enter to activate this console", 240):
                break
            if "Booting `OpenWrt" not in self.text or re.search(r"Booting `OpenWrt'.*\n.*\[ +\d+\.\d+\]", self.text, re.S):
                raise SystemExit("it starts and does not come to its console:\n" + self.text[-3000:])
            print("      QEMU stops before Linux: started again", flush=True)
            self.p.kill()
            self.p.wait()
            self.off()
        for _ in range(30):
            if self.sh("true", quiet=True) is not None:
                return
            time.sleep(5)
        raise SystemExit("no SSH after the restart. Its console:\n" + self.text[-3000:])

    def ssh(self, *cmd, **kw):
        # One shared connection: the firewall rules of the image allow 6 new ones a minute
        return subprocess.run(["ssh", "-i", self.key, "-o", "ControlMaster=auto", "-o", "ControlPath=" + self.key + ".sock", "-o", "ControlPersist=600", "-o", "ServerAliveInterval=15", "-p", "2261", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
                               "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=20", "-o", "BatchMode=yes", "root@127.0.0.1", *cmd], capture_output=True, check=False, **kw)

    def sh(self, cmd, quiet=False, timeout=300):
        r = self.ssh(cmd, timeout=timeout)
        if r.returncode == 255:
            if quiet:
                return None
            raise SystemExit("SSH lost: " + r.stderr.decode())
        return (r.stdout + r.stderr).decode("utf-8", "replace").strip()

    def send(self, tree):
        tar = subprocess.run(["tar", "-C", tree, "--owner=0", "--group=0", "-cf", "-", "."], check=True, capture_output=True).stdout
        self.ssh("tar -C / -xf -", input=tar)

    def rpc(self, method, args=None):
        out = self.ssh("lua /usr/libexec/rpcd/i29pro call " + method, input=json.dumps(args or {}).encode()).stdout.decode("utf-8", "replace")
        try:
            return json.loads(out)
        except ValueError:
            return {"ok": False, "error": "not JSON: " + out[:300]}

    def until(self, cmd, pattern, timeout):
        end = time.time() + timeout
        while time.time() < end:
            out = self.sh(cmd)
            if re.search(pattern, out):
                return out
            time.sleep(2)
        return None


WIRELESS = """
config wifi-device 'radio0'
	option type 'mac80211'
	option path 'virtual/mac80211_hwsim/hwsim0'
	option band '2g'
	option channel '1'
	option htmode 'HE20'

config wifi-iface 'default_radio0'
	option device 'radio0'
	option network 'lan'
	option mode 'ap'
	option ssid 'OpenWrt'
	option encryption 'none'
	option disabled '1'

config wifi-device 'radio1'
	option type 'mac80211'
	option path 'virtual/mac80211_hwsim/hwsim1'
	option band '5g'
	option channel '36'
	option htmode 'HE80'

config wifi-iface 'default_radio1'
	option device 'radio1'
	option network 'lan'
	option mode 'ap'
	option ssid 'OpenWrt'
	option encryption 'none'
	option disabled '1'
"""


def prepare(vm, work):
    print("=== packages and files of the i29 image", flush=True)
    with open(os.path.join(REPO, "research/kernel-6.12/xrx500-tenda_i29.mk"), encoding="utf-8") as fh:
        mk = fh.read()
    with open(os.path.join(REPO, "research/kernel-6.12/pro/Makefile"), encoding="utf-8") as fh:
        deps = re.search(r"DEPENDS:=(.*)", fh.read())[1].replace("+", "").split()
    pkgs = [p for p in re.search(r"DEVICE_PACKAGES := (.*)", mk)[1].split() if not p.startswith("kmod-") and p not in ("i29-pro", "i29-mqttd", "i29-acme")]  # ours, not in OpenWrt
    pkgs += [d for d in deps if not d.startswith("libub")] + ["kmod-mac80211-hwsim", "wpa-cli"]
    for _ in range(4):    # the server of the packages does not always answer the first time
        out = vm.sh("apk update >/dev/null 2>&1; apk add %s 2>&1 | tail -2" % " ".join(pkgs), timeout=900)
        if "OK:" in out:
            break
        time.sleep(15)
    check("OK:" in out, "installed: " + " ".join(pkgs) + ("" if "OK:" in out else " -> " + out))
    stage = os.path.join(work, "stage")
    subprocess.run(["sh", os.path.join(REPO, "research/kernel-6.12/pro/stage.sh"), REPO, stage], check=True)
    shutil.copytree(os.path.join(REPO, "research/kernel-6.12/files"), stage, dirs_exist_ok=True)
    vm.send(stage)
    with open(os.path.join(work, "w"), "w", encoding="utf-8") as fh:
        fh.write(WIRELESS)
    with open(os.path.join(work, "w"), "rb") as fh:
        vm.ssh("cat > /etc/config/wireless", input=fh.read())
    # The uci-defaults of the image run at the next boot, as on a first start
    vm.sh("grep -l hwsim /etc/modules.d/* | while read f; do echo 'mac80211_hwsim radios=4' > $f; done; rm -f /etc/hotplug.d/ieee80211/10-wifi-detect; sync")
    vm.restart()
    vm.sh("for n in 2 3; do uci delete wireless.radio$n; uci delete wireless.default_radio$n; done; uci commit wireless; wifi reload")    # the client's, and the one of a second i29
    print("      radios: " + vm.sh("ls /sys/class/ieee80211").replace("\n", " "))
    check("enabled='0'" in vm.sh("uci show usteer") and "radio1_0=wifi-iface" in vm.sh("uci show wireless"), "first start: steering off, SSIDs under their stock names")


CLIENT = """ctrl_interface=/var/run/wpas-client
update_config=1
country=FR
network={
	ssid="Maison"
	psk="secret-key-1"
	key_mgmt=WPA-PSK
	scan_ssid=1
}
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache", default=os.path.join(tempfile.gettempdir(), "i29-vm-cache"))
    ap.add_argument("--settings", action="store_true", help="the tuning and RADIUS, not the steering")
    ap.add_argument("--channel", action="store_true", help="a change of channel that the client follows, not the steering")
    ap.add_argument("--roaming", action="store_true", help="a client that walks from one i29 to another (F1), not the steering")
    ap.add_argument("--usteerd", help="x86-64 build of research/kernel-6.12/usteer (OpenWrt SDK). Without it, the usteer of "
                    "OpenWrt 25.12 is used, and automatic steering is expected NOT to work: see the patch there")
    args = ap.parse_args()
    os.makedirs(args.cache, exist_ok=True)
    gz = os.path.join(args.cache, IMG)
    if not os.path.isfile(gz):
        urllib.request.urlretrieve(URL, gz + ".part")
        os.replace(gz + ".part", gz)
    with open(gz, "rb") as fh:
        data = fh.read()
    if hashlib.sha256(data).hexdigest() != SHA:
        raise SystemExit("image: wrong SHA-256")
    work = tempfile.mkdtemp()
    image = os.path.join(work, "disk.img")
    with open(image, "wb") as fh:
        # sysupgrade metadata follows the gzip stream
        import zlib
        fh.write(zlib.decompressobj(31).decompress(data))
    vm = VM(work, image)
    try:
        print("=== OpenWrt 25.12.0 starts", flush=True)
        vm.boot()
        print("      " + vm.sh("uname -r; . /etc/openwrt_release; echo $DISTRIB_RELEASE").replace("\n", " "))
        prepare(vm, work)
        if args.usteerd:
            with open(args.usteerd, "rb") as fh:
                vm.ssh("cat > /sbin/usteerd; chmod 755 /sbin/usteerd", input=fh.read())
        if args.settings:
            settings(vm)
        elif args.channel:
            channel(vm)
        elif args.roaming:
            roaming(vm)
        else:
            run(vm, bool(args.usteerd))
        if failures and os.environ.get("KEEP"):      # debugging: ssh -i KEY -p 2261 root@127.0.0.1
            print("kept, key " + vm.key, flush=True)
            time.sleep(int(os.environ["KEEP"]))
    finally:
        vm.p.kill()
        vm.p.wait()
    print("\nWi-Fi and %s on virtual radios " % ("its settings" if args.settings else "its channel" if args.channel else "roaming" if args.roaming else "steering") + ("PASSED" if not failures else "FAILED (%d)" % len(failures)))
    sys.exit(1 if failures else 0)


ENTERPRISE = """ctrl_interface=/var/run/wpas-client
country=FR
network={
	ssid="%s"
	key_mgmt=WPA-EAP
	eap=PEAP
	identity="anne"
	password="%s"
	phase2="auth=MSCHAPV2"
	ca_cert="/etc/radius/ca.pem"
	scan_ssid=1
	freq_list=5180
}
"""
# Trial E98, step 1 (docs/guides/I29_TRIALS.md): the server of the image, on the i29 itself, with one user
SERVER = r"""
px5g selfsigned -newkey ec -pkeyopt ec_paramgen_curve:P-256 -days 3650 -subj /CN=i29-radius -keyout /etc/radius/key.pem -out /etc/radius/cert.pem
cp /etc/radius/cert.pem /etc/radius/ca.pem
sed -i 's/"users": {/&\n\t\t\t"anne": { "password": "secret-of-anne", "methods": [ "MSCHAPV2" ] }/' /etc/radius/users
uci set radius.@radius[0].disabled=0; uci commit radius; /etc/init.d/radius restart
"""


FULL = "/tmp/full/usr/sbin/iw"    # the iw of the image writes neither the DTIM nor WMM
STOP = "for p in $(pgrep -f '[w]pa_supplicant -i sta0'); do kill $p; done; sleep 2; rm -rf /var/run/wpas-client/sta0 /tmp/client.log"

ASK = "wpa_cli -p /var/run/wpas-client -i sta0 status 2>/dev/null; true"    # it ends with 255 while the client starts, as a lost SSH does


def seen(vm, dev):
    """The beacon of an access point, as the client receives it and iw writes it."""
    for _ in range(8):
        out = vm.sh(FULL + " dev sta0 scan flush freq 2412 5180 passive >/dev/null 2>&1; " + FULL + " dev sta0 scan dump -b 2>&1")
        mac = vm.sh("cat /sys/class/net/%s/address" % dev)
        for part in re.split(r"(?m)^BSS ", out):
            if part.startswith(mac) and "from Beacon frame" in part:
                return part.split("from Beacon frame")[1] + part.split("Information elements")[0]
        time.sleep(3)
    return ""


def settings(vm):
    print("=== /pro/ switches the Wi-Fi on", flush=True)
    for band in ("24g", "5g"):
        vm.rpc("setPrimarySsid", {"band": band, "ssid": "Maison", "encryption": "psk2-aes", "key": "secret-key-1", "disabled": False})
        vm.rpc("configGuard", {"action": "confirm"})
    if not check(vm.until("iw dev | grep ssid", r"(?s)(Maison.*){2}", 90) is not None, "both access points on the air"):
        return
    devs = {}
    for _ in range(20):    # an access point that has just started has no channel yet, and the answer is kept a few seconds
        devs = {r["band"]: r.get("dev") or r["ifname"] for r in vm.rpc("getFastStatus").get("radios", []) if "band" in r}
        if len(devs) == 2:
            break
        time.sleep(2)
    if not check(len(devs) == 2, "/pro/ gives both bands: %s" % devs):
        return
    two, five = devs["2.4 GHz"], devs["5 GHz"]
    vm.sh("iw phy phy2 interface add sta0 type managed; ip link set sta0 up; mkdir -p /var/run/wpas-client /tmp/full")
    # The list of packages went with the restart
    full = "cd /tmp && { apk update && apk fetch iw-full && apk extract --allow-untrusted --destination /tmp/full iw-full*.apk; } >/dev/null 2>&1; %s --version" % FULL
    if not check(vm.until(full, "iw version", 300) is not None, "the full iw, for the client"):
        return

    print("=== the tuning, as the client receives it", flush=True)
    air = {}
    for want in ({"dtim_period": 3, "beacon_int": 200, "bss_transition": True, "short_preamble": True, "max_inactivity": 600},
                 {"dtim_period": 1, "beacon_int": 100, "bss_transition": False, "short_preamble": False, "max_inactivity": 300}):
        r = vm.rpc("setWifiTuning", want)
        vm.rpc("configGuard", {"action": "confirm"})
        text = "beacon_int=%d" % want["beacon_int"]
        check(r.get("ok") is True and vm.until("grep -h '^beacon_int=' /var/run/hostapd-phy[01].conf | sort | uniq -c", r"2 %s$" % text, 60) is not None, "asked for: %s" % want)
        vm.until("iw dev | grep ssid", r"(?s)(Maison.*){2}", 60)
        time.sleep(5)
        for dev in (two, five):
            air[dev] = seen(vm, dev)
            dtim = re.search(r"DTIM Period (\d+)", air[dev])
            got = (dtim and int(dtim[1]), "beacon interval: %d TUs" % want["beacon_int"] in air[dev], "BSS Transition" in air[dev])
            check(got == (want["dtim_period"], True, want["bss_transition"]), "%s, on the air: DTIM %s, the interval, 802.11v %s" % (dev, got[0], got[2]))
        check(("ShortPreamble" in air[two]) is want["short_preamble"], "short preamble on 2.4 GHz: %s" % want["short_preamble"])
        st = vm.rpc("getStatus").get("wifi_tuning", {})
        check([st.get(k) for k in ("dtim_24g", "dtim_5g", "beacon_int", "bss_5g", "short_preamble", "max_inactivity")]
              == [want["dtim_period"]] * 2 + [want["beacon_int"], want["bss_transition"], want["short_preamble"], want["max_inactivity"]], "and /pro/ reads it back: %s" % st)
    check("u-APSD" in air[five], "U-APSD announced, OpenWrt's default on a radio that can")
    vm.sh("uci set wireless.radio1_0.uapsd=0; uci commit wireless; wifi reload")
    time.sleep(8)
    vm.until("iw dev | grep ssid", r"(?s)(Maison.*){2}", 60)
    check("u-APSD" not in seen(vm, five) and "u-APSD" in seen(vm, two), "and no longer on 5 GHz, with the setting that the page writes")

    print("=== a network with a RADIUS server (E98)", flush=True)
    print("      " + vm.sh(SERVER.strip()).replace("\n", "\n      "))
    check(vm.until("netstat -lnu", r":1812 ", 20) is not None, "the server of the image listens")
    r = vm.rpc("setRadiusSsid", {"band": "5g", "auth_server": "127.0.0.1", "auth_port": 1812, "auth_secret": "radius"})
    vm.rpc("configGuard", {"action": "confirm"})
    check(r.get("ok") is True and vm.until("grep -h '^wpa_key_mgmt=' /var/run/hostapd-phy1.conf", "WPA-EAP", 60) is not None, "setRadiusSsid%s" % ("" if r.get("ok") else ": %s" % r))
    vm.until("iw dev | grep ssid", r"(?s)(Maison.*){2}", 60)

    def client(password, ssid="Maison"):
        vm.sh(STOP)
        vm.ssh("cat > /tmp/client.conf", input=(ENTERPRISE % (ssid, password)).encode())
        vm.sh("(wpa_supplicant -i sta0 -c /tmp/client.conf >/tmp/client.log 2>&1 </dev/null &)")

    client("not-hers")
    check(vm.until("cat /tmp/client.log", r"CTRL-EVENT-EAP-FAILURE", 60) is not None and "Connected" not in vm.sh("iw dev sta0 link; wpa_cli -p /var/run/wpas-client -i sta0 status | grep -c COMPLETED | sed 's/1/Connected/'"),
          "a wrong password: refused")
    client("secret-of-anne")
    good = vm.until(ASK, r"wpa_state=COMPLETED", 60)
    check(good is not None and "EAP state=SUCCESS" in (good or "") and "freq=5180" in (good or ""), "her name and password: connected on 5 GHz")
    if not good:
        print(vm.sh("tail -25 /tmp/client.log; logread | grep -iE 'radius|hostapd' | tail -25"))
    mac = vm.sh("cat /sys/class/net/sta0/address")
    det = vm.rpc("getStaDetails", {"ifname": "wlan2.1", "mac": mac})
    check(det.get("ok") is True and det.get("key_mgmt") == "WPA2-Enterprise", "/pro/ shows it: %s" % det.get("key_mgmt"))
    p5 = vm.rpc("getStatus").get("primary_ssids", {}).get("5g", {})
    check((p5.get("encryption"), p5.get("auth_server"), p5.get("auth_port")) == ("wpa2", "127.0.0.1", 1812) and "auth_secret" not in p5, "and the server of the network, without its secret")
    r = vm.rpc("setPrimarySsid", {"band": "5g", "ssid": "Bureau", "encryption": "wpa2", "key": "", "disabled": False})
    vm.rpc("configGuard", {"action": "confirm"})
    client("secret-of-anne", "Bureau")
    check(r.get("ok") is True and vm.until(ASK, r"(?s)ssid=Bureau.*COMPLETED", 90) is not None, "renamed by the form of the network: it still asks for her name")
    r = vm.rpc("setPrimarySsid", {"band": "5g", "ssid": "Maison", "encryption": "psk2-aes", "key": "secret-key-1", "disabled": False})
    vm.rpc("configGuard", {"action": "confirm"})
    vm.sh(STOP)
    vm.ssh("cat > /tmp/client.conf", input=CLIENT.replace("scan_ssid=1", "scan_ssid=1\n\tfreq_list=5180").encode())
    vm.sh("(wpa_supplicant -i sta0 -c /tmp/client.conf >/tmp/client.log 2>&1 </dev/null &)")
    check(r.get("ok") is True and vm.until("iw dev sta0 link", r"(?s)SSID: Maison.*freq: 5180", 90) is not None and not vm.sh("uci show wireless | grep -E 'auth_|ieee8021x'"),
          "back to a passphrase: connected, and nothing left of the server")


def no_dhcp_server(vm):
    """What the first start of the image does, on a board that it knows: 91-i29-access-point."""
    with open(os.path.join(REPO, "research/kernel-6.12/files/etc/uci-defaults/91-i29-access-point"), "rb") as fh:
        vm.ssh("uci -q delete dhcp.lan.ignore; n=$(cat /tmp/sysinfo/board_name); echo tenda,i29-guard > /tmp/sysinfo/board_name; sh -s; echo \"$n\" > /tmp/sysinfo/board_name", input=fh.read())
    return check(vm.sh("uci -q get dhcp.lan.ignore; uci -q get dhcp.lan.ra").split() == ["1", "disabled"], "no DHCP server and no IPv6 announcement from an access point")


def access_point_only(vm):
    """As in the image: no wpa_supplicant for an access point. With one, i29-wifi-reload restarts hostapd at each change."""
    with open(os.path.join(REPO, "research/kernel-6.12/port/apply.sh"), encoding="utf-8") as fh:
        edits = [line for line in fh if re.match(r'sed -i .*(usr/sbin/wpa_supplicant).* "\$(wpad_init|mac80211_uc)"$', line)]
    vm.ssh("sh -s", input=("wpad_init=/etc/init.d/wpad mac80211_uc=/lib/netifd/wireless/mac80211.sh\n%s/etc/init.d/wpad restart\n" % "".join(edits)).encode())
    time.sleep(3)
    return check(len(edits) == 2 and vm.sh("pidof wpa_supplicant; true").strip() == "", "no wpa_supplicant for the access points, as in the image (%d changes)" % len(edits))


def channel(vm):
    """A change of channel (W28): research/kernel-6.12/wifi-scripts/hostapd-follow-channel.patch and /pro/."""
    uc = "/usr/share/hostap/hostapd.uc"
    with open(os.path.join(REPO, "research/kernel-6.12/wifi-scripts/hostapd-follow-channel.patch"), "rb") as fh:
        diff = fh.read()
    tree = tempfile.mkdtemp()
    there = os.path.join(tree, "hostapd.uc")
    with open(there, "wb") as fh:
        fh.write(vm.ssh("cat " + uc).stdout)
    if not check(subprocess.run(["patch", "-F0", there], input=diff, check=False).returncode == 0, "the patch applies to the hostapd.uc of OpenWrt 25.12"):
        return
    with open(there, "rb") as fh:
        vm.ssh("cat > " + uc, input=fh.read())
    if not access_point_only(vm):
        return
    print("=== /pro/ switches the Wi-Fi on", flush=True)
    for band, enc in (("24g", "psk2-aes"), ("5g", "psk2-aes")):
        vm.rpc("setPrimarySsid", {"band": band, "ssid": "Maison", "encryption": enc, "key": "secret-key-1", "disabled": False})
        vm.rpc("configGuard", {"action": "confirm"})
    if not check(vm.until("iw dev | grep ssid", r"(?s)(Maison.*){2}", 90) is not None, "both access points on the air"):
        return
    vm.sh("iw phy phy2 interface add sta0 type managed; ip link set sta0 up; mkdir -p /var/run/wpas-client")

    def join(freq):
        vm.sh(STOP)
        vm.ssh("cat > /tmp/client.conf", input=CLIENT.replace("scan_ssid=1", "scan_ssid=1\n\tfreq_list=%d" % freq).encode())
        # Under the name of "wpad": i29-wifi-reload takes a wpa_supplicant for the one of the i29
        vm.sh("(wpad wpa_supplicant -i sta0 -t -c /tmp/client.conf >/tmp/client.log 2>&1 </dev/null &)")
        return check(vm.until(ASK, r"wpa_state=COMPLETED", 60) is not None, "the client is connected on %d MHz" % freq)

    def losses():
        return vm.sh("grep -c CTRL-EVENT-DISCONNECTED /tmp/client.log; true").strip()

    def setting(limit):
        """A setting that is no channel: whether the client is lost, as it is with any OpenWrt."""
        before = losses()
        vm.sh("uci set wireless.radio1_0.maxassoc=%d; uci commit wireless; i29-wifi-reload" % limit)
        time.sleep(10)
        return losses() != before

    def move(what, band, want, freq, follows):
        """Another channel in /pro/: where the client is ten seconds later, and whether it had to come back."""
        dev = "phy0-ap0" if band == "24g" else "phy1-ap0"
        before = losses()
        since = time.time()
        r = vm.rpc("setRadioConfig", dict({"band": band, "country": "FR"}, **want))
        vm.rpc("configGuard", {"action": "confirm"})
        there = vm.until("iw dev %s info | grep channel" % dev, r"channel %s \(%d MHz\)" % (want["channel"], freq), 60)
        took = time.time() - since
        time.sleep(12)
        link = vm.sh("iw dev sta0 link; iw dev %s station dump | grep -c Station" % dev)
        lost = losses() != before
        ok = r.get("ok") is True and there is not None and lost != follows and (not follows or "freq: %d" % freq in link)
        if not check(ok, "%s: on %d MHz after %d s, the client %s" % (what, freq, took, "had to come back" if lost else "has followed")):
            print("      %s\n      %s\n%s" % (r, link, vm.sh("logread | grep -i hostapd | tail -15; tail -8 /tmp/client.log")))

    five = {"htmode": "VHT80", "channel": "36"}
    join(5180)
    usual = setting(33)
    join(5180)
    move("the trial is closed", "5g", dict(five, channel="44"), 5220, False)
    vm.sh("echo csa >> /etc/i29pro_trials.conf")
    vm.until(ASK, r"wpa_state=COMPLETED", 60)
    join(5220)
    move("80 MHz, another place in the block", "5g", five, 5180, True)
    said = vm.sh("logread | grep -E 'the clients are told|AP-CSA-FINISHED' | tail -n 4")
    check("Channel 44 -> 36 on phy phy1: the clients are told" in said and "AP-CSA-FINISHED freq=5180" in said, "the log says it, as in E99: %s" % [x[x.find("hostapd"):] for x in said.splitlines()])
    own = vm.sh("ubus call hostapd.phy1-ap0 rrm_nr_get_own")
    # Neighbour report: BSSID (6), BSSID information (4), operating class, channel
    nr = re.search(r'"([0-9a-f]{24,})"', own)
    check(nr is not None and int(nr[1][22:24], 16) == 36, "and usteer is given the new channel: %s" % (nr and int(nr[1][22:24], 16)))
    after = setting(34)
    check(after == usual and "channel 36 (5180 MHz)" in vm.sh("iw dev phy1-ap0 info"),
          "another setting after it: as before any change of channel, the client %s" % ("has to come back" if after else "is still there"))
    join(5180)
    move("another width at the same time", "5g", {"htmode": "VHT40", "channel": "44"}, 5220, False)
    join(5220)
    move("40 MHz", "5g", {"htmode": "VHT40", "channel": "40"}, 5200, True)
    join(2412)
    move("2.4 GHz at 20 MHz", "24g", {"htmode": "HT20", "channel": "11"}, 2462, True)
    move("2.4 GHz at 40 MHz, which looks at its neighbours first", "24g", {"htmode": "HT40", "channel": "11"}, 2462, False)
    check(vm.sh("iw dev | grep -c 'type AP'").strip() == "2", "both access points on the air at the end")


# A second i29 with the same settings: the configuration that OpenWrt wrote for the first one, with the addresses of another device
SECOND = r"""
n=0; until apk add ip-full kmod-veth iputils-ping >/dev/null 2>&1 || [ $n = 5 ]; do n=$((n + 1)); sleep 5; apk update >/dev/null 2>&1; done	# the mirror does not always answer
ip netns add phone; iw phy phy2 set netns name phone
ip netns add second; iw phy phy3 set netns name second
ip link add cable0 type veth peer name cable1; ip link set cable1 netns second; ip link set cable0 master br-lan up
ip netns exec second sh -c 'ip link add br-b type bridge; ip link set br-b up; ip link set cable1 master br-b up; iw phy phy3 interface add ap-b type __ap; ip link set ap-b address 02:00:00:00:0b:01'
sed -e 's/^interface=.*/interface=ap-b/; s/=br-lan$/=br-b/; s/^bssid=.*/bssid=02:00:00:00:0b:01/; s/^channel=.*/channel=44/; s/^nas_identifier=.*/nas_identifier=i29ft-020000000b01/' \
    -e '/^#/d; /^ctrl_interface/d; /^bss_load_update/d' /var/run/hostapd-phy1.conf > /tmp/second.conf
(ip netns exec second hostapd /tmp/second.conf > /tmp/second.log 2>&1 </dev/null &)
ip netns exec phone sh -c 'iw phy phy2 interface add sta0 type managed; ip link set lo up; ip link set sta0 up; ip addr add 192.168.1.77/24 dev sta0'
mkdir -p /var/run/wpas-client
"""
PHONE = """ctrl_interface=/var/run/wpas-client
country=FR
network={
	ssid="Maison"
	psk="secret-key-1"
	key_mgmt=%s
	scan_ssid=1
	freq_list=5180 5220
}
"""


def roaming(vm):
    """Two i29 with the same settings (F1): a phone walks from one to the other during a call."""
    if not access_point_only(vm):
        return
    print("=== two i29, the same network, fast roaming set by /pro/", flush=True)
    r = vm.rpc("setPrimarySsid", {"band": "5g", "ssid": "Maison", "encryption": "psk2-aes", "key": "secret-key-1", "disabled": False, "ft": True, "mobility_domain": "29a0"})
    vm.rpc("configGuard", {"action": "confirm"})
    if not check(r.get("ok") is True and vm.until("iw dev phy1-ap0 info", r"ssid Maison", 90) is not None, "the first one is on the air%s" % ("" if r.get("ok") else ": %s" % r)):
        print(vm.sh("iw dev; uci show wireless | grep -v key; logread | grep -i 'hostapd\\|netifd\\|wpad' | tail -25"))
        return
    p5 = vm.rpc("getStatus").get("primary_ssids", {}).get("5g", {})
    check(p5.get("ieee80211r") is True and p5.get("mobility_domain") == "29a0", "/pro/ shows fast roaming and its domain")
    vm.sh(SECOND.strip())
    if not check(vm.until("cat /tmp/second.log", r"ap-b: AP-ENABLED", 40) is not None, "and the second one, on channel 44"):
        print(vm.sh("tail -20 /tmp/second.log"))
        return
    first = vm.sh("cat /sys/class/net/phy1-ap0/address")
    both = {"the first": first, "the second": "02:00:00:00:0b:01"}
    cli = "ip netns exec phone wpa_cli -p /var/run/wpas-client -i sta0 "

    def phone(key_mgmt):
        vm.sh(STOP)
        vm.ssh("cat > /tmp/client.conf", input=(PHONE % key_mgmt).encode())
        vm.sh("(ip netns exec phone wpad wpa_supplicant -i sta0 -t -c /tmp/client.conf >/tmp/client.log 2>&1 </dev/null &)")
        return vm.until(cli + "status; true", r"wpa_state=COMPLETED", 60)

    def walk(to, fast, again=True):
        """Roam during a stream of pings, 50 a second: how long nothing came back, and with which handshake. On an emulated processor
        the fast one takes 0.1 to 0.3 s too: its name is the proof, the time only says that nothing waits for a time limit."""
        vm.sh("%s scan >/dev/null; sleep 4; true > /tmp/ping; (ip netns exec phone ping -i 0.02 -c 300 -W 1 192.168.1.1 >/tmp/ping 2>&1 </dev/null &) ; sleep 2; logger walk; %s roam %s; sleep 7" % (cli, cli, both[to]))
        status = vm.sh(cli + "status; true")
        got = {int(n) for n in re.findall(r"seq=(\d+)", vm.sh("cat /tmp/ping"))}
        gap = longest = 0
        for n in range(max(got or {0}) + 1):
            gap = 0 if n in got else gap + 1
            longest = max(longest, gap)
        logs = vm.sh("logread | sed -n '/: walk$/,$p'") if to == "the first" else vm.sh("tail -12 /tmp/second.log")
        alg = re.findall(r"AP-STA-CONNECTED \S+ auth_alg=(\w+)", logs)
        ok = "bssid=" + both[to] in status and "COMPLETED" in status and len(got) > 200 and alg[-1:] == (["ft"] if fast else ["open"]) and longest < (50 if fast else 150)
        # An access point of this machine that answers after 0.2 s is asked twice, and takes the second time for another beginning:
        # the phone goes back. Three fast walks in eight with five other machines on the same computer, none in four without them
        if not ok and again and "(try 2/" in vm.sh("logread | sed 's/.*root: walk$/WALK/' | awk '/^WALK$/ { s = \"\" } { s = s $0 \"\\n\" } END { printf \"%s\", s }'"):
            print("  (asked twice, the machine is slow: once more)", flush=True)
            return walk(to, fast, False)
        if not check(ok, "it walks to %s: %s handshake, %d ms without an answer" % (to, "the fast" if alg[-1:] == ["ft"] else "the whole", longest * 20)):
            print("      %s\n%s\n%s\n%d pings of 300\n%s" % (alg, status, logs, len(got), vm.sh("tail -12 /tmp/client.log")))

    at = phone("FT-PSK WPA-PSK")
    if not check(at is not None and "key_mgmt=FT-PSK" in at, "a phone that knows 802.11r is connected"):
        print("%s\n%s" % (at, vm.sh("tail -20 /tmp/client.log")))
        return
    if first in at:
        walk("the second", True)
    for to in ("the first", "the second", "the first"):
        walk(to, True)
    port = vm.sh("brctl showmacs br-lan | grep -i $(ip netns exec phone cat /sys/class/net/sta0/address)").split()
    check(port and int(port[0]) == int(vm.sh("cat /sys/class/net/phy1-ap0/brport/port_no"), 16), "the bridge of the first one sends its frames to the air again, not to the cable: %s" % port)
    at = phone("WPA-PSK")
    check(at is not None and "key_mgmt=WPA2-PSK" in at, "an older phone, without 802.11r, joins the same network")
    if at and first in at:
        walk("the second", False)
    walk("the first", False)
    r = vm.rpc("setPrimarySsid", {"band": "5g", "ssid": "Maison", "encryption": "psk2-aes", "key": "secret-key-1", "disabled": False, "ft": False})
    vm.rpc("configGuard", {"action": "confirm"})
    check(r.get("ok") is True and vm.until("grep -c FT-PSK /var/run/hostapd-phy1.conf; true", r"^0$", 60) is not None, "switched off: nothing of it is left in the configuration")


def run(vm, patched):
    print("=== /pro/ switches the Wi-Fi on", flush=True)
    check(not vm.sh("pidof usteerd"), "usteer is installed but does not run")
    for band in ("24g", "5g"):
        r = vm.rpc("setPrimarySsid", {"band": band, "ssid": "Maison", "encryption": "psk2-aes", "key": "secret-key-1", "disabled": False})
        check(r.get("ok") is True, "setPrimarySsid %s%s" % (band, "" if r.get("ok") else ": %s" % r))
        vm.rpc("configGuard", {"action": "confirm"})
    up = vm.until("iw dev | grep ssid", r"(?s)(Maison.*){2}", 90)
    if not check(up is not None, "both access points on the air"):
        print(vm.sh("iw dev; logread | grep -iE 'hostapd|netifd|wifi' | tail -40; wifi status | head -60"))
        return
    st = vm.rpc("getFastStatus")
    radios = {r["ifname"]: r for r in st.get("radios", [])}
    check({"wlan0.1", "wlan2.1"} <= set(radios) and radios["wlan2.1"]["band"] == "5 GHz", "/pro/ shows them under the stock names: %s" % sorted(radios))

    print("=== a client, first with 2.4 GHz only", flush=True)
    ap5 = radios["wlan2.1"].get("dev", "phy1-ap0")
    ap2 = radios["wlan0.1"].get("dev", "phy0-ap0")
    vm.sh("iw phy phy2 interface add sta0 type managed; mkdir -p /var/run/wpas-client")
    vm.ssh("cat > /tmp/client.conf", input=CLIENT.encode())
    vm.sh("ip link set %s down; (wpa_supplicant -i sta0 -c /tmp/client.conf >/tmp/client.log 2>&1 </dev/null &)" % ap5)
    link = vm.until("iw dev sta0 link", r"freq: 24\d\d", 60)
    if not check(link is not None, "connected on 2.4 GHz"):
        print(vm.sh("tail -30 /tmp/client.log; iw dev"))
        return
    vm.sh("ip link set %s up" % ap5)
    mac = vm.sh("cat /sys/class/net/sta0/address")
    check(vm.until("iw dev %s info" % ap5, r"channel 36", 60) is not None, "5 GHz back on the air")
    if vm.until("iw dev sta0 link", r"freq: 24\d\d", 60) is None:
        print("      " + vm.sh("iw dev sta0 link"))
    st = vm.rpc("getFastStatus")
    sta = [s for s in st.get("stations", []) if s["mac"] == mac]
    check(bool(sta) and sta[0]["ifname"] == "wlan0.1" and sta[0]["signal"] < 0, "/pro/ lists it on 2.4 GHz: %s" % (sta[0] if sta else st.get("stations")))
    det = vm.rpc("getStaDetails", {"ifname": "wlan0.1", "mac": mac})
    check(det.get("ok") is True and det.get("he_supported") is True and det.get("key_mgmt") == "WPA2-PSK", "its details: %s, %s" % (det.get("phy_mode"), det.get("key_mgmt")))

    print("=== /pro/ steers it by hand", flush=True)
    r = vm.rpc("steerStation", {"ifname": "wlan0.1", "mac": mac, "target_ifname": "wlan2.1"})
    check(r.get("ok") is True and vm.until("iw dev sta0 link", r"freq: 5\d\d\d", 40) is not None, "steerStation: the client goes to 5 GHz%s" % ("" if r.get("ok") else ": %s" % r))
    det = vm.rpc("getStaDetails", {"ifname": "wlan2.1", "mac": mac})
    check(det.get("he_supported") is True, "seen as a Wi-Fi 6 client there: %s" % det.get("phy_mode"))
    vm.sh("wpa_cli -p /var/run/wpas-client -i sta0 bss_flush 0 >/dev/null")
    r = vm.rpc("steerStation", {"ifname": "wlan2.1", "mac": mac, "target_ifname": "wlan0.1"})
    check(r.get("ok") is True and vm.until("iw dev sta0 link", r"freq: 24\d\d", 40) is not None, "and back to 2.4 GHz%s" % ("" if r.get("ok") else ": %s" % r))

    print("=== band steering, switched on in /pro/", flush=True)
    r = vm.rpc("setBandSteering", {"enable": True, "en_btm": True, "lrssi_5": -75, "lrssi_2": -67, "rssi_delta": 7})
    check(r.get("ok") is True and (r.get("steering") or {}).get("enable") is True, "setBandSteering%s" % ("" if r.get("ok") else ": %s" % r))
    vm.rpc("configGuard", {"action": "confirm"})
    check(vm.until("pidof usteerd", r"\d", 20) is not None, "usteer runs")
    # shorter waits than the ones of the product (2 minutes, 1 minute)
    vm.sh("uci set usteer.@usteer[0].band_steering_interval=8000; uci set usteer.@usteer[0].roam_trigger_interval=4000; uci set usteer.@usteer[0].debug_level=3; uci commit usteer; /etc/init.d/usteer restart")
    check(ap2 in vm.sh("ubus call usteer local_info"), "usteer sees both access points")
    check('"local_mode": true' in vm.sh("ubus call usteer get_config"), "and ignores the network: one access point only")
    vm.sh("wpa_cli -p /var/run/wpas-client -i sta0 bss_flush 0 >/dev/null")
    print("      client before: " + vm.sh("iw dev sta0 link | grep -E 'freq|signal'").replace("\n", " "))
    moved = vm.until("iw dev sta0 link", r"freq: 5\d\d\d", 120)
    if patched:
        check(moved is not None, "the client moves to 5 GHz by itself")
    else:
        check(moved is None, "usteer as OpenWrt ships it: the client ignores its requests (token 0), which is why the image has a patched one")
    print("      " + vm.sh("grep -iE 'WNM|BSS Transition|CTRL-EVENT-CONNECTED' /tmp/client.log | tail -4; logread | grep -i usteer | tail -4; ubus call usteer connected_clients"))
    print("=== other live actions of /pro/", flush=True)
    r = vm.rpc("kickStation", {"ifname": "wlan2.1", "mac": mac})
    check(r.get("ok") is True, "kickStation%s" % ("" if r.get("ok") else ": %s" % r))
    vm.until("iw dev sta0 link", r"freq", 60)
    r = vm.rpc("setBandSteering", {"enable": False})
    vm.rpc("configGuard", {"action": "confirm"})
    time.sleep(5)
    check(r.get("ok") is True and not vm.sh("pidof usteerd"), "band steering off: usteer stops")
    # Both clients share one simulated radio, which stays on one channel: bring the first one to 5 GHz
    if vm.until("iw dev sta0 link", r"freq: 5", 5) is None:
        time.sleep(3)
        vm.rpc("steerStation", {"ifname": "wlan0.1", "mac": mac, "target_ifname": "wlan2.1"})
        vm.until("iw dev sta0 link", r"freq: 5", 40)
    before = vm.sh("iw dev sta0 link | grep -oE 'freq: [0-9]+'")
    r = vm.rpc("manageMultiPsk", {"section": "radio1_0", "action": "add", "label": "Tablette", "mac": "", "key": "key-of-tablet"})
    check(r.get("ok") is True, "another key for the same SSID%s" % ("" if r.get("ok") else ": %s" % r))
    vm.rpc("configGuard", {"action": "confirm"})
    vm.sh("rm -f /tmp/second.log; iw phy phy2 interface add sta1 type managed; sed -e 's/secret-key-1/key-of-tablet/; s/wpas-client/wpas-second/; s/scan_ssid=1/scan_ssid=1\\n\\tfreq_list=5180/' /tmp/client.conf > /tmp/second.conf; sleep 6; "
          "ip link set sta1 address 02:00:00:00:02:01; (wpa_supplicant -i sta1 -c /tmp/second.conf >/tmp/second.log 2>&1 </dev/null &)")
    check(vm.until("iw dev sta1 link", r"freq: 5", 60) is not None, "a second device connects with it")
    if failures:
        print(vm.sh("tail -5 /tmp/second.log; logread | grep -i psk | tail -5; ls -la /var/run/hostapd-*.psk"))
    check(before and before in vm.sh("iw dev sta0 link") and not re.search(r"PSK file.*not found", vm.sh("logread")), "and the first one stayed connected")
    if patched and moved is None:
        print(vm.sh("ubus call usteer get_clients; ubus call usteer local_info; tail -30 /tmp/client.log; logread | tail -40"))


if __name__ == "__main__":
    main()
