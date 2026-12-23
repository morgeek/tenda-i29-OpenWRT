#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The limit on failed logins (100-ubus-limit-failed-logins.patch) against the real uhttpd, rpcd and procd of OpenWrt.

Runs in the network of an OpenWrt started by its own init, with the patched uhttpd and uhttpd_ubus.so in it and the root
password "Right-Pass-1": README.md, "How it was tested". Clients are addresses of its loopback, 127.0.0.N and fd29::1 to fd29::30.
    python3 test_login_limit.py [WAIT FORGET]     seconds, for a build with shorter times than 60 and 900
"""
import http.client
import json
import socket
import sys
import threading
import time

WAIT, FORGET = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (60, 0)
NOBODY = "0" * 32
DENIED, LIMIT = 6, -32004
failures = 0


def check(ok, what, detail=""):
    global failures
    print("  %-5s%s%s" % ("ok" if ok else "FAIL", what, "" if ok else ": %s" % (detail,)), flush=True)
    failures += not ok


def post(src, body, path="/ubus", headers=None):
    dst = "::1" if ":" in src else "127.0.0.1"
    c = http.client.HTTPConnection(dst, 80, timeout=90, source_address=(src, 0))
    c.request("POST", path, json.dumps(body), dict({"Content-Type": "application/json"}, **(headers or {})))
    r = json.loads(c.getresponse().read())
    c.close()
    return r


def call(sid, obj, method, args, n=1):
    return {"jsonrpc": "2.0", "id": n, "method": "call", "params": [sid, obj, method, args]}


def code(r):
    """0, or the ubus status, or the JSON-RPC error."""
    return r["error"]["code"] if "error" in r else r["result"][0]


def login(src, password="wrong", **more):
    return post(src, call(NOBODY, "session", "login", dict({"username": "root", "password": password}, **more)))


def codes(src, n, password="wrong"):
    return [code(login(src, password)) for _ in range(n)]


def main():
    print("=== an address that gets it wrong")
    r = login("127.0.0.9", "Right-Pass-1")
    check(code(r) == 0, "the right password opens a session", r)
    sid = r["result"][1]["ubus_rpc_session"]
    r = codes("127.0.0.2", 6)
    check(r == [DENIED] * 5 + [LIMIT], "five wrong passwords are checked, the sixth is not", r)
    t0 = time.time()
    r = codes("127.0.0.2", 1, "Right-Pass-1")
    check(r == [LIMIT], "nor is the right one, so that the answer says nothing", r)
    r = code(post("127.0.0.2", call(sid, "system", "board", {})))
    check(r == 0, "a session that is open goes on working from there", r)
    r = codes("127.0.0.3", 1, "Right-Pass-1")
    check(r == [0], "other addresses are not concerned", r)

    print("=== ways around")
    r = [code(x) for x in post("127.0.0.4", [call(NOBODY, "session", "login", {"username": "root", "password": "p%d" % i}, i) for i in range(30)])]
    check(r == [DENIED] * 5 + [LIMIT] * 25, "thirty tries in one request: five are checked", r)
    out, gate = [], threading.Barrier(40)

    def one():
        gate.wait()
        out.append(code(login("127.0.0.5")))
    threads = [threading.Thread(target=one) for _ in range(40)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    check(sorted(out) == [LIMIT] * 35 + [DENIED] * 5, "forty connections at the same time: five are checked", sorted(out))
    rest = [code(post("127.0.0.6", {"jsonrpc": "2.0", "id": 1, "method": "login", "params": {"username": "root", "password": "wrong"}}, "/ubus/call/session")) for _ in range(3)]
    r = rest + codes("127.0.0.6", 3)
    check(r == [DENIED] * 5 + [LIMIT], "the two forms of request (/ubus and /ubus/call/session) share the count", r)
    r = [code(post("127.0.0.7", call(NOBODY, "session", "login", {}))) for _ in range(8)]
    check(r == [2] * 8 and codes("127.0.0.7", 6) == [DENIED] * 5 + [LIMIT], "a request without a password is not a try, and does not clear the count", r)
    r = [codes("127.0.0.8", 4) + codes("127.0.0.8", 1, "Right-Pass-1") for _ in range(2)]
    check(r == [[DENIED] * 4 + [0]] * 2, "a login clears the count: four mistakes, twice, are nobody's problem", r)

    print("=== many addresses")
    r = [codes("fd29::%d" % i, 1)[0] for i in range(1, 31)]
    check(r == [DENIED] * 20 + [LIMIT] * 10, "IPv6: a host can take any number of them, so new ones share twenty tries per minute", r)
    check(codes("127.0.0.10", 1, "Right-Pass-1") == [0], "IPv4 is not held up by that")
    n = [codes("127.0.%d.%d" % (1 + i // 200, 1 + i % 200), 1)[0] for i in range(300)]
    check(n == [DENIED] * 300, "300 addresses, more than the table holds: each may still try", len(n))

    print("=== after the wait")
    while time.time() < t0 + WAIT + 1.5:
        time.sleep(0.2)
    # 127.0.0.2 made room for the 300 above. These two are asked at the same moment as it was, in the same state
    r = codes("127.0.0.11", 5)
    t1 = time.time()
    check(r == [DENIED] * 5 and codes("127.0.0.11", 1) == [LIMIT], "another one that gets it wrong", r)
    time.sleep(WAIT - 2)
    r = codes("127.0.0.11", 1, "Right-Pass-1")
    check(r == [LIMIT], "still closed two seconds before the end", r)
    time.sleep(max(0.0, t1 + WAIT + 1.2 - time.time()))
    r = codes("127.0.0.11", 2)
    t2 = time.time()
    check(r == [DENIED, LIMIT], "after %d s one try, not five" % WAIT, r)
    if FORGET:
        time.sleep(max(0.0, t2 + WAIT + 1.2 - time.time()))
        r = codes("127.0.0.11", 1, "Right-Pass-1")
        check(r == [0], "the right password then passes", r)
        r = codes("127.0.0.11", 6)
        check(r == [DENIED] * 5 + [LIMIT], "and the count starts again from zero", r)
        time.sleep(FORGET + 1.2)
        r = codes("127.0.0.11", 6)
        check(r == [DENIED] * 5 + [LIMIT], "so it does after %d s without a try" % FORGET, r)

    print("\n%s" % ("ALL OK" if not failures else "%d FAILURE(S)" % failures))
    return 1 if failures else 0


if __name__ == "__main__":
    socket.setdefaulttimeout(90)
    sys.exit(main())
