# Out-of-tree kernel modules for the stock i29 kernel — `i29_hello`

Proof that our own code can run inside the **stock** Tenda i29 kernel (Linux `4.9.206`, Intel UGW,
`OpenWrt GCC 8.3.0 v19.07.1_intel`), without touching flash: the module is copied to `/tmp` (RAM)
and loaded with `insmod`; a reboot leaves no trace.

## Why it can work (read-only facts, 2026-12-15)

- `/proc/sys/kernel/modules_disabled = 0`, `tainted = 0`.
- Stock modules carry **no `vermagic`** and no `srcversion` (OpenWrt `CONFIG_MODULE_STRIPPED`), no
  `__versions` section and no `__crc_` symbols (no `MODVERSIONS`), no signature.
- Stock module format (5 modules checked: `xt_comment`, `em_u32`, `ebt_pkttype`, `ppa_api`,
  `mtlk`): ELF32 BE `ET_REL`, `e_flags 0x70001001` (mips32r2, o32, noreorder, non-PIC), REL
  relocations, `.gnu.linkonce.this_module` = **0x180 bytes, align 32, name @0x0c,
  `init_module` @0xd4, `cleanup_module` @0x15c** (`R_MIPS_32`).
- The kernel runs at `0x600xxxxx`, modules at `0x62…–0x64…`.

So the only thing that has to match is the layout of `struct module`. `build.sh` reproduces it
from vanilla `v4.9.206` + OpenWrt 18.06 `hack-4.9` patches `202`/`204` + a Malta-based config
(32-byte L1 lines, SMP, `MODULE_UNLOAD`, `KALLSYMS`, `TRACEPOINTS`+`JUMP_LABEL` for the 16 bytes
between `init` and `exit`), and `check_layout.py` refuses any `.ko` whose layout differs.
Which stock options produce those 16 bytes is unknown; for a module the bytes are zero either way
(the kernel fills them while loading).

The module is built with `-fno-stack-protector` (stock modules import `__stack_chk_guard`, which
is not needed here) and long calls (`jalr`), which work wherever the module is mapped.

## Build

```sh
sudo apt-get install gcc-mips-linux-gnu bc flex bison   # Ubuntu 24.04: gcc 12
sh src/kmod/i29_hello/build.sh /tmp/kw                  # → src/kmod/i29_hello/i29_hello.ko
```

Reference build (2026-12-15): `i29_hello.ko`, 1,744 bytes,
SHA-256 `51f14481a58eaa700f8282bd826023030eaef2afee26184a4e34d485f60c5ee9` (byte-identical
across two clean builds). `.ko` files are not committed.

## Hardware result — 2026-12-15 01:42 (Paris) ✔

Loaded on the i29 V1.0 with the maintainer's go-ahead, from `/tmp` only:

```
sha256 51f14481…5ee9 /tmp/i29_hello.ko   tainted=0   up 2:58
insmod rc=0
i29_hello 560 0 - Live 0x61e31000        (.init.text @0x61f04000, this_module @0x61e31080)
/sys/module/i29_hello/taint: []          tainted=0
[10686.786478] i29_hello: loaded, our code runs in kernel 4.9.206
rmmod rc=0
[10693.288030] i29_hello: unloaded
tainted=0, up 2:58 (no reboot), /tmp/i29_hello.ko removed, nothing written to flash
```

The stock kernel accepts our modules as if they were its own (no taint flag): the
`struct module` layout above is confirmed on hardware, and arbitrary kernel code can be run
from RAM on the stock 4.9.206 without touching flash.

## Test procedure (RAM only, needs the maintainer's go-ahead)

```sh
scp i29_hello.ko i29:/tmp/                  # RAM
ssh i29 'cat /proc/sys/kernel/panic_on_oops; sha256sum /tmp/i29_hello.ko'
ssh i29 'insmod /tmp/i29_hello.ko && grep i29_hello /proc/modules; dmesg | grep i29_hello'
ssh i29 'rmmod i29_hello; dmesg | grep i29_hello; cat /proc/sys/kernel/tainted; rm /tmp/i29_hello.ko'
```

Worst case if the layout were wrong: an oops in `insmod`; the router has `panic_on_oops=1`
and `panic=3`, so it would reboot by itself after 3 s; nothing is written to flash, a power-cycle restores the stock state.
