# Forwarding without the CPU on Linux 6.12 (T71, T101)

**On 2026-12-25 `right_fdb` worked on the i29: 929 to 941 Mb/s both ways, every CPU at 6 % or less, for 2 min 16 s** ([hardware log §45](HW_FINDINGS_2026-12-20.md)). **`right_auto` ran there for 82 minutes the same day, 832 to 941 Mb/s, and frames from the Wi-Fi to a cable skip the CPU too** (§46).
Its 5 s of listening were felt under load: patch `0004` replaced them by [turns](#the-turns) (T186). On image 16: 931 Mb/s on average, no second under 800 (§55). **It is on by default since image 18.3** (`/etc/init.d/i29-net-tune`).

The rest is the state on 2026-12-22, written without the router, and the first release does not wait for it (maintainer, 2026-12-23). Each statement says where it
comes from: *read* (source code), *simulated* (QEMU on a PC), *measured* (the i29), *deduced* (to be checked).

**Answer.** The i29 is a bridge, and the hardware engine the port drives today (PAE) only takes routed traffic. Tenda's system does not use that
engine for bridged traffic: it writes the MAC addresses of the bridge into the table of the right switch. We take the same road, in two steps, with the
patches of [`research/kernel-6.12/offload/`](../../research/kernel-6.12/offload/README.md). Both are off in the driver; the image switches the second one on at each start:

1. **`right_fdb`**: addresses written by hand. It lets a tester prove or refute that `lan0` and `lan1` can exchange frames without the CPU. [Start there](#test-on-the-i29).
2. **`right_auto`**: the driver writes the addresses itself and [follows the software bridge](#the-automatic-version-right_auto). Only of use if step 1 succeeds.

## What was wrong or missing

| Point | Finding | Source |
|---|---|---|
| Routed flows only | `grx500_pae_cls_replace()` always decrements the TTL and matches IP addresses and ports: a bridged frame must not be changed | read |
| `lan0` never bridged in hardware | `grx500_dsa_port_bridge_join()` refuses port 1 (`lan0`), alone on the right switch | read |
| Wi-Fi refuses a flowtable | `grx500_dcdp_setup_tc()` read a bind request as a rule and answered "not supported". **Corrected** by `0001` | read, simulated |
| Hardware engine unused | `pae_bind=0`, `replace_ok=0`, `hit=0` on the running image | measured (`HARDWARE_USE_6.12.md`) |

`flow_offloading_hw` stays off. `0001` makes the binding possible; it brings nothing to a bridge.

## The path of a frame

```
lan0 ──────────────► GSWIP-R (right switch) ──► CPU ──► software bridge ──► lan0, lan1 or Wi-Fi
lan1 ─► GSWIP-L ─DMA─►   │   ▲
Wi-Fi ──────DMA──────────┘   └ knows no address: everything goes to the CPU
```

Frames from `lan1` and from the Wi-Fi already cross the right switch (read; the counters agree, measured). It learns no address
and its unknown-address map holds the CPU only, so it hands everything to the CPU (read).

## How the vendor's system does it

Read in the GPL sources of Intel's UGW ([`paldier/K3C`](https://github.com/paldier/K3C/tree/ca7353eb397090c363632409d9ca568d3cca09c7/ugw/target/linux/lantiq),
files `ltq_pae_hal.c`, `ppa_api_session.c`, `gsw_flow_core.c`). It is the same chip family and software line, not Tenda's own source.

1. The PPA follows the software bridge. For each address, `add_bridging_entry()` adds a line to the MAC table of the right switch: address, port, network number (FID),
   and for Wi-Fi the station's sub-interface.
2. Each bridge has its own FID. `add_br_port()` writes a rule that gives a port, or one Wi-Fi network of a port, the FID of its bridge. This is what keeps a guest network apart.
3. The PPA reads the age of each line regularly, and removes those that no longer serve.
4. **When a client moves**, the address arrives from a port other than the one written. `init_pae_ports()` locks each address to its port and has such frames sent
   to the CPU. The software bridge sees the move and the line is corrected.

The port's tables for entering and leaving the right switch (PMAC) match the vendor's (read). So a frame that finds its address there should leave by
`lan0` or `lan1` without the CPU (deduced: this is what the bench test must show).

## The roads

| Road | For | Against | Verdict |
|---|---|---|---|
| **MAC table of the right switch, following the software bridge** | The vendor's method. Covers `lan0`, `lan1`, then Wi-Fi. Any protocol, one line per device | FID per network and address lock to write; counters bypassed | **Recommended** |
| Let the switch learn alone | Little code | Learns behind the bridge's back; one FID for all networks; Wi-Fi needs the station's number, which it cannot learn | No |
| [`bridger`](https://github.com/nbd168/bridger) | Exists in OpenWrt, follows moves and expiry | Hands its rules over as `tc flower`, which our driver refuses. The driver side would still end up writing the same MAC table | Not needed for this |
| Flowtable for bridges | Would fit nftables | We found none in Linux 6.12 that takes bridged flows; one PAE session per connection; the TTL must not change | No |
| Same without hardware: several queues, fewer copies | Helps all traffic, no isolation risk | Gain unknown; the vendor also used one main queue | Complement |

### What any hardware road loses

- **nftables, rate limits (`tc`, CAKE) and per-client counters do not see the frames.** A client with a limit must stay out of the table.
- **Isolation rests on the FID.** Today all ports and all Wi-Fi networks use FID 0. No automatic version without one FID per network.
- **The software bridge forgets** an address it no longer sees (300 s). The table must report which lines serve, or the line is dropped and learned again.

### The steps after the bench test

1. Follow the bridge, wired addresses only. **Written: `right_auto`** (T101). It does without the two switch rules of steps 2 and 3, which nobody has tried on this chip: it empties the table instead.
2. One FID per bridge, set by port and by Wi-Fi network. Until then `right_auto` does nothing while a network with a bridge or a VLAN of its own is up. Test: a guest client must not reach a written address.
3. Address lock with "to the CPU" on a mismatch. Until then `right_auto` takes the addresses out [in turns](#the-turns) to notice who has moved.
4. Wi-Fi stations as destinations, with their sub-interface. This touches the relay to the Wi-Fi chip (UMT): only once the Wi-Fi is stable.

Go no further than `right_fdb` if the bench test fails: then the PMAC and queue tables must be compared again, on the router.

## What is in the patches

| Patch | Effect | Default |
|---|---|---|
| `0001-net-grx500-bind-flowtables-from-wifi` | A flowtable with "offload" can hold a Wi-Fi interface. Same correction as NexeliaWRT's `26c5241` | No effect while `flow_offloading_hw` is off |
| `0002-net-dsa-grx500-bench-static-fdb` | The file `right_fdb`: up to 8 addresses written by hand, `lan0` or `lan1` only | Empty: no change |
| `0003-net-dsa-grx500-follow-the-bridge` | The file `right_auto`: the driver writes the addresses that the bridge learns | Off: no change |
| `0004-net-dsa-grx500-take-turns` | `right_auto` no longer empties its whole table to hear the devices | Off, as `right_auto` |

Safeguards of `right_fdb`: everything is removed 10 minutes after the last write, when the port's link goes down, and by `clear`. Refused: the router's own
addresses, a port that is not in a bridge, wired ports in different bridges, a bridge with VLAN filtering.

> **While it holds an address, frames from every SSID, guests included, reach that device directly.** Bench only, with no guest network in service.

Checked: the real driver code runs in QEMU under KASAN ([test](../../research/kernel-6.12/offload/README.md)), which also types the commands
below; both drivers compile for the i29. The simulation shows what is written to the switch, not what the switch does with it.

## The automatic version: `right_auto`

Patches `0003` and `0004`. `echo lan1 > right_auto` lets frames go to the devices behind `lan1` without the CPU, `echo "lan0 lan1"` to both sockets, `echo off` goes back.
The driver forgets it at each restart; `/etc/init.d/i29-net-tune` writes it again. To leave it off: `right_auto=off` in `/etc/i29pro_net_tune.conf`.

An address that the software bridge learns on a wired port is written into the switch within a second. It leaves as soon as the bridge forgets it or sees it elsewhere.
Addresses on the Wi-Fi are never written: what goes to a Wi-Fi client still uses the CPU.

| Difficulty | What the driver does |
|---|---|
| The bridge no longer sees the frames that the switch forwards. It would forget busy devices, and not notice one that moves | The addresses leave the table [in turns](#the-turns), a few at a time: what is sent to them goes through the CPU, and the bridge sees who sends |
| The switch has one address table for all networks: guests would reach the written addresses | The table stays empty while a wired port or a Wi-Fi interface is up outside the bridge. **With a network of its own bridge or VLAN, `right_auto` does nothing.** A guest network in `br-lan`, isolated or cut off from the LAN by its rules on the Wi-Fi interface, does not disturb it (`v6.2`) |
| The switch knows no rule: nftables, `tc`, VLANs, isolation, spanning tree | The table stays empty while there is one. The file says which |
| A cable is pulled, an interface goes up or down, joins or leaves the bridge | The table is emptied *before* the change, and stays empty for 5 s |
| The switch does not answer | One line in the log, a new try each second, and nothing more is written |

The file shows the state and, on a second line, what is in the way. It never shows an address.

```
state=on known=14 written=9 to=lan1,

state=waiting known=14 written=0 to=lan1,
phy0-ap1 is in another bridge
```

`on`: the switch forwards; `written` is smaller than the number of wired devices by those whose turn it is. `listening`: for 5 s after a change, or after the bridge has forgotten a device, all goes through the CPU.
`waiting`: something is in the way.

### The turns

The switch only looks at the destination of a frame. So to hear a device, it is enough that the one it talks to is out of the table; all others can stay. (Image 15 has `0003` alone: it empties the whole table for 5 s, 75 s after the last time.)

1. There are 15 turns of 5 s. Each address of the list has its own turn, once in 75 s: with 15 wired devices, one address is out at a time.
2. **The look.** A device that receives a lot would feel 5 s of the CPU's speed. So the driver looks at the counters of the port after 50 ms: if the CPU has sent it more than about 20 Mb/s meanwhile, its
   addresses go back at once. They leave again for 50 ms each second, until the turn ends: 250 ms in 75 s in all.
3. When the bridge forgets a written address, the device may still be there: all addresses leave for 5 s, with the same look.

What must empty the table (cable, interface, rule, guest network) still empties it whole, at once, look or not.

The vendor's way would be to read the age of each line. Its driver has an age for the lines that the switch learned by itself, and always gives 0 for the ones that are written (read, `GSW_MAC_TableEntryQuery()`), as ours are.
Whether GSWIP-R would keep that age for a line of ours, written as a learned one, nobody has tried: it needs the router, and so does a line that sends to the port **and** to the CPU.

**Limits**

- **A rule added by hand is noticed within a second, not before.** This holds for nftables, `tc`, VLAN filtering, isolation and spanning tree. The pause of a client, the storm limit
  and any other rule in the bridge turn `right_auto` off for everybody. So does the firewall's software flow offloading, which brings nothing to a bridge.
- **A device that sends less than once in 5 s, and only to written addresses, can be forgotten by the bridge although it is there.** Frames for it then go out everywhere, as for any
  unknown address, until it sends to somebody who is out of the table.
- **A device that moves without a broadcast is found after 75 s at most**, if it sends a frame each 5 s. Phones and PCs send a broadcast when they connect, and are followed at once.
- **If it only sends to a device that receives a lot**, it is heard for 250 ms in 75 s: some four frames a second are needed to be found that soon, and one that sends each second may take some minutes.
- **The look counts all that the CPU sends to a port**, group frames and the i29's own as well. Above 20 Mb/s of them, every device of that port is taken for a busy one.
- **At each passage a few frames of a connection may overtake others** (deduced). TCP puts them back in order.
- The bridge must remember for 60 s at least (its usual time is 300 s). Else `right_auto` waits.
- 128 addresses. The devices beyond go through the CPU.
- The counters of the interfaces and of each Wi-Fi client do not see the frames that the switch forwards.

**What the CPU no longer checks.** A Wi-Fi client that has not finished its authentication can send nothing: that filter is in the chip's firmware (`SET_802_1X_FILTER`, read). The driver's own
check, that the sender's address is one of its stations, is skipped. It keeps guests out of the main network, and there are none while the table is in use.

**Checked in simulation** ([test](../../research/kernel-6.12/offload/README.md)): the whole driver file in front of the real bridge of Linux 6.12.122, under KASAN and lockdep, with real
`ip`, `bridge` and `tc` commands. Each of the 14 causes that must empty the table does so, and is named. Devices that move, 200 more devices than usual, a switch that does not answer, and changes under traffic pass as well.
With the turns five times faster than on the i29: a loud flow leaves the direct way for 80 ms at most, no frame is lost, the bridge forgets nobody who sends, and two devices that move without a word are found,
one of which only sends to the loud flow's receiver. With `0003` alone and the same times, that flow is on the CPU for a whole second. The bugs put in on purpose are all found: 14 in `0003`, 4 in `0004`.

## Test on the i29

For the person who has the router and `J1`. It needs an image built with these patches, PC0 on the `lan0` side, PC1 on the `lan1` side, and no guest network.
Control the router over `J1` or Wi-Fi: if the hardware road does not work, PC1 stops answering until `clear`, or for 10 minutes at most.

1. Without any entry: `iperf3` from PC0 to PC1 for 30 s, and note the rate and the load of `cpu0`.
2. Keep a `ping` running from PC0 to PC1. Then write PC1's address:

<!-- run.sh: start -->
```sh
f=$(ls /sys/bus/platform/drivers/grx500-dsa/*/right_fdb)
cat $f
cat /sys/class/net/lan0/statistics/rx_packets
echo "<MAC of PC1> lan1" > $f
cat $f
cat /sys/class/net/lan0/statistics/rx_packets
```
<!-- run.sh: end -->

3. Run the same `iperf3` again, and read `rx_packets` before and after it.

| Seen | Meaning |
|---|---|
| Ping answers, `iperf3` runs, `rx_packets` of `lan0` rises by a few frames only, `cpu0` nearly free | **It works**: PC0 to PC1 no longer goes through the CPU |
| All runs, but `rx_packets` rises by one per frame | The table is not used: the frames still go up to the CPU |
| Ping stops | The frame leaves the CPU's path but does not come out: note it, then `clear` |

4. Other direction: write PC0's address with `lan0`, run `iperf3 -R`, and read `rx_packets` of `lan1`.
5. Removal: unplug PC1. Its line must be gone from `right_fdb`.
6. Go back, no restart needed (same shell, for `$f`):

<!-- run.sh: start -->
```sh
echo clear > $f
cat $f
```
<!-- run.sh: end -->

7. Two devices behind `lan1`, on a small switch: write the address of one, and let the other one send to it. **Nothing must come back**: `rx_packets` of the first counts each
   frame once. Else the switch sends frames back to the socket they came from, and `right_auto` must not be used.

Report the rates, the load of `cpu0`, the counters, and any new line of `dmesg`.

### Then `right_auto`

Only if steps 2, 3 and 7 went well. Same cabling, no guest network, control over `J1`.

<!-- follow.sh: start -->
```sh
f=$(ls /sys/bus/platform/drivers/grx500-dsa/*/right_auto)
cat $f
echo lan1 > $f
sleep 10
cat $f
```
<!-- follow.sh: end -->

It must say `state=on` with `written` at least 1. If it says `waiting`, the second line tells why.

1. `ping` from PC0 to PC1 for five minutes, with an `iperf3` of four minutes beside it. Nothing may be lost. Expected: `cpu0` nearly free. On image 15, without `0004`: except for 5 s in each 80 s.
2. A Wi-Fi client sends to PC1 for five minutes. It must stay connected, and its `inactive time` (`iw dev phy1-ap0 station dump`) must stay low.
3. While frames flow, move PC1 from `lan1` to the switch of PC0 (the `lan0` side), then to the Wi-Fi. Never unplug the i29's own `lan0` cable: it also feeds it. It must answer again within a few seconds.
4. Turn on a guest network cut off from the LAN (`/pro/`, *Block Home LAN (IoT)*). It is in `br-lan`, so the file stays at `on` (`v6.2` and later; `waiting` on the images before), and the guest must not reach PC1.
5. Go back:

<!-- follow.sh: start -->
```sh
echo off > $f
cat $f
```
<!-- follow.sh: end -->

If all this holds, leave it on for a night with the usual devices, and compare the log and the losses with the night before.

**On image 15, `echo off` before `path_load.sh`, `wifi_down.sh` or a `cat` of the packet driver's file `status`** (no program of the image reads it, and `first_checks.sh` does not). To read it uses the registers of the table without its lock: an address that is written in the same
fraction of a millisecond may be lost, or land in another line. The sign would be a wired device that nobody reaches from the other cable until `echo off`. Found by reading the code (T197), never seen; corrected by
[`datapath/0026`](../../research/kernel-6.12/datapath/README.md).

### With the turns (E81)

With an image that holds `0004`, wired devices as every day. While an `iperf3 -t 160 -i 1` runs from PC0 to PC1:

<!-- follow.sh: start -->
```sh
f=$(ls /sys/bus/platform/drivers/grx500-dsa/*/right_auto)
echo "lan0 lan1" > $f
sleep 10
for i in $(seq 80); do cat $f; sleep 1; done | sort | uniq -c
cat $f
echo off > $f
cat $f
```
<!-- follow.sh: end -->

| Reading | Good | Else |
|---|---|---|
| The 80 lines | `state=on` in all of them, `written` below `known` by one or two at a time | `listening` now and then: the bridge forgets a device, note how often |
| The worst second of `iperf3` | Above 800 Mb/s. Image 15: 82 to 312 | About 400 for 5 s: the look does not see that the port is busy |
| Then `iperf3 -u -b 600M -t 90`, frames lost | Below 1 %. Image 15: 19 % over 10 s | Note the seconds that lose |
| A `ping` from PC0 to a printer or a television on a cable, one each 10 s for an hour, `right_auto` on | None lost | The bridge or the switch has it on the wrong socket: `bridge fdb show`, then `echo off` |

Then a night, as above.

## Correction: `lan0` as a destination

Found after the first version of this page. On the Archer AX50 (same chip), frames the right switch sends by itself to its port 15, which is `lan0` on the i29,
were lost in bursts until its author made them pass through memory ([`83b3300`](https://github.com/mordesku/openwrt-tp-link-ax50/commit/83b330090ee982a4d105f757ee3fcd303f137753); measured by them, not by us).

- **Step 2 (PC1 behind `lan1`) is not concerned.** Start there.
- **In step 4 (PC0 behind `lan0`), a low rate or many retransmissions do not condemn the road.** Repeat it with the detour, patch `0006` of
  [`HARDWARE_MAX_6.12.md`](HARDWARE_MAX_6.12.md), before concluding.

The two lines that stood here, on the jumbo pool and the cache write-back, are now patches described in that page.
