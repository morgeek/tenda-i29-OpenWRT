# Engineering Roadmap — Tenda i29 V1.0 OpenWrt Pro

This document captures verified hardware quick wins already delivered and concrete engineering tracks to push the **Intel/Lantiq GRX350 (`xrx500`) + WAV600 (`mtlk.ko`) + `128 MiB` RAM** platform even further while respecting its real silicon and kernel boundaries.

---

## Recently Completed Hardware Quick Wins

- **GSWIP Hardware RMON on `eth1` (`switch_cli dev=1 GSW_RMON_PORT_GET nPortId=15`):** Because >99 % of bridged traffic traverses Intel PPA/`MPEFW` hardware offload, Linux `/proc/net/dev` misses most bytes on `eth1`. `i29pro` now reads true Gigabit switch RMON byte, FCS error, and drop counters (cached 2 s), labeled `eth1 (HW)` in `/pro/`.
- **Real Intel `mtlk` Wi-Fi 6 PHY Rates & SNR (`/proc/net/mtlk/<ifname>/PeerFlowStatus`):** Zero-fork `/proc` parser replaces the broken `6.0 MBit/s` / `1.0 MBit/s` `nl80211` `iw` output with real last TX/RX PHY bitrates (up to `1200+ Mbps`), per-antenna SNR (dB), and short-term RSSI fallback for sleeping stations.
- **Persistent Auto-RPS across Wi-Fi reloads (`/etc/hotplug.d/net/99-i29-rps`):** Re-applies `rps_cpus=2` (`CPU1` only, leaving `Core 1` `CPU2`/`cbm_dqm` + `CPU3`/`MPEFW` uncontended) automatically whenever `eth1`, `eth0_4`, `wlan2.1`, or `wlan0.1` comes up.
- **Hardware Red LED Health Indicator (`tools/i29-health-guard.sh`):** Monitors core services, `limitTemperature.sh`, radio temperature (`< 95 °C`), `MemAvailable`, and Intel PPA acceleration; blinks `/sys/class/leds/red_led` (`timer` trigger) on anomaly and clears it on recovery without disturbing the green LED night schedule.
- **Installable PWA (`manifest.json` + `icon.svg`):** Lets phones and laptops install `/pro/` as a standalone app.
- **Persistent In-RAM Telemetry Ring Buffer (`/tmp/i29_hist.json`, 0 flash writes):** Samples RMON `eth1`, Wi-Fi throughput, radio temp, CPU, and client counts (`120` slots, recorded during polls and 5-min cron) so `/pro/` sparklines open with populated history immediately.
- **Radio Noise Floor, `mtlk` General Stats, Roaming Timeline & A/B RF Comparator:** `i29pro` collects `iw survey` noise floor (`-97 dBm` on 5 GHz), `/proc/net/mtlk/*/General` disconnections/RX drops, and `getRoamingEvents` from `hostapd` syslog; `/pro/` includes the live Roaming Timeline and a browser-persisted A/B RF Snapshot Comparator across `EN / FR / DE / ES`.

---

## Track 1 — Native C `ubus` Daemon (`i29prod`) & 24 h RAM Ring Buffer *(Highest Architectural ROI)*

- **Why:** Today `/usr/libexec/rpcd/i29pro` (Lua) and `/www/cgi-bin/metrics` (Lua CGI) spawn an interpreter per request (`~129 ms` warm `getStatus`).
- **Design:** Cross-compile a single pure-C `mips_mips32` daemon (`-mno-mips16`, linked to `libubus`, `libubox`, `libblobmsg_json` via the OpenWrt 19.07.1 `lantiq/xrx500` SDK inside Docker/GitHub Actions):
  - **`< 5–10 ms` `/ubus` calls** and zero-fork Prometheus `/metrics` serving (eliminating Lua CPU spikes during 15 s scrapes).
  - **Persistent 6 h / 24 h in-RAM ring buffer** (`~150 KiB` fixed RSS, 0 flash writes) sampling hardware RMON throughput, `PeerFlowStatus` aggregate rates, radio temperature, CPU, and client counts every 10 s — opening `/pro/` immediately displays historical charts instead of starting blank.
  - Direct `/proc` + netlink/ioctl reads eliminating remaining `io.popen()` calls (`iw`, `switch_cli`, `ppacmd`).

