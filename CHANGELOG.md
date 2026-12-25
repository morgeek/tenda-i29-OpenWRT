# Changelog

## Unreleased: Linux 6.12 on the i29 (test version, on `main` since 2026-12-23)

Direction (maintainer, 2026-12-21): all development and validation tasks for Linux 4.9 are stopped; its files are kept on the branch `legacy` for existing Tenda 4.9 installations. New work targets Linux 6.12 ([plan](docs/PLAN.md), results in [`docs/STATUS.md`](docs/STATUS.md)). The v4.3.0 4.9 work was not released and is discontinued. Documentation and fixes since 2026-12-19:
- Linux `6.12.112` / OpenWrt `25.12.6` booted from RAM, then installed in flash behind the boot guard on 2026-12-20; the serial console on `J1` works, and the rescue system and guard fallback were proven on the board (`4d3797a`, `932ffd6`, `dfed3bd`, `b98a15c`).
- Wi-Fi 6 plan A (`wave600_wifi` with the `gen6b` patches) live on both bands, with fixes to the RX path, DCDP replay, recovery and 802.1X reauth (`530c886`, `e82fd24`, `b9042a0`).
- Parity gaps closed in the 6.12 image: firmware upload, minified `/pro/`, `iperf3`, QoS (`1c9a0b7`; `i29-acme` deferred until its mbedtls 3.6 port); firmware flash from `/pro/`, port-forward delete, reboot hang and WPA3 beacon protection fixed in code (`d60fe62`).
- **2026-12-22, on the i29** (CI images `349a500`, then `c234dd0`, installed unchanged with `sysupgrade` through the guard): broadcast and multicast reach Wi-Fi clients (`0012`), receive buffers returned by the hardware (`0013`, phone upload on 5 GHz: 15.8 Mb/s before, 182.0 on `349a500`, 289.2 on `c234dd0`, one test each), `reboot` after a firmware recovery and WPA3 beacon protection (`d60fe62`), network load spread over the cores (PR 77). Patches `0010` and `0011` are in the same image.
- Firmware asserts 244/2/34, 2302/0/71 and 137/5/33: one cause read in the firmware (missing hidden master VAP). Fix `0019` with `0020`, on the i29 since 2026-12-22 (no assert in 12 h 44); `0015` withdrawn. Wi-Fi parity scope and acceptance are tracked in [`docs/reference/WIFI_6.12_PARITY.md`](docs/reference/WIFI_6.12_PARITY.md).
- **2026-12-23, image 13 (`5c81b79`) on the i29.** Wired traffic at 393 to 417 Mb/s between the two sockets, the temperature of the Wi-Fi chip, 17 security updates of OpenWrt 25.12.7. That evening the network stopped while Linux ran on, after 11 h 24 with `short_path` 3, a faster path that is off by default ([D14](docs/reference/NETWORK_STOP_2026-12-23.md)).
- **Also in image 13 (T126, T127).** `/pro/` opens over HTTPS: each browser asks once about the certificate, and a tool that reads `/cgi-bin/metrics` needs `https://` ([how to go back](docs/guides/HOME_ASSISTANT.md)). After five wrong passwords, an address gets one try per minute ([details](research/kernel-6.12/uhttpd/README.md)). A damaged 2FA key no longer switches 2FA off. A factory reset erases the settings from the flash itself, and their copy outside `/overlay`: until now both could still be read there afterwards. SSH accepts Ed25519 and ECDSA keys, no longer RSA only. The images no longer hold the Wi-Fi firmware of the AX50.
- **2026-12-24, image 14 (`eaf5e5e`) on the i29 (T132 to T159).** The first hour is clean and the cables keep their speed without pause frames ([hardware log §40](docs/reference/HW_FINDINGS_2026-12-20.md)). Most of what follows was tested on a PC only:
  - `/pro/`: a root password is asked before anything else; one change is saved at a time, and the page says what was not saved; a country or a channel that can stop the Wi-Fi firmware is refused; two-step sign-in says when the clock is not set.
  - `/pro/`: the Wi-Fi passwords per device are shown again after an upgrade; until now the next one added removed all the others. A network mask that cannot work is refused, `traceroute` always gives its answer, and a backup too large to be restored is refused before it is sent.
  - Home Assistant: the values go on after a restart of `ubusd`.
  - Wi-Fi: guests of one band no longer see those of the other; the schedule finds the right state again after a power cut or a full storage; statistics of the firmware and the real signal of a client (`0022`, `0029`, `0030`).
  - Upgrade: the Wi-Fi files of the i29 are kept, and an image that would leave it without Wi-Fi is refused. The system that runs decides: this holds for the upgrades that start from image 14.
  - Protection: Wi-Fi off at 120 °C, restart at 125 °C, restart when a processor is stuck, and a guard that sees a network stop like D14, keeps the readings and restarts the i29. No more pause frames on the cables, as on Tenda's system.
  - Rescue system, new installations only (an upgrade does not replace it): `dropbear` 2026.95 and OpenWrt's corrections of BusyBox. `i29-flash` refuses a firmware of Tenda and the complete image of the first installation, which would have erased the main system for nothing.
