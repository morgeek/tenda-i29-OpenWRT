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
| 4 | The installer of the 6.12 image, `check` only, on this router | Below | 10 min | no | The one step of the installation that can be proven without the serial console: the real program on the real kernel, the flash layout it expects, the U-Boot the boot guard was built for |
| 5 | U-Boot's network recovery answers on LAN1. **Needs a cable from the Mac to LAN1**: none on 2026-12-18 | `tools/hwtest/uboot_lan1.sh probe <adapter> 90` ([bench §4.4](BENCH_TESTS_2026-12-19.md#44-power-on-with-the-recovery-request)), Mac on LAN1 with its USB-C adapter, then power on | 5 min | someone plugs the cable, then powers off and on (LAN0 is the PoE power) | **Gate G2's missing piece**: a way back to Tenda's system by cable alone, without the serial console |

### Test 4: the installer, check only

`i29-install check` opens the flash partitions **read-only** and stops after its checks: the file and its SHA-256, the
factory layout (names, offsets, sizes, 64 KiB blocks of `kernel`, `rootfs`, `rootfs_data`), and the SHA-256 of U-Boot
against the one the boot guard was built and emulated for. The `write` mode is never typed here. On the Mac, with a CI
artifact `xrx500-6.12-i29-trim-research` of a green run, `FACTORY.bin` and `UNLOCKED.bin`
([preparation](FIRST_FLASH_6.12.md#3-prepare-the-files-the-day-before)):

```sh
python3 tools/i29_prepare_install.py ARTIFACT_FOLDER FACTORY.bin UNLOCKED.bin ~/i29-install   # prints the SHA-256
ssh i29 'free' ; ssh i29 'cat > /tmp/i29-full.img' < ~/i29-install/i29-full.img ; ssh i29 'cat > /tmp/i29-install' < ~/i29-install/i29-install
ssh i29 'free; chmod 755 /tmp/i29-install && /tmp/i29-install check /tmp/i29-full.img <SHA-256>; rm -f /tmp/i29-full.img /tmp/i29-install; free'
```

Expected: `Check passed. Nothing was written.` Anything else is a finding to send back, not a fault on the router:
`not the factory flash layout`, `partition at another place` or a U-Boot checksum refusal mean the installation would
refuse this router as it is, and why. The two files take about the size of the image in RAM: below 20 MiB of `free`
memory afterwards, remove them and restart before going on.
Already run on virtual machines with Tenda's own system and layout (`antibrick/test_install_tenda_vm.py`,
`test_install_vm.py`, both in CI); never on the i29.

**If test 2 is stopped half-way** (connection lost): the Pro stack's health guard puts the `/pro/` CPU profile back within
5 minutes, or restart the router. **If test 5 gets an answer**, U-Boot then waits for data that never comes: cut the power
and put it back, Tenda's system starts as usual.

## What to send back

- `clock/read.txt`, `clock/speeds.txt` and the output of `tools/hwtest/clock_probe.sh report`. Expected: the verdict
  `as the 6.12 driver expects`, and the two temperatures within 2 C. If not, nothing is wrong on the router: the 6.12
  driver or formula must change, and the files say how.
- The button log, as in the bench procedure.
- The full output of test 4, and the two `free`.
- `uboot-lan1/` and the line printed by the probe: `U-Boot ANSWERED on LAN1`, or not.

## Left out on purpose

- [Bench §4.5](BENCH_TESTS_2026-12-19.md#45-power-on-with-the-whole-file-but-not-its-last-piece-part-e) (`rehearse`): it
  sends the whole firmware into U-Boot's memory. The emulator says U-Boot writes nothing without the last piece, but if the
  real U-Boot did otherwise, a restart would not repair it. Only once the serial console works.
- Starting Linux 6.12: without the serial console, there is no way. Tenda's kernel has no `kexec`
  ([2026-12-16](LIVE_READONLY_2026-12-16.md)).
