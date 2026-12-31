# Four things the hardware can do and we do not use: what the sources say

> **Archived.** Nothing here is a task or a state. What was done with these ideas: [`HARDWARE_MAX_6.12.md`](../reference/HARDWARE_MAX_6.12.md); what is left: S9 in [`PLAN.md`](../PLAN.md).

For whoever writes the code. **Read in the sources only**: nothing here was compiled, simulated or tried on the i29. *[D]* marks a deduction. This page gives facts and traps;
the order of work is in [`PLAN.md`](../PLAN.md) (S9, W3, W7, W8). At the end, [the leads](#what-the-hardware-could-do-next) that nobody has started.

| Name used here | Source |
|---|---|
| *ours* | The port's driver `wave600` with our patches; line numbers once `port/apply.sh` has run |
| *8.4.2* | Intel's `iwlwav`, branch `ugw_8.4.2`: the generation of the i29's firmware ([study](../reference/WAV600_GEN6B_STUDY.md)) |
| *later* | A later `iwlwav`. Its logic applies, **its message numbers and offsets do not** |
| *TMU source* | Intel UGW's GPL patches 7015 and 7016, in [`paldier/K3C`](https://github.com/paldier/K3C/tree/ca7353eb397090c363632409d9ca568d3cca09c7/ugw/target/linux/lantiq) |

A new kind of request to the Wi-Fi firmware follows the project's rule: read first, in the firmware, in which state it is accepted, teach that to the simulator, and leave the new code off by default.

## Beam forming

**A trial on 5 GHz is possible.** The firmware has the request, and our driver already sends it, with the value "off".

| Subject | Intel's driver (*later*) | Ours |
|---|---|---|
| Mode | Sends nothing at the start, keeps the firmware's own mode | Sends 4, off (`wave600_cfg80211.c:100`, `:521`) |
| Answer to that request | Status checked | Ignored (`wave600_umi.c:671`) |
| What the network announces | HT, VHT and HE beam forming (`mac80211.c:275-280`, `:469`, `:603-611`) | Nothing (`wave600_cfg80211.c:1337`, `:1378`, `:1690`, `:1701`) |
| Before leaving one antenna | Sends 4, puts the mode back afterwards (`mtlk_coc.c:447-523`) | Only changes the antennas (`wave600_cfg80211.c:1221`) |
| Client's abilities | Limited to ours | Passed on as they come (`wave600_sta.c:293`, `:313-318`) |

Modes: 0 explicit, 1 implicit, 2 and 3 space-time coding, 4 off, 0xFF automatic.

**Smallest trial:**

1. Read the mode before writing 4. That tells the firmware's own choice, which nobody knows today.
2. A parameter, off by default, for 5 GHz only.
3. Announce the single-user beamformer in VHT and HE, with a sounding dimension of 1. No multi-user, no HT.
4. Send 0 instead of 4, before the channel, and check the status.
5. **Send 4 before `i29-thermal` leaves one antenna**, and stay at 4 after a crash of the firmware.

**Where the firmware could stop** *[D]*: explicit mode with one antenna; a client that announces more streams than our two antennas; multi-user bits without their management; a change of mode while the network is on the air.
**Not found:** any sign, on our side, that beam forming works. The proof needs a capture on the air. The rows of `PSD.bin` that limit the power when forming beams (type 7) are ignored by our driver (`wave600_psdb.c:583`): look at them before transmitting.

## Rate limits by the hardware

Tenda's page and ours limit the rate per network with the processor. The output manager (TMU) can do it: 256 limiters, all free (`grx500-datapath.c:952-983`).

| Register, from `0x1E700000` | Offset | Content |
|---|---|---|
| TBSTR0 | `0x500` | Mode, bits 29:28; scheduler input served, bits 9:0 (1023: none) |
| TBSTR1, TBSTR2 | `0x504`, `0x508` | On: bit 31. Bytes per step, bits 29:28 (1, 16, 256, 1024). Time of a step, bits 13:0, in units of 16 clocks |
| TBSTR3, TBSTR4 | `0x510`, `0x514` | Burst, in bytes. **0 blocks the port** |
| TBSTC | `0x550` | Limiter number, 16 write, 17 all fields, 18 valid |
| SBITR1 | `0x404` | On: bit 31; limiter number |
| CFGARG1, CFGCMD | `0x704`, `0x720` | Link (3), on (4), off (5), with the scheduler input |

`step = 1000 × MHz × bytes / (2 × kbit/s)`, with 1 byte up to 500 kbit/s, 16 up to 8,000, 256 up to 128,000, then 1,024.
Example at 600 MHz: 100 Mbit/s gives 768, thus `0xA0000300` in TBSTR1 and TBSTR2.

- **Every rate depends on the clock.** It is `cbmclk`: 600 MHz on Tenda's system ([reading of 2026-12-18](../../tests/fixtures/stock-eth-2026-12-18/read.txt)). It is not read on 6.12, where no driver of ours changes it.
  To check: the word at `0x16200008`, bits 3:0 (not bits 15:12, which are the processor's): 2 is 800 MHz, 3 is 600, 5 is 400, 6 is 300, 9 is 150. Do not use `clk_get_ppe()`: ours returns a constant.
- A limiter sits on the input of a scheduler, not on a port. With one queue per port, as today, the input that exists is enough *[D]*. Two strict priorities need more: a class per frame, a second queue and a scheduler in front.
- The order: values, then the link, then on. Change the rate of a limiter in use directly; empty the queue before linking it elsewhere.
- **It does not see what the switch forwards by itself** (T71, T101): that traffic never reaches the TMU.
- `grx500_tmu_cfgcmd()` takes no lock: add one before this is used while the router runs.
- The numbers of ports and queues in the port's device tree are those of the AX50. On the i29, `lan0` is queue 28, `lan1` queue 20, the Wi-Fi queue 36.

## More than 32 clients

**Written on 2026-12-24** (T170): 64 for each band, patches [`0046` to `0048`](../../research/kernel-6.12/wave600-gen6b/README.md) and [`datapath/0023`](../../research/kernel-6.12/datapath/README.md). Simulated only; trial [E77](../guides/I29_TRIALS.md). Image 14 takes 32.

**The limit is one constant in our driver** (`WAVE600_MAX_STATIONS`). The messages and the 8-bit fields allow 127 per band, as Tenda has; number 127 itself belongs to the firmware's log.
64 fits in the same memory: the structure of the driver takes 61,280 bytes of the 65,536 it already had. 127 needs the tables moved and a search by hash.

| Done for 64 | Why |
|---|---|
| Two arrays of the recovery off the stack (`wave600_recovery.c:157`) | 896 bytes of stack. Done by `0026` (T112) |
| Look for room before asking the firmware for a number; test the status of `STA_ADD` at byte 3: `0046` | Client 33 was added, then removed. The status is always good on the i29 (audit A8), but Intel's driver tests it |
| Refuse a management frame when all the buffers wait, and follow each one by its number: `0047` | 128 places for both bands, never checked. A frame that waited for a sleeping client could be replaced by another |
| **Group frames: start again at the next client, and limit the copies, not the frames** (`wave600_dma.c:1204`) | The output queue holds 32. Beyond, always the same clients lose (audit A9). Written by T147, off by default: `dc_mcast_fair` and `dc_mcast_copies`. Always on above 32 clients since `datapath/0023` |
| Announce the limit (`max_ap_assoc_sta`): `0048` | `iw phy` and `/pro/` show it. `hostapd` 2025.08.26 reads it but does not count with it: it asks the driver, whose refusal it passes on to client 65 (status 17) |

**The simulator shows:** the full number of clients with different numbers; the next one refused without a message; a refused `STA_ADD` that gives its number back; as many numbers asked as given back after many cycles; every group frame
received by all; a recovery with the table full.

## Channel load, noise, interferer

For the draft of T108 (`0021`), and for an automatic channel (F4). **The four corrections are in patch `0029` since 2026-12-23**; the survey and the interferer are not.

**The request of the draft is right:** number `0x041B`, 12 bytes, byte order, and every offset. Four things to change:

| In the draft | Should be |
|---|---|
| Noise read at offset 18 | That field is another one, that Intel never reads. The noise floor is the **strongest of the four values at offset 0**, already in dBm; 0 and `0x80` mean "no antenna" |
| "Only with a client connected" | Only a network **on the air**: `SET_BSS` accepted |
| Refused during a scan | An automatic channel needs it exactly then: Intel's driver asks once at the end of each scanned channel |
| An answer may be 200 ms old | Not in a scan: we stay 100 ms per channel, so the value may be that of the previous one |

- `channel_load` and `totalChannelUtilization` (offsets 16 and 17) are percentages. The other counters are probably in microseconds *[D]*: show them as they are until the router confirms.
- **Survey for `hostapd`:** Intel computes `busy = channel_load × time / 100` for each scanned channel. Ours has no `dump_survey` (`wave600_cfg80211.c:1276`): it needs one record per channel, filled in the scan before the change of channel.
- **Interferer:** the firmware already sends its level (dBm, signed) and channel, in a message that our driver only prints for debugging (`wave600_ipc.c:276`). Keeping the last value per band costs nothing. That code cannot sleep.
- Read on the way: a scan asks for radar detection on every channel (`wave600_umi.c:847`), Intel's driver only on radar channels (audit A27).

## What the hardware could do next

Leads, asked by the maintainer on 2026-12-22 (line S9 of the [plan](../PLAN.md)). **Not orders: ask before you start one.** Nothing here was tried on the i29 unless it says *measured*.
The firmware of the Wi-Fi chip stays closed: we can only use better what it offers. The bridge without the processor comes first, and has [its own page](../reference/HW_BRIDGE_OFFLOAD_6.12.md).

**1. Interference and channel load, shown in Home Assistant.** [What the firmware gives](#channel-load-noise-interferer).

- **One message is not one alarm.** The driver never sends the threshold, so the firmware keeps -100 dBm and nearly every sample qualifies: about one every 6.3 s. An alert that counts messages would always be on.
- First step without the i29: keep the last level, its channel and a count per radio in debugfs, and make the false firmware send chosen levels. Then `dump_survey`, which OpenWrt's own tools can use. The threshold request comes later, off by default.
- No automatic change of channel before W7: a change of channel can stop the firmware.

**2. Presence by room, with several i29.** Probe requests reach `hostapd`, which offers them on `ubus` with their signal: a second i29 can hear a phone that is not connected to it.

- **To correct first:** when a frame carries no measure, `wave600_dma.c` gives the last signal of the radio (`radio->sta_signal`), which may be another device's. Still so on 2026-12-24: `0022` corrected the list of the clients only.
- Phones change address while they search and stay silent in standby. Expect "near this access point", not a position.
- **Privacy:** only the devices that the maintainer has listed, never those of neighbours or visitors. Off by default.

**3. Priorities and limits by the chip.** [The registers](#rate-limits-by-the-hardware). Once the bridge is accelerated, `tc` and CAKE no longer see the frames: this would be the way to keep limits. It does not solve the air, where the Wi-Fi firmware chooses what it sends first.
First step: a file, empty by default, that limits `lan1` only, on the simulated registers.

**4. Beam forming, then 160 MHz.** [The smallest trial](#beam-forming). 160 MHz needs channels under radar rules in Europe: after W7, with the maintainer beside the router.

**Set aside:** heavy services (128 MiB: they belong on the NAS); anything beyond the legal limits of power, channels or radar; the crypto and routing blocks of the chip (EIP-97, MPE, TOE) and a faster flash: little to gain for an access point.
