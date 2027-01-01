#!/bin/bash
# The /pro/ back end (rpcd i29pro) in a throwaway container.
#
#  1. Its methods on a fake OpenWrt 25.12 (tests/fixtures/port612/owrt: ubus, nl80211, sysfs, nftables), with checks on
#     what they answer and run.
#  2. The nftables rules the plugin and the image write are checked by the real nft (-c).
#
# Usage (repository root, as root in a throwaway container with lua5.1, lua-cjson, nftables):
#   bash tests/integration/rpcd_port612_it.sh
set -u
SRC=${I29_REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}
PLUGIN=$SRC/luci-app-i29-pro/usr/libexec/rpcd/i29pro
FIX=$SRC/tests/fixtures/port612
export LUA_PATH="$SRC/tests/integration/stubs/?.lua;/usr/share/lua/5.1/?.lua;;"
export I29_FAKE_LOG=/tmp/i29_fake.log
fail=0
FAKES="iw ubus nft uci logread hostapd_cli switch_cli ppacmd iptables ebtables wifi"

# Real nft for syntax checks, before the fake takes its name.
REAL_NFT=""
if [ -x /usr/local/bin/nft-real ]; then
	REAL_NFT=/usr/local/bin/nft-real
elif command -v nft >/dev/null 2>&1 && ! grep -q i29_fake "$(command -v nft)"; then
	cp "$(command -v nft)" /usr/local/bin/nft-real && REAL_NFT=/usr/local/bin/nft-real
fi
for c in $FAKES; do
	for d in /usr/sbin /usr/bin /sbin /bin; do rm -f "$d/$c"; done
	install -m 755 "$SRC/tests/integration/port612_fake.sh" "/usr/sbin/$c"
done
mkdir -p /etc/init.d /etc/rc.d /etc/crontabs

key() { printf '%s' "$*" | tr ' /:' '__-'; }

STA5=02:00:00:00:00:11
STA2=02:00:00:00:00:01

# The 22 methods of docs/history/FEATURE_PORT_INVENTORY.md ("Own dependency"), with arguments.
CASES=(
	"getStatus|{}"
	"getFastStatus|{}"
	"getHealth|{}"
	"getHardwareOverview|{}"
	"getSystemOverview|{}"
	"getFirewallOverview|{}"
	"getRadioAdvanced|{}"
	"getRoamingEvents|{}"
	"getStaDetails|{\"ifname\":\"wlan2.1\",\"mac\":\"$STA5\"}"
	"auditClientsHe|{}"
	"scanRf|{\"band\":\"5g\"}"
	"kickStation|{\"ifname\":\"wlan2.1\",\"mac\":\"$STA5\"}"
	"steerStation|{\"ifname\":\"wlan2.1\",\"mac\":\"$STA5\",\"target_ifname\":\"wlan0.1\"}"
	"setTxPowerLimit|{\"tx24\":14,\"tx5\":20}"
	"setStormControl|{\"broadcast\":true,\"multicast\":false}"
	"managePausedMacs|{\"action\":\"pause\",\"mac\":\"$STA2\"}"
	"manageNeighbors|{\"action\":\"add\",\"ifname\":\"wlan2.1\",\"bssid\":\"02:00:00:aa:00:09\",\"ssid\":\"Home\",\"channel\":44}"
	"manageKnownMacs|{\"action\":\"approve_all\"}"
	"manageMultiPsk|{\"section\":\"radio1_0\",\"action\":\"add\",\"label\":\"Kids\",\"key\":\"kids-passphrase\"}"
	"serviceAction|{\"name\":\"i29fake\",\"action\":\"restart\"}"
	"startIperf3|{}"
)
printf '#!/bin/sh\necho "i29fake $*" >> %s\n' "$I29_FAKE_LOG" > /etc/init.d/i29fake
chmod 755 /etc/init.d/i29fake

# Keys whose value comes from the container, not from the fixtures.
NORM='
local cjson = require "cjson"
local VOLATILE = { system = true, history = true, rollback = true, services = true, ts = true,
	mem_avail_kb = true, cpufreq = true, iperf3_available = true,
	-- read from the host kernel of the test machine: /proc/modules, /proc/sys/net
	sysctl_hardened = true, leds = true }
