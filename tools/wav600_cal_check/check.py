#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the real Wi-Fi drivers' calibration parsers on the i29 calibration file, on a PC.

    python3 tools/wav600_cal_check/check.py cal_wlan0.bin        # or a dump of the calibration partition (mtd4)

Two parsers are compiled for the PC, from pinned sources fetched and checked by SHA-256:
  - the one of `wave600_wifi`, the Linux 6.12 driver the i29 would run (AX50 port);
  - the one of MaxLinear's own driver (iwlwav-dev), as the reference.
The file is good when both accept it and keep exactly the same values. Nothing is sent anywhere.
The report holds no MAC address, serial number or calibration value.

Needs a C compiler (`cc`) and, the first time, access to raw.githubusercontent.com. Linux or macOS.
"""
import argparse
import gzip
import hashlib
import io
import os
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
MORDESKU, COPY = "/mordesku/openwrt-tp-link-ax50/", "/morgeek/openwrt-tp-link-ax50/"      # the same commit in both
PORT = ("https://raw.githubusercontent.com" + MORDESKU + "04bbf1038a664ab9acd251e7a5b6d8b8ed9568f2/"
        "target/linux/lantiq/files/drivers/net/wireless/intel/wave600/")
VENDOR = ("https://raw.githubusercontent.com/maxlinear/iwlwav-dev/fca84700765154b42d440ae4aa0c2d860ba431ef/"
          "drivers/net/wireless/intel/iwlwav/wireless/")
SOURCES = {
    "port/wave600_cal.c": (PORT + "wave600_cal.c", "52fcbbdef6c6a5d8b96b0de03cdf086a22dd127fd946a736f0a5907c52347e3f"),
    "port/wave600_cal.h": (PORT + "wave600_cal.h", "e9ce41aabab63b15cf6e2dfeb3b0e2691adb2d39b0057f6d3c8dbf778ec95ffb"),
    "vendor/cis_manager.c": (VENDOR + "driver/shared/cis_manager.c", "c13a7c0bb2dd74a88f05dd6fca378b4b0bc5e6ff527822d9b31b8d8472399e5e"),
    "vendor/cis_manager.h": (VENDOR + "driver/shared/cis_manager.h", "b70ad6625d56c0276cbda20e65c28eba1cfa1ab1daa54b1db13c4ca9a129d8d1"),
    "vendor/mtlk_eeprom.c": (VENDOR + "driver/shared/mtlk_eeprom.c", "5199bf11a841fd0887dba722af7eeba715a855d941036d6818f7b18294fab64a"),
    "vendor/mtlk_eeprom.h": (VENDOR + "driver/shared/mtlk_eeprom.h", "7170f36e704717f3f943885a719f915d69f9cade781868fbef90df1f43e36d58"),
    "vendor/mtlkbfield.h": (VENDOR + "shared_iwlwav-tools/mtlkbfield.h", "35a771d12c839ac6fafb8dc60ae9264ba0a0d20f85bbf3d575933bb5d59652bd"),
    "vendor/mtlkidefs.h": (VENDOR + "shared_iwlwav-tools/mtlkidefs.h", "8abe4067b253eb8899197a3e3e8b23b1b5103b9e88cbfd294a57c1f64aa4e205"),
}
# Driver headers the parser includes but does not need: replaced by the shim.
STUBS = ["mtlkinc.h", "mtlkerr.h", "channels.h", "mtlkaux.h", "eeprom.h", "mtlk_algorithms.h", "mtlk_coreui.h", "mtlk_df_fw.h",
         "mtlk_df.h", "mtlkhal.h", "hw_mmb.h", "mtlk_card_selector.h"]


def download(url):
    """GitHub answers 503 now and then: four tries, over 50 s."""
    for wait in (5, 15, 30, None):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except OSError as e:
            if wait is None or getattr(e, "code", 500) < 500 and e.code != 429:
                raise
            print(f"{url}: {e}, again in {wait} s", file=sys.stderr)
            time.sleep(wait)


def fetch(cache):
    for name, (url, sha) in SOURCES.items():
        path = os.path.join(cache, name)
        data = b""
        if os.path.isfile(path):
            with open(path, "rb") as fh:
                data = fh.read()
        if hashlib.sha256(data).hexdigest() != sha:
            try:
                data = download(url)
            except OSError:
                if MORDESKU not in url:
                    raise
                data = download(url.replace(MORDESKU, COPY))
            if hashlib.sha256(data).hexdigest() != sha:
                raise SystemExit(f"SHA-256 mismatch: {url}")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(data)


def cut(text, start, end):
    """The driver's own lines from `start` up to `end` (both must be there exactly once)."""
    for marker in (start, end):
        if text.count(marker) != 1:
            raise SystemExit(f"driver source changed, marker not found once: {marker!r}")
    return text[text.index(start):text.index(end)]


