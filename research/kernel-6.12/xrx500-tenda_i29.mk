
# Tenda i29 V1.0: research device for the community xrx500 / Linux 6.12 port (M7).
# Appended to target/linux/lantiq/image/xrx500.mk by .github/workflows/research-kernel-xrx500.yml.
# Never flashed. SPI NOR (64 KiB erase blocks), so Device/NAND is not inherited.
#
# Flash: 0x100000..0xF00000 = "firmware" (denx,uimage in grx500_tenda_i29.dts), 14 MiB.
# U-Boot's flash_flash reads a FIXED 2 MiB at 0x100000, so the uImage (kernel + DTB, lzma) must stay
# <= 2 MiB for a flash boot. The CI fails above that (config-i29-trim).
# RAM boot (TFTP, no flash write): the initramfs image, loaded at 0x84000000, not at loadaddr
# 0x80800000 (see docs/KERNEL_FEASIBILITY_G1.md: bootm tolerates an overlap and the image would
# unpack over itself).
define Device/tenda_i29
  DEVICE_VENDOR := Tenda
  DEVICE_MODEL := i29
  DEVICE_VARIANT := V1.0
  DEVICE_DTS := grx500_tenda_i29
  BLOCKSIZE := 64k
  IMAGE_SIZE := 14336k
  KERNEL_LOADADDR := 0xa0020000
  KERNEL_ENTRY := 0xa0020000
  KERNEL := kernel-bin | append-dtb | lzma | uImage lzma
  KERNEL_INITRAMFS := kernel-bin | append-dtb | lzma | uImage lzma
  IMAGES := sysupgrade.bin
  IMAGE/sysupgrade.bin := append-kernel | pad-to $$$$(BLOCKSIZE) | append-rootfs | pad-rootfs | \
	check-size | append-metadata
  DEVICE_PACKAGES := kmod-wave600-wifi wpad-basic-openssl iw wireless-regdb kmod-nft-offload
  SUPPORTED_DEVICES += tenda,i29
endef
TARGET_DEVICES += tenda_i29

# Same router with the boot guard (antibrick/): the main system starts at 0x410000, may use the rest of the flash, and its
# kernel may be up to 4 MiB. Not selected by the CI yet; its device tree is checked by antibrick/test_layout.py.
define Device/tenda_i29-guard
  $(Device/tenda_i29)
  DEVICE_VARIANT := V1.0 (boot guard)
  DEVICE_DTS := grx500_tenda_i29-guard
  IMAGE_SIZE := 12224k
  SUPPORTED_DEVICES := tenda,i29-guard
endef
TARGET_DEVICES += tenda_i29-guard
