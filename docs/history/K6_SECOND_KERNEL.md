# K6: a second kernel, ready to try from RAM

> **Archived on 2026-12-25.** Nothing here is a task or a state. Kept ready, built by hand, out of the CI.

Task K6 of [`FIRST_BOOT_ODDS_6.12.md`](FIRST_BOOT_ODDS_6.12.md), 2026-12-19, by the lead. **Nothing of it has run on the i29, and it was not needed:** our 6.12 kernel started on 2026-12-20. Kept ready; not in the CI since 2026-12-21 (maintainer), build it with `k6/build.sh` if ever needed.
Proven in emulators only: the real U-Boot, then the kernel's first instructions to `calibrate_delay`.

## What it is for

If our 6.12 image (and its debug image, and the ladder of [`UART_RAM_BOOT.md`](../guides/UART_RAM_BOOT.md#if-it-does-not-reach-a-shell-learn-the-most-from-each-try))
never gets past `Starting kernel` on the first serial evening, a second kernel written by someone else for the same chip
says in two minutes whether the fault is in our port or in what both assume. Without it, that question takes weeks.

## What it is

| | |
|---|---|
| Kernel | [`grische/linux`, `intel-mips-xrx500-v6.18`](https://github.com/grische/linux/tree/intel-mips-xrx500-v6.18) at `821da2d9f` (Linux 6.18.64), which its author runs on a FRITZ!Box 7560 (GRX350, as the i29). Written apart from our port ([`PORT_COMPARISON_6.18.md`](PORT_COMPARISON_6.18.md)) |
| Device tree | [`research/kernel-6.12/k6/tenda_i29.dts`](../../research/kernel-6.12/k6/tenda_i29.dts): the i29's, in that port's names. Console, the two LEDs, the reset button, LAN1 |
| Configuration | the port's `grx500_defconfig` plus [`config-k6`](../../research/kernel-6.12/k6/config-k6) |
| Programs | those of our rescue system (BusyBox, Dropbear, `init`, `net.sh`): a shell on the console, SSH at `192.168.2.1`, `169.254.29.29`, `fe80::29` |
| Image | `i29-k6-ram.bin`, about 2.7 MB, LZMA uImage loaded and started at `0x80500000`. Built by `k6/build.sh` (about 3 minutes with the port's toolchain). The Research CI built and checked it until 2026-12-21, then it left the CI (maintainer's decision); the last CI copy is in the artifact of run `50694937396`, folder `k6/` |
| Build | [`k6/build.sh`](../../research/kernel-6.12/k6/build.sh), with the toolchain of our port, about 3 minutes |

**What it cannot do, by construction:** write the flash (no SPI controller and no flash node in its device tree, and no
MTD in its kernel), start the Wi-Fi (no PCIe), restart by itself (watchdog disabled). LAN0 is not described: how its PHY
is wired on a GRX350 is not known.

## How to start it

Only from RAM, with the serial console, as in [`UART_RAM_BOOT.md`](../guides/UART_RAM_BOOT.md) (block `emu:k6`, typed into the real
U-Boot in an emulator by `tools/emu_uboot_ramboot.py --k6`). Copy `i29-k6-ram.bin` to the TFTP folder under the name `i29-k6.bin`:

```uboot
# tftpboot 0x84000000 i29-k6.bin
# setenv bootargs console=ttyLTQ0,115200 earlycon ethaddr=${ethaddr} mem=128M@512M panic=3 i29.why=network
# bootm 0x84000000
```

## What preparing it found

| Finding | Without the fix, on the i29 | Fix |
|---|---|---|
| The port's `grx500_defconfig` has no console on the UART (`SERIAL_LANTIQ_CONSOLE` unset) | **Silent console**: the kernel would run and say nothing | `config-k6` |
| `plat_mem_setup()` overwrote the command line received from U-Boot with an empty one | `earlycon`, `ethaddr`, `i29.why=network` lost: no SSH login to the rescue system | [`k6/0001-…patch`](../../research/kernel-6.12/k6/0001-intel-mips-keep-the-boot-loader-command-line.patch) |
| No early console of its own | Nothing printed before the serial driver, after `calibrate_delay`: a hang before it would look like a dead board | `earlycon` in the command line |
| It computes the CPU clock, hence the timer, from the PLL registers | (none: the i29's registers give 800 MHz) | The emulator now uses the values read on the i29 (`tests/fixtures/stock-clock-2026-12-18`) |
| Its serial driver waits for free places in the UART's transmit queue (`TXFREE`), ours reads its fill level | (none on the chip) | The emulator's UART answers as an idle one: `FSTAT = 0x10100000` |
| It is linked at `0x80500000` (EVA with kseg0 and kseg1 on physical `0x20000000`), ours at `0x60020000` | (none: U-Boot unpacks it below the image, at `0x00500000`–`0x00d8ce01`) | Checked by the U-Boot emulator |

## Proven, and where

| Check | Result | Where |
|---|---|---|
| The real U-Boot receives it, unpacks it byte-identical below the image, leaves the ramoops area and the flash untouched, passes the command line | ALL OK | emulator, `emu_uboot_ramboot.py --k6` |
| Its kernel_entry writes SegCtl `002d0a0a 020d020a 003d003d`: kseg0 and kseg1 reach the i29's memory | ok | emulator, `emu_kernel_start.py --k6` |
| The three other processors are found waiting in the mailbox, as the i29's first stage leaves them: `vmb-smp: VPE topology {2,2} total 4, 4 released by the firmware` | ok | same |
| `CPU Clock: 800000000Hz mips_hpt_frequency 400000000Hz`, CPU timer accepted, its GIC interrupt mapped and unmasked | ok | same |
| Reserved areas: mailbox, first stage, ramoops at `0x27f00000`, buffer manager pools | ok | same |
| Reaches `calibrate_delay` with no panic, no exception, no unknown address; DMA not coherent, uncached alias right | ok | same |

Seen in the emulated log and not a fault of the kernel: a `WARNING` from `random_init` (Unicorn's `Count` register does
not move outside the instructions the emulator answers; the chip's does). Also printed, as on any start of this port:
`ebase(0x20178000) should better be in KSeg0`.

**Not proven:** anything after `calibrate_delay` (other processors started, drivers, Ethernet, the rescue programs), and
everything on the board itself.
