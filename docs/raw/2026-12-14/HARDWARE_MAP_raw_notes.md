# Tenda i29 V1.0: hardware map (read-only analysis, 2026-12-14)

> Raw notes of 2026-12-14, kept as taken. Later measurements supersede two points: the RAM is **128 MiB** (2026-12-16, `docs/history/LIVE_READONLY_2026-12-16.md`), and the CPU is **2 cores × 2 threads** (4 VPEs: Linux uses 3, the fourth runs the PPA firmware).

Sources: live DTB (/sys/firmware/fdt → i29.dts, 1532 lines), /proc and /sys over `ssh i29` (read-only), switch_cli MDIO reads (read-only), U-Boot dumps, and the 12/12 backup of the calibration partition.
Nothing was written to the router. No /dev/mem access.

## 1. Block diagram (text)
```
                    +-----------------------------------------------------------+
  40 MHz xtal ----> | SoC Intel/Lantiq GRX350 (xRX500 family, DT "EASY350 ANYWAN") |
                    |  CPU: MIPS interAptiv, 2 cores x 2 VPE = 4 "cpus"          |
                    |   cpu0-2 = Linux (3 CPUs online), cpu3 = MPE firmware        |
                    |   (packet accelerator); OPP 150/600/800 MHz,                 |
                    |   cpu_clk 800 MHz at boot (PLL 1 GHz), DDR 666 MHz                      |
                    |  GIC, CPC, GCR, 3 x HW watchdog (wdt0 active, 30 s)          |
                    +--+-----------+-----------+-------------+-------------+-----+
                       |           |           |             |             |
            DDR (see §3)     SPI0 @0x16800000   GSWIP-L         GSWIP-R       PCIe x2 (Gen2 max)
                         |  "spi32766.1"     @0x1c000000     @0x1a000000    pcie0/pcie1 -> 1 single WAVE600 (dual-band)
                         |  jedec,spi-nor     5 internal GPHY  GPHY@1 (WAN)  both radios (phy0 2.4 GHz, phy1 5 GHz) sit on 0000:01:00.0
                         |  16 MiB NOR,       (MDIO 2..6)       |            reset GPIOs: pin 11 / pin 29 (gpiochip1)
                         |  25 MHz            |                 |
                         |                    port 5 / PHY 5    port 1 / PHY 1
                         |                    = eth0_4          = eth1
                         |                    = PoE socket      = Livebox (WAN) socket
                         |                    (U-Boot: ACTIVE)  (U-Boot: INACTIVE)
                         |
  UART ASC0 @0x16600000 = ttyLTQ0 115200 (console, earlycon); ASC1 disabled
  GPIO: gpiochip1/0 (pinctrl 0x16c80000, 2 x 32) + SSO gpiochip2 (24 serial outputs -> LEDs)
  USB: 2 x DWC3 (status ok, vbus GPIO SSO 2/3) but no device connected (no socket on the i29?)
  Crypto EIP97, CBM (buffer manager), TOE, MCPY, MPE (offload), DMA x6, MEI (DSL, unused)
```
Checked: /sys/class/ieee80211/phy0 **and** phy1 (wlan0 2.4 GHz, wlan2 5 GHz) both point to **0000:01:00.0**. mtlk shows a single card0/hw0. The endpoint 0001:01:00.0 (same 8086:09d0, BAR 0xb4000000) is the **second PCIe link of the same dual-band chip** (WAV654-type), with no netdev of its own.

