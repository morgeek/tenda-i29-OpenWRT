# Wi-Fi, the other road: MaxLinear's own driver on Linux 6.12

Task T39, 2026-12-17, by the lead. A study from public sources. **When written, nothing was compiled or run (see the updates below):** the sizes below come from reading and counting, not from a build.

**In short: feasible, and better than we thought.** We knew MaxLinear's driver as a 2020-2021 code for Linux 4.9. The manufacturer has published it again on GitHub, up to November 2026: it is based on the Wi-Fi code of **Linux 6.6**, still names **our exact chip**
(`gen6b`, chip `0x0910`, PCI `8086:09d0`), and comes with a matching firmware. It is no longer only a way out if ours fails: it deserves a trial of its own. Along the way, two other projects turned up that matter to the whole port ([section 6](#6-two-other-projects-found-on-the-way)).

**Update 2026-12-18 (T41, by the lead): built, and run on a simulated chip.** The driver builds for our 6.12 kernel with a
patch of about 500 lines ([`research/kernel-6.12/iwlwav/`](../research/kernel-6.12/iwlwav/README.md)); the Research CI builds
its modules. On a model of the i29's chip, inside the whole 6.12 OpenWrt system with 128 MB, it brings up 4 networks on both
bands and a simulated client joins each one with WPA2 ([results](WIFI_DRIVERS_VM_2026-12-18.md)). The maintainer accepted
MaxLinear's firmware licence on 2026-12-17: the matching version is `wlan_7.2.300@r1044+a+233+a+37`, to be put in an add-on
archive on the Mac by `tools/i29_wifi_fw.py --maxlinear`. Its first test on the i29 was a start from RAM on 2026-12-20.

**Result on the real chip (2026-12-20, [HW_FINDINGS_2026-12-20.md](HW_FINDINGS_2026-12-20.md) §19):** the module passes PCIe `0x0910`, calibration, `PSD.bin` and `ProgModel` and creates `wlan0` and `wlan2`, then fails at `data_path_init` (message `0x0407`, firmware assert, res = -4). Plan A, not plan B, runs the i29's Wi-Fi. The risks of §4 below: **byte order** was a real fault (every register read backwards, fixed); **memory**: 1.5 MB
once up, 57 MB free with the whole system in RAM; calibration and flash space: still open.

## 1. What exists

| | Our road today | MaxLinear 2020 | **MaxLinear 2025** |
|---|---|---|---|
| Source | `wave600_wifi` of the AX50 port, plus our `gen6b` patches | [`prpl-foundation/intel/iwlwav-dev`](https://gitlab.com/prpl-foundation/intel/iwlwav-dev), branch `ugw_8.4.2` | [`maxlinear/iwlwav-dev`](https://github.com/maxlinear/iwlwav-dev), `master` `fca8470` (2025-12-12), branch `updk_9.2.3` (2026-11-12) |
| Linux Wi-Fi code it carries | None: uses the kernel's | 5.1 (5.6 in branch `ugw-8.5.2-cleanup`) | **6.6** |
| Our chip `gen6b` | Written by us; runs on it since 2026-12-20 (both bands) | Yes | **Yes**: named in the firmware loading, the statistics and the two-link PCIe mode |
| Firmware it talks to | The i29's own, 6.1.1.72 | Same generation as the i29's | Its own, [`maxlinear/wave_fw_bin`](https://github.com/maxlinear/wave_fw_bin) |
| Several networks, more than 32 clients, channel change, radar | First one written, others missing | Complete | Complete |
| Size | About 15,000 lines | About 150,000 | About 205,000, without the register tables |

Tenda's system works this way today: `mtlk.ko` (1.7 MB) on a `mac80211.ko` and a `cfg80211.ko` supplied with the driver, not those of the kernel. Road B keeps that design.

## 2. Licence

| Part | Licence | For us |
|---|---|---|
| Driver | GPL-2.0 or BSD-2-Clause, at the user's choice (`LICENSE` of the driver; MaxLinear's package says the same). Most files carry only a copyright line | Can be patched and published |
| `cfg80211`, `mac80211` | Linux: GPL-2.0, ISC for some files | Same |
| **Firmware** | MaxLinear's own agreement: install, copy, use, distribute "in binary form only". **Downloading it means accepting it** | Same rule as today: never in Git, never in an artifact. **Not downloaded for this study.** The maintainer decides |

## 3. What it needs outside itself

| Need | Can it do without? |
|---|---|
| Direct path to the network hardware (`net/directconnect_dp_api.h`) | **Yes.** An option, off when the kernel lacks it. Wi-Fi then goes through the processor. It is also where acceleration would plug in later |
| PPA headers, `ltq_cpufreq` | Yes: used by options only |
| `asm/mach-lantiq/lantiq.h` | In the port already |
| Its own `cfg80211` and `mac80211` | **No.** MaxLinear added 16 driver calls (`data_tx`, `get_vap_stats`, `set_mac_acl`...). Replacing them would mean rewriting the top of the driver |
| MaxLinear's `hostapd` (2.10 and 260 patches) | Unknown. The basic access point uses the standard calls. Many patches concern radar, 6 GHz and Wi-Fi 7 |

## 4. The work

MaxLinear's changes to Linux 6.6 are small: about 4,000 changed lines in `net/`. Linux itself changed about 18,000 there between 6.6 and 6.12. So **keep their 6.6 Wi-Fi code and build it for a 6.12 kernel**, as they do for 5.15.

| # | Work | Size | Basis |
|---|---|---|---|
| 1 | Build the four modules for MIPS and 6.12 | S to M | Few kernel functions changed: `asm/unaligned.h` (15 places), `__assign_str` (2), `NETIF_F_NETNS_LOCAL` (5), one `strlcpy`, a few more that only a compiler will show |
| 2 | Package them in place of the kernel's `cfg80211` and of `wave600_wifi` | S | The image already has no OpenWrt `mac80211` |
| 3 | Load the firmware, the calibration and `PSD.bin` of the i29 | S, then rounds on the board | Same names, except the main file: `ap_ram_gen6b_cdb_…` |
| 4 | Standard `hostapd` and `/pro/` on it | M | MaxLinear gave its own additions numbers that Linux 6.7 and later use for other things. To be moved, or removed |
| 5 | Acceleration | L | Write `dc_dp` on top of the port's datapath. Only once the Wi-Fi works |

**Driver and firmware go together.** Of 137 message structures present in both generations, 44 changed. The 2025 driver with the i29's firmware, or the reverse, must not be tried.

### What could stop it

| Risk | Why | How to know |
|---|---|---|
| **Byte order** | MaxLinear builds it for x86 today; the i29 is big-endian. The conversions are still there (619, against 517 in 2020), but nobody may have run them since | First start |
| **Memory** | 128 MiB, and a firmware and driver meant for larger boxes | `free` after loading |
| Calibration | The new firmware must accept the i29's calibration and `PSD.bin` of 2020 | First start |
| Flash space | Perhaps 1 MB more than our driver once compressed (estimate, from the sizes in Tenda's system), to fit in 12,096 KiB with everything else | After the build |

## 5. The first experiment

1. **On a PC:** build the unchanged driver against our 6.12 kernel and count the errors. A day at most says whether work item 1 is S or M. No router.
2. **On the i29, from RAM, nothing written:** the four modules and the firmware in an archive beside the kernel, as `i29-wifi.cpio` today, with `wave600_wifi` not loaded. **The question is one line of the log: does the firmware answer?** It can be asked on the same evening as our own driver.

| Result on the i29 | Then |
|---|---|
| Our driver starts its firmware, MaxLinear's does not | Keep our road |
| MaxLinear's does, ours does not | Change roads: theirs has everything else already |
| Both do | Compare after a week. Theirs has the features; ours is small and uses the kernel's own Wi-Fi code, easier to keep up to date |
| Neither | The fault is below them: PCIe, memory or reset. Compare with T38 |

**Recommendation: do step 1 now**, while waiting for the board, and keep our driver as the first one to try.

## 6. Two other projects found on the way

Both work on the same family of chip, and were not known to us. Read only, not tried.

| Project | What it has | What it changes for the i29 |
|---|---|---|
| **[OpenWrt on FRITZ!Box 7560, 7580, 7590](https://forum.openwrt.org/t/fritz-box-7560-7580-and-7590-support-with-kernel-6-18/254592)**, Linux **6.18** ([kernel](https://github.com/grische/linux/tree/intel-mips-xrx500-v6.18)) | Its author reports four processor threads, DSA Ethernet, PCIe, watchdog and lights at work. **The 7560 is a GRX350, like the i29.** The 7590 AX has our Wi-Fi chip (`8086:09d0`), without a driver yet | **A second recent Linux on the i29's processor**, after the AX50 port we start from, and written independently. Compared with ours in [`PORT_COMPARISON_6.18.md`](PORT_COMPARISON_6.18.md). It has NAND only: no help for the SPI flash |
| **[NexeliaWRT](https://github.com/nexelia/NexeliaWRT/tree/experimental/ax50-linux-7.3)**, AX50, Linux **7.3** | Continues the port we start from. Its author [reports](https://lists.openwrt.org/pipermail/openwrt-devel/2026-December/045342.html) Ethernet and a WPA3 client at work, and asks OpenWrt how to submit it | Corrections of `wave600_wifi` to take over. A chance that this chip family enters OpenWrt itself |

Tasks T40, T41 and T42 of the [board](AGENT_TASKBOARD.md) follow from this page.

## How it was read

`maxlinear/iwlwav-dev` at `fca8470`, `prpl-foundation` `ugw_8.4.2` at `5966401`, Linux `v6.6` and `v6.12` (`net/wireless`, `net/mac80211` and their headers), compared with `diff -w`. Message structures: the bodies in `mhi_umi.h`, comments removed. Firmware: the list of files and the licence only.
