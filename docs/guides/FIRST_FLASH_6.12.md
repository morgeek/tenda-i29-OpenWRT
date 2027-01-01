# Install i29 Pro on a Tenda i29

For somebody who has an i29 with Tenda's own system and has never seen this project. Read the whole page once before you type anything. Nothing is written to the router before [step 5](#5-the-way-back-done-once): until then, cutting the power brings Tenda's system back.

> [!WARNING]
> **No image is published yet**, so step 2 cannot be done from a download (2026-12-25). This page was followed once on a real router, the maintainer's ([record](../history/FIRST_INSTALLATION_2026-12-20.md)). The commands also run on virtual machines with Tenda's real files. What was never done on a board says so.

## 1. Before you decide

| | |
|---|---|
| **Your router** | A Tenda i29 whose label says **V1.0**. No other model, no other revision |
| **What you get** | [What works, and the known defects](../../README.md#state). Read the defects: some stop the network until a restart |
| **What you lose** | Tenda's page and its settings. You start again with new ones. The warranty too, most likely |
| **The dangerous second** | During the installation, one block of the flash is written in about a second. If the power goes at that moment, nothing starts any more, and the way back is the serial console of step 3. That is why it comes first |
| **What is never written** | The boot loader and the calibration of the Wi-Fi. As long as the boot loader is intact, Tenda's system can be put back |

**You need:**

- half a day when nobody needs this Wi-Fi, and no storm;
- the PoE injector of the i29, on the socket **LAN0**, and a network cable from your computer to the socket **LAN1**;
- a USB serial adapter of **3.3 V** (never 5 V), and the i29 open. Its console is four bare pads marked `J1` on the board: three wires, or a row of four pins, have to be soldered there;
- a computer with Linux or macOS, `git`, Python 3 and Docker. Windows was never tried;
- Tenda's official firmware **V1.0.0.8(1975)**, from Tenda's site: `US_i29V1.0in_V1.0.0.8(1975)_CN&EN_TDE01_HighPower.bin`, 10,962,746 bytes, SHA-256 `7aad4bb7e8063c18d1b7d1b5e08c1af9852e9842f0702e8a02e0e24cd8df88ba`. Your router's own firmware files come from it: we may not give them to you.

## 2. Prepare the files

On the computer only. Make two folders in your home: `~/i29-private` for Tenda's file, renamed `FACTORY.bin`, and `~/i29-release` for the release, unzipped. The first number below must be the SHA-256 of [section 1](#1-before-you-decide), and every line of the last command must say `OK`:

```sh
git clone https://github.com/morgeek/tenda-i29-OpenWRT && cd tenda-i29-OpenWRT
sha256sum ~/i29-private/FACTORY.bin                  # macOS: shasum -a 256
(cd ~/i29-release && sha256sum -c SHA256SUMS)
```

Choose a password of 12 characters or more, without a quote: it opens **Tenda's** system, now and if you ever go back to it. Then one command makes everything:

<!-- docker:prepare -->
```sh
mkdir -p ~/i29-install
docker run --rm -v "$PWD:/repo:ro" -v ~/i29-release:/release:ro -v ~/i29-private:/fw:ro -v ~/i29-install:/out debian:trixie sh -c '
  apt-get -qq update && apt-get -qq install -y python3 squashfs-tools openssl > /dev/null && cd /tmp &&
  python3 -I -B /repo/tools/tenda_unlock.py --password "$1" /fw/FACTORY.bin /tmp/UNLOCKED.bin &&
  python3 -I -B /repo/tools/i29_prepare_install.py /release /fw/FACTORY.bin /tmp/UNLOCKED.bin /out/i29' sh 'YOUR-PASSWORD'
```

It ends with `READY in /out/i29`, which is `~/i29-install/i29` on your computer, and two commands with a long number. **Keep them for step 6.** The folder now holds:

| File | For |
|---|---|
| `tftp/` | The starts without writing (step 4) and the way back (step 5) |
| `tenda-unlocked.bin` | Tenda's system with your password: the same system otherwise. The original one lets nobody in |
| `i29-full.img`, `i29-install` | The installation (step 6) |

These files hold Tenda's and Intel's firmware: **never publish them**.

## 3. The console

Without it, stop here: it is what brings the router back if the power goes at the wrong moment. Nor does the installation by [Tenda's own page](ANTIBRICK_DESIGN.md#by-the-page-of-tendas-own-system-a58) replace it: nobody has done that on a router yet. [The four pads of `J1`](UART_RAM_BOOT.md#1-what-you-need) ([PCB photo](../reference/pcb-photos/i29_front_uart_j1.jpg)): **the square one is 3.3 V and stays free**. Adapter RX on TX, adapter TX on RX, GND on GND.

Three terminals on the computer, whose socket has the address `192.168.2.2`:

```sh
sudo ip addr add 192.168.2.2/24 dev enX                      # macOS: sudo ifconfig enX 192.168.2.2 netmask 255.255.255.0
sudo python3 -I tools/tftp_serve.py ~/i29-install/i29/tftp   # leave it running
screen -L /dev/ttyUSB0 115200                                # another terminal. macOS: /dev/cu.usbmodemXXXX
```

`enX` is the name of the socket on your computer. `-L` keeps the log in `screenlog.0`: it is private, it holds the addresses of your router.

Connect the power. You must read the start of Tenda's system. Cut the power, connect it again, and press **ESC** in the first five seconds: the prompt `GRX500 #` appears. **Both must work**: reading, and typing.

Never type at this prompt anything that is not in these pages: [the forbidden commands](UART_RAM_BOOT.md#why-it-is-safe) erase the boot loader.

## 4. Try it without writing

i29 Pro starts from the memory of the router. The flash is read-only in this system. The commands of each start are in the [page of the starts from RAM](UART_RAM_BOOT.md#3-stop-u-boot-load-start): the files already have the right names in `tftp/`.

| | Do | You must see |
|---|---|---|
| **a** | [First start](UART_RAM_BOOT.md#3-stop-u-boot-load-start), then Enter | `Linux version 6.12.`, then a shell. No password |
| **b** | **The backup**, from the computer: `python3 tools/i29_backup.py ~/i29-backup` | `READY`. Copy the folder to a second place. It is private: it identifies your router. `REFUSED`: the installation does not know the boot loader of your router. Stop, and keep Tenda's system |
| **c** | On the console, with something connected to the data socket of the injector too: `ip link set lan0 up; sleep 5; cat /sys/class/net/lan0/carrier /sys/class/net/lan1/carrier` | `1` and `1`: both sockets work |
| **d** | [Second start, with the Wi-Fi](UART_RAM_BOOT.md#3-stop-u-boot-load-start). Then `https://192.168.2.1/pro/` on the computer: choose a password, name both networks, and turn them on. All of it is forgotten at the end of this start. **Leave the country and the channels as they are** | `iw dev` shows two networks. A phone joins each one and opens the same page |
| **e** | Leave it on for an hour, then `i29-report` | It still answers. `grx500` under 100 °C |
| **f** | During this same start, the reset button: press it for **1 or 2 seconds**, twice, with 5 seconds between. Never 5 seconds: that is the factory reset | The light goes out, then comes back. The button works. Once i29 Pro is installed, holding it at power-on calls the rescue system (not tried on a board yet) |
| **g** | [The rescue system](UART_RAM_BOOT.md#6-fourth-start-the-rescue-system), then from the computer `ssh -o UserKnownHostsFile=/dev/null root@192.168.2.1` (each start has a new key: that option forgets it) | A prompt `i29-rescue#`. This is what repairs the router later: **no installation without it** |
| **h** | [The watchdog](UART_RAM_BOOT.md#5-third-start-optional-the-watchdog) | The router restarts by itself after about 35 s |

Something else happens? [What each message means](UART_RAM_BOOT.md#3-stop-u-boot-load-start). Cut the power, and you are back to Tenda's system. Send us the log of the console, without the addresses: a start that fails is a useful result.

## 5. The way back, done once

From here on, the flash is written. The two parts prove that you can come back.

1. **Tenda's system with your password.** Start the router normally. Open its own page, where you always find it, with the password of that page. As it left the factory it answers at `192.168.0.254`: then give the computer a second address first, `sudo ip addr add 192.168.0.2/24 dev enX` (macOS: `sudo ifconfig enX alias 192.168.0.2 netmask 255.255.255.0`). In the part that updates the firmware, give it `tenda-unlocked.bin`. Its settings stay. After the restart, press Enter in the console and log in: `root`, with your password. *(Done on one board.)*
2. **The kernel, by the console.** The server of step 3 still runs. Restart, ESC, then:

   ```uboot
   # run update_kernel
   # reset
   ```

   The file arrives from `tftp/`, then `Erased: OK`, `Written: OK`, and Tenda's system starts as before. If the power goes meanwhile, the boot loader still starts: type the same command again. *(Done on one board.)*

**It fails?** Stop, and keep Tenda's system.

## 6. The installation

### Go or no-go

Every line seen on **your** router, with the same files. One "no", or one "I think so": not today. Nothing is lost by waiting.

| # | Condition | Step |
|---|---|---|
| 1 | The backup says `READY`, and a second copy is elsewhere | 4b |
| 2 | Your password opens Tenda's system | 5 |
| 3 | The console works both ways | 3 |
| 4 | The boot loader receives a whole file without an error | 4a |
| 5 | The way back was done once | 5 |
| 6 | Three starts from RAM after a power cut, none crashed, one of an hour | 4 |
| 7 | Both sockets work | 4c |
| 8 | Both Wi-Fi bands work | 4d |
| 9 | The rescue system answers by SSH | 4g |
| 10 | The watchdog restarts the router | 4h |
| 11 | The reset button is seen when it is pressed | 4f |
| 12 | The processor stays under 100 °C after an hour | 4e |
| 13 | All of this with the files of one release | 2 |

### The steps

The computer stays on **LAN1**, the injector on LAN0, the console open.

| # | Do | You must see | Otherwise |
|---|---|---|---|
| 1 | Restart the router and wait 3 minutes. Log in on the console | Tenda's system | Stop |
| 2 | On the computer: `python3 -m http.server 8000 --bind 192.168.2.2 --directory ~/i29-install/i29` | `Serving HTTP on 192.168.2.2` | |
| 3 | On the console, the commands below | Both files, and `free` shows 20,000 or more in "available" | Restart the router, start again |
| 4 | The first of your two commands: `/tmp/i29-install check …` | `Check passed. Nothing was written.` | Stop. Nothing was written |
| 5 | **Last moment to give up.** The second one: `/tmp/i29-install write … ERASE` | Phases `1/5` to `5/5`, then `Installed. The router restarts.` A few minutes | [The table](#it-stops) |

For line 3. The address is lost at the next restart, and changes nothing in your settings:

<!-- vm:copy -->
```sh
ip addr add 192.168.2.1/24 dev br-lan
cd /tmp
wget http://192.168.2.2:8000/i29-full.img
wget http://192.168.2.2:8000/i29-install
chmod 755 i29-install
free
```

**Do not touch the power, above all at `2/5`:** this is the dangerous second. Before it, Tenda's system still starts. After it, the rescue system does.

### It stops

| Message | Meaning | Do |
|---|---|---|
| `Nothing was written.` | It refused | Read the reason. `another U-Boot` or `the calibration partition does not look right`: not on this router. `copy it again`: line 3 again. Tenda's system goes on after a restart |
| `the factory system was not touched and still starts, with lost settings` | Stopped in phase 1 | Restart: Tenda's system as new, with your password. Its settings are gone: the backup of step 4b is for the worst day, it does not put them back |
| `The main system could not be written. The router restarts in the rescue system.` | Phase 5 failed | [It does not work](#8-it-does-not-work) |
| `THE FLASH REFUSES THE FIRST BLOCK` | The most important block is bad | **Do not cut the power.** Same command again. If it insists: [back to Tenda](#9-back-to-tenda), from the console |

## 7. First start

On the console: the boot loader, `guard: ...`, then Linux. White light: the system. Blue light that blinks: the rescue system.

1. Wait 4 minutes. After two, the system tells the guard that it works.
2. Connect the i29 to your home network: the data socket of the injector, or LAN1. The i29 asks your home router for an address, under the name `OpenWrt`: look for it in the list of devices of that router. It is not there? A computer that is cabled to the i29 reaches it at `169.254.29.29` too (give yourself `169.254.29.2/16` if it has no address). **This address and `fe80::29` are the same on every i29**, so that they can be written here. With two i29 on one network they answer for either: connect the computer to one i29 alone, with its cable to the network taken out, or use the address that the home router gave to each.
3. **It has no password yet.** Open `https://<address>/pro/` at once: it asks you to choose one. The browser warns once about the certificate, which the router made itself.
4. In the page: both Wi-Fi networks, the name of the router. **Leave the country and the channels as they are.** Then a phone on each band.
5. On the console: `i29-state status` must say `main system, 0 attempt(s) not confirmed`. Then `i29-cfgbackup save`: a copy of the settings outside the place where they live.
6. `reboot`, and look again. Then cut the power, connect it again, and look again.

Leave the console connected for a day. Later images go in from `/pro/` or by [`sysupgrade`](I29_TRIALS.md#to-install-an-image), and keep the settings: this page is not needed any more.

## 8. It does not work

| What you see | Do |
|---|---|
| It stops, or restarts in a loop | Wait. After three starts that did not work, the rescue system starts by itself. Keep the log |
| It starts, but no network and no Wi-Fi | On the console: `i29-report`, and keep it. Then the rescue system: `i29-state rescue; reboot` |
| The rescue system | [Put the main system back](#from-the-rescue-system), or go back to Tenda |
| Neither the system nor the rescue system | [Back to Tenda](#9-back-to-tenda) |

**More than two hours without a Wi-Fi that works: go back to Tenda.** The log and `i29-report` are what was needed.

### From the rescue system

It takes the password that you chose in `/pro/`. If it knows none, it says `no password known` and lets nobody in by the network: press Enter in the console, type `passwd`, and choose one. Without an SSH session it tries the main system again after 15 minutes: open the session first, and leave it open.

Computer at `192.168.2.2`, cable on LAN1. The number is the one that `~/i29-install/i29/SHA256SUMS` gives for `main-i29.bin`:

```sh
ssh -o UserKnownHostsFile=/dev/null root@192.168.2.1 'cat > /tmp/main.bin' < ~/i29-install/i29/main-i29.bin
ssh -o UserKnownHostsFile=/dev/null root@192.168.2.1        # then, in this session:
i29-flash /tmp/main.bin <SHA-256>
reboot
```

## 9. Back to Tenda

With the console, the TFTP server of step 3 running, ESC at the start, then [three commands and one more](UART_RAM_BOOT.md#7-way-back-to-tendas-system-if-its-kernel-or-root-file-system-were-ever-overwritten): `run update_kernel`, `run update_rootfs`, `reset`, then in Tenda's system `firstboot -y && reboot`. The files are already in `tftp/`. Tried from every state, a power cut included, with the real boot loader **in an emulator**; on a board, only the first command.

Without the console, Tenda's own network recovery on LAN1 can take a firmware file ([how it works](UBOOT_RECOVERY_G2.md)). Type the command, **then** power the i29 on; cut the power when it says so. `rehearse` writes nothing: only if it passes, `write`, then `firstboot -y && reboot` in Tenda's system.

```sh
sudo python3 -I tools/tenda_restore.py rehearse enX ~/i29-install/i29/tenda-unlocked.bin --other-image
sudo python3 -I tools/tenda_restore.py write enX ~/i29-install/i29/tenda-unlocked.bin ERASE --other-image
```

On a board it answered and received a whole file. **The write itself was only seen in the emulator:** the last resort.