def build(cache, work, sanitize=False):
    def src(name):
        with open(os.path.join(cache, name), encoding="utf-8") as fh:
            return fh.read()

    ee = src("vendor/mtlk_eeprom.c")
    with open(os.path.join(work, "port_slice.c"), "w") as fh:
        fh.write(cut(src("port/wave600_cal.c"), "#define WAVE600_PROGMODEL_CHUNK_SIZE", "static int wave600_progmodel_download("))
    with open(os.path.join(work, "vendor_slice.c"), "w") as fh:
        # the file and EEPROM data structures, then the CRC, version, chip and header checks with the parser
        fh.write(cut(ee, "#define LOG_LOCAL_GID   GID_EEPROM", "* Function implementation\n").rsplit("/*", 1)[0])
        fh.write("\nstatic int\n" + cut(ee, "_eeprom_crc32_validate (mtlk_eeprom_t *raw_eeprom, int raw_cis_offs",
                                      "static int\n_efuse_v6_parse ("))
    stubs = os.path.join(work, "stubs")
    os.makedirs(stubs, exist_ok=True)
    for name in STUBS:
        with open(os.path.join(stubs, name), "w") as fh:
            fh.write('#include "vendor_shim.h"\n')
    flags = ["-std=gnu11", "-O1", "-g", "-w"] + (["-fsanitize=address,undefined", "-fno-sanitize=alignment", "-fno-sanitize-recover=all"] if sanitize else [])
    shim = os.path.join(HERE, "shim")
    for name in ("port", "vendor"):
        subprocess.run([os.environ.get("CC", "cc"), *flags, "-I", shim, "-I", stubs, "-I", work, "-I", os.path.join(cache, name),
                        os.path.join(HERE, name + "_main.c"), "-o", os.path.join(work, name)], check=True)


def unpack(data):
    """The calibration partition holds gzip(tar(wlanconfig.gz)), itself gzip(tar(cal_wlan0.bin))."""
    for name in ("wlanconfig.gz", "cal_wlan0.bin"):
        if data[:2] != b"\x1f\x8b":
            break
        d = gzip.decompress(data) if name != "wlanconfig.gz" else _first_gzip_member(data)
        with tarfile.open(fileobj=io.BytesIO(d)) as tf:
            member = next((m for m in tf.getmembers() if m.isfile() and os.path.basename(m.name) == name), None)
            if member is None:
                raise SystemExit(f"{name} not found in the archive")
            data = tf.extractfile(member).read()
    return data


def _first_gzip_member(data):
    import zlib
    return zlib.decompressobj(31).decompress(data)  # a partition dump goes on with 0xFF after the archive


# One file for both bands is normal on the i29: one chip, one calibration file.
EXPECTED = "EEPROM contain TPC data for two bands"


def parse(work, name, path):
    r = subprocess.run([os.path.join(work, name), path], capture_output=True, text=True)
    if r.returncode not in (0, 1):
        raise SystemExit(f"{name} parser crashed (exit {r.returncode}):\n{r.stderr}")
    return r.returncode == 0, sorted(r.stdout.splitlines()), [l for l in r.stderr.splitlines() if l and EXPECTED not in l]


def check(data, cache, sanitize=False, out=print):
    """True when both drivers accept the file and keep the same values."""
    with tempfile.TemporaryDirectory() as work:
        build(cache, work, sanitize)
        path = os.path.join(work, "cal")
        with open(path, "wb") as fh:
            fh.write(data)
        ok_p, port, err_p = parse(work, "port", path)
        ok_v, vendor, err_v = parse(work, "vendor", path)
    for line in err_p + err_v:
        out("  " + line)
    out(f"Linux 6.12 driver (wave600_wifi): {'accepted' if ok_p else 'REFUSED'}")
    out(f"MaxLinear driver (iwlwav-dev):    {'accepted' if ok_v else 'REFUSED'}")
    if not (ok_p and ok_v):
        return False
    for band, name in (("24g", "2.4 GHz"), ("5g", "5 GHz")):
        tx = [l.split() for l in port if l.startswith("tx ") and l.split()[2] == band]
        rx = [l.split() for l in port if l.startswith("rx " + band)]
        ants = sorted({t[1][3:] for t in tx})
        out(f"  {name}: TX power {len(tx)} entries, antennas {','.join(ants) or 'none'}; "
            f"RX {rx[0][2] + ' bytes' if rx else 'NONE'}")
        if not tx or not rx:
            out(f"  incomplete: no {'TX' if not tx else 'RX'} data for {name}")
            return False
    if port != vendor:
        out(f"The two drivers keep DIFFERENT values: {len(set(port) ^ set(vendor))} lines differ.")
        return False
    out("Both drivers keep exactly the same values.")
    return not (err_p or err_v)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", help="cal_wlan0.bin, or a dump of the calibration partition")
    ap.add_argument("--cache", default=os.path.join(os.path.expanduser("~"), ".cache", "i29-wav600-cal"))
    ap.add_argument("--sanitize", action="store_true", help="build with ASan and UBSan")
    args = ap.parse_args()
    with open(args.file, "rb") as fh:
        data = unpack(fh.read())
    print(f"Calibration file: {len(data)} bytes")
    fetch(args.cache)
    good = check(data, args.cache, args.sanitize)
    print("RESULT: " + ("PASS" if good else "FAIL"))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
