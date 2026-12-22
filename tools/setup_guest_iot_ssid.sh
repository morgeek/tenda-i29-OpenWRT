#!/bin/sh
# Tenda's 4.9 system only, legacy since 2026-12-21: the Linux 6.12 image does not use this script.
# Safely configure a secondary isolated SSID (IoT / Guest) on Tenda i29 V1.0
# without touching primary slots radio0_0 / radio1_0.
#
# Usage:
#   sh setup_guest_iot_ssid.sh [--apply] [--band 24g|5g] --ssid NAME --key PASS [--isolate 0|1] [--vlan ID]
#   Default is --dry-run (prints UCI commands without applying).

set -e

APPLY=0
BAND="24g"
SSID=""
KEY=""
ISOLATE="1"
VLAN_ID=""

while [ $# -gt 0 ]; do
	case "$1" in
		--apply) APPLY=1; shift ;;
		--dry-run) APPLY=0; shift ;;
		--band) BAND="$2"; shift 2 ;;
		--ssid) SSID="$2"; shift 2 ;;
		--key) KEY="$2"; shift 2 ;;
		--isolate) ISOLATE="$2"; shift 2 ;;
		--vlan) VLAN_ID="$2"; shift 2 ;;
		*) echo "Unknown arg: $1" >&2; exit 1 ;;
	esac
done

[ -n "$SSID" ] || { echo "ERR: --ssid is required" >&2; exit 1; }
[ ${#KEY} -ge 8 ] || { echo "ERR: --key must be >= 8 characters (WPA2-PSK)" >&2; exit 1; }

if [ "$BAND" = "24g" ]; then
	SECTION="radio0_1"
elif [ "$BAND" = "5g" ]; then
	SECTION="radio1_1"
else
	echo "ERR: --band must be 24g or 5g" >&2
	exit 1
fi

echo "Target slot: wireless.$SECTION (never touches radio0_0 / radio1_0)"
echo "Mode       : $([ "$APPLY" = "1" ] && echo APPLY || echo DRY-RUN)"

CMDS="
uci set wireless.$SECTION.ssid='$SSID'
uci set wireless.$SECTION.encryption='psk2-aes'
uci set wireless.$SECTION.key='$KEY'
uci set wireless.$SECTION.isolate='$ISOLATE'
uci set wireless.$SECTION.disabled='0'
"
if [ -n "$VLAN_ID" ]; then
	CMDS="$CMDS
uci set wireless.$SECTION.vlanid='$VLAN_ID'
"
fi

echo "=== Planned UCI changes ==="
echo "$CMDS" | sed "s/key='.*'/key='***REDACTED***'/"

if [ "$APPLY" = "0" ]; then
	echo "Dry-run complete. Re-run with --apply on the router to activate."
	exit 0
fi

STAMP=$(date +%Y%m%d_%H%M%S)
mkdir -p /root/factory_backup
cp -p /etc/config/wireless "/root/factory_backup/wireless.pre_ssid_$STAMP.bak"

uci set "wireless.$SECTION.ssid=$SSID"
uci set "wireless.$SECTION.encryption=psk2-aes"
uci set "wireless.$SECTION.key=$KEY"
uci set "wireless.$SECTION.isolate=$ISOLATE"
uci set "wireless.$SECTION.disabled=0"
[ -n "$VLAN_ID" ] && uci set "wireless.$SECTION.vlanid=$VLAN_ID"
uci commit wireless

if [ -n "$VLAN_ID" ]; then
	echo "Note: VLAN tag $VLAN_ID set on wireless.$SECTION. Enable vlan.global.enable=1 & vlanlist via /etc/sh/qvlan.sh if trunking tagged traffic on eth1."
fi

/sbin/wifi reload
echo "Done. Backup saved to /root/factory_backup/wireless.pre_ssid_$STAMP.bak"
