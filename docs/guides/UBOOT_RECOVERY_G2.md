# U-Boot recovery path without UART — analysis (M7 gate G2, task T21)

**Date:** 2026-12-14. **Method:** static analysis of read-only dumps of the i29 V1.0 boot loader. Nothing was written
to the router's flash; no image was sent to the router. The dumps and the decompressed U-Boot are no longer in the tree since 2026-12-22:
`python3 tools/uboot_dump.py` makes them again on the PC ([`dumps/`](../../dumps/README.md)). The full findings are in
[`raw/2026-12-14/T21_findings.md`](../raw/2026-12-14/T21_findings.md).

> **State on 2026-12-21:** the handshake and a full `rehearse` of the factory file passed on the board on 2026-12-18 (nothing written); `write` has never run on the board. Gate G2 itself was declared held on 2026-12-20 through the serial console and the rescue system ([gates](../history/ROADMAP.md#m7-gates)), not through this `write`. This i29 now runs Linux 6.12 behind the boot guard (installed 2026-12-20), and the guard's rescue system (proven 2026-12-20) is the first way back; a `write` of the factory file would erase that system. The UART console works since 2026-12-20 ([`HW_FINDINGS_2026-12-20.md`](../reference/HW_FINDINGS_2026-12-20.md)), so "without UART" below describes the situation of 2026-12-14.

## Verdict

> **Corrected 2026-12-16:** `eth0_4`, the only port U-Boot brings up, is the **LAN1** socket, not the PoE one. The PoE
> socket (LAN0) is `eth1`, which is dead under U-Boot. See [the report](../history/UART_AND_PORTS_2026-12-16.md#2-the-two-sockets-were-swapped-in-our-documents).

**Recovery without UART: plausible, strongly supported by static analysis — not yet proven on the
device** (as of 2026-12-14; handshake and `rehearse` proven 2026-12-18, `write` still not run). The i29 U-Boot runs a Tenda raw-Ethernet upgrade listener (EtherType `0x5151`/`0x5252`)
for ~5 s at **every** power-on, after the autoboot countdown and before `bootcmd`. No button, GPIO
or env flag is needed, and the path never writes below flash offset `0x100000` (`uboot`,
`ubootconfigA/B`, `calibration` are safe). It therefore recovers from any bad kernel or rootfs,
including one that hangs, as long as `mtd1` and the environment are intact.

> **Update 2026-12-18 evening:** the handshake is **proven on the device**: with the Mac on LAN1, U-Boot answered the type 1
> request at power-on (`0x5151`, type `0x0d`, "TENDA_UPGRADE"), then waited until a manual power cycle; nothing written.
> A full `rehearse` of the 10.96 MB factory file also passed (5.2 s of 15, nothing written). Only the final write is still untested. See [`BENCH_RESULTS_2026-12-18.md`](../history/BENCH_RESULTS_2026-12-18.md#part-c-u-boots-network-recovery-on-lan1).

As seen on 2026-12-14: G2 should only be declared **held** after the live confirmation of [§ What was run on the i29](#what-was-run-on-the-i29)
(handshake answered on the **LAN1 port `eth0_4`**, and a full transfer of a known-good factory
image). Update 2026-12-14 evening: see [§ Live test and emulation](#live-test-and-emulation-2026-12-14):
the trigger and the request/timeout path are confirmed by emulation; the live handshake from the
Livebox socket (`eth1`) got no answer, as expected since U-Boot only brings up the internal L switch.

## The sender: `tools/tenda_restore.py`

Written 2026-12-17. Puts the factory firmware back with a cable in LAN1, without the serial console. **`rehearse` passed on the board on 2026-12-18 (macOS, 5.2 s of 15, nothing written); `write` has only run on the real U-Boot in an emulator.** macOS or Linux, as root.

```sh
python3 tools/tenda_restore.py check FACTORY.bin                        # the file only
sudo python3 -I tools/tenda_restore.py rehearse enX FACTORY.bin         # everything but the last piece: nothing is written
sudo python3 -I tools/tenda_restore.py write enX FACTORY.bin ERASE      # erases and writes
```

Start it, **then** power the i29 on. Cut the power afterwards in both cases: U-Boot waits for that. After `write`, type `firstboot -y && reboot` in Tenda's system.

- **`rehearse` first.** It sends the real file at full speed into the i29's memory, checks that U-Boot counts every piece, and says how long it took, of the 15 s allowed. U-Boot erases only when it has
  the last piece, and this mode never sends it. It is the closest proof of gate G2 that does not touch the flash.
- **Against U-Boot's lack of checks**, each frame carries the number of its piece in bytes that U-Boot ignores and sends back. Number and count must agree every time. The last piece goes only after that, and no piece is ever sent twice.
- It waits for the second window of 15 s, since the first one began at power-on. A failed attempt writes nothing and waits for the next window: three in all. If the adapter is slow, up to 4 pieces travel together.
- It refuses any file but the known factory one, unless `--other-image` is given, and even then a damaged one.
- **For `write`, send your unlocked image** (`tools/tenda_unlock.py`) with `--other-image`: nobody knows the root password of the plain factory system, so only its web page would be left to get in.

[`tests/test_tenda_restore.py`](../../tests/test_tenda_restore.py), in the CI, with the factory file tried by hand too: pieces or answers lost or doubled, the last piece lost, cable pulled, adapter too slow. Either the flash is right byte
for byte, or it is untouched. The Linux side also ran over a virtual cable, and the macOS side (`/dev/bpf`) on the board on 2026-12-18.

## Offline safety tests (2026-12-15)

[`tools/emu_uboot_recovery.py`](../../tools/emu_uboot_recovery.py) runs the real U-Boot code on a simulated flash. All checks pass:

| Situation | Result |
|---|---|
| Environment erased, half written or zeroed | Stock kernel boots, default MAC, nothing written |
| Kernel corrupt, erased or larger than 2 MiB | Refused, nothing written; the listener is there at the next power-on |
| Complete transfer | Image written from `0x100000`, plus 64 stray bytes after it; first 1 MiB never touched |
| Cable pulled, last chunk missing, too slow | Failed, **flash untouched** |
| One chunk lost or duplicated | **U-Boot does not notice and flashes a bad image.** The sender must compare the ack counter before it sends the last chunk |

**Timing, now settled:** the 15 s window covers the whole transfer and is not re-armed per packet. The first window starts with
U-Boot, not with the request, so it is too short for a factory image. The sender must wait for the first timeout, send a new request,
then transfer: 10.9 MB at 1 ms per chunk takes about 11 s.

**Loading a kernel** ([`tools/emu_uboot_kernel.py`](../../tools/emu_uboot_kernel.py)): the factory kernel and the Linux 6.12 one are read from
flash, accepted and unpacked byte-identical.
- The emulator must first move U-Boot to the top of RAM with its own `relocate_code()`, as on the board. At its link address
  (`0xa0400000`) the unpacked kernel overwrites it, and the test crashes for a reason that does not exist on the router.
- U-Boot accepts the factory image although 6 bytes follow the end of its LZMA stream.
- It proves that a kernel loads, not that it starts.

Not proven offline: the Ethernet driver, the LAN1 socket link and the real throughput. The handshake test settles the first two
without erasing anything.

## Inputs

| MTD | Name (`/proc/mtd`) | Size | SHA-256 (router = Mac copy = 2026-12-12 backup) |
|---|---|---|---|
| `mtd1` | uboot | 512 KiB | `b73429de9a51c2d5dbfea75162a032ce4cccea0a2a8d67b6968c9ea463d32117` |
| `mtd2` | ubootconfigA | 128 KiB | `d5c3617f5ea9844555579d465b6253f318baf250e764435d639f84a9d90bfb0c` |
| `mtd3` | ubootconfigB | 128 KiB | `21523f5a6f296e61c8c6bdfa16540f3c82d98d0799f75fa69a42fda03eb0c258` |

`/proc/cmdline` carries `active_bank=` and `update_chk=` with **empty** values; `fw_printenv` is not
installed on the router.

### `mtd1` layout

| Offset | Content |
|---|---|
| `0x0` | 1st stage: `U-Boot 2010.06-dirty-LANTIQ-v-2.3.149` |
| `0x6000` | uImage "u-boot image", LZMA, load/entry `0xa0400000` → **`U-Boot 2016.07-INTEL-v-3.1.177` (Feb 01 2021)** |
| `0x26000` | uImage "GPHY Firmware" |

The decompressed second stage is position-independent and keeps a `.dynsym` table (592 named
symbols), so the Tenda functions below carry their real names. Addresses are link addresses
(base `0xa0400000`).

### Flash map (live `/sys/class/mtd` offsets, cross-checked in PR #5)

| Range | Partition |
|---|---|
| `0x000000–0x080000` | uboot |
| `0x080000–0x0A0000` / `0x0A0000–0x0C0000` | ubootconfigA / ubootconfigB |
| `0x0C0000–0x100000` | calibration |
| `0x100000–0x300000` | kernel |
| `0x300000–0xF00000` | rootfs (12 MiB; SquashFS ends earlier, `0xBC0000–0xCFFFFF` is erased `0xFF`) |
| `0xD00000–0x1000000` | rootfs_data JFFS2 `/overlay` (3 MiB), **overlapping** the tail of rootfs and all of res |
| `0xF00000–0x1000000` | res (1 MiB) — aliases the upper 1 MiB of rootfs_data: never erase it on its own |

## Answers

### 1. Does a network upgrade mode exist? — **Yes (high confidence)**

- `net_loop` mode `0xe` (`0xa042f7b4`) prints `Wait for upgrade... use GRX500-Switch` and, at the
  end of the window, `tenda upgrade timeout.`
- Its receive dispatcher (`0xa042f328`) routes EtherType **`0x5151`** to `upgrade_request`
  (`0xa04317f0`) and **`0x5252`** to `upgrade_data_handler` (`0xa0431184`).
- Engine: `upgrade_update_state_machine` (`0xa0431608`; strings `Upgrade overtime`,
  `Tenda upgrade success`, `upgrade flashing: 0x%x--0x%x`), writer `upgrade_flashing`
  (`0xa0431470`), image handling `upgrade_img` (`0xa040ec30`), LED feedback
  `upgrade_led_blink`/`upgrade_led_on`, `set_tenda_env_safe` (`0xa040f1d0`).
- Same strings as the Tenda TX9 Pro log quoted in [`KERNEL_FEASIBILITY_G1.md`](../history/KERNEL_FEASIBILITY_G1.md) §5.

### 2. Trigger — **every boot, unconditional (high confidence)**

- `autoboot_command` (`0xa040ba50`) runs the `Hit ESC to stop autoboot` countdown (`bootdelay=5`).
  When it expires without ESC, it calls `net_loop(0xe)` (`0xa040baa4`).
- Listen window: 10 × 500 ms = **~5 s** (counter initialised to 10 at `0xa043be28`), then `bootcmd`
  (`run flash_flash`) runs.
- No reset button, GPIO, env variable or kernel-check result is consulted. The listener is skipped
  only with `bootdelay=-1` or ESC on the serial console.
- Once a valid request is received, U-Boot no longer boots: it stays in upgrade mode until success
  or failure, then loops forever (LED blinking = success, solid = failure). A **manual power cycle**
  is required afterwards.

### 3. Protocol and addressing — **raw Ethernet, no IP/TFTP/HTTP (high confidence on the layout)**

- Interface: the GRX500 internal **L switch** only (`GRX500-Switch`). On the i29 that is the **LAN1
  socket** (Linux `eth0_4`, L-switch port 5, PHY 5). The other socket (LAN0/PoE, Linux `eth1`, on the R
  switch with the WAN path) is **not** brought up by U-Boot — see the live test below.
- Router source MAC: `ethaddr` from the environment (Tenda OUI `58:D9:D5`). It learns the PC's MAC
  from the request; data frames must be sent unicast to the router's MAC.

Payload layout (offsets after the 14-byte Ethernet header):

| Offset | Type | Meaning |
|---|---|---|
| `0x00` | char[] | `"TENDA_UPGRADE\0"` (checked) |
| `0x20` | u16 | chunk counter (filled by the router in its acks) |
| `0x22` | u16 | type — PC → router: `1` request, `2` data, `4` success, `5` error; router → PC: `0x0d` ack, `4` final success, `5` final failure |
| `0x24` | u16 | `2` = last chunk |
| `0x26` | u16 | `restore_flag` (request only, see §4) |
| `0x4c` | u8[≤0x400] | data |
| `0x44c` | u16 | chunk length |

Exchange:

1. PC → router, EtherType `0x5151`, type `1` (request).
2. Router → PC, ack: the first `0x26` payload bytes echoed with type `0x0d` (emulation suggests the
   reply header carries EtherType `0x0000` rather than `0x5151`: match on the payload, not the type)
   (frame length `0x34`).
3. PC → router, EtherType `0x5252`, type `2`, ≤ 1 KiB per frame; each chunk is acked.
   Chunks are **appended in arrival order** — no offset field, no sequence check: a retransmitted
   chunk is appended twice, so the sender must not retransmit blindly.
4. Last chunk flagged with `2` at `0x24`; the router then flashes and reports `4`/`5`.

Timeouts: 15 s without completion resets the transfer; after 4 resets → `Upgrade overtime`
(failure, nothing flashed). The 15 s timer does **not** appear to be re-armed per packet, so the
whole transfer may have to fit in one 15 s window (medium confidence): ~14 000 acked 1 KiB frames
for a 14 MiB image, i.e. ≲ 1 ms per round trip — feasible on wired GbE with a raw-socket sender,
to be measured.

### 4. Accepted image and regions written — **high confidence**

- Received into RAM at `loadaddr` `0x80800000`; **no size limit** is enforced.
- Expected format: the Tenda 64-byte external wrapper + payload, i.e. the **official `.bin` as is**
  (see `AGENTS.md` image format). The wrapper is **not verified** on this path: `hcrc`, size, `dcrc`
  and name are only printed; magic `0x27051956` and CRC poly `0xebb480e0` are not used.
- Normal firmware (`image+0x40` ≠ `0x48844884`): `image+0x40..` is written at flash **`0x100000`**
  (kernel then rootfs, matching the `.bin` layout).
  - `restore_flag = 0`: erases `0x100000–0xD00000` (`sf erase 0x100000 0xC00000`) — kernel +
    rootfs only; `rootfs_data` (`0xD00000–0x1000000`) is left **untouched** (overlay kept).
  - `restore_flag ≠ 0`: erases `0x100000–0xF00000` (`sf erase 0x100000 0xE00000`) — also the
    lower 2 MiB of `rootfs_data`; its upper 1 MiB (`0xF00000–0x1000000`, aliased by `res`) is
    **not** erased, so stale JFFS2 blocks remain until `firstboot`/`jffs2reset` wipes the overlay
    at runtime. Recommended for recovery, followed by `firstboot -y`.
  - The kernel uImage CRC is only checked at the next boot, by `bootm`.
- Payload starting with `0x48844884` (Tenda boot-loader block): U-Boot would run
  `spi_nand erase/write.raw` at offset 0, but that command does not exist in this build (see the
  command table), so the upgrade fails. **The boot loader cannot be rewritten over the network.**
- **Never written by this path:** `0x000000–0x100000` (uboot, ubootconfigA/B, calibration).
- Risk: an oversized image would be written past the erased range (`0xD00000` or `0xF00000`) into
  unerased flash that holds the live `/overlay`. The sender must refuse anything larger than
  `0xC00000` bytes after the wrapper (the erase length used with `restore_flag = 0`).
- No PC-side tool name was found in U-Boot; the protocol (PC can report an error, type `5`)
  suggests a Tenda factory utility. An open re-implementation is straightforward (raw socket).

### 5. `ubootconfigA/B` — **two copies of one environment, not dual image (high confidence)**

- Standard redundant environment: CRC32 over `0x2000` bytes + flag byte; both CRCs valid. Copy A
  flag `0x12` (current), copy B flag `0x03` (older: default MAC, no Tenda factory variables).
  **Correction (lead, 2026-12-15):** U-Boot's `env_relocate_spec` reads `0x80000` and `0x82000`
  (both in `mtd2`), never `mtd3`. "Copy B" in `mtd3` is a leftover; see [`M7_RAM_BOOT_TEST.md`](../history/M7_RAM_BOOT_TEST.md) §3.1.
  **Correction (2026-12-20):** U-Boot then ignores these values, except `ethaddr`. Its built-in addresses are `192.168.2.1` and `192.168.2.2`.
- Relevant variables (A): `bootdelay=5`, `bootcmd=run flash_flash`, `ipaddr=192.168.1.1`,
  `serverip=192.168.1.66`, TFTP macros `update_kernel` / `update_rootfs` (serial console only),
  `RestoreFlag=1` and factory-test flags.
- No boot counter, no `active_bank`/`img_valid` logic: `active_bank` and `update_chk` are empty
  values only passed to the kernel command line; no U-Boot code reads `RestoreFlag`.
- 34 commands in the `U_BOOT_CMD` table, among them `sf`, `tftpboot`, `upgrade` (Intel UBI copy),
  `bootm`, env commands; **no** `spi_nand`, `nand`, `httpd`, `watchdog` or `bootcount`.

### 6. A kernel that loads but hangs — **recoverable by power cycle (high confidence, static)**

U-Boot has no watchdog and no boot counter, but none is needed: the listener runs **before**
`bootcmd` at every power-on. Power-cycle, then send the `0x5151` request inside the ~5 s window that
opens after the ~5 s countdown. This does **not** cover a damaged `mtd1` or environment (UART or
SPI programmer only — the network path cannot write them, which is also what makes it safe).

## Recovery procedure (all but the final write proven on 2026-12-18)

Steps 2 to 5 are what `tools/tenda_restore.py` does.

1. PC wired to the **LAN1 socket** with a plain cable, directly or through a plain switch. LAN0 stays on the
   injector, for power: it is `eth1`, which is deaf in U-Boot. Know the router's MAC
   (label / `ethaddr`).
2. Sender (raw socket, root): build the request frame (§3) with
   `restore_flag = 1`; prepare the **official Tenda `.bin`** (or a Pro image with the same layout);
   refuse it if `size − 0x40 > 0xC00000`.
3. Power-cycle the router; from ~4.5 s after power-on, send the type-1 request every ~200 ms until a
   `0x5151` type-`0x0d` ack arrives (the window lasts ~5 s).
4. Stream the image in ≤ 1 KiB `0x5252` chunks, each waiting for its ack (no blind retransmit), last
   one flagged `2`, as fast as possible (15 s budget).
5. Wait for the final `4` (success; LED blinking) or `5` (failure; LED solid), then power-cycle.
6. After the first boot, wipe the overlay (`firstboot -y && reboot`, or the reset button held 8 s; Tenda has disabled failsafe): the
   upper 1 MiB of `rootfs_data` was not erased.

## What was run on the i29

1. ~~Passive capture, handshake, sender, real time of a transfer.~~ Done on 2026-12-18 on LAN1: U-Boot answers, and `rehearse` sends the whole factory file in 5.2 s of the 15 allowed, nothing written.
2. `write` on the board: never run, and **not to be tried on an i29 that runs 6.12**. It would erase the guard, the rescue system and the settings.

## Live test and emulation (2026-12-14)

**Live test (read-only, request frames only).** Sender: a wired Linux host on the same L2 segment,
`AF_PACKET` tool that can only emit 60-byte type-1 `0x5151` requests (no `0x5252`, no type 2/4/5),
every 200 ms to the router MAC and to broadcast. The i29 was in AP mode, uplinked through `eth1`
(Livebox); `eth0_4` had no data link. `reboot` over SSH at T0.

- 1150 requests sent over 120 s (confirmed on the wire by `tcpdump`).
- Router MAC silent from T0+1 s to T0+64 s (covers the countdown and the ~5 s listen window), then
  Linux frames (STP, IPv6). **No reply of any EtherType.** The router booted normally; nothing
  written.
- Explanation (high confidence, below): U-Boot only configures the internal L switch.

**Port map (static + read-only device tree).** `eth0_4` = L-switch port 5 / PHY 5 (the LAN1 socket);
U-Boot's `GRX500-Switch` init configures the L switch only and even writes a PHY 5 setting. The R
switch carrying `eth1` is never set up as a port by U-Boot; it is only reset just before the kernel
starts. → the listener is reachable **only through the LAN1 socket**.

**Emulation (Unicorn, MIPS32 BE, `uboot_main.bin` at `0xa0400000`, hardware stubbed).**

- `autoboot_command` with `bootdelay=5` and no key: countdown `5…0`, then `net_loop(0xe)` is
  entered unconditionally, listens ~5 s, then `bootcmd` (**trigger confirmed**, high confidence).
- The exact probe frame (unicast and broadcast) is accepted: state → 1, ack built (type `0x0d`,
  probably EtherType `0x0000`), 4 × 15 s timeouts, `Upgrade overtime`, LED solid, endless loop.
  `do_flash` / `run_command("sf …")` **never called** (high confidence): a lone request is safe and
  only needs a power cycle.

**Tools (in Git):** [`tools/tenda_probe.py`](../../tools/tenda_probe.py) (macOS, BPF) and
[`tools/tenda_probe_linux.py`](../../tools/tenda_probe_linux.py) (Linux, `AF_PACKET`) can only emit the
type-1 request (no `0x5252`, no type 2/4/5) and also accept an ack with EtherType `0x0000`;
[`tools/emu_uboot.py`](../../tools/emu_uboot.py) reproduces the emulation from the maintainer's own
dump (`uboot_main.bin` + `syms.json`, made by `tools/uboot_dump.py`). Emulated result for a lone request, unicast
and broadcast alike: state 0 → 6, ack 52 bytes type `0x0d` EtherType `0x0000` at 0 ms, 4 × 15 s
timeouts, `Upgrade overtime` at 60 s, type `0x05` sent, `upgrade_led_on`; flash-path functions hit:
none.

**Remaining to prove on hardware** (2026-12-14: the handshake and a full transfer): since 2026-12-18 only the
final write.

## Evidence

Offsets, strings, function addresses and the annotated disassembly excerpts (`autoboot_command`,
`net_loop` mode `0xe`, the `0x5151`/`0x5252` dispatcher, `upgrade_request`,
`upgrade_data_handler`, `upgrade_update_state_machine`, `upgrade_flashing`) are in
[`raw/2026-12-14/T21_findings.md`](../raw/2026-12-14/T21_findings.md) §6.1–6.7.
