#!/bin/bash
# Port of the /pro/ back end to Linux 6.12 (rpcd i29pro, platform layer), in a throwaway container.
#
#  1. Stock 4.9 side: the 22 ported methods are run against the stock outputs of 2026-12-16
#     (tests/fixtures/stock-2026-12-16/1-fixtures) through fake commands. Their answers and the
#     commands they run must equal tests/fixtures/port612/stock-golden/, recorded with the plugin
#     as it was before the port. --write-golden PLUGIN records them again.
#  2. 6.12 side: the same methods on a fake OpenWrt 25.12 (tests/fixtures/port612/owrt: ubus,
#     nl80211, sysfs, nftables), with checks on what they answer and run.
#  3. The nftables rules the plugin and the image write are checked by the real nft (-c).
#
# Usage (repository root, as root in a throwaway container with lua5.1, lua-cjson, nftables):
#   bash tests/integration/rpcd_port612_it.sh [--write-golden OLD_PLUGIN]
set -u
SRC=${I29_REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}
PLUGIN=$SRC/luci-app-i29-pro/usr/libexec/rpcd/i29pro
FIX=$SRC/tests/fixtures/port612
STOCKFIX=$SRC/tests/fixtures/stock-2026-12-16/1-fixtures
export LUA_PATH="$SRC/tests/integration/stubs/?.lua;/usr/share/lua/5.1/?.lua;;"
export I29_FAKE_LOG=/tmp/i29_fake.log
WRITE_GOLDEN=""
[ "${1:-}" = "--write-golden" ] && { WRITE_GOLDEN=1; PLUGIN=$2; }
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

