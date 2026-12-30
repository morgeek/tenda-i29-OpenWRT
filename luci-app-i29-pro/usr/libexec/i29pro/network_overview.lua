-- getNetworkOverview RPC implementation extracted from usr/libexec/rpcd/i29pro.
-- Uses a small ctx table passed from i29pro so it has its own Lua 5.1 local budget.
local M = {}

local function hex_to_ip(h)
	if not h or #h ~= 8 then return "-" end
	local a = tonumber(h:sub(1, 2), 16) or 0
	local b = tonumber(h:sub(3, 4), 16) or 0
	local c = tonumber(h:sub(5, 6), 16) or 0
	local d = tonumber(h:sub(7, 8), 16) or 0
	return string.format("%d.%d.%d.%d", a, b, c, d)
end

function M.get(ctx)
	local fs, json, SYSROOT, O = ctx.fs, ctx.json, ctx.SYSROOT, ctx.O
	local exec_out, readfile, sysread = ctx.exec_out, ctx.readfile, ctx.sysread
	local unquote, wifi_slot = ctx.unquote, ctx.wifi_slot

	-- /proc/net/dev byte & packet counters
	local dev_stats = {}
	for line in (fs.readfile("/proc/net/dev") or ""):gmatch("[^\n]+") do
		local ifn, rest = line:match("^%s*([^:%s]+):%s*(.+)$")
		if ifn then
			local v = {}
			for num in rest:gmatch("%d+") do v[#v + 1] = tonumber(num) end
			if #v >= 10 then
				dev_stats[ifn] = { rx_bytes = v[1], rx_packets = v[2], tx_bytes = v[9], tx_packets = v[10] }
			end
		end
	end

	-- UCI network interfaces
	local ifaces_map, order = {}, {}
	local net_uci = exec_out("uci show network")
	for line in net_uci:gmatch("[^\n]+") do
		local sec = line:match("^network%.([%w_]+)=interface$")
		if sec then
			ifaces_map[sec] = { name = sec }
			order[#order + 1] = sec
		else
			local s2, opt, val = line:match("^network%.([%w_]+)%.([%w_]+)=([^\n]+)$")
			if s2 and ifaces_map[s2] then
				ifaces_map[s2][opt] = unquote(val)
			end
		end
	end
	-- /proc/net/if_inet6
	local v6_ifaddrs = {}
	for line in (fs.readfile("/proc/net/if_inet6") or ""):gmatch("[^\n]+") do
		local h32, plen_h, dev = line:match("^%s*(%x+)%s+%x+%s+(%x+)%s+%x+%s+%x+%s+(%S+)")
		if h32 and dev then
			local plen = tonumber(plen_h, 16) or 64
			v6_ifaddrs[dev] = v6_ifaddrs[dev] or {}
			v6_ifaddrs[dev][#v6_ifaddrs[dev] + 1] = O.P.hex32_to_ipv6(h32) .. "/" .. plen
		end
	end

	local interfaces = {}
	for _, sec in ipairs(order) do
		local o = ifaces_map[sec]
		local kdev = (o.type == "bridge") and ("br-" .. sec) or (o.ifname or sec)
		local ds = dev_stats[kdev] or {}
		interfaces[#interfaces + 1] = {
			name       = sec,
			device     = kdev,
			proto      = o.proto or "-",
			ipaddr     = o.ipaddr or "-",
			netmask    = o.netmask or "-",
			gateway    = o.gateway or "-",
			dns        = o.dns or "-",
			macaddr    = o.macaddr or "-",
			ifname     = o.ifname or "-",
			ipv6_addrs = v6_ifaddrs[kdev] or {},
			stp        = (o.stp == "1"),
			igmp       = (o.igmp_snooping == "1"),
			rx_bytes   = ds.rx_bytes or 0,
			tx_bytes   = ds.tx_bytes or 0,
			rx_packets = ds.rx_packets or 0,
			tx_packets = ds.tx_packets or 0
		}
	end

	-- 6.12: netifd knows the device, the addresses (DHCP too), the gateway and the DNS
	local ok_d, dump = pcall(json.parse, exec_out("ubus call network.interface dump"))
	local live = (ok_d and type(dump) == "table" and type(dump.interface) == "table") and dump.interface or {}
	local out = {}
	for _, i in ipairs(live) do
		local dev = i.l3_device or i.device or "-"
		local ds = dev_stats[dev] or {}
		local v4 = type(i["ipv4-address"]) == "table" and i["ipv4-address"][1] or nil
		local gw
		for _, r in ipairs(type(i.route) == "table" and i.route or {}) do
			if (r.target == "0.0.0.0" or r.target == "::") and tonumber(r.mask) == 0 then gw = gw or r.nexthop end
		end
		local ports = {}
		local br = fs.dir(SYSROOT .. "/sys/class/net/" .. dev:gsub("%.%d+$", "") .. "/brif")
		if br then for p in br do if not p:match("^%.") then ports[#ports + 1] = wifi_slot(p) end end end
		table.sort(ports)
		local mask = "-"
		if v4 then
			local o, len = {}, tonumber(v4.mask) or 0
			for k = 1, 4 do o[k] = 256 - 2 ^ (8 - math.max(0, math.min(8, len - 8 * (k - 1)))) end
			mask = string.format("%d.%d.%d.%d", o[1], o[2], o[3], o[4])
		end
		out[#out + 1] = {
			name       = tostring(i.interface),
			device     = dev,
			up         = i.up == true,
			proto      = i.proto or "-",
			ipaddr     = v4 and v4.address or "-",
			netmask    = mask,
			gateway    = gw or "-",
			dns        = (type(i["dns-server"]) == "table" and #i["dns-server"] > 0) and table.concat(i["dns-server"], " ") or "-",
			macaddr    = sysread("/sys/class/net/" .. dev .. "/address") or "-",
			ifname     = #ports > 0 and table.concat(ports, " ") or dev,
			ipv6_addrs = v6_ifaddrs[dev] or {},
			rx_bytes   = ds.rx_bytes or 0,
			tx_bytes   = ds.tx_bytes or 0,
			rx_packets = ds.rx_packets or 0,
			tx_packets = ds.tx_packets or 0
		}
	end
	if #out > 0 then interfaces = out end

	-- /proc/net/route
	local routes = {}
	for line in (fs.readfile("/proc/net/route") or ""):gmatch("[^\n]+") do
		local ifn, dest, gw, fl, met, mask = line:match("^(%S+)%s+(%x+)%s+(%x+)%s+(%x+)%s+%d+%s+%d+%s+(%d+)%s+(%x+)")
		if ifn and dest ~= "Destination" then
			routes[#routes + 1] = {
				iface   = ifn,
				dest    = hex_to_ip(dest),
				gateway = hex_to_ip(gw),
				mask    = hex_to_ip(mask),
				flags   = fl,
				metric  = tonumber(met) or 0
			}
		end
	end

	-- /proc/net/ipv6_route
	local routes6 = {}
	for line in (fs.readfile("/proc/net/ipv6_route") or ""):gmatch("[^\n]+") do
		local dst_h, plen_h, _, _, gw_h, met_h, _, _, _, dev = line:match("^(%x+)%s+(%x+)%s+(%x+)%s+(%x+)%s+(%x+)%s+(%x+)%s+%x+%s+%x+%s+%x+%s+(%S+)")
		if dst_h and dev and #routes6 < 32 then
			local dst = O.P.hex32_to_ipv6(dst_h)
			local plen = tonumber(plen_h, 16) or 0
			local gw = O.P.hex32_to_ipv6(gw_h)
			if not (dev == "lo" and dst ~= "::1") then
				routes6[#routes6 + 1] = {
					iface   = dev,
					dest    = dst .. "/" .. plen,
					gateway = (gw == "::") and "-" or gw,
					metric  = tonumber(met_h, 16) or 0
				}
			end
		end
	end

	-- /proc/net/arp + passive L2 ARP + hostname map
	local arp, arp_ips, seen_mac, mac_to_ip4 = {}, {}, {}, {}
	for line in (fs.readfile("/proc/net/arp") or ""):gmatch("[^\n]+") do
		local ip, _, fl, mac, _, dev = line:match("^(%d+%.%d+%.%d+%.%d+)%s+(%S+)%s+(%S+)%s+(%x%x:%x%x:%x%x:%x%x:%x%x:%x%x)%s+(%S+)%s+(%S+)")
		if ip and mac and mac ~= "00:00:00:00:00:00" then
			local ml = mac:lower()
			seen_mac[ml] = true
			mac_to_ip4[ml] = ip
			arp_ips[#arp_ips + 1] = ip
			arp[#arp + 1] = {
				ip       = ip,
				mac      = ml,
				flags    = fl,
				device   = dev,
				hostname = "-"
			}
		end
	end
	for line in (fs.readfile("/tmp/i29_arp_learn.cache") or ""):gmatch("[^\n]+") do
		local mac, ip = line:match("^(%x%x:%x%x:%x%x:%x%x:%x%x:%x%x)|(%d+%.%d+%.%d+%.%d+)|")
		if mac and ip then
			local ml = mac:lower()
			if not seen_mac[ml] then
				seen_mac[ml] = true
				mac_to_ip4[ml] = ip
				arp_ips[#arp_ips + 1] = ip
				arp[#arp + 1] = { ip = ip, mac = ml, flags = "L2", device = "br-lan", hostname = "-" }
			end
		end
	end
	local hosts_map = ctx.resolve_hostnames(arp_ips)
	for _, a in ipairs(arp) do
		a.hostname = hosts_map[a.ip] or "-"
	end

	local neigh6 = ctx.read_ipv6_neighbors()
	for _, n6 in ipairs(neigh6) do
		local ip4 = mac_to_ip4[n6.mac]
		n6.hostname = (ip4 and hosts_map[ip4]) or "-"
	end

	-- /proc/net/nf_conntrack
	local ct_entries, ct_total = {}, 0
	for line in (fs.readfile("/proc/net/nf_conntrack") or ""):gmatch("[^\n]+") do
		ct_total = ct_total + 1
		if #ct_entries < 80 then
			local proto = line:match("^ipv%d+%s+%d+%s+(%S+)") or "-"
			local st = line:match("tcp%s+%d+%s+%d+%s+([A-Z_]+)") or (line:find("[ASSURED]", 1, true) and "ASSURED" or "-")
			local src = line:match("src=([%x%.:]+)") or "-"
			local dst = line:match("dst=([%x%.:]+)") or "-"
			local sp  = line:match("sport=(%d+)") or "-"
			local dp  = line:match("dport=(%d+)") or "-"
			local pk  = tonumber(line:match("packets=(%d+)")) or 0
			local by  = tonumber(line:match("bytes=(%d+)")) or 0
			ct_entries[#ct_entries + 1] = {
				proto = proto, state = st, src = src, sport = sp, dst = dst, dport = dp, packets = pk, bytes = by
			}
		end
	end
	local ct_max = tonumber(readfile("/proc/sys/net/netfilter/nf_conntrack_max") or "0") or 0

	-- Static /etc/hosts & DNS daemon state
	local static_hosts = {}
	for line in (fs.readfile("/etc/hosts") or ""):gmatch("[^\n]+") do
		local ip, nm = line:match("^%s*(%S+)%s+([^\r\n#]+)")
		if ip and nm and ip:sub(1, 1) ~= "#" then
			static_hosts[#static_hosts + 1] = { ip = ip, names = nm:gsub("%s+$", "") }
		end
	end
	local rcd_list = {}
	local rcd_it = fs.dir("/etc/rc.d")
	if rcd_it then for e in rcd_it do rcd_list[e] = true end end
	local function has_rc(svc)
		for k in pairs(rcd_list) do if k:match("^S%d+" .. svc .. "$") then return true end end
		return false
	end
	local lan_o = ifaces_map["lan"] or {}
	local dis_v6 = (readfile("/proc/sys/net/ipv6/conf/br-lan/disable_ipv6") == "1") or (lan_o.ipv6 == "0")
	local acc_ra = (readfile("/proc/sys/net/ipv6/conf/br-lan/accept_ra") or "1") ~= "0"
	-- setIpv6Config writes the interface lan6 on this system
	local l6 = ifaces_map["lan6"]
	lan_o = l6 or {}
	local v6_mode = (dis_v6 or not l6) and "disabled" or (l6.proto == "static" and "static" or "slaac")
	dis_v6 = (v6_mode == "disabled")

	return {
		interfaces   = interfaces,
		routes       = routes,
		routes6      = routes6,
		arp          = arp,
		neigh6       = neigh6,
		conntrack    = { total = ct_total, max = ct_max, entries = ct_entries },
		static_hosts = static_hosts,
		device_mode  = ctx.read_device_mode(),
		ipv6_config  = {
			mode      = v6_mode,
			enabled   = not dis_v6,
			accept_ra = acc_ra,
			ip6addr   = lan_o.ip6addr or "",
			ip6gw     = lan_o.ip6gw or ""
		},
		dns_services = {
			dnsmasq_available = (fs.access("/usr/sbin/dnsmasq") and true or false),
			dnsmasq_enabled = has_rc("dnsmasq"),
			doh_enabled     = has_rc("https-dns-proxy"),
			dnsmasq_running = (exec_out("pidof dnsmasq") ~= ""),
			doh_running     = (exec_out("pidof https-dns-proxy") ~= ""),
			upstream_dns    = (ifaces_map["lan"] and ifaces_map["lan"].dns) or "-",
			-- the DNS in use (DHCP), when none is set by hand
			live_dns        = (fs.readfile("/tmp/resolv.conf.d/resolv.conf.auto") or ""):match("nameserver%s+(%S+)")
		}
	}
end

return M
