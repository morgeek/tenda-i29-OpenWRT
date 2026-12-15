#!/usr/bin/env python3
"""Check a read-only Tenda i29 V1.0 SPI dump and write a hash-only manifest."""

import argparse
import hashlib
import json
import os
import struct
import sys
import zlib
from pathlib import Path


FLASH_SIZE = 0x1000000
ENV_SIZE = 0x2000
ENV_COPY_OFFSETS = (0, 0x2000)
REPO_ROOT = Path(__file__).resolve().parents[1]
LAYOUT = (
    (1, "uboot", 0x000000, 0x080000),
    (2, "ubootconfigA", 0x080000, 0x020000),
    (3, "ubootconfigB", 0x0A0000, 0x020000),
    (4, "calibration", 0x0C0000, 0x040000),
    (5, "kernel", 0x100000, 0x200000),
    (6, "rootfs", 0x300000, 0xC00000),
    (7, "rootfs_data", 0xD00000, 0x300000),
    (8, "res", 0xF00000, 0x100000),
)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def under(path, parent):
    try:
        return os.path.commonpath((str(path.resolve()), str(parent.resolve()))) == str(parent.resolve())
    except ValueError:
        return False


def locate_flash(dump_dir):
    preferred = dump_dir / "mtd0.bin"
    if preferred.is_file():
        return preferred
    candidates = sorted(p for p in dump_dir.glob("mtd0*.bin") if p.is_file())
    exact = [p for p in candidates if p.stat().st_size == FLASH_SIZE]
    if len(exact) == 1:
        return exact[0]
    if len(candidates) == 1:
        return candidates[0]
    raise ValueError("expected one mtd0.bin (or a single mtd0*.bin) in the dump directory")


def check(checks, name, ok, detail, fatal=True):
    state = "OK" if ok else ("FAIL" if fatal else "WARN")
    checks.append({"name": name, "status": state, "detail": detail})


def env_copy_state(data):
    if len(data) != ENV_SIZE:
        return "short"
    if data == b"\xff" * ENV_SIZE:
        return "erased"
    wanted = zlib.crc32(data[5:]) & 0xFFFFFFFF
    stored = int.from_bytes(data[:4], "big")
    return "valid" if wanted == stored else "invalid"


def sha_sidecar(dump_dir):
    for name in ("SHA256SUMS", "SHA256SUMS.txt", "sha256sums.txt"):
        path = dump_dir / name
        if not path.is_file():
            continue
        result = {}
        for line in path.read_text(errors="replace").splitlines():
            fields = line.strip().split()
            if len(fields) >= 2 and len(fields[0]) == 64:
                result[fields[-1].lstrip("*")] = fields[0].lower()
        return result
    return {}


def squashfs_info(rootfs):
    if len(rootfs) < 96 or rootfs[:4] != b"hsqs":
        return None
    fields = struct.unpack_from("<IIIIIHHHHHHQQQQQQQQ", rootfs)
    info = {
        "inodes": fields[1],
        "block_size": fields[3],
        "compression_id": fields[5],
        "major": fields[9],
        "minor": fields[10],
        "bytes_used": fields[12],
    }
    if info["major"] != 4 or info["bytes_used"] < 96 or info["bytes_used"] > len(rootfs):
        return None
    return info


def render_markdown(manifest):
    lines = [
        "# i29 SPI dump manifest",
        "",
        f"Input: `{manifest['input_name']}` ({manifest['flash_bytes']:,} bytes)",
        "",
        "| MTD | Name | Offset | Size | SHA-256 |",
        "|---:|---|---:|---:|---|",
    ]
    for part in manifest["partitions"]:
        lines.append(
            f"| {part['mtd']} | {part['name']} | `{part['offset']}` | "
            f"{part['size_bytes']:,} | `{part['sha256']}` |"
        )
    lines += ["", "## Checks", "", "| Status | Check | Detail |", "|---|---|---|"]
    for item in manifest["checks"]:
        detail = item["detail"].replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {item['status']} | {item['name']} | {detail} |")
    lines.append("")
    return "\n".join(lines)


