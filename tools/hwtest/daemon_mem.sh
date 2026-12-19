#!/bin/bash
# Memory used by Tenda's idle daemons on the running i29 (plan A, Tenda 4.9 + Pro), and what stopping them gives.
# Asked by the maintainer on 2026-12-19: measure first, decide later. Nothing is written to flash, U-Boot, /etc or
# /overlay: processes are stopped with `kill` only (no `/etc/init.d/* disable`, no `uci commit`), and a restart of
# the router brings every one of them back. The only files written on the router are logs in /tmp (RAM).
#
#   tools/hwtest/daemon_mem.sh read            inventory: free memory, every process with its RSS/PSS, open sockets,
#                                              enabled start scripts, cron. Read-only.
#   tools/hwtest/daemon_mem.sh stop [NAME...]  stop the candidates one by one (default list below), measure the free
#                                              memory before and after each, check the Wi-Fi after each; stop at the
#                                              first sign of trouble. Then waits 5 min and checks again.
#   tools/hwtest/daemon_mem.sh check           Wi-Fi and core services health only. Read-only.
#
# Undo: restart the router (from /pro/, or power off and on). Results go to $I29_OUT/daemon-mem on the Mac.
# Settings: see tools/hwtest/common.sh (I29_TARGET, I29_KEY, I29_OUT).
set -euo pipefail
. "$(cd "$(dirname "$0")" && pwd)/common.sh"

# Tenda services with no use on this access point (deploy_pro_stack.sh --debloat, PACKAGE_MODERNIZATION_M6 §4).
# Never in this list: anything of the Wi-Fi (hostapd, the firmware dump handler, steerd, td_band_steer, msgd, msgagent, apmng_svr), the thermal
# and watchdog scripts, PPA, the LED helper, the web and SSH stack, i29prod, i29-mqttd.
DEFAULT_CANDIDATES="ucloud ucloud_ctl time_check_ucloud ntdd ssdpd openlldpd type_identify td_client_ip spdtst tenda_ate time_check_wifi_cfg"
PROTECTED="dump_handler dwpal_cli hostapd steerd td_band_steer msgd msgagent apmng_svr ap_watchdog.sh limitTemperature.sh led_ctl ppacmd procd ubusd netifd rpcd uhttpd dropbear crond logd i29prod i29-mqttd i29-health-guard.sh"

MODE=${1:-}
[ -n "$MODE" ] || { sed -n '2,15p' "$0"; exit 1; }
shift || true
OUT=$(i29_outdir daemon-mem)
STAMP=$(date +%Y%m%d-%H%M%S)

# Shell functions sent to the router (busybox ash). argv0 or, for scripts, argv1, is matched by its base name.
remote_lib() {
	cat <<'EOF'
mem_avail() { awk '/^MemAvailable:/{print $2}' /proc/meminfo; }
mem_avail3() { a=$(mem_avail); sleep 1; b=$(mem_avail); sleep 1; c=$(mem_avail); echo $(( (a + b + c) / 3 )); }
pids_of() { # $1 = name
	for d in /proc/[0-9]*; do
		[ -r "$d/cmdline" ] || continue
		set -- "$1" $(tr '\0' ' ' < "$d/cmdline" 2>/dev/null)
		[ $# -ge 2 ] || continue
		n="$1"; a0=${2##*/}; a1=${3:-}; a1=${a1##*/}
		if [ "$a0" = "$n" ] || { case "$a0" in sh|ash|bash) true ;; *) false ;; esac && [ "$a1" = "$n" ]; }; then
			echo "${d#/proc/}"
		fi
	done
}
rss_kb() { awk '/^VmRSS:/{print $2}' "/proc/$1/status" 2>/dev/null; }
pss_kb() { awk '/^Pss:/{s+=$2} END{print s+0}' "/proc/$1/smaps" 2>/dev/null; }
wifi_state() { # one line per fact, compared before and after each stop
	echo "hostapd=$(pidof hostapd | tr ' ' '\n' | sort | tr '\n' ',')"
	for s in steerd msgd msgagent apmng_svr; do echo "$s=$(pidof $s >/dev/null && echo up || echo down)"; done
	for i in wlan0 wlan2; do echo "$i=$(cat /sys/class/net/$i/operstate 2>/dev/null || echo absent)"; done
}
wifi_clients() { # iw station dump, as i29prod reads stations on stock (this hostapd refuses ALL_STA)
	n=0
	for d in /sys/class/net/wlan*; do
		[ -e "$d" ] || continue
		c=$(iw dev "${d##*/}" station dump 2>/dev/null | grep -c '^Station ')
		n=$((n + ${c:-0}))
	done
	echo $n
}
gw_ok() { gw=$(ip route 2>/dev/null | awk '/^default/{print $3; exit}'); [ -n "$gw" ] && ping -c 2 -W 2 "$gw" >/dev/null 2>&1 && echo ok || echo FAIL; }
EOF
}

