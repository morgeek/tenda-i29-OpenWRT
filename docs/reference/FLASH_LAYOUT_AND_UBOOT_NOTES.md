# Live SPI NOR Flash Layout & U-Boot Disassembly Notes (Tenda i29 V1.0)

> **Scope (2026-12-22):** partitions, sizes and free space (§1, §2, §5, §6) are those of Tenda's 4.9 system, whose development stopped on 2026-12-21. U-Boot (§3, §4) is the same under 6.12. The 6.12 layout is in [ANTIBRICK_DESIGN.md](../guides/ANTIBRICK_DESIGN.md#flash-layout).

Read-only hardware verification captured from a live Tenda i29 V1.0 router (`ssh`, `/proc/mtd`, `/sys/class/mtd/mtd*/{offset,size}`, `/proc/cmdline`, raw `mtd0..mtd8` dumps) combined with static MIPS disassembly of the decompressed U-Boot stage (`0xa0400000`).

> [!WARNING]
> **`mtd7` (`rootfs_data`) overlaps `mtd8` (`res`) on Tenda's system.** Never erase or overwrite `mtd8` (`0xF00000..0xFFFFFF`).
> **Never write U-Boot (`mtd1`), its environment (`mtd2`, `mtd3`) or the calibration (`mtd4`), with or without a backup.** The serial console works since 2026-12-20, but it is U-Boot that answers there: without U-Boot only a SPI clip would bring the i29 back, and there is none.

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
> **`mtd2` and `mtd3` are redundant environment partitions, not dual-OS firmware banks.** **U-Boot ignores the stored values, except `ethaddr`** (its addresses are built in: `192.168.2.1`, server `192.168.2.2`; read on 2026-12-20). In `/proc/cmdline`, both `active_bank=` and `update_chk=` are empty. `mtd3` holds an older environment copy with a generic fallback `ethaddr`, while `mtd2` holds the active unit environment (`bootdelay=5`, `bootcmd=run flash_flash`, `ethact=GRX500-Switch`, `ipaddr=192.168.1.1`, `serverip=192.168.1.66`, `gatewayip=192.162.1.1`, `RestoreFlag=1`, `loadaddr=0x80800000`, `mtdparts=mtdparts=spi32766.1:512k(uboot),128k(ubootconfigA),128k(ubootconfigB),256k(calibration),2m(kernel),12m(rootfs),-(res)`, plus redacted unit-unique `ethaddr`/`pin_code`/`serialnumber`).

---

## 2. Critical Finding: `mtd7` (`rootfs_data`) & `mtd8` (`res`) Overlap

Inspection of `/sys/class/mtd/mtd7/{offset,size}` and raw `mtd0` / `mtd8` bytes established the exact geometry on the running stock `4.9.206` kernel:

1. U-Boot `mtdparts` allocates `12m(rootfs)` (`0x300000..0xEFFFFF`) followed by `-(res)` (`0xF00000..0xFFFFFF`, i.e., `1 MiB` for `mtd8`).
2. Linux mounts SquashFS `/dev/root` (`8,960 KiB` = `0x8C0000`, `0x300000..0xBBFFFF`). Raw reads of `mtd0` confirm `0xBC0000..0xCFFFFF` (`1.25 MiB`) is cleanly erased (`0xFF`).
3. However, the stock kernel creates `mtd7` (`rootfs_data`) starting at **`0xD00000`** (`13,631,488`) with size **`0x300000`** (`3,145,728 B`, `3 MiB`), spanning **`0xD00000..0xFFFFFF`**. This placement is **hard-coded in the Tenda kernel** and does not follow the SquashFS length (see §5.1).
4. As a result, `mtd7` (`/overlay`) physically spans across `mtd8` (`0xF00000..0xFFFFFF`). Raw inspection of `mtd8` begins directly with JFFS2 magic `19 85 00 03` and live `/overlay` directory entries (`i29prod`, `i29pro_txlimit`, `i29pro_audit.log`, `S09i29-rollback`, `uhttpd.crt`, etc. — observing `1944 KiB` used / `1128 KiB` free on `/overlay` at capture time).

### Operational & Path C Implications

