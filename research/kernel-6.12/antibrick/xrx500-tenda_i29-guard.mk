# Same router with the boot guard (antibrick/): the main system starts at 0x410000, may use the flash up to the settings backup (0xfe0000), and its
# kernel may be up to 4 MiB. Kept apart from xrx500-tenda_i29.mk; port/apply.sh appends both to the port and copies both .dts.
# Built by the research CI, which starts its kernel through the guard under the real U-Boot (test_main_image.py).
# i29-bootstate: i29-state and i29-confirm, without which the third boot would start the rescue system.
# The i29 is an access point behind the home router (maintainer, 2026-12-16): PPPoE (ppp) serves nothing here, and its space
# goes to /overlay, for /pro/ and its add-ons. dnsmasq and odhcpd stay (maintainer, 2026-12-17): small, and needed for a
# router mode; in access point mode their DHCP is off (uci-defaults 91-i29-access-point). The RAM test image keeps ppp.
# DEVICE_COMPAT_VERSION: LAYOUT_VERSION of antibrick/layout.h, then ".0". sysupgrade refuses an image with another first number.
define Device/tenda_i29-guard
  $(Device/tenda_i29)
  DEVICE_VARIANT := V1.0-guard
  DEVICE_DTS := grx500_tenda_i29-guard
  IMAGE_SIZE := 12096k
  DEVICE_PACKAGES += i29-bootstate -ppp -ppp-mod-pppoe
  SUPPORTED_DEVICES := tenda,i29-guard
  DEVICE_COMPAT_VERSION := 1.0
endef
TARGET_DEVICES += tenda_i29-guard