local function canon(v)
	if type(v) == "table" then
		local keys, arr = {}, (#v > 0)
		for k in pairs(v) do keys[#keys + 1] = k end
		if arr then
			local out = {}
			for i = 1, #v do out[i] = canon(v[i]) end
			return "[" .. table.concat(out, ",") .. "]"
		end
		table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
		local out = {}
		for _, k in ipairs(keys) do
			if not VOLATILE[k] then out[#out + 1] = cjson.encode(tostring(k)) .. ":" .. canon(v[k]) end
		end
		return "{" .. table.concat(out, ",") .. "}"
	end
	return cjson.encode(v)
end
local raw = io.read("*a")
local ok, v = pcall(cjson.decode, raw)
io.write(ok and canon(v) or ("UNPARSABLE " .. raw), "\n")'

run_case() { # $1 method, $2 args, $3 out prefix
	rm -rf /tmp/i29_* /etc/i29pro_* /etc/hostapd.psk.* /tmp/i29_fake_nft_last
	: > "$I29_FAKE_LOG"
	echo "$2" | lua5.1 "$PLUGIN" call "$1" 2>&1 | lua5.1 -e "$NORM" > "$3.json"
	grep -v '^i29fake\|^logger' "$I29_FAKE_LOG" > "$3.log"
}

# ---- 1. 6.12 --------------------------------------------------------------------------------
echo "=== 1. OpenWrt 25.12 / Linux 6.12 (fake ubus, nl80211, sysfs, nftables)"
OW=/tmp/fake-owrt
SYS=/tmp/fake-sys
rm -rf "$OW" "$SYS"; mkdir -p "$OW"
cp "$FIX"/owrt/cmd/* "$OW/"
# sysfs: two PCIe functions of the WAVE600, their phys and hwmon sensors, two DSA ports, a bridge.
P0=$SYS/sys/devices/pci0000:00/0000:00:00.0/0000:01:00.0
P1=$SYS/sys/devices/pci0000:02/0000:02:00.0/0000:03:00.0
mkdir -p "$P0" "$P1" "$SYS/sys/class/ieee80211" "$SYS/sys/class/hwmon/hwmon0" "$SYS/sys/class/hwmon/hwmon1" \
	"$SYS/sys/class/hwmon/hwmon2" "$SYS/sys/class/thermal/thermal_zone0" "$SYS/proc/net"
mkdir -p "$SYS/sys/class/ieee80211/phy0" "$SYS/sys/class/ieee80211/phy1"
ln -s "$P0" "$SYS/sys/class/ieee80211/phy0/device"
ln -s "$P1" "$SYS/sys/class/ieee80211/phy1/device"
echo wave600 > "$SYS/sys/class/hwmon/hwmon0/name"; echo 79000 > "$SYS/sys/class/hwmon/hwmon0/temp1_input"
ln -s "$P1" "$SYS/sys/class/hwmon/hwmon0/device"	# 5 GHz function
echo wave600 > "$SYS/sys/class/hwmon/hwmon1/name"; echo 83000 > "$SYS/sys/class/hwmon/hwmon1/temp1_input"
ln -s "$P0" "$SYS/sys/class/hwmon/hwmon1/device"	# 2.4 GHz function
echo nvme > "$SYS/sys/class/hwmon/hwmon2/name"; echo 30000 > "$SYS/sys/class/hwmon/hwmon2/temp1_input"
echo 71500 > "$SYS/sys/class/thermal/thermal_zone0/temp"
netdev() { # name rx tx [carrier speed duplex]
	local d=$SYS/sys/class/net/$1
	mkdir -p "$d/statistics" "$d/queues/rx-0"
	echo "$2" > "$d/statistics/rx_bytes"; echo "$3" > "$d/statistics/tx_bytes"
	echo 2 > "$d/statistics/rx_crc_errors"; echo 5 > "$d/statistics/rx_dropped"; echo 1 > "$d/statistics/tx_dropped"
	echo 0 > "$d/statistics/rx_errors"; echo 77 > "$d/statistics/multicast"
	[ -n "${4:-}" ] && { echo "$4" > "$d/carrier"; echo "$5" > "$d/speed"; echo "$6" > "$d/duplex"; }
	echo 0 > "$d/queues/rx-0/rps_cpus"
}
netdev lan0 1000 2000 1 1000 full
netdev lan1 0 0 0 -1 unknown
netdev phy1-ap0 3000 4000
netdev phy0-ap0 5000 6000
netdev br-lan 7000 8000
mkdir -p "$SYS/sys/class/net/br-lan/brif/lan0" "$SYS/sys/class/net/br-lan/brif/phy1-ap0"
echo 0x1 > "$SYS/sys/class/net/br-lan/brif/lan0/port_no"
echo 0x3 > "$SYS/sys/class/net/br-lan/brif/phy1-ap0/port_no"
# struct __fdb_entry x3, big-endian: a client on LAN0 (age 12.00 s), a Wi-Fi client, a local entry.
printf '\x02\x00\x00\x00\x00\x21\x01\x00\x00\x00\x04\xb0\x00\x00\x00\x00' > "$SYS/sys/class/net/br-lan/brforward"
printf '\x02\x00\x00\x00\x00\x11\x03\x00\x00\x00\x00\x64\x00\x00\x00\x00' >> "$SYS/sys/class/net/br-lan/brforward"
printf '\x58\xd9\xd5\x00\x00\x20\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00' >> "$SYS/sys/class/net/br-lan/brforward"
cat > "$SYS/proc/net/nf_conntrack" <<'EOF'
ipv4     2 tcp      6 431999 ESTABLISHED src=192.168.1.20 dst=1.1.1.1 sport=1 dport=443 [OFFLOAD] mark=0 zone=0 use=3
ipv4     2 tcp      6 431999 ESTABLISHED src=192.168.1.21 dst=1.1.1.1 sport=2 dport=443 [HW_OFFLOAD] mark=0 zone=0 use=3
ipv4     2 udp      17 30 src=192.168.1.22 dst=1.1.1.1 sport=3 dport=53 mark=0 zone=0 use=2
EOF
printf 'name : cbc(aes)\ndriver : safexcel-cbc-aes\n' > "$SYS/proc/crypto"

export I29_FAKE_DIR=$OW I29_SYSROOT=$SYS
OUT=/tmp/port612-owrt
rm -rf "$OUT"; mkdir -p "$OUT"
for c in "${CASES[@]}"; do
	meth=${c%%|*}; args=${c#*|}
	rm -rf /tmp/i29_* /etc/i29pro_* /etc/hostapd.psk.* /tmp/i29_fake_nft_last
	: > "$I29_FAKE_LOG"
	echo "$args" | lua5.1 "$PLUGIN" call "$meth" > "$OUT/$meth.json" 2>&1
	cp "$I29_FAKE_LOG" "$OUT/$meth.log"
	[ -f /tmp/i29_fake_nft_last ] && cp /tmp/i29_fake_nft_last "$OUT/$meth.nft"
done

lua5.1 - "$OUT" <<'LUA' || fail=1
local cjson = require "cjson"
local dir = arg[1]
local bad = 0
local function load(m)
	local f = assert(io.open(dir .. "/" .. m .. ".json")); local s = f:read("*a"); f:close()
	local ok, v = pcall(cjson.decode, s)
	if not ok then print("  FAIL " .. m .. ": not JSON: " .. s:sub(1, 200)); bad = bad + 1; return {} end
	return v
end
local function log(m)
	local f = io.open(dir .. "/" .. m .. ".log"); if not f then return "" end
	local s = f:read("*a"); f:close(); return s
end
local function check(m, cond, what)
	if cond then print("  ok   " .. m .. ": " .. what) else print("  FAIL " .. m .. ": " .. what); bad = bad + 1 end
end
local function has(s, needle) return s:find(needle, 1, true) ~= nil end

local st = load("getStatus")
check("getStatus", st.ports and st.ports[1].name == "lan0" and st.ports[1].up == true and st.ports[1].speed == 1000 and st.ports[1].socket == "LAN0", "LAN0 socket up at 1000 Mbit/s")
check("getStatus", st.ports and st.ports[2].name == "lan1" and st.ports[2].up == false and st.ports[2].speed == 0, "LAN1 socket down")
check("getStatus", st.thermal and st.thermal.rf24_temp_c == 83 and st.thermal.rf5_temp_c == 79 and st.thermal.temp_c == 83, "radio temperatures matched to their band through the PCIe path")
check("getStatus", st.netdev and st.netdev.eth1 and st.netdev.eth1.rx_bytes == 1000 and st.netdev["wlan2.1"].tx_bytes == 4000 and st.netdev["wlan0.1"].rx_bytes == 5000, "netdev keys kept for /pro/ (eth1 = LAN0, wlanX.1 = primary SSIDs)")
check("getStatus", st.ppa and st.ppa.backend == "flowtable" and st.ppa.route_hw == 1 and st.ppa.route_sw == 2 and st.ppa.lan_enabled == true, "flow offload counted from conntrack")
local radios, slots = st.radios or {}, {}
for _, r in ipairs(radios) do slots[r.ifname] = r.dev end
check("getStatus", slots["wlan2.1"] == "phy1-ap0" and slots["wlan0.1"] == "phy0-ap0" and slots["wlan0.2"] == "phy0-ap1", "radios shown under the stock slot names")
local sta5
for _, s in ipairs(st.stations or {}) do if s.mac == "02:00:00:00:00:11" then sta5 = s end end
check("getStatus", sta5 and sta5.ifname == "wlan2.1" and sta5.band == "5 GHz" and sta5.rx_mbps == 864.8 and sta5.signal == -51, "5 GHz station read with nl80211")
check("getStatus", st.security and st.security.ratelimit_active == true and st.security.ssh_ratelimit_drops == 176 and st.security.web_ratelimit_drops == 4, "fw4 rate limit counters")
check("getStatus", st.health and st.health.platform == "owrt" and st.health.checks.temp_ok == true and st.health.checks.steerd == true, "health checks of the access point on 6.12")
check("getStatus", st.health and st.health.checks.thermal_guard == false and has(table.concat(st.health.alerts, ";"), "i29-thermal stopped"), "missing thermal guard reported")
check("getStatus", not has(log("getStatus"), "switch_cli") and not has(log("getStatus"), "iwlwav") and not has(log("getStatus"), "ppacmd") and not has(log("getStatus"), "iptables"), "no stock command run")

local fs_ = load("getFastStatus")
check("getFastStatus", fs_.ports and fs_.ports[1].name == "lan0" and fs_.thermal.rf5_temp_c == 79, "same data as getStatus")
local he = load("getHealth")
check("getHealth", he.platform == "owrt" and type(he.alerts) == "table", "answers")

local hw = load("getHardwareOverview")
local mac_ok = hw.gswip_macs and #hw.gswip_macs == 2 and hw.gswip_macs[1].mac == "02:00:00:00:00:21"
	and hw.gswip_macs[1].port_label == "LAN0 (PoE)" and hw.gswip_macs[1].age == 12 and hw.gswip_macs[2].port_label == "Wi-Fi wlan2.1"
check("getHardwareOverview", mac_ok, "bridge table read from brforward, local entry left out")
check("getHardwareOverview", hw.rf_thermals and hw.rf_thermals.soc_c == 72 and hw.rf_thermals.rf24_c == 83 and hw.rf_thermals.rf5_c == 79, "SoC and radio temperatures")
check("getHardwareOverview", hw.tx_limit and hw.tx_limit.live_5_dbm == 20 and hw.tx_limit.live_24_dbm == 17, "live TX power from nl80211")

local so = load("getSystemOverview")
local prot = {}
for _, s in ipairs(so.services or {}) do prot[s.name] = s.protected end
check("getSystemOverview", so.hostname ~= nil and so.security ~= nil, "answers")
local fw = load("getFirewallOverview")
check("getFirewallOverview", fw.backend == "nftables" and has(fw.ratelimit_raw or "", "i29_ssh_rl") and fw.defaults and fw.defaults.syn_flood == true, "fw4 chain shown, UCI parsed")

local ra = load("getRadioAdvanced")
local r5, r2 = ra.radios and ra.radios["5g"] or {}, ra.radios and ra.radios["24g"] or {}
check("getRadioAdvanced", r5.channel == 36 and r5.bw_mhz == 80 and r5.noise_dbm == -92 and r5.bss_load_pct == 23 and r5.tx_ant == 2 and #r5.dfs_radar_events == 1, "5 GHz from iw info, survey, phy antennas, radar log")
check("getRadioAdvanced", r2.channel == 11 and r2.bss_load_pct == 61 and r2.vap_mcast_tx == 77 and r2.source == "nl80211", "2.4 GHz")

local ro = load("getRoamingEvents")
local ev = ro.events or {}
check("getRoamingEvents", #ev == 2 and ev[1].ifname == "wlan0.1" and ev[1].event == "disconnected" and ev[2].ifname == "wlan2.1" and ev[2].band == "5 GHz", "hostapd events mapped to the slot names")

local sd = load("getStaDetails")
check("getStaDetails", sd.ok == true and sd.he_supported == true and sd.phy_mode == "Wi-Fi 6 (802.11ax)" and sd.nss == 2 and sd.cbw_mhz == 80 and sd.dl_rate_mbps == 1200.9 and sd.key_mgmt == "WPA2-PSK", "HE client from nl80211 + hostapd flags")
local au = load("auditClientsHe")
check("auditClientsHe", au.ok and au.summary.total == 2 and au.summary.wifi6 == 1 and au.summary.wifi4 == 1 and au.summary.mimo2x2 == 1, "summary over both bands")
local au2
for _, c in ipairs(au.clients or {}) do if c.mac == "02:00:00:00:00:01" then au2 = c end end
check("auditClientsHe", au2 and au2.phy_mode == "Wi-Fi 4 (802.11n)" and au2.nss == 1 and au2.key_mgmt == "WPA2-PSK", "2.4 GHz client (sae-mixed without MFP)")
check("scanRf", has(log("scanRf"), "iw dev phy1-ap0 scan ap-force") and load("scanRf").ifname == "wlan2.1", "scan on the real 5 GHz interface")

local k = load("kickStation")
check("kickStation", k.ok == true and has(log("kickStation"), 'ubus call hostapd.phy1-ap0 del_client') and has(log("kickStation"), '"addr":"02:00:00:00:00:11"'), "del_client through ubus")
local sr = load("steerStation")
check("steerStation", sr.ok == true and sr.target_bssid == "58:d9:d5:00:00:21" and sr.target_channel == 11
	and has(log("steerStation"), "bss_transition_request") and has(log("steerStation"), "58d9d500002100000000510b0e"), "BTM request with the 2.4 GHz neighbour")
local tx = load("setTxPowerLimit")
local txl = log("setTxPowerLimit")
check("setTxPowerLimit", tx.ok == true and has(txl, "iw phy phy0 set txpower limit 1400") and has(txl, "iw phy phy1 set txpower limit 2000")
	and has(txl, "uci set wireless.radio1.txpower=20"), "iw phy + uci, per band")
local sc = load("setStormControl")
check("setStormControl", sc.ok == true and sc.broadcast == true and sc.multicast == false and has(log("setStormControl"), "i29_storm_bc"), "nftables bridge rule")
local pm = load("managePausedMacs")
check("managePausedMacs", pm.ok == true and has(log("managePausedMacs"), "elements = { 02:00:00:00:00:01 }") and not has(log("managePausedMacs"), "ebtables"), "nftables bridge set instead of ebtables")
local nb = load("manageNeighbors")
check("manageNeighbors", nb.ok == true and has(log("manageNeighbors"), "ubus call hostapd.phy1-ap0 rrm_nr_set") and has(log("manageNeighbors"), "020000aa000900000000802c0e")
	and has(log("manageNeighbors"), 'ubus call hostapd.phy0-ap0 rrm_nr_set {"list":[]}'), "802.11k list per SSID through ubus")
local km = load("manageKnownMacs")
check("manageKnownMacs", km.ok == true and #km.known_macs == 2, "stations of every SSID approved")
local mp = load("manageMultiPsk")
check("manageMultiPsk", mp.ok == true and has(log("manageMultiPsk"), "uci set wireless.i29psk_radio1_0_1=wifi-station") and has(log("manageMultiPsk"), "wireless.i29psk_radio1_0_1.iface=radio1_0"), "key written as a wifi-station section")
check("serviceAction", load("serviceAction").ok == true, "init script run")
check("startIperf3", load("startIperf3").ok == false, "iperf3 absent: says so")
os.exit(bad == 0 and 0 or 1)
LUA

# ---- 2b. every control of /pro/ has an effect, or says no (docs/history/PRO_UI_AUDIT_6.12.md) ------------
echo "=== 1b. OpenWrt 25.12: a control acts or refuses, and shows what the system says"
CPU=$SYS/sys/devices/system/cpu/cpu0/cpufreq
R=""; L=""
t() { # $1 = method, $2 = arguments; keeps /etc
	: > "$I29_FAKE_LOG"; R=$(echo "$2" | lua5.1 "$PLUGIN" call "$1" 2>&1); L=$(cat "$I29_FAKE_LOG")
}
want() { case $R in *"$2"*) echo "  ok   $1" ;; *) echo "  FAIL $1: $(echo "$R" | cut -c1-300)"; fail=1 ;; esac; }
wantno() { case $R in *"$2"*) echo "  FAIL $1: $(echo "$R" | cut -c1-300)"; fail=1 ;; *) echo "  ok   $1" ;; esac; }
ran() { case $L in *"$2"*) echo "  ok   $1" ;; *) echo "  FAIL $1: not run: $2"; echo "$L" | tail -5; fail=1 ;; esac; }
notran() { case $L in *"$2"*) echo "  FAIL $1: run: $(echo "$L" | grep -F -- "$2" | head -2)"; fail=1 ;; *) echo "  ok   $1" ;; esac; }
late() { sleep 1; L=$(cat "$I29_FAKE_LOG"); }	# what a program left behind has run in the meantime
answer() { cat > "$OW/$(key "$1")"; } # what a fake command prints from now on (nothing = option not set)
for c in tc iw i29-wifi-reload; do install -m 755 "$SRC/tests/integration/port612_fake.sh" "/usr/sbin/$c"; done
find /etc -maxdepth 1 -name 'i29pro_*' -type f -delete

t setCpuProfile '{"profile":"eco"}'; want "CPU: refused without a cpufreq driver" '"ok":false'
[ ! -e /etc/i29pro_cpu.profile ] && echo "  ok   CPU: nothing written then" || { echo "  FAIL profile written"; fail=1; }
mkdir -p "$CPU"; echo userspace > "$CPU/scaling_governor"; echo "150000 600000 800000" > "$CPU/scaling_available_frequencies"
echo 800000 | tee "$CPU/scaling_cur_freq" "$CPU/scaling_max_freq" "$CPU/cpuinfo_max_freq" >/dev/null; echo 150000 > "$CPU/scaling_min_freq"
t getHardwareOverview '{}'; want "CPU: no profile chosen is said" '"profile":"default"'; want "CPU: the kernel's governor" '"governor":"userspace"'
t setCpuProfile '{"profile":"balanced"}'; want "CPU: profile set" '"ok":true'
[ "$(cat "$CPU/scaling_governor") $(cat "$CPU/scaling_min_freq")" = "conservative 600000" ] && echo "  ok   CPU: governor and minimum written" || { echo "  FAIL CPU files"; fail=1; }
ln -sf /proc/version "$CPU/scaling_min_freq"	# a minimum that never changes
t setCpuProfile '{"profile":"eco"}'; want "CPU: a minimum that the kernel keeps is reported" 'The kernel kept a minimum'
ln -sf /proc/version "$CPU/scaling_governor"	# a file that takes no write
t setCpuProfile '{"profile":"performance"}'; want "CPU: a refusal by the kernel is reported" 'refused the governor'

t setUplinkWatchdog '{"enabled":true,"ip1":"192.168.1.1","ip2":"","interval_s":10}'; want "uplink watchdog: one check a minute at most" '"interval_s":60'
# F8: an action only for addresses that answer now; a Wi-Fi that the health guard holds off stays its business
install -m 755 "$SRC/tests/integration/port612_fake.sh" /usr/sbin/ping; echo 1 > "$OW/$(key 'ping -c 2 -W 2 192.0.2.1').rc"
t setUplinkWatchdog '{"enabled":true,"ip1":"192.0.2.1","ip2":"","action":"wifi_off"}'; want "watch: no action for an address that does not answer" 'No answer from these addresses now'
grep -q '^action=alert$' /etc/i29pro_uplink.conf && grep -q '^ip1=192.168.1.1$' /etc/i29pro_uplink.conf && echo "  ok   watch: the former setting stays" || { echo "  FAIL $(cat /etc/i29pro_uplink.conf)"; fail=1; }
t setUplinkWatchdog '{"enabled":true,"ip1":"192.0.2.1","ip2":"","action":"alert"}'; want "watch: an alert may wait for one that is not there yet" '"ok":true'
t setUplinkWatchdog '{"enabled":true,"ip1":"192.0.2.1","ip2":"192.0.2.2","action":"wifi_off"}'; want "watch: one that answers is enough" '"action":"wifi_off"'
t setUplinkWatchdog '{"enabled":true,"ip1":"192.0.2.2","ip2":"","action":"wifi_restart"}'; want "watch: the former action, that did nothing, is refused" 'Invalid action'
: > /tmp/i29_uplink.wifi_off; : > /tmp/i29_uplink.seen
t getExtendedStatus '{}'; want "watch: the page is told that the Wi-Fi is off" '"wifi_off":true'
t setUplinkWatchdog '{"enabled":false,"ip1":"192.0.2.1","ip2":"","action":"wifi_off"}'; want "watch: switched off" '"enabled":false'
[ -e /tmp/i29_uplink.wifi_off ] && [ ! -e /tmp/i29_uplink.seen ] && echo "  ok   watch: the health guard is left to switch the Wi-Fi on again" || { echo "  FAIL $(ls /tmp/i29_uplink.*)"; fail=1; }
rm -f /tmp/i29_uplink.wifi_off; sed -i 's/^action=.*/action=wifi_restart/' /etc/i29pro_uplink.conf
t getExtendedStatus '{}'; want "watch: the former action is an alert only" '"action":"alert"'
t setWebTimeout '{"timeout_s":3600}'; want "web timeout" '"timeout_s":3600'; notran "web timeout: rpcd's own timeout is never raised" "timeout=3600"
echo 3600 | answer 'uci -q get rpcd.@rpcd[0].timeout'
t setWebTimeout '{"timeout_s":0}'; ran "web timeout: a dangerous old value is repaired" "uci set rpcd.@rpcd[0].timeout=30"

# The speed limits (W32): the commands here, the real rules and real frames in guests612_it.sh
rate() { t setQosConfig "{\"section\":\"$1\",\"down_kbps\":$2,\"up_kbps\":$3,\"dev_down_kbps\":$4,\"dev_up_kbps\":$5}"; }
rate radio1_0 50000 0 0 0
ran "speed limit: on the interface that hostapd runs" "tc qdisc replace dev phy1-ap0 root cake bandwidth 50000kbit"; want "speed limit: a refusal by the kernel is reported" '"ok":false'
notran "speed limit: no nftables rule for the download of a whole network" "table netdev i29_rates {"
echo 'qdisc cake 8001: dev phy1-ap0 root refcnt 2 bandwidth 50Mbit besteffort dual-dsthost' | answer 'tc qdisc show'
rate radio1_0 50000 0 0 0; want "speed limit: what the kernel runs is read back" '"live":true'
rate radio1_0 10500 0 0 0; want "speed limit: another number in the kernel is not what was asked for" '"ok":false'
t getQosConfig '{}'; want "speed limit: and the page is told" '"live":false'
rate radio1_0 0 0 0 0; ran "speed limit: 0 removes it" "tc qdisc del dev phy1-ap0 root"
: | answer 'tc qdisc show'
rate radio0_0 0 8000 2000 1000
ran "speed limit: upwards, where the frames come in" 'type filter hook ingress device "phy0-ap0"'; ran "speed limit: downwards, where they leave" 'type filter hook egress device "phy0-ap0"'
ran "speed limit: one meter for each device, by its address" "update @up_radio0_0 { ether saddr limit rate over 125000 bytes/second burst 131072 bytes } drop"; want "speed limit: rules run" '"live":true'
ran "speed limit: ARP and the keys of the Wi-Fi always pass" "ether type { arp, 0x888e } accept"; ran "speed limit: and what goes to all" "ether daddr & 01:00:00:00:00:00 == 01:00:00:00:00:00 accept"
again() { : > "$I29_FAKE_LOG"; lua5.1 "$PLUGIN" --reapply; L=$(cat "$I29_FAKE_LOG"); }
again; notran "speed limit: good rules are left alone" "nft -f"
# The interface of the main network, switched off, stays and belongs to the next one: its limits must not
STATUS='ubus call network.wireless status'; cp "$OW/$(key "$STATUS")" /tmp/status-r
printf '{"radio0":{"config":{"band":"2g"},"interfaces":[{"section":"radio0_1","ifname":"phy0-ap0","config":{"mode":"ap"}}]}}\n' | answer "$STATUS"
again; ran "speed limit: rules left on an interface that changed hands go" "delete table netdev i29_rates"; notran "speed limit: and are not written for the new one" "table netdev i29_rates {"
echo 'qdisc cake 8001: dev phy0-ap0 root refcnt 2 bandwidth 5Mbit besteffort dual-dsthost' | answer 'tc qdisc show'; again; ran "speed limit: cake too" "tc qdisc del dev phy0-ap0 root"
answer "$STATUS" < /tmp/status-r; : | answer 'tc qdisc show'; again; ran "speed limit: the main network is back, with its rules" "chain up_net_radio0_0 {"
rate radio0_0 0 8000 2000 1000
notran "speed limit: nothing on the bridge" 'device "br-lan"'; notran "speed limit: nothing on a socket" 'device "lan'
for bad in '"section":"br-lan","down_kbps":5000' '"section":"radio0_5","down_kbps":5000' '"section":"radio0_0","down_kbps":499' '"section":"radio0_0","up_kbps":1000001' '"section":"radio0_0","up_kbps":-1' '"section":"radio0_0","up_kbps":600.5'; do
	t setQosConfig "{$bad}"; want "speed limit refused: $bad" '"ok":false'; notran "and nothing done" "nft -f"
done
grep -qx 'radio0_0=0,8000,2000,1000' /etc/i29pro_qos.conf && [ "$(grep -c . /etc/i29pro_qos.conf)" = 1 ] && echo "  ok   speed limits: only what is in force is in the file" || { echo "  FAIL $(cat /etc/i29pro_qos.conf)"; fail=1; }
rate radio0_0 0 0 0 0; ran "speed limit: the last one takes the table away" "delete table netdev i29_rates"; notran "and no empty table stays" "table netdev i29_rates {"

t setLanPortSpeed '{"iface":"lan1","mode":"100f"}'; want "LAN socket" '"ok":true'
ran "LAN socket: through netifd" "network.i29port_lan1.speed=100"; ran "LAN socket: negotiation stays on" "network.i29port_lan1.autoneg=1"
t setLanPortSpeed '{"iface":"eth1","mode":"100f"}'; want "LAN socket: stock names refused" '"ok":false'
t getExtendedStatus '{}'; want "LAN sockets shown" '"lan_ports":[{'

t setLoadBalance '{"enabled":true,"max_clients":20,"kick_below_rssi":-85}'; ran "client limit: written for hostapd" "wireless.radio1_0.maxassoc=20"
t setLoadBalance '{"enabled":true,"max_clients":65,"kick_below_rssi":-85}'; want "client limit: the driver's 64 is the top" '1-64'
# 127 devices for each band (0072 of the driver): written for i29-net-tune, told to the driver at once, no cut of the Wi-Fi
KNOB=$SYS/sys/module/wave600_wifi/parameters/max_clients
is() { [ "$2" = "$3" ] && echo "  ok   $1" || { echo "  FAIL $1: $2, not $3"; fail=1; }; }
t setMaxClients '{"max_clients":127}'; want "127 devices: refused by a driver without the choice" 'cannot change it'
[ ! -e /etc/i29pro_max_clients ] && echo "  ok   nothing written then" || { echo "  FAIL /etc/i29pro_max_clients written"; fail=1; }
t getStatus '{}'; want "the page does not show it then" '"more_clients":false'
mkdir -p "${KNOB%/*}"; echo 64 > "$KNOB"
t getStatus '{}'; want "shown with this driver" '"more_clients":true'; want "64 at the start" '"max_clients":64'
for no in 0 32 65 128 100.5; do t setMaxClients "{\"max_clients\":$no}"; want "devices of a band: $no refused" '64 or 127'; done
is "and the driver keeps 64" "$(cat "$KNOB")" 64
cp "$OW/uci_show_wireless" /tmp/uci.keep; sed -i '/maxassoc/d' "$OW/uci_show_wireless"
t setMaxClients '{"max_clients":127}'; want "127 devices" '"max_clients":127'; late; notran "127 devices: the Wi-Fi goes on" "i29-wifi-reload"; notran "127 devices: no setting of a network" "uci commit"
is "told to the driver" "$(cat "$KNOB")" 127; is "and written for the next start" "$(cat /etc/i29pro_max_clients)" 127
t setLoadBalance '{"enabled":true,"max_clients":128,"kick_below_rssi":-85}'; want "client limit: 127 is the top now" '1-127'
printf "wireless.radio0_0.maxassoc='64'\nwireless.radio0_1.maxassoc='20'\nwireless.radio1_0.maxassoc='64'\n" >> "$OW/uci_show_wireless"
t setMaxClients '{"max_clients":127}'; for s in radio0_0 radio1_0; do ran "a network that had the former top loses it: $s" "uci -q delete wireless.$s.maxassoc"; done; notran "one with a limit of its own keeps it" "radio0_1.maxassoc"; want "that one has the usual way back" '"guard_armed":true'
t setMaxClients '{"max_clients":64}'; notran "back to 64: the networks are left alone" "maxassoc"; is "back to 64" "$(cat "$KNOB") $(cat /etc/i29pro_max_clients)" "64 64"
N0='"band":"24g","ssid":"Home","encryption":"psk2-aes","key":"secret-key-1"'
t setPrimarySsid "{$N0,\"maxassoc\":20}"; ran "a network with its own limit" "uci set wireless.radio0_0.maxassoc=20"
t setPrimarySsid "{$N0,\"maxassoc\":64}"; ran "the top is no limit of its own" "uci -q delete wireless.radio0_0.maxassoc"; notran "and is not written" "uci set wireless.radio0_0.maxassoc"
ln -sf /proc/version "$KNOB"; t setMaxClients '{"max_clients":127}'; want "a driver that refuses is reported" 'refused it'; rm "$KNOB"; echo 64 > "$KNOB"
# what i29-net-tune says to the driver at each start
tune() { I29_NET_TUNE=/none I29_MAX_CLIENTS=/tmp/most sh "$SRC/research/kernel-6.12/files/etc/init.d/i29-net-tune" apply; is "at the start, $1" "$(cat "$KNOB")" "$2"; }
echo 127 > /tmp/most; tune "127 was chosen" 127; rm /tmp/most; tune "nothing was chosen" 64
for no in 0 128 "127;reboot" ""; do echo 1 > "$KNOB"; echo "$no" > /tmp/most; tune "\"$no\" in the file" 64; done
cp /tmp/uci.keep "$OW/uci_show_wireless"; rm -f "$KNOB" /etc/i29pro_max_clients /tmp/most
for m in 'setDhcpPool|{"enabled":true}' 'setWanMacClone|{"mac":"02:00:00:00:00:01"}' 'managePortForward|{"action":"add","src_dport":80,"dest_ip":"192.168.1.2","dest_port":80}'; do
	t "${m%%|*}" "${m#*|}"; want "${m%%|*}: refused on an access point" 'access point'; notran "${m%%|*}: nothing written" "uci set"
done
t setStaBridge '{"enabled":true,"band":"5g","ssid":"x"}'; want "client bridge refused" '"ok":false'
t setRadiusSsid '{"band":"5g","auth_server":"192.168.1.9","auth_secret":"s"}'; want "WPA-Enterprise refused without EAP in hostapd" '"ok":false'
printf '#!/bin/sh\n[ "$1" = -veap ]\n' > /usr/sbin/hostapd; chmod 755 /usr/sbin/hostapd
t setRadiusSsid '{"band":"5g","auth_server":"192.168.1.9","auth_secret":"s"}'; want "WPA-Enterprise with it" '"ok":true'
E="uci -q get wireless.radio1_0.encryption"; C="$OW/$(key 'ubus call hostapd.phy1-ap0 get_clients {}')"; cp "$OW/$(key "$E")" /tmp/enc.keep; cp "$C" /tmp/clients.keep
for e in 'wpa2 true WPA2-Enterprise' 'wpa3 true WPA3-Enterprise' 'wpa3-mixed true WPA3-Enterprise' 'wpa3-mixed false WPA2-Enterprise' 'sae-mixed false WPA2-PSK' 'none false Open'; do
	set -- $e; answer "$E" <<< "$1"; sed "s/\"mfp\":[a-z]*/\"mfp\":$2/g" /tmp/clients.keep > "$C"
	t getStaDetails "{\"ifname\":\"wlan2.1\",\"mac\":\"$STA5\"}"; want "a device of a network \"$1\", protected frames: $2" "\"key_mgmt\":\"$3"
done
cp /tmp/enc.keep "$OW/$(key "$E")"; cp /tmp/clients.keep "$C"

t setWifiTuning '{"dtim_period":3,"bss_transition":true,"beacon_int":100,"fragm_threshold":1000,"rts_threshold":2347,"short_preamble":true,"max_inactivity":600,"wmm":false,"uapsd":true}'
ran "tuning: the preamble goes to the SSID" "uci set wireless.radio1_0.short_preamble=1"; notran "tuning: no option OpenWrt ignores" "fragm_threshold=1000"; notran "tuning: WMM cannot be turned off" "wmm=0"
notran "tuning: rts_threshold is hostapd's, which gave up with it" "rts_threshold=2347"; ran "tuning: a saved one is removed" "uci -q delete wireless.radio1.rts_threshold"
# U-APSD: hostapd announces it only on a driver that says it can (0074), which takes its parameter when it is loaded (E97)
APSD=$SYS/sys/module/wave600_wifi/parameters/uapsd
t getStatus '{}'; want "U-APSD: closed with a driver that does not have it" '"uapsd_switch":false'
t setWifiTuning '{"dtim_period":3,"bss_transition":true,"uapsd":true}'; notran "U-APSD: nothing written then" "radio1_0.uapsd"
echo N > "$APSD"; t getStatus '{}'; want "U-APSD: closed without its parameter" '"uapsd_switch":false'
echo Y > "$APSD"; t getStatus '{}'; want "U-APSD: open with it" '"uapsd_switch":true'
t setWifiTuning '{"dtim_period":3,"bss_transition":true,"uapsd":false}'; ran "U-APSD off, 2.4 GHz" "uci set wireless.radio0_0.uapsd=0"; ran "U-APSD off, 5 GHz" "uci set wireless.radio1_0.uapsd=0"
t setWifiTuning '{"dtim_period":3,"bss_transition":true}'; notran "U-APSD: a request without it leaves it alone" "radio1_0.uapsd"
rm "$APSD"
# Closed until its trial on the i29 (E86), then opened there by a line of a file
W='"dtim_period":3,"bss_transition":true'
rm -f /etc/i29pro_trials.conf
t setWifiTuning "{$W,\"rts_threshold\":500}"; want "RTS threshold: the rest is applied" '"ok":true'; notran "RTS threshold closed: not written" "radio1.rts=500"
for no in "" "rts2" "#rts"; do printf '%s\n' "$no" > /etc/i29pro_trials.conf; t getStatus '{}'; want "caps: closed with \"$no\" in the file" '"rts":false'; done
printf 'other\nrts\n' > /etc/i29pro_trials.conf; t getStatus '{}'; want "caps: opened by its name" '"rts":true'; want "no threshold in the driver: 2347" '"rts_threshold":2347'
t setWifiTuning "{$W,\"rts_threshold\":500}"; ran "RTS threshold: 2.4 GHz" "uci set wireless.radio0.rts=500"; ran "RTS threshold: 5 GHz" "uci set wireless.radio1.rts=500"; notran "RTS threshold: nothing for hostapd" "rts_threshold=500"
t setWifiTuning "{$W,\"rts_threshold\":2347}"; ran "RTS threshold: 2347 takes it away" "uci -q delete wireless.radio1.rts"; notran "RTS threshold: 2347 is not written" "rts=2347"
t setWifiTuning "{$W}"; notran "RTS threshold: a request without it leaves it alone" "radio1.rts "; notran "the same, 2.4 GHz" "radio0.rts "
rm -f /etc/i29pro_trials.conf
# The card of the trials: the same file, without a command line
T=/etc/i29pro_trials.conf
t getStatus '{}'; want "trials: what the image has" '"rts":"off"'; wantno "trials: no change of channel without the driver's word" '"csa":"off"'; wantno "trials: no U-APSD with a driver that does not have it" '"uapsd":"off"'
t setTrial '{"name":"csa","on":true}'; want "trials: what the driver does not have is refused" '"ok":false'; [ ! -e $T ] && echo "  ok   trials: and nothing is written" || { echo "  FAIL trials: $(cat $T)"; fail=1; }
printf 'Supported commands:\n\t * channel_switch\n' | answer 'iw phy phy0 info'; rm -f /tmp/i29_slow.json
t getStatus '{}'; want "trials: the driver can announce a channel, the trial is closed" '"csa":false'; want "trials: and offered" '"csa":"off"'
printf 'other\n' > $T
t setTrial '{"name":"csa","on":true}'; want "trials: opened" '"state":"on"'; t getStatus '{}'; want "trials: the devices follow now" '"csa":true'
t setTrial '{"name":"rts","on":true}'; t setTrial '{"name":"rts","on":true}'; [ "$(tr '\n' ' ' < $T)" = "other csa rts " ] && echo "  ok   trials: one line for each, those of before stay" || { echo "  FAIL trials: $(cat $T)"; fail=1; }
t setTrial '{"name":"csa","on":false}'; want "trials: closed" '"state":"off"'; t getStatus '{}'; want "trials: as before" '"csa":false'
t setTrial '{"name":"rts;reboot","on":true}'; want "trials: a name of somebody's own is refused" '"ok":false'
t setTrial '{"name":"night_channel","on":true}'; t getStatus '{}'; want "trials: the box of the automatic channel" '"night_channel":true'
t setAutoChannel '{"enabled":true}'; t setTrial '{"name":"night_channel","on":false}'; grep -qx enable=0 /etc/i29pro_autochannel.conf && echo "  ok   trials: closed, the channel is not changed at night any more" || { echo "  FAIL trials: $(cat /etc/i29pro_autochannel.conf)"; fail=1; }
t getStatus '{}'; want "trials: and its box is gone" '"night_channel":false'
mkdir -p /etc/modules.d; printf 'cfg80211\nwave600_wifi max_sta=64\n' > /etc/modules.d/60-wave600-wifi; echo N > "$APSD"
t setTrial '{"name":"uapsd","on":true}'; want "trials: U-APSD waits for a restart" '"state":"restart"'; [ "$(tail -n1 /etc/modules.d/60-wave600-wifi)" = "wave600_wifi max_sta=64 uapsd=1" ] && echo "  ok   trials: its parameter is beside the others" || { echo "  FAIL trials: $(cat /etc/modules.d/60-wave600-wifi)"; fail=1; }
echo Y > "$APSD"; t getStatus '{}'; want "trials: on after it" '"uapsd":"on"'
t setTrial '{"name":"uapsd","on":false}'; want "trials: off after another one" '"state":"restart"'; [ "$(cat /etc/modules.d/60-wave600-wifi)" = "$(printf 'cfg80211\nwave600_wifi max_sta=64')" ] && echo "  ok   trials: the file is the one of before" || { echo "  FAIL trials: $(cat /etc/modules.d/60-wave600-wifi)"; fail=1; }
K=${APSD%/*}; echo N > "$K/beamforming"; echo N > "$K/address_first"
t setTrial '{"name":"beamforming","on":true}'; want "trials: beam forming waits for a restart" '"state":"restart"'; [ "$(cat "$K/beamforming")" = N ] && echo "  ok   trials: and the driver is left alone until then" || { echo "  FAIL trials: beam forming was written in the driver"; fail=1; }
t setTrial '{"name":"address_first","on":true}'; want "trials: this one is on at once" '"state":"on"'; [ "$(tail -n1 /etc/modules.d/60-wave600-wifi)" = "wave600_wifi max_sta=64 beamforming=1 address_first=1" ] && echo "  ok   trials: both stay after a restart" || { echo "  FAIL trials: $(cat /etc/modules.d/60-wave600-wifi)"; fail=1; }
t setTrial '{"name":"address_first","on":false}'; want "trials: and off at once" '"state":"off"'; t setTrial '{"name":"beamforming","on":false}'; want "trials: beam forming, taken back before the restart" '"state":"off"'
rm -f "$K/beamforming" "$K/address_first"
rm -f "$APSD" /etc/modules.d/60-wave600-wifi $T /etc/i29pro_autochannel.conf "$OW/$(key 'iw phy phy0 info')" /tmp/i29_slow.json
# The network mode and WMM off: closed until their trial too (E91)
printf "%s\n" "wireless.radio0.htmode='HE20'" "wireless.radio1.htmode='HE80'" "wireless.radio0_0=wifi-iface" "wireless.radio0_0.device='radio0'" "wireless.radio0_1.device='radio0'" "wireless.radio1_0.device='radio1'" | answer 'uci show wireless'
M='"country":"FR"'
t setRadioConfig "{\"band\":\"24g\",\"channel\":\"6\",\"htmode\":\"VHT20\",\"mode\":\"bgnax\",$M}"; want "network mode closed" 'not been tried'; notran "network mode closed: nothing written" "uci set"
t setRadioConfig "{\"band\":\"24g\",\"channel\":\"6\",\"htmode\":\"VHT20\",\"mode\":\"gnax\",$M}"; want "the mode in use is no change" '"ok":true'; ran "and stays" "radio0.htmode=HE20"; notran "802.11b left alone" "legacy_rates"
t setWifiTuning "{$W,\"wmm\":false}"; notran "WMM closed" "wmm_enabled=0"
echo modes > /etc/i29pro_trials.conf
t getStatus '{}'; want "the mode of 2.4 GHz is shown" '"mode":"gnax"'; want "the one of 5 GHz too" '"mode":"anacax"'
t setRadioConfig "{\"band\":\"24g\",\"channel\":\"6\",\"htmode\":\"VHT20\",\"mode\":\"bgnax\",$M}"; ran "802.11b joins" "uci set wireless.radio0.legacy_rates=1"; ran "with Wi-Fi 6" "radio0.htmode=HE20"
t setRadioConfig "{\"band\":\"24g\",\"channel\":\"6\",\"htmode\":\"VHT40\",\"mode\":\"bgn\",$M}"; ran "b/g/n on 40 MHz" "radio0.htmode=HT40"
t setRadioConfig "{\"band\":\"24g\",\"channel\":\"6\",\"htmode\":\"VHT20\",\"mode\":\"b\",$M}"; ran "802.11b alone: its rates" "uci add_list wireless.radio0.supported_rates=11000"; ran "without Wi-Fi 4" "radio0.htmode=NOHT"; notran "two rates that every device must have, not four" "basic_rates=5500"
t setRadioConfig "{\"band\":\"5g\",\"channel\":\"36\",\"htmode\":\"VHT80\",\"mode\":\"an\",$M}"; want "Wi-Fi 4 has no 80 MHz" '40 MHz at most'; notran "nothing written then" "uci set"
t setRadioConfig "{\"band\":\"5g\",\"channel\":\"36\",\"htmode\":\"auto\",\"mode\":\"an\",$M}"; ran "its widest by itself" "radio1.htmode=HT40"
t setRadioConfig "{\"band\":\"5g\",\"channel\":\"36\",\"htmode\":\"VHT80\",\"mode\":\"anac\",$M}"; ran "Wi-Fi 5" "radio1.htmode=VHT80"; notran "no 802.11b on 5 GHz" "radio1.legacy_rates=1"
for no in bgnax ax '$(reboot)'; do t setRadioConfig "{\"band\":\"5g\",\"channel\":\"36\",\"htmode\":\"VHT20\",\"mode\":\"$no\",$M}"; want "5 GHz: no mode $no" 'Invalid network mode'; notran "nothing written for $no" "uci set"; done
t setWifiTuning "{$W,\"wmm\":false}"; want "WMM off refused with Wi-Fi 6" '"refused":"wmm"'; notran "nothing written then" "uci set"
printf "%s\n" "wireless.radio0.htmode='NOHT'" "wireless.radio0.legacy_rates='1'" "wireless.radio1.htmode='NOHT'" "wireless.radio0_0.device='radio0'" "wireless.radio0_1.device='radio0'" "wireless.radio1_0.device='radio1'" | answer 'uci show wireless'
t getStatus '{}'; want "b/g is shown" '"mode":"bg"'; want "802.11a is shown" '"mode":"a"'
t setRadioConfig "{\"band\":\"5g\",\"channel\":\"36\",\"htmode\":\"VHT80\",$M}"; ran "a request without a mode keeps the one in use" "radio1.htmode=NOHT"
t setWifiTuning "{$W,\"wmm\":false}"; for s in radio0_0 radio0_1 radio1_0; do ran "WMM off for $s" "uci add_list wireless.$s.hostapd_bss_options=wmm_enabled=0"; done
t setWifiTuning "{$W,\"wmm\":true}"; ran "WMM on again" "uci -q del_list wireless.radio0_1.hostapd_bss_options=wmm_enabled=0"; notran "without a new line" "add_list"
t setRadioConfig "{\"band\":\"24g\",\"channel\":\"6\",\"htmode\":\"VHT20\",\"mode\":\"bgnax\",$M}"; ran "Wi-Fi 6 brings WMM back" "uci -q del_list wireless.radio0_1.hostapd_bss_options=wmm_enabled=0"; notran "on its band only" "del_list wireless.radio1_0"
printf "%s\n" "wireless.radio0.htmode='NOHT'" "wireless.radio0.supported_rates='1000' '2000' '5500' '11000'" | answer 'uci show wireless'
t getStatus '{}'; want "802.11b alone is shown" '"mode":"b"'
: | answer 'uci show wireless'; rm -f /etc/i29pro_trials.conf
# The time between two keys of a network
N='"band":"5g","ssid":"x","encryption":"psk2-aes","key":"secret-key-1"'
t setPrimarySsid "{$N,\"rekey\":3600}"; ran "key renewal: an hour" "uci set wireless.radio1_0.wpa_group_rekey=3600"
t setPrimarySsid "{$N,\"rekey\":0}"; ran "key renewal: never" "uci set wireless.radio1_0.wpa_group_rekey=0"
t setPrimarySsid "{$N,\"rekey\":86400}"; ran "key renewal: a day is hostapd's own" "uci -q delete wireless.radio1_0.wpa_group_rekey"
t setPrimarySsid "{$N}"; notran "key renewal: a request without it leaves it alone" "wpa_group_rekey"
for no in 59 100000 -1 60.5; do t setPrimarySsid "{$N,\"rekey\":$no}"; want "key renewal: $no refused" 'Invalid key renewal'; notran "nothing written for $no" "uci set"; done
t setRadioConfig '{"band":"5g","channel":"40","htmode":"VHT80","country":"FR"}'; notran "channel change: the power is left alone" "wireless.radio1.txpower"
t setRadioConfig '{"band":"5g","channel":"auto","htmode":"VHT80","country":"FR"}'; want "radio: no automatic channel, the driver has no survey and the band stays down" '"ok":false'; notran "radio: refused before any write" "wireless.radio1.channel=auto"
t setRadioConfig '{"band":"5g","channel":"132","htmode":"VHT80","country":"FR"}'; want "radio: 80 MHz refused on channel 132" '"ok":false'
for a in '"channel":"52","htmode":"VHT80","country":"FR"' '"channel":"36","htmode":"VHT160","country":"FR"'; do
	t setRadioConfig "{\"band\":\"5g\",$a}"; want "radio: radar channels and 160 MHz refused until W7 ($a)" '"refused":"radar"'; notran "radio: nothing written then" "uci set"
done
answer "uci -q get wireless.radio1.country" <<< FR
t setRadioConfig '{"band":"5g","channel":"40","htmode":"VHT80","country":"US"}'; want "radio: another country refused until W7" '"refused":"country"'; notran "country: nothing written then" "uci set"
echo radar > /etc/i29pro_trials.conf; rm -f /tmp/i29_slow.json; t getStatus '{}'; want "radio: the trial opens the radar channels" '"radar":true'
t setRadioConfig '{"band":"5g","channel":"52","htmode":"VHT80","country":"FR"}'; want "radio: channel 52, with a minute of silence" '"radar_check_sec":60'; ran "radio: channel 52 written" "wireless.radio1.channel=52"
t setRadioConfig '{"band":"5g","channel":"120","htmode":"VHT80","country":"FR"}'; want "radio: ten minutes of silence on channel 120" '"radar_check_sec":600'
t setRadioConfig '{"band":"5g","channel":"40","htmode":"VHT80","country":"DE"}'; ran "radio: another country written" "wireless.radio1.country=DE"
rm -f /etc/i29pro_trials.conf /tmp/i29_slow.json
t setRadioConfig '{"band":"5g","channel":"40","htmode":"VHT80","country":"FR","txpower":23}'; ran "radio: 23 dBm on 5 GHz is not cut to 16" "wireless.radio1.txpower=23"
echo 1 > "$OW/$(key 'uci -q get firewall.@zone[0].name').rc" # no firewall zone: the plugin stops looking
t configureGuestSsid '{"band":"24g","enabled":true,"ssid":"g","key":"secret-key-1","rekey":600}'; ran "key renewal of the guests" "uci set wireless.radio0_1.wpa_group_rekey=600"
t configureGuestSsid '{"band":"24g","enabled":true,"ssid":"Guests","key":"guest-key-1","vlanid":0}'; ran "guest: VLAN 0 removes the old VLAN" "uci -q delete wireless.radio0_1.vlanid"
# More than two networks on a band (W31): closed until their trial (E93)
G='"enabled":true,"ssid":"IoT","key":"guest-key-1","block_lan":true'; STATUS="ubus call network.wireless status"; cp "$OW/$(key "$STATUS")" /tmp/status0
t configureGuestSsid "{\"band\":\"24g\",\"slot\":2,$G}"; want "a third network closed" 'waits for its trial'; notran "nothing written then" "uci set"
t getStatus '{}'; want "caps: closed" '"more_networks":false'
echo networks > /etc/i29pro_trials.conf; rm -f /tmp/i29_slow.json
t getStatus '{}'; want "caps: opened by its name" '"more_networks":true'
t configureGuestSsid "{\"band\":\"24g\",\"slot\":2,$G}"; want "a third network on 2.4 GHz" '"section":"radio0_2"'; late; ran "the Wi-Fi reads the settings again" "i29-wifi-reload wifi"; ran "made" "uci set wireless.radio0_2=wifi-iface"; ran "with its name" "uci set wireless.radio0_2.ssid=IoT"; notran "the guest network is left alone" "wireless.radio0_1."
t configureGuestSsid "{\"band\":\"5g\",\"slot\":3,$G}"; want "a fourth one on 5 GHz" '"section":"radio1_3"'
for no in '"24g","slot":7' '"5g","slot":4' '"5g","slot":0' '"24g","slot":1.5' '"24g","slot":-1'; do t configureGuestSsid "{\"band\":$no,$G}"; want "refused: $no" 'Invalid network number'; notran "nothing written for $no" "uci set"; done
t configureGuestSsid '{"band":"24g","slot":4,"remove":true}'; want "one that is not there cannot go" 'does not exist'; t configureGuestSsid '{"band":"24g","slot":4,"enabled":false}'; want "nor be switched off" 'does not exist'; notran "nothing written then" "uci"' commit'
for m in 'setSsidEnabled {"section":"radio0_4","enabled":true}' 'setMacFilter {"section":"radio0_4","mode":"disabled"}' 'manageMultiPsk {"section":"radio0_4","action":"clear"}'; do t "${m%% *}" "${m#* }"; want "${m%% *}: nor changed" 'Invalid SSID'; done
# There now, on the air as lo
mkdir -p "$SYS/sys/class/net/lo" "$SYS/sys/class/net/phy0-ap1"
printf "%s\n" "wireless.radio0_1=wifi-iface" "wireless.radio0_1.ssid='Guests'" "wireless.radio0_2=wifi-iface" "wireless.radio0_2.ssid='IoT'" "wireless.radio0_2.encryption='psk2+ccmp'" "wireless.radio0_2.vlanid='40'" "wireless.radio0_2.macfilter='deny'" \
	"wireless.radio0_2.maclist='$STA2'" "wireless.i29psk_radio0_2_1=wifi-station" "wireless.i29psk_radio0_2_1.mac='$STA2'" "wireless.i29psk_radio0_2_1.key='other-key-1'" "wireless.i29psk_radio0_1_1=wifi-station" | answer 'uci show wireless'
answer 'uci -q get wireless.radio0_2' <<< wifi-iface
printf '{"radio0":{"config":{"band":"2g"},"interfaces":[{"section":"radio0_2","ifname":"lo","config":{"mode":"ap"}}]}}\n' > /tmp/status1; sed 's/"lo"/"phy0-ap1"/' /tmp/status1 > /tmp/status2; answer "$STATUS" < /tmp/status1; rm -f /tmp/i29_slow.json
t getStatus '{}'; want "shown with its interface" '"ifname":"lo"'; 
for w in 'its filter|"radio0_2":{[^{}]*"mode":"deny"' 'its keys|"label":"Key 1"'; do echo "$R" | grep -q "${w#*|}" && echo "  ok   ${w%%|*}" || { echo "  FAIL ${w%%|*}: $(echo "$R" | grep -o '"radio0_2":{[^{}]*')"; fail=1; }; done
t configureGuestSsid "{\"band\":\"24g\",\"slot\":2,$G}"; ran "kept out of the home network, on its own interface" 'type filter hook ingress device "lo"'
t getExtendedStatus '{}'; want "said to the page" '"radio0_2":{"'; grep -qx block_radio0_2=1 /etc/i29pro_guest_iso.conf && grep -qx block_24g=0 /etc/i29pro_guest_iso.conf && echo "  ok   saved under its own name" || { echo "  FAIL $(cat /etc/i29pro_guest_iso.conf)"; fail=1; }
t configureGuestSsid '{"band":"24g","enabled":false}'; grep -qx block_radio0_2=1 /etc/i29pro_guest_iso.conf && echo "  ok   another network switched off changes nothing for it" || { echo "  FAIL $(cat /etc/i29pro_guest_iso.conf)"; fail=1; }
# With the guest network off, netifd gives its usual interface to the next one: what the guests may not do is not for that one
answer "$STATUS" < /tmp/status2; sed -i 's/^block_24g=0/block_24g=1/' /etc/i29pro_guest_iso.conf
t configureGuestSsid "{\"band\":\"24g\",\"slot\":2,$G,\"block_lan\":false}"; notran "the rules of the guests do not go to the network that has their interface now" 'ingress device "phy0-ap1"'
echo '{}' | answer "$STATUS"; t configureGuestSsid "{\"band\":\"24g\",\"slot\":2,$G,\"block_lan\":false}"; ran "before netifd says who has it, they do" 'ingress device "phy0-ap1"'
answer "$STATUS" < /tmp/status1; sed -i 's/^block_24g=1/block_24g=0/' /etc/i29pro_guest_iso.conf
t setQvlanConfig '{"enabled":true,"lan0_trunkflag":true,"vlanlist":"1 20","ssid_vlans":{"radio0_1":20}}'; ran "its VLAN stays in the list, though the form does not name it" "vlan.global.vlanlist=1 20 40"
t setSsidEnabled '{"section":"radio0_2","enabled":false}'; ran "switched off" "uci set wireless.radio0_2.disabled=1"
touch /etc/hostapd.psk.radio0_2 /etc/hostapd.psk.radio0_1; printf 'radio0_1=0,0,0,700\nradio0_2=0,900,0,0\n' > /etc/i29pro_qos.conf
t configureGuestSsid '{"band":"24g","slot":2,"remove":true}'; [ "$(cat /etc/i29pro_qos.conf)" = "radio0_1=0,0,0,700" ] && echo "  ok   its speed limits go with it, not those of another" || { echo "  FAIL limits: $(cat /etc/i29pro_qos.conf)"; fail=1; }
rm /etc/i29pro_qos.conf; want "removed" '"removed":true'; ran "the network" "uci -q delete wireless.radio0_2"; ran "its keys" "uci -q delete wireless.i29psk_radio0_2_1"; notran "not those of another" "i29psk_radio0_1"
[ ! -e /etc/hostapd.psk.radio0_2 ] && [ -e /etc/hostapd.psk.radio0_1 ] && ! grep -q radio0_2 /etc/i29pro_guest_iso.conf && echo "  ok   nothing of it is left" || { echo "  FAIL left: $(ls /etc/hostapd.psk.*) $(cat /etc/i29pro_guest_iso.conf)"; fail=1; }
t configureGuestSsid '{"band":"24g","slot":1,"remove":true}'; want "the guest network is not removed" 'switched off, not removed'; notran "nothing written then" "uci -q delete"
answer 'uci -q get wireless.radio0_2.ssid' <<< IoT; t haState '{}'; want "Home Assistant: the guest Wi-Fi is the guest network, not an added one" '"guest_wifi":false'; rm "$OW/$(key 'uci -q get wireless.radio0_2.ssid')"
answer 'uci -q get wireless.radio0_1.ssid' <<< Guests; t haState '{}'; want "and it is on" '"guest_wifi":true'; rm "$OW/$(key 'uci -q get wireless.radio0_1.ssid')"
: | answer 'uci show wireless'; rm -f "$OW/$(key 'uci -q get wireless.radio0_2')" /etc/hostapd.psk.radio0_1 /etc/i29pro_trials.conf /etc/i29pro_guest_iso.conf /tmp/i29_slow.json; cp /tmp/status0 "$OW/$(key "$STATUS")"
t setSystemSettings '{"hostname":"i29","timezone":"CET-1CEST,M3.5.0,M10.5.0/3","log_size":128}'; ran "time zone: 25.12's zone name does not win" "uci -q delete system.@system[0].zonename"
t setButtonAction '{"mode":"reboot"}'; want "button: restart is a choice on 6.12" '"ok":true'
mkdir -p /etc/crontabs
t saveCrontab '{"content":"* * * * * /usr/sbin/i29-health-guard.sh --led\n*/5 * * * * /usr/sbin/i29-health-guard.sh >/dev/null 2>&1\n"}'; want "crontab: no second health line" '"lines":2'
t saveCrontab '{"content":"* * * * * /usr/sbin/i29-health-guard.sh --led\n"}'; want "crontab: the health line comes back" '"lines":2'
printf '#!/bin/sh /etc/rc.common\nUSE_PROCD=1\n' > /etc/init.d/wpad; printf '#!/bin/sh /etc/rc.common\n' > /etc/init.d/i29-once
echo '{"wpad":{"instances":{"hostapd":{"running":true,"pid":1}}},"i29fake":{"instances":{"i":{"running":false}}}}' | answer 'ubus call service list'
t getSystemOverview '{}'
echo "$R" | lua5.1 -e 'local s={} for _,v in ipairs(require("cjson").decode(io.read("*a")).services) do s[v.name]=v end
	os.exit(s.wpad.running and not s.i29fake.running and s["i29-once"].oneshot==true and not s["i29-once"].running and 0 or 1)' \
	&& echo "  ok   services: procd's word, scripts that only run at boot are said so" || { echo "  FAIL services"; fail=1; }
answer 'ubus call network.interface dump' <<'EOF'
{"interface":[{"interface":"lan","up":true,"l3_device":"br-lan","proto":"dhcp","ipv4-address":[{"address":"192.168.1.7","mask":24}],"route":[{"target":"0.0.0.0","mask":0,"nexthop":"192.168.1.1"}],"dns-server":["192.168.1.1"]}]}
EOF
t getNetworkOverview '{}'; want "network: address given by DHCP" '"ipaddr":"192.168.1.7"'; want "network: mask" '"netmask":"255.255.255.0"'; want "network: gateway" '"gateway":"192.168.1.1"'; want "network: device" '"device":"br-lan"'
t getStatus '{}'; want "what the image can do is told to /pro/" '"router_mode":false'; want "and the channel switch it cannot" '"csa":false'
rm -f /tmp/i29_*.json; sed -i "/radio0_0.maxassoc/d" "$OW/uci_show_wireless"; echo "wireless.radio0_0.maxassoc='127'" >> "$OW/uci_show_wireless"
answer 'uci -q export network' <<'EOF'
package network

config interface 'lan'
	option proto 'static'
	option ipaddr '192.168.1.7/24'
	list dns '192.168.1.1'
	list dns '9.9.9.9'

EOF
t getStatus '{}'; want "a DNS list is shown without its quotes" '"lan_dns":"192.168.1.1 9.9.9.9"'
echo "$R" | lua5.1 -e 'local d=require("cjson").decode(io.read("*a")); local s=d.stations[1]
	os.exit(d.primary_ssids["24g"].maxassoc==64 and s and s.tx_bytes and s.rx_bytes==nil and s.tx_retries==nil and s.tx_failed==nil
		and d.caps.air_stats==false and d.caps.sta_bridge==false and 0 or 1)' \
	&& echo "  ok   no more devices than the driver takes, and no number the driver does not give" || { echo "  FAIL values the driver does not give"; fail=1; }
night() { rm -f /tmp/i29_*.json; t getStatus '{}'; echo "$R" | lua5.1 -e 'print(require("cjson").decode(io.read("*a")).caps.night_channel)'; }
rm -f /etc/i29pro_autochannel.conf; a=$(night); t setAutoChannel '{"enabled":true}'; b=$(night); t setAutoChannel '{"enabled":false}'; c=$(night)
[ "$a $b $c" = "false true false" ] && echo "  ok   automatic channel at night: shown only where it is on" || { echo "  FAIL automatic channel at night: '$a $b $c'"; fail=1; }
printf 'enable=1\nstart_hour=4\nchans_2g="1 6 11 13"\n' > /etc/i29pro_autochannel.conf; t setAutoChannel '{"enabled":false}'
[ "$(cat /etc/i29pro_autochannel.conf)" = "$(printf 'enable=0\nstart_hour=4\nchans_2g="1 6 11 13"')" ] && echo "  ok   automatic channel at night: its other settings stay" || { echo "  FAIL $(cat /etc/i29pro_autochannel.conf)"; fail=1; }
printf '#!/bin/sh\necho "ping: bad address" >&2; exit 1\n' > /usr/sbin/ping; chmod 755 /usr/sbin/ping
t runDiag '{"tool":"ping","target":"nowhere.invalid"}'; want "diagnostics: the error is shown" 'bad address'

echo "02:00:00:00:00:01" > /etc/i29pro_paused_macs; printf 'broadcast=1\nmulticast=0\n' > /etc/i29pro_storm.conf
printf 'enabled=1\niface=wlan0.1\ndown_kbps=9000\n' > /etc/i29pro_qos.conf
echo '[{"ifname":"wlan2.1","bssid":"02:00:00:aa:00:09","ssid":"Home","channel":44}]' > /etc/i29pro_neighbors.json
: > /tmp/i29_fake_nft_last; : > "$I29_FAKE_LOG"; lua5.1 "$PLUGIN" --reapply; L=$(cat "$I29_FAKE_LOG")
ran "after a boot: paused clients" "elements = { 02:00:00:00:00:01 }"; ran "after a boot: storm limit" "i29_storm_bc"
ran "after a boot: the speed limit, also in the file of a former image" "tc qdisc replace dev phy0-ap0 root cake bandwidth 9000kbit"; ran "after a boot: 802.11k neighbours" "hostapd.phy1-ap0 rrm_nr_set"

# ---- 2. nftables syntax ----------------------------------------------------------------------
echo "=== 2. nftables rules checked by the real nft"
if [ -n "$REAL_NFT" ]; then
	# nft -c asks the kernel: some (WSL 2) have no bridge tables. The GitHub runners have them.
	BRIDGE=1
	echo "table bridge i29_probe { }" > /tmp/probe.nft
	"$REAL_NFT" -c -f /tmp/probe.nft >/dev/null 2>&1 || { BRIDGE=0; echo "  skipped: this kernel has no nftables bridge tables (storm control and pause rules NOT checked)"; }
	for f in "$OUT/setStormControl.nft" "$OUT/managePausedMacs.nft"; do
		[ "$BRIDGE" = 1 ] || break
		if "$REAL_NFT" -c -f "$f" >/tmp/nft.err 2>&1; then echo "  ok   $(basename "$f")"
		else echo "  FAIL $(basename "$f")"; cat /tmp/nft.err; fail=1; fi
	done
	{
		echo "table inet fw4 {"
		cat "$SRC/research/kernel-6.12/files/usr/share/nftables.d/table-pre/30-i29-ratelimit.nft"
		echo "chain input { type filter hook input priority filter; policy accept;"
		cat "$SRC/research/kernel-6.12/files/usr/share/nftables.d/chain-pre/input/30-i29-ratelimit.nft"
		printf '}\n}\n'
	} > /tmp/i29-ratelimit-check.nft
	if "$REAL_NFT" -c -f /tmp/i29-ratelimit-check.nft >/tmp/nft.err 2>&1; then echo "  ok   fw4 rate limit include"
	else echo "  FAIL fw4 rate limit include"; cat /tmp/nft.err; fail=1; fi
else
	echo "  skipped: no nft in this container"
fi

[ "$fail" = 0 ] && echo "Port to 6.12 integration test PASSED" || { echo "Port to 6.12 integration test FAILED"; exit 1; }
