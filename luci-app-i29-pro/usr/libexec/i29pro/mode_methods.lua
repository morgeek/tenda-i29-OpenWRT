-- How the i29 is used: an access point on the network of a box, a router with a network of its own behind that box, or a
-- client: a router whose Internet comes from the Wi-Fi of somebody else (W12).
-- What belongs to one way only (the interfaces lan, lan6, wan and wan6, the sockets of the bridge, whether the VLANs are on,
-- the Wi-Fi network that is joined) is written to /etc/i29pro_modes/<mode> when it is left, and comes back from there.
-- Everything else is shared and is not touched: our own Wi-Fi networks, passwords, names, port forwards, reserved addresses,
-- speed of the sockets.
-- Lazy-loaded via O.load_mod("mode_methods").
local M = {}

M.DIR = "/etc/i29pro_modes"
M.GUARD_S = 300 -- time to join the new network, sign in there and confirm
local OWN = { lan = true, lan6 = true, wan = true, wan6 = true }
local UPLINK = "wwan" -- in the Wi-Fi settings: the network that a client joins
local PRIVATE = { "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16" }

-- ---- The text of a UCI configuration, as "uci export" writes it: no shell, so no quoting of a password either

local function unq(s)
	s = tostring(s or "")
	if s:sub(1, 1) ~= "'" then return (s:gsub('^"(.*)"$', "%1")) end
	return (s:gsub("'\\''", "\1"):gsub("^'(.*)'$", "%1"):gsub("\1", "'"))
end
local function q(s) return "'" .. tostring(s):gsub("'", "'\\''") .. "'" end

