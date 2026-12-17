# Live session of 2026-12-17, evening: `hostapd` with `libnl` 3.12.0, and SSH over IPv6

**Both done on the i29.** `hostapd` runs both radios with the new `libnl`; the router is back on its stock libraries. SSH no longer listens on IPv6; that change is installed.

Run from the maintainer's Mac, itself a Wi-Fi client of the i29. No reboot, nothing flashed.

## 1. `hostapd` with `libnl` 3.12.0, from RAM

`ram_trial.sh start 6` with the two `libnl` packages only (run 49782846896), so that nothing else changed. Then one radio at a time, so that one band always stayed up.

| Step | Result |
|---|---|
| 5 GHz restarted on the new `libnl` | **PASS**: enabled on channel 36, 80 MHz |
| 2.4 GHz restarted on the new `libnl` | **PASS**: enabled on channel 11 |
| Both on the new `libnl` for 2 min 17 s | **PASS**: 17 + 8 clients, all authorized, the same numbers at each of the 9 readings; 2.6 MiB per process |
| Back to the stock `libnl`, same order | **PASS**: 14 + 9 clients 25 s after the last restart; the one still missing came back by itself in the next minutes |
| `/overlay` before and after | **Identical**: SHA-256, size, mode, owner and date of each file |

Each band was down for about 8 s at each restart. The proof that the new library was in use: `/proc/<pid>/maps` of both processes pointed to the files in RAM.
The warnings and errors logged by `hostapd` are the same kinds with both libraries.

**Not tested:** the new `libnl` for hours or days, after a reboot, or from flash; a new client typing its password; WPS; a channel change; DFS.

### What the next run must know

1. **A Wi-Fi restart writes to flash.** The vendor script edits `/etc/crontabs/root` each time it stops or starts a radio. Keep the RAM copy of `/etc` mounted during every restart, the last one included.
2. **`ram_trial.sh revert` does not restart Wi-Fi.** `hostapd` then keeps the new library, from deleted files, until the next restart. Here the way back first skipped that restart, because the test script
   looked for the library by name and a deleted file has none. The radios worked all along; a second pass, 1 minute later, restarted both on the stock files.
3. **`wifi reload` with an unchanged configuration is not enough** according to the scripts (not tried): the test used `wifi down radioN`, then `wifi up radioN`.
4. **The vendor cron job `check_hostapd.sh` can start a second `hostapd`** if it runs while a radio is stopped. It was neutralised in the RAM copy of `/etc`.
5. No wired session is needed if the whole sequence runs detached on the router, with a timer that reboots it when a band is missing at the end. The timer was not needed.

## 2. SSH over IPv6 (T31)

| Port | Before, IPv6 | After, IPv6 | After, IPv4 |
|---|---|---|---|
| 22 | **open** | closed | open, new login checked |
| 80, 443 | closed | closed | open, `/pro/` answers 200 |

**Choice: `dropbear` on IPv4 only** (`-p 0.0.0.0:22` in its init script, when no `Interface` is set). The existing rules then cover everything that listens.

| Other option | Why not |
|---|---|
| Listen on the LAN address | SSH is lost when that address changes |
| `Interface lan` | SSH starts only after a `netifd` event |
| Turn IPv6 off on the other interfaces | An interface created later, such as a guest bridge, could be missed |
| Build `ip6_tables` for 4.9.206 | Kernel modules and flash space, for one port |

**The price:** the rescue path over the IPv6 link-local address (used on 2026-12-16, when the cable was down) is gone. Instead, join the i29's Wi-Fi, give the computer a fixed address such as
`192.168.1.250/24`, then `ssh root@192.168.1.7`.

On the i29, only `/etc/init.d/dropbear` changed. A second SSH port and a 4-minute timer that restored the old script protected the change; both are removed. **Still to check: SSH after the next reboot.**
