#!/usr/bin/env python3
"""Tell a real boot log from contact noise in a capture made by tools/uart_capture.py.

usage: uart_check.py CAPTURE.log [...]

Prints, per file: size, share of printable bytes, share of 00 bytes, longest printable run,
the boot markers found, and a verdict:
  TEXT   readable boot log: the wiring is right
  WRONG_SPEED  bytes arrive steadily but are not text: likely another speed, or RX on the wrong pad
  NOISE  short bursts, many 00 bytes: contact noise (wires not held, ground missing)
  EMPTY  nothing received: wrong pad, or the i29 sends nothing on it
Offline only: it reads files, never a serial port.
"""
import re
import sys

MARKERS = [
    ("U-Boot banner", rb"U-Boot \d{4}"),
    ("DRAM size", rb"DRAM:"),
    ("boot countdown", rb"Hit any key|autoboot|stop autoboot"),
    ("kernel start", rb"Starting kernel|## Booting kernel"),
    ("Linux banner", rb"Linux version \d"),
    ("console", rb"ttyLTQ0|console \["),
    ("login prompt", rb"login:|Please press Enter"),
    ("Tenda upgrade listener", rb"TENDA|[Uu]pgrade"),
]

PRINTABLE = set(range(0x20, 0x7F)) | {0x09, 0x0A, 0x0D}


def analyse(data):
    n = len(data)
    if n == 0:
        return {"bytes": 0, "printable": 0.0, "nul": 0.0, "longest": 0, "markers": [], "verdict": "EMPTY"}
    printable = sum(1 for b in data if b in PRINTABLE) / n
    nul = data.count(0) / n
    longest = max((len(m) for m in re.findall(rb"[\x20-\x7e\t\r\n]{4,}", data)), default=0)
    markers = [name for name, rx in MARKERS if re.search(rx, data)]
    if printable >= 0.85 and longest >= 40:
        verdict = "TEXT"
    elif n >= 2000 and nul < 0.2 and printable < 0.85:
        verdict = "WRONG_SPEED"
    else:
        verdict = "NOISE"
    return {"bytes": n, "printable": printable, "nul": nul, "longest": longest,
            "markers": markers, "verdict": verdict}


ADVICE = {
    "TEXT": "the wiring is right; keep this file (outside the repository) and look for the U-Boot banner",
    "WRONG_SPEED": "check 115200 8N1 first, then try the other pad (2 <-> 3)",
    "NOISE": "solder the wires (or a header), check GND on pad 1, then capture again",
    "EMPTY": "move the RX wire to the other pad (2 <-> 3); check with the multimeter which pad moves at boot",
}


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    worst = 0
    for path in argv[1:]:
        with open(path, "rb") as f:
            r = analyse(f.read())
        print("%s: %d bytes, %.0f %% printable, %.0f %% 00, longest text run %d, markers: %s" % (
            path, r["bytes"], 100 * r["printable"], 100 * r["nul"], r["longest"],
            ", ".join(r["markers"]) or "none"))
        print("  verdict: %s: %s" % (r["verdict"], ADVICE[r["verdict"]]))
        worst = max(worst, 0 if r["verdict"] == "TEXT" else 1)
    return worst


if __name__ == "__main__":
    sys.exit(main(sys.argv))
