# OpenWrt packages (`apk`), SNMP (`F7`), and router mode budget (`F12`)

Reference guide for **Option A** (maintainer, 2026-12-26): bring **image 17** to **~85–90 % Tenda parity and ≥ 75 % useful OpenWrt parity**, while keeping heavy `wave600` C driver work (`W12` client mode, `F11` `dump_survey`, `set_wiphy_params`, `127` clients) for **image 18**.

## 1. OpenWrt 25.12 packages (`F10`)

- **Signing key:** images built from `dev` trust only OpenWrt's official `openwrt-25.12.pem` key (`T185`, verified on image 16 `E80`).
- **Flash headroom:** `mtd10 rootfs_data` (`/overlay`) has **`5.1 MB` free** on image 16 (`6 %` used, [HW_FINDINGS §56](../reference/HW_FINDINGS_2026-12-20.md#56-deep-hardware-reconnaissance-on-image-16-68f444a-612122-big-levers-for-image-17-2026-12-26)).
- **What installs from OpenWrt 25.12 feeds:** pure userland packages of **`mips_mips32`** (CLI tools, `nano`, `tcpdump`, `mtr`, `curl`, `snmpd` / `mini-snmpd` for `F7`), to be tried one by one on the i29 after image 17. **Not `mips_24kc`:** it is compiled with MIPS16, which this processor does not have, and its programs stop with `Bus error` ([why](../../VERIFIED_FACTS.md)). `mips_interaptiv`, the name of our own build, does not exist on their server (404).
- **Until PR 160 is in the image, `apk update` fails.** With it, the list points to `mips_mips32`. Read on the i29 in a copy of its package base: the signature is good, `mini_snmpd` and `snmpd-nossl` resolve. Nothing has been installed yet.
- **Do not type `apk upgrade`.** Simulated on the i29 (T227): it would replace 7 packages, our corrected `usteer` among them, and `iperf3`, `libmosquitto-nossl`, `luci-lib-jsonc`, `luci-lib-nixio`, `libcares`, `libiperf3`. The C library and the kernel are not touched. Install one package at a time.
- **What cannot come from OpenWrt servers:**
  - Any `kmod-*` kernel module: OpenWrt does not publish a `lantiq/xrx500` `6.12.122` kernel matching our custom `grx500` / `wave600` build. Kernel modules must come from our CI build.
  - eBPF programs requiring `CONFIG_BPF_SYSCALL` (`# CONFIG_BPF_SYSCALL is not set` in [`config-i29-trim`](../../research/kernel-6.12/config-i29-trim); `CONFIG_BPF_JIT=y` is enabled).

### Enabling SNMP (`F7`)

`/pro/` already implements `setSnmpConfig` and hides the card until `snmpd` is present (`O.caps().snmp = O.has_cmd("snmpd")`). Installing `snmpd` in `/overlay` (or adding a small SNMP package in a later build) automatically activates the card in `/pro/`. Keep read-only community restricted to the LAN.

## 2. Router mode memory budget (`F12`)

`/pro/` already includes `setDhcpPool`, `managePortForward`, and `setWanMacClone` (currently gated off by `router_mode = false` in AP mode).

| Item | Current / Estimate | Source |
|---|---:|---|
| Image 16 baseline `MemAvailable` | **`18.8–20.5 MB`** | [HW_FINDINGS §55–§56](../reference/HW_FINDINGS_2026-12-20.md#55-image-16-68f444a-linux-612122-e46-raw-refusal-e80-e81-e78-e76-e77-e79-e83-g9-2026-12-26) |
| PR #137 (`T202`) `cbm-jumbo-pool` `8 → 1 MiB` | **`+7.0 MB`** | `grx500_tenda_i29.dts` + `datapath/0005` |
| PR #137 (`T202`) stop idle `odhcpd` in AP mode | **`+1.3 MB`** | `91-i29-access-point` (binary kept for `F12`) |
| **Projected image 17 `MemAvailable` (AP mode)** | **`~27–29 MB`** | Sum |
| Router mode overhead (`dnsmasq` DHCP, `odhcpd` RA/DHCPv6, `conntrack`/NAT) | `~3–6 MB` est. | To be measured live on image 17 |
| Optional future lever (`wpa_supplicant` stopped when AP-only) | **`+3.25 MB`** | [HW_FINDINGS §56](../reference/HW_FINDINGS_2026-12-20.md#56-deep-hardware-reconnaissance-on-image-16-68f444a-612122-big-levers-for-image-17-2026-12-26) |

`grx500_pae` hardware offload, `fw4`/`nftables`, `dnsmasq`, and `odhcpd` are already installed in the image, so router mode becomes testable on real hardware once image 17 stability passes.

### Product UX decision (2026-12-26, deferred past image 17)

Router mode (`F12`) is kept for **after image 17** as a distinct operating mode with its own UI/UX (not mixed into the default Access Point layout):

- **Startup wizard:** ask *"Comment souhaitez-vous utiliser ce produit ?"* (*"How do you want to use this product?"*) to choose Access Point or Router mode on first setup.
- **Mode switcher:** provide an AP ↔ Router switcher in `/pro/` accompanied by a clear disclaimer informing the user of the changes (port mapping `lan1` ↔ WAN, DHCP/DNS/NAT/firewall activation or deactivation, reboot/network interruption).

### Opt-in activation & DSA port mapping (`T210`)

- **Default:** off (`router_mode = false`, AP mode stays untouched and all AP-mode tests remain valid).
- **Opt in on the live router (after image 17 is running):** `echo 1 > /etc/i29pro_router_mode.enabled`.
- **DSA mapping on Linux 6.12:** `lan1` (or `lan1.<vlan>`) becomes `network.wan.device`; `lan0` (or `lan0.<vlan>`) + Wi-Fi stay in `br-lan`. Switching to `router` enables `dnsmasq`, `odhcpd`, and `firewall` (`fw4`).
- **Rollback to AP mode:** remove `/etc/i29pro_router_mode.enabled` and call `setDeviceMode` with `mode="ap"` (restores `lan0` + `lan1` on `br-lan`, disables DHCP server and `odhcpd`).

## 3. Read-only `viewer` account ACL (`F9` / `T210`)

[`luci-app-i29-pro-viewer.json`](../../luci-app-i29-pro/usr/share/rpcd/acl.d/luci-app-i29-pro-viewer.json) grants **read-only** access to all `i29pro`/`i29prod` telemetry RPCs with **zero write methods**. Assign it to a non-root `rpcd` login entry in `/etc/config/rpcd` (`list read 'luci-app-i29-pro-viewer'`).

## 4. Dropped obsolete features (`F13`)

- **WEP and TKIP:** officially dropped on 2026-12-26 (maintainer decision: obsolete everywhere and cryptographically broken).

### Full Router Mode functional spec (`F12`, post-image-17)

| Area | Required capabilities | Current state / Notes |
|---|---|---|
| **WAN connectivity** | DHCPv4 client, static IPv4, **PPPoE** (with optional FTTH VLAN tag), MAC clone (`setWanMacClone`), IPv6 Dual-Stack (DHCPv6-PD / SLAAC) | `setWanMacClone` coded; PPPoE/FTTH UI & live tests pending |
| **LAN & DHCP/DNS** | DHCPv4 pool (`setDhcpPool`), static DHCP leases, local DNS resolver (optional DoT/ad-block), explicit `br-lan` (`lan0` + Wi-Fi) vs WAN (`lan1`) | `setDhcpPool` coded; static leases UI pending |
| **Zones & IoT isolation** | Distinct `fw4` zones: `wan`, `lan`, **`iot`**, **`guest`**. Default policy: `lan -> iot` (established/related return only), `guest -> wan` only, optional targeted mDNS/printer rule | `96-i29-guest-isolation` + `i29_guest_iso` coded; real client & VLAN-per-SSID proof pending (`E21`/`E22`/`E45`) |
| **NAT & Port Forwarding** | IPv4 masquerading, port forwards (`managePortForward`), optional DMZ, UPnP **off by default** | `managePortForward` coded; live proof pending |
| **Acceleration vs SQM** | Validate `grx500_pae` hardware NAT offload live; document mutual exclusion with `cake`/SQM (SQM for bufferbloat on lower WAN rates, PAE for high-rate fiber) | `grx500_pae` present in kernel, untested with real NAT flows |
| **Memory & safety** | Size `nf_conntrack_max` safely for 128 MB RAM (e.g. `4096–8192`); monitor `MemAvailable` (`~21–25 MB` est. free in router mode) over 24 h; note `tx_frames` shares the `18 MiB` `cbm-standard-pool` | Baseline AP `MemAvailable` proven `27–29 MB` on `image17-rc1` |
| **Dedicated UI/UX** | Startup wizard (*"Comment souhaitez-vous utiliser ce produit ?"*); AP UI hides WAN/PPPoE/NAT/DHCP; Router UI surfaces WAN, leases, zones, port forwards, PAE hit rate, `conntrack` count; AP ↔ Router switcher with clear disclaimer (port `lan1` role swap, double-DHCP warning, reboot) | Product decision locked (2026-12-26) |

## 5. VLAN & IoT isolation status (`F2`, `F6`, `W5`, `W6`)

- **Already implemented in the image:**
  - **VLAN-aware bridge (`owrt_apply_vlans()` in `rpcd/i29pro`):** converts `/etc/config/vlan` (`setQvlanConfig`) into `bridge-vlan` entries on `br-lan` (`vlan_filtering=1`), trunk/access on `lan0`/`lan1`, management VLAN/PVID, and per-SSID `vlanid`.
  - **Intra- and inter-band L2 client isolation (`96-i29-guest-isolation`):** `isolate=1` + `bridge_isolate=1` on `radio0_1`/`radio1_1`.
  - **Guest/IoT-to-LAN bridge block (`table bridge i29_guest_iso`):** pauses `right_auto` cleanly while active and restores it when removed (live-checked on `image17-rc1`, `T216`).
  - **802.1Q VLAN + `nftables`:** spot-checked from RAM (`HW_FINDINGS §18`).
- **Still missing / caveats:**
  - **No real device end-to-end proof yet:** no phone/ESP has joined an isolated guest/IoT SSID or crossed a tagged VLAN end-to-end (`E21`, `E22`, `E45`).
  - **Hardware offload interaction (`right_auto`):** without per-VLAN FIDs in the switch (`HW_BRIDGE_OFFLOAD_6.12.md`), any guest/IoT isolation table pauses `right_auto` globally (cable traffic falls back from `~930` to `~400 Mb/s`).
  - **mDNS/SSDP discovery:** fully isolating IoT blocks broadcast discovery (printers, Cast); plan an explicit policy (`LAN -> IoT` + optional targeted reflector) before enforcing it on home IoT.
  - **Tagged-frame copy cost:** cable frames with a VLAN tag currently take a 4-byte copy (`HARDWARE_MAX_6.12.md`); revisit after `D14`.
