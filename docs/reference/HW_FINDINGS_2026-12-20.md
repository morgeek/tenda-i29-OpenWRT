# Read-only hardware findings, 2026-12-20 (Tenda i29 V1.0)

Sections 1-15 were captured read-only on the live stock-kernel router (`4.9.206`, Intel UGW `19.07.1`) and offline from the local backup (`mtd5.bin`, `cal_wlan0.bin`). Zero writes were made to the router; no vendor binary, MAC address, serial number, or raw calibration byte is stored in Git. From section 16 on, everything was run on the Linux 6.12 system of this project, from RAM, then installed in flash behind the boot guard: `6.12.112` up to section 53 (OpenWrt `25.12.6`, then `25.12.7`), `6.12.122` from section 54 on. A later section wins over a former one.

## 1. Full 21-register SoC probe (`tools/hwtest/soc_ids.sh`)

Date: `Sun Dec 20 11:21:16 UTC 2026` (`/usr/sbin/mem -d -s 0x... -r 1 -u`, read-only display mode).

| Address | Value | Name | Note |
|---|---|---|---|
| `0x12300000` | `0x00080201` | `GCR_CONFIG` | |
| `0x12300008` | `0x12300000` | `GCR_BASE` | |
| `0x12300030` | `0x00000600` | `GCR_REV` | |
| `0x12300060` | `0x123f0001` | `GCR_CUSTOM_BASE` | |
| `0x12300080` | `0x12320001` | `GCR_GIC_BASE` | |
| `0x12300088` | `0x12310001` | `GCR_CPC_BASE` | |
| `0x12300090` | `0xa0000000` | `GCR_REG0_BASE` | |
| `0x12300098` | `0xf8000003` | `GCR_REG0_MASK` | |
| `0x123000d0` | `0x00000001` | `GCR_GIC_STATUS` | |
| `0x123000f0` | `0x00000001` | `GCR_CPC_STATUS` | |
| `0x12302010` | `0x00000001` | `GCR_CL_CONFIG` | |
| `0x12320000` | `0x081f0003` | `GIC_SH_CONFIG` | Bit 27 confirmed set on this i29 |
| `0x12320020` | `0x00000300` | `GIC_SH_REVISION` | |
| `0x12328000` | `0x0000001e` | `GIC_VL_CTL` | |
| `0x1f107344` | `0x20020713` | `MPS_CHIPID` | |
| **`0x16c80100`** | **`0x00000001`** | **`PINMUX_32_MDIO_R`** | **N1 resolved:** Tenda sets pin 32 to mux function `1` (`mdio_r`) for `LAN0` (right switch) |
| **`0x16c80104`** | **`0x00000001`** | **`PINMUX_33_MDIO_R`** | **N1 resolved:** Tenda sets pin 33 to mux function `1` (`mdio_r`) for `LAN0` (right switch) |
| `0x16c80128` | `0x00000000` | `PINMUX_42_MDIO_UBOOT` | Set by U-Boot `config_mdio_gpio` |
| `0x16c8012c` | `0x00000000` | `PINMUX_43_MDIO_UBOOT` | Set by U-Boot `config_mdio_gpio` |
| **`0x16200120`** | **`0x1ef27fe4`** | **`CGU_GATES_1`** | **K3 confirmed:** exact live clock gate mask |
| **`0x16200130`** | **`0x02020002`** | **`CGU_GATES_2`** | **K3 confirmed:** exact live clock gate mask |

## 2. `ltq_swreset` resolved: unbound leftover DT node

- Decompressed stock kernel from local `mtd5.bin` (`uImage`, `ih_comp=3`, LZMA alone `6d000080...`, uncompressed `7,054,367 B`): the only `swreset` strings are in the appended device tree (`\x01ltq_swreset`, `lantiq,ltq_swreset`, `swreset_pin`, `swreset_bit`).
- Live kernel check: `grep -i swreset /proc/kallsyms` returned **nothing**.
- `/sys/devices/platform/ltq_swreset/` has **no `driver` symlink** (`modalias`: `of:Nltq_swresetT<NULL>Clantiq,ltq_swreset`).
- **Conclusion:** `ltq_swreset` has no driver bound in Tenda's stock `4.9.206` kernel on the i29 V1.0. Nothing needs to be ported to Linux `6.12`.

## 3. Live GPIO snapshot (`/sys/kernel/debug/gpio`)

- `gpiochip2` (`424–447`, `16d00000.ssogpio`, `intel-sso-gpio`):
  - `out hi`: `424, 425, 426 (usb0_vbus), 428–435, 439, 442–447`
  - `out lo`: `427 (usb1_vbus), 436, 437, 438, 440, 441`
- `gpiochip1` (`448–479`, `16c80000.pinctrl`):
  - `gpio-450` (offset 2, `reset`): `in hi` (reset button)
  - `gpio-451` (offset 3): `out lo`
  - `gpio-452` (offset 4): `out hi`
  - `gpio-459` (offset 11, `reset`): `out hi`
  - `gpio-477` (offset 29, `reset`): `out hi`
- `gpiochip0` (`480–511`, `16c80000.pinctrl`): no lines claimed.

## 4. Real i29 Wave600 calibration check (`tools/wav600_cal_check/check.py`)

Both `PSD.bin` (`108,828 B`) and `cal_wlan0.bin` (`2,048 B`, from `/tmp/wlanconfig/cal_wlan0.bin`) were kept strictly off-Git in the private backup folder (`chmod 0600`). `/lib/firmware/cal_wlan2.bin` points to a non-existent `/tmp/wlanconfig/cal_wlan2.bin` (both radios share `cal_wlan0.bin`).

Output of `python3 tools/wav600_cal_check/check.py cal_wlan0.bin` (run on macOS against the live file):

```text
Calibration file: 2048 bytes
Linux 6.12 driver (wave600_wifi): accepted
MaxLinear driver (iwlwav-dev):    accepted
  2.4 GHz: TX power 6 entries, antennas 0,2; RX 51 bytes
  5 GHz: TX power 40 entries, antennas 1,3; RX 80 bytes
Both drivers keep exactly the same values.
RESULT: PASS
```

## 5. Live Device Tree: timers, DMA & Ethernet `phy-mode`

- **`GPTC` interrupts** (both controllers use trigger `0x01`, `IRQ_TYPE_EDGE_RISING`):
  - `gptc@b00000`: IRQs `118` (`0x76`), `120` (`0x78`), `122` (`0x7a`)
  - `gptc@300000`: IRQs `160` (`0xa0`), `162` (`0xa2`), `164` (`0xa4`)
  - Live `/proc/interrupts`: `gptc_event0` (GIC `167`), `gptc_event1` (GIC `125`), `gptc_event2` (GIC `169`) actively ticking on CPUs 0–2 (`30M+` each).
- **`DMA` nodes** (`ssx0/1/2/4`): all 6 active nodes use trigger `0x04` (`IRQ_TYPE_LEVEL_HIGH`). `ssx0@1E000000/dma@400000` is `disabled`.
- **Ethernet `phy-mode`**: all 7 interfaces under `ssx0@1E000000/eth@a00000/` use `rgmii`.

## 6. Wave600 PCIe topology, `wifi_disable_0..2` & `PSD.bin` header

- **`ssogpio@d00000/ssoled/wifi_disable_*`**:
  - `wifi_disable_0` (`wifi0:green`): `intel,led-pin = 12` (`0x0c`), `intel,sso-brightness = 0`
  - `wifi_disable_1` (`wifi1:green`): `intel,led-pin = 16` (`0x10`), `intel,sso-brightness = 0`
  - `wifi_disable_2` (`wifi2:green`): `intel,led-pin = 17` (`0x11`), `intel,sso-brightness = 0`
- **PCIe active links**:
  - `0000:01:00.0` (`8086:09d0`, `mtlk`, IRQ `265`, GIC `159` `pcie_ir0`): BAR0 `0xb8000000–0xb9ffffff` (`32 MiB`)
  - `0001:01:00.0` (`8086:09d0`, `mtlk`, IRQ `266`, GIC `56` `pcie_ir1`): BAR0 `0xb4000000–0xb5ffffff` (`32 MiB`)
- **`PSD.bin` header** (`108,828 B`, kept off-Git): byte 0 = `0x85` (`133`), magic `0x5555aaaa` at offset `12` (matches T38 expected version `133`).

## 7. Live clock gates & loaded kernel modules (`4.9.206`)

- **`clk_summary` gates**:
  - **ON (`1`)**: `gate_pcie0`, `gate_pcie1`, `gate_gswip`, `gate_pae`, `gate_toe`, `gate_eip97`, `gate_urt` (count `2`), `gate_gptc0`, `gate_gptc1`, `gate_sso`, `gate_spi0`, `gate_dma0`.
  - **OFF (`0`)**: `gate_pcie2`, `gate_gptc2`, `gate_spi1`.
  - **Frequencies**: `pcieclk = 100 MHz`, `gswipclk = 333.33 MHz`, `paeclk = 250 MHz`.
- **`/proc/modules`**: `137` modules loaded. Largest: `mtlk` (`1.32 MiB`), `ltq_crypto` (`576 KiB`), `mac80211` (`427 KiB`), `ppa_api` (`387 KiB`), `cfg80211` (`254 KiB`), `mtlkroot` (`248 KiB`), `directpath_dp_xrx500` (`189 KiB`), `ltq_tmu_hal_drv` (`175 KiB`).
- Note: `sch_pie` (`4.4 KiB`) is already loaded on stock `4.9.206`.

## 8. Wave600 PCIe configuration space (first 64 bytes)

