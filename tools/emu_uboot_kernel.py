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
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.mips_const import UC_MIPS_REG_GP, UC_MIPS_REG_PC  # noqa: E402

LIMIT, LOADADDR = 0x200000, 0x800000
size, load, entry = struct.unpack(">III", image[12:24])
raw = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(image[64:64 + size])  # the factory kernel has trailing bytes
phys = load & 0x1FFFFFFF
print(f"uImage {64 + size:,} B of {LIMIT:,} B ({LIMIT - 64 - size:+,} B free), unpacks to {len(raw):,} B at {load:#x}, entry {entry:#x}")
if phys + len(raw) > LOADADDR:
    print(f"note: the unpacked kernel ends {phys + len(raw) - LOADADDR:,} B past {LOADADDR:#x}, over the compressed image")
rec.check(64 + size <= LIMIT, "fits the fixed 2 MiB read of flash_flash")


# On the board U-Boot first moves itself to the top of RAM. Do the same, with its own relocate_code():
# at its link address (phys 0x400000) the unpacked kernel would overwrite it.
eu = rec.eu
NEW_BASE, LINK_GP = 0xA6000000, 0xA0443E40
link_address, link_stubs = eu.A, eu.common_stubs


def relocate(board):
    eu.A = link_address
    board.wr(eu.BASE, eu.D)                 # the emulator cleared .bss, which overlays the relocation table
    board.u.hook_add(UC_HOOK_CODE, board._code, begin=NEW_BASE, end=NEW_BASE + 0x50000)
    eu.A = lambda name: link_address(name) + NEW_BASE - eu.BASE
    board.stub("board_init_r", lambda _e, _a: "STOP")
    board.u.reg_write(UC_MIPS_REG_GP, LINK_GP)
    board.call(link_address("relocate_code"), (rec.STACK, rec.GD, NEW_BASE))
    if board.u.reg_read(UC_MIPS_REG_PC) != eu.A("board_init_r"):
        raise SystemExit("relocation of U-Boot failed")
    board.wr(eu.BASE, b"\0" * len(eu.D))     # nothing may still run from the old copy
    link_stubs(board)


def keep_kernel(board, _args):
    board.unpacked = board.rd(load, len(raw))
    board.kernel = board.unpacked[:12]
    return "STOP"


def patched_init(self, flash, init=rec.Board.__init__):
    self.unpacked = None
    init(self, flash)
    self.stub("boot_selected_os", keep_kernel)


eu.common_stubs = relocate
rec.Board.__init__ = patched_init
board = rec.power_on(kernel=image)
rec.check(board.unpacked is not None, "U-Boot accepts the image and hands over to the kernel")
rec.check(board.unpacked == raw, "the kernel in RAM is byte-identical to the original")
rec.check(not board.ops, "flash not written")
sys.exit(1 if rec.failures else 0)
