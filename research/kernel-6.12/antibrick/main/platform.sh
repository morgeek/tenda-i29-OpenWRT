# SPDX-License-Identifier: GPL-2.0-only
# sysupgrade for the xrx500 port (copied to target/linux/lantiq/xrx500/base-files/lib/upgrade/ by port/apply.sh).
# Only the i29 with the boot guard: "firmware" is then 0x410000 to the end of the flash, and the guard starts what is
# written there. The factory layout (tenda,i29) must never be written from Linux; other boards of the port are not ours.
PART_NAME=firmware
REQUIRE_IMAGE_METADATA=1

# The i29's own Wi-Fi files (names of wave600-gen6b/firmware-i29.sha256). The images of the CI cannot hold them: they are Tenda's.
I29_WIFI_FILES="ap_ram_gen6b_wrx_600b_real_phy tx_sender_gen6b host_interface_gen6b host_interface_gen6b_dc_mode0 rx_handler_gen6b
	ProgModel_gen6b_Common ProgModel_gen6b_Ant_Tx ProgModel_gen6b_Ant_Rx PSD"

# sysupgrade reads this file, then has the image checked by another program that does not know its options: say here what will be
# kept. CONF_BACKUP_LIST is a variable of sysupgrade that it does not export: only sysupgrade itself comes in here.
if [ -n "${CONF_BACKUP_LIST:-}" ]; then
	if [ -n "${CONF_IMAGE:-}" ]; then
		I29_KEPT="archive $CONF_IMAGE"
	elif [ "${SAVE_CONFIG:-1}" = 0 ]; then
		I29_KEPT=nothing
	else
		I29_KEPT=list
		case "${SAVE_OVERLAY_PATH:-}" in
		/) I29_KEPT="$I29_KEPT -o" ;;
		/etc) I29_KEPT="$I29_KEPT -c" ;;
		esac
		[ "${SKIP_UNCHANGED:-0}" = 1 ] && I29_KEPT="$I29_KEPT -u"
		# An upgrade that keeps the settings keeps the Wi-Fi files too. Not a backup (-b, -l): they would fill the copy of the
		# settings, and they are Tenda's.
		[ "$CONF_BACKUP_LIST" = 0 ] && [ -z "${CONF_BACKUP:-}" ] &&
			sysupgrade_init_conffiles="${sysupgrade_init_conffiles:-} i29_keep_wifi"
	fi
	export I29_KEPT
fi

# The Wi-Fi files that this i29 has, all nine or none
i29_wifi_here() (
	for f in $I29_WIFI_FILES; do
		[ -s "/lib/firmware/$f.bin" ] || return 1
	done
	for f in $I29_WIFI_FILES; do
		echo "/lib/firmware/$f.bin"
	done
)

# Has tools/i29_wifi_fw.py put the files in this image?
i29_wifi_in_image() (
	meta=/tmp/i29-image.meta
	rm -f "$meta"
	fwtool -q -i "$meta" "$1" 2>/dev/null
	mark=$(jsonfilter -i "$meta" -e '@.i29_wifi_firmware' 2>/dev/null)
	rm -f "$meta"
	[ -n "$mark" ]
)

# Called by sysupgrade with its list of files to keep. Not when the image has its own: the old ones would hide them.
i29_keep_wifi() {
	i29_wifi_in_image "$IMAGE" || i29_wifi_here >> "$1"
	sort -u -o "$1" "$1"
}

# The files that the new system will find in its settings, one per line, without the first /
i29_kept_files() {
	case "${I29_KEPT:-}" in
	nothing) ;;
	archive\ *) tar -tzf "${I29_KEPT#archive }" 2>/dev/null ;;
	list*) i29_wifi_here; sysupgrade ${I29_KEPT#list} -l 2>/dev/null ;;	# options, one word each
	*) tar -tzf /tmp/sysupgrade.tgz 2>/dev/null ;;		# procd checks again just before it writes: the archive is made
	esac | sed 's,^\./,,; s,^/,,'
}

# Will the i29 have Wi-Fi with this image? Yes if the files are in it, or if they come with the settings.
i29_wifi_after() (	# in a subshell: its variables stay here
	i29_wifi_in_image "$1" && return 0
	i29_kept_files > /tmp/i29-kept
	for f in $I29_WIFI_FILES; do
		grep -qx "lib/firmware/$f\.bin" /tmp/i29-kept || { rm -f /tmp/i29-kept; return 1; }
	done
	rm -f /tmp/i29-kept
)

platform_check_image() {
	case "$(board_name)" in
	tenda,i29-guard)
		i29_wifi_after "$1" && return 0
		# /pro/ looks for the first line
		echo "i29: no Wi-Fi firmware in this image, nor in the settings that are kept: the i29 would have no Wi-Fi."
		echo "Complete the image on a computer (tools/i29_wifi_fw.py image), or give an archive with /lib/firmware/*.bin (-f)."
		echo "Without Wi-Fi on purpose: sysupgrade -F."
		return 1
		;;
	*) echo "sysupgrade: not supported on $(board_name)"; return 1 ;;
	esac
}

platform_do_upgrade() {
	case "$(board_name)" in
	tenda,i29-guard) default_do_upgrade "$1" ;;
	*) return 1 ;;
	esac
}
