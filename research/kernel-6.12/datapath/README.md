# Lighter packet path (T95, T96, T98, T99, T100, T152, T172, T187, T197)

Study, order and router test: [`docs/reference/HARDWARE_MAX_6.12.md`](../../../docs/reference/HARDWARE_MAX_6.12.md).

`port/apply.sh` applies `00*.patch` after `../wave600-gen6b/` and `../offload/`. **In the driver, everything that changes the way of a frame is off**; what is always on is said in the table. The image then switches on what has passed its trial:
`rx_csum` 2, `rx_prefetch`, `tx_short_sync`, `copy_prepare` 2 and the queues 35 and 36 at 2048 (`i29-net-tune`), `tx_frames` 2048 (`modules.conf`); `umt_adaptive` is on in the driver ([`files/`](../files)).
Take the series from `dev`: in the first versions of `0009` (old commits of the branches T99 to T101), buffers went back through another port than before even with everything off.
**`short_path` 3 stays off** until [the stop of 2026-12-23](../../../docs/reference/NETWORK_STOP_2026-12-23.md) is explained.

| Patch | What |
|---|---|
| `0001` | `cpu_cost`: time per frame and per stage, free buffers |
| `0002` | `rx_prefetch`: prefetch while copying a received frame |
| `0003` | `tx_short_sync`: write back only the bytes sent |
| `0004` | `rx_csum`: observe, then use, the checksum verdict of the switch |
| `0005` | Accepts a smaller jumbo pool |
| `0006` | Detour through memory towards `lan0`, from mordesku's `83b3300` |
| `0007` | `queues`: what each output queue loses, and its limit |
| `0008` | `short_path` 1: a received frame goes straight from the switch to its port and the bridge |
| `0009` | `short_path` 2: frames that only pass are not copied on reception. From then on, each CPU gives buffers back through its own port |
| `0010` | `short_path` 3: they leave in the buffer they came in, without any copy |
| `0011` | `short_path` 2 and 3 towards the Wi-Fi as well |
| `0012` | The Wi-Fi driver takes frames in pieces. **Seven lines in `wave600_dma.c` and `wave600_vif.c`**: whoever changes these files, move them along. The same for `0020` |
| `0013` | One function per received frame, counters for several CPUs. Changes nothing by itself |
| `0014` | `rx_spread`: received frames shared between CPUs, connection by connection |
| `0015` | `losses`: what the driver and each port of both switches have lost. Eight more counters in `ethtool -S`. Reads only |
| `0016` | A frame that the Wi-Fi sends before the driver is ready is freed. **Always on** |
| `0017` | `switches`: what waits in the two switches, and why ([the stop of 2026-12-23](../../../docs/reference/NETWORK_STOP_2026-12-23.md)). Reads only |
| `0018` | No pause frames on the cables, as with Tenda's firmware. **Always on** |
| `0019` | A frame that has no port is dropped, not sent to a wrong one. **Always on** |
| `0020` | `dc_mcast_fair`, a switch of the Wi-Fi driver: 144 copies of group frames may wait for the Wi-Fi in place of 32, and those who had none are first the next time ([why](../../../docs/reference/HARDWARE_MAX_6.12.md#group-frames-one-copy-for-each-client)) |
| `0021` | `losses` and `ethtool -S lan0` count what `lan0` sends ([why they said 0](../../../docs/reference/HARDWARE_MAX_6.12.md#what-lan0-sends)). Two more counters. Reads only |
| `0022` | `shortcut`: a frame from one cable to the other skips the network stack, once the bridge has shown the way ([how](../../../docs/reference/HARDWARE_MAX_6.12.md#between-two-cables-past-the-network-stack)) |
| `0023` | With more than 32 Wi-Fi clients on both bands together, `dc_mcast_fair` is always on: with 32 copies the last ones would have none. Below nothing changes. Goes with [`0048`](../wave600-gen6b/README.md) of the Wi-Fi driver |
| `0024` | `copy_prepare`: a copy no longer reads from the memory what it is about to overwrite. 1 for sent frames, 2 for received ones too ([why](../../../docs/reference/HARDWARE_MAX_6.12.md#a-copy-that-does-not-read-what-it-overwrites)) |
| `0025` | `tx_frames`, a parameter of the Wi-Fi driver: how many frames the chip may hold to send, for both bands. 32 up to now, 8192 with Intel's driver ([why](../../../docs/history/WIFI_LOCAL_DOWNLOAD_6.12.md#the-plan-full-speed-on-both-bands-without-loss)). A chip that stops gives them back to the switch, which lost up to 64 at each restart (A28). **Six files of the Wi-Fi driver**, and `grx500-datapath.c`. It is here and not in `wave600-gen6b/` because 24 patches between the two would have to change |
| `0026` | One lock for the registers of the switch tables. Reading the file `status` while `right_auto` wrote or removed an address could write it with other words, or in another place (T197). A correction, always on. Found by reading the code: nobody has seen it on the i29 |
| `0027` | `grx500_dcdp_quiesce_tx()`: stops UMT doorbell updates and clears `DQM4 DQREQ` (with readback and `50 us` drain) before `wave600_dma_tx_frames_ask()` asks the chip to stop or walks its pool (`E82`), and reports the authoritative lost count under `dcdp_lock`. No change when `tx_frames` is `0` |
| `0028` | Promotes the ratelimited drop log for unclaimed WLAN frames (`rx_unknown_sender`) from `dev_dbg_ratelimited` to `dev_warn_ratelimited` and prints the raw 8-byte PMAC plus `dw0`/`dw1` so `D16` captures the exact `pmac[4..5]` bytes on the i29 (no `dynamic_debug` in the trimmed kernel). Reads/logs only; isolation unchanged |
| `0029` | `umt_adaptive` (`bool`, default `1` since image 18.2, `0644`) in `grx500-umt.c`: backs off idle UMT SW polling (`200 us -> 400 us -> 1 ms -> 2 ms`) and snaps back to `period_us` on the first queued frame (`S17`) |
| `0030` | `tx_frames_late`, a parameter of the Wi-Fi driver, **off by default** (T257). A chip that stops may have frames whose descriptor is free already and that the switch does not have yet: the counts then do not add up, and all of its frames were lost. 1: before a restart by hand, the driver waits until they are back (50 ms without one, 300 ms at most). 2: it also finds those of a chip that has stopped, and gives them back if they are exactly as many as the switch misses. **Always on:** a line that says what was missing and where, and a correction: a frame that somebody else had received since could go back in place of a missing one, and was then in use twice. With every descriptor in use (`tx_frames=32` under load) a freed one is used again at once, and nothing can be found: all are lost, as before. `grx500-datapath.c` and `wave600_dma.c` |
| `0031` | **VLANs through `lan1`** (T265, W29). This generation of the switch finds a VLAN in its table by its number; the driver wrote the entries by place, with the tags the wrong way round, and never told the port which VLAN the frames without a tag belong to. Taken from the port (`25029e5`, alpha 10, tried there on an AX50), but for one thing: **as long as the bridge does not filter VLANs, the driver writes the same registers with the same values as before**, and it leaves the switch so when the filter is turned off. `lan0` is on the other switch and goes through the bridge of Linux. Read, not measured: without the filter, a frame with a tag that comes in by `lan1` could lose it if its number is one of the places of the former table (1, 3 to 6, 8 and up); the port now leaves all tags alone, we do not yet |
| `0032` | **A received Wi-Fi frame that is for nobody** (T268, W12). The packet path asks each Wi-Fi interface whether a frame is for it, and counts the one that nobody takes as that of an unknown sender, with a line in the log. A client network with four addresses ([`0078`](../wave600-gen6b/README.md#client-mode-0078)) gets its own group frames back from its access point: it may now answer "mine, and for nobody", and the frame goes away without a word. Without such a network no interface gives that answer. **Goes with `0078`** |

On the router, [`tools/hwtest/net_bench.sh`](../../../tools/hwtest/net_bench.sh) tries `0002` to `0004` and `0007` in one pass. `0008` to `0010`, `0014`, `0022` and `0024` have
[their own steps](../../../docs/reference/HARDWARE_MAX_6.12.md#test-on-the-i29). [`tools/hwtest/frame_losses.sh`](../../../tools/hwtest/frame_losses.sh) says
[where frames were lost](../../../docs/reference/HARDWARE_MAX_6.12.md#where-a-frame-can-be-lost) during a transfer.

Beside them, [`../soc/optional/997-…`](../soc/optional/997-net-packet-path-for-speed.patch) compiles the packet path for speed. `apply.sh` does not take it.

## Measure without the router

[`profile/`](profile/README.md) counts what one forwarded frame costs the processor, function by function, on simulated caches of the i29's size.

## Test

`test/run.sh` compiles the whole real `grx500-datapath.c` for a PC kernel, with simulated registers, and runs it in QEMU under KASAN and
kmemleak. It also types the commands of the router test, read from the study, and runs `net_bench.sh`, then `i29-net-watch` with an output queue that is stuck on
purpose. `test/test_gswip.py`, which it starts first, runs the real `grx500-gswip.c` and `grx500-pae.c` on simulated registers. `test/test_vlan.py` does it for the VLANs of `lan1`: without a filter, the same registers as before `0031`;
with one, where each frame goes, on a model made from what the port and the vendor's header say. All of it takes two to five minutes. It proves
neither a speed nor what the real switch answers. The queue that drops frames is a model of what we read in the vendor's source.

Buffers that belong to the hardware are filled with garbage and closed to the CPU: KASAN reports whoever still touches one. A received frame stays closed until the driver
says that the CPU may read it. `test/spread.h` checks the sharing between CPUs: every frame once, whole, in the order of its connection. This kernel has neither the bridge
nor DSA; `test/short_path.h` repeats what they do to a frame, `test/shortcut.h` lets it teach the shortcut. [`profile/check.sh`](profile/README.md#check-that-no-frame-is-damaged) carries frames through the real ones.

```sh
docker build -t wave600-mock research/kernel-6.12/wave600-gen6b/mock
docker run --rm -v "$PWD:/r:ro" -v <port with the patches>:/port:ro wave600-mock sh /r/research/kernel-6.12/datapath/test/run.sh /port
```
