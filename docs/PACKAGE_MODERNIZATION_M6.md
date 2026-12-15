# M6 — Package modernization: inventory and method

Goal (maintainer, 2026-12-14): modernize **every installed package** on the stock 4.9.206 system
**without breaking anything**. See [`ROADMAP.md`](ROADMAP.md) M6.

**Source of the facts below.** The factory image `US_i29V1.0in_V1.0.0.8(1975)_CN&EN_TDE01_HighPower.bin`
was read offline (kept outside Git). Method: SquashFS at `0x200040`, then `usr/lib/opkg/status`,
`opkg/info/*.list`, and `readelf -d` on every ELF. Result: **216 packages, 392 ELF files.** The full tables (package
list, ELF `DT_NEEDED`, file owner) stay outside Git; the lead keeps them for the tasks.

## 1. What the stock image contains, and what it does not

- **Base:** OpenWrt **19.07.1 Intel UGW** (`base-files 204.2-v19.07.1_intel`), musl `1.1.24`, `libgcc 8.3.0`.
- **Not in the stock image:** `uhttpd`, `rpcd`, `dnsmasq`, `dropbear`, `odhcpd`, LuCI. The stock web
  server is Tenda's `goahead 5.1.1` (+ `uhttpd_ap`). Everything the Pro stack serves is installed by the Pro
  installer into the overlay or the Pro image. Those packages are **ours to modernize freely**, as long as
  they keep the side-by-side libraries (`libubus20210603`).
- **Stock open-source userland worth modernizing:**

  | Package | Version |
  |---|---|
  | `busybox` | 1.30.1 |
  | `firewall` (fw3) | 2019-11-22 |
  | `iptables` | 1.8.3 |
  | `ip-full` / `tc` / `ip-bridge` | 5.0.0 |
  | `ebtables` | 2018-06-27 |
  | `ethtool` | 5.2 |
  | `iw` | 5.0.1 |
  | `igmpproxy` | 0.2.1 |
  | `fstools` | 2020-01-18 |
  | `procd` | 2020-01-24 |
  | `netifd` | 2019-08-05 |
  | `ubox`, `logd` | 2019-06-16 |
  | `ubus` / `ubusd` | 2019-12-27 |
  | `uci` | 2019-09-01 |
  | `uclient-fetch` | 2019-05-30 |
  | `usign` | 2019-08-06 |
  | `urngd` | 2020-01-21 |
  | `jsonfilter` | 2018-02-04 |
  | `tcpdump-mini` | 4.9.3 |
  | `ca-bundle` | **2019-01-10** (expired roots) |
  | `zlib` | 1.2.11 |
  | `libcurl` | 7.66.0 |
  | `libmbedtls` | **2.16.4** (earlier docs said 2.16.3; `opkg` says 2.16.4) |
  | `libopenssl` | **1.0.2t** (end of life 2019) |
  | `libnl` | 3.4.0 |
  | `libjson-c` | 0.12.1 |
  | `sqlite3` | 3.30.1 |
  | `libpcap` | 1.9.1 |
  | `ncurses` | 6.1 |
  | `readline` | 8.0 |
  | `libuuid` | 2.34 |
  | `libelf` | 0.177 |
  | `nand-utils`, `ubi-utils` | 2.1.1 (useless on SPI NOR) |

- **Proprietary (Intel UGW / Tenda), never rebuilt:**
  - Wi-Fi: `iwlwav-*` (driver 6.1.0, hostapd, iw, tools), `dwpal_6x`, `swpal_6x`, `wav_api_6x`, `libwlan_6x`.
  - Fast path: `kmod-ppa-*`, `ppacmd`, `sse_*`, `fapi_qos`, `qos*`, `kmod-intel-*`, `kmod-directconnect-dp`, `kmod-directpath-dp`.
  - Switch: `switch_cli_ugw8`.
  - Hardware support: `ltq-gphy-fw-xrx5xx`, `ltq-pm-util`.
  - System: `safeclibs*`, `secure_upgrade_utils`, `system_fapi`, `system_service_cli`.
  - Tenda: `steerd`, `msgagent`, `msgapi`, `ap_common`, `apmanage`, `cm`, `led_ctl`, `goahead`, `uhttpd_ap`, `ucloud`,
    `ntdd`, `type_identify`, `td_client_ip`, `tenda_ate`, `spdtst`, `openlldp`, `pupnp`, `libdbapi`,
    `libhelper`, `libscapi`, `libupgfapi`, `libcommon`.

