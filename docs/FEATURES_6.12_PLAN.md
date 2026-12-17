# New features for the 6.12 image

Requested by the maintainer on 2026-12-17. Target: the Linux 6.12 image only (M7), not the 4.9.206 stock image.
This i29 is an access point next to Home Assistant, a Synology NAS (Docker) and ESP32 devices.
Nothing here has run on the i29. Each item says where it stands: **read** (code or dumps), **emulated**, **virtual machine**, or **the i29**.

Priority order, set by the maintainer: **C0** (keep what exists), then **F1, F2, F3**, then F4 to F6.

| # | Feature | What exists today | Main dependency | Router needed? |
|---|---|---|---|---|
| **C0** | Keep CPU frequency scaling (clock drops when the Wi-Fi is quiet) | Stock 4.9: yes. 6.12: **compiled out** | A grx500 cpufreq driver + timer rescaling | Proof: yes |
| **F1** | Fast roaming between access points (802.11r, k, v) | 802.11v and 802.11k in `/pro/` and usteer; no 802.11r | `wave600` driver passing FT and action frames to hostapd | Proof: yes |
| **F2** | Isolated IoT network (ESP32, smart devices) | Guest/IoT SSID wizard with a `guest` zone (stock) | Multi-SSID on 6.12 + fw4 rules | Proof: yes |
| **F3** | Per-device Wi-Fi health history, sent to Home Assistant | Live per-client RSSI sparklines, 24 h ring buffer in `i29prod` | MQTT spec (separate, in progress) | Proof: yes |
| F4 | Automatic channel choice at night | 1-click CSA "optimize" on stock; `csaSwitchChannel` refused on 6.12 | Channel survey and CSA in the driver | Yes |
| F5 | Logs and config backups to the Synology | Remote syslog field in `/pro/`; manual `.tar.gz` backup | None | No |
| F6 | Guest Wi-Fi with QR code, schedule and rate limit | QR generator, Wi-Fi schedules (stock) | F2 + `tc`/nftables limits | Proof: yes |

---

## C0. CPU frequency scaling: keep it on 6.12

### How it works today on the stock image (read)

- The stock kernel registers `cpufreq-dt.0` ([inventory](raw/2026-12-14/inventory_00_recon_overview.txt)). Its device tree (`dumps/2026-12-14/i29.dtb`) has one OPP table shared by the four CPUs (`opp-shared`): **800, 600 and 150 MHz**, `clock-latency` 500 µs. The voltages are named per speed grade (`opp-microvolt-slow0` ... `fast3`), a vendor scheme. No `cpu-supply` regulator.
- The governor is **`conservative`**: it raises the clock when the CPUs get busy and lowers it step by step when they are idle. On this access point, most of the CPU load is Wi-Fi traffic (the `mtlk` interrupt lands on CPU0, RPS on CPU1). So the clock goes down when the Wi-Fi is quiet. It follows CPU load, not the Wi-Fi as such. Read on the i29 on 2026-12-16: 600 MHz, `conservative`, range 600-800 ([fixture](../tests/fixtures/stock-2026-12-16/1-fixtures/getStatus__cpufreq.txt)).
- Three profiles in `/pro/` (`setCpuProfile`, stored in `/etc/i29pro_cpu.profile`, applied again at boot by `tools/i29-health-guard.sh --hw-only`):
  - `performance`: 800 MHz fixed.
  - `balanced` (default): `conservative`, 600-800 MHz.
  - `eco`: `conservative`, 150-800 MHz. Latency rose 4.5× at 150 MHz in the soak of 2026-12-13 ([DELIVERED](DELIVERED.md)).
- Thermal: zone `cpu-thermal`, passive trip at **115 °C** that caps the CPU at OPP level 2 (150 MHz), critical trip at 125 °C. `limitTemperature.sh` acts on the Wi-Fi at 105-110 °C.

### What the 6.12 image has today (read)

- The port (`mordesku/openwrt-tp-link-ax50` at `04bbf10`) carries the vendor clock-change code in `arch/mips/lantiq/grx500/clk.c` (`ltq_set_cpu_hz`, a D0-D3 transition table, rates from 1.2 GHz down, optional voltage scaling `CONFIG_LTQ_CPUFREQ_DVS`). All of it sits under `CONFIG_LTQ_CPU_FREQ`, a symbol the port never defines, and it includes `<cpufreq/ltq_cpufreq.h>`, which the port lacks. No cpufreq driver either. So `ltq_grx500_set_cpu_hz()` returns -1.
- `config-i29-trim` does not enable `CONFIG_CPU_FREQ`. Our DTS has no OPP table and no thermal zone for the CPU.
- Result: **on 6.12 the CPU stays at the clock U-Boot left (or `cpuclk=`)**. The `/pro/` profile switch already writes sysfs only, so it would work as soon as the kernel exposes `cpufreq`; today it finds nothing to write.

### What it takes

