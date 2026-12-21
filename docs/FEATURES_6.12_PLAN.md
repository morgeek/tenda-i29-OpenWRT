# New features for the 6.12 image

Requested by the maintainer on 2026-12-17. Target: the Linux 6.12 image only (M7), not the 4.9.206 stock image.
This i29 is an access point next to Home Assistant, a Synology NAS (Docker) and ESP32 devices.
On the i29 (6.12.112, [HW_FINDINGS_2026-12-20.md](HW_FINDINGS_2026-12-20.md) §18, §20-§22): cpufreq switching 800/600/150 MHz, LEDs, `/pro/`, `i29prod`, `i29-mqttd` (present; MQTT traffic to a broker not verified) and `i29-cfgbackup` are in the image and answer on the board; usteer, 802.11r and the other items below were not run there. Each item says where it stands: **read** (code or dumps), **emulated**, **virtual machine**, or **the i29**.

Entry point for features: the UI gap list is [STOCK_UI_PARITY.md](STOCK_UI_PARITY.md); the method and history of the inventory are in [FEATURE_PORT_INVENTORY.md](FEATURE_PORT_INVENTORY.md).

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

### Done on 2026-12-18 (lead): driver, options, profile, thermal limit

Built in the local copy of the Research build. Run on the i29 afterwards: the cpufreq switch (HW_FINDINGS §18); the rest of this section was not re-checked there.

| Piece | Where | Proven where |
|---|---|---|
| Driver `grx500-cpufreq`, built in: 800, 600, 150 MHz, latency 500 us (stock device tree). It changes the CPU divider, bits 12-15 of `CGU_PLL0A_CFG1` (CGU + 0x8, physical `0x16200008`), and nothing else | [`soc/grx500-cpufreq.c`](../research/kernel-6.12/soc/grx500-cpufreq.c) | Compiled in the 6.12 kernel, no warning. Its C source against a model of the register: [`soc/test_grx500_cpufreq.py`](../research/kernel-6.12/soc/test_grx500_cpufreq.py), 19 checks |
| Kernel options: `CPU_FREQ`, governors `userspace` (default), `performance`, `conservative`; `GRX500_GPTC_TIMER` now selects `CPU_SUPPORTS_CPUFREQ` and `MIPS_EXTERNAL_TIMER`, without which MIPS does not even offer the menu | [`config-i29-trim`](../research/kernel-6.12/config-i29-trim), [`soc/995-i29-grx500-cpufreq.patch`](../research/kernel-6.12/soc/995-i29-grx500-cpufreq.patch) | Research CI gate on the kernel `.config` |
| Kernel size: 1,889,735 B, **+11,181 B**, 207,417 B left under 2 MiB | | Local build of 2026-12-18; the CI measures it again |
| The GPTC (200 MHz) as `sched_clock`, as the stock kernel. With `CPU_FREQ` Linux refuses the R4K counter as `sched_clock` and would fall back to jiffies (10 ms) | same patch, `grx500/timer.c` | Compiled |
| `/etc/init.d/i29-cpufreq` (START 20): applies `/etc/i29pro_cpu.profile`, same file and meaning as stock. **No file, nothing written** | [`files/etc/init.d/i29-cpufreq`](../research/kernel-6.12/files/etc/init.d/i29-cpufreq) | `tests/integration/image612_files_it.sh`, real OpenWrt `ash`, sysfs simulated |
| `i29-thermal`: processor at 115 C, CPU held at 150 MHz (`scaling_max_freq`), back to 800 MHz below 110 C: the stock passive trip | [`files/usr/sbin/i29-thermal`](../research/kernel-6.12/files/usr/sbin/i29-thermal) | same test |
| `/pro/` (`setCpuProfile`, the display) | unchanged: it already writes the same sysfs files | |

**Nothing changes at the first start.** The default governor is `userspace`, which keeps the clock U-Boot left (800 MHz in
the stock boot log); the driver writes the register only when user space asks. It also refuses to load, and leaves the
clock alone, on another board, without the GPTC timers, with the CPU on PLL0B (bit 29), or with a divider it does not know.

### What the plan above got wrong (read on 2026-12-18)

- **The vendor clock code in `grx500/clk.c` is not built at all** (not in its `Makefile`). The port uses the generic
  `lantiq/clk.c`, which assumes a CPU fixed at 800 MHz. So there was nothing to switch on: the driver is new.
- **The timers are not the risk.** The 6.12 port takes its time from the GPTC at a fixed 200 MHz (`grx500/timer.c`), as the
  stock kernel (`clocksource: Switched to clocksource gptc`); the GIC timer is not used. `udelay()` and the R4K clock events
  follow a change through Linux's own MIPS notifiers (`arch/mips/kernel/time.c`, `cevt-r4k.c`).
