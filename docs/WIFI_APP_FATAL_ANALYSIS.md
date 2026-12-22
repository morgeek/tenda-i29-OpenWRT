# Wi-Fi firmware assert `APP_FATAL core=0 line=244 file=2 group=34`: what it means (T59)

> **2026-12-22: the cause is found.** The driver never creates the hidden "master VAP" that the firmware expects. The proof and the fix are in sections 7 to 10, which come with branch `agent/T80-interferer-master-vap`. The fix `0019` must always go with `0020` ([review](WIFI_VAP_RULES_REVIEW_0019.md)); neither has run on the i29.

Date: 2026-12-21. Desk research on `fix/audit-p0` at `c122001`: **nothing here was run on the i29**, and no driver code was changed.
Defect: D2 in [`STABILITY_STATUS.md`](STABILITY_STATUS.md). Captures: [`HW_FINDINGS_2026-12-20.md`](HW_FINDINGS_2026-12-20.md) §21, §22, §25.

## In short

The firmware's continuous-interferer detection sends the driver an indication, gets no response it can count, and stops on purpose.
**Where the response is lost or delayed is not known.** `wave600_wifi` turns this detection on and never sets its threshold.
Next step: tests B to E below.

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
