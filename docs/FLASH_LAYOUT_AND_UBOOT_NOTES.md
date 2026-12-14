# Live SPI NOR Flash Layout & U-Boot Disassembly Notes (Tenda i29 V1.0)

Read-only hardware verification captured from a live Tenda i29 V1.0 router (`ssh`, `/proc/mtd`, `/sys/class/mtd/mtd*/{offset,size}`, `/proc/cmdline`, raw `mtd0..mtd8` dumps) combined with static MIPS disassembly of the decompressed U-Boot stage (`0xa0400000`).

> [!WARNING]
> **`mtd7` (`rootfs_data`) overlaps `mtd8` (`res`) on the live system.** Never erase or overwrite `mtd8` (`0xF00000..0xFFFFFF`), and never flash U-Boot (`mtd1`) or calibration (`mtd4`) without verified backup dumps and a serial UART (`J4`) connection.

---

## 1. Verified Live SPI NOR Partition Map (`16 MiB`)

- **Device:** `spi32766.1` (`jedec,spi-nor` / `m25p80`)
- **Total Size:** `16,777,216 B` (`0x01000000`, `16 MiB`)
- **Erase Block Size:** `65,536 B` (`0x00010000`, `64 KiB`)

| MTD | Name | Offset | End (inclusive) | Size | Live Contents & Notes |
|---|---|---|---|---|---|
| `mtd0` | `spi32766.1` | `0x000000` | `0xFFFFFF` | `16 MiB` (`16,777,216 B`) | Full raw SPI NOR flash |
| `mtd1` | `uboot` | `0x000000` | `0x07FFFF` | `512 KiB` (`524,288 B`) | 3-stage bootloader (SPL + LZMA U-Boot + GPHY FW); `320 KiB` trailing `0xFF` |
| `mtd2` | `ubootconfigA` | `0x080000` | `0x09FFFF` | `128 KiB` (`131,072 B`) | Active U-Boot env (CRC32 `c5 f4 94 e6`, flag `0x12`) |
| `mtd3` | `ubootconfigB` | `0x0A0000` | `0x0BFFFF` | `128 KiB` (`131,072 B`) | Backup/older U-Boot env (CRC32 `d1 c8 b1 2a`, flag `0x03`, generic MAC) |
| `mtd4` | `calibration` | `0x0C0000` | `0x0FFFFF` | `256 KiB` (`262,144 B`) | Gzip-compressed (`1f 8b 08 00`) Wi-Fi calibration & MAC data (**never erase**) |
| `mtd5` | `kernel` | `0x100000` | `0x2FFFFF` | `2 MiB` (`2,097,152 B`) | uImage `27 05 19 56` (`2,076,624 B` total -> `~20 KiB` free headroom) |
| `mtd6` | `rootfs` | `0x300000` | `0xEFFFFF` | `12 MiB` (`12,582,912 B`) | SquashFS `hsqs` occupies `0x300000..0xBBFFFF` (`8,960 KiB`); `0xBC0000..0xCFFFFF` is `0xFF` |
| `mtd7` | `rootfs_data` | `0xD00000` | `0xFFFFFF` | `3 MiB` (`3,145,728 B`) | Active JFFS2 `/overlay` — **overlaps `mtd8` in `0xF00000..0xFFFFFF`** |
| `mtd8` | `res` | `0xF00000` | `0xFFFFFF` | `1 MiB` (`1,048,576 B`) | Physically aliases the top `1 MiB` of `mtd7` (`19 85 00 03` JFFS2 blocks) |

Verified read-only SHA-256 checksums captured from the reference unit:

- `mtd1` (`uboot`): `b73429de9a51c2d5dbfea75162a032ce4cccea0a2a8d67b6968c9ea463d32117`
- `mtd8` (`res`, aliasing upper `1 MiB` of `/overlay`): `eab0f47d8ffd8b1c69df479584727459f3a35891fc55bf90c9e8c2f1bfc62615` *(varies with `/overlay` runtime state)*

