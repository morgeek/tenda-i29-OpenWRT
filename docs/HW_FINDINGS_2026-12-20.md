# Read-only hardware findings, 2026-12-20 (Tenda i29 V1.0)

Captured read-only on the live stock-kernel router (`4.9.206`, Intel UGW `19.07.1`) and offline from the local backup (`mtd5.bin`, `cal_wlan0.bin`). Zero writes were made to the router; no vendor binary, MAC address, serial number, or raw calibration byte is stored in Git.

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
