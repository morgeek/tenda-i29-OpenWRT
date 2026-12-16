# Same router with the boot guard (antibrick/): the main system starts at 0x410000, may use the rest of the flash, and its
# kernel may be up to 4 MiB. Kept apart from xrx500-tenda_i29.mk, which the CI appends to the port: this device also needs its own
# device tree in the port. Append both files and copy both .dts to use it. Checked by test_layout.py only, not built yet.
define Device/tenda_i29-guard
  $(Device/tenda_i29)
  DEVICE_VARIANT := V1.0-guard
  DEVICE_DTS := grx500_tenda_i29-guard
  IMAGE_SIZE := 12224k
  SUPPORTED_DEVICES := tenda,i29-guard
endef
TARGET_DEVICES += tenda_i29-guard
