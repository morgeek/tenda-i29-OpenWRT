# M7 / Gate G1 — Recent kernel keeping Wi-Fi 6 (WAV600) + PPA: source availability

Status: **second pass, 2026-12-14 — verdict revised, see the section below** (first pass: desk research). Several sources could not be read
(OpenWrt i29 ToH page blocked, Tenda GPL pages 404, prpl GitLab search thin): most negative findings
are *absence of evidence*, not proof. Verdict to be revisited when the items in "Next steps" return.

## Current lead verdict (2026-12-14, late) — feasible, not yet proven

| Pillar | State | Remaining risk |
|---|---|---|
| SoC + kernel 6.12 | Community port boots GRX350 (SMP, EVA, CPS) | Port is "bring-up" quality, one maintainer |
| Wi-Fi 6 | Same PCI ID, **same topology** as the AX50 (one dual-PCI WAVE600, one calibration file) | **Revision B (`gen6b`, chip `0x0910` = B0; AX50 = A0 `0x0900`).** Per vendor `iwlwav` 8.5.2 ([`WAV600_GEN6B_STUDY.md`](WAV600_GEN6B_STUDY.md)), A0 and B0 share one card type and one code path; the differences are the file names, `HOST_IF_ACC` (`0xA0255000` → `0xA0257000`), host-IF counters and the stats layout. The B0 images fit the same IRAM windows.
**Protocol comparison** ([`WAV600_GEN6B_STUDY.md`](WAV600_GEN6B_STUDY.md) §5):
- The community driver speaks the **old** UMI numbering (iwlwav `ugw-8.4.1`, with `SET_MIB`/`ACTIVATE`).
- The i29 `mtlk.ko` uses the **new** numbering. Evidence: 8 out of 8 discriminating message IDs, found by a heuristic immediate scan, not by disassembly.
- The new numbering has no MIB/`ACTIVATE`/`VAP_DB` messages, so the bring-up sequence must be redone.
- The `PSD.bin` fix is simple: raise the 62-row cap and keep at most 31 single fields.
- `.scd` files are logger databases, never loaded.
- **Revised estimate: about 3 weeks (2.5–4) to beaconing radios.** This is a protocol port, not a rename. The `mtlk.ko` disassembly (`WAV600_GEN6B_STUDY.md` §6) pins the i29 to the **8.4.2 generation**: new IDs, 8.4.2 structs and CHI. The struct work is therefore a copy from public headers. Limit: one SSID per radio upstream |
| PPA-equivalent offload | PAE NAT/NAPT via nftables `flow_offloading_hw`, Wi-Fi included, built as modules (CI gate green, run 2) | Throughput and session parity with the stock PPA not measured |
| Kernel size | **Run 3 (`Device/tenda_i29`, 2026-12-15): L1 trim = 2,696,715 B (128.6 %), L2 trim + `-Os` = 2,287,111 B (109.1 %, 189,959 B over).** **`flash_flash` settled** (env A and B, `docs/raw/2026-12-14/T21_findings.md`): `sf probe 1 25000000; sf read ${loadaddr} 100000 200000; run addmisc; bootm ${loadaddr}`, a **fixed 2 MiB read** from `0x100000` | With the stock env, a kernel image > 2 MiB is truncated and `bootm` rejects it (data CRC). Two options. (a) Fit ≤ 2,097,152 B. (b) **One env edit** (`sf read … 100000 <larger>`, plus a matching rootfs offset in our DTS); this is the same kind of write as the TFTP test loop. Prototyping is unaffected (TFTP RAM boot) |
| Recovery without UART | Listener proven statically and by emulation, PoE socket only; TFTP-with-fallback boot analysed | Live handshake not yet obtained; **SPI clip backup (A1)** is the real safety net |
| i29 DTS | Facts gathered (`HARDWARE_MAP.md`); T22 Q5 to finish | Port mapping (switch L/R, GPHY mux) differs from the AX50 |

Hardest technical item: the **gen6b** Wi-Fi path. Hardest process item: the first live test,
which needs an env write or the listener, and a full backup beforehand.

## Verdict (first pass — superseded for Wi-Fi 6 by the second pass)

