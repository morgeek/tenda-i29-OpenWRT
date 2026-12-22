# Forwarding without the CPU on Linux 6.12 (T71)

State on 2026-12-22, written without the router. **Nothing here has forwarded a frame in hardware on the i29 yet.** Each statement says where it
comes from: *read* (source code), *simulated* (QEMU on a PC), *measured* (the i29), *deduced* (to be checked).

**Answer.** The i29 is a bridge, and the hardware engine the port drives today (PAE) only takes routed traffic. Tenda's system does not use that
engine for bridged traffic: it writes the MAC addresses of the bridge into the table of the right switch. We recommend the same road. Its first step is
in the patches of [`research/kernel-6.12/offload/`](../research/kernel-6.12/offload/README.md): a file, empty by default, that lets a
tester prove or refute on the bench that `lan0` and `lan1` can exchange frames without the CPU. The automatic version comes only after that.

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

1. One FID per bridge, set by port and by Wi-Fi network. Test: a guest client must not reach a written address.
2. Address lock with "to the CPU" on a mismatch. Test: move a PC from `lan0` to `lan1`, and a client from Wi-Fi to cable.
3. Follow the bridge (`SWITCHDEV_FDB_ADD_TO_DEVICE` and `_DEL_`), wired addresses only, with a switch in UCI, off by default.
4. Wi-Fi stations as destinations, with their sub-interface. This touches the relay to the Wi-Fi chip (UMT): only once the Wi-Fi is stable.

Go no further than step 0 if the bench test fails: then the PMAC and queue tables must be compared again, on the router.

## What is in the patches

| Patch | Effect | Default |
|---|---|---|
| `0001-net-grx500-bind-flowtables-from-wifi` | A flowtable with "offload" can hold a Wi-Fi interface. Same correction as NexeliaWRT's `26c5241` | No effect while `flow_offloading_hw` is off |
| `0002-net-dsa-grx500-bench-static-fdb` | The file `right_fdb`: up to 8 addresses written by hand, `lan0` or `lan1` only | Empty: no change |

Safeguards of `right_fdb`: everything is removed 10 minutes after the last write, when the port's link goes down, and by `clear`. Refused: the router's own
addresses, a port that is not in a bridge, wired ports in different bridges, a bridge with VLAN filtering.

> **While it holds an address, frames from every SSID, guests included, reach that device directly.** Bench only, with no guest network in service.

Checked: the real driver code runs in QEMU under KASAN ([test](../research/kernel-6.12/offload/README.md)), which also types the commands
below; both drivers compile for the i29. The simulation shows what is written to the switch, not what the switch does with it.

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

Report the rates, the load of `cpu0`, the counters, and any new line of `dmesg`.

## Correction: `lan0` as a destination

Found after the first version of this page. On the Archer AX50 (same chip), frames the right switch sends by itself to its port 15, which is `lan0` on the i29,
were lost in bursts until its author made them pass through memory ([`83b3300`](https://github.com/mordesku/openwrt-tp-link-ax50/commit/83b330090ee982a4d105f757ee3fcd303f137753); measured by them, not by us).

- **Step 2 (PC1 behind `lan1`) is not concerned.** Start there.
- **In step 4 (PC0 behind `lan0`), a low rate or many retransmissions do not condemn the road.** Repeat it with the detour, patch `0006` of
  [`HARDWARE_MAX_6.12.md`](HARDWARE_MAX_6.12.md), before concluding.

The two lines that stood here, on the jumbo pool and the cache write-back, are now patches described in that page.
