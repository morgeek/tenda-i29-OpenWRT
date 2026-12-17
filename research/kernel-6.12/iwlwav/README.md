# Plan B: MaxLinear's Wi-Fi driver on Linux 6.12, and the simulated chip

Why and what: [`docs/WIFI_PLAN_B.md`](../../../docs/WIFI_PLAN_B.md). Results: [`docs/WIFI_DRIVERS_VM_2026-12-18.md`](../../../docs/WIFI_DRIVERS_VM_2026-12-18.md).

| File | What |
|---|---|
| `0001-linux-6.12-grx500.patch` | On `github.com/maxlinear/iwlwav-dev` at `fca8470`: Linux 6.12, the GRX500 (registers without swapping, no `GFP_DMA`), `rx_buffers` parameter, `defconfig-i29` |
| `build.sh` | Builds `compat`, `cfg80211`, `mac80211`, `mtlkroot`, `mtlk` against a built port. Needs `CONFIG_CRYPTO_CMAC` in the kernel (`kmod-crypto-cmac`). Run by the Research CI, which puts the modules in its artifact, folder `wifi-plan-b/` |
| `firmware-maxlinear.sha256` | The four firmware files that go with this driver. Names and checksums only |
| `vm/wave600b.c` | A WAV600 B0 for QEMU 8.2: registers, firmware stand-in, simulated client. Both firmware interfaces (`WAVE_FW=i29` for `wave600_wifi`) |
| `vm/gen_msgs.py` | Message names and numbers of both generations, for `wave600b.c` |
| `vm/config-malta-wave`, `-release`, `-smp` | Test kernels for QEMU's Malta: with checks (lockdep, DMA debug, SLUB), without, several processors (does not start, see the results) |
| `vm/no_switch.c` | Lets `wave600_wifi` load without the GRX500 switch driver |

## A trial from RAM with plan B

1. The RAM image and the artifact of the **same** Research CI run (`gh run download <id> -n xrx500-6.12-i29-trim-research`).
2. MaxLinear's firmware, **on your computer, never in Git** (cloning it accepts MaxLinear's licence; the maintainer did on 2026-12-17):
   `git clone https://github.com/maxlinear/wave_fw_bin && git -C wave_fw_bin checkout 'wlan_7.2.300@r1044+a+233+a+37-78e07d'`
3. `python3 tools/i29_wifi_fw.py initrd US_i29V1.0in_V1.0.0.8_ORIG.bin ~/i29-tftp/i29-wifi-b.cpio --maxlinear wave_fw_bin --modules <artifact>/out/wifi-plan-b`
4. Same commands as for `i29-wifi.cpio` in [`docs/UART_RAM_BOOT.md`](../../../docs/UART_RAM_BOOT.md), with `i29-wifi-b.cpio`.

## The virtual machine, by hand

The lead's runs (to be turned into a CI job, task T43):

1. QEMU 8.2.2 sources, `wave600b.c` and `wave600b_msgs.h` in `hw/net/`, one line in `hw/net/meson.build`:
   `system_ss.add(when: 'CONFIG_PCI', if_true: files('wave600b.c'))`; `configure --target-list=mips-softmmu`.
2. A copy of the port's kernel tree, configured with `antibrick/rescue/config-malta-test`, `config-malta-systems`, then
   `vm/config-malta-wave` (and `-release` to measure). `vmlinux` is the kernel of QEMU.
3. The driver against it: `build.sh`'s steps with `KLIB_BUILD` = that tree and `KCFLAGS=-DCONFIG_SOC_GRX500`.
   Plan A: `make -C <tree> M=<wave600 sources with patches 0001-0004 + vm/no_switch.c>`.
4. The root file system of the 6.12 image (`build_dir/.../target-dir-*`), the modules, dummy firmware files with the right
   names and sizes, the i29's `PSD.bin` and `ProgModel_gen6b_*` (from the factory file, never in Git), a synthetic
   `cal_wlan0.bin` (`tests/test_wav600_cal_check.py`), `wifi-scripts/apply.sh` on it, `/etc/modules.d/60-wave600-wifi`
   listing the modules to load.
5. `qemu-system-mips -M malta -cpu 24KEc -m 128 -kernel vmlinux -initrd root.cpio.gz -append "console=ttyS0 rdinit=/sbin/init ethaddr=50:2b:73:00:00:f8" -net none -device wave600b -device wave600b,aux=on`
   with `WAVE_LOG=wave.log`, `WAVE_STA="Invites;2/Maison:motdepasse;5/Maison:motdepasse;Bureau:motdepasse"`, and
   `WAVE_FW=i29` for plan A. A script started by `/etc/rc.d` sets the networks with `uci` and `wifi up`.
6. Pass: `station: end of the list, 4 network(s) joined` and no `BAD` in `wave.log`.
