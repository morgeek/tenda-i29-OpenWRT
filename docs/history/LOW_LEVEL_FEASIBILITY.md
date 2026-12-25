# Low-Level Feasibility Study — Tenda i29 V1.0 (`GRX350` + `WAV600` + `EIP-97`)

> **History (2026-12-21):** Low-level feasibility study of 2026-12-15 on the stock 4.9 system; UART, RAM boot and the 6.12 installation have since happened. Current state: [STATUS.md](../STATUS.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Engineering assessment based on **live hardware probes** against **Tenda i29 Hardware V1.0** (`Intel/Lantiq GRX350 xrx500`, `MIPS interAptiv V2.0` 2C/4T `mips_mips32` no-MIPS16, Linux `4.9.206`, `128 MiB` RAM).

---

## 1. Zero-Fork `i29prod` v2.0 (`nl80211` / Direct `ioctl` vs Shell Pipes)

### Hardware Inventory Observed on Device
- **Userspace Netlink libraries present in rootfs:**
  - `/usr/lib/libnl-3.so.200` + `/usr/lib/libnl-genl-3.so.200`
  - `/usr/lib/libnl-tiny.so` (`libnl-tiny` ABI)
- **Kernel hardware character devices & proc interfaces present:**
  - `/dev/switch_api/0` and `/dev/switch_api/1` (char major `81`) — Intel GSWIP-L / GSWIP-R L2 switch API
  - `/dev/ifx_ppa` (char major `181`) — Intel PPA hardware acceleration control plane
  - `/proc/ppa/api/`, `/proc/ppa/mpe/`, `/proc/ppa/pae/` — live PPA session/MPE/PAE counters
  - `/proc/net/mtlk/wlan0.1/`, `/proc/net/mtlk/wlan2.1/` — direct Lantiq/Intel WAV600 (`mtlk.ko`) telemetry tables
  - `/usr/lib/libiwinfo.so` — OpenWrt wireless info C library
- **Available cross-compile SDK status:**
  - The current CI workflow (`.github/workflows/build-c-daemon.yml`) pulls `openwrt-sdk-19.07.1-malta-be` and compiles `libubox.so` + `libubus.so.20210603` from matching OpenWrt commits. It does **not** currently include kernel-private Lantiq header packs (`lantiq_gsw_api.h`, `ppa_api.h`) or `libnl-tiny` dev headers out of the box.

### Engineering Trade-Offs
| Collector Path | Current (`i29prod` v1.3.0) | Zero-Fork (`i29prod` v2.0) | Expected Gain | Risk / Effort |
|---|---|---|---|---|
| **Sysfs / Proc (`/proc/net/mtlk`, `/proc/stat`, `/proc/ppa`)** | Direct C `fopen`/`read` (`0` forks) | Already zero-fork | Baseline | Zero risk |
| **Wi-Fi stations & channel util** | C parses `iw ... station dump` + `iwinfo` once per fast/med tick (`~44–73 ms`) | Direct `libnl-tiny` `nl80211` (`NL80211_CMD_GET_STATION` / `GET_SURVEY`) OR `libiwinfo.so` | Drops fast-tick latency from `~68 ms` to **`< 8 ms`** and removes `fork+exec` jitter under load | **Medium:** `mtlk.ko` mixes standard `nl80211` attributes with Wave-vendor nested attrs for airtime/efficiency (`iwinfo` + `/proc/net/mtlk` remain safest for vendor counters) |
| **GSWIP ports, RMON & Storm Control** | `/usr/bin/switch_cli` invocations cached per slow tick (`30 s`) / RPC | Direct `ioctl()` against `/dev/switch_api/0` & `/dev/switch_api/1` (`GSW_PORT_LINK_CFG_GET`, `GSW_RMON_PORT_GET`) | Eliminates `switch_cli` forks; enables `< 1 ms` live port counters | **Medium-High:** Struct layouts depend on exact Tenda GPL `switch_api` headers (`sizeof` mismatch would fail or misread registers; requires ABI size verification against `/usr/bin/switch_cli` disassembly via `tools/mdis.py`) |
| **PPA Hardware Sessions** | Direct `/proc/ppa/...` read + `ppacmd` | Direct `/proc/ppa/...` + optional `/dev/ifx_ppa` ioctls | Marginal (already zero-fork in fast loop) | Not needed for telemetry; `/proc/ppa` parsing is safer |

> **Status: both delivered** — `nl80211` polling in `i29prod` 2.0.0, direct `/dev/switch_api` ioctls since (see [`DELIVERED.md`](DELIVERED.md)). The study below is kept for its rationale.

**Recommendation for `i29prod` v2.0:**
1. Replace `iw dev ... station dump` in the `2.5 s` fast loop with direct **`nl80211` via `libnl-tiny.so`** (compiled against OpenWrt 19.07.1 `libnl-tiny` source in CI, zero vendor headers needed). Keep `iwinfo` / `switch_cli` in the `30 s` slow path where fork cost is `< 0.1 %` CPU.
2. Only replace `switch_cli` via `/dev/switch_api/*` after extracting exact `ioctl` magic numbers & struct sizes from the device's `switch_cli` ELF using `tools/mdis.py`.

---

## 2. SafeXcel `EIP-97` Crypto Offload (`ltq_crypto`)

### Hardware State Observed on Device (`/proc/crypto`)
- `ltq_crypto` kernel driver is **loaded and active** with **25+ registered hardware transforms**:
  - **AEAD:** `authenc(hmac(sha1),cbc(aes))`, `authenc(hmac(sha256),cbc(aes))`, `authenc(hmac(sha512),cbc(aes))`, `rfc4106(gcm(aes))`, `rfc4543(gcm(aes))` (`priority: 300`, async)
  - **Skcipher:** `cbc(aes)`, `ctr(aes)`, `rfc3686(ctr(aes))`, `cbc(des3_ede)` (`EIP-97` hardware DMA)
  - **Hash / HMAC:** `sha1`, `sha256`, `sha512`, `md5`, `hmac(sha1)`, `hmac(sha256)`, `hmac(sha512)`
- Interrupt/offload note: `CPU2`/`CPU3` handle MPE/PPA/DMA workloads; keeping heavy userspace crypto off `Core 1` (`CPU2`/`CPU3`) or offloading IPsec ESP via kernel XFRM preserves Wi-Fi throughput.

### What Can and Cannot Use `EIP-97`
| Workload | `EIP-97` Compatible? | Why |
|---|---|---|
| **IPsec / strongSwan (ESP AES-CBC+HMAC-SHA256 or AES-GCM)** | **Yes (Native)** | Linux XFRM + `esp4` uses kernel `authenc(...)` / `rfc4106(gcm(aes))` directly in `ltq_crypto`, achieving near-line-rate encrypted tunneling without saturating the MIPS interAptiv integer cores. |
| **WireGuard (`ChaCha20-Poly1305`)** | **No** | WireGuard requires `ChaCha20-Poly1305` (RFC 7539), which `EIP-97` does **not** implement in silicon; plus WireGuard out-of-tree backport for Linux `4.9.206` would consume scarce flash/RAM and run purely on CPU. |
| **OpenVPN (`BF` / `AES-GCM` in userspace)** | **Poor fit** | Userspace `AF_ALG` syscall overhead per small packet negates `EIP-97` DMA gains compared to kernel IPsec XFRM. |
| **HTTPS `:443` (`uhttpd-mod-mbedtls` ECDSA P-256)** | **Partially (CPU already fast)** | Measured cold `/pro/` ECDSA P-256 handshake is **`289 ms`**. Keep `mbedtls` in userspace; no `cryptodev-linux` kernel module is present in `4.9.206`. |

**Recommendation:** If an encrypted site-to-site VPN tunnel is ever added on top of this AP/router, **IPsec (`IKEv2` / `XFRM` with `AES-128-GCM` or `AES-256-CBC + HMAC-SHA256`)** is the single optimal choice to leverage the on-chip `EIP-97` engine cleanly.

---

## 3. Multi-Device Portability Architecture

Currently `luci-app-i29-pro` + `i29prod` mixes generic OpenWrt probes (`br-lan`, `/proc/stat`, `/proc/meminfo`, `ubus`) with GRX350/WAV600-specific probes (`/proc/net/mtlk`, `/proc/ppa`, `switch_cli`, `gPVT` temperature).

To support sibling **Intel GRX350/GRX550 + WAV500/WAV600** devices (e.g. similar Tenda/Arcadyan/AWN Lantiq Wi-Fi 6 APs) as well as generic OpenWrt targets:
1. **Board Capability Probe at Startup (`/tmp/i29_caps.json` or `getStats` flags):**
   - Detect `has_mtlk` (`-d /proc/net/mtlk`), `has_ppa` (`-d /proc/ppa/api`), `has_gswip` (`-c /dev/switch_api/0`), `has_eip97` (`grep -q ltq_crypto /proc/crypto`), and `thermal_sysfs` path at daemon start instead of assuming fixed paths.
2. **Switch Role Mapping Config (`/etc/config/i29pro`):**
   - Abstract hardcoded interface names (`eth1` = `gswr` uplink, `eth0_4` = `gswl` LAN, `wlan2.1` / `wlan0.1` = main radios) behind UCI config options with auto-detected defaults matching **Tenda i29 V1.0**.
3. **Zero-Regression Priority:**
   - Keep Tenda i29 V1.0 hardware paths as first-class compiled-in defaults so binary footprint remains `< 50 KiB` and zero extra flash dependencies are added.

---

## 4. Overall Platform Feasibility Summary (2026-12-15)

Consolidated engineering assessment across the three modernization tracks as of `fix/audit-p0` (`3656c8c`):

| Track | Feasibility | Current Status | Key Gates / Remaining Risks |
|---|---|---|---|
| **Out-of-tree kernel modules on stock `4.9.206`** (`src/kmod/i29_hello`) | **Proven** | `i29_hello.ko` (`1,744 B`, reproducible) loaded cleanly in RAM on live i29 V1.0 (`insmod rc=0`, `tainted=0`) | Must preserve `0x180`-byte `struct module` layout (`check_layout.py`); flash writes remain out of scope without UART/SPI backup |
| **M6 — Userland & web stack modernization on `4.9.206`** (`PACKAGE_MODERNIZATION_M6.md`) | **High (ready for HW check)** | `BusyBox 1.37.0`, `zlib 1.3.2`, `libnl 3.12.0`, `ca-bundle 20261203`, and OpenWrt 25.12 web stack (`uhttpd`, `rpcd`, `cgi-io`) are CI-green and router-VM verified (`c64dd94`) | Live hardware checklist (**T15** of PR #2) not yet executed on the physical unit |
| **M7 — Full Linux `6.12` + OpenWrt `25.12` port** (`KERNEL_FEASIBILITY_G1.md`, `WAV600_GEN6B_STUDY.md`) | **Technically feasible, multi-week R&D** | `xrx500` `6.12` image + `wave600` `gen6b` patch compile in CI (`f4fc603`), RAM TFTP boot runbook prepared (`M7_RAM_BOOT_TEST.md`) | Four blockers were listed on 2026-12-15 (see below, with their 2026-12-21 state) |

### M7 (`Linux 6.12`) Remaining Blockers (as of 2026-12-15)

1. **WAV600 `gen6b` (`8.4.2`) protocol port (`~2.5–4 weeks` estimated):** Not a simple firmware rename. The i29 `mtlk.ko` / firmware uses the `8.4.2` UMI numbering (without `SET_MIB`/`ACTIVATE`), requiring bring-up sequence adaptation; the upstream community `wave600_wifi` driver currently supports **1 SSID per radio**.
2. **`mtd5` (`2 MiB`) kernel size ceiling: solved off-device (2026-12-15).** The `6.12` `uImage` is now `1,878,554 B` (`218,598 B` free), and the real U-Boot unpacks it from flash in the emulator. See [`KERNEL_FEASIBILITY_G1.md`](KERNEL_FEASIBILITY_G1.md).
3. **i29 DTS & PAE offload parity:** GSWIP-L/GSWIP-R port mapping (PoE port, GPHY mux) differs from the reference Archer AX50, and `flow_offloading_hw` throughput vs stock `ppa_api.ko` is unmeasured.
4. **UART-less safety:** The planned TFTP RAM boot is impossible without a UART console (`M7_RAM_BOOT_TEST.md`); an external SPI clip backup is recommended before any persistent flash/env modification. *Update 2026-12-21: the serial console works since 2026-12-20, the RAM boot ran, and 6.12 is installed behind the boot guard, whose rescue system and `i29-flash` were proven; no SPI clip yet. Blockers 1 and 3 are partly answered (Wi-Fi plan A live; LAN0/LAN1 1 Gb/s), with open items in [`HW_FINDINGS_2026-12-20.md`](../reference/HW_FINDINGS_2026-12-20.md) §22.*

### Practical Recommendation

- **Short term (production-safe):** Complete **PR #2 + M6** hardware verification (**T15**) on stock `4.9.206` to deliver a modernized, audited stack with minimal bricking risk.
- **Medium term (R&D):** Treat **M7 (`Linux 6.12`)** strictly as RAM/TFTP prototyping until `gen6b` radio bring-up is solved.
