# The first steps of Linux 6.12, emulated from U-Boot's jump (K1, K2), DMA and command line (N3, K4)

State: 2026-12-18. Tasks K1 and K2 of [`FIRST_BOOT_ODDS_6.12.md`](../history/FIRST_BOOT_ODDS_6.12.md). **Proven in an emulator only** (on 2026-12-18,
before the first start on the i29 of 2026-12-20, recorded in [HW_FINDINGS §16](HW_FINDINGS_2026-12-20.md)). The emulator stays the check of each new image in CI. K2 is read in Tenda's U-Boot (`uboot_full.dis`, no longer in the tree: `python3 tools/uboot_dump.py`), in Tenda's
4.9 kernel (factory image, read on the PC, nothing copied into Git) and in the port's 6.12 source.

## What it is

[`tools/emu_kernel_start.py`](../../tools/emu_kernel_start.py) takes the RAM test image and the `System.map` of the same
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
| The lines marked "yes" in the console table of [`UART_RAM_BOOT.md`](../guides/UART_RAM_BOOT.md#the-console-line-by-line), in order (S2) | a change of the start, or a table that no longer matches the kernel |
| SegCtl0-2 equal to the values of Tenda's 4.9 kernel | a change of the EVA layout. A mutant with SegCtl1 changed was caught: exit 1 |
| CM, CPC and CPS probes return 0 | the CM is not found. Before the CM was modelled, the run stopped at `panic: GRX500 SMP: CPS test requires CM`, with no console output: exactly the silent death K1 looks for |
| `VPE topology {2,2} total 4`, as on Tenda's kernel | — |
| The CPU timer is accepted as the first clock event (`r4k_clockevent_init` returns 0) | — |
| The CPU timer's interrupt is mapped to a pin and unmasked in the GIC before `calibrate_delay` | the hang the FRITZ!Box port fixed (below). A mutant without the unmask write was caught: exit 1 |
| No block is reached while the kernel has switched its clock off (CGU gates modelled, all on at the start) | before patch 996: the early console wrote to the UART just after `time_init` switched its clock off |
| Stops at `calibrate_delay` | a panic, an exception, an address with no model, or a fault of the emulator itself |
| DMA treated as not coherent with the caches (`setcoherentio` never runs, so `dma_default_coherent` stays 0) | a `coherentio` word on the command line, or a configuration that makes DMA coherent by default |
| `arch_dma_set_uncached` (run in the emulator after the stop) gives `0xa2000000` for a buffer at `0x62000000`; through SegCtl1 that is physical `0x22000000`, the same memory | the uncached alias of DMA rings points elsewhere under EVA |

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

Each value is in the code with its source: U-Boot's code, Tenda's log, or **test 7, read on the i29 on 2026-12-18**
([results](../history/NO_UART_RESULTS_2026-12-18.md)): `GCR_CONFIG` `0x00080201` (2 cores, **2 IOCUs**, 8 regions; the model had
1 IOCU), `GCR_REV` CM2, `GIC_SH_CONFIG` (256 sources, 4 VPEs), `GIC_VL_CTL` (the CPU timer is routable), the chip id
`0x20020713`, and U-Boot's bases. The emulated start passes with these values, which the CI also passes with `--ids`.
Still assumed: `Config5` without MAAR.

Test 7 of [`NO_UART_TESTS.md`](../history/NO_UART_TESTS.md) (`tools/hwtest/soc_ids.sh`) reads the real ones on Tenda's system,
without the serial console; `--ids` then puts them in the model and prints those that differ.
The first evening also checks most of them without any extra command, because 6.12 prints them:

- the `GRX500 EVA` line gives the three `SegCtl`;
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
3. **The first timer is not Tenda's, but it is the one the other ports start with on a real GRX350.** Tenda's kernel
   starts its GPTC timer before `Calibrating delay loop`. Linux 6.12 registers the GPTC later (`arch_initcall`); until
   then it counts on the CPU timer, whose interrupt goes through the GIC. This is not a risk of our own making:
   - the port's own timer driver says so ("R4K boots the machine"), and reports counter jumps seen on hardware;
   - the FRITZ!Box port, at work on a GRX350, starts with the same CPU timer through the GIC. Its fix `e7ea0d988`
     ("irqchip/mips-gic: Fix local timer/perfctr/fdc on single-cluster systems") repairs a hang in `calibrate_delay`
     caused by a Linux change (`d1cb143`) that left that interrupt masked. Our kernel does not have that change (the
     guards are absent from `irq-mips-gic.c`, which is the same file in 6.12.112 and 6.12.122), and the emulator checks
     that the interrupt is mapped and unmasked: it refuses 6.12.122 with that change put in on purpose (T184).

   So moving the GPTC earlier, as first proposed, was **not done**: it would have taken our kernel away from what runs on
   hardware. If the console still stops right after `sched_clock: 32 bits at 100 Hz` (`Calibrating delay loop...` has no
   line end until the calibration ends, and 6.12 holds an unfinished line back), the interrupt does not reach the
   processor. The symptom is in the table of [`UART_RAM_BOOT.md`](../guides/UART_RAM_BOOT.md).

## DMA and the caches (N3), and Tenda's command line (K4)

Tenda's 4.9 kernel prints `Coherence Manager IOCU detected` and `Hardware DMA cache coherency disabled`: the devices do
not see the processor's caches, and the drivers write back and invalidate around each transfer. Linux 6.12 does the same:

| | Tenda 4.9 | Linux 6.12 (port) |
|---|---|---|
| DMA and caches | not coherent, by the word `nocoherentio` built into its kernel | not coherent: `CONFIG_DMA_NONCOHERENT=y`, no `dma-coherent` in the device tree, `dma_default_coherent` stays 0 (checked by the emulator) |
| Cache attribute of the kernel's memory | 5, coherent between the processors (U-Boot's K0, copied into SegCtl) | the same |
| Uncached memory for DMA rings | | `__pa - PHYS_OFFSET + 0xa0000000` (the port's EVA fix): reaches the right memory (checked by the emulator) |
| CM region 0 | routes `0xa0000000..0xa7ffffff` (MPE, ToE, MCPY) to IOCU2 | the same, in `arch_init_irq` (an address route for the processor, not DMA coherence) |
| Ethernet datapath | | buffer pools mapped both ways for good; receive: `sync_for_cpu` before reading the frame, `sync_for_device` to the end of the 2 KiB frame before giving it back; send: `sync_for_device` of the 2 KiB frame. Right for a non-coherent DMA (read in `grx500-datapath.c`) |

So no difference to fix. One point to remember: the interAptiv has no MAAR (assumed), so 6.12 does no invalidate
after a transfer, only before. That is right as long as nothing reads a buffer while the device owns it, which the
datapath respects.

Tenda's command line, word by word (U-Boot's part is in [`research/kernel-6.12/README.md`](../../research/kernel-6.12/README.md#boot-command-line-what-u-boot-really-passes)):

| Word | Comes from | What 6.12 does with it |
|---|---|---|
| `earlycon=lantiq,0x16600000` | built into Tenda's kernel | not given to 6.12; its own early console (`prom_putchar`) prints from `setup_arch`, seen in the emulator. Ladder line if needed |
| `nr_cpus=4`, `maxcpus=4` | built in; U-Boot | `NR_CPUS=4` already |
| `nocoherentio` | built in | not given; 6.12's default is the same |
| `clk_ignore_unused` | built in | not given; 6.12 has no common clock framework here, so it never switches unused clocks off |
| `pci=pcie_bus_perf` | U-Boot (`addmisc`), so only when started from flash | absent from the RAM test's `bootargs`: PCIe payload sizes may differ between the RAM test and the flash start. The W5 comparison prints them |
| `root=`, `init=`, `mtdparts=` | U-Boot | ignored by the RAM image; for the flash start see the README above |

## Clock gates (K3), the right switch's pins (N1), the PHY firmware (N6)

**Clock gates.** Neither U-Boot nor its first stage switches any gate on but the flash's SPI (bit 8,
`spi_gpio_init`), yet U-Boot uses the switch: the gates are on when the kernel starts. Confirmed on the i29 (test 1,
2026-12-18): under Tenda's kernel every gate is on (`0x1ef27fe4`, `0x02020002`), even those no 4.9 driver uses.
Tenda's kernel never switches one off (`clk_ignore_unused`). The port's `ltq_soc_init`, in `time_init`, switches off
every gate it registers as switchable; a driver switches its own back on when it binds:

| Gate (bit) | Block | Tenda (`clk_summary`) | 6.12 on the i29 |
|---|---|---|---|
| ASC0 (17) | **the console UART** | on (`gate_urt`, 2 users) | **was switched off at `time_init` while the early console still writes to it, until the serial driver binds**. Now never switched: patch [`996`](../../research/kernel-6.12/soc/996-i29-grx500-console-clock.patch), as Tenda and as upstream Lantiq code. The AX50 port runs with the same code, so the chip may not stop the UART for it; not worth the bet |
| SPI0 (8) | flash | on | off, then on by `spi-lantiq-ssc` (`devm_clk_get_enabled`) before any access |
| GPTC0, GPTC1 (12, 13) | timers | on | off, then on by `grx500/timer.c` |
| TOE (22), MPE (23) | DMA3, MPE | on, off | off, then on by `grx500/dma.c` and `grx500-umt.c` |
| DMA0 (5), SSO (11), EIP97 (20) | DMA of the slow bus, LED shift register, crypto | on | off for good: no node in the i29's device tree uses them. The two LEDs are on GPIO pins, not on the SSO: both work on 6.12 (HW_FINDINGS §18) |
| VCODEC, I2C, USB0/1, SPI1, GPTC2, TDM | | off | off |
| switches, CBM, EBU, PCIe 0-2 | | on (PCIe, switch) | never switched, as U-Boot leaves them |

**The right switch's pins (N1).** Tenda's kernel gives pins 32 and 33 to the right switch's management bus (`mdio_r`).
U-Boot sets pins 42 and 43 only (`config_mdio_gpio`), its first stage none: under 6.12, which has no pin driver here,
32 and 33 keep their power-on function. Whether LAN0's PHY (right switch, address 1, inside the chip) needs them is not
decided by reading. **Answered on the i29 on 2026-12-20: it does not need them.** `lan0` links at 1 Gb/s on 6.12 without this setting (HW_FINDINGS §18).

**The PHY firmware (N6).** `mdio-grx500` asks for `lantiq/phy11g_ip_BE.bin` (65,536 bytes, checked by the driver). In the
RAM and main images it is a module loaded by the programs (`/etc/modules.d/40-grx500-switch`), after the file is
there; in the rescue system it is built in, and 6.12's firmware loader waits for the initramfs (`wait_for_initramfs`).
The file is in all three, 65,536 bytes. Nothing to change.

## Next (written before the first start; overtaken since 2026-12-20, the i29 goes past this point)

- If the console stops after `sched_clock`, a ladder line could skip the calibration with Tenda's measured value
  `lpj=2658304`, so that the GPTC timer takes over at `arch_initcall`. Lower priority now (point 3). Not tried: it
  needs an emulator that delivers interrupts (QEMU with a model of this board), so it is not in the ladder.
- Run it also on the flash kernel (`*tenda_i29-kernel.bin`) once the command line U-Boot builds for `flash_flash` is
  taken from U-Boot's environment.
