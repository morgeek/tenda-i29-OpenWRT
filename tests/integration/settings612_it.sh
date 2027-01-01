#!/bin/bash
# The settings of /pro/ behind the Config Guard (T30), on a real OpenWrt 25.12 user space, in a throwaway container:
#   docker run --rm --privileged -v "$PWD:/src:ro" openwrt/rootfs:x86-64-25.12.0 sh -c "apk update; apk add bash; bash /src/tests/integration/settings612_it.sh"
# /pro/ changes the configuration through the plugin; then OpenWrt's own programs judge the result:
#   Wi-Fi    the schema and the generator of wifi-scripts, then hostapd itself reads the file;
#   network  netifd applies it to a real bridge (veth pairs as lan0 and lan1); the bridge's VLAN table is read back.
# No radio here: hostapd only parses. The VLAN part is said to be skipped when the kernel has no VLAN-aware bridge.
fail=0
ok() { echo "  ok   $*"; }
ko() { echo "  FAIL $*"; fail=1; }
SRC=${I29_REPO_ROOT:-/src}
PLUGIN=$SRC/luci-app-i29-pro/usr/libexec/rpcd/i29pro

echo "=== OpenWrt 25.12 with the packages of the image"
mkdir -p /var/lock /var/run/ubus /var/run/hostapd /tmp/log /tmp/resolv.conf.d /tmp/apk-cache
apk update >/dev/null 2>&1
WPAD=$(grep -o 'wpad[a-z-]*' "$SRC/research/kernel-6.12/xrx500-tenda_i29.mk" | head -1)
ok_apk=0
for try in 1 2 3 4; do
	if [ "$try" -eq 2 ]; then
		for r in /etc/apk/repositories /etc/apk/repositories.d/*.list; do
			[ -f "$r" ] && sed -i 's|https://downloads\.openwrt\.org|https://ftp.halifax.rwth-aachen.de/openwrt|g' "$r"
		done
		apk update >/dev/null 2>&1 || true
	fi
	if apk add --cache-dir /tmp/apk-cache "$WPAD" usteer wifi-scripts lua luci-lib-jsonc luci-lib-nixio ip-full ip-bridge >/tmp/apk.log 2>&1; then
		ok_apk=1; break
	fi
	echo "=== apk attempt $try failed:"
	grep -i "error" /tmp/apk.log | tail -5
	[ "$try" -lt 4 ] && sleep $((try * 5))
done
[ "$ok_apk" = 1 ] && [ -x /usr/sbin/hostapd ] && ok "$WPAD, the one of the image" || { ko "apk: $(tail -3 /tmp/apk.log)"; exit 1; }
rm -rf /tmp/stage; sh "$SRC/research/kernel-6.12/pro/stage.sh" "$SRC" /tmp/stage && cp -a /tmp/stage/. /
# What config_generate and wifi-detect write for tenda,i29-guard, then the section names of the image
cat > /etc/config/network <<'EOF'
config interface 'loopback'
	option device 'lo'
	option proto 'static'
	list ipaddr '127.0.0.1/8'

config device
	option name 'br-lan'
	option type 'bridge'
	list ports 'lan0'
	list ports 'lan1'

config interface 'lan'
	option device 'br-lan'
	option proto 'dhcp'

config interface 'lan6'
	option device 'br-lan'
	option proto 'dhcpv6'
EOF
[ -s /etc/config/system ] || printf "config system\n\toption hostname 'OpenWrt'\n\toption timezone 'UTC'\n" > /etc/config/system
cat > /etc/config/dhcp <<'EOF'
config dnsmasq
	option leasefile '/tmp/dhcp.leases'

config dhcp 'lan'
	option interface 'lan'
	option start '100'
	option limit '150'
	option leasetime '12h'
	option dhcpv4 'server'
	option dhcpv6 'server'
	option ra 'server'
EOF
cat > /etc/config/wireless <<'EOF'
config wifi-device 'radio0'
	option type 'mac80211'
	option path 'pci0000:00/0000:00:00.0/0000:01:00.0'
	option band '5g'
	option channel '36'
	option htmode 'HE80'

config wifi-iface 'default_radio0'
	option device 'radio0'
	option network 'lan'
	option mode 'ap'
	option ssid 'OpenWrt'
	option encryption 'none'
	option disabled '1'

config wifi-device 'radio1'
	option type 'mac80211'
	option path 'pci0001:00/0001:00:00.0/0001:01:00.0'
	option band '2g'
	option channel '1'
	option htmode 'HE20'

config wifi-iface 'default_radio1'
	option device 'radio1'
	option network 'lan'
	option mode 'ap'
	option ssid 'OpenWrt'
	option encryption 'none'
	option disabled '1'
EOF
sh "$SRC/research/kernel-6.12/files/usr/libexec/i29-wifi-compat"
# The plugin reloads services in the background: here the test does it when it wants to look
for s in network uhttpd dropbear firewall dnsmasq cron; do printf '#!/bin/sh\necho "%s $*" >> /tmp/initd.log\n' "$s" > /etc/init.d/$s; chmod 755 /etc/init.d/$s; done
printf '#!/bin/sh\necho "wifi $*" >> /tmp/initd.log\n' > /sbin/wifi; chmod 755 /sbin/wifi

R=""
call() { R=$(echo "$2" | lua "$PLUGIN" call "$1" 2>&1); }
confirm() { echo '{"action":"confirm"}' | lua "$PLUGIN" call configGuard >/dev/null 2>&1; }
good() { case $R in *'"ok":true'*) ok "$1" ;; *) ko "$1: $R" ;; esac; }
bad() { case $R in *'"ok":false'*"$2"*) ok "$1" ;; *) ko "$1: $R" ;; esac; }
ap() { # $1 = section, $2 = what; the rest: lines that hostapd's file must hold
	local sec=$1 what=$2 o l; shift 2
	rm -f /tmp/ap.conf
	o=$(ucode -L /usr/share/ucode "$SRC/tests/integration/render612.uc" "$sec" /tmp/ap.conf 2>&1)
	case $o in *"not present in the schema"*OK*|OK*) ;; *) ko "$what: netifd's scripts say: $o"; return ;; esac
	for l in "$@"; do grep -qx -- "$l" /tmp/ap.conf || { ko "$what: no line '$l'"; grep -v '^$' /tmp/ap.conf | head -40; return; }; done
	timeout 3 hostapd /tmp/ap.conf > /tmp/hostapd.log 2>&1
	if grep -qE 'unknown configuration item|errors? found|Failed to set up interface with|Invalid|invalid' /tmp/hostapd.log; then ko "$what: hostapd says: $(head -3 /tmp/hostapd.log)"; else ok "$what: accepted by netifd's scripts and hostapd"; fi
}

echo "=== control: the stock values, written as they are, would leave no Wi-Fi"
cp /etc/config/wireless /tmp/w0
uci set wireless.radio1_0.macfilter='Disabled'; uci commit wireless
ucode -L /usr/share/ucode "$SRC/tests/integration/render612.uc" radio1_0 /tmp/ap.conf 2>&1 | grep -q REFUSED && ok "macfilter 'Disabled' is refused" || ko "macfilter 'Disabled' accepted?"
cp /tmp/w0 /etc/config/wireless
uci set wireless.radio1_0.encryption='psk2-aes'; uci set wireless.radio1_0.key='secret-key-1'; uci commit wireless
ucode -L /usr/share/ucode "$SRC/tests/integration/render612.uc" radio1_0 /tmp/ap.conf >/dev/null 2>&1
grep -q '^wpa_passphrase=' /tmp/ap.conf && ko "psk2-aes understood?" || ok "encryption 'psk2-aes' gives an SSID without a key"
cp /tmp/w0 /etc/config/wireless

echo "=== main SSIDs"
for e in "psk2-aes|wpa_key_mgmt=WPA-PSK|ieee80211w=0" "psk3-mixed-aes|wpa_key_mgmt=SAE WPA-PSK WPA-PSK-SHA256|ieee80211w=1" "psk3-aes|wpa_key_mgmt=SAE|ieee80211w=2"; do
	IFS='|' read -r enc mgmt mfp <<< "$e"
	call setPrimarySsid "{\"band\":\"5g\",\"ssid\":\"Maison é\",\"encryption\":\"$enc\",\"key\":\"secret-key-1\",\"hidden\":true,\"isolate\":true,\"maxassoc\":50,\"disabled\":false}"; good "setPrimarySsid $enc"; confirm
	ap radio1_0 "5 GHz $enc" "$mgmt" "$mfp" wpa_passphrase=secret-key-1 wpa_pairwise=CCMP ignore_broadcast_ssid=1 ap_isolate=1 max_num_sta=50
	echo '{}' | lua "$PLUGIN" call getStatus > /tmp/st.json 2>/dev/null
	shown=$(lua -e 'local j=require"luci.jsonc".parse(io.open("/tmp/st.json"):read("*a")) local function find(t) for k,v in pairs(t) do if k=="primary_ssids" or k=="primary_ssid" then return v end if type(v)=="table" then local r=find(v) if r then return r end end end end local p=find(j) print(p and p["5g"] and p["5g"].encryption)')
	[ "$shown" = "$enc" ] && ok "/pro/ shows $enc" || ko "/pro/ shows '$shown' for $enc"
done

call setPrimarySsid '{"band":"5g","ssid":"Maison é","encryption":"psk3-aes","key":"secret-key-1","maxassoc":100,"disabled":false}'; good "more devices than the band takes"; confirm
ap radio1_0 "5 GHz without a limit of its own" "wpa_key_mgmt=SAE"; grep -q '^max_num_sta=' /tmp/ap.conf && ko "a limit of the network is left: $(grep '^max_num_sta=' /tmp/ap.conf)" || ok "no limit of its own: the driver has the one of the band"

echo "=== 802.11r (FT) sets unique nasid accepted by hostapd (T208 / T220)"
call setPrimarySsid '{"band":"5g","ssid":"Maison FT","encryption":"psk2-aes","key":"secret-key-1","disabled":false,"ft":true,"mobility_domain":"29a0"}'; good "setPrimarySsid ft=true"; confirm
ft_nasid=$(uci -q get wireless.radio1_0.nasid)
case "$ft_nasid" in i29ft-*) ok "nasid generated: $ft_nasid" ;; *) ko "nasid missing or wrong: '$ft_nasid'" ;; esac
ap radio1_0 "5 GHz 802.11r FT" "wpa_key_mgmt=WPA-PSK FT-PSK" "mobility_domain=29a0" "nas_identifier=$ft_nasid" "ft_over_ds=0" "ft_psk_generate_local=1"
call setPrimarySsid '{"band":"5g","ssid":"Maison FT","encryption":"psk2-aes","key":"secret-key-1","disabled":false,"ft":false}'; good "setPrimarySsid ft=false"; confirm
[ -z "$(uci -q get wireless.radio1_0.nasid)" ] && ok "generated nasid removed on ft=false" || ko "generated nasid left behind: $(uci -q get wireless.radio1_0.nasid)"
uci set wireless.radio1_0.nasid='custom-ap-nas'; uci commit wireless
call setPrimarySsid '{"band":"5g","ssid":"Maison FT","encryption":"psk2-aes","key":"secret-key-1","disabled":false,"ft":true,"mobility_domain":"29a0"}'; good "ft=true keeps custom nasid"; confirm
[ "$(uci -q get wireless.radio1_0.nasid)" = "custom-ap-nas" ] && ok "custom nasid kept on ft=true" || ko "custom nasid overwritten"
call setPrimarySsid '{"band":"5g","ssid":"Maison FT","encryption":"psk2-aes","key":"secret-key-1","disabled":false,"ft":false}'; good "ft=false keeps custom nasid"; confirm
[ "$(uci -q get wireless.radio1_0.nasid)" = "custom-ap-nas" ] && ok "custom nasid kept on ft=false" || ko "custom nasid removed"
uci -q delete wireless.radio1_0.nasid; uci commit wireless
[ "$(uci -q get wireless.radio1.country)" = FR ] && ok "country set as /pro/ shows it" || ko "country: '$(uci -q get wireless.radio1.country)'"
call setPrimarySsid '{"band":"24g","ssid":"Open","encryption":"none","disabled":false}'; good "setPrimarySsid none"; confirm
ap radio0_0 "2.4 GHz open" wpa=0; grep -q passphrase /tmp/ap.conf && ko "key left on an open SSID"

echo "=== radio"
call setRadioConfig '{"band":"5g","channel":"100","htmode":"VHT160","txpower":15,"country":"FR"}'; bad "a radar channel is refused until W7" "52 to 140"
call setRadioConfig '{"band":"5g","channel":"44","htmode":"VHT40","txpower":15,"country":"FR"}'; good "setRadioConfig 5 GHz"; confirm
[ "$(uci get wireless.radio1.htmode) $(uci get wireless.radio1.channel) $(uci get wireless.radio1.country)" = "HE40 44 FR" ] && ok "HE40, channel 44, FR" || ko "radio1: $(uci show wireless.radio1)"
ap radio1_0 "5 GHz radio" hw_mode=a
call setRadioConfig '{"band":"24g","channel":"6","htmode":"auto","txpower":12,"country":"FR"}'; good "setRadioConfig auto width"; confirm
[ "$(uci get wireless.radio0.htmode)" = HE20 ] && ok "auto = HE20 on 2.4 GHz" || ko "auto: $(uci get wireless.radio0.htmode)"
ap radio0_0 "2.4 GHz radio" hw_mode=g
call setWifiTuning '{"dtim_period":3,"bss_transition":true}'; good "setWifiTuning"; confirm
ap radio1_0 "802.11v and DTIM" bss_transition=1 dtim_period=3
call setWifiTuning '{"dtim_period":2,"bss_transition":false,"beacon_int":200,"rts_threshold":500,"fragm_threshold":1000,"short_preamble":true,"max_inactivity":600,"wmm":false,"uapsd":true}'; good "setWifiTuning, every field"; confirm
ap radio1_0 "every tuning field reaches hostapd" preamble=1 ap_max_inactivity=600 uapsd_advertisement_enabled=1 dtim_period=2
uci set wireless.radio1_0.uapsd=0; ap radio1_0 "U-APSD off, as the page writes it where the driver has it (E97)" uapsd_advertisement_enabled=0; uci revert wireless
# Beacon, an option of the radio: render612.uc writes the access point only; hostapd.uc of 25.12 reads it on the wifi-device
for r in radio0 radio1; do
	[ "$(uci -q get wireless.$r.beacon_int) $(uci -q get wireless.$r.rts_threshold)" = "200 " ] && ok "$r: beacon set where OpenWrt reads it, no rts_threshold, which hostapd refused once" || ko "$r: $(uci show wireless.$r)"
	[ -z "$(uci -q get wireless.$r.rts)" ] && ok "$r: the RTS threshold is closed (E86)" || ko "$r: $(uci show wireless.$r)"
done
echo rts > /etc/i29pro_trials.conf
call setWifiTuning '{"dtim_period":2,"bss_transition":false,"rts_threshold":500}'; good "RTS threshold, opened for its trial"; confirm
[ "$(uci -q get wireless.radio0.rts) $(uci -q get wireless.radio1.rts)" = "500 500" ] && ok "rts on both radios" || ko "$(uci show wireless | grep rts)"
ap radio1_0 "OpenWrt's schema takes it" dtim_period=2
call setWifiTuning '{"dtim_period":2,"bss_transition":false,"rts_threshold":2347}'; good "no threshold any more"
uci show wireless | grep -q '\.rts' && ko "$(uci show wireless | grep rts)" || ok "the option is gone"
call configGuard '{"action":"rollback"}'; good "rollback"; sleep 3
[ "$(uci -q get wireless.radio1.rts)" = 500 ] && ok "the Config Guard puts the threshold back" || ko "$(uci show wireless.radio1)"
call setWifiTuning '{"dtim_period":2,"bss_transition":false,"rts_threshold":2347}'; confirm
rm /etc/i29pro_trials.conf
# The network mode, 802.11b, WMM and the renewal of the key (F9), up to the file that hostapd reads: the radio part of it too
mkdir -p /tmp/nl; cat > /tmp/nl/nl80211.uc <<'EOF'
// What the i29's driver answers for a radio, as far as OpenWrt's scripts look: Wi-Fi 4, 5 and 6
let ap = { iftypes: { ap: true }, he_cap_mac: [ 0, 0, 0, 0, 0, 0 ], he_cap_phy: [ 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 ] };
let band = { ht_capa: 0x63, vht_capa: 0x20, iftype_data: [ ap ] };
let constants = { NL80211_CMD_GET_WIPHY: 1, NLM_F_DUMP: 0x300 };
export { constants as 'const' };
export function request() { return { wiphy_bands: [ band, band ], extended_features: [], cipher_suites: [] }; };
EOF
radio_conf() { ucode -L /tmp/nl -L /usr/share/ucode "$SRC/tests/integration/radio612.uc" "$1" > /tmp/radio.conf 2>&1; }
has() { local what=$1 l; shift; for l in "$@"; do case $l in !*) grep -q "^${l#!}" /tmp/radio.conf && { ko "$what: '${l#!}' is there"; return; } ;; *) grep -qx -- "$l" /tmp/radio.conf || { ko "$what: no line '$l'"; cat /tmp/radio.conf; return; } ;; esac; done; ok "$what"; }
echo modes > /etc/i29pro_trials.conf
OFDM="supported_rates=60 90 120 180 240 360 480 540"
radio_conf radio0; has "2.4 GHz as it starts: Wi-Fi 4 and 6, without 802.11b" ieee80211n=1 ieee80211ax=1 "$OFDM" "basic_rates=60 120 240"
mode() { call setRadioConfig "{\"band\":\"$1\",\"channel\":\"$2\",\"htmode\":\"$3\",\"mode\":\"$4\",\"country\":\"FR\"}"; good "mode $4"; confirm; }
mode 24g 6 VHT20 bgnax; radio_conf radio0; has "b/g/n/ax" ieee80211n=1 ieee80211ax=1 !supported_rates !basic_rates
mode 24g 6 VHT40 bgn; radio_conf radio0; has "b/g/n" ieee80211n=1 !ieee80211ax=1 !supported_rates; grep -q '^ht_capab=\[HT40+\]' /tmp/radio.conf && ok "on 40 MHz" || ko "$(grep ht_capab /tmp/radio.conf)"
mode 24g 6 VHT20 bg; radio_conf radio0; has "b/g" !ieee80211n=1 !ieee80211ax=1 !supported_rates
mode 24g 6 VHT20 b; radio_conf radio0; has "802.11b alone" !ieee80211n=1 "supported_rates=10 20 55 110" "basic_rates=10 20"
mode 24g 6 VHT20 g; radio_conf radio0; has "802.11g alone: no rate of 802.11b is left" !ieee80211n=1 "$OFDM"
mode 5g 36 VHT80 anac; radio_conf radio1; has "a/n/ac" ieee80211n=1 ieee80211ac=1 vht_oper_chwidth=1 !ieee80211ax=1
mode 5g 36 VHT40 an; radio_conf radio1; has "a/n" ieee80211n=1 !ieee80211ac=1 !ieee80211ax=1
call setWifiTuning '{"dtim_period":2,"bss_transition":false,"wmm":false}'; bad "WMM off is refused with Wi-Fi 4" '"refused":"wmm"'
mode 5g 36 VHT20 a; radio_conf radio1; has "802.11a" !ieee80211n=1 !ieee80211ac=1 !ieee80211ax=1
ap radio1_0 "WMM is on" wmm_enabled=1
call setWifiTuning '{"dtim_period":2,"bss_transition":false,"wmm":false}'; good "WMM off"; confirm
ap radio1_0 "WMM off is the last word" wmm_enabled=0; [ "$(grep '^wmm_enabled' /tmp/ap.conf | tail -1)" = wmm_enabled=0 ] && ok "after OpenWrt's own line" || ko "$(grep wmm /tmp/ap.conf)"
call setWifiTuning '{"dtim_period":2,"bss_transition":false,"wmm":false}'; confirm; [ "$(uci -q get wireless.radio1_0.hostapd_bss_options)" = "wmm_enabled=0" ] && ok "asked twice, written once" || ko "$(uci show wireless.radio1_0)"
mode 5g 36 VHT80 anacax; mode 24g 6 VHT20 gnax
uci show wireless | grep -qE 'hostapd_bss_options|legacy_rates|supported_rates|basic_rates' && ko "left: $(uci show wireless | grep -E 'bss_options|_rates')" || ok "back to the start: nothing is left of the other modes"
[ "$(uci get wireless.radio0.htmode) $(uci get wireless.radio1.htmode)" = "HE20 HE80" ] && ok "HE20 and HE80 again" || ko "$(uci show wireless | grep htmode)"
rm /etc/i29pro_trials.conf
ap radio1_0 "no renewal of its own: hostapd's day"; grep -q wpa_group_rekey /tmp/ap.conf && ko "$(grep rekey /tmp/ap.conf)"
call setPrimarySsid '{"band":"5g","ssid":"Maison","encryption":"psk2-aes","key":"secret-key-1","disabled":false,"rekey":3600}'; good "a new key every hour"; confirm
ap radio1_0 "the renewal reaches hostapd" wpa_group_rekey=3600
call setPrimarySsid '{"band":"5g","ssid":"Maison","encryption":"psk2-aes","key":"secret-key-1","disabled":false,"rekey":86400}'; confirm
[ -z "$(uci -q get wireless.radio1_0.wpa_group_rekey)" ] && ok "a day: nothing in the settings" || ko "$(uci show wireless.radio1_0)"
# OpenWrt gives a threshold to the driver and never takes it back: wifi-scripts/i29.uc does, before the radio starts
mkdir -p /tmp/iw; cp "$SRC/research/kernel-6.12/wifi-scripts/i29.uc" /usr/share/ucode/wifi/
printf '#!/bin/sh\n[ "$*" = "phy phy1 info" ] && cat /tmp/iw/info\n' > /tmp/iw/iw; chmod 755 /tmp/iw/iw
radio() { PATH=/tmp/iw:$PATH ucode -e "import * as i29 from 'wifi.i29'; let d = { phy: 'phy1', config: $1, interfaces: {} }; i29.prepare(d); print(d.config.rts ?? 'nothing');"; }
printf 'Wiphy phy1\n\tmax # scan SSIDs: 4\n\tFragmentation threshold: 1000\n' > /tmp/iw/info
[ "$(radio "{}")" = nothing ] && ok "a driver without a threshold is not told anything" || ko "$(radio "{}")"
printf '\tRTS threshold: 500\n' >> /tmp/iw/info
[ "$(radio "{}")" = off ] && ok "a driver that still has one drops it" || ko "$(radio "{}")"
[ "$(radio "{ rts: 300 }")" = 300 ] && ok "the one of the settings goes first" || ko "$(radio "{ rts: 300 }")"
uci show wireless | grep -qE 'fragm_threshold|\.wmm=|radio[01]\.short_preamble' && ko "options that OpenWrt ignores: $(uci show wireless | grep -E 'fragm|wmm|preamble')" || ok "no option that OpenWrt ignores is written"
call setRadiusSsid '{"band":"5g","auth_server":"192.168.77.9","auth_port":1812,"auth_secret":"radius-secret"}'; good "setRadiusSsid"; confirm
ap radio1_0 "WPA-Enterprise" auth_server_addr=192.168.77.9 auth_server_port=1812 auth_server_shared_secret=radius-secret
grep -q '^wpa_key_mgmt=.*WPA-EAP' /tmp/ap.conf && ok "with EAP" || ko "key management: $(grep key_mgmt /tmp/ap.conf)"
# The form of the network has no such choice: saved as it was, for another name, it must not put the former passphrase back
call getStatus '{}'; echo "$R" | grep -q '"auth_server":"192.168.77.9"' && ok "/pro/ shows the server" || ko "no server in the state"; echo "$R" | grep -q radius-secret && ko "the secret is in the state" || ok "without its secret"
call setPrimarySsid '{"band":"5g","ssid":"Bureau","encryption":"wpa2","key":"","disabled":false}'; good "another name for it"; confirm
ap radio1_0 "still WPA-Enterprise" ssid2='"Bureau"' auth_server_addr=192.168.77.9 auth_server_shared_secret=radius-secret; grep -q '^wpa_key_mgmt=.*WPA-EAP' /tmp/ap.conf && ok "with EAP" || ko "key management: $(grep key_mgmt /tmp/ap.conf)"
call setPrimarySsid '{"band":"24g","ssid":"Bureau","encryption":"wpa2","key":"","disabled":false}'; bad "but not for a band without a server" "Unsupported encryption"
call setPrimarySsid '{"band":"5g","ssid":"Maison","encryption":"psk2-aes","key":"secret-key-1","disabled":false}'; good "back to a passphrase"; confirm
ap radio1_0 "WPA2 again" wpa_key_mgmt=WPA-PSK; grep -q auth_server /tmp/ap.conf && ko "RADIUS server left" || ok "no RADIUS left"
call setPrimarySsid '{"band":"5g","ssid":"Maison","encryption":"psk3-aes","key":"secret-key-1","disabled":false}'; confirm
call setRadiusSsid '{"band":"5g","auth_server":"192.168.77.9","auth_port":1812,"auth_secret":"radius-secret"}'; confirm
ap radio1_0 "after WPA3 alone: protected frames are no longer wanted from everyone" ieee80211w=1
call setPrimarySsid '{"band":"5g","ssid":"Maison","encryption":"psk3-aes","key":"secret-key-1","disabled":false}'; confirm

echo "=== MAC filter"
call setMacFilter '{"section":"radio1_0","mode":"allow","macs":"02:00:00:00:00:01 02:00:00:00:00:02"}'; good "setMacFilter allow"; confirm
ap radio1_0 "allow list" macaddr_acl=1 accept_mac_file=/var/run/hostapd-wlantest.maclist
[ "$(grep -c : /var/run/hostapd-wlantest.maclist)" = 2 ] && ok "two addresses" || ko "list: $(cat /var/run/hostapd-wlantest.maclist)"
call setMacFilter '{"section":"radio1_0","mode":"disabled","macs":""}'; good "setMacFilter disabled"; confirm
ap radio1_0 "no filter"; grep -q mac_file /tmp/ap.conf && ko "filter still there" || ok "no filter left"

echo "=== guest SSID and several keys"
uci -q get wireless.radio1_1 >/dev/null && ko "guest section already there" || ok "no guest section at first, as on a new system"
call configureGuestSsid '{"band":"5g","enabled":true,"ssid":"Invites","key":"guest-key-1","isolate":true}'; good "configureGuestSsid"; confirm
ap radio1_1 "guest SSID" wpa_passphrase=guest-key-1 ap_isolate=1
[ "$(uci -q get wireless.radio1_1.bridge_isolate)" = 1 ] && ok "isolated from the guests of the other band (guests612_it.sh)" || ko "no bridge_isolate"
call configureGuestSsid '{"band":"5g","enabled":true,"ssid":"Visiteurs","key":"","isolate":true}'; good "renamed without its key"; confirm
ap radio1_1 "it keeps its key" 'ssid2="Visiteurs"' wpa_passphrase=guest-key-1
call configureGuestSsid '{"band":"24g","enabled":true,"ssid":"Nouveau","key":"","isolate":true}'; bad "a new guest network needs a key" "Invalid WPA2 key"
uci -q get wireless.radio0_1 >/dev/null && ko "something was written" || ok "nothing written"
call manageMultiPsk '{"section":"radio1_0","action":"add","label":"x","mac":"","key":"other-key-1"}'; bad "several keys refused on a WPA3 SSID" "WPA2-PSK"
call setPrimarySsid '{"band":"5g","ssid":"Maison","encryption":"psk2-aes","key":"secret-key-1","disabled":false}'; confirm
call manageMultiPsk '{"section":"radio1_0","action":"add","label":"Tablette","mac":"","key":"other-key-1"}'; good "manageMultiPsk"; confirm
call manageMultiPsk '{"section":"radio1_0","action":"add","label":"Amis","mac":"02:00:00:00:00:09","key":"it'"'"'s $HOME \"2\""}'; good "a key with quotes"; confirm
ap radio1_0 "several keys" wpa_passphrase=secret-key-1 wpa_psk_file=/var/run/hostapd-wlantest.psk
[ "$(cat /var/run/hostapd-wlantest.psk)" = "00:00:00:00:00:00 other-key-1
02:00:00:00:00:09 it's \$HOME \"2\"" ] && ok "both keys reach hostapd, where it can read them" || ko "psk: $(cat /var/run/hostapd-wlantest.psk)"
# An upgrade from an image up to trial 13 kept the keys but not the list: a key added then removed all the others
cp /etc/hostapd.psk.radio1_0 /tmp/psk.kept; rm -f /etc/hostapd.psk.radio1_0 /tmp/i29_slow.json
call getStatus '{}'; echo "$R" > /tmp/psk.json; p='@.multi_psk.radio1_0'
[ "$(jsonfilter -i /tmp/psk.json -e "$p.enabled") $(jsonfilter -i /tmp/psk.json -e "$p.entries[1].mac")" = "true 02:00:00:00:00:09" ] &&
	ok "list lost: made again from the keys" || ko "list lost: $(jsonfilter -i /tmp/psk.json -e "$p")"
case $R in *other-key-1*) ko "a key is shown to the page" ;; *) ok "without showing them to the page" ;; esac
call manageMultiPsk '{"section":"radio1_0","action":"add","label":"Neuf","mac":"","key":"third-key-1"}'; good "a key added after that"; confirm
[ "$(uci show wireless | grep -c '=wifi-station')" = 3 ] && uci show wireless | grep -qF 'other-key-1' && [ "$(uci -q get wireless.i29psk_radio1_0_2.key)" = "it's \$HOME \"2\"" ] &&
	ok "the two others are still there" || ko "$(uci show wireless | grep i29psk)"
call manageMultiPsk '{"section":"radio1_0","action":"delete","id":3}'; good "and removed again"; confirm
cp /tmp/psk.kept /etc/hostapd.psk.radio1_0
call manageMultiPsk '{"section":"radio1_0","action":"delete","id":1}'; good "one key removed"; confirm
[ "$(uci show wireless | grep -c =wifi-station)" = 1 ] && ok "one left" || ko "$(uci show wireless | grep station)"
call manageMultiPsk '{"section":"radio1_0","action":"clear"}'; good "all removed"; confirm
uci show wireless | grep -q wifi-station && ko "keys left" || ok "none left"

echo "=== nobody confirms: the list of the keys and the isolation of the guests go back with the network"
undone() { call configGuard '{"action":"rollback"}'; good "$1"; sleep 2; }
keys() { call getStatus '{}'; echo "$R" > /tmp/psk.json; echo "$(jsonfilter -i /tmp/psk.json -e '@.multi_psk.radio1_0.entries[*].label' | tr '\n' ' ')$(uci show wireless | grep -c =wifi-station)"; }
call manageMultiPsk '{"section":"radio1_0","action":"add","label":"Essai","mac":"","key":"other-key-2"}'; good "a first key"; undone "not confirmed"
[ ! -e /etc/hostapd.psk.radio1_0 ] && [ "$(keys)" = 0 ] && ok "no key, and no list" || ko "$(keys), $(ls /etc/hostapd.psk.radio1_0)"
call manageMultiPsk '{"section":"radio1_0","action":"add","label":"Essai","mac":"","key":"other-key-2"}'; confirm
call manageMultiPsk '{"section":"radio1_0","action":"clear"}'; good "all removed"; undone "not confirmed"
[ "$(keys)" = "Essai 1" ] && ok "the key works again, and the page shows it" || ko "a key that works and that nobody sees: $(keys)"
call manageMultiPsk '{"section":"radio1_0","action":"clear"}'; confirm
call configureGuestSsid '{"band":"5g","enabled":true,"ssid":"Invites","key":"guest-key-1","isolate":true,"block_lan":true,"allow_hosts":"192.168.77.9"}'; confirm
cp /etc/i29pro_guest_iso.conf /tmp/iso0; grep -qx block_5g=1 /tmp/iso0 || ko "no isolation to begin with"
call configureGuestSsid '{"band":"5g","enabled":false}'; good "the guests switched off"; undone "not confirmed"
[ "$(uci -q get wireless.radio1_1.disabled)" = 0 ] && cmp -s /tmp/iso0 /etc/i29pro_guest_iso.conf && ok "they are back, still kept out of the home network" || ko "back without their isolation: $(tr '\n' ' ' < /etc/i29pro_guest_iso.conf)"

echo "=== more networks on a band (W31): 7 on 2.4 GHz, 4 on 5 GHz"
echo networks > /etc/i29pro_trials.conf
for n in "24g 1" "24g 2" "24g 3" "24g 4" "24g 5" "24g 6" "5g 1" "5g 2" "5g 3"; do
	call configureGuestSsid "{\"band\":\"${n% *}\",\"slot\":${n#* },\"enabled\":true,\"ssid\":\"Net ${n#* }\",\"key\":\"net-key-${n#* }\",\"isolate\":true}"; confirm
done
[ "$(uci show wireless | grep -c '^wireless.radio[01]_[0-9]=wifi-iface')" = 11 ] && ok "eleven networks" || ko "$(uci show wireless | grep '=wifi-iface')"
for s in radio0_6 radio1_3; do ap $s "the last one, $s" "ssid2=\"Net ${s#*_}\"" wpa_passphrase=net-key-${s#*_} ap_isolate=1; done
call manageMultiPsk '{"section":"radio0_4","action":"add","label":"Capteur","mac":"","key":"other-key-4"}'; good "a key of its own"; confirm; call setQosConfig '{"section":"radio0_4","up_kbps":900}'; good "a speed limit"
call configureGuestSsid '{"band":"24g","slot":4,"remove":true}'; good "removed, but not confirmed"; [ ! -e /etc/hostapd.psk.radio0_4 ] && [ ! -s /etc/i29pro_qos.conf ] || ko "its keys or its limit stay"; undone "not confirmed"
[ "$(uci -q get wireless.radio0_4.ssid)" = "Net 4" ] && grep -q other-key-4 /etc/hostapd.psk.radio0_4 && grep -qx radio0_4=0,900,0,0 /etc/i29pro_qos.conf && ok "it is back, with its own keys and its limit" || ko "back without its keys or its limit: $(uci -q get wireless.radio0_4.ssid) $(cat /etc/i29pro_qos.conf)"
call configureGuestSsid '{"band":"24g","slot":3,"remove":true}'; confirm; cp /etc/config/wireless /tmp/w3
uci -q get wireless.radio0_3 >/dev/null && ko "not removed" || ok "one in the middle removed"
sh "$SRC/research/kernel-6.12/files/usr/libexec/i29-wifi-compat"; cmp -s /tmp/w3 /etc/config/wireless && [ "$(uci -q get wireless.radio0_4.ssid)" = "Net 4" ] && ok "at the next start, those after it keep their names, so their keys" || ko "renamed: $(uci show wireless | grep ssid=)"
call setSsidEnabled '{"section":"radio0_4","enabled":false}'; good "one switched off"; confirm
for n in "24g 2" "24g 4" "24g 5" "24g 6" "5g 2" "5g 3"; do call configureGuestSsid "{\"band\":\"${n% *}\",\"slot\":${n#* },\"remove\":true}"; good "removed: $n"; confirm; done
uci delete wireless.radio0_1; uci commit wireless; rm -f /etc/i29pro_trials.conf
[ "$(uci show wireless | grep -c '=wifi-iface') $(uci show wireless | grep -c =wifi-station)" = "3 0" ] && ok "as before" || ko "left: $(uci show wireless | grep '=wifi-')"

echo "=== network, applied by the real netifd"
for i in lan0 lan1; do ip link add $i type veth peer name x$i; ip link set x$i up; done
ubusd & sleep 1
/sbin/netifd > /tmp/netifd.log 2>&1 & sleep 3
apply() { ubus call network reload; sleep 4; }
apply
[ "$(ls /sys/class/net/br-lan/brif 2>/dev/null | sort | tr '\n' ' ')" = "lan0 lan1 " ] && ok "both sockets in br-lan" || ko "bridge: $(ls /sys/class/net/br-lan/brif 2>&1) $(tail -3 /tmp/netifd.log)"
call setLanConfig '{"proto":"static","ipaddr":"192.168.77.2","netmask":"255.255.255.0","gateway":"192.168.77.1","dns":"9.9.9.9 1.1.1.1"}'; good "setLanConfig static"; confirm; apply
ip -4 addr show br-lan | grep -q '192.168.77.2/24' && ok "address on br-lan" || ko "address: $(ip -4 addr show br-lan)"
ip route | grep -q 'default via 192.168.77.1 dev br-lan' && ok "gateway" || ko "route: $(ip route)"
grep -q 9.9.9.9 /tmp/resolv.conf.d/resolv.conf.auto 2>/dev/null && ok "DNS" || ko "dns: $(cat /tmp/resolv.conf.d/resolv.conf.auto 2>&1)"
[ "$(uci get dhcp.lan.ignore) $(uci get dhcp.lan.ra)" = "1 disabled" ] && ok "no DHCP server and no IPv6 announcement on the home network" || ko "dhcp: $(uci show dhcp.lan)"
call setLanDns '{"dns":"9.9.9.10"}'; good "setLanDns"; confirm; apply
grep -q 9.9.9.10 /tmp/resolv.conf.d/resolv.conf.auto && ok "new DNS" || ko "dns"
call setIpv6Config '{"mode":"static","ip6addr":"fd00:7::2/64","ip6gw":"fd00:7::1"}'; good "setIpv6Config static"; confirm; apply
ip -6 addr show br-lan | grep -q 'fd00:7::2/64' && ok "IPv6 address" || ko "IPv6: $(ip -6 addr show br-lan)"
call setIpv6Config '{"mode":"disabled"}'; good "setIpv6Config disabled"; confirm; apply
[ "$(cat /proc/sys/net/ipv6/conf/br-lan/disable_ipv6)" = 1 ] && ok "IPv6 off on br-lan" || ko "IPv6 still on"
call setIpv6Config '{"mode":"slaac"}'; good "setIpv6Config slaac"; confirm; apply
[ "$(uci get network.lan6.proto) $(uci get network.lan6.device)" = "dhcpv6 @lan" ] && ok "lan6 by DHCPv6 / router advertisements" || ko "lan6: $(uci show network.lan6)"
echo '{}' | lua "$PLUGIN" call getNetworkOverview > /tmp/no.json 2>/dev/null
j() { jsonfilter -i /tmp/no.json -e "$1"; }
[ "$(j '@.interfaces[@.name="lan"].device') $(j '@.interfaces[@.name="lan"].ipaddr') $(j '@.interfaces[@.name="lan"].netmask') $(j '@.interfaces[@.name="lan"].gateway')" = "br-lan 192.168.77.2 255.255.255.0 192.168.77.1" ] && ok "/pro/ shows the lan as netifd runs it" || ko "shown: $(j '@.interfaces[*]')"
[ "$(j '@.ipv6_config.mode')" = slaac ] && ok "and its IPv6 mode" || ko "IPv6 shown: $(j '@.ipv6_config')"
call setLanPortSpeed '{"iface":"lan1","mode":"100f"}'; good "setLanPortSpeed"; confirm
[ "$(uci get network.i29port_lan1.speed) $(uci get network.i29port_lan1.duplex) $(uci get network.i29port_lan1.autoneg)" = "100 1 1" ] && ok "written for netifd" || ko "$(uci show network | grep i29port)"
apply; [ -e /sys/class/net/br-lan/brif/lan1 ] && ok "lan1 still in the bridge" || ko "lan1 lost"
call getExtendedStatus '{}'; case $R in *'"mode":"100f"'*) ok "shown again by /pro/" ;; *) ko "ports: $R" ;; esac
call setLanPortSpeed '{"iface":"lan1","mode":"auto"}'; good "back to automatic"; confirm
uci -q get network.i29port_lan1.speed >/dev/null && ko "speed left" || ok "no limit left"
echo "=== access point and router, back and forth, without losing a setting (F12)"
install -m 755 "$SRC/research/kernel-6.12/files/usr/sbin/i29-mode" /usr/sbin/i29-mode 2>/dev/null || { cp "$SRC/research/kernel-6.12/files/usr/sbin/i29-mode" /usr/sbin/; chmod 755 /usr/sbin/i29-mode; }
printf '#!/bin/sh\necho "odhcpd $*" >> /tmp/initd.log\n' > /etc/init.d/odhcpd; chmod 755 /etc/init.d/odhcpd
dmode() { echo '{}' | lua "$PLUGIN" call getNetworkOverview 2>/dev/null > /tmp/no.json; jsonfilter -i /tmp/no.json -e "@.device_mode$1"; }
# The fields of a mode as the page sends them back: what it was given, and "mode"
fields() { echo '{}' | lua "$PLUGIN" call getNetworkOverview 2>/dev/null | M="$1" lua -e 'local j=require("luci.jsonc"); local m=os.getenv("M"); local p=j.parse(io.read("*a")).device_mode.profiles[m]; p.mode=m; p.saved=nil; p.pppoe_pass_set=nil; p.wifi_key_set=nil; print(j.stringify(p))'; }
# An answer that refuses, and says why, in whatever order
refuses() { case $R in *'"ok":false'*) case $R in *"$2"*) ok "$1"; return ;; esac ;; esac; ko "$1: $R"; }
differ() { grep -vxFf "$1" "$2" | sed 's/^/+ /'; grep -vxFf "$2" "$1" | sed 's/^/- /'; }   # the image has no diff
# Sections in any order, the options of one in any order: what netifd reads
state() { uci export network | awk '/^config/ { s = $0; n++; if ($3 == "") s = s " " $2 "-" n; next } NF { print s ": " $1 " " $2 " " substr($0, index($0, $3)) }' | sed -E "s/(config device) device-[0-9]+/\1/" | sort; uci -q get vlan.global.enable; uci show dhcp.lan | sort; uci show wireless | grep '\.network=' ; }
[ -n "$(dmode '.profiles.router.lan_ip')" ] && [ "$(dmode .mode)" = ap ] && ok "the page gets both modes, the router never used with values of its own" || ko "modes: $(cat /tmp/no.json)"
# An access point with much to lose: fixed address, DNS servers, IPv6, VLANs, a limited socket
call setDeviceMode '{"mode":"ap","lan_proto":"static","lan_ip":"192.168.77.3","lan_mask":"255.255.255.0","lan_gw":"192.168.77.1","lan_dns":"192.168.77.1 9.9.9.9"}'; good "setDeviceMode ap"; confirm; apply
ip -4 addr show br-lan | grep -q '192.168.77.3/24' && ok "access point mode applied" || ko "AP: $(ip -4 addr show br-lan)"
call setIpv6Config '{"mode":"static","ip6addr":"fd00:77::3/64","ip6gw":"fd00:77::1"}'; good "a fixed IPv6 address"; confirm
call setQvlanConfig '{"enabled":true,"vlanlist":"1 30","lan0_trunk":true,"lan1_trunk":false,"lan1_vlanid":30,"mgr_vlan":1,"pvid":1,"ssid_vlans":{"radio1_1":30}}'; good "VLANs on, one network in VLAN 30"; confirm
# As OpenWrt writes them by itself on a first start, which /pro/ would write in another way
uci -q delete network.lan.netmask; uci -q delete network.lan.ipaddr; uci add_list network.lan.ipaddr=192.168.77.3/24; uci set network.lan.ip6assign=60; uci commit network
AP1=$(state)

call setDeviceMode '{"mode":"router","wan_port":"lan0","lan_ip":"192.168.77.1"}'; refuses "the same network on both sides refused" "same_subnet"
call setDeviceMode '{"mode":"router","lan_ip":"192.168.10.1","lan_vlan":10}'; refuses "tagged LAN without WAN VLAN refused" "WAN port"
call setDeviceMode '{"mode":"router","wan_port":"lan2","lan_ip":"192.168.10.1"}'; refuses "another socket refused" "lan0 or lan1"
[ ! -e /usr/sbin/pppd ] || mv /usr/sbin/pppd /tmp/pppd-aside
call setDeviceMode '{"mode":"router","wan_proto":"pppoe","pppoe_user":"me@isp","pppoe_pass":"x","lan_ip":"192.168.10.1"}'; refuses "PPPoE refused without its program" "ppp"
mv /etc/config/firewall /tmp/firewall-aside 2>/dev/null; printf "config defaults\n\toption input 'REJECT'\n" > /etc/config/firewall
call setDeviceMode '{"mode":"router","lan_ip":"192.168.10.1"}'; refuses "refused without a wan zone in the firewall" "no zone called wan"
printf "config defaults\n\toption input 'REJECT'\n\nconfig zone\n\toption name 'lan'\n\tlist network 'lan'\n\nconfig zone\n\toption name 'wan'\n\tlist network 'wan'\n\tlist network 'wan6'\n\toption masq '1'\n" > /etc/config/firewall
rm -rf /etc/i29pro_modes; : > /etc/i29pro_modes
call setDeviceMode '{"mode":"router","lan_ip":"192.168.10.1"}'; refuses "nothing is changed when the present mode cannot be kept" "No room"
[ "$(state)" = "$AP1" ] && [ ! -e /etc/i29_rollback/armed ] && ok "the access point is as it was, and no guard waits" || ko "changed: $(state)"
rm -f /etc/i29pro_modes

: > /tmp/initd.log
call setDeviceMode '{"mode":"router","wan_port":"lan1","wan_proto":"dhcp","lan_ip":"192.168.10.1","lan_mask":"255.255.255.0","dhcp_start":50,"dhcp_limit":120,"wan_admin":true}'; good "setDeviceMode router"
case $R in *'"remaining_sec":300'*) ok "five minutes to join the new network and confirm" ;; *) ko "guard: $R" ;; esac
[ "$(dmode .mode) $(dmode .wan_ifname) $(dmode .lan_ip) $(dmode .dhcp_start) $(dmode .profiles.ap.lan_ip) $(dmode .profiles.ap.saved)" = "router lan1 192.168.10.1 50 192.168.77.3 true" ] && ok "/pro/ shows the router, and the access point it can go back to" || ko "shown: $(dmode '')"
[ "$(uci -q get network.@device[0].ports) $(uci -q get network.wan.device) $(uci -q get network.wan6.proto) $(uci -q get network.lan.ip6assign)" = "lan0 lan1 dhcpv6 60" ] && ok "lan0 in the bridge, lan1 to the Internet, IPv6 handed on" || ko "router: $(uci show network)"
[ "$(uci -q get dhcp.lan.ignore) $(uci -q get dhcp.lan.ra) $(uci -q get dhcp.lan.dhcpv6) $(uci -q get vlan.global.enable)" = "0 server server 0" ] && ! uci show network | grep -q 'qv[in]_' && [ "$(uci -q get network.lan.device)" = br-lan ] && ok "DHCP server on, no VLAN left on the bridge" || ko "$(uci show dhcp.lan) $(uci show network | grep qv)"
[ "$(uci -q get firewall.i29_wan_admin.src) $(uci -q get firewall.i29_wan_admin.dest_port)" = "wan 22 80 443" ] && uci -q get firewall.i29_wan_admin.src_ip | grep -q '192.168.0.0/16' && ok "asked for: the page from the side of the box, private addresses only" || ko "$(uci show firewall.i29_wan_admin)"
apply
[ -e /sys/class/net/br-lan/brif/lan0 ] && [ ! -e /sys/class/net/br-lan/brif/lan1 ] && ip -4 addr show br-lan | grep -q '192.168.10.1/24' && ! ip -4 addr show br-lan | grep -q 192.168.77 && ok "netifd applies it (lan0 in br-lan, lan1 out, one address)" || ko "router netifd: $(ls /sys/class/net/br-lan/brif 2>&1) $(ip -4 addr show br-lan 2>&1)"
i=0; while [ $i -lt 15 ] && ! grep -q '^odhcpd restart' /tmp/initd.log; do sleep 1; i=$((i + 1)); done
grep -q '^firewall restart' /tmp/initd.log && grep -q '^dnsmasq restart' /tmp/initd.log && grep -q '^odhcpd restart' /tmp/initd.log && grep -q 8192 /etc/sysctl.d/98-i29-conntrack.conf && ok "firewall, dnsmasq and odhcpd run, 8192 connections" || ko "services: $(cat /tmp/initd.log)"
confirm
call setLanConfig '{"proto":"dhcp"}'; refuses "the address card of the access point refused on a router" "operating mode"
call setIpv6Config '{"mode":"slaac"}'; refuses "its IPv6 card too" "operating mode"
call setQvlanConfig '{"enabled":true,"vlanlist":"1 30"}'; refuses "and its VLANs" "operating mode"
call setDhcpPool '{"enabled":true,"start":60,"limit":100,"leasetime":"6h"}'; good "the DHCP card works on a router"; confirm
call managePortForward '{"action":"add","name":"web","proto":"tcp","src_dport":8080,"dest_ip":"192.168.10.20","dest_port":80}'; good "a port forward too"; confirm
call setLanPortSpeed '{"iface":"lan0","mode":"100f"}'; good "a socket limited while a router"; confirm
mkdir -p /tmp/sysinfo; echo tenda,i29-guard > /tmp/sysinfo/board_name
sh "$SRC/research/kernel-6.12/files/etc/uci-defaults/91-i29-access-point"
[ "$(uci -q get dhcp.lan.ignore) $(uci -q get dhcp.lan.ra)" = "0 server" ] && ok "an upgrade leaves the router its DHCP server" || ko "after an upgrade: $(uci show dhcp.lan)"
printf '#!/bin/sh\n' > /usr/sbin/pppd; chmod 755 /usr/sbin/pppd
call setDeviceMode '{"mode":"router","wan_port":"lan1","wan_proto":"pppoe","wan_vlan":35,"pppoe_user":"me@isp","pppoe_pass":"it'"'"'s \"a\" $(key) \\ `x`","lan_ip":"192.168.10.1","dhcp_start":60,"dhcp_limit":100,"wan_admin":true}'; good "PPPoE on a VLAN"; confirm
[ "$(uci -q get network.wan.password)" = "it's \"a\" \$(key) \\ \`x\`" ] && [ "$(uci -q get network.wan.device) $(uci -q get network.wan.proto) $(uci -q get network.wan.ipv6)" = "lan1.35 pppoe auto" ] && ok "its password is written as it was typed" || ko "pppoe: $(uci show network.wan)"
[ -z "$(uci -q get firewall.i29_wan_admin)" ] && ok "no page towards a provider, even when asked for" || ko "the page is open to the Internet"
case "$(dmode .profiles.router)" in *'(key)'*) ko "the password goes to the page" ;; *) ok "the page is not given the password" ;; esac
RT1=$(state)

call setDeviceMode "$(fields ap)"; good "back to the access point, with the fields that the page was given"
sleep 1
lim=$(uci -q get network.i29port_lan0.speed); uci -q delete network.i29port_lan0
AP2=$(state)
[ "$(echo "$AP2" | grep -v i29port_lan0)" = "$(echo "$AP1" | sed "s/start='100'/start='60'/;s/limit='150'/limit='100'/;s/leasetime='12h'/leasetime='6h'/" | grep -v i29port_lan0)" ] && ok "every address, VLAN and network is as before" || { ko "lost on the way"; echo "$AP1" > /tmp/ap1; echo "$AP2" > /tmp/ap2; differ /tmp/ap1 /tmp/ap2; }
[ "$lim" = 100 ] && ok "and what was set on a socket meanwhile stays" || ko "socket speed lost"
[ -n "$(uci -q get firewall.i29pf_8080_tcp)" ] && ok "the port forward waits for the next router" || ko "port forward lost"
confirm; call setLanPortSpeed '{"iface":"lan0","mode":"100f"}'; confirm
call setDeviceMode "$(fields router)"; good "a router again, without typing anything"
sleep 1
[ "$(state)" = "$RT1" ] && ok "as it was, password included" || { ko "router lost something"; echo "$RT1" > /tmp/rt1; state > /tmp/rt2; differ /tmp/rt1 /tmp/rt2; }
call configGuard '{"action":"rollback"}'; good "rollback of a change that nobody confirmed"; sleep 3
[ "$(dmode .mode) $(dmode .lan_ip) $(dmode .profiles.router.pppoe_user)" = "ap 192.168.77.3 me@isp" ] && ok "the access point is back, the router still known" || ko "after the rollback: $(dmode '')"
[ "$(ls -l /etc/i29pro_modes/router | cut -c1-10)" = "-rw-------" ] && ok "only root reads the file that holds the password" || ko "$(ls -l /etc/i29pro_modes)"
echo "=== a client, a router whose Internet comes by the Wi-Fi of the box, and back (W12)"
air() { uci export wireless; }
others() { air | awk '/^config/ { on = $3 != "'"'"'wwan'"'"'" } on && NF && $2 != "network"'; }   # the VLANs, which only an access point has, say in which one each is
CL='"mode":"client","wifi_band":"5g","wifi_ssid":"Box, 2nd floor ","wifi_sec":"psk2","sockets":"lan1","lan_ip":"192.168.20.1","lan_mask":"255.255.255.0","dhcp_start":60,"dhcp_limit":100'
KEY='it'"'"'s \"a\" $(key) \\ `x`'
apply; AP3=$(state)
[ "$(dmode .profiles.client.saved) $(dmode .profiles.client.wifi_ssid)" = "false " ] && ok "the page gets the client too, never used" || ko "client: $(dmode .profiles.client)"
command -v iw >/dev/null 2>&1 && mv "$(command -v iw)" /tmp/iw-aside
printf '#!/bin/sh\n[ "$1" = phy ] && printf "Wiphy phy1\\n\\tSupported interface modes:\\n\\t\\t * managed\\n\\t\\t * AP\\n\\tvalid interface combinations:\\n\\t\\t * #{ managed, AP } <= 8\\n"\n' > /usr/sbin/iw; chmod 755 /usr/sbin/iw
call setDeviceMode "{$CL,\"wifi_key\":\"12345678\"}"; refuses "refused with a driver that cannot join a network" no_client
printf '#!/bin/sh\n[ "$1" = phy ] && printf "Wiphy phy1\\n\\tSupported interface modes:\\n\\t\\t * managed\\n\\t\\t * AP\\n"\n' > /usr/sbin/iw
call setDeviceMode "{$CL}"; refuses "refused without the password of the network" wifi_key
call setDeviceMode "{$CL,\"wifi_key\":\"1234567\"}"; refuses "a password of 7 characters refused" "8 to 63"
call setDeviceMode "{$CL,\"wifi_key\":\"12345678\",\"wan_proto\":\"pppoe\"}"; refuses "PPPoE refused by the Wi-Fi" PPPoE
call setDeviceMode "{$CL,\"wifi_key\":\"12345678\",\"wifi_ssid\":\"\"}"; refuses "a network without a name refused" "1 to 32"
call setDeviceMode "{$CL,\"wifi_key\":\"12345678\",\"lan_ip\":\"192.168.77.1\"}"; refuses "the same network on both sides refused" same_subnet
uci set wireless.radio1.disabled=1; uci commit wireless
call setDeviceMode "{$CL,\"wifi_key\":\"12345678\"}"; refuses "refused on a band that is switched off" radio_off
uci -q delete wireless.radio1.disabled; uci commit wireless; AIR0=$(air); OTHERS=$(others)
[ "$(state)" = "$AP3" ] && [ ! -e /etc/i29_rollback/armed ] && ok "nothing is changed by a refusal" || ko "changed: $(state)"
call setDeviceMode "{$CL,\"wifi_key\":\"$KEY\"}"; good "setDeviceMode client"
[ "$(uci -q get wireless.wwan.device) $(uci -q get wireless.wwan.mode) $(uci -q get wireless.wwan.network) $(uci -q get wireless.wwan.encryption)" = "radio1 sta wan psk2" ] && [ "$(uci -q get wireless.wwan.ssid)" = "Box, 2nd floor " ] && [ "$(uci -q get wireless.wwan.key)" = "it's \"a\" \$(key) \\ \`x\`" ] && ok "the network to join, its name and its password as they were typed" || ko "wwan: $(uci show wireless.wwan)"
[ "$(uci -q get network.@device[0].ports) $(uci -q get network.wan.proto) $(uci -q get network.wan.device) $(uci -q get network.wan6.device) $(uci -q get vlan.global.enable)" = "lan1 dhcp  @wan 0" ] && ok "one socket for the devices, no socket for the Internet, VLANs off" || ko "client: $(uci show network)"
[ "$(others)" = "$OTHERS" ] && ok "our own networks are not touched" || ko "wireless: $(others)"
[ "$(dmode .mode) $(dmode .wan_ifname) $(dmode .profiles.client.wifi_key_set) $(dmode .profiles.ap.lan_ip) $(dmode .profiles.router.pppoe_user)" = "client wifi-5g true 192.168.77.3 me@isp" ] && ok "/pro/ shows the client, and the two others to go back to" || ko "shown: $(dmode '')"
case "$(dmode .profiles.client)" in *'(key)'*) ko "the password goes to the page" ;; *) ok "the page is not given the password" ;; esac
[ "$(/usr/sbin/i29-mode status | cut -d' ' -f1)" = mode=client ] && ok "i29-mode says client" || ko "$(/usr/sbin/i29-mode status)"
confirm
call setWanMacClone '{"mac":"02:00:00:00:00:01"}'; refuses "the address of a socket is not for an antenna" "antenna"
call setDhcpPool '{"enabled":true,"start":60,"limit":100,"leasetime":"6h"}'; good "the DHCP card works on a client"; confirm
call setDeviceMode "{$CL,\"wifi_ssid\":\"Another box\"}"; refuses "the password of one network is not given to another" wifi_key
call setDeviceMode "{$CL,\"wifi_band\":\"24g\"}"; good "the same network on the other band, nothing typed again"; confirm
[ "$(uci -q get wireless.wwan.device) $(uci -q get wireless.wwan.key)" = "radio0 it's \"a\" \$(key) \\ \`x\`" ] && ok "with its password" || ko "wwan: $(uci show wireless.wwan)"
CL1="$(state) $(air)"
call setDeviceMode "$(fields router)"; good "from a client to the router of before"; sleep 1
[ "$(state)" = "$RT1" ] && [ "$(others)" = "$OTHERS" ] && ! uci -q get wireless.wwan >/dev/null && ok "as it was, and the other network is left" || { ko "router after a client"; echo "$RT1" > /tmp/rt1; state > /tmp/rt2; differ /tmp/rt1 /tmp/rt2; uci show wireless.wwan; }
confirm
call setDeviceMode "$(fields client)"; refuses "the box is still plugged into the socket of the router, which the client gives to the devices" gateway_side
call setDeviceMode "$(fields client | sed 's/^{/{"force":true,/')"; good "a client again, without typing anything"; sleep 1
[ "$(state) $(air)" = "$CL1" ] && ok "as it was, password included" || { ko "client lost something"; echo "$CL1" > /tmp/cl1; echo "$(state) $(air)" > /tmp/cl2; differ /tmp/cl1 /tmp/cl2; }
confirm
call setDeviceMode "$(fields ap)"; good "the access point"; sleep 1
[ "$(state)" = "$(echo "$AP3" | sed "s/start='[0-9]*'/start='60'/;s/limit='[0-9]*'/limit='100'/")" ] && [ "$(air)" = "$AIR0" ] && ok "every address, VLAN and network is as before" || { ko "lost on the way"; echo "$AP3" > /tmp/ap1; state > /tmp/ap2; differ /tmp/ap1 /tmp/ap2; uci show wireless.wwan; }
confirm
call setDeviceMode "$(fields client)"; good "a client that nobody confirms"; sleep 1
call configGuard '{"action":"rollback"}'; good "rollback"; sleep 3
[ "$(dmode .mode) $(dmode .profiles.client.wifi_ssid)" = "ap Box, 2nd floor " ] && [ "$(air)" = "$AIR0" ] && ok "the access point is back, the network to join still known" || ko "after the rollback: $(dmode '')"
[ "$(ls -l /etc/i29pro_modes/client | cut -c1-10)" = "-rw-------" ] && ok "only root reads the file that holds its password" || ko "$(ls -l /etc/i29pro_modes)"
rm -f /usr/sbin/iw; [ ! -e /tmp/iw-aside ] || mv /tmp/iw-aside /usr/sbin/iw
call setLanPortSpeed '{"iface":"lan0","mode":"auto"}'; confirm
call setQvlanConfig '{"enabled":false}'; confirm
rm -f /usr/sbin/pppd; [ ! -e /tmp/pppd-aside ] || mv /tmp/pppd-aside /usr/sbin/pppd; mv /tmp/firewall-aside /etc/config/firewall 2>/dev/null
call setDeviceMode '{"mode":"ap","lan_proto":"static","lan_ip":"192.168.77.3","lan_mask":"255.255.255.0"}'; good "setDeviceMode ap again"; confirm; apply

mv /etc/config/dhcp /tmp/dhcp-aside; call setDeviceMode '{"mode":"ap","lan_proto":"static","lan_ip":"192.168.77.3","lan_mask":"255.255.255.0"}'; confirm
[ "$(sed -n "s/.*option ipaddr '\\(.*\\)'/\\1/p" /etc/config/network)" = 192.168.77.3 ] && ok "address written even without a DHCP configuration" || ko "not committed: $(cat /etc/config/network)"
mv /tmp/dhcp-aside /etc/config/dhcp
mkdir -p /tmp/sysinfo; echo tenda,i29-guard > /tmp/sysinfo/board_name
ap91() { uci commit dhcp; sh "$SRC/research/kernel-6.12/files/etc/uci-defaults/91-i29-access-point"; uci -q get dhcp.lan.ignore; }
uci delete dhcp.lan.ignore # as in OpenWrt's own file
[ "$(ap91)" = 1 ] && ok "DHCP server off from the first boot of the image" || ko "first boot"
uci set dhcp.lan.ignore=0
[ "$(ap91)" = 0 ] && ok "still on after an upgrade, when /pro/ had switched it on" || ko "an upgrade switches the DHCP server off"
echo tenda,i29 > /tmp/sysinfo/board_name; uci delete dhcp.lan.ignore
[ "$(ap91)" = "" ] && ok "left on in the RAM test image" || ko "RAM image"

echo "=== a VLAN number for the guests while the VLANs are off (A54)"
cp /etc/config/wireless /tmp/wl-before; cp /etc/config/network /tmp/net-before
call configureGuestSsid '{"band":"5g","enabled":true,"ssid":"Invites","key":"guest-key-1","isolate":true,"vlanid":40}'; bad "refused: they would be on the home network" '"reason":"vlan_off"'
cmp -s /etc/config/wireless /tmp/wl-before && cmp -s /etc/config/network /tmp/net-before && [ ! -e /etc/i29_rollback/armed ] && ok "nothing written" || ko "something was written"

echo "=== VLANs: LAN0 trunk (untagged = 1), LAN1 in 20, guests in 30"
cp /etc/config/network /tmp/net-before; cp /etc/config/wireless /tmp/wl-before
call setQvlanConfig '{"enabled":true,"lan0_trunkflag":true,"lan0_vlanid":1,"lan1_trunkflag":false,"lan1_vlanid":20,"vlanlist":"1 20 30","mgr_vlan":1,"pvid":1,"ssid_vlans":{"radio1_1":30}}'; good "setQvlanConfig"
[ "$(uci get network.lan.device) $(uci get wireless.radio1_0.network) $(uci get wireless.radio1_1.network) $(uci get network.qvn_30.device)" = "br-lan.1 lan qvn_30 br-lan.30" ] && ok "lan on VLAN 1, main SSID in lan, guests on VLAN 30" || ko "$(uci show network | grep -E 'qv|lan\.') $(uci show wireless | grep network)"
ap radio1_1 "guest SSID in its VLAN"
if [ -e /sys/class/net/br-lan/bridge/vlan_filtering ]; then
	apply; sleep 2
	V=$(bridge vlan show)
	col() { echo "$V" | awk -v d="$1" '/^[^ \t]/ && NF { cur = $1 } { l = $0; sub(/^[^ \t]+/, "", l); if (cur == d && l ~ /[0-9]/) { gsub(/^[ \t]+|[ \t]+$/, "", l); gsub(/[ \t]+/, " ", l); printf "%s%s", (n++ ? "," : ""), l } }'; }
	[ "$(col lan0)" = "1 PVID Egress Untagged,20,30" ] && ok "lan0: $(col lan0)" || ko "lan0: $(col lan0)"
	[ "$(col lan1)" = "20 PVID Egress Untagged" ] && ok "lan1: $(col lan1)" || ko "lan1: $(col lan1)"
	ip -4 addr show br-lan.1 2>/dev/null | grep -q '192.168.77.3/24' && ok "the i29 answers on its management VLAN" || ko "br-lan.1: $(ip -4 addr)"
else echo "  skipped: no VLAN-aware bridge in this kernel (bridge table NOT checked)"; fi
call configureGuestSsid '{"band":"5g","enabled":true,"ssid":"Invites","key":"guest-key-1","isolate":true,"vlanid":40}'; good "the guests go to VLAN 40, which is not in the list"
[ "$(uci get vlan.global.vlanlist) $(uci get wireless.radio1_1.network) $(uci get network.qvn_40.device) $(uci get network.qvi_40.ports)" = "1 20 30 40 qvn_40 br-lan.40 lan0:t" ] && ok "it joins the list, and LAN0 carries it" || ko "$(uci get vlan.global.vlanlist) $(uci show network | grep qv) $(uci show wireless.radio1_1 | grep -E 'network|vlan')"
echo "=== the Config Guard puts it all back"
call configGuard '{"action":"rollback"}'; good "rollback"; sleep 3
cmp -s /etc/config/network /tmp/net-before && cmp -s /etc/config/wireless /tmp/wl-before && ok "network and Wi-Fi as before" || ko "not restored"
[ "$(uci get vlan.global.enable)" = 0 ] && ok "VLANs off again" || ko "VLAN file not restored"
apply; ip -4 addr show br-lan | grep -q '192.168.77.3/24' && [ ! -e /sys/class/net/br-lan.1 ] && ok "the i29 answers again without VLAN" || ko "after rollback: $(ip -4 addr show br-lan) $(sed -n "/interface .lan./,/^$/p" /etc/config/network) $(ls -la /tmp/.uci) $(tail -5 /tmp/netifd.log)"

echo "=== backups do not cross systems"
call createBackup '{}'; good "createBackup"
B=$(echo "$R" | lua -e 'print(require"luci.jsonc".parse(io.read("*a")).b64)')
call restoreBackup "{\"b64\":\"$B\"}"; good "own backup accepted"; confirm
mv /etc/i29pro_platform /tmp/; call createBackup '{}'; B2=$(echo "$R" | lua -e 'print(require"luci.jsonc".parse(io.read("*a")).b64)'); mv /tmp/i29pro_platform /etc/
call restoreBackup "{\"b64\":\"$B2\"}"; bad "backup of the stock system refused" "other system"

echo "=== a backup with a channel or a country that the i29 does not take yet (B8)"
# bk: restores the backup made of /tmp/bk; w: a setting of its Wi-Fi
bk() { B=$(tar -C /tmp/bk -czf - etc | lua -e 'io.write((require"nixio".bin.b64encode(io.read("*a")):gsub("%s", "")))'); call restoreBackup "{\"b64\":\"$B\"}"; }
w() { uci -c /tmp/bk/etc/config -t /tmp/bk.uci -q "$@"; }
now() { echo "$(uci -q get wireless.$1.channel) $(uci -q get wireless.$1.htmode) $(uci -q get wireless.$1.country)"; }
uci set wireless.radio0.channel=11; uci set wireless.radio1.channel=44; uci set wireless.radio1.htmode=HE80; uci set wireless.radio0.country=FR; uci set wireless.radio1.country=FR; uci commit wireless
cp /etc/config/wireless /tmp/wl-now
fresh() { rm -rf /tmp/bk; mkdir -p /tmp/bk/etc; cp -a /etc/config /etc/i29pro_platform /tmp/bk/etc/; w set wireless.radio1_0.ssid=Restored; w commit wireless; }
back() { confirm; cp /tmp/wl-now /etc/config/wireless; }
fresh; bk; good "nothing to replace"; [ "$(now radio0)/$(now radio1)" = "11 HE20 FR/44 HE80 FR" ] && ok "channels and country of the backup" || ko "$(now radio0)/$(now radio1)"
case $R in *'"from"'*) ko "said replaced: $R" ;; *) ok "and nothing is said to be replaced" ;; esac; back
n=0
for c in "100 HE80" "36 HE160" "52 HE20" "auto HE80" "140 HE20" "149 HE80" "6 HE20"; do
	fresh; w set wireless.radio1.channel="${c% *}"; w set wireless.radio1.htmode="${c#* }"; w commit wireless; bk
	[ "$(now radio1) $(uci get wireless.radio1_0.ssid)" = "44 HE80 FR Restored" ] && case $R in *'"ok":true'*'"from":"'"${c% *}"'"'*) true ;; *) false ;; esac && n=$((n + 1)) || ko "5 GHz, $c: $(now radio1) $R"; back
done
[ $n = 7 ] && ok "7 channels and widths that the radio does not take: the one in use stays, the rest is restored, the page is told"
fresh; w set wireless.radio0.channel=auto; w set wireless.radio0.country=DE; w set wireless.radio1.country=DE; w commit wireless; bk; good "another country, 2.4 GHz on auto"
[ "$(now radio0)/$(now radio1)" = "11 HE20 FR/44 HE80 FR" ] && ok "country and channel in use stay" || ko "$(now radio0)/$(now radio1)"; back
uci set wireless.radio1.channel=100; uci commit wireless; fresh; bk
[ "$(now radio1)" = "36 HE80 FR" ] && ok "a radar channel in use too: 36" || ko "$(now radio1)"; back

echo "=== the way back of a restore (A37)"
state() { for f in /etc/config/i29mqtt /etc/i29pro_metrics.token /etc/crontabs/root /etc/hostapd.psk.t /etc/i29pro_webhook.url /etc/i29acme/key /etc/config/network /etc/config/wireless; do [ -e $f ] && ls -l $f | cut -c1-10 && cat $f || echo "no $f"; done; }
printf 'old\n' > /etc/i29pro_metrics.token; chmod 600 /etc/i29pro_metrics.token; mkdir -p /etc/crontabs; echo '* * * * * old' > /etc/crontabs/root; rm -rf /etc/i29pro_webhook.url /etc/hostapd.psk.t /etc/i29acme
printf "config mqtt 'main'\n\toption host 'old'\n" > /etc/config/i29mqtt; state > /tmp/before
other() { fresh; mkdir -p /tmp/bk/etc/crontabs /tmp/bk/etc/i29acme; echo new > /tmp/bk/etc/i29pro_metrics.token; echo '* * * * * new' > /tmp/bk/etc/crontabs/root; echo key > /tmp/bk/etc/i29acme/key
	echo new > /tmp/bk/etc/hostapd.psk.t; echo https://new.example > /tmp/bk/etc/i29pro_webhook.url; sed -i s/old/new/ /tmp/bk/etc/config/i29mqtt; }
other; bk; good "restored"; state > /tmp/after; [ "$(grep -c new /tmp/after)$(grep -c '^no ' /tmp/after)" = 50 ] && ok "eight files, three of them new" || ko "$(cat /tmp/after)"
call configGuard '{"action":"rollback"}'; good "nobody confirms: back"; sleep 2; state > /tmp/after
cmp -s /tmp/before /tmp/after && ok "every file as before, the new ones gone" || ko "$(tr '\n' '|' < /tmp/after)"
[ ! -e /etc/i29_rollback ] && ok "nothing left behind" || ko "$(find /etc/i29_rollback*)"
other; bk; sh -c '. /dev/stdin; start' < "$SRC/luci-app-i29-pro/etc/init.d/i29-rollback"; state > /tmp/after
cmp -s /tmp/before /tmp/after && ok "the same after a power cut in the 60 s" || ko "power cut: $(tr '\n' '|' < /tmp/after)"
call setPrimarySsid '{"band":"5g","ssid":"first","encryption":"none","disabled":false}'; good "another change waits for its confirmation"
other; bk; good "and a restore on top of it"; call configGuard '{"action":"rollback"}'; sleep 2; state > /tmp/after
cmp -s /tmp/before /tmp/after && ok "back before both" || ko "two changes: $(tr '\n' '|' < /tmp/after)"
call setPrimarySsid '{"band":"5g","ssid":"first","encryption":"none","disabled":false}'; state > /tmp/first; other; mkdir -p /etc/i29_rollback/files; mount -t tmpfs -o size=4k tmpfs /etc/i29_rollback/files; bk; umount /etc/i29_rollback/files
state > /tmp/after; case $R in *'"ok":true'*|*'"entries"'*) false ;; *"/overlay full"*) cmp -s /tmp/first /tmp/after ;; *) false ;; esac && ok "no room for the copy: nothing is restored" || ko "no room: $R"
[ -s /tmp/i29_rollback.exp ] && kill -0 "$(cat /tmp/i29_rollback.pid)" && ok "and the change that waits keeps its way back" || ko "the guard has let go"
call configGuard '{"action":"rollback"}'; sleep 2; state > /tmp/after; cmp -s /tmp/before /tmp/after && ok "which still works" || ko "back: $(tr '\n' '|' < /tmp/after)"
other; bk; confirm; state > /tmp/after; grep -q new /tmp/after && [ ! -e /etc/i29_rollback ] && ok "confirmed: the new files stay" || ko "confirmed: $(cat /tmp/after)"

echo "=== band steering: usteer"
uci -q get usteer.@usteer[0] >/dev/null && ok "usteer comes with the image" || ko "no usteer"
sh "$SRC/research/kernel-6.12/files/etc/uci-defaults/92-i29-steering"
[ "$(uci get usteer.@usteer[0].enabled) $(uci get usteer.@usteer[0].local_mode)" = "0 1" ] && ok "off at first, never on the network" || ko "$(uci show usteer)"
[ "$(uci get usteer.@usteer[0].band_steering_min_snr) $(uci get usteer.@usteer[0].i29_lrssi_5)" = "-60 -85" ] && ok "with the thresholds tried on the i29" || ko "$(uci show usteer)"
printf '#!/bin/sh\necho "usteer $*" >> /tmp/initd.log\n' > /etc/init.d/usteer
cp /etc/config/usteer /tmp/us-before
call setBandSteering '{"enable":true,"en_btm":true,"lrssi_5":-72,"lrssi_2":-64,"rssi_delta":9}'; good "setBandSteering"
u() { uci -q get "usteer.@usteer[0].$1"; }
[ "$(u enabled) $(u local_mode) $(u band_steering_min_snr) $(u roam_trigger_snr) $(u signal_diff_threshold) $(u band_steering_interval) $(u assoc_steering)" = "1 1 -64 -72 9 120000 0" ] && ok "thresholds handed to usteer" || ko "$(uci show usteer)"
case $R in *'"lrssi_5":-72'*) ok "and shown again by /pro/" ;; *) ko "shown: $R" ;; esac
call configGuard '{"action":"rollback"}'; sleep 3
cmp -s /etc/config/usteer /tmp/us-before && grep -q "usteer restart" /tmp/initd.log && ok "the Config Guard puts it back and restarts usteer" || ko "guard: $(tail -3 /tmp/initd.log)"
cp /etc/config/usteer /tmp/us-before; call setBandSteering '{"enable":true,"en_btm":false,"lrssi_5":-72,"lrssi_2":-64,"rssi_delta":9}'
case $R in *'"ok":false'*802.11v*) cmp -s /etc/config/usteer /tmp/us-before ;; *) false ;; esac && ok "without 802.11v: refused, nothing written" || ko "without 802.11v: $R"
call setBandSteering '{"enable":true,"en_btm":true,"lrssi_5":-72,"lrssi_2":-64,"rssi_delta":9}'; good "on again"; confirm
upg() { sh "$SRC/research/kernel-6.12/files/etc/uci-defaults/92-i29-steering"; echo "$(u enabled) $(u band_steering_min_snr) $(u i29_lrssi_5) $(u roam_trigger_snr) $(u band_steering_interval) $(u assoc_steering)"; }
cp /etc/config/usteer /tmp/us-before; upg > /dev/null
cmp -s /etc/config/usteer /tmp/us-before && ok "an upgrade leaves it on, with its thresholds" || ko "after an upgrade: $(uci show usteer)"
uci batch <<U >/dev/null
set usteer.@usteer[0].band_steering_interval=0
set usteer.@usteer[0].roam_trigger_snr=0
set usteer.@usteer[0].assoc_steering=1
commit usteer
U
r=$(upg); [ "$r" = "1 -64 -72 -72 120000 0" ] && ok "on without 802.11v before the upgrade: devices are invited, no longer refused" || ko "refusals after an upgrade: $r"
call setBandSteering '{"enable":false}'; good "off again"; confirm
[ "$(u enabled)" = 0 ] && ok "usteer off" || ko "still on"
uci set usteer.@usteer[0].band_steering_min_snr=-67; uci set usteer.@usteer[0].i29_lrssi_5=-75; r=$(upg)
case $r in "0 -60 -85 "*) ok "the former proposals, never switched on, become the new ones" ;; *) ko "former proposals: $r" ;; esac
uci set usteer.@usteer[0].band_steering_min_snr=-70; uci set usteer.@usteer[0].i29_lrssi_5=-75; r=$(upg)
case $r in "0 -70 -75 "*) ok "a value typed by hand stays" ;; *) ko "typed by hand: $r" ;; esac
call setHttpsRedirect '{"enabled":true}'; good "setHttpsRedirect"; confirm
[ "$(uci get uhttpd.main.redirect_https)" = 1 ] && ok "redirect on" || ko "redirect"

[ "$fail" = 0 ] && echo "settings on OpenWrt 25.12 PASSED" || { echo "settings on OpenWrt 25.12 FAILED"; exit 1; }
