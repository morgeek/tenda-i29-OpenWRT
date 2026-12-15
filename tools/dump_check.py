#!/usr/bin/env python3
"""Check a read-only Tenda i29 V1.0 SPI dump and write metadata manifests."""

import argparse
import hashlib
import html
import json
import os
import stat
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
JFFS2_ERASEBLOCK_SIZE = 0x10000
JFFS2_MAGIC = 0x1985
JFFS2_NODE_ACCURATE = 0x2000
JFFS2_NODETYPE_DIRENT = 0xE001
JFFS2_NODETYPE_INODE = 0xE002
JFFS2_NODETYPE_CLEANMARKER = 0x2003
JFFS2_NODETYPE_PADDING = 0x2004
JFFS2_NODETYPE_SUMMARY = 0x2006
JFFS2_NODETYPE_XATTR = 0xE008
JFFS2_NODETYPE_XREF = 0xE009

def _jffs2_crc_table():
    table = []
    for value in range(256):
        crc = value
        for _ in range(8):
            crc = (crc >> 1) ^ (0xEDB88320 if crc & 1 else 0)
        table.append(crc)
    return tuple(table)


_JFFS2_CRC_TABLE = _jffs2_crc_table()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def jffs2_crc0(data):
    """Linux crc32(0, ...) used by JFFS2 on-flash headers (no final XOR)."""
    crc = 0
    for byte in data:
        crc = (crc >> 8) ^ _JFFS2_CRC_TABLE[(crc ^ byte) & 0xFF]
    return crc & 0xFFFFFFFF


