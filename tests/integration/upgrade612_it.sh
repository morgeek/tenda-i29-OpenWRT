#!/bin/sh
# An image that would leave the i29 without Wi-Fi is refused: by OpenWrt 25.12's own sysupgrade, by the check that procd makes again
# just before it writes, and by /pro/. In a throwaway container (needs the network for apk):
#   docker run --rm -v "$PWD:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh /src/tests/integration/upgrade612_it.sh [IMAGE]
# IMAGE: an image made by "tools/i29_wifi_fw.py image", to be accepted as well. Nothing is written: only checks (-T) are run.
SRC=${I29_REPO_ROOT:-/src}
fail=0
ok() { echo "  ok   $*"; }
ko() { echo "  FAIL $*"; fail=1; }
mkdir -p /var/lock /var/run /tmp/sysinfo /tmp/t/lib/firmware; cd /tmp || exit 1
echo tenda,i29-guard > /tmp/sysinfo/board_name
cp "$SRC/research/kernel-6.12/antibrick/main/platform.sh" /lib/upgrade/platform.sh
NAMES=$(sed -n 's/^[0-9a-f]\{64\}  //p' "$SRC/research/kernel-6.12/wave600-gen6b/firmware-i29.sha256")
[ "$(echo "$NAMES" | wc -l)" = 9 ] || ko "nine names expected: $NAMES"

image() { # FILE BOARD [more JSON]
	head -c 4400000 /dev/urandom > "$1"
	echo "{ \"metadata_version\": \"1.1\", \"compat_version\": \"1.0\", \"supported_devices\": [\"$2\"]${3:-} }" > /tmp/meta.json
	fwtool -I /tmp/meta.json "$1"
}
image raw.bin tenda,i29-guard
image marked.bin tenda,i29-guard ', "i29_wifi_firmware": "V1.0.0.8"'
image other.bin tplink,ax50 ', "i29_wifi_firmware": "V1.0.0.8"'
for n in $NAMES; do echo "$n" > "/tmp/t/lib/firmware/$n"; done
tar -czf all.tgz -C /tmp/t lib
tar -czf dot.tgz -C /tmp/t ./lib
rm /tmp/t/lib/firmware/rx_handler_gen6b.bin; tar -czf eight.tgz -C /tmp/t lib
tar -czf none.tgz -C / etc/config

try() { # yes|no WHAT OPTIONS...
	want=$1 what=$2; shift 2
	out=$(sysupgrade "$@" 2>&1); rc=$?
	if [ "$want" = yes ]; then [ $rc = 0 ] && ok "$what: accepted" || ko "$what: refused: $out"
	else
		[ $rc != 0 ] || { ko "$what: accepted"; return; }
		case $out in *"$want"*) ok "$what: refused, and says why" ;; *) ko "$what: refused for another reason: $out" ;; esac
	fi
}
W="no Wi-Fi firmware in this image"
echo "=== sysupgrade"
try "$W" "an image of the CI" -T raw.bin
try "$W" "the same without the settings" -T -n raw.bin
try yes "the same with -F" -T -F raw.bin
try yes "an image with the i29's files" -T marked.bin
try yes "the same without the settings" -T -n marked.bin
try "not supported" "the image of another router, whatever it says" -T other.bin
[ -z "${1:-}" ] || { cp "$1" /tmp/real.bin; try yes "the result of tools/i29_wifi_fw.py" -T -n real.bin; }
try yes "an image of the CI, with an archive that holds the nine files" -T -f all.tgz raw.bin
try yes "the same, with names that start with ./" -T -f dot.tgz raw.bin
try "$W" "an archive with eight of them" -T -f eight.tgz raw.bin
try "$W" "an archive with the settings alone, right after a good one" -T -f none.tgz raw.bin
for n in $NAMES; do echo "$n" > "/lib/firmware/$n"; done
try yes "the files on the i29: an upgrade keeps them" -T raw.bin
try yes "the same with -u and -k" -T -u -k raw.bin
try "$W" "the same, when nothing is kept" -T -n raw.bin
try "$W" "the same, with an archive that does not have them" -T -f none.tgz raw.bin
[ "$(sysupgrade -l | grep -c lib/firmware)" = 0 ] && ok "not in the list of a backup" || ko "in sysupgrade -l"
sysupgrade -q -b /tmp/b.tgz && ! tar -tzf /tmp/b.tgz | grep -q lib/firmware && ok "nor in a backup" || ko "in sysupgrade -b"

