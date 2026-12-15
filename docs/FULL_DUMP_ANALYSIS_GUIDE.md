# T22 — Full router dump: preservation, decoding and the M7 open questions

Guide for an external agent. Board task **T22** in [`AGENT_TASKBOARD.md`](AGENT_TASKBOARD.md) (rules of engagement apply).

The maintainer provides a **complete read-only dump** of a working Tenda i29 V1.0. The job has two
goals:
1. **Nothing can be lost.** Verify the dump is complete and consistent, inventory every piece of
   per-device data, and write a restore matrix (which region can be rewritten by which path).
2. **Answer the M7 open questions** that only the dump can settle, for the Linux 6.12 port (Wi-Fi 6 +
   PAE offload): see [`KERNEL_FEASIBILITY_G1.md`](KERNEL_FEASIBILITY_G1.md).

Read first: [`AGENTS.md`](../AGENTS.md), [`VERIFIED_FACTS.md`](../VERIFIED_FACTS.md),
[`FLASH_LAYOUT_AND_UBOOT_NOTES.md`](FLASH_LAYOUT_AND_UBOOT_NOTES.md), [`HARDWARE_MAP.md`](HARDWARE_MAP.md),
[`UBOOT_RECOVERY_G2.md`](UBOOT_RECOVERY_G2.md), [`CONTROL_SURFACE_MAP.md`](CONTROL_SURFACE_MAP.md) §5.

---

## 0. Hard rules (any breach = PR rejected)

1. **The dump never enters Git.** That covers whole images, partitions, extracted files, the DTB, `mtlk.ko`,
   firmware blobs, `PSD.bin` and calibration. Work in a directory **outside** the clone, for example
   `~/i29-dumps/full-<date>/`. In the repository, commit only **documentation, hashes, offsets, sizes
   and tools**. Before every push, run `git status` and `git diff --stat`: no file above ~200 KB, and
   no `.bin`, `.img`, `.dtb`, `.ko`, `.tar` or `.gz`.
2. **Secrets and identifiers stay out of Git**, even in documentation. Mask them, for example
   `58:d9:d5:xx:xx:xx`. This covers:
   - MAC addresses (env `ethaddr`, calibration);
   - serial numbers;
   - Wi-Fi PSKs, root password hashes, Dropbear host keys, TLS/ACME private keys, API tokens.

   `rootfs_data` (the `/overlay` JFFS2) contains these. Inventory its **paths and sizes only**,
   never its contents.
3. **Do not touch the router.** No SSH write, no `fw_setenv`, no `mtd write`, no probe on the PoE
   socket. If something is missing from the dump, ask the maintainer in the PR and give the exact
   read-only command.
4. **No vendor bytes in tools.** Tools take the dump as input. They must not embed it, a slice of it
   or a value copied from it, except public magic numbers.
5. Name containers (`--name agent-T22-…`), wrap long runs in `timeout`, and stop what you started
   (board rule 11).

## 1. What the maintainer provides (and how it was read)

Expected set, all read through `/dev/mtdNro` (read-only device nodes):

| File | Source | Notes |
|---|---|---|
| `mtd0.bin` | `spi32766.1`, **whole 16 MiB chip** | The reference image. It must be exactly 16,777,216 B. |
| `mtd1.bin` … `mtd8.bin` | `uboot`, `ubootconfigA/B`, `calibration`, `kernel`, `rootfs`, `rootfs_data`, `res` | Must be byte-identical to the matching `mtd0` slices, except `mtd7`/`mtd8` (see §2). |
| `*.sha256` | `sha256sum` on the router **and** on the PC | The two must match, which proves the copy is intact. |
| Live state | `/proc/mtd`, `/proc/cmdline`, `/proc/cpuinfo`, `dmesg` (boot), `lspci`/sysfs, `/sys/firmware/fdt`, `/lib/firmware` listing | Text files. |

Read method (for reference, if something must be re-read; maintainer only):
```sh
# On the PC. Twice, compared: a single read can be torn while JFFS2 writes.
for n in 0 1 2 3 4 5 6 7 8; do
  ssh i29 "cat /dev/mtd${n}ro" > mtd$n.a.bin
  ssh i29 "cat /dev/mtd${n}ro" > mtd$n.b.bin
  ssh i29 "sha256sum /dev/mtd${n}ro"
done
sha256sum mtd*.bin
```
The regions `mtd1`–`mtd6` are static, so their two reads must be identical. `mtd7`/`mtd8` (live
`/overlay`) may differ between reads. If they do, record it; it is not an error. For a consistent overlay
snapshot, the maintainer adds `ssh i29 'tar -C /overlay -cf - .' > overlay.tar`. It is secret-bearing
and never enters Git.

## 2. Step 1: integrity and manifest

Verified layout (`FLASH_LAYOUT_AND_UBOOT_NOTES.md` §1):

