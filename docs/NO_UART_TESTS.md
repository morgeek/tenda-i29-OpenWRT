# Tests without the serial console, on the running i29

State: 2026-12-18. For the agent that reaches the i29 over the network while the serial console is not found yet, the
router on its current homemade firmware (Tenda's 4.9 kernel and the Pro stack). Asked by the maintainer: **if anything goes
wrong, a restart puts everything back.**

## The rule

Allowed:
- reading: files, `/sys`, `/proc`, registers with Tenda's `/usr/sbin/mem -d` (display, never `-w`);
- changing what the running kernel keeps in RAM only (here: the CPU frequency limits), put back at the end;
- a restart, or a power cut and restart by hand;
- on the LAN1 cable, only the type 1 request of `tools/tenda_probe.py` (no data).

Never, until the serial console works both ways: anything that writes the flash or U-Boot's settings (`mtd`, `sysupgrade`,
`fw_setenv`, `firstboot`, `jffs2reset`, `i29-install`, `tenda_restore.py rehearse` or `write`), `uci commit`, `mem -w`,
the reset button held 8 s (factory reset: a restart does not bring the settings back), changes to `/etc` or `/overlay`.

Results go to the Mac, in `I29_OUT` (default `~/Desktop/i29-dumps/weekend-2026-12-19`), never into the repository.

## In this order

| # | Test | Command (on the Mac) | Time | Hands needed | What it gives the project |
|---|---|---|---|---|---|
| 0 | Full backup, if none from today | `tools/hwtest/full_backup.sh` ([bench §1](BENCH_TESTS_2026-12-19.md#1-saturday-morning-full-backup-about-5-min)) | 5 min | no | Condition 1 of the [first installation](FIRST_FLASH_6.12.md) |
| 1 | Clock and temperature registers, read-only | `tools/hwtest/clock_probe.sh read` | 15 s | no | Checks the temperature formula of the 6.12 image against Tenda's own value; the clock registers the 6.12 kernel assumes |
| 2 | The CPU at 800, 600, 150 MHz | `tools/hwtest/clock_probe.sh speeds` | under 1 min | no | Proves on the chip the register values the 6.12 CPU frequency driver writes (2, 3, 9 in bits 12-15, nothing else changes) |
| 3 | Reset button, short presses only | `tools/hwtest/button_watch.sh` ([bench §3](BENCH_TESTS_2026-12-19.md#3-part-d-first-half-the-button-short-presses-10-min)) | 10 min | someone presses, **under 3 s** | Condition 11: the guard and the rescue system read this button |
| 4 | U-Boot's network recovery answers on LAN1 | `tools/hwtest/uboot_lan1.sh probe <adapter> 90` ([bench §4.4](BENCH_TESTS_2026-12-19.md#44-power-on-with-the-recovery-request)), Mac on LAN1 with its USB-C adapter, then power on | 5 min | someone powers off and on | **Gate G2's missing piece**: a way back to Tenda's system by cable alone, without the serial console |

**If test 2 is stopped half-way** (connection lost): the Pro stack's health guard puts the `/pro/` CPU profile back within
5 minutes, or restart the router. **If test 4 gets an answer**, U-Boot then waits for data that never comes: cut the power
and put it back, Tenda's system starts as usual.

## What to send back

- `clock/read.txt`, `clock/speeds.txt` and the output of `tools/hwtest/clock_probe.sh report`. Expected: the verdict
  `as the 6.12 driver expects`, and the two temperatures within 2 C. If not, nothing is wrong on the router: the 6.12
  driver or formula must change, and the files say how.
- The button log, as in the bench procedure.
- `uboot-lan1/` and the line printed by the probe: `U-Boot ANSWERED on LAN1`, or not.

## Left out on purpose

- [Bench §4.5](BENCH_TESTS_2026-12-19.md#45-power-on-with-the-whole-file-but-not-its-last-piece-part-e) (`rehearse`): it
  sends the whole firmware into U-Boot's memory. The emulator says U-Boot writes nothing without the last piece, but if the
  real U-Boot did otherwise, a restart would not repair it. Only once the serial console works.
- Starting Linux 6.12: without the serial console, there is no way. Tenda's kernel has no `kexec`
  ([2026-12-16](LIVE_READONLY_2026-12-16.md)).
