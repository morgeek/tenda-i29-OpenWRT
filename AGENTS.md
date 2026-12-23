# AGENTS.md — Tenda i29 V1.0 Engineering & Firmware Guidelines

Technical rules and verified invariants for any contributor or AI agent working on this repository. Read this before modifying scripts, packages, or firmware build logic.

**Agent? Start with [`docs/AGENT_NEXT.md`](docs/AGENT_NEXT.md): your tasks, in order.** Run `git fetch --prune origin`, then read it when you start and before each new task. Note your progress in the text of your pull request.

**Working in parallel?** Read [`docs/PARALLEL_WORK_2026-12-22.md`](docs/PARALLEL_WORK_2026-12-22.md) before your next push or merge.

**Auditing the project?** Start with [`docs/AUDIT_BRIEF_2026-12-22.md`](docs/AUDIT_BRIEF_2026-12-22.md).

## Ground Rules

1. **No proprietary firmware or personal data in Git:**
   - **NEVER** commit original or rebuilt `.bin` firmware files, `.cfg` router config backups, SPI MTD dumps, private keys, or personal passwords. Keep all `.bin`/`.cfg` files outside the repo.
   - Tenda's U-Boot is no longer in the tree (maintainer, 2026-12-22). The tests that run it in an emulator need `python3 tools/uboot_dump.py` first ([`dumps/README.md`](dumps/README.md)). Never flash it back.
   - Never commit data that identifies one router: its MAC address in any form (also Wi-Fi BSSIDs and IPv6 link-local addresses), serial number, PIN, or its U-Boot environment (`mtd2`/`mtd3`). In fixtures use the made-up `58:d9:d5:00:00:NN`.
   - Only open-source scripts, documentation, and custom `luci-app-i29-pro` code belong in Git.