| MTD | Name | Range | Size | Kind |
|---|---|---|---|---|
| mtd1 | uboot | `0x000000–0x07FFFF` | 512 KiB | SPL + LZMA U-Boot 2016.07 + GPHY FW. **Irreplaceable on this board.** |
| mtd2 | ubootconfigA | `0x080000–0x09FFFF` | 128 KiB | Redundant env, copy A (active, flag `0x12`) |
| mtd3 | ubootconfigB | `0x0A0000–0x0BFFFF` | 128 KiB | Old env (flag `0x03`); **not read by U-Boot** (its redundant copy is `mtd2`+`0x2000`) |
| mtd4 | calibration | `0x0C0000–0x0FFFFF` | 256 KiB | gzip → tar → tar → `cal_wlan0.bin`. **Per device, irreplaceable.** |
| mtd5 | kernel | `0x100000–0x2FFFFF` | 2 MiB | uImage, 2,076,624 B used |
| mtd6 | rootfs | `0x300000–0xEFFFFF` | 12 MiB | SquashFS `0x300000–0xBBFFFF`, then `0xFF` |
| mtd7 | rootfs_data | `0xD00000–0xFFFFFF` | 3 MiB | JFFS2 `/overlay` (hard-coded offset, **overlaps** rootfs and res) |
| mtd8 | res | `0xF00000–0xFFFFFF` | 1 MiB | Alias of the top of mtd7 |

Checks:
- `mtd0` size = 16 MiB.
- Every `mtdN` equals `mtd0[offset:offset+size]`.
- Hashes match between the router and the PC.
- Double reads are identical for mtd1–6.
- Differences between the double reads are reported for mtd7/8.
- Compare with the earlier hashes in `FLASH_LAYOUT_AND_UBOOT_NOTES.md` (`mtd1` =
  `b73429de…2117`). An `mtd1` change would be alarming.

Deliverable: a **manifest** (offset, size, SHA-256, kind, "per-device?") in the report, plus the tool
from §6.

## 3. Step 2: decode every region

For each region, give what it holds, its headers and CRCs, and whether it is per-device or generic:
- **mtd1:**
  - boot-ROM header, SPL, LZMA U-Boot (offset, decompressed size), GPHY firmware location;
  - any signature or authentication block (A4 said "none": confirm).
- **mtd2/mtd3:**
  - check the CRC32 of each copy (`0x0` over `0x5..0x2000`), and the flag byte;
  - list **every variable**, with secrets and MACs masked;
  - **write out `flash_flash` and every variable it calls, in full** (Q1 below).
- **mtd4:**
  - unpack the nested archive and give its size, structure and card ID CIS;
  - **settle the MAC question**: the flash-layout doc says "calibration & MAC data", the control-surface probe
    says "no MAC in mtd4". Where do the board MACs live (env `ethaddr`, calibration, elsewhere)?
- **mtd5:**
  - uImage header: name, load/entry, compression, data CRC check;
  - is a DTB appended or embedded? If so, extract it and compare it with `/sys/firmware/fdt`.
- **mtd6:**
  - SquashFS superblock (compression, block size, bytes used);
  - list of files (path, size, sha256) kept outside Git; in the report, only counts and key paths;
  - confirm the region after the image is erased (`0xFF`) up to `0xCFFFFF`.
- **mtd7/mtd8:** JFFS2 node scan, used/free blocks, file list (paths and sizes only).

## 4. Step 3: the M7 open questions (the point of the task)

Each answer needs **evidence** (offset, disassembly address, string, or command output) and a
**confidence level** (certain / high / medium / low).

