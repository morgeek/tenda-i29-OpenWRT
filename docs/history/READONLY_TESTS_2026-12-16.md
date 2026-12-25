# Read-only tests on the i29 — 2026-12-16

> **History (2026-12-24):** measured on Tenda's 4.9 system, before Linux 6.12 was installed. Current state: [STATUS.md](../STATUS.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Six tests asked by the maintainer after the [RAM trial](RAM_TRIAL_2026-12-16.md), run from the Mac over Wi-Fi between 09:44 and 10:46 CET.
Nothing was written to flash, no service or Wi-Fi was restarted, no reboot, no kernel module, no `/dev/mem`. Only a few temporary
files in the router's `/tmp`, removed at once. Raw outputs and flash dumps stay on the maintainer's Mac: they hold MAC addresses,
passwords and keys.

## Summary

| # | Test | Result |
|---|---|---|
| 1 | Hardware vs the 6.12 device tree | Addresses, flash layout, LEDs, reset button, PCIe and SPI are right. **One wrong interrupt: `dma3` must be 69, not 77** (fixed in this PR). A few smaller differences to check |
| 2 | Wi-Fi firmware inventory | Every file the 6.12 driver asks for exists under the same name. The Ethernet PHY firmware has a different name |
| 3 | Two full flash reads | Both reads identical for all 9 partitions. U-Boot, both env copies, calibration and kernel unchanged since the earlier dumps |
| 4 | Flash space for the install | **The full set does not fit: about 1,192 KiB needed, 1,124 KiB free.** It fits without `busybox`, with about 46 KiB to spare. `overlay_guard.sh` does not see this |
| 5 | Throughput and offload | 439 to 550 Mbit/s from the Internet; hardware offload carries practically all of it. `iperf3` is not on the Mac: that part was not run |
| 6 | hostapd memory, one hour | No restart. Highest 1,744 kB, peak since start 2,660 kB, for the 8,000 kB limit of the Tenda watchdog |

**Incident:** opening one SSH connection per command hit the router's own SSH rate limit (`i29_ratelimit`: 6 new connections per minute,
burst 10). SSH was refused for about a minute; ping, Wi-Fi and hostapd were not affected. The flash read cut by it was discarded and done
again over one shared connection. **Any tool that opens many SSH or scp connections meets this limit:** use one shared connection
(`ControlMaster`) or one session per batch.

## Test 1 — live hardware vs the 6.12 device tree

Read: live FDT, `/proc/{iomem,interrupts,cmdline,cpuinfo,mtd}`, debugfs `gpio`, `clk`, `pinctrl`, `irq_domain_mapping`, `dma*/ctrl_cfg`,
PCI config space. **The live DTB is identical to [`dumps/2026-12-14/`](../../dumps)`i29.dtb`** (SHA-256 `c54d49e3…2a333a`), already
decompiled in [`raw/2026-12-14/i29.dts`](../raw/2026-12-14/i29.dts). `grx500.dtsi`, the AX50 DTS and parts of the port's drivers were read at
the commit pinned by the CI (`04bbf103`).

Live interrupt numbers are the device tree "shared" number + 7 (SPI 14/15/16 show as 21/22/23). This holds for every interrupt compared.

### Mismatches and missing nodes

| Item | 6.12 device tree | Live system | Weight |
|---|---|---|---|
| **`dma3` interrupt** | `GIC_SHARED 77` | **69** (stock DT `0x45`; live hwirq 76 = 69 + 7) | **Fixed in this PR.** Copied from the AX50 DTS, where the vendor's +8 offset was not removed for this node only. The vendor driver says DMA3 does not really use it, so the effect may be invisible |
| `dma2rx` `dma-desc-in-sram` | `1` | `0` (stock DT; live `ctrl_cfg` shows SRAM only for dma1tx and dma3) | Check. Same value in the AX50 DTS, possibly wanted by the port's driver |
| DMA `txendi` / `rxendi` | absent | `3` on the five controllers | Check the port driver's default |
| PHY 6 on the left switch (`eth0_5`) | absent | present (MDIO `0:06`), shares interrupt 111 with the uplink PHY | Relevant to the suspected shared GPHY |
| Port 5 `phy-mode` | `gmii` | stock DT: `rgmii` on every port | Low |
| Switch and PHY interrupts | absent | switches 48 (L), 45 (R); PHYs 111, 112, 113, 126, 127 | Low if the port polls the PHYs |
| Pin control | absent (known) | SPI0 on pins 15–18, right-switch MDIO on 32 and 33 (open drain), LED controller on 4–6 | Relies on what U-Boot leaves configured. MDIO was not listed in the README |
| CPU 3 | ordinary CPU | Reserved for the MPE firmware; Linux runs on 3 CPUs; interrupts 87, 88, 110 reserved for it | Check what the port does with CPU 3 |
| Timer interrupt 118 (`grx500.dtsi`) | level | edge in the stock DT | Check; comes from the AX50 |
| PCI-side address in `ranges` | `0xa0000000` / `0x9c000000` | BARs at `0xb8000000` / `0xb4000000` | Probably harmless: CPU addresses are right. Not checked in the MIPS PCI code |
| `res` partition | separate, read-only, 1 MiB | the JFFS2 overlay (`0xd00000`–`0xffffff`) covers it | On 6.12 this 1 MiB is unused; it could be given to `firmware` |
| Watchdog, thermal, SSO LEDs, `swreset`, EIP97, MPE, TOE, DMA0, MPS2 | absent | present | Mostly known; EIP97, DMA0 and MPS2 were not in the README list |

