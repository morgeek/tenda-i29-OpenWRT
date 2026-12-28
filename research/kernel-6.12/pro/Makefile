# SPDX-License-Identifier: GPL-2.0-only
# OpenWrt package of the /pro/ interface and its back end for the Linux 6.12 image. Copied to package/i29-pro/ by
# port/apply.sh, with the files chosen by pro/stage.sh in files/ and the source of i29prod in src/.
include $(TOPDIR)/rules.mk

PKG_NAME:=i29-pro
PKG_VERSION:=4.3.0
PKG_RELEASE:=1
PKG_LICENSE:=GPL-2.0-only
# The i29 has no MIPS16 instructions
PKG_BUILD_FLAGS:=no-mips16
# It listens to the network: at a random address (port/apply.sh)
PKG_ASLR_PIE_REGULAR:=1

include $(INCLUDE_DIR)/package.mk

define Package/i29-pro
  SECTION:=net
  CATEGORY:=Network
  TITLE:=i29 Pro web interface (/pro/)
  DEPENDS:=+lua +luci-lib-jsonc +luci-lib-nixio +rpcd +uhttpd +uhttpd-mod-ubus +px5g-mbedtls +libubox +libubus
endef

define Package/i29-pro/description
 The /pro/ single page interface of the Tenda i29, its rpcd plugin and its telemetry service i29prod. Both detect Linux 6.12.
endef

define Package/i29-pro/conffiles
/etc/config/vlan
endef

define Build/Compile
	$(TARGET_CC) $(TARGET_CFLAGS) $(TARGET_CPPFLAGS) -std=gnu99 -Wall -Wno-unused-result \
		-o $(PKG_BUILD_DIR)/i29prod $(PKG_BUILD_DIR)/i29prod.c $(TARGET_LDFLAGS) -lubus -lubox
endef

define Package/i29-pro/install
	$(CP) ./files/. $(1)/
	$(INSTALL_DIR) $(1)/usr/sbin
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/i29prod $(1)/usr/sbin/i29prod
endef

$(eval $(call BuildPackage,i29-pro))
