#!/usr/bin/env python3
"""tools/tenda_restore.py against the real U-Boot of the i29, in an emulator, from power-on to the flash.

    pip install unicorn==2.0.1.post1 setuptools
    python3 tests/test_tenda_restore.py [FACTORY.bin]       # without it: a stand-in of the same size and format

U-Boot runs its own countdown, network loop, frame dispatch, recovery state machine and flash commands; its Ethernet driver
and its flash are replaced. Both sides share one simulated clock. Faults are put on the cable. Not proven: the real link of
LAN1, and how long one piece takes on the board: `rehearse` measures it.
"""
import os
import random
import struct
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FACTORY = sys.argv[1] if len(sys.argv) > 1 else None
sys.argv = [sys.argv[0]]
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(ROOT, "tools"))
import emu_uboot_ramboot as ram  # noqa: E402
import tenda_restore as tool  # noqa: E402
from unicorn.mips_const import UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_PC, UC_MIPS_REG_RA, UC_MIPS_REG_T9  # noqa: E402

rec, eu, check = ram.rec, ram.eu, ram.check
PC = bytes.fromhex("020000000002")


class Link:
    """What the program sees of the rig."""
    mac = PC

    def __init__(self, rig):
        self.send, self.receive, self.now = rig.from_pc, rig.to_program, lambda: rig.t


class Rig(ram.Console):
    """The i29 with a cable to the program. The program runs in a thread, one side at a time, on the clock self.t (seconds)."""

    def __init__(self, flash, rtt=0.0005, ring=4, fault=None, power_on=1.0, erase_time=60.0, link=True):
        super().__init__(flash)
        self.t, self.rtt, self.ring, self.fault, self.erase_time, self.link = 0.0, rtt, ring, fault, erase_time, link
        self.to_router, self.to_pc, self.frames, self.end, self.offset = [], [], [], None, power_on
        self.counts = {"data": 0, "ack": 0}
        self.stub("get_timer", lambda e, a: (int((e.t - e.offset) * 1000) - a[0]) & 0xffffffff)
        self.stub("udelay", lambda e, a: e._sleep(a[0] / 1e6))
        self.stub("mdelay", lambda e, a: e._sleep(a[0] / 1e3))
        self.stub("eth_send", self._eth_send)
        for name, word in (("upgrade_led_on", "failed"), ("upgrade_led_blink", "written")):
            self.stub(name, lambda e, a, w=word: (setattr(e, "end", w), "STOP")[1])
        self.stub(rec.F_ERASE, lambda e, a: (e._sleep(self.erase_time), rec.Board._erase(e, a))[1])

    # --- the clock, shared by the two sides
    def _sleep(self, seconds):
        self.pass_time(self.t + seconds)
        return 0

    def pass_time(self, until):
        """The program runs while U-Boot is busy elsewhere: what it sends meanwhile fills the ring of the network chip."""
        while self.alive and self.wake <= until:
            self.t = max(self.t, self.wake)
            self.turn()
        self.t = max(self.t, until)

    def turn(self):
        """Lets the program run until it waits for something."""
        self.go.set()
        self.back.wait()
        self.back.clear()
        self.plan()

    def plan(self):
        first = min((at for at, _ in self.to_pc), default=float("inf"))
        self.wake = min(self.deadline, max(first, self.t))

    # --- the side of the program
    def from_pc(self, f):
        kind = "data" if f[12:14] == b"\x52\x52" else "request"
        self.frames.append((self.t, kind, struct.unpack_from(">H", f, 14 + 0x24)[0] if kind == "data" else 0))
        copies = 1
        if kind == "data":
            self.counts["data"] += 1
            copies = self.fault("data", self.counts["data"]) if self.fault else 1
        for _ in range(copies):
            if self.link and self.up and len(self.to_router) < self.ring:
                self.to_router.append((self.t + self.rtt / 2, f))

    def to_program(self, seconds):
        self.deadline = self.t + seconds
        while True:
            ready = [x for x in self.to_pc if x[0] <= self.t]
            if ready:
                self.to_pc.remove(ready[0])
                return ready[0][1]
            if self.t >= self.deadline:
                return None
            self.back.set()
            self.go.wait()
            self.go.clear()

    # --- the side of U-Boot
    def _eth_send(self, _e, a):
        f = self.rd(a[0], a[1])
        copies = 1
        if struct.unpack_from(">H", f, 14 + 0x22)[0] == tool.ACK and struct.unpack_from(">H", f, 14 + 0x20)[0]:
            self.counts["ack"] += 1
            copies = self.fault("ack", self.counts["ack"]) if self.fault else 1
        self.to_pc += [(self.t + self.rtt / 2, f)] * copies
        self.plan()
        return 0

    def _receive(self, u, *_):
        target = u.reg_read(UC_MIPS_REG_RA)
        self.up = True
        self.plan()
        self.pass_time(self.t)
        if not self.to_router:                                            # nothing: on to the next event, 10 ms at most
            self.pass_time(min(self.t + 0.01, max(self.wake, self.t + 1e-5)))
        if self.to_router and self.to_router[0][0] > self.t:
            self.pass_time(self.to_router[0][0])
        if self.to_router:
            frame = self.to_router.pop(0)[1]
            self.wr(rec.RXBUF, frame)
            target = eu.A("net_process_received_packet")
            u.reg_write(UC_MIPS_REG_A0, rec.RXBUF)
            u.reg_write(UC_MIPS_REG_A1, len(frame))
            u.reg_write(UC_MIPS_REG_T9, target)
        u.reg_write(UC_MIPS_REG_PC, target)

    def power_on(self, image, write, **kw):
        """Returns what the program returned or said when it stopped."""
        self.go, self.back, self.alive, self.up = threading.Event(), threading.Event(), True, False
        self.deadline, self.wake, self.result, self.said = 0.0, 0.0, None, []

        def program():
            self.go.wait()
            self.go.clear()
            try:
                self.result = tool.Sender(Link(self), image, write, say=self.said.append, **kw).run()
            except tool.Failed as e:
                self.result = str(e)
            except Exception as e:  # noqa: BLE001  (or the other side would wait for ever)
                self.result = e
            self.alive = False
            self.back.set()
        threading.Thread(target=program, daemon=True).start()
        self.pass_time(self.offset)
        self.w32(eu.A("stored_bootdelay") if "stored_bootdelay" in eu.SY else 0xA043D440 + rec.NEW_BASE - eu.BASE, 5)
        self.wr(rec.BUF + 0x10000, self.getenv(b"bootcmd") + b"\0")
        self.call("autoboot_command", (rec.BUF + 0x10000,))
        self.to_router = []
        while self.alive:                                                # U-Boot is in its final loop, or has started a kernel
            self.up = False
            self.pass_time(self.t + 60)
        return self.result


