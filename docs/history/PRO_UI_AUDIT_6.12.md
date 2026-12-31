# `/pro/` on Linux 6.12: does every control really work?

> **Archived.** Nothing here is a task or a state. Now: [`STATUS.md`](../STATUS.md#functions).

**Past.** An audit of 2026-12-21/22 and what came of it until 2026-12-26, kept for its reasons: some controls have changed since (64 clients per band, the RTS threshold in the driver, the page in modules). What has never run on the i29 today: [the trials](../guides/I29_TRIALS.md#what-has-never-run-there).

Audit of 2026-12-21/22, asked by the maintainer: *a control that exists in the UI is not a proof that it works on the router (the CPU frequency, for example)*. Code audited: `dev` (then called `fix/audit-p0`) at `c122001`. The fixes are in `dev`.

**Result.** 92 methods were followed from the button to the kernel or the daemon. About thirty controls had no effect, showed a false value, or lost their effect after a restart. They now act, or they are hidden and refused with a reason. On the i29, what the page *shows* was compared with the system on 2026-12-22 ([results](#results-on-the-i29)). The settings that cut nothing were tried there the same day: all acted except the CPU profile, which reported a false error. With the fix, loaded in RAM only, the three profiles work there; the fix is in the installed images since `d3a1ee2`. Of the settings that interrupt the Wi-Fi, power, channel and width work; the tuning card cut both bands, and works since the fix; name, passphrases, guests, schedule, steering and VLANs act too, but no device has joined with a new passphrase or as a guest yet: [plan](#test-on-the-i29).

## How to read the proof column

| Mark | Meaning |
|---|---|
| **read** | The code path was read to its end. Nothing was run. |
| **sim** | Run against fake commands and a fake `/sys`: `rpcd_port612_it.sh` (section 2b), `test_health612.py`. Proves what is asked of the system, not that the system does it. |
| **25.12** | Run on the real OpenWrt 25.12 userland (`netifd`, `hostapd` config, `procd`) in a container or in CI: `settings612_it.sh`. No Wave600 radio. |
| **demo** | The page itself, in Chrome, with a simulated router (`tests/e2e_demo.mjs`, `?owrt=1`). |
| **i29** | Seen on the physical router. A cell without this mark has not been. |

## The rule from now on

1. `getStatus` returns `caps`: what this image can do (`O.caps()` in the plugin). The stock system returns none, and keeps every control.
2. In the page, `data-cap="x"` hides a control when `caps.x` is false; `data-cap-only="x"` shows it only when it is true.
3. The method refuses too. "OK" without an effect is a bug.
4. After a write, the page shows what the system reports (the governor in `/sys`, `tc qdisc show`, the port in `/sys/class/net`), not what was asked.

## Most serious defect

**Web session timeout could lock `/pro/`.** The field accepted 60 to 3600 s and wrote it to `rpcd`'s own `timeout`, which is the limit of one call and not of a session. `rpcd` of 25.12 refuses to start above 600 (`Invalid execution timeout specified`, exit 255; checked in a 25.12 container: 600 starts, 601 and 3600 do not). The next restart would have left no way to sign in, short of SSH.

Now: the field is a real idle sign-out in the page (0 = never), `rpcd`'s value is never raised, and `95-i29-rpcd-timeout` repairs a value above 600 kept by a sysupgrade.

## Controls that had no effect

| Control | Why | Now | Proof |
|---|---|---|---|
| CPU profile | Shown as available with an invented default (800 MHz, "performance") without a cpufreq driver; the kernel's refusal was ignored | Real governor and clock; "nothing chosen" is said; refused without a driver; governor and minimum read back; thermal slow-down shown | sim, demo; i29 |
| Connection watch (uplink watchdog) | The setting was saved, nothing read it | Checked from the one-minute cron line; two failures raise a health alert, a webhook and the Home Assistant problem state. It restarts nothing | sim, demo, i29 |
| Client limit and weak signals ("load balancing") | Saved, nothing read it | Limit written for hostapd (32 at most, the driver's limit); a client under the threshold twice in a row is disconnected. One that comes back as weak stays (T197: it was sent away every minute): again only once heard well since, an hour later at the earliest, or after a day | sim, demo |
| Rate limit (QoS) | Applied to stock interface names, errors hidden | `cake` on the interface hostapd runs, read back from the kernel, put back when the interface returns. LAN bridge no longer offered | sim, demo |
| LAN port speed | Called `ethtool`, absent, on stock names | `netifd` port settings on `lan0`/`lan1`, negotiation kept on; live link state shown | sim, demo; 25.12 in CI |
| Physical button | OpenWrt's own script restarted the router on any short press | Own script: LEDs, guest Wi-Fi, restart or nothing under 3 s; factory reset from 5 s | sim |
| Wi-Fi tuning: fragmentation, WMM | OpenWrt ignores these options | Hidden; no longer written | sim, demo; 25.12 in CI |
| Wi-Fi tuning: RTS threshold | **Cut the Wi-Fi**: the driver has no `set_wiphy_params`, so hostapd refuses to start the band. The page sent 2347 with every save of the tuning card, touched or not | Hidden; never written; a saved value is removed at the next save | cut seen on the i29; fix: sim, i29 |
| 5 GHz and 2.4 GHz channel "Auto (ACS)" | **Would turn the band off**: hostapd's channel choice needs a survey, the driver has no `dump_survey`, and hostapd then disables the interface ("ACS: Failed to get survey data") | Not offered, refused; pick a channel | sources; sim, demo; not tried on the i29 |
| Channel width on 132, 136 and 140 | 80 or 160 MHz (40 on 140) leaves the European band: hostapd would not start. "Auto" width asked for 80 | Impossible widths not offered, refused; "Auto" takes the widest that fits | sources; sim, demo |
| Channels 52 to 140, or 160 MHz | 5 GHz is silent for 60 s (600 s around 120 to 128) for the radar check, at least as long as the 60 s guard: from a 5 GHz device the change was always undone | The dialog says how long; the guard waits for the end of the check plus 90 s | sources; sim, demo |
| Wi-Fi tuning: short preamble | Written on the radio, read on the SSID | Written on the SSID | sim; 25.12 in CI |
| WPA-Enterprise | Accepted whatever `hostapd` was built with | Offered only if `hostapd -veap` says yes; its options are removed when a passphrase comes back | sim; 25.12 in CI |
| Router mode, DHCP pool, WAN MAC, port forwarding | The image is an access point. Turning the DHCP pool on would have put a **second DHCP server** on the home network | Hidden and refused | sim, demo |
| Kernel module "RAM reclaim" | Stock modules only | Hidden and refused | sim, demo |
| SNMP, ACME certificate, client bridge | `snmpd`, `i29acme`, client mode are not in the image | Hidden until they are | sim, demo |
| Channel switch without a cut | The driver does not announce it to cfg80211 | Button shown per band, only if the driver announces it | demo |
| LuCI links (4) | LuCI is not in the image | Hidden, on the sign-in page too | demo |

## Values that were false or missing

| Where | Was | Now | Proof |
|---|---|---|---|
| Radio form | Transmit power bounds 14/16 dBm: saving the channel lowered the power from 20/23 | A channel change leaves the power alone. One power control, the limit card | sim, demo |
| Maximum clients | 64 or 128 offered, the driver takes 32 | 32 | sim, demo |
| Interfaces tab | Address, mask, gateway empty with DHCP; IPv6 mode wrong | Read from `netifd` | sim; 25.12 in CI |
| Services | Scripts that run once at boot shown as stopped | "Runs once at start-up"; state from `procd` | sim, demo |
| Connections | IPv6 and state missing | Read from the 6.12 format | read |
| Intel PPA tile and labels | Tenda's accelerator, absent | Hidden | demo |
| Alerts | Texts named Tenda's scripts | Own texts for thermal, steering and connection | demo |
| Tuning form | Invented defaults | Read from the running `hostapd` configuration | sim |
| Diagnostics | Empty box when a command failed | The error is shown | sim |
| Session, watch and client-limit forms | Always showed defaults, so saving again erased the settings | Filled with the saved values | demo |

## Effects that were lost

| Setting | Lost when | Now | Proof |
|---|---|---|---|
| Paused clients, storm limit | Restart, or rollback | Put back (`i29pro --reapply`, from hotplug and the health check) | sim |
| 802.11k neighbours, rate limit | Every `wifi reload` | Put back 10 s after the interface returns | sim |
| Guest VLAN set to 0 | Never removed | Removed | sim |
| Time zone | OpenWrt's `zonename` won | `zonename` removed | sim |
| Crontab | Saving could add a second health line | One line | sim |

## Nothing wrong found by reading

Not changed. Seen on the router since, as settings or by reading: LED on and off, VLAN, multiple passphrases, HTTPS redirect, MQTT, temperatures, logs, kernel log, processes, configuration diff. Still to be proven there: LED locate and schedule, kick, Wake-on-LAN, iperf3, MAC filter, SSH keys, root password, 2FA, webhook, NAS backup, backup and restore, roaming log with a device that moves, firmware check and flash, NDR, RF scan ([trials](../guides/I29_TRIALS.md)). The fleet cannot work before `i29-acme` is in the image.

## Settings checked against the driver's missing operations

Read on 2026-12-22, after the RTS cut: hostapd at the image's commit (`ca266cc24d87`), the wave600 driver, netifd and wifi-scripts of 25.12. Nothing below was tried on the i29 for this list.

| Setting | Missing in the driver | Consequence |
|---|---|---|
| RTS, fragmentation | `set_wiphy_params` | Fatal in hostapd: never written |
| Automatic channel | `dump_survey` | Fatal in hostapd: refused |
| Client isolation, short preamble | `change_bss` | Not fatal, hostapd ignores the error. Isolation still works through Linux: netifd turns `hairpin_mode` off on the SSID's bridge port. It covers one SSID on one band: a 2.4 GHz guest can still reach a 5 GHz guest |
| MAC filter | `set_mac_acl` | None: hostapd filters by itself |
| WMM queues | `set_txq_params` | Not fatal, the driver sends its own values |
| Client limit, hidden name, several passphrases, WPA3, 802.11v, U-APSD, DTIM, beacon interval | nothing needed | hostapd or `start_ap` does it |

## Texts and displayed values, second reading (2026-12-22)

Every page was read again, desktop and phone width, next to what the i29 really answered (image of PR 93, reads only). Fixes proven by the tests and the demo; the values were read again on the i29 with the image of PR 96, the page itself has not been looked at there.

| Shown before | Fact on the i29 | Now on 6.12 |
|---|---|---|
| Names and texts of the stock system: PPA, EIP-97, GSWIP, `limitTemperature.sh`, `ap_watchdog.sh`, ucloud, three temperature sensors, "Morgeek's i29 Pro", "OpenWrt Pro" | None of it exists in the image | 53 texts of their own (`_ow` keys, 4 languages), the rest hidden; the project is "i29 Pro" |
| Noise -95 dBm, channel load 0 %, SNR | The driver has no survey: invented values | Left out, and the page says that the driver does not measure them |
| Bytes received from a client, retries, failures | 269 bytes for 17,861 packets; retries and failures 0 for every client | Left out of `/pro/`, `i29prod` and `/metrics` |
| "Radio temperature", guard at 105 °C | The radio sensors answer "Not supported"; `i29-thermal` acts on the processor, at 115 °C | "Chip temperature", 115 °C |
| DNS `192.168.1.2' '192.168.1.3`, firewall networks `wan' 'wan6` | Two values in a UCI list | Read as a list; saving the form no longer sends the quotes |
| 64 devices per network | The driver stops at 32 | 32; the form was refused by the browser before |
| DTIM 2 shown as 1 | 2 is OpenWrt's default; saving the card changed it to 1 | 1, 2 and 3 |
| "Eco floor" warning with no profile chosen | The clock may go down to 150 MHz in the default setting too | Only with the Eco profile |
| "Kernel not hardened" | `rp_filter` is off, as OpenWrt leaves it, and the i29 is no router | Judged on SYN cookies |
| Band steering in orange, or "OK", while switched off | Off by choice | Not listed |
| Update check, 160 MHz audit of the clients, power presets of the wizard, Wi-Fi client bridge | The published release is the stock image; nl80211 does not tell a client's 160 MHz ability; one power control is enough; client mode never proven, and a client cannot join `br-lan` without WDS | Hidden, and the client bridge is refused |

The end-to-end test opens every page of the 6.12 demo and fails on any of those names, on `undefined`, `NaN` or `null`.

**Offered, but never tried on the i29.** On 6.12 the page says "not tried on the i29 yet" next to the title of each: network name and passphrase, guest network, several passphrases, band steering, fleet, 802.11k neighbours, MAC filter, LAN address, IPv6, LAN port speed, client limit, a press on the button, automatic NAS backup from end to end, two-factor sign-in, HTTPS certificate, root password, SSH keys, firmware update and factory reset. Channels 52 to 140, 160 MHz and the country are named in the text of the radio card. **After a trial that succeeds, remove `data-untried` from that title in `index.html`** and record the result below. Tuning, schedule and VLAN were tried that evening ([results](#results-on-the-i29)) and no longer carry the note. The fleet is offered, but cannot work on 6.12 yet: without `/usr/sbin/i29acme`, which is not in the image, no other i29 is read and no certificate pin is shown. Name, passphrases, guests and steering keep it until a device has used them.

**Solved since:** the Wi-Fi chip gives its temperature since image 13 (`0025`), and the thermal guard protects it too.

## Known limits, not fixed here

Several of these points, and of the results below, have [an answer since](#answers-found-since-2026-12-23).

- **Guest network.** "Isolation" separates guests from each other. Without a VLAN they are on the home network. The page now says so; a real guest network is a separate task.
- **Isolation between bands.** Two clients of the same guest network, one on each band, can reach each other (see the table above).
- **Radar.** Channels 52 to 140 and 160 MHz have never been tried on the i29.
- **Country change** with the radios on can crash the Wi-Fi firmware (T60). Since image 14, `/pro/` refuses another country, channels 52 to 140 and 160 MHz (T149). The driver is corrected by T148, simulated only: the page opens the country once the trial [E66](../guides/I29_TRIALS.md) has passed. Channels 52 to 144 also need the image that holds T169, where the driver asks the firmware to report radars, and the maintainer's word. Image 13 still offered the control, under the 60 s guard.
- **usteer** rewrites the 802.11k list while it runs: neighbours typed by hand may not stay.
- **Rate limit.** Traffic that the Wave600 driver sends through DirectConnect may not pass through `cake`. Only a measurement on the i29 tells.
- **Webhook.** The image's `wget` is `uclient-fetch`. It does POST, over http and https, with the certificate checked (OpenWrt 25.12.6 in a container, 2026-12-22; not on the i29). It sends the text in pieces (`Transfer-Encoding: chunked`): a home-made receiver that only reads `Content-Length` sees an empty message. An alert that cannot leave now waits and is tried again (T122); before, it was lost, and the next ones were silent for half an hour.
- **Firmware check.** The page accepts a CI image as it is, without the i29's Wi-Fi firmware: it boots, without Wi-Fi. Refused from the image that has T138 on. Prepare images with `tools/i29_prepare_install.py`.

### Answers found since (2026-12-23)

Looked up in the sources, in the Wi-Fi simulator and in OpenWrt containers, on a PC. **Nothing of this ran on the i29,** unless the table says so.

| Point of this page | Answer | Proof | Left |
|---|---|---|---|
| Received bytes of a client: 269 for 17,861 packets | The driver counts the packets and forgets the bytes. `0027`, since image 13, counts both. Retries and failures stay at 0 as long as `0029` is not switched on (image 14, off by default) | sim: fails without the patch, passes with it | Compare the value on the i29. Then `/pro/`, `i29prod` and `/metrics` can show the received bytes again |
| Webhook | `wget` can POST, over http and https, and checks the certificate. The real fault was elsewhere: the alert was noted as sent before it left, so one that could not leave was lost, and the next ones were silent for 30 minutes. Now it waits and leaves later (T122, in image 13) | 25.12 | One alert seen by the receiver |
| Isolation between bands | Add `option bridge_isolate '1'` next to `option isolate '1'` on the guest network of each band. `netifd` then isolates these two ports of `br-lan` and no other: guests of one band no longer reach those of the other, and both keep the cable. It does not hide the home network, that takes a VLAN | 25.12: `netifd` with two pretend radios, then the frames on a real Linux bridge | Written in `/pro/` (T138). Then two phones |
| Neighbours typed by hand, with steering on | They do not stay: `usteer` sends its own list every second, and `hostapd` empties the old one first | read | `/pro/`: say so while steering is on |
| Rate limit: `cake` counts 285 kB, the interface 848 kB | No frame goes around `cake`: the driver has one transmit function, and DirectConnect comes after it. `cake` counts a group frame once. The driver then makes one copy per client, which the interface counts and `cake` does not limit. The direction fits; the amount was not reproduced | read | `iperf3 -R` under a limit |
| Storm limit: counters at 0 | Normal: the rules count what they drop, above 10 Mb/s only | read | Nothing |
| Firmware crash during the reload of 08:05 | `APP_FATAL` 2302 comes from a missing hidden master VAP: `0019` with `0020`, on the i29 since image `d3a1ee2`. No crash in the reloads of 18:47 | i29 | Nothing |
| 5 GHz that sends and does not receive | Not known why on the i29. A reload during a recovery, suspected above, does break the driver in the simulator: `0018`, always with `0026` | sim | [W1](../PLAN.md) |
| Radio temperature | The firmware has it, the driver asked with the wrong message: `0025`, in image 13. `i29-thermal` then works as it is | i29: 57 °C read on 2026-12-23 ([HWF §33.3](../reference/HW_FINDINGS_2026-12-20.md)) | Done |
| Noise and channel load, automatic channel | What the firmware can give, and what must be written: [HARDWARE_READINGS](HARDWARE_READINGS_2026-12-22.md#channel-load-noise-interferer). Load and noise are in `0029` | read, sim | The survey that the automatic channel needs |
| An image straight from the CI, without the i29's Wi-Fi firmware | Confirmed on image 13. Both refuse it since image 14 (T138), and the page says how to complete the image | 25.12, virtual machine | [U6](../PLAN.md) |
| Both cable links drop during a network reload | Leave these drops out of the count of D12, where `lan0` drops by itself | i29 | Nothing |

Still without an answer: a country change with the radios on, channels 52 to 140, and where the missing 5 GHz devices of 18:52 went.

## Test on the i29

Only when nobody else uses the router. For every line: note the value, change it from `/pro/`, take the proof **outside** `/pro/` (SSH or a client), restore, check the restored value. Note the result here with the image's commit.

### Put these files on the router, without writing them to flash

[`tools/hwtest/pro_ui_trial.sh`](../../tools/hwtest/pro_ui_trial.sh) mounts the branch's files over the installed ones from `/tmp`. A restart or `stop` brings the installed version back. Tried in a 25.12 container (start, refusals, stop); not on the i29.

```sh
# on the computer, in the repository
sh tools/hwtest/pro_ui_trial.sh pack > /tmp/pro-trial.tar.gz
cat /tmp/pro-trial.tar.gz | ssh root@ROUTER 'cat > /tmp/pro-trial.tar.gz'
cat tools/hwtest/pro_ui_trial.sh | ssh root@ROUTER 'cat > /tmp/pro_ui_trial.sh'
ssh root@ROUTER 'sh /tmp/pro_ui_trial.sh start'
ssh root@ROUTER 'cat /tmp/pro-trial-before.tar.gz' > i29-before.tar.gz    # secrets inside: never in git
# at the end
ssh root@ROUTER 'sh /tmp/pro_ui_trial.sh stop'      # lists the configuration files that changed
```

Two limits. Settings saved during the trial are written to flash like any other: restore each one, and compare with the list of `stop`. And the trial ends at a restart, so part D needs an image that contains the branch, installed through the boot guard.

Keep the serial console open. Order: A, B, C, `stop`. Then D with an image. E only on request.

### Results on the i29

**2026-12-22, 07:15 UTC, reads only: 0 failures.** Installed image `c234dd0` (PR #78, which contains this branch's plugin: same md5 `f8d61704…`), 16 minutes after its restart. Tool: [`tools/hwtest/pro_ui_check.sh`](../../tools/hwtest/pro_ui_check.sh), mode `read`, over SSH.

| Shown by `/pro/` | Compared with | Result |
|---|---|---|
| CPU governor | `/sys/.../cpufreq` | equal: `userspace`; the page reports no profile chosen, 800 MHz, steps 150/600/800 (same values in `/sys`) |
| Transmit power | `iw dev info` | equal: 20 dBm (2.4 GHz), 23 dBm (5 GHz) |
| Address, gateway | `ip addr`, `ip route` | equal |
| Speed of `lan0`, `lan1` | `/sys/class/net` | equal: 1000 Mb/s each |
| Services: i29prod, i29-thermal, usteer, uhttpd, dropbear, cron | `/etc/init.d/X running` | equal; usteer is off, as shipped |
| Capabilities: cpufreq, rate limit, WPA-Enterprise, client limit | `/sys`, `tc`, `hostapd -veap` | equal |
| Ping, logs, kernel log, processes, firewall, roaming events, radio details, configuration diff, audit log | the method answers | all answer; content not compared |

- `getHealth` answers `steerd`, `ppa_lan` and `ppa_wan` true although usteer is off and there is no PPA: on 6.12 these mean "nothing wrong", and the page hides the PPA rows.
- The time zone is `GMT0`, and the page shows it. LED and Wi-Fi schedules follow that clock, so one hour late in a French winter until a zone is chosen in System.

**2026-12-22, 07:19 to 07:23 UTC, settings, with the maintainer's agreement: 2 failures, both on the CPU profile.** Same image, mode `write`, one run. Settings are sent to `i29pro` over `ubus` (the call the page makes), then read in the kernel or the daemon.

| Control | Seen on the i29 | Not proven |
|---|---|---|
| CPU profile "balanced" | governor `conservative`, minimum 600 MHz; 600 MHz at rest, 800 MHz under a short load | |
| CPU profile "performance", "eco" | **false error**: "The kernel kept a minimum of 150 MHz" (then 800). See below | that the clock goes down to 150 MHz; the script skipped the measurement after the error (corrected) |
| LEDs off, on | trigger and brightness in `/sys/class/leds` | light not looked at |
| Rate limit | `cake` at 100 Mbit on `phy0-ap0`, 400 Mbit on `phy1-ap0`, traffic goes through it, removed after | real throttling: the limit was never reached. On 2.4 GHz the interface counted 848 kB while `cake` counted 285 kB (5 GHz: 939 and 906 kB); cause not known, possibly the driver's copies of group frames, or frames that go around the queue |
| Storm limit | two `nft` rules in the kernel, removed after | their counters stayed at 0: no frame counted in 5 s |
| Automatic sign-out, button action | value saved and read back; `rpcd`'s own timeout untouched | the sign-out itself, a press on the button |
| Connection watch | alert about 80 s after an address stopped answering, in `/pro/`, in `i29prod` (what Home Assistant reads) and in the log; "up" on the gateway | |
| DHCP pool, WAN MAC, port forward, module clean-up | refused with a reason, configuration unchanged | |

Afterwards: `/etc` files, `uci`, governor, minimum clock, `nft` tables and queues as before; same PIDs for `hostapd`, `i29prod`, `i29-mqttd`; 17 stations before and after; no crash in the log.

**The false CPU error.** `scaling_min_freq` is applied from a work queue (`cpufreq_notifier_min()` calls `schedule_work()`, Linux 6.12 `drivers/cpufreq/cpufreq.c`), and the plugin read it back at once: each profile saw the minimum of the one before. It now reads again for up to half a second (`O.settle()`). Checked by unit and simulated tests, then on the i29:

**2026-12-22, 07:28 UTC, CPU profiles with the fix: 0 failures.** Corrected plugin (`138a31b`) mounted from RAM over the installed one, one run of mode `cpu`, unmounted after. The speed is the time of a fixed calculation (`sha256sum` of 4 MB).

| Profile | Governor, minimum in the kernel | Clock at rest | Fixed work from rest | Clock right after | Again at once |
|---|---|---|---|---|---|
| before (none chosen) | `userspace`, 150 MHz | 800 MHz | 0.48 s | | |
| performance | `performance`, 800 MHz | 800 MHz | 0.49 s | 800 MHz | 0.48 s |
| eco | `conservative`, 150 MHz | **150 MHz** | **0.80 s** | 800 MHz | 0.49 s |
| balanced | `conservative`, 600 MHz | 600 MHz | 0.52 s | 800 MHz | 0.52 s |

So the clock really changes: "eco" rests at 150 MHz, a task that starts there takes 0.3 s longer, then the CPU is at full speed. Not measured: the effect on temperature, power and Wi-Fi throughput. The installed image (`c234dd0`) still shows the false error until it is replaced.

**2026-12-22, 08:04 to 08:09 UTC, settings that cut the Wi-Fi, with the maintainer's agreement: stopped at the third group by the script's own rule, everything put back.** Same image, `pro_ui_wifi.sh` at `6180513`, one run.

| Control | Seen on the i29 |
|---|---|
| Transmit power 10 and 12 dBm | `iw dev info`: 10 and 12 dBm at once, and still after two reloads |
| 5 GHz: channel 36 to 44, 80 to 40 MHz | on the air 3 s after the click |
| 2.4 GHz: channel 11 to 6 | on the air 2 s after the click |
| Radio tuning | **both bands down for about two minutes**, until the restore. See below |
| Name, passphrases, client limit, guests, schedule, steering, VLANs | not reached |

Afterwards: every configuration file, name, channel, width and power as before. 18 stations before (12 + 6), 15 two and a half minutes after the restore, all on 2.4 GHz. hostapd reports 5 GHz `ENABLED` and the Mac hears a 5 GHz network that fits it, but eleven minutes later no client had tried to join and the receive counter had not moved. **Open: 5 GHz may send without receiving.** The likely cause, not proven: netifd and hostapd tore `phy1` down and started it again (08:05:03) while the recovery from the firmware crash was still calibrating that radio (08:05:00 to 08:05:04).

**The tuning card cuts the Wi-Fi.** hostapd logged `Could not set RTS threshold for kernel driver`, then `Interface initialization failed`. The wave600 driver's `cfg80211_ops` has no `set_wiphy_params`; the kernel then answers `EOPNOTSUPP` (`nl80211_set_wiphy()`), and hostapd takes that as fatal for any value. The test asked for 500, but the page adds 2347 to every save, so **any** save of that card on the image `c234dd0` should do the same; the 60 s guard then puts the old configuration back if nobody confirms. A firmware `APP_FATAL` (`line/cause=2302 group=71`) came in the same second, on the third reload in about 9 s; whether the failed start or the close reloads caused it is not known. The next run waits 20 s between two changes.

The settings that were not reached need another run (`pro_ui_wifi.sh rest`), with the fix.

**Image `d3a1ee2` (PR 93), read on 2026-12-22 at 17:05 local, 2 h 44 min after its last start, nothing changed.** `pro_ui_check.sh read`: 28 lines pass, 0 failures. `i29pro` is the one of `3c7e0b3` (md5 `30c630d9…`), with nothing over it in the overlay, so the RTS and CPU profile fixes are in the image. 5 GHz (channel 36, 80 MHz) has 6 clients and 2.4 GHz (channel 11, 20 MHz) has 15; both counters move in both directions. No firmware crash, recovery or kernel warning since that start. The Wi-Fi settings above are still to be tried on it. This image still offers "Auto (ACS)": do not pick it.

**2026-12-22, 18:47 to 18:52 UTC, the remaining settings that cut the Wi-Fi, with the maintainer's agreement and presence: 0 failures.** Image `d3a1ee2` (PR 93), `pro_ui_wifi.sh rest` at `66e7838`, one run, no restart.

| Control | Seen on the i29 | Not proven |
|---|---|---|
| Wi-Fi tuning (DTIM 2, beacon 200, inactivity 600, 802.11v) | in hostapd's configuration on both bands, both bands up 3 s after the click: the RTS fix works | |
| Name, passphrase, client limit 20 (2.4 GHz) | new name on the air, passphrase and limit in hostapd's configuration, 2 s | a device joining with it |
| Second passphrase | in hostapd's key file, 1 s | a device joining with it |
| Guest network on 5 GHz | on the air with isolation set, 2 s; main network untouched | a guest joining, the isolation itself |
| Wi-Fi schedule | line written for cron; its command switches the guests off | cron starting it at the hour |
| Band steering | usteer runs and sees both bands | **Clients moved** on 2026-12-24 ([§41](../reference/HW_FINDINGS_2026-12-20.md)). Left: a night with a 2.4 GHz threshold of -60 |
| VLANs | bridge filters, the i29 reaches the network on VLAN 1 after 8 s | tagged traffic of a real VLAN |
| 60 s guard | undoes the VLANs alone, 62 s after the click; network and both bands back | |

Afterwards: configuration files, names, channels, widths, power and bridge as before; same PIDs for `hostapd`, `i29prod` and `i29-mqttd`; no firmware crash in the log. The network reload also drops both cable links for a moment.

**Open.** 15 stations before and after on 2.4 GHz; on 5 GHz 7 before, 2 at the end and still 2 eight minutes later. 5 GHz is not deaf: about 281,000 packets received in five minutes. The missing devices did not all show up on 2.4 GHz, and where they went is not known. About ten minutes after the run the maintainer's phone was back on 5 GHz, so the band takes clients again.

The script started to put everything back while the guard was still finishing its own rollback (7 s apart). The end state is right; the script now waits.

**Image `6cdeea5` (PR 96, with this page), read on 2026-12-22 at 20:47 UTC, three minutes after its start, nothing changed: 0 failures.** `pro_ui_check.sh read` at `6c55b2f`; `i29pro` is the one of git, nothing over it in the overlay. The corrected values are right on the router: no received bytes, retries or failures for any of the 16 stations, in `i29pro`, `i29prod` and the metrics file; guard limits 110 and 115 °C, processor temperature only; DNS and firewall lists without quotes; 32 devices on both bands; "hardened"; no invented noise or load; automatic channel, 160 MHz audit, update check and client bridge off. Not proven: what a browser shows, and stability (three minutes).

### A. No interruption

`tools/hwtest/pro_ui_check.sh`, mode `write`, does the scriptable rows of this table in about 6 minutes and puts every setting back. Rehearsed in an OpenWrt 25.12 container without radio, LEDs or cron.

| Control | Proof | Restore |
|---|---|---|
| CPU profile: eco, performance | `cat /sys/devices/system/cpu/cpu0/cpufreq/{scaling_governor,scaling_min_freq,scaling_cur_freq}` idle, then under `iperf3`; timed `sha256sum` of a fixed file for the real speed | delete `/etc/i29pro_cpu.profile`, `/etc/init.d/i29-cpufreq restart` |
| LEDs, locate, schedule | Look at the front | saved mode |
| Rate limit, 5 GHz at 50 Mb/s | `tc -s qdisc show dev phy1-ap0` counts bytes **and** `iperf3 -R` from a client falls to 50 | off |
| Storm limit | `nft list table bridge i29_storm` | off |
| Connection watch on an unused address | Alert after two minutes, `logread -e i29-health`; then `192.168.1.1` clears it | off |
| Automatic sign-out at 60 s | The page signs out | 0 |
| NTP, time zone, syslog | `date`, `logread` | saved values |
| Diagnostics, logs, processes, connections, interfaces, services list | Compare with the command over SSH | none |
| Crontab, metrics token, webhook, backup, diff, audit log | File, `curl`, received message, archive listed with `tar t` | saved values |

### B. Cuts one client or a few seconds: announce first

| Control | Proof | Restore |
|---|---|---|
| Kick, pause, MAC filter, on a test phone | The phone loses the network; `nft list ruleset`, `hostapd_cli` | resume, filter off |
| Paused client after `wifi reload` | Still blocked | resume |
| Transmit power limit | `iw dev phy1-ap0 info`, and the signal seen by a client | saved values |
| DNS (confirm the guard at once) | `cat /tmp/resolv.conf.d/*` | saved value |
| RF scan | List against `iw dev phy1-ap0 scan dump` | none |
| Weak clients, threshold above the test phone's signal | `logread -e i29-health` names it | off |
| Port speed, LAN1 at 100 | `cat /sys/class/net/lan1/speed` | auto |
| Service restart (`i29prod`) | New PID | none |
| Button: each short-press mode | LEDs, guest SSID, log line | saved mode |

### C. Cuts all Wi-Fi for up to a minute: agree on a time

Channel and width, SSID and passphrase, guest network, tuning, steering, multiple passphrases, VLAN, Wi-Fi schedule, LAN address, IPv6. Proof: `/var/run/hostapd-phy*.conf`, and a client that connects again. Restore: let the 60 s guard roll back once (which tests the guard), then confirm once and set the old value.

[`tools/hwtest/pro_ui_wifi.sh`](../../tools/hwtest/pro_ui_wifi.sh) does most of this list in 10 to 15 minutes, in the background on the router, and puts the whole configuration back. The VLAN step is left unconfirmed, so that the guard undoes it. Rehearsed in an OpenWrt 25.12 container with a pretend radio, including a radio that does not come back. It leaves out the LAN address, IPv6, WPA-Enterprise and the country.

### D. Restart

Restart from `/pro/`, then check that pause, storm limit, rate limit, CPU profile, port speed, power limit and LED mode are back.

### E. Only with the maintainer's explicit agreement

Factory reset, firmware flash, restore of a backup, root password, SSH keys, country change.

**Not on image 14:** the factory reset erases its Wi-Fi files, which are in `/overlay` only (C1). A firmware flash keeps them with the settings; the country is refused. The order and the commands: [`I29_TRIALS.md`](../guides/I29_TRIALS.md).
