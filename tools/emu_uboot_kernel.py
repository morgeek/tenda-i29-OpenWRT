#!/usr/bin/env python3
"""Does the real i29 boot loader accept and unpack this kernel from flash?

    pip install unicorn
    python3 tools/emu_uboot_kernel.py KERNEL.uImage [dumps/2026-12-14]

Puts the uImage at flash 0x100000 of a simulated board and runs U-Boot's own `bootcmd` (a fixed
2 MiB read to 0x80800000, then bootm), with the emulator of emu_uboot_recovery.py. The result must be
the exact kernel in RAM at its load address: U-Boot accepts an output that overlaps the compressed
image, so a size check alone does not prove it. Exit code 1 on failure.
Does not prove that the kernel itself runs.
"""
import lzma
import os
import struct
import sys

image = open(sys.argv[1], "rb").read()
sys.argv = [sys.argv[0]] + sys.argv[2:3]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import emu_uboot_recovery as rec  # noqa: E402

LIMIT, LOADADDR = 0x200000, 0x800000
size, load, entry = struct.unpack(">III", image[12:24])
raw = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(image[64:64 + size])  # the factory kernel has trailing bytes
phys = load & 0x1FFFFFFF
print(f"uImage {64 + size:,} B of {LIMIT:,} B ({LIMIT - 64 - size:+,} B free), unpacks to {len(raw):,} B at {load:#x}, entry {entry:#x}")
if phys + len(raw) > LOADADDR:
    print(f"note: the unpacked kernel ends {phys + len(raw) - LOADADDR:,} B past {LOADADDR:#x}, over the compressed image")
rec.check(64 + size <= LIMIT, "fits the fixed 2 MiB read of flash_flash")


def keep_kernel(board, _args):
    board.unpacked = board.rd(load, len(raw))
    board.kernel = board.unpacked[:12]
    return "STOP"


def patched_init(self, flash, init=rec.Board.__init__):
    self.unpacked = None
    init(self, flash)
    self.stub("boot_selected_os", keep_kernel)


rec.relocate_every_board()
rec.Board.__init__ = patched_init
board = rec.power_on(kernel=image)
rec.check(board.unpacked is not None, "U-Boot accepts the image and hands over to the kernel")
rec.check(board.unpacked == raw, "the kernel in RAM is byte-identical to the original")
rec.check(not board.ops, "flash not written")
sys.exit(1 if rec.failures else 0)
