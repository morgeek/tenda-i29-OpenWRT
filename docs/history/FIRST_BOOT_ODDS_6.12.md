# Raising the odds of the first 6.12 start: what each helper can do

> **History (2026-12-21):** the work list for the first start of Linux 6.12 (2026-12-17/19); that start happened from RAM on 2026-12-20, and the system was installed the same day. Kept because scripts and the CI link to its task names (K1-K7, S1-S6, N1-N7). Current state: [STATUS.md](../STATUS.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

State: 2026-12-17. Asked by the maintainer: list everything that agents without the router, agents with virtual machines, and the maintainer at the bench can still do to raise the chances of the first
start of Linux 6.12 from RAM. When written, nothing here had been done: it was a list of work, each line with the risk it removes, how to check it, what it should add, and who can do it.

It does not repeat what is done or taken: T37 ([`DTS_REVIEW.md`](DTS_REVIEW.md)), T40 ([`PORT_COMPARISON_6.18.md`](PORT_COMPARISON_6.18.md)), T39/T41 ([`WIFI_PLAN_B.md`](WIFI_PLAN_B.md)), T42 (open), T38 (PR #31,
[`STOCK_WIFI_REFERENCE_2026-12-17.md`](STOCK_WIFI_REFERENCE_2026-12-17.md) once merged), the try ladder of [`UART_RAM_BOOT.md`](../guides/UART_RAM_BOOT.md#if-it-does-not-reach-a-shell-learn-the-most-from-each-try), and the plan of
[`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md). It builds on them.

## Update of 2026-12-18 (lead): what changed, line by line

Judgement again. The work of 17-18 December touched **the Wi-Fi only**; nothing in it changes the start of the kernel,
the wired network, or the risk of the flash itself (which still waits for gate G2 and a start from RAM that passes,
[`FIRST_FLASH_6.12.md`](../guides/FIRST_FLASH_6.12.md)).

| What was done | Proven where | Effect |
|---|---|---|
| Four faults of our driver (plan A) that would each have stopped the Wi-Fi on the i29: wrong doorbell, wrong message size, management buffers where the firmware does not look, receive buffers ([details](WIFI_DRIVERS_VM_2026-12-18.md#2-faults-found)) | Read in Tenda's driver, then a simulated chip built from the i29's boot log; whole 6.12 system, 4 networks, a client on each | Wi-Fi at the first try: **~20 % → ~35 %**. The rest of the risk is what the model cannot see: the real firmware's answers, calibration, timings |
| W2 in part: the second PCIe link is in the model (`aux=on`, chip id 0) and both drivers start with it | Virtual machine | Included above |
| W3: legacy interrupt, MSI off, both drivers choose it | Reading | Included above |
| W4 in the virtual machine and on the Mac (2026-12-20, [findings](../reference/HW_FINDINGS_2026-12-20.md#4-real-i29-wave600-calibration-check-toolswav600_cal_checkcheckpy)): `cal_wlan0.bin` passed `wav600_cal_check` (`RESULT: PASS`), and `PSD.bin` byte 0 = `0x85` (`133`) matches T38 | Virtual machine + Mac | Included above |
| W6: plan B ready as a second archive, `i29-wifi-b.cpio` | Built by the CI; plan B ran the same scenario | Wi-Fi **within the first evening: ~40 % → ~55 %** (two different drivers and firmware) |
| Plan B archive loaded `mtlk` without `dual_pci` (fault 7, fixed 2026-12-18) | Tenda's module options | Without the fix, plan B's chance would have been much lower |
| T43: the simulated chip in the Research CI, both drivers, every commit | CI (first runs 2026-12-18) | No gain by itself: it keeps the gains from being lost by a later change |

Done since, 2026-12-18: **W1** in the simulated chip (`iwlwav/vm/wave600b.c`), which now refuses a start that differs from
the vendor's (secure unlock before each processor control write; lower 0, lower 1, upper; firmware copied; 20 ms between
releases): both drivers pass, a driver changed on purpose fails. **T42**: three corrections of NexeliaWRT in patch 0005, and
one risk found (TX power change with a station connected, [study §10](../reference/WAV600_GEN6B_STUDY.md#10-what-nexeliawrt-changed-in-the-driver-t42-2026-12-18)).
**W5**: `tools/compare_stock_wifi.py` takes an `i29-report` of 6.12 and prints the first step of Tenda's Wi-Fi start that
our log does not reach, and the PCIe and interrupt differences; `i29-report` now dumps the PCI configuration space and
the Wi-Fi interrupt twice. Checked on the stock log and on the real plan A log of the simulated chip. **Thermal guard**:
`i29-thermal` cools as Tenda does (one transmit antenna per radio), not by a TX power change that may crash the firmware.
Still open: W7.

Done on 2026-12-18, the kernel side: **K1 and K2** ([`KERNEL_START_EMULATION.md`](../reference/KERNEL_START_EMULATION.md)). The RAM
image, started as U-Boot starts it, runs on an emulated processor through its entry, the EVA set-up, the CM/CPC/CPS
probes, the console, memory, caches, interrupt controller and first timer, to `calibrate_delay`; the Research CI runs
it on every build. Its EVA set-up writes the very values of Tenda's 4.9 kernel. Found on the way: the first timer
differs from Tenda's (CPU timer through the GIC until the GPTC registers), and two expected lines that look like
errors. "The kernel reaches a shell" **~65 % → ~70 %** (judgement): the silent death at the first instructions is now
unlikely; what is left is what the model assumes, the timer interrupt, and everything after `calibrate_delay`.
Then **N3 and K4**: DMA is not coherent with the caches in 6.12 as in Tenda's kernel, the uncached DMA memory and the
datapath's cache handling are right under EVA, and each word of Tenda's command line is accounted for. The early-GPTC
change was not made: the FRITZ!Box and AX50 ports start on a real GRX350 with the CPU timer through the GIC, as ours,
and the emulator now checks that this interrupt is mapped and unmasked.

## 0. Where we start

Estimates of 2026-12-17, judgement and not measurement:

| At the first try from RAM | Estimate |
|---|---|
| The kernel reaches a shell | ~60 % (~65 % after T40) |
| Wired network and SSH, once started | ~70 % |
| Both | ~45 % |
| Wi-Fi | ~20 % |

Two ways to raise these numbers, and this page uses both:

1. **Remove a fault before the board finds it** (raises the first try).
2. **Make every failed try say where it failed, and have the next try ready** (raises the result of the first evening). A start from RAM costs two minutes and risks nothing, so an evening is worth ten tries if each one is prepared.

**Who:** **A** = agent without the router (reading code, building in CI). **V** = agent with virtual machines or emulators (QEMU, Unicorn). **B** = at the bench with the maintainer, **read-only** on Tenda's system or at the U-Boot prompt.
The numbers in "Adds" are points of percentage on the line named, judgement again. They do not add up exactly: several actions guard against the same fault.

IDs here (K, N, W, S) are local to this page. The lead gives T-numbers on the [board](AGENT_TASKBOARD.md) to those it accepts.

## 1. The kernel starts (~65 %)

What can still stop it before a shell: the processor state U-Boot leaves (EVA segments, caches, the other cores), a block of the chip touched while its clock is off, the timer, and the serial console itself.

| # | Action | Risk it removes | How to check | Adds | Who |
|---|---|---|---|---|---|
| **K1** | **Done 2026-12-18** ([result](../reference/KERNEL_START_EMULATION.md)). **Run the first instructions of our kernel in the emulator.** `tools/emu_uboot_ramboot.py` stops at the kernel's entry. Continue from there in Unicorn, with a model of the serial port at `0x16600000` and of the few registers the early code reads (CM/GCR, GIC, CGU), until the first character on the serial port or the first access to an address with no model. Log every device address touched, in order | A kernel that dies before its console: wrong entry, EVA set-up, cache set-up, an early read of a block that does not answer. Today this is the case where the board says nothing at all | A test in CI that prints `Linux version 6.12…` from the emulated serial port, or names the first address it could not answer. **Suspect the simulator first**: Unicorn may not know EVA instructions or segment registers; then say how far it went | +5 to +8 (boot) | V |
| **K2** | **Done 2026-12-18** ([table](../reference/KERNEL_START_EMULATION.md#k2-the-state-u-boot-leaves-and-what-each-kernel-does-with-it)). **Compare the processor state left by U-Boot with what 6.12 expects.** Tenda's U-Boot (`dumps/`, disassembled) and Tenda's kernel set up EVA segments (`SegCtl0-2`), `Config5`, the L2 cache and the CM base. Write down each value and what the port's `kernel-entry-init.h` and platform code do with it | The kernel assumes a state that U-Boot does not leave, or writes a segment layout that hides itself | Table in this page or in `PORT_COMPARISON_6.18.md`: register, U-Boot leaves, 4.9 sets, 6.12 sets. K1 then runs with these values | +3 to +5 (boot) | A |
| **K3** | **Done 2026-12-18** ([table](../reference/KERNEL_START_EMULATION.md#clock-gates-k3-the-right-switchs-pins-n1-the-phy-firmware-n6)): the console's clock was switched off under the early console; patch 996. **Audit the clock gates.** T38 lists the gates that are on under Tenda: `gswip`, `pae`, `toe`, `eip97`, `urt`, `gptc0`/`1`, `sso`, `spi0`, `dma0`, `pcie0`/`1`. For each block that a 6.12 driver touches, find who switches its gate on: the driver (through the port's `sysctrl.c` clkdev), U-Boot, or nobody | Reading a block whose clock is off hangs the bus without a message. The classic silent freeze of a new port, in the middle of the driver start | List "block, gate, who enables it". Any "nobody" becomes a patch or a variant image (S1). At the bench, read the gate state U-Boot leaves (B1) | +3 to +5 (boot), +3 to +5 (network) | A, then B |
| **K4** | **Done 2026-12-18** ([table](../reference/KERNEL_START_EMULATION.md#dma-and-the-caches-n3-and-tendas-command-line-k4)). **Same with Tenda's command line.** Tenda's device tree has `earlycon=lantiq,0x16600000 nr_cpus=4 nocoherentio clk_ignore_unused`. For each word: does our kernel know it, does it need it, what does it do instead | `nocoherentio` especially: see N3. `earlycon` with this exact address works on Tenda's 4.9 kernel, which is a good sign for try 1 of the ladder | One line each in this page. Add the useful ones to the ladder of `UART_RAM_BOOT.md` (through the lead) | +2 (boot) | A |
| **K5** | **Done 2026-12-18**: `research/kernel-6.12/debug/`, built and emulated in CI. **A debug RAM image of the same commit.** The RAM image is not limited to 2 MiB (that limit is for the flash): build a second one with `KALLSYMS` (crashes with function names), `PRINTK_TIME`, `MAGIC_SYSRQ` (a BREAK on the serial line prints the stack of a frozen system), `DEVMEM` read access, `PSTORE_RAM` (S4), `NETCONSOLE` (S5), and `initcall_debug` ready | A failed try that leaves only addresses. Today `decode_oops.py` needs `System.map` and gives no line of a frozen system | CI builds `i29-ram-debug.bin` next to `i29-ram.bin`, with the same patches, and the U-Boot emulator test passes on it. Size of the unpacked kernel stays below `0x84000000` | Evening, not first try | A |
| **K6** | **Done off-board 2026-12-19** ([`K6_SECOND_KERNEL.md`](K6_SECOND_KERNEL.md)): the FRITZ!Box 6.18 port with the i29's device tree in its names and the rescue system's programs, from RAM, no flash driver, no Wi-Fi; passes the real U-Boot and the emulated start to `calibrate_delay`; found and fixed a silent console and a lost command line. **A second kernel to try, ready.** | If ours never starts, a month instead of an evening | A RAM image in CI that passes the same U-Boot emulator test. Only tried if K-ladder of ours fails | Evening +10 (boot) | A |
| **K7** | **Done 2026-12-18**: `port/apply.sh` refuses another kernel version; the emulated start checks the timer interrupt. **Guard the kernel version.** Linux after 6.12.112 has the timer change that stops the kernel before `Calibrating delay loop` without the FRITZ!Box fix `e7ea0d988` | A silent update of the port's kernel brings a known freeze | CI fails if the kernel is newer than 6.12.112 and the fix is missing | Insurance | A |

## 2. Wired network and SSH (~70 %)

What can still stop it: the right switch (LAN0) and its management pins, the DMA engines and their descriptors, DMA coherence, the PHY firmware, an address the Mac does not find.

| # | Action | Risk it removes | How to check | Adds | Who |
|---|---|---|---|---|---|
| **N1** | **Read 2026-12-20 ([findings](../reference/HW_FINDINGS_2026-12-20.md#1-full-21-register-soc-probe-toolshwtestsoc_idssh))**: `PINMUX_32_MDIO_R = 0x1`, `PINMUX_33_MDIO_R = 0x1`, `PINMUX_42/43_MDIO_UBOOT = 0x0`, `CGU_GATES_1 = 0x1ef27fe4`, `CGU_GATES_2 = 0x02020002`. Ready for a variant (S1) if LAN0 fails to link. **Pin settings of the right switch.** T38 shows that Tenda's kernel gives pins 32 and 33 to `1a000000.gswitch`, function `mdio_r`. The port has no pin controller for this chip and keeps what U-Boot set. U-Boot brings up LAN1 only, on the left switch. Find whether the internal PHY of LAN0 is reached through these pins, and whether U-Boot sets them | LAN0 never sees its PHY: no carrier on the PoE socket. LAN1 may still work, so the rescue system would answer there only | From Tenda's U-Boot and kernel (disassembled): who writes the pin registers at `0x16c80000`, and with what. At the bench, read them (B1). If needed, a small write in the switch driver or a variant (S1) | +3 to +5 (network) | A, then B |
| **N2** | **The descriptor setting that differs.** `dma@1c200000`: descriptors in internal memory `1` here, `0` at Tenda (`DTS_REVIEW.md`: "to try if LAN1 receives nothing"). Read the port's DMA driver: what does `1` need that the i29 may not have (size and address of that memory) | Ethernet with a carrier and no received packet | Answer in `DTS_REVIEW.md`. If doubtful, a variant image with `0` (S1) | +3 (network) | A |
| **N3** | **Done 2026-12-18** ([table](../reference/KERNEL_START_EMULATION.md#dma-and-the-caches-n3-and-tendas-command-line-k4)): not coherent, as Tenda. **DMA coherence.** Tenda starts with `nocoherentio`: its drivers clean and invalidate the caches themselves. Find what the 6.12 port assumes for this chip (`DMA_MAYBE_COHERENT`, `coherentio`, `dma-coherent` in the device tree, the IOCU), for Ethernet and for PCIe | If 6.12 believes the hardware coherent and it is not, received packets and the Wi-Fi firmware download are silently corrupted: Ethernet that drops everything, a Wi-Fi chip that never answers | A sentence with the file and line. If the port assumes coherence, the ladder gets `nocoherentio` (if the kernel accepts it) or a variant | +3 to +5 (network), +3 to +5 (Wi-Fi) | A |
| **N4** | **SSH that does not need the switch: IP over the serial line.** In the RAM image and the rescue system, a command `i29-serial-ip` that stops the console's shell and starts `pppd` on `ttyLTQ0` at 115,200 baud, address `10.29.0.1`, with `dropbear` listening on it. On the Mac, one `pppd` line, or the maintainer's Raspberry Pi as the other end | With a dead switch, today the only way in is the console's shell: no `scp` of logs, no second session. With this, SSH works whenever the console works | A QEMU test: two virtual serial ports linked, `ssh` and `scp` through them. Then the Mac's `pppd` tried once at home, without the i29 | +10 on "SSH reachable" (not on "wired") | V |
| **N5** | **Done 2026-12-19** on the three systems: `169.254.29.29` and `fe80::29`, and `192.168.2.1` on the RAM image and the rescue system (not on the installed one, on a home network). Rescue `net.sh`; RAM and main images by a hotplug script beside netifd (`30-i29-addresses`), after a netifd alias of `lan` broke plan B ([handoff](HANDOFF_2026-12-18.md#5-plan-b-local-runs-with-and-without-93-i29-addresses)); both Wi-Fi plans pass with it on the simulated chip. **Addresses the Mac always finds.** The RAM image answers at `192.168.1.1` and the rescue system at `192.168.2.1`. Give both images both addresses on whichever socket has a carrier, plus a fixed IPv6 link-local one (`fe80::29`), and print `ip -br addr` on the console when the network is up | "Ethernet works but SSH does not" because of the address: a home router at `192.168.1.1`, the Mac on the wrong subnet, the 6-a-minute SSH limit | QEMU test of both images: SSH at each of the three addresses, cable moved between sockets | +3 (SSH) | A, V |
| **N6** | **Done 2026-12-18**: present in the three images, loaded after the file is there. **Firmware of the PHYs at the right moment.** No socket starts without `phy11g_ip_BE.bin`. Check where it sits in each image (RAM, rescue, main) and that the driver asks for it after the archive is unpacked (6.12 unpacks it in the background; the firmware loader waits for it, check that this driver uses that loader) | `GPHY firmware unavailable`, no `lan0` or `lan1` | Read, then the QEMU rescue test with a fake driver that asks for the file at the same moment | +2 (network) | A, V |
| **N7** | **Done 2026-12-18** on the i29 ([results](NO_UART_RESULTS_2026-12-18.md#test-6-the-ethernet-switch-at-work-n7)): Tenda moves Ethernet through the CBM interrupts, not the switch or DMA ones. **A reference of the switch at work, like T38 for the Wi-Fi.** On Tenda's system, read-only: `switch_cli` reading commands only (port states, MAC table, counters), `dmesg` of the Ethernet part, `/proc/interrupts`, pin and clock state (debugfs) | The day 6.12 has no Ethernet, nothing to compare with | Report and masked fixtures under `tests/fixtures/stock-eth-<date>/`. **Only commands that read**: list them before, the maintainer agrees | Evening +5 (network) | B |

## 3. Wi-Fi (~20 %)

What can still stop it: the chip's start sequence, the second PCIe link, interrupts, DMA, and the firmware messages. T41 (MaxLinear's driver) and T42 (NexeliaWRT corrections) are already on the board.

| # | Action | Risk it removes | How to check | Adds | Who |
|---|---|---|---|---|---|
| **W1** | **Replay T38's start in the mock.** T38 gives the exact order of Tenda's driver: reset MAC, LMAC0, LMAC1, UMAC; files `ap_ram`, `tx_sender`, `host_interface_gen6b_dc_mode0`, `rx_handler`; release LMAC0, LMAC1, UMAC about 40 ms apart; wait for the CHI magic; `sFifoQ` at `0x64b0`; ProgModel files; calibration of each radio. Make the mock firmware of `wave600-gen6b/mock` refuse any other order or timing | Our driver does the steps in another order or skips one: the chip never answers, with no message to tell why | The mock test fails with our driver changed on purpose (one step swapped), passes with the real one | +5 to +8 (Wi-Fi) | A, V |
| **W2** | **The second link.** At Tenda, the second link is opened as a helper of the first (`DUAL PCI mode`, `PCI AUX Initialization finished`, `ChipID 0x0000` is normal). Check what our driver does with the second function: helper, ignored, or probed as a second chip and reset mid-way | A second probe that resets the chip while the first one loads its firmware | Code reading, then a mock case with two functions | +3 to +5 (Wi-Fi) | A |
| **W3** | **Interrupts as at Tenda.** One legacy interrupt for both radios, GIC 143 (136 + 7), MSI off. Check that our driver does not ask for MSI, and the trigger type of 136 in our device tree | The firmware answers and nobody hears it: `Wait for CHI Magic` times out | Code reading. Add `pci=nomsi` as a ladder line for the Wi-Fi start | +2 to +3 (Wi-Fi) | A |
| **W4** | **`PSD.bin` through our parser.** T25 checked the calibration. T38 gives what Tenda reads in `PSD.bin`: version 133, card type `0x61`, revision `0x45`, antennas `0x05` (2.4 GHz) and `0x0A` (5 GHz). Run our driver's parser on the i29's file, on the Mac like T25 | Wrong antenna masks or a refused `PSD.bin`: radios that start with no antenna | `tools/wav600_cal_check` extended to `PSD.bin`, on the Mac, output pasted. No vendor byte in Git | +2 (Wi-Fi) | A, then B (5 min on the Mac) |
| **W5** | **Compare automatically with T38.** `i29-report` today lists PCI identifiers and firmware files. Add the configuration space of both links (as root, `hexdump`), `/proc/interrupts` twice, and the `wave600` lines of `dmesg`. Then a tool on the Mac, `tools/compare_stock_wifi.py` (to be written), that takes the report and the T38 fixtures and prints the first step of T38's table that our log does not reach, with the difference of link speed, payload size and BARs | At the bench, an hour spent reading two logs side by side | The tool run on the T38 fixtures against themselves (no difference), and against a fixture with one line removed | Evening +5 (Wi-Fi) | A |
| **W6** | **Plan B in the same archive.** Once T41 builds MaxLinear's modules, prepare a second `i29-wifi-b.cpio` (modules, not firmware) and its ladder line, so that both drivers are tried on the same evening. Downloading MaxLinear's firmware is the maintainer's decision (licence) | One driver tried per evening | The U-Boot emulator test with this second archive | Evening +5 to +10 (Wi-Fi) | A, after T41 |
| **W7** | **SSH over Wi-Fi as a fallback.** Once the radios start, the RAM image can open a test network `i29-test`, WPA2, key printed on the console only, with `dropbear` on it | Ethernet dead and Wi-Fi alive: today, no network way in | `tests/vm/wifi612_vm.py` on simulated radios | +2 on "SSH reachable" | V |

## 4. Make each failed try count

| # | Action | Gives | How to check | Who |
|---|---|---|---|---|
| **S1** | **Done 2026-12-18 for three points** (N2, LAN1 `phy-mode`, timer 118; [table](../guides/UART_RAM_BOOT.md#if-it-does-not-reach-a-shell-learn-the-most-from-each-try)): `research/kernel-6.12/variants/`, built and emulated in CI; N1 waits for test 7. **Variant images, one change each, from the same commit**, for the points that reading could not decide: descriptors of `dma@1c200000` (N2), LAN1 `phy-mode` `rgmii` instead of `gmii` (`DTS_REVIEW.md` §3), timer 118 by edge as at Tenda, the pin write of N1 and the gates of K3 if they find a doubt. Stock U-Boot cannot change the device tree, so these must be built in advance | A doubt settled by a two-minute try instead of a rebuild and another evening | CI builds `i29-ram-<change>.bin`, the U-Boot emulator test passes on each, a table in `UART_RAM_BOOT.md` (through the lead) says which symptom calls which file | A |
| **S2** | **Done 2026-12-18** ([table](../guides/UART_RAM_BOOT.md#the-console-line-by-line), checked by the emulator in CI). **The expected start of 6.12, line by line**, like T38's table: what the console must show, in which order, and for each missing line which try comes next. Taken from the QEMU runs, the port's drivers and the AX50 logs | The bench follows a table instead of reading code at night | Each line has a source; the test that reads `UART_RAM_BOOT.md` also reads this table | A |
| **S3** | **U-Boot reads at the bench** (B1 below), so that K2, K3 and N1 have real values | See B1 | | B |
| **S4** | **Done 2026-12-18 but for the bench part**: ramoops in the debug image; U-Boot's RAM session leaves the area alone (emulator); a restart through U-Boot is not proven. **Keep the last crash across a restart.** `PSTORE_RAM` in the debug image, in a reserved area away from U-Boot's own (not between `0x85a00000` and `0x86100000`, and inside the 128 MiB that do not repeat). After a crash or the watchdog, Tenda's system starts; at the next 6.12 start from RAM, `/sys/fs/pstore` holds the previous log, **if U-Boot did not clear that memory** | The log of a crash that happened while nobody watched the console, during the hour of condition 6 | QEMU first (warm reset keeps the memory there), then once at the bench | V, then B |
| **S5** | **`netconsole` in the debug image**, sending kernel messages by UDP to the Mac at `192.168.2.2`. Honest limit: it needs Ethernet to work, so it does not help when Ethernet fails. It helps for the long runs without `screen` open, and if the serial TX wire is unreliable | A complete log of the hour-long run | QEMU, `nc -ul` on the host | A, V |
| **S6** | **Done 2026-12-18**: [`FICHE_SEANCE_SERIE.md`](../guides/FICHE_SEANCE_SERIE.md), its U-Boot commands checked against the emulated ones in CI. **The bench sheet for the start from RAM**, in French, in the maintainer's project files: the commands, the ladder, the variants, what to note, in the order of section 5 | An evening without searching | The maintainer reads it once before | A |

### B1: reads at the U-Boot prompt and on Tenda's system (bench, no write)

At the U-Boot prompt, `md` only reads. **Only the addresses below, once listed by K2/K3/N1 with their exact registers**, never a range of unknown registers (some status registers clear when read). Never `mw`, `sf`, `saveenv`.

| Read | Why |
|---|---|
| Clock gates (CGU at `0x16200000`, exact registers from K3) | Which blocks U-Boot leaves on (K3) |
| Pin registers at `0x16c80000`, pins 32 and 33, and the SPI pins | N1 |
| Light controller (SSO) at `0x16d00000` | `wifi_disable_0..2` are on it at Tenda (`DTS_REVIEW.md` §3): their state before any kernel |
| The same under Tenda's system, with the stock `mem` tool in read mode, only if the maintainer agrees | Difference between "after U-Boot" and "Tenda at work": what Tenda's kernel changed and ours may need to do |

## 5. At the bench: what to note, what to try next

Complements [`UART_RAM_BOOT.md`](../guides/UART_RAM_BOOT.md) §3 and [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md) §2, with the variants above.

**For every try, note:** the image file and its SHA-256, the commit, the line typed, cold or warm start, which cable in which socket, the time, and the whole `screen -L` log from the first character. One change per try.

| What you see | Note | Next |
|---|---|---|
| Nothing after `Starting kernel` | Last U-Boot lines | Ladder try 1 (`earlycon`), then debug image, then `maxcpus=1`, then the second kernel (K6) |
| Stops before `Calibrating delay loop` | Last line | Timer variant (S1), and check K7 |
| Stops on `calling …` of one driver | That line | Blacklist it (ladder 2 and 3), go on with the rest. Gates of K3 for that block |
| Panic about the root file system or `Initrd extends beyond end of memory` | The `bootargs` typed | `rd_start` and addresses: same command again, typed again |
| Shell, `lan0`/`lan1` missing | `dmesg \| grep -iE 'gphy\|gswip\|dsa\|phy\|firmware'` | N6. Then IP over the serial line (N4) to take the logs |
| Carrier, nothing received | `ip -s link` twice, a minute apart; `tcpdump` on the Mac | Descriptor variant (N2), then `nocoherentio` (N3) |
| Carrier on LAN1, none on LAN0 | Both `carrier` files | N1 (pins). LAN1 is enough for the rescue system |
| Ping works, SSH does not | `ps \| grep dropbear`, `logread \| tail` | Wait a minute (6 connections a minute), one shared connection. The three addresses of N5 |
| Wi-Fi: chip not found | `i29-report` | Compare with T38 §1 step by step (W5). PCIe of both links |
| Chip found, no CHI magic | The `wave600` lines | `pci=nomsi` (W3), `nocoherentio` (N3), then plan B archive (W6) |
| CHI magic, no `wlan` | Same | Messages between driver and firmware: the lead's work, off the board |
| Freeze after minutes | Time, what was running | BREAK on the serial line (debug image), then `pstore` at the next start (S4) |

## 6. In what order, and what it should give

First the actions that remove faults, then those that prepare the tries. Judgement, not measurement.

| Order | Actions | Who | Boot | Network + SSH | Both | Wi-Fi |
|---|---|---|---|---|---|---|
| Today | | | ~65 % | ~70 % | ~45 % | ~20 % |
| 1 | K3, N3, N1, K2, K4, N2 (reading) | A | ~70 % | ~75 % | ~52 % | ~23 % |
| 2 | K1 (kernel in the emulator), N4, N5, N6 | V, A | ~75 % | ~80 % (SSH ~90 %) | ~60 % | ~23 % |
| 3 | W1, W2, W3, W4 | A, V | | | | ~30 % |
| 4 | K5, S1, S2, W5, K6, W6 | A | No change at the first try. **Within the first evening:** boot ~90 %, network + SSH ~85 %, Wi-Fi ~40 % | | | |
| 5 | B1, N7, then the start from RAM | B | Real values replace these estimates | | | |
| 2026-12-18 | Four plan A faults fixed, W2/W3/W4 in the virtual machine, W6 and fault 7 (see the update at the top) | A, V | unchanged | unchanged | unchanged | first try ~35 %, first evening ~55 % |

The largest single gains: **K1** (the only way to see the kernel run before the board), **N3** (one wrong assumption would break Ethernet and Wi-Fi together), **N4** (SSH whatever the switch does), **W1** (the Wi-Fi start checked against the real order).

## 7. Rules for these tasks

The [board's rules](AGENT_TASKBOARD.md#1-rules-of-engagement-mandatory) apply: one `agent/T<NN>-*` branch and a draft PR per task, based on `fix/audit-p0`. No vendor file in Git or in an artifact: the i29's Wi-Fi firmware, `PSD.bin`, calibration and MaxLinear's firmware stay on the maintainer's Mac. Nobody but the
maintainer, or an agent at the bench with the maintainer, touches the router, and then only to read. Say where each result is proven: read, emulated, virtual machine, or the i29.
