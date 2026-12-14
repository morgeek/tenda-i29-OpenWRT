#!/usr/bin/env python3
"""Unicorn emulation of the i29 U-Boot (uboot_main.bin @0xa0400000) - T21.
Usage: emu_uboot.py <uboot_main.bin (LZMA-decompressed mtd1@0x6040)> <syms.json (from .dynsym)>
No Tenda bytes are embedded: both inputs come from the maintainer's own read-only dump, kept outside Git.
syms.json maps name -> [addr, size, info], extracted from the image's .dynsym. Needs `pip install unicorn`.
Test A: autoboot_command with bootdelay=5, no key -> is net_loop(0xe) reached, after how long?
Test B: upgrade_request with the exact probe frame -> state, ACK frame, then timeouts with no
        data -> 'Upgrade overtime', and check that do_flash/upgrade_flashing/run_command are never hit.
"""
import struct, sys, json
from unicorn import *
from unicorn.mips_const import *

D = open(sys.argv[1], 'rb').read()
SY = json.load(open(sys.argv[2]))
A = lambda n: SY[n][0]
BASE = 0xa0400000
RET = 0xa0700000
STOP = []

def phys(a): return a & 0x1fffffff

class Emu:
    def __init__(s):
        u = s.u = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 + UC_MODE_BIG_ENDIAN)
        u.mem_map(0x00000000, 0x01000000)          # 16 MiB phys: image, bss, stack, buffers
        u.mem_map(0x16c00000, 0x00100000)          # GPIO/LED MMIO (0xb6c0xxxx)
        u.mem_write(phys(BASE), D)
        u.mem_write(phys(0xa043cb70), b'\0' * (0xa0442000 - 0xa043cb70))   # .bss (overlays .rel.dyn/.dynsym at runtime)
        s.now = 0; s.log = []; s.calls = []; s.tx = []
        s.stubs = {}
        u.hook_add(UC_HOOK_CODE, s._code, begin=BASE, end=0xa0710000)
    def rd(s, a, n): return bytes(s.u.mem_read(phys(a), n))
    def wr(s, a, b): s.u.mem_write(phys(a), b)
    def w32(s, a, v): s.wr(a, struct.pack('>I', v & 0xffffffff))
    def r32(s, a): return struct.unpack('>I', s.rd(a, 4))[0]
    def cstr(s, a): return s.rd(a, 200).split(b'\0')[0].decode('latin1')
    def stub(s, name_or_addr, fn):
        a = A(name_or_addr) if isinstance(name_or_addr, str) else name_or_addr
        s.stubs[a] = (name_or_addr, fn)
    def _code(s, u, addr, size, _):
        if addr == RET:
            u.emu_stop(); return
        if addr in s.stubs:
            name, fn = s.stubs[addr]
            args = [u.reg_read(r) for r in (UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3)]
            s.calls.append((s.now, name, args))
            rv = fn(s, args)
            if rv == 'STOP':
                STOP.append(name); u.emu_stop(); return
            u.reg_write(UC_MIPS_REG_V0, (rv or 0) & 0xffffffff)
            u.reg_write(UC_MIPS_REG_PC, u.reg_read(UC_MIPS_REG_RA))
    def fmt(s, f, args):
        out, ai, i = '', 0, 0
        while i < len(f):
            c = f[i]
            if c == '%' and i + 1 < len(f):
                j = i + 1
                while f[j] in '0123456789l-.': j += 1
                t = f[j]; v = args[ai] if ai < len(args) else 0; ai += 1
                out += {'s': lambda: s.cstr(v), 'd': lambda: str(v - (1 << 32) if v & 0x80000000 else v),
                        'u': lambda: str(v), 'x': lambda: '%x' % v, 'c': lambda: chr(v & 0xff)}.get(t, lambda: '%' + t)()
                i = j + 1
            else:
                out += c; i += 1
        return out
    def call(s, fn, args=(), max_insn=20_000_000):
        u = s.u
        a = A(fn) if isinstance(fn, str) else fn
        for r, v in zip((UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3), list(args) + [0] * 4):
            u.reg_write(r, v)
        u.reg_write(UC_MIPS_REG_SP, 0xa0f00000)
        u.reg_write(UC_MIPS_REG_RA, RET)
        u.reg_write(UC_MIPS_REG_T9, a)
        u.reg_write(UC_MIPS_REG_K0, 0xa0e00000)    # gd
        u.emu_start(a, 0, count=max_insn)
        return u.reg_read(UC_MIPS_REG_V0)

