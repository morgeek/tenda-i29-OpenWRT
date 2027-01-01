# Boot guard, rescue system and flash layout for the Linux 6.x image

State: 2026-12-17, updated 2026-12-31. The four corrections of T189 run on the i29 since image 16 (the confirmation of a start without SSH was seen there, §55); the new guard and rescue system themselves go to new installations only. Written and tested off the router, then **run on the i29 on 2026-12-20**: the guard and `i29-install` installed 6.12 in flash (board `tenda,i29-guard`), the fallback (3 failed boots -> rescue system at 192.168.2.1) and `i29-flash` restoring the main system were proven, `i29-cfgbackup` ran, and the U-Boot TFTP way back (`run update_kernel`) and the watchdog reset worked ([`HW_FINDINGS_2026-12-20.md`](../reference/HW_FINDINGS_2026-12-20.md#20-flashed-612112-antibrick-recovery-and-dual-band-wi-fi-6-data-path-pr-62)). **Not tested: the reset button held at power-on starting the rescue system.** The text below is the 2026-12-17 design and its tests. Code: [`research/kernel-6.12/antibrick/`](../../research/kernel-6.12/antibrick).

## The idea

The factory U-Boot cannot be changed, and it always starts what is at flash `0x100000`. So a small program goes there, the **guard** (3.5 KB). It chooses what starts:

```
U-Boot (factory, never written)
  └─ guard
       ├─ main system works ............................. start it
       ├─ main kernel damaged, 3 boots without success,
       │  reset button held, or asked by the system ..... start the rescue system (its own kernel, in RAM, SSH)
       └─ rescue damaged too ............................ TFTP client, then the Tenda network recovery, for ever
```

The guard is a "standalone application", an image type U-Boot supports, so U-Boot stays in memory and the guard uses it to read the flash, write it, download and
start kernels. It contains no driver; it only reads the reset button and sets the two LEDs: `green_led`, which is **white** on the i29, for main; `red_led`, which is **blue**, for rescue; both alternating while it waits for the network.

## Flash layout

| Range | Size | Partition | Written |
|---|---:|---|---|
| `0x000000` | 1 MiB | U-Boot, environment, calibration | never |
| `0x100000` | 64 KiB | `guard` | once, at the first install |
| `0x110000` | 3,008 KiB | `rescue` (today's image: 1,946 KiB) | once, at the first install |
| `0x400000` | 64 KiB | `bootstate`: one 16-byte record per boot event | at each boot |
| `0x410000` | 12,096 KiB | `firmware`: kernel, rootfs and `/overlay`, one after the other | at each upgrade |
| `0xFE0000` | 2 × 64 KiB | `cfgbackup`: a copy of the settings, outside `/overlay` ([below](#settings-backup-cfgbackup)) | when the settings change |

- **The first 4 MiB never change after the first install.** Linux opens them read-only. The W25Q128 can also protect exactly that part by itself; not used for now,
  because the Tenda recovery could then no longer write its own firmware.
- **One pool without a gap.** The factory kernel puts `/overlay` at a fixed place, which wastes 1.25 MiB. The factory `res` partition is only another name for the end of its `/overlay`.
- **The kernel may be up to 4 MiB**: the 2 MiB limit comes from U-Boot's fixed read, which now only concerns the guard.
- **Two numbers** (T189, [`layout.h`](../../research/kernel-6.12/antibrick/layout.h)), in the names of the guard's and the rescue system's images: the **version** of these two programs, and the
  **layout**, which only changes when an older guard or rescue system could no longer work with a newer main system. `i29-state version` reads them in the flash, and `i29-report` prints them.
  An i29 installed before 2026-12-25 has no number: it is version 1, layout 1. `make_image.py`, `i29-install` and `i29-flash` refuse to mix two layouts.
- **The guard and the rescue system of an installed i29 are never replaced**: a correction in them only reaches new installations. The main system brings its own `i29-cfgbackup`, `i29-state` and
  `i29-confirm` with each image.

| `/overlay` (estimate: kernel 1.9 MB, rootfs 4.6 MB, Wi-Fi firmware 0.5 MB, Pro stack 1.1 MB) | Size |
|---|---:|
| Factory firmware today | 3 MiB |
| **This layout** | **about 4.1 MiB** (on the i29, 2026-12-20: 5.5 MiB free, with the Pro stack in the image) |
| Same, without a rescue system in flash (the guard could still load one over TFTP) | about 7 MiB |

### When a start counts as good

The guard counts each start of the main system. Two minutes after it, `i29-confirm` says that this one is good, and the count begins again. Three in a row without that start the rescue system. It asks only for what is needed
to repair the i29 from there:

- **the settings can be written**, or `/overlay` is only full: files can still be deleted, and the log says so (T189);
- **a way in:** SSH, or `/pro/` when SSH is off. The page must come from the web server and its program must answer (T189: until then, with SSH switched off, every third start ended in the rescue system).

When it does not confirm, the log says why. No condition on the network: an unplugged cable is not a broken system. One read of the count that fails no longer erases it (T189): the main system starts, and this start is not counted.

## Settings backup (`cfgbackup`)

`i29-cfgbackup` (main and rescue systems, BusyBox only) keeps a copy of the settings in the last 128 KiB of the flash, outside
`/overlay`: the archive of `sysupgrade -b`, in two 64 KiB slots written in turn, each with a number and a SHA-256. A power cut while
one is written leaves the other.

- **Saved:** the main system checks every 10 minutes (service `i29-cfgbackup`) and writes only when the content of the settings
  changed. One write = one erase of one block; the flash takes 100,000 per block.
- **Restored:** `i29-flash` in the rescue system marks the newest copy (bits written over the erased `0xff`, no erase). At the first
  start of the new main system, `/etc/uci-defaults/10-i29-cfgbackup` unpacks it before the network starts. The mark "done" comes with
  the first save, five minutes later, once `/overlay` is on the flash (T189): after a power cut in the first minutes, or a first image that
  does not work and a second one written over it, the settings come back again.
  `i29-flash <image> <sha256> nosettings` skips it. `firstboot` and `sysupgrade -n` ask nothing: defaults, and the copy stays.
  In the five minutes after an installation, before the mark, they bring the settings back too: use `i29-factory-reset yes`, which erases the copy.
- **When it cannot be unpacked** (T189): three tries, counted in the flash. Then `/pro/` and `i29-cfgbackup status` say
  "Settings not put back after the installation", the health flag of Home Assistant changes, and nothing is written over that copy until somebody answers, in `/pro/` or over SSH:
  `i29-cfgbackup retry` (once more, then a restart) or `i29-cfgbackup keep` (today's settings are the good ones).
- **An update from `/pro/` that keeps the settings** (T268) saves them here first and asks for them (`i29-cfgbackup upgrade`). They also go with the
  update. The new system only takes the copy if they have not arrived whole, when the power went between the image and the end of the settings.
  The Wi-Fi files are not in the copy: with an image that does not hold them, a cut at that moment loses them, and they come back by cable.
  Seen on the virtual machine: without this request, a cut before the settings gives a system with the default ones. A cut inside the first
  kilobytes of the settings is only tried by `test_cfgbackup.py`.
- **Limit on an i29 installed before 2026-12-25:** its rescue system does not know `keep`. If a first image has failed before its first save,
  `nosettings` with the second one does not withdraw the request, and the settings come back.
- **Erased:** by a factory reset, with the button, in `/pro/` or with `i29-factory-reset yes` over SSH. First both slots
  (`i29-cfgbackup forget`), and no new copy before the restart; if that fails, the reset goes on and says that the copy is still there.
  Then `/overlay`: OpenWrt's `firstboot` only deletes the files, and the old passwords and keys stay in the flash until JFFS2 needs the
  place (seen on the virtual i29). `i29-factory-reset` also writes the mark of a new installation, so the next start erases the whole
  partition. **Before giving the router to somebody: this reset, and one start after it.** **Not on images 13 and 14:** their Wi-Fi files are in `/overlay`
  only, the reset erases them, and there is no Wi-Fi until they are put back by cable (C1). A power cut before or after the mark changes
  nothing. In the instant it is written, the next start still begins from nothing, but the old data can stay in the flash: reset again.
- **One writer at a time** (`flock`): the service, `/pro/`, Home Assistant and a reset may come together. A reset waits 20 s at most.
- **Rescue login:** when `/overlay` cannot be read, the rescue system takes the root password and SSH keys from the copy.
- **Going back to Tenda:** `i29-flash erase yes` erases the copy too.
- **Cost:** 128 KiB of `/overlay`. **Limit:** if `/overlay` is lost without the rescue system (the main system formats it at boot),
  the default settings are saved after 5 minutes over the older slot; the newer copy stays until the next change.
  `i29-cfgbackup extract FILE` gives it back as a sysupgrade backup.
- Tested by [`test_cfgbackup.py`](../../research/kernel-6.12/antibrick/test_cfgbackup.py) on a NOR model, power cuts included.
  Not run on the i29 on 2026-12-17; `i29-cfgbackup` ran on it on 2026-12-20.

## The first installation

`i29-install` (13 KB, one static program, no library) runs on the factory system, over SSH. It refuses anything that is not exactly the expected router: U-Boot hash, partition names, places and sizes, calibration
present, image complete and with the right SHA-256. It opens the partitions `kernel`, `rootfs` and `rootfs_data` only, so U-Boot and the calibration cannot be reached by mistake.

The flash changes one block at a time, and the new layout covers the old one. The order is chosen so that **something can always start**:

| # | Written | If the power goes |
|---|---|---|
| 1 | A copy of the rescue system at the end of the flash, over the factory settings | The factory system starts, with lost settings |
| **2** | **The guard, over the first block of the factory kernel** | **Nothing starts if the power goes during this one block, about a second.** Only the Tenda recovery through the LAN1 socket, or a programmer |
| 3 | The rescue system at its place | The guard starts the copy, and finishes step 3 by itself |
| 4 | The boot records, erased | The rescue system starts |
| 5 | The main system, first block last | The rescue system starts |

Before step 1 it stops every program except its own SSH session and makes `/overlay` read-only; if it cannot, it stops without writing. Before step 2 it reads the whole copy again. If the flash refuses the guard three
times, it puts the factory block back. It can be run again after any cut.

```sh
python3 install/make_image.py guard.img rescue.img main-sysupgrade.bin i29-full.img     # on the PC. Never publish it: it holds vendor firmware
/tmp/i29-install check /tmp/i29-full.img <SHA-256>          # on the router: checks everything, writes nothing
/tmp/i29-install write /tmp/i29-full.img <SHA-256> ERASE    # installs, then restarts
```

**On another i29, not before the conditions of [`FIRST_FLASH_6.12.md`](FIRST_FLASH_6.12.md) hold** (backup off the router, way back done once, rescue system started from RAM on that board). Until then only `check` may run on the router. On the maintainer's i29 the installation ran on 2026-12-20, with 9 of the 13 conditions met ([record](../history/FIRST_INSTALLATION_2026-12-20.md)).

### By the page of Tenda's own system (A58)

**Not a way to install yet: the console stays required** ([decision](../PLAN.md#decisions-in-force)). Everything below was seen on a virtual machine, never on an i29.

`--tenda` writes the same image in a file with the header of Tenda's own files ([format](../../VERIFIED_FACTS.md)): for the router as it leaves the factory, without the unlocked firmware nor `i29-install`.

```sh
python3 research/kernel-6.12/antibrick/install/make_image.py guard.img rescue.img main-i29.bin i29-full.img --tenda i29-page.bin
```

Tried on 2027-01-01 with the step `page612` of [`i29_upgrade_paths.py`](../../tests/vm/i29_upgrade_paths.py): Tenda's V1.0.0.8 system, its own web server, a login and the file sent as a browser does. Its page refuses a damaged file, a cut one, and one without the header. It takes the right one, writes it from `0x100000` up, and restarts. U-Boot, its environment and the calibration are the same bytes. The real U-Boot, in the emulator, then starts the guard, and the guard the main system, which passes the step `main612`.

What a power cut leaves, by the real U-Boot and the real guard:

| The power goes | What starts | The way back |
|---|---|---|
| While the first 64 KiB are erased and written | **Nothing** | The console, or the [network recovery of U-Boot](UBOOT_RECOVERY_G2.md) on LAN1 |
| Later, before the end of the rescue system: **the first 3 MiB** | The guard, which waits for a computer on LAN1 | The same two |
| Up to the end of the main kernel | The rescue system | `i29-flash`. No password is known yet: [who can log in](#who-can-log-in-to-the-rescue-system) |
| In the root file system | Three starts that fail, then the rescue system | The same |
| At the last block | The main system | |

What `i29-install` does and this page does not: it looks at the boot loader before it writes, and puts a copy of the rescue system at the end of the flash first, so that its dangerous moment is one block instead of 3 MiB.

What no virtual machine shows, for the [trial](I29_TRIALS.md#last) E110:

- On the i29, Tenda's system runs from the flash that is being written, as in any update by this page. The virtual machine runs it from a copy in memory.
- The memory: the page wants 3 MB free once it has the file. `i29-page.bin` must not be larger than Tenda's own file (10,962,746 bytes), which passes there.
- The network recovery has written a flash in the emulator only. On the i29 it answered and received a whole file.

## Who can log in to the rescue system

| Situation | Login |
|---|---|
| `/overlay` of the main system can be read | Its root password and SSH keys |
| It cannot, and the reset button was held, or a PC sent the system through the LAN1 socket | No password: someone is at the router |
| It cannot, after failed boots | **Nobody**, until someone holds the button |

Address: the one given by the LAN, and always `192.168.2.1`, on the socket that has a cable, LAN1 first. It accepts the main system's ed25519 and RSA keys. After failed boots, if nobody logs in within 15 minutes, it gives main one more chance and restarts: three power
cuts in a row do not leave the router in rescue.

### Corrected on 2026-12-17, before any trial

Until then the rescue system would have started **deaf**, and the earlier tests could not see it, because the virtual machine has another network card:

- The firmware of the Ethernet ports was missing from it. The 6.12 driver refuses to start any port without it. It is now taken from the port, and the build fails if it is absent.
- `192.168.2.1` could go to `eth0`, which is the inside of the switch and always says "connected", instead of a socket.
- It refused RSA keys, the kind used today on this router.
- `i29-flash` now refuses to write or erase unless the guard is in the flash.

## What was tested, and how

| Test | Result |
|---|---|
| [`test_guard.py`](../../research/kernel-6.12/antibrick/test_guard.py): the guard under the **real U-Boot**, emulated, with 128 MiB of RAM that repeats as on the board | 40 checks pass: damaged kernels, attempts, button, power cut at each flash write, full or garbage state sector, a read that fails, TFTP, real image sizes. Eight deliberate bugs: seven make it fail, the eighth only removes a second safety |
| [`test_scripts.py`](../../research/kernel-6.12/antibrick/test_scripts.py): `i29-state`, `i29-confirm` and `i29-flash` under BusyBox | Guard and Linux read 40 boot histories the same way; a start is confirmed or not in nine cases (T189); wrong images are refused before anything is written. Since T159 also the two that begin with the same bytes: a file of Tenda's and the complete image of `i29-install`. A rescue system installed before still writes these two, and the guard refuses them at the next start ([audit](../history/AUDIT_RESULT_2026-12.md), A45) |
| [`test_rescue_vm.py`](../../research/kernel-6.12/antibrick/test_rescue_vm.py): the rescue system on a virtual MIPS machine with NOR flash and JFFS2 (Linux 6.12) | Logins of the table above, writing an image, way back to main. Old files at the end of the flash do not come back after a reinstall, and do without the end marker. With every partition read-only, as in the trial from RAM: the tools are asked to write and erase, nothing changes. In the CI |
| [`test_install.py`](../../research/kernel-6.12/antibrick/test_install.py): the code of the installer on a simulated factory flash, the power cut at 76 points outside the guard block, each result started by the real U-Boot | Something starts every time. Inside the guard block: nothing starts from the middle of the erase to the beginning of the write, as expected. Worn blocks and ten kinds of bad image too |
| [`test_install_vm.py`](../../research/kernel-6.12/antibrick/test_install_vm.py): the real `i29-install` program on a virtual MIPS machine with the factory partitions, while programs write to `/overlay`; then killed ten times, twice in each phase | Complete: byte-identical, main starts. Killed: the factory or the rescue system starts, U-Boot and calibration never touched. Run by hand |
| [`test_main_image.py`](../../research/kernel-6.12/antibrick/test_main_image.py) `--rescue`: the real `rescue.img` behind the guard, started by the real U-Boot, emulated | Starts byte-identical when the button is held and when the main system is damaged |
| [`test_install_tenda_vm.py`](../../research/kernel-6.12/antibrick/test_install_tenda_vm.py), [`i29_upgrade_paths.py`](../../tests/vm/i29_upgrade_paths.py): the real installer among the services of Tenda's own system and of v4.2.0, then the installed 6.12 system started | Installed from both. The system starts, `/pro/` answers, settings and their copy survive a restart ([report](../history/SIMULATION_FINDINGS.md)). The last part runs in the CI, and the step `restore612` (T189) with it: settings that come back after a power cut and after a second installation, a copy that cannot be unpacked, `/overlay` full, SSH off |
| The same program, step `round612`: an update from `/pro/` on the image of `dev`, with what can go wrong (T268). What the guard does then comes from the real guard under the real U-Boot | Refused, and nothing written: an image with one byte changed, one without its end, one for another router, one without the Wi-Fi files. The power cut in the kernel: the rescue system at once. In the root file system: three starts that fail, then the rescue system. In the settings: the new system. One byte of the rescue system damaged: `/pro/` says it, and no longer once it is repaired. In the CI |
| Its step `faults612`, by hand: each of these power cuts, and an image that `/pro/` accepts and that does not start, up to a system that works | Each one ends in the main system with the owner's settings and password: by itself when the power goes after the image, else by the rescue system, the owner's SSH key and `i29-flash`. An image without the Wi-Fi files is then without them: give `i29-flash` the complete one |
| [`test_way_back.py`](../../research/kernel-6.12/antibrick/test_way_back.py): Tenda's kernel and root file system put back by the real U-Boot, through the serial console and through the Tenda listener | From 8 states, the cut inside the guard block included, and with the power cut during the way back itself: Tenda's kernel starts every time |
| [`test_way_back_vm.py`](../../research/kernel-6.12/antibrick/test_way_back_vm.py): Tenda's `mount_root` and `firstboot` on what is left in the last 1 MiB | All the files and the password of the 6.12 system come back. `firstboot -y` removes them, from the normal system and from failsafe. By hand: it needs the factory file |

**Not proven on 2026-12-17:** anything on the board (since 2026-12-20: Ethernet driver, rescue system and SPI driver under the guard proven; the button at power-on still not tested). Above all the 6.12 Ethernet driver (without it the rescue system is deaf, and the network of U-Boot on the LAN1 socket is what remains), the real SPI
driver under the guard, and the button.

## Limits

- **The first installation has one dangerous second**, the guard's block. It also replaces the factory system, so a mistake in the new one leaves only the rescue system. The conditions of [`FIRST_FLASH_6.12.md`](FIRST_FLASH_6.12.md) apply to each new board.
- **A kernel that hangs without a panic** is restarted by the SoC watchdog after about 10 s ([`soc/grx500_wdt.c`](../../research/kernel-6.12/soc/grx500_wdt.c), on in this layout only, from the moment its driver starts), and the guard counts the attempt. **On the chip, seen when user space stops feeding it** (reset after 35 s: 30 s of patience, then the hardware, 2026-12-20); a kernel frozen by itself, too: twice on 2026-12-26, restarted after about 10 s ([hardware log §54, §59](../reference/HW_FINDINGS_2026-12-20.md)). A hang before that driver still needs a hand: hold the reset button at power-on, or cut the power until the third attempt. A panic restarts by itself after 3 s. Since image 14 (T155), the SoC watchdog is not fed any more once a panic has begun: a panic that hangs is reset too.
- **One processor of the four that is stuck** does not stop the others, so the watchdog is still fed. Since image 14 (T155), the kernel looks for it: 10 s without interrupts, or 20 s in the kernel without letting another task run, is a panic, hence a restart. Linux on MIPS then waited for the stuck processor for ever: [`soc/989`](../../research/kernel-6.12/soc/989-mips-smp-stop-never-waits.patch) repairs that. Virtual machine with four processors ([`soc/test_protection_vm.py`](../../research/kernel-6.12/soc/test_protection_vm.py)), not on the i29.
- **Nothing reads the rescue system before the day it is needed.** From T260 on, the main system does, once a day (`i29-health-guard.sh`), with the two checksums that the guard looks at. Damaged twice in a row: an alert in `/pro/`, in Home Assistant and on the webhook, and the question before an update begins with it. `cat /tmp/i29_rescue.state` says `good` or `bad`. It only reads: repairing it needs a system that may write there. Tested with the BusyBox of OpenWrt 25.12.7 on made-up images, and on the virtual machine with the real ones (T268), not on the i29.
- The guard only knows this U-Boot (`2016.07-INTEL-v-3.1.177`, `mtd1` `b73429de…`). It checks it at run time; the installer must check the hash before writing.
- **Button:** hold it from power-on until the LED turns **blue** (`red_led`), about 12 s (U-Boot waits 10 s before it starts the guard). Not tried on the i29 yet. **Only once the guard is installed:** on the factory system, 8 s is the factory reset.
- **Going back to the Tenda firmware:** [procedure](UART_RAM_BOOT.md#7-way-back-to-tendas-system-if-its-kernel-or-root-file-system-were-ever-overwritten). It also removes the guard. Neither U-Boot nor the Tenda
  recovery erases the last MiB, where the factory system finds the old files again: run `i29-flash erase yes` before if the rescue system still answers, or `firstboot -y && reboot` after.
- **U-Boot's memory:** it believes in 224 MiB and runs at `0x8e000000`, which on this board is the same memory as `0x86000000`. Nothing may be loaded between `0x85a00000` and `0x86100000`.

**Checked on the live router, read-only (2026-12-16):** U-Boot hash, LED bits, button at rest, 64 KiB erase. Nothing contradicts the guard. The button reads 0 when pressed (2026-12-18, on Tenda's system); held at
power-on, it is not tested. See [`ANTIBRICK_READONLY_2026-12-16.md`](../history/ANTIBRICK_READONLY_2026-12-16.md).

## The way back to the image before (T260)

**From the image with T260 on, the i29 gives the system that it has as a file, before each update.** In `/pro/`, *System & Startup*, *Firmware Upgrade & Factory Reset*:

- **Flash Firmware** saves it on your computer first, then asks its question, with the name of the file. The box *Save the present system first* is ticked at the start. No file: the update does not begin.
- **Save the present system** does it at any time.

To go back:

- **The new system starts:** choose that file in the same place, as any image.
- **It does not start:** the rescue system comes by itself after three failed starts. [Put the file back from there](FIRST_FLASH_6.12.md#from-the-rescue-system), with that file in place of `main-i29.bin` and the SHA-256 that `/pro/` showed.

What the file is:

- **The image that was installed, byte for byte**, with the same SHA-256. The kernel and the root file system stay in the flash as they were installed. What followed them in the image is erased at the first start, and [`fw-download`](../../luci-app-i29-pro/www/cgi-bin/fw-download) makes it again. It only reads, and keeps nothing in memory.
- **No setting is in it**, nor the Wi-Fi files when they are in `/overlay` only: the rescue system erases `/overlay`, so complete the file first with [`tools/i29_wifi_fw.py`](I29_TRIALS.md#to-install-an-image).
- When the Wi-Fi files came with the image, they are in the file: for its owner, never to be published.

**Proven on a computer, not on the i29:** the file of an image of the CI (6,553,871 bytes), with the BusyBox of OpenWrt 25.12.7; the checks of `/pro/`, `sysupgrade` and `i29-flash` on made-up images; the web server and the session of OpenWrt; the page in a browser. The step on the virtual machine compares the file with the image at each build, from this change on. The time that it takes on the i29 is not measured: the web server gives up after 60 s.

What else was looked at, with an image of 6.75 MB:

| Idea | Cost | Verdict |
|---|---|---|
| Two systems in the flash, the guard goes back by itself | 13.5 MB, for the 12.4 MB of `firmware`, before the first setting | Does not fit |
| The former image in `/overlay` | 6.75 MB, for 5.1 MB free. An image does not get smaller: 98 % of its size after `zlib` | Does not fit |
| Only what differs between the two | Fits, but the rescue system must know how to put it together | Not for units already installed: their rescue system does not change |
| The former image in memory | Lost at the restart, which is when it is needed | Useless |

## What is left

The button held at power-on, on the i29 (G6 of [the plan](../PLAN.md#what-is-left)). The CI builds the main image `tenda_i29-guard`, with the same kernel as `tenda_i29`, and [`test_main_image.py`](../../research/kernel-6.12/antibrick/test_main_image.py) checks it. An image of the CI carries no Wi-Fi firmware (T127): [how to complete it](I29_TRIALS.md#to-install-an-image). The first start from RAM, the rescue system and the watchdog: [`UART_RAM_BOOT.md`](UART_RAM_BOOT.md), parts 4 to 6.

### The main image (`tenda_i29-guard`)

Same kernel and packages as `tenda_i29`, plus `i29-bootstate`, minus PPPoE (below). Its device tree is `grx500_tenda_i29-guard.dts`, so the board name is
`tenda,i29-guard` and a sysupgrade image of the factory layout is refused. In it:

- **Network:** the i29 stays an access point. Both sockets (`lan0` = LAN0/PoE, `lan1` = LAN1) are in `br-lan`, which takes its address by
  **DHCP**: on the home network `192.168.1.1` is often the box. No `wan`, so no firewall zone that refuses SSH. The factory-layout image used
  for RAM tests answers at `192.168.1.1` on LAN1 only, for a PC on a direct cable; LAN0 stays out of it.
- **MAC:** `ethaddr` of U-Boot, which the guard passes on the command line.
- **Wi-Fi calibration:** read at boot from the `calibration` partition, as on the AX50 (same container). Read only.
- **sysupgrade:** writes `firmware` (0x410000 to 0xFE0000) on `tenda,i29-guard` only, and refuses on any other board.
  **Image 13 looks no further, and a plain `sysupgrade` from it loses the nine Wi-Fi files.** Since image 14, on the i29 today,
  it also refuses an image that would leave the i29 without Wi-Fi (T138). Accepted: an image completed by `tools/i29_wifi_fw.py image`,
  which marks it; or any image when the i29 has the nine files of `/lib/firmware` and keeps its settings: the upgrade then keeps these
  files too (T140, 1.5 MB in `/overlay`), unless the image has its own. Backups never hold them. With `-f`, the archive must have them.
  An image completed before 2026-12-23 has no mark. Without Wi-Fi on purpose:
  `sysupgrade -F`, over SSH only. `i29-flash` of the rescue system writes such an image all the same, and says so (T159, new installations only).
- **i29-confirm:** two minutes after a start, tells the guard that this system works ([on what condition](#when-a-start-counts-as-good)).
- **The router mode:** `dnsmasq`, `odhcpd` and, since T268, PPPoE (`ppp`) are there; an access point has them off. The research CI lists
  the packages of the main image by size in its summary.

`test_main_image.py`, run by the research CI on the image it has just built:

| Check | How |
|---|---|
| Kernel, SquashFS and end marker where the guard, mtdsplit and `make_image.py` look; kernel ≤ 4 MiB; first install ≤ 9 MiB | the image itself |
| `supported_devices` is `tenda,i29-guard` only | sysupgrade metadata |
| Partitions of `layout.h`, read-only below 4 MiB, 128 MiB of RAM | the device tree appended to the real kernel, the one Linux will use |
| `i29-state`, `i29-confirm` enabled at boot, board files for `tenda,i29-guard` | the SquashFS |
| Installed by the code of `i29-install` on a simulated factory flash, then the real U-Boot starts the guard, which starts main: the real kernel unpacked byte-identical, command line `... i29.boot=main i29.why=normal`, one attempt counted | emulator of `test_guard.py` |

Not proven on 2026-12-17: that this kernel runs on the board (it ran on 2026-12-20).
