-- Additional Wi-Fi, client access, roaming, steering, and fleet RPC
-- implementations extracted from usr/libexec/rpcd/i29pro.
local M = {}

function M.getRoamingEvents(ctx)
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local resolve_hostnames = ctx.resolve_hostnames
	local wifi_band_label = ctx.wifi_band_label
	local wifi_slot = ctx.wifi_slot
	local arp = {}
	local arp_txt = fs.readfile("/proc/net/arp") or ""
	for line in arp_txt:gmatch("[^\n]+") do
		local ip, _, _, mac = line:match("^(%S+)%s+(%S+)%s+(%S+)%s+(%x%x:%x%x:%x%x:%x%x:%x%x:%x%x)")
		if ip and mac then arp[mac:lower()] = ip end
	end
	local ip_list = {}
	local found_ips = {}
	local raw_ev = {}
	local out = exec_out("logread")
	for line in out:gmatch("[^\r\n]+") do
		if line:find("hostapd:", 1, true) then
			local ev_type, detail = nil, ""
			if line:find("AP-STA-CONNECTED", 1, true) then
				ev_type = "connected"
				local sig = line:match("SignalStrength=(-?%d+)")
				if sig then detail = sig .. " dBm" end
			elseif line:find("AP-STA-DISCONNECTED", 1, true) then
				ev_type = "disconnected"
				local rsn = line:match("reason=(%d+)")
				if rsn then detail = "reason=" .. rsn end
			elseif line:find("disassoc rssi", 1, true) then
				ev_type = "rssi_disassoc"
				local rs = line:match("rssi%((-?%d+)%)")
				if rs then detail = rs .. " dBm" end
			elseif line:find("BSS-TM", 1, true) then
				ev_type = "btm"
			end
			if ev_type then
				local mac = line:match("(%x%x:%x%x:%x%x:%x%x:%x%x:%x%x)")
				local ifn = line:match("(wlan[02]%.%d+)")
				if not ifn then
					local real = line:match("hostapd:%s*([%w%-_%.]+):")
					ifn = real and wifi_slot(real) or nil
				end
				ifn = ifn or "-"
				local ts = line:match("^(%a+%s+%a+%s+%d+%s+%d+:%d+:%d+)") or ""
				if mac then
					local ml = mac:lower()
					local ip = arp[ml] or "-"
					if ip ~= "-" and not found_ips[ip] then
						found_ips[ip] = true
						ip_list[#ip_list + 1] = ip
					end
					raw_ev[#raw_ev + 1] = {
						time   = ts,
						ifname = ifn,
						band   = wifi_band_label(ifn),
						mac    = ml,
						ip     = ip,
						event  = ev_type,
						detail = detail
					}
				end
			end
		end
	end
	local hosts = resolve_hostnames(ip_list)
	local events = {}
	local start_i = math.max(1, #raw_ev - 39)
	for i = #raw_ev, start_i, -1 do
		local e = raw_ev[i]
		e.hostname = (e.ip ~= "-" and hosts[e.ip]) or "-"
		events[#events + 1] = e
	end
	return { events = events }
end

function M.setRadioConfig(args, ctx)
	local O = ctx.O
	local backup_once = ctx.backup_once
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local band = tostring(args.band or "")
	local rname = (band == "5g") and "radio1" or ((band == "24g") and "radio0" or nil)
	if not rname then return { ok = false, error = "Invalid band (expected '24g' or '5g')" } end

	local ch = tostring(args.channel or "auto")
	local VALID_24 = { auto=true, ["1"]=true, ["2"]=true, ["3"]=true, ["4"]=true, ["5"]=true, ["6"]=true, ["7"]=true, ["8"]=true, ["9"]=true, ["10"]=true, ["11"]=true, ["12"]=true, ["13"]=true }
	local VALID_5  = { auto=true, ["36"]=true, ["40"]=true, ["44"]=true, ["48"]=true, ["52"]=true, ["56"]=true, ["60"]=true, ["64"]=true, ["100"]=true, ["104"]=true, ["108"]=true, ["112"]=true, ["116"]=true, ["120"]=true, ["124"]=true, ["128"]=true, ["132"]=true, ["136"]=true, ["140"]=true }
	if (band == "24g" and not VALID_24[ch]) or (band == "5g" and not VALID_5[ch]) then
		return { ok = false, error = "Invalid channel for " .. band }
	end

	local ht = tostring(args.htmode or "")
	local HT_24 = { VHT20=true, VHT40=true, HT20=true, HT40=true, auto=true }
	local HT_5  = { VHT20=true, VHT40=true, VHT80=true, VHT160=true, auto=true }
	if (band == "24g" and not HT_24[ht]) or (band == "5g" and not HT_5[ht]) then
		return { ok = false, error = "Invalid bandwidth (htmode) for " .. band }
	end

	local mn, mx = 1, (band == "5g") and 23 or 20
	local txp = math.floor(tonumber(args.txpower) or mx)
	if txp < mn then txp = mn elseif txp > mx then txp = mx end

	local cty = tostring(args.country or "FR"):upper()
	if not cty:match("^[A-Z][A-Z]$") then
		return { ok = false, error = "Invalid 2-letter country code" }
	end

	local w, why = O.radio_plan(band, ch, ht)
	if not w then return { ok = false, error = why } end
	local cac = why
	local code, text = O.radio_refused(cac, cty)
	if code then return { ok = false, refused = code, error = text } end
	if ht == "auto" then ht = "VHT" .. w end

	-- Without a mode in the request the band keeps its own. The setup assistant asks like that
	local set, mode = O.radio_mode(band), args.mode
	if mode == nil or mode == set then
		mode = set
	elseif not O.P.mode_std(band, mode) then
		return { ok = false, error = "Invalid network mode for " .. band }
	elseif not O.caps().modes then
		return { ok = false, error = "Another network mode has not been tried on the i29 yet" }
	end
	local std, top = O.P.mode_std(band, mode)
	if w > top then
		if args.htmode ~= "auto" and args.mode ~= nil then
			return { ok = false, error = string.format("This network mode allows %d MHz at most", top) }
		end
		ht = "VHT" .. top
	end
	local more = ""
	if mode ~= set then more = " && " .. table.concat(O.radio_mode_cmds(rname, mode, std), " && ") end

	backup_once("wireless")
	-- Nobody can confirm from a band that is silent: the guard waits for the end of the radar check
	do_config_guard("arm", 60 + cac + (cac > 0 and 30 or 0))
	if args.txpower == nil then
		-- power left alone: a channel change must not lower it
		exec_out(string.format(
			"uci set wireless.%s.channel='%s' && uci set wireless.%s.htmode='%s' && uci set wireless.%s.country='%s'%s && uci commit wireless",
			rname, ch, rname, O.P.htmode_to_system(ht, band, mode), rname, cty, more
		))
	else
		exec_out(string.format(
			"uci set wireless.%s.channel='%s' && uci set wireless.%s.htmode='%s' && uci set wireless.%s.txpower='%d' && uci set wireless.%s.country='%s'%s && uci commit wireless",
			rname, ch, rname, O.P.htmode_to_system(ht, band, mode), rname, txp, rname, cty, more
		))
	end
	fs.remove("/tmp/i29_slow.json")
	fs.remove("/tmp/i29_med.json")
	O.wifi_reload()
	return { ok = true, radio = rname, guard_armed = true, radar_check_sec = cac }
end

function M.auditClientsHe(ctx)
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local probe_sta_he = ctx.probe_sta_he
	local resolve_hostnames = ctx.resolve_hostnames
	local wifi_real = ctx.wifi_real
	local clients = {}
	local tot, w6, w5, w4, h160, wpa3, m2, t5, h5 = 0, 0, 0, 0, 0, 0, 0, 0, 0
	local arp_ip = {}
	for line in (fs.readfile("/proc/net/arp") or ""):gmatch("[^\n]+") do
		local ip, _, _, mac = line:match("^(%d+%.%d+%.%d+%.%d+)%s+%S+%s+%S+%s+(%x%x:%x%x:%x%x:%x%x:%x%x:%x%x)")
		if ip and mac then arp_ip[mac:lower()] = ip end
	end
	local hosts_map = resolve_hostnames({})
	for _, ifn in ipairs({ "wlan2.1", "wlan0.1" }) do
		local band = (ifn == "wlan2.1") and "5 GHz" or "2.4 GHz"
		for line in exec_out("iw dev " .. wifi_real(ifn) .. " station dump 2>/dev/null"):gmatch("[^\n]+") do
			local m = line:match("^Station%s+(%x%x:%x%x:%x%x:%x%x:%x%x:%x%x)")
			if m then
				local mac = m:lower()
				local det = probe_sta_he(ifn, mac)
				if det and det.ok then
					tot = tot + 1
					if det.he_supported then w6 = w6 + 1
					elseif det.phy_mode_id == 3 then w5 = w5 + 1
					else w4 = w4 + 1 end
					if det.he_160_capable then h160 = h160 + 1 end
					if det.key_mgmt:match("^WPA3") then wpa3 = wpa3 + 1 end
					if (det.nss or 1) >= 2 then m2 = m2 + 1 end
					if band == "5 GHz" then t5 = t5 + 1; if det.he_160_capable then h5 = h5 + 1 end end
					local ip = arp_ip[mac] or "-"
					clients[#clients + 1] = {
						mac = mac, ifname = ifn, band = band, ip = ip,
						hostname = (ip ~= "-" and hosts_map[ip]) or "-",
						phy_mode = det.phy_mode, nss = det.nss, cbw_mhz = det.cbw_mhz,
						he_160_capable = det.he_160_capable, key_mgmt = det.key_mgmt,
						dl_rate_mbps = det.dl_rate_mbps
					}
				end
			end
		end
	end
	return {
		ok = true,
		summary = {
			total = tot, wifi6 = w6, wifi5 = w5, wifi4 = w4,
			he160 = h160, wpa3 = wpa3, mimo2x2 = m2,
			total_5g = t5, he160_5g = h5,
			recommend_160 = (h5 >= 2 and h5 * 2 >= t5)
		},
		clients = clients
	}
end

function M.manageKnownMacs(args, ctx)
	local O = ctx.O
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local owrt_wifi = ctx.owrt_wifi
	local read_known_macs = ctx.read_known_macs
	local writefile_atomic = ctx.writefile_atomic
	local act = tostring(args.action or "")
	local km_path = "/etc/i29pro_known_macs"
	fs.remove("/tmp/i29_ids_seen.txt")
	fs.remove("/tmp/i29_slow.json")
	if act == "clear" then
		O.remove(km_path)
		return { ok = true, known_macs = {} }
	end
	local cur_list = read_known_macs()
	local seen = {}
	for _, m in ipairs(cur_list) do seen[m] = true end
	if act == "approve_all" then
		-- every running SSID, guest ones included
		local ifs = {}
		for real in pairs(owrt_wifi().ap) do ifs[#ifs + 1] = real end
		table.sort(ifs)
		for _, ifn in ipairs(ifs) do
			for line in exec_out("iw dev " .. ifn .. " station dump"):gmatch("[^\n]+") do
				local m = line:match("^Station%s+(%x%x:%x%x:%x%x:%x%x:%x%x:%x%x)")
				if m and not seen[m:lower()] then
					seen[m:lower()] = true
					cur_list[#cur_list + 1] = m:lower()
				end
			end
		end
	elseif act == "add" or act == "remove" then
		local mac = tostring(args.mac or ""):lower():match("^(%x%x:%x%x:%x%x:%x%x:%x%x:%x%x)$")
		if not mac then return { ok = false, error = "Invalid MAC address" } end
		if act == "add" and not seen[mac] then
			cur_list[#cur_list + 1] = mac
		elseif act == "remove" then
			local next_l = {}
			for _, m in ipairs(cur_list) do
				if m ~= mac then next_l[#next_l + 1] = m end
			end
			cur_list = next_l
		end
	else
		return { ok = false, error = "Invalid action" }
	end
	table.sort(cur_list)
	writefile_atomic(km_path, (#cur_list > 0 and (table.concat(cur_list, "\n") .. "\n") or ""))
	return { ok = true, known_macs = cur_list }
end

function M.setMacFilter(args, ctx)
	local O = ctx.O
	local backup_once = ctx.backup_once
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local sec = tostring(args.section or "")
	if not O.has_net(sec) then return { ok = false, error = "Invalid SSID section" } end

	local mode = tostring(args.mode or "disabled")
	if mode ~= "disabled" and mode ~= "allow" and mode ~= "deny" then
		return { ok = false, error = "Invalid MAC filter mode (expected disabled, allow, or deny)" }
	end

	local raw = tostring(args.macs or "")
	local list, seen = {}, {}
	for tok in raw:gmatch("[^%s,;]+") do
		local m = tok:lower():match("^(%x%x:%x%x:%x%x:%x%x:%x%x:%x%x)$")
		if not m then
			return { ok = false, error = "Invalid MAC address: " .. tok }
		end
		if not seen[m] then
			seen[m] = true
			list[#list + 1] = m
			if #list >= 64 then break end
		end
	end
	if mode == "allow" and #list == 0 then
		return { ok = false, error = "Allowlist mode requires at least 1 MAC address (anti-lockout)" }
	end

	backup_once("wireless")
	do_config_guard("arm")
	exec_out("uci -q delete wireless." .. sec .. ".maclist || true")
	-- 25.12 accepts "allow" or "deny" only: no filter = no option
	if mode == "disabled" then
		exec_out("uci -q delete wireless." .. sec .. ".macfilter || true")
	else
		exec_out(string.format("uci set wireless.%s.macfilter='%s'", sec, mode))
		for _, m in ipairs(list) do
			exec_out(string.format("uci add_list wireless.%s.maclist='%s'", sec, m))
		end
	end
	exec_out("uci commit wireless")
	fs.remove("/tmp/i29_slow.json")
	fs.remove("/tmp/i29_med.json")
	O.wifi_reload()
	return { ok = true, section = sec, mode = mode, count = #list, guard_armed = true }
end

-- Writes the rules (O.P.wifi_schedule) in the crontab, in place of the former ones
local function write_schedule(r, ctx)
	local cron_path, lines, skip = "/etc/crontabs/root", {}, false
	for line in (ctx.fs.readfile(cron_path) or ""):gmatch("[^\r\n]+") do
		if line == "# BEGIN i29-wifi-sched" then
			skip = true
		elseif line == "# END i29-wifi-sched" then
			skip = false
		elseif not skip then
			lines[#lines + 1] = line
		end
	end
	local rules, names = {}, {}
	if r.enabled then rules[1] = { r.target, r } end
	for sec in pairs(r.networks) do names[#names + 1] = sec end
	table.sort(names)
	for _, sec in ipairs(names) do rules[#rules + 1] = { sec, r.networks[sec] } end
	if #rules > 0 then
		lines[#lines + 1] = "# BEGIN i29-wifi-sched"
		for _, rule in ipairs(rules) do
			-- It remembers what it switched off, and catches up after a power cut
			lines[#lines + 1] = string.format("0 %d * * * /usr/sbin/i29-wifi-schedule off %s", rule[2].off_hour or 0, rule[1])
			lines[#lines + 1] = string.format("0 %d * * * /usr/sbin/i29-wifi-schedule on %s", rule[2].on_hour or 7, rule[1])
		end
		lines[#lines + 1] = "# END i29-wifi-sched"
	end
	if not ctx.writefile_atomic(cron_path, table.concat(lines, "\n") .. "\n") then return false end
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin /etc/init.d/cron restart >/dev/null 2>&1")
	return true
end

-- target: "guest" or "all", or a network that gets hours of its own (F6)
function M.setWifiSchedule(args, ctx)
	local O, r = ctx.O, ctx.read_wifi_schedule()
	local target = tostring(args.target or "guest")
	local function hour(v, def) return math.max(0, math.min(23, math.floor(tonumber(v) or def))) end
	local rule = { off_hour = hour(args.off_hour, 0), on_hour = hour(args.on_hour, 7) }
	if target:match("^radio[01]_%d$") then
		if not O.has_net(target) then return { ok = false, error = "This network does not exist" } end
		r.networks[target] = (args.enabled == true) and rule or nil
	else
		r.enabled, r.target = (args.enabled == true), (target == "all") and "all" or "guest"
		r.off_hour, r.on_hour = rule.off_hour, rule.on_hour
	end
	if not write_schedule(r, ctx) then return { ok = false, error = "Failed to write /etc/crontabs/root" } end
	-- Removed or moved during the night: what it had switched off comes back
	os.execute("/usr/sbin/i29-wifi-schedule saved >/dev/null 2>&1 </dev/null")
	ctx.fs.remove("/tmp/i29_slow.json")
	return { ok = true, wifi_schedule = ctx.read_wifi_schedule() }
end

-- A network that is added in the place of a former one does not take its hours
function M.forget_schedule(sec, ctx)
	local r = ctx.O.P.wifi_schedule(ctx.fs.readfile("/etc/crontabs/root") or "")
	if not r.networks[sec] then return end
	r.networks[sec] = nil
	write_schedule(r, ctx)
end

function M.steerStation(args, ctx)
	local hapd_ubus_ok = ctx.hapd_ubus_ok
	local list_active_radios = ctx.list_active_radios
	local wifi_real = ctx.wifi_real
	local src = tostring(args.ifname or "")
	local dst = tostring(args.target_ifname or "")
	local mac = tostring(args.mac or ""):lower()
	if not src:match("^wlan[02]%.[12]$") or not dst:match("^wlan[02]%.[12]$") or src == dst then
		return { ok = false, error = "Invalid source/target Wi-Fi interface" }
	end
	if not mac:match("^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$") then
		return { ok = false, error = "Invalid station MAC" }
	end
	-- 6.12: BSS Transition Management through hostapd's ubus object.
	local tgt
	for _, r in ipairs(list_active_radios()) do
		if r.ifname == dst then tgt = r end
	end
	if not tgt or not tgt.bssid then
		return { ok = false, error = "Target BSS inactive or missing BSSID" }
	end
	local ch = tonumber(tgt.channel) or 0
	local bw = tonumber(tostring(tgt.width or ""):match("(%d+)")) or 20
	if ch == 0 then
		return { ok = false, error = "Target radio channel unavailable" }
	end
	local op_class = 81
	if ch > 14 then
		if bw >= 160 then op_class = 129
		elseif bw >= 80 then op_class = 128
		elseif ch >= 100 then op_class = 121
		elseif ch >= 52 then op_class = 118
		else op_class = 115
		end
	end
	local nr = string.format("%s00000000%02x%02x%02x", tgt.bssid:gsub(":", ""), op_class, ch, 14)
	local ok = hapd_ubus_ok(wifi_real(src), "bss_transition_request", {
		addr = mac, disassociation_imminent = (args.disassoc_imminent ~= false),
		disassociation_timer = 100, validity_period = 100, neighbors = { nr }, abridged = true
	})
	return { ok = ok, output = ok and "OK" or "FAIL", target_bssid = tgt.bssid, target_channel = ch }
end

function M.managePausedMacs(args, ctx)
	local apply_pause = ctx.apply_pause
	local fs = ctx.fs
	local read_paused_macs = ctx.read_paused_macs
	local writefile_atomic = ctx.writefile_atomic
	local act = tostring(args.action or "")
	local mac = tostring(args.mac or ""):lower()
	local path = "/etc/i29pro_paused_macs"
	local list = read_paused_macs()
	if act == "pause" then
		if not mac:match("^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$") then
			return { ok = false, error = "Invalid MAC address" }
		end
		local seen = false
		for _, m in ipairs(list) do if m == mac then seen = true break end end
		if not seen and #list < 64 then list[#list + 1] = mac end
	elseif act == "resume" then
		if not mac:match("^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$") then
			return { ok = false, error = "Invalid MAC address" }
		end
		local out = {}
		for _, m in ipairs(list) do if m ~= mac then out[#out + 1] = m end end
		list = out
	elseif act == "clear" then
		list = {}
	else
		return { ok = false, error = "Invalid action (expected pause/resume/clear)" }
	end
	writefile_atomic(path, #list > 0 and (table.concat(list, "\n") .. "\n") or "", 600)
	local applied = apply_pause(list)
	fs.remove("/tmp/i29_slow.json")
	if applied == false then
		return { ok = false, error = "nftables refused the pause rules (kmod-nft-bridge missing?)", paused_macs = list }
	end
	return { ok = true, paused_macs = list }
end

-- The pairing code: what another i29 needs to read the state of this one, in one line that the owner copies from page to page.
-- "i29-1-", then in Base64 for addresses: address, port, fingerprint of the HTTPS key, token, name, and a sum against a slip of the
-- copy. It opens the state (/cgi-bin/status.json and metrics), nothing that changes a setting.
local B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
local function b64url(s)
	local out, acc, n = {}, 0, 0
	for i = 1, #s do
		acc, n = acc * 256 + s:byte(i), n + 8
		while n >= 6 do
			n = n - 6
			local v = math.floor(acc / 2 ^ n)
			acc = acc - v * 2 ^ n
			out[#out + 1] = B64:sub(v + 1, v + 1)
		end
	end
	if n > 0 then local v = acc * 2 ^ (6 - n); out[#out + 1] = B64:sub(v + 1, v + 1) end
	return table.concat(out)
end
local function b64url_read(s)
	local out, acc, n = {}, 0, 0
	for i = 1, #s do
		local v = B64:find(s:sub(i, i), 1, true)
		if not v then return nil end
		acc, n = acc * 64 + v - 1, n + 6
		if n >= 8 then
			n = n - 8
			local b = math.floor(acc / 2 ^ n)
			acc = acc - b * 2 ^ n
			out[#out + 1] = string.char(b)
		end
	end
	return n < 6 and acc == 0 and table.concat(out) or nil
end
local function sum_of(s)
	local a, b = 1, 0
	for i = 1, #s do a = (a + s:byte(i)) % 65521; b = (b + a) % 65521 end
	return string.format("%04x%04x", b, a)
end

function M.fleet_code(p)
	local body = table.concat({ p.host, p.port, p.pin, p.token, p.name }, "\n")
	return "i29-1-" .. b64url(body .. "\n" .. sum_of(body))
end

-- The fields of a code, or nil. They are judged like those typed by hand, in manageFleetPeers
function M.fleet_code_read(code)
	code = tostring(code or ""):gsub("%s+", "")
	local data = #code < 600 and code:match("^i29%-1%-([%w_%-]+)$")
	data = data and b64url_read(data)
	local body, sum = (data or ""):match("^(.*)\n(%x+)$")
	if not body or sum_of(body) ~= sum then return nil end
	local host, port, pin, token, name = body:match("^([^\n]+)\n(%d+)\n([^\n]+)\n([^\n]+)\n([^\n]*)$")
	if not host then return nil end
	return { host = host, port = tonumber(port), pin = pin, token = token, name = name }
end

-- The code of this i29
local function own_code(ctx)
	local fs = ctx.fs
	local ok_j, lan = pcall(ctx.json.parse, ctx.exec_out("ubus call network.interface.lan status"))
	local v4 = ok_j and type(lan) == "table" and type(lan["ipv4-address"]) == "table" and lan["ipv4-address"][1]
	local host = type(v4) == "table" and tostring(v4.address or "") or ""
	if not ctx.valid_peer_host(host) then return { ok = false, error = "This i29 has no private IPv4 address" } end
	local port = tonumber(ctx.exec_out("uci -q get uhttpd.main.listen_https"):match("%]?:(%d+)")) or 443
	local cert = ctx.read_tls_cert_info()
	if not ctx.valid_spki_pin(cert.spki_sha256) then return { ok = false, error = "The HTTPS certificate of this i29 cannot be read" } end
	local path = "/etc/i29pro_metrics.token"
	local token = (fs.readfile(path) or ""):gsub("%s+", "")
	if token == "" then -- as i29-rollback does at the start
		token = ctx.exec_out("dd if=/dev/urandom bs=32 count=1 2>/dev/null | md5sum"):match("^(%x+)") or ""
		if #token ~= 32 or not ctx.writefile_atomic(path, token .. "\n", 600) then return { ok = false, error = "The access token could not be made" } end
		fs.remove("/tmp/i29_slow.json")
	end
	if not ctx.valid_peer_token(token) then return { ok = false, error = "The access token of this i29 cannot be used: choose another one" } end
	local name = (ctx.readfile("/proc/sys/kernel/hostname") or ""):gsub("[^%w%-%._ ]", ""):sub(1, 32)
	return { ok = true, host = host, code = M.fleet_code({ host = host, port = port, pin = cert.spki_sha256, token = token, name = name }) }
end

function M.manageFleetPeers(args, ctx)
	local O = ctx.O
	local fs = ctx.fs
	local json = ctx.json
	local valid_peer_host = ctx.valid_peer_host
	local valid_peer_token = ctx.valid_peer_token
	local valid_spki_pin = ctx.valid_spki_pin
	local writefile_atomic = ctx.writefile_atomic
	local act = tostring(args.action or "")
	local path = "/etc/i29pro_fleet.json"
	if act == "code" then return own_code(ctx) end
	if act == "add_code" then
		local p = M.fleet_code_read(args.code)
		if not p then return { ok = false, error = "This is not a whole pairing code: copy it again" } end
		-- A name of one's own, and another address when the i29 has moved since
		local name, host = tostring(args.name or ""), tostring(args.host or "")
		args = { name = name ~= "" and name or p.name, host = host ~= "" and host or p.host, port = p.port, pin = p.pin, token = p.token }
		act = "add"
	end
	local raw = fs.readfile(path) or "[]"
	local ok_p, peers = pcall(json.parse, raw)
	if not ok_p or type(peers) ~= "table" then peers = {} end
	if act == "add" then
		local host = tostring(args.host or ""):gsub("%s+", "")
		local port = math.floor(tonumber(args.port) or 443)
		local name = tostring(args.name or host):gsub("[\"'\r\n<>]", "")
		local tok = tostring(args.token or "")
		local pin = tostring(args.pin or ""):match("^%s*(.-)%s*$") or ""
		if not valid_peer_host(host) then return { ok = false, error = "Peer host must be a canonical RFC1918 LAN IP" } end
		if port < 1 or port > 65535 then return { ok = false, error = "Invalid port (1-65535)" } end
		if #name < 1 or #name > 32 then name = host end
		if not valid_peer_token(tok) then return { ok = false, error = "Invalid Bearer token (8-128 printable ASCII chars, no quotes or spaces)" } end
		if not valid_spki_pin(pin) then return { ok = false, error = "Invalid SPKI pin (sha256// followed by a Base64 SHA-256 digest)" } end
		if #peers >= 6 then return { ok = false, error = "Maximum 6 fleet peers allowed" } end
		local pid = host .. ":" .. tostring(port)
		local out = {}
		for _, p in ipairs(peers) do if p.id ~= pid then out[#out + 1] = p end end
		out[#out + 1] = { id = pid, name = name, host = host, port = port, token = tok, pin = pin }
		peers = out
		writefile_atomic(path, json.stringify(peers) or "[]", 600)
	elseif act == "set_pin" then
		local id = tostring(args.id or "")
		local pin = tostring(args.pin or ""):match("^%s*(.-)%s*$") or ""
		if not valid_spki_pin(pin) then return { ok = false, error = "Invalid SPKI pin (sha256// followed by a Base64 SHA-256 digest)" } end
		local found = false
		for _, p in ipairs(peers) do
			if p.id == id then p.pin = pin; found = true; break end
		end
		if not found then return { ok = false, error = "Fleet peer not found" } end
		writefile_atomic(path, json.stringify(peers) or "[]", 600)
	elseif act == "delete" then
		local id = tostring(args.id or "")
		local out = {}
		for _, p in ipairs(peers) do if p.id ~= id then out[#out + 1] = p end end
		peers = out
		writefile_atomic(path, json.stringify(peers) or "[]", 600)
	elseif act == "clear" then
		peers = {}
		O.remove(path)
	elseif act ~= "list" then
		return { ok = false, error = "Invalid action (add/set_pin/delete/clear/list)" }
	end
	local safe = {}
	for _, p in ipairs(peers) do
		safe[#safe + 1] = { id = p.id, name = p.name, host = p.host, port = p.port,
			has_token = (p.token ~= nil and p.token ~= ""), has_pin = valid_spki_pin(p.pin) }
	end
	return { ok = true, peers = safe }
end

function M.pollFleetPeers(ctx)
	local fs = ctx.fs
	local json = ctx.json
	local peer_status = ctx.peer_status
	local valid_peer_host = ctx.valid_peer_host
	local raw = fs.readfile("/etc/i29pro_fleet.json") or "[]"
	local ok_p, peers = pcall(json.parse, raw)
	if not ok_p or type(peers) ~= "table" then peers = {} end
	local results = {}
	for _, p in ipairs(peers) do
		local port = type(p) == "table" and tonumber(p.port) or nil
		if type(p) == "table" and valid_peer_host(p.host) and port and port == math.floor(port) and port >= 1 and port <= 65535 then
			local st, err = peer_status(p)
			if st then
				local ch5, ch24 = "-", "-"
				for _, r in ipairs(st.radios or {}) do
					if r.band == "5 GHz" then ch5 = tostring(r.channel or "-")
					elseif r.band == "2.4 GHz" then ch24 = tostring(r.channel or "-") end
				end
				results[#results + 1] = {
					id = p.id, name = p.name, host = p.host, port = p.port, online = true,
					temp_c = st.thermal and st.thermal.temp_c or nil,
					cpu_pct = st.system and st.system.cpu_pct or nil,
					clients = #(st.stations or {}),
					ch5 = ch5, ch24 = ch24
				}
			else
				results[#results + 1] = { id = p.id, name = p.name, host = p.host, port = p.port,
					online = false, error = err }
			end
		end
	end
	return { ok = true, peers = results }
end

return M
