# Hardware map — Tenda i29 V1.0

Consolidated from measurements and analysis dated 2026-12-14 through 2026-12-20: the live device tree (`/sys/firmware/fdt`, decompiled: [`raw/2026-12-14/i29.dts`](../raw/2026-12-14/i29.dts)), a
read-only sysfs/proc inventory ([`DEVICE_INVENTORY_2026-12-14.md`](../history/DEVICE_INVENTORY_2026-12-14.md)), the live read-only tests of
2026-12-16 ([`LIVE_READONLY_2026-12-16.md`](../history/LIVE_READONLY_2026-12-16.md): RAM size, switches, Wi-Fi, kernel, PPA, calibration format),
the U-Boot analysis ([`UBOOT_RECOVERY_G2.md`](../guides/UBOOT_RECOVERY_G2.md)), the FCC filing of the OEM twin
**IP-COM PRO6LR** (FCC ID `2ABZM-PRO6LR`; the i29 is FCC `V7TI29`, a change-in-identification
rebadge — photos in [`../i29-pcb-photos/`](pcb-photos)) and Tenda's datasheet. RAM and
kernel-side items overlap the control-surface probe of PR #7 ([`CONTROL_SURFACE_MAP.md`](../history/CONTROL_SURFACE_MAP.md)).
This map describes the **stock** system; live runtime, port, and Wi-Fi findings for Linux 6.12, installed on the board since 2026-12-20, are in [`HW_FINDINGS_2026-12-20.md`](HW_FINDINGS_2026-12-20.md), from section 16 on.

## Block diagram

```
                     +------------------------------ GRX350 SoC (BGA, marking S0403N02 / SLMQ3) ---------------------------+
 W25Q128 16 MiB  <---| SPI @25 MHz                         MIPS interAptiv 2c x 2t, 800 MHz at boot                     |
 DDR 128 MiB     <---| DDR @666 MHz                          VPE0-2: Linux, VPE3: MPE firmware (stock); 6.12: Linux on all four      |
 UART ttyLTQ0    <---| 0x16600000, 115200 8N1 (J1 pads)     EIP97 crypto, 2 x USB (unused), watchdog (30 s, Linux)       |
                     |                                                                                                    |
 LAN1 socket <-------| GSWIP-L port 5 / PHY 5  (eth0_4)  <- only port U-Boot brings up (network recovery path)            |
 (no PoE)            | GSWIP-L PHY 2,3,4: present, not wired;  F24S switch: disabled                                      |
 LAN0/PoE socket <---| GSWIP-R port 1 (eth1, WAN path)    <- dead under U-Boot                                             |
                     |                                                                                                    |
                     | PCIe RC0 (reset gpio-459) ---- lane A ----+                                                        |
                     | PCIe RC1 (reset gpio-477) ---- lane B ----+--> Intel WAVE600 dual-band (WAV654-class), 8086:09d0   |
                     |                                                  2x2 2.4 GHz + 2x2 5 GHz, ThreadX on ARC cores     |
 gpio-450 reset btn, gpio-451 white LED (`green_led` stock label), gpio-452 blue LED (`red_led` stock label), all active low |
                     +----------------------------------------------------------------------------------------------------+
 Antennas: 2 x 2.4 GHz + 2 x 5 GHz internal, U.FL, 4 dBi each (datasheet)
```

## Components

