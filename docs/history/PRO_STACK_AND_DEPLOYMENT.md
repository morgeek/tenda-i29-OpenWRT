# i29 Pro Stack, Deployment & Clean Firmware Builder

> **Archived on 2026-12-25.** Nothing here is a task or a state.

> **Scope (2026-12-21):** Tenda 4.9 with the Pro stack (branch `legacy`, release v1.0.0), for units still running Tenda 4.9. The maintainer stopped all 4.9 development and validation on 2026-12-21. This guide remains a reference for units still running Tenda 4.9. See [FIRST_FLASH_6.12.md](../guides/FIRST_FLASH_6.12.md) and [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Verified OpenWrt **19.07.1** package inventory (`mips_mips32`, zero MIPS16), live post-flash deployment guide, Prometheus exporter setup, Multi-SSID/VLAN helper, and debloated firmware generator — **strictly for Tenda i29 Hardware Revision `V1.0` ONLY**, with the upgrade path tested coming from the latest stock Tenda firmware **`V1.0.0.8(1975)`**.

---

> **Since 2026-12-22 the scripts and packages of this page are on the branch [`legacy`](https://github.com/morgeek/tenda-i29-OpenWRT/tree/legacy).** Check it out before you follow a command.

## 1. Core Pro Stack (`packages/`, 9 `.ipk`s, `562,342` B ≈ `549.2 KiB`)

> **Optional since 2026-12-16** ([`OVERLAY_SPACE_2026-12-16.md`](OVERLAY_SPACE_2026-12-16.md)): `dnsmasq`, `iperf3`, `https-dns-proxy`, `libcares` and `libev` are in `packages/optional/`. `deploy_pro_stack.sh` installs them only with `--with-optional` (implied by `--router-mode`, which needs `dnsmasq`), and an upgrade without it removes the copies an earlier install left. `/pro/` hides the iperf3 card and the router mode when they are absent. The all-in-one image (Path C) still embeds them.

| Package (`packages/`) | Size | ELF Flags (MIPS16) | Role & Hardware Status | SHA-256 |
|---|---:|---|---|---|
| `dropbear_2026.95-1_mips_mips32.ipk` | 143,896 B | `0x70001005` (no) | SSH / SCP (Ed25519 + ML-KEM-768 / sntrup761 PQ KEX) — **verified live** | `77d663aede22e74dea82f8f04342d0e77c205993819bff1142ff3200cc040414` |
| `i29acme_1.1.2-1_mips_mips32.ipk` | 21,394 B | `0x70001005` (no) | RFC 8555 ACME v2 DNS-01 TLS renewal, and fleet polling with pinned peer keys (`peer-get`); links the `/rom` libcurl and mbedtls, hardened (RELRO/BIND_NOW/SSP) — **1.0.0 verified live; 1.1.2 tested with the factory libraries under QEMU, no stock-flash result; further 4.9 validation discontinued** | `4246dec340af559836b203eea2d1694354b61307fbb9803167af334c6f6d4d3f` (reproducible: the `Build ACME Client` workflow rebuilds it byte-for-byte and fails otherwise) |
| `libubus20210603_2022-02-21-b32a0e17-1_mips_mips32.ipk` | 11,137 B | `0x50001005` (no) | `i29prod` dependency (with the stock `libubox.so`); the web stack uses `libubus.so.20251202` | `03235097f5ae65d3bd467b57ceea59db0f4e1c1e8d3ea9407b1bcc2d2c51df18` |
| `optional/dnsmasq_2.90-1_mips_mips32.ipk` | 152,576 B | `0x70001005` (no) | Local DHCP / DNS (OpenWrt 19.07 SDK) — **verified live** | `96f045abc7eeb8dc8500fce2f74778628c5b4daeb2b6c05ac3c0c92489851aa6` |
| `optional/iperf3_3.17.1-1_mips_mips32.ipk` | 50,029 B | `0x70001005` (no) | Wi-Fi 6 / PPA throughput test (static `libiperf`/`libatomic`) — **verified live** | `b96a7307e496e5968614b24646be7001f8daf24005dfc70b9a0e262e5aa8160f` |
| `optional/libcares_1.15.0-5_mips_mips32.ipk` | 32,570 B | `0x50001005` (no) | `https-dns-proxy` dependency | `dc1cf8b8b40d2293b9f6fd86eb5495e8f45704fcd6fbb52d50d3c271c67b93b6` |
| `optional/libev_4.25-1_mips_mips32.ipk` | 21,680 B | `0x50001005` (no) | `https-dns-proxy` dependency | `054559b8bef37564a6b2ab86a49f7015d39eea5f4eaf33cba2cfed698b93d509` |
| `optional/https-dns-proxy_2021-09-27-1_mips_mips32.ipk` | 19,112 B | `0x50001005` (no) | DNS-over-HTTPS (DoH) — **verified live** | `0dea184d1e9d5572b43a682373caf969cceb9d2bba8150e0a59502f6c5b86a05` |
| `ca-bundle_20261203-1_all.ipk` | 109,948 B | data only | Mozilla roots replacing the 2019 stock bundle; rebuilt in CI (`build-ca-bundle.yml`) — **not installed on stock hardware; further 4.9 validation discontinued** | `14df5ad45f1144decf4ada86b20ae8fd448a7fabf06c035877a595f598b95924` |

---

## 2. Full LuCI + Material + mbedtls TLS 1.3 HTTPS Stack (`packages/luci/`, 37 `.ipk`s, `944,491` B ≈ `922.4 KiB`)

Complete OpenWrt LuCI web UI (`uhttpd` + `rpcd` + `lua 5.1.5` + `luci-mod-admin-full` + `luci-app-firewall` + `luci-theme-bootstrap` + `luci-theme-material` + `mbedtls 3.6.8` HTTPS `:443`), zero MIPS16. The 2020 stack was **verified live** on Tenda i29 V1.0. `px5g`/`i29acme`/`https-dns-proxy` reuse the factory `/rom` `libmbed*.so.2.16`; `libustream-ssl.so` links `mbedtls 3.6.8 LTS` statically.

- **Web stack swapped 2026-12-15 (M6, [`PACKAGE_MODERNIZATION_M6.md`](PACKAGE_MODERNIZATION_M6.md) §6):**
  - `uhttpd`, `rpcd` (+ `file`/`iwinfo`/`luci` plugins), `cgi-io`, `uclient-fetch`, `libustream-mbedtls`, `libiwinfo`, the Lua bindings and `luci-lib-jsonc`/`luci-lib-ip` are built from OpenWrt 25.12 sources by [`tools/build_ubus_stack.sh`](https://github.com/morgeek/tenda-i29-OpenWRT/blob/legacy/tools/build_ubus_stack.sh).
  - They run on a side-by-side library family: `libubox.so.20260213`, `libubus.so.20251202`, `libuci.so.20250120`, `libjson-c.so.5`, `libnl-tiny.so.1`, `libuclient.so.20201210`. The stock `/rom` copies are untouched.
  - CI (`build-ubus-stack.yml`) rebuilds these 23 `.ipk` files **byte-for-byte**, then runs the router VM test.
  - No stock-flash hardware result; further 4.9 validation was discontinued.
- `packages/libubus20210603_*.ipk` stays: `i29prod` links it with the stock `libubox.so`.
- The other LuCI packages are unchanged: LuCI `git-22.115.68448-712bc8e`, `lua`/`liblua5.1.5`, `liblucihttp`, `nixio`, themes and `px5g-mbedtls` from `19.07.1/packages/mips_mips32/{base,packages,luci}`.

<details>
<summary>All 37 packages in <code>packages/luci/</code> (944,491 B)</summary>

| Package | Size | SHA-256 |
|---|---:|---|
| `cgi-io_2026-07-21-31cb3c89-1_mips_mips32.ipk` | 10,967 B | `82b324ca2013b95a091ce679524a414e25491459f1591f5d9582921f50f8ac80` |
| `libblobmsg-json20260213_2026-11-02-ff13b89e-1_mips_mips32.ipk` | 4,987 B | `fe05b7f38cd64ac6167cfe414500082cbfdec55ee34d42062e4b9b01ce5a54dc` |
| `libiwinfo-data_2026-11-28-c67b30a5-1_mips_mips32.ipk` | 3,856 B | `33298c739ecdb87cc25e3d596f0f7af59e84a9d81d3a46095b99eb9ab2f81f87` |
| `libiwinfo-lua_2026-11-28-c67b30a5-1_mips_mips32.ipk` | 6,741 B | `15610187ea9c9027e3fec4f8ad0ace72f6de716ec7f565de4e4fb1c0f8e32eab` |
| `libiwinfo20230701_2026-11-28-c67b30a5-1_mips_mips32.ipk` | 28,577 B | `3d08f046d8c9cf80338c1940896b696eeb8c31adfcc315ac4b84f7f0221c531b` |
| `libjson-c5_0.18-1_mips_mips32.ipk` | 26,961 B | `e9b10b22ad11021c5593ee90367becf384b8f39fb69d857a173a8ff2f5ece764` |
| `libjson-script20260213_2026-11-02-ff13b89e-1_mips_mips32.ipk` | 6,358 B | `1ef0a30ca0772a7c1961934e8f0a4e11011d4a3076cd3c5aac7ed15eb586c673` |
| `liblua5.1.5_5.1.5-3_mips_mips32.ipk` | 78,262 B | `02f6475bf8d735e5bd5178ca1c3c9c2ba06b9efc62bf8eec3f881bf9d6679fff` |
| `liblucihttp-lua_2019-07-05-a34a17d5-1_mips_mips32.ipk` | 4,225 B | `958132ad6ab0bfbc43a8557e0d142135c1d27db16eb0eeadbdde6d84b893f32c` |
| `liblucihttp0_2019-07-05-a34a17d5-1_mips_mips32.ipk` | 8,453 B | `22b7819ae8ff2927aeacef316fa93998c6aa2bbf49f5e430a536be88cc4575e5` |
| `libnl-tiny1_2025-12-02-40493a65-1_mips_mips32.ipk` | 14,714 B | `f208fd5e33a4a689ff0ce3f74317aaf86c51a46e2a5b3797903c70e04b470f53` |
| `libubox20260213_2026-11-02-ff13b89e-1_mips_mips32.ipk` | 30,618 B | `0e5a92a7bef006e233853eeb551ddd2169ad7c768d51e7e2df5009e488396f9e` |
| `libubus-lua_2026-06-28-24864e78-2_mips_mips32.ipk` | 7,728 B | `0c29a473ff36151c4045c6d22ac991702c248b7b1cfad318405bb03c3874a2be` |
| `libubus20251202_2026-06-28-24864e78-2_mips_mips32.ipk` | 12,618 B | `f9b2d08c2e78df6f0a748e44e120d1cb44cf0c5093a297b5e51194a9c7e8f230` |
| `libuci20250120_2025-12-02-66127cd7-1_mips_mips32.ipk` | 19,269 B | `349339a6cd258d6d8695cb3c2ee7cd7945aa419d7877955e954fa149fe6ffbb6` |
| `libuclient20201210_2026-06-07-daad21fa-1_mips_mips32.ipk` | 12,025 B | `5b7da027bc7c1aa9a0ae6d956f351855bbdaa584ac23663e4b89b2f55cd77456` |
| `libustream-mbedtls20201210_2026-03-01-99f1c0db-1_mips_mips32.ipk` | 196,092 B | `5f307e2f16b06ee8af28f4ca59836ceafc2ef78096cc4ed9249e3bcfd38b8453` |
| `lua_5.1.5-3_mips_mips32.ipk` | 5,672 B | `aa93c808523008d50fb2906f8e2064c4785c76641c2590bbeb23cc7c48c2832c` |
| `luci-app-firewall_git-22.115.68448-712bc8e-1_all.ipk` | 14,667 B | `e27c4ca61c3ca50ea002db8ae7d61fd263c4f72ab1842a813a994c21c800b0ed` |
| `luci-base_git-22.115.68448-712bc8e-1_mips_mips32.ipk` | 141,223 B | `21cf0b13b1e6491f827c61d17e548b31870997237c9d869265b76dd03533e79a` |
| `luci-lib-ip_git-22.115.68448-712bc8e-2_mips_mips32.ipk` | 12,497 B | `2fae8d2f1cbb0be8e7a711ac3e42d824e426ad095590ea93c2bdd9cba9dcf66c` |
| `luci-lib-jsonc_git-22.115.68448-712bc8e-2_mips_mips32.ipk` | 5,416 B | `9455acd3d564af86e012022e89a11c39a71231409dadae7396c9e48b3cbb0547` |
| `luci-lib-nixio_git-22.115.68448-712bc8e-1_mips_mips32.ipk` | 30,232 B | `a5dc459a7a7941447d694651c67fd37b55ff2731feb2a0cdf654363ea06d0d9c` |
| `luci-mod-admin-full_git-22.115.68448-712bc8e-1_all.ipk` | 814 B | `907ab38b65fbfc9825f51ab8aa986937127895848ad9c153037e897571c805dd` |
| `luci-mod-network_git-22.115.68448-712bc8e-1_all.ipk` | 33,497 B | `98df6e1138301c02b4086703b742fbd1970e59a4c30ef72ca1d86df0620e38ab` |
| `luci-mod-status_git-22.115.68448-712bc8e-1_mips_mips32.ipk` | 24,722 B | `7af6416f0fcb99bfde1d643443c44f1cf4144bdf6c6168959302a3e7161c9d62` |
| `luci-mod-system_git-22.115.68448-712bc8e-1_all.ipk` | 16,874 B | `a0d35e04ffc337210fe5d07615c13be10b850417464d3ccb7cddac4cb7eb407c` |
| `luci-theme-bootstrap_git-22.115.68448-712bc8e-1_all.ipk` | 13,991 B | `aa699dfd7550c991f2563eed02002ad6426740c9ab4e6852f4e12c8523277351` |
| `luci-theme-material_git-22.115.68448-712bc8e-1_all.ipk` | 55,285 B | `841cc4686c5eaa5fc16a186170481354ff28a5cb62f929e1bb25df71822d4aba` |
| `px5g-mbedtls_9_mips_mips32.ipk` | 5,242 B | `bed2fab15808d01e46b3466ec5da17cf8da397c88ccfa76cc7f7d49684dbbb29` |
| `rpcd-mod-file_2026-10-04-d99f703e-1_mips_mips32.ipk` | 9,215 B | `e12318ce7a8b939ecdc9682f3b885c057ccddb7d31c398d5efec281d4565bb12` |
| `rpcd-mod-iwinfo_2026-10-04-d99f703e-1_mips_mips32.ipk` | 8,824 B | `d260e549461e742dbad5ccd3e091d7f8b86d577789afd0a2dd68391c687f9909` |
| `rpcd-mod-luci_20201107-2_mips_mips32.ipk` | 14,406 B | `a086c1dca7f2852350f650c99a9ba9dcbaf525126b640543b346c9cccdb3481f` |
| `rpcd_2026-10-04-d99f703e-1_mips_mips32.ipk` | 27,043 B | `963101f8b4c4419b1797e9bc18f010e6fe22229300611e2c24ef95d5864adba8` |
| `uclient-fetch_2026-06-07-daad21fa-1_mips_mips32.ipk` | 10,002 B | `a4a146ef5dea4fd090e015f97fa8ff8c4ec0a9fe091268f98acac6e064c8197f` |
| `uhttpd-mod-ubus_2026-11-05-93b05e0b-3_mips_mips32.ipk` | 10,288 B | `eafbc6cb05d1e904eb56b3e47741c62830afd81b0d350f2733f086dd4b7a5da3` |
| `uhttpd_2026-11-05-93b05e0b-3_mips_mips32.ipk` | 32,130 B | `2a5af49a2fbd659a8c322e61d5962d33fbc63ef3d059d6dc9cd20785ade344d8` |

</details>

---

## 3. Step-by-Step Post-Flash Deployment (or `tools/deploy_pro_stack.sh`)

> **One-command option:** Copy the repository onto `/tmp/pro/` on the router and run:
> ```sh
> sh /tmp/pro/tools/deploy_pro_stack.sh --ap-mode --debloat --port80
> ```
>
> **Verify on the router after any install or upgrade:** `sh /tmp/pro/tools/verify_on_device.sh` prints an `[OK]/[KO]/[WARN]/[SKIP]` report (services, sniffers bound to `br-lan`, secret file modes, firewall LAN-only rules, HTTPS/redirect lockout, `i29acme` start-up, server-side 2FA probe through `/ubus`, BusyBox `tar` format, `iperf3 --idle-timeout`). Read-only except the 2FA probe (temporary 120 s ubus session; `--no-probe` disables it); it never prints secrets.
>
> **Re-running on an existing Pro install is safe for configs:** when `/usr/libexec/rpcd/i29pro` is already present, the installer runs `install_ipk.sh --keep-conf`, so package `conffiles` you changed (`/etc/config/dropbear` key-only SSH, `dhcp`, `uhttpd`, `rpcd`, `luci`…) are kept and the new package defaults are written next to them as `<file>-opkg`. Use `--keep-conf` yourself when calling `install_ipk.sh` manually on a configured router.

### Upgrading a router that already runs i29 Pro

An upgrade writes `/overlay` only: U-Boot, the kernel, the calibration data and the factory system in `/rom` are not touched. The worst realistic outcome is losing the web UI or SSH until the backup is restored. Do it over **wired Ethernet**, with the router on a stable power supply, and keep one SSH session open the whole time.

1. **Check, without writing anything to flash:**
   ```sh
   sh /tmp/pro/tools/deploy_pro_stack.sh --ap-mode --debloat --port80 --harden --check
   ```
   It opens every package (a damaged copy is refused) and compares the space needed with the free space.
2. **Run the same command without `--check`.** It saves the whole `/overlay` to `/tmp/i29-overlay-backup.tar.gz` and **stops there on purpose** (exit code 3).
3. **Copy the backup to the PC** (`scp -O root@<ROUTER_IP>:/tmp/i29-overlay-backup.tar.gz .`) and compute its SHA-256 **on the PC**. The file holds passwords and keys: keep it private, never commit it.
4. **Run the command again with `--backup-saved <SHA-256>`.** Files are replaced one by one, each in a single step, and identical files are not written: the SSH server is the same in `main` and in this branch, so it is neither rewritten nor restarted.
5. The script ends by checking that SSH, the web server and the i29 Pro service answer. Then open a **second** SSH session before closing the first one, and run `verify_on_device.sh`.

**If it stops half way** (error, lost session, power cut): run the same command again. To go back to the previous state instead:
```sh
sh /tmp/pro/tools/overlay_guard.sh restore /tmp/i29-overlay-backup.tar.gz <SHA-256>   # restores, verifies, reboots
```
`/tmp` is emptied by a reboot: after one, copy the repository and the backup from the PC again first.

**What was tested, and what was not.** On the virtual router: the upgrade from `main`, killed at three different moments, then finished, with SSH checked from outside each time (`tests/vm/router_upgrade_test.py`). On a real overlayfs: backup, restore, full flash, damaged package, wrong backup (`tests/integration/overlay_guard_it.sh`). Not tested: the real JFFS2 flash, the 4.9.206 kernel and a real reboot. `upgrade.sh` (Path B bundle) does not have this backup gate: run `overlay_guard.sh backup` first.

### First deployment

1. **Back up MTD partitions (`mtd0..mtd4`, `mtd8`) & `/etc/config/wireless` first** before making any persistent changes (`nc <MAC_IP> <PORT> < /dev/mtdXro` + `sha256sum` verification).
2. **Install Core Pro (`tools/install_ipk.sh`):**
   ```sh
   sh install_ipk.sh packages/*.ipk
   # Keep DHCP/DoH disabled while running as an AP on an existing LAN:
   /etc/init.d/dnsmasq disable 2>/dev/null || true
   /etc/init.d/https-dns-proxy disable 2>/dev/null || true
   ```
3. **Enable Dropbear `2026.95` SSH and close Telnet (supports Ed25519 + ML-KEM-768 PQ KEX natively on modern `macOS`/Linux OpenSSH):**
   ```sh
   /etc/init.d/dropbear enable && /etc/init.d/dropbear start
   # Verify: ssh root@<ROUTER_IP>
   /etc/init.d/telnet disable && /etc/init.d/telnet stop
   ```
4. **Install LuCI + Material + `luci-app-i29-pro` (test on port `8080` first, then cut over to `80`):**
   ```sh
   cp -p /etc/config/wireless /etc/config/wireless.factory.bak
   sh install_ipk.sh packages/luci/*.ipk
   # Copy luci-app-i29-pro/{usr,www} onto /, chmod 755 /usr/libexec/rpcd/i29pro /www/cgi-bin/metrics

   for s in /etc/uci-defaults/00_uhttpd_ubus /etc/uci-defaults/30_luci-theme-bootstrap \
            /etc/uci-defaults/30_luci-theme-material /etc/uci-defaults/50_luci-mod-admin-full; do
     [ -f "$s" ] && sh "$s" && rm -f "$s"
   done

   # Required for factory ubusd (/var/run/ubus/ubus.sock)
   ln -sf /var/run/ubus/ubus.sock /var/run/ubus.sock
   grep -q '/var/run/ubus.sock' /etc/rc.local || \
     sed -i '/^exit 0/i [ -e /var/run/ubus.sock ] || ln -sf /var/run/ubus/ubus.sock /var/run/ubus.sock' /etc/rc.local
   uci set rpcd.@rpcd[0].socket='/var/run/ubus/ubus.sock' && uci commit rpcd
   uci set uhttpd.main.ubus_socket='/var/run/ubus/ubus.sock'
   uci -q delete uhttpd.main.listen_http || true
   uci add_list uhttpd.main.listen_http='0.0.0.0:8080'
   uci -q delete uhttpd.main.listen_https || true
   uci set uhttpd.main.redirect_https='0'
   uci set luci.main.mediaurlbase='/luci-static/material'
   uci commit uhttpd && uci commit luci
   /etc/init.d/rpcd enable && /etc/init.d/rpcd restart
   /etc/init.d/uhttpd enable && /etc/init.d/uhttpd restart
   ```
5. **Disable Tenda Cloud/Discovery Bloat & Switch LuCI to Port `80`:**
   ```sh
   for svc in time_check_ucloud ucloud ucloud_ctl uhttpd_ap apmng_svr ssdpd type_identify ntdd; do
     [ -x "/etc/init.d/$svc" ] && /etc/init.d/$svc disable && /etc/init.d/$svc stop || true
   done
   grep -v 'check_ucloud_process.sh' /etc/crontabs/root > /etc/crontabs/root.new && \
     mv /etc/crontabs/root.new /etc/crontabs/root && /etc/init.d/cron restart

   /etc/init.d/httpd disable && /etc/init.d/httpd stop
   uci -q delete uhttpd.main.listen_http || true
   uci add_list uhttpd.main.listen_http='0.0.0.0:80'
   uci commit uhttpd && /etc/init.d/uhttpd restart
   passwd root
   ```

---

## 4. i29 Pro Fast UI (`/pro/`), Native C `i29prod`, Hardening & Hardware Tools

- **SSH exposure:** the hardening firewall block (`harden_pro.sh`, pre-baked in `i29_pro.bin`) drops TCP/22 not arriving on `br-lan` (WAN in router mode, guest SSIDs). It is applied only when `br-lan` exists, and is done in the firewall rather than with Dropbear `Interface 'lan'`, which would only start Dropbear on a netifd `ifup` event. Password login stays enabled until `harden_pro.sh --ssh-key-only`.
- **2FA scope (`/pro/` TOTP):** enforced server-side by the `i29pro` rpcd plugin. While 2FA is enabled, every `i29pro` admin/write method refuses (`TOTP_REQUIRED`) any `/ubus` session that has not passed `manageTotp verify`; verification is rate-limited (5 failures → 5 min lockout) and each 30 s code is single-use. Replacing or disabling the secret requires a current code. **Not covered:** LuCI classic (`/cgi-bin/luci`), generic ubus objects (`uci`, `file`, …) reachable with the same root password, and SSH. 2FA therefore protects the `/pro/` console, not the root password itself: keep a strong root password and key-only SSH.
- **Ultra-Fast Minified Console (`/pro/`):** `https://<ROUTER_IP>/pro/` (`Morgeek's i29 Pro`) — lightweight vanilla HTML/CSS/JS PWA (`sw.js`, minified via `tools/minify_pro.py --use-esbuild`, `92/92` wired RPCs, `1165` keys × 4 langs `EN/FR/DE/ES`, strict CSP `style-src 'self'`, `redirect_https=1`, smart AP reconnection banner & CSV telemetry export) served directly by `uhttpd` over `/ubus` JSON-RPC with Live SVG Hardware/RF Topology, Top Talkers Airtime chart, Live C Activity Feed, Guided 1-Click Wi-Fi Troubleshooter, plain-language actionable alert explanations, dark/light mode, RFC 6238 TOTP 2FA, Config Audit Log, secret-redacted UCI Config Drift viewer & custom clean baseline capture, 1-click L2 `ebtables` Client Pause, Federated Multi-AP Fleet monitor, WAV600 zero-drop CSA (`802.11h`) / zero-drop `nl80211` EU/FR TX Limit (`setTxPowerLimit` + `/etc/i29pro_txlimit`) / CPUfreq power profile (`setCpuProfile` + `/etc/i29pro_cpu.profile`) / `802.11v` steer / `802.11k` Neighbor Reports w/ Multi-AP Fleet auto-sync (`sync_fleet`) / Wi-Fi 6 / 160 MHz Client Audit / HE station inspector & per-client sparklines / Evil-Twin RF radar & RF Grade (`A+`–`D`), 4-step Setup Wizard, AP/Router mode switcher (CI/validation verified; live Router cutover untested), IPv6 dual-stack & `br-lan` config, Multi-PSK (`wpa_psk_file`), QVLAN/PVID Matrix Editor, `i29acme` DNS-01 TLS renewal, passive `.lan` client names, novice TX `% (dBm)` slider, `1h / 6h / 24h` history selector, per-client RF Health Score (`0–100`), GSWIP hardware MAC table (`ioctl()` direct), physical Reset button `< 3 s` selector, AP-mode kernel module RAM reclaim, 1-click `.tar.gz` config backup & symlink-safe restore, Guest/IoT secondary SSID wizard (hardened `guest` firewall zone), Wi-Fi/LED night schedules, Prometheus token manager, `ping`/`nslookup`/`iperf3`/`logread` (with steer DBG filter), `60 s` anti-lockout `configGuard`, and `S09i29-rollback` boot hook.
- **Native C `ubus` Telemetry Engine (`i29prod` v2.8.0):** Stripped MIPS32-BE ELF (`~1 MiB` RSS) running under `procd` with zero-fork `nl80211` station polling, 3-sensor thermal monitoring (`gPVT` SoC + `wlan0`/`wlan2` RF `gTemperature`), zero-fork sysfs `CPUfreq` MHz/governor metrics, VAP `bssid` exposure for Multi-AP `802.11k` fleet sync, live Intel PPA/MPEFW client bridge offload ratio (`bridge_hw_pct`) + session counters (`/proc/ppa/api/session`), Smart Homelab passive C Mini-NDR v2 (`ARP spoof` + BPF-filtered `Rogue DHCP` detector with single-DHCP false-positive suppression, `/etc/i29pro_dhcp_allow` & immediate webhook push in `i29-health-guard.sh`), zero-fork `live_events` network activity ring, startup hardware capability auto-detection, passive L2 `AF_PACKET` ARP learning, non-blocking Mini-SmokePing (gateway + `1.1.1.1`), adaptive active/idle polling (`2.5 s` / `10 s` active, `10 s` / `20 s` idle), a **24 h RAM ring buffer (`2,880 × 30 s`)**, and atomic `/tmp/i29prod.prom` updates; Lua `i29pro` handles write/admin operations and fallback.
- **Physical Button Short-Press (`luci-app-i29-pro/etc/rc.button/reset`) & AP RAM Reclaim (`tools/tune_ap_modules.sh`):** Preserves factory reset (`>= 8 s`, measured 2026-12-16) while mapping `< 3 s` presses to toggle stealth green LED (`led_stealth`, default) or Guest/IoT Wi-Fi (`guest_wifi`); `tune_ap_modules.sh --apply` cleanly unloads `16` unused AP-mode modules (`+264 KiB` live `MemAvailable`).
- **Hardening & ECDSA TLS (`tools/harden_pro.sh`, `tools/i29-health-guard.sh`):** Applies `sysctl` hardening (`/etc/sysctl.d/99-i29-pro.conf`), kernel `iptables` rate-limiting (`i29_ratelimit` on `:22` & `:80/:443`), switches `uhttpd` TLS to fast **ECDSA P-256**, removes legacy `check_ucloud_process.sh`, and runs the 5-minute cron self-healing & thermal/memory guard.
- **Classic LuCI Fallback:** `Status → i29 Pro Hardware` (`/cgi-bin/luci/admin/status/i29pro`), including a quick link to `/pro/`.
- **Prometheus + Grafana + Home Assistant:** Zero-Lua POSIX `/bin/sh` `https://<ROUTER_IP>/cgi-bin/metrics` (`44.7–62.8 ms`, fail-closed Bearer auth, `Content-Type: text/plain; version=0.0.4`). Import [`grafana/tenda-i29-pro-dashboard.json`](../../grafana/tenda-i29-pro-dashboard.json) or follow [`HOME_ASSISTANT.md`](../guides/HOME_ASSISTANT.md).
  ```yaml
  scrape_configs:
    - job_name: tenda_i29_pro
      scheme: https
      tls_config:
        insecure_skip_verify: true
      scrape_interval: 15s
      metrics_path: /cgi-bin/metrics
      authorization:
        type: Bearer
        credentials: "YOUR_METRICS_TOKEN"
      static_configs:
        - targets: ['<ROUTER_IP>']
  ```
- **Multi-SSID / VLAN Helper (`tools/setup_guest_iot_ssid.sh`):** Defaults to `--dry-run`, backs up `/etc/config/wireless` to `/root/factory_backup/`, and configures secondary slots (`radio0_1` 2.4 GHz or `radio1_1` 5 GHz) with client isolation (`isolate=1`) and optional VLAN tag without touching primary SSIDs (`radio0_0`/`radio1_0`):
  ```sh
  sh setup_guest_iot_ssid.sh --band 24g --ssid IoT_LAN --key '<WPA2Password>' --isolate 1 [--vlan 30] [--apply]
  ```

---

## 5. Alternative Clean Firmware Builder (`tools/build_pro_firmware.py`)

Measured `--analyze` output on `US_i29V1.0in_V1.0.0.8(1975)ORIG.bin`:
- **Invariants check:** PASS (`14` critical files + `dnsmasq` user)
- **Purged vendor bloat:** `217` files = **`3,494,295` B (`~3,412.4 KiB`)** uncompressed
- **Embedded Pro + LuCI + mbedtls + `i29-pro`:** `35` `.ipk`s (`1,155,702` B compressed after replacing redundant `libmbedtls12` with `i29acme`) + `8` files (`2.95 MiB` pre-Track-4 baseline uncompressed)
- **Net uncompressed delta:** **`-543,082` B** (est. `~8.47 MiB` SquashFS → **`~3.53 MiB` free `/overlay`** out of `12.00 MiB`)

- **Pre-baked clean `/rom` defaults:** Legal EU/FR zero-drop TX caps (`/etc/i29pro_txlimit`: `tx24=20`, `tx5=23`), `Balanced 600–800 MHz` CPUfreq (`/etc/i29pro_cpu.profile`), Material LuCI theme, `/ubus` + `/var/run/ubus/ubus.sock` in `/etc/config/uhttpd`, ECDSA P-256 HTTPS + `mbedtls 3.6.8` TLS 1.3, `i29-health-guard.sh --hw-only` on boot/hotplug, and verified via synthetic rebuild in CI (`tests/test_firmware_build.py`).

```sh
python3 tools/build_pro_firmware.py --analyze US_i29V1.0in_V1.0.0.8_ORIG.bin
# Set ROOT_PW >= 12 chars (or omit ROOT_PW to generate a random 16-char password printed once at build time)
# First build or download the MIPS32-BE i29prod binary to src/i29prod/i29prod.
ROOT_PW='<Strong12CharPassword>' python3 tools/build_pro_firmware.py --build US_i29V1.0in_V1.0.0.8_ORIG.bin i29_pro.bin --i29prod-bin src/i29prod/i29prod
# Note: i29_pro.bin passes static CRC/uImage/SquashFS + CI synthetic rebuild checks (tests/test_firmware_build.py + tools/verify_core.py); end-to-end flash on hardware is not yet tested
```

## Hardening applied to the maintainer's i29 (2026-12-16)

Two steps, at the maintainer's request. `harden_pro.sh` was **not** run as a whole: most of it was already in place, and it also rewrites cron, `rc.local` and the web server settings.

1. `/etc/shadow` and `/etc/shadow-` set to `0600` (they were `0775`).
2. The `i29-pro-ratelimit` block of `harden_pro.sh` installed in `/etc/firewall.user`. It adds two rules to the older one: SSH (22) and web (80, 443) are accepted only from `br-lan`.

A timer would have restored the old rules after four minutes without a confirmation from a new SSH session. Checked after: new SSH connection, `/pro/`, internet, DNS and the services. **The two LAN-only rules did not survive a reboot** (seen on 2026-12-17): at boot the firewall runs before `br-lan` exists, and the block skipped them. Fixed in the block the same day, and checked by a second reboot.

**What it protects:** today every active interface (both sockets and both Wi-Fi bands) is in `br-lan`, so nothing changes day to day. The rules matter once a guest network or the router mode adds another interface.

**IPv6, closed on 2026-12-17 (T31).** The rules are IPv4 only and the stock system has no `ip6tables`, so nothing may listen on IPv6. `uhttpd` never did. `dropbear` did: its init script now passes `-p 0.0.0.0:22` when no `Interface` is set. `verify_on_device.sh` checks ports 22, 80 and 443. The price: the i29 can no longer be reached over its IPv6 link-local address. [Report](HOSTAPD_IPV6_2026-12-17.md#2-ssh-over-ipv6-t31).
