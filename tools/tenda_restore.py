#!/usr/bin/env python3
"""Puts Tenda's firmware back through the network recovery of the i29's U-Boot, with a cable in LAN1. macOS or Linux, as root.

    python3 tenda_restore.py check FIRMWARE.bin                   # looks at the file only
    sudo python3 -I tenda_restore.py rehearse IFACE FIRMWARE.bin  # sends everything but the last piece: nothing is written
    sudo python3 -I tenda_restore.py write IFACE FIRMWARE.bin ERASE

IFACE: the adapter whose cable is in LAN1 (en7, eth1...). The injector stays in LAN0, for the power only.
Start the program, THEN power the i29 on. `rehearse` and `write` need a power cut afterwards: U-Boot waits for one.

`rehearse` passed on the i29 on 2026-12-18 (macOS). `write` has only run on the real U-Boot in an emulator (tests/test_tenda_restore.py).

How U-Boot receives a file (docs/guides/UBOOT_RECOVERY_G2.md), and what follows from it:
- It appends the pieces as they come, without a number nor a checksum. A lost or doubled piece gives a damaged system that it
  flashes all the same. But it answers each piece with the number received so far, and copies the first 38 bytes of the frame,
  where this program writes the number of the piece: both must agree, every time.
- It erases only once it has the piece marked "last". That one is sent only if all the others were counted, none is ever sent twice.
- The file must arrive within one window of 15 s. The first window began at power-on, so it is left to pass: the start of
  the next one is seen from U-Boot's answer. There are three usable ones; a failed attempt waits for the next.
It writes from 0x100000 up: U-Boot, its environment and the calibration cannot be reached this way.
"""
import argparse
import hashlib
import os
import select
import struct
import subprocess
import sys
import time
import zlib

REQUEST, DATA, SUCCESS, FAILURE, ACK = 1, 2, 4, 5, 0x0d
MAGIC = b"TENDA_UPGRADE\0"
BROADCAST = b"\xff" * 6
PIECE = 1024
WINDOW = 15.0                   # seconds, fixed in U-Boot
MARGIN = 1.0                    # the last piece is not sent later than this before the end of the window
PAYLOAD_MAX = 0xC00000          # what U-Boot erases at least
FACTORY = {"7aad4bb7e8063c18d1b7d1b5e08c1af9852e9842f0702e8a02e0e24cd8df88ba": "US_i29V1.0in_V1.0.0.8(1975), factory firmware"}


class Failed(Exception):
    """The message says what happened and what to do."""


# --- the file -----------------------------------------------------------------------------------------------------
def tenda_crc(data):
    table = []
    for n in range(256):
        for _ in range(8):
            n = n >> 1 ^ (0xebb480e0 if n & 1 else 0)
        table.append(n)
    crc = 0xffffffff
    for byte in data:
        crc = table[(crc ^ byte) & 0xff] ^ crc >> 8
    return crc ^ 0xffffffff


def check_image(data, other=False):
    """Name of the firmware, or Failed. U-Boot itself checks nothing."""
    def word(at):
        return struct.unpack_from(">I", data, at)[0]
    if len(data) < 0x200080 or word(0) != 0x27051956 or word(0x40) != 0x27051956:
        raise Failed("not a Tenda i29 firmware file")
    if len(data) - 0x40 > PAYLOAD_MAX:
        raise Failed("too large: U-Boot would write past what it erases")
    if word(0x0c) != len(data) - 0x40 or word(0x28) != len(data):
        raise Failed("cut or padded file: its header says %d bytes, it has %d" % (word(0x28), len(data)))
    size = word(0x4c)
    if size > 0x200000 - 0x40 or zlib.crc32(data[0x40:0x44] + bytes(4) + data[0x48:0x80]) != word(0x44) or zlib.crc32(data[0x80:0x80 + size]) != word(0x58):
        raise Failed("damaged kernel in this file")
    if data[0x200040:0x200044] != b"hsqs" or struct.unpack_from("<Q", data, 0x200068)[0] > len(data) - 0x200040:
        raise Failed("no complete root file system at its place in this file")
    known = FACTORY.get(hashlib.sha256(data).hexdigest())
    if known:
        return known
    if tenda_crc(data[0x40:]) != word(0x18) or tenda_crc(data[:4] + bytes(4) + data[8:0x40]) != word(4):
        raise Failed("damaged file: wrong Tenda checksum")
    if not other:
        raise Failed("a valid i29 file, but not the factory firmware known to work. --other-image to send it all the same")
    return "another i29 firmware"


