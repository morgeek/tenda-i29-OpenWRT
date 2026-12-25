# Bench tests of 19-20 December 2026

> **History (2026-12-21):** Procedure for the 19-20 December bench tests on Tenda's 4.9 system; its questions were answered on 2026-12-18 to 20 and the board now runs 6.12. Current state: [STATUS.md](../STATUS.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Step-by-step procedure for the maintainer at the router, with the scripts of [`tools/hwtest/`](../../tools/hwtest). It covers six open questions, in the order of steps 1 to 3 of [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md), plus two reads that only the router can give:

| # | Question | Today | Tool |
|---|---|---|---|
| A | Why LAN0 fell from 1 Gb/s to 100 Mb/s, and does LAN1 work | 100 Mb/s since 2026-12-16; LAN1 never plugged | `link_check.sh`, `uboot_lan1.sh link` |
| B | The serial console on `J1` | pads numbered from the `J1` marking: 1 = GND, 4 = 3.3 V; TX is 2 or 3; only noise so far. *Found 2026-12-20: by position, GND next to the `J1` marking, 3.3 V = the square pad at the other end, TX next to the square pad, RX next to GND ([§15](../reference/HW_FINDINGS_2026-12-20.md#15-verified-uart-j1-pinout--b1-u-boot-register-diff))* | `uart_capture.py`, `uart_check.py` |
| C | Does U-Boot answer the Tenda recovery request on LAN1 (gate G2) | static analysis and emulation only | `uboot_lan1.sh listen/probe` |
| D | The reset button: pressed level, short press, 8 s factory reset | pressed level not seen; 8 s read from the code | `button_watch.sh`, `full_backup.sh` |
| E | Does U-Boot receive a whole factory file over LAN1, in time (gate G2, without writing) | emulation only; the macOS side of the sender never ran | `tenda_restore.py rehearse` |
| F | After a cold start: SSH limit in place, SSH on IPv4 only, and Tenda's Wi-Fi as it works (T38) | `i29_ratelimit` missing after a restart on the virtual machine; T31 never restarted on the i29; T38 never taken | `verify_on_device.sh`, reads of part 5 |

**Nothing here writes flash or a register.** The scripts read sysfs, debugfs, `mem -d`, `switch_cli *_GET` and `/dev/mtdNro`, and keep their logs in the router's `/tmp` (RAM). `uboot_lan1.sh probe` sends only the type 1 request of `tools/tenda_probe.py`, which carries no data. `tenda_restore.py rehearse` sends the file into U-Boot's memory but never its last piece, so U-Boot never erases. The one step that changes the router is the optional 8 s press of part D, last of all.

Results go to `~/Desktop/i29-dumps/weekend-2026-12-19/` (change with `I29_OUT`). The scripts refuse a folder inside a git repository: backups and boot logs hold passwords and keys.

## 0. Before Saturday (on the Mac)

1. Update the clone and use `fix/audit-p0`: `cd ~/Downloads/i29/tenda-i29-telnet && git fetch && git checkout fix/audit-p0 && git pull --ff-only`. It has these scripts, the UART capture tool, and corrections made since.
2. `ssh i29 true` must work (alias in `~/.ssh/config`). Otherwise: `export I29_TARGET=root@192.168.1.7 I29_KEY=~/.ssh/id_rsa_i29`.
3. Plug the USB-C Ethernet adapter, then `networksetup -listallhardwareports`: note its device (`en5`, `en7`...). Below it is `enX`.
4. Plug the Pico 2: `ls /dev/cu.usbmodem*` must show one port. Self-test: touch its RX (GP5) and GND wires together while running `python3 tools/uart_capture.py -o ~/Desktop/i29-dumps/weekend-2026-12-19 -t 10`: a few bytes must arrive.
5. The factory file `US_i29V1.0in_V1.0.0.8(1975)` on the Mac, outside the repository: `python3 tools/tenda_restore.py check FACTORY.bin` must recognise it (it compares its SHA-256). It is the file `rehearse` sends in part 4.5.
6. Have at hand: soldering iron, 4-pin header or thin wires, multimeter, one known-good Cat 5e/6 cable, a second cable, a USB key for the backup copy.

## 1. Saturday morning: full backup (about 5 min)

With everything working as it is now:

```sh
tools/hwtest/full_backup.sh
```

It saves `/overlay` (with `overlay_guard.sh backup`), the whole `/etc` as the system sees it, and every flash partition read twice and checked against a SHA-256 computed on the router. The last line must be **`READY`**. Copy the folder to the USB key or the NAS.

## 2. Part A: cables (about 45 min)

**The Mac must reach the i29 over the i29's own Wi-Fi** during this part, not through the cable under test. The watcher runs on the router, so it keeps recording while a cable is out.

1. `tools/hwtest/link_check.sh snapshot`: today's state, with a verdict per socket and any non-zero error counter of the switches.
2. `tools/hwtest/link_check.sh start 2700` (45 min of recording).
3. Change one part at a time. After each change, wait 30 s, note the time and the LEDs of the switch port:
   1. cable injector → i29 (LAN0), replaced by the known-good cable;
   2. cable switch → injector;
   3. the injector itself, if a spare exists. **Read its label**: a "10/100" injector, or a passive one that uses pairs 4-5 and 7-8 for power, can never give 1 Gb/s. Gigabit needs all four pairs.
   4. Try another port of the switch.
4. **LAN1, with Linux running.** Plug the Mac's adapter into LAN1, LAN0 staying on the injector:
   ```sh
   tools/hwtest/uboot_lan1.sh link enX
   tools/hwtest/link_check.sh snapshot
   ```
   Expected: the adapter shows `status: active`, frames from the i29 arrive, and the snapshot reads `eth0_4 carrier=1`. This proves LAN1 = `eth0_4`, so far only deduced. LAN1 is in the bridge `br-lan`: the Mac then sees the home network through it, which is harmless (the Mac does not bridge).
5. `tools/hwtest/link_check.sh fetch`: every change of link, speed and error count, and a summary per socket.

| Result | Meaning |
|---|---|
| 1000 Mb/s back after one swap | That part was faulty: keep it out |
| 100 Mb/s whatever the cable | The injector or the switch port is 10/100, or a connector of the i29 has a bad pair |
| `carrier_changes` goes up with no hand on the cables | Loose contact, most likely in a connector |
| Error counters rise | Bad pair, still linked: replace the cable |

## 3. Part D, first half: the button, short presses (10 min)

```sh
tools/hwtest/button_watch.sh check        # must say OK: register bit 2 = 1 and debugfs "hi"
tools/hwtest/button_watch.sh start 120
```

Then, **with a watch**: hold the button 1 to 2 s, release, wait 5 s, hold 1 to 2 s again. **Never more than 3 s.** Then `tools/hwtest/button_watch.sh fetch`.

Expected: two presses of 1 to 2 s, register `0x20000c10` while pressed (bit 2 = 0), debugfs `lo`, the green LED toggled at each release (`led_stealth` mode). That proves verdict 3 of [`ANTIBRICK_READONLY_2026-12-16.md`](ANTIBRICK_READONLY_2026-12-16.md): the button reads 0 when pressed.

## 4. Parts B and C together: one power-on, two recordings

One cold boot can give the U-Boot log on the serial line and the U-Boot behaviour on LAN1 at the same time.

### 4.1 Find TX (router powered, case open)

> **Numbering (2026-12-21):** in this part "pad 1" is the pad **next to the `J1` marking** (GND), as on 2026-12-16. The
> verified pinout numbers the pads the other way (pad 1 = the square one = 3.3 V): [`HW_FINDINGS_2026-12-20.md`](../reference/HW_FINDINGS_2026-12-20.md#15-verified-uart-j1-pinout--b1-u-boot-register-diff).

1. Multimeter in DC volts, black probe on pad 1 (GND).
2. Red probe on pad 2, cut and restore the power: the pad whose voltage **flickers during the first 20 s** is TX (it idles at about 3.3 V and drops while sending). Repeat on pad 3.
3. If neither moves, the serial output may not be wired on the board: note it and skip to 4.3 without the UART.

### 4.2 Wire the UART

1. Power **off** (unplug the injector).
2. Solder a header or three wires on `J1`: pad 1 (GND) and the TX pad found above. **Nothing on pad 4 (3.3 V).** Solder the Pico side too.
3. Pico 2: pin 3 (GND) to pad 1, **GP5 (RX, pin 7) to the i29's TX**. Leave GP4 (TX) unconnected: ESC sent during the countdown stops the boot.

### 4.3 Power-on, listening only

Terminal 1 (serial):
```sh
python3 tools/uart_capture.py -o ~/Desktop/i29-dumps/weekend-2026-12-19 -q 60 -m 3000
```
Terminal 2 (LAN1, Mac adapter in LAN1, LAN0 on the injector):
```sh
tools/hwtest/uboot_lan1.sh listen enX 90
```
Then plug the injector's power in. When both have ended:
```sh
python3 tools/hwtest/uart_check.py ~/Desktop/i29-dumps/weekend-2026-12-19/uart-*.log
```

- `TEXT`: the serial console works. Look for the U-Boot banner, the 5 s countdown and any Tenda upgrade message.
- `NOISE`: a wire is not held; `EMPTY`: the RX wire is on the wrong pad; `WRONG_SPEED`: see the advice it prints.
- The LAN1 recording shows when the i29's MAC first appears after power-on: under U-Boot (early, few frames) or only once Linux is up.

### 4.4 Power-on with the recovery request

Power off. Same two terminals, but on the LAN1 side:
```sh
tools/hwtest/uboot_lan1.sh probe enX 90
```
then power on. The tool sends the type 1 request every 0.2 s and stops at the first answer.

| Result | Meaning | Then |
|---|---|---|
| `U-Boot ANSWERED on LAN1` | **Gate G2 handshake proven.** U-Boot waits for data that never comes | **Cut and restore the power by hand.** Linux then boots normally |
| Linux frames only, no answer | U-Boot does not listen there, or the window was missed (the adapter's link can take 2 to 3 s to come up) | Try once more. Then stop and keep the files |
| Nothing at all | No link on LAN1 | Back to part A, step 4 |

U-Boot's code writes flash only after data frames (EtherType `0x5252`) and a final "success" frame. The tool cannot build either; the emulation found no flash write on a request alone ([`UBOOT_RECOVERY_G2.md`](../guides/UBOOT_RECOVERY_G2.md)).

### 4.5 Power-on with the whole file, but not its last piece (part E)

Only if 4.4 gave `U-Boot ANSWERED`. Same cable in LAN1, injector in LAN0. Power off, then on the Mac:
```sh
sudo python3 -I tools/tenda_restore.py rehearse enX FACTORY.bin 2>&1 | tee ~/Desktop/i29-dumps/weekend-2026-12-19/rehearse.log
```
then power on. It lets the first 15 s window pass, sends the file at full speed, checks that U-Boot counts every piece, keeps back the last one, and prints how long the transfer took. **Then cut and restore the power by hand**: U-Boot waits for that last piece, and Linux boots normally after the cut.

| Result | Meaning | Then |
|---|---|---|
| Every piece counted, time well under 15 s | **Gate G2 proven without a write**: the factory system can be put back by cable alone | Note the time. `write` stays for a real emergency, with the unlocked image and `--other-image` ([why](../guides/UBOOT_RECOVERY_G2.md#the-sender-toolstenda_restorepy)) |
| Counted, but close to 15 s | U-Boot's network is slow on this adapter | Try another adapter or a direct cable. Note it: a slow `write` could miss its window |
| A count disagrees, or no answer | Pieces lost on the cable, or the macOS side of the sender has a fault (it never ran before) | Keep `rehearse.log`. Nothing was written. Stop part E |

## 5. After the cold start: checks of part F (about 15 min)

Parts B, C and E have cut the power several times. Once Linux is up again after the last cut, and before anything else changes, the Mac back on the i29's Wi-Fi. **Skip what was already done and recorded on 2026-12-17 in the evening.**

### 5.1 SSH limit and IPv6 after a restart

```sh
ssh i29 true                                   # SSH answers after a restart (T31 changed /etc/init.d/dropbear)
scp tools/verify_on_device.sh i29:/tmp/ && ssh i29 sh /tmp/verify_on_device.sh | tee ~/Desktop/i29-dumps/weekend-2026-12-19/verify-after-restart.txt
```

Look at the section "Firewall":
- `SSH rate limit present` and `i29_ratelimit hooked into input_rule` must be `OK`. On the virtual machine of [`SIMULATION_FINDINGS.md`](SIMULATION_FINDINGS.md#4-the-update-paths-rehearsed-from-end-to-end), Tenda's `fw3` started without its user chains and the limit was gone after a restart. If it is gone here too, note it: `tools/harden_pro.sh` must then put it back at each start, before T15.
- `SSH and web UI do not listen on IPv6` must be `OK` (line added with T31, PR #29). If `SSH` answers no more, join the i29's Wi-Fi with a fixed address such as `192.168.1.250/24` and use `ssh root@192.168.1.7` ([why](HOSTAPD_IPV6_2026-12-17.md#2-ssh-over-ipv6-t31)).

### 5.2 Tenda's Wi-Fi as it works (T38, read-only)

The reference for the day the 6.12 driver does not start ([task](AGENT_TASKBOARD.md#t38--tendas-wi-fi-when-it-works--read-only)). Only reads: no register write, no `mem -s`, no Wi-Fi restart. Into a folder on the Mac:

```sh
D=~/Desktop/i29-dumps/weekend-2026-12-19/t38 && mkdir -p "$D"
ssh i29 'dmesg' > "$D/dmesg.txt"                                         # just after the cold start: the Wi-Fi part is still there
ssh i29 'command -v lspci >/dev/null && lspci -vvxxx' > "$D/lspci.txt"
ssh i29 'for d in /sys/bus/pci/devices/*; do echo "== $d"; cat $d/vendor $d/device; hexdump -C $d/config; done' > "$D/pci-config.txt"
ssh i29 'cat /proc/interrupts; sleep 60; cat /proc/interrupts' > "$D/interrupts.txt"
ssh i29 'cat /proc/iomem' > "$D/iomem.txt"
ssh i29 'for f in /sys/module/mtlk*/parameters/*; do echo "$f=$(cat $f)"; done' > "$D/mtlk-params.txt"
ssh i29 'ls -R /proc/net/mtlk* 2>/dev/null | head -200' > "$D/proc-net-mtlk-list.txt"
ssh i29 'ls /sys/kernel/debug/ 2>/dev/null; cat /sys/kernel/debug/gpio 2>/dev/null; cat /sys/kernel/debug/clk/clk_summary 2>/dev/null' > "$D/debugfs.txt"
```

The raw files stay on the Mac: they hold MAC addresses and network names. For the repository, a masked copy goes to `tests/fixtures/stock-wifi-2026-12-19/` in a separate PR. The firmware version, HIM messages and calibration files under `/proc/net/mtlk*` are read one by one later, from the list above.

### 5.3 CPU clock and temperature registers

For the CPU frequency driver and the temperature formula of the 6.12 image: `tools/hwtest/clock_probe.sh read`, then
`speeds`, then `report` ([what each does](NO_UART_TESTS.md)). Nothing written outside the kernel's RAM; a restart undoes it.
Expected: `VERDICT: as the 6.12 driver expects`, and the two temperatures within 2 C. Skip it if it was already done
without the serial console.

## 6. Sunday, last of all, optional: the 8 s press (factory reset)

**Never done, and not for today:** the i29 now runs 6.12, where a factory reset also removes the Wi-Fi firmware files added in `/overlay` (HW_FINDINGS §33.2): no Wi-Fi until they are put back. The text below is for Tenda's 4.9 system.

**What it does:** `/etc/rc.button/reset` returns 8 to procd. At 8 s held, still pressed, it runs `system reset`, which erases `/overlay`: the Pro stack, the SSH server and key, the Wi-Fi settings. The i29 restarts with the image's own settings. Releasing after 8 s does not stop it.

**What it proves:** only that the 8 s timing is right, already read from the code. It is worth it only if the restore below is wanted as a rehearsal. Skipping it loses nothing for the project.

**Do it only if all of these hold:**

- [ ] `full_backup.sh` said `READY` **today**, and the folder is copied to a second place;
- [ ] you know the Telnet password of the unlock image (`TELNET_PW` at build time): after the reset, Telnet is the only way in;
- [ ] you have an hour for the restore.

Then:
1. `tools/hwtest/button_watch.sh live 60`, and in those 60 s hold the button **until the LEDs change, about 8 s**. The stream stops when the i29 restarts; the log is on the Mac.
2. Find the i29: its MAC stays the same. `arp -an | grep -i 58:d9:d5` after a `ping` of the broadcast, or the Livebox's device list.
3. Restore: on the Mac, in the backup folder, start `python3 -m http.server 8000` (copy `tools/overlay_guard.sh` into it first). On the i29 over Telnet:
   ```sh
   cd /tmp && wget http://<MAC_IP>:8000/overlay_guard.sh && wget http://<MAC_IP>:8000/overlay-backup.tar.gz
   sh overlay_guard.sh restore /tmp/overlay-backup.tar.gz <SHA-256 from overlay-backup.sha256>
   ```
   It puts `/overlay` back as saved and restarts. This case, onto an empty overlay after a factory reset, is covered by `tests/integration/overlay_guard_it.sh`, not yet on the real flash.
4. Check: `ssh i29 true`, `/pro/` answers, then `sh /tmp/pro/tools/verify_on_device.sh` as usual.

## If the serial console gives a readable log

The next step is ready: [`UART_RAM_BOOT.md`](../guides/UART_RAM_BOOT.md), the first start of Linux 6.12 from RAM. It writes nothing to flash. Only after part B has given `TEXT`
and the backup says `READY`. It can wait for another day.

## What to send back

The folder `~/Desktop/i29-dumps/weekend-2026-12-19/` stays on the Mac. For the report, the text outputs (`links/`, `button/`, `uart_check.py` output, `uboot-lan1/*.log`) are enough; the `.pcap` files and the UART log only after a look for personal data. Never the `backup-*` folder.
