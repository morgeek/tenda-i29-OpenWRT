#!/usr/bin/env python3
"""MIPS32 disassembler for sstripped ELF .so/.exe using program headers.

Resolves:
  - SVR4 PIC GOT calls & local pointers via $gp (DT_PLTGOT / DT_MIPS_LOCAL_GOTNO / DT_MIPS_GOTSYM)
  - Non-PIC PLT stubs via DT_JMPREL (e.g. jal 0x484xxx in /usr/sbin/httpd)
  - lui/addiu .rodata ASCII string references
  - Works with capstone if installed, or falls back to a built-in pure-Python MIPS32 decoder (python3 -I safe).

Usage: mdis.py <elf> [vaddr size name] ...   (hex vaddr/size)
If no funcs given, lists dynamic & PLT stub symbols.
"""
import struct
import sys

try:
    from capstone import Cs, CS_ARCH_MIPS, CS_MODE_BIG_ENDIAN, CS_MODE_LITTLE_ENDIAN, CS_MODE_MIPS32
    HAS_CAPSTONE = True
except ImportError:
    HAS_CAPSTONE = False

REGS = [
    "$zero", "$at", "$v0", "$v1", "$a0", "$a1", "$a2", "$a3",
    "$t0", "$t1", "$t2", "$t3", "$t4", "$t5", "$t6", "$t7",
    "$s0", "$s1", "$s2", "$s3", "$s4", "$s5", "$s6", "$s7",
    "$t8", "$t9", "$k0", "$k1", "$gp", "$sp", "$fp", "$ra",
]


