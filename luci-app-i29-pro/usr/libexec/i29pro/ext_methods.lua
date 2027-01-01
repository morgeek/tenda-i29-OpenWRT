-- Extended settings, QoS, firmware upgrade & STA bridge RPC methods extracted from usr/libexec/rpcd/i29pro.
-- Lazy-loaded via O.load_mod("ext_methods") (0 new top-level locals).
local M = {}

local FW_UPLOAD = "/tmp/i29_fw_upload.bin"
local FW_APPLY = "/tmp/i29_fw_apply.bin"
local FW_LOG = "/tmp/i29_upgrade.log"

local function fw_board(readfile)
	return readfile("/tmp/sysinfo/board_name") or ""
end

local function fw_sha256(exec_out, p)
	return exec_out("sha256sum " .. p):match("^(%x+)") or ""
end

local function fw_sysupgrade_test(exec_out, p, flag)
	local out = exec_out("sysupgrade " .. (flag or "") .. "-T " .. p .. " 2>&1; echo \"i29rc=$?\"")
	local rc = tonumber(out:match("i29rc=(%d+)%s*$"))
	return rc == 0, (out:gsub("i29rc=%d+%s*$", ""):gsub("%s+$", ""))
end

local function fw_refusal(msg)
	if msg:find("no Wi-Fi firmware in this image", 1, true) then
		return "This image has no Wi-Fi firmware for the i29", "no_wifi"
	end
	return "sysupgrade refuses this image", nil
end

