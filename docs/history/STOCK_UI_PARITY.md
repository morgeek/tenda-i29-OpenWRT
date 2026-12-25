# Stock web UI vs `/pro/` — feature parity matrix (2026-12-19)

> **Archived on 2026-12-25.** Nothing here is a task or a state. What works on 6.12: [`PRO_UI_AUDIT_6.12.md`](../reference/PRO_UI_AUDIT_6.12.md).

Question answered: **does the Pro console (`/pro/`) expose everything the stock Tenda i29 web UI exposes?**
Answer: **no.** Everyday use is covered and Pro adds a lot the stock UI never had, but a set of advanced settings is
missing. This file is the gap list. It remains relevant as a reference for 6.12 feature parity; the separate M4 router-mode task on the 4.9 Pro stack was discontinued on 2026-12-21.

**Status on the 6.12 image (2026-12-21):** this matrix compares the stock UI with `/pro/` on the 4.9 stack. On the i29, with a 6.12 image started from RAM on 2026-12-20 (`1339c04`), [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md) §18 shows `/pro/` answering (HTTP 200), `getHealth` 10/10 true and 85 of 92 RPCs present, VLAN 802.1Q and the firewall rule working. Not checked there: the gap rows below, one by one, and the RPCs still missing (Issue #55). The table is the state of 2026-12-19: rows G1 to G9 were closed in code the next day (last section). A control-by-control audit on 6.12 is in [PRO_UI_AUDIT_6.12.md](../reference/PRO_UI_AUDIT_6.12.md): **read that page for what works today**. The table below is about Tenda's 4.9 system.

## Method and limit

- Stock side: the 55 page files of the factory image, `www/web/pages/*.html` (read from the live `/rom`, read-only): their
  input/select ids were listed page by page.
- Pro side: `luci-app-i29-pro/usr/libexec/rpcd/i29pro` (the argument names of each setter), `www/pro/index.html`,
  `app.js` and `i18n.js`.
- **This is a static comparison by controls and argument names. It is not a click-through of either UI.** A status marked
  missing means no matching setter or control was found; a status marked covered means a setter with matching
  arguments exists, not that every stock option of that page is reproduced.
- The stock page `hidden.html` and the `cloud_manage` / AC-controller fields are Tenda factory or cloud features,
  removed on purpose.

Legend: ✅ covered · 🟡 partial · ❌ missing · ⛔ removed on purpose.

## Matrix

| Stock page(s) | Stock controls (ids) | Pro | Status | Notes |
|---|---|---|---|---|
| `wizard@ap`, `wizard@bridge` | SSID, security, passwords; bridge: remote AP channel/security | `setWizardDone`, first-run tour | 🟡 | The stock bridge wizard joins a **remote AP** (wireless client/bridge mode). Pro has no wireless client mode (see gap G1) |
| `system_status@ap/bridge`, `wireless_status@ap` | read-only status | Overview, Wi-Fi, Network tabs | ✅ | Pro shows much more (airtime, PPA, thermal, GSWIP) |
| `client_list@ap` | per-SSID station list | Clients tab, client dialog (rename, kick, steer, IDS) | ✅ | |
| `2.4G_radio_setting@ap`, `5G_radio_setting@ap` | `countryCode`, `netMode`, `channel`, `bandwidth`, `extChannel` | `setRadioConfig`: `channel`, `htmode`, `txpower`, `country` | 🟡 | `netMode` (11b/g/n/ax mode) and `extChannel` not exposed |
| `ssid_setting@ap`, `wrl_basic@bridge`, `wrl_basic_5G@bridge` | `ssid`, `ssidEncode`, `secType`, WEP keys, WPA password, **RADIUS** (`radiusIp`, `radiusPort`, `radiusKey`), `maxClientNum`, `tranSpeed` | `setPrimarySsid`: `ssid`, `encryption` (`psk2-aes`, `psk3-mixed-aes`, `psk3-aes`, `none`), `key`, `hidden`, `isolate`, `maxassoc`, `disabled` | 🟡 | No WEP (insecure, dropped on purpose), **no WPA-Enterprise/RADIUS** (G6), no SSID encoding option, no fixed transmit rate |
| `advance_setting@ap` | `clientEn`, `broadcastEn`, `type` | `hidden`, `isolate` per SSID | 🟡 | Semantics of the stock page not confirmed; the two likely map to client isolation and SSID broadcast |
| `wrl_filter@ap`, `wrl_filter@bridge`, `mac_filter@bridge` | allow/deny list, per SSID | `setMacFilter` (`mode`, `macs`, `section`) | ✅ | |
| `radio_optimize@ap` | `beacon`, `fragment`, `rst` (RTS), `dtim`, `rssi`, `prio5gRSSI`, `recieverMode`, `staTimeout` | `setWifiTuning`: `dtim_period`, `bss_transition`; `setBandSteering` | 🟡 | Only DTIM and 802.11v + band steering. Missing: beacon interval, fragmentation, RTS threshold, RSSI thresholds, station timeout, receiver mode (G4) |
| `wrl_advance@bridge` | `sensitivity`, `recieverMode`, `transmission`, `beacon`, `fragment`, `rst`, `dtim`, `LED1..3`, preamble, APSD, TDMA | `setWifiTuning`, `setLed`, `setLedSchedule` | 🟡 | DTIM and LEDs covered; the rest missing (G4) |
| `wmm_setting@ap` | `wmmMode`, `wmmEn`, `noAck`, AP/STA parameter tables | none | ❌ | G3 |
| `load_balance@ap` | group, `start_val`, `diff_val`, `time`, `counts` | `maxassoc` per SSID only | ❌ | Stock balances clients between APs by group; no equivalent (G8) |
| `qos_manager@ap` | per-SSID and per-user up/down rate (`manual_*`, `auto_*`, `bWidth`) | none | ❌ | **The `i29_ratelimit` chain in `rpcd` is the SSH/web brute-force limiter, not QoS.** G2 |
| `bandwidth_controll@bridge` | per-IP bandwidth rules (`addRule`) | none | ❌ | G2 |
| `qvlan_setting@ap`, `lan_vlan@bridge` | `pvid`, `manageVlan`, `lan0`, `lan1`, VLAN list | `setQvlanConfig` | ✅ | |
| `lan@bridge_ap`, `lan_dhcp_client@bridge_ap` | LAN IP / DHCP client | `setLanConfig` (`proto`, `ipaddr`, `netmask`, `gateway`, `dns`) | ✅ | |
| `lan_dhcps@bridge_ap` | DHCP pool `startIP`, `endIP`, `gateway` | none (no pool argument in any setter) | ❌ | G5 |
| `lan_rate@bridge` | LAN port speed/duplex | link state shown in the hardware overview; no setter | ❌ | G9 |
| `mac_clone@bridge` | cloned WAN MAC | none | ❌ | Only matters in a router/WAN setup (G7) |
| `port_forward@bridge` | port-forward rules | none (`setHttpsRedirect` is unrelated) | ❌ | Pro has a router mode but no NAT rule editor (G7) |
| `snmp_setting@ap` | `snmpEn`, name, location, communities | none | ❌ | G3 |
| `uplink_detection@ap` | `hostIp1`, `hostIp2`, `timeInterval` | none | ❌ | G8 |
| `web_timeout@ap` | `timeoutTime` | none | ❌ | G8 |
| `system_time@bridge_ap` | time zone, NTP/manual time | `setSystemSettings.timezone` | 🟡 | NTP servers are displayed read-only (`system.ntp.server`); no setter for them and no manual time |
| `log_setting@ap`, `system_log@bridge_ap` | log type, remote server (`ip`, `port`, `logsnum`) | `getLogs`, `setSystemSettings` (`log_ip`, `log_port`, `log_proto`, `log_size`) | ✅ | |
| `system_password@bridge_ap`, `password`, `login` | admin password | `setRootPassword`, login | ✅ | Pro also has TOTP 2FA and SSH keys |
| `device_maintain@ap/bridge` | reboot, factory reset, backup/restore, firmware upgrade | `rebootSystem`, `createBackup`, `restoreBackup`; firmware: link **"Flash Firmware (LuCI)"** | 🟡 | Reboot, backup and restore are covered. `factoryReset` and the firmware flash (`/cgi-bin/fw-upload`) were added to `/pro/` on 2026-12-20 (see the update below). Hardware button on Tenda's system: held 8 s |
| `custom_reboot@ap` | `rebootType`, `intervalTime`, `rebootTime` | `saveCrontab` | ✅ | |
| `diagnose@ap`, `diagnose@bridge` | ping, packet size/count, rate test | `runDiag`, `startIperf3` | ✅ | |
| `channel_scan@ap`, `spectrum_analysis@ap` | scan table, spectrum chart | `scanRf`, RF Advisor, spectrum survey | 🟡 | Scan is covered; the live spectrum chart of the stock page was not compared |
| `packet_data@ap` | per-band packet counters table | none found | ❌ | Pro has airtime and client counters, not this table (G9) |
| `net_server@bridge` | `netService`, `week` | not identified | ❌ | Purpose of the page not confirmed (looks like a weekly schedule) |
| `deploy_mode@ap` | `deviceName`, AC controller IPs | `setSystemSettings.hostname`, `setDeviceMode` (AP/router) | 🟡 | Device name covered; AC controller addresses are Tenda cloud/AC features |
| `cloud_manage@ap` | `ucloud*` | — | ⛔ | Cloud removed on purpose |
| `hidden.html` | factory/ATE test page | — | ⛔ | Removed on purpose |

## Gap list (to confirm and prioritise with the maintainer)

| # | Gap | Stock page(s) | Weight for home use | Remarks |
|---|---|---|---|---|
| G1 | Wireless client / bridge mode (join a remote AP) | `wizard@bridge` | Medium | Needs `mtlk` station mode; not checked whether the driver allows it alongside an AP |
| G2 | Rate limiting per SSID / per client (QoS) | `qos_manager`, `bandwidth_controll` | **High** | Doable with `tc` / nftables on the bridge; the PPA acceleration path must be checked first (offloaded flows bypass `tc`) |
| G3 | SNMP, WMM | `snmp_setting`, `wmm_setting` | Low | SNMP needs a daemon; WMM parameters are driver-side |
| G4 | Radio tuning: beacon interval, fragmentation, RTS, RSSI thresholds, station timeout, receiver mode | `radio_optimize`, `wrl_advance` | Medium | Several map to `hostapd` / `iw` options, to be tested on the radios |
| G5 | DHCP pool editor (`dnsmasq` range, gateway) | `lan_dhcps` | Medium (router mode) | |
| G6 | WPA-Enterprise / RADIUS | `ssid_setting`, `wrl_basic*` | Low | |
| G7 | Port forwarding, MAC clone | `port_forward`, `mac_clone` | Medium (router mode) | |
| G8 | Uplink detection, web session timeout, client load balancing | `uplink_detection`, `web_timeout`, `load_balance` | Low | |
| G9 | LAN port speed/duplex setter, packet counters table, radio `netMode`, manual time/NTP server, factory reset from the UI | `lan_rate`, `packet_data`, radio pages, `system_time`, `device_maintain` | Low | |

## Corrections to earlier statements in this session

While building this matrix, three earlier statements of the 2026-12-19 conversation were found wrong and are corrected here:

1. "Pro has DTIM, **RTS** and 802.11v": Pro sets only `dtim_period` and `bss_transition`; the RTS hits of a keyword search were substrings of unrelated words.
2. "No firmware upgrade control in Pro": there is a **"Flash Firmware (LuCI)"** link in the backup card.
3. A `ratelimit` match in `rpcd` looked like QoS: it is the SSH/web brute-force limiter (`i29_ratelimit`).

## Feasibility on the stock 4.9.206 system (read-only probe of the live i29, 2026-12-19)

Goal set by the maintainer: **reach full parity, then remove the stock web UI.** Probe results per gap:

| Gap | What the router offers | Cost | Verdict |
|---|---|---|---|
| G4 radio tuning, WMM (G3), preamble, APSD | `/etc/config/wireless` already carries `beacon_int` (100), `fragm_threshold` (2346), `rts_threshold` (2347), `short_preamble`, `short_gi_*`, `atf`, `max_inactivity`, and per-SSID `wmm`, `uapsd`, `isolate`; `iw phy` reports AP-side u-APSD | UCI only, no new binary | **Easy** |
| G9 NTP servers, manual time | `system.ntp.server` (4 pool servers), `system.ntp.enabled`, `ntpd` and `/etc/init.d/sysntpd` present | UCI only | **Easy** |
| G9 LAN port speed/duplex | `ethtool` present; `eth0_4` negotiates 1000 Mb/s full duplex | `ethtool -s` plus persistence | **Easy** (risk: lock-out, needs the 60 s guard) |
| G5 DHCP pool, G7 port forward, MAC clone | `dnsmasq`, `iptables`, UCI `dhcp` / `firewall` / `network` | UCI only; router mode only | **Unverified on 6.12; legacy 4.9 M4 cutover discontinued** |
| G8 uplink detection, web session timeout, client balancing | Shell loop in the health guard; session timeout is in `rpcd`/`uhttpd`; balancing = `maxassoc` plus kick policy | Small code | **Medium** |
| G2 QoS per SSID / client | Kernel has `sch_htb`, `sch_sfq`, `sch_fq`, `sch_tbf`, `sch_hfsc`, `ifb`, `act_police`, `act_mirred`, `cls_u32`; `tc` present; stock ships `/etc/config/qos` and `qos` / `qosd` init scripts (the stock implementation to study) | Code only | **Medium, with one open risk:** `/proc/ppa/api` is active (sessions hooked, `queue_per_port`, `class2prio`), and PPA-offloaded flows can bypass `tc`. Must be measured: apply a limit, run `iperf3`, compare |
| G1 wireless client / bridge mode | `iw phy` lists `managed` and `AP`; **no `wpa_supplicant` on the system** | New package (cross-build) plus driver behaviour untested | **Hard** |
| G3 SNMP | **no `snmpd`** | New package (cross-build) | **Medium cost, low value** |
| G6 WPA-Enterprise (RADIUS) | `hostapd` present; whether this build includes EAP is unknown | To check with `hostapd` strings | **Unknown** |

### Constraint that decides the order: flash space

`/overlay` has about **900 KiB free** (71 % used, down from 1,128 KiB earlier today). Every new package (`wpa_supplicant`, `snmpd`) comes out of that budget. Removing LuCI frees roughly 550–650 KiB, but `Flash Firmware (LuCI)` is today the only firmware-flash path, so LuCI cannot go before a flash path exists in `/pro/` (see `FLASH_LAYOUT_AND_UBOOT_NOTES.md` §6.3 for sizes).

### Proposed waves (each wave = its own branch and PR, CI green, nothing deployed without the maintainer's go)

1. **Wave 1, UCI only, zero new binary:** G4, WMM, G9 (NTP, port speed, time), G5, G7 (router-mode pages), G8. Includes i18n in 4 languages and the RPC wiring checks the CI enforces.
2. **Wave 2, QoS (G2):** study the stock `qos` scripts, prototype with `tc` + `ifb`, measure against PPA on the router with the maintainer's agreement, then ship.
3. **Wave 3, firmware flash from `/pro/`**, so that LuCI can be dropped and the stock UI gap closes completely.
4. **Wave 4, only if flash budget allows:** G1 (needs `wpa_supplicant`), G3 (needs `snmpd`), G6 (EAP check). Likely to wait for the full-firmware rebuild, which gives about 2.8 MiB free instead of 0.9 MiB.

---

## Origin of the OS & LuCI footer

After installing Telnet/SSH and the Pro stack, LuCI displays:

`Powered by LuCI openwrt-19.07 branch (git-22.115.68448-712bc8e) / UGW 19.07.1 r10911-c155900f66 v19.07.1_intel`

- **Stock Tenda i29 V1.0 base (`/rom`):** Intel **UGW `19.07.1`** (`r10911-c155900f66`, `v19.07.1_intel`, target `intel_mips/xrx500`, arch `mips_24kc_nomips16`, `ID_LIKE="lede openwrt"`), a vendor fork of OpenWrt `19.07.1` running Linux `4.9.206` with Tenda's GoAhead web UI and cloud daemons on top. **Tenda ships no LuCI** (`/rom/www/cgi-bin` and `/rom/usr/lib/lua/luci` do not exist).
- **LuCI (`openwrt-19.07` branch, `git-22.115.68448-712bc8e`):** installed into `/overlay` by this toolkit (`packages/luci/luci-base_git-22.115.68448-712bc8e-1_mips_mips32.ipk`, branch `legacy`).

## Exit criterion for removing legacy UIs (maintainer decision, 2026-12-19)

Once `/pro/` reaches **confirmed parity with both the stock Tenda web UI and the installed LuCI views**, remove both legacy UIs and clean up their leftovers.

### Installed LuCI views to match before removing LuCI (live inventory, 2026-12-19)

- **Status:** `index`, `load`, `connections`, `bandwidth`, `routes`, `iptables`, `wireless`, `dmesg`, `syslog`, `processes` (+ overview includes `10_system`, `20_memory`, `30_network`, `40_dhcp`, `50_dsl` *(unused on i29)*, `60_wifi`).
- **Network:** `interfaces`, `wireless`, `dhcp`, `hosts`, `routes`, `switch`, `diagnostics`.
- **Firewall:** `zones`, `rules`, `forwards`, `snats`, `custom`.
- **System:** `system`, `password`, `dropbear`, `sshkeys`, `startup`, `crontab`, `leds`, `mounts`, **`flash`** *(currently the only browser firmware-flash path)*.

## Implementation update (2026-12-20, PR #46 & PR #48)

Delivered in `/pro/` (deployed & verified on i29 V1.0 for PR #46; `/cgi-bin/fw-upload` deployed & tested 405/401/403):

- **G3 (WMM) & G4 (partial):** `setWifiTuning` / `read_wifi_tuning()` now expose `beacon_int`, `rts_threshold`, `fragm_threshold`, `short_preamble`, `max_inactivity`, `wmm`, and `uapsd` (alongside `dtim_period` and `bss_transition`).
- **G2 (partial, QoS `tc tbf`):** `getQosConfig` / `setQosConfig` rate-limit `wlan0.1`/`wlan2.1`/`br-lan` (auto-loading `sch_tbf.ko`, proven live on router→Mac egress `76.33 → 17.65 Mbps`, with PPA bypass warning for bridged flows).
- **G5 (DHCP pool):** `setDhcpPool` + `getExtendedStatus`.
- **G7 (router mode):** `managePortForward` (DNAT) and `setWanMacClone`.
- **G9:** NTP (`ntp_enabled` + up to 4 servers in `setSystemSettings`), LAN port speed (`setLanPortSpeed` via `ethtool`), `conntrack` & `mounts` (`getExtendedStatus`), `factoryReset` (exact `RESET_FACTORY` confirm), and **browser firmware upload/check/flash** (`/cgi-bin/fw-upload` + `checkFirmwareImage` + `applyFirmwareUpgrade`).
- **G6 (WPA-Enterprise / RADIUS):** stock `hostapd` confirmed to contain `EAP-PEAP` (read-only `strings` check); `setRadiusSsid` backend + UI added (not yet tested against a live RADIUS server).
- **G8 (complete config layer):** `setUplinkWatchdog`, `setWebTimeout`, and `setLoadBalance` added.
- **G1 & G3 (complete config layer, external binaries optional):** `setStaBridge` (checks `which wpa_supplicant` cleanly) and `setSnmpConfig` (checks `which snmpd` cleanly) added with UI/i18n/RPC parity without inflating `/overlay`.
- **Note before removing legacy UIs:** UI/config parity is now complete across `G1`–`G9`. Live runtime verification remains pending for RADIUS, `snmpd`/`wpa_supplicant` (only if installed later), and bridged LAN↔Wi-Fi QoS vs PPA.
