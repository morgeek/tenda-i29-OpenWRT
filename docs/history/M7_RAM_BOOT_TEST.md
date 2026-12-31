# M7 — RAM boot test of a Linux 6.12 kernel, without UART (runbook, not yet executed)

> **Archived.** Nothing here is a task or a state. The start from RAM that works: [`UART_RAM_BOOT.md`](../guides/UART_RAM_BOOT.md).

> [!CAUTION]
> **Do not run this procedure: it cannot work (2026-12-15).** U-Boot ignores `bootcmd` in flash, so the
> environment write of §3.3 would change nothing. `env_import` (`0xa040f34c`) only calls
> `set_tenda_env_safe` (`0xa040f1d0`), which loads the environment **compiled into U-Boot** and then
> takes a single variable from flash: `ethaddr`. Proven by running the real code:
> [`tools/emu_uboot_recovery.py`](../../tools/emu_uboot_recovery.py).
>
> Consequences:
> - No U-Boot behaviour can be changed from Linux: not `bootcmd`, not `flash_flash`, not `bootdelay`, not the IP addresses.
> - Losing the environment is **not** fatal: the stock kernel still boots, with the default MAC address.
> - At a U-Boot prompt the addresses are `192.168.2.1` (router) and `192.168.2.2` (server), not `192.168.1.x`.
>
> **With a serial console, use [`UART_RAM_BOOT.md`](../guides/UART_RAM_BOOT.md) instead.**
>
> What remains to boot a test kernel from RAM: a UART console (`tftpboot 0x84000000 …` then `bootm`, no flash
> write at all), or a kernel module that starts another kernel from Linux (not studied yet). The facts in §1
> about `bootm`, load addresses and the LAN1 socket stay valid.

Former status: prepared, never run. Every step that writes flash is a **maintainer decision** (AGENTS.md;
`KERNEL_FEASIBILITY_G1.md` next-steps row 8). Nothing here flashes a kernel: the test kernel only
ever lives in RAM, and a power cycle with the TFTP server off returns to the stock firmware.