| Target | Rating | Why |
|---|---|---|
| Kernel 5.15 / 6.x **with** WAV600 + PPA | **Not feasible today** | No public WAV600 driver source for any 5.x/6.x kernel was found; PPA / MPE / CBM / datapath / GSWIP-3 exist only as vendor (Intel UGW) patches for 4.9. |
| Kernel 4.9.x newer than 4.9.206 (e.g. 4.9.337) **with** WAV600 + PPA | Feasible with major effort, **if** the UGW patch set + WAV600 sources are obtained | Community builds from Intel UGW 7.5.1.x GPL drops booted 4.9.268. |
| Kernel 4.14 | Attempted by the community: built, **panicked** (MIPS GIC IRQ changes); abandoned | — |
| Mainline kernel **without** Wi-Fi 6 / PPA | Major porting effort (no xrx500 support upstream), loses the features the maintainer wants to keep | Rejected by the maintainer's goal. |

## Second pass (2026-12-14) — a working Linux 6.12 port exists ✔

**`mordesku/openwrt-tp-link-ax50`** (<https://github.com/mordesku/openwrt-tp-link-ax50>, branch
`archer-ax50v1eu`, last push 2026-12-13): OpenWrt **25.12.6 on Linux 6.12.112** for the TP-Link
Archer AX50 v1 = **GRX350 + WAV654**, the same SoC family and Wi-Fi generation as the i29. Checked
through the GitHub API:
- ✔ a `target/linux/lantiq/xrx500` target (`config-6.12`, `image/xrx500.mk`) and GPL-2.0 kernel
  patches `410`–`419`: GRX500 GSWIP MDIO, **ethernet datapath**, GPIO, PCIe, **`wave600` Wi-Fi**,
  DSA tag + switch, **PAE** and **UMT** (`418`, `419` — PAE = the GRX500 packet engine: offload
  status to be checked).
- ✔ Issue #1 (2026-11-30): both radios (`phy0` 2.4 GHz, `phy1` 5 GHz) up with the **`wave600_wifi`**
  cfg80211 driver — a *reimplemented* FullMAC driver (vendor iwlwav/mtlk used as reference) — and a
  known limit: **one SSID per radio** (second VAP fails with `-ENOSPC`).
- ~ Vendor sources for reference/fallback (kernel 4.9 only): <https://gitlab.com/prpl-foundation/intel/iwlwav-dev>
  (branches `ugw-8.4.1`, `ugw-8.4.2-cleanup`), <https://github.com/prplfoundation/feed-intel>
  (archived, `intel-19.07`: `ppa`, `directconnect_dp`, `intel_mips`, switch API), TP-Link AX50 v1 GPL
  (UGW 7.5.1.x), <https://github.com/Aleck59/ax50-openwrt> (prplWrt 19.07/4.9, PPA disabled).

**Port details (read 2026-12-14 at commit `04bbf1038a66`, 2026-12-13):**
- `target/linux/lantiq/Makefile`: `KERNEL_PATCHVER:=6.12`, new subtarget `xrx500` next to xrx200/xway/falcon/ase.
- `xrx500/target.mk`: `CPU_TYPE:=interaptiv`, **`DISABLE_MIPS16:=1`** (the GRX500 kernel hard-disables
  MIPS16: same constraint as the i29, `AGENTS.md`), `FEATURES: squashfs nand ramdisk`, default
  packages `kmod-leds-gpio kmod-gpio-button-hotplug kmod-grx500-switch`.
- `image/xrx500.mk`: only device `tplink_archer-ax50-v1` (**NAND**, 128 KiB blocks, UBIFS),
  `DEVICE_DTS := grx500_tplink_archer-ax50-v1-slot-b`, `KERNEL_LOADADDR/ENTRY := 0xa0020000`,
  `KERNEL := kernel-bin | append-dtb | lzma | uImage lzma`, packages `kmod-wave600-wifi
  wpad-basic-openssl iw wireless-regdb` + USB. An i29 device needs its own DTS (SPI NOR
  layout of `VERIFIED_FACTS.md`) and an image recipe producing the Tenda external wrapper.
- Size gate: CI workflow [`research-kernel-xrx500.yml`](../.github/workflows/research-kernel-xrx500.yml)
  builds this port as is and reports every kernel image size against the i29's 2,097,152-byte
  `mtd5` in the run summary (research only, nothing shipped).

**Size gate result (2026-12-14, CI run 49355004036, port `04bbf1038a66`, stock AX50 config):**

