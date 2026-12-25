#!/usr/bin/env python3
"""The first instructions of the Linux 6.12 image, from U-Boot's jump to `calibrate_delay` (task K1).

    pip install unicorn==2.1.4          (2.0.1.post1 works too, with "setuptools<70")
    python3 tools/emu_kernel_start.py IMAGE.uImage System.map [--log FILE] [--ids read.txt] [--k6]

IMAGE is the RAM test image (`*tenda_i29-initramfs-kernel.bin`) or the flash kernel; System.map comes from the same
build. The image is unpacked where U-Boot puts it, the registers are set as U-Boot's `bootm` leaves them (read in
`dumps/2026-12-14/uboot_full.dis`, see docs/reference/KERNEL_START_EMULATION.md) and the kernel runs on an emulated processor, with
a model of the serial port, of the Coherence Manager, CPC and GIC, and of the few registers read before the console.

Proves: the kernel gets through its entry code, the EVA set-up (the same SegCtl values as Tenda's 4.9 kernel), the CPU,
CM, CPC and CPS probes, the device tree, the memory set-up, the caches, the interrupt controller and the first timer, and
prints `Linux version 6.12...` on the serial port; it stops at `calibrate_delay`, where timer interrupts are needed.
Does not prove: anything the model answers in place of the chip (listed at the end of each run), what comes after
`calibrate_delay`, nor the other processors. Unicorn's P5600 stands for the interAptiv: the CP0 registers that differ and
the MT instructions are answered here, each one listed in the code with its source.
--ids takes the report of tools/hwtest/soc_ids.sh (test 7 of docs/history/NO_UART_TESTS.md, read on the i29): the read-only
fields of the chip replace the model's assumed ones, and the registers U-Boot sets up are compared with its values.
--k6: the image is the second kernel of research/kernel-6.12/k6 (the FRITZ!Box 6.18 port, linked at 0x80500000): its own
banner, SegCtl values and processor start (the i29's first stage leaves the other processors waiting in the mailbox) are
checked instead of those of our 6.12 kernel; UART_RAM_BOOT.md's table of console lines is not.
Exit code 1 on failure.
"""
import bisect
import collections
import ctypes
import lzma
import os
import re
import struct
import sys

from unicorn import UC_ARCH_MIPS, UC_HOOK_BLOCK, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_UNMAPPED, UC_MODE_BIG_ENDIAN, \
    UC_MODE_MIPS32, UC_PROT_ALL, Uc, UcError
from unicorn.mips_const import UC_CPU_MIPS32_P5600, UC_MIPS_REG_0, UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, \
    UC_MIPS_REG_A3, UC_MIPS_REG_PC, UC_MIPS_REG_RA, UC_MIPS_REG_T9, UC_MIPS_REG_V0

args = sys.argv[1:]
log_path = args.pop(args.index("--log") + 1) if "--log" in args else None
ids_path = args.pop(args.index("--ids") + 1) if "--ids" in args else None
K6 = "--k6" in args
args = [a for a in args if a not in ("--log", "--ids", "--k6")]
if len(args) != 2:
    raise SystemExit(__doc__)
HERE = os.path.dirname(os.path.abspath(__file__))
DOC = os.path.join(os.path.dirname(HERE), "docs", "guides", "UART_RAM_BOOT.md")
failures = []


def check(ok, what):
    print(("  ok    " if ok else "  FAIL  ") + what)
    if not ok:
        failures.append(what)


img = open(args[0], "rb").read()
size, load, entry = struct.unpack(">III", img[12:24])
raw = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(img[64:64 + size])
syms = sorted((int(f[0], 16), f[2]) for f in (line.split() for line in open(args[1])) if len(f) == 3 and f[1] in "tTwW")
SYM = {n: a for a, n in syms}
LINK = SYM.get("_text", 0x60020000)     # ours: 0x60020000 in EVA's kernel segment; K6: 0x80500000 in kseg0
PAGE_OFFSET = LINK & 0xF0000000          # the kernel's address of physical 0x20000000
KIND = {f[2]: f[1] for f in (line.split() for line in open(args[1])) if len(f) == 3}   # data addresses may differ
ADDRS = [a for a, _ in syms]


def name(a):
    """Function and offset of an address, whether it runs at its link address or through U-Boot's kseg1 alias."""
    if LINK >= 0x80000000:
        a = (a & 0x1FFFFFFF) | 0x80000000
    else:
        a = a if 0x60000000 <= a < 0x80000000 else (a & 0x1FFFFFFF) + 0x40000000
    i = bisect.bisect_right(ADDRS, a) - 1
    return "%s+%#x" % (syms[i][1], a - syms[i][0]) if i >= 0 else "%#x" % a


