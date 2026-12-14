# Guide — U-Boot analysis for a recovery path without UART (M7 gate G2, board task T21)

**For:** an agent (or human) analysing the Tenda i29 V1.0 boot loader. **Read-only work:** nothing
is ever written to the router's flash. Context: [`ROADMAP.md`](ROADMAP.md) milestone M7,
[`KERNEL_FEASIBILITY_G1.md`](KERNEL_FEASIBILITY_G1.md) §5, rules in
[`AGENT_TASKBOARD.md`](AGENT_TASKBOARD.md) (own `agent/T21-uboot-recovery` branch + draft PR, rule 11).

## Why

A new kernel may only be flashed once a bad image is recoverable **without a serial console** (none
is planned). A Tenda TX9 Pro (same GRX500 family) U-Boot 2016.07-INTEL prints at boot
`Hit ESC to stop autoboot`, then `Wait for upgrade... use GRX500-Switch` and `tenda upgrade timeout`
(<https://forum.openwrt.org/t/tenda-tx9-grx500/137905>): a network upgrade listener may exist. Your
job is to prove or disprove it on the **i29**, and to document it precisely enough to use it.

## Hard rules

- **Never write flash:** no `mtd write`, `mtd erase`, `fw_setenv`, `sysupgrade`, `dd of=/dev/mtd*`.
  Reading `/dev/mtd*` is the only device access needed.
- **Dumps never go to Git** (`AGENTS.md`): keep them outside the repository (e.g. `../i29-dumps/`);
  `*.bin` is refused by CI anyway. Quote offsets, hashes and short disassembly excerpts only.
- Bound every command (`timeout`), stop your containers (board rule 11).

## Step 0 — Inputs (maintainer, on the router, read-only)

Partitions (`VERIFIED_FACTS.md`): `mtd1` uboot 512 KiB, `mtd2`/`mtd3` ubootconfigA/B 128 KiB each.

```sh
cat /proc/mtd                                   # confirm the numbering first
for n in 1 2 3; do cat /dev/mtd$n > /tmp/mtd$n.bin; done
sha256sum /tmp/mtd[123].bin
# copy to the PC (scp -O from the PC side), then: rm /tmp/mtd[123].bin
```

Record the hashes in the PR. Also capture `cat /proc/cmdline` and, if present, `fw_printenv`
output (read-only).

## Step 1 — Triage (30 min)

```sh
binwalk mtd1.bin                 # uImage header? LZMA second stage? DTB?
strings -n 6 mtd1.bin | grep -iE 'upgrade|GRX500-Switch|tenda|tftp|httpd|failsafe|ESC|bootdelay|recovery|reset|gpio|update_|bootcmd'
strings -n 4 mtd2.bin | head -80 # environment A (CRC32 + flag byte + NUL-separated key=val)
strings -n 4 mtd3.bin | head -80 # environment B
```

- If the main image is compressed (typical Intel layout: small SPL/1st stage + LZMA U-Boot), extract
  it (`binwalk -e`, or `dd` at the LZMA offset + `lzma -d`) and analyse the **decompressed** image.
- Parse both environments: note `bootcmd`, `bootdelay`, `ipaddr`, `serverip`, `update_kernel`,
  `update_rootfs`, any `active_bank`/`bootimg`/`img_valid` style variables (dual image?), and the
  flag byte that tells which copy is current.

## Step 2 — Disassembly setup

- Architecture: **MIPS32 big-endian** (interAptiv). Ghidra: `MIPS:BE:32:default`; radare2:
  `r2 -a mips -b 32 -e cfg.bigendian=true -m <load_addr> image.bin`. `tools/mdis.py` is for ELF
  files, not raw images.
- **Load address:** from the uImage header (`ih_load`) if there is one; otherwise find it from
  absolute pointers (`lui/addiu` pairs into the string table) — U-Boot relocates itself, analyse the
  pre-relocation image at its link address.
- Anchor on strings: cross-reference `Wait for upgrade`, `tenda upgrade timeout`, `GRX500-Switch`,
  `Hit ESC`. The command table (`U_BOOT_CMD` entries: name, max args, handler, usage) is a fast way
  to name functions — list every command found.

## Step 3 — Questions to answer (deliverable checklist)

1. **Does a network upgrade mode exist on the i29?** Function address, the string evidence.
2. **Trigger:** always for N seconds at every boot? Only when the reset button (which GPIO) is held?
   Only when the kernel/rootfs check fails? Only after an env flag?
3. **Protocol and addressing:** U-Boot as TFTP **client** (which server IP, which **file name**),
   TFTP server, HTTP page, or a raw Ethernet protocol (EtherType, frame format)? Router IP/MAC,
   port, on which switch port(s) ("GRX500-Switch").
4. **Accepted image:** expected format (the Tenda external wrapper of `AGENTS.md` — magic
   `0x27051956`, CRC poly `0xebb480e0` — or raw kernel/rootfs?), the checks performed, the max size,
   and **which MTD regions it writes**. It must never touch `uboot`/`calibration`.
5. **Dual image / fallback:** do `ubootconfigA/B` only store two copies of the environment, or
   select between two kernels? Is there a boot counter or "image valid" check?
6. **What happens on a bad kernel** that U-Boot loads but that hangs: does anything bring the
   router back to the listener without a console (watchdog + boot counter, reset button)?

## Step 4 — Passive confirmation on the device (no flashing, optional, maintainer)

The decisive and safe experiment: connect a PC directly to a LAN port, run
`tcpdump -i <if> -e -w boot.pcap` (or Wireshark), then power-cycle the router — once normally,
once holding reset for ~10 s while powering on. U-Boot's ARP/TFTP/other frames in the first
seconds reveal the client/server mode, IP addresses and the requested file name. Attach the
relevant packets (summarised) to the PR. Do **not** send any image to the router at this stage.

## Deliverable

`docs/UBOOT_RECOVERY_G2.md` with: input hashes; U-Boot version/build string; the answers to Step 3
(each with evidence: offset, string, short disassembly or packet excerpt, and a confidence level);
a **verdict** — *recovery without UART: proven / plausible / absent* — and, if proven, an exact
step-by-step recovery procedure (PC IP, file name, image format, button timing). Draft PR
`[T21] U-Boot recovery path analysis` against `fix/audit-p0`. The lead agent decides from it whether
gate G2 holds.
