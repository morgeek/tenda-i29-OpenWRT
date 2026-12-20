# SPDX-License-Identifier: GPL-2.0-only
# OpenWrt package of i29acme (ACME / Let's Encrypt client for /pro/ HTTPS) for Linux 6.12.
# Copied to package/i29-acme/ by port/apply.sh, with src/acme/i29acme.c in src/.
include $(TOPDIR)/rules.mk

PKG_NAME:=i29-acme
PKG_VERSION:=1.1.2
PKG_RELEASE:=1
PKG_LICENSE:=GPL-2.0-only
# The i29 has no MIPS16 instructions
PKG_BUILD_FLAGS:=no-mips16

include $(INCLUDE_DIR)/package.mk

define Package/i29-acme
  SECTION:=net
  CATEGORY:=Network
  TITLE:=i29 ACME HTTPS certificate client
  DEPENDS:=+libcurl +libmbedtls
endef

define Package/i29-acme/description
 Automated Let's Encrypt / ACME certificate issuance and renewal for the Tenda i29 /pro/ web console.
endef

define Build/Compile
	$(TARGET_CC) $(TARGET_CFLAGS) $(TARGET_CPPFLAGS) -std=gnu99 -Wall -Wextra -Werror \
		-ffunction-sections -fdata-sections -fstack-protector-strong \
		-o $(PKG_BUILD_DIR)/i29acme $(PKG_BUILD_DIR)/i29acme.c \
		$(TARGET_LDFLAGS) -Wl,--gc-sections -Wl,-z,relro,-z,now -lcurl -lmbedx509 -lmbedcrypto
endef

define Package/i29-acme/install
	$(INSTALL_DIR) $(1)/usr/sbin
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/i29acme $(1)/usr/sbin/i29acme
endef

$(eval $(call BuildPackage,i29-acme))
