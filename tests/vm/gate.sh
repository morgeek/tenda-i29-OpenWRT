#!/bin/sh
# For the workflows (G10):  sh gate.sh TITLE OUTPUT COMMAND...
# Runs a test, shows and keeps in OUTPUT what it prints, and puts its result lines in the summary of the run. What failed also
# goes in an annotation: anyone can read one, while the log of a run asks for a login.
title=$1 out=$2; shift 2
{ "$@" 2>&1; echo $? > "$out.rc"; } | tee "$out"
rc=$(cat "$out.rc"); rm -f "$out.rc"
{ echo; echo "## $title"; echo; echo '```'; grep -E '^(===|  ok|  FAIL|ALL|STOPPED|[0-9]+ FAIL)' "$out"; echo '```'; } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
[ "$rc" = 0 ] && exit 0
# Each failure with its details, which are indented; without any (time over, the test itself broken), the last lines
what=$(awk '/^  FAIL/ { on = 1; print; next } /^        / { if (on) print; next } { on = 0 }' "$out" | cut -c 1-400 | head -n 60)
[ -n "$what" ] || what=$(tail -n 40 "$out")
printf '%s\n' "$what" | sed 's/%/%25/g' | awk -v t="$title" -v rc="$rc" 'BEGIN { printf "::error title=%s::exit code %s", t, rc } { printf "%%0A%s", $0 } END { print "" }'
exit "$rc"
