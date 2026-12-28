#!/usr/bin/env python3
"""tenda_probe_linux.py - Tenda i29 U-Boot network-upgrade PROBE (Linux, AF_PACKET).

Same strict behaviour as tenda_probe.py (macOS). It only ever transmits:
EtherType 0x5151, payload "TENDA_UPGRADE\\0", type=1 (request), restore_flag=0,
60 bytes, every 200 ms to the router MAC and to broadcast, for at most 120 s,
and stops sending at the first type 0x0d ACK from the router MAC.
There is no code able to build 0x5252 frames or types 2/4/5, so U-Boot can
never reach do_flash / "sf erase" because of it.

Side effect when ACKed: U-Boot stays in upgrade mode (no boot), ends in
"Upgrade overtime" then LED on -> MANUAL POWER CYCLE required afterwards.

U-Boot only listens on the LAN1 socket (eth0_4, internal L switch); the LAN0/PoE
socket (eth1) is dead under U-Boot. See docs/guides/UBOOT_RECOVERY_G2.md.

Needs root or CAP_NET_RAW. Docker example:
  docker run --rm --name tenda-probe --network host --cap-add NET_RAW \\
    -v "$PWD":/w python:3-alpine python3 /w/tenda_probe_linux.py eth0 58:d9:d5:aa:bb:cc --listen-only --duration 5
"""
import argparse, select, socket, struct, time

ETH_REQ = 0x5151
ETH_DATA = 0x5252            # only recognised on RECEIVE, never sent
MAGIC = b"TENDA_UPGRADE\0"
TYPE_REQUEST = 1             # the only type this tool can send
TYPE_ACK = 0x0D
BCAST = b"\xff" * 6
ETH_P_ALL = 0x0003


def mac_bytes(s):
    b = bytes(int(x, 16) for x in s.split(":"))
    if len(b) != 6:
        raise ValueError("bad MAC: " + s)
    return b


def mac_str(b):
    return ":".join("%02x" % x for x in b)


def iface_mac(ifname):
    with open("/sys/class/net/%s/address" % ifname) as f:
        return mac_bytes(f.read().strip())


def build_request(dst, src):
    """The ONLY frame builder: 0x5151 / type 1 / restore_flag 0, 60 bytes."""
    payload = bytearray(46)
    payload[0:len(MAGIC)] = MAGIC
    struct.pack_into(">H", payload, 0x22, TYPE_REQUEST)
    struct.pack_into(">H", payload, 0x26, 0)
    frame = dst + src + struct.pack(">H", ETH_REQ) + bytes(payload)
    assert len(frame) == 60 and frame[12:14] == b"\x51\x51"
    assert struct.unpack_from(">H", frame, 14 + 0x22)[0] == TYPE_REQUEST
    return frame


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
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(ETH_P_ALL))
    s.bind((a.iface, 0))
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
                    s.send(r)
                    sent += 1
                next_tx = now + a.interval
            r, _, _ = select.select([s], [], [], 0.05)
            if not r:
                continue
            f = s.recv(65535)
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
        s.close()
    log("done, %d request frames sent" % sent)


if __name__ == "__main__":
    main()
