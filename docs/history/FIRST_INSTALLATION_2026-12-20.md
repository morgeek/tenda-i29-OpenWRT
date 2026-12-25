# The first installation of Linux 6.12, on the maintainer's i29, 2026-12-20

> **Archived on 2026-12-25.** Nothing here is a task or a state. The thirteen conditions with what was seen for each, and the procedure as it was followed. To install i29 Pro on another i29: [`FIRST_FLASH_6.12.md`](../guides/FIRST_FLASH_6.12.md).

State: 2026-12-24 (**11/13 validated**: conditions 1 to 5 and 7 to 12; 2 still open: 6 and 13). Three cold starts from RAM (6) and a single green CI commit tried from RAM first (13) remain. Every command below was run on virtual machines with the real files ([report](SIMULATION_FINDINGS.md#4-the-update-paths-rehearsed-from-end-to-end)), and conditions 1–5, 7–11 were verified directly on the board. Only the maintainer decides to start, with the table below in hand.

> **Installed on 2026-12-20** with `i29-install` behind the boot guard, image from CI run `50650866680`
> ([HW_FINDINGS §20](../reference/HW_FINDINGS_2026-12-20.md#20-flashed-612112-antibrick-recovery-and-dual-band-wi-fi-6-data-path-pr-62)), when 9 of the
> 13 conditions below held: 8 was confirmed afterwards, on the installed system, and 12 on 2026-12-23; 6 and 13 are still open. No written
> decision to waive the rule of section 1 was found (audit of 2026-12-21). CI images were installed since with `sysupgrade` through the guard
> ([`STATUS.md`](../STATUS.md)). This page now applies to another i29 still on
> Tenda's layout; on this one, a new system goes in by the guard's paths (`sysupgrade` of a `tenda_i29-guard` image, or
> `i29-flash` from the rescue system). **Up to image 14, the Wi-Fi files are in `/overlay` only (C1):** `sysupgrade` keeps them with the settings. For `i29-flash`, take an image
> completed by `tools/i29_wifi_fw.py image` ([commands](../guides/I29_TRIALS.md#to-install-an-image)): otherwise the i29 comes back without Wi-Fi. From image 13 or older, `sysupgrade` does not keep them either.

U-Boot, its environment and the calibration are never written. As long as U-Boot is intact, Tenda's system can be put back with the serial console.

## 1. Go or no-go

**Every line must be true, seen on this router, and written down with its date.** One "no", or one "I think so": no installation that day. Nothing is lost by waiting.

| # | Condition | How to know | Seen on |
|---|---|---|---|
| 1 | A full backup says `READY`, and a second copy is on another device | `tools/hwtest/full_backup.sh` | 2026-12-20: local copy `READY` (`mtd0..mtd8` ×2 + SHA-256 + `/overlay` + `/etc`, kept off-Git in private backup folder); **2nd copy on NAS verified `11/11` SHA-256 OK (2026-12-20)** |
| 2 | You have the unlocked Tenda image, and its root password | `tools/tenda_unlock.py`; the password opened a session once | 2026-12-20: unlocked image `US_i29V1.0in_V1.0.0.8_telnet_b256.bin` present locally (`11,063,360 B`), root password confirmed by maintainer (kept off-Git) |
| 3 | The serial console works **both ways**: the boot log is readable, ESC gives U-Boot's prompt | [Bench, part B](BENCH_TESTS_2026-12-19.md) | 2026-12-20: verified on `J1` (`115200 8N1`, Pico 2 debugprobe): full U-Boot/Linux boot log, `i29 login:`, `ESC` → `GRX500 #`, `version` & `md.l` ([findings](../reference/HW_FINDINGS_2026-12-20.md#15-verified-uart-j1-pinout--b1-u-boot-register-diff)) |
| 4 | U-Boot receives a whole file over LAN1 without an error | `tftp` of the RAM image, or `tenda_restore.py rehearse` | 2026-12-18, `rehearse` of the 10.96 MB factory file: every piece counted by U-Boot, 5.2 s of 15; the last piece is held back by design, so nothing was written ([results](BENCH_RESULTS_2026-12-18.md#rehearsal-of-the-full-transfer-1916)) |
| 5 | **The way back was really done once**: `run update_kernel` with Tenda's own kernel, then a normal start. Same kernel as today, settings kept | Section 2 | 2026-12-20: `run update_kernel` transferred exact `mtd5.bin` / `UNLOCKED.bin[0x40..+2MiB]` (`2,097,152 B`, SHA-256 `8eff75e281ad...`, `2.4 MiB/s`), `Erased: OK`, `Written: OK`; `reset` booted Tenda `4.9.206` back cleanly with `jffs2 overlay` intact |
| 6 | Linux 6.12 started from RAM **three times in a row from a cold power-on**, without a crash, one of them for an hour or more | [RAM procedure](../guides/UART_RAM_BOOT.md), `i29-report` | |
| 7 | Both sockets work under 6.12, and the flash is read without an error | Same, part 4 | 2026-12-20: `lan0` (`1 Gbps/Full`, `rx=69`, `tx=7`, `phy/rgmii`) + `lan1` (`1 Gbps/Full`, `phy/gmii`) both UP & passing traffic; `9/9` MTD partitions read cleanly to EOF (`4/4` SHA-256 bit-exact vs `4.9` backup). `tenda,i29-guard` already configures `lan0 lan1` with DHCP in `02_network` |
| 8 | **Both Wi-Fi bands work from RAM**: a phone connected to each for an hour, with Internet. Otherwise the installation takes away the Wi-Fi of the house and brings nothing | Second start | 2026-12-20: dual-band Wi-Fi 6 data path verified live on flashed 6.12.112 with PR #62 + patch `0009` (`beacon_prot=0` on 5 GHz): 2.4 GHz WPA2 (`14–15` clients, `32.1 MB RX / 4.6 MB TX`, 0 errors) and 5 GHz WPA3-SAE MFP (`3` clients, `23.3 MB RX / 269.5 MB TX`, 0 errors), live `inactive time` `20–40 ms`, and forced + spontaneous `APP_FATAL` recoveries (~4 s) restore `DMA1-TX ch 7` / `UMT` / `GTK` cleanly ([findings](../reference/HW_FINDINGS_2026-12-20.md#21-5-ghz-wpa3-sae-rejection-post-recovery-dcdpumt-blackout-and-dc-rx-activity-patch-0009)) |
| 9 | The rescue system started from RAM, and **SSH answered at `192.168.2.1`** | Part 6 | 2026-12-20: `i29-rescue.bin` (`1,981,765 B`, `2.1 MiB/s`) booted in 10 s (`Trial from RAM: for this kernel the whole flash is read-only`, `dropbear` listening on `192.168.2.1:22`, `sha256sum /dev/mtd0 = b73429de9a51...`, `mtd0..mtd8/flags = 0x800`, `i29-flash erase yes` refused, `lan0`/`lan1` carrier `1`); also proven on flash 2026-12-20 (3 failed boots → automatic rescue at `192.168.2.1` → clean `i29-flash` without `J1`) |
| 10 | The watchdog restarted a frozen system by itself | Part 5 | 2026-12-20: `i29-ram.bin` with `grx500_wdt.enable=1` stayed up > 100 s healthy; `ubus call system watchdog '{"stop":true}'` triggered hardware SoC reset (`ROM VER: 2.1.0`) after **35.0 s** (`GRX500 #` caught) |
| 11 | The reset button reads "pressed" when it is pressed | [Bench, part D](BENCH_TESTS_2026-12-19.md) | 2026-12-18, [results](BENCH_RESULTS_2026-12-18.md#part-d-the-button-short-presses) |
| 12 | The processor stays under 100 °C after an hour of 6.12 | `i29-report` | 2026-12-23, `5c81b79`, an unchanged CI image, installed: 68 to 71 °C over 10 h 45, measurements included ([HWF §34, §36](../reference/HW_FINDINGS_2026-12-20.md#36-short_path-3-left-on-for-8-h-45-and-a-phone-on-5-ghz-image-5c81b79-2026-12-23-1231-to-2115-local)). 2026-12-21, installed system with Wi-Fi modules copied by hand: 83.2 °C at most in 7 h 50, both bands loaded ([HWF §22](../reference/HW_FINDINGS_2026-12-20.md#22-overnight-soak-directconnect-broadcastmulticast-blackout--reboot-hang-root-cause-2026-12-21)) |
| 13 | The images come from one green CI run, the same as the ones tried from RAM | Run number | Half: since 2026-12-22 the installed image is the unchanged one of a CI run (`50958124060`, `c234dd0`; `51032519422`, `d3a1ee2`; `6cdeea5`; `51276546518`, `5c81b79`; now `51505517930`, `eaf5e5e`), not tried from RAM first |

If 5 fails, or if U-Boot's network loses files: stop, and keep Tenda's system. Conditions 6 to 10 must hold on the **same** commit as the installation.

## 2. The way back, done once while everything still works

It writes the 2 MiB of the kernel partition, with the kernel that is already there. If the power goes, U-Boot still starts: type the same command again. With the files of section 3 in `way-back/`, served by TFTP as in the [RAM procedure](../guides/UART_RAM_BOOT.md#2-on-the-mac):

```uboot
# run update_kernel
# reset
```

Expected: the file arrives, `erase` and `write` without an error, then Tenda's system starts as usual with its settings.

## 3. Prepare the files, the day before

Unzip the artifact `xrx500-6.12-i29-trim-research` of the chosen run in a folder of its own, then:

```sh
python3 tools/i29_prepare_install.py ARTIFACT_FOLDER FACTORY.bin UNLOCKED.bin ~/i29-install
```

`FACTORY.bin` is Tenda's own file. `UNLOCKED.bin` is the image made from it by `tools/tenda_unlock.py`, with **a root password you know**: it is the one that comes back if needed. The plain factory system has a password nobody knows.

It checks everything, puts the i29's Wi-Fi firmware in the image, prepares the way back, and prints the two commands of steps 4 and 5 with their SHA-256. It needs squashfs-tools. On a computer without them, with Docker:

```sh
docker run --rm -v "$PWD:/repo:ro" -v ARTIFACT_FOLDER:/artifact:ro -v FIRMWARE_FOLDER:/fw:ro -v ~/i29-install:/out debian:trixie sh -c \
  'apt-get -qq update && apt-get -qq install -y python3 squashfs-tools && python3 -I -B /repo/tools/i29_prepare_install.py /artifact /fw/FACTORY.bin /fw/UNLOCKED.bin /out/i29'
```

The result holds vendor files: never publish it. Write down the Wi-Fi names, passwords, channels and the fixed address of the current system: **6.12 starts with default settings**, and a backup of the present system cannot be restored in it.

## 4. Installation

A quiet moment: nobody needs the Wi-Fi for two hours, and no storm. The Mac on **LAN1** by cable, the injector in LAN0, the serial console open with `screen -L`, the TFTP server ready with `way-back/`.

| # | Do | Expected | Otherwise |
|---|---|---|---|
| 1 | Restart the router, wait 3 minutes | Tenda's system, normal | Stop |
| 2 | Copy `i29-full.img` and `i29-install` to `/tmp`, by cable | `free` shows 20 MiB available or more afterwards | Restart the router, try again |
| 3 | `chmod 755 /tmp/i29-install`, then **in the serial console** (the Wi-Fi and SSH may stop during the work) | A root shell | |
| 4 | `/tmp/i29-install check /tmp/i29-full.img <SHA-256>` | `Check passed. Nothing was written.` | Stop. Nothing was written |
| 5 | **Last moment to give up.** `/tmp/i29-install write /tmp/i29-full.img <SHA-256> ERASE` | Phases `1/5` to `5/5`, then `Installed. The router restarts.` A few minutes | Table below |

**Do not touch the power, above all at `2/5`.** That block is the only dangerous moment: if the power goes there, nothing starts any more and the serial way back is needed. Before it, Tenda's system still starts. After it, the rescue system does.

| Message | Meaning | Do |
|---|---|---|
| `Nothing was written.` | It refused | Read the reason. Tenda's system goes on after a restart |
| `the factory system was not touched and still starts, with lost settings` | Stopped in phase 1 | Restart, restore the backup |
| `The main system could not be written. The router restarts in the rescue system.` | Phase 5 failed | Section 6 |
| `THE FLASH REFUSES THE FIRST BLOCK` | The guard block is bad | **Do not cut the power.** Same command again. If it insists: section 7, from U-Boot |

## 5. First start

On the serial console: U-Boot, `guard: ...`, then Linux. White LED: main system. Blue LED blinking: rescue system.

1. Wait 4 minutes. Two minutes after its start, the system tells the guard that it works.
2. Find its address: it asks the home router for one by DHCP, under the name `OpenWrt`.
3. `ssh root@<address>`: **no password yet**. Set one at once: `passwd` (or open `/pro/`, which asks for one from the image that has T141 on). Then your key in `/etc/dropbear/authorized_keys`.
4. `i29-state status` must say `main system, 0 attempt(s) not confirmed`. `i29-report` goes with the log.
5. `https://<address>/pro/` (the router made its certificate itself: the browser asks once), login with that password: country, both Wi-Fi networks, name of the router. Then a phone on each band.
6. `i29-cfgbackup save`: a copy of the settings outside `/overlay`.
7. `reboot`, and check again. Then cut the power and put it back, and check again.

Leave the serial console connected for a day.

## 6. If it does not work

| What you see | Do |
|---|---|
| Linux stops, or restarts in a loop | Wait. After three starts that did not work, the guard starts the rescue system by itself. Keep the log |
| It starts, but no network and no Wi-Fi | Serial console: `i29-report`. Then the rescue system: `i29-state rescue; reboot`, or hold the reset button from power-on for about 12 s, until the LED changes |
| The rescue system | Mac at `192.168.2.2` on LAN1, `ssh root@192.168.2.1`. Another main image, completed with the Wi-Fi files (section 3): `i29-flash <image> <SHA-256>`. Back to Tenda: `i29-flash erase yes`, then section 7 |
| Neither main nor rescue | Section 7 |

**More than two hours without a Wi-Fi that works: go back to Tenda.** The log and `i29-report` are what was needed. The repair is better written on a computer than in front of the router.

## 7. Back to Tenda

[Part 7 of the RAM procedure](../guides/UART_RAM_BOOT.md#7-way-back-to-tendas-system-if-its-kernel-or-root-file-system-were-ever-overwritten): `run update_kernel`, `run update_rootfs`, `reset`, then `firstboot -y && reboot` in Tenda's system. Rehearsed from every state, installation cut at the guard
block included. Then the 4.9 Pro stack (branch `legacy`, no longer developed) and the backup, as in [`PRO_STACK_AND_DEPLOYMENT.md`](PRO_STACK_AND_DEPLOYMENT.md). The files in `way-back/` are those of the unlocked image.
