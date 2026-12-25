# Firmware Format, Upload Verification & Vendor Services (Reverse Engineering)

> **Archived on 2026-12-25.** Nothing here is a task or a state.

> **Scope (2026-12-22):** Tenda 4.9: its image format, upload checks and services. The maintainer stopped all 4.9 development and validation on 2026-12-21. This analysis remains a reference for units still running Tenda 4.9, and for going back to Tenda's firmware. See [FIRST_FLASH_6.12.md](../guides/FIRST_FLASH_6.12.md) and [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Static MIPS32-BE disassembly (`tools/mdis.py`) and binary analysis findings from Tenda i29 V1.0 (`V1.0.0.7` and `V1.0.0.8`).

---

## 1. Firmware Image Layout (`0x00..EOF`)

```text
0x000000..0x000040  External Tenda uImage-like wrapper (64 bytes, big-endian)
0x000040..0x200040  Internal Kernel uImage + zero padding (2,097,152 bytes = 2 MiB)
0x200040..EOF       SquashFS v4.0 rootfs (XZ compressed, factory block size 262144)
```

### External Header (`0x00..0x40`)

| Offset | Field | V1.0.0.8 Factory Value | Notes |
|---|---|---|---|
| `0x00` | `ih_magic` | `0x27051956` | Standard uImage magic |
| `0x04` | `hcrc` | `0xe9e8846e` | **Custom Tenda CRC32** over `0x00..0x40` (with `0x04..0x08` zeroed) |
| `0x08` | `ih_time` | `0x668e441f` | Timestamp |
| `0x0c` | `ih_size` | `10,962,682` | `total_size - 0x40` |
| `0x18` | `dcrc` | `0x6fb56556` | **Custom Tenda CRC32** over `data[0x40:]` |
| `0x1c` | `os/arch/type/comp` | `05 05 02 00` | Linux / MIPS / kernel / none |
| `0x20` | `signature` | `0200000001064010` | `fw_cls=2`, `product_id=0x01064010` |
| `0x28` | `total_size` | `10,962,746` | Stored inside `ih_name`; **must equal uploaded size** |

### Custom Tenda Checksum Algorithm (Solved)

Recovered from `/usr/lib/libapcommon.so` (`upgrade_crc`):
- Reflected CRC32 using custom polynomial **`0xebb480e0`** (init `0xFFFFFFFF`, xorout `0xFFFFFFFF`).
- Verified identically across all factory V1.0.0.7 and V1.0.0.8 headers (`4/4` `hcrc`/`dcrc` match).
- Must compute `dcrc` first (covers `0x40..EOF`), then `hcrc` (covers `0x00..0x40` with `hcrc` zeroed and updated sizes/`dcrc`).

### Internal Kernel uImage (`0x40..0x200040`)

- Standard zlib CRC32 (`hcrc @0x44`, `dcrc @0x58`), `name='MIPS UGW Linux-4.9.206'`, payload `2,076,560` bytes (`V1.0.0.8`).
- Must remain **byte-for-byte identical** in modified firmwares so U-Boot boots cleanly and kernel symbols match `mtlk.ko`/`ppa_api.ko`.

---

## 2. Web Upload Path (`httpd` → `libapcommon.so`)

Disassembly of `/usr/sbin/httpd` (GoAhead) and `/usr/lib/libapcommon.so`:

1. **Upload buffer limit (`@0x413fb8..0x413ff4`):** `0x0c350000` = **`204,800,000` bytes (`~195.31 MiB`)**.
2. **Free RAM check (`sub_417b20 @0x417b20`):** Requires `sys_get_free_memory_size() >= 3000` KiB after upload; otherwise deletes `/tmp` file, drops caches, and returns non-destructive `errCode 1005`.
3. **Header & CRC validation (`flash_check_fw_type_and_crc_ap`):** Checks `magic == 0x27051956`, `fw_cls == 2`, `product_id == 0x01064010`, `H[0x28] == upload_len`, and `tenda_crc(data[0x40:]) == H[0x18]`.
4. **Flash write (`flash_upgradefw_ap @0x42d8` → `sub_3c78 @0x3c78`):**
   - Writes `kernel` (`0x200000` bytes) and `rootfs` (`len - 0x200040` bytes).
   - Erases only MTD blocks covered by the new image (does **not** write `0xdeadc0de`), leaving `uboot`, `ubootconfigA/B`, `calibration`, and unreached tail blocks of `rootfs` untouched.

---

## 3. Config Backup Format (`DownloadCfg` / `UploadCfg`)

Discovered in `/usr/sbin/httpd` and verified live:

- `GET /cgi-bin/DownloadCfg/APCfm.cfg` runs `sysupgrade -b /tmp/backup.bin` and prepends the 11-byte header `i29AP Opwrt`.
- `POST /cgi-bin/UploadCfg` validates authentication (`Cookie: _:USERNAME:_=<user>`, note Python `CookieJar` rejects `domain=<raw-IP>`), strips `i29AP Opwrt`, runs `sysupgrade -r` + `macsync restart mac_upload` + `sleep 4; reboot`, returning `{"errCode":"0"}`.
- **Lossless Telnet recovery trick:** If a pre-existing `/overlay/upper/etc/shadow` masks the patched SquashFS password after flashing without a prior factory reset, downloading `APCfm.cfg`, patching only `etc/shadow` inside the `.tar.gz` copy, and restoring via `UploadCfg` unlocks Telnet (`root`) with **zero loss of Wi-Fi/network settings**.

---

## 4. Vendor Cloud, AC & Watchdog Services Audited

| Service | Init Priority | Behavior | Safe to Disable? |
|---|---|---|---|
| `ucloud` / `ucloud_ctl` / `time_check_ucloud` | `98` / `90` / `100` | Contacts `cloudfi.tenda.com`, listens on `:9000/tcp` & `224.0.0.1:9999/udp`, collects `/proc/net/mtlk/*/PeerFlowStatus` | **Yes** |
| `uhttpd_ap` | `120` | Generates `/etc/trace.conf`, contacts `cloudfilisten.ip-com.com.cn` | **Yes** |
| `apmng_svr` | `98` | AC controller discovery/management on `:8888`, adds `check_hostapd*` crons | **Yes** (standalone mode) |
| `ssdpd` / `ntdd` / `type_identify` | `91` / `92` / `97` | Opens 10+ discovery sockets (`1900`, `3702`, `5353`, `138`, `67`, `10065`) | **Yes** |
| `httpd` | `98` | Vendor GoAhead UI (`:80`, `:8001`), contains `/goform/ate*` & `/hidden.html` | **Yes** (once LuCI is on `:80`) |
| `limitTemperature` | `99` | Thermal throttle (`105–110 °C`) | **KEEP** |
| `ap_watchdog` | `99` | Recovers `eth1` link only (no reboot) | **KEEP** |
| `steerd` / `td_band_steer` | `99` / `22` | Client band steering between 2.4G & 5G | **KEEP** (or configure) |
| `check_wifi_cfg_process.sh` | cron `*/5` | Reboots only if `iw` is stuck in `D` state and radio type is `ac3000` | **KEEP** |