def run(args):
    dump_dir = args.dump_dir.resolve()
    if not dump_dir.is_dir():
        raise ValueError("dump directory does not exist")
    flash_path = locate_flash(dump_dir)
    flash = flash_path.read_bytes()
    checks = []

    check(checks, "mtd0 size", len(flash) == FLASH_SIZE,
          f"{len(flash)} bytes; expected {FLASH_SIZE}")
    if len(flash) != FLASH_SIZE:
        raise ValueError("mtd0 size is not 16 MiB; refusing to slice it")

    parts = []
    slices = {0: flash}
    parts.append({"mtd": 0, "name": "spi32766.1", "offset": "0x000000",
                  "size_bytes": FLASH_SIZE, "sha256": sha256(flash)})
    for number, name, offset, size in LAYOUT:
        data = flash[offset:offset + size]
        slices[number] = data
        parts.append({"mtd": number, "name": name, "offset": f"0x{offset:06x}",
                      "size_bytes": size, "sha256": sha256(data)})
        check(checks, f"mtd{number} size", len(data) == size,
              f"{len(data)} bytes; expected {size}")

        candidates = sorted(p for p in dump_dir.glob(f"mtd{number}*.bin")
                            if p.is_file() and p != flash_path)
        base_candidates = [p for p in candidates if ".a." not in p.name and ".b." not in p.name]
        if base_candidates:
            standalone = base_candidates[0].read_bytes()
            same = len(standalone) == size and standalone == data
            check(checks, f"mtd{number} standalone slice", same,
                  "matches mtd0 slice" if same else "does not match mtd0 slice")
            if len(base_candidates) > 1:
                check(checks, f"mtd{number} standalone selection", False,
                      "multiple candidate files; compared the first by name", fatal=False)

        a = dump_dir / f"mtd{number}.a.bin"
        b = dump_dir / f"mtd{number}.b.bin"
        if a.is_file() and b.is_file():
            same = a.read_bytes() == b.read_bytes()
            if number in (7, 8):
                check(checks, f"mtd{number} double read", same,
                      "identical" if same else "differs; live JFFS2 changes are permitted", fatal=False)
            else:
                check(checks, f"mtd{number} double read", same,
                      "identical" if same else "static partition reads differ")

    sidecar = sha_sidecar(dump_dir)
    for path in sorted(p for p in dump_dir.glob("mtd*.bin") if p.is_file()):
        expected = sidecar.get(path.name)
        if expected:
            same = sha256(path.read_bytes()) == expected
            check(checks, f"sidecar SHA-256: {path.name}", same,
                  "matches" if same else "does not match sidecar")

    for number in (2, 3):
        env_partition = slices[number]
        for copy_index, offset in enumerate(ENV_COPY_OFFSETS, start=1):
            state = env_copy_state(env_partition[offset:offset + ENV_SIZE])
            fatal = copy_index == 1
            check(checks, f"mtd{number} environment copy {copy_index}", state != "invalid" and state != "short",
                  state, fatal=fatal)

    kernel = slices[5]
    header = kernel[:64]
    valid_magic = len(header) == 64 and header[:4] == bytes.fromhex("27051956")
    if valid_magic:
        header_copy = bytearray(header)
        stored_hcrc = int.from_bytes(header_copy[4:8], "big")
        header_copy[4:8] = b"\0\0\0\0"
        actual_hcrc = zlib.crc32(header_copy) & 0xFFFFFFFF
        data_size = int.from_bytes(header[12:16], "big")
        stored_dcrc = int.from_bytes(header[24:28], "big")
        payload = kernel[64:64 + data_size]
        check(checks, "mtd5 uImage header CRC", stored_hcrc == actual_hcrc,
              "valid" if stored_hcrc == actual_hcrc else "invalid")
        check(checks, "mtd5 uImage data CRC",
              len(payload) == data_size and (zlib.crc32(payload) & 0xFFFFFFFF) == stored_dcrc,
              "valid" if len(payload) == data_size and (zlib.crc32(payload) & 0xFFFFFFFF) == stored_dcrc
              else "invalid or truncated")
        check(checks, "mtd5 uImage size", 64 + data_size <= len(kernel),
              f"{data_size} payload bytes in {len(kernel)}-byte partition")
    else:
        check(checks, "mtd5 uImage magic", False, "expected 0x27051956")

    rootfs = slices[6]
    sqfs = squashfs_info(rootfs)
    check(checks, "mtd6 SquashFS superblock", sqfs is not None,
          "valid v4 superblock" if sqfs else "missing or invalid v4 superblock")
    if sqfs:
        sqfs_end = 0x300000 + sqfs["bytes_used"]
        tail = flash[sqfs_end:0xBC0000]
        tail_non_ff = sum(byte != 0xFF for byte in tail)
        check(checks, "SquashFS tail padding", tail_non_ff == 0,
              "all erased" if tail_non_ff == 0 else f"{tail_non_ff} non-erased bytes after SquashFS bytes_used",
              fatal=False)
        gap = flash[0xBC0000:0xD00000]
        check(checks, "SquashFS-to-overlay gap erased", all(byte == 0xFF for byte in gap),
              "0xbc0000..0xcfffff is all 0xff" if all(byte == 0xFF for byte in gap)
              else "non-erased bytes found before fixed rootfs_data offset")
        manifest_info = {"squashfs": sqfs}
    else:
        manifest_info = {}

    check(checks, "mtd4 calibration gzip magic", slices[4][:3] == b"\x1f\x8b\x08",
          "gzip header found" if slices[4][:3] == b"\x1f\x8b\x08" else "missing gzip header")
    check(checks, "mtd8 JFFS2 magic", slices[8][:2] == bytes.fromhex("1985"),
          "magic 0x1985 found" if slices[8][:2] == bytes.fromhex("1985")
          else "expected magic 0x1985")

    manifest = {
        "input_name": flash_path.name,
        "flash_bytes": len(flash),
        "partitions": parts,
        "checks": checks,
        **manifest_info,
    }

    if args.extract:
        out = args.extract.resolve()
        if under(out, REPO_ROOT):
            raise ValueError("--extract must point outside the repository")
        out.mkdir(parents=True, exist_ok=True)
        for number, data in slices.items():
            (out / f"mtd{number}.bin").write_bytes(data)

    if args.output_dir:
        out = args.output_dir.resolve()
        if under(out, REPO_ROOT):
            raise ValueError("--output-dir must point outside the repository")
        out.mkdir(parents=True, exist_ok=True)
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        (out / "manifest.md").write_text(render_markdown(manifest))

    for item in checks:
        print(f"[{item['status']}] {item['name']}: {item['detail']}")
    print(f"[INFO] manifest: {len(parts)} partitions; mtd0 SHA-256 {parts[0]['sha256']}")
    return 1 if any(item["status"] == "FAIL" for item in checks) else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump_dir", type=Path, help="directory containing mtd0.bin or mtd0*.bin")
    parser.add_argument("--output-dir", type=Path, help="write manifest.json and manifest.md here (outside this repository)")
    parser.add_argument("--extract", type=Path, help="extract mtd0..mtd8 slices here (outside this repository)")
    args = parser.parse_args()
    try:
        return run(args)
    except (OSError, ValueError, struct.error) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
