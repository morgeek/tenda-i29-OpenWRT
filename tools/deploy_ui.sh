#!/bin/sh
# Hot-deploy /pro/ static assets to an i29, with their pre-compressed .gz files, and verify the exact SHA-256 served over
# HTTPS + Accept-Encoding: gzip. The files in use change only once every new one is on the i29, whole: a connection that is cut
# on the way leaves the page as it was.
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

give_up() {
	echo "$1: nothing changed on $HOST" >&2
	ssh "$HOST" "cd /www/pro && rm -f *.new" </dev/null || true
	exit 1
}

moves=
for f in "$@"; do
	local_sha=$(shasum -a 256 "$SRC_DIR/$f" | awk '{print $1}')
	remote_sha=$(ssh "$HOST" "cd /www/pro && cat > $f.new && gzip -9 -c $f.new > $f.gz.new && gunzip -c $f.gz.new | sha256sum" < "$SRC_DIR/$f") || give_up "$f not sent"
	[ "${remote_sha%% *}" = "$local_sha" ] || give_up "$f arrived damaged"
	moves="$moves && mv $f.gz.new $f.gz && mv $f.new $f"
done
ssh "$HOST" "cd /www/pro$moves" </dev/null

for f in "$@"; do
	local_sha=$(shasum -a 256 "$SRC_DIR/$f" | awk '{print $1}')
	remote_sha=$(ssh "$HOST" "wget --no-check-certificate --header='Accept-Encoding: gzip' -qO- 'https://127.0.0.1/pro/$f' | gunzip 2>/dev/null | sha256sum | awk '{print \$1}'" </dev/null)
	if [ "$local_sha" != "$remote_sha" ]; then
		echo "MISMATCH $f: local=$local_sha remote=$remote_sha" >&2
		exit 1
	fi
	printf "OK %-12s %s\n" "$f" "$(printf '%s' "$local_sha" | cut -c1-12)"
done
