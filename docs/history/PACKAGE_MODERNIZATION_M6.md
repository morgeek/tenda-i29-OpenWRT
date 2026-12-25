# M6 — Package modernization: inventory and method

> **Archived on 2026-12-25.** Nothing here is a task or a state.

> **Scope (2026-12-21):** Tenda 4.9 with the Pro stack (branch `legacy`, release v1.0.0), for units still running Tenda 4.9. The maintainer stopped all 4.9 development and validation on 2026-12-21; this inventory remains a reference for existing units. The project i29 now runs Linux 6.12. See [FIRST_FLASH_6.12.md](../guides/FIRST_FLASH_6.12.md) and [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Historical goal (maintainer, 2026-12-14): modernize every package on the stock 4.9.206 system without breaking it. M6 was closed incomplete when 4.9 work stopped; see [`ROADMAP.md`](ROADMAP.md).

**Source of the facts below.** The factory image `US_i29V1.0in_V1.0.0.8(1975)_CN&EN_TDE01_HighPower.bin`
was read offline (kept outside Git). Method: SquashFS at `0x200040`, then `usr/lib/opkg/status`,
`opkg/info/*.list`, and `readelf -d` on every ELF. Result: **216 packages, 392 ELF files.** The full tables (package
list, ELF `DT_NEEDED`, file owner) stay outside Git; the lead keeps them for the tasks.

## 1. What the stock image contains, and what it does not

- **Base:** OpenWrt **19.07.1 Intel UGW** (`base-files 204.2-v19.07.1_intel`), musl `1.1.24`, `libgcc 8.3.0`.
- **Not in the stock image:** `uhttpd`, `rpcd`, `dnsmasq`, `dropbear`, `odhcpd`, LuCI. The stock web
  server is Tenda's `goahead 5.1.1` (+ `uhttpd_ap`). Everything the Pro stack serves is installed by the Pro
  installer into the overlay or the Pro image. Those packages are **ours to modernize freely**, as long as
  they never shadow a stock library. `libubus20210603` (side by side) stays for `i29prod`, which links it
  with the stock `libubox.so`; the web stack moves to its own family (§6).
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
  | `libmbedtls` | **2.16.4** for `opkg`; the library files are named `.so.2.16.3`. `i29acme` is built with the 2.16.3 headers and runs on the factory files |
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
| `libubox.so` (unversioned SONAME), `libubus.so` | `ap_common`, `apmanage`, `fapi_qos`, `led_ctl`, `qos`, `td_client_ip`, `tenda_ate`, `type_identify`, `ucloud` | **Frozen in `/rom`.** The Pro web stack moves to a side-by-side family with versioned SONAMEs (§6); `i29prod` keeps `libubus20210603` + `libubox.so`. Removing Tenda daemons (§4) shrinks this list |
| `libuci.so` | `ap_common`, `apmanage`, `msgapi`, `swpal_6x-uci` | **Frozen** (`swpal` is the Wi-Fi config layer) |
| `libnl-3/genl-3.so.200` (`libnl 3.4`) | `iwlwav` hostapd/iw/tools, `dwpal` | **ABI-compatible bump verified:** libnl 3.12.0 `libnl-3` and `libnl-genl` export every stock symbol with the same version (`tools/abi_check.py`, CI `build-libs.yml`). Run on the i29 from RAM on 2026-12-17 with both radios and 25 clients ([report](HOSTAPD_IPV6_2026-12-17.md)); not installed on stock flash; further 4.9 validation discontinued |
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
| **1** | `ca-bundle` → current | Expired 2019 roots break TLS to modern servers; pure data | none. **Done (packaging):** `packages/ca-bundle_20261203-1_all.ipk`, built from curl.se `cacert-2026-12-03.pem` (113 roots, sha256 pinned), reproducible, checked in CI (`build-ca-bundle.yml`). Not installed on stock hardware; further 4.9 validation discontinued |
| **1** | Pro overlay packages: `uhttpd`, `rpcd`, `odhcpd` (if used), LuCI kept or dropped | Exposed on the LAN; not tied to vendor binaries | low: full rpcd/uhttpd tests and `router-vm` exist. **Built (§6, CI `build-ubus-stack.yml`):** uhttpd, rpcd, cgi-io, plugins and libustream-ssl from OpenWrt 25.12 on json-c 0.18 + libubox/libubus/libuci with versioned SONAMEs; A/B on the stock rootfs identical; **swapped in `packages/luci/` 2026-12-15** (maintainer go), CI checks the 23 `.ipk` are byte-identical to a fresh build. Stock-flash validation was discontinued by the maintainer on 2026-12-21. LuCI `openwrt-19.07` branch kept (`git-22.115.68448-712bc8e`; 25.12 LuCI needs `ucode`) |
| **1** | `busybox` 1.30.1 → **1.37.0** | `udhcpc`, `ntpd`, shell; many CVEs | medium: every stock and Pro script must keep working. **Built (CI `build-busybox.yml`):** OpenWrt 25.12 patch set (17 security fixes), config = OpenWrt defaults + the 131 stock applets (`tools/busybox_stock_applets.txt`), checked under qemu-mips; 533,940 B vs 462,901 B stock; the stock package's scripts (`cron`, `sysntpd`, `telnet`…) kept byte-identical. Not installed on stock hardware; further 4.9 validation discontinued |
| 2 | `zlib`, `ncurses`, `readline`, `libnl` (same SONAME) | ABI-compatible bumps | **zlib 1.3.2 and libnl 3.12.0 (core + genl) built with the ABI gate** (`tools/abi/*.syms` = stock exports). `ncurses`/`readline`: only consumer is `dwpal_cli` (Intel debug CLI), low value, baselines ready. Wi-Fi regression test needed (libnl) |
| 2 | `curl` 7.66 → 8.x within `.so.4` | Outgoing TLS (ACME, fleet) | `i29acme` link check (board rule), **`tests/integration/peer_pin_stock.py`** (the pin is the only check on a fleet peer), `spdtst` |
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
4. **Test:** `router-vm` (QEMU 19.07.1 malta-be) plus the existing suites (Wi-Fi up, PPA counters moving, band steering, LEDs).
   T15 stock-flash validation was closed without execution by maintainer decision on 2026-12-21.
5. **Ship** in `packages/` and the firmware builder, with a rollback path.

## 6. Web stack on a side-by-side library family (uhttpd, rpcd, cgi-io)

**Why a family.** uhttpd, rpcd and their plugins parse network input through libubox (`blobmsg`),
`libblobmsg_json` and json-c. Until now they linked the **stock** copies: libubox 2020-01-20 and json-c
0.12.1 (CVE-2020-12762). Those copies are linked by Tenda/Intel binaries and stay frozen in `/rom`.
Current OpenWrt versions their SONAMEs. The new copies therefore install **next to** the stock ones,
and no `/rom` file is shadowed:

| Library | Stock (`/rom`, frozen) | Web stack (new) |
|---|---|---|
| libubox, libblobmsg_json, libjson_script | `libubox.so` (2020-01-20) | `libubox.so.20260213` (2026-11-02) |
| libubus | `libubus.so` (2019-12-27); `libubus.so.20210603` for `i29prod` | `libubus.so.20251202` |
| libuci | `libuci.so` (2019-09-01) | `libuci.so.20250120` |
| json-c | `libjson-c.so.2` (0.12.1) | `libjson-c.so.5` (0.18) |
| libnl-tiny | `libnl-tiny.so` (0.1) | `libnl-tiny.so.1` |
| libuclient | `libuclient.so` (2019-05-30) | `libuclient.so.20201210` |

**What is built** ([`tools/build_ubus_stack.sh`](https://github.com/morgeek/tenda-i29-OpenWRT/blob/legacy/tools/build_ubus_stack.sh)):
- 23 packages from the commits of the OpenWrt 25.12 Makefiles (git commit ids, tarball sha256):
  - programs and plugins: uhttpd + `uhttpd-mod-ubus`, rpcd + `file`/`iwinfo`, cgi-io, `uclient-fetch`;
  - libraries: libiwinfo, `libustream-mbedtls` (mbedtls 3.6.8 linked statically and kept private, TLS 1.3), the libraries above;
  - LuCI C modules (`rpcd-mod-luci`, `luci-lib-jsonc`, `luci-lib-ip`): rebuilt from the installed LuCI sources (712bc8e) on the new family.
- Toolchain: the 19.07.1 SDK (gcc 7.5, musl 1.1.24 = the i29 libc). Every ELF is zero-MIPS16 with RELRO and BIND_NOW.
- The init scripts, configs and ACL are the 2020 ones, byte-identical ([`src/ubus-stack/files/`](https://github.com/morgeek/tenda-i29-OpenWRT/tree/legacy/src/ubus-stack/files)).
  The 25.12 scripts add procd triggers that the 2020-01-24 procd of the i29 was never tested with.
- `uclient-fetch` is replaced on purpose: it is the only stock program that `dlopen()`s `libustream-ssl.so`.
  Without the replacement, that process would load both libubox families.
- LuCI stays on its `openwrt-19.07` branch (`git-22.115.68448-712bc8e`, Lua): the LuCI of 25.12 needs ucode, which is a separate step.

**Gates** ([`tools/ubus_stack.py`](https://github.com/morgeek/tenda-i29-OpenWRT/blob/legacy/tools/ubus_stack.py) `check`, unit tests [`tests/test_ubus_stack.py`](https://github.com/morgeek/tenda-i29-OpenWRT/blob/legacy/tests/test_ubus_stack.py)):
1. ELF32 big-endian MIPS, no MIPS16.
2. Every `DT_NEEDED` is in the set or is base (`libc.so`, `libgcc_s.so.1`, `liblua.so.5.1.5`).
3. No `/rom` path shadowed.
4. libustream-ssl has no shared mbedtls, exports no mbedtls/psa symbol, and has TLS 1.3.
5. Every file of the 13 replaced packages has a successor.
6. **One SONAME per library family in each process**, over the Pro set after the swap: uhttpd (+ libustream-ssl, `uhttpd_ubus.so`),
   rpcd (+ plugins, `libiwinfo.so`), the LuCI Lua CGI (all Lua modules), cgi-io, uclient-fetch.

**Results (2026-12-15, lead, local Docker):**
- Gates pass. The packages are reproducible (byte-identical across two builds).
- **A/B on the real stock userland** ([`tests/integration/ubus_stack_ab.sh`](https://github.com/morgeek/tenda-i29-OpenWRT/blob/legacy/tests/integration/ubus_stack_ab.sh)):
  the factory rootfs runs under qemu-mips, with the stock `ubusd` 2019-12-27 and the stock musl.
  - **13 ok / 2 KO for both stacks.** The 2 KO (iwinfo devices, `luci-rpc` netlink) are limits of qemu-user, the same in A and B.
  - Checked: the new libubus talks to the stock ubusd; sessions; rpcd uci/file; HTTP; HTTPS TLS 1.3 (TLS 1.1 refused);
    `/ubus` refuses an unknown session; uclient-fetch over HTTPS; the Lua modules; the LuCI CGI up to the login template; cgi-io.
  - The new libubus defaults to `/var/run/ubus/ubus.sock`, the stock ubusd path, so the LuCI CGI no longer needs the `rc.local` link.
- **Pro image** (`build_pro_firmware.py --build`, never flashed): all invariant assertions pass.
  SquashFS 9,330,688 B, versus 9,207,808 B with `packages/` today: **+120 KiB**, leaving **1,155,072 B** of headroom.
  The new `.ipk` set is 511 KB compressed (versus 313 KB replaced): the libraries no longer come from `/rom`.

**Open:**
- **CI green** (`build-ubus-stack.yml`, run 49485641455): build, gates, then the **router VM test with the swapped set**,
  on OpenWrt 19.07.1 malta-be (ubusd 2019-12-27) with `deploy_pro_stack.sh --ap-mode --harden`. Checks:
  - the 2FA gate through `/ubus` and the forged `ubus_rpc_session`;
  - HTTPS `:443`, `/pro/`, and the LuCI login page (CGI plus the 403 login challenge through uhttpd);
  - `luci-rpc` netlink, rpcd `file`/`uci`/`iwinfo`, cgi-io;
  - backup/restore, Config Guard, and the i29prod sniffers.

  Same results with the old stack (local A/B in two VMs).
- **Swapped in `packages/luci/` (2026-12-15, maintainer go).**
  - The 23 committed `.ipk` files are built with fixed paths (`WORK=/tmp/ubx`, SDK in `/tmp/openwrt-sdk`).
  - CI rebuilds them and fails unless they are byte-identical (`ubus_stack.py verify-committed`).
  - No 4.9 hardware check is planned (LuCI login, `/pro/`, 2FA, Wi-Fi pages); this track was discontinued on 2026-12-21.
- **libustream-ssl size:** 381 KB uncompressed (299 KB for the current build), with the OpenWrt 25.12 mbedtls options.
  It can be trimmed (DES, CMAC, NIST_KW, extra curves) if flash runs short.
- Leftover files of the old packages on an upgraded router (`/usr/lib/libiwinfo.so` becomes a link, `hardware.txt`) are harmless.
