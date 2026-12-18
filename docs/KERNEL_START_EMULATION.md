# The first steps of Linux 6.12, emulated from U-Boot's jump (K1, K2)

State: 2026-12-18. Tasks K1 and K2 of [`FIRST_BOOT_ODDS_6.12.md`](FIRST_BOOT_ODDS_6.12.md). **Proven in an emulator only:
nothing of Linux 6.12 has run on the i29.** K2 is read in Tenda's U-Boot (`dumps/2026-12-14/uboot_full.dis`), in Tenda's
4.9 kernel (factory image, read on the PC, nothing copied into Git) and in the port's 6.12 source.

## What it is

[`tools/emu_kernel_start.py`](../tools/emu_kernel_start.py) takes the RAM test image and the `System.map` of the same
build. It does the following:

- It unpacks the kernel where U-Boot puts it.
- It sets the registers and the CP0 state that U-Boot's `bootm` leaves (table below).
- It runs the kernel on Unicorn's MIPS P5600 model, the one MIPS32 model of Unicorn with EVA, with these parts of the
  i29 modelled:
  - the serial port;
  - the Coherence Manager, the CPC and the GIC;
  - the clock unit and the chip id.
- It answers the CP0 registers and MT instructions in which the interAptiv differs from the P5600.

The run stops at `calibrate_delay`, where timer interrupts are needed. The Research CI runs it on every build, after the
RAM test of the real U-Boot (step "the RAM test image runs from U-Boot's jump to calibrate_delay").

```sh
pip install unicorn==2.1.4          # or 2.0.1.post1 with "setuptools<70"
python3 tools/emu_kernel_start.py openwrt-lantiq-xrx500-tenda_i29-initramfs-kernel.bin System.map [--log first-access.txt]
```

`--log` writes the first access to each device register, in order.

## Result (local build of 2026-12-18; CI from this commit on)

PASS with Unicorn 2.0.1 and 2.1.4, in about 45 s. The kernel gets through these steps:

- the entry code and the EVA set-up;
- `start_kernel`, then in `setup_arch`: the CPU probe, the CM, CPC and CPS probes, the early console, the device tree
  and the memory map;
- the caches, the paging set-up, the traps, the GIC, `time_init` and `console_init`;
- `calibrate_delay`, where it stops.

The serial port prints 53 lines. The ones worth comparing with Tenda's 4.9 log:

```
Linux version 6.12.112 (...) #0 SMP ...
GRX500 EVA: SegCtl0=002d0a0a SegCtl1=040d020a SegCtl2=0038004d
SoC: GRX500 rev 1.2
GRX500 SMP: selected CPS (VSMP fallback disabled)
CPU0 revision is: 0001a120 (MIPS interAptiv (multi))
MIPS: machine is Tenda i29 V1.0
VPE topology {2,2} total 4
Failed to allocate CPS vectors
Primary data cache 32kB, 4-way, PIPT, no aliases, linesize 32 bytes
MIPS secondary cache 256kB, 8-way, linesize 32 bytes.
Kernel command line: console=ttyLTQ0,115200 ethaddr=02:00:00:00:00:01 mem=128M@512M panic=3
ebase(0x22688000) should better be in KSeg0
GRX500 CM2 REG0 configured for SSX7 IOCU2: base=0xa0000000 mask=0xf8000003
CPU Clock: 800MHz
clocksource: MIPS: mask: 0xffffffff ...
sched_clock: 32 bits at 100 Hz, resolution 10000000ns, ...
```

The checks, each with its failure case:

| Check | Fails when |
|---|---|
| `Linux version 6.12` on the serial port | the kernel dies before its console |
| SegCtl0-2 equal to the values of Tenda's 4.9 kernel | a change of the EVA layout. A mutant with SegCtl1 changed was caught: exit 1 |
| CM, CPC and CPS probes return 0 | the CM is not found. Before the CM was modelled, the run stopped at `panic: GRX500 SMP: CPS test requires CM`, with no console output: exactly the silent death K1 looks for |
| `VPE topology {2,2} total 4`, as on Tenda's kernel | — |
| The CPU timer is accepted as the first clock event (`r4k_clockevent_init` returns 0) | — |
| Stops at `calibrate_delay` | a panic, an exception, an address with no model, or a fault of the emulator itself |

## K2: the state U-Boot leaves, and what each kernel does with it

