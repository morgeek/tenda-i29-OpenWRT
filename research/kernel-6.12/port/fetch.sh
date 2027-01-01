#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Gets the community port at its pinned commit into a new folder, for the workflows (A15).
#   PORT_SHA=commit PORT_REPO=address PORT_COPY=address sh fetch.sh FOLDER
# From PORT_REPO or, when that one does not answer or has lost the commit, from our copy of it. Git names a commit by the
# checksum of its content: both give the same files, or nothing.
set -eu
export GIT_TERMINAL_PROMPT=0	# an address without a repository asks for a name: an error, not a question
: "${PORT_SHA:?}" "${PORT_REPO:?}" "${PORT_COPY:?}"
git init -q "$1"
for from in "$PORT_REPO" "$PORT_COPY"; do
	if timeout "${FETCH_TIME:-300}" git -C "$1" fetch -q --depth 1 "$from" "$PORT_SHA"; then
		git -C "$1" checkout -q --detach "$PORT_SHA"
		git -C "$1" log -1 --format="%H %cI %s (from $from)"
		exit 0
	fi
	echo "::warning title=The port::$from does not give $PORT_SHA"
done
echo "::error title=The port::no repository gives $PORT_SHA"
exit 1
