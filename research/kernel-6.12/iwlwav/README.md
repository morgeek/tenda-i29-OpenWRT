# Plan B: MaxLinear's Wi-Fi driver on Linux 6.12, and the simulated chip

Why and what: [`docs/history/WIFI_PLAN_B.md`](../../../docs/history/WIFI_PLAN_B.md). Results: [`docs/history/WIFI_DRIVERS_VM_2026-12-18.md`](../../../docs/history/WIFI_DRIVERS_VM_2026-12-18.md).

**Status 2026-12-21:** plan B is on hold; plan A (the port's `wave600_wifi` + `gen6b` patches) runs the i29's Wi-Fi. On the real chip plan B stops at `data_path_init` (message `0x0407`), [HWF §19](../../../docs/reference/HW_FINDINGS_2026-12-20.md). What the simulated chip proved while the Research CI built both (until 2026-12-21; since then it runs plan A only): both drivers build, load, start the radios, bring up 4 networks and a simulated client joins each with WPA2, with no `BAD` message and no kernel warning. It does **not** prove that the real firmware answers the same way (it runs no firmware), nor throughput, RF behaviour or the real chip's data path; plan A's real-chip results are in [`docs/STATUS.md`](../../../docs/STATUS.md). The CI also caught an intermittent `NULL pointer dereference` in `wave600_dma_poll()` here (D4 there), corrected by `0011`.

| File | What |
|---|---|
| `0001-linux-6.12-grx500.patch` | On `github.com/maxlinear/iwlwav-dev` at `fca8470`: Linux 6.12, the GRX500 (registers without swapping, no `GFP_DMA`), `rx_buffers` parameter, `defconfig-i29` |
| `build.sh` | Builds `compat`, `cfg80211`, `mac80211`, `mtlkroot`, `mtlk` against a built port. Needs `CONFIG_CRYPTO_CMAC` in the kernel (`kmod-crypto-cmac`). By hand since 2026-12-21: the Research CI no longer builds them |
| `firmware-maxlinear.sha256` | The four firmware files that go with this driver. Names and checksums only |
| `vm/wave600b.c` | A WAV600 B0 for QEMU 8.2: registers, firmware stand-in, simulated client. Both firmware interfaces (`WAVE_FW=i29` for `wave600_wifi`) |
| `vm/gen_msgs.py` | Message names and numbers of both generations, for `wave600b.c` |
| `vm/config-malta-wave`, `-release`, `-smp` | Test kernels for QEMU's Malta: with checks (lockdep, DMA debug, SLUB), without, several processors (does not start, see the results) |
| `vm/no_switch.c` | Lets `wave600_wifi` load without the GRX500 switch driver |
| `vm/build.sh`, `vm/run.sh` | The simulated chip as a test (task T43): QEMU with the chip, the malta kernel, both drivers; then the image's system with one driver, `vm/scenario.sh`, `vm/verdict.py`. Run by the CI with plan A only |
| `vm/make_firmware.py` | Dummy firmware files of both drivers, synthetic `PSD.bin` and `cal_wlan0.bin`: the test needs no file of Tenda nor of MaxLinear |

## A trial from RAM with plan B

Done once, on 2026-12-20 (result above); kept as the procedure if plan B is taken up again.

1. The RAM image of a Research CI run, and plan B's modules built from the same port with `sh iwlwav/build.sh` (the CI no longer builds them since 2026-12-21).
2. MaxLinear's firmware, **on your computer, never in Git** (cloning it accepts MaxLinear's licence; the maintainer did on 2026-12-17):
   `git clone https://github.com/maxlinear/wave_fw_bin && git -C wave_fw_bin checkout 'wlan_7.2.300@r1044+a+233+a+37-78e07d'`
3. `python3 tools/i29_wifi_fw.py initrd US_i29V1.0in_V1.0.0.8_ORIG.bin ~/i29-tftp/i29-wifi-b.cpio --maxlinear wave_fw_bin --modules <folder of build.sh>`
4. Same commands as for `i29-wifi.cpio` in [`docs/guides/UART_RAM_BOOT.md`](../../../docs/guides/UART_RAM_BOOT.md), with `i29-wifi-b.cpio`.