def stand_in():
    kernel = rec.make_uimage(rec.KERNEL)
    body = kernel.ljust(0x200000, b"\xff") + b"hsqs" + bytes(36) + struct.pack("<Q", 8_800_000) + random.randbytes(8_865_530 - 48)
    head = bytearray(struct.pack(">IIIIIIIBBBB", 0x27051956, 0, 0, len(body), 0, 0, tool.tenda_crc(body), 5, 5, 2, 3) + struct.pack(">II", 0x02000000, 0x01064010) + bytes(24))
    struct.pack_into(">I", head, 0x28, 0x40 + len(body))
    struct.pack_into(">I", head, 4, tool.tenda_crc(bytes(head)))
    return bytes(head) + body


def test_files(image):
    print("=== files")
    check(tool.check_image(image, True), "a right one is accepted")

    def refused(data, other=True):
        try:
            tool.check_image(data, other)
        except tool.Failed as e:
            return str(e)
        return None

    def flip(at):
        b = bytearray(image)
        b[at] ^= 1
        return bytes(b)
    for name, data in (("cut", image[:-1000]), ("longer", image + b"\0"), ("a bit of the kernel", flip(0x9000)), ("a bit of the root file system", flip(0x400000)), ("a bit of the header", flip(0x30)),
                       ("without the Tenda header", image[0x40:]), ("empty", b""), ("boot loader container", image[:0x40] + b"\x48\x84\x48\x84" + image[0x44:])):
        check(refused(data), "%s: refused, %s" % (name, refused(data)))
    if FACTORY:
        check(refused(image, False) is None, "the factory file is known by its checksum")
    else:
        check("--other-image" in (refused(image, False) or ""), "an unknown one needs --other-image")


def before():
    flash = ram.factory_flash()
    flash[0x100000:] = random.randbytes(0xF00000)                         # a destroyed system
    return flash


def right(flash, old, image):
    n = len(image) - 64
    return bytes(flash[:0x100000]) == old[:0x100000] and bytes(flash[0x100000:0x100000 + n]) == image[64:] and bytes(flash[0x100000 + n + 64:0xF00000]) == b"\xff" * (0xE00000 - n - 64)


def show(rig):
    print("      " + "\n      ".join(rig.said[1:]))