> [!NOTE]
> **`mtd2` and `mtd3` are redundant environment partitions, not dual-OS firmware banks.** In `/proc/cmdline`, both `active_bank=` and `update_chk=` are empty. `mtd3` holds an older environment copy with a generic fallback `ethaddr`, while `mtd2` holds the active unit environment (`bootdelay=5`, `bootcmd=run flash_flash`, `ethact=GRX500-Switch`, `ipaddr=192.168.1.1`, `serverip=192.168.1.66`, `gatewayip=192.162.1.1`, `RestoreFlag=1`, `loadaddr=0x80800000`, `mtdparts=mtdparts=spi32766.1:512k(uboot),128k(ubootconfigA),128k(ubootconfigB),256k(calibration),2m(kernel),12m(rootfs),-(res)`, plus redacted unit-unique `ethaddr`/`pin_code`/`serialnumber`).

---

## 2. Critical Finding: `mtd7` (`rootfs_data`) & `mtd8` (`res`) Overlap

Inspection of `/sys/class/mtd/mtd7/{offset,size}` and raw `mtd0` / `mtd8` bytes established the exact geometry on the running stock `4.9.206` kernel:

1. U-Boot `mtdparts` allocates `12m(rootfs)` (`0x300000..0xEFFFFF`) followed by `-(res)` (`0xF00000..0xFFFFFF`, i.e., `1 MiB` for `mtd8`).
2. Linux mounts SquashFS `/dev/root` (`8,960 KiB` = `0x8C0000`, `0x300000..0xBBFFFF`). Raw reads of `mtd0` confirm `0xBC0000..0xCFFFFF` (`1.25 MiB`) is cleanly erased (`0xFF`).
3. However, the stock kernel creates `mtd7` (`rootfs_data`) starting at **`0xD00000`** (`13,631,488`) with size **`0x300000`** (`3,145,728 B`, `3 MiB`), spanning **`0xD00000..0xFFFFFF`**.
4. As a result, `mtd7` (`/overlay`) physically spans across `mtd8` (`0xF00000..0xFFFFFF`). Raw inspection of `mtd8` begins directly with JFFS2 magic `19 85 00 03` and live `/overlay` directory entries (`i29prod`, `i29pro_txlimit`, `i29pro_audit.log`, `S09i29-rollback`, `uhttpd.crt`, etc. — observing `1944 KiB` used / `1128 KiB` free on `/overlay` at capture time).

### Operational & Path C Implications

- **Never erase, write, or restore `mtd8` (`res`) independently** while running the stock kernel/layout: writing to `mtd8` overwrites the upper `1 MiB` (`0xF00000..0xFFFFFF`) of the live `/overlay` JFFS2 filesystem.
- **Path C (custom kernel / DTS):** Changing `mtdparts` or DTS partitions so that `rootfs_data` terminates at `0xEFFFFF` (to preserve a dedicated `1 MiB` `res` partition) shrinks `/overlay` by `1 MiB` relative to the current `3 MiB` live `mtd7` window (`1944 KiB` already used in production builds), unless `res` is removed or `rootfs_data` extends across `0xBC0000..0xFFFFFF`.
- **`mtd5` (`kernel`) headroom is tight:** The active uImage `"MIPS UGW Linux-4.9.206"` (load/entry `0xa0020000`, payload `0x001faf90` = `2,076,560 B`, total `2,076,624 B` with `64 B` uImage header) leaves only **`20,528 B` (`~20 KiB`)** free in the `2 MiB` `mtd5` partition. Any stock-compatible or Path C kernel image targeting `2 MiB` `mtd5` must stay under `2,097,152 B` unless the partition table is changed.

---

## 3. Bootloader (`mtd1`) Internal Structure

Raw analysis of `mtd1` (`512 KiB`, `0x000000..0x07FFFF`):

- **Non-empty range:** `0x000000..0x02FFFF` (`65,042`, `65,267`, and `53,678` non-`0xFF` bytes in the first three `64 KiB` eraseblocks).
- **Unused space:** `0x030000..0x07FFFF` (`320 KiB`) is completely erased (`0xFF`).
- **Stages inside `mtd1`:**
  1. `0x000000`: **SPL** — `0U-Boot 2010.06-dirty-LANTIQ-v-2.3.149 (Apr 15 2020 - 18:42:33)`
  2. `0x006000`: **Main U-Boot (`uImage` LZMA, name `'u-boot image'`)** — `109,440 B` (`0x1ab80`) compressed payload from `0x006040` decompressing to `278,032 B` loaded/executed at `0xa0400000` (`_gp = 0xa0443e40`, `591` embedded ELF symbols at `0x3e2b4..0x407c4`). Banner: `U-Boot 2016.07-INTEL-v-3.1.177 (Feb 01 2021 - 10:23:56 +0000)`.
  3. `0x026000`: **GPHY Firmware (`uImage` LZMA, name `'GPHY Firmware'`)** — `29,128 B` (`0x71c8`) compressed payload from `0x026048` decompressing to `65,600 B`.

