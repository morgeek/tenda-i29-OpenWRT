# Read-only checks of the boot guard's assumptions — 2026-12-16

> **Archived on 2026-12-25.** Nothing here is a task or a state.

> **History (2026-12-22):** read on Tenda's 4.9 system before the boot guard was installed. The guard, the rescue system and the 6.12 watchdog have run on the i29 since 2026-12-20 ([ANTIBRICK_DESIGN.md](../guides/ANTIBRICK_DESIGN.md)). The facts about the button, the LEDs and the flash remain true. Current state: [ROADMAP.md](ROADMAP.md).

Checks of [`ANTIBRICK_DESIGN.md`](../guides/ANTIBRICK_DESIGN.md) on the live i29 (stock kernel 4.9.206), 16:18 to 16:20 CET, nobody at the router.
Nothing was written to flash, `/overlay` or any register; no reboot, no service or Wi-Fi restart. `/overlay` (`mtd7`) still has the SHA-256
of [that morning's read](READONLY_TESTS_2026-12-16.md). Outputs: [`tests/fixtures/antibrick-2026-12-16/`](../../tests/fixtures/antibrick-2026-12-16).

**Nothing contradicts the guard.** The pressed state of the button and everything that needs the guard to run stay unproven.

## Verdicts

| # | Assumption | Check | Result | Verdict |
|---|---|---|---|---|
| 1 | GPIO1 input register at `0x16c00104` (`0xb6c00104` in the guard) | One-word read, twice | `0x20000c14` both times; agrees with debugfs on pins 450 to 452 | CONFIRMED |
| 2 | Button = bit 2, 1 when released | Same read, at rest | Bit 2 = 1; debugfs `gpio-450 in hi` | CONFIRMED at rest |
| 3 | Button reads 0 when pressed | Needs a press | Only the stock device tree says so (active low) | NOT TESTED that day. **CONFIRMED on 2026-12-18**, three short presses ([part D](BENCH_RESULTS_2026-12-18.md#part-d-the-button-short-presses)) |
| 4 | Green LED = bit 3, red = bit 4, lit when low | Same read against `/sys/class/leds` | Green on, bit 3 = 0. Red off, bit 4 = 1 | CONFIRMED, one state per LED |
| 5 | LED pins are already outputs when the guard starts (it never sets the direction) | U-Boot disassembly | `grx350_ax12_board_init` sets pins 35 and 36 as GPIO outputs and turns red off through SET (`0xb6c00140`) | CONFIRMED in the code, not seen on the board |
| 6 | Button pin is a GPIO input when the guard starts | U-Boot disassembly, pin state under Linux | No write to pin 34 found in U-Boot, so it keeps its reset state. Under Linux: GPIO function, input | NOT TESTED under U-Boot |
| 7 | U-Boot is the one the guard knows | `sha256sum /dev/mtd1ro` | `b73429de9a51c2d5dbfea75162a032ce4cccea0a2a8d67b6968c9ea463d32117` | CONFIRMED |
| 8 | 64 KiB erase over the 16 MiB, so a 64 KiB `bootstate` is one sector | `/proc/mtd`, sysfs | 16,777,216 bytes, erase size 65,536, no mixed regions, on `mtd0` and every partition | CONFIRMED |
| 9 | 16-byte records can be appended without an erase | sysfs | `writesize=1`, flags `0xc00` (writeable, single bits can be cleared) | CONFIRMED as reported; no write made |
| 10 | A panic restarts by itself after 3 s | `/proc/sys/kernel` | Stock: `panic=3`, `panic_on_oops=1`. The guard passes `panic=3` too | CONFIRMED for stock only |
| 11 | The watchdog exists but 6.12 has no driver | sysfs, `ubus`, kernel | See below. It is active under stock, but was never seen firing; 6.12 was not checked here. Since then 6.12 has a driver (`soc/grx500_wdt.c`), and it reset the i29 on 2026-12-20 | CONFIRMED (stock side) |
| 12 | The old settings fit in the new `/overlay` (about 4.1 MiB) | File sizes | About 55 KB in 50 files | CONFIRMED |

SET (`+0x40`) and CLR (`+0x44`) were not read: they are write-to-act registers. Offsets `+0x0c` to `+0x14` were not read either: their role is not known.
Also read: output `+0x00` = `0x20000810`, direction `+0x08` = `0x20000818` (bits 3 and 4 are outputs, bit 2 is an input).

## Button

- The SoC pull-up of pin 34 is off and the pin reads 1, so something on the board most likely holds it high. That is good for the guard,
  which does not set a pull-up.
- **The factory reset needs 8 s, not 5 s.** `/etc/rc.button/reset` returns 8 to procd, on the router and in this repository.
  [`DELIVERED.md`](DELIVERED.md), [`PRO_STACK_AND_DEPLOYMENT.md`](PRO_STACK_AND_DEPLOYMENT.md) and [`FIRMWARE_DISTRIBUTION_SPEC.md`](FIRMWARE_DISTRIBUTION_SPEC.md) said 5 s (corrected in the same PR).
  It starts at 8 s **while the button is still held**: releasing after that does not stop it.

| Held, stock system running | Effect today |
|---|---|
| Under 3 s | Toggles the green LED (mode `led_stealth`) |
| 3 to 7 s | Nothing |
| 8 s | Factory reset |

- The failsafe wait is disabled in the stock start-up (its hook is commented out), so a press during start-up does not open failsafe.
- The 12 s hold of the design is safe only once the guard is installed. **Today, a button held from power-on until Linux is up could end in a
  factory reset** (not tested): do not try it on the stock system.

## Flash

- The kernel names the chip `w25q128`. In its own table that name is JEDEC `ef 40 18`, 256 sectors of 64 KiB, with the 4 KiB erase flag. The ID bytes were
  not read from the chip: this kernel does not show them, and the start-up messages are gone from the log.
- So the chip supports 4 KiB erase but this kernel uses 64 KiB.
- **Answered by the lead, same day:** the option is off in the final `.config` of both the main and the rescue kernel (OpenWrt's generic configuration disables it), so Linux 6.12 uses
  64 KiB blocks too. The two fragments now say so explicitly. The question was: `CONFIG_MTD_SPI_NOR_USE_4K_SECTORS` is not set in `config-rescue` or `config-i29-trim`. If it ends up enabled, Linux will
  report 4 KiB sectors, normally too small for JFFS2 (general knowledge, not tested here). All partitions are 64 KiB aligned, so the layout itself is not affected.

## Watchdog and last reset

- Three `Hardware Watchdog for GRX500`. `watchdog0` is active: 30 s timeout, held by procd (PID 1), fed every 5 s. The two others are inactive. `nowayout=0`.
  The driver gives 5 s as the hardware maximum.
- **The reset-status register is `0x16000014`.** Found in the stock kernel: `grx500wdt_probe` calls `regmap_read(rcu, 0x14)`. The `0x10` in
  `lantiq,wdt-rcu = <0x10>` is the phandle of the RCU node, not an offset, as [`research/kernel-6.12/README.md`](../../research/kernel-6.12/README.md) had read it.
- Read once: `0x20000008`. Bit 31 (watchdog) is 0: **the last reset was not the watchdog**, which fits the `reboot` of 2026-12-14. At start-up the driver had
  read `0x72c00008`: other bits were cleared since. Their meaning is not documented here, so they are not decoded.
- A later version of the guard could read bit 31 to tell a frozen kernel from a power cut, now that a 6.12 watchdog driver exists (`soc/grx500_wdt.c`).

## Settings to carry over

Names and sizes only, no content read.

| Set | Files | Bytes |
|---|---:|---:|
| `etc/config/` | 25 | 30,961 |
| `etc/dropbear/` (host keys, `authorized_keys` of 1,144 bytes) | 4 | 2,122 |
| `etc/shadow`, `passwd`, `group` | 3 | 587 |
| `etc/uhttpd.crt`, `.key` | 2 | 644 |
| `etc/i29pro_*` files | 5 | 824 |
| `etc/i29pro_baseline/` | 8 | 18,198 |
| `etc/crontabs/root` | 1 | 618 |
| `etc/rc.local`, `etc/hosts` | 2 | 843 |
| **Total** | **50** | **54,797** |

- `root/.ssh` does not exist. The overlay holds about 3.8 MB of files, mostly `usr` (2.0 MB) and `www` (1.2 MB): software, not settings.
- **Size is not the problem, content is.** Several files describe Tenda or Intel software (`wireless_sdk`, `steerd`, `td_band_steer`, `ppa`, `uc`, `apmng`, `msgd`).
  Copying `etc/config` as it stands onto 6.12 is not a plan: a list of what to convert is needed.
- `etc/shadow` has mode 0775, readable by every local account. The migration must set it to 0600.

## Left for the owner: the button press (verdict 3; done on 2026-12-18)

1. Someone reads `0x16c00104` and `/sys/kernel/debug/gpio` in a loop over one SSH connection.
2. The owner holds the button **1 to 2 s**, then releases. **Never 8 s: that is the factory reset.**
3. Expected while held: bit 2 = 0, so `0x20000c10`, and `gpio-450 in lo`.
4. The release turns the green LED off, or on again: expected today. A second short press puts it back, and gives a second reading.

This proves the polarity under Linux. Verdicts 5 and 6 need the first guard start from RAM, with the UART.
