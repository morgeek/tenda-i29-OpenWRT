#!/usr/bin/env python3
"""tools/tftp_serve.py: a transfer as U-Boot asks for it, with a lost packet, and what it must refuse."""
import os
import random
import socket
import struct
import subprocess
import sys
import tempfile
import time

SERVER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "tftp_serve.py")
failures = 0


def check(ok, what):
    global failures
    print(("ok   " if ok else "FAIL ") + what)
    failures += not ok


def fetch(port, name, options=(), drop=()):
    """Returns the content, or the error text."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(5)
    ask = b"\0\x01" + name.encode() + b"\0octet\0" + b"".join(k + b"\0" + v + b"\0" for k, v in options)
    s.sendto(ask, ("127.0.0.1", port))
    size, data, expected, seen = 512, b"", 1, set()
    while True:
        p, peer = s.recvfrom(2000)
        op, n = struct.unpack(">HH", p[:4])
        if op == 5:
            return p[4:].split(b"\0")[0].decode()
        if op == 6:
            got = p[2:].split(b"\0")
            opts = dict(zip(got[0::2], got[1::2]))
            size = int(opts.get(b"blksize", b"512"))
            fetch.tsize = int(opts.get(b"tsize", b"0"))
            s.sendto(b"\0\x04\0\0", peer)
            continue
        if n in drop and n not in seen:         # the acknowledgement is lost once: the block must come again
            seen.add(n)
            continue
        if n == expected & 0xffff:
            data += p[4:]
            expected += 1
        s.sendto(struct.pack(">HH", 4, n), peer)
        if len(p) - 4 < size:
            return data


with tempfile.TemporaryDirectory() as d:
    root = os.path.join(d, "tftp")
    os.mkdir(root)
    big, exact = random.randbytes(1468 * 900 + 77), random.randbytes(1468 * 3)
    for name, content in (("big.bin", big), ("exact.bin", exact), ("../secret", b"no")):
        with open(os.path.join(root, name), "wb") as fh:
            fh.write(content)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    p = subprocess.Popen([sys.executable, SERVER, root, "--bind", "127.0.0.1", "--port", str(port)], stdout=subprocess.DEVNULL)
    try:
        time.sleep(1)
        uboot = ((b"timeout", b"5"), (b"tsize", b"0"), (b"blksize", b"1468"))
        check(fetch(port, "big.bin", uboot) == big and fetch.tsize == len(big), "transfer with U-Boot's options, size announced")
        check(fetch(port, "big.bin", uboot, drop=(1, 450)) == big, "a lost packet is sent again")
        check(fetch(port, "exact.bin", uboot) == exact, "size multiple of the block: ends with an empty block")
        check(fetch(port, "exact.bin") == exact, "transfer without options (512-byte blocks)")
        for name in ("../secret", "nothing.bin", "/etc/passwd"):
            check(fetch(port, name) == "File not found", "%s refused" % name)
    finally:
        p.terminate()
sys.exit(1 if failures else 0)
