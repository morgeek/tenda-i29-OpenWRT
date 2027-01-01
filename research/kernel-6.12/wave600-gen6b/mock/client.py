#!/usr/bin/env python3
"""A network that joins another access point (0078), with the real wpa_supplicant.

Runs in the test kernel (run.sh, a mode with a third word: 1:1:client). Arguments: gen6b, dc.
The access point of the neighbour is the class Ap below: beacons, authentication (open and SAE), association, the login of
WPA2 and WPA3, protected management frames, a change of channel. What the chip sends is in the log of the fake firmware, and
what the access point answers goes back by its receive rings. It is written from the standards, not from the driver.
"""
import ast
import hashlib
import hmac
import os
import re
import struct
import subprocess
import sys
import threading
import time

# The helpers of scenario.py, without its tests
WANTED = {"GEN6B", "DC", "DBG", "HOME", "GUEST", "IOT", "RSN", "failures", "HEAD", "OTHERS", "FIVE_AX", "FIVE_A", "TRIGGERED", "crashes", "PHONE", "WIFI6"}
tree = ast.parse(open("/scenario.py").read())
tree.body = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef))
             or isinstance(node, ast.Assign) and {name.id for name in ast.walk(node.targets[0]) if isinstance(name, ast.Name)} <= WANTED]
exec(compile(tree, "/scenario.py", "exec"))
read_log = log
UP, UP2 = "02:cc:00:00:00:01", "02:cc:00:00:00:02"		# access points of the neighbour
BEHIND, BEHIND2 = "02:dd:00:00:00:01", "02:dd:00:00:00:02"	# hosts behind them
OURS = "02:bb:00:00:00:07"					# a host behind us
STA = "02:50:43:00:01:01"
SECRET = "upstream-password"