# ---- 1. stock ---------------------------------------------------------------------------------
STOCK=/tmp/fake-stock
rm -rf "$STOCK"; mkdir -p "$STOCK"
cp "$FIX"/stock/cmd/* "$STOCK/"
m() { cp "$STOCKFIX/$1" "$STOCK/$(key "$2")"; }
m getStatus__iw_dev.txt "iw dev"
for i in wlan0.1 wlan2.1; do
	m "getStatus__station_dump_$i.txt" "iw dev $i station dump"
	m "getStatus__survey_$i.txt" "iw dev $i survey dump"
	m "getStatus__iw_${i}_info.txt" "iw dev $i info"
	m "getRadioAdvanced__radio_info_$i.txt" "hostapd_cli -i $i radio_info"
	m "getRadioAdvanced__vap_measurements_$i.txt" "hostapd_cli -i $i vap_measurements $i"
	m "getRadioAdvanced__dfs_stats_$i.txt" "hostapd_cli -i $i get_dfs_stats"
	m "getRadioAdvanced__failsafe_chan_$i.txt" "hostapd_cli -i $i get_failsafe_chan"
	m "steerStation__status_$i.txt" "hostapd_cli -i $i status"
	m "scan__scan_dump_$i.txt" "iw dev $i scan dump"
done
for i in wlan0 wlan2; do
	m "getStatus__survey_$i.txt" "iw dev $i survey dump"
	m "getStatus__iwlwav_gTemperature_$i.txt" "iw $i iwlwav gTemperature"
done
m getStatus__iwlwav_gPVT.txt "iw wlan0 iwlwav gPVT"
m getStatus__ppacmd_status.txt "ppacmd status"
m getStatus__switch_link_dev1_port15.txt "switch_cli dev=1 GSW_PORT_LINK_CFG_GET nPortId=15"
m getStatus__switch_link_dev0_port5.txt "switch_cli dev=0 GSW_PORT_LINK_CFG_GET nPortId=5"
m getStatus__rmon_dev1_port15.txt "switch_cli dev=1 GSW_RMON_PORT_GET nPortId=15"
m getHardware__mac_table.txt "switch_cli dev=1 GSW_MAC_TABLE_ENTRY_READ"
m getHardware__storm_cfg.txt "switch_cli dev=1 GSW_QOS_STORM_CFG_GET"
m getHardware__qos_port15.txt "switch_cli dev=1 GSW_QOS_PORT_CFG_GET nPortId=15"
m getStatus__ratelimit.txt "iptables -L i29_ratelimit -n -v -x"
m getStatus__ratelimit.txt "iptables -L i29_ratelimit -n -v"
m getSteering__uci_steerd.txt "uci show steerd"
m getSteering__uci_td_band_steer.txt "uci show td_band_steer"
STA5=02:00:00:00:00:11
STA2=02:00:00:00:00:01
m probeStaHe__sta_measurements_5g.txt "hostapd_cli -i wlan2.1 sta_measurements wlan2.1 $STA5"
m probeStaHe__sta_he_caps_5g.txt "hostapd_cli -i wlan2.1 get_sta_he_caps $STA5"
m probeStaHe__he_width_set_5g.txt "hostapd_cli -i wlan2.1 get_he_phy_channel_width_set $STA5"
m probeStaHe__sta_measurements_24g.txt "hostapd_cli -i wlan0.1 sta_measurements wlan0.1 $STA2"
m probeStaHe__sta_he_caps_24g.txt "hostapd_cli -i wlan0.1 get_sta_he_caps $STA2"
m probeStaHe__he_width_set_24g.txt "hostapd_cli -i wlan0.1 get_he_phy_channel_width_set $STA2"
printf 'OK\n' > "$STOCK/$(key "hostapd_cli -i wlan2.1 sta_steer $STA5 02:00:00:aa:00:03 pref=1 neighbor=02:00:00:aa:00:03,0x00000000,81,11,14,255 disassoc_imminent=1 disassoc_timer=100")"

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
	"csaSwitchChannel|{\"band\":\"5g\",\"channel\":44}"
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
	ap_modules = true, crypto_eip97 = true, sysctl_hardened = true, leds = true }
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

echo "=== 1. stock 4.9: same answers and same commands as before the port"
export I29_FAKE_DIR=$STOCK
unset I29_PLATFORM I29_SYSROOT
OUT=/tmp/port612-stock
rm -rf "$OUT"; mkdir -p "$OUT"
for c in "${CASES[@]}"; do
	meth=${c%%|*}; args=${c#*|}
	run_case "$meth" "$args" "$OUT/$meth"
	if [ -n "$WRITE_GOLDEN" ]; then
		cp "$OUT/$meth.json" "$OUT/$meth.log" "$FIX/stock-golden/"
	elif cmp -s "$OUT/$meth.json" "$FIX/stock-golden/$meth.json" && cmp -s "$OUT/$meth.log" "$FIX/stock-golden/$meth.log"; then
		echo "  ok   $meth"
	else
		echo "  FAIL $meth"
		diff "$FIX/stock-golden/$meth.json" "$OUT/$meth.json" | head -5
		diff "$FIX/stock-golden/$meth.log" "$OUT/$meth.log" | head -10
		fail=1
	fi
done

# The settings behind the Config Guard (T30). Each case has its own log, read after the commands that the plugin leaves
# in the background one second later (network and Wi-Fi reload) have run. label|method|arguments
GUARDED=(
	"guard-guest-on|configureGuestSsid|{\"band\":\"5g\",\"enabled\":true,\"ssid\":\"Guests\",\"key\":\"guest-key-1\",\"isolate\":true,\"vlanid\":30}"
	"guard-guest-off|configureGuestSsid|{\"band\":\"24g\",\"enabled\":false}"
	"guard-dns|setLanDns|{\"dns\":\"9.9.9.9 1.1.1.1\"}"
	"guard-tuning|setWifiTuning|{\"dtim_period\":3,\"bss_transition\":true}"
	"guard-steering|setBandSteering|{\"enable\":true,\"en_btm\":true,\"lrssi_5\":-70,\"lrssi_2\":-65,\"rssi_delta\":6}"
	"guard-https|setHttpsRedirect|{\"enabled\":true}"
	"guard-ssid-wpa2|setPrimarySsid|{\"band\":\"5g\",\"ssid\":\"Home\",\"encryption\":\"psk2-aes\",\"key\":\"secret-key-1\",\"hidden\":false,\"isolate\":true,\"maxassoc\":40}"
	"guard-ssid-wpa3|setPrimarySsid|{\"band\":\"24g\",\"ssid\":\"Home\",\"encryption\":\"psk3-mixed-aes\",\"key\":\"secret-key-1\"}"
	"guard-ssid-open|setPrimarySsid|{\"band\":\"24g\",\"ssid\":\"Open\",\"encryption\":\"none\"}"
	"guard-radio-5g|setRadioConfig|{\"band\":\"5g\",\"channel\":\"100\",\"htmode\":\"VHT80\",\"txpower\":15,\"country\":\"FR\"}"
	"guard-radio-auto|setRadioConfig|{\"band\":\"24g\",\"channel\":\"auto\",\"htmode\":\"auto\",\"country\":\"FR\"}"
	"guard-mac-allow|setMacFilter|{\"section\":\"radio1_0\",\"mode\":\"allow\",\"macs\":\"$STA5 $STA2\"}"
	"guard-mac-off|setMacFilter|{\"section\":\"radio1_0\",\"mode\":\"disabled\",\"macs\":\"\"}"
	"guard-lan-static|setLanConfig|{\"proto\":\"static\",\"ipaddr\":\"192.168.77.2\",\"netmask\":\"255.255.255.0\",\"gateway\":\"192.168.77.1\",\"dns\":\"9.9.9.9\"}"
	"guard-lan-dhcp|setLanConfig|{\"proto\":\"dhcp\"}"
	"guard-ipv6-static|setIpv6Config|{\"mode\":\"static\",\"ip6addr\":\"fd00:7::2/64\",\"ip6gw\":\"fd00:7::1\"}"
	"guard-ipv6-off|setIpv6Config|{\"mode\":\"disabled\"}"
	"guard-mode-ap|setDeviceMode|{\"mode\":\"ap\",\"lan_proto\":\"static\",\"lan_ip\":\"192.168.77.3\",\"lan_mask\":\"255.255.255.0\"}"
	"guard-vlan-on|setQvlanConfig|{\"enabled\":true,\"lan0_trunkflag\":true,\"lan0_vlanid\":1,\"lan1_trunkflag\":false,\"lan1_vlanid\":20,\"vlanlist\":\"1 20 30\",\"mgr_vlan\":1,\"pvid\":1,\"ssid_vlans\":{\"radio1_1\":30}}"
	"guard-vlan-off|setQvlanConfig|{\"enabled\":false}"
)
echo 1 > "$STOCK/$(key 'uci -q get firewall.@zone[0].name').rc"	# no firewall zone: the fake uci never fails by itself
for c in "${GUARDED[@]}"; do
	label=${c%%|*}; c=${c#*|}; meth=${c%%|*}; args=${c#*|}
	rm -rf /tmp/i29_* /etc/i29pro_* /etc/i29_rollback*
	log=/tmp/log.$label; : > "$log"
	echo "$args" | I29_FAKE_LOG=$log lua5.1 "$PLUGIN" call "$meth" 2>&1 | lua5.1 -e "$NORM" > "$OUT/$label.json"
	sleep 1.6
	grep -v '^i29fake\|^logger' "$log" > "$OUT/$label.log"
	if [ -n "$WRITE_GOLDEN" ]; then
		cp "$OUT/$label.json" "$OUT/$label.log" "$FIX/stock-golden/"
	elif [ -s "$OUT/$label.log" ] && cmp -s "$OUT/$label.json" "$FIX/stock-golden/$label.json" && cmp -s "$OUT/$label.log" "$FIX/stock-golden/$label.log"; then
		echo "  ok   $label"
	else
		echo "  FAIL $label"
		diff "$FIX/stock-golden/$label.json" "$OUT/$label.json" | head -5
		diff "$FIX/stock-golden/$label.log" "$OUT/$label.log" | head -10
		fail=1
	fi
done
[ -n "$WRITE_GOLDEN" ] && { echo "golden written to $FIX/stock-golden"; exit 0; }

# ---- 2. 6.12 --------------------------------------------------------------------------------
echo "=== 2. OpenWrt 25.12 / Linux 6.12 (fake ubus, nl80211, sysfs, nftables)"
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
printf '\x58\xd9\xd5\xae\x1a\x20\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00' >> "$SYS/sys/class/net/br-lan/brforward"
cat > "$SYS/proc/net/nf_conntrack" <<'EOF'
ipv4     2 tcp      6 431999 ESTABLISHED src=192.168.1.20 dst=1.1.1.1 sport=1 dport=443 [OFFLOAD] mark=0 zone=0 use=3
ipv4     2 tcp      6 431999 ESTABLISHED src=192.168.1.21 dst=1.1.1.1 sport=2 dport=443 [HW_OFFLOAD] mark=0 zone=0 use=3
ipv4     2 udp      17 30 src=192.168.1.22 dst=1.1.1.1 sport=3 dport=53 mark=0 zone=0 use=2
EOF
printf 'name : cbc(aes)\ndriver : safexcel-cbc-aes\n' > "$SYS/proc/crypto"

export I29_FAKE_DIR=$OW I29_PLATFORM=owrt I29_SYSROOT=$SYS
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
check("getStatus", st.health and st.health.platform == "owrt" and st.health.checks.ppa_lan == true and st.health.checks.steerd == true and st.health.checks.ucloud_stopped == true, "health checks of the access point on 6.12")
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
check("getHardwareOverview", hw.crypto_eip97 and hw.crypto_eip97.loaded == true, "EIP-97 seen through safexcel")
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
local cs = load("csaSwitchChannel")
check("csaSwitchChannel", cs.ok == false and cs.csa_supported == false and not has(log("csaSwitchChannel"), "switch_chan"), "refused: the driver does not announce CSA")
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

# ---- 2b. every control of /pro/ has an effect, or says no (docs/reference/PRO_UI_AUDIT_6.12.md) ------------
echo "=== 2b. OpenWrt 25.12: a control acts or refuses, and shows what the system says"
CPU=$SYS/sys/devices/system/cpu/cpu0/cpufreq
R=""; L=""
t() { # $1 = method, $2 = arguments; keeps /etc
	: > "$I29_FAKE_LOG"; R=$(echo "$2" | lua5.1 "$PLUGIN" call "$1" 2>&1); L=$(cat "$I29_FAKE_LOG")
}
want() { case $R in *"$2"*) echo "  ok   $1" ;; *) echo "  FAIL $1: $(echo "$R" | cut -c1-300)"; fail=1 ;; esac; }
ran() { case $L in *"$2"*) echo "  ok   $1" ;; *) echo "  FAIL $1: not run: $2"; echo "$L" | tail -5; fail=1 ;; esac; }
notran() { case $L in *"$2"*) echo "  FAIL $1: run: $(echo "$L" | grep -F -- "$2" | head -2)"; fail=1 ;; *) echo "  ok   $1" ;; esac; }
answer() { cat > "$OW/$(key "$1")"; } # what a fake command prints from now on (nothing = option not set)
for c in tc iw; do install -m 755 "$SRC/tests/integration/port612_fake.sh" "/usr/sbin/$c"; done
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
t setWebTimeout '{"timeout_s":3600}'; want "web timeout" '"timeout_s":3600'; notran "web timeout: rpcd's own timeout is never raised" "timeout=3600"
echo 3600 | answer 'uci -q get rpcd.@rpcd[0].timeout'
t setWebTimeout '{"timeout_s":0}'; ran "web timeout: a dangerous old value is repaired" "uci set rpcd.@rpcd[0].timeout=30"

t setQosConfig '{"enabled":true,"iface":"wlan2.1","down_kbps":50000}'
ran "rate limit: on the interface that hostapd runs" "tc qdisc replace dev phy1-ap0 root cake bandwidth 50000kbit"; want "rate limit: a refusal by the kernel is reported" '"ok":false'
echo 'qdisc cake 8001: root refcnt 2 bandwidth 50Mbit besteffort dual-dsthost' | answer 'tc qdisc show dev phy1-ap0'
t setQosConfig '{"enabled":true,"iface":"wlan2.1","down_kbps":50000}'; want "rate limit: what the kernel runs is shown" '"live":"50Mbit"'
t setQosConfig '{"enabled":false,"iface":"wlan2.1","down_kbps":0}'; ran "rate limit: off removes it" "tc qdisc del dev phy1-ap0 root"
t setQosConfig '{"enabled":true,"iface":"br-lan","down_kbps":50000}'; want "rate limit: br-lan refused" '"ok":false'

t setLanPortSpeed '{"iface":"lan1","mode":"100f"}'; want "LAN socket" '"ok":true'
ran "LAN socket: through netifd" "network.i29port_lan1.speed=100"; ran "LAN socket: negotiation stays on" "network.i29port_lan1.autoneg=1"
t setLanPortSpeed '{"iface":"eth1","mode":"100f"}'; want "LAN socket: stock names refused" '"ok":false'
t getExtendedStatus '{}'; want "LAN sockets shown" '"lan_ports":[{'

t setLoadBalance '{"enabled":true,"max_clients":20,"kick_below_rssi":-85}'; ran "client limit: written for hostapd" "wireless.radio1_0.maxassoc=20"
t setLoadBalance '{"enabled":true,"max_clients":65,"kick_below_rssi":-85}'; want "client limit: the driver's 64 is the top" '1-64'
for m in 'setDhcpPool|{"enabled":true}' 'setWanMacClone|{"mac":"02:00:00:00:00:01"}' 'managePortForward|{"action":"add","src_dport":80,"dest_ip":"192.168.1.2","dest_port":80}'; do
	t "${m%%|*}" "${m#*|}"; want "${m%%|*}: refused on an access point" 'access point'; notran "${m%%|*}: nothing written" "uci set"
done
t reclaimApModules '{"persist":true}'; want "reclaimApModules refused" '"ok":false'
t setStaBridge '{"enabled":true,"band":"5g","ssid":"x"}'; want "client bridge refused" '"ok":false'
t setRadiusSsid '{"band":"5g","auth_server":"192.168.1.9","auth_secret":"s"}'; want "WPA-Enterprise refused without EAP in hostapd" '"ok":false'
printf '#!/bin/sh\n[ "$1" = -veap ]\n' > /usr/sbin/hostapd; chmod 755 /usr/sbin/hostapd
t setRadiusSsid '{"band":"5g","auth_server":"192.168.1.9","auth_secret":"s"}'; want "WPA-Enterprise with it" '"ok":true'

t setWifiTuning '{"dtim_period":3,"bss_transition":true,"beacon_int":100,"fragm_threshold":1000,"rts_threshold":2347,"short_preamble":true,"max_inactivity":600,"wmm":false,"uapsd":true}'
ran "tuning: the preamble goes to the SSID" "uci set wireless.radio1_0.short_preamble=1"; notran "tuning: no option OpenWrt ignores" "fragm_threshold=1000"; notran "tuning: WMM cannot be turned off" "wmm=0"
notran "tuning: no RTS threshold, the driver refuses it and the band stays down" "rts_threshold=2347"; ran "tuning: a saved RTS threshold is removed" "uci -q delete wireless.radio1.rts_threshold"
t setRadioConfig '{"band":"5g","channel":"40","htmode":"VHT80","country":"FR"}'; notran "channel change: the power is left alone" "wireless.radio1.txpower"
t setRadioConfig '{"band":"5g","channel":"auto","htmode":"VHT80","country":"FR"}'; want "radio: no automatic channel, the driver has no survey and the band stays down" '"ok":false'; notran "radio: refused before any write" "wireless.radio1.channel=auto"
t setRadioConfig '{"band":"5g","channel":"132","htmode":"VHT80","country":"FR"}'; want "radio: 80 MHz refused on channel 132" '"ok":false'
for a in '"channel":"52","htmode":"VHT80","country":"FR"' '"channel":"36","htmode":"VHT160","country":"FR"'; do
	t setRadioConfig "{\"band\":\"5g\",$a}"; want "radio: radar channels and 160 MHz refused until W7 ($a)" '"refused":"radar"'; notran "radio: nothing written then" "uci set"
done
answer "uci -q get wireless.radio1.country" <<< FR
t setRadioConfig '{"band":"5g","channel":"40","htmode":"VHT80","country":"US"}'; want "radio: another country refused until W7" '"refused":"country"'; notran "country: nothing written then" "uci set"
t setRadioConfig '{"band":"5g","channel":"40","htmode":"VHT80","country":"FR","txpower":23}'; ran "radio: 23 dBm on 5 GHz is not cut to 16" "wireless.radio1.txpower=23"
echo 1 > "$OW/$(key 'uci -q get firewall.@zone[0].name').rc" # no firewall zone: the plugin stops looking
t configureGuestSsid '{"band":"24g","enabled":true,"ssid":"Guests","key":"guest-key-1","vlanid":0}'; ran "guest: VLAN 0 removes the old VLAN" "uci -q delete wireless.radio0_1.vlanid"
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
t getStatus '{}'; want "what the image can do is told to /pro/" '"router_mode":false'; want "and the channel switch it cannot" '"csa_5":false'
rm -f /tmp/i29_*.json; sed -i "/radio0_0.maxassoc/d" "$OW/uci_show_wireless"; echo "wireless.radio0_0.maxassoc='127'" >> "$OW/uci_show_wireless"
answer 'uci show network' <<'EOF'
network.lan=interface
network.lan.proto='static'
network.lan.ipaddr='192.168.1.7/24'
network.lan.dns='192.168.1.1' '9.9.9.9'
EOF
t getStatus '{}'; want "a DNS list is shown without its quotes" '"lan_dns":"192.168.1.1 9.9.9.9"'
echo "$R" | lua5.1 -e 'local d=require("cjson").decode(io.read("*a")); local s=d.stations[1]
	os.exit(d.primary_ssids["24g"].maxassoc==64 and s and s.tx_bytes and s.rx_bytes==nil and s.tx_retries==nil and s.tx_failed==nil
		and d.caps.air_stats==false and d.caps.sta_bridge==false and 0 or 1)' \
	&& echo "  ok   no more devices than the driver takes, and no number the driver does not give" || { echo "  FAIL values the driver does not give"; fail=1; }
printf '#!/bin/sh\necho "ping: bad address" >&2; exit 1\n' > /usr/sbin/ping; chmod 755 /usr/sbin/ping
t runDiag '{"tool":"ping","target":"nowhere.invalid"}'; want "diagnostics: the error is shown" 'bad address'

echo "02:00:00:00:00:01" > /etc/i29pro_paused_macs; printf 'broadcast=1\nmulticast=0\n' > /etc/i29pro_storm.conf
printf 'enabled=1\niface=wlan0.1\ndown_kbps=9000\n' > /etc/i29pro_qos.conf
echo '[{"ifname":"wlan2.1","bssid":"02:00:00:aa:00:09","ssid":"Home","channel":44}]' > /etc/i29pro_neighbors.json
: > /tmp/i29_fake_nft_last; : > "$I29_FAKE_LOG"; lua5.1 "$PLUGIN" --reapply; L=$(cat "$I29_FAKE_LOG")
ran "after a boot: paused clients" "elements = { 02:00:00:00:00:01 }"; ran "after a boot: storm limit" "i29_storm_bc"
ran "after a boot: rate limit" "tc qdisc replace dev phy0-ap0 root cake bandwidth 9000kbit"; ran "after a boot: 802.11k neighbours" "hostapd.phy1-ap0 rrm_nr_set"

# ---- 3. nftables syntax ----------------------------------------------------------------------
echo "=== 3. nftables rules checked by the real nft"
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
