# Boot guard, rescue system and flash layout for the Linux 6.x image

State: 2026-12-16. Written and tested off the router. **Never run on an i29.** Code: [`research/kernel-6.12/antibrick/`](../research/kernel-6.12/antibrick/).

## The idea

The factory U-Boot cannot be changed, and it always starts what is at flash `0x100000`. So a small program goes there, the **guard** (3.2 KB). It chooses what starts:

```
U-Boot (factory, never written)
  └─ guard
       ├─ main system works ............................. start it
       ├─ main kernel damaged, 3 boots without success,
       │  reset button held, or asked by the system ..... start the rescue system (its own kernel, in RAM, SSH)
       └─ rescue damaged too ............................ TFTP client, then the Tenda network recovery, for ever
```

The guard is a "standalone application", an image type U-Boot supports, so U-Boot stays in memory and the guard uses it to read the flash, write it, download and
start kernels. It contains no driver; it only reads the reset button and sets the LEDs (green: main, red: rescue, alternating: waiting for the network).

## Flash layout

| Range | Size | Partition | Written |
|---|---:|---|---|
| `0x000000` | 1 MiB | U-Boot, environment, calibration | never |
| `0x100000` | 64 KiB | `guard` | once, at the first install |
| `0x110000` | 3,008 KiB | `rescue` (today's image: 2,062 KiB) | once, at the first install |
| `0x400000` | 64 KiB | `bootstate`: one 16-byte record per boot event | at each boot |
| `0x410000` | 12,224 KiB | `firmware`: kernel, rootfs and `/overlay`, one after the other | at each upgrade |

- **The first 4 MiB never change after the first install.** Linux opens them read-only. The W25Q128 can also protect exactly that part by itself; not used for now,
  because the Tenda recovery could then no longer write its own firmware.
- **One pool without a gap.** The factory kernel puts `/overlay` at a fixed place, which wastes 1.25 MiB. The factory `res` partition is only another name for the end of its `/overlay`.
- **The kernel may be up to 4 MiB**: the 2 MiB limit comes from U-Boot's fixed read, which now only concerns the guard.

| `/overlay` (estimate: kernel 1.9 MB, rootfs 4.6 MB, Wi-Fi firmware 0.5 MB, Pro stack 1.1 MB) | Size |
|---|---:|
| Factory firmware today | 3 MiB |
| **This layout** | **about 4.1 MiB** |
| Same, without a rescue system in flash (the guard could still load one over TFTP) | about 7 MiB |

## Who can log in to the rescue system

| Situation | Login |
|---|---|
| `/overlay` of the main system can be read | Its root password and SSH keys |
| It cannot, and the reset button was held, or a PC sent the system through the PoE socket | No password: someone is at the router |
| It cannot, after failed boots | **Nobody**, until someone holds the button |

Address: the one given by the LAN, and always `192.168.2.1`. After failed boots, if nobody logs in within 15 minutes, it gives main one more chance and restarts: three power
cuts in a row do not leave the router in rescue.

## What was tested, and how

| Test | Result |
|---|---|
| [`test_guard.py`](../research/kernel-6.12/antibrick/test_guard.py): the guard under the **real U-Boot**, emulated, with 128 MiB of RAM that repeats as on the board | 34 checks pass: damaged kernels, attempts, button, power cut at each flash write, full or garbage state sector, TFTP, real image sizes. Eight deliberate bugs: seven make it fail, the eighth only removes a second safety |
| [`test_scripts.py`](../research/kernel-6.12/antibrick/test_scripts.py): `i29-state` and `i29-flash` under BusyBox | Guard and Linux read 40 boot histories the same way; wrong images are refused before anything is written |
| [`test_rescue_vm.py`](../research/kernel-6.12/antibrick/test_rescue_vm.py): the rescue system on a virtual MIPS machine with NOR flash and JFFS2 (Linux 6.12) | Logins of the table above, writing an image, way back to main. Old files at the end of the flash do not come back after a reinstall, and do without the end marker. Run by hand: it needs the 6.12 toolchain |
| The real `rescue.img` (2,111,367 B) started by the real U-Boot, emulated | Unpacked byte-identical |

**Not proven:** anything on the board. Above all the 6.12 Ethernet driver (without it the rescue system is deaf, and the network of U-Boot on the PoE socket is what remains), the real SPI
driver under the guard, and the button.

## Limits

- **The first install is still the dangerous moment.** It writes the guard where the factory kernel is. A power cut there leaves only the Tenda recovery. Gate G2 stays in force: SPI clip backup or live handshake first.
- **A kernel that hangs without a panic needs a hand**: hold the reset button at power-on, or cut the power until the third attempt. A panic restarts by itself after 3 s. There is no 6.12 driver for the GRX500 watchdog yet.
- The guard only knows this U-Boot (`2016.07-INTEL-v-3.1.177`, `mtd1` `b73429de…`). It checks it at run time; the installer must check the hash before writing.
- **Button:** hold it from power-on until the LED turns red, about 12 s (U-Boot waits 10 s before it starts the guard). **Only once the guard is installed:** on the factory system, 8 s is the factory reset.
- **Going back to the Tenda firmware:** run `i29-flash erase yes` first. The Tenda recovery does not erase the last MiB, and the factory system would find old files there. It also removes the guard.
- **U-Boot's memory:** it believes in 224 MiB and runs at `0x8e000000`, which on this board is the same memory as `0x86000000`. Nothing may be loaded between `0x85a00000` and `0x86100000`.

**Checked on the live router, read-only (2026-12-16):** U-Boot hash, LED bits, button at rest, 64 KiB erase. Nothing contradicts the guard; the button press is
not tested. See [`ANTIBRICK_READONLY_2026-12-16.md`](ANTIBRICK_READONLY_2026-12-16.md).

## Left to do

1. `i29-state` and `i29-confirm` as a package of the main image, and `tenda,i29-guard` in the port's `board.d/02_network`.
2. The installer: check the U-Boot hash, and write main and rescue before the guard. From the first erase until the guard
   is in place, the factory kernel is gone and only the Tenda recovery can help: the order of the writes must be studied with the emulator too.
3. First start on the board from RAM, with the UART, before any of this is written.
4. The watchdog.
