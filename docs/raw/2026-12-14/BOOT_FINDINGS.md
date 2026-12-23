# i29: boot log captured right after a reboot (2026-12-14 22:43–22:45)

> Raw notes of 2026-12-14, kept as taken. Later measurements supersede two points: the RAM is **128 MiB** (2026-12-16, `docs/history/LIVE_READONLY_2026-12-16.md`), and the CPU is **2 cores × 2 threads** (4 VPEs: Linux uses 3, the fourth runs the PPA firmware).

The reboot was requested by the owner (`ssh i29 reboot` at 22:43:30). SSH came back at 22:44:40. dmesg was captured at uptime 40.9 s (1128 lines, complete from [0.000000]), plus logread and a second dmesg at uptime 78.6 s.
Only read commands after the reboot. The last 3 bytes of the MACs are masked in the saved files.
Files: dmesg_early.txt, dmesg_60s.txt, logread_early.txt, live_early.txt (meminfo, iomem, cmdline).

## 1. SPI flash: identified
```
[    2.631461] m25p80 spi32766.1: w25q128 (16384 Kbytes)
[    2.700500] Lantiq SoC SPI controller rev 9 (TXFS 32, RXFS 32, DMA 1)
```
→ **Winbond W25Q128** (128 Mbit / 16 MiB SPI NOR). Confidence: high.

## 2. RAM
```
[    0.000000] User-defined physical RAM map:
[    0.000000]  memory: 08000000 @ 20000000 (usable)
[    0.000000] cma: Reserved 32 MiB at 0x25c00000
[    0.000000] Memory: 87656K/131072K available (5078K kernel code, ... 10648K reserved, 32768K cma-reserved)
[    0.745688] [cbm] { init_cbm_basic : 933 }PHY ADDR STD 0x25c00000
[    0.751780] [cbm] { init_cbm_basic : 934 }PHY ADDR JBO 0x26e00000
```
- "User-defined" means the map comes from `mem=128M@512M` (U-Boot). The kernel does not probe the RAM, so **the log does not reveal the real DDR size**.
- The CBM network buffers (STD 0x25c00000, JBO 0x26e00000) and the Wi-Fi calibration buffer (dma 0x231E0000) are all **inside** the 128 MiB, in the CMA area. Nothing is placed above 0x28000000.
- Answer to "why probably 256?": the only hard fact is that U-Boot hard-codes 224 MiB (initdram → 0x0e000000, env mem=224M). DDR chips come in power-of-two sizes, so it is **≥ 256 MiB**. But 512 MiB cannot be ruled out: the DTB's 480 MiB = 512 − 32 MiB of the Intel reference board. **"Probably 256" was too strong. The honest statement is "256 or 512 MiB, unknown".** The DDR chip marking would settle it.

## 3. CPU
```
[    0.000000] SoC: GRX500 rev 1.2
[    0.000000] CPU0 revision is: 0001a120 (MIPS interAptiv (multi))
[    0.000000] VPE topology {2,2} total 4 / Detected 3 available secondary CPU(s)
[    0.000000] Primary I/D cache 32kB 4-way; MIPS secondary cache 256kB, 8-way
[    0.268463] Brought up 3 CPUs
[    2.811121] of: dev_pm_opp_of_cpumask_add_table: failed to get cpu3 device   (cpu3 = MPE)
[   16.578889] [ltq_mpe_hal_drv] mpe_hal_run_fw: Starting cpu ... MPE HAL Run FW success
```
- EVA 1 GB enabled. Linux runs on 3 VPEs; the 4th runs the MPE firmware (hardware acceleration).
- The watchdog reports cpu_clk=800000000: the CPU runs at **800 MHz** at boot. The 1 GHz seen in the clock tree is the PLL output.

