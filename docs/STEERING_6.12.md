# Band steering on Linux 6.12: usteer

Decision of 2026-12-17 (task T29). The stock `steerd` and `td_band_steer` are Tenda programs that only run on its 4.9 system.

| | `usteer` | `DAWN` |
|---|---|---|
| Size in OpenWrt 25.12, before compression | 73 KB | 121 KB, plus `libgcrypt` (864 KB) that nothing else needs |
| Maintained by | OpenWrt | Berlin Open Wireless Lab |
| Made for | One or several access points | A network of access points that vote |
| Needs from the Wi-Fi | hostapd over ubus with 802.11v and 802.11k | The same |

**`usteer`.** There is one access point, and flash is counted.

## How `/pro/` drives it

| Setting in `/pro/` | `usteer` | Effect |
|---|---|---|
| 2.4 GHz threshold | `band_steering_min_snr` | A client at least this strong on 2.4 GHz for two minutes is invited to 5 GHz |
| 5 GHz threshold | `roam_trigger_snr` | A client weaker than this is invited to a better band |
| Difference | `signal_diff_threshold` | How much better the other band must be |
| 802.11v off | `assoc_steering` | No invitations. An association is turned down when the other band hears the client better |

- **Off until switched on**, and `local_mode`: out of the box `usteer` runs, and listens to other access points. It still opens UDP port 16720, and drops what arrives.
- It switches 802.11v and 802.11k on in hostapd by itself, without stopping the Wi-Fi. This is why the image has the full hostapd (`wpad-mbedtls`).
- Both bands need the same SSID name.
- While it runs it fills the 802.11k neighbour list itself: entries added by hand in `/pro/` are replaced.

## The patch

`usteer` sends its band steering invitations with the dialog token 0, which IEEE 802.11 does not allow. `wpa_supplicant`, so Linux and Android, drops them without an answer:
20 invitations sent, none followed. With token 1 the client moves at once. [`research/kernel-6.12/usteer/`](../research/kernel-6.12/usteer/) is the package of OpenWrt 25.12 with
that one-line change. The latest `usteer` (`e6549816`, 2026-12-16) still sends 0. The report is written, **not sent**: [`upstream/usteer-dialog-token.md`](upstream/usteer-dialog-token.md).

## What was tried

[`tests/vm/wifi612_vm.py`](../tests/vm/wifi612_vm.py): OpenWrt 25.12 in a virtual machine, two simulated radios and a client. `/pro/` sets the SSIDs up, steers the client by hand in both directions,
then `usteer` moves it from 2.4 to 5 GHz on its own. Run by hand: it downloads an image and takes about ten minutes. It also found two faults that the fake commands of the other tests hid:
calls to hostapd without arguments were refused, and the extra keys of an SSID were in a file that hostapd may not read.

**Left to see on the board:** the `wave600` driver is FullMAC. Whether it passes 802.11v frames and probe requests to hostapd decides if steering works there.
