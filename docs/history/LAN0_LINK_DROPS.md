# The link of lan0 falls for 10 to 14 seconds (D12): likely causes, and the reading that settles each one

> **Archived on 2026-12-25.** Nothing here is a task or a state. Closed: the PoE switch drops its ports, not the i29 (D12 in [`STATUS.md`](../STATUS.md)).

**Cause found on 2026-12-23: the switch, not the i29** ([hardware log §35](../reference/HW_FINDINGS_2026-12-20.md)). Another machine cabled to the same PoE switch loses its link in the same seconds as the i29, for the 14 drops compared, from 2026-12-22, 05:00 on (the one of 22 December at 19:03 is not in that list), and comes back after about 10 s too. Its log shows such drops since 2026-11-11 at least, before Linux 6.12 was on the i29.
So it is cause 1 below, for the whole switch and not for one port or cable. What makes it drop its ports (power supply, heat, a restart) is not known yet: that is for the maintainer.
**Nobody has to look for this defect in the drivers any more.** The rest of the page was written just before; its trials B, C and D are no longer needed. `phy_line` stays useful for another line.

**Five more drops on 2026-12-23**, 15:34 to 21:07, each within a second of the other machine's. `phy_line` recorded them: both receivers lost at the same moment, no idle error before (§36).

## Before the cause was found

Written on 2026-12-23 (T133), from the code of images `6cdeea5` and `5c81b79` and the hardware log
([§30.4](../reference/HW_FINDINGS_2026-12-20.md), §31, §32, §33.1), when the cause was unknown and no drop had been recorded. Kept for the method.

## What the numbers say

**Length.** Linux asks each PHY once a second (real step 1.04 s with `HZ=100`). All 16 known drops, from 2026-12-21 to 23, last 10, 11, 12 or 13 steps
(10.4, 11.4, 12.5, 13.5 s). A plain start of lan0 with the same partner takes 4 steps, 4.2 s. So about **6 to 9 s come on top of a plain negotiation**. Two ways to get them:

