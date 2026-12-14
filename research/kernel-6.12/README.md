# Tenda i29 V1.0 device tree for OpenWrt Linux 6.12 (xrx500 port) - FIRST DRAFT

File: `grx500_tenda_i29.dts`. Includes the port's `grx500.dtsi`; the SoC-level blocks
(DMA, GSWIP, datapath, UMT, reserved memory) are copied from the AX50 dts because they live
there, not in the dtsi. Source of truth for values: `docs/raw/2026-12-14/i29.dts` (stock 4.9 DT),
`dmesg_boot_full.txt`, `docs/HARDWARE_MAP.md`.

Status: syntax-checked only. `cpp` + `dtc` (Alpine, Linux 6.12 dt-bindings headers) compile it to a DTB
with no errors (3 pre-existing `interrupt_map` warnings from `grx500.dtsi`). Not booted, no bindings
check, no driver cross-check beyond reading the compatible strings.

## Coverage

| node | source | confidence |
|---|---|---|
| model / compatible `tenda,i29` | task, AX50 pattern | high |
| memory 128 MiB @ 0x20000000 | stock cmdline `mem=128M@512M` | high (size); 224 MiB untested |
| chosen stdout serial0 115200 | stock cmdline ttyLTQ0 | high |
| leds green gpio1 3, red gpio1 4 (active low) | stock `gpioled` | high (pins), medium (colour/role naming) |
| reset key gpio1 2 active low, KEY_RESTART | stock `gpio-keys-polled` (0x198) | high |
| SSC SPI node (0x16800000, IRQ 14/15/16, CS1, 25 MHz) | stock `spi@800000` | high (addr, IRQ), low (compatible, clocks, pinmux) |
| SPI NOR partitions | stock mtdparts cmdline | high |
| `firmware` partition with `denx,uimage` | proposal | low-medium |
| pcie0/pcie1 resets gpio1 11 / gpio1 29 and swap/shift | stock pcie nodes | high |
| gswip/datapath/dma/umt/reserved-memory | copied from AX50 | medium (same SoC, board-specific route tables unverified) |
| DSA ports: wan = port 1/phy1, lan = port 5/phy5 | HARDWARE_MAP.md | medium |
| usb, watchdog, thermal, SSO LED, swreset | not covered | n/a |

## Open points

