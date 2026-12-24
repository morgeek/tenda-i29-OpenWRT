#!/usr/bin/env python3
"""Several SSIDs on the wave600 driver: hostapd, clients and traffic on the fake firmware.

Runs in the test kernel (run.sh). Arguments: gen6b and dc, the module parameters of wave600_mock.
"""
import errno
import hashlib
import hmac
import os
import re
import select
import socket
import struct
import subprocess
import sys
import time

GEN6B, DC = sys.argv[1], sys.argv[2]
DBG = "/sys/kernel/debug/wave600_mock/"
HOME, GUEST, IOT = "02:50:43:00:00:10", "02:50:43:00:00:11", "02:50:43:00:00:12"
LAPTOP, VISITOR, LAMP = "02:aa:88:8e:00:01", "02:aa:00:00:00:02", "02:aa:00:00:00:03"
PHONE = "02:aa:00:00:00:04"
failures = []


def mac(text):
    return bytes.fromhex(text.replace(":", ""))


def sh(cmd, limit=90):
    try:
        res = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=limit)
    except subprocess.TimeoutExpired:
        stuck(cmd, limit)
    return res.returncode, (res.stdout + res.stderr).strip()


def stuck(what, seconds):
    """Something never ends: show where every task waits in the driver, and stop."""
    print(f"  FAIL: {what}\n        did not end in {seconds} s", flush=True)
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            name, stack = (open(f"/proc/{pid}/{part}").read() for part in ("comm", "stack"))
        except OSError:
            continue
        if re.search(r"wave600|cfg80211|napi|rtnl|__flush_work", stack):
            print(f"        {pid} {name.strip()}: " + " < ".join(re.findall(r"\] (\S+?)\+", stack)[:12]))
    print("\n".join(subprocess.run("dmesg | tail -25", shell=True, capture_output=True, text=True).stdout.splitlines()))
    print("SCENARIO FAILED: it did not end", flush=True)
    os._exit(1)


def check(cond, what, info=""):
    print(("  ok: " if cond else "  FAIL: ") + what + ("" if cond else f"\n        {str(info)[-900:]}"), flush=True)
    if not cond:
        failures.append(what)


def log():
    with open(DBG + "log") as fh:
        return fh.read().splitlines()


def until(done, seconds=20, more=0.0):
    """The firmware log, read until done(lines) is true: a fixed time is too short on a busy computer. "more": then go on for
    so long, for what must not come."""
    lines, end = [], time.time() + seconds
    while not done(lines) and time.time() < end:
        lines += log()
    time.sleep(more)
    return lines + (log() if more else [])


def cmd(text):
    with open(DBG + "cmd", "w") as fh:
        fh.write(text)


def count(lines, pattern):
    return sum(1 for line in lines if re.search(pattern, line))


# ---------------------------------------------------------------- 802.11 frames of a client
def ie(num, data):
    return bytes([num, len(data)]) + data


RSN = ie(48, bytes.fromhex("0100000fac040100000fac040100000fac020000"))


def mgmt(fc, bssid, sta, body):
    dst = mac(bssid) if bssid else b"\xff" * 6
    return struct.pack("<HH", fc, 0) + dst + mac(sta) + dst + b"\0\0" + body


def associate(vap, bssid, sta, ssid, rsn):
    cmd(f"rxm 0 {vap} " + mgmt(0xB0, bssid, sta, struct.pack("<HHH", 0, 1, 0)).hex())
    lines = until(lambda seen: count(seen, rf"^MTX 0\.{vap} \S+ len=\d+ b000\w{{4}}{mac(sta).hex()}"))
    rates = ie(1, bytes([0x8C, 0x12, 0x98, 0x24, 0xB0, 0x48, 0x60, 0x6C]))
    body = struct.pack("<HH", 0x0431 if rsn else 0x0421, 10) + ie(0, ssid.encode()) + rates + (RSN if rsn else b"")
    cmd(f"rxm 0 {vap} " + mgmt(0x00, bssid, sta, body).hex())
    answer = rf"^MTX 0\.{vap} \S+ len=\d+ 1000\w{{4}}{mac(sta).hex()}"
    return lines + until(lambda seen: from_ap(seen, vap, sta, bssid) if rsn else count(seen, answer), more=0.3)


def signal_of(name, sta):
    found = re.search(r"signal:\s*(-?\d+)", sh(f"iw dev {name} station get {sta}")[1])
    return int(found[1]) if found else None


def eapol_key(info, replay, nonce, data, kck):
    """EAPOL-Key frame of a WPA2 client, with its MIC."""
    body = struct.pack(">BHHQ", 2, info, 0, replay) + nonce + bytes(32)
    frame = struct.pack(">BBH", 1, 3, len(body) + 18 + len(data)) + body + bytes(16) + struct.pack(">H", len(data)) + data
    mic = hmac.new(kck, frame, hashlib.sha1).digest()[:16]
    return frame[:81] + mic + frame[97:]


def from_ap(lines, vap, sta, bssid):
    """Last EAPOL frame the AP sent to a client."""
    head = mac(sta).hex() + mac(bssid).hex() + "888e"
    found = re.findall(rf"MTX 0\.{vap} sid\d+ len=\d+ {head}(\w+)", "\n".join(lines))
    return bytes.fromhex(found[-1]) if found else None


def join(vap, bssid, sta, ssid, password):
    """Associate, then run the client side of the WPA2 handshake. Returns the firmware log."""
    lines = associate(vap, bssid, sta, ssid, True)
    msg1 = from_ap(lines, vap, sta, bssid)
    if not msg1:
        return lines
    snonce, anonce, replay = os.urandom(32), msg1[17:49], struct.unpack(">Q", msg1[9:17])[0]
    pmk = hashlib.pbkdf2_hmac("sha1", password.encode(), ssid.encode(), 4096, 32)
    seed = b"Pairwise key expansion\0" + b"".join(sorted((mac(bssid), mac(sta)))) + b"".join(sorted((anonce, snonce)))
    kck = hmac.new(pmk, seed + b"\0", hashlib.sha1).digest()[:16]
    eth = mac(bssid) + mac(sta) + b"\x88\x8e"
    cmd(f"rxe 0 {vap} " + (eth + eapol_key(0x010A, replay, snonce, RSN, kck)).hex())
    # The third message, or the first one once more: that is how the AP refuses a wrong password
    more = until(lambda seen: from_ap(seen, vap, sta, bssid))
    msg3 = from_ap(more, vap, sta, bssid)
    if msg3 and msg3[5:7] == b"\x13\xca":
        cmd(f"rxe 0 {vap} " + (eth + eapol_key(0x030A, struct.unpack(">Q", msg3[9:17])[0], bytes(32), b"", kck)).hex())
        more += until(lambda seen: count(seen, rf"^PORT_OPEN 0\.{vap} "))
    return lines + more


# ---------------------------------------------------------------- data, seen from each interface
class Listen:
    def __init__(self, names):
        self.socks = {}
        for name in names:
            sk = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(0x88B5))
            sk.bind((name, 0x88B5))
            self.socks[name] = sk

    def heard(self):
        out = []
        for name, sk in self.socks.items():
            while select.select([sk], [], [], 0.15)[0]:
                try:
                    if sk.recv(2000)[12:14] == b"\x88\xb5":
                        out.append(name)
                except OSError:  # the interface is gone
                    break
        return out