# --- the frames ---------------------------------------------------------------------------------------------------
def request_frame(dst, src, erase_more):
    p = bytearray(46)
    p[:14] = MAGIC
    struct.pack_into(">HHH", p, 0x22, REQUEST, 0, 1 if erase_more else 0)
    return dst + src + b"\x51\x51" + bytes(p)


def data_frame(dst, src, number, piece, last):
    p = bytearray(0x44e)
    p[:14] = MAGIC
    struct.pack_into(">I", p, 0x10, number)                     # from 1. U-Boot does not read it, but sends it back
    struct.pack_into(">HH", p, 0x22, DATA, 2 if last else 0)
    p[0x4c:0x4c + len(piece)] = piece
    struct.pack_into(">H", p, 0x44c, len(piece))
    return dst + src + b"\x52\x52" + bytes(p)


def parse(frame):
    """(MAC, kind, count, number of the piece) of an answer of U-Boot, else None. Its EtherType is not always filled in: not looked at."""
    if len(frame) < 14 + 0x24 or frame[14:28] != MAGIC:
        return None
    count, kind = struct.unpack_from(">HH", frame, 14 + 0x20)
    return (frame[6:12], kind, count, struct.unpack_from(">I", frame, 14 + 0x10)[0]) if kind in (ACK, SUCCESS, FAILURE) else None


def masked(mac):
    return mac[:3].hex(":") + ":..:..:.."