| Block | Finding | Source | Confidence |
|---|---|---|---|
| SoC | Intel/Lantiq **GRX350**, BGA (ball rows A–AC visible), marking `S0403N02` / `SLMQ3`; DT model `EASY350 ANYWAN (GRX350)` | photos 3–4, DT | high |
| CPU | GRX500 rev 1.2, interAptiv, 2 cores × 2 threads, `cpu_clk=800000000` (OPP table 150/600/800 MHz; the 1 GHz figure is the PLL output, not a CPU clock), L1 32+32 KiB, L2 256 KiB; 3 VPEs for Linux, VPE3 runs the MPE (PPA) firmware `mpe_fw_be.img` | `/proc/cpuinfo`, DT | high |
| RAM | **128 MiB physical DDR (measured 2026-12-16).** Read-only `/dev/mem` samples above `0x27FFFFFF` return the same words as the first 128 MiB (7 comparisons at +128, +256 and +384 MiB): the address space wraps every 128 MiB. DT declares 480 MiB (reference-board leftover); U-Boot hard-codes 224 MiB (`initdram` → `0x0e000000`, env `mem=224M`), which is wrong for this board; kernel gets `mem=128M@512M` (~119 MB visible incl. 32 MiB CMA), which is all the RAM there is. Never boot with `mem=224M`: everything above 128 MiB aliases RAM already in use. See [`LIVE_READONLY_2026-12-16.md`](../history/LIVE_READONLY_2026-12-16.md) | `/dev/mem` aliasing, DT, U-Boot, boot log | high (aliasing measured; chip marking not read) |
| Flash | **Winbond W25Q128**, 16 MiB SPI NOR, 64 KiB erase, 25 MHz (`m25p80 spi32766.1: w25q128 (16384 Kbytes)`). DT NAND partitions are unused leftovers | boot log, DT | high |
| Wi-Fi | **One** dual-band WAVE600 chip (WAV654 class: concurrent 2+2 2.4/5 GHz, PCIe Gen2/3 x1/x2, MRQFN 15×16 mm). Boot log: chip ID `0x0910` rev A1, card type `0x61` rev E, dual-band 2×2 + 2×2, antennas 0/2 = 2.4 GHz and 1/3 = 5 GHz, "dual PCI mode ON". Both `phy0` (2.4) and `phy1` (5) hang off `0000:01:00.0`; `0001:01:00.0` (same ID) is its second link with no netdev | boot log, sysfs, Intel product brief | high |
| Wi-Fi FW | `FW_WLAN6.1.1.72_CAE_20201204`, gen6b "B", ThreadX on ARC; driver `mtlk` 6.1.0 | `/lib/firmware`, strings | high |
| Ethernet PHYs | internal GPHYs, ID `0xd565a409` (read by Linux 6.12 on both sockets, 2026-12-20; Tenda's device tree and system say `0xd565a408` for all six), firmware `ltq_fw_PHY11G_IP_xRx5xx_A21.bin` (also loaded by U-Boot) | sysfs, DT | high |
| Watchdogs | `wdt0` active (30 s, armed by Linux/procd; previous reset cause readable), `wdt1`/`wdt2` inactive (3 s); no watchdog in U-Boot | DT, sysfs, boot log | high |
| Ports | 2 × GbE: **LAN0/PoE** = `eth1` (R switch port 1), seen live on 2026-12-16; **LAN1** = `eth0_4` (L switch port 5), proven on 2026-12-18 (first found by elimination, [report](../history/UART_AND_PORTS_2026-12-16.md#2-the-two-sockets-were-swapped-in-our-documents)); PoE 802.3at, 15.74 W max. `eth0_5` (L port 6) and `eth1` share one IRQ: the uplink socket is likely a single GPHY (GPHY4) muxed to either switch; U-Boot configures neither path | DT, datasheet, boot log | high / mux medium |
| GPIO | reset `gpio-450` (GPIO1 input register `0x16c00104`, bit 2; Tenda factory reset after 8 s held, read-only check 2026-12-16 in [`ANTIBRICK_READONLY_2026-12-16.md`](../history/ANTIBRICK_READONLY_2026-12-16.md)); reset-cause register RCU `0x16000014`; LEDs: physical **white** = `gpio-451` (stock `sysfs` label `green_led`), physical **blue** = `gpio-452` (stock `sysfs` label `red_led`) — there is no red or green LED (U-Boot: blinking = upgrade OK, solid = failed); 24 SSO outputs mostly named after reference-board functions (DECT/LTE/VoIP), few wired | DT | high (button/LEDs) |
| RF power (FCC, PRO6LR) | 2.4 GHz 0.675 W peak conducted; 5.18–5.24 GHz 0.455 W; 5.745–5.825 GHz 0.649 W | FCC grant 2021-08-11 | high |

## Stock Wi-Fi calibration (the "missing" `cal_wlan2.bin`)

The `calibration` MTD holds only **688 bytes**: a nested archive whose only member is
`cal_wlan0.bin` (2048 bytes). The boot log shows the driver only ever requests `cal_wlan0.bin`, which
holds the calibration **for both bands** of the single dual-band chip; `cal_wlan2.bin` is never
requested. "RFIC calibration data missing" only means the chip runs its own RFIC self-calibration at
boot, which succeeds on both radios. On Linux 6.12 the driver is
`wave600_wifi`. It loads the same `cal_wlan0.bin`, taken out of the partition at each start: seen on the i29 on 2026-12-20, both radios calibrated
([HW_FINDINGS](HW_FINDINGS_2026-12-20.md), §17 to §20).

## Open questions

1. ~~Exact DDR size~~: **128 MiB**, measured by address aliasing on 2026-12-16. The DDR chip marking and
   memory-controller registers were not read (optional cross-check).
2. U-Boot version is not passed to the kernel (`ubootver=` empty).
3. Which SSO outputs are actually wired.

Measured fact, not an open question: both PCIe links negotiated 5 GT/s x1 (live config space, 2026-12-16).

Boot log captured 41 s after a reboot on 2026-12-14 ([`BOOTLOG_2026-12-14.md`](../history/BOOTLOG_2026-12-14.md), MACs masked). Harmless probe
errors: `cqm`/prx300 driver, `ppa_directpath`, 2 DMA channels, a multicast callback. Watchdog reports
`Not WDT reset`.