# ---- memory: 128 MiB of DDR seen where each part of the start-up looks for it ---------------------------------------
DDR = 128 << 20
ddr = ctypes.create_string_buffer(DDR)
uc = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 | UC_MODE_BIG_ENDIAN)
uc.ctl_set_cpu_model(UC_CPU_MIPS32_P5600)    # the one MIPS32 model of Unicorn with EVA (SegCtl): interAptiv is r2+EVA
for base in (0x00000000,                     # U-Boot's view: kseg0/kseg1 before the EVA set-up
             0x20000000,                     # mem=128M@512M: kseg1 after the EVA set-up (SegCtl1: 0xa0000000 -> PA 0x20000000)
             0x60000000):                    # the kernel segment: Unicorn maps 0..0x7fffffff one to one, SegCtl2 is not
    uc.mem_map_ptr(base, DDR, UC_PROT_ALL, ctypes.addressof(ddr))   # applied there; PA would be 0x20000000 (same bytes)
uc.mem_write(load & 0x1FFFFFFF, raw)
if K6:
    # The i29's first stage parks the three other processors in the mailbox at physical 0x20000000, 176 bytes each, status
    # 8 = "waiting" (its mtd1 disassembled, docs/history/PORT_COMPARISON_6.18.md). Our 6.12 kernel starts them through the CPC and
    # does not read it; the FRITZ!Box port does, in prom_init.
    for cpu in (1, 2, 3):
        uc.mem_write(176 * cpu, struct.pack(">I", 8))

# ---- the command line as U-Boot hands it over: argv[0] = NULL, one word each, in U-Boot's heap ------------------------
block = re.search(r"<!-- emu:%s -->\s*```uboot\n(.*?)```" % ("k6" if K6 else "ram"), open(DOC, encoding="utf-8").read(),
                  re.S).group(1)
cmdline = next(line.split("bootargs ", 1)[1] for line in block.splitlines() if "setenv bootargs" in line)
cmdline = cmdline.replace("${ethaddr}", "02:00:00:00:00:01").strip()     # a made-up, locally administered MAC
ARGV = 0x05B00000                            # bi_boot_params = malloc(256 KiB): U-Boot's heap, above 0x05a00000
ptrs, p = [0], ARGV + 0x400
for word in cmdline.split():
    uc.mem_write(p, word.encode() + b"\0")
    ptrs.append(0xA0000000 | p)
    p += len(word) + 1
uc.mem_write(ARGV, struct.pack(">%dI" % (len(ptrs) + 1), *ptrs, 0))

# ---- devices -----------------------------------------------------------------------------------------------------------
GCR = 0x12300000
MODEL = {                                    # what a read returns until the kernel writes there
    GCR + 0x0000: 0x00080201,                # GCR_CONFIG: 2 cores, 2 IOCUs, 8 regions (read on the i29, test 7, 2026-12-18)
    GCR + 0x0008: 0x12300000,                # GCR_BASE: where U-Boot uses the CM (0xb2300000)
    GCR + 0x0030: 0x00000600,                # GCR_REV: CM2 (i29, test 7)
    GCR + 0x0080: 0x12320001,                # GIC base, enabled: written by U-Boot
    GCR + 0x0088: 0x12310001,                # CPC base, enabled: written by U-Boot
    GCR + 0x00D0: 0x00000001,                # GIC present
    GCR + 0x00F0: 0x00000001,                # CPC present
    GCR + 0x2010: 0x00000001,                # this core: 2 VPEs   (stock log: VPE topology {2,2})
    GCR + 0x4010: 0x00000001,                # the other core: 2 VPEs
    0x12320000: 0x081F0003,                  # GIC_SH_CONFIG: 256 sources, 4 VPEs (i29, test 7)
    0x12328000: 0x0000001E,                  # GIC_VL_CTL: timer, perf, swint and FDC routable through the GIC, EIC off.
    0x1232C000: 0x0000001E,                  # (and VO_CTL) On a GRX350 the GIC routes the CPU timer: the FRITZ!Box
                                             # port's fix e7ea0d988 is for that case. Stock log: "EIC is off"
    0x16200008: 0x00002000,                  # CGU PLL0A_CFG1: divider 2 = 800 MHz, PLL0A (C0 driver; stock: 800 MHz)
    0x16600048: 0x10100000,                  # ASC0 FSTAT, idle: 16 free places in each FIFO (TXFREE, RXFREE: what the 6.18
                                             # driver of K6 waits for), nothing in them (TXFFL, RXFFL: what ours reads)
    0x1F107344: 0x20020713,                  # MPS chip id (i29, test 7): "GRX500 rev 1.2", as the stock log
}
if K6:
    # K6's clock driver computes the CPU clock (hence the timer's) from the PLL registers that our 6.12 kernel does not read.
    # Read on the i29 under Tenda's kernel (tools/hwtest/clock_probe.sh, tests/fixtures/stock-clock-2026-12-18); the CPU
    # divider (bits 12-15 of PLL0A_CFG1) put back to 2, 800 MHz, as U-Boot leaves it (it read 3, 600 MHz, under cpufreq).
    MODEL.update({0x16200004: 0x000000F3, 0x16200008: 0x40402863, 0x16200034: 0x000000CB, 0x16200038: 0x40401556,
                  0x162000C4: 0x00008084})