echo "=== the archive that an upgrade makes (procd is replaced: nothing is written)"
mv /bin/ubus /bin/ubus.real; printf '#!/bin/sh\necho "$*" > /tmp/procd-call\n' > /bin/ubus; chmod +x /bin/ubus
made() { # WHAT NUMBER OPTIONS... IMAGE
	what=$1 want=$2; shift 2
	rm -f /tmp/sysupgrade.tgz /tmp/procd-call; sysupgrade "$@" >/tmp/made.log 2>&1
	n=$(tar -tzf /tmp/sysupgrade.tgz 2>/dev/null | grep -c '^lib/firmware/.*bin$')
	[ -s /tmp/procd-call ] && [ "$n" = "$want" ] && tar -tzf /tmp/sysupgrade.tgz | grep -q '^etc/config/' && ok "$what" || ko "$what: $n files, $(cat /tmp/made.log)"
}
made "an image of the CI: the settings and the nine files" 9 raw.bin
made "the same with -u: the new image does not have them" 9 -u raw.bin
made "an image with its own: the settings alone, so that the old files do not hide the new ones" 0 marked.bin
rm -f /tmp/sysupgrade.tgz; cp all.tgz /tmp/given.tgz; made2=$(sysupgrade -f /tmp/given.tgz raw.bin >/dev/null 2>&1; tar -tzf /tmp/sysupgrade.tgz | grep -c 'bin$')
[ "$made2" = 9 ] && ok "an archive given with -f goes in as it is" || ko "-f: $made2"
mv /bin/ubus.real /bin/ubus; rm -f /tmp/sysupgrade.tgz
rm "/lib/firmware/PSD.bin"
try "$W" "one of the nine files missing" -T raw.bin
for n in $NAMES; do rm -f "/lib/firmware/$n"; done

echo "=== the second check, the one of procd, which does not know the options"
again() { unset I29_KEPT; /usr/libexec/validate_firmware_image "$1" 2>/dev/null | jsonfilter -e '@.valid'; }
rm -f /tmp/sysupgrade.tgz
[ "$(again raw.bin)" = false ] && ok "no archive: refused" || ko "no archive: $(again raw.bin)"
[ "$(again marked.bin)" = true ] && ok "an image with the i29's files: accepted" || ko "marked: $(again marked.bin)"
cp all.tgz /tmp/sysupgrade.tgz
[ "$(again raw.bin)" = true ] && ok "the archive holds the nine files: accepted" || ko "with the archive: $(again raw.bin)"
cp none.tgz /tmp/sysupgrade.tgz
[ "$(again raw.bin)" = false ] && ok "the archive has only settings: refused" || ko "settings only: $(again raw.bin)"
rm -f /tmp/sysupgrade.tgz

