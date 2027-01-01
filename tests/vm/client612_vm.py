#!/usr/bin/env python3
"""A client network (W12) in the settings of OpenWrt 25.12, with simulated radios (mac80211_hwsim), in a virtual machine.

    python3 tests/vm/client612_vm.py [--cache DIR]    # needs qemu-system-x86_64, ssh, and internet for the packages

The machine is the one of wifi612_vm.py: two radios as on the i29, and the third one is the access point of a neighbour, on
channel 44. It types the commands of trial E130 as the page has them, and looks at what OpenWrt does with our own networks: off while the
client looks for its access point, then on the channel of that one. Then the client in the bridge, with three addresses (refused) and four.
Last, the client mode of /pro/: from the access point and back, what netifd, the firewall and dnsmasq make of it, and nothing lost.

Does not prove: the wave600 driver (wave600-gen6b/mock/client.py does that, on a fake firmware). The radios here are mac80211's.
"""
import argparse
import os
import re
import sys
import tempfile
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wifi612_vm as w  # noqa: E402

NEIGHBOUR = """interface=up0
driver=nl80211
ssid=The phone
country_code=FR
hw_mode=a
channel=44
ieee80211n=1
wpa=2
wpa_key_mgmt=WPA-PSK
rsn_pairwise=CCMP
wpa_passphrase=passphrase-of-the-phone
wds_sta=1
ctrl_interface=/var/run/neighbour
"""
# It is another box: a network namespace of its own, or its address would be one of ours, behind our firewall
THERE = "ip netns exec neighbour "
ON = THERE + "hostapd -B -P /tmp/up.pid /tmp/up.conf >/dev/null; sleep 1; " + THERE + "ip addr replace 10.77.0.1/24 dev up0"
OWN = "iw dev | grep -A6 'Interface phy1-ap0' | grep channel; true"


def commands():
    """The two blocks of E130: the trial, and its way back"""
    with open(os.path.join(w.REPO, "docs/guides/I29_TRIALS.md"), encoding="utf-8") as fh:
        text = fh.read()
    part = text[text.index("**E130.**"):]
    blocks = re.findall(r"```sh\n(.*?)```", part, re.S)[:2]
    return [b.replace("NAME", "The phone").replace("PASSPHRASE", "passphrase-of-the-phone") for b in blocks]


def image_scripts(vm):
    """The image starts wpa_supplicant only for a client network: the same two changes of OpenWrt's scripts, from port/apply.sh"""
    with open(os.path.join(w.REPO, "research/kernel-6.12/port/apply.sh"), encoding="utf-8") as fh:
        lines = [x for x in fh.read().splitlines() if x.startswith("sed -i") and "wpa_supplicant" in x]
    for line in lines:
        vm.ssh("sh -s", input=line.replace('"$wpad_init"', "/etc/init.d/wpad").replace('"$mac80211_uc"', "/lib/netifd/wireless/mac80211.sh").encode())
    there = vm.sh("grep -c 'uci -q show wireless' /etc/init.d/wpad; grep -c \"global.ubus.list('wpa_supplicant')\" /lib/netifd/wireless/mac80211.sh").split()
    w.check(len(lines) == 2 and there == ["1", "1"], "the scripts of the image: %s" % there)
    vm.sh("/etc/init.d/wpad restart; wifi reload")


