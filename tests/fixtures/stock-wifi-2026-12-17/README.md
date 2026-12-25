# Tenda's Wi-Fi at work, i29, 2026-12-17

Read on the router, masked on the Mac. Explained in [`docs/history/STOCK_WIFI_REFERENCE_2026-12-17.md`](../../../docs/history/STOCK_WIFI_REFERENCE_2026-12-17.md).

| File | Source |
|---|---|
| `dmesg-boot.txt` | `dmesg`, two minutes after a start. The client-tracking lines (`td_multiap_steer`) and the repeated `Lite0 xmit` lines are removed |
| `pci.txt` | `/sys/bus/pci/devices/*`, with the 4 KiB configuration space |
| `interrupts.txt` | `/proc/interrupts`, twice, 60 s apart |
| `iomem.txt`, `modules.txt` | `/proc/iomem`; `lsmod` and module parameters |
| `clk-gpio-pinmux.txt` | debugfs: `clk_summary`, `gpio`, `pinmux-pins` |
| `proc-mtlk.txt` | `/proc/net/mtlk`: version, channel, calibration, limits, statistics |
| `firmware-files.txt` | Names, sizes and SHA-256 of the Wi-Fi firmware files |

Each MAC address is replaced by a fixed `02:00:00:00:00:NN`. Raw files stay on the maintainer's Mac.
