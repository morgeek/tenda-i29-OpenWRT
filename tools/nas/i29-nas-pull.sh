#!/bin/sh
# i29-nas-pull.sh: the NAS (Synology DSM, or any Linux) fetches the i29's settings and
# keeps them encrypted. Procedure, set-up and restore: docs/guides/NAS_BACKUP.md.
#
#   i29-nas-pull.sh [-c CONF]            fetch, check, encrypt, rotate (DSM Task Scheduler)
#   i29-nas-pull.sh [-c CONF] check      test the connection and the settings, write nothing
#   i29-nas-pull.sh decrypt FILE.p7m KEY.pem > settings.tar.gz     (on the PC/Mac, not the NAS)
#
# The router side is one SSH key restricted to /usr/libexec/i29-cfgexport (turned on in
# /pro/ > Admin & Security > Backup & Hardware): this key cannot open a shell on the router.
# The archive is encrypted with `openssl smime` for a certificate whose private key is NOT on
# the NAS: the NAS keeps copies it cannot read. The clear archive only exists in RAM
# (/dev/shm when present) for the few seconds of the checks.
#
# Exit codes: 0 saved or unchanged, 1 usage/config, 2 fetch failed, 3 archive refused,
# 4 encryption/write failed. DSM's Task Scheduler can e-mail on a non-zero exit.

set -u
umask 077
PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH

say() { echo "i29-nas-pull: $*"; }
die() { code=$1; shift; echo "i29-nas-pull: $*" >&2; exit "$code"; }

if [ "${1:-}" = "decrypt" ]; then
	[ $# -eq 3 ] || die 1 "usage: $0 decrypt FILE.p7m KEY.pem > settings.tar.gz"
	exec openssl smime -decrypt -binary -inform DER -in "$2" -inkey "$3"
fi

CONF=$(dirname "$0")/i29-nas-pull.conf
if [ "${1:-}" = "-c" ]; then [ $# -ge 2 ] || die 1 "-c needs a file"; CONF=$2; shift 2; fi
MODE=${1:-run}
case $MODE in run|check) ;; *) die 1 "unknown mode '$MODE' (run, check, decrypt)";; esac

# Defaults, overridden by the configuration file (see i29-nas-pull.conf.example).
ROUTER=192.168.1.7
PORT=22
SSH_KEY=
KNOWN_HOSTS=
CERT=
DEST=
KEEP=30
SSH=ssh
[ -r "$CONF" ] || die 1 "configuration not found: $CONF"
# shellcheck disable=SC1090
. "$CONF"

for v in SSH_KEY KNOWN_HOSTS CERT DEST; do
	eval "val=\${$v:-}"
	[ -n "$val" ] || die 1 "$v is not set in $CONF"
done
[ -r "$SSH_KEY" ] || die 1 "SSH key not readable: $SSH_KEY"
[ -s "$KNOWN_HOSTS" ] || die 1 "known_hosts missing or empty: $KNOWN_HOSTS (the router's host key must be pinned)"
openssl x509 -in "$CERT" -noout 2>/dev/null || die 1 "not a certificate: $CERT"
case $KEEP in ''|*[!0-9]*) die 1 "KEEP must be a number";; esac
[ "$KEEP" -ge 1 ] || die 1 "KEEP must be at least 1"

ssh_router() {
	"$SSH" -i "$SSH_KEY" -p "$PORT" \
		-o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes \
		-o UserKnownHostsFile="$KNOWN_HOSTS" -o ConnectTimeout=15 -o ServerAliveInterval=10 \
		-o ServerAliveCountMax=3 -T "root@$ROUTER" "$@"
}

if [ "$MODE" = check ]; then
	out=$(ssh_router check 2>&1) || die 2 "connection refused or failed: $out"
	case $out in "i29-cfgexport "*" ok"*) ;; *) die 2 "unexpected answer (is the key restricted to i29-cfgexport?): $out";; esac
	mkdir -p "$DEST" && [ -w "$DEST" ] || die 4 "cannot write to $DEST"
	say "OK: router $ROUTER answers ($out), $DEST writable, certificate $(openssl x509 -in "$CERT" -noout -enddate)"
	exit 0
fi

