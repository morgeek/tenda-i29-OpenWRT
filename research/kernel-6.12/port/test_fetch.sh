#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# fetch.sh with repositories on this computer: the first one answers, its address is wrong, it has lost the commit, it never
# answers, and none gives the commit. No network.
set -u
here=$(cd "$(dirname "$0")" && pwd)
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
bad=0
ok() {
	if [ "$1" = 0 ]; then echo "  ok:   $2"; else echo "  FAIL: $2"; sed 's/^/        /' "$t/out"; bad=1; fi
}
commit() {	# REPOSITORY CONTENT
	echo "$2" > "$1/file" && git -C "$1" add file &&
		git -C "$1" -c user.name=test -c user.email=test@example.org -c commit.gpgsign=false commit -q -m "$2"
}
get() {		# FIRST SECOND: what fetch.sh answers
	rm -rf "$t/port"
	PORT_SHA=$sha PORT_REPO=$1 PORT_COPY=$2 FETCH_TIME=3 sh "$here/fetch.sh" "$t/port" > "$t/out" 2>&1
}
gives() {	# WHERE: the right files, from there
	[ "$(git -C "$t/port" rev-parse HEAD)" = "$sha" ] && [ "$(cat "$t/port/file")" = wanted ] && grep -q "(from $1)" "$t/out"
}

git init -q "$t/port1" && commit "$t/port1" wanted
sha=$(git -C "$t/port1" rev-parse HEAD)
git clone -q "$t/port1" "$t/copy"
commit "$t/port1" newer
git init -q "$t/lost" && commit "$t/lost" other
# A server that takes the connection and says nothing
mkdir "$t/bin"; printf '#!/bin/sh\nsleep 60\n' > "$t/bin/mute"; chmod +x "$t/bin/mute"

get "file://$t/port1" "file://$t/copy" && gives "file://$t/port1"; ok $? "the first one answers: the pinned commit, not the newest"
get "file://$t/nowhere" "file://$t/copy" && gives "file://$t/copy" && grep -q '^::warning' "$t/out"; ok $? "a wrong address: our copy, and a warning"
get "file://$t/lost" "file://$t/copy" && gives "file://$t/copy"; ok $? "the commit is gone from there: our copy"
GIT_SSH=$t/bin/mute get "ssh://nobody/port" "file://$t/copy" && gives "file://$t/copy"; ok $? "no answer at all: our copy, after the time given"
get "file://$t/nowhere" "file://$t/lost"; [ $? = 1 ] && grep -q '^::error' "$t/out"; ok $? "neither: an error"
# The four places of the workflows, and no other way to the port
n=$(cat "$here"/../../../.github/workflows/*.yml | grep -c 'port/fetch\.sh port')
! grep -qE 'fetch .*PORT_SHA|PORT_REPO"' "$here"/../../../.github/workflows/*.yml; ok $? "the workflows take the port this way only ($n places)"
[ "$bad" = 0 ] && echo "ALL OK"
exit "$bad"
