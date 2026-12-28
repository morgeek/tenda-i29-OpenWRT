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
| Invite from 2.4 to 5 GHz, -60 dBm | `band_steering_min_snr` | A client at least this strong on 2.4 GHz for two minutes is invited to 5 GHz |
| Weak on either band, -85 dBm | `roam_trigger_snr` | A client weaker than this is invited to a better band. **On both bands** |
| The other band is better by, 7 dB | `signal_diff_threshold` | How much better the other band must be |

- **The texts and the values are those of T197** (2026-12-25). Before, the page kept Tenda's words ("5 GHz threshold") and proposed -67 and -75, with which devices went back and forth ([§41, §42](HW_FINDINGS_2026-12-20.md)). An i29 where steering
  was never switched on takes the new values at its next upgrade; values that somebody chose stay.
- **802.11v is no longer a choice.** Without it there is nobody to invite: the box made `usteer` turn associations down instead (`assoc_steering`, [below](#a-phone-that-refuses-the-invitations-do-not-refuse-it-in-return)). `/pro/` never
  sets that now, and an upgrade turns it into invitations.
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

## A phone that refuses the invitations: do not refuse it in return

Opinion asked by W20, written on 2026-12-25 (T196). Read in the source of `usteer` and in the hardware log. The case: a phone at 2 m, on 2.4 GHz, answered eight invitations with `status_code` 1, and
was on 5 GHz 5 s after it had been refused on 2.4 GHz by hand ([§46](HW_FINDINGS_2026-12-20.md)).

**Advice: do not write an automatic refusal.**

- **The gain is one phone.** Of the 17 devices of the house, one is known to refuse with 1. Of the others that do not follow, two accept and never move, one answers 7 (no network that suits it): probably devices
  without 5 GHz, for which a refusal brings nothing.
- **The cost is a cut**, of about 5 s that time, for a device that has said no and may be in a call. How other phones take it is not known: one that counts a failed connection may stay away from the network.
- **A device that sees 2.4 GHz only** would lose its network for as long as the refusal lasts. Only one condition protects it: it was *heard* on 5 GHz a moment ago. Without it, a printer or an ESP32 is cut off.
- **`usteer` has decided the same:** when a device answers anything but 0, it cancels the disconnection that it had planned (`usteer_handle_bss_tm_response`).

**`assoc_steering` is not a way round**, though it needs no code: it turns an association down when the other band heard the device better by more than the *Difference*, whichever band that is. 5 GHz often arrives 15 to 20 dB
weaker here (§41), so it would mostly turn devices down **on 5 GHz**, and it has no limit of tries: `max_retry_band` only changes the message of the log.
Tried in the virtual machine (T197): a client heard at -42 dBm on 2.4 GHz and -65 on 5 GHz, which asks for 5 GHz, is refused four times in 12 s, in three tries out of three, for as long as it asks. With `assoc_steering` 0 it joins at once.

**The invitation that comes back every two minutes** to a device that accepts and never moves (34 in 70 minutes, §41) costs one frame each time: leave it. If it ever has to be spaced out, `band_steering_interval` does it for all devices.

**The beacon reports that come back empty** (§42): `usteer` always asks for the American classes of channels, 1 and 12 (`usteer_ubus_trigger_client_scan`). A phone sold in Europe may not answer for them. Read in the source, not tried;
it only matters for a device under the "weak" threshold.

**What to do instead:** choose 5 GHz once on the phone itself, or forget the network there and join it again near the i29. If several phones do the same one day, the rule to try, off by default, would be: three answers 1 within ten
minutes, heard on 5 GHz at -60 dBm or better in the last 30 s, already seen connected on 5 GHz, one refusal of 10 s at most, once a day for each device.
