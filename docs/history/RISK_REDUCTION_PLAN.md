# Risk reduction plan — raising the odds of the three tracks

> **History (2026-12-24):** plan of 2026-12-15. Since then: no SPI clip was bought, the serial console works (2026-12-20), and Linux 6.12 is installed behind the boot guard. Nothing of this page is to be run any more. Current state: [ROADMAP.md](ROADMAP.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

> The order of the work is now defined in [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md); where they differ, it wins.

State: **2026-12-15**. Requested by the maintainer: raise the chance of success of every track as far as it goes, and record it in Git.
This plan ranks the actions by what they add, says what each costs, and links the tool or the runbook that carries it out.
It changes no rule of [`AGENTS.md`](../../AGENTS.md): nothing below the kernel is written before gate G2 holds, and every step on the
router waits for the maintainer's go-ahead, one step at a time.

> **The percentages are estimates, not measurements.** They come from what is known today (CI results, emulation, the
> 2026-12-14 dumps and probes). They are there to compare the actions with each other.

## 1. Where we start

| Track | Estimate | What it rests on | Biggest unknown |
|---|---|---|---|
| **A. Pro stack on the Tenda firmware** (PR #2, M1, M6) | 85–90 % | Same kernel and drivers; CI green including the QEMU router; any mistake can be undone over SSH | Never run on the i29 (T15) |
| **B. Full hardware control** (SPI backup, U-Boot env, full RAM) | ~80 % | Flash part known (W25Q128), env layout decoded, U-Boot disassembled and emulated | Mostly a hardware question: a SOIC-8 clip |
| **C. Linux 6.12 with Wi-Fi 6** (M7) | 30–40 % | Kernel builds and fits 2 MiB; U-Boot loads it in the emulator; `gen6b` patch compiles; multi-SSID works on a mock firmware | Never booted on the i29; the Wi-Fi bring-up on the real chip |

## 2. Actions, ranked by gain

| # | Action | Tracks | Cost | Gain (estimate) | Needs the router? |
|---|---|---|---|---|---|
| 1 | **SOIC-8 clip + the Raspberry Pi as SPI programmer**: three identical reads of the 16 MiB flash | B, C, and A indirectly | ~10 € (clip) | B → ~95 %. Makes **everything** reversible, so G2 holds by itself | Yes, board unpowered |
| 2 | **UART console on J1**, through the Raspberry Pi (or an ESP32) at 3.3 V | C, B | 0 € (3 wires) | C → ~50 %: the 6.12 kernel can be booted **from RAM** (`tftpboot` + `bootm`), nothing flashed, and its boot log read | Yes |
| 3 | **RAM trial of the Pro stack, block by block** (`tools/ram_trial.sh`, this PR) | A | 0 € | A → ~95 %: every block of PR #2 runs on the real router before anything is written to flash | Yes, RAM only |
| 4 | **Wired SSH link** to a LAN port of the i29 during the trial | A | 0–15 € (cable or USB adapter) | Removes the main way to lose the session: the Mac is on 5 GHz Wi-Fi, and blocks 5 and 6 can touch Wi-Fi | Yes |
| 5 | **Recovery listener handshake through the LAN1 socket, with a plain cable** | B, C | 0 € | G2 proven live without the clip (handshake only, nothing erased) | Yes |
| 6 | **Feature port and Wi-Fi gaps off-device** (QEMU, mock firmware) | C | Time only | Shortens the work left after first boot; no risk | **No** |
| 7 | **One reboot test** after the real install (Path A) | A | 1 min of downtime | Proves the boot path (`rc.local`, `i29-rollback`, ubus socket link) that a RAM trial cannot | Yes |

Order of execution: 3 and 4 first (free, and they close track A), then 1 and 2 (one opening of the case does both), then 5, then the
real install with 7. Item 6 runs in parallel at any time.

## 3. Track A — Pro stack: from 85–90 % to ~95 %

### 3.1 RAM trial, block by block (`tools/ram_trial.sh`)

**Run on the router on 2026-12-16: all six blocks passed, see [`RAM_TRIAL_2026-12-16.md`](RAM_TRIAL_2026-12-16.md).**
Follow-up read-only tests the same day ([`READONLY_TESTS_2026-12-16.md`](READONLY_TESTS_2026-12-16.md)): **the full install does not fit in `/overlay` with the new `busybox`** (about 1,192 KiB needed, 1,124 KiB free), and `overlay_guard.sh` does not count the CI-built packages yet. One 6.12 device-tree interrupt was wrong and is fixed.
A second read-only series ([`LIVE_READONLY_2026-12-16.md`](LIVE_READONLY_2026-12-16.md)) captured real stock outputs as test fixtures and measured the RAM: **128 MiB, nothing hidden**.

Every file of the block is staged in `/tmp` and **bind-mounted** over the router's file. Before the first block, `/etc` is replaced by a
RAM copy, so `uci commit`, passwords, crontabs and every other config change also stay in RAM. A reboot undoes everything.
`status` lists any file of `/overlay` (the flash) changed since the trial started, so the "nothing written" claim is checked, not assumed.

```sh
# on the PC: copy the branch to the router's RAM
scp -O -r tools luci-app-i29-pro packages root@<ROUTER_IP>:/tmp/pro/
# on the router
sh /tmp/pro/tools/ram_trial.sh start 1              # dry run: what block 1 would do
sh /tmp/pro/tools/ram_trial.sh start 1 --apply      # read-only checks
sh /tmp/pro/tools/ram_trial.sh start 2              # dry run of block 2 ...
sh /tmp/pro/tools/ram_trial.sh start 2 --apply      # ... then for real, in RAM
sh /tmp/pro/tools/ram_trial.sh status
sh /tmp/pro/tools/ram_trial.sh revert               # or reboot
```

| Block | Content | Restarts | What to test before going on | Auto-revert |
|---|---|---|---|---|
| 1 `checks` | Read-only: kernel, free RAM, bind self-test in `/tmp`, `overlay_guard.sh check`, `verify_on_device.sh --no-probe`, failsafe facts, plans of blocks 2, 3 and 5 | — | The report | — |
| 2 `ui` | `/www/pro` SPA, LuCI view and menu | — | `/pro/` loads (empty the cache: the service worker keeps old files) | off |
| 3 `backend` | `rpcd/i29pro`, `cgi-bin`, init scripts, reset button, health guard, `i29acme` | `rpcd` | The PR #2 audit checklist of [T15](HARDWARE_SESSION_T15.md), 2FA from a second browser | off |
| 4 `i29prod` | C daemon from the CI artifact | `i29prod` | `ubus call i29prod …`, NDR counters, `status.json` | off |
| 5 `webstack` | uhttpd, rpcd, LuCI and libraries of `packages/` (25.12 sources) | `rpcd`, `uhttpd` | LuCI login, `/pro/`, 2FA, `uclient-fetch https://letsencrypt.org/` | **300 s** |
| 6 `libs` | `busybox` 1.37.0, `zlib` 1.3.2, `libnl` 3.12.0 from the CI artifacts | — | New shells, cron, DHCP; Wi-Fi only from a wired session | **300 s** |

Rules built into the tool:

- **Dry run by default.** `start N` prints the plan; `--apply` is needed to change anything.
- **Dropbear is never touched.** SSH is the way back in every block.
- **Blocks 5 and 6 revert by themselves after 300 s** unless `confirm` is run. Block 5 is the only one that can cut the web UI; block 6
  the only one that can break the shell. The stock BusyBox is saved in `/tmp/ram_trial/bin` first, and the revert runs on it.
- A new BusyBox that drops a stock applet is refused (`--force` to override).
- Existing configs are kept; a package's new default config is saved next to it as `-opkg`, in RAM. `uci-defaults` are not run.
- New library names (the 25.12 stack has versioned SONAMEs) go to a RAM directory added to musl's search path, in the RAM `/etc`.
- A missing file is merged into a RAM copy of its directory only if that directory is small (2 MiB); otherwise it is listed as skipped.
- If a mount cannot be taken down, the RAM copies are kept on purpose and the tool asks for a reboot.

What the RAM trial **cannot** prove: the boot path (`rc.local`, `S09i29-rollback`, the ubus socket link at boot), the JFFS2 space after
the real install, and `opkg` itself. Those are covered by `deploy_pro_stack.sh --check`, its backup gate, and action 7.

Tested in CI-like conditions by [`tests/test_ram_trial.py`](https://github.com/morgeek/tenda-i29-OpenWRT/blob/legacy/tests/test_ram_trial.py): a fake router root, stubbed `mount`/`umount`,
under BusyBox `ash`. It checks the plans, that unmounts are the exact reverse of mounts, the restarts, the timer and `confirm`, the
BusyBox guard, the library symlink case, and that no file outside the RAM directory changes.

### 3.2 Around the trial

- **Wired session** (action 4) before blocks 5 and 6; keep a second SSH session open during each block.
- **Off-router backup first**: `overlay_guard.sh backup`, SHA-256 computed on the PC, as the deployment procedure already requires.
- After all six blocks pass: `revert`, then the real install with `deploy_pro_stack.sh` and one reboot test (action 7).

## 4. Track B — hardware control: from ~80 % to ~95 %

**Action 1, SPI backup with the Raspberry Pi** ([`CONTROL_SURFACE_MAP.md`](CONTROL_SURFACE_MAP.md) axis A1):

1. Open the case, photograph the flash chip marking (W25Q128 expected, SOIC-8 or WSON-8). WSON-8 cannot take a clip: stop there.
2. Wire the clip to the Pi's SPI0 (3.3 V logic): CS → GPIO 8 (pin 24), MISO/DO → GPIO 9 (pin 21), MOSI/DI → GPIO 10 (pin 19),
   CLK → GPIO 11 (pin 23), GND → pin 25, VCC → 3.3 V (pin 17). WP# and HOLD# stay at VCC (most clips leave them to the board).
3. Router **unplugged** (no DC, no PoE). `flashrom -p linux_spi:dev=/dev/spidev0.0,spispeed=1000 -r read1.bin`, three times.
   If the chip is not detected, the SoC is probably drawing current through VCC: power VCC from a stronger 3.3 V source rather than the Pi pin.
4. The three SHA-256 must match. Compare `mtd1` (U-Boot) and the calibration range with the 2026-12-14 dumps: identical expected.
5. Keep three copies off the router (Mac, NAS, cold storage). **No write** to the chip before the maintainer decides.

A CH341A also works, but only a 3.3 V version: the common black board drives its data lines at 5 V.

**Action 5, listener handshake with a plain cable.** The only port U-Boot initialises is the LAN1 socket (`eth0_4`, [corrected 2026-12-16](UART_AND_PORTS_2026-12-16.md)).
It carries no PoE: LAN0 stays on the injector for power, and a plain Ethernet cable goes from the PC into LAN1. No DC adapter is needed. Runbook:
[`UBOOT_RECOVERY_G2.md`](../guides/UBOOT_RECOVERY_G2.md); once acked, U-Boot waits until power-cycled.

**Then (read-only first):** env copy B, and the ideas of axes A4–A8. The DRAM size (axis A3) is settled: 128 MiB, measured on
2026-12-16 ([`LIVE_READONLY_2026-12-16.md`](LIVE_READONLY_2026-12-16.md#7-dram-size)).

## 5. Track C — Linux 6.12: from 30–40 % to ~50–60 %

The track fails today for want of a **first boot**, not of code. The ordered unlocks:

1. **UART (action 2).** The project chose no UART on 2026-12-14; this plan recommends reconsidering it, because it is the only way
   to boot a kernel from RAM with this U-Boot ([`M7_RAM_BOOT_TEST.md`](M7_RAM_BOOT_TEST.md): the flash environment is ignored).
   With the console: interrupt `bootdelay=5`, `tftpboot 0x84000000 <6.12 uImage>`, `bootm 0x84000000`. Nothing is written to flash,
   and a power cycle is back to stock. The Pi's UART (GPIO 14 TX pin 8, GPIO 15 RX pin 10, GND pin 6) is 3.3 V, like `ttyLTQ0`.
   Connect TX, RX and GND only, never the 3.3 V pin.
2. **SPI backup (action 1)** before any 6.12 test that writes flash. With both, a failed flash is a 5-minute restore.
3. **Staged bring-up**, each stage with its own pass criterion, stopping at the first failure:
   1. serial console reaches a shell (initramfs);
   2. Ethernet through GSWIP, SSH;
   3. both PCIe links up, `8086:09d0` listed;
   4. WAV600 firmware loaded, calibration read from the stock MTD;
   5. one SSID on one band, then both bands;
   6. multi-SSID, then the PAE NAT offload, compared with the stock PPA.
4. **Off-device now (action 6):** the 22 back-end methods with their own dependency
   ([`FEATURE_PORT_INVENTORY.md`](FEATURE_PORT_INVENTORY.md)), the Config Guard helper, then the Wi-Fi gaps of the
   [driver README](../../research/kernel-6.12/wave600-gen6b/README.md) (clients per radio, channel switch, country change).

## 6. What would lower the odds

- Writing U-Boot, its environment or calibration before the SPI backup exists.
- Running blocks 5–6 over Wi-Fi only.
- Treating the RAM trial as a proof of the boot path (it is not: action 7).
- Leaving `main` behind: it stays the only version proven on the router until T15 passes.

## 7. Decisions needed from the maintainer

| Decision | Recommendation |
|---|---|
| Go-ahead for block 1, then for each next block of the RAM trial | Yes, in order, one at a time |
| Buy a SOIC-8 clip and use the Raspberry Pi as programmer | Yes: the largest gain for the smallest cost |
| Reconsider the UART (3 wires, no soldering if the pads take hook clips) | Yes, for track C |
| Listener handshake through the LAN1 socket with a plain cable, router powered by the injector on LAN0 | Yes |
