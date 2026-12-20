## Summary
<!-- What changed and why? -->

## Track & Verification
- Target track: `fix/audit-p0` (Linux `6.12` / active dev) | `main` (backport `4.9.206` only)
- Proven where? (check all that apply)
  - [ ] Code / static analysis only
  - [ ] Unit tests / local syntax checks
  - [ ] Emulator (`emu_uboot*` / `emu_kernel_start.py`)
  - [ ] Virtual machine (`QEMU`)
  - [ ] Live Tenda i29 V1.0 hardware

## Safety Checklist
- [ ] No secrets, passwords, TOTP keys, tokens, serial numbers, or MAC addresses committed
- [ ] No vendor firmware `.bin`, RF calibration (`cal_wlan0.bin` / `PSD.bin`), or private backups committed
- [ ] Docs updated if hardware findings or procedures changed
