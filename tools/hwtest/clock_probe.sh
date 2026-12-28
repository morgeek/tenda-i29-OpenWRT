#!/bin/bash
# CPU clock and temperature sensor of the i29, read on the running stock-kernel system (4.9 with the Pro stack), for the
# drivers of the 6.12 image: grx500-cpufreq (docs/reference/FEATURES_6.12_PLAN.md C0) and grx500_hwmon (i29-thermal).
# Needs no serial console. Nothing is written to flash, to U-Boot or to /etc: a restart undoes everything.
#
#   tools/hwtest/clock_probe.sh read     read-only: clock registers (CGU), CPU frequency files, temperature sensor
#                                        register next to the temperature the stock kernel reports (6 readings, 10 s)
#   tools/hwtest/clock_probe.sh speeds   the CPU at 800, 600, 150 and 800 MHz again, the CPU clock register read at each
#                                        step, then the governor and limits put back as they were (about 15 s).
#                                        Writes only the kernel's CPU frequency files (RAM), as the "eco" profile of
#                                        /pro/ does; 150 MHz already ran for hours in the soak of 2026-12-13.
#   tools/hwtest/clock_probe.sh report   what the two files say, on the Mac
#
# Registers are read with the stock `/usr/sbin/mem -d` (display mode, never -w), like button_watch.sh.
# i29-health-guard.sh puts the /pro/ profile back every 5 minutes (cron */5): `speeds` waits until it is well clear of
# that minute. If the connection drops in the middle, that same guard, or a restart, puts the profile back.
set -euo pipefail
. "$(cd "$(dirname "$0")" && pwd)/common.sh"

OUT=$(i29_outdir clock)

# On the router (BusyBox ash). I29_SYSROOT, I29_MEM and I29_GUARD_WAIT exist for the offline test only.
remote_common() {
	cat <<'EOF'
SYS=${I29_SYSROOT:-}; MEM=${I29_MEM:-/usr/sbin/mem}; cf=$SYS/sys/devices/system/cpu/cpu0/cpufreq
word() { # $1 = address without 0x -> the word, as 0x........, whatever the layout of mem's output
  v=$("$MEM" -d -s "0x$1" -r 1 -u 2>/dev/null | tr '\nA-F' ' a-f' | sed "s/$1//g" | grep -oE '[0-9a-f]{8}' | tail -1)
  echo "0x${v:--}"
}
EOF
}

remote_read() {
	cat <<'EOF'
echo "== cpufreq"
for f in scaling_governor scaling_cur_freq scaling_min_freq scaling_max_freq cpuinfo_min_freq cpuinfo_max_freq \
         scaling_available_frequencies scaling_available_governors; do echo "$f $(cat "$cf/$f" 2>/dev/null)"; done
echo "== cgu"
for a in 16200000 16200004 16200008 1620000c 16200030 16200034 16200038 1620003c 162000c4 16200120 16200130; do
  echo "$a $(word $a)"
done
echo "== temperature (sensor control, sensor data, thermal_zone0 in milli-C)"
i=0
while [ $i -lt 6 ]; do
  echo "t$i $(word 16080100) $(word 16080104) $(cat $SYS/sys/class/thermal/thermal_zone0/temp 2>/dev/null)"
  i=$((i + 1)); [ $i -lt 6 ] && sleep 2
done
echo "== end"
EOF
}