| Register | U-Boot leaves (where read) | Tenda's 4.9 kernel | Linux 6.12 (port) |
|---|---|---|---|
| `SegCtl0-2` (EVA) | not written: the reset layout | `0x00280a0a`, `0x0408020a`, `0x00380048`, with K0 inserted, in `kernel_entry` | **the same values**, same place (`kernel-entry-init.h`) |
| `Config5.K` | cleared (`& 0x2fffffff`, start code) | set | set |
| `Config.K0` | 5, cacheable coherent (`change_k0_cca`) | copied into SegCtl | copied into SegCtl |
| `CMGCRBase` | not written. U-Boot uses the CM at `0xb2300000`, so the reset value is `0x12300000` | read | read |
| GCR GIC base `0x80` | `0x12320001` (`0xa0400dd4`) | read | read, printed by `prom_init` |
| GCR CPC base `0x88` | `0x12310001` (`init_cpc`) | read | read, printed |
| GCR custom base `0x60` | `0x123f0001` (`init_cm`) | | not used before `calibrate_delay` |
| GCR regions 0-5 | `0xffff0000` base and mask (`init_cm`) | | the same values, then region 0 for IOCU2 at `0xa0000000` (`grx500` `prom.c`) |
| `Cause` | `IV` set (start code) | | |
| `EBase` | `0xa0001000` (start code) | its own vectors | its own: `0x22688000` |
| `a0`-`a3` | argc, argv (in U-Boot's heap, `malloc(256 KiB)` of `board_init_f`), env, 0; `a0=-2` only with a separate device tree, never in our commands | | `prom_init_cmdline` reads `a0`/`a1` |
| Kernel entry | `jalr t9` at the uImage entry `0xa0020000` (uncached) | `j kernel_entry` | `j kernel_entry` |

Two things deserve a word:

- **Low I/O after the EVA set-up.** SegCtl1 maps `0xa0000000..` to physical `0x20000000..`. Both kernels then reach the
  UART at `0xb6600000` and the CM at `0xb2300000`, that is physical `0x36600000` and `0x32300000`. Tenda's kernel works
  that way, so the chip answers the low I/O there too; the emulator models it so.
- **The other processors.** `init_cpc` and a routine that powers core 1 up (CPC "other" command 3) are in U-Boot. Whether
  it runs before the kernel is not established by reading; the port expects core 1 waiting in the vendor mailbox
  (`vmb-mailbox@20000000`, reserved in the device tree).

## What the model answers in place of the chip

Each value is in the code with its source. All but three come from U-Boot's code or Tenda's log:

- `GCR_REV`, CM2: assumed for an interAptiv.
- `GIC_SH_CONFIG`, 256 sources: assumed.
- `Config5` without MAAR: assumed.

The first evening checks most of them without any extra command, because 6.12 prints them:

- the `GRX500 EVA` line gives `Config0`, `Config5` and `SegCtl`;
- the `GRX500 SMP` line gives the CM, GIC and CPC state;
- `LTQ_MPS_CHIPID` gives the chip id.

The device registers read before `calibrate_delay` that the model does not know are answered 0, and listed by every run:

- the upper halves of 64-bit GCR registers;
- the L2-sync region;
- the GIC polarity and trigger registers;
- `0x16f00060`, `0x16200120` and `0x162000c4`.

Not modelled:

- what comes after `calibrate_delay`;
- the other three processors;
- the caches;
- exceptions and interrupts. Unicorn catches them instead of the kernel.

Unicorn maps the addresses below `0x80000000` one to one and does not apply SegCtl2 there. The emulator therefore puts
the RAM at `0x60000000` too. That is the same bytes the real layout reaches (physical `0x20000000`), but it is not a
proof of SegCtl2: only the comparison with Tenda's values covers it.

## What it means for the first evening

1. **The EVA set-up is Tenda's.** A kernel that dies at its first instructions because of the segment layout is unlikely.
   What is left in that class: the real values that the model assumes.
2. **Expected lines that look like errors:**
   - `Failed to allocate CPS vectors`. Linux sees no RAM below 512 MiB on the i29. The port goes around it on the GRX500
     (`smp-cps.c`: no `core_entry` needed; core 1 is started through the vendor mailbox).
   - `ebase(0x22688000) should better be in KSeg0`. Under EVA, `EBase` (`0xa2688000`) reaches that address through
     SegCtl1, as on Tenda's kernel.
3. **The first timer is not Tenda's.** Tenda's kernel starts its GPTC timer before `Calibrating delay loop`. Linux 6.12
   registers the GPTC later (`arch_initcall`); until then it counts on the CPU timer, whose interrupt goes through the
   GIC. If that interrupt does not arrive, the console stops right after `sched_clock: 32 bits at 100 Hz` (`Calibrating delay
   loop...` has no line end until the calibration ends, and 6.12 holds an unfinished line back). The emulator reaches exactly this point and cannot
   go further: this is the first thing the board itself will decide. The symptom is in the table of
   [`UART_RAM_BOOT.md`](UART_RAM_BOOT.md).

## Next

- A variant image to have ready if the console stops after `sched_clock`. It would get past the calibration with Tenda's
  measured value `lpj=2658304`, so the GPTC timer can take over at `arch_initcall`. It needs one of two things:
  - an emulator that delivers interrupts (QEMU with a model of this board, not Unicorn);
  - or at least a run through `calibrate_delay` with `lpj`.

  Neither is done: the line is not in the try ladder yet.
- Run it also on the flash kernel (`*tenda_i29-kernel.bin`) once the command line U-Boot builds for `flash_flash` is
  taken from U-Boot's environment.