## 2. The ABI map: which open-source library is tied to a proprietary binary

Computed from `DT_NEEDED`. A library with **vendor consumers** keeps its SONAME and ABI. It is upgraded
only ABI-compatibly, or a newer copy ships **side by side** under another SONAME.

| Library (package) | Vendor consumers | Verdict |
|---|---|---|
| `libssl/libcrypto.so.1.0.0` (`libopenssl1.0.2t`) | **Intel `hostapd`** (`iwlwav-hostap-uci`), `spdtst` | **Frozen ABI.** OpenSSL 1.0.2 is EOL. Rebuild the last 1.0.2 tag (1.0.2u) with the same SONAME? It is a small gain, and `hostapd` must be tested. Real fix: none while Intel `hostapd` stays |
| `libubox.so` (unversioned SONAME), `libubus.so` | `ap_common`, `apmanage`, `fapi_qos`, `led_ctl`, `qos`, `td_client_ip`, `tenda_ate`, `type_identify`, `ucloud` | **Frozen in `/rom`.** The Pro stack already uses `libubus20210603` side by side. Removing Tenda daemons (§4) shrinks this list |
| `libuci.so` | `ap_common`, `apmanage`, `msgapi`, `swpal_6x-uci` | **Frozen** (`swpal` is the Wi-Fi config layer) |
| `libnl-3/genl-3.so.200` (`libnl 3.4`) | `iwlwav` hostapd/iw/tools, `dwpal` | **ABI-compatible bump verified:** libnl 3.12.0 `libnl-3` and `libnl-genl` export every stock symbol with the same version (`tools/abi_check.py`, CI `build-libs.yml`). Wi-Fi test still needed (T15) |
| `libnl-route/nf-3.so.200` | **none** (no ELF links them) | The stock `libnl-route` carries Intel-only exports (`rtnl_flower_*`, `rtnl_colmark_*`, `rtnl_link_gem_*`) that upstream lacks: **not upgradable, but removable** (§4) |
| `libblobmsg_json.so` | `fapi_qos`, `led_ctl`, `qos`, `ucloud` | Frozen with libubox |
| `libncursesw.so.6`, `libreadline.so.8` | `dwpal_6x-uci` | Same-SONAME bump possible (6.x / 8.x) |
| `libsqlite3.so.0` | `libdbapi`, `ntdd`, `type_identify` | Consumers are Tenda legacy, to remove (§4); then `sqlite3` can go too |
| `libz.so.1` | `apmanage`, `msgapi`, `spdtst`, `type_identify`, `ucloud` | zlib 1.3.x keeps `.so.1` ABI: **safe bump**. **Verified:** zlib 1.3.2 keeps every stock export (`build-libs.yml`) |
| `libcurl.so.4` | `spdtst` only | Besides `spdtst`, `i29acme` (Pro) links it. Bump within `.so.4` is ABI-compatible in principle, but `i29acme` must stay on the symbols it uses |
| `libmbed*` (2.16.4) | none (only `libcurl`) | Follows libcurl |
| `libjson-c.so.2`, `libjson_script`, `libip4tc/ip6tc`, `libxtables`, `libmnl`, `libnetfilter_*`, `libelf`, `libpcap`, `libuuid`, `libuclient` | none | Free, within their open consumers (`procd`, `netifd`, `firewall`, `iptables`…) |

## 3. Plan by priority

