-- Network, VLAN, firewall, and AP/Router mode RPC implementations extracted
-- from usr/libexec/rpcd/i29pro. Lazy-loaded via O.load_mod("network_methods").
local M = {}

function M.getFirewallOverview(ctx)
	local exec_out = ctx.exec_out
	local unquote = ctx.unquote
	local uci_fw = exec_out("uci show firewall")
	local defaults = {}
	local secs = {}
	for line in uci_fw:gmatch("[^\n]+") do
		local sname, stype = line:match("^firewall%.([^.=]+)=([%w_]+)$")
		if sname then
			secs[sname] = { _type = stype, _name = sname }
		else
			local s2, opt, val = line:match("^firewall%.([^.=]+)%.([%w_]+)=([^\n]+)$")
			if s2 and secs[s2] then
				secs[s2][opt] = unquote(val)
			end
		end
	end
	local zones, forwardings, rules = {}, {}, {}
	for _, s in pairs(secs) do
		if s._type == "defaults" then
			defaults = { input = s.input, output = s.output, forward = s.forward, syn_flood = (s.syn_flood == "1") }
		elseif s._type == "zone" then
			zones[#zones + 1] = { name = s.name or s._name, network = s.network or "-", input = s.input or "-", output = s.output or "-", forward = s.forward or "-", masq = (s.masq == "1") }
		elseif s._type == "forwarding" then
			forwardings[#forwardings + 1] = { src = s.src or "-", dest = s.dest or "-" }
		elseif s._type == "rule" then
			rules[#rules + 1] = { name = s.name or s._name, src = s.src or "*", proto = s.proto or "all", dest_port = s.dest_port or "*", target = s.target or "-" }
		end
	end
	table.sort(zones, function(a, b) return a.name < b.name end)
	table.sort(rules, function(a, b) return a.name < b.name end)
	return {
		defaults      = defaults,
		zones         = zones,
		forwardings   = forwardings,
		rules         = rules,
		ratelimit_raw = exec_out("nft list chain inet fw4 i29_ratelimit"):gsub("%s+$", ""),
		synflood_raw  = exec_out("nft list chain inet fw4 syn_flood"):gsub("%s+$", ""),
		backend       = "nftables"
	}
end

function M.setLanConfig(args, ctx)
	local O = ctx.O
	local backup_once = ctx.backup_once
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	local owrt_no_dhcp_server = ctx.owrt_no_dhcp_server
	local proto = tostring(args.proto or "static")
	if proto ~= "static" and proto ~= "dhcp" then
		return { ok = false, error = "Invalid LAN proto (expected 'static' or 'dhcp')" }
	end

	local ip   = tostring(args.ipaddr or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local mask = tostring(args.netmask or "255.255.255.0"):gsub("^%s+", ""):gsub("%s+$", "")
	local gw   = tostring(args.gateway or ""):gsub("^%s+", ""):gsub("%s+$", "")

	if proto == "static" then
		if not O.V.valid_host_ipv4(ip) then
			return { ok = false, error = "Invalid static LAN IPv4 address" }
		end
		if not O.V.lan_mask_ok(mask) then
			return { ok = false, error = "Invalid LAN netmask" }
		end
		if gw ~= "" and not O.V.valid_ipv4(gw) then
			return { ok = false, error = "Invalid gateway IPv4 address" }
		end
	end

	local dns_list = {}
	for tok in tostring(args.dns or ""):gmatch("%S+") do
		if not O.V.valid_ipv4(tok) then
			return { ok = false, error = "Invalid DNS IPv4 address: " .. tok }
		end
		dns_list[#dns_list + 1] = tok
		if #dns_list >= 3 then break end
	end

	backup_once("network")
	do_config_guard("arm")

	if proto == "dhcp" then
		exec_out("uci set network.lan.proto='dhcp' && uci -q delete network.lan.ipaddr || true; uci -q delete network.lan.netmask || true; uci -q delete network.lan.gateway || true")
	else
		exec_out("uci -q delete network.lan.ipaddr || true")
		exec_out(string.format("uci set network.lan.proto='static' && uci set network.lan.ipaddr='%s' && uci set network.lan.netmask='%s'", ip, mask))
		if gw ~= "" then
			exec_out(string.format("uci set network.lan.gateway='%s'", gw))
		else
			exec_out("uci -q delete network.lan.gateway || true")
		end
	end
	if #dns_list > 0 then
		exec_out(string.format("uci set network.lan.dns='%s'", table.concat(dns_list, " ")))
	else
		exec_out("uci -q delete network.lan.dns || true")
	end
	exec_out("uci commit network")
	owrt_no_dhcp_server()
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin sh -c '(sleep 1; /etc/init.d/network reload) >/dev/null 2>&1 </dev/null &' ")
	return { ok = true, proto = proto, ipaddr = ip, guard_armed = true }
end

function M.setIpv6Config(args, ctx)
	local O = ctx.O
	local backup_once = ctx.backup_once
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	local owrt_bridge_section = ctx.owrt_bridge_section
	local mode = tostring(args.mode or "slaac")
	if mode ~= "slaac" and mode ~= "static" and mode ~= "disabled" then
		return { ok = false, error = "Invalid IPv6 mode (expected 'slaac', 'static', or 'disabled')" }
	end

	local addr = tostring(args.ip6addr or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local gw   = tostring(args.ip6gw or ""):gsub("^%s+", ""):gsub("%s+$", "")

	if mode == "static" then
		if not O.V.valid_ipv6_cidr(addr) then
			return { ok = false, error = "Invalid IPv6 CIDR (expected e.g. fd00::7/64)" }
		end
		if gw ~= "" and not O.V.valid_ipv6(gw) then
			return { ok = false, error = "Invalid IPv6 gateway address" }
		end
	end

	backup_once("network")
	do_config_guard("arm")

	-- 25.12: IPv6 of the access point is an interface of its own, lan6, on top of lan
	local br = owrt_bridge_section()
	exec_out("uci -q delete network.lan6 || true")
	if br then exec_out(string.format("uci set %s.ipv6='%d'", br, mode == "disabled" and 0 or 1)) end
	if mode == "slaac" then
		exec_out("uci set network.lan6=interface && uci set network.lan6.proto='dhcpv6' && uci set network.lan6.device='@lan' && uci set network.lan6.reqprefix='no'")
	elseif mode == "static" then
		exec_out(string.format("uci set network.lan6=interface && uci set network.lan6.proto='static' && uci set network.lan6.device='@lan' && uci add_list network.lan6.ip6addr='%s'", addr))
		if gw ~= "" then exec_out(string.format("uci set network.lan6.ip6gw='%s'", gw)) end
	end
	exec_out("uci commit network")
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin sh -c '(sleep 1; /etc/init.d/network reload) >/dev/null 2>&1 </dev/null &' ")
	return { ok = true, mode = mode, guard_armed = true }
end

function M.setDeviceMode(args, ctx)
	local O = ctx.O
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local owrt_bridge_section = ctx.owrt_bridge_section
	local owrt_no_dhcp_server = ctx.owrt_no_dhcp_server
	local function parse_dns_list(raw)
		local out = {}
		for tok in tostring(raw or ""):gmatch("%S+") do
			if not O.V.valid_ipv4(tok) then return nil, "Invalid DNS IPv4 address: " .. tok end
			out[#out + 1] = tok
			if #out >= 3 then break end
		end
		return out
	end

	local mode = tostring(args.mode or "")
	if mode ~= "ap" and mode ~= "router" then
		return { ok = false, error = "Invalid device mode (expected 'ap' or 'router')" }
	end
	if mode == "router" and not O.router_enabled() then
		return { ok = false, error = "Router mode is not available on this system: the i29 stays an access point (create /etc/i29pro_router_mode.enabled with '1' to opt in)" }
	end
	-- Router mode serves DHCP/DNS with dnsmasq, optional since 2026-12-16 (packages/optional/).
	if mode == "router" and not (fs.access("/usr/sbin/dnsmasq") and true or false) then
		return { ok = false, error = "Router mode needs dnsmasq, which is not installed (optional package: deploy with --with-optional)" }
	end

	local lan_proto = tostring(args.lan_proto or "static")
	local lan_ip    = tostring(args.lan_ip or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local lan_mask  = tostring(args.lan_mask or "255.255.255.0"):gsub("^%s+", ""):gsub("%s+$", "")
	local lan_gw    = tostring(args.lan_gw or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local lan_dns_list, lerr = parse_dns_list(args.lan_dns)
	if not lan_dns_list then return { ok = false, error = lerr } end

	local wan_proto = tostring(args.wan_proto or "dhcp")
	local wan_ip    = tostring(args.wan_ip or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local wan_mask  = tostring(args.wan_mask or "255.255.255.0"):gsub("^%s+", ""):gsub("%s+$", "")
	local wan_gw    = tostring(args.wan_gw or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local wan_dns_list, werr = parse_dns_list(args.wan_dns)
	if not wan_dns_list then return { ok = false, error = werr } end

	local wan_vlan  = math.floor(tonumber(args.wan_vlan) or 0)
	local lan_vlan  = math.floor(tonumber(args.lan_vlan) or 0)
	local d_start   = math.max(2, math.min(240, math.floor(tonumber(args.dhcp_start) or 100)))
	local d_limit   = math.max(10, math.min(240, math.floor(tonumber(args.dhcp_limit) or 150)))

	if mode == "ap" then
		if lan_proto ~= "static" and lan_proto ~= "dhcp" then
			return { ok = false, error = "Invalid LAN proto (expected 'static' or 'dhcp')" }
		end
		if lan_proto == "static" then
			if not O.V.valid_host_ipv4(lan_ip) then return { ok = false, error = "Invalid static LAN IPv4 address" } end
			if not O.V.lan_mask_ok(lan_mask) then return { ok = false, error = "Invalid LAN netmask" } end
			if lan_gw ~= "" and not O.V.valid_ipv4(lan_gw) then return { ok = false, error = "Invalid LAN gateway IPv4" } end
		end
	else
		if lan_ip == "" then lan_ip = "192.168.10.1" end
		if not O.V.valid_host_ipv4(lan_ip) then return { ok = false, error = "Invalid Router LAN IPv4 address" } end
		if not O.V.lan_mask_ok(lan_mask) then return { ok = false, error = "Invalid Router LAN netmask" } end
		if wan_proto ~= "dhcp" and wan_proto ~= "static" and wan_proto ~= "pppoe" then
			return { ok = false, error = "Invalid WAN proto (supported: 'dhcp', 'static', or 'pppoe')" }
		end
		if wan_proto == "pppoe" then
			local pu = tostring(args.pppoe_user or ""):gsub("^%s+", ""):gsub("%s+$", "")
			local pp = tostring(args.pppoe_pass or "")
			if pu == "" or #pu > 128 or pu:find("[%c]") then return { ok = false, error = "Invalid PPPoE username" } end
			if #pp > 128 or pp:find("[%c]") then return { ok = false, error = "Invalid PPPoE password" } end
		end
		if wan_proto == "static" then
			if not O.V.valid_host_ipv4(wan_ip) then return { ok = false, error = "Invalid static WAN IPv4 address" } end
			if (O.V.mask_len(wan_mask) or 0) < 1 then return { ok = false, error = "Invalid WAN netmask" } end
			if wan_gw ~= "" and not O.V.valid_ipv4(wan_gw) then return { ok = false, error = "Invalid WAN gateway IPv4" } end
		end
		if wan_vlan ~= 0 and (wan_vlan < 2 or wan_vlan > 4094) then
			return { ok = false, error = "Invalid WAN VLAN ID (expected 0 or 2-4094)" }
		end
		if lan_vlan ~= 0 and (lan_vlan < 2 or lan_vlan > 4094) then
			return { ok = false, error = "Invalid LAN VLAN ID (expected 0 or 2-4094)" }
		end
		if lan_vlan > 0 and wan_vlan == 0 then
			return { ok = false, error = "Tagged LAN VLAN requires a tagged WAN VLAN ID on the WAN port" }
		end
		if wan_vlan > 0 and lan_vlan == wan_vlan then
			return { ok = false, error = "WAN VLAN ID and LAN VLAN ID must be distinct" }
		end
	end

	os.execute("mkdir -p /root/factory_backup && for c in network dhcp firewall system; do [ -f \"/root/factory_backup/${c}.pre_mode.bak\" ] || cp -p \"/etc/config/${c}\" \"/root/factory_backup/${c}.pre_mode.bak\" 2>/dev/null || true; done")
	do_config_guard("arm")

	if mode == "ap" then
		exec_out("uci -q delete network.wan || true; uci -q delete network.wan6 || true")
		local br = owrt_bridge_section()
		if br then exec_out(string.format("uci -q delete %s.ports; uci add_list %s.ports='lan0' && uci add_list %s.ports='lan1'", br, br, br)) end
		exec_out("uci -q delete network.lan.ipaddr || true")
		if lan_proto == "dhcp" then
			exec_out("uci set network.lan.proto='dhcp' && uci -q delete network.lan.ipaddr || true; uci -q delete network.lan.netmask || true; uci -q delete network.lan.gateway || true")
		else
			exec_out(string.format("uci set network.lan.proto='static' && uci set network.lan.ipaddr='%s' && uci set network.lan.netmask='%s'", lan_ip, lan_mask))
			if lan_gw ~= "" then
				exec_out(string.format("uci set network.lan.gateway='%s'", lan_gw))
			else
				exec_out("uci -q delete network.lan.gateway || true")
			end
		end
		if #lan_dns_list > 0 then
			exec_out(string.format("uci set network.lan.dns='%s'", table.concat(lan_dns_list, " ")))
		else
			exec_out("uci -q delete network.lan.dns || true")
		end
		exec_out("uci commit network")
		owrt_no_dhcp_server()
		exec_out("uci set system.@system[0].workmode='ap' && uci commit system")
		fs.remove("/tmp/i29_slow.json")
		fs.remove("/tmp/i29_med.json")
		fs.remove("/etc/sysctl.d/98-i29-conntrack.conf")
		os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin sh -c '(sleep 1; /etc/init.d/dnsmasq stop 2>/dev/null; /etc/init.d/dnsmasq disable 2>/dev/null; /etc/init.d/odhcpd stop 2>/dev/null; /etc/init.d/odhcpd disable 2>/dev/null; /etc/init.d/network reload) >/dev/null 2>&1 </dev/null &' ")
		return { ok = true, mode = "ap", target_ip = lan_ip, guard_armed = true }
	else
		local wan_if, lan_if
		-- Linux 6.12 DSA (F12 / T210): lan1 = WAN, lan0 = LAN bridge port (br-lan)
		local br = owrt_bridge_section()
		wan_if = (wan_vlan > 0) and string.format("lan1.%d", wan_vlan) or "lan1"
		lan_if = (wan_vlan > 0 and lan_vlan > 0) and string.format("lan0.%d", lan_vlan) or "lan0"
		if br then
			exec_out(string.format("uci -q delete %s.ports || true; uci add_list %s.ports='%s'", br, br, lan_if))
		end
		exec_out(string.format("uci set network.lan.proto='static' && uci set network.lan.ipaddr='%s' && uci set network.lan.netmask='%s'", lan_ip, lan_mask))
		exec_out("uci -q delete network.lan.gateway || true; uci -q delete network.lan.dns || true")
		exec_out(string.format("uci set network.wan=interface && uci -q delete network.wan.ifname || true; uci set network.wan.device='%s'", wan_if))
		if wan_proto == "dhcp" then
			exec_out("uci set network.wan.proto='dhcp' && uci -q delete network.wan.ipaddr || true; uci -q delete network.wan.netmask || true; uci -q delete network.wan.gateway || true; uci -q delete network.wan.dns || true; uci -q delete network.wan.username || true; uci -q delete network.wan.password || true")
		elseif wan_proto == "pppoe" then
			local pu = tostring(args.pppoe_user or ""):gsub("^%s+", ""):gsub("%s+$", "")
			local pp = tostring(args.pppoe_pass or "")
			if pp == "" then
				pp = exec_out("uci -q get network.wan.password 2>/dev/null"):gsub("\r?\n$", "")
			end
			local f = io.popen("uci -q batch >/dev/null 2>&1", "w")
			if f then
				f:write("set network.wan.proto='pppoe'\n")
				f:write("delete network.wan.ipaddr\n")
				f:write("delete network.wan.netmask\n")
				f:write("delete network.wan.gateway\n")
				f:write("delete network.wan.dns\n")
				f:write("set network.wan.username='" .. pu:gsub("'", "'\\''") .. "'\n")
				if pp ~= "" then
					f:write("set network.wan.password='" .. pp:gsub("'", "'\\''") .. "'\n")
				end
				f:close()
			end
		else
			exec_out("uci -q delete network.wan.username || true; uci -q delete network.wan.password || true")
			exec_out(string.format("uci set network.wan.proto='static' && uci set network.wan.ipaddr='%s' && uci set network.wan.netmask='%s'", wan_ip, wan_mask))
			if wan_gw ~= "" then
				exec_out(string.format("uci set network.wan.gateway='%s'", wan_gw))
			else
				exec_out("uci -q delete network.wan.gateway || true")
			end
			if #wan_dns_list > 0 then
				exec_out(string.format("uci set network.wan.dns='%s'", table.concat(wan_dns_list, " ")))
			else
				exec_out("uci -q delete network.wan.dns || true")
			end
		end
		exec_out(string.format("uci set dhcp.lan.interface='lan' && uci -q delete dhcp.lan.ignore || true; uci set dhcp.lan.start='%d' && uci set dhcp.lan.limit='%d' && uci set dhcp.lan.leasetime='12h'", d_start, d_limit))
		exec_out("uci set system.@system[0].workmode='router' && uci commit network && uci commit dhcp && uci commit system")
		fs.remove("/tmp/i29_slow.json")
		fs.remove("/tmp/i29_med.json")
		-- Cap conntrack safely for 128 MiB RAM in router mode (F12).
		exec_out("printf 'net.netfilter.nf_conntrack_max=8192\\n' > /etc/sysctl.d/98-i29-conntrack.conf")
		os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin sh -c '(sleep 1; sysctl -w net.netfilter.nf_conntrack_max=8192 2>/dev/null || true; /etc/init.d/network reload; /etc/init.d/firewall enable 2>/dev/null; /etc/init.d/firewall restart 2>/dev/null; /etc/init.d/dnsmasq enable 2>/dev/null; /etc/init.d/dnsmasq restart 2>/dev/null; /etc/init.d/odhcpd enable 2>/dev/null; /etc/init.d/odhcpd restart 2>/dev/null) >/dev/null 2>&1 </dev/null &' ")
		return { ok = true, mode = "router", wan_ifname = wan_if, target_ip = lan_ip, conntrack_max = 8192, guard_armed = true }
	end
end

function M.setQvlanConfig(args, ctx)
	local O = ctx.O
	local backup_once = ctx.backup_once
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local owrt_apply_vlans = ctx.owrt_apply_vlans
	local read_vlan_summary = ctx.read_vlan_summary
	local enabled    = (args.enabled == true)
	local lan0_trunk = (args.lan0_trunk ~= false)
	local lan1_trunk = (args.lan1_trunk == true)
	local lan0_vid   = math.floor(tonumber(args.lan0_vlanid) or 1)
	local lan1_vid   = math.floor(tonumber(args.lan1_vlanid) or 1)
	local mgr_vlan   = math.floor(tonumber(args.mgr_vlan) or 1)
	local pvid       = math.floor(tonumber(args.pvid) or 1)

	local function valid_vid(v)
		return v >= 1 and v <= 4094
	end
	if not valid_vid(mgr_vlan) or not valid_vid(pvid) or not valid_vid(lan0_vid) or not valid_vid(lan1_vid) then
		return { ok = false, error = "All VLAN IDs and PVID must be between 1 and 4094" }
	end

	local vmap = {}
	local raw_list = tostring(args.vlanlist or ""):gsub(",", " ")
	if raw_list:match("^%s*$") == nil then
		for tok in raw_list:gmatch("%S+") do
			if not tok:match("^%d+$") then
				return { ok = false, error = "Invalid VLAN ID token in list: " .. tok }
			end
			local v = tonumber(tok)
			if not v or v < 1 or v > 4094 then
				return { ok = false, error = "VLAN ID out of range (1-4094): " .. tok }
			end
			vmap[v] = true
		end
	end

	local clean_ssids = {}
	if type(args.ssid_vlans) == "table" then
		for sec, raw_v in pairs(args.ssid_vlans) do
			if not O.has_net(sec) then
				return { ok = false, error = "Invalid wireless section for VLAN: " .. tostring(sec) }
			end
			local v = math.floor(tonumber(raw_v) or 0)
			if v == 0 then v = enabled and mgr_vlan or 1 end
			if v < 1 or v > 4094 then
				return { ok = false, error = "Invalid SSID VLAN ID (1-4094) on " .. sec }
			end
			clean_ssids[sec] = v
		end
	end

	if enabled then
		if not lan0_trunk and not lan1_trunk then
			return { ok = false, error = "At least one physical port (eth1 or eth0_4) must be set to Trunk when QVLAN is enabled" }
		end
		if next(vmap) ~= nil and not vmap[mgr_vlan] then
			return { ok = false, error = "Management VLAN ID must be included in Allowed VLAN IDs to prevent lockout" }
		end
		vmap[mgr_vlan] = true
		vmap[pvid] = true
		if not lan0_trunk then vmap[lan0_vid] = true end
		if not lan1_trunk then vmap[lan1_vid] = true end
		for _, sv in pairs(clean_ssids) do
			vmap[sv] = true
		end
		-- A network that the page does not name here keeps its VLAN: out of the list, no socket would carry it
		for sec, v in exec_out("uci show wireless"):gmatch("wireless%.(radio[01]_%d)%.vlanid='?(%d+)'?") do
			if not clean_ssids[sec] and valid_vid(tonumber(v)) then vmap[tonumber(v)] = true end
		end
	elseif next(vmap) == nil then
		vmap[1] = true
	end

	local vlist_nums = {}
	for v in pairs(vmap) do
		vlist_nums[#vlist_nums + 1] = v
	end
	table.sort(vlist_nums)
	if #vlist_nums > 16 then
		return { ok = false, error = "Maximum 16 VLANs supported in vlanlist" }
	end
	local vlist_strs = {}
	for _, v in ipairs(vlist_nums) do
		vlist_strs[#vlist_strs + 1] = tostring(v)
	end
	local vlanlist_str = table.concat(vlist_strs, " ")

	local trunk_port = (lan0_trunk and lan1_trunk) and "both" or (lan0_trunk and "lan0" or "lan1")

	backup_once("vlan")
	backup_once("wireless")
	do_config_guard("arm")

	local cmd = string.format(
		"uci set vlan.global.enable='%d' && uci set vlan.global.lan0_trunkflag='%d' && " ..
		"uci set vlan.global.lan0_vlanid='%d' && uci set vlan.global.lan1_trunkflag='%d' && " ..
		"uci set vlan.global.lan1_vlanid='%d' && uci set vlan.global.trunk_port='%s' && " ..
		"uci set vlan.global.vlanlist='%s' && uci set vlan.mgr_vlan.vlanid='%d' && " ..
		"uci set vlan.mgr_vlan.pvid='%d' && uci commit vlan",
		enabled and 1 or 0, lan0_trunk and 1 or 0, lan0_vid,
		lan1_trunk and 1 or 0, lan1_vid, trunk_port, vlanlist_str, mgr_vlan, pvid
	)
	exec_out(cmd)

	if next(clean_ssids) ~= nil then
		local wparts = {}
		for sec, sv in pairs(clean_ssids) do
			wparts[#wparts + 1] = string.format("uci set wireless.%s.vlanid='%d'", sec, sv)
		end
		wparts[#wparts + 1] = "uci commit wireless"
		exec_out(table.concat(wparts, " && "))
	end

	fs.remove("/tmp/i29_slow.json")
	fs.remove("/tmp/i29_med.json")
	if not owrt_apply_vlans() then
		do_config_guard("rollback")
		return { ok = false, error = "No br-lan bridge in the network configuration: VLANs not applied" }
	end
	O.wifi_reload("network")
	return { ok = true, guard_armed = true, vlan = read_vlan_summary() }
end

return M
