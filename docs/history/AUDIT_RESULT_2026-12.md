# Result of the full audit, December 2026

> **Archived on 2026-12-25.** Nothing here is a task or a state. What is still open (A10, A13, A15, A16, A28, A30, A43, A44, A46 to A48) is in [`PLAN.md`](../PLAN.md).

> **State on 2026-12-24.** This is the audit of 2026-12-22, kept with its reasons. Its verdict (section 1), its merge order and its checks (section 4) are those of that day: every branch named here is merged since, and the
> i29 runs image 14, which holds all of them. The tables of findings say what became of each one. What is left to do is in [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md#29-from-the-audit-of-2026-12-22), and only there.
> Later audits: [2026-12-23](AUDIT_2026-12-23.md), [2026-12-24](AUDIT_2026-12-24.md).

Asked by [`AUDIT_BRIEF_2026-12-22.md`](AUDIT_BRIEF_2026-12-22.md), written on 2026-12-22 for the maintainer and for the agents who go on from here.

- **What was read:** not `fix/audit-p0` alone, but one tree that also holds every pending branch, because that is what the next image will be. It is
  `agent/T110-trial-merge-2026-12-22`, made from `6ec2c5a`: **to build from and to read, never to merge** (merged after all on 2026-12-23, the maintainer having asked to merge whatever loses nothing: T124). File and line numbers are those of its commit `f4d827f`. For the Wi-Fi
  and network drivers (`wave600_*.c`, `grx500-*.c`), they are those of the port once `port/apply.sh` has run. The branch went on from there: it now holds the corrections written after the audit (T112 to T115), on the base that PR 102 prepares ([below](#on-the-new-base)).
- **How:** one reading per area, then a second one, by somebody else, that tried to refute each finding. What did not survive is not here.
- **Proof levels:** those of the brief. *Deduced* means that the code was read, but the effect is only reasoned. **Nothing was tried on the i29.**

## 1. Verdict of 2026-12-22

**Not stable yet, and no surprise about why:** no full night is proven, and the release gate (30 cold starts, 24 h, 100 recoveries) has not begun. The audit adds this:

1. **One hole must be closed before anything else: the web server** (A1). *Closed on the i29 since 2026-12-22, 21:44, and in `main` and `dev` since 2026-12-23.*
2. **`0018` (PR 83) must not be merged as it is** (A2): a Wi-Fi recovery that fails once is never tried again. *Corrected by `0026`; the build refuses one without the other (T144).*
3. **If a band goes down, nobody is told** (A3). On Linux 6.12 nothing watches the Wi-Fi. *Corrected (T113), on the i29 with image 13.*
4. **The tests of the Wi-Fi driver could not see the kernel's own warnings** (A7). Seen again with them: one warning, corrected.
5. **No way was found to lose the router.** Every step of an installation can be cut by a power failure and repaired. An upgrade that leaves it without Wi-Fi is possible (A5).
6. **All the pending work goes together**: it merges, builds one image, and passes the project's tests ([section 4](#4-the-pending-branches-together-on-2026-12-22)).

## 2. Findings

**Blocker:** must be solved before a release, or before the merge named. **Serious:** solve it before a release. **Minor:** worth doing, nothing breaks meanwhile.

A finding marked *simulated* was reproduced as written. For one marked *read*, the way to reproduce it is a proposal: nobody has run it yet.

### Blockers

**A1. The web server has a known hole.** *(read; simulated with the i29's own programs)*
Every image built from `fix/audit-p0` holds `uhttpd` of 2026-08-24. OpenWrt 25.12.7 corrects three faults in it, one rated critical (GHSA-788h-w5m4-j5xv). This is N2 in the list.
- *Reproduce:* the two tests that OpenWrt added with the correction, on the image's own `uhttpd`. The old one fails, the corrected one passes the 30 cases.
- *Fix:* `agent/T103-web-server-hole`, 17 packages of OpenWrt 25.12.7. PR 96 and PR 102 already hold the `uhttpd` part, and the image `6cdeea5` of PR 96 runs on the bench i29. The whole of T103 was **built here for the first time** (section 4).

**A2. A Wi-Fi recovery that fails is final, with `0018`.** *(simulated)*
`wave600_recovery.c:427` leaves the state "fault". From then on `wave600_recovery_refuses()` (`wave600_recovery.h:17`) turns away every request, so no time-out can start another recovery. Both bands stay
off until somebody writes to `recovery_trigger` or restarts the i29. Nothing warns (A3).
- *Reproduce:* fake firmware, one start that fails after a crash (`fail_boot` in the branch below). The log stops at `HARDWARE RECOVERY FAILED (-110)` and no network is back after 25 s. Asked for by hand, the recovery then takes 0.3 s.
- *Fix:* `agent/T112-recovery-tries-again`, patch `0026` on top of `0018`: it tries again after 5 s, then after twice as long each time, up to 5 minutes, without an end. In the same test the three networks are back after 5.7 s, by themselves.

### Serious

**A3. Nobody is told that a band is down.** *(simulated)*
`tools/i29-health-guard.sh:417` checks the bands only when `OWRT` is 0, which means Tenda's system. The light, `/pro/`, Home Assistant and the webhook all depend on it. D11 (5 GHz deaf) or A2 would go
unnoticed until somebody complains. A second gap behind the first one: on 6.12, `i29prod` does not read the alert of the guard either (`i29prod.c:1538`).
- *Reproduce:* `tests/integration/i29prod612_it.sh` of the branch below, with the guard and the `i29prod` of `fix/audit-p0`: one Wi-Fi interface goes down, no alert.
- *Fix:* `agent/T113-wifi-band-alert`. The guard asks `netifd` which networks should be there, `hostapd` and the interface whether each one is on the air, and warns after two runs (10 minutes). It restarts nothing.
  Tried with OpenWrt 25.12's own programs.
- The plugin, which answers when `i29prod` is stopped, had the same gap. *Closed since: it reads `/tmp/i29_wifi.alert` too.*

**A4. A recovery says "completed successfully" although a network did not come back.** *(simulated)*
`wave600_recovery.c:347`: the error of `wave600_cfg80211_restore_ap()` is only logged. Line 373 then announces the network as up, and `hostapd` is not told.
When the first network is the refused one, the driver also tunes a radio that already sends beacons, and this firmware stops on that.
- *Reproduce:* fake firmware, `fail_wmm` = 3, then a crash: the three networks are refused, all three look up, and the log says "completed successfully".
- *Fix:* the same patch `0026`. The whole recovery starts again, three times at most; then the other networks go on, and the lost one is declared off, on the interface and to `hostapd`.

**A5. An image straight from the CI is accepted, and leaves the i29 without Wi-Fi.** *(read)*
It holds the Wi-Fi firmware of the AX50, which this chip refuses (since T127, none at all: same result). `antibrick/main/platform.sh:9` looks only at the board name, `/pro/` relies on it (`i29pro:7316`), and the guard confirms the start because SSH works.
The i29 is then reachable by cable only. U6 names `/pro/`; `sysupgrade` over SSH has the same gap.
- *Reproduce:* `sysupgrade -T` with a CI image, on the virtual machine of `tests/vm/i29_upgrade_paths.py`: accepted.
- *Corrected* by T138 (2026-12-23), in image 14: [`upgrade612_it.sh`](../../tests/integration/upgrade612_it.sh) fails with the old code.
- *Fix:* `tools/i29_wifi_fw.py` marks the images it completes; `platform_check_image()` refuses the others unless `-F` is given.

**A6. The protection against heat is one shell program, and it can hang.** *(simulated)*
`files/usr/sbin/i29-thermal:58-125` calls `iw` without a time limit. If the driver does not answer, the processor's temperature is not read any more either. Below it, nothing: the device tree has no thermal zone
(`grx500_tenda_i29.dts:486`), while Tenda's kernel slowed down at 115 °C and stopped at 125.
- *Reproduce:* put a script that sleeps in place of `iw`: at 116 °C the processor keeps its full speed.
- *Fix:* `agent/T114-heat-guard-never-waits`. The radios are watched in a second process; when it does not come back, the processor is still watched. (`timeout`, which this page proposed first, is not in the image.)
- *Then:* a zone in the kernel, with this trap: the watchdog restarts the i29 about 10 s after a power-off (`soc/grx500_wdt.c`), so a stop at 125 °C becomes a restart. **Written** in T155, as a restart on purpose; at 120 °C `i29-thermal` has already switched the Wi-Fi off.
- The missing radio temperature (W4 in the list) is **solved** (T109, `0025`): 57 °C read on the i29 with image 13.

**A7. The test kernel hides the kernel's own warnings.** *(simulated)*
`wave600-gen6b/mock/kernel.config` starts from `tinyconfig`, which leaves `CONFIG_BUG` out: every `WARN_ON` is then silent. "No kernel complaint" could not fail on one, on a PC or in the CI.
- *Reproduce:* add `CONFIG_BUG=y` and `CONFIG_DEBUG_BUGVERBOSE=y`, run `run.sh` again: the kernel warns in `cfg80211_inform_bss_frame_data()` when a cut beacon arrives. Anyone near the i29 can send one. Corrected by `0024` (`agent/T104-unmarked-frames`).
- *Fix:* those two lines, and a `run.sh` that refuses a kernel without them: done in T112. The tests of the network path had the same gap: done in T101. Run again with the warnings on, they find nothing (section 4).
- *Seen on the way:* a run whose first complaint is `handle_edge_irq` under `cpu_detect` does not count. It is a false alarm of the emulator's first moments (KASAN with five levels of page tables), and it switches KASAN
  and lockdep off for the rest of the run. `-cpu max,la57=off` removes it: done in T112 and T101.

**A9. Group frames and the queue of 32 do not go together.** *(read; the effect is deduced)*
A group frame (ARP, mDNS…) is copied once per client, always from the start of the table (`wave600_dma.c:1204`). All the copies enter one queue, which both bands share and which holds 32 frames; above that the chip
drops them, and no Linux counter shows it. With 20 clients, two group frames in a row are enough, and **the same devices lose each time**: those that joined last.
- *Reproduce:* on the i29, with nothing to install: the [reading of the losses](../reference/HARDWARE_MAX_6.12.md#output-queues-32-buffers) (S1) while a PC sends 50 mDNS questions in a row.
- *Fix:* more room in queue 36 (`echo "36 256" > queues`, patch `0007` of T96), then start each copy where the last one stopped. **Needed before more than 32 clients (W8).**
- *Written* by T147 (2026-12-24), off by default until it is tried on the i29: `dc_mcast_fair`. The room is for the copies only, so the data does not wait longer ([what to measure](../reference/HARDWARE_MAX_6.12.md#group-frames-one-copy-for-each-client)).

**A10. The kernel is ten versions behind.** *(read)* 6.12.112 against 6.12.122 in OpenWrt 25.12.7. `port/apply.sh:25` refuses any other version, for a good reason (K7: the interrupt controller), but no task plans the change.
- *Fix:* make K7 a test of the CI, then move. After the stability trials, before the release.

**A11. The rescue system has an old SSH server.** *(read)* dropbear 2026.93 (`antibrick/rescue/build.sh:30`); 2026.95 corrects CVE-2026-146431 among others.
- *Corrected* by T146 (2026-12-23), for new installations only (an upgrade does not replace the rescue system): 2026.95, from the same file as the main system's. The rescue system was not exposed to that CVE itself: it is about ECDSA keys, which it does not have. What it gains: an attempt with an old `ssh-rsa` signature no longer stops the connection's process by an assertion, stricter checks of keys and of the permissions of `authorized_keys`, and safer `scp`.
- *Found on the way:* its BusyBox was 1.37.0 without any correction, while the main system has those of OpenWrt 25.12.7. Its DHCP client starts on its own, on whatever network the cable goes to. It now takes the corrections 001 to 017 (`udhcpc`, `tar`, `awk`) from the port.

**A12. No password on a new or reset unit.** *(read)* Known for the first start ([`FIRST_FLASH_6.12.md`](../guides/FIRST_FLASH_6.12.md), "no password yet"). It is the same after each factory reset (`rc.button/reset:69`): whoever is on the network can then take the router, and nothing says so.
- *Fix:* before an image for others (G7), an alert while there is no password, and a first page of `/pro/` that does not go on without one.
- *Corrected* for `/pro/` by T141 (2026-12-23), in image 14. SSH stays open until a password is set.

**A13. Firmware of others in public artifacts.** *(read)* Two cases; both need a [decision](#8-decisions-for-the-maintainer).
- Each image of the CI holds nine files of the AX50's Wi-Fi firmware, which come with the port, without a licence file. They stay 30 days in the artifacts (`research-kernel-xrx500.yml:518`). **Taken out by `port/apply.sh`** (`agent/T127-no-ax50-firmware`, 2026-12-23).
- `build-firmware.yml:143` uploads an image with Tenda's kernel. Only a comment asks to run it in a private fork. **Settled on the new base:** the file left with the 4.9 system (T118).

**A14. Changes that no build sees.** *(read)* `src/i29-mqttd/`, `tools/i29-health-guard.sh` and `tools/minify_pro.py` go into the image, but starting a build does not depend on them (`research-kernel-xrx500.yml:35` and `:40`).
`wave600-mock.yml:18` does not list `datapath/`, whose patches `0011` and `0012` change the Wi-Fi path.
- *Corrected* by T160 (2026-12-24): the path filters.

**A15. One repository of a third party is enough to stop everything.** *(read)* The port is fetched from `mordesku/openwrt-tp-link-ax50` (`research-kernel-xrx500.yml:46`). If it disappears, no image can be built again.
- *Fix:* a copy of commit `04bbf10` under the maintainer's account.

**A16. Nothing says how the source goes with a published image** (GPL). *(read)* All of it is in git: the port's commit, our patches, the build script. What is missing is the page that says so next to the `.bin`, and the list of licences.

### Found by the audit and already corrected in a branch

| | What | Branch | Proof |
|---|---|---|---|
| A17 | Each upgrade switched band steering off, and the DHCP server, even when they had been switched on in `/pro/` | `agent/T105-upgrade-keeps-choices` | Container |
| A18 | With every switch off, received buffers still went back through ports of the chip that the i29 has never used. Do not build from T99, T100 or T101 before `ac20a1f` | `agent/T101-follow-the-bridge` | Simulated |
| A19 | One device in 65,536 could never connect: its address looked like another kind of frame. And the warning of A7 | `agent/T104-unmarked-frames` | Simulated |
| A20 | No temperature from the radios: the driver asked for a message that the i29's firmware does not have | `agent/T109-chip-temperature` | Read in the firmware, simulated |

### Minor

A8 stood among the serious ones in the first version of this page. Reading the firmware settled it.

All *read*, unless noted. The lines are those of 2026-12-22. **State on 2026-12-24**, each one read again in the code of today:

| State | Findings |
|---|---|
| Closed | A22 (`0026`), A32 (T126), A34 (T122), A50 (T118), A51 (T112), all on the i29 with image 13 where they concern it |
| Closed by T159, in image 14 | A31, A33, A36, A39, A40, A41, A42, A45 (new installations only): each with a test that fails without the correction |
| Not a fault | A35: a Wi-Fi reload gives the radios their full power back, so they must be capped again. A29: 100 lines at most, about 5 KB of flash per command. Even at one command a minute, the flash would last far longer than the i29 |
| Written by T147, off by default, for the next image | A9, A23 |
| Closed by T160 (2026-12-24) | A14, A49 |
| Written by T148, T170, T174 and T179, for the next images, simulated | A8, A21, A24 to A27, A37, A38 |
| Open | A28 (Wi-Fi driver); A30 (system files); A43, A44, A46 (in part), A47, A48 (guard, upgrade); A52 and A53, never seen again and never done on the router |

| | Where | What, and how to see it | Fix |
|---|---|---|---|
| A8 | `wave600_sta.c:425` | The answer to `STA_ADD` holds a status that the driver does not test. **Without effect on the i29:** its firmware 6.1.1.72 never refuses a client there. It writes 0 at byte 124, and 2 at byte 3 only for a wrong kind of WDS client, which we never ask for (*read in the firmware*). When it has no room left, the refusal comes one step before, from `REQUEST_SID` (34 at byte 8), and that one is obeyed | **Corrected** (T170, `0046`), simulated: byte 3 is tested, and the client is undone |
| A21 | `wave600_cfg80211.c:132` | A network whose start is cut by a recovery is not started again (`0018`) | **Corrected** (T174, `0050`), simulated: the restart brings it up with the others |
| A22 | `wave600_pci.c:346` | Removing the module when the firmware is dead can use freed memory: the recovery is stopped before the last requests. Simulated: the kernel stops (page fault) after `rmmod`. Never done on the router | Patch `0026` (T112): no recovery can start once the removal has begun |
| A23 | `wave600_dma.c:101` | ARP, ICMPv6, DHCP, mDNS and the like are not limited in number: one device that sends 1,000 a second makes 30,000 copies | A second, higher limit: `dc_mcast_copies` (`0031`), 0 by default |
| A24 | `wave600_sta.c:90` | The table of clients is cleared while another CPU may read it: a frame could leave for the wrong network. Narrow race | **Corrected** (T174, `0051`), simulated: the entry stays until the data path has finished with it |
| A25 | `wave600_ipc.c:267`, `:417` | A slot number sent by the firmware is used without a check | **Corrected** (T174, `0051`), simulated |
| A26 | `wave600_cfg80211.c:257` | After a crash on a radar channel, the network comes back without listening again first. Not tried, as these channels are not used yet | **Corrected** (T148, `0034`), simulated: in Europe the network comes back, as the rules allow; elsewhere `hostapd` chooses again |
| A27 | `wave600_umi.c:847` | A scan asks for radar detection on every channel; Intel's driver only does on radar channels | **Corrected** (T148, `0034`), simulated: none for a scan |
| A28 | `grx500-datapath.c:4429` | Each recovery clears 32 places of the queue towards the Wi-Fi, without giving their buffers back: 0 to 32 lost each time, out of 9,216 (*deduced*) | Read `free_standard` (`cpu_cost`) before and after the 100 recoveries of R8 |
| A29 | `i29pro:1071` | Each command from Home Assistant or `/pro/` rewrites `/etc/i29pro_audit.log`, in flash | Keep it in RAM, save it now and then |
| A30 | `files/etc/hotplug.d/iface/30-i29-addresses:14` | The second addresses `169.254.29.29` and `fe80::29` are the same on every i29: two on one network clash | Derive them from the MAC address |
| A31 | `src/i29-mqttd/main.c:497`, `:772` | Never connects again to `ubus` if `ubusd` restarts: Home Assistant keeps the last values, and each command answers "i29pro unreachable" (seen in a container on 2026-12-24). It may also wait a long time for a broker that stays silent: not tried, and only Home Assistant would feel it | Connect again: done in T159 |
| A32 | `antibrick/i29-cfgbackup:30` | Two programs can write the settings copy at once. The other copy stays good | `flock`: done in `agent/T126-login-and-keys` (2026-12-23) |
| A33 | `tools/i29-health-guard.sh:539` | `/tmp/i29_ids_seen.txt` grows with each unknown address, without limit, in RAM | Keep the last 500 |
| A34 | `tools/i29-health-guard.sh:177` | The time of an alert is written before it is sent: if that fails, 30 minutes of silence | Write it after |
| A35 | `files/usr/sbin/i29-thermal:161` | Above the limit, the antennas are set again every 10 s | Only after a change |
| A36 | `i29pro:4840` | `/pro/` accepts a backup of 192 KiB, but the web server takes 64 KiB per request: above about 48 KiB the restore fails. Today's are about 9 KiB | Send it in pieces, or say so |
| A37 | `i29pro:3045`, `:585` | The automatic way back after a restore covers fewer files than the restore | **Corrected** (T179), tested in a container: the way back keeps each file that the backup would change |
| A38 | `i29pro:12` | Two requests at once write the same `.tmp` file | **Corrected** (T179): one name per request in `/tmp`; in `/etc` they wait for one another since T149 |
| A39 | `i29pro:3350` | A traceroute may last 90 s; `rpcd` stops it at 30 | `-q 1` |
| A40 | `i29pro:5271`, `:5432` | A network mask with holes (`255.0.255.0`) is accepted | Check it |
| A41 | `fw-upload:46`, `i29pro:7299` | A firmware sent to the page and not installed stays in RAM, up to 12 MB | Remove it after a while |
| A42 | `pro/stage.sh:68` | An upgrade that keeps the settings loses `/etc/hostapd.psk.*`, the list of the Wi-Fi passwords per device. **Worse than written here at first:** the passwords themselves stay in the settings of the Wi-Fi, but `/pro/` no longer shows them, and the next one added removed all the others. The two other files named here (`sysctl.d`, `hotplug.d`) belong to the 4.9 system | In `keep.d`; and a lost list is made again from the settings, since image 13 does not keep it yet. Done in T159 |
| A43 | `antibrick/main/10-i29-cfgbackup.uci-defaults:7` | If the settings cannot be unpacked at the first start, no copy is made any more. Only the log says so | Say it in `/pro/`, count the tries |
| A44 | `antibrick/main/i29-confirm.init:12` | With SSH switched off, or `/overlay` full, no start is confirmed: the third goes to the rescue system | Accept another proof of life |
| A45 | `antibrick/rescue/i29-flash:27` | Accepts a file of Tenda's and a full 16 MiB image: both begin with the bytes it looks for. The guard refuses them afterwards | Check the rest of the header |
| A46 | `antibrick/xrx500-tenda_i29-guard.mk:12` | The image may take the whole partition: nothing keeps room for `/overlay` | A minimum, checked by the CI |
| A47 | `antibrick/i29-cfgbackup`, `i29-state` | The rescue system is never updated on a unit already installed, and its layout has no version number | Before the first release |
| A48 | `antibrick/guard.c:198`, `:233` | One failed read of the counter of starts erases it | Skip the erase after a failed read |
| A49 | `research-kernel-xrx500.yml:324`, `:528` | A missing image file does not make the build fail | Remove `\|\| true` |
| A50 | `packages/` | No list of where each package of the 4.9 stack comes from | Settled on the new base: they are on the branch `legacy` only (T118) |
| A51 | `mock/wave600_mock.c` | Two requests without an answer start a recovery in the real driver, but not in the simulator: a firmware that goes silent was never tried | In T112 |
| A52 | `tests/test_hwtest.py` | Failed once, passed the next time. Cause not found (*container*) | — |
| A53 | `grx500-datapath.c` (T99), `grx500-dsa.c` (T101) | Removing the module waits for ever if the Wi-Fi firmware holds a lent buffer. A bridge entry typed by hand towards a Wi-Fi interface may stay in the switch (*not checked*) | Never done on the router; try the second with `right_auto` |

**Seven more points were reported to the maintainer directly**, as the brief asks. None is open to somebody outside the network. Corrected in
`agent/T126-login-and-keys` on the maintainer's decision of 2026-12-23 ([N6](PATH_TO_THE_GOAL.md)).

## 3. The doubtful points of the brief

| Point | Answer | How it is known |
|---|---|---|
| **D7**, Wi-Fi path stuck until a reset | What a reload of the driver does **not** reset: queue 36 of the output manager and its contents. `grx500_dcdp_register_radio()` writes its settings again, but never empties it. **If it comes back, read `status` twice, 10 s apart, before any reload** ([below](#if-d7-comes-back)) | Read; the cause itself is not proven |
| **D11**, does `0018` cover every path, can it hang a command? | No hang found: the order of the locks is sound, and a command waits at most for one recovery. It does not cover a recovery that fails (A2), a network that does not come back (A4) or a start that was cut (A21, corrected since by `0050`) | Read; A2 and A4 simulated |
| **`0019` + `0020`**, other requests in a wrong state? | None found among those the driver sends today. The temperature request (`0025`) is served whatever the radios do. The statistics request needs a network on the air: Intel's driver checks it first | Read in the firmware and in Intel's source |
| **D1**, cost of the copies | With 30 clients, one group frame fills the queue (A9). The limit of 100 per second drops what lies above, except what networks need to work: a video stream in multicast (about 360 frames per second at 4 Mb/s) would lose most of it | Read, calculated |
| **D12**, another difference with Tenda's system? | None found in the way the socket is started: the PHY's firmware is the same file, byte for byte (SHA-256 `d8269703…`), written to the same registers in the same order. Not the energy saving of Ethernet either: our switch driver turns it off at each start of a port. Tenda's PHY driver writes nothing more than the lights, the interrupt mask and the "multi-port" bit of PR 96. That one was tried on the i29 meanwhile: **two more drops in 40 minutes**. What is left is the line itself; `phy_line` (`agent/T115-line-quality`) reads its quality and which side loses the signal first, without cutting anything | Read in Tenda's module and kernel; measured (`agent/T69-live-findings-2026-12-21`, hardware log §31) |
| **D13**, what else differs? | Beam forming: ours turns it off on both bands and announces nothing, Intel's announces it. Not proven to be the cause | Read |
| **150 Mb/s** from the cable to Wi-Fi | Not the CPU, under 40 % busy. The queue of 32 shared by both bands was the first suspect, but two downloads showed next to no frame missing. One doubt is left: the maker's public source does not say whether the counter used there rises before or after a drop. The file `queues` (patch `0007`) reads the drops themselves. `agent/T111-wifi-local-download` holds the readings that settle it | Measured (`agent/T69-live-findings-2026-12-21`, hardware log §30.7 and §30.10), read |
| **Hot radio**, can the firmware tell? | **Yes.** One sensor for the chip, the one Tenda's `limitTemperature.sh` reads, with a message that needs no radio on. With `0025`, `i29-thermal` works as it is, with Tenda's limits (110 and 105 °C) | Read in the firmware, simulated |
| **Country, radar, 160 MHz**, what to refuse? | Until the trial of W7 on the i29: changing the country while a network is on the air, and channels 52 to 140. See also A26 and A27 | Read |
| **Guests without a VLAN** | They reach the whole home network. Two guests on one band are kept apart by the bridge, not by the driver, which ignores the option. The firewall can do the rest: `kmod-nft-bridge` is in the image, and a rule on the bridge can leave a guest only the gateway, DHCP and DNS. Not written | Read |
| **Jumbo pool**, 8 MiB | Patch `0005` of T98 lets it shrink, up to 7.75 MiB back. First watch `free_jumbo` under load: it must never move | Read, simulated |

### If D7 comes back

Before any reload, while somebody pings a Wi-Fi client that does not answer (this file only reads):

```sh
cat /sys/bus/platform/drivers/grx500-datapath/*/status
```

Twice, 10 s apart. Compare in the two outputs:

| `q36_enq` | `q36_deq` | `umt_sw ... writes` | Where it is stuck |
|---|---|---|---|
| does not move | | | Before the queue: the driver, or `qidt_ep8` |
| rises | does not move | | In the queue, or its way out (`dqm4_regs`) |
| rises | rises | does not move | The counter sent to the Wi-Fi chip |
| rises | rises | rises | In the Wi-Fi chip |

## 4. The pending branches together, on 2026-12-22

*Dated: every branch below is merged in `dev` since 2026-12-23, and deleted.*

### Merge order

Tried in this order on `6ec2c5a`, then on `efa79f9`, once PR 74 was merged: the files come out the same. "Clean" means that git alone did it. For the base that PR 102 prepares, see [below](#on-the-new-base).

| # | Branch | Conflict |
|---|---|---|
| 1 | `agent/T69-pro-ui-audit` (PR 74) | Merged by the maintainer on 2026-12-22, 23:08 |
| 2 | `agent/T87-recovery-vs-reload` (PR 83). For the i29, take `agent/T112-recovery-tries-again` instead, which holds it and corrects A2 and A4 | Clean |
| 3 | `agent/T83-nas-real-ssh`, `agent/T105-upgrade-keeps-choices`, `agent/T103-web-server-hole` | Clean |
| 4 | `agent/T101-follow-the-bridge` (holds T71, T95, T96, T98, T99, T100) | Clean |
| 5 | `agent/T107-line-steering` (PR 99) | Clean |
| 6 | `agent/T66-wave600-interferer-param` | `wave600-gen6b/README.md`: one row |
| 7 | `6cdeea5` alone, from PR 96 (Intel PHY driver, `ethtool`) | Clean |
| 8 | `agent/T104-unmarked-frames`, `agent/T109-chip-temperature` | `wave600-gen6b/README.md`: one row each |
| 9 | `agent/T113-wifi-band-alert`, `agent/T114-heat-guard-never-waits` | Clean |
| 10 | `agent/T112-recovery-tries-again`, when `agent/T87-recovery-vs-reload` was taken at line 2 | `wave600-gen6b/README.md`: one row. Clean when taken at line 2 |
| — | `agent/T115-line-quality`: a tool to run on the i29, not in the image | Clean |

Twenty-one driver patches in all: `0001` to `0014`, `0018` to `0020`, `0023` to `0026`. The draft of T108 (`0021`) does not apply once `0018` is there: both change the end of the recovery.

### On the new base

In the evening of 2026-12-22 the maintainer changed the base: PR 102 (T117, T118) takes Tenda's 4.9 system out of the tree, and `agent/T119-note-new-base` (`b201832`) adds the note for the agents,
`docs/history/PARALLEL_WORK_2026-12-22.md`. Every branch above was merged into it as well: this is `agent/T110-trial-merge-2026-12-22` today. Lines 1, 6 and 7 are already in the new base, and no file that it removed
comes back. Git stops at two files:

| Branch | File | What to keep |
|---|---|---|
| T103 | `port/openwrt-update.sh` | The version of T103, with its 17 packages |
| T112 | `wave600-gen6b/README.md` | Both sides: the row of `0014`, then the row of `0018` |

Both are resolved in the trial merge and can be taken from there. `port/apply.sh` merges by itself since the last commit of T103: do not take that file as a whole from T103, which does not have the line of PR 102
that adds patch `997`. The image checked below stands for the new base too: between its commit and this merge, no file that goes into an image changed.

### Added on 2026-12-23

| Branch | What | Conflict |
|---|---|---|
| `agent/T121-scan-check` (another agent) | The simulator listens before it asks for a scan. **Take it before the driver branches:** without it the test can wait for ever | None. T104, T109 and T112 now hold the same lines as this branch; before, they had their own |
| `agent/T122-webhook-not-lost` | An alert that cannot leave waits, instead of being lost | None |
| `agent/T123-received-bytes` | `0027`: the bytes received from each client | None. T101 holds it, because three of its network patches call the function that `0027` changes |

That makes twenty-two driver patches. The trial merge holds these three branches too. On it, on a PC:

- every patch applies and compiles for the i29's processor, warnings treated as errors;
- the Wi-Fi driver passes the whole scenario in the four modes of the CI: 147 and 91 checks as on the i29 (with and without the switch), 139 and 83 as on the AX50;
- the network path passes its whole test on T101; with a wrong length put in on purpose, that test fails;
- `validate` of `ci.yml`, and the integration tests of the image files, its start-up, its settings, `/pro/`, `i29prod` and the alerts pass.

Not built again: the whole image. Nothing ran on the i29.

### Checks

The steps of `research-kernel-xrx500.yml`, taken from the file and run one by one on a PC, on that merged tree. **The CI itself has not run on T71, T83, T95 to T105, T109 and T112 to T114:** no pull request yet, for lack of a GitHub login.
The image is the one of commit `f3c7024`, which holds every branch above. The lines marked **new base** were run again after the merge into it.

| Check | Result | Proof |
|---|---|---|
| Every patch applied on the port, whole image built | Passes, no compiler warning from our drivers. Kernel 1,909,287 bytes, 91 % of 2 MiB. Main image 6,422,799 bytes, 52 % of its place | Build |
| Kernel read from flash by the real U-Boot; first steps of the kernel; RAM test image and rescue system loaded at its console | Pass | Emulated |
| Main image installed by the code of `i29-install`, then started through the guard | Passes | Emulated |
| Rescue system: logins, repair, no write during a trial from RAM | Passes | Virtual machine |
| Main image with its own start-up scripts: network, `/pro/`, Wi-Fi scripts, settings kept by an upgrade | Passes | Virtual machine |
| Wi-Fi driver in the whole system, four networks | Passes | Simulated chip |
| Debug and variant RAM images | Pass | Emulated |
| Integration tests: `/pro/` and its plugin, settings, image files, `i29prod`, NAS backup, two-factor sign-in, restore, ACME, fleet, Config Guard, first start | Pass, **new base** | Containers |
| The other jobs of `ci.yml`: `validate` (scripts, unit tests), `e2e-demo` (the page in a browser), `mqttd` (with a real broker), `fuzz-smoke` (random data given to the parsers) | Pass, **new base**. A52 did not come back | Containers |
| Wi-Fi driver on the fake firmware, whole scenario, kernel warnings on | Passes with the twenty-one patches together, **new base**: 142 checks as on the i29, 134 as on the AX50. T104 and T109 pass alone too, and T112 alone (branch of PR 83 plus `0026`) in the four modes | Simulated |
| Network path (T95 to T100), its offload, and the hardware bridge (T71, T101) | 203, 55 and 88 checks pass, kernel warnings on. Nothing from our code: the three warnings seen came from the stand-ins of the test, now silent | Simulated |
| Web server | The corrected one passes the 30 cases, the old one stops answering | The i29's programs, emulated |

**Tests were tried without their fix,** as the brief asks. Network path (T95 to T100): 16 faults put in on purpose, 16 found, 203 checks. Hardware bridge (T71, T101): 14 of 14, 88 checks. T104, T109, T112, T113 and T114: the new checks
fail without the correction and pass with it. Not done for the older tests of the project.

## 5. Statements to correct in the documents, on 2026-12-22

*Corrected since, except where the last column says that something waits for an image.*

| Where | What it says | What is true |
|---|---|---|
| `AGENTS.md:43` | U-Boot reads a fixed 2 MiB for a start from flash | Only in Tenda's layout. The installed system starts through the guard, which reads up to 4 MiB (`antibrick/layout.h:23`). The CI still holds the 2 MiB limit |
| `AGENTS.md:46` | No assert in 42 min | About 5 h 25 (brief, section 3) |
| `wave600-gen6b/README.md:34` | `0019` and `0020` are not on the i29 | On the i29 since 2026-12-22, 13:33, and merged (PR 92) |
| Same page, row `0014` (branch T66) | Has not run on the board | In images `c234dd0` and `d3a1ee2`, with the detection on |
| `wave600-gen6b/mock/README.md:37` | "No kernel complaint" covers lockdep, lists and sleeping in atomic context | It does not cover `WARN_ON`, silent in that kernel (A7) |
| [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md) W4, `HARDWARE_USE_6.12.md:52`, `FEATURES_6.12_PLAN.md:151` | The radios give no temperature | True on the installed image. The firmware can: A20 |
| [`ANTIBRICK_DESIGN.md`](../guides/ANTIBRICK_DESIGN.md), row `test_scripts.py`; message of `i29-flash:27` | Wrong images are refused before anything is written | Not two of them: A45 |
| `AUDIT_BRIEF_2026-12-22.md`, section 3 | T103 is not built | Built and started on a virtual machine (section 4) |
| `/pro/`, text `cpu_prof_desc_ow` (PR 74) | The radios give no temperature | To change with T109 |
| Twelve pages of the new base, `SECURITY.md` and [`ROADMAP.md`](ROADMAP.md) among them | `main` holds the 4.9 system, and stays unchanged until the release gate | It takes the 6.12 system, as a test version (PR 102, then PR 2). Corrected on `agent/T120-main-is-6.12`, to be merged with PR 102 or after it |
| `tools/overlay_guard.sh` (new base) | Checks and saves `/overlay` before an upgrade | Of the 4.9 system only. Its test left with that system (T118), the tool stayed: it can leave too |

**Believed, not proven:** the reset button at power-on (G6); several networks on the real chip (W5); `write` of `tools/tenda_restore.py`, which ran in the emulator only; that `0018` cures D11.

## 6. Read and found sound

- **Guard and installation:** the order of the writes, the checksums, the limits of each partition. A power cut during `i29-flash`, `sysupgrade` or the settings copy is caught by the checksum of the kernel, the count of starts, or the
  second copy. With `/overlay` lost, the image starts with its defaults (virtual machine). The guard confirms a start without network or Wi-Fi **on purpose**: an unplugged cable must not count as a broken system. That is why A3 matters.
- **`/pro/`:** no way found for a stranger to act as administrator through the page or its calls. Nothing typed by a user is shown as HTML, values given to the shell are quoted, a restored archive is checked file by file, and an uploaded firmware is tied
  to its checksum.
- **MQTT, daemons:** sizes, topics and commands are checked, tables and queues have limits. No leak found by reading.
- **Wi-Fi driver:** the locks of `0018`, the reading of headers in `0012`, the limits of the transmit power, the memory given back by a recovery, except A28.
- **Network path (T95 to T101):** the count of lent buffers, the rings between CPUs, the cache operations, the order in which things are stopped.
- **Build:** actions pinned by commit, downloads with checksums, no workflow that gives a secret to a pull request.
- **Wear of the flash:** two small records per start, one settings copy per change, and the journal (A29, without effect).

## 7. Not audited, and why

- **The router**, by rule: speed, radio, heat, a night of traffic, and the exact values of `status` in section 3.
- **Tenda's and MaxLinear's firmware**, except the parts already read for `0019`, `0020` and `0025`.
- **Linux 4.9 (`main`)**, by the brief. One question about it went to the maintainer.
- **Long runs:** no leak was measured, only looked for in the code.
- **A build that gives the same bytes twice** (G5), the plan B driver, `iwlwav/`, `dumps/`, the Grafana pages.
- **The tests of the 4.9 system** (`builder-image`, `router-vm`, packages): they left the tree with it (T118).
- **Older tests**, without their fix: only those of T95 to T109 were tried that way.

## 8. Decisions for the maintainer

1. **A13:** leave the AX50's Wi-Fi firmware out of the CI images? They would then have no Wi-Fi without the i29's own files, which is already so in practice. **Answered on 2026-12-23: yes, leave it out** (T127).
2. **A16:** where the source goes with a release. The usual way: the port's commit, our patches and the build script, in the same place as the `.bin`.
3. **First 6.12 release:** publish it as a *pre-release*. The update button of `/pro/` on units with 4.9 shows the latest release, whatever it is.

Nothing in section 8 of the brief ("already decided") was found dangerous.