2. **Sources of truth:** [`VERIFIED_FACTS.md`](VERIFIED_FACTS.md) is authoritative for hardware facts; [`docs/STABILITY_STATUS.md`](docs/STABILITY_STATUS.md) is authoritative for current validation results and blockers; [`docs/ROADMAP.md`](docs/ROADMAP.md) is the project summary.
3. **Branch and hardware baseline:** the maintainer stopped all development and validation tasks for the Linux 4.9 stack on 2026-12-21. Do not start new 4.9 work: its files are on the branch `legacy`, frozen. **Since 2026-12-22 `main` carries the 6.12 system as a test version** (maintainer's decision, before the release criteria are met). The bench i29 now runs Linux 6.12 behind the boot guard. All new development and acceptance work targets Linux 6.12 on `dev`; agent work uses task branches and is integrated there. `main` changes only on the maintainer's word.
   **Four permanent branches** (maintainer, 2026-12-23): `main` = code that ran on the i29; `dev` = the next image, simulated only (it was `fix/audit-p0`); `research` = ideas and drafts not chosen for an image; `legacy` = the 4.9 system, frozen (it was `legacy-4.9`). An idea goes from `research` to `dev`, then to `main` after a trial on the i29. Any other branch is temporary: one per PR, deleted at the merge. The commit of an image that ran on the i29, or was built to run there, is kept by a tag `trial-N-date`, not by a branch. The other `agent/T*` names in the documents are branches already merged in `dev` and deleted.
4. **Never risk a brick:** there is no SPI clip. On any i29 still running stock `4.9.206`, nothing that writes U-Boot, its environment, calibration, the kernel or the rootfs runs until the conditions of [`docs/FIRST_FLASH_6.12.md`](docs/FIRST_FLASH_6.12.md) hold. An upgrade on stock `4.9.206` touches `/overlay` only and goes through the backup gate of `tools/deploy_pro_stack.sh` ([procedure](docs/PRO_STACK_AND_DEPLOYMENT.md#upgrading-a-router-that-already-runs-i29-pro)).
   **Current bench unit status (2026-12-22):** Linux `6.12.112` / OpenWrt `25.12.6` has been **flashed behind the boot guard** since 2026-12-20 (rescue tested automatically via 3 failed boots and in RAM at `192.168.2.1`); since 2026-12-22 it runs an unchanged CI image, now `5c81b79` (trial 13, 2026-12-23), installed with `sysupgrade`, and the **`J1` serial console works** (`115200 8N1`). Prefer reversible tests when investigating live issues, and only touch `mtd`/bootloader through the validated guard/rescue flow ([`docs/NO_UART_TESTS.md`](docs/NO_UART_TESTS.md) applies only when serial console is unavailable).
5. **Type a procedure before you publish it.** Every command meant for the router must have run in the emulator or on the virtual machines first (`tools/emu_uboot_ramboot.py` reads the ones of the documents), and a whole image must have been started, not only its parts ([why](docs/SIMULATION_FINDINGS.md)). Say where each thing is proven: read, emulated, virtual machine, or the i29.
6. **The plan** is [`docs/PATH_TO_THE_GOAL.md`](docs/PATH_TO_THE_GOAL.md). The first installation of 6.12 has its own conditions: [`docs/FIRST_FLASH_6.12.md`](docs/FIRST_FLASH_6.12.md).
7. **Parallel work:** external agents pick tasks from [`docs/AGENT_TASKBOARD.md`](docs/AGENT_TASKBOARD.md) and follow its rules of engagement (own `agent/T<NN>-*` branch + draft PR to `dev`, or to `research` for a draft; never push to a permanent branch).
8. **Name, and work that can be offered to OpenWrt** (maintainer decision, 2026-12-22):
   - The project is called **"i29 Pro"**, described as "based on OpenWrt". Never put OpenWrt in a product name or join it to another word ("OpenWrt Pro"), always spell it "OpenWrt", and never suggest that OpenWrt makes or endorses this project ([trademark policy](https://openwrt.org/trademark)). Existing repository names and URLs stay as they are.
   - Write new work so that it can be proposed to the community: follow [`docs/UPSTREAMING.md`](docs/UPSTREAMING.md). In short: one change per patch, a source and licence for anything taken from elsewhere, credit to its author, and a statement of where it was tested.
   - **An agent never adds a `Signed-off-by` line and never submits, comments or posts to OpenWrt.** The maintainer reviews, signs with a real name and e-mail address, discloses the AI assistance, and sends.

## Binary & Architecture Constraints

- **Target SoC:** Intel/Lantiq **GRX350/GRX500 (`xrx500`)**, `MIPS interAptiv (multi) V2.0`, 2 cores x 2 VPEs (stock 4.9: Linux uses 3, the fourth runs the PPA firmware; 6.12: Linux uses all 4), big-endian MIPS32r2, `musl` soft-float (`ld-musl-mips-sf.so.1`), `128 MiB` of DRAM, all of it given to Linux (`mem=128M@512M`, measured), `16 MiB` SPI NOR (Winbond W25Q128, 64 KiB blocks).
- **ZERO MIPS16 instructions:** The i29 CPU implements `dsp mt eva` ASEs and **does not support MIPS16e**. Always fetch `mips_mips32` (`0x50001005`) packages from OpenWrt 19.07.1 or compile with `-EB -march=mips32 -mno-mips16 -msoft-float` — never use `mips_24kc` MIPS16 (`0x74001005`, causes `Bus error` / `SIGBUS`).
- **Ultimate project objective:** produce a flashable `.bin` that replaces the i29's complete OS with a recent Linux `6.x` kernel, while preserving the functionality already present on Git `main`, including Wi-Fi multi-SSID and Intel PPA hardware acceleration. The current Linux `4.9.206` image remains the proven baseline until the replacement passes recovery, hardware, and feature-parity gates.
- **Current validated images: keep the factory `4.9.206` kernel byte-identical (`0x40..0x200040`):** Internal kernel uImage uses standard zlib CRC32 and boots Wi-Fi 6 (`mtlk.ko`) + Intel PPA hardware offload (`ppa_api.ko`, `MPEFW` on CPU#3). This constraint protects today's proven image; it does not define the final project target.
- **Current stock-kernel runtime invariants:**
  - `lib/modules/4.9.206/mtlk.ko`, `ppa_api.ko`, `/lib/firmware/*`
  - `usr/sbin/read_img` + `usr/lib/libsafec-3.3.so.3` + `etc/uci-defaults/13_fix_group_user` + `usr/lib/opkg/info/*.control` (needed for Wi-Fi 6 calibration & `nwk` user)
  - `sbin/limitTemperature.sh` (thermal protection at `105–110 °C`)
  - `etc/sh/ap_watchdog.sh`, `bin/steerd`, `usr/bin/switch_cli`, `sbin/ubusd`, `usr/sbin/hostapd`
  The Linux 6.x replacement may use different implementations, but must preserve the user-visible and hardware functionality before it is accepted.
- **`ubusd` socket compatibility:** Factory `ubusd` binds `/var/run/ubus/ubus.sock`. Configure `rpcd.@rpcd[0].socket` and `uhttpd.main.ubus_socket` accordingly and symlink `/var/run/ubus.sock` in `/etc/rc.local`.

## Linux 6.12 image (M7, `research/kernel-6.12/`)

- **Flashed on the bench i29 since 2026-12-20** (behind the boot guard, `i29-state`: `0 attempt(s) not confirmed`, `7h50m` overnight soak at `83.2 °C`, `2.32 GB` 2.4 GHz + `1.02 GB` 5 GHz). What runs there today: [`docs/STABILITY_STATUS.md`](docs/STABILITY_STATUS.md). Built by the Research CI from the community port `mordesku/openwrt-tp-link-ax50` at `04bbf10`, with our patches, device tree and packages. Always say where each result comes from: build, emulator, virtual machine, or the i29.
- **U-Boot reads a fixed 2 MiB at `0x100000`** for a flash start in Tenda's layout: kernel + DTB, LZMA uImage, at most 2,097,152 bytes (CI gate). The installed system starts through the boot guard, which reads up to 4 MiB (`antibrick/layout.h`). The RAM test image is loaded at `0x84000000`, not at the load address.
- **Time comes from the GPTC timers** at a fixed 200 MHz, as on the stock kernel; the CPU clock may change (`grx500-cpufreq`, off until a `/pro/` profile is chosen).
- **PPA replacement is not validated:** the CI image includes GRX500 PAE and nft flow-offload modules, but the stock `ppa_api.ko`/MPEFW stack is not used on 6.12. `flow_offloading_hw` stays disabled: its Wi-Fi flow-setup bug is fixed in code only (`agent/T71-hw-offload`), and the PAE takes routed traffic only while the i29 is a bridge. No PAE session or parity with stock PPA has been measured on the board ([`docs/STABILITY_STATUS.md`](docs/STABILITY_STATUS.md) F5).
- **Wi-Fi:** plan A is the port's `wave600_wifi` with patches `0001` to `0014`, `0019` and `0020`, **running live on both bands**. Broadcast and multicast reach Wi-Fi clients since `0012` (ARP and mDNS measured, 2026-12-22). The firmware asserts 244/2/34, 2302/0/71 and 137/5/33 have one cause, read in the firmware: a missing hidden master VAP. The fix is `0019` **with** `0020`, on the i29 since 2026-12-22: no assert in 12 h 44 on `6cdeea5`, the 24 h runs still needed. **Never install trial images 8, 9 (`0015`) or 10 (`0019` alone).** See [`docs/WIFI_6.12_PARITY.md`](docs/WIFI_6.12_PARITY.md), [`docs/STABILITY_STATUS.md`](docs/STABILITY_STATUS.md), and [`docs/HW_FINDINGS_2026-12-20.md`](docs/HW_FINDINGS_2026-12-20.md) §§21-30. Plan B (MaxLinear's driver) was also tested on the real chip (assert `0x0407`, see [`docs/WIFI_PLAN_B.md`](docs/WIFI_PLAN_B.md)). Tenda's and MaxLinear's firmware files never go into Git or a published artifact.
- **Installation, guard and rescue** ([`docs/ANTIBRICK_DESIGN.md`](docs/ANTIBRICK_DESIGN.md)): **proven on the real i29** (2026-12-20): `i29-rescue.bin` boots in RAM and automatically from flash after 3 failed boots, serving SSH at `192.168.2.1` for clean `i29-flash` recovery without `J1`.

## Image Format & Tooling (`build_final.py`; `tools/build_pro_firmware.py` on `legacy`)

- `0x00..0x40`: Tenda external uImage-like wrapper (`magic=0x27051956`, `sig@0x20=0200000001064010`, sizes `@0x0c` and `@0x28`, reflected CRC32 poly **`0xebb480e0`** at `@0x18` `dcrc` and `@0x04` `hcrc`).
- `0x40..0x200040`: Internal `2 MiB` kernel uImage (standard zlib CRC32, keep untouched).
- `0x200040..EOF`: SquashFS v4.0 XZ, `-b 262144` (`--b256`).
- **Case-sensitive filesystem required:** Running `unsquashfs`/`mksquashfs` on macOS requires a case-sensitive volume (Linux recommended). Non-root builds must preserve `0/0` ownership and `/dev/console` (`c 600 0 0 5 1`).
- **Static inspection on macOS:** Use `tools/verify_core.py`, `tools/mdis.py`, and `tools/build_pro_firmware.py --analyze` (uses `PySquashfsImage`).

## Recovery Paths

- **UART serial (`J1`, verified 2026-12-20):** `ttyLTQ0`, `115200 8N1`, 3.3 V USB-TTL. Label pads by **position and signal only** (never by wire color): square pad = `3.3 V` (do **not** connect), next = `TX`, next = `RX`, pad next to the `J1` marking = `GND` ([`docs/UART_AND_PORTS_2026-12-16.md`](docs/UART_AND_PORTS_2026-12-16.md)). Readable serial boot log verified.
- **U-Boot TFTP (`bootdelay=5`):** `ipaddr=192.168.2.1`, `serverip=192.168.2.2` (built-in values: U-Boot ignores the flash environment except `ethaddr`), uses the `J1` UART console; split original firmware into `kernel` (`0x40..0x200040`) and `rootfs` (`0x200040..EOF`) before flashing via `update_kernel` / `update_rootfs`.
- **Tenda network recovery, LAN1, no UART:** [`tools/tenda_restore.py`](tools/tenda_restore.py) ([procedure](docs/UBOOT_RECOVERY_G2.md#the-sender-toolstenda_restorepy)). On the board (2026-12-18): U-Boot answers on LAN1 and a full `rehearse` of the factory file passed (5.2 s of 15, nothing written, [results](docs/BENCH_RESULTS_2026-12-18.md#part-c-u-boots-network-recovery-on-lan1)). `write` has only run in the emulator. The i29 is normally cabled on LAN0/PoE only: this path needs a cable from the PC to LAN1.
- **No failsafe on stock `4.9.206`:** its start-up has the failsafe wait disabled ([`docs/ANTIBRICK_READONLY_2026-12-16.md`](docs/ANTIBRICK_READONLY_2026-12-16.md)), and holding reset **8 s** while running triggers a factory reset. **On the `6.12` guard image:** automatic fallback to `i29-rescue` (`192.168.2.1`) after 3 failed boots is **verified live on the i29** (2026-12-20); holding reset at power-on is designed to enter rescue directly (not yet tested by hand).
