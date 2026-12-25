# Control Surface Map — what is still outside our control on the Tenda i29 V1.0

> **History (2026-12-21):** Layer-by-layer control map of 2026-12-15; several statuses (U-Boot handshake, 6.12, UART) have since moved. Current state: [STATUS.md](../STATUS.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Goal stated by the maintainer (2026-12-14): **total control of the device**, from the first
instruction fetched out of SPI NOR to the last radio frame. This document maps every layer of the
i29, says how far the project already reaches into it, and lists the **unexplored axes** with a
first, read-only step for each. The status table is the one of 2026-12-15 (since then: serial console working, 6.12 installed behind the boot guard, see the banner above and the cells marked *2026-12-21*); §2 is the original plan, and
the results obtained since are in §5.

Base: `fix/audit-p0` @ `8f6a3bc`. Sources: [`VERIFIED_FACTS.md`](../../VERIFIED_FACTS.md),
[`HARDWARE_AND_ARCHITECTURE.md`](HARDWARE_AND_ARCHITECTURE.md),
[`FLASH_LAYOUT_AND_UBOOT_NOTES.md`](../reference/FLASH_LAYOUT_AND_UBOOT_NOTES.md),
[`UBOOT_RECOVERY_G2.md`](../guides/UBOOT_RECOVERY_G2.md), [`KERNEL_FEASIBILITY_G1.md`](KERNEL_FEASIBILITY_G1.md),
[`LOW_LEVEL_FEASIBILITY.md`](LOW_LEVEL_FEASIBILITY.md), [`ROADMAP.md`](ROADMAP.md).

---

## 1. Layer-by-layer status

Legend: **●** controlled (we write and run our own code there) · **◐** understood / observed only ·
**○** unexplored.

| # | Layer | Who runs code there today | Project reach | Reference |
|---|---|---|---|---|
| L0 | SPI NOR physical access (programmer, clip) | — | **○** never attempted (still no SOIC clip; the serial console and the guard's rescue system now cover part of the need, *2026-12-21*) | — |
| L1 | SoC boot ROM / secure-boot fuses | Intel mask ROM | **◐** no secure-boot evidence in the SPL (static, §5 A4); fuses not read | §5 A4 |
| L2 | SPL `U-Boot 2010.06-LANTIQ` (`mtd1@0x0`) | Tenda/Intel | **◐** identified only | `FLASH_LAYOUT…` §3 |
| L3 | `U-Boot 2016.07-INTEL` + `TENDA_UPGRADE` listener | Tenda/Intel | **◐** fully disassembled, listener emulated, **live handshake obtained and a full `rehearse` passed on the board 2026-12-18; `write` never run** (*2026-12-21*) | `UBOOT_RECOVERY_G2.md`, PR #3/#5/#6 |
| L4 | U-Boot environment (`mtd2/mtd3`) | Tenda defaults | **◐** decoded; U-Boot only reads `ethaddr` from it, so it gives no control | `M7_RAM_BOOT_TEST.md` |
| L5 | GPHY firmware (`mtd1@0x26000`) | Intel blob | **○** located only | `FLASH_LAYOUT…` §3 |
| L6 | Kernel `4.9.206` (stock, byte-identical) | Tenda/Intel UGW | **●/◐** own module loaded and unloaded from RAM (`i29_hello`, 2026-12-15); the kernel image itself is untouched | `src/kmod/i29_hello` |
| L6′ | Kernel 6.12 (AX50 port) | community | **◐** i29 image builds in CI with the `gen6b` Wi-Fi patch, 9 % over 2 MiB (since trimmed under 2 MiB); **booted from RAM and installed in flash behind the boot guard on 2026-12-20** (*2026-12-21*) | `KERNEL_FEASIBILITY_G1.md` |
| L7 | MPE firmware on CPU#3 (`MPEFW`) | Intel blob | **◐** telemetry only (`/proc/ppa`) | `DELIVERED.md` Wave A |
| L8 | PPA / PAE / TMU hardware data plane | `ppa_api.ko` | **◐** counters read, no rule or QoS programmed | `LOW_LEVEL_FEASIBILITY.md` |
| L9 | GSWIP switches L/R | `switch_api` | **●/◐** RMON, link, MAC table, storm control, QVLAN; **no** PCE/ACL, mirroring | `DELIVERED.md` Track 3, item 5 |
| L10 | WAV600 chip firmware (on-chip CPUs) + `calibration` MTD | Intel blob | **◐** one chip `0x0910` (B0), firmware interface identified (8.4.2), calibration archive unpacked, its content not decoded | `WAV600_GEN6B_STUDY.md` |
| L11 | `mtlk.ko` + `hostapd` + `steerd` | Tenda/Intel | **◐** heavy telemetry and control through hostapd/nl80211/proc | `DELIVERED.md` |
| L12 | EIP-97 crypto engine | `ltq_crypto.ko` | **◐** presence checked, never used | `LOW_LEVEL_FEASIBILITY.md` §2 |
| L13 | Userland & management plane | **us** (Pro stack) + remaining Tenda binaries | **●** | everything else |
| L14 | Vendor management protocols (cloud, controller, factory modes) | Tenda | **◐** disabled, **not reverse-engineered** | `FACTORY_VS_PRO_COMPARISON.md` |

Conclusion: the project owns L13 and parts of L9/L11. Everything below the kernel (L0–L5, L7, L10)
still belongs to Tenda/Intel, and the one piece that would make all the rest safe to attack — an
independent way to rewrite flash (L0) — has never been explored.

---

## 2. Unexplored axes, by priority

Each axis: **why it matters for total control → what is unknown → first step (read-only unless
stated) → risk**.

### A1 — External SPI NOR programming (L0) · priority 1

> *2026-12-21:* still no SOIC clip, but the serial console works (2026-12-20) and the 6.12 boot guard has a rescue system, so A1 is no longer the only way back. It stays the only path that also covers a broken `mtd1`/environment.

- **Why:** a SOIC-8 test clip + CH341A/`flashrom` (or a Raspberry Pi SPI bus) reads and writes the
  whole 16 MiB with the board **unpowered**, without UART, without U-Boot, without the network
  listener. It is the only recovery path that also covers a broken `mtd1`/environment
  (`UBOOT_RECOVERY_G2.md` §6 says so). With it, gate **G2** holds by itself and every layer below can
  be modified: custom U-Boot, re-partitioning (fixes the 2 MiB kernel limit of M7), 6.12 kernel.
- **Unknown:** flash chip part number, package (SOIC-8 vs WSON-8), whether in-circuit reading works
  (the SoC may back-power through VCC; usual fix: hold the SoC in reset or lift VCC).
- **First step:** open the case and photograph the flash chip marking (the FCC photos in
  `i29-pcb-photos/` are too low-resolution to read it). Then a **read-only** `flashrom -r` twice,
  compare with the `mtd0` dump already on the Mac (SHA-256 must match).
- **Risk:** low if the board is unpowered and only the clip's 3.3 V is used; no PoE injector involved.

### A2 — U-Boot environment from Linux: network boot with automatic fallback (L4) · **closed, impossible**

> **Closed 2026-12-15:** U-Boot takes only `ethaddr` from the flash environment ([`M7_RAM_BOOT_TEST.md`](M7_RAM_BOOT_TEST.md)). The text below is the original idea.

- **Why:** `bootcmd=run flash_flash` and `bootdelay=5` live in `mtd2`. U-Boot has `tftpboot`,
  `bootm` and env commands. A `bootcmd` such as
  `tftpboot 0x84000000 test.uImage && bootm 0x84000000; run flash_flash` would boot a **test kernel
  from RAM** when a TFTP server answers, and fall back to the stock kernel otherwise. That is a
  UART-less kernel test loop (power-cycle = back to stock), i.e. the "prototype in RAM" path of M7
  without a serial cable.
- **Unknown:** which port U-Boot's TFTP uses (the T21 live test showed only switch L / LAN1 port
  `eth0_4` is initialised under U-Boot), whether `tftpboot` timeouts return cleanly to the next
  command, and how robust the redundant-env write is (power loss during `fw_setenv`).
- **First step:** install `uboot-envtools` (`mips_mips32`) **without writing**: `fw_env.config`
  with `/dev/mtd2 0x0 0x2000 0x10000` and `/dev/mtd2 0x2000 0x2000 0x10000` (**corrected
  2026-12-15:** U-Boot's redundant copy is `mtd2` + `0x2000`, `mtd3` is never read; see
  `M7_RAM_BOOT_TEST.md` §3.1), then `fw_printenv` and
  compare with the decoded dumps. Writing is a later, explicit decision (needs A1 or the listener as
  safety net first).
- **Risk:** read-only: none. Writing the env: medium (a corrupt `bootcmd` with both copies bad =
  no boot until A1 or UART).

### A3 — Real DRAM size versus `mem=128M@512M` (L4/L6) · priority 1 (cheap, high value)

- **Why:** the kernel is limited to 128 MiB by the U-Boot variable `addmisc`, while the generic DTB
  describes 480 MiB. If the board carries more DRAM than 128 MiB (part of it may be reserved for
  CBM/PPA/WAV buffers), changing one boot argument could give the Pro stack more RAM.
- **Unknown:** DRAM chip markings, what lives above 640 MiB physical, what U-Boot prints as `DRAM:`.
- **First step:** `cat /proc/iomem`, `dmesg | grep -iE 'memory|reserved|cma'`, the `DRAM` /
  `dram_size` strings and size detection code in the U-Boot disassembly already on the Mac, and a
  photo of the DRAM chips.
- **Risk:** none for the reading. Changing `mem=` needs A2.
- **Result 2026-12-16:** closed. The board has **128 MiB**: physical addresses above `0x27FFFFFF` alias the
  first 128 MiB (see [`LIVE_READONLY_2026-12-16.md`](LIVE_READONLY_2026-12-16.md)). `mem=128M@512M` already gives
  Linux all the RAM; there is nothing to gain here.

### A4 — Secure boot and the SoC root of trust (L1/L2) · priority 2

- **Why:** total control is impossible if the boot ROM verifies a signature on the SPL. The SPL is
  a 2020 Lantiq build and nothing so far suggests signing, but this has never been checked.
- **First step:** look for a signature/authentication header before the SPL code at `mtd1@0x0`
  (Intel GRX secure-boot images carry a header with a key/hash block); search the SPL and U-Boot for
  `secure`, `auth`, `otp`, `fuse`, `sbcr` strings. Read-only, on the existing dumps.
- **Risk:** none.

### A5 — Kernel modules on the stock 4.9.206 (L6) · priority 2

- **Why:** the fastest way to own the running kernel without touching flash or the kernel image:
  `tun`, `ppp`, WireGuard (compat), `sch_cake`/`fq_codel`, kprobes/debug modules. Recommended on
  2026-12-13 and never started.
- **Unknown:** `vermagic` string, `CONFIG_MODULE_SIG*`, `CONFIG_MODVERSIONS` (CRCs must match the
  Intel tree), whether `/proc/config.gz` exists.
- **First step:** `strings /lib/modules/4.9.206/mtlk.ko | grep vermagic`,
  `cat /proc/sys/kernel/modules_disabled`, `zcat /proc/config.gz` if present, else
  `grep -E 'module_sig|__crc_' /proc/kallsyms | head`. Source: Intel UGW 4.9 tree / Tenda GPL
  (request sent, no answer).
- **Risk:** low (a bad module can oops; reboot restores).

### A6 — `kexec` or equivalent: boot another kernel from Linux (L6) · priority 2

- **Why:** with `kexec`, a 6.12 test kernel boots from the running system without flashing and
  without U-Boot; power-cycle returns to stock.
- **First step:** `grep -E 'machine_kexec|kexec_load' /proc/kallsyms`. If absent (likely on a UGW
  build), evaluate a loadable "kexec module" back-port for MIPS 4.9 (depends on A5).
- **Risk:** none for the check.

### A7 — WAV600 identity, chip firmware and calibration (L10) · priority 2

- **Why:** the radio is a second computer (on-chip MACs running Intel firmware from
  `/lib/firmware`). Knowing its PCI ID/revision is the declared blocker of the 6.12 port
  (`gen6b` vs `gen6`); decoding `calibration` (gzip, MACs, per-chain power tables, country) is
  needed for any non-stock driver and tells whether regulatory limits are enforced in firmware.
- **First step:** `cat /sys/bus/pci/devices/*/{vendor,device,revision}`, `ls -l /lib/firmware`
  + SHA-256 against `maxlinear/wave_fw_bin`, decompress a copy of the `mtd4` dump on the Mac and
  map its fields. Check what `iwlwav` debug commands expose (`iw dev wlan0 iwlwav help`).
- **Risk:** none (read-only). Any TX-power change stays within EU/FR limits.

### A8 — Device tree, GPIO, LEDs, buttons, watchdog (L6) · priority 2

- **Why:** needed for any own kernel (G1 step 7 "i29 device tree") and for full control of the
  front-panel and reset hardware.
- **First step:** `cp /sys/firmware/fdt /tmp/i29.dtb` (RAM) and copy it out, or walk
  `/proc/device-tree`; `cat /sys/kernel/debug/gpio` if debugfs is mounted; `ls /dev/watchdog*`;
  `cat /proc/interrupts`.
- **Risk:** none.

### A9 — Hardware data plane programming: PPA/PAE rules, TMU QoS, GSWIP PCE (L8/L9) · priority 3

- **Why:** the stock kernel lacks `sch_cake`/`fq_codel`, but the SoC has a hardware traffic manager
  (TMU, `ltq_tmu_hal_drv.ko`) and the GSWIP has a flow classifier (PCE: ACLs, port mirroring,
  metering). Programming them gives line-rate QoS, a mirror port for passive capture, and hardware
  ACLs, all on the stock kernel.
- **First step:** list what `switch_cli` exposes (`GSW_PCE_RULE_*`, `GSW_MONITOR_PORT_CFG_*`,
  `GSW_QOS_METER_*`) and what `ppacmd` exposes for QoS; read only (`*_GET`) first.
- **Risk:** low with `GET`; a wrong `SET` can cut the LAN until reboot (use the 60 s Config Guard).

### A10 — MPE firmware on CPU#3 (L7) · priority 3

- **Why:** a closed firmware on a dedicated hardware thread sees all offloaded traffic. Total control
  means at least knowing what it does, and ideally being able to replace or disable it (the 6.12 port
  uses PAE without MPE).
- **First step:** locate the blob (`/lib/firmware`, `/proc/ppa/mpe/*`), hash it, check for strings
  and network-originating code paths. Static only.
- **Risk:** none.

### A11 — Vendor management plane: cloud, controller, factory modes (L14) · priority 3

- **Why:** services are disabled, but their protocols are not understood: could a Tenda
  controller/app on the LAN re-enable or reconfigure the AP (`apmng_svr`, `ucloud`, `ssdpd`), is
  there a factory/MP test mode reachable by network or button (environment has factory-test flags)?
- **First step:** static review of `/rom` binaries for listening sockets, magic packets and
  `factory`/`mp_test`/`telnetd` strings; list them before deciding what to delete from the image.
- **Risk:** none (static).

### A12 — The U-Boot listener as an attack surface (L3) · priority 3

- **Why:** anyone on the LAN1 port during the ~5 s window after power-on can reflash the kernel
  and rootfs without authentication. For total control, the owner should be the only one able to do
  that: close or authenticate it in a custom U-Boot (requires A1).
- **First step:** none on hardware; document the threat and the fix once A1 exists.

### A13 — EIP-97 actually used (L12) · priority 4

- Use the engine for IPsec (strongSwan) or `cryptodev`/AF_ALG and measure. Router-mode track,
  already listed in `ROADMAP.md`, never executed.

### A14 — GPHY firmware (L5) · priority 4

- Identify the version, compare with other GRX350 images. Low value unless link problems appear.

---

## 3. Suggested order

1. ~~One read-only SSH session (A3, A5, A6, A7, A8)~~ and ~~A4 on the dumps~~: **done**, see §5. The probe
   is kept below in case it must be replayed.
2. **A1** (open the case, photograph the flash, read-only `flashrom`). This is the step that turns
   every later item from "risky" into "reversible".
3. Only then the M7 kernel prototype (A2 is closed: U-Boot ignores the flash environment).

```sh
# Read-only probe — run as root on the i29. Writes only to /tmp (RAM).
cat /proc/cmdline; head -3 /proc/meminfo; cat /proc/iomem
dmesg | grep -iE 'memory|reserved|cma|ddr' | head -20
ls /proc/config.gz 2>/dev/null && zcat /proc/config.gz | grep -E 'KEXEC|MODULE_SIG|MODVERSIONS|DEVMEM|KPROBES|WATCHDOG'
cat /proc/sys/kernel/modules_disabled
strings /lib/modules/4.9.206/mtlk.ko | grep -m1 vermagic
grep -cE 'machine_kexec|kexec_load' /proc/kallsyms
for d in /sys/bus/pci/devices/*; do echo "$d $(cat $d/vendor) $(cat $d/device) $(cat $d/revision)"; done
ls -l /lib/firmware; sha256sum /lib/firmware/* 2>/dev/null
ls /dev/watchdog* /dev/mem 2>/dev/null; ls /sys/class/leds /sys/class/gpio
cat /sys/kernel/debug/gpio 2>/dev/null | head -60
cp /sys/firmware/fdt /tmp/i29.dtb 2>/dev/null && ls -l /tmp/i29.dtb
```

---

## 4. What stays out of scope

- Anything that raises TX power or opens channels beyond the EU/FR regulatory limits.
- Writing `mtd1`–`mtd4` before A1 exists and a full verified backup has been read back through it.

---

## 5. Read-only probe results — 2026-12-14 (live device + existing dumps)

Run from the maintainer's Mac over `ssh i29`. Nothing written to flash, nothing installed, no
reboot; the only router-side write was `/tmp/i29.dtb` (RAM, copied out then deleted). MTDs read
through `/dev/mtdNro`. Raw outputs (probe logs, DTB, env copies, calibration, `mtlk.ko`) stay on
the Mac in `~/Desktop/i29-dumps/probe-2026-12-14/`, **not in Git**. Static U-Boot findings are
from the decompressed `U-Boot 2016.07-INTEL` image (link base `0xa0400000`).

### A2 — U-Boot environment read from Linux ✔

- Live `mtd2`/`mtd3` are byte-identical to the 2026-12-12 dumps (env unchanged).
- Format: redundant env, `0x2000` bytes; CRC32 (big-endian) at `0x0` over `0x5..0x2000`, flag byte
  at `0x4`. Copy **A**: CRC valid (`0xc5f494e6`), flag `0x12`, **active**, 92 variables.
  Copy **B**: CRC valid (`0xd1c8b12a`), flag `0x03`, older.
- Values: `bootcmd=run flash_flash`, `bootdelay=5`, `ethact=GRX500-Switch`, `ipaddr=192.168.1.1`,
  `serverip=192.168.1.66`, `loadaddr=0x80800000`. **Absent:** `netretry`, `ethprime`, `bootargs`.
- `addmisc` builds the kernel command line and hard-codes `mem=128M@512M`. Variables `mem=224M`
  and `phym=224M` exist but nothing uses them.
- The stock rootfs already ships an env writer: `/usr/sbin/uboot_env --set` (**not run**).
- Static, network boot: hush parser present (`&&`, `if/then/else` work). A failed `tftpboot`
  returns an error to the shell (`netboot_common` @ `0xa0405358` returns -1 when `net_loop` < 0).
  No `netretry` → no second attempt; timeout ≈ 5 s × 10 ≈ 50 s, then failure. Only **GSWIP-L** is
  initialised (consistent with the T21 live test: the port on switch L, `eth0_4`, is the U-Boot
  port). `bootm` rejects a bad header/CRC and returns. A failure **during decompression** prints
  "Must RESET board" and then **calls `do_reset`**: `do_bootm_states` @ `0xa040d158`, checked by
  the lead on 2026-12-15, so it is a reboot, not a hang. An **overlap** between the unpacked kernel
  and the loaded image is *not* rejected. `CONFIG_SYS_BOOTM_LEN` = 64 MiB. Details and the
  load-address rule are in `KERNEL_FEASIBILITY_G1.md` ("Impact of the agents' live probes", item 1).
- Therefore `tftpboot 0x84000000 test.uImage && run addmisc && bootm 0x84000000; run flash_flash`
  (`0x84000000` rather than `loadaddr`: a 6.12 initramfs image unpacks past `0x80800000`)
  falls back to flash when no TFTP server answers or the image is rejected. **Putting it in
  `bootcmd` is a flash write** (env). Not done. **Closed: impossible, do not try.** U-Boot ignores the stored environment, except `ethaddr`.
  What was planned (2026-12-15): `fw_setenv`
  with both copies in `mtd2` (`0x0` and `0x2000`), boolean flags (new copy `1`, old copy `0`).
  The earlier proposal of "copy B = `mtd3`, flag `0x13`" would have been ignored by U-Boot. Both
  copies share one 64 KiB erase block, so prerequisite A1 (SPI backup) still applies. Procedure:
  [`M7_RAM_BOOT_TEST.md`](M7_RAM_BOOT_TEST.md).

### A3 — RAM ✔ measured: 128 MiB

- U-Boot does **not** probe DDR: `initdram` @ `0xa0401318` returns a hard-coded **224 MiB**
  (128 MiB when the CPU is not CPS).
- The 32 MiB above it (physical `0x0E000000`) are reserved for the 4Kec boot-core kernel
  (`run_bootcore`), which `bootcmd` never starts.
- ~~Inference: 256 MiB physical DDR~~. **Wrong**: the 2026-12-16 `/dev/mem` aliasing test shows **128 MiB**.
- The DTB's 480 MiB is the generic reference-board value, not a measurement.
- ~~Linux could go from 128 to 224 MiB~~. **No**: `mem=224M` would map 96 MiB that alias RAM already in
  use and corrupt memory. Keep `mem=128M@512M`.

### A4 — Secure boot ✔ (static, no evidence)

- `mtd1` starts with a boot-ROM header and a DDR init table; no RSA/OTP/signature material found.
  No sign of an enforced signed boot.

### A5 / A6 — Kernel code execution

- **kexec absent:** `sys_kexec_load` aliases `sys_ni_syscall`.
- **Own modules very likely loadable:** `modules_disabled=0`; Tenda's `mtlk.ko` carries **no
  vermagic and no signature**; toolchain known (OpenWrt GCC 8.3.0, musl). No `/proc/config.gz`.
- `kptr_restrict=0`, `/dev/mem` present, debugfs mounted. `td_multiap_steer` debug logs flood
  `dmesg`.
- **Done 2026-12-15:** `i29_hello` (built by `src/kmod/i29_hello/build.sh`) loaded from `/tmp`,
  printed its message, unloaded cleanly, `tainted=0`, no reboot. Own kernel code runs on the stock
  kernel from RAM. Device has `panic_on_oops=1`, `panic=3` (an oops reboots after 3 s).

### A7 / A8 / A10 — Hardware inventory

- **Correction (boot log, [`HARDWARE_MAP.md`](../reference/HARDWARE_MAP.md)): one dual-band WAV600 in dual PCI
  mode.** The second `09d0` endpoint is its second link, not a second chip.
- **Two WAV600 PCIe endpoints, `8086:09d0`**, one per PCIe port (this answers the open "PCI ID" question of
  `KERNEL_FEASIBILITY_G1.md` step 6; `09d0` is the ID the 6.12 `wave600_wifi` driver knows, the
  `gen6`/`gen6b` firmware question remains). SHA-256 of the 25 files in `/lib/firmware` recorded
  in the local probe log.
- Calibration `mtd4`: only 563 bytes used: gzip → tar → tar → `cal_wlan0.bin` (2048 B), identical
  to `/tmp/wlanconfig`. **No MAC address in `mtd4`.** `cal_wlan2.bin` is a link to a missing file.
- **Three hardware watchdogs** (timeouts 30 s, 3 s, 3 s): any custom kernel must feed them.
- 25 controllable LEDs; GPIO 450 = reset button; USB VBUS GPIOs identified. DTB extracted and decompiled
  (`docs/raw/2026-12-14/i29.dts`).
- CPU: 4 VPEs; Linux uses 3, the 4th runs the MPE firmware.

### Next steps (each needs the maintainer's go-ahead)

1. A1: SPI flash backup with a SOIC-8 clip (the DRAM chip marking is now only an optional cross-check).
2. ~~A2+A3~~ (impossible, see A2): one env write (`fw_setenv`, redundant copy at `mtd2`+`0x2000`; see `M7_RAM_BOOT_TEST.md`) for a TFTP boot with flash fallback, first test kernel =
   the stock kernel unchanged (`mem=224M` is ruled out, the board has 128 MiB). Cable on the switch-L port.
3. A5: **done 2026-12-15** (see above).
