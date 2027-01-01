-- Wi-Fi RPC method implementations extracted from usr/libexec/rpcd/i29pro.
-- Lazy-loaded via O.load_mod("wifi_methods") with an explicit ctx table.
local M = {}

local function write_guest_iso(iso, ctx)
	local O, lines = ctx.O, {}
	for _, sec in ipairs(O.GUESTS) do
		local k, n = O.iso_key(sec), iso.nets[sec]
		if k ~= sec or n.block or n.local_only then
			lines[#lines + 1] = string.format("block_%s=%d\nlocal_%s=%d\n", k, n.block and 1 or 0, k, n.local_only and 1 or 0)
		end
	end
	ctx.writefile_atomic("/" .. O.GUEST_ISO, table.concat(lines) .. "allow_hosts=" .. table.concat(iso.allow_hosts, ",") .. "\n", 600)
end

-- An added network goes away with all that is its own: extra keys and their list, isolation, VLAN interface
function M.removeSsid(sec, ctx)
	local O, exec_out = ctx.O, ctx.exec_out
	if sec:match("_1$") then return { ok = false, error = "The guest network is switched off, not removed" } end
	local u, list = exec_out("uci show wireless"), ctx.psk_file_path(sec)
	ctx.backup_once("wireless")
	ctx.do_config_guard("arm", nil, nil, { O.GUEST_ISO, O.QOS, list:sub(2) })
	local cmds = { "uci -q delete wireless." .. sec }
	for s in u:gmatch("wireless%.(i29psk_" .. sec .. "_%d+)=") do cmds[#cmds + 1] = "uci -q delete wireless." .. s end
	cmds[#cmds + 1] = "uci commit wireless"
	exec_out(table.concat(cmds, " && "))
	if u:find("wireless." .. sec .. ".vlanid=", 1, true) then ctx.owrt_apply_vlans() end
	ctx.fs.remove(list)
	ctx.fs.remove("/tmp/i29_slow.json")
	ctx.fs.remove("/tmp/i29_med.json")
	local iso = ctx.read_guest_iso()
	iso.nets[sec] = { block = false, local_only = false }
	write_guest_iso(iso, ctx)
	ctx.owrt_apply_guest_iso(iso)
	O.load_mod("ext_methods").forget_rates(sec, O.rate_ctx())
	O.wifi_reload()
	return { ok = true, section = sec, removed = true, guard_armed = true }
end

function M.configureGuestSsid(args, ctx)
	local O = ctx.O
	local backup_once = ctx.backup_once
	local do_config_guard = ctx.do_config_guard
	local ensure_ssid_section = ctx.ensure_ssid_section
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local owrt_apply_guest_iso = ctx.owrt_apply_guest_iso
	local owrt_apply_vlans = ctx.owrt_apply_vlans
	local read_guest_iso = ctx.read_guest_iso
	local read_vlan_summary = ctx.read_vlan_summary
	local radio = ({ ["24g"] = "radio0", ["5g"] = "radio1" })[tostring(args.band or "")]
	if not radio then
		return { ok = false, error = "Invalid band (expected '24g' or '5g')" }
	end
	-- 1 is the guest network, the others are those that the owner adds (W31)
	local slot = tonumber(args.slot) or 1
	local sec = radio .. "_" .. slot
	if not O.is_guest(sec) then
		return { ok = false, error = string.format("Invalid network number (1-%d on this band)", O.NETS[radio] - 1) }
	end
	if not O.has_net(sec) then
		if args.remove == true or args.enabled ~= true then return { ok = false, error = "This network does not exist" } end
		if not O.on_trial("networks") then
			return { ok = false, error = "More than two networks on a band: not available yet, it waits for its trial on the i29" }
		end
	end
	if args.remove == true then return M.removeSsid(sec, ctx) end

	local enabled = (args.enabled == true)
	local set_key = ""
	if enabled then
		local ssid = tostring(args.ssid or "")
		local key  = tostring(args.key or "")
		if #ssid < 1 or #ssid > 32 or not ssid:match("^[%w%-%._ ]+$") then
			return { ok = false, error = "Invalid SSID (1-32 chars, alphanumeric/._- space)" }
		end
		-- No key: the network keeps the one it has, as in setPrimarySsid
		local kept = key == "" and #(exec_out("uci -q get wireless." .. sec .. ".key") or ""):gsub("%s+$", "") >= 8
		if not kept then set_key = string.format(" && uci set wireless.%s.key='%s'", sec, key) end
		if not kept and (#key < 8 or #key > 63 or not key:match("^[^'\r\n%z]+$")) then
			return { ok = false, error = "Invalid WPA2 key (8-63 chars, no single quote)" }
		end
	end

	local vlanid = math.floor(tonumber(args.vlanid) or 0)
	if vlanid < 0 or vlanid > 4094 then
		return { ok = false, error = "Invalid VLAN ID (0-4094)" }
	end
	local allow_hosts_clean
	if args.allow_hosts ~= nil then
		allow_hosts_clean = {}
		for tok in tostring(args.allow_hosts):gsub(",", " "):gmatch("%S+") do
			if not O.V.valid_ipv4(tok) then return { ok = false, error = "Invalid allow_hosts IPv4 address" } end
			if #allow_hosts_clean < 4 then allow_hosts_clean[#allow_hosts_clean + 1] = tok end
		end
	end
	local rekey, why
	if args.rekey ~= nil then
		rekey, why = O.rekey_cmd(sec, args.rekey)
		if not rekey then return { ok = false, error = why } end
	end
	-- 6.12 (A54): with the VLANs off, owrt_apply_vlans() puts every network on the home one. Refused, not done without a
	-- word. With them on, a new number joins their list, as in setQvlanConfig: otherwise no socket would carry it
	local vlanlist
	if enabled and vlanid > 0 then
		local v = read_vlan_summary()
		if not v.enabled then
			return { ok = false, reason = "vlan_off", error = "The VLANs are off: this network would be on your home network. " ..
				"Turn them on first in 'Switch VLAN Configuration', or choose VLAN 0" }
		end
		local ids, known = {}, vlanid == v.mgr_vlan
		for id in v.vlanlist:gmatch("%d+") do
			ids[#ids + 1] = tonumber(id)
			known = known or tonumber(id) == vlanid
		end
		if not known then
			if #ids >= 16 then return { ok = false, error = "Maximum 16 VLANs supported in vlanlist" } end
			ids[#ids + 1] = vlanid
			table.sort(ids)
			vlanlist = table.concat(ids, " ")
		end
	end

	backup_once("wireless")
	if vlanlist then backup_once("vlan") end
	do_config_guard("arm", nil, nil, { O.GUEST_ISO })
	ensure_ssid_section(sec)

	if not enabled then
		exec_out(string.format("uci set wireless.%s.disabled='1' && uci commit wireless", sec))
	else
		local isolate = (args.isolate == false) and "0" or "1"
		-- isolate: the clients of this network on this band (hostapd). bridge_isolate: this network's port of the bridge
		-- (netifd), so the guests of one band and those of the other. The cable is not isolated: both keep the Internet.
		local bridge = string.format(" && uci set wireless.%s.bridge_isolate='%s'", sec, isolate)
		local cmd = string.format(
			"uci set wireless.%s.ssid='%s' && uci set wireless.%s.encryption='" .. O.P.enc_to_system("psk2-aes") .. "' && " ..
			"uci set wireless.%s.isolate='%s' && uci set wireless.%s.disabled='0'",
			sec, tostring(args.ssid), sec, sec, isolate, sec
		) .. set_key .. bridge
		if vlanid > 0 then
			cmd = cmd .. string.format(" && uci set wireless.%s.vlanid='%d'", sec, vlanid)
		else
			cmd = cmd .. string.format(" && { uci -q delete wireless.%s.vlanid || true; }", sec)
		end
		if rekey then cmd = cmd .. " && " .. rekey end
		cmd = cmd .. " && uci commit wireless"
		exec_out(cmd)
		if vlanlist then exec_out("uci set vlan.global.vlanlist='" .. vlanlist .. "' && uci commit vlan") end
		owrt_apply_vlans()
		exec_out(
			"dirty=0; i=0; while n=$(uci -q get firewall.@zone[$i].name 2>/dev/null); do " ..
			"if [ \"$n\" = \"guest\" ]; then " ..
			"[ \"$(uci -q get firewall.@zone[$i].input 2>/dev/null)\" != \"REJECT\" ] && { uci set firewall.@zone[$i].input='REJECT'; dirty=1; }; " ..
			"[ \"$(uci -q get firewall.@zone[$i].forward 2>/dev/null)\" != \"REJECT\" ] && { uci set firewall.@zone[$i].forward='REJECT'; dirty=1; }; " ..
			"fi; i=$((i+1)); done; [ \"$dirty\" = \"1\" ] && { uci commit firewall; /etc/init.d/firewall reload >/dev/null 2>&1 || true; }"
		)
	end

	fs.remove("/tmp/i29_slow.json")
	fs.remove("/tmp/i29_med.json")
	local iso = read_guest_iso()
	local mine = iso.nets[sec]
	if not enabled then
		mine.block, mine.local_only = false, false
	else
		if args.block_lan ~= nil then mine.block = (args.block_lan == true) end
		if args.local_only ~= nil then mine.local_only = (args.local_only == true) end
	end
	if allow_hosts_clean ~= nil then
		iso.allow_hosts = allow_hosts_clean
	end
	write_guest_iso(iso, ctx)
	if not owrt_apply_guest_iso(iso) then
		O.wifi_reload()
		return { ok = false, section = sec, enabled = enabled, guard_armed = true, error = "nftables refused the guest isolation rules (kmod-nft-bridge missing?)" }
	end
	O.wifi_reload()
	return { ok = true, section = sec, enabled = enabled, guard_armed = true }
end

function M.scanRf(args, ctx)
	local exec_out = ctx.exec_out
	local wifi_real = ctx.wifi_real
	local band = tostring(args.band or "24g")
	local ifn
	if band == "24g" then
		ifn = "wlan0.1"
	elseif band == "5g" then
		ifn = "wlan2.1"
	else
		return { ok = false, error = "Invalid band (expected '24g' or '5g')" }
	end

	local dev = wifi_real(ifn)
	local raw = exec_out("iw dev " .. dev .. " scan ap-force 2>/dev/null")
	if raw == "" then
		raw = exec_out("iw dev " .. dev .. " scan dump 2>/dev/null")
	end

	local function freq_to_ch(f)
		if not f then return 0 end
		if f == 2484 then return 14 end
		if f >= 2412 and f <= 2472 then return math.floor((f - 2407) / 5) end
		if f >= 5000 then return math.floor((f - 5000) / 5) end
		return 0
	end

	local aps = {}
	local ch_map = {}
	local cur = nil
	for line in raw:gmatch("[^\r\n]+") do
		local bss = line:match("^BSS%s+(%x%x:%x%x:%x%x:%x%x:%x%x:%x%x)")
		if bss then
			if cur then
				aps[#aps + 1] = cur
				if cur.channel > 0 then
					local c = ch_map[cur.channel] or { channel = cur.channel, count = 0, max_signal = -120 }
					c.count = c.count + 1
					if cur.signal and cur.signal > c.max_signal then c.max_signal = cur.signal end
					ch_map[cur.channel] = c
				end
			end
			cur = { bssid = bss:lower(), ssid = "<hidden>", channel = 0, freq = 0, signal = -100 }
		elseif cur then
			local fr = line:match("^%s*freq:%s*(%d+)")
			if fr then
				cur.freq = tonumber(fr) or 0
				cur.channel = freq_to_ch(cur.freq)
			end
			local sg = line:match("^%s*signal:%s*(-?[%d%.]+)")
			if sg then cur.signal = math.floor(tonumber(sg) or -100) end
			local ss = line:match("^%s*SSID:%s*(.*)$")
			if ss then
				ss = ss:gsub("%s+$", "")
				cur.ssid = (ss ~= "") and ss or "<hidden>"
			end
		end
	end
	if cur then
		aps[#aps + 1] = cur
		if cur.channel > 0 then
			local c = ch_map[cur.channel] or { channel = cur.channel, count = 0, max_signal = -120 }
			c.count = c.count + 1
			if cur.signal and cur.signal > c.max_signal then c.max_signal = cur.signal end
			ch_map[cur.channel] = c
		end
	end

	table.sort(aps, function(a, b) return a.signal > b.signal end)
	if #aps > 60 then
		local trim = {}
		for i = 1, 60 do trim[i] = aps[i] end
		aps = trim
	end
	local channels = {}
	for _, v in pairs(ch_map) do channels[#channels + 1] = v end
	table.sort(channels, function(a, b) return a.channel < b.channel end)

	local local_bssids, local_ssids = {}, {}
	for line in exec_out("iw dev 2>/dev/null"):gmatch("[^\r\n]+") do
		local bm = line:match("^%s*addr%s+(%x%x:%x%x:%x%x:%x%x:%x%x:%x%x)")
		if bm then local_bssids[bm:lower()] = true end
	end
	for line in exec_out("uci show wireless 2>/dev/null"):gmatch("[^\r\n]+") do
		local ss = line:match("%.ssid='([^']+)'") or line:match("%.ssid=([^'\r\n]+)")
		if ss and ss ~= "" then local_ssids[ss] = true end
	end
	local evil_twins = {}
	for _, ap in ipairs(aps) do
		if ap.ssid ~= "<hidden>" and local_ssids[ap.ssid] and not local_bssids[ap.bssid] then
			evil_twins[#evil_twins + 1] = ap
		end
	end

	return { ok = true, band = band, ifname = ifn, aps = aps, channels = channels, evil_twins = evil_twins }
end

-- How many devices each band takes, all its networks together. At once and without a cut of the Wi-Fi: the driver looks at it for
-- each new device. i29-net-tune says it again at each start. A network that had the former top as a limit of its own loses it, or
-- it would stay at 64: that one cuts the Wi-Fi, with the usual way back.
function M.setMaxClients(args, ctx)
	local O, fs = ctx.O, ctx.fs
	local n = tonumber(args.max_clients)
	if n ~= O.FEW_STA and n ~= O.MOST_STA then
		return { ok = false, error = string.format("Invalid max_clients (%d or %d)", O.FEW_STA, O.MOST_STA) }
	end
	if not fs.stat(O.MAX_STA_KNOB) then
		return { ok = false, error = "This Wi-Fi driver cannot change it: nothing was changed" }
	end
	if not ctx.writefile_atomic("/etc/i29pro_max_clients", n .. "\n", 644) then
		return { ok = false, error = "Failed to write /etc/i29pro_max_clients" }
	end
	ctx.writefile_direct(O.MAX_STA_KNOB, n .. "\n")
	local took = tonumber(fs.readfile(O.MAX_STA_KNOB) or "")
	if took ~= n then return { ok = false, error = "The Wi-Fi driver refused it (still " .. tostring(took) .. ")" } end
	local cmds = {}
	if n == O.MOST_STA then
		for sec in ctx.exec_out("uci show wireless"):gmatch("wireless%.([%w_]+)%.maxassoc='?" .. O.FEW_STA .. "'?%f[^%d']") do
			cmds[#cmds + 1] = "uci -q delete wireless." .. sec .. ".maxassoc"
		end
	end
	if #cmds > 0 then
		ctx.backup_once("wireless")
		ctx.do_config_guard("arm")
		ctx.exec_out("sh -c " .. ctx.shq(table.concat(cmds, " && ") .. " && uci commit wireless"))
		O.wifi_reload()
	end
	fs.remove("/tmp/i29_slow.json")
	return { ok = true, max_clients = n, guard_armed = (#cmds > 0) or nil }
end

function M.setWifiTuning(args, ctx)
	local O = ctx.O
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local dtim = math.floor(tonumber(args.dtim_period) or 3)
	if dtim < 1 then dtim = 1 elseif dtim > 5 then dtim = 5 end
	local bss = (args.bss_transition == true) and "1" or "0"
	local cmds = {
		string.format("uci set wireless.radio0_0.dtim_period='%d'", dtim),
		string.format("uci set wireless.radio1_0.dtim_period='%d'", dtim),
		string.format("uci set wireless.radio0_0.bss_transition='%s'", bss),
		string.format("uci set wireless.radio1_0.bss_transition='%s'", bss)
	}
	local res = { ok = true, dtim_period = dtim, bss_transition = (bss == "1"), guard_armed = true }
	if args.beacon_int ~= nil then
		local bi = math.floor(tonumber(args.beacon_int) or 100)
		if bi < 40 then bi = 40 elseif bi > 1000 then bi = 1000 end
		cmds[#cmds + 1] = string.format("uci set wireless.radio0.beacon_int='%d'", bi)
		cmds[#cmds + 1] = string.format("uci set wireless.radio1.beacon_int='%d'", bi)
		res.beacon_int = bi
	end
	if args.fragm_threshold ~= nil then
		local ft = math.floor(tonumber(args.fragm_threshold) or 2346)
		if ft < 256 then ft = 256 elseif ft > 2346 then ft = 2346 end
		cmds[#cmds + 1] = string.format("uci set wireless.radio0.fragm_threshold='%d'", ft)
		cmds[#cmds + 1] = string.format("uci set wireless.radio1.fragm_threshold='%d'", ft)
		res.fragm_threshold = ft
	end
	if args.rts_threshold ~= nil then
		local rt = math.floor(tonumber(args.rts_threshold) or 2347)
		if rt < 256 then rt = 256 elseif rt > 2347 then rt = 2347 end
		res.rts_threshold = rt
	end
	if args.short_preamble ~= nil then
		local sp = (args.short_preamble == true) and "1" or "0"
		cmds[#cmds + 1] = string.format("uci set wireless.radio0.short_preamble='%s'", sp)
		cmds[#cmds + 1] = string.format("uci set wireless.radio1.short_preamble='%s'", sp)
		res.short_preamble = (sp == "1")
	end
	if args.max_inactivity ~= nil then
		local mi = math.floor(tonumber(args.max_inactivity) or 900)
		if mi < 60 then mi = 60 elseif mi > 3600 then mi = 3600 end
		cmds[#cmds + 1] = string.format("uci set wireless.radio0_0.max_inactivity='%d'", mi)
		cmds[#cmds + 1] = string.format("uci set wireless.radio1_0.max_inactivity='%d'", mi)
		res.max_inactivity = mi
	end
	if args.wmm ~= nil and O.caps().wmm_switch then
		res.wmm = (args.wmm == true)
		for _, bd in ipairs({ "24g", "5g" }) do
			if not res.wmm and O.P.mode_std(bd, O.radio_mode(bd)) ~= "NOHT" then
				return { ok = false, refused = "wmm", error = "Wi-Fi 4, 5 and 6 need WMM: choose a network mode without them on both bands first" }
			end
		end
	end
	if args.uapsd ~= nil and O.caps().uapsd_switch then
		local ua = (args.uapsd == true) and "1" or "0"
		cmds[#cmds + 1] = string.format("uci set wireless.radio0_0.uapsd='%s'", ua)
		cmds[#cmds + 1] = string.format("uci set wireless.radio1_0.uapsd='%s'", ua)
		res.uapsd = (ua == "1")
	end
	-- Option names of OpenWrt 25.12 (wifi-scripts, wireless.wifi-iface.json). The stock names fragm_threshold
	-- and wmm do nothing there (see O.wmm_cmds), and the preamble belongs to the SSID: take them away and say what is refused.
	-- RTS: never rts_threshold, which goes to hostapd: on the driver before patch 0060 it gave up ("Could not set RTS threshold
	-- for kernel driver") and the band stayed down, whatever the value, 2347 included (seen on the i29, 2026-12-22). "rts" goes
	-- to the driver through iw. 2347 is no threshold; the option is then taken away, and wifi-scripts/i29.uc tells the driver.
	local out = {}
	for _, c in ipairs(cmds) do
		if not c:find("fragm_threshold", 1, true) and not c:find("short_preamble", 1, true) then out[#out + 1] = c end
	end
	if res.short_preamble ~= nil then
		for _, sec in ipairs({ "radio0_0", "radio1_0" }) do
			out[#out + 1] = string.format("uci set wireless.%s.short_preamble='%d'", sec, res.short_preamble and 1 or 0)
		end
	end
	for _, o in ipairs({ "radio0.fragm_threshold", "radio1.fragm_threshold", "radio0.rts_threshold", "radio1.rts_threshold", "radio0.short_preamble", "radio1.short_preamble", "radio0_0.wmm", "radio1_0.wmm" }) do
		out[#out + 1] = "{ uci -q delete wireless." .. o .. " || true; }"
	end
	res.fragm_threshold = nil
	if res.wmm ~= nil then for _, c in ipairs(O.wmm_cmds(res.wmm)) do out[#out + 1] = c end end
	if not O.caps().rts then res.rts_threshold = nil end
	for _, r in ipairs({ "radio0", "radio1" }) do
		if res.rts_threshold == 2347 then
			out[#out + 1] = "{ uci -q delete wireless." .. r .. ".rts || true; }"
		elseif res.rts_threshold then
			out[#out + 1] = string.format("uci set wireless.%s.rts='%d'", r, res.rts_threshold)
		end
	end
	cmds = out
	cmds[#cmds + 1] = "uci commit wireless"
	os.execute("mkdir -p /root/factory_backup && cp -p /etc/config/wireless /root/factory_backup/wireless.pre_tune.bak 2>/dev/null || true")
	do_config_guard("arm")
	exec_out(table.concat(cmds, " && "))
	fs.remove("/tmp/i29_slow.json")
	fs.remove("/tmp/i29_med.json")
	O.wifi_reload()
	return res
end

function M.setPrimarySsid(args, ctx)
	local O = ctx.O
	local SECTION_SLOT = ctx.SECTION_SLOT
	local backup_once = ctx.backup_once
	local do_config_guard = ctx.do_config_guard
	local ensure_ssid_section = ctx.ensure_ssid_section
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local readfile = ctx.readfile
	local wifi_real = ctx.wifi_real
	local band = tostring(args.band or "")
	local sec = (band == "5g") and "radio1_0" or ((band == "24g") and "radio0_0" or nil)
	if not sec then return { ok = false, error = "Invalid band (expected '24g' or '5g')" } end

	local ssid = tostring(args.ssid or ""):gsub("^%s+", ""):gsub("%s+$", "")
	if #ssid < 1 or #ssid > 32 or ssid:match("['\r\n%z`$\\]") then
		return { ok = false, error = "Invalid SSID (1-32 chars, no quotes or control chars)" }
	end

	local enc = tostring(args.encryption or "psk2-aes")
	local ENC_MAP = {
		["psk2-aes"]       = "0",
		["psk3-mixed-aes"] = "1",
		["psk3-aes"]       = "2",
		["none"]           = "0"
	}
	local wval = ENC_MAP[enc]
	-- What this form does not offer, a RADIUS server (setRadiusSsid), stays when the page sends it back as it was
	local stays = not wval and enc ~= "" and enc == O.P.enc_for_ui((exec_out("uci -q get wireless." .. sec .. ".encryption"):gsub("%s+$", "")))
	if not wval and not stays then
		return { ok = false, error = "Unsupported encryption mode" }
	end

	local key = tostring(args.key or "")
	local set_key = false
	if enc ~= "none" and not stays then
		if key ~= "" then
			if #key < 8 or #key > 63 or key:match("['\r\n%z`$\\]") then
				return { ok = false, error = "Invalid passphrase (8-63 chars, no quotes or control chars)" }
			end
			set_key = true
		else
			local cur_k = exec_out("uci -q get wireless." .. sec .. ".key")
			if cur_k:gsub("%s+", "") == "" then
				return { ok = false, error = "Passphrase required when enabling encryption" }
			end
		end
	end

	local top = O.MAX_STA
	local maxa = math.floor(tonumber(args.maxassoc) or top)
	if maxa < 1 then maxa = 1 elseif maxa > top then maxa = top end
	local hid = (args.hidden == true) and "1" or "0"
	local iso = (args.isolate == true) and "1" or "0"
	local dis = (args.disabled == true) and "1" or "0"
	local md = tostring(args.mobility_domain or ""):gsub("^%s+", ""):gsub("%s+$", ""):lower()
	if md ~= "" and not md:match("^[0-9a-f][0-9a-f][0-9a-f][0-9a-f]$") then
		return { ok = false, error = "Invalid mobility_domain (expected 4 hex characters, e.g. 29a0)" }
	end
	if args.ft == true and enc ~= "psk2-aes" then
		return { ok = false, error = "802.11r (ft_psk_generate_local) requires WPA2-PSK (psk2-aes)" }
	end
	local rekey, why
	if args.rekey ~= nil then
		rekey, why = O.rekey_cmd(sec, args.rekey)
		if not rekey then return { ok = false, error = why } end
	end

	backup_once("wireless")
	do_config_guard("arm")
	ensure_ssid_section(sec)
	local cmds = {
		string.format("uci set wireless.%s.ssid='%s'", sec, ssid),
		string.format("uci set wireless.%s.hidden='%s'", sec, hid),
		string.format("uci set wireless.%s.isolate='%s'", sec, iso),
		-- the top is that of the band: no limit of its own, which would stay when the band takes more (setMaxClients)
		string.format(maxa < top and "uci set wireless.%s.maxassoc='%d'" or "{ uci -q delete wireless.%s.maxassoc || true; }", sec, maxa),
		string.format("uci set wireless.%s.disabled='%s'", sec, dis)
	}
	if rekey then cmds[#cmds + 1] = rekey end
	if not stays then
		cmds[#cmds + 1] = string.format("uci set wireless.%s.encryption='%s'", sec, O.P.enc_to_system(enc))
		cmds[#cmds + 1] = string.format("uci set wireless.%s.ieee80211w='%s'", sec, wval)
		-- the way back from WPA-Enterprise (setRadiusSsid)
		for _, o in ipairs({ "ieee8021x", "auth_server", "auth_port", "auth_secret" }) do
			cmds[#cmds + 1] = string.format("{ uci -q delete wireless.%s.%s || true; }", sec, o)
		end
	end
	if set_key then
		cmds[#cmds + 1] = string.format("uci set wireless.%s.key='%s'", sec, key)
	elseif enc == "none" then
		cmds[#cmds + 1] = string.format("uci -q delete wireless.%s.key || true", sec)
	end
	if args.ft == true then
		local use_md = (md ~= "") and md or "29a0"
		local cur_nasid = exec_out("uci -q get wireless." .. sec .. ".nasid"):gsub("%s+", "")
		cmds[#cmds + 1] = string.format("uci set wireless.%s.ieee80211r='1'", sec)
		cmds[#cmds + 1] = string.format("uci set wireless.%s.ft_over_ds='0'", sec)
		cmds[#cmds + 1] = string.format("uci set wireless.%s.ft_psk_generate_local='1'", sec)
		cmds[#cmds + 1] = string.format("uci set wireless.%s.mobility_domain='%s'", sec, use_md)
		-- OpenWrt 25.12 hostapd requires nas_identifier for 802.11r (T220). Keep a custom owner value;
		-- derive ours from BSSID (fallback: eth0 MAC + section) so two i29s never collide.
		if cur_nasid == "" or cur_nasid:match("^i29ft%-") then
			local real = wifi_real(SECTION_SLOT[sec] or sec)
			local mac = (readfile("/sys/class/net/" .. real .. "/address") or ""):gsub("[:%s]+", ""):lower()
			local nasid
			if mac:match("^[0-9a-f]+$") and #mac == 12 then
				nasid = "i29ft-" .. mac
			else
				local emac = (readfile("/sys/class/net/eth0/address") or ""):gsub("[:%s]+", ""):lower()
				if emac:match("^[0-9a-f]+$") and #emac == 12 then
					nasid = "i29ft-" .. emac .. "-" .. sec
				else
					nasid = "i29ft-" .. sec .. "-" .. use_md
				end
			end
			cmds[#cmds + 1] = string.format("uci set wireless.%s.nasid='%s'", sec, nasid)
		end
	elseif args.ft == false then
		for _, o in ipairs({ "ieee80211r", "ft_over_ds", "ft_psk_generate_local", "mobility_domain" }) do
			cmds[#cmds + 1] = string.format("{ uci -q delete wireless.%s.%s || true; }", sec, o)
		end
		-- Only remove nasid if we generated it (preserve owner-configured nasid).
		local cur_nasid = exec_out("uci -q get wireless." .. sec .. ".nasid"):gsub("%s+", "")
		if cur_nasid:match("^i29ft%-") then
			cmds[#cmds + 1] = string.format("{ uci -q delete wireless.%s.nasid || true; }", sec)
		end
	end
	cmds[#cmds + 1] = "uci commit wireless"
	exec_out(table.concat(cmds, " && "))
	fs.remove("/tmp/i29_slow.json")
	fs.remove("/tmp/i29_med.json")
	O.wifi_reload()
	return { ok = true, section = sec, guard_armed = true }
end

function M.manageMultiPsk(args, ctx)
	local O = ctx.O
	local backup_once = ctx.backup_once
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local is_psk_file_supported = ctx.is_psk_file_supported
	local owrt_apply_psk = ctx.owrt_apply_psk
	local psk_file_path = ctx.psk_file_path
	local unquote = ctx.unquote
	local write_psk_file = ctx.write_psk_file
	local sec = tostring(args.section or "")
	if not O.has_net(sec) then
		return { ok = false, error = "Invalid SSID slot" }
	end
	local action = tostring(args.action or "")
	if action ~= "add" and action ~= "delete" and action ~= "clear" then
		return { ok = false, error = "Invalid action (expected 'add', 'delete', or 'clear')" }
	end

	local w = exec_out("uci show wireless")
	local enc = unquote(w:match("wireless%." .. sec .. "%.encryption=([^\n]+)")):gsub("%s+$", "")
	local target = psk_file_path(sec)
	local entries = O.psk_entries(sec, w, true)

	-- Before the list is written: it goes back with the keys if nobody confirms
	local function keep()
		backup_once("wireless")
		do_config_guard("arm", nil, nil, { target:sub(2) })
	end
	local function clear_slot()
		keep()
		fs.remove(target)
		return owrt_apply_psk(sec, {})
	end

	if action == "clear" then
		return clear_slot()
	elseif action == "delete" then
		local idx = math.floor(tonumber(args.id) or 0)
		if idx < 1 or idx > #entries then
			return { ok = false, error = "Invalid Multi-PSK entry id" }
		end
		table.remove(entries, idx)
		if #entries == 0 then
			return clear_slot()
		end
		keep()
		if not write_psk_file(target, entries) then
			return { ok = false, error = "Failed to write " .. target }
		end
		return owrt_apply_psk(sec, entries)
	end

	-- action == "add"
	if not is_psk_file_supported(enc) then
		return { ok = false, error = "Several passphrases need a WPA2-PSK network: they do not work on an open or WPA3 one" }
	end
	if #entries >= 16 then
		return { ok = false, error = "Maximum 16 Multi-PSK keys per SSID reached" }
	end
	local lbl = tostring(args.label or ""):gsub("^%s+", ""):gsub("%s+$", "")
	if lbl == "" then lbl = "Guest" end
	-- Plain spaces only: %s also matched "\n", letting a label inject an extra
	-- "<mac> <psk>" line into the hostapd PSK file (bypassing the 16-key cap).
	if #lbl > 32 or not lbl:match("^[%w%.%_%- ]+$") then
		return { ok = false, error = "Invalid label (1-32 alphanumeric, space, ., -, _ chars)" }
	end
	local mac = tostring(args.mac or ""):gsub("^%s+", ""):gsub("%s+$", ""):lower()
	if mac == "" or mac == "any" then
		mac = "00:00:00:00:00:00"
	elseif not mac:match("^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$") then
		return { ok = false, error = "Invalid MAC address (leave empty for any device)" }
	end
	local key = tostring(args.key or "")
	if #key < 8 or #key > 63 or key:find("[\r\n]") or not key:match("^[\32-\126]+$") then
		return { ok = false, error = "Passphrase must be 8-63 printable ASCII characters" }
	end

	entries[#entries + 1] = { label = lbl, mac = mac, key = key }
	keep()
	if not write_psk_file(target, entries) then
		return { ok = false, error = "Failed to write " .. target }
	end
	fs.remove("/tmp/i29_slow.json")
	return owrt_apply_psk(sec, entries)
end

function M.getRadioAdvanced(ctx)
	local exec_out = ctx.exec_out
	local owrt_wifi = ctx.owrt_wifi
	local sysread = ctx.sysread
	local wifi_real = ctx.wifi_real
	-- 6.12: nl80211 survey and interface counters; the vendor-only fields are left out.
	local function probe_owrt(ifn)
		local dev = wifi_real(ifn)
		local info = exec_out("iw dev " .. dev .. " info 2>/dev/null")
		local ch, freq, width = info:match("channel%s+(%d+)%s+%((%d+)%s+MHz%),%s*width:%s*(%d+)")
		ch, freq = tonumber(ch) or 0, tonumber(freq) or 0
		-- The wave600 driver has no survey: nothing is said rather than a made-up -95 dBm and 0 %
		local noise, load
		for blk in (exec_out("iw dev " .. dev .. " survey dump 2>/dev/null") .. "\nSurvey"):gmatch("(.-)\nSurvey") do
			if blk:find("[in use]", 1, true) then
				noise = tonumber(blk:match("noise:%s*(-?%d+)")) or noise
				local act = tonumber(blk:match("channel active time:%s*(%d+)"))
				local busy = tonumber(blk:match("channel busy time:%s*(%d+)"))
				if act and busy and act > 0 then load = math.floor(busy * 100 / act) end
			end
		end
		local phy = owrt_wifi().phy[dev]
		local pinfo = phy and exec_out("iw phy " .. phy .. " info 2>/dev/null") or ""
		local tx_m, rx_m = pinfo:match("Configured Antennas: TX 0x(%x+) RX 0x(%x+)")
		local function bits(h)
			local n, c = tonumber(h or "0", 16) or 0, 0
			while n > 0 do c = c + n % 2; n = math.floor(n / 2) end
			return c
		end
		local radar = {}
		for line in exec_out("logread 2>/dev/null"):gmatch("[^\r\n]+") do
			if line:find("DFS-RADAR-DETECTED", 1, true) and line:find(dev, 1, true) then
				radar[#radar + 1] = line
				if #radar > 10 then table.remove(radar, 1) end
			end
		end
		local st = "/sys/class/net/" .. dev .. "/statistics/"
		return {
			ifname           = ifn,
			channel          = ch,
			freq             = freq,
			bw_mhz           = tonumber(width) or 0,
			noise_dbm        = noise,
			bss_load_pct     = load,
			tx_ant           = bits(tx_m),
			rx_ant           = bits(rx_m),
			dfs_chan         = (ch >= 52 and ch <= 144),
			dfs_radar_events = radar,
			vap_rx_errors    = tonumber(sysread(st .. "rx_errors") or "") or 0,
			vap_mcast_tx     = tonumber(sysread(st .. "multicast") or "") or 0,
			source           = "nl80211"
		}
	end
	local function probe(ifn)
		return probe_owrt(ifn)
	end
	return {
		ok = true,
		radios = {
			["5g"]  = probe("wlan2.1"),
			["24g"] = probe("wlan0.1")
		}
	}
end

function M.csaSwitchChannel(args, ctx)
	local O = ctx.O
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local hapd_ubus_ok = ctx.hapd_ubus_ok
	local owrt_phy_has_csa = ctx.owrt_phy_has_csa
	local owrt_wifi = ctx.owrt_wifi
	local wifi_real = ctx.wifi_real
	local band = tostring(args.band or "")
	local ch = math.floor(tonumber(args.channel) or 0)
	local ifn, uci_sec, freq
	local allowed5 = {
		[36]=1,[40]=1,[44]=1,[48]=1,[52]=1,[56]=1,[60]=1,[64]=1,
		[100]=1,[104]=1,[108]=1,[112]=1,[116]=1,[120]=1,[124]=1,[128]=1,[132]=1,[136]=1,[140]=1
	}
	if band == "24g" then
		if ch < 1 or ch > 13 then return { ok = false, error = "Invalid 2.4 GHz channel (1-13)" } end
		ifn = "wlan0.1"; uci_sec = "radio0"; freq = 2407 + ch * 5
	elseif band == "5g" then
		if not allowed5[ch] then return { ok = false, error = "Invalid/unsupported 5 GHz channel" } end
		ifn = "wlan2.1"; uci_sec = "radio1"; freq = 5000 + ch * 5
	else
		return { ok = false, error = "Invalid band (expected '24g' or '5g')" }
	end

	local bw
	local info = exec_out("iw dev " .. wifi_real(ifn) .. " info 2>/dev/null")
	bw = tonumber(info:match("width:%s*(%d+)")) or ((band == "5g") and 80 or 20)
	local cf1 = freq
	if band == "24g" then
		bw = 20
	elseif bw >= 80 then
		if ch >= 36 and ch <= 48 then cf1 = 5210; bw = 80
		elseif ch >= 52 and ch <= 64 then cf1 = 5290; bw = 80
		elseif ch >= 100 and ch <= 112 then cf1 = 5530; bw = 80
		elseif ch >= 116 and ch <= 128 then cf1 = 5610; bw = 80
		elseif ch == 132 or ch == 136 then cf1 = 5670; bw = 40
		else cf1 = freq; bw = 20
		end
	elseif bw == 40 then
		if ch == 36 or ch == 40 then cf1 = 5190
		elseif ch == 44 or ch == 48 then cf1 = 5230
		elseif ch == 52 or ch == 56 then cf1 = 5270
		elseif ch == 60 or ch == 64 then cf1 = 5310
		elseif ch == 100 or ch == 104 then cf1 = 5510
		elseif ch == 108 or ch == 112 then cf1 = 5550
		elseif ch == 116 or ch == 120 then cf1 = 5590
		elseif ch == 124 or ch == 128 then cf1 = 5630
		elseif ch == 132 or ch == 136 then cf1 = 5670
		else cf1 = freq; bw = 20
		end
	else
		bw = 20
	end

	-- The 6.12 Wi-Fi driver does not announce channel switching to cfg80211 yet
	-- (research/kernel-6.12/wave600-gen6b/README.md, "Known limits"): refuse rather than
	-- restart the radio, which would drop every client.
	local _, cac = O.radio_plan(band, ch, "VHT" .. bw)
	local code, text = O.radio_refused(tonumber(cac) or 60)
	if code then return { ok = false, refused = code, error = text } end
	local dev = wifi_real(ifn)
	local phy = owrt_wifi().phy[dev]
	if not phy or not owrt_phy_has_csa(phy) then
		return { ok = false, error = "Channel switch without disconnection is not supported by this Wi-Fi driver yet",
			csa_supported = false, freq = freq, bw_mhz = bw, center_freq1 = cf1, persisted = false }
	end
	local ok = hapd_ubus_ok(dev, "switch_chan", {
		freq = freq, bcn_count = 5, center_freq1 = cf1, bandwidth = bw,
		ht = true, vht = (band == "5g"), he = true
	})
	local persisted = false
	if ok and args.persist == true then
		exec_out(string.format("uci set wireless.%s.channel='%d' && uci commit wireless", uci_sec, ch))
		persisted = true
	end
	fs.remove("/tmp/i29_med.json")
	return { ok = ok, output = ok and "OK" or "FAIL", freq = freq, bw_mhz = bw, center_freq1 = cf1, persisted = persisted }
end

return M
