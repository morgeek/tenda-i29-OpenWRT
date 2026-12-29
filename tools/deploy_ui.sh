#!/bin/sh
# Hot-deploy /pro/ static assets to an i29, regenerate pre-compressed .gz files,
# and verify exact SHA-256 served over HTTPS + Accept-Encoding: gzip.
# Usage: tools/deploy_ui.sh [ssh-host] [file ...]
# Defaults: host=i29, files=all of /pro/, index.html last (it names the others)
set -eu

HOST="${1:-i29}"
if [ "$#" -gt 0 ]; then
	shift
fi
SRC_DIR="luci-app-i29-pro/www/pro"
if [ "$#" -eq 0 ]; then
	for f in "$SRC_DIR"/*.css "$SRC_DIR"/*.js; do
		set -- "$@" "${f##*/}"
	done
	set -- "$@" index.html
fi

for f in "$@"; do
	[ -f "$SRC_DIR/$f" ] || { echo "Missing file: $SRC_DIR/$f" >&2; exit 1; }
done

for f in "$@"; do
	local_sha=$(shasum -a 256 "$SRC_DIR/$f" | awk '{print $1}')
	ssh "$HOST" "cat > /www/pro/$f && gzip -9 -c /www/pro/$f > /www/pro/$f.gz.tmp && mv /www/pro/$f.gz.tmp /www/pro/$f.gz" < "$SRC_DIR/$f"
	remote_sha=$(ssh "$HOST" "wget --no-check-certificate --header='Accept-Encoding: gzip' -qO- 'https://127.0.0.1/pro/$f' | gunzip 2>/dev/null | sha256sum | awk '{print \$1}'")
	if [ "$local_sha" != "$remote_sha" ]; then
		echo "MISMATCH $f: local=$local_sha remote=$remote_sha" >&2
		exit 1
	fi
	printf "OK %-12s %s\n" "$f" "$(printf '%s' "$local_sha" | cut -c1-12)"
done