---

## 4. U-Boot Pre-Boot `TENDA_UPGRADE` Protocol & Erase-Range Correction

Independent disassembly of the decompressed `U-Boot 2016.07-INTEL-v-3.1.177` (`0xa0400000`) confirms the custom pre-boot recovery listener (`net_loop(14)`):

1. **Entry (`autoboot_command` @ `0xa040ba50`, called from `main_loop` @ `0xa0408e20`):**
   - Calls `net_loop(14)` (`0xa040baa8`), then `upgrade_disable()` (`0xa040babc`) before normal boot.
   - `net_loop` prints `Wait for upgrade... use %s\n` (on `ethact=GRX500-Switch`) and arms `net_set_timeout_handler(500, ...)` (`0xa042fb38..0xa042fb40`) per attempt (cross-checking PR #3 / `docs/UBOOT_RECOVERY_G2.md`, `0xa043be28` drives a 10-iteration listen loop of `500 ms` steps = `~5 s` total listen window before continuing `bootcmd`).
   - Once a transfer starts, `upgrade_update_state_machine` (`0xa0431608`) uses a `15000 ms` (`0x3a98` @ `0xa0431688`) inactivity/state timeout.
2. **Packet Dispatch (`net_process_received_packet` @ `0xa042fc8c`):**
   - **EtherType `0x5151` (`upgrade_request` @ `0xa04317f0`):** checks `strcmp(frame+14, "TENDA_UPGRADE") == 0` and `uint16_be(frame+48) == 1`; stores `restore_flag = uint16_be(frame+52)` at `-16836(0xa0440000)` and replies with an `0x5151` frame containing 13 bytes `"TENDA_UPGRADE"`.
   - **EtherType `0x5252` (`upgrade_data_handler` @ `0xa0431184`):** validates `net_ethaddr`, copies `uint16_be(frame+1114)` bytes from `frame+90` into RAM at `load_addr` (`0x80800000`).
3. **Header Check & Flashing (`upgrade_flashing` @ `0xa0431470`, `do_flash` @ `0xa0431384`):**
   - Logs `hcrc=%lx ,size=%lu,dcrc=%lx ,name=%s\n`.
   - Calls `check_boot_head(load_addr+64)` (checks magic `0x48844884` at `0xa0406208`), then calls `do_flash(load_addr+64, size-64, 0x00100000)` (`0xa0431560`).
   - `do_flash` formats one of two SPI flash erase+write commands based on `restore_flag` (`-16836(0xa0440000)`):
     - **`restore_flag != 0`:** `sf probe 1; sf erase 0x100000 0xE00000 && sf write 0x%x 0x100000 0x%x;` (erases `0x100000..0xEFFFFF`, i.e., `14 MiB`)
     - **`restore_flag == 0`:** `sf probe 1; sf erase 0x100000 0xC00000 && sf write 0x%x 0x100000 0x%x;` (erases `0x100000..0xCFFFFF`, i.e., `12 MiB`)
   - Neither path ever touches `0x000000..0x0FFFFF` (`mtd1`..`mtd4`).

### Correction to Draft PR #3 (`agent/T21-uboot-recovery`)

Because PR #3 assumed `rootfs_data` covered `0xC00000..0xF00000` rather than the live verified `0xD00000..0xFFFFFF` span:

- **`restore_flag == 0`** (`sf erase 0x100000 0xC00000`, ending at `0xCFFFFF`) **does not erase any part of `mtd7` (`0xD00000..0xFFFFFF`)** — user `/overlay` stays completely untouched.
- **`restore_flag != 0`** (`sf erase 0x100000 0xE00000`, ending at `0xEFFFFF`) **only erases the lower `2 MiB` of `mtd7` (`0xD00000..0xEFFFFF`) and leaves the upper `1 MiB` (`0xF00000..0xFFFFFF`, shared with `mtd8`) un-erased.** Stale JFFS2 eraseblocks remain in `0xF00000..0xFFFFFF` after a `TENDA_UPGRADE` recovery flash unless wiped on boot via `firstboot` / `jffs2reset`.
