# OpenWrt `lantiq/xrx500` — Tenda i29 V1.0 Status Report (2026-12-20, updated 2026-12-21)

Ready-to-share summary for the OpenWrt forum / `mordesku/openwrt-tp-link-ax50` port maintainers. Zero secrets, zero vendor binaries, zero personal identifiers.

## Hardware Summary
- **Device:** Tenda i29 V1.0 (PCB `10049638 V1.0`), PoE Wi-Fi 6 AX3000 ceiling AP
- **SoC:** Intel/Lantiq **GRX350** (`xrx500`, MIPS `interAptiv`, 4 VPEs, `800 / 600 / 150 MHz`)
- **RAM:** **`128 MiB` physical** (`mem=128M@512M`; U-Boot prints `DRAM: 224 MiB` as an AX50 leftover — memory above `0x27ffffff` aliases). OpenWrt `25.12.6` / Linux `6.12.112` sees **`96,684 KiB`** usable after DMA/CBM reservations.
- **Flash:** Winbond **`W25Q128BV`** (`16 MiB` SPI NOR, `manuf ef, jedec 4018`, `256 B` page, `64 KiB` erase)
- **Wi-Fi:** Dual-PCIe Intel/MaxLinear **WAV654** (`8086:09d0`, `gen6b` firmware, `cal_wlan0.bin` in factory calibration partition)
- **Bootloader:** `U-Boot 2016.07-INTEL-v-3.1.177` (note: command is **`tftp`**, not `tftpboot`)
- **UART (`J1`, `115200 8N1`, `3.3 V` TTL):**
  - `[1] ■ 3.3 V` (linked to `TP5` — **do NOT connect**)
  - `[2] ○ TX` (i29 → adapter RX)
  - `[3] ○ RX` (adapter TX → i29)
  - `[4] ○ GND` (near `J1` silkscreen, linked to `TP31`)

## Verified Working on Live Hardware (OpenWrt `25.12.6` / Linux `6.12.112`, from RAM, then installed in flash on 2026-12-20)
Built on top of `mordesku/openwrt-tp-link-ax50` (`04bbf10`) with the i29 port layer in `research/kernel-6.12/`:
- **Boot & SMP:** `4/4` CPUs online, GPTC timers, `cpufreq` live switching (`800 / 600 / 150 MHz`), `hwmon` CPU temp sensor (`62.1 °C` idle)
- **SPI NOR (`W25Q128BV`):** `9/9` MTD partitions read cleanly to EOF; `4/4` checked SHA-256 bit-exact against stock `4.9.206`
- **Ethernet (both ports native!):**
  - `LAN0` (PoE): `phy/rgmii`, `1 Gbps/Full` — **works natively with no extra pinmux patch**
  - `LAN1`: `phy/gmii`, `1 Gbps/Full`
  - `tenda,i29-guard` configures `lan0 lan1` with DHCP in `02_network`
- **Networking / Security / UI:** `VLAN 802.1Q` (`br-lan.99`) + `nftables` filtering OK; `green_led` / `red_led` OK; `/pro/` web UI responds `200` in `14.8 ms`
- **Hardware Watchdog (`grx500-wdt`):** stays up `> 100 s` healthy; `ubus call system watchdog '{"stop":true}'` triggers SoC hardware reset (`ROM VER: 2.1.0`) in **`35.0 s`** (note: Linux ignores `SIGSTOP` on PID 1)
- **Rescue & Recovery (`G2` HELD):**
  - `i29-rescue.bin` boots in `10 s` (`Trial from RAM: for this kernel the whole flash is read-only`, `mtd0..mtd8/flags = 0x800`, `dropbear` listening on `192.168.2.1:22`, `i29-flash erase yes` refused)
  - Real `run update_kernel` round-trip (`2,097,152 B` at `2.4 MiB/s`, `Erased: OK`, `Written: OK`) restores stock `4.9.206` cleanly
- **Wi-Fi 6 (`wave600_wifi` `gen6b`):**
  - Milestones `1 / 2 / 4 PASS`, `HE160` / `MCS 0–11` exposed, `antenna 0x5↔0x1` / `0xa↔0x2` switch OK, `wlan0` / `wlan1` beacons live
  - Data path on both bands with real clients (2.4 GHz WPA2, 5 GHz WPA3), firmware fault recovery in about 4 s, a 7 h 50 overnight run at 83 °C (patches `0007`-`0009`)
- **Installed in flash behind a boot guard (2026-12-20):** three failed boots start a rescue system, which restored the main system with `i29-flash`; proven for real

## Upstream Findings / Open Issues for `xrx500`
1. **`wave600_dma.c:537–543` client-connect Data Bus Error (`ExcCode 07`):**
   - Invalid `payload_addr` in IRQ context (`status0 = phys_to_virt(payload_addr + metrics_off + 48)` → `badvaddr=0x60590000`).
   - Guarded with `pfn_valid()` + `dev_warn_ratelimited()` in `research/kernel-6.12/wave600-gen6b/0007-wave600-validate-rx-payload-addr.patch` (PR #57, merged; superseded by a fix that recycles the descriptor, `0007` in PR #62, after the guard caught the first version looping).
2. **`15_extract_wifi_caldata.sh` missing `. /lib/functions.sh`:**
   - Leaves `board_name` / `find_mtd_part` undefined in preinit. Fixed in PR #57, merged (and registered in `preinit_mount_root` for flash boots, PR #62).
3. **Local `LAN1` TCP throughput gap:**
   - `44.7 Mbps` (Router → Mac) on `6.12.112` vs `88.1 Mbps` on stock `4.9.206`; unaffected by `IRQ47` / `RPS` affinity.
4. **`EIP-97` hardware crypto absent:**
   - Only software crypto drivers registered in `/proc/crypto` on `6.12.112`.

5. **Broadcast/multicast not delivered to Wi-Fi clients in `dc_mode0`** (ARP, mDNS): unicast works; the group sub-interface used (`0x00ff`) is the suspect.
6. **Intermittent firmware asserts** (`APP_FATAL core=0 line=244`), recovered in about 4 s.

## Remaining (`10/13` of the first-installation checklist)
- `#6` / `#12` three cold boots and an hour under 100 °C, recorded on the installed system
- `#13` the installed image from one green CI run

Full technical log: [`HW_FINDINGS_2026-12-20.md`](HW_FINDINGS_2026-12-20.md) | First flash checklist: [`FIRST_FLASH_6.12.md`](FIRST_FLASH_6.12.md) | RAM/UART guide: [`UART_RAM_BOOT.md`](UART_RAM_BOOT.md)
