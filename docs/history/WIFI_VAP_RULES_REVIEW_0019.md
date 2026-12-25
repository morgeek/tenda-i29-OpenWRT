# Review of patch `0019` (hidden master VAP) and the firmware's rules for a VAP

> **Archived on 2026-12-25.** Nothing here is a task or a state. The firmware's rules are now in [`WIFI_APP_FATAL_ANALYSIS.md`](../reference/WIFI_APP_FATAL_ANALYSIS.md#the-rules-for-a-vap).

Date: 2026-12-22. Review of `0019` as built in trial image 10 (#88, `5470a43`; patch from `agent/T80-interferer-master-vap`).
**Read only: nothing was run on the i29, and nothing here was simulated.**
**Same day:** patch `0020` corrects the points below, see its [review](#follow-up-review-of-the-fix-0020). `0019` must never be installed without it.

## Verdict: do not install trial image 10

`0019` removes the causes found for 244/2/34 and 2302/0/71. But it takes the hidden VAP down with a request the firmware does not accept in that state.
By this reading, **the firmware stops each time a band goes down completely**: Wi-Fi reload, `wifi down`, clean reboot. Expected signature: `APP_FATAL core=2 line=1138 file=2 group=9`.
A crash inside a reload is what came before the deaf 5 GHz of 2026-12-22 (D11).

## The firmware's rules

Read in the i29's firmware 6.1.1.72 (`ap_ram_gen6b_wrx_600b_real_phy.bin`, SHA-256 `b27988cf04b396bca66a68ccb17c9db35376b5fcf77a88627f3a088164cf9f9c`), upper processor.
Offsets are file offsets. The firmware keeps a state per VAP: 0 absent, 3 added, 6 BSS set, 9 active, 12 stopped. Other values are steps before a confirmation.

| Request (gen6b ID) | Handler | Accepted in state | Otherwise | Leads to |
|---|---|---|---|---|
| `ADD_VAP` (`0x0411`) | `0x322d8` | 0 | 602/2/9 | 3 |
| `SET_BSS` (`0x0413`) | `0x325f8` | 3, 9 | 732/2/9 | 6 from 3; stays 9 |
| `SET_WMM_PARAMETERS` (`0x0405`) | `0x3268c` | 6, 9 | 880/2/9 | 9 |
| `STOP_VAP_TRAFFIC` (`0x0410`) | `0x32828` | **9** | **1138/2/9** | 12 |
| `REMOVE_VAP` (`0x0412`) | `0x325bc` | No state check | - | 0 |

- Asserts are line/file/group, core 2, `BSSmanager_VapManager.c` in the firmware's message table.
- `REMOVE_VAP` lowers a count of VAPs per band without checking it: never send it for a VAP that is absent.
- The list of active VAPs (asserts 2302/0/71 and 137/5/33) changes after `SET_WMM_PARAMETERS` and `STOP_VAP_TRAFFIC`, not at `ADD_VAP` and `REMOVE_VAP`. The master VAPs (23 and 7) never enter it.

## Why `0019` breaks them

The hidden VAP gets `ADD_VAP` only, so it stays in state 3. After the last SSID of the radio, `wave600_vap_stop_remove()` sends it `STOP_VAP_TRAFFIC`, then `REMOVE_VAP`.

Other evidence, all consistent:

- The vendor's public driver (`iwlwav-dev` ugw_8.4.2, `core.c`) sends `STOP_VAP_TRAFFIC` only if `SET_WMM_PARAMETERS` succeeded (`vap_in_fw_is_active`).
- Its calibration VAP gets `ADD_VAP`, then `REMOVE_VAP` alone, with status 0 in the stock log ([`dmesg_60s.txt`](../raw/2026-12-14/dmesg_60s.txt), lines 863 to 873).
- `wave600_cal.c` does the same at each start. So removal without a stop is already in use on the i29.

Neither simulator knew this rule when `0019` passed them.

## Proposed changes, for the author of `0019`

1. Remove the hidden VAP with `REMOVE_VAP` alone. The alternative is to follow the stock driver fully: `SET_BSS` and `SET_WMM_PARAMETERS` for it too.
2. In the "firmware is gone" branch of `wave600_vif_remove_fw()`, clear `master_vap_added` only when no VAP of the radio is left. Otherwise an SSID stopped during a recovery can lead to a second `ADD_VAP` (602/2/9).
3. Teach both simulators the table above.

Older than `0019`: a VAP added by a scan and removed before its AP started also gets `STOP_VAP_TRAFFIC` in state 3. A `SET_BSS` sent again after a failed `SET_WMM_PARAMETERS` breaks the 732 rule.

## The rest of `0019`

| Point | Finding (code read unless noted) |
|---|---|
| First client, one or several SSIDs | Good: every real SSID is in the active list before a client can join |
| VAP numbers 23 and 7 | Same as stock (`dmesg_60s.txt`, lines 669 to 671) |
| One SSID removed among several, guest network | Good: the hidden VAP stays |
| Recovery | The hidden VAP is added again before the first SSID; see change 2. `0018` applies on top of `0019` (checked) |
| 32 stations per radio (64 since `0048`) | Unchanged: the hidden VAP takes no station ID |
| Visible or joinable | No beacon, no name, no hostapd interface, so no station ID can be requested for it. The chip may still acknowledge frames sent to its address (assumed) |
| `0010`, `0012`, `0013`, `0014` | No conflict: they only walk the real interfaces |
| `/pro/` and MQTT | Nothing new to list. An 8th SSID on a band can be created but not started |

**Open:** the stock driver also sends `SET_BSS` for its master VAP. No code was found that needs it, but the lower processors were not read to the end.

## Test on the i29, once fixed

**Done on 2026-12-22 and 23, passed**, with `0019` and `0020` together (hardware log §30 to §32).

1. Both bands up, detection on, 30 min: no 244/2/34.
2. `wifi down radio0`, `wifi up radio0`, then the same for `radio1`: no 1138/2/9.
3. Five full reloads, then a client on each band.

## Follow-up: review of the fix `0020`

Patch `0020` (#92, `02988c7`), as built in trial image 11 (#93, `d3a1ee2`). Read only, by the same reviewer.
*(The trial took place on 2026-12-22: no assert in 12 h 44.)* **No defect found that blocks a trial on the i29**, provided the image's CI is green to the end: its kernel job is the only run of the `wave600b.c` scenario.

| Point | Finding |
|---|---|
| Hidden VAP, SSID made by a scan or a CAC | Good: `STOP_VAP_TRAFFIC` only after a successful `SET_WMM_PARAMETERS` |
| `start_ap` fails, first SSID or not, after a CAC or not | Good: only this VAP leaves; the hidden VAP and the radio follow only if it was the last one. The next try starts from state 0 |
| `REMOVE_VAP` in state 6 | No assert found in the modules of the upper processor that react to it. Two per-VAP marks set by `SET_BSS` are cleared by `STOP_VAP_TRAFFIC` only, so they stay. `SET_BSS` sets them again without a check: harmless by this reading |
| Active list in `wave600b.c` | Same as the firmware |
| Patches | `0001` to `0013`, `0019`, `0020` apply in order, then `0018` |

Left, not blocking:

1. `start_ap` fails while a scan of the same interface runs: the VAP is removed under the scan. Abort that scan first, as `stop_ap` does.
2. Without `0018`, an SSID stopped during a recovery, between the `ADD_VAP` of the hidden VAP and that of the first SSID, still makes the driver forget the hidden VAP (602/2/9 later). The window is one request long. `0018` closes it.
3. The simulators do not model the steps before a confirmation, nor the lower processors.

The open point above (`SET_BSS` for the master VAP) is unchanged. The i29 works without it since 2026-12-22.