1. **SSC compatible/binding.** Stock uses the out-of-tree `lantiq,spi-grx500`. Upstream
   `spi-lantiq-ssc.c` (CONFIG_SPI_LANTIQ_SSC=y is already in the port's config-6.12) matches
   `lantiq,ase-spi`, `lantiq,falcon-spi`, `lantiq,xrx100-spi`; the draft uses `lantiq,xrx100-spi`
   (same SSC IP as VR9). From memory of the driver (not verified here): it requires clocks `gate` and
   `freq` and IRQ names `spi_rx`/`spi_tx`/`spi_err` (set in the draft). The port has no GRX500 clock
   provider beyond the dummy/optional clocks of patch 064, so `devm_clk_get` may fail. Fix may be a
   small patch (fixed-clock or `clk_get` alias for `16800000.spi`). Also no pinctrl in the port: SPI
   pin muxing is assumed to be left by U-Boot.
2. **GPIO numbering.** Stock gpiochip numbering: bank0 (0xc00000, 32 pins) base 416, bank1 (0xc00100,
   30 pins) base 448. So gpio-450/451/452 = bank1 pins 2/3/4, gpio-459 = pin 11, gpio-477 = pin 29. In
   `grx500.dtsi` bank1 is `gpio1` (same as AX50 PCIe resets), so DT uses `&gpio1 N`; global numbers
   differ in 6.12 and must not be used. Verify the port's gpio driver pin order matches the stock one.
3. **Switch port map.** Only two sockets: port 1 (R, uplink, `wan`) and port 5 (L, PoE-in, `lan`).
   Ports 2-4 removed. Unknown whether the grx500 DSA/datapath drivers need all ports or the DQM/EQM route
   tables adjusted; possible GPHY mux between L and R is not modelled; `phy-mode` for port 1 copied from
   AX50 (`rgmii`) is a guess. Also check PHY firmware naming (stock `ltq_fw_PHY11G_IP_xRx5xx_A21.bin`
   vs the dtsi `lantiq/phy11g_ip_BE.bin`).
4. **PCIe resets.** Pins taken from stock, polarity ACTIVE_LOW as stock `reset-gpios` flag 1. The AX50
   port uses the same pins so the driver semantic matches; dual-PCI WAVE600 needs both RCs probed in
   the right order and the `wave600` driver to accept one chip on two RCs (not checked).
5. **Reserved memory.** CBM pools copied from AX50 (18 MiB + 8 MiB, dynamic placement). Stock boot log shows
   CBM at 0x25c00000 / 0x26e00000, inside 128 MiB, consistent. Wi-Fi/MPE reservations not modelled.
   Stock DT says 480 MiB, U-Boot says 224 MiB, kernel cmdline 128 MiB; real DRAM size unknown.
6. **Flash layout.** Task text said rootfs to end of flash; the stock cmdline shows rootfs 12 MiB at
   0x300000 and a 1 MiB `res` at 0xF00000, so the draft keeps `res` read-only. U-Boot reads exactly 2 MiB
   at 0x100000, so the OpenWrt uImage (lzma) must be <= 2 MiB; with `denx,uimage` mtdsplit the rootfs then
   starts right after the uImage (erase-block aligned), not at 0x300000. If U-Boot or the update scripts
   need the fixed layout, replace the `firmware` node with:
   `partition@100000 { label = "kernel"; reg = <0x100000 0x200000>; }` and
   `partition@300000 { label = "rootfs"; reg = <0x300000 0xc00000>; }`.
   Whether U-Boot accepts a plain OpenWrt uImage (stock image has a Tenda wrapper) is untested; the
   stock cmdline also passes `root=/dev/mtdblock6` which must be dropped/adapted.
7. Not covered: grx500 watchdog (stock `grx500wdt`, 5 s, RCU 0x10), thermal zone (passive 115 C,
   critical 125 C), SSO LED controller, USB (none described in HARDWARE_MAP), `ltq_swreset`.

## Building later

Add to `target/linux/lantiq/image/xrx500.mk` (the Device/NAND template of the AX50 does not apply: this
is SPI NOR; do not inherit `Device/NAND/xrx500`):

```make
define Device/tenda_i29
  DEVICE_VENDOR := Tenda
  DEVICE_MODEL := i29
  DEVICE_VARIANT := V1.0
  DEVICE_DTS := grx500_tenda_i29
  IMAGE_SIZE := 14336k
  KERNEL_LOADADDR := 0xa0020000
  KERNEL_ENTRY := 0xa0020000
  KERNEL := kernel-bin | append-dtb | lzma | uImage lzma
  KERNEL_INITRAMFS := kernel-bin | append-dtb | lzma | uImage lzma
  KERNEL_INITRAMFS_SUFFIX := -initramfs-kernel.bin
  IMAGES += sysupgrade.bin
  IMAGE/sysupgrade.bin := append-kernel | pad-to 64k | append-rootfs | pad-rootfs | append-metadata
  DEVICE_PACKAGES := kmod-wave600-wifi wpad-basic-openssl iw wireless-regdb
  SUPPORTED_DEVICES += tenda,i29
endef
TARGET_DEVICES += tenda_i29
```

The `IMAGES`/`IMAGE/sysupgrade.bin` lines are a proposal for a mtdsplit-style SPI NOR image (kernel and
rootfs in one blob); check against other `denx,uimage` boards and fix `pad-to`. Also add `FEATURES += squashfs`
handling for the subtarget (currently `nand ramdisk`).

RAM boot test over TFTP (no flash writes): build the initramfs image
(`CONFIG_TARGET_ROOTFS_INITRAMFS=y`), put `...-tenda_i29-initramfs-kernel.bin` on the TFTP server
(`serverip=192.168.1.66`, `ipaddr=192.168.1.1` per AGENTS.md), then at the U-Boot prompt `tftpboot` it to the
load address and `bootm` it. Exact U-Boot commands and load address are not yet verified for the i29.
Keep the `.bin` outside the repo (AGENTS.md ground rule 1).
