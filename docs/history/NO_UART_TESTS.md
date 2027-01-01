# Tests without the serial console, on the running i29

> **Archived on 2026-12-25.** Nothing here is a task or a state. Its rule is in [`AGENTS.md`](../../AGENTS.md#1-never); it applies when the serial console does not work.

> **History (2026-12-21):** the restart-safe tests for an i29 on Tenda's 4.9 system without a serial console (2026-12-18/19). This i29 now has a working console and runs 6.12; the scripts (`tools/hwtest/`) still fit an i29 on Tenda's system. `tools/ram_trial.sh` (test 8) is only on the branch `legacy`. Current state: [STATUS.md](../STATUS.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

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

**Results of 2026-12-18** (tests 0 to 3 and 5 to 7; what follows was written before them): [`NO_UART_RESULTS_2026-12-18.md`](NO_UART_RESULTS_2026-12-18.md).

Results go to the Mac, in `I29_OUT` (default `~/Desktop/i29-dumps/weekend-2026-12-19`), never into the repository.

## In this order

| # | Test | Command (on the Mac) | Time | Hands needed | What it gives the project |
|---|---|---|---|---|---|
| 0 | Full backup, if none from today | `tools/hwtest/full_backup.sh` ([bench §1](BENCH_TESTS_2026-12-19.md#1-saturday-morning-full-backup-about-5-min)) | 5 min | no | Condition 1 of the [first installation](../guides/FIRST_FLASH_6.12.md) |
| 1 | Clock and temperature registers, read-only | `tools/hwtest/clock_probe.sh read` | 15 s | no | Checks the temperature formula of the 6.12 image against Tenda's own value; the clock registers the 6.12 kernel assumes |
| 2 | The CPU at 800, 600, 150 MHz | `tools/hwtest/clock_probe.sh speeds` | under 1 min | no | Proves on the chip the register values the 6.12 CPU frequency driver writes (2, 3, 9 in bits 12-15, nothing else changes) |
| 3 | Reset button, short presses only | `tools/hwtest/button_watch.sh` ([bench §3](BENCH_TESTS_2026-12-19.md#3-part-d-first-half-the-button-short-presses-10-min)) | 10 min | someone presses, **under 3 s** | Condition 11: the guard and the rescue system read this button |
| 4 | The installer of the 6.12 image, `check` only, on this router | Below | 10 min | no | The one step of the installation that can be proven without the serial console: the real program on the real kernel, the flash layout it expects, the U-Boot the boot guard was built for |
| 5 | U-Boot's network recovery answers on LAN1. **Needs a cable from the Mac to LAN1** | `tools/hwtest/uboot_lan1.sh probe <adapter> 90` ([bench §4.4](BENCH_TESTS_2026-12-19.md#44-power-on-with-the-recovery-request)), Mac on LAN1 with its USB-C adapter, then power on | 5 min | someone plugs the cable, then powers off and on (LAN0 is the PoE power) | **Gate G2's missing piece**: a way back to Tenda's system by cable alone, without the serial console |
| 6 | The Ethernet switch at work, read-only (N7) | `tools/hwtest/switch_probe.sh read --mask` ([Test 6](#test-6-switch-reference-n7)) | about 30 s | no | A reference of what Tenda's system sees on the switch (links, MAC table, counters, interrupts, pins, clocks) to compare with the 6.12 Ethernet |
| 7 | Identification registers of the chip, read-only | `tools/hwtest/soc_ids.sh read` ([Test 7](#test-7-identification-registers)) | a few seconds | no | The real values that the emulated start of 6.12 still assumes (Coherence Manager, GIC, timer routing, chip id), the pins of the right switch's management bus (N1), the clock gates (K3) |
| 8 | MQTT link to Home Assistant, **in RAM only** (maintainer's choice of 2026-12-18) | `ram_trial.sh start 2`, `3`, then `7 --artifacts DIR` ([Test 8](#test-8-mqtt-link-to-home-assistant-in-ram)) | 15 min | someone creates the `i29` login in the Mosquitto add-on and types its password in `/pro/` | Home Assistant receives the i29 before the 6.12 image; proves the daemon on the real router |
| 9 | Memory of Tenda's idle daemons, and what stopping them gives (plan A, maintainer's choice of 2026-12-19) | `tools/hwtest/daemon_mem.sh read`, then `stop` | 1 min, then 5 min of watching | no | Which Tenda services still run and what they cost in RAM, before deciding whether to switch them off for good (that would write `/etc`: separate OK). `kill` only; stops at the first change of the Wi-Fi (hostapd processes, steerd, msgd, interfaces) or of the gateway ping; a restart brings everything back |

### Test 8: MQTT link to Home Assistant, in RAM

`tools/ram_trial.sh` (on the router, from a copy of the repository in `/tmp/pro`) binds the new files over the old ones
from RAM and replaces `/etc` by a RAM copy first, so the `/pro/` settings and their `uci commit` stay in RAM: **the flash,
`/etc` and `/overlay` are not written**, and a restart (or `ram_trial.sh revert`) puts the router back as it was. Block 2
brings the `/pro/` page with its *Home Assistant* tab, block 3 the rpcd methods, block 7 the static `i29-mqttd` from the
CI artifact `i29-mqttd-stock-mips_mips32` (`tools/build_mqttd_stock.sh`), its init script and its config, off.

```sh
sh /tmp/pro/tools/ram_trial.sh start 2 --apply
sh /tmp/pro/tools/ram_trial.sh start 3 --apply
sh /tmp/pro/tools/ram_trial.sh start 7 --apply --artifacts /tmp/mqttd-artifact
sh /tmp/pro/tools/ram_trial.sh status        # must say: no file of /overlay changed
```

Then in `/pro/`, tab *Home Assistant*: broker address, login `i29`, password (typed there by the maintainer only), *Test
connection*, then the main switch. In the Mosquitto add-on, the `i29` login needs `readwrite i29/#`, `write homeassistant/#`,
`read homeassistant/status`. Commands stay as set in `/pro/` (reboot and block off).

To stop: *Remove from Home Assistant* in `/pro/` (the entities disappear from HA), then `ram_trial.sh revert`, or a restart
(the entities then stay in HA as unavailable until removed there). The permanent installation waits for the serial
console, like any write to the flash.

Proven before: the same binary built on the PC against a real Mosquitto broker and ubusd (`tests/integration/mqttd_it.sh`),
block 7 on a fake root (`tests/test_ram_trial.py`). The MIPS build is checked by the CI (static, no MIPS16). Not run in the
router virtual machine.

### Test 4: the installer, check only

`i29-install check` opens the flash partitions **read-only** and stops after its checks: the file and its SHA-256, the
factory layout (names, offsets, sizes, 64 KiB blocks of `kernel`, `rootfs`, `rootfs_data`), and the SHA-256 of U-Boot
against the one the boot guard was built and emulated for. The `write` mode is never typed here. On the Mac, with a CI
artifact `xrx500-6.12-i29-trim-research` of a green run, `FACTORY.bin` and `UNLOCKED.bin`
([preparation](FIRST_INSTALLATION_2026-12-20.md#3-prepare-the-files-the-day-before)):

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
`test_install_vm.py`, both run by hand); not on the i29 when this was written, where `i29-install` ran on 2026-12-20.

### Test 6: switch reference (N7)

**Done on 2026-12-18**, with the maintainer's OK ([results](NO_UART_RESULTS_2026-12-18.md)). Task N7 of
[FIRST_BOOT_ODDS_6.12.md](FIRST_BOOT_ODDS_6.12.md): a reference of the Ethernet switch at work on Tenda's system, like
the Wi-Fi one, so that the 6.12 Ethernet can be compared with it. Written and tested offline only (fake `switch_cli`,
fake `/sys`, `tests/test_hwtest.py`).

**Only commands that read.** Nothing is written to flash, `/etc`, `/overlay` or a register. No `uci commit`, no counter
is cleared, no `switch_cli` command that sets, adds, removes or clears anything. The `*_GET` and `*_READ` names were found
in the strings of Tenda's own `switch_cli` (read from the factory image on the Mac, nothing copied into Git); every
line with its arguments has already run on this router on 2026-12-16
([fixtures](https://github.com/morgeek/tenda-i29-OpenWRT/tree/legacy/tests/fixtures/stock-2026-12-16/2-gswip)). `GSW_MDIO_DATA_READ`, `GSW_REGISTER_GET` and
`GSW_DEBUG_RMON_PORT_GET` are left out on purpose: the first two read the chip's own registers (some bits clear when
read), and the third needs arguments we do not know (it printed an error on 2026-12-16).

To see the exact list before anything runs (it connects to nothing, it only prints):

```sh
tools/hwtest/switch_probe.sh list
```

The commands, run once on the router through one SSH connection (`sh -s`), in this order. Each is printed before its output;
a missing tool is noted and the run goes on:

1. `date`, `cat /proc/uptime`
2. For `dev=0` (left switch) and `dev=1` (right switch) of `switch_cli`:
   - one command each, no argument: `GSW_VERSION_GET`, `GSW_CAP_GET`, `GSW_CFG_GET`, `GSW_CPU_PORT_CFG_GET`,
     `GSW_MDIO_CFG_GET`, `GSW_MONITOR_PORT_CFG_GET`, `GSW_MULTICAST_SNOOP_CFG_GET`, `GSW_PMAC_GLBL_CFG_GET`,
     `GSW_QOS_FLOWCTRL_CFG_GET`, `GSW_QOS_STORM_CFG_GET`, `GSW_QOS_WRED_CFG_GET`, `GSW_SVLAN_CFG_GET`,
     `GSW_TRUNKING_CFG_GET`, `GSW_VLAN_PORT_MEMBER_READ`, `GSW_MAC_TABLE_ENTRY_READ` (the MAC table),
     `GSW_MULTICAST_TABLE_ENTRY_READ`, `GSW_MULTICAST_ROUTER_PORT_READ`
   - `GSW_VLAN_ID_GET nVId=<v>` for v in 0 1 2 3 4 5 10 20 100
   - for ports 0 to 15: `GSW_PORT_CFG_GET`, `GSW_PORT_LINK_CFG_GET` (link and speed), `GSW_RMON_PORT_GET` (the counters),
     `GSW_STP_PORT_CFG_GET`, `GSW_VLAN_PORT_CFG_GET`, `GSW_QOS_PORT_CFG_GET`, each with `nPortId=<p>`
3. `dmesg`, filtered with `grep -iE 'gsw|eth|phy|xrx500|pae|ppa|mdio|gphy|link is'`
4. `cat /proc/interrupts`, a 10 s wait, `cat /proc/interrupts` again
5. `ip -d link`, `cat /proc/net/dev`
6. For each `eth*` interface: `ethtool <if>`, `ethtool -i <if>`, `ethtool -S <if>`, `ethtool -k <if>`, `ethtool -a <if>`
   (show options only, no setting)
7. If debugfs is mounted: `cat` of `/sys/kernel/debug/pinctrl/*/pinmux-pins`, `/sys/kernel/debug/gpio`,
   `/sys/kernel/debug/clk/clk_summary` (read only; a missing file is only noted)

Expected duration: about 30 s (about 250 short `switch_cli` calls and the one 10 s wait). The `switch_cli` part is the
read of 2026-12-16 again, which ran without trouble; what is new is items 3 to 7.

**What a restart undoes:** nothing is written anywhere, so there is nothing to undo. If the connection drops, the script
stops by itself; nothing is left running and no file is left on the router (the commands go in by `sh -s`, not as a file).

Run it with `--mask`, so that every MAC address is cut down to `xx:xx:xx:xx:xx:LL` (last byte kept, on the Mac, before
anything is shown or saved):

```sh
tools/hwtest/switch_probe.sh read --mask
```

The report is saved in `$I29_OUT/eth/read.txt`, outside the repository. After a look for anything private (an IP address
outside the LAN, a name), the masked report is copied to `tests/fixtures/stock-eth-<date>/`. A report made without `--mask`
never goes into Git. Two different MAC addresses with the same last byte look alike after masking; that is accepted.

### Test 7: identification registers

Twenty-one 32-bit reads with Tenda's `/usr/sbin/mem -d` (display, never `-w`), the way the registers of 2026-12-16 were
read: the Coherence Manager's configuration, revision and bases, the GIC's configuration and what it can route, the
chip id, the function of pins 32, 33, 42 and 43 (N1), and the state of the clock gates (K3). These registers describe the chip and what U-Boot set up; none is a status, pending or counter register, so
none changes when read. Nothing is written: a restart has nothing to undo. Run on the i29 on 2026-12-18, after tests offline (fake `mem`
that refuses anything but `-d`, `tests/test_hwtest.py`).

```sh
tools/hwtest/soc_ids.sh list     # the 21 commands, runs nothing
tools/hwtest/soc_ids.sh read     # saves $I29_OUT/soc/read.txt
```

On the PC, the emulator then uses the real values and prints those that differ from its model:
`python3 tools/emu_kernel_start.py IMAGE System.map --ids $I29_OUT/soc/read.txt`
([what it changes](../reference/KERNEL_START_EMULATION.md#what-the-model-answers-in-place-of-the-chip)).

**If test 2 is stopped half-way** (connection lost): the Pro stack's health guard puts the `/pro/` CPU profile back within
5 minutes, or restart the router. **If test 5 gets an answer**, U-Boot then waits for data that never comes: cut the power
and put it back, Tenda's system starts as usual.

## What to send back

- `clock/read.txt`, `clock/speeds.txt` and the output of `tools/hwtest/clock_probe.sh report`. Expected: the verdict
  `as the 6.12 driver expects`, and the two temperatures within 2 C. If not, nothing is wrong on the router: the 6.12
  driver or formula must change, and the files say how.
- The button log, as in the bench procedure.
- The full output of test 4, and the two `free`.
- Test 6: `eth/read.txt` made with `--mask`.
- `soc/read.txt` of test 7.
- `uboot-lan1/` and the line printed by the probe: `U-Boot ANSWERED on LAN1`, or not.

## Left out on purpose

- [Bench §4.5](BENCH_TESTS_2026-12-19.md#45-power-on-with-the-whole-file-but-not-its-last-piece-part-e) (`rehearse`): it
  sends the whole firmware into U-Boot's memory. The emulator says U-Boot writes nothing without the last piece, but if the
  real U-Boot did otherwise, a restart would not repair it. Only once the serial console works. (Done on 2026-12-18 with the maintainer, nothing was written: [results](BENCH_RESULTS_2026-12-18.md#part-c-u-boots-network-recovery-on-lan1).)
- Starting Linux 6.12: without the serial console, there is no way. Tenda's kernel has no `kexec`
  ([2026-12-16](LIVE_READONLY_2026-12-16.md)).

### Test 9 result (2026-12-19, 09:23 Paris)

Of the 11 default candidates, **10 were not running** (stopped earlier by `--debloat`). The only one, `td_client_ip`
(TCP 127.0.0.1:10062, UDP 67), held 628 KiB RSS / 259 KiB PSS and was **respawned by procd within 10 s**: switching it
off would need `/etc/init.d/td_client_ip disable` (a write to `/etc`). Free memory 30.3 MiB before, 30.5 MiB 5 min after,
of 121.7 MiB: no measurable gain. Both hostapd kept their PIDs, wlan0/wlan2 up, gateway answering. The 25 largest
processes total about 8.4 MiB PSS (hostapd ×2 1.8, uhttpd 0.9, rpcd 0.7, i29prod 0.6, i29-mqttd 0.6, steerd 0.5).
`/etc/sh/ap_watchdog.sh` only watches LAN0 reception (bounces the port, never restarts the router). Raw files on the Mac
(`~/Desktop/i29-dumps/weekend-2026-12-19/daemon-mem/`). Fixed after this run: the client count (hostapd here refuses
`ALL_STA`; now `iw station dump`) and the PSS sort (busybox `sort -k` ignored; now sorted on the Mac).
