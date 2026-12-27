#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Read-only / non-destructive verification checklist for i29 Pro Image 18.
# Runs on the live i29 over SSH:
#   ssh root@ROUTER 'sh -s' < tools/hwtest/image18_checks.sh
# Never writes to tx_frames, never triggers scans/reloads/reboots, never prints MACs or keys.

PASS=0
WARN=0
FAIL=0

ok()   { PASS=$((PASS + 1)); printf "  [PASS] %s\n" "$1"; }
warn() { WARN=$((WARN + 1)); printf "  [WARN] %s\n" "$1"; }
fail() { FAIL=$((FAIL + 1)); printf "  [FAIL] %s\n" "$1"; }
info() { printf "  [INFO] %s\n" "$1"; }

printf "== i29 Pro Image 18 verification ==\n"
printf "Date: %s | Uptime: %s\n" "$(date '+%Y-%m-%d %H:%M:%S')" "$(cut -d' ' -f1 /proc/uptime)s"
printf "Kernel: %s\n" "$(uname -r)"

# 1. Kernel / firmware health (0061: HE_MU_OPERATION 0x047A warning gone)
echo "--- 1. Boot & Wi-Fi firmware health ---"
if dmesg | grep -qE "APP_FATAL|Oops|BUG:|Call Trace"; then
	fail "Fatal/Oops/BUG/Call Trace present in dmesg"
else
	ok "No APP_FATAL/Oops/BUG/Call Trace in dmesg"
fi
if dmesg | grep -q "HE_MU_OPERATION (0x047A)"; then
	warn "0x047A warning still in dmesg (expected gone with wave600/0061)"
else
	ok "No HE_MU_OPERATION (0x047A) warning in dmesg"
fi
d16_hits=$(dmesg | grep -c "rx_unknown_sender" 2>/dev/null || echo 0)
info "rx_unknown_sender log lines (datapath/0028): $d16_hits"

# 2. RAM & C consolidation (T245 i29prod + T246 wpa_supplicant AP skip)
echo "--- 2. RAM & C consolidation (T245 / T246) ---"
mem_avail=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
mem_total=$(awk '/^MemTotal:/ {print $2}' /proc/meminfo)
info "MemAvailable: ${mem_avail} kB / MemTotal: ${mem_total} kB"
if [ "${mem_avail:-0}" -ge 24000 ]; then
	ok "MemAvailable >= 24 MB (${mem_avail} kB)"
else
	warn "MemAvailable < 24 MB (${mem_avail} kB)"
fi
if [ -x /usr/sbin/i29prod ]; then
	if /usr/sbin/i29prod --help 2>&1 | grep -q "has-thermal-guard" || [ -f /tmp/i29-thermal.native ]; then
		ok "i29prod native thermal guard active (/tmp/i29-thermal.native)"
	else
		warn "i29prod native thermal guard marker not seen"
	fi
fi
if pidof wpa_supplicant >/dev/null 2>&1; then
	if uci -q show wireless | grep -qE "\.mode='(sta|mesh|adhoc)'$"; then
		ok "wpa_supplicant running (STA/mesh/adhoc interface configured)"
	else
		warn "wpa_supplicant still running in pure AP mode (T246 saves ~3.37 MB)"
	fi
else
	ok "wpa_supplicant stopped in pure AP mode (T246 RAM saving active)"
fi

# 3. UMT adaptive polling & datapath (S17 / datapath/0029 & 0027)
echo "--- 3. UMT adaptive polling & datapath (S17 / 0029) ---"
umt_param=/sys/module/grx500_umt/parameters/umt_adaptive
if [ -f "$umt_param" ]; then
	ok "umt_adaptive knob present (current=$(cat "$umt_param"))"
else
	warn "umt_adaptive knob missing ($umt_param)"
fi
for f in /sys/bus/platform/drivers/grx500-datapath/*/status; do
	[ -f "$f" ] && grep -E "umt_sw|right_auto|rx_csum" "$f" | sed 's/^/  [STAT] /'
done
tx_frames_param=/sys/module/wave600_wifi/parameters/tx_frames
[ -f "$tx_frames_param" ] && info "tx_frames=$(cat "$tx_frames_param") (change ONLY with J1 connected & approval)"

# 4. Wi-Fi F11 survey, F9 RTS, W12 mode, F4 auto-channel, Eco schedule
echo "--- 4. Wi-Fi & helper tooling (F11 / F9 / W12 / F4 / Eco) ---"
for dev in phy0-ap0 phy1-ap0; do
	if iw dev "$dev" info >/dev/null 2>&1; then
		cnt=$(iw dev "$dev" station dump | grep -c "^Station" || echo 0)
		info "$dev stations: $cnt"
		if iw dev "$dev" survey dump 2>/dev/null | grep -q "Survey data"; then
			ok "F11 survey dump responds on $dev"
		else
			warn "F11 survey dump empty on $dev (may populate after a scan)"
		fi
	fi
done
if [ -x /usr/sbin/i29-mode ]; then
	ok "W12 i29-mode present: $(/usr/sbin/i29-mode status 2>/dev/null | tr '\n' ' ')"
else
	warn "W12 /usr/sbin/i29-mode missing"
fi
if [ -x /usr/sbin/i29-auto-channel ]; then
	ok "F4 i29-auto-channel present (dry-run ready)"
else
	warn "F4 /usr/sbin/i29-auto-channel missing"
fi
if [ -x /usr/sbin/i29-cpu-schedule ]; then
	ok "i29-cpu-schedule present"
else
	warn "i29-cpu-schedule missing"
fi

# 5. Temps & uhttpd headers (T241)
echo "--- 5. Thermal & uhttpd security headers (T241) ---"
for z in /sys/class/hwmon/hwmon*; do
	n=$(cat "$z/name" 2>/dev/null)
	for t in "$z"/temp*_input; do
		[ -f "$t" ] && info "$n $(basename "$t"): $(cat "$t") mC"
	done
done
if command -v wget >/dev/null 2>&1; then
	hdr=$(wget -S -q -O /dev/null --no-check-certificate https://127.0.0.1/pro/index.html 2>&1 || true)
	if echo "$hdr" | grep -qiE "x-frame-options|content-security-policy|strict-transport-security"; then
		ok "uhttpd security headers present"
	else
		warn "uhttpd security headers not detected on loopback probe"
	fi
fi
if [ -f /www/pro/app.js.gz ]; then
	ok "Pre-compressed /www/pro/app.js.gz present (T241)"
else
	warn "/www/pro/app.js.gz missing"
fi

# 6. Boot guard & rpcd
echo "--- 6. Boot guard & rpcd ---"
if [ -x /usr/sbin/i29-state ]; then
	info "i29-state: $(/usr/sbin/i29-state status 2>&1 | tr '\n' ' ')"
fi
if ubus list i29pro >/dev/null 2>&1; then
	ok "rpcd i29pro active"
else
	fail "rpcd i29pro missing from ubus"
fi

printf "== Summary: %d PASS, %d WARN, %d FAIL ==\n" "$PASS" "$WARN" "$FAIL"
[ "$FAIL" -eq 0 ]
