# Hardware map — Tenda i29 V1.0 (2026-12-14)

Consolidated from: the live device tree (`/sys/firmware/fdt`, decompiled; kept outside Git), a
read-only sysfs/proc inventory ([`DEVICE_INVENTORY_2026-12-14.md`](DEVICE_INVENTORY_2026-12-14.md)),
the U-Boot analysis ([`UBOOT_RECOVERY_G2.md`](UBOOT_RECOVERY_G2.md)), the FCC filing of the OEM twin
**IP-COM PRO6LR** (FCC ID `2ABZM-PRO6LR`; the i29 is FCC `V7TI29`, a change-in-identification
rebadge — photos in [`../i29-pcb-photos/`](../i29-pcb-photos/)) and Tenda's datasheet. RAM and
kernel-side items overlap the control-surface probe of PR #7 (`CONTROL_SURFACE_MAP.md`).

## Block diagram

```
                     +------------------------------ GRX350 SoC (BGA, marking S0403N02 / SLMQ3) ---------------------------+
 SPI NOR 16 MiB  <---| SPI @25 MHz                         MIPS interAptiv 2 cores x 2 threads @1 GHz                    |
 DDR (>=224 MiB) <---| DDR @666 MHz                          VPE0-2: Linux 4.9.206   VPE3: MPE firmware (PPA offload)    |
 UART ttyLTQ0    <---| 0x16600000, 115200 8N1 (J4 pads)     EIP97 crypto, 2 x USB (unused), watchdog (30 s, Linux)       |
                     |                                                                                                    |
 PoE socket  <-------| GSWIP-L port 5 / PHY 5  (eth0_4)  <- only port U-Boot brings up (network recovery path)            |
 (802.3at in)        | GSWIP-L PHY 2,3,4: present, not wired;  F24S switch: disabled                                      |
 Uplink socket <-----| GSWIP-R port 1 (eth1, WAN path)    <- dead under U-Boot                                             |
                     |                                                                                                    |
                     | PCIe RC0 (reset gpio-459) ---- lane A ----+                                                        |
                     | PCIe RC1 (reset gpio-477) ---- lane B ----+--> Intel WAVE600 dual-band (WAV654-class), 8086:09d0   |
                     |                                                  2x2 2.4 GHz + 2x2 5 GHz, ThreadX on ARC cores     |
 gpio-450 reset btn, gpio-451 green LED, gpio-452 red LED (all active low)                                                |
                     +----------------------------------------------------------------------------------------------------+
 Antennas: 2 x 2.4 GHz + 2 x 5 GHz internal, U.FL, 4 dBi each (datasheet)
```

## Components

| Block | Finding | Source | Confidence |
|---|---|---|---|
| SoC | Intel/Lantiq **GRX350**, BGA (ball rows A–AC visible), marking `S0403N02` / `SLMQ3`; DT model `EASY350 ANYWAN (GRX350)` | photos 3–4, DT | high |
| CPU | 2 cores × 2 threads; 3 VPEs for Linux, VPE3 runs the MPE (PPA) firmware `mpe_fw_be.img` | `/proc/cpuinfo`, DT | high |
| RAM | DT declares 480 MiB @512 MiB (reference-board leftover); U-Boot hard-codes 224 MiB (`initdram` → `0x0e000000`, env `mem=224M`); kernel gets `mem=128M@512M` (~119 MB visible incl. 32 MiB CMA). Physical size **≥ 224 MiB, probably 256 MiB** | DT, U-Boot, cmdline | medium |
| Flash | 16 MiB SPI NOR, 64 KiB erase, 25 MHz; part number unknown (boot log needed). DT NAND partitions are unused leftovers | sysfs, DT | high / unknown part |
| Wi-Fi | **One** dual-band WAVE600 chip (WAV654 class: concurrent 2+2 2.4/5 GHz, PCIe Gen2/3 x1/x2, MRQFN 15×16 mm). Both `phy0` (2.4) and `phy1` (5) hang off `0000:01:00.0`; `0001:01:00.0` (same ID) is its second link with no netdev | sysfs, Intel product brief | high |
| Wi-Fi FW | `FW_WLAN6.1.1.72_CAE_20201204`, gen6b "B", ThreadX on ARC; driver `mtlk` 6.1.0 | `/lib/firmware`, strings | high |
| Ethernet PHYs | internal GPHYs, ID `0xd565a409`, firmware `ltq_fw_PHY11G_IP_xRx5xx_A21.bin` (also loaded by U-Boot) | sysfs, DT | high |
| Ports | 2 × GbE: uplink (R switch port 1, `eth1`) and PoE-in (L switch port 5, `eth0_4`); PoE 802.3at, 15.74 W max | DT, datasheet | high |
| GPIO | reset `gpio-450`; LEDs green `gpio-451`, red `gpio-452` (U-Boot: blinking = upgrade OK, solid = failed); 24 SSO outputs mostly named after reference-board functions (DECT/LTE/VoIP), few wired | DT | high (button/LEDs) |
| RF power (FCC, PRO6LR) | 2.4 GHz 0.675 W peak conducted; 5.18–5.24 GHz 0.455 W; 5.745–5.825 GHz 0.649 W | FCC grant 2021-08-11 | high |

## Calibration (the "missing" `cal_wlan2.bin`)

The `calibration` MTD holds only **688 bytes**: a nested archive whose only member is
`cal_wlan0.bin` (2048 bytes). `cal_wlan2.bin` never existed on this unit — a factory choice, not
damage. The 5 GHz radio probably uses on-chip (OTP) or driver-default calibration. Matters for any
`iwlwav` port (M7): the open driver must be able to run without a 5 GHz calibration file.

## Open questions

1. Exact DDR size and chip (marking under the shield, or memory-controller registers — not read).
2. SPI NOR part number (capture `dmesg` right after a boot).
3. Where the 5 GHz calibration comes from (OTP vs driver default).
4. Which SSO outputs are actually wired.
