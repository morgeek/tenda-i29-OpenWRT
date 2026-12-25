# Results of the tests without the serial console, 2026-12-18

> **History (2026-12-21):** results on Tenda's 4.9 system, 2026-12-18; true on that date. Current state: [STATUS.md](../STATUS.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Run on the i29 on 2026-12-18 between 16:30 and 16:35 (Paris), from the maintainer's Mac, with the scripts of
[`NO_UART_TESTS.md`](NO_UART_TESTS.md) at `6b78c5c` (fixtures committed on top of `092dcbb`). Router on Tenda's 4.9 kernel with the Pro stack, up 20 h before the
tests. **Nothing was written** to flash, U-Boot, `/etc` or `/overlay`; no restart; `hostapd` kept the same processes.
Raw outputs: [`tests/fixtures/stock-clock-2026-12-18/`](../../tests/fixtures/stock-clock-2026-12-18) and
[`tests/fixtures/stock-eth-2026-12-18/`](../../tests/fixtures/stock-eth-2026-12-18) (MAC addresses masked) and
[`tests/fixtures/stock-soc-2026-12-18/`](../../tests/fixtures/stock-soc-2026-12-18).

| # | Test | Result |
|---|---|---|
| 0 | Full backup | **READY**: `mtd0`-`mtd8` read twice, identical; `/overlay` checked by SHA-256. Kept on the Mac only (it holds secrets) |
| 1 | Clock and temperature registers, read-only | Done. CGU `0x16200008` = `0x40403863` at 600 MHz |
| 2 | CPU at 800, 600, 150, 800 MHz | **As the 6.12 driver expects** (details below). Governor and limits put back: `conservative` 600000-800000 |
| 3 | Reset button | Done the same evening: reads 0 when pressed ([bench results](BENCH_RESULTS_2026-12-18.md#part-d-the-button-short-presses)) |
| 4 | `i29-install check` | **Not run**: the CI artifact `xrx500-6.12-i29-trim-research`, `FACTORY.bin` and `UNLOCKED.bin` were not on the Mac |
| 5 | U-Boot on LAN1 | Done the same evening: **U-Boot answered** the recovery request on LAN1 ([bench results](BENCH_RESULTS_2026-12-18.md#part-c-u-boots-network-recovery-on-lan1)) |
| 6 | Switch reference (N7), `--mask` | Done, maintainer's OK given on 2026-12-18. Findings below |
| 7 | Identification registers | Done at 16:40 (added to the list by `361ed77`). Two differences from the emulator's model, below |

## Test 2: CPU frequency (C0, T44)

| Kernel speed | CGU `0x16200008` | Bits 12-15 | 6.12 driver expects | Other bits changed |
|---|---|---|---|---|
| 800000 kHz | `0x40402863` | 2 | 2 | none |
| 600000 kHz | `0x40403863` | 3 | 3 | none |
| 150000 kHz | `0x40409863` | 9 | 9 | none |
| 800000 kHz again | `0x40402863` | 2 | 2 | none |

Bit 29 stays 0 at every step. **Nothing to change in the grx500 cpufreq driver** for the divider values.

## Test 1: temperature (i29-thermal, `grx500_hwmon.c`)

Six readings, 2 s apart, chip at about 81-82 C. Largest gap between the 6.12 formula and the stock kernel's
`thermal_zone0`: **0.7 C** (limit 2 C). The formula is right for this chip.

**One finding for the driver:** the sensor data register `0x16080104` has its bit 31 ("valid") at **0 on every
reading**, while the raw value (`0xdd9`-`0xddc`, 3545-3548) moves and follows the stock kernel's temperature. If the 6.12
`grx500_hwmon` waits for, or rejects readings without, that bit, it will never report a temperature on the i29 (and
i29-thermal would then never cool the chip). Check the driver for that condition; the stock kernel clearly does not
need the bit.

## Test 6: the Ethernet switch at work (N7)

- **Both switches** (`dev=0`, `dev=1`): GSW API 3.0.2, GSWIP revision `0x212`. 7 Ethernet ports + 1 virtual, 128 KiB
  buffer, 32 queues, 2048 MAC entries, 64 VLAN groups, 64 FIDs, 256 RMON counters.
- **LAN0 = `eth1` = `dev=1` port 15**: link up, **100 Mb/s full duplex**, autonegotiation (same as on 2026-12-16; the
  cable changes of the [bench](BENCH_TESTS_2026-12-19.md) have not been done yet). Zero error counter on the switch
  side; only 3 packets filtered on ingress. Traffic since boot: 24.6 M packets in (11.5 GB), 25.5 M out (24.7 GB).
- **LAN1 = `eth0_4`**: in `br-lan`, NO-CARRIER (no cable). `eth0_0`-`eth0_3` and `eth0_5` down. Ports 1-6 of `dev=0`
  without link.
- **MAC table**: `dev=0` empty; `dev=1` 35 entries (20 on port 7, 12 on port 15, 3 static on ports 0, 1, 2 with the
  same address).
- **Interrupts over 10 s**: `gswip` (IRQ 267, 268) **0**, every DMA channel **0**, `cbm_dqm` (IRQ 33) **+58**; for
  scale, `mtlk` +372, each `gptc` timer about +2100. **Tenda's kernel moves Ethernet traffic through the CBM (central
  buffer manager) interrupts, not through the switch or DMA ones.** On the first 6.12 start, an Ethernet that works
  with DMA interrupts only would be a different path from stock; one that shows no interrupt at all on any of these is
  the case to look at first.
- `/proc/net/dev`: zero errors and drops on every `eth*`. `ethtool -S` gives no statistics on this kernel (code 94).
- **Commands that failed** (expected, the script went on): `GSW_*_PORT_*_GET` on `dev=0` ports 8-15 (these ports do not
  exist); `GSW_PORT_LINK_CFG_GET` on `dev=0` ports 0 and 7 and on every `dev=1` port except 15; `GSW_PORT_CFG_GET` on
  one `dev=1` port; `GSW_MULTICAST_TABLE_ENTRY_READ` on both (code 254, dmesg: "IGMP snoop is not enabled");
  `ethtool eth0_0` (code 75) and `ethtool -a eth0_0` (code 76). No other Ethernet line in `dmesg`.
- debugfs `pinmux-pins`, `gpio` and `clk_summary` were read: they are in the fixture, to compare with the pins and
  clocks of the 6.12 device tree ([`DTS_REVIEW.md`](DTS_REVIEW.md)).

## Test 7: identification registers (K1, K2, K4)

Compared by hand with `MODEL`, `I29_FIELDS` and `UBOOT` of `tools/emu_kernel_start.py` at `092dcbb`; the emulator itself was
not run with `--ids` here (no 6.12 image and `System.map` on hand).

| Register | i29 | Emulator model | |
|---|---|---|---|
| `GCR_CONFIG` `0x12300000` | `0x00080201` | `0x00000101` | **differs**: 2 cores as modelled, but **2 IOCUs** (bits 8-11), not 1, and 8 address regions (bits 16-23) |
| `GCR_REV` | `0x00000600` | `0x00000600` | same (CM2 confirmed, no longer assumed) |
| `GCR_CL_CONFIG` | `0x00000001` | `0x00000001` | same (2 VPEs on this core) |
| `GIC_SH_CONFIG` `0x12320000` | `0x081f0003` | `0x001f0003` | same in the fields the chip fixes (256 sources confirmed, 4 VPEs); bit 27 is set on the i29, outside `I29_FIELDS` |
| `GIC_VL_CTL` | `0x0000001e` | `0x0000001e` | same: the GIC routes the CPU timer, EIC off |
| MPS chip id `0x1f107344` | `0x20020713` | `0x20020083` | **differs** in the low 12 bits (version nibble 2 and part `0x0020` agree) |
| `GCR_BASE`, `GCR_CUSTOM_BASE`, `GCR_GIC_BASE`, `GCR_CPC_BASE` | `0x12300000`, `0x123f0001`, `0x12320001`, `0x12310001` | U-Boot's values | same |
| `GCR_GIC_STATUS`, `GCR_CPC_STATUS` | 1, 1 | 1, 1 | same |
| CM region 0 under Tenda's kernel | base `0xa0000000`, mask `0xf8000003` | 6.12 sets `0xa0000000` / `0xf8000003` | same |

To do (lead): run `python3 tools/emu_kernel_start.py IMAGE System.map --ids tests/fixtures/stock-soc-2026-12-18/read.txt`
on a current image, and check whether anything in the 6.12 port (CM/IOCU setup, DMA coherence N3, a chip-id match in
the SoC code) depends on one IOCU or on the chip id's low bits.

## Left for the next session at the router

- Test 4 (`i29-install check`): put the CI artifact, `FACTORY.bin` and `UNLOCKED.bin` on the Mac first
  ([preparation](FIRST_INSTALLATION_2026-12-20.md#3-prepare-the-files-the-day-before)).
- Tests 3 and 5 need hands and a cable on LAN1: weekend bench.
- N7 status in [`FIRST_BOOT_ODDS_6.12.md`](FIRST_BOOT_ODDS_6.12.md) and T46 in the task board can be marked done by
  the lead.

## What the lead did with these results (2026-12-18)

- **Test 7:** the emulator's model now holds the i29's values (2 IOCUs, chip id `0x20020713`, ...); the emulated start
  passes with them, and the CI runs it with `--ids` on this fixture. Nothing in the 6.12 start depends on the number of
  IOCUs (DMA is not coherent, as at Tenda) nor on the chip id's low bits (only the part number and revision are read).
- **Test 1, clock gates:** every gate is on under Tenda's kernel, even unused ones: the gates are on when the kernel
  starts, as deduced for K3 ([KERNEL_START_EMULATION.md](../reference/KERNEL_START_EMULATION.md#clock-gates-k3-the-right-switchs-pins-n1-the-phy-firmware-n6)).
- **Temperature, bit 31: settled by reading Tenda's own driver** (`ltq_grx500_get_temp` in the factory kernel, found
  through its symbol table, which Tenda's kernel keeps uncompressed). It selects a channel (control bits 8-10), starts a
  conversion (bit 0 on, bit 11 off), reads `0x16080104` **until bit 31 is set** (2 ms at most), then stops the
  conversion (bit 11 on, bit 0 off), and uses the very formula of the 6.12 driver. So bit 31 does come during a
  conversion; a passive read sees it at 0 because Tenda stops the conversion after each reading.
- **But the channel differed:** Tenda measures the processor on **channel 0** (bits 8-10 stay 0 between its readings, in
  all six readings of test 1); the AX50 driver of the port asked for channel 1, never read on the i29. `port/apply.sh`
  now makes it use channel 0 on the i29. If it still reads nothing, `i29-thermal` says so once in the log and still
  guards the radios. To check on the first evening: `cat /sys/class/hwmon/hwmon*/name /sys/class/hwmon/hwmon*/temp1_input`.
- **Test 7 again**, with the 21-read version of `7cdd96e`: the pins 32/33 of the right switch (N1) and the gates.