# ---------------------------------------------------------------- what WPA needs
def _sbox():
    box, p, q = [0] * 256, 1, 1
    while True:
        p = p ^ (p << 1 & 0xFF) ^ (0x1B if p & 0x80 else 0)
        for shift in (1, 2, 4):
            q ^= q << shift & 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ (q << 1 | q >> 7) ^ (q << 2 | q >> 6) ^ (q << 3 | q >> 5) ^ (q << 4 | q >> 4)
        box[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    box[0] = 0x63
    return box


SBOX = _sbox()


def double(x):
    return (x << 1 ^ (0x1B if x & 0x80 else 0)) & 0xFF


def aes(key, block):
    words = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    rcon = 1
    for i in range(4, 44):
        w = list(words[-1])
        if i % 4 == 0:
            w = [SBOX[w[1]] ^ rcon, SBOX[w[2]], SBOX[w[3]], SBOX[w[0]]]
            rcon = double(rcon)
        words.append([a ^ b for a, b in zip(words[-4], w)])
    keys = [sum(words[i:i + 4], []) for i in range(0, 44, 4)]
    s = [a ^ b for a, b in zip(block, keys[0])]
    for nth in range(1, 11):
        s = [SBOX[s[(i + 4 * (i % 4)) % 16]] for i in range(16)]
        if nth < 10:
            out = []
            for c in range(0, 16, 4):
                a = s[c:c + 4]
                t = a[0] ^ a[1] ^ a[2] ^ a[3]
                out += [a[i] ^ t ^ double(a[i] ^ a[(i + 1) % 4]) for i in range(4)]
            s = out
        s = [a ^ b for a, b in zip(s, keys[nth])]
    return bytes(s)


def xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def cmac(key, data):
    def half(x):
        n = int.from_bytes(x, "big") << 1
        return (n & (1 << 128) - 1 ^ (0x87 if n >> 128 else 0)).to_bytes(16, "big")
    k1 = half(aes(key, bytes(16)))
    blocks = [data[i:i + 16] for i in range(0, len(data), 16)] or [b""]
    last = blocks.pop()
    last = xor(last, k1) if len(last) == 16 else xor((last + b"\x80").ljust(16, b"\0"), half(k1))
    state = bytes(16)
    for block in blocks + [last]:
        state = aes(key, xor(state, block))
    return state


def wrap(key, data):
    a, r = b"\xa6" * 8, [data[i:i + 8] for i in range(0, len(data), 8)]
    for j in range(6):
        for i in range(len(r)):
            b = aes(key, a + r[i])
            a, r[i] = xor(b[:8], (len(r) * j + i + 1).to_bytes(8, "big")), b[8:]
    return a + b"".join(r)


def kdf(key, label, context, size):
    return b"".join(hmac.new(key, struct.pack("<H", i + 1) + label + context + struct.pack("<H", size * 8), hashlib.sha256).digest()
                    for i in range((size + 31) // 32))[:size]


assert aes(bytes(range(16)), bytes.fromhex("00112233445566778899aabbccddeeff")).hex() == "69c4e0d86a7b0430d8cdb78070b4c55a"
assert cmac(bytes.fromhex("2b7e151628aed2a6abf7158809cf4f3c"), b"").hex() == "bb1d6929e95937287fa37d129b756746"
assert wrap(bytes(range(16)), bytes.fromhex("00112233445566778899aabbccddeeff")).hex() == "1fa68b0a8112b447aef34bd8fb5a7b829d3e862371d2cfe5"


class Sae:
    """One side of the key exchange of WPA3: group 19, hunting and pecking."""
    P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
    B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
    R = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551

    def __init__(self, password, own, peer):
        for counter in range(1, 256):
            seed = hmac.new(max(own, peer) + min(own, peer), password.encode() + bytes([counter]), hashlib.sha256).digest()
            x = int.from_bytes(kdf(seed, b"SAE Hunting and Pecking", self.P.to_bytes(32, "big"), 32), "big")
            right = (x ** 3 - 3 * x + self.B) % self.P
            y = pow(right, (self.P + 1) // 4, self.P)
            if x < self.P and y * y % self.P == right:
                self.pwe = (x, y if y & 1 == seed[-1] & 1 else self.P - y)
                break
        self.rand = int.from_bytes(os.urandom(32), "big") % self.R
        mask = int.from_bytes(os.urandom(32), "big") % self.R
        self.scalar = (self.rand + mask) % self.R
        x, y = self.times(mask, self.pwe)
        self.element = (x, self.P - y)

    def add(self, a, b):
        if a is None or b is None:
            return a or b
        if a[0] == b[0]:
            if (a[1] + b[1]) % self.P == 0:
                return None
            slope = (3 * a[0] * a[0] - 3) * pow(2 * a[1], -1, self.P)
        else:
            slope = (b[1] - a[1]) * pow(b[0] - a[0], -1, self.P)
        x = (slope * slope - a[0] - b[0]) % self.P
        return x, (slope * (a[0] - x) - a[1]) % self.P

    def times(self, n, point):
        out = None
        while n:
            if n & 1:
                out = self.add(out, point)
            point, n = self.add(point, point), n >> 1
        return out

    @staticmethod
    def put(scalar, element):
        return b"".join(n.to_bytes(32, "big") for n in (scalar, *element))

    def commit(self, body):
        """What the other side has said, without the group. Returns our half."""
        self.peer = body[:96]
        scalar, x, y = (int.from_bytes(body[i:i + 32], "big") for i in (0, 32, 64))
        k = self.times(self.rand, self.add(self.times(scalar, self.pwe), (x, y)))[0].to_bytes(32, "big")
        both = ((self.scalar + scalar) % self.R).to_bytes(32, "big")
        keys = kdf(hmac.new(bytes(32), k, hashlib.sha256).digest(), b"SAE KCK and PMK", both, 64)
        self.kck, self.pmk, self.pmkid = keys[:32], keys[32:], both[:16]
        return struct.pack("<H", 19) + self.put(self.scalar, self.element)

    def confirm(self, body):
        """Is it right? Returns ours."""
        own = self.put(self.scalar, self.element)
        right = hmac.new(self.kck, body[:2] + self.peer + own, hashlib.sha256).digest()
        return (b"\1\0" + hmac.new(self.kck, b"\1\0" + own + self.peer, hashlib.sha256).digest()) if body[2:34] == right else None


# ---------------------------------------------------------------- the access point of a neighbour
def centre(chan):
    return next(low + 6 for low in (36, 52, 100, 116, 132, 149) if low <= chan < low + 16)


class Ap:
    """akm: 0 open, 2 WPA2, 6 WPA2 with SHA-256, 8 WPA3. wifi: 4, 5 or 6. wide: 40 MHz and more, on 5 GHz."""

    def __init__(self, ssid, bssid, radio=1, chan=36, akm=2, pmf=False, wifi=6, wide=True, interval=100):
        self.ssid, self.bssid, self.radio, self.chan, self.akm, self.pmf = ssid, mac(bssid), radio, chan, akm, pmf
        self.wifi, self.wide, self.interval = wifi, wide and radio == 1, interval
        self.on, self.hands_over, self.quiet = True, True, False
        self.psk = hashlib.pbkdf2_hmac("sha1", SECRET.encode(), ssid.encode(), 4096, 32)
        self.pmks, self.csa, self.sae, self.next = {}, None, None, 0
        self.no_login = False		# it takes the association and says nothing more
        self.gtk, self.gtk_nr, self.igtk = os.urandom(16), 1, os.urandom(16)
        self.data, self.requests, self.asked, self.faults = [], [], [], []
        self.forget()

    def forget(self):
        self.sta, self.vap, self.open, self.ptk, self.left, self.replay, self.last = None, None, False, None, None, 0, None

    def rsn(self):
        suite = b"\0\x0f\xac"
        out = b"\1\0" + suite + b"\4\1\0" + suite + b"\4\1\0" + suite + bytes([self.akm]) + (b"\xc0\0" if self.pmf else b"\0\0")
        return ie(48, out + (b"\0\0" + suite + b"\6" if self.pmf else b""))

    def rates(self):
        if self.radio:
            return ie(1, bytes.fromhex("8c129824b048606c"))
        return ie(1, bytes.fromhex("82848b960c121824")) + ie(50, bytes.fromhex("3048606c"))

    def abilities(self):
        out = ie(45, struct.pack("<HB", 0x09EF if self.wide else 0x002C, 0x17) + b"\xff\xff" + bytes(14) + bytes(7))
        out += ie(61, bytes([self.chan, (5 if self.chan // 4 % 2 else 7) if self.wide else 0]) + bytes(20))
        if self.radio and self.wifi > 4:
            out += ie(191, struct.pack("<IHHHH", 0x0FC339B2, 0xFFFA, 0, 0xFFFA, 0))
            out += ie(192, bytes([1, centre(self.chan), 0] if self.wide else [0, 0, 0]) + b"\xfc\xff")
        if self.wifi > 5:
            out += ie(255, bytes([35]) + bytes.fromhex("050018001200" "0420020000000000000000") + b"\xfa\xff\xfa\xff")
            out += ie(255, bytes([36, 0, 0, 0, 5]) + b"\xfc\xff")
        return out

    def beacon(self, kind=0x80, to=b"\xff" * 6):
        capab = 1 | (0x10 if self.akm else 0) | (0x100 if self.radio else 0x400)
        out = struct.pack("<HH", kind, 0) + to + self.bssid * 2 + b"\0\0" + struct.pack("<QHH", int(time.time() * 1e6), self.interval, capab)
        out += ie(0, self.ssid.encode()) + self.rates()
        if not self.radio:
            out += ie(3, bytes([self.chan]))
        if kind == 0x80:
            out += ie(5, bytes([0, 2, 0, 0]))
        if self.csa:
            mode, chan, count = self.csa
            out += ie(37, bytes([mode, chan, count]))
            if self.wide:
                out += ie(62, bytes([1 if chan // 4 % 2 else 3])) + ie(196, ie(194, bytes([1, centre(chan), 0])))
        if self.akm:
            out += self.rsn()
        return out + self.abilities() + ie(221, WMM)

    def manage(self, kind, body, protected=False):
        """protected: the chip has deciphered it, and leaves the header of the cipher"""
        fc = kind | (0x4000 if protected else 0)
        head = struct.pack("<HH", fc, 0) + self.sta + self.bssid * 2 + b"\0\0"
        self.answer = f"rxm {self.radio} {self.vap} " + (head + (bytes(8) if protected else b"") + body).hex()
        cmd(self.answer)

    def time(self, tuned, scanning):
        """Its clock goes on, whoever listens: a busy computer makes its beacons late, and its change of channel does not wait for us"""
        while self.on and time.time() >= self.next:
            self.next = (self.next if time.time() < self.next + 5 else time.time()) + self.interval * 0.001024
            if self.csa and self.csa[2] == 0:
                self.chan, self.csa = self.csa[1], None
            if tuned == self.chan and (self.hands_over or scanning or self.csa):
                cmd(f"rxm {self.radio} 0 " + self.beacon().hex())
            if self.csa:
                self.csa = (self.csa[0], self.csa[1], self.csa[2] - 1)

    def hears(self, ring, vap, to, d):
        if not self.on:
            return
        if ring == "MTX" and d[:2] in (b"\x40\0", b"\0\0", b"\x20\0", b"\xb0\0", b"\xc0\0", b"\xa0\0", b"\xd0\0", b"\xd0\x40"):
            self.managed(d[0], vap, d)
        elif to.startswith("sid") and self.sta == d[6:12] and d[12:14] == b"\x88\x8e":
            self.login(d[14:])
        elif to.startswith("sid") and self.sta and vap == self.vap:
            self.data.append(d)

    def managed(self, kind, vap, d):
        sta, body = d[10:16], d[24:]
        if kind == 0x40:
            if d[4:10] in (b"\xff" * 6, self.bssid) and body[2:2 + body[1]] in (b"", self.ssid.encode()) and not self.quiet:
                self.asked.append(time.time())
                cmd(f"rxm {self.radio} 0 " + self.beacon(0x50, sta).hex())
            return
        if d[4:10] != self.bssid or self.quiet:
            return
        # Our answer was late, and it has asked once more: a real access point knows it by the number of the frame
        if kind in (0xB0, 0x00, 0x20):
            if self.last == (kind, sta, body):
                return cmd(self.answer)
            self.last = None
        if kind == 0xB0:
            self.authenticate(vap, sta, *struct.unpack("<HHH", body[:6]), body[6:])
            self.last = (kind, sta, body)
        elif kind in (0x00, 0x20) and sta == self.sta:
            self.requests.append(body[4:] if kind == 0 else body[10:])
            self.open, self.ptk = False, None
            rsn = cut(self.requests[-1]).get(48, b"")
            if self.akm == 8:
                at = 2 + 4 + 2 + 4 + 2 + 4 + 2
                ids = [rsn[at + 2 + 16 * n:][:16] for n in range(rsn[at] if len(rsn) > at + 2 else 0)]
                self.pmk = next((self.pmks[i] for i in ids if i in self.pmks), self.sae.pmk if self.sae else None)
            else:
                self.pmk = self.psk
            self.manage(0x10, struct.pack("<HHH", 0x11, 0, 0xC001) + self.rates() + self.abilities() + ie(221, WMM))
            self.last = (kind, sta, body)
            if self.akm and not self.no_login:
                self.anonce = os.urandom(32)
                self.ask(0x0088, nonce=self.anonce)
        elif kind in (0xC0, 0xA0) and sta == self.sta:
            self.forget()
            self.left = struct.unpack("<H", body[:2])[0]
        elif kind == 0xD0 and body[:1] == b"\x08":
            self.asked.append(body)
            if body[1] == 0:
                self.manage(0xD0, b"\x08\x01" + body[2:4], protected=True)

    def authenticate(self, vap, sta, alg, step, status, rest):
        if step == 1:
            self.forget()
        self.sta, self.vap = sta, vap
        if alg == 0:
            return self.manage(0xB0, struct.pack("<HHH", 0, 2, 0))
        if step == 1:
            self.sae = Sae(SECRET, self.bssid, sta)
            return self.manage(0xB0, struct.pack("<HHH", 3, 1, 0) + self.sae.commit(rest[2:]))
        ours = self.sae.confirm(rest)
        if ours:
            self.pmks[self.sae.pmkid] = self.sae.pmk
        self.manage(0xB0, struct.pack("<HHH", 3, 2, 0 if ours else 1) + (ours or b""))

    def mic(self, frame):
        frame = frame[:81] + bytes(16) + frame[97:]
        return hmac.new(self.ptk[:16], frame, hashlib.sha1).digest()[:16] if self.akm == 2 else cmac(self.ptk[:16], frame)

    def ask(self, info, data=b"", nonce=bytes(32)):
        """One EAPOL-Key frame to the client"""
        self.replay += 1
        if info & 0x1000:
            data += (b"\xdd" + bytes(-(len(data) + 1) % 8)) if len(data) % 8 or len(data) < 16 else b""
            data = wrap(self.ptk[16:32], data)
        info |= {2: 2, 6: 3, 8: 0}[self.akm]
        frame = struct.pack(">BHHQ", 2, info, 16 if info & 8 else 0, self.replay) + nonce + bytes(32)
        frame = struct.pack(">BBH", 2, 3, len(frame) + 18 + len(data)) + frame + bytes(16) + struct.pack(">H", len(data)) + data
        if info & 0x100:
            frame = frame[:81] + self.mic(frame) + frame[97:]
        cmd(f"rxe {self.radio} {self.vap} " + (self.sta + self.bssid + b"\x88\x8e" + frame).hex())

    def groups(self):
        out = ie(221, b"\0\x0f\xac\1" + bytes([self.gtk_nr, 0]) + self.gtk)
        return out + (ie(221, b"\0\x0f\xac\x09\4\0" + bytes(6) + self.igtk) if self.pmf else b"")

    def login(self, d):
        info, = struct.unpack(">H", d[5:7])
        if info & 0x1000:
            self.faults.append("ciphered login frame")
        if info & 0x0008 and not info & 0x0200:		# 2 of 4
            pair = b"".join(sorted((self.bssid, self.sta))) + b"".join(sorted((self.anonce, d[17:49])))
            if self.akm == 2:
                self.ptk = b"".join(hmac.new(self.pmk, b"Pairwise key expansion\0" + pair + bytes([i]), hashlib.sha1).digest() for i in range(3))[:48]
            else:
                self.ptk = kdf(self.pmk, b"Pairwise key expansion", pair, 48)
            if d[81:97] != self.mic(d):
                self.ptk = None
                self.faults.append("wrong password")
                return self.manage(0xC0, struct.pack("<H", 15))
            said = ie(48, cut(self.requests[-1]).get(48, b""))
            if d[99:99 + len(said)] != said:
                self.faults.append("the RSN element of the login is not the one of the association")
            self.ask(0x13C8, self.rsn() + self.groups(), self.anonce)
        elif d[81:97] != self.mic(d):
            self.faults.append("login frame with a wrong MIC")
        elif info & 0x0008:					# 4 of 4
            self.open = True
        else:
            self.gtk_taken = self.gtk

    def new_group(self):
        self.gtk, self.gtk_nr = os.urandom(16), 3 - self.gtk_nr
        self.ask(0x1380, self.groups())


WMM = bytes.fromhex("0050f2020101" "8500" "03a40000" "27a40000" "42435e00" "62322f00")


def cut(elements):
    """{number: data}, 256 and more for those with an extended number"""
    out = {}
    while len(elements) > 1 and len(elements) >= 2 + elements[1]:
        nr, data = elements[0], elements[2:2 + elements[1]]
        if nr == 255:
            nr, data = 256 + data[0], data[1:]
        out.setdefault(nr, data)
        elements = elements[2 + elements[1]:]
    return out


class Air(threading.Thread):
    """Between the chip and the access points of the neighbours: who reads the log of the chip."""

    def __init__(self):
        super().__init__(daemon=True)
        self.lines, self.taken, self.turns, self.lock = [], 0, 0, threading.Lock()
        self.aps, self.tuned, self.scans, self.over = [], {}, {}, False

    def run(self):
        while not self.over:
            try:
                new = read_log()
            except OSError:			# the module is not there
                new = []
                time.sleep(0.1)
            with self.lock:
                self.lines += new
                self.turns += 1
            try:
                for line in new:
                    self.look(line)
                for one in list(self.aps):
                    one.time(self.tuned.get(one.radio), self.scans.get(one.radio))
            except OSError:
                pass
            time.sleep(0.01)

    def look(self, line):
        if line == "RESET":
            self.tuned, self.scans = {}, {}
        found = re.match(r"SET_CHAN (\d) low=.* type=(\d) ch=(\d+)", line)
        if found:
            self.tuned[int(found[1])], self.scans[int(found[1])] = int(found[3]), found[2] == "1"
        found = re.match(r"(MTX|TX|DCTX) (\d)\.(\d+) (\w+) len=\d+ (\w+)$", line)
        for one in list(self.aps) if found else ():
            if one.radio == int(found[2]) and self.tuned.get(one.radio) == one.chan:
                one.hears(found[1], int(found[3]), found[4], bytes.fromhex(found[5]))

    def mark(self):
        """Where the log is now: what the chip has been asked up to this moment is before it"""
        turn, end = self.turns, time.time() + 10
        while self.turns < turn + 2 and time.time() < end:
            time.sleep(0.005)
        return len(self.lines)

    def take(self):
        """The lines since the last call, those of this moment with them"""
        self.mark()
        with self.lock:
            out, self.taken = self.lines[self.taken:], len(self.lines)
        return out


air = Air()


def log():
    return air.take()


def so(done, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        if done():
            return True
        time.sleep(0.1)
    return bool(done())


def no_fault():
    """Rules of the chip that were broken since the last call, with the words of the fake firmware"""
    global rules
    words = re.findall(r"VIOLATION .*", sh("dmesg")[1])
    new, rules = words[rules:], len(words)
    return new


rules = 0


# ---------------------------------------------------------------- our side
def supplicant(*networks, name="sta0", extra=""):
    with open("/tmp/wpa.conf", "w") as fh:
        fh.write("ctrl_interface=/run/wpa\n" + extra + "".join(f"network={{\n{text}\n}}\n" for text in networks))
    proc = subprocess.Popen(["wpa_supplicant", "-d", "-D", "nl80211", "-i", name, "-c", "/tmp/wpa.conf", "-f", "/tmp/wpa.log"])
    so(lambda: os.path.exists(f"/run/wpa/{name}"), 20)
    return proc


def wpa(order, name="sta0"):
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        if os.path.exists("/tmp/wpa.sock"):
            os.unlink("/tmp/wpa.sock")
        sock.bind("/tmp/wpa.sock")
        sock.settimeout(20)
        try:
            sock.connect(f"/run/wpa/{name}")
            sock.send(order.encode())
            return sock.recv(8192).decode().strip()
        except OSError as error:
            return f"FAIL {error}"


def state():
    return (re.findall(r"^wpa_state=(\w+)", wpa("STATUS"), re.M) or ["none"])[0]


def joined(one, seconds=40):
    """Connected on both sides"""
    return so(lambda: state() == "COMPLETED" and one.sta == mac(STA) and (one.open or not one.akm), seconds)


def network(one, freq=None, more=""):
    """The lines of wpa_supplicant.conf for this access point"""
    keys = {0: "key_mgmt=NONE", 2: f'key_mgmt=WPA-PSK\npsk="{SECRET}"', 6: f'key_mgmt=WPA-PSK-SHA256\npsk="{SECRET}"', 8: f'key_mgmt=SAE\npsk="{SECRET}"'}
    base = 5000 if one.radio else 2407
    return f'ssid="{one.ssid}"\n{keys[one.akm]}\nieee80211w={2 if one.pmf else 0}\nscan_freq={freq or base + 5 * one.chan}\n{more}'


def sid_of_ap(one):
    found = re.findall(rf"^STA_ADD {one.radio}\.{one.vap} sid=(\d+) {one.bssid.hex(':')} ", "\n".join(air.lines), re.M)
    return int(found[-1]) if found else 0


def comes(one, dst=None, src=BEHIND, sid=None):
    """A frame from behind the access point, for us or for everybody. Returns the interfaces that got it."""
    frame = mac(dst or "ff:ff:ff:ff:ff:ff") + mac(src) + b"\x88\xb5" + b"from behind".ljust(60, b".")
    sid = sid_of_ap(one) if sid is None else sid
    if DC == "1":
        cmd(f"dc 9 {(0 if one.radio else 1 << 11) | one.vap << 8 | sid} {frame.hex()}")
    else:
        cmd(f"rx {one.radio} {one.vap} {sid} {frame.hex()}")
    return ears.heard()


def goes(one, dst, src=STA, name="sta0"):
    """A frame of ours, or of a host behind us. Returns what the access point got."""
    before = len(one.data)
    with socket.socket(socket.AF_PACKET, socket.SOCK_RAW) as sock:
        sock.bind((name, 0))
        sock.send(mac(dst) + mac(src) + b"\x88\xb5" + b"from us".ljust(46, b"."))
    so(lambda: len(one.data) > before, 1)
    return [(d[:6].hex(":"), d[6:12].hex(":")) for d in one.data[before:]]


EVERYBODY = "ff:ff:ff:ff:ff:ff"
# It begins to connect, where a scan only has a VAP
TRIES = r"^SET_BSS 1\.[1-6]|^MTX 1\.\d unknown\d+ len=\d+ b000"


def both_ways(one, name="sta0"):
    """What is wrong with the traffic: nothing, []"""
    wrong = []
    for dst, sid in ((STA, None), (None, None), (None, 0xFF)):
        got = comes(one, dst, sid=sid)
        if got != [name]:
            wrong.append(("in", dst, sid, got))
    for dst in (BEHIND, EVERYBODY):
        got = goes(one, dst, name=name)
        if got != [(dst, STA)]:
            wrong.append(("out", dst, got))
    return wrong


def add(radio, name="sta0", more=""):
    phy = open(f"/sys/class/net/wlan{radio}/phy80211/name").read().strip()
    rc, out = sh(f"iw phy {phy} interface add {name} type managed {more} && ip link set {name} address {STA} && ip link set {name} up")
    return rc, out


def end(proc, name="sta0"):
    proc.terminate()
    proc.wait(30)
    return sh(f"iw dev {name} del")


def order(lines, *patterns):
    """Places of the first line with each pattern: must go up"""
    return [next((i for i, line in enumerate(lines) if re.search(p, line)), -1) for p in patterns]


def leaves(one, how, seconds=20):
    """The connection ends after this, and the firmware has none of it any more"""
    since = air.mark()
    how()
    ok = so(lambda: count(air.lines[since:], rf"^REMOVE_VAP {one.radio}\.[0-6]$"), seconds)
    one.forget()
    return ok


def numbers():
    return [int(open(DBG + f"sids{radio}").read()) for radio in (0, 1)]


# ---------------------------------------------------------------- the tests
os.makedirs("/run/hostapd", exist_ok=True)
with open("/lib/firmware/regulatory.db", "wb") as fh:
    fh.write(regdb())
print(f"=== gen6b={GEN6B} dc={DC}: a network that joins another access point")
rc, out = sh(f"insmod /wave600_mock.ko gen6b={GEN6B} dc={DC} && ip link set wlan0 address {HOME}")
sh("iw reg reload")
country("FR")
air.start()
FIVE = open("/sys/class/net/wlan1/address").read().strip()
phy5 = open("/sys/class/net/wlan1/phy80211/name").read().strip()
combos = re.findall(r"#\{ (\S+) \} <= (\d)", sh(f"iw phy {phy5} info")[1])
check(combos == [("AP", "7"), ("managed", "1")], "seven networks and one client on each radio, as announced", combos)
first, second = add(1), sh(f"iw phy {phy5} interface add sta1 type managed")
check(first[0] == 0 and second[0] != 0 and "sta1" not in sh("iw dev")[1], "one client network for each radio", (first, second))
rc, out = sh("iw dev sta0 set type __ap")
check(rc != 0, "its type does not change while it is up", out)
sh("ip link set sta0 down")
rcs = [sh(f"iw dev sta0 set type {kind}")[0] for kind in ("__ap", "managed", "__ap", "managed")]
check(rcs == [0] * 4 and sh("ip link set sta0 up")[0] == 0, "and does when it is down", rcs)
ears = Listen(("sta0", "wlan1"))
check(not count(log(), "ADD_VAP|ENABLE_RADIO|SET_BSS") and not no_fault(), "the firmware hears nothing of it yet")

print("=== WPA2 on 5 GHz, Wi-Fi 6")
up = Ap("Upstream", UP)
air.aps = [up]
proc = supplicant(network(up))
ok = joined(up)
lines = log()
check(ok, "connected", (state(), up.faults, open("/tmp/wpa.log").read()[-700:]))
places = order(lines, r"^ADD_VAP 1\.\d \S+ vsta$", r"^SET_BSS 1\.", r"^BEACON_INTERVAL 1\.\d 100$", r"^MTX 1\.\d unknown\d+ len=\d+ b000",
               rf"^STA_ADD 1\.\d sid=\d+ {UP} ", r"^SET_KEY 1\.\d sid=\w+ idx=0 ", r"^SET_KEY 1\.\d sid=\w+ idx=1 .* of the access point", r"^PORT_OPEN 1\.")
check(places == sorted(places) and places[0] >= 0, "the messages of Intel's driver, in its order", (places, lines[-40:]))
check(channels(lines)[-1] == (0, 36) and count(lines, r"^SET_CHAN 1 low=36 width=2 type=0 ch=36 ms=\d+ radar=0"), "on its channel, as wide as it is", channels(lines))
asked_for = cut(up.requests[-1])
check(asked_for.get(0) == b"Upstream" and {1, 45, 48, 191, 256 + 35} <= set(asked_for) and 221 in asked_for and up.faults == [],
      "the request: name, rates, RSN, WMM, Wi-Fi 4, 5 and 6", (sorted(asked_for), up.faults))
out = sh("iw dev sta0 link; iw dev sta0 info")[1]
check("Connected to " + UP in out and "SSID: Upstream" in out and "channel 36 (5180 MHz), width: 80 MHz" in out, "iw says where it is connected", out)
wrong = both_ways(up)
check(wrong == [], "frames in both directions, for one and for everybody, whatever number the chip gives to those of a group", wrong)
check(goes(up, BEHIND, src=OURS) == [] and goes(up, EVERYBODY, src=OURS) == [], "with three addresses nothing of a host behind us goes out")
check(comes(up, src=STA) == [], "a frame of ours that the access point sends to everybody does not come back")
if DC == "1":
    cmd(f"dc 9 {7 << 8 | 128} " + (b"\xff" * 6 + mac(BEHIND) + b"\x88\xb5" + bytes(60)).hex())
    check(ears.heard() == [], "a frame of another VAP does not come out of it")
up.new_group()
check(so(lambda: getattr(up, "gtk_taken", None) == up.gtk, 20) and count(log(), rf"^SET_KEY 1\.\d sid=\w+ idx={up.gtk_nr} key={up.gtk[:4].hex()} of the access point") == 1,
      "a new key for the groups", up.faults)
known = received("sta0", UP)
comes(up, STA)
check(received("sta0", UP)[0] == known[0] + 1 and signal_of("sta0", UP) is not None, "the counters and the signal of the access point", (known, received("sta0", UP)))
faults = no_fault()
check(not faults, "no rule of the chip broken", faults)

print("=== it stays, or not")
rc, out = sh("iw dev sta0 scan freq 5180 5200 5220 5240", 60)
check(rc == 0 and UP in out and state() == "COMPLETED" and both_ways(up) == [], "a scan while connected", (rc, out[-300:], state()))
up.hands_over = False
quiet = time.time()
time.sleep(9)
check(state() == "COMPLETED" and len(up.asked) and max(up.asked) > quiet, "no beacons for a while: it asks, and stays", (state(), up.asked[-3:], quiet))
gone = leaves(up, lambda: setattr(up, "on", False))
took = time.time() - quiet
lines = log()
check(gone and state() != "COMPLETED" and count(lines, r"^STA_REMOVE 1\.") == 1 and count(lines, r"^REMOVE_VAP 1\.[0-6]$") == 1 and numbers() == [0, 0],
      "no answer either: it is gone", (state(), took, [line for line in lines if "REMOVE" in line], numbers()))
up.on, up.hands_over = True, True
check(joined(up, 60) and both_ways(up) == [], "connected again when it is back", state())
gone = leaves(up, lambda: up.manage(0xC0, struct.pack("<H", 3)))
check(gone and joined(up, 60) and both_ways(up) == [], "sent away, and back", (gone, state()))
leaves(up, lambda: setattr(up, "on", False))
up.on, up.hands_over = True, False
log()
again = joined(up, 60)
time.sleep(8)
lines = log()
check(again and state() == "COMPLETED" and not count(lines, r"^STA_REMOVE ") and both_ways(up) == [],
      "a firmware that never hands over its beacons: silence says nothing, and the connection stays", (again, state()))
up.hands_over = True
faults = no_fault()
check(not faults, "no rule of the chip broken", faults)

print("=== the firmware stops")
cmd("crash")
up.forget()
back = wait_said("RECOVERY COMPLETED", 60)
check(back is not None and joined(up, 60) and both_ways(up) == [] and numbers() == [0, 1], "connected again after a restart of the firmware", (back, state(), numbers()))
bad, nth = [], 0
while nth < 60:
    nth += 1
    wpa("DISCONNECT")
    so(lambda: state() in ("DISCONNECTED", "INACTIVE"), 10)
    up.forget()
    knob("crash_at", nth)
    sh("dmesg -c >> /tmp/dmesg.all")
    rules = crashes = 0
    wpa("RECONNECT")
    wrong = (not joined(up, 90), both_ways(up), no_fault()[:2])
    if any(wrong):
        bad.append((nth, state(), re.findall(r"CRASH at \w+", "\n".join(air.lines))[-1:], wrong))
    if int(open(DBG + "crash_at").read()):	# the connection has asked for less than that
        break
knob("crash_at", 0)
check(not bad and nth > 12, f"stopped at each of the {nth - 1} requests of a connection: it ends by being there", bad[:4])

print("=== the access point changes its channel")
log()
up.csa = (1, 44, 5)
moved = so(lambda: up.chan == 44 and air.tuned.get(1) == 44, 20)
time.sleep(1)
lines = log()
check(moved and state() == "COMPLETED" and channels(lines) == [(0, 44)] and not count(lines, r"^(STA_REMOVE|REMOVE_VAP) 1\.") and both_ways(up) == [],
      "followed, without a new connection", (state(), channels(lines), both_ways(up)))
check("channel 44 (5220 MHz), width: 80 MHz" in sh("iw dev sta0 info")[1], "iw says the new one", sh("iw dev sta0 info")[1])
up.csa = (0, 36, 3)
check(so(lambda: up.chan == 36 and air.tuned.get(1) == 36, 20) and both_ways(up) == [], "and back", state())

print("=== with networks of our own")
log()
own = start_hostapd(FIVE_AX + "ctrl_interface=/run/hostapd\n")
lines = log()
check(on_air("wlan1") and state() == "COMPLETED" and not count(lines, r"^STA_REMOVE ") and both_ways(up) == [], "one on the same channel, as wide", (lines[-12:], state()))
ears = Listen(("sta0", "wlan1"))
phone = associate(0, FIVE, PHONE, "Home", False, 1, WIFI6)
sid = re.findall(rf"^STA_ADD 1\.0 sid=(\d+) {PHONE} ", "\n".join(phone), re.M)
mine = receive(0, int(sid[0]), PHONE, radio=1) if sid else None
down = send("wlan1", PHONE)
check(mine == ["wlan1"] and len(down) == 1 and comes(up) == ["sta0"] and both_ways(up) == [], "each has its own frames", (sid, mine, down))
if DC == "1":
    check(receive(0, int(sid[0]), BEHIND, radio=1) == [], "a stranger in our network does not come out at the client")
cmd("crash")
up.forget()
back = wait_said("RECOVERY COMPLETED", 60)
check(back is not None and on_air("wlan1") and joined(up, 60) and both_ways(up) == [], "both are back after a restart of the firmware", (back, state(), on_air("wlan1")))
for chan in 44, 36:
    log()
    up.csa = (0, chan, 8)
    time.sleep(0.2)
    told("wlan1", f"CHAN_SWITCH 5 {5000 + 5 * chan} sec_channel_offset=1 center_freq1=5210 bandwidth=80 ht vht he")
    moved = so(lambda: up.chan == chan and air.tuned.get(1) == chan, 20)
    time.sleep(1.5)
    lines = log()
    check(moved and state() == "COMPLETED" and on_air("wlan1") and channels(lines) == [(2, chan)] and not count(lines, r"^(STA_REMOVE|REMOVE_VAP) 1\.")
          and both_ways(up) == [] and f"channel {chan} " in sh("iw dev sta0 info")[1],
          f"both go to channel {chan}: one message, and the client is there", (moved, state(), channels(lines), both_ways(up)))
log()
stop(own)
check(state() == "COMPLETED" and both_ways(up) == [] and "channel 36 (5180 MHz), width: 80 MHz" in sh("iw dev sta0 info")[1], "ours stops: the client stays", state())
own = start_hostapd(FIVE_AX + "ctrl_interface=/run/hostapd\n")
there = on_air("wlan1")
log()
up.csa = (0, 44, 40)	# four seconds
time.sleep(1)
stop(own)
waits = up.chan == 36
moved = so(lambda: up.chan == 44 and air.tuned.get(1) == 44, 20)
time.sleep(1.5)
lines = log()
check(there and waits and moved and state() == "COMPLETED" and channels(lines) == [(0, 44)] and both_ways(up) == [] and "channel 44 (5220 MHz), width: 80 MHz" in sh("iw dev sta0 info")[1],
      "ours stops while the access point announces another channel: the client follows alone", (there, waits, moved, state(), channels(lines)))
up.csa = (0, 36, 3)
check(so(lambda: up.chan == 36 and air.tuned.get(1) == 36, 20) and both_ways(up) == [], "and comes back", state())
own = start_hostapd(FIVE_AX.replace("channel=36", "channel=52").replace("idx=42", "idx=58"), wait=8)
check(not on_air("wlan1") and state() == "COMPLETED" and air.tuned.get(1) == 36 and both_ways(up) == [], "one on another channel does not start, and the client stays", state())
stop(own)
log()
narrow = FIVE_A.replace("hw_mode=a", "hw_mode=a\nieee80211n=1")
own = start_hostapd(narrow, wait=6)
stop(own)
again = joined(up, 60)
own = start_hostapd(narrow)
lines = log()
less = cut(up.requests[-1])
check(again and on_air("wlan1") and state() == "COMPLETED" and not {191, 256 + 35} & set(less) and not less[45][0] & 2 and both_ways(up) == [],
      "one of 20 MHz: the client connects again with no more than that, and then it starts", (again, on_air("wlan1"), state(), sorted(less)))
stop(own)
wpa("DISCONNECT")
so(lambda: state() == "DISCONNECTED", 10)
own = start_hostapd(FIVE_AX.replace("channel=36", "channel=44"))
log()
wpa("RECONNECT")
time.sleep(12)
lines = log()
check(on_air("wlan1") and state() != "COMPLETED" and not count(lines, TRIES) and not [c for c in channels(lines) if c[0] != 1 and c[1] != 44],
      "ours on another channel than the access point: no connection, and ours stays where it is", (on_air("wlan1"), state(), channels(lines)[-6:], [line for line in lines if "VAP" in line]))
stop(own)
check(joined(up, 60), "ours is gone: connected", state())
faults = no_fault()
check(not faults, "no rule of the chip broken", faults)
log()
rc = end(proc)
lines = log()
check(so(lambda: up.left is not None, 5) and rc[0] == 0 and count(lines, r"^STOP_VAP 1\.[0-6]$") == 1 and count(lines, r"^REMOVE_VAP 1\.[0-6]$") == 1 and numbers() == [0, 0],
      "the end: the access point is told, and nothing stays in the firmware", (up.left, rc, lines[-10:], numbers()))

print("=== four addresses")
up = Ap("Upstream", UP)
air.aps = [up]
add(1, more="4addr on")
ears = Listen(("sta0", "wlan1"))
log()
proc = supplicant(network(up))
check(joined(up) and both_ways(up) == [], "connected", state())
flags = re.findall(r"^STA_ADD 1\.\d sid=\d+ \S+ flags=(\w+)", "\n".join(air.lines), re.M)[-1]
wds = re.findall(r"^JOINED 1\.\d wds=(\d)", "\n".join(air.lines), re.M)[-1]
check(int(flags, 16) & 1 and wds == "1", "the firmware knows it", (flags, wds))
check(goes(up, BEHIND, src=OURS) == [(BEHIND, OURS)] and goes(up, EVERYBODY, src=OURS) == [(EVERYBODY, OURS)], "frames of a host behind us go out")
check(comes(up, src=OURS) == [] and comes(up, src=STA) == [] and comes(up, src=BEHIND) == ["sta0"], "what the access point sends back of it is for nobody")
time.sleep(2.5)
check(comes(up, src=OURS) == ["sta0"], "the host has moved to the other side: later its frames come in")
end(proc)

print("=== WPA3, and protected management frames")
add(1)
ears = Listen(("sta0", "wlan1"))
for akm, what in ((6, "WPA2 with SHA-256"), (8, "WPA3")):
    up = Ap(f"Upstream{akm}", UP, akm=akm, pmf=True)
    air.aps = [up]
    log()
    proc = supplicant(network(up))
    ok = joined(up, 60)
    lines = log()
    check(ok and both_ways(up) == [] and up.faults == [], f"{what}: connected", (state(), up.faults, open("/tmp/wpa.log").read()[-700:]))
    flags = re.findall(r"^STA_ADD 1\.\d sid=\d+ \S+ flags=(\w+)", "\n".join(lines), re.M)
    check(flags and int(flags[-1], 16) & 8 and not count(lines, r"^SET_KEY 1\.\d sid=\w+ idx=[45] "),
          "the firmware knows that they are protected, and is not given the key of those for a group, which it refuses", (flags, [line for line in lines if "SET_KEY" in line]))
    up.asked = []
    up.manage(0xC0, struct.pack("<H", 7))
    asks = so(lambda: [a for a in up.asked if isinstance(a, bytes) and a[:2] == b"\x08\x00"], 10)
    time.sleep(2)
    check(asks and state() == "COMPLETED" and both_ways(up) == [], "sent away by a frame that is not protected: it asks the access point, and stays", (asks, up.asked, state()))
    cmd(f"rxm 1 {up.vap} " + (struct.pack("<HH", 0xC0, 0) + b"\xff" * 6 + up.bssid * 2 + b"\0\0" + struct.pack("<H", 7)).hex())
    time.sleep(1)
    check(state() == "COMPLETED", "nor for one to everybody, which nobody can check", state())
    up.asked = []
    up.manage(0xD0, b"\x08\x00\x12\x34", protected=True)
    check(so(lambda: b"\x08\x01\x12\x34" in [a[:4] for a in up.asked if isinstance(a, bytes)], 10), "asked whether it is there, it answers", up.asked)
    check(leaves(up, lambda: up.manage(0xC0, struct.pack("<H", 7), protected=True)) and joined(up, 60), "a protected one is obeyed", state())
    proc.terminate()
    proc.wait(30)
faults = no_fault()
check(not faults, "no rule of the chip broken", faults)

print("=== what goes wrong")
up = Ap("Upstream", UP)
air.aps = [up]
log()
up.no_login = True
proc = supplicant(network(up))
there = so(lambda: sid_of_ap(up) and "Connected to " + UP in sh("iw dev sta0 link")[1], 30)
early = goes(up, BEHIND)
check(there and state() in ("ASSOCIATED", "4WAY_HANDSHAKE") and early == [], "associated, and not logged in yet: nothing goes out", (there, state(), early))
proc.terminate()
proc.wait(30)
up.no_login = False
so(lambda: up.sta is None, 5)
log()
proc = supplicant(network(up).replace(SECRET, "another-password"))
ok = so(lambda: "wrong password" in up.faults, 40)
time.sleep(2)
check(ok and state() != "COMPLETED" and not count(log(), "^PORT_OPEN") and goes(up, BEHIND) == [], "a wrong password: no connection, and nothing goes out", (ok, state()))
proc.terminate()
proc.wait(30)
up.faults.clear()
knob("refuse_sta", 1)
proc = supplicant(network(up))
check(joined(up, 60) and both_ways(up) == [], "the firmware refuses the access point once: connected at the next try", state())
wpa("DISCONNECT")
so(lambda: state() == "DISCONNECTED", 10)
up.quiet = True
since = air.mark()			# the end of the connection before is not of this one (seen on the slower machine of the CI)
wpa("RECONNECT")
so(lambda: re.search(r"(?s)MTX 1\.\d unknown\d+ len=\d+ b000.*\nREMOVE_VAP 1\.[1-6]", "\n".join(air.lines[since:])), 30)
free = so(lambda: numbers() == [0, 0], 10)
tries = re.findall(r"^ADD_VAP 1\.[1-6]|^MTX 1\.\d unknown\d+ len=\d+ b000|^REMOVE_VAP 1\.[1-6]", "\n".join(air.lines[since:]), re.M)
check(free and [one[:3] for one in tries[:5]] == ["ADD"] + ["MTX"] * 3 + ["REM"], "no answer to the authentication: three tries, and nothing stays in the firmware", (tries[:6], numbers()))
up.quiet = False
check(joined(up, 60), "connected when it answers", state())
knob("hold", 2)
wpa("REASSOCIATE")
time.sleep(4)
knob("hold", 0)
words = no_fault()
check(words and all("the key of VAP" in word for word in words), "a login frame that never leaves: the driver waits for it 0.2 s, no longer", words)
check(joined(up, 60) and both_ways(up) == [], "and the next try passes", state())
known = len(re.findall("VIOLATION", sh("dmesg")[1]))

print("=== a radar")
up.on = False
so(lambda: state() != "COMPLETED", 20)
proc.terminate()
proc.wait(30)
up = Ap("Upstream", UP, chan=52)
air.aps = [up]
log()
proc = supplicant(network(up))
check(joined(up, 60) and both_ways(up) == [] and count(log(), r"^SET_CHAN 1 low=52 width=2 type=0 ch=52 ms=\d+ radar=1"), "on a channel with radars, which the radio looks for", state())
own = start_hostapd(FIVE_AX.replace("channel=36", "channel=52").replace("idx=42", "idx=58"), wait=6)
check(not on_air("wlan1") and state() == "COMPLETED", "a network of our own does not start there: it would need its own minute of listening", state())
stop(own)
log()
cmd("radar 1")
gone = so(lambda: state() != "COMPLETED", 5)
time.sleep(8)
lines = log()
at = next((i for i, line in enumerate(lines) if line.startswith("RADAR 1 reported")), len(lines))
said_then = [line for line in lines[at:] if re.match(r"(MTX|TX|DCTX) 1\.", line)]
check(gone and not said_then and not count(lines[at:], TRIES) and state() != "COMPLETED", "a radar: it leaves without a word, and does not come back there", (gone, said_then[:2], state()))
proc.terminate()
proc.wait(30)
print("=== 2.4 GHz, an open network, Wi-Fi 4")
sh("iw dev sta0 del")
add(0)
ears = Listen(("sta0", "wlan0"))
up = Ap("Cafe", UP2, radio=0, chan=6, akm=0, wifi=4)
air.aps = [up]
log()
proc = supplicant(network(up))
check(joined(up) and both_ways(up) == [], "connected, frames in both directions", state())
lines = log()
check(not count(lines, "^SET_KEY") and count(lines, "^MODES 0.* flags=1 ") == 1 and not {191, 256 + 35} & set(cut(up.requests[-1])), "no key, no more than Wi-Fi 4", sorted(cut(up.requests[-1])))
own = start_hostapd(HEAD)
check(on_air("wlan0") and both_ways(up) == [], "with a network of our own", state())
log()
up.csa = (0, 11, 8)
time.sleep(0.2)
told("wlan0", "CHAN_SWITCH 5 2462 ht")
moved = so(lambda: up.chan == 11 and air.tuned.get(0) == 11, 20)
time.sleep(1.5)
lines = log()
check(moved and state() == "COMPLETED" and on_air("wlan0") and channels(lines, 0) == [(2, 11)] and both_ways(up) == [] and "channel 11 " in sh("iw dev sta0 info")[1],
      "both go to another channel: one message, and the client is there", (moved, state(), channels(lines, 0), both_ways(up)))
stop(own)
faults = re.findall(r"VIOLATION .*", sh("dmesg")[1])[known:]
check(not faults, "no rule of the chip broken", faults)

print("=== the module goes with the client connected")
ok = state() == "COMPLETED"
air.over = True
air.join()
ears = None
rc, out = sh("rmmod wave600_mock")
check(ok and rc == 0 and "sta0" not in sh("ip link show")[1], "removed", (ok, rc, out))
proc.terminate()
proc.wait(30)
dmesg = (open("/tmp/dmesg.all").read() if os.path.exists("/tmp/dmesg.all") else "") + sh("dmesg")[1]
bugs = [line for line in dmesg.splitlines() if re.search(r"BUG:|WARNING:|KASAN:|INFO: |Call Trace|Oops|ODEBUG", line)]
check(not bugs, "no kernel complaint (KASAN, lockdep, sleeping in atomic)", dmesg[max(0, dmesg.find(bugs[0]) - 300):][:1500] if bugs else "")
for _ in range(2):
    sh("echo scan > /sys/kernel/debug/kmemleak")
    time.sleep(5)
leaks = open("/sys/kernel/debug/kmemleak").read() if os.path.exists("/sys/kernel/debug/kmemleak") else ""
check("wave600" not in leaks, "no memory leak", leaks)
print("SCENARIO " + ("FAILED: " + " | ".join(failures) if failures else "PASSED") + f" (gen6b={GEN6B} dc={DC} client)")
