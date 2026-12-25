# Results of the bench session, 2026-12-18 evening

> **Archived on 2026-12-25.** Nothing here is a task or a state.

> **History (2026-12-21):** Record of the bench session of 2026-12-18 on Tenda's 4.9 system; the serial console was found on 2026-12-20 and 6.12 is now installed on the board. Current state: [ROADMAP.md](ROADMAP.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Run on the i29 on Friday 2026-12-18 between 19:30 and 20:05 (Paris), maintainer at the router, from the Mac, with the
scripts of [`BENCH_TESTS_2026-12-19.md`](BENCH_TESTS_2026-12-19.md) at `c11c562`. Router on Tenda's 4.9 kernel with the
Pro stack. **Nothing was written** to flash, U-Boot, `/etc` or `/overlay`. The router was powered off and on twice by
hand (parts C below). Raw outputs stay on the Mac in `~/Desktop/i29-dumps/bench-2026-12-18/` (they hold MAC addresses
of the home network).

| Part | Question | Result |
|---|---|---|
| A | Why LAN0 fell to 100 Mb/s | **The cable injector → i29 was faulty.** Replaced at about 19:43: `eth1` back to **1000 Mb/s full**, 0 error |
| A | Does LAN1 work, and is it `eth0_4` | **Yes.** Mac's USB-C adapter on LAN1: `eth0_4` carrier 1, **1000 Mb/s full**, the Mac's MAC learnt on `eth0_4` in `br-lan`, DHCP lease through it |
| D | Reset button, short presses | **Reads 0 when pressed**, as verdict 3 of [`ANTIBRICK_READONLY_2026-12-16.md`](ANTIBRICK_READONLY_2026-12-16.md) said |
| C | U-Boot on LAN1, listening only | No frame before Linux. Expected: U-Boot only answers |
| C | U-Boot on LAN1, with the recovery request | **U-Boot answered.** Gate G2's handshake is proven on the device |
| C | Full file over LAN1, `tenda_restore.py rehearse` | **Passed**: the whole 10.96 MB factory file fits in the window, **5.2 s of 15**. Nothing written |
| B | Serial console on `J1` | Not done (needs soldering) |
| D | 8 s press (factory reset) | Not done (optional) |

## Part A: cables and LAN1

- Snapshot at 19:32, before any change: `eth1` (LAN0) 100 Mb/s full, `carrier_changes` 3, 0 error; `eth0_4` (LAN1) no link.
- Only the first swap of the procedure was needed: the known-good cable between injector and LAN0 brought 1 Gb/s back. The injector and the switch port are gigabit. The old cable is set aside.
- LAN1, Linux running, LAN0 kept on the injector: link up at 1000 Mb/s full on both ends (adapter `AX88179A`, `en13` on the Mac). This settles the socket mapping of [`UART_AND_PORTS_2026-12-16.md`](UART_AND_PORTS_2026-12-16.md): **LAN0 (PoE) = `eth1`, LAN1 = `eth0_4`**, now seen, not deduced.
- The switch "error counters" printed by `link_check.sh snapshot` for `dev0` ports 8 to 15 are failed `ioctl` calls on ports that do not exist, not frame errors.

## Part D: the button, short presses

`button_watch.sh live 90`, three presses of under 1 s, about 5 s apart (19:51:26, 19:51:36, 19:51:42):

| State | Register `0x20000c1x` | Bit 2 | debugfs |
|---|---|---|---|
| Released | `0x20000c14` / `0x20000c1c` | 1 | `hi` |
| Pressed | `0x20000c10` / `0x20000c18` | **0** | **`lo`** |

(Bit 3 is the green LED, set when it is off.) At each release `i29-button` logged `Short press: LEDs ON/OFF` and the green LED toggled (`led_stealth` mode). This holds condition 11 of [`FIRST_FLASH_6.12.md`](../guides/FIRST_FLASH_6.12.md).

## Part C: U-Boot's network recovery on LAN1

Mac on LAN1, LAN0 on the injector (PoE), the injector's power cut 10 s then restored while the tool ran.

1. **Listen only** (`uboot_lan1.sh listen en13 90`, 19:55): no frame from the i29 until Linux, whose first frames (IPv6 MLD, then ARP) came at 19:57:06. U-Boot sends nothing by itself.
2. **Recovery request** (`uboot_lan1.sh probe en13 90`, 19:58:43): after **244 requests, 26.3 s** after the start of the tool, the i29's MAC answered:
   ```
   et=0x5151 type=0x0d cnt=0 len=60   payload "TENDA_UPGRADE"
   ```
   No data frame (EtherType `0x5252`) was sent. The i29 then stayed in U-Boot, off the network (SSH: host down), as [`UBOOT_RECOVERY_G2.md`](../guides/UBOOT_RECOVERY_G2.md) predicted. A manual power cycle at about 20:00 gave a normal start: up at 20:01, both sockets at 1 Gb/s, `/overlay` intact, both Wi-Fi radios up, `/pro/` answering 200.

**What this proves:** U-Boot's Tenda upgrade listener runs on LAN1 (`eth0_4`) at power-on, without the serial console, and a request alone does nothing to the flash. **What it does not:** a full transfer and write of an image (condition 4 of [`FIRST_FLASH_6.12.md`](../guides/FIRST_FLASH_6.12.md)). G2 is not "held" until that is done once with the factory image.

### Rehearsal of the full transfer (19:16)

`sudo python3 -I tools/tenda_restore.py rehearse en13 "US_i29V1.0in_V1.0.0.8(1975)ORIG.bin" --mac 58:d9:d5:xx:xx:xx`, started before the power cut, then a manual power cycle. The tool printed `REHEARSAL PASSED: the whole file fits in the window (5.2 s of 15). Nothing was written.` First run of the tool on the real board and on macOS.

The i29 runs the maintainer's own modified image, which must **not** be replaced by the factory one; the factory file was used only because `rehearse` stops before the last piece. Checked after the restart: `uboot`, `ubootconfigA/B`, `calibration`, `kernel` and `res` read back byte-identical to the 16:31 backup; the `rootfs` squashfs is unchanged (one 64 KiB block of the JFFS2 area after it differs, ordinary activity); `rootfs_data` differs, as a live overlay does. Links 1 Gb/s, both radios up, `/pro/` 200.

Not tested: `write` (the erase and the last piece). It stays out of scope.

## Fixed during the session

`button_watch.sh start` and `link_check.sh start` printed a pid but the recorder never ran: BusyBox on the i29 has no
`nohup`. Both now ignore SIGHUP in a subshell; tested on the router with 10 s runs (`94ed5c6`). The results above come
from `link_check.sh snapshot`, direct `sysfs` reads and `button_watch.sh live`, which were not affected.

## Still to do

- Part B: **done on 2026-12-20**: TX is the pad next to the square 3.3 V pad ([§15](../reference/HW_FINDINGS_2026-12-20.md#15-verified-uart-j1-pinout--b1-u-boot-register-diff)), and the console works both ways.
- Part D, optional: the 8 s press, only with a `READY` backup of the same day and the restore hour available.