def received(name, sta):
    """What the driver counted for a client: (packets, bytes), as iw, /pro/ and Home Assistant read it."""
    out = sh(f"iw dev {name} station get {sta}")[1]
    return tuple(int(re.search(rf"rx {what}:\s*(\d+)", out)[1]) for what in ("packets", "bytes"))


def receive(vap, sid, src, subif=None, radio=0):
    """A client sends one frame of 74 bytes. Returns the interfaces that received it."""
    frame = b"\xff" * 6 + mac(src) + b"\x88\xb5" + b"hello".ljust(60, b".")
    if DC == "1":
        # Both radios share the DMA channel: the port is always the last one configured (9)
        cmd(f"dc 9 {(vap << 8 | sid) if subif is None else subif} {frame.hex()}")
    else:
        cmd(f"rx {radio} {vap} {sid} {frame.hex()}")
    return ears.heard()


def send(name, dst, proto=0x88B5, payload=None, src="02:bb:00:00:00:01", times=1):
    payload = (b"reply" if payload is None else payload).ljust(46, b".")
    frame = mac(dst) + mac(src) + struct.pack("!H", proto) + payload
    sk = socket.socket(socket.AF_PACKET, socket.SOCK_RAW)
    sk.bind((name, 0))
    for _ in range(times):
        sk.send(frame)
    sk.close()
    time.sleep(0.1)
    return [line for line in log() if re.match(r"(TX|DCTX) ", line)]


def arp_probe():
    src = b"\xc0\x00\x02\x01"
    dst = b"\xc0\x00\x02\x02"
    return struct.pack("!HHBBH", 1, 0x0800, 6, 4, 1) + b"\x02\xbb\0\0\0\1" + src + bytes(6) + dst


def udp4(mac_dst, ip_dst, port):
    udp = struct.pack("!HHHH", 40000, port, 20, 0) + bytes(12)
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(udp), 0, 0, 255, 17, 0, b"\xc0\x00\x02\x01", socket.inet_aton(ip_dst))
    return mac_dst, 0x0800, ip + udp


def ipv6_packet(dst, next_header, payload):
    ip = struct.pack("!IHBB16s16s", 6 << 28, len(payload), next_header, 255,
                     bytes.fromhex("fe800000000000000000000000000001"), bytes.fromhex(dst))
    return ip + payload


def udp6(mac_dst, ip_dst, port):
    return mac_dst, 0x86DD, ipv6_packet(ip_dst, 17, struct.pack("!HHHH", 40000, port, 20, 0) + bytes(12))


def nd_packet(kind):
    if kind == 135:
        dst = "ff0200000000000000000001ff000002"
        mac_dst = "33:33:ff:00:00:02"
    else:
        dst = "ff020000000000000000000000000001"
        mac_dst = "33:33:00:00:00:01"
    icmp = bytes((kind, 0)) + bytes(22)
    return mac_dst, 0x86DD, ipv6_packet(dst, 58, icmp)


ARP = ("ff:ff:ff:ff:ff:ff", 0x0806, arp_probe())
# What a client needs to join the network and to find devices: always copied to each station
ESSENTIAL = [
    ("ARP", *ARP),
    ("DHCP reply", *udp4("ff:ff:ff:ff:ff:ff", "255.255.255.255", 68)),
    ("IPv4 mDNS", *udp4("01:00:5e:00:00:fb", "224.0.0.251", 5353)),
    ("SSDP", *udp4("01:00:5e:7f:ff:fa", "239.255.255.250", 1900)),
    ("WS-Discovery", *udp4("01:00:5e:7f:ff:fa", "239.255.255.250", 3702)),
    ("LLMNR", *udp4("01:00:5e:00:00:fc", "224.0.0.252", 5355)),
    ("IPv6 mDNS", *udp6("33:33:00:00:00:fb", "ff0200000000000000000000000000fb", 5353)),
    ("DHCPv6", *udp6("33:33:00:01:00:02", "ff020000000000000000000000010002", 547)),
    ("IPv6 router advertisement", *nd_packet(134)),
    ("IPv6 NS", *nd_packet(135)),
    ("IPv6 NA", *nd_packet(136)),
]
STREAM = udp4("01:00:5e:01:02:03", "239.1.2.3", 5004)
VLAN_ARP = ("ff:ff:ff:ff:ff:ff", 0x8100, struct.pack("!HH", 10, 0x0806) + arp_probe())


def set_param(name, value):
    with open(f"/sys/module/wave600_mock/parameters/{name}", "w") as fh:
        fh.write(str(value))


def sid_of(lines, sta):
    found = re.search(r"STA_ADD 0\.(\d+) sid=(\d+) " + sta, "\n".join(lines))
    return (int(found[1]), int(found[2])) if found else (None, None)


os.makedirs("/run/hostapd", exist_ok=True)
with open("/tmp/hostapd.conf", "w") as fh:
    fh.write(f"""interface=wlan0
driver=nl80211
ctrl_interface=/run/hostapd
country_code=FR
hw_mode=g
channel=6
ieee80211n=1
ssid=Home
bssid={HOME}
wpa=2
wpa_key_mgmt=WPA-PSK
rsn_pairwise=CCMP
wpa_passphrase=home-password
bss=wlan0-guest
ssid=Guest
bssid={GUEST}
wpa=2
wpa_key_mgmt=WPA-PSK
rsn_pairwise=CCMP
wpa_passphrase=guest-password
bss=wlan0-iot
ssid=IoT
bssid={IOT}
""")

print(f"=== gen6b={GEN6B} dc={DC}: interfaces")
rc, out = sh(f"insmod /wave600_mock.ko gen6b={GEN6B} dc={DC} && ip link set wlan0 address {HOME} && iw dev")
check(rc == 0 and "wlan0" in out and "wlan1" in out, "one interface per radio at probe", out)
rx_buffers = open("/sys/kernel/debug/wave600_mock/rx_buffers").read().strip()
# gen6b without the switch: as many as the RX ring holds (patch 0004; the ring of this mock has 64 places)
check(rx_buffers == {"11": "0", "10": "63"}.get(GEN6B + DC, "64"), "no host receive buffers when the switch takes the frames (20480 announced on the i29)", rx_buffers)
phy = open("/sys/class/net/wlan0/phy80211/name").read().strip()
rcs = [sh(f"iw phy {phy} interface add extra{i} type __ap")[0] for i in range(1, 9)]
check(rcs == [0] * 7 + [rcs[7]] and rcs[7] != 0, "7 more interfaces, the 9th is refused", rcs)
macs = re.findall(r"link/ether (\S+)", sh("ip link show")[1])
check(len(set(macs)) == len(macs) == 9, "every interface has its own address", macs)
check(sh("iw dev wlan0 del")[0] != 0, "the first interface cannot be deleted")
rcs = [sh(f"iw dev extra{i} del")[0] for i in range(1, 8)]
check(rcs == [0] * 7 and "extra" not in sh("iw dev")[1], "interfaces deleted", rcs)
check(not count(log(), "ADD_VAP|ENABLE_RADIO"), "idle interfaces leave the firmware alone")

