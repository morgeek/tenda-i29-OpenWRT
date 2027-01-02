-- RF survey, auto-channel, traffic summary, mode status, RTS & DHCP lease RPC methods extracted from usr/libexec/rpcd/i29pro.
-- Lazy-loaded via O.load_mod("rf_dhcp_methods") (0 new top-level locals).
local M = {}

function M.getRadioSurvey(ctx)
	local O = ctx.O
	local cache_path = ctx.noise_cache or "/tmp/i29_survey_noise.cache"
	local cache = {}
	local cf = io.open(cache_path, "r")
	if cf then
		for line in cf:lines() do
			local fq, ns = line:match("^(%d+)=(-?%d+)$")
			if fq and ns then
				cache[tonumber(fq)] = tonumber(ns)
			end
		end
		cf:close()
	end
	local r0 = O.parse_iw_survey("phy0-ap0")
	local r1 = O.parse_iw_survey("phy1-ap0")
	local dirty = false
	for _, list in ipairs({ r0, r1 }) do
		for _, row in ipairs(list or {}) do
			if row.freq then
				if type(row.noise_dbm) == "number" and row.noise_dbm < 0 and row.noise_dbm > -128 then
					if cache[row.freq] ~= row.noise_dbm then
						cache[row.freq] = row.noise_dbm
						dirty = true
					end
				elseif row.noise_dbm == nil and cache[row.freq] ~= nil then
					row.noise_dbm = cache[row.freq]
				end
			end
		end
	end
	if dirty then
		local freqs = {}
		for fq in pairs(cache) do freqs[#freqs + 1] = fq end
		table.sort(freqs)
		local tmp = cache_path .. ".tmp"
		local wf = io.open(tmp, "w")
		if wf then
			for _, fq in ipairs(freqs) do
				wf:write(fq, "=", cache[fq], "\n")
			end
			wf:close()
			if not (os and os.rename and os.rename(tmp, cache_path)) then
				local df = io.open(cache_path, "w")
				if df then
					for _, fq in ipairs(freqs) do
						df:write(fq, "=", cache[fq], "\n")
					end
					df:close()
				end
				if os and os.remove then os.remove(tmp) end
			end
		end
	end
	return {
		ok = true,
		radio0 = r0,
		radio1 = r1
	}
end

function M.getAutoChannel()
	local f = io.open("/etc/i29pro_autochannel.conf", "r")
	local raw = f and f:read("*a") or ""
	if f then f:close() end
	local en = (raw:match("enable=([01])") == "1")
	return { ok = true, enabled = en }
end

function M.setAutoChannel(args)
	local en = (args.enabled == true or args.enabled == 1 or args.enabled == "1")
	local f = io.open("/etc/i29pro_autochannel.conf", "r")
	local rest = f and f:read("*a") or ""	-- hours and channels that somebody has written there stay
	if f then f:close() end
	f = io.open("/etc/i29pro_autochannel.conf", "w")
	if not f then return { ok = false, error = "cannot write /etc/i29pro_autochannel.conf" } end
	f:write("enable=" .. (en and "1" or "0") .. "\n" .. (rest:gsub("enable=[^\n]*\n?", "")))
	f:close()
	return { ok = true, enabled = en }
end

function M.getTrafficSummary(ctx)
	local O = ctx.O
	local f = io.open("/proc/net/nf_conntrack", "r")
	if not f then
		return { ok = true, flows = 0, total_bytes = 0, categories = {}, clients = {} }
	end
	local cats, clis = {}, {}
	local flows, total_bytes = 0, 0
	for line in f:lines() do
		local proto = line:match("^%S+%s+%d+%s+(%S+)")
		local src = line:match("src=([%x%.:]+)")
		local dport = tonumber(line:match("dport=(%d+)")) or 0
		local bsum = 0
		for bs in line:gmatch("bytes=(%d+)") do bsum = bsum + (tonumber(bs) or 0) end
		if proto then
			flows = flows + 1
			total_bytes = total_bytes + bsum
			local cat = O.classify_proto(proto, dport)
			local ce = cats[cat] or { name = cat, flows = 0, bytes = 0 }
			ce.flows = ce.flows + 1
			ce.bytes = ce.bytes + bsum
			cats[cat] = ce
			if src and src ~= "" then
				local cl = clis[src] or { ip = src, flows = 0, bytes = 0 }
				cl.flows = cl.flows + 1
				cl.bytes = cl.bytes + bsum
				clis[src] = cl
			end
		end
	end
	f:close()
	local cat_list, cli_list = {}, {}
	for _, v in pairs(cats) do cat_list[#cat_list + 1] = v end
	table.sort(cat_list, function(a, b) return a.bytes > b.bytes end)
	for _, v in pairs(clis) do cli_list[#cli_list + 1] = v end
	table.sort(cli_list, function(a, b) return a.bytes > b.bytes end)
	local top_cli = {}
	for i = 1, math.min(#cli_list, 10) do top_cli[i] = cli_list[i] end
	return { ok = true, flows = flows, total_bytes = total_bytes, categories = cat_list, clients = top_cli }
end

function M.getModeStatus(ctx)
	local fs = ctx.fs
	local O = ctx.O
	local exec_out = ctx.exec_out
	if not fs.access("/usr/sbin/i29-mode") then
		return { ok = true, mode = O.router_on() and "router" or "ap", sta_supported = false, wpa_supplicant = false }
	end
	local out = exec_out("/usr/sbin/i29-mode status 2>/dev/null") or ""
	local mode = out:match("mode=([%w_]+)") or "ap"
	local sta = out:match("sta_supported=(%w+)") == "yes"
	local supp = out:match("wpa_supplicant=(%w+)") == "on"
	local link = mode == "client" and O.load_mod("mode_methods").link(ctx) or nil
	return { ok = true, mode = mode, sta_supported = sta, wpa_supplicant = supp, link = link }
end

function M.getDhcpLeases(ctx)
	local active, static = ctx.O.parse_dhcp_leases()
	return { ok = true, active = active, static = static }
end

function M.manageDhcpLease(args, ctx)
	local O = ctx.O
	if not O.router_on() then
		return { ok = false, error = O.NOT_ON_AP }
	end
	local act = tostring(args.action or "")
	if act == "delete" then
		local sec = tostring(args.section or "")
		if not sec:match("^i29host_[%w_]+$") then
			return { ok = false, error = "Invalid lease section" }
		end
		os.execute("uci -q delete dhcp." .. sec .. " && uci commit dhcp && /etc/init.d/dnsmasq reload >/dev/null 2>&1")
		return { ok = true, deleted = sec }
	elseif act == "add" then
		local mac = tostring(args.mac or ""):lower():gsub("^%s+", ""):gsub("%s+$", "")
		local ip = tostring(args.ip or ""):gsub("^%s+", ""):gsub("%s+$", "")
		local name = tostring(args.name or ""):gsub("[^%w%-_]", "")
		if not mac:match("^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$") then
			return { ok = false, error = "Invalid MAC address" }
		end
		if not O.V.valid_host_ipv4(ip) then
			return { ok = false, error = "Invalid IPv4 address" }
		end
		if #name > 32 then name = name:sub(1, 32) end
		local sec = "i29host_" .. mac:gsub(":", "")
		local f = io.popen("uci -q batch >/dev/null 2>&1", "w")
		if not f then return { ok = false, error = "uci batch failed" } end
		f:write("set dhcp." .. sec .. "=host\n")
		f:write("set dhcp." .. sec .. ".mac='" .. mac .. "'\n")
		f:write("set dhcp." .. sec .. ".ip='" .. ip .. "'\n")
		if name ~= "" then
			f:write("set dhcp." .. sec .. ".name='" .. name .. "'\n")
		else
			f:write("delete dhcp." .. sec .. ".name\n")
		end
		f:write("commit dhcp\n")
		f:close()
		os.execute("/etc/init.d/dnsmasq reload >/dev/null 2>&1")
		return { ok = true, section = sec, mac = mac, ip = ip, name = name }
	end
	return { ok = false, error = "Invalid action (expected 'add' or 'delete')" }
end

return M
