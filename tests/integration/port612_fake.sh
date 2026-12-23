#!/bin/bash
# Fake system command for tests/integration/rpcd_port612_it.sh, installed as iw, ubus, nft, uci,
# hostapd_cli, switch_cli... Logs its command line, then prints the file named after it in
# $I29_FAKE_DIR (spaces and slashes as "_", colons as "-": Windows refuses them), or a ".rc" file's exit code. Nothing else.
name=$(basename "$0")
echo "$name $*" >> "${I29_FAKE_LOG:-/tmp/i29_fake.log}"
if [ "$name" = nft ] && [ "${1:-}" = "-f" ]; then
	# Keep the ruleset given to nft, for the test and for "nft list table".
	cp "$2" /tmp/i29_fake_nft_last
	sed 's/^/  | /' "$2" >> "${I29_FAKE_LOG:-/tmp/i29_fake.log}"
	exit 0
fi
if [ "$name" = nft ] && [ "${1:-}" = "list" ] && [ "${2:-}" = "table" ] && [ "${3:-}" = "bridge" ]; then
	grep -q "table bridge ${4:-x} {" /tmp/i29_fake_nft_last 2>/dev/null && cat /tmp/i29_fake_nft_last
	exit 0
fi
key=$(printf '%s' "$name${*:+ $*}" | tr ' /:' '__-')
f="${I29_FAKE_DIR:-/nonexistent}/$key"
[ -f "$f" ] && { cat "$f"; exit 0; }
[ -f "$f.rc" ] && exit "$(cat "$f.rc")"
exit 0
