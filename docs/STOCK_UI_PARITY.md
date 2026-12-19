# Stock web UI vs `/pro/` — feature parity matrix (2026-12-19)

Question answered: **does the Pro console (`/pro/`) expose everything the stock Tenda i29 web UI exposes?**
Answer: **no.** Everyday use is covered and Pro adds a lot the stock UI never had, but a set of advanced settings is
missing. This file is the gap list.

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
| `device_maintain@ap/bridge` | reboot, factory reset, backup/restore, firmware upgrade | `rebootSystem`, `createBackup`, `restoreBackup`; firmware: link **"Flash Firmware (LuCI)"** | 🟡 | Reboot, backup and restore are covered. **No factory-reset action in `/pro/`** (only the hardware button, held 5 s). The firmware flash is done in LuCI, not in `/pro/` |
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