- **For the next image, tested on a PC only (T147, T153).**
  - Wi-Fi, two settings that are off until they are tried on the i29: ARP, mDNS and the like reach every client when there are many (`dc_mcast_fair`), and a device that floods the network can be limited (`dc_mcast_copies`).
- **Documents, 2026-12-25:** four pages say all that counts now (index, plan, state, next task); the others are in `docs/guides/`, `docs/reference/` and `docs/history/`.
- Documents, before: the 6.12 stability roadmap (`5a58658`, `ea9daa6`), dated documents moved to `docs/history/` (`6ef322e`), one direction and the claims checked (`bc071ef`).

## v4.3.0 - "audit hardening" (unreleased; discontinued by maintainer decision)
> The maintainer stopped all 4.9 development and validation on 2026-12-21. The post-audit stack passed CI/QEMU and a RAM trial, but was not installed in stock flash; no release or further hardware validation is planned.

Historical result of the 2026-12-14 full audit ([PR #2](https://github.com/morgeek/tenda-i29-OpenWRT/pull/2)). The intended post-upgrade check was `tools/verify_on_device.sh`; it was not run on stock flash, and the maintainer has discontinued this 4.9 release.

### Findings 2026-12-16 (read-only live tests, [report](docs/history/LIVE_READONLY_2026-12-16.md))
- The i29 has **128 MiB of DRAM** (address aliasing above `0x27FFFFFF`): `mem=128M@512M` is all of it, `mem=224M` is ruled out.
- 137 stock command outputs kept as test fixtures in `tests/fixtures/stock-2026-12-16/`.
- Base Wi-Fi interfaces `wlan0`/`wlan2` are configured open, but a client cannot join them: the vendor driver drops its frames (dummy master VAP).
- `deploy_pro_stack.sh --check` counts the room given back by the optional packages that the upgrade removes first. Without it, the check refused an upgrade that fits: the rehearsal below needed 76 KiB, 830 were announced.
- The hardware session T15 was rehearsed on a virtual router with a 3 MiB JFFS2 `/overlay`, real reboots and the way back (`tests/vm/router_t15_rehearsal.py`).
- `/pro/` shows the real 802.11r and 802.11k state, read from hostapd. It showed "802.11r: ON" from a `steerd` setting that has no effect.

### New in `/pro/`
- **Automatic backup to a NAS** ([doc](docs/guides/NAS_BACKUP.md)): the NAS fetches the settings over SSH with a key that can only run `/usr/libexec/i29-cfgexport` (forced command + `restrict`), encrypts them for a certificate whose private key stays on the PC, keeps a copy per change (30 by default). Turned on and off in `/pro/` (`setNasBackup`). About 2 KiB of flash, no new package, nothing written to flash by a backup. Tested off the router only.
- **RJ45 cable link card** on the overview: link state and speed of LAN0/PoE (`eth1`) and LAN1 (`eth0_4`), with a warning below 1 Gb/s and an alert when no cable is detected. It reads the port data the API already returned. Deployed on the maintainer's i29 on 2026-12-16.
- **`i29prod` 2.8.0 also runs on Linux 6.12** (research image). On the stock system its answers are unchanged, with one fix: an nl80211 station list that the kernel ended with an error was taken for an empty one; `iw` is now tried instead.
- **Cable drop counter per socket** (`i29prod` 2.7.0): the RJ45 card counts how many times LAN0/PoE and LAN1 lost their cable link since `i29prod` started, with the time of the last drop, and turns orange when the last drop is less than 24 h old. Each drop and return also shows in the live activity feed (`link_down`/`link_up`) and in Prometheus (`i29_switch_port_link_down_total`). The link is read every 2.5 s while `/pro/` is open, every 10 s otherwise (switch `ioctl`, no fork): a shorter drop can be missed. The count starts again at 0 when `i29prod` restarts or the router reboots.
- **The sockets carry the names printed on the case:** LAN0/PoE and LAN1 instead of `eth1` and `eth0_4`, in all four languages. The Linux names stay next to them in the port list and the VLAN form. The CSV export keeps its `eth1_mbps` column.

### LEDs
- **The white and blue LEDs now say what is wrong, one at a time** (they share one spot in the middle of the case). `i29-health-guard.sh --led` runs every minute from cron:
  - white solid: all good;
  - white blinking: no internet, after two failed checks in a row;
  - blue solid: internet works, but no socket has a 1 Gb/s link;
  - blue blinking: health alert.
- Before, the white LED blinked from every boot until the 07:00 schedule. LEDs switched off by the night schedule, the button or `/pro/` stay off, except for a health alert.
- **"Find Me" button** in `/pro/`: both LEDs blink fast for one minute, even at night, then the rules above apply again.
- The button on the case switches both LEDs off or on, and `/pro/` says in words what the lit LED means.

### Security fixes
- `harden_pro.sh` sets `/etc/shadow` and `/etc/shadow-` to `0600`. Tenda ships them as `0775`, so every local account could read the root password hash.
- **2FA enforced server-side.** The `/pro/` TOTP second factor was only a browser gate; now every admin `i29pro` method refuses `/ubus` sessions that did not pass `manageTotp verify` (5-failure / 5-min lockout, single-use codes, secret rotation requires the current code). Scope: `/pro/` admin RPCs — LuCI classic, generic ubus objects (`uci`, `file`) and SSH are *not* covered.
- **Root shell injection in `restoreBackup`** via crafted archive member names (e.g. `etc/config/a';cmd;'/f`) fixed; decompression bombs refused (2 MiB / 512 entries).
- Secrets never world-readable (TOTP, tokens, PSKs, ACME keys, `uhttpd.key.bak`, backups).
- `scanRf` / `pollFleetPeers` require the write ACL; ACME webhook URL and bearer tokens redacted from API output and process listings.
- **Multi-AP fleet: peers are identified by their public key.** Polling and the 802.11k import used `--no-check-certificate` with the token on the command line: anyone on the LAN able to intercept the connection could collect the peers' tokens. The key is now checked before the token is sent, and the token no longer appears in the process list.
- Firmware builder: random MD5-crypt salt (the old salt leaked 32 bits of the password hash); release publishing of vendor-derived images removed.
- SSH **and** web UI (80/443) accepted only from `br-lan` (managed firewall block of `harden_pro.sh` / `i29_pro.bin`).
- `i29acme`: HTTPS-only libcurl, key/cert pair verified before install, crash-safe install with `.bak`, `flock()` single-instance lock (no PID-reuse race), no silent account-key replacement.
- 2FA lockout is per session (5 failures) with a global brute-force cap (20 / 5 min): one client can no longer lock the administrator out by itself; a client-supplied `ubus_rpc_session` is shown to be rejected by uhttpd (probe in `verify_on_device.sh`).
- Firmware builder: `.ipk` data extraction refuses members or symlinks that resolve outside the staged rootfs.
- Web UI: the password-only session waiting for its 2FA code is destroyed when the page is closed.
- CI supply chain: actions pinned by SHA (Node 24), esbuild pinned, all downloads checksum-verified.

- **Web stack modernized (M6):** uhttpd, rpcd and their plugins, cgi-io, uclient-fetch, libustream-ssl and the LuCI C modules are rebuilt from OpenWrt 25.12 sources.
  - They run on json-c 0.18 and libubox/libubus/libuci of 2025-2026. Before, they ran on the stock 2020 libubox and json-c 0.12.1, which has CVE-2020-12762, and both parse what `/ubus` receives.
  - The new libraries have versioned SONAMEs and install next to the frozen `/rom` copies. No stock file is shadowed, and no process loads two copies of a library.
  - Init scripts and configs are unchanged.
  - Verified in CI/QEMU and an A/B test on the factory rootfs with the stock `ubusd`. No stock-flash result exists; further 4.9 work was discontinued.
  - On an upgraded router, the old `libiwinfo.so`/`libubus.so.20210603` stay: `libubus.so.20210603` is still used by `i29prod`.
- **`ca-bundle` 20261203:** current Mozilla roots replace the stock 2019 bundle. It has not been installed on stock hardware; further 4.9 validation was discontinued.
- **Built in CI, not shipped yet:** `busybox` 1.37.0, `zlib` 1.3.2, `libnl` 3.12.0.
- **Optional packages (flash space):** `dnsmasq`, `iperf3`, `https-dns-proxy`, `libcares`, `libev` move to `packages/optional/`. Path A installs them only with `deploy_pro_stack.sh --with-optional` or `--router-mode`; an upgrade without it removes them (about 313 KiB). `startIperf3` and router mode say so when they are missing, and `/pro/` hides them. Maintainer decision 2026-12-16: this i29 stays an access point.
- **`overlay_guard.sh check` counts every package of the install**: extra `.ipk` files or directories (CI artifacts) can be passed after the repository and are listed with their size; the JFFS2 factor is 140 % of the gzip size (measured 1.37 on the i29), up from 125 %. Before, the full M6 set would have been accepted although it does not fit.
- The former in-tree TLS port (`src/tls`, `build-tls.yml`, `libustream-mbedtls20150806`) is removed: the web stack builds `libustream-ssl` itself.

### Reliability fixes
- `i29-https-guard` (Path C) never deletes an existing certificate/key and follows the configured HTTPS port; a failed restore no longer leaves its staging directory behind.
- Config Guard snapshot is verified and atomic; a full `/overlay` refuses the change instead of storing a truncated "known-good" config; stale rollback watchers cannot fire early.
- `i29prod` 2.6.0: shell helpers bounded by a 4 s timeout (hung `iw` no longer freezes the daemon); ARP/DHCP sniffers re-bind after `network restart`, BPF attached before bind; fewer NDR false positives; rDNS gate on monotonic time; no duplicate stations.
- `i29acme` 1.1.1 (1.1.2 adds the fleet client and the key pin): SAN-based renewal check (CN-less certificates were re-issued every run), Cloudflare TXT cleanup, deSEC sub-zones **and apex domains**, CN > 64 chars, up to 32 SANs, top-level JSON `status`, new `i29acme version` command.
- `harden_pro.sh` no longer fails (leaving SSH/web open to the WAN side) when a firewall reload runs at the same time: the rules are re-applied until they are verifiably in place.
- Installer no longer aborts when `/etc/crontabs/root` is missing, and never replaces a real `/var/run/ubus.sock` with the compat symlink.
- Installer: re-running `deploy_pro_stack.sh` keeps changed conffiles (`--keep-conf`, defaults saved as `*-opkg`).
- **Safer upgrades.** Files are replaced one by one in a single step, and identical files are not written, so a power cut or a full flash leaves the previous version instead of half a file. `deploy_pro_stack.sh` first checks the packages and the free space (`--check` does only that), refuses to upgrade an existing install until a full `/overlay` backup is saved on the PC (`--backup-saved <sha256>`), and checks at the end that SSH and the web UI answer. `tools/overlay_guard.sh restore` puts the previous state back.
- An upgrade without `--port80` no longer moves the web UI back to port 8080.
- Web UI: device-mode form no longer reset by polling, non-stacking polls with timeouts, network-first service worker, CSV export fixes.
- Reset button `guest_wifi` short press debounced (10 s).

### New
- Flash layout verified on a live i29 (`docs/reference/FLASH_LAYOUT_AND_UBOOT_NOTES.md`): `rootfs_data` is fixed at `0xD00000` by the stock kernel; the firmware builders now refuse a SquashFS above the 10 MiB ceiling.
- U-Boot recovery analysis (`docs/guides/UBOOT_RECOVERY_G2.md`): a raw-Ethernet `TENDA_UPGRADE` listener runs at every boot (no live handshake yet).
- Kernel research: a first-party module builds reproducibly and loads on the stock kernel (`src/kmod/i29_hello`); a Linux 6.12 image for the i29 builds in CI (never booted).
- `/pro/` UI: clearer hierarchy, Wi-Fi/Security sub-tabs, chart scaling fix, plain-language labels (service worker cache `i29pro-v4.2.3`).
- `tools/verify_on_device.sh` — on-router validation report.
- `i29_pro.bin` (Path C, still **never flashed**): first-boot overlay reconciliation (`99-i29-pro-init`), HTTPS lockout guard (`i29-https-guard`), `/` landing to `/pro/`, fail-closed without `i29prod`, reproducible SquashFS, turnkey multi-stage `Dockerfile`.
- **Virtual router** (`tests/vm/`): the whole Path A stack (deploy + harden + `verify_on_device.sh`, restore round trip, sniffer re-bind after `network restart`) runs on OpenWrt 19.07.1 malta-be under QEMU MIPS32 BE in CI.
- Tests: integration suite in throwaway containers (real rpcd plugin, real OpenWrt 19.07 uhttpd + rpcd for the 2FA gate, first-boot scripts, installer), libFuzzer harnesses, Docker builder smoke test — all in CI.
- License: GPL-2.0-only for this repository's own code.

### Upgrade notes (Path A / Path B routers)
1. Get the new binaries: `packages/*.ipk` and `packages/luci/*.ipk` (including `i29acme` 1.1.2 and the new web stack) are in the repository; `i29prod` 2.6.0 is **not** committed — take it from the `Build i29prod (MIPS32 BE)` workflow artifact, or from the builder image: `docker build -t i29-builder . && docker run --rm --entrypoint cat i29-builder /work/bin/i29prod > bin/i29prod`.
2. Re-run `sh /tmp/pro/tools/deploy_pro_stack.sh …` (configs are now preserved) or `upgrade.sh`, then `sh /tmp/pro/tools/harden_pro.sh` to install the LAN-only firewall rules.
3. Behaviour changes to expect:
   - with 2FA enabled, sessions opened before the upgrade are sent back to the login screen on the first admin action;
   - metrics bearer tokens must now be 20–64 characters (existing shorter tokens keep working until changed);
   - SSH and the web UI are refused from guest SSIDs and from the WAN side;
   - fleet peers added before this version show "PIN REQUIRED" and are not polled until you enter their SPKI pin. Read it on each peer's own screen (Admin & Security → HTTPS & Certificates); the peer must run this version too. A peer that renews its certificate through ACME gets a new key, so its pin must be entered again;
   - `startIperf3` servers stop after 5 minutes without a client.
4. Run `sh /tmp/pro/tools/verify_on_device.sh` — every line should be `[OK]` or an explained `[WARN]`.
