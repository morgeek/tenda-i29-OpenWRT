# Turnkey Firmware Distribution & Agent Handoff Specification (`i29_pro.bin`)

> **Archived on 2026-12-25.** Nothing here is a task or a state. Its reasons against a published image still hold: line G7 of [`PLAN.md`](../PLAN.md). One exception, decided since: the releases `v1.0.0` and `v3.0.0` ([decisions](../PLAN.md#decisions-in-force)).

> **Scope (2026-12-21):** Tenda's 4.9 system with the Pro stack (branch `legacy`, release v1.0.0), for i29 units still on it. The maintainer stopped all 4.9 development and validation on 2026-12-21; this specification remains a reference for existing stock installations. The project i29 runs Linux 6.12: [FIRST_FLASH_6.12.md](../guides/FIRST_FLASH_6.12.md), [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Historical engineering specification for the discontinued Linux 4.9 Pro image. Its open distribution and hardware-acceptance tasks were closed by the maintainer on 2026-12-21; do not use this document to start or resume 4.9 work. The Linux 6.12 release plan is [`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md).

> [!IMPORTANT]
> Read [`AGENTS.md`](../../AGENTS.md) and [`VERIFIED_FACTS.md`](../../VERIFIED_FACTS.md) before touching any firmware build code. Never write `.bin` or `.cfg` files into Git, never touch U-Boot (`mtd1`, `mtd2`, `mtd3`) or `calibration` (`mtd4`), and do not mark `i29_pro.bin` production-ready without **3.3 V UART serial recovery ready**.

---

## 1. Non-Negotiable Hardware, Binary & Legal Constraints

| Constraint | Exact Requirement | Reference / Verification |
|---|---|---|
| **Hardware Revision** | Tenda i29 **Hardware Version `V1.0` ONLY** (`xrx500` GRX350, `128 MiB` RAM, `16 MiB` SPI NOR) | [`VERIFIED_FACTS.md`](../../VERIFIED_FACTS.md#1-live-hardware-measurements-observed-on-device) |
| **Stock Upgrade Baseline** | `US_i29V1.0in_V1.0.0.8(1975)` (`10,962,746` B, `sha256`: `7aad4bb7e8063c18d1b7d1b5e08c1af9852e9842f0702e8a02e0e24cd8df88ba`) | [`FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md`](FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md) |
| **CPU ABI & Zero MIPS16** | Big-endian `mips_mips32`, `musl` soft-float (`/lib/ld-musl-mips-sf.so.1`), `(e_flags & 0x04000000) == 0` on every ELF (`0x50001005` / `0x70001005`, never `mips_24kc` `0x74001005`) | [`ci.yml`](../../.github/workflows/ci.yml) |
| **Root Password Hash** | Target `musl` `crypt()` supports DES and `$1$` (MD5-crypt) ONLY — **never** `$5$` / `$6$` in `/etc/shadow` | [`VERIFIED_FACTS.md`](../../VERIFIED_FACTS.md#5-build-modes--preserved-invariants) |
| **Kernel `0x40..0x200040`** | Factory `4.9.206` kernel block (`2,097,152` B) MUST remain **byte-for-byte identical** (`mtlk.ko` & `ppa_api.ko` ABI) | [`build_pro_firmware.py`](https://github.com/morgeek/tenda-i29-OpenWRT/blob/legacy/tools/build_pro_firmware.py) |
| **SquashFS & Overlay Budget** | SquashFS v4.0 `-comp xz -b 262144` inside `12 MiB` `rootfs` (`ROOTFS_PART_SIZE = 12 MiB`), keeping **`>= 2 MiB` (`MIN_OVERLAY_MARGIN`)** free for JFFS2 `/overlay` | [`build_pro_firmware.py`](https://github.com/morgeek/tenda-i29-OpenWRT/blob/legacy/tools/build_pro_firmware.py) |
| **Tenda Wrapper Header** | `0x40` header (`magic=0x27051956`, `sig@0x20=0200000001064010`, reflected CRC32 poly **`0xebb480e0`** at `@0x18` `dcrc` and `@0x04` `hcrc`, `@0x28 == total_size`) | [`verify_core.py`](https://github.com/morgeek/tenda-i29-OpenWRT/blob/legacy/tools/verify_core.py) |
| **Critical `/rom` Invariants** | Preserve all 14 `REQUIRED_INVARIANTS` + `dnsmasq` user (`mtlk.ko`, `ppa_api.ko`, `read_img`, `libsafec-3.3.so.3`, `limitTemperature.sh`, `ap_watchdog.sh`, `steerd`, `msgd`, `msgagent`, `switch_cli`, `ubusd`, `hostapd`, `13_fix_group_user`, `passwd`) | [`build_pro_firmware.py`](https://github.com/morgeek/tenda-i29-OpenWRT/blob/legacy/tools/build_pro_firmware.py) |
| **Clean Repository Rule** | **ZERO** proprietary `.bin`, `.cfg`, MTD dumps, keys, or personal data in Git, without exception (`ci.yml` fails on any `*.bin`/`*.cfg`; the `dumps/` exception ended on 2026-12-22) | [`AGENTS.md`](../../AGENTS.md) |

---

## 2. Compliant Turnkey Distribution Architecture

> [!WARNING]
> **Why raw `i29_pro.bin` cannot be hosted directly in Git or public GitHub Releases:**
> `i29_pro.bin` embeds copyrighted third-party binaries extracted from the vendor firmware — Linux `4.9.206` kernel, proprietary `mtlk.ko` (WAV600), `ppa_api.ko` (Intel PPA), Wi-Fi radio firmware blobs, `steerd`/`msgd`/`msgagent`, and vendor userspace utilities. Hosting the assembled binary publicly creates copyright redistribution risk.

To make firmware distribution **ready to use with zero manual SDK setup** while staying clean and legally defensible:

1. **Channel A (Primary — Turnkey Container on GHCR, 1 Command on macOS/Windows/Linux):**
   - Publish a multi-arch (`linux/amd64`, `linux/arm64`) Docker image `ghcr.io/morgeek/tenda-i29-builder` that pre-bundles `squashfs-tools`, `esbuild`, `packages/*.ipk`, `luci-app-i29-pro/`, and the CI-built MIPS32-BE `i29prod` binary.
   - End users download the official stock `V1.0.0.8(1975)` `.bin` and run a single command to produce their own `i29_pro.bin` locally (verified via `tools/verify_core.py`) in ~10 seconds without installing an OpenWrt SDK or Linux VM.
2. **Channel B (Zero-Install Cloud — Fork + GitHub Actions `Build Pro Firmware (.bin)`):**
   - Users fork the repository and dispatch [`.github/workflows/build-firmware.yml`](https://github.com/morgeek/tenda-i29-OpenWRT/blob/legacy/.github/workflows/build-firmware.yml) supplying `firmware_url` + `sha256` (or a private draft release asset) to download `i29_pro.bin` + `i29_pro.bin.sha256` as an artifact.
3. **Channel C (discontinued with the 4.9 track on 2026-12-21 — Deterministic Binary Delta Patch `xdelta3` / `bsdiff`):**
   - Idea: publish a small binary delta patch (`v4.x_from_1975.xdelta`) from stock `V1.0.0.8(1975)` (`sha256=7aad4bb7...`) to `i29_pro.bin`, validated client-side via exact input/output SHA-256 checks.
   - **Historical rejection (2026-12-14 review):** `i29_pro.bin` re-packs the whole SquashFS (XZ, new block layout), so the compressed vendor files do not match the stock image byte-wise and the delta must carry them as literal data. Such a patch is therefore **not** "transformations only" and does not avoid redistributing vendor content. At the time, Channel A/B (users build locally from their own stock `.bin`) were the only planned distribution channels; the entire 4.9 distribution track was later discontinued.

*(Historical note: the T1–T8 checklist and Section 4 UART flash gate describe the discontinued 4.9 image. They do not authorize or request further work on that stack.)*

---

## 3. Historical engineering backlog (snapshot 2026-12-15; closed 2026-12-21)

| Task | State |
|---|---|
| T1 first-boot credential setup | **Discontinued** (was on hold; see historical design below) |
| T2 dirty-overlay reconciliation | Done (`99-i29-pro-init`), tested in a 19.07.10 container; remaining hardware check discontinued |
| T3 HTTPS certificate guard, `/` landing page | Done (`i29-https-guard`); remaining hardware check discontinued |
| T4 builder parity and fail-closed guards | Done; remaining hotplug `move` decision discontinued |
| T5 turnkey Docker builder | Done and smoke-tested in CI; GHCR publishing discontinued |
| T6 synthetic firmware tests | Done |
| T7 reproducible SquashFS | Done; delta patch discontinued with channel C |
| T8 migration path for Path A installs | **Discontinued** (was open; hardware work not done) |

### T1 (historical P0 design; discontinued 2026-12-21) — First-Boot Credential Setup (No Hardcoded Default Password)

> Historical decision from 2026-12-14: without UART access the image could not pass §4 and must not be flashed. The maintainer discontinued this 4.9 image track on 2026-12-21; the bootstrap design below is retained for history and is not to be implemented.

- **Current state:** [`build_pro_firmware.py`](https://github.com/morgeek/tenda-i29-OpenWRT/blob/legacy/tools/build_pro_firmware.py) generates a random 16-char password if `--root-pw` / `ROOT_PW` is omitted (which is unreadable if a batch image is flashed without console capture), and [`build-firmware.yml`](https://github.com/morgeek/tenda-i29-OpenWRT/blob/legacy/.github/workflows/build-firmware.yml) hard-fails unless repository secret `ROOT_PW` (`>= 12` chars) is set.
- **Required work:**
  1. Add an optional `--first-boot-setup` mode in `build_pro_firmware.py` (default when building distributable images without `--root-pw`):
     - Set a locked/disabled SSH password state until initialized (Dropbear `-s` / empty or un-loginable root hash, or disallow password login until first-boot wizard sets root password via `setRootPassword`).
     - Ensure `/pro/` authenticates or prompts a **First-Boot Password Setup** flow when `/etc/i29pro_initialized` is absent (requiring local LAN HTTP/HTTPS setup immediately on first boot, then writing MD5-crypt `/etc/shadow`, generating `i29pro_metrics.token`, creating `/etc/i29pro_initialized`, and launching normal `/pro/` login).
  2. Preserve `--root-pw` / `ROOT_PW` (`>= 12` chars) behavior for automated headless/personal builds.
  3. **Security check:** Ensure `/ubus` and `setRootPassword` cannot remain unauthenticated once initialized, and rate-limit or restrict unauthenticated bootstrap strictly to when `root` has no initialized password (`/etc/i29pro_unconfigured`).
  4. **Constraints inherited from the 2026-12-14 audit (PR #2) — the bootstrap design must keep them true:**
     - The rpcd plugin gates every admin method on a 2FA-verified session when 2FA is enabled (`TOTP_UNGATED` allowlist + `ubus_rpc_session` injected by uhttpd); a bootstrap endpoint must not open a path around that gate, and must be impossible once `/etc/i29pro_initialized` exists.
     - SSH and the bootstrap must only be reachable from `br-lan` (firewall block `i29_ssh_lan_only`), never from WAN or guest SSIDs.
     - Root hash: MD5-crypt with a **random** salt (`md5_crypt_pw`), password never in argv.
     - `build-firmware.yml` no longer publishes release assets; do not re-add publishing before T1 ships and Channel C/legal questions are settled.
  5. **Decision (maintainer, 2026-12-14): first-boot setup page** — option (a): a LAN-only (`br-lan`) one-time setup flow that exists only while `/etc/i29pro_unconfigured` is present; `--root-pw` / `ROOT_PW` builds stay supported and skip the bootstrap. Design (lead agent) must be approved in a PR before implementation; it must cover the first-boot race (first LAN client to reach the page wins), rate limiting, and removal of the endpoint once initialized.

### Historical hardware checks left by T2 and T3 (discontinued 2026-12-21)
- An upgrade without wipe over a real stock overlay: stock `httpd` writes `kernel` + `rootfs`, never `0xdeadc0de`, so stale `/overlay` files survive ([`VERIFIED_FACTS.md`](../../VERIFIED_FACTS.md) §3). `99-i29-pro-init` restores the Pro `uhttpd`/`rpcd`/`luci`/`rc.local` files, keeps backups in `/etc/i29pro_premigration/`, and never touches `network`, `wireless` or `shadow`.
- The stock `/rom` `px5g` generates an ECDSA P-256 certificate at first boot (the guard falls back to RSA, then disables the redirect).
- `S19dropbear` creates its Ed25519 host key on an empty `/overlay`.

### T4 — hotplug `move` (historical; discontinued 2026-12-21)
`/etc/hotplug.d/net/99-i29-rps` only reacts to `ACTION=add`, in both `tools/harden_pro.sh` and `tools/build_pro_firmware.py`. Check on the device whether netifd emits `move` for the `wlan*.1` renames; if so, update **both** generators identically and add a test.

### T5 — publish the builder image (historical; discontinued 2026-12-21)
**Not done as of 2026-12-18.** The proposed `.github/workflows/publish-builder.yml` is not to be added for the discontinued 4.9 image.

### T8 (`P2`) — Safe Migration Path for Existing Path A `/overlay` Installs
- Document and verify the upgrade flow for routers already running Path A (`deploy_pro_stack.sh` on top of unlocked `/overlay`):
  1. Export `/pro/` `.tar.gz` config backup (`createBackup`).
  2. Flash `i29_pro.bin` safely (either `kernel`+`rootfs` via validated script preserving `mtd1/2/3/4`, followed by `firstboot -y && reboot` to reclaim the full `~3.46 MiB` `/overlay` rather than keeping redundant packages in `mtd7`).
  3. Restore `.tar.gz` config (`restoreBackup`) and re-verify `i29prod` + TX limits + SSH key login.

---

## 4. Mandatory Hardware Flash & Factory-Reset Acceptance Protocol

> [!CAUTION]
> **DO NOT** run this section on a live router until a **3.3 V USB-TTL UART cable** is connected and tested at the U-Boot prompt!

### Pre-Flash Safety Checklist
1. Attach 3.3 V USB-TTL adapter (`ttyLTQ0`, `115200 8N1`, TX/RX/GND only — leave VCC disconnected) to the 4 pads of `J1` ([pinout](UART_AND_PORTS_2026-12-16.md#1-serial-port-j1)).
2. Power on router and verify U-Boot console + `bootdelay=5` interruption + wired TFTP reachability (`ipaddr=192.168.2.1`, `serverip=192.168.2.2`, `kernel`/`rootfs` split ready from stock `1975` `.bin`).
3. Verify full `16 MiB` `mtd0` backup (`mtd1`–`mtd8` hashes archived off-device).

### Test Run 1: Clean Flash from Stock `V1.0.0.8(1975)` Web UI
1. Flash `i29_pro.bin` built from official `V1.0.0.8(1975)` via stock Tenda HTTP upgrade over **wired Ethernet (`eth1`)**.
2. Watch full serial boot log on `ttyLTQ0` (verify `mtdsplit_parse_squashfs`, JFFS2 mount on `mtdblock7`, `99-i29-pro-init`, `S09i29-rollback`, `S12rpcd`, `S19dropbear`, `S50uhttpd`, `S60i29prod`, and both Wi-Fi radios bringing up `wlan0.1` + `wlan2.1`).
3. Confirm:
   - `https://<ROUTER_IP>/` lands cleanly on `/pro/` (TLS 1.3 working, no browser or LuCI `/ubus` errors).
   - Classic LuCI at `https://<ROUTER_IP>/cgi-bin/luci/` renders with Material theme.
   - SSH (`dropbear 2026.95`, `ssh-ed25519` + PQ KEX) logs in cleanly.
   - `i29prod` (`VmRSS <= 1.5 MiB`, `nl80211_zero_fork = 1`, 3 thermal sensors, CPUfreq `balanced` `600–800 MHz`, `ppa` `lan_enabled`/`wan_enabled` = `true`).
   - `iw dev wlan0.1 info` (`20.00 dBm`) and `iw dev wlan2.1 info` (`23.00 dBm`).
   - `steerd` running (`msgd` + `msgagent` alive), `ucloud*`/`httpd`/`iw_scan.sh`/`schedulereboot` absent.
   - `df -k /overlay` shows **`>= 3,200 KiB` (`~3.1–3.5 MiB`)** free space.

### Test Run 2: Permanence Across Full Factory Reset
1. Execute `firstboot -y && reboot` (and verify physical Reset button `>= 8 s` hold too).
2. Re-verify every item in Test Run 1 after cold boot from wiped `/overlay`:
   - Dropbear SSH recovers with regenerated host key (or first-boot flow works cleanly).
   - `/pro/` and HTTPS recover automatically with zero bricking and zero manual `/overlay` reinstall needed.
   - Only after **Test Run 1 AND Test Run 2** pass on real `i29 V1.0` hardware may [`README.md`](../../README.md) and [`ROADMAP.md`](ROADMAP.md) remove the *"not yet flash-tested"* caveat.

---

## 5. Verification Commands for Working Agents

Run all of these before opening a PR or tagging a firmware release:

```sh
# 1. C daemon + ACME unit tests (ASan + UBSan)
cc -Wall -Wextra -Werror -Wno-unused-function -O1 -g -fsanitize=address,undefined \
  -DI29PROD_UNIT_TEST -Isrc/i29prod/test_stubs src/i29prod/test_i29prod.c -o /tmp/test_i29prod && /tmp/test_i29prod
cc -std=gnu99 -Wall -Wextra -Werror -Wno-unused-function -O1 -g -fsanitize=address,undefined \
  -DI29ACME_UNIT_TEST src/acme/test_i29acme.c -o /tmp/test_i29acme && /tmp/test_i29acme

# 2. RPCD Lua unit tests & static checks
luac5.1 -p luci-app-i29-pro/usr/libexec/rpcd/i29pro
lua5.1 tests/test_rpcd.lua
luacheck --globals arg --ignore 211 212 213 542 --std lua51 --no-max-line-length --no-unused-args --no-redefined luci-app-i29-pro/usr/libexec/rpcd/i29pro

# 2b. Integration tests driving the real rpcd plugin & installer (Docker)
sh tests/integration/run_in_docker.sh --with-guard

# 3. Synthetic firmware rebuild verification (Linux w/ squashfs-tools + esbuild)
python3 tests/test_firmware_build.py

# 4. Firmware image verification against locally generated i29_pro.bin (NEVER commit .bin!)
python3 tools/verify_core.py /path/outside/repo/i29_pro.bin

# 5. Web console minification, i18n/RPC parity & Playwright Desktop + Mobile E2E
python3 tools/minify_pro.py --use-esbuild luci-app-i29-pro/www/pro /tmp/pro_min
node tests/e2e_demo.mjs   # requires SITE_DIR assembled + Playwright Chromium
```
