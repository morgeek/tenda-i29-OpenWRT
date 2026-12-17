# shellcheck shell=bash
# Shared helpers for the bench tests in tools/hwtest/ (run on the Mac, bash 3.2 compatible).
# Sourced, never run. Everything sent to the router only READS: sysfs, debugfs, `mem -d`,
# `switch_cli *_GET`, /dev/mtdNro. The only files written on the router are logs in /tmp (RAM).
#
# Settings (environment):
#   I29_TARGET  ssh destination, default "i29" (an alias in ~/.ssh/config). Without the alias:
#               I29_TARGET=root@192.168.1.7 I29_KEY=~/.ssh/id_rsa_i29
#   I29_KEY     private key file, optional
#   I29_OUT     where results go, default ~/Desktop/i29-dumps/weekend-2026-12-19. Never inside a
#               git repository: logs and backups can hold secrets.

I29_TARGET=${I29_TARGET:-i29}
I29_OUT=${I29_OUT:-$HOME/Desktop/i29-dumps/weekend-2026-12-19}
I29_SOCK=${I29_SOCK:-/tmp/i29-hwtest.sock}

die() { echo "ERR: $*" >&2; exit 1; }
note() { echo "$(date +%H:%M:%S) $*"; }

# Refuse an output directory inside a git work tree (the public repository above all).
i29_outdir() { # $1 = sub-directory name -> prints the full path
	local d="$I29_OUT/$1"
	mkdir -p "$d" || die "cannot create $d"
	chmod 700 "$I29_OUT" "$d" 2>/dev/null || true
	if git -C "$d" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
		die "$d is inside a git repository: set I29_OUT to a folder outside it"
	fi
	(cd "$d" && pwd)
}

_ssh_opts() {
	printf '%s\n' -o BatchMode=yes -o ConnectTimeout=8 -o ServerAliveInterval=5 -o ServerAliveCountMax=4
	if [ -n "${I29_KEY:-}" ]; then printf '%s\n' -i "$I29_KEY" -o IdentitiesOnly=yes; fi
}

# One shared connection: dropbear allows only 6 new connections a minute.
i29_connect() {
	local opts
	if ssh -S "$I29_SOCK" -O check "$I29_TARGET" >/dev/null 2>&1; then return 0; fi
	# shellcheck disable=SC2207
	opts=($(_ssh_opts))
	ssh "${opts[@]}" -M -S "$I29_SOCK" -o ControlPersist=900 -fN "$I29_TARGET" \
		|| die "no SSH to $I29_TARGET (cable down? join the i29's Wi-Fi and give the Mac a fixed address such as 192.168.1.250/24: SSH is IPv4 only since 2026-12-17)"
}

# Run a command on the router through the shared connection. stdin is passed through.
i29() {
	ssh -S "$I29_SOCK" -o ControlMaster=no -o BatchMode=yes "$I29_TARGET" "$@"
}

i29_close() { ssh -S "$I29_SOCK" -O exit "$I29_TARGET" >/dev/null 2>&1 || true; }

sha_local() { shasum -a 256 "$1" | cut -d' ' -f1; }