### What matches

| Item | Evidence |
|---|---|
| Memory | 128 MiB at `0x20000000`; kernel starts at `0x20020000`, clear of the two reserved boot areas |
| Serial, SPI, GPIO banks, GIC | Same addresses and interrupts |
| Flash | Offsets and sizes equal to `/proc/mtd` for `uboot`, both configs, `calibration`, `res`; `firmware` = kernel + rootfs |
| LEDs, reset button | Pins 35, 36, 34 = `gpio1` 3, 4, 2; green 451 low and red 452 high, consistent with active-low; button input high when released |
| PCIe | Register blocks, interrupts (INTA 136 and 9), reset pins `gpio1` 11 and 29, PHY resets: all equal |
| DMA 1 and 2, CBM, switches, MCPY | Same addresses; DMA and CBM interrupts equal |
| Timer | Interrupts 160, 118, 162 on CPUs 0, 1, 2; clock 200 MHz |

### New PCIe facts

- Both links run at **5 GT/s, one lane** (now in [`HARDWARE_MAP.md`](../reference/HARDWARE_MAP.md)).
- MSI is off. The stock driver uses INTA of the **first** link only (5.6 million interrupts); the second link's interrupt is mapped but
  never requested. **The 6.12 driver must serve both bands from the first link's interrupt.**

### Doc corrections made in this PR

- [`research/kernel-6.12/README.md`](../../research/kernel-6.12/README.md): GPIO bank 0 starts at **480**, not 416 (424–447 is the LED
  controller). Bank 1 at 448 was right, so no pin changes.
- [`HARDWARE_MAP.md`](../reference/HARDWARE_MAP.md): PHY ID `0xd565a408` on the six PHYs, not `…a409`.

## Test 2 — Wi-Fi firmware and calibration

Names, sizes and SHA-256 only; no file copied. The boot is no longer in the kernel buffer, so the files really requested come from
[`raw/2026-12-14/dmesg_boot_full.txt`](../raw/2026-12-14/dmesg_boot_full.txt).

| File expected by the 6.12 driver | On the i29 | Size | SHA-256 (start) |
|---|---|---:|---|
| `ap_ram_gen6b_wrx_600b_real_phy.bin` | yes | 1,572,864 | `b27988cf04b3` |
| `tx_sender_gen6b.bin` | yes | 62,464 | `6ae3e05361bd` |
| `rx_handler_gen6b.bin` | yes | 16,384 | `0551b10356f4` |
| `host_interface_gen6b_dc_mode0.bin` | yes | 12,288 | `6aa4864e032c` |
| `host_interface_gen6b.bin` | yes, not requested by stock at boot | 12,288 | `4538835446bd` |
| `ProgModel_gen6b_Common.bin` | yes | 56,000 | `fb804268af52` |
| `ProgModel_gen6b_Ant_Tx.bin` | yes | 8,000 | `1478681ce18a` |
| `ProgModel_gen6b_Ant_Rx.bin` | yes | 16,000 | `3540395dc05d` |
| `PSD.bin` | yes | 108,828 | `67282980a900` |
| `cal_wlan0.bin` | yes, link to `/tmp/wlanconfig/` | 2,048 | `02c8551f19e5` |
| `lantiq/phy11g_ip_BE.bin` (Ethernet PHY) | **other name:** `ltq_fw_PHY11G_IP_xRx5xx_A21.bin` | 65,536 | `d8269703afd3` |