## 2. Chip list
| Function | Identification | Source | Confidence |
|---|---|---|---|
| SoC | Intel GRX350 (xRX500 / GRX500 rev 1.2), MIPS interAptiv V2.0 dual-core, 4 VPE | cpuinfo, DT, U-Boot "GRX500" | high |
| Wi-Fi | **1 single dual-band Intel WAVE600 (WAV654 type, "gen6b"/B-step)** seen as 2 PCIe endpoints 8086:09d0 (2 links). Both radios hang off 0000:01:00.0 | sysfs ieee80211 → device, mtlk card0/hw0 | high |
| Wi-Fi firmware | FW_WLAN6.1.1.72_CAE_20201204, ThreadX G5.7.5.0 on ARC HS cores (Upper CPU + Lower0/1 MAC) | strings ap_ram_… | high |
| Ethernet PHY | 5 internal GPHYs "Lantiq XWAY VR9 GPHY 11G v1.4", PHY ID **0xd565a409** (GSWIP-L addresses 2..6, GSWIP-R address 1); DT: ethernet-phy-idd565.a408; GPHY firmware "11G-FW" (ltq_fw_PHY11G_IP_xRx5xx_A21.bin), `no_of_phys = 5` | switch_cli MDIO, DT | high |
| Flash | **Winbond W25Q128** SPI NOR 16 MiB, 64 KiB erase, max 25 MHz (`m25p80 spi32766.1: w25q128 (16384 Kbytes)`) | boot log 2026-12-14 22:43, DT | high |
| RAM | see §3 | | |
| PCB marking | Shielded chip "S0403N02 SLMQ3" (photo 4). SLMQ3 is an Intel S-spec code; which chip it is (SoC or WAV) is not settled | photos | low |