## 4. Wi-Fi WAVE600: single chip, dual PCIe, a single calibration for both bands
```
[MTLKD] PCIE bus ChipVersion:A1 ChipID is:0x0910
mtlk0(_eeprom_parse): EEPROM info: ver 0x0600, cal_file_type Operational, device_id 0x0910, header size 40, data size 2048
mtlk0(mtlk_cis_data_parse): EEPROM Card ID: type 0x61, revision 0x45 (E)
RSSI CIS found ant_mask 0x05, freq 2442, band 1   /   ant_mask 0x0A, freq 5570, band 0
EEPROM: TX antennas number 4, mask 0x0F ; PSDB: TX/RX antennas number 4/4
EEPROM supported bands: 2.4 - Yes, 5.2 - Yes, 6.0 - NO
mtlkW(mtlk_cis_data_parse:598): EEPROM contain TPC data for two bands
band_cfg_sys_mode: WAVE_HW_RADIO_BAND_CFG_DB_2x2 ... HW supports max VAPs 16 max STAs 254
_wave_hw_dual_pci_mode_set: dual PCI mode ON
Request Firmware ('cal_wlan0.bin') / ('PSD.bin') / ('ap_ram_gen6b_wrx_600b_real_phy.bin') / tx_sender / host_interface_gen6b_dc_mode0
mtlk_hw_send_cal_rfic_data: RFIC calibration data missing   (x2, then "Pre-calibration ... succeeded")
Calibration for RadioID 0 succeeded ; Calibration for RadioID 1 succeeded
CoC power mode TX2xRX2
```
- **Chip 0x0910 rev A1, card type 0x61 rev E**: a single WAVE600 in **dual-band 2×2 + 2×2 mode** (4 antennas: 0 and 2 for 2.4 GHz, mask 0x05; 1 and 3 for 5 GHz, mask 0x0A), connected over **two PCIe links ("dual PCI mode ON")**.
- **The "missing cal_wlan2.bin" mystery is solved:** the driver only ever asks for `cal_wlan0.bin`, and that single 2048-byte file contains the TPC (power) data **for both bands**. cal_wlan2.bin is never requested. This is normal for a single dual-band chip.
- "RFIC calibration data missing" is a warning: the RFIC data is not in the file, so the firmware runs its own offline/online calibration (algo masks 0xffffffff), and it succeeds for both radios.
- Confidence: high.

## 5. Ethernet / switch
```
phy-xrx500 1c003c00.phy-xrx500: booting GPHY0..GPHY4 firmware for GRX500
eth0_1..eth0_5: attached PHY [Lantiq XWAY VR9 GPHY 11G v1.4] (phy_addr=0:02..0:06, irq 269..273)
eth1: attached PHY [Lantiq XWAY VR9 GPHY 11G v1.4] (phy_addr=1:01, irq=273)
xrx500-eth ... eth1: Link is Up - 1Gbps/Full - flow control rx/tx   (t=21.66 s)
libphy: gswitch_mdio: probed (x2)
```
- 5 internal GPHYs, "XWAY VR9 GPHY 11G v1.4" (ID 0xd565a409).
- **eth0_5 (L 0:06) and eth1 (R 1:01) share IRQ 273.** This suggests the **same physical GPHY4 is muxed** either to GSWIP-L port 6 or to GSWIP-R port 1 (WAN). The Livebox socket is therefore GPHY4, routed to GSWIP-R in "ANYWAN" mode. U-Boot configures neither GSWIP-L port 6 nor GSWIP-R, which is consistent with the failed live test. Confidence: medium.

## 6. Watchdog, thermal
```
grx500wdt 12000000.watchdog: [grx500wdt_probe]:[402] cpu_clk=800000000
grx500wdt: WDT reset is Bit31, RCU_IAP_WDT_RST_STAT=0x72c00008 / Not WDT reset.
grx500wdt: H/w Watchdog Timer: (max 5) (nowayout= 0)
ltq_thermal ... ltq_thermal_probe: is done
```
The watchdog is started by Linux (procd, "- watchdog -"). The cause of the previous reset is readable (here "Not WDT reset").

## 7. Minor errors / warnings (harmless)
- `Unable to get node cqm for prx300-cqm` (driver for another SoC).
- `MODULE ppa_api_directpath_init failed`.
- `setup_DMA_channel failed to open chan` (x2).
- `Failed dp_subif_lookup: loopdev0 / br-lan`.
- `wlan0/wlan2: can't register multicast callback`.
- RFIC calibration data missing (see §4).
None is blocking.

## 8. Not obtained
- Real DDR size: the kernel does not probe it.
- U-Boot version: not passed (`ubootver=` empty in the cmdline).
- PCIe link speed/width: not printed; sysfs current_link_* is empty on 4.9 for this driver.
