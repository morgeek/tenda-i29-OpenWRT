# Tenda's Wi-Fi when it works: reference of 2026-12-17 (T38)

> **Archived on 2026-12-25.** Nothing here is a task or a state.

> **Scope (2026-12-22):** read on Tenda's 4.9 system, whose development stopped on 2026-12-21. **Still in use:** it is the reference to compare the 6.12 Wi-Fi with.

Taken on the i29 running Tenda's system (Linux 4.9.206, driver 6.1.0), about two minutes after a normal start, both bands up with 18 clients. **Only reading.**
Use it on the day the 6.12 driver does not start: find the last step of the table in §1 that our log reaches, then compare.

Files: [`tests/fixtures/stock-wifi-2026-12-17/`](../../tests/fixtures/stock-wifi-2026-12-17). MAC addresses, network names and the card's serial number are masked.

## 1. The start, step by step

Kernel time in seconds, from [`dmesg-boot.txt`](../../tests/fixtures/stock-wifi-2026-12-17/dmesg-boot.txt).

| Time | Step | Line to look for |
|---:|---|---|
| 1.52 | The two PCIe PHYs | `PCIe slim phy[0] init success!`, then `[1]` |
| 2.03 | First link (`18900000`, domain 0) | `Root Complex Port 0 Init Done` |
| 2.50 | Second link (`18400000`, domain 1) | `Root Complex Port 1 Init Done` |
| 13.09 | Driver finds the chip on domain 0 | `ChipVersion:A1 ChipID is:0x0910 address is:0xf8220060`, `DUAL PCI mode is detected` |
| 13.09 | Calibration file read | `cal_file_type Operational, device_id 0x0910`, bands 2.4 and 5.2 |
| 13.13 | `PSD.bin` read | `version 133`, card type `0x61`, revision `0x45`; antennas `0x05` for 2.4 GHz, `0x0A` for 5 GHz |
| 13.14 | Interrupts | `using legacy interrupt mode` |
| 13.14 to 13.30 | Reset of the MAC, then LMAC0, LMAC1, UMAC, about 40 ms each | `FW CPU reset is done` |
| 13.33 to 13.90 | Firmware copied: `ap_ram`, `tx_sender`, `host_interface_gen6b_dc_mode0`, `rx_handler` | `Request Firmware (...)` |
| 13.90 to 13.98 | LMAC0, LMAC1, then UMAC released, about 40 ms apart | `Release UMAC` |
| **14.05** | **The firmware answers**, at most 40 ms after the wait begins (limit 5 s) | `Wait for CHI Magic`, then `CHI: sFifoQ: is=0x64b0` |
| 14.05 | `wlan0` and `wlan2` created | `Registering mac80211 HW` |
| 14.07 to 14.11 | `ProgModel` files sent, first calibration of both radios | `Pre-calibration for RadioID 1 succeeded` |
| 14.11 to 16.15 | Full calibration: 0.8 s for 2.4 GHz, 1.3 s for 5 GHz | `Calibration for RadioID 1 succeeded` |
| 16.15 | Second link opened as a helper of the first | `ChipVersion:UNKNOWN ChipID is:0x0000`, `PCI AUX Initialization finished`: **normal** |
| 39.2 / 39.5 | 2.4 GHz access point, channel 11 | `wlan0.1: start_ap` |
| 40.9 / 41.1 | 5 GHz access point, channel 36, after a scan | `wlan2.1: start_ap` |

`RFIC calibration data missing` is also normal here.

## 2. PCIe

Decoded from the configuration space ([`pci.txt`](../../tests/fixtures/stock-wifi-2026-12-17/pci.txt)). **Both links are identical.** `lspci` is BusyBox's and shows only the identifiers.

| Item | Root port | Wi-Fi chip |
|---|---|---|
| Vendor and device | `1bef:0030` | `8086:09d0` |
| **Link in use** | **5 GT/s, 1 lane** | **5 GT/s, 1 lane** |
| Link possible | 5 GT/s, 1 lane | 8 GT/s, 2 lanes |
| Power saving (ASPM) | off | off |
| Maximum payload, maximum read | 256, 256 bytes | 256, 256 bytes |
| MSI | off | off |
| Command register | `0x0007` | `0x0006` (memory and bus master) |
| Recorded errors (AER) | none | none |

| Address | Domain 0 | Domain 1 |
|---|---|---|
| Wi-Fi chip, BAR 0, 32 MiB | `0xb8000000` | `0xb4000000` |
| Root port registers, as in the device tree | `18900000` | `18400000` |

## 3. Interrupts, clocks, resets

- **One interrupt for both radios**: `mtlk`, GIC 143, on CPU 0. 2,120 interrupts in 60 s. `pcie_ir0` (GIC 159) and `pcie_ir1` (GIC 56) stay at 0.
- The chip identifier is `0x0910` in the driver's registers and the calibration file, but `0x09d0` in the PCI configuration. Match the driver on the second.
- **Resets:** GPIO 11 and 29 of the device tree (`reset-gpios`, active low) are Linux GPIO 459 and 477. Both are outputs at 1, so released.
- **Clocks:** `gate_pcie0` and `gate_pcie1` are on, `gate_pcie2` is off. `pcieclk` shows 100 MHz with no user. The stock command line has `clk_ignore_unused`: **a clock that 6.12 switches off as unused would be a difference**.

## 4. Driver

- Firmware `FW_WLAN6.1.1.72_CAE_20201204`, no firmware restart recorded.
- `/sys/module` shows no parameter for `mtlk`, and one for `mtlkroot`, `mtlk_genl_family_id`. The parameters that the file `mtlk.ko` declares are in the [hardware log §14](../reference/HW_FINDINGS_2026-12-20.md).
- Mode `WAVE_HW_RADIO_BAND_CFG_DB_2x2`: two antennas per band, 8 networks per radio. The base interface is network 7 of each radio.
- Firmware file names, sizes and SHA-256: [`firmware-files.txt`](../../tests/fixtures/stock-wifi-2026-12-17/firmware-files.txt). The files themselves are Tenda's and stay out of Git.

## 5. Not taken

- The content of the messages between driver and firmware: the stock driver does not log it. Only the names of some requests are in the log.
- `fw_dump`, `hw_reg_dump`, `trace_buffer`, the `regmap` folder and `reset/rst_cause`: reading them could touch registers.
- One start only. The times will move a little from one start to the next.