print("=== hostapd with three SSIDs")
hostapd = subprocess.Popen(["hostapd", "-d", "-f", "/tmp/hostapd.log", "/tmp/hostapd.conf"])
lines = until(lambda lines: count(lines, r"^SET_BSS 0\.2$"), more=1)
check(hostapd.poll() is None and "AP-ENABLED" in open("/tmp/hostapd.log").read(), "hostapd runs", open("/tmp/hostapd.log").read())
for vap, (bssid, ssid) in enumerate(((HOME, "Home"), (GUEST, "Guest"), (IOT, "IoT"))):
    check(count(lines, rf"^ADD_VAP 0\.{vap} {bssid}$") == 1 and count(lines, rf"^BEACON 0\.{vap} ssid={ssid}$") >= 1
          and count(lines, rf"^SET_BSS 0\.{vap}$") == 1, f"{ssid}: own VAP, BSSID and beacon", "\n".join(lines))
for what in ("PRE_ACTIVATE 0", "ENABLE_RADIO 0 1", "SET_CHAN 0 "):
    check(count(lines, "^" + what) == 1, f"radio set up once: {what}", "\n".join(lines))
keys = dict(re.findall(r"SET_KEY 0\.(\d) sid=\w+ idx=1 key=(\w+)", "\n".join(lines)))
check(set(keys) == {"0", "1"} and keys["0"] != keys["1"], "Home and Guest have different group keys", keys)
if GEN6B == "1":
    check(count(lines, "^BEACON_INFO 0.[012] group=0$") == 3, "beacon interval set for each VAP", "\n".join(lines))

print("=== clients")
cmd("rxm 0 0 " + mgmt(0x40, None, LAPTOP, ie(0, b"") + ie(1, bytes([0x8C, 0x12]))).hex())
answers = until(lambda lines: count(lines, r"^MTX 0\.\d \S+ len=\d+ 5000") >= 3)
answers = {m[1]: m[0] for m in re.findall(r"MTX 0\.(\d) \S+ len=\d+ 5000\w{4}\w{12}(\w{12})", "\n".join(answers))}
check(answers == {mac(HOME).hex(): "0", mac(GUEST).hex(): "1", mac(IOT).hex(): "2"}, "each SSID answers a probe request", answers)
where = {}
lines = join(0, HOME, VISITOR, "Home", "guest-password")
check(from_ap(lines, 0, VISITOR, HOME) and not count(lines, "PORT_OPEN"), "Home refuses the password of Guest", "\n".join(lines))
for sta, vap, bssid, ssid, password in ((LAPTOP, 0, HOME, "Home", "home-password"), (VISITOR, 1, GUEST, "Guest", "guest-password"),
                                        (LAMP, 2, IOT, "IoT", None)):
    lines = join(vap, bssid, sta, ssid, password) if password else associate(vap, bssid, sta, ssid, False)
    where[sta] = sid_of(lines, sta)
    check(where[sta][0] == vap, f"{ssid}: client associated on its own VAP", "\n".join(lines) + open("/tmp/hostapd.log").read()[-500:])
    if password:
        sid = where[sta][1]
        check(count(lines, rf"^SET_KEY 0\.{vap} sid={sid:x} idx=0 ") == 1 and count(lines, rf"^PORT_OPEN 0\.{vap} sid={sid}$") == 1,
              f"{ssid}: WPA2 handshake completed, pairwise key set on its VAP", "\n".join(lines))
check(len({s for _, s in where.values()}) == 3, "station IDs differ", where)
stations = {name: re.findall(r"Station (\S+)", sh(f"iw dev {name} station dump")[1]) for name in ("wlan0", "wlan0-guest", "wlan0-iot")}
check(stations == {"wlan0": [LAPTOP], "wlan0-guest": [VISITOR], "wlan0-iot": [LAMP]}, "each interface lists its own client", stations)

cmd("rxm 0 0 " + (struct.pack("<HH", 0x80, 0) + b"\xff" * 6 + mac("02:bb:00:00:00:01") * 2 + b"\0\0").hex())
time.sleep(0.5)
check("cut here" not in sh("dmesg")[1], "a beacon cut short leaves no warning", sh("dmesg | grep -A6 'cut here'")[1])

print("=== isolation")
sh("ip link set wlan1 up")
ears = Listen(("wlan0", "wlan0-guest", "wlan0-iot", "wlan1"))
for sta, name in ((LAPTOP, "wlan0"), (VISITOR, "wlan0-guest"), (LAMP, "wlan0-iot")):
    before = received(name, sta)
    heard = receive(*where[sta], sta)
    check(heard == [name], f"frame of {name}'s client reaches {name} only", heard)
    now = received(name, sta)
    check((now[0] - before[0], now[1] - before[1]) == (1, 74), f"{name} counts it for its client: 1 packet, 74 bytes", (before, now))
if DC == "1":
    before = received("wlan0", LAPTOP), received("wlan0-guest", VISITOR)
    vap, sid = where[VISITOR]
    check(receive(vap, sid, LAPTOP) == [], "a guest that forges a Home client's address reaches nothing")
    check(receive(vap, sid, "02:cc:00:00:00:99") == [], "a guest with an unknown address reaches nothing")
    check(receive(0, where[LAPTOP][1], VISITOR) == [], "a Home client that forges a guest's address reaches nothing")
    now = received("wlan0", LAPTOP), received("wlan0-guest", VISITOR)
    check(now == before, "forged frames are counted for nobody", (before, now))
log()
for name, good, bad in (("wlan0", LAPTOP, VISITOR), ("wlan0-guest", VISITOR, LAPTOP), ("wlan0-iot", LAMP, LAPTOP)):
    vap, sid = where[good]
    lines = send(name, good)
    check(len(lines) == 1 and f"TX 0.{vap} sid{sid} " in lines[0], f"{name} transmits to its client", lines)
    lines = send(name, bad)
    check(lines == [], f"{name} does not transmit to another SSID's client", lines)
    lines = send(name, "ff:ff:ff:ff:ff:ff")
    if DC == "1":
        check(len(lines) == 1 and f"TX 0.{vap} sid{sid} " in lines[0], f"{name}: broadcast copied as unicast on its own VAP", lines)
        for protocol, *frame in ESSENTIAL:
            lines = send(name, *frame)
            check(len(lines) == 1 and f"TX 0.{vap} sid{sid} " in lines[0], f"{name}: {protocol} copied only to its own VAP's station", lines)
    else:
        check(len(lines) == 1 and f"TX 0.{vap} mc" in lines[0], f"{name}: broadcast leaves on its own VAP", lines)

