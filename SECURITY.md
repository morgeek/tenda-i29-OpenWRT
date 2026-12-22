# Security Policy

## Scope

This project covers two tracks for the **Tenda i29 V1.0** (`GRX350/xrx500`, `Wi-Fi 6 Wave600`):
- **`main` and `fix/audit-p0` (`6.12`):** the full replacement system, based on OpenWrt `25.12` / Linux `6.12`. A test version, not a release.
- **`legacy-4.9` (`4.9.206`), no longer developed:** i29 Pro `/overlay` toolkit on top of stock Intel UGW `19.07.1`.

## Reporting a Vulnerability

Please report security issues privately using **GitHub Security Advisories** (`Security` tab → `Report a vulnerability`) rather than opening a public issue.

## What Never to Post Publicly

Never attach or paste:
- Root/Wi-Fi passwords, SSH private keys, TOTP secrets, or ACME/webhook/fleet tokens.
- Device-unique calibration dumps (`mtd4`, `cal_wlan0.bin`), serial numbers, PIN codes, or MAC addresses.
- Raw `/overlay` or `/etc` backups.