def client(vm):
    image_scripts(vm)
    print("=== our own networks", flush=True)
    for band in ("24g", "5g"):
        vm.rpc("setPrimarySsid", {"band": band, "ssid": "Maison", "encryption": "psk2-aes", "key": "secret-key-1", "disabled": False})
        vm.rpc("configGuard", {"action": "confirm"})
    if not w.check(vm.until("iw dev | grep ssid", r"(?s)(Maison.*){2}", 90) is not None, "both on the air"):
        return
    w.check("channel 36" in (vm.until(OWN, "channel", 30) or "") and not vm.sh("pidof wpa_supplicant"), "5 GHz on channel 36, and no wpa_supplicant")
    vm.sh("apk add ip-full hostapd-utils 2>&1 | tail -n 1; ip netns add neighbour; iw phy phy2 set netns name neighbour; " + THERE + "ip link set lo up; " +
          THERE + "iw phy phy2 interface add up0 type managed")
    vm.ssh("cat > /tmp/up.conf", input=NEIGHBOUR.encode())
    vm.sh(ON + "; " + THERE + "dnsmasq -C /dev/null --port=0 --interface=up0 --bind-dynamic --dhcp-range=10.77.0.10,10.77.0.20,1h --dhcp-leasefile=/tmp/up.leases --pid-file=/tmp/up-dhcp.pid")
    if not w.check("type AP" in vm.sh(THERE + "iw dev up0 info"), "the neighbour's is there, on channel 44"):
        print(vm.sh("iw dev; " + THERE + "iw dev; " + THERE + "hostapd /tmp/up.conf & sleep 3; kill $!"))
        return

    print("=== the commands of E130", flush=True)
    trial, back = commands()
    before = vm.sh("cat /etc/config/wireless /etc/config/network | md5sum")
    out = vm.sh(trial)
    print("      " + out.replace("\n", "\n      "), flush=True)
    link = vm.until("iw dev phy1-sta0 link; ifstatus wwan", r'(?s)SSID: The phone.*"address": "10\.77\.0\.1\d"', 60)
    w.check(link is not None and "freq: 5220" in link, "connected, with an address of its network")
    w.check(re.search(r"20 packets received, 0% packet loss", out) is not None, "the twenty pings of the trial have their answer")
    long = re.search(r"ping -c 20 .*", trial)[0].replace("-c 20", "-c 5 -s 1400")
    w.check("5 packets received" in vm.sh("C=phy1-sta0; " + long), "and long ones")
    own = vm.until(OWN, "channel 44", 60)
    w.check(own is not None, "our own network of that band is on its channel: %s" % own)
    w.check("Maison" in vm.sh("iw dev phy0-ap0 info") and vm.sh("pidof wpa_supplicant") != "", "the other band is as before; wpa_supplicant runs")
    w.check(vm.sh("cat /etc/config/wireless /etc/config/network | md5sum") == before, "nothing is saved")

    told = vm.sh(THERE + "hostapd_cli -p /var/run/neighbour -i up0 chan_switch 10 5240 ht 2>&1").strip()
    both = vm.until("iw dev phy1-sta0 link; " + OWN, r"(?s)freq: 5240.*channel 48", 30)
    w.check(both is not None, "the access point goes to channel 48: both follow (%s)" % told)

    vm.sh("kill $(cat /tmp/up.pid)")
    gone = vm.until("iw dev phy1-sta0 link; iw dev | grep -A6 'Interface phy1-ap0' | grep -c ssid", r"(?s)Not connected.*\b0$", 90)
    w.check(gone is not None, "it goes: our own network of that band is off too")
    vm.sh(THERE + "iw dev up0 set type managed; " + ON)
    again = vm.until("iw dev phy1-sta0 link; " + OWN, r"(?s)SSID: The phone.*channel 44", 120)
    w.check(again is not None, "it is back: the client and our own network too")

    vm.sh(back)
    there = vm.until(OWN, "channel 36", 90)
    w.check(there is not None and "phy1-sta0" not in vm.sh("iw dev") and vm.until("pidof wpa_supplicant || echo none", "none", 30) is not None and not vm.sh("uci changes"),
            "the way back: channel 36, no client, no wpa_supplicant: %s" % there)

    print("=== in the bridge", flush=True)
    vm.sh("uci set wireless.wwan=wifi-iface; uci set wireless.wwan.device=radio1; uci set wireless.wwan.mode=sta; uci set wireless.wwan.network=lan; "
          "uci set wireless.wwan.ssid='The phone'; uci set wireless.wwan.encryption=psk2; uci set wireless.wwan.key=passphrase-of-the-phone; i29-wifi-reload")
    time.sleep(20)
    w.check("SSID" not in vm.sh("iw dev phy1-sta0 link 2>&1") and "BRIDGE_NOT_ALLOWED" in vm.sh("logread"), "with three addresses: OpenWrt refuses it")
    w.check(not vm.sh(OWN) and "Maison" in vm.sh("iw dev phy0-ap0 info"), "and our own network of that band stays off with it: nobody may save that")
    vm.sh("uci set wireless.wwan.wds=1; i29-wifi-reload")
    four = vm.until("iw dev phy1-sta0 link; ls /sys/class/net/br-lan/brif; iw dev phy1-sta0 info", r"(?s)SSID: The phone.*phy1-sta0.*4addr: on", 60)
    w.check(four is not None, "with four (wds): connected, and in the bridge")
    w.check(vm.until(OWN, "channel 44", 60) is not None, "and our own network is there again, on its channel")
    vm.sh(back)
    vm.until(OWN, "channel 36", 90)


KEPT = "uci export network; uci export wireless; uci export dhcp; uci export firewall"


