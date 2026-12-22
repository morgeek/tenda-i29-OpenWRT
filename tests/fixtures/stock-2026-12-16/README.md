# Stock firmware outputs, 2026-12-16

Raw outputs of read-only commands on a Tenda i29 V1.0 (stock kernel 4.9.206, Pro stack installed), for use as parser
fixtures. Report and interpretation: [`docs/history/LIVE_READONLY_2026-12-16.md`](../../../docs/history/LIVE_READONLY_2026-12-16.md).

## Redaction

- Client MACs and BSSIDs are replaced by **stable fake ones**: `02:00:00:00:00:NN` (clients, card) and
  `02:00:00:aa:00:NN` (BSSIDs). The same device keeps the same fake MAC in every file, so joins between files still work.
- The router's own MAC is replaced by the made-up `58:d9:d5:00:00:20` (Tenda prefix, same in every file). `11:22:33:44:55:66` is a value found in the stock `steerd` config.
- SSIDs are `<ssid>`. Wi-Fi keys, the SAE password, NAS identifiers and the card serial are `<redacted>`.
- Private IPv4 addresses (`192.168.1.x`) are kept.

Do not add a new capture here without the same treatment.

## `1-fixtures/`: what the plugin reads

Named `method__command.txt`, after the method of rpcd `i29pro` or the `i29prod` daemon that uses it. **Output only, no command line.**
`<if>` is the interface in the file name. In `probeStaHe`, `24g` and `5g` are `wlan0.1` and `wlan2.1`.

| File | Command or path |
|---|---|
| `getHardware__interrupts`, `__modules` | `/proc/interrupts`, `/proc/modules` |
| `getHardware__mac_table` | `switch_cli dev=1 GSW_MAC_TABLE_ENTRY_READ` |
| `getHardware__qos_port15` | `switch_cli dev=1 GSW_QOS_PORT_CFG_GET nPortId=15` |
| `getHardware__storm_cfg` | `switch_cli dev=1 GSW_QOS_STORM_CFG_GET` |
| `getRadioAdvanced__radio_info_<if>` | `hostapd_cli -i <if> radio_info` |
| `getRadioAdvanced__vap_measurements_<if>` | `hostapd_cli -i <if> vap_measurements <if>` |
| `getRadioAdvanced__dfs_stats_<if>` | `hostapd_cli -i <if> get_dfs_stats` |
| `getRadioAdvanced__failsafe_chan_<if>` | `hostapd_cli -i <if> get_failsafe_chan` |
| `getStatus__PeerFlowStatus_<if>` | `/proc/net/mtlk/<if>/PeerFlowStatus` |
| `getStatus__mtlk_General_<if>`, `__mtlk_tx_power_<if>` | `/proc/net/mtlk/<if>/General`, `/proc/net/mtlk/<if>/tx_power` |
| `getStatus__iw_dev`, `__iw_<if>_info` | `iw dev`, `iw dev <if> info` |
| `getStatus__station_dump_<if>`, `__survey_<if>` | `iw dev <if> station dump`, `iw dev <if> survey dump` |
| `getStatus__iwlwav_gPVT` | `iw wlan0 iwlwav gPVT` |
| `getStatus__iwlwav_gTemperature_<if>` | `iw <if> iwlwav gTemperature` |
| `getStatus__cpufreq` | `/sys/devices/system/cpu/cpu0/cpufreq/scaling_*`, one `name value` per line (joined by the capture) |
| `getStatus__leds` | `/sys/class/leds/{green,red}_led/{trigger,brightness}` (joined by the capture) |
| `getStatus__ppacmd_status` | `ppacmd status` |
| `getStatus__ppa_api_session` | `/proc/ppa/api/session` |
| `getStatus__ppa_mpe_accel`, `__ppa_mpe_session_count` | `/proc/ppa/mpe/accel`, `/proc/ppa/mpe/session_count` |
| `getStatus__proc_cpuinfo`, `_crypto`, `_meminfo`, `_net_dev`, `_stat` | `/proc/cpuinfo`, `/proc/crypto`, `/proc/meminfo`, `/proc/net/dev`, `/proc/stat` |
| `getStatus__proc_loadavg_uptime` | `/proc/loadavg`, then `/proc/uptime` |
| `getStatus__ratelimit` | `iptables -L i29_ratelimit -n -v -x` |
| `getStatus__rmon_dev1_port15` | `switch_cli dev=1 GSW_RMON_PORT_GET nPortId=15` |
| `getStatus__switch_link_dev<N>_port<P>` | `switch_cli dev=<N> GSW_PORT_LINK_CFG_GET nPortId=<P>` |
| `getSteering__uci_steerd`, `__uci_td_band_steer` | `uci show steerd`, `uci show td_band_steer` |
| `probeStaHe__sta_measurements_*` | `hostapd_cli -i <if> sta_measurements <if> <sta>` |
| `probeStaHe__sta_he_caps_*` | `hostapd_cli -i <if> get_sta_he_caps <sta>` (the station has no HE: error text) |
| `probeStaHe__he_width_set_*` | `hostapd_cli -i <if> get_he_phy_channel_width_set <sta>` (same) |
| `scan__scan_dump_<if>` | `iw dev <if> scan dump` (empty: no scan was started) |
| `steerStation__status_<if>` | `hostapd_cli -i <if> status` |

## `2-gswip/` to `5-ppa/`: hardware inventory

The **first line of each file is its exact command** (`$ ...`); a parser test must skip it. The two
`3-wifi/hostapd-phy*.conf.redacted.txt` files have no such line: they are `/var/run/hostapd-phy0.conf` (2.4 GHz) and
`/var/run/hostapd-phy1.conf` (5 GHz).

| Folder | Source |
|---|---|
| `2-gswip/` | `switch_cli dev=0` (left switch) and `dev=1` (right switch), `*_GET` and `*_READ` only |
| `3-wifi/` | `iw`, `hostapd_cli`, `/proc/net/mtlk`, generated hostapd configs, versions |
| `4-kernel/` | `/proc`, `/sys`, sysctl, modules, watchdog |
| `5-ppa/` | `ppacmd get*`, `/proc/ppa` |
