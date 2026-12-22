# Wi-Fi firmware assert `APP_FATAL core=0 line=244 file=2 group=34`: what it means (T59)

Date: 2026-12-21. Desk research on `fix/audit-p0` at `c122001`: **nothing here was run on the i29**, and no driver code was changed.
**Continued on 2026-12-22 by T80:** cause, fix and simulation in [§7](#7-cause-t80), not run on the i29 either.
Defect: D2 in [`STABILITY_STATUS.md`](STABILITY_STATUS.md). Captures: [`HW_FINDINGS_2026-12-20.md`](HW_FINDINGS_2026-12-20.md) §21, §22, §25.

## In short

> **WITHDRAWN on 2026-12-22: do not install an image that holds patch `0015` (trial image 8, #86).** The cause below stands, the values 16 and 0 do not.
> The upper processor leaves both master VAPs out of its list of active VAPs (`0xa15ac`: UM `0x5f1a2`, `0x5ee8c`), and a station request with that
> list empty is the assert 2302 / group 71 (UM `0x42866`). With 16 and 0 and one SSID per band, both real VAPs are left out: **the first client would stop the
> firmware**. The stock driver gives a hidden VAP without clients (23 and 7). Read in the firmware, not run. The simulated chip does not know this rule, which is why every
> simulated test passed.

**Cause found by reading (T80, 2026-12-22), not yet tried on the i29:** `wave600_wifi` gives the firmware a wrong "master VAP" for
radio 0. The driver does answer each indication, but the firmware hands the answer to the other radio. Radio 0 then waits
for ever, fills its queue of 32 and stops on purpose. Patch `0015` was
meant to fix it and is withdrawn (above). See [§7](#7-cause-t80). Sections 2 to 5 are T59's, kept as
written the day before.

## 1. Decoding

The firmware ships with a message table, `fw_scd_file.scd`: `S <origin> <group> <file> <line> <text>`. These are the `origin`, `group`,
`file` and `line` fields of `MAC_EVENT_IND`. In the public table of the i29's generation:

```text
S 1 34 2 244 Fatal Error in file: "ContinuousInterfererDetection.c"; Fatal Print: [ContinuousInterfererDetection_ProcessSamples], we do not get driver response
```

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
| Threshold (`UM_MAN_SET_INTERFERER_DETECTION_PARAMS_REQ`, `0x0414` on gen6b) | Sent: "Interference detection is activated" in [`dmesg_60s.txt`](raw/2026-12-14/dmesg_60s.txt). Value not in the log; the public vendor hostapd defaults to -68 dBm | **Never sent**, so -100 dBm |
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
| B | Fake firmware ([`mock/`](../research/kernel-6.12/wave600-gen6b/mock/README.md)): add the indication, the 32-entry queue, and a dropped or delayed response | The driver's response path, and the workaround | No |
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
| Stock, on the i29 | 23 (its VAP 7) | 7 (its VAP 7) | [`dmesg_60s.txt`](raw/2026-12-14/dmesg_60s.txt) lines 669 to 671 and 712 to 717 |
| `wave600_wifi` before `0015` | **0** | 0 | `wave600_fw_init_chi()`, which said "NOT verified against the stock driver" |
| With `0015` | 16 (its VAP 0) | 0 (its VAP 0) | |

With 0, LM0 asks in the name of a VAP of radio 1 and LM1 gets the answers. This explains the facts seen on the i29:
**always core 0** (0 was right for radio 1 by luck), a **steady period** (no answer ever arrives, so the crash comes 33 samples after the first),
and nothing with the detection off. 207.75 s / 33 gives one sample every 6.3 s; the period itself was not read in the code.

Hypothesis 2 of §4 was the right one. The threshold is not the cause: it only changes how soon the queue fills.

### Simulated

The virtual machine of [`iwlwav/vm`](../research/kernel-6.12/iwlwav/vm) runs the real driver on a simulated chip, which now has this detection,
**written from the reading above**. So it proves what the driver writes and answers, and that this is enough to cause the assert under these rules.
It does not prove that the rules were read correctly: only the i29 can.

| Driver (port + `0001` to `0013`) | Sample period | Result |
|---|---|---|
| without `0015` | 250 ms | **244/2/34 on core 0** about 9 s after each start, again after each recovery. Radio 0: 1 message, 0 answers. Radio 1: 33 messages, 34 answers |
| with `0015` | 250 ms | No assert. Radio 0: 200 messages, 200 answers. Radio 1: 100 and 100 at the same check. Queues empty |
| without `0015`, detection silent | none | No assert (control) |
| with `0015`, full scenario of the CI | 1 s | Pass: four networks, clients, renames, restarts |

The first three rows use a cut-down scenario (both radios up, 45 s). Its simulated client gets "no answer from 'Invites'", with `0015` and in the
control without samples alike, so this is not linked to the detection; the full scenario has no such message.
The mock scenarios of `wave600-gen6b/mock` pass with
`0015` in their four configurations. The simulated detection stays on in the CI (`WAVE_INTERF_MS`, 1 s by default), so this fault cannot come back unseen.

### Left open

- **Not run on the i29.** Test: image or module with `0015`, detection **on** (`interferer_detect=1` or no parameter), both bands up. The crash used to come
  about 208 s after the last one, and at 280 to 318 s of uptime. No 244/2/34 in 30 min confirms the fix; then leave it on overnight.
- The same byte serves other messages of the lower processors, among them the radar indication `0x3318`. For the 5 GHz radio it was already right.
  The other uses were not studied: watch for any change of behaviour on 2.4 GHz.
- Word 1 also differs: the stock driver declares two PCIe links, ours one. Not touched here.
- The other asserts (4/20/1031, 33/5/137, 71/?/2302) are separate defects.