# The i29's own values, from tools/hwtest/soc_ids.sh: only the fields the chip fixes (read-only) replace the model's.
I29_FIELDS = {0x12300000: 0xFFFFFFFF,       # GCR_CONFIG
              0x12300030: 0xFFFFFFFF,       # GCR_REV
              0x12302010: 0x000003FF,       # GCR_CL_CONFIG: VPEs of this core (and of the other one, assumed equal)
              0x12320000: 0x00FF01FF,       # GIC_SH_CONFIG: number of sources and of VPEs (COUNTSTOP is writable)
              0x12328000: 0x0000001E,       # GIC_VL_CTL: what is routable (EIC is writable)
              0x1F107344: 0xFFFFFFFF}       # MPS chip id
UBOOT = {0x12300008: 0x12300000, 0x12300060: 0x123F0001, 0x12300080: 0x12320001, 0x12300088: 0x12310001}
i29_report = []
if ids_path:
    real = {int(m.group(1), 16): int(m.group(2), 16) for m in
            re.finditer(r"^0x([0-9a-f]{8}) 0x([0-9a-f]{8}) \S+", open(ids_path).read(), re.M)}
    for a, mask in I29_FIELDS.items():
        if a in real:
            new = (MODEL[a] & ~mask) | (real[a] & mask)
            i29_report.append("%#x: model %#010x, i29 %#010x%s" % (a, MODEL[a], new, "" if new == MODEL[a] else "  <- differs"))
            MODEL[a] = new
            for alias in {0x12302010: (GCR + 0x4010,), 0x12328000: (0x1232C000,)}.get(a, ()):
                MODEL[alias] = new
    for a, v in UBOOT.items():
        if a in real:
            i29_report.append("%#x: U-Boot writes %#010x, the i29 has %#010x%s" % (a, v, real[a], "" if real[a] == v else "  <- differs"))
    if 0x12300090 in real:
        i29_report.append("CM region 0 under Tenda's kernel: base %#010x mask %#010x (6.12 sets 0xa0000000 / 0xf8000003)" %
                          (real[0x12300090], real.get(0x12300098, 0)))
serial, values, first, unmodeled = bytearray(), {}, collections.OrderedDict(), collections.OrderedDict()
gic_local = []
# Clock gates of the CGU (K3). Neither U-Boot nor its first stage enables any but SPI0 (bit 8, spi_gpio_init), yet U-Boot
# uses the switch: the gates are taken as on when the kernel starts. Each block below, reached while its gate is off,
# would hang the bus on the chip (read), or be lost (write).
gates = {0: 0xFFFFFFFF, 1: 0xFFFFFFFF}
GATED = [(0, 5, 0x16E00000, "DMA0"), (0, 7, 0x16900000, "SPI1"), (0, 8, 0x16800000, "SPI0"), (0, 11, 0x16D00000, "SSO"),
         (0, 12, 0x16B00000, "GPTC0"), (0, 13, 0x16300000, "GPTC1"), (0, 14, 0x16400000, "GPTC2"),
         (0, 17, 0x16600000, "ASC0"), (0, 17, 0x16700000, "ASC0 (second UART)"), (0, 4, 0x16A00000, "I2C"),
         (0, 25, 0x16500000, "TDM")]
gate_off_access, gate_log = collections.OrderedDict(), []