- **Never erase, write, or restore `mtd8` (`res`) independently** while running the stock kernel/layout: writing to `mtd8` overwrites the upper `1 MiB` (`0xF00000..0xFFFFFF`) of the live `/overlay` JFFS2 filesystem.
- **Path C (custom kernel / DTS):** Changing `mtdparts` or DTS partitions so that `rootfs_data` terminates at `0xEFFFFF` (to preserve a dedicated `1 MiB` `res` partition) shrinks `/overlay` by `1 MiB` relative to the current `3 MiB` live `mtd7` window (`1944 KiB` already used in production builds), unless `res` is removed or `rootfs_data` extends across `0xBC0000..0xFFFFFF`.
- **`mtd5` (`kernel`) headroom is tight:** The active uImage `"MIPS UGW Linux-4.9.206"` (load/entry `0xa0020000`, payload `0x001faf90` = `2,076,560 B`, total `2,076,624 B` with `64 B` uImage header) leaves only **`20,528 B` (`~20 KiB`)** free in the `2 MiB` `mtd5` partition. Any stock-compatible or Path C kernel image targeting `2 MiB` `mtd5` must stay under `2,097,152 B` unless the partition table is changed.

See §5 for the full partition-efficiency study.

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
   - `net_loop` prints `Wait for upgrade... use %s\n` (on `ethact=GRX500-Switch`) and arms `net_set_timeout_handler(500, ...)` (`0xa042fb38..0xa042fb40`) per attempt (cross-checking PR #3 / `docs/guides/UBOOT_RECOVERY_G2.md`, `0xa043be28` drives a 10-iteration listen loop of `500 ms` steps = `~5 s` total listen window before continuing `bootcmd`).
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

### What each erase path leaves in `rootfs_data`

With the live verified span `0xD00000..0xFFFFFF`:

- **`restore_flag == 0`** (`sf erase 0x100000 0xC00000`, ending at `0xCFFFFF`) **does not erase any part of `mtd7` (`0xD00000..0xFFFFFF`)** — user `/overlay` stays completely untouched.
- **`restore_flag != 0`** (`sf erase 0x100000 0xE00000`, ending at `0xEFFFFF`) **only erases the lower `2 MiB` of `mtd7` (`0xD00000..0xEFFFFF`) and leaves the upper `1 MiB` (`0xF00000..0xFFFFFF`, shared with `mtd8`) un-erased.** Stale JFFS2 eraseblocks remain in `0xF00000..0xFFFFFF` after a `TENDA_UPGRADE` recovery flash unless wiped on boot via `firstboot` / `jffs2reset`.

---

## 5. Partition Efficiency Study (read-only, no flash writes)

Evidence: live `/proc/mtd`, `/proc/cmdline`, `/proc/kallsyms`, `/sys/class/mtd/*`, `df -k`, plus static MIPS disassembly (Capstone) of the stock kernel read from `/dev/mtd5ro`.

- Kernel: `Linux version 4.9.206 (root@ubuntu) (gcc version 8.3.0 (OpenWrt GCC 8.3.0 v19.07.1_intel) ) #0 SMP Wed Jul 10 08:17:48 UTC 2024`
- `mtd5` full-partition SHA-256: `8eff75e281adc28111f5d4c00222af5890a2a06e1bd47d014d226434084dc0d8`
- uImage payload: LZMA, `2,076,560 B` decompressing to `7,054,367 B` (image base `0x60020000` = kallsyms `_stext` `0x60020400` − `0x400`).
- `/proc/config.gz` is not available, so kernel options were inferred from symbols and code.

### 5.1 Root cause: `rootfs_data` uses fixed constants

`mtdsplit_parse_squashfs` (`0x602f5ce8`) calls `mtd_get_squashfs_len` (`0x602f5914`) only to check that a SquashFS exists. Placement is then computed in `mtdsplit_parse_squashfs.part.0` (`0x602f5b40`) without using that length:

```text
0x602f5bec  lui   $s0, 0xff70          ; s0 = -0x900000
0x602f5bf4  addu  $s0, $s1, $s0        ; size   = parent_size - 9 MiB  (0xC00000 - 0x900000 = 0x300000)
0x602f5c08  lui   $v1, 0xa0            ; offset = 0xA00000 (relative to mtd6)
0x602f5c0c  sw    $v1, 0x14($s3)       ; part.offset (low word)
```

The partition name pointer `0x605f6d34` resolves to `"rootfs_data"`. Result: `mtd6` (`0x300000`) + `0xA00000` = **absolute `0xD00000`**, size **`3 MiB`**. The resulting partition extends `1 MiB` past the end of `mtd6` (`0xEFFFFF`) and is not truncated, which explains the `mtd7`/`mtd8` overlap.

**Consequences:**

- **Hard SquashFS ceiling = `10 MiB`** (`0x300000..0xCFFFFF`). A SquashFS larger than `0xA00000` would be overwritten by `/overlay`. Current SquashFS: `8,960 KiB` → `1,280 KiB` of headroom left.
- Shrinking the SquashFS **does not** make `/overlay` larger with the stock kernel.

### 5.2 Where the flash space goes

| Region | Size | Reclaimable? |
|---|---|---|
| Gap `0xBC0000..0xCFFFFF` (between SquashFS end and fixed `rootfs_data`) | **`1,280 KiB`** | **Yes**: the only real gain (it is also the SquashFS growth headroom) |
| `mtd5` tail after uImage | `~20 KiB` | Not worth it (U-Boot `bootcmd` loads the kernel from `0x100000`) |
| `mtd1` erased tail `0x030000..0x07FFFF` | `320 KiB` | **No**: U-Boot partition (the serial console now works, but there is no SPI clip) |
| `mtd3` (backup env) | `128 KiB` | **No**: used by U-Boot env redundancy |
| `mtd4` (calibration) | `256 KiB` | **Never**: unique per unit |
| `mtd7`/`mtd8` overlap | `0` | Same `1 MiB` listed twice; nothing to gain |

**Realistic gain: about +1.25 MiB** (`/overlay` 3 → 4.25 MiB, +42 %). At capture time, free space would go from `1,128 KiB` to `~2.3 MiB` before JFFS2 reserved-block overhead.

### 5.3 Option A: separate volume added at runtime (stock kernel, no U-Boot change)

Static proof that the stock kernel supports adding MTD partitions at runtime with `BLKPG`:

- `mtd_add_partition` (`0x602f31a4`, exported `T`) and `mtd_del_partition` (`0x602f2edc`, exported `T`) are present.
- `mtdchar_ioctl` (`0x602f3f74..0x602f51b4`) contains the `BLKPG` ioctl constant `0x1269` (`addiu ..., 0x1269` @ `0x602f4084`), a `jal mtd_add_partition` @ `0x602f5174`, and a `jal mtd_del_partition` @ `0x602f50d0`.
- `mtd0` (`spi32766.1`) is a registered partitioned master: `/sys/class/mtd/mtd{6,7,8}/device → ../../mtd0`. In upstream 4.9, that is the device `BLKPG_ADD_PARTITION` must target.

**Not live-tested.** The router has no `mtdpart` binary (only `/sbin/mtd`, `flash_erase`, `nandwrite`) and no Python. A live test needs a minimal static MIPS32 BE `BLKPG` helper built with the existing OpenWrt SDK CI toolchain (see `Dockerfile`).

Proposed use: `0xBC0000`, length `0x140000` (20 × 64 KiB eraseblocks) → separate JFFS2 volume (e.g. `/data` for logs, stats and config backups), about `~1 MiB` usable after JFFS2 reserve. It does **not** enlarge `/overlay`.

Required safeguards before any implementation:

1. Refuse to create the partition unless the live SquashFS ends at or below `0xBC0000` and `0xBC0000..0xCFFFFF` is either all `0xFF` or a valid JFFS2 volume.
2. The sysupgrade/build pipeline must reject any SquashFS larger than `8,960 KiB` (`0xBC0000 − 0x300000`) while this volume exists.
3. The data in this volume is lost on a `TENDA_UPGRADE` recovery flash (`restore_flag == 0` erases `0x100000..0xCFFFFF`) and on any firmware that grows into the gap. It must hold only data that can be regenerated or that is already backed up.

### 5.4 Option B: custom kernel ("Path C")

Patch `mtdsplit_squashfs` (or the DTS) so that `rootfs_data` starts at `mtd_next_eb(squashfs_end)` and stops at `0xFFFFFF`. This gives one contiguous `/overlay` of `~4.25 MiB` at the current SquashFS size, removes the `mtd7`/`mtd8` overlap, and makes SquashFS and `/overlay` share one `13 MiB` pool. Never done on the 4.9 system; the 6.12 guard layout works this way and is installed since 2026-12-20 ([`ANTIBRICK_DESIGN.md`](../guides/ANTIBRICK_DESIGN.md#flash-layout)).

---

## 6. Full-Firmware Rebuild Budget & Live `/overlay` Space Audit

Read-only inventory of the live stock SquashFS (`/rom`) and writable overlay (`/overlay/upper`) to quantify exact reclaimable space when rebuilding a full firmware image versus cleaning the running router in place.

### 6.1 Stock `/rom` Footprint & Orphan ELF Library Audit

- **Live `/rom` contents:** `1,700` regular files (`35,467,793 B` total raw, `30.78 MiB` unique payload).
- **SquashFS automatic deduplication:** Identical payloads are already stored once in SquashFS, so deleting duplicates (`ap_ram_gen6b_wrx_600b_real_phy.bin` `1,572,864 B` × 2, `libc.so` `638,964 B` × 2, `fw_scd_file.scd` `279,942 B` × 3, `PSD.bin` `108,828 B` × 2, `tx_sender_gen6b.bin` `62,464 B` × 2, `ProgModel_gen6b_Common.bin` `56,000 B` × 2) yields **0 additional SquashFS savings**.
- **Calibrated SquashFS XZ (`256 KiB` blocks) measurements** *(calibration factor `1.0154` against actual `mtd6` SquashFS `8,960 KiB` / `8.75 MiB`)*:
  - **Stock `/rom`:** `30.78 MiB` unique raw → **`8.75 MiB` (`8,960 KiB`)** SquashFS.
  - **`PURGE_PATHS` in `tools/build_pro_firmware.py` (branch `legacy`)** *(before adding i29 Pro files)*: `27.44 MiB` unique raw → **`7.91 MiB` (`8,103 KiB`)** (`-0.84 MiB`).
  - **Deep-cleaned `/rom`** *(also purging verified orphan libs & optional `tcpdump`)*: `24.02 MiB` unique raw → **`6.93 MiB` (`7,092 KiB`)** (`-1.82 MiB` vs stock), while keeping 100 % of Intel/MaxLinear Wave600B Wi-Fi 6 (`mtlk.ko`, `gen6b` firmware, `hostapd`, `steerd`, `msgd`), PPA/switch (`ppa_api.ko`, `switch_cli`), and OpenWrt core.

Candidate orphan libraries/tools for `tools/build_pro_firmware.py` `PURGE_PATHS` (verified via ELF + script consumer scan across `/rom`):

| Path | Raw Size | Verified Consumers in `/rom` | Removal Safety |
|---|---|---|---|
| `usr/lib/libstdc++.so.6.0.25` | `1,377,344 B` | **0 ELF consumers** (only `opkg/info/libstdcpp6.list` and `etc/all.md5sum`) | **Safe** |
| `usr/lib/libcloud.so` | `521,980 B` | `bin/ucloud` only (already purged) | **Safe** |
| `usr/lib/libsqlite3.so.0.8.6` + `usr/lib/libdbapi.so` + `usr/bin/sqlite3` | `1,071,956 B` (`libsqlite3`) + `libdbapi` + CLI | `usr/bin/ucloud_ctl`, `bin/ntdd`, `bin/type_identify` (all already purged) and unused `bin/dbtools/*.sh` | **Safe** |
| `usr/sbin/tcpdump` + `usr/lib/libpcap.so.1.3.0` | `330,405 B` (`tcpdump`) + `libpcap` | `libpcap` used only by `tcpdump` | Optional debug tool |

- **Complete Pro SquashFS size:** Baking the full i29 Pro suite into `/rom` adds `~0.85 MiB` XZ-compressed → complete Pro SquashFS of **`~7.8 MiB`** (smaller than stock `8.75 MiB`).
- **Physical SquashFS floor with working Wi-Fi 6 & hardware offload:** **`~6.0 MiB`** (`mtlk.ko` `1.73 MiB`, Wave600/MPE/GPHY firmwares `~2.4 MiB`, kernel/PPA modules, Wave `hostapd` `1.88 MiB`, `switch_cli`, `busybox`, and `libc` alone consume `~4.8 MiB` XZ-compressed).

### 6.2 Expected Free Space by Full-Firmware Strategy

Live baseline: **`1.10 MiB` free** on `3.00 MiB` `/overlay` (`1,944 KiB` JFFS2 used: `~1.75 MiB` JFFS2 is i29 Pro overlay packages and only `~225 KiB` raw / `~0.15 MiB` JFFS2 is user configuration in `/etc` + `/root`).

| Strategy | SquashFS (`/rom`) | Total Writable Flash | Expected Free Space (vs `1.10 MiB` today) | Notes |
|---|---|---|---|---|
| **A. Repacked Pro firmware** *(stock kernel unchanged)* | `~7.8 MiB` | `3.0 MiB` fixed `/overlay` | **`~2.8 MiB` free** in `/overlay` | Unused `0xFF` gap before `0xD00000` grows from `1.25 MiB` to `~2.2 MiB` |
| **A+. Repacked Pro + runtime `/data` via `BLKPG`** *(stock kernel)* | `~7.8 MiB` | `3.0 MiB` (`/overlay`) + `/data` | **`~4.7 MiB` combined free** (`~2.8 MiB` + `~1.9 MiB` usable) | No kernel or U-Boot modification |
| **B. Repacked Pro + dynamic `mtdsplit`** *(patched/recompiled kernel over `13 MiB` `0x300000..0xFFFFFF`)* | `~7.8 MiB` *(or `~6.2 MiB` without classic LuCI and with mbedTLS/wolfSSL replacing OpenSSL)* | `~5.2 MiB` *(up to `~6.8 MiB`)* contiguous `/overlay` | **`~5.0 MiB` free** *(up to **`~6.5 MiB` free**)* | Eliminates `mtd7`/`mtd8` overlap; not possible with Tenda's kernel, done by the 6.12 guard layout |

### 6.3 Live `/overlay/upper` Space Audit (Without Reflashing)

On overlayfs, deleting files inherited from read-only `/rom` frees **0 bytes** on JFFS2 (it creates whiteout entries instead). Reclaimable live space comes strictly from `/overlay/upper` (`1,944 KiB` JFFS2 used / `1,128 KiB` free; `0 KiB` opkg cache; raw directory sizes: `usr` `1,978 KiB`, `www` `1,249 KiB`, `lib` `314 KiB`, `etc` `215 KiB`, `sbin` `46 KiB`, `root` `10 KiB`).

- **Zero-impact live cleanup (`~50–70 KiB` JFFS2):**
  - Legacy Tenda SQLite DBs from disabled daemons: `/overlay/upper/etc/database/default.db` (`28 KiB`), `default.bak.db` (`28 KiB`), and empty `-journal` files.
  - `17` files in `/overlay/upper/etc/` byte-identical to `/rom` (`wireless_sdk`, `profile`, `passwd`, `group`, `hosts`, `check_*`, etc., `~13 KiB` raw).
  - Unused secondary LuCI theme `/www/luci-static/bootstrap` (`41 KiB` raw; active theme is `material`).

- **Optional feature removals on the live unit** *(~50 % JFFS2 compression ratio)*:

| Optional Removal in `/overlay/upper` | Raw Size | Est. JFFS2 Freed | Impact / Requirements |
|---|---:|---:|---|
| **Classic LuCI** (`www/luci-static/*` `804 KiB`, `usr/lib/lua/luci` `235 KiB`, `usr/lib/rpcd/luci.so` `29 KiB`, `usr/libexec/cgi-io` `20 KiB`, `liblucihttp.so` `17 KiB`, `usr/lib/lua/lucihttp.so` `13 KiB`, `usr/bin/luci-bwc` `12 KiB`, `usr/share/luci`, `/www/cgi-bin/luci`) | `~1,150 KiB` | **`~550–650 KiB`** (`~1.1 MiB` → `~1.7 MiB` free) | Removes `/cgi-bin/luci`; `/pro/` keeps working 100 %. **Must keep** `lua`, `liblua.so.5.1.5`, `nixio.so`, `rpcd`, `uhttpd`, `uhttpd_ubus.so`, `libubus.so.20210603` (required by `/usr/libexec/rpcd/i29pro` via `require("nixio")` and `i29prod`) |
| **`https-dns-proxy` + `libcares.so.2.3.0` + `libev.so.4.0.0`** | `151 KiB` | **`~75 KiB`** | Currently inactive; removes UI DoH capability |
| **`iperf3`** | `113 KiB` | **`~55 KiB`** | Removes built-in speedtest CLI |

- **Mandatory keep list for i29 Pro:** `libustream-ssl.so` (`292 KiB`), `dnsmasq` (`284 KiB`), `dropbear` (`281 KiB`), `/www/pro/*` (`431 KiB`), `rpcd/i29pro` (`190 KiB`), `liblua` + `nixio` (`255 KiB`), `libiwinfo.so` (`70 KiB`), `i29prod` (`67 KiB`), `uhttpd` (`45 KiB`), `rpcd` (`45 KiB`), `i29acme` (`31 KiB`), `libubus.so.20210603` (`21 KiB`).
