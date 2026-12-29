# First start of Linux 6.12 on the i29, from RAM, with the serial console

**Run on the board on 2026-12-20** (HW_FINDINGS §15-19): the RAM image, the rescue system, the way back and the watchdog. This page stays the procedure for a start from RAM,
written for an i29 that still has Tenda's system in flash. **On an i29 where 6.12 is installed** (the bench one), cutting the power brings the installed 6.12 back, not Tenda's system. Every U-Boot command below was also typed into the real U-Boot of the i29 in an emulator
([`tools/emu_uboot_ramboot.py`](../../tools/emu_uboot_ramboot.py), which reads the commands from this page): the image arrives intact, starts with the
right command line, and the flash is not written. The emulator does not cover the Ethernet chip, the cable, or the kernel itself.

In French, in the order of the evening: [`FICHE_SEANCE_SERIE.md`](../history/FICHE_SEANCE_SERIE.md).

**Only with the serial console working** (wiring: [HW_FINDINGS §15](../reference/HW_FINDINGS_2026-12-20.md#15-verified-uart-j1-pinout--b1-u-boot-register-diff)).

## Why it is safe

- The image is loaded into RAM and started from there. **Cutting the power brings the system of the flash back**, whatever happened: Tenda's, or 6.12 where it is installed.
- In this image every flash partition is read-only, enforced by the kernel. OpenWrt would otherwise format the settings area at the end of its boot
  if it did not recognise it.
- If the 6.12 system freezes, it stays frozen: the watchdog is left off in this image. Cut the power.

**Never type these at the U-Boot prompt:** `saveenv`, `sf erase`, `sf write`, `upgrade`, `ubi`, and the scripts `update_uboot`, `update_bootloader`,
`update_fullimage`, `update_totalimage`, `update_bootcore`, `reset_uboot_config`. `update_uboot` erases the boot loader: without a SOIC-8 clip there is no way back.

## 1. What you need

- The backup of part 1 of the bench session (`READY`), copied to a second place.
- The serial adapter (`3.3 V` TTL, `115200 8N1`) on header **`J1`** (front PCB `10049638 V1.0`, between inductors `100` and `4R7`):
  ```text
  [inductor 100]
  [1] ■  3.3 V  <── DO NOT CONNECT (linked to TP5)
  [2] ○  TX     ───► Adapter RX
  [3] ○  RX     ◄─── Adapter TX
  [4] ○  GND    ───  Adapter GND (linked to TP31)
    "J1"  [inductor 4R7]
  ```

  | Front PCB (`10049638 V1.0`, `J1` UART highlighted) | Back PCB |
  |---|---|
  | ![Tenda i29 V1.0 front PCB with J1 UART header](../reference/pcb-photos/i29_front_uart_j1.jpg) | ![Tenda i29 V1.0 back PCB](../reference/pcb-photos/owner-2026-12-16/i29_bottom_side_rf_shield.jpg) |
- The injector in **LAN0**, for power. The Mac's USB-C adapter in **LAN1**: U-Boot brings up no other socket.
- The image `…-tenda_i29-initramfs-kernel.bin` of the CI (artifact of *Research - xrx500 Linux 6.12*, checksum in `SHA256SUMS`). **Not** the `guard` one, whose
  device tree would see writable partitions in the middle of Tenda's system.

## 2. On the Mac

**From the [installation guide](FIRST_FLASH_6.12.md):** the folder `tftp/` that you made holds these files already, under these names. Go to part 3.

```sh
mkdir -p ~/i29-tftp && cp …-tenda_i29-initramfs-kernel.bin ~/i29-tftp/i29-ram.bin
python3 tools/i29_wifi_fw.py initrd US_i29V1.0in_V1.0.0.8_ORIG.bin ~/i29-tftp/i29-wifi.cpio      # for the second start
sudo ifconfig enX 192.168.2.2 netmask 255.255.255.0          # enX = the USB-C adapter
sudo python3 -I tools/tftp_serve.py ~/i29-tftp               # leave it running
screen -L /dev/cu.usbmodemXXXX 115200                        # another terminal; -L keeps a log
```

`i29_wifi_fw.py` takes the nine files from your factory image, checks them, and needs `brew install squashfs`. The result holds vendor files: never publish it.
Keep the log out of the repository: it holds the MAC address. macOS may ask whether Python may receive connections: accept.

## 3. Stop U-Boot, load, start

Power the i29 on and press **ESC** during `Hit ESC to stop autoboot`. It lasts 5 s. No other key works; if it is missed, cut the power and start again.
The prompt appears. Then, one line at a time (without the leading `#`):

<!-- emu:ram -->
```uboot
# tftpboot 0x84000000 i29-ram.bin
# setenv bootargs console=ttyLTQ0,115200 ethaddr=${ethaddr} mem=128M@512M panic=3
# bootm 0x84000000
```

**Second start, with Wi-Fi.** Do the first one without it: if something fails, one thing less to look at. Same steps, with the i29's own Wi-Fi firmware as a second file
that Linux adds to its system (made in part 2):

<!-- emu:wifi -->
```uboot
# tftpboot 0x84000000 i29-ram.bin
# tftpboot 0xa5000000 i29-wifi.cpio
# setenv bootargs console=ttyLTQ0,115200 ethaddr=${ethaddr} mem=128M@512M panic=3 rd_start=0x65000000 rd_size=0x${filesize}
# bootm 0x84000000
```

The order matters: `${filesize}` is the size of the last file received. `0xa5000000` and `0x65000000` are the same memory, seen by U-Boot (uncached) and by Linux.

- `tftpboot` must end with `Bytes transferred`, with the size of the file. Otherwise **do not type `bootm`**: see the table.
- Always `0x84000000`. At U-Boot's default address the kernel would unpack over its own image.
- `setenv` is for this start only. Nothing is saved.

| What you see | Meaning | Do |
|---|---|---|
| `Loading: T T T…`, gives up after about 20 s or more | No link or no server on LAN1 | Check LAN1, the Mac's address, the server's output. The prompt is still there: try again |
| `File not found` | Wrong name in `~/i29-tftp` | Rename, try again |
| `Bad Data CRC` | Damaged transfer | U-Boot restarts by itself. ESC again |
| Nothing after `Uncompressing Kernel Image ... OK` for 1 minute | The kernel died before its console | Cut the power. Once more, with ` earlycon=lantiq,0x16600000` added at the end of `bootargs`, and keep the log |
| Kernel messages, the last one `sched_clock: 32 bits at 100 Hz…`, then nothing | The kernel waits for its first timer tick: the CPU timer's interrupt does not arrive through the GIC. The emulator checks that the kernel maps and unmasks it, and stops at this point ([K1](../reference/KERNEL_START_EMULATION.md#what-it-means-for-the-first-evening)) | Cut the power, keep the log. No variant ready yet |
| Kernel messages, then a restart after 3 s | Kernel panic | The log says why. That is a useful result |
| `Failed to allocate CPS vectors`, `ebase(...) should better be in KSeg0` | Expected on the i29 ([why](../reference/KERNEL_START_EMULATION.md#what-it-means-for-the-first-evening)) | Nothing |

### The console, line by line

What 6.12 should print, in this order (task S2). The lines marked **yes** come out of the emulated start of this very
image ([K1](../reference/KERNEL_START_EMULATION.md)), and the Research CI checks them, in this order, on every build. The lines marked
*no* are later; their text is taken from the kernel source. The whole start passed on the i29 on 2026-12-20. Note the **last line you see**: the row says what
had worked and where it stopped.

<!-- emu:expected -->
| Line (starts with) | Emulator | Means | If the log stops right after it |
|---|---|---|---|
| `Linux version 6.12.` | yes | Entry, memory layout (EVA), CM and CPC found, early console up. Printed all at once when the console starts | A fault in the device tree or the memory set-up: try 1 of the ladder, keep the log |
| `GRX500 EVA: SegCtl0=002d0a0a SegCtl1=040d020a SegCtl2=0038004d` | yes | Same memory layout as Tenda's kernel, with U-Boot's cache attribute 5 | Other values: write them down, U-Boot left another state |
| `LTQ_MPS_CHIPID raw=` | yes | The chip's id. Compare with test 7 of [`NO_UART_TESTS.md`](../history/NO_UART_TESTS.md) | |
| `GRX500 SMP: selected CPS` | yes | The Coherence Manager answers where U-Boot left it | |
| `printk: legacy bootconsole [early0] enabled` | yes | The early console | |
| `CPU0 revision is: 0001a120 (MIPS interAptiv (multi))` | yes | The processor, as on Tenda's kernel | |
| `MIPS: machine is Tenda i29 V1.0` | yes | The device tree joined to the kernel is found | |
| `VPE topology {2,2} total 4` | yes | Four processors seen, as on Tenda's kernel | |
| `Failed to allocate CPS vectors` | yes | **Expected**, not a fault ([why](../reference/KERNEL_START_EMULATION.md#what-it-means-for-the-first-evening)) | |
| `Primary data cache 32kB, 4-way, PIPT, no aliases` | yes | Caches as on Tenda's kernel | |
| `MIPS secondary cache 256kB, 8-way` | yes | | |
| `Kernel command line: console=ttyLTQ0,115200` | yes | The `bootargs` typed at the U-Boot prompt arrived | |
| `ebase(` | yes | **Expected**, not a fault | |
| `NR_IRQS: 527` | yes | Interrupt controller next | The interrupt controller (GIC): try 4 of the ladder |
| `GRX500 CM2 REG0 configured for SSX7 IOCU2` | yes | | |
| `CPU Clock: 800MHz` | yes | Clock unit read | |
| `sched_clock: 32 bits at 100 Hz` | yes | The CPU timer is ready. **The emulator stops here** | The first timer tick never comes: see the table above |
| `Calibrating delay loop... ` | no | Ends with `BogoMIPS (lpj=…)`: the timer ticks. Tenda's kernel: `531.66 BogoMIPS (lpj=2658304)` | |
| `GRX500 CPS: core1 VMB handoff enabled` | no | Core 1 waits in the vendor mailbox, as expected. `primary-core-only fallback`: it does not, the kernel goes on with two processors | Starting the other processors: try 4 |
| `Brought up 1 node, 4 CPUs` | no | Fewer than 4 is not fatal; note it | try 4 |
| `grx500-gptc: vendor timer layout active` | no | The GPTC timers took over, as on Tenda's kernel | A `GRX500 GPTC:` panic names the cause (restart after 3 s) |
| `Run /init as init process` | no | The kernel is done; the RAM image's programs start | The first program: keep the log |

### If it does not reach a shell: learn the most from each try

A start that fails is worth as much as one that works, if it says where. Each try costs two minutes and nothing else. Same first two commands as above, then **one** of these lines, then `bootm`. In this order:

<!-- emu:ladder -->
```uboot
# setenv bootargs ${bootargs} earlycon=lantiq,0x16600000 ignore_loglevel initcall_debug
# setenv bootargs ${bootargs} module_blacklist=wave600_wifi
# setenv bootargs ${bootargs} module_blacklist=wave600_wifi,grx500_dsa,grx500_datapath,grx500_umt,grx500_pae,grx500_gswip,mdio_grx500
# setenv bootargs ${bootargs} maxcpus=1
```

| Try | It says |
|---|---|
| 1. Everything the kernel can print | The last `calling …` line names the driver that stops it. Nothing at all: it dies before its serial port, or the port is at another address |
| 2. Without the Wi-Fi driver | If it now starts: the Wi-Fi driver or PCIe is the cause. The rest can be tested without it |
| 3. Without Wi-Fi and Ethernet | If it now starts: the Ethernet drivers. The console is enough to test flash, temperatures and watchdog |
| 4. One processor core | If it now starts: the start of the other cores, or an interrupt sent to the wrong one |

**The debug image**, `i29-ram-debug.bin` in the folder `debug/` of the same CI artifact ([K5, S4](../history/FIRST_BOOT_ODDS_6.12.md)):
the same programs, a kernel that names its own functions in a crash report, reports a processor stuck for 20 s or a task
blocked for 30 s with its stack, and keeps the console of the previous start. Copy it as `~/i29-tftp/i29-ram.bin` and
type the same commands. Use it for any try that hangs or restarts without a readable reason:

- **It hangs, no message:** in `screen`, `Ctrl-A b` sends a BREAK, then one letter: `l` (where each processor is),
  `t` (every task), `w` (blocked tasks). Do not type anything else after a BREAK: the next letter is a command.
- **It restarted by itself** (panic, watchdog): ESC at U-Boot's countdown, load the debug image again, then
  `cat /sys/fs/pstore/*`: the console and crash report of the start before. Only if nothing but U-Boot ran in
  between: Tenda's system uses that memory, and a power cut empties it. That U-Boot leaves the area alone during these
  commands is checked in the emulator; whether its start after a restart does is not known until the first try.

**The variant images**, in the folder `variants/` of the same CI artifact (S1): the same kernel and programs, one change
each in the device tree, toward Tenda's value where reading could not decide. Copy one as `~/i29-tftp/i29-ram.bin` and
type the same commands; one variant per try, so that the try says which change did it:

| Symptom (with the normal image) | File | Changes |
|---|---|---|
| LAN1 has a carrier (the Mac sees the link) but receives nothing | `i29-ram-dma2rx-sram0.bin` | descriptors of `dma@1c200000` outside the DMA's internal memory, as Tenda (N2) |
| LAN1 never has a carrier, or `lan1` reports no link | `i29-ram-lan1-rgmii.bin` | LAN1's `phy-mode` `rgmii`, as Tenda, instead of `gmii` |
| It stops while the other processors start (after `Calibrating delay loop`), or try 4 (`maxcpus=1`) fixes it | `i29-ram-timer118-edge.bin` | the GPTC interrupt 118 by edge, as Tenda's three others |

LAN0's pins (N1) cannot be set from the device tree in this port: not needed. Tenda sets them to 1, and `lan0` works at 1 Gb/s on the bench i29 without it (2026-12-20).

**The second kernel (K6)**, `i29-k6-ram.bin`, built by hand with `k6/build.sh` (no longer in the CI artifact since 2026-12-21): only when neither the normal nor
the debug image gets past `Starting kernel`, or every try above stops at the same place. Another port of Linux, 6.18, the
one its author runs on a FRITZ!Box 7560 (GRX350), with the rescue system's programs inside: **no flash driver at all**, no
Wi-Fi, LAN1 only ([K6_SECOND_KERNEL.md](../history/K6_SECOND_KERNEL.md)). Copy it as `~/i29-tftp/i29-k6.bin`:

<!-- emu:k6 -->
```uboot
# tftp 0x84000000 i29-k6.bin
# setenv bootargs console=ttyLTQ0,115200 earlycon ethaddr=${ethaddr} mem=128M@512M panic=3 i29.why=network
# bootm 0x84000000
```

`earlycon` is needed: this kernel has no early console of its own, and would print nothing before its serial driver.
Expected: `Linux version 6.18.64`, `vmb-smp: VPE topology {2,2} total 4, 4 released by the firmware`, then the rescue
system's lines (`i29 rescue system, reason: network`, `Trial from RAM: ...`, `SSH is ready`, SSH at `192.168.2.1`). If it
gets further than ours, keep both logs: where they part names the cause.

The log must be kept **whole** for each one (`screen -L`), with the line that was typed. A crash shows addresses without names, because this kernel has no room for them. With the folder `debug/` of the same CI artifact:

```sh
python3 tools/decode_oops.py debug/System.map screenlog.0
```

## 4. Once it is up

**First, one command** that gathers everything below and more, with MAC addresses, names and keys masked. Keep its output with the log:

```sh
i29-report
```

Press Enter in the serial console: a root shell, no password. The console is enough for everything here. Over the cable it answers at `192.168.1.1` on
LAN1, the address of many home routers: if the Mac's Wi-Fi uses it too, turn the Wi-Fi off first. It also answers, with nothing to change on the Mac
(N5, `/etc/hotplug.d/iface/30-i29-addresses`): at `192.168.2.1` (the Mac is still at `192.168.2.2` after the TFTP), at `169.254.29.29` (a Mac without
DHCP gives itself an address there), and at `fe80::29%enX`.

```sh
cat /proc/cmdline /proc/mtd /proc/meminfo
cat /sys/class/mtd/mtd*/flags                  # no 0x400 (writeable) bit in any of them
cat /sys/bus/spi/devices/spi*/spi-nor/partname; sha256sum /dev/mtd0
dmesg
ls /sys/class/net; cat /sys/class/net/lan*/carrier
ls -l /lib/firmware/cal_wlan*; lspci -nn 2>/dev/null
cat /sys/class/hwmon/hwmon*/name /sys/class/hwmon/hwmon*/temp1_input     # grx500 = processor
```

| Expected | Proves |
|---|---|
| A shell | CPU, memory, timers, serial port |
| `mtd` list with `firmware`, `kernel`, `rootfs`; `w25q128`; checksum `b73429de9a51…d32117` | The flash chip is read without an error, so a later installation is possible. Never worked in images older than [T37](../history/DTS_REVIEW.md) |
| `lan0` and `lan1`, `carrier` = 1 with a cable | Ethernet. The PHY firmware in the image is the i29's own, byte for byte |
| `grx500` between 50 000 and 100 000 (stock: about 85 °C) | The temperature sensor of the processor |
| `cal_wlan0.bin` present | Wi-Fi calibration read from the flash |

**No Wi-Fi in the first start:** the image has no Wi-Fi firmware. Errors from `wave600` are expected. In the second start, check that the i29's files arrived and were used:

```sh
dmesg | grep -i -E 'initramfs|initrd|wave600'
ls -l /lib/firmware/ap_ram_gen6b*; iw dev; iw phy | grep -E 'Wiphy|MHz \[' | head
```

**Plan B, MaxLinear's driver** (tried on 2026-12-20, it stops at `data_path_init`): same lines with `i29-wifi-b.cpio` instead of `i29-wifi.cpio`
([how to make it](../../research/kernel-6.12/iwlwav/README.md#a-trial-from-ram-with-plan-b)). One archive per start, never both.
In `dmesg`: `mtlk` instead of `wave600`; each radio has a hidden technical interface (`phy0-ap0`), as on Tenda's system.

`Initrd extends beyond end of memory` or no `Unpacking initramfs` line: `rd_start` was mistyped. The driver runs on the bench i29
since 2026-12-20: both access points are expected to start. On another i29, first check that it loads its firmware.

From this system: no `sysupgrade`, no `mtd`, no `firstboot`, no `i29-install`. Then cut the power, put the Mac's adapter away, and check that Tenda's
system is back.

## 5. Third start, optional: the watchdog

Only once the first start works. It tells whether a frozen 6.12 restarts by itself, which the boot guard counts on. Add ` grx500_wdt.enable=1` at the end of
`bootargs` (`setenv bootargs ${bootargs} grx500_wdt.enable=1` just before `bootm`). Then, in the 6.12 console:

```sh
dmesg | grep grx500-wdt            # "on: the SoC restarts after about 10 s without a sign of life"
sleep 60; echo still here          # it must not restart a healthy system
ubus call system watchdog '{"stop":true}'  # stops petting /dev/watchdog (Linux ignores SIGSTOP on PID 1)
```

Expected: the i29 restarts 30 to 45 s later, on its own, into Tenda's system. At the next 6.12 start, the log says `last reset: watchdog`.
A restart before the `ubus` command, or none within 2 minutes after it: the driver is wrong. Cut the power and keep the log.

## 6. Fourth start: the rescue system

The rescue system is what will be left when a 6.12 installation goes wrong, so it must be seen working **before** anything is installed. This trial image holds the same kernel
and the same programs as the one for the flash. Only its device tree differs: Tenda's layout, every partition read-only. On a virtual machine with such partitions, its
own tools were asked directly to erase and write: all refused, flash identical afterwards.

Once the first start has worked. File `rescue-ram.bin` of the same CI artifact (folder `rescue/`), **not** `rescue.img`, which is the one for the flash:

```sh
cp …/rescue/rescue-ram.bin ~/i29-tftp/i29-rescue.bin
```

<!-- emu:rescue -->
```uboot
# tftp 0x84000000 i29-rescue.bin
# setenv bootargs console=ttyLTQ0,115200 ethaddr=${ethaddr} mem=128M@512M panic=3 i29.why=network
# bootm 0x84000000
```

The console must say `Trial from RAM: for this kernel the whole flash is read-only`. Then come, **in either order**, `SSH is ready` and `addresses 192.168.2.1, 169.254.29.29, fe80::29 on lan1`.
If the first line is missing, cut the power: wrong file.
Press Enter for a shell. From the Mac, which still has `192.168.2.2`:

```sh
ssh -o UserKnownHostsFile=/dev/null root@192.168.2.1      # your usual key or password; none if it could not read them
```

| In that session | Expected | Proves |
|---|---|---|
| The SSH login itself | A prompt `i29-rescue#` | **The i29 can be repaired over the cable.** The most important result of the day |
| `sha256sum /dev/mtd0` | `b73429de9a51…d32117` | The flash is read without an error (U-Boot, same checksum as in our dump) |
| `cat /dev/mtd[0-9] > /dev/null; dmesg \| tail` | No error | The whole flash is readable |
| `i29-flash erase yes` | `no boot guard in this flash … nothing is written` | The refusal works. It is safe to type: the kernel refuses too |
| Cable moved from LAN1 to LAN0 (the injector's data socket) | `addresses 192.168.2.1, 169.254.29.29, fe80::29 on lan0` on the console within 5 s | The rescue system follows the cable |

`GPHY firmware unavailable` in `dmesg`, or no `lan0` and `lan1` in `/sys/class/net`: the Ethernet ports did not start. Keep the log. **No installation is possible until this works.**
Then `reboot`, or cut the power: the system of the flash is back.

## 7. Way back to Tenda's system, if its kernel or root file system were ever overwritten

**Not needed after a RAM start**, which changes nothing. It is here because the serial console makes it possible, without a clip, as long as U-Boot is intact.
It **erases the settings** (`/overlay`): the Pro stack for Tenda's 4.9 system (branch `legacy`, no longer developed) is installed again afterwards from the backup.

**Use your unlocked Tenda image** (made by `tools/tenda_unlock.py`, the one the Pro stack was installed on), not the plain factory file: the plain one has a root password nobody knows, no telnet and no SSH, so nobody could log in, even in the serial
console. On the Mac, cut it in two and serve both (`i29_prepare_install.py` does it: they are in its `tftp/`):

```sh
dd if=UNLOCKED.bin of=~/i29-tftp/uImage bs=64 skip=1 count=32768      # 2 MiB from 0x40
dd if=UNLOCKED.bin of=~/i29-tftp/rootfs bs=64 skip=32769              # from 0x200040
```

<!-- emu:restore -->
```uboot
# run update_kernel
# run update_rootfs
# reset
```

Each command downloads first and erases only when the file has arrived: with no server, a missing file or a pulled cable, nothing is erased (emulator).
**Do not cut the power between the erase and the end of the write.** If it happens, U-Boot still starts: ESC, and run the same commands again.

**Then, once Tenda's system has started, clear the old settings.** In the serial console:

```sh
firstboot -y && reboot
```

Not optional after a 6.12 installation. U-Boot's commands leave the last 1 MiB of the flash, and Tenda's system takes what it finds there for its own settings: in the test, the password and all the files
of the 6.12 system came back, network settings included. The login is then the **password of the 6.12 system**, or that of the unlocked image. If neither works:

- hold the reset button 8 s once Tenda's system has started: its factory reset does the same thing;
- or start Tenda's kernel with a shell instead of its system, which asks for no password. (Tenda has disabled the usual failsafe mode, the `f` key.) ESC at power-on, then:

<!-- emu:door -->
```uboot
# sf probe 1 25000000
# sf read ${loadaddr} 100000 200000
# run addmisc
# setenv bootargs ${bootargs} init=/bin/sh
# bootm ${loadaddr}
```

```sh
mount -t proc proc /proc; mount -t tmpfs tmpfs /dev
grep rootfs_data /proc/mtd                   # must say mtd7; then 14 below is twice 7
mknod /dev/mtd7 c 90 14; mknod /dev/mtdblock7 b 31 7
firstboot -y                                 # must say: will be erased on next mount
sync; reboot -f
```

Do not erase that area from U-Boot instead: with one digit missing, `sf erase` would erase the calibration or U-Boot.

| Rehearsed from | Result |
|---|---|
| 6.12 installed and used; main and rescue systems both destroyed; `i29-flash erase yes` | Tenda's kernel starts |
| First installation cut in each of its phases, the guard block included, where nothing starts any more | Tenda's kernel starts |
| Power cut in the middle of the way back, at each of its four erases and writes | The same commands again repair it |
| Same starting points, through the Tenda listener on LAN1 instead of the console | Tenda's kernel starts, same `firstboot` needed. Program: [`tools/tenda_restore.py`](UBOOT_RECOVERY_G2.md#the-sender-toolstenda_restorepy) |

Real U-Boot and real factory file, in an emulator ([`test_way_back.py`](../../research/kernel-6.12/antibrick/test_way_back.py), in the CI with a stand-in file); Tenda's own `mount_root` and `firstboot` on a
virtual machine ([`test_way_back_vm.py`](../../research/kernel-6.12/antibrick/test_way_back_vm.py), by hand). **On the board, only `run update_kernel` with Tenda's own kernel** (2026-12-20, [condition 5](../history/FIRST_INSTALLATION_2026-12-20.md#1-go-or-no-go)); `update_rootfs` and the whole way back: never.
