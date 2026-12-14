# Turnkey Firmware Distribution & Agent Handoff Specification (`i29_pro.bin`)

Actionable engineering specification for an AI agent or contributor to take [`tools/build_pro_firmware.py`](../tools/build_pro_firmware.py), [`Dockerfile`](../Dockerfile), [`.github/workflows/build-firmware.yml`](../.github/workflows/build-firmware.yml), and hardware acceptance testing from *"CI synthetic build only"* to **turnkey, end-to-end distributable, flash-tested firmware** for **Tenda i29 Hardware Revision `V1.0` ONLY**.

> [!IMPORTANT]
> Read [`AGENTS.md`](../AGENTS.md) and [`VERIFIED_FACTS.md`](../VERIFIED_FACTS.md) before touching any firmware build code. Never write `.bin` or `.cfg` files into Git, never touch U-Boot (`mtd1`, `mtd2`, `mtd3`) or `calibration` (`mtd4`), and do not mark `i29_pro.bin` production-ready without **3.3 V UART serial recovery ready**.

---

## 1. Non-Negotiable Hardware, Binary & Legal Constraints

| Constraint | Exact Requirement | Reference / Verification |
|---|---|---|
| **Hardware Revision** | Tenda i29 **Hardware Version `V1.0` ONLY** (`xrx500` GRX350, `128 MiB` RAM, `16 MiB` SPI NOR) | [`VERIFIED_FACTS.md`](../VERIFIED_FACTS.md#L1-L20) |
| **Stock Upgrade Baseline** | `US_i29V1.0in_V1.0.0.8(1975)` (`10,962,746` B, `sha256`: `7aad4bb7e8063c18d1b7d1b5e08c1af9852e9842f0702e8a02e0e24cd8df88ba`) | [`FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md`](FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md) |
| **CPU ABI & Zero MIPS16** | Big-endian `mips_mips32`, `musl` soft-float (`/lib/ld-musl-mips-sf.so.1`), `(e_flags & 0x04000000) == 0` on every ELF (`0x50001005` / `0x70001005`, never `mips_24kc` `0x74001005`) | [`ci.yml`](../.github/workflows/ci.yml#L148-L171) |
| **Root Password Hash** | Target `musl` `crypt()` supports DES and `$1$` (MD5-crypt) ONLY — **never** `$5$` / `$6$` in `/etc/shadow` | [`VERIFIED_FACTS.md`](../VERIFIED_FACTS.md#L65) |
| **Kernel `0x40..0x200040`** | Factory `4.9.206` kernel block (`2,097,152` B) MUST remain **byte-for-byte identical** (`mtlk.ko` & `ppa_api.ko` ABI) | [`build_pro_firmware.py`](../tools/build_pro_firmware.py#L592-L601) |
| **SquashFS & Overlay Budget** | SquashFS v4.0 `-comp xz -b 262144` inside `12 MiB` `rootfs` (`ROOTFS_PART_SIZE = 12 MiB`), keeping **`>= 2 MiB` (`MIN_OVERLAY_MARGIN`)** free for JFFS2 `/overlay` | [`build_pro_firmware.py`](../tools/build_pro_firmware.py#L40-L41) |
| **Tenda Wrapper Header** | `0x40` header (`magic=0x27051956`, `sig@0x20=0200000001064010`, reflected CRC32 poly **`0xebb480e0`** at `@0x18` `dcrc` and `@0x04` `hcrc`, `@0x28 == total_size`) | [`verify_core.py`](../tools/verify_core.py) |
| **Critical `/rom` Invariants** | Preserve all 14 `REQUIRED_INVARIANTS` + `dnsmasq` user (`mtlk.ko`, `ppa_api.ko`, `read_img`, `libsafec-3.3.so.3`, `limitTemperature.sh`, `ap_watchdog.sh`, `steerd`, `msgd`, `msgagent`, `switch_cli`, `ubusd`, `hostapd`, `13_fix_group_user`, `passwd`) | [`build_pro_firmware.py`](../tools/build_pro_firmware.py#L83-L100) |
| **Clean Repository Rule** | **ZERO** proprietary `.bin`, `.cfg`, MTD dumps, keys, or personal data in Git (`ci.yml` fails on any `*.bin`/`*.cfg`) | [`AGENTS.md`](../AGENTS.md#L5-L10) |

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
   - Users fork the repository and dispatch [`.github/workflows/build-firmware.yml`](../.github/workflows/build-firmware.yml) supplying `firmware_url` + `sha256` (or a private draft release asset) to download `i29_pro.bin` + `i29_pro.bin.sha256` as an artifact.
3. **Channel C (ON HOLD — Deterministic Binary Delta Patch `xdelta3` / `bsdiff`):**
   - Idea: publish a small binary delta patch (`v4.x_from_1975.xdelta`) from stock `V1.0.0.8(1975)` (`sha256=7aad4bb7...`) to `i29_pro.bin`, validated client-side via exact input/output SHA-256 checks.
   - **On hold (2026-12-14 review):** `i29_pro.bin` re-packs the whole SquashFS (XZ, new block layout), so the compressed vendor files do not match the stock image byte-wise and the delta must carry them as literal data. Such a patch is therefore **not** "transformations only" and does not avoid redistributing vendor content. Channel A/B (users build locally from their own stock `.bin`) remain the only distribution channels until this is re-assessed.

*(Note: Even if a user chooses to share pre-built `i29_pro.bin` privately among owned hardware, **all technical tasks T1–T8 and the Section 4 UART flash gate below remain mandatory** before distributing any image.)*

---

## 3. Prioritized Engineering Backlog (Tasks for Next Agent)

### T1 (`P0`, ON HOLD since 2026-12-14) — First-Boot Credential Setup (No Hardcoded Default Password)

> On hold by maintainer decision: without UART access the image cannot pass §4 and must not be flashed, so a bootstrap flow would only add untested, unauthenticated surface. Keep `--root-pw` / `ROOT_PW` builds. Resume when a hardware acceptance path exists.

- **Current state:** [`build_pro_firmware.py`](../tools/build_pro_firmware.py#L613-L630) generates a random 16-char password if `--root-pw` / `ROOT_PW` is omitted (which is unreadable if a batch image is flashed without console capture), and [`build-firmware.yml`](../.github/workflows/build-firmware.yml#L126-L129) hard-fails unless repository secret `ROOT_PW` (`>= 12` chars) is set.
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

### T2 (`P0`) — Dirty-Overlay Reconciliation (`/etc/uci-defaults/99-i29-pro-init`)
- **Critical finding from disassembly ([`VERIFIED_FACTS.md`](../VERIFIED_FACTS.md#L38)):**
  - Stock `httpd` `flash_upgradefw_ap` writes `kernel` + `rootfs` and **does NOT write `0xdeadc0de`** or erase tail JFFS2 blocks (`mtd7`).
  - Therefore, flashing `i29_pro.bin` over an already-configured router without factory reset leaves stale `/overlay/upper/etc/{shadow,config/uhttpd,config/rpcd,config/luci,rc.local,crontabs/root}` shadowing the clean `/rom` defaults!
- **Required work:**
  1. Create `luci-app-i29-pro/etc/uci-defaults/99-i29-pro-init` (runs once on `/overlay` whenever `/rom` differs, and automatically deletes itself from `/overlay` upon exit `0`).
  2. On first boot of a `i29_pro.bin` image, safely reconcile stale stock overlay artifacts while preserving user Wi-Fi SSIDs/keys/LAN IP (`network`, `wireless`) when coming from stock `V1.0.0.8(1975)`:
     - Ensure `uhttpd.main.ubus_prefix='/ubus'`, `ubus_socket='/var/run/ubus/ubus.sock'`, `key_type='ec'`, `ec_curve='P-256'`, `redirect_https='1'`.
     - Ensure `rpcd.@rpcd[0].socket='/var/run/ubus/ubus.sock'`.
     - Strip vendor cron traps (`iw_scan.sh`, `schedulereboot`, `check_ucloud_process.sh`, `check_openlldp_process.sh`, `check_wifi_cfg_process.sh`) from `/etc/crontabs/root` and install `*/5 * * * * /usr/sbin/i29-health-guard.sh`.
     - Ensure `/etc/i29pro_metrics.token` (`0600`) and `/etc/config/firewall` `guest` zone lockdown exist.
     - Preserve stock `etc/shadow` ONLY if explicitly keeping user password, OR document clearly that upgrading via web UI without factory reset requires resetting `/overlay` (`firstboot -y && reboot`) unless reconciled cleanly.
  3. Test both **upgrade without wipe** and **clean factory-reset boot (`firstboot -y && reboot`)** in Section 4.

- **Status (2026-12-14): implemented** in `luci-app-i29-pro/etc/uci-defaults/99-i29-pro-init` (no-op unless `/rom` carries the Pro stack; restores `uhttpd`/`rpcd`/`luci`/`rc.local` when the overlay copy lacks the Pro markers, managed firewall block, cron traps, guest zone, metrics token; backups in `/etc/i29pro_premigration/`; never touches `network`, `wireless`, `shadow`). Verified on an OpenWrt 19.07.10 userland container (`tests/integration/firstboot_it.sh`); **not verified on i29 hardware** (real stock overlay contents).

### T3 (`P0`) — First-Boot HTTPS Cert Generation, `/` Landing Redirect & Dropbear Host Keys
- **Current state:** `build_pro_firmware.py` sets `redirect_https=1`, `key_type ec`, `ec_curve P-256` in `/etc/config/uhttpd` and enables `S50uhttpd` and `S19dropbear`.
- **Risk if unverified on empty `/overlay`:**
  - Stock `/rom` `px5g` (`mbedtls 2.16.3`) and `/etc/init.d/uhttpd` MUST successfully generate `/etc/uhttpd.crt` + `/etc/uhttpd.key` (ECDSA P-256) on first boot; if `uhttpd` fails to start HTTPS while `redirect_https=1`, `:443` refuses connections and `:80` redirects to `:443`, causing an immediate web UI lockout!
  - Stock `/www/index.html` is deleted when `www/web` is purged, so `https://<ROUTER_IP>/` may return `404` or LuCI instead of landing cleanly on `/pro/`.
- **Required work:**
  1. Verify on real hardware (and inspect stock `/etc/init.d/uhttpd` + `/etc/config/uhttpd` inside `ORIG.bin`) that `px5g` supports `ec` + `P-256` cleanly on boot; add fallback to RSA 2048 inside `99-i29-pro-init` if EC keygen fails.
  2. Add a minimal CSP-clean `/www/index.html` meta-refresh / link page redirecting `/` to `/pro/` (with direct fallback link to `/cgi-bin/luci/`).
  3. Verify `S19dropbear` (`dropbear 2026.95` from `src/dropbear/etc/init.d/dropbear`) creates `/etc/dropbear/dropbear_ed25519_host_key` automatically on an empty `/overlay` without crashing on boot.
- **Status (2026-12-14):** items 1 (fallback) and 2 **implemented** — `etc/init.d/i29-https-guard` (S96): if the certificate files or a `:443` listener are missing it retries once with RSA, then disables `redirect_https` (uhttpd otherwise keeps `-q` without any HTTPS listener → lockout); script-free `/www/index.html` landing to `/pro/`. Verified in the OpenWrt 19.07.10 container; the px5g EC behaviour and item 3 still need hardware.

### T4 (`P1`) — `tools/build_pro_firmware.py` Parity & Fail-Closed Guards
- **Required fixes in [`tools/build_pro_firmware.py`](../tools/build_pro_firmware.py):**
  1. `/etc/hotplug.d/net/99-i29-rps`: both `tools/harden_pro.sh` and `tools/build_pro_firmware.py` only react to `ACTION=add` (the earlier claim that live scripts also handle `move` was wrong). Decide on the platform whether netifd emits `move` for `wlan*.1` renames; if so, update **both** generators identically and add a test.
  2. Ensure `etc/config/firewall` (when present in SquashFS) includes `/etc/firewall.user` (`i29_ratelimit`) and closes wide-open `guest` zone defaults before enabling Guest/IoT Wi-Fi.
  3. Fail closed if `i29prod` binary is missing during `--build` unless an explicit `--without-i29prod` flag is passed (prevents silently shipping an image without the native C daemon).
  4. Verify `collect_repo_payload()` never embeds `._*` AppleDouble files or `.map` files into `/www/pro/` (`sw.js` `CACHE = 'i29pro-v4.2.2'`).

### T5 (`P1`) — Turnkey `Dockerfile` + GHCR Builder Image & User Wrapper
- **Current state:** [`Dockerfile`](../Dockerfile) uses `debian:bookworm-slim` without `nodejs`/`esbuild`, without `file`/`binutils`, and without building or bundling the MIPS32-BE `i29prod` binary.
- **Required work:**
  1. Convert [`Dockerfile`](../Dockerfile) into a reproducible multi-stage build:
     - Stage 1 (builder): download & SHA-256 verify the pinned OpenWrt `19.07.1` `malta/be` SDK + `libubox` + `ubus`, cross-compile `src/i29prod` (`-EB -march=mips32 -mno-mips16 -msoft-float`), and assert zero MIPS16 + `DT_NEEDED`.
     - Stage 2 (runtime): `debian:bookworm-slim` with `python3`, `squashfs-tools`, `openssl`, `nodejs`, `esbuild`, prebuilt `/opt/i29/bin/i29prod`, and the repo payload + entrypoint `python3 /work/tools/build_pro_firmware.py` so users run **one command** (`--build /data/ORIG.bin /data/i29_pro.bin`).
  2. Add `.github/workflows/publish-builder.yml` (push on release tags / manual dispatch) to build & push `ghcr.io/morgeek/tenda-i29-builder:<tag>` + `latest`.
  3. GitHub Actions Node 24 migration is tracked as roadmap milestone **M2** (lead-only): the workflows pin `checkout` v7.0.1, `cache` v6.1.0, `setup-python` v7.1.0, `upload-artifact` v7.0.2, `deploy-pages` v5.0.1, and `upload-pages-artifact` v5.0.0 by full SHA. M2 still requires all eight workflows to pass on GitHub Actions.

### T6 (`P1`) — Expand Synthetic Firmware CI Tests (`tests/test_firmware_build.py`)
- Update [`tests/test_firmware_build.py`](../tests/test_firmware_build.py) to also verify:
  1. `--i29prod-bin` mode with a minimal synthetic ELF32-BE non-MIPS16 stub binary → `usr/sbin/i29prod` (`0755`) and `etc/rc.d/S60i29prod` exist in SquashFS.
  2. `usr/sbin/dnsmasq` (`2.90`), `usr/bin/iperf3` (`3.17.1`), `www/pro/sw.js` (`i29pro-v4.2.2`), `etc/rc.d/S09i29-rollback`, `etc/sysctl.d/99-i29-pro.conf`, `etc/firewall.user` (`i29_ratelimit`), `etc/uci-defaults/99-i29-pro-init`, `etc/config/luci` (`Material`), stubbed `etc/sh/iw_scan.sh` (`exit 0`), cleaned `etc/crontabs/root`, and neutralized `lib/netifd/wireless/mac80211.sh` (with `sBfMode 4` still present).
  3. Zero `._*` AppleDouble files anywhere in extracted `out_rootfs`.

### T7 (`P2`) — Deterministic SquashFS & `xdelta3` Patch Tooling (Channel C)
- Pass deterministic flags to `mksquashfs` (`-all-root`, `-mkfs-time 1700000000`, `-all-time 1700000000` if supported by host `squashfs-tools` >= 4.5, otherwise normalize `mtime` on `rootfs` before packing + clamp `uImage` outer timestamp if needed).
- ~~Add `tools/make_patch.py` / `tools/apply_patch.py` (`xdelta3`)~~ — **on hold** with Channel C (see §2). Deterministic SquashFS stays useful on its own (reproducible builds, verifiable checksums).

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
1. Attach 3.3 V USB-TTL adapter (`ttyLTQ0`, `115200 8N1`, TX/RX/GND only — leave VCC disconnected) to candidate header `J4` ([`i29-pcb-photos/6_i29_candidate_header_J4.jpg`](../i29-pcb-photos/6_i29_candidate_header_J4.jpg)).
2. Power on router and verify U-Boot console + `bootdelay=5` interruption + wired TFTP reachability (`ipaddr=192.168.1.1`, `serverip=192.168.1.66`, `kernel`/`rootfs` split ready from stock `1975` `.bin`).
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
1. Execute `firstboot -y && reboot` (and verify physical Reset button `>= 5 s` hold too).
2. Re-verify every item in Test Run 1 after cold boot from wiped `/overlay`:
   - Dropbear SSH recovers with regenerated host key (or first-boot flow works cleanly).
   - `/pro/` and HTTPS recover automatically with zero bricking and zero manual `/overlay` reinstall needed.
   - Only after **Test Run 1 AND Test Run 2** pass on real `i29 V1.0` hardware may [`README.md`](../README.md) and [`ROADMAP.md`](ROADMAP.md) remove the *"not yet flash-tested"* caveat.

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