echo "=== /pro/"
mkdir -p /tmp/apk-cache
ok_apk=0
for try in 1 2 3 4; do
	if [ "$try" -eq 2 ]; then
		for r in /etc/apk/repositories /etc/apk/repositories.d/*.list; do
			[ -f "$r" ] && sed -i 's|https://downloads\.openwrt\.org|https://ftp.halifax.rwth-aachen.de/openwrt|g' "$r"
		done
	fi
	if { apk update && apk add --cache-dir /tmp/apk-cache lua luci-lib-jsonc luci-lib-nixio; } >/tmp/apk.log 2>&1; then
		ok_apk=1; break
	fi
	[ "$try" -lt 4 ] && sleep $((try * 5))
done
[ "$ok_apk" = 1 ] || { ko "apk: $(tail -n 2 /tmp/apk.log)"; exit 1; }
rm -rf /tmp/stage; sh "$SRC/research/kernel-6.12/pro/stage.sh" "$SRC" /tmp/stage >/dev/null && cp -a /tmp/stage/. /
# What /pro/ writes outside /etc/config is kept: 2FA, webhook, list of the Wi-Fi keys per device
for f in /etc/i29pro_totp.secret /etc/i29pro_webhook.url /etc/hostapd.psk.radio1_0; do echo x > "$f"; done
kept=$(sysupgrade -l); miss=
for f in /etc/i29pro_totp.secret /etc/i29pro_webhook.url /etc/hostapd.psk.radio1_0 /etc/crontabs/root /etc/config/network; do
	[ ! -f "$f" ] || echo "$kept" | grep -qx "$f" || miss="$miss $f"
done
[ -z "$miss" ] && ok "an upgrade keeps the files of /pro/, the Wi-Fi keys per device too" || ko "lost by an upgrade:$miss"
rm -f /etc/i29pro_totp.secret /etc/i29pro_webhook.url /etc/hostapd.psk.radio1_0
page() { R=$(echo "$2" | lua /usr/libexec/rpcd/i29pro call "$1" 2>&1); }
cp raw.bin /tmp/i29_fw_upload.bin; page checkFirmwareImage '{}'
case $R in *'"reason":"no_wifi"'*) case $R in *'"ok":false'*) ok "an image of the CI: refused, with the reason that the page translates" ;; *) ko "$R" ;; esac ;; *) ko "check: $R" ;; esac
SHA=$(sha256sum raw.bin | cut -d ' ' -f 1)
page applyFirmwareUpgrade "{\"confirm\":\"FLASH_FIRMWARE\",\"sha256\":\"$SHA\",\"keep_config\":true}"
case $R in *'"ok":false'*'no_wifi'*|*no_wifi*'"ok":false'*) ok "and not installed if the page asks for it all the same" ;; *) ko "apply: $R" ;; esac
cp marked.bin /tmp/i29_fw_upload.bin; page checkFirmwareImage '{}'
case $R in *'"ok":true'*) ok "an image with the i29's files: accepted" ;; *) ko "check: $R" ;; esac
# Kept with the settings, then the settings dropped: only the second check can know
for n in $NAMES; do echo "$n" > "/lib/firmware/$n"; done
cp raw.bin /tmp/i29_fw_upload.bin; page checkFirmwareImage '{}'
case $R in *'"ok":true'*) ok "an image of the CI, on an i29 that has the files: accepted" ;; *) ko "check: $R" ;; esac
page applyFirmwareUpgrade "{\"confirm\":\"FLASH_FIRMWARE\",\"sha256\":\"$SHA\",\"keep_config\":false}"
case $R in *no_wifi*) ok "and refused when the page is told to drop the settings" ;; *) ko "apply without settings: $R" ;; esac

echo "=== an upgrade that stops after it was accepted (A50)"
real=$(command -v sysupgrade); mv "$real" "$real.real"
printf '#!/bin/sh\ncase " $* " in *" -T "*) exec %s.real "$@" ;; esac\necho "Failed to write the archive"; exit 3\n' "$real" > "$real"; chmod +x "$real"
stops() {
	cp marked.bin /tmp/i29_fw_upload.bin; SHA=$(sha256sum marked.bin | cut -d ' ' -f 1)
	page applyFirmwareUpgrade "{\"confirm\":\"FLASH_FIRMWARE\",\"sha256\":\"$SHA\",\"keep_config\":true}"
	case $R in *'"ok":true'*) ;; *) ko "$1: not started: $R"; return ;; esac
	page getFirmwareUpgrade '{}'
	case $R in *'"running":true'*) ok "$1: it runs" ;; *) ko "$1: $R" ;; esac
	i=0; while [ -e /tmp/i29_fw_upgrading ] && [ $i -lt 20 ]; do sleep 1; i=$((i + 1)); done
	page getFirmwareUpgrade '{}'
	case $R in *'"running":true'*) ko "$1: still running" ;; *'Failed to write the archive'*) ok "$1: it has stopped, and why" ;; *) ko "$1: $R" ;; esac
	[ ! -e /tmp/i29_fw_apply.bin ] && ok "$1: the image is no longer in memory" || ko "$1: $(ls -l /tmp/i29_fw_apply.bin)"
}
stops "the first time"
stops "tried again"
# When all goes well sysupgrade ends with an error too: procd never answers it, it becomes "upgraded" (T267)
mkdir -p /tmp/proc/1; echo upgraded > /tmp/proc/1/comm; export I29_PROC=/tmp/proc
cp marked.bin /tmp/i29_fw_upload.bin; page applyFirmwareUpgrade "{\"confirm\":\"FLASH_FIRMWARE\",\"sha256\":\"$SHA\",\"keep_config\":true}"; sleep 6
cmp -s marked.bin /tmp/i29_fw_apply.bin && ok "an upgrade that goes on keeps the image it is about to write" || ko "the image is gone before it is written"
page getFirmwareUpgrade '{}'
case $R in *'"running":true'*) ok "and it is not told as stopped" ;; *) ko "an upgrade that goes on: $R" ;; esac
rm -rf /tmp/proc /tmp/i29_fw_apply.bin /tmp/i29_fw_upgrading /tmp/i29_upgrade.log; unset I29_PROC
mv "$real.real" "$real"

echo "=== the system that runs, downloaded as a file from /pro/: the way back from the next update (T260)"
mkdir -p /tmp/flash /tmp/bin /rom/etc /rom/lib/upgrade /rom/lib/firmware /rom/usr/share/i29-pro
cp /etc/openwrt_release /rom/etc/; cp /lib/upgrade/platform.sh /rom/lib/upgrade/; echo 0123456789abcdef > /rom/usr/share/i29-pro/commit
. /etc/openwrt_release
printf 'dev:    size   erasesize  name\nmtd2: 00010000 00010000 "guard"\nmtd5: 00800000 00010000 "firmware"\n' > /tmp/mtd
{ head -c 32 /dev/zero; printf 'i29 boot guard'; } > /tmp/flash/mtd2
printf '#!/bin/sh\n[ ! -e /tmp/denied ] && echo "{ \\"access\\": true }" || echo "{ \\"access\\": false }"\n' > /tmp/bin/ubus
for x in i29-state i29-cfgbackup; do printf '#!/bin/sh\nexit 0\n' > /tmp/bin/$x; done
chmod +x /tmp/bin/*
le() { printf "\\$(printf %03o $(($1 & 255)))\\$(printf %03o $(($1 >> 8 & 255)))\\$(printf %03o $(($1 >> 16 & 255)))\\$(printf %03o $(($1 >> 24 & 255)))"; }
be() { printf "\\$(printf %03o $(($1 >> 24 & 255)))\\$(printf %03o $(($1 >> 16 & 255)))\\$(printf %03o $(($1 >> 8 & 255)))\\$(printf %03o $(($1 & 255)))"; }
fill() { n=$(wc -c < "$1"); head -c $(((65536 - n % 65536) % 65536)) /dev/zero | tr '\0' "$2" >> "$1"; }
V="\"dist\": \"OpenWrt\", \"version\": \"$DISTRIB_RELEASE\", \"revision\": \"$DISTRIB_REVISION\", \"target\": \"$DISTRIB_TARGET\", \"board\": \"tenda_i29-guard\""
printf '%s\n' "{  \"metadata_version\": \"1.1\", \"compat_version\": \"1.0\",   \"supported_devices\":[\"tenda,i29-guard\"], \"version\": { $V } }" > /tmp/meta.ci
printf '%s' "{\"metadata_version\": \"1.1\", \"compat_version\": \"1.0\", \"supported_devices\": [\"tenda,i29-guard\"], \"version\": {$V}, \"i29_wifi_firmware\": \"V1.0.0.8\"}" > /tmp/meta.wifi
installed() { # KERNEL_BYTES ROOT_BYTES META: an image as the CI makes it, then the flash once it has started: /overlay after the root
	{ printf '\047\005\031\126\0\0\0\0\0\0\0\0'; be "$1"; head -c 48 /dev/urandom; head -c "$1" /dev/urandom; } > sys.bin; fill sys.bin '\0'
	{ printf 'hsqs'; head -c 36 /dev/urandom; le "$2"; printf '\0\0\0\0'; head -c $(($2 - 48)) /dev/urandom; } >> sys.bin; fill sys.bin '\377'
	N=$(wc -c < sys.bin); printf '\336\255\300\336' >> sys.bin; fwtool -I "$3" sys.bin
	{ head -c "$N" sys.bin; head -c $((8388608 - N)) /dev/urandom; } > /tmp/flash/mtd5
}
sid=0123456789abcdef0123456789abcdef
download() { # [METHOD] [HEADER]: head.txt, got.bin
	env PATH="/tmp/bin:$PATH" I29_PROC_MTD=/tmp/mtd I29_DEV=/tmp/flash REQUEST_METHOD="${1:-POST}" HTTP_AUTHORIZATION="${2-Bearer $sid}" sh /www/cgi-bin/fw-download > answer.bin
	n=$(awk 'BEGIN { RS = "\r\n" } { n += length($0) + 2 } $0 == "" { print n; exit }' answer.bin)
	head -c "$n" answer.bin | tr -d '\r' > head.txt; tail -c +$((n + 1)) answer.bin > got.bin
}
field() { sed -n "s/^$1: //p" head.txt; }
same() { # WHAT
	download
	cmp sys.bin got.bin >/dev/null 2>&1 && ok "$1: the file is the image that was installed, byte for byte ($(wc -c < got.bin))" || ko "$1: $(cmp sys.bin got.bin 2>&1) $(cat head.txt)"
	[ "$(field X-Image-Sha256)" = "$(sha256sum got.bin | cut -d ' ' -f 1)" ] && [ "$(field Content-Length)" = "$(wc -c < got.bin)" ] && ok "$1: its size and its SHA-256 are announced" || ko "$1: $(cat head.txt)"
}
for n in $NAMES; do rm -f "/lib/firmware/$n" "/rom/lib/firmware/$n"; done
installed 1900001 4300007 /tmp/meta.ci
same "an image of the CI"
field Content-Disposition | grep -q 'filename="i29-pro-0123456.bin"' && ok "its name says the commit" || ko "$(cat head.txt)"
for n in $NAMES; do echo "$n" > "/lib/firmware/$n"; done
cp got.bin /tmp/i29_fw_upload.bin; page checkFirmwareImage '{}'
case $R in *'"ok":true'*) ok "/pro/ takes it back, on an i29 that has the Wi-Fi files" ;; *) ko "check: $R" ;; esac
for n in $NAMES; do mv "/lib/firmware/$n" /rom/lib/firmware/; done
installed 1900001 4300007 /tmp/meta.wifi
same "an image completed with the Wi-Fi files"
try yes "taken back without the settings too: the files are in it" -T -n got.bin
rm /rom/lib/firmware/PSD.bin; download; fwtool -q -i /tmp/m got.bin; grep -q i29_wifi_firmware /tmp/m && ko "one Wi-Fi file missing, and the image says that it has them" || ok "one Wi-Fi file missing in the image: it does not say that it has them"
echo x > /rom/lib/firmware/PSD.bin
installed 1900480 4325376 /tmp/meta.wifi	# 64 + 1900480 and the root end on a block of the flash: nothing to fill
same "a kernel and a root file system that fill their last block"
flash() { env PATH="/tmp/bin:$PATH" I29_PROC_MTD=/tmp/mtd I29_DEV=/tmp/flash I29_FLASHCP="$1" sh "$SRC/research/kernel-6.12/antibrick/rescue/i29-flash" got.bin "$(field X-Image-Sha256)" 2>&1; }
printf '#!/bin/sh\nshift; cat "$1" > /tmp/written\n' > /tmp/bin/flashcp; chmod +x /tmp/bin/flashcp
out=$(flash flashcp) && cmp got.bin /tmp/written && ok "i29-flash of the rescue system takes it, with the announced SHA-256" || ko "i29-flash: $out"

refused() { # WHAT STATUS WORDS
	grep -q "^Status: $2 " head.txt && grep -q '"ok":false' got.bin && grep -q "$3" got.bin && ok "$1: refused" || ko "$1: $(cat head.txt; head -c 300 got.bin)"
}
download GET; refused "a link" 405 POST
download POST ""; refused "nobody signed in" 401 Bearer
download POST "Bearer ${sid}0"; refused "a session that cannot be one" 401 Bearer
touch /tmp/denied; download; refused "an account that may not install" 403 permission; rm /tmp/denied
echo x > /etc/i29pro_totp.secret; download; refused "without the second factor" 403 TOTP
mkdir -p /tmp/i29_totp_ok; touch /tmp/i29_totp_ok/$sid; download; grep -q '^Status: 200' head.txt && ok "with it: given" || ko "2FA: $(cat head.txt got.bin | head -c 300)"
rm -rf /etc/i29pro_totp.secret /tmp/i29_totp_ok
touch /tmp/i29_fw_upgrading; download; refused "while an update is written" 409 progress; rm /tmp/i29_fw_upgrading
exec 8>/tmp/i29_fw_download.lock; flock -n 8; download; refused "a second download at the same time" 409 "already running"; exec 8>&-
mv /rom/etc/openwrt_release /tmp/r; download; refused "a system started from memory" 409 installed; mv /tmp/r /rom/etc/openwrt_release
echo tplink,ax50 > /tmp/sysinfo/board_name; download; refused "another router" 409 installed; echo tenda,i29-guard > /tmp/sysinfo/board_name
hurt() { cp /tmp/flash/mtd5 /tmp/keep; printf "$2" | dd of=/tmp/flash/mtd5 bs=1 seek="$1" conv=notrunc 2>/dev/null; download; mv /tmp/keep /tmp/flash/mtd5; }
hurt 0 'x'; refused "no kernel at the start of the flash" 500 kernel
hurt 12 '\177'; refused "a kernel longer than the flash" 500 kernel
hurt 1900544 'x'; refused "no root file system after it" 500 "root file system"
hurt 1900587 '\1'; refused "a root file system longer than the flash" 500 size
hurt 1900590 '\1'; refused "one of more than 4 GiB" 500 "root file system"

[ "$fail" = 0 ] && echo "images and upgrades PASSED" || { echo "images and upgrades FAILED"; exit 1; }
