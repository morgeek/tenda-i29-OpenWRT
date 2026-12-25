# dumps/: what was read from the i29's flash, for analysis

**Tenda's U-Boot is no longer in the tree** (maintainer's decision, 2026-12-22): it is Tenda and Intel code. It was published from 2026-12-14 to 2026-12-22, and the git history was not rewritten.
The tests that run the real U-Boot in an emulator still need it: `python3 tools/uboot_dump.py` takes it from an older commit, checks its SHA-256 and puts it here, where git ignores it. The CI does the same.

Every file came from the maintainer's own Tenda i29 V1.0, read with `cat /dev/mtdN` or `cat /sys/firmware/fdt`; nothing was written to the device.

> ⚠️ **Never write these files back to a device** (`mtd write`, `sf write`, `sysupgrade`, `dd`…). The originals stay with the maintainer.

## 2026-12-14/
| File | Content |
|---|---|
| `mtd1.bin` (512 KiB) | **Not in the tree.** `uboot` partition, unmodified: first stage U-Boot 2010.06-LANTIQ at 0x0, uImage "u-boot image" (LZMA) at 0x6000, "GPHY Firmware" at 0x26000. |
| `mtd2.bin`, `mtd3.bin` | **Not published** (maintainer decision, 2026-12-22): the U-Boot environments hold data of one router (MAC address, serial number, PIN). Their layout and the generic variables are in `docs/raw/2026-12-14/T21_findings.md` §2; `tools/emu_uboot_recovery.py` builds a synthetic one. |
| `uboot_main.bin` | **Not in the tree.** U-Boot 2016.07-INTEL-v-3.1.177, LZMA-decompressed from mtd1 at 0x6040; link/load address 0xa0400000. |
| `syms.json` | name → [addr, size, st_info], taken from the image's .dynsym (592 symbols). |
| `uboot_full.dis` | **Not in the tree.** Full annotated disassembly (capstone, MIPS32 BE, PIC/GOT resolved, strings and symbols in comments), 503 functions. |
| `i29.dtb` | Live device tree (`/sys/firmware/fdt`). Its decompiled text is docs/raw/2026-12-14/i29.dts. |
| `SHA256SUMS` | Hashes of the committed files, plus the hashes of the original mtd2 and mtd3, which are not published. |

Analysis: docs/guides/UBOOT_RECOVERY_G2.md, docs/raw/2026-12-14/T21_findings.md. Tools: tools/emu_uboot.py (`python3 tools/emu_uboot.py dumps/2026-12-14/uboot_main.bin dumps/2026-12-14/syms.json`).
