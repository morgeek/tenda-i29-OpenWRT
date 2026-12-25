#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Why is a download from a computer on the cable to a phone slower than one from the Internet?

On a Linux computer wired to the i29:   sudo python3 local_download.py [port, 8000]
Open the address it prints on the phone, 2 m from the i29, and press Start: less than a minute, five downloads.
Without sudo the download with BBR is left out. No setting is changed, on the computer or on the i29, and
the result holds no address. What it means: docs/reference/WIFI_LOCAL_DOWNLOAD_6.12.md
"""
import json
import os
import socket
import struct
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

SECONDS, SKIP = 8, 2  # of each download, and at its start, before the measure
RUNS = (  # name, connections, bytes per second of each (0: as fast as it can), BBR
    ("4 connections", 4, 0, False),
    ("4 without bursts", 4, 7_500_000, False),
    ("1 connection", 1, 0, False),
    ("4 with BBR", 4, 0, True),
    ("4 connections again", 4, 0, False),
)
SO_MAX_PACING_RATE, TCP_CONGESTION = 47, 13
INFO = {  # struct tcp_info of Linux: where, what. An old kernel gives a shorter one
    "rtt": (68, "I"), "window": (80, "I"), "again": (100, "I"), "acked": (120, "Q"), "least_rtt": (148, "I"), "segments": (156, "I"),
    "busy": (168, "Q"), "phone": (176, "Q"), "buffer": (184, "Q"), "twice": (216, "I"), "order": (220, "I"),
}
PAGE = """<!DOCTYPE html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Local download</title>
<body style="font:18px sans-serif;margin:2em"><p>2 m from the i29, on 5 GHz, screen on.</p>
<button style="font-size:1.5em;padding:.5em 1em">Start</button><pre></pre><script>
const out = document.querySelector("pre"), button = document.querySelector("button");
async function read(url) {
	let n = 0;
	const body = (await fetch(url, {cache: "no-store"})).body.getReader();
	for (let part; !(part = await body.read()).done;) n += part.value.length;
	return n;
}
button.onclick = async () => {
	button.disabled = true;
	for (const run of await (await fetch("/plan")).json()) {
		out.textContent += run.name + ": ";
		const all = await Promise.all(Array.from({length: run.connections}, () =>
			read(`http://${location.hostname}:${run.port}/data?run=${run.run}`).catch(() => 0)));
		out.textContent += Math.round(all.reduce((a, b) => a + b) * 8 / 1e6 / run.seconds) + " Mb/s\\n";
		await new Promise(next => setTimeout(next, 700));
	}
	await fetch("/end");
	out.textContent += "Finished: the result is on the computer.";
	button.disabled = false;
};
if (location.hash == "#start") button.click();
</script>"""
DATA = os.urandom(1 << 18)
flows, lock = {}, threading.Lock()


def tcp_info(sock):
    raw = sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_INFO, 256)
    return {k: struct.unpack_from("=" + f, raw, at)[0] for k, (at, f) in INFO.items() if at + struct.calcsize(f) <= len(raw)}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def answer(self, body, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/":
            self.answer(PAGE.encode(), "text/html")
        elif url.path == "/plan":
            with lock:
                flows.clear()
            self.answer(json.dumps(self.server.plan).encode(), "application/json")
        elif url.path == "/end":
            self.answer(b"", "text/plain")
            print(report(), flush=True)
        elif url.path == "/data":
            self.data(int(parse_qs(url.query)["run"][0]))
        else:
            self.send_error(404)

    def data(self, run):
        sock = self.connection
        if RUNS[run][2]:
            sock.setsockopt(socket.SOL_SOCKET, SO_MAX_PACING_RATE, RUNS[run][2])
        self.wfile.write(b"HTTP/1.0 200 OK\r\nContent-Type: application/octet-stream\r\nCache-Control: no-store\r\nAccess-Control-Allow-Origin: *\r\n\r\n")
        sock.settimeout(SECONDS + 5)
        begin = time.monotonic()
        seen = [(0, tcp_info(sock))]
        try:
            while (now := time.monotonic() - begin) < SECONDS:
                sock.send(DATA)
                if now - seen[-1][0] > 0.1:
                    seen.append((now, tcp_info(sock)))
        except OSError:
            pass  # the phone has gone: what is known stays
        with lock:
            flows.setdefault(run, []).append(seen)


def measure(run):
    """One download: its rate in Mb/s, then what its connections say of it, from SKIP seconds on."""
    total = dict.fromkeys(("rate", "segments", "again", "twice", "order", "busy", "phone", "buffer", "time"), 0)
    rtt, least, window = [], [], []
    for seen in run:
        part = [s for s in seen if s[0] >= SKIP]
        if len(part) < 2:
            continue
        (t0, a), (t1, b) = part[0], part[-1]
        total["rate"] += (b["acked"] - a["acked"]) * 8 / 1e6 / (t1 - t0)
        total["time"] += t1 - t0
        for key in ("segments", "again", "twice", "order", "busy", "phone", "buffer"):
            total[key] = None if total[key] is None or key not in b else total[key] + b[key] - a[key]
        rtt += [s[1]["rtt"] / 1000 for s in part]
        window += [s[1]["window"] for s in part]
        least.append(b.get("least_rtt", 0) / 1000)
    if not rtt:
        return None
    middle = lambda values: sorted(values)[len(values) // 2]
    share = lambda part, whole: None if part is None or not whole else 100 * part / whole
    return {"rate": total["rate"], "lost": share(total["again"], total["segments"]), "again": total["again"], "twice": total["twice"], "order": total["order"],
            "rtt": middle(rtt), "least": min(least), "window": middle(window), "phone": share(total["phone"], total["busy"]),
            "buffer": share(total["buffer"], total["busy"]), "busy": share(total["busy"], total["time"] * 1e6)}


def verdict(m):
    """m: a measure for each of RUNS, None for one that is missing."""
    first, even, _, bbr, last = m
    if not first or not even or not last:
        return "A download is missing: start again."
    rate, lost = (first["rate"] + last["rate"]) / 2, first["lost"]
    if max(first["rate"], last["rate"]) > 1.5 * min(first["rate"], last["rate"]):
        return "The first and the last download are the same, and one is half as fast again as the other: the air changes too much. Start again."
    if lost is None or first["busy"] is None:
        return "The kernel of this computer does not count enough: use one with Linux 5 or later."
    if first["busy"] < 70 or first["buffer"] > 50:
        return "THIS COMPUTER is the limit: it had nothing to send, or no room for it."
    if first["phone"] > 50:
        return "THE PHONE is the limit: its window was full most of the time."
    if lost >= 0.05 and first["twice"] and first["twice"] > first["again"] / 2:
        return "ORDER: most of the frames sent again had arrived, only too late or out of order."
    if lost >= 0.05 and even["lost"] <= lost / 3:
        return "BURSTS ARE LOST: sent evenly, the same download loses three times fewer frames, or better. A queue is too short for them."
    faster = bbr and bbr["rate"] > 1.25 * rate
    if lost >= 0.05:
        return "FRAMES ARE LOST, sent evenly or not" + (
            ", and that is the limit: BBR, which does not slow down for them, is faster." if faster else ". No BBR here to say whether that is the limit." if not bbr else
            ", but they are not the limit: BBR, which does not slow down for them, is not faster.")
    return "NOTHING IS LOST" + (", and yet BBR is faster: the usual method stops growing too early." if faster else ": the radio is the limit, by its rate or by the number of frames it sends at a time.")


def report():
    with lock:
        m = [measure(flows[i]) if i in flows else None for i in range(len(RUNS))]
    show = lambda v, form: "?" if v is None else format(v, form)
    text = [f"{'':21}{'Mb/s':>6}{'sent again':>12}{'of these twice':>16}{'order':>7}{'rtt ms':>8}{'least':>7}{'window':>8}{'phone full':>12}{'busy':>7}"]
    for run, one in zip(RUNS, m):
        if not one:
            text.append(f"{run[0]:21}not done")
            continue
        text.append(f"{run[0]:21}{one['rate']:6.0f}{show(one['lost'], '10.2f')} %{show(one['twice'], '16')}{show(one['order'], '7')}{one['rtt']:8.1f}{one['least']:7.1f}"
                    f"{one['window']:8}{show(one['phone'], '10.0f')} %{show(one['busy'], '5.0f')} %")
    return "\n".join([*text, "", verdict(m), ""])


def server(port, bbr):
    s = ThreadingHTTPServer(("", port), Handler, bind_and_activate=False)
    s.daemon_threads = True
    if bbr:  # the connections take the method of the socket that accepts them
        s.socket.setsockopt(socket.IPPROTO_TCP, TCP_CONGESTION, b"bbr")
    s.server_bind()
    s.server_activate()
    return s


def plan(port, servers):
    return [{"run": i, "name": name, "connections": n, "port": port + bbr, "seconds": SECONDS}
            for i, (name, n, _, bbr) in enumerate(RUNS) if not bbr or len(servers) > 1]


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    servers = [server(port, False)]
    try:
        servers.append(server(port + 1, True))
    except OSError:
        print("no BBR: it needs sudo, and the module tcp_bbr")
    if os.getuid() == 0 and "SUDO_UID" in os.environ:  # root was for BBR only
        os.setgroups([])
        os.setgid(int(os.environ["SUDO_GID"]))
        os.setuid(int(os.environ["SUDO_UID"]))
    servers[0].plan = plan(port, servers)
    for s in servers[1:]:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    address = "ADDRESS OF THIS COMPUTER"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))  # sends nothing: only asks which address would be used
            address = s.getsockname()[0]
        except OSError:
            pass
    print(f"On the phone: http://{address}:{port}/     Ctrl+C to stop", flush=True)
    try:
        servers[0].serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
