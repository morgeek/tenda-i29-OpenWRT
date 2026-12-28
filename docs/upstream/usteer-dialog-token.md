# Report for the usteer developers: not sent yet

Written on 2026-12-17, for <https://github.com/openwrt/usteer/issues/new>. The maintainer decides whether to send it. Once it is, put the issue number in
[`STEERING_6.12.md`](../reference/STEERING_6.12.md). No earlier report was found; issue 27 is a different problem.

**Title:** `band_steering: BTM requests use dialog token 0, wpa_supplicant drops them without an answer`

---

## Problem

`usteer_band_steering_perform_steer()` sends its BSS Transition Management requests with dialog token 0. IEEE 802.11 requires a nonzero dialog token in a BTM request, and wpa_supplicant discards a request with token 0 before it looks at the candidates (`ieee802_11_rx_bss_trans_mgmt_req()` in `wpa_supplicant/wnm_sta.c`):

```c
if (!wpa_s->wnm_dialog_token) {
	wpa_printf(MSG_DEBUG, "WNM: Invalid dialog token");
	goto reset;
}
```

The client does not move and sends no response. On `1d6524c6`, band steering has no effect on clients that use wpa_supplicant. On master, with the default `aggressiveness` of 3, they are disconnected after `roam_kick_delay` instead of moving. The message is only visible at debug level.

Only band steering is affected: the roaming requests in `policy.c` already use token 1. When the field is absent, hostapd's `bss_transition_request` ubus method also defaults to 1.

## Affected versions

- Tested: `1d6524c6`, as packaged in OpenWrt 25.12.0.
- Tested: current master (`e6549816`), which still passes 0 in both calls in `band_steering.c`.

On master, with `aggressiveness >= 2` (the default is 3), `kick_time` is set along with the request. In the test the client ignored the request, was disconnected 10 s later (reason 2), and joined the 5 GHz AP 17 s after the request. With token 1 it moved within the same second, without a disconnection. With an `aggressiveness` below 2 there is no kick, so from the code nothing would happen; I have not tested that case.

## How to reproduce

I used OpenWrt 25.12.0 x86-64 in a VM with `mac80211_hwsim`, `wpad-mbedtls` on the AP side, and wpa_supplicant from the same package as the client.

1. Set up a 2.4 GHz and a 5 GHz AP with the same SSID.
2. Connect a client to the 2.4 GHz AP, with a signal above `band_steering_min_snr`.
3. Enable usteer. I shortened `band_steering_interval` to 8000 and `roam_trigger_interval` to 4000.

`ubus monitor` shows the requests going out:

```
"method":"bss_transition_request","data":{"addr":"02:00:00:00:02:00","dialog_token":0,"disassociation_imminent":false,"abridged":false,"validity_period":100,"neighbors":["020000000100ef5900008024090603022a00"]}
```

`bss_transition_request_tx` in hostapd's `get_status` keeps increasing, but the client stays on 2.4 GHz.

Sending a similar request by hand with a nonzero token (and `abridged` set to true) moves the client to 5 GHz within seconds:

```sh
ubus call hostapd.phy0-ap0 bss_transition_request '{"addr":"02:00:00:00:02:00","dialog_token":1,"disassociation_imminent":false,"abridged":true,"validity_period":100,"neighbors":["020000000100ef5900008024090603022a00"]}'
```

## Suggested fix

Use token 1, as the roaming code does. Against master:

```diff
--- a/band_steering.c
+++ b/band_steering.c
@@ -130,9 +130,9 @@
 					disassoc_timer = (si->kick_time - current_time) / usteer_local_node_get_beacon_interval(ln);
 				else
 					disassoc_timer = 0;
-				usteer_ubus_band_steering_request(si, 0, true, disassoc_timer, true, validity_period);
+				usteer_ubus_band_steering_request(si, 1, true, disassoc_timer, true, validity_period);
 			} else
-				usteer_ubus_band_steering_request(si, 0, false, 0, true, validity_period);
+				usteer_ubus_band_steering_request(si, 1, false, 0, true, validity_period);
 		}
 
 		si->band_steering.below_snr = false;
```

I tested the equivalent one-line change on `1d6524c6`, where the token is set in `ubus.c`. With only that change, usteer moves the client from 2.4 to 5 GHz by itself. The patch above was built and tested on master (`e6549816`) in the same way.

## Related

#27 is a separate problem: usteer does not record BTM responses. Because of it, `connected_clients` shows `status-code: 0, age: 0` in both cases, so it does not help to diagnose this one.

## Not tested

Only simulated radios and one wpa_supplicant client. Android also uses wpa_supplicant, so it is probably affected, but I have not checked a real device.
