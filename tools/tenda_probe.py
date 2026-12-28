#!/usr/bin/env python3
"""tenda_probe.py - Tenda i29 U-Boot network-upgrade PROBE (macOS, raw BPF).

Read-only probe for task T21. It only ever transmits ONE kind of frame:
EtherType 0x5151, payload "TENDA_UPGRADE\\0", type=1 (request), restore_flag=0.
There is deliberately no code able to build 0x5252 frames or types 2/4/5,
so it can never send firmware data or a "success" frame, and U-Boot can
never reach do_flash / "sf erase" because of it.

Expected U-Boot effect of a request that gets ACKed (type 0x0d): U-Boot
enters its upgrade state machine and does NOT boot; with no data it ends in
"Upgrade overtime" (about 15-60 s) then loops with the LED on. The router
then needs a MANUAL POWER CYCLE to boot normally again.

U-Boot only listens on the LAN1 socket (eth0_4, internal L switch); the LAN0/PoE
socket (eth1) is dead under U-Boot. See docs/guides/UBOOT_RECOVERY_G2.md.

Usage (root needed for /dev/bpf*):
  sudo python3 tenda_probe.py en5 58:d9:d5:aa:bb:cc --listen-only --duration 5
  sudo python3 tenda_probe.py en5 58:d9:d5:aa:bb:cc --duration 40
"""
import argparse, fcntl, os, select, struct, subprocess, sys, time

ETH_REQ = 0x5151
ETH_DATA = 0x5252           # only recognised on RECEIVE, never sent
MAGIC = b"TENDA_UPGRADE\0"
TYPE_REQUEST = 1            # the only type this tool can send
TYPE_ACK = 0x0D
BCAST = b"\xff" * 6

# macOS <net/bpf.h> ioctls
BIOCGBLEN = 0x40044266
BIOCSETIF = 0x8020426C
BIOCIMMEDIATE = 0x80044270
BIOCSHDRCMPLT = 0x80044275
BIOCSSEESENT = 0x80044277


def mac_bytes(s):
    b = bytes(int(x, 16) for x in s.split(":"))
    if len(b) != 6:
        raise ValueError("bad MAC: " + s)
    return b


def mac_str(b):
    return ":".join("%02x" % x for x in b)


def iface_mac(ifname):
    out = subprocess.run(["ifconfig", ifname], capture_output=True, text=True).stdout
    for line in out.splitlines():
        p = line.split()
        if p and p[0] == "ether":
            return mac_bytes(p[1])
    raise SystemExit("cannot find MAC of %s" % ifname)


def build_request(dst, src):
    """The ONLY frame builder: 0x5151 / type 1 / restore_flag 0, 60 bytes."""
    payload = bytearray(46)                      # 14 + 46 = 60 (min Ethernet)
    payload[0:len(MAGIC)] = MAGIC
    struct.pack_into(">H", payload, 0x22, TYPE_REQUEST)
    struct.pack_into(">H", payload, 0x26, 0)     # restore_flag = 0
    frame = dst + src + struct.pack(">H", ETH_REQ) + bytes(payload)
    assert len(frame) == 60 and frame[12:14] == b"\x51\x51"
    assert struct.unpack_from(">H", frame, 14 + 0x22)[0] == TYPE_REQUEST
    return frame


def open_bpf(ifname):
    fd = None
    for i in range(256):
        try:
            fd = os.open("/dev/bpf%d" % i, os.O_RDWR)
            break
        except FileNotFoundError:
            break
        except OSError:
            continue
    if fd is None:
        raise SystemExit("cannot open /dev/bpf* (run with sudo)")
    fcntl.ioctl(fd, BIOCSETIF, struct.pack("16s16x", ifname.encode()))
    fcntl.ioctl(fd, BIOCIMMEDIATE, struct.pack("I", 1))
    fcntl.ioctl(fd, BIOCSHDRCMPLT, struct.pack("I", 1))
    fcntl.ioctl(fd, BIOCSSEESENT, struct.pack("I", 0))
    blen = struct.unpack("I", fcntl.ioctl(fd, BIOCGBLEN, struct.pack("I", 0)))[0]
    return fd, blen


def frames(buf):
    off = 0
    while off + 18 <= len(buf):
        _s, _us, caplen, _dlen, hdrlen = struct.unpack_from("=IIIIH", buf, off)
        yield buf[off + hdrlen: off + hdrlen + caplen]
        off += (hdrlen + caplen + 3) & ~3


def describe(f):
    et = struct.unpack_from(">H", f, 12)[0]
    p = f[14:]
    typ = struct.unpack_from(">H", p, 0x22)[0] if len(p) >= 0x24 else None
    cnt = struct.unpack_from(">H", p, 0x20)[0] if len(p) >= 0x22 else None
    return et, typ, "dst=%s src=%s et=0x%04x type=%s cnt=%s len=%d hex=%s" % (
        mac_str(f[0:6]), mac_str(f[6:12]), et,
        None if typ is None else "0x%02x" % typ, cnt, len(f), f[:64].hex())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("iface")
    ap.add_argument("router_mac")
    ap.add_argument("--listen-only", action="store_true")
    ap.add_argument("--duration", type=float, default=30.0, help="max seconds (<=120)")
    ap.add_argument("--interval", type=float, default=0.2)
    a = ap.parse_args()
    dur = min(max(a.duration, 1.0), 120.0)
    rmac = mac_bytes(a.router_mac)
    src = iface_mac(a.iface)
    fd, blen = open_bpf(a.iface)
    reqs = [build_request(rmac, src), build_request(BCAST, src)]
    t0 = time.monotonic()
    sending = not a.listen_only
    sent = 0
    next_tx = t0
    log = lambda m: print("%8.3f %s" % (time.monotonic() - t0, m), flush=True)
    log("iface=%s src=%s router=%s mode=%s duration=%.0fs" % (
        a.iface, mac_str(src), mac_str(rmac), "listen-only" if a.listen_only else "probe", dur))
    try:
        while time.monotonic() - t0 < dur:
            now = time.monotonic()
            if sending and now >= next_tx:
                for r in reqs:
                    os.write(fd, r)
                    sent += 1
                next_tx = now + a.interval
            r, _, _ = select.select([fd], [], [], 0.05)
            if not r:
                continue
            for f in frames(os.read(fd, blen)):
                if len(f) < 14:
                    continue
                et, typ, txt = describe(f)
                # U-Boot builds its reply with net_update_ether() on a possibly zeroed tx buffer:
                # the ACK may carry EtherType 0x0000 instead of 0x5151, so match on src MAC + magic.
                from_router = f[6:12] == rmac and et == 0x0000
                if f[6:12] == src or not (et in (ETH_REQ, ETH_DATA) or from_router):
                    continue
                log("RX " + txt)
                if sending and typ == TYPE_ACK and f[6:12] == rmac and f[14:28] == MAGIC[:14]:
                    sending = False
                    log("ACK received after %d requests -> stopped sending; "
                        "router now waits in upgrade mode (power-cycle it when done)" % sent)
    finally:
        os.close(fd)
    log("done, %d request frames sent" % sent)


if __name__ == "__main__":
    main()
