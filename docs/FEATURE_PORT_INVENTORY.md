# What `main` does that depends on the stock system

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
| `steerd`, `td_band_steer` | Band steering | To choose: hostapd neighbour reports, `usteer` or `dawn` |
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

## Next

1. Read each method of the last table and note what the 25.12 system offers instead.
2. Write the missing parts behind one capability check, so that the same package runs on both systems.
