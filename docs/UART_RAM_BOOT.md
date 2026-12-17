# First start of Linux 6.12 on the i29, from RAM, with the serial console

**Not run on the board yet.** Every U-Boot command below was typed into the real U-Boot of the i29 in an emulator
([`tools/emu_uboot_ramboot.py`](../tools/emu_uboot_ramboot.py), which reads the commands from this page): the image arrives intact, starts with the
right command line, and the flash is not written. The emulator does not cover the Ethernet chip, the cable, or the kernel itself.

**Only once the serial console shows a readable boot log** (part B of [`BENCH_TESTS_2026-12-19.md`](BENCH_TESTS_2026-12-19.md)). Not before.

## Why it is safe

- The image is loaded into RAM and started from there. **Cutting the power brings Tenda's system back**, whatever happened.
- In this image every flash partition is read-only, enforced by the kernel. OpenWrt would otherwise format the settings area at the end of its boot
  if it did not recognise it.
- If the 6.12 system freezes, it stays frozen: the watchdog is left off in this image. Cut the power.

**Never type these at the U-Boot prompt:** `saveenv`, `sf erase`, `sf write`, `upgrade`, `ubi`, and the scripts `update_uboot`, `update_bootloader`,
`update_fullimage`, `update_totalimage`, `update_bootcore`, `reset_uboot_config`. `update_uboot` erases the boot loader: without a SOIC-8 clip there is no way back.

## 1. What you need

- The backup of part 1 of the bench session (`READY`), copied to a second place.
- The serial adapter on `J1`: pad 1 = GND, TX and RX as found during the listening session. **The third wire is now needed:** adapter TX (GP4, pin 6)
  to the i29's RX, the remaining pad. Still nothing on pad 4 (3.3 V).
- The injector in **LAN0**, for power. The Mac's USB-C adapter in **LAN1**: U-Boot brings up no other socket.
- The image `…-tenda_i29-initramfs-kernel.bin` of the CI (artifact of *Research - xrx500 Linux 6.12*, checksum in `SHA256SUMS`). **Not** the `guard` one, whose
  device tree would see writable partitions in the middle of Tenda's system.

## 2. On the Mac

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
| Kernel messages, then a restart after 3 s | Kernel panic | The log says why. That is a useful result |

## 4. Once it is up

Press Enter in the serial console: a root shell, no password. The console is enough for everything here. Over the cable it answers at `192.168.1.1` on
LAN1, the address of many home routers: if the Mac's Wi-Fi uses it too, turn the Wi-Fi off first.

```sh
cat /proc/cmdline /proc/mtd /proc/meminfo
cat /sys/class/mtd/mtd*/flags                  # no 0x400 (writeable) bit in any of them
dmesg
ls /sys/class/net; cat /sys/class/net/lan*/carrier
ls -l /lib/firmware/cal_wlan*; lspci -nn 2>/dev/null
cat /sys/class/hwmon/hwmon*/name /sys/class/hwmon/hwmon*/temp1_input     # grx500 = processor
```

| Expected | Proves |
|---|---|
| A shell | CPU, memory, timers, serial port |
| `mtd` list with `firmware`, `kernel`, `rootfs` | flash chip readable, so a later installation is possible |
| `lan0` and `lan1`, `carrier` = 1 with a cable | Ethernet. The PHY firmware in the image is the i29's own, byte for byte |
| `grx500` between 50 000 and 100 000 (stock: about 85 °C) | The temperature sensor of the processor |
| `cal_wlan0.bin` present | Wi-Fi calibration read from the flash |

**No Wi-Fi in the first start:** the image carries the AX50's Wi-Fi firmware. Errors from `wave600` are expected. In the second start, check that the i29's files arrived and were used:

```sh
dmesg | grep -i -E 'initramfs|initrd|wave600'
ls -l /lib/firmware/ap_ram_gen6b*; iw dev; iw phy | grep -E 'Wiphy|MHz \[' | head
```

`Initrd extends beyond end of memory` or no `Unpacking initramfs` line: `rd_start` was mistyped. The driver has never run on this chip: that it loads its firmware
is already a result. Do not expect a working access point.

From this system: no `sysupgrade`, no `mtd`, no `firstboot`, no `i29-install`. Then cut the power, put the Mac's adapter away, and check that Tenda's
system is back.

## 5. Third start, optional: the watchdog

Only once the first start works. It tells whether a frozen 6.12 restarts by itself, which the boot guard counts on. Add ` grx500_wdt.enable=1` at the end of
`bootargs` (`setenv bootargs ${bootargs} grx500_wdt.enable=1` just before `bootm`). Then, in the 6.12 console:

```sh
dmesg | grep grx500-wdt            # "on: the SoC restarts after about 10 s without a sign of life"
sleep 60; echo still here          # it must not restart a healthy system
kill -STOP 1                       # freezes the process that feeds it
```

Expected: the i29 restarts 30 to 45 s later, on its own, into Tenda's system. At the next 6.12 start, the log says `last reset: watchdog`.
A restart before `kill`, or none after 2 minutes: the driver is wrong. Cut the power and keep the log.

## 6. Way back to Tenda's system, if its kernel or root file system were ever overwritten

**Not needed after a RAM start**, which changes nothing. It is here because the serial console makes it possible, without a clip, as long as U-Boot is intact.
It **erases the settings** (`/overlay`): the Pro stack is installed again afterwards from the backup.

On the Mac, cut the factory file in two and serve both:

```sh
dd if=US_i29V1.0in_V1.0.0.8_ORIG.bin of=~/i29-tftp/uImage bs=64 skip=1 count=32768      # 2 MiB from 0x40
dd if=US_i29V1.0in_V1.0.0.8_ORIG.bin of=~/i29-tftp/rootfs bs=64 skip=32769              # from 0x200040
```

<!-- emu:restore -->
```uboot
# run update_kernel
# run update_rootfs
# reset
```

Each command downloads first and erases only when the file has arrived: with no server, a missing file or a pulled cable, nothing is erased (emulator).
**Do not cut the power between the erase and the end of the write.** If it happens, U-Boot still starts: ESC, and run the same commands again.