def common_stubs(e):
    def get_timer(e, a): e.now += 10; return (e.now - a[0]) & 0xffffffff
    def printf(e, a):
        e.log.append('%7d ms  %s' % (e.now, e.fmt(e.cstr(a[0]), a[1:] + [0, 0, 0]).rstrip('\n'))); return 0
    def puts(e, a): e.log.append('%7d ms  %s' % (e.now, e.cstr(a[0]).strip('\n'))); return 0
    e.stub('get_timer', get_timer)
    e.stub('udelay', lambda e, a: setattr(e, 'now', e.now + a[0] // 1000))
    e.stub('mdelay', lambda e, a: setattr(e, 'now', e.now + a[0]))
    e.stub('printf', printf); e.stub('puts', puts)
    e.stub('putc', lambda e, a: None)
    e.stub('tstc', lambda e, a: 0)
    e.stub('ctrlc', lambda e, a: 0)
    e.stub('eth_halt', lambda e, a: 0)
    e.stub('eth_rx', lambda e, a: 0)
    def eth_send(e, a):
        e.tx.append((e.now, e.rd(a[0], a[1]))); return 0
    e.stub('eth_send', eth_send)
    for n in ('run_command', 'run_command_list', 'do_flash', 'upgrade_flashing', 'upgrade_led_on', 'upgrade_led_blink', 'do_reset'):
        e.stub(n, (lambda nn: lambda e, a: (e.log.append('%7d ms  >>> %s(%s)' % (e.now, nn, e.cstr(a[0]) if nn.startswith('run_command') else ', '.join(hex(x) for x in a))), 'STOP')[1])(n))

def test_a():
    e = Emu(); common_stubs(e)
    e.w32(0xa043d440, 5)                               # stored_bootdelay = 5 (bootdelay_process)
    def net_loop(e, a):
        e.log.append('%7d ms  >>> net_loop(proto=0x%x)  [proto 0xe = Tenda upgrade listener]' % (e.now, a[0])); return 0xffffffff
    e.stub('net_loop', net_loop)
    e.stub('upgrade_disable', lambda e, a: e.log.append('%7d ms  >>> upgrade_disable()' % e.now))
    e.wr(0xa0d00000, b'run flash_flash\0')
    e.call('autoboot_command', (0xa0d00000,))
    return e

ROUTER = bytes.fromhex('020000000001'); PC = bytes.fromhex('020000000002')   # placeholders
def probe_frame(dst):
    p = bytearray(46); p[0:14] = b'TENDA_UPGRADE\0'
    struct.pack_into('>H', p, 0x22, 1); struct.pack_into('>H', p, 0x26, 0)
    return dst + PC + b'\x51\x51' + bytes(p)

def test_b(dst):
    e = Emu(); common_stubs(e)
    e.wr(A('net_ethaddr'), ROUTER)
    e.w32(A('net_tx_packet'), 0xa0c00000)
    e.wr(0xa0c10000, probe_frame(dst))
    st0 = e.r32(0xa0440870)
    e.call('upgrade_request', (0xa0c10000,))
    return e, st0, e.r32(0xa0440870)

if __name__ == '__main__':
    out = []
    e = test_a()
    out.append('### Test A: autoboot_command, bootdelay=5, no key pressed')
    out += e.log
    out.append('stopped at: %s' % STOP[-1:])
    for label, dst in (('unicast to router MAC', ROUTER), ('broadcast', b'\xff' * 6)):
        STOP.clear()
        e, s0, s1 = test_b(dst)
        out.append('')
        out.append('### Test B (%s): upgrade_request(probe frame)' % label)
        out.append('state before=%d after=%d' % (s0, s1))
        for t, f in e.tx:
            out.append('%7d ms  TX len=%d dst=%s src=%s et=%s type@+0x22=0x%02x hex=%s' % (
                t, len(f), f[0:6].hex(':'), f[6:12].hex(':'), f[12:14].hex(), struct.unpack_from('>H', f, 14 + 0x22)[0], f.hex()))
        out += e.log[:12] + (['   ...'] if len(e.log) > 20 else []) + e.log[-8:]
        names = sorted(set(c[1] for c in e.calls))
        out.append('stubs hit: %s' % names)
        out.append('stopped at: %s' % STOP)
        bad = [n for n in ('do_flash', 'upgrade_flashing', 'run_command', 'run_command_list') if n in names]
        out.append('flash-path functions hit: %s' % (bad or 'NONE'))
    print('\n'.join(out))