| Priority | Item | Why | Risk |
|---|---|---|---|
| **1** | `ca-bundle` → current | Expired 2019 roots break TLS to modern servers; pure data | none. **Done (packaging):** `packages/ca-bundle_20261203-1_all.ipk`, built from curl.se `cacert-2026-12-03.pem` (113 roots, sha256 pinned), reproducible, checked in CI (`build-ca-bundle.yml`). Not yet installed on hardware (T15) |
| **1** | Pro overlay packages: `uhttpd`, `rpcd`, `odhcpd` (if used), LuCI kept or dropped | Exposed on the LAN; not tied to vendor binaries | low: full rpcd/uhttpd tests and `router-vm` exist |
| **1** | `busybox` 1.30.1 → **1.37.0** | `udhcpc`, `ntpd`, shell; many CVEs | medium: every stock and Pro script must keep working. **Built (CI `build-busybox.yml`):** OpenWrt 25.12 patch set (17 security fixes), config = OpenWrt defaults + the 131 stock applets (`tools/busybox_stock_applets.txt`), checked under qemu-mips; 533,940 B vs 462,901 B stock; the stock package's scripts (`cron`, `sysntpd`, `telnet`…) kept byte-identical. Not yet on hardware (T15) |
| 2 | `zlib`, `ncurses`, `readline`, `libnl` (same SONAME) | ABI-compatible bumps | **zlib 1.3.2 and libnl 3.12.0 (core + genl) built with the ABI gate** (`tools/abi/*.syms` = stock exports). `ncurses`/`readline`: only consumer is `dwpal_cli` (Intel debug CLI), low value, baselines ready. Wi-Fi regression test needed (libnl) |
| 2 | `curl` 7.66 → 8.x within `.so.4` | Outgoing TLS (ACME) | `i29acme` link check (board rule), `spdtst` |
| 2 | `iptables`, `firewall`, `ip-full`/`tc`, `ethtool`, `iw`, `tcpdump-mini` | Tools; kernel 4.9 limits features | the managed `i29_ratelimit` block depends on fw3 |
| 3 | `procd`, `netifd`, `ubus`/`ubusd`, `uci`, `fstools` | Core; Intel hooks possible; `ubusd` is an `AGENTS.md` invariant | high: keep, unless proven vanilla |
| — | `openssl` 1.0.2 | Tied to Intel `hostapd` | no real fix while Intel `hostapd` stays; 1.0.2u same-SONAME at most |
| remove | `nand-utils`, `ubi-utils`, Tenda legacy (§4) | Useless or unwanted | consumer re-check first |

## 4. Removal candidates (smaller attack surface, frees flash)

These Tenda daemons and libraries are disabled or unused:
- `ucloud`, `ntdd`, `type_identify`, `td_client_ip` (UDP 67), `tenda_ate` (factory test), `spdtst`, `pupnp`, `openlldp`;
- `libdbapi` + `libsqlite3-0` + `sqlite3-cli`;
- `libstdcpp6` (no ELF consumer);
- `uclibcxx`, `nand-utils`, `ubi-utils`;
- `libnl-route200` + `libnl-nf200`: no ELF consumer (checked with `DT_NEEDED` over the whole image).

Several are already in `PURGE_PATHS`. Each removal must re-check the consumers in the ABI map above,
and test Wi-Fi, LEDs and band steering.

## 5. Method per package

1. **Stock facts:** version, files, `DT_NEEDED` and consumers (the ABI map above), the scripts that call it.
2. **Target:** the current OpenWrt release of the package (24.10 / 25.12 feeds) or upstream, and the
   patches needed to build with the 19.07.1 SDK (gcc 7.x/8.x, musl 1.1.24: newer libc symbols are absent).
3. **Build in CI** with `tools/build_packages.py`: reproducible, `e_flags=0x70001005` (no MIPS16), `DT_NEEDED`/SONAME checked.
4. **Test:** `router-vm` (QEMU 19.07.1 malta-be) plus the existing suites, then T15 on hardware
   (Wi-Fi up, PPA counters moving, band steering, LEDs).
5. **Ship** in `packages/` and the firmware builder, with a rollback path.
