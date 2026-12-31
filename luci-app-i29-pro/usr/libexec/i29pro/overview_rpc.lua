-- getSystemOverview and getHardwareOverview RPC implementations extracted from
-- usr/libexec/rpcd/i29pro. Lazy-loaded with a small ctx table (0 new top-level locals).
local M = {}

function M.system_overview(ctx)
	local fs, json, O = ctx.fs, ctx.json, ctx.O
	local exec_out, readfile, unquote = ctx.exec_out, ctx.readfile, ctx.unquote

	local sys_uci = exec_out("uci show system")
	local hostname = unquote(sys_uci:match("system%.@system%[0%]%.hostname=([^\n]+)"))
	local timezone = unquote(sys_uci:match("system%.@system%[0%]%.timezone=([^\n]+)"))
	local log_size  = tonumber(unquote(sys_uci:match("system%.@system%[0%]%.log_size=([^\n]+)"))) or 64
	local log_ip    = unquote(sys_uci:match("system%.@system%[0%]%.log_ip=([^\n]+)"))
	local log_port  = tonumber(unquote(sys_uci:match("system%.@system%[0%]%.log_port=([^\n]+)"))) or 514
	local log_proto = unquote(sys_uci:match("system%.@system%[0%]%.log_proto=([^\n]+)"))
	if log_proto ~= "tcp" then log_proto = "udp" end
	local ntp_en_raw = unquote(sys_uci:match("system%.ntp%.enabled=([^\n]+)"))
	local ntp_enabled = (ntp_en_raw ~= "0")
	local ntp_raw = sys_uci:match("system%.ntp%.server=([^\n]+)") or ""
	local ntp_list = {}
	for tok in ntp_raw:gmatch("'([^']+)'") do ntp_list[#ntp_list + 1] = tok end
	if #ntp_list == 0 and ntp_raw ~= "" then
		for tok in ntp_raw:gmatch("%S+") do ntp_list[#ntp_list + 1] = tok end
	end
	local ntp_srv = table.concat(ntp_list, " ")

	local cron_lines = {}
	local cron_txt = O.may_call(ctx.sid, "saveCrontab") and fs.readfile("/etc/crontabs/root") or "" -- a viewer does not see it
	for line in cron_txt:gmatch("[^\r\n]+") do
		if line ~= "" then cron_lines[#cron_lines + 1] = line end
	end

	local rcd_set = {}
	local rcd_it = fs.dir("/etc/rc.d")
	if rcd_it then for e in rcd_it do rcd_set[e] = true end end

	local proc_cmds = {}
	local p_it = fs.dir("/proc")
	if p_it then
		for entry in p_it do
			if entry:match("^%d+$") then
				local cmd = (fs.readfile("/proc/" .. entry .. "/cmdline") or ""):gsub("%z", " ")
				if cmd ~= "" then proc_cmds[#proc_cmds + 1] = cmd end
			end
		end
	end
	local all_procs = table.concat(proc_cmds, "\n")

	local PROTECTED = {
		boot = true, done = true, network = true, system = true, sysctl = true,
		ppa = true, limitTemperature = true, ap_watchdog = true, steerd = true,
		wireless = true, dropbear = true, uhttpd = true, rpcd = true, firewall = true,
		cron = true, log = true, urandom_seed = true, sysfixtime = true,
		-- 6.12 image: the Wi-Fi daemon, its thermal guard and the boot confirmation
		wpad = true, ["i29-thermal"] = true, ["i29-confirm"] = true, ubus = true
	}
	local procd
	local ok_s, sl = pcall(json.parse, exec_out("ubus call service list"))
	if ok_s and type(sl) == "table" and next(sl) then procd = sl end
	local services = {}
	local init_it = fs.dir("/etc/init.d")
	if init_it then
		for name in init_it do
			if name ~= "." and name ~= ".." then
				local en = false
				local pat = "^S%d+" .. name:gsub("(%W)", "%%%1") .. "$"
				for rk in pairs(rcd_set) do
					if rk:match(pat) then en = true break end
				end
				local run, once = (all_procs:find(name, 1, true) ~= nil), nil
				if procd then
					local inst = type(procd[name]) == "table" and procd[name].instances
					run, once = false, true
					for _, v in pairs(type(inst) == "table" and inst or {}) do
						once = nil
						if type(v) == "table" and v.running == true then run = true end
					end
					if once and not en and O.is_procd(name) then once = nil end
				end
				services[#services + 1] = {
					name      = name,
					enabled   = en,
					running   = run,
					oneshot   = once,
					protected = (PROTECTED[name] == true) or (procd ~= nil and O.PROTECTED[name] == true)
				}
			end
		end
	end
	table.sort(services, function(a, b) return a.name < b.name end)

	local wh_raw = readfile("/etc/i29pro_webhook.url") or ""
	local wh_preview = ""
	if wh_raw ~= "" then
		local scheme, host = wh_raw:match("^(https?://[^/]+)")
		wh_preview = (scheme and host) and (scheme .. "/...") or "configured"
	end

	return {
		hostname        = hostname ~= "" and hostname or "i29",
		timezone        = timezone ~= "" and timezone or "-",
		log_size_kb     = log_size,
		log_ip          = log_ip,
		log_port        = log_port,
		log_proto       = log_proto,
		ntp_enabled     = ntp_enabled,
		ntp_servers     = ntp_srv ~= "" and ntp_srv or "-",
		cron            = cron_lines,
		services        = services,
		webhook_url_set = (wh_raw ~= ""),
		webhook_preview = wh_preview,
		nas_backup      = ctx.nas_status(),
		security        = ctx.read_slow_cached().security
	}
end

function M.hardware_overview(ctx)
	local fs = ctx.fs
	local readfile, sysread = ctx.readfile, ctx.sysread
	local wifi_slot = ctx.wifi_slot

	local arp_by_mac = {}
	for line in (fs.readfile("/proc/net/arp") or ""):gmatch("[^\n]+") do
		local ip, _, _, mac = line:match("^(%d+%.%d+%.%d+%.%d+)%s+%S+%s+%S+%s+(%x%x:%x%x:%x%x:%x%x:%x%x:%x%x)")
		if ip and mac then arp_by_mac[mac:lower()] = ip end
	end
	local hosts_map = ctx.resolve_hostnames({})
	local macs = {}
	local SOCKET = { lan0 = "LAN0 (PoE)", lan1 = "LAN1" }
	for _, e in ipairs(ctx.owrt_bridge_fdb(64)) do
		local ip = arp_by_mac[e.mac] or "-"
		local slot = wifi_slot(e.ifname)
		macs[#macs + 1] = {
			mac        = e.mac,
			port       = e.port,
			port_label = SOCKET[e.ifname] or (slot ~= e.ifname and ("Wi-Fi " .. slot) or e.ifname),
			age        = e.age,
			is_static  = false,
			ip         = ip,
			hostname   = (ip ~= "-" and hosts_map[ip]) or "-"
		}
	end

	local st = ctx.owrt_storm_state()
	local gswip_storm = {
		meter_id        = 0,
		broadcast       = st.broadcast,
		multicast       = st.multicast,
		unknown_unicast = false,
		backend         = "nftables"
	}

	local gswip_qos = {
		class_mode    = 0,
		traffic_class = 0
	}

	local mods_txt = fs.readfile("/proc/modules") or ""
	local irq_txt = fs.readfile("/proc/interrupts") or ""
	local eip_irqs = 0
	for line in irq_txt:gmatch("[^\n]+") do
		if line:find("SafeXcel", 1, true) or line:find("EIP97_IPSec", 1, true) then
			local c0, c1, c2 = line:match("^%s*%d+:%s*(%d+)%s+(%d+)%s+(%d+)")
			eip_irqs = eip_irqs + (tonumber(c0) or 0) + (tonumber(c1) or 0) + (tonumber(c2) or 0)
		end
	end
	local crypto_eip97 = {
		loaded = (mods_txt:match("crypto_safexcel%s") ~= nil)
			or ((sysread("/proc/crypto") or ""):find("safexcel", 1, true) ~= nil),
		irq_total = eip_irqs
	}

	local AP_SAFE = {
		xfrm4_tunnel = true, xfrm4_mode_tunnel = true, xfrm4_mode_transport = true,
		xfrm4_mode_beet = true, ipcomp = true, ah4 = true, xfrm_user = true,
		af_key = true, bonding = true, vxlan = true, ip_tunnel = true, veth = true,
		fuse = true, speed_test = true, network_topology = true, os_identify = true
	}
	local ap_list, ap_kb = {}, 0
	for line in mods_txt:gmatch("[^\n]+") do
		local mname, msz, mref = line:match("^(%S+)%s+(%d+)%s+(%d+)")
		if mname and AP_SAFE[mname] and mref == "0" then
			local kb = math.floor((tonumber(msz) or 0) / 1024 + 0.5)
			ap_kb = ap_kb + kb
			ap_list[#ap_list + 1] = { name = mname, kb = kb }
		end
	end

	local bmode = readfile("/etc/i29pro_button.mode") or "led_stealth"
	return {
		gswip_macs   = macs,
		gswip_storm  = gswip_storm,
		gswip_qos    = gswip_qos,
		crypto_eip97 = crypto_eip97,
		button_mode  = bmode,
		tx_limit     = ctx.read_tx_limit(),
		cpufreq      = ctx.read_cpufreq_info(),
		rf_thermals  = ctx.owrt_temps(),
		ap_modules   = {
			loaded_count   = #ap_list,
			reclaimable_kb = ap_kb,
			loaded         = ap_list
		}
	}
end

return M