Sources: `CONTROL_SURFACE_MAP.md` §5 A2, `KERNEL_FEASIBILITY_G1.md` ("Impact of the agents' live
probes", item 1), `UBOOT_RECOVERY_G2.md`, `research/kernel-6.12/README.md`.

## 1. Facts this procedure relies on

| Fact | Source |
|---|---|
| `bootcmd=run flash_flash`, `bootdelay=5`, `ipaddr=192.168.1.1`, `serverip=192.168.1.66` | env dump, `mtd2` copy 1 (flag `0x12`, the one U-Boot uses) |
| U-Boot's redundant env = `mtd2` + `0x2000`, boolean flags; `mtd3` unused | `env_relocate_spec` @ `0xa040e8c0` (§3.1) |
| U-Boot brings up only switch L: **the LAN1 socket (`eth0_4`)** carries TFTP | T21 live test, `CONTROL_SURFACE_MAP.md` |
| A failed `tftpboot` returns an error to the hush shell (≈ 50 s, no retry), so `;` continues | `netboot_common` @ `0xa0405358` |
| `bootm` rejects a bad header/CRC and returns; a decompression error **reboots** (`do_reset`) | `do_bootm_states` @ `0xa040d158` |
| `CONFIG_SYS_BOOTM_LEN` = 64 MiB; **no overlap check** | `0xa040cdf0`; no "overlap" string |
| Test images must be loaded at **`0x84000000`**, not `loadaddr` `0x80800000` | the kernel unpacks to `0xa0020000`; ≥ `0x7E0000` unpacked bytes would overwrite the image |
| Watchdogs are armed by Linux, not U-Boot. The 6.12 test kernel has no grx500 watchdog driver, so nothing resets it | `KERNEL_FEASIBILITY_G1.md` item 2 |
| The 6.12 image's network: `lan` = LAN1 socket (GSWIP-L port 5), OpenWrt default `192.168.1.1/24` on `br-lan` | `research/kernel-6.12/` (board.d) |

## 2. Prerequisites

1. **SPI backup (axis A1), recommended first.** Clip, two identical `flashrom -r` reads, SHA-256
   kept off-repo. With it, a corrupt environment is recoverable even without UART.
2. A PC with **static `192.168.1.66/24`** on the **LAN1 socket** (plain cable; LAN0 stays on the
   PoE injector, for power). TFTP server serving one file, e.g. `test.uImage`.
3. Test images:
   - **stage 1:** the stock kernel itself. The bytes `0x40..0x200040` of the factory `.bin` are a
     standard uImage. This proves the loop with a kernel known to work.
   - **stage 2:** `openwrt-lantiq-xrx500-tenda_i29-initramfs-kernel.bin` from the CI artifact
     `xrx500-6.12-i29-trim-research` (run 3 or later). Check its SHA-256 against `SHA256SUMS`.
   - Keep every `.bin` outside the repo (ground rule 1).

## 3. Steps

### 3.1 Where U-Boot really keeps its environment (lead check, 2026-12-15)

`env_relocate_spec` (`common/env_sf.c` @ `0xa040e8c0` in `dumps/2026-12-14/uboot_full.dis`):

- It reads copy 1 at flash **`0x80000`** and the redundant copy 2 at **`0x82000`**. Both are
  `0x2000` bytes (CRC over `5..0x2000`), both inside `mtd2` (`ubootconfigA`).
- **`mtd3` (`ubootconfigB`, `0xA0000`) is never read by U-Boot.** Its flag-`0x03` environment is
  a leftover. Writing it changes nothing.
- Today copy 2 (`mtd2` + `0x2000`) is erased (`0xFF`), so its CRC fails and copy 1 is used.
- When both CRCs are valid, the choice is the **boolean scheme**: flag 1 = active, 0 = obsolete.
  - copy 1 = `1` and copy 2 = `0` → copy 1 (`0xa040ea84`);
  - copy 1 = `0` and copy 2 = `1` → copy 2 (`0xa040eb04`);
  - other combinations (e.g. today's `0x12`) fall back to copy 1. A counter-style flag such as
    `0x13` **would not win**.
- Tenda's own scripts (`uboot_img_vars.sh`, `/usr/sbin/uboot_env`; `DEVICE_INVENTORY_2026-12-14.md`)
  treat `ubootconfigA/B` as the pair, so they can write a copy U-Boot never reads. Do not use them
  for this test.
- This is exactly what `fw_setenv` does on NOR: write the inactive copy with flag `1`, then mark
  the old one `0`.

**Risk that remains:** both copies sit in the **same 64 KiB erase block** (`0x80000..0x8FFFF`).
`fw_setenv` reads that block, erases it and writes it back with both copies. A power loss in that
window (well under a second) can lose both copies, and U-Boot would then boot with its built-in
default environment (`set_default_env`). That is the reason for the SPI backup (prerequisite 1).

### 3.2 Read-only check (no write)
Install `uboot-envtools` (`mips_mips32`) with `/etc/fw_env.config`:
```
/dev/mtd2 0x0000 0x2000 0x10000
/dev/mtd2 0x2000 0x2000 0x10000
```
(not `/dev/mtd3`). `fw_printenv` must print copy 1's 92 variables (`bootcmd=run flash_flash`).
Also check `cat /proc/mtd`: `mtd2` must be writable and have erasesize `00010000`.

### 3.3 Write the test boot command (maintainer decision: one env write)
**Do not type it:** U-Boot ignores this variable (see the top), and the flash would be written for nothing.
```
fw_setenv bootcmd 'tftpboot 0x84000000 test.uImage && run addmisc && bootm 0x84000000; run flash_flash'
```
After it, copy 2 holds the new value with flag `1` and copy 1 is marked `0`. Check with
`fw_printenv bootcmd`. To compare offline, read back `/dev/mtd2` (`dd`) and decode both copies
(CRC, flag).

### 3.4 Stage 1: stock kernel from RAM
- TFTP server **on**, serving the stock kernel as `test.uImage`. Power-cycle.
- Expected: the router boots normally, about 10 s later than usual (TFTP transfer). The stock web
  UI answers on its usual address.
- Then turn the TFTP server **off** and power-cycle. Expected: about 50 s of TFTP timeout, then a
  normal flash boot. This proves the fallback path.

### 3.5 Stage 2: Linux 6.12 initramfs from RAM
- Serve the 6.12 initramfs image as `test.uImage` and power-cycle.
- Expected, without UART:
  - `ping 192.168.1.1` answers through the LAN1 socket (DSA `lan`, `br-lan`);
  - `ssh root@192.168.1.1` (OpenWrt initramfs default, empty password).
- Collect, then copy to the PC: `dmesg`, `cat /proc/mtd`, `cat /proc/cmdline`, `lspci -nn`,
  `ls /sys/class/net`, `cat /proc/meminfo`, `cat /sys/kernel/debug/gpio` if available.
- **Never write flash from the 6.12 system** (no `sysupgrade`, no `mtd write`, no `fw_setenv`).
- Power-cycle with the TFTP server **off**: back to stock.

If nothing answers after 2 minutes, the kernel may have died early (no console). The next attempt
adds `earlycon=lantiq,0x16600000` to the test bootargs (README "Boot command line"). That is a
second env write.

### 3.6 Restore
**Do not type it either:** nothing to restore.
From the stock system: `fw_setenv bootcmd 'run flash_flash'`. This writes copy 1 with flag `1` and
marks copy 2 `0`, so U-Boot is back on copy 1. Check with `fw_printenv`.

## 4. What each outcome proves

| Observation | Meaning |
|---|---|
| Stage 1 boots, fallback works | the RAM loop is safe to iterate on |
| Stage 2 answers ping/ssh | 6.12 boots on the i29: SoC, GIC, timer, DMA, DSA/GSWIP-L, DTS memory |
| `/proc/mtd` lists `firmware`, `kernel`, `rootfs` | SSC SPI driver + `denx,uimage` split work (rootfs = `mtd6`?) |
| `lspci` shows `8086:09d0` twice | both PCIe RCs and resets (gpio1 11/29) work: ready for the gen6b Wi-Fi port |
| A reboot loop | decompression or early crash: stop the TFTP server to return to stock |
