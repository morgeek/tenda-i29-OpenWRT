# Low-Level Feasibility Study — Tenda i29 V1.0 (`GRX350` + `WAV600` + `EIP-97`)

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