| Device | Vendor:Device / Subsys | Class | BAR0 | IRQ line / pin | Cap ptr |
|---|---|---|---|---|---|
| `0000:00:00.0` (bridge 0) | `1bef:0030` | `0x060400` | — | `0x09` / `INTA#` | `0x40` |
| `0000:01:00.0` (Wave600 #0) | `8086:09d0` / `8086:0000` | `0x0d8000` | `0xb8000000` (`32 MiB`) | `0x09` / `INTA#` | `0x40` |
| `0001:00:00.0` (bridge 1) | `1bef:0030` | `0x060400` | — | `0x0a` / `INTA#` | `0x40` |
| `0001:01:00.0` (Wave600 #1) | `8086:09d0` / `8086:0000` | `0x0d8000` | `0xb4000000` (`32 MiB`) | `0x0a` / `INTA#` | `0x40` |

## 9. SPI NOR flash & MTD erase geometry

- Chip: `spi32766.1`, `jedec,spi-nor`, **`16 MiB`**, uniform **`64 KiB` erase blocks** (`erasesize=65536`, `flags=0xc00`).
- Partition offsets & sizes confirmed: `uboot` (`0x0`, `512 KiB`), `ubootconfigA` (`0x80000`, `128 KiB`), `ubootconfigB` (`0xa0000`, `128 KiB`), `calibration` (`0xc0000`, `256 KiB`), `kernel` (`0x100000`, `2 MiB`), `rootfs` (`0x300000`, `12 MiB`), `rootfs_data` (`0xd00000`, `3 MiB`), `res` (`0xf00000`, `1 MiB`).

## 10. U-Boot environment (`mtd2.bin` / `mtd3.bin`, parsed offline)

No MAC addresses, serial numbers, passwords, or PIN codes recorded.

- `92` env variables total; `ubootconfigA` (`mtd2`, byte4 `0x12`) and `ubootconfigB` (`mtd3`, byte4 `0x03`) differ (redundant U-Boot env).
- Confirmed recovery commands:
  - `update_kernel`: `if tftp ${loadaddr} ${tftppath}uImage;then sf probe 1; sf erase 100000 200000; sf write 80800000 100000 ${filesize};else echo Image not Found !!;fi`
  - `update_rootfs`: `if tftp ${loadaddr} ${tftppath}rootfs;then sf probe 1; sf erase 300000 C00000; sf write 80800000 300000 ${filesize};else echo Image not Found !!;fi`
  - `update_fullimage`: `if tftp ${loadaddr} ${tftppath}fullimage.img;then sf probe 1; sf erase 100000 E00000; sf write 80800000 100000 ${filesize};else echo fullimage.img not Found !!;fi;reset`
- Key defaults (as stored in the flash environment; the running U-Boot ignores it except `ethaddr` and uses its built-in `ipaddr=192.168.2.1` / `serverip=192.168.2.2`): `loadaddr=0x80800000`, `ipaddr=192.168.1.1`, `serverip=192.168.1.66`, `bootdelay=5`, `baudrate=115200`, `console=ttyLTQ0`.
- Factory typos noted: `gatewayip=192.162.1.1` and `update_bootcore` uses `sf wrtie`.

## 11. Live thermal, CPUfreq & Ethernet state

- `thermal_zone0` (`cpu-thermal`): `86.2 °C`, `trip0 = 115 °C`, `trip1 = 125 °C`.
- `cpufreq`: `150 / 600 / 800 MHz`, `conservative` @ `600 MHz`.
- Ethernet: `eth1` (`LAN0` PoE) `up` `1000/full` (`carrier=1`), `eth0_4` (`LAN1`) `down` (`carrier=0`, unplugged).

## 12. Cross-check against Linux `6.12` (`research/kernel-6.12/grx500_tenda_i29.dts`)

- **`ltq_swreset`**: confirmed unbound in stock `4.9.206` → no driver needed on `6.12`.
- **`N1` (`PINMUX_32/33_MDIO_R = 0x1`)**: exact mux value recorded if `LAN0` lacks link on `6.12` (later result, [§18](#18-extended-live-612112-tests-crash-decode--parity-audit-2026-12-20): `lan0` links at 1 Gb/s without it, so N1 is not needed).
- **`GPTC` (`0x01` edge rising)** & **`phy-mode` (`rgmii` on all 7 stock nodes vs `gmii` on `lan1` in DTS)**: both already covered by the `S1` variant images; no unverified blind edit made before RAM boot.
- **Wave600 calibration (`cal_wlan0.bin`)**: `RESULT: PASS` on both `wave600_wifi` (`6.12`) and `iwlwav-dev`. `PSD.bin` version `133` matches `T38`.

## 13. Stock kernel module ELF analysis (5 priority 1 & 2 modules, offline)

Analyzed offline from `/lib/modules/4.9.206/` (binaries kept strictly off-Git in private backup folder, `chmod 0600`):

| Module | Size | Verified role (ELF symbols & `.rodata`) | Linux `6.12` impact |
|---|---|---|---|
| `secure_service_driver.ko` | `9.0 KiB` | Char-device crypto wrapper (`sse_ioctl`, `sse_poll`, `Encrypt`/`Decrypt`). No SoC or Wave600 unlock role. | **Nothing to port.** |
| `xrx500_phy_fw.ko` | `11 KiB` | Reads `intel,syscon` / `cgu` / `chipid` / `aspa`, loads FW via `request_firmware` + `dmam_alloc_coherent`, drives `reset_control`, exports `is_xway_gphy_fw_loaded`. | Confirms GPHY FW must be present before Ethernet probe. |
| `ltq_eth_drv_xrx500.ko` | `36 KiB` | Depends on `xrx500_phy_fw`; uses `of_get_phy_mode`, `of_phy_connect`, `cbm_turn_on_DMA_p2p`, `dp_register_dev_ext`, `gsw_get_swcore_ops`/`mac_ops`. **No `pinmux` calls.** | Confirms **`PINMUX_32/33 = 0x1` (`N1`)** comes from pinctrl/platform init, not the Ethernet driver. |
| `directpath-dp-xrx500.ko` | `9.7 KiB` | Glue between `ppa_drv_directpath_*` and `dp_*` / `tmu_hal_*`. | **Obsolete on `6.12`** (standard stack + `flow_offloading_hw`). |
| `dc_mode-hw.ko` | `30 KiB` | DirectConnect mode 0 (`cbm_get_wlan_umt_pid`, `ltq_umt_*`, `ltq_request_dma`, `ltq_dma_chan_desc_alloc`, `gsw_api_kioctl`). | **UGW `4.9`-only**: `wave600_wifi` uses PCIe/`mac80211` directly on `6.12`. |




## 14. `mtlk.ko` offline metadata (`1,730,044 B`, off-Git)

- **Depends**: `mac80211`, `cfg80211`, `mtlkroot`, `compat`, `directconnect_datapath`.
- **Module parameters**: `dual_pci`, `band_cfg_sys_mode`, `fastpath`, `rx_ring_size`, `tx_ring_size`, `mgmttx_en`, `panic_on_fw_error`, `disable_11d_hint`, `ahb_off`, `bcl`, `loggersid`, `interface_index`, `dut`, `ap`.
- **Firmware naming**: `cal_wlan%d.bin`, `rx_handler_%s[_dc_mode0..3].bin`, `tx_sender_%s[_dc_mode0..3].bin`.
- **Key dual-PCI / antenna / TX-power symbols**: `_wave_hw_dual_pci_mode_set`, `_mtlk_coc_set_antennas`, `wave_radio_antenna_set`, `wave_hw_cdb_antenna_cfg_req`, `mtlk_hw_send_hdk_antennas_config`, `core_cfg_set_tx_power_limit`, `_mtlk_core_set_tx_power_limit_offset`.

## 15. Verified UART `J1` pinout & `B1` U-Boot register diff

Pads by position: GND next to the `J1` marking; 3.3 V = the square pad at the other end, never connected; TX next to the square pad; RX next to GND. This section numbers the pads from the square pad (pad 1 = 3.3 V); older documents number them from the `J1` marking (pad 1 = GND).

Location: bottom edge of front PCB (`10049638 V1.0`), between inductors `100` (left) and `4R7`/`L72` (right), ~1 cm right of `TP5` (`3V3`) and `TP31` (`GND`). Parameters: **`115200 8N1`**, **`3.3 V` TTL only**.

| Pin | Pad | Function (i29 `J1`) | USB-UART adapter (`3.3 V` TTL) |
| :---: | --- | --- | --- |
| **1** | **Square** (near `100` / `C292`) | **`3.3 V`** (linked to `TP5`) | **Leave empty (do NOT connect)** |
| **2** | Round (middle) | **`TX`** (i29 → PC) | Adapter **`RX`** |
| **3** | Round (middle) | **`RX`** (PC → i29) | Adapter **`TX`** |
| **4** | Round (next to `J1` label) | **`GND`** (linked to `TP31`) | Adapter **`GND`** |

```text
Tenda i29 V1.0 — Header J1 (115200 8N1, 3.3 V TTL)
(front PCB 10049638 V1.0, between inductors 100 and 4R7)

  [inductor 100]
  [1] ■  3.3 V  <── DO NOT CONNECT (linked to TP5)
  [2] ○  TX     ───► Adapter RX
  [3] ○  RX     ◄─── Adapter TX
  [4] ○  GND    ───  Adapter GND (linked to TP31)
    "J1"  [inductor 4R7]
```

Confirmed live at `GRX500 #` prompt (`U-Boot 2016.07-INTEL-v-3.1.177`, flash **Winbond `W25Q128BV`** `manuf ef / jedec 4018`, internal PHY FW **`0x8548`**):

| Register | Address | Under U-Boot (`md.l`) | Under Tenda Linux (`4.9.206`) | Note |
| --- | --- | :---: | :---: | --- |
| `PINMUX_32_MDIO_R` | `0x16c80100` | **`0x00000000`** | **`0x00000001`** | **N1 proven:** U-Boot does NOT enable pin 32 (`LAN0`) |
| `PINMUX_33_MDIO_R` | `0x16c80104` | **`0x00000000`** | **`0x00000001`** | **N1 proven:** U-Boot does NOT enable pin 33 (`LAN0`) |
| `PINMUX_42_MDIO_UBOOT` | `0x16c80128` | **`0x00000001`** | **`0x00000000`** | Enabled by U-Boot for `LAN1`, cleared by Tenda Linux |
| `PINMUX_43_MDIO_UBOOT` | `0x16c8012c` | **`0x00000001`** | **`0x00000000`** | Enabled by U-Boot for `LAN1`, cleared by Tenda Linux |
| `CGU_GATES_1` | `0x16200120` | `0x1ef27fe4` | `0x1ef27fe4` | Identical (clocks already enabled by U-Boot) |
| `CGU_GATES_2` | `0x16200130` | `0x02020002` | `0x02020002` | Identical |
| `GIC_SH_CONFIG` | `0x12320000` | `0x081f0003` | `0x081f0003` | Identical |
| `MPS_CHIPID` | `0x1f107344` | `0x20020713` | `0x20020713` | Identical |

## 16. First real Linux `6.12.112` / OpenWrt `25.12.6` RAM boot on i29 V1.0 (2026-12-20)

Zero flash writes (read-only RAM image `i29-ram.bin`, `5,970,862 B`, CI run `50616925818`, commit `1339c04`, SHA-256 `2becc735ed8b9146de6c9ed08993c41b6a551812a301d720cea2ea59277cd761`).

- **TFTP transfer (`GRX500-Switch`, `LAN1`)**: `998 KiB/s`, `5,970,862 B` (`done`).
- **Kernel & SMP**: `Linux version 6.12.112` (`OpenWrt 25.12.6 r33311-981c978eff`, GCC `14.3.0`), **`4/4` CPUs UP** (`gptc_clockevent_0..3` ticking on CPUs 0–3).
- **Console & SSH**: `root@OpenWrt:~#` on `J1` (`115200 8N1`); **`SSH root@192.168.2.1` OK** on first try.
- **Ethernet (`lan1`)**: `up`, **`1000 Mbps`**, `ping 192.168.2.1` → `0.0%` loss (`0.845 / 1.384 / 1.695 ms`). `lan0` `down` (no cable / `N1` pinmux check next).
- **Services & UI**: `rpcd`, `dropbear`, `uhttpd`, `i29prod` running; `ubus` exposes `i29pro`, `i29prod`, `ax50.hwmon`, `hostapd`, `wpa_supplicant`; **`http://192.168.2.1/pro/` → HTTP `200` in `14.8 ms`**.
- **SPI NOR flash (`W25Q128BV`, bit-exact SHA-256 match vs `4.9.206` backup)**:
  - `uboot` (`mtd0ro`): `b73429de9a51c2d5dbfea75162a032ce4cccea0a2a8d67b6968c9ea463d32117` ✅
  - `ubootconfigA` (`mtd1ro`): `d5c3617f5ea9844555579d465b6253f318baf250e764435d639f84a9d90bfb0c` ✅
  - `ubootconfigB` (`mtd2ro`): `21523f5a6f296e61c8c6bdfa16540f3c82d98d0799f75fa69a42fda03eb0c258` ✅
  - `calibration` (`mtd3ro`): `998486dd0f1b2521ea9fa6fc4ba0275bde16adaa25e37035e3611220b01a84e5` ✅
- **Wave600 dual-PCI probe (without `i29-wifi.cpio`)**:
  - `0000:01:00.0`: `Chip ID 0x0910`, `Rev 0x0009`, `gen6b`, `eFuse AFE` trimmed, **`LCPLL locked in 0 ms`**, **640 MHz Fast LCPLL (`Milestone 1 PASS`)**; stopped at missing `ap_ram_gen6b_wrx_600b_real_phy.bin` (expected before `i29-wifi.cpio` boot).
  - `0000:03:00.0`: `AUX data endpoint parked (dual-PCI data port, no firmware)`.
- **Memory & temperature**: `MemTotal 96,684 KiB`, `MemFree 62,676 KiB`, `MemAvailable 38,732 KiB`; `hwmon0` (`grx500`) **`53.0–56.1 °C`** (no radios up).
- **Clean `dmesg`**: zero oops, zero panic, zero timeout; full `1,262`-line `i29-report` saved off-Git.

## 17. First real Wave600 Wi-Fi 6 bring-up on Linux `6.12.112` (2026-12-20)

Loaded `i29-ram.bin` + `i29-wifi.cpio` (`9` verified vendor firmware files, `1,866,752 B`, SHA-256 `efbb9529ea912c0de0d5d8b986990d45e297ac60a77c15bb7b29c8bfcff5d403`, kept off-Git) at `0xa5000000` (`rd_start=0x65000000 rd_size=0x1c7c00`):

- **Milestone 1 PASS**: `LCPLL locked in 0 ms`, `640 MHz Fast LCPLL`.
- **Milestone 2 PASS**: `FW_WLAN6.1.1.72_CAE_20201204_054229` staged (`ap_ram`, `tx_sender`, `host_interface_gen6b_dc_mode0`, `rx_handler`); ARC CPUs released (`LM0/LM1/UM = 0x6`); **CHI handshake `0xBEADFEED` verified**; Mailbox IPC on IRQ `38`.
- **One gap spotted & verified live**: `wave600_wifi` stopped at `cal_wlan0.bin not found (-2)` (`research/kernel-6.12/port/apply.sh` patches `lib/preinit/15_extract_wifi_caldata.sh` for `tenda,i29`, so verify on the next boot why `cal_wlan0.bin` was missing when `wave600_wifi` probed at `t=17.8s`). After placing `cal_wlan0.bin` (`2,048 B`) in `/lib/firmware/` and running `rmmod wave600_wifi && modprobe wave600_wifi`:
  - **PSDB**: `23` tables loaded and confirmed by firmware.
  - **Milestone 4 PASS**: Radio 0 `20 MHz` + `40 MHz` RF calibration `status: 0x00000000`; Radio 1 `20 MHz` RF calibration completed successfully.
  - **Both AP interfaces registered**:
    - `phy#0`: **`wlan0`** (`type AP`, `txpower 20.00 dBm`, `2.4 GHz`)
    - `phy#1`: **`wlan1`** (`type AP`, `txpower 23.00 dBm`, `5 GHz`)
  - `0000:03:00.0`: `AUX data endpoint parked (dual-PCI data port, no firmware)`.
  - Minor diagnostic note: `diag: GET_MAC_VERSION send failed: -122`.
- **Live dual-band AP beacons (`uci` + `hostapd` + `country=FR`)**:
  - **`i29-612-2g`** (`phy0-ap0`, ch `1`, `HE20`, `20.00 dBm`, antennas `0x05`) started cleanly and was visible on a phone.
  - **`i29-612-5g`** (`phy1-ap0`, ch `36`, `HE80`, `23.00 dBm`, antennas `0x0a`) started cleanly and was visible on a phone.
  - Non-blocking note: `Radio 1 HE_MU_OPERATION (0x047A) enable=1 failed: -122`.
- **Real client connect attempt**: phone saw both SSIDs but could not join; shortly after, the RAM system **rebooted cleanly back to stock `4.9.206`** (via `panic=3`, zero flash damage). **Next step:** capture live UART (ideally with `i29-ram-debug.bin` / `KALLSYMS`) while tapping Connect on the phone to pinpoint the exact fault line (and/or test Plan B `i29-wifi-b.cpio`).
- **Exact crash trace captured live on `J1` (2026-12-20 retry, `panic=10`, full log off-Git `uart_wifi_crash.log`)**:
  ```text
  [   89.423586] ==================== MIPS CM2 BUS ERROR ====================
  [   89.428856] CPU0 epc=63bc670c badvaddr=60590000 is_fixup=0
  [   89.453990] Data bus error, epc == 63bc670c, ra == 63bc66f0
  [   89.459525] Oops[#1]:
  [   89.461776] CPU: 0 UID: 0 PID: 0 Comm: swapper/0 Tainted: G           O       6.12.112 #0
  [   89.524492] epc   : 63bc670c 0x63bc670c [wave600_wifi@5d409497+0x15000]
  [   89.531059] ra    : 63bc66f0 0x63bc66f0 [wave600_wifi@5d409497+0x15000]
  [   89.541772] Cause : 1080001c (ExcCode 07)
  [   89.733322] Code: 3c034000  00622021  8c840030 <7c840640> 108001cb  00008825  24630048  00431021  90440001
  [   89.749053] Kernel panic - not syncing: Fatal exception in interrupt
  ```
  - **Root cause clue**: `ExcCode 07` (**Data Bus Error**) in **interrupt context** inside **`wave600_wifi`** (`lw $a0, 0x30($a0)` followed by `ext $a0, $a0, 25, 1` / `if (val & BIT(25))`).
  - **Also confirmed**: `mtd4.bin` (`calibration`) **does** contain `wlanconfig.gz` at root — check why `/lib/preinit/15_extract_wifi_caldata.sh` skipped creating `/lib/firmware/cal_wlan0.bin` at boot (`dd bs=64k count=4` / `tar -xzf` in preinit).

## 18. Extended live `6.12.112` tests, crash decode & parity audit (2026-12-20)

All tests executed on RAM-only `OpenWrt 25.12.6 / Linux 6.12.112` (`i29-ram.bin`, commit `1339c04`). Full raw logs kept off-Git in `~/i29-backups/backup-20261220-002033/live-6.12-dump/`.

- **Live Wave600 client-connect crash decoded (`wave600_dma.c:537–543`)**:
  - `ExcCode 07` Data Bus Error in interrupt context (`epc=0x63bc670c`, `badvaddr=0x60590000`, `lw a0, 0x30(a0); ext a0, a0, 25, 1`).
  - Fix opened in **PR #57** (`0007-wave600-validate-rx-payload-addr.patch`): guards `payload_addr` span with `pfn_valid()` and logs rejected descriptors.
- **`15_extract_wifi_caldata.sh` root cause found**: sourced only `/lib/functions/system.sh`, missing `/lib/functions.sh` (`board_name` / `find_mtd_part` undefined). Verified live that with `/lib/functions.sh`, `board=tenda,i29` and `mtd_cal=/dev/mtdblock3` resolve and extract `wlanconfig.gz` (`563 B`) → `cal_wlan0.bin` (`2,048 B`). Fix included in **PR #57**.
- **Antenna control (`0006-wave600-active-antennas.patch`) PASS**:
  - `phy0` (`2.4 GHz`): `0x5 → 0x1 → 0x5` ✅
  - `phy1` (`5 GHz`): `0xa → 0x2 → 0xa` ✅
  - `PSDB: HDK antenna configuration confirmed by firmware`, `RSSI calibration data accepted`.
- **Wi-Fi 6 `160 MHz` capability**: `phy1` (`5 GHz`) exposes `HE40/HE80/HE160`, `VHT 160 MHz`, `LDPC`, `STBC`, `MCS 0–11`, `Max MPDU 11454`.
- **Full SPI NOR read check**: `mtd0ro..mtd8ro` (`9/9` partitions) read cleanly to EOF (`8, 2, 2, 4, 224, 32, 192, 55, 16` × `64 KiB` blocks, zero errors).
- **Hardware controls PASS**:
  - `cpufreq`: live switch `800 → 600 → 150 → 800 MHz` OK (`temp 62.5–67.1 °C`).
  - `leds`: `green_led` + `red_led` writable & restored (`green=1, red=0`).
  - `reset` button hooks present under `/etc/rc.button/`.
- **Segmentation & firewall**: `VLAN 802.1Q` (`br-lan.99`) **OK**; `nftables` (`iifname "br-lan.99" oifname "br-lan" drop`) **OK**.
- **Local `LAN1` throughput benchmark (`128 MiB`, `dd | nc`, TCP)**:
  - `Linux 6.12.112`: **`44.7 Mbps`** (`0` errors) — unchanged after moving `IRQ 47` (`grx500-ports`) to `CPU2` and `RPS lan1` to `CPU1` (proves ceiling is local TX/syscall overhead, not IRQ contention). Compare `Linux 4.9.206`: **`88.1 Mbps`**.
- **100% parity audit (`4.9.206` → `6.12.112` RAM image `1339c04`)**:
  - Present: `i29prod`, `i29-mqttd`, `i29-report`, `dropbear` (`:22`), `uhttpd` (`:80`/`:443`), `rpcd`, `dnsmasq`, `hostapd`, `/cgi-bin/{metrics,status.json}`, `ubus call i29pro getHealth` (`10/10` `true`), `hwmon0`/`hwmon1`, `leds`, `cpufreq`, `nft`, `ucode`, `apk`.
  - Gaps tracked in **Issue #55**: `85/92` RPCs + missing `/cgi-bin/fw-upload` (fixed once rebuilt after PR #48/#57), `i29acme`, `iperf3`, `tc` (`CAKE`/`PIE`/`TBF`), `/www/pro/` `esbuild` minification (`647 KiB` → `~525 KiB`), `i29-cfgbackup` (check on `guard`), and hardware crypto **`EIP-97`** (SW-only in `/proc/crypto` today).




- **Condition `#7` (`LAN0` PoE + `LAN1` + flash) PASS (2026-12-20):**
  - `lan0` (`phy1`, `0xd565a409`, `phy/rgmii`): `ip link set lan0 up` → **`Link is Up - 1Gbps/Full - flow control rx/tx`**, `carrier=1`, `rx=69`, `tx=7` (**no `N1` pinmux patch required!**).
  - Reason `lan0` was down at boot: `tenda,i29` (RAM image) intentionally omits `lan0` from `br-lan`; `tenda,i29-guard` already configures `ucidef_set_interface_lan "lan0 lan1" "dhcp"`.

## 19. Live PR #57 (`wave600_wifi`), Plan B (`mtlk` `7.2.300`) & `dc_diag` Root-Cause Findings (2026-12-20)

- **PR #57 (`fix/wave600-rx-dbe`, run `50638382194`, `9/9` CI green, merged `b9042a0`) verified live on hardware:**
  - `i29-ram.bin` SHA-256: `3878b647e850b6245049f1428b7b54ce6c86c46289f90c323925cc1a3d8be76f`.
  - **DBE panic eliminated:** zero crash, zero panic, zero `RX: invalid` warnings across 4 full phone auth/assoc cycles on both `i29-612-2g` (`ch 1`, `20 MHz`, `20 dBm`) and `i29-612-5g` (`ch 36`, `80 MHz`, `23 dBm`), signal `-34 dBm`.
  - `hostapd` logged `AP-STA-CONNECTED` cleanly on both `phy0-ap0` and `phy1-ap0`; phone dropped after ~18 s due to no DHCP reply (`dnsmasq` saw zero `DHCPDISCOVER`).
- **`15_extract_wifi_caldata.sh` second bug found live (affects both Plan A and Plan B on `initramfs`):**
  - `. /lib/functions.sh` (PR #57) is present, and manual extraction from `/dev/mtd3` (`wlanconfig.gz` → `/lib/firmware/cal_wlan0.bin`, `2048 B`) succeeds cleanly.
  - However, line 29 hooks `preinit_mount_root`, which OpenWrt skips during `initramfs` RAM boots. Fixed to `preinit_main` in `research/kernel-6.12/port/apply.sh`.
- **Plan B (`mtlk` / MaxLinear `wlan_7.2.300@r1044+a+233+a+37-78e07d`) tested live on hardware:**
  - `i29-wifi-b.cpio` built on a local build machine (`4,994,560 B`, SHA-256 `945706272899c8f499935d7053c7a29972139d0ea469802edbd922bd02492893`).
  - Passed PCIe `0x0910` (`DUAL PCI mode`), `cal_wlan0.bin`, `PSD.bin`, `ProgModel`, and created `wlan0` and `wlan2`.
  - **Failed at `data_path_init` (`MSG id = 0x0407`, `size = 92`):**
    - `mtlkE(_rcvry_process_mac_code:2830): CID-00: MAC event: From FW_CORE0: FW Error Code: [GroupID: 74, FileID: 2, Line: 57], TS 0x66445`
    - `mtlkE(_mtlk_mmb_data_path_init:6461): Error initializing data path parameters, res = -4 status=0`
- **Plan A (`wave600_wifi` `gen6b`) `dc_diag` smoking-gun findings (both RX and TX):**
  - Bridge state is clean: `phy0-ap0`, `phy1-ap0`, and `lan1` all `carrier=1`, `operstate=up`, `forwarding`, `dp_ready=1`, `stuck=0`.
  - **RX routing / PMAC offset bug (`grx500-datapath.c:1450–1485`):**
    - During a live phone transition from `5 GHz` → `2.4 GHz`, `phy0-ap0 rx` stayed **`0`** while **`phy1-ap0 rx` incremented `15 → 18 → 20`**, matching **`dc_rx_read = 15 → 18 → 20`**.
    - `brctl showmacs br-lan` never learned the phone's MAC on either port 2 (`phy0-ap0`) or port 3 (`phy1-ap0`).
    - Proves `get_subif()` never matched `eh->h_source` and every RX frame fell back to `slot = sppid & 1 = 1` (`phy1-ap0`). Indicates a `GRX500_PMAC_SIZE` (8 B) / `sppid` offset mismatch for `gen6b` RX exceptions.
  - **TX consumer stall (`tx_in` / `tx_out`):**
    - `bar0=0xb8000000 dp_ready=1 stats rx=0 tx=8 tx_done=0 tx_drop=0 dc_rx_read=29`
    - `tx  in=00000002 in_st=00000000 out=00000000 out_st=00000000 be_in=00000000 be_out=00000000`
    - `dcdp active=1 ep=8 pid=0 tmu_port=4 q=36 umt=0 dma_cid=7 tx_in=0x1e7d4100 tx_out=0x1e7d4080 rx_out=0x23c78000`
    - `tx_in[00..07]` populated (`00000900`/`00000800`, `dw3=0x3100xxxx`), while `tx_out` and `tx_done` remained `0`.
  - **Decision:** keep `6.12.112` off flash tonight (`9/13` gate; `#8` remains open). Next step is a targeted diagnostic/fix patch for `grx500-datapath.c` RX PMAC/`sppid` and `tx_in` doorbell (`umt=0`).

## 20. Flashed 6.12.112, antibrick recovery, and dual-band Wi-Fi 6 data path (PR #62)

- **First flash and guard confirmation:**
  - Assembled `i29-full.img` (`9,437,184 B`, SHA-256 `daeea2d89aa9...`) from green CI artifact `50650866680` (tree of PR #61, prior to PR #59 merge).
  - Installed via `i29-install` behind the `antibrick` boot guard; first boot confirmed cleanly (`i29-state status`: `next boot: main system, 0 attempt(s) not confirmed`; `i29-cfgbackup`: `copy 2`, `8,616 B`).
- **Real-world `antibrick` boot guard recovery proof:**
  - PR #57's `pfn_valid()` guard in `wave600_dma_mgmt_rx()` executed `continue;` without advancing `r->read_ptr` or incrementing `processed`, producing a tight infinite loop (~4.8M callbacks/s, CPU 0 RCU stall) when clients sent EAPOL M2 (`payload_addr=0x00000008`).
  - After 3 failed boots, the guard automatically booted the rescue system (`192.168.2.1`), and `i29-flash` cleanly restored `main-i29.bin` (`nosettings`) with zero `J1` intervention.
  - Fixed in PR #62 (`0007`): jump to `recycle_mgmt:` instead of `continue;`.
- **Root cause #1 — RX (`0008`, `wave600_dma.c`, `wave600_gen6b.c`):**
  - Stock Tenda `mtlk.ko` disassembly (`_mtlk_mmb_data_path_init`, `0x14fd4..0x1506c`) and `dc_mode-hw.ko` (`Allocating %d DMA1-Tx buffer pools`) proved that in GRX350 `DC_MODE_0`, WAV654 `gen6b` still requires host DRAM RX buffers written into `sRdPOOL[first_mgt_rd_index + num_mgt_rds + i]` matching `numOfAllocatedRxHds` (`0x408`, offset 74).
  - Leaving `rx_buf_num = 0` produced all-zero DHCP payloads and `payload_addr=0x00000008` on EAPOL M2. Fixed by allocating `min_t(u32, dma->rd_pool_num, wdev->dcdp_port->rx_out.entries)` (`2048 × 1,728 B` on i29; remains `0` in `wave600_mock`).
- **Root cause #2 — TX (`0008`, `grx500-datapath.c`):**
  - `wave600_wifi` (`60-wave600-wifi`) probed at `t=35s` before `netifd` opened `eth0` at `t=65s`.
  - When `eth0` opened, `grx500_start()` re-ran `grx500_tmu_prepare()`, `grx500_cbm_prepare_cpu_qidt()` (resetting QIDT to `0xffffffff` = drop queue 255), and `grx500_cbm_prepare_switches()`, wiping WLAN DCDP state and dropping 100% of Wi-Fi TX (`qidt_ep8=ffffffff`, `dqpc=0`, `umt_sw writes=0`).
  - Fixed with `grx500_dcdp_replay_registered()` called right before `dp->started = true`.
- **Root cause #3 — Calibration preinit order (`port/apply.sh`):**
  - `15_extract_wifi_caldata.sh` ran in `preinit_main` at priority `15`, before `80_mount_root` mounted the writable overlay on flash boots.
  - Fixed to register both `preinit_mount_root` (writable overlay on flash boots) and `initramfs` (RAM boots).
- **Live verification on flashed `6.12.112` (SSH only, no `J1`):**
  - `qidt_ep8=24242424` (queue `36`), `dqm4_regs` `dqpc=00001ddd`, `umt_sw` `writes=6007` / `total=7645`, `dc_rx_read=472`.
  - `RD pool posted (pre-activation): 2048 data (1728 B) + 128 mgmt (2464 B) buffers`; **`0` `invalid payload_addr`**; zero RCU stalls, asserts, panics, or oopses.
  - **14 real clients** completed `EAPOL-4WAY-HS-COMPLETED` (`authorized: yes`) across both bands:
    - 2.4 GHz (WPA2, ch 11 `HE20`, `14 dBm`): `12` clients, `8.55 MB RX / 1.09 MB TX`, `0` errors.
    - 5 GHz (WPA3-mixed MFP, ch 36 `HE80`, `16 dBm`): `2` clients, `1.02 MB RX / 551 KB TX`, `0` errors.
    - Bridge MACs learned on ports `3` and `4`; PoE `lan0` uplink `1.24 MB RX / 9.79 MB TX`, `0` errors.
  - Health: `38.5 MiB` free / `26.3 MiB` available RAM, `64.6 °C` (`hwmon1/temp1_input`), `/overlay` `5.5 MiB` free (`8%`), `/pro/` HTTP `200` (`401` on APIs with `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`).
  - Gate updated to **`10/13`** (`#8` PASS); remaining: `#6` (3× cold boots / 1 h soak), `#12` (`< 100 °C` 1 h), `#13` (single green CI commit after PR #62 merges).

## 21. 5 GHz WPA3-SAE rejection, post-recovery DCDP/UMT blackout, and DC RX activity (patch `0009`)

- **Symptoms observed after sustained household load:**
  - 5 GHz (`phy1-ap0`, `sae-mixed` / `ieee80211w=1`) quickly rejected phones, and connected 5 GHz clients entered a 20–30 s connect→disconnect loop passing only EAPOL (`2 RX / 2 TX` packets).
  - Active clients on both bands showed `inactive time == connected time` and were evicted by `hostapd` every 300 s (`deauthenticated due to inactivity`).
- **Three root causes confirmed live:**
  1. **Post-recovery `DMA1-TX ch 7` / `UMT` / `GTK` blackout + missing `151db5c`/`660f2c2` guards:**
     - Live `dmesg` captured `FW MAC_EVENT_IND (0x3338): event=4 core=0 line/cause=244 file=2 group=34 origin=1` triggering `WAV654 HARDWARE FAULT RECOVERY` on two separate boots (`t=1530 s` and `t=280.5 s`).
     - `wave600_dma_reset_rings()` zeroed `rx_out` without resetting `DMA1-TX ch 7`, `DQM4`, or `UMT`, leaving `cdptnrd` frozen (zero data RX post-recovery; only mgmt-ring EAPOL continued).
     - `wave600_cfg80211_restore_ap()` did not restore group keys (GTK), did not `dma_sync_single_for_device()` `beacon_buf`, did not preserve `he_bss_color` or replay `reg_domain_region`, and re-enabled carrier/queues before `wave600_dma_bind_all()` and `wave600_dma_enable_napi()`.
     - `wave600_cfg80211_change_station()` never closed the 802.1X filter on deauth and re-sent redundant `SET_802_1X_FILTER(1)` on `WPA_REAUTH`; `wave600_cfg80211_set_txpower()` sent `SET_POWER_LIMIT (0x045F)` even when unchanged or while stations were connected.
  2. **`beacon_prot=1` auto-enabled without driver/FW BIGTK support:**
     - OpenWrt `25.12` (`/usr/share/ucode/wifi/ap.uc`) defaults `beacon_prot=1` whenever `ieee80211w >= 1`.
     - `wave600_wifi` does not advertise `BEACON_PROTECTION` and ignores `key_index >= 4` (IGTK/BIGTK), so beacons lack a valid BIGTK MMIE and WPA3-R3 clients reject/drop the AP.
  3. **DirectConnect RX never updated station activity:**
     - On `gen6b` firmware (`FW statistics table init failed: -19`), `wave600_vif_rx_match()` did not update `sta->last_rx` or `sta->rx_packets`.
- **Fixes (`0009-wave600-grx500-recovery-reauth-rx-activity.patch` + `beacon_prot=0`):**
  - Ported upstream `mordesku` commits `151db5c` and `660f2c2` onto the multi-VIF tree: `grx500_dcdp_reset_port()` / `grx500_dcdp_reset_dqm_cpu_port()`, `grx500_umt_enable()` `dq_idx` resync, GTK/HE BSS color/regdomain preservation, IPC tasklet kill during isolation, rebind before NAPI/carrier + `napi_schedule()`, `802.1X` filter sync, and `set_txpower` guards.
  - Updated `sta->last_rx` and `sta->rx_packets` in `wave600_vif_rx_match()` once a frame matches the station (keeping the function signature unchanged for `wave600_mock`).
  - Added `grx500_dcdp_reset_port()` stubs in `mock/wave600_mock.c` and `iwlwav/vm/no_switch.c`.
  - Set `uci set wireless.radio1_0.beacon_prot='0'` on the live AP (confirmed `beacon_prot=0` in `/var/run/hostapd-phy1.conf`) and saved to `i29-cfgbackup` (`copy 6`, `8,829 B`).
  - Verified sequential `git apply` of `0001..0009` on a clean `04bbf10` worktree.
- **Live verification on flashed `6.12.112` (SSH only, no `J1`):**
  - `i29-state status`: `next boot: main system, 0 attempt(s) not confirmed`.
  - `RD pool posted: 2048 data (1728 B) + 128 mgmt (2464 B)`, `0` `invalid payload_addr`, `rx_bad_descriptor=0`.
  - Forced `recovery_trigger` (`t=137 s`), spontaneous `APP_FATAL` #1 (`t=144.5 s`, `core=2 line=1031 file=20 group=4`), and spontaneous `APP_FATAL` #2 (`t=352.3 s`, `core=0 line=244 file=2 group=34`) all completed cleanly in **~4 s**:
    - `dma1tx_ch7 cdptnrd` continues advancing; `umt_sw dq_idx == dqm4 dqpc` (`72205 == 72205`, zero underflow); `gswipr_p9 rx_u` advances cleanly.
    - 5 GHz (`phy1-ap0`, WPA3 `auth_alg=sae`, `MFP: yes`): `3` clients, **`23.3 MB RX / 269.5 MB TX`**, `0` errors; primary client sustained `25,334` RX packets / `263.9 MB` TX in 63 s post-recovery with `inactive time: 30 ms`.
    - 2.4 GHz (`phy0-ap0`, WPA2): `14–15` clients, **`32.1 MB RX / 4.6 MB TX`**, `0` errors, `inactive time: 20–4800 ms`.
- **Open items to track:**
  - Two spontaneous `APP_FATAL` signatures (`core=0 line=244 file=2 group=34` and `core=2 line=1031 file=20 group=4`) still occur occasionally under real load; recovery is now fast (~4 s) and lossless for the data path. *(244/2/34 since: cause read in the firmware, see [`STATUS.md`](../STATUS.md#closed) D2.)*
  - Note: a graceful `reboot` issued right after a post-recovery state stalled during shutdown (no response on `192.168.1.7` or rescue `192.168.2.1` after > 5 min) and required a PoE power-cycle. Worth checking `reboot -f` / watchdog teardown on `xrx500` `6.12`. *(Fixed by `d60fe62`: §28, §29.1.)*

## 22. Overnight soak, DirectConnect broadcast/multicast blackout & reboot hang root cause (2026-12-21)

- **Overnight live soak with patch `0009`:**
  - Uptime **`7h50m`**, SoC temperature **`83.2 °C`** (well below `100 °C`), **`23.4 MiB`** RAM available of `96.7 MiB`, `i29-state status = 0 attempt(s) not confirmed`.
  - Traffic passed with **`0` interface errors**:
    - `phy0-ap0` (2.4 GHz, 14 stations): **`2.32 GB RX / 332 MB TX`**.
    - `phy1-ap0` (5 GHz, 5 stations): **`301 MB RX / 720 MB TX`**.
    - `lan0`: **`1.01 GB RX / 6.92 GB TX`**.
  - **Spontaneous `APP_FATAL` assertions still occur intermittently:** 7 identical events in the ring buffer between `t=14877 s` and `t=20365 s` (11–22 min spacing) plus one at `t=28421.8 s`, all with `event=4 core=0 line/cause=244 status=0xee85647f epc=0x91d2228d file=2 group=34 origin=1 if=0`; then a 2 h 09 m clean window with zero crashes. Every recovery completed in **~4 s** with zero data-path freeze, disconnecting clients briefly via broadcast Deauth.
  - One additional signature observed during `wifi down`: `event=4 core=2 line/cause=137 status=0xee85647f epc=0x91d2228d file=5 group=33 origin=1 if=0`.
- **DirectConnect (`dc_mode0`) broadcast/multicast TX blackout (100% reproduced, both bands):** *(cured by `0012`: §24, §28.1)*
  - Reported symptom: network printing / local discovery protocols (AirPrint / IPP / mDNS / WSD / ARP) fail on both 2.4 GHz and 5 GHz.
  - Controlled proof from a wired LAN host to 7 live Wi-Fi clients across both radios:
    - **Fresh broadcast ARP** (`ff:ff:ff:ff:ff:ff`, sent via `wave600_dma_start_xmit()` → `grx500_dcdp_xmit(port, wave600_vif_subif(vif, 0xff), skb)`): **`7/7 = 100% loss (ARP INCOMPLETE)`** from both the wired host and the AP itself (`br-lan`).
    - **Static MAC unicast** (same wired host → same Wi-Fi clients, bypassing broadcast ARP): **`0% loss`** (**`2.8 ms`** avg on 2.4 GHz, **`43.1 ms`** avg on 5 GHz).
    - **Wired AP → wired LAN host**: **`0% loss`**, **`5.5 ms`**.
  - Note: the `fw4` firewall does not filter bridged L2 frames (`net.bridge` / `bridge-nf-call-*` absent, `i29_ratelimit` drops = `0`). `br-lan` has `multicast_snooping=0`, `hairpin_mode=1` on both AP ports, `ap_isolate=0`.
  - Root-cause suspect: in `dc_mode0`, `wave600_dma_start_xmit()` passes `subif_id = (vap_id << 8) | 0xff` (`0x00ff`), whereas `gen6b` firmware uses `WAVE600_GEN6_ALL_STA_SID = 0x1FF` for group operations — or the GTK / group queue drops `0x00ff`.
  - Diagnostic `wave600_wifi.ko` built on a local build machine with writable module param `dc_mcast_sid` (default `0xff`, allows testing `0x00`/`0x7f`/`0x80`/`0xfe`/`0x1ff` live without reboot) and deployed to the router (SHA-256 `0ebca2ed540244b1c08a1d8e4bbd7c79a68f53df01778faee1a3957d3693fdb6`).
- **EU/FR regulatory max TX power applied:**
  - Raised from `14 dBm` (2.4 GHz) / `16 dBm` (5 GHz) to **`20 dBm` (2.4 GHz ch 11, HE20)** / **`23 dBm` (5 GHz ch 36, HE80)**, verified live in TPC (`v3-regd-FR, loop closed`) and saved via `i29-cfgbackup save`.
- **Minor telemetry defect noted:**
  - `wave600_vif_rx_match()` updates `sta->last_rx` and `sta->rx_packets` but not `sta->rx_bytes` (`iw station dump` stays at `248–269 B`).
- **Software `reboot` / `reboot -f` hang root cause identified:** *(fixed by `d60fe62`: §28, §29.1)*
  - Both graceful `reboot` and `reboot -f` hung after a post-`APP_FATAL`-recovery state, requiring a PoE power-cycle.
  - `drivers/watchdog/grx500_wdt.c:139` calls `watchdog_stop_on_reboot(&w->wdd)`, disabling the hardware watchdog right before `ltq_machine_restart()` (`arch/mips/lantiq/grx500/reset.c:366`) writes `RCU_RD_SRST` without any post-write wait or watchdog fallback. Keeping the watchdog armed through reboot prevents indefinite hangs if `RCU_RD_SRST` stalls.
- **CI status:**
  - `fix/audit-p0` (`e82fd24`) passed `Research - xrx500 Linux 6.12` (2 h 09 m) and `CI Checks`; fixed the `wave600_mock.c` regression (`wave600_hw_init()` now calls `wave600_hw_put_cpus_to_reset()`) in `103bbfb`, restoring **10/10 green CI** (`CI Checks` + `Wi-Fi driver on a fake firmware`).

## 23. Live `i29-rescue` proof, `0007` loop catch, and `0010` (`W600_DC_MCF`) verification (2026-12-21)

- **Real-world automatic anti-brick rescue proven:**
  - A local diagnostic build of `wave600_wifi.ko` accidentally used a pre-`0007`-fix `continue;` instead of `goto recycle_mgmt;` in `wave600_dma_mgmt_rx()`, causing a `5,071,963`-callback `softirq` freeze on `invalid payload_addr=0x00000008`.
  - After 3 failed boots, the **boot guard automatically started `i29-rescue`** (`reason: fails`, `main did not work 3 times`), bringing up SSH on both `lan1` (`192.168.2.1`) and `lan0` (`192.168.1.7`) without needing `J1`.
  - Confirmed `J1` captured the exact offending line immediately, and renaming the module + `i29-state retry` + PoE power-cycle restored the main system cleanly (`i29-state: 0 attempt(s) not confirmed`).
- **Missing `0008` in diagnostic build tree caught live:**
  - With `rx_buf_num = 0` (`RD pool: 0 data + 128 mgmt`), every EAPOL M2 frame (`len=135/141`) arrived with `payload_addr=0x00000008` and was safely dropped by `0007` (`goto recycle_mgmt;`) without freezing the CPU.
  - Restoring `0008` (`RD pool posted: 2048 data (1728 B) + 128 mgmt (2464 B)`) brought `invalid payload_addr` back to **`0`** with immediate client connections across both bands (`12` stations on 2.4 GHz, `2+` on 5 GHz, `20/23 dBm` EU-max).
- **Live test of `0010` (`W600_DC_MCF` bit 13, `dc_group_flag=Y`) + `0011` (`dc_diag` null guard):**
  - Partial improvement from the AP itself (`br-lan`): one 2.4 GHz client resolved fresh ARP and answered **`0%` loss (`2.6–3.5 ms`, `REACHABLE`)**, and one 5 GHz client reached **`REACHABLE`** (vs `0/7` before `0010`).
  - However, **fresh broadcast ARP from wired LAN hosts still failed (`100%` loss / `INCOMPLETE`)** to verified-alive Wi-Fi clients (whose **unicast** static-MAC ping answered **`0%` loss, `2.2–3.5 ms`**), and the printer remained unreachable on ports `631`/`9100`/`80` despite being discovered over mDNS.
  - Next step under test: **`dc_mcast_to_ucast`** replication in `wave600_dma_start_xmit()` (replicating group frames as unicast to each authorized station using `subif_id = (vap_id << 8) | sid`, already proven `0%` loss / `2.2 ms`).

## 24. DirectConnect multicast-to-unicast fix (`0012`), A/B proof & protocol verification (2026-12-21)

- **Patch `0012-wave600-dc-mcast-to-ucast.patch`:**
  - Replicates broadcast/multicast frames (`skb->len >= ETH_HLEN && is_multicast_ether_addr(skb->data)`) in `wave600_dma_start_xmit()` as unicast DirectConnect frames (`subif_id = wave600_vif_subif(vif, sta->sid)`) to every valid, authorized station on the same VAP, rewriting `eth->h_dest = sta->mac` and skipping echo back to the source (`ether_addr_equal(sta->mac, skb->data + ETH_ALEN)`).
  - Controlled by module parameter `dc_mcast_to_ucast` (default `1`; setting `0` falls back to the `0010` `W600_DC_MCF` group-frame path without rebooting).
  - Live module verified on flashed `6.12.112`: `RD pool posted: 2048 data (1728 B) + 128 mgmt (2464 B)`, `0` `invalid payload_addr`, `i29-state: 0 attempt(s) not confirmed`, `12` stations on `phy0-ap0` (2.4 GHz) and `3` on `phy1-ap0` (5 GHz).
- **Controlled A/B proof (wired LAN host → 2.4 GHz clients, fresh ARP deleted before each ping):**
  - `dc_mcast_to_ucast=0` (`dc_group_flag=Y`): **Client A `0/3` (`100%` loss, `INCOMPLETE`)**, **Client B `0/3` (`100%` loss, `INCOMPLETE`)**.
  - `dc_mcast_to_ucast=1` (`dc_group_flag=Y`): **Client A `3/3` (`0%` loss, avg `3.686 ms`, `REACHABLE`)**, **Client B `3/3` (`0%` loss, avg `4.118 ms`, `REACHABLE`)**.
- **5 GHz & IPv6 Neighbor Discovery (multicast) / ICMPv6:**
  - Wired LAN host → 5 GHz client fresh IPv4 ARP: **`REACHABLE`** (client drops IPv4 ICMP by policy).
  - Wired LAN host → two 5 GHz clients IPv6 link-local (`fe80::...`): **`2/2` (`0%` loss, avg `3.130 ms`)** and **`2/2` (`0%` loss, avg `2.237 ms`)**.
- **mDNS / AirPrint discovery:**
  - `dns-sd -B _ipp._tcp` and `dns-sd -L` resolved a network printer (`<printer>.local.:631`) in **`1 ms`**, and its ARP entry appeared on the client.
- **Remaining client-side sleep / telemetry notes:**
  - With `dtim_period=3` and `uapsd_advertisement_enabled=1` on both radios, deeply sleeping devices (some ESP IoT nodes and the printer in standby) can still fail ICMP / TCP `631` probes intermittently even with static ARP (`252 ms` wake latency observed on one ESP). Worth checking `dtim_period=1` on 2.4 GHz during final tuning.
  - `wave600_vif_rx_match()` still does not update `sta->rx_bytes` or `inactive time` for DirectConnect data frames (`rx packets` stays at `2` in `iw station dump`).
- **Repository scope update (2026-12-21):** patch `0012` copies every group frame again, as in the A/B above, now with a limit of `dc_mcast_rate` (100) frames per second and SSID beyond which only ARP, ICMPv6, DHCP and discovery protocols are copied. (For a few hours it copied only ARP, IPv6 NS/NA and mDNS: IPv6 router advertisements, broadcast DHCP, SSDP and WS-Discovery were left on the `0010` path.) The version with the limit is not validated on the board. *(It runs there since `c234dd0`: §28.1.)*

## 25. Fresh `APP_FATAL` during patch-scope check (2026-12-21)

- A receive-only J1 capture at 19:33 local observed a fresh firmware assertion at uptime **`2337.121415 s`**: `event=4 core=0 line/cause=244 status=0xee01647f epc=0x91da2b85 file=2 group=34 origin=1 if=0`.
- Recovery started at **`2337.154874 s`**, completed isolation at `2337.206387 s`, and the UART showed the hardware soft reset, firmware reload, and CHI boot handshake passing at `2337.866251 s`.
- The capture did not include the final recovery steps or post-recovery station counters. SSH readback was blocked by a changed host key; the mismatch was not bypassed. Therefore this confirms a fresh `APP_FATAL`, but does **not** establish whether RX returned after this recovery.
- This short capture does not establish an event at `206.04 s`; the available repo reference to `206.04` is an older Mbps throughput result, not a seconds-based recovery trace.

## 26. Interferer detection off, Wi-Fi data path stuck until a reset, wired throughput and client limit (2026-12-21, evening)

Installed system of 2026-12-20 with the hand-copied `wave600_wifi.ko` of 20:30 UTC (SHA-256 `f6957588...`), over SSH and J1. Nothing was written to flash.
Raw logs (UART, `dmesg`, `logread`, `dc_diag`) stay with the maintainer: they hold client MAC addresses.

- **`APP_FATAL` 244/2/34 is periodic here.** Nine in a row, 207.7 to 207.8 s apart (212.2 s once, during throughput tests), up to uptime `14221.77 s`.
  After the restart below: `283.2`, `491.0`, `701.7 s`. This regularity fits a detection that never gets its response (hypothesis 2 of T59); it is not a proof.
- **Test D of T59, detection off.** The installed module with one byte changed (`is_continuous_interferer_detection_needed = 0` in `wave600_send_set_chan()`),
  loaded from `/tmp`: **no 244/2/34 from uptime `14297` to `15674 s` (23 min)**, where about six were due. Limit: Wi-Fi data did not flow during this run (next item),
  so it must be repeated with real traffic. Patch `0014` gives the same choice as a module parameter.
- **Wi-Fi data path stuck.** Clients associated and finished the 4-way handshake, then left; about 10 connections a minute. 0 of 12 clients answered a ping, from the router or from LAN1.
  Frames from clients still arrived (counters and bridge table). A phone could not join.
  - Not cured by: the original module reloaded, `recovery_trigger`, the previous module, `dc_mcast_to_ucast=0`.
  - Cured by a SoC reset: 6 of 12, then 3 to 5 of 12 answered (sleeping devices do not), with real traffic on both bands. It still flowed after three later `APP_FATAL` recoveries.
  - The log from before the test already showed the same rate of reconnections, so it probably started earlier; no ping was made before the first reload, so this is not proven.
    The cause is **not known**. Reloading `wave600_wifi` does not reset the SoC side of the path. Check whether a reload on a healthy system causes it.
  - Every `wifi down` before `rmmod` gave the known assert `core=2 line=137 file=5 group=33`.
- **Restart that does not hang after recoveries:** `sync; ubus call system watchdog '{"stop":true}'`. The hardware watchdog reset the SoC, the guard started main, SSH was back in about 2 min and the boot was confirmed. *(No longer needed since `d60fe62`: a plain `reboot` works, §28.)*
- **Wired throughput is limited by one CPU core.** `lan0` and `lan1` are on two switches, so traffic between them goes through the CPU. macOS `networkQuality` over LAN1 to the internet:
  `cpu0` at 100 % softirq, the other three nearly idle.

  | Setting (runtime only) | Down, Mb/s | Up, Mb/s |
  |---|---|---|
  | As installed: RPS `eth0=1`, `lan0=lan1=0` | 184, 191 | 182, 190 |
  | RPS `eth0=0`, `lan0=lan1=e` | 281, 315 | 311, 314 |
  | Threaded NAPI on `eth0`, no RPS (one run) | 267 | 230 |

  The internet line may cap the best figures. Sent by the router itself (`nc </dev/zero`): 56 to 67 Mb/s with one stream, 184 to 188 with three: the 44.7 Mb/s of §18 is the limit of one process, not of LAN1.
  Received by the router: 168 to 180 Mb/s. Not measured: Wi-Fi throughput, iperf3, LAN to LAN without the internet line, the same tests on 4.9.
- **Client limit:** `WAVE600_MAX_STATIONS` is 32 per radio (`wave600.h`; 64 since image 16, §55); the vendor driver takes 127. 16 clients were connected, so it was not reached.
  Raising it also needs the two arrays of `wave600_recovery_work_fn()` moved off the stack (448 bytes at 32, 1,778 at 127).
- **MQTT on 6.12:** the broker first refused the login; with the credentials entered again, `connected`, 67 messages sent, 0 refused.

### 26.1 Before the trial image: detection off with real traffic, Wi-Fi speed, rescue round trip (2026-12-22, 00:00 local)

Baseline for the image of `agent/trial-2026-12-22`. Same installed driver, RPS spread as above.

- **Detection off, second run, healthy system.** Same one-byte module, loaded at uptime `1073 s`: **no 244/2/34 until `2646 s` (26 min)**, about seven due (last one before: `909.6 s`).
  This time traffic flowed: 4 to 7 of 12 clients answered before, during and after. So one driver reload on a healthy system did **not** block the data path; the cause of that outage stays unknown.
  Unloading gave another assert, `core=2 line=2302`. Side effects of having no interferer detection were not measured.
- **Speed test on a phone (Google test, Turin server), detection off.** Both bands have the same SSID and the phone chose 2.4 GHz; for the second test it was refused on 2.4 GHz for 10 minutes (`del_client` with `ban_time`).
  The band is confirmed by the interface counters.

  | Band | Signal | Down, Mb/s | Up, Mb/s |
  |---|---|---|---|
  | 2.4 GHz, channel 11, HE20 | about -45 dBm | 46.4 | 51.8 |
  | 5 GHz, channel 36, HE80 | about -50 dBm | 120.1 (220 over the best 5 s) | **15.8** |

  Busiest core at 53 % during the 5 GHz download: here the CPU is not the limit. One test per band, so only large differences mean something.
- **Pings from LAN1 to four 2.4 GHz clients**, eight flows of 1,500 numbered packets at 10/s (56 and 1,400 bytes): 2.5 to 7.2 % lost, 0 duplicates, no altered payload reported. Round trip: it does not say which direction loses.
- **Rescue round trip.** `i29-state rescue` + watchdog reset: rescue started (`i29.why=asked`), SSH with the main system's key on LAN0's address. The complete `firmware` partition saved on the PC
  (12,386,304 bytes) fits in its RAM with the right SHA-256; **it was not written**. `i29-state retry; reboot -f` came back to main, confirmed after about 3 minutes, Wi-Fi, `/pro/` and MQTT working. No power cycle.
  Before that confirmation `i29-state` says "main did not work 3 times": normal after `retry`, do not cut the power then.

## 27. Trial image `349a500` installed; `0013` breaks the Wi-Fi recovery (2026-12-22, 02:50 to 03:50 local)

**Installed:** `openwrt-lantiq-xrx500-tenda_i29-guard-squashfs-sysupgrade.bin` of [run 50915839565](https://github.com/morgeek/tenda-i29-OpenWRT/actions/runs/50915839565),
6,357,263 bytes, SHA-256 `27f25e2f18d8669a...`, all checks green. `wave600_wifi.ko` SHA-256 `b28c2dc3...`.

- **How.** `sysupgrade -f`, with an archive of the settings plus the nine Wi-Fi firmware files of the i29 (checked against `firmware-i29.sha256`): preinit unpacks it into `/overlay` before the driver loads,
  so the raw CI image got the right firmware without squashfs-tools. The Wi-Fi driver was unloaded first. The old system's known `reboot` hang was avoided by ending on a panic
  (`panic=3`, watchdog armed) in place of `reboot -f`; that path is a workaround for the old image, not a test of `d60fe62`. A `WARNING` at `fs/super.c:647` came from the old system during the upgrade; not analysed.
- **Result.** Back alone in about 2 min, settings, SSID, TX power 20/23 dBm and keys kept, image modules in use, 14 + 1 clients, boot confirmed by the guard, `/pro/` 200, MQTT connected.

### Regression: after the first `APP_FATAL`, no Wi-Fi traffic until a restart

With the detection on (default), 244/2/34 came at uptime `318.29 s`. The recovery then printed:

```
WARNING: CPU: 0 PID: 279 at arch/mips/lantiq/grx500/dma.c:664
grx500-datapath 1e700000.datapath: DCDP reset: ltq_dma_chan_on(ch=16777223) failed: -22
wave600_wifi 0000:01:00.0: DCDP port reset during recovery failed: -22
```

Clients associated again (13 + 1) but 0 of 12 answered; the ping flows stopped at that moment (81 % lost). The previous image recovered its traffic after such crashes the same evening.

**Cause (read in the code):** `grx500_dcdp_reset_port()` calls `ltq_dma_chan_reset()`, which clears `desc_configured`. `0013` replaced `ltq_dma_chan_open()` by `ltq_dma_chan_on()` there, and that one refuses a channel
without this flag. `dma_chan_reset()` has already programmed the descriptors again, so on this TX channel `ltq_dma_chan_open()` in the reset path does what is wanted, with no CPU interrupt.
**Proposed fix, not compiled or run** *(done since in PR 69, §28)***:** keep `ltq_dma_chan_on()` at registration, `ltq_dma_chan_open()` in `grx500_dcdp_reset_port()`. The simulated chip cannot see this: its DMA functions are stubs.

**Workaround on the router:** `/etc/modules.d/60-wave600-wifi` holds `wave600_wifi interferer_detect=0` (`0014`), then a restart. Until `0013` is fixed, anything that takes Wi-Fi down
(settings, channel, `wifi`) can cause another firmware assert, hence the same outage: restart the router after it.

### Measures

| | Before (§26.1) | Trial image |
|---|---|---|
| `APP_FATAL`, detection on | every 208 s, traffic back after | first at 318 s, traffic lost |
| `APP_FATAL`, detection off | none in 26 min | none in 43 min (still watched), 4 to 7 of 12 clients answer throughout, 12 to 13 + 3 to 4 associated |
| Pings LAN1 to four 2.4 GHz clients, 8 x 1,500 | 2.5 to 7.2 % lost, 0 duplicates | 0.7 to 2.5 % lost, 0 duplicates (detection off) |
| Internet over LAN1, default RPS | 184-191 down, 182-190 up (two runs) | 207 / 221 Mb/s (one run) |
| Internet over LAN1, RPS spread by hand | 281-315 down, 311-314 up | 336 / 319 Mb/s (one run) |
| Memory available | about 22 MB | 21 to 25 MB, stable |

- **`0012`:** from the Mac on LAN1, 11 of 12 addresses had an ARP entry about five minutes after the start. The Mac's cache was not emptied first, so this is an indication, not a proof. The printer is announced over mDNS and answers ping
  (4 of 4) and TCP 631; the Mac also has another network interface, so the path is not proven either.
- **Not tested:** phone speed after the installation (5 GHz upload was 15.8 Mb/s before), numbered UDP Wi-Fi to wired, MQTT removal messages at the broker, IPv6, DHCP renewal, printing, SSDP, `reboot` after a recovery (`d60fe62`), restoring the old system from rescue.
- RPS is still set by hand and lost at each restart: it needs a place in the image.

## 28. Image `c234dd0`: the Wi-Fi recovery works again, RPS is permanent, `reboot` after a recovery works (2026-12-22, 07:45 to 08:10 local)

**Installed:** `tenda_i29-guard` sysupgrade image of [run 50958124060](https://github.com/morgeek/tenda-i29-OpenWRT/actions/runs/50958124060) (tag `trial-4-2026-12-22`, all checks green),
6,357,263 bytes, SHA-256 `190f610a82b6e712...`, same method as §27. Boot confirmed by the guard, settings kept, nine Wi-Fi firmware files right, clients on both bands, `/pro/` 200, MQTT connected.
`349a500` had run 4 h 37 with the detection off and no firmware crash in its kernel log.

- **`0013` corrected (PR 69).** Detection on, two crashes 244/2/34, at uptime `315.39` and `523.21 s`: recoveries complete in 4.0 and 5.4 s, no `DCDP reset ... failed`, no `WARNING`. 6 to 7 of 12 clients answered after them
  (4 to 5 before). Four ping flows across the first crash, 2 per second: 2.1 to 5.7 % lost, the crash included. D8 is fixed.
- **RPS (PR 77).** `eth0`, `lan0`, `lan1` = `0`, `e`, `e` after the start, after `/etc/init.d/network reload`, after a firewall reload, and after a second start. Nothing set by hand.
  Internet over LAN1: 291 / 285, 270 / 300 and, after the reloads, 263 / 297 Mb/s down / up. Below the best of §27 (336 / 319): the internet line is part of this measure, so no conclusion from the difference.
- **R4, `d60fe62`.** Plain `reboot` after two recoveries: SSH back in 120 s, no power cut. The next start says the watchdog did not cause the reset, so the restart itself worked this time; the fallback was not exercised.
- **Detection off again** (`/etc/modules.d/60-wave600-wifi`: `wave600_wifi interferer_detect=0`, by hand, lost at the next `sysupgrade`): no crash in the first 6 min.
- **Pings LAN1 to four 2.4 GHz clients**, 8 x 1,500, detection off: 0.5 to 4.3 % lost, 0 duplicates, no altered payload.
- **Still not tested:** phone speed (5 GHz upload was 15.8 Mb/s in §26.1), numbered UDP Wi-Fi to wired, MQTT removal messages at the broker, IPv6, DHCP renewal, printing, SSDP, each function of `/pro/`, long run on this image.

### 28.1 Group frames through LAN1 (`0012`), phone speed, what is left (08:10 local)

- **`0012`, fresh ARP on both bands.** Mac forced onto LAN1 (`ping -b`), only addresses with **no entry** in its ARP cache beforehand: one 2.4 GHz client and three 5 GHz clients all resolved.
  The three 5 GHz ones do not answer ICMP, the 2.4 GHz one answered 1 of 4. This needs the broadcast request to reach Wi-Fi and the answer to come back.
- **Printer**, a 2.4 GHz client of the i29 that was unreachable in §23: announced over mDNS, 4 of 4 pings, TCP 631, 9100 and 80 open, all through LAN1. Its ARP entry existed already. No page was printed.
- **SSDP** search from LAN1: two devices answered, neither is a Wi-Fi client of the i29, so SSDP over Wi-Fi is not proven. IPv6 `ff02::1` from LAN1: three link-local addresses answered (not matched to Wi-Fi clients).
- **Phone, 5 GHz, 07:45, still on image `349a500`** (first `0013`, detection off, association on 5 GHz seen in the log): **105.5 down, 182.0 up**, against 120.1 / 15.8 without `0013`.
- **Phone, 5 GHz, 08:10, image `c234dd0`** (detection off): **267.8 down, 289.2 up**, 20 ms. Associated on `phy1-ap0` at 08:09:46, signal -49 dBm; 52 s later the i29 counted 296 MB sent to it.
  This is the level of LAN1 (263-291 / 285-300). Without `0013`: 120.1 / 15.8. One test per image, same phone and same test server, position not controlled: the upload gain fits `0013`; the download gain between the two
  images is not attributed (PR 77 spreads the CPU load the same way as the setting made by hand on `349a500`).
- The phone also answered 4 of 4 pings at 08:09, but it joined the i29 only afterwards: that is **not** evidence for `0012`.
- **Not done** (MQTT: see §28.2): numbered UDP from Wi-Fi (no Wi-Fi client under control); DHCP renewal.

### 28.2 `i29-mqttd` on the household broker: PR 70 works, wrong identity after a restart of the router (08:12 to 08:14 local)

Image `c234dd0`, a second MQTT 5 client on the Mac reading the retained and live messages, with the owner's agreement. Credentials not copied anywhere.

- **Clean stop** (`/etc/init.d/i29-mqttd stop`): `offline`, retained, reached the reader 0.2 s after the command, and is what the broker keeps. Discovery messages stay, as intended. After `start`: `online`.
- **Removal** (SIGUSR1, what the `/pro/` button sends): all 18 discovery topics announced by that process received an empty message and none of them was still retained; the process left in about 1 s. PR 70 does what it says, one run.
  procd then started the daemon again and the 30 discovery topics present before were all back, unchanged. The button itself also sets `enabled=0`; it was not pressed.
- **Defect: orphans after a removal (D10, corrected since).** 12 of the 30 retained discovery topics were still there after the removal: clients announced by an earlier process and not by the running one. "Remove from Home Assistant" therefore leaves them behind.
- **Defect: wrong identity after a router restart (D9, corrected in §30).** After the 07:58 `reboot`, the daemon connected as `i29_020000000029`. `load_identity()` reads `/sys/class/net/br-lan/address` once and falls back to a fixed `02:00:00:00:00:29`
  when it cannot; the network was not up yet (its first line is `Network unreachable`). Until the daemon was restarted at 08:12, the real device was `offline` for Home Assistant and a second one, with 18 discovery topics, had taken its place.
  The second one is still retained on the broker, `offline`. Other starts seen in the saved logs of that night used the real address, so it is a race. Fix to make: no fallback on real hardware, wait for the address (or read it from flash).

## 29. 5 GHz without clients after a Wi-Fi reload and a firmware crash (2026-12-22, 09:05 to 09:20 local, read-only)

Image `c234dd0`, detection off, during the `/pro/` checks that reload the Wi-Fi. Nothing changed on the router for this reading. Local time = uptime + 07:59:25.

- **09:04:52** both bands taken down by a reload (temporary channels 6 and 44, started at uptime `3927.5` and `3930.9`).
- **09:05:00, uptime `3934.42`**: APP_FATAL core 2, cause 2302, group 71, the assert already seen on `wifi down`. **The interferer detection was off**, so this crash is not the 208 s one. Recovery reported complete after 3.8 s.
- The recovery ran **while the next reload was reconfiguring the radios**: `Radio 1 REQUEST_SID IPC failed: -129`, `Could not add STA to kernel driver`, `IPC cmd 0x040d timed out`, `Radio 1 SET_ANTENNAS failed: -145`;
  hostapd left `phy1-ap0` in `DISABLED`.
- **09:07:02** the original settings are applied again: channel 36, 80 MHz, 23 dBm, `AP-ENABLED`, no error other than the usual `HE_MU_OPERATION` -122.
- **State at 09:19**: 2.4 GHz 16 clients and traffic; 5 GHz 0 clients. `phy1-ap0` received-packet counter frozen (368255 over 80 s), and **no authentication attempt on 5 GHz in hostapd's log since 09:07:02**, against 11 associations in the 65 minutes before the reload.
- **The 5 GHz band does transmit**: two scans from the Mac see it on channel 36, 80 MHz, at -26 dBm, beacon interval 100.
- **Not settled:** a radio that sends but no longer receives fits all of this; clients that simply stayed on 2.4 GHz fit it too. A phone that tries next to the router decides: an attempt must show up in the log.

### 29.1 Confirmed deaf, a restart cures it; what limits LAN1 (09:34 to 09:48 local)

- **Reload of the 5 GHz radio alone** (`wifi down radio1`, `wifi up radio1`): applied without error and without crash, but still 0 client, no authentication and the received-packet counter at 368255 after 3 min. **It does not cure the fault.**
- **Plain `reboot`:** SSH back in 112 s; two clients on 5 GHz by 83 s of uptime, received packets counting again. Same clients, same settings: the radio **sent beacons but received nothing**, and only the restart
  restored it (a driver reload was not tried). D11 is confirmed. The phone test is no longer needed for this point.
- After this restart: `i29-mqttd` had the right identity, detection off, RPS 0/e/e, no crash in 9 min. Second plain `reboot` after a recovery that worked (R4).
- **LAN1, one direction at a time, Internet test from the Mac, 3 s samples on the i29:**

  | Direction | LAN1 rate seen by the i29 | cpu0 | busiest other core |
  |---|---|---|---|
  | download (to the Mac) | 293 to 362 Mb/s | 77 to 91 % | 66 % |
  | upload (from the Mac) | 323 to 358 Mb/s, steady | 89 to 100 % | 51 % |

  **The limit is `cpu0` of the i29, near 360 Mb/s**, at least for the upload; the Internet line is not what stops it there. The two-way test (263 to 300) shares the same core.
- **Local download** from a wired machine of the house over HTTPS: 157 (1 flow), 219 to 239 Mb/s (4 and 8 flows), cpu0 at 44 to 58 %. Not limited by the i29, probably by the server: a lower bound only.

### 29.2 Hardware state and cost of the UMT relay timer (10:36 to 10:39 local, read-only)

- Image `c234dd0`, 58 min of uptime: `pae_bind=0 replace_ok=0 hit=0` (no hardware flow offload), one `grx500-ports` interrupt, all on CPU0 (1.7 M), no `Beamformer` line in `iw list`, no `offload` in the firewall.
- **The UMT relay timer** runs on CPU2: `gptc_clockevent_2` 5110 interrupts/s, against 201 to 236 on the other cores.
- **Its cost is not measurable this way.** Same `sha256sum` work pinned with `taskset`, four alternating runs each, router nearly idle, 800 MHz: CPU2 8.00, 8.04, 8.27, 8.06 s; CPU3 8.12, 8.06, 8.04, 8.06 s.
  Means 8.09 and 8.07 s, a 0.3 % gap, smaller than the spread between runs (up to 3 %). At rest the timer costs CPU2 a few percent at the very most; its cost under heavy Wi-Fi traffic was not measured.

## 30. Image `d3a1ee2` (PR 93): no 208 s crash with the detection on, clean reloads, right MQTT identity (2026-12-22, 13:32 to 14:30 local)

**Installed:** `tenda_i29-guard` sysupgrade image of [run 51032519422](https://github.com/morgeek/tenda-i29-OpenWRT/actions/runs/51032519422), archive SHA-256 `2ebb9b696120fef5...` checked, image SHA-256
`a4aa3fbb2d62e2d9...`, 6,357,263 bytes, same method as §27 and §28 (nine Wi-Fi firmware files in the settings archive, so `main-i29.bin` was not needed). The owner agreed and was not at home. No `rts_threshold`, `interferer_detect` left at its
default (`Y`, read back after each start). Boot confirmed by the guard; the file placed by hand in `/usr/libexec/rpcd` is gone from the overlay, the image has the same content.

| Check | Result |
|---|---|
| 30 min, both bands with clients, detection on | uptime 166 s to over 1990 s: **no** `MAC_EVENT_IND`, no `WARNING`. About 8 crashes expected without `0019` (first at 315 s, then every 208 s) |
| `wifi down` / `up` on radio0, then radio1 | no crash, clients back on each band |
| five `wifi down; wifi up` of both bands | no crash; clients on both bands 55 s after each; 5 GHz receives |
| two plain `reboot` | SSH after 104 and 114 s; the real identity (from the `br-lan` address) both times |

- **`0019` + `0020`:** not refuted. 42 min in one run, then 5 min after the last start; a night is still needed.
- **D11 not reproduced.** The fault of §29 came from a crash *during* a reload; no crash, so no such recovery. This does not show that a recovery during a reload is now safe.
- **D9 fixed on the board.** The second start met the race: the daemon logged `waiting for the address of br-lan`, then connected 6 s later with the right identity.
- **RPS** 0/e/e after each start.

### 30.1 Frames lost in the output queues towards LAN1: none seen

Read-only count of `HARDWARE_MAX_6.12.md` ("Output queues: 32 buffers"), 30 s, Internet download by the Mac on LAN1:

| Load | sent by the CPU | `lan1` (q20) | Wi-Fi (q36) | missing | cpu0 |
|---|---|---|---|---|---|
| idle | 20,946 | 467 | 14,730 | -3 | 4 % |
| download, 263 to 301 Mb/s | 756,300 | 558,835 | 9,702 | 63 | 68 % |
| download, 279 to 309 Mb/s | 731,969 | 548,289 | 8,968 | 40 | 65 % |

40 to 63 frames in 550,000 are within the reading margin: **the 32-buffer limit does not explain the LAN1 download rate**. cpu0 is an average over 30 s with short pauses between tests.
**Towards Wi-Fi: not measured**, no Wi-Fi client under control. To do when the owner is back, during a large download on the phone.

### 30.2 Points closed without a Wi-Fi cut (15:25 to 15:35 local, same start as §30.1, uptime about 1 h 10)

- **One CI build, unchanged (R15).** The kernel and squashfs of `mtd7` are byte for byte those of the CI image `d3a1ee2` (first difference after the end of the squashfs, in the settings area). The overlay holds settings, host keys, logs and
  the nine Wi-Fi firmware files with the calibration: **no program, script or module**.
- **D10 fixed on the board.** After a restart of `i29-mqttd`, 18 discovery topics were announced again and 13 retained ones belonged to clients it had not seen. SIGUSR1: all 31 were emptied, 0 left (12 of 30 were left in §28.2).
  The daemon was started again and the 47 retained messages it does not send by itself were put back from a copy: nothing missing at the end. The `/pro/` button was not pressed.
- **IPv6 between LAN1 and Wi-Fi.** Mac on LAN1: neighbours found for 7 Wi-Fi clients on both bands, and the 6 tried answered 4 of 4 `ping6`. **mDNS** of three Wi-Fi clients arrives on LAN1.
- **DHCP:** a DISCOVER broadcast from LAN1 got its offer in 1.05 s through the i29. Renewal by a Wi-Fi client not watched. **SSDP:** 4 devices heard on LAN1 in 150 s, none a Wi-Fi client of the i29: still not proven over Wi-Fi.
- **NAS backup:** `i29-cfgexport check` answers `ok` and the export is a readable archive with the network and wireless settings. The scheduled fetch is **not set up** (no NAS key on the i29), so the whole chain stays untested on 6.12.
- **Temperature:** 69 to 74 °C during about 3 min of wired load near 300 Mb/s, 70 °C after. **Memory:** 22.5 to 24.2 MB available, no trend. No Oops, stall, lockup or `WARNING`; 0 rx/tx errors on every interface.
- **Seen again since, see §30.4:** `lan0` (the uplink, PoE) lost its link for 10.4 s at 15:01:28 local (uptime `2440.03`), then came back at 1 Gb/s. Nothing in the i29's log just before, no command from `/pro/`, no crash. The other end
  (switch or injector) was not checked. 
- **Not possible today:** numbered UDP from Wi-Fi to wired, and `iperf3` (in the image; no wired or Wi-Fi peer has it, nothing was installed on other machines).

### 30.3 Loss and latency under wired load, switch path, internal backup (17:14 to 17:20 local, read-only)

- **Losses under load are on the wired side, not on the Wi-Fi.** Pings from the Mac on LAN1, 100 each, at rest: 1 to 2 % lost, 4 to 5 ms on average for two steady 2.4 GHz clients. During an Internet speed test by the same Mac
  (about 290 Mb/s each way): 5 to 13 % and 13 to 14 ms. In a second pass the i29 itself and the home router, both without Wi-Fi in the path, lost 4 % each, as much as the Wi-Fi clients (5 and 6 %), while 20 pings sent **by the i29** to one
  of these clients during the load all came back. `softnet` drops 0, interface drops unchanged, 7 frames missing in the output queues of 808,000.
  Not located: the Mac's own adapter and queue, or the LAN1 receive path before Linux.
- **All LAN1 traffic goes through GSWIP-R port 0 and the CPU.** During a download, `gswipr_p0 tx_u` +219,700, `lan0` received +156,300, `lan1` sent +155,700. No frame bypasses the CPU. `rx_bad_descriptor=0`, no drop on ports 0, 8, 9.
  The jumbo pool has no usage counter in this image.
- **Interferer detection:** the driver logs nothing about what it detects, no line in `dmesg` or the log. An alert needs a change in the driver.
- **Internal backup:** the settings copy in `cfgbackup` is present (`I29CFG1`, 9,346 bytes, copy 15); `guard` and `rescue` are identical to the dump made before the installations. Restoring from it was not tried.
- **Idle-proof so far:** 2 h 56 since the last start, 21 clients, no firmware crash, detection on.

### 30.4 The uplink `lan0` loses its link several times a day (read-only, 18:28 local)

Rebuilt from the logs of 2026-12-22 kept on the Mac, starts and restarts left out. Local times:

| Drop | Image | uptime | back after |
|---|---|---|---|
| 05:03:08 | `349a500` | 6964 s | 13.5 s |
| 07:35:08 | `349a500` | 16085 s | 11.4 s |
| 10:00:07 | `c234dd0` | 1299 s | 10.4 s |
| 10:47:51 | `c234dd0` | 4163 s | 11.5 s |
| 11:40:46 | `c234dd0` | 7338 s | 10.4 s |
| 15:01:28 | `d3a1ee2` | 2440 s | 10.4 s |
| 17:30:42 | `d3a1ee2` | 11394 s | 11.4 s |

- **Seven drops, three images**, so not new in PR 93. `lan1`: none on the same images. Each time the link is back at 1 Gb/s full duplex. All `lan0` error counters are 0 (CRC, frame, carrier).
- **No trigger found.** Nothing in the log in the seconds before; no Wi-Fi crash; no regular interval. The two drops on `d3a1ee2` had no load test running. The settings copy that runs every 10 minutes was 2 to 4 min earlier: no link seen.
- **Earlier:** one drop on 2026-12-21 (uptime 401 s, 10.4 s). None in the serial capture of the image before `349a500`, about 9 h in two pieces with gaps. On Tenda's system no log covers this; on 2026-12-18 the same socket had fallen to
  100 Mb/s because of a **bad cable between the injector and the i29**, replaced that day.
- **Energy-Efficient Ethernet:** not readable (no `ethtool` in the image), no such setting in the configuration. Not excluded.
- **Answered on 2026-12-23: the switch, see §35.** Suspects of that day, not separated: the cable or plugs on either side of the PoE injector, the switch port, or the PHY of `lan0` under 6.12. Test: change the switch-to-injector cable, then the switch port, and count again.
  Touching the cable between the injector and the i29 cuts its power: only after the night run.

### 30.5 Phone speed tests on `d3a1ee2`, both bands (19:05 to 19:11 local)

Same Wi-Fi 6 phone, same place, Internet speed test in the browser; the i29 sampled every 2 to 3 s (read-only) during the last 2.4 GHz test and all the 5 GHz ones.

| Band | Down (Mb/s) | Up (Mb/s) | Signal at the i29 |
|---|---|---|---|
| 2.4 GHz, channel 11, 20 MHz | 30.7 / 50.6 / 61.7 | 87.1 / 71.6 / 104.6 | -40 to -42 dBm |
| 5 GHz, channel 36, 80 MHz | 265.5 / 277.8 | 278.4 / 273.9 | -36 to -39 dBm |

- **5 GHz: same as `c234dd0`** (267.8 / 289.2 that morning). The i29 sends 270 to 359 Mb/s from the second or third sample of each download. cpu0 is then 64 to 87 % busy. A third test was sampled, its result on the phone was not kept.
- **2.4 GHz: the download climbs slowly.** Third test, 3 s samples: 8, 40, 142, then 74 Mb/s (end of the phase). Upload: 136 to 162 Mb/s. cpu0 about 33 % busy at the peak, so not the limit. No increase of `tx_dropped`.
- **Cause unknown.** The 5 GHz downloads through the same uplink do not climb slowly, which points to the 2.4 GHz side: rate choice, aggregation, a busy channel (14 other clients on this band, neighbours not measured). No transmit rate or retry count is reported by the driver
  (`iw` shows none), so these cannot be told apart yet.
- The uplink `lan0` dropped again at 19:03:26 for 10.4 s (uptime 16959 s). Nobody touched the cable: this is the eighth drop of the day. The owner says the cable is new and good; next test, another port of the switch.

### 30.6 `lan0` drops: what differs from Tenda's system (read-only, 19:18 local)

*(The cause was found on 2026-12-23 and is not in the i29: §35.)*

- **PHY driver.** Under 6.12, `lan0` (`1a000000.gswitch:01`) and `lan1` (`1c000000.gswitch:05`) both run on `Generic PHY`, polled, ID `0xd565a409`. Tenda's kernel used `Lantiq XWAY VR9 GPHY 11G v1.4` with an interrupt for `eth1`. `lan1` has the same generic
  driver and does not drop: a difference, not a proof.
- **PHY firmware.** `phy11g_ip_BE.bin` in the image is byte for byte the "GPHY Firmware" of this router's U-Boot, minus its 64-byte header. Tenda's Linux then loaded `ltq_fw_PHY11G_IP_xRx5xx_A21.bin`: the same bytes too (compared on 2026-12-25 with the factory file, SHA-256 `d8269703…`). So each owner has it in Tenda's own firmware.
- **Tenda's record is not comparable.** No unexplained drop in about 23 h up to 2026-12-18 19:32 (`carrier_changes` 3, all at boot), but at 100 Mb/s because of the old cable. No long record at 1 Gb/s.
- **Next:** an image with the Lantiq PHY driver and a way to read EEE and the PHY registers. Another port of the switch is still worth a try: nothing was seen on the switch by the owner.

### 30.7 Local paths measured one by one, without the Internet (19:25 to 19:42 local)

Image `d3a1ee2`, RPS 0/e/e (Wi-Fi interfaces: `4`), CPU at 800 MHz. Read with [`path_load.sh`](../../tools/hwtest/path_load.sh) for 14 to 18 s inside each transfer. Rates are those of the i29's interfaces. NAS on the LAN0 side at 1 Gb/s (its own link not read),
Mac on LAN1 at 1 Gb/s, phone on 5 GHz, 80 MHz, -36 dBm. HTTP over TCP, not iperf3.

| Path | Streams | Mb/s | cpu0 | cpu1 | cpu2 | cpu3 | missing in the queues |
|---|---|---|---|---|---|---|---|
| LAN0 to LAN1 | 1 | 328 | 93 % | 32 % | 4 % | 39 % | 79 |
| LAN0 to LAN1 | 4 | 322 | 100 % | 61 % | 31 % | 2 % | -11 |
| LAN0 to LAN1, second pass | 1 | 353 | 93 % | 8 % | 64 % | 4 % | 61 |
| LAN0 to LAN1, second pass | 4 | 311 | 99 % | 51 % | 48 % | 40 % | 86 |
| LAN1 to Wi-Fi | 4 | 156 | 39 % | 13 % | 6 % | 8 % | -6 |
| Wi-Fi to LAN1 | 4 | 317 | 77 % | 10 % | 42 % | 7 % | 4 |
| LAN0 to Wi-Fi | 4 | 149 | 36 % | 18 % | 7 % | 9 % | 21 |

- **LAN0 to LAN1: `cpu0` is the limit**, with one stream as with four; the other cores have room left. RPS already moves the later part of the work to cpu1-3. What stays on cpu0 is the single receive queue of `eth0`.
- **Towards Wi-Fi: another limit, near 150 Mb/s, with cpu0 under 40 %.** Same with both sources (Mac, NAS), no drop counted. Yet Internet downloads on the same phone, 30 min earlier, passed at 270 to 359 Mb/s (§30.5). Not explained: short round trip and bursts, Wi-Fi aggregation, the test page or the phone (battery under 20 %).
  To repeat with iperf3 before drawing a conclusion.
- **Wi-Fi to LAN1:** 317 Mb/s, cpu0 at 77 %.
- One pass only for the Wi-Fi paths. Not measured: LAN1 to LAN0 and Wi-Fi to LAN0 without the Internet (nothing to receive on the LAN0 side), 2.4 GHz, the Mac's adapter without the i29. No setting changed, no Wi-Fi crash.

### 30.8 Four ways to share the forwarding between the cores (20:03 to 20:11 local, runtime only)

Image `d3a1ee2`, NAS (LAN0 side) to Mac (LAN1), HTTP over TCP, `rps_try.sh` and `path_load.sh` of [`tools/hwtest/`](../../tools/hwtest), 20 s per case, each series run twice. `now` is measured first and last in each series. cpu0 and cpu1 are two threads of one core (`thread_siblings_list` = `0-1`). Rate out of `lan1`, Mb/s:

| Case | RPS `eth0` / `lan0` / `lan1` | 1 stream | 4 streams | cpu0 | cpu1 |
|---|---|---|---|---|---|
| `now` | 0 / e / e | 378, 324, 320, 312 (mean 334) | 346, 298, 317, 310 (mean 318) | 96-100 % | 7-74 % |
| `c` | 0 / c / c | 381, 385 | 375, 380 | 97-100 % | 2-6 % |
| **`line`** | **2 / c / c** | **438, 430** | **436, 430** | 95-99 % | 78-82 % |
| `flow` | e / 0 / 0 | 294, 273 | 397, 424 | 64-100 % | 77-99 % |

- **`line` is the best and the steadiest: 430 to 438 Mb/s, +30 % with one stream and +36 % with four**, against the mean of `now`. cpu2 and cpu3 stay under 70 %; cpu0 is still full.
- **`c` alone gives about +15 to +19 %** : keeping cpu1 free helps cpu0, its twin. This also explains why `now` varies: it depends on whether the flow lands on cpu1.
- `flow` is worse than `now` with one stream.
- **Output queues:** `missing` up to 753 of 930,000 with `line` (753, 294, -440, 227), within -18 to 192 elsewhere. The reading margin is a few hundred, so not settled: to check over a longer run before making it permanent.
- Masks back to 0/e/e after each case and at the end. No crash, no restart, 20 to 21 MB free.
- Not measured: the other direction, traffic to and from Wi-Fi with these masks, packets out of order, latency under load.

### 30.9 The line masks checked over the wire: no loss, both directions faster (20:29 to 20:42 local)

Checks 1 to 4 and 6 of [`PACKET_STEERING_6.12.md`](../history/PACKET_STEERING_6.12.md) (PR 99), image `d3a1ee2`, masks set by hand then put back. A PC on the LAN0 side (1 Gb/s, full duplex) and the Mac on LAN1. Both ends run a small Python program that follows the iperf3 exchange, not iperf3 itself.

| Check | `0/e/e` (now) | `2/c/c` (line) |
|---|---|---|
| LAN0 to LAN1, 1 stream, 170 s | 370 Mb/s | **413 Mb/s** |
| Frames missing in the queues, read from quiet to quiet over 200 s | 0 of 6,388,896 | **0 of 7,615,483** |
| TCP retransmissions in these 170 s | 1491 | 1512 |
| UDP 300 Mb/s, 1400 bytes, 40 s, seen by the receiver | 0 lost, 0 out of order of 1,071,706 | 0 lost, 0 out of order of 1,071,747 |
| LAN1 to LAN0, 1 stream, 20 s, twice | 367, 355 | **416, 422** |
| LAN1 to LAN0, 4 streams, 20 s, twice | 355, 332 | **408, 416** |
| Ping during a transfer, 100: lost, mean, maximum | 0, 10.0 ms, 18.7 ms | 0, 9.4 ms, 15.6 ms |

- **All these checks pass.** The gain is 12 to 20 % here, less than with the NAS in §30.8 (+30 to +36 %). The `missing` frames of §30.8 were the reading margin.
- The long transfer lasted 170 s, not the 300 s of the plan. One second at 87 Mb/s with the line, not explained; the lowest second was 289 Mb/s with `0/e/e`.
- Retransmissions exist with both settings, for about the same volume, while the i29 loses nothing in its output queues: their place is not known.
- No ping lost at 370 to 416 Mb/s, against 4 to 13 % in §30.3 during an Internet test in both directions at once: that case was not repeated.
- Wi-Fi in both directions (check 5): §30.10. Still to do: the file itself in an image (check 7).

### 30.10 Wi-Fi with the line masks, and a slow local download (21:22 to 21:37 local)

A phone beside the i29, 5 GHz, -36 to -50 dBm, loads a page from a PC on the LAN0 side: 4 connections, 15 s per run. Image `d3a1ee2`.

| To the phone / from the phone, Mb/s | `2/c/c` (line) | `0/e/e` (now) |
|---|---|---|
| Phone on battery, run 1 | 118 / 334 | 126 / 323 |
| Phone on battery, run 2 | 105 / not valid (phone asleep) | 125 / 335 |
| Phone charging, run 1 | 122 / 365 | 138 / 349 |
| Phone charging, run 2 | 124 / 340 | 115 / 349 |

- **Check 5: the line brings nothing to Wi-Fi.** Mean to the phone 117 against 126 Mb/s, with runs from 105 to 138: a small loss is possible, not shown.
- **The local download is slow with both settings**, with cpu0 at 23 to 35 %. Internet tests by the same phone, masks `0/e/e`: 103.8 / 290.8 on battery at 26 %, then on the charger 166.0 / 300.6, 280.9 / 360.4 and 264.4 / 280.9. The i29 sent up to 335 Mb/s to it.
- The charger does not explain the local figure: 115 to 138 Mb/s with it too. Whether it explains the slow Internet tests is not known: three tests in a row, no return to battery.
- **A lead, not a proof:** after the runs, the PC's connections to the phone had a congestion window of 2 to 7 segments and 1 to 3 retransmissions for about 87 to 130 data segments. These connections had just carried uploads, so this is not a reading of the download itself. The PC uses `cubic`, which slows down at each loss. Losses, or frames out of order, between the i29 and the phone would give this picture. The Internet servers may use another method: not checked.
- The i29 shows no drop in the Wi-Fi queue (`fq_codel` 0), and `tx_dropped` of `phy1-ap0` stayed at 1367 between the two series.
- To do: read the PC's retransmissions during a download, and UDP towards the phone, before any change in the driver.

## 31. Image `6cdeea5` (PR 96): installed, both sockets at 1 Gb/s with the XWAY driver, lan0 still drops (2026-12-22, 21:42 to 22:26 local)

CI run 51135397531, unchanged. File `tenda_i29-guard-squashfs-sysupgrade.bin`, 6,422,799 bytes, SHA-256 `0d50d7336a797d1e1d5830ff144da5c7839f490dbd78871053c70ee3e769ea64`; settings and the 9 Wi-Fi firmware files kept. The package list inside the image has `uhttpd` 2026.11.05 and `ethtool` 6.15. Same method as for PR 93: Wi-Fi module removed, `sysupgrade`, restart by panic. One warning before the write, `VFS: Busy inodes after unmount of jffs2`, during the switch to the RAM disk; the settings were all there after the restart. Start confirmed to the boot guard.

**Sockets.** lan0 and lan1: 1000 Mb/s, full duplex. Driver of both: `Intel XWAY PHY11G (xRX v1.2 integrated)`, `irq=POLL`, so still no interrupt. `ethtool --show-eee lan0`: not supported.

**lan0 still drops (D12): the dedicated driver does not cure it.**

| Local time | Uptime | Length | Context |
|---|---|---|---|
| 22:13:44 | 1777 s | 10.4 s | Nothing started by hand, nothing else in the log at that second |
| 22:23:24 | 2358 s | 12.5 s | During the third Wi-Fi reload below, about 10 s after `wifi up`. The other four restarts had none, so a link with it is not shown |

`ethtool lan0` is the same before and after the first drop (partner included), and the switch counts no CRC error on lan0. Next step: change one thing outside the i29, the switch port or the injector, or swap the two sockets, and count. *(Settled: §35.)*

**Wi-Fi.** 30 minutes with 14 to 16 clients on 2.4 GHz and 2 on 5 GHz: no `244/2/34`, no other crash, no warning. Then from 22:20:

| Step | 2.4 GHz clients | 5 GHz clients | Crash |
|---|---|---|---|
| Before | 16 | 2 | 0 |
| 2.4 GHz stopped, then started, after 35 s | 12 | 6 | 0 |
| 5 GHz stopped, then started, after 35 s | 17 | 1 | 0 |
| Whole Wi-Fi reloaded, three times, after 40 s | 16, 15, 15 | 1, 2, 2 | 0, 0, 0 |

No `1138/2/9` either (D11 not seen). Clients came back on both bands each time.

**Access.** Ports 22, 53, 80 and 443 only, `/etc/shadow` 0600, a call to `file exec` through `/ubus` without a session is refused, MQTT connected with the right identity. Not done here: `/pro/` with a login, the refusal of the "Auto" channel on 5 GHz.

## 32. First night of image `6cdeea5`: no crash in 10 h 32, seven drops of lan0 (read 2026-12-23, 08:16 local, read-only)

Up since 2026-12-22, 21:44 local, without a restart. The Wi-Fi was restarted by hand between 22:20 and 22:24 (§31), then left alone.

- **Wi-Fi:** no `244/2/34`, no `1138/2/9`, no kernel warning. 15 clients on 2.4 GHz and 3 on 5 GHz, none under -80 dBm; 9 and 2 of them connected for more than 8 h 20. Free memory 20 to 22 MB, as at the start. MQTT connected.
- **lan0 (D12), all the drops of the run:**

| Local time | Uptime | Length |
|---|---|---|
| 22:13:43 | 1777 s | 10.4 s |
| 22:23:24 | 2358 s | 12.5 s |
| 23:20:06 | 5759 s | 11.4 s |
| 23:50:53 | 7607 s | 11.4 s |
| 00:43:38 | 10772 s | 12.5 s |
| 02:25:29 | 16883 s | 10.4 s |
| 03:13:34 | 19768 s | 12.5 s |

  None in the five hours after. 0 receive and 0 transmit error on lan0. **At the start, lan0 took 4.2 s** from `configuring for phy` (113.42 s) to `Link is Up` (117.61 s) with the same partner: a drop is longer than that negotiation.
- **lan1 dropped once,** for 4.2 s at 01:26 (13356 s). The Mac at the other end was on, cause not known. So "never lan1" is no longer exact, but the length is that of a plain negotiation.
- **What is missing:** the serial console was not recorded from about 23:51 to 00:52, nor after 01:26. The kernel log kept by the router covers the whole run.

**`/pro/` with a login** (rpcd script identical to the source of the image):

| Request | Answer |
|---|---|
| Six read pages | Right answers |
| Radio setting without a session | Refused by the access rules |
| 5 GHz on "Auto", width "auto" or 80 MHz; 2.4 GHz on "Auto" | Refused: the driver cannot choose a channel |
| 5 GHz, channel 140 at 160 MHz | Refused: 20 MHz at most |

The Wi-Fi settings and the radios were unchanged after these four refusals.

**Found: signing out of `/pro/` does not close the session on the router.** The page calls `session destroy`, which the access rules of the image refuse; the page ignores the answer. The session identifier stays valid until 300 s without use. Small risk, since the page forgets it. To do: allow `session destroy` in the access rules of the application, and test it. *(Corrected in image 13: §33.3.)*


## 33. Image `5c81b79` (PR 105, trial 13): installed, first checks passed, 400 Mb/s on the cables (2026-12-23, 08:21 to 11:20 local)

### 33.1 End of the run of `6cdeea5`

Stopped by the installation at an uptime of **12 h 44** (45,817 s at the last reading), not 24 h, on the maintainer's word: no firmware crash, no restart, 13 + 4 clients at the end. lan0 did not drop again after 03:13:34.

`phy_line` ([source](../../tools/hwtest/phy_line.c)) read both sockets at 08:21, after the seven drops, and then followed lan0 for 6,881 s: no drop, 0 idle errors.

| | lan0 (PHY 1) | lan1 (PHY 5) |
|---|---|---|
| Receivers, ours and the other side's | ok, ok | ok, ok |
| Master, conflict | master as asked, no conflict | the same |
| Events since the start of the PHY | negotiation complete, pairs swapped, link changed | the same |
| Registers 4 and 9 | `0de1`, `0700` | `0de1`, `0700` |

No "negotiation error", no "speed lowered", no "master/slave conflict" in a run with seven drops of lan0: several failed attempts in a row become less likely. The driver's marks (register 9 bit `0400`, register 4 bits `0c00`) were still there: the PHY does not seem to have restarted by itself.
**Limit:** nobody has checked that a PHY which restarts comes back without these marks. After the installation, lan0 and lan1 give the same marks, which only shows that the driver writes them at the start. No drop has been recorded by `phy_line` yet: which side loses the signal first is still unknown.

### 33.2 Installation

Raw CI image (run `51276546518`, 6,095,119 bytes, SHA-256 `d17607c790412d9e...`) with an archive of the settings and the nine Wi-Fi firmware files, as for the images before. The file with the firmware inside (`i29_prepare_install.py`) was not made: it needs squashfs-tools. **So a factory reset, or the button held for 5 s, would remove the Wi-Fi firmware on this installation.**
Back over SSH within about 2 minutes, start confirmed by the boot guard. Settings kept. `/lib/firmware` no longer holds the AX50's files.

### 33.3 Checks

| Check | Result |
|---|---|
| 30 minutes without touching it | No `244/2/34`, no `1138/2/9`, no kernel warning, 13 + 2 clients, 20 to 23 MB free |
| Each band stopped, then started | The other band kept its clients, the clients came back, no crash |
| Whole Wi-Fi reloaded, three times | 14 + 1 clients each time, no crash |
| Masks of `eth0`, `lan0`, `lan1` ([check 7](../history/PACKET_STEERING_6.12.md#checks-on-the-i29)) | `2`, `c`, `c` after the start, after the Wi-Fi reloads, after `firewall reload` and after `network reload` |
| `network reload` | The cables did not drop: no "Link is Down" for lan0 nor lan1 |
| Both sockets | 1 Gb/s, full duplex |
| `http://` | Answers 307 to `https://`, for `/`, `/pro/`, `/ubus` and the metrics |
| `/pro/`: login, six read pages, four impossible radio settings | Right answers, refused as before |
| **Sign-out, with the call the page makes** | **Session closed: the old one is refused.** Corrects §32 |
| Metrics over HTTPS | Read with the token, 401 without. A reader set to `http://` must now follow to `https://` and accept the certificate: not known whether there is one |
| Home Assistant | `i29-mqttd` connected to the broker with the right identity; entities not looked at |
| Wi-Fi chip temperature (`0025`) | 57 °C, one sensor for both bands; processor 65 °C |

### 33.4 Cables, reference before any switch of the packet path

A Linux server on the lan0 side, the Mac on lan1, a Python program that follows the exchange of `iperf3`, 30 s each. `short_path` and `rx_spread` at 0.

| | First run | Second run |
|---|---|---|
| LAN0 to LAN1, 1 connection | 412 Mb/s | 399 |
| LAN0 to LAN1, 4 connections | 401 | 411 |
| LAN1 to LAN0, 1 connection | 416 | 404 |
| LAN1 to LAN0, 4 connections | 410 | 397 |
| UDP at 300 Mb/s, LAN0 to LAN1 | 0 lost, 0 out of order of 803,639 | |

**Output queues** (file `queues`, patch `0007`): nothing dropped in the queues of lan0, lan1 and the Wi-Fi during these runs, with the limit of 32. More buffers would not help the cables. TCP still sent 870 to 2,634 segments again per run from LAN0 to LAN1: they are not lost in these queues.
The load of each CPU was not recorded in these runs (fault in the measuring script).

## 34. The switches of the packet path on the i29: `short_path` 3 doubles the speed of the cables (image `5c81b79`, 2026-12-23, 11:20 to 12:25 local)

First runs on the real chip, in memory only, one setting at a time, with the maintainer's agreement and after a second reading of the code for the caches. A Linux server on the lan0 side, the Mac on lan1, runs of 10 s (15 s for levels 0 and 1). The masks stay at `2`, `c`, `c`. Everything is back at 0 since.

| Setting | LAN0 to LAN1, 1 / 4 connections | LAN1 to LAN0, 1 / 4 | Load of the CPUs, 1 connection from LAN0 |
|---|---|---|---|
| All off | 417 / 405 Mb/s | 400 / 393 | 94, 66, 13, 95 % |
| `short_path` 1 | 398 / 394 | 381 / 393 | 80, 3, 10, 98 % |
| `short_path` 2 | 354 / 367 | 358 / 337 | 37, 5, 98, 3 % |
| **`short_path` 3** | **729 / 719** | **885 / 898** | 57, 3, 98, 6 % |
| `rx_spread` 2 | 316 / 305 | 314 / 300 | 18, 98, 8, 55 % |
| `rx_spread` e | 335 / 350 | 297 / 348 | 19, 57, 80, 95 % |
| `short_path` 3 and `rx_spread` 2 | 725 / 726 | 886 / 912 | 18, 36, 98, 6 % |

- **Only level 3 pays.** The hardware sends a buffer that it has filled itself, and takes it back: `resent` reached 8.8 million frames, `lent` came back to 0 and `free_standard` to 9,195-9,207, as before.
- Levels 1 and 2 free `cpu0` and `cpu1`, but the copy moves to the CPU that forwards, which is then full. They bring nothing alone.
- `rx_spread` makes one CPU full instead of `cpu0`, and drops some frames (3,678 on `cpu1` in all, 734 on `cpu2`, 330 on `cpu3`). It adds nothing to level 3 with these masks. Not needed.
- At level 3 the limit is again the CPU that forwards (98 % with one connection from LAN0).

**Data.** Compared by SHA-256 at both ends, 300 MB each way at level 1, 750 MB at level 2, 750 MB at level 3, 350 MB with `rx_spread` 2 and 350 MB with both: all identical. A damaged frame would be sent again by TCP and hidden, so the counters of the Linux server were read around each run from level 2 on: **0 wrong TCP checksum**, retransmissions no higher than with everything off. **Limit:** this counter only sees what LAN1 sends to LAN0. The Mac's own counters read 0 throughout and are not trusted. For the other way there is the UDP test:

| UDP | LAN0 to LAN1 | LAN1 to LAN0 |
|---|---|---|
| Level 2, 300 Mb/s | 0 lost of 402,099 | 0 lost of 402,049 |
| Level 3, 600 Mb/s | **736 lost of 803,088 (0.09 %)**, 0 out of order | 0 lost of 804,134 |

The 736 are not explained: the receiving program on the Mac, or the i29. The output queues of the i29 dropped nothing. *(A lead since: queue 35, towards the CPU, had dropped 104,545 frames by the evening, §38, most likely in the runs that filled the CPU: it drops when it is full on average, not at a burst. `frame_losses.sh` reads it.)*

**System:** no firmware crash, kernel log unchanged (910 lines), 14 + 1 clients kept, processor 71 °C after the runs, no drop of lan0 since the installation (`phy_line`, 1 h 53).

**Not done:** level 3 for hours (done since: §36, then the network stopped, §38), with Wi-Fi traffic (done since: §36, §37), towards a slow client (`refused`), with IPv6 or VLAN. A run with `rx_spread` e and SHA-256. The settings return to 0 at each restart.

**Fault of the measure, corrected:** a first series at level 2 was cut by the automatic switch-off left by the run before, and was done again. The table holds the second one.

**Small defect found:** `i29-thermal -h` does not print a help: any unknown option starts a second guard. It should be refused. *(Corrected in image 14: T136.)*

## 35. The drops of lan0 (D12) come from the switch, not from the i29 (read on 2026-12-23, 12:28 local)

The kernel log of a Linux server cabled to the same switch, read only, against the drops recorded on the i29:

- **All 14 drops of lan0 listed from 22 December 05:03 to 23 December 03:13 (§30.4, §32) are in the server's log, within one second:** 05:03:08, 07:35:08, 10:00:06, 10:47:51, 11:40:46, 15:01:28, 17:30:43, 22:13:43, 22:23:24, 23:20:06, 23:50:52, 00:43:39, 02:25:29, 03:13:35.
- There its own link is down for 10 or 11 s each time (29 times since 20 December), then back at 1 Gb/s.
- **The server's log shows losses of its link since 11 November at least,** on 25 different days, up to 14 in one day (9 December). For those before 22 December, only the server's side is known.

The drop of 22 December at 19:03:26 (§30.5) was not compared: it is missing from the list above.

What the two machines have in common is the switch: it restarts, or stops all its ports for a moment. **Why is not known:** its power supply, its outlet, heat or the switch itself.
Nothing to correct in the i29 for D12.
The single drop of lan1 (01:26, 4.2 s) is not one of these: the server lost nothing at that time. The Mac's log says nothing useful about it.

## 36. `short_path` 3 left on for 8 h 45, and a phone on 5 GHz (image `5c81b79`, 2026-12-23, 12:31 to 21:15 local)

Read only, except `short_path`, in memory. On since 12:31, but for about 80 s at 0 between 19:59 and 20:02, for the comparison below. A guard on the i29 looks every 20 s and sets it back to 0 at the first Wi-Fi crash, kernel warning, frame without buffer, or wrong TCP checksum in the i29's own traffic, and when free buffers or memory stay low. It never had to.

| Reading at 21:15 | Value |
|---|---|
| Uptime of image 13 | 10 h 45, no restart, no Wi-Fi crash, no `WARNING` or Oops |
| Lent buffers and memory | free standard buffers 9,188 to 9,207 at rest; 18 to 24 MB available, no trend |
| Output queues | `no_buffer=0`; no rx/tx error on lan0, lan1 or either band |
| Traffic since the start | about 64 GB through lan0 and 51 GB through lan1, most of it from the tests of §33 and §34 |
| Temperatures | processor 68 to 70 °C, Wi-Fi chip 59 to 60 °C |
| Clients | 15 to 18, most of them kept for nearly 8 h when read at 18:57 |

### A phone (Wi-Fi 6) on 5 GHz, 5 m away behind thick walls, -80 to -82 dBm

Between the phone and a Linux server on the lan0 side, TCP over HTTP, 4 connections, 15 s per run, channel 36, 80 MHz. The setting was changed between runs, in the order of the columns.

| Run | 3, first | 0, first | 3, second | 0, second |
|---|---|---|---|---|
| Download, Mb/s | 80 | 86 | 89 | 79 |
| Upload, Mb/s | 93 | 115 | 88 | 100 |
| CPU0 busy, download | 14 % | 22 % | 9 % | 20 % |
| CPU0 busy, upload | 16 % | 34 % | 16 % | 32 % |

- **Download: no difference.** No CPU above 22 %, nothing dropped, no frame missing beyond the margin of the reading: at this signal the radio link is the limit, not the CPUs.
- **Upload: about 16 % less at level 3** (90 against 107 on average). Two runs each on a weak link do not prove it. **To check** near the access point before level 3 becomes a default.
- **Level 3 halves the load of CPU0 in upload.**

### The switch again (D12)

Five more drops of lan0: 15:34:58, 15:45:43, 18:01:21, 19:38:03 and 21:07:52. The server on the same switch lost its link within one second each time. `phy_line` shows both receivers lost at the same moment, then the negotiation again, 11 to 14 s in all, with no idle error before. The i29 kept running.

### What this leaves for the work on speed

1. **Wi-Fi close to the access point, level 3 against 0:** not measured. The upload is the one to look at.
2. **The 736 UDP frames lost at 600 Mb/s from LAN0 to LAN1** (§34): not explained.
3. **Levels 1 and 2 and `rx_spread` brought nothing on the cables** (§34): the gain is in level 3 alone.
4. **D13, slow Wi-Fi download:** nothing new. These runs were too far away to say anything about it.
5. Not tried with level 3: a slow client that fills the buffers (`refused` did not move from 8,023), IPv6, VLAN, several SSIDs.

## 37. The phone at 2 m on 5 GHz: `short_path` 3 helps the Wi-Fi (image `5c81b79`, 2026-12-23, 21:35 to 21:40 local)

Same phone, server, page and order of runs as §36, now 2 m from the i29, -37 dBm, on battery. **It answers point 1 of §36: the lower upload seen at 5 m does not come back.**

| Run | 3, first | 0, first | 3, second | 0, second |
|---|---|---|---|---|
| Download, Mb/s | 154 | 125 | 154 | 119 |
| Upload, Mb/s | 419 | 341 | 358 | 357 |
| CPU0 / CPU2 busy, download | 15 / 12 % | 26 / 17 % | 16 / 14 % | 28 / 19 % |
| CPU0 / CPU2 busy, upload | 43 / 52 % | 78 / 55 % | 39 / 43 % | 79 / 50 % |

- **Download: 154 against 122 on average, 26 % more, the same in both pairs.** Two pairs of runs only.
- **Upload: 388 against 349 on average.** One run is clearly faster at level 3, the other equal: at least not slower.
- **At level 3, `refused` rose from 8,023 to 10,304, then to 10,613 during the two uploads.** In the first one, 821 frames were counted `rx_dropped` on `phy1-ap0` and 23 on lan0; none in the second, none at level 0. Not explained. `lent` was back at 0 after each run, `no_buffer` stayed at 0. *(Explained since: [T153](HARDWARE_MAX_6.12.md). `refused` loses nothing; the 821 were dropped by the queue of a processor above 1,000 frames.)*
- No Wi-Fi crash, no warning. Level 3 is on again since. *(The network stopped with it at 23:55: §38.)*

**From the Internet, level 3, a few minutes before** (Google's test, down / up in Mb/s): 167.8 / 216.9, 326.5 / 244.5, 323.0 / 229.6. The evening before, image `6cdeea5`, without `short_path`: 166 to 281 down, 281 to 360 up. The two evenings are not a comparison of the setting: other image, other hour.

**What this leaves:**

1. **The slow local download is still there** ([page](../history/WIFI_LOCAL_DOWNLOAD_6.12.md)): 154 Mb/s from the cable against 326 from the Internet to the same phone, with CPU0 at 15 % and nothing missing in the queues (10 and 20 frames, the margin of the reading). The CPU is not the limit. Reading 2 of that page (`ss -tin` on the sender) was not done tonight. *(Since T154 one program does it: E4 of [the trials](../guides/I29_TRIALS.md#on-any-image-nothing-is-cut).)*
2. **What `refused` and the 821 `rx_dropped` cost** during a fast upload at level 3: to read in the code first.

## 38. The network stopped with `short_path` 3, Linux still running (image `5c81b79`, 2026-12-23, about 23:55 local)

**At about 23:55 both cables and the Wi-Fi stopped carrying traffic. Two output queues of the packet hardware were full and no longer emptied. Only a restart brought the network back.** Level 3 had been on, in memory, for 11 h 24. That makes it the first suspect; it is not proved, and there is no such run at level 0 to compare with the same traffic.

### Times (local; the clock of the i29 is one hour behind)

| Time | Reading |
|---|---|
| 12:31 | Level 3 on. The uptime is about 2 h |
| 23:54:49 | Last client that joins the Wi-Fi: the network works |
| about 23:55:12 | Last sign of the clients: the first ones are removed at 00:00:12 "due to inactivity", 300 s |
| 23:56:30, 23:56:31 | SSH, then MQTT, lose their connection |
| 00:00:12 to 00:00:46 | All the Wi-Fi clients are removed. The access points still say they are up |
| 00:12 | No answer from the i29 on LAN0 (server) or LAN1 (Mac). Link of LAN1 up at 1 Gb/s |
| 00:19 | Serial console readable: uptime 13 h 49, load 0.02, same start as at 10:30 |
| 00:20 | Level back to 0: nothing changes |
| 00:21 | lan0 and lan1 set down, then up: links come back, traffic does not |
| 00:22 | Restart from Linux. At 00:24: both ports, Internet and 9 Wi-Fi clients work, level 0 |

### Readings before anything was changed (00:19 to 00:20, level 3 still on)

```
short_path: level=3 lent=0 loans=28073854 refused=11020 resent=24076846
queue=35 to=ep0  limit=32 waiting=0  in=3124762331 out=857486737 dropped=0,104545,0,0
queue=17 to=ep2  limit=32 waiting=0
queue=18 to=ep3  limit=32 waiting=0
queue=19 to=ep4  limit=32 waiting=0
queue=20 to=ep5  limit=32 waiting=43 in=452636089  out=655536425 dropped=17986,0,0,0
queue=28 to=ep15 limit=32 waiting=37 in=2843311712 out=959217120 dropped=1949,0,0,0
queue=36 to=ep8  limit=32 waiting=0
all waiting=80   cpu sent=81463641 no_buffer=0 received=0,76230003,0,0
free_standard=9125 free_jumbo=1023
eqm_cpu_pocc=00000050   rx_bad_descriptor=0
dma1tx_ch7 cctrl=00010f01 cdba=242f8000 cdptnrd=242f89f0 cis=0000000e cie=00000000
```

- **Queues 20 and 28 are stuck.** A minute later `in`, `out` and `waiting` are the same; only `dropped` grows (queue 20: 17,986, 18,038, 18,150, 18,193, 18,335, then 18,656; queue 28: 1,949 to 2,017). After the restart both are at 0 waiting.
- **`cpu sent` stays at 81,463,641:** nothing the CPU sends enters the hardware any more. `eqm_cpu_pocc` is 0x50 = 80, the number of frames that wait.
- **`dma1tx_ch7` does not move** (`cdptnrd` 242f89f0 in both readings).
- **The buffers are not used up:** 9,125 free standard ones, against 9,185 to 9,207 during the day; `lent` 0, `no_buffer` 0. `loans` and `resent` have not moved since the reading of 00:00:18.
- **Receive is not dead everywhere:** lan0 still receives (244 frames in 8 s, queue 35 empties, interrupt 47 counts). **lan1 receives nothing** (22,432,597 frames in every reading) although the Mac was sending. The counters of both access points do not move either.
- The counters of Linux still count frames as sent on lan1: nothing reached the Mac. `tx_packets` does not show this stop.
- **Kernel log: nothing.** No warning, no transmit timeout, no Wi-Fi crash. The last lines are the drop of lan0 at 21:07, 2 h 47 before, which the switch explains (§35).

### What this does not say

- **Which of the two queues stopped first, or whether both wait for the same thing.** The list of queue 28 and `dma1tx_ch7` were not read before the stop.
- **Whether level 3 is the cause.** The level acts on this path and nothing else was changed that day; the traffic was that of the household.
- `refused` went from 10,613 (22:39) to 11,020 (00:00) before the stop, without a test running. Same count as in §37 *(explained since, T153: no loss)*.

### Consequences

1. **`short_path` 3 must not become a default** before the cause is known. The trial planned until 2026-12-24 10:30 is over. The i29 runs at level 0.
2. **Going back to 0 is not a way out**, and neither is setting the ports down and up.
3. **The guard of the trial missed it.** It watched crashes, warnings, checksums, `no_buffer`, free buffers and memory: all stayed good. A guard must also watch a queue whose `waiting` is above 0 while `out` does not move, and a neighbour that no longer answers. The health guard only made the white light blink ("no internet"). The watcher on the Mac took an unreachable i29 for a quiet one; it now reports three failures in a row.
4. If it comes back: read `short_path`, `queues`, `status` and `cpu_cost` **twice, before any change**, on the serial console.

The full readings (`status` twice, log, kernel log, interrupts) stay on the maintainer's Mac: they hold addresses.

## 39. The network stop: more from the saved readings, and `i29-net-watch` while all works (image `5c81b79`, 2026-12-24)

### The two `status` readings of 00:20, about 7 s apart, during the stop (level 3)

| Counter | First | Second | Moves |
|---|---|---|---|
| `gswipr_p0` `tx_u` | 75,999,509 | 75,999,509 | No |
| `gswipr_p0` `tx_b` | 161,977 | 162,012 | **Yes, +35** |
| `gswipr_p8`, all | 0 | 0 | No |
| `gswipr_p9` `rx_u` / `rx_b` | 16,021,467 / 17,571 | the same | No |
| `eqm7_dma1rx0` `enqueued` | 76,230,003 | 76,230,052 | **Yes, +49** |
| `eqm_cpu_enqueued` | 81,463,641 | 81,463,641 | No |

- **Every `rx_tdrop`, `rx_fdrop`, `rx_crc` and `tx_drop` of the ports 0, 8 and 9 is 0**, in both readings. The same counters are 0 on a working i29 too, so this does not prove that the memory of the right switch had room.
- The way from the right switch to the CPU still worked, for broadcast frames only. Nothing came in by port 9.

### Did phones try to come back after 00:00:46?

**The log shows none:** no line of `hostapd` between 00:00:46 and the reading of 00:20, no authentication, no association, on either band. Before the stop there were several a minute. The log does not say whether the phones did not try or the Wi-Fi chip did not hear them. The maintainer was not asked what the phone showed.

### `i29-net-watch` without an option, 02:34, level 0, household traffic at night

Copied to `/tmp` from commit `afc40d6` (sha256 `e169e62c9a04fb50…`), run once over SSH. Return code 0, no error, no file written by it, i29 as before. `switches` and `losses` do not exist on image 13. Uptime 7,877 s, no queue waiting.

| Channel | `CCTRL` | `CIS` | `CDPTNR`, first and 10 s later |
|---|---|---|---|
| DMA1TX 0 | 01010101 | 0000000e | 24006668, 24006688: moves |
| DMA1TX 1, 2, 3 | 01010301, 01010501, 01010701 | 00000004 | do not move |
| DMA1TX 7 | 00010f01 | 0000000e | 244abd48, 244a8948: moves |
| DMA1TX 15 | 00050f01 | 0000000e | 1e54e008, 1e54e000: moves |
| DMA2TX 2, 3, 4 | 00010501, 00010701, 00010901 | 00000004 | not compared |
| DMA2TX 5 | 00010b01 | 0000000e | 1e545000 twice (list of 2) |
| DMA1RX 0 | 00010001 | 0000000a | 1e502000, 1e502008: moves |
| DMA2RX 0 | 00010001 | 0000000a | 24006668, 24006688: moves |
| DMA2RX 1, 2, 3, 14 | | 00000000 | not compared |

- **`CIS=0000000e` and `CCTRL=00010f01` on DMA1TX 7 are the normal values:** the same as during the stop. During the stop, only its `CDPTNR` stood still.
- **`RXnegotiated:on` and `TXnegotiated:on` on `lan0` and on `lan1`:** both neighbours can make the i29 pause. This does not take the PoE switch out of cause 1.
- In 10 s: queue 28 +2,326, queue 20 +79, `cpu sent` +5,452, `gswipr_p0` `tx_u` +4,046, `gswipr_p9` `rx_u` +2,419.
- On image 13 the reading of `chan_register` selects a channel without a lock (patch `0017` says so). **Do not run it while the Wi-Fi starts.** During a stop the risk is accepted.

Since the restart of 00:22, level 0: no stop, no Wi-Fi crash and no warning in 2 h 11. One drop of lan1 (the Mac), 4 s, at 01:48: not explained. None of lan0.

## 40. Image `eaf5e5e` (PR 116, trial 14): installed, first hour, and eight cuts of `lan0` under load (2026-12-24, 07:45 to 08:52 local)

### Before: the night on image 13 at level 0

From 00:22 to 07:45: no stop, no Wi-Fi crash, no warning, no queue waiting. `lan0` lost its link five times (03:40, 04:20, 05:46, 06:09, 06:54) and came back by itself in 10 to 14 s (D12, the switch).
Seven hours do not acquit level 3: on 2026-12-23 the network stopped about 13 h 25 after the start, and 11 h 24 after level 3 was switched on.

### The installation

- Run 51505517930, `guard-squashfs-sysupgrade.bin`, sha256 `7f2dcce6…`. The four sums of the artifact are right. Full copy of `firmware` (image 13) kept and compared before writing.
- Same way as image 13: `sysupgrade -f` with an archive of the settings and the nine Wi-Fi files (squashfs-tools is not on the Mac, so `i29_wifi_fw.py image` was **not** tried on this i29). The check of image 13 accepted it.
- Kernel message during the upgrade, on image 13, after the switch to the ramdisk: `VFS: Busy inodes after unmount of jffs2`, `fs/super.c:647`. No visible effect.
- First answer on the network 121 s after the start of the kernel. The guard counted the start as good before 240 s. Settings, SSH keys and the identity in Home Assistant are the same.

### First checks

| What | Read |
|---|---|
| Wi-Fi | Both bands up, 12 clients on 2.4 GHz, 2 on 5 GHz. Of the 7 whose address the Mac knew, 5 answered a ping |
| `lan0`, `lan1` | 1 Gb/s, `flow control off`. `ethtool -a`: `RXnegotiated:off`, `TXnegotiated:off` on both (on with image 13) |
| Speed, TCP, 30 s, level 0 | `lan0` to `lan1` 400 Mb/s (4 streams); `lan1` to `lan0` 402 (1 stream) and 407 (4 streams). Image 13: 393 to 417. **The end of the pause frames costs nothing here** |
| UDP `lan0` to `lan1` | 300 Mb/s asked, 300 received, 84 frames lost of 803,698 |
| After one hour | Processor 69 °C, Wi-Fi chip 60 °C, 20 MB available, no warning, no Wi-Fi crash |

### Cuts of `lan0` during a transfer (steps 3 and 4 of [the analysis](NETWORK_STOP_2026-12-23.md))

`switches` and `queues` were read about once a second. Four TCP streams each time, level 0.

| Test | Load | Highest `used` read (left / right) | Queues 20, 28, 36 | After |
|---|---|---|---|---|
| `ethtool -r lan0`, 3 times | `lan0` to `lan1` | 6 / 7 | 0 waiting in every reading | `used` back to 0, traffic goes on |
| `ethtool -r lan0`, 3 times | `lan1` to `lan0` | 6 / 12 | 0 waiting | The same |
| `ip link set lan0 down`, then `up` | `lan0` to `lan1` | 0 / 3 | 0 waiting | The same |
| `ip link set lan0 down`, then `up` | `lan1` to `lan0` | 0 / 0 | 0 waiting | The same |

- While `lan0` is down, both switches hold 0 pieces and port 15 says `waits=0 ready=0 link=0`. **Nothing piles up behind it, so nothing here asks for port 15 to be closed too.**
- Over all of this, `losses` shows only `tx_drop=24 rx_crc_error=2` on `gswipr_p15`.
- Limits: one reading a second can miss a short peak; TCP slows down by itself when the link goes, so few frames are sent to a dead port. Level 0 only.

### `used` with household traffic

| When | Left | Right |
|---|---|---|
| 200 s after the start | 0 | 0 |
| Every 5 minutes from 13 min to 64 min, 11 readings | 0 each time | 0 each time |
| 65 min, `i29-net-watch` | 0 | 0 |

- **No leak of the right switch's memory (cause 2) in the first hour at level 0.** One hour proves little. The reading goes on for 24 h.
- One drop of the real switch at 08:51:38 (11 s): `lan0` came back, `used` 0 one minute later.
- `/etc/i29_net_stall.txt` does not exist: the guard has seen nothing.

**What this says about D14:** a cut of `lan0` alone does not stop the network on image 14 at level 0. It does not say what happened on image 13, which obeyed pause frames and was at level 3. The cause stays open.

Not done: guests with two phones, the night, step 6 (level 3), which waits for the maintainer.

### Group frames: nothing lost with 14 Wi-Fi clients (2026-12-24, 08:59 local, uptime 1 h 11)

Step 1 of [Group frames: one copy for each client](HARDWARE_MAX_6.12.md), read with `frame_losses.sh` for 12 s: once with the household alone, then three times with 120 addresses asked by the i29. 12 clients on 2.4 GHz, 2 on 5 GHz, level 0.

| Run | Linux to the Wi-Fi | Queue 36, in and out | Lost in queue 36 | Any other loss |
|---|---|---|---|---|
| Household alone | 5,591 | 5,075, 5,075 | 0 | None |
| Group frames 1 | 8,310 | 8,358, 8,358 | 0 | None |
| Group frames 2 | 7,515 | 7,529, 7,529 | 0 | None |
| Group frames 3 | 8,415 | 8,443, 8,443 | 0 | None |

- **With 14 clients no copy is lost.** The queue takes 32 at once and one broadcast makes 14 here, so this does not test the fault itself, which needs more than 32 clients (W8) or several broadcasts at the same instant.
- The small differences between Linux and the queue go both ways: the counters are not read at the same instant, and the household was using the network.
- **A counter to correct:** `losses` gives `gswipr_p15 out=0` all the time, though `lan0` sends. `frame_losses.sh` therefore prints `out by lan0 ... missing 4,239`, which is not a loss: queue 28 let everything out, and `lan0` carried 402 Mb/s this morning.
  *(Cause read since, T162: the switch counts these frames in another table. Patch `0021` reads it, [explained here](HARDWARE_MAX_6.12.md#what-lan0-sends); on the i29 since image 15, §52.)*

## 41. Two features tried for the first time: band steering and the Wi-Fi health of each device (image `eaf5e5e`, 2026-12-24, 09:56 to 10:16 local)

Asked by the maintainer. Level 0, no Wi-Fi reload, no crash, no warning. Both stay on; the settings before are kept on the Mac.

### Band steering (`usteer`)

Switched on by `uci` with the values that `/pro/` proposes: 802.11v on, 2.4 GHz threshold -67 dBm, 5 GHz threshold -75 dBm, difference 7. Then `/etc/init.d/usteer restart`; the networks stay up.

| Device | What happened |
|---|---|
| A, 5 GHz at -87 dBm | Beacon request sent and acknowledged, then moved to 2.4 GHz, where it is at -70 |
| B, 2.4 GHz at -63 dBm | Accepted the invitation (`status_code=0`), on 5 GHz at -66 in the same second |
| C, 2.4 GHz at -66 dBm | Accepted, on 5 GHz at **-81** |
| D and E, 2.4 GHz | Accept every invitation and never move: invited again every 2 minutes. They may only have 2.4 GHz |
| F, 2.4 GHz at -64 dBm | Refuses each time (`status_code=7`) |

- **802.11k and 802.11v work on the real chip.** This was only simulated until now.
- **-67 dBm is too low here.** Device A went to 5 GHz and back twice in 10 minutes: 5 GHz reaches it 15 to 20 dB weaker, under the threshold that sends it back.
- With **-60 dBm** (`band_steering_min_snr`), no device changed band in the 9 minutes that followed the last return of A. To be read again after a night. The value that `/pro/` proposes should follow if it holds.

### Wi-Fi health of each device in Home Assistant

`i29mqtt.health.enabled=1`, then restart of `i29-mqttd`: connected again to the broker in 1 s. 22 `health` topics, with signal, band, reconnections in 24 h and a problem flag. The flag is right for a device at -81 dBm (`weak_signal`, limit -80). How the entities look in Home Assistant was not checked.

### First results after 1 h 20 with the two features on (11:27 local, uptime 3 h 39)

| What | Read |
|---|---|
| Band changes at -60 dBm | **None since 10:07:52**, so 79 minutes (time since association of the 16 clients, and the log). Twice in 10 minutes for device A at -67 |
| Clients | 12 on 2.4 GHz, 4 on 5 GHz. 2 on 5 GHz before the activation |
| Device A | Still on 2.4 GHz at -71 dBm. No longer pushed to 5 GHz |
| Device C | Still on 5 GHz at **-81 dBm**, moved there at -67. It was not sent back to 2.4 GHz |
| Devices D and E | 34 invitations accepted in 70 minutes, no move: useless, and harmless so far |
| Device F | Associated again on 2.4 GHz at 10:51:41, about a minute after a drop of `lan0`. Cause not known |
| `used`, both switches | **0 in the 42 readings** from 08:00 to 11:25, one every 5 minutes |
| `lan0` (D12, the switch) | Four drops by itself since the installation: 08:51, 09:37, 09:38 and 10:50. The last one lasted 10 s; `used` still 0 after |
| Kernel, Wi-Fi | No warning, no Wi-Fi crash. Processor 68 °C, 18 MB available |

- **-60 dBm looks right**, but 79 minutes of daytime are not the night that T163 asks for.
- **Not answered: is device C better off?** It has a weak signal on 5 GHz and its speed was not measured on either band.
- For D14, the network has held 3 h 39 on image 14 at level 0. The stop of 2026-12-23 came after about 13 h 25, so this proves nothing yet. The watch goes on until 2026-12-25, about 07:50.

## 42. Image 14: a new firmware assert after 6 h 44, and a phone that changes band (2026-12-24, 12:51 to 14:36 local)

Level 0, steering and Wi-Fi health on (§41).

### The assert: 170 / 18 / 4, not seen before

```
[24293.824552] FW MAC_EVENT_IND (0x3338): event=4 core=0 line/cause=170 status=0xee01647f epc=0x91da2b85 file=18 group=4 origin=1 if=0
```

- **First firmware assert on image 14, and not the one of D2** (244 / 2 / 34, every 208 s). No earlier line with 170, file 18, group 4 in this log. The interferer detection is on, as in the image.
- **It came in the same second as a change of band.** 14:31:59: a device goes from 2.4 to 5 GHz. 14:32:12: it associates again on 2.4 GHz. 14:32:13: `hostapd` prunes its association on 5 GHz, and the firmware asserts.
- **This is a coincidence in time, not a proof.** `hostapd` logged 12 changes of band from 13:33 to 14:32, 7 of them from 5 to 2.4 GHz. Only the last one asserted. What differs: it had been on 5 GHz for 13 s only. But the phone below did the same after 6 s at 13:33:09, in the other direction, without an assert.
- **Was it the steering?** The log holds no answer of this device to an invitation, so it seems to have moved by itself. The requests that get no answer are not logged.
- Recovery complete 4.05 s after the assert. All devices had to associate again, most of them within 17 s (18 connected at 14:35, as before). Afterwards both bands receive (625 and 110 frames in 5 s) and `first_checks.sh` gives no other failure. D11 did not come back.
- The cables did not stop, `used` is 0 on both switches, and `/etc/i29_net_stall.txt` does not exist.
- The watch goes on with this assert as its starting point. **The 24 h without an assert (R5) are not reached on this run.**

To look for in the driver: the order in which a station is removed from one radio while it is added on the other (same address, two VAP).

**Answer, the same day (T165, read and simulated, not on the i29):** not the order. `core=0` is the processor of 2.4 GHz, which the device had just joined. The firmware stops when a Wi-Fi 6 client mixes several kinds of traffic in one
frame, and our driver told the clients that they may. [Analysis](WIFI_APP_FATAL_ANALYSIS.md#11-another-assert-170184-t165), patch `0036`.

### The phone, moved around the house

| Local time | Where it is, by its signal | Down / up, Mb/s |
|---|---|---|
| 13:30 | 5 GHz, -47 dBm, next to the i29 | 308.1 / 273.4 |
| 13:32 | 5 GHz, -77 dBm | 43.7 / 83.0 |
| 13:33 | 5 GHz, about -65 dBm | 235.3 / 99.7 |
| 13:44 | **2.4 GHz**, -76 to -79 dBm | **3.0 / 1.3** |

- A change of band takes about one second. The phone decided the first four alone, for example when 5 GHz fell to about -90 dBm.
- **The steering did what it is for at 13:51:30:** the phone was next to the i29 on 2.4 GHz at -42 dBm; after more than two minutes above -60 it was invited, accepted, and was on 5 GHz at -35 in the same second. It stayed there until the assert.
- **The "5 GHz threshold" acts on both bands.** At 13:44:43, with `roam_trigger_snr` at -75, usteer invited the phone from 2.4 GHz at -76 dBm to 5 GHz, where it was at **-82**. The phone accepted (`status_code=0`), then went back by itself 34 s later. usteer probably still held an older, stronger 5 GHz signal; its table was not read at that moment.
- Before the invitation, usteer asked for a beacon report about every 10 s, during the speed test. The answers were empty.
- Since 13:45:27, `roam_trigger_snr` is **-85**. For T163: the text of `/pro/` ("5 GHz threshold") is misleading, and -75 is too high here.
- 3.0 / 1.3 Mb/s on 2.4 GHz at a signal where 5 GHz gave 43.7 / 83.0: one more sign of D13. The requests above and the change of band at the end may have made it worse.

### Two more readings of the trial list

- E1, 12:56 local: 0 failure.
- E8: the copy of the settings outside `/overlay` can be read, 12 files, written after the change of §41. The extracted file was erased.
- `lan0` was lost again at 11:57, 13:19, 13:26 and 14:02 (D12). `lan1`, the cable of the Mac, was lost once for 5 s at 13:44:50; cause not known.

### The afternoon after the assert (read at 17:29 local, uptime 9 h 41)

| What | Read |
|---|---|
| Firmware asserts | **Still one.** None in the 2 h 57 since the recovery |
| Changes of band since the assert | **9 without an assert, 4 of them from 5 to 2.4 GHz.** Twice within one second for the phone at 15:31:34. With the 12 before: 21 changes, one assert |
| Steering | At 14:38:53 the phone, on 2.4 GHz since the recovery, was invited, accepted and went to 5 GHz |
| Network | No stop. No kernel warning. `/etc/i29_net_stall.txt` does not exist |
| `used`, every 5 minutes from 08:00 | 0 on both switches in 94 readings of 95. One reading of 2 on the right one at 11:50, back to 0 at the next |
| Output queues | No frame waiting, none dropped |
| `lan0` (D12) | Three more drops: 15:10, 15:21 and 15:30, 11 to 12 s each. None since, for 2 h |
| Clients | 12 on 2.4 GHz, 6 on 5 GHz. One 2.4 GHz device left and came back several times from 14:17, absent since 16:35: the reason is not known |
| Heat, memory | Processor 70 °C and Wi-Fi chip 62 °C at most; 17.0 MB available at least |
| `first_checks.sh` | One failure: the assert already counted |

- **The change of band alone does not cause D15:** the same sequence was seen 9 more times without harm.
- For D14: 9 h 41 at level 0. The stop of 2026-12-23 came after about 13 h 25, so the evening and the night still count.
- **A hole in the notes of the Mac:** its recordings stopped between 15:41 and 17:29. The i29 did not restart (its uptime goes on), and its own log covers the changes of band, the links and the asserts of that time. `used` and the temperatures were not read then.

### Printing from the phones (trial E20, 19:51 to 20:00 local)

**An Android phone and an iPhone both print** on the Brother DCP-L2530DW, a 2.4 GHz client of the i29.

- **The failure was not the i29's.** Brother's application said "Connexion impossible" and gave the printer's own Wi-Fi Direct network as the SSID of the phone. The Android phone printed once the maintainer had been told to forget that network and to choose the printer again, or to enter its address by hand; which of the two was enough is not known. The iPhone never had the problem.
- **Discovery (mDNS) from a Mac:** the printer answered 15 questions of 15 by the cable, and 12 of 15 from 5 GHz. A few group frames are lost on the Wi-Fi; the cause was not looked for (see audit A9).
- No isolation: `ap_isolate=0`, no isolated port in the bridge, multicast snooping off. Ports 631, 9100, 80 and 515 of the printer answer the Mac.
- The other half of E20, finding a television or a speaker from the phone, is still to do.

## 43. Image 14: 24 hours at level 0 (image `eaf5e5e`, 2026-12-24, 07:47 to 2026-12-25, 07:51 local)

**The i29 ran 24 h 03 without a restart and without a network stop. The Wi-Fi firmware crashed once (D15, §42), and not again in the 17 h 18 that followed.** `short_path` 0, band steering and the Wi-Fi health of each device on since the first morning. Household traffic only: no load was made on purpose in the evening nor in the night.

| What | Read |
|---|---|
| D14 | **Not seen.** The 13 h 25 after which it came on 2026-12-23 were passed at 21:12. `/etc/i29_net_stall.txt` does not exist |
| `used`, every 5 minutes | 0 on both switches in 265 readings of 267. The two others, 2 at 11:50 and 1 at 01:10, on the right switch, were back to 0 at the next. No reading from 15:41 to 17:29 (hole of the Mac, §42) |
| Output queues, 17:29 to 07:49 | No frame dropped, none waiting |
| Kernel | No warning, no fault |
| `lan0` (D12) | 22 drops in 24 h, 3 of them since 17:29. The two of the night: 00:19 and 03:33, 10 to 12 s each. `lan1`: 1 since the start, none since 17:29 |
| Memory available, 17:29 to 07:49 | 19.3 MB at the beginning, 19.4 at the end, 16.8 at least: no growth seen |
| Heat, 17:29 to 07:49 | Processor 71 °C and Wi-Fi chip 61 °C at most |
| Traffic, 17:29 to 07:49 | In and out, GB: `lan0` 8.0 and 10.4, `lan1` 4.0 and 2.2, 2.4 GHz 0.8 and 1.4, 5 GHz 1.5 and 1.3 |
| Clients | 11 to 13 on 2.4 GHz, 5 to 7 on 5 GHz |
| `first_checks.sh` at 24 h | One failure: the assert of §42, already counted |

### Band steering over the night (T163), 22:00 to 07:50

- **One device changed band, 12 times**; none of the others did. Over the whole day it made 42 changes of 46. It accepted 2 invitations in the night: the log does not say what caused the other changes, the device or the i29. At 07:50 it was on 5 GHz at -78 dBm.
- **A useless invitation, about every two minutes:** a device on 2.4 GHz accepts each time, and the target it names is the 2.4 GHz network it is already on. 291 times in the night, 583 since the first morning. No harm seen.
- **Another device refuses** (`status_code=7`) at about the same pace: 117 times from 23:22 on. `usteer` goes on asking.
- **The device that changed 12 times is a phone, and it does not confirm the thresholds yet.** Its signal at the moment of each change was not recorded: neither the log nor `usteer` keeps it. In the morning, on 5 GHz, the i29 gave -79 dBm (-73 on average), above the -85 of `roam_trigger_snr` and far below the -60 of `band_steering_min_snr`. Its signal must be read during a change before the values are proposed to others.
- The other devices give no argument against the values: they did not move.
- **The signal that the driver gives looks frozen, and `usteer` decides on it.** The phone's was -79 and -73 in all of 37 readings over 12 minutes, while its `inactive time` moved between 0.1 and 19 s, so frames did arrive. Six readings of all 17 devices, 5 s apart, gave the same value for 15 of them, and 1 dB of difference for the two others. Most values were within 1 dB of those of 07:50, 25 minutes before. Devices that do not move also have a steady signal, but not to the decibel.
- **Confirmed in the code of `dev` (2026-12-25, not on the i29): received data never refreshes it.** `wave600_dma.c` writes the signal of a client only when it sends a management frame or a frame of the key handshake. The path of ordinary data updates `last_rx` and the counters, not the signal: this is why `inactive time` moved and the signal did not. The periodic reading that refreshes it on the AX50 (`PHY_STATUS`) does not exist for the firmware of the i29: its buffer is never allocated. In image 14 and 15 `stats_period` changes nothing to it: it brings the transmit rate and the retries only. **So a client keeps the signal of its last management frame, possibly for hours, and no threshold can be judged before this is corrected.**
- **The average could hardly go down** (read in the code, repeated on the simulated firmware). It was kept in whole dB and rounded towards zero: a signal up to 7 dB weaker did not change it, one a dB stronger raised it at once. The -79 and -73 of the phone fit: one more frame at -79 leaves -73. `usteer` reads the average only, so it compared its thresholds with a value up to 7 dB too high.
- **Both are corrected in `0053` and `0054`** ([README](../../research/kernel-6.12/wave600-gen6b/README.md)), for the image after the 15th: W19 in the [plan](../PLAN.md).

### Silent devices (E75, W16)

The log of the i29 went back to 23:42. From then to 07:50: **no removal for inactivity** (`disassociated due to inactivity`: 0). The 5 lines `deauthenticated due to inactivity` are all of the device that changes band, for the band it had left.

### The renewal of the group key, after 24 h

At 07:49 the i29 renewed the group key of both bands. **16 devices of 18 answered. Two on 2.4 GHz, received at -75 dBm, did not** (`group key handshake failed (RSN) after 4 tries`): they were disconnected and came back 16 s later. Seen once, the only renewal in that log. Whether they slept or the frames were lost is not known. To be looked at again at the next renewal: the same two devices each day would be a defect.

### The figures of image 14, to compare with image 15 (2026-12-25, 08:00 to 08:11 local)

`short_path` 0, `iperf3` protocol, 15 s for each figure, TCP, between a Linux server on the `lan0` side and a Mac. Same place for all. No new assert.

| Path | To the Mac, Mb/s | From the Mac, Mb/s | `cpu0`, the busiest |
|---|---|---|---|
| `lan0` to `lan1`, 1 connection, twice | 397, 400 | 367, 376 | 83 to 91 % |
| The same, 8 connections, twice | 372, 384 | 381, 382 | 89 to 94 % |
| `lan0` to 5 GHz, 80 MHz, -40 dBm, 4 connections, three times | **85, 73, 96** | 201, 281, 259 | 20 to 21 % down, 48 to 69 % up |
| `lan0` to 2.4 GHz, 20 MHz, -36 dBm, 4 connections, three times | **42, 40, 41** | 102, 101, 102 | 11 to 13 % down, 33 to 36 % up |

- Between the cables, UDP at 300 Mb/s: 401,880 frames received, none lost, none out of order.
- **On both bands the Mac receives about 2.5 to 3 times slower than it sends**, with a processor nearly free and 2,500 to 3,100 segments sent again in 15 s. This is the slow local download of [`WIFI_LOCAL_DOWNLOAD_6.12.md`](../history/WIFI_LOCAL_DOWNLOAD_6.12.md), now also on 2.4 GHz and with another client than the phone. The cause is not shown here.
- **The figures of 2.4 GHz repeat to within 2 Mb/s:** the best ones to judge the switches 3 to 5. Those of 5 GHz vary by 30 %, so a small gain there would prove nothing.
- For 2.4 GHz, `usteer` was stopped for three minutes and the Mac refused on 5 GHz for seven. `usteer` runs again.
- Discovery of the printer, 30 mDNS questions: 28 answers from 5 GHz, 27 from 2.4 GHz, 30 by the cable.
- **Still missing: E69, a phone far away**, which needs the maintainer.

## 44. Image 15 (`0a441b0`): installed, first 42 minutes, and the phone before and after (2026-12-25, 09:13 to 10:05 local)

**Image 15 runs on the i29 since 09:22, every switch off. 42 minutes without an error at the time of writing: the clean hour ends at about 10:30.** No conclusion yet about D14 or D15.

### Installation

- **The image was completed with the nine Wi-Fi files by `i29_wifi_fw.py image`, for the first time on this i29 (C1).** Done on the maintainer's own Linux machine, which has squashfs-tools 4.6.1. From the CI image `tenda_i29-guard-squashfs-sysupgrade.bin` (SHA-256 `cbd7f688…802a8ce7`, run 51666163008).
  The two root file systems were unpacked and compared: nine files more, all else identical (`/dev/console` could not be unpacked there, only listed).
- `sysupgrade -T` accepted it. The settings were kept with plain `sysupgrade`, without an archive. As for the images before, the Wi-Fi driver was unloaded first and the restart made by a panic on purpose. The `reboot -f` at the end of a plain `sysupgrade` is still not tried.
- **SSH was back 233 s after the start of the installation**, not two minutes.
- `first_checks.sh`: 0 failure, with `they are in the image: a factory reset keeps them`. Only the calibration copy is left in `/overlay/upper/lib/firmware`. **The factory reset itself was not tried.**
- Kept: steering, Wi-Fi health, MQTT, the sign-in.
- What the i29 announces is what E69 and E67 expect: no RX STBC, a PPE threshold, HE MAC `0x000112801040`, no `Multi-TID`.
- `dmesg` says three times `HE_MU_OPERATION (0x047A) enable=1 failed: -122`, and once `GET_MAC_VERSION send failed: -122`. **Image 14 said the same.**

| After 42 minutes | Read |
|---|---|
| Asserts, kernel warnings, network stop | None |
| `used`, both switches, every 2 minutes | 0 |
| `lan0` (D12) | 1 drop, 10 s, at 09:35 |
| Memory available | 21.6 to 23 MB |
| Clients | 13 on 2.4 GHz, 2 on 5 GHz (13 and 5 before the installation) |
| Processor, Wi-Fi chip | 68.8 °C, 56 °C at the start |

### The phone: Google's test, Mb/s

| Image, place | Received | Sent | Band and signal read on the i29 |
|---|---|---|---|
| **14, far away** (E69 "before"), 09:15 | 20.1 | 4.0 | 2.4 GHz all along, about -70 dBm |
| 09:16 | 22.3 | 12.2 | **Four changes of band during the test**, 5 GHz at -88 and -96 dBm: hard to compare |
| 09:19 | 31.5 | 10.6 | 2.4 GHz all along, -75 dBm |
| **15, at 2 m**, 09:33 | 137.3 | 249.0 | 5 GHz, -46 to -55 dBm |
| 09:34 | 302.8 | 287.0 | 5 GHz, -54 to -50 dBm |
| 09:34 | **342.2** | **358.6** | 5 GHz, -50 dBm |

- **At 2 m, no gain can be claimed for the image yet.** The last test is above the one of image 14 next to the i29 (308.1 and 273.4, §42), but the three differ by a factor of 2.5, and rates close to these were seen before (§30.10).
- **E69 is not finished:** the "after", at the far place, is missing. Google's test was used, not `iperf3`, and 5 GHz alone was not measured there.

### The phone far away: its signal does move, at a new association (T163, T183)

Read every 5 s on image 14:

- 09:13:05 on 5 GHz at -81 dBm, then -88, then -93: at 09:13:15 it is on 2.4 GHz. **It left at about -88 to -93, below the -85 of the threshold.**
- 09:15:55 to 09:16:43: 2.4 to 5 GHz, back, 5 GHz again, back. No answer to an invitation is in the log at these moments, so the phone probably chose by itself. On 2.4 GHz the i29 had it at -45 to -70 dBm, and on 5 GHz at -73, then -88 to -96 dBm.
- Between two associations the same value stays for up to a minute, as §43 says.

### Next

The clean hour, then the switches in the order of [`TRIAL_15_SWITCHES.md`](../history/TRIAL_15_SWITCHES.md). **On 2026-12-25 at 09:39 the maintainer also agreed to `short_path` 3 until the evening, and to the direct way between the cables (`right_fdb`) for ten minutes.** `shortcut` 2 is not part of it.

## 45. Image 15: the clean hour, then every switch, one at a time (`0a441b0`, 2026-12-25, 10:30 to 11:25 local)

**The two sockets exchange frames without the processor: 929 to 941 Mb/s both ways, with every CPU at 6 % or less.** First time on the i29. No firmware assert, no kernel warning, no damaged transfer in the whole session.
A PC on `lan1`, a server on the `lan0` side, TCP by a small Python program of our own (not `iperf3`), 10 to 12 s each. The clean hour ended at 10:30: 0 assert, 0 warning, `used` 0, one drop of `lan0`.

### Between the cables

| Setting | `lan0` to `lan1`, Mb/s | `lan1` to `lan0`, Mb/s | CPU | Files compared by SHA-256 |
|---|---|---|---|---|
| All off (before and after) | 378 to 400 | 341 to 397 | `cpu0` 88 to 97 %, a second one up to 97 % | Intact |
| `shortcut` 1 | 638 to 654 | 583 to 635 | `cpu0` 92 to 98 %, **the three others at 2 to 7 %** | Intact, 2 x 200 MB |
| `short_path` 3 | 630 to 725 | 674 to 818 | `cpu0` about 70 %, another one 94 to 97 % | Intact, 2 x 200 MB and 2 x 500 MB, 707 to 851 Mb/s |
| `right_fdb`, address of the PC only | **940, 941** | 414, 419 (still by the CPU) | 22 to 26 % that way | |
| `right_fdb`, both addresses | **940, 941** | **929, 936** | **6 % at most** | Intact, 2 x 300 MB, 920 and 939 Mb/s |
| Cleared | 387 | | `cpu0` 94 % | |

- **Each gain goes away when its switch goes off.**
- **Proof that the frames do not pass by the CPU:** in 12 s at 940 Mb/s, Linux counted about 1,900 frames received by `lan0`, against 407,403 without the entry.
- UDP at 800 Mb/s with both addresses: 0 lost, 0 out of order, each way. At 600 Mb/s with `short_path` 3: 0 lost. At 300 Mb/s with `shortcut`: 2 of 268,019.
- The losses in bursts towards `lan0`, seen by others on the Archer AX50, did **not** appear: 929 and 936 Mb/s with 1 and 0 retransmissions. `wan_detour` was off.
- A continuous `ping` through the whole direct-way trial, the CPU phases included: 796 answers of 800.
- `right_fdb` ran for 2 min 16 s, with two addresses. **This says nothing about hours of use, nor about `right_auto`**, which has not run on the i29.
- `short_path` 3: `cpu3` did not follow for 184 frames in one reading, 10,083 refused over the trial, `no_buffer` 0, `used` 0. It has been on again since 11:24, with a guard that puts 0 back at the first error or at 21:00. **D14 stays open.**

### Group frames, `dc_mcast_fair`

120 ARP questions sent on purpose, 12 s, and 30 mDNS questions from the Mac on 5 GHz.

| | Copies lost during the reading | mDNS answers |
|---|---|---|
| Off | None | 29 of 30 |
| On | `tx_dropped` +315 on 2.4 GHz, +20 on 5 GHz | 25 of 30 |
| Off again | None | 26 of 30 |

Nothing was lost without it, so it stays off. Why the counters moved with it is not looked into.

### 2.4 GHz, RTS/CTS and the fall of the rates (E74)

The Mac beside the i29, held on 2.4 GHz (-20 to -40 dBm), a server on the `lan0` side, `usteer` stopped, channel 11.

| Letter | `protection` | `fast_drop` | Down, three times, Mb/s | Up, Mb/s |
|---|---|---|---|---|
| A | 0 | -1 | 41, 41, 40 | 102 |
| B | 2 | -1 | 40, 39, 36 | 82 |
| C | 1 | -1 | 42, 42, 39 | 91 |
| D | 0 | 0 | 42, 42, 39 | 91 |
| E, as Tenda | 2 | 0 | 39, 44, 44 | 98 |
| A again | 0 | 1 | 44, 44, 43 | 102 |

**No letter is above both A. The slow 2.4 GHz (D13) has another cause.** One device, close by: a phone far away was not tried.

### The Mac on the Wi-Fi, every switch off

| Band | Down, Mb/s | Up, Mb/s | Image 14 (§43), down | up |
|---|---|---|---|---|
| 5 GHz, -48 dBm | 84, 97, 85 | 188, 188, 217 | 85, 73, 96 | 201, 281, 259 |
| 2.4 GHz | 35, 37, 38 | 99, 98, 96 | 42, 40, 41 | 102, 101, 102 |

No gain from the image itself. The 5 GHz upload is lower in these three runs; it varies a lot from one second to the next (0 to 351), so no conclusion. With `short_path` 3 the 2.4 GHz gave the same (45, 40, 42 down); 5 GHz was not measured with it.

### Traps

- **`del_client` with `ban_time` 2400000 refuses nobody, without an error; 2000000 works.** Deduced: the time is converted to microseconds and overflows above 2,147,483 ms, so 35 minutes is the most. The "hour" of our guide could not work. Check with `ubus call hostapd.phy1-ap0 list_bans`. A first pass of E74 was lost this way.
- `br-lan` has two IPv4 addresses: a script that reads "the" address must take the first one. A first pass of the group-frame trial was lost this way.
- After the installation the Mac had joined another access point by itself: check the network, not only the band, before each figure.

## 46. Image 15: `right_auto` for the first time, 82 minutes (`0a441b0`, 2026-12-25, 11:49 to 13:30 local)

**The automatic direct way works on both sockets: 929 to 941 Mb/s, every CPU at 6 % or less in short runs, files intact, no firmware assert, no kernel warning.** It is on again since 13:28, for the night, with a guard. `short_path` and `shortcut` are at 0.
Same PC, server and program as §45. `echo "lan0 lan1" > right_auto`: `state=on` within 10 s, 12 to 22 addresses, all of the household's wired devices.

### Before it: does the switch send a frame back to its own socket?

No. An invented address was written for `lan0` with `right_fdb`, and the server sent 50 frames to it through the PoE switch: none came back. Not tried on `lan1`, where there is one device. With `right_auto` on, 140 s of listening on the server showed no frame of its own coming back either.

### Speed

| | `right_auto` | Off, right after |
|---|---|---|
| Short runs, 1 and 8 connections | 939, 941 to `lan1`; 929, 934 to `lan0` | §45: about 390 |
| 4 runs of 110 s, 4 connections, to `lan1` | **911, 832, 911, 901 Mb/s** | 373, 383, 382, 378 Mb/s |
| CPUs in these runs | 5 to 8 %, one run 5 to 22 % | `cpu0` 97 to 98 %, the others 55 to 79 % |
| 2 x 500 MB, SHA-256 | Intact, 928 and 938 Mb/s | |

**The 5 s of listening every 75 s are seen by the user.** All frames then go through the CPU, which takes about 400 Mb/s: the speed falls to 82 to 312 Mb/s in the worst second, and UDP at 600 Mb/s lost 86,756 of 449,005 frames (19 %) and had 3,563 out of order over 10 s.
Ideas, not tried: `shortcut` 1 together with it, so that these 5 s run at about 640 Mb/s; or reading the age of the entries, as the vendor does, instead of emptying the table.

### From the Wi-Fi to the cable, the CPU is relieved too

The Mac on 5 GHz at -40 dBm, server on the `lan0` side, three times each way.

| | Up, Mb/s | `cpu0` | Down, Mb/s | `cpu0` |
|---|---|---|---|---|
| Off (§45, 10:38) | 188, 188, 217 | 41 to 47 % | 84, 97, 85 | 17 to 24 % |
| `right_auto` | 224, 240, 145 | **10 to 12 %** | 75, 69, 61 | 20 to 23 % |

A frame from the Wi-Fi to a wired device no longer goes through the CPU. The other way does not change, as designed. The lower download is not explained: one series of each, three hours apart.
mDNS: 28 answers of 30 from the Wi-Fi, 29 of 30 from the cable. 26 addresses of the house answered the server.

### The drops of the PoE switch (D12)

At 11:54:33, 11:59:48 and 12:16:12 the server and `lan0` lost their link together, to within two seconds (clocks not compared), for 10 to 12 s. `right_auto` was on each time, for some 18 minutes in all, against one drop in the 2 h 25 before. Hence the comparison:

| | Time | Drops |
|---|---|---|
| On, ordinary traffic | One hour, 12:10 to 13:12 | 1 |
| On, about 890 Mb/s | 7 min 20 s | 0 |
| Off, about 380 Mb/s | 7 min 20 s | 0 |

No pause frame, received or sent, on `lan0`, from 12:18 to 13:27, read every 5 s. **The three drops look like the groups already seen on image 14 (22 in 24 h, §43), but the comparison is too short to clear `right_auto`.** The night will tell: count the drops, and look at the other machine of that switch each time.

### `short_path` 3 and the phone

On from 11:24 to 11:49 after §45, without an error; it was turned off for `right_auto`. Phone at 2 m on 5 GHz, held there, -36 dBm, Google test:

| Test | Down, Mb/s | Up, Mb/s | At level 0 the same morning (§44) |
|---|---|---|---|
| 1 | 352.8 | 338.8 | 137.3 / 249.0 |
| 2 | 337.8 | 228.8 | 302.8 / 287.0 |
| 3 | 305.4 | 306.7 | 342.2 / 358.6 |

Steadier, but three tests prove no gain. Tenda: 439 to 550 down.

### This phone refuses the invitations to 5 GHz

It stayed on 2.4 GHz at 2 m (-46 dBm there, -33 dBm heard on 5 GHz). `usteer` invited it nine times from 11:28 to 11:45: **eight answers `status_code=1`, one `status_code=7`**. Refused on 2.4 GHz for 30 minutes (`del_client`, `ban_time` 1800000), it was on 5 GHz within 5 s.
Before that, from 11:18 to 11:22, it changed band nine times by itself, a few minutes after our last restart of the 2.4 GHz.
So an invitation is not enough for such a phone. A short refusal after several `status_code` 1, only for a device well heard on 5 GHz, is an idea to weigh: not written, not tried. This is separate from the frozen signal of T183.

## 47. Image 15: the first night of `right_auto` (`0a441b0`, 2026-12-25, 13:28 to 2026-12-26, 07:04 local)

**The direct way held for 17 h 36: no stop, no firmware assert, no kernel warning, and its guard never had to turn it off.** `lan0` lost its link four times; each time the server on the same PoE switch lost its own in the same seconds. None of the drops of the day was ours alone.
Ordinary traffic of the house, `short_path` and `shortcut` at 0. The i29 had been up for 21 h 40 at 07:02, not yet the 24 h.

| | At 07:02 | The day before |
|---|---|---|
| `right_auto` | `state=on`, 20 addresses; 15 to 22 in the night | 12 to 22 (§46) |
| Firmware asserts, kernel warnings | 0, 0 | 0, 0 |
| Memory available | 22.0 MB; 20.0 to 22.9 since 16:18, no trend | 23.2 MB at 09:25, before the tests |
| Slab, not reclaimable | 16.0 MB, the same as at 23:00 | |
| Processor | 69 °C | 69 °C at 23:00 |
| Clients, `phy0` and `phy1` | 11 and 3 | 11 and 6 at 20:36 |
| Gateway, a ping every 20 s | Never silent for a minute | |

At 23:00, with the ordinary traffic of the evening, each of the four processors was about 3 % busy over one minute.

### Every drop of `lan0` since the start of image 15

Times of the i29 worked out from its uptime; the two clocks were not compared.

| `lan0` | The server on the same switch | `right_auto` |
|---|---|---|
| 09:35:37 | 09:35:36 | Off |
| 11:54:34 | 11:54:34 | On |
| 11:59:50 | 11:59:49 | On |
| 12:16:13 | 12:16:13 | On |
| 18:20:05 | 18:20:05 | On |
| 20:53:47 | 20:53:48 | On |
| 21:22:33 | 21:22:32 | On |
| 22:57:02 | 22:57:02 | On, listening |

Eight in 21 h 40, none from 22:57 to 07:02, against 22 in 24 h on image 14, where `right_auto` does not exist (§43). **Nothing points to `right_auto`: fewer drops than without it, and never ours alone. S6 is answered.** The suspect is still the PoE switch (D12, N4).
`lan1`, the cable of the PC, lost its link twice for 4 to 5 s, at 11:05:02 (off) and 13:56:51 (on). Not explained; nothing since.

### Speed after the night

One run of 20 s each way, 4 connections: **933 Mb/s to `lan0`**, every CPU at 2 % or less; **795 Mb/s to `lan1`** (median second 944, worst 356), `cpu0` 27 %, `cpu2` 28 %. The slow seconds are like the 5 s of listening of §46, not checked in this run. T186 removes them, in image 16.

### What this night does not say

- Nothing about D14: `short_path` stayed at 0.
- Nothing about N1, which asks for 24 h with every switch off.
- Nothing about a guest network: `right_auto` waits when there is one, not tried.
- The recorder on the PC stopped from 18:44 to 20:37. The guard on the i29 and the kernel log cover that time.

## 48. Image 15: where a local download loses its frames, E4 on a Mac (`0a441b0`, 2026-12-26, 07:08 to 07:15 local)

**2 to 5 % of the TCP segments are sent again, and the i29 counts no such loss up to the output queue of the Wi-Fi. They are lost after queue 36: in the Wi-Fi chip or in the air.** That is cause 1 of the [slow downloads](../history/WIFI_LOCAL_DOWNLOAD_6.12.md#the-causes-in-order), not proven yet: BBR was left out. Next: `fw_stats` and `fw_drops` (E43).

`local_download.py` and `frame_losses.sh` of E4, three passes on each band. Not quite the trial as written: the client is the Mac next to the i29, a small program bound to its Wi-Fi in place of the page; the server is a PC on the `lan0` side. No BBR: its module is not loaded there, and nothing was to be changed on that machine. `right_auto` on, `short_path` and `shortcut` at 0, `usteer` stopped during the 2.4 GHz series only.

| 5 GHz, channel 36, 80 MHz, -43 dBm | Mb/s | Sent again | Window, segments |
|---|---|---|---|
| 4 connections, first | 76, 64, 38 | 3.02, 2.46, 3.21 % | 15, 15, 13 |
| 4 without bursts (60 Mb/s each at most) | 90, 106, 75 | 2.13, 1.72, 1.71 % | 17, 17, 18 |
| 1 connection | 71, 71, 70 | 0.89, 0.85, 0.84 % | 34, 37, 38 |
| 4 connections, again | 93, 100, 69 | 2.91, 2.66, 3.01 % | 15, 15, 17 |

| 2.4 GHz, channel 11, 20 MHz, -33 dBm | Mb/s | Sent again | Window, segments |
|---|---|---|---|
| 4 connections, first | 51, 48, 53 | 4.49, 4.74, 4.16 % | 12, 11, 11 |
| 4 without bursts | 52, 56, 54 | 2.85, 2.59, 3.07 % | 15, 14, 13 |
| 1 connection | 41, 41, 45 | 1.44, 1.43, 1.05 % | 30, 29, 31 |
| 4 connections, again | 50, 51, 50 | 4.08, 4.13, 4.12 % | 10, 10, 10 |

What the program concluded: `FRAMES ARE LOST, sent evenly or not` in four passes of six. The other two, on 5 GHz, asked to start again, because the first and the last download differed by more than half. The loss itself is steady in all six.

- **Not the i29 before the Wi-Fi:** no queue dropped a frame. From Linux into queue 36 and out of it, the numbers agree to within 80 of 164,000 to 259,000. The only loss counted is `tx_dropped` 10 on each radio, in one pass, just after the Mac had changed band.
- **Not the processors:** 58 % in the busiest second.
- **Not the Mac nor the server:** the window of the Mac was never full, the server always had something to send.
- **Mostly not the order:** few segments sent again had arrived already, 0 to 19 in a download. On 2.4 GHz the server saw some out of order, 31 to 73 in a download, none on 5 GHz.
- **Bursts count for a part:** sent evenly, a third less is lost, not three times less.
- **The window stays at 10 to 18 segments with 4 connections**, with 5 to 8 ms of round trip: TCP slows down for each loss. One connection alone loses three times less, and keeps 30 to 38.

## 49. Image 15: the load of the four processors, with and without `right_auto` (`0a441b0`, 2026-12-25 and 26)

**With `right_auto` no processor is full in what was measured. Without it, `cpu0` is, as soon as the cables are loaded.** The runs are those of §45 and §46, read again for all four processors; the lowest and the highest of each series.

| Path | `right_auto` | Mb/s | `cpu0` | `cpu1` | `cpu2` | `cpu3` |
|---|---|---|---|---|---|---|
| `lan0` to `lan1`, 4 connections, 110 s, four runs | Off | 373 to 383 | **97 to 98 %** | 74 to 78 % | 69 to 79 % | 55 to 66 % |
| The same | On | 832 to 911 | 7 to 21 % | 6 to 15 % | 5 to 6 % | 6 to 22 % |
| Mac on 5 GHz to `lan0`, three runs | Off | 188 to 217 | 41 to 47 % | 7 to 10 % | 27 to 32 % | 7 to 10 % |
| The same | On | 145 to 240 | 10 to 12 % | 6 to 9 % | 3 to 7 % | 10 to 11 % |
| `lan0` to the Mac on 5 GHz, three runs | Off | 84 to 97 | 17 to 24 % | 9 to 11 % | 11 to 20 % | 4 to 11 % |
| The same | On | 61 to 75 | 20 to 23 % | 11 to 12 % | 10 to 14 % | 11 to 15 % |

- Ordinary traffic of the evening, one minute at 22:59: about 3 % on each. Since the start: 7 % on `cpu0`, 5 % on each of the others. All four at 800 MHz.
- **The processors are not what slows the Mac down over the Wi-Fi:** half of each is free. This agrees with §48.
- Memory available: 20 to 23 MB of 96.6 since 11:21 on the 25th, no trend. Little room, no leak seen.
- Not measured: the load with `right_auto` on while a phone takes more than 300 Mb/s over the Wi-Fi.

### At 08:20 on the 26th, after 22 h 57

`right_auto` on for 18 h 52: no firmware assert, no kernel warning, 22.0 MB available, 69 °C, 14 clients. **A ninth drop of `lan0`, at 07:27:24 for 11 s**; the server on the same PoE switch lost its link at 07:27:26. `right_auto` was listening, and came back by itself.

## 50. Image 15: 24 hours, and devices sent away while they sleep (`0a441b0`, 2026-12-26, 09:26 local)

**24 h 03 without a stop, without a firmware assert and without a kernel warning.** `right_auto` was on for the last 19 h 58, and before that the trials of §45 and §46 changed the switches: this is **not** the 24 h with every switch off that N1 asks for.

| | |
|---|---|
| Firmware asserts, kernel warnings, requests refused (`free IPC`) | 0, 0, 0 |
| Memory available | 21.2 MB; 20.0 to 22.9 since the evening, no trend |
| Temperature | 69 °C |
| Drops of `lan0` | 9, of 10 to 14 s. The server on the same PoE switch lost its link each time (D12) |
| Drops of `lan1` | 2, of 4 and 5 s, not explained |

### Four sleeping devices sent away 45 times in 4 h 44 (E75, W16)

**W16 is real on this i29.** The log went back to 03:42 (clock of the i29). From then to 08:26, `disassociated due to inactivity`, all on 2.4 GHz:

| Device | Removals | Signal | Back after |
|---|---|---|---|
| A | 29 | -36 dBm | 0 to 1 s |
| B | 7 | -67 dBm | 7 to 8 s |
| C | 6 | -93 dBm | 7 to 8 s |
| D | 3 | -53 dBm | 7 to 8 s |

- They had not left: each one came back at once. Device A is next to the i29, and was often sent away 5 to 6 minutes after it had joined (the shortest stay: 306 s), which is the limit of `hostapd`.
- The night of image 14 (§43) had none. What differs is not known: other devices, or the same ones more silent. Not compared.
- `0044` is not in image 15; it is in image 16. **This is the "before" of E76**: the same count, over the same length of time, must fall to about 0.

### The renewal of the group key, second reading

5 GHz, at 24 h 00: **4 devices of 4 answered**, the one at -73 dBm too. 2.4 GHz was not renewed at that time: the trials had restarted that network at 11:15 local on the 25th, so its 24 h end at about 11:15 on the 26th. The two devices at -75 dBm of §43 were on 2.4 GHz: **not answered yet**. That renewal never came: the trials of §52 and §53 restarted the network again. E6 answers sooner.

## 51. Image 15 at 23 h 10, first `E43` firmware statistics reading, and `logread` findings (`0a441b0`, 2026-12-26)

Read-only SSH checks on the live i29 while leaving the passive UART logger untouched (`right_auto=on`, `stats_period=0`, zero Wi-Fi reloads).

### Soak and health (23 h 10 to 23 h 14 uptime)

- **`0` `APP_FATAL`, `0` `RECOVERY`, `0` kernel warnings / Oops / OOM** in `dmesg` from `t = 0.000000`.
- Temperatures: SoC **`69.6 °C`**, Wi-Fi **`60.0 °C`**. Memory: **`19.9–21.7 MB` available** of `96.6 MB` (`SReclaimable 2.6 MB`, `SUnreclaim 16.0 MB`).
- Traffic (0 interface errors): `lan0` **`67.85 GB RX / 25.22 GB TX`**, `lan1` **`17.54 GB RX / 44.89 GB TX`**, `phy0-ap0` (2.4 GHz, 12 clients) **`4.00 GB RX / 1.02 GB TX`**, `phy1-ap0` (5 GHz, 3 clients) **`3.97 GB RX / 3.16 GB TX`**.
- `losses`: `driver rx_bad_descriptor=0 rx_no_memory=0 rx_unknown_sender=0 tx_no_buffer=0`; `gswipr_p15 tx_congestion_drop=23584 tx_redirect_drop=718`, `gswipl_p0 rx_tail_drop=3070 rx_crc_error=16`, `gswipl_p5 tx_congestion_drop=146`.
- `ubus call i29pro getHealth`: **`11/11` `true`**, `alerts: []`.
- `i29-mqttd`: `connected`, `sent=53495`, `refused=0`, `queued_events=0`, `trackers=19` (`named_trackers=14`).
- `0027` (`rx bytes` in `iw station dump`): confirmed live on both bands (`2.8–122.9 MB` across active clients).
- `gptc_clockevent_2` (`CPU2`) runs at **`~5,153 IRQs/s`** (`+10,306` in 2 s) vs `202–220 IRQs/s` on `CPU0`/`1`/`3` (consistent with the `200 µs` software UMT timer, `perd=0x9c40` at `200 MHz`).
- Pre-T181 baseline for `G9`: `randomize_va_space=2`; `i29prod`, `i29-mqttd`, and `uhttpd` all start at fixed base `0x00400000` on image 15.

### First live `E43` reading (`fw_stats` and `fw_drops`, idle/live, no `iperf3`)

Both files responded cleanly with **`0` `APP_FATAL`**, `stats_period=0` kept at `0`, client addresses masked. Exact **`30.03 s`** delta (`ms 83178550` → `83208580`):

- **`Δlost` (`0029`, offset `82416`) matched `Δtoo_old` (`0035`, offset `18564 + sid*8`) to within 0–4 frames on all 15 stations on both bands:**
  - 2.4 GHz (`0.0`, 12 stations): `Δtoo_old` **`+139` to `+353`** per 30 s (`4.6–11.8 frames/s/station`). Example: strong client (`ht 20 mcs7`, `-43 dBm`) `Δmpdu=+234`, `Δok=+234`, **`Δlost=+146`**, **`Δtoo_old=+146`**; `sid 131` (`ht 20 mcs6`, `-32 dBm`) `Δmpdu=+3942`, `Δok=+3942`, **`Δlost=+178`**, **`Δtoo_old=+178`**; `sid 136` (`-78 dBm`) `Δmpdu=+61`, `Δok=+54`, **`Δlost=+352`**, **`Δtoo_old=+353`**.
  - 5 GHz (`1.0`, 3 stations): `Δtoo_old` **`+85` to `+113`** per 30 s (`2.8–3.8 frames/s/station`). Example: Wi-Fi 6 client (`he 80 2x2 mcs11`, `-37..-44 dBm`) `Δmpdu=+635`, `Δok=+1045`, **`Δlost=+90`**, **`Δtoo_old=+90`**.
  - All other nine `fw_drops` reasons (`classifier`, `disconnect`, `airtime`, `flush`, `rekey`, `set_key`, `discard`, `disabled`, `aggregate`) had **`Δ = 0`**, and `from_host` (`radio0=583`, `radio1=90`) had **`Δ = 0`**.
  - Independently validates the `G6B_STA_TOO_OLD(sid)` offset in `0035` on real hardware.
- **Background multicast-to-unicast TX load** (`dc_mcast_to_ucast=Y`, `dc_mcast_rate=100`, `dc_mcast_copies=0`, `dc_mcast_fair=N`):
  - 10 s delta: `phy0-ap0` TX `+2,824` pkts (`23.5 pkt/s/station`, 12 clients) and `phy1-ap0` TX `+706` pkts (`23.5 pkt/s/station`, 3 clients) — identical per-station rate on both bands.
  - 5 s delta: `phy0-ap0` TX `+1,956` pkts (`32.6 pkt/s/station`, RX `+5`), `phy1-ap0` TX `+421` pkts (`28.1 pkt/s/station`, RX `+3`), while `br-lan` multicast RX grew by `+63` (`12.6 pkt/s`, excluding broadcast).
- `mpdu_in_ppdu` at idle/live load: **`1–2`** on 2.4 GHz, **`1–3`** on 5 GHz.

### Active `E43` reading: wired server → Wi-Fi 6 client on **both bands** (`right_auto=on`)

Temporary Python TCP sender on the wired server → Mac Wi-Fi interface (`IP_BOUND_IF`, `en0` steered to 2.4 GHz with a temporary 60 s `ban_time` on `phy1-ap0`, no UCI changes, no Wi-Fi reload). `stats_period=0`, `0` `APP_FATAL`, `from_host` unchanged (`radio1=90`, `radio0=593`). Each `~30 s` window compared with the idle reading above:

| Metric (`~30 s` window) | 5 GHz idle (`30.03 s`) | 5 GHz 1 stream (`30.59 s`, `60.2 Mb/s`) | 5 GHz 4 streams (`31.39 s`, `62.5 Mb/s`) | 2.4 GHz 4 streams (`30.51 s`, `42.1 Mb/s`) |
|---|---:|---:|---:|---:|
| Mode / signal | `he 80 2x2 mcs11`, `-37..-44 dBm` | `he 80 2x2 mcs11`, `-37 dBm` | `he 80 2x2 mcs11`, `-37 dBm` | `he 20 2x2 mcs7→8`, `-31..-32 dBm` |
| `Δbytes` (FW) | `+0.16 MB` | `+240.54 MB` (`62.9 Mb/s`) | `+252.87 MB` (`64.4 Mb/s`) | `+166.58 MB` (`43.7 Mb/s`) |
| `Δmpdu` / `Δok` | `+635` / `+1,045` | `+138,707` / `+160,791` | `+134,871` / `+168,218` | `+94,633` / `+110,983` |
| `Δppdu` (`Δmpdu ÷ Δppdu`) | `+15` | `+12,059` (`11.5`) | `+13,771` (`9.8`) | `+9,196` (`10.3`) |
| `mpdu_in_ppdu` (snapshot) | `1` | `10` → `20` | `12` → `6` | `11` → `1` |
| `Δretried` (`%` of `Δmpdu`) | `+17` (`2.7 %`) | `+3,177` (`2.3 %`) | `+4,046` (`3.0 %`) | `+8,135` (`8.6 %`) |
| `Δlost` (`0029`, `%` of `Δmpdu`) | `+90` | **`+1,767` (`1.27 %`)** | **`+5,111` (`3.79 %`)** | **`+4,340` (`4.59 %`)** |
| `Δtoo_old` (`0035`, `%` of `Δlost`) | `+90` (`100 %`) | **`+1,626` (`92 %`)** | **`+4,439` (`87 %`)** | **`+2,915` (`67 %`)** |
| `Δ(lost - too_old)` | `0` | `+141` (`0.10 %` of `Δmpdu`) | `+672` (`0.50 %` of `Δmpdu`) | `+1,425` (`1.51 %` of `Δmpdu`) |
| Other 9 `fw_drops` reasons | `0` | `0` | `0` | `discard=+41` (rest `0`) |
| `radio` `utilization%` / TX airtime | `1 %` | `17 %` / `+2.16 s` (`7.1 %`) | `18 %` / `+3.53 s` (`11.2 %`) | `48–52 %` / `+10.77 s` (`35.3 %`) |
| Interface `tx_dropped` delta | `0` | `0` | `0` | `+2` |

- **Idle peers on the same 5 GHz radio during the 4-stream download** stayed low (`Δtoo_old=+149` / `Δlost=+152` and `+136` / `+141`), proving the **`30×` spike in `too_old`** hits the downloading station only.
- **What this says about `D13` (`W21` / `S13`), on both bands:** the frames are lost inside the chip, most of them because they waited too long. That the 32 frames announced to it are the cause is **not proven**: `E82` settles it. Aggregation hits the exact same small ceiling (**`Δmpdu ÷ Δppdu = 9.8–11.5`**, consistent with `numOfAllocatedTxHds=32` on image 15), and **`too_old` inside the chip accounts for `67–92 %` of all `lost` frames** (`3.79 %` total loss on 5 GHz 4-stream with **`82 %` idle air** and `3.0 %` retries; `4.59 %` total loss on 2.4 GHz 4-stream with `8.6 %` retries and `48–52 %` busy air), matching `E4` (§48).
- **Still left:** on image 16 (`68f444a`), re-run `E43` on both bands with **`tx_frames` (`0025`, `E82`)** at `1024` / `2048` (and compare `right_auto=off` vs `on`, since §49 showed `84–97 Mb/s` off vs `61–75 Mb/s` on on 5 GHz).

### Log and config findings

- **`crond` fills `36.7 %` of `logread`:** `420` of `1,145` lines are `cron.err crond` entries fired every minute by `i29-health-guard.sh --led` (and every 5 minutes without `--led`) because `system.@system[0].cronloglevel` is unset (OpenWrt `/etc/init.d/cron` defaults to `-l 7`). Fixed for image 17 in `research/kernel-6.12/files/etc/uci-defaults/94-i29-health` by setting `cronloglevel='9'` when unset.
- **Roaming / reconnect churn before T197:** `i29-mqttd` reports `11/15` stations with `problem=2` (`reconnects_24h` = `7–16`, even at `-29` to `-48 dBm`), and `logread` holds `43` `disassociated due to inactivity`, `24` `deauthenticated due to inactivity`, and repeated `BSS-TM-RESP status_code=7 / 0` every `120 s` (T197 in image 16 addresses steering and weak/silent clients).
- **`maxassoc` asymmetry in live UCI:** `phy0-ap0` has `maxassoc='64'` (`usteer` `max_assoc: 64`), whereas `phy1-ap0` has no `maxassoc` set (`usteer` `max_assoc: 0`, `hostapd` omits `max_num_sta`).

### At 09:24 on the 26th (08:24 UTC), **24 h 01 min** continuous uptime (`86,485.4 s`)

- **`0` `APP_FATAL`, `0` `RECOVERY`, `0` kernel warnings / Oops / OOM / `invalid payload_addr`** from `t = 0.000000`.
- `right_auto=on` (`known=18 written=18 to=lan0,lan1,`, running continuously since `13:28` on the 25th across the `lan0` PoE switch drops; no new drop after `79,496 s`).
- Temperatures: SoC **`69.2 °C`**, Wi-Fi **`60.0 °C`**. Memory: `MemFree 30.8 MB`, `MemAvailable 18.9 MB`, `SReclaimable 2.6 MB`, `SUnreclaim 16.0 MB` (stable slab).
- `i29-state status`: `next boot: main system, 0 attempt(s) not confirmed`; `getHealth`: `11/11` `true`, `alerts: []`.
- Traffic (0 interface errors): `lan0` **`68.84 GB RX / 25.27 GB TX`**, `lan1` **`17.54 GB RX / 44.90 GB TX`**, `phy0-ap0` (12 clients) **`4.05 GB RX / 1.35 GB TX`**, `phy1-ap0` (4 clients) **`4.02 GB RX / 3.95 GB TX`**.
- `losses`: `driver rx_bad_descriptor=0 rx_no_memory=0 rx_unknown_sender=0 tx_no_buffer=0`; `gswipr_p15 tx_congestion_drop=25889 tx_redirect_drop=718`, `gswipl_p0 rx_tail_drop=3070 rx_crc_error=16`, `gswipl_p5 tx_congestion_drop=146`.
- Note for `N1`: this clean 24 h run had `right_auto=on` for the last ~20 h (and `E74` reloads on `radio0` at `t=6068..6752 s`), not all switches off.

## 52. Batch hardware trials on image 15: `E1`, `E8`, `E10`, `E13`, `E15`, `E20`/`E36`, `E24`, `E25`, `E27`, `E29`, `E30`, `E31`, `E32`, `E33`, `E34`, `E46`, `E51`, `E66` (1–2), `E67`, `E73` (2), `E75` (`0a441b0`, 2026-12-26)

All trials below ran over SSH on the live i29 (uptime `24 h 04` to `24 h 40`), with the passive UART logger untouched. Every setting was restored afterwards and verified clean: `APP_FATAL|RECOVERY = 0`, `right_auto=on` (`known=19 written=19 to=lan0,lan1,`), `rx_prefetch=N`, `tx_short_sync=N`, `rx_csum=0`, `gro=on` on `lan0`/`lan1`, `i29_pause`/`i29_storm` absent, `cake=0`, `txpower=23.00 dBm`, `getHealth 11/11 true`. All host addresses, MACs, SSIDs, and client names are omitted.

### System, `/pro/`, security, and backup checks

| Trial | Result | Notes |
|---|---|---|
| **E1** (`first_checks.sh`) | **PASS** (1 expected FAIL) | Only `right_auto: on` differed from `off`. Boot guard confirmed, `9` Wi-Fi files in the image, `0` crashes/warnings/faults, `stuck processor: 1 1`, thermal restart `125000`, SoC `69–70 °C`, Wi-Fi `60–61 °C`, `16.7–20.5 MB` available |
| **E8** (`i29-cfgbackup`) | **PASS** | `copy 25` (`10,180` B, slot `0`), `12` files under `etc/config/`, `40` files total |
| **E31** (`i29-cfgexport`) | **PASS** | `SSH_ORIGINAL_COMMAND=check` → `i29-cfgexport 1 ok`; stream `6,501` B, `25` files, `13` `etc/config/*`, `shadow=0`, `audit=0` |
| **E34** (`pro_ui_check.sh read`) | **PASS** (`0` failures) | Note: `/pro/` shows `IPv6 mode: slaac` while `network.lan6.proto` is `dhcpv6`; `conntrack` `/pro/ 60/12288` vs kernel `68/12288` |
| **E34** (`pro_ui_check.sh write`) | **PASS** (`0` failures) | CPU profiles (`performance` `800`, `eco` `conservative 150`, `balanced` `conservative 600`; `sha256sum` `46–55` hundredths), LEDs (`off`/`on`), `cake` (`100Mbit`/`400Mbit`), `nft` storm rules (`i29_storm_bc`/`i29_storm_mc`), session timeout `900` (`rpcd` untouched at `30`), button modes (`none`/`led_stealth`), AP-only refusals (`setDhcpPool`, `setWanMacClone`, `managePortForward`, `reclaimApModules`), uplink alert (`Uplink: no answer from 192.0.2.1` after ~80 s, shown in `/pro/` and `i29prod`, recovered on gateway). Everything restored cleanly |
| **E27** (`/ubus` failed-login limit) | **PASS** | From the wired server: tries 1–5 → `result [6]`, tries 6–7 → `-32004 "Too many failed logins, try again later"`. From the Mac (different IP): try 1 → `result [6]` (not blocked) |
| **E29** (webhook receipt) | **PASS** | Temporary HTTP listener on the wired server received `POST /hook` (`200 OK`, `wget_rc=0`) with valid JSON `{"content":"[i29-pro] ...","text":"[i29-pro] ..."}`. Note: OpenWrt `uclient-fetch` sends `Transfer-Encoding: chunked` (standard HTTP/1.1; minimal HTTP/1.0 receivers may ignore the body) |
| **E30** (`haCommand`) | **PASS** | `led` off (`brightness=0, trigger=none`), `led` on (`brightness=1, trigger=default-on`), `config_backup` (`copy 27`, `10,429` B, slot `0`). All three recorded in `/etc/i29pro_audit.log` |
| **E32** (`setLed locate`) | **PASS** | `green=timer, red=timer`, restored cleanly to `green=default-on` |
| **E33** (`sendWol`) | **PASS** | `ok: true, bytes: 102` (dummy MAC; no sleeping host woken) |
| **E46** (radio refusals) | **PASS** | `setRadioConfig` radar channel `100` (`VHT80`) → `ok: false, refused: "radar"`; `HE160` → `ok: false`. Radio remained on channel `36` (`80 MHz`). Raw `sysupgrade -T` not run here |
| **E75** (inactivity) | Read | `disassoc=45`, `deauth=22`, `free_ipc=0` (log window starting `03:45` due to `cron.err` churn) |

### Group frames (`E20`, `E36`) and L2 client controls (`E24`)

- **`E20` / `E36` (wired server → Wi-Fi client):**
  - SSDP `M-SEARCH` (`239.255.255.250:1900`): **`5/5`** received.
  - Numbered multicast UDP (`239.192.0.10`, 100 frames at 25 pkt/s): **`97/100`**, `ooo=0`.
  - Numbered broadcast UDP (50 frames at 25 pkt/s): **`50/50`** unique, `ooo=0` on the Wi-Fi interface (initial double count was confirmed via `IP_RECVIF` and `tcpdump` on the server to be the Mac receiving one copy on Ethernet and one on Wi-Fi; server transmitted exactly one packet per sequence number).
- **`E24` (`kickStation` & `managePausedMacs` on the Mac Wi-Fi interface only):**
  - `kickStation` expects the `i29pro` interface name (`wlan2.1`), **not** `phy1-ap0` (which returns `"Invalid AP interface"`); with `wlan2.1` it returned `ok: true` and disconnected the client (macOS rotated its private MAC/IP on reconnect).
  - `managePausedMacs` expects `pause`/`resume`/`clear` (not `unpause`), creates `table bridge i29_pause` (`ether saddr/daddr @paused drop`), dropped **`12` packets / `6,066` B** from the paused client, and caused `right_auto` to step aside safely (`state=waiting, br-lan has nftables rules`). After `clear`, `right_auto` returned automatically to `state=on known=19 written=19 to=lan0,lan1,`.

### Radio checks (`E10`, `E66` parts 1–2, `E67`, `E73` part 2)

- **`E10` (`scan ap-force`):** `phy0-ap0` returned `1` BSS in `4 s` (stayed ch `11`, `20 MHz`, `12` clients); `phy1-ap0` returned `1` BSS in `9 s` (stayed ch `36`, `80 MHz`, `4` clients). `APP_FATAL|RECOVERY = 0`.
- **`E66` part 1 (`iw reg set DE` → `FR`):** both radios applied `TPC configured v3-regd-DE (code 0x30)` then `v3-regd-FR (code 0x32)` with zero disconnects (`APP_FATAL|RECOVERY = 0`).
- **`E66` part 2 (scan cut short):** `iw dev phy1-ap0 scan trigger ap-force; sleep 1; wifi down radio1; sleep 3; wifi up radio1` came back cleanly on channel `36` (`80 MHz`, `23.00 dBm`, `AP started`, `forwarding`), `APP_FATAL|RECOVERY = 0`. (Part 3, radar channel `52`, skipped pending maintainer presence and `J1`.)
- **`E67` (HE capabilities check):** both `phy0` and `phy1` report `HE MAC Capabilities (0x000112801040)`, `No RX STBC`, `PPE Threshold 0x79 0x1c 0xc7 0x71 0x1c 0xc7 0x71`, and **no `Multi-TID`**.
- **`E73` part 2 (`iw phy phy1 set txpower fixed 800` → `auto`):** `TPC` dropped `184` (`23.00 dBm`) → `64` (`8.00 dBm`) and restored `184` (`23.00 dBm`). Client-side RSSI moved **`-34 dBm` → `-41 dBm` → `-34 dBm`** after settling (`APP_FATAL|RECOVERY = 0`).

### Wired packet-path suite (`E51`, `E15`, `E13`): wired server (`lan0`) → wired Mac (`lan1`)

4 TCP streams, `10 s` per case, `SSH ControlMaster` mux (for `B`–`F`), `APP_FATAL|RECOVERY = 0`, **`free_jumbo = 1023` unchanged across every case**:

| Case | Mb/s | `cpu0` | `poll` (ns/fr) | `rx_copy` (ns/fr) | `rx_stack` (ns/fr) |
|---|---:|---:|---:|---:|---:|
| `right_auto=on` (baseline, `8 s`) | **`940.3`** | `4 %` | — | — | — |
| **A.** `right_auto=off`, all off | `397.1` | `98 %` | `20,475` | `11,958` | `4,832` |
| **B. E13** `GRO=off` (`lan0` + `lan1`) | `398.4` | `93 %` | `18,103` (`-11.6 %`) | `10,998` | `3,839` (`-20.5 %`) |
| **C. E15** `rx_prefetch=Y` (`0002`) | `366.4` | **`84 %`** | `16,394` (`-19.9 %`) | **`7,430` (`-37.9 %`)** | `4,347` |
| **D. E15** `rx_csum=2` trust (`0004`) | `398.6` | `94 %` | `18,788` (`-8.2 %`) | `11,171` | `4,337` (`-10.2 %`) |
| **E.** all off again | `388.5` | `99 %` | `20,735` | `12,076` | `4,917` |
| **F. COMBO** (`gro=off` + `prefetch` + `short_sync` + `csum=2`) | `375.8` | **`76 %`** | **`14,284` (`-30.2 %`)** | **`6,672` (`-44.2 %`)** | **`3,604` (`-25.4 %`)** |

- **`E51` (`gswipr_p15` redirect counter, `0021`):** during a `10 s` `right_auto=off` run (`397.2 Mb/s`), `gswipr_p15 out` rose by **`+129,787`** (`66,759,657` → `66,889,444`) while `lan0 tx_packets` rose by **`+129,788`** (**`1` frame difference / `0.0008 %`**).
- **`E15` `tx_short_sync=Y` (`0003`, separate `10 s` pass):** `398.1 Mb/s` (`cpu0=95 %`), `cpu2 tx_sync` **`2,366 → 2,138 ns` (`-9.6 %`)**, `cpu3 tx_sync` **`2,280 → 2,003 ns` (`-12.1 %`)**.
- **`E15` `rx_csum` (`0004`):**
  - Mode `1` (observe): **`good=449,444`, `unverified=0`, `bad=0`, `missed=0`, `false_alarm=0`**, `other=887` (`354.5 Mb/s` because software checks a second time).
  - Mode `2` (trust): **`good=497,501`, `unverified=0`, `bad=0`, `missed=0`, `false_alarm=0`**, `other=165` (`398.6 Mb/s`).
  - Total: **`946,945` frames verified, `0` unverified, `0` missed, `0` false alarms.**
- **`E15` `rx_prefetch=Y` (initial pass):** `rx_copy` **`11,978 → 7,646 ns` (`-36.2 %`)**, `poll` **`20,487 → 16,891 ns` (`-17.6 %`)**, `cpu0` **`95 % → 80 %`** (`375.2 Mb/s`). Both passes show a massive `cpu0` saving (`-36..38 %` on `rx_copy`), while throughput stays bounded near `366–398 Mb/s` because `cpu2`/`cpu3` RPS forwarding becomes the limit.

### Still not run on the live i29

- `E6` (1-hour `wpa_group_rekey`), `E16` (11-min guest down alert), `E18` (weak client kick), `E19` (1-hour slow clock), `E22`/`E45` (guest isolation between real phones), `E26`/`E49` (Wi-Fi schedule), `E35` (password change), `E37` (SSID rename), `E47`/`E48`/`E70`/`E71`/`E72` (button/rescue/reset/restore), `E50` (`/pro/` upgrade), `E66` part 3 (radar ch 52), `E67` active video call + upload, `E68` (`shortcut` 1 hour/night), `E69` far phone "after", `E73` active call during scan, `E80`–`E83` (image 16).

## 53. Image 15 with `J1` free: `E11`, `E12` (`3 alone` + `10 reload`), `E21`, `E23`, `E28` (`0a441b0`, 2026-12-26)

Second batch of live trials, run with the Mac connected to another AP on the LAN and UART `J1` free (passive logger stopped).

| Trial | Result | Measurements / notes |
|---|---|---|
| **E11** (`lan1` `100f` → `auto`) | **PASS** | `setLanPortSpeed` + `configGuard confirm`: `speed=1000` → **`100`** (`carrier=1`) → **`1000`** (`carrier=1`) |
| **E28** (`manageTotp` 2FA lifecycle) | **PASS** | `setup` OK; wrong code refused on `enable`, `verify`, `disable`; valid code enabled (`getTotpStatus enabled=true`); **replay of same code refused** (`"2FA code already used; wait for the next code"`); next-window code disabled cleanly (`enabled=false`), secret removed |
| **E12 part 1** (`recoveries.sh 3 alone`) | **PASS** | `3/3` recovered in **`2.5–3.1 s`** (`13+3 → 12+4 → 12+4 → 13+3` clients back in `20–38 s`). `MemAvailable 19.0 → 18.0 MB`. **`buffers` (`free_standard`): `9201 → 9186 → 9183 → 9183` (`9180` end, `-21` across 3 rounds)** |
| **E12 part 2** (`recoveries.sh 10 reload`, **D11**) | **PASS** | **`10/10` recovered in `2.4–2.6 s`**, **`0` `NETWORK(S) LOST`**, **`0` `WARNING:`/`Oops`/`BUG:`**, all 16 clients reconnected every round (`20–54 s`). `MemAvailable 18.4 → 18.7 MB`. **`buffers`: `9174 → 9112` (`-62` across 10 rounds)** |
| **E21** (`configureGuestSsid`, 2.4 GHz) | **PASS** (API/AP) | `enabled:true, isolate:true, vlanid:0` requires JSON booleans/numbers (strings are coerced to `false`). `phy0-ap1` came up on ch `11` (`20 MHz`, `ap_isolate=1`, `wpa_psk_file=/var/run/hostapd-phy0-ap1.psk`). Disabling removed `phy0-ap1` cleanly (`phy0=14, phy1=2`). `right_auto` turned `off` when `phy0-ap1` (`bridge_isolate=1`) appeared and stayed `off` after disabling |
| **E23** (`manageMultiPsk` on guest `radio0_1`) | **PASS** (API/file) | `add` returned `ok: true, count: 1`, wrote `/etc/hostapd.psk.radio0_1` (`0600`, `81` B, `3` lines), referenced in `hostapd-phy0.conf`; `clear` returned `count: 0` and left `0` `/etc/hostapd.psk.*` files |

- **All 13 came back, but not without a loss:** 89 buffers of the switch were not returned, which only a restart of the i29 gives back.
- **Hardware proof of `A28` (`E12`):** across `13` total recoveries on image 15 (which lacks `tx_frames` / patch `0025`), `free_standard` fell from **`9,201` → `9,112` (`-89` buffers, `~6.8` buffers lost per recovery)** while `free_jumbo` stayed constant at **`1,023`**. Re-test `E82` (`tx_frames`) on **image 16 (`68f444a`, CI run `51913048332` `success`)** before running `E61` (100 recoveries).
- **`rx_csum=1` corrupted-frame proof (`E15` follow-up, patch `0004`):** sent `20` raw UDP frames with bad UDP checksum (`0xDEAD`) and `20` raw UDP frames with bad IPv4 header checksum (`0xBEEF`) from the wired server (`lan0`) to the wired Mac (`lan1`) while `rx_csum=1`:
  - Before: `other=13 unverified=0 good=345 bad=0 missed=0 false_alarm=0`.
  - After: `other=44 unverified=20 good=1151 bad=20 missed=0 false_alarm=0`.
  - All `20/20` bad-UDP frames were flagged `bad`, all `20/20` bad-IPv4 frames fell back safely to `unverified`, with **`missed=0` and `false_alarm=0`**. Combined with §52: **`947,751` valid frames + `40` corrupted frames → `0` errors**.
- **Verified defaults staged for image 17 (PR #134, `T199`):** `GRO=off` on `lan0`/`lan1`, `rx_csum=2`, `rx_prefetch=Y`, `tx_short_sync=Y`, and `right_auto='lan0 lan1'` (via reversible `/etc/init.d/i29-net-tune` + `/etc/uci-defaults/97-i29-net-defaults`, overridable in `/etc/i29pro_net_tune.conf`). `short_path`, `shortcut`, `rx_spread`, `dc_mcast_fair`, `tx_frames`, `stats_period`, `copy_prepare`, and radar channels remain off.
- **Note on `E21` + `right_auto`:** `right_auto` stayed `on` through all `13` `E12` recoveries (`known=19 written=19`), stepped aside safely when `i29_pause` appeared (`§52`) and returned to `on` after `clear`, and switched `off` (`state=off known=0 written=0`) when `phy0-ap1` was added (`bridge_isolate=1`) — it did not re-enable automatically when `phy0-ap1` was disabled (`getHealth: 11/11 true`).
- **CI update:** image 16 **`68f444a`** build `51913048332` (`xrx500-6.12-i29-trim-research`, `90.9 MB`) completed **`success`** and is ready to install with `J1` connected and the maintainer's go-ahead.

## 54. Image 16: E82 froze the whole i29, seen on the serial console (2026-12-26, 10:32 local)

**Do not run E82, and do not write to `tx_frames`, until this is explained.** The second restart of the Wi-Fi chip by hand with `tx_frames` set stopped the processors too: the watchdog restarted the i29.

The console was recorded. The installation and the trial were not made from the serial line; both were the maintainer's choice (said on 2026-12-31), the exact commands are not known here.

| Clock of the i29 | What the console says |
|---|---|
| 09:23:35 to 09:24:58 | `sysupgrade`, from image 15. Then Linux 6.12.122, with `tx_frames`: image 16, commit checked below |
| 313.9 s after the start | First restart by hand. `the chip may hold 32 frames to send (tx_frames=32)`; completed in 3.9 s, both bands back |
| 359.1 s | Second restart by hand |
| 359.159 s | `the chip is asked to stop, and which frames it has` |
| 359.176 s | `MAC_EVENT_IND`, `core=2 line/cause=830`: the stop that E82 announces, not a fault |
| 359.199 s | `recovery already in progress (ignoring trigger: FW MAC_EVENT_IND APP_FATAL)`: **the last line** |
| Next start | `grx500-wdt watchdog: last reset: watchdog` |

- No kernel warning, no trace and no `step 1 (isolation) complete` before the silence. In the first restart, that line came 79 ms after the start.
- The first restart did not ask the chip to stop: it had been started with `tx_frames` at 0. The second is the first time that `0025` ran this path on the i29.
- **Supposed, not proven:** the stop is where `wave600_dma_tx_frames_back()` reads the memory of the chip and the counters of the switch. A read that the hardware never answers would stop a processor without a word.
- **With `tx_frames` at 0, the default, this path is not used** (`wave600_dma_tx_frames_ask()` and `_back()` return at once). A restart of the chip on image 16 with 0 has been seen once, the first one above.

After the freeze, at 10:35 local: `tx_frames` 0, `right_auto` off, no assert, `getHealth` 11 of 11, 22 MB available, 14 clients on 2.4 GHz.

One more line of the installation: `WARNING: CPU: 1 ... at fs/super.c:647`, `VFS: Busy inodes after unmount of jffs2`, in the last seconds of image 15, while `sysupgrade` was leaving the old system. The writing then went to its end.

**The image is `68f444a`, checked in the flash.** The kernel in the flash is, byte for byte, that of the `guard-squashfs-sysupgrade.bin` of build 51913048332 (SHA-256 of the file `c56bf969...`, of the kernel `ac2f2dc0...`). The system part is, byte for byte, that of the file prepared from it with the Wi-Fi files on the computer that installed it (`f2560105...`); that this preparation added nothing else was not checked.

[The whole console](../raw/2026-12-26/image16_e82_freeze_console.txt), from the first restart by hand to the watchdog.

### What the code says of this freeze (T200, read on 2026-12-26, nothing tried)

Between the last line and `step 1 (isolation) complete` the driver touches the hardware in four places. Each was compared with Intel's drivers (GPL: `fw_recovery.c` and `hw_mmb.c` of iwlwav, `cbm.c` of the switch, two versions).

| What `0025` does there | What Intel's drivers do |
|---|---|
| 1. Reads the list of the chip's frames in its memory, after its last words | The same, at the same address (`0x400000`, as in Tenda's own log) and at the same moment |
| 2. **Reads the list of the free buffers of the switch, up to 9215 words, while the switch works** | **Never.** They write this list once, before the switch starts, and do not read it afterwards |
| 3. Reads the ring of the chip's port | The same, when a port is emptied |
| 4. Gives the buffers back through the port of the chip, one after the other | The same register, one after the other |

- **Answered by §59: it was not the second place. The i29 stops at the fourth.** What follows is what was thought before.
- **First suspect: the second place.** It is the only one that Intel's drivers do not have. Until then all four had run on the fake firmware only. **Not proven:** none of the four said anything on the console, so it cannot tell them apart.
- The mask of the chip's interrupts and the end of its tasklet come before the first place. Every restart does them, and those of image 15 passed (§53).
- With `tx_frames` at 0 none of the four is reached. So the freeze does not concern image 16 or 17 as they are installed.
- **Done:** the driver names each place on the console before it touches it (`restart, step 1` to `step 4`, `0025`). The next freeze, if there is one, says where. This is not a correction.
- **Not done:** a way without the list. It is what tells a buffer that is free already from one that the chip still has: without it, one buffer could be given back twice.

## 55. Image 16 (`68f444a`, Linux `6.12.122`): `E46` raw refusal, `E80`, `E81`, `E78`, `E76`, `E77`, `E79`, `E83`, `G9` (2026-12-26)

Companion readings from the same session that installed image 16 (§54). They do not say on whose word it was installed, nor at what time each one was made: the notice against trials of `AGENT_NEXT.md` dates from 10:35, and these were pushed at 10:41.

- **`E46` (`raw.bin` before upgrade):** `sysupgrade -T` → `accepted`; `sysupgrade -T -n` → **`refused`** (exact missing-Wi-Fi-firmware message).
- **Prepared image hash (for §54 record):** `tools/i29_wifi_fw.py image` produced `image16-i29.bin` (`6,750,505` B, `firmware: 9 files, 1,865,116 bytes, all as expected`, SHA-256 `88db71f4995f0f718c1b7db6dfe463860156946614f7defab5d9f264ca376ce7`). SSH returned in **`225 s`** on **Linux `6.12.122`**.
- **`E1` (`first_checks.sh`):** **`0 failure(s)`** both at boot (`up 2 min`) and after the watchdog reboot (`up 7 min`, `tx_frames=0`, `right_auto=off`, `58 °C` Wi-Fi, `67 °C` SoC, `20.3 MB` available).
- **`E80` (`6.12.122` vs `6.12.112`):** `4` CPUs, `MemAvailable: 20,540 kB` (vs `18,020 kB` on image 15), `SUnreclaim: 14,884 kB` (vs `16,172 kB`), `0` warnings/BUG/Oops/rcu, `apk keys: openwrt-25.12.pem` alone (`T185` ✅).
- **`E77` (64 clients per band):** `Maximum associated stations in AP mode: 64` on both radios; `mgmt waiting=0 most=2 full=0 lost=0 unknown=0`.
- **`E76` (`cmd 0x0451` + 8 concurrent temperature reads):** `free_ipc=0` before/after, `cmd_0451=0` at `7+ min` uptime, 8/8 concurrent reads returned `56000–57000`.
- **`G9` (PIE/ASLR, `T181`):** `randomize_va_space=2`; `i29prod`, `i29-mqttd` and `uhttpd` each start at a random address (fixed `0x00400000` on image 15, §51).
- **`E79` (`stats_period=2`):** live station signals updated every `2 s` (`-67/-68 → -65/-66`, `-46/-40 → -42/-42`, `-28/-28 → -32/-30`), **`0` `APP_FATAL` / `statistics: no answer`**, restored to `0`.
- **`E83` (boot guard confirmation):** `i29-confirm: boot confirmed`, `i29-state status`: `next boot: main system, 0 attempt(s) not confirmed`, `i29-cfgbackup`: `copy 32` (`10,931` B, slot `1`).
- **`E81` (`right_auto` with turns, `offload/0004`, 85 s continuous, 1 s samples, `lan0` → `lan1`, 4 TCP streams):** **`min=850.7 Mb/s`, `avg=931.1 Mb/s`, `max=956.4 Mb/s`, `below_800=0`** (`state=on known=18 written=17 to=lan0,lan1,`, `APP_FATAL|RECOVERY = 0`). No `5 s` dip in these 85 s, where image 15 had one every 75 to 80 s: that is one turn. The night and the UDP reading of E81 are left.
- **`E78` (`copy_prepare`, `0024`) + `T199` combo on `6.12.122` (`lan0` → `lan1`, 4 TCP streams, `10 s`, `free_jumbo=1023` constant):**

| Case | Mb/s | `cpu0` | `poll` (ns/fr) | `rx_copy` (ns/fr) | `rx_stack` (ns/fr) |
|---|---:|---:|---:|---:|---:|
| **A.** all off | `364.2` | `96 %` | `23,456` | `13,910` | `5,445` |
| **B.** `copy_prepare=1` (`cycles_per_us=291`) | `388.1` | `97 %` | `31,653` | `19,092` | `7,122` |
| **C.** `copy_prepare=2` | `392.5` | `96 %` | `23,092` | `13,598` | `5,262` |
| **D1.** `T199` combo (`gro=off, csum=2, prefetch=Y, short_sync=Y`) | `394.2` | **`79 %`** | `15,461` (`-34.1 %`) | `7,261` (`-47.8 %`) | `4,314` |
| **D2.** `T199` combo + `copy_prepare=2` | **`427.3`** (`+17.3 %`) | **`79 %`** | **`14,940` (`-36.3 %`)** | **`6,978` (`-49.8 %`)** | **`4,284`** |

`B` had a brief `cycles_per_us=291` measurement artifact; `D1` and `D2` both ran cleanly at `cycles_per_us=400` (`+33.1 Mb/s` / `+8.4 %` from `copy_prepare=2` on top of `T199`).

### `E82` sequence context for §54

- Baseline: `tx_frames param=0 told=32 held=9 free=9199 back=0 lost=0` (`free_standard=9199`).
- 1st `echo 32 > tx_frames; echo 1 > recovery_trigger`: recovered cleanly (`held=9 free=9189 back=0 lost=0`).
- 2nd `echo 32 > tx_frames; echo 1 > recovery_trigger`: froze silently right after `[359.199319]` (§54) until hardware watchdog reset. `T200` (`3e37d94`) adds step-by-step tracing before each hardware access in `0025` to isolate the exact offending read/write.

### Head-to-head comparison: image 16 (`68f444a`, `6.12.122`) vs image 15 (`0a441b0`, `6.12.112`)

| Metric / Trial | Image 15 (`6.12.112`) | Image 16 (`6.12.122`) | Verdict |
|---|---|---|---|
| **Kernel / build** | `6.12.112` (`runner@…`) | `6.12.122` (`i29@i29`, reproducible) | **16 better** |
| **Memory (`MemAvailable` / `SUnreclaim`)** | `18.0 MB` / `16.2 MB` | **`20.5 MB` / `14.9 MB`** | **16 better (`+2.5 MB` free)** |
| **PIE / ASLR (`G9`, `T181`)** | Fixed `0x00400000` | Randomized per start (`i29prod`, `i29-mqttd`, `uhttpd`) | **16 better** |
| **APK keys (`T185`)** | `openwrt-25.12.pem` + `public-key.pem` | `openwrt-25.12.pem` only | **16 better** |
| **Client limit (`E77`)** | `32` (`caps.max_clients: 32`) | **`64`** (`caps.max_clients: 64`) | **16 better** |
| **Silent clients (`E76`, `0056`)** | Idle up to `221 s`, `disassoc=45` | **All 12 clients `0–6 s`, `disassoc=0`, `cmd_0451=0`, `free_ipc=0`** | **16 much better** |
| **Live signal updates (`E79`, `0053`/`0054`)** | Not present | `stats_period=2` live updates every `2 s`, `0` errors | **16 better** |
| **Wired offload (`E81`, `offload/0004`)** | `5 s` dip every `80 s` | **`min 850.7`, `avg 931.1`, `max 956.4 Mb/s`, `0 s < 800`** | **16 much better** |
| **`E81` UDP `600 Mb/s` (5 s, `16 MB` buf)** | — | **`262,604 / 262,604` (`0.000 %` loss)**, `0` driver/switch drops | **PASS** |
| **Software bridge (`E78`, `copy_prepare=2` + `T199`)** | `398.6 Mb/s` max (no `copy_prepare`) | **`427.3 Mb/s`, `rx_copy -49.8 %`, `100 MB SHA-256` exact match** | **16 better** |
| **`pro_ui_check.sh` `read` / `write`** | `0` / `0` failures | **`0` / `0` failures** | **Parity** |
| **`E8` (`i29-cfgbackup`) / `E10` (scan)** | `copy 25` (`40` files) / `1` BSS `4 s`/`9 s` | `copy 32` (`42` files, `12` config) / `1` BSS `4 s`/`10 s` | **Parity** |
| **`E12` (`3 alone`, `tx_frames=0`)** | `2.5–3.1 s`, `buffers -21` (`9201 → 9180`) | `4.0–4.2 s`, `buffers -37` (`9203 → 9166`), `MemAvailable 20.4 → 19.8 MB` | **Parity (needs `T200` for `A28`)** |
| **`E82` (`tx_frames > 0`, `0025`)** | Not present | **P0 watchdog reset on 2nd recovery (§54)** | **Regression risk only if `tx_frames > 0`** |

*(Note: initial `E81` UDP run with an `8 MB` Mac socket buffer and Python `recvfrom()`/`unpack()` showed `48.9 %` loss in user space; re-running with a `16 MB` buffer and `recv()` delivered **`262,604 / 262,604` (`0.000 %` loss)** with only `+1,038` `lan0` RX packets hitting the CPU. Also note on §53 `E21`: reading `offload/0003` shows `state=off known=0 written=0 to=` only appears when `auto_ports == 0`, not when the bridge rule sets `state=waiting`; the cause of that transition on image 15 remains to be verified after the 15:30 window.)*

### Live options enabled on image 16 for soak validation (volatile, reset on reboot)

Activated and verified healthy (`app_fatal=0`, `getHealth: 11/11 true`, `12 + 3` clients):
- `gro=off` on `lan0` + `lan1`, `rx_csum=2`, `rx_prefetch=Y`, `tx_short_sync=Y`, `copy_prepare=2`, `right_auto='lan0 lan1'`, `stats_period=2`.
- **Kept off for safety:** `tx_frames=0` (`0025` P0 freeze, §54) and `short_path=0` (`D14`).

## 56. Deep hardware reconnaissance on image 16 (`68f444a`, `6.12.122`): big levers for image 17 (2026-12-26)

Read-only sweep of `/proc/interrupts`, PCIe links, reserved RAM, process RSS, flash, netdev/sysctls, `dc_diag`, `status`, and the image 16 UART boot log (`uart-image15.txt` lines 2140–2650).

### 1. Memory headroom: **`+11.5 to +12.3 MB` recoverable** (unlocks image 17 stability & `F12` router mode)

`MemTotal: 96,576 kB` (`94,380K/131,072K` at boot, `35,744K` reserved, `0K` CMA; physical DDR is `128 MiB`, U-Boot's `224 MiB` aliases above `128 MiB` — never use `mem=224M`).

| Source | Current cost | Action for image 17 / `F12` |
|---|---|---|
| `cbm-jumbo-pool` (`0x21992000`, `8,192 KiB`) | **`8.00 MB` reserved, NEVER used** (`free_jumbo=1023` across all tests on images 15–16) | Shrink via patch `0005` (`cbm_jumbo_pool`) to `1 MiB` (`+7.0 MB`) or `256 KiB` (`+7.75 MB`) |
| `/usr/sbin/wpa_supplicant` | **`3,252 KB` RSS** | Not needed on AP-only images (driver lacks client mode `W12`): disable/omit until `W12` lands |
| `/usr/sbin/odhcpd` | **`1,316 KB` RSS** | `ra`/`dhcpv6` are disabled in AP mode (`91-i29-access-point`): stop in AP mode |
| Top remaining daemons | `hostapd 3,956 KB`, `netifd 2,304 KB`, `uhttpd 1,944 KB`, `i29-mqttd 1,748 KB`, `i29prod 1,544 KB`, `dnsmasq 1,488 KB`, `procd 1,384 KB`, `i29-cfgbackup 1,376 KB`, `i29-thermal 1,368 KB`, `logd 1,268 KB`, `rpcd 1,232 KB`, `ubusd 1,200 KB`, `usteerd 1,196 KB`, `ntpd 1,188 KB` | Converting `i29-cfgbackup watch` / `i29-thermal` to C later could save another `~2 MB` if needed |

Flash: `mtd10 rootfs_data` is `5.4 MB` (`308 KB` used, `6 %`, `5.1 MB` free).

### 2. Interrupts & `umt_sw`: **96 % wasted timer IRQs**

```
17: 2,674,358  c0  gptc_clockevent_0   (~5,137 IRQs/s in 2 s sample)
20: 3,872,757  c3  gptc_clockevent_3
38:    23,431  c0  wave600_wifi        (INTx)
47:   413,091  c0  grx500-ports        (DMA RX)
umt0 gctrl=a000ff05 mux=3210a987 dest=b82570c8 perd=00009c40 sw_mode=00000003
umt_sw en=1 dq_idx=222669 ticks=6163359 writes=251298 last_cnt=1 last_dqpc=222669 total=611486 dst_pa=b82570cc
```

- **`umt_sw` fired `6,163,359` times to deliver `251,298` doorbell writes (`95.9 %` wasted interrupts!).** An adaptive poll interval (or hardware `umt0` once understood; note `dest=b82570c8` vs `dst_pa=b82570cc`) would eliminate thousands of IRQs/s.
- **`CPU0` handles ALL of `wave600_wifi` (`IRQ 38`), `grx500-ports` (`IRQ 47`), and `spi_rx`/`spi_tx` (`31`/`32`).** Pinning `IRQ 38` to `CPU1` (lightest core) is a clean candidate measurement for image 17.
- Note `rps_cpus`: `eth0=2`, `lan0=c`, `lan1=c`, `phy0-ap0=4`, `phy1-ap0=4`, `rps_flow_cnt=0`, `rps_sock_flow_entries=0`, `netdev_max_backlog=1000`, `tcp_congestion_control=cubic` (no BBR module loaded).

### 3. PCIe, GPHY, and Wi-Fi boot log findings

- **PCIe links:** both `0000:01:00.0` (`BAR0 0xb8000000`, `32 MB`, `IRQ 38`, active) and `0000:03:00.0` (`BAR0 0xb4000000`, `32 MB`, `IRQ 43`, parked AUX) run at `5.0 GT/s PCIe x1` (`4.000 Gb/s`, GRX500 root port max; WAV654 chip max is `8.0 GT/s x2`).
- **GPHYs:** `grx500-gswip-mdio` boots all `5` integrated GPHYs (`GPHY0..GPHY4` from `0x24300000`), although only `lan0` (`1a000000.gswitch:01`) and `lan1` (`1c000000.gswitch:05`) exist on the i29. Leaving unused GPHYs powered down may trim minor power/heat.
- **Watchdog:** `grx500-wdt` resets the SoC after **`~10 s`** without a sign of life (`last reset: watchdog (0xd3c00c08)`).
- **`wave600` boot warnings to clean up in image 17:**
  - `gen6b: request 0x0458 has 4 bytes, 8.4.2 expects 8` (length mismatch on `0x0458`).
  - `Radio 0/1 HE_MU_OPERATION (0x047A) enable=1 failed: -122` (unsupported on gen6b 6.1.1.72 — skip sending).
- **Unknown-unicast flood observation (`dc_diag`):** both `phy0-ap0` and `phy1-ap0` showed `tx_dropped=402,262 / 402,266` frozen after the `E81` `UDP 600 Mb/s` run (`RECV_UNIQ=402,090` before `right_auto` learned the port), proving that when a high-rate wired flow is flooded by `br-lan`, both Wi-Fi radios drop it too — reinforcing why `right_auto` with turns (`E81`) matters.
- **Live soak health during sweep** (`gro=off`, `rx_csum=2`, `rx_prefetch=Y`, `tx_short_sync=Y`, `copy_prepare=2`, `right_auto=on`, `stats_period=2`, `tx_frames=0`, `short_path=0`): `rx_csum: good=33,879 unverified=0 bad=0 missed=0 false_alarm=0`, `right_auto: state=on known=16 written=15`, `app_fatal=0`, `warnings=0`, `59 °C` Wi-Fi / `69.6 °C` SoC, `MemAvailable: 18.8 MB`.

## 57. Image 16: no sleeping device sent away in 4 h 45 (E76, W16, 2026-12-26, 15:31 local)

Read-only count, over SSH, against the "before" of §50. Nothing was changed on the i29.

| | Image 15 (§50) | Image 16 |
|---|---|---|
| Length | 4 h 44 | 4 h 45, from the last restart of the Wi-Fi by hand (10:46) to 15:31 |
| Clients at the reading | not noted here | 12 on 2.4 GHz, 3 on 5 GHz |
| `disassociated due to inactivity` | **45**, four devices | **0** |

- **The same four devices were there all along.** A, B, C and D of §50 joined within 13 s of that restart and never left: one connection each, of 4 h 45, on 2.4 GHz. A was sent away 29 times on image 15. Signals now: -37, -68, -47 and -53 dBm.
- Every client had been heard less than 10 s before the reading. Image 15 let that figure grow to 221 s (§55).
- `cmd 0x0451`: no message, so the firmware has not refused the question about a silent device. `free IPC`: 0.
- `deauthenticated due to inactivity` does appear in the log. It is the second line of `hostapd`, 30 s after a device has gone by itself: one phone that moved 12 times between the two bands, and one 2.4 GHz device that left at 15:04 and came back 3 s later. Not W16.

**What this does not prove.** Image 16 also ran with other options than image 15 did, `stats_period=2` among them, and by day instead of by night. One night of image 14, without `0044`, had no removal either (§43). The fault is gone with this image and these options; that `0044` alone does it is likely, not shown. Left for E76: a phone, screen off, for ten minutes.

### Health at the same time (uptime 4 h 59)

| | |
|---|---|
| Firmware asserts, kernel warnings | 0, 0. The three `RECOVERY START` of the log are the three restarts by hand, 10:44 to 10:46 |
| Memory available | 20.1 MB (19.6 MB at 11:13) |
| Drops of `lan0`, `lan1` | 0, 0 (image 15 had 9 and 2 in 24 h) |
| `rx_csum` | `good=3850703 bad=0 missed=0 false_alarm=0` |
| `right_auto` | `state=on known=20 written=19` |
| Options | All seven still on (`gro=off` on both ports, `rx_csum=2`, `rx_prefetch=Y`, `tx_short_sync=Y`, `copy_prepare=2`, `right_auto`, `stats_period=2`). `tx_frames`, `short_path`, `shortcut`, `rx_spread` at 0 |

## 58. Image 16: read-only hardware and feature confirmations (2026-12-26, 15:52 local)

Read-only sweep over SSH at uptime `5 h 20` (`load 0.03 / 0.07 / 0.07`, no writes, no restarts). `E76` remained at `0` `disassociated due to inactivity` (`deauthenticated due to inactivity`: `10`, unchanged since §57).

| Area | Live reading on image 16 | Impact |
|---|---|---|
| `wpad-mbedtls` (`802.11r` / RADIUS) | Strings in `/usr/sbin/wpad`: `mobility_domain` (2), `ft_over_ds` (1), `ft_psk_generate_local` (1), `FT-PSK` (4), `SAE-EXT-KEY` (8), `RADIUS` (73), `eap_server` (4) | `F1` (`802.11r`) and EAP/RADIUS are compiled in (`ieee80211r` string = 0 was a false negative) |
| Guest isolation (`F2`) | Modules loaded: `nf_tables`, `nf_conntrack_bridge`, `nft_meta_bridge`, `nft_reject_bridge` (`table inet fw4` active) | No extra kernel module needed for image 17 |
| RAM headroom (`T202`) | DTB `cbm-jumbo-pool` `size=0x00800000` (`8 MiB`), `cbm-standard-pool` `0x01200000` (`18 MiB`); `odhcpd` RSS `1,324 kB` | Confirms `+7.0 MiB` + `1.3 MB` ≈ `+8.3 MB` over today's `19.2 MB` `MemAvailable` |
| Idle `wpa_supplicant` | `procd` instance `wpad.supplicant` (`-n -s -g /var/run/wpa_supplicant/global`, empty socket), RSS `3,252 kB` | Extra `+3.2 MB` reserve if ever needed for router mode (`F12`), without removing the binary |
| Userland binaries & flash | Present: `nft`, `dnsmasq`, `odhcpd`, `apk`, `iperf3`, `tc`, `ethtool`, `hostapd`, `wpa_supplicant`. Absent: `snmpd`, `opkg`, `iptables`, `switch_cli`. `/overlay`: `5.1 MB` free of `5.4 MB` (`6 %` used) | Room for optional `snmpd` (`F7`) via `apk` |
| `wave600` caps (`W8`/`W12`) | `phy0` and `phy1` report `managed` + `AP` (`<= 8`), `Maximum associated stations in AP mode: 64` | `64`-client cap confirmed; real STA flow (`W12`), `dump_survey` (`F11`) and `127` clients remain for image 18 |
| PCIe & IRQ affinity | PCIe `5.0 GT/s x1` (endpoint max `8.0 GT/s x2`). `IRQ 38` (`wave600_wifi`: `106,682`) and `IRQ 47` (`grx500-ports`: `3,804,101`) have `affinity=0-3` but land 100 % on `CPU0` | Expected on this SoC |
| Datapath & `right_auto` | `rx_csum=mode=2`: `good=4,081,220`, `bad=0`, `missed=0`, `false_alarm=0`, `unverified=1`; `right_auto`: `state=on known=19 written=18 to=lan0,lan1,`; `queue=35` (`to=ep0`): `dropped=0,2263,0,0` unchanged over 5 s (`+813` in / `+813` out / `+0` drop) | `queue=35` drops are historical from earlier bursts/floods; zero live drops on `lan0`/`lan1`/`Wi-Fi` |
| Watchdog & boot warnings | `grx500-wdt` active (`last reset: watchdog`, ~10 s); `gen6b: request 0x0458 has 4 bytes, 8.4.2 expects 8` (23 PSDB tables confirmed OK); `Radio 0/1 HE_MU_OPERATION (0x047A) enable=1 failed: -122` | Confirms `10:32` `E82` watchdog reset; `0x047A` unsupported on `gen6b 6.1.1.72` |
| `usteer` & thermals | `enabled=1`, `local_mode=1`, `assoc_steering=0` (`T197` active); `userspace` at `800 MHz`; CPU `69.2 °C`, `hwmon0` `60.0 °C`, `hwmon1` `70.0 °C` | Healthy and stable |

## 59. `E82` (`tx_frames=32`) freeze isolated at `T200` step 4 (`J1`, 2026-12-26, 16:24 local)

Flashed the verified CI image containing **`T200` (`177d219`)** (`5463540`, run `51950857358`, `guard-squashfs-sysupgrade.bin` SHA-256 `d0275760…`, assembled with the 9 Wi-Fi files: `6,750,505` B, SHA-256 `22e060ce…`, authorized by maintainer in chat). Boot guard confirmed (`0 attempt(s) not confirmed`) and `right_auto=off` before starting. Passive `J1` UART capture active throughout.

| Restart | `tx_frames` | Trace on `J1` | Result |
|---|---|---|---|
| **#1** | `32` | `the chip may hold 32 frames to send (tx_frames=32)` (`first_free_known` armed) | **Clean recovery** (`told=32 held=12 free=9191 back=0 lost=0`) |
| **#2** | `32` | `step 1` (chip SHRAM) → `step 2` (`DQREQ` off + `GRX500_FSQM_RAM` walk) → `step 3` (ring read) → `41 frames of the chip are lost for the switch (-71), which has 9145 free` | **No freeze** (`-EPROTO` at step 3 skipped step 4; `held=18 free=9144 back=0 lost=41`) |
| **#3** | `32` | `step 1` → `step 2` → `step 3` → **`grx500: Wi-Fi restart, step 4: 25 buffers go back`** → **`ROM VER: 2.1.0`** | **Instant SoC freeze inside step 4**, reset by `grx500-wdt` (~10 s, `last reset: watchdog (0xd3c00c08)`) |

**Root cause isolated (`datapath/0025-wave600-frames-to-send.patch`):**
- `step 1` (chip SHRAM), `step 2` (`DQREQ` clear + `GRX500_FSQM_RAM` walk), and `step 3` (ring descriptor read) all completed on real silicon without freezing.
- The freeze occurs **inside `step 4`**, where `grx500_dcdp_frames_back()` writes buffer addresses directly with `__raw_writel(..., regs + GRX500_DQM_CPU_PTR_RTN)` on **`tmu_port = 4` (`ep = 8`, the DirectConnect PCIe port)** after clearing `GRX500_DQM_CPU_CFG_DQREQ`.
- Everywhere else in `grx500-datapath.c`, buffers are returned through a **CPU return port (`0..3`)** via `grx500_cbm_cpu_return()` / `grx500_give_back()`. `wave600_mock.c` missed this because it accepted `GRX500_DQM_CPU_PTR_RTN` writes on `SW_PORT` (`tmu_port = 4`, `ep = 8`).
- **Secondary finding (recovery #2, `T228`):** `step 3` returned `-EPROTO` (`-71`) with `out = 41` (`lost = 41`; note `held = 18` was read *after* recovery, not before). Live checks on `image17-rc1` proved `(dptr >> 16) & 0x1f == dqpc & 0x1f` (`7/7`, `T224`), ruling out a misaligned `dptr`. Since `-EEXIST` (`-17`) and `-ERANGE` (`-34`) did not occur, only two `step 3` branches return `-71`: **(A)** `out - had > 32` (`had <= 8` when `out = 41`), or **(B)** a ring slot `(at - i) & 0x1f` whose buffer is already in the switch free list (`grx500_dcdp_mark_back() == 0`, strongest suspect). Both are now provoked in `wave600_mock.c` (`pd_bad = 4` and `5`), and `PR #154` logs which branch fires.

Post-reset recovery: i29 booted cleanly back up with `tx_frames=0`, `right_auto=off`, `11` clients on 2.4 GHz and `2` on 5 GHz.

## 60. `image17-rc1` (`49440d2`) live verification: `T202` RAM proven, 2 real bugs caught (`J1`, 2026-12-26, 18:55 local)

Flashed the verified `dev` build **`51961401323` (`49440d2`)** containing `T200`, `T202` (`+8.3 MB` RAM), and `T205`–`T216` (no `T219` yet; `tx_frames` stayed `0` throughout). CI `guard-squashfs-sysupgrade.bin` SHA-256 `c8b3bbd4…`, assembled with the 9 Wi-Fi files (`6,750,505` B, SHA-256 `ce68640e…`, authorized by maintainer in chat). Passive `J1` UART capture active throughout.

| Test | Live result on `image17-rc1` | Verdict |
|---|---|---|
| Boot & `J1` | Clean boot (`0` `APP_FATAL`, `0` kernel warnings/faults); boot guard confirmed `0 attempt(s) not confirmed`; `11` clients 2.4 GHz / `2` on 5 GHz; `57 °C` Wi-Fi / `66 °C` SoC; `i29-mqttd` connected | **PASS** |
| **`T202` RAM headroom** | `cbm-jumbo-pool` `size=0x00100000` (`1 MiB`), `odhcpd_running=NONE`, `odhcpd_enabled=NO`. `MemTotal`: `96,576 → 103,744 kB` (**`+7,168 kB` = `+7.0 MiB` exact**). `MemAvailable`: `19.2 MB` (image 16) → **`28.9 MB`** (**`+9.7 MB`**) | **PASS** |
| `T198` (`cronloglevel`) | `system.@system[0].cronloglevel=9` | **PASS** |
| `T203` (`first_checks.sh`) | `29/29` PASS after boot confirm (only temporary `stats_period=2` flagged, restored to `0` afterwards) | **PASS** |
| `T205` (`F8` *Connection Watch*) | `4` references in `/usr/sbin/i29-health-guard.sh`; `getExtendedStatus.uplink` returns `enabled: false, action: "alert", interval_s: 60, fails_before_action: 3` | **PASS** |
| `T206` (`getPacketData` / `setSystemTime`) | `getPacketData` returns `ok: true` with live `wired` / `band_5g` counters; `setSystemTime` rejects `2020-01-01 00:00:00` cleanly | **PASS** |
| `T207`/`T211`/`T213`/`T216` (`F2` isolation) | Persistence hooks present in `30-i29-reapply` and `i29-health-guard.sh`; `getExtendedStatus.guest_iso` valid; exact `table bridge i29_guest_iso` loads via `nft -f`; `right_auto` transitioned **`listening → waiting (br-lan has nftables rules) → listening`** | **PASS** |
| `rx_csum=mode=2` | `good=16,750`, `bad=0`, `missed=0`, `false_alarm=0`, `unverified=0` | **PASS** |
| `T210` (`F12` router mode refusal) | `setDeviceMode {"mode":"router"}` cleanly refused without `/etc/i29pro_router_mode.enabled` | **PASS** |
| **`T210` (`viewer` read-only ACL)** | `/usr/share/rpcd/acl.d/luci-app-i29-pro-viewer.json`: **No such file or directory** (`research/kernel-6.12/pro/stage.sh` only copies `luci-app-i29-pro.json`) | **BUG → `T220`** |
| **`T208` (`F1` `802.11r` / `FT`)** | `getStatus.primary_ssids` exposes `ieee80211r`/`mobility_domain`/`maxassoc: 64`, `ft=true` on `none` refused with `guard_armed=NO`. **However**, live `hostapd v2.12-devel` rejects `802.11r` without `nas_identifier` (`FT (IEEE 802.11r) requires nas_identifier to be configured as a 1..48 octet string`), and neither `/lib/netifd/hostapd.sh` nor `rpcd/i29pro` sets `nasid`! Passing `nas_identifier` clears the FT error. *(Also note: the live 5 GHz SSID uses `psk3-mixed-aes`, which `T211` properly refuses for `ft_psk_generate_local`.)* | **BUG → `T220`** |

## 61. `image17-rc1`, first night left alone, and what `missed=0` of `rx_csum` does not say (`49440d2`, 2026-12-27, 08:26 local)

Read-only, over SSH and on the serial console. Uptime 13 h 35, of which **8 h 32 without a change**: `gro` and `right_auto` were tried once more, until 23:53 ([T236](HARDWARE_MAX_6.12.md)). Five of the seven switches of T199 on, as in `STATUS.md`: `right_auto` and `stats_period` off. **This is not the night of E81**, which needs all seven.

| | |
|---|---|
| Firmware asserts, restarts of the Wi-Fi, kernel warnings, `free IPC` | 0, 0, 0, 0 |
| Memory available | 28.4 MB (29.2 MB at 21:20): it does not melt away |
| Temperature | SoC 69.6 °C, Wi-Fi 60 °C |
| Clients | 11 on 2.4 GHz, 6 on 5 GHz. 11 of the 17 have been connected since the start of the image, without one break |
| Sleeping devices sent away (W16) | 0, in the 4 h 13 that the log still holds |
| Drops of `lan0` | 2, of 10 and 11 s, at 23:55 and 08:07 (D12). `lan1`: 0 |
| `getHealth` | 11 of 11, no alert |
| `rx_csum` (mode 2) | `good=29445624 bad=2` |

Left for E80: 24 h, on the candidate that will be the final image.

### `missed` and `false_alarm` cannot move in mode 2

`grx500_rx_csum()` (`0004`, unchanged on this point by `0013`) checks the verdict of the switch in software **in mode 1 only** (observe). In mode 2 (use) it returns before that check. So:

- **`missed=0 false_alarm=0` read with `rx_csum=2` proves nothing**, here, in §55 to §57 or in the readings of the first candidate. The proof that the switch is right is the reading in mode 1 on image 15: 947,751 good frames and 40 damaged on purpose, no error (§52, §53). It still stands.
- **`tools/hwtest/night.sh` cannot stop on them:** it sets `rx_csum` to 2, then watches two counters that stay at 0. This stop never acts, and a night "without `missed`" adds no evidence. The other stops of the script do not depend on it. Corrected by T235: a minute in mode 1 before the switches.
- `bad=2` is not a fault of the i29: two frames that the switch says are damaged, in 29 million. They are left to the Linux stack, as with `rx_csum=0`. Whether the switch was right about them is not known, for the reason above.

No reason here to hold back `rx_csum=2` (PR 134). To make the proof wider: an hour in mode 1 on ordinary traffic, with the maintainer's word. It costs processor time, so not during a speed test.

## 62. `image17-rc2` (`d143147`): live Mac multi-GB download diagnosis (`D13`, `S17`, 2026-12-27, 13:30 local)

Strictly read-only capture during a real multi-GB download to a Mac on `5 GHz` (`night.sh` running, `0` changes made on the router, `0` scans).

| Reading | Value | Notes |
|---|---|---|
| Uptime / `night.sh` | `4 h 41`, load `0.02 / 0.10 / 0.09` | `rx_csum`: `4,477,959` good, `0` bad; `right_auto=on` (`known=22 written=20`); `MemAvailable` `22.9 MB`; `70.0 °C` SoC / `60–61 °C` Wi-Fi; `12` + `6` clients; `0` crashes/warnings |
| Mac Wi-Fi link | `802.11ax` (`HE80`, `2x2`), `MCS 10–11`, `1200.9 Mb/s`, `-29..-41 dBm`, `per=0–1 %` | Channel `36` `load=0 %`, `utilization=4–21 %` (`79–96 %` empty air), `noise=-74..-75 dBm` |
| Router CPU & WAN | CPU `4–6 %` busy on all 4 cores; `ping 1.1.1.1`: `7.0 ms`, `0 %` loss | Neither CPU nor WAN link is saturated |
| Throughput to Mac | `26.2 Mb/s` (`3 s` `fw_stats` delta) to `30.5–42 Mb/s` (`6 s` `/proc/net/dev` delta) | Far below the `1200.9 Mb/s` PHY rate |
| `Δmpdu ÷ Δppdu` (`sid 5`) | `3,099 ÷ 334` = **`9.3` MPDU/PPDU** | Consistent with `tx_frames=32` cap (`E43`: `9.8–11.5`) |
| Internal chip losses (`sid 5`) | **`Δlost=+101` / `6,813` (`1.48 %`)** in `3 s` *(cumulative: `24,516` `lost` vs `5,562` `retried`, `~77 %` non-retried)* | Classic `D13` (`too_old`) signature throttling single-stream TCP even at `per=0 %` |
| `gswipr_p15` congestion | `tx_congestion_drop`: **`1,901 → 2,028` (`+127` in `~1 min`)** | Burst drops before the Wi-Fi chip (`queues` `dropped=0,0,0,0`) |
| `umt_sw` polling (`CPU2`) | `84,237,649` ticks / `3,128,108` writes (**`96.3 %` empty overall**; `80 %` empty even during active download) | Directly motivates `datapath/0029` (`umt_adaptive` in PR `#186`) |

*Caveat:* remote server throttling cannot be excluded from the i29 alone, but `1.48 %` internal chip losses and `+127` `gswipr_p15` drops independently explain low TCP throughput. Image 18 (`#186`, `datapath/0027` + `0029`) stages both fixes (`tx_frames` ladder `32 → 256 → 2048` with `J1`, and `umt_adaptive=1`).

## 63. Image 18.1 (`7055aec`) live + `J1`: `D16`, `S17`, `E82`, `D13` (`400.7 Mb/s`) & hardware audit (2026-12-27, 17:56–18:36 local)

On maintainer's explicit chat approval (*"Oui récupéré les logs avant le flash, go flash"*, 17:51 Paris), pre-flash `image17-rc2` (`d143147`) `night.sh` soak archived (`1,034` lines, `9h04`, `0` errors/warnings/crashes, `rx_csum` `14,727,280` good / `0` bad). Flashed `image18.1` (`7055aec`, CI `52122564097`, `10/10` green, `guard-squashfs-sysupgrade.bin` SHA-256 `7f03e668…`, assembled w/ 9 Wi-Fi blobs: `6,947,113 B`, SHA-256 `129012b1…`). Auto-confirmed on first boot (`0 attempt(s) not confirmed`). Passive `J1` UART capture active throughout.

| Test / Subsystem | Live measurement on `image18.1` (`7055aec`) | Verdict |
|---|---|---|
| Boot, `0061`, `T245`/`T246` | `0` Oops/`APP_FATAL`, **`0` `HE_MU_OPERATION (0x047A)` warning**, `i29prod` native active (`2,040 kB` VSZ), `wpa_supplicant` stopped in pure AP mode, **`MemAvailable` `29.9 MB` at boot** (`24.5–26.0 MB` after recoveries + T199), `/overlay` `308 KB / 5.2 MB` (`4.9 MB` free) | **PASS** |
| `/pro/` HTTPS, ACLs, RPCs | `HTTP/1.1 200 OK`, `nosniff`, `DENY`, `Referrer-Policy`, `HSTS`, `app.js` gzip `58,101 B`, `viewer` ACL present (`887 B`), `getHealth` `11/11` `true`, `rts_threshold: 2347`, `lan0`/`lan1` `1000 Mb/s full`, `getModeStatus` & `getDhcpLeases` OK. Cosmetic bug caught: `getExtendedStatus.sta_bridge.wpa_supplicant` checked `which` instead of `pidof` (fixed in `18.2`) | **PASS** |
| `F11` (`0x040C` survey) | `iw dev phy0-ap0 survey dump`: `active: 100 ms / busy: 1 ms -> 0 ms -> 1 ms` live on ch 11 (quiet air) | **PASS** |
| **`S17` (`0029` `umt_adaptive`)** | 15 s A/B at identical traffic (`5,739` vs `5,729` pkts): `umt_adaptive=0` → `75,069` ticks (`5,005/s`), `2,699` writes; `umt_adaptive=1` → **`30,359` ticks (`2,024/s`, `−59.6 %`)**, `2,482` writes, `0` softnet drops, `ping 1.1.1.1`: `0 %` loss, `6.84/7.48/9.13 ms` | **WIN (`default=1` in `18.2`)** |
| **`D16` (`0028` 2nd SSID capture)** | Enabling `phy0-ap1` (`radio0_1`) jumped `rx_unknown_sender` `11 -> 253 -> 529`. Exact `0028` bytes (MACs omitted): `sub-interface 0880, 0881, 0884, 0885, 0886, 0889` (`pmac 4e 28 90 00 08 8X 00 01`, `dw0 00004000`, `dw1 ...1000`) → **`ep_bit=1` (`0x0800`) on `radio0` (2.4 GHz)** confirmed to the single bit | **PROVEN (`0062` in `18.2`)** |
| **`E82` (`tx_frames` CBM return)** | `0025` already returns via `grx500_cbm_cpu_return()` (CPU ports `0..3`). 6 recoveries run w/ `J1`: `#1` (`32→32`) OK `4.03 s`; `#2` (`32→32`, `held=19`) **PR `#154` branch `(B)`** caught (`step 3 ring slot 3 at=5 out=5 had=2 addr=0x2174d8c0 ret=0`, `-71`, `5` lost, no freeze); `#3` (`32→2048`) **`8/8` back**, `0` freeze; `#4` (`2048→2048`, `held=23`) **`23/23` back (`back=31`)**, `lost` unchanged, `0` freeze `4.10 s`; `#5` (`2048→32`) **`26/26` back (`back=57`)**, `0` freeze; `#6` (`2048→4096`) branch `(B)` again (`slot 26 at=27 out=43 had=40 addr=0x20d7c0c0 ret=0`, `43` lost, no freeze) | **No freeze any more (`57` back).** Not solved: two of the six lost buffers, 5 and 43 (T257 in [`PLAN.md`](../PLAN.md)) |
| **`D13` (`LAN0 → 5 GHz` HE80, `-31 dBm`, `200 MB`, 1-stream)** | Control **`tx_frames=32`**: **`38.4 Mb/s`** (`41.71 s`). **`tx_frames=2048` + `T199` + `umt_adaptive=Y`**: **`400.7 Mb/s`** (`3.99 s`, **`×10.4`!**). **`tx_frames=4096`**: **`403.8 Mb/s`** (`3.96 s`, `+0.8 %` — sweet spot is `2048`). Bridge `4-stream 400 MB`: `308.2 Mb/s`. Cloudflare: `205.5 Mb/s` (1s `50 MB`), `263.2 Mb/s` (4s `100 MB`), `233.8 Mb/s` UL (`20 MB`, `0.68 s`). `rx_csum=2`: **`3,135,959` good / `0` bad**. `right_auto=on`: `known=23 written=21`. `61.0 °C` Wi-Fi / `70.0 °C` SoC | **BREAKTHROUGH (`default=2048` in `18.2`)** |

### Deep hardware audit (`J1` + live sysfs, read-only)

- **PCIe links:** `0000:01:00.0` (`irq=38`) and `0000:03:00.0` (`irq=43`, both `8086:09d0`) run at `5.0 GT/s PCIe x1` (root port `1bef:0030` max `5.0 GT/s x1`).
- **IRQ affinity (`MIPS GIC`):** both `IRQ 38` (`wave600_wifi`) and `IRQ 47` (`grx500-ports`) defaulted to `CPU0`. Verified `/proc/irq/47/smp_affinity` is writable: writing `2` immediately moved `grx500-ports` interrupts (`254` in `1 s`) onto `CPU1`. Added as `irq_47_affinity=2` in `i29-net-tune`.
- **Wi-Fi PHY capabilities (`iw list`):** `phy1` (`5 GHz`) advertises `HE160/5GHz` & `VHT 160 MHz` (`ch 36–48` `23 dBm`, `52–64` DFS `20 dBm`, `100–140` DFS `23 dBm`, `149–165` `13 dBm`); `phy0` (`2.4 GHz`) `HE20` `ch 1–13` (`20 dBm`). *(Future post-parity trial: `HE160` exceeds stock Tenda `80 MHz`.)*
- **U-Boot / boot / storage:** `ROM VER: 2.1.0`, `cps cpu/ddr run in 800/666 Mhz`, PHY fw `0x8548`, 4 CPUs online via CPS+VMB in `0.52 s`, `thermal_zone0` critical trip `125 °C`, `cpufreq` `userspace` `800/600/150 MHz`, `cfgbackup` `copy 41` (`11,050 B`, slot `0`), `Slab` `24.5 MB` (`15.7 MB` unreclaimable), `0` runtime kernel warnings (`1` benign `fs/super.c:647` during `image17-rc2` `sysupgrade` unmount).
- **Datapath / PAE / queues / switch:** `grx500-pae` active (`tfcr_num=0080` = `128` HW flows, `gctrl0=0008, gctrl1=0201`); `umt0` `perd=0x9c40` (`200 µs` @ `200 MHz`), `gctrl=0xa000ff05`; `ls0..ls3`: only `ls2` active (`dequeued=3,765,942`, `ls0`/`ls1`/`ls3` = `0`); `rx_spread cpus=0`; `gswipl`/`gswipr` `1023` pieces, `pressure=10`; `gswipr_p0` `3.73M` TX / `0` drop / `0` CRC, `gswipr_p9` `958k` RX / `0` drop / `0` CRC. **Future tuning lead:** `queues` shows `queue=35 (to=ep0)` `limit=32` (`dropped=0,9844,0,0`) and `queue=36 (to=ep8)` `limit=32` (writable sysfs).
- **Crypto / CPU / unused modules:** `GRX500 rev 1.2`, `MIPS interAptiv V2.0`, `ASEs: dsp mt eva`, `4` HW watchpoints; **no HW crypto accelerator (EIP123) or USB controller in DT** (`/proc/crypto` pure software); `0000:03:00.0` bound to `wave600_wifi` (`IRQ 43` unused); `cal_dump` `3,081 B`; loaded AP-unused router/QoS modules (`sch_cake`/`htb`/`hfsc`/`pie`/`tbf`/`ingress`, `ppp*`/`pppoe`/`slhc`) total `~212 KB` code (kept so `F12` Router Mode works without installs).
- **5 GHz `HE160` confirmed:** `iw list` reports `HE160/5GHz`, `VHT 160 MHz`, `MCS 0–11` 2x2 @ `160 MHz`, `short GI 160/80+80` (exceeds stock Tenda `80 MHz`).

## 64. Image 18.1 (`7055aec`): TMU `queues=2048`, `IRQ 47 → CPU1`, `HE160` live trial, `515.9 / 319.0 Mbps` phone speedtest & LED reality (2026-12-27, 19:02–19:39 local)

All tests performed live in RAM on `image18.1` (`7055aec`) with `J1` passive UART capture active (no MACs/SSIDs/IPs printed).

### TMU queue depth & IRQ affinity A/B (`LAN0 → 5 GHz HE80`, `-42 dBm`, same Mac)

| Configuration | `1-stream 200 MB` | `4-stream 400 MB` | `8-stream 400 MB` | `tx_congestion_drop` | `Δq35 dropped` |
|---|---|---|---|---|---|
| `tx_frames=32` (old default) | `38.4 Mb/s` (`41.71 s`) | — | — | `+127/min` | — |
| `tx_frames=2048` + `T199` + `umt_adaptive=Y` (`q=32`, `IRQ47=CPU0`) | `424.7 Mb/s` (`3.77 s`) | `434.1 Mb/s` (`7.37 s`) | — | `0` | `+3,083` |
| `+ q35=256, q36=256, IRQ47=CPU1` | `443.6 Mb/s` (`3.61 s`) | `391.9 Mb/s` (`8.17 s`) | — | `0` | `+1,672` |
| `+ q35=1024, q36=2048, IRQ47=CPU1` | `460.1 Mb/s` (`3.48 s`) | `441.6 Mb/s` (`7.25 s`) | — | `0` | `+2,742` |
| **`+ q35=2048, q36=2048, IRQ47=CPU1`** | **`461.3 Mb/s` (`3.47 s`, `×12.0`!)** | **`459.7 Mb/s` (`6.96 s`)** | **`452.4 Mb/s` (`7.07 s`)** | **`0`** (`1,736→1,736`) | **`+439` (`8-stream`)** |

- `1.1.1.1` WAN ping: `0 %` loss, `6.18 / 7.78 / 13.62 ms`; `free_standard=9,043`; `queue=36` (Wi-Fi DC) `dropped=0`; `IRQ 47` (`grx500-ports`) `100 %` on `CPU1`. Defaulted in `i29-net-tune` for **Image 18.3**.

### `HE160`, `2.4 GHz`, `LAN0`/`LAN1` & real phone Google Speed Test

- **`HE160` (`ch 36`, `center1: 5250 MHz`, `width 3`):** DFS CAC `60 s` passed with `0` errors (`the firmware reports radars`, ETSI TPC `20 dBm`); one household client (`sid 4`) linked at **`160 MHz HE-MCS 6 2x2` (`1,297.1 Mb/s` PHY @ `-56 dBm`)**. Mac (`HE80` max): `436.5 Mb/s` (1s DL), `425.6 Mb/s` (4s DL), `84.5 Mb/s` UL. Restored **`HE80` (`23 dBm`, instant start, no DFS wait)** as default; `HE160` kept as working opt-in.
- **Phone Google Speed Test (same server **Turin**, same phone `sid 0` at `HE80 MCS 9 -46 dBm`):** morning `10:19` (`image17-rc2`, `tx_frames=32`, `q=32`) **`234.2 Mbps` DL / `49.2 Mbps` UL / `19 ms`** → `19:36` (`tx_frames=2048` + `q35/q36=2048` + `IRQ47→CPU1` + `umt_adaptive=Y` + `T199`) **`515.9 Mbps` DL (`×2.2`) / `319.0 Mbps` UL (`×6.5`) / `12 ms` (`−37 %`)** (`914,416` OK / `36` lost = `0.004 %`, `rx_csum` `7,812,767` good / `0` bad, `61.0 °C` Wi-Fi / `69.6 °C` SoC, `MemAvailable` `26.1 MB`). *(Marseille `25 ms` run at `19:35`: `374.3 / 37.9 Mbps`.)*
- **`2.4 GHz HE20` (`ch 11`, `-18 dBm`):** `66.4 Mb/s` DL (`100 MB`, 11 IoT clients sharing airtime). **`LAN0`/`LAN1`:** both `up 1000 full`, `0` drops (`E81`: `931.1 Mb/s` wired).
- **`J1` confirmation of `0062` (`radio1`) & board facts:** `0028` logged `sub-interface 0000` and `0002` (`ep_bit=0`) on `5 GHz`, proving both halves of `0062`. `W25Q128BV` `16 MiB` SPI NOR (`mtd0`/`mtd4` RO `0x800`, `mtd6`/`mtd11` RW `0xc00`), `LTQ_MPS_CHIPID=0x20020713`, L1 I/D `32 KB`, L2 `256 KB`. **RAM correction:** U-Boot's `DRAM: 224 MiB` aliases above `128 MiB` (`HARDWARE_MAP.md:38`); real physical DDR is **`128 MiB`** (never boot with `mem=224M`).
- **LED reality:** physical LEDs are **white** (`green_led` `sysfs` label) and **blue** (`red_led` `sysfs` label) — there is no red or green LED. `/pro/` UI (`i18n.js`) already labels them *White/Blue* (*Blanche/Bleue*) with full controls (`LED On`, `Stealth Off`, `Find Me`, night schedule); kernel `sysfs` labels remain unchanged for backward compatibility with `reset`, `i29-health-guard.sh`, `rpcd`, and `sysupgrade`.

## 65. The images from 27 to 31 December: `db6d62e` (18.3), `d29ba5c`, `v6.2` (`3af49a5`)

Written on 2026-12-31 from what [`STATUS.md`](../STATUS.md) said on those days (its former versions: `5cca7a5`, `10a1b79`, `df1b33e`, `d3b771d`, `7115c42`, `8cb229f`). **No raw reading was kept for this section.** The maintainer chose these installations (said on 2026-12-31).

| Image | On the i29 | Read there |
|---|---|---|
| `db6d62e` (18.3), CI `52164613743` | From 2026-12-27, 23:22, for about 4 h | Confirmed at its first start, no attempt left. 27.6 MB of memory available, processor at 68.4 °C, `getHealth` 11 of 11. All its switches on from the start |
| `d29ba5c`, CI `52191378276` | From 2026-12-28, 03:26, until `v6.2` | After 5 h 36: no crash of the Wi-Fi firmware, no warning of the kernel, 29.3 MB available. `lan0` dropped once, for 11 s, at 05:22 |
| `v6.2` (`3af49a5`) | Since 2026-12-29 | No error of the kernel, 27.0 to 28.8 MB available, `getHealth` without an alert, no loss in the switch. On 2026-12-31: up for 1 day 19 h, 27.5 MB. The pages of `v6.58` and the Lua modules of `v6.59` had been put in by hand |

**One crash of the Wi-Fi firmware on `db6d62e`** (D17): 5 GHz, `APP_FATAL`, line 1031, by itself, less than 45 minutes after the start. The devices were back after 4.1 s: 11 buffers returned, none lost, 9,200 free, no freeze. Not seen again since.

**Speeds, a phone on 5 GHz at 80 MHz, from the Internet:**

| Image | Down | Up | Delay |
|---|---|---|---|
| `db6d62e`, 2026-12-27, 23:54 | 437.4 Mb/s | 76.2 Mb/s | 20 ms |
| `v6.2`, 2026-12-29 | 321.7 to 322.3 Mb/s | 396.4 Mb/s | 20 ms |

A Mac on `v6.2`: 293.1 down, 372.3 up. The best of a single day stays the one of §64 (515.9 and 319.0). The line to the Internet and the hour differ from one test to the next: these figures do not compare two images.

**The second network of 2.4 GHz** (D16, `0062`): on `d29ba5c` a phone had an address and the Internet there, with the LAN blocked (`block_lan`), and `rx_unknown_sender` stayed at 0. On `v6.2`, 93.3 Mb/s down and 132.8 up, and `right_auto` stayed on. One phone, one band; *two* devices that must not see each other were not tried (E22, E45).

**Also on `d29ba5c`, 2026-12-28:** a scan of the radio with 12 devices on 2.4 GHz and 3 on 5 GHz, all still connected afterwards (E73, first part; not during a call); a copy of the settings of 11.1 KB; an update from `/pro/`, reported as passed without its details (E50).

## 66. 2027-01-01: `026e9a6`, the image of `dev`, on the i29

Installed by another agent with the maintainer's word, by `sysupgrade` with the settings kept, through the boot guard. Written from its [report](https://github.com/morgeek/tenda-i29-OpenWRT/pull/263), which ends 7 minutes after the start.

| | |
|---|---|
| Image | The main image of the CI as it is (run `53033988354`), without the Wi-Fi files: SHA-256 `9305c0b4f1391bbe961087a19ef16f0752d28025800fd0adc96cc7ac710dca2f`, the same on the computer and on the i29. `sysupgrade` kept the nine files with the settings |
| Boot guard | `next boot: main system, 0 attempt(s) not confirmed` |
| Memory, load | 31,956 kB available; 0.45, 0.80, 0.50 |
| Copy of the settings (D18) | Before: number 46, of 2026-12-29, 08:00. After: number 47, of 2027-01-01, 00:49 UTC, 11,358 bytes. The first copy of `i29prod` after its start, not yet a second |
| Rescue system, checked (T260) | `good`, no alert |
| Buffers of the Wi-Fi chip (T257) | `tx_frames` 2048 told, 19 held, 9188 free, 0 lost; no restart of the chip |
| Wi-Fi | 11 devices on 2.4 GHz, 3 on 5 GHz, the second network of 2.4 GHz on the air |
| Kernel log | No fault of the kernel, no error of the Wi-Fi driver |

Not reported: `first_checks.sh` (E1), a speed, the temperatures, a phone on the guest network.

## 67. 2027-01-02: `2861973` (T268), the image of `dev`, on the i29

Overnight soak of `026e9a6` before the upgrade: `up 23 h 21 min`, `load average: 0.53, 0.66, 0.73`, `MemAvailable: 28,656 kB`, `0` kernel or Wi-Fi driver errors, `0` lost switch buffers (measured at `up 7 h 56 min` across `9.78M` TX frames), `copy 47` intact, rescue `good 176`.

Installed `2861973` (`T268`) over SSH with the maintainer's explicit word, settings kept, through the boot guard (`sysupgrade -T` OK). Nine Wi-Fi files stayed in `/overlay` only (no factory reset or 5 s button press until a completed image is installed).

| | |
|---|---|
| Image | `/usr/share/i29-pro/commit` = `286197338bbb4b5e9f119ad1206f6f3713bff31f` (CI run `53204379475`, `openwrt-lantiq-xrx500-tenda_i29-guard-squashfs-sysupgrade.bin`, SHA-256 `7fd1847f72b694b79c632b8f64bc05584c7a61813efad40ef5e40ddfcbb3b64d`, verified locally and on the router) |
| Boot guard | `next boot: main system, 0 attempt(s) not confirmed` (auto-confirmed) |
| E1 (`first_checks.sh`) | First run reported 1 false failure (`i29-thermal does not run`: `i29prod` runs the thermal guard natively since image 18+, `/tmp/i29-thermal.native=1`). Fixed in `tools/hwtest/first_checks.sh` (T271); re-run on live i29 → **`== 0 failure(s)`** (`PASS  i29-thermal runs (in i29prod)`) |
| Memory, storage, load | `MemTotal 103,744 kB`, `MemAvailable 23.3–30.9 MB`, `/overlay` `892 KB / 5.4 MB (16%, 4.5 MB free)`, no program in `/overlay`, `load 0.79–1.00` |
| Temperatures, CPU | `cpu-thermal 80.4 °C`, `grx500 80–81 °C`, `wave600 73 °C`, `heat guard: normal`, CPU `800 MHz` (`conservative`, Eco night profile active 23:00–07:00), critical trip `125000`, `softlockup/hardlockup_panic 1 1` |
| `i29prod v2.9.0` | `RSS 1,588 kB`, `nl80211_zero_fork: true`, `fast_forks: 0`, `last_fast_ms 16.4 ms`, `/tmp/i29prod.prom` `191` lines (`9.4 KB`), `getHealth` 7/7 checks `true`, `health alert: 0` |
| Cables & packet path | `lan0 1000 full`, `0` errors, `pause frames: off`, `rps_cpus: 2 c c`, `short_path=0`, `rx_spread=0`, `shortcut=0`, `right_auto: on`, `tx_frames=2048`, `umt_adaptive=Y`, `copy_prepare=2`, `rx_prefetch=Y`, `tx_short_sync=Y`, `stats_period=2`, `gswipr` `0` drops/CRC, `rx_bad_descriptor=0` |
| New T265/T268 capabilities | `/usr/sbin/i29acme` (`1.2.0`), `/usr/sbin/mini-snmpd` (stopped by default), `/usr/sbin/pppd`, `/usr/sbin/wpa_supplicant`, `/usr/sbin/i29-mode` (`mode=ap`, `sta_supported=yes`), `iw phy0` (`#{ AP } <= 7, #{ managed } <= 1`, max `127` STAs), all trial parameters defaulted off (`address_first=N`, `beamforming=N`, `uapsd=N`, `tx_frames_late=0`, `scan_param_d4=N`, `max_clients=64`), `18` Lua modules, `sw.js` `i29pro-v4.2.17`, `/pro/` over HTTPS OK, `ubus call i29pro` (`getFastStatus`, `getExtendedStatus`, `getMqtt`, `getRadioSurvey`, `getModeStatus`, `getFirmwareUpgrade`) OK |
| Wi-Fi & `dc_diag` | 3 AP interfaces up (`2.4 GHz` ch 11 20 MHz 20 dBm: 13–14 stations + 2nd 2.4 GHz SSID: 1 station; `5 GHz` ch 36 80 MHz 23 dBm: 2–4 stations), `iw survey dump` (`-95 dBm` 2.4 GHz, `-92 dBm` 5 GHz), `dc_diag` (`dp_ready=1`, `stuck=0`, `mgmt full=0 lost=0`, `tx_frames param=2048 told=2048 held=7..34 free=9173..9200 back=0 lost=0`, up to `351,141` TX frames at `up 19 min`) |
| Kernel & system logs | `APP_FATAL=0`, `RECOVERY=0`, `kernel warnings=0`, `kernel faults=0`, `usteer` attached to all 3 AP interfaces (1 benign `S50usteer: Failed to parse message data` line at early boot) |
| T260 rescue & `fw-download` | `/tmp/i29_rescue.state` = `good 165`, no alert; `/www/cgi-bin/fw-download` present and rejects unauthenticated `GET` with `HTTP 405` |
| **E89 (D18) — CLOSED** | First automatic copy: `copy 48` at `2027-01-02 00:19:25 UTC` (`11,499` bytes, slot 1). Changed `webtimeout` (`0 → 3600` via `ubus call i29pro setWebTimeout`) at `00:26:14 UTC`; **`copy 49` saved automatically by `i29prod` at `00:29:24 UTC` (`11,489` bytes, slot 0)**. Restored `webtimeout=0` immediately after verification. Proves `i29prod` runs a second helper cleanly after the first — **D18 is closed live on hardware** |

Not run yet (left for daytime / maintainer): `E50` authenticated *Save the present system* download in `/pro/`, `E45`, `E87`, `E82` (`J1`), *Functions on Trial* (`E99`, `E93`, `E91`, `E86`, `E97`, `E102`), speedtests. Note: `block_24g=0` remained set in `/etc/i29pro_guest_iso.conf` (temporary maintainer setting).

## 68. 2027-01-02: Wi-Fi grey-area trials on `2861973` (`E85`, `E86` part 1, `W23`, `W33`, `F3`, `F4` dry-run)

Zero-cut live trials and read-only overnight telemetry on `2861973` (`T268`), all outputs anonymized on the router (no MACs, BSSIDs, SSIDs, or IPs read or kept). All runtime switches were restored; no file was written to `/overlay/upper/{bin,lib,sbin,usr,www}`.

### Pre-/post-trial `E1` and overnight state (`up 6 h 30 min`)

| | Pre-trial (`1 h 13 min`) | Post-trial (`6 h 30 min`) |
|---|---|---|
| `first_checks.sh` (`E1`) | **`== 0 failure(s)`** | **`== 0 failure(s)`** |
| `APP_FATAL` / `RECOVERY` / warnings / faults | `0` / `0` / `0` / `0` | `0` / `0` / `0` / `0` |
| `MemAvailable` / `Slab` / `SUnreclaim` | `25.6 MB` | `24.8–25.0 MB` / `21,940 kB` / `15,496 kB` |
| Temperatures (`wave600` / `grx500`) | `74 °C` / `81 °C` (`normal`) | `74 °C` / `81–82.8 °C` (`normal`) |
| `cfgbackup` / rescue | `copy 50` / `good 165` | `copy 50` (`2027-01-02 00:39`, `11,484` B, slot 1) / `good 165` |
| `dc_diag` (`tx_frames` / `mgmt`) | `param=2048 told=2048` | `tx=7,046,449`, `dc_rx_read=0`, `held=15 free=9192 back=0 lost=0`, `mgmt waiting=27 most=28 full=0 lost=0 unknown=0` |
| `grx500-datapath` | `right_auto=on` | `rx_csum mode=2 good=4,989,896 bad=0 missed=0 false_alarm=0`, `rx_bad_descriptor=0`, `q35`/`q36` `limit=2048 dropped=0,0,0,0`, `umt_sw` `total=7,047,827` `writes=4,432,765` |
| Connected stations (`phy0-ap0` / `phy0-ap1` / `phy1-ap0`) | `13` / `2` / `3` | `14` / `2` / `3` (`0` disconnects) |

### `E85` (`W24`): `scan_param_d4` `0 → 1 → 0` A/B/A (9×2 scans)

| `scan_param_d4` | `phy0-ap0` (3 scans each, `4–5 s`) | `phy1-ap0` (3 scans each, `9–10 s`) |
|---|---|---|
| `0` (`N`) | `3/3`: `tot=2 self=0 ext=2 ext_probe=2 ext_beacon=0 freqs=2412:1,2442:1` | `3/3`: `tot=1 self=0 ext=1 ext_probe=0 ext_beacon=1 freqs=5500:1` |
| `1` (`Y`) | `3/3`: `tot=2 self=0 ext=2 ext_probe=2 ext_beacon=0 freqs=2412:1,2442:1` | `3/3`: `tot=1 self=0 ext=1 ext_probe=0 ext_beacon=1 freqs=5500:1` |
| `0` (`N`, restored) | `3/3`: `tot=2 self=0 ext=2 ext_probe=2 ext_beacon=0 freqs=2412:1,2442:1` | `3/3`: `tot=1 self=0 ext=1 ext_probe=0 ext_beacon=1 freqs=5500:1` |

- **`scan_param_d4=1` changes nothing** across 18 live scans (`0` remains the default, `POST_SCAN_D4=N`, `APP_FATAL|RECOVERY=0`).
- **Beacons do arrive on passive scans:** `phy1-ap0` consistently received a real beacon on DFS channel `100` (`5500 MHz`, `200 ms` passive dwell, `ext_beacon=1` on `9/9` scans), and `phy0-ap0` consistently received probe responses on `2412` and `2442 MHz` (`ext_probe=2` on `9/9` scans).
- **`F4` (`i29-auto-channel --dry-run`, `I29_AC_SCANS=1 I29_AC_PAUSE=1`):**
  - `radio0: stays on 11 (11: load 0 %, 0 other networks; 1: load 5 %, 0)`
  - `radio1: stays on 36, there is no other block of channels`

### `0059` populated `survey dump` and `W33` noise omission

Right after `E85`, `iw survey dump` listed `12` channels on `phy0-ap0` (`2412–2467 MHz`) and `24` on `phy1-ap0` (`5180–5805 MHz`):

| Band | Channels | `active_ms` | `busy_ms` | `noise` present | `noise` omitted (`W33`) | `noise` range |
|---|---:|---|---|---:|---:|---|
| `phy0-ap0` (2.4 GHz) | `12` | `100` (in use) / `110` | `0..19` (peak `19 ms` on `2442 MHz`) | `5/12` | **`7/12`** (`2417–2447 MHz`) | `-96` to `-73 dBm` |
| `phy1-ap0` (5 GHz) | `24` | `100` (in use) / `110` / `200` (DFS) | `0..2` | `9/24` | **`15/24`** (`5520–5805 MHz`) | `-102` to `-92 dBm` |
| Total | `36` | — | — | `14/36` | **`22/36` (`61 %`)** | — |

In `10` consecutive `[in use]` polls (`1.2 s` apart): `phy0-ap0` (`2462 MHz`) returned `ok=9, miss=1` (`poll#1: MISS`, `-96` to `-62 dBm` with two instantaneous `-62 dBm` spikes, `busy_max=1 ms`); `phy1-ap0` (`5180 MHz`) returned `ok=10, miss=0` (`-100` to `-91 dBm`, `busy_max=0 ms`). Confirms `W33`: `0059`'s `mutex_trylock(&g6b_stats_lock)` drops `noise` under `stats_period=2` / `i29prod` contention. Mitigated in `/pro/` `getRadioSurvey` by caching last valid `freq=noise_dbm` (T272).

### `E86` part 1 (`W25`): `SET_RTS_THRESHOLD` (`0x0478`)

`iw phy phy1 set rts 500` → `RTS threshold: 500` → `off`; same on `phy0`. `RTS_NOT_SET_COUNT=0`, `APP_FATAL|RECOVERY=0`, zero disconnects. (Throughput comparison at 2 m / far away and `/pro/` UI part remain open in `E86`.)

### `W23` (`0057`), `fw_drops` (`0035`), `fw_stats` (`0029`) after `6 h 25 min` (`ms 23073510`)

- Radio rows: `radio0 ch 11 load=0% util=5% noise=-92 dBm` (`time_total=50875 = tx 16499 + self 34376`, `busy=90247`, `ext=0`); `radio1 ch 36 load=0% util=0% noise=-93 dBm` (`time_total=6387 = tx 5327 + self 1060`, `busy=7481`, `ext=0`). Note: `radio0` reports RSSI in slot 0 (`rssi[1]=-128`) and `radio1` reports RSSI in slot 1 (`rssi[0]=-128`).
- Selected clients correlating `fw_stats` `lost`, `fw_drops` `too_old` / `discard`, and `iw station dump` `tx failed`:

| Radio.vap `sid` | Mode / BW | RSSI (dBm) | `fw_stats lost` | `fw_drops too_old` | `fw_drops discard` | `iw tx failed` |
|---|---|---:|---:|---:|---:|---:|
| `0.0 sid 136` | `b` / 20 MHz (`ppdu=0`) | `-68` | `118,573` | `118,542` | `26` | **`58`** |
| `0.0 sid 137` | `b` / 20 MHz (`ppdu=0`) | `-53` | `130,282` | `130,267` | `15` | **`70`** |
| `0.0 sid 138` | `b` / 20 MHz (`ppdu=0`) | `-56` | `130,095` | `130,073` | `21` | **`76`** |
| `0.0 sid 134` | `ht` / 20 MHz | `-68` | `51,331` | `51,599` | `0` | **`15`** |
| `0.0 sid 135` | `vht` / 20 MHz | `-71` | `21,233` | `21,336` | `0` | **`28`** |
| `0.0 sid 140` | `vht` / 20 MHz | `-73` | `29,450` | `29,437` | `136` | **`158`** |
| `0.0 sid 143` | `ht` / 20 MHz (`inact=250.7 s`) | `-95` | `1,614` | `1,637` | `3` | **`1`** |
| `1.0 sid 2` | `he` / 80 MHz | `-87` | `46,290` | `46,292` | `231` | **`245`** |
| `0.0 sid 128/132/133/139`, `1.0 sid 1/4` | `ht`/`vht`/`he` | `-30` to `-70` | `0..24` | `0..25` | `0` | **`0`** |

- **`0057` (`W23`) works on real hardware:** deeply sleeping 802.11b / IoT / weak clients accumulate up to `~130k` `too_old` drops in `6.4 h` (`~5.6` frames/s of LAN broadcast/mcast duplicated per station by `0012` `dc_mcast_to_ucast=Y` with `dc_mcast_copies=0` aging out while sleeping at `dtim_period=3`), yet `0057` keeps `iw station dump` `tx failed` at `0..245`, tracking real `discard` counts rather than aged-out queues.

### `F3` (`i29prod getStory`)

Verified live on `2861973` for an active 5 GHz client (`known: true`, `join` event on `5 GHz` at `-59 dBm`, 2 day buckets: `20270102` `23,290 s`, `signal_avg -62 dBm`, `signal_min -67 dBm`; `20270101` `5 s`, `joins: 1`, `drops: 0`).

## 69. 2027-01-02: Daytime trials on `2861973` (`E123`, `E121` single i29, `E120`, `E95`)

Executed with the maintainer's approval on `2861973` (`T268`), all outputs sanitized (no real IPs, pairing codes, tokens, or communities committed). All temporary trial flags (`fleet`, `snmp`) and test configs were removed/restored afterwards.

| Trial | Result | Exact measurements / notes |
|---|---|---|
| **`E123` (`apk` packages)** | **PASS** (userland) | `apk update`: `OK: 8963 distinct packages available` (`25.12.6`). `apk add htop`: installed `terminfo`, `libncurses6`, `htop 3.5.3` (`121 → 124` packages, `/overlay` `4,604 → 4,180 KB` free). `apk del htop`: purged all 3 (`124 → 121`, `/overlay` `4,516 KB` free, `/usr/bin/htop` confirmed removed). `APP_FATAL|RECOVERY=0`. Note: `apk` leaves updated db files in `/overlay/upper/lib/apk/db/*`, which triggered a false `FAIL` in `first_checks.sh` (fixed in T273) |
| **`E121` (`fleet`, 1 i29)** | **PASS** (single i29) | Opened `fleet` trial (`caps.fleet=true`). `manageFleetPeers code`: 158-char pairing code. Truncated code via `add_code`: refused (`"This is not a whole pairing code: copy it again"`). Valid code via `add_code`: `ok: true`; `pollFleetPeers`: **`online: true`**, `cpu_pct: 19.8`, `clients: 17`, `temp_c: 75`, `ch24: "11"`, `ch5: "36"`. After rotating `/etc/i29pro_metrics.token`: **`online: false, token_refused`**. Cleaned up peer list, token, and `i29pro_trials.conf`. (Second-i29 offline test remains open for A61) |
| **`E120` (SNMP `mini-snmpd`)** | **PASS** | `setSnmpConfig` enabled `mini-snmpd` (`VmRSS: 1,052 kB`, `PRE_PID=none → RUNNING_PID=22125`). From the Mac: `snmpget` returned `sysName.0 = i29` and `sysUpTimeInstance`; `snmpwalk` listed `ifDescr.1..7` (`br-lan`, `lan0`, `lan1`, `phy0-ap0`, `phy1-ap0`, `phy0-ap1`, `phy1-ap1`) and `ifInOctets`; wrong community rejected with **`Reason: noAccess`**. Disabled and restored (`RESTORED_PID=none`, `RESTORED_UCI=0`). (Guest-blocked SNMP check not run) |
| **`E95` (*Connection Watch*)** | **PASS** | `setUplinkWatchdog` (`wifi_off`, `192.0.2.1`, `interval_s=60`, `fails_before_action=2`) **refused** unanswered IP (`"No answer from these addresses now: nothing was changed"`). Added `192.0.2.1/32` on `lo` → `/tmp/i29_uplink.seen` created. Removed `192.0.2.1/32` → `08:58:03 WARNING: Uplink: no answer from 192.0.2.1`, `ALERT_FILE=Wi-Fi off, no answer from 192.0.2.1` (`IFACE_COUNT_OFF=2` without active SSIDs). Restored `192.0.2.1/32` → `09:00:02 Uplink back: 192.0.2.1 answers`, **`SSID_COUNT_BACK=3`** (`phy0-ap0: 14`, `phy1-ap0: 2`, `APP_FATAL|RECOVERY=0`). Part 2 (`reboot`): after switching action (`setUplinkWatchdog` clears `/tmp/i29_uplink.seen` so we waited `50 s` for a fresh ping before removing `192.0.2.1/32` at `09:02:04`), the i29 rebooted **once** (`UPLINK_REBOOTS=1`, `09:07:03 WARNING: Uplink: no answer from 192.0.2.1`, `up 3 min` at `09:07:50`, **`i29-confirm: boot confirmed`** / `0 attempt(s) not confirmed` at `09:08:11`, `MemAvailable 28.2 MB`, `13 + 3` clients, `0` kernel warnings/faults/`APP_FATAL`). Restored default `enabled=0, ip1=192.168.1.1, action=alert, fails_before_action=3` and deleted `/etc/i29_uplink_reboots` |

Note on `LAN0`-only wired tests (`lan1` unplugged): `E51`, `E68`, `E78`, and `E15` require two wired endpoints (`lan1 ↔ lan0`) to exercise bridge forwarding/shortcut. `E101` (`address_first`) can be run via `LAN0 ↔ Wi-Fi` if `iperf3` is present on a Wi-Fi client and `proxmox`.

## 70. 2027-01-02: Hot feature trials on `2861973` (`E99`, `E93`, `E92`, `dc_mcast_copies`, `E91`, `E97`, `E102`)

Executed with the maintainer's approval on `2861973` (`T268`), zero `APP_FATAL|RECOVERY`, zero kernel warnings/faults, all outputs sanitized (no real MACs, SSIDs, IPs, or keys committed).

| Trial | Result | Exact measurements / notes |
|---|---|---|
| **`E99` (`CSA`, `0075`)** | **PASS** | **2.4 GHz (`11 → 6 → 11`):** **`14/14` clients kept** with zero disconnects (`connected time` sum `16,410 s → 16,606 s → 16,802 s`, exact `+196 s` per step; `phy0-ap0` and `phy0-ap1` `AP-CSA-FINISHED freq=2437` / `2462`). **5 GHz (`36 → 44 → 36`):** **`2/2` clients kept** (`2,555 s → 2,637 s → 2,665 s`; `phy1-ap0` `AP-CSA-FINISHED freq=5220`). `APP_FATAL|RECOVERY=0` |
| **`E93` (`7+4` SSIDs)** | **PASS** (`7/7` + `7/7`) | Added `24g:2..6` and `5g:2..3` (`ADDED_OK=7/7`, **`PEAK_SSID_COUNT=10`**), `MemAvailable 30,320 → 28,616 kB` (`~1.7 MB` cost), `14 + 2` clients kept, `PEAK_AF=0`. Removed all 7 cleanly (`REMOVED_OK=7/7`, `POST_SSID_COUNT=3`, `POST_MEM=28,184 kB`, `POST_AF=0`) |
| **`E92` (`max_clients=127`)** | **PASS** (sysfs) | `64 → 127 → 64` without cut (`Maximum associated stations in AP mode: 127` on both bands, `MemAvailable 29,100 → 29,012 kB`, `14 + 2` clients intact) |
| **`dc_mcast_copies=60` A/B** | **WIN** (`-17%` to `-24%`) | `fw_drops` `too_old` delta over `15 s`: `0` → **`+349`** (`23.3/s`), `60` → **`+264`** (`17.6/s`, **`-24.4 %`**), `0` → **`+318`** (`21.2/s`, **`-17.0 %`** vs after). Restored to `0` |
| **`E91` (network modes `0071`)** | **PASS** (`bgnax`, `bg`) | `bgnax`: `Radio 0 VAP 0/1: Wi-Fi 4 yes, 5 no, 6 yes, 802.11b yes` (`12 + 3` clients). `bg`: `Radio 0 VAP 0/1: Wi-Fi 4 no, 5 no, 6 no, 802.11b yes` (`12 + 3` clients). Restored `radio0` to `HE20` (`gnax`; driver logs the `Wi-Fi 4` line only when leaving default `gnax`). `POST_AF=0` |
| **`E97` (`uapsd=1`, `0074`)** | **PASS** (active) | Enabled in `/etc/modules.d/60-wave600-wifi` (`1` reboot): `PARAM_UAPSD=Y`, `UAPSD_PHY_COUNT=2`, `uapsd_advertisement_enabled=1` on `phy0` (×2) and `phy1` |
| **`E102` (`beamforming=1`, `0077`)** | **PASS** (active) | Enabled alongside `uapsd=1` in the same reboot: `PARAM_BF=Y`, `SU_BEAMFORMER_PHY1=2` (Wi-Fi 5 & 6), `Radio 0 BF_MODE (0x046C): mode=4`, **`Radio 1 BF_MODE (0x046C): mode=0`** (explicit beamforming active on 5 GHz). `i29-confirm: boot confirmed` (`0 attempt(s)`), `MemAvailable 29.3 MB`, `wave600 73 °C`, `grx500 81 °C`, `13 + 2` clients, `APP_FATAL|RECOVERY=0` |

Note: `uapsd=1` and `beamforming=1` were left enabled in `/etc/modules.d/60-wave600-wifi` for daily range/battery observation (backup kept at `/tmp/60-wave600-wifi.bak`). Remaining user/phone checks: far-away speed comparison for `beamforming=1` (`E102`), `E86` RTS throughput + `/pro/` UI, `E50` (`D19`), `E88` (`T257` with `J1`), and grouped `v6.0.0` kernel batch (`platform.sh` anti-duplicate `/overlay/upper/lib/firmware/`, `wave600/0059` `last_noise`, `0x445` `SET_AGG_RATE_LIMIT`, and AX50 `alpha-10` PAE MAC index `0`).

## 71. 2027-01-02: `E66` DFS `HE160` (`ch 52`), `cbm_jumbo_pool` & `shortcut=1` on `2861973`

Executed live on `2861973` (`T268`), zero `APP_FATAL|RECOVERY`, all outputs sanitized.

| Check | Result | Exact measurements / notes |
|---|---|---|
| **`E66` (`ch 52`, `HE160`, `FR`)** | **PASS** (60 s CAC) | `DFS-CAC-START freq=5260 chan=52 sec_chan=1, width=2, seg0=50, seg1=0, cac_time=60s`; `Radio 1 start_radar_detection: ch 52 (low 36, idx 4, width 3, cac 60000 ms)`; `TPC configured v3-regd-FR (code 0x32, loop closed): 11b=0, OFDM 20/40/80/160=[160 160 160 160] (1/8 dBm)` (`20.0 dBm` legal cap); `DFS-CAC-COMPLETED success=1 freq=5260 ht_enabled=0 chan_offset=0 chan_width=5 cf1=5250 cf2=0 radar_detected=0`; `channel 52 (5260 MHz), width: 160 MHz, center1: 5250 MHz`; `AP-ENABLED`, `1` STA reconnected (`-82 dBm`, `288.2 MBit/s 80MHz HE-MCS 5 HE-NSS 1`), `APP_FATAL|RECOVERY=0`. Restored `radio1` cleanly to `ch 36` `HE80` |
| **`cbm_jumbo_pool` (`0005`)** | **ALREADY DONE** | `research/kernel-6.12/grx500_tenda_i29.dts` already sets `0x00100000` (1 MiB, `T202`); live `free_jumbo=127` before and after burst (`0` frames used) |
| **`shortcut=1` (`0022`)** | **OK** (toggle) | `mode=0 -> 1 (ways=20) -> 0 (ways=19)`, `APP_FATAL|RECOVERY=0`. Full cable-to-cable VLAN throughput trial (`E68`) requires two wired endpoints |
| **Grouped `v6.0.0` batch (`feat/v6-kernel-batch`)** | **FLASHED & LIVE** | Merged in `c5c6ae54` (`#275` + `#276`), CI run `53321234304` **41/41 PASS**, Wi-Fi mock `53321234346` **84/84 PASS**. See §72 below |

## 72. 2027-01-02: First flash & live tests of completed V6 image (`c5c6ae54`, 9 Wi-Fi files in SquashFS)

Completed with `tools/i29_wifi_fw.py image` (`7,209,257 B`, SHA-256 `44897253a96ad8aa726011659644ba09f8657c92c1cbb148b7f8ba5d7c018632`, `i29_wifi_firmware="V1.0.0.8"`). Flashed via `sysupgrade -v` from `2861973`; rebooted cleanly and confirmed by the boot guard (`next boot: main system, 0 attempt(s) not confirmed`). Zero `APP_FATAL|RECOVERY`.

| Check | Result | Exact live reading |
|---|---|---|
| **Boot guard & health** | **PASS** | `up 3 min`, `0 attempt(s) not confirmed`, **`FATAL_BEFORE=0 -> FATAL_AFTER=0`**, `MemAvailable 30,048–30,520 kB`, `hwmon0 73.0 °C` (WAV600), `hwmon1 80.4 °C` (GRX350) |
| **9 Wi-Fi files in SquashFS (`ROM`)** | **PASS** | **`ROM_FW_COUNT=9`** in `/rom/lib/firmware/`, **`OVERLAY_FW_COUNT=1`** (`cal_wlan0.bin` only — `platform.sh` skipped duplicates automatically), **`OVERLAY_PRO_COUNT=0`**, `/overlay` **`308 KB used / 4,748 KB free (6 %)`** |
| **`/pro/` UI `v4.2.20` (`#275`)** | **PASS** | `SW_ROM=SW_LIVE=i29pro-v4.2.20`, HTTPS `127.0.0.1/pro/sw.js` served cleanly |
| **`0079` (`W33` survey noise cache)** | **PASS (`100 %`)** | After real `iw scan`: **`2.4 GHz: 12/12 with_noise`**, **`5 GHz: 24/24 with_noise`** (was `6/12` and `9/24` on `2861973`) |
| **`0082` (`interferers` sysfs)** | **PASS** | Live `0x332a` counters incrementing: `radio=0 count=4 -> 54 (last_vap=7)`, `radio=1 count=19 -> 75 (last_vap=7)` |
| **New params exposed (`0080`–`0084`)** | **PASS (live ACK)** | All params visible. Live test on `radio1` (`wifi down/up`): **`0080` `Radio 1 AGG_RATE_LIMIT (0x0445): mode=0 rate=120`** (`status=0`, `FATAL=0`) and **`0081` `Radio 1 MU_OPERATION (0x044E): enabled`** (`status=0`, `FATAL=0`, `4` STAs back). Restored to `0` |
| **`i29-net-tune` defaults** | **PASS** | Applied automatically at boot: `rx_csum=2 rx_prefetch=Y tx_short_sync=Y copy_prepare=2 right_auto='lan0 lan1' stats_period=2 dc_mcast_copies=60 address_first=Y max_clients=64 umt_adaptive=Y irq47_aff=2 q35=2048 q36=2048` |
| **TMU queues & RAM pools** | **PASS** | `free_jumbo=127`, `q20=32`, `q28=1024`, `q35=2048`, `q36=2048`, **`dropped=0,0,0,0` on all 4 queues**; `13 + 4 = 17` clients connected |
| **`/etc/modules.conf` upgrade note** | **FINDING** | `sysupgrade` preserved the old `2861973` `/etc/modules.conf` (`options wave600_wifi tx_frames=2048` only); `uapsd=1 beamforming=1` restored in `/etc/modules.d/60-wave600-wifi` |
| **`datapath/0033` (`shapers` sysfs)** | **FIXED** | `echo "255 off" > shapers` timed out because `readl_poll_timeout_atomic` byte-swaps on big-endian MIPS (`status & 0x00040000` was always `0`). Fixed to `read_poll_timeout_atomic(__raw_readl, ..., false, ...)` matching `grx500_tmu_prepare_token_buckets()` |

## 73. 2027-01-02: OnePlus 15 `HE80` vs `HE160` (`ch 52` DFS) live speedtests (`c5c6ae54`)

Tested at 2 m on OnePlus 15 (server Turin), `FATAL=0`, `0` drops on `q20`/`q28`/`q35`/`q36`.

| Mode | Runs (Down / Up Mb/s, Ping) | Notes |
|---|---|---|
| **`HE80` (`ch 36`, `23 dBm`)** | `314.7 / 405.2 (19 ms)`, `356.9 / 472.0 (20 ms)`, `372.8 / 293.0 (20 ms)` | Mean **`348.1 / 390.1 Mb/s`**, `interferers` `radio=1: 285` |
| **`HE160` (`ch 52` DFS, `20 dBm`)** | `33.3 / 115.1 (12 ms)`, `32.7 / 80.4 (19 ms)` (2.4 GHz fallback after CAC), then **`249.8 / 624.0 (19 ms)`**, **`328.7 / 483.8 (20 ms)`** | **Record `624.0 Mb/s` upload** (`648.5 Mb/s` `160 MHz` NSS1 PHY); `0082` `interferers` rose `285 -> 1,948` (`+1,663`) + `16,961` retries on `ch 52 @ 160 MHz`. Restored `radio1` to `ch 36` `HE80` (`23 dBm`) |
