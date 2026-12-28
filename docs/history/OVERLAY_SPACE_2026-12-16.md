# What fills `/overlay`, and what can go — 2026-12-16

> **History (2026-12-24):** the `/overlay` of Tenda's 4.9 system. The one of 6.12 is another partition with other files: do not remove anything there from this list. Current state: [STATUS.md](../STATUS.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Read-only inventory of the i29's flash overlay, made to answer the maintainer's question: what can be removed, without breaking
anything, so that the next version fits. Nothing was removed. Raw listings stay on the maintainer's Mac.

## 1. The overlay today

`df`: 3,072 KiB, **1,948 used, 1,124 free**. 302 regular files, 3,721 KiB raw, 1,417 KiB gzip. 21 whiteouts (the vendor services
disabled by the installer in `/etc/rc.d`, and seven consumed `uci-defaults`).

Nothing installed by the Pro installer is registered with `opkg` (it copies files), so origins were matched with the `.ipk` lists.
Raw size per origin (KiB, uncompressed):

| Origin | KiB | | Origin | KiB |
|---|---:|---|---|---:|
| `luci-app-i29-pro` | 659 | | `luci-mod-status` | 87 |
| `luci-base` | 469 | | `i29prod` | 66 |
| **`dnsmasq`** | **311** | | **`libcares`** | **65** |
| `libustream-ssl` | 292 | | `luci-app-firewall` | 60 |
| `dropbear` | 280 | | `luci-mod-system` | 55 |
| `liblua` | 174 | | `uhttpd` | 51 |
| `luci-theme-material` | 151 | | **`libev`** | **49** |
| `luci-mod-network` | 123 | | **`luci-theme-bootstrap`** | **47** |
| **`iperf3`** | **111** | | **`https-dns-proxy`** | **46** |
| `nixio` | 87 | | `rpcd` | 45 |

Usage facts on the router: AP mode (LAN static, no WAN interface). `dnsmasq` and `https-dns-proxy` disabled and stopped; `iperf3` not
running; no process maps `libcares` or `libev`; the LuCI theme in use is `material`; `i29acme` has no domain configured.

## 2. What can go

| Item | Saving (estimate) | What is lost |
|---|---:|---|
| `iperf3` | ~57 KiB | The "1-Shot iperf3" button. iperf3 can still be run from `/tmp` when needed |
| `https-dns-proxy` + `libcares` + `libev` | ~81 KiB | Encrypted DNS, disabled today. The two libraries are used by `https-dns-proxy` only |
| `dnsmasq` | ~175 KiB | Router mode of `/pro/` (DHCP/DNS). The Tenda ROM has no `dnsmasq` to fall back on |
| `luci-theme-bootstrap` | ~18 KiB | Nothing visible (`material` is in use). Optional |

Savings are the gzip size × the guard's JFFS2 factor; they are computed, not measured.

## 3. What must stay

| Item | Why |
|---|---|
| `libubus.so.20210603` | Mapped by `i29prod`, `rpcd` and `uhttpd`; `i29prod` 2.6.0 still needs it |
| `/etc/config_backups` | Referenced by the Tenda `wifi_check` program |
| `/etc/i29pro_baseline` | Used by the configuration drift view |
| `/etc/database` | Tenda database |
| `i29acme` | No domain set, but `/pro/` also uses it to read the certificate and to poll fleet peers |
| The 17 files identical to `/rom` | 13 KiB in all: not worth the risk |

Also out of any package: the old `libiwinfo.so` (71 KB) and `hardware.txt` (12 KB); the web stack upgrade replaces the first with a link.

## 4. Does the next version fit?

`overlay_guard.sh check` (version of this PR, run on the router in `/tmp`): the committed packages alone need **about 821 KiB**
(fits: 821 + 256 reserve ≤ 1,124). With the CI artifacts, without counting the same files twice: **about 1,379 KiB with `busybox`
1.37.0, about 965 KiB without it**. Remaining margin after the 256 KiB reserve, in KiB:

| Version | Nothing removed | Without iperf3 and encrypted DNS | Also without dnsmasq |
|---|---:|---:|---:|
| Everything except `busybox` | −97 | +40 | **+216** |
| Everything, `busybox` included | −511 | −374 | −198 |

- **The next version fits only without the new `busybox`, and comfortably only if `dnsmasq` goes too.** If router mode must be kept,
  the margin (+40 KiB) is too thin; the new `ca-bundle` (~149 KiB) would then have to wait as well.
- `busybox` 1.37.0 cannot fit as an overlay file whatever is removed. It belongs in a rebuilt image (Path C), not in Path A.
- Doubt on the factor: the guard counts 140 % of the gzip size; part of that may be JFFS2 overhead that `df` already deducts. A lower
  estimate (about 870 KiB for the full set) was made by hand but not verified. Until it is, the guard's figures above are the ones to use.

## 5. Before a real install (follow-ups)

1. Take the removed packages out of `packages/` (or out of the installer's list): otherwise `deploy_pro_stack.sh` installs them again.
2. Backup first, then remove their files, then install: the guard measures the free space at the start.
3. Hide the iperf3 button and, if `dnsmasq` goes, the router-mode switch in `/pro/`.
4. Done in this PR: the guard counted the Pro app and `i29prod` twice when the artifacts directory also held them (1,531 KiB shown,
   1,379 KiB real). A path given twice is now counted once.

**Decision (maintainer, 2026-12-16): this i29 stays an access point, router mode is not needed.** Done in this PR:
`dnsmasq`, `iperf3`, `https-dns-proxy`, `libcares` and `libev` moved to `packages/optional/`; `deploy_pro_stack.sh` installs them only
with `--with-optional`, and an upgrade without it removes the exact copies an earlier install left (configs kept); `startIperf3` and
`setDeviceMode router` answer with a clear error when the package is absent, and `/pro/` hides the iperf3 card and the router mode.
Path C still embeds them. `luci-theme-bootstrap` stays (18 KiB, LuCI's fallback theme).
