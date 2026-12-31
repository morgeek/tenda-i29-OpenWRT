#!/bin/sh
# tools/deploy_ui.sh against a folder that plays the i29: all the files or none, whatever cuts the connection (A49).
# Run from the root of the repository:  sh tests/test_deploy_ui.sh
set -u
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
export FAKE_ROOT="$D/i29" FAKE_COUNT="$D/count" FAKE_CUT=0
mkdir -p "$D/bin" "$FAKE_ROOT"
command -v shasum >/dev/null || { printf '#!/bin/sh\nshift 2; exec sha256sum "$@"\n' > "$D/bin/shasum"; chmod +x "$D/bin/shasum"; }
# ssh HOST COMMAND: runs it on the folder. The command number FAKE_CUT gets half of its input, then the link is lost
cat > "$D/bin/ssh" <<'F'
#!/bin/sh
n=$(($(cat "$FAKE_COUNT" 2>/dev/null || echo 0) + 1)); echo $n > "$FAKE_COUNT"
c=$(printf '%s' "$2" | sed "s#/www/pro#$FAKE_ROOT#g")
[ "$FAKE_CUT" = 0 ] || [ $n -lt "$FAKE_CUT" ] || { [ $n -gt "$FAKE_CUT" ] || head -c 2000 | sh -c "$c" >/dev/null 2>&1; exit 255; }
exec sh -c "$c"
F
# The web server of the i29 gives the .gz file
cat > "$D/bin/wget" <<'F'
#!/bin/sh
for u; do :; done
exec cat "$FAKE_ROOT/${u##*/}.gz"
F
chmod +x "$D/bin/ssh" "$D/bin/wget"
fails=0
check() { if [ "$1" = 0 ]; then echo "  ok: $2"; else echo "  FAIL: $2"; sed 's/^/        /' "$D/out"; fails=1; fi; }
state() { (cd "$FAKE_ROOT" && for f in app.js index.html; do sha256sum "$f"; gunzip -c "$f.gz" | sha256sum; done) 2>&1; }
run() { rm -f "$FAKE_COUNT"; PATH="$D/bin:$PATH" timeout 60 sh tools/deploy_ui.sh i29 app.js index.html > "$D/out" 2>&1; }

for f in app.js index.html; do echo "old $f" > "$FAKE_ROOT/$f"; gzip -c "$FAKE_ROOT/$f" > "$FAKE_ROOT/$f.gz"; done
before=$(state)
for FAKE_CUT in 1 2; do
	run; rc=$?
	[ $rc != 0 ] && [ "$(state)" = "$before" ]; check $? "the link is lost during file $FAKE_CUT: refused, and the page is as before"
done
FAKE_CUT=0; run; rc=$?
[ $rc = 0 ] && cmp -s luci-app-i29-pro/www/pro/app.js "$FAKE_ROOT/app.js" && cmp -s luci-app-i29-pro/www/pro/index.html "$FAKE_ROOT/index.html" &&
	[ "$(grep -c '^OK' "$D/out")" = 2 ]; check $? "the files and their .gz are in place, and checked as served"
[ -z "$(find "$FAKE_ROOT" -name '*.new')" ]; check $? "nothing left behind"
[ $fails = 0 ] && echo "ALL PASSED"
exit $fails
