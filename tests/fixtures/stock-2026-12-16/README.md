# Readings of Tenda's system, 2026-12-16

The three files that `tests/test_rpcd.lua` reads: the settings of `steerd` (`uci show steerd`), which ask for 802.11r, and the
`/var/run/hostapd-phy0.conf` (2.4 GHz) and `hostapd-phy1.conf` (5 GHz) of the same moment, which do not have it. `/pro/` shows what
`hostapd` has.

Addresses are made up, names of networks are `<ssid>`, keys are `<redacted>`. No new capture here without the same treatment.

The 134 other readings of that day (switch, Wi-Fi, kernel, PPA) are in the same folder of the
[branch `legacy`](https://github.com/morgeek/tenda-i29-OpenWRT/tree/legacy/tests/fixtures/stock-2026-12-16), and their report is
[`LIVE_READONLY_2026-12-16.md`](../../../docs/history/LIVE_READONLY_2026-12-16.md).
