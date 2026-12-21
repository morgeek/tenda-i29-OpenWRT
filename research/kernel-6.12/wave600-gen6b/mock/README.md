# wave600 driver on a fake firmware

Runs the real driver code without the chip. It shows what the driver asks the firmware and what it does with
the frames. It does **not** show that the real firmware answers the same way.

**What it proves today (CI):** the driver's logic with several SSIDs, WPA2 clients, a firmware crash and recovery, and module removal, under KASAN, lockdep and kmemleak, on a fake firmware. The real i29 has run the same driver (plan A) on both bands with real clients since 2026-12-20, but several networks per radio were never run on the real chip ([`docs/STABILITY_STATUS.md`](../../../../docs/STABILITY_STATUS.md) F4). What it does **not** prove: the real firmware's replies, the DirectConnect broadcast/multicast path (D1 there), the firmware asserts seen on the board (D2), throughput or RF.

**DirectConnect frames:** the fake firmware reads DW0 of a frame sent through DirectConnect as the real one does (iwlwav ugw_8.4.2: group flag bit 13, VAP 12:8, group index or station ID): a group frame without the flag, or a unicast one with it, is a violation. That is how the broadcast blackout of the i29 shows here without patch `0010`. **Fixed CI finding:** the intermittent `NULL pointer dereference` in `wave600_dma_poll()` (D4) came from a diagnostic reading a ring that the fake firmware does not have; patch `0011`.

**DirectConnect receive buffers:** the `prefetch` command gives the driver a DMA1-TX ring whose descriptors are read (OWN cleared) but whose frames are not. A buffer returned to the firmware then is a violation: without patch `0013` the driver returns all 8. The hardware that returns them instead (UMT, DMA channel) is **not** simulated.

- `wave600_mock.c`: a WAV600 in memory. The cfg80211, station, VAP, message, DMA and recovery files of the
  driver are compiled unchanged, with the three interface-lookup functions of `grx500-datapath.c`. The fake
  firmware keeps track of VAPs and stations and counts every request the vendor driver would not send.
- `scenario.py`: three SSIDs with the hostapd version of the OpenWrt port, WPA2 clients, traffic, forged
  addresses, a client that changes SSID, a firmware crash, removal of one SSID, module removal.
- `kernel.config`: a Linux 6.12 test kernel with KASAN, lockdep and kmemleak.

```sh
docker build -t wave600-mock research/kernel-6.12/wave600-gen6b/mock
# PORT = the OpenWrt port with the patches 00*.patch applied
F=/port/target/linux/lantiq/files
docker run --rm -v "$PORT:/port:ro" -v "$PWD:/i29:ro" wave600-mock \
  sh /i29/research/kernel-6.12/wave600-gen6b/mock/run.sh $F/drivers/net/wireless/intel/wave600 \
  $F/drivers/net/ethernet/grx500-datapath.c $F/include/linux/grx500-dcdp.h
```

Four runs of about two minutes: i29 and AX50 firmware interfaces, each through the switch and through the
host rings. Pass `1:1` (gen6b:switch) at the end for one only.
