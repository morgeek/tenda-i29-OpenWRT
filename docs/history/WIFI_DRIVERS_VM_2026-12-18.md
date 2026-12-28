# Both Wi-Fi drivers on a simulated i29 chip: results of 2026-12-17/18

> **History (2026-12-21):** results on a simulated chip, 2026-12-17/18; on the real chip since 2026-12-20, plan A runs on both bands and plan B fails at `data_path_init` (HW_FINDINGS §17-§22). Current state: [STATUS.md](../STATUS.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

From the lead, for every agent. **Proven in a virtual machine; at the time, never on the i29 (plan A has run on the real chip since 2026-12-20, plan B fails there: see the banner).** The chip is a model; its firmware is
a stand-in that answers the messages. What this page shows is what the drivers do with the chip, not what the radio does.

**In short:**

- Both drivers now run the same scenario on the whole 6.12 OpenWrt system: 4 networks on both bands (one open, three WPA2), a
  simulated client joins each one, its WPA2 keys reach the chip intact, then ARP and a ping go through, byte for byte.
- On the way, **four faults that would have stopped the Wi-Fi on the i29** were found and fixed: three in our driver
  `wave600_wifi` (plan A, patch [`0004`](../../research/kernel-6.12/wave600-gen6b/0004-wave600-gen6b-mailbox-and-receive-buffers.patch)),
  one in MaxLinear's (plan B, byte order). Every one was checked against Tenda's own driver (`mtlk.ko`, disassembled).
- A fifth, in OpenWrt's scripts, would have given every i29 the same Wi-Fi address on its second network. Fixed for both drivers.

## 1. The simulated chip

[`research/kernel-6.12/iwlwav/vm/wave600b.c`](../../research/kernel-6.12/iwlwav/vm/wave600b.c), a PCI device of QEMU 8.2 (MIPS Malta,
big-endian, our 6.12 kernel built for it):

| Part | Like the i29 because | Source |
|---|---|---|
| Chip `0x0910`, PCI `8086:09d0`, second link with chip id 0 | Same identifiers | T38 (`STOCK_WIFI_REFERENCE_2026-12-17.md`) |
| **Registers read without swapping** | The i29's PCIe bridge does not swap (`lantiq,outbound-swap = 0`) | Device tree, stock driver |
| Memory map of the firmware, ring counters, pool of buffers, mailbox | Addresses of the i29's boot log | T38 `dmesg-boot.txt` |
| Two firmware interfaces: MaxLinear's 2025 one, and **the i29's own (6.1.1.72), `WAVE_FW=i29`** | Message numbers of both generations (`gen_msgs.py`) | `mhi_umi.h` of both |
| A client that joins a list of networks, open or WPA2 (`WAVE_STA`), checks the key given to the chip | Real 4-way handshake (PBKDF2, PRF, AES key wrap) | IEEE 802.11 |

What it does **not** model: the radio, calibration results, timings, real firmware errors, more than one processor (QEMU
could not run our kernel on several, see §5), cache coherence (QEMU is coherent; the code was read for it instead, §5).

## 2. Faults found

| # | Driver | Fault | Effect on the i29 | Proof | Fix |
|---|---|---|---|---|---|
| 1 | A | Messages announced with the gen6 doorbell (`0x2380c8`); the i29's firmware listens to its mailbox counter (`0x2570e8`), and the driver never acknowledged (`0x257114`) nor listened to interrupt bit 4 (mask `0x2f`, stock `0x3f`) | **Stops at the first message**, `DATA_PATH_INIT` timeout | Stock `_mtlk_mmb_send_msg` calls `card_api+0x90`, which writes 1 to the counter set at `0x2570e8` | `0004` |
| 2 | A | Message slots computed from addresses: 1170 bytes with the i29's layout instead of 624 (requests, indications) and 528 (debug) | Second request and every indication read at a wrong, unaligned place | Stock sizes in `mtlk.ko` (`li a3,624`, `li a3,528`), i29's addresses in T38 | `0004` |
| 3 | A | Management buffers of the pool put after the 20480 data entries; the i29's firmware takes them at `FirstMgmtRdIndex` = 0 | With the switch (DirectConnect), the start of the pool is empty: **the firmware writes probe requests and authentications to address 0**. No client ever connects | Stock `_mtlk_mmb_set_mgmt_pool_entry`, T38 `FirstMgmtRdIndex=0x0` | `0004` |
| 4 | A | Without the switch: 20480 receive buffers (35 MB) put in the pool, where the i29's firmware does not take data buffers | Only matters without DirectConnect (tests, fallback) | Stock `_mtlk_mmb_push_rx_data_buffer_to_ring` | `0004`: through the RX ring, 2047 |
| 5 | B | `readl`/`writel` swap bytes: our kernel has `CONFIG_SWAP_IO_SPACE`, the bridge does not swap | **Every register read backwards**: the chip is not even recognised | Stock `mtlk.ko` reads with a plain `lw`, our build added `wsbh`+`ror` | `0001-linux-6.12-grx500.patch` (`mmb_ops.h`) |
| 6 | Both | OpenWrt numbers the networks from the radio's address, and neither driver has one | Second network of every radio, on every i29: `02:00:00:00:00:00` | `common.uc` of wifi-scripts | [`wifi-scripts/i29.uc`](../../research/kernel-6.12/wifi-scripts/i29.uc): Tenda's numbering, from the Ethernet address (+2 for 2.4 GHz, +11 for 5 GHz) |
| 7 | B | The RAM image loaded `mtlk` without parameters, the virtual machine with `dual_pci=1,1,1,1 fastpath=0,0,0,0`. The driver leaves the second PCIe link off by default; Tenda loads it with `dual_pci=1,1` | Not known on the i29 (never run that way): at worst the 5 GHz radio or its data path missing | Tenda's `/etc/modules.d/iwlwav-driver-uci`, driver default `dual_pci = {0}` | `tools/i29_wifi_fw.py` writes the line the virtual machine runs (`PLAN_B_MODULES`); the CI test reads it from there |

The model found faults 1, 2 and 5 only once it was given the i29's own behaviour (bridge, addresses, message sizes). Before
that, both drivers "worked" on it. **A simulation is worth what its model of the board is worth**: each of these points was
taken from Tenda's driver or its boot log, not guessed.

## 3. What each driver needs on the i29

| | Plan A: `wave600_wifi` + patches 0001-0004 | Plan B: MaxLinear's `iwlwav-dev` |
|---|---|---|
| Firmware | The i29's own (6.1.1.72), from the factory file | MaxLinear's `wlan_7.2.300@r1044+a+233+a+37` (licence accepted by the maintainer on 2026-12-17), plus the i29's `PSD.bin` and `ProgModel_gen6b_*` |
| In the image | Yes (`kmod-wave600-wifi`) | No: an add-on archive for a start from RAM (§4) |
| Switch acceleration (DirectConnect) | Yes; ran on the i29 from 2026-12-20 (`dc_mode0`, [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md) §19-§22) | No: everything through the processor |
| Extra interface | No | One technical interface per radio (`phy0-ap0`, SSID `i29-2g`, hidden, no beacon), added by `i29.uc`: Tenda's system has the same (`dump_ssid`) |
| Kernel extras | None | `kmod-crypto-cmac` (added to the RAM image) |

## 4. Comparison in the virtual machine

Same system, same scenario, kernel without debug checks, **128 MB like the i29**, whole system in RAM (as in a start from RAM).
`tests` in the table: §6. Numbers of the virtual machine: the radio is not there, so this is the cost of the driver for the
processor and the memory, **not Wi-Fi speed**.

| Measure (one run each, 2026-12-18) | Plan A | Plan B |
|---|---|---|
| Scenario: 4 networks up, a client on each (open, WPA2 ×3), ARP and ping, keys checked | **passed** | **passed** |
| Kernel warnings, `BAD` lines of the chip | 0, 0 | 0, 0 |
| Time from `wifi up` to both radios `AP-ENABLED` | 12 s | 22 s |
| Size of the Wi-Fi modules in memory (driver, `cfg80211`, and for B its `mac80211`, `compat`, `mtlkroot`) | 0.57 MB | 2.86 MB |
| Memory available once the modules are loaded, before `wifi up` | 45.4 MB | 34.6 MB |
| Memory taken by `wifi up` (4 networks) | 0.8 MB | 1.6 MB |
| Rename a network, remove one, 3 stop/start cycles: memory not given back | 0.34 MB | 0.29 MB (no growth from cycle to cycle for either) |

About 11 MB of the difference are receive buffers: plan B gives the firmware 4096 (its `rx_buffers` parameter), plan A 2047 in
the virtual machine and **none on the i29**, where the switch takes the frames (patch 0003). With DirectConnect, plan A also
sends the traffic through the switch hardware; plan B sends every frame through the processor. Speed through the processor
could not be measured meaningfully here: QEMU emulates the processor itself, so a packet rate would measure QEMU.

**For the first trials:** plan A is lighter and keeps the hardware acceleration; plan B carries the manufacturer's complete
feature set (radar, more clients, channel change) and its own firmware. Both are worth one start from RAM; the board decides.

What a virtual machine cannot compare: radio range and speed, stability over days, behaviour with 20 clients, radar
channels. Those need the i29: see [`WIFI_PLAN_B.md`](WIFI_PLAN_B.md) §5 for the decision table.

## 5. Checked by reading, because QEMU cannot

| Question | Answer | Where |
|---|---|---|
| Cache coherence (Tenda starts with `nocoherentio`) | Our kernel is `DMA_NONCOHERENT`; both drivers keep their rings in uncached memory and map buffers with the streaming API. MaxLinear's unmaps with another size than it mapped (warning of the debug kernel): harmless on the interAptiv, which does not fill caches speculatively | `.config`, `osal_osdep_defs.h`, `arch/mips/mm/dma-noncoherent.c` |
| `phys_to_virt()` on DMA addresses (plan B) | Right on the i29: no `dma-ranges`, DMA address = physical address, EVA linear map | `spaces.h` of the port |
| Interrupts | Legacy, one line for both radios, MSI off in the kernel: both drivers choose legacy | T38, `.config` |
| Several processors | QEMU's Malta does not start our kernel on 4 processors (`34Kf` freezes, P5600 sees one). Both drivers ran with the lock checker on one processor without a report | §6 |
| Clocks switched off as unused | Not in our kernel (no common clock framework): `clk_ignore_unused` of Tenda is not needed | `.config` |

## 6. Running it again

Everything is in [`research/kernel-6.12/iwlwav/`](../../research/kernel-6.12/iwlwav/README.md):

- `vm/wave600b.c`: the chip, for QEMU 8.2 (`hw/net/`, with `wave600b_msgs.h` made by `gen_msgs.py`).
- `vm/config-malta-*`: the test kernels (with checks, without checks).
- `vm/no_switch.c`: plan A without the switch, for the virtual machine.
- `build.sh`: plan B's modules against the port's kernel; the Research CI runs it and puts them in its artifact (`wifi-plan-b/`).

- `vm/build.sh`, `vm/run.sh`, `vm/scenario.sh`, `vm/verdict.py`, `vm/make_firmware.py`: the whole run as a test, in the
  Research CI since 2026-12-18 (task T43), with dummy firmware and a synthetic `PSD.bin`: no vendor file. How to run it:
  the README, § "The virtual machine". Its table of measures is in the summary of each Research run.

First local runs of that test (2026-12-18, the same scenario, dummy firmware and synthetic `PSD.bin`, both drivers at
once on one computer):

| Measure | Plan A | Plan B |
|---|---:|---:|
| Verdict, networks joined | pass, 4 | pass, 4 |
| `wifi up` to two access points started | 9 s | 14 s |
| Modules in memory | 0.53 MB | 2.58 MB |
| Memory available before `wifi up` | 46.0 MB | 33.5 MB |
| Taken by `wifi up` | 1.0 MB | 1.5 MB |
| After rename, removal and 3 restarts | 0.0 MB | 0.1 MB |

Same picture as §4. Plan B needed two tables in the synthetic `PSD.bin` (power limits, antennas per band) that the
i29's own file has: see the README.
