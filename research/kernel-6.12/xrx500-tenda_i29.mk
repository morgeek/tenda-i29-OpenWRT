
# Tenda i29 V1.0: research device for the community xrx500 / Linux 6.12 port (M7).
# Appended to target/linux/lantiq/image/xrx500.mk by .github/workflows/research-kernel-xrx500.yml.
# Never flashed. SPI NOR (64 KiB erase blocks), so Device/NAND is not inherited.
#
# Flash: 0x100000..0xF00000 = "firmware" (denx,uimage in grx500_tenda_i29.dts), 14 MiB.
# U-Boot's flash_flash reads a FIXED 2 MiB at 0x100000, so the uImage (kernel + DTB, lzma) must stay
# <= 2 MiB for a flash boot. The CI fails above that (config-i29-trim).
# RAM boot (TFTP, no flash write): the initramfs image, loaded at 0x84000000, not at loadaddr
# 0x80800000 (see docs/history/KERNEL_FEASIBILITY_G1.md: bootm tolerates an overlap and the image would
# unpack over itself).
# kmod-crypto-cmac: only for MaxLinear's driver (plan B, docs/history/WIFI_PLAN_B.md), whose mac80211 needs it; about 10 KiB.
# ethtool: negotiation of the sockets (partner, master or slave, EEE), to follow the drops of lan0.
# wifi-scripts: what netifd and hostapd start the Wi-Fi with. OpenWrt brings it with its own kmod-cfg80211; the driver of this port has
# cfg80211 inside, so nothing else asks for it.
# mini_snmpd: SNMP (F7b), 29 KB with its library. Its settings and start script are ours (files/): off, and no community.
# i29-acme: the state of the other i29s over HTTPS (F7) and Let's Encrypt, 19 KB: mbedTLS is there already.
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
  DEVICE_PACKAGES := kmod-wave600-wifi wifi-scripts wpad-mbedtls iw wireless-regdb kmod-nft-offload kmod-nft-bridge kmod-nft-netdev kmod-grx500-hwmon usteer i29-pro i29-mqttd iperf3 tc-tiny kmod-sched-cake kmod-sched-pie kmod-crypto-cmac ethtool ppp-mod-pppoe mini_snmpd i29-acme
  SUPPORTED_DEVICES += tenda,i29
endef
TARGET_DEVICES += tenda_i29