---

## Track 2 — Deeper Intel `WAV600` Counters

- **Per-Radio Airtime / Channel Busy & OFDMA Counters:** Surface `dwpal_cli` / `PeerFlowStatus` airtime efficiency, channel busy percentage, and OFDMA/MU-MIMO/beamforming hardware counters in `/pro/`.

---

## Track 3 — Unused Silicon Capabilities (GRX350 Hardware Offload)

Live inspection of `/proc/interrupts`, `lsmod`, `switch_cli`, and `/sys` identified real hardware blocks currently idle:

1. **Hardware Crypto Engine (`SafeXcel` / `EIP-97 IPSec`, `ltq_crypto.ko`, IRQ 27/28, `0` interrupts today):**
   - For router-mode deployments, integrate optional **`strongSwan` IPSec / IKEv2** offloaded to EIP-97 + `MPEFW` for multi-hundred-Mbps site-to-site or remote VPN with minimal CPU usage.
   - For pure AP-mode deployments where VPN/tunneling is unused, evaluate unloading zero-refcount kernel modules (`vxlan`, `bonding`, `af_key`, `xfrm_user`, `speed_test`, `network_topology`) to reclaim `~500–800 KiB` of kernel slab RAM safely.
2. **Intel GSWIP 8-Queue Hardware QoS (`qosd` / `TMU`), VLAN Mirroring & Storm Control (`switch_cli`):**
   - Expose wire-speed GSWIP hardware features (port mirroring for packet capture, broadcast/multicast storm control, hardware MAC table, and 8-queue DiffServ/802.1p prioritization via `TMU`) without bypassing Intel PPA offload.
3. **Second Gigabit Port (`eth0_4` / `gswl`) & GPIO Reset Button (`gpio_button_hotplug`):**
   - Expose clear LAN switch/trunk role helpers for `eth0_4` (`gswl`, useful for chaining a NAS or second AP).
   - Map short button presses (< 2 s, strictly avoiding the 5–10 s factory-reset/failsafe holds) via `/etc/rc.button/` to toggle stealth front LEDs or the Guest/IoT SSID.

---

## Track 4 — Asset Compression, Community Firmware Validation & CI

- **Gzip Static Serving for `/pro/`:** Stock OpenWrt 19.07.1 `/usr/sbin/uhttpd` (confirmed via `strings`) lacks `Content-Encoding: gzip` support for pre-compressed `.gz` assets. Shipping a custom-built `uhttpd` or serving `/pro/` directly from the Track 1 C daemon with pre-gzipped assets would cut transfer size (`~166 KiB` → `~45 KiB`) and reclaim **`~115 KiB` of `/overlay` flash**.
- **Hardware Flash Verification of `i29_pro.bin`:** `v3.0.0` `i29_pro.bin` passes wrapper, kernel, and SquashFS verification; once confirmed flashed end-to-end on real hardware (serial/test unit or community report), remove the *not yet flash-tested* caveat and keep CI/workflow builds aligned with each release tag.

---

## Hard Platform Ceilings (Honest Limits)

- **Kernel `4.9.206` is locked:** Closed-source `mtlk.ko` (Wi-Fi 6 AX3000) and `ppa_api.ko` (`MPEFW`) prevent upgrading to mainline OpenWrt 23.05/24.10 while keeping AX3000 + PPA offload. Kernel lacks native **WireGuard**, **TCP BBR**, **`sch_cake`**, **`sch_fq_codel`**, and **`zram`**.
- **Physical `1 Gbps` Ethernet ceiling:** `eth1` and `eth0_4` are 1000BASE-T ports (`~940 Mbps` practical ceiling).
- **`128 MiB` RAM & `16 MiB` SPI NOR (`3 MiB` JFFS2 overlay):** Any heavy on-router services (adblock DNS lists, full packet capture) must stay streaming/off-device or inside SquashFS builds.
