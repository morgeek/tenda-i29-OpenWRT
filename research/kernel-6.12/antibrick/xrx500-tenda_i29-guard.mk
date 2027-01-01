# Same router with the boot guard (antibrick/): the main system starts at 0x410000, may use the flash up to the settings backup (0xfe0000), and its
# kernel may be up to 4 MiB. Kept apart from xrx500-tenda_i29.mk; port/apply.sh appends both to the port and copies both .dts.
# Built by the research CI, which starts its kernel through the guard under the real U-Boot (test_main_image.py).
# i29-bootstate: i29-state and i29-confirm, without which the third boot would start the rescue system.
# dnsmasq, odhcpd and PPPoE are for the router mode (F12); an access point has them off (uci-defaults 91-i29-access-point).
# DEVICE_COMPAT_VERSION: LAYOUT_VERSION of antibrick/layout.h, then ".0". sysupgrade refuses an image with another first number.
define Device/tenda_i29-guard
  $(Device/tenda_i29)
  DEVICE_VARIANT := V1.0-guard
  DEVICE_DTS := grx500_tenda_i29-guard
  IMAGE_SIZE := 12096k
  DEVICE_PACKAGES += i29-bootstate
  SUPPORTED_DEVICES := tenda,i29-guard
  DEVICE_COMPAT_VERSION := 1.0
endef
TARGET_DEVICES += tenda_i29-guard