if DC == "1":
    vap, sid = where[LAPTOP]
    one, group = f"TX 0.{vap} sid{sid} ", f"TX 0.{vap} mc"
    set_param("dc_mcast_rate", 10)
    time.sleep(1.2)  # a new second for the limit
    lines = send("wlan0", *STREAM, times=30)
    copied = [one in line for line in lines]
    check(len(lines) == 30 and copied[:10] == [True] * 10 and not all(copied) and all(one in line or group in line for line in lines),
          "a stream is copied up to dc_mcast_rate, the rest takes the group path", lines)
    set_param("dc_mcast_rate", 0)
    time.sleep(1.2)
    lines = send("wlan0", *STREAM)
    check(len(lines) == 1 and group in lines[0], "dc_mcast_rate=0: other traffic on the group path", lines)
    for protocol, *frame in [*ESSENTIAL, ("ARP in a VLAN", *VLAN_ARP)]:
        lines = send("wlan0", *frame)
        check(len(lines) == 1 and one in lines[0], f"dc_mcast_rate=0: {protocol} still copied", lines)
    set_param("dc_mcast_rate", 100)
    set_param("dc_mcast_to_ucast", 0)
    lines = send("wlan0", *ARP)
    check(len(lines) == 1 and group in lines[0], "dc_mcast_to_ucast=0: ARP on the group path", lines)
    set_param("dc_mcast_to_ucast", 1)

    cmd("prefetch")
    lines = [line for line in log() if line.startswith("PREFETCH")]
    check(lines == ["PREFETCH returned=0 cleared=0"],
          "the CPU leaves the receive buffers of prefetched descriptors alone", lines)

print("=== the signal of a client goes to the firmware (0022)")
BEACON = struct.pack("<QHH", 0, 100, 0x0421) + ie(0, b"Neighbour") + ie(1, bytes([0x82, 0x84]))


def arrive(sta, at_auth, at_assoc):
    """A client joins IoT. Between its two frames, a neighbour and another client are heard much louder than it."""
    cmd(f"signal {at_auth}")
    cmd("rxm 0 2 " + mgmt(0xB0, IOT, sta, struct.pack("<HHH", 0, 1, 0)).hex())
    until(lambda seen: count(seen, rf"^MTX 0\.2 \S+ len=\d+ b000\w{{4}}{mac(sta).hex()}"))
    cmd("signal -20")
    cmd("rxm 0 0 " + mgmt(0x80, None, "02:cc:00:00:00:01", BEACON).hex())
    cmd("rxm 0 2 " + mgmt(0xB0, IOT, "02:cc:00:00:00:02", struct.pack("<HHH", 0, 1, 0)).hex())
    cmd(f"signal {at_assoc}")
    rates = ie(1, bytes([0x8C, 0x12, 0x98, 0x24, 0xB0, 0x48, 0x60, 0x6C]))
    cmd("rxm 0 2 " + mgmt(0x00, IOT, sta, struct.pack("<HH", 0x0421, 10) + ie(0, b"IoT") + rates).hex())
    lines = until(lambda seen: count(seen, rf"^MTX 0\.2 \S+ len=\d+ 1000\w{{4}}{mac(sta).hex()}"), more=0.3)
    told = re.findall(rf"^STA_ADD 0\.2 sid=\d+ {sta} .*rssi=(-?\d+)$", "\n".join(lines), re.M)
    shown = signal_of("wlan0-iot", sta)
    cmd("signal -20")
    cmd("rxm 0 2 " + mgmt(0xC0, IOT, sta, struct.pack("<H", 3)).hex())
    until(lambda seen: count(seen, r"^STA_REMOVE 0\.2 "))
    return [int(t) for t in told], shown


for at_auth, at_assoc, told, shown, what in (
        (-71, -74, -74, -74, "the one of its association request"),
        (-71, 0, -71, -71, "the one of its authentication when the request has no measure"),
        (0, 0, -128, None, "none measured, not even the one of its last visit: the slowest first rate, and iw shows no signal")):
    got = arrive(PHONE, at_auth, at_assoc)
    check(got == ([told], shown), what, got)
cmd("signal -55")

print("=== a client changes network")
lines = associate(2, IOT, VISITOR, "IoT", False)
where[VISITOR] = sid_of(lines, VISITOR)
check(where[VISITOR][0] == 2 and count(lines, r"^STA_REMOVE 0\.1 ") == 1, "removed from Guest, added to IoT", "\n".join(lines))
check(VISITOR not in sh("iw dev wlan0-guest station dump")[1], "Guest forgot it")
heard = receive(*where[VISITOR], VISITOR)
check(heard == ["wlan0-iot"], "its frames now reach IoT", heard)
if DC == "1":
    log()
    both = {f"sid{where[sta][1]}" for sta in (LAMP, VISITOR)}
    lines = send("wlan0-iot", *ARP)
    check(len(lines) == 2 and {line.split()[2] for line in lines} == both, "ARP copied to both clients of IoT", lines)
    lines = send("wlan0-iot", *ARP, src=VISITOR)
    check(len(lines) == 1 and f" sid{where[LAMP][1]} " in lines[0], "a client's own broadcast does not come back to it", lines)

if DC == "1":
    print("=== group frames when the queue to the chip is nearly full (T147)")
    crowd = [f"02:aa:00:00:01:{n:02x}" for n in range(10)]
    for sta in crowd:
        where[sta] = sid_of(associate(2, IOT, sta, "IoT", False), sta)
    iot = {LAMP, VISITOR, *crowd}
    owner = {f"sid{where[sta][1]}": sta for sta in iot}
    check(len(owner) == 12 and {where[sta][0] for sta in iot} == {2}, "twelve clients on IoT", where)

    def told(waiting, **frame):
        """One group frame, while so many frames of others wait. Returns the clients that receive it, under their own address."""
        cmd(f"queue {waiting}")
        lines = [line.split() for line in send("wlan0-iot", *ARP, **frame)]
        return {owner[sid] for _, _, sid, _, data in lines if bytes.fromhex(data[:12]) == mac(owner[sid])}

    def not_sent():
        return int(open("/sys/class/net/wlan0-iot/statistics/tx_dropped").read())

    before = not_sent()
    lost = [iot - told(24) for _ in range(4)]
    check(len(lost[0]) == 4 and lost == lost[:1] * 4 and not_sent() == before,
          "dc_mcast_fair=0: the same four clients lose every frame, and no counter says so", (lost, not_sent() - before))
    set_param("dc_mcast_fair", 1)
    lost = [iot - told(24) for _ in range(4)]
    check(not any(lost) and not_sent() == before, "dc_mcast_fair=1: each of them has every frame", (lost, not_sent() - before))
    check(iot - told(24, src=VISITOR) == {VISITOR}, "a client's own frame does not come back to it")
    lost = [iot - told(136) for _ in range(6)]
    check([sum(sta in one for one in lost) for sta in iot] == [2] * 12 and not any(a & b for a, b in zip(lost, lost[1:])),
          "room for eight copies only: every client has four frames of six, and never misses two in a row", lost)
    check(not_sent() == before + 24, "and every copy that finds no room is counted", not_sent() - before)
    check(told(144) == set() and told(-1) == iot, "no room at all, then a queue that moves again")
    set_param("dc_mcast_fair", 0)

    def ways(times):
        """How many copies, and how many frames by the group path."""
        lines = send("wlan0-iot", *ARP, times=times)
        return count(lines, r" sid\d+ "), count(lines, r" mc\d+ ")

    set_param("dc_mcast_copies", 24)
    time.sleep(1.2)  # a new second for the limit
    got = ways(6)
    check(got == (24, 4), "dc_mcast_copies=24: ARP is copied twice to twelve clients, then takes the group path", got)
    check("flooding the network" in sh("dmesg")[1], "the log says so")
    time.sleep(1.2)
    got = ways(1)
    check(got == (12, 0), "copied again a second later", got)
    set_param("dc_mcast_copies", 0)
    got = ways(6)
    check(got == (72, 0), "dc_mcast_copies=0: no limit for ARP", got)
    for sta in crowd:
        cmd("rxm 0 2 " + mgmt(0xC0, IOT, sta, struct.pack("<H", 3)).hex())
        del where[sta]
    gone = until(lambda seen: count(seen, r"^STA_REMOVE 0\.2 ") >= len(crowd))
    check(count(gone, r"^STA_REMOVE 0\.2 ") == len(crowd), "the ten others leave", "\n".join(gone))

