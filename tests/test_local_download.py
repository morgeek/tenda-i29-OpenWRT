#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""tools/hwtest/local_download.py: what it concludes, and a run on this computer with a client that does what the page does.

With real TCP and one fault at a time between a PC and a phone, in network namespaces (a minute for each, on one processor):
  docker run --rm --cpuset-cpus 1 --cap-add NET_ADMIN --cap-add SYS_ADMIN --security-opt apparmor=unconfined -v "$PWD:/r:ro" debian:trixie-slim \\
    sh -c 'apt-get -qq update; apt-get -qqy install iproute2 ethtool python3 > /dev/null; python3 /r/tests/test_local_download.py bursts air order phone radio'
"""
import importlib.util
import io
import json
import re
import socket
import subprocess
import sys
import threading
import time
from contextlib import redirect_stdout
from pathlib import Path
from urllib.parse import urlparse

TOOL = Path(__file__).resolve().parent.parent / "tools/hwtest/local_download.py"
spec = importlib.util.spec_from_file_location("local_download", TOOL)
ld = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ld)

FAULTS = {  # name: the queue between the bridge and the phone, the window of the phone, what must be concluded
    "bursts": (["root tbf rate 330mbit burst 15k limit 60k"], 0, "BURSTS ARE LOST"),
    "air": (["root netem loss 0.5% rate 330mbit limit 20000"], 0, "FRAMES ARE LOST, sent evenly or not, and that is the limit"),
    "order": (["root handle 1: tbf rate 330mbit burst 100k limit 8m", "parent 1: netem delay 2ms reorder 99% limit 20000"], 0, "ORDER"),
    "phone": (["root tbf rate 330mbit burst 100k limit 8m"], 40000, "THE PHONE"),
    "radio": (["root tbf rate 120mbit burst 100k limit 8m"], 0, "NOTHING IS LOST: the radio is the limit"),
}


def get(host, port, path, room=0):
    with socket.socket() as s:
        if room:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, room)
        s.connect((host, port))
        s.sendall(f"GET {path} HTTP/1.0\r\nHost: {host}\r\n\r\n".encode())
        head, size = b"", 0
        while part := s.recv(1 << 18):
            size += len(part)
            head += part if len(head) < 1 << 16 else b""
    return head.split(b"\r\n\r\n", 1)[-1], size


def client(url, room=0):
    """What the page does."""
    at = urlparse(url)
    for run in json.loads(get(at.hostname, at.port, "/plan")[0]):
        all_ = [threading.Thread(target=get, args=(at.hostname, run["port"], f"/data?run={run['run']}", room)) for _ in range(run["connections"])]
        for one in all_:
            one.start()
        for one in all_:
            one.join()
        time.sleep(0.2)
    get(at.hostname, at.port, "/end")


def model(name):
    queues, room, wanted = FAULTS[name]

    def do(line):
        subprocess.run(line.split(), check=True)

    for place in ("pc", "ap", "phone"):
        do(f"ip netns add {name}-{place}")
    pc, ap, phone = (f"ip netns exec {name}-{place}" for place in ("pc", "ap", "phone"))
    do(f"ip link add wire netns {name}-pc type veth peer name lan0 netns {name}-ap")
    do(f"ip link add wlan netns {name}-phone type veth peer name wifi netns {name}-ap")
    do(f"{ap} ip link add br0 type bridge")
    for line in ("set lan0 master br0 up", "set wifi master br0 up", "set br0 up"):
        do(f"{ap} ip link {line}")
    for where, link, address in ((pc, "wire", "10.9.0.1/24"), (phone, "wlan", "10.9.0.2/24")):
        do(f"{where} ip addr add {address} dev {link}")
        do(f"{where} ip link set {link} up")
    for where, link in ((pc, "wire"), (ap, "wifi"), (phone, "wlan")):
        do(f"{where} ethtool -K {link} tso off gso off gro off")
    do(f"{pc} tc qdisc add dev wire root tbf rate 1gbit burst 32k limit 4m")
    do(f"{phone} tc qdisc add dev wlan root netem delay 3ms limit 20000")  # the acknowledgements wait for the radio
    for line in queues:
        do(f"{ap} tc qdisc add dev wifi {line}")
    server = subprocess.Popen(f"{pc} {sys.executable} -u {TOOL}".split(), stdout=subprocess.PIPE, text=True)
    try:
        while "On the phone" not in server.stdout.readline():
            pass
        subprocess.run(f"{phone} {sys.executable} {__file__} http://10.9.0.1:8000 {room}".split(), check=True)
        time.sleep(0.5)
    finally:
        server.terminate()
    said = server.stdout.read()
    print(f"== {name}\n{said}")
    return said.strip().split("\n")[-1].startswith(wanted)


def one(rate=130, lost=0.0, again=0, twice=0, phone=0, buffer=0, busy=100):
    return {"rate": rate, "lost": lost, "again": again, "twice": twice, "order": 0, "rtt": 4, "least": 3, "window": 20, "phone": phone, "buffer": buffer, "busy": busy}


def verdicts():
    slow, bad = one(lost=0.6, again=400), one(rate=150, lost=0.5, again=400)
    for m, wanted in (
        ([slow, one(150, 0.1), one(), one(290), bad], "BURSTS ARE LOST"),
        ([slow, one(100, 0.5), one(), one(290, 0.5), bad], "FRAMES ARE LOST, sent evenly or not, and that is the limit"),
        ([slow, one(100, 0.5), one(), one(140, 0.5), bad], "FRAMES ARE LOST, sent evenly or not, but they are not the limit"),
        ([slow, one(100, 0.5), one(), None, bad], "FRAMES ARE LOST, sent evenly or not. No BBR"),
        ([one(lost=0.6, again=400, twice=300), one(100, 0.5), one(), one(290), bad], "ORDER"),
        ([one(), one(), one(), one(), one()], "NOTHING IS LOST: the radio is the limit"),
        ([one(), one(), one(), one(300), one()], "NOTHING IS LOST, and yet BBR is faster"),
        ([one(), one(), one(), None, one()], "NOTHING IS LOST: the radio is the limit"),
        ([one(phone=80), one(), one(), one(300), one()], "THE PHONE"),
        ([one(busy=30), one(), one(), one(300), one()], "THIS COMPUTER"),
        ([one(buffer=60), one(), one(), one(300), one()], "THIS COMPUTER"),
        ([one(), one(), one(), one(), one(rate=250)], "The first and the last download"),
        ([one(lost=None), one(lost=None), one(lost=None), None, one(lost=None)], "The kernel of this computer"),
        ([one(), None, one(), one(), one()], "A download is missing"),
        ([None] * 5, "A download is missing"),
    ):
        said = ld.verdict(m)
        assert said.startswith(wanted), (wanted, said)


def measures():
    at = lambda acked, segments, again, busy: {"rtt": 4000, "window": 20, "again": again, "acked": acked, "least_rtt": 3000, "segments": segments,
                                               "busy": busy, "phone": busy // 2, "buffer": 0, "twice": 0, "order": 0}
    seen = [(0, at(0, 0, 0, 0)), (2, at(9_000_000, 5000, 100, 2_000_000)), (7, at(34_000_000, 25000, 200, 7_000_000)), (7.9, at(40_000_000, 29000, 300, 7_900_000))]
    m = ld.measure([seen, seen])
    assert round(m["rate"], 1) == round(2 * 31e6 * 8 / 1e6 / 5.9, 1) and round(m["lost"], 3) == round(100 * 200 / 24000, 3), m  # the first two seconds do not count
    assert m["busy"] == 100 and m["phone"] == 50 and m["rtt"] == 4 and m["least"] == 3, m
    assert ld.measure([seen[:2]]) is None and ld.measure([]) is None  # the phone went away at once
    short = {"rtt": 4000, "window": 20, "again": 1, "acked": 10}  # Linux 4.4
    assert ld.measure([[(2, short), (8, {**short, "acked": 9_000_000})]])["lost"] is None


def here():
    """The whole program on this computer, with short downloads."""
    ld.SECONDS, ld.SKIP = 1.2, 0.3
    said = io.StringIO()
    with redirect_stdout(said):
        s = ld.server(0, False)
        port = s.server_address[1]
        s.plan = ld.plan(port, [s])
        threading.Thread(target=s.serve_forever, daemon=True).start()
        client(f"http://127.0.0.1:{port}")
        assert b"button" in get("127.0.0.1", port, "/")[0] and b"404" not in get("127.0.0.1", port, "/")[0]
        time.sleep(0.2)
        s.shutdown()
    text = said.getvalue()
    rates = {name: int(rate) for name, rate in re.findall(r"^(.{21}) *(\d+) ", text, re.M)}
    assert len(rates) == 4 and "4 with BBR" in text and "not done" in text, text
    assert all(value > 100 for value in rates.values()), text
    assert 150 < rates[f"{'4 without bursts':21}"] < 300, text  # it holds its rate: 240 Mb/s


if __name__ == "__main__":
    if sys.argv[1:] and sys.argv[1].startswith("http"):
        client(sys.argv[1], int(sys.argv[2]))
        sys.exit()
    verdicts()
    measures()
    if sys.platform == "linux":
        here()
    wrong = [name for name in sys.argv[1:] if not model(name)]
    assert not wrong, f"wrong conclusion: {', '.join(wrong)}"
    print("local_download: ok")
