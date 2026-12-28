# SPDX-License-Identifier: GPL-2.0-only
# OpenWrt package of the main system for the i29 with the boot guard. Copied to package/i29-bootstate/ by port/apply.sh,
# with i29-state, i29-confirm.init and the settings backup (i29-cfgbackup) in files/.
include $(TOPDIR)/rules.mk

PKG_NAME:=i29-bootstate
PKG_RELEASE:=2
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/i29-bootstate
  SECTION:=base
  CATEGORY:=Base system
  TITLE:=Boot attempts shared with the i29 boot guard, and a copy of the settings
  PKGARCH:=all
endef

define Package/i29-bootstate/description
 i29-state reads and adds boot records in the "bootstate" partition. i29-confirm tells the guard, two minutes after
 a boot, that the main system works; without it, the third boot starts the rescue system.
 i29-cfgbackup keeps a copy of the settings in the "cfgbackup" partition, outside /overlay, and brings it back at the
 first start of a main system written again from the rescue system.
endef

define Build/Compile
endef

define Package/i29-bootstate/install
	$(INSTALL_DIR) $(1)/usr/sbin $(1)/etc/init.d $(1)/etc/uci-defaults $(1)/lib/upgrade/keep.d
	echo /etc/.i29-restored > $(1)/lib/upgrade/keep.d/i29-bootstate
	$(INSTALL_BIN) ./files/i29-state $(1)/usr/sbin/i29-state
	$(INSTALL_BIN) ./files/i29-confirm.init $(1)/etc/init.d/i29-confirm
	$(INSTALL_BIN) ./files/i29-cfgbackup $(1)/usr/sbin/i29-cfgbackup
	$(INSTALL_BIN) ./files/i29-cfgbackup.init $(1)/etc/init.d/i29-cfgbackup
	$(INSTALL_BIN) ./files/10-i29-cfgbackup.uci-defaults $(1)/etc/uci-defaults/10-i29-cfgbackup
endef

$(eval $(call BuildPackage,i29-bootstate))