- **A silence, then one negotiation.** One side sends nothing for 6 to 9 s, as a port that is stopped and started again does.
- **Several tries.** A failed try at 1 Gb/s costs about 3 s (estimate from the standard's timers, not measured): two or three failures, then the good one.

**Times.** 15 drops in the 22 h from 22 December 05:03 to 23 December 03:13, 0.2 to 3.4 h apart, day and night. Then none in the last 7.2 h of the same run, with nothing changed.
At the rate before, such a pause has about 1 chance in 100. So the drops do not come at a constant rate: something that changes with time starts them. What changed after 03:13 is not known.

**The drop of lan1** (01:26, 4.2 s) has the length of a plain negotiation, and no drop of lan0 near it (00:43, 02:25). It looks like another event, for example the Mac's adapter that sleeps and wakes.
The Mac's own log of that minute can tell: `pmset -g log | grep '01:2'` on the Mac (done: nothing useful, §35).

## Causes, most likely first

| # | Cause | For | Against | What settles it |
|---|---|---|---|---|
| 1 | **The other side goes silent**: the switch stops and starts its port, or the cable from the switch to the injector is cut for a moment | Fits the length. The i29's PHY noted no failed negotiation and kept its marks (§33.1). lan1 has another partner | The owner saw nothing on the switch. No proof yet | `phy_line -w`: other side heard **late**, 6 s or more after the loss. Then A and B below tell the switch from the cable |
| 2 | **Several tries on a poor line** (plug, injector, one pair) | Fits the length. A bad cable was found on this socket on 18 December | No "negotiation error", "speed lowered" or "conflict" in a run with seven drops; no CRC error; 0 idle errors in 6,881 s, but without a drop in that time. A try that fails after a good negotiation may leave no trace, so not excluded | `phy_line -w`: other side heard **at once**, negotiation completed several times in one drop; idle errors before it |
| 3 | **The PHY of lan0 starts again by itself** (microcode, its clock or its supply) | Nothing in Linux would notice it. This socket also brings the power of the i29 | Marks in place after seven drops. Same microcode as lan1 and as Tenda | The reading of a fresh PHY below, then `phy_line -w`: "marks CHANGED" |
| 4 | **The PHY answers wrongly for 10 s**, the link is good | Not excluded by the length alone: Linux takes an answer of all ones for "no link" | "Link changed" is among the events, but the start alone would set it. A bus that fails for good is excluded: Linux would print a warning and leave the link down | `phy_line -w`: link down while both receivers are ok, or "readings without an answer" |
| 5 | Energy saving | A PHY that starts again could offer EEE again, as nobody would switch it off | The switch driver clears the EEE offer when the port opens. Linux puts a PHY to sleep only when the interface closes | Nothing to test unless 3 is confirmed |

**A full cut between the injector and the i29 is excluded:** the i29 gets its power through that cable and would restart. One bad pair or plug there remains possible (cause 2).

**Excluded inside the i29,** read in the code: a reset by Linux (`mdio-grx500` drives the PHY resets once, when it loads); microcode loaded twice (the old loader is not built);
a new negotiation asked by Linux (only when the port opens or on a settings change, never while it polls); `i29pro --reapply` (does not touch the sockets); a single false reading (it would last one step). The CPU frequency driver
writes only the CPU's divider. The "multi-port" bit of PR 96 did not cure the drops.

## The readings on the i29

`tools/hwtest/phy_line.c` only reads. The version of 2026-12-22 ran on the i29 (§33.1). The version of 2026-12-23 adds the line "back after" and the option `-p`: **tested with made-up registers and
built for MIPS, not yet run on the i29.** Copy it to `/tmp`, then:

```sh
/tmp/phy_line -p 2 lan1                                   # fresh PHY, once
/tmp/phy_line lan0 lan1                                   # both sockets, before
/tmp/phy_line -w 90000 lan0 >/tmp/phy_line.log 2>&1 &     # 25 h, goes on when SSH ends
```

**Does a fresh PHY lack the marks?** The driver writes registers 4, 9 and 27 when a port opens (`0de1`, `0700` read on the i29; `0f00` for 27 according to the code), and nobody writes them after.
PHYs 2, 3 and 4 have no socket: they run the same microcode and no driver has set them. If PHY 2 shows other values, a PHY that starts again shows them too, and "marks in place" excludes cause 3.
If it shows the same three values, the marks prove nothing. PHY 2 is on the bus of lan1; the PHY of lan0 is another block of the chip with the same microcode.

After a drop, the log has one line such as:

`back after 10.6 s: other side heard after 7.2 s, negotiation completed in 1 readings, 0 readings without an answer, marks in place` (made-up values: cause 1).

The summary also says which side lost the signal first: ours, what arrives is bad; the other, what the i29 sends is bad or the switch's receiver; both at once, a cut or a port that stopped.

## Then outside the i29, one change at a time

- **A. Did the switch drop its other ports too?** Nothing to unplug. On a Linux machine cabled to the same switch, compare with the times of the drops: `journalctl -k | grep -i 'link is'` (done: this is how the cause was found, §35). The same times: the switch itself.
- **B. Another port of the switch.** Then the cable from the switch to the injector.
- **C. Same switch, lan1 instead of lan0.** Unplug the data cable from the *input* of the injector and plug it into LAN1. The injector stays on LAN0 for the power only. Both sockets are in `br-lan`, nothing to set.
  **Never both sockets on the switch at the same time: that is a loop.** Still drops: the switch or its cable. None: the injector, its cable or the PHY of lan0.
- **D. Another injector**, if C points there. It cuts the power of the i29.

**How long to wait after a change: 24 h, not 8.** The old rule (6 to 8 h without a drop) supposed a constant rate, and the link has just held 7.2 h with nothing changed. A recorded drop is worth more than a quiet night.
