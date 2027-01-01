# OpenWrt packages, guest networks and VLAN, router mode

What is known for the lines F2, F7, F10, F12, W5 and W6 of [the plan](../PLAN.md#what-is-left). The order of the work is there, not here.

## 1. OpenWrt 25.12 packages (`apk`)

- **Signature:** the image trusts OpenWrt's official key only, `openwrt-25.12.pem` (T185, read on the i29, HWF §55). HWF = [hardware log](../reference/HW_FINDINGS_2026-12-20.md).
- **Room:** 4.9 MB free in `/overlay` (HWF §63).
- **What installs:** programs of `mips_mips32` (`nano`, `tcpdump`, `mtr`, `curl`, `mini-snmpd`...). The image points its list there by itself ([`98-i29-apk-feeds`](../../research/kernel-6.12/files/etc/uci-defaults/98-i29-apk-feeds)), and the CI installs one in a virtual machine. On the i29: the signature is good and `mini_snmpd` resolves, nothing has been installed yet. **Not `mips_24kc`:** it is compiled with MIPS16, which this processor does not have, and its programs stop with `Bus error`.
- **Do not type `apk upgrade`.** It would replace 7 packages (T227, simulated on the i29): our corrected `usteer`, and `iperf3`, `libmosquitto-nossl`, `luci-lib-jsonc`, `luci-lib-nixio`, `libcares`, `libiperf3`. The C library and the kernel are not touched. Install one package at a time.
- **What cannot come from there:** a kernel module (`kmod-*`), since OpenWrt has no build for this chip: it must come from our CI. Nor a program that needs `bpf()`: `CONFIG_BPF_SYSCALL` is off in [`config-i29-trim`](../../research/kernel-6.12/config-i29-trim).
- **SNMP (F7b):** `mini_snmpd` is in the image, off, with our own settings and start script: read only, from the LAN only, v2c. Nothing to install ([E120](I29_TRIALS.md)). `snmpd`, which has v3, would take 322 KB of the flash in place of 29.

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

## 4. Router mode (F12)

*Network*, *Operating mode*, or the first step of the assistant. The i29 is an access point at the start; the mode can be changed at any time, and **each mode keeps its settings**. Trial: [E100](I29_TRIALS.md#on-any-image-not-during-a-watch).

| | Access point | Router |
|---|---|---|
| Sockets | Both, with the Wi-Fi, in the network of the box | One towards the box or the modem, chosen in `/pro/`, with its VLAN if the provider wants one. The other and the Wi-Fi: the network of the i29 |
| Addresses | The box gives them | The i29 gives them: DHCP, names, IPv6 |
| Towards the Internet | The box | Automatic, fixed address or PPPoE. Masquerade, and nothing comes in but the port forwards; `/pro/` and SSH answer the private addresses on that side if the box is ticked, never through PPPoE |
| VLANs of `/pro/`, *Block Home LAN* | As set | The VLANs are off, kept for the way back. *Block Home LAN* and *Local only* work in the same way |

**What is kept.** The part that only makes sense in one mode (interfaces, sockets, VLANs on or off, the DHCP server) goes to `/etc/i29pro_modes/` when the mode is left, and comes back to the letter with it. The Wi-Fi, its networks and passwords, the port forwards, the reserved addresses and everything else are shared. The password of the provider stays on the i29 and is never shown.

**What protects the house.** `/pro/` refuses a network that the box uses already, and asks again when the box is on the wrong socket: two DHCP servers on one network. Without a *Confirm* within five minutes the former mode comes back, also after a power cut. When the mode has changed, the devices are asked to come back, so that they take an address of the new network.

- **What it costs.** What goes to the Internet passes through the processors: about 400 Mb/s are expected, nothing was measured. `flow_offloading_hw` stays off. 8192 connections at most, for 128 MiB of memory: [`f12_router_bench.sh`](../../tools/f12_router_bench.sh) reads what is left.
- **Where it was tried:** [`router612_it.sh`](../../tests/integration/router612_it.sh), a box, the i29 and a computer in three network stacks, with the programs of OpenWrt 25.12: DHCP, a reserved address, names, masquerade, IPv6, a port forward, a real PPPoE session on a VLAN, the way to the access point and back. **Nothing of it has run on an i29.**
- **Not there:** UPnP, left out on purpose; limits against latency (`cake`) on the side of the Internet.
