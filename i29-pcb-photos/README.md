# PCB Photos — Tenda i29 V1.0

Source: FCC filing **`2ABZM-PRO6LR`** (IP-COM PRO6LR), *Internal Photos* exhibit (original OEM hardware; Tenda i29 V1.0 / FCC `V7TI29` is a *Change in Identification* rebadge).

| File | Description |
|---|---|
| `2_i29_component_side.jpg` | Top component overview (shielded SoC on left, shielded Wi-Fi 6 + RF front-end on right, unpopulated footprints) |
| `4_i29_soc_marking_S0403N02_SLMQ3.jpg` | SoC close-up — marking `S0403N02` / `SLMQ3` = Intel/Lantiq **GRX350 (EASY350 ANYWAN)** |
| `3_i29_soc_on_board.jpg` | SoC placement context on the PCB |
| `1_i29_antenna_side.jpg` | Antenna side annotated: 2×2.4 GHz + 2×5 GHz (U.FL connectors) |
| `6_i29_candidate_header_J4.jpg` | Area near `J4`, first taken for the UART. The UART pads are at `J1` ([pinout](../docs/UART_AND_PORTS_2026-12-16.md#1-serial-port-j1)), not in this photo (`ttyLTQ0`, 115200 8N1, 3.3 V) |
| `5_i29_xtal_designators.jpg` | ~40 MHz crystal & silkscreen R/C reference designators |

> Screen-resolution captures from public FCC exhibits. Exact UART TX/RX pinout is not silkscreen-labeled and must be probed with a multimeter before connecting a 3.3 V USB-TTL adapter (never connect VCC).
