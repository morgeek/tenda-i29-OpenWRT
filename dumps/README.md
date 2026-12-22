# dumps/: read-only analysis dumps (maintainer decision, 2026-12-14)

**Exception to AGENTS.md rule 1, decided by the maintainer on 2026-12-14.** These files come from the maintainer's own Tenda i29 V1.0. Every one of them was read with `cat /dev/mtdN` or `cat /sys/firmware/fdt`; nothing was ever written to the device.
They contain **Tenda/Intel proprietary binaries** (the U-Boot image also embeds the Intel GPHY firmware). They are published here by the owner's decision, for analysis only.

> ⚠️ **Never write these files back to a device** (`mtd write`, `sf write`, `sysupgrade`, `dd`…). The originals stay with the maintainer.

## 2026-12-14/
| File | Content |
|---|---|
| `mtd1.bin` (512 KiB) | `uboot` partition, unmodified: first stage U-Boot 2010.06-LANTIQ at 0x0, uImage "u-boot image" (LZMA) at 0x6000, "GPHY Firmware" at 0x26000. |
| `mtd2.bin`, `mtd3.bin` | **Not published** (maintainer decision, 2026-12-22): the U-Boot environments hold data of one router (MAC address, serial number, PIN). Their layout and the generic variables are in `docs/raw/2026-12-14/T21_findings.md` §2; `tools/emu_uboot_recovery.py` builds a synthetic one. |
| `uboot_main.bin` | U-Boot 2016.07-INTEL-v-3.1.177, LZMA-decompressed from mtd1 at 0x6040; link/load address 0xa0400000. |
| `syms.json` | name → [addr, size, st_info], taken from the image's .dynsym (592 symbols). |
| `uboot_full.dis` | Full annotated disassembly (capstone, MIPS32 BE, PIC/GOT resolved, strings and symbols in comments), 503 functions. |
| `i29.dtb` | Live device tree (`/sys/firmware/fdt`). Its decompiled text is docs/raw/2026-12-14/i29.dts. |
| `SHA256SUMS` | Hashes of the committed files, plus the hashes of the original mtd2 and mtd3, which are not published. |

Analysis: docs/UBOOT_RECOVERY_G2.md, docs/raw/2026-12-14/T21_findings.md. Tools: tools/emu_uboot.py (`python3 tools/emu_uboot.py dumps/2026-12-14/uboot_main.bin dumps/2026-12-14/syms.json`).
