# The link of lan0 falls for 10 to 14 seconds (D12): what the code says, what to read next

2026-12-22, evening. Read in the code of image `6cdeea5` (PR 96) and in the hardware log
([§30.4](HW_FINDINGS_2026-12-20.md), §30.6, §31). Nothing was run on the i29 for this page. **The cause is still unknown.**

## The length of the drops: the link is really gone

Linux asks each PHY once a second. With this kernel (`HZ=100`, a timer longer than 0.64 s ends on a multiple of 80 ms) the
real step is 1.04 s, and a drop always lasts a whole number of steps:

| Steps | Expected | Measured, all ten drops of 2026-12-21 and 22 |
|---|---|---|
| 10 | 10.4 s | 10.4, 10.4, 10.4, 10.4, 10.4 |
| 11 | 11.4 s | 11.4, 11.4, 11.5 |
| 12 | 12.5 s | 12.5 |
| 13 | 13.5 s | 13.5 |

- **A single false reading is excluded.** It would give a drop of one step, 1 s. Here at least ten readings in a row say "no link", each time.
- A PHY that answered wrongly for ten seconds in a row is not excluded by this alone. The readings below decide it.
- **Never under ten steps** is a clue too: a plain renegotiation at 1 Gb/s usually takes 2 to 4 s. Something takes longer: several failed tries, or a
  partner that starts its port again. The i29's own figure is not known. It is in the log of each start: from `configuring for phy` to `Link is Up` on `lan0`.

## Who could start it, inside the i29

| Suspect | What the code says | Left |
|---|---|---|
| PHY reset by Linux | Only `mdio-grx500` drives the reset lines of the PHYs, once, when it loads (`phy0` to `phy4`; lan0 is `phy4`, bit 31). The other reset is a restart of the router | Excluded, unless a write to the shared reset register goes wrong |
| Microcode loaded twice | The old loader `xrx500_phy_fw.c` is in the port but not in its `Makefile`. One load, one copy in memory kept for good, shared by the five PHYs as under Tenda. lan1 runs from the same copy | Excluded |
| PHY that restarts by itself | Nothing in Linux would notice or repair it | **Open**, see the marks below |
| Clock | No code here changes the clock of the PHYs. The CPU frequency driver writes the divider of the CPU only | Unlikely; note the frequency at the time of a drop |
| Renegotiation asked by software | `port_enable` (interface opened) and a settings change by `netifd` or `ethtool`. `i29prod` and `i29-mqttd` only read `/sys`. The first one would leave a line in the log | Unlikely: nothing in the log |
| `i29pro --reapply`, 10 s after each `wifi up` | Found because the drop of 22:23:24 came at that moment. It touches nftables, rate limits and 802.11k, not the sockets | Excluded |
| PHY put to sleep | Linux does it only when the interface is closed. Sleep decided by the PHY itself is not read | Unlikely |
| EEE | Switched off by the switch driver when the port opens | Unlikely |
| Driver, "multi-port" bit | In image `6cdeea5`: two drops in 40 min | Not the cure |

## Why lan0 and never lan1

Same PHY model, same microcode, same driver, polled the same way. What differs:

1. **What is at the other end.** lan0: injector, then the switch. lan1: the Mac, one short cable.
2. **The power of the i29 arrives through lan0**, on the same socket.
3. The PHY of lan0 is another block of the chip (`GPHYF`), behind the right switch, on its own management bus.

Points 1 and 2 are outside Linux, and lan1 never had the same partner. So "lan0 and never lan1" does not show that the i29 is at fault.

## What to read, without a cut

`tools/hwtest/phy_line.c`, branch `agent/T115-line-quality`, reads the PHY through the kernel. It writes nothing. It was never run on the i29.

1. **One reading of both sockets** (`phy_line lan0 lan1`), then `phy_line -w 36000 lan0`, and one more reading after a drop.
2. **Did the PHY restart?** Compare registers 4 and 9 before and after. The driver writes them when the port opens and nobody does after: 9 has bit 10
   (`0400`), 4 has the pause bits (`0c00`). Gone after a drop: the PHY restarted. Still there: it did not, provided a fresh PHY starts without them, which was not checked.
3. **Events kept by the PHY** (register 26). Linux never reads it while it polls, so the first reading holds everything since the start: "negotiation error", "speed lowered" or
   "master/slave conflict" would tell of failed tries. After a drop, no "link changed" would mean that the PHY saw nothing and the reading was false.

| Reading at a drop | Meaning |
|---|---|
| Marks gone | The PHY restarted: microcode, clock, or the power that comes through this socket |
| Idle errors before, our receiver lost first | What arrives is bad: cable, injector, switch, or the socket of the i29 |
| The other side lost first | What the i29 sends is bad, or the receiver of the switch |
| Both at once, no error, marks in place | The partner cut or restarted its port |
| Carrier down, both receivers good, no "link changed" | False reading: look at the management bus |

## Then one change at a time

About one drop every two hours on 2026-12-22 (9 in 17 h), with a gap of almost five hours. If they come at random, **6 hours without any** are needed to
believe a change with 95 % confidence; take 8.

1. **Another port of the switch**, planned on 2026-12-23.
2. **Same switch, lan1 instead of lan0.** Unplug the data cable from the *input* of the injector and plug it into LAN1. The injector stays on LAN0 for the power only. Nothing to
   set: both sockets are in `br-lan`. Never both sockets on the switch at the same time: that is a loop. Drops on lan1: the switch or its cable. None in 8 h: the injector, its cables or the PHY of lan0.
3. **Another injector**, if step 2 points there.
4. `ethtool -r lan0` once, with the owner's agreement (it cuts the network): it gives the length of a plain renegotiation with this partner. About 10 s: a drop is one renegotiation. About 3 s: it is something longer.
