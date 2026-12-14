# M6 — Package modernization: inventory and method

Goal (maintainer, 2026-12-14): modernize **every installed package** on the stock 4.9.206 system
**without breaking anything**. See [`ROADMAP.md`](ROADMAP.md) M6.

Status: **draft inventory, 2026-12-14.** The exact installed list (216 packages,
[`DEVICE_INVENTORY_2026-12-14.md`](DEVICE_INVENTORY_2026-12-14.md)) is not in Git yet. It comes from
`/usr/lib/opkg/status` in the stock SquashFS: T22 dump or the command in §4. Versions marked *(19.07.1?)*
are the OpenWrt 19.07.1 defaults the Intel UGW build is based on, **to confirm** against that file.

## 1. Compatibility rule: what cannot move freely

The stock binaries that must keep working (`AGENTS.md`) link against the stock shared libraries:

| Binary | Notes |
|---|---|
| `mtlk.ko` tools, `hostapd` (Intel Wave) | Wi-Fi 6 control |
| `steerd`, `msgd`, `msgagent` | band steering, Tenda messaging |
| `switch_cli`, `ppacmd` | switch and PPA control |
| `read_img` + `libsafec-3.3.so.3` | Wi-Fi calibration extraction |
| `ubusd` | stock ubus daemon (socket `/var/run/ubus/ubus.sock`) |

Consequences:
- **A library used by a stock binary keeps its SONAME and ABI.** It can be upgraded only if the new
  version is ABI-compatible (same SONAME, no removed symbols, no struct layout change). Otherwise the new
  version ships **side by side** under another SONAME, as `libubus20210603` already does.
- **Toolchain:** OpenWrt 19.07.1 SDK (musl 1.1.24 ABI), `mips_mips32`, `-mno-mips16`, soft-float.
  Every new `.ipk` is reproducible (`tools/build_packages.py`) and tested on the QEMU router
  (`router-vm` CI job), then on hardware (T15).
- **Before replacing a library**, list its consumers: `readelf -d` on every ELF of `/rom`, `DT_NEEDED`.
  The T22 dump gives the full `/rom`.

## 2. Inventory by class

### A. Already modernized (in `packages/`, built in CI)

| Package | Version | Replaces |
|---|---|---|
| `dropbear` | 2026.95 | 2019.78 |
| `dnsmasq` | 2.90 | 19.07-era build |
| `iperf3` | 3.17.1 | — (added) |
| `https-dns-proxy` | 2021-09-27 | — (added) |
| `libcares` | 1.15.0 | — (dependency) |
| `libev` | 4.25 | — (dependency) |
| `libubus20210603` | 2022-02-21 | side-by-side library for the Pro stack; the stock `ubusd` is kept |
| `i29acme` | 1.1.1 | — (project code) |
| `mbedtls` (TLS stack of the Pro build) | 3.6.8 | — (the `/rom` mbedtls 2.16.3 stays for `curl`) |

### B. OpenWrt base userland, rebuildable from newer sources (the M6 core)

Priority order: network-exposed and security-relevant first.

