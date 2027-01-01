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


TRIGGERED = "triggering hardware fault recovery"
crashes = 0  # those that the driver had noticed when the last one was asked for


def cmd(text):
    global crashes
    if text in ("crash", "hang"):
        before = sh("dmesg")[1]
        # One more to wait for, unless the last recovery is still under way: the driver then says nothing new
        crashes = before.count(TRIGGERED) - (TRIGGERED in before and "RECOVERY COMPLETED" not in before[before.rindex(TRIGGERED):])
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


def associate(vap, bssid, sta, ssid, rsn, radio=0, extra=b""):
    cmd(f"rxm {radio} {vap} " + mgmt(0xB0, bssid, sta, struct.pack("<HHH", 0, 1, 0)).hex())
    lines = until(lambda seen: count(seen, rf"^MTX {radio}\.{vap} \S+ len=\d+ b000\w{{4}}{mac(sta).hex()}"))
    rates = ie(1, bytes([0x8C, 0x12, 0x98, 0x24, 0xB0, 0x48, 0x60, 0x6C]))
    body = struct.pack("<HH", 0x0431 if rsn else 0x0421, 10) + ie(0, ssid.encode()) + rates + (RSN if rsn else b"") + extra
    cmd(f"rxm {radio} {vap} " + mgmt(0x00, bssid, sta, body).hex())
    answer = rf"^MTX {radio}\.{vap} \S+ len=\d+ 1000\w{{4}}{mac(sta).hex()}"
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
        # On gen6b DB_2x2 (D16), RadioID 0 (2.4 GHz) sets ep_bit=1 (0x0800) in pmac[4..5]
        default_subif = ((1 << 11) if (GEN6B == "1" and radio == 0) else 0) | (vap << 8) | sid
        cmd(f"dc 9 {default_subif if subif is None else subif} {frame.hex()}")
    else:
        cmd(f"rx {radio} {vap} {sid} {frame.hex()}")
    return ears.heard()


def d16_probe_ep_bit(src, sid=128, vap=0, ep_bit=1):
    """Opt-in D16 probe: emulate RadioID 0 sending subif with ep_bit (0x0800) set.
    Used once datapath/0028 captures the real live pmac[4..5] bytes on the i29."""
    subif = ((ep_bit & 1) << 11) | ((vap & 0x7) << 8) | (sid & 0xff)
    return receive(vap, sid, src, subif=subif, radio=0)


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


def sid_of(lines, sta, radio=0):
    found = re.search(rf"STA_ADD {radio}\.(\d+) sid=(\d+) " + sta, "\n".join(lines))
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
# The i29's firmware keeps the last of its 8 networks for itself (0020)
MOST = 7 if GEN6B == "1" else 8
said_most = re.findall(r"#\{[^}]*\bAP\b[^}]*\} <= (\d+)", sh(f"iw phy {phy} info")[1])
rcs = [sh(f"iw phy {phy} interface add extra{i} type __ap")[0] for i in range(1, MOST + 1)]
check(rcs == [0] * (MOST - 1) + [rcs[-1]] and rcs[-1] != 0 and said_most == [str(MOST)], f"{MOST} networks for each radio, as announced, and not one more (0066)", (rcs, said_most))
macs = re.findall(r"link/ether (\S+)", sh("ip link show")[1])
check(len(set(macs)) == len(macs) == MOST + 1, "every interface has its own address", macs)
check(sh("iw dev wlan0 del")[0] != 0, "the first interface cannot be deleted")
rcs = [sh(f"iw dev extra{i} del")[0] for i in range(1, MOST)]
check(rcs == [0] * (MOST - 1) and "extra" not in sh("iw dev")[1], "interfaces deleted", rcs)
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


def counted(name):
    return int(open(f"/sys/class/net/{name}/statistics/rx_packets").read())


before = counted("wlan0")
for size in (1, 6, 13):
    cmd("rxe 0 0 " + "02" * size)
time.sleep(0.5)
short = counted("wlan0") - before
cmd("rxe 0 0 " + (mac(HOME) + mac(LAPTOP) + b"\x88\x8e" + bytes(4)).hex())
time.sleep(0.5)
check((short, counted("wlan0") - before) == (0, 1), "the interface gets the EAPOL frames that hold an Ethernet header, and only them (0064)", (short, counted("wlan0") - before))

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
    if GEN6B == "1":
        check(receive(0, where[LAPTOP][1], LAPTOP, subif=where[LAPTOP][1], radio=0) == [], "gen6b radio0 rejects subif missing ep_bit (0x0800)")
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


def fw_stats(name="fw_stats"):
    """What a program that reads fw_stats gets: {first word of the line: the others}, or the name of the error."""
    try:
        text = open(DBG + name).read()
    except OSError as err:
        return errno.errorcode[err.errno]
    return {line.split()[0]: line.split()[1:] for line in text.splitlines() if line[0] != "#"}


def retries(sta):
    out = sh(f"iw dev wlan0 station get {sta}")[1]
    found = [re.search(rf"tx {what}:\s*(\d+)", out) for what in ("retries", "failed")]
    return tuple(int(m[1]) if m else None for m in found), out


def at(sta, *antennas):
    """The client moves: what the four antennas measure from now on in each of its frames."""
    cmd(f"level {where[sta][1]} " + " ".join(map(str, antennas)))


def signals(sta, name="wlan0"):
    """(signal, its average) as iw, usteer and /pro/ read them."""
    out = sh(f"iw dev {name} station get {sta}")[1]
    found = [re.search(rf"{what}:\s*(-?\d+)", out) for what in ("signal", "signal avg")]
    return tuple(int(m[1]) if m else None for m in found)


def heard_at(sta, dbm, times, vap=0, bssid=HOME):
    """So many management frames of the client, measured at so many dBm."""
    cmd(f"signal {dbm}")
    for _ in range(times):
        cmd(f"rxm 0 {vap} " + mgmt(0x40, bssid, sta, ie(0, b"") + ie(1, bytes([0x8C, 0x12]))).hex())
    cmd("signal -55")


def new_reading():
    time.sleep(0.25)  # an answer serves for 0.2 s
    return fw_stats()


heard_at(LAPTOP, -60, 40)
near = signals(LAPTOP)
heard_at(LAPTOP, -65, 40)
far = signals(LAPTOP)
check((near, far) == ((-60, -60), (-65, -65)), "a client that moves away by 5 dB: the average follows (0054)", (near, far))
at(LAPTOP, -50, -52, 0, -128)
receive(*where[LAPTOP], LAPTOP)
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
    check(got[LAPTOP] == ["0.0", sid, "he", "40", "2", "9", "2", "38", "7", "-50", "-52", "100", "1500", "2", "3", "13", "11", "17", "19", "28"]
          and {VISITOR, LAMP} < set(got), "one line for each client: rate, signal, retries", got)
    got, text = fw_stats("fw_drops"), open(DBG + "fw_drops").read()
    n = int(got["radio0"][1]) // 1000 if isinstance(got, dict) else 0
    mine = [line.split() for line in text.splitlines() if line.split()[:2] == ["0.0", sid]]
    check(n and [got["radio0"], got["radio1"]] == [["from_host", str(n * 1000)], ["from_host", str(n * 1000 + 1)]]
          and mine == [["0.0", sid, *(str(n * k) for k in (23, *range(29, 38)))]],
          "fw_drops: the frames that the firmware did not send, by reason", text)
    check(len(re.findall(r"^\d\.\d ", text, re.M)) == sum(":" in name for name in fw_stats()) > 2 and ":" not in text, "one line for each client, without its address", text)
    log()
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

    # The noise is that of the last statistics. Without it when they are just being read, once a second here: the driver does not wait
    for _ in range(3):
        srv_rc, srv_out = sh("iw dev wlan0 survey dump")
        if "noise:" in srv_out:
            break
        time.sleep(1.3)  # it keeps its answer for a second
    check(srv_rc == 0 and "[in use]" in srv_out
          and re.search(r"noise:\s*-93 dBm", srv_out)
          and re.search(r"channel active time:\s*100 ms", srv_out)
          and re.search(r"channel busy time:\s*12 ms", srv_out),
          "dump_survey (0059 / F11): 0x040C load + cached 0x041B noise", (srv_rc, srv_out))

    print("=== the signal of a client that sends data only (0053)")
    set_param("stats_period", 0)
    time.sleep(1.2)
    new_reading()
    heard_at(LAPTOP, -60, 1)
    log()
    at(LAPTOP, -83, -70, 0, -128)
    receive(*where[LAPTOP], LAPTOP)
    time.sleep(2.5)
    check(signals(LAPTOP)[0] == -60 and not count(log(), "^STATS"), "nobody reads the statistics: it stays that of its last management frame", signals(LAPTOP))
    silent = signals(LAMP, "wlan0-iot")
    at(LAMP, -20, -20, -20, -20)
    new_reading()
    check(signals(LAPTOP)[0] == -70, "after a reading: that of its data, on the antenna that hears it best", signals(LAPTOP))
    check(None not in silent and signals(LAMP, "wlan0-iot") == silent, "a client that has sent nothing keeps its own", (silent, signals(LAMP, "wlan0-iot")))
    heard_at(LAPTOP, -40, 1)
    new_reading()
    check(signals(LAPTOP)[0] == -40, "a management frame came after its last data: the older measure does not come back", signals(LAPTOP))
    at(LAPTOP, 0, -128, 0, -128)
    receive(*where[LAPTOP], LAPTOP)
    new_reading()
    check(signals(LAPTOP)[0] == -40, "a frame that no antenna has measured changes nothing", signals(LAPTOP))
    for sta, dbm in ((PHONE, -30), ("02:cc:00:00:00:06", -74)):
        cmd(f"signal {dbm}")
        where[sta] = sid_of(associate(2, IOT, sta, "IoT", False), sta)
        cmd("signal -55")
        given = where[sta][1], new_reading() and signals(sta, "wlan0-iot")[0]
        at(sta, dbm + 8, dbm, 0, 0)
        receive(*where[sta], sta)
        new_reading()
        own = signals(sta, "wlan0-iot")[0]
        cmd("rxm 0 2 " + mgmt(0xC0, IOT, sta, struct.pack("<H", 3)).hex())
        until(lambda seen: count(seen, r"^STA_REMOVE 0\.2 "))
        if sta == PHONE:
            first = where.pop(sta), given, own
        else:
            check(first[1] == (first[0][1], -30) and first[2] == -22 and given == (first[0][1], -74) and own == -66,
                  "a client that gets the number of another one does not get its signal", (first, given, own))
            del where[sta]
    set_param("stats_period", 1)
    at(LAPTOP, -64, -61, 0, 0)
    for _ in range(8):
        receive(*where[LAPTOP], LAPTOP)
        time.sleep(0.5)
    check(signals(LAPTOP)[0] == -61, "stats_period=1: the signal follows by itself", signals(LAPTOP))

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


rc, out = sh(START + " tail 3003")  # an element of three bytes, and none of them there
check(rc != 0 and "-22" in out and not count(log(), "^(BEACON|ADD_VAP) 1"), "cfg80211 refuses a beacon whose last element is cut, before the driver sees it", (rc, out))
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
asked = after_restart(lines)
check(rc == 0 and took < 3 and [count(asked, rf"^{what}") for what in (r"ADD_VAP 1\.0", "ENABLE_RADIO 1", "BEACON 1", "SET_BSS 1")] == [1] * 4,
      "crash while the AP starts: it says so at once, and the restarted firmware brings it up (0050)", (rc, took, lines))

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


def start_hostapd(*texts, wait=30):
    """Start hostapd, with one file for each radio, and wait until all its networks are on the air, or until it gives up."""
    files = [f"/tmp/order{n}.conf" for n in range(len(texts))]
    for name, text in zip(files, texts):
        with open(name, "w") as fh:
            fh.write(text)
    proc = subprocess.Popen(["hostapd", "-d", "-f", "/tmp/order.log", *files])
    end = time.time() + wait
    while time.time() < end and proc.poll() is None and not all(map(on_air, re.findall(r"^(?:interface|bss)=(\S+)", "\n".join(texts), re.M))):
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
    """What the driver said since the last crash, once it has noticed it: on a busy computer the end of the recovery before was
    taken for the end of this one, and the clients came back too early."""
    text = sh("dmesg")[1]
    if text.count(TRIGGERED) <= crashes:
        return ""
    begin = text.rindex("\n", 0, text.rindex(TRIGGERED))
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

