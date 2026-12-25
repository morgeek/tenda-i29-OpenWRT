# SPDX-License-Identifier: GPL-2.0-only
# OpenWrt package of i29-mqttd, the MQTT 5 link from the i29 to Home Assistant (docs/reference/MQTT_HOME_ASSISTANT_SPEC.md),
# for the Linux 6.12 image only. Copied to package/i29-mqttd/ by port/apply.sh, with the C sources of src/i29-mqttd/
# in src/. libmosquitto-nossl comes from the "packages" feed (research-kernel-xrx500.yml installs it).
include $(TOPDIR)/rules.mk

PKG_NAME:=i29-mqttd
PKG_VERSION:=1.0.0
PKG_RELEASE:=1
PKG_LICENSE:=GPL-2.0-only
# The i29 has no MIPS16 instructions
PKG_BUILD_FLAGS:=no-mips16
# It listens to the network: at a random address (port/apply.sh)
PKG_ASLR_PIE_REGULAR:=1

include $(INCLUDE_DIR)/package.mk

define Package/i29-mqttd
  SECTION:=net
  CATEGORY:=Network
  TITLE:=i29 MQTT 5 link to Home Assistant
  DEPENDS:=+libmosquitto-nossl +libubus +libubox +libblobmsg-json +libuci +libjson-c
endef

define Package/i29-mqttd/description
 Publishes the state of the Tenda i29 (system, temperatures, LAN ports, Wi-Fi, clients, events) to a Home Assistant
 MQTT broker with MQTT discovery, and takes the commands that are switched on in /pro/. Off until set up in /pro/.
endef

define Package/i29-mqttd/conffiles
/etc/config/i29mqtt
endef

define Build/Compile
	$(TARGET_CC) $(TARGET_CFLAGS) $(TARGET_CPPFLAGS) -std=gnu99 -Wall -Wno-unused-result -Wno-format-truncation \
		-fstack-protector-strong -o $(PKG_BUILD_DIR)/i29-mqttd $(PKG_BUILD_DIR)/main.c $(PKG_BUILD_DIR)/core.c \
		$(TARGET_LDFLAGS) -Wl,-z,relro,-z,now -lmosquitto -lubus -lubox -lblobmsg_json -luci -ljson-c
endef

define Package/i29-mqttd/install
	$(INSTALL_DIR) $(1)/usr/sbin $(1)/etc/init.d $(1)/etc/config
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/i29-mqttd $(1)/usr/sbin/i29-mqttd
	$(INSTALL_BIN) ./files/i29-mqttd.init $(1)/etc/init.d/i29-mqttd
	$(INSTALL_CONF) ./files/i29mqtt.config $(1)/etc/config/i29mqtt
endef

$(eval $(call BuildPackage,i29-mqttd))
