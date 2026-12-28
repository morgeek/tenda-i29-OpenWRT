#!/usr/bin/env python3
"""Minimal read-only TFTP server for the U-Boot session of docs/guides/UART_RAM_BOOT.md. No install, macOS and Linux.

    sudo python3 -I tools/tftp_serve.py DIRECTORY [--bind 192.168.2.2] [--port 69]

Serves the plain files of DIRECTORY, and nothing else: no write, no sub-directory. One transfer at a time, with the
options that U-Boot asks for (blksize, tsize, timeout). Prints each request and how it ended. Ctrl-C stops it.
"""
import argparse
import os
import socket
import struct
import sys
import time

RRQ, DATA, ACK, ERROR, OACK = 1, 3, 4, 5, 6
TRIES, WAIT = 6, 1.0


def note(text):
    print("%s %s" % (time.strftime("%H:%M:%S"), text), flush=True)


def send_file(sock, peer, data, options):
    """Lock-step transfer. Returns None when complete, else the reason."""
    try:
        size = min(max(int(options.get("blksize", 512)), 8), 1468)
    except ValueError:
        size = 512
    answer = b""
    for key, val in (("blksize", size), ("tsize", len(data)), ("timeout", options.get("timeout", ""))):
        if key in options:
            answer += key.encode() + b"\0" + str(val).encode() + b"\0"
    number = 0 if answer else 1
    packet = struct.pack(">H", OACK) + answer
    while True:
        if number:
            packet = struct.pack(">HH", DATA, number & 0xffff) + data[(number - 1) * size:number * size]
        for _ in range(TRIES):
            sock.sendto(packet, peer)
            end = time.monotonic() + WAIT
            acked = False
            while not acked and time.monotonic() < end:
                sock.settimeout(max(end - time.monotonic(), 0.01))
                try:
                    reply, sender = sock.recvfrom(1500)
                except socket.timeout:
                    break
                if sender != peer or len(reply) < 4:
                    continue
                op, value = struct.unpack(">HH", reply[:4])
                if op == ERROR:
                    return "refused by the router: " + reply[4:].split(b"\0")[0].decode("latin1")
                acked = op == ACK and value == number & 0xffff
            if acked:
                break
        else:
            return "no answer after block %d" % number
        if number and number * size > len(data):
            return None
        number += 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("directory")
    ap.add_argument("--bind", default="192.168.2.2")
    ap.add_argument("--port", type=int, default=69)
    args = ap.parse_args()
    root = os.path.realpath(args.directory)
    files = sorted(f for f in os.listdir(root) if os.path.isfile(os.path.join(root, f)))
    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        server.bind((args.bind, args.port))
    except OSError as err:
        sys.exit("cannot listen on %s:%d (%s). Is the adapter set to that address, the cable in LAN1, and sudo used?" % (args.bind, args.port, err))
    note("serving %s on %s:%d: %s" % (root, args.bind, args.port, ", ".join(files) or "no file"))
    while True:
        packet, peer = server.recvfrom(1500)
        if len(packet) < 4 or struct.unpack(">H", packet[:2])[0] != RRQ:
            continue
        parts = packet[2:].decode("latin1").split("\0")
        name, options = parts[0], {k.lower(): v for k, v in zip(parts[2::2], parts[3::2])}
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind((args.bind, 0))
            path = os.path.join(root, name)
            if os.path.basename(name) != name or not os.path.isfile(path) or os.path.dirname(os.path.realpath(path)) != root:
                note("%s asks for %r: not found" % (peer[0], name))
                sock.sendto(struct.pack(">HH", ERROR, 1) + b"File not found\0", peer)
                continue
            with open(path, "rb") as fh:
                data = fh.read()
            note("%s asks for %s (%d bytes)" % (peer[0], name, len(data)))
            start = time.monotonic()
            problem = send_file(sock, peer, data, options)
            note(problem and "FAILED: " + problem or "sent in %.1f s" % (time.monotonic() - start))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
