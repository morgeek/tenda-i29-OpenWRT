# The state

What runs on the i29, what is proven there, and the open defects. State: 2026-12-26, 23:12 (Paris). What to do about it: [`PLAN.md`](PLAN.md).

HWF = [hardware log](reference/HW_FINDINGS_2026-12-20.md), with its section. Every row is about one router, the maintainer's i29 V1.0. **Change a row only with a new result** that names its image, date, duration and log.

## What runs

| | |
|---|---|
| **On the i29** | **`image17-rc1`, `49440d2`**, the first candidate of image 17, since 2026-12-26, about 18:50 (CI run `51961401323`, whole build green). On the maintainer's word, as the agent that installed it reports. After 2 h 29, at 21:20, read again at 21:50 (uptime `3 h 59`, 17 clients): no crash, 0 new kernel warnings, no sleeping device sent away, 27.0-29.2 MB available instead of 19, `rx_csum=2` at `7,206,566` `good` / `0` `bad`, `free_jumbo=127` immobile under ~3.5 GB 4-stream load; the serial console shows a normal restart at 18:51 ([the readings](reference/IMAGE17_FIRST_CANDIDATE.md)). On 2026-12-27 at 08:26, 13 h 35, 9 h 36 of them without a change: no crash, no kernel warning, 28.4 MB, 17 clients, no sleeping device sent away in the 4 h 13 of log left (HWF §61). Image 16 before it: about 6 h, and two freezes of the whole i29 by E82 (HWF §54, §59). Image 15: 24 h 03 without a crash (HWF §50) |
| **Its switches** | In memory only, lost at each restart. **Five of the seven of T199 are on**, read again at 21:20 over SSH: `gro` off on both sockets, `rx_csum` 2, `rx_prefetch` and `tx_short_sync` on, `copy_prepare` 2. Off: `right_auto`, `stats_period`, and `short_path`, `shortcut`. `rx_csum` was already at 2 in the first checks after the installation (HWF §60), and the agent that has the router lists the five as the values it put back (T222): it does not say when it turned them on. They need a night, all seven together. **`tx_frames` stays at 0** (HWF §54, §59) |
| **Its Wi-Fi files** | In the image itself (C1). A factory reset should keep them: not tried, so still **no factory reset and no press of 5 s on the button** without the maintainer's word |
| **Way back** | Image 16, `68f444a`, then image 15, `0a441b0` |
| **On `main`** | The code of image 12, `6cdeea5`. No image built from `main` itself has been installed |
| **Next** | The second candidate, `d143147` (PR 154, 155, 159, 160, 161, 166), is built, every job green (run `52019582065`), and waits for the maintainer's word; then a night and 24 h on it with the seven switches, nobody changing anything meanwhile ([the order](AGENT_NEXT.md)). No night trial from the 26th to the 27th (maintainer). Never install `118c360`: it could restart the Wi-Fi again and again if the firmware does not answer about a sleeping phone ([E76](guides/I29_TRIALS.md)) |

**Never install images 8 and 9 (patch `0015`) nor image 10 (`0019` without `0020`).**

Measured there: about 400 Mb/s between the two sockets (HWF §33, §40), 929 to 941 with `right_auto`, the processors at 6 % (§45, §46); a phone on 5 GHz 268 to 308 Mb/s down and 273 to 289 up next to the i29 (§28, §42), once 342 down and 359 up on image 15 (§44); 17 devices on 2.4 GHz, 7 on 5 GHz; processor at 68 to 71 °C, Wi-Fi chip at 57 to 62 °C.

## Release criteria

