# Band steering on Linux 6.12: usteer

Decision of 2026-12-17 (task T29). The stock `steerd` and `td_band_steer` are Tenda programs that only run on its 4.9 system.

Status: **it works between the two bands of the i29** since 2026-12-24 (hardware log [§41, §42](HW_FINDINGS_2026-12-20.md)). Between two access points: not tried. The thresholds are on trial (T163 in the [plan](../PLAN.md)): with -67 dBm for 2.4 GHz a device went back and forth.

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
| 5 GHz threshold | `roam_trigger_snr` | A client weaker than this is invited to a better band. **On both bands**, in spite of its name |
| Difference | `signal_diff_threshold` | How much better the other band must be |
| 802.11v off | `assoc_steering` | No invitations. An association is turned down when the other band hears the client better |

- **Off by default.** The image includes `usteer`, but its UCI configuration starts with `enabled=0`, so the daemon does not run until `/pro/` enables band steering. `/pro/` sets `local_mode=1`; this keeps steering local to the i29 instead of exchanging peer state with other access points. When enabled, `usteer` may still bind UDP port 16720, but `local_mode` suppresses that peer exchange. The default and the first-start behavior are recorded in [`92-i29-steering`](../../research/kernel-6.12/files/etc/uci-defaults/92-i29-steering) and [`wifi612_vm.py`](../../tests/vm/wifi612_vm.py).
- It switches 802.11v and 802.11k on in hostapd by itself, without stopping the Wi-Fi. This is why the image has the full hostapd (`wpad-mbedtls`).
- Both bands need the same SSID name.
- While it runs, `usteer` rebuilds hostapd's 802.11k neighbour lists from the local and learned BSS information. The entries typed in `/pro/` do not reach the devices while `usteer` is active: the page says so (T176), keeps them, and they are used again within five minutes once steering is off.

## The patch

The OpenWrt 25.12 package in this repository is pinned to source commit `1d6524c6` ([`Makefile`](../../research/kernel-6.12/usteer/Makefile)). Its band-steering BSS Transition Management requests use dialog token 0; `wpa_supplicant` clients ignored 20 such requests in the VM. The upstream `master` source checked on 2026-12-21 still passes token 0 in `band_steering.c` ([upstream source](https://github.com/openwrt/usteer/blob/master/band_steering.c)). Patch `100` changes it to token 1; with that patch the client moves. The report is written, **not sent**: [`upstream/usteer-dialog-token.md`](../upstream/usteer-dialog-token.md).

## What was tried

[`tests/vm/wifi612_vm.py`](../../tests/vm/wifi612_vm.py): OpenWrt 25.12 in a virtual machine, two simulated radios and a client. `/pro/` sets the SSIDs up and steers the client by hand in both directions. With the patched `usteerd` (`--usteerd`), `usteer` then moves it from 2.4 to 5 GHz on its own; without the patched binary, the test confirms the client ignores the token-0 request. Run by hand: it downloads an image and takes about ten minutes. It also found two faults that the fake commands of the other tests hid:
calls to hostapd without arguments were refused, and the extra keys of an SSID were in a file that hostapd may not read.

**On the board:** the driver passes the 802.11v frames and the probe requests to `hostapd`; a client was invited, accepted and moved (§41).
