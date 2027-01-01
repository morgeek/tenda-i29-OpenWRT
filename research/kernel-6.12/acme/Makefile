# SPDX-License-Identifier: GPL-2.0-only
# OpenWrt package of i29acme (src/acme/i29acme.c), for the Linux 6.12 image: the reader of the other i29s (F7, peer-get), the
# fingerprint of the certificate, and the client of Let's Encrypt. Copied to package/i29-acme/ by port/apply.sh.
# It links with the mbedTLS 3.6 that the web server and hostapd already bring, and with nothing else.
include $(TOPDIR)/rules.mk

PKG_NAME:=i29-acme
PKG_VERSION:=1.2.0
PKG_RELEASE:=1
PKG_LICENSE:=GPL-2.0-only
# The i29 has no MIPS16 instructions
PKG_BUILD_FLAGS:=no-mips16
# It reads what comes from the network: at a random address (port/apply.sh)
PKG_ASLR_PIE_REGULAR:=1

include $(INCLUDE_DIR)/package.mk

define Package/i29-acme
  SECTION:=net
  CATEGORY:=Network
  TITLE:=i29 fleet reader and certificate client
  DEPENDS:=+libmbedtls +ca-bundle
endef

define Package/i29-acme/description
 Reads the state of another i29 over HTTPS, whose key must be the one that the owner has typed, and asks Let's Encrypt for a
 certificate by DNS. Nothing runs by itself: /pro/ calls it.
endef

define Build/Compile
	$(TARGET_CC) $(TARGET_CFLAGS) $(TARGET_CPPFLAGS) -std=gnu99 -Wall -Wno-format-truncation -ffunction-sections -fdata-sections \
		-fstack-protector-strong -o $(PKG_BUILD_DIR)/i29acme $(PKG_BUILD_DIR)/i29acme.c \
		$(TARGET_LDFLAGS) -Wl,--gc-sections -Wl,-z,relro,-z,now -lmbedtls -lmbedx509 -lmbedcrypto
endef

define Package/i29-acme/install
	$(INSTALL_DIR) $(1)/usr/sbin
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/i29acme $(1)/usr/sbin/i29acme
endef

$(eval $(call BuildPackage,i29-acme))
