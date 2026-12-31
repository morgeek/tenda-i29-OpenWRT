# Wi-Fi firmware assert `APP_FATAL core=0 line=244 file=2 group=34`: what it means (T59)

> **2026-12-22: the cause is found.** The driver never creates the hidden "master VAP" that the firmware expects. The proof and the fix are in sections 7 to 10. The fix `0019` must always go with `0020` ([review](../history/WIFI_VAP_RULES_REVIEW_0019.md)). **Both run on the i29 since 2026-12-22: no assert in 12 h 44, nor since** ([hardware log §30, §33.1](HW_FINDINGS_2026-12-20.md)). The text below was written before.

Date: 2026-12-21. Desk research on `fix/audit-p0` at `c122001`: **nothing here was run on the i29**, and no driver code was changed.
**Continued on 2026-12-22 by T80:** causes, fix and simulation in §7 to §10, not run on the i29 either.
Defect: D2 in [`STATUS.md`](../STATUS.md#closed). Captures: [`HW_FINDINGS_2026-12-20.md`](HW_FINDINGS_2026-12-20.md) §21, §22, §25.

## In short

> **Do not install an image that holds patch `0015` (trial images 8 and 9, #86 and #87): it is withdrawn.** With one SSID per band, the first client would stop the
> firmware (2302/0/71). Patch [`0019`](../../research/kernel-6.12/wave600-gen6b/0019-wave600-gen6b-hidden-master-vap.patch) replaces it.

**One cause for three asserts, read in the firmware and simulated (T80, 2026-12-22), then proven on the i29 the same day.** The firmware wants one "master VAP" per
radio that belongs to that radio and has no client. `wave600_wifi` named VAP 0 of the 5 GHz radio, a real SSID, for both:

- 244/2/34 (core 0): the answers for 2.4 GHz go to 5 GHz ([§7](#7-cause-t80));
- 2302/0/71 and 137/5/33 (core 2): a client comes or goes while the main 5 GHz SSID is the only VAP left ([§8](#8-the-asserts-of-wi-fi-reloads-2302071-and-137533)).

`0019` adds a hidden VAP 7 on each radio, as the stock driver does. Sections 2 to 5 are T59's, kept as written the day before.

**170/18/4, seen once on 2026-12-24, is another fault, with its own cause and patch: [§11](#11-another-assert-170184-t165).**

## 1. Decoding

The firmware ships with a message table, `fw_scd_file.scd`: `S <origin> <group> <file> <line> <text>`. These are the `origin`, `group`,
`file` and `line` fields of `MAC_EVENT_IND`. In the public table of the i29's generation, origin 1, group 34, file 2, line 244 is the
file `ContinuousInterfererDetection.c`: a fatal error of the function that reads the samples, because the driver has not answered.

| Capture | Reading | Confidence |
|---|---|---|
| core 0, line 244, file 2, group 34 (the recurring one) | Interferer detection, no driver response | High: group, file and line all match |
| core 2, line 1031, file 20, group 4 (once, 7 s after a forced recovery) | `HwEvents.c`, probably `HwEventsApbTimeout` (line 1034 in the public build) | Medium: line is 3 off |
| core 2, line 137, file 5, group 33 (once, during `wifi down`) | `Utils_Misc.c`, assert at line 137 | Place good, cause unknown |

The last two are separate defects.

- **Source:** [`prpl-foundation/intel/wave_bin`](https://gitlab.com/prpl-foundation/intel/wave_bin), branch `ugw_8.4.2`, `fw/bin/fw_scd_file.scd`
  (280,090 bytes), firmware `FW_WLAN6.1.1_20200527_184645`.
- **Limit:** the i29 runs a later build, `6.1.1.72` of 2020-12-04 (its table: 279,942 bytes). Test A checks the exact build.
- **Trap:** group numbers differ between versions. In the public 6.1.0 tables group 34 is `UTILS`, in 7.2.300 it is `GROUP_MANAGER`. Do not decode with those.
- `status` and `epc` are filled for a CPU exception, not for an assert: do not interpret them here.

## 2. What the firmware does

Read from an ARC disassembly (Capstone 6) of the public `ap_ram_gen6b_wrx_600b_real_phy.bin` (SHA-256 `4e296a72ed86fae919ecac50df314f2c6a6dd3eae7c459647c6d41262c590aa8`).
`ProcessSamples` is at file offset `0xd6bb4` in the LM0 image, with a second copy in the LM1 image.

1. It does nothing if `SET_CHAN` did not ask for the detection, or if the measured maximum is not above the threshold.
2. First sample above it: it sends `MC_MAN_CONTINUOUS_INTERFERER_IND` (`0x3317` on gen6b, `0x332a` in the driver's numbering) and waits.
3. While it waits, each further sample above the threshold goes into a 32-entry queue.
4. A response takes one entry out and sends it; with an empty queue, the detection is ready again.
5. Queue full: the assert at line 244.

So **one lost response is enough**: the assert comes with the 33rd qualifying sample after it. Prompt responses keep the queue empty.
The initial threshold is **-100 dBm**. The sampling period was not found.

## 3. Stock driver and `wave600_wifi`

| | Stock (`mtlk`, 4.9) | `wave600_wifi` (6.12) |
|---|---|---|
| Detection requested in `SET_CHAN` | Yes | Yes: `p.is_continuous_interferer_detection_needed = 1` in `wave600_send_set_chan()` (`wave600_umi.c`) |
| Threshold (`UM_MAN_SET_INTERFERER_DETECTION_PARAMS_REQ`, `0x0414` on gen6b) | Sent: "Interference detection is activated" in [`dmesg_60s.txt`](../raw/2026-12-14/dmesg_60s.txt). Value not in the log; the public vendor hostapd defaults to -68 dBm | **Never sent**, so -100 dBm |
| Use of the indication | Channel selection, CCA adaptation | None: a `dev_dbg()`, not compiled in (`CONFIG_DYNAMIC_DEBUG` is off) |
| Response | Slot and descriptor given back | The same, by reading `wave600_ipc_process_fifo_ind()` |

The AX50 port once logged these indications and removed the lines as log spam (`bc6fbb5`). Its commits of 2026-12-21 do not touch the detection.

## 4. Hypotheses, most likely first

1. **Too many indications, and one response is lost or late.** At -100 dBm far more samples qualify than at -68. Fits: always the same
   code, always core 0 (2.4 GHz radio, inferred), 11 to 22 min apart, then 2 h 09 min without any.
2. **The firmware never recognises the response.** One indication per firmware start, then the queue fills. Fits the same facts;
   less likely because the response path reads as equivalent to the vendor's.
3. **The host stalls long enough for the queue to fill.** Possible under load; cannot be sized without the sampling period.

Heat, memory, TX power, keys and group frames are unlikely as the direct cause: the code names another subsystem. They could still delay a response.

## 5. Tests

| # | Test | What it settles | Router |
|---|---|---|---|
| A | `grep '^S 1 34 2 244 ' fw_scd_file.scd` on the table extracted from the Tenda firmware (never commit that file) | The decoding, for the exact build | No |
| B | Fake firmware ([`mock/`](../../research/kernel-6.12/wave600-gen6b/mock/README.md)): add the indication, the 32-entry queue, and a dropped or delayed response | The driver's response path, and the workaround | No |
| C | Module that counts indications and responses per radio and prints them, with the time of the last one, at the assert | One indication between two asserts: hypothesis 2. Many: 1 or 3 | 🔌 |
| D | Module with `is_continuous_interferer_detection_needed = 0` | If 244/2/34 disappears over 24 h, the detection is confirmed as the trigger | 🔌 |
| E | Detection on, threshold sent at -68 dBm like the stock system | Clearly fewer asserts: hypothesis 1 | 🔌 |

D makes line 244 unreachable in the code read here, and costs only indications the driver already ignores. It is a workaround: it does
not explain a lost response, which could also affect other messages. One quiet night is not proof, given the 2 h 09 min gap already seen.

## 6. Not covered

- No raw log of the asserts is in the repository; only the excerpts in HW_FINDINGS were available.
- The port's [issue 15](https://github.com/mordesku/openwrt-tp-link-ax50/issues/15) (`APP_FATAL` on the AX50) could not be opened.

## 7. Cause (T80)

Read on 2026-12-22 in the i29's exact firmware (6.1.1.72, `ap_ram_gen6b_wrx_600b_real_phy.bin`, SHA-256
`b27988cf04b396bca66a68ccb17c9db35376b5fcf77a88627f3a088164cf9f9c`), extracted from Tenda's `US_i29V1.0in_V1.0.0.8(1975)`, with GNU objdump 2.43 for ARC.
Offsets are file offsets. LM0 and LM1 are the lower processors of radio 0 (2.4 GHz) and radio 1 (5 GHz), UM is the upper one.

**Test A is done:** the exact table decodes 34/2/244 as in §1. It also confirms `HwEventsApbTimeout` for 4/20/1031 and the assert of `Utils_Misc.c` for 33/5/137.

### The path of one answer

| Step | Where | What it does |
|---|---|---|
| 1 | LM0 `0xd6bb4` | `ProcessSamples` sends its message for the VAP held at `0x10cf0e`, then waits |
| 2 | LM0 `0xd69bc` | That byte is copied at start from word 3 of the card configuration, in shared memory. LM1 takes word 4 |
| 3 | UM `0x43ddc`, `0x5fed4` | Indication `0x3317`. VAP 0..15 becomes radio 1, VAP 16..31 becomes radio 0, VAP minus 16 |
| 4 | Driver | Gives back the slot and the same radio and VAP. Correct |
| 5 | UM `0x5fcb4`, `0x32a94` | Takes radio and VAP **from the descriptor** and makes the firmware's VAP again |
| 6 | UM `0x43dfc`, `0x5a30c` | Sends "answer received" to LM1 if that VAP is below 16, to LM0 otherwise |
| 7 | LM `0xd6b0c` | Tests nothing: ready again, or sends the next queued sample |

So the content of the answer does not matter; the VAP decides who gets it.

### What each driver writes

| Card configuration | Word 3 (radio 0) | Word 4 (radio 1) | Source |
|---|---|---|---|
| Stock, on the i29 | 23 (its VAP 7) | 7 (its VAP 7) | [`dmesg_60s.txt`](../raw/2026-12-14/dmesg_60s.txt) lines 669 to 671 and 712 to 717 |
| `wave600_wifi` before `0015` | **0** | 0 | `wave600_fw_init_chi()`, which said "NOT verified against the stock driver" |
| `0015`, withdrawn | 16 (its VAP 0) | 0 (its VAP 0) | Right radio, but both have clients: §8 |
| With `0019` | 23 (its VAP 7) | 7 (its VAP 7) | As stock |

With 0, LM0 asks in the name of a VAP of radio 1 and LM1 gets the answers. This explains the facts seen on the i29:
**always core 0** (0 was right for radio 1 by luck), a **steady period** (no answer ever arrives, so the crash comes 33 samples after the first),
and nothing with the detection off. 207.75 s / 33 gives one sample every 6.3 s; the period itself was not read in the code.

Hypothesis 2 of §4 was the right one. The threshold is not the cause: it only changes how soon the queue fills.

## 8. The asserts of Wi-Fi reloads: 2302/0/71 and 137/5/33

`TxManager.c` line 2302, on core 2, the upper processor. All offsets below are in UM.

| Where | What it does |
|---|---|
| `0x32cac` | Copies words 3 and 4 of the card configuration to `0x69422` and `0x69423`: the two master VAPs |
| `0x5f148` | VAP added: sets its bit in the list of active VAPs at `0xa15ac`, **unless it is a master VAP** (`0x5f1a2`, `0x5f1aa`) |
| `0x5edf4` | VAP removed: clears its bit, with the same exception. Nothing else writes this list |
| `0x42844` | New station ID: goes through the listed VAPs one by one. **Empty list: assert 2302/0/71** (`0x42866`) |
| `0x428f8` | Station removed: same walk without that test; the search for the first bit (`0x457fc`) then **asserts 137/5/33** |

The first handler is reached from the station ID request (`REQUEST_SID`): the lower processor allocates the ID at `0xdd904`, then message 480 (UM `0x5a7bc`) and message 425 lead there.

With 0 as the master VAP of both radios, the main 5 GHz SSID never enters the list. The main 2.4 GHz SSID hid the fault: it kept the list non-empty.
So the firmware stops when a client joins or leaves 5 GHz **while 2.4 GHz is down**, on a unit with one SSID per band. This fits what was seen:

- 2026-12-22, 09:05, during a Wi-Fi reload: 2302, with `Radio 1 REQUEST_SID IPC failed: -129` (hardware log §29);
- `wifi down` before `rmmod`: 137/5/33 (§26). The driver removes the stations of each SSID as it goes down;
- both with the interferer detection off.

The vendor's public driver says what a master VAP is (`iwlwav-dev`, `ugw_8.4.2`, `59664018b791`): VAP 7 of 8 in dual band (`hw_radio_limits_db`), and in `core.c`
"Master VAP is used as a dummy VAP [...] so that the dummy VAPs will not send beacons". The stock boot log shows it added first on each radio
(`CID-0007` and `CID-0107: UMI_ADD_VAP`).

### The rules for a VAP

Read on 2026-12-22 in the i29's firmware 6.1.1.72, upper processor, by the [review of `0019`](../history/WIFI_VAP_RULES_REVIEW_0019.md). **Read this before you change the order in which a VAP comes or goes.**
The firmware keeps a state per VAP: 0 absent, 3 added, 6 BSS set, 9 active, 12 stopped. Other values are steps before a confirmation.

| Request (gen6b ID) | Handler | Accepted in state | Otherwise | Leads to |
|---|---|---|---|---|
| `ADD_VAP` (`0x0411`) | `0x322d8` | 0 | 602/2/9 | 3 |
| `SET_BSS` (`0x0413`) | `0x325f8` | 3, 9 | 732/2/9 | 6 from 3; stays 9 |
| `SET_WMM_PARAMETERS` (`0x0405`) | `0x3268c` | 6, 9 | 880/2/9 | 9 |
| `STOP_VAP_TRAFFIC` (`0x0410`) | `0x32828` | **9** | **1138/2/9** | 12 |
| `REMOVE_VAP` (`0x0412`) | `0x325bc` | No state check | - | 0 |

- Asserts are line/file/group, core 2.
- **`REMOVE_VAP` lowers a count of VAPs per band without checking it: never send it for a VAP that is absent.**
- The list of active VAPs changes after `SET_WMM_PARAMETERS` and `STOP_VAP_TRAFFIC`, not at `ADD_VAP` and `REMOVE_VAP`. The master VAPs (23 and 7) never enter it.
- `STOP_VAP_TRAFFIC` goes only to a VAP whose `SET_WMM_PARAMETERS` has succeeded, as in Intel's driver. The hidden VAP gets `ADD_VAP` alone, so it leaves by `REMOVE_VAP` alone (`0020`).
- Left, not blocking: `start_ap` that fails while a scan of the same interface runs removes the VAP under the scan. The simulators know this table, but neither the steps before a confirmation nor the lower processors.

## 9. Simulated

The virtual machine of [`iwlwav/vm`](../../research/kernel-6.12/iwlwav/vm) runs the real driver on a simulated chip, which now has the detection and the list of
active VAPs, **written from the reading above**. So it proves what the driver does under these rules, not that the rules were read correctly: only the i29 can.
It already missed the fault of `0015`, because it did not know the second rule then.

| Driver (port + `0001` to `0013`) | 2.4 and 5 GHz up, detection on | 5 GHz alone, a client joins |
|---|---|---|
| No fix (master VAPs 0 and 0) | **244/2/34** on core 0, again after each recovery | **2302/0/71** on core 2, again after each recovery |
| `0015` (16 and 0) | **2302/0/71** as soon as the first client joins | Not run |
| `0019` (23 and 7, hidden VAP added) | No assert, 200 messages and 200 answers on radio 0 | No assert, `wifi down` included |

Samples come every 250 ms instead of about 6.3 s; the detection was off for the run without a fix on 5 GHz alone. These short scenarios end with "no answer from 'Invites'" from the simulated client, also in a control without samples, so this is not
linked to the detection. The full scenario of the CI passes with `0019` (four networks, clients, renames, restarts; 300 messages and 300 answers on each radio), without that message. The four mock configurations of `wave600-gen6b/mock` pass with `0019`. 137/5/33 is in the simulated chip but no run set it off.

## 10. Left open

- **Done since:** both patches run on the i29 since 2026-12-22, and the ten reloads passed ([hardware log §30, §33, §53](HW_FINDINGS_2026-12-20.md)). What was asked for then:
  1. Both bands up, detection **on** (`interferer_detect=1` or no parameter): no 244/2/34 in 30 min, then overnight. It used to come at 280 to 318 s of uptime, then about every 208 s.
  2. `wifi down radio0`, then join 5 GHz with a phone and leave it: no 2302 and no 137. Then `wifi up radio0`.
  3. Five Wi-Fi reloads with clients around: no assert, clients back on both bands.
  - Way back: the previous image, or the rescue system.
- Test 2 on the image **without** `0019` should set off 2302 at will: a cheap check of this whole reading. It crashes the Wi-Fi; end it with a restart.
- The hidden VAP gets no `SET_BSS`, which the vendor sends. No code was found that needs it, but the lower processors also use the master VAP to read a per-VAP hardware table (LM0 `0xfad6c`) and
  in a frame template (LM0 `0xe4582`); neither was studied to the end.
- It leaves 7 SSIDs per radio on the i29. An 8th interface could be created but its access point was refused; `0066` announces seven.
- 207.75 s / 33 gives one sample every 6.3 s; this period was not read in the code.
- Word 1 also differs: the stock driver declares two PCIe links, ours one. Not touched here.
- Why 5 GHz stayed deaf after a recovery inside a reload (D11): explained and corrected since, `0018` with `0026` (§53).
- The other assert, 4/20/1031 (`HwEventsApbTimeout`), is a separate defect.

## 11. Another assert: 170/18/4 (T165)

Seen once on the i29, on 2026-12-24 at 14:32:13, image 14 ([hardware log §42](HW_FINDINGS_2026-12-20.md#42-image-14-a-new-firmware-assert-after-6-h-44-and-a-phone-that-changes-band-2026-12-24-1251-to-1436-local)): `core=0 line=170 file=18 group=4`.
Read the same day in the i29's exact firmware (§7).

**In short: our driver tells the Wi-Fi 6 clients that they may mix several kinds of traffic in one frame. The firmware takes such a frame from nobody, and stops at the first one.** Tenda's driver never says so. Patch
[`0036`](../../research/kernel-6.12/wave600-gen6b/0036-wave600-one-tid-per-frame.patch) no longer does. **On the i29 since image 15: not seen again** ([hardware log §44](HW_FINDINGS_2026-12-20.md)). Left: a call during an upload (E67).

### What it checks

The message table names the file `AutoResponse.c`, line 170: an error about several TIDs in the queue of that block. One block of the chip answers the clients by itself (ACK and BlockAck; its registers start at `0xa083b000`). It puts what it cannot answer
in a queue of 64 errors, which the lower processor empties (LM0 `0xd3820`, LM1 `0x12a820`):

| Entry of the queue | What the firmware does |
|---|---|
| Kind 1 with one of the bits 16 to 18: a frame with several TIDs from a client that may not send it | **Assert 170** |
| Kind 1 with bit 23: a wrong request for a BlockAck | Assert 178 |
| Kind 2: a sequence number out of the window | Counted, nothing else |
| Any other kind | Assert 207 |

The TID is the number that a frame carries for its kind of traffic: background, normal, video, voice. A Wi-Fi 6 client may put several of them in one frame if the access point says that it takes them.

### Who may send one, for this firmware: nobody

The chip itself can take 8. What each client may do is in its record of the station table (212 bytes each, from `0xa032e2e0`; in word 11, bits 0 to 8 say which TIDs, bits 9 to 11 how many). When the driver adds a Wi-Fi 6 client, the
upper processor (UM `0x5a6c0`) takes the several-TIDs bits out of the client's own capabilities, then writes no TID (`0x3e0e4`) and 0 for their number (`0x3e98c`). No other place that writes this number was found.

### Who invites the clients: our driver

| Driver | HE MAC capabilities, in the beacon and in the answer to an association | TIDs in one frame |
|---|---|---|
| Tenda's, for this firmware (its 8 tables) | `05 00 80 12 40 10`, and `18` at the end for 5 GHz | 1 |
| Intel's, release `ugw_8.4.2`, for this chip | The same | 1 |
| `wave600_wifi` up to image 14 | `01 70 8a 12 c4 11` | **8** |
| With `0036` | `01 00 8a 12 44 10` | 1 |
| With `0037` too | `01 00 80 12 40 10` | 1 |

It is in the code of the port, for both bands, since the first image.

### Why at that moment

- `core=0` is the processor of 2.4 GHz (§7), and the device had just joined 2.4 GHz: `hostapd` wrote it at 14:32:12.
- **The order of the two radios is not the cause.** `hostapd` removes a device from the old band because it has come on the other one, so both are always seen together. Read and simulated: added on the new band, then told to leave the
  old one, then removed there. These are two station numbers, on two processors, and no rule of the firmware is broken. The 12 other changes of band of that hour had no assert.
- **Inferred, not proven:** that this device sent such a frame just after it joined. Nothing on the i29 keeps the queue, and the public header of the chip does not name the bits 16 to 18 one by one.

### Simulated

| | Before `0036` | With `0036` |
|---|---|---|
| Fake firmware ([`mock/`](../../research/kernel-6.12/wave600-gen6b/mock/README.md)): the real `hostapd` in Wi-Fi 6 on both bands, a client that changes band and mixes as many kinds of traffic as the beacon allows | 8 on both bands: **170/18/4 on each**, then the recovery | 1 on both: no assert, in the four modes |
| Simulated chip with the whole image ([`iwlwav/vm`](../../research/kernel-6.12/iwlwav/README.md)), the same rule | **170/18/4 as soon as a client is there**, with the same line in `dmesg` as on the i29 (`event=4 core=0 line/cause=170 … file=18 group=4`), and again after each recovery, 27 times until the end of the run | No assert: the client joins the four networks, and the whole scenario passes |

Left: trial **E67** of [the list](../guides/I29_TRIALS.md#on-any-image-nothing-is-cut). The other things that our driver announced and Tenda's does not are gone with `0037` ([the list](TENDA_WIFI_COMMANDS.md#what-the-access-point-announces)).
