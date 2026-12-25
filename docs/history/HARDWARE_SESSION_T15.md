# Hardware session T15: install PR #2 on the i29 and close it

> **History (2026-12-24). Do not run it on the bench i29:** it runs Linux 6.12 since 2026-12-20, and these commands install the 4.9 Pro stack, which is no longer developed. Current state: [ROADMAP.md](ROADMAP.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

> The order of the work is now defined in [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md); where they differ, it wins.

Runbook for the agent or person at the router. It is the only thing left before PR #2 can be merged into `main`.
State: 2026-12-16. The RAM trial ([report](RAM_TRIAL_2026-12-16.md)) already proved every block in RAM; this session proves **the install in flash and the reboot**.

**Rehearsed on 2026-12-16** on a virtual router with a 3 MiB JFFS2 `/overlay`, steps 1 to 7, 9 and R, over one shared SSH connection ([`router_t15_rehearsal.py`](https://github.com/morgeek/tenda-i29-OpenWRT/blob/legacy/tests/vm/router_t15_rehearsal.py)): `main` used 2,064 KiB there (1,948 on the i29),
the install added 64 to 76 KiB, and going back left no file different. Not rehearsed: Wi-Fi and a power cut.

**Rehearsed again on 2026-12-17 on Tenda's own system**, from v4.2.0, steps 2 to 4, 6 and 7 ([`SIMULATION_FINDINGS.md`](SIMULATION_FINDINGS.md#4-the-update-paths-rehearsed-from-end-to-end)): all pass. After the restart of step 7, look at the line `i29_ratelimit` of `verify_on_device.sh`: it was missing there.

## Rules

- Only `/overlay` is written. U-Boot, its environment, calibration, kernel and rootfs are never touched.
- **Ask the maintainer before steps 4, 7 and 9.** Everything else is read-only or can be undone at once.
- Wired Ethernet, stable power, and one SSH session kept open the whole time. No other work on the router.
- The SSH rate limit is 6 new connections a minute: open **one shared connection** (`ssh -M -S /tmp/i29.sock -fN root@<ROUTER_IP>`, then `ssh -S` and `scp -O -o ControlPath=`).
- Do **not** use `--with-optional` (the i29 stays an access point) and do **not** install the CI-built `busybox`, `zlib` or `libnl`: they do not fit.
- The `/overlay` backup and the logs hold passwords and keys. They stay off Git and off GitHub comments.
- **Stop and report** at the first result that is not the expected one. Do not improvise a fix on the router.

## Steps

Use a checkout of `fix/audit-p0`, and `i29prod` from its latest `Build i29prod (MIPS32 BE)` run, placed in `bin/i29prod`.

| # | Do | Expected | If not |
|---|---|---|---|
| 1 | `ls -l` of `/lib/preinit/*failsafe*` and `/etc/rc.button/failsafe`, then `cat` them; `df -k /overlay`; `sha256sum /dev/mtd1ro /dev/mtd4ro /dev/mtd5ro` | About 1,124 KiB free. The three hashes equal [`READONLY_TESTS_2026-12-16.md`](READONLY_TESTS_2026-12-16.md), test 3 | Stop |
| 2 | Copy the tree to `/tmp/pro` (`tools`, `packages`, `luci-app-i29-pro`, `bin`), then `sh /tmp/pro/tools/deploy_pro_stack.sh --ap-mode --harden --check` (the options tested on the virtual router; the web port and the disabled Tenda services stay as they are) | A line `optional packages removed first`, then `Check passed. Nothing was installed.` The space announced is far above what the install takes | Stop: not enough space or a damaged copy |
| 3 | Same command without `--check` | Exit code 3: it saved `/overlay` in `/tmp` and stopped. Copy the backup off the router and compute its SHA-256 **there** | Stop |
| 4 | **Maintainer's go-ahead.** Same command with `--backup-saved <SHA-256>` | `Deployment complete.`, and the three `ok:` lines of section 7 | Run the same command again. If it fails twice: step R |
| 5 | From a **second** SSH connection: `sh /tmp/pro/tools/verify_on_device.sh`; `df -k /overlay` | No `[KO]`. LAN-only rules now `[OK]`. At least 256 KiB free | Step R if SSH or `/pro/` does not answer |
| 6 | Run the command of step 4 a **second** time, before any reboot (a reboot empties `/tmp`) | It finishes; `uci get dropbear.@dropbear[0].PasswordAuth` is unchanged; no iperf3 or dnsmasq in `/usr` | Report: this is the bug fixed on 2026-12-16 |
| 7 | **Maintainer's go-ahead.** `chmod 600 /etc/shadow /etc/shadow-`, then `sync` and `reboot` (about 1 min without Wi-Fi). Open a new shared connection and copy the tree to `/tmp/pro` again | SSH, `/pro/` and both Wi-Fi bands come back alone; same `verify` result; `ubus call i29prod getStats` says 2.8.0. **Wait one minute before `verify`**: `i29prod` looks for the network every 30 s | Wait 5 min, power-cycle once, then step R |
| 8 | The checks of the table below | As stated | Report, no need to undo |
| 9 | **Maintainer's go-ahead.** `/etc/init.d/network restart` (Wi-Fi drops for a few seconds), then read the NDR counters of `i29prod` twice, 1 min apart | Counters move again; `/pro/` stays responsive | Report |

**R, going back** (restores `/overlay`, checks it, reboots): copy the repository and the backup to `/tmp` again if a reboot emptied it, then
`sh /tmp/pro/tools/overlay_guard.sh restore /tmp/i29-overlay-backup.tar.gz <SHA-256>`.

## Checks of step 8

| Check | Expected | Who |
|---|---|---|
| 2FA turned on in `/pro/`, then a **second browser** logs in with the password only and tries an admin action | Sent back to the login page | Maintainer (the code is on their phone) |
| `createBackup` in `/pro/`, then restore that same file | Config Guard arms, settings identical, confirm works | Agent, with the maintainer |
| LuCI: log in with the password, open the Wi-Fi page | Pages load | Maintainer |
| `i29acme cert-info` | Starts and prints the certificate. The staging renewal needs a domain: **not applicable** while none is set | Agent |
| `uclient-fetch -O /dev/null https://letsencrypt.org/` | Succeeds without `--no-check-certificate` | Agent |
| SSH and `/pro/` from a guest SSID | Refused. **Not applicable** if no guest SSID exists; do not create one for this | Maintainer |
| 802.11r / 802.11k badges in `/pro/`, steering card | Both OFF (they show the real state since 2026-12-16) | Agent |
| `mtd1`, `mtd4`, `mtd5` hashes again | Same as step 1 | Agent |

Not needed any more: iperf3 (optional package, left out) and the fleet test (needs a second i29).

## What to hand back

A report `docs/HARDWARE_INSTALL_<date>.md` on an `agent/T15-*` branch, as a draft PR to `fix/audit-p0`: one line per step with the result, the `verify_on_device.sh`
output with MAC addresses and SSIDs masked, free space before and after, and anything unexpected. No backup, no key, no password.

## Then, to close PR #2 (lead agent, then maintainer)

1. Lead: review the report, tick T15, refresh `VERIFIED_FACTS.md` (T16), set the changelog entry to v4.3.0, take PR #2 out of draft.
2. Maintainer: merge PR #2 into `main` (only the maintainer does) and tag `v4.3.0`.