print("=== statistics of the firmware")


def fw_stats():
    """What a program that reads fw_stats gets: {first word of the line: the others}, or the name of the error."""
    try:
        text = open(DBG + "fw_stats").read()
    except OSError as err:
        return errno.errorcode[err.errno]
    return {line.split()[0]: line.split()[1:] for line in text.splitlines() if line[0] != "#"}


def retries(sta):
    out = sh(f"iw dev wlan0 station get {sta}")[1]
    found = [re.search(rf"tx {what}:\s*(\d+)", out) for what in ("retries", "failed")]
    return tuple(int(m[1]) if m else None for m in found), out


log()
time.sleep(2.5)
check(not count(log(), "^STATS"), "nobody asks for them by default, with clients on the air")
if GEN6B == "1":
    got = fw_stats()
    lines = log()
    sid = str(where[LAPTOP][1])
    check(isinstance(got, dict) and got["radio0"][:5] == ["6", "6", "40", "55", "-93"] and got["radio1"][2:5] == ["41", "56", "-90"]
          and got["radio0"][5:] == [str((1 << 32) + 10 + i) for i in range(6)] and count(lines, "^STATS") == 1,
          "one request: channel, load, noise of the best antenna", (got, lines))
    check(got[LAPTOP] == ["0.0", sid, "he", "40", "2", "9", "2", "38", "7", "-50", "-52", "100", "1500", "2", "3", "13", "11", "17", "19", "5"]
          and {VISITOR, LAMP} < set(got), "one line for each client: rate, signal, retries", got)
    begin = time.time()
    good = sum(isinstance(fw_stats(), dict) for _ in range(40))
    most = (time.time() - begin) / 0.2 + 2
    asked = count(log(), "^STATS")
    check(good == 40 and asked <= most, "forty readings in a row share the answers", (good, asked, most))
    check(retries(LAPTOP)[0] == (None, None), "stats_period=0: iw shows no retries", retries(LAPTOP))
    set_param("stats_period", 1)
    time.sleep(4.5)
    (again, lost), out = retries(LAPTOP)
    check(again and again * 5 == lost * 3 and again < 1000 and re.search(r"tx bitrate:.*HE-MCS 9 HE-NSS 2 HE-GI 0 ", out),
          "stats_period=1: iw shows the retries since the first reading, and the real rate", out)

print("=== firmware crash")
cmd("crash")
time.sleep(3)
lines = log()
check(all(count(lines, rf"^ADD_VAP 0\.{v} ") == 1 and count(lines, rf"^SET_BSS 0\.{v}$") == 1 for v in range(3))
      and count(lines, "^PRE_ACTIVATE 0") == 1 and count(lines, "^SET_CHAN 0 ") == 1, "the three SSIDs come back", "\n".join(lines))
lines = join(0, HOME, LAPTOP, "Home", "home-password")
where[LAPTOP] = sid_of(lines, LAPTOP)
heard = receive(*where[LAPTOP], LAPTOP) if where[LAPTOP][0] is not None else None
check(heard == ["wlan0"], "a client reconnects and its frames arrive", (heard, lines))

if GEN6B == "1":
    time.sleep(4.5)
    (again, lost), out = retries(LAPTOP)
    check(again and again * 5 == lost * 3 and again < 1000, "the retries start again from the counters of the restarted firmware", out)
    set_param("stats_period", 0)

if DC == "1":
    cmd("port")
    lines = [line for line in log() if line.startswith("PORT")]
    check(lines == ["PORT resets=1 open=1 on=1 ring=1 irq=0x0 umt=1"],
          "the switch port and its DMA channel are on again after the crash", lines)

print("=== channel switch, removal of one SSID, stop")
rc, out = sh("hostapd_cli -p /run/hostapd -i wlan0 chan_switch 5 2462 bandwidth=20 ht")
time.sleep(1)
lines = log()
check(count(lines, "^SET_CHAN 0 ") == 1 and "channel 11" in sh("iw dev wlan0-guest info")[1], "one switch moves the radio and every SSID", (out, lines, open("/tmp/hostapd.log").read()[-700:]))
check(sh("iw dev wlan0-guest del")[0] == 0, "Guest interface deleted while its AP runs")
lines = log()
check(count(lines, r"^REMOVE_VAP 0\.1") == 1 and not count(lines, "ENABLE_RADIO|REMOVE_VAP 0.[02]"), "only the Guest VAP is removed", "\n".join(lines))
heard = receive(*where[LAPTOP], LAPTOP)
check(heard == ["wlan0"], "Home still works", heard)

print("=== 5 GHz reconfigured during a firmware crash")
FIVE = open("/sys/class/net/wlan1/address").read().strip()
phy5 = open("/sys/class/net/wlan1/phy80211/name").read().strip()
BEACON = (struct.pack("<HH", 0x80, 0) + b"\xff" * 6 + mac(FIVE) * 2 + bytes(10) + struct.pack("<HH", 100, 1) + ie(0, b"Five")
          + ie(1, bytes([0x8C, 0x12, 0x98, 0x24, 0xB0, 0x48, 0x60, 0x6C])))
START, STOP = f"iw dev wlan1 ap start Five 5180 100 2 head {BEACON.hex()}", "iw dev wlan1 ap stop"


def tune(name, value):
    with open(DBG + name, "w") as fh:
        fh.write(str(value))