mkdir -p "$DEST" || die 4 "cannot create $DEST"
LOCK=$DEST/.i29-nas-pull.lock
# A run that was killed (power cut on the NAS) leaves its lock: take it over when its process is gone, or, if the
# lock holds no process number, after an hour. A fetch lasts seconds.
stale_lock() {
	pid=$(cat "$LOCK/pid" 2>/dev/null)
	case $pid in
	''|*[!0-9]*) [ -n "$(find "$LOCK" -prune -mmin +60 2>/dev/null)" ] ;;
	*) [ -d /proc/self ] && ! grep -q i29-nas-pull "/proc/$pid/cmdline" 2>/dev/null ;;
	esac
}
if ! mkdir "$LOCK" 2>/dev/null; then
	stale_lock || die 1 "another run holds $LOCK (remove it if no run is going on)"
	say "lock of a run that died, taken over"
	rm -rf "$LOCK"
	mkdir "$LOCK" 2>/dev/null || die 1 "another run holds $LOCK"
fi
echo $$ > "$LOCK/pid" 2>/dev/null

if [ -d /dev/shm ] && [ -w /dev/shm ]; then TMPBASE=/dev/shm; else TMPBASE=${TMPDIR:-/tmp}; fi
WORK=$(mktemp -d "$TMPBASE/i29-nas.XXXXXX") || { rm -rf "$LOCK"; die 4 "no temporary directory"; }
trap 'rm -rf "$WORK" "$LOCK"' EXIT
trap 'exit 2' INT TERM HUP

# 1. Fetch (the router ignores the command for this key; "export" is only for the logs).
ssh_router export > "$WORK/cfg.tgz" 2> "$WORK/err" || die 2 "fetch failed: $(head -c 300 "$WORK/err")"

# 2. Check that it is a whole archive of the settings before keeping it.
[ -s "$WORK/cfg.tgz" ] || die 3 "empty archive"
gzip -t "$WORK/cfg.tgz" 2>/dev/null || die 3 "damaged archive (gzip)"
tar -tzf "$WORK/cfg.tgz" > "$WORK/list" 2>/dev/null || die 3 "damaged archive (tar)"
for need in etc/config/network etc/config/wireless; do
	grep -qxE "(\./)?$need" "$WORK/list" || die 3 "archive without $need"
done
if grep -q '^/\|\.\./' "$WORK/list"; then die 3 "archive with absolute or '..' paths"; fi

# 3. Same content as the newest copy? Then nothing to keep.
SUM=$(gzip -dc "$WORK/cfg.tgz" | sha256sum | cut -d' ' -f1)
LAST=$(cat "$DEST/.last.sha256" 2>/dev/null || true)
NEWEST=$(ls -1 "$DEST"/i29-config-*.tar.gz.p7m 2>/dev/null | tail -n 1)
date +%s > "$DEST/.last-check"
if [ -n "$NEWEST" ] && [ "$SUM" = "$LAST" ]; then
	say "unchanged since $(basename "$NEWEST"), nothing written"
	exit 0
fi

# 4. Encrypt for the certificate, then publish the file in one step.
NAME=i29-config-$(date +%Y%m%d-%H%M%S).tar.gz.p7m
openssl smime -encrypt -binary -aes256 -outform DER -in "$WORK/cfg.tgz" -out "$DEST/.$NAME.part" "$CERT" \
	|| { rm -f "$DEST/.$NAME.part"; die 4 "encryption failed"; }
[ -s "$DEST/.$NAME.part" ] || { rm -f "$DEST/.$NAME.part"; die 4 "empty encrypted file"; }
mv -f "$DEST/.$NAME.part" "$DEST/$NAME" || die 4 "cannot write $DEST/$NAME"
echo "$SUM" > "$DEST/.last.sha256"

# 5. Rotation: keep the KEEP newest copies (names sort by date).
ls -1 "$DEST"/i29-config-*.tar.gz.p7m 2>/dev/null | awk -v k="$KEEP" '{ a[NR] = $0 } END { for (i = 1; i <= NR - k; i++) print a[i] }' |
while IFS= read -r old; do rm -f "$old"; done

say "saved $NAME ($(wc -c < "$DEST/$NAME") bytes, $(wc -l < "$WORK/list") entries)"
