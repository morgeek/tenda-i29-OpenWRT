# Same router with the boot guard (antibrick/): the main system starts at 0x410000, may use the rest of the flash, and its
# kernel may be up to 4 MiB. Kept apart from xrx500-tenda_i29.mk; port/apply.sh appends both to the port and copies both .dts.
# Built by the research CI, which starts its kernel through the guard under the real U-Boot (test_main_image.py).
# i29-bootstate: i29-state and i29-confirm, without which the third boot would start the rescue system.
# The i29 is an access point behind the home router (maintainer, 2026-12-16 and 2026-12-17): the router packages of OpenWrt's
# default set serve nothing here, and the space goes to /overlay, for /pro/ and its add-ons. No DHCP or DNS server (dnsmasq,
# odhcpd), no PPPoE (ppp). The i29's own lookups go to the DNS servers its DHCP lease gives (/etc/init.d/boot links
# /tmp/resolv.conf to resolv.conf.auto). The RAM test image (tenda_i29) keeps them: it serves an address to a PC on a direct cable.
define Device/tenda_i29-guard
  $(Device/tenda_i29)
  DEVICE_VARIANT := V1.0-guard
  DEVICE_DTS := grx500_tenda_i29-guard
  IMAGE_SIZE := 12224k
  DEVICE_PACKAGES += i29-bootstate -dnsmasq -odhcpd-ipv6only -ppp -ppp-mod-pppoe
  SUPPORTED_DEVICES := tenda,i29-guard
endef
TARGET_DEVICES += tenda_i29-guard