# --- the transfer -------------------------------------------------------------------------------------------------
class Sender:
    """link: mac, send(frame), receive(seconds) -> frame or None, now() -> seconds."""

    def __init__(self, link, data, write, mac=None, say=print):
        self.link, self.write, self.say, self.router = link, write, say, mac
        self.pieces = [data[i:i + PIECE] for i in range(0, len(data), PIECE)]
        self.erasing = False

    def answer(self, seconds):
        """Next answer of the router within this time."""
        end = self.link.now() + seconds
        while True:
            left = end - self.link.now()
            if left <= 0:
                return None
            frame = self.link.receive(left)
            got = parse(frame) if frame else None
            if not got or got[0] == self.link.mac:
                continue
            if self.router is None:
                self.router = got[0]
            elif got[0] != self.router:
                raise Failed("two routers answer (%s and %s). Leave only the i29 on this cable" % (masked(self.router), masked(got[0])))
            if got[1] == FAILURE and not self.erasing:
                raise Failed("U-Boot has given up (four windows of 15 s). Nothing was written. Cut the power and start again")
            return got

    def ask(self, seconds, every):
        """Sends requests until U-Boot accepts one. Returns whether it did."""
        end = self.link.now() + seconds
        while self.link.now() < end:
            self.link.send(request_frame(self.router or BROADCAST, self.link.mac, self.write))
            got = self.answer(every)
            if got and got[1] == ACK and got[2] == 0:           # 0: the answer to a request, not to a late piece
                return True
        return False

    def stream(self, start):
        """Everything but the last piece, within the window opened at start. Returns None, or what went wrong."""
        total, sent, acked, ahead = len(self.pieces) - 1, 0, 0, 1
        while acked < total:
            while sent < total and sent - acked < ahead:
                self.link.send(data_frame(self.router, self.link.mac, sent + 1, self.pieces[sent], False))
                sent += 1
            got = self.answer(1.0)
            if got is None:
                return "no answer after piece %d of %d" % (acked + 1, total + 1)
            if got[1] != ACK or got[2] == 0:
                continue                                        # the answer to a request
            if not got[2] == got[3] == acked + 1:
                return "after piece %d, U-Boot answers for piece %d and counts %d" % (acked, got[3], got[2])
            acked += 1
            spent = self.link.now() - start
            if spent > WINDOW - MARGIN:
                return "too slow: %d of %d pieces in %.1f s" % (acked, total + 1, spent)
            if acked == 200 and spent / acked * total > 9:      # a slow adapter: a few pieces on the way at the same time
                ahead = min(4, int(spent / acked * total / 6) + 1)
                self.say("  %.1f ms per piece: %d at a time" % (1000 * spent / acked, ahead))
            if acked % 2000 == 0:
                self.say("  %d %%" % (100 * acked / total))
        if self.answer(0.1):                                    # silence expected: a piece that arrived twice would be answered twice
            return "one answer too many after piece %d" % total
        return None

    def run(self, wait=180.0):
        self.say("Waiting for U-Boot. Power the i29 on NOW.")
        if not self.ask(wait, 0.1):
            raise Failed("no answer in %d s. Cable in LAN1? Adapter up? Was the power put on after this program started?" % wait)
        self.say("U-Boot answers (%s). It will no longer start by itself. Waiting for its next window, up to 15 s." % masked(self.router))
        open_ = self.ask(WINDOW + 3, 0.02)
        while open_:
            start = self.link.now()
            self.say("New window: sending %d pieces." % len(self.pieces))
            problem = self.stream(start)
            if problem is None:
                spent = self.link.now() - start
                self.say("%d pieces counted by U-Boot in %.1f s, of 15." % (len(self.pieces) - 1, spent))
                if not self.write or self.finish():
                    return spent
                continue                                        # the last piece was lost, and U-Boot has just opened a window
            self.say("  %s. Nothing was written. Waiting for the next window." % problem)
            open_ = self.ask(WINDOW + 3, 0.02)
        raise Failed("U-Boot has no window left. Nothing was written. Cut the power and start again")

    def finish(self):
        """The last piece: from here on, the flash is erased and written. True once it is, False if that piece was lost."""
        assert self.write
        self.say("Last piece. ERASING AND WRITING: DO NOT CUT THE POWER, about 2 minutes.")
        self.link.send(data_frame(self.router, self.link.mac, len(self.pieces), self.pieces[-1], True))
        self.erasing = True
        end = self.link.now() + 600
        counted = False
        while self.link.now() < end:
            got = self.answer(2.0)
            if got is None:
                if not counted:                                 # did it arrive? If not, U-Boot accepts a request once its window is over
                    self.link.send(request_frame(self.router, self.link.mac, True))
                continue
            if got[1] == SUCCESS:
                return True
            if got[1] == FAILURE:
                raise Failed("U-Boot reports a failure. The i29 may not start, but U-Boot is intact: cut the power and run the same command again")
            if got[2] == len(self.pieces):
                counted = True
            elif got[2] == 0 and not counted:
                self.erasing = False
                self.say("  The last piece was lost. Nothing was written.")
                return False
        raise Failed("no word from U-Boot for 10 minutes. Look at the LEDs: blinking = written. Then cut the power; if it does not start, run the same command again")


# --- the cable ----------------------------------------------------------------------------------------------------
class Cable:
    now = staticmethod(time.monotonic)

    def send(self, frame):
        try:
            self.write(frame)
        except OSError:
            pass                                                # no link yet: the i29 is still off

    def receive(self, seconds):
        end = time.monotonic() + seconds
        while not self.queue:
            left = end - time.monotonic()
            if left <= 0 or not select.select([self.fd], [], [], left)[0]:
                return None
            try:
                self.read()
            except OSError:
                time.sleep(0.05)                                # the link goes down when the i29 loses its power
        return self.queue.pop(0)