def gate_check(u, a, kind):
    for module, bit, base, block in GATED:
        if base <= a < base + 0x100000 and not gates[module] >> bit & 1:
            gate_off_access.setdefault(block, "%s of %#x by %s" % (kind, a, name(u.reg_read(UC_MIPS_REG_PC))))                               # every write to the GIC's VPE-local and VPE-other sections, in order
stop = []


def guarded(fn):
    """An error inside a hook would otherwise pass unnoticed: it stops the run and fails the check."""
    def run(u, *a):
        try:
            return fn(u, *a)
        except Exception as e:                      # noqa: BLE001 - any fault of the model is a failure
            stop.append("fault of the emulator in %s: %r near %s" % (fn.__name__, e, name(u.reg_read(UC_MIPS_REG_PC))))
            u.emu_stop()
            return 0
    return run




@guarded
def io_read(u, off, size, base):
    a = base + off
    gate_check(u, a, "read")
    if a in (0x16200120, 0x16200130):                       # gate status, as the enable/disable writes left it
        return gates[(a - 0x16200120) // 0x10]
    v = values.get(a, MODEL.get(a, 0))
    if a not in MODEL and a not in values:
        unmodeled.setdefault(a, name(u.reg_read(UC_MIPS_REG_PC)))
    first.setdefault(("R", a), (v, name(u.reg_read(UC_MIPS_REG_PC))))
    return v


@guarded
def io_write(u, off, size, v, base):
    a = base + off
    gate_check(u, a, "write")
    if a in (0x16200124, 0x16200128, 0x16200134, 0x16200138):  # gate enable / disable, modules 0 and 1
        m = 0 if a < 0x16200130 else 1
        gates[m] = gates[m] | v if a & 0xF == 4 else gates[m] & ~v
        gate_log.append("%s %d:%#x by %s" % ("on " if a & 0xF == 4 else "off", m, v, name(u.reg_read(UC_MIPS_REG_PC))))
    if 0x16600020 <= a <= 0x16600023:        # ASC0 TBUF (a byte write at +0x23 on a big-endian CPU)
        serial.append(v & 0xFF)
    else:
        values[a] = v
    if 0x12328000 <= a < 0x12330000:
        gic_local.append((a, v))
    first.setdefault(("W", a), (v, name(u.reg_read(UC_MIPS_REG_PC))))


for base, sz in ((0x12000000, 0x01000000), (0x16000000, 0x01000000), (0x1C000000, 0x02000000), (0x1F000000, 0x01000000)):
    uc.mmio_map(base, sz, io_read, base, io_write, base)
    # After the EVA set-up, kseg1 (0xa0000000..) reaches PA 0x20000000.., so the low I/O is reached at 0x3xxxxxxx. Tenda's
    # 4.9 kernel writes the same SegCtl values and reaches its UART and CM the same way: the chip answers there.
    uc.mmio_map(base + 0x20000000, sz, io_read, base, io_write, base)

uc.hook_add(UC_HOOK_MEM_UNMAPPED, lambda u, acc, a, s, v, _: stop.append(
    "%s of %#x, an address with no model (%s)" % ({19: "read", 20: "write", 21: "fetch"}.get(acc, acc), a,
                                                   name(u.reg_read(UC_MIPS_REG_PC)))) and False)


def exception(u, intno, _):
    stop.append("exception %d near %s" % (intno, name(u.reg_read(UC_MIPS_REG_PC))))
    u.emu_stop()


uc.hook_add(UC_HOOK_INTR, exception)

# ---- the CP0 registers and the MT instructions of the interAptiv ------------------------------------------------------
CP0 = {(15, 0): 0x0001A120,                  # PRId: interAptiv (multi) (stock log: "CPU0 revision is: 0001a120")
       (15, 3): 0x12300000 >> 4,             # CMGCRBase: not written by U-Boot; the CM is where U-Boot uses it
       (0, 1): 0x00000001,                   # MVPControl: EVP
       (0, 2): 0x80008401,                   # MVPConf0: 2 VPEs, 2 TCs per core
       (1, 1): 0x00008000,                   # VPEControl: TE
       (1, 2): 0x80000003,                   # VPEConf0: MVP, VPA
       (16, 2): 0x80000447,                  # Config2: L2 of 256 KiB, 8 ways, 32 B lines (stock log)
       (9, 0): 0, (11, 0): 0,                # Count and Compare: Unicorn's Count does not move, modelled below
       (13, 0): 0x00800000,                  # Cause: IV, as U-Boot's start code leaves it
       (15, 1): 0xA0001000}                  # EBase: written by U-Boot's start code; no WG bit (below)
CP0_OR = {(16, 3): (1 << 29) | (1 << 2),     # Config3: CMGCR and MT, which the P5600 lacks
          (16, 7): 1 << 16}                  # Config7.AR: no data cache aliases (stock log: "PIPT, no aliases")
CP0_CLEAR = {(16, 5): 1 << 3}                # Config5.MRP: no MAAR registers on the interAptiv (assumed: release 2)
tc_regs, mt_ops, segctl = collections.defaultdict(int), [], {}
timer = {"count": 0, "compare": 0, "ti": False}


def gpr(u, n):
    return u.reg_read(UC_MIPS_REG_0 + n)


def setgpr(u, n, v):
    if n:
        u.reg_write(UC_MIPS_REG_0 + n, v & 0xFFFFFFFF)


@guarded
def emulate(u, addr, size, w):
    rs, rt, rd, sel = (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31, w & 7
    if w >> 26 == 0x1F or (rs == 0 and (rd, sel) == (9, 0)):  # Count (mfc0, or rdhwr $2): moves on at each read; TI
        if 0 < (timer["compare"] - timer["count"]) & 0xFFFFFFFF <= 64:            # when it reaches Compare
            timer["ti"] = True
        timer["count"] = (timer["count"] + 64) & 0xFFFFFFFF
        setgpr(u, rt, timer["count"])
    elif rs == 0 and (rd, sel) == (13, 0):
        setgpr(u, rt, CP0[(13, 0)] | (1 << 30 if timer["ti"] else 0))
    elif rs == 4 and (rd, sel) == (11, 0):                   # a write to Compare acknowledges the timer
        timer["compare"], timer["ti"] = gpr(u, rt), False
    elif rs == 4 and (rd, sel) == (9, 0):
        timer["count"] = gpr(u, rt)
    elif rs == 4 and (rd, sel) == (15, 1):                   # EBase: bits 31:30 fixed at 10, no write gate (WG)
        CP0[(15, 1)] = 0x80000000 | (gpr(u, rt) & 0x3FFFF000) | (CP0[(15, 1)] & 0x3FF)
    elif rs == 0:
        setgpr(u, rt, CP0[(rd, sel)])
    elif rs == 4:
        CP0[(rd, sel)] = gpr(u, rt)
    elif rs == 11:                                           # dmt/emt (rd 1) and dvpe/evpe (rd 0)
        on, reg, bit = (w >> 5) & 1, (1, 1) if rd == 1 else (0, 1), 0x8000 if rd == 1 else 1
        setgpr(u, rt, CP0[reg])
        CP0[reg] = CP0[reg] | bit if on else CP0[reg] & ~bit
        mt_ops.append(("emt" if on else "dmt") if rd == 1 else ("evpe" if on else "dvpe"))
    elif rs == 8:                                            # mftc0: register rt of the target TC into GPR rd
        setgpr(u, rd, tc_regs[(CP0[(1, 1)] & 0xFF, rt, sel)])
    elif rs == 12:                                           # mttc0
        tc_regs[(CP0[(1, 1)] & 0xFF, rd, sel)] = gpr(u, rt)
        mt_ops.append("mttc0 TC%d $%d,%d=%#x" % (CP0[(1, 1)] & 0xFF, rd, sel, gpr(u, rt)))
    u.reg_write(UC_MIPS_REG_PC, addr + 4)


def branch(w):
    op = w >> 26
    return op in (1, 2, 3, 4, 5, 6, 7, 20, 21, 22, 23) or (op == 0 and (w & 0x3F) in (8, 9))


in_slot = []
for off in range(0, min(len(raw), SYM.get("_etext", 0x60600000) - LINK + 0x200000), 4):   # text and init text
    w = struct.unpack(">I", raw[off:off + 4])[0]
    if w >> 26 != 0x10:
        continue
    rs, rt, rd, sel = (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31, w & 7
    move = rs in (0, 4) and (w & 0x7F8) == 0
    addrs = (LINK + off, (entry & 0xE0000000) + (LINK & 0x1FFFFFFF) + off)    # linked, and through U-Boot's alias
    if move and rs == 4 and rd == 5 and sel in (2, 3, 4):                     # SegCtl writes: recorded, run natively
        for a in addrs:
            uc.hook_add(UC_HOOK_CODE, lambda u, a, s, k: segctl.setdefault(k[0], gpr(u, k[1])), (sel, rt), a, a)
    if move and rs == 0 and ((rd, sel) in CP0_OR or (rd, sel) in CP0_CLEAR):   # read natively, then bits changed
        for a in addrs:
            uc.hook_add(UC_HOOK_CODE, lambda u, a, s, k: setgpr(u, k[0], (gpr(u, k[0]) | k[1]) & ~k[2]),
                        (rt, CP0_OR.get((rd, sel), 0), CP0_CLEAR.get((rd, sel), 0)), a + 4, a + 4)
    if not ((move and (rd, sel) in CP0) or (rs == 11 and rd in (0, 1)) or rs in (8, 12)):
        continue
    if off and branch(struct.unpack(">I", raw[off - 4:off])[0]):   # cannot be skipped: Unicorn's own P5600 answers
        for a in addrs:
            uc.hook_add(UC_HOOK_CODE, lambda u, a, s, k: in_slot.append(k) if k not in in_slot else None,
                        "%s (%s)" % (name(LINK + off), "mfc0 $%d,%d" % (rd, sel) if move and rs == 0 else "%#010x" % w), a, a)
        continue
    for a in addrs:
        uc.hook_add(UC_HOOK_CODE, lambda u, a, s, w: emulate(u, a, s, w), w, a, a)

for off in range(0, min(len(raw), SYM.get("_etext", 0x60600000) - LINK + 0x200000), 4):
    w = struct.unpack(">I", raw[off:off + 4])[0]
    if w & 0xFFE0FFFF == 0x7C00103B and not (off and branch(struct.unpack(">I", raw[off - 4:off])[0])):
        uc.hook_add(UC_HOOK_CODE, lambda u, a, s, w: emulate(u, a, s, w), w, LINK + off, LINK + off)

# ---- what the kernel does: panics, function results, where it stops ---------------------------------------------------
STOP_AT = "calibrate_delay"
reached, results = [], {}


def cstr(a):
    try:
        return bytes(uc.mem_read(a, 300)).split(b"\0")[0].decode("latin1").strip()
    except UcError:
        return "%#x" % a


uc.hook_add(UC_HOOK_CODE, lambda u, a, s, _: (stop.append("panic: " + cstr(u.reg_read(UC_MIPS_REG_A0))), u.emu_stop()),
            None, SYM["panic"], SYM["panic"])
uc.hook_add(UC_HOOK_CODE, lambda u, a, s, _: (stop.append("reached " + STOP_AT), u.emu_stop()), None, SYM[STOP_AT],
            SYM[STOP_AT])
for fn in ("start_kernel", "setup_arch", "cpu_probe", "mips_cm_probe", "prom_init", "ltq_soc_detect", "mips_cpc_probe",
           "register_cps_smp_ops", "setup_early_printk", "plat_mem_setup", "early_init_dt_scan", "cpu_cache_init",
           "paging_init", "trap_init", "mm_core_init", "sched_init", "init_IRQ", "time_init", "plat_time_init",
           "r4k_clockevent_init", "console_init", "setcoherentio", "register_vmb_smp_ops", "plat_smp_setup"):
    if fn in SYM:
        uc.hook_add(UC_HOOK_CODE, lambda u, a, s, f: reached.append(f), fn, SYM[fn], SYM[fn])


def result_of(fn):
    def enter(u, a, s, _):
        if fn not in results:
            ra = u.reg_read(UC_MIPS_REG_RA)
            uc.hook_add(UC_HOOK_CODE, lambda u2, a2, s2, _2: results.setdefault(fn, u2.reg_read(UC_MIPS_REG_V0)), None, ra, ra)
    uc.hook_add(UC_HOOK_CODE, enter, None, SYM[fn], SYM[fn])


for fn in ("mips_cm_probe", "mips_cpc_probe", "register_cps_smp_ops", "register_vmb_smp_ops", "c0_compare_int_usable",
           "r4k_clockevent_init"):
    if fn in SYM:
        result_of(fn)
last = collections.deque(maxlen=12)
uc.hook_add(UC_HOOK_BLOCK, lambda u, a, s, _: last.append(a))

# ---- U-Boot's jump: a few instructions put the CP0 state U-Boot leaves, then `jalr t9` as in its bootm ----------------
STUB = 0x05F00000                           # in U-Boot's own memory (above 0x05a00000), never touched by the kernel early


def ins(rt, rs, pos, size):
    return 0x7C000004 | rs << 21 | rt << 16 | (pos + size - 1) << 11 | pos << 6


stub = [0x24090005,                         # li    t1, 5          K0 = 5, cacheable coherent: U-Boot's change_k0_cca
        0x40088000, ins(8, 9, 0, 3), 0x40888000,   # mfc0/ins/mtc0  Config.K0
        0x40088005, 0x3C092FFF, 0x3529FFFF, 0x01094024, 0x40888005,   # Config5 &= 0x2fffffff, as U-Boot's start code
        0x3C08A000, 0x35081000, 0x40887801,  # EBase = 0xa0001000, as U-Boot's start code
        0x000000C0,                         # ehb
        0x03200008, 0x00000000]             # jr t9; nop
uc.mem_write(STUB, struct.pack(">%dI" % len(stub), *stub))
for reg, val in ((UC_MIPS_REG_A0, len(ptrs)), (UC_MIPS_REG_A1, 0xA0000000 | ARGV),
                 (UC_MIPS_REG_A2, 0xA0000000 | (ARGV + 0x300)), (UC_MIPS_REG_A3, 0), (UC_MIPS_REG_T9, entry)):
    uc.reg_write(reg, val)

print("=== %s: %d B unpacked at %#x, entry %#x" % (os.path.basename(args[0]), len(raw), load, entry))
print("  command line (UART_RAM_BOOT.md, made-up MAC): " + cmdline)
try:
    uc.emu_start(0xA0000000 | STUB, 0xFFFFFFFF, count=200_000_000)
except UcError as e:
    stop.append("%s near %s" % (e, name(uc.reg_read(UC_MIPS_REG_PC))))
console = serial.decode("latin1")
print("--- serial port ---")
print(console.rstrip())
print("--- end of the serial port ---")
print("  stopped: " + ("; ".join(stop) or "instruction budget used, near " + name(uc.reg_read(UC_MIPS_REG_PC))))
print("  last code: " + " ".join(name(a) for a in last))
print("  functions reached: " + " ".join(dict.fromkeys(reached)))
signed = {k: v - (1 << 32) if v & 0x80000000 else v for k, v in results.items()}
print("  results: " + ", ".join("%s=%d" % kv for kv in signed.items()))
print("  MT instructions answered: " + ", ".join(mt_ops))
print("  clock gates switched (module:bits): " + ", ".join(g.split(" by ")[0] for g in gate_log))
for line in i29_report:
    print("  i29 (soc_ids.sh): " + line)
print("  device registers the model does not know (read as 0): " +
      ", ".join("%#x (%s)" % (a, w) for a, w in unmodeled.items()))
if log_path:
    with open(log_path, "w") as f:
        f.write("first access to each device register, in order\n")
        for (kind, a), (v, w) in first.items():
            f.write("%s %#010x %#010x %s\n" % (kind, a, v, w))

# ---- DMA: what the kernel decided, and its uncached address for a buffer, once the run is over --------------------------
ended = list(stop)
uncached = None
if "arch_dma_set_uncached" in SYM:
    BACK = 0xA0000000 | (STUB + 0x100)                       # a return address with a hook that stops the run
    uc.hook_add(UC_HOOK_CODE, lambda u, a, s, _: u.emu_stop(), None, BACK, BACK)
    uc.reg_write(UC_MIPS_REG_A0, PAGE_OFFSET + 0x02000000)   # a buffer in the kernel's memory: physical 0x22000000
    uc.reg_write(UC_MIPS_REG_A1, 4096)
    uc.reg_write(UC_MIPS_REG_RA, BACK)
    stop.clear()
    try:
        uc.emu_start(SYM["arch_dma_set_uncached"], 0xFFFFFFFF, count=1000)
        uncached = uc.reg_read(UC_MIPS_REG_V0)
    except UcError:
        pass


def eva_phys(va):
    """Physical address of a kseg0/kseg1 address under the SegCtl values the kernel wrote (512 MiB segments)."""
    cfg = (segctl.get(3, 0) >> (16 if va < 0xA0000000 else 0)) & 0xFFFF   # SegCtl1: CFG3 for 0x8.., CFG2 for 0xa..
    return ((cfg >> 9) & 0x7F) << 29 | (va & 0x1FFFFFFF)


# ---- checks ------------------------------------------------------------------------------------------------------------
K0 = 5
STOCK = {2: 0x00280A0A | K0 << 16, 3: 0x0408020A | K0 << 16, 4: 0x00380048 | K0}   # Tenda's 4.9 kernel_entry, K0 inserted
# K6 (mach-intel-mips/kernel-entry-init.h): kseg0 and kseg1 both reach physical 0x20000000, kuseg mapped, K0 inserted
FRITZ = {2: 0x00280A0A | K0 << 16, 3: 0x0208020A | K0 << 16, 4: 0x00380038 | K0 << 16 | K0}
version = "6.18" if K6 else "6.12"
check(re.search(r"Linux version %s\.\d+" % re.escape(version), console) is not None,
      "the serial port prints 'Linux version %s...'" % version)
expected = re.search(r"<!-- emu:expected -->\s*\n((?:\|.*\n)+)", open(DOC, encoding="utf-8").read())
wanted = [m.group(1) for m in (re.match(r"\| `([^`]+)` \| yes \|", row) for row in (expected.group(1).splitlines()
          if expected else [])) if m]
pos, missing = 0, []
for text in wanted:
    at = console.find(text, pos)
    if at < 0:
        missing.append(text)
    else:
        pos = at + len(text)
if K6:
    check(segctl == FRITZ, "EVA: SegCtl0-2 = %s, the values of the FRITZ!Box port's kernel_entry" %
          " ".join("%08x" % segctl.get(i, 0) for i in (2, 3, 4)))
    check(eva_phys(0x80000000) == 0x20000000 and eva_phys(0xA0000000) == 0x20000000,
          "kseg0 and kseg1 reach the i29's memory at physical 0x20000000")
    check(signed.get("register_vmb_smp_ops") == 0 and "VPE topology {2,2} total 4, 4 released by the firmware" in console,
          "the other 3 processors found waiting in the mailbox, as the i29's first stage leaves them (VMB)")
else:
    check(len(wanted) >= 10 and not missing, "the console shows the %d lines of UART_RAM_BOOT.md's table, in order%s" %
          (len(wanted), ("; missing or out of order: " + " | ".join(missing)) if missing else ""))
    check(segctl == STOCK, "EVA: SegCtl0-2 = %s, the values of Tenda's 4.9 kernel" %
          " ".join("%08x" % segctl.get(i, 0) for i in (2, 3, 4)))
    check(signed.get("mips_cm_probe") == 0 and signed.get("mips_cpc_probe") == 0 and signed.get("register_cps_smp_ops") == 0,
          "Coherence Manager, CPC and CPS found")
    check("VPE topology {2,2} total 4" in console, "4 processors seen (2 cores of 2 VPEs), as Tenda's kernel")
check(signed.get("r4k_clockevent_init") == 0, "the CPU timer is accepted as the first clock event")
# The FRITZ!Box port's hang before "Calibrating delay loop" (fixed by its e7ea0d988): the CPU timer's GIC map register
# never written and its local interrupt left masked. Here: map (VL/VO + 0x48) to a pin, then set-mask bit 2 (VL/VO + 0x10).
timer_map = [v for a, v in gic_local if a & 0x3FFF in (0x0048, 0x4048) and v & 0x80000000]
timer_on = [v for a, v in gic_local if a & 0x3FFF in (0x0010, 0x4010) and v & (1 << 2)]
check(bool(timer_map) and bool(timer_on), "the CPU timer's interrupt is mapped to a pin (%s) and unmasked in the GIC" %
      ", ".join("%#x" % v for v in timer_map[:2]))
check(not gate_off_access, "no block is used while the kernel has switched its clock off%s" %
      "".join("; %s: %s" % kv for kv in gate_off_access.items()))
check(ended == ["reached " + STOP_AT], "reaches %s with no panic, no exception and no unknown address" % STOP_AT)
# dma_default_coherent starts at 0 (in .bss) and only setcoherentio() sets it: the System.map's data addresses belong to the
# last kernel linked, which is not always this image, so the variable itself is not read.
check(KIND.get("dma_default_coherent") in ("b", "B") and "setcoherentio" in SYM and "setcoherentio" not in reached,
      "DMA handled as not coherent with the caches, as Tenda's 'nocoherentio' (dma_default_coherent stays 0)")
check(uncached is not None and 0xA0000000 <= uncached < 0xC0000000 and eva_phys(uncached) == 0x22000000,
      "an uncached DMA buffer (%s) reaches the same memory as the kernel's own address, through SegCtl1" %
      ("%#x" % uncached if uncached is not None else "not computed"))
print("  in delay slots, answered by Unicorn's P5600 itself: " + (", ".join(in_slot) or "none reached"))
print("RESULT: %s" % ("FAIL: " + "; ".join(failures) if failures else "PASS"))
sys.exit(1 if failures else 0)