function M.getExtendedStatus(ctx)
	local readfile = ctx.readfile
	local exec_out = ctx.exec_out
	local unquote = ctx.unquote
	local O = ctx.O
	local read_guest_iso = ctx.read_guest_iso
	local ct_cnt = tonumber((readfile("/proc/sys/net/netfilter/nf_conntrack_count") or "0"):match("%d+")) or 0
	local ct_max = tonumber((readfile("/proc/sys/net/netfilter/nf_conntrack_max") or "0"):match("%d+")) or 0
	local conns = {}
	local cf = io.open("/proc/net/nf_conntrack", "r") or io.open("/proc/net/ip_conntrack", "r")
	if cf then
		for line in cf:lines() do
			if #conns >= 40 then break end
			local proto = line:match("^%S+%s+%d+%s+(%S+)") or ""
			local src = line:match("src=(%d+%.%d+%.%d+%.%d+)") or line:match("src=([%x:]+)") or "-"
			local dst = line:match("dst=(%d+%.%d+%.%d+%.%d+)") or line:match("dst=([%x:]+)") or "-"
			local dport = line:match("dport=(%d+)") or "-"
			local state = line:match("tcp%s+%d+%s+%d+%s+([A-Z_]+)") or (line:find("[ASSURED]", 1, true) and "ASSURED" or "-")
			conns[#conns + 1] = { proto = proto, src = src, dst = dst, dport = dport, state = state }
		end
		cf:close()
	end
	local mounts = {}
	local df_out = exec_out("df -k 2>/dev/null")
	for line in df_out:gmatch("[^\n]+") do
		local dev, total, used, avail, pct, mp = line:match("^(%S+)%s+(%d+)%s+(%d+)%s+(%d+)%s+(%S+)%s+(.+)$")
		if dev and total and mp and mp:sub(1, 1) == "/" then
			mounts[#mounts + 1] = {
				dev = dev, total_kb = tonumber(total) or 0,
				used_kb = tonumber(used) or 0, avail_kb = tonumber(avail) or 0,
				use_pct = pct, mount = mp
			}
		end
	end
	local du = exec_out("uci show dhcp.lan 2>/dev/null")
	local dhcp_pool = {
		enabled   = (unquote(du:match("dhcp%.lan%.ignore=([^\n]+)")) ~= "1"),
		start     = tonumber(unquote(du:match("dhcp%.lan%.start=([^\n]+)"))) or 100,
		limit     = tonumber(unquote(du:match("dhcp%.lan%.limit=([^\n]+)"))) or 150,
		leasetime = unquote(du:match("dhcp%.lan%.leasetime=([^\n]+)"))
	}
	if dhcp_pool.leasetime == "" then dhcp_pool.leasetime = "12h" end
	local wan_mac = unquote(exec_out("uci -q get network.wan.macaddr 2>/dev/null"):gsub("%s+$", ""))
	local fw_u = exec_out("uci show firewall 2>/dev/null")
	local pf_sections, pf_order = {}, {}
	for sec, key, val in fw_u:gmatch("firewall%.([^.=]+)%.([^=]+)=([^\n]+)") do
		if pf_sections[sec] then pf_sections[sec][key] = unquote(val) end
	end
	for sec in fw_u:gmatch("firewall%.([^.=]+)=redirect") do
		pf_sections[sec] = { section = sec }
		pf_order[#pf_order + 1] = sec
	end
	local pfs = {}
	for _, sec in ipairs(pf_order) do
		local e = pf_sections[sec]
		for key, val in fw_u:gmatch("firewall%." .. sec:gsub("%-", "%%-") .. "%.([^=]+)=([^\n]+)") do
			e[key] = unquote(val)
		end
		pfs[#pfs + 1] = {
			section   = sec,
			name      = e.name or sec,
			proto     = e.proto or "tcp",
			src_dport = tonumber(e.src_dport) or 0,
			dest_ip   = e.dest_ip or "",
			dest_port = tonumber(e.dest_port) or tonumber(e.src_dport) or 0
		}
	end
	local uplink = O.uplink_conf()
	local web_to = O.web_timeout()
	local lb_raw = readfile("/etc/i29pro_loadbal.conf") or ""
	local load_balance = {
		enabled         = (lb_raw:match("enabled=(%d)") == "1"),
		max_clients     = tonumber(lb_raw:match("max_clients=(%d+)")) or O.MAX_STA,
		kick_below_rssi = tonumber(lb_raw:match("kick_below_rssi=(%-?%d+)")) or -82
	}
	local snmp_raw = exec_out("uci show mini_snmpd 2>/dev/null")
	local snmp = {
		installed    = O.has_cmd("mini-snmpd"),
		enabled      = unquote(snmp_raw:match("mini_snmpd%.default%.enabled=([^\n]+)")) == "1",
		running      = exec_out("pidof mini-snmpd 2>/dev/null"):match("%d") ~= nil,
		description  = unquote(snmp_raw:match("mini_snmpd%.default%.description=([^\n]+)")),
		sys_location = unquote(snmp_raw:match("mini_snmpd%.default%.location=([^\n]+)")),
		ro_community = O.may_call(ctx.sid, "setSnmpConfig") and unquote(snmp_raw:match("mini_snmpd%.default%.community=([^\n]+)")) or nil
	}
	local sta_bridge = {
		wpa_supplicant = (exec_out("pidof wpa_supplicant 2>/dev/null"):gsub("%s+$", "") ~= ""),
		ssid           = unquote(exec_out("uci -q get wireless.i29sta.ssid 2>/dev/null"):gsub("%s+$", "")),
		enabled        = (unquote(exec_out("uci -q get wireless.i29sta.disabled 2>/dev/null"):gsub("%s+$", "")) == "0")
	}
	return {
		conntrack_count = ct_cnt,
		conntrack_max   = ct_max,
		conntrack       = conns,
		mounts          = mounts,
		dhcp_pool       = dhcp_pool,
		wan_mac         = wan_mac,
		port_forwards   = pfs,
		guest_iso       = read_guest_iso(),
		uplink          = uplink,
		web_timeout_s   = web_to,
		load_balance    = load_balance,
		snmp            = snmp,
		sta_bridge      = sta_bridge,
		lan_ports       = O.lan_ports(),
		tx_frames       = (function()
			local d = readfile("/sys/bus/pci/devices/0000:01:00.0/dc_diag") or ""
			local p, h, f, b, l = d:match("tx_frames param=(%d+) told=%d+ held=(%d+) free=(%d+) back=(%d+) lost=(%d+)")
			if not p then return nil end
			return { param = tonumber(p), held = tonumber(h), free = tonumber(f), back = tonumber(b), lost = tonumber(l) }
		end)() or nil
	}
end

function M.setDhcpPool(args, ctx)
	local O = ctx.O
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	if not O.router_on() then return { ok = false, error = O.NOT_ON_AP } end
	local en = (args.enabled ~= false) and "0" or "1"
	local st = math.floor(tonumber(args.start) or 100)
	local lm = math.floor(tonumber(args.limit) or 150)
	local lt = tostring(args.leasetime or "12h"):gsub("^%s+", ""):gsub("%s+$", "")
	if st < 1 or st > 253 then return { ok = false, error = "Invalid DHCP start (1-253)" } end
	if lm < 1 or lm > 254 then return { ok = false, error = "Invalid DHCP limit (1-254)" } end
	if not lt:match("^%d+[smhd]$") then return { ok = false, error = "Invalid lease time (e.g. 12h, 24h, 60m)" } end
	do_config_guard("arm")
	exec_out(string.format(
		"uci set dhcp.lan.ignore='%s' && uci set dhcp.lan.start='%d' && uci set dhcp.lan.limit='%d' && uci set dhcp.lan.leasetime='%s' && uci commit dhcp",
		en, st, lm, lt
	))
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin /etc/init.d/dnsmasq restart >/dev/null 2>&1 </dev/null &")
	return { ok = true, enabled = (en == "0"), start = st, limit = lm, leasetime = lt, guard_armed = true }
end

function M.managePortForward(args, ctx)
	local O = ctx.O
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	if not O.router_on() and args.action == "add" then return { ok = false, error = O.NOT_ON_AP } end
	local act = tostring(args.action or "")
	if act == "add" then
		local nm = tostring(args.name or "pf"):gsub("[^%w_%-]", "")
		if #nm < 1 then nm = "pf" end
		local proto = tostring(args.proto or "tcp")
		if proto ~= "tcp" and proto ~= "udp" and proto ~= "tcp udp" then
			return { ok = false, error = "Invalid proto (tcp, udp, or tcp udp)" }
		end
		local sdp = math.floor(tonumber(args.src_dport) or 0)
		local dpt = math.floor(tonumber(args.dest_port) or sdp)
		local dip = tostring(args.dest_ip or ""):gsub("^%s+", ""):gsub("%s+$", "")
		if sdp < 1 or sdp > 65535 or dpt < 1 or dpt > 65535 then
			return { ok = false, error = "Invalid port (1-65535)" }
		end
		if not O.V.valid_host_ipv4(dip) then
			return { ok = false, error = "Invalid destination IPv4 address" }
		end
		local sec = "i29pf_" .. sdp .. "_" .. proto:gsub("%s+", "")
		do_config_guard("arm")
		exec_out(string.format(
			"uci set firewall.%s=redirect && uci set firewall.%s.name='%s' && uci set firewall.%s.src='wan' && uci set firewall.%s.dest='lan' && " ..
			"uci set firewall.%s.target='DNAT' && uci set firewall.%s.proto='%s' && uci set firewall.%s.src_dport='%d' && " ..
			"uci set firewall.%s.dest_ip='%s' && uci set firewall.%s.dest_port='%d' && uci commit firewall",
			sec, sec, nm, sec, sec, sec, sec, proto, sec, sdp, sec, dip, sec, dpt
		))
		os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin /etc/init.d/firewall restart >/dev/null 2>&1 </dev/null &")
		return { ok = true, section = sec, guard_armed = true }
	elseif act == "delete" then
		local sec = tostring(args.section or "")
		if not sec:match("^[%w_]+$") then
			return { ok = false, error = "Invalid firewall redirect section" }
		end
		-- Only a port forward: never a zone, a default or a rule (anonymous cfgXXXXXX sections match the pattern above)
		if (exec_out(string.format("uci -q get firewall.%s", sec)):gsub("%s+$", "")) ~= "redirect" then
			return { ok = false, error = "Not a port forward: " .. sec }
		end
		do_config_guard("arm")
		exec_out(string.format("uci -q delete firewall.%s && uci commit firewall", sec))
		os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin /etc/init.d/firewall restart >/dev/null 2>&1 </dev/null &")
		return { ok = true, deleted = sec, guard_armed = true }
	end
	return { ok = false, error = "Invalid action (expected add or delete)" }
end

function M.setWanMacClone(args, ctx)
	local O = ctx.O
	local backup_once = ctx.backup_once
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	if not O.router_on() then return { ok = false, error = O.NOT_ON_AP } end
	local mac = tostring(args.mac or ""):gsub("^%s+", ""):gsub("%s+$", ""):lower()
	if mac ~= "" and not O.V.valid_mac(mac) then
		return { ok = false, error = "Invalid MAC address (AA:BB:CC:DD:EE:FF)" }
	end
	backup_once("network")
	do_config_guard("arm")
	if mac == "" then
		exec_out("uci -q delete network.wan.macaddr || true; uci commit network")
	else
		exec_out(string.format("uci set network.wan.macaddr='%s' && uci commit network", mac))
	end
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin sh -c '(ifup wan >/dev/null 2>&1 || true)' </dev/null &")
	return { ok = true, mac = mac, guard_armed = true }
end

function M.setLanPortSpeed(args, ctx)
	local O = ctx.O
	local backup_once = ctx.backup_once
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	local shq = ctx.shq
	local iface = tostring(args.iface or "")
	local mode = tostring(args.mode or "auto")
	if iface ~= "lan0" and iface ~= "lan1" then return { ok = false, error = "Invalid socket (lan0 or lan1)" } end
	local m = O.LAN_MODES[mode]
	if not m and mode ~= "auto" then return { ok = false, error = "Invalid speed mode" } end
	backup_once("network")
	do_config_guard("arm")
	local sec = O.port_section(iface)
	local cmds = {}
	if not sec then
		sec = "i29port_" .. iface
		cmds[#cmds + 1] = string.format("uci set network.%s=device && uci set network.%s.name='%s'", sec, sec, iface)
	end
	-- "auto" keeps autoneg=1 without a speed: netifd then announces every speed again
	cmds[#cmds + 1] = string.format("uci set network.%s.autoneg='1'", sec)
	for i, o in ipairs({ "speed", "duplex" }) do
		cmds[#cmds + 1] = m and string.format("uci set network.%s.%s='%d'", sec, o, m[i])
			or string.format("{ uci -q delete network.%s.%s || true; }", sec, o)
	end
	cmds[#cmds + 1] = "uci commit network"
	exec_out("sh -c " .. shq(table.concat(cmds, " && ")))
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin sh -c '(sleep 1; /etc/init.d/network reload) >/dev/null 2>&1 </dev/null &' ")
	return { ok = true, iface = iface, mode = mode, guard_armed = true }
end

function M.factoryReset(args, ctx)
	local fs = ctx.fs
	if tostring(args.confirm or "") ~= "RESET_FACTORY" then
		return { ok = false, error = "Confirmation string RESET_FACTORY required" }
	end
	-- The copy of the settings outside /overlay (6.12) holds the passwords and keys too: it goes first
	local kept
	if fs.access("/usr/sbin/i29-cfgbackup") then
		local rc = os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin i29-cfgbackup forget >/dev/null 2>&1")
		kept = (rc ~= 0 and rc ~= true) or nil
	end
	-- firstboot alone deletes the files, but what they held stays in the flash
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin sh -c '(sleep 2; if command -v i29-factory-reset; then i29-factory-reset yes; else firstboot -y && reboot; fi) >/dev/null 2>&1 </dev/null &' ")
	return { ok = true, scheduled = true, copy_kept = kept }
end

function M.setSettingsCopy(args, ctx)
	local act = tostring(args.action or "")
	if act ~= "retry" and act ~= "keep" then return { ok = false, error = "Invalid action" } end
	if not ctx.fs.access("/usr/sbin/i29-cfgbackup") then return { ok = false, error = "no settings backup on this image" } end
	local rc = os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin i29-cfgbackup " .. act .. " >/dev/null 2>&1")
	return { ok = rc == 0 or rc == true, reboot = act == "retry" or nil }
end

-- Speed limits (W32), /etc/i29pro_qos.conf: "radio0_1=down,up,dev_down,dev_up" in kb/s, 0 = none. The first two are for a network as a
-- whole, the others for each of its devices. cake holds "down" and shares it between the devices. The others are nftables rules on
-- the Wi-Fi interface, never on the bridge nor on a socket, where they would stop right_auto: what goes over is dropped, and the
-- sender slows down. Both die with the interface (Wi-Fi reload, reboot): reapply_rates() puts them back.
local RATES = { "down", "up", "dev_down", "dev_up" }

local function read_rates(ctx)
	local raw, nets = "\n" .. (ctx.readfile("/" .. ctx.O.QOS) or ""), {}
	for sec, d, u, dd, du in raw:gmatch("\n(radio[01]_%d)=(%d+),(%d+),(%d+),(%d+)") do
		nets[sec] = { down = tonumber(d), up = tonumber(u), dev_down = tonumber(dd), dev_up = tonumber(du) }
	end
	-- Written before T265: one limit, for the main network of a band
	local old = raw:find("\nenabled=1", 1, true) and ({ ["wlan0.1"] = "radio0_0", ["wlan2.1"] = "radio1_0" })[raw:match("\niface=([^\n]+)") or ""]
	if old then nets[old] = { down = tonumber(raw:match("\ndown_kbps=(%d+)")) or 0, up = 0, dev_down = 0, dev_up = 0 } end
	return nets
end

local function save_rates(nets, ctx)
	local lines = {}
	for sec, n in pairs(nets) do
		if n.down + n.up + n.dev_down + n.dev_up > 0 then
			lines[#lines + 1] = string.format("%s=%d,%d,%d,%d\n", sec, n.down, n.up, n.dev_down, n.dev_up)
		end
	end
	table.sort(lines)
	ctx.writefile_atomic("/" .. ctx.O.QOS, table.concat(lines), 600)
end

-- What the kernel runs: the limit of cake on each Wi-Fi interface, in kb/s, and the interface of the rules of each network.
-- tbl: there is a table, even an empty one
local function live_rates(ctx)
	local live, unit = { cake = {}, rules = {} }, { [""] = 0.001, K = 1, M = 1000, G = 1000000 }
	for dev, v, u in ctx.exec_out("tc qdisc show"):gmatch("qdisc cake [^\n]-dev (%S+) root[^\n]-bandwidth (%d+)(%a-)bit") do
		if ctx.wifi().slot[dev] then live.cake[dev] = tonumber(v) * (unit[u] or 0) end
	end
	local out = ctx.exec_out("nft list table netdev i29_rates")
	live.tbl = out ~= ""
	for sec, dev in out:gmatch('chain %l+_net_(radio[01]_%d) {%s+type filter hook %l+ device[^"\n]*"([^"\n]+)"') do live.rules[sec] = dev end
	return live
end

-- true: the kernel does what is asked for; false: it does not; nil: this network is not on the air
local function rate_state(sec, n, live, ctx)
	local dev = ctx.wifi().real[ctx.slot[sec]]
	if not dev or not dev:match("^[%w%._%-]+$") or not ctx.fs.access(ctx.SYSROOT .. "/sys/class/net/" .. dev) then return nil end
	return (live.cake[dev] or 0) == n.down and live.rules[sec] == (n.up + n.dev_down + n.dev_up > 0 and dev or nil), dev
end

-- A tenth of a second may go through at once, 128 kB at least: the kernel groups frames up to 64 kB, and TCP needs more than one
local function over(kbps)
	return string.format("limit rate over %d bytes/second burst %d bytes", kbps * 125, math.max(131072, math.floor(kbps * 12.5)))
end

local function chain(lines, sec, dev, way, device, network)
	if device + network == 0 then return end
	local hook, addr = way == "up" and "ingress" or "egress", way == "up" and "saddr" or "daddr"
	if device > 0 then lines[#lines + 1] = string.format("\tset %s_%s { type ether_addr; flags dynamic,timeout; timeout 1m; size 256; }", way, sec) end
	lines[#lines + 1] = string.format("\tchain %s_net_%s {", way, sec)
	lines[#lines + 1] = string.format('\t\ttype filter hook %s device "%s" priority 10; policy accept;', hook, dev)
	lines[#lines + 1] = "\t\tether type { arp, 0x888e } accept"
	if way == "down" then lines[#lines + 1] = "\t\tether daddr & 01:00:00:00:00:00 == 01:00:00:00:00:00 accept" end
	if device > 0 then lines[#lines + 1] = string.format("\t\tupdate @%s_%s { ether %s %s } drop", way, sec, addr, over(device)) end
	if network > 0 then lines[#lines + 1] = "\t\t" .. over(network) .. " drop" end
	lines[#lines + 1] = "\t}"
end

local function apply_rates(nets, ctx)
	local live, lines = live_rates(ctx), { "table netdev i29_rates", "delete table netdev i29_rates", "table netdev i29_rates {" }
	local kept = {}
	for sec, n in pairs(nets) do
		local state, dev = rate_state(sec, n, live, ctx)
		if state ~= nil then
			if n.down > 0 then
				kept[dev] = true
				ctx.exec_out(string.format("tc qdisc replace dev %s root cake bandwidth %dkbit besteffort dual-dsthost", dev, n.down))
			end
			chain(lines, sec, dev, "up", n.dev_up, n.up)
			chain(lines, sec, dev, "down", n.dev_down, 0)
		end
	end
	for dev in pairs(live.cake) do
		if not kept[dev] then ctx.exec_out("tc qdisc del dev " .. dev .. " root") end
	end
	if #lines > 3 then
		lines[#lines + 1] = "}"
	else
		lines[3] = nil
		if not live.tbl then return true end
	end
	return ctx.O.nft_load(lines)
end

-- Every network, not only the ones with a limit: phy0-ap0 stays when the main network is switched off, with the limits it had, and
-- belongs to the next one
function M.reapply_rates(ctx)
	local nets, live, none = read_rates(ctx), live_rates(ctx), { down = 0, up = 0, dev_down = 0, dev_up = 0 }
	for sec in pairs(ctx.slot) do
		local state = rate_state(sec, nets[sec] or none, live, ctx)
		if state == false or state == nil and live.rules[sec] then return apply_rates(nets, ctx) end
	end
end

-- With its network, when the owner removes it
function M.forget_rates(sec, ctx)
	local nets = read_rates(ctx)
	if nets[sec] then
		nets[sec] = nil
		save_rates(nets, ctx)
		apply_rates(nets, ctx)
	end
end

function M.getQosConfig(ctx)
	local nets, live, res = read_rates(ctx), live_rates(ctx), {}
	for sec, n in pairs(nets) do
		local state = rate_state(sec, n, live, ctx)
		res[sec] = { down_kbps = n.down, up_kbps = n.up, dev_down_kbps = n.dev_down, dev_up_kbps = n.dev_up, on_air = state ~= nil, live = state == true }
	end
	return { ok = true, nets = res }
end

function M.setQosConfig(args, ctx)
	local O, sec, n = ctx.O, tostring(args.section or ""), {}
	if not O.has_net(sec) then return { ok = false, error = "Invalid SSID section" } end
	for _, k in ipairs(RATES) do
		local v = tonumber(args[k .. "_kbps"] or 0)
		if not v or v ~= math.floor(v) or v ~= 0 and (v < 500 or v > 1000000) then
			return { ok = false, error = "Invalid rate (500-1000000 kb/s, 0 = no limit)" }
		end
		n[k] = v
	end
	local nets = read_rates(ctx)
	nets[sec] = n
	save_rates(nets, ctx)
	local ok = apply_rates(nets, ctx)
	local state = rate_state(sec, n, live_rates(ctx), ctx)
	if not ok or state == false then return { ok = false, section = sec, error = "Saved, but the kernel refused this limit" } end
	return { ok = true, section = sec, on_air = state ~= nil, live = state == true }
end

function M.checkFirmwareImage(args, ctx)
	local O = ctx.O
	local fs = ctx.fs
	local readfile = ctx.readfile
	local exec_out = ctx.exec_out
	local p = tostring(args.path or FW_UPLOAD)
	if p ~= FW_UPLOAD then
		return { ok = false, error = "Only " .. FW_UPLOAD .. " is allowed" }
	end
	if fs.stat(O.FW_LOCK) then
		return { ok = false, error = "Firmware upgrade already in progress" }
	end
	local board = fw_board(readfile)
	if board ~= "tenda,i29-guard" then
		return { ok = false, board = board, error = "Firmware from /pro/ only on the Linux 6.12 image with the boot guard; on Tenda's system use its own web upgrade" }
	end
	local ok_reg, st = O.fw_is_reg_nosym(p)
	if not ok_reg then
		return { ok = false, error = "Firmware image not found at " .. FW_UPLOAD }
	end
	if st.size < 4194304 or st.size > 16777216 then
		return { ok = false, error = "Invalid firmware size (expected 4-16 MiB)" }
	end
	local passed, msg = fw_sysupgrade_test(exec_out, p)
	local err, reason
	if not passed then err, reason = fw_refusal(msg) end
	return {
		ok             = passed,
		error          = err,
		reason         = reason,
		size           = st.size,
		sha256         = fw_sha256(exec_out, p),
		board          = board,
		sysupgrade_msg = msg
	}
end

function M.applyFirmwareUpgrade(args, ctx)
	local O = ctx.O
	local fs = ctx.fs
	local readfile = ctx.readfile
	local exec_out = ctx.exec_out
	if tostring(args.confirm or "") ~= "FLASH_FIRMWARE" then
		return { ok = false, error = "Confirmation string FLASH_FIRMWARE required" }
	end
	local p = tostring(args.path or FW_UPLOAD)
	if p ~= FW_UPLOAD then
		return { ok = false, error = "Only " .. FW_UPLOAD .. " is allowed" }
	end
	if fw_board(readfile) ~= "tenda,i29-guard" then
		return { ok = false, error = "Firmware from /pro/ only on the Linux 6.12 image with the boot guard; on Tenda's system use its own web upgrade" }
	end
	if fs.stat(O.FW_LOCK) then
		return { ok = false, error = "Firmware upgrade already in progress" }
	end
	local want = tostring(args.sha256 or ""):lower()
	if not want:match("^" .. string.rep("%x", 64) .. "$") then
		return { ok = false, error = "Check the image first: its SHA-256 is required" }
	end
	local mem_kb = O.fw_mem_avail_kb()
	if mem_kb and mem_kb < 12288 then
		return { ok = false, error = "Not enough MemAvailable for safe sysupgrade (need >= 12 MiB free after upload)" }
	end
	local ok_reg, st = O.fw_is_reg_nosym(p)
	if not ok_reg or st.size < 4194304 or st.size > 16777216 then
		return { ok = false, error = "Valid firmware image missing at " .. FW_UPLOAD }
	end
	-- Refuse if boot guard state tool exists but cannot read bootstate.
	if fs.access("/usr/sbin/i29-state") then
		local brc = os.execute("/usr/sbin/i29-state status >/dev/null 2>&1")
		if brc ~= 0 and brc ~= true then
			return { ok = false, error = "Boot guard state unreadable: refusing flash" }
		end
	end
	-- Atomic exclusive upgrade lock (prevents double-click / parallel sysupgrade).
	local lrc = os.execute("sh -c 'set -C; : > " .. O.FW_LOCK .. "' 2>/dev/null")
	if lrc ~= 0 and lrc ~= true then
		return { ok = false, error = "Firmware upgrade already in progress" }
	end
	fs.remove(FW_APPLY)
	if not os.rename(p, FW_APPLY) then
		fs.remove(O.FW_LOCK)
		return { ok = false, error = "Could not set the image aside" }
	end
	if fw_sha256(exec_out, FW_APPLY) ~= want then
		fs.remove(FW_APPLY)
		fs.remove(O.FW_LOCK)
		return { ok = false, error = "The image changed since it was checked: upload and check it again" }
	end
	-- With the options of the upgrade itself: Wi-Fi files kept with the settings do not count when the settings are dropped
	local flag = (args.keep_config == false) and "-n " or ""
	local passed, msg = fw_sysupgrade_test(exec_out, FW_APPLY, flag)
	if not passed then
		fs.remove(FW_APPLY)
		fs.remove(O.FW_LOCK)
		local err, reason = fw_refusal(msg)
		return { ok = false, error = err, reason = reason, sysupgrade_msg = msg }
	end
	-- Snapshot settings outside /overlay before flashing (best effort, never blocks upgrade if partition missing).
	if fs.access("/usr/sbin/i29-cfgbackup") then
		os.execute("/usr/sbin/i29-cfgbackup save >/dev/null 2>&1")
	end
	os.execute(string.format("logger -t i29-upgrade 'starting sysupgrade sha256=%s keep_config=%s'; sync", want, tostring(args.keep_config ~= false)))
	-- If it stops, the i29 goes on as before: the memory of the image is free again, and getFirmwareUpgrade says why. The lock
	-- goes last: without it the rest is there. Nothing of it holds the output of this call: rpcd answers the page when that closes.
	-- sysupgrade ends with an error when all goes well too: procd, which it has asked, becomes "upgraded" instead of answering.
	-- The image must then stay: it is read later, once the programs are stopped (T267)
	os.execute(string.format("PATH=/usr/sbin:/usr/bin:/sbin:/bin sh -c '(sleep 2; sysupgrade %s%s >%s 2>&1 || { rc=$?; sleep 1; grep -qx upgraded %s/1/comm && exit; " ..
		"logger -t i29-upgrade \"sysupgrade stopped with code $rc\"; echo \"i29rc=$rc\" >>%s; rm -f %s; rm -f %s; }) </dev/null >/dev/null 2>&1 &' ",
		flag, FW_APPLY, FW_LOG, os.getenv("I29_PROC") or "/proc", FW_LOG, FW_APPLY, O.FW_LOCK))
	return { ok = true, scheduled = true, sha256 = want, keep_config = (args.keep_config ~= false) }
end

-- What became of the upgrade that applyFirmwareUpgrade has started. One that works answers nothing: the i29 restarts
function M.getFirmwareUpgrade(ctx)
	if ctx.fs.stat(ctx.O.FW_LOCK) then return { ok = true, running = true, failed = false } end
	local out = ctx.readfile(FW_LOG) or ""
	local text, rc = out:match("^(.-)%s*i29rc=(%d+)%s*$")
	return { ok = true, running = false, failed = rc ~= nil, code = tonumber(rc), sysupgrade_msg = text and text:sub(-1500) }
end

function M.setUplinkWatchdog(args, ctx)
	local O = ctx.O
	local fs = ctx.fs
	local writefile_atomic = ctx.writefile_atomic
	local en = (args.enabled == true)
	local ip1 = tostring(args.ip1 or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local ip2 = tostring(args.ip2 or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local iv = math.floor(tonumber(args.interval_s) or 60)
	local act = tostring(args.action or "alert")
	if act ~= "alert" and act ~= "wifi_off" and act ~= "reboot" then
		return { ok = false, error = "Invalid action (expected 'alert', 'wifi_off' or 'reboot')" }
	end
	local fa = math.floor(tonumber(args.fails_before_action) or 3)
	if fa < 2 then fa = 2 elseif fa > 10 then fa = 10 end
	if en and not O.V.valid_ipv4(ip1) then return { ok = false, error = "Invalid target IPv4 1" } end
	if ip1 ~= "" and not O.V.valid_ipv4(ip1) then return { ok = false, error = "Invalid target IPv4 1" } end
	if ip2 ~= "" and not O.V.valid_ipv4(ip2) then return { ok = false, error = "Invalid target IPv4 2" } end
	if iv < 60 then iv = 60 elseif iv > 3600 then iv = 3600 end	-- checked from cron, every minute at most
	if en and act ~= "alert" then	-- F8: an address that never answers would leave the house without Wi-Fi, or restart the i29
		local some = false
		for _, ip in ipairs({ ip1, ip2 }) do
			some = some or (ip ~= "" and ctx.exec_out("ping -c 2 -W 2 '" .. ip .. "' >/dev/null 2>&1 && echo yes"):match("yes") ~= nil)
		end
		if not some then return { ok = false, error = "No answer from these addresses now: nothing was changed" } end
	end
	writefile_atomic("/etc/i29pro_uplink.conf",
		string.format("enabled=%d\nip1=%s\nip2=%s\ninterval_s=%d\naction=%s\nfails_before_action=%d\n",
			en and 1 or 0, ip1, ip2, iv, act, fa), 600)
	-- Not "wifi_off": the health guard reads it within the minute, and switches on again the Wi-Fi that it holds off
	for _, f in ipairs({ "state", "fails", "alert", "seen" }) do fs.remove("/tmp/i29_uplink." .. f) end
	fs.remove("/etc/i29_uplink_reboots")
	return { ok = true, enabled = en, ip1 = ip1, ip2 = ip2, interval_s = iv, action = act, fails_before_action = fa }
end

function M.setWebTimeout(args, ctx)
	local writefile_atomic = ctx.writefile_atomic
	local exec_out = ctx.exec_out
	local to = math.floor(tonumber(args.timeout_s) or 0)
	if to ~= 0 and (to < 60 or to > 86400) then return { ok = false, error = "Invalid timeout (0 = never, or 60-86400 s)" } end
	if not writefile_atomic("/etc/i29pro_webtimeout", to .. "\n", 644) then
		return { ok = false, error = "Failed to write /etc/i29pro_webtimeout" }
	end
	if (tonumber((exec_out("uci -q get rpcd.@rpcd[0].timeout"):gsub("%s+$", ""))) or 0) > 600 then
		exec_out("uci set rpcd.@rpcd[0].timeout='30' && uci commit rpcd")
	end
	return { ok = true, timeout_s = to }
end

function M.setRadiusSsid(args, ctx)
	local O = ctx.O
	local backup_once = ctx.backup_once
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	local band = tostring(args.band or "")
	local sec = (band == "5g") and "radio1_0" or ((band == "24g") and "radio0_0" or nil)
	if not sec then return { ok = false, error = "Invalid band (expected '24g' or '5g')" } end
	local srv = tostring(args.auth_server or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local port = math.floor(tonumber(args.auth_port) or 1812)
	local secret = tostring(args.auth_secret or "")
	if not O.V.valid_ipv4(srv) then return { ok = false, error = "Invalid RADIUS IPv4 address" } end
	if port < 1 or port > 65535 then return { ok = false, error = "Invalid RADIUS port (1-65535)" } end
	if #secret < 1 or #secret > 64 or secret:match("['\r\n%z`$\\]") then
		return { ok = false, error = "Invalid RADIUS shared secret (1-64 chars)" }
	end
	if not O.caps().radius then
		return { ok = false, error = "This hostapd was built without WPA-Enterprise" }
	end
	backup_once("wireless")
	do_config_guard("arm")
	-- After WPA3 alone, which wants protected management frames: a client of WPA2 may not have them
	if exec_out("uci -q get wireless." .. sec .. ".ieee80211w"):gsub("%s+", "") == "2" then exec_out("uci set wireless." .. sec .. ".ieee80211w='1'") end
	exec_out(string.format(
		"uci set wireless.%s.encryption='wpa2' && uci set wireless.%s.ieee8021x='1' && " ..
		"uci set wireless.%s.auth_server='%s' && uci set wireless.%s.auth_port='%d' && " ..
		"uci set wireless.%s.auth_secret='%s' && uci commit wireless",
		sec, sec, sec, srv, sec, port, sec, secret
	))
	ctx.fs.remove("/tmp/i29_slow.json")	-- the page shows it at once
	O.wifi_reload()
	return { ok = true, band = band, auth_server = srv, auth_port = port, guard_armed = true }
end

function M.setLoadBalance(args, ctx)
	local O = ctx.O
	local fs = ctx.fs
	local writefile_atomic = ctx.writefile_atomic
	local exec_out = ctx.exec_out
	local backup_once = ctx.backup_once
	local do_config_guard = ctx.do_config_guard
	local shq = ctx.shq
	local en = (args.enabled == true)
	local mc = math.floor(tonumber(args.max_clients) or O.MAX_STA)
	local rssi = math.floor(tonumber(args.kick_below_rssi) or -82)
	local top = O.MAX_STA
	if mc < 1 or mc > top then return { ok = false, error = "Invalid max_clients (1-" .. top .. ")" } end
	if rssi < -95 or rssi > -50 then return { ok = false, error = "Invalid RSSI threshold (-95 to -50 dBm)" } end
	writefile_atomic("/etc/i29pro_loadbal.conf", string.format("enabled=%d\nmax_clients=%d\nkick_below_rssi=%d\n", en and 1 or 0, mc, rssi), 600)
	fs.remove("/tmp/i29_weak.txt")
	fs.remove("/tmp/i29_weak.sent")
	local want = en and mc or O.MAX_STA
	local w = exec_out("uci show wireless")
	local cmds = {}
	for _, sec in ipairs({ "radio0_0", "radio1_0" }) do
		local cur = tonumber((w:match("wireless%." .. sec .. "%.maxassoc='?(%d+)'?"))) or O.MAX_STA
		if cur ~= want and w:find("wireless." .. sec .. "=", 1, true) then
			cmds[#cmds + 1] = string.format("uci set wireless.%s.maxassoc='%d'", sec, want)
		end
	end
	if #cmds > 0 then
		backup_once("wireless")
		do_config_guard("arm")
		exec_out("sh -c " .. shq(table.concat(cmds, " && ") .. " && uci commit wireless"))
		fs.remove("/tmp/i29_slow.json")
		O.wifi_reload()
		return { ok = true, enabled = en, max_clients = mc, kick_below_rssi = rssi, guard_armed = true }
	end
	return { ok = true, enabled = en, max_clients = mc, kick_below_rssi = rssi }
end

-- SNMP, read only, from the network "lan" only (/etc/init.d/mini_snmpd). The community goes in clear on the network, and anyone who has
-- it reads the traffic of the i29: none is proposed, and the two that every program tries first are refused.
function M.setSnmpConfig(args, ctx)
	local O, exec_out = ctx.O, ctx.exec_out
	local en = (args.enabled == true)
	local function text(v) return (tostring(v or ""):gsub("[^%w%-%._ ]", ""):sub(1, 64)) end
	local comm = tostring(args.ro_community or "")
	if en and not O.caps().snmp then return { ok = false, installed = O.has_cmd("mini-snmpd"), error = "SNMP is not available on this image" } end
	if (en or comm ~= "") and (#comm < 8 or #comm > 32 or comm:find("[^%w_%-]")) then
		return { ok = false, error = "Choose a community: 8 to 32 letters, digits, - or _" }
	end
	local cmds = { "{ uci -q get mini_snmpd.default >/dev/null || { touch /etc/config/mini_snmpd && uci set mini_snmpd.default=mini_snmpd; }; }" }
	for _, o in ipairs({ { "enabled", en and "1" or "0" }, { "description", text(args.description) }, { "location", text(args.sys_location) }, { "community", comm } }) do
		cmds[#cmds + 1] = "uci set mini_snmpd.default." .. o[1] .. "=" .. ctx.shq(o[2])
	end
	exec_out("sh -c " .. ctx.shq(table.concat(cmds, " && ") .. " && uci commit mini_snmpd"))
	ctx.fs.remove("/tmp/i29_slow.json")
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin /etc/init.d/mini_snmpd reload >/dev/null 2>&1 </dev/null &")
	return { ok = true, installed = true, enabled = en, description = text(args.description), sys_location = text(args.sys_location), ro_community = comm }
end

function M.setStaBridge(args, ctx)
	local O = ctx.O
	local exec_out = ctx.exec_out
	local backup_once = ctx.backup_once
	local do_config_guard = ctx.do_config_guard
	local en = (args.enabled == true)
	local band = tostring(args.band or "5g")
	local dev = (band == "5g") and "radio1" or ((band == "24g") and "radio0" or nil)
	if not dev then return { ok = false, error = "Invalid band (expected '24g' or '5g')" } end
	local ssid = tostring(args.ssid or ""):gsub("['\r\n%z`$\\]", ""):sub(1, 32)
	local key = tostring(args.key or "")
	if key ~= "" and (#key < 8 or #key > 63 or key:match("['\r\n%z`$\\]")) then
		return { ok = false, error = "Invalid passphrase (8-63 chars)" }
	end
	local has_wpa = (exec_out("which wpa_supplicant 2>/dev/null"):gsub("%s+$", "") ~= "")
	if en and not has_wpa then
		return { ok = false, wpa_supplicant = false, error = "wpa_supplicant not installed (required for STA/bridge client mode)" }
	end
	if en and not O.caps().sta_bridge then
		return { ok = false, error = "Client mode is not offered: it was never proven with this Wi-Fi driver" }
	end
	if en and ssid == "" then return { ok = false, error = "SSID required when enabled" } end
	backup_once("wireless")
	do_config_guard("arm")
	if en then
		exec_out(string.format(
			"uci set wireless.i29sta=wifi-iface && uci set wireless.i29sta.device='%s' && uci set wireless.i29sta.mode='sta' && " ..
			"uci set wireless.i29sta.network='lan' && uci set wireless.i29sta.ssid='%s' && uci set wireless.i29sta.disabled='0' && " ..
			"%suci commit wireless",
			dev, ssid, key ~= "" and string.format("uci set wireless.i29sta.encryption='psk2' && uci set wireless.i29sta.key='%s' && ", key) or ""
		))
	else
		exec_out("uci -q set wireless.i29sta.disabled='1' || true; uci commit wireless")
	end
	if has_wpa then
		O.wifi_reload()
	end
	return { ok = true, wpa_supplicant = has_wpa, enabled = en, band = band, ssid = ssid, guard_armed = true }
end

return M