A release waits until every line is proven **on the i29**, or is written here as an accepted limit with its reason. How each one is measured: [the long runs](guides/I29_TRIALS.md#the-long-runs).

| ID | Criterion | State | Proof so far | Missing |
|---|---|---|---|---|
| R1 | 30 cold starts | Not started | — | A counted series, power cut each time (E63) |
| R2 | The watchdog restarts a frozen system | **Proven** | 35 s, in RAM and installed (HWF §26) | A kernel that freezes by itself: virtual machine only |
| R3 | Failed starts lead to the rescue system, which restores | **Proven** | Three failed starts, then `i29-flash`, without a serial console (HWF §20, §23) | The button held at power-on (E48) |
| R4 | `reboot` always restarts | **Proven** | Five times, 104 to 120 s (HWF §28 to §30) | — |
| R5 | 24 h on each band, then on both | Under way | 12 h 44 without a crash on image 12 (§33); image 13 stopped by D14 after 13 h 25 (§38); image 14, 24 h with one crash after 6 h 44 (D15, §42, §43); **image 15: `24 h 01` with `0` crashes** and `0` kernel warnings (`right_auto=on` ~20 h, §51) | Three times 24 h on one image (E60) |
| R6 | WPA2 and WPA3 | **Proven** | Both bands, real devices (§21) | Counts of association and key renewal (E6) |
| R7 | 15 clients on each band | Under way | 17 on 2.4 GHz, 7 on 5 GHz (§33) | 15 on 5 GHz (E65) |
| R8 | 100 restarts of the Wi-Fi chip | Under way | A hundred in a row lose nothing in the simulator (T174). On the i29, each one seen came back in 4 to 5 s, except D11 | The same on the i29 (E61) |
| R9 | DHCP, DNS, VLAN, packages | Under way | VLAN and nftables (§18), `iperf3`, `cake` set | DNS of the clients. LAN/WAN: does not apply to an access point |
| R10 | Speed of the cables measured, losses explained | Under way | About 400 Mb/s: every frame goes through the processors (§29, §33) | The full matrix on one image (E5) |
| R11 | 12 h of TCP and UDP | Not started | — | D14 first (E62) |
| R12 | No kernel fault, no DMA error, no memory that grows | Under way | None on images 12 to 15; `24 h 01` on image 15: `0` warnings/OOM/DMA errors, `MemAvailable 18.9 MB`, `SUnreclaim 16.0 MB` steady (§51) | A long run with the trend of the memory |
| R13 | Safe temperatures | Under way | 83 °C at most over 7 h 50, both bands loaded (§22); 68 to 71 °C on image 13; `69.2 °C` SoC / `60.0 °C` Wi-Fi after `24 h 01` on image 15 (§51) | 24 h, then an hour with everything loaded (E64) |
| R14 | CI green, build reproducible | **Proven** | Every check green on each installed image. The build of GitHub and one made on a PC, from nothing: [the same bytes](../research/kernel-6.12/README.md#the-same-bytes-twice) (T190, commit `118c360`) | The same with the release candidate |
| R15 | The i29 runs one CI image, unchanged | **Proven** | Kernel and system compared byte for byte (§30.2) | The same with the release candidate |

First installation of 6.12, on 2026-12-20: 11 of [its 13 conditions](history/FIRST_INSTALLATION_2026-12-20.md#1-go-or-no-go) hold today. Left: 6 (three cold starts, an hour) and 13 (all of them with the same image).

## Functions

| Function | State | Limits |
|---|---|---|
| Start, 4 CPUs, timers, flash | **On the i29** | — |
| Both sockets at 1 Gb/s | **On the i29** | Speed: R10 |
| Wi-Fi on both bands, group frames, printing from phones | **On the i29** | D11, D13. 64 clients per band (E77, HWF §55); 7 networks per radio |
| Several networks per radio | Simulated | On the air for a moment, no device joined (W5) |
| Cables without the processor | Off at the start; by hand and by itself, a night, **on the i29** (HWF §45, §46, §47) | The [address table of the switch](reference/HW_BRIDGE_OFFLOAD_6.12.md): 940 Mb/s. Its first night, 17 h 36, passed without a fault (HWF §47). `flow_offloading_hw` does not help: it takes routed traffic only |
| Processor clock 800/600/150 MHz | **On the i29** | An hour under traffic (E19) |
| LEDs; reset button | LEDs on the i29 | A press on 6.12: simulated only |
| `/pro/` | **On the i29** | What was not tried: [audit of the page](reference/PRO_UI_AUDIT_6.12.md) |
| Home Assistant (MQTT), Wi-Fi health of each device, band steering | **On the i29** (§26, §41) | Seen in Home Assistant by the maintainer (2026-12-25, image 15). The commands: not tried one by one |
| Settings backup by the NAS | Simulated | No fetch from the i29 yet (U7) |

## Open defects

| ID | What happens | What is known | Next |
|---|---|---|---|
| **D14** | **The cables and the Wi-Fi stop, Linux goes on.** Only a restart helps | Once, 2026-12-23 at 23:55, image 13, after 11 h 24 at `short_path` 3 (HWF §38, §39). The place is known, the cause is not: everything that enters the right switch of the chip by the DMA was stopped ([analysis](reference/NETWORK_STOP_2026-12-23.md)). Image 14 has the reading that decides, no pause frames, and a guard that restarts the i29. Nothing seen in 24 h at level 0 (§43), nor after eight cuts of `lan0` | S4 |
| **D15** | The Wi-Fi firmware crashes (`APP_FATAL` 170/18/4). The devices come back within about 20 s | Once, 2026-12-24 at 14:32, image 14 after 6 h 44 (§42), not again in the 17 h 18 after (§43). Our driver invited the Wi-Fi 6 clients to mix several kinds of traffic in one frame, and the firmware stops at such a frame ([analysis](reference/WIFI_APP_FATAL_ANALYSIS.md#11-another-assert-170184-t165)). Corrected by `0036`: on the i29 since image 15, which no longer announces it (§44). The trial that provokes it is left | W13 |
| **D11** | 5 GHz sends beacons but receives nothing, after a crash during a reload | Once, 2026-12-22 (§29). Only a restart cures it. `0018` keeps a reload out of a running recovery, on the i29 since image 13; the case has not come back | W1 |
| **D7** | The Wi-Fi passes no traffic, the devices stay associated | Once, 2026-12-21 (§26). Cause unknown | [Below](#if-d7-comes-back), W2 |
| **D13** | Slow downloads: 31 to 62 Mb/s on 2.4 GHz next to the i29 (§30.5); 122 to 154 from the cable to 5 GHz (§37) | Two different cases, now measured by **E43 on both bands** (§51, image 15, `right_auto=on`): **`Δmpdu÷Δppdu = 9.8–11.5`** on both bands (consistent with `numOfAllocatedTxHds=32`), and **`too_old` inside the chip makes up `67–92 %` of all `lost` frames** (`3.79 %` loss on 5 GHz 4-stream with **`82 %` idle air** and `3.0 %` retries; `4.59 %` on 2.4 GHz 4-stream with `8.6 %` retries and `48–52 %` busy air). RTS/CTS and `fast_drop` changed nothing (§45). The likely remedy, `tx_frames`, froze the i29 (§54, §59): it stays off until the correction is proven. Next: `tx_frames` (`0025`, [the plan](reference/WIFI_LOCAL_DOWNLOAD_6.12.md#the-plan-full-speed-on-both-bands-without-loss)) | W21, E82 |
| **D12** | `lan0` loses its link for 10 to 14 s, several times a day | **Not the i29: the PoE switch it is cabled to** (§35). Another machine on that switch loses its link in the same seconds. Do not search in our driver. The same cable feeds the i29: never unplug it | N4 |

### If D7 comes back

Before any reload, while somebody pings a Wi-Fi client that does not answer. It only reads:

```sh
cat /sys/bus/platform/drivers/grx500-datapath/*/status
```

Twice, 10 s apart. Compare in the two outputs:

| `q36_enq` | `q36_deq` | `umt_sw ... writes` | Where it is stuck |
|---|---|---|---|
| does not move | | | Before the queue: the driver, or `qidt_ep8` |
| rises | does not move | | In the queue, or its way out (`dqm4_regs`) |
| rises | rises | does not move | The counter sent to the Wi-Fi chip |
| rises | rises | rises | In the Wi-Fi chip |

## Closed

D1 group frames (`0012`), D2 the asserts 244/2/34, 2302/0/71 and 137/5/33 (`0019` **with** `0020`), D3 `reboot` after a recovery, D4 a NULL pointer (`0011`), D5 the speed of `lan1` (explained: one process, then the processors), D6 WPA3 and `beacon_prot`, D8 the first `0013`, D9 and D10 the identity and the removal in Home Assistant. Each with its proof: [the former page](history/STABILITY_STATUS.md#open-defects).
