#!/usr/bin/env python3
"""Receive-only UART capture for macOS: the port is opened O_RDONLY, nothing is ever sent.

usage: uart_capture.py -o OUTDIR [-b BAUD] [-t MAX_S] [-q QUIET_S] [-m MIN_BYTES] [port]
Stops after QUIET_S seconds without data once MIN_BYTES were received, or after MAX_S.
Keep OUTDIR outside the repository: a boot log can hold personal data.
"""
import argparse, glob, os, select, sys, termios, time

p = argparse.ArgumentParser()
p.add_argument("-b", type=int, default=115200)
p.add_argument("-t", type=float, default=1800)
p.add_argument("-q", type=float, default=30)
p.add_argument("-m", type=int, default=1)
p.add_argument("-o", required=True, help="output directory, outside the repository")
p.add_argument("port", nargs="?")
a = p.parse_args()
port = a.port or next(iter(sorted(glob.glob("/dev/cu.usbmodem*"))), None)
if not port:
    sys.exit("no /dev/cu.usbmodem* port")

fd = os.open(port, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
t = termios.tcgetattr(fd)
t[0] = t[1] = t[3] = 0                                   # raw, no echo
t[2] = termios.CS8 | termios.CREAD | termios.CLOCAL      # 8N1
t[4] = t[5] = a.b                                        # macOS: the speed is a plain integer
t[6][termios.VMIN] = 0
t[6][termios.VTIME] = 0
termios.tcsetattr(fd, termios.TCSANOW, t)

os.umask(0o077)
base = os.path.join(os.path.abspath(a.o),
                    time.strftime("uart-%Y%m%d-%H%M%S") + f"-{a.b}")
start = last = time.time()
total = 0
print(f"listening on {port} at {a.b} -> {base}.log", flush=True)
with open(base + ".log", "wb", buffering=0) as log, open(base + ".times", "w", buffering=1) as tm:
    while time.time() - start < a.t:
        if total >= a.m and time.time() - last > a.q:
            break
        if not select.select([fd], [], [], 0.5)[0]:
            continue
        try:
            d = os.read(fd, 4096)
        except BlockingIOError:
            continue
        except OSError as e:
            print("port lost:", e)
            break
        if not d:
            if not os.path.exists(port):
                print("port gone")
                break
            time.sleep(0.05)
            continue
        last = time.time()
        tm.write(f"{last - start:.3f} offset={total} len={len(d)}\n")
        log.write(d)
        total += len(d)
print(f"done: {total} bytes in {time.time() - start:.0f}s")
