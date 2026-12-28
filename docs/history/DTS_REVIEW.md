# The i29's device tree for Linux 6.12, compared with Tenda's

> **History (2026-12-21):** Device-tree review of 2026-12-17, before any boot; the tree has since booted on the board and several open rows are answered. Current state: [STATUS.md](../STATUS.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Task T37, 2026-12-17, by the lead. Compared: [`grx500_tenda_i29.dts`](../../research/kernel-6.12/grx500_tenda_i29.dts) compiled with the port's `grx500.dtsi`, and the device tree of Tenda's kernel
([`i29.dts`](../raw/2026-12-14/i29.dts)). Where the trees alone could not tell, the code was read: the port's drivers, Tenda's kernel and U-Boot disassembled, the [live interrupt list](LIVE_READONLY_2026-12-16.md).

**Result: two faults, both on the flash controller, both fixed. Each one alone made the flash unreadable with Linux 6.12.** Everything else agrees, or differs for a known reason, or is in the list of [what could not be decided](#3-what-could-not-be-decided).

> **This is a reading, not a proof.** The lead also wrote part of this file, so a second reader is still welcome. Nothing here had run on the i29 on 2026-12-17; the tree has booted on it since 2026-12-20.

## 1. The two faults

The port was written for the TP-Link AX50, whose flash is NAND: nobody had used the SPI controller of this chip with Linux 6.12 before.

| | Our file said | Tenda's kernel does | Consequence |
|---|---|---|---|
| **Interrupts** | `compatible = "lantiq,xrx100-spi"`: the driver looks for events at register `0xfc` and never acknowledges them | Reads them at **`0xf8`**, and writes them back there to clear them, with that interrupt switched off meanwhile | The interrupt controller looks for *changes*. An event that is never cleared makes no second change: after the first interrupt, every transfer times out |
| **Chip select** | Chip select 1 with the driver's default `base-cs = 1`: output **0** of the controller | Output **1** (bit 1 of `0x78`, bit 9 of `0x70`). Tenda's U-Boot does the same | The flash is never selected. It answers `ff ff ff` |

**What that would have looked like on the board:** a kernel that starts, then no flash at all. No Wi-Fi calibration, no settings, no confirmation to the boot guard. And the rescue system, which has the same kernel, unable to repair anything.

**The fix:** an entry of its own in the driver, `lantiq,grx500-spi` ([`991-i29-grx500-spi.patch`](../../research/kernel-6.12/soc/991-i29-grx500-spi.patch)), with the order, the FIFO levels and the request size of Tenda's driver; and `base-cs = <0>`.

**Tested** by [`test_grx500_spi.py`](../../research/kernel-6.12/soc/test_grx500_spi.py): the kernel's own source file, against a model of the controller and of the flash. The old settings cannot read the flash's name; either fix alone is not enough; with both, 1,500 reads, 60 sectors written and an
error of the controller give the right bytes. The CI runs it on the source it has just compiled. The model was written from Tenda's code, so it shares our understanding of the chip: only the board can confirm it.

Where to look in Tenda's kernel (decompressed, base `0x60020000`): interrupt handlers `0x6030caa4` (error), `0x6030cb54` (send), `0x6030cc2c` (receive); chip select `0x6030c8bc` and `0x6030ce10`; FIFO levels `0x6030c790`; start of a transfer `0x6030d1dc`.

## 2. Node by node

Same = same address, interrupt and role, whatever the name of the property.

| Node | Here | At Tenda | Verdict |
|---|---|---|---|
| Memory | 128 MiB at `0x20000000` | 480 MiB, corrected by `mem=128M@512M` on the command line | Same in effect. 128 MiB measured |
| Serial port | `0x16600000`, interrupts 103/105/106 | The same | Same |
| Interrupt controller | `0x12320000` | The same | Same |
| Timers | `0x16b00000` and `0x16300000`, interrupts 160, 118, 162, 164; number 118 by level | The same numbers; all by edge | Differs for 118. Value of the port, which runs on the AX50: kept |
| SPI controller | `0x16800000`, interrupts 14/15/16 by edge, flash on 1, 25 MHz | The same | Numbers same, **driver entry and chip select wrong: fixed** (section 1) |
| SPI clock | Gate named `16800000.spi`, bus at 200 MHz | Bus clock, 25 MHz reached | Same in effect. The node must keep its name |
| SPI pins | Not set | Set by its `pinctrl` | Left as U-Boot set them, and U-Boot has just read the flash |
| GPIO banks | `0x16c00000`, `0x16c00100`, interrupts 172/173 | The same | Same |
| Lights, button | Bank 1, pins 3, 4 and 2, active low | The same | Same |
| PCIe 0 | `0x18900000`, windows at `0xb8000000`/`0xbb000000`, interrupts 128 to 135 and 152 | The same | Same. Written differently: ours go through the bus node's `ranges` |
| PCIe 1 | `0x18400000`, windows at `0xb4000000`/`0xb7000000`, interrupts 37 to 44 and 49 | The same | Same, same remark |
| PCIe 2 | Off | Absent | Same |
| PCIe resets | PHY resets 12 and 13; GPIO bank 1 pins 11 and 29, active low | The same | Same |
| PCIe reference clock | `lantiq,clkout` 22 and 23 | Absent | Bits of a register, not pins. Value of the AX50 |
| Ethernet PHYs, reset | Bits 29, 28, 26, 25, 31 | The same, same order | Same |
| Ethernet PHYs, firmware | `phy11g_ip_BE.bin` | `ltq_fw_PHY11G_IP_xRx5xx_A21.bin` | Same content |
| LAN1 socket | Left switch, port 5, PHY 5 | The same | Same |
| LAN0/PoE socket | Right switch, port 1, PHY 1 | The same | Same |
| Other Ethernet ports | Removed | Declared, no socket | The port's drivers accept two ports: checked in their source |
| `dma@1a100000`, `1a200000`, `1c100000`, `1e300000` | Interrupts 65, 66, 67, 69 | The same | Same |
| `dma@1c200000` | Interrupt 68, descriptors in internal memory: **1** | 68, **0** | Differs. Value of the AX50: kept. *2026-12-21:* LAN1 receives and links at 1 Gb/s on 6.12 ([§18](../reference/HW_FINDINGS_2026-12-20.md#18-extended-live-612112-tests-crash-decode--parity-audit-2026-12-20)); the open point is the LAN1 TCP gap (44.7 vs 88.1 Mb/s) |
| Buffers and queues (`datapath`) | `0x1e700000` and the following areas, interrupts 174 and 178 to 181 | The same | Same |
| Memory copy engine | `0xa2800000`, channels 7 to 10 | The same | Same |
| Watchdog | Same `compatible`, off when started from RAM | On | On purpose |
| TCP offload (`toe`), USB, second serial and second SPI | Absent or off | Declared | Not used by this port |

## 3. What could not be decided

None of these explains a kernel that does not start. Think of them if something behaves strangely.

| Point | What we know |
|---|---|
| `ltq_swreset` | **Resolved 2026-12-20 ([findings](../reference/HW_FINDINGS_2026-12-20.md#2-ltq_swreset-resolved-unbound-leftover-dt-node)):** unbound leftover DT node (`no driver` symlink, absent from `/proc/kallsyms`) in Tenda's `4.9.206` kernel. Nothing to port |
| `wifi_disable_0`, `_1`, `_2` | Three outputs of Tenda's light controller, held at 0. Probably wired to nothing on the i29. If a radio never answers, look here |
| `phy-mode` | `rgmii` for LAN0 and `gmii` for LAN1 here, `rgmii` for both at Tenda, although both PHYs are inside the chip. *2026-12-21:* answered by [§5](../reference/HW_FINDINGS_2026-12-20.md#5-live-device-tree-timers-dma--ethernet-phy-mode), [§12](../reference/HW_FINDINGS_2026-12-20.md#12-cross-check-against-linux-612-researchkernel-612grx500_tenda_i29dts) and §18: Tenda uses `rgmii` on all seven nodes, and on 6.12 `lan0` (`rgmii`) and `lan1` (`gmii`) both link at 1 Gb/s |
| PCIe PHY, `intel,phy-mode = 5` | At Tenda only. The port sets the PHY up by itself, and works so on the AX50 |
| Interrupts between processors | Tenda reserves some numbers of the interrupt controller. 6.12 picks its own |
| `nocoherentio` | On Tenda's command line. The port decides in its code |