## The virtual machine

The Research CI runs it after the image build for plan A only (step "Gate - the Wi-Fi driver of the i29 (plan A) on a simulated
i29 chip"; plan B left the CI on 2026-12-21, maintainer's decision). `PLANS=A` builds plan A only; the default builds both. On
Linux, with a built port:

```sh
sh research/kernel-6.12/iwlwav/vm/build.sh <port> /tmp/wifivm      # QEMU 8.2.2 + chip, malta kernel, plan A and B modules
sh research/kernel-6.12/iwlwav/vm/run.sh <port> /tmp/wifivm A      # then B; about 8 minutes each
python3 research/kernel-6.12/iwlwav/vm/verdict.py --table /tmp/wifivm/run-A   # with the .json of both, the comparison
```

`build.sh` needs `ninja-build libglib2.0-dev libpixman-1-dev libfdt-dev python3-venv pkg-config cpio` besides the port's
build tools, and the network (QEMU's sources and the two `mhi_umi.h`, pinned by checksum). `run.sh` takes the port's
built root as it is (`build_dir/.../target-dir-*`) and adds only the driver's modules, the dummy firmware files and the
scenario. **A run passes** when the scenario ends, the simulated client joins the 4 networks, the chip saw no `BAD`
message, the kernel printed no warning and both radios started; `run-<plan>/` keeps `console.txt` and `wave.log`.

**The start of the chip is checked against the vendor's (W1, 2026-12-18).** As MaxLinear's own code for this chip does it
(`_mtlk_pcie_put_cpus_to_reset`, `_mtlk_pcie_release_cpus_reset`) and in the order of the i29's boot log: each write to a
processor's `MIPS_CTL` right after its secure unlock (`0xAAAA`, then `0x5555`); lower processor 0, lower 1, then upper held
in reset; the firmware copied; lower 0, 20 ms, lower 1, 20 ms, then upper released. Otherwise the chip logs `BAD: start of
the chip`, ignores a write that was not unlocked, and its firmware never answers, as the real chip most likely would. Both
drivers pass; plan A without the wait between two releases, or with the upper processor released before lower 1, fails.
The wait only catches a missing sleep, not a shorter one: with `HZ=100` (the i29's kernel too) `msleep(2)` already lasts
about 20 ms.

**The order of the channel messages is checked since 2026-12-24** (T148), for the firmware interface of the i29 only. The rules
are those of its firmware 6.1.1.72 ([list](../wave600-gen6b/README.md#channel-country-and-radar-the-vendors-order-and-ours)): a VAP that comes or goes after a `SCAN` that no `NORMAL` has closed stops the simulated firmware
with the assert of the real one (2072/0/10, 2118/0/10), as does a channel message without a VAP (620/0/10). `BAD: channel message` says the rest: no power limits before it, a scan that does not say that networks are on the
air, radars looked for where they must not be or the reverse, the regulation code of another region than the one told to this radio. The driver with `0032` to `0034` passes the whole scenario; the finer cases are in
[`../wave600-gen6b/mock`](../wave600-gen6b/mock/README.md).

**So is what the beacons invite the clients to send** (T165): if a network of the i29 says that it takes several kinds of traffic in one frame, the simulated firmware stops as soon as a client is on it, with the assert of the real one
(170/18/4). `wave.log` says `Wi-Fi 6` next to the networks that announce it. With the driver of image 14 the run then fails at the first client, `BAD: firmware assert 170/18/4`; with `0036` it passes.
A network of the i29 that announces more than Intel's driver for this chip, or that asks for no padding behind Wi-Fi 6 frames, is a `BAD` too (T166): here OpenWrt's own scripts and `hostapd` make the beacons from what the driver says.

**A radar can come** (T169): `WAVE_RADAR_MS=n` makes one, n ms after the networks have started on a radar channel. The simulated firmware of the i29 reports it, as the real one, only if `ENABLE_RADAR_INDICATION` has asked for it, and a radar channel without that request is a `BAD`. The scenario of the CI uses no radar
channel; typed on this system, trial [E66](../../../docs/guides/I29_TRIALS.md#on-any-image-not-during-a-watch) waits its minute on channel 52, and `hostapd` leaves the channel when the radar comes.

**A client can stay and sleep, and the firmware can take its time** (T171). `WAVE_STAYS=1`: the simulated client does not leave the last network of `WAVE_STA`; every two seconds it sends an empty frame, which only the chip sees. As the real one, the chip notes it and answers `POLL_CLIENT` with that note. `WAVE_ANSWER_MS=n`: n ms for each request, one after the other. Neither is used by the scenario of the CI. Typed on this system: E76, with a limit of 30 s in place of five minutes.

**A crowd can come** (T170): `WAVE_CROWD=n` adds n clients on each band, on its first open network. They come within seconds, each asks for the address of the i29 (ARP), and they stay; one that is sent away comes back seven seconds later, and all of them when the network does. The simulated firmware of the i29
now gives its station numbers as the real one, 127 for each band, and a number used before it is given or after it is taken back is a `BAD`, as is a frame for one client under the number of another. `wave.log` says `crowd: radio 0: 64 of 65 in 'Maison', 1 refused`.
`CROWD=1 sh run.sh …` plays `vm/crowd.sh` in place of `vm/scenario.sh`: 65 clients on each band, twenty sent away, three stops of the Wi-Fi, and the commands of trial E77. About five minutes; not in the CI yet. `CROWD=127` does it with 128 clients on each band and the limit at 127 (`0072`): one of them is refused.

**The simulated chip keeps the beacon on the air until the next one is due** (T173): it reads the old buffer again when it leaves it, and says `BEACON_TEMPLATE_WAS_SET` then. A buffer that has changed meanwhile is a `BAD`, as is a second change of the same band before that message.

**Once, the chip names a buffer that it does not have** (T174), when the first network goes on the air. A driver that answers it is a `BAD`.

**It has the sensor of the Wi-Fi chip** (`CONFIG_HWMON`, T171), which always answers 62 degrees. Until then the driver found no sensors in this kernel and left out its statistics too.

**The thermal guard** is part of the scenario since 2026-12-18: with both access points up, a radio sensor made up at
112 C, then 100 C. With plan A `i29-thermal` must switch each radio to one transmit antenna and back, the chip seeing
`MC_MAN_SET_ANTENNAS_REQ`, never a TX power change. Plan B may fall back to the TX power (its CoC vendor command answers
`EBUSY` on 6.12, open): reported as `antennes=0`, not a fault; both plans must come back to all antennas.

**Without the i29's antenna tables.** The CI has neither the i29's `PSD.bin` nor its `ProgModel` files. The synthetic
`PSD.bin` holds the platform block of the chip and board (chip `0x0910`, the synthetic calibration's board `0x61`/`E`,
bands, antenna masks) and the two tables plan B cannot do without, both found by the first runs of 2026-12-18:
power limits for the ETSI and FCC regions on channels 1-13 and 36-48, at the centre of every 20, 40 and 80 MHz channel
(made-up values; without the table: "Number of tables (0) too small"; without the centres of the wide channels, 5190 and
5210 MHz, the 5 GHz radio failed and the Wi-Fi was restarted in one run of two), and the antennas of each band, two per radio as on the i29, `0x05` and `0x0A` (without it plan B gives
each radio the card's four antennas, a configuration of this chip it refuses at "MMB_HW_CARD_INIT"). Plan A runs without
any table. The i29's own `PSD.bin` has both tables in the block of its board. The other tables are left out. The `ProgModel` files
are zeros of the i29's sizes: both drivers copy them to the chip without reading them, and the simulated chip runs no
firmware.

Options: `WAVE600_SRC=` other `wave600` sources (they must carry patch 0004), `QEMU=` a QEMU already built with the chip,
`I29_OVERLAY=1` (run.sh) adds `research/kernel-6.12/files` and the Wi-Fi scripts to a port built before they existed,
`TIMEOUT=` seconds for one run (1500).
