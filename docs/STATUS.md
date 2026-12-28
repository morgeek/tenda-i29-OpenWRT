# The state

What runs on the i29, what is proven there, and the open defects. State: 2026-12-28, 23:30 (Paris). What to do about it: [`PLAN.md`](PLAN.md).

HWF = [hardware log](reference/HW_FINDINGS_2026-12-20.md), with its section. Every row is about one router, the maintainer's i29 V1.0. **Change a row only with a new result** that names its image, date, duration and log.

## What runs

| | |
|---|---|
| **On the i29** | **`v1.0.0-rc1`, `d29ba5c`** kernel + live `/pro/` userspace updated to `v5.0.0`/`v5.1` (`rpcd/i29pro`, `i29-health-guard.sh`, `/www/pro/*`): `0` firmware crash, `0` kernel warning, `/overlay` `15 %`, `getHealth` `ok:true` (`alerts:[]`), `last_reset` (`normal`). **Defaults active from boot:** `tx_frames=2048`, `q35/q36=2048`, `IRQ47→CPU1`, `umt_adaptive=Y`, `rx_prefetch=Y`, `tx_short_sync=Y`, `copy_prepare=2`, `stats_period=2`, `right_auto=on`. **Live checks:** `515.9 / 319.0 Mbps / 12 ms` phone (`HE80`), `461.3 Mb/s` (`LAN0 → 5 GHz`), `929–941 Mb/s` wired, `4.1 s` freeze-free chip recovery (`J1`), `phy0-ap1` (`0062`) `.152` + Internet + `block_lan=true`, `E73` live scan, `E8`/`E71` backup (`11.1 KB`), `E50` (`/pro/` upgrade), `led.mode=off` (`alert=0`). |
| **Its switches** | All persisted in image (`tx_frames=2048`, `q35/q36=2048`, `IRQ47→CPU1`, `umt_adaptive=Y`, `T199`, `T238`). Multi-SSID on 2.4 GHz (`D16`) fixed (`0062`). |
| **Its Wi-Fi files** | Bundled in the `tenda_i29-guard` image (`i29_wifi_fw.py`). A factory reset should keep them: not tried, so still **no factory reset and no press of 5 s on the button** without the maintainer's word |
| **Way back** | `db6d62e`, `7055aec`, then `image17-rc2`, `d143147` |
| **On `main`** | Synced with `dev` at `f659a91` (`dev-latest` fallback in `round612`, PR `#188` merged). Release `v5.0.0` holds source only; **`v6` (`PR #190`, `EQM8 / TMU q28` from `mordesku/alpha-7`)** is in CI validation |
| **Next** | Finish `v6` (`PR #190`) CI, flash complete `v6` `.bin` (with Wi-Fi blobs in `/rom`), merge `PR #189` / `PR #190` / `PR #191`, run `72 h` soak on `v6`, then cut release `v6.0.0` ([the order](AGENT_NEXT.md)). Never install `118c360` ([E76](guides/I29_TRIALS.md)) |

**Never install images 8 and 9 (patch `0015`) nor image 10 (`0019` without `0020`).**

Measured on the i29: **`929–941 Mb/s`** wired (`right_auto=on`, `min 850.7 / avg 931.1 Mb/s`, `0 s < 800`, UDP `600 Mb/s` `0.000 %` loss, CPUs at `6 %`, HWF §45–§46, §55); **`515.9 / 319.0 Mbps / 12 ms`** phone on 5 GHz `HE80` and **`461.3 Mb/s`** `LAN0 → 5 GHz` with `tx_frames=2048` + `q35/q36=2048` (HWF §63–§64); 17 devices on 2.4 GHz, 7 on 5 GHz; processor `68–71 °C`, Wi-Fi chip `57–62 °C`.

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
| Several networks per radio | **On the i29** (`v1.0.0-rc1`, 2026-12-28) | A second network on 2.4 GHz, one phone, with the Internet (D16, closed by `0062`). Three networks: simulated |
| Cables without the processor | **On by default (`right_auto=on`) on the i29** (HWF §45–§47, §55) | The [address table of the switch](reference/HW_BRIDGE_OFFLOAD_6.12.md): `929–941 Mb/s` (`0 s < 800`, UDP `0.000 %` loss). `flow_offloading_hw` stays off: routed traffic only |
| Processor clock 800/600/150 MHz | **On the i29** | An hour under traffic (E19) |
| LEDs; reset button | LEDs on the i29 | A press on 6.12: simulated only |
| `/pro/` | **On the i29** | Checked on phone (`d143147`, 2026-12-27) + `E34` `0` failures (§52). What was not tried: [audit of the page](reference/PRO_UI_AUDIT_6.12.md) |
| Home Assistant (MQTT), Wi-Fi health of each device, band steering | **On the i29** (§26, §41, §52) | Seen in Home Assistant by the maintainer (2026-12-25, image 15). `E30` `led` + `config_backup` passed (§52); remaining commands not tried |
| Settings backup by the NAS | Simulated | No fetch from the i29 yet (U7) |

## Open defects

No blocking defects remain open on `v1.0.0-rc1` / `v5.0.0` / `v6`. One low-level observability/driver follow-up is tracked:

| ID | What happens | What is known | Next |
|---|---|---|---|
| **T257** | Rare switch buffers left unreturned (`-71`) after a Wi-Fi chip recovery with `tx_frames=2048` (reclaimed on reboot) | Recovery itself is freeze-free (`4.1 s`, `0` freeze, HWF §63–§64). Count is exposed in `/pro/` and alerted once per new count by `i29-health-guard.sh` | Reproduce in `wave600_mock.c` (100 restarts, 0 lost) |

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

- **D1–D6, D8–D10:** D1 group frames (`0012`), D2 asserts (`0019` **with** `0020`), D3 `reboot` after recovery, D4 NULL pointer (`0011`), D5 `lan1` speed, D6 WPA3/`beacon_prot`, D8 first `0013`, D9/D10 HA identity/removal ([former page](history/STABILITY_STATUS.md#open-defects)).
- **D7, D11, D15, D17 (Wi-Fi stability):** D11 fixed by `0018` (`10/10` concurrent reloads, §53); D15 fixed by `0036` (image 15+); D7 (seen once 2026-12-21) and D17 (freeze-free `4.1 s` recovery) closed by maintainer decision — not reproduced on current `v1.0.0-rc1`/`v5.0.0` images.
- **D12, D14 (Wired / external switch):** D12 is the external PoE switch dropping its port (not the i29, §35); D14 only occurred once at `short_path=3` (permanently off, `short_path=0`, 0 recurrence) — closed by maintainer decision (2026-12-29).
- **D13 (Wi-Fi throughput):** resolved by default `tx_frames=2048` + `q35/q36=2048` + `IRQ47→CPU1` + `umt_adaptive=Y` (`515.9 / 319.0 Mbps` phone `HE80`, `461.3 Mb/s` wired → 5 GHz, HWF §63–§64) — closed by maintainer decision (2026-12-29).
- **D16 (2nd 2.4 GHz SSID `phy0-ap1`):** fixed by `0062` (`ep_bit=1` / `0x0800`), verified live on `v1.0.0-rc1` (`.152` + Internet + `block_lan=true`, `rx_unknown_sender=0`).
