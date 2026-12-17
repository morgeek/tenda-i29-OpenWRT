# Bench tests of 19-20 December 2026

Step-by-step procedure for the maintainer at the router, with the scripts of [`tools/hwtest/`](../tools/hwtest/). It covers four open questions:

| # | Question | Today | Tool |
|---|---|---|---|
| A | Why LAN0 fell from 1 Gb/s to 100 Mb/s, and does LAN1 work | 100 Mb/s since 2026-12-16; LAN1 never plugged | `link_check.sh`, `uboot_lan1.sh link` |
| B | The serial console on `J1` | pads 1 = GND, 4 = 3.3 V; TX is 2 or 3; only noise so far | `uart_capture.py`, `uart_check.py` |
| C | Does U-Boot answer the Tenda recovery request on LAN1 (gate G2) | static analysis and emulation only | `uboot_lan1.sh listen/probe` |
| D | The reset button: pressed level, short press, 8 s factory reset | pressed level not seen; 8 s read from the code | `button_watch.sh`, `full_backup.sh` |

**Nothing here writes flash or a register.** The scripts read sysfs, debugfs, `mem -d`, `switch_cli *_GET` and `/dev/mtdNro`, and keep their logs in the router's `/tmp` (RAM). `uboot_lan1.sh probe` sends only the type 1 request of `tools/tenda_probe.py`, which carries no data. The one step that changes the router is the optional 8 s press of part D, last of all.

Results go to `~/Desktop/i29-dumps/weekend-2026-12-19/` (change with `I29_OUT`). The scripts refuse a folder inside a git repository: backups and boot logs hold passwords and keys.

## 0. Before Saturday (on the Mac)

1. Update the clone and use `fix/audit-p0`: `cd ~/Downloads/i29/tenda-i29-telnet && git fetch && git checkout fix/audit-p0 && git pull --ff-only`. It has these scripts, the UART capture tool, and corrections made since.
2. `ssh i29 true` must work (alias in `~/.ssh/config`). Otherwise: `export I29_TARGET=root@192.168.1.7 I29_KEY=~/.ssh/id_rsa_i29`.
3. Plug the USB-C Ethernet adapter, then `networksetup -listallhardwareports`: note its device (`en5`, `en7`...). Below it is `enX`.
4. Plug the Pico 2: `ls /dev/cu.usbmodem*` must show one port. Self-test: touch its RX (GP5) and GND wires together while running `python3 tools/uart_capture.py -o ~/Desktop/i29-dumps/weekend-2026-12-19 -t 10`: a few bytes must arrive.
5. Have at hand: soldering iron, 4-pin header or thin wires, multimeter, one known-good Cat 5e/6 cable, a second cable, a USB key for the backup copy.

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

U-Boot's code writes flash only after data frames (EtherType `0x5252`) and a final "success" frame. The tool cannot build either; the emulation found no flash write on a request alone ([`UBOOT_RECOVERY_G2.md`](UBOOT_RECOVERY_G2.md)).

## 5. Sunday, last of all, optional: the 8 s press (factory reset)

**What it does:** `/etc/rc.button/reset` returns 8 to procd. At 8 s held, still pressed, it runs `system reset`, which erases `/overlay`: the Pro stack, the SSH server and key, the Wi-Fi settings. The i29 restarts with the image's own settings. Releasing after 8 s does not stop it.

**What it proves:** only that the 8 s timing is right, already read from the code. It is worth it only if the restore below is wanted as a rehearsal. Skipping it loses nothing for the project.

**Do it only if all of these hold:**

- [ ] `full_backup.sh` said `READY` **today**, and the folder is copied to a second place;
- [ ] you know the Telnet password of the unlock image (`TELNET_PW` at build time): after the reset, Telnet is the only way in;
- [ ] you have an hour for the restore.

Then:
1. `tools/hwtest/button_watch.sh live 60`, and in those 60 s hold the button **until the LEDs change, about 8 s**. The stream stops when the i29 restarts; the log is on the Mac.
2. Find the i29: its MAC stays the same. `arp -an | grep -i 58:d9:d5:ae:1a:20` after a `ping` of the broadcast, or the Livebox's device list.
3. Restore: on the Mac, in the backup folder, start `python3 -m http.server 8000` (copy `tools/overlay_guard.sh` into it first). On the i29 over Telnet:
   ```sh
   cd /tmp && wget http://<MAC_IP>:8000/overlay_guard.sh && wget http://<MAC_IP>:8000/overlay-backup.tar.gz
   sh overlay_guard.sh restore /tmp/overlay-backup.tar.gz <SHA-256 from overlay-backup.sha256>
   ```
   It puts `/overlay` back as saved and restarts. This case, onto an empty overlay after a factory reset, is covered by `tests/integration/overlay_guard_it.sh`, not yet on the real flash.
4. Check: `ssh i29 true`, `/pro/` answers, then `sh /tmp/pro/tools/verify_on_device.sh` as usual.

## If the serial console gives a readable log

The next step is ready: [`UART_RAM_BOOT.md`](UART_RAM_BOOT.md), the first start of Linux 6.12 from RAM. It writes nothing to flash. Only after part B has given `TEXT`
and the backup says `READY`. It can wait for another day.

## What to send back

The folder `~/Desktop/i29-dumps/weekend-2026-12-19/` stays on the Mac. For the report, the text outputs (`links/`, `button/`, `uart_check.py` output, `uboot-lan1/*.log`) are enough; the `.pcap` files and the UART log only after a look for personal data. Never the `backup-*` folder.