remote_speeds() {
	cat <<'EOF'
g0=$(cat "$cf/scaling_governor"); n0=$(cat "$cf/scaling_min_freq"); x0=$(cat "$cf/scaling_max_freq")
avail=$(cat "$cf/scaling_available_frequencies" 2>/dev/null)
low=$(cat "$cf/cpuinfo_min_freq")
[ -n "$g0" ] && [ -n "$n0" ] && [ -n "$x0" ] && [ -n "$low" ] || { echo "ERR no CPU frequency files"; exit 1; }
case " $avail " in *" 800000 "*) ;; *) echo "ERR 800000 not offered: $avail"; exit 1 ;; esac
put_back() {
  echo "$low" > "$cf/scaling_min_freq"; echo "$x0" > "$cf/scaling_max_freq"; echo "$n0" > "$cf/scaling_min_freq"
  echo "$g0" > "$cf/scaling_governor"
  echo "put back: $(cat "$cf/scaling_governor") $(cat "$cf/scaling_min_freq")-$(cat "$cf/scaling_max_freq")"
}
trap put_back EXIT
trap 'exit 1' INT TERM HUP
# well clear of the health guard's minute (cron */5): between 20 s and 4 min 20 s after it
while [ "${I29_GUARD_WAIT:-1}" != 0 ]; do
  m=$(date +%M); s=$(date +%S); p=$(( (${m#0} % 5) * 60 + ${s#0} ))
  [ $p -ge 20 ] && [ $p -le 260 ] && break
  sleep 5
done
echo "start $(date +%H:%M:%S) governor $g0 $n0-$x0, offered: $avail"
echo performance > "$cf/scaling_governor"
echo "$low" > "$cf/scaling_min_freq"
for f in 800000 600000 150000 800000; do
  case " $avail " in *" $f "*) ;; *) echo "skip $f (not offered)"; continue ;; esac
  echo "$f" > "$cf/scaling_max_freq"
  sleep 2
  echo "at $f cur=$(cat "$cf/scaling_cur_freq") gov=$(cat "$cf/scaling_governor") reg=$(word 16200008)"
done
echo "end $(date +%H:%M:%S)"
EOF
}

field() { echo $(( ($1 >> 12) & 0xF )); }

report() {
	local r="$OUT/read.txt" s="$OUT/speeds.txt" ok=1 base="" line f cur reg v t
	if [ -f "$s" ]; then
		echo "== CPU clock register (CGU_PLL0A_CFG1, 0x16200008) at each speed"
		while read -r line; do
			case "$line" in at\ *) ;; *) continue ;; esac
			f=$(echo "$line" | sed 's/^at \([0-9]*\).*/\1/'); cur=$(echo "$line" | sed 's/.*cur=\([0-9]*\).*/\1/')
			reg=$(echo "$line" | sed 's/.*reg=\(0x[0-9a-fA-F]*\).*/\1/')
			case "$reg" in 0x[0-9a-fA-F]*) ;; *) echo "  $f kHz: register not read"; ok=0; continue ;; esac
			[ -n "$base" ] || base=$reg
			local want=-; case $f in 800000) want=2;; 600000) want=3;; 150000) want=9;; esac
			local other=$(( (reg ^ base) & ~0xF000 ))
			printf '  %s kHz (kernel says %s): %s  divider field %d (6.12 driver expects %s), bit 29 %d, other bits changed 0x%08x\n' \
				"$f" "$cur" "$reg" "$(field "$reg")" "$want" $(( (reg >> 29) & 1 )) "$other"
			[ "$cur" = "$f" ] && [ "$(field "$reg")" = "$want" ] && [ $(( (reg >> 29) & 1 )) = 0 ] && [ "$other" = 0 ] || ok=0
		done < "$s"
		grep -E '^(start|end|put back|skip|ERR)' "$s" | sed 's/^/  /'
		[ "$ok" = 1 ] && echo "  VERDICT: as the 6.12 driver expects (only bits 12-15 change, 2/3/9)" \
			|| echo "  VERDICT: DIFFERENT from what the 6.12 driver expects: keep the file, the driver must follow it"
	else
		echo "no speeds.txt yet: tools/hwtest/clock_probe.sh speeds"
	fi
	if [ -f "$r" ]; then
		echo "== temperature: the 6.12 formula (grx500_hwmon.c) on the raw sensor value, next to the stock kernel's"
		while read -r line; do
			case "$line" in t[0-9]\ *) ;; *) continue ;; esac
			set -- $line
			v=$3; t=${4:-}
			case "$v" in 0x[0-9a-fA-F]*) ;; *) echo "  $1: sensor data not read"; continue ;; esac
			local raw=$(( v & 0xFFF )) valid=$(( (v >> 31) & 1 ))
			local ours=$(( (-40000000 - 435356 * (raw - 3800) - 360 * (raw - 3800) * (raw - 3421) + 1) / 1000 ))
			printf '  %s: raw %d (valid bit %d) -> 6.12 says %d.%d C, stock says %s\n' "$1" "$raw" "$valid" \
				$((ours / 1000)) $(( (ours < 0 ? -ours : ours) % 1000 / 100 )) "${t:+$((t / 1000)).$((t % 1000 / 100)) C}"
		done < "$r"
		echo "  Within 2 C of each other: the 6.12 formula is right for this chip. Raw values that never change, or a valid"
		echo "  bit at 0: the stock kernel reads its sensor another way; keep the file."
	else
		echo "no read.txt yet: tools/hwtest/clock_probe.sh read"
	fi
}

case "${1:-}" in
	read)
		i29_connect
		{ remote_common; remote_read; } | i29 'sh -s' | tee "$OUT/read.txt"
		i29_close ;;
	speeds)
		i29_connect
		{ remote_common; remote_speeds; } | i29 'sh -s' | tee "$OUT/speeds.txt"
		i29_close
		report ;;
	report) report ;;
	*) sed -n '2,15s/^# \{0,1\}//p' "$0"; exit 2 ;;
esac