- Nothing needed for Wi-Fi is missing, and the names match.
- The Ethernet PHY firmware has exactly the size the port requires (65,536 bytes): a renamed copy is the obvious candidate. Not tested.
- `cal_wlan2.bin` is a dead link. Neither driver asks for it: one calibration file serves both bands.
- The live `cal_wlan0.bin` is identical to the one inside the `calibration` partition. On 6.12 it must be extracted at boot.
- `/lib/firmware` is the factory version (nothing overrides it in the overlay); the Wi-Fi files are identical to `/opt/intel/wave/images`.

## Test 3 — two full flash reads

`/dev/mtdNro` read twice for N = 0 to 8, 09:48:22 to 09:49:01.

| Partition | Size | SHA-256 | a = b | Earlier dumps |
|---|---:|---|---|---|
| `mtd0` whole chip | 16,777,216 | `ba4e1ce3fc46b32529f5807e4dcd0c938080e6f32fe4e6dc5801d7f6b5a9df9b` | yes | differs (overlay) |
| `mtd1` uboot | 524,288 | `b73429de9a51c2d5dbfea75162a032ce4cccea0a2a8d67b6968c9ea463d32117` | yes | **identical** |
| `mtd2` ubootconfigA | 131,072 | `d5c3617f5ea9844555579d465b6253f318baf250e764435d639f84a9d90bfb0c` | yes | **identical** (unredacted original) |
| `mtd3` ubootconfigB | 131,072 | `21523f5a6f296e61c8c6bdfa16540f3c82d98d0799f75fa69a42fda03eb0c258` | yes | **identical** (unredacted original) |
| `mtd4` calibration | 262,144 | `998486dd0f1b2521ea9fa6fc4ba0275bde16adaa25e37035e3611220b01a84e5` | yes | **identical** |
| `mtd5` kernel | 2,097,152 | `8eff75e281adc28111f5d4c00222af5890a2a06e1bd47d014d226434084dc0d8` | yes | **identical** |
| `mtd6` rootfs | 12,582,912 | `e7553a763c847936a140fe9479654cc19361d043da9e20de5dcc6d8dab604b52` | yes | differs (overlay) |
| `mtd7` rootfs_data | 3,145,728 | `5f6a106493d9ba189ecbb21ebe55f2574f1d5d2f32dd057f59b29e705b7c5b59` | yes | differs (overlay) |
| `mtd8` res | 1,048,576 | `55f218600a5e97ce375dc4cec95efdbeedca144561c8620b870a17906ab53ec5` | yes | differs (overlay) |

- **Every partition is identical across the two reads**, the live overlay included.
- `mtd0`, `mtd6`, `mtd7`, `mtd8` differ from [`FULL_DUMP_ANALYSIS.md`](FULL_DUMP_ANALYSIS.md) (dump of 2026-12-12): they all contain the
  overlay, which changed since. The 2026-12-12 dump is not on the Mac, so their read-only part was not compared with it.
- Reference: the factory SquashFS alone (8,965,272 bytes at `0x300000`) is `f447c74c4c5fc1a5aea27e7a1e562ee6671c06632e77dcb26ca102391965e862`.
- These are the paired reads T22 lacked, taken from inside Linux. They do not replace a read with the SPI clip.

## Test 4 — flash space for the install

`overlay_guard.sh check`: 46 packages readable, 1,124 KiB free, about 696 KiB needed, 256 KiB reserve. `df`: 3,072 KiB total, 1,948 used.
The guard does not count the CI-built packages; they were measured with the guard's own formula.

| Package | Uncompressed | Estimate in flash |
|---|---:|---:|
| `busybox` 1.37.0 | 538,019 B | 370 KiB |
| `zlib` 1.3.2 | 79,496 B | 52 KiB |
| `libnl-core` 3.12.0 | 96,788 B | 47 KiB |
| `libnl-genl` 3.12.0 | 18,672 B | 10 KiB |
| `i29prod` 2.6.0 (replaces 2.5.0) | 73,998 B | 18 KiB |
| **Extra** | **806,973 B** | **496 KiB** |

| Scenario | Needed | With the 256 KiB reserve (868 KiB usable) | Free space (1,124 KiB) |
|---|---:|---|---|
| What the guard checks today | 696 KiB | fits | fits |
| **Everything** | **1,192 KiB** | **324 KiB over** | **68 KiB over** |
| Everything except `busybox` | 822 KiB | fits, 46 KiB to spare | fits |
| Everything, extra uncompressed | 1,484 KiB | no | no |

