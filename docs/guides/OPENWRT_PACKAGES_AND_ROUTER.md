# OpenWrt packages, guest networks and VLAN, router and client modes

What is known for the lines F2, F7, F10, F12, W5, W6 and W12 of [the plan](../PLAN.md#what-is-left). The order of the work is there, not here.

## 1. OpenWrt 25.12 packages (`apk`)

- **Signature:** the image trusts OpenWrt's official key only, `openwrt-25.12.pem` (T185, read on the i29, HWF §55). HWF = [hardware log](../reference/HW_FINDINGS_2026-12-20.md).
- **What installs:** the programs of `mips_mips32`. The image points its list there by itself ([`98-i29-apk-feeds`](../../research/kernel-6.12/files/etc/uci-defaults/98-i29-apk-feeds)). **Not `mips_24kc`:** it is compiled with MIPS16, which this processor does not have, and its programs stop with `Bus error`.
  `apk update`, then `apk add NAME`; `apk del NAME` takes it away. On the i29 (HWF §69): `8,963` packages listed, signature verified, and `htop 3.5.3` installed and purged cleanly (`E123`). Only `kmod-tun` from a build with modules remains.
- **Room:** 4.9 MB free in `/overlay` (HWF §63), for the packages and the settings together.

  Installed and started on a virtual machine (2027-01-01), the image `fa05d43` with its `/overlay` of 5.4 MB free, one after the other. They were still there after a restart:

  | Package | Room in the flash |
  |---|---:|
  | `nano` | 432 KB |
  | `htop` | 136 KB |
  | `tcpdump-mini` | 332 KB |
  | `mtr-nojson` | 64 KB |
  | `curl` | 504 KB |
  | `bash` | 680 KB |
  | `socat` | 168 KB |
  | `iftop` | 8 KB, next to `htop` and `tcpdump-mini` |
  | `openssh-sftp-server` (`scp` and `sftp` without the option `-O`) | 88 KB |
  | `python3-light` | 13 MB: stops half way when the storage is full. `apk del python3-light` gives the room back, `/pro/` went on |
  | `adguardhome` | 37 MB: out of the question |

- **An update of the image takes the packages away:** it keeps settings, nothing of `/usr` (read in `/lib/upgrade/keep.d`). Install them again.
- **Do not type `apk upgrade`.** It would replace 7 packages (simulated on the i29, T227, and on the virtual machine): our corrected `usteer`, and `iperf3`, `libmosquitto-nossl`, `luci-lib-jsonc`, `luci-lib-nixio`, `libcares`, `libiperf3`. The C library and the kernel are not touched. Install one package at a time.
- **A kernel module (`kmod-*`) cannot come from there:** OpenWrt has no build for this chip. So `wireguard-tools`, `openvpn-mbedtls` and `tailscale` are refused, for want of `kmod-wireguard` or `kmod-tun`. A module goes with **one build only**: the version of its kernel ends with a sum of the whole configuration, and `apk` refuses any other (tried with a `kmod-tun` of OpenWrt for the same Linux 6.12.122).
  Our CI keeps the modules of each build beside its image, in `xrx500-6.12-i29-modules`: those of the image, and `kmod-tun` and `kmod-wireguard`, which are not in it. Take them from the run that made the image of the i29 (`cat /usr/share/i29-pro/commit`), compare the SHA-256, then, all the files that it needs in one command:

  ```sh
  scp -O kmod-tun-*.apk root@ROUTER:/tmp/
  ssh root@ROUTER 'apk add --allow-untrusted /tmp/kmod-tun-*.apk'
  ```

  For another module, one line `CONFIG_PACKAGE_kmod-NAME=m` beside these two in [the workflow](../../.github/workflows/research-kernel-xrx500.yml), then the image of that build with it. Nobody has installed one yet: the first build with these lines gives them.
- **A program that needs `bpf()`** installs and does not work: `CONFIG_BPF_SYSCALL` is off in [`config-i29-trim`](../../research/kernel-6.12/config-i29-trim). It stays off: **208,106 bytes more, compressed**, measured with the configuration of `fa05d43` on a MIPS kernel of the same version. The kernel has 1,925,279 bytes: 2,133,385 with it, 36,233 over the limit of 2 MiB. The two modules above cost the kernel 483 bytes.
- **SNMP (F7b):** `mini_snmpd` is in the image, off, with our own settings and start script: read only, from the LAN only, v2c, without the rights of root. Nothing to install ([E120](I29_TRIALS.md)). `snmpd`, which has v3, would take 322 KB of the flash in place of 29.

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

## 4. Router mode (F12), client mode (W12)

*Network*, *Operating mode*, or the first step of the assistant. The i29 is an access point at the start; the mode can be changed at any time, and **each mode keeps its settings**. Trial: [E100](I29_TRIALS.md#on-any-image-not-during-a-watch).

| | Access point | Router | Wi-Fi client |
|---|---|---|---|
| Sockets | Both, with the Wi-Fi, in the network of the box | One towards the box or the modem, chosen in `/pro/`, with its VLAN if the provider wants one. The other and the Wi-Fi: the network of the i29 | No cable to the box: the i29 joins its Wi-Fi, or the one of a phone, in one band. The sockets chosen in `/pro/` and the Wi-Fi: the network of the i29 |
| Addresses | The box gives them | The i29 gives them: DHCP, names, IPv6 | As a router |
| Towards the Internet | The box | Automatic, fixed address or PPPoE. Masquerade, and nothing comes in but the port forwards; `/pro/` and SSH answer the private addresses on that side if the box is ticked, never through PPPoE | As a router, without PPPoE and without a VLAN |
| VLANs of `/pro/`, *Block Home LAN* | As set | The VLANs are off, kept for the way back. *Block Home LAN* and *Local only* work in the same way | As a router |

**What is kept.** The part that only makes sense in one mode (interfaces, sockets, VLANs on or off, the DHCP server, the Wi-Fi network that is joined) goes to `/etc/i29pro_modes/` when the mode is left, and comes back to the letter with it. The Wi-Fi, its networks and passwords, the port forwards, the reserved addresses and everything else are shared. The password of the provider and the one of the network that is joined stay on the i29 and are never shown; the second is asked again for a network of another name.

**A client shares its radio.** In the band of the network that is joined, the networks of the i29 take its channel, and stay off while it cannot be reached; the other band does not change, and is the one for the devices. The band of a client has no automatic channel at night. The client mode is closed until its trial (`client`, [E130](I29_TRIALS.md#on-any-image-not-during-a-watch)); what the driver does: [`0078`](../../research/kernel-6.12/wave600-gen6b/README.md#client-mode-0078).

**What protects the house.** `/pro/` refuses a network that the box uses already, and asks again when the box is on the wrong socket: two DHCP servers on one network. Without a *Confirm* within five minutes the former mode comes back, also after a power cut. When the mode has changed, the devices are asked to come back, so that they take an address of the new network.

- **What it costs.** What goes to the Internet passes through the processors: about 400 Mb/s are expected, nothing was measured. `flow_offloading_hw` stays off. 8192 connections at most, for 128 MiB of memory: [`f12_router_bench.sh`](../../tools/f12_router_bench.sh) reads what is left.
- **Where it was tried:** [`router612_it.sh`](../../tests/integration/router612_it.sh), a box, the i29 and a computer in three network stacks, with the programs of OpenWrt 25.12: DHCP, a reserved address, names, masquerade, IPv6, a port forward, a real PPPoE session on a VLAN, the way to the access point and back. On a virtual machine with the whole system, a power cut before the *Confirm* (the access point is back to the letter) and after it (still a router). The settings of the three modes, from each one to the others and back: [`settings612_it.sh`](../../tests/integration/settings612_it.sh). **Nothing of it has run on an i29.**
- **Not there:** UPnP, left out on purpose; limits against latency (`cake`) on the side of the Internet.
