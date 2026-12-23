#!/usr/bin/env python3
"""tools/wav600_cal_check on synthetic calibration files (layout of docs/history/LIVE_READONLY_2026-12-16.md §6).

Needs a C compiler and, the first time, network access for the pinned driver sources.
"""
import gzip
import io
import os
import struct
import sys
import tarfile
import tempfile
import unittest
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "wav600_cal_check"))
import check as cal  # noqa: E402

CACHE = os.environ.get("CAL_CACHE", os.path.join(tempfile.gettempdir(), "i29-wav600-cal"))


def section(code, body):
    return struct.pack("<BH", code, len(body)) + body


def tx(ant_mask, regions, channels, seed=0):
    size = 3 + (regions * 4 + 7) // 8 + regions + 4 * regions
    body = bytes([ant_mask | regions << 6])
    for i, (chan, bw) in enumerate(channels):
        body += struct.pack("<H", chan | bw << 12)
        for ant in range(bin(ant_mask).count("1")):
            body += bytes((seed + i * 7 + ant * 31 + k) & 0xFF for k in range(size))
    return section(0x61, body)


def rx(ant_mask, lo, hi, calib, size=65):
    return section(0x63, (struct.pack("<BHHHB", ant_mask, lo, hi, calib, 40) + bytes(range(200)))[:size])


CARD = section(0x60, bytes([0x61, ord("E"), 0, 0x42, 0]) + b"\x02\x00\x00\x00\x00\x01" + b"SYN" + bytes([1, 20]))
TX5 = tx(0x0A, 1, [(36 + 4 * (i % 10), i // 10) for i in range(20)])
TX24 = tx(0x05, 1, [(1, 0), (6, 0), (11, 0)], seed=99)
RX24, RX5 = rx(0x05, 2400, 2500, 2442), rx(0x0A, 5180, 5900, 5500)
XTAL = section(0x64, b"\x5c\x00")


def image(*sections, sig=0x1BFC, device=0x0910, version=6, crc=False, tail=b"\xff"):
    hdr = struct.pack("<HBBI", sig, 0x30, 0, 0) + struct.pack("<HHHHI", 0x1A30, device, 0, 0, 0)
    data = hdr.ljust(40, b"\0") + bytes([version]) + b"".join(sections)
    if crc:
        data += struct.pack("<BH", 0x85, 4)
        data += struct.pack("<I", zlib.crc32(data))
    return (data + tail).ljust(2048, b"\xff")


GOOD = (CARD, TX5, TX24, RX24, RX5, XTAL)


class CalCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cal.fetch(CACHE)

    def run_check(self, data):
        lines = []
        return cal.check(data, CACHE, sanitize=True, out=lines.append), "\n".join(lines)

    def test_good_file(self):
        ok, text = self.run_check(image(*GOOD))
        self.assertTrue(ok, text)
        self.assertIn("5 GHz: TX power 40 entries, antennas 1,3; RX 65 bytes", text)
        self.assertIn("2.4 GHz: TX power 6 entries, antennas 0,2; RX 65 bytes", text)

    def test_leftovers_after_the_end_marker_are_ignored(self):
        ok, text = self.run_check(image(*GOOD, tail=b"\x00" + section(0x61, b"old data")))
        self.assertTrue(ok, text)

    def test_file_size(self):
        # The factory fallback file is 1,024 bytes long; the driver takes anything up to 2,048.
        ok, text = self.run_check(image(*GOOD)[:1024])
        self.assertTrue(ok, text)
        ok, text = self.run_check(image(*GOOD) + b"\xff")
        self.assertFalse(ok)
        self.assertIn("Invalid size of EEPROM data", text)

    def test_valid_crc(self):
        ok, text = self.run_check(image(*GOOD, crc=True))
        self.assertTrue(ok, text)

    def test_one_flipped_byte_with_crc(self):
        data = bytearray(image(*GOOD, crc=True))
        data[120] ^= 1
        ok, text = self.run_check(bytes(data))
        self.assertFalse(ok)
        self.assertIn("Invalid EEPROM Checksum", text)

    def test_wrong_header(self):
        for kw, message in (({"sig": 0x1234}, "Invalid EEPROM Executive Signature"), ({"device": 0x0888}, "not match with EEPROM device_id"),
                            ({"version": 5}, "Unsupported version")):
            ok, text = self.run_check(image(*GOOD, **kw))
            self.assertFalse(ok)
            self.assertIn(message, text)

    def test_missing_card_id(self):
        ok, text = self.run_check(image(*GOOD[1:]))
        self.assertFalse(ok)
        self.assertIn("Can not find Card ID CIS", text)
        self.assertIn("Linux 6.12 driver (wave600_wifi): REFUSED", text)

    def test_garbage_in_the_tx_section(self):
        bad = section(0x61, TX5[3:] + b"\x01\x02")
        ok, text = self.run_check(image(CARD, bad, TX24, RX24, RX5, XTAL))
        self.assertFalse(ok)
        self.assertIn("Garbage at the end of CIS TPC", text)

    def test_one_band_missing(self):
        for parts in ((CARD, TX5, RX24, RX5, XTAL), (CARD, TX5, TX24, RX5, XTAL)):
            ok, text = self.run_check(image(*parts))
            self.assertFalse(ok)
            self.assertIn("incomplete", text)

    def test_rx_section_that_only_the_vendor_driver_keeps(self):
        # The 6.12 driver skips an RX section above 131 bytes, the vendor driver goes up to 217.
        ok, text = self.run_check(image(CARD, TX5, TX24, RX24, rx(0x0A, 5180, 5900, 5500, size=140), XTAL))
        self.assertFalse(ok)
        self.assertIn("RSSI CIS size 140 out of range", text)

    def test_unpacks_the_calibration_partition(self):
        def tgz(name, data):
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w") as tf:
                ti = tarfile.TarInfo(name)
                ti.size = len(data)
                tf.addfile(ti, io.BytesIO(data))
            return gzip.compress(buf.getvalue())
        data = image(*GOOD)
        part = tgz("wlanconfig.gz", tgz("wlanconfig/cal_wlan0.bin", data)).ljust(262144, b"\xff")
        self.assertEqual(cal.unpack(part), data)
        self.assertEqual(cal.unpack(data), data)


if __name__ == "__main__":
    unittest.main()
