# AGENTS.md: the rules of this repository

For every contributor, person or AI agent. Rules only: the state is in [`docs/STATUS.md`](docs/STATUS.md), the work in [`docs/PLAN.md`](docs/PLAN.md).

**Start here:** `git fetch --prune origin`, then [`docs/AGENT_NEXT.md`](docs/AGENT_NEXT.md), one page: what we make, where it stands, your next task. Read it again before each new task.

**The project:** one image that replaces the whole system of the Tenda i29 V1.0 by Linux 6.12, based on OpenWrt 25.12, better than Tenda's own. The code of that system is in [`research/kernel-6.12/`](research/kernel-6.12/README.md) (a name from its beginnings: it is the main part of the project), its page in `luci-app-i29-pro/`, its programs in `src/`.

## 1. Never

1. **No proprietary firmware and no personal data in Git.** The repository is public.
   - **NEVER** commit original or rebuilt `.bin` firmware files, `.cfg` router config backups, SPI MTD dumps, private keys, or personal passwords. Keep all `.bin`/`.cfg` files outside the repo.
   - The firmware files of Tenda, Intel and MaxLinear never go into Git or a published artifact, but for the microcode of the sockets in the images and the source archive of a release, the nine Wi-Fi files of the i29 in one image of a release, with their licence (`tools/make_release.py --wifi`; the maintainer alone publishes it), and the modified images already published in the releases `v1.0.0` and `v3.0.0` ([decisions](docs/PLAN.md#decisions-in-force)); nor their message tables or disassembly listings: names, offsets, checksums and your own description only.
   - Never commit data that identifies one router or person: a MAC address in any form (also Wi-Fi BSSIDs and IPv6 link-local addresses), serial number, PIN, U-Boot environment (`mtd2`/`mtd3`), names of clients or networks. In fixtures use the made-up `58:d9:d5:00:00:NN`.
   - Tenda's U-Boot is no longer in the tree (maintainer, 2026-12-22). The tests that run it in an emulator need `python3 tools/uboot_dump.py` first ([`dumps/README.md`](dumps/README.md)). Never flash it back.
   - Only open-source scripts, documentation and our own code belong in Git.
2. **A weakness that someone could exploit goes to the maintainer alone, never in Git.** The same for the security state of the i29.
3. **Never risk a brick:** there is no SPI clip.
   - Nothing writes U-Boot, its environment or the calibration, ever, with or without a backup.
   - An i29 that still runs Tenda's `4.9.206`: nothing that writes the kernel or the rootfs before the conditions of [`FIRST_FLASH_6.12.md`](docs/guides/FIRST_FLASH_6.12.md) hold. An upgrade of the former 4.9 stack touches `/overlay` only and goes through the backup gate of `tools/deploy_pro_stack.sh` (branch `legacy`, [procedure](docs/history/PRO_STACK_AND_DEPLOYMENT.md#upgrading-a-router-that-already-runs-i29-pro)).
   - An i29 on 6.12: only touch `mtd` and the boot loader through the [guard and the rescue system](docs/guides/ANTIBRICK_DESIGN.md). Prefer reversible tests.
   - On a guarded 6.12 i29, `sysupgrade` / `/pro/` updates of a green CI image (passing `round612`) do not require `J1` once the maintainer gives the word. Without `J1`, still avoid raw `mtd`, `fw_setenv`, `firstboot`, `jffs2reset`, `i29-install`, `mem -w`, or `tenda_restore.py write` ([tests that are allowed](docs/history/NO_UART_TESTS.md)).
   - **Never install trial images 8, 9 (`0015`) or 10 (`0019` alone), nor `118c360`** ([STATUS](docs/STATUS.md#what-runs)). `0019` goes with `0020`, `0018` with `0026`.
   - **Every final `.bin` flashed on the `i29` must embed the nine Wi-Fi firmware files in SquashFS** (`tools/i29_wifi_fw.py image FACTORY.bin ...` or `tools/make_release.py --wifi FACTORY.bin`) so a factory reset or 5 s button press never leaves the router without Wi-Fi.
   - `flow_offloading_hw` stays off in every image.
4. **The router belongs to a home.** An agent does not touch it (no SSH, web, serial, scan or image) unless the maintainer has given it that session. An image is installed only with the maintainer's explicit word for that commit (via `sysupgrade` / `/pro/` once CI is green; `J1` is no longer required on a guarded 6.12 i29). Nothing that restarts, reloads or cuts the Wi-Fi during a watch.
5. **A legal limit (power, channels, radar wait) is never bypassed**, not even in a test option of the driver.
6. **Never skip or weaken a test to get green.** Never claim a test that was not run.

## 2. Branches

- **Four permanent branches** (maintainer, 2026-12-23 and 31): `main` = the code of the next release, every check of the CI green, tried on the i29 at the release; `dev` = the next image, simulated only; `research` = ideas and drafts not chosen for an image; `legacy` = the 4.9 system, frozen. An idea goes from `research` to `dev`, then to `main` once the CI is green, on the maintainer's word.
- **Any other branch is temporary:** one per pull request, deleted at the merge. Releases are tagged `vX.Y.Z`, and the `round612` CI gate upgrades from the latest green image of `dev` and back to it. A branch `agent/T*` that a page names and that is not on `origin` was merged and deleted: do not push it again.
- **Linux 6.12 only.** The maintainer stopped all work on the 4.9 system on 2026-12-21.

## 3. How to work

1. **Take a task by pushing its branch**, `agent/T<NN>-<slug>`, from `dev` (or from the branch that `AGENT_NEXT.md` names), with a draft pull request to `dev`, or to `research` for a draft. Look first: `git ls-remote --heads origin 'agent/T<NN>-*'`. The first branch pushed wins. If you give up, say so and close your pull request.
2. **One branch at a time for each agent.** Several small tasks for the same image go on the same branch, one commit each: twelve branches that depend on each other cannot be read.
3. **Never** push to a permanent branch, rewrite the history of a branch, merge, close or mark ready the pull request of another, or edit the settings, secrets or releases of the repository. The maintainer, or the agent named by the maintainer, merges.
4. **Work in your own clone or `git worktree`**, never in the one of another agent, and never mount it in a container.
5. **Stay inside the task.** No reformatting, no renaming, no other repair on the way: write it in the pull request.
6. **Confirm the problem before you correct it.** "Not a bug", with its reasons, is a good result.
7. **Type a procedure before you publish it.** Every command meant for the router must have run in the emulator or on the virtual machines first (`tools/emu_uboot_ramboot.py` reads the ones of the documents), and a whole image must have been started, not only its parts ([why](docs/history/SIMULATION_FINDINGS.md)).
8. **Say where each thing is proven:** read, emulated or simulated, virtual machine, or the i29. Only the i29 closes a line about the router. If a page contradicts the code, trust the code and correct the page.
9. **A change of the packet path or of the Wi-Fi gets a switch that is off at the start**, the commands that measure it, and its trial in [`I29_TRIALS.md`](docs/guides/I29_TRIALS.md). It is turned on by default once its trial has passed.
10. **For each new check, show that it fails** on a program broken on purpose. Suspect the simulator first: half of the failures were its own.
11. **Bound every run** with `timeout`, name your containers and stop them before you leave. A test that hangs is not a pass. Read `/proc/mounts` before an `rm -rf` near a chroot.
12. **Report in the text of the pull request**, under "Done", "Left" and "Question for the maintainer", with what the router must confirm: commands, expected result, way back. Without a pull request: the same three headings in your last commit. The maintainer also gets a summary in French, conclusion first.
13. Commits: `fix(acme): ...`, `test(i29prod): ...`. A push that touches `research/kernel-6.12/`, `src/i29prod/` or `src/i29-mqttd/` (the whole list: `on:` in [the workflow](.github/workflows/research-kernel-xrx500.yml)) starts an image build of two hours and a half. So does every later push to a pull request that touches it, even of a page, and it cancels the build under way: test here first, group your pushes.
14. **Hot-deploying `/pro/` static assets to the `i29`** writes temporarily into `/overlay/upper/www/pro/` (cleared/replaced on the next full image flash). `tools/deploy_ui.sh` opens one SSH session per file; to avoid the firewall SSH rate limit (`10` concurrent / `6` per min), send changed files in one single `tar` over SSH with the same `.new` + `gzip -9` + `sha256sum` + `wget` gzip check.

**Lead agent only** (propose the change in your pull request): `.github/workflows/*`, `VERIFIED_FACTS.md`, `docs/AGENT_NEXT.md`. **Edited by many:** `luci-app-i29-pro/usr/libexec/rpcd/i29pro`, `www/pro/app.js`, `i18n.js`: small edits, never reorder the keys.

### The documents

- **One fact, one place:** the state in `STATUS.md`, the work in `PLAN.md`, a measurement in the [hardware log](docs/reference/HW_FINDINGS_2026-12-20.md), the reason of a patch in the README of its folder. Elsewhere, a link.
- **No new page when an existing one can hold it**, no second list of work, no page with a date in its name outside `docs/history/`. An audit, a handoff or a review is the text of a pull request; what it finds goes in the plan.
- `docs/guides/` = what one does, `docs/reference/` = what one looks up, `docs/history/` = what is past: nothing there is a task or a state.
- A page that no longer serves goes to `docs/history/` in the same pull request that replaces it, with its links.

## 4. Finished means

Run what applies to the files you touched, on Linux or in a container, and give the result lines. New behaviour comes with a test, and you say what was **not** verified.

| You touched | Run |
|---|---|
| `rpcd` plugin (Lua 5.1) | `luac5.1 -p` on `luci-app-i29-pro/usr/libexec/rpcd/i29pro` and on each `usr/libexec/i29pro/*.lua`, `lua5.1 tests/test_rpcd.lua`, `lua5.1 tests/test_rpcd_mqtt.lua`, and `luacheck --globals arg --ignore 212 213 542 --std lua51 --no-max-line-length --no-unused-args --no-redefined` on the same files; then the `tests/integration/*612_it.sh` that name the method |
| Installer, settings guard | `sh tests/integration/run_in_docker.sh`, with `--with-guard` for the guard |
| `i29prod` | `cc -Wall -Wextra -Werror -Wno-unused-function -O1 -g -fsanitize=address,undefined -DI29PROD_UNIT_TEST -Isrc/i29prod/test_stubs src/i29prod/test_i29prod.c -o /tmp/t && /tmp/t` |
| `i29acme` | `cc -std=gnu99 -Wall -Wextra -Werror -Wno-unused-function -O1 -g -fsanitize=address,undefined -DI29ACME_UNIT_TEST src/acme/test_i29acme.c -o /tmp/a && /tmp/a` |
| `i29-mqttd` | `make -C src/i29-mqttd check`, then `lua5.1 tests/test_rpcd_mqtt.lua` |
| Settings backup, NAS | `python3 tests/test_i29_backup.py && python3 tests/test_nas_backup.py` |
| Shell (POSIX, BusyBox `ash` on the router) | `sh -n FILE` and `shellcheck -S warning -e SC1091,SC2034,SC2086,SC2154,SC3043 FILE` |
| `/pro/` | `node --check` on each `luci-app-i29-pro/www/pro/*.js`, then the `e2e-demo` job (`tests/e2e_demo.mjs`, `tests/sw_cache.mjs`). Every text exists in EN, FR, DE and ES |
| Boot guard, rescue, installation | The steps of `.github/workflows/antibrick.yml`, after `python3 tools/uboot_dump.py` |
| Packet path, Wi-Fi driver | `research/kernel-6.12/datapath/test/run.sh`, `offload/test/run.sh`, `wave600-gen6b/mock/run.sh`, in the container of `wave600-gen6b/mock/Dockerfile` |
| Documents | `python3 tests/test_docs.py`: links, one line for each piece of work, no order of work and no "image on the i29" outside their page |
| A whole image: upgrade, way back, settings | `tests/vm/i29_vm.py`, `tests/vm/i29_upgrade_paths.py`, with the image of the CI |

Line endings are LF everywhere. With GCC 12 or older on WSL2 and recent systems, the address sanitizer can hang at the start at 100 % CPU: use GCC 13 or newer, or `setarch "$(uname -m)" -R /tmp/t`, always under `timeout 120`. The kernel of WSL2 has no `bridge` family in `nftables`: `guests612_it.sh` and `settings612_it.sh` fail there on that alone; the kernel of the CI has it.

## 5. Name, and work offered to OpenWrt

Maintainer's decision, 2026-12-22.

- The project is called **"i29 Pro"**, described as "based on OpenWrt". Never put OpenWrt in a product name or join it to another word ("OpenWrt Pro"), always spell it "OpenWrt", and never suggest that OpenWrt makes or endorses this project ([trademark policy](https://openwrt.org/trademark)). Existing repository names and URLs stay as they are.
- Write new work so that it can be proposed to the community ([`UPSTREAMING.md`](docs/upstream/UPSTREAMING.md)): one change per patch, a source and licence for anything taken from elsewhere, credit to its author, and a statement of where it was tested.
- **An agent never adds a `Signed-off-by` line and never submits, comments or posts to OpenWrt** or any other project. The maintainer reviews, signs with a real name and e-mail address, discloses the AI assistance, and sends.

## 6. The machine, in short

Facts with their source: [`VERIFIED_FACTS.md`](VERIFIED_FACTS.md), authoritative. Board and chips: [`HARDWARE_MAP.md`](docs/reference/HARDWARE_MAP.md).

- **Processor:** Intel/Lantiq GRX350 (`xrx500`), MIPS interAptiv, 2 cores x 2 VPEs, all four used by Linux 6.12. Big-endian MIPS32r2, `musl`, soft float. **No MIPS16:** a program built with it dies with `Bus error` (`-EB -march=mips32 -mno-mips16 -msoft-float`).
- **Memory:** 128 MiB, 25 to 30 available with the house connected. **Flash:** 16 MiB SPI NOR, blocks of 64 KiB.
- **The kernel fits in 2 MiB** (2,097,152 bytes, kernel and device tree, LZMA uImage): U-Boot reads no more for a start in Tenda's layout. The CI refuses more. The installed system starts through the boot guard, which reads up to 4 MiB ([`layout.h`](research/kernel-6.12/antibrick/layout.h)). An image tried from RAM is loaded at `0x84000000`.
- **The image** is built by the CI from the community port `mordesku/openwrt-tp-link-ax50` at `04bbf10`, with our patches. An image straight from the CI has no Wi-Fi firmware: complete it with `tools/i29_wifi_fw.py`.
- **Time** comes from the GPTC timers at 200 MHz; the clock of the processor may change.
- **The i29 is a bridge.** Between the cables the switch carries the frames by itself (`right_auto`, on by default); it steps aside for VLAN filtering and for rules on the bridge. The rest, and all of the Wi-Fi, goes through the processors. The hardware table for routed traffic (PAE) does not help.
- **Tenda's 4.9 system** has its own rules (kernel byte for byte, image format, services that must stay): [`VERIFIED_FACTS.md`](VERIFIED_FACTS.md) §2 to §5, and `AGENTS.md` on the branch `legacy`.

## 7. If the i29 no longer answers

| Way | Proven | Page |
|---|---|---|
| **Rescue system:** by itself after three failed starts, SSH at `192.168.2.1`, then `i29-flash`. Reset held at power-on should lead there too | On the i29, but not the button | [`ANTIBRICK_DESIGN.md`](docs/guides/ANTIBRICK_DESIGN.md) |
| **Serial console `J1`:** `115200 8N1`, 3.3 V. By position, never by the colour of a wire: the square pad = 3.3 V, **never connected**; then TX of the i29; then RX; the pad next to the `J1` marking = GND. ESC within 5 s stops U-Boot (`192.168.2.1`, server `192.168.2.2`) | On the i29 | [`UART_RAM_BOOT.md`](docs/guides/UART_RAM_BOOT.md) |
| **Tenda's network recovery on LAN1**, without a console, with [`tools/tenda_restore.py`](tools/tenda_restore.py). Needs a cable from the PC to LAN1 | The answer and a full rehearsal; `write` in the emulator only. A probe leaves U-Boot waiting until the power is cut: the maintainer's action | [`UBOOT_RECOVERY_G2.md`](docs/guides/UBOOT_RECOVERY_G2.md), in French [`RECUPERATION_LAN1.md`](docs/guides/RECUPERATION_LAN1.md) |

- **Reset button while the system runs:** 5 s on 6.12, 8 s on Tenda's system, are a factory reset. Whenever the nine Wi-Fi files are in `/overlay` only (before a completed image is installed), it also erases them: do not press that long.
- Tenda's system has no failsafe mode. A button held from the power-on until Linux is up could end in a factory reset there (not tested).