| Package | Stock *(19.07.1?)* | Exposure | Constraint / note | Priority |
|---|---|---|---|---|
| `uhttpd` (+ `uhttpd-mod-ubus`, `px5g`) | 2019-era | LAN 80/443, the Pro web UI | links `libubox`, `libubus`, `ustream-ssl`; keep the `ubus_socket` option | **1** |
| `odhcpd` / `odhcp6c` | 2019/2020-era | LAN DHCPv6/RA | links `libubox`, `libubus`, `libuci` | **1** |
| `busybox` | 1.30.1 *(?)* | `udhcpc`, `ntpd`, `ash`, `httpd`? | huge surface; keep applets that scripts use (`readlink -f`, `flock`…); test every on-device script | **1** |
| `curl` / `libcurl` | 7.66 ✔ (doc) | outgoing (ACME) | **ABI frozen**: `i29acme` links `/rom` libcurl 7.66 (see the board rule). Upgrade only side by side, with a new SONAME and relinking `i29acme` | 2 |
| `mbedtls` `/rom` | 2.16.3 ✔ (doc) | used by `curl`, `ustream-ssl` | same constraint as curl; the 2.16 branch is end of life | 2 |
| `openssl` (`libopenssl`) | 1.1.1d *(?)* | `hostapd`? `wpad`? | check consumers first: likely used by Intel `hostapd`, so only an ABI-compatible 1.1.1 build | 2 |
| `rpcd` (+ plugins) | 2019/2020-era | ubus RPC for the web UI | the i29pro plugin depends on its ACL/session behaviour; full rpcd tests exist | 2 |
| `libubox`, `libuci`, `uci`, `jsonfilter`, `libjson-c` | 2019-era | indirect | used by stock binaries: ABI-compatible bumps or side by side | 3 |
| `iptables` / `firewall` (fw3) | 1.8.3 / 2019 *(?)* | firewall | the managed `i29_ratelimit` block depends on fw3 behaviour; the kernel modules are fixed (4.9) | 3 |
| `opkg` | 2019-era | package manager | low risk | 3 |
| `procd`, `netifd`, `ubusd` | Intel-patched? | core | **do not replace** (`ubusd` is an `AGENTS.md` invariant; `netifd` likely carries Intel hooks) unless proven vanilla | — (keep) |
| `lua` 5.1.5, `luci` 19.07.1 | — | web | Lua 5.1 is final; classic LuCI can be dropped (`FLASH_LAYOUT_AND_UBOOT_NOTES.md` §6.3) instead of upgraded | decision |

### C. Intel / Tenda proprietary: keep, never rebuilt

`mtlk` Wi-Fi tools and `hostapd` (Wave), `steerd`, `msgd`/`msgagent`, `switch_cli`, `ppacmd` and the PPA/MPE
modules, `read_img` + `libsafec`, `limitTemperature.sh`, `ap_watchdog.sh`, `ltq_*` kernel modules.

### D. Tenda cloud and legacy daemons: candidates for removal, not for upgrade

`ucloud`/`ucloud_ctl` + `libcloud.so`, `ntdd`, `type_identify`, `libsqlite3` + `libdbapi` + `sqlite3`,
`apmng_svr`, `ssdpd`, `openlldpd`, `td_client_ip` (UDP 67), `telnet` init script, `ate`, `libstdc++`
(no ELF consumer). Several are already in `PURGE_PATHS`; the others need the consumer re-check of
`FLASH_LAYOUT_AND_UBOOT_NOTES.md` §6.1.

## 3. Method per package (for the lead and for board tasks)

1. **Stock facts.** Version (`opkg status`), files, `DT_NEEDED`, the consumers of its libraries, and the scripts that call it.
2. **Target.** The current OpenWrt release of the package (24.10 / 25.12 feeds) or upstream. Patches
   needed to build with the 19.07 SDK (gcc 7.x, musl 1.1.24); in particular, new libc symbols are absent.
3. **Build in CI** with `tools/build_packages.py`: reproducible, `e_flags=0x70001005` (no MIPS16), `DT_NEEDED` checked.
4. **Test.** `router-vm` (QEMU 19.07.1 malta-be) plus the existing suites (rpcd, integration, e2e), then T15 on hardware.
5. **Ship** as an `.ipk` in `packages/` and in the firmware builder, with a rollback path (`opkg` reinstall of the stock version from `/rom`).

## 4. Data needed (read-only, maintainer or T22)

```sh
opkg list-installed > /tmp/pkgs.txt          # name + version, 216 lines expected
cat /usr/lib/opkg/status | grep -E '^(Package|Version|Depends|Source):'
```
Or, with no router: `usr/lib/opkg/status` and `usr/lib/opkg/info/*.control` from the T22 SquashFS
(`mtd6`). With that list, the *(19.07.1?)* cells become facts and the class of each of the 216
packages is fixed. That is the next update of this document.

## 5. First concrete steps (no router needed)

1. `uhttpd` and `odhcpd`: check that the current sources build with the 19.07.1 SDK, in a CI job like `build-acme.yml`.
2. `busybox`: list the applets and options that the project's scripts and the stock scripts use, before choosing a version and a config.
3. `curl`/`mbedtls`: design the side-by-side option (new SONAME, `i29acme` relinked) or decide to keep 7.66.
