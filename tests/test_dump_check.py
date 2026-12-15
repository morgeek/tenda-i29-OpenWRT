#!/usr/bin/env python3
"""Synthetic tests for the standard-library-only i29 SPI dump checker."""

import gzip
import hashlib
import json
import os
import pathlib
import stat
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


def jffs2_crc0(data):
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xEDB88320 if crc & 1 else 0)
    return crc & 0xFFFFFFFF


def jffs2_node_header(nodetype, total_len):
    prefix = struct.pack(">HHI", 0x1985, nodetype, total_len)
    crc_prefix = struct.pack(">HHI", 0x1985, nodetype | 0x2000, total_len)
    return prefix + struct.pack(">I", jffs2_crc0(crc_prefix))


def jffs2_cleanmarker():
    return jffs2_node_header(0x2003, 12)


def jffs2_inode(ino, version, mode, logical_size, data=b""):
    total_len = 68 + len(data)
    node = bytearray(total_len)
    node[:12] = jffs2_node_header(0xE002, total_len)
    struct.pack_into(">IIIHH", node, 12, ino, version, mode, 0, 0)
    struct.pack_into(">IIIIIII", node, 28, logical_size, 0, 0, 0, 0, len(data), len(data))
    node[56:58] = b"\x00\x00"
    struct.pack_into(">H", node, 58, 0)
    struct.pack_into(">I", node, 60, jffs2_crc0(data))
    struct.pack_into(">I", node, 64, jffs2_crc0(node[:60]))
    node[68:] = data
    return bytes(node)


def jffs2_dirent(parent, version, ino, name, dtype):
    name = name.encode("ascii")
    total_len = 40 + len(name)
    node = bytearray(total_len)
    node[:12] = jffs2_node_header(0xE001, total_len)
    struct.pack_into(">IIII", node, 12, parent, version, ino, 0)
    node[28] = len(name)
    node[29] = dtype
    struct.pack_into(">I", node, 32, jffs2_crc0(node[:32]))
    struct.pack_into(">I", node, 36, jffs2_crc0(name))
    node[40:] = name
    return bytes(node)


def put_jffs2_nodes(flash, offset, nodes):
    for node in nodes:
        flash[offset:offset + len(node)] = node
        offset += (len(node) + 3) & ~3


def put_jffs2_inventory_fixture(flash):
    start = 0xD00000
    put_jffs2_nodes(flash, start, [
        jffs2_cleanmarker(),
        jffs2_inode(2, 1, stat.S_IFDIR | 0o755, 0),
        jffs2_inode(3, 1, stat.S_IFREG | 0o644, 3, b"old"),
        jffs2_inode(3, 2, stat.S_IFREG | 0o644, 5, b"newer"),
        jffs2_inode(4, 1, stat.S_IFREG | 0o600, 4, b"gone"),
        jffs2_inode(5, 1, stat.S_IFREG | 0o644, 4, b"path"),
        jffs2_dirent(1, 1, 2, "upper", 4),
        jffs2_dirent(2, 1, 3, "config.bin", 8),
        jffs2_dirent(2, 1, 4, "removed", 8),
        jffs2_dirent(2, 2, 0, "removed", 0),
        jffs2_dirent(2, 1, 5, "a|`<x>", 8),
    ])
    put_jffs2_nodes(flash, start + 0x10000, [jffs2_cleanmarker()])
    put_jffs2_nodes(flash, start + 32 * 0x10000, [jffs2_cleanmarker()])


def build_flash(with_overlay=False):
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
    if with_overlay:
        put_jffs2_inventory_fixture(flash)
    else:
        flash[0xF00000:0xF00004] = bytes.fromhex("19850003")
    return flash


def run_checker(dump, output, extract, overlay_inventory=False):
    command = [sys.executable, str(CHECKER), str(dump)]
    if output:
        command.extend(["--output-dir", str(output)])
    if extract:
        command.extend(["--extract", str(extract)])
    if overlay_inventory:
        command.append("--overlay-inventory")
    return subprocess.run(
        command,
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


def test_overlay_inventory_uses_only_valid_metadata():
    with tempfile.TemporaryDirectory(prefix="i29-jffs2-inventory-") as temp:
        root = pathlib.Path(temp)
        dump = root / "dump"
        output = root / "manifest"
        dump.mkdir()
        (dump / "mtd0.bin").write_bytes(build_flash(with_overlay=True))

        result = run_checker(dump, output, None, overlay_inventory=True)
        assert result.returncode == 0, result.stdout + result.stderr
        manifest = json.loads((output / "manifest.json").read_text())
        inventory = manifest["jffs2_inventory"]
        assert inventory["complete"] is True
        assert inventory["cleanmarker_only_blocks"] == 2
        assert inventory["erased_blocks"] == 45
        assert inventory["blocks_with_nonmarker_nodes"] == 1
        assert inventory["directory_count"] == 2
        assert inventory["root_directory_implicit"] is True
        assert inventory["regular_file_count"] == 2
        assert inventory["logical_file_bytes"] == 9
        assert inventory["paths"] == [
            {"path": "/overlay/upper/a|`<x>", "size_bytes": 4},
            {"path": "/overlay/upper/config.bin", "size_bytes": 5},
        ]
        assert "removed" not in (output / "manifest.md").read_text()
        assert "newer" not in (output / "manifest.md").read_text()
        assert "<code>/overlay/upper/a&#124;`&lt;x&gt;</code>" in (output / "manifest.md").read_text()


def test_squashfs_zero_padding_to_page_boundary_is_classified():
    with tempfile.TemporaryDirectory(prefix="i29-squashfs-pad-") as temp:
        root = pathlib.Path(temp)
        dump = root / "dump"
        dump.mkdir()
        flash = build_flash()
        sqfs_end = 0x300000 + 96
        aligned_end = (sqfs_end + 0xFFF) & ~0xFFF
        flash[sqfs_end:aligned_end] = b"\x00" * (aligned_end - sqfs_end)
        (dump / "mtd0.bin").write_bytes(flash)

        result = run_checker(dump, None, None)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "[OK] SquashFS tail padding: 4000 zero pad bytes to 4 KiB boundary; erased after" in result.stdout


def test_overlay_inventory_reports_bad_inode_crc():
    with tempfile.TemporaryDirectory(prefix="i29-jffs2-bad-crc-") as temp:
        root = pathlib.Path(temp)
        dump = root / "dump"
        output = root / "manifest"
        dump.mkdir()
        flash = build_flash(with_overlay=True)
        flash[0xD00000 + 12 + 64] ^= 0x01
        (dump / "mtd0.bin").write_bytes(flash)

        result = run_checker(dump, output, None, overlay_inventory=True)
        assert result.returncode == 0, result.stdout + result.stderr
        inventory = json.loads((output / "manifest.json").read_text())["jffs2_inventory"]
        assert inventory["complete"] is False
        assert inventory["issues"]["inode_crc"] == 1


if __name__ == "__main__":
    test_valid_full_flash_and_partitions()
    test_bad_uimage_data_crc_fails()
    test_overlay_inventory_uses_only_valid_metadata()
    test_squashfs_zero_padding_to_page_boundary_is_classified()
    test_overlay_inventory_reports_bad_inode_crc()
    print("dump_check synthetic tests PASSED (5/5).")