def page(vm):
    print("=== the client mode of /pro/", flush=True)
    # The socket has the name that it has on the i29
    vm.sh("uci -q delete network.@device[0].ports; uci add_list network.@device[0].ports=lan0; uci commit network; "
          "(sleep 1; ip link set eth0 down; ip link set eth0 name lan0; /etc/init.d/network restart) >/dev/null 2>&1 </dev/null &")
    time.sleep(8)
    for _ in range(40):
        if vm.sh("ls /sys/class/net/br-lan/brif", quiet=True) is not None:
            break
        time.sleep(3)
    w.check(vm.until("ls /sys/class/net/br-lan/brif; " + OWN, r"(?s)lan0.*channel 36", 90) is not None, "an access point, its socket lan0")
    w.no_dhcp_server(vm)
    before = vm.sh(KEPT)
    w.check(vm.rpc("getStatus")["caps"].get("client_mode") is False, "the page does not offer it: its trial is closed")
    w.check(vm.rpc("setTrial", {"name": "client", "on": True}).get("ok") is True and vm.rpc("getStatus")["caps"].get("client_mode") is True, "opened in Functions on Trial: offered")
    now = vm.rpc("getNetworkOverview")["device_mode"]
    # Its address stays the one that this test knows: the box of this machine has to look like another network
    vm.sh("ip route del default")
    r = vm.rpc("setDeviceMode", {"mode": "client", "wifi_band": "5g", "wifi_ssid": "The phone", "wifi_sec": "psk2", "wifi_key": "passphrase-of-the-phone", "sockets": "lan0",
                                 "lan_ip": now["lan_ip"], "lan_mask": now["lan_mask"]})
    if not w.check(r.get("ok") is True, "it becomes a client%s" % ("" if r.get("ok") else ": %s" % r)):
        return
    time.sleep(10)
    up = vm.until("ifstatus wan; iw dev phy1-sta0 link", r'(?s)"address": "10\.77\.0\.1\d".*SSID: The phone', 120)
    w.check(up is not None, "wan has an address of the other network, by the Wi-Fi")
    w.check(vm.until(OWN, "channel 44", 60) is not None and "Maison" in vm.sh("iw dev phy0-ap0 info"), "our own networks are there, the one of that band on its channel")
    fw = vm.until("nft list ruleset | grep phy1-sta0", r"(?s)input_wan.*srcnat_wan|srcnat_wan.*input_wan", 30)
    w.check(fw is not None, "the firewall: nothing comes in by the client, and what goes out takes its address")
    w.check("3 packets received" in vm.sh("ping -c 3 10.77.0.1"), "the other side answers")
    # i29-mode waits for the network first, then dnsmasq looks for another server
    serves = vm.until("cat /tmp/i29_mode.now; /etc/init.d/dnsmasq enabled && pidof dnsmasq", r"^client\n\d+", 90)
    w.check(serves is not None, "a DHCP server for our own network%s" % ("" if serves else ": " + vm.sh("cat /tmp/i29_mode.now; /etc/init.d/dnsmasq enabled; echo $?; ps w | grep 'dnsmas[q]\\|i29-mod[e]'")))
    link = vm.rpc("getModeStatus").get("link", {})
    w.check(link.get("connected") is True and link.get("ssid") == "The phone" and link.get("signal", 0) < 0 and str(link.get("ip", "")).startswith("10.77."), "/pro/ shows the network and its signal: %s" % link)
    vm.rpc("configGuard", {"action": "confirm"})
    r = vm.rpc("setDeviceMode", dict(now["profiles"]["ap"], mode="ap"))
    w.check(r.get("ok") is True, "an access point again%s" % ("" if r.get("ok") else ": %s" % r))
    time.sleep(10)
    back = vm.until(OWN + "; ls /sys/class/net/br-lan/brif", r"(?s)channel 36.*lan0", 120)
    w.check(back is not None and "phy1-sta0" not in vm.sh("iw dev") and vm.until("pidof wpa_supplicant || echo none", "none", 30) is not None, "channel 36, no client, no wpa_supplicant")
    after = vm.sh(KEPT)
    w.check(after == before, "every setting as before, to the letter")
    if after != before:
        old, new = before.splitlines(), after.splitlines()
        print("\n".join(["- " + x for x in old if x not in new] + ["+ " + x for x in new if x not in old]))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache", default=os.path.join(tempfile.gettempdir(), "i29-vm-cache"))
    a = ap.parse_args()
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
    vm = w.VM(work, image)
    try:
        vm.boot()
        w.prepare(vm, work)
        client(vm)
        if not w.failures:
            page(vm)
        if w.failures:
            print(vm.sh("iw dev; wifi status | head -80; logread | tail -60"))
    finally:
        vm.p.kill()
        vm.p.wait()
    print("\nA client network on virtual radios " + ("PASSED" if not w.failures else "FAILED (%d)" % len(w.failures)))
    sys.exit(1 if w.failures else 0)


if __name__ == "__main__":
    main()
