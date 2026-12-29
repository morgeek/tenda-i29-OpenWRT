#!/bin/bash
# Integration test: feed crafted backups to the real restoreBackup method.
# Runs in a fresh throwaway container each time (no cleanup needed).
# Usage: restore_it.sh <plugin path>
PLUGIN="$1"
export LUA_PATH="/src/tests/integration/stubs/?.lua;/usr/share/lua/5.1/?.lua;;"
mkdir -p /etc/config /tmp/t
cd /tmp/t || exit 1
fail=0

call_restore() { # $1 = tgz path
	printf '{"b64":"%s"}' "$(base64 -w0 "$1")" | lua5.1 "$PLUGIN" call restoreBackup
}

# 1. Malicious member name: quote-breakout into `mkdir -p '%s'`
mkdir -p "/tmp/evil1/etc/config/a';echo pwned>PWNED1;'"
echo x > "/tmp/evil1/etc/config/a';echo pwned>PWNED1;'/f"
tar -C /tmp/evil1 -czf /tmp/evil1.tgz etc
echo "evil1 -> $(call_restore /tmp/evil1.tgz)"
if [ -e /tmp/t/PWNED1 ]; then echo "FAIL: command injection via mkdir executed"; fail=1; fi

# 2. Malicious member name: unquoted `chmod 600 <dst>`
mkdir -p /tmp/evil2/etc
echo x > "/tmp/evil2/etc/hostapd.psk.x;echo pwned>PWNED2"
tar -C /tmp/evil2 -czf /tmp/evil2.tgz etc
echo "evil2 -> $(call_restore /tmp/evil2.tgz)"
if [ -e /tmp/t/PWNED2 ]; then echo "FAIL: command injection via chmod executed"; fail=1; fi

# 3. Legitimate backup still restores
mkdir -p /tmp/good/etc/config && echo owrt > /tmp/good/etc/i29pro_platform && echo "config test 'ok'" > /tmp/good/etc/config/i29_restore_probe
tar -C /tmp/good -czf /tmp/good.tgz etc
echo "good -> $(call_restore /tmp/good.tgz)"
if ! grep -q "config test 'ok'" /etc/config/i29_restore_probe 2>/dev/null; then echo "FAIL: legit restore broken"; fail=1; fi

# 4. Decompression bomb: 8 MiB of zeros in an allowlisted path (~8 KB gzip)
mkdir -p /tmp/bomb/etc/config && head -c 8388608 /dev/zero > /tmp/bomb/etc/config/zeros
tar -C /tmp/bomb -czf /tmp/bomb.tgz etc
out=$(call_restore /tmp/bomb.tgz); echo "bomb -> $out"
echo "$out" | grep -q "too large" || { echo "FAIL: decompression bomb not refused"; fail=1; }
[ -e /etc/config/zeros ] && { echo "FAIL: bomb extracted"; fail=1; }

if [ "$fail" = 0 ]; then echo "restoreBackup integration test PASSED"; else echo "restoreBackup integration test FAILED"; exit 1; fi