function M.parse(text)
	local out, cur = {}, nil
	for line in ((text or "") .. "\n"):gmatch("(.-)\r?\n") do
		local typ, name = line:match("^config%s+(%S+)%s*(.-)%s*$")
		local kind, opt, val = line:match("^%s+(%a+)%s+(%S+)%s+(.-)%s*$")
		if typ then
			cur = { type = unq(typ), name = unq(name), opts = {} }
			out[#out + 1] = cur
		elseif cur and (kind == "option" or kind == "list") then
			cur.opts[#cur.opts + 1] = { kind, unq(opt), unq(val) }
		end
	end
	return out
end

local function render(list)
	local out = {}
	for _, b in ipairs(list) do
		out[#out + 1] = "config " .. b.type .. (b.name ~= "" and (" " .. q(b.name)) or "")
		for _, o in ipairs(b.opts) do out[#out + 1] = "\t" .. o[1] .. " " .. o[2] .. " " .. q(o[3]) end
		out[#out + 1] = ""
	end
	return table.concat(out, "\n") .. "\n"
end

-- "a b" for a list, "" when it is not there
local function get(b, name)
	local v = {}
	for _, o in ipairs(b and b.opts or {}) do if o[2] == name then v[#v + 1] = o[3] end end
	return table.concat(v, " ")
end

-- v: a text, a table for a list, nil to take it away
local function set(b, name, v)
	for i = #b.opts, 1, -1 do if b.opts[i][2] == name then table.remove(b.opts, i) end end
	if type(v) == "table" then
		for _, x in ipairs(v) do b.opts[#b.opts + 1] = { "list", name, x } end
	elseif v ~= nil then
		b.opts[#b.opts + 1] = { "option", name, tostring(v) }
	end
end

local function find(list, name)
	for _, b in ipairs(list) do if b.name == name then return b end end
end
local function bridge(list)
	for _, b in ipairs(list) do if b.type == "device" and get(b, "name") == "br-lan" then return b end end
end
local function iface(name) return { type = "interface", name = name, opts = {} } end
local function words(s)
	local t = {}
	for w in tostring(s or ""):gmatch("%S+") do t[#t + 1] = w end
	return t
end
local function trim(v) return (tostring(v or ""):gsub("^%s+", ""):gsub("%s+$", "")) end

local function wifi(ctx) return M.parse(ctx.exec_out("uci -q export wireless")) end
local function uplink(list)
	local b = find(list, UPLINK)
	return b and get(b, "mode") == "sta" and get(b, "network") == "wan" and b or nil
end
local function kind(net, air) return find(net, "wan") and (uplink(air) and "client" or "router") or "ap" end

-- ---- Addresses

local function num(O, ip)
	local a, b, c, d = O.V.valid_ipv4(ip)
	return a and ((a * 256 + b) * 256 + c) * 256 + d
end
local function mask_of(len)
	local o = {}
	for i = 1, 4 do o[i] = 256 - 2 ^ (8 - math.max(0, math.min(8, len - 8 * (i - 1)))) end
	return string.format("%d.%d.%d.%d", o[1], o[2], o[3], o[4])
end
-- "192.168.1.1/24" in one option, as OpenWrt 25.12 writes it, or an address and a mask
local function addr_of(b)
	local ip, len = (words(get(b, "ipaddr"))[1] or ""):match("^([%d%.]+)/?(%d*)$")
	len = tonumber(len)
	local mask = get(b, "netmask")
	return ip or "", (len and len <= 32) and mask_of(len) or (mask ~= "" and mask or "255.255.255.0")
end
local function overlap(O, ip1, len1, ip2, len2)
	local a, b = num(O, ip1), num(O, ip2)
	local size = 2 ^ (32 - math.min(len1, len2))
	return a ~= nil and b ~= nil and math.floor(a / size) == math.floor(b / size)
end
-- The networks that the i29 is in now, without the one it serves itself, or that nobody else serves, and without the
-- addresses it always has (30-i29-addresses)
local function networks(ctx, router)
	local out = {}
	if not ctx.exec_out("ip -4 route show default"):find("dev br-lan", 1, true) then router = true end
	for dev, ip, len in ctx.exec_out("ip -4 -o addr show"):gmatch("%d+:%s+(%S+)%s+inet%s+([%d%.]+)/(%d+)") do
		if dev ~= "lo" and not ip:match("^169%.254%.") and not (router and dev:match("^br%-lan")) then
			out[#out + 1] = { dev = dev, ip = ip, len = tonumber(len) }
		end
	end
	return out
end

-- The socket behind which the box is, or nil: its address, then where the bridge has learned it
function M.gateway_port(ctx)
	local gw = ctx.exec_out("ip -4 route show default"):match("default via ([%d%.]+) dev br%-lan")
	if not gw then return nil end
	local mac
	for try = 1, 2 do
		for line in (ctx.fs.readfile("/proc/net/arp") or ""):gmatch("[^\n]+") do
			local ip, m, dev = line:match("^(%S+)%s+%S+%s+%S+%s+(%x%x:%S+)%s+%S+%s+(%S+)")
			if ip == gw and dev:match("^br%-lan") and m ~= "00:00:00:00:00:00" then mac = m:lower() end
		end
		if mac then break end
		if try == 1 then ctx.exec_out("ping -c 1 -W 1 " .. gw) end -- nothing was sent to it for a while
	end
	for _, e in ipairs(mac and ctx.bridge_fdb(512) or {}) do
		if e.mac == mac then return e.ifname:match("^lan[01]") end
	end
	return nil
end

-- ---- What is set, for the page

local function ap_fields(list)
	local lan = find(list, "lan")
	if not lan then return nil end
	local ip, mask = addr_of(lan)
	return {
		lan_proto = get(lan, "proto") == "dhcp" and "dhcp" or "static",
		lan_ip = ip, lan_mask = mask, lan_gw = get(lan, "gateway"), lan_dns = get(lan, "dns")
	}
end

local function router_fields(list, ports)
	local wan, lan = find(list, "wan"), find(list, "lan")
	if not wan or not lan then return nil end
	local port, vid = get(wan, "device"):match("^(lan[01])%.?(%d*)$")
	local proto = get(wan, "proto")
	local ip, mask = addr_of(lan)
	local wip, wmask = addr_of(wan)
	return {
		wan_port = port or "lan1",
		wan_vlan = tonumber(vid) or 0,
		lan_vlan = tonumber((ports or ""):match("lan[01]%.(%d+)")) or 0,
		wan_proto = (proto == "static" or proto == "pppoe") and proto or "dhcp",
		wan_ip = wip, wan_mask = wmask, wan_gw = get(wan, "gateway"), wan_dns = get(wan, "dns"),
		pppoe_user = get(wan, "username"), pppoe_pass_set = get(wan, "password") ~= "",
		lan_ip = ip, lan_mask = mask,
		ipv6 = get(lan, "ip6assign") ~= ""
	}
end

-- A router, and the network that it joins in the place of a socket
local function client_fields(list, up, ports)
	local c = router_fields(list, ports)
	if not c or not up then return nil end
	c.wan_port, c.wan_vlan, c.lan_vlan, c.pppoe_user, c.pppoe_pass_set = nil, nil, nil, nil, nil
	c.sockets = (ports or ""):match("^lan[01]$") or "both"
	c.wifi_band = get(up, "device") == "radio0" and "24g" or "5g"
	c.wifi_ssid, c.wifi_sec, c.wifi_key_set = get(up, "ssid"), get(up, "encryption"), get(up, "key") ~= ""
	return c
end

local function profile(ctx, mode)
	local text = ctx.fs.readfile(M.DIR .. "/" .. mode)
	return text and M.parse(text) or nil
end

-- One network for each way, all that the page shows of the mode. full: with the two ways side by side, for its form
function M.read(ctx, full)
	local O, exec_out, unquote = ctx.O, ctx.exec_out, ctx.unquote
	local live = M.parse(exec_out("uci -q export network"))
	local br = bridge(live)
	local u_dhcp, u_sys = exec_out("uci -q show dhcp"), exec_out("uci -q show system")
	local up = find(live, "wan") and uplink(wifi(ctx)) or nil
	local mode = find(live, "wan") and (up and "client" or "router") or "ap"
	local a = ap_fields(live) or {}
	local c = mode == "client" and client_fields(live, up, get(br, "ports")) or nil
	local r = mode == "router" and router_fields(live, get(br, "ports")) or c or {}
	local wan_dev = c and "wifi-" .. c.wifi_band or get(find(live, "wan"), "device")
	local out = {
		mode         = mode,
		wan_ifname   = wan_dev ~= "" and wan_dev or "lan1",
		wan_proto    = r.wan_proto or "dhcp",
		wan_ip       = r.wan_ip or "", wan_mask = r.wan_mask or "255.255.255.0", wan_gw = r.wan_gw or "", wan_dns = r.wan_dns or "",
		wan_vlan     = r.wan_vlan or 0, lan_vlan = r.lan_vlan or 0,
		lan_proto    = a.lan_proto or "static", lan_ip = a.lan_ip or "", lan_mask = a.lan_mask or "255.255.255.0",
		lan_gw       = a.lan_gw or "", lan_dns = a.lan_dns or "",
		dhcp_enabled = O.has_rc("dnsmasq") and u_dhcp:find("dhcp%.lan=") ~= nil and unquote(u_dhcp:match("dhcp%.lan%.ignore=([^\n]+)")) ~= "1",
		dhcp_start   = tonumber(unquote(u_dhcp:match("dhcp%.lan%.start=([^\n]+)"))) or 100,
		dhcp_limit   = tonumber(unquote(u_dhcp:match("dhcp%.lan%.limit=([^\n]+)"))) or 150,
		wizard_done  = unquote(u_sys:match("system%.@system%[0%]%.wizard_done=([^\n]+)")) == "1",
		pppoe_supported = O.has_cmd("pppd")
	}
	if not full then return out end

	local wan_admin = exec_out("uci -q get firewall.i29_wan_admin"):find("rule", 1, true) ~= nil
	local pa, pr, pc = mode ~= "ap" and profile(ctx, "ap"), mode ~= "router" and profile(ctx, "router"), mode ~= "client" and profile(ctx, "client")
	local ap = mode == "ap" and a or (pa and ap_fields(pa))
	local rt = mode == "router" and r or (pr and router_fields(pr, get(find(pr, "state"), "ports")))
	local cl = c or (pc and client_fields(pc, uplink(pc), get(find(pc, "state"), "ports")))
	local gw_port = mode == "ap" and M.gateway_port(ctx) or nil
	-- Never tried: the box stays where it is, and a network that it does not use
	local free = (cl or rt or {}).lan_ip
	if not free then
		free = "192.168.10.1"
		for _, ip in ipairs({ "192.168.30.1", "192.168.20.1", "192.168.10.1" }) do
			local used = false
			for _, n in ipairs(networks(ctx, false)) do used = used or overlap(O, ip, 24, n.ip, n.len) end
			if not used then free = ip end
		end
	end
	if rt then
		rt.saved = true
	else
		rt = { saved = false, wan_port = gw_port or "lan1", wan_vlan = 0, lan_vlan = 0, wan_proto = "dhcp", wan_ip = "", wan_mask = "255.255.255.0",
			wan_gw = "", wan_dns = "", pppoe_user = "", pppoe_pass_set = false, lan_ip = free, lan_mask = "255.255.255.0", ipv6 = true }
	end
	if cl then
		cl.saved = true
	else
		-- The socket of the box stays out of the network of the i29: two DHCP servers otherwise
		local box = gw_port or (mode == "router" and rt.wan_port) or nil
		cl = { saved = false, wifi_band = "5g", wifi_ssid = "", wifi_sec = "psk2", wifi_key_set = false, sockets = box and (box == "lan0" and "lan1" or "lan0") or "both",
			wan_proto = "dhcp", wan_ip = "", wan_mask = "255.255.255.0", wan_gw = "", wan_dns = "", lan_ip = free, lan_mask = "255.255.255.0", ipv6 = true }
	end
	rt.dhcp_start, rt.dhcp_limit, rt.wan_admin = out.dhcp_start, out.dhcp_limit, wan_admin and rt.wan_proto ~= "pppoe"
	cl.dhcp_start, cl.dhcp_limit, cl.wan_admin = out.dhcp_start, out.dhcp_limit, wan_admin
	ap = ap or { lan_proto = "dhcp", lan_ip = "", lan_mask = "255.255.255.0", lan_gw = "", lan_dns = "" }
	ap.saved = mode == "ap" or pa ~= nil
	if not O.may_call(ctx.sid, "setDeviceMode") then rt.pppoe_user, cl.wifi_ssid = "", "" end -- for the form of who may send it
	out.profiles, out.gateway_port = { ap = ap, router = rt, client = cl }, gw_port
	out.vlans_on = exec_out("uci -q get vlan.global.enable"):match("^1") ~= nil
	return out
end

-- ---- The change

-- What the form asks for, checked. Returns the fields, or nil and why not
local function wanted(args, ctx, mode)
	local O, V = ctx.O, ctx.O.V
	local function dns(raw)
		local t = words(raw)
		for i, ip in ipairs(t) do
			if not V.valid_ipv4(ip) then return nil, "Invalid DNS IPv4 address: " .. ip end
			if i > 3 then return nil, "Three DNS servers at most" end
		end
		return t
	end
	local w, err = { mode = mode }
	w.lan_ip, w.lan_mask, w.lan_gw = trim(args.lan_ip), trim(args.lan_mask or "255.255.255.0"), trim(args.lan_gw)
	if mode == "ap" then
		w.proto = tostring(args.lan_proto or "static")
		w.dns, err = dns(args.lan_dns)
		if err then return nil, err end
		if w.proto ~= "static" and w.proto ~= "dhcp" then return nil, "Invalid LAN proto (expected 'static' or 'dhcp')" end
		if w.proto == "static" then
			if not V.valid_host_ipv4(w.lan_ip) then return nil, "Invalid static LAN IPv4 address" end
			if not V.lan_mask_ok(w.lan_mask) then return nil, "Invalid LAN netmask" end
			if w.lan_gw ~= "" and not V.valid_ipv4(w.lan_gw) then return nil, "Invalid LAN gateway IPv4" end
		end
		return w
	end

	if w.lan_ip == "" then w.lan_ip = "192.168.10.1" end
	if not V.valid_host_ipv4(w.lan_ip) then return nil, "Invalid Router LAN IPv4 address" end
	if not V.lan_mask_ok(w.lan_mask) then return nil, "Invalid Router LAN netmask" end
	w.proto = tostring(args.wan_proto or "dhcp")
	if w.proto ~= "dhcp" and w.proto ~= "static" and w.proto ~= "pppoe" then
		return nil, "Invalid WAN proto (supported: 'dhcp', 'static', or 'pppoe')"
	end
	w.dns, err = dns(args.wan_dns)
	if err then return nil, err end
	if mode == "client" then
		if w.proto == "pppoe" then return nil, "PPPoE goes by a cable: not behind the Wi-Fi of somebody else" end
		local band, socks = tostring(args.wifi_band or "5g"), tostring(args.sockets or "both")
		w.radio = ({ ["24g"] = "radio0", ["5g"] = "radio1" })[band]
		if not w.radio then return nil, "Invalid band (expected '24g' or '5g')" end
		w.ports = ({ both = { "lan0", "lan1" }, lan0 = { "lan0" }, lan1 = { "lan1" } })[socks]
		if not w.ports then return nil, "Invalid sockets (expected 'both', 'lan0' or 'lan1')" end
		-- A name is taken as it is, a space at its end included
		w.ssid, w.sec, w.key = tostring(args.wifi_ssid or ""), tostring(args.wifi_sec or "psk2"), tostring(args.wifi_key or "")
		if w.ssid == "" or #w.ssid > 32 or w.ssid:find("[%c]") then return nil, "Name of the Wi-Fi network to join: 1 to 32 characters" end
		if w.sec ~= "psk2" and w.sec ~= "sae" and w.sec ~= "none" then return nil, "Invalid security (expected 'psk2', 'sae' or 'none')" end
		if w.key ~= "" and (#w.key < 8 or #w.key > 63 or w.key:find("[%c]")) then return nil, "Wi-Fi password: 8 to 63 characters" end
	else
		w.port = tostring(args.wan_port or "lan1")
		if w.port ~= "lan0" and w.port ~= "lan1" then return nil, "Invalid socket for the Internet side (lan0 or lan1)" end
		w.ports = { w.port == "lan0" and "lan1" or "lan0" }
	end
	w.ipv6 = args.ipv6 ~= false
	w.admin = args.wan_admin == true and w.proto ~= "pppoe"
	w.start = math.max(2, math.min(240, math.floor(tonumber(args.dhcp_start) or 100)))
	w.limit = math.max(10, math.min(240, math.floor(tonumber(args.dhcp_limit) or 150)))
	if w.proto == "pppoe" then
		if not O.has_cmd("pppd") then return nil, "PPPoE is not in this image (packages ppp and ppp-mod-pppoe)" end
		w.user, w.pass = trim(args.pppoe_user), tostring(args.pppoe_pass or "")
		if w.user == "" or #w.user > 128 or w.user:find("[%c]") then return nil, "Invalid PPPoE username" end
		if #w.pass > 128 or w.pass:find("[%c]") then return nil, "Invalid PPPoE password" end
	elseif w.proto == "static" then
		w.ip, w.mask, w.gw = trim(args.wan_ip), trim(args.wan_mask or "255.255.255.0"), trim(args.wan_gw)
		if not V.valid_host_ipv4(w.ip) then return nil, "Invalid static WAN IPv4 address" end
		if (V.mask_len(w.mask) or 0) < 1 then return nil, "Invalid WAN netmask" end
		if w.gw ~= "" and not V.valid_ipv4(w.gw) then return nil, "Invalid WAN gateway IPv4" end
	end
	w.wvid, w.lvid = 0, 0
	if mode == "client" then return w end
	w.wvid, w.lvid = math.floor(tonumber(args.wan_vlan) or 0), math.floor(tonumber(args.lan_vlan) or 0)
	if w.wvid ~= 0 and (w.wvid < 2 or w.wvid > 4094) then return nil, "Invalid WAN VLAN ID (expected 0 or 2-4094)" end
	if w.lvid ~= 0 and (w.lvid < 2 or w.lvid > 4094) then return nil, "Invalid LAN VLAN ID (expected 0 or 2-4094)" end
	if w.lvid > 0 and w.wvid == 0 then return nil, "Tagged LAN VLAN requires a tagged WAN VLAN ID on the WAN port" end
	if w.wvid > 0 and w.lvid == w.wvid then return nil, "WAN VLAN ID and LAN VLAN ID must be distinct" end
	return w
end

-- What would leave the i29 without a network, or the home with two DHCP servers
local function refused(w, ctx, from, force, live, air)
	local O = ctx.O
	if w.mode == "ap" then return nil end
	if w.mode == "client" then
		if not ctx.exec_out("/usr/sbin/i29-mode status 2>/dev/null"):find("sta_supported=yes", 1, true) then
			return { reason = "no_client", error = "The Wi-Fi driver of this image cannot join another network" }
		end
		if get(find(air, w.radio), "disabled") == "1" then
			return { reason = "radio_off", error = "The Wi-Fi of that band is switched off: switch it on first" }
		end
	end
	if not O.has_cmd("dnsmasq") then return { error = "Router mode needs dnsmasq, which is not installed" } end
	if not ctx.exec_out("uci -q show firewall"):find("%.name='?wan'?") then
		return { error = "The firewall has no zone called wan: the network behind the i29 would be open to the other side" }
	end
	local len = O.V.mask_len(w.lan_mask)
	local near = networks(ctx, from ~= "ap")
	if w.proto == "static" then near[#near + 1] = { ip = w.ip, len = O.V.mask_len(w.mask) } end
	for _, n in ipairs(near) do
		if overlap(O, w.lan_ip, len, n.ip, n.len) then
			return { reason = "same_subnet", network = n.ip .. "/" .. n.len,
				error = "The network behind the i29 cannot be the one it is connected to (" .. n.ip .. "/" .. n.len .. "): choose another address" }
		end
	end
	local gp
	if from == "ap" then
		gp = M.gateway_port(ctx)
	elseif from == "router" and w.mode == "client" then
		gp = get(find(live, "wan"), "device"):match("^lan[01]")
		if gp and (ctx.fs.readfile("/sys/class/net/" .. gp .. "/carrier") or ""):sub(1, 1) ~= "1" then gp = nil end -- nothing is plugged there
	end
	if gp and table.concat(w.ports, " "):find(gp, 1, true) and not force then
		return { reason = "gateway_side", port = gp, error = "The box is on the socket " .. gp:upper() .. ": it would be behind the i29, with two DHCP servers on its network" }
	end
end

local function new_ap(w, old)
	local lan, was = find(old or {}, "lan") or iface("lan"), old and ap_fields(old)
	if get(lan, "device") ~= "br-lan" then set(lan, "device", "br-lan") end -- VLANs put theirs back afterwards
	-- The rest as it was left, to the letter, if the page asks for the same: OpenWrt writes "192.168.1.1/24" in one option,
	-- and keeps an IPv6 prefix there
	if not (was and get(lan, "proto") == w.proto and was.lan_dns == table.concat(w.dns, " ") and
		(w.proto == "dhcp" or (was.lan_ip == w.lan_ip and was.lan_mask == w.lan_mask and was.lan_gw == w.lan_gw))) then
		set(lan, "proto", w.proto)
		set(lan, "ip6assign", nil)
		set(lan, "ipaddr", w.proto == "static" and w.lan_ip or nil)
		set(lan, "netmask", w.proto == "static" and w.lan_mask or nil)
		set(lan, "gateway", (w.proto == "static" and w.lan_gw ~= "") and w.lan_gw or nil)
		set(lan, "dns", #w.dns > 0 and w.dns or nil)
	end
	return { lan, find(old or {}, "lan6") }
end

local function new_router(w, old)
	local lan, wan = find(old or {}, "lan") or iface("lan"), find(old or {}, "wan") or iface("wan")
	set(lan, "device", "br-lan"); set(lan, "proto", "static")
	set(lan, "ipaddr", w.lan_ip); set(lan, "netmask", w.lan_mask)
	set(lan, "gateway", nil); set(lan, "dns", nil)
	set(lan, "ip6assign", w.ipv6 and "60" or nil)
	local dev = w.port and w.port .. (w.wvid > 0 and ("." .. w.wvid) or "") or nil -- a client: netifd puts its Wi-Fi interface there
	local pass = get(wan, "password")
	if w.pass ~= nil and w.pass ~= "" then pass = w.pass end
	set(wan, "ifname", nil); set(wan, "device", dev); set(wan, "proto", w.proto)
	set(wan, "ipaddr", w.proto == "static" and w.ip or nil)
	set(wan, "netmask", w.proto == "static" and w.mask or nil)
	set(wan, "gateway", (w.proto == "static" and w.gw ~= "") and w.gw or nil)
	-- The servers of the provider, or these in their place
	set(wan, "dns", #w.dns > 0 and w.dns or nil)
	set(wan, "peerdns", (#w.dns > 0 and w.proto ~= "static") and "0" or nil)
	-- The name and the password stay when another way is chosen: the user may come back to it
	if w.proto == "pppoe" then set(wan, "username", w.user); set(wan, "password", pass ~= "" and pass or nil) end
	set(wan, "ipv6", w.proto == "pppoe" and (w.ipv6 and "auto" or "0") or nil)
	local list = { lan, wan }
	if w.ipv6 and w.proto ~= "pppoe" then
		local wan6 = find(old or {}, "wan6") or iface("wan6")
		set(wan6, "device", dev or "@wan"); set(wan6, "proto", "dhcpv6")
		list[#list + 1] = wan6
	end
	return list, dev
end

-- The Wi-Fi network to join. Its password stays when none is typed, as long as the name is the same
local function new_uplink(w, old)
	local b = old and uplink(old) or { type = "wifi-iface", name = UPLINK, opts = {} }
	local key = w.key
	if key == "" and get(b, "ssid") == w.ssid then key = get(b, "key") end
	if w.sec ~= "none" and key == "" then return nil end
	set(b, "device", w.radio); set(b, "mode", "sta"); set(b, "network", "wan")
	set(b, "ssid", w.ssid); set(b, "encryption", w.sec); set(b, "disabled", nil)
	set(b, "key", w.sec ~= "none" and key or nil)
	return b
end

function M.setDeviceMode(args, ctx)
	local O, exec_out, fs, writefile_atomic = ctx.O, ctx.exec_out, ctx.fs, ctx.writefile_atomic
	local mode = tostring(args.mode or "")
	if mode ~= "ap" and mode ~= "router" and mode ~= "client" then
		return { ok = false, error = "Invalid device mode (expected 'ap', 'router' or 'client')" }
	end
	exec_out("uci -q commit network; uci -q commit wireless")
	local live, air = M.parse(exec_out("uci -q export network")), wifi(ctx)
	local br = bridge(live)
	if not br or not find(live, "lan") then return { ok = false, error = "No br-lan bridge in the network configuration" } end
	local from, routes = kind(live, air), mode ~= "ap"
	local w, err = wanted(args, ctx, mode)
	if not w then return { ok = false, error = err } end
	local no = refused(w, ctx, from, args.force == true, live, air)
	if no then no.ok = false; return no end

	-- The way that is left, as it is now, and the one that comes: from its file when it was used before
	local own, state = {}, { type = "i29mode", name = "state", opts = {} }
	for _, b in ipairs(live) do if OWN[b.name] then own[#own + 1] = b end end
	own[#own + 1] = from == "client" and uplink(air) or nil
	set(state, "ports", words(get(br, "ports")))
	set(state, "ipv6", get(br, "ipv6") ~= "" and get(br, "ipv6") or nil)
	set(state, "vlans", exec_out("uci -q get vlan.global.enable"):match("^1") and "1" or "0")
	set(state, "dnsmasq", O.has_rc("dnsmasq") and "1" or "0")
	own[#own + 1] = state
	local old = own
	if from ~= mode then old = profile(ctx, mode) end
	local st = old and find(old, "state")
	local join
	if mode == "client" then
		join = new_uplink(w, M.parse(render(old or {}))) -- a copy: what is kept below is the network as it was
		if not join then return { ok = false, reason = "wifi_key", error = "Type the password of the Wi-Fi network to join" } end
	end

	-- A way back to the old mode at any time, then the one of the guard: it keeps network, firewall, dhcp, system, vlan and
	-- wireless, and stops here if it cannot. Nothing else is written before
	if from ~= mode then
		os.execute("mkdir -p " .. M.DIR .. " && chmod 700 " .. M.DIR)
		if not writefile_atomic(M.DIR .. "/" .. from, render(own), 600) then
			return { ok = false, error = "No room to keep the settings of the present mode: nothing was changed" }
		end
	end
	ctx.do_config_guard("arm", M.GUARD_S)
	local come, wan_dev
	if mode == "ap" then come = new_ap(w, old) else come, wan_dev = new_router(w, old) end

	local ports
	if routes then
		ports = w.ports
		if w.lvid > 0 then ports = { ports[1] .. "." .. w.lvid } end
		if w.ipv6 then set(br, "ipv6", "1") end
	else
		ports = words(get(st, "ports"))
		if #ports == 0 or from == mode then ports = from == mode and words(get(br, "ports")) or { "lan0", "lan1" } end
		if from ~= mode then set(br, "ipv6", get(st, "ipv6") ~= "" and get(st, "ipv6") or nil) end
	end
	set(br, "ports", ports)

	local out, done = {}, false
	for _, b in ipairs(live) do
		if not OWN[b.name] then
			out[#out + 1] = b
		elseif not done then
			for _, n in ipairs(come) do out[#out + 1] = n end
			done = true
		end
	end
	local perm = fs.stat("/etc/config/network", "modedec")
	writefile_atomic("/etc/config/network", "\npackage network\n\n" .. render(out), perm or 600)
	if join or find(air, UPLINK) then
		local nets = {}
		for _, b in ipairs(air) do if b.name ~= UPLINK then nets[#nets + 1] = b end end
		nets[#nets + 1] = join
		perm = fs.stat("/etc/config/wireless", "modedec")
		writefile_atomic("/etc/config/wireless", "\npackage wireless\n\n" .. render(nets), perm or 600)
	end

	-- VLANs on the bridge are for an access point. Every network is then in the one behind the i29
	local vlans = exec_out("uci -q get vlan.global.enable"):match("^1") ~= nil
	local want_vlans = vlans
	if routes then want_vlans = false elseif from ~= mode then want_vlans = get(st, "vlans") == "1" end
	if vlans ~= want_vlans then exec_out("uci set vlan.global.enable='" .. (want_vlans and 1 or 0) .. "' && uci commit vlan") end
	if vlans or want_vlans then ctx.owrt_apply_vlans() end

	local dns_on = true
	if routes then
		-- 0, not nothing: 91-i29-access-point runs again after an upgrade and takes "nothing" for a first start
		exec_out(string.format("uci set dhcp.lan=dhcp && uci set dhcp.lan.interface='lan' && uci set dhcp.lan.ignore='0' && uci set dhcp.lan.start='%d' && uci set dhcp.lan.limit='%d'", w.start, w.limit))
		exec_out("[ -n \"$(uci -q get dhcp.lan.leasetime)\" ] || uci set dhcp.lan.leasetime='12h'")
		local v6 = w.ipv6 and "server" or "disabled"
		exec_out("uci set dhcp.lan.ra='" .. v6 .. "' && uci set dhcp.lan.dhcpv6='" .. v6 .. "' && uci commit dhcp")
		exec_out("uci -q delete firewall.i29_wan_admin")
		if w.admin then
			local port = exec_out("uci -q get dropbear.@dropbear[0].Port"):match("%d+") or "22"
			local cmds = "uci set firewall.i29_wan_admin=rule && uci set firewall.i29_wan_admin.name='i29 Pro from the side of the box' && " ..
				"uci set firewall.i29_wan_admin.src='wan' && uci set firewall.i29_wan_admin.family='ipv4' && uci set firewall.i29_wan_admin.proto='tcp' && " ..
				"uci set firewall.i29_wan_admin.dest_port='" .. port .. " 80 443' && uci set firewall.i29_wan_admin.target='ACCEPT'"
			for _, n in ipairs(PRIVATE) do cmds = cmds .. " && uci add_list firewall.i29_wan_admin.src_ip='" .. n .. "'" end
			exec_out(cmds)
		end
		exec_out("uci commit firewall")
	else
		ctx.owrt_no_dhcp_server()
		-- It stays on for the i29 itself, unless somebody had switched it off
		if from ~= mode then dns_on = get(st, "dnsmasq") ~= "0" else dns_on = O.has_rc("dnsmasq") end
	end
	exec_out("uci set system.@system[0].workmode='" .. mode .. "' && uci commit system")
	fs.remove("/tmp/i29_slow.json")
	fs.remove("/tmp/i29_med.json")
	-- i29-mode: dnsmasq, odhcpd, the firewall, and the devices that have to ask for an address of the new network
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin sh -c '(sleep 1; for v in /sys/class/net/lan0.* /sys/class/net/lan1.*; do [ -e \"$v\" ] && ip link del \"${v##*/}\"; done; " ..
		(mode == "ap" and ("/etc/init.d/dnsmasq " .. (dns_on and "enable; /etc/init.d/dnsmasq restart" or "disable; /etc/init.d/dnsmasq stop") .. "; ") or "") ..
		"i29-wifi-reload network; i29-mode services) >/dev/null 2>&1 </dev/null &' ")
	return {
		ok = true, mode = mode, from = from, wan_ifname = wan_dev, guard_armed = true, remaining_sec = M.GUARD_S,
		target_ip = (routes or w.proto == "static") and w.lan_ip or nil,
		restored = (from ~= mode and old ~= nil) or nil
	}
end

-- Is the other network there? For the page, while the i29 is its client
function M.link(ctx)
	local dev = ctx.exec_out("iw dev 2>/dev/null"):match("Interface (%S+%-sta%d*)")
	local said = dev and ctx.exec_out("iw dev " .. dev .. " link 2>/dev/null") or ""
	if not said:find("^Connected to") then return { connected = false } end
	return { connected = true, ssid = said:match("SSID: ([^\n]*)"), freq = tonumber(said:match("freq: (%d+)")), signal = tonumber(said:match("signal: (%-?%d+)")),
		ip = ctx.exec_out("ip -4 -o addr show dev " .. dev):match("inet ([%d%.]+)") }
end

return M
