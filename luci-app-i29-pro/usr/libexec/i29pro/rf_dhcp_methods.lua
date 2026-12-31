-- RF survey, auto-channel, traffic summary, mode status, RTS & DHCP lease RPC methods extracted from usr/libexec/rpcd/i29pro.
-- Lazy-loaded via O.load_mod("rf_dhcp_methods") (0 new top-level locals).
local M = {}

function M.getRadioSurvey(ctx)
	local O = ctx.O
	return {
		ok = true,
		radio0 = O.parse_iw_survey("phy0-ap0"),
		radio1 = O.parse_iw_survey("phy1-ap0")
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
	local f = io.open("/etc/i29pro_autochannel.conf", "w")
	if not f then return { ok = false, error = "cannot write /etc/i29pro_autochannel.conf" } end
	f:write("enable=" .. (en and "1" or "0") .. "\n" ..
		"start_hour=2\nend_hour=5\nmin_gain_pct=15\nmax_clients=0\n" ..
		"chans_2g=\"1 6 11\"\nchans_5g=\"36 40 44 48\"\n")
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
		return { ok = true, mode = O.router_enabled() and "router" or "ap", sta_supported = false, wpa_supplicant = false }
	end
	local out = exec_out("/usr/sbin/i29-mode status 2>/dev/null") or ""
	local mode = out:match("mode=([%w_]+)") or "ap"
	local sta = out:match("sta_supported=(%w+)") == "yes"
	local supp = out:match("wpa_supplicant=(%w+)") == "on"
	return { ok = true, mode = mode, sta_supported = sta, wpa_supplicant = supp }
end

-- Closed (caps.rts): the driver has the command since patch 0060, but gives the value only to the networks on the air at
-- that moment. It would be lost at the next Wi-Fi reload, while /pro/ shows it as set.
function M.setRtsThreshold(args, ctx)
	if not ctx.O.caps().rts then
		return { ok = false, refused = "rts", error = "The Wi-Fi driver of the i29 does not keep an RTS threshold" }
	end
	local r = tostring(args.radio or "")
	if r ~= "radio0" and r ~= "radio1" then
		return { ok = false, error = "Invalid radio (expected radio0 or radio1)" }
	end
	local val = tostring(args.rts or ""):lower():gsub("%s+", "")
	local is_off = (val == "off" or val == "0" or val == "")
	local num = tonumber(val)
	if not is_off and (not num or num < 1 or num > 2347 or num ~= math.floor(num)) then
		return { ok = false, error = "Invalid RTS threshold (expected 'off' or 1-2347)" }
	end
	if is_off then
		os.execute("uci -q delete wireless." .. r .. ".rts; uci commit wireless")
	else
		os.execute(string.format("uci set wireless.%s.rts='%d'; uci commit wireless", r, num))
	end
	local phy = (r == "radio1") and "phy1" or "phy0"
	local arg_val = is_off and "off" or tostring(num)
	local rc = os.execute("iw phy " .. phy .. " set rts " .. arg_val .. " >/dev/null 2>&1")
	return { ok = true, radio = r, rts = is_off and "off" or num, applied_live = (rc == 0 or rc == true) }
end

function M.getDhcpLeases(ctx)
	local active, static = ctx.O.parse_dhcp_leases()
	return { ok = true, active = active, static = static }
end

function M.manageDhcpLease(args, ctx)
	local O = ctx.O
	if not O.router_enabled() then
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