class MacCable(Cable):
    """/dev/bpf"""

    def __init__(self, name):
        import fcntl
        ports = subprocess.run(["networksetup", "-listallhardwareports"], capture_output=True, text=True).stdout
        if "Wi-Fi\nDevice: %s\n" % name in ports:
            raise Failed("%s is the Wi-Fi: give the Ethernet adapter" % name)
        lines = subprocess.run(["ifconfig", name], capture_output=True, text=True).stdout.split("\n")
        mac = [line.split()[1] for line in lines if line.strip().startswith("ether ")]
        if not mac:
            raise Failed("no Ethernet interface named %s" % name)
        self.mac, self.queue, self.fd = bytes.fromhex(mac[0].replace(":", "")), [], None
        for i in range(256):
            try:
                self.fd = os.open("/dev/bpf%d" % i, os.O_RDWR)
                break
            except PermissionError:
                raise Failed("root is needed: sudo") from None
            except FileNotFoundError:
                break
            except OSError:
                continue
        if self.fd is None:
            raise Failed("no free /dev/bpf")
        fcntl.ioctl(self.fd, 0xC0044266, struct.pack("I", 65536))               # BIOCSBLEN, before BIOCSETIF
        fcntl.ioctl(self.fd, 0x8020426C, struct.pack("16s16x", name.encode()))  # BIOCSETIF
        for code, value in ((0x80044270, 1), (0x80044275, 1), (0x80044277, 0)):  # BIOCIMMEDIATE, BIOCSHDRCMPLT, BIOCSSEESENT
            fcntl.ioctl(self.fd, code, struct.pack("I", value))
        self.size = struct.unpack("I", fcntl.ioctl(self.fd, 0x40044266, bytes(4)))[0]                                # BIOCGBLEN

    def write(self, frame):
        os.write(self.fd, frame)

    def read(self):
        self.queue += bpf_frames(os.read(self.fd, self.size))


def bpf_frames(data):
    at, out = 0, []
    while at + 18 <= len(data):
        length, _, head = struct.unpack_from("=IIH", data, at + 8)
        out.append(data[at + head:at + head + length])
        at += head + length + 3 & ~3
    return out


class LinuxCable(Cable):
    def __init__(self, name):
        import socket
        base = "/sys/class/net/%s/" % name
        if not os.path.exists(base):
            raise Failed("no interface named %s" % name)
        if os.path.exists(base + "wireless"):
            raise Failed("%s is the Wi-Fi: give the Ethernet adapter" % name)
        with open(base + "address") as fh:
            self.mac, self.queue = bytes.fromhex(fh.read().strip().replace(":", "")), []
        try:
            self.socket = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3))
        except PermissionError:
            raise Failed("root is needed: sudo") from None
        self.socket.bind((name, 0))
        self.fd = self.socket.fileno()

    def write(self, frame):
        self.socket.send(frame)

    def read(self):
        self.queue.append(self.socket.recv(65535))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    for name in ("check", "rehearse", "write"):
        p = sub.add_parser(name)
        if name != "check":
            p.add_argument("iface")
        p.add_argument("firmware")
        if name == "write":
            p.add_argument("erase", choices=["ERASE"], help="the word ERASE: the system and the settings of the i29 are erased")
        if name != "check":
            p.add_argument("--mac", help="answer only to this router (on its label; not needed on a direct cable)")
        p.add_argument("--other-image", action="store_true", help="a valid i29 file that is not the known factory firmware")
    args = ap.parse_args()
    sender = None
    try:
        with open(args.firmware, "rb") as fh:
            data = fh.read()
        print("%s: %s, %d bytes" % (os.path.basename(args.firmware), check_image(data, args.other_image), len(data)))
        if args.what == "check":
            return 0
        mac = bytes.fromhex(args.mac.replace(":", "").replace("-", "")) if args.mac else None
        if mac is not None and len(mac) != 6:
            raise Failed("--mac: six bytes expected")
        cable = {"Darwin": MacCable, "Linux": LinuxCable}.get(os.uname().sysname if hasattr(os, "uname") else "")
        if not cable:
            raise Failed("macOS or Linux only")
        sender = Sender(cable(args.iface), data, args.what == "write", mac)
        spent = sender.run()
        if args.what == "write":
            print("WRITTEN. Cut the power of the i29 and put it back. Once Tenda's system has started, type in it:\n"
                  "    firstboot -y && reboot\nOtherwise it may find settings of the previous system in the last 1 MiB, which U-Boot does not erase.")
            return 0
        print("REHEARSAL PASSED: the whole file fits in the window (%.1f s of 15). Nothing was written.\n"
              "Cut the power of the i29 and put it back: it starts as before." % spent)
        return 0
    except (Failed, OSError, ValueError) as e:
        print("STOPPED: %s" % e, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        if sender and sender.erasing:
            print("\nU-Boot goes on by itself: DO NOT CUT THE POWER before its LED blinks, about 2 minutes.", file=sys.stderr)
            return 1
        print("\nStopped by hand. If U-Boot had answered, cut the power of the i29 and put it back.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