- **The register sequence is the plain one.** The stock kernel (4.9) drives the CPU clock through Intel's `grx500-cpu-clk`
  (stock device tree: `cpuclk`, `reg = <0x8>`, parents `cpu0clk` of PLL0A and `cpu1clk` of PLL0B). Intel's version of that
  driver, posted to linux-mips in 2018, changes the rate with a read-modify-write of the divider field, with no bus
  quiescing; its divider table gives 2 = /3, 3 = /4, 9 = /16 of 2.4 GHz. The older 3.10 code (`clk.c`, not built) also
  stopped bus agents around the write. The stock 4.9 binary itself was not disassembled: the bench read below checks the
  encoding on the chip.

### Proof on the board

1. **On Tenda's system, no serial console needed** ([bench, §5.3](history/BENCH_TESTS_2026-12-19.md#53-cpu-clock-and-temperature-registers)):
   `tools/hwtest/clock_probe.sh speeds`: the register at 800, 600 and 150 MHz. Expected: bits 12-15 = 2, 3, 9, bit 29 = 0, no other bit changes.
2. **On 6.12 from RAM, once it runs**, after everything else of the evening: the kernel log line
   `grx500-cpufreq: CPU at 800 MHz (CGU_PLL0A_CFG1 0x...)`, then
   `echo performance > .../scaling_governor`, `echo 600000 > .../scaling_max_freq`, `cat .../scaling_cur_freq`, the
   register again, `date` against the Mac, a ping; then 150 MHz; then back to 800. Then an hour of `conservative`
   150-800 MHz with traffic, checking that `date` does not drift against NTP and that Wi-Fi and the switch keep working.
   These sysfs commands first ran on a simulated sysfs (the test above); the live switch 800 → 600 → 150 → 800 MHz on the 6.12 kernel passed on the board ([HW_FINDINGS_2026-12-20.md](HW_FINDINGS_2026-12-20.md) §18); the hour of `conservative` with traffic was not run.
3. After that, the default can become `balanced` as on the stock system.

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
- Sent over **MQTT to Home Assistant**. The transport (broker, topics, Discovery, account) is defined by **the MQTT spec** ([`MQTT_HOME_ASSISTANT_SPEC.md`](MQTT_HOME_ASSISTANT_SPEC.md), approved and implemented 2026-12-17). This feature only adds its data to that spec; it does not define its own transport.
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

## L1. The LEDs, as on main (done off-board, 2026-12-18)

The i29 has two LEDs, white (`green_led`) and blue (`red_led`), both plain GPIOs (`gpio1` pins 3 and 4), already in the
6.12 device tree under their stock names. The SSO shift register of Tenda's device tree is the Intel reference board's
(gphy, dect, voip, lte...): nothing of it is known to be wired on the i29, and U-Boot never touches it.

What was missing: the meaning. On `main`, `tools/i29-health-guard.sh --led` runs every minute (white solid = all good,
white blinking = no internet, blue solid = no socket at 1 Gb/s, blue blinking = health alert), `--locate` serves the
"find me" of `/pro/`, and `/pro/` switches the LEDs off at night. The 6.12 image had `/pro/` but not the script: "find me"
failed without a word and the LEDs said nothing. Now:

- `pro/stage.sh` puts the same `i29-health-guard.sh` into the image, and marks the image `owrt`;
- `94-i29-health` adds its cron lines: `--led` every minute, the checks every 5 minutes; OpenWrt's own
  `led-boot`/`led-running` make the white one blink while it starts;
- the cable rule also reads `lan0`/`lan1`, the 6.12 names (`tests/test_leds.py`).

**The health alert (blue blinking, and the webhook of `/pro/`)** now runs on 6.12 too. On an image marked `owrt` the
guard skips what belongs to Tenda's system (its daemons `msgd`/`steerd`, `limitTemperature.sh`, `gPVT`, `ppacmd`, the TX
limits on `wlan0`/`wlan2`, the `ubus.sock` link) and checks instead: `rpcd`, `uhttpd`, `dropbear`, `i29prod` running
(started again if not), `i29-thermal` running, a radio at 95 C or the processor at 115 C (hwmon), the offload engine
`grx500_pae` loaded, low memory, unknown Wi-Fi clients on any interface; same alert flag, same webhook and rate limit.
`tests/test_health612.py` runs the real script in a sandbox, both platforms. Proven in tests and on a virtual machine
(no LED there); on the i29, to check on the first evening.

## Order of work

1. **C0** first: it is a feature the stock image has and the 6.12 image loses. The driver and the timer change can be written and built without the router; the proof waits for the first boot on the board.
2. **F1, F2, F3**: configuration and `/pro/` work can be done and tested on the OpenWrt VM and the hostapd mock without the router. F3 waits for the MQTT spec.
3. **F4 to F6** after that. F5 needs no router feature and can go anytime.
