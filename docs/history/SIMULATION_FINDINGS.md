# What the simulations taught us

> **Archived on 2026-12-25.** Nothing here is a task or a state. What it taught is in [`AGENTS.md`](../../AGENTS.md#3-how-to-work).

State: 2026-12-17. **Historical simulation record:** its T15 rehearsal and first-boot estimates predate the successful Linux 6.12 RAM boot and flash installation on 2026-12-20. Use [STABILITY_STATUS.md](STABILITY_STATUS.md) for current proof and [PATH_TO_THE_GOAL.md](PATH_TO_THE_GOAL.md) for the current plan; the maintainer discontinued all 4.9 stack work on 2026-12-21.

**In short:** nearly everything that can go wrong above the kernel was found without the router, including seven faults that would each have ruined a session at the bench or an installation. When written (2026-12-17), none of this said that
Linux 6.12 runs on the i29. It has run there since 2026-12-20, then was installed ([HW_FINDINGS](../reference/HW_FINDINGS_2026-12-20.md) §16-22).

## 1. What is simulated, and what is real in it

| Simulator | Real in it | Replaced | Runs |
|---|---|---|---|
| **U-Boot in Unicorn** ([`tools/emu_uboot*.py`](../../tools)) | The i29's own boot loader, instruction by instruction: countdown, commands, TFTP, Tenda recovery, flash commands | Ethernet driver, flash chip, serial port | CI |
| **Boot guard and installer** ([`antibrick/test_*.py`](../../research/kernel-6.12/antibrick)) | The guard under that U-Boot; the installer's code; a power cut at any write | The flash | CI |
| **Rescue system on QEMU** ([`test_rescue_vm.py`](../../research/kernel-6.12/antibrick/test_rescue_vm.py)) | Its programs, its logins, JFFS2 | Kernel for another board, network card | CI |
| **Tenda's whole system on QEMU** ([`i29_vm.py`](../../tests/vm/i29_vm.py), [`i29_upgrade_paths.py`](../../tests/vm/i29_upgrade_paths.py)) | Root file system of the factory firmware, started by its own scripts: `procd`, `ucloud`, `steerd`, telnet, firewall, `/overlay` in flash | Kernel 4.9.206, Wi-Fi, switch | By hand: needs the owner's factory file |
| **The whole 6.12 system on QEMU** (same script) | Root file system of the image built by the CI, its first start, `/pro/`, `hostapd` | Kernel for another board, simulated radios | CI |
| **Flash driver against a model of the controller** ([`test_grx500_spi.py`](../../research/kernel-6.12/soc/test_grx500_spi.py)) | The kernel's driver, as patched for the i29 | The chip, modelled from Tenda's driver | CI |
| **Wi-Fi driver against a fake firmware** ([`wave600-gen6b/mock`](../../research/kernel-6.12/wave600-gen6b)) | Our changes to the 6.12 driver | The chip and its firmware | CI |

## 2. Faults found that way

Each one was invisible to the tests that existed before. All are fixed.

| Fault | Seen by | Without it |
|---|---|---|
| **The 6.12 image had no Wi-Fi scripts** (`wifi-scripts`). OpenWrt gets them with its own `kmod-cfg80211`; the driver of this port has `cfg80211` inside, so nothing asked for them | Starting the real image as a whole | No Wi-Fi at all, whatever the driver does, and weeks spent suspecting the driver |
| **The rescue system was deaf**: no firmware for the Ethernet ports, and its address could go to the inside of the switch | Reading the drivers while preparing its trial | A failed installation could only be repaired with the serial console |
| **`i29-install` refused to write on a running Tenda system**: Linux may refuse to make `/overlay` read-only under an overlay root | Running it among Tenda's own services | The installation stops on the day, nothing written |
| **The RAM test image could format the settings of the stock system** | Following OpenWrt's `mount_root done` | The "harmless" first trial erases `/overlay` |
| **A piece received twice went unnoticed** by the first version of `tenda_restore.py` | Faults put on the simulated cable | U-Boot writes a shifted system |
| **The way back to Tenda led to a system nobody can log in to**: the plain factory image has an unknown root password, and Tenda has disabled the failsafe key we counted on | Reading the factory scripts, then typing our own commands in its system | Back on Tenda, locked out, with the settings of 6.12 in place. Now: the unlocked image, and a [start with a shell](../guides/UART_RAM_BOOT.md#7-way-back-to-tendas-system-if-its-kernel-or-root-file-system-were-ever-overwritten) |
| **Both Wi-Fi drivers would have stopped at their first exchange with the chip**: plan A rang the wrong mailbox and read messages at wrong places, and put the buffers where the i29's firmware does not look for them; plan B read every register backwards | A model of the chip given the i29's own bridge, addresses and message sizes, then Tenda's driver disassembled ([details](WIFI_DRIVERS_VM_2026-12-18.md#2-faults-found)) | No Wi-Fi at all, and with the switch, management frames written to address 0 |
| **Every i29 would have had the same address on its second network** (`02:00:00:00:00:00`): neither driver gives its radios an address | The whole OpenWrt system on the simulated chip | Address clashes between i29s, and between their two bands |
| **6.12 could not read the flash**: wrong interrupt register and wrong chip select for this chip's SPI controller ([details](DTS_REVIEW.md#1-the-two-faults)) | Comparing our device tree with Tenda's, then reading Tenda's driver | A kernel that starts without calibration, settings or boot guard, and a rescue system that cannot repair |
| RSA keys refused by the rescue system | Comparing with the key used on this router | Locked out of the rescue system |
| `sysupgrade`-style backup refused when deleted files are hard links of one another (recent kernels) | T15 on Tenda's system | `overlay_guard.sh` stops before the update. Not seen on the i29's 4.9 kernel |
| `wpad-basic` has no 802.11v; stock encryption names leave no Wi-Fi; a static address starts a DHCP server; `usteer` moves no Linux or Android client | A true OpenWrt 25.12 with simulated radios ([`STEERING_6.12.md`](../reference/STEERING_6.12.md)) | Features that look right in `/pro/` and do nothing, or a second DHCP server at home |

## 3. What we now know about the i29

**U-Boot** ([details](../guides/UBOOT_RECOVERY_G2.md))
- It takes only `ethaddr` from the flash environment. A changed `bootcmd` or `ipaddr` there is ignored: no way in through the environment, and no way to brick with it either.
- Only ESC stops the countdown. Its network exists on LAN1 only.
- It believes in 224 MiB of RAM; the board has 128, which repeat. It runs in that repeated part: nothing may be loaded between `0x85a00000` and `0x86100000`, and a kernel must be loaded at `0x84000000`, not at its default address.
- The Tenda recovery listens at every power-on, before any kernel. It checks neither the order nor the number of what it receives, only erases once it has the last piece, and allows 15 s.
- It never erases the last 1 MiB, nor do `update_kernel` and `update_rootfs`.

**Tenda's system**
- `/overlay` is at a fixed place whatever the size of the root file system, and takes the whole of that last 1 MiB. After a way back from another system it finds the old files again, **password included**: `firstboot -y` clears them.
- It is a normal OpenWrt of its time. Unlocked, it starts on a virtual machine with all its services, which makes a complete rehearsal of T15 possible.
- Its failsafe mode is disabled, and its root password unknown. Only the unlocked image lets someone in.
- Tenda's start script restarts the router again and again if `/etc/config/wireless` is missing.

**Linux 6.12 on this board** (from the sources and the device tree, not from the chip)
- It sees the RAM at another physical address than U-Boot. A second file for Linux is loaded at `0xa5000000` and announced at `0x65000000`.
- No Ethernet port starts without `phy11g_ip_BE.bin`. `eth0` is the inside of the switch and always says "connected".

## 4. The update paths, rehearsed from end to end

With the real files: the factory firmware 1.0.0.8 (1975), the modified firmware v4.2.0 rebuilt from its tag, the release binaries, and the 6.12 image with the i29's Wi-Fi firmware.

| From | To | Result |
|---|---|---|
| Tenda, unlocked by `build_final.py` | Pro stack v4.2.0 | Installs over telnet. 2,092 KiB of `/overlay` used (1,948 on the i29). SSH, HTTPS, `/pro/` after a restart |
| v4.2.0 | Current stack, steps of [T15](HARDWARE_SESSION_T15.md) | Every step passes, settings kept, 864 KiB left |
| Tenda, unlocked only | Linux 6.12 | Installed over telnet, byte for byte; the real U-Boot then starts it |
| v4.2.0 | Linux 6.12 | The same over SSH; the system starts, `/pro/` answers, the guard is told that it works, settings survive a restart |
| Any state, a cut installation included | Back to Tenda | [Eight states, two ways](../guides/UART_RAM_BOOT.md#7-way-back-to-tendas-system-if-its-kernel-or-root-file-system-were-ever-overwritten) |

Two differences with the i29, known and harmless for the result: `verify_on_device.sh` reports the kernel, which is not 4.9.206; and Tenda's `fw3` starts there without its user chains, so the SSH limit is not in place after a
restart. The i29 has them (`[OK]` on 2026-12-17). **Check that line again after the restart of T15.**

## 5. How to work, learned the hard way

1. **Start the whole thing, not only its parts.** Every part of the 6.12 image had its tests and passed. The image had no Wi-Fi. The tests had used OpenWrt's own image, which brings the missing package.
2. **Put the new program where it will really run.** The installer had passed 76 power cuts on a bare system, and failed at once among Tenda's services.
3. **Ask the tool to do the forbidden thing.** "Read-only" was only believed once `flashcp`, `dd` and `flash_eraseall` had been run against it and the flash compared byte for byte.
4. **Break the cable on purpose**, and the power at every step. The worst faults are the silent ones.
5. **Run the commands from the document.** The tests read `UART_RAM_BOOT.md` and type what it says, so the page cannot drift from what was tried.
6. **Suspect the simulator first.** About half of the failures were its own: a command line cut at 255 characters, no VLAN filtering in its kernel, Windows line endings, a shell typo. Look inside before you conclude.
7. **"The closest match" is a guess.** The flash controller's entry had been chosen because it looked like the right one. Tenda's own driver, read instruction by instruction, said otherwise.
8. **A fake command hides faults.** A fake `uci` never fails; the real one does.

## 6. What no simulation can say

| Question | What will tell |
|---|---|
| Does the 6.12 kernel start on this chip? | [First start from RAM](../guides/UART_RAM_BOOT.md), without any risk for the flash |
| Do the two Ethernet ports work? | Same start, then SSH to the rescue system |
| Does the Wi-Fi chip accept its firmware and our driver? | Second start |
| Does U-Boot answer on LAN1, and how fast? | `tenda_restore.py rehearse`, which writes nothing |
| Does the watchdog bite? Are the temperatures right? Is offload fast? | Third start, then measurements |

**Estimates of the lead, 2026-12-17. Judgement, not measurement:** T15 succeeds, about 95 %; a way back to Tenda with a tested serial console, about 95 %; 6.12 starts at the first try, about 60 %; wired network at the first try, about 50 %; Wi-Fi at
the first try, about 20 %; everything works in the end after corrections on the board, about 60 %. The first RAM start will change these numbers more than any further simulation.

## 7. Running them again

CI runs everything marked so above. By hand, with the factory file on your own computer: see the heads of [`i29_upgrade_paths.py`](../../tests/vm/i29_upgrade_paths.py),
[`test_install_tenda_vm.py`](../../research/kernel-6.12/antibrick/test_install_tenda_vm.py) and [`test_way_back_vm.py`](../../research/kernel-6.12/antibrick/test_way_back_vm.py). The machine's kernels come from
[`rescue/build-malta.sh`](../../research/kernel-6.12/antibrick/rescue/build-malta.sh). The flash files these tests produce hold vendor firmware: never publish them.