print("=== channel messages, one at a time and none left open (0032)")
FIVE2 = "02:50:43:00:00:20"
FR_DBM = ((14, 20), (48, 23), (64, 20), (144, 23), (165, 14))  # highest channel, dBm
WIDE = "5180 5200 5220 5240 5260 5280 5300 5320 5500 5520 5540"  # a scan of two seconds, for what comes meanwhile
history = []


def regdb():
    """A regulatory database (layout: net/wireless/reg.c): a radar wait of 3 s, in Europe 9 on channels 136 to 144, and in the US 4 dBm on 2.4 GHz."""
    common = [(5170, 5250, 80, 23, 0), (5250, 5330, 80, 20, 3), (5490, 5670, 160, 23, 3), (5730, 5875, 80, 14, 0)]
    europe, usa = [(2400, 2484, 40, 20, 0), *common, (5670, 5730, 40, 23, 9)], [(2400, 2472, 40, 4, 0), *common, (5670, 5730, 40, 23, 3)]
    places = {b"00": (0, europe), b"BE": (2, europe), b"DE": (2, europe), b"FR": (2, europe), b"US": (1, usa)}
    start, index, body = 8 + 4 * (len(places) + 1), b"", b""
    for name, (region, rules) in places.items():
        where = []
        for low, high, width, dbm, wait in rules:
            where.append((start + len(body)) // 4)
            body += struct.pack(">BBHIIIHxx", 18, 4 if wait else 0, dbm * 100, low * 1000, high * 1000, width * 1000, wait)
        index += name + struct.pack(">H", (start + len(body)) // 4)
        body += struct.pack(f">BBBx{len(where)}H", 3, len(where), region, *where) + bytes(len(where) % 2 * 2)
    return struct.pack(">II", 0x52474442, 20) + index + bytes(4) + body


def country(name):
    rc, out = sh(f"iw reg set {name}")
    end = time.time() + 20
    while time.time() < end and f"country {name}:" not in sh("iw reg get")[1]:
        time.sleep(0.05)
    return rc, out


def heard(pattern, seconds=20):
    """What cfg80211 announced since the last call, up to the first line with this pattern."""
    text, end = "", time.time() + seconds
    while time.time() < end and not re.search(pattern, text):
        time.sleep(0.05)
        text += announced.read()
    return text


def asked(done=None, place="FR", **wait):
    """The firmware log, kept to check the power of every channel message at the end."""
    lines = until(done, **wait) if done else log()
    history.append((place, lines))
    return lines


def channels(lines, radio=1):
    """(type, primary channel) of every channel message."""
    return [(int(kind), int(chan)) for kind, chan in re.findall(rf"^SET_CHAN {radio} \S+ \S+ type=(\d) ch=(\d+)", "\n".join(lines), re.M)]


def ap(name, bssid, where="5180"):
    return f"iw dev {name} ap start Five {where} 100 2 head {BEACON.replace(mac(FIVE), mac(bssid)).hex()}"


with open("/lib/firmware/regulatory.db", "wb") as fh:
    fh.write(regdb())
begun, loaded = violations(), sh("iw reg reload")
country("FR")
listener = subprocess.Popen(["iw", "event"], stdout=open("/tmp/announced", "w"))
announced = open("/tmp/announced")
time.sleep(2)
sh(f"iw phy {phy5} interface add five2 type __ap && ip link set five2 address {FIVE2} && ip link set five2 up && ip link set wlan1 up")
check("(5730 - 5875 @ 80), (N/A, 14), (N/A)" in sh("iw reg get")[1], "the test database is in use", (loaded, sh("iw reg get")[1]))
log()

rc, out = sh(f"iw dev five2 scan trigger freq {WIDE} && ip link set five2 down")
text = heard("scan (aborted|finished)")
lines = asked(lambda seen: count(seen, "^ENABLE_RADIO 1 0"))
check(rc == 0 and "scan aborted" in text and count(lines, r"^REMOVE_VAP 1\.1$") == 1 and count(lines, "^ENABLE_RADIO 1 0$") == 1 and violations() == begun,
      "an interface switched off during its scan: the scan ends first, then its VAP and the radio", (rc, out, text, lines))
sh("ip link set five2 up")

for name, whose in (("wlan1", "its own interface"), ("five2", "another one, whose VAP is the first of the radio")):
    rc, out = sh(f"iw dev {name} scan trigger freq {WIDE} && {START}")
    text = heard("scan (aborted|finished)")
    lines = asked()
    check(rc == 0 and "scan aborted" in text and channels(lines)[-1:] == [(0, 36)] and violations() == begun,
          f"an AP that starts during a scan of {whose}: the scan ends first", (rc, out, text, lines))
    sh(f"{STOP}; ip link set five2 down; ip link set five2 up")
knob("refuse_chan", 1)
refused, out = sh(START)
rc, again = sh(START)
lines = asked()
check(refused != 0 and rc == 0 and count(lines, r"^REMOVE_VAP 1\.0$") == 2 and count(lines, r"^SET_BSS 1\.0$") == 1 and violations() == begun,
      "a channel that the firmware refuses: the start fails, and the next one works", (refused, out, rc, again, lines))
sh(STOP)
knob("lose_chan", 1)
rc, out = sh(START)
took = wait_said("RECOVERY COMPLETED", 40)
lines = asked()
again = after_restart(lines)
check(rc == 0 and took is not None and channels(again) == [(0, 36)] and count(again, r"^SET_BSS 1\.0$") == 1 and violations() == begun,
      "a channel message without an answer: the firmware is started again, no second message before, and the network with it (0050)", (rc, out, took, lines))

if GEN6B == "1":
    AWAY = f"iw dev wlan1 scan trigger freq {WIDE}"
    for what, command, sign in (("a network comes", ap("five2", FIVE2), r"^ADD_VAP 1\.1 "), ("a network goes", "iw dev five2 ap stop", r"^REMOVE_VAP 1\.1$")):
        asked()
        rc, out = sh(f"{AWAY} && {command}")
        text = heard("scan (aborted|finished)")
        lines = asked()
        moved = [i for i, line in enumerate(lines) if re.search(sign, line)]
        check(rc == 0 and "scan aborted" in text and len(moved) == 1 and channels(lines[:moved[0]])[-1:] == [(0, 36)] and violations() == begun,
              f"{what} during a scan of the others: the radio is back on its channel before", (rc, out, text, lines))
    asked()
    rc, out = sh("iw dev five2 scan trigger freq 5200 ssid Five")
    text = heard("scan (aborted|finished)")
    lines = asked()
    check(rc == 0 and "scan finished" in text and count(lines, r"^MTX 1\.1 mc") == 1 and channels(lines) == [(1, 40), (0, 36)] and violations() == begun,
          "an interface without a network scans: it asks through its own VAP, and the radio comes back", (rc, out, text, lines))
    sh("ip link set five2 down && ip link set five2 up")
    lines = asked()
    check(count(lines, r"^REMOVE_VAP 1\.1$") == 1 and not count(lines, "^ENABLE_RADIO") and violations() == begun, "its VAP goes with it, the radio stays on", lines)

    # One channel at a time (0039). A neighbour is heard each time the radio is back: its beacon does not say on which channel it is
    NEAR, GUESTS_OF = "02:50:43:00:00:30", [40, 44, 48, 149, 153]
    near = (struct.pack("<HH", 0x80, 0) + b"\xff" * 6 + mac(NEAR) * 2 + bytes(10) + struct.pack("<HH", 100, 0x0421) + ie(0, b"Next door")).hex()
    turns = [turn for chan in GUESTS_OF for turn in ((1, chan), (0, 36))]
    told = sh("dmesg | grep -c 'TPC configured'")
    rc, out = sh("iw dev wlan1 scan trigger freq " + " ".join(str(5000 + 5 * chan) for chan in GUESTS_OF))
    lines, end = [], time.time() + 40
    while time.time() < end and len(channels(lines)) < len(turns):
        new = log()
        lines += new
        if channels(new)[-1:] == [(0, 36)]:
            cmd(f"rxm 1 0 {near}")
        time.sleep(0.01)
    text = heard("scan (aborted|finished)")
    history.append(("FR", lines))
    stays = [int(ms) for ms in re.findall(r"^AWAY 1 after (\d+) ms", "\n".join(lines), re.M)]
    check(rc == 0 and "scan finished" in text and channels(lines) == turns and violations() == begun, "a scan comes back to the networks after each channel", (rc, out, text, lines))
    check(len(stays) == 5 and min(stays[1:]) >= 195, f"and stays 200 ms before the next one {stays[1:]}", stays)
    check(sh("dmesg | grep -c 'TPC configured'") == told, "its ten channel messages leave the log as it was", (told, sh("dmesg | grep 'TPC configured' | tail -n 4")))
    found = re.findall(rf"^BSS {NEAR}.*?freq: (\d+)", sh("iw dev wlan1 scan dump")[1], re.M | re.S)
    # never on the first channel: the beacons come after the way back from there, at worst too late, on the next one
    check("5180" in found and "5200" not in found, f"who is heard meanwhile is on the channel of the networks {found}", found)
    knob("refuse_chan", 2)
    rc, out = sh("iw dev wlan1 scan trigger freq 5200 5220 5240")
    text = heard("scan (aborted|finished)")
    took = wait_said("RECOVERY COMPLETED", 40)
    lines = asked()
    check(rc == 0 and "scan aborted" in text and took is not None and channels(after_restart(lines)) == [(0, 36)] and on_air("wlan1") and violations() == begun,
          "a way back between two channels that is refused: the scan ends, and the firmware is started again", (rc, out, text, took, lines))
    rc, out = sh(f"{AWAY} && iw dev wlan1 scan abort")
    text = heard("scan (aborted|finished)")
    lines = asked()
    check(rc == 0 and "scan aborted" in text and channels(lines)[-1:] == [(0, 36)], "a scan that is given up: the radio goes back to its networks", (rc, out, text, lines))
    for setting, what in (("refuse_chan", "is refused"), ("lose_power", "gets no answer to its power limits")):
        knob(setting, 2)
        rc, out = sh("iw dev wlan1 scan trigger freq 5200")
        heard("scan (aborted|finished)")
        took = wait_said("RECOVERY COMPLETED", 40)
        lines = asked()
        check(rc == 0 and took is not None and channels(after_restart(lines)) == [(0, 36)] and on_air("wlan1") and violations() == begun,
              f"the way back {what}: the firmware is started again rather than leaving the networks on another channel", (rc, out, took, lines))
    sh(STOP)
    rc, out = sh(ap("wlan1", FIVE, "5745"))
    check(rc == 0, "a network on channel 149", (rc, out))
sh(STOP)
asked()

if GEN6B == "1":
    print("=== country (0033)")
    proc = start_hostapd(HEAD + OTHERS)
    rc, out = sh(START)
    check(rc == 0 and all(map(on_air, ("wlan0", "wlan1"))), "both bands on the air", (rc, out, asked()))

    def new_rules(place, regions, code, power):
        country(place)
        lines = asked(lambda seen: channels(seen, 0) and channels(seen, 1), place)
        check(channels(lines, 0) == [(0, 6)] and channels(lines, 1) == [(0, 36)] and sorted(line for line in lines if line[:6] == "REGION") == regions
              and count(lines, rf"^SET_CHAN .*code={code}$") == 2 and f"POWER 0 {power[0]} " in "\n".join(lines) and f"POWER 1 0 {power[1]} " in "\n".join(lines)
              and all(map(on_air, ("wlan0", "wlan0-guest", "wlan0-iot", "wlan1"))) and violations() == begun,
              f"{place}: both bands keep their channel, with the limits of the country", lines)

    asked()
    new_rules("DE", [], 30, (36, 42))
    country("BE")
    time.sleep(2)
    lines = asked()
    check(not count(lines, "^(REGION|POWER|SET_CHAN)"), "a country with the same rules: nothing for the firmware", lines)
    new_rules("US", ["REGION 0 0", "REGION 1 0"], 10, (32, 43))
    new_rules("FR", ["REGION 0 1", "REGION 1 1"], 32, (36, 42))
    rc, out = sh(f"{AWAY} && iw reg set US")
    text = heard("scan (aborted|finished)")
    time.sleep(0.5)
    lines = log()
    last = re.findall(r"^SET_CHAN 1 .*type=(\d) ch=(\d+) .*code=(\w+)$", "\n".join(lines), re.M)[-1:]
    check(rc == 0 and "scan finished" in text and last == [("0", "36", "10")] and violations() == begun,
          "a new country during a scan: the scan goes on, and the networks come back with the new limits", (rc, out, text, lines))
    asked()
    cmd("crash")
    wait_said("RECOVERY COMPLETED", 40)
    lines = after_restart(asked(place="US"))
    check(count(lines, "^REGION [01] 0$") == 2 and len(channels(lines, 0) + channels(lines)) == 2 and violations() == begun, "after a crash the firmware is told again", lines)
    country("FR")
    asked(lambda seen: channels(seen, 0) and channels(seen, 1), "?")

    print("=== transmit power (0040)")
    associate(0, HOME, PHONE, "Home", False)
    asked(place="?")

    def power(radio, setting):
        """The channel messages and the last limits of the radio, after this setting."""
        rc, out = sh(f"iw phy {(phy, phy5)[radio]} set txpower {setting}")
        lines = asked(place="?")
        limits = re.findall(rf"^POWER {radio} (.+)$", "\n".join(lines), re.M)
        return rc, channels(lines, radio), limits[-1] if limits else None, count(lines, "^POWER_OFFSET"), out

    got = power(0, "fixed 300")
    check(got[:4] == (0, [(0, 6)], "24 24 24 24 24", 0) and PHONE in sh("iw dev wlan0 station dump")[1] and violations() == begun,
          "3 dBm with a client: at once, with one message on the same channel", got)
    got = power(0, "limit 300")
    check(got[:4] == (0, [], None, 0), "the same again: nothing for the firmware", got)
    got = power(1, "fixed 200")
    check(got[:4] == (0, [(0, 36)], "0 16 16 16 16", 0) and violations() == begun, "2 dBm on the other band, which has no client: the same way", got)
    cmd("crash")
    wait_said("RECOVERY COMPLETED", 40)
    lines = after_restart(asked(place="?"))
    check({"POWER 0 24 24 24 24 24", "POWER 1 0 16 16 16 16"} <= set(lines) and violations() == begun, "after a crash the limits are the same", lines)
    rc, out = sh(f"{AWAY} && iw phy {phy5} set txpower auto")
    text = heard("scan (aborted|finished)")
    lines = asked(place="?")
    ends = [(words[2:], kind) for words, kind in zip((line.split() for line in lines if line.startswith("POWER 1 ")), (kind for kind, _ in channels(lines)))]
    check(rc == 0 and "scan finished" in text and ends and ends[-1] == (["0"] + ["42"] * 4, 0) and violations() == begun, "all of it again, during a scan: the networks come back with it",
          (rc, out, text, ends, lines))
    got = power(0, "auto")
    check(got[:4] == (0, [(0, 6)], "36 36 36 36 36", 0), "and on 2.4 GHz", got)
    stop(proc)
    sh(STOP)
    asked()

    print("=== protection and fast drop (0042, 0043)")

    def both(*settings):
        """What the firmware hears of the two when the networks of 5 GHz start with these settings."""
        for name, value in zip(("protection", "fast_drop"), settings):
            set_param(name, value)
        done = [sh(command)[0] for command in (START, ap("five2", FIVE2))]
        said = [line for line in asked() if line.split()[0] in ("PROTECTION", "FAST_DROP")]
        return done, said

    got = both()
    check(got == ([0, 0], []), "nothing as long as nobody asks for it", got)
    sh(f"iw dev five2 ap stop; {STOP}")
    got = both(2, 0)
    check(got == ([0, 0], ["FAST_DROP 1 0", "PROTECTION 1.0 2", "PROTECTION 1.1 2"]), "RTS/CTS always, no fast drop: the radio, then each network", got)
    cmd("crash")
    wait_said("RECOVERY COMPLETED", 40)
    lines = [line for line in after_restart(asked()) if line.split()[0] in ("PROTECTION", "FAST_DROP")]
    check(lines == got[1] and violations() == begun, "after a crash the firmware is told again", lines)
    sh(f"iw dev five2 ap stop; {STOP}")
    got = both(9, 1)
    check(got == ([0, 0], ["FAST_DROP 1 1", "PROTECTION 1.0 4", "PROTECTION 1.1 4"]), "never a mode that the firmware does not know", got)
    sh(f"iw dev five2 ap stop; {STOP}")
    got = both(0, -1)
    check(got == ([0, 0], []) and violations() == begun, "back to the start", got)
    sh(f"iw dev five2 ap stop; {STOP}")
    asked()

    print("=== RTS threshold (0060, 0068)")

    def rts(*commands):
        done = [sh(command)[0] for command in commands]
        return done, [line for line in asked() if line.startswith("RTS ")]

    got = rts(START, ap("five2", FIVE2))
    check(got == ([0, 0], []), "nothing as long as nobody asks for it", got)
    got = rts(f"iw phy {phy5} set rts 500")
    check(got == ([0], ["RTS 1.0 off=0 thr=500", "RTS 1.1 off=0 thr=500"]), "each network on the air hears of it", got)
    got = rts("iw dev five2 ap stop", ap("five2", FIVE2))
    check(got == ([0, 0], ["RTS 1.1 off=0 thr=500"]), "a network that starts again has it as well", got)
    cmd("crash")
    wait_said("RECOVERY COMPLETED", 40)
    lines = [line for line in after_restart(asked()) if line.startswith("RTS ")]
    check(lines == ["RTS 1.0 off=0 thr=500", "RTS 1.1 off=0 thr=500"] and violations() == begun, "after a crash the firmware is told again", lines)
    got = rts("iw dev five2 ap stop", STOP, f"iw phy {phy5} set rts 700", START)
    check(got == ([0, 0, 0, 0], ["RTS 1.0 off=0 thr=700"]), "set while the band is off, as by the start of the Wi-Fi: it goes out with the network", got)
    got = rts(f"iw phy {phy5} set rts off")
    check(got == ([0], ["RTS 1.0 off=1 thr=2347"]), "off again: the firmware is told", got)
    got = rts(STOP, START, STOP)
    check(got == ([0, 0, 0], []) and violations() == begun, "and from then on nothing any more", got)

    print("=== the value of a scan (0069)")
    param = "/sys/module/wave600_mock/parameters/scan_param_d4"
    got = [sh(f"echo {value} > {param}")[0] == 0 and open(param).read().strip() for value in (7, 255, 1, 0)]
    check(got == [False, False, "Y", "N"], "0 or 1, as the driver of Intel writes it, and no other", got)

    print("=== an answer after its time limit (0067)")
    for busy, slot in ((0, 1), (1, 0)):
        cmd(f"late {busy}")
        got = [line for line in log() if line.startswith("LATE ")]
        check(got == ["LATE first -110", f"LATE slot {slot} second 0 bb first 00"],
              "the next request has the other slot" if slot else "or the same one, if the other is taken: it does not get the answer to the request before", got)

print("=== radar (0034)")
RADAR_1, RADAR_2, RADAR_3, RADAR_4, RADAR_5, RADAR_6 = "5260 80 5290", "5500 80 5530", "5580 80 5610", "5700", "5720", "5680"


def listen(where):
    return f"iw dev wlan1 cac trigger freq {where}"


def wait_on(where):
    return sh(listen(where))


heard("(?!)", 0.2)
if GEN6B == "1":
    knob("refuse_reports", 1)
    rc, out = wait_on(RADAR_1)
    lines = asked()
    # A long scan without a network that is given up on a channel with radars leaves the radio there: it may have asked
    early = [old for _, old in history[:-1] if count(old, "^RADAR_REPORTS") and not any(52 <= chan <= 144 for _, chan in channels(old))]
    check(rc != 0 and not channels(lines) and not early and violations() == begun,
          "no radar channel if the firmware does not promise to report the radars, which nothing needs until there", (rc, out, lines, early))
begin = time.time()
rc, out = wait_on(RADAR_1)
text = heard("CAC (finished|was aborted)")
took = time.time() - begin
lines = asked()
check(count(lines, "^RADAR_REPORTS 1 1$") == int(GEN6B), "the firmware is asked to report them", lines)
check(rc == 0 and "CAC finished" in text and 3 <= took < 10 and channels(lines) == [(1, 52)] and count(lines, "^SET_CHAN 1 .* radar=1 ") == 1 and violations() == begun,
      f"a radar channel: the radio listens for the whole time ({took:.1f} s)", (rc, out, text, lines))
rc, out = sh(ap("wlan1", FIVE, RADAR_1))
lines = asked()
check(rc == 0 and channels(lines) == [(0, 52)] and count(lines, "^SET_CHAN 1 .* radar=1 ") == 1, "the network starts there, and goes on listening", (rc, out, lines))
cmd("radar 1")
text = heard("radar detected", 5)
sh(STOP)
rc, out = sh(ap("wlan1", FIVE, RADAR_1))
check("5260 MHz: radar detected" in text and rc != 0, "a radar: hostapd hears of it, and the channel is closed", (text, rc, out, asked()))

wait_on(RADAR_6)
others = [sh(command)[0] for command in (ap("five2", FIVE2), "iw dev five2 scan trigger freq 5200", ap("wlan1", FIVE, RADAR_6))]
text = heard("CAC (finished|was aborted)")
lines = asked()
check(all(others) and "CAC finished" in text and channels(lines) == [(1, 136)] and violations() == begun, "during the wait no other network, no scan and no early start", (others, text, lines))

wait_on(RADAR_2)
time.sleep(1)
cmd("radar 1")
text = heard("radar detected", 5)
later = heard("CAC finished", 4)
rc, out = sh(ap("wlan1", FIVE, RADAR_2))
check("CAC was aborted" in text and "5500 MHz: radar detected" in text and "CAC finished" not in text + later and rc != 0,
      "a radar during the wait: it ends, and the channel is closed", (text, later, rc, out, asked()))

# Counted from the crash, so that a busy computer can only make it longer: a wait of 9 s, then a restart of 3 s and a wait of 3 s
for where, chan, boot, least, what in ((RADAR_5, 144, 0, 8.9, "it starts again, for the whole time"), (RADAR_3, 116, 3000, 5.9, "its end during the restart does not count")):
    wait_on(where)
    time.sleep(1.5)
    knob("boot_ms", boot)
    begin = time.time()
    cmd("crash")
    wait_said("RECOVERY COMPLETED", 40)
    knob("boot_ms", 0)
    text = heard("CAC (finished|was aborted)")
    took = time.time() - begin
    lines = after_restart(asked())
    check("CAC finished" in text and took > least and channels(lines) == [(1, chan)] and count(lines, "^SET_CHAN 1 .* radar=1 ") == 1 and violations() == begun,
          f"a crash during the wait: {what} ({took:.1f} s)", (text, lines))

rc, out = sh(ap("wlan1", FIVE, RADAR_3))
cmd("crash")
wait_said("RECOVERY COMPLETED", 40)
time.sleep(0.5)
lines, text = after_restart(asked()), heard("radar", 0.5)
check(rc == 0 and channels(lines) == [(0, 116)] and count(lines, "^SET_CHAN 1 .* radar=1 ") == 1 and "radar" not in text and on_air("wlan1") and violations() == begun,
      "Europe, a crash with a network on a radar channel: it comes back there", (rc, out, text, lines))
cmd("radar 1")
text = heard("radar detected", 5)
check("5580 MHz: radar detected" in text and count(lines, "^RADAR_REPORTS 1 1$") == int(GEN6B), "and hostapd still hears of a radar", (text, lines, asked()))
sh(STOP)

if GEN6B == "1":
    rc, out = sh(f"iw dev five2 scan trigger freq {WIDE} && {listen(RADAR_4)}")
    text, lines = heard("scan (aborted|finished)"), asked()
    check(rc == 0 and "scan aborted" in text and channels(lines)[-1] == (1, 140) and violations() == begun, "a radar channel while another interface scans: the scan ends first", (rc, out, text, lines))
    time.sleep(1)
    begin = time.time()
    sh("ip link set five2 down")  # and its VAP, that the scan has added
    text = heard("CAC (finished|was aborted)")
    took, lines = time.time() - begin, asked()
    check(count(lines, r"^REMOVE_VAP 1\.1$") == 1 and count(lines, "^SET_CHAN 1 .*type=0 ch=140 .*radar=1 ") == 1 and "CAC finished" in text and took > 8.9 and violations() == begun,
          f"another interface leaves during the wait: the radio goes on listening, for the whole time from there ({took:.1f} s)", (text, lines))
    sh("ip link set five2 up")
    rc, out = sh(ap("wlan1", FIVE, RADAR_4))
    asked()
    scan, out2 = sh("iw dev wlan1 scan trigger freq 5200")
    text = heard("scan (aborted|finished)")
    lines = asked()
    check(rc == scan == 0 and channels(lines) == [(1, 40), (0, 140)] and violations() == begun, "Europe: a scan may leave a radar channel for a moment", (rc, out, scan, out2, text, lines))
    knob("late_radar", 1)
    scan, out = sh("iw dev wlan1 scan trigger freq 5200")
    text = heard("scan (aborted|finished)")
    check(scan == 0 and "5700 MHz: radar detected" in text and "scan finished" in text, "a radar heard at the moment when a scan begins is on the channel of the networks", (scan, out, text, asked()))
    sh(STOP)

    country("US")
    wait_on(RADAR_4)
    text = heard("CAC (finished|was aborted)")
    rc, out = sh(ap("wlan1", FIVE, RADAR_4))
    scan = [sh(f"iw dev {name} scan trigger freq 5200")[0] for name in ("wlan1", "five2")]  # the kernel refuses the first one, the driver the second
    asked(place="US")
    cmd("crash")
    wait_said("RECOVERY COMPLETED", 40)
    text += heard("radar detected", 5)
    lines = after_restart(asked(place="US"))
    check(rc == 0 and all(scan) and not channels(lines) and "5700 MHz: radar detected" in text and violations() == begun,
          "elsewhere neither: after a crash hostapd has to choose a channel again", (rc, out, scan, text, lines))
    sh(STOP)
    country("FR")

sh(f"{STOP}; iw reg set 00")
country("FR")  # forgets the radars
wait_on(RADAR_4)
asked()
time.sleep(1.5)
begin = time.time()
country("US")
text = heard("CAC (finished|was aborted)")
took, lines = time.time() - begin, asked(place="?")
check("CAC finished" in text and took > 8.9 and count(lines, "^REGION 1 0$") == 1 and channels(lines) == [(1, 140)] and violations() == begun,
      f"a new country during the wait: the radio looks for its radars, for the whole time from there ({took:.1f} s)", (text, lines))
country("FR")
asked(place="?")
wait_on(RADAR_4)
sh("ip link set wlan1 down")
text = heard("CAC finished", 4)
lines = asked()
check("CAC was aborted" in text and "CAC finished" not in text and count(lines, r"^REMOVE_VAP 1\.0$") == 1 and count(lines, "^ENABLE_RADIO 1 0$") == 1 and violations() == begun,
      "a band switched off during the wait", (text, lines))
sh("ip link set wlan1 up")



def hears(vap, sid, sta, radio=0):
    """Where a frame of a client comes out, with the time that a loaded computer may take."""
    there = receive(vap, sid, sta, radio=radio)
    for _ in range(10):
        there = there or ears.heard()
    return there


for place, event, what in (("FR", "radar 1", "when a radar comes, and the client with it"), ("US", "crash", "after a crash, elsewhere than in Europe")):
    country(place)
    asked(place="?")
    # In Europe hostapd may choose another radar channel, which starts with a wait: no client follows there. Here the list keeps it to the others
    proc = start_hostapd(f"interface=wlan1\ndriver=nl80211\ncountry_code={place}\nieee80211d=1\nieee80211h=1\nhw_mode=a\nchannel=132\nchanlist=36-48\nssid=Five\n")
    first = channels(asked(place=place))
    follows = event != "crash"
    if follows:
        client = sid_of(associate(0, FIVE, LAPTOP, "Five", False, radio=1), LAPTOP, radio=1)
        ears = Listen(("wlan1",))
        asked(place="?")
    cmd(event)
    lines = asked(lambda seen: count(seen, r"^BEACON 1\.0 " if follows else r"^SET_BSS 1\.0$"), place=place, seconds=30)
    check(first == [(1, 132), (0, 132)] and count(lines, r"^SET_BSS 1\.0$") == (0 if follows else 1) and channels(lines)[-1][1] != 132 and violations() == begun
          and (not follows or [kind for kind, _ in channels(lines)] == [2] and count(lines, "^SET_CHAN 1 .* ms=500 .* silent=1 ") == 1
               and not count(lines, "^STA_REMOVE ") and hears(*client, LAPTOP, radio=1) == ["wlan1"]),
          f"hostapd waits, starts, and leaves for another channel {what}", (open("/tmp/order.log").read()[-200:], first, [line for line in lines if not line.startswith(("POWER", "MTX"))]))
    stop(proc)
country("FR")
asked(place="?")

wrong, power, seen = [], {}, 0
for place, lines in history:
    for line in lines:
        words = line.split()
        if words[0] == "POWER":
            power[int(words[1])] = [int(n) for n in words[2:]]
        found = re.match(r"SET_CHAN (\d) low=(\d+) width=(\d) type=(\d) ch=(\d+) .* code=(\w+)$", line)
        if not found:
            continue
        radio, low, width, kind, chan = map(int, found.groups()[:5])
        given = power.pop(radio, None)
        if place == "?":
            continue
        table = 24 + 2 * (chan // 4 if chan > 14 else chan) + (found[6] == "10") if chan <= 144 else 23 * 8
        allowed = 4 if place == "US" and chan <= 14 else min(next(dbm for top, dbm in FR_DBM if low + 4 * n <= top) for n in range(1 << width))
        limit = min(table, 8 * allowed)
        seen += 1
        # Not the former chip (the AX50) when its networks move: see patch 0032 and the README
        told = GEN6B == "1" or kind != 2
        if given != ([0 if radio else limit] + [limit] * 4 if told else None):
            wrong.append((place, line, given))
check(not wrong and seen > 10, "every channel message came with the power limits of its channel and country" + ("" if GEN6B == "1" else ", but those of a move"), (seen, wrong))
listener.terminate()
sh("iw dev five2 del")
check(violations() == begun, "and none out of order", "\n".join(re.findall("VIOLATION.*", sh("dmesg")[1])))
log()

print("=== Wi-Fi 6: what a client may send (0036 to 0038)")
FIVE_AX = ("interface=wlan1\ndriver=nl80211\ncountry_code=FR\nieee80211d=1\nhw_mode=a\nchannel=36\nieee80211n=1\nht_capab=[HT40+]\nieee80211ac=1\n"
           "vht_oper_chwidth=1\nvht_oper_centr_freq_seg0_idx=42\nhe_oper_chwidth=1\nhe_oper_centr_freq_seg0_idx=42\nieee80211ax=1\nssid=Home\n")
# A phone: WMM, and HE capabilities that say it can mix 8 kinds of traffic
WIFI6 = ie(221, bytes.fromhex("0050f202000100")) + ie(255, bytes([35]) + bytes.fromhex("0170081a8003" "0420080000000000000000" "fafffaff"))


def station(lines, radio, sta):
    found = re.search(rf"^STA_ADD {radio}\.0 sid=(\d+) {sta} ", "\n".join(lines), re.M)
    return int(found[1]) if found else 0


def padding(he):
    """The padding (us) that the HE capabilities of an access point ask for behind a frame, for every number of streams, size of a
    frame and modulation that they name, and how many of the first two (IEEE 802.11ax, 27.12)."""
    phy = he[6:17]
    if not phy[6] & 0x80:
        return {8 * (phy[9] >> 6)}, 0
    bits = int.from_bytes(he[21 + 4 * (phy[0] >> 3 & 1) + 4 * (phy[0] >> 4 & 1):], "little")
    pairs = [bits >> 7 + 6 * n & 63 for n in range(((bits & 7) + 1) * bin(bits >> 3 & 15).count("1"))]
    return {16 if (pair & 7) <= mod else 8 if (pair >> 3) <= mod else 0 for pair in pairs for mod in range(6)}, len(pairs)


begun = violations()
log()
proc = start_hostapd(HEAD + "ieee80211ax=1\n", FIVE_AX)
aired = log()
he = {int(r): bytes.fromhex(h) for r, h in re.findall(r"^CAPS (\d)\.0 ht=\w+ vht=\w* he=(\w+)$", "\n".join(aired), re.M)}
check(sorted(he) == [0, 1] and violations() == begun, "the beacons of both bands announce nothing that Intel's driver leaves out for this chip (0037)", aired)
check(all(padding(h) == ({16}, 8) for h in he.values()), "and ask for 16 us of padding behind each Wi-Fi 6 frame, as it does (0038)", {r: (h.hex(), padding(h)) for r, h in he.items()})
begun = violations()
seen = {}
for radio, bssid in ((1, FIVE), (0, HOME)):  # the device of D15: first on 5 GHz, then back on 2.4 GHz
    lines = associate(0, bssid, PHONE, "Home", False, radio, WIFI6)
    cmd(f"mix {radio} {station(lines, radio, PHONE)}")
    seen[radio] = lines + until(lambda new: count(new, r"^STA_REMOVE 1\.0 ") if radio == 0 else count(new, "^MIX"), 5, 1.0)
check(all(count(seen[radio], rf"^MIX {radio} sid=\d+ tids=1$") == 1 for radio in (0, 1)), "both bands invite Wi-Fi 6 clients to send one kind of traffic in each frame", seen)
check(violations() == begun and not count(seen[0] + seen[1], "^RESET$"), "a client with several of them to send does not stop the firmware",
      "\n".join(re.findall("VIOLATION.*|.*hardware fault.*", sh("dmesg")[1])))
moves = [line.split(" sid")[0] for line in seen[0] if re.match("STA_ADD|STA_REMOVE", line)]
check(moves == ["STA_ADD 0.0", "STA_REMOVE 1.0"], "a client that changes band: added on the new one, then removed from the old one", (moves, seen[0]))
stop(proc)
log()

print("=== the modes of a network (0071)")
TWO = f"interface=wlan0\ndriver=nl80211\ncountry_code=FR\nhw_mode=g\nchannel=6\nssid=Home\nbssid={HOME}\n"
FIVE_A = "interface=wlan1\ndriver=nl80211\ncountry_code=FR\nieee80211d=1\nhw_mode=a\nchannel=36\nssid=Home\n"
OFDM = "supported_rates=60 90 120 180 240 360 480 540\nbasic_rates=60 120 240\n"  # OpenWrt without "legacy_rates"
N, AC, AX = "ieee80211n=1\n", "ieee80211ac=1\n", "ieee80211ax=1\n"
USUAL, ALL_G, ONLY_B = "8c129824b048606c", "02040b160c1218243048606c", "02040b16"
NONE = "f" * 16
VHT, HE_2, HE_5 = "faff0000" * 2, "faff" * 2 + "f" * 8, "faff" * 4
MODES = [  # settings of 2.4 GHz, of 5 GHz, and what the chip must be told: flags, rates, modulations of Wi-Fi 4, 5 and 6
    ("802.11g/n/ax and a/n/ac/ax, as OpenWrt starts", OFDM + N + AX, N + AC + AX, (5, USUAL, "ffff", NONE, HE_2), (7, USUAL, "ffff", VHT, HE_5)),
    ("802.11b/g/n/ax and a/n/ac", N + AX, N + AC, (5, ALL_G, "ffff", NONE, HE_2), (3, USUAL, "ffff", VHT, NONE)),
    ("802.11b/g/n and a/n", N, N, (1, ALL_G, "ffff", NONE, NONE), (1, USUAL, "ffff", NONE, NONE)),
    ("802.11b/g and a", "wmm_enabled=1\n", "", (0, ALL_G, "0000", NONE, NONE), (0, USUAL, "0000", NONE, NONE)),
    ("802.11b alone", "supported_rates=10 20 55 110\nbasic_rates=10 20\n", "", (0, ONLY_B, "0000", NONE, NONE), (0, USUAL, "0000", NONE, NONE)),
    ("802.11g alone", OFDM, "", (0, USUAL, "0000", NONE, NONE), (0, USUAL, "0000", NONE, NONE)),
]


def modes(lines):
    return {int(r): (int(flags, 16), *rest) for r, flags, *rest in
            re.findall(r"^MODES (\d)\.0 flags=(\w+) rates=(\w+) mcs=(\w+) (\w+) (\w+)$", "\n".join(lines), re.M)}


def wmm_of(sta, extra=ie(221, bytes.fromhex("0050f202000100"))):
    """What the chip is told about the priorities of a client."""
    seen = re.findall(rf"^STA_ADD 0\.0 sid=\d+ {sta} flags=(\w+)", "\n".join(associate(0, HOME, sta, "Home", False, 0, extra)), re.M)
    return [int(value, 16) & 2 for value in seen]


begun = violations()
for name, two, five, *wanted in MODES:
    log()
    proc = start_hostapd(TWO + two, FIVE_A + five)
    told = modes(log())
    check(told == dict(enumerate(wanted)), f"{name}: the chip is told what the beacons say", (told, wanted))
    if "b/g and a" in name:
        cmd("crash")
        lines = until(lambda new: count(after_restart(new), r"^MODES [01]\.0 ") == 2)
        check(modes(after_restart(lines)) == dict(enumerate(wanted)), "and once more after a restart of the firmware", lines[-30:])
        wait_said("RECOVERY COMPLETED", 60)  # the client comes once the restart is over
        check(wmm_of(PHONE) == [2] and wmm_of(LAMP, b"") == [0], "a client without WMM is not taken for one that has it", log())
    if "g alone" in name:
        check(wmm_of(PHONE) == [0], "nor one that has it, when WMM is switched off", log())
    stop(proc)
check(violations() == begun, "and nothing out of order", "\n".join(re.findall("VIOLATION.*", sh("dmesg")[1])[-8:]))
log()

if GEN6B == "1":
    print("=== a client that says nothing (0044)")
    # hostapd looks after 12 s, then again up to 20 s later, and sends a silent client away 4 s after that
    begun = violations()
    proc = start_hostapd(HEAD + "ap_max_inactivity=12\n")
    sids = {sta: sid_of(associate(0, HOME, sta, "Home", False), sta)[1] for sta in (PHONE, LAMP, LAPTOP)}
    data = (b"\xff" * 6 + mac(LAPTOP) + b"\x88\xb5" + bytes(46)).hex()
    begin, seen, gone = time.time(), [], None
    while time.time() - begin < (60 if gone is None else 45):
        cmd(f"empty 0 {sids[LAMP]}")  # it sleeps, and shows from time to time that it is there
        cmd(f"{'dc 9' if DC == '1' else 'rx 0 0'} {sids[LAPTOP]} {data}")
        time.sleep(2)
        seen += log()
        if gone is None and count(seen, rf"^STA_REMOVE 0\.0 sid={sids[PHONE]}$"):
            gone = time.time() - begin
    there = re.findall(r"Station (\S+)", sh("iw dev wlan0 station dump")[1])
    check(gone is not None and PHONE not in there, "one that is gone is sent away", (sids, gone, there, seen))
    check({LAMP, LAPTOP} <= set(there), "one that sleeps stays, like one that sends data: it sends empty frames, which only the chip sees", (sids, there, seen))
    about = {int(sid) for sid in re.findall(r"^POLL_CLIENT 0\.0 sid=(\d+) ", "\n".join(seen), re.M)}
    check(about == {sids[PHONE], sids[LAMP]}, "the chip is only asked about those that say nothing", (sids, about, seen))
    log()
    begin, reads, seen = time.time(), 0, []
    while time.time() - begin < 16:
        sh("iw dev wlan0 station dump")
        reads += 1
        seen += log()
        if count(seen, rf"^POLL_CLIENT 0\.0 sid={sids[LAMP]} active=1$"):
            begin, reads, seen = time.time(), 0, []  # it sleeps no more: from here on the chip has not heard it either
    questions = count(seen, rf"^POLL_CLIENT 0\.0 sid={sids[LAMP]} ")
    check(reads > 6 and 1 <= questions <= 2 and violations() == begun, f"and not at each reading: {reads} of them in 16 s", questions)
    # Two requests in a row without an answer restart the firmware: two devices that sleep are enough (0056)
    stop(proc)
    proc = start_hostapd(HEAD + "ap_max_inactivity=300\n")
    for sta in (PHONE, LAMP):
        associate(0, HOME, sta, "Home", False)
    restarts = sh("dmesg")[1].count("RECOVERY STARTING")
    knob("lose_poll", 100)
    begin, reads = time.time(), 0
    while time.time() - begin < 25:
        sh("iw dev wlan0 station dump")
        reads += 1
        time.sleep(0.5)
    asked, restarts = 100 - int(open(DBG + "lose_poll").read()), sh("dmesg")[1].count("RECOVERY STARTING") - restarts
    check(reads > 6 and asked == 1 and not restarts and violations() == begun,
          "a firmware that does not answer this question: asked once, and not restarted", (reads, asked, restarts))
    knob("lose_poll", 0)
    cmd("crash")
    back = wait_said("RECOVERY COMPLETED", 40)
    associate(0, HOME, LAMP, "Home", False)
    time.sleep(11)
    sh("iw dev wlan0 station dump")
    lines = until(lambda new: count(new, r"^POLL_CLIENT 0\.0 "), 5)
    check(back is not None and count(lines, r"^POLL_CLIENT 0\.0 ") and violations() == begun, "after a restart it is asked again", (back, lines))
    stop(proc)
    log()

    print("=== more requests than the firmware takes at once (0045)")

    def asks(reader):
        """The program has opened the file: its reading comes next."""
        try:
            return any(os.readlink(f"/proc/{reader.pid}/fd/{fd}").endswith("/temp1") for fd in os.listdir(f"/proc/{reader.pid}/fd"))
        except OSError:
            return False

    def six_ask(meanwhile=lambda readers: None):
        """Six programs that read the temperature at the same moment. What each of them gets, and how long it took."""
        begin = time.time()
        readers = [subprocess.Popen(["cat", DBG + "temp1"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for _ in range(6)]
        meanwhile(readers)
        got = [reader.communicate(timeout=60)[0].strip() for reader in readers]
        return got, time.time() - begin

    knob("answer_ms", 300)
    got, took = six_ask()
    check(got == ["77000"] * 6 and took >= 0.9 and violations() == begun, f"six readings of the temperature: each has its turn ({took:.1f} s)", got)
    for how, what in (("crash", "a crash meanwhile: nobody goes on waiting"), ("hang", "a firmware that goes silent: nobody waits for ever")):
        def meanwhile(readers):
            end = time.time() + 2.5  # on a busy computer the last program starts late
            while not all(map(asks, readers)) and time.time() < end:
                time.sleep(0.02)
            time.sleep(0.15)
            cmd(how)
            knob("answer_ms", 0)

        knob("answer_ms", 3000)
        got, took = six_ask(meanwhile)
        back = wait_said("RECOVERY COMPLETED", 40)
        check("77000" not in got and took < 9 and back is not None and violations() == begun, f"{what} ({took:.1f} s)", (got, back))
        got, took = six_ask()
        check(got == ["77000"] * 6 and violations() == begun, "and afterwards everything is as before", got)
    log()

print("=== 64 clients on each band (0046 to 0048)")
MANY = 64
crowd = {radio: [f"02:aa:00:0{radio + 1}:01:{n:02x}" for n in range(MANY)] for radio in (0, 1)}
LATE = "02:aa:00:00:02:01"
BANDS = {0: ("wlan0", HOME), 1: ("wlan1", FIVE)}


def reading(name):
    return int(open(DBG + name).read())


def answers(lines, sta, kind="1000"):
    """The status of each answer to this client: 1000 for an association, b000 for an authentication."""
    frames = re.findall(rf"^MTX \d\.\d \S+ len=\d+ ({kind}\w{{4}}{mac(sta).hex()}\w+)", "\n".join(lines), re.M)
    return [int.from_bytes(bytes.fromhex(frame)[26 if kind == "1000" else 28:][:2], "little") for frame in frames]


def arrive_all(radio, stas):
    """They all come at once: every authentication, then every association request. The driver has 127 places for management
    frames, which the chip gives back by itself and the mock when its log is read: hence the reading on the way. Without it,
    one frame more of hostapd meanwhile took the place of the last answer."""
    bssid, lines = BANDS[radio][1], []
    rates = ie(1, bytes([0x8C, 0x12, 0x98, 0x24, 0xB0, 0x48, 0x60, 0x6C]))
    body = struct.pack("<HH", 0x0421, 10) + ie(0, b"Home") + rates
    for frame, kind in ((mgmt(0xB0, bssid, "02:00:00:00:00:00", struct.pack("<HHH", 0, 1, 0)), "b000"), (mgmt(0x00, bssid, "02:00:00:00:00:00", body), "1000")):
        waiting = {mac(sta).hex() for sta in stas}

        def seen(new):
            waiting.difference_update(re.findall(rf"^MTX {radio}\.0 \S+ len=\d+ {kind}\w{{4}}(\w{{12}})", "\n".join(new), re.M))
            return not waiting
        for n, sta in enumerate(stas, 1):
            cmd(f"rxm {radio} 0 " + (frame[:10] + mac(sta) + frame[16:]).hex())
            if n % 100 == 0:
                lines += log()
                seen(lines)
        lines += until(seen, 60)
        if waiting:
            one = ":".join(re.findall("..", min(waiting)))
            print(f"  {BANDS[radio][0]}, {kind}: {len(waiting)} of {len(stas)} without an answer, {reading('mgmt_full')} frames without a place. The sockets, and what hostapd says of {one}:\n",
                  sh(f"awk 'NR == 1 || $2 == 16' /proc/net/netlink; grep {one} /tmp/order.log | tail -n 20; tail -n 20 /tmp/order.log; dmesg | tail -n 10")[1], flush=True)
    return lines


def leave_all(radio, stas):
    for sta in stas:
        cmd(f"rxm {radio} 0 " + mgmt(0xC0, BANDS[radio][1], sta, struct.pack("<H", 3)).hex())
    left = len(stas)
    return until(lambda new: count(new, rf"^STA_REMOVE {radio}\.0 ") >= left, 60, 0.5)


def listed(radio):
    return set(re.findall(r"Station (\S+)", sh(f"iw dev {BANDS[radio][0]} station dump")[1]))


begun = violations()
check("Maximum associated stations in AP mode: 127" in sh(f"iw phy {phy} info")[1], "the driver says how many clients it takes")
proc = start_hostapd(HEAD, FIVE_AX)
log()
begin, number = time.time(), {}
for radio in (0, 1):
    lines = arrive_all(radio, crowd[radio])
    status = {sta: answers(lines, sta) for sta in crowd[radio]}
    number[radio] = {sta: int(sid) for sid, sta in re.findall(rf"^STA_ADD {radio}\.0 sid=(\d+) (\S+) ", "\n".join(lines), re.M)}
    sids = set(number[radio].values())
    check(all(got == [0] for got in status.values()) and len(sids) == MANY and listed(radio) == set(crowd[radio]) and reading(f"sids{radio}") == MANY,
          f"{BANDS[radio][0]}: {MANY} clients, each with its own number", (status, sorted(sids), reading(f"sids{radio}")))
print(f"  ({time.time() - begin:.0f} s for {2 * MANY} clients)")
for radio in (0, 1):
    lines = arrive_all(radio, [LATE])
    check(answers(lines, LATE) == [17] and not count(lines, "^STA_") and reading(f"sids{radio}") == MANY and listed(radio) == set(crowd[radio]),
          f"{BANDS[radio][0]}: one more is told that there is no room, and the firmware hears nothing of it", (answers(lines, LATE), lines))
ears = Listen(("wlan0", "wlan1"))
last = {radio: crowd[radio][-1] for radio in (0, 1)}
if DC == "1":
    def reached(radio):
        """The clients that receive one group frame of this network, under their own address."""
        return {line.split()[4][:12] for line in send(BANDS[radio][0], *ARP) if re.match(rf"DCTX {radio}\.0 sid", line)}

    everyone = {radio: {mac(sta).hex() for sta in crowd[radio]} for radio in (0, 1)}
    cmd("queue 0")
    got = {radio: reached(radio) for radio in (0, 1)}
    check(got == everyone, "a group frame for both bands: each of the 128 has it, in one queue of 144", {radio: len(everyone[radio] - got[radio]) for radio in got})
    cmd("queue 0")
    twice = [{radio: reached(radio) for radio in (0, 1)} for _ in range(2)]
    cmd("queue 0")
    missed = everyone[0] - twice[1][0]
    check(len(missed) == 48 and not missed & (everyone[0] - reached(0)), "a second one at once does not fit: those that miss it are the first of the next", len(missed))
    cmd("queue -1")
else:
    check(all(len(send(BANDS[radio][0], last[radio])) == 1 for radio in (0, 1)), "a frame for the last one goes to it")
set_param("address_first", 1)  # until the end of this section: with clients that leave, come back and a crash (W22)
astray = {}
for radio in (0, 1):
    for sta in crowd[radio][::9]:
        lines = send(BANDS[radio][0], sta)
        if [line.split()[1:3] for line in lines] != [[f"{radio}.0", f"sid{number[radio][sta]}"]]:
            astray[sta] = lines
check(not astray and send("wlan0", LATE) == [] and send("wlan1", crowd[0][0]) == [], "the address of a client read first (0076): each frame goes to its client, none to a stranger or to a client of the other band", astray)
if GEN6B == "1":
    new_reading()
    for radio in (0, 1):
        sid = number[radio][last[radio]]
        cmd(f"level {sid} {-71 - radio} -90 0 -128")
        cmd(f"empty {radio} {sid}")
    new_reading()
    got = [signals(last[radio], BANDS[radio][0])[0] for radio in (0, 1)]
    check(got == [-71, -72], "the signal of a client of each band, from the one table of the firmware (0053)", got)
lines = leave_all(0, crowd[0][10:20]) + arrive_all(0, [LATE])
check(answers(lines, LATE) == [0] and reading("sids0") == MANY - 9 and len(listed(0)) == MANY - 9, "ten leave, and the one that was refused has a place", (answers(lines, LATE), reading("sids0")))
arrive_all(0, crowd[0][10:19])
now = {0: listed(0), 1: listed(1)}
check([len(now[radio]) for radio in (0, 1)] == [MANY, MANY], "full again", [len(now[radio]) for radio in (0, 1)])

cmd("crash")
back = wait_said("RECOVERY COMPLETED", 60)
time.sleep(1)
check(back is not None and not listed(0) and not listed(1) and reading("sids0") == reading("sids1") == 0, "a crash with every place taken", (back, said()))
log()
for radio in (0, 1):
    lines = arrive_all(radio, sorted(now[radio]))
    check(listed(radio) == now[radio] and reading(f"sids{radio}") == MANY, f"{BANDS[radio][0]}: all of them come back", (len(listed(radio)), lines[-5:]))
for _ in range(3):
    for radio in (0, 1):
        leave_all(radio, sorted(now[radio])[:MANY // 2])
        arrive_all(radio, sorted(now[radio])[:MANY // 2])
full = [reading("sids0"), reading("sids1")]
for radio in (0, 1):
    leave_all(radio, sorted(now[radio]))
check(full == [MANY, MANY] and [reading("sids0"), reading("sids1")] == [0, 0], "half of them leave and return three times, then all leave: every number is given back",
      (full, reading("sids0"), reading("sids1")))
set_param("address_first", 0)

print("=== 127 clients on each band, for who asks for them (0072)")
MOST = "/sys/module/wave600_mock/parameters/max_clients"
check(open(MOST).read().strip() == str(MANY), "not asked for: 64")
with open(MOST, "w") as fh:
    fh.write("127")
more = {radio: [f"02:aa:00:0{radio + 1}:01:{n:02x}" for n in range(127)] for radio in (0, 1)}
begin, taken, refused = time.time(), {}, {}
for radio in (0, 1):
    lines = arrive_all(radio, more[radio])
    sids = set(re.findall(rf"^STA_ADD {radio}\.0 sid=(\d+) ", "\n".join(lines), re.M))
    taken[radio] = (len(sids), listed(radio) == set(more[radio]), reading(f"sids{radio}"))
    lines = arrive_all(radio, [LATE])
    refused[radio] = (answers(lines, LATE), count(lines, "^STA_"), reading(f"sids{radio}"))
print(f"  ({time.time() - begin:.0f} s for 254 clients)")
check(taken == {0: (127, True, 127), 1: (127, True, 127)}, "127 clients on each band, each with its own number", taken)
check(refused == {0: ([17], 0, 127), 1: ([17], 0, 127)}, "one more is told that there is no room, and the firmware hears nothing of it", refused)
if DC == "1":
    everyone = {radio: {mac(sta).hex() for sta in more[radio]} for radio in (0, 1)}
    cmd("queue 0")
    first = {radio: reached(radio) for radio in (0, 1)}
    cmd("queue 0")
    second = {radio: reached(radio) for radio in (1, 0)}
    cmd("queue -1")
    check([len(first[0]), len(first[1])] == [127, 17] and all(first[radio] | second[radio] == everyone[radio] for radio in (0, 1)),
          "a group frame for all of them does not fit in a queue of 144: the next one goes first to those that had none", [len(x) for x in (*first.values(), *second.values())])
cmd("crash")
back = wait_said("RECOVERY COMPLETED", 60)
time.sleep(1)
check(back is not None and not listed(0) and not listed(1), "a crash with every place taken", (back, said()))
log()
for radio in (0, 1):
    lines = arrive_all(radio, more[radio])
    check(listed(radio) == set(more[radio]) and reading(f"sids{radio}") == 127, f"{BANDS[radio][0]}: all of them come back", (len(listed(radio)), lines[-5:]))
with open(MOST, "w") as fh:
    fh.write(str(MANY))
lines = leave_all(0, more[0][:10]) + arrive_all(0, [LATE])
check(answers(lines, LATE) == [17] and len(listed(0)) == 117, "64 again: those that are there stay, a new one is refused", (answers(lines, LATE), len(listed(0))))
lines = leave_all(0, more[0][10:64]) + arrive_all(0, [LATE])
check(answers(lines, LATE) == [0] and len(listed(0)) == MANY, "and taken once there are fewer than 64", (answers(lines, LATE), len(listed(0))))
leave_all(0, sorted(listed(0)))
leave_all(1, more[1])
check([reading("sids0"), reading("sids1")] == [0, 0] and violations() == begun, "all leave: every number is given back", (reading("sids0"), reading("sids1"), violations() - begun))
for wrong, room in (("0", 1), ("500", 127)):
    with open(MOST, "w") as fh:
        fh.write(wrong)
    arrive_all(0, more[0][:3])
    check(len(listed(0)) == min(room, 3), f"max_clients={wrong} counts as {room}", len(listed(0)))
    leave_all(0, sorted(listed(0)))
with open(MOST, "w") as fh:
    fh.write(str(MANY))

knob("refuse_sta", 1)
lines = arrive_all(0, [LATE])
check(answers(lines, LATE) == [17] and reading("sids0") == 0 and not listed(0), "a client that the firmware refuses is refused, and its number given back (A8)", (answers(lines, LATE), reading("sids0"), listed(0)))
lines = arrive_all(0, [LATE])
check(answers(lines, LATE) == [0] and listed(0) == {LATE} and violations() == begun, "and accepted when it comes back", (answers(lines, LATE), listed(0)))


def ask(times):
    """So many probe requests of a neighbour: hostapd answers for each of its three networks. Returns how many answers left."""
    frame, answer = mgmt(0x40, None, "02:cc:00:00:00:03", ie(0, b"") + ie(1, bytes([0x8C, 0x12]))).hex(), r"^MTX 0\.\d \S+ len=\d+ 5000"
    for _ in range(times):
        cmd("rxm 0 0 " + frame)
    return count(until(lambda new: count(new, answer) >= 3 * times, 3), answer)


stop(proc)
log()

print("=== management frames that wait in the chip (0047)")
begun = violations()
proc = start_hostapd(HEAD + OTHERS)
log()
state = {name: reading(name) for name in ("mgmt_full", "mgmt_lost", "mgmt_unknown")}


def since():
    return [reading(name) - state[name] for name in state]


knob("hold", 1)
arrive_all(0, [LATE])
kept = reading("mgmt_waiting")
sent = sum(ask(40) for _ in range(3))
check(kept >= 1 and sent == 360, "a frame waits for a client that sleeps, 360 others leave meanwhile", (kept, sent))
knob("hold", 0)
log()
log()
check(violations() == begun and reading("mgmt_waiting") == 0 and since() == [0, 0, 0], "it leaves as it was written, and every buffer comes back",
      (violations() - begun, reading("mgmt_waiting"), since()))
knob("hold", 2)
sent = ask(50)
check(sent == 127 and since() == [23, 0, 0] and violations() == begun, "a chip that keeps all of them: 127 leave, the next 23 are refused", (sent, since()))
knob("hold", 0)
log()
log()
sent = ask(20)
check(sent == 60 and reading("mgmt_waiting") == 0 and violations() == begun, "it goes on when they come back", (sent, reading("mgmt_waiting")))
knob("hold", 3)
sent = ask(50)
time.sleep(10.5)
leave_all(0, [LATE])
lines = arrive_all(0, [LATE])
again = [ask(40), ask(40)]
check(sent == 127 and answers(lines, LATE) == [0] and again == [120, 120], "a chip that never gives one back: after ten seconds the frames leave again", (sent, answers(lines, LATE), again))
knob("hold", 0)
stop(proc)
log()

print("=== a beacon that changes (0049)")
NETS = {"wlan0": 0, "wlan0-guest": 1, "wlan0-iot": 2}


def told(name, *orders):
    """Orders for hostapd, faster than hostapd_cli."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        if os.path.exists("/tmp/told"):
            os.unlink("/tmp/told")
        sock.bind("/tmp/told")
        sock.connect(f"/run/hostapd/{name}")
        sock.settimeout(30)
        out = []
        for order in orders:
            sock.send(order.encode())
            out.append(sock.recv(4096).decode().strip())
    return out


def change(name, mark):
    """Another beacon for this network: the mark goes in an element of its own."""
    return told(name, f"SET vendor_elements dd05001122{mark:04x}", "UPDATE_BEACON")


def marks(lines, vap):
    return [int(mark) for mark in re.findall(rf"^ON_AIR 0\.{vap} mark=(\d+)$", "\n".join(lines), re.M)]


begun = violations()
proc = start_hostapd(HEAD + re.sub(r"(?m)^(bss=.*)$", r"\1\nctrl_interface=/run/hostapd", OTHERS))
time.sleep(0.5)
log()
begin = time.time()
got = [change(name, mark) for mark in range(1, 11) for name in NETS]
took = time.time() - begin
lines = until(lambda new: all(marks(new, vap)[-1:] == [10] for vap in NETS.values()), 30)
seen = [marks(lines, vap) for vap in NETS.values()]
check(all(answer == ["OK", "OK"] for answer in got) and all(marked and marked[-1] == 10 and marked == sorted(set(marked)) for marked in seen) and violations() == begun,
      f"30 changes on 3 networks in {took:.1f} s: one at a time, the last one of each is on the air, no buffer is used again too early", (got, seen, violations() - begun))
knob("mute_beacon", 2)
change("wlan0", 11)
change("wlan0", 12)
lines = until(lambda new: marks(new, 0)[-1:] == [12], 20)
change("wlan0-iot", 13)
lines += until(lambda new: marks(new, 2)[-1:] == [13], 20)
check(marks(lines, 0) == [11, 12] and marks(lines, 2) == [13] and violations() == begun,
      "a firmware that does not say that it has taken a beacon: the next change goes after a second", lines)
knob("mute_beacon", 0)
time.sleep(1.5)
log()
knob("mute_beacon", 1)
change("wlan0-guest", 14)
change("wlan0-guest", 15)
cmd("crash")
back = wait_said("RECOVERY COMPLETED", 40)
lines = until(lambda new: marks(new, 1)[-1:] == [15], 20)
check(back is not None and marks(after_restart(lines), 1) == [15] and marks(after_restart(lines), 0) == [12] and violations() == begun,
      "a crash while a change waits: the restart brings the newest beacon", lines)
time.sleep(1)
log()
change("wlan0", 16)
lines = until(lambda new: marks(new, 0)[-1:] == [16], 20)
check(marks(lines, 0) == [16] and violations() == begun, "and the changes go on", lines)
knob("mute_beacon", 1)
change("wlan0", 17)
change("wlan0-iot", 18)
stop(proc)
lines = log()
check(count(lines, r"^REMOVE_VAP 0\.[012]$") == 3 and violations() == begun, "a network that goes while its change waits", lines)
# The guest network has the turn, a change of the home waits for it, and the guest network goes (0055)
proc = start_hostapd(HEAD + re.sub(r"(?m)^(bss=.*)$", r"\1\nctrl_interface=/run/hostapd", OTHERS))
time.sleep(1.5)
log()
knob("mute_beacon", 1)
change("wlan0-guest", 19)
change("wlan0", 20)
sh("iw dev wlan0-guest del")
lines = until(lambda new: marks(new, 0)[-1:] == [20], 5)
check(marks(lines, 0) == [20] and violations() == begun, "a network that goes while another waits for it: the change of the other goes", lines)
change("wlan0", 21)
lines = until(lambda new: marks(new, 0)[-1:] == [21], 5, 3.0)
check(marks(lines, 0) == [21] and violations() == begun, "and no older beacon comes after a newer one", lines)
knob("mute_beacon", 1)
change("wlan0", 22)
knob("crash_at", 1)
change("wlan0", 23)
back = wait_said("RECOVERY COMPLETED", 40)
lines = until(lambda new: marks(after_restart(new), 0)[-1:] == [23], 15)
check(back is not None and marks(after_restart(lines), 0) == [23] and violations() == begun, "a crash just as a change that waited goes: the restart brings that one", (back, lines))
stop(proc)
log()

print("=== a start cut by a crash, at each of its requests (0050)")
begun = violations()
country("FR")
sh("ip link set wlan1 up")
bad, cut = [], 0
for nth in range(1, 60):
    log()
    knob("crash_at", nth)
    rc, out = sh(START)
    if int(open(DBG + "crash_at").read()):
        knob("crash_at", 0)
        sh(STOP)
        if rc:
            bad.append((nth, "without a crash", rc, out))
        break
    back = wait_said("RECOVERY COMPLETED", 40)
    lines = log()
    if rc or back is None or not on_air("wlan1") or [count(after_restart(lines), rf"^{what}") for what in (r"ADD_VAP 1\.0", "ENABLE_RADIO 1", "BEACON 1", "SET_BSS 1")] != [1] * 4:
        bad.append((nth, rc, out, back, lines))
    sh(STOP)
    cut += 1
check(cut >= 8 and not bad and violations() == begun, f"cut at each of its {cut} requests: the network is on the air after the restart", (cut, violations() - begun, bad))
bad, cut = [], 0
for nth in range(6, 60):  # the last ones are its group key
    log()
    knob("crash_at", nth)
    proc = start_hostapd(HEAD + "wpa=2\nwpa_key_mgmt=WPA-PSK\nrsn_pairwise=CCMP\nwpa_passphrase=home-password\n")
    time.sleep(2)
    if int(open(DBG + "crash_at").read()):  # it asks for less than that
        knob("crash_at", 0)
        stop(proc)
        break
    cut += 1
    lines = until(lambda new: re.search(r"^SET_KEY 0\.0 (?s:.*)^SET_BSS 0\.0$|^SET_BSS 0\.0$(?s:.*)^SET_KEY 0\.0 ", "\n".join(after_restart(new)), re.M), 40, 1)
    if count(lines, "^CRASH at ") != 1 or proc.poll() is not None or not on_air("wlan0"):
        bad.append((nth, proc.poll(), on_air("wlan0"), [line.split(" key")[0] for line in lines if not line.startswith("MTX")]))
    join(0, HOME, PHONE, "Home", "home-password")
    if PHONE not in sh("iw dev wlan0 station dump")[1]:
        bad.append((nth, "no client", log()[-6:]))
    stop(proc)
check(cut >= 3 and not bad and violations() == begun, f"with hostapd, {cut} times: its network comes with its group key, and a client joins it", bad)

print("=== a change of channel that the clients follow (0075)")
GONE = "^(STA_REMOVE|STOP_VAP|REMOVE_VAP|SET_BSS|ADD_VAP|ENABLE_RADIO) "


def switch(mhz, beacons, name="wlan0"):
    return subprocess.Popen(["hostapd_cli", "-p", "/run/hostapd", "-i", name, "chan_switch", str(beacons), str(mhz), "bandwidth=20", "ht"],
                            stdout=subprocess.DEVNULL)


def where_are(names):
    return [int(re.search(r"channel (\d+)", sh(f"iw dev {name} info")[1] + "channel 0")[1]) for name in names]


begun = violations()
proc = start_hostapd(HEAD + OTHERS)
home = sid_of(associate(0, HOME, LAPTOP, "Home", False), LAPTOP)
guest = sid_of(associate(1, GUEST, PHONE, "Guest", False), PHONE)
ears = Listen(NETS)
log()
begin = time.time()
order = switch(2462, 20)
time.sleep(0.3)  # "iw dev info" would wait for the end
before = hears(*home, LAPTOP), hears(*guest, PHONE), time.time() - begin
order.wait(20)
took = time.time() - begin
lines = until(lambda new: all(count(new, rf"^BEACON 0\.{vap} ") for vap in NETS.values()), 10)
check(before[:2] == (["wlan0"], ["wlan0-guest"]) and before[2] < 2 < took and where_are(NETS) == [11] * 3 and count(lines, "^SET_CHAN 0 ") == 1
      and count(lines, "^SET_CHAN 0 .* type=2 ch=11 ms=2000 .* silent=0 ") == 1 and not count(lines, GONE)
      and (hears(*home, LAPTOP), hears(*guest, PHONE)) == (["wlan0"], ["wlan0-guest"]) and violations() == begun,
      f"twenty beacons of warning for three networks at once: the clients stay, their frames go on meanwhile and after ({took:.1f} s)", (before, took, where_are(NETS), lines))
knob("refuse_csa", 1)
switch(2412, 5).wait(20)
time.sleep(0.3)
lines = log()
knob("refuse_csa", 0)
check(where_are(NETS) == [11] * 3 and count(lines, "^SET_CHAN 0 refused") == 3 and not count(lines, GONE) and hears(*home, LAPTOP) == ["wlan0"],
      "the firmware refuses: everybody stays where they are", lines)
knob("refuse_chan", 1)
switch(2437, 5).wait(20)
lines = until(lambda new: all(count(new, rf"^BEACON 0\.{vap} ") for vap in NETS.values()), 10)
check(where_are(NETS) == [6] * 3 and count(lines, "^SET_CHAN 0 refused") == 1 and not count(lines, GONE) and violations() == begun,
      "it refuses once: the request of the next network moves all three", lines)
switch(2412, 5).wait(20)
lines = until(lambda new: all(count(new, rf"^BEACON 0\.{vap} ") for vap in NETS.values()), 10)
check(where_are(NETS) == [1] * 3 and not count(lines, GONE) and violations() == begun, "and the next change goes through", lines)
order = switch(2462, 20)
time.sleep(0.5)
cmd("crash")
order.wait(40)
wait_said("RECOVERY COMPLETED", 40)
time.sleep(3)
lines = after_restart(log())
there = where_are(NETS)
check(len(set(there)) == 1 and there[0] in (1, 11) and all(map(on_air, NETS)) and channels(lines, 0)[-1][1] == there[0] and violations() == begun,
      "a crash during the warning: the three networks come back on one channel, the one that they say", (there, lines))
stop(proc)
log()

print("=== a change of channel with another beacon interval (0052)")
proc = start_hostapd(HEAD + "beacon_int=200\n")
log()
rc, out = sh("hostapd_cli -p /run/hostapd -i wlan0 chan_switch 5 2462 bandwidth=20 ht")
lines = until(lambda new: count(new, "^SET_CHAN 0 "), 20)
check(count(lines, "^SET_CHAN 0 .* ms=1000 ") == 1 and violations() == begun, "five beacons of 200 ms: the firmware is told a second", (rc, out, lines))
stop(proc)

print("=== a client that leaves while a frame is sent to it (0051)")
proc = start_hostapd(HEAD)
sid = sid_of(associate(0, HOME, LAPTOP, "Home", False), LAPTOP)[1]
log()
path = subprocess.Popen(["sh", "-c", f"echo hold 0 {sid} 1500 > {DBG}cmd"])
lines = until(lambda new: count(new, "^HOLD "), 20)
cmd("rxm 0 0 " + mgmt(0xC0, HOME, LAPTOP, struct.pack("<H", 3)).hex())
lines += until(lambda new: count(new, "^STA_REMOVE "), 20)
lines += associate(0, HOME, VISITOR, "Home", False)
path.wait(60)
time.sleep(0.5)
seen = sh("iw dev wlan0 station dump")[1]
check(count(lines + log(), "^HELD ") == 1 and VISITOR in seen and LAPTOP not in seen and violations() == begun,
      "its entry stays what it was until the frame has gone, even if another client comes at once", (lines, seen))
stop(proc)

if GEN6B == "1" and DC == "1":
    print("=== the frames that the chip has when it stops (datapath/0025)")
    proc = start_hostapd(HEAD)

    def frames():
        return {name: reading("frames_" + name) for name in ("free", "chip", "ring", "lost", "told")}

    DEVICE = os.path.dirname(sh("find /sys/devices -name recovery_trigger")[1].strip())

    def dc_diag():
        """The same as the driver tells it in dc_diag"""
        line = re.search("^tx_frames (.*)$", open(DEVICE + "/dc_diag").read(), re.M).group(1)
        return {name: int(value) for name, value in (word.split("=") for word in line.split())}

    def again(by_hand=False):
        """A restart. The frames of before it, whether the network is back, and what the driver said of them."""
        before = frames()
        if by_hand:
            with open(DEVICE + "/recovery_trigger", "w") as trigger:
                trigger.write("1")
        else:
            cmd("crash")
        back = wait_said("RECOVERY COMPLETED", 40)
        text = sh("dmesg")[1]
        return before, back is not None and on_air("wlan0"), re.findall(r"wave600_mock: (.*frames.*)", text[text.rindex("triggering hardware fault recovery"):])

    start = frames()
    cmd("load 100")
    cmd("load 0")
    had, back, words = again()
    now = frames()
    check((had["told"], had["chip"], had["ring"]) == (32, 32, 32) and back and not words and now["told"] == 32 and now["lost"] == start["lost"] + 64,
          "without the parameter the chip has 32, and a restart loses them and those of the ring, as before", (start, had, now, words))

    set_param("tx_frames", 2048)
    again()
    start, bad = frames(), []
    knob("arrivals", 1)
    for nth in range(10):
        knob("pd_late", nth % 3 * 5)
        cmd(f"load {(1000, 2058, 3000)[nth % 3]}")
        cmd(f"sent {nth * 40}")
        had, back, words = again()
        cmd("load 0")
        cmd("sent 9216")
        now = frames()
        if not back or had["chip"] < 600 or now != start or len(words) != 2 or "are back in the switch" not in words[0] or violations() != begun:
            bad.append((nth, had, back, words, now))
    knob("arrivals", 0)
    knob("pd_late", 0)
    check(start["told"] == 2048 and not bad, "tx_frames=2048, ten restarts with frames in the chip: the switch has all of them back, and each once", (start, bad[:2], len(bad)))

    set_param("tx_frames", 8192)
    told = []
    for others in (300, 5000, 8000, 300):
        cmd(f"others {others}")
        had, back, words = again()
        told.append((frames()["told"], frames()["free"], back))
    check([one for one, _, _ in told] == [max(32, min(8192, free - 2048)) for _, free, _ in told] and told[2][0] == 32 and all(back for *_, back in told)
          and violations() == begun, "tx_frames=8192: 2048 frames always stay for the rest of the machine", told)

    set_param("tx_frames", 2048)
    again()
    start = frames()
    cmd("load 2500")
    cmd("load 0")
    line = dc_diag()
    check((line["param"], line["told"], line["held"], line["free"]) == (2048, 2048, 2080, frames()["free"]), "dc_diag says what the chip has", (line, frames()))
    had, back, words = again(by_hand=True)
    now = frames()
    check(back and had["chip"] == 2048 and reading("stops") == 1 and now["lost"] == start["lost"] and dc_diag()["back"] == line["back"] + 2080 and "2080 frames of the chip are back" in " ".join(words)
          and violations() == begun, "a restart by hand: the chip is asked to stop, and its frames are back too", (start, now, words, reading("stops")))
    text = sh("dmesg")[1]
    named = re.findall(r"restart, step (\d): .*", text[text.rindex("triggering hardware fault recovery"):])
    check(named == ["1", "2", "3", "4"], "each part of the hardware is named before it is read or written: a freeze says where (E82)", named)
    cmd("load 2500")
    cmd("load 0")
    cmd("hang")
    begin = time.time()
    had, back, words = again(by_hand=True)
    now = frames()
    check(back and had["chip"] == 2048 and reading("stops") == 1 and now["lost"] == start["lost"] + 2080 and dc_diag()["lost"] == line["lost"] + 2080 and "2080 frames of the chip are lost for the switch" in " ".join(words)
          and violations() == begun, f"a firmware that hangs has no last words: they are lost, and the driver says so ({time.time() - begin:.0f} s)", (start, now, words))
    for wrong, what in ((1, "a frame twice"), (2, "a free list without end"), (3, "something that is not a frame")):
        knob("pd_bad", wrong)
        start = frames()
        cmd("load 1500")
        had, back, words = again()
        now = frames()
        check(back and had["chip"] == 1500 and now["lost"] == start["lost"] + 1500 and "are lost" in words[0] and violations() == begun,
              f"its memory says {what}: the driver gives back none", (start, had, now, words))
    def tail():
        text = sh("dmesg")[1]
        return text[text.rindex("triggering hardware fault recovery"):]

    for wrong, told, what in ((4, 2048, "a frame counted that is nowhere"), (5, 32, "a free frame in the last place of the ring")):
        set_param("tx_frames", told)
        knob("pd_bad", 0)
        cmd("found 0")
        again()
        knob("pd_bad", wrong)
        cmd("load 2500")
        had, back, words = again()
        seen = tail()
        check(back and "they do not add up" in seen and "(-71)" in " ".join(words) and "step 4:" not in seen and violations() == begun,
              f"{what}: step 3 says so, and step 4 does not come (T228)", (had, words, seen[-400:]))
    knob("pd_bad", 0)

    print("=== the frames that have left when the chip stops, and that the switch does not have yet (datapath/0030)")

    def late(told, how, load, *then, by_hand=False, after=0):
        """A restart with three such frames. What the chip had, what the switch has lost, whether all went well, and the driver's words."""
        for name, value in (("tx_frames", told), ("tx_frames_late", how)):
            set_param(name, value)
        cmd("load 0")
        cmd("found 0")
        again()
        start = frames()
        knob("pd_after", after)
        for one in (f"load {load}", *then):
            cmd(one)
        knob("pd_early", 3)
        time.sleep(0.2)
        had, back, words = again(by_hand)
        knob("pd_early", 0)
        knob("pd_after", 0)
        cmd("others 300")
        now = frames()
        said = [line for line in tail().splitlines() if "frames of the chip" in line or "Wi-Fi restart" in line]
        return had["chip"] + had["ring"], now["lost"] - start["lost"], back and violations() == begun, "\n".join(said)

    # 50 frames, the last of which has come back with six others: 3 have left without that, and 40 are in the chip
    had, lost, well, words = late(2048, 0, 50, "sent 7")
    check(had == 43 and lost == 43 and well and "out=43, read=40 of 40, unread=0 " in words and "about to come back=3, older=0: tx_frames_late=2 would" in words,
          "as on the i29 (HWF 60, restart 6): 43 lost for 3 of them, and the driver says which", (had, lost, well, words))
    had, lost, well, words = late(2048, 2, 50, "sent 7")
    check(had == 43 and lost == 0 and well and "43 frames of the chip are back" in words, "tx_frames_late=2: the 43 are back, and each once", (had, lost, well, words))
    had, lost, well, words = late(32, 2, 64)
    check(had == 64 and lost == 0 and well and "read=29 of 29, unread=32 " in words and "64 frames of the chip are back" in words,
          "the same with frames in the ring that the chip has not read", (had, lost, well, words))
    had, lost, well, words = late(2048, 0, 43, by_hand=True)
    check(lost == 43 and well, "a restart by hand loses them too", (had, lost, well, words))
    had, lost, well, words = late(2048, 1, 43, by_hand=True)
    check(lost == 0 and well and "40 frames of the chip are back" in words and "step 3: out" not in words,
          "tx_frames_late=1: they are back before the chip is asked to stop", (had, lost, well, words))
    had, lost, well, words = late(2048, 2, 43, after=20)
    check(lost == 0 and well and "40 frames of the chip are back" in words, "they come by themselves just after the stop: none goes back twice", (had, lost, well, words))
    had, lost, well, words = late(2048, 2, 150, "sent 107", "others 9112")
    check(had == 43 and lost == 0 and well and "about to come back=3, older=" in words and "older=0" not in words and "43 frames of the chip are back" in words,
          "others have some that left long before: they are not taken for the missing ones", (had, lost, well, words))
    for how in (0, 2):
        # Everything that is free changes hands, down to the frame that came back last
        had, lost, well, words = late(2048, how, 10, "sent 7", "others 9216", "others 8000", "others 9216")
        check(had == 3 and lost == 3 and well and "they do not add up" in words,
              f"tx_frames_late={how}: others have the frames that left before. Nobody can say which are missing, and none of theirs is touched", (had, lost, well, words))
    set_param("tx_frames_late", 0)
    set_param("tx_frames", 0)
    again()
    check(frames()["told"] == 32, "without the parameter again: 32", frames())
    stop(proc)

print("=== module removal with interfaces left")
ears = None
sh(f"iw phy {phy} interface add left type __ap && ip link set left up")
errors = open(DBG + "errors").read().strip()
rc, out = sh("rmmod wave600_mock")
check(rc == 0 and "wlan" not in sh("ip link show")[1] and "left" not in sh("ip link show")[1], "module removed", out)
running = [line for line in sh("dmesg")[1].splitlines() if "VIOLATION the memory of a ring goes back while the firmware runs" in line]
check(not running, "the chip is stopped before its memory goes back (0073)", running[:1])

print("=== a sleeping client that fetches its frames: U-APSD (0074)")
ASKS = ie(221, bytes.fromhex("0050f20200012f"))  # for the four kinds of traffic, two frames at a time
for param, wanted, aired, told in (("", 1, [], ("0", "0")), ("uapsd=1", 0, [], ("0", "0")), ("uapsd=1", 1, ["0", "1"], ("f", "1"))):
    sh(f"insmod /wave600_mock.ko gen6b={GEN6B} dc={DC} {param} && ip link set wlan0 address {HOME}")
    proc = start_hostapd(HEAD + f"wmm_enabled=1\nuapsd_advertisement_enabled={wanted}\n", FIVE_AX + f"wmm_enabled=1\nuapsd_advertisement_enabled={wanted}\n")
    said_so = re.findall(r"^APSD (\d)\.0 1$", "\n".join(log()), re.M)
    got = [re.findall(rf"^STA_ADD {radio}\.0 sid=\d+ {sta} flags=\w+ apsd=(\w+)/(\d) ", "\n".join(associate(0, bssid, sta, "Home", False, radio, asks)), re.M)
           for radio, bssid in ((0, HOME), (1, FIVE)) for sta, asks in ((PHONE, ASKS), (LAPTOP, WIFI6))]
    check(sorted(said_so) == aired and got == [[told], [("0", "0")]] * 2,
          f"{param or 'not asked for'}, uapsd_advertisement_enabled={wanted}: {'announced on both bands, and the chip is told of the client that asks for it' if aired else 'neither announced nor told to the chip'}", (said_so, got))
    stop(proc)
    sh("rmmod wave600_mock")

print("=== beam forming, for a trial (0077)")
BEAMS = "vht_capab=[SU-BEAMFORMER][SOUNDING-DIMENSION-2]\nhe_su_beamformer=1\n"
TWO_G = HEAD + "ieee80211ax=1\n"
for param in ("", "beamforming=1"):
    sh(f"insmod /wave600_mock.ko gen6b={GEN6B} dc={DC} {param} && ip link set wlan0 address {HOME}")
    begun, phy5 = violations(), open("/sys/class/net/wlan1/phy80211/name").read().strip()
    told = sh(f"iw phy {phy5} info")[1]
    log()
    proc = start_hostapd(TWO_G, FIVE_AX + (BEAMS if param else ""))
    lines = log()
    bands = {radio: re.findall(rf"^BF {radio} (\d)$", "\n".join(lines), re.M) for radio in (0, 1)}
    watts = {kind: re.findall(rf"^{kind} 1 (?:\d+ )?(\d+) (\d+) (\d+) (\d+)$", "\n".join(lines), re.M) for kind in ("POWER", "POWER_BF")}
    less = [tuple(int(w) - 24 for w in limits) for limits in watts["POWER"]]
    if not param:
        check(set(bands[0] + bands[1]) == {"4"} and not watts["POWER_BF"] and "SU Beamformer" not in told and proc.poll() is None, "not asked for: nothing announced, the chip is told not to", (bands, watts, proc.poll(), lines[-8:], [line for line in open("/tmp/order.log") if re.search("rror|nvalid|not support|ailed", line)][-6:]))
    else:
        check(set(bands[0]) == {"4"} and bands[1][-1:] == ["0"] and told.count("SU Beamformer") == 2 and proc.poll() is None and on_air("wlan1"),
              "asked for: announced in Wi-Fi 5 and Wi-Fi 6, and the chip is told, on 5 GHz only", (bands, told.count("SU Beamformer"), proc.poll(), [line for line in open("/tmp/order.log") if re.search("rror|nvalid|not support|ailed", line)][-6:]))
        check(less and [tuple(map(int, limits)) for limits in watts["POWER_BF"]] == less and not count(lines, "^POWER_BF 0 "), "and a beam has 3 dB less than the limit of the channel", watts)
        # As i29-thermal does on a chip that is too hot: one antenna sends, both receive
        for mask, wanted in (("0x2 0xa", ["BF 1 4", "SET_ANTENNAS 1 tx=2 rx=a"]), ("all", ["SET_ANTENNAS 1 tx=a rx=a", "BF 1 0"])):
            answer = sh(f"iw phy {phy5} set antenna {mask}")
            seen = [line for line in log() if line.startswith(("BF ", "SET_ANT"))]
            check(seen == wanted, f"{'one antenna: no beam, before it leaves' if mask != "all" else 'both again: a beam, after it is back'}", (answer, seen, on_air("wlan1")))
        cmd("crash")
        lines = after_restart(until(lambda new: count(after_restart(new), r"^SET_BSS 1\.0$"), 40, 1))
        check(re.findall(r"^BF 1 (\d)$", "\n".join(lines), re.M) == ["4"] and not count(lines, "^POWER_BF "), "after a crash of the firmware: none any more", [line for line in lines if line.startswith(("BF", "POWER"))])
    check(violations() == begun, "and nothing out of order")
    stop(proc)
    sh("rmmod wave600_mock")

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
sh(f"insmod /wave600_mock.ko gen6b={GEN6B} dc={DC} && ip link set wlan0 up && ip link set wlan1 up")
rc, out = sh("iw dev wlan0 scan trigger freq 2412 2417 2422 2427 && iw dev wlan1 cac trigger freq 5660 && timeout -s KILL 40 rmmod wave600_mock")
left = [line for line in sh("dmesg")[1].splitlines() if re.search(r"BUG:|WARNING:|KASAN:|Oops|ODEBUG|VIOLATION the memory", line)]
check(rc == 0 and not left, "while one band scans and the other listens for radars: both end before the rings go (0070)", (rc, out, left[:3]))
for how, what in ((1, "just after a crash"), (2, "while a recovery waits for its next try")):
    rc, out = sh(f"timeout -s KILL 40 insmod /wave600_mock.ko gen6b={GEN6B} dc={DC} fail_probe={how}")
    time.sleep(7)  # the next try would have come, on memory that is no longer the driver's
    left = [line for line in sh("dmesg")[1].splitlines() if re.search(r"BUG:|WARNING:|KASAN:|Oops|ODEBUG|VIOLATION the memory", line)]
    check(rc not in (0, 137) and not left and "wlan" not in sh("ip link show")[1], f"a load that fails {what}: nothing of the driver runs afterwards", (rc, out, left[:3]))
rc, out = sh(f"timeout -s KILL 40 insmod /wave600_mock.ko gen6b={GEN6B} dc={DC} fail_map=3")
left = [line for line in sh("dmesg")[1].splitlines() if re.search(r"BUG:|WARNING:|KASAN:|Oops|ODEBUG", line)]
check(rc not in (0, 137) and not left and "wlan" not in sh("ip link show")[1], "a load that fails on a receive buffer: each buffer goes back once (0065)", (rc, out, left[:3]))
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
