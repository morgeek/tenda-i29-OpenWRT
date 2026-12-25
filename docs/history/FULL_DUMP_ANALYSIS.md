# i29 Full Flash Dump: Offline Analysis

> **History (2026-12-21):** Offline analysis of the 2026-12-12 flash backup and the restore matrix; the listener handshake, the UART console and the 6.12 installation have followed. Current state: [STATUS.md](../STATUS.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Status: **partial; the verified static manifest, path/size-only JFFS2 scan and restore matrix are complete. The paired reads were done on 2026-12-16 ([`READONLY_TESTS_2026-12-16.md`](READONLY_TESTS_2026-12-16.md), test 3), which closes T22; the device tree was checked on a booted kernel in M7 (HW_FINDINGS §16).**
This analysis uses the maintainer's existing 2026-12-12 full-flash backup at
`../mtd_backups_20261212/`. The binary files remain outside Git. This report contains only hashes,
offsets, sizes, package metadata and conclusions; it contains no environment values, MAC suffixes,
serials, credentials or firmware bytes.

The read-only source set has a 16 MiB `mtd0` image, separate `mtd1`–`mtd4` and `mtd8` files, and a
SHA-256 sidecar. It does not have `.a`/`.b` double reads or an overlay tar. The 2026-12-14 live
inventory and boot log are used only where identified below; they are not a simultaneous capture.

## Integrity and Manifest

Command run from the repository root:

```sh
python3 tools/dump_check.py ../mtd_backups_20261212 --overlay-inventory --output-dir /tmp/i29-t22-jffs2-report
```

The checker confirmed the 16 MiB size, all supplied standalone partition slices, all sidecar hashes,
both environment CRCs, the kernel uImage header and payload CRCs, the SquashFS superblock, the
calibration gzip header and the JFFS2 marker. The reported `mtd5` payload is 2,076,560 bytes inside
the 2 MiB partition. Both copies at `mtd2` and `mtd3` have a valid primary environment; their second
0x2000-byte slots are erased. The live U-Boot analysis identifies `mtd2` as the active environment
and `mtd3` as the older copy; no variable values are repeated here.

| MTD | Name | Offset | Size | SHA-256 |
|---:|---|---:|---:|---|
| 0 | spi32766.1 | `0x000000` | 16,777,216 | `a01fd19fe22b542ec47fc206e359869d55e2b4c1654aa10d3c9e21669d98bed2` |
| 1 | uboot | `0x000000` | 524,288 | `b73429de9a51c2d5dbfea75162a032ce4cccea0a2a8d67b6968c9ea463d32117` |
| 2 | ubootconfigA | `0x080000` | 131,072 | `d5c3617f5ea9844555579d465b6253f318baf250e764435d639f84a9d90bfb0c` |
| 3 | ubootconfigB | `0x0a0000` | 131,072 | `21523f5a6f296e61c8c6bdfa16540f3c82d98d0799f75fa69a42fda03eb0c258` |
| 4 | calibration | `0x0c0000` | 262,144 | `998486dd0f1b2521ea9fa6fc4ba0275bde16adaa25e37035e3611220b01a84e5` |
| 5 | kernel | `0x100000` | 2,097,152 | `8eff75e281adc28111f5d4c00222af5890a2a06e1bd47d014d226434084dc0d8` |
| 6 | rootfs | `0x300000` | 12,582,912 | `a60ec09d7b20fddc4920ab1c58d3752e4c57fc7a841192f800dcf1c370694c79` |
| 7 | rootfs_data | `0xd00000` | 3,145,728 | `791c1f5a82a2e816fcadb0d94cba9d06bc3027f8b96ae8835e94c7c52156b8ba` |
| 8 | res (alias of the top of mtd7) | `0xf00000` | 1,048,576 | `9d7c7eafb728b1f15253cf52bf7148a51c5e75eef74144e5fbe3a8f8eea4cfde` |

The superblock reports SquashFS 4.0, XZ compression, 262,144-byte blocks, and 8,965,272 bytes
used. The 872 bytes after `bytes_used` are all zero through the next 4 KiB boundary; the remainder
to `0xbc0000` is erased (`0xff`). This is consistent with page-alignment padding. The documented
erased reserve `0xbc0000..0xcfffff` is fully `0xff`. No image bytes were written during this check.

## Region Findings

| Region | Finding |
|---|---|
| `mtd1` U-Boot | 512 KiB. Existing disassembly identifies the SPL, the LZMA U-Boot image and GPHY firmware. Keep the whole region as an irreplaceable recovery asset. See [`UBOOT_RECOVERY_G2.md`](../guides/UBOOT_RECOVERY_G2.md). |
| `mtd2`/`mtd3` environments | Primary environment CRCs are valid. The `mtd2` redundant slot at flash `0x82000` is erased; `mtd3` is an older valid environment, not the redundant copy selected by this U-Boot. Unit identifiers and secret values are intentionally omitted. |
| `mtd4` calibration | Gzip → tar containing `wlanconfig.gz` (563 bytes) → gzip → tar containing one `cal_wlan0.bin` (2,048 bytes). The boot log confirms the driver requests this one file for both radio bands. Validated 2026-12-20 via `tools/wav600_cal_check/check.py` (`RESULT: PASS` on both `wave600_wifi` and `iwlwav-dev`: 2.4 GHz TX 6 entries / antennas 0,2; 5 GHz TX 40 entries / antennas 1,3, [findings](../reference/HW_FINDINGS_2026-12-20.md#4-real-i29-wave600-calibration-check-toolswav600_cal_checkcheckpy)). Existing live analysis reports no MAC address in this partition. |
| `mtd5` kernel | Standard uImage magic and both CRCs validate. Payload is LZMA, 2,076,560 bytes, with roughly 20 KiB left in the 2 MiB partition. Kernel/load details are in [`FLASH_LAYOUT_AND_UBOOT_NOTES.md`](../reference/FLASH_LAYOUT_AND_UBOOT_NOTES.md). |
| `mtd6` rootfs | SquashFS v4.0; 2,116 inodes, 1,708 regular files and 277 symlink/other entries. Its opkg control directory contains 216 package records with package, version and source fields. The table below lists that inventory and the direct ELF dependency map. |
| `mtd7`/`mtd8` overlay | `mtd7` is the 3 MiB JFFS2 overlay at `0xd00000`; `mtd8` aliases its final 1 MiB. The 2026-12-12 snapshot has a complete path/size-only inventory below. No file payloads were decoded. This older dump is not the simultaneous 2026-12-14 live capture; existing live space findings are in [`FLASH_LAYOUT_AND_UBOOT_NOTES.md`](../reference/FLASH_LAYOUT_AND_UBOOT_NOTES.md) §6. |

### JFFS2 metadata inventory (2026-12-12 snapshot)

The 3 MiB region contains 48 eraseblocks of 64 KiB. The scanner validated 4,270 raw node headers,
including 128 inode metadata records and 66 directory entries; it recognized 20 cleanmarker-only
blocks, 28 blocks with other nodes and no fully erased blocks. The reachable namespace has 12
directories and 55 non-directory entries (44 regular files, 4 symlinks, 7 other), totaling 102,283
logical bytes. JFFS2 root inode 1 is implicit in this snapshot; Linux synthesizes that root when
the medium has children but no root inode node ([v4.9 `readinode.c`](https://github.com/torvalds/linux/blob/v4.9/fs/jffs2/readinode.c)).
The scanner follows the Linux v4.9 raw-node layout and block scan rules ([`jffs2.h`](https://github.com/torvalds/linux/blob/v4.9/include/uapi/linux/jffs2.h),
[`scan.c`](https://github.com/torvalds/linux/blob/v4.9/fs/jffs2/scan.c)). Header, inode-metadata,
dirent and name CRCs passed; file payloads and their data CRCs were not read or decoded. The paths
and logical sizes below are metadata only; they do not establish that the 2026-12-14 live overlay
has the same contents.

| Path | Logical size (bytes) |
|---|---:|
| `/overlay/.fs_state` | 1 |
| `/overlay/upper/etc/board.json` | 232 |
| `/overlay/upper/etc/config/admin` | 161 |
| `/overlay/upper/etc/config/apmng` | 235 |
| `/overlay/upper/etc/config/ethernet` | 460 |
| `/overlay/upper/etc/config/firewall` | 3,699 |
| `/overlay/upper/etc/config/ipsec` | 15 |
| `/overlay/upper/etc/config/iptv` | 568 |
| `/overlay/upper/etc/config/led` | 241 |
| `/overlay/upper/etc/config/msgd` | 50 |
| `/overlay/upper/etc/config/network` | 936 |
| `/overlay/upper/etc/config/ppa` | 490 |
| `/overlay/upper/etc/config/qos` | 1,218 |
| `/overlay/upper/etc/config/steerd` | 869 |
| `/overlay/upper/etc/config/system` | 868 |
| `/overlay/upper/etc/config/td_band_steer` | 230 |
| `/overlay/upper/etc/config/uc` | 1,148 |
| `/overlay/upper/etc/config/vlan` | 363 |
| `/overlay/upper/etc/config/wireless` | 10,594 |
| `/overlay/upper/etc/config/wireless_sdk` | 4,192 |
| `/overlay/upper/etc/config_backups/wireless.config` | 10,594 |
| `/overlay/upper/etc/crontabs/root` | 326 |
| `/overlay/upper/etc/crontabs/root_tmp` | 326 |
| `/overlay/upper/etc/database/default.bak.db` | 28,672 |
| `/overlay/upper/etc/database/default.bak.db-journal` | 0 |
| `/overlay/upper/etc/database/default.db` | 28,672 |
| `/overlay/upper/etc/database/default.db-journal` | 0 |
| `/overlay/upper/etc/database/network_topo.bak.db` | 18 |
| `/overlay/upper/etc/database/network_topo.bak.db-journal` | 0 |
| `/overlay/upper/etc/database/network_topo.db` | 18 |
| `/overlay/upper/etc/database/network_topo.db-journal` | 0 |
| `/overlay/upper/etc/group` | 137 |
| `/overlay/upper/etc/hosts` | 110 |
| `/overlay/upper/etc/igmpproxy.conf` | 23 |
| `/overlay/upper/etc/inittab` | 99 |
| `/overlay/upper/etc/openlldp.conf` | 139 |
| `/overlay/upper/etc/passwd` | 272 |
| `/overlay/upper/etc/profile` | 1,568 |
| `/overlay/upper/etc/profile.d/intel.sh` | 206 |
| `/overlay/upper/etc/rc.local` | 132 |
| `/overlay/upper/etc/sh/check_openlldp_process.sh` | 1,468 |
| `/overlay/upper/etc/sh/check_steerd_process.sh` | 327 |
| `/overlay/upper/etc/sh/check_wifi_cfg_process.sh` | 1,504 |
| `/overlay/upper/etc/shadow` | 178 |
| `/overlay/upper/etc/shells` | 9 |
| `/overlay/upper/etc/sysctl.conf` | 319 |
| `/overlay/upper/etc/trace.conf` | 84 |
| `/overlay/upper/etc/uci-defaults/10_migrate-shadow` | 0 |
| `/overlay/upper/etc/uci-defaults/12_network-generate-ula` | 0 |
| `/overlay/upper/etc/uci-defaults/13_fix_group_user` | 0 |
| `/overlay/upper/etc/uci-defaults/ethernet` | 0 |
| `/overlay/upper/etc/uci-defaults/firewall` | 0 |
| `/overlay/upper/etc/uci-defaults/uhttpd` | 0 |
| `/overlay/upper/etc/uci-defaults/users` | 0 |
| `/overlay/upper/etc/urandom.seed` | 512 |

### PPA / MPE baseline (Q6)

The SquashFS opkg metadata and `/etc/modules.d/` confirm the stock modules `ppa_api`,
`ppa_api_sw_accel_mod`, `ltq_pae_hal`, `ltq_tmu_hal_drv`, `ltq_mpe_hal_drv`, `ppa_drv_stack_al`,
`directpath-dp-xrx500`, `directpath_datapath`, `dc_mode-hw` and `directconnect_datapath`; the
`/etc/init.d/ppa` script supplies LAN/WAN/base interfaces through `sys_cli`. The project’s live
measurements record 2,048 PPA/MPE session entries. The dump establishes the package and init
configuration, but does not independently measure a 6.12 PAE implementation.

### Calibration extraction at preinit

`mtd4` can be extracted without interpreting calibration values: read the 256 KiB partition to
tmpfs, gunzip the outer stream to a tar archive, stream out its `wlanconfig.gz` member, gunzip
that to the inner tar archive, then stream out `cal_wlan0.bin` to the firmware-request directory
as `/tmp/wlanconfig/cal_wlan0.bin`. Confirm the extracted file is 2,048 bytes. The boot log shows
the same file name requested for both radios. This sequence preserves and exposes the original
payload unchanged; its binary fields remain undocumented.

### Questions Q1–Q8

| Question | Offline finding | Confidence / remaining work |
|---|---|---|
| Q1 | `flash_flash` reads a fixed 2 MiB from `0x100000`; an oversized kernel is truncated. | Confirmed by existing U-Boot disassembly; see [`KERNEL_FEASIBILITY_G1.md`](KERNEL_FEASIBILITY_G1.md). |
| Q2 | The chip ID is `0x0910` (B0 / gen6b), with the 8.4.2 firmware interface. | Confirmed in [`WAV600_GEN6B_STUDY.md`](../reference/WAV600_GEN6B_STUDY.md). |
| Q3 | `PSD.bin` contains the `0x0910` / `0x61` / `0x45` platform block and 67 rows. | Confirmed by the existing factory-image analysis; the gen6b parser must accept 67 rows. |
| Q4 | `.scd` files are logger databases and are not loaded by the firmware path. | Medium confidence; see [`WAV600_GEN6B_STUDY.md`](../reference/WAV600_GEN6B_STUDY.md). |
| Q5 | The live FDT is available as [`i29.dtb`](../../dumps/2026-12-14/i29.dtb). Comparing the draft with the [AX50 board DTS and GRX500 include at port revision `04bbf103`](https://github.com/mordesku/openwrt-tp-link-ax50/tree/04bbf1038a664ab9acd251e7a5b6d8b8ed9568f2/target/linux/lantiq/files/arch/mips/boot/dts/lantiq) confirms intentional board changes: 128 MiB memory, two status LEDs and one reset key, only switch ports 1/5, and a SPI-NOR layout instead of the AX50 NAND layout. The draft keeps PCIe0/1 resets and disables unused PCIe2/USB. Remaining DTS risks are the GSWIP route tables after dropping ports 2–4, GPHY mux and WAN `phy-mode`, Wi-Fi/MPE reserved memory, and missing watchdog, thermal, SSO LED, swreset and MPE/TOE descriptions. Its dynamic `firmware` partition also needs reconciling with U-Boot's fixed 2 MiB kernel read and stock rootfs offset. | Source-level static comparison complete. The device tree boots on the i29 since 2026-12-20 (HW_FINDINGS §16-22). No DTB was recovered from the standalone flash dump. |
| Q6 | Stock PPA/MPE module and service configuration is listed above. | High confidence from SquashFS package controls and init files. |
| Q7 | Device-specific data is in the active environment (`mtd2`), calibration (`mtd4`) and overlay (`mtd7`, including its `mtd8` alias). `mtd3` is an older generic environment. The firmware and kernel regions are not treated as per-device data. | High confidence for the locations already identified. The overlay table is path/size metadata from the 2026-12-12 dump; contents, paired reads and a contemporaneous overlay backup are unavailable. |
| Q8 | 216 package records and the direct ELF consumer graph are included below. Package `Source` values come from the `.control` files. | Static inventory only; it does not prove which files are loaded at runtime or via `dlopen()`. |

## Recovery and Preservation

| Region | Tenda Ethernet recovery | SPI clip | Linux `mtd` while booted | Consequence if damaged |
|---|---|---|---|---|
| `mtd1` U-Boot | No; listener writes from `0x100000` onward. | Yes, with a full verified backup. | Not confirmed safe; a write here can remove the only bootloader. | Device cannot reach the network listener; SPI restore is required. |
| `mtd2`/`mtd3` environment | No. | Yes. | `fw_setenv` could update it, **but U-Boot ignores it, except `ethaddr`: never write it**; raw writes are not part of this procedure. | Boot defaults may lose the unit MAC and boot settings; recovery may require SPI access. |
| `mtd4` calibration | No. | Yes. | Not confirmed safe; keep it read-only. | Per-device Wi-Fi calibration is lost; recovery needs the original partition. |
| `mtd5` kernel | Static U-Boot path supports it as part of the firmware payload; the live handshake was proven on the board on 2026-12-18 (`write` never run). | Yes. | Only through the normal upgrade path on a working system. | The listener is a plausible recovery path after power cycling; the write itself has never run on the board. |
| `mtd6` rootfs | Static U-Boot path supports it as part of the firmware payload; the live handshake was proven on the board on 2026-12-18 (`write` never run). | Yes. | Only through the normal upgrade path on a working system. | The listener is a plausible recovery path; the write itself has never run on the board. |
| `mtd7` overlay | A normal (`restore_flag=0`) listener update preserves it; the other erase mode clears only `0xd00000..0xefffff`. | Yes; `mtd8` is physically part of this span. | Normal overlay tools while booted; raw writes are not advised. | User configuration and installed Pro files can be lost. The top 1 MiB can remain stale after the wider listener erase. |
| `mtd8` alias | Not independently addressed; it is within the flash update span. | Yes, only as part of the full chip or full overlay restore. | Never write it independently; it aliases live overlay blocks. | A separate write would corrupt the upper overlay MiB. |

The network listener can restore the kernel and rootfs, but cannot repair damage to U-Boot, the
environment or calibration. Serial-console recovery now exists (UART working since 2026-12-20, [`HW_FINDINGS_2026-12-20.md`](../reference/HW_FINDINGS_2026-12-20.md)). Keep the original `mtd0_full_16m.bin`,
the standalone `mtd1`–`mtd4` files, the `mtd8` slice, their checksum sidecar and a separate `/overlay`
backup in two offline locations. `mtd2` and `mtd3` are not in the repository: they
hold data of one router.

## Remaining Work (as of 2026-12-14; T22 was closed on 2026-12-16)

- The checker verifies a single full flash and the available sidecar. It cannot prove two independent
  router/PC reads because no `.a`/`.b` captures or paired readback hashes are present in this input.
- No overlay tar was supplied, so the 2026-12-14 live overlay cannot be compared against the older
  2026-12-12 snapshot.
- The DTS was an untested first draft when this was written; it boots on the i29 since 2026-12-20. The library
  consumer table is static `DT_NEEDED` evidence and does not include `dlopen()` edges.
- The calibration container layout and preinit extraction sequence are documented above. The
  2,048-byte payload's internal fields remain undecoded; that is not needed to preserve or extract
  the original calibration file.


## SquashFS Package Inventory

The stock rootfs has 216 package control records. Values below come from each record’s
`Package`, `Version` and `Source` fields; no executable or configuration content is included.

| Package | Version | Source |
|---|---|---|
| ap_common | 1 | `package/tenda_property/ap_common` |
| apmanage | 1 | `package/tenda_property/apmanage` |
| base-files | 204.2-v19.07.1_intel | `package/base-files` |
| busybox | 1.30.1-5 | `package/utils/busybox` |
| ca-bundle | 20190110-2 | `package/system/ca-certificates` |
| calc_file_crc | 1 | `package/tenda_property/calc_file_crc` |
| cm | 1 | `package/tenda_property/cm` |
| dwpal_6x-uci | 1.0.0.1 | `intel_source/feeds/ugw/wlan/feed_wlan_6x_uci/wlan_wave_feed/dwpal_6x-uci` |
| ebtables | 2018-06-27-48cff25d-1 | `package/network/utils/ebtables` |
| ethtool | 5.2-1 | `package/network/utils/ethtool` |
| fapi_qos | 2.0.1.33 | `intel_source/feeds/ugw/net/qos_service/fapi_qos` |
| firewall | 2019-11-22-8174814a-1 | `package/network/config/firewall` |
| flock | 2.34-1 | `package/utils/util-linux` |
| fstools | 2020-01-18-189b41b6-1 | `package/system/fstools` |
| fwtool | 2 | `package/system/fwtool` |
| getrandom | 2019-06-16-4df34a4d-3 | `package/system/ubox` |
| goahead | 5.1.1 | `package/tenda_property/goahead` |
| igmpproxy | 0.2.1-4 | `package/network/services/igmpproxy` |
| ip-bridge | 5.0.0-2.1 | `package/network/utils/iproute2` |
| ip-full | 5.0.0-2.1 | `package/network/utils/iproute2` |
| iptables | 1.8.3-1 | `package/network/utils/iptables` |
| iptables-mod-ipopt | 1.8.3-1 | `package/network/utils/iptables` |
| iw | 5.0.1-1 | `package/network/utils/iw` |
| iwlwav-hostap-uci | 2.8 | `intel_source/feeds/ugw/wlan/feed_wlan_6x_uci/wlan_wave_feed/iwlwav-hostap-uci` |
| iwlwav-iw | 4.14 | `intel_source/feeds/ugw/wlan/feed_wlan_6x_uci/wlan_wave_feed/iwlwav-iw` |
| iwlwav-tools | 6.1.0-1 | `intel_source/feeds/ugw/wlan/feed_wlan_6x_uci/wlan_wave_feed/iwlwav-tools` |
| jshn | 2020-01-20-43a103ff-1 | `package/libs/libubox` |
| jsonfilter | 2018-02-04-c7e938d6-1 | `package/utils/jsonfilter` |
| kernel | 4.9.206-1-036bf3c1a50df942c85cfa0af4cfa14e | `package/kernel/linux` |
| kmod-bonding | 4.9.206-1 | `package/kernel/linux` |
| kmod-br-netfilter | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-aead | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-authenc | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-cbc | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-cmac | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-crc32c | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-deflate | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-des | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-ecb | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-echainiv | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-hash | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-hmac | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-iv | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-manager | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-md5 | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-null | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-pcompress | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-rng | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-sha1 | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-sha256 | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-sha512 | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-wq | 4.9.206-1 | `package/kernel/linux` |
| kmod-crypto-xcbc | 4.9.206-1 | `package/kernel/linux` |
| kmod-directconnect-dp | 4.9.206+1.0.5-1 | `intel_source/feeds/ugw/net/directpath_dp/directconnect_dp` |
| kmod-directpath-dp | 4.9.206+1.0.0-1 | `intel_source/feeds/ugw/net/directpath_dp/directpath_dp` |
| kmod-ebtables | 4.9.206-1 | `package/kernel/linux` |
| kmod-ebtables-ipv4 | 4.9.206-1 | `package/kernel/linux` |
| kmod-eip97 | 4.9.206+1.4.10-1 | `intel_source/feeds/thirdparty/eip97` |
| kmod-fuse | 4.9.206-1 | `package/kernel/linux` |
| kmod-gpio-button-hotplug | 4.9.206-3 | `package/kernel/gpio-button-hotplug` |
| kmod-guest-isolate | 4.9.206-3 | `package/kernel/guest-isolate` |
| kmod-ifb | 4.9.206-1 | `package/kernel/linux` |
| kmod-ikconfig | 4.9.206-1 | `package/kernel/linux` |
| kmod-intel-ebtables | 4.9.206+2018-06-27-48cff25d-1 | `package/network/utils/ebtables` |
| kmod-intel-extmark | 4.9.206-1 | `package/kernel/linux` |
| kmod-intel-iptables | 4.9.206+1.8.3-1 | `package/network/utils/iptables` |
| kmod-intel-qos | 4.9.206+2.0.1.33-1 | `intel_source/feeds/ugw/net/qos_service/fapi_qos` |
| kmod-intel_eth_drv_xrx500 | 4.9.206-1 | `package/kernel/linux` |
| kmod-intel_eth_toe_drv_xrx500 | 4.9.206-1 | `package/kernel/linux` |
| kmod-intel_eth_xrx500_fw | 4.9.206-1 | `package/kernel/linux` |
| kmod-ipsec | 4.9.206-1 | `package/kernel/linux` |
| kmod-ipsec4 | 4.9.206-1 | `package/kernel/linux` |
| kmod-ipt-conntrack | 4.9.206-1 | `package/kernel/linux` |
| kmod-ipt-core | 4.9.206-1 | `package/kernel/linux` |
| kmod-ipt-ipopt | 4.9.206-1 | `package/kernel/linux` |
| kmod-ipt-nat | 4.9.206-1 | `package/kernel/linux` |
| kmod-iptunnel | 4.9.206-1 | `package/kernel/linux` |
| kmod-iptunnel4 | 4.9.206-1 | `package/kernel/linux` |
| kmod-iwlwav-driver-uci | 4.9.206+6.1.0-5ee0c7f0c08ae08b64b7044206bccb89e0c97208 | `intel_source/feeds/ugw/wlan/feed_wlan_6x_uci/wlan_wave_feed/iwlwav-driver-uci` |
| kmod-kmbase | 4.9.206-1 | `package/tenda_property/kmods/kmbase` |
| kmod-lib-crc-ccitt | 4.9.206-1 | `package/kernel/linux` |
| kmod-lib-crc16 | 4.9.206-1 | `package/kernel/linux` |
| kmod-lib-crc32c | 4.9.206-1 | `package/kernel/linux` |
| kmod-lib-textsearch | 4.9.206-1 | `package/kernel/linux` |
| kmod-lib-zlib-deflate | 4.9.206-1 | `package/kernel/linux` |
| kmod-lib-zlib-inflate | 4.9.206-1 | `package/kernel/linux` |
| kmod-litepath-hwacc | 4.9.206+1.0-1 | `intel_source/feeds/ugw/net/ppa/ppa-drv` |
| kmod-mac-violation-mirror | 4.9.206+1.0-1 | `intel_source/feeds/ugw/net/ppa/ppa-drv` |
| kmod-macvlan | 4.9.206-1 | `package/kernel/linux` |
| kmod-mii | 4.9.206-1 | `package/kernel/linux` |
| kmod-network_topology | 4.9.206-1 | `package/tenda_property/kmods/network_topology` |
| kmod-nf-conntrack | 4.9.206-1 | `package/kernel/linux` |
| kmod-nf-conntrack-netlink | 4.9.206-1 | `package/kernel/linux` |
| kmod-nf-conntrack6 | 4.9.206-1 | `package/kernel/linux` |
| kmod-nf-ipt | 4.9.206-1 | `package/kernel/linux` |
| kmod-nf-nat | 4.9.206-1 | `package/kernel/linux` |
| kmod-nf-reject | 4.9.206-1 | `package/kernel/linux` |
| kmod-nfnetlink | 4.9.206-1 | `package/kernel/linux` |
| kmod-nls-base | 4.9.206-1 | `package/kernel/linux` |
| kmod-nls-utf8 | 4.9.206-1 | `package/kernel/linux` |
| kmod-os_identify | 4.9.206-1 | `package/tenda_property/kmod-os_identify` |
| kmod-ppa-drv | 4.9.206+1.0-1 | `intel_source/feeds/ugw/net/ppa/ppa-drv` |
| kmod-ppa-drv-accel | 4.9.206+1.0-1 | `intel_source/feeds/ugw/net/ppa/ppa-drv` |
| kmod-ppa-drv-grx500 | 4.9.206+1.0-1 | `intel_source/feeds/ugw/net/ppa/ppa-drv` |
| kmod-ppa-drv-grx500-mpe | 4.9.206+1.0-1 | `intel_source/feeds/ugw/net/ppa/ppa-drv` |
| kmod-ppa-drv-mpe-ip97 | 4.9.206+1.0-1 | `intel_source/feeds/ugw/net/ppa/ppa-drv` |
| kmod-ppa-drv-stack-al | 4.9.206+1.0-1 | `intel_source/feeds/ugw/net/ppa/ppa-drv` |
| kmod-sched | 4.9.206-1 | `package/kernel/linux` |
| kmod-sched-core | 4.9.206-1 | `package/kernel/linux` |
| kmod-speed_test | 4.9.206-1 | `package/tenda_property/kmods/speedtest` |
| kmod-spi-intel_mips | 4.9.206-1 | `package/kernel/linux` |
| kmod-sse_driver | 4.9.206+2.0.4.8-1 | `intel_source/feeds/ugw/net/system_service/sse_driver` |
| kmod-udptunnel4 | 4.9.206-1 | `package/kernel/linux` |
| kmod-udptunnel6 | 4.9.206-1 | `package/kernel/linux` |
| kmod-veth | 4.9.206-1 | `package/kernel/linux` |
| kmod-vxlan | 4.9.206-1 | `package/kernel/linux` |
| led_ctl | 1 | `package/tenda_property/led_ctl` |
| libblobmsg-json | 2020-01-20-43a103ff-1 | `package/libs/libubox` |
| libbz2-1.0 | 1.0.8-1 | `package/utils/bzip2` |
| libc | 1.1.24-2 | `package/libs/toolchain` |
| libcap | 2.27-1 | `intel_source/feeds/packages/libs/libcap` |
| libcommon | 1 | `package/tenda_property/libcommon` |
| libcurl4 | 7.66.0-1 | `package/network/utils/curl` |
| libdbapi | 1 | `package/tenda_property/libs/libdb` |
| libedit | 20191025-3.1-1 | `intel_source/feeds/packages/libs/libedit` |
| libelf1 | 0.177-1 | `package/libs/elfutils` |
| libezxml | 0.8.6-2 | `intel_source/feeds/opensource/ezxml` |
| libfuse1 | 2.9.8-2 | `package/utils/fuse` |
| libgcc1 | 8.3.0-2 | `package/libs/toolchain` |
| libhelper | 3.3.0.1 | `intel_source/feeds/ugw/framework/helper/libhelper` |
| libip4tc2 | 1.8.3-1 | `package/network/utils/iptables` |
| libip6tc2 | 1.8.3-1 | `package/network/utils/iptables` |
| libjson-c2 | 0.12.1-3 | `package/libs/libjson-c` |
| libjson-script | 2020-01-20-43a103ff-1 | `package/libs/libubox` |
| libkmod-dial | 1 | `package/tenda_property/libs/libkmod-dial` |
| libmbedtls12 | 2.16.4-1 | `package/libs/mbedtls` |
| libmnl0 | 1.0.4-2 | `package/libs/libmnl` |
| libncurses6 | 6.1-5 | `package/libs/ncurses` |
| libnetfilter-conntrack3 | 2018-05-01-3ccae9f5-2 | `package/libs/libnetfilter-conntrack` |
| libnetfilter-cthelper0 | 1.0.0-2 | `package/libs/libnetfilter-cthelper` |
| libnetfilter-cttimeout1 | 1.0.0-2 | `package/libs/libnetfilter-cttimeout` |
| libnetfilter-queue1 | 2017-06-27-601abd1c-2 | `package/libs/libnetfilter-queue` |
| libnfnetlink0 | 1.0.1-3 | `package/libs/libnfnetlink` |
| libnl-core200 | 3.4.0-2 | `package/libs/libnl` |
| libnl-genl200 | 3.4.0-2 | `package/libs/libnl` |
| libnl-nf200 | 3.4.0-2 | `package/libs/libnl` |
| libnl-route200 | 3.4.0-2 | `package/libs/libnl` |
| libnl-tiny | 0.1-5 | `package/libs/libnl-tiny` |
| libnl200 | 3.4.0-2 | `package/libs/libnl` |
| libopenssl1.0.2t | 1.0.2t-1 | `package/libs/openssl` |
| libpcap1 | 1.9.1-1 | `package/libs/libpcap` |
| libpthread | 1.1.24-2 | `package/libs/toolchain` |
| libreadline8 | 8.0-1 | `package/libs/readline` |
| librt | 1.1.24-2 | `package/libs/toolchain` |
| libscapi | 3.6.1.0 | `intel_source/feeds/ugw/framework/libscapi` |
| libsqlite3-0 | 3300100-1 | `intel_source/feeds/packages/libs/sqlite3` |
| libstdcpp6 | 8.3.0-2 | `package/libs/toolchain` |
| libubox20191228 | 2020-01-20-43a103ff-1 | `package/libs/libubox` |
| libubus20191227 | 2019-12-27-041c9d1c-1 | `package/system/ubus` |
| libuci20130104 | 2019-09-01-415f9e48-3 | `package/system/uci` |
| libuclient20160123 | 2019-05-30-3b3e368d-1 | `package/libs/uclient` |
| libupgfapi | 1.0.0.7 | `intel_source/feeds/ugw/net/system_service/fapi_upgrade` |
| libuuid1 | 2.34-1 | `package/utils/util-linux` |
| libwlan_6x-uci | 1.0.4.49 | `intel_source/feeds/ugw/wlan/sl_wlan_6x_uci` |
| libxtables12 | 1.8.3-1 | `package/network/utils/iptables` |
| logd | 2019-06-16-4df34a4d-3 | `package/system/ubox` |
| ltq-gphy-fw-xrx5xx | 3.5-1 | `intel_source/feeds/ugw/net/gphy_firmware/ltq_fw_PHY_IP` |
| ltq-pm-util | 4.0.0-1 | `intel_source/feeds/ugw/utils/ugw_utils/pm_util` |
| ltq-wlan-wave_6x-uci | 06.01.00 | `intel_source/feeds/ugw/wlan/feed_wlan_6x_uci/wlan_wave_feed/lq-wave-300_6x-uci` |
| msgagent | 1 | `package/tenda_property/msgagent` |
| msgapi | 1 | `package/tenda_property/msgapi` |
| mtd | 24 | `package/system/mtd` |
| nand-utils | 2.1.1-1 | `package/utils/mtd-utils` |
| netifd | 2019-08-05-5e02f944-1 | `package/network/config/netifd` |
| ntdd | 1 | `package/tenda_property/ntdd` |
| openlldp | 1 | `package/tenda_property/openlldp-0.4alpha` |
| owrt-ppa-scripts | 1.0.0-1 | `intel_source/feeds/ugw/net/ppa/owrt-ppa-scripts` |
| owrt-sys-scripts | 1.0.0-1 | `intel_source/feeds/ugw/net/system_service/owrt-sys-scripts` |
| ppacmd | 1.0-1 | `intel_source/feeds/ugw/net/ppa/ppa-drv` |
| procd | 2020-01-24-31e4b2df-1 | `package/system/procd` |
| pupnp | 1 | `package/tenda_property/pupnp` |
| qos | 1 | `package/tenda_property/qos` |
| qoscli | 1.0.3.4 | `intel_source/feeds/ugw/net/qos_service/cli_qos` |
| resolveip | 2 | `package/network/utils/resolveip` |
| safeclibs | v10052013 | `intel_source/feeds/opensource/safec` |
| safeclibs3 | 03032018.0-g570fa5-3.3.0 | `intel_source/feeds/opensource/safec3` |
| secure_upgrade_utils | 2.2.0.1 | `intel_source/feeds/ugw/utils/ugw_utils/secure_upgrade_utils` |
| spdtst | 1 | `package/tenda_property/spdtst` |
| sqlite3-cli | 3300100-1 | `intel_source/feeds/packages/libs/sqlite3` |
| sse_fapi | 2.0.5.7 | `intel_source/feeds/ugw/net/system_service/sse_fapi` |
| steerd | 1 | `package/tenda_property/steerd` |
| switch_cli_ugw8 | 1.2.6-1 | `intel_source/feeds/ugw/net/switch_cli/switch_cli_ugw8` |
| swpal_6x-uci | 1.0.0.1-7ca7e0c3891799b6b3164582b846597a2b14bd1e | `intel_source/feeds/ugw/wlan/feed_wlan_6x_uci/wlan_wave_feed/swpal_6x-uci` |
| system_fapi | 1.1.8.60 | `intel_source/feeds/ugw/net/system_service/fapi_system` |
| system_service_cli | 1.1.8.56 | `intel_source/feeds/ugw/net/system_service/eth_sys_cli` |
| tc | 5.0.0-2.1 | `package/network/utils/iproute2` |
| tcpdump-mini | 4.9.3-1 | `package/network/utils/tcpdump` |
| td_client_ip | 1 | `package/tenda_property/td_client_ip` |
| tenda_ate | 12 | `package/tenda_property/tenda_ate` |
| terminfo | 6.1-5 | `package/libs/ncurses` |
| type_identify | 1 | `package/tenda_property/type_identify` |
| ubi-utils | 2.1.1-1 | `package/utils/mtd-utils` |
| ubox | 2019-06-16-4df34a4d-3 | `package/system/ubox` |
| ubus | 2019-12-27-041c9d1c-1 | `package/system/ubus` |
| ubusd | 2019-12-27-041c9d1c-1 | `package/system/ubus` |
| uci | 2019-09-01-415f9e48-3 | `package/system/uci` |
| uclibcxx | 0.2.5-3 | `package/libs/uclibc++` |
| uclient-fetch | 2019-05-30-3b3e368d-1 | `package/libs/uclient` |
| ucloud | 1 | `package/tenda_property/ucloud` |
| uhttpd_ap | 1 | `package/tenda_property/uhttpd_ap` |
| urandom-seed | 1.0-1 | `package/system/urandom-seed` |
| urngd | 2020-01-21-c7f7b6b6-1 | `package/system/urngd` |
| usign | 2019-08-06-5a52b379-1 | `package/system/usign` |
| uuidgen | 2.34-1 | `package/utils/util-linux` |
| wav_api_6x-uci | 1.0.0.1-ea30404a637f1929b18983b5a0802ab0aefd69f9 | `intel_source/feeds/ugw/wlan/feed_wlan_6x_uci/wlan_wave_feed/wav_api_6x-uci` |
| zlib | 1.2.11-3 | `package/libs/zlib` |

## Direct ELF Shared-Library Consumers

The static scan found 392 ELF files, 125 shared-library ELF files, 793 `DT_NEEDED` edges (358 from packages sourced under Tenda or Intel feeds).
This table reports direct ELF dependencies only; runtime `dlopen()` use is not inferred.

| SONAME | `/rom` library path | Direct consumers (package; source family) |
|---|---|---|
| `libapcommon.so` | `/usr/lib/libapcommon.so` | `/bin/apmng_svr` (apmanage; Tenda), `/bin/ate` (tenda_ate; Tenda), `/bin/ntdd` (ntdd; Tenda), `/bin/steerd` (steerd; Tenda), `/bin/td_client_ip` (td_client_ip; Tenda), `/bin/type_identify` (type_identify; Tenda), `/bin/uhttpd_ap` (uhttpd_ap; Tenda), `/usr/bin/led_ctl` (led_ctl; Tenda), `/usr/bin/mcurl` (spdtst; Tenda), `/usr/bin/qos` (qos; Tenda), `/usr/bin/ucloud_ctl` (ucloud; Tenda), `/usr/bin/wifi_check` (ucloud; Tenda), `/usr/sbin/httpd` (goahead; Tenda) |
| `libblobmsg_json.so` | `/lib/libblobmsg_json.so` | `/bin/ubus` (ubus; OpenWrt), `/opt/intel/usr/sbin/qosd` (fapi_qos; Intel), `/sbin/init` (procd; OpenWrt), `/sbin/logread` (logd; OpenWrt), `/sbin/netifd` (netifd; OpenWrt), `/sbin/procd` (procd; OpenWrt), `/sbin/ubusd` (ubusd; OpenWrt), `/usr/bin/jshn` (jshn; OpenWrt), `/usr/bin/led_ctl` (led_ctl; Tenda), `/usr/bin/qos` (qos; Tenda), `/usr/bin/ucloud_ctl` (ucloud; Tenda), `/usr/bin/wifi_check` (ucloud; Tenda) |
| `libbz2.so.1.0` | `/usr/lib/libbz2.so.1.0.8` | — (no direct `DT_NEEDED` edge found) |
| `libc.so` | `/lib/libc.so` | `/bin/apmng_svr` (apmanage; Tenda), `/bin/ate` (tenda_ate; Tenda), `/bin/busybox` (busybox; OpenWrt), `/bin/lldpneighbors` (openlldp; Tenda), `/bin/msgagent` (msgagent; Tenda), `/bin/msgd` (msgapi; Tenda), `/bin/ntdd` (ntdd; Tenda), `/bin/openlldp` (openlldp; Tenda), `/bin/publish` (msgapi; Tenda), `/bin/ssdpd` (pupnp; Tenda), `/bin/steerd` (steerd; Tenda), `/bin/subscribe` (msgapi; Tenda), `/bin/td_client_ip` (td_client_ip; Tenda), `/bin/type_identify` (type_identify; Tenda), `/bin/ubus` (ubus; OpenWrt), `/bin/uclient-fetch` (uclient-fetch; OpenWrt), `/bin/ucloud` (ucloud; Tenda), `/bin/uhttpd_ap` (uhttpd_ap; Tenda), `/lib/libblobmsg_json.so` (libblobmsg-json; OpenWrt), `/lib/libfstools.so` (fstools; OpenWrt), `/lib/libgcc_s.so.1` (libgcc1; OpenWrt), `/lib/libjson_script.so` (libjson-script; OpenWrt), `/lib/libsetlbf.so` (procd; OpenWrt), `/lib/libubi-utils-sh.so` (fstools; OpenWrt), `/lib/libubox.so` (libubox20191228; OpenWrt), `/lib/libubus.so` (libubus20191227; OpenWrt), `/lib/libuci.so` (libuci20130104; OpenWrt), `/lib/libvalidate.so` (ubox; OpenWrt), `/opt/intel/bin/BClSockServer` (iwlwav-tools; Intel), `/opt/intel/bin/drvhlpr` (iwlwav-tools; Intel), `/opt/intel/bin/dump_handler` (iwlwav-tools; Intel), `/opt/intel/bin/dutserver` (iwlwav-tools; Intel), `/opt/intel/bin/logserver` (iwlwav-tools; Intel), `/opt/intel/bin/mtlk_cli` (iwlwav-tools; Intel), `/opt/intel/bin/mtlk_cli_dbg_server` (iwlwav-tools; Intel), `/opt/intel/bin/pm_util` (ltq-pm-util; Intel), `/opt/intel/usr/lib/libethfapi.so` (system_fapi; Intel), `/opt/intel/usr/lib/libhelper.so` (libhelper; Intel), `/opt/intel/usr/lib/libsecurefapi.so` (sse_fapi; Intel), `/opt/intel/usr/lib/libspal.so` (swpal_6x-uci; Intel), `/opt/intel/usr/lib/libsysfapi.so` (system_fapi; Intel), `/opt/intel/usr/lib/libupgfapi.so` (libupgfapi; Intel), `/opt/intel/usr/lib/qosal/libcpu_n.so` (fapi_qos; Intel), `/opt/intel/usr/lib/qosal/libppa.so` (fapi_qos; Intel), `/opt/intel/usr/lib/qosal/libqosfapi.so` (fapi_qos; Intel), `/opt/intel/usr/lib/qosal/libqosipc.so` (fapi_qos; Intel), `/opt/intel/usr/lib/qosal/libsysapi.so` (fapi_qos; Intel), `/opt/intel/usr/lib/qosal/libutils.so` (fapi_qos; Intel), `/opt/intel/usr/sbin/qos_cli` (qoscli; Intel), `/opt/intel/usr/sbin/qosd` (fapi_qos; Intel), `/opt/intel/usr/sbin/secupg` (secure_upgrade_utils; Intel), `/opt/intel/usr/sbin/sys_cli` (system_service_cli; Intel), `/sbin/askfirst` (procd; OpenWrt), `/sbin/fw3` (firewall; OpenWrt), `/sbin/init` (procd; OpenWrt), `/sbin/jffs2reset` (fstools; OpenWrt), `/sbin/kmodloader` (ubox; OpenWrt), `/sbin/logd` (logd; OpenWrt), `/sbin/logread` (logd; OpenWrt), `/sbin/mount_root` (fstools; OpenWrt), `/sbin/mtd` (mtd; OpenWrt), `/sbin/netifd` (netifd; OpenWrt), `/sbin/procd` (procd; OpenWrt), `/sbin/ubusd` (ubusd; OpenWrt), `/sbin/uci` (uci; OpenWrt), `/sbin/udevtrigger` (procd; OpenWrt), `/sbin/upgraded` (procd; OpenWrt), `/sbin/urngd` (urngd; OpenWrt), `/sbin/validate_data` (ubox; OpenWrt), `/usr/bin/fwtool` (fwtool; OpenWrt), `/usr/bin/getrandom` (getrandom; OpenWrt), `/usr/bin/jshn` (jshn; OpenWrt), `/usr/bin/jsonfilter` (jsonfilter; OpenWrt), `/usr/bin/led_ctl` (led_ctl; Tenda), `/usr/bin/mcurl` (spdtst; Tenda), `/usr/bin/qos` (qos; Tenda), `/usr/bin/resolveip` (resolveip; OpenWrt), `/usr/bin/spdtst` (spdtst; Tenda), `/usr/bin/sqlite3` (sqlite3-cli; Intel), `/usr/bin/switch_cli` (switch_cli_ugw8; Intel), `/usr/bin/ucloud_ctl` (ucloud; Tenda), `/usr/bin/usign` (usign; OpenWrt), `/usr/bin/util-linux-flock` (flock; OpenWrt), `/usr/bin/uuidgen` (uuidgen; OpenWrt), `/usr/bin/wifi_check` (ucloud; Tenda), `/usr/lib/ebtables/libebt_802_3.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_among.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_arp.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_arpreply.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_extmark.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_extmark_m.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_ip.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_ip6.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_limit.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_log.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_mark.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_mark_m.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_nat.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_nflog.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_pkttype.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_redirect.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_standard.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_stp.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_string.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_ulog.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_vlan.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebtable_broute.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebtable_filter.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebtable_nat.so` (ebtables; OpenWrt), `/usr/lib/iptables/libip6t_HL.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libip6t_hl.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libipt_ECN.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libipt_TTL.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libipt_ttl.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_CLASSIFY.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_DSCP.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_EXTMARK.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_TOS.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_dscp.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_ecn.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_extmark.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_length.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_statistic.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_tcpmss.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_tos.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/libapcommon.so` (ap_common; Tenda), `/usr/lib/libbz2.so.1.0.8` (libbz2-1.0; OpenWrt), `/usr/lib/libcap.so.2.27` (libcap; Intel), `/usr/lib/libcloud.so` (ucloud; Tenda), `/usr/lib/libcm.so` (cm; Tenda), `/usr/lib/libcommon.so` (libcommon; Tenda), `/usr/lib/libcrypto.so.1.0.0` (libopenssl1.0.2t; OpenWrt), `/usr/lib/libcurl.so.4.6.0` (libcurl4; OpenWrt), `/usr/lib/libdbapi.so` (libdbapi; Tenda), `/usr/lib/libdwpal.so` (dwpal_6x-uci; Intel), `/usr/lib/libebtc.so` (ebtables; OpenWrt), `/usr/lib/libedit.so.0.0.61` (libedit; Intel), `/usr/lib/libelf-0.177.so` (libelf1; OpenWrt), `/usr/lib/libezxml.so` (libezxml; Intel), `/usr/lib/libformw.so.6.1` (libncurses6; OpenWrt), `/usr/lib/libfuse.so.2.9.8` (libfuse1; OpenWrt), `/usr/lib/libhistory.so.8.0` (libreadline8; OpenWrt), `/usr/lib/libip4tc.so.2.0.0` (libip4tc2; OpenWrt), `/usr/lib/libip6tc.so.2.0.0` (libip6tc2; OpenWrt), `/usr/lib/libiptext.so` (libxtables12; OpenWrt), `/usr/lib/libiptext4.so` (libip4tc2; OpenWrt), `/usr/lib/libiptext6.so` (libip6tc2; OpenWrt), `/usr/lib/libixml.so.11` (pupnp; Tenda), `/usr/lib/libjson-c.so.2.0.2` (libjson-c2; OpenWrt), `/usr/lib/libkmod-dial.so` (libkmod-dial; Tenda), `/usr/lib/libmbedcrypto.so.2.16.3` (libmbedtls12; OpenWrt), `/usr/lib/libmbedtls.so.2.16.3` (libmbedtls12; OpenWrt), `/usr/lib/libmbedx509.so.2.16.3` (libmbedtls12; OpenWrt), `/usr/lib/libmenuw.so.6.1` (libncurses6; OpenWrt), `/usr/lib/libmnl.so.0.2.0` (libmnl0; OpenWrt), `/usr/lib/libmsgapi.so` (msgapi; Tenda), `/usr/lib/libncursesw.so.6.1` (libncurses6; OpenWrt), `/usr/lib/libnetfilter_conntrack.so.3.7.0` (libnetfilter-conntrack3; OpenWrt), `/usr/lib/libnetfilter_cthelper.so.0.0.0` (libnetfilter-cthelper0; OpenWrt), `/usr/lib/libnetfilter_cttimeout.so.1.0.0` (libnetfilter-cttimeout1; OpenWrt), `/usr/lib/libnetfilter_queue.so.1.4.0` (libnetfilter-queue1; OpenWrt), `/usr/lib/libnfnetlink.so.0.2.0` (libnfnetlink0; OpenWrt), `/usr/lib/libnl-3.so.200.26.0` (libnl-core200; OpenWrt), `/usr/lib/libnl-genl-3.so.200.26.0` (libnl-genl200; OpenWrt), `/usr/lib/libnl-nf-3.so.200.26.0` (libnl-nf200; OpenWrt), `/usr/lib/libnl-route-3.so.200.26.0` (libnl-route200; OpenWrt), `/usr/lib/libnl-tiny.so` (libnl-tiny; OpenWrt), `/usr/lib/libpanelw.so.6.1` (libncurses6; OpenWrt), `/usr/lib/libpcap.so.1` (libpcap1; OpenWrt), `/usr/lib/libreadline.so.8.0` (libreadline8; OpenWrt), `/usr/lib/libsafec-1.0.so.1.0.0` (safeclibs; Intel), `/usr/lib/libsafec-3.3.so.3.0.3` (safeclibs3; Intel), `/usr/lib/libscapi.so` (libscapi; Intel), `/usr/lib/libspdtst.so` (spdtst; Tenda), `/usr/lib/libsqlite3.so.0.8.6` (libsqlite3-0; Intel), `/usr/lib/libssl.so.1.0.0` (libopenssl1.0.2t; OpenWrt), `/usr/lib/libstdc++.so.6.0.25` (libstdcpp6; OpenWrt), `/usr/lib/libuClibc++-0.2.5.so` (uclibcxx; OpenWrt), `/usr/lib/libucapi.so` (ucloud; Tenda), `/usr/lib/libuclient.so` (libuclient20160123; OpenWrt), `/usr/lib/libulockmgr.so.1.0.1` (libfuse1; OpenWrt), `/usr/lib/libupnp.so.16` (pupnp; Tenda), `/usr/lib/libuuid.so.1.3.0` (libuuid1; OpenWrt), `/usr/lib/libxtables.so.12.2.0` (libxtables12; OpenWrt), `/usr/lib/libz.so.1.2.11` (zlib; OpenWrt), `/usr/lib/tc/m_xt.so` (tc; OpenWrt), `/usr/libexec/ip-full` (ip-full; OpenWrt), `/usr/sbin/band_steering` (wav_api_6x-uci; Intel), `/usr/sbin/bridge` (ip-bridge; OpenWrt), `/usr/sbin/calc_file_crc` (calc_file_crc; Tenda), `/usr/sbin/dwpal_cli` (dwpal_6x-uci; Intel), `/usr/sbin/ebtables` (ebtables; OpenWrt), `/usr/sbin/ethtool` (ethtool; OpenWrt), `/usr/sbin/flash_erase` (nand-utils; OpenWrt), `/usr/sbin/hostapd` (iwlwav-hostap-uci; Intel), `/usr/sbin/hostapd_cli` (iwlwav-hostap-uci; Intel), `/usr/sbin/httpd` (goahead; Tenda), `/usr/sbin/igmpproxy` (igmpproxy; OpenWrt), `/usr/sbin/iw` (iwlwav-iw; Intel), `/usr/sbin/mem` (libscapi; Intel), `/usr/sbin/mtdinfo` (nand-utils; OpenWrt), `/usr/sbin/nanddump` (nand-utils; OpenWrt), `/usr/sbin/nandtest` (nand-utils; OpenWrt), `/usr/sbin/nandwrite` (nand-utils; OpenWrt), `/usr/sbin/ppacmd` (ppacmd; Intel), `/usr/sbin/read_img` (secure_upgrade_utils; Intel), `/usr/sbin/scapiutil` (libscapi; Intel), `/usr/sbin/tc` (tc; OpenWrt), `/usr/sbin/tcpdump` (tcpdump-mini; OpenWrt), `/usr/sbin/ubiattach` (ubi-utils; OpenWrt), `/usr/sbin/ubiblock` (ubi-utils; OpenWrt), `/usr/sbin/ubicrc32` (ubi-utils; OpenWrt), `/usr/sbin/ubidetach` (ubi-utils; OpenWrt), `/usr/sbin/ubiformat` (ubi-utils; OpenWrt), `/usr/sbin/ubimkvol` (ubi-utils; OpenWrt), `/usr/sbin/ubinfo` (ubi-utils; OpenWrt), `/usr/sbin/ubinize` (ubi-utils; OpenWrt), `/usr/sbin/ubirename` (ubi-utils; OpenWrt), `/usr/sbin/ubirmvol` (ubi-utils; OpenWrt), `/usr/sbin/ubirsvol` (ubi-utils; OpenWrt), `/usr/sbin/ubiupdatevol` (ubi-utils; OpenWrt), `/usr/sbin/uboot_env` (secure_upgrade_utils; Intel), `/usr/sbin/upgrade` (secure_upgrade_utils; Intel), `/usr/sbin/xtables-legacy-multi` (iptables; OpenWrt) |
| `libc.so.0` | `/usr/lib/libc.so.0` | — (no direct `DT_NEEDED` edge found) |
| `libcap.so.2` | `/usr/lib/libcap.so.2.27` | — (no direct `DT_NEEDED` edge found) |
| `libcloud.so` | `/usr/lib/libcloud.so` | `/bin/ucloud` (ucloud; Tenda) |
| `libcm.so` | `/usr/lib/libcm.so` | `/bin/msgd` (msgapi; Tenda), `/bin/publish` (msgapi; Tenda), `/bin/steerd` (steerd; Tenda), `/bin/subscribe` (msgapi; Tenda), `/bin/type_identify` (type_identify; Tenda), `/usr/bin/mcurl` (spdtst; Tenda), `/usr/lib/libmsgapi.so` (msgapi; Tenda), `/usr/sbin/httpd` (goahead; Tenda) |
| `libcommon.so` | `/usr/lib/libcommon.so` | `/bin/apmng_svr` (apmanage; Tenda), `/bin/msgd` (msgapi; Tenda), `/bin/ntdd` (ntdd; Tenda), `/bin/publish` (msgapi; Tenda), `/bin/steerd` (steerd; Tenda), `/bin/subscribe` (msgapi; Tenda), `/bin/type_identify` (type_identify; Tenda), `/usr/bin/led_ctl` (led_ctl; Tenda), `/usr/bin/mcurl` (spdtst; Tenda), `/usr/bin/qos` (qos; Tenda), `/usr/bin/spdtst` (spdtst; Tenda), `/usr/bin/ucloud_ctl` (ucloud; Tenda), `/usr/bin/wifi_check` (ucloud; Tenda), `/usr/lib/libapcommon.so` (ap_common; Tenda), `/usr/lib/libkmod-dial.so` (libkmod-dial; Tenda), `/usr/lib/libmsgapi.so` (msgapi; Tenda), `/usr/lib/libspdtst.so` (spdtst; Tenda), `/usr/sbin/httpd` (goahead; Tenda) |
| `libcpu_n.so` | `/opt/intel/usr/lib/qosal/libcpu_n.so` | `/opt/intel/usr/sbin/qosd` (fapi_qos; Intel) |
| `libcrypto.so.1.0.0` | `/usr/lib/libcrypto.so.1.0.0` | `/usr/bin/mcurl` (spdtst; Tenda), `/usr/lib/libssl.so.1.0.0` (libopenssl1.0.2t; OpenWrt), `/usr/sbin/hostapd` (iwlwav-hostap-uci; Intel) |
| `libcurl.so.4` | `/usr/lib/libcurl.so.4.6.0` | `/usr/bin/mcurl` (spdtst; Tenda) |
| `libdbapi.so` | `/usr/lib/libdbapi.so` | `/bin/ntdd` (ntdd; Tenda), `/bin/type_identify` (type_identify; Tenda), `/usr/bin/ucloud_ctl` (ucloud; Tenda) |
| `libdwpal.so` | `/usr/lib/libdwpal.so` | `/bin/apmng_svr` (apmanage; Tenda), `/bin/steerd` (steerd; Tenda), `/usr/lib/libapcommon.so` (ap_common; Tenda), `/usr/sbin/band_steering` (wav_api_6x-uci; Intel), `/usr/sbin/dwpal_cli` (dwpal_6x-uci; Intel) |
| `libebt_802_3.so` | `/usr/lib/ebtables/libebt_802_3.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_among.so` | `/usr/lib/ebtables/libebt_among.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_arp.so` | `/usr/lib/ebtables/libebt_arp.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_arpreply.so` | `/usr/lib/ebtables/libebt_arpreply.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_extmark.so` | `/usr/lib/ebtables/libebt_extmark.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_extmark_m.so` | `/usr/lib/ebtables/libebt_extmark_m.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_ip.so` | `/usr/lib/ebtables/libebt_ip.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_ip6.so` | `/usr/lib/ebtables/libebt_ip6.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_limit.so` | `/usr/lib/ebtables/libebt_limit.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_log.so` | `/usr/lib/ebtables/libebt_log.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_mark.so` | `/usr/lib/ebtables/libebt_mark.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_mark_m.so` | `/usr/lib/ebtables/libebt_mark_m.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_nat.so` | `/usr/lib/ebtables/libebt_nat.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_nflog.so` | `/usr/lib/ebtables/libebt_nflog.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_pkttype.so` | `/usr/lib/ebtables/libebt_pkttype.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_redirect.so` | `/usr/lib/ebtables/libebt_redirect.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_standard.so` | `/usr/lib/ebtables/libebt_standard.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_stp.so` | `/usr/lib/ebtables/libebt_stp.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_string.so` | `/usr/lib/ebtables/libebt_string.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_ulog.so` | `/usr/lib/ebtables/libebt_ulog.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebt_vlan.so` | `/usr/lib/ebtables/libebt_vlan.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebtable_broute.so` | `/usr/lib/ebtables/libebtable_broute.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebtable_filter.so` | `/usr/lib/ebtables/libebtable_filter.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebtable_nat.so` | `/usr/lib/ebtables/libebtable_nat.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libebtc.so` | `/usr/lib/libebtc.so` | `/usr/sbin/ebtables` (ebtables; OpenWrt) |
| `libedit.so.0` | `/usr/lib/libedit.so.0.0.61` | `/usr/bin/sqlite3` (sqlite3-cli; Intel) |
| `libelf.so.1` | `/usr/lib/libelf-0.177.so` | `/usr/libexec/ip-full` (ip-full; OpenWrt), `/usr/sbin/bridge` (ip-bridge; OpenWrt), `/usr/sbin/tc` (tc; OpenWrt) |
| `libethfapi.so` | `/opt/intel/usr/lib/libethfapi.so` | `/opt/intel/usr/sbin/sys_cli` (system_service_cli; Intel) |
| `libezxml.so` | `/usr/lib/libezxml.so` | `/opt/intel/usr/sbin/qosd` (fapi_qos; Intel) |
| `libformw.so.6` | `/usr/lib/libformw.so.6.1` | — (no direct `DT_NEEDED` edge found) |
| `libfstools.so` | `/lib/libfstools.so` | `/sbin/jffs2reset` (fstools; OpenWrt), `/sbin/mount_root` (fstools; OpenWrt) |
| `libfuse.so.2` | `/usr/lib/libfuse.so.2.9.8` | — (no direct `DT_NEEDED` edge found) |
| `libgcc_s.so.1` | `/lib/libgcc_s.so.1` | `/bin/apmng_svr` (apmanage; Tenda), `/bin/ate` (tenda_ate; Tenda), `/bin/busybox` (busybox; OpenWrt), `/bin/lldpneighbors` (openlldp; Tenda), `/bin/msgagent` (msgagent; Tenda), `/bin/msgd` (msgapi; Tenda), `/bin/ntdd` (ntdd; Tenda), `/bin/openlldp` (openlldp; Tenda), `/bin/publish` (msgapi; Tenda), `/bin/ssdpd` (pupnp; Tenda), `/bin/steerd` (steerd; Tenda), `/bin/subscribe` (msgapi; Tenda), `/bin/td_client_ip` (td_client_ip; Tenda), `/bin/type_identify` (type_identify; Tenda), `/bin/ubus` (ubus; OpenWrt), `/bin/uclient-fetch` (uclient-fetch; OpenWrt), `/bin/ucloud` (ucloud; Tenda), `/bin/uhttpd_ap` (uhttpd_ap; Tenda), `/lib/libblobmsg_json.so` (libblobmsg-json; OpenWrt), `/lib/libfstools.so` (fstools; OpenWrt), `/lib/libjson_script.so` (libjson-script; OpenWrt), `/lib/libsetlbf.so` (procd; OpenWrt), `/lib/libubi-utils-sh.so` (fstools; OpenWrt), `/lib/libubox.so` (libubox20191228; OpenWrt), `/lib/libubus.so` (libubus20191227; OpenWrt), `/lib/libuci.so` (libuci20130104; OpenWrt), `/lib/libvalidate.so` (ubox; OpenWrt), `/opt/intel/bin/BClSockServer` (iwlwav-tools; Intel), `/opt/intel/bin/drvhlpr` (iwlwav-tools; Intel), `/opt/intel/bin/dump_handler` (iwlwav-tools; Intel), `/opt/intel/bin/dutserver` (iwlwav-tools; Intel), `/opt/intel/bin/logserver` (iwlwav-tools; Intel), `/opt/intel/bin/mtlk_cli` (iwlwav-tools; Intel), `/opt/intel/bin/mtlk_cli_dbg_server` (iwlwav-tools; Intel), `/opt/intel/bin/pm_util` (ltq-pm-util; Intel), `/opt/intel/usr/lib/libethfapi.so` (system_fapi; Intel), `/opt/intel/usr/lib/libhelper.so` (libhelper; Intel), `/opt/intel/usr/lib/libsecurefapi.so` (sse_fapi; Intel), `/opt/intel/usr/lib/libspal.so` (swpal_6x-uci; Intel), `/opt/intel/usr/lib/libsysfapi.so` (system_fapi; Intel), `/opt/intel/usr/lib/libupgfapi.so` (libupgfapi; Intel), `/opt/intel/usr/lib/qosal/libcpu_n.so` (fapi_qos; Intel), `/opt/intel/usr/lib/qosal/libppa.so` (fapi_qos; Intel), `/opt/intel/usr/lib/qosal/libqosfapi.so` (fapi_qos; Intel), `/opt/intel/usr/lib/qosal/libqosipc.so` (fapi_qos; Intel), `/opt/intel/usr/lib/qosal/libsysapi.so` (fapi_qos; Intel), `/opt/intel/usr/lib/qosal/libutils.so` (fapi_qos; Intel), `/opt/intel/usr/sbin/qos_cli` (qoscli; Intel), `/opt/intel/usr/sbin/qosd` (fapi_qos; Intel), `/opt/intel/usr/sbin/secupg` (secure_upgrade_utils; Intel), `/opt/intel/usr/sbin/sys_cli` (system_service_cli; Intel), `/sbin/askfirst` (procd; OpenWrt), `/sbin/fw3` (firewall; OpenWrt), `/sbin/init` (procd; OpenWrt), `/sbin/jffs2reset` (fstools; OpenWrt), `/sbin/kmodloader` (ubox; OpenWrt), `/sbin/logd` (logd; OpenWrt), `/sbin/logread` (logd; OpenWrt), `/sbin/mount_root` (fstools; OpenWrt), `/sbin/mtd` (mtd; OpenWrt), `/sbin/netifd` (netifd; OpenWrt), `/sbin/procd` (procd; OpenWrt), `/sbin/ubusd` (ubusd; OpenWrt), `/sbin/uci` (uci; OpenWrt), `/sbin/udevtrigger` (procd; OpenWrt), `/sbin/upgraded` (procd; OpenWrt), `/sbin/urngd` (urngd; OpenWrt), `/sbin/validate_data` (ubox; OpenWrt), `/usr/bin/fwtool` (fwtool; OpenWrt), `/usr/bin/getrandom` (getrandom; OpenWrt), `/usr/bin/jshn` (jshn; OpenWrt), `/usr/bin/jsonfilter` (jsonfilter; OpenWrt), `/usr/bin/led_ctl` (led_ctl; Tenda), `/usr/bin/mcurl` (spdtst; Tenda), `/usr/bin/qos` (qos; Tenda), `/usr/bin/resolveip` (resolveip; OpenWrt), `/usr/bin/spdtst` (spdtst; Tenda), `/usr/bin/sqlite3` (sqlite3-cli; Intel), `/usr/bin/switch_cli` (switch_cli_ugw8; Intel), `/usr/bin/ucloud_ctl` (ucloud; Tenda), `/usr/bin/usign` (usign; OpenWrt), `/usr/bin/util-linux-flock` (flock; OpenWrt), `/usr/bin/uuidgen` (uuidgen; OpenWrt), `/usr/bin/wifi_check` (ucloud; Tenda), `/usr/lib/ebtables/libebt_802_3.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_among.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_arp.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_arpreply.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_extmark.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_extmark_m.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_ip.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_ip6.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_limit.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_log.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_mark.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_mark_m.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_nat.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_nflog.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_pkttype.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_redirect.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_standard.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_stp.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_string.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_ulog.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebt_vlan.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebtable_broute.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebtable_filter.so` (ebtables; OpenWrt), `/usr/lib/ebtables/libebtable_nat.so` (ebtables; OpenWrt), `/usr/lib/iptables/libip6t_HL.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libip6t_hl.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libipt_ECN.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libipt_TTL.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libipt_ttl.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_CLASSIFY.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_DSCP.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_EXTMARK.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_TOS.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_dscp.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_ecn.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_extmark.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_length.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_statistic.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_tcpmss.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_tos.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/libapcommon.so` (ap_common; Tenda), `/usr/lib/libbz2.so.1.0.8` (libbz2-1.0; OpenWrt), `/usr/lib/libcap.so.2.27` (libcap; Intel), `/usr/lib/libcloud.so` (ucloud; Tenda), `/usr/lib/libcm.so` (cm; Tenda), `/usr/lib/libcommon.so` (libcommon; Tenda), `/usr/lib/libcrypto.so.1.0.0` (libopenssl1.0.2t; OpenWrt), `/usr/lib/libcurl.so.4.6.0` (libcurl4; OpenWrt), `/usr/lib/libdbapi.so` (libdbapi; Tenda), `/usr/lib/libdwpal.so` (dwpal_6x-uci; Intel), `/usr/lib/libebtc.so` (ebtables; OpenWrt), `/usr/lib/libedit.so.0.0.61` (libedit; Intel), `/usr/lib/libelf-0.177.so` (libelf1; OpenWrt), `/usr/lib/libezxml.so` (libezxml; Intel), `/usr/lib/libformw.so.6.1` (libncurses6; OpenWrt), `/usr/lib/libfuse.so.2.9.8` (libfuse1; OpenWrt), `/usr/lib/libhistory.so.8.0` (libreadline8; OpenWrt), `/usr/lib/libip4tc.so.2.0.0` (libip4tc2; OpenWrt), `/usr/lib/libip6tc.so.2.0.0` (libip6tc2; OpenWrt), `/usr/lib/libiptext.so` (libxtables12; OpenWrt), `/usr/lib/libiptext4.so` (libip4tc2; OpenWrt), `/usr/lib/libiptext6.so` (libip6tc2; OpenWrt), `/usr/lib/libixml.so.11` (pupnp; Tenda), `/usr/lib/libjson-c.so.2.0.2` (libjson-c2; OpenWrt), `/usr/lib/libkmod-dial.so` (libkmod-dial; Tenda), `/usr/lib/libmbedcrypto.so.2.16.3` (libmbedtls12; OpenWrt), `/usr/lib/libmbedtls.so.2.16.3` (libmbedtls12; OpenWrt), `/usr/lib/libmbedx509.so.2.16.3` (libmbedtls12; OpenWrt), `/usr/lib/libmenuw.so.6.1` (libncurses6; OpenWrt), `/usr/lib/libmnl.so.0.2.0` (libmnl0; OpenWrt), `/usr/lib/libmsgapi.so` (msgapi; Tenda), `/usr/lib/libncursesw.so.6.1` (libncurses6; OpenWrt), `/usr/lib/libnetfilter_conntrack.so.3.7.0` (libnetfilter-conntrack3; OpenWrt), `/usr/lib/libnetfilter_cthelper.so.0.0.0` (libnetfilter-cthelper0; OpenWrt), `/usr/lib/libnetfilter_cttimeout.so.1.0.0` (libnetfilter-cttimeout1; OpenWrt), `/usr/lib/libnetfilter_queue.so.1.4.0` (libnetfilter-queue1; OpenWrt), `/usr/lib/libnfnetlink.so.0.2.0` (libnfnetlink0; OpenWrt), `/usr/lib/libnl-3.so.200.26.0` (libnl-core200; OpenWrt), `/usr/lib/libnl-genl-3.so.200.26.0` (libnl-genl200; OpenWrt), `/usr/lib/libnl-nf-3.so.200.26.0` (libnl-nf200; OpenWrt), `/usr/lib/libnl-route-3.so.200.26.0` (libnl-route200; OpenWrt), `/usr/lib/libnl-tiny.so` (libnl-tiny; OpenWrt), `/usr/lib/libpanelw.so.6.1` (libncurses6; OpenWrt), `/usr/lib/libpcap.so.1` (libpcap1; OpenWrt), `/usr/lib/libreadline.so.8.0` (libreadline8; OpenWrt), `/usr/lib/libsafec-1.0.so.1.0.0` (safeclibs; Intel), `/usr/lib/libsafec-3.3.so.3.0.3` (safeclibs3; Intel), `/usr/lib/libscapi.so` (libscapi; Intel), `/usr/lib/libspdtst.so` (spdtst; Tenda), `/usr/lib/libsqlite3.so.0.8.6` (libsqlite3-0; Intel), `/usr/lib/libssl.so.1.0.0` (libopenssl1.0.2t; OpenWrt), `/usr/lib/libstdc++.so.6.0.25` (libstdcpp6; OpenWrt), `/usr/lib/libuClibc++-0.2.5.so` (uclibcxx; OpenWrt), `/usr/lib/libucapi.so` (ucloud; Tenda), `/usr/lib/libuclient.so` (libuclient20160123; OpenWrt), `/usr/lib/libulockmgr.so.1.0.1` (libfuse1; OpenWrt), `/usr/lib/libupnp.so.16` (pupnp; Tenda), `/usr/lib/libuuid.so.1.3.0` (libuuid1; OpenWrt), `/usr/lib/libxtables.so.12.2.0` (libxtables12; OpenWrt), `/usr/lib/libz.so.1.2.11` (zlib; OpenWrt), `/usr/lib/tc/m_xt.so` (tc; OpenWrt), `/usr/libexec/ip-full` (ip-full; OpenWrt), `/usr/sbin/band_steering` (wav_api_6x-uci; Intel), `/usr/sbin/bridge` (ip-bridge; OpenWrt), `/usr/sbin/calc_file_crc` (calc_file_crc; Tenda), `/usr/sbin/dwpal_cli` (dwpal_6x-uci; Intel), `/usr/sbin/ebtables` (ebtables; OpenWrt), `/usr/sbin/ethtool` (ethtool; OpenWrt), `/usr/sbin/flash_erase` (nand-utils; OpenWrt), `/usr/sbin/hostapd` (iwlwav-hostap-uci; Intel), `/usr/sbin/hostapd_cli` (iwlwav-hostap-uci; Intel), `/usr/sbin/httpd` (goahead; Tenda), `/usr/sbin/igmpproxy` (igmpproxy; OpenWrt), `/usr/sbin/iw` (iwlwav-iw; Intel), `/usr/sbin/mem` (libscapi; Intel), `/usr/sbin/mtdinfo` (nand-utils; OpenWrt), `/usr/sbin/nanddump` (nand-utils; OpenWrt), `/usr/sbin/nandtest` (nand-utils; OpenWrt), `/usr/sbin/nandwrite` (nand-utils; OpenWrt), `/usr/sbin/ppacmd` (ppacmd; Intel), `/usr/sbin/read_img` (secure_upgrade_utils; Intel), `/usr/sbin/scapiutil` (libscapi; Intel), `/usr/sbin/tc` (tc; OpenWrt), `/usr/sbin/tcpdump` (tcpdump-mini; OpenWrt), `/usr/sbin/ubiattach` (ubi-utils; OpenWrt), `/usr/sbin/ubiblock` (ubi-utils; OpenWrt), `/usr/sbin/ubicrc32` (ubi-utils; OpenWrt), `/usr/sbin/ubidetach` (ubi-utils; OpenWrt), `/usr/sbin/ubiformat` (ubi-utils; OpenWrt), `/usr/sbin/ubimkvol` (ubi-utils; OpenWrt), `/usr/sbin/ubinfo` (ubi-utils; OpenWrt), `/usr/sbin/ubinize` (ubi-utils; OpenWrt), `/usr/sbin/ubirename` (ubi-utils; OpenWrt), `/usr/sbin/ubirmvol` (ubi-utils; OpenWrt), `/usr/sbin/ubirsvol` (ubi-utils; OpenWrt), `/usr/sbin/ubiupdatevol` (ubi-utils; OpenWrt), `/usr/sbin/uboot_env` (secure_upgrade_utils; Intel), `/usr/sbin/upgrade` (secure_upgrade_utils; Intel), `/usr/sbin/xtables-legacy-multi` (iptables; OpenWrt) |
| `libhelper.so` | `/opt/intel/usr/lib/libhelper.so` | `/opt/intel/usr/lib/libsysfapi.so` (system_fapi; Intel), `/opt/intel/usr/lib/qosal/libqosfapi.so` (fapi_qos; Intel), `/opt/intel/usr/sbin/qos_cli` (qoscli; Intel), `/opt/intel/usr/sbin/qosd` (fapi_qos; Intel) |
| `libhistory.so.8` | `/usr/lib/libhistory.so.8.0` | — (no direct `DT_NEEDED` edge found) |
| `libip4tc.so.2` | `/usr/lib/libip4tc.so.2.0.0` | `/sbin/fw3` (firewall; OpenWrt), `/usr/sbin/xtables-legacy-multi` (iptables; OpenWrt) |
| `libip6t_HL.so` | `/usr/lib/iptables/libip6t_HL.so` | — (no direct `DT_NEEDED` edge found) |
| `libip6t_hl.so` | `/usr/lib/iptables/libip6t_hl.so` | — (no direct `DT_NEEDED` edge found) |
| `libip6tc.so.2` | `/usr/lib/libip6tc.so.2.0.0` | `/sbin/fw3` (firewall; OpenWrt), `/usr/sbin/xtables-legacy-multi` (iptables; OpenWrt) |
| `libipt_ECN.so` | `/usr/lib/iptables/libipt_ECN.so` | — (no direct `DT_NEEDED` edge found) |
| `libipt_TTL.so` | `/usr/lib/iptables/libipt_TTL.so` | — (no direct `DT_NEEDED` edge found) |
| `libipt_ttl.so` | `/usr/lib/iptables/libipt_ttl.so` | — (no direct `DT_NEEDED` edge found) |
| `libiptext.so` | `/usr/lib/libiptext.so` | `/sbin/fw3` (firewall; OpenWrt), `/usr/sbin/xtables-legacy-multi` (iptables; OpenWrt) |
| `libiptext4.so` | `/usr/lib/libiptext4.so` | `/sbin/fw3` (firewall; OpenWrt), `/usr/sbin/xtables-legacy-multi` (iptables; OpenWrt) |
| `libiptext6.so` | `/usr/lib/libiptext6.so` | `/sbin/fw3` (firewall; OpenWrt), `/usr/sbin/xtables-legacy-multi` (iptables; OpenWrt) |
| `libixml.so.11` | `/usr/lib/libixml.so.11` | `/bin/ssdpd` (pupnp; Tenda), `/usr/lib/libupnp.so.16` (pupnp; Tenda) |
| `libjson-c.so.2` | `/usr/lib/libjson-c.so.2.0.2` | `/bin/ubus` (ubus; OpenWrt), `/lib/libblobmsg_json.so` (libblobmsg-json; OpenWrt), `/sbin/init` (procd; OpenWrt), `/sbin/logread` (logd; OpenWrt), `/sbin/netifd` (netifd; OpenWrt), `/sbin/procd` (procd; OpenWrt), `/sbin/ubusd` (ubusd; OpenWrt), `/usr/bin/jshn` (jshn; OpenWrt), `/usr/bin/jsonfilter` (jsonfilter; OpenWrt) |
| `libjson_script.so` | `/lib/libjson_script.so` | `/sbin/init` (procd; OpenWrt), `/sbin/procd` (procd; OpenWrt) |
| `libkmod-dial.so` | `/usr/lib/libkmod-dial.so` | `/bin/ntdd` (ntdd; Tenda), `/usr/bin/ucloud_ctl` (ucloud; Tenda) |
| `libmbedcrypto.so.3` | `/usr/lib/libmbedcrypto.so.2.16.3` | `/usr/lib/libcurl.so.4.6.0` (libcurl4; OpenWrt), `/usr/lib/libmbedtls.so.2.16.3` (libmbedtls12; OpenWrt), `/usr/lib/libmbedx509.so.2.16.3` (libmbedtls12; OpenWrt) |
| `libmbedtls.so.12` | `/usr/lib/libmbedtls.so.2.16.3` | `/usr/lib/libcurl.so.4.6.0` (libcurl4; OpenWrt) |
| `libmbedx509.so.0` | `/usr/lib/libmbedx509.so.2.16.3` | `/usr/lib/libcurl.so.4.6.0` (libcurl4; OpenWrt), `/usr/lib/libmbedtls.so.2.16.3` (libmbedtls12; OpenWrt) |
| `libmenuw.so.6` | `/usr/lib/libmenuw.so.6.1` | — (no direct `DT_NEEDED` edge found) |
| `libmnl.so.0` | `/usr/lib/libmnl.so.0.2.0` | `/usr/lib/libnetfilter_conntrack.so.3.7.0` (libnetfilter-conntrack3; OpenWrt), `/usr/lib/libnetfilter_cthelper.so.0.0.0` (libnetfilter-cthelper0; OpenWrt), `/usr/lib/libnetfilter_cttimeout.so.1.0.0` (libnetfilter-cttimeout1; OpenWrt), `/usr/lib/libnetfilter_queue.so.1.4.0` (libnetfilter-queue1; OpenWrt) |
| `libmsgapi.so` | `/usr/lib/libmsgapi.so` | `/bin/apmng_svr` (apmanage; Tenda), `/bin/msgagent` (msgagent; Tenda), `/bin/msgd` (msgapi; Tenda), `/bin/ntdd` (ntdd; Tenda), `/bin/publish` (msgapi; Tenda), `/bin/steerd` (steerd; Tenda), `/bin/subscribe` (msgapi; Tenda), `/bin/type_identify` (type_identify; Tenda), `/usr/bin/spdtst` (spdtst; Tenda), `/usr/bin/ucloud_ctl` (ucloud; Tenda), `/usr/bin/wifi_check` (ucloud; Tenda), `/usr/lib/libkmod-dial.so` (libkmod-dial; Tenda), `/usr/lib/libspdtst.so` (spdtst; Tenda), `/usr/sbin/httpd` (goahead; Tenda) |
| `libncursesw.so.6` | `/usr/lib/libncursesw.so.6.1` | `/usr/lib/libedit.so.0.0.61` (libedit; Intel), `/usr/lib/libformw.so.6.1` (libncurses6; OpenWrt), `/usr/lib/libhistory.so.8.0` (libreadline8; OpenWrt), `/usr/lib/libmenuw.so.6.1` (libncurses6; OpenWrt), `/usr/lib/libpanelw.so.6.1` (libncurses6; OpenWrt), `/usr/lib/libreadline.so.8.0` (libreadline8; OpenWrt), `/usr/sbin/dwpal_cli` (dwpal_6x-uci; Intel) |
| `libnetfilter_conntrack.so.3` | `/usr/lib/libnetfilter_conntrack.so.3.7.0` | — (no direct `DT_NEEDED` edge found) |
| `libnetfilter_cthelper.so.0` | `/usr/lib/libnetfilter_cthelper.so.0.0.0` | — (no direct `DT_NEEDED` edge found) |
| `libnetfilter_cttimeout.so.1` | `/usr/lib/libnetfilter_cttimeout.so.1.0.0` | — (no direct `DT_NEEDED` edge found) |
| `libnetfilter_queue.so.1` | `/usr/lib/libnetfilter_queue.so.1.4.0` | — (no direct `DT_NEEDED` edge found) |
| `libnfnetlink.so.0` | `/usr/lib/libnfnetlink.so.0.2.0` | `/usr/lib/libnetfilter_conntrack.so.3.7.0` (libnetfilter-conntrack3; OpenWrt), `/usr/lib/libnetfilter_queue.so.1.4.0` (libnetfilter-queue1; OpenWrt) |
| `libnl-3.so.200` | `/usr/lib/libnl-3.so.200.26.0` | `/opt/intel/bin/BClSockServer` (iwlwav-tools; Intel), `/opt/intel/bin/drvhlpr` (iwlwav-tools; Intel), `/opt/intel/bin/dump_handler` (iwlwav-tools; Intel), `/opt/intel/bin/dutserver` (iwlwav-tools; Intel), `/opt/intel/bin/logserver` (iwlwav-tools; Intel), `/opt/intel/bin/mtlk_cli` (iwlwav-tools; Intel), `/opt/intel/bin/mtlk_cli_dbg_server` (iwlwav-tools; Intel), `/usr/lib/libdwpal.so` (dwpal_6x-uci; Intel), `/usr/lib/libnl-genl-3.so.200.26.0` (libnl-genl200; OpenWrt), `/usr/lib/libnl-nf-3.so.200.26.0` (libnl-nf200; OpenWrt), `/usr/lib/libnl-route-3.so.200.26.0` (libnl-route200; OpenWrt), `/usr/sbin/dwpal_cli` (dwpal_6x-uci; Intel), `/usr/sbin/hostapd` (iwlwav-hostap-uci; Intel), `/usr/sbin/hostapd_cli` (iwlwav-hostap-uci; Intel), `/usr/sbin/iw` (iwlwav-iw; Intel) |
| `libnl-genl-3.so.200` | `/usr/lib/libnl-genl-3.so.200.26.0` | `/opt/intel/bin/BClSockServer` (iwlwav-tools; Intel), `/opt/intel/bin/drvhlpr` (iwlwav-tools; Intel), `/opt/intel/bin/dump_handler` (iwlwav-tools; Intel), `/opt/intel/bin/dutserver` (iwlwav-tools; Intel), `/opt/intel/bin/logserver` (iwlwav-tools; Intel), `/opt/intel/bin/mtlk_cli` (iwlwav-tools; Intel), `/opt/intel/bin/mtlk_cli_dbg_server` (iwlwav-tools; Intel), `/usr/lib/libdwpal.so` (dwpal_6x-uci; Intel), `/usr/sbin/dwpal_cli` (dwpal_6x-uci; Intel), `/usr/sbin/hostapd` (iwlwav-hostap-uci; Intel), `/usr/sbin/hostapd_cli` (iwlwav-hostap-uci; Intel), `/usr/sbin/iw` (iwlwav-iw; Intel) |
| `libnl-nf-3.so.200` | `/usr/lib/libnl-nf-3.so.200.26.0` | — (no direct `DT_NEEDED` edge found) |
| `libnl-route-3.so.200` | `/usr/lib/libnl-route-3.so.200.26.0` | `/usr/lib/libnl-nf-3.so.200.26.0` (libnl-nf200; OpenWrt) |
| `libnl-tiny.so` | `/usr/lib/libnl-tiny.so` | `/bin/ate` (tenda_ate; Tenda), `/sbin/netifd` (netifd; OpenWrt) |
| `libpanelw.so.6` | `/usr/lib/libpanelw.so.6.1` | — (no direct `DT_NEEDED` edge found) |
| `libpcap.so.1` | `/usr/lib/libpcap.so.1` | `/usr/sbin/tcpdump` (tcpdump-mini; OpenWrt) |
| `libppa.so` | `/opt/intel/usr/lib/qosal/libppa.so` | `/opt/intel/usr/sbin/qosd` (fapi_qos; Intel) |
| `libqosfapi.so` | `/opt/intel/usr/lib/qosal/libqosfapi.so` | `/opt/intel/usr/sbin/qos_cli` (qoscli; Intel) |
| `libqosipc.so` | `/opt/intel/usr/lib/qosal/libqosipc.so` | `/opt/intel/usr/lib/qosal/libqosfapi.so` (fapi_qos; Intel), `/opt/intel/usr/sbin/qos_cli` (qoscli; Intel), `/opt/intel/usr/sbin/qosd` (fapi_qos; Intel) |
| `libreadline.so.8` | `/usr/lib/libreadline.so.8.0` | `/usr/sbin/dwpal_cli` (dwpal_6x-uci; Intel) |
| `libsafec-1.0.so.1` | `/usr/lib/libsafec-1.0.so.1.0.0` | — (no direct `DT_NEEDED` edge found) |
| `libsafec-3.3.so.3` | `/usr/lib/libsafec-3.3.so.3.0.3` | `/opt/intel/bin/BClSockServer` (iwlwav-tools; Intel), `/opt/intel/bin/drvhlpr` (iwlwav-tools; Intel), `/opt/intel/bin/dump_handler` (iwlwav-tools; Intel), `/opt/intel/bin/dutserver` (iwlwav-tools; Intel), `/opt/intel/bin/logserver` (iwlwav-tools; Intel), `/opt/intel/bin/mtlk_cli` (iwlwav-tools; Intel), `/opt/intel/bin/mtlk_cli_dbg_server` (iwlwav-tools; Intel), `/opt/intel/bin/pm_util` (ltq-pm-util; Intel), `/opt/intel/usr/lib/libhelper.so` (libhelper; Intel), `/opt/intel/usr/lib/libsecurefapi.so` (sse_fapi; Intel), `/opt/intel/usr/lib/libsysfapi.so` (system_fapi; Intel), `/opt/intel/usr/lib/qosal/libcpu_n.so` (fapi_qos; Intel), `/opt/intel/usr/lib/qosal/libppa.so` (fapi_qos; Intel), `/opt/intel/usr/lib/qosal/libqosfapi.so` (fapi_qos; Intel), `/opt/intel/usr/lib/qosal/libqosipc.so` (fapi_qos; Intel), `/opt/intel/usr/lib/qosal/libsysapi.so` (fapi_qos; Intel), `/opt/intel/usr/lib/qosal/libutils.so` (fapi_qos; Intel), `/opt/intel/usr/sbin/qos_cli` (qoscli; Intel), `/opt/intel/usr/sbin/qosd` (fapi_qos; Intel), `/opt/intel/usr/sbin/secupg` (secure_upgrade_utils; Intel), `/opt/intel/usr/sbin/sys_cli` (system_service_cli; Intel), `/usr/lib/libdwpal.so` (dwpal_6x-uci; Intel), `/usr/lib/libscapi.so` (libscapi; Intel), `/usr/sbin/band_steering` (wav_api_6x-uci; Intel), `/usr/sbin/dwpal_cli` (dwpal_6x-uci; Intel), `/usr/sbin/iw` (iwlwav-iw; Intel), `/usr/sbin/ppacmd` (ppacmd; Intel), `/usr/sbin/read_img` (secure_upgrade_utils; Intel), `/usr/sbin/scapiutil` (libscapi; Intel), `/usr/sbin/uboot_env` (secure_upgrade_utils; Intel), `/usr/sbin/upgrade` (secure_upgrade_utils; Intel) |
| `libscapi.so` | `/usr/lib/libscapi.so` | `/opt/intel/usr/lib/libethfapi.so` (system_fapi; Intel), `/opt/intel/usr/lib/libsysfapi.so` (system_fapi; Intel), `/usr/sbin/scapiutil` (libscapi; Intel) |
| `libsecurefapi.so` | `/opt/intel/usr/lib/libsecurefapi.so` | `/opt/intel/usr/sbin/secupg` (secure_upgrade_utils; Intel) |
| `libsetlbf.so` | `/lib/libsetlbf.so` | — (no direct `DT_NEEDED` edge found) |
| `libspal.so` | `/opt/intel/usr/lib/libspal.so` | — (no direct `DT_NEEDED` edge found) |
| `libspdtst.so` | `/usr/lib/libspdtst.so` | `/usr/sbin/httpd` (goahead; Tenda) |
| `libsqlite3.so.0` | `/usr/lib/libsqlite3.so.0.8.6` | `/bin/ntdd` (ntdd; Tenda), `/bin/type_identify` (type_identify; Tenda), `/usr/bin/sqlite3` (sqlite3-cli; Intel), `/usr/lib/libdbapi.so` (libdbapi; Tenda) |
| `libssl.so.1.0.0` | `/usr/lib/libssl.so.1.0.0` | `/usr/bin/mcurl` (spdtst; Tenda), `/usr/sbin/hostapd` (iwlwav-hostap-uci; Intel) |
| `libstdc++.so.6` | `/usr/lib/libstdc++.so.6.0.25` | — (no direct `DT_NEEDED` edge found) |
| `libsysapi.so` | `/opt/intel/usr/lib/qosal/libsysapi.so` | `/opt/intel/usr/sbin/qosd` (fapi_qos; Intel) |
| `libsysfapi.so` | `/opt/intel/usr/lib/libsysfapi.so` | `/opt/intel/usr/lib/libethfapi.so` (system_fapi; Intel), `/opt/intel/usr/sbin/sys_cli` (system_service_cli; Intel) |
| `libuClibc++.so.0` | `/usr/lib/libuClibc++-0.2.5.so` | — (no direct `DT_NEEDED` edge found) |
| `libubi-utils-sh.so` | `/lib/libubi-utils-sh.so` | — (no direct `DT_NEEDED` edge found) |
| `libubox.so` | `/lib/libubox.so` | `/bin/apmng_svr` (apmanage; Tenda), `/bin/ate` (tenda_ate; Tenda), `/bin/td_client_ip` (td_client_ip; Tenda), `/bin/type_identify` (type_identify; Tenda), `/bin/ubus` (ubus; OpenWrt), `/bin/uclient-fetch` (uclient-fetch; OpenWrt), `/lib/libblobmsg_json.so` (libblobmsg-json; OpenWrt), `/lib/libfstools.so` (fstools; OpenWrt), `/lib/libjson_script.so` (libjson-script; OpenWrt), `/lib/libubus.so` (libubus20191227; OpenWrt), `/lib/libuci.so` (libuci20130104; OpenWrt), `/opt/intel/usr/sbin/qosd` (fapi_qos; Intel), `/sbin/fw3` (firewall; OpenWrt), `/sbin/init` (procd; OpenWrt), `/sbin/jffs2reset` (fstools; OpenWrt), `/sbin/kmodloader` (ubox; OpenWrt), `/sbin/logd` (logd; OpenWrt), `/sbin/logread` (logd; OpenWrt), `/sbin/mount_root` (fstools; OpenWrt), `/sbin/mtd` (mtd; OpenWrt), `/sbin/netifd` (netifd; OpenWrt), `/sbin/procd` (procd; OpenWrt), `/sbin/ubusd` (ubusd; OpenWrt), `/sbin/uci` (uci; OpenWrt), `/sbin/upgraded` (procd; OpenWrt), `/sbin/urngd` (urngd; OpenWrt), `/sbin/validate_data` (ubox; OpenWrt), `/usr/bin/jshn` (jshn; OpenWrt), `/usr/bin/jsonfilter` (jsonfilter; OpenWrt), `/usr/bin/led_ctl` (led_ctl; Tenda), `/usr/bin/qos` (qos; Tenda), `/usr/bin/ucloud_ctl` (ucloud; Tenda), `/usr/bin/usign` (usign; OpenWrt), `/usr/bin/wifi_check` (ucloud; Tenda), `/usr/lib/libapcommon.so` (ap_common; Tenda), `/usr/lib/libuclient.so` (libuclient20160123; OpenWrt) |
| `libubus.so` | `/lib/libubus.so` | `/bin/td_client_ip` (td_client_ip; Tenda), `/bin/ubus` (ubus; OpenWrt), `/opt/intel/usr/sbin/qosd` (fapi_qos; Intel), `/sbin/fw3` (firewall; OpenWrt), `/sbin/init` (procd; OpenWrt), `/sbin/logd` (logd; OpenWrt), `/sbin/logread` (logd; OpenWrt), `/sbin/netifd` (netifd; OpenWrt), `/sbin/procd` (procd; OpenWrt), `/usr/lib/libapcommon.so` (ap_common; Tenda) |
| `libucapi.so` | `/usr/lib/libucapi.so` | `/usr/bin/ucloud_ctl` (ucloud; Tenda) |
| `libuci.so` | `/lib/libuci.so` | `/bin/apmng_svr` (apmanage; Tenda), `/bin/msgd` (msgapi; Tenda), `/bin/publish` (msgapi; Tenda), `/bin/subscribe` (msgapi; Tenda), `/opt/intel/usr/lib/libspal.so` (swpal_6x-uci; Intel), `/sbin/fw3` (firewall; OpenWrt), `/sbin/netifd` (netifd; OpenWrt), `/sbin/uci` (uci; OpenWrt), `/sbin/validate_data` (ubox; OpenWrt), `/usr/lib/libapcommon.so` (ap_common; Tenda), `/usr/lib/libmsgapi.so` (msgapi; Tenda) |
| `libuclient.so` | `/usr/lib/libuclient.so` | `/bin/uclient-fetch` (uclient-fetch; OpenWrt) |
| `libulockmgr.so.1` | `/usr/lib/libulockmgr.so.1.0.1` | — (no direct `DT_NEEDED` edge found) |
| `libupgfapi.so` | `/opt/intel/usr/lib/libupgfapi.so` | — (no direct `DT_NEEDED` edge found) |
| `libupnp.so.16` | `/usr/lib/libupnp.so.16` | `/bin/ssdpd` (pupnp; Tenda) |
| `libutils.so` | `/opt/intel/usr/lib/qosal/libutils.so` | `/opt/intel/usr/sbin/qos_cli` (qoscli; Intel), `/opt/intel/usr/sbin/qosd` (fapi_qos; Intel) |
| `libuuid.so.1` | `/usr/lib/libuuid.so.1.3.0` | `/usr/bin/uuidgen` (uuidgen; OpenWrt) |
| `libvalidate.so` | `/lib/libvalidate.so` | `/sbin/validate_data` (ubox; OpenWrt) |
| `libxt_CLASSIFY.so` | `/usr/lib/iptables/libxt_CLASSIFY.so` | — (no direct `DT_NEEDED` edge found) |
| `libxt_DSCP.so` | `/usr/lib/iptables/libxt_DSCP.so` | — (no direct `DT_NEEDED` edge found) |
| `libxt_EXTMARK.so` | `/usr/lib/iptables/libxt_EXTMARK.so` | — (no direct `DT_NEEDED` edge found) |
| `libxt_TOS.so` | `/usr/lib/iptables/libxt_TOS.so` | — (no direct `DT_NEEDED` edge found) |
| `libxt_dscp.so` | `/usr/lib/iptables/libxt_dscp.so` | — (no direct `DT_NEEDED` edge found) |
| `libxt_ecn.so` | `/usr/lib/iptables/libxt_ecn.so` | — (no direct `DT_NEEDED` edge found) |
| `libxt_extmark.so` | `/usr/lib/iptables/libxt_extmark.so` | — (no direct `DT_NEEDED` edge found) |
| `libxt_length.so` | `/usr/lib/iptables/libxt_length.so` | — (no direct `DT_NEEDED` edge found) |
| `libxt_statistic.so` | `/usr/lib/iptables/libxt_statistic.so` | — (no direct `DT_NEEDED` edge found) |
| `libxt_tcpmss.so` | `/usr/lib/iptables/libxt_tcpmss.so` | — (no direct `DT_NEEDED` edge found) |
| `libxt_tos.so` | `/usr/lib/iptables/libxt_tos.so` | — (no direct `DT_NEEDED` edge found) |
| `libxtables.so.12` | `/usr/lib/libxtables.so.12.2.0` | `/sbin/fw3` (firewall; OpenWrt), `/usr/lib/iptables/libip6t_HL.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libip6t_hl.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libipt_ECN.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libipt_TTL.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libipt_ttl.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_CLASSIFY.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_DSCP.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_EXTMARK.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_TOS.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_dscp.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_ecn.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_extmark.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_length.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_statistic.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_tcpmss.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/iptables/libxt_tos.so` (iptables-mod-ipopt; OpenWrt), `/usr/lib/libiptext.so` (libxtables12; OpenWrt), `/usr/lib/libiptext4.so` (libip4tc2; OpenWrt), `/usr/lib/libiptext6.so` (libip6tc2; OpenWrt), `/usr/lib/tc/m_xt.so` (tc; OpenWrt), `/usr/sbin/tc` (tc; OpenWrt), `/usr/sbin/xtables-legacy-multi` (iptables; OpenWrt) |
| `libz.so.1` | `/usr/lib/libz.so.1.2.11` | `/bin/apmng_svr` (apmanage; Tenda), `/bin/msgd` (msgapi; Tenda), `/bin/publish` (msgapi; Tenda), `/bin/subscribe` (msgapi; Tenda), `/bin/type_identify` (type_identify; Tenda), `/bin/ucloud` (ucloud; Tenda), `/usr/bin/mcurl` (spdtst; Tenda), `/usr/bin/spdtst` (spdtst; Tenda), `/usr/bin/sqlite3` (sqlite3-cli; Intel), `/usr/bin/ucloud_ctl` (ucloud; Tenda), `/usr/bin/wifi_check` (ucloud; Tenda), `/usr/lib/libcloud.so` (ucloud; Tenda), `/usr/lib/libelf-0.177.so` (libelf1; OpenWrt), `/usr/lib/libmsgapi.so` (msgapi; Tenda), `/usr/lib/libspdtst.so` (spdtst; Tenda), `/usr/lib/libsqlite3.so.0.8.6` (libsqlite3-0; Intel), `/usr/lib/libucapi.so` (ucloud; Tenda) |
| `m_xt.so` | `/usr/lib/tc/m_xt.so` | — (no direct `DT_NEEDED` edge found) |