remote_read() {
	remote_lib
	cat <<'EOF'
echo "== date"; date; cut -d' ' -f1 /proc/uptime
echo "== meminfo"; grep -E '^(MemTotal|MemFree|MemAvailable|Buffers|Cached|Slab|SReclaimable|Shmem):' /proc/meminfo
echo "== /tmp"; df -k /tmp 2>/dev/null | tail -1
echo "== processes (pid rss_kb pss_kb command; sorted on the Mac, busybox sort ignores -k here)"
for d in /proc/[0-9]*; do
	p=${d#/proc/}; c=$(tr '\0' ' ' < $d/cmdline 2>/dev/null | cut -c1-90)
	[ -n "$c" ] || continue
	echo "$p $(rss_kb $p) $(pss_kb $p) $c"
done
echo "== listening sockets"; netstat -lntu 2>/dev/null
echo "== enabled start scripts"; ls /etc/rc.d 2>/dev/null | tr '\n' ' '; echo
echo "== cron"; cat /etc/crontabs/root 2>/dev/null
echo "== Tenda's watchdog script (what it checks before it stops feeding the hardware watchdog)"
cat /etc/sh/ap_watchdog.sh 2>/dev/null
echo "== wifi"; wifi_state; echo "clients=$(wifi_clients)"; echo "gateway=$(gw_ok)"
EOF
}

remote_check() {
	remote_lib
	cat <<'EOF'
wifi_state; echo "clients=$(wifi_clients)"; echo "gateway=$(gw_ok)"; echo "mem_avail_kb=$(mem_avail)"
EOF
}

# $1 = candidates, $2 = protected list. Prints a log; exit 3 at the first Wi-Fi change.
remote_stop() {
	remote_lib
	cat <<'EOF'
CANDS="$1"; PROT="$2"; LOG=/tmp/i29-daemon-mem.log
: > $LOG
say() { echo "$*" | tee -a $LOG; }
base=$(wifi_state); c0=$(wifi_clients); m0=$(mem_avail3); g0=$(gw_ok)
say "START mem_avail_kb=$m0 clients=$c0 gateway=$g0"
say "$base"
total=0
for n in $CANDS; do
	case " $PROT " in *" $n "*) say "SKIP $n (protected)"; continue ;; esac
	pids=$(pids_of "$n")
	[ -n "$pids" ] || { say "ABSENT $n"; continue; }
	rss=0; pss=0
	for p in $pids; do r=$(rss_kb $p); q=$(pss_kb $p); rss=$((rss + ${r:-0})); pss=$((pss + ${q:-0})); done
	before=$(mem_avail3)
	kill $pids 2>/dev/null
	sleep 3
	left=$(for p in $pids; do [ -d /proc/$p ] && echo $p; done)
	[ -z "$left" ] || { kill -9 $left 2>/dev/null; sleep 1; }
	sleep 7
	back=$(pids_of "$n")
	after=$(mem_avail3)
	gain=$((after - before)); total=$((total + gain))
	say "STOPPED $n pids=$(echo $pids | tr ' ' ',') rss_kb=$rss pss_kb=$pss mem_before=$before mem_after=$after gain_kb=$gain respawned=${back:-no}"
	now=$(wifi_state)
	if [ "$now" != "$base" ] || [ "$(gw_ok)" != "$g0" ]; then
		say "WIFI_CHANGED after $n:"; say "$now"; say "gateway=$(gw_ok)"
		say "STOP HERE: restart the router to undo"
		exit 3
	fi
done
say "END total_gain_kb=$total mem_avail_kb=$(mem_avail3) clients=$(wifi_clients) (was $c0)"
EOF
}

case "$MODE" in
read)
	i29_connect
	f="$OUT/read-$STAMP.txt"
	i29 sh -s < <(remote_read) > "$f" 2>&1
	note "inventory: $f"
	sed -n '/== meminfo/,/== \/tmp/p' "$f"
	echo "-- 15 largest processes by PSS (KiB):"
	sed -n '/== processes/,/== listening/p' "$f" | sed '1d;$d' | sort -k3,3 -n -r | head -15
	;;
check)
	i29_connect
	i29 sh -s < <(remote_check) | tee "$OUT/check-$STAMP.txt"
	;;
stop)
	cands=${*:-$DEFAULT_CANDIDATES}
	case "$cands" in *[!A-Za-z0-9_.\ -]*) die "a name may hold only letters, digits, _ . -" ;; esac
	i29_connect
	f="$OUT/stop-$STAMP.txt"
	note "stopping, one by one: $cands"
	rc=0
	{ remote_stop; } > "$OUT/.remote_stop.sh"
	i29 "sh -s -- '$cands' '$PROTECTED'" < "$OUT/.remote_stop.sh" | tee "$f" || rc=$?
	rm -f "$OUT/.remote_stop.sh"
	if [ "$rc" -ne 0 ]; then
		note "the Wi-Fi changed or the gateway stopped answering: restart the router to put everything back"
		exit "$rc"
	fi
	note "waiting 5 min, then checking again (clients reconnect, nothing came back)"
	sleep 300
	{ echo "== after 5 min"; i29 sh -s < <(remote_check); } | tee -a "$f"
	note "results: $f  (undo: restart the router)"
	;;
*) die "unknown mode $MODE (read, stop, check)" ;;
esac
