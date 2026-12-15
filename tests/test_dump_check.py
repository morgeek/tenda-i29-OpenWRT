#!/usr/bin/env python3
"""Synthetic tests for the standard-library-only i29 SPI dump checker."""

import gzip
import hashlib
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import zlib


REPO = pathlib.Path(__file__).resolve().parents[1]
CHECKER = REPO / "tools" / "dump_check.py"
FLASH_SIZE = 0x1000000


def put_env_copy(flash, offset, flag, text):
    env = bytearray(b"\xff" * 0x2000)
    env[4] = flag
    raw = text.encode("ascii") + b"\0\0"
    env[5:5 + len(raw)] = raw
    env[:4] = (zlib.crc32(env[5:]) & 0xFFFFFFFF).to_bytes(4, "big")
    flash[offset:offset + len(env)] = env


def put_uimage(flash):
    payload = b"synthetic kernel payload"
    header = bytearray(64)
    struct.pack_into(">I", header, 0, 0x27051956)
    struct.pack_into(">I", header, 8, 1)
    struct.pack_into(">I", header, 12, len(payload))
    struct.pack_into(">I", header, 16, 0x80000000)
    struct.pack_into(">I", header, 20, 0x80000000)
    struct.pack_into(">I", header, 24, zlib.crc32(payload) & 0xFFFFFFFF)
    header[28:32] = bytes((5, 5, 2, 3))
    header[32:48] = b"synthetic image\0"
    header[4:8] = (zlib.crc32(header) & 0xFFFFFFFF).to_bytes(4, "big")
    flash[0x100000:0x100040] = header
    flash[0x100040:0x100040 + len(payload)] = payload


def build_flash():
    flash = bytearray(b"\xff" * FLASH_SIZE)
    put_env_copy(flash, 0x080000, 0x12, "bootcmd=run flash_flash")
    put_env_copy(flash, 0x0A0000, 0x03, "bootcmd=run flash_flash")
    flash[0x0C0000:0x0C0000 + len(gzip.compress(b"synthetic calibration"))] = gzip.compress(
        b"synthetic calibration"
    )
    put_uimage(flash)
    squashfs = struct.pack(
        "<IIIIIHHHHHHQQQQQQQQ",
        0x73717368, 1, 1, 262144, 0, 4, 18, 0, 1, 4, 0,
        0, 96, 0, 0, 0, 0, 0, 0,
    )
    flash[0x300000:0x300000 + len(squashfs)] = squashfs
    flash[0xF00000:0xF00004] = bytes.fromhex("19850003")
    return flash


def run_checker(dump, output, extract):
    return subprocess.run(
        [sys.executable, str(CHECKER), str(dump), "--output-dir", str(output), "--extract", str(extract)],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_valid_full_flash_and_partitions():
    with tempfile.TemporaryDirectory(prefix="i29-dump-check-") as temp:
        root = pathlib.Path(temp)
        dump = root / "dump"
        output = root / "manifest"
        extract = root / "extract"
        dump.mkdir()
        flash = build_flash()
        full = dump / "mtd0.bin"
        full.write_bytes(flash)

        layout = (
            (1, 0x000000, 0x080000),
            (2, 0x080000, 0x020000),
            (3, 0x0A0000, 0x020000),
            (4, 0x0C0000, 0x040000),
            (5, 0x100000, 0x200000),
            (6, 0x300000, 0xC00000),
            (7, 0xD00000, 0x300000),
            (8, 0xF00000, 0x100000),
        )
        sums = [f"{hashlib.sha256(flash).hexdigest()}  mtd0.bin"]
        for number, offset, size in layout:
            name = f"mtd{number}.bin"
            data = bytes(flash[offset:offset + size])
            (dump / name).write_bytes(data)
            sums.append(f"{hashlib.sha256(data).hexdigest()}  {name}")
        (dump / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n")

        result = run_checker(dump, output, extract)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "[OK] mtd5 uImage header CRC: valid" in result.stdout
        assert "[OK] mtd5 uImage data CRC: valid" in result.stdout
        assert "[OK] mtd2 environment copy 2: erased" in result.stdout
        assert "[OK] mtd8 JFFS2 magic" in result.stdout
        assert (output / "manifest.json").is_file()
        assert "\"compression_id\": 4" in (output / "manifest.json").read_text()
        for number, offset, size in layout:
            assert (extract / f"mtd{number}.bin").read_bytes() == bytes(flash[offset:offset + size])


def test_bad_uimage_data_crc_fails():
    with tempfile.TemporaryDirectory(prefix="i29-dump-bad-") as temp:
        root = pathlib.Path(temp)
        dump = root / "dump"
        dump.mkdir()
        flash = build_flash()
        flash[0x100040] ^= 0x01
        (dump / "mtd0.bin").write_bytes(flash)
        result = subprocess.run(
            [sys.executable, str(CHECKER), str(dump)],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 1, result.stdout + result.stderr
        assert "[FAIL] mtd5 uImage data CRC: invalid or truncated" in result.stdout


if __name__ == "__main__":
    test_valid_full_flash_and_partitions()
    test_bad_uimage_data_crc_fails()
    print("dump_check synthetic tests PASSED (2/2).")