def read_elf(path):
    d = open(path, "rb").read()
    assert d[:4] == b"\x7fELF", "Not an ELF file"
    be = d[5] == 2
    e = ">" if be else "<"
    (e_type, e_machine, e_version, e_entry, e_phoff, e_shoff, e_flags,
     e_ehsize, e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx) = struct.unpack_from(e + "HHIIIIIHHHHHH", d, 16)
    phs = []
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        phs.append(struct.unpack_from(e + "IIIIIIII", d, off))
    loads = [(po, pv, pf, pm, pflg) for pt, po, pv, _, pf, pm, pflg, _ in phs if pt == 1]

    def v2o(v):
        for off, va, fsz, _, _ in loads:
            if va <= v < va + fsz:
                return off + (v - va)
        return None

    tags = {}
    for pt, doff, _, _, dsz, _, _, _ in phs:
        if pt == 2:  # PT_DYNAMIC
            for k in range(0, dsz, 8):
                tag, val = struct.unpack_from(e + "II", d, doff + k)
                if tag == 0:
                    break
                tags[tag] = val

    syms = []
    symmap = {}
    got = {}
    gp_val = None

    if 5 in tags and 6 in tags:
        to = v2o(tags[5])
        so = v2o(tags[6])
        syment = tags.get(11, 16)
        n = tags.get(0x70000011) or ((to - so) // syment if to and so and to > so else 2000)
        for i in range(n):
            base = so + i * syment
            if base + 16 > len(d):
                break
            st_name, st_value, st_size, st_info, st_other, st_shndx = struct.unpack_from(e + "IIIBBH", d, base)
            end = d.find(b"\0", to + st_name) if to is not None and to + st_name < len(d) else -1
            nm = d[to + st_name:end].decode("latin1", "replace") if end != -1 else ""
            syms.append((nm, st_value, st_size, st_info, st_shndx))
            if nm and st_value:
                symmap[st_value] = nm

        # 1. SVR4 MIPS PIC GOT ($gp = DT_PLTGOT + 0x7ff0)
        pltgot = tags.get(3)
        local_gotno = tags.get(0x7000000a, 0)
        gotsym = tags.get(0x70000013, 0)
        gotoff = v2o(pltgot) if pltgot else None
        if pltgot and gotoff is not None:
            gp_val = pltgot + 0x7ff0
            for i in range(local_gotno):
                if gotoff + i * 4 + 4 > len(d):
                    break
                val = struct.unpack_from(e + "I", d, gotoff + i * 4)[0]
                got[(pltgot + i * 4) - gp_val] = (val, symmap.get(val))
            for idx in range(gotsym, len(syms)):
                i = local_gotno + (idx - gotsym)
                if gotoff + i * 4 + 4 > len(d):
                    break
                val = struct.unpack_from(e + "I", d, gotoff + i * 4)[0]
                got[(pltgot + i * 4) - gp_val] = (val, syms[idx][0])

        # 2. Non-PIC PLT stubs via DT_JMPREL (tag 23) + DT_PLTRELSZ (tag 2)
        if 23 in tags and 2 in tags:
            jmprel = v2o(tags[23])
            plt_got_sym = {}
            if jmprel is not None:
                for k in range(0, tags[2], 8):
                    r_off, r_info = struct.unpack_from(e + "II", d, jmprel + k)
                    sidx = r_info >> 8
                    if sidx < len(syms):
                        plt_got_sym[r_off] = syms[sidx][0]
            for off, va, fsz, _, flg in loads:
                if flg & 1:
                    for p in range(off, off + fsz - 16, 4):
                        w0, w1, w2 = struct.unpack_from(e + "3I", d, p)
                        if (w0 >> 16) == 0x3c0f and ((w1 >> 21) & 31) == 15 and ((w1 >> 16) & 31) == 25 and w2 == 0x03200008:
                            hi = (w0 & 0xffff) << 16
                            lo = (w1 & 0xffff) - 0x10000 if (w1 & 0xffff) >= 0x8000 else (w1 & 0xffff)
                            gaddr = (hi + lo) & 0xffffffff
                            if gaddr in plt_got_sym:
                                symmap[va + (p - off)] = f"{plt_got_sym[gaddr]}@plt"

    return d, be, v2o, syms, symmap, got


def decode_mips_fallback(code, base_va, be):
    """Minimal pure-Python MIPS32 decoder when capstone is unavailable (e.g. python3 -I)."""
    e = ">" if be else "<"
    out = []
    for off in range(0, len(code) - (len(code) % 4), 4):
        w = struct.unpack_from(e + "I", code, off)[0]
        va = base_va + off
        op = w >> 26
        rs, rt, rd = (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31
        sh, fn = (w >> 6) & 31, w & 63
        imm = w & 0xffff
        imms = imm - 0x10000 if imm >= 0x8000 else imm
        if w == 0:
            mn, op_s = "nop", ""
        elif op == 0:
            rmap = {0x21: "addu", 0x23: "subu", 0x24: "and", 0x25: "or", 0x26: "xor", 0x2a: "slt", 0x2b: "sltu"}
            if fn in rmap:
                if fn == 0x25 and rt == 0:
                    mn, op_s = "move", f"{REGS[rd]}, {REGS[rs]}"
                else:
                    mn, op_s = rmap[fn], f"{REGS[rd]}, {REGS[rs]}, {REGS[rt]}"
            elif fn in (0x00, 0x02, 0x03):
                mn = {0: "sll", 2: "srl", 3: "sra"}[fn]
                op_s = f"{REGS[rd]}, {REGS[rt]}, {sh}"
            elif fn == 0x08:
                mn, op_s = "jr", REGS[rs]
            elif fn == 0x09:
                mn, op_s = "jalr", REGS[rs]
            else:
                mn, op_s = ".word", f"0x{w:08x}"
        elif op in (2, 3):
            tva = ((va + 4) & 0xf0000000) | ((w & 0x03ffffff) << 2)
            mn, op_s = ("j" if op == 2 else "jal"), f"0x{tva:x}"
        elif op == 1 and rt in (0, 1, 0x10, 0x11):
            tva = va + 4 + (imms << 2)
            mn = {0: "bltz", 1: "bgez", 0x10: "bltzal", 0x11: "bgezal"}[rt]
            op_s = f"{REGS[rs]}, 0x{tva:x}"
        elif op in (4, 5):
            tva = va + 4 + (imms << 2)
            mn, op_s = ("beq" if op == 4 else "bne"), f"{REGS[rs]}, {REGS[rt]}, 0x{tva:x}"
        elif op in (6, 7):
            tva = va + 4 + (imms << 2)
            mn, op_s = ("blez" if op == 6 else "bgtz"), f"{REGS[rs]}, 0x{tva:x}"
        elif op == 9:
            mn, op_s = "addiu", f"{REGS[rt]}, {REGS[rs]}, {imms}"
        elif op == 10:
            mn, op_s = "slti", f"{REGS[rt]}, {REGS[rs]}, {imms}"
        elif op == 11:
            mn, op_s = "sltiu", f"{REGS[rt]}, {REGS[rs]}, {imms}"
        elif op in (12, 13, 14):
            mn = {12: "andi", 13: "ori", 14: "xori"}[op]
            op_s = f"{REGS[rt]}, {REGS[rs]}, 0x{imm:x}"
        elif op == 15:
            mn, op_s = "lui", f"{REGS[rt]}, 0x{imm:x}"
        elif op in (32, 33, 35, 36, 37, 40, 41, 43):
            mn = {32: "lb", 33: "lh", 35: "lw", 36: "lbu", 37: "lhu", 40: "sb", 41: "sh", 43: "sw"}[op]
            op_s = f"{REGS[rt]}, {imms}({REGS[rs]})"
        else:
            mn, op_s = ".word", f"0x{w:08x}"
        out.append((va, w, mn, op_s))
    return out


def peek_str(d, v2o, va):
    fo = v2o(va)
    if fo is None or fo >= len(d):
        return None
    end = d.find(b"\0", fo, min(len(d), fo + 96))
    if end == -1 or end == fo:
        return None
    raw = d[fo:end]
    if all(32 <= b < 127 or b in (9, 10, 13) for b in raw):
        return repr(raw.decode("ascii"))
    return None


def main():
    if len(sys.argv) < 2:
        sys.exit("Usage: mdis.py <elf> [vaddr size name] ...")
    path = sys.argv[1]
    d, be, v2o, syms, symmap, got = read_elf(path)
    if len(sys.argv) == 2:
        for v, nm in sorted(symmap.items()):
            print(f"  {v:08x}  {nm}")
        return

    e = ">" if be else "<"
    args = sys.argv[2:]
    for j in range(0, len(args), 3):
        va = int(args[j], 16)
        sz = int(args[j + 1], 16)
        name = args[j + 2]
        off = v2o(va)
        code = d[off:off + sz]
        print(f"\n===== {name} @0x{va:x} (size 0x{sz:x}, foff 0x{off:x}, capstone={HAS_CAPSTONE}) =====")
        if HAS_CAPSTONE:
            md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | (CS_MODE_BIG_ENDIAN if be else CS_MODE_LITTLE_ENDIAN))
            ins_list = [(ins.address, struct.unpack_from(e + "I", code, ins.address - va)[0], ins.mnemonic, ins.op_str)
                        for ins in md.disasm(code, va)]
        else:
            ins_list = decode_mips_fallback(code, va, be)

        reg_base = {}
        for addr, w, mn, op_str in ins_list:
            ann = []
            op = w >> 26
            rs, rt = (w >> 21) & 31, (w >> 16) & 31
            imm = w & 0xffff
            imms = imm - 0x10000 if imm >= 0x8000 else imm

            if op == 15:  # lui
                reg_base[rt] = imm << 16
            elif op == 35 and rs == 28 and imms in got:  # lw rt, off($gp)
                gval, gnm = got[imms]
                if gnm:
                    ann.append(f"GOT:{gnm}")
                    reg_base.pop(rt, None)
                else:
                    reg_base[rt] = gval
                    ann.append(f"GOT_LOCAL:0x{gval:x}")
            elif op == 9 and rs in reg_base:  # addiu rt, rs, imms
                target = (reg_base[rs] + imms) & 0xffffffff
                if target in symmap:
                    ann.append(f"-> {symmap[target]}")
                else:
                    s = peek_str(d, v2o, target)
                    if s:
                        ann.append(f"str={s}")
                    else:
                        ann.append(f"=0x{target:x}")
            elif op == 13 and rs in reg_base:  # ori rt, rs, imm
                val = reg_base[rs] | imm
                ann.append(f"=0x{val:x} ({val})")

            for tok in op_str.replace(",", " ").split():
                if tok.startswith("0x"):
                    try:
                        tva = int(tok, 16)
                        if tva in symmap:
                            ann.append(f"-> {symmap[tva]}")
                    except ValueError:
                        pass

            suffix = f"   ; {' | '.join(ann)}" if ann else ""
            print(f"  {addr:08x}: {mn:<8} {op_str}{suffix}")


if __name__ == "__main__":
    main()