def jffs2_inventory(region, eraseblock_size=JFFS2_ERASEBLOCK_SIZE):
    """Return a path/size-only view of a native-endian JFFS2 partition.

    Inode data payloads are skipped by totlen/csize and are never decoded or
    returned.  The caller may publish only the returned paths and size fields.
    """
    if not region or eraseblock_size < 12 or eraseblock_size % 4 or len(region) % eraseblock_size:
        raise ValueError("JFFS2 region must be non-empty and eraseblock aligned")

    inode_versions = {}
    dirent_versions = {}
    node_counts = {"inode": 0, "dirent": 0, "cleanmarker": 0, "obsolete": 0,
                   "padding": 0, "summary": 0, "xattr": 0, "xref": 0, "unknown": 0}
    issue_counts = {}
    erased_blocks = cleanmarker_only_blocks = blocks_with_nonmarker_nodes = 0
    valid_node_count = 0

    def issue(name):
        issue_counts[name] = issue_counts.get(name, 0) + 1

    for block_index in range(len(region) // eraseblock_size):
        block_start = block_index * eraseblock_size
        block = region[block_start:block_start + eraseblock_size]
        offset = 0
        block_nodes = []
        block_bad_header = 0

        while offset + 12 <= len(block):
            probe_len = min(256, len(block) - offset)
            if block[offset:offset + probe_len] == b"\xff" * probe_len:
                offset += probe_len
                continue
            if block[offset:offset + 2] != b"\x19\x85":
                offset += 4
                continue

            _, nodetype, total_len, stored_hdr_crc = struct.unpack_from(">HHII", block, offset)
            header = bytearray(block[offset:offset + 8])
            struct.pack_into(">H", header, 2, nodetype | JFFS2_NODE_ACCURATE)
            if (jffs2_crc0(header) != stored_hdr_crc or total_len < 12 or
                    total_len > len(block) - offset):
                block_bad_header += 1
                offset += 4
                continue

            valid_node_count += 1
            node_start = offset
            block_nodes.append((node_start, nodetype, total_len))
            node_type = nodetype
            offset += (total_len + 3) & ~3

            if not (node_type & JFFS2_NODE_ACCURATE):
                node_counts["obsolete"] += 1
                continue

            if node_type == JFFS2_NODETYPE_CLEANMARKER:
                node_counts["cleanmarker"] += 1
                continue
            if node_type == JFFS2_NODETYPE_PADDING:
                node_counts["padding"] += 1
                continue
            if node_type == JFFS2_NODETYPE_SUMMARY:
                node_counts["summary"] += 1
                continue
            if node_type == JFFS2_NODETYPE_XATTR:
                node_counts["xattr"] += 1
                continue
            if node_type == JFFS2_NODETYPE_XREF:
                node_counts["xref"] += 1
                continue

            if node_type == JFFS2_NODETYPE_INODE:
                node_counts["inode"] += 1
                if total_len < 68:
                    issue("short_inode")
                    continue
                inode_header = block[node_start:node_start + 68]
                ino, version, mode = struct.unpack_from(">III", inode_header, 12)
                isize = struct.unpack_from(">I", inode_header, 28)[0]
                csize = struct.unpack_from(">I", inode_header, 48)[0]
                dsize = struct.unpack_from(">I", inode_header, 52)[0]
                stored_node_crc = struct.unpack_from(">I", inode_header, 64)[0]
                if csize != total_len - 68:
                    issue("inode_length_mismatch")
                    continue
                if jffs2_crc0(inode_header[:60]) != stored_node_crc:
                    issue("inode_crc")
                    continue
                old = inode_versions.get(ino)
                record = (version, mode, isize, dsize)
                if old is not None and version == old[0] and record != old:
                    issue("inode_version_conflict")
                if old is None or version > old[0]:
                    inode_versions[ino] = record
                continue

            if node_type == JFFS2_NODETYPE_DIRENT:
                node_counts["dirent"] += 1
                if total_len < 40:
                    issue("short_dirent")
                    continue
                dirent_header = block[node_start:node_start + 40]
                parent, version, ino, _ = struct.unpack_from(">IIII", dirent_header, 12)
                name_size = dirent_header[28]
                stored_node_crc, stored_name_crc = struct.unpack_from(">II", dirent_header, 32)
                if name_size > 254 or total_len != 40 + name_size:
                    issue("dirent_length_mismatch")
                    continue
                name_raw = block[node_start + 40:node_start + 40 + name_size]
                if jffs2_crc0(dirent_header[:32]) != stored_node_crc:
                    issue("dirent_crc")
                    continue
                if jffs2_crc0(name_raw) != stored_name_crc:
                    issue("dirent_name_crc")
                    continue
                name_raw = name_raw.split(b"\0", 1)[0]
                if not name_raw or name_raw in (b".", b"..") or b"/" in name_raw:
                    issue("unsafe_dirent_name")
                    continue
                key = (parent, name_raw)
                old = dirent_versions.get(key)
                record = (version, ino)
                if old is not None and version == old[0] and record != old:
                    issue("dirent_version_conflict")
                if old is None or version > old[0]:
                    dirent_versions[key] = record
                continue

            node_counts["unknown"] += 1
            issue("unknown_accurate_node")

        if block_bad_header:
            issue_counts["invalid_node_header"] = issue_counts.get("invalid_node_header", 0) + block_bad_header
        if block == b"\xff" * eraseblock_size:
            erased_blocks += 1
        else:
            accurate_markers = [n for n in block_nodes if n[1] == JFFS2_NODETYPE_CLEANMARKER]
            other_nodes = [n for n in block_nodes if n[1] != JFFS2_NODETYPE_CLEANMARKER]
            only_cleanmarker = (
                len(accurate_markers) == 1 and accurate_markers[0][0] == 0 and
                accurate_markers[0][2] == 12 and not other_nodes and not block_bad_header and
                block[12:] == b"\xff" * (eraseblock_size - 12)
            )
            if only_cleanmarker:
                cleanmarker_only_blocks += 1
            elif other_nodes:
                blocks_with_nonmarker_nodes += 1

    # Resolve each parent/name to its newest dirent version, then walk only the
    # reachable namespace from JFFS2 root inode 1.  ino=0 records are deletions.
    children = {}
    for (parent, name), (version, ino) in dirent_versions.items():
        if ino:
            children.setdefault(parent, []).append((name, ino))

    paths = []
    directory_count = 0
    regular_file_count = symlink_count = other_file_count = 0
    logical_file_bytes = 0
    queue = [(1, "/overlay")]
    seen_directories = set()
    while queue:
        parent, parent_path = queue.pop(0)
        if parent in seen_directories:
            issue("directory_cycle_or_alias")
            continue
        seen_directories.add(parent)
        parent_inode = inode_versions.get(parent)
        if parent_inode is not None and stat.S_ISDIR(parent_inode[1]):
            directory_count += 1
        elif parent == 1 and parent_inode is None and children.get(1):
            # Linux JFFS2 synthesizes the root inode when it has children but
            # no raw inode node on flash (readinode.c, inode number 1).
            directory_count += 1
        for name_raw, ino in sorted(children.get(parent, []), key=lambda item: item[0]):
            inode = inode_versions.get(ino)
            if inode is None:
                issue("dirent_without_inode")
                continue
            try:
                name = name_raw.decode("utf-8", errors="strict")
            except UnicodeDecodeError:
                name = name_raw.decode("utf-8", errors="backslashreplace")
                issue("non_utf8_path")
            path = parent_path.rstrip("/") + "/" + name
            _, mode, isize, dsize = inode
            if stat.S_ISDIR(mode):
                queue.append((ino, path))
                continue
            if stat.S_ISLNK(mode) and isize == 0:
                isize = dsize
            if stat.S_ISREG(mode):
                regular_file_count += 1
            elif stat.S_ISLNK(mode):
                symlink_count += 1
            else:
                other_file_count += 1
            logical_file_bytes += isize
            paths.append({"path": path, "size_bytes": isize})

    paths.sort(key=lambda item: item["path"])
    root_inode = inode_versions.get(1)
    root_is_dir = ((root_inode is not None and stat.S_ISDIR(root_inode[1])) or
                   (root_inode is None and bool(children.get(1))))
    complete = not issue_counts and root_is_dir
    return {
        "eraseblock_size": eraseblock_size,
        "eraseblocks": len(region) // eraseblock_size,
        "cleanmarker_only_blocks": cleanmarker_only_blocks,
        "erased_blocks": erased_blocks,
        "blocks_with_nonmarker_nodes": blocks_with_nonmarker_nodes,
        "valid_node_count": valid_node_count,
        "node_counts": node_counts,
        "directory_count": directory_count,
        "root_directory_implicit": root_inode is None and bool(children.get(1)),
        "regular_file_count": regular_file_count,
        "symlink_count": symlink_count,
        "other_file_count": other_file_count,
        "logical_file_bytes": logical_file_bytes,
        "complete": complete,
        "issues": issue_counts,
        "paths": paths,
        "payloads_decoded": False,
    }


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
    overlay = manifest.get("jffs2_inventory")
    if overlay:
        lines += [
            "",
            "## JFFS2 path/size inventory",
            "",
            (f"{overlay['eraseblocks']} eraseblocks × {overlay['eraseblock_size']:,} B; "
             f"{overlay['cleanmarker_only_blocks']} cleanmarker-only blocks, "
             f"{overlay['erased_blocks']} all-0xff blocks, "
             f"{overlay['blocks_with_nonmarker_nodes']} blocks with non-marker nodes."),
            (f"{overlay['directory_count']} reachable directories; "
             f"{overlay['regular_file_count']} regular files, {overlay['symlink_count']} symlinks, "
             f"{overlay['other_file_count']} other entries; "
             f"{overlay['logical_file_bytes']:,} logical bytes. "
             "File payloads were not decoded."),
            "",
            "| Path | Logical size (bytes) |",
            "|---|---:|",
        ]
        for item in overlay["paths"]:
            path = html.escape(item["path"], quote=False).replace("|", "&#124;")
            path = "".join(
                f"&#x{ord(char):02x};" if ord(char) < 0x20 or ord(char) == 0x7F else char
                for char in path
            )
            lines.append(f"| <code>{path}</code> | {item['size_bytes']:,} |")
        if overlay["issues"]:
            lines += ["", f"Parser issues: `{json.dumps(overlay['issues'], sort_keys=True)}`."]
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
        pad_len = (-sqfs_end) % 0x1000
        zero_padded = (pad_len > 0 and len(tail) >= pad_len and
                       tail[:pad_len] == b"\x00" * pad_len and
                       tail[pad_len:] == b"\xff" * (len(tail) - pad_len))
        if sqfs_end > 0xBC0000:
            check(checks, "SquashFS tail padding", False,
                  "SquashFS bytes_used extends past the fixed 0xbc0000 image boundary", fatal=False)
        else:
            check(checks, "SquashFS tail padding", tail_non_ff == 0 or zero_padded,
                  "all erased immediately after bytes_used" if tail_non_ff == 0 else
                  f"{pad_len} zero pad bytes to 4 KiB boundary; erased after" if zero_padded else
                  f"{tail_non_ff} non-erased bytes after SquashFS bytes_used", fatal=False)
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

    if args.overlay_inventory:
        overlay = jffs2_inventory(slices[7])
        overlay_detail = (
            f"{len(overlay['paths'])} non-directory paths; {overlay['directory_count']} directories; "
            f"{overlay['cleanmarker_only_blocks']} cleanmarker-only blocks, "
            f"{overlay['erased_blocks']} all-0xff blocks, "
            f"{overlay['blocks_with_nonmarker_nodes']} blocks with non-marker nodes; "
            f"file payloads not decoded; issues={overlay['issues']}"
        )
        check(checks, "mtd7 JFFS2 path/size inventory", overlay["complete"], overlay_detail, fatal=False)
        manifest_info["jffs2_inventory"] = overlay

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
    parser.add_argument("--overlay-inventory", action="store_true",
                        help="include a JFFS2 path/size inventory; file payloads are not decoded")
    args = parser.parse_args()
    try:
        return run(args)
    except (OSError, ValueError, struct.error) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
