# SPDX-License-Identifier: GPL-2.0-only
# OpenWrt package of the /pro/ interface and its back end for the Linux 6.12 image. Copied to package/i29-pro/ by
# port/apply.sh, with the files chosen by pro/stage.sh in files/.
include $(TOPDIR)/rules.mk

PKG_NAME:=i29-pro
PKG_VERSION:=4.3.0
PKG_RELEASE:=1
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/i29-pro
  SECTION:=net
  CATEGORY:=Network
  TITLE:=i29 Pro web interface (/pro/)
  DEPENDS:=+lua +luci-lib-jsonc +luci-lib-nixio +rpcd +uhttpd +uhttpd-mod-ubus +px5g-mbedtls
  PKGARCH:=all
endef

define Package/i29-pro/description
 The /pro/ single page interface of the Tenda i29 and its rpcd plugin, which detects Linux 6.12 by itself.
endef

define Build/Compile
endef

define Package/i29-pro/install
	$(CP) ./files/. $(1)/
endef

$(eval $(call BuildPackage,i29-pro))