def crash_during(command):
    """Firmware crash while the driver waits for the answer to a request of this 5 GHz command (2), not of the 2.4 GHz hostapd (1)."""
    log()
    tune("answer_ms", 300)
    running = subprocess.Popen(command.split(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + 10
    while time.time() < deadline and open(DBG + "waiting").read().strip() != "2":
        time.sleep(0.01)
    cmd("crash")
    tune("answer_ms", 0)
    begin = time.time()
    running.wait(60)
    took = time.time() - begin
    time.sleep(4)
    return running.returncode, took, log()


def after_restart(lines):
    """What the firmware was asked since it started again."""
    return lines[len(lines) - 1 - lines[::-1].index("RESET"):] if "RESET" in lines else []


tune("boot_ms", 1000)
rc, out = sh(START)
lines = log()
check(rc == 0 and count(lines, "^SET_BSS 1.0$") == 1, "5 GHz AP started", (rc, out, lines))

rc, took, lines = crash_during(STOP)
asked = after_restart(lines)
check(asked and not count(asked, r"^(ADD_VAP|SET_BSS|ENABLE_RADIO) 1"), "crash while the AP stops: it does not come back", "\n".join(asked))
check(took < 3, f"the stop does not wait for the dead firmware ({took:.1f} s)")
check(all(count(asked, rf"^SET_BSS 0\.{v}$") == 1 for v in (0, 2)), "the 2.4 GHz SSIDs come back", "\n".join(asked))
rc, out = sh(START)
lines = log()
check(rc == 0 and count(lines, r"^ADD_VAP 1\.0") == count(lines, "^ENABLE_RADIO 1 1") == count(lines, "^SET_CHAN 1 ") == count(lines, r"^SET_BSS 1\.0") == 1,
      "the next start sets the radio up from the beginning", (rc, out, lines))

sh(STOP)
rc, took, lines = crash_during(START)
check(rc != 0 and took < 3 and not count(after_restart(lines), r"^(ADD_VAP|ENABLE_RADIO) 1"), "crash while the AP starts: the start fails at once", (rc, took, lines))
rc, out = sh(START)
check(rc == 0 and count(log(), r"^SET_BSS 1\.0$") == 1, "the next start works", (rc, out))

cmd("crash")
time.sleep(0.3)  # the firmware is starting
results = [sh(command) for command in (f"iw phy {phy5} set antenna all", STOP, START)]
time.sleep(1)
asked = after_restart(log())
check([rc for rc, _ in results] == [0, 0, 0], "commands sent during the restart wait for it", results)
check(count(asked, r"^SET_BSS 1\.0$") == 2 and count(asked, r"^REMOVE_VAP 1\.0$") == 1 and count(asked, "^SET_ANTENNAS 1 ") == 1,
      "the restarted firmware gets them in order, after the AP it had", "\n".join(asked))
check(sh(STOP)[0] == 0 and count(log(), "^ENABLE_RADIO 1 0$") == 1, "5 GHz stops")
check(open(DBG + "errors").read().strip() == "0", "no request reached a firmware that was not ready", "\n".join(re.findall("VIOLATION.*", sh("dmesg")[1])))
tune("boot_ms", 0)

log()
hostapd.terminate()
hostapd.wait(10)
time.sleep(1)
lines = log()
check(count(lines, "^REMOVE_VAP 0.[02]") == 2 and count(lines, "^ENABLE_RADIO 0 0$") == 1 and lines.index("ENABLE_RADIO 0 0") > max(
    i for i, line in enumerate(lines) if line.startswith("REMOVE_VAP")), "the radio goes off after the last SSID", "\n".join(lines))

print("=== order of the requests of a VAP")


def knob(name, value):
    with open(DBG + name, "w") as fh:
        fh.write(str(value))


def violations():
    return int(open(DBG + "errors").read())


def on_air(name):
    try:
        return open(f"/sys/class/net/{name}/carrier").read().strip() == "1"
    except OSError:  # not there, or not up
        return False


def start_hostapd(text, wait=30):
    """Start hostapd and wait until all its networks are on the air, or until it gives up."""
    with open("/tmp/order.conf", "w") as fh:
        fh.write(text)
    proc = subprocess.Popen(["hostapd", "-d", "-f", "/tmp/order.log", "/tmp/order.conf"])
    end = time.time() + wait
    while time.time() < end and proc.poll() is None and not all(map(on_air, re.findall(r"^(?:interface|bss)=(\S+)", text, re.M))):
        time.sleep(0.1)
    time.sleep(0.5)
    return proc


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
    proc.wait(60)
    time.sleep(1)


HEAD = f"interface=wlan0\ndriver=nl80211\nctrl_interface=/run/hostapd\ncountry_code=FR\nhw_mode=g\nchannel=6\nieee80211n=1\nssid=Home\nbssid={HOME}\n"
OTHERS = f"bss=wlan0-guest\nssid=Guest\nbssid={GUEST}\nbss=wlan0-iot\nssid=IoT\nbssid={IOT}\n"
log()
before = violations()
for _ in range(3):
    stop(start_hostapd(HEAD))
lines = log()
check(count(lines, r"^REMOVE_VAP 0\.0") == 3 and violations() == before, "a band goes down and up three times", "\n".join(lines))
if GEN6B == "1":
    check(count(lines, r"^ADD_VAP 0\.7 ") == count(lines, r"^REMOVE_VAP 0\.7") == 3 and not count(lines, r"^(STOP_VAP|SET_BSS|BEACON) 0\.7"),
          "the hidden VAP comes and goes with the band, never started", "\n".join(lines))

before = violations()
# Not "iw scan": it listens for the end of the scan after it has started it, and waits for ever if a busy computer makes it miss it
with open("/tmp/events", "w") as fh:
    events = subprocess.Popen(["iw", "event"], stdout=fh)
time.sleep(2)
rc, out = sh(f"iw phy {phy} interface add probe type __ap && ip link set probe up && iw dev probe scan trigger freq 2412")
deadline = time.time() + 30
while time.time() < deadline and "scan finished" not in open("/tmp/events").read():
    time.sleep(0.1)
events.terminate()
check(rc == 0 and "scan finished" in open("/tmp/events").read(), "a scan says when it ends", (rc, out, open("/tmp/events").read()))
sh("iw dev probe del")
lines = log()
check(count(lines, "^ADD_VAP 0.[1-6] ") == 1 and count(lines, "^REMOVE_VAP 0.[1-6]") == 1 and violations() == before,
      "an interface that only scanned is removed", (rc, out, lines))

before = violations()
knob("fail_wmm", 1)
proc = start_hostapd(HEAD)
stop(proc)
stop(start_hostapd(HEAD))
lines = log()
check(count(lines, r"^SET_BSS 0\.0$") == 2 and violations() == before, "an AP whose start failed starts again", "\n".join(lines))


def temp(n=1):
    """What a program that reads tempN_input gets: a number, or the name of the error."""
    try:
        return int(open(DBG + f"temp{n}").read())
    except OSError as err:
        return errno.errorcode[err.errno]


before = violations()
sensors = [n for n in range(1, 7) if os.path.exists(DBG + f"temp{n}")]
value = temp()
lines = log()
if GEN6B == "1":
    check(sensors == [1] and value == 77000 and count(lines, "^PVT 0 ") == 1, "temperature with every radio off: the sensor of the chip", (sensors, value, lines))
else:
    check(sensors == list(range(1, 7)) and value == "ENODATA" and not count(lines, "PVT|USER_DEMAND"), "AX50, temperature with every radio off: none, and no request", (sensors, value, lines))
proc = start_hostapd(HEAD + OTHERS)
log()
if GEN6B == "1":
    value = temp()
    lines = log()
    check(value == 77000 and count(lines, "^PVT 0 ") == 1 and not count(lines, "USER_DEMAND"), "temperature with a network on the air: one request", (value, lines))
    for given, wanted in ((120, 120000), (0, "ENODATA"), (200, "ERANGE"), (0xFFFFFFFB, -5000)):
        knob("pvt_temp", given)
        value = temp()
        check(value == wanted, f"the sensor says {given if given < 1000 else given - (1 << 32)}: {wanted}", value)
    knob("pvt_temp", 77)
    readers = [subprocess.Popen(["sh", "-c", f"n=0; while [ ! -e /tmp/stop ]; do cat {DBG}temp1 >/dev/null 2>&1 && n=$((n+1)); done; echo $n"],
                                stdout=subprocess.PIPE, text=True) for _ in range(8)]
    stop(proc)
    proc = start_hostapd(HEAD + OTHERS)
    lines = until(lambda seen: count(seen, "^SET_BSS 0") == 3)
    open("/tmp/stop", "w").close()
    counts = [int(r.communicate(timeout=60)[0]) for r in readers]
    lines += log()
    check(min(counts) > 0 and count(lines, "^SET_BSS 0") == 3, "eight programs read it while the network is set up again", (counts, lines[-20:]))
    if os.path.exists(DBG + "boot_ms"):  # with 0018
        knob("boot_ms", 1500)
        cmd("crash")
        begin, seen = time.time(), []
        while time.time() - begin < 6:
            seen.append(temp())
            time.sleep(0.1)
        slowest = time.time() - begin
        knob("boot_ms", 0)
        check(any(isinstance(v, str) for v in seen) and slowest < 12 and temp() == 77000,
              "an error while the firmware restarts, no reader that hangs, and the value afterwards", (seen, slowest))
else:
    check([temp(n) for n in range(1, 5)] == [50000, 51000, 52000, "ENODATA"], "AX50: three antennas, nothing for the radio that is off", [temp(n) for n in range(1, 5)])
stop(proc)
check(violations() == before, "no request for the temperature in the wrong form or at the wrong time", "\n".join(re.findall("VIOLATION.*", sh("dmesg")[1])))


def asking():
    """A program that waits for the statistics, once its request is with the firmware."""
    knob("stats_ms", 2000)  # longer than hostapd needs to stop the network
    reader = subprocess.Popen(["cat", DBG + "fw_stats"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    end = time.time() + 10
    while time.time() < end and open(DBG + "waiting").read().strip() == "0":
        time.sleep(0.01)
    return reader


def stats_back(seconds=20):
    end = time.time() + seconds
    while time.time() < end and not isinstance(fw_stats(), dict):
        time.sleep(0.2)
    return fw_stats()


if GEN6B == "1":
    print("=== statistics: when the firmware may be asked")
    before = violations()
    log()
    set_param("stats_period", 1)
    sh(f"iw phy {phy} interface add probe type __ap && ip link set probe up && iw dev probe scan trigger freq 2412 2437 2462")
    got = [fw_stats() for _ in range(5)]
    time.sleep(2)
    sh("iw dev probe del")
    lines = log()
    check(got == ["ENODATA"] * 5 and count(lines, "^SET_CHAN") and not count(lines, "^STATS"), "no network on the air, only a scan: no request", (got, lines))
    proc = start_hostapd(HEAD + OTHERS)
    log()
    got = fw_stats()
    check(isinstance(got, dict) and set(got) == {"ms", "radio0", "radio1"}, "a network on the air without a client is enough", got)

    with open("/tmp/events", "w") as fh:
        events = subprocess.Popen(["iw", "event"], stdout=fh)
    time.sleep(2)
    sh(f"iw phy {phy5} interface add probe type __ap && ip link set probe up")
    trigger = subprocess.Popen("iw dev probe scan trigger freq 5180 5200 5220 5240".split())
    seen, end = [], time.time() + 30
    while time.time() < end and "scan finished" not in open("/tmp/events").read():
        seen.append(fw_stats())
    events.terminate()
    trigger.wait(30)
    sh("iw dev probe del")
    # The last channel is left out: the scan may be over while it is read
    seen = [(got["radio1"][1], got["radio1"][5]) for got in seen if isinstance(got, dict) and got["radio1"][1] in ("36", "40", "44")]
    # A busy computer may miss one of the three
    check(len({chan for chan, _ in seen}) >= 2 and len(seen) > 5 and len({n for _, n in seen}) == len(seen),
          f"during a scan every reading is a new one ({len(seen)})", seen)

    if os.path.exists("/tmp/stop"):
        os.remove("/tmp/stop")
    readers = [subprocess.Popen(["sh", "-c", f"n=0; while [ ! -e /tmp/stop ]; do cat {DBG}fw_stats >/dev/null 2>&1 && n=$((n+1)); done; echo $n"],
                                stdout=subprocess.PIPE, text=True) for _ in range(8)]
    knob("answer_ms", 20)
    stop(proc)
    proc = start_hostapd(HEAD + OTHERS)
    knob("answer_ms", 0)
    time.sleep(1)
    open("/tmp/stop", "w").close()
    counts = [int(r.communicate(timeout=60)[0]) for r in readers]
    check(min(counts) > 0 and violations() == before, "eight programs read them while the band goes down and up", (counts, sh("dmesg | grep VIOLATION | tail")[1]))

    reader = asking()
    stop(proc)
    knob("stats_ms", 0)
    err = reader.communicate(timeout=60)[1]
    check(reader.returncode == 0 and violations() == before, "the band goes down with a request on its way: it waits for the answer", (err, log()))

    proc = start_hostapd(HEAD + OTHERS)
    log()
    reader = asking()
    cmd("crash")
    knob("stats_ms", 0)
    begin = time.time()
    err = reader.communicate(timeout=60)[1]
    took = time.time() - begin
    got = stats_back()
    check(reader.returncode and took < 2 and isinstance(got, dict), "a crash with a request on its way: an error at once, and the statistics are back afterwards", (took, err, got))

    set_param("stats_period", 0)
    time.sleep(1.5)  # nobody else asks, and the last answer is too old to be used again
    log()
    knob("lose_stats", 1)
    got = [fw_stats() for _ in range(4)]
    time.sleep(1.5)
    lines = log()
    check(got == ["ETIMEDOUT"] + ["ENODATA"] * 3 and count(lines, "^STATS") == 1 and temp() == 77000,
          "a request without an answer: none follows, and the rest goes on", (got, lines))
    cmd("crash")
    got = stats_back()
    check(isinstance(got, dict), "they are back after a restart of the firmware", got)
    stop(proc)
    check(violations() == before, "no request for the statistics in the wrong form or at the wrong time", "\n".join(re.findall("VIOLATION.*", sh("dmesg")[1])))

before = violations()
proc = start_hostapd(HEAD + OTHERS)
log()
knob("answer_ms", 400)
cmd("crash")
deadline = time.time() + 60
# not from log(): it waits for the end of the recovery
while time.time() < deadline and "AP wlan0 restored" not in sh("dmesg | sed -n '/RECOVERY STARTING/h;//!H;${x;p}'")[1]:
    time.sleep(0.05)
sh("iw dev wlan0-iot del")
after = "RECOVERY COMPLETED" in sh("dmesg | sed -n '/RECOVERY STARTING/h;//!H;${x;p}'")[1]
knob("answer_ms", 0)
time.sleep(2)
seen = log()
check(after, "an SSID removed during the recovery waits for its end")
check(count(seen, r"^SET_BSS 0\.0$") == 1 and count(seen, r"^SET_BSS 0\.1$") == 1 and violations() == before,
      "an SSID leaves while the others come back after a crash", "\n".join(seen))
stop(proc)
check(violations() == before, "and the band stops cleanly", "\n".join(log()))

print("=== counter of the group frames")


def group_keys(lines):
    """Key and first frame counter of every group key given to VAP 0.0."""
    return [(key, int(pn, 16)) for key, pn in re.findall(r"^SET_KEY 0\.0 sid=\w+ idx=\d key=(\w+) pn=(\w+)$", "\n".join(lines), re.M)]


before = violations()
log()
proc = start_hostapd(HEAD + "wpa=2\nwpa_key_mgmt=WPA-PSK\nrsn_pairwise=CCMP\nwpa_passphrase=home-password\nwpa_group_rekey=4\n")
given = group_keys(until(lambda lines: len(group_keys(lines)) >= 3))
check(len({key for key, _ in given}) >= 3 and [pn for _, pn in given] == sorted({pn for _, pn in given}),
      "a new group key: the counter goes on, the old key is still in use for a moment", given)
cmd("crash")
back = group_keys(after_restart(until(lambda lines: group_keys(after_restart(lines)))))
check(back and back[0][0] in {key for key, _ in given[-2:]} and back[0][1] > given[-1][1],
      "the same group key after a crash: its counter does not start again", (given, back))
given += back + group_keys(log())
sh("ip link set wlan0 down; sleep 1; ip link set wlan0 up")
back = group_keys(until(group_keys))
check(back and back[0][1] > given[-1][1], "nor when the interface goes down and up", (given, back, open("/tmp/order.log").read()[-1500:]))
stop(proc)
check(violations() == before, "no counter value is used twice with a key", "\n".join(re.findall("VIOLATION.*", sh("dmesg")[1])))

print("=== a recovery that fails")
NAMES = "wlan0", "wlan0-guest", "wlan0-iot"


def said():
    """What the driver said since the last crash."""
    text = sh("dmesg")[1]
    begin = text.rindex("\n", 0, text.rindex("triggering hardware fault recovery"))
    return "\n".join(re.findall(r"wave600_mock: (.*(?:recover|RECOVER).*)", text[begin:]))


def wait_said(what, seconds):
    begin = time.time()
    while time.time() - begin < seconds:
        if what in said():
            return time.time() - begin
        time.sleep(0.2)
    return None


def carriers():
    return [str(int(on_air(name))) for name in NAMES]


def set_again(lines):
    """The 2.4 GHz networks that the restarted firmware was asked for."""
    return sorted(re.findall(r"^SET_BSS 0\.(\d)$", "\n".join(after_restart(lines)), re.M))


before = violations()
proc = start_hostapd(HEAD + OTHERS)
log()
knob("fail_boot", 1)
cmd("crash")
took = wait_said("RECOVERY COMPLETED", 40)
asked = log()
check(took and took > 4 and carriers() == ["1"] * 3 and set_again(asked) == ["0", "1", "2"],
      f"the firmware does not start: a second try, by itself, brings the three networks back ({took or 0:.1f} s)", (carriers(), said(), asked[-20:]))

knob("fail_wmm", 3)
cmd("crash")
took = wait_said("RECOVERY COMPLETED", 60)
time.sleep(1)
check(took and carriers() == ["0", "1", "1"] and "1 NETWORK(S) LOST" in said() and said().count("next try") == 2,
      f"a network that the firmware refuses three times: the two others are back, and this one is off ({took or 0:.1f} s)", (carriers(), said()))
check("wlan0 is unavailable" in open("/tmp/order.log").read(), "hostapd knows it", open("/tmp/order.log").read())
stop(proc)
log()
proc = start_hostapd(HEAD + OTHERS)
check(carriers() == ["1"] * 3 and count(log(), r"^SET_BSS 0\.0$") == 1, "it comes back when hostapd starts again", carriers())

cmd("hang")
rc, out = sh(f"iw phy {phy} set antenna all; iw phy {phy} set antenna all")
took = wait_said("RECOVERY COMPLETED", 40)
check(rc != 0 and took is not None and carriers() == ["1"] * 3, "a firmware that says nothing any more is started again after two requests", (rc, out, carriers(), said()))
stop(proc)
check(violations() == before, "and no request came out of order", "\n".join(re.findall("VIOLATION.*", sh("dmesg")[1])))

print("=== module removal with interfaces left")
ears = None
sh(f"iw phy {phy} interface add left type __ap && ip link set left up")
errors = open(DBG + "errors").read().strip()
rc, out = sh("rmmod wave600_mock")
check(rc == 0 and "wlan" not in sh("ip link show")[1] and "left" not in sh("ip link show")[1], "module removed", out)

print("=== module removal at bad moments")
sh(f"insmod /wave600_mock.ko gen6b={GEN6B} dc={DC}")
knob("fail_boot", 9)
cmd("crash")
waits = wait_said("next try in 5 s", 40)
begin = time.time()
rc, out = sh("timeout -s KILL 40 rmmod wave600_mock")
check(waits is not None and rc == 0 and time.time() - begin < 5, f"while a recovery waits for its next try ({time.time() - begin:.1f} s)", (waits, rc, out))
sh(f"insmod /wave600_mock.ko gen6b={GEN6B} dc={DC}")
started = sh("ip link set wlan1 up && " + START)
cmd("hang")
rc, out = sh("timeout -s KILL 60 rmmod wave600_mock")
time.sleep(6)  # the next try of before would have come, and the recovery that the time-outs ask for
check(started[0] == 0 and rc == 0 and said() == "triggering hardware fault recovery (reason: 2 consecutive IPC timeouts)",
      "with a network on the air and a silent firmware: no recovery starts any more", (started, rc, out, said()))
for how, what in ((1, "just after a crash"), (2, "while a recovery waits for its next try")):
    rc, out = sh(f"timeout -s KILL 40 insmod /wave600_mock.ko gen6b={GEN6B} dc={DC} fail_probe={how}")
    time.sleep(7)  # the next try would have come, on memory that is no longer the driver's
    left = [line for line in sh("dmesg")[1].splitlines() if re.search(r"BUG:|WARNING:|KASAN:|Oops|ODEBUG", line)]
    check(rc not in (0, 137) and not left and "wlan" not in sh("ip link show")[1], f"a load that fails {what}: nothing of the driver runs afterwards", (rc, out, left[:3]))
dmesg = sh("dmesg")[1]
check(errors == "0" and "VIOLATION" not in dmesg, f"the fake firmware saw no rule violation ({errors})", "\n".join(re.findall("VIOLATION.*", dmesg)))
bugs = [line for line in dmesg.splitlines() if re.search(r"BUG:|WARNING:|KASAN:|INFO: |Call Trace|Oops|ODEBUG", line)]
check(not bugs, "no kernel complaint (KASAN, lockdep, sleeping in atomic)", dmesg[max(0, dmesg.find(bugs[0]) - 300):][:800] if bugs else "")
for _ in range(2):
    sh("echo scan > /sys/kernel/debug/kmemleak")
    time.sleep(5)
leaks = open("/sys/kernel/debug/kmemleak").read() if os.path.exists("/sys/kernel/debug/kmemleak") else ""
check("wave600" not in leaks, "no memory leak", leaks)
print("SCENARIO " + ("FAILED: " + " | ".join(failures) if failures else "PASSED") + f" (gen6b={GEN6B} dc={DC})")
