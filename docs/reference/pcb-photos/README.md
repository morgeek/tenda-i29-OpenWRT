# PCB Photos — Tenda i29 V1.0

Source: FCC filing **`2ABZM-PRO6LR`** (IP-COM PRO6LR), *Internal Photos* exhibit (original OEM hardware; Tenda i29 V1.0 / FCC `V7TI29` is a *Change in Identification* rebadge).

| File | Description |
|---|---|
| `2_i29_component_side.jpg` | Top component overview (shielded SoC on left, shielded Wi-Fi 6 + RF front-end on right, unpopulated footprints) |
| `4_i29_soc_marking_S0403N02_SLMQ3.jpg` | SoC close-up — marking `S0403N02` / `SLMQ3` = Intel/Lantiq **GRX350 (EASY350 ANYWAN)** |
| `3_i29_soc_on_board.jpg` | SoC placement context on the PCB |
| `1_i29_antenna_side.jpg` | Antenna side annotated: 2×2.4 GHz + 2×5 GHz (U.FL connectors) |
| `6_i29_candidate_header_J4.jpg` | Area near `J4`, first taken for the UART. The UART pads are at `J1` ([pinout](../../history/UART_AND_PORTS_2026-12-16.md#1-serial-port-j1)), not in this photo (`ttyLTQ0`, 115200 8N1, 3.3 V) |
| `5_i29_xtal_designators.jpg` | ~40 MHz crystal & silkscreen R/C reference designators |

> Screen-resolution captures from public FCC exhibits. The `J1` UART pads are not silkscreen-labeled: the verified pinout (by position, console working since 2026-12-20) is in [`HW_FINDINGS_2026-12-20.md`](../HW_FINDINGS_2026-12-20.md#15-verified-uart-j1-pinout--b1-u-boot-register-diff). Never connect the 3.3 V pad (the square one).

## The maintainer's own board (2026-12-16)

Full resolution (3072 × 4096), taken by the maintainer during the UART session of 2026-12-16
([`UART_AND_PORTS_2026-12-16.md`](../../history/UART_AND_PORTS_2026-12-16.md)). Metadata removed (no EXIF, no location).

| File | Description |
|---|---|
| `i29_front_uart_j1.jpg` | Annotated front PCB (`10049638 V1.0`) with the **`J1` UART header** highlighted in red (EXIF stripped, 1600 px) |
| `owner-2026-12-16/i29_top_side_shields_rj45.jpg` | Main board `10049638 V1.0` with its shields on, antenna board `10044380 V1.3` (ANT-5G1, ANT-2.4G1, ANT-5G2, ANT-2.4G2) beside it. The two RJ45 sockets with their transformers (`D20601G`, `JXD 2237M`), the `SYSTEM`/`LAN` LEDs in the window of the shield, the power stage, and the 4 pads of `J1` (UART) near the bottom left of the shield |
| `owner-2026-12-16/i29_bottom_side_rf_shield.jpg` | Other side of the main board: heat spreader, the opened RF shield outline (`S1`) and the back of the antenna board |

The SPI flash chip is not visible on either photo (under a shield): its marking is still to be read at the bench.