1. **Kernel driver.** A small `grx500-cpufreq` driver: frequency table 150/600/800 MHz (the stock OPPs), `target_index` calling the port's `ltq_grx500_set_cpu_hz()`. Plus the missing header and Kconfig symbol so the `clk.c` path builds. `cpufreq-dt` does not fit as is: the Lantiq clocks are not `COMMON_CLK`, and the stock voltage names need vendor code. No voltage scaling: the i29 DT has no CPU regulator (to confirm on the board).
2. **Timers: the main risk.** On this SoC the GIC timer runs from the CPU clock. The vendor code rescales the clocksource and clockevents by hand on every change, with a 4.9 vendor helper (`timekeeping_clocksource_update`) that 6.12 does not have. On 6.12 this has to go through the GIC timer driver's own path (`clockevents_update_freq`, and a clocksource that stays correct or is replaced by one that does not scale). Without it: clock drift, wrong timeouts, possible hangs. Check also that the change does not touch DDR or PCIe clocks (the vendor table also lists a DDR rate).
3. **Kernel options:** `CPU_FREQ`, `CPU_FREQ_GOV_CONSERVATIVE`, `CPU_FREQ_GOV_PERFORMANCE`, `CPU_FREQ_STAT` off, `CPU_THERMAL`, plus the stock thermal zone and cooling map in our DTS. Size: the kernel has 218,598 B left under the 2 MiB read; estimate to measure in CI (a few tens of KiB at most).
4. **User space:** a procd init script that applies `/etc/i29pro_cpu.profile` at boot (the 6.12 image has no `i29-health-guard.sh`), default `balanced`. `/pro/` and `i29prod` read the same sysfs files and need no change.
5. **Optional, Wi-Fi aware:** `i29prod` knows the client count and airtime. It could drop the floor to 150 MHz only when no client is connected, and go back to 600 MHz as soon as one joins. Decide after measuring latency on the board.

**Proof:** emulation cannot change a PLL. On the i29, from RAM first: read `scaling_available_frequencies`, switch the governor, run `iperf3` and a ping latency test at each profile, check that `date` does not drift against NTP over an hour of switching, and that Wi-Fi and the switch keep working.

---

## F1. Fast roaming between access points (802.11r, k, v)

The goal is that a phone or an ESP32 moves from one access point to another without dropping, which matches the reconnection failures seen on 2026-12-16/17.

- **Have:** 802.11v (BSS transition) and 802.11k (neighbour reports, with fleet auto-sync) in `/pro/`; usteer on 6.12 turns both on in hostapd by itself ([STEERING_6.12.md](STEERING_6.12.md)).
- **Missing:** 802.11r (Fast BSS Transition). On 6.12 with full hostapd (`wpad-mbedtls`): `ieee80211r=1`, one `mobility_domain` shared by all access points, `ft_over_ds=0` (over the air is the safer start), `ft_psk_generate_local=1` for WPA2-PSK so no key exchange between APs is needed. The other access points must use the same SSID, PSK and mobility domain.
- **Risk:** some old clients (and some ESP32 SDK versions) fail on an SSID that advertises FT. Offer it per SSID, off for the IoT SSID by default.
- **Depends on** the `wave600` driver being FullMAC: it must pass authentication frames of type FT and 802.11k/v action frames to hostapd. Same open question as steering.
- **`/pro/`:** a switch per SSID, mobility domain derived from the SSID, shown in the fleet view.

## F2. Isolated IoT network

- A dedicated SSID (2.4 GHz, WPA2-PSK, PMF optional, no 802.11r) on its own bridge or VLAN.
- fw4 rules: IoT clients can reach the internet (or not, per choice), DHCP/DNS, **Home Assistant and the MQTT broker only** (addresses and ports set in `/pro/`), and nothing else on the LAN. Client isolation on the SSID (`isolate=1`). mDNS reflection off by default.
- In access-point mode the i29 does not route: isolation means a VLAN to the router, or bridge filtering (nftables `bridge` family, `kmod-nft-bridge` is already in the image). Decide with the maintainer which one fits the home network.
- Builds on the stock Guest/IoT wizard (`configureGuestSsid`) and on multi-SSID in `gen6b` (up to 8 per radio, proven on a mock only).

## F3. Per-device Wi-Fi health, sent to Home Assistant

- Per client: signal, rates, retries and errors, connect and disconnect events with reason codes, band and access point. `i29prod` already keeps a 24 h ring buffer and per-client sparklines; the history per device and the disconnect reasons are new.
- Sent over **MQTT to Home Assistant**. The transport (broker, topics, Discovery, account) is defined by **the MQTT spec being written separately** (2026-12-17, not merged yet). This feature only adds its data to that spec; it does not define its own transport.
- Flash: stays in RAM, as today. History over days lives in Home Assistant.

## F4. Automatic channel choice at night

- A scan of the band (survey of channel busy time), then a channel switch with CSA (no disconnect) at a quiet hour, only when no client is active or traffic is under a threshold. Keep DFS rules; avoid 160 MHz moves that hit radar channels unless asked.
- **Depends on** the driver: channel survey and CSA. `csaSwitchChannel` is refused on 6.12 until the driver announces CSA ([inventory](FEATURE_PORT_INVENTORY.md)).

## F5. Logs and config backups to the Synology

- Logs: `logd` remote syslog (UDP or TCP) to the Synology Log Center. The field already exists in `/pro/` (`log_ip`, `log_port`, `log_proto`); it needs to work on 6.12 and be tested there.
- Config: on each saved change (after the Config Guard confirms it), push a `sysupgrade -b` archive to the NAS (SFTP with a dedicated key, or HTTPS to a small container). Keep the last N on the NAS. Nothing extra written to flash.

## F6. Guest Wi-Fi with QR code

- QR code shown in `/pro/` (the generator exists), on/off schedule (stock Wi-Fi schedules exist), rate limit per client or per SSID (nftables or `tc`; the stock kernel lacked `sch_cake`, 6.12 can have it, size to check).
- Uses the same isolation as F2.

---

## Order of work

1. **C0** first: it is a feature the stock image has and the 6.12 image loses. The driver and the timer change can be written and built without the router; the proof waits for the first boot on the board.
2. **F1, F2, F3**: configuration and `/pro/` work can be done and tested on the OpenWrt VM and the hostapd mock without the router. F3 waits for the MQTT spec.
3. **F4 to F6** after that. F5 needs no router feature and can go anytime.
