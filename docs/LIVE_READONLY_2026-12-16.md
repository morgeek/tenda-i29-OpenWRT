# Live read-only tests on the i29, 2026-12-16 (second series)

Run over SSH on the maintainer's router (stock kernel 4.9.206, Pro stack installed) at 11:22–11:30 CET, with a second memory pass at
13:13. They follow the first series of the day ([`READONLY_TESTS_2026-12-16.md`](READONLY_TESTS_2026-12-16.md)).
Nothing was written to flash or to `/overlay`: no `uci commit`, no service restart, no Wi-Fi reload, no reboot.

Raw outputs of items 1 to 5: [`tests/fixtures/stock-2026-12-16/`](../tests/fixtures/stock-2026-12-16/README.md) (identifiers redacted).
The outputs of items 6 and 7 stay off Git: the calibration belongs to one device, and the memory log holds raw words of Linux RAM.

## Summary

**The board has 128 MiB of DRAM, not 224, 256 or 480.** Every physical address sampled from `0x28000000` to `0x3FFFFFFF` returns the
same words as the address 128, 256 or 384 MiB below it ([item 7](#7-dram-size)). Never boot with `mem=224M`.

| Track | What these tests change |
|---|---|
| **A. Pro stack on the stock firmware** | Real outputs for parser tests. 8 networks per radio at most, one of them taken by the vendor's base interface. Channel switch (CSA) and 802.11v are available; 802.11r and 802.11k are not configured in `hostapd`, whatever `steerd` says. No spare RAM to unlock |
| **B. Hardware control** | The "full RAM" goal is closed: there is no hidden RAM. `/dev/mem` can be mapped, so registers can be read without a new module. No kexec |
| **C. Linux 6.12** | The device tree must declare `0x20000000` + `0x08000000` (it does). The calibration file passes every check followed in the open driver's parser, but needs two unpack steps. The real MAC must come from `ethaddr` |

## 1. Plugin fixtures

**Run:** every read command used by rpcd `i29pro` and by `i29prod`, one file per command.

**Skipped because they change state:** `sta_steer`, `chan_switch`, `disassociate`, `reload_wpa_psk`, the neighbour database commands, every
`*_SET`, `iw set txpower` and `iw scan ap-force`. Also skipped, because they can hold secrets: `logread`, `dmesg` and `uci show` of
`wireless`, `network`, `system`, `firewall`, `dhcp` and `vlan`.

**Result:** all commands answered. Two gaps: `scan dump` is empty on both radios (no scan was started), and the two stations probed have no
Wi-Fi 6, so there is no successful HE fixture, only the error text.

| Track | Meaning |
|---|---|
| A | The Lua and C parsers can be tested against real stock output instead of hand-written samples |
| B | — |
| C | Reference of what the back-end must produce by other means on 6.12 |

## 2. Switches (GSWIP)

**Run:** `switch_cli dev=0|1`, `*_GET` and `*_READ` commands only.

| | dev0 (left) | dev1 (right) |
|---|---|---|
| Hardware revision | `0x212` | `0x212` |
| VLAN-aware | off | on |
| Links | ports 1–6 down | port 15 (`eth1`) up, 1000 Mb/s full duplex |
| MAC table | empty | Wi-Fi clients on port 7, wired ones on port 15 |
| Counters | all 0 | port 15: no FCS error, no drop |

On both: no VLAN member, PVID 0 on the ports read, maximum packet length 9600, IGMP snooping mode 0 (off).
Two commands failed on both switches: `GSW_MULTICAST_TABLE_ENTRY_READ` (error -2) and `GSW_DEBUG_RMON_PORT_GET` without arguments (error -1).

| Track | Meaning |
|---|---|
| A | The switch holds no VLAN today, so VLAN features start from a blank table. Multicast is not filtered by the hardware |
| B | The whole switch state can be read with the stock tool |
| C | Reference state for the GSWIP driver: uplink on the right switch, Wi-Fi behind port 7 |

## 3. Wi-Fi

**Run:** `iw`, `hostapd_cli` (read commands), `/proc/net/mtlk`, the generated hostapd configs. Not read: `fw_dump`, `hw_reg_dump`,
`trace_buffer`, raw `eeprom`.

| Item | Found |
|---|---|
| Versions | driver 6.1.0, hostapd 2.9, loaded firmware `FW_WLAN6.1.1.72_CAE_20201204` (`/etc/wave_components.ver` says `20200903`) |
| Firmware recoveries | 0 |
| **Networks per radio** | **8** (`#{ managed, AP } <= 8`, one channel). The base interface (`wlan0`, `wlan2`) uses one, which leaves 7 |
| Base interface | `wlan0` and `wlan2` are configured as open networks (`wpa=0`) bridged to `br-lan`, with no client. [`WAV600_GEN6B_STUDY.md`](WAV600_GEN6B_STUDY.md) describes a hidden master VAP in the vendor driver, which is probably this one. Passive scan from a Mac (10 scans, 13:30): neither base SSID is broadcast, although hostapd says `ignore_broadcast_ssid=0`, both ENABLED; see §8. Whether a client that knows the SSID can join was not tested: open security question |
| Clients | `ap_max_num_sta=128` per radio; `max_num_sta` 64 on the 2.4 GHz network, 48 on the 5 GHz one |
| **CSA** (channel change without disconnection) | **Yes**: driver flag `AP_CSA` |
| **802.11v** (BSS transition) | **Yes**: `bss_transition=1` on every network |
| **802.11r / 802.11k** | **Not enabled.** The hostapd binary contains the strings, but neither generated config enables them, although `steerd.roam.dot11r_enable=1`. That setting alone therefore does not give fast roaming |
| Security | 5 GHz: WPA2-PSK + SAE, management frame protection optional. 2.4 GHz: WPA2-PSK, no protection |

| Track | Meaning |
|---|---|
| A | Up to 7 SSIDs per band can be offered next to the base interface. Do not show 802.11r as active on the strength of the `steerd` setting. Enabling 802.11r/k needs a change to the generated hostapd config, not tested here |
| B | — |
| C | Feature target for `gen6b`: 8 networks, 128 clients and CSA. The open driver is below that on clients and CSA today ([known limits](../research/kernel-6.12/wave600-gen6b/README.md#known-limits)) |

## 4. Kernel

**Run:** `/proc`, `/sys`, sysctl, module list, watchdog state.

- **No `/proc/config.gz`**: the stock kernel configuration cannot be read from the router.
- **`/dev/mem` looks unrestricted**: `devmem_is_allowed` is not in the symbol table, so `STRICT_DEVMEM` is very likely off, and mapping RAM
  works. `read()` fails above the RAM known to Linux ("Bad address"); `mmap` does not.
- **Unsigned modules should load**: `sig_enforce=N`, `modules_disabled=0`. Read from the settings; no module was loaded to prove it.
- No kexec: `sys_kexec_load` is only a weak symbol.
- `panic=3`, `panic_on_oops=1`: a kernel crash reboots the router by itself after 3 s.
- Watchdog 0 is active (30 s, fed by procd); 1 and 2 are inactive.
- **CMA reserves 32 MiB** of the 128, with 8 kB free. At that moment `MemAvailable` was 33.6 MB of 121.7 MB.

| Track | Meaning |
|---|---|
| A | RAM is the hard limit: about 33 MB available and nothing to add. Keep new daemons small |
| B | Registers can be read from user space; a custom module is possible if it matches the 4.9.206 ABI |
| C | 6.12 cannot be started from the running system with kexec. The RAM boot still needs the U-Boot console ([`M7_RAM_BOOT_TEST.md`](M7_RAM_BOOT_TEST.md)) |

## 5. Packet acceleration (PPA / MPE)

**Run:** `ppacmd get*`, `/proc/ppa`. Not read: `mpe/fw`, `mpe/fw_dbg`, `mpe/test`, `mpe/tc_full_dbg`, `mpe/ipsec/xfrm`, `pae/lro/flush`.

- PPA 4.0.0, **MPE firmware 1.1.4.0 (Silver)**, running on CPU 3.
- Acceleration is on for LAN and WAN, with 33 bridge entries and **0 MPE sessions**.

| Track | Meaning |
|---|---|
| A | 0 MPE sessions was seen on a router that works normally: on its own, the UI should not report it as a fault |
| B | — |
| C | Baseline to compare with the PAE offload on 6.12. MPE takes the fourth virtual CPU on the stock system |

## 6. Wi-Fi calibration file

**Run:** the live `cal_wlan0.bin` was decoded off the router, with a decoder written from the parser of
[`maxlinear/iwlwav-dev`](https://github.com/maxlinear/iwlwav-dev) (commit `fca84700`, `mtlk_eeprom.c` and `cis_manager.c`).

**Container.** The calibration partition holds `gzip(tar(wlanconfig.gz))`, and `wlanconfig.gz` is `gzip(tar(cal_wlan0.bin))`.
The content is identical to the live file.

**Header.** 2,048 bytes, 670 used, little-endian.

| Offset | Size | Content | Value |
|---|---|---|---|
| `0x00` | 2 | Signature | `0x1BFC` |
| `0x02` | 1 | File type | `0x30` |
| `0x04` | 4 | Revision, class | 0 |
| `0x08` | 4 | PCI vendor, device | `0x1A30`, `0x0910` |
| `0x0C` | 4 | Subsystem vendor, device | 0 |
| `0x10` | 4 | Link capabilities | 0 |
| `0x28` | 1 | Format version | 6, the only one the gen6 driver accepts |
| `0x29` | — | Sections, until a code `0x00` or `0xFF` | |

**Sections.** Each is a 1-byte code, a 16-bit little-endian length, then the data.

| Code | Content | In this file |
|---|---|---|
| `0x60` | Card ID: type, revision, production, options, RF chip, MAC, serial, week and year | 16 bytes |
| `0x61` | TX power: antenna mask and region count, then per channel and bandwidth a gain and a linear fit (`a`, `b`) for each antenna | Two: 5 GHz (antennas 1 and 3, 20 entries) and 2.4 GHz (antennas 0 and 2, 3 entries) |
| `0x63` | RX gain and RSSI: antenna mask, frequency range, calibration frequency and temperature, table | Two: 2400–2500 MHz and 5180–5900 MHz |
| `0x64` | Crystal trim | 2 bytes |
| `0x85` | CRC32 | Absent; the driver accepts that |

After the end marker there are leftovers of older sections. The parser stops before them.

| Track | Meaning |
|---|---|
| A | — |
| B | Keep the calibration partition safe: the factory fallback `cal_wlan0.bin.bk` has **different** values and does not replace it |
| C | One file covers both bands and passes every check followed in the open parser (by reading the code; the driver was not run). The boot script must unpack twice. The MAC and serial in the file are the same as in the fallback, so they are generic: take the real MAC from `ethaddr` |

## 7. DRAM size

**Question:** U-Boot hard-codes 224 MiB, the stock device tree says 480 MiB, and Linux is limited to 128 MiB. Which one is real?

**Method.** If only 128 MiB answers, an address above `0x27FFFFFF` wraps and returns the same words as the address a multiple of 128 MiB
below it. The stock tool `/usr/sbin/mem -d` (display only, `mmap` of `/dev/mem`) read 8 words at each address. Memory was never written.
First pass: addresses chosen in kernel code and in RAM. Second pass: one address every 16 MiB.

| Pass | Addresses | Compared with | Result |
|---|---|---|---|
| 11:29 | `0x28200000`, `0x30200000`, `0x38200000` | `0x20200000` (kernel code) | match |
| 11:29 | `0x28210000`, `0x28300000` | `0x20210000`, `0x20300000` | match |
| 11:29 | `0x2B000000`, `0x2C000000` | `0x23000000`, `0x24000000` | match |
| 13:13 | `0x28000000` … `0x2F000000`, every 16 MiB (8) | 128 MiB below | 8 of 8 match |
| 13:13 | `0x30000000` … `0x37000000`, every 16 MiB (8) | 256 MiB below | 8 of 8 match |
| 13:13 | `0x38000000` … `0x3F000000`, every 16 MiB (8) | 384 MiB below | 8 of 8 match |

No mismatch in any comparison.

**Limits**

- It is a sample: 8 words per address, no write test.
- In the second pass, only the addresses that map to `0x21000000`, `0x23000000`, `0x24000000` and `0x25000000` (12 of 24) hold 8 distinct
  words. The other 12 hold repeated patterns, so their match proves less. `0x26000000` and `0x27000000` even have the same content.
- In the first pass, only three samples are above `0x30000000`, two of them with a low reference (`0x3C200000` had none).
- No DDR controller register was read (no such node was found), and the marking of the DRAM chip is unknown. The result is the RAM that
  answers with the controller as the bootloader sets it up.
- One read past the first serial register ended in a user-space "Bus error", without a kernel panic.

| Track | Meaning |
|---|---|
| A | No RAM to gain: the stock `mem=128M@512M` already gives everything |
| B | Axis A3 of [`CONTROL_SURFACE_MAP.md`](CONTROL_SURFACE_MAP.md) is closed. `mem=224M` would make Linux use the same RAM twice and corrupt it |
| C | Memory node `0x20000000` + `0x08000000`. The 6.12 image, its Wi-Fi firmware and buffers must fit in 128 MiB |

## 8. Open base interfaces: passive scan (13:30)

- Router (read only): `wlan0` (2.4 GHz, ch 11) and `wlan2` (5 GHz, ch 36) are ENABLED, `wpa=0`,
  `ignore_broadcast_ssid=0`, bridged to `br-lan`, 0 clients.
- Mac, 10 passive scans (`system_profiler` and the native macOS API, hidden networks included):
  4 or 5 networks each time, **none open**; the two base SSIDs never appeared, while networks on the
  same channels were received at -36/-39 dBm. macOS withheld BSSIDs, so the comparison is by SSID.
- Reading: the vendor driver probably keeps the base (master) VAP silent despite the hostapd config.
- **Not proven:** that it ignores a directed probe for its exact SSID. If it answered, a client knowing
  the SSID would reach the LAN without a password. Next step (needs the owner's go-ahead): directed
  probe, then a join attempt from a second device, never from the Mac on the i29's Wi-Fi. Mitigation
  candidate if it answers: give the base VAPs WPA2/WPA3 or a random SSID (config write, owner decides).