- **The guard would accept an install that does not fit.** It must count every package of the install before any real install.
- Replacing `busybox`, `zlib` and `libnl` frees nothing: the factory versions stay in the read-only image.
- The 46 KiB margin is thin: the overlay now holds 1,948 KiB for files that gzip to 1,417 KiB, a ratio of 1.37, while the guard assumes 1.25.

See also [`OVERLAY_SPACE_2026-12-16.md`](OVERLAY_SPACE_2026-12-16.md): what fills the overlay and what can be removed.

**Follow-up, same day (`overlay_guard.sh`):** `check` now takes extra `.ipk` files or directories (`check <repo> <artifacts-dir>`),
counts them, and prints the size of each one. Its JFFS2 factor goes from 125 % to **140 %** of the gzip size, after the 1.37 measured
above. With that factor the figures of the table rise by about 12 %: the base install still fits (about 780 KiB + 256 KiB reserve for
1,124 KiB free), but **everything except `busybox` no longer fits either** (about 920 KiB + 256 KiB). So only the base install plus
`i29prod` 2.6.0 is safe today; `zlib` and `libnl` need room to be made first. To be confirmed by running the new `check` on the router.

## Test 5 — throughput and offload

**`iperf3`: not run** (not on the Mac, nothing installed). So there is no figure for the router alone, and no old/new stack comparison.

Download through the router (AP mode, bridged), Mac on 5 GHz channel 36, 80 MHz, 1,200 Mbit/s link, −42 dBm; 4 × 50 MB per run:

| Run | Throughput | `eth1` received, hardware counter | `eth1` received, seen by the CPU | CPU busy |
|---|---:|---:|---:|---:|
| 1 | 468 Mbit/s | +210.5 MB | +14 kB | 16 % |
| 2 | 439 Mbit/s | +210.5 MB | +39 kB | 18 % |
| 3 | 550 Mbit/s | +210.3 MB | +7 kB | 15 % |

- **Hardware offload works**: the CPU saw under 0.02 % of the traffic, and stayed near idle (13 %).
- `bridge_hw_pct` was 100 before and after (34 bridge entries, all in hardware). It is a state, not a counter; the `eth1` hardware counter
  is the useful one. The PPA session list covers routed sessions only, so it does not move for bridged traffic.
- The line or the server may be the limit: this is a floor for the router, not its maximum.

## Test 6 — hostapd memory over one hour

61 samples, one per minute, 09:44:44 to 10:44:44.

| Process | VmRSS min | VmRSS max | Peak since start (VmHWM) | Share of 8,000 kB (max / peak) |
|---|---:|---:|---:|---|
| 2.4 GHz (`phy0`) | 1,560 kB | 1,744 kB | 2,568 kB | 22 % / 32 % |
| 5 GHz (`phy1`) | 1,332 kB | 1,544 kB | 2,660 kB | 19 % / 33 % |

- **No hostapd restarted** (same PIDs throughout, nothing in the log). Memory does not grow over the hour; the router had 35 h uptime.
  One hour does not rule out a slow leak or a rise with many more clients.
- `MemAvailable` between 33,132 and 33,920 kB, with the RAM trial's `/tmp/pro` still in RAM.

| Cron job | When | Effect |
|---|---|---|
| `check_hostapd.sh` (Tenda) | every minute | starts a missing hostapd |
| `check_hostapd_memory.sh` (Tenda) | every 5 minutes | kills and restarts both if one exceeds 8,000 kB |
| `check_steerd_process.sh` (Tenda) | every 3 minutes | watches steerd |
| `i29-health-guard.sh` (ours) | every 5 minutes | project health check |
| LED schedule (ours) | 23:00 and 07:00 | LEDs off, then on |

The memory watchdog is very unlikely to fire in normal use. For the planned hostapd + `libnl` test, mind `check_hostapd.sh` instead: it
restarts a stopped hostapd within a minute.

## State of the router at the end

Up 1 day 12 h, no reboot, same hostapd PIDs, no `iperf3` running, nothing of these tests left in `/tmp`. **The overlay is unchanged:**
`mtd7` read again at 10:45 has the SHA-256 of 09:49, and `/overlay` still has 1,124 KiB free.

## What changes for the project

| Track | Consequence |
|---|---|
| A. Pro stack | **The real install must not include the new `busybox` as it stands**, and `overlay_guard.sh` must count every package before an install (follow-up). Offload and hostapd behaviour are fine |
| B. Hardware control | Paired full reads now exist (T22); every read-only partition is stable since 2026-12-14. The SPI clip read remains the reference |
| C. Linux 6.12 | One DT bug fixed before any boot; firmware files all present; the driver must serve both bands from the first PCIe link's interrupt; list of DT points to check before the first boot |
