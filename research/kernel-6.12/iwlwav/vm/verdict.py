#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verdict of one run of run.sh, and the table that compares the drivers.

    python3 verdict.py <console.txt> <wave.log> <name>     # exit 1 on a fault; writes <name>.json next to console.txt
    python3 verdict.py --table <dir>                       # Markdown table of the <name>.json files of <dir>

A run passes when the scenario reached its end, the simulated client joined the 4 networks, the simulated chip saw no
wrong message (BAD), the kernel printed no warning, and two access points started. With the crowd (crowd.sh), as many clients
as the driver takes (limite: 64, or 127) must be there on each band in place of the 4 networks, each time that they were to come
back, and one refused. With every network of /pro/ (nets.sh), all 11 in place of 4, and 10 after one is removed.
"""
import glob
import json
import os
import re
import sys

KERNEL_FAULTS = re.compile(r"WARNING:|BUG:|Oops|Call Trace|Kernel panic|UBSAN|list_(add|del) corruption|"
                           r"Unable to handle|unreferenced object|DMA-API:|INFO: task .* blocked|soft lockup|hung_task")
NETWORKS = 4
ALL = 11        # nets.sh
CROWD = (64, 127)
MEASURES = (("montee_s", "`wifi up` to two access points started", "s", 1),
            ("modules_B", "modules in memory", "MB", 1e6),
            ("mem_avant_kB", "memory available before `wifi up`", "MB", 1e3),
            ("utilise_wifi_kB", "taken by `wifi up`", "MB", 1e3),
            ("fuite_kB", "change after rename, removal and 3 restarts", "MB", 1e3))


def verdict(console, wave, name=""):
    m = {k: int(v) for k, v in re.findall(r"\b(\w+)=(-?\d+)", " ".join(re.findall(r"MESURE (.*)", console)))}
    joined = re.findall(r"station: end of the list, (\d+) network", wave)
    faults = []
    if "=== FINI" not in console:
        faults.append("the scenario did not reach its end")
    networks = ALL if "reseaux" in m else NETWORKS
    crowd = re.findall(r"crowd: radio (\d): (\d+) of (\d+) in .*, (\d+) refused", wave)
    if "foule" in m:
        limit = m.get("limite")
        if limit not in CROWD:
            faults.append("the driver takes %s clients on a band" % limit)
        for key in [k for k in m if k.startswith("foule") and k != "foule_partis"]:
            if m[key] != limit:
                faults.append("%s: %d clients on a band, not %s" % (key, m[key], limit))
        if m.get("foule_partis", 999) >= (limit or 0):
            faults.append("nobody was sent away")
        for radio in "01":
            seen = [(int(here), int(refused)) for r, here, _, refused in crowd if r == radio]
            if not seen or any(s != (limit, 1) for s in seen):
                faults.append("radio %s: the simulated chip counted (there, refused): %s" % (radio, seen))
    elif not joined or int(joined[-1]) < networks:
        faults.append("the simulated client joined %s network(s) of %d" % (joined[-1] if joined else "no", networks))
    if "reseaux" in m:
        for key in [k for k in m if k.startswith("reseaux")] + ["noms_gardes"]:
            want = {"reseaux": ALL, "noms_gardes": 6}.get(key, ALL - 1)
            if m.get(key) != want:
                faults.append("%s: %s, not %d" % (key, m.get(key), want))
        # cake once and rules on two hooks after a restart of the Wi-Fi; nothing left without a limit, nor after the network. U-APSD
        # said by the driver for both bands, and asked for by the settings of both
        for key, want in (("limites", 12), ("limites_enlevees", 0), ("limites_du_parti", 0), ("uapsd", 22)):
            if m.get(key) != want:
                faults.append("%s: %s, not %d" % (key, m.get(key), want))
    bad = [line for line in wave.splitlines() if "BAD" in line]
    if bad:
        faults.append("%d wrong message(s) seen by the simulated chip, first: %s" % (len(bad), bad[0].strip()))
    warn = [line for line in console.splitlines() if KERNEL_FAULTS.search(line)]
    if warn:
        faults.append("%d kernel warning line(s), first: %s" % (len(warn), warn[0].strip()))
    # The thermal guard must switch antennas with our driver (plan A, patch 0006). MaxLinear's (plan B) answers EBUSY to
    # its CoC vendor command on 6.12 (2026-12-18, not understood yet), so i29-thermal falls back to the TX power there:
    # reported in the measures, not a fault.
    if "=== THERMAL" in console and m.get("antennes_restees", 1) != 0:
        faults.append("thermal guard: %d radio(s) not back to all antennas when cool" % m.get("antennes_restees", -1))
    if "=== THERMAL" in console and not name.endswith("B") and m.get("antennes", 0) < 2:
        faults.append("thermal guard: %d of 2 radios on one antenna when hot" % m.get("antennes", 0))
    # The channel at night (F4) needs the load of each channel, which only our driver gives (patch 0059)
    if "=== CHANNEL" in console and not name.endswith("B"):
        got = tuple(m.get(k) for k in ("canal_avant", "canal_apres", "canal_ensuite", "canal_reglage", "reseaux_24"))
        if got != (11, 1, 1, 1, 2):
            faults.append("the channel at night: before, after, the next time, in the settings, networks: %s" % (got,))
    # Beacon protection off on the WPA3 network with our driver (plan A, wifi-scripts/i29.uc), which has no beacon key;
    # MaxLinear's (plan B) keeps OpenWrt's default
    if "beacon_prot_on" in m and not name.endswith("B") and (m["beacon_prot_on"] > 0 or m.get("beacon_prot_off", 0) < 1):
        faults.append("beacon protection: %d network(s) with it on, %d off" % (m["beacon_prot_on"], m.get("beacon_prot_off", 0)))
    # N5: the addresses the Mac always finds, added by a hotplug script beside netifd (a netifd alias of lan broke plan B)
    if "n5" in m and m["n5"] < 2:
        faults.append("N5: %d of the 2 addresses (169.254.29.29, fe80::29) on br-lan" % m["n5"])
    if m.get("ap_enabled", 0) < 2:
        faults.append("%d access point(s) started of 2 radios" % m.get("ap_enabled", 0))
    return {"ok": not faults, "faults": faults, "measures": m, "joined": int(joined[-1]) if joined else 0}


def table(directory):
    runs = {os.path.basename(p)[:-5]: json.load(open(p)) for p in sorted(glob.glob(os.path.join(directory, "*.json")))}
    names = list(runs)
    print("| Measure (simulated chip, 128 MB, one CPU) | " + " | ".join(names) + " |")
    print("|---|" + "---:|" * len(names))
    print("| Verdict | " + " | ".join("pass" if r["ok"] else "**FAIL**" for r in runs.values()) + " |")
    print("| Networks joined by the client | " + " | ".join(str(r["joined"]) for r in runs.values()) + " |")
    for key, label, unit, div in MEASURES:
        cells = []
        for r in runs.values():
            v = r["measures"].get(key)
            cells.append("—" if v is None else ("%d %s" % (v, unit) if div == 1 else "%.2f %s" % (v / div, unit)))
        print("| %s | %s |" % (label, " | ".join(cells)))


def main():
    if sys.argv[1] == "--table":
        table(sys.argv[2])
        return 0
    console = open(sys.argv[1], encoding="utf-8", errors="replace").read().replace("\r", "")
    wave = open(sys.argv[2], encoding="utf-8", errors="replace").read() if os.path.exists(sys.argv[2]) else ""
    v = verdict(console, wave, sys.argv[3])
    with open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), sys.argv[3] + ".json"), "w") as fh:
        json.dump(v, fh, indent=1)
    print("%s: %s" % (sys.argv[3], "pass" if v["ok"] else "FAIL"))
    for f in v["faults"]:
        print("  - " + f)
    print("  " + " ".join("%s=%s" % kv for kv in sorted(v["measures"].items())))
    return 0 if v["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
