# SPDX-License-Identifier: GPL-2.0-only
# sysupgrade for the xrx500 port (copied to target/linux/lantiq/xrx500/base-files/lib/upgrade/ by port/apply.sh).
# Only the i29 with the boot guard: "firmware" is then 0x410000 to the end of the flash, and the guard starts what is
# written there. The factory layout (tenda,i29) must never be written from Linux; other boards of the port are not ours.
PART_NAME=firmware
REQUIRE_IMAGE_METADATA=1

platform_check_image() {
	case "$(board_name)" in
	tenda,i29-guard) return 0 ;;
	*) echo "sysupgrade: not supported on $(board_name)"; return 1 ;;
	esac
}

platform_do_upgrade() {
	case "$(board_name)" in
	tenda,i29-guard) default_do_upgrade "$1" ;;
	*) return 1 ;;
	esac
}
