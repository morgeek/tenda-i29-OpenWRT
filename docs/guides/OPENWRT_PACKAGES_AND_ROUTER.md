# OpenWrt packages, guest networks and VLAN, router mode

What is known for the lines F2, F7, F10, F12, W5 and W6 of [the plan](../PLAN.md#what-is-left). The order of the work is there, not here.

## 1. OpenWrt 25.12 packages (`apk`)

- **Signature:** the image trusts OpenWrt's official key only, `openwrt-25.12.pem` (T185, read on the i29, HWF §55). HWF = [hardware log](../reference/HW_FINDINGS_2026-12-20.md).
- **Room:** 4.9 MB free in `/overlay` (HWF §63).
- **What installs:** programs of `mips_mips32` (`nano`, `tcpdump`, `mtr`, `curl`, `mini-snmpd`...). The image points its list there by itself ([`98-i29-apk-feeds`](../../research/kernel-6.12/files/etc/uci-defaults/98-i29-apk-feeds)), and the CI installs one in a virtual machine. On the i29: the signature is good and `mini_snmpd` resolves, nothing has been installed yet. **Not `mips_24kc`:** it is compiled with MIPS16, which this processor does not have, and its programs stop with `Bus error`.
- **Do not type `apk upgrade`.** It would replace 7 packages (T227, simulated on the i29): our corrected `usteer`, and `iperf3`, `libmosquitto-nossl`, `luci-lib-jsonc`, `luci-lib-nixio`, `libcares`, `libiperf3`. The C library and the kernel are not touched. Install one package at a time.
- **What cannot come from there:** a kernel module (`kmod-*`), since OpenWrt has no build for this chip: it must come from our CI. Nor a program that needs `bpf()`: `CONFIG_BPF_SYSCALL` is off in [`config-i29-trim`](../../research/kernel-6.12/config-i29-trim).
- **SNMP (F7b):** `/pro/` has the card and hides it until `snmpd` is there. Read only, and from the LAN only.

## 2. A read-only account

[`luci-app-i29-pro-viewer.json`](../../luci-app-i29-pro/usr/share/rpcd/acl.d/luci-app-i29-pro-viewer.json) gives the readings of `i29pro` and `i29prod` and no method that writes. Give it to an account other than `root` in `/etc/config/rpcd` (`list read 'luci-app-i29-pro-viewer'`). In the image since image 17 (`d143147`); nobody has signed in with it on the i29.

## 3. Guest networks, IoT and VLAN

| In the image | How | Seen on the i29 |
|---|---|---|
| The devices of a guest network do not see each other, nor those of the other band | `isolate` and `bridge_isolate` on `radio0_1` and `radio1_1`, and on each network that was added (`radio0_2`...) | Two real devices: nothing (E22, E45) |
| *Block Home LAN*: a guest reaches the Internet, not the private addresses nor `/pro/`; up to four addresses may stay reachable (Home Assistant, a broker) | `table netdev i29_guest_iso`, on the Wi-Fi interface of the network | A phone on 2.4 GHz (HWF §64) |
| *Local only*: the house, not the Internet | The same table | Nothing |
| *Speed limits* of a network and of each of its devices, both ways, for the main networks too | `cake` for what goes to the network, `table netdev i29_rates` for the rest, both on its Wi-Fi interface; `/etc/i29pro_qos.conf` | Nothing (E94) |
| VLAN for a network, `br-lan` that filters VLANs, tagged or not on each socket | `/etc/config/vlan`, `setQvlanConfig` in `/pro/` | VLAN and `nftables` from RAM only (HWF §18) |

- **What it costs.** All but the VLAN leave the cables at full speed since `v6.2`: `right_auto` looks at the rules of the bridge and of the sockets, and there are none. **A VLAN pauses it:** the switch has one table of addresses for all networks, so cable to cable falls from 930 to about 400 Mb/s for everybody. So the connected objects get the filter, not a VLAN (maintainer, 2026-12-31).
- **What it breaks.** A device cut off from the LAN is no longer found by discovery (printers, Cast). F2 must say who may see whom before anybody moves the devices of a house to such a network.
- A tagged frame between the cable and the Wi-Fi is copied once more ([`HARDWARE_MAX_6.12.md`](../reference/HARDWARE_MAX_6.12.md)).

## 4. Router mode (F12), after the release

The i29 is an access point. Router mode is off, refused by `rpcd/i29pro`, and **has never run on an i29**. In the image and in the CI: `nftables` with `fw4`, `dnsmasq`, `odhcpd`, PPPoE, `setDeviceMode`, `setDhcpPool`, `managePortForward`, `setWanMacClone`.

- **To allow it on a bench i29:** `echo 1 > /etc/i29pro_router_mode.enabled`. Then `lan1` (or `lan1.<vlan>`) is the WAN, `lan0` and the Wi-Fi stay in `br-lan`, and `dnsmasq`, `odhcpd` and the firewall start.
- **To go back:** `setDeviceMode` with `mode` `ap`, then remove that file. Both sockets are in `br-lan` again, the DHCP server stops.
- **Memory:** 27 to 30 MB available as an access point (HWF §60, §63). What `dnsmasq`, `odhcpd` and the table of connections take under load is not measured, nor is what 128 MiB allow.

What it must do before it is offered (maintainer, 2026-12-26):

| Area | What | Today |
|---|---|---|
| WAN | DHCP, fixed address, PPPoE with the VLAN of a fibre line, MAC copied, IPv6 (prefix or SLAAC) | The MAC is written; PPPoE has no page |
| LAN | Pool of addresses, fixed leases, a name server | The pool is written; the fixed leases have no page |
| Zones | `wan`, `lan`, `iot`, `guest`: the guests to the Internet only, the LAN to the IoT and not the other way | Not written |
| NAT | Port forwarding, UPnP off | The first is written |
| Speed | The hardware table for routed traffic (`grx500_pae`) or a limit against latency (`cake`), not both | The table is in the kernel, `flow_offloading_hw` off, never tried |
| Page | *How do you want to use this product?* at the first start. The page of an access point hides WAN, NAT and DHCP; the change says what it does: the role of `lan1`, a second DHCP server on the network, the restart | The choice is in the assistant, the rest is not |