def test_write(image):
    print("=== from power-on to the flash")
    for name, kw in (("0.5 ms per piece", {}), ("0.9 ms per piece, near the limit", {"rtt": 0.0009}), ("slow adapter, 3 ms per piece", {"rtt": 0.003})):
        flash = before()
        old = bytes(flash)
        rig = Rig(flash, **kw)
        got = rig.power_on(image, True)
        check(isinstance(got, float) and rig.end == "written" and right(flash, old, image), "%s: written byte for byte in %s s, U-Boot and calibration untouched" % (name, got))
        show(rig)
    lasts = [x for x in rig.frames if x[2] == 2]
    check(len(lasts) == 1, "the last piece was sent once")


def test_rehearse(image):
    print("=== rehearsal")
    flash = before()
    old = bytes(flash)
    rig = Rig(flash)
    got = rig.power_on(image, False)
    show(rig)
    check(isinstance(got, float) and 0 < got < 15, "the whole file but its last piece goes through in %.1f s" % got)
    check(not rig.ops and bytes(flash) == old and not any(x[2] for x in rig.frames), "flash neither erased nor written, no last piece ever sent")
    check(rig.end == "failed", "U-Boot then gives up by itself and waits for a power cut")


def test_faults(image):
    print("=== faults on the cable: nothing is written unless everything was counted")
    n = -(-len(image) // 1024)

    def once(kind, number, copies):
        return lambda k, i: copies if (k, i) == (kind, number) else 1
    for name, fault in (("a piece is lost", once("data", 5000, 0)), ("a piece arrives twice", once("data", 5000, 2)), ("one lost, the next one twice", lambda k, i: {5000: 0, 5001: 2}.get(i, 1) if k == "data" else 1), ("an answer is lost", once("ack", 5000, 0)),
                        ("the last piece but one arrives twice", once("data", n - 1, 2)), ("the last piece is lost", once("data", n, 0)), ("the answer to the last piece is lost", once("ack", n, 0))):
        flash = before()
        old = bytes(flash)
        rig = Rig(flash, fault=fault)
        got = rig.power_on(image, True)
        check(isinstance(got, float) and rig.end == "written" and right(flash, old, image) and len(rig.ops) >= 2 and sum(o[0] == "erase" for o in rig.ops) == 1,
              "%s: %s, written right" % (name, "caught, new window" if sum("New window" in s for s in rig.said) > 1 or any("was lost" in s for s in rig.said) else "same window"))
    for name, kw, word in (("cable pulled for good", {"fault": lambda k, i: 1 if i < 3000 else 0}, "Nothing was written"), ("one piece in 2000 lost, always", {"fault": lambda k, i: 0 if k == "data" and i % 2000 == 0 else 1}, "Nothing was written"),
                           ("far too slow", {"rtt": 0.02}, "Nothing was written"), ("no cable", {"link": False}, "no answer")):
        flash = before()
        old = bytes(flash)
        rig = Rig(flash, **kw)
        got = rig.power_on(image, True)
        check(type(got) is str and word in got and not rig.ops and bytes(flash) == old and not any(x[2] for x in rig.frames), "%s: stops, flash untouched (%s)" % (name, got))
    print("=== the same with several pieces on the way (slow adapter)")
    for name, fault in (("a piece is lost", once("data", 5000, 0)), ("a piece arrives twice", once("data", 5000, 2)), ("one lost, the next one twice", lambda k, i: {5000: 0, 5001: 2}.get(i, 1) if k == "data" else 1)):
        flash = before()
        old = bytes(flash)
        rig = Rig(flash, rtt=0.003, fault=fault)
        got = rig.power_on(image, True)
        check(isinstance(got, float) and right(flash, old, image) and any("at a time" in x for x in rig.said), "%s: caught, new window, written right" % name)
    rig = Rig(before())
    got = rig.power_on(image, True, mac=bytes.fromhex("0200000000aa"))
    check(isinstance(got, str) and not rig.ops, "--mac of another router: the i29 is left alone")


def test_bpf():
    print("=== frames as macOS hands them over")
    frames = [bytes([i]) * n for i, n in ((1, 60), (2, 66), (3, 1116))]
    data = b""
    for f in frames:
        head = struct.pack("=IIIIH", 0, 0, len(f), len(f), 18) + f
        data += head.ljust(len(head) + 3 & ~3, b"\0")
    check(tool.bpf_frames(data) == frames, "several frames in one read, with their padding")


if __name__ == "__main__":
    random.seed(11)
    threading.stack_size(1 << 20)
    img = open(FACTORY, "rb").read() if FACTORY else stand_in()
    test_bpf()
    test_files(img)
    test_rehearse(img)
    test_write(img)
    test_faults(img)
    print("\n%s" % ("ALL OK" if not rec.failures else "%d FAILURE(S)" % len(rec.failures)))
    sys.exit(1 if rec.failures else 0)
