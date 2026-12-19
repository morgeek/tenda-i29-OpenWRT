# wave600 driver on a fake firmware

Runs the real driver code without the chip. It shows what the driver asks the firmware and what it does with
the frames. It does **not** show that the real firmware answers the same way.

- `wave600_mock.c`: a WAV600 in memory. The cfg80211, station, VAP, message, DMA and recovery files of the
  driver are compiled unchanged, with the three interface-lookup functions of `grx500-datapath.c`. The fake
  firmware keeps track of VAPs and stations and counts every request the vendor driver would not send.
- `scenario.py`: three SSIDs with the hostapd version of the OpenWrt port, WPA2 clients, traffic, forged
  addresses, a client that changes SSID, a firmware crash, removal of one SSID, module removal.
- `kernel.config`: a Linux 6.12 test kernel with KASAN, lockdep and kmemleak.

```sh
docker build -t wave600-mock research/kernel-6.12/wave600-gen6b/mock
# PORT = the OpenWrt port with the patches 000*.patch applied
F=/port/target/linux/lantiq/files
docker run --rm -v "$PORT:/port:ro" -v "$PWD:/i29:ro" wave600-mock \
  sh /i29/research/kernel-6.12/wave600-gen6b/mock/run.sh $F/drivers/net/wireless/intel/wave600 \
  $F/drivers/net/ethernet/grx500-datapath.c $F/include/linux/grx500-dcdp.h
```

Four runs of about two minutes: i29 and AX50 firmware interfaces, each through the switch and through the
host rings. Pass `1:1` (gen6b:switch) at the end for one only.