## 3. RAM: what "Linux is limited to 128 MiB while the DTB describes 480" means
- The DTB (Intel's reference EASY350 board) declares `memory@0 { reg = <0x20000000 0x1e000000> }` = **480 MiB** starting at physical address 512 MiB.
- But the kernel command line forced by U-Boot (`addmisc`) contains **`mem=128M@512M`**. That overrides the DTB, so Linux only uses 128 MiB: System RAM 0x20000000–0x27ffffff, MemTotal 119 MB, including 32 MiB of CMA.
- U-Boot itself hard-codes RAM (initdram 0xa0401318 returns **0x0e000000 = 224 MiB** in CPS mode, otherwise 128 MiB; it does not probe), and its env says `mem=224M phym=224M`.
- So the physical DDR is **at least 256 MiB, but 512 MiB cannot be ruled out**: chips come in powers of two, and 480 = 512 − 32 MiB on the reference board. Correction 2026-12-14 22:45: "probably 256" was too strong. The boot log only shows the map imposed by `mem=` ("User-defined physical RAM map").
  - Between 128 and 224 MiB there would be ~96 MiB unused by Linux. Part of it is maybe reserved for the MPE firmware (cpu3) and DMA buffers; to be checked.
  - Impact: a new kernel could get back up to ~96 MiB, but only once the real size is confirmed and the regions used by MPE/CBM are known. **Never declare more than the physical RAM.**
- Confidence: medium. Confirming requires the DDR chip marking (not legible on the photos) or a read of the DDR controller registers (not done, /dev/mem forbidden).

## 4. Physical sockets and ports
- eth1 = interface@6 `lantiq,wan`, dp-port 15, **GSWIP-R** MAC 1 / PHY 1 → **socket wired to the Livebox**, 1 Gb/s link.
- eth0_1..eth0_5 = **GSWIP-L** MACs 2..6 / PHYs 2..6. **eth0_4 = MAC 5 / PHY 5 = PoE socket**, no link (the PHY is powered and negotiating, but there is no partner: the injector's DATA IN side is not connected).
- eth0_1/2/3 (PHYs 2,3,4) exist in silicon with no socket. PHY 6 (eth0_5) does not answer switch_cli MDIO reads, but the boot log shows it attached (`eth0_5 … phy_addr=0:06, irq=273`). It shares IRQ 273 with eth1 (`phy_addr=1:01`), which suggests one GPHY (GPHY4) muxed between GSWIP-L port 6 and GSWIP-R port 1 (WAN). Confidence: medium.
- U-Boot only initialises GSWIP-L (and tweaks PHY 5). GSWIP-R stays off, so **network recovery in U-Boot only works through the PoE socket.**
- `gswitch_f24s` (a third switch, F24S) is disabled.

## 5. GPIO, LEDs, button
- **Reset button**: gpio-keys-polled "reset", KEY_RESTART, **gpiochip1 pin 2 = gpio-450, active low**, polled every 100 ms.
- Real LEDs (gpio-leds): **green_led = gpiochip1 pin 3 (gpio-451), red_led = pin 4 (gpio-452)**, both active low. These are the two LEDs used by our scripts.
- SSO (serial LED shifter, gpiochip2 = gpio-424..447): 24 outputs declared, most of them reference-board names (gphy, dect, voip0, lte, wifi2g/5g, power red/blue/green, wan/lan…); usb0_vbus = SSO 2, usb1_vbus = SSO 3.
  - Probably only a few are wired on the i29. U-Boot drives MMIO 0xb6c00140/144 mask 0x18 = pins 3 and 4 of gpiochip1 = the same two green/red LEDs during the network upgrade (blinking = success, solid = failure).
- Other GPIOs: pcie0 reset = gpiochip1 pin 11 (gpio-459), pcie1 reset = pin 29 (gpio-477), `ltq_swreset` (soft-reset pin).

## 6. Flash and partitions
- The DT also declares a NAND table (`nand-parts`: uboot 0x0, ubootconfigA 0x100000, … rootfs 0x12c0000). It is **not used** (reference-board leftover). The real layout comes from `mtdparts` on the command line:
  - uboot 0x0 (512 K), ubootconfigA 0x80000, ubootconfigB 0xA0000 (128 K each), calibration 0xC0000 (256 K), kernel 0x100000 (2 M), rootfs 0x300000 (12 M), rootfs_data 0xD00000 (3 M, inside rootfs), res 0xF00000 (1 M).
- Everything is 64 KiB erase, NOR, flags 0xc00 (writeable).

## 7. Wi-Fi calibration: the "missing cal_wlan2.bin"
- Partition `calibration` (backup mtd4_calibration.bin): only **688 bytes** are used = one gzip containing a tar whose single member is "wlanconfig.gz" (563 bytes). That member in turn contains **only `cal_wlan0.bin` (2048 bytes)**.
- So **there has never been a cal_wlan2.bin in flash**, and that is normal. Boot log confirmed: the driver only requests `cal_wlan0.bin`, which "contain TPC data for two bands" (single dual-band 2×2+2×2 chip, ant_mask 0x05 for 2.4 GHz / 0x0A for 5 GHz).
  - The /lib/firmware/cal_wlan2.bin symlink comes from Intel's generic image.
- "RFIC calibration data missing" then online/offline calibration by the firmware: "Calibration for RadioID 0/1 succeeded". Confidence: high.

## 8. Thermal, watchdog, power
- cpu-thermal: 85.5 °C measured; trips at 115 °C (passive, CPU cooling + device 0x33) and 125 °C (critical).
- Watchdogs: wdt0 "Hardware Watchdog for GRX500", active, 30 s (fed by the `watchdogd` kthread and ap_watchdog.sh). wdt1/2 inactive, 3 s. There is no watchdog in U-Boot.
- Power: PoE on the PoE/LAN port (eth0_4 side).

## 9. Open questions
1. Exact DDR size (256 or 512 MiB) and the use of 0x28000000–0x2E000000 (MPE/CBM?). Needs the chip marking or a controller register read.
2. (settled) SPI NOR = Winbond W25Q128.
3. Identity of the "S0403N02 SLMQ3" chip (SoC or WAV654).
4. Which SSO LEDs are really wired.
5. (settled) 5 GHz calibration = the same cal_wlan0.bin (two bands) + firmware calibration.
6. (settled) wlan0 and wlan2 are both on 0000:01:00.0; 0001:01:00.0 = second link of the same chip.
