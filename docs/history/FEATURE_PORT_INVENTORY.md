# What `main` does that depends on the stock system

> **History (2026-12-21):** first inventory of 2026-12-15 of what `main` does that depends on the stock system; feature status now lives in [FEATURES_6.12_PLAN.md](../reference/FEATURES_6.12_PLAN.md). Current state: [STATUS.md](../STATUS.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

First inventory for the Linux 6.x image (2026-12-15). Goal: know what must be rewritten so that the new OS keeps the features of `main`
([`ROADMAP.md`](ROADMAP.md), *Distance to the goal*).

> **Method and limit.** Text search over `rpcd/i29pro`, following its local helper functions, for the names of Intel, Tenda and
> iptables interfaces. It finds dependencies by name only. A method listed as free may still rely on a stock UCI layout or on the
> output of a stock command: each one must be read and tested before it is called portable.

## `/pro/` back end (`rpcd/i29pro`): 68 methods

### No dependency found: 32

`createBackup`, `getAuditLog`, `getConfigDiff`, `getDmesg`, `getLogs`, `getNetworkOverview`, `getProcesses`, `getTotpStatus`, `manageFleetPeers`, `manageNdr`, `manageSshKey`, `manageTotp`, `pollFleetPeers`, `rebootSystem`, `reclaimApModules`, `restoreBackup`, `runAcmeRenew`, `runDiag`, `saveConfigBaseline`, `saveCrontab`, `sendWol`, `setAcmeConfig`, `setButtonAction`, `setCpuProfile`, `setLed`, `setLedSchedule`, `setMetricsToken`, `setRootPassword`, `setSystemSettings`, `setWebhookUrl`, `setWifiSchedule`, `setWizardDone`

### Through the Config Guard: 14

They share one helper, `do_config_guard`, which saves and restores the `vlan`, `steerd` and `td_band_steer` configurations and resets
`ebtables`. Port this helper once.

- No other dependency found (12): `configGuard`, `configureGuestSsid`, `setDeviceMode`, `setHttpsRedirect`, `setIpv6Config`, `setLanConfig`, `setLanDns`, `setMacFilter`, `setPrimarySsid`, `setRadioConfig`, `setWifiTuning`, `uploadTlsCert`
- Also on their own (2): `setBandSteering`, `setQvlanConfig`

Several write stock settings (`wireless` sections named `radio0`/`radio2`, `vlan`): these need their OpenWrt 25.12 equivalents too.

### Own dependency: 22

| Method | Depends on |
|---|---|
| `auditClientsHe` | mtlk / iwlwav |
| `csaSwitchChannel` | mtlk / iwlwav |
| `getFastStatus` | mtlk / iwlwav, PPA, switch_cli, Tenda steering, thermal |
| `getFirewallOverview` | iptables / ebtables / fw3 |
| `getHardwareOverview` | mtlk / iwlwav, switch_cli, thermal |
| `getHealth` | mtlk / iwlwav, PPA, switch_cli, Tenda steering, thermal, iptables / ebtables / fw3 |
| `getRadioAdvanced` | mtlk / iwlwav |
| `getRoamingEvents` | mtlk / iwlwav |
| `getStaDetails` | mtlk / iwlwav |
| `getStatus` | mtlk / iwlwav, PPA, switch_cli, Tenda steering, thermal, iptables / ebtables / fw3 |
| `getSystemOverview` | mtlk / iwlwav, Tenda steering, thermal, iptables / ebtables / fw3 |
| `kickStation` | mtlk / iwlwav |
| `manageKnownMacs` | mtlk / iwlwav |
| `manageMultiPsk` | mtlk / iwlwav, Tenda steering, iptables / ebtables / fw3 |
| `manageNeighbors` | mtlk / iwlwav |
| `managePausedMacs` | iptables / ebtables / fw3 |
| `scanRf` | mtlk / iwlwav |
| `serviceAction` | Tenda steering, thermal |
| `setStormControl` | switch_cli |
| `setTxPowerLimit` | mtlk / iwlwav |
| `startIperf3` | Tenda steering, thermal |
| `steerStation` | mtlk / iwlwav |

### What each dependency becomes

| Stock interface | Used for | On the 6.12 port |
|---|---|---|
| `mtlk`, `iwlwav` tools, `hostapd_cli` of the stock hostapd | Radio state, station details, steering, channel switch, TX limit | `nl80211` and the upstream hostapd. Channel switch: the driver does not announce it yet |
| `/proc/ppa`, `ppacmd` | Offload counters | PAE sessions through nftables flow offload. No counters exposed yet, to check |
| `switch_cli`, `/dev/switch_api` | Ports, RMON, storm control, VLAN | DSA: `ethtool -S`, `bridge vlan`, `tc` |
| `steerd`, `td_band_steer` | Band steering | `usteer` chosen ([STEERING_6.12.md](../reference/STEERING_6.12.md)), with hostapd neighbour reports |
| `gPVT`, `gTemperature`, `limitTemperature.sh` | Temperatures, thermal protection | `hwmon` (`grx500`, `wave600`) exists. **The thermal protection must be rebuilt** before long runs |
| `iptables`, `ebtables`, fw3 | Rate limits, client pause, isolation | fw4 / nftables |
| LuCI 22.03 (Lua), `rpcd` Lua plugin | The UI and this back end | LuCI of 25.12 needs ucode. Keep Lua for the plugin or port it |

## `i29prod` (C daemon)

| Stock interface | Places in `i29prod.c` |
|---|---|
| `/proc/net/mtlk/<if>/General`, `PeerFlowStatus` | 2 |
| `/proc/ppa/api/session`, `/proc/ppa/mpe/session_count`, `/proc/ppa/mpe/accel` | 3 |
| `/dev/switch_api/0` and `/1` (ioctl) | 1 reader |
| `iwlwav` temperature, `gTemperature` | radio sensors |
| `steerd`, `limitTemperature.sh` | process health |

Portable as they are: station polling (`nl80211`), the ARP and DHCP sniffers (classic socket filters, kept in the trimmed kernel),
`rtnetlink`, `/proc/stat`, `/proc/meminfo`, `/proc/net/*`. The kernel is built with `PROC_STRIPPED` off for this reason.

## Port of the 22 methods (2026-12-16)

Done in `rpcd/i29pro` behind one platform check (`detect_platform()`, top of the file): **stock** keeps every command it ran
before, **owrt** is the 6.12 image. `/pro/` keeps seeing the stock names (`wlan0.1`, `wlan2.1`, `wlan0.2`, `wlan2.2`, netdev key
`eth1` for LAN0); on 6.12 the plugin maps them to the real interfaces through the wireless section names `radio0_0`...
(`research/kernel-6.12/files/usr/libexec/i29-wifi-compat` gives those names to OpenWrt's config).

Tested off the router by [`tests/integration/rpcd_port612_it.sh`](../../tests/integration/rpcd_port612_it.sh): on the stock outputs of
2026-12-16 the 22 methods answer and run exactly what they did before the port (golden files recorded with the old plugin); on a
fake OpenWrt 25.12 (ubus, nl80211, sysfs, nftables) 37 checks pass; the nftables rules pass the real `nft -c`. Nothing ran on an i29.

| Method | On 6.12 | Left to check on the board |
|---|---|---|
| `getStatus`, `getFastStatus`, `getHealth` | Ports from DSA sysfs (`lan0`, `lan1`), temperatures from the `wave600` hwmon sensors matched to the band through the PCIe path, offload counted from conntrack (`[HW_OFFLOAD]`), fw4 counters. Health: offload only in router mode, steering daemon only when enabled, `i29-thermal` instead of `limitTemperature.sh`, procd instead of `ap_watchdog.sh` | Sensor names and paths of the real driver |
| `getHardwareOverview` | MAC table from `/sys/class/net/br-lan/brforward` (DSA learns nothing on its own), storm state from nftables, `crypto_safexcel` | |
| `getSystemOverview`, `serviceAction` | Protected services also list `wpad`, `i29-thermal`, `i29-confirm`, `ubus` | |
| `getFirewallOverview` | `nft list chain inet fw4 i29_ratelimit` / `syn_flood` | |
| `getRadioAdvanced` | `iw` info, survey (noise, busy time), configured antennas, `DFS-RADAR-DETECTED` from the log. Vendor-only counters (aggregation, ACK failures, failsafe channel) are 0 | Whether the driver fills the survey |
| `getRoamingEvents` | hostapd events of the real interface, shown under the slot name. Upstream hostapd logs no signal strength | |
| `getStaDetails`, `auditClientsHe` | `iw station get` (rates, NSS, width, HE) + hostapd ubus flags (`he`, `mfp`). Key management from the SSID's encryption (`sae-mixed`: MFP means WPA3). No HE 160 MHz capability bit: inferred from the width in use | What `wave600` reports in `station get` |
| `scanRf` | Same `iw` scan on the real interface | Whether a FullMAC scan works while beaconing |
| `kickStation` | `ubus call hostapd.<if> del_client` (no `hostapd_cli` in the image) | |
| `steerStation` | `bss_transition_request` through ubus, target from `iw dev` | |
| `csaSwitchChannel` | **Refused** while the driver does not announce channel switching (`iw phy` lacks `channel_switch`); then `switch_chan` through ubus | Driver work: `WIPHY_FLAG_HAS_CHANNEL_SWITCH` |
| `setTxPowerLimit` | `iw phy <phy> set txpower`, and `wireless.radioN.txpower` so that a Wi-Fi reload keeps it | Whether the driver applies it |
| `setStormControl` | nftables bridge rule, 10 Mbit/s per class (GSWIP meters are not reachable through DSA) | CPU cost on the board |
| `managePausedMacs` | nftables bridge set `i29_pause` instead of ebtables (`kmod-nft-bridge`, added to the image) | |
| `manageNeighbors` | `rrm_nr_set` through ubus, one list per SSID | |
| `manageKnownMacs` | Stations of every running SSID | |
| `manageMultiPsk` | `wifi-station` sections: hostapd, in its jail, cannot read `/etc/hostapd.psk.*` | That a reload keeps the clients connected, as it does on simulated radios |
| `setBandSteering` | `usteer` ([`STEERING_6.12.md`](../reference/STEERING_6.12.md)) | Whether the driver passes 802.11v frames and probe requests |
| `startIperf3` | No change needed | |

`i29prod` 2.8.0 is ported the same way (2026-12-17): same platform check, same names, DSA sockets and cable drops, hwmon temperatures matched by PCIe
device, conntrack offload counts, fw4 rate limits, channel load from the survey. What 6.12 does not count (airtime per client, SNR, probe answers,
disconnections) is left out of the answer, not shown as 0.

### Settings behind the Config Guard (T30, 2026-12-17)

`/pro/` keeps the stock values; the plugin translates them when it writes and when it reads. Written as they are, several would have left the
i29 without Wi-Fi on 6.12.

| Setting | Stock | 25.12 |
|---|---|---|
| Encryption | `psk2-aes`, `psk3-mixed-aes`, `psk3-aes` | `psk2+ccmp`, `sae-mixed`, `sae`. Unknown names give an SSID without a key |
| Channel width | `VHT80`, `auto` | `HE80`; `auto` = 20 MHz at 2.4 GHz, 80 MHz at 5 GHz |
| MAC filter | `macfilter_en`, `Disabled` | `macfilter` = `allow` or `deny`, absent otherwise. Any other value is refused and the radio stays off |
| 802.11v | `bss_transition` | Same, but needs the full hostapd: the image now has `wpad-mbedtls` instead of `wpad-basic-openssl`, which also removes OpenSSL (6.5 MB before compression) |
| Guest SSIDs | Sections always there | Created when first used |
| VLANs | `eth1.N` and `ebtables` by `qvlan.sh` | VLAN-aware bridge: `bridge-vlan` per VLAN, `lan` on the management VLAN, one interface per VLAN of an SSID |
| IPv6 | Options of `lan` | Interface `lan6` on top of `lan` |
| Router mode | `setDeviceMode` | Refused: the i29 stays an access point |
| DHCP server | Off in access point mode | Same, and off from the first boot: OpenWrt would serve addresses on the home network as soon as `lan` has a fixed one |
| Backups | | Marked with their system (`/etc/i29pro_platform`); one system refuses the other's |

Tested with OpenWrt's own programs: schema and generator of `wifi-scripts`, `hostapd` reading the file, `netifd` on a real bridge, VLAN table read back.
On the stock side, 20 recorded cases give the same answers and the same commands as before. **Left to check on the board:** VLANs and 160 MHz through the real drivers.

## Next

1. ~~`i29prod`~~: done.
2. ~~Band steering~~: done.
3. ~~The 14 Config Guard methods~~: done.