| # | Question | Where to look |
|---|---|---|
| Q1 | *(Answered by the lead: a fixed 2 MiB `sf read` from `0x100000`. See `KERNEL_FEASIBILITY_G1.md`. T22 only confirms it from the new dump.)* **What does `flash_flash` do exactly?** Does U-Boot read the kernel from a fixed offset and fixed size (`0x100000`, 2 MiB?), or does it follow the uImage header length? Would a kernel larger than 2 MiB (for example 3.2 MB) boot if rootfs started later? | env mtd2/mtd3, U-Boot `bootm`/`sf read` code |
| Q2 | **Which `gen6` / `gen6b` firmware set does the vendor driver pick, and from what?** Chip ID `0x0910` rev A1 is the boot-log value. Are there register offsets or shared-RAM sizes that differ between the gen6 and gen6b paths? | `mtlk.ko` in mtd6 (strings, Capstone around `gen6b`, `wrx_600b`, `host_interface_gen6b`), boot log |
| Q3 | **Does `PSD.bin` hold a platform block for chip `0x0910` + card type `0x61` rev `E`?** Same parser as `wave600_psdb.c` in the 6.12 port (field `0x01` = chip ID, then hw type, then hw rev). | `/lib/firmware/PSD.bin` from mtd6 |
| Q4 | **What do the `.scd` files and `shared_header_checksum.txt` hold?** Is the host↔firmware shared header versioned by a checksum that a 6.12 driver must match? | `/lib/firmware` from mtd6 |
| Q5 | **The i29 DTS, as a list of facts:** partitions, SSC/SPI node, PCIe RC0/RC1 resets (`gpio-459`/`477`), switch L/R ports and PHY addresses, GPHY mux for the uplink socket, LEDs (`451`/`452`), reset `450`, watchdogs, reserved-memory (CBM, MPE, Wi-Fi). Diff it against the port's `grx500.dtsi` + `grx500_tplink_archer-ax50-v1.dts` at commit `04bbf10` (<https://github.com/mordesku/openwrt-tp-link-ax50>). | DTB from fdt / mtd5 (`dtc -I dtb -O dts`) |
| Q6 | **The stock offload config:** which PPA/MPE/CBM modules and parameters load (`/etc/init.d`, `/etc/modules.d`, `ppa` scripts), the session table size, and Wi-Fi direct-path use. This is the baseline the 6.12 PAE offload must match. | mtd6 + overlay paths |
| Q7 | **Is anything per-device stored outside mtd2–4 and mtd7?** Serial, MAC or keys in `res`, U-Boot, or anywhere else? | all regions |
| Q8 | *(Mostly answered by the lead from the factory image, see `PACKAGE_MODERNIZATION_M6.md`. T22 only reports what the live dump **adds**: overlay packages and versions, and any differences from the factory image.)* **Package inventory for M6.** Give every package's name, version and `Source`. For every shared library in `/rom`, list the ELF consumers (`DT_NEEDED`) and mark which consumers are stock Intel/Tenda binaries. Output as a table in the report, which feeds [`PACKAGE_MODERNIZATION_M6.md`](PACKAGE_MODERNIZATION_M6.md). | mtd6: `usr/lib/opkg/status`, `usr/lib/opkg/info/*.control`, `readelf -d` |

## 5. Step 4: per-device data inventory and restore matrix

1. **Inventory of irreplaceable data.** Give each item's location, its size, and why it cannot be
   regenerated. At least: `mtd1`, the env (MAC), `mtd4` calibration, plus anything found in Q7.
2. **Restore matrix.** Rows are regions; columns are the four rewrite paths:
   - **Tenda network listener:** from `0x100000` upward only, PoE socket, see `UBOOT_RECOVERY_G2.md`;
   - **SPI clip:** everything;
   - **Linux `mtd write`:** whatever is not locked;
   - **UART:** none on this board.

   For each region: is it possible, which tool, and what is the risk. Then answer the key
   question: **with only the network listener, what can we recover, and what is lost if mtd1, the
   env or mtd4 get damaged?**
3. **"Golden" restore set.** List the exact files and hashes the maintainer must keep in **two
   offline places** (for example disk and USB key). Name them only; never commit them.

## 6. Tool to write: `tools/dump_check.py`

A small, standard-library-only Python 3 script (no network, no writes outside its output directory):

- **Input:** a dump directory (`mtd0.bin`, optionally `mtd1..8.bin` and the `.a`/`.b` double reads).
- **Checks:** everything in §2. It also verifies these headers:
  - env CRC32 of both copies;
  - uImage header CRC and data CRC;
  - SquashFS superblock;
  - JFFS2 magic;
  - gzip magic of `mtd4`.
- **Output:** a manifest (JSON + Markdown table) with hashes, offsets and sizes, and **no content
  bytes**. Exit code: non-zero if any check fails.
- **Optional:** `--extract <dir>` splits the dump into its regions in a directory that the user names
  outside the repo.
- **Tests:** `tests/test_dump_check.py` on a **synthetic** 16 MiB image built inside the test, using
  public magics, fake env and fake uImage. Never use real dump bytes.

## 7. Deliverables, scope, acceptance

- **Branch / PR:** `agent/T22-full-dump`, draft PR `[T22] Full dump: preservation, decoding, M7 questions`
  against `fix/audit-p0`.
- **File scope:** new `docs/FULL_DUMP_ANALYSIS.md` (the report), new `tools/dump_check.py`,
  new `tests/test_dump_check.py`. Nothing else. Propose other edits in the PR description.
- **The report contains:**
  - the manifest from §2;
  - the region decode from §3;
  - Q1–Q8, each with evidence and confidence;
  - the inventory and restore matrix from §5;
  - "not verified" items stated plainly.
- **Acceptance:**
  - `python3 -m py_compile tools/dump_check.py` passes;
  - `timeout 120 python3 tests/test_dump_check.py` passes;
  - the result lines of `dump_check.py` run on the real dump are pasted in the PR, **masked**;
  - `git diff --stat` shows only the three files.
- **Done when:** the lead can answer Q1 (does a > 2 MiB kernel boot) and Q2/Q3 (does revision B
  need a different IPC, is there a PSD block for the card) from the report without opening the dump.