| Image | Bytes | vs i29 `mtd5` (2,097,152 B) |
|---|---:|---:|
| `tplink_archer-ax50-v1-kernel.bin` (`kernel-bin \| append-dtb \| lzma \| uImage lzma`: what would go in `mtd5`) | 3,249,843 | **155.0 %** |
| `…-initramfs-kernel.bin` | 8,237,947 | 392.8 % |
| `vmlinux` (uncompressed) | 10,975,264 | — |

**The 6.12 kernel does not fit as is: about 1.15 MiB (−36 %) too large.** Two ways forward:
- **Trim the kernel config** (the AX50 config carries NAND/UBI/UBIFS, USB 3 + DWC3 + USB networking,
  which the i29 does not need; move non-boot drivers to modules in the rootfs; drop debug/kallsyms
  extras). A −36 % gain is ambitious: to be measured with a trimmed config in the same workflow.
- **Re-partition** (enlarge the kernel area at the expense of the 12 MiB rootfs): depends on how
  U-Boot loads the kernel (fixed `mtd5` offset/size in `bootcmd`?) → needs the **T21** U-Boot
  analysis first, and raises the stakes of a recovery path without UART.

**External agents' findings (2026-12-14, draft PRs [#3](https://github.com/morgeek/tenda-i29-OpenWRT/pull/3) T21 and [#5](https://github.com/morgeek/tenda-i29-OpenWRT/pull/5), not merged yet) — impact on M7:**
- **G2 (recovery without UART): plausible, strongly supported statically, not yet proven.** The i29 U-Boot
  2016.07-INTEL runs a Tenda **raw-Ethernet upgrade listener** (EtherType `0x5151` request / `0x5252`
  data, `"TENDA_UPGRADE"`) for ~5 s at **every** power-on, before `bootcmd`. It writes the image
  payload contiguously from flash `0x100000` and **never writes `0x000000–0x0FFFFF`** (U-Boot, env,
  calibration). A hanging kernel is therefore recoverable by power cycle. Next: passive capture,
  handshake-only test, then an open sender tool (`docs/UBOOT_RECOVERY_G2.md` in PR #3).
- **Stock kernel uses 2,076,624 B of the 2,097,152 B `mtd5`** (only ~20 KiB free).
- **The 2 MiB kernel limit may be soft for a custom kernel:** the network upgrade writes kernel +
  rootfs as one contiguous payload, and a custom kernel defines its own partitions (DTS) instead
  of the U-Boot `mtdparts` (`2m(kernel),12m(rootfs)`). What remains fixed is how U-Boot reads the
  kernel: **`bootcmd=run flash_flash` — the value of `flash_flash` (read offset/size: fixed
  `0x200000`, or uImage-header driven?) is the open question** that decides whether the 3.25 MB
  6.12 image can boot without touching U-Boot. To read from the existing `mtd2` dump.
- Flash facts for any new layout: SPI NOR 64 KiB erase blocks; the stock kernel puts
  `rootfs_data` at a **fixed `0xD00000`** (3 MiB, overlapping `res`): SquashFS hard ceiling 10 MiB;
  a custom kernel could place `rootfs_data` after the SquashFS (one 13 MiB pool shared with the kernel).

**Revised verdict:** a recent kernel **with Wi-Fi 6** on GRX350 is **feasible** via the AX50 6.12
port (community, GPL). **PPA/MPE offload on 6.12: unknown** (vendor PPA is 4.9-only; the PAE/UMT
patches are the candidate). **i29-specific blockers to check first:**
1. **Kernel partition = 2 MiB** on the i29 (`mtd5`): does a 6.12 xrx500 kernel fit (size of the AX50
   kernel image), or is a re-partition needed (then G2 matters even more)?
2. WAV600 **firmware/calibration**: reuse the i29's `/lib/firmware` + `calibration` MTD with
   `wave600_wifi` (format compatibility with the AX50's WAV654).
3. Device tree for the i29 (switch ports, LEDs, reset button, flash layout: SPI NOR vs AX50 NAND).
4. Multi-SSID limit (guest/IoT SSIDs are used by this project) and PAE offload state.

## Third pass (2026-12-14) — source read of the port at `04bbf10`, trimmed-config CI

Read from the port's tree (`target/linux/lantiq/{patches-6.12,files,xrx500,modules.mk}`):

- **Hardware NAT offload exists on 6.12 ✔ — the PPA equivalent.** `files/drivers/net/ethernet/grx500-pae.c`
  (patch 418) programs the GRX500 **PAE** routing table (NAT/NAPT sessions, IPv4/IPv6, PPPoE, MTU,
  MAC tables). That is the engine the stock PPA drives. `grx500-datapath.c` exposes it through the
  **standard nftables flow-offload path** (`ndo_setup_tc` → `TC_SETUP_FT` / `CLSFLOWER`,
  `FLOW_ACTION_MANGLE` → NAT/NAPT), and `wave600_dma.c` plugs the Wi-Fi netdev into it
  (`wave600_ndo_setup_tc` → `grx500_dcdp_setup_tc`). User side: firewall4 `flow_offloading_hw`
  plus `kmod-nft-offload`. No MPE firmware is involved. Throughput and session-count parity with the stock PPA
  (`2048` entries) is **not measured**. `grx500-umt.c` (patch 419) is a UMT/DMA sync helper, not
  an offload engine.
- **Packaging:** `kmod-grx500-switch` = mdio + gswip + **pae** + umt + datapath + DSA (autoload 40);
  `kmod-wave600-wifi` = cfg80211 + `wave600_wifi` (autoload 60). All are **modules**: they weigh on the
  rootfs, not on the 2 MiB kernel partition.
- **⚠ New blocker: Wi-Fi chip revision.** `wave600_pci.c` matches only PCI ID **`0x09d0`** (WAV654), and
  the driver loads **`gen6`** firmware (`ap_ram_gen6_wrx_600_real_phy.bin`, `ProgModel_gen6_*`,
  `host_interface_gen6.bin`). The i29 ships **`gen6b`** firmware (`ap_ram_gen6b_wrx_600b_real_phy.bin`,
  `tx_sender_gen6b.bin`, `ProgModel_gen6b_Common.bin`, see `FLASH_LAYOUT_AND_UBOOT_NOTES.md` §6),
  i.e. a **later WAV600 revision ("600B")**.
  **Router data (maintainer, read-only, 2026-12-14):**
  - **PCI IDs:** two endpoints `8086:09d0`, each behind its own Lantiq root port `1bef:0030`.
    The PCI ID is therefore **already matched** by `wave600_pci.c`: no new PCI ID is needed.
  - **Vendor stack:** `mtlk` 6.1.0, `FW_WLAN` 6.1.1.72 (Dec 2020). Interfaces `wlan0` (2.4 GHz) and `wlan2` (5 GHz).
  - **`/lib/firmware`:** `ap_ram_gen6b_wrx_600b_real_phy.bin`, `{host_interface,rx_handler,tx_sender}_gen6b.{bin,scd}`,
    `host_interface_gen6b_dc_mode0..3.bin`, `ProgModel_gen6b_*`, `PSD.bin`, `fw_scd_file.scd`,
    `shared_header_checksum.txt`, `mpe_fw_be.img` (PPA/MPE), `ltq_fw_PHY11G_IP_xRx5xx_A21.bin` (GPHY).
  - **Calibration:** `cal_wlan0/2.bin` are rebuilt at every boot in `/tmp/wlanconfig` from the `calibration` MTD.

  **Revision B is not a rename.** Same-name images differ in size between the AX50 `gen6` and the i29 `gen6b` sets:

  | Image | AX50 `gen6` (bytes) | i29 `gen6b` (bytes) |
  |---|---:|---:|
  | `host_interface` | 4,656 | 12,288 |
  | `rx_handler` | 9,928 | 16,384 |
  | `tx_sender` | 30,752 | 62,464 |
  | `ProgModel_Common` | 48,000 | 56,000 |
  | `PSD.bin` | 96,184 | 108,828 |

  `ap_ram` is 1,572,864 B in both sets.
  - The `.scd` files and `shared_header_checksum.txt` suggest that the host↔firmware shared-RAM
    header is versioned.
  - The port therefore needs a `gen6b` path: detect revision B via `chip_rev` / the CIS
    `hw_rev`, use the `gen6b` firmware names, and align the IPC/shared-RAM structures with the
    vendor `gen6b` code. The B0 paths in MaxLinear `iwlwav` (4.9, prpl) are the reference.
  - The i29's own firmware files are reused, extracted from the factory image like everything else
    (never committed). A public `wave_fw_bin` copy would matter only to pick a firmware version
    matching the shared header.
  - **Open: topology.** On the AX50, **one** WAV654 in *dual-PCI* mode also shows **two** `09d0`
    endpoints (main + data-only AUX endpoint reading `chip_id = 0`; see `wave600_pci.c`). The i29
    readout is compatible with **two chips (one per band)** and with **one dual-PCI chip**.
    `wlan0`/`wlan2` is the vendor naming in both cases.
  - **Read-only check:** `dmesg | grep -iE 'aux|dual|chip|card'`
    (the vendor prints `PCI AUX Initialization finished` for an AUX endpoint), or PCB inspection.
- **i29 DTS gap:** `grx500.dtsi` has no SPI/SSC node (the AX50 is NAND). The kernel side is ready
  (`CONFIG_SPI_LANTIQ_SSC=y`, `CONFIG_MTD_SPI_NOR=y` in the lantiq config). The i29 DTS must add the
  SSC controller, the SPI NOR and its partitions.

**Trimmed-config CI** ([`research-kernel-xrx500.yml`](../.github/workflows/research-kernel-xrx500.yml), run 2):
- **L1** = AX50 build vehicle with the i29 trim. Removed: NAND/UBI/UBIFS/BCH, USB, `/dev/mem`, kallsyms, debugfs.
  Kept built in: SPI NOR, SSC, JFFS2, `mtdsplit`. Added: `kmod-nft-offload`.
- **L2** = L1 plus a kernel built with `-Os`.
- The job **fails** if the Wi-Fi or PAE modules are missing.
- It reports the per-subsystem built-in size, to show what to trim next.
- Results go in the next-steps table (step 4).

## `PSD.bin` check (lead, 2026-12-14, factory image `V1.0.0.8(1975)`)

`PSD.bin` was read offline from the factory SquashFS (kept outside Git), with the same rules as
`wave600_psdb.c`: little-endian words, `0xAAAA5555` platform marker, `0x66669999` table marker. Results:
- **✔ A platform block exists for the i29's card**, at `0x57d0`: chip ID `0x0910`, hw type `0x61`,
  hw rev `0x45` ('E'). `tx_ant` mask is `0xf`, matching the boot log's 4 antennas (2.4 GHz `0x5`, 5 GHz `0xa`).
- The file holds 93 platform blocks: chips `0x07d0`, `0x07e0`, `0x0810`, `0x0900` (A0), `0x0910` (B0, 26 blocks) and `0x0980`.
  The platform area ends at the first table marker, `0xc720`.
- **⚠ Port fix needed: every block has 67 rows.** `wave600_psdb_parse()` skips any block with
  `nrows > 62`, so as written it would find **no** block in the i29 `PSD.bin`. Raise the limit, and check the
  fields/table buffers sized from it. The file format is otherwise the same.
- `shared_header_checksum.txt` holds a 128-bit hex hash (`59bcd19c…`), consistent with a
  host↔firmware shared-header fingerprint. The `.scd` files are binary, role still unknown
  (`WAV600_GEN6B_STUDY.md` Q3).

## Impact of the agents' live probes on M7 (merged 2026-12-14)

Sources: [`CONTROL_SURFACE_MAP.md`](CONTROL_SURFACE_MAP.md) §5, [`DEVICE_INVENTORY_2026-12-14.md`](DEVICE_INVENTORY_2026-12-14.md),
[`UBOOT_RECOVERY_G2.md`](UBOOT_RECOVERY_G2.md) ("Live test and emulation"). Lead's reading:

1. **A UART-less test loop for the 6.12 kernel exists: TFTP boot from RAM with flash fallback.**
   U-Boot has `tftpboot`, the hush parser (`&&`, `;`), and `bootm`, which rejects a bad header/CRC and
   returns. A `bootcmd` such as
   `tftpboot 0x84000000 test.uImage && run addmisc && bootm 0x84000000; run flash_flash`
   boots a test kernel **from RAM**. With no TFTP server it falls back to the stock kernel
   (about 50 s of timeouts). Consequences:
   - **Prototyping no longer needs `mtd5`.** The 2 MiB size gate (step 4) applies only to the final
     flashed layout, not to boot tests.
   - The price is **one environment write**. Corrected method (2026-12-15): `fw_setenv`. U-Boot's
     redundant copy is `mtd2` + `0x2000` with boolean flags; `mtd3` is never read, so the earlier
     "copy B, flag `0x13`" plan would have done nothing. Runbook: [`M7_RAM_BOOT_TEST.md`](M7_RAM_BOOT_TEST.md).
   - It works only through the **PoE socket (`eth0_4`, switch L)**, the only port U-Boot brings up.
   - Residual risk: a failure *during decompression*. The decompiled `do_bootm_states` settles what
     happens (lead check of `dumps/2026-12-14/uboot_full.dis`, 2026-12-15):
     - `bootm_decomp_image` returning -1 leads to `do_reset` @ `0xa040d158`. U-Boot **reboots**, it
       does not hang. It loops as long as the TFTP server serves the bad image; stopping the server
       brings the stock kernel back.
     - `CONFIG_SYS_BOOTM_LEN` = **64 MiB** (`lui $v0,0x400` passed as `unc_len` @ `0xa040cdf0`).
     - **Overlap is not an error:** a return of -2 continues to boot. The kernel unpacks at
       `0xa0020000` (phys `0x20000`), and `loadaddr` `0x80800000` is phys `0x800000`. An image whose
       uncompressed size exceeds `0x7E0000` (8,257,536 B) therefore **overwrites its own compressed
       source** while unpacking. A 6.12 initramfs image will exceed that.
     - **Rule for test images:** `tftpboot 0x84000000 test.uImage && run addmisc && bootm 0x84000000`.
       U-Boot's RAM ends at `0x8e000000` (`run_bootcore` uses it), so 64 MiB below it is free.
   - Decision for the maintainer; an SPI backup (axis A1) is recommended first.
2. **Watchdogs.** Three hardware watchdogs (30 s, 3 s, 3 s) are armed by Linux, not by U-Boot. A
   6.12 kernel must feed them if it arms them. A kernel that hangs early stays hung until a
   power cycle (no automatic reset).
3. **RAM.** U-Boot hard-codes 224 MiB, but `addmisc` limits Linux to `mem=128M@512M`. A 6.12 test boot can try
   `mem=224M@512M` (+96 MiB), checking the CBM/PPA/Wi-Fi buffer layout first.
4. **No kexec** on the stock kernel: kexec is not a path to the 6.12 kernel. **No secure-boot evidence** in the SPL.
5. **DTS inputs exist.** The live DTB is extracted (model **"EASY350 ANYWAN (GRX350)"**, the Intel
   reference board). Other inputs: reset `gpio-450` active low, 25 LEDs, USB VBUS GPIOs, and the port map
   (`eth1` = R switch / Livebox socket, `eth0_1..5` = L switch, `eth0_4` = PoE socket).
   This is the base for step 7 (the DTB stays outside Git).
6. **Wi-Fi topology: lead's reading differs from the agents' "two chips".**
   - The `calibration` MTD holds **only `cal_wlan0.bin`** (2,048 B). `cal_wlan2.bin` points to a
     missing file, yet 5 GHz works.
   - The 6.12 `wave600_wifi` driver also requests only `cal_wlan0.bin`, and it parks a data-only AUX
     endpoint (`chip_id = 0`) in dual-PCI mode.
   - Two `09d0` endpoints on two root ports is the AX50 dual-PCI picture.
   - Most likely, then: **one WAV600-B chip in dual-PCI mode serving both bands** (`wlan0` and
     `wlan2` = two radios of one chip), not two chips. This is not proven.
   - Confirm with `dmesg` captured **right after a boot**, before `td_multiap_steer` floods the
     ring buffer (look for `AUX`), or with a PCB photo.
   - This matters for the port: a single firmware/calibration path, like the AX50.
   - **✔ Confirmed by the boot log** ([`HARDWARE_MAP.md`](HARDWARE_MAP.md), merged `d01505d`): **one**
     dual-band WAVE600, "dual PCI mode ON". `phy0` (2.4 GHz) and `phy1` (5 GHz) both hang off
     `0000:01:00.0`. `0001:01:00.0` is the second link, with no netdev. The driver only ever requests
     `cal_wlan0.bin`, and that file covers both bands. **The i29 topology = the AX50 topology.**
7. **More inputs from the boot log, for the port and the DTS:**
   - **Chip and card.** Chip ID `0x0910` rev A1. Calibration card type `0x61` rev **E**; the AX50 card
     is type `0x61` rev **F** (`wave600_psdb.c`). The 6.12 driver selects its `PSD.bin` platform block
     from chip ID + card type + card revision, so the i29's own `PSD.bin` must be used: same family,
     neighbouring revision.
   - **Firmware selection.** Which chip revision gets `gen6` and which gets `gen6b` in the vendor code is
     still to check in `iwlwav`.
   - **DTS facts:**
     - flash: **Winbond W25Q128** (`jedec,spi-nor`, 25 MHz);
     - PCIe RC0 reset `gpio-459`, RC1 reset `gpio-477`;
     - LEDs: green `gpio-451`, red `gpio-452`, reset button `gpio-450` (all active low);
     - uplink socket: probably one GPHY muxed between switch R (`eth1`) and switch L port 6.
   - **CPU** at 800 MHz at boot (1 GHz OPP later).
   - **RAM** ≥ 256 MiB physical (possibly 512). All CBM and Wi-Fi buffers sit in the first 128 MiB.

## Findings — first pass (✔ read on the page · ~ inference)

1. **WAV600 `mtlk`** — ~ no public WAV600/WAV654 source repository found (MaxLinear, GitHub, prpl). ✔ Public "wave300" repos are the older Wi-Fi 4 WAVE300 driver (proprietary `MODULE_LICENSE`, binary rflib; community ports to 4.9/5.4, 5.4 build failing): <https://repo.or.cz/wave300.git>, <https://github.com/garlett/wave300>, <https://forum.openwrt.org/t/support-for-wave-300-wi-fi-chip/24690>. ✔ Users rebuilt from Intel UGW GPL drops 7.5.1.40 / 7.5.1.50 (4.9.268 boot log): <https://forum.openwrt.org/t/the-abandonment-of-lantiq-wav300-600-intel-interaptiv/95193>. ~ WAV600 = vendor-patched mac80211 driver + proprietary firmware/libraries tied to UGW 7.x / kernel 4.9.
2. **PPA / MPE / CBM / GSWIP / datapath** — ✔ Intel patch set (~317 patches) applies on 4.9; a 4.14 port panicked (same thread). ✔ OpenWrt accepts Lantiq patches only once upstream; the GRX350 series was not accepted. ✔ Upstream DSA `lantiq_gswip` covers xrx200 (GSWIP 2.1), being generalised for MaxLinear GSW1xx in 2025: <https://patchew.org/linux/cover.1762170107.git.daniel@makrotopia.org/mbox>. ✔ Intel posted "MIPS: intel: Add initial support for Intel MIPS SoCs" in 2018 (<https://patchwork.kernel.org/patch/10459355/>), merge not confirmed. ~ No mainline xrx500 / PPA / MPE / CBM support.
3. **prplOS** — ✔ an `intel_mips` feed existed in prpl repositories in 2021 (RAX40 = GRX350 + WAV654 support commit, per the thread above); current state unread. ~ best lead for patches, probably 4.9 (4.14 at most).
4. **Tenda GPL** — ~ Tenda GPL Code Center (<https://tenda.com.cn/downloads/gpl>, page not readable), requests by e-mail to `gpl@tendacn.com` (search-snippet level). No public i29 tarball found. GPL covers GPL parts only: `mtlk` may come as binaries.
5. **Recovery without UART (gate G2)** — ✔ Tenda TX9 Pro (GRX500) U-Boot 2016.07-INTEL log shows `Wait for upgrade... use GRX500-Switch` / `tenda upgrade timeout` and the same `ubootconfigA/B` layout: <https://forum.openwrt.org/t/tenda-tx9-grx500/137905>. ~ suggests a network upgrade listener at boot on the switch port: **unverified, no documented procedure**. Dual-image failover via `ubootconfigA/B` not confirmed.

## Next steps (state 2026-12-14, end of day)

| # | Step | Owner | State |
|---|---|---|---|
| 1 | Tenda GPL request for the i29 V1.0 source | Maintainer | **Sent, no answer yet**; if nothing within 30 days, send a reminder citing GPL v2 §3. Now a fallback only (vendor 4.9 sources). |
| 2 | Search prpl / UGW sources | Lead | **Done** (second pass above): vendor sources are 4.9-only; the AX50 6.12 port is the main path. |
| 3 | U-Boot analysis: recovery without UART (gate G2) | External agent, board **T21** | **Delivered** — see the "U-Boot analysis (T21)" row below and [`UBOOT_RECOVERY_G2.md`](UBOOT_RECOVERY_G2.md) (guide: [`UBOOT_RECOVERY_ANALYSIS_GUIDE.md`](UBOOT_RECOVERY_ANALYSIS_GUIDE.md)). |
| 4 | **Size gate:** build the `lantiq/xrx500` Linux 6.12 kernel in CI and compare its image with the i29's **2 MiB** `mtd5` kernel partition | Lead | **Run 3 done (49423162682, `Device/tenda_i29`, i29 DTS compiled by the kernel). The Wi-Fi + PAE gate passed.** uImage sizes (vmlinux+DTB, lzma):
- stock AX50 config: 3,249,843 B (155 %);
- L1 i29 trim: **2,696,715 B (128.6 %)**, with vmlinux 9,078,784 B and DTB 12,949 B;
- L2 trim + `-Os`: **2,287,111 B (109.1 %, 189,959 B over)**.

Images built:
- sysupgrade: 7,930,127 B (54 % of 14 MiB);
- rootfs: 5,127,150 B;
- initramfs: 7,483,820 B, which unpacks to 13,814,421 B. It must therefore load at `0x84000000` (`M7_RAM_BOOT_TEST.md`).

**Conclusion:** the kernel does not fit the stock 2 MiB read yet. There are two ways forward:
- (a) an L3 trim of about 190 KB, which needs the per-subsystem table in the run's step summary;
- (b) one env edit of `flash_flash` (`sf read … 100000 300000`). The `denx,uimage` split already places the rootfs after the kernel. This is the same kind of write as the RAM test.

The RAM test (row 8) needs neither. |
| 5 | Read patches `418`/`419` (PAE, UMT) and the AX50 `files-6.12` driver tree: is there hardware NAT/offload (PPA equivalent) on 6.12? | Lead | **Done (third pass): yes**, PAE NAT/NAPT through nftables `flow_offloading_hw`, Wi-Fi included. Performance parity with the stock PPA not measured. |
| 6 | WAV600 firmware/calibration compatibility of `wave600_wifi` with the i29 (`/lib/firmware`, `calibration` MTD) and the multi-SSID limit (upstream issue #1) | Lead | **PCI ID OK** (i29 = `8086:09d0` ×2, matched). **Remaining blocker: revision B** (`gen6b` firmware, sizes differ, see the third pass). This needs a `gen6b` path in `wave600_wifi`, using `iwlwav` B0 as the reference. Topology **settled**: one dual-PCI chip, as on the AX50 (boot log). Card `0x61` rev E (AX50: rev F). |
| 7 | i29 device tree (SPI NOR layout, switch ports, LEDs, reset button) | Lead | After G2 and 4. Inputs now available: live DTB (`EASY350 ANYWAN`, outside Git), GPIO/LED/port map. Still to add: the SSC/SPI NOR node. |
| 8 | **RAM test loop:** TFTP boot of a test uImage with flash fallback, through the PoE socket | Maintainer decision (one env write, `mtd2` copies; runbook `M7_RAM_BOOT_TEST.md`) | Analysed statically (`CONTROL_SURFACE_MAP.md` §5 A2). Not done. Recommended prerequisite: SPI backup (A1). First test = the **stock** kernel from RAM, then 6.12. |
| — | U-Boot analysis (T21) | Maintainer's agent | **Delivered** (PR #3, verdict *plausible*); live handshake test and sender tool to do. **Open question: value of `flash_flash`.** |
| — | Rebuild budget and `/overlay` audit | Maintainer's agent | **Delivered** (`1ac8e77`, [`FLASH_LAYOUT_AND_UBOOT_NOTES.md`](FLASH_LAYOUT_AND_UBOOT_NOTES.md) §6): repacked Pro SquashFS ~7.8 MiB (stock 8.75), floor with Wi-Fi 6 + PPA ~6.0 MiB; orphan libraries (`libstdc++`, `libcloud`, `libsqlite3`/`libdbapi`) are purge candidates. Input for M6 and for any re-partition. |

**Rule until G2 holds:** no non-stock kernel is flashed; the `AGENTS.md` byte-identical kernel rule
stays in force. M6 (package modernization on 4.9.206) proceeds in parallel.
